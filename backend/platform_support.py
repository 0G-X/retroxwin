"""Cross-platform helpers for RetroX Win (Windows / Linux).

Keeps every OS-specific operation in one place:
  * XDG / portable data locations
  * subprocess spawn flags and process termination
  * opening files / folders / URLs with the system handler
  * native message boxes and file pickers (Windows APIs vs zenity/kdialog)
  * browser discovery for the app window
  * RetroArch executable / cores / info directory discovery
  * memory information for diagnostics
"""
import ctypes
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

IS_WINDOWS = os.name == "nt"
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"
PLATFORM = "windows" if IS_WINDOWS else ("linux" if IS_LINUX else sys.platform)

CORE_SUFFIX = ".dll" if IS_WINDOWS else ".so"
RETROARCH_BIN_NAME = "retroarch.exe" if IS_WINDOWS else "retroarch"


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
def home_dir():
    try:
        return Path.home()
    except Exception:
        return Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or ".")


def xdg_data_home():
    base = (os.environ.get("XDG_DATA_HOME") or "").strip()
    return Path(base).expanduser() if base else home_dir() / ".local" / "share"


def xdg_config_home():
    base = (os.environ.get("XDG_CONFIG_HOME") or "").strip()
    return Path(base).expanduser() if base else home_dir() / ".config"


def xdg_cache_home():
    base = (os.environ.get("XDG_CACHE_HOME") or "").strip()
    return Path(base).expanduser() if base else home_dir() / ".cache"


def default_data_dir(app_root, app_folder="retroxwin"):
    """Default writable data directory: portable data/ on Windows, XDG on Linux."""
    if IS_WINDOWS:
        return Path(app_root) / "data"
    return xdg_data_home() / app_folder


# ---------------------------------------------------------------------------
# Subprocess helpers
# ---------------------------------------------------------------------------
def popen_kwargs(new_group=True):
    if IS_WINDOWS:
        kw = {}
        if new_group:
            kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        return kw
    return {"start_new_session": True} if new_group else {}


def no_window_kwargs():
    if IS_WINDOWS:
        return {"creationflags": 0x08000000}
    return {}


def kill_pid(pid, force=True, timeout=8):
    """Terminate a single process (and its tree on Windows)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return
    if IS_WINDOWS:
        args = ["taskkill", "/PID", str(pid), "/T"] + (["/F"] if force else [])
        try:
            subprocess.run(args, capture_output=True, timeout=timeout,
                           creationflags=0x08000000)
        except Exception:
            pass
        return
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.kill(pid, sig)
    except OSError:
        pass


def kill_process_group(pid, force=False, timeout=5):
    """Terminate a process started in its own session/group (Linux) or tree (Windows)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return
    if IS_WINDOWS:
        kill_pid(pid, force=force, timeout=timeout)
        return
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        pgid = os.getpgid(pid)
        # 仅当目标进程位于独立进程组时才整组结束，避免误杀当前服务所在的进程组
        if pgid != os.getpgrp():
            os.killpg(pgid, sig)
            return
    except OSError:
        pass
    try:
        os.kill(pid, sig)
    except OSError:
        pass


def terminate_process(proc, force=False, wait=1.5):
    """Best-effort graceful termination of a Popen object, then force kill."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
    except Exception:
        return
    if IS_WINDOWS:
        kill_pid(proc.pid, force=force)
        return
    try:
        kill_process_group(proc.pid, force=force)
    except Exception:
        pass
    try:
        proc.wait(timeout=wait)
        return
    except Exception:
        pass
    try:
        kill_process_group(proc.pid, force=True)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Opening paths / URLs
# ---------------------------------------------------------------------------
def open_path(path, select=False):
    """Open a file or folder with the system default handler.

    ``select`` requests revealing a file in its folder (Explorer on Windows,
    the parent folder in the system file manager on Linux).
    """
    p = str(path)
    if not p:
        return False
    if IS_WINDOWS:
        try:
            if os.path.isdir(p):
                os.startfile(p)
            elif select:
                # explorer 要求 /select, 与带引号的路径紧连，否则路径含空格时会打开默认目录
                subprocess.Popen(f'explorer /select,"{p}"')
            else:
                os.startfile(p)
            return True
        except Exception:
            return False
    target = p
    if select and os.path.isfile(p):
        target = str(Path(p).parent)
    opener = "open" if IS_MAC else "xdg-open"
    exe = shutil.which(opener)
    if exe:
        try:
            subprocess.Popen([exe, target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             **popen_kwargs())
            return True
        except Exception:
            pass
    try:
        import webbrowser
        if os.path.isabs(target):
            return bool(webbrowser.open(Path(target).as_uri()))
    except Exception:
        pass
    return False


def open_url(url):
    """Open a URL in the default browser."""
    if not url:
        return False
    if IS_WINDOWS:
        try:
            os.startfile(url)
            return True
        except Exception:
            pass
    try:
        import webbrowser
        return bool(webbrowser.open(url))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Native dialogs
# ---------------------------------------------------------------------------
def _run_dialog(cmd, timeout=300):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return r.returncode, (r.stdout or b"").decode("utf-8", errors="replace").strip()
    except Exception:
        return -1, ""


def message_box(text, title, buttons="ok"):
    """Show a native message box.

    buttons: "ok" or "yesnocancel".
    Returns "ok", "yes", "no" or "cancel".
    """
    if IS_WINDOWS:
        flags = 0x00000020 | 0x00000100 | 0x00040000
        if buttons == "yesnocancel":
            flags |= 0x00000003  # MB_YESNOCANCEL
        else:
            flags |= 0x00000000  # MB_OK
        try:
            res = ctypes.windll.user32.MessageBoxW(0, text, title, flags)
        except Exception:
            return "cancel" if buttons == "yesnocancel" else "ok"
        if buttons == "yesnocancel":
            return {6: "yes", 7: "no"}.get(res, "cancel")
        return "ok"
    if buttons == "yesnocancel":
        if shutil.which("kdialog"):
            code, _ = _run_dialog(["kdialog", "--title", title, "--yesnocancel", text])
            return {0: "yes", 1: "no", 2: "cancel"}.get(code, "cancel")
        if shutil.which("zenity"):
            code, _ = _run_dialog([
                "zenity", "--question", "--title", title, "--text", text,
                "--ok-label", "是 / Yes", "--cancel-label", "否 / No",
            ])
            return "yes" if code == 0 else ("no" if code == 1 else "cancel")
        return "cancel"
    if shutil.which("zenity"):
        _run_dialog(["zenity", "--info", "--title", title, "--text", text])
        return "ok"
    if shutil.which("kdialog"):
        _run_dialog(["kdialog", "--title", title, "--msgbox", text])
        return "ok"
    try:
        print(f"[{title}] {text}")
    except Exception:
        pass
    return "ok"


def pick_path(mode="file", title="选择"):
    """Native file/folder picker. Returns selected path or '' when cancelled/unavailable."""
    if IS_WINDOWS:
        return ""
    if shutil.which("zenity"):
        cmd = ["zenity", "--file-selection", "--title", title]
        if mode == "folder":
            cmd.append("--directory")
        elif mode == "image":
            cmd += ["--file-filter=Images | *.jpg *.jpeg *.png *.webp *.bmp *.gif",
                    "--file-filter=All files | *"]
        code, out = _run_dialog(cmd)
        return out.splitlines()[0].strip() if code == 0 and out else ""
    if shutil.which("kdialog"):
        if mode == "folder":
            cmd = ["kdialog", "--title", title, "--getexistingdirectory", str(home_dir())]
        else:
            cmd = ["kdialog", "--title", title, "--getopenfilename", str(home_dir())]
            if mode == "image":
                cmd += ["Images (*.jpg *.jpeg *.png *.webp *.bmp *.gif)"]
        code, out = _run_dialog(cmd)
        return out.splitlines()[0].strip() if code == 0 and out else ""
    return ""


# ---------------------------------------------------------------------------
# Browser
# ---------------------------------------------------------------------------
def find_browser():
    """Return path to a Chromium-based browser usable in --app mode, or ''."""
    cands = []
    if IS_WINDOWS:
        env = os.environ
        for base in (env.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
                     env.get("PROGRAMFILES", r"C:\Program Files"),
                     env.get("LOCALAPPDATA", "")):
            if not base:
                continue
            cands += [
                os.path.join(base, r"Microsoft\Edge\Application\msedge.exe"),
                os.path.join(base, r"Google\Chrome\Application\chrome.exe"),
            ]
    else:
        names = [
            "microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable",
            "chromium", "chromium-browser", "brave-browser", "vivaldi-stable", "chrome",
        ]
        for n in names:
            w = shutil.which(n)
            if w:
                cands.append(w)
        cands += [
            "/opt/google/chrome/chrome",
            "/opt/microsoft/msedge/msedge",
            "/snap/bin/chromium",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/usr/bin/google-chrome",
        ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


# ---------------------------------------------------------------------------
# RetroArch discovery (Linux: system first, then user-provided portable)
# ---------------------------------------------------------------------------
def is_executable_file(path):
    try:
        p = Path(path)
        if not p.is_file():
            return False
        if IS_WINDOWS:
            return p.suffix.lower() in (".exe", ".bat", ".cmd", ".com")
        return os.access(str(p), os.X_OK)
    except OSError:
        return False


def _runtime_dirs():
    """Return (app_runtime_dir, data_runtime_dir) without importing config at module import."""
    try:
        from config import ROOT, RUNTIME_DIR
        return Path(ROOT) / "runtime", Path(RUNTIME_DIR)
    except Exception:
        return None, None


def retroarch_candidates(settings=None):
    """Ordered candidate RetroArch executables (may not exist)."""
    s = settings or {}
    out = []
    manual = str(s.get("retroarch_path") or "").strip().strip('"')
    if manual:
        p = Path(manual).expanduser()
        if p.is_dir():
            # User picked a folder: look for the executable inside it.
            for name in (RETROARCH_BIN_NAME, "RetroArch.AppImage", "retroarch.AppImage", "AppRun"):
                out.append(p / name)
        else:
            out.append(p)
    app_rt, data_rt = _runtime_dirs()
    dirs = []
    for d in (data_rt, app_rt):
        if d is not None:
            dirs.append(Path(d) / "retroarch")
    for d in dirs:
        if not d.is_dir():
            continue
        for name in (RETROARCH_BIN_NAME, "RetroArch.AppImage", "retroarch.AppImage", "AppRun"):
            out.append(d / name)
        for sub in ("squashfs-root/AppRun", "squashfs-root/usr/bin/retroarch", "usr/bin/retroarch"):
            out.append(d / sub)
        try:
            for f in sorted(d.glob("*.AppImage")) + sorted(d.glob("*/*.AppImage")):
                out.append(f)
        except OSError:
            pass
    if IS_WINDOWS:
        if app_rt is not None:
            out.append(Path(app_rt) / "retroarch" / "retroarch.exe")
        return out
    w = shutil.which("retroarch")
    if w:
        out.append(Path(w))
    out += [
        Path("/usr/bin/retroarch"),
        Path("/usr/local/bin/retroarch"),
        Path("/snap/bin/retroarch"),
        Path("/var/lib/flatpak/exports/bin/org.libretro.RetroArch"),
        home_dir() / ".local" / "bin" / "retroarch",
    ]
    return out


def resolve_retroarch(settings=None):
    """Return the first existing executable RetroArch path, or None."""
    seen = set()
    for c in retroarch_candidates(settings):
        key = str(c)
        if key in seen:
            continue
        seen.add(key)
        if is_executable_file(c):
            return c
    return None


def retroarch_launch_spec(exe):
    """Return (argv_prefix, env_extra) used to launch the resolved RetroArch."""
    p = Path(exe)
    env = {}
    if not IS_WINDOWS and p.suffix.lower() == ".appimage":
        # AppImage without FUSE / in restricted environments
        env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    return [str(p)], env


def retroarch_core_dirs(settings=None):
    """Directories that may contain libretro cores, in search order."""
    dirs = []
    try:
        from config import CORES_DIR, RUNTIME_DIR, ROOT
        dirs.append(Path(CORES_DIR))
        if not IS_WINDOWS:
            rt = Path(RUNTIME_DIR) / "retroarch"
            dirs += [rt / "cores", rt / "squashfs-root" / "usr" / "lib" / "libretro"]
            art = Path(ROOT) / "runtime" / "retroarch"
            dirs += [art / "cores", art / "squashfs-root" / "usr" / "lib" / "libretro"]
    except Exception:
        pass
    if not IS_WINDOWS:
        home = home_dir()
        dirs += [
            home / ".config" / "retroarch" / "cores",
            home / ".var" / "app" / "org.libretro.RetroArch" / "config" / "retroarch" / "cores",
            home / "snap" / "retroarch" / "current" / ".config" / "retroarch" / "cores",
            Path("/usr/lib/libretro"),
            Path("/usr/lib/x86_64-linux-gnu/libretro"),
            Path("/usr/lib64/libretro"),
            Path("/usr/local/lib/libretro"),
        ]
    out = []
    seen = set()
    for d in dirs:
        key = str(d)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def find_core_file(core, settings=None):
    """Locate a libretro core file (``<core>_libretro.dll|.so``) across core dirs."""
    name = f"{core}_libretro{CORE_SUFFIX}"
    for d in retroarch_core_dirs(settings):
        try:
            p = Path(d) / name
            if p.is_file():
                return p
        except OSError:
            continue
    return None


def retroarch_info_dirs():
    """Directories that may hold libretro core info files (Linux only)."""
    if IS_WINDOWS:
        try:
            from config import RETROARCH_DIR
            return [Path(RETROARCH_DIR) / "info"]
        except Exception:
            return []
    out = []
    app_rt, data_rt = _runtime_dirs()
    for d in (data_rt, app_rt):
        if d is not None:
            rt = Path(d) / "retroarch"
            out += [rt / "info", rt / "squashfs-root" / "usr" / "share" / "libretro" / "info"]
    out += [
        Path("/usr/share/libretro/info"),
        Path("/usr/share/retroarch/info"),
        Path("/usr/local/share/libretro/info"),
    ]
    return [d for d in out if d.is_dir()]


def retroarch_autoconfig_dirs():
    if IS_WINDOWS:
        try:
            from config import RETROARCH_DIR
            return [Path(RETROARCH_DIR) / "autoconfig"]
        except Exception:
            return []
    out = []
    app_rt, data_rt = _runtime_dirs()
    for d in (data_rt, app_rt):
        if d is not None:
            rt = Path(d) / "retroarch"
            out += [rt / "autoconfig", rt / "squashfs-root" / "usr" / "share" / "libretro" / "autoconfig"]
    out += [
        Path("/usr/share/libretro/autoconfig"),
        Path("/usr/share/retroarch/autoconfig"),
    ]
    return [d for d in out if d.is_dir()]


# ---------------------------------------------------------------------------
# System info (diagnostics)
# ---------------------------------------------------------------------------
def memory_info():
    """Return {'total_mb': ..., 'available_mb': ...} or {} when unavailable."""
    if IS_WINDOWS:
        try:
            class _MEM(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = _MEM()
            st.dwLength = ctypes.sizeof(_MEM)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return {"total_mb": int(st.ullTotalPhys / 1048576),
                        "available_mb": int(st.ullAvailPhys / 1048576)}
        except Exception:
            return {}
    if IS_LINUX:
        try:
            info = {}
            with open("/proc/meminfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        info["total_mb"] = int(line.split()[1]) // 1024
                    elif line.startswith("MemAvailable:"):
                        info["available_mb"] = int(line.split()[1]) // 1024
            return info
        except Exception:
            return {}
    return {}


def distro_info():
    """Human readable OS name for diagnostics."""
    if IS_LINUX:
        try:
            data = {}
            with open("/etc/os-release", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "=" in line:
                        k, v = line.strip().split("=", 1)
                        data[k] = v.strip().strip('"')
            pretty = data.get("PRETTY_NAME") or data.get("NAME") or ""
            if pretty:
                return pretty
        except Exception:
            pass
    return sys.platform


# ---------------------------------------------------------------------------
# Process enumeration (Linux /proc; Windows implementation lives in external.py)
# ---------------------------------------------------------------------------
def iter_processes_posix():
    """Return [(pid, exe_path)] using /proc on Linux."""
    out = []
    try:
        names = os.listdir("/proc")
    except OSError:
        return out
    for entry in names:
        if not entry.isdigit():
            continue
        try:
            exe = os.readlink(f"/proc/{entry}/exe")
        except OSError:
            continue
        if exe.endswith(" (deleted)"):
            exe = exe[:-10]
        out.append((int(entry), exe))
    return out


_BOOT_TIME = None


def _boot_time():
    global _BOOT_TIME
    if _BOOT_TIME is not None:
        return _BOOT_TIME
    _BOOT_TIME = 0.0
    try:
        with open("/proc/stat", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("btime "):
                    _BOOT_TIME = float(line.split()[1])
                    break
    except Exception:
        pass
    return _BOOT_TIME


def process_creation_time_posix(pid):
    """Return process creation time as Unix seconds, or 0.0 on failure."""
    try:
        raw = Path(f"/proc/{int(pid)}/stat").read_text(encoding="utf-8", errors="ignore")
        idx = raw.rfind(")")
        if idx < 0:
            return 0.0
        fields = raw[idx + 2:].split()
        # fields[0] is state (field 3); starttime is field 22 -> fields[19]
        ticks = int(fields[19])
        hz = os.sysconf("SC_CLK_TCK")
        return _boot_time() + ticks / float(hz)
    except Exception:
        return 0.0
