# -*- coding: utf-8 -*-
"""Per-game save files, save states and screenshots management."""
import json
import os
import re
import sqlite3
import threading
import time
import zipfile
from datetime import datetime
from urllib.parse import quote

from config import APP_VERSION, DATA_DIR, SAVES_DIR, STATES_DIR, SHOTS_DIR, get_logger
from db import get_conn

BACKUP_DIR = DATA_DIR / "saves_backups"
_lock = threading.RLock()
logger = get_logger()

_KIND_DIRS = (("save", SAVES_DIR), ("state", STATES_DIR), ("shot", SHOTS_DIR))
_BACKUP_NAME_RE = re.compile(r"^g(\d+)-(\d{8}-\d{6})(?:-pre)?\.zip$")
_CACHE = {"ts": 0.0, "ids": set()}


def _game_re(gid):
    return re.compile(r"^g%d(?:[._\-]|$)" % int(gid))


def _slot_of(name, kind):
    """识别即时存档槽位：默认槽 0 / 数字槽 / 自动槽 auto。"""
    if kind != "state":
        return ""
    low = name.lower()
    if re.search(r"\.state\.auto$", low) or re.search(r"\.state\.auto\.", low):
        return "auto"
    m = re.search(r"\.state(\d*)$", low)
    if m:
        return m.group(1) or "0"
    m = re.search(r"\.state(\d*)\.", low)
    if m:
        return m.group(1) or "0"
    return ""


def _scan_kind(gid, kind, base, pat):
    out = []
    if not base.is_dir():
        return out
    base_str = str(base)
    for dp, _dns, fns in os.walk(base_str):
        for fn in fns:
            if not pat.match(fn):
                continue
            full = os.path.join(dp, fn)
            try:
                st = os.stat(full)
            except OSError:
                continue
            rel = os.path.relpath(full, base_str).replace("\\", "/")
            core = rel.split("/")[0] if "/" in rel else ""
            out.append({
                "kind": kind, "name": fn, "rel": rel, "path": full,
                "size": st.st_size, "mtime": st.st_mtime,
                "mtime_iso": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                "core": core, "slot": _slot_of(fn, kind),
                "url": f"/api/save/file?id={int(gid)}&kind={kind}&rel={quote(rel)}",
            })
    return out


def game_save_files(gid):
    gid = int(gid)
    pat = _game_re(gid)
    out = []
    for kind, base in _KIND_DIRS:
        out += _scan_kind(gid, kind, base, pat)
    out.sort(key=lambda x: (-x["mtime"], x["name"]))
    return out


def saved_game_ids(use_cache=True):
    """返回拥有存档 / 即时存档 / 截图的游戏 id 集合。"""
    now = time.time()
    with _lock:
        if use_cache and now - _CACHE["ts"] < 5.0:
            return set(_CACHE["ids"])
    ids = set()
    rx = re.compile(r"^g(\d+)[._\-]")
    for _kind, base in (("save", SAVES_DIR), ("state", STATES_DIR)):
        if not base.is_dir():
            continue
        for _dp, _dns, fns in os.walk(str(base)):
            for fn in fns:
                m = rx.match(fn)
                if m:
                    ids.add(int(m.group(1)))
    with _lock:
        _CACHE["ts"] = now
        _CACHE["ids"] = ids
    return set(ids)


def invalidate_cache():
    with _lock:
        _CACHE["ts"] = 0.0


def resolve_game_file(gid, kind, rel):
    """校验并返回属于该游戏的存档/截图文件绝对路径。"""
    bases = {k: b for k, b in _KIND_DIRS}
    base = bases.get(kind)
    if base is None:
        return None
    rel = (rel or "").replace("\\", "/").strip().lstrip("/")
    if not rel or ".." in rel.split("/"):
        return None
    base_res = base.resolve()
    try:
        target = (base / rel).resolve()
        target.relative_to(base_res)
    except (ValueError, OSError):
        return None
    if not _game_re(gid).match(target.name):
        return None
    if not target.is_file():
        return None
    return target


def _game_title(gid):
    conn = get_conn()
    try:
        row = conn.execute("SELECT title, custom_title FROM games WHERE id=?", (int(gid),)).fetchone()
    finally:
        conn.close()
    if not row:
        return ""
    return (row["custom_title"] or "").strip() or row["title"] or ""


def list_backups(gid):
    gid = int(gid)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(BACKUP_DIR.glob(f"g{gid}-*.zip"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True):
        m = _BACKUP_NAME_RE.match(f.name)
        if not m or int(m.group(1)) != gid:
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        meta = {}
        try:
            with zipfile.ZipFile(f) as z:
                if "manifest.json" in z.namelist():
                    meta = json.loads(z.read("manifest.json").decode("utf-8", errors="replace"))
        except Exception:
            meta = {}
        out.append({
            "name": f.name, "size": st.st_size,
            "time": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "created_at": meta.get("created_at") or datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "files": meta.get("files") or [],
            "file_count": len(meta.get("files") or []),
            "kind": "pre-restore" if meta.get("kind") == "pre-restore" else "manual",
            "url": f"/api/game/saves/backup/file?id={gid}&name={quote(f.name)}",
        })
    return out


def backup_file_path(gid, name):
    gid = int(gid)
    name = (name or "").strip()
    if not re.match(r"^g\d+-\d{8}-\d{6}(?:-pre)?\.zip$", name):
        return None
    m = _BACKUP_NAME_RE.match(name)
    if not m or int(m.group(1)) != gid:
        return None
    p = BACKUP_DIR / name
    return p if p.is_file() else None


def backup_game_saves(gid, kind="manual"):
    """把指定游戏的存档、即时存档与截图打包为一个 zip。"""
    gid = int(gid)
    files = game_save_files(gid)
    if not files:
        return False, "该游戏还没有可备份的存档或截图", None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"g{gid}-{ts}{'-pre' if kind == 'pre-restore' else ''}.zip"
    target = BACKUP_DIR / name
    entries = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for it in files:
            arc = f"{it['kind']}/{it['rel']}"
            try:
                z.write(it["path"], arc)
                entries.append({"arc": arc, "kind": it["kind"], "name": it["name"],
                                "size": it["size"], "mtime_iso": it["mtime_iso"]})
            except OSError:
                continue
        manifest = {
            "app": "RetroX Win", "version": APP_VERSION, "game_id": gid,
            "title": _game_title(gid), "kind": kind,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "files": entries,
        }
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    invalidate_cache()
    return True, "", {
        "name": name, "size": target.stat().st_size, "file_count": len(entries),
        "created_at": manifest["created_at"], "url": f"/api/game/saves/backup/file?id={gid}&name={quote(name)}",
    }


def restore_game_saves(gid, name):
    gid = int(gid)
    path = backup_file_path(gid, name)
    if not path:
        return False, "找不到该备份文件"
    bases = {"save": SAVES_DIR, "state": STATES_DIR, "shot": SHOTS_DIR}
    pat = _game_re(gid)
    members = []
    try:
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.is_dir() or info.filename == "manifest.json":
                    continue
                arc = info.filename.replace("\\", "/")
                parts = arc.split("/", 1)
                if len(parts) != 2 or parts[0] not in bases:
                    return False, "备份包内容无效"
                rel = parts[1]
                if ".." in rel.split("/") or rel.startswith("/") or ":" in rel:
                    return False, "备份包路径不安全"
                if not pat.match(os.path.basename(rel)):
                    return False, "备份包与当前游戏不匹配"
                members.append((arc, parts[0], rel, info))
            if not members:
                return False, "备份包为空"
            # 还原前自动保存当前存档，防止误操作
            backup_game_saves(gid, kind="pre-restore")
            for arc, kind, rel, info in members:
                base = bases[kind]
                dst = (base / rel).resolve()
                try:
                    dst.relative_to(base.resolve())
                except ValueError:
                    return False, "备份包路径不安全"
                dst.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(dst, "wb") as out:
                    while True:
                        chunk = src.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
    except zipfile.BadZipFile:
        return False, "备份文件已损坏"
    except OSError as e:
        return False, f"还原失败：{e}"
    invalidate_cache()
    logger.info("game saves restored game=%s backup=%s files=%s", gid, name, len(members))
    return True, ""


def delete_game_backup(gid, name):
    path = backup_file_path(gid, name)
    if not path:
        return False, "找不到该备份文件"
    try:
        path.unlink()
        return True, ""
    except OSError as e:
        return False, f"删除失败：{e}"


def detail_saves(gid):
    gid = int(gid)
    files = game_save_files(gid)
    saves = [f for f in files if f["kind"] == "save"]
    states = [f for f in files if f["kind"] == "state"]
    shots = [f for f in files if f["kind"] == "shot"]
    slots = {}
    for st in states:
        slots[st["slot"] or "0"] = {
            "slot": st["slot"] or "0", "name": st["name"], "size": st["size"],
            "mtime_iso": st["mtime_iso"], "mtime": st["mtime"],
            "url": st["url"],
        }
    latest = files[0] if files else None
    return {
        "files": files,
        "saves": saves,
        "states": states,
        "shots": shots,
        "slots": slots,
        "latest": latest["mtime_iso"] if latest else None,
        "latest_ts": latest["mtime"] if latest else 0,
        "total_size": sum(f["size"] for f in files),
        "counts": {"save": len(saves), "state": len(states), "shot": len(shots), "total": len(files)},
        "backups": list_backups(gid),
        "backup_dir": str(BACKUP_DIR),
        "save_dir": str(SAVES_DIR),
        "state_dir": str(STATES_DIR),
        "shot_dir": str(SHOTS_DIR),
    }


def session_slot_summary(gid):
    """记录一次会话结束时该游戏已有的存档与即时存档槽位，写入 play_history。"""
    files = game_save_files(gid)
    saves = [f["name"] for f in files if f["kind"] == "save"]
    slots = sorted({(f["slot"] or "0") for f in files if f["kind"] == "state"})
    shots = sum(1 for f in files if f["kind"] == "shot")
    return json.dumps({"saves": saves[:8], "slots": slots, "shots": shots}, ensure_ascii=False)
