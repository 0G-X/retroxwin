# -*- coding: utf-8 -*-
"""Paths, settings and logging for RetroX Win."""
import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platform_support import IS_WINDOWS, IS_LINUX, default_data_dir, RETROARCH_BIN_NAME

APP_NAME = "RetroX Win"
APP_VERSION = "1.0.8"
PORT = 19876

FROZEN = getattr(sys, "frozen", False)


def app_root():
    if FROZEN:
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_root():
    if FROZEN and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return app_root()


ROOT = app_root()
RES = resource_root()
# 支持通过 --data-dir / RETROX_DATA_DIR 指定独立的数据目录（便于测试或同时运行多个实例）
_env_data = os.environ.get("RETROX_DATA_DIR", "").strip()
# Windows 默认使用程序目录旁的 data/（便携）；Linux 默认使用 XDG 数据目录（AppImage 挂载点只读）
DATA_DIR = Path(_env_data).expanduser().resolve() if _env_data else default_data_dir(ROOT)
RUNTIME_DIR = (ROOT / "runtime") if IS_WINDOWS else (DATA_DIR / "runtime")
# 使用独立数据目录（或 Linux 的 XDG 数据目录）时，配置与 ROM 联接也放到数据目录，避免互相覆盖
STATE_RUNTIME_DIR = (DATA_DIR / "runtime") if (_env_data or not IS_WINDOWS) else RUNTIME_DIR
WEB_DIR = RES / "web"
RETROARCH_DIR = RUNTIME_DIR / "retroarch"
RETROARCH_EXE = RETROARCH_DIR / RETROARCH_BIN_NAME
CORES_DIR = RETROARCH_DIR / "cores"
DOWNLOAD_DIR = RUNTIME_DIR / "downloads"
SYSTEM_DIR = DATA_DIR / "system"
SAVES_DIR = DATA_DIR / "saves"
STATES_DIR = DATA_DIR / "states"
SHOTS_DIR = DATA_DIR / "screenshots"
LOGS_DIR = DATA_DIR / "logs"
LINK_JUNCTION = STATE_RUNTIME_DIR / "romlinks"
DB_PATH = DATA_DIR / "retrox.db"
SETTINGS_PATH = DATA_DIR / "settings.json"
RETROARCH_CFG = STATE_RUNTIME_DIR / "retroarch.cfg"
BROWSER_PROFILE = DATA_DIR / "browser-profile"

DEFAULT_VIDEO_DRIVER = "d3d11" if IS_WINDOWS else "gl"
DEFAULT_AUDIO_DRIVER = "wasapi" if IS_WINDOWS else "pulse"

DEFAULT_SETTINGS = {
    "rom_root": "",
    "rom_roots": [],
    "video_driver": DEFAULT_VIDEO_DRIVER,
    "fullscreen": True,
    "video_smooth": False,
    "integer_scale": False,
    "audio_driver": DEFAULT_AUDIO_DRIVER,
    "show_duplicates": False,
    "auto_scan": True,
    "theme": "violet",
    "last_scan": None,
    "last_scan_root": "",
    # Linux 下可手动指定系统 / 便携 RetroArch 可执行文件（留空自动探测）
    "retroarch_path": "",
    # 本地 Windows 游戏 / 串流游戏 / Steam 扩展设置
    "win_dirs": [],
    "win_games": [],
    "stream_games": [],
    "steam_dir": "",
    "steam_cover": True,
    # 界面语言（auto 跟随系统 / zh 简体中文 / en English）与封面自动抓取
    "language": "auto",
    "auto_cover_fetch": True,
    # 外观（dark / light / auto）与首次启动向导
    "appearance": "dark",
    "wizard_done": False,
    # 应用内检查更新：update_feed 可为 http(s) 地址或本地/共享目录的 version.json 路径
    "update_check": True,
    "update_feed": "",
    "update_ignored": "",
}

VALID_VIDEO_DRIVERS = ("d3d11", "gl", "glcore", "vulkan") if IS_WINDOWS else ("gl", "glcore", "vulkan", "wayland")


def ensure_dirs():
    for d in (DATA_DIR, RUNTIME_DIR, STATE_RUNTIME_DIR, RETROARCH_DIR, CORES_DIR, DOWNLOAD_DIR, SYSTEM_DIR,
              SAVES_DIR, STATES_DIR, SHOTS_DIR, LOGS_DIR, BROWSER_PROFILE):
        d.mkdir(parents=True, exist_ok=True)


def detect_rom_root():
    env = os.environ.get("RETROX_ROM_ROOT")
    if env and Path(env).is_dir():
        return str(Path(env))
    candidates = []
    if IS_WINDOWS:
        for drive in ("F:", "G:", "D:", "E:", "H:", "C:"):
            base = Path(drive + "\\")
            if not base.exists():
                continue
            candidates += [base / "ROMS分类下载", base / "ROMS", base / "roms", base / "Roms"]
            try:
                for child in base.iterdir():
                    if child.is_dir() and "rom" in child.name.lower() and child not in candidates:
                        candidates.append(child)
            except OSError:
                pass
    else:
        home = Path.home()
        candidates += [home / n for n in ("ROMs", "roms", "Roms", "ROM", "Games/roms", "Emulation/roms")]
        for mount in (Path("/mnt"), Path("/media"), Path("/run/media")):
            try:
                if not mount.is_dir():
                    continue
                for child in list(mount.iterdir())[:20]:
                    for sub in (child, child / "roms", child / "ROMs"):
                        if sub.is_dir() and "rom" in sub.name.lower():
                            candidates.append(sub)
            except OSError:
                pass
    for c in candidates:
        try:
            if c.is_dir() and any((c / f).is_dir() for f in ("nes", "snes", "gba", "gb", "psx", "fbneo")):
                return str(c)
        except OSError:
            continue
    return ""


def _norm_dir(value):
    if not isinstance(value, str):
        return ""
    d = value.strip().strip('"')
    if not d:
        return ""
    return os.path.normpath(d)


def get_rom_roots(settings=None):
    """返回去重且真实存在的 ROM 根目录列表（兼容旧的单目录 rom_root 设置）。"""
    if settings is None:
        settings = load_settings()
    roots = []
    raw = settings.get("rom_roots")
    candidates = []
    if isinstance(raw, list):
        candidates += raw
    if settings.get("rom_root"):
        candidates.append(settings["rom_root"])
    for item in candidates:
        d = _norm_dir(item)
        if not d or not os.path.isdir(d):
            continue
        if all(os.path.normcase(x) != os.path.normcase(d) for x in roots):
            roots.append(d)
    return roots


def roots_signature(roots):
    return "|".join(roots or [])


def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                settings.update({k: v for k, v in data.items() if k in DEFAULT_SETTINGS})
        except Exception:
            pass
    roots = get_rom_roots(settings)
    if not roots and not _env_data:
        detected = detect_rom_root()
        if detected:
            roots = [detected]
    settings["rom_roots"] = roots
    settings["rom_root"] = roots[0] if roots else ""
    if settings.get("video_driver") not in VALID_VIDEO_DRIVERS:
        settings["video_driver"] = DEFAULT_VIDEO_DRIVER
    if not isinstance(settings.get("retroarch_path"), str):
        settings["retroarch_path"] = ""
    if settings.get("language") not in ("auto", "zh", "en"):
        settings["language"] = "auto"
    if settings.get("appearance") not in ("dark", "light", "auto"):
        settings["appearance"] = "dark"
    if settings.get("theme") not in ("violet", "cyan", "amber", "rose", "emerald"):
        settings["theme"] = "violet"
    return settings


def save_settings(settings):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, SETTINGS_PATH)


_logger = None


def get_logger():
    global _logger
    if _logger is not None:
        return _logger
    ensure_dirs()
    logger = logging.getLogger("retrox")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        fh = RotatingFileHandler(LOGS_DIR / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
        try:
            sh = logging.StreamHandler(sys.stdout)
            sh.setFormatter(fmt)
            logger.addHandler(sh)
        except Exception:
            pass
    _logger = logger
    return logger
