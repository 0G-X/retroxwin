"""Extension API handlers for RetroX Win.

Split out of server.py: backup, per-game saves, update check, diagnostics,
manual metadata editing and batch library operations.
All handlers are plain functions returning JSON-serialisable dicts; server
helpers are resolved lazily through the ``server`` module to avoid import
cycles.
"""
import os
import traceback
from datetime import datetime

from catalog import EXTERNAL_PLATFORMS
from config import APP_NAME, APP_VERSION, DATA_DIR, load_settings, save_settings
from db import get_conn, list_snapshots
import backup
import covers
import diagnostics
import external as ext
import platform_support as ps
import saves
import updater


def _srv():
    import server
    return server


# ---------------------------------------------------------------------------
# Ping / diagnostics
# ---------------------------------------------------------------------------
def api_ping():
    s = _srv()
    return {
        "ok": True, "app": APP_NAME, "version": APP_VERSION, "pid": os.getpid(),
        "data_dir": str(DATA_DIR), "started_at": s._STARTED_AT, "platform": ps.PLATFORM,
    }


def _diag_extra(s):
    ra = ps.resolve_retroarch(load_settings())
    return {
        "scan": s.get_scan_status(),
        "covers": covers.status(),
        "retroarch": {"version": s._get_retroarch_version(), "exe_exists": ra is not None,
                      "exe_path": str(ra) if ra else ""},
    }


def api_diagnostics():
    data = diagnostics.gather(_diag_extra(_srv()))
    data["summary_text"] = diagnostics.summary_text(data)
    data["bundles"] = diagnostics.list_bundles()
    return data


def api_diagnostics_export(body=None):
    s = _srv()
    try:
        res = diagnostics.export_bundle(_diag_extra(s))
        res["bundles"] = diagnostics.list_bundles()
        return res
    except Exception as e:
        s.logger.error("diagnostic export failed: %s\n%s", e, traceback.format_exc())
        return {"ok": False, "error": f"导出诊断包失败：{e}"}


# ---------------------------------------------------------------------------
# Backup
# ---------------------------------------------------------------------------
def api_backup_list():
    info = backup.summary()
    info.update({"ok": True, "snapshots": list_snapshots()})
    return info


def api_backup_create(body):
    s = _srv()
    try:
        res = backup.create_backup(include_covers=bool(body.get("include_covers")))
        res["backups"] = backup.list_backups()[:20]
        return res
    except Exception as e:
        s.logger.error("backup failed: %s\n%s", e, traceback.format_exc())
        return {"ok": False, "error": f"备份失败：{e}"}


def api_backup_restore(body):
    return backup.restore_backup(body.get("name") or "")


def api_backup_delete(body):
    ok, msg = backup.delete_backup(body.get("name") or "")
    if not ok:
        return {"ok": False, "error": msg}
    return {"ok": True, "backups": backup.list_backups()[:20]}


# ---------------------------------------------------------------------------
# Per-game saves
# ---------------------------------------------------------------------------
def _game_exists(gid):
    conn = get_conn()
    try:
        return conn.execute("SELECT 1 FROM games WHERE id=?", (int(gid),)).fetchone() is not None
    finally:
        conn.close()


def api_game_saves(gid):
    if not _game_exists(gid):
        return {"ok": False, "error": "游戏不存在"}
    data = saves.detail_saves(gid)
    data["ok"] = True
    return data


def api_game_saves_backup(body):
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    if not _game_exists(gid):
        return {"ok": False, "error": "游戏不存在"}
    ok, msg, info = saves.backup_game_saves(gid)
    if not ok:
        return {"ok": False, "error": msg}
    return {"ok": True, "backup": info, "saves": api_game_saves(gid)}


def api_game_saves_restore(body):
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    if not _game_exists(gid):
        return {"ok": False, "error": "游戏不存在"}
    ok, msg = saves.restore_game_saves(gid, body.get("name") or "")
    if not ok:
        return {"ok": False, "error": msg}
    return {"ok": True, "message": "存档已还原", "saves": api_game_saves(gid)}


def api_game_saves_delete(body):
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    ok, msg = saves.delete_game_backup(gid, body.get("name") or "")
    if not ok:
        return {"ok": False, "error": msg}
    return {"ok": True, "saves": api_game_saves(gid)}


# ---------------------------------------------------------------------------
# Update check
# ---------------------------------------------------------------------------
def api_update_check(body=None):
    force = bool((body or {}).get("force"))
    return updater.check_update(force=force)


def api_update_open(body):
    return updater.open_update(body.get("url") or "")


def api_update_ignore(body):
    version = str(body.get("version") or "").strip()[:40]
    settings = load_settings()
    settings["update_ignored"] = version
    save_settings(settings)
    return {"ok": True, "ignored": version}


# ---------------------------------------------------------------------------
# Manual metadata editing
# ---------------------------------------------------------------------------
def api_game_meta(body):
    """手动编辑游戏资料；标记 meta_source=manual 后重扫不会覆盖。"""
    s = _srv()
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
        if row is None:
            return {"ok": False, "error": "游戏不存在"}
        fields = {}
        for key, maxlen in (("description", 4000), ("genre", 100), ("players", 100),
                            ("developer", 100), ("publisher", 100), ("release_date", 40)):
            v = body.get(key, row[key] or "")
            if v is None:
                v = ""
            if not isinstance(v, str):
                v = str(v)
            v = v.strip()
            if len(v) > maxlen:
                return {"ok": False, "error": f"字段内容过长：{key}"}
            fields[key] = v
        year_raw = body.get("year", row["year"])
        if year_raw in (None, ""):
            year = None
        else:
            try:
                year = int(str(year_raw).strip())
            except ValueError:
                return {"ok": False, "error": "年份格式不正确"}
            if year == 0:
                year = None
            elif not (1950 <= year <= 2100):
                return {"ok": False, "error": "年份需在 1950 到 2100 之间"}
        rating_raw = body.get("rating", row["rating"])
        if rating_raw in (None, ""):
            rating = 0.0
        else:
            try:
                rating = float(str(rating_raw).strip())
            except ValueError:
                return {"ok": False, "error": "评分格式不正确"}
            if rating < 0 or rating > 5:
                return {"ok": False, "error": "评分需在 0 到 5 之间"}
            rating = round(rating, 1)
        with conn:
            conn.execute(
                "UPDATE games SET description=?, year=?, genre=?, players=?, developer=?, publisher=?, "
                "rating=?, release_date=?, meta_source='manual' WHERE id=?",
                (fields["description"], year, fields["genre"], fields["players"], fields["developer"],
                 fields["publisher"], rating, fields["release_date"], gid),
            )
    finally:
        conn.close()
    return {"ok": True, "detail": s.api_game_detail(gid)}


# ---------------------------------------------------------------------------
# Batch operations
# ---------------------------------------------------------------------------
def api_games_batch(body):
    """游戏库批量操作：收藏 / 取消收藏 / 隐藏 / 恢复显示 / 重抓封面 / 移出外部游戏。"""
    ids = body.get("ids")
    action = str(body.get("action") or "").strip()
    if not isinstance(ids, list) or not ids:
        return {"ok": False, "error": "未选择任何游戏"}
    try:
        ids = [int(x) for x in ids][:2000]
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    if action not in ("favorite", "unfavorite", "hide", "unhide", "refetch_cover", "remove"):
        return {"ok": False, "error": "不支持的批量操作"}
    conn = get_conn()
    ph = ",".join("?" for _ in ids)
    affected = removed = skipped = queued = 0
    try:
        if action in ("favorite", "unfavorite"):
            fav = 1 if action == "favorite" else 0
            with conn:
                cur = conn.execute(
                    f"UPDATE games SET favorite=?, favorite_at=? WHERE id IN ({ph})",
                    (fav, datetime.now().isoformat(timespec="seconds") if fav else None, *ids),
                )
                affected = cur.rowcount
        elif action in ("hide", "unhide"):
            hid = 1 if action == "hide" else 0
            with conn:
                cur = conn.execute(f"UPDATE games SET hidden=? WHERE id IN ({ph})", (hid, *ids))
                affected = cur.rowcount
        elif action == "refetch_cover":
            rows = conn.execute(
                f"SELECT id FROM games WHERE id IN ({ph}) AND COALESCE(source,'rom')='rom'", ids
            ).fetchall()
            for r in rows:
                if covers.fetch_one(r["id"], force=True):
                    queued += 1
            affected = queued
        elif action == "remove":
            rows = conn.execute(f"SELECT * FROM games WHERE id IN ({ph})", ids).fetchall()
            for r in rows:
                if (r["source"] or "rom") != "rom" or r["platform"] in EXTERNAL_PLATFORMS:
                    ok, _msg = ext.remove_external(dict(r))
                    if ok:
                        removed += 1
                    else:
                        skipped += 1
                else:
                    skipped += 1
            affected = removed
    finally:
        conn.close()
    msg = ""
    if action == "remove":
        msg = f"已移出 {removed} 款外部游戏" + (f"，{skipped} 款 ROM 游戏不支持移出（可改为隐藏）" if skipped else "")
    return {
        "ok": True, "action": action, "affected": affected, "removed": removed,
        "skipped": skipped, "queued": queued, "message": msg,
    }


# ---------------------------------------------------------------------------
# Cover queue pause
# ---------------------------------------------------------------------------
def api_covers_pause(body):
    paused = bool(body.get("paused"))
    return {"ok": True, "status": covers.set_paused(paused)}
