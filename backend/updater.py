# -*- coding: utf-8 -*-
"""In-app update check against a remote or shared version manifest."""
import json
import os
import re
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

from config import APP_VERSION, get_logger, load_settings

logger = get_logger()
_CACHE = {"key": None, "ts": 0.0, "result": None}
CACHE_TTL = 30 * 60


def _ver_tuple(v):
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


def _read_manifest(feed):
    feed = (feed or "").strip().strip('"')
    if not feed:
        return None, "尚未配置更新清单地址"
    if feed.lower().startswith(("http://", "https://")):
        req = urllib.request.Request(feed, headers={
            "User-Agent": f"RetroXWin/{APP_VERSION}",
            "Accept": "application/json, text/plain, */*",
            "Cache-Control": "no-cache",
        })
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                raw = resp.read(512 * 1024 + 1)
                if len(raw) > 512 * 1024:
                    return None, "更新清单文件过大"
        except Exception as e:
            return None, f"无法连接更新源：{e}"
    else:
        p = Path(feed).expanduser()
        if p.is_dir():
            p = p / "version.json"
        if not p.is_file():
            return None, f"找不到更新清单文件：{p}"
        try:
            raw = p.read_bytes()
        except OSError as e:
            return None, f"无法读取更新清单：{e}"
    try:
        data = json.loads(raw.decode("utf-8-sig", errors="replace"))
    except Exception as e:
        return None, f"更新清单格式不正确：{e}"
    if not isinstance(data, dict) or not data.get("version"):
        return None, "更新清单缺少 version 字段"
    return data, ""


def _resolve_url(manifest_url, feed):
    u = (manifest_url or "").strip()
    if not u:
        return ""
    if u.lower().startswith(("http://", "https://")):
        return u
    # 相对路径：相对于清单所在目录解析
    f = (feed or "").strip().strip('"')
    if f.lower().startswith(("http://", "https://")):
        return urllib.parse.urljoin(f, u)
    base = Path(f).expanduser()
    if base.is_file() or base.suffix.lower() == ".json":
        base = base.parent
    return str((base / u).resolve())


def check_update(force=False):
    settings = load_settings()
    feed = (settings.get("update_feed") or "").strip()
    current = APP_VERSION
    if not feed:
        return {
            "ok": True, "configured": False, "current": current, "latest": current,
            "has_update": False, "notes": "", "url": "", "published_at": "",
            "feed": "", "checked_at": datetime.now().isoformat(timespec="seconds"),
            "message": "尚未配置更新清单地址",
        }
    now = time.time()
    if not force and _CACHE["key"] == feed and _CACHE["result"] and now - _CACHE["ts"] < CACHE_TTL:
        res = dict(_CACHE["result"])
        res["cached"] = True
        return res
    manifest, err = _read_manifest(feed)
    if manifest is None:
        res = {
            "ok": False, "configured": True, "current": current, "latest": current,
            "has_update": False, "notes": "", "url": "", "published_at": "",
            "feed": feed, "error": err,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
        }
        return res
    latest = str(manifest.get("version") or "").strip()
    has_update = _ver_tuple(latest) > _ver_tuple(current)
    notes = manifest.get("notes") or ""
    if isinstance(notes, list):
        notes = "\n".join(str(x) for x in notes)
    res = {
        "ok": True, "configured": True, "current": current, "latest": latest,
        "has_update": has_update, "notes": str(notes), "url": _resolve_url(manifest.get("url"), feed),
        "published_at": str(manifest.get("published_at") or ""),
        "sha256": str(manifest.get("sha256") or ""),
        "size": manifest.get("size"),
        "feed": feed, "checked_at": datetime.now().isoformat(timespec="seconds"),
        "ignored": latest == (settings.get("update_ignored") or ""),
    }
    _CACHE["key"] = feed
    _CACHE["ts"] = now
    _CACHE["result"] = res
    logger.info("update check: current=%s latest=%s has_update=%s", current, latest, has_update)
    return res


def open_update(url):
    """打开更新下载地址：网页在浏览器打开，本地文件在资源管理器中定位。"""
    u = (url or "").strip()
    if not u:
        return {"ok": False, "error": "更新清单未提供下载地址"}
    import platform_support as ps
    if u.lower().startswith(("http://", "https://")):
        if ps.open_url(u):
            return {"ok": True}
        return {"ok": False, "error": "无法打开下载页面"}
    p = Path(u).expanduser()
    if not p.exists():
        return {"ok": False, "error": f"更新文件不存在：{p}"}
    if ps.open_path(p, select=not p.is_dir()):
        return {"ok": True, "path": str(p)}
    return {"ok": False, "error": "无法打开更新位置"}
