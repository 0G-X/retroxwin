# -*- coding: utf-8 -*-
"""RetroArch runtime management, ASCII alias links and game sessions."""
import concurrent.futures
import ctypes
try:
    import ctypes.wintypes as wt
except Exception:  # Linux / macOS 没有 wintypes
    wt = None
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from catalog import CORE_INFO, PLATFORM_BY_ID, FOLDER_TO_PLATFORM, EXTERNAL_PLATFORMS
from config import (
    RETROARCH_EXE, RETROARCH_DIR, CORES_DIR, RETROARCH_CFG, SYSTEM_DIR, SAVES_DIR,
    STATES_DIR, SHOTS_DIR, LOGS_DIR, DOWNLOAD_DIR, LINK_JUNCTION, RUNTIME_DIR, DATA_DIR,
    load_settings, get_logger, get_rom_roots,
)
from db import get_conn
from scanner import ensure_romlinks, stage_bios, romlink_junction
import external as ext
import platform_support as ps
from platform_support import IS_WINDOWS, CORE_SUFFIX

CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
WM_CLOSE = 0x0010
SW_RESTORE = 9


def _split_args(s):
    """把命令行参数字符串拆分为列表（支持带引号的参数）。"""
    s = (s or "").strip()
    if not s:
        return []
    try:
        import shlex
        parts = shlex.split(s, posix=False)
        out = []
        for p in parts:
            if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'":
                p = p[1:-1]
            out.append(p)
        return out
    except Exception:
        return s.split()

FATAL_PATTERNS = [
    ("从压缩包中解压游戏失败", "无法从压缩包中读取 ROM 文件"),
    ("无法加载内容", "模拟核心无法加载该 ROM"),
    ("没有游戏，启动虚拟核心", "模拟核心未能加载游戏内容"),
    ("Failed to load content", "模拟核心无法加载该 ROM"),
    ("Failed to open libretro core", "模拟核心加载失败"),
    ("Failed to load", "加载失败"),
]


class LaunchError(Exception):
    def __init__(self, message, code="error", extra=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.extra = extra or {}


# Core option overrides written before launching. Mupen64Plus-Next's GLideN64
# renderer needs an OpenGL context, which conflicts with the D3D11 video driver,
# so we use the software Angrylion RDP (multi-threaded) for out-of-the-box N64.
CORE_OPTION_OVERRIDES = {
    "Mupen64Plus-Next": {
        "mupen64plus-rdp-plugin": "angrylion",
        "mupen64plus-rsp-plugin": "hle",
        "mupen64plus-angrylion-multithread": "all threads",
        "mupen64plus-angrylion-sync": "Low",
    },
}


class _NoRangeSupport(Exception):
    pass


def _http_range_chunk(host, path, start, end, timeout=25):
    """Fetch bytes [start, end] of an HTTPS resource; raises _NoRangeSupport on 200."""
    conn = http.client.HTTPSConnection(host, timeout=timeout, context=ssl.create_default_context())
    try:
        conn.request("GET", path, headers={
            "User-Agent": "RetroXWin/1.0",
            "Range": f"bytes={start}-{end}",
            "Connection": "close",
        })
        resp = conn.getresponse()
        if resp.status == 206:
            cr = resp.getheader("Content-Range") or ""
            if cr.startswith("bytes ") and cr[6:].split("/")[0] == f"{start}-{end}":
                data = resp.read(end - start + 2)
                if len(data) == end - start + 1:
                    return data
            return None
        if resp.status == 200:
            raise _NoRangeSupport()
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def parallel_download(url, dest_path, workers=8, chunk=256 * 1024, attempts=10, progress=None, timeout=25):
    """Download a URL with parallel ranged requests (works around slow single connections)."""
    u = urlparse(url)
    host = u.hostname
    path = u.path + ("?" + u.query if u.query else "")
    size = 0
    for _ in range(4):
        try:
            conn = http.client.HTTPSConnection(host, timeout=15, context=ssl.create_default_context())
            conn.request("HEAD", path, headers={"User-Agent": "RetroXWin/1.0"})
            resp = conn.getresponse()
            resp.read()
            cl = resp.getheader("Content-Length")
            conn.close()
            if cl and int(cl) > 0:
                size = int(cl)
                break
        except Exception:
            pass
        time.sleep(0.8)
    if size <= 0:
        raise RuntimeError("无法连接下载服务器")
    n = (size + chunk - 1) // chunk
    parts = [None] * n
    lock = threading.Lock()
    done = [0]
    no_range = [False]

    def work(idx, s, e):
        want = e - s + 1
        for att in range(attempts):
            if no_range[0]:
                return
            try:
                data = _http_range_chunk(host, path, s, e, timeout=timeout)
                if data is not None and len(data) == want:
                    with lock:
                        parts[idx] = data
                        done[0] += want
                        if progress:
                            try:
                                progress(done[0], size)
                            except Exception:
                                pass
                    return
            except _NoRangeSupport:
                no_range[0] = True
                return
            except Exception:
                pass
            time.sleep(0.3)
        raise RuntimeError("下载超时")

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, max(1, n))) as ex:
        futs = [ex.submit(work, i, i * chunk, min(size - 1, (i + 1) * chunk - 1)) for i in range(n)]
        for f in futs:
            f.result()
    if no_range[0]:
        raise _NoRangeSupport()
    with open(dest_path, "wb") as f:
        for p in parts:
            if p is None:
                raise RuntimeError("下载数据不完整")
            f.write(p)
    return size


def is_ascii(s):
    try:
        s.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _find_windows(pid=None, title_substr=None):
    if not IS_WINDOWS:
        return []
    user32 = ctypes.windll.user32
    result = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        if pid is not None:
            wpid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            if wpid.value != pid:
                return True
        if title_substr is not None:
            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, buf, 512)
            if title_substr.lower() not in buf.value.lower():
                return True
        result.append(hwnd)
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return result


def _set_foreground(hwnd):
    """把指定窗口切到前台（兼容 Windows 前台锁定限制），成功返回 True。"""
    if not IS_WINDOWS:
        return False
    user32 = ctypes.windll.user32
    try:
        if not hwnd:
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW
        fg = user32.GetForegroundWindow()
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = False
        if fg_tid and fg_tid != cur_tid:
            try:
                attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
            except Exception:
                attached = False
        HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
        SWP_FLAGS = 0x0002 | 0x0001 | 0x0040  # NOMOVE | NOSIZE | SHOWWINDOW
        try:
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_FLAGS)
            user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_FLAGS)
        except Exception:
            pass
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetActiveWindow(hwnd)
        user32.SetFocus(hwnd)
        if attached:
            try:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
            except Exception:
                pass
        if user32.GetForegroundWindow() != hwnd:
            try:
                user32.SwitchToThisWindow(hwnd, True)
            except Exception:
                pass
        if user32.GetForegroundWindow() != hwnd:
            # 模拟按下/抬起 Alt 键，解除 Windows 的前台窗口锁定
            VK_MENU, KEYEVENTF_KEYUP = 0x12, 0x0002
            try:
                user32.keybd_event(VK_MENU, 0, 0, 0)
                user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
                user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def read_log_tail(path, max_bytes=30000):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return f.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


def analyze_log(text):
    """Return (fatal_message_or_None, last_error_lines)."""
    lines = text.splitlines()
    errors = [ln.strip() for ln in lines if "[ERROR]" in ln or "Failed to" in ln or "error occurred" in ln]
    fatal = None
    for pat, msg in FATAL_PATTERNS:
        if pat in text:
            fatal = msg
            break
    return fatal, errors[-4:]


def _load_failed(text):
    """RetroArch unloads the game right after a failed retro_load_game() and keeps its
    error dialog open; a normal exit logs 'Content ran for a total of' first."""
    return "Unloading game..." in text and "Content ran for a total of" not in text


ARCADE_PLATFORMS = {"cps1", "cps2", "cps3", "neogeo", "fbneo", "pgm", "mame"}

# DOS 游戏打包格式版本：修改打包逻辑时递增，强制重建缓存的 .dosz
DOS_PACK_VERSION = "4"
# 部分老 DOS 游戏启动时会停在破解/说明画面等待按键，检测到特征后在启动后注入按键
CRACK_KEY_SIGNATURES = (b"crack by", b"cracked by")


def _decode_bat(raw):
    for enc in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class Launcher:
    def __init__(self):
        self.lock = threading.RLock()
        self.session = None
        self.last = None
        self.core_downloads = {}
        self.logger = get_logger()

    # ------------------------------------------------------------------ cores
    def core_path(self, core):
        found = ps.find_core_file(core)
        if found is not None:
            return found
        return CORES_DIR / f"{core}_libretro{CORE_SUFFIX}"

    def core_installed(self, core):
        p = self.core_path(core)
        try:
            return p.is_file() and p.stat().st_size > 50_000
        except OSError:
            return False

    def core_public(self, core):
        info = CORE_INFO.get(core, {})
        p = self.core_path(core)
        installed = self.core_installed(core)
        dl = self.core_downloads.get(core)
        return {
            "id": core,
            "name": info.get("name", core),
            "desc": info.get("desc", ""),
            "platforms": info.get("platforms", []),
            "installed": installed,
            "size": p.stat().st_size if installed else 0,
            "mtime": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds") if installed else None,
            "download": dl,
        }

    def all_cores_public(self):
        with self.lock:
            return [self.core_public(c) for c in CORE_INFO]

    def start_core_install(self, core):
        if core not in CORE_INFO:
            raise LaunchError("未知核心", code="unknown_core")
        with self.lock:
            dl = self.core_downloads.get(core)
            if dl and dl.get("status") == "downloading":
                return {"ok": True, "started": False}
            self.core_downloads[core] = {"status": "downloading", "started": time.time(), "error": None}
        threading.Thread(target=self._download_core, args=(core,), daemon=True).start()
        return {"ok": True, "started": True}

    def _download_core(self, core):
        if IS_WINDOWS:
            url = f"https://buildbot.libretro.com/nightly/windows/x86_64/latest/{core}_libretro.dll.zip"
            curl = shutil.which("curl.exe") or shutil.which("curl") or r"C:\Windows\System32\curl.exe"
        else:
            url = f"https://buildbot.libretro.com/nightly/linux/x86_64/latest/{core}_libretro.so.zip"
            curl = shutil.which("curl") or ""
        zdir = DOWNLOAD_DIR / "cores"
        zdir.mkdir(parents=True, exist_ok=True)
        zpath = zdir / f"{core}.zip"
        last_err = ""
        ok = False

        def on_progress(got, total):
            with self.lock:
                st = self.core_downloads.get(core)
                if st is not None:
                    st["progress"] = int(got * 100 / total) if total else 0

        for attempt in range(1, 5):
            try:
                if os.path.exists(zpath):
                    os.remove(zpath)
                with self.lock:
                    if core in self.core_downloads:
                        self.core_downloads[core]["progress"] = 0
                try:
                    parallel_download(url, str(zpath), progress=on_progress)
                except _NoRangeSupport:
                    if os.path.isfile(curl):
                        r = subprocess.run([
                            curl, "-4", "-L", "--connect-timeout", "8", "--max-time", "300",
                            "--retry", "3", "--retry-delay", "1", "-s", "-o", str(zpath), url,
                        ], capture_output=True, timeout=320)
                        if r.returncode != 0:
                            raise RuntimeError(f"下载失败（curl {r.returncode}）")
                    else:
                        import urllib.request
                        req = urllib.request.Request(url, headers={"User-Agent": "RetroXWin/1.0"})
                        with urllib.request.urlopen(req, timeout=120) as resp:
                            zpath.write_bytes(resp.read())
                with zipfile.ZipFile(zpath) as z:
                    names = z.namelist()
                    if not any(n.endswith(f"_libretro{CORE_SUFFIX}") for n in names):
                        raise RuntimeError("压缩包内容异常")
                    if z.testzip():
                        raise RuntimeError("压缩包校验失败")
                    CORES_DIR.mkdir(parents=True, exist_ok=True)
                    z.extractall(CORES_DIR)
                    if not IS_WINDOWS:
                        for n in names:
                            if n.endswith(".so"):
                                try:
                                    os.chmod(CORES_DIR / Path(n).name, 0o755)
                                except OSError:
                                    pass
                os.remove(zpath)
                ok = True
                break
            except Exception as e:
                last_err = str(e)
                time.sleep(1.0)
        with self.lock:
            self.core_downloads[core] = {
                "status": "done" if ok else "error",
                "started": self.core_downloads.get(core, {}).get("started"),
                "error": None if ok else (last_err or "下载失败，请检查网络后重试"),
                "finished": time.time(),
                "progress": 100 if ok else self.core_downloads.get(core, {}).get("progress", 0),
            }
        self.logger.info("core install %s: %s %s", core, ok, "" if ok else last_err)

    # --------------------------------------------------------------- config
    def write_retroarch_config(self, settings=None):
        settings = settings or load_settings()
        def fwd(p):
            return str(p).replace("\\", "/").rstrip("/") + "/"
        if IS_WINDOWS:
            video_driver = settings.get("video_driver", "d3d11")
            if video_driver not in ("d3d11", "gl", "glcore", "vulkan"):
                video_driver = "d3d11"
        else:
            video_driver = settings.get("video_driver", "gl")
            if video_driver in ("d3d11", "") or video_driver not in ("gl", "glcore", "vulkan", "wayland"):
                video_driver = "gl"
        fullscreen = "true" if settings.get("fullscreen", True) else "false"
        smooth = "true" if settings.get("video_smooth", False) else "false"
        integer = "true" if settings.get("integer_scale", False) else "false"
        rom_root = settings.get("rom_root", "")
        # 选择支持中文的 OSD 字体（避免提示显示为 ???）
        font_lines = ['video_font_size = "30.000000"']
        if IS_WINDOWS:
            font_candidates = (Path("C:/Windows/Fonts/simhei.ttf"), Path("C:/Windows/Fonts/msyh.ttc"))
        else:
            font_candidates = (
                Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
                Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
                Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
                Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
                Path("/usr/share/fonts/wenquanyi/wqy-zenhei/wqy-zenhei.ttc"),
                Path("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf"),
            )
        for font_path in font_candidates:
            if font_path.is_file():
                font_lines.insert(0, f'video_font_path = "{font_path.as_posix()}"')
                break
        if IS_WINDOWS:
            audio_lines = [f'audio_driver = "{settings.get("audio_driver") or "wasapi"}"']
        else:
            # Linux 交给 RetroArch 自动选择 PulseAudio / PipeWire / ALSA
            audio_lines = []
        libretro_dir = CORES_DIR
        if not IS_WINDOWS:
            try:
                CORES_DIR.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        extra_dir_lines = []
        if IS_WINDOWS:
            extra_dir_lines += [
                f'libretro_info_path = "{fwd(RETROARCH_DIR / "info")}"',
                f'joypad_autoconfig_dir = "{fwd(RETROARCH_DIR / "autoconfig")}"',
            ]
        else:
            info_dirs = ps.retroarch_info_dirs()
            auto_dirs = ps.retroarch_autoconfig_dirs()
            if info_dirs:
                extra_dir_lines.append(f'libretro_info_path = "{fwd(info_dirs[0])}"')
            if auto_dirs:
                extra_dir_lines.append(f'joypad_autoconfig_dir = "{fwd(auto_dirs[0])}"')
        lines = [
            f'video_driver = "{video_driver}"',
            f'video_fullscreen = "{fullscreen}"',
            'video_windowed_fullscreen = "true"',
            f'video_smooth = "{smooth}"',
            f'video_scale_integer = "{integer}"',
            'video_vsync = "true"',
            'video_font_enable = "true"',
            *font_lines,
            *audio_lines,
            'audio_enable = "true"',
            'audio_latency = "64"',
            'config_save_on_exit = "false"',
            'confirm_quit = "false"',
            # 失焦不暂停：切到启动器或其他窗口时游戏继续运行
            'pause_nonactive = "false"',
            'autosave_interval = "30"',
            'rewind_enable = "false"',
            'input_autodetect_enable = "true"',
            'input_menu_toggle = "f1"',
            'input_screenshot = "f8"',
            'input_toggle_fullscreen = "f"',
            'input_save_state = "f2"',
            'input_load_state = "f4"',
            'menu_driver = "ozone"',
            'menu_show_start_screen = "false"',
            'menu_show_load_content = "false"',
            'notification_show_autoconfig = "false"',
            'notification_show_save_state = "false"',
            'notification_show_fast_forward = "false"',
            'notification_show_screenshot = "false"',
            'load_dummy_on_core_shutdown = "false"',
            'playlist_autoplay = "false"',
            'quit_on_close_content = "false"',
            f'libretro_directory = "{fwd(libretro_dir)}"',
            *extra_dir_lines,
            f'system_directory = "{fwd(SYSTEM_DIR)}"',
            f'savefile_directory = "{fwd(SAVES_DIR)}"',
            f'savestate_directory = "{fwd(STATES_DIR)}"',
            f'screenshot_directory = "{fwd(SHOTS_DIR)}"',
            f'log_dir = "{fwd(LOGS_DIR)}"',
            f'content_directory = "{fwd(Path(rom_root)) if rom_root else fwd(RUNTIME_DIR)}"',
            f'rgui_browser_directory = "{fwd(Path(rom_root)) if rom_root else fwd(RUNTIME_DIR)}"',
        ]
        RETROARCH_CFG.parent.mkdir(parents=True, exist_ok=True)
        RETROARCH_CFG.write_text("\n".join(lines) + "\n", encoding="utf-8", errors="ignore")
        self.write_hotkeys_config()
        return RETROARCH_CFG

    def hotkeys_path(self):
        return RETROARCH_CFG.parent / "retrox-hotkeys.cfg"

    def write_hotkeys_config(self):
        """统一热键配置：通过 --appendconfig 追加，避免用户手动修改 retroarch.cfg 后热键丢失。"""
        lines = [
            "# RetroX Win 统一热键（通过 --appendconfig 加载）",
            'input_menu_toggle = "f1"',
            'input_screenshot = "f8"',
            'input_toggle_fullscreen = "f"',
            'input_save_state = "f2"',
            'input_load_state = "f4"',
            'input_state_slot_increase = "f6"',
            'input_state_slot_decrease = "f7"',
            'input_rewind = "r"',
            'input_hold_fast_forward = "l"',
            'input_hold_slowmotion = "e"',
            'input_exit_emulator = "escape"',
        ]
        p = self.hotkeys_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError as e:
            self.logger.warning("write hotkeys config failed: %s", e)
        return p

    def ensure_core_options(self):
        """Write per-core option overrides (merged into existing .opt files)."""
        base = RETROARCH_DIR / "config"
        for folder, opts in CORE_OPTION_OVERRIDES.items():
            d = base / folder
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{folder}.opt"
            lines = []
            if p.is_file():
                try:
                    lines = [ln for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
                except OSError:
                    lines = []
            index = {}
            for i, ln in enumerate(lines):
                if "=" in ln:
                    index[ln.split("=", 1)[0].strip()] = i
            for k, v in opts.items():
                new_line = f'{k} = "{v}"'
                if k in index:
                    lines[index[k]] = new_line
                else:
                    lines.append(new_line)
            try:
                p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            except OSError:
                pass

    def _prepare_arcade(self, game, real_path, linkdir, alias_dir_actual, alias_dir_virtual):
        """FBNeo / MAME identify arcade sets by their short-name file name and look up
        parent sets in the same folder. Mirror the platform's zips into one shared ASCII
        folder (hardlinks) and load the game from there."""
        plat = game["platform"]
        mirror_actual = linkdir / "arcade" / plat
        mirror_virtual = alias_dir_virtual.parent / "arcade" / plat
        mirror_actual.mkdir(parents=True, exist_ok=True)
        real = Path(real_path)
        if getattr(self, "_arcade_mirrored", None) is None:
            self._arcade_mirrored = {}
        if plat not in self._arcade_mirrored:
            for root in get_rom_roots():
                src_root = Path(root) / plat
                if not src_root.is_dir():
                    continue
                for zip_path in src_root.rglob("*.zip"):
                    if not is_ascii(zip_path.name):
                        continue
                    dst = mirror_actual / zip_path.name
                    if os.path.lexists(str(dst)):
                        continue
                    try:
                        self._link_file(str(zip_path), str(dst))
                    except OSError:
                        pass
            self._arcade_mirrored[plat] = True
        target = mirror_actual / real.name
        try:
            if os.path.lexists(str(target)):
                if not os.path.samefile(str(target), str(real)):
                    os.unlink(str(target))
                    self._link_file(str(real), str(target))
            else:
                self._link_file(str(real), str(target))
        except OSError as e:
            raise LaunchError(f"无法创建街机 ROM 的 ASCII 链接：{e}", code="link_failed")
        # Companion CHD (if any): provide both <stem>.chd and <stem>/<name> layouts.
        stem = real.stem
        chds = []
        cand = real.with_suffix(".chd")
        if cand.is_file():
            chds.append(cand)
        folder = real.with_suffix("")
        if folder.is_dir():
            chds += sorted(folder.glob("*.chd"))
        for ch in chds:
            for t in (mirror_actual / f"{stem}.chd", mirror_actual / stem / ch.name):
                t.parent.mkdir(parents=True, exist_ok=True)
                if not os.path.lexists(str(t)):
                    try:
                        self._link_file(str(ch), str(t))
                    except OSError:
                        pass
        return mirror_virtual / real.name

    # ---------------------------------------------------------------- aliases
    def _link_file(self, real_path, link_path):
        if os.path.lexists(link_path):
            os.remove(link_path)
        try:
            os.link(real_path, link_path)
        except OSError:
            if IS_WINDOWS:
                raise
            # 跨分区 / 不支持硬链接的文件系统：退化为符号链接
            os.symlink(os.path.abspath(str(real_path)), str(link_path))

    def _prepare_cue(self, game, real_path, alias_dir, alias_base):
        raw = Path(real_path).read_bytes()
        text = None
        for enc in ("utf-8-sig", "gb18030", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw.decode("utf-8", errors="replace")
        parent = Path(real_path).parent
        pattern = re.compile(r'^(\s*FILE\s+)(?:"([^"]+)"|(\S+))(\s+.*)$', re.I)
        out_lines = []
        track = 0
        for line in text.splitlines():
            m = pattern.match(line)
            if m:
                name = m.group(2) or m.group(3)
                ref = parent / name.replace("\\", "/")
                if not ref.is_file():
                    raise LaunchError(f"光盘镜像缺少轨道文件：{name}", code="missing_track")
                track += 1
                ext = ref.suffix.lower() or ".bin"
                alias_name = f"{alias_base}_t{track}{ext}"
                self._link_file(str(ref), str(alias_dir / alias_name))
                line = f'{m.group(1)}"{alias_name}"{m.group(4)}'
            out_lines.append(line)
        alias_cue = alias_dir / f"{alias_base}.cue"
        alias_cue.write_text("\r\n".join(out_lines) + "\r\n", encoding="ascii", errors="replace")
        return alias_cue

    def _prepare_gdi(self, game, real_path, alias_dir, alias_base):
        text = Path(real_path).read_text(encoding="latin-1", errors="replace")
        parent = Path(real_path).parent
        out = []
        track = 0
        for i, line in enumerate(text.splitlines()):
            if i == 0:
                out.append(line)
                continue
            parts = line.split()
            if len(parts) >= 7:
                track += 1
                name = parts[4]
                ref = parent / name
                if not ref.is_file():
                    raise LaunchError(f"GDI 镜像缺少轨道文件：{name}", code="missing_track")
                ext = ref.suffix.lower() or ".bin"
                alias_name = f"{alias_base}_t{track}{ext}"
                self._link_file(str(ref), str(alias_dir / alias_name))
                parts[4] = alias_name
                out.append(" ".join(parts))
            else:
                out.append(line)
        alias_gdi = alias_dir / f"{alias_base}.gdi"
        alias_gdi.write_text("\r\n".join(out) + "\r\n", encoding="ascii", errors="replace")
        return alias_gdi

    def _prepare_m3u(self, game, real_path, alias_dir, alias_base):
        """多碟 m3u：为每张碟片生成 ASCII 别名（cue/gdi 同步改写轨道链接），再写入别名 m3u。"""
        try:
            text = Path(real_path).read_text(encoding="utf-8-sig", errors="replace")
        except OSError as e:
            raise LaunchError(f"无法读取光盘播放列表：{e}", code="missing_disc")
        parent = Path(real_path).parent
        out_names = []
        disc_no = 0
        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            disc_no += 1
            ref = parent / s.replace("\\", "/")
            if not ref.is_file():
                # 尝试大小写不敏感匹配
                alt = None
                if parent.is_dir():
                    low = ref.name.lower()
                    for f in parent.iterdir():
                        if f.name.lower() == low and f.is_file():
                            alt = f
                            break
                if alt is None:
                    raise LaunchError(f"多碟播放列表缺少碟片文件：{s}", code="missing_disc")
                ref = alt
            ext = ref.suffix.lower() or ".bin"
            disc_base = f"{alias_base}_d{disc_no}"
            if ext == ".cue":
                alias = self._prepare_cue(game, str(ref), alias_dir, disc_base)
                out_names.append(alias.name)
            elif ext == ".gdi":
                alias = self._prepare_gdi(game, str(ref), alias_dir, disc_base)
                out_names.append(alias.name)
            else:
                alias_name = f"{disc_base}{ext}"
                self._link_file(str(ref), str(alias_dir / alias_name))
                out_names.append(alias_name)
        if not out_names:
            raise LaunchError("多碟播放列表为空", code="missing_disc")
        alias_m3u = alias_dir / f"{alias_base}.m3u"
        alias_m3u.write_text("\r\n".join(out_names) + "\r\n", encoding="ascii", errors="replace")
        return alias_m3u

    def _prepare_naomi(self, game, real_path, alias_dir, alias_base):
        """NAOMI: Flycast identifies games by the ROM set base name, so keep the original
        stem inside a per-game ASCII folder, with any companion CHD alongside it."""
        real = Path(real_path)
        sub = alias_dir / alias_base
        if sub.exists():
            shutil.rmtree(sub, ignore_errors=True)
        sub.mkdir(parents=True, exist_ok=True)
        stem = real.stem
        ext = real.suffix.lower()
        if ext == ".zip":
            alias_zip = sub / f"{stem}.zip"
            self._link_file(str(real), str(alias_zip))
            chds = []
            cand = real.with_suffix(".chd")
            if cand.is_file():
                chds.append(cand)
            folder = real.with_suffix("")
            if folder.is_dir():
                chds += sorted(folder.glob("*.chd"))
                chds += sorted(folder.glob("*.dat"))
            for ch in chds:
                target1 = sub / f"{stem}.chd"
                if not os.path.lexists(str(target1)):
                    self._link_file(str(ch), str(target1))
                target2 = sub / stem / ch.name
                target2.parent.mkdir(parents=True, exist_ok=True)
                if not os.path.lexists(str(target2)):
                    self._link_file(str(ch), str(target2))
            return alias_zip
        # chd-only entry: link the CHD and any same-stem key archive.
        alias = sub / f"{stem}{ext}"
        self._link_file(str(real), str(alias))
        for extra_ext in (".zip", ".dat"):
            cand = real.with_suffix(extra_ext)
            if cand.is_file():
                t = sub / f"{stem}{extra_ext}"
                if not os.path.lexists(str(t)):
                    self._link_file(str(cand), str(t))
        return alias

    def _game_root(self, real_path, game=None, settings=None):
        """确定游戏所属的 ROM 根目录，并返回 (root, roots, junction)。"""
        settings = settings or load_settings()
        roots = get_rom_roots(settings)
        if not roots:
            return "", [], None
        recorded = (game or {}).get("rom_root") or ""
        if recorded:
            for r in roots:
                if os.path.normcase(os.path.normpath(recorded)) == os.path.normcase(os.path.normpath(r)):
                    return r, roots, romlink_junction(r, roots)
        real_nc = os.path.normcase(os.path.normpath(str(real_path)))
        for r in roots:
            rnc = os.path.normcase(os.path.normpath(r)).rstrip("\\/")
            if real_nc == rnc or real_nc.startswith(rnc + os.sep):
                return r, roots, romlink_junction(r, roots)
        return roots[0], roots, romlink_junction(roots[0], roots)

    def prepare_alias(self, game):
        settings = load_settings()
        real_path = game["path"]
        rom_root, roots, junction = self._game_root(real_path, game, settings)
        if not roots or not junction:
            raise LaunchError("尚未设置 ROM 目录", code="no_rom_root")
        ensure_romlinks(roots)
        linkdir = Path(rom_root) / ".retrox_links"
        linkdir.mkdir(parents=True, exist_ok=True)
        if not os.path.isfile(real_path):
            raise LaunchError("ROM 文件不存在，可能已被移动或删除", code="missing_rom")
        plat = game["platform"]
        alias_dir_actual = linkdir / plat
        alias_dir_actual.mkdir(parents=True, exist_ok=True)
        alias_dir_virtual = junction / plat
        alias_base = f"g{game['id']}"
        ext = Path(real_path).suffix.lower()

        # Remove stale alias files for this game.
        for f in list(alias_dir_virtual.glob(alias_base + "*")):
            try:
                if f.is_dir():
                    shutil.rmtree(f, ignore_errors=True)
                else:
                    f.unlink()
            except OSError:
                pass

        if plat == "naomi":
            alias = self._prepare_naomi(game, real_path, alias_dir_actual, alias_base)
            return str(alias_dir_virtual / alias_base / alias.name)

        if plat == "dos":
            return self._prepare_dos(game, real_path)

        if plat in ARCADE_PLATFORMS:
            return str(self._prepare_arcade(game, real_path, linkdir, alias_dir_actual, alias_dir_virtual))

        try:
            if ext == ".cue":
                alias = self._prepare_cue(game, real_path, alias_dir_actual, alias_base)
            elif ext == ".gdi":
                alias = self._prepare_gdi(game, real_path, alias_dir_actual, alias_base)
            elif ext == ".m3u":
                alias = self._prepare_m3u(game, real_path, alias_dir_actual, alias_base)
            else:
                alias = alias_dir_actual / f"{alias_base}{ext}"
                self._link_file(real_path, str(alias))
            return str(alias_dir_virtual / alias.name)
        except LaunchError:
            raise
        except OSError as e:
            # Windows: hardlinks require NTFS; Linux: symlinks/hardlinks need write access.
            if is_ascii(real_path):
                return real_path
            if IS_WINDOWS:
                raise LaunchError(
                    "无法为中文路径创建 ASCII 硬链接（需要 NTFS 分区并拥有 ROM 目录写入权限）。"
                    f"请检查磁盘格式或权限：{e}", code="link_failed",
                )
            raise LaunchError(
                "无法为游戏创建 ASCII 别名链接（需要 ROM 目录写入权限）。"
                f"请检查目录权限：{e}", code="link_failed",
            )

    def _dos_outer_setup(self, real_path, game_dir):
        """解析外层 BAT：返回 (setup_lines, outer_entry)。

        外层 BAT 通常由 DOSBox 前端使用：先 imgmount/subst 等准备环境，再运行内层
        PLAY.BAT 或主程序。这里把环境准备命令提取出来，供 __RETROX.BAT 使用。
        """
        try:
            text = _decode_bat(Path(real_path).read_bytes())
        except OSError:
            return [], ""
        setup = []
        entry = ""
        for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("@"):
                line = line[1:].strip()
                if not line:
                    continue
            if line.startswith(":"):
                continue
            toks = _split_args(line)
            if not toks:
                continue
            cmd = toks[0].lower()
            if cmd in ("echo", "rem", "cls", "exit", "pause", "path", "goto", "cd", "chdir", "mount"):
                continue
            if cmd == "imgmount":
                setup.append(("imgmount", line))
                continue
            if cmd == "subst":
                setup.append(("subst", line))
                continue
            if cmd == "set":
                setup.append(("set", line))
                continue
            if not entry:
                entry = line
        return setup, entry

    def _rewrite_imgmount(self, line, outer_dir, game_dir, rel_lookup, extras):
        """把外层 imgmount 引用的镜像路径改写到 .dosz 内（GAME 相对路径或 __EXTRA__）。"""
        parts = _split_args(line)
        if len(parts) < 3:
            return ""
        out = [parts[0], parts[1]]
        nfiles = 0
        for tok in parts[2:]:
            low = tok.lower()
            if tok.startswith("-") or low in ("iso", "bin", "cue", "img", "chd", "floppy", "cdrom", "fat"):
                out.append(tok)
                continue
            raw = tok.replace("\\", "/")
            cand = Path(raw)
            if cand.is_absolute():
                resolved = cand
            else:
                resolved = outer_dir / cand
            if not resolved.exists():
                # 在游戏目录中按相对路径 / 文件名查找（忽略大小写）
                key = raw.lstrip("./").lower()
                hit = rel_lookup.get(key)
                if hit is None:
                    name_low = cand.name.lower()
                    for k, v in rel_lookup.items():
                        if k.split("/")[-1] == name_low:
                            hit = v
                            break
                if hit is None:
                    continue
                out.append(hit.replace("/", "\\"))
                nfiles += 1
                continue
            try:
                rel = resolved.resolve().relative_to(game_dir.resolve())
                rel_s = str(rel).replace("\\", "/")
                actual = rel_lookup.get(rel_s.lower(), rel_s)
                out.append(actual.replace("/", "\\"))
                nfiles += 1
            except ValueError:
                # 位于游戏目录之外的镜像：打包进 GAME/__EXTRA__/
                name = resolved.name
                key = f"__extra__/{name.lower()}"
                if key not in extras:
                    extras[key] = (str(resolved), f"__EXTRA__/{name}")
                out.append(f"__EXTRA__\\{name}")
                nfiles += 1
        if nfiles == 0:
            return ""
        return " ".join(out)

    def _prepare_dos(self, game, real_path):
        """将 pc/GAMES/<游戏名> 目录打包为 DOSBox Pure 可直接挂载运行的 .dosz（zip）。

        布局：根目录放 AUTOBOOT.DBP（DOSBox Pure 的自动启动标记文件，内容为要启动的
        可执行文件路径，如 C:\\GAME\\__RETROX.BAT），全部游戏文件放在 GAME/ 子目录中。
        __RETROX.BAT 会先执行外层 BAT 里的 imgmount / subst 等环境命令，再启动内层
        PLAY.BAT 或主程序，解决需要光盘镜像或虚拟盘符的游戏无法启动的问题。
        """
        real = Path(real_path)
        game_dir = real.parent / "GAMES" / real.stem
        if not game_dir.is_dir():
            # 没有配套游戏目录：直接使用原始 .bat（必要时建 ASCII 硬链接）
            if is_ascii(real_path):
                return real_path
            rom_root, roots, junction = self._game_root(real_path, game)
            linkdir = ensure_romlinks(roots) if roots else None
            if not linkdir or not junction:
                raise LaunchError("尚未设置 ROM 目录", code="no_rom_root")
            alias_dir = linkdir / "dos"
            alias_dir.mkdir(parents=True, exist_ok=True)
            alias = alias_dir / f"g{game['id']}.bat"
            self._link_file(real_path, str(alias))
            return str(junction / "dos" / alias.name)

        cache_dir = DATA_DIR / "dos_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        zip_path = cache_dir / f"g{game['id']}.dosz"
        need_build = not zip_path.is_file()
        if not need_build:
            try:
                with zipfile.ZipFile(zip_path) as z:
                    names = z.namelist()
                    if "AUTOBOOT.DBP" not in names or "RETROX.VER" not in names:
                        need_build = True
                    else:
                        ver = z.read("RETROX.VER").decode("ascii", errors="ignore").strip()
                        if ver != DOS_PACK_VERSION:
                            need_build = True
            except Exception:
                need_build = True
        if not need_build:
            zt = zip_path.stat().st_mtime
            try:
                if real.stat().st_mtime > zt:
                    need_build = True
            except OSError:
                pass
        if not need_build:
            zt = zip_path.stat().st_mtime
            for dp, _dns, fns in os.walk(game_dir):
                for fn in fns:
                    try:
                        if os.stat(os.path.join(dp, fn)).st_mtime > zt:
                            need_build = True
                            break
                    except OSError:
                        pass
                if need_build:
                    break
        if not need_build:
            return str(zip_path)

        # 收集游戏目录内所有文件的真实相对路径（小写 -> 实际大小写），用于改写 BAT 路径
        rel_lookup = {}
        for dp, _dns, fns in os.walk(game_dir):
            for fn in fns:
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, game_dir).replace("\\", "/")
                rel_lookup[rel.lower()] = rel

        # 选择自动启动的入口：优先 PLAY.BAT，其次外层 BAT 实际运行的命令，再次同名 .BAT / 主程序
        play = None
        bat_files = []
        for f in game_dir.iterdir():
            if not f.is_file():
                continue
            low = f.name.lower()
            if low == "play.bat":
                play = f
            elif f.suffix.lower() in (".bat", ".cmd"):
                bat_files.append(f)
        setup, outer_entry = self._dos_outer_setup(real, game_dir)
        chosen = play
        outer_file = None
        if outer_entry:
            toks = _split_args(outer_entry)
            if toks:
                if toks[0].lower() == "call" and len(toks) > 1:
                    toks = toks[1:]
                first = toks[0].lstrip("@").strip('"')
                base = first.replace("\\", "/").split("/")[-1]
                stem, ext_ = os.path.splitext(base)
                cands = []
                if ext_.lower() in (".exe", ".com", ".bat", ".cmd"):
                    cands.append(game_dir / base)
                for suffix in (".exe", ".com", ".bat", ".cmd"):
                    cands.append(game_dir / (stem + suffix))
                for cand in cands:
                    if cand.is_file():
                        outer_file = cand
                        break
        if chosen is None:
            chosen = outer_file
        if chosen is None:
            same = [f for f in bat_files if f.stem.lower() == real.stem.lower()]
            if same:
                chosen = same[0]
            elif len(bat_files) == 1:
                chosen = bat_files[0]
        if chosen is None and bat_files:
            chosen = bat_files[0]
        if chosen is None:
            chosen = ext._pick_main_exe(game_dir)

        inner_text = ""
        if chosen is not None and chosen.suffix.lower() in (".bat", ".cmd"):
            try:
                inner_text = _decode_bat(chosen.read_bytes()).lower()
            except OSError:
                inner_text = ""
        inner_has_imgmount = "imgmount" in inner_text
        inner_subst_drives = set(re.findall(r"\bsubst\s+([a-z]):", inner_text))

        extras = {}
        # 还原原始目录结构 C:\GAMES\<游戏目录名>，兼容内层脚本里硬编码的绝对路径
        pack_dir = f"GAMES/{game_dir.name}"
        dos_dir = "C:\\GAMES\\" + game_dir.name
        bat_lines = ["@echo off", f"cd {dos_dir}"]
        for kind, line in setup:
            if kind == "imgmount":
                if inner_has_imgmount:
                    continue
                toks = _split_args(line)
                drive = (toks[1][0].lower() if len(toks) > 1 and toks[1] else "")
                if drive and drive in inner_subst_drives:
                    continue
                rw = self._rewrite_imgmount(line, real.parent, game_dir, rel_lookup, extras)
                if rw:
                    bat_lines.append(rw)
            else:
                bat_lines.append(line)
        if chosen is not None:
            if chosen.suffix.lower() in (".bat", ".cmd"):
                bat_lines.append(f"call {chosen.name}")
            else:
                bat_lines.append(chosen.name)

        autoboot = f"{dos_dir}\\__RETROX.BAT" if chosen is not None else ""
        tmp = zip_path.with_suffix(".tmp")
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr("RETROX.VER", DOS_PACK_VERSION)
            if autoboot:
                z.writestr("AUTOBOOT.DBP", autoboot)
            z.writestr(f"{pack_dir}/__RETROX.BAT", "\r\n".join(bat_lines) + "\r\n")
            for dp, _dns, fns in os.walk(game_dir):
                rel_dir = os.path.relpath(dp, game_dir)
                for fn in fns:
                    full = os.path.join(dp, fn)
                    arc = os.path.normpath(os.path.join(pack_dir, rel_dir, fn)).replace("\\", "/")
                    try:
                        z.write(full, arc)
                    except OSError:
                        pass
            for _key, (src, arc) in extras.items():
                try:
                    z.write(src, f"{pack_dir}/{arc}")
                except OSError:
                    pass
        os.replace(tmp, zip_path)
        return str(zip_path)

    def _dos_key_schedule(self, game):
        """返回需要注入的按键时序 [(delay_sec, key_name), ...]，无需注入则返回 None。"""
        cache = getattr(self, "_dos_key_cache", None)
        if cache is None:
            cache = self._dos_key_cache = {}
        key = (game.get("id"), game.get("mtime") or 0)
        if key in cache:
            return cache[key]
        sched = None
        real = Path(game.get("path") or "")
        game_dir = real.parent / "GAMES" / real.stem
        try:
            if game_dir.is_dir():
                crack = False
                if (game_dir / "TANDON.TTN").is_file():
                    crack = True
                else:
                    for f in game_dir.iterdir():
                        if not f.is_file() or f.suffix.lower() not in (".exe", ".com"):
                            continue
                        try:
                            if f.stat().st_size > 8 * 1024 * 1024:
                                continue
                            data = f.read_bytes().lower()
                            if any(sig in data for sig in CRACK_KEY_SIGNATURES):
                                crack = True
                                break
                        except OSError:
                            continue
                if not crack:
                    # 魔兽争霸2（War.exe）启动时的破解说明画面
                    war = game_dir / "War.exe"
                    try:
                        if war.is_file() and war.stat().st_size < 4 * 1024 * 1024:
                            crack = b"Press any key" in war.read_bytes()
                    except OSError:
                        pass
                if crack:
                    sched = [(4.0, "enter"), (5.6, "space")]
                else:
                    # 英雄无敌2：启动后黑屏等待按键，且加载较慢
                    h2 = game_dir / "HEROES2.EXE"
                    try:
                        if h2.is_file() and b"Heroes II" in h2.read_bytes():
                            sched = [(10.6, "enter"), (13.0, "enter")]
                    except OSError:
                        pass
                    if sched is None:
                        sched = self._dos_extra_schedule(game_dir)
        except OSError:
            pass
        cache[key] = sched
        return sched

    def _dos_extra_schedule(self, game_dir):
        """部分老游戏启动后停在音效卡设置、磁盘提示或问答画面，需要按特定键继续。"""
        try:
            # 欢乐幸福人：启动时询问 "Play music from Roland compatibles ?"
            h0 = game_dir / "HAPPY0.EXE"
            if h0.is_file() and b"Play music from Roland compatibles" in h0.read_bytes():
                return [(4.3, "n"), (5.8, "enter")]
        except OSError:
            pass
        try:
            # 魔胎：PLAY.BAT 首先运行交互式音效卡设置 SETUP.EXE（需数字键选择）
            pb = game_dir / "PLAY.BAT"
            if pb.is_file() and (game_dir / "SETUP.EXE").is_file():
                raw = _decode_bat(pb.read_bytes())
                names = [ln.strip().lower() for ln in raw.replace("\r", "\n").split("\n")]
                if "setup" in names or "setup.exe" in names:
                    return [(4.2, "1"), (5.7, "enter")]
        except OSError:
            pass
        # 灰石传奇魔界之泉：启动时播放带 "Crack By Tommy Leung" 的 FLI 破解动画，需按键跳过
        if (game_dir / "BGS.COM").is_file() and (game_dir / "MAIN.EXE").is_file():
            return [(4.0, "enter"), (5.6, "space")]
        # 勇者斗恶龙2（Dragon Fighter II 汉化版）：启动提示"请插入第一张磁片"，按键即可继续
        if (game_dir / "DF2.EXE").is_file() and (game_dir / "D2.EXE").is_file():
            return [(4.3, "enter"), (6.0, "enter")]
        return None

    def _dos_needs_key(self, game):
        return bool(self._dos_key_schedule(game))

    def _dos_key_worker(self, session, schedule=None):
        """在 DOS 游戏启动后向模拟器窗口注入按键，跳过等待按键/声音设置画面。"""
        if not IS_WINDOWS:
            return
        try:
            user32 = ctypes.windll.user32
        except Exception:
            return
        keys_map = {
            "enter": (0x0D, 0x1C, False), "space": (0x20, 0x39, False), "esc": (0x1B, 0x01, False),
            "down": (0x28, 0x50, True), "up": (0x26, 0x48, True), "left": (0x25, 0x4B, True),
            "right": (0x27, 0x4D, True), "tab": (0x09, 0x0F, False),
            "n": (0x4E, 0x31, False), "y": (0x59, 0x15, False),
            "1": (0x31, 0x02, False), "2": (0x32, 0x03, False), "3": (0x33, 0x04, False),
        }
        if not schedule:
            schedule = [(4.0, "enter"), (5.6, "space")]

        def key(vk, scan, ext, down=True):
            try:
                flags = (1 if ext else 0) | (0 if down else 2)
                user32.keybd_event(vk, scan, flags, 0)
            except Exception:
                pass

        def press(name):
            vk, sc, ext = keys_map.get(name, keys_map["enter"])
            key(vk, sc, ext, True)
            time.sleep(0.09)
            key(vk, sc, ext, False)

        def alive():
            with self.lock:
                return self.session is session and not session.get("stop_requested")

        def ensure_focus():
            pid = session.get("pid")
            for _ in range(6):
                if not alive():
                    return False
                try:
                    for hwnd in _find_windows(pid=pid):
                        _set_foreground(hwnd)
                    fg = user32.GetForegroundWindow()
                    fg_pid = wt.DWORD()
                    if fg:
                        user32.GetWindowThreadProcessId(fg, ctypes.byref(fg_pid))
                    if fg_pid.value == pid:
                        return True
                except Exception:
                    pass
                time.sleep(0.35)
            return False

        start = time.time()
        for delay, name in schedule:
            wait = start + delay - time.time()
            if wait > 0:
                time.sleep(wait)
            if not alive():
                return
            proc = session.get("proc")
            if proc is None or proc.poll() is not None:
                return
            if not ensure_focus():
                continue
            try:
                if name == "enter":
                    key(0x12, 0x38, False, True)   # Alt 解除前台锁定
                    key(0x12, 0x38, False, False)
                    time.sleep(0.12)
                press(name)
            except Exception:
                pass

    # --------------------------------------------------------------- launch
    def public_session(self, session):
        if not session:
            return None
        return {
            "id": session["id"], "game_id": session["game_id"], "title": session["title"],
            "platform": session["platform"], "cover_path": session["cover_path"],
            "cover_url": f"/api/cover/{session['game_id']}" if session["cover_path"] else None,
            "core": session["core"], "core_name": session["core_name"],
            "status": session["status"], "started_at": session["started_at"],
            "started_ts": session["started_ts"],
            "elapsed": max(0, int(time.time() - session["started_ts"])),
        }

    def get_state(self):
        with self.lock:
            return {"active": self.public_session(self.session), "last": self.last}

    def launch(self, game_id, core_override=None):
        with self.lock:
            if self.session is not None:
                raise LaunchError("已有游戏正在运行，请先结束当前游戏", code="busy",
                                  extra={"active": self.public_session(self.session)})
            settings0 = load_settings()
            if ps.resolve_retroarch(settings0) is None:
                if IS_WINDOWS:
                    raise LaunchError("RetroArch 运行时缺失，请重新安装或恢复 runtime/retroarch", code="no_runtime")
                raise LaunchError(
                    "未找到 RetroArch：请先安装系统 RetroArch（apt/dnf/pacman/flatpak），"
                    "或在「设置 → 画面与声音」指定 RetroArch 可执行文件路径。", code="no_runtime")
            conn = get_conn()
            try:
                row = conn.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
            finally:
                conn.close()
            if row is None:
                raise LaunchError("游戏不存在", code="not_found")
            game = dict(row)
            if game.get("platform") in EXTERNAL_PLATFORMS:
                return self._launch_external(game)
            plat = PLATFORM_BY_ID.get(game["platform"], {})
            allowed = plat.get("cores", [])
            core = core_override if core_override in allowed else (game["core"] if game["core"] in allowed else (allowed[0] if allowed else ""))
            if not core or core not in CORE_INFO:
                raise LaunchError("该平台尚未配置模拟核心", code="no_core")
            if not self.core_installed(core):
                raise LaunchError(f"模拟核心「{CORE_INFO[core]['name']}」尚未安装", code="missing_core",
                                  extra={"core": core, "core_name": CORE_INFO[core]["name"]})
            settings = load_settings()
            stage_bios(get_rom_roots(settings), self.logger)
            self.write_retroarch_config(settings)
            self.ensure_core_options()
            alias_path = self.prepare_alias(game)
            sid = uuid.uuid4().hex[:12]
            # Candidate cores for automatic fallback when the default core rejects the ROM.
            if core_override:
                candidates = [core]
            else:
                candidates = [core] + [c for c in allowed
                                       if c != core and c in CORE_INFO and self.core_installed(c)]
            now = datetime.now()
            session = {
                "id": sid, "game_id": game["id"], "title": game["title"], "platform": game["platform"],
                "cover_path": game["cover_path"], "core": core, "core_name": CORE_INFO[core]["name"],
                "status": "starting", "started_at": now.isoformat(timespec="seconds"),
                "started_ts": time.time(), "pid": None, "proc": None, "log_path": "",
                "alias_path": alias_path, "candidates": candidates, "candidate_idx": 0,
            }
            try:
                self._spawn(session, core)
            except Exception as e:
                raise LaunchError(f"无法启动 RetroArch：{e}", code="spawn_failed")
            self.session = session
            self.last = None
            if game.get("platform") == "dos":
                sched = self._dos_key_schedule(game)
                if sched:
                    threading.Thread(target=self._dos_key_worker, args=(session, sched), daemon=True).start()
            threading.Thread(target=self._monitor, args=(session,), daemon=True).start()
            return self.public_session(session)

    # ------------------------------------------------------ 外部游戏启动（Windows / Steam / 串流）
    def _launch_external(self, game):
        plat = game["platform"]
        labels = {"windows": "Windows 原生程序", "steam": "Steam 客户端", "stream": "串流启动"}
        sid = uuid.uuid4().hex[:12]
        now = datetime.now()
        session = {
            "id": sid, "game_id": game["id"], "title": game["title"], "platform": plat,
            "cover_path": game["cover_path"], "core": plat, "core_name": labels.get(plat, plat),
            "status": "starting", "started_at": now.isoformat(timespec="seconds"),
            "started_ts": time.time(), "pid": None, "proc": None, "log_path": "",
            "alias_path": "", "candidates": [], "candidate_idx": 0, "external": True,
            "stop_requested": False, "game_pids": [],
        }
        if plat == "windows":
            if not IS_WINDOWS:
                raise LaunchError("当前系统不支持 Windows 原生程序", code="unsupported_platform")
            self._start_windows_process(session, game)
            target = self._monitor_external
        elif plat == "steam":
            if not IS_WINDOWS:
                raise LaunchError("当前系统不支持 Steam 启动（Linux 版请使用串流/自定义启动器）", code="unsupported_platform")
            self._start_steam(session, game)
            target = self._monitor_steam
        else:
            self._start_stream(session, game)
            target = self._monitor_external
        self.session = session
        self.last = None
        threading.Thread(target=target, args=(session,), daemon=True).start()
        return self.public_session(session)

    def _start_windows_process(self, session, game, exe=None, args=None, cwd=None):
        exe = (exe if exe is not None else game.get("launch_exe") or "").strip()
        if not exe or not os.path.isfile(exe):
            raise LaunchError("启动程序不存在，可能已被移动或删除：" + (exe or "未配置启动程序"), code="missing_exe")
        arg_str = args if args is not None else (game.get("launch_args") or "")
        arg_list = _split_args(arg_str)
        use_cwd = (cwd if cwd is not None else game.get("launch_cwd") or "").strip()
        if not use_cwd or not os.path.isdir(use_cwd):
            use_cwd = str(Path(exe).parent)
        ext_low = Path(exe).suffix.lower()
        cmd = [exe] + arg_list
        if IS_WINDOWS:
            if ext_low in (".bat", ".cmd"):
                cmd = ["cmd.exe", "/c", exe] + arg_list
        else:
            if not os.access(exe, os.X_OK):
                if ext_low in (".sh", ".bash"):
                    cmd = ["/bin/sh", exe] + arg_list
                else:
                    raise LaunchError(f"启动程序没有可执行权限（chmod +x）：{exe}", code="not_executable")
        self.logger.info("launch external game=%s exe=%s args=%s", session["title"], exe, arg_list)
        try:
            proc = subprocess.Popen(
                cmd, cwd=use_cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **ps.popen_kwargs(new_group=True),
            )
        except Exception as e:
            raise LaunchError(f"无法启动程序：{e}", code="spawn_failed")
        with self.lock:
            session["proc"] = proc
            session["pid"] = proc.pid
            session["game_dir"] = str(Path(exe).parent)

    def _start_steam(self, session, game):
        settings = load_settings()
        steam_dir = ext.detect_steam_dir(settings)
        steam_exe = ext.steam_exe_path(steam_dir)
        appid = game.get("steam_appid")
        if not appid:
            raise LaunchError("该条目缺少 Steam AppID", code="bad_steam")
        if not steam_exe:
            raise LaunchError("未检测到 Steam 客户端，请先安装 Steam，或在「设置 → Steam 游戏」中指定 Steam 安装目录", code="no_steam")
        install_dir = (game.get("launch_exe") or "").strip()
        if not install_dir or not os.path.isdir(install_dir):
            raise LaunchError("未找到该 Steam 游戏的安装目录，请确认游戏已完整安装，然后重新扫描游戏库", code="missing_exe")
        self.logger.info("launch steam game=%s appid=%s dir=%s", session["title"], appid, install_dir)
        try:
            subprocess.Popen(
                [steam_exe, "-applaunch", str(appid)], cwd=steam_dir,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **ps.popen_kwargs(new_group=True),
            )
        except Exception as e:
            raise LaunchError(f"无法启动 Steam 客户端：{e}", code="spawn_failed")
        session["steam_install_dir"] = install_dir
        session["steam_appid"] = appid

    def _start_stream(self, session, game):
        cmd = (game.get("launch_exe") or "").strip()
        if not cmd:
            raise LaunchError("未配置串流启动命令", code="missing_exe")
        if "://" in cmd:
            if not ps.open_url(cmd):
                raise LaunchError("无法打开串流地址", code="spawn_failed")
            with self.lock:
                session["proc"] = None
                session["status"] = "running"
            return
        self._start_windows_process(session, game, exe=cmd, args=game.get("launch_args") or "",
                                     cwd=game.get("launch_cwd") or "")

    def _wait_game_processes(self, session, prefix, since, root_pid, timeout):
        """等待游戏目录下出现本次启动后新拉起的进程（引导器退出后真正的游戏进程）。"""
        if not prefix:
            return []
        end = time.time() + timeout
        while True:
            if session.get("stop_requested"):
                return []
            pids = [p for p in ext.find_processes_under(prefix, since_ts=since) if p != root_pid]
            if pids:
                return pids
            if time.time() >= end:
                return []
            time.sleep(0.3)

    def _monitor_game_pids(self, session, prefix, since, pids, root_pid):
        """引导器退出后继续监控它拉起的游戏进程，直到全部退出。"""
        with self.lock:
            session["game_pids"] = pids
            session["pid"] = pids[0]
            session["status"] = "running"
        while True:
            if session.get("stop_requested"):
                self._close_pids(session.get("game_pids") or pids, wait_seconds=4.0, prefix=prefix)
                break
            cur = [p for p in ext.find_processes_under(prefix, since_ts=since) if p != root_pid]
            if not cur:
                break
            with self.lock:
                session["game_pids"] = cur
                session["pid"] = cur[0]
            time.sleep(0.6)
        self._finish(session, "ok", None)

    def _monitor_external(self, session):
        """监控本地 Windows 程序 / 串流程序进程。

        许多 Windows 游戏的启动程序只是引导器（例如 ff7remake.exe 会拉起
        End\\Binaries\\Win64\\ff7remake_.exe 后自己退出）。因此不能只看直接启动的进程：
        引导器退出后还要继续跟踪游戏目录下本次启动后新出现的进程，直到它们退出才判定游戏结束。
        """
        proc = session.get("proc")
        if proc is None:
            # URL 方式启动（如 steam://），无本地进程可监控，保持会话直到用户结束
            with self.lock:
                session["status"] = "running"
            while not session.get("stop_requested"):
                time.sleep(0.4)
            self._finish(session, "ok", None)
            return
        prefix = session.get("game_dir") or ""
        since = session["started_ts"]
        # 启动确认窗口：程序若在 1.2 秒内以非零代码退出，视为启动失败
        end = time.time() + 1.2
        while time.time() < end:
            if proc.poll() is not None or session.get("stop_requested"):
                break
            time.sleep(0.1)
        if session.get("stop_requested"):
            self._close_process_tree(proc, 2.5)
            self._finish(session, "ok", None)
            return
        code = proc.poll()
        if code is not None:
            # 引导器已退出：给它一点时间让真正的游戏进程出现（启动较慢的游戏可能还在加载）
            pids = self._wait_game_processes(session, prefix, since, proc.pid, 5.0 if code not in (0, None) else 8.0)
            if pids:
                self._monitor_game_pids(session, prefix, since, pids, proc.pid)
                return
            if code not in (0, None):
                self._finish(session, "error", f"程序启动后立即退出（代码 {code}），请确认该程序可在本机直接运行")
            else:
                self._finish(session, "ok", None)
            return
        with self.lock:
            session["status"] = "running"
        tick = 0
        while proc.poll() is None:
            if session.get("stop_requested"):
                self._close_process_tree(proc, 3.0)
                break
            tick += 1
            if tick % 3 == 0 and prefix:
                # 定期记录本次启动拉起的子进程（引导器场景），便于停止/置前与退出后继续跟踪
                pids = [p for p in ext.find_processes_under(prefix, since_ts=since) if p != proc.pid]
                if pids:
                    with self.lock:
                        session["game_pids"] = pids
                        session["saw_children"] = True
            time.sleep(0.4)
        if session.get("stop_requested"):
            self._finish(session, "ok", None)
            return
        duration = time.time() - session["started_ts"]
        code = proc.poll()
        # 引导器退出：若游戏目录下仍有本次启动拉起的游戏进程在运行，则继续监控直到它们退出；
        # 普通程序（运行期间从未出现子进程）退出即视为游戏结束，无需等待
        if session.get("saw_children"):
            pids = self._wait_game_processes(session, prefix, since, proc.pid, 8.0)
        else:
            pids = self._wait_game_processes(session, prefix, since, proc.pid, 0.6)
        if pids:
            self._monitor_game_pids(session, prefix, since, pids, proc.pid)
            return
        if code not in (0, None) and duration < 5:
            self._finish(session, "error", f"程序异常退出（代码 {code}）")
        else:
            self._finish(session, "ok", None)

    def _monitor_steam(self, session):
        """等待 Steam 启动游戏进程（按安装目录匹配 exe），并监控其退出。"""
        install_dir = session.get("steam_install_dir") or ""
        start = time.time()
        pids = []
        while time.time() - start < 120.0:
            if session.get("stop_requested"):
                self._finish(session, "ok", None)
                return
            pids = ext.find_processes_under(install_dir)
            if pids:
                break
            time.sleep(1.0)
        if not pids:
            if session.get("stop_requested"):
                self._finish(session, "ok", None)
            else:
                self._finish(session, "error", "未能检测到 Steam 游戏进程。请确认 Steam 已登录，并且该游戏可以正常启动。")
            return
        with self.lock:
            session["game_pids"] = pids
            session["pid"] = pids[0]
            session["status"] = "running"
        while True:
            if session.get("stop_requested"):
                self._close_pids(session.get("game_pids") or pids, wait_seconds=4.0, prefix=install_dir)
                break
            cur = ext.find_processes_under(install_dir)
            if not cur:
                break
            with self.lock:
                session["game_pids"] = cur
                session["pid"] = cur[0]
            time.sleep(1.0)
        self._finish(session, "ok", None)

    def _close_pids(self, pids, wait_seconds=4.0, prefix=None):
        """优雅关闭一组进程（先 WM_CLOSE，再 taskkill /T，最后 /F 强制）。"""
        for pid in pids or []:
            if IS_WINDOWS:
                try:
                    for hwnd in _find_windows(pid=pid):
                        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                except Exception:
                    pass
            ext.taskkill_tree(pid, force=False)
        end = time.time() + wait_seconds
        while time.time() < end:
            alive = ext.find_processes_under(prefix) if prefix else []
            if not alive:
                return
            time.sleep(0.2)
        targets = ext.find_processes_under(prefix) if prefix else (pids or [])
        for pid in targets:
            ext.taskkill_tree(pid, force=True)

    def _close_process_tree(self, proc, wait_seconds=2.5):
        """关闭外部原生程序：先向其窗口发送 WM_CLOSE，超时后结束进程树。"""
        if proc is None or proc.poll() is not None:
            return
        if IS_WINDOWS:
            try:
                for hwnd in _find_windows(pid=proc.pid):
                    ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
            end = time.time() + wait_seconds
            while time.time() < end:
                if proc.poll() is not None:
                    return
                time.sleep(0.1)
        ext.taskkill_tree(proc.pid, force=False)
        try:
            proc.wait(timeout=1.0)
        except Exception:
            ext.taskkill_tree(proc.pid, force=True)
            try:
                proc.kill()
            except Exception:
                pass

    def _spawn(self, session, core):
        """Spawn RetroArch for the given core and update the session in place."""
        log_path = LOGS_DIR / f"session_{session['id']}_{core}.log"
        if log_path.exists():
            try:
                os.remove(log_path)
            except OSError:
                pass
        hotkeys = self.hotkeys_path()
        if not hotkeys.is_file():
            self.write_hotkeys_config()
        settings = load_settings()
        ra = ps.resolve_retroarch(settings)
        if ra is None:
            raise LaunchError("RetroArch 运行时缺失", code="no_runtime")
        prefix, env_extra = ps.retroarch_launch_spec(ra)
        cmd = [
            *prefix, "--config", str(RETROARCH_CFG),
            "--appendconfig", str(hotkeys),
            "-L", str(self.core_path(core)),
            "--verbose", "--log-file", str(log_path),
            session["alias_path"],
        ]
        use_cwd = str(Path(ra).parent) if Path(ra).parent.is_dir() else str(RETROARCH_DIR)
        env = None
        if env_extra:
            env = dict(os.environ)
            env.update(env_extra)
        self.logger.info("launch game=%s core=%s alias=%s exe=%s", session["title"], core, session["alias_path"], ra)
        proc = subprocess.Popen(
            cmd, cwd=use_cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
            **ps.popen_kwargs(new_group=True),
        )
        with self.lock:
            session["core"] = core
            session["core_name"] = CORE_INFO[core]["name"]
            session["proc"] = proc
            session["pid"] = proc.pid
            session["log_path"] = str(log_path)
            session["status"] = "starting"
            session["stop_requested"] = False
        return proc

    def _next_candidate(self, session):
        cands = session.get("candidates") or []
        idx = session.get("candidate_idx", 0) + 1
        while idx < len(cands):
            c = cands[idx]
            session["candidate_idx"] = idx
            if self.core_installed(c):
                return c
            idx += 1
        session["candidate_idx"] = len(cands)
        return None

    def _finish(self, session, status, error=None):
        proc = session["proc"]
        try:
            code = proc.poll()
        except Exception:
            code = None
        duration = max(0, int(time.time() - session["started_ts"]))
        ended_at = datetime.now().isoformat(timespec="seconds")
        self.logger.info("session end id=%s status=%s duration=%ss code=%s error=%s",
                         session["id"], status, duration, code, error)
        save_slots = ""
        if not session.get("external"):
            try:
                from saves import session_slot_summary
                save_slots = session_slot_summary(session["game_id"])
            except Exception as e:
                self.logger.warning("collect save slots failed: %s", e)
        conn = get_conn()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO play_history (game_id,title,platform,cover_path,started_at,ended_at,duration_sec,core,status,error,save_slots) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (session["game_id"], session["title"], session["platform"], session["cover_path"],
                     session["started_at"], ended_at, duration, session["core"], status, error, save_slots),
                )
                if status == "ok" and duration >= 2:
                    conn.execute(
                        "UPDATE games SET play_count=play_count+1, total_play_sec=total_play_sec+?, last_played=? WHERE id=?",
                        (duration, ended_at, session["game_id"]),
                    )
        except Exception as e:
            self.logger.warning("session db update failed: %s", e)
        finally:
            conn.close()
        result = {
            "id": session["id"], "game_id": session["game_id"], "title": session["title"],
            "platform": session["platform"], "cover_path": session["cover_path"],
            "cover_url": f"/api/cover/{session['game_id']}" if session["cover_path"] else None,
            "core": session["core"], "core_name": session["core_name"], "status": status,
            "error": error, "duration_sec": duration, "started_at": session["started_at"],
            "ended_at": ended_at, "exit_code": code, "save_slots": save_slots,
        }
        with self.lock:
            if self.session is session:
                self.session = None
            self.last = result
        threading.Thread(target=self._focus_frontend, daemon=True).start()

    def _monitor(self, session):
        while True:
            proc = session["proc"]
            log_path = session["log_path"]
            attempt_started = time.time()
            failed = None
            # Startup verification window.
            deadline = attempt_started + 4.0
            while time.time() < deadline:
                if proc.poll() is not None:
                    if session.get("stop_requested"):
                        self._finish(session, "ok", None)
                        return
                    text = read_log_tail(log_path)
                    fatal, errors = analyze_log(text)
                    failed = fatal or ("模拟器意外退出" + (f"：{errors[-1]}" if errors else ""))
                    break
                time.sleep(0.2)
            if session.get("stop_requested"):
                self._close_process(proc, 1.5)
                self._finish(session, "ok", None)
                return
            if failed is None:
                text = read_log_tail(log_path)
                fatal, errors = analyze_log(text)
                if not fatal and _load_failed(text):
                    # retro_load_game() returned false: RetroArch keeps its error dialog open.
                    fatal = "模拟核心无法加载该 ROM"
                if fatal:
                    self._close_process(proc, 1.5)
                    failed = fatal + (f"（{errors[-1]}）" if errors else "")
            if failed is None:
                session["status"] = "running"
                # Extended watch: big cores may fail a few seconds in and leave a dialog open.
                grace_until = time.time() + 6.0
                while time.time() < grace_until:
                    if proc.poll() is not None or session.get("stop_requested"):
                        break
                    if _load_failed(read_log_tail(log_path)):
                        self._close_process(proc, 1.5)
                        failed = "模拟核心无法加载该 ROM"
                        break
                    time.sleep(0.3)
                if failed is None and not session.get("stop_requested") and proc.poll() is None:
                    # 启动成功：主动把模拟器全屏窗口切到前台，避免被启动器窗口遮挡
                    self._bring_game_front(session)
                    break  # running normally
            if failed is not None and not session.get("stop_requested"):
                nxt = self._next_candidate(session)
                if nxt:
                    self.logger.warning("core %s failed (%s); auto fallback to %s", session["core"], failed, nxt)
                    try:
                        self._spawn(session, nxt)
                        continue
                    except Exception as e:
                        self._finish(session, "error", f"{failed}（回退核心启动失败：{e}）")
                        return
                self._finish(session, "error", failed)
                return
            if session.get("stop_requested") or proc.poll() is not None:
                break
        proc = session["proc"]
        log_path = session["log_path"]
        while proc.poll() is None:
            time.sleep(0.5)
        duration = time.time() - session["started_ts"]
        if session.get("stop_requested"):
            self._finish(session, "ok", None)
            return
        text = read_log_tail(log_path)
        fatal, errors = analyze_log(text)
        code = proc.poll()
        if fatal and duration < 8:
            self._finish(session, "error", fatal + (f"（{errors[-1]}）" if errors else ""))
        elif code not in (0, None) and duration < 5:
            self._finish(session, "error", f"模拟器异常退出（代码 {code}）" + (f"：{errors[-1]}" if errors else ""))
        else:
            self._finish(session, "ok", None)

    def _close_process(self, proc, wait_seconds=2.5):
        if proc.poll() is not None:
            return
        if IS_WINDOWS:
            try:
                for hwnd in _find_windows(pid=proc.pid):
                    ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
            end = time.time() + wait_seconds
            while time.time() < end:
                if proc.poll() is not None:
                    return
                time.sleep(0.1)
        else:
            ps.terminate_process(proc, force=False, wait=wait_seconds)
            return
        try:
            proc.terminate()
        except Exception:
            pass
        try:
            proc.wait(timeout=1.5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def stop_session(self):
        with self.lock:
            session = self.session
            if session:
                session["stop_requested"] = True
        if not session:
            return {"ok": False, "error": "当前没有运行中的游戏"}
        if session.get("external"):
            if session.get("platform") == "steam":
                prefix = session.get("steam_install_dir") or ""
                pids = session.get("game_pids") or ext.find_processes_under(prefix)
                if pids:
                    self._close_pids(pids, wait_seconds=4.0, prefix=prefix)
            elif session.get("proc") is not None or session.get("game_pids"):
                proc = session.get("proc")
                if proc is not None:
                    self._close_process_tree(proc, 3.0)
                gp = session.get("game_pids") or []
                if gp:
                    self._close_pids(gp, wait_seconds=3.0, prefix=session.get("game_dir") or None)
            # URL 串流会话与 Steam 启动中的会话由监控线程在 stop_requested 后结束
            return {"ok": True}
        self._close_process(session["proc"], 3.0)
        return {"ok": True}

    def _bring_game_front(self, session):
        """启动成功后把游戏窗口切到前台（异步，带一次延迟重试）。"""
        if not IS_WINDOWS:
            return
        proc = session.get("proc")

        def _worker():
            for delay in (0.0, 1.2):
                if delay:
                    time.sleep(delay)
                with self.lock:
                    if self.session is not session or session.get("stop_requested"):
                        return
                if proc is not None and proc.poll() is not None:
                    return
                try:
                    pids = [session.get("pid")] + list(session.get("game_pids") or [])
                    for pid in pids:
                        if not pid:
                            continue
                        for hwnd in _find_windows(pid=pid):
                            if _set_foreground(hwnd):
                                return
                except Exception:
                    pass

        try:
            threading.Thread(target=_worker, daemon=True).start()
        except Exception:
            pass

    def _focus_frontend(self):
        if not IS_WINDOWS:
            return
        try:
            for delay in (0.4, 0.9):
                time.sleep(delay)
                for hwnd in _find_windows(title_substr="RetroX Win"):
                    if _set_foreground(hwnd):
                        return
        except Exception:
            pass

    def focus_game(self):
        if not IS_WINDOWS:
            return {"ok": False}
        with self.lock:
            session = self.session
        if not session:
            return {"ok": False}
        pids = [session.get("pid")] + list(session.get("game_pids") or [])
        for attempt in range(2):
            for pid in pids:
                if not pid:
                    continue
                try:
                    for hwnd in _find_windows(pid=pid):
                        if _set_foreground(hwnd):
                            return {"ok": True}
                except Exception:
                    pass
            if attempt == 0:
                time.sleep(0.2)
        return {"ok": False}

    def focus_frontend_api(self):
        self._focus_frontend()
        return {"ok": True}
