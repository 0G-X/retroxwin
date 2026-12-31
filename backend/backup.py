# -*- coding: utf-8 -*-
"""Full data backup / restore (saves, states, database, settings, optional covers)."""
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from datetime import datetime

from config import (
    APP_VERSION, DATA_DIR, DB_PATH, SETTINGS_PATH, SAVES_DIR, STATES_DIR, SHOTS_DIR,
    get_logger, load_settings,
)
from db import get_conn

BACKUP_DIR = DATA_DIR / "backups"
COVERS_DIR = DATA_DIR / "covers"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.zip$")
logger = get_logger()

_ALLOWED_ROOTS = ("saves/", "states/", "screenshots/", "covers/")
_ALLOWED_FILES = ("manifest.json", "settings.json", "retrox.db")


def _safe_name(name):
    name = (name or "").strip()
    if not _NAME_RE.match(name) or ".." in name:
        return None
    return name


def _db_to_file(dest):
    src = get_conn()
    try:
        dst = sqlite3.connect(str(dest))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def create_backup(include_covers=False, prefix="retrox-backup"):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{prefix}-{ts}.zip"
    target = BACKUP_DIR / name
    n = 0
    with tempfile.TemporaryDirectory(prefix="retrox_bk_") as td:
        db_tmp = os.path.join(td, "retrox.db")
        _db_to_file(db_tmp)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.write(db_tmp, "retrox.db")
            n += 1
            if SETTINGS_PATH.is_file():
                z.write(str(SETTINGS_PATH), "settings.json")
                n += 1
            for kind, base in (("saves", SAVES_DIR), ("states", STATES_DIR), ("screenshots", SHOTS_DIR)):
                if not base.is_dir():
                    continue
                for dp, _dns, fns in os.walk(str(base)):
                    for fn in fns:
                        full = os.path.join(dp, fn)
                        rel = os.path.relpath(full, str(base)).replace("\\", "/")
                        try:
                            z.write(full, f"{kind}/{rel}")
                            n += 1
                        except OSError:
                            continue
            if include_covers and COVERS_DIR.is_dir():
                for dp, _dns, fns in os.walk(str(COVERS_DIR)):
                    for fn in fns:
                        full = os.path.join(dp, fn)
                        rel = os.path.relpath(full, str(COVERS_DIR)).replace("\\", "/")
                        try:
                            z.write(full, f"covers/{rel}")
                            n += 1
                        except OSError:
                            continue
            manifest = {
                "app": "RetroX Win", "version": APP_VERSION, "kind": prefix,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "include_covers": bool(include_covers), "entries": n,
            }
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    logger.info("backup created: %s entries=%s covers=%s", name, n, include_covers)
    return {
        "ok": True, "name": name, "file": str(target), "size": target.stat().st_size,
        "entries": n, "include_covers": bool(include_covers),
        "created_at": manifest["created_at"], "url": f"/api/backup/file?name={name}",
    }


def list_backups():
    if not BACKUP_DIR.is_dir():
        return []
    out = []
    for f in sorted(BACKUP_DIR.glob("*.zip"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True):
        if not _NAME_RE.match(f.name):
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
            "include_covers": bool(meta.get("include_covers")),
            "entries": meta.get("entries") or 0,
            "kind": meta.get("kind") or "retrox-backup",
            "url": f"/api/backup/file?name={f.name}",
        })
    return out


def backup_path(name):
    safe = _safe_name(name)
    if not safe:
        return None
    p = BACKUP_DIR / safe
    return p if p.is_file() else None


def delete_backup(name):
    p = backup_path(name)
    if not p:
        return False, "找不到该备份文件"
    try:
        p.unlink()
        return True, ""
    except OSError as e:
        return False, f"删除失败：{e}"


def restore_backup(name):
    path = backup_path(name)
    if not path:
        return {"ok": False, "error": "找不到该备份文件"}
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return {"ok": False, "error": "备份文件已损坏，无法还原"}
    with zf:
        names = zf.namelist()
        if "retrox.db" not in names:
            return {"ok": False, "error": "备份包缺少数据库文件，无法还原"}
        for n in names:
            arc = n.replace("\\", "/")
            if arc in _ALLOWED_FILES:
                continue
            if not any(arc.startswith(r) for r in _ALLOWED_ROOTS):
                return {"ok": False, "error": f"备份包包含不允许的路径：{arc}"}
            if ".." in arc.split("/") or arc.startswith("/") or ":" in arc:
                return {"ok": False, "error": "备份包路径不安全"}
        # 还原前自动创建安全备份
        try:
            create_backup(include_covers=False, prefix="retrox-pre-restore")
        except Exception as e:
            logger.warning("pre-restore backup failed: %s", e)
        with tempfile.TemporaryDirectory(prefix="retrox_rs_") as td:
            db_tmp = os.path.join(td, "retrox.db")
            zf.extract("retrox.db", td)
            if "settings.json" in names:
                zf.extract("settings.json", td)
            restored_files = 0
            restored_covers = 0
            bases = {"saves/": SAVES_DIR, "states/": STATES_DIR, "screenshots/": SHOTS_DIR, "covers/": COVERS_DIR}
            for info in zf.infolist():
                if info.is_dir():
                    continue
                arc = info.filename.replace("\\", "/")
                if arc in _ALLOWED_FILES:
                    continue
                for prefix, base in bases.items():
                    if not arc.startswith(prefix):
                        continue
                    rel = arc[len(prefix):]
                    dst = (base / rel).resolve()
                    try:
                        dst.relative_to(base.resolve())
                    except ValueError:
                        return {"ok": False, "error": "备份包路径不安全"}
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as src, open(dst, "wb") as out:
                        while True:
                            chunk = src.read(65536)
                            if not chunk:
                                break
                            out.write(chunk)
                    if prefix == "covers/":
                        restored_covers += 1
                    else:
                        restored_files += 1
                    break
            if "settings.json" in names:
                try:
                    shutil.copy2(os.path.join(td, "settings.json"), str(SETTINGS_PATH))
                except OSError as e:
                    logger.warning("restore settings failed: %s", e)
            try:
                src = sqlite3.connect(db_tmp)
                dst = get_conn()
                try:
                    src.backup(dst)
                finally:
                    dst.close()
                    src.close()
            except Exception as e:
                return {"ok": False, "error": f"还原数据库失败：{e}"}
    try:
        from saves import invalidate_cache
        invalidate_cache()
    except Exception:
        pass
    logger.info("backup restored: %s files=%s covers=%s", name, restored_files, restored_covers)
    return {
        "ok": True, "name": name, "restored_files": restored_files,
        "restored_covers": restored_covers,
        "message": f"已还原备份：{restored_files} 个存档/截图文件" + (f"，{restored_covers} 张封面" if restored_covers else ""),
    }


def summary():
    items = list_backups()
    last = items[0] if items else None
    return {
        "dir": str(BACKUP_DIR),
        "count": len(items),
        "last": last,
        "backups": items[:20],
    }
