# -*- coding: utf-8 -*-
"""Diagnostics summary and exportable diagnostic bundle."""
import json
import os
import platform
import re
import shutil
import sys
import zipfile
from datetime import datetime

from config import (
    APP_NAME, APP_VERSION, DATA_DIR, LOGS_DIR, ROOT, FROZEN, SAVES_DIR, STATES_DIR, SHOTS_DIR,
    DB_PATH, SETTINGS_PATH, load_settings, get_logger,
)
from db import get_conn, list_snapshots
import backup as backup_mod
import saves as saves_mod

DIAG_DIR = DATA_DIR / "diagnostics"
logger = get_logger()
_LINE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d+) \[(\w+)\] (.*)$")


def _tail_text(path, max_bytes=400_000):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return f.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


def _memory_mb():
    try:
        import platform_support as ps
        info = ps.memory_info()
        out = {}
        if info.get("total_mb") is not None:
            out["total_mb"] = info.get("total_mb")
        if info.get("available_mb") is not None:
            out["avail_mb"] = info.get("available_mb")
        return out
    except Exception:
        return {}


def _environment():
    import platform_support as ps
    return {
        "app": APP_NAME, "version": APP_VERSION, "frozen": bool(FROZEN),
        "pid": os.getpid(), "python": sys.version.split()[0], "platform": platform.platform(),
        "distro": ps.distro_info(), "os": ps.PLATFORM,
        "machine": platform.machine(), "processor": platform.processor(),
        "cpu_count": os.cpu_count(), "memory": _memory_mb(),
        "root": str(ROOT), "data_dir": str(DATA_DIR), "exe": sys.executable,
    }


def _recent_errors(limit=30):
    text = _tail_text(LOGS_DIR / "app.log", 600_000)
    errors, warnings = [], []
    counts = {"ERROR": 0, "WARNING": 0, "INFO": 0}
    for line in text.splitlines():
        m = _LINE_RE.match(line)
        if not m:
            continue
        ts, level, msg = m.group(1), m.group(2), m.group(3)
        if level in counts:
            counts[level] += 1
        if level == "ERROR":
            errors.append({"time": ts, "level": level, "message": msg[:400]})
        elif level == "WARNING":
            warnings.append({"time": ts, "level": level, "message": msg[:400]})
    items = (errors + warnings)
    items.sort(key=lambda x: x["time"])
    return items[-limit:], counts


def redact_path(p):
    if not isinstance(p, str) or not p.strip():
        return p
    if p.startswith("/"):
        # POSIX: 隐藏用户主目录名，仅保留末级名称
        s = re.sub(r"^(/home/|/Users/)[^/]+", r"\1***", p)
        parts = [x for x in s.split("/") if x]
        if len(parts) > 2:
            return "/" + parts[0] + "/" + parts[1] + "/***/" + parts[-1] if parts[0] in ("home", "Users") else "/***/" + parts[-1]
        return s
    s = re.sub(r"(?i)([a-z]:\\Users\\)[^\\]+", r"\1***", p)
    m = re.match(r"^([A-Za-z]:\\)(.*)$", s)
    if m:
        parts = [x for x in m.group(2).split("\\") if x]
        if len(parts) > 1:
            return m.group(1) + "***\\" + parts[-1]
        return m.group(1) + (parts[0] if parts else "***")
    if s.startswith("\\\\"):
        parts = [x for x in s[2:].split("\\") if x]
        return "\\\\***\\" + (parts[-1] if parts else "***")
    return s


def redact_settings(settings):
    out = {}
    path_keys = {"rom_root", "rom_roots", "win_dirs", "steam_dir"}
    for k, v in (settings or {}).items():
        if k in ("last_scan_root", "update_feed"):
            continue
        if k in path_keys:
            out[k] = [redact_path(x) for x in v] if isinstance(v, list) else redact_path(v)
        elif k in ("win_games", "stream_games") and isinstance(v, list):
            items = []
            for it in v:
                if not isinstance(it, dict):
                    continue
                clean = {}
                for kk, vv in it.items():
                    if kk in ("exe", "cwd", "cover"):
                        clean[kk] = redact_path(vv)
                    elif kk in ("title", "args", "desc"):
                        clean[kk] = vv
                items.append(clean)
            out[k] = items
        else:
            out[k] = v
    return out


def _log_files():
    out = []
    if LOGS_DIR.is_dir():
        for f in sorted(LOGS_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True):
            try:
                st = f.stat()
            except OSError:
                continue
            out.append({
                "name": f.name, "size": st.st_size,
                "time": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                "session": f.name.startswith("session_"),
            })
    return out


def _disk():
    try:
        u = shutil.disk_usage(str(ROOT))
        return {"total": u.total, "free": u.free, "used": u.used}
    except Exception:
        return {}


def gather(extra=None):
    settings = load_settings()
    extra = extra or {}
    conn = get_conn()
    try:
        games = conn.execute("SELECT COUNT(*) AS n FROM games").fetchone()["n"]
        visible = conn.execute("SELECT COUNT(*) AS n FROM games WHERE is_dup=0 AND hidden=0").fetchone()["n"]
        missing_covers = conn.execute(
            "SELECT COUNT(*) AS n FROM games WHERE is_dup=0 AND (cover_path IS NULL OR cover_path='')"
        ).fetchone()["n"]
        failed_covers = conn.execute(
            "SELECT COUNT(*) AS n FROM games WHERE is_dup=0 AND COALESCE(cover_status,'')='failed'"
        ).fetchone()["n"]
        history = conn.execute("SELECT COUNT(*) AS n FROM play_history").fetchone()["n"]
    finally:
        conn.close()
    errors, counts = _recent_errors(30)
    save_files = 0
    for base in (SAVES_DIR, STATES_DIR, SHOTS_DIR):
        if base.is_dir():
            for _dp, _dns, fns in os.walk(str(base)):
                save_files += len(fns)
    backups = backup_mod.summary()
    snapshots = list_snapshots()
    data = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "app": {"name": APP_NAME, "version": APP_VERSION},
        "environment": _environment(),
        "paths": {
            "root": str(ROOT), "data_dir": str(DATA_DIR), "db": str(DB_PATH),
            "settings": str(SETTINGS_PATH), "saves": str(SAVES_DIR), "states": str(STATES_DIR),
            "screenshots": str(SHOTS_DIR), "logs": str(LOGS_DIR),
            "backups": str(backup_mod.BACKUP_DIR),
        },
        "library": {
            "games": games, "visible": visible, "missing_covers": missing_covers,
            "failed_covers": failed_covers, "play_history": history,
        },
        "saves": {"files": save_files},
        "backups": {"count": backups["count"], "last": backups["last"], "snapshots": snapshots[:7]},
        "logs": {"files": _log_files()[:12], "counts": counts},
        "recent_errors": errors,
        "disk": _disk(),
        "scan": extra.get("scan"),
        "covers": extra.get("covers"),
        "retroarch": extra.get("retroarch"),
        "settings_summary": {
            "language": settings.get("language"), "theme": settings.get("theme"),
            "appearance": settings.get("appearance"), "auto_cover_fetch": settings.get("auto_cover_fetch"),
            "video_driver": settings.get("video_driver"), "fullscreen": settings.get("fullscreen"),
            "rom_roots": [redact_path(x) for x in (settings.get("rom_roots") or [])],
            "update_check": settings.get("update_check"),
        },
    }
    return data


def summary_text(diag):
    import i18n
    env = diag.get("environment") or {}
    lib = diag.get("library") or {}
    counts = (diag.get("logs") or {}).get("counts") or {}
    en = i18n.get_lang() == "en"
    if en:
        lines = [
            f"{APP_NAME} v{APP_VERSION} Diagnostics summary",
            f"Time: {diag.get('generated_at')}",
            f"Environment: {env.get('platform')} · Python {env.get('python')} · Data dir: {env.get('data_dir')}",
            f"Library: {lib.get('games')} games ({lib.get('visible')} visible) · {lib.get('missing_covers')} missing covers · {lib.get('failed_covers')} failed",
            f"Logs: ERROR {counts.get('ERROR', 0)} · WARNING {counts.get('WARNING', 0)} · INFO {counts.get('INFO', 0)}",
        ]
    else:
        lines = [
            f"{APP_NAME} v{APP_VERSION} 诊断摘要 / Diagnostics summary",
            f"时间: {diag.get('generated_at')}",
            f"环境: {env.get('platform')} · Python {env.get('python')} · 数据目录: {env.get('data_dir')}",
            f"游戏库: {lib.get('games')} 条 (可见 {lib.get('visible')}) · 缺封面 {lib.get('missing_covers')} · 抓取失败 {lib.get('failed_covers')}",
            f"日志: ERROR {counts.get('ERROR', 0)} · WARNING {counts.get('WARNING', 0)} · INFO {counts.get('INFO', 0)}",
        ]
    errs = diag.get("recent_errors") or []
    if errs:
        lines.append("Recent errors/warnings:" if en else "最近错误/警告:")
        for e in errs[-8:]:
            lines.append(f"  {e['time']} [{e['level']}] {e['message']}")
    else:
        lines.append("No recent errors or warnings." if en else "最近没有错误或警告日志。")
    return "\n".join(lines)


def export_bundle(extra=None):
    DIAG_DIR.mkdir(parents=True, exist_ok=True)
    diag = gather(extra)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"retrox-diag-{ts}.zip"
    target = DIAG_DIR / name
    settings = load_settings()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("diagnostics.json", json.dumps(diag, ensure_ascii=False, indent=2))
        z.writestr("summary.txt", summary_text(diag))
        z.writestr("settings.redacted.json", json.dumps(redact_settings(settings), ensure_ascii=False, indent=2))
        env_lines = [f"{k}: {v}" for k, v in diag["environment"].items()]
        z.writestr("environment.txt", "\n".join(env_lines) + "\n")
        app_log = LOGS_DIR / "app.log"
        if app_log.is_file():
            z.writestr("logs/app.log", _tail_text(app_log, 600_000))
        session_logs = [f for f in _log_files() if f["session"]][:5]
        for item in session_logs:
            p = LOGS_DIR / item["name"]
            if p.is_file():
                z.writestr(f"logs/{item['name']}", _tail_text(p, 120_000))
        err_lines = [f"{e['time']} [{e['level']}] {e['message']}" for e in diag.get("recent_errors") or []]
        z.writestr("recent_errors.txt", "\n".join(err_lines) + ("\n" if err_lines else ""))
    logger.info("diagnostic bundle exported: %s", name)
    return {
        "ok": True, "name": name, "size": target.stat().st_size,
        "file": str(target), "url": f"/api/diagnostics/file?name={name}",
    }


def bundle_path(name):
    name = (name or "").strip()
    if not re.match(r"^retrox-diag-\d{8}-\d{6}\.zip$", name):
        return None
    p = DIAG_DIR / name
    return p if p.is_file() else None


def list_bundles():
    if not DIAG_DIR.is_dir():
        return []
    out = []
    for f in sorted(DIAG_DIR.glob("retrox-diag-*.zip"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)[:10]:
        st = f.stat()
        out.append({
            "name": f.name, "size": st.st_size,
            "time": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "url": f"/api/diagnostics/file?name={f.name}",
        })
    return out
