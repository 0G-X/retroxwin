# -*- coding: utf-8 -*-
"""Local HTTP API + static server for RetroX Win."""
import json
import mimetypes
import os
import random
import re
import subprocess
import threading
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from catalog import (
    CORE_INFO, PLATFORMS, PLATFORM_BY_ID, PLATFORM_ORDER, EXTERNAL_PLATFORMS,
    expand_query, UNSUPPORTED,
)
from config import (
    APP_NAME, APP_VERSION, PORT, DATA_DIR, RUNTIME_DIR, WEB_DIR, CORES_DIR, SYSTEM_DIR,
    SAVES_DIR, STATES_DIR, LOGS_DIR, SHOTS_DIR, LINK_JUNCTION, RETROARCH_EXE, RETROARCH_CFG,
    VALID_VIDEO_DRIVERS, DEFAULT_VIDEO_DRIVER,
    load_settings, save_settings, ensure_dirs, get_logger,
    get_rom_roots, roots_signature,
)
import platform_support as ps
from platform_support import IS_WINDOWS
from db import init_db, get_conn, daily_snapshot, list_snapshots
from launcher import Launcher, LaunchError
from scanner import scan_library, get_unsupported_counts, stage_bios, ensure_romlinks, _pinyin_fields
import external as ext
import covers
import i18n
import backup
import diagnostics
import saves
import updater
from api_ext import (
    api_ping, api_diagnostics, api_diagnostics_export,
    api_backup_list, api_backup_create, api_backup_restore, api_backup_delete,
    api_game_saves, api_game_saves_backup, api_game_saves_restore, api_game_saves_delete,
    api_update_check, api_update_open, api_update_ignore,
    api_game_meta, api_games_batch, api_covers_pause,
)

_STARTED_AT = datetime.now().isoformat(timespec="seconds")
_server_ref = None

EXTERNAL_LABELS = {"windows": "Windows 原生程序", "steam": "Steam 客户端", "stream": "串流启动"}
if not IS_WINDOWS:
    EXTERNAL_LABELS = {"stream": "自定义启动器"}

logger = get_logger()
launcher = Launcher()

_state_lock = threading.RLock()
scan_state = {
    "running": False, "phase": "idle", "done": 0, "total": 0, "message": "",
    "summary": None, "error": None, "started_at": None, "finished_at": None,
    "library_version": 1,
}
_runtime_version = None

HERO_KEYWORDS = [
    "最终幻想", "塞尔达", "超级马里奥", "口袋妖怪", "恶魔城", "银河战士", "火焰纹章",
    "合金装备", "生化危机", "街头霸王", "拳皇", "合金弹头", "魂斗罗", "勇者斗恶龙",
    "时空之轮", "黄金太阳", "逆转裁判", "马里奥赛车", "索尼克", "斑鸠", "格兰蒂亚",
    "光明力量", "梦幻模拟战", "超级银河战士", "超级大金刚", "洛克人", "星之卡比", "牧场物语",
]
HERO_PLATFORMS = ("psx", "snes", "gba", "nes", "n64", "gb", "gbc", "nds", "genesis", "dreamcast",
                  "psp", "saturn", "fbneo", "cps1", "cps2", "neogeo", "pcengine", "wonderswan")
HERO_PICKS = [
    ("psx", [r"^最终幻想\s*7$", r"最终幻想\s*7"]),
    ("n64", [r"塞尔达传说.*时.*笛", r"塞尔达传说"]),
    ("snes", [r"最终幻想\s*6", r"超级银河战士", r"塞尔达传说"]),
    ("gba", [r"口袋妖怪[-－\s]*(红宝石|绿宝石|火红|叶绿)", r"黄金太阳", r"逆转裁判"]),
    ("nes", [r"超级马里奥兄弟\s*3", r"^魂斗罗$"]),
    ("neogeo", [r"^拳皇\s*2002$", r"拳皇", r"合金弹头"]),
    ("fbneo", [r"街头霸王", r"拳皇|合金弹头"]),
    ("gbc", [r"口袋妖怪.*(金|银|水晶)"]),
    ("nds", [r"勇者斗恶龙\s*9"]),
    ("pgm", [r"三国战纪"]),
]


# ---------------------------------------------------------------------------
# Library helpers
# ---------------------------------------------------------------------------
def _bios_status(platform_id):
    p = PLATFORM_BY_ID.get(platform_id) or {}
    req = p.get("bios") or []
    missing = [f for f in req if not (SYSTEM_DIR / f).is_file()]
    return {"required": req, "missing": missing, "ok": len(missing) == 0}


def _core_name(core):
    return CORE_INFO.get(core, {}).get("name", core or "")


def _loads_tags(s):
    try:
        v = json.loads(s or "[]")
        return v if isinstance(v, list) else []
    except Exception:
        return []


def _row_get(row, key, default=None):
    try:
        return row[key]
    except (IndexError, KeyError):
        return default


def row_to_item(row):
    p = PLATFORM_BY_ID.get(row["platform"], {})
    cover = row["cover_path"]
    is_ext = row["platform"] in EXTERNAL_PLATFORMS
    core = row["core"] or ""
    core_name = _core_name(core)
    if not core_name and is_ext:
        core_name = EXTERNAL_LABELS.get(row["platform"], "")
    custom = (_row_get(row, "custom_title", "") or "").strip()
    return {
        "id": row["id"],
        "title": custom or row["title"],
        "original_title": row["title"],
        "custom_title": custom,
        "cover_status": _row_get(row, "cover_status", "") or "",
        "cover_error": _row_get(row, "cover_error", "") or "",
        "subtitle": row["raw_title"],
        "filename": row["filename"],
        "platform": row["platform"],
        "platform_name": p.get("name", row["platform"]),
        "platform_short": p.get("short", ""),
        "platform_color": p.get("color", "#7c5cff"),
        "platform_color2": p.get("color2", "#1e1b4b"),
        "collection": row["collection"] or "",
        "subcategory": row["subcategory"] or "",
        "year": row["year"],
        "rating": row["rating"] or 0,
        "genre": row["genre"] or "",
        "cover_url": f"/api/cover/{row['id']}?v={abs(hash(cover)) % 100000}" if cover else None,
        "has_video": bool(row["video_path"]),
        "favorite": bool(row["favorite"]),
        "play_count": row["play_count"] or 0,
        "total_play_sec": row["total_play_sec"] or 0,
        "last_played": row["last_played"],
        "size": row["size"] or 0,
        "core": core,
        "core_name": core_name,
        "core_installed": True if is_ext else (launcher.core_installed(core) if core else False),
        "is_dup": bool(row["is_dup"]),
        "tags": _loads_tags(row["tags"]),
        "external": is_ext,
        "source": _row_get(row, "source", "rom") or "rom",
        "disc_count": int(_row_get(row, "disc_count", 0) or 0),
        "hidden": bool(_row_get(row, "hidden", 0)),
    }


def row_to_detail(row, conn):
    item = row_to_item(row)
    p = PLATFORM_BY_ID.get(row["platform"], {})
    is_ext = row["platform"] in EXTERNAL_PLATFORMS
    cores = []
    if not is_ext:
        for c in p.get("cores", []):
            cores.append({"id": c, "name": _core_name(c), "installed": launcher.core_installed(c),
                          "desc": CORE_INFO.get(c, {}).get("desc", "")})
    bios = {"required": [], "missing": [], "ok": True} if is_ext else _bios_status(row["platform"])
    warnings = []
    if not is_ext:
        if not item["core_installed"]:
            warnings.append(f"默认核心 {item['core_name']} 尚未安装，请先到「模拟器核心」安装")
        if not bios["ok"]:
            warnings.append("缺少 BIOS 文件：" + "、".join(bios["missing"]))
        if row["platform"] == "pc98":
            warnings.append("PC-98 为实验性支持，部分游戏可能无法正常运行")
        if row["platform"] == "naomi":
            warnings.append("NAOMI 街机需要 BIOS 与配套 CHD，首次加载可能较慢")
    related = []
    rows = conn.execute(
        "SELECT * FROM games WHERE platform=? AND id!=? AND is_dup=0 AND cover_path IS NOT NULL "
        "ORDER BY (favorite=1) DESC, rating DESC, play_count DESC, RANDOM() LIMIT 6",
        (row["platform"], row["id"]),
    ).fetchall()
    for r in rows:
        related.append(row_to_item(r))
    discs = []
    try:
        parsed = json.loads(_row_get(row, "discs", "") or "[]")
        if isinstance(parsed, list):
            discs = [str(x) for x in parsed]
    except Exception:
        discs = []
    last_session = None
    h = conn.execute(
        "SELECT started_at, ended_at, duration_sec, core, status, save_slots FROM play_history "
        "WHERE game_id=? ORDER BY id DESC LIMIT 1", (row["id"],)
    ).fetchone()
    if h:
        slots = {}
        try:
            slots = json.loads(h["save_slots"] or "{}")
        except Exception:
            slots = {}
        last_session = {
            "started_at": h["started_at"], "ended_at": h["ended_at"],
            "duration_sec": h["duration_sec"] or 0, "core": h["core"] or "",
            "status": h["status"] or "", "save_slots": slots if isinstance(slots, dict) else {},
        }
    item.update({
        "description": row["description"] or "",
        "custom_title": (_row_get(row, "custom_title", "") or "").strip(),
        "original_title": row["title"],
        "cover_status": _row_get(row, "cover_status", "") or "",
        "developer": row["developer"] or "",
        "publisher": row["publisher"] or "",
        "players": row["players"] or "",
        "release_date": row["release_date"] or "",
        "path": row["path"],
        "rel_path": row["rel_path"] or "",
        "ext": row["ext"] or "",
        "folder": row["folder"] or "",
        "video_url": f"/api/video/{row['id']}" if row["video_path"] else None,
        "cores": cores,
        "bios": bios,
        "warnings": warnings,
        "related": related,
        "save_dir": str(SAVES_DIR),
        "meta_source": row["meta_source"] or "",
        "external": is_ext,
        "source": _row_get(row, "source", "rom") or "rom",
        "launch_exe": _row_get(row, "launch_exe", "") or "",
        "launch_args": _row_get(row, "launch_args", "") or "",
        "launch_cwd": _row_get(row, "launch_cwd", "") or "",
        "steam_appid": _row_get(row, "steam_appid"),
        "disc_count": int(_row_get(row, "disc_count", 0) or 0),
        "discs": discs,
        "last_session": last_session,
    })
    return item


def platform_counts(conn, include_dups=False):
    where = "WHERE hidden=0" if include_dups else "WHERE is_dup=0 AND hidden=0"
    rows = conn.execute(f"SELECT platform, COUNT(*) AS c, SUM(size) AS s FROM games {where} GROUP BY platform").fetchall()
    return {r["platform"]: {"count": r["c"], "size": r["s"] or 0} for r in rows}


def platform_list(conn, include_dups=False, sort_by_count=True):
    counts = platform_counts(conn, include_dups)
    out = []
    for p in PLATFORMS:
        c = counts.get(p["id"])
        if not c:
            continue
        is_ext = bool(p.get("external"))
        installed = [launcher.core_installed(core) for core in p.get("cores", [])]
        bios = {"ok": True} if is_ext else _bios_status(p["id"])
        out.append({
            "id": p["id"], "name": p["name"], "short": p["short"], "group": p["group"],
            "brand": p["brand"], "color": p["color"], "color2": p["color2"], "icon": p["icon"],
            "desc": p["desc"], "count": c["count"], "size": c["size"],
            "cores": p.get("cores", []), "core_installed": True if is_ext else any(installed),
            "bios_ok": bios["ok"], "order": PLATFORM_ORDER.get(p["id"], 999),
        })
    if sort_by_count:
        out.sort(key=lambda x: (-x["count"], x["order"]))
    else:
        out.sort(key=lambda x: x["order"])
    return out


def _get_retroarch_version():
    global _runtime_version
    if _runtime_version is not None:
        return _runtime_version
    _runtime_version = ""
    try:
        ra = ps.resolve_retroarch(load_settings())
        if ra is None:
            return _runtime_version
        prefix, env_extra = ps.retroarch_launch_spec(ra)
        env = dict(os.environ)
        env.update(env_extra)
        r = subprocess.run([*prefix, "--version"], capture_output=True, timeout=6, env=env)
        text = (r.stdout or b"").decode("utf-8", errors="replace") + (r.stderr or b"").decode("utf-8", errors="replace")
        m = re.search(r"Version:\s*([^\s]+)", text)
        if m:
            _runtime_version = m.group(1)
    except Exception:
        pass
    return _runtime_version


def build_stats(conn, include_dups=False):
    where = "WHERE hidden=0" if include_dups else "WHERE is_dup=0 AND hidden=0"
    row = conn.execute(
        f"SELECT COUNT(*) AS n, COALESCE(SUM(size),0) AS sz, "
        f"SUM(CASE WHEN favorite=1 THEN 1 ELSE 0 END) AS fav, "
        f"SUM(CASE WHEN cover_path IS NOT NULL THEN 1 ELSE 0 END) AS covers, "
        f"SUM(CASE WHEN last_played IS NOT NULL THEN 1 ELSE 0 END) AS played, "
        f"COALESCE(SUM(total_play_sec),0) AS play_sec FROM games {where}"
    ).fetchone()
    total_all = conn.execute("SELECT COUNT(*) AS n FROM games").fetchone()["n"]
    hidden_count = conn.execute("SELECT COUNT(*) AS n FROM games WHERE is_dup=0 AND hidden=1").fetchone()["n"]
    cores_total = len(CORE_INFO)
    cores_installed = sum(1 for c in CORE_INFO if launcher.core_installed(c))
    plat_count = conn.execute(f"SELECT COUNT(DISTINCT platform) AS n FROM games {where}").fetchone()["n"]
    return {
        "total": row["n"], "total_all": total_all, "total_size": row["sz"],
        "favorites": row["fav"] or 0, "covers": row["covers"] or 0,
        "played": row["played"] or 0, "total_play_sec": row["play_sec"] or 0,
        "platforms": plat_count, "cores_total": cores_total, "cores_installed": cores_installed,
        "hidden": hidden_count,
    }


_hero_lock = threading.Lock()
_hero_last_ids = set()


def _hero_candidates(conn):
    """构建大广告候选池：精选经典 + 关键词命中 + 高评分多平台游戏，供每次随机挑选。"""
    pool = []
    seen = set()

    def add(r):
        if r is not None and r["id"] not in seen:
            seen.add(r["id"])
            pool.append(r)

    used_platforms = set()
    # First try hand-picked, recognizable classics (must have a cover; prefer ones with a description).
    for plat, patterns in HERO_PICKS:
        rows = conn.execute(
            "SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND platform=? AND cover_path IS NOT NULL "
            "ORDER BY (description!='') DESC, rating DESC, play_count DESC, id ASC LIMIT 150", (plat,),
        ).fetchall()
        for rx in patterns:
            hit = next((r for r in rows if re.search(rx, r["title"] or "", re.I)), None)
            if hit is not None:
                add(hit)
                used_platforms.add(plat)
                break
    marks = ",".join("?" for _ in HERO_PLATFORMS)
    for kw in HERO_KEYWORDS:
        if len(pool) >= 24:
            break
        rows = conn.execute(
            f"SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND cover_path IS NOT NULL "
            f"AND title LIKE ? AND platform IN ({marks}) "
            f"ORDER BY (description!='') DESC, rating DESC, play_count DESC LIMIT 24",
            (f"%{kw}%", *HERO_PLATFORMS),
        ).fetchall()
        for r in rows:
            if r["platform"] in used_platforms:
                continue
            add(r)
            used_platforms.add(r["platform"])
            break
    # 补充更多高评分游戏（每个平台最多 2 款），扩大每次可轮换的范围
    rows = conn.execute(
        "SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND cover_path IS NOT NULL "
        "ORDER BY (description!='') DESC, rating DESC, play_count DESC, id ASC LIMIT 300"
    ).fetchall()
    per_plat = {}
    for r in rows:
        if len(pool) >= 30:
            break
        if r["id"] in seen:
            continue
        c = per_plat.get(r["platform"], 0)
        if c >= 2:
            continue
        add(r)
        per_plat[r["platform"]] = c + 1
    if not pool:
        rows = conn.execute(
            "SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND cover_path IS NOT NULL ORDER BY play_count DESC, rating DESC LIMIT 6"
        ).fetchall()
        for r in rows:
            add(r)
    return pool


def _hero_pick(conn):
    """每次请求从候选池随机挑选 6 款（尽量与上次不同、平台不重复），让大广告轮播常看常新。"""
    global _hero_last_ids
    pool = _hero_candidates(conn)
    if not pool:
        return []
    with _hero_lock:
        last = set(_hero_last_ids)
    fresh = [r for r in pool if r["id"] not in last]
    stale = [r for r in pool if r["id"] in last]
    random.shuffle(fresh)
    random.shuffle(stale)
    ordered = fresh + stale
    chosen = []
    chosen_ids = set()
    used_platforms = set()
    for r in ordered:
        if len(chosen) >= 6:
            break
        if r["platform"] in used_platforms:
            continue
        chosen.append(r)
        chosen_ids.add(r["id"])
        used_platforms.add(r["platform"])
    for r in ordered:
        if len(chosen) >= 6:
            break
        if r["id"] in chosen_ids:
            continue
        chosen.append(r)
        chosen_ids.add(r["id"])
    random.shuffle(chosen)
    with _hero_lock:
        _hero_last_ids = chosen_ids
    out = []
    for r in chosen:
        item = row_to_item(r)
        item.update({
            "description": r["description"] or "",
            "developer": r["developer"] or "",
            "publisher": r["publisher"] or "",
            "genre": r["genre"] or "",
            "players": r["players"] or "",
            "bios_ok": _bios_status(r["platform"])["ok"],
        })
        out.append(item)
    return out


def _recent_games(conn, limit=8):
    rows = conn.execute(
        "SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND last_played IS NOT NULL ORDER BY last_played DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [row_to_item(r) for r in rows]


def _favorite_games(conn, limit=8):
    rows = conn.execute(
        "SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND favorite=1 ORDER BY favorite_at DESC, id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [row_to_item(r) for r in rows]


def _featured_games(conn, limit=12):
    rows = conn.execute(
        "SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND cover_path IS NOT NULL AND rating>=4.0 "
        "ORDER BY rating DESC, play_count DESC, id ASC LIMIT ?",
        (limit,),
    ).fetchall()
    if len(rows) < limit:
        seen = {r["id"] for r in rows}
        extra = conn.execute(
            "SELECT * FROM games WHERE is_dup=0 AND hidden=0 AND cover_path IS NOT NULL ORDER BY rating DESC, play_count DESC LIMIT ?",
            (limit * 2,),
        ).fetchall()
        for r in extra:
            if len(rows) >= limit:
                break
            if r["id"] not in seen:
                rows.append(r)
                seen.add(r["id"])
    return [row_to_item(r) for r in rows]


def api_home():
    settings = load_settings()
    conn = get_conn()
    try:
        stats = build_stats(conn, include_dups=bool(settings.get("show_duplicates")))
        hero = _hero_pick(conn)
        recent = _recent_games(conn, 10)
        favorites = _favorite_games(conn, 10)
        featured = _featured_games(conn, 12)
        platforms = platform_list(conn, include_dups=False, sort_by_count=True)
        # 玩过的平台排在前面：按最近游玩时间倒序，其余保持按游戏数量排序
        played_at = {}
        for r in conn.execute(
            "SELECT platform, MAX(last_played) AS lp FROM games WHERE is_dup=0 AND hidden=0 AND last_played IS NOT NULL GROUP BY platform"
        ):
            if r["lp"]:
                played_at[r["platform"]] = r["lp"]
        if played_at:
            played_plats = sorted([p for p in platforms if p["id"] in played_at],
                                  key=lambda p: played_at[p["id"]], reverse=True)
            others = [p for p in platforms if p["id"] not in played_at]
            platforms = played_plats + others
        bios_plats = []
        for p in PLATFORMS:
            if p.get("bios"):
                b = _bios_status(p["id"])
                bios_plats.append({"id": p["id"], "name": p["name"], **b})
        missing_bios = [b for b in bios_plats if not b["ok"]]
    finally:
        conn.close()
    return {
        "hero": hero, "recent": recent, "favorites": favorites, "featured": featured,
        "platforms": platforms, "stats": stats,
        "bios_missing": len(missing_bios), "bios_total": len(bios_plats),
        "scan": get_scan_status(),
        "covers": covers.status(),
        "settings": public_settings(settings),
        "app": {"name": APP_NAME, "version": APP_VERSION, "platform": ps.PLATFORM},
    }


def public_settings(settings):
    return {k: v for k, v in settings.items() if k != "last_scan_root"}


# ---------------------------------------------------------------------------
# Games query
# ---------------------------------------------------------------------------
def _build_search_clause(q):
    terms = expand_query(q)
    if not terms:
        return "", []
    clauses = []
    params = []
    seen = set()
    for t in terms:
        t = t.strip()
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        like = f"%{t}%"
        compact = "%" + re.sub(r"\s+", "", t) + "%"
        clauses.append("(title LIKE ? OR custom_title LIKE ? OR raw_title LIKE ? OR filename LIKE ? OR pinyin LIKE ? OR initials LIKE ? OR developer LIKE ? OR genre LIKE ?)")
        params.extend([like, like, like, like, compact, compact, like, like])
    return "(" + " OR ".join(clauses) + ")", params


def api_games(params):
    settings = load_settings()
    platform = (params.get("platform") or [""])[0].strip()
    collection = (params.get("collection") or [""])[0].strip()
    q = (params.get("q") or [""])[0].strip()
    sort = (params.get("sort") or ["default"])[0]
    try:
        page = max(1, int((params.get("page") or ["1"])[0]))
    except ValueError:
        page = 1
    try:
        page_size = min(120, max(12, int((params.get("page_size") or ["48"])[0])))
    except ValueError:
        page_size = 48
    favorites = (params.get("favorites") or ["0"])[0] == "1"
    recent = (params.get("recent") or ["0"])[0] == "1"
    include_dups = (params.get("include_dups") or ["0"])[0] == "1" or bool(settings.get("show_duplicates"))
    year = (params.get("year") or [""])[0].strip()
    genre = (params.get("genre") or [""])[0].strip()
    played = (params.get("played") or [""])[0].strip()
    has_save = (params.get("has_save") or [""])[0].strip()
    has_cover = (params.get("has_cover") or [""])[0].strip()
    hidden = (params.get("hidden") or [""])[0].strip() == "1"
    if platform and platform not in PLATFORM_BY_ID:
        platform = ""

    where = []
    args = []
    if not include_dups:
        where.append("is_dup=0")
    where.append("hidden=1" if hidden else "hidden=0")
    if favorites:
        where.append("favorite=1")
    if recent:
        where.append("last_played IS NOT NULL")
    if platform:
        where.append("platform=?")
        args.append(platform)
    if collection:
        where.append("collection=?")
        args.append(collection)
    if year:
        if year == "none":
            where.append("year IS NULL")
        elif year.isdigit():
            where.append("year=?")
            args.append(int(year))
    if genre:
        where.append("genre LIKE ?")
        args.append(f"%{genre}%")
    if played == "1":
        where.append("last_played IS NOT NULL")
    elif played == "0":
        where.append("last_played IS NULL")
    if has_save in ("0", "1"):
        saved_ids = sorted(saves.saved_game_ids())
        if saved_ids:
            clause = "id " + ("" if has_save == "1" else "NOT ") + "IN (SELECT value FROM json_each(?))"
            where.append(clause)
            args.append(json.dumps(saved_ids))
        elif has_save == "1":
            where.append("1=0")
    if has_cover == "1":
        where.append("cover_path IS NOT NULL AND cover_path != ''")
    elif has_cover == "0":
        where.append("(cover_path IS NULL OR cover_path = '')")
    if q:
        clause, sparams = _build_search_clause(q)
        if clause:
            where.append(clause)
            args.extend(sparams)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    order_params = []
    if sort == "title":
        order = "sort_title COLLATE NOCASE ASC, id ASC"
    elif sort == "recent":
        order = "last_played DESC, id DESC"
    elif sort == "rating":
        order = "rating DESC, sort_title COLLATE NOCASE ASC"
    elif sort == "year":
        order = "(year IS NULL) ASC, year ASC, sort_title COLLATE NOCASE ASC"
    elif sort == "size":
        order = "size DESC, sort_title COLLATE NOCASE ASC"
    elif sort == "plays":
        order = "play_count DESC, last_played DESC, sort_title COLLATE NOCASE ASC"
    elif q:
        # Relevance ranking: exact > prefix > contains > compact/pinyin > alias terms.
        qt = q.strip()
        compact_q = re.sub(r"\s+", "", qt)
        like_q = f"%{qt}%"
        prefix_q = f"{qt}%"
        compact_like = f"%{compact_q}%"
        first_alias = None
        for t in expand_query(q)[1:]:
            t = t.strip()
            if t and t.lower() != qt.lower():
                first_alias = t
                break
        score_sql = (
            "CASE WHEN title = ? THEN 0 "
            "WHEN title LIKE ? THEN 1 "
            "WHEN title LIKE ? THEN 2 "
            "WHEN REPLACE(REPLACE(REPLACE(REPLACE(title,' ',''),'-',''),'·',''),'：','') LIKE ? THEN 2 "
        )
        order_params = [qt, prefix_q, like_q, compact_like]
        tokens = [t for t in re.split(r"\s+", qt) if t]
        if len(tokens) > 1:
            parts = ["REPLACE(REPLACE(title,' ',''),'-','') LIKE ?" for _ in tokens]
            score_sql += "WHEN (" + " AND ".join(parts) + ") THEN 2 "
            order_params += [f"%{t}%" for t in tokens]
        score_sql += (
            "WHEN pinyin LIKE ? OR initials LIKE ? THEN 3 "
            "WHEN raw_title LIKE ? THEN 4 "
        )
        order_params += [compact_like, compact_like, like_q]
        if first_alias:
            score_sql += "WHEN title LIKE ? THEN 5 "
            order_params.append(f"%{first_alias}%")
        score_sql += "ELSE 9 END"
        order = (f"{score_sql} ASC, (rating > 0) DESC, rating DESC, play_count DESC, "
                 "sort_title COLLATE NOCASE ASC, id ASC")
    else:
        if platform:
            order = "sort_title COLLATE NOCASE ASC, id ASC"
        else:
            order = "platform_order ASC, sort_title COLLATE NOCASE ASC, id ASC"

    conn = get_conn()
    try:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM games {where_sql}", args).fetchone()["n"]
        offset = (page - 1) * page_size
        rows = conn.execute(
            f"SELECT * FROM games {where_sql} ORDER BY {order} LIMIT ? OFFSET ?",
            (*args, *order_params, page_size, offset),
        ).fetchall()
        items = [row_to_item(r) for r in rows]
        collections = []
        platform_info = None
        filter_scope = "is_dup=0 AND hidden=0" + (" AND platform=?" if platform else "")
        filter_args = (platform,) if platform else ()
        years = [r["year"] for r in conn.execute(
            f"SELECT DISTINCT year FROM games WHERE {filter_scope} AND year IS NOT NULL ORDER BY year DESC LIMIT 80",
            filter_args)]
        genres = [r["genre"] for r in conn.execute(
            f"SELECT genre FROM games WHERE {filter_scope} AND genre != '' GROUP BY genre ORDER BY COUNT(*) DESC LIMIT 30",
            filter_args)]
        hidden_count = conn.execute(
            f"SELECT COUNT(*) AS n FROM games WHERE is_dup=0 AND hidden=1" + (" AND platform=?" if platform else ""),
            filter_args).fetchone()["n"]
        filter_meta = {"years": years, "genres": genres, "hidden_count": hidden_count}
        if platform:
            p = PLATFORM_BY_ID[platform]
            base_where = ["platform=?", "is_dup=0"] if not include_dups else ["platform=?"]
            crows = conn.execute(
                f"SELECT collection, COUNT(*) AS c FROM games WHERE {' AND '.join(base_where)} GROUP BY collection ORDER BY c DESC",
                (platform,),
            ).fetchall()
            collections = [{"name": r["collection"] or "精选", "count": r["c"]} for r in crows]
            installed = [launcher.core_installed(c) for c in p.get("cores", [])]
            is_ext = bool(p.get("external"))
            platform_info = {
                "id": p["id"], "name": p["name"], "short": p["short"], "brand": p["brand"],
                "color": p["color"], "color2": p["color2"], "icon": p["icon"], "desc": p["desc"],
                "count": sum(c["count"] for c in collections), "cores": p.get("cores", []),
                "core_installed": True if is_ext else any(installed),
                "bios": {"required": [], "missing": [], "ok": True} if is_ext else _bios_status(platform),
                "external": is_ext,
            }
    finally:
        conn.close()
    return {
        "items": items, "total": total, "page": page, "page_size": page_size,
        "has_more": offset + len(items) < total, "collections": collections,
        "platform": platform_info, "sort": sort,
        "include_dups": include_dups, "filters": filter_meta,
    }


def api_game_detail(game_id):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
        if row is None:
            return None
        return row_to_detail(row, conn)
    finally:
        conn.close()


def api_favorite(body):
    game_id = body.get("id")
    fav = 1 if body.get("favorite") else 0
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM games WHERE id=?", (game_id,)).fetchone()
        if row is None:
            return {"ok": False, "error": "游戏不存在"}
        with conn:
            conn.execute("UPDATE games SET favorite=?, favorite_at=? WHERE id=?",
                         (fav, datetime.now().isoformat(timespec="seconds") if fav else None, game_id))
        return {"ok": True, "id": game_id, "favorite": bool(fav)}
    finally:
        conn.close()


def api_game_rename(body):
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    new_title = (body.get("title") or "").strip()
    if len(new_title) > 100:
        return {"ok": False, "error": "游戏名称过长"}
    conn = get_conn()
    has_cover = False
    try:
        row = conn.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
        if row is None:
            return {"ok": False, "error": "游戏不存在"}
        original = row["title"] or ""
        custom = new_title if new_title and new_title != original else None
        display = custom or original
        py, initials = _pinyin_fields(display)
        sort_title = py or display.lower()
        with conn:
            conn.execute(
                "UPDATE games SET custom_title=?, sort_title=?, pinyin=?, initials=? WHERE id=?",
                (custom, sort_title, py, initials, gid),
            )
            conn.execute("UPDATE play_history SET title=? WHERE game_id=?", (display, gid))
        has_cover = bool(row["cover_path"]) and os.path.isfile(row["cover_path"])
    finally:
        conn.close()
    settings = load_settings()
    if not has_cover and settings.get("auto_cover_fetch", True):
        conn = get_conn()
        try:
            with conn:
                conn.execute("UPDATE games SET cover_status='' WHERE id=?", (gid,))
        finally:
            conn.close()
        covers.fetch_one(gid, force=True)
    return {"ok": True, "detail": api_game_detail(gid)}
def api_covers_status():
    return {"ok": True, "status": covers.status()}


def api_covers_start(body):
    only_failed = bool(body.get("retry_failed"))
    force = bool(body.get("force")) or only_failed
    ids = body.get("ids") if isinstance(body.get("ids"), list) else None
    added = covers.start_missing(force=force, ids=ids, only_failed=only_failed)
    return {"ok": True, "queued": added, "status": covers.status()}
def api_covers_fetch(body):
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    covers.fetch_one(gid, force=bool(body.get("force", True)))
    return {"ok": True, "status": covers.status()}


def api_random(params):
    platform = (params.get("platform") or [""])[0].strip()
    q = (params.get("q") or [""])[0].strip()
    favorites = (params.get("favorites") or ["0"])[0] == "1"
    where = ["is_dup=0", "hidden=0"]
    args = []
    if platform and platform in PLATFORM_BY_ID:
        where.append("platform=?")
        args.append(platform)
    if favorites:
        where.append("favorite=1")
    if q:
        clause, sparams = _build_search_clause(q)
        if clause:
            where.append(clause)
            args.extend(sparams)
    conn = get_conn()
    try:
        row = conn.execute(
            f"SELECT * FROM games WHERE {' AND '.join(where)} ORDER BY RANDOM() LIMIT 1", args
        ).fetchone()
        return {"ok": True, "game": row_to_item(row) if row else None}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Scan state
# ---------------------------------------------------------------------------
def get_scan_status():
    with _state_lock:
        s = dict(scan_state)
        s["summary"] = dict(scan_state["summary"]) if scan_state.get("summary") else None
        return s


def _progress_cb(info):
    with _state_lock:
        scan_state.update(info)
        scan_state["running"] = True


def start_scan_async():
    with _state_lock:
        if scan_state["running"]:
            return get_scan_status()
        scan_state.update({
            "running": True, "phase": "starting", "done": 0, "total": 0,
            "message": "准备扫描…", "summary": None, "error": None,
            "started_at": datetime.now().isoformat(timespec="seconds"), "finished_at": None,
        })

    def run():
        try:
            summary = scan_library(progress=_progress_cb)
            with _state_lock:
                scan_state["running"] = False
                scan_state["phase"] = "done" if summary.get("ok") else "error"
                scan_state["summary"] = summary if summary.get("ok") else None
                scan_state["error"] = None if summary.get("ok") else summary.get("error", "扫描失败")
                scan_state["message"] = "扫描完成" if summary.get("ok") else (summary.get("error") or "扫描失败")
                scan_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
                if summary.get("ok"):
                    scan_state["library_version"] += 1
                    scan_state["done"] = summary.get("total", 0)
                    scan_state["total"] = summary.get("total", 0)
            st = load_settings()
            if summary.get("ok") and st.get("auto_cover_fetch", True) and st.get("wizard_done"):
                try:
                    covers.start_missing(force=False)
                except Exception as e:
                    logger.warning("cover fetch start after scan failed: %s", e)
        except Exception as e:
            logger.error("scan crashed: %s\n%s", e, traceback.format_exc())
            with _state_lock:
                scan_state["running"] = False
                scan_state["phase"] = "error"
                scan_state["error"] = f"扫描异常：{e}"
                scan_state["message"] = scan_state["error"]
                scan_state["finished_at"] = datetime.now().isoformat(timespec="seconds")

    threading.Thread(target=run, daemon=True).start()
    return get_scan_status()


# ---------------------------------------------------------------------------
# Cores & settings
# ---------------------------------------------------------------------------
def api_cores():
    settings = load_settings()
    cores = launcher.all_cores_public()
    for c in cores:
        c["platform_names"] = [PLATFORM_BY_ID[p]["name"] for p in c["platforms"] if p in PLATFORM_BY_ID]
    bios = []
    for p in PLATFORMS:
        if p.get("bios"):
            bios.append({"id": p["id"], "name": p["name"], **(_bios_status(p["id"]))})
    roots = get_rom_roots(settings)
    linkdir = Path(roots[0]) / ".retrox_links" if roots else None
    ra = ps.resolve_retroarch(settings)
    core_dirs = ps.retroarch_core_dirs(settings)
    shown_core_dir = next((d for d in core_dirs if d.is_dir()), CORES_DIR)
    runtime = {
        "version": _get_retroarch_version(), "exe_exists": ra is not None,
        "exe_path": str(ra) if ra else "", "cores_dir": str(shown_core_dir),
        "system_dir": str(SYSTEM_DIR), "cfg_path": str(RETROARCH_CFG),
        "rom_root": roots[0] if roots else "",
        "rom_roots": roots,
        "link_dir": str(linkdir) if linkdir else "",
        "link_dir_exists": bool(linkdir and linkdir.is_dir()),
        "junction_ok": os.path.exists(str(LINK_JUNCTION)),
        "driver": settings.get("video_driver", DEFAULT_VIDEO_DRIVER),
        "platform": ps.PLATFORM,
    }
    missing = [c["id"] for c in cores if not c["installed"]]
    return {
        "cores": cores,
        "summary": {"installed": len(cores) - len(missing), "total": len(cores), "missing": missing},
        "bios": bios, "runtime": runtime,
        "unsupported": get_unsupported_counts(roots),
        "downloading": any((c.get("download") or {}).get("status") == "downloading" for c in cores),
    }


def api_core_install(body):
    if body.get("all"):
        started = []
        for core in CORE_INFO:
            if not launcher.core_installed(core):
                launcher.start_core_install(core)
                started.append(core)
        return {"ok": True, "started": started}
    core = body.get("core")
    try:
        res = launcher.start_core_install(core)
        return res
    except LaunchError as e:
        return {"ok": False, "error": e.message, "code": e.code}


def api_settings_update(body):
    settings = load_settings()
    old = dict(settings)
    if "rom_roots" in body or "rom_root" in body:
        if "rom_roots" in body:
            raw_roots = body.get("rom_roots")
            if not isinstance(raw_roots, list):
                return {"ok": False, "error": "ROM 目录列表格式不正确"}
            candidates = raw_roots
        else:
            candidates = [body.get("rom_root")]
        roots = []
        for item in candidates:
            d = os.path.normpath(str(item or "").strip().strip('"'))
            if not d or not Path(d).is_dir():
                return {"ok": False, "error": f"ROM 目录不存在，请检查路径：{item or ''}"}
            if all(os.path.normcase(x) != os.path.normcase(d) for x in roots):
                roots.append(d)
        if not roots:
            return {"ok": False, "error": "请至少添加一个有效的 ROM 目录"}
        settings["rom_roots"] = roots
        settings["rom_root"] = roots[0]
    for key in ("fullscreen", "video_smooth", "integer_scale", "show_duplicates", "auto_scan", "steam_cover",
                "auto_cover_fetch"):
        if key in body:
            settings[key] = bool(body[key])
    if "language" in body and body["language"] in ("auto", "zh", "en"):
        settings["language"] = body["language"]
    if "video_driver" in body and body["video_driver"] in VALID_VIDEO_DRIVERS:
        settings["video_driver"] = body["video_driver"]
    if "retroarch_path" in body and isinstance(body["retroarch_path"], str):
        rp = body["retroarch_path"].strip().strip('"')
        if rp:
            rp = os.path.expanduser(rp)
            if os.path.isdir(rp):
                cand = ""
                for name in (ps.RETROARCH_BIN_NAME, "RetroArch.AppImage", "retroarch.AppImage", "AppRun"):
                    if ps.is_executable_file(Path(rp) / name):
                        cand = str(Path(rp) / name)
                        break
                if not cand:
                    return {"ok": False, "error": "该目录中未找到可执行的 RetroArch"}
                rp = cand
            elif not ps.is_executable_file(rp):
                return {"ok": False, "error": "RetroArch 程序不存在或没有可执行权限"}
        settings["retroarch_path"] = rp
        global _runtime_version
        _runtime_version = None
    if "theme" in body and isinstance(body["theme"], str):
        settings["theme"] = body["theme"][:20]
    if "appearance" in body and body["appearance"] in ("dark", "light", "auto"):
        settings["appearance"] = body["appearance"]
    if "wizard_done" in body:
        settings["wizard_done"] = bool(body["wizard_done"])
    if "update_check" in body:
        settings["update_check"] = bool(body["update_check"])
    if "update_feed" in body and isinstance(body["update_feed"], str):
        settings["update_feed"] = body["update_feed"].strip()[:500]
    if "update_ignored" in body and isinstance(body["update_ignored"], str):
        settings["update_ignored"] = body["update_ignored"][:40]
    external_changed = False
    if "win_dirs" in body and isinstance(body["win_dirs"], list):
        dirs = []
        for d in body["win_dirs"]:
            if isinstance(d, str) and d.strip() and os.path.isdir(d.strip()):
                d = os.path.normpath(d.strip())
                if all(os.path.normcase(x) != os.path.normcase(d) for x in dirs):
                    dirs.append(d)
        settings["win_dirs"] = dirs
        external_changed = True
    if "steam_dir" in body and isinstance(body["steam_dir"], str):
        sd = body["steam_dir"].strip().strip('"')
        if sd:
            sd = sd.replace("/", "\\").rstrip("\\")
            if not os.path.isdir(sd):
                return {"ok": False, "error": "Steam 安装目录不存在，请检查路径"}
        settings["steam_dir"] = sd
        external_changed = True
    if "steam_cover" in body:
        external_changed = True
    save_settings(settings)
    launcher.write_retroarch_config(settings)
    scan = None
    ext_summary = None
    new_roots = get_rom_roots(settings)
    old_roots = get_rom_roots(old)
    root_changed = [os.path.normcase(x) for x in new_roots] != [os.path.normcase(x) for x in old_roots]
    if root_changed:
        try:
            stage_bios(new_roots, logger)
            ensure_romlinks(new_roots)
        except Exception as e:
            logger.warning("settings post-update failed: %s", e)
        if body.get("start_scan", True) is not False:
            scan = start_scan_async()
    elif external_changed:
        try:
            ext_summary = ext.sync_external(settings=settings)
        except Exception as e:
            logger.warning("external sync failed: %s", e)
    if body.get("auto_cover_fetch") is True and settings.get("auto_cover_fetch", True):
        try:
            covers.start_missing(force=False)
        except Exception as e:
            logger.warning("cover fetch start failed: %s", e)
    return {"ok": True, "settings": public_settings(settings), "scan": scan,
            "root_changed": root_changed, "external": ext_summary}
def api_open(body):
    which = body.get("which")
    settings = load_settings()
    if which == "game":
        try:
            gid = int(body.get("id"))
            conn = get_conn()
            try:
                row = conn.execute("SELECT path, launch_exe, source FROM games WHERE id=?", (gid,)).fetchone()
            finally:
                conn.close()
            if not row:
                return {"ok": False, "error": "游戏不存在"}
            target = row["path"]
            if row["source"] in ("steam", "stream"):
                target = row["launch_exe"] or ""
            if not target or not os.path.exists(target):
                return {"ok": False, "error": "文件或目录不存在"}
            if ps.open_path(target, select=not os.path.isdir(target)):
                return {"ok": True}
            return {"ok": False, "error": "无法打开文件位置"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    mapping = {
        "data": DATA_DIR, "saves": SAVES_DIR, "states": STATES_DIR, "logs": LOGS_DIR,
        "runtime": RUNTIME_DIR, "rom_root": Path(settings.get("rom_root", "") or DATA_DIR),
        "screenshots": SHOTS_DIR, "backups": backup.BACKUP_DIR,
        "diagnostics": diagnostics.DIAG_DIR, "snapshots": DATA_DIR / "db_snapshots",
        "saves_backups": saves.BACKUP_DIR,
    }
    p = mapping.get(which)
    if not p or not Path(p).exists():
        return {"ok": False, "error": "目录不存在"}
    try:
        if ps.open_path(p):
            return {"ok": True, "path": str(p)}
        return {"ok": False, "error": "无法打开目录"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ---------------------------------------------------------------------------
# 外部游戏（Windows / Steam / 串流）管理接口
# ---------------------------------------------------------------------------
def api_pick(body):
    mode = body.get("mode") or "file"
    title = body.get("title") or "选择"
    path = ext.pick_path(mode if mode in ("folder", "image") else "file", title)
    if path is None:
        return {"ok": True, "path": "", "busy": True}
    return {"ok": True, "path": path}


def api_cover_local(body):
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    ok, msg = covers.set_local_cover(gid, body.get("path") or "")
    if not ok:
        return {"ok": False, "error": msg}
    return {"ok": True, "detail": api_game_detail(gid)}


# ---------------------------------------------------------------------------
def api_external_add(body):
    kind = body.get("kind")
    if kind == "win":
        ok, msg, n = ext.add_win_entry(body.get("path") or "", body.get("title") or "",
                                       body.get("args") or "", body.get("cwd") or "")
        added = n
    elif kind == "stream":
        ok, msg, entry = ext.add_stream_entry(body.get("title") or "", body.get("exe") or "",
                                              body.get("args") or "", body.get("desc") or "",
                                              body.get("cover") or "")
        added = 1 if ok else 0
    else:
        return {"ok": False, "error": "不支持的添加类型"}
    if not ok:
        return {"ok": False, "error": msg}
    try:
        summary = ext.sync_external(settings=load_settings())
    except Exception as e:
        logger.warning("external sync failed: %s", e)
        summary = None
    return {"ok": True, "message": msg, "added": added, "external": summary}


def api_external_remove(body):
    try:
        gid = int(body.get("id"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "无效的游戏编号"}
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
        if row is None:
            return {"ok": False, "error": "游戏不存在"}
        ok, msg = ext.remove_external(row)
        if not ok:
            return {"ok": False, "error": msg}
        with conn:
            conn.execute("DELETE FROM games WHERE id=?", (gid,))
    finally:
        conn.close()
    try:
        summary = ext.sync_external(settings=load_settings())
    except Exception as e:
        logger.warning("external sync failed: %s", e)
        summary = None
    return {"ok": True, "message": msg, "external": summary}


def api_external_refresh(body=None):
    try:
        summary = ext.sync_external(settings=load_settings())
        return {"ok": True, "external": summary}
    except Exception as e:
        return {"ok": False, "error": f"刷新失败：{e}"}


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "RetroXWin/1.0"

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        try:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
        except Exception:
            pass
        super().end_headers()

    # ---- local-only security checks
    def _host_allowed(self):
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            name = host.split("]")[0] + "]"
        else:
            name = host.split(":")[0]
        return name in ("127.0.0.1", "localhost", "[::1]", "::1")

    def _origin_allowed(self):
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        o = origin.lower().rstrip("/")
        host = (self.headers.get("Host") or "").strip().lower()
        if ":" in host:
            hostname, port = host.rsplit(":", 1)
        else:
            hostname, port = host, ""
        allowed = set()
        for h in {hostname, "127.0.0.1", "localhost"}:
            if not h:
                continue
            allowed.add(f"http://{h}" + (f":{port}" if port else ""))
        return o in allowed

    def _post_guard(self, path):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            self._send_json({"ok": False, "error": "请求格式不受支持（需要 application/json）"}, 415)
            return False
        if not self._origin_allowed():
            self._send_json({"ok": False, "error": "forbidden origin"}, 403)
            return False
        sfs = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if sfs and sfs not in ("same-origin", "none"):
            self._send_json({"ok": False, "error": "forbidden site"}, 403)
            return False
        if path == "/api/shutdown":
            if self.headers.get("X-RetroX-Action") != "shutdown":
                self._send_json({"ok": False, "error": "forbidden"}, 403)
                return False
            return True
        if (self.headers.get("X-RetroX") or "") != "1":
            self._send_json({"ok": False, "error": "forbidden"}, 403)
            return False
        return True

    # ---- helpers
    def _send_json(self, obj, status=200):
        if getattr(self, "_lang", "zh") == "en":
            try:
                obj = i18n.translate_payload(obj)
            except Exception:
                pass
        data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_file(self, path, content_type=None, cache="public, max-age=86400"):
        try:
            st = os.stat(path)
        except OSError:
            self.send_error(404)
            return
        ctype = content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(st.st_size))
        self.send_header("Cache-Control", cache)
        self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
        self.end_headers()
        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_download(self, path, filename=None):
        try:
            st = os.stat(path)
        except OSError:
            self.send_error(404)
            return
        name = filename or os.path.basename(str(path))
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(st.st_size))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_video(self, path):
        try:
            size = os.path.getsize(path)
        except OSError:
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(str(path))[0] or "video/mp4"
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        status = 200
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng.strip())
            if m:
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
                elif m.group(1):
                    end = size - 1
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "public, max-age=86400")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(path, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(131072, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0:
            return {}
        raw = self.rfile.read(min(n, 2_000_000))
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    # ---- routing
    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        try:
            try:
                settings = load_settings()
                lang = i18n.resolve_lang(settings, self.headers.get("X-Lang"), self.headers.get("Accept-Language"))
            except Exception:
                lang = "zh"
            self._lang = lang
            i18n.set_lang(lang)
            if not self._host_allowed():
                return self._send_json({"ok": False, "error": "forbidden host"}, 403)
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            params = parse_qs(parsed.query)
            if path.startswith("/api/"):
                self._handle_api(method, path, params)
            else:
                self._handle_static(path)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            logger.error("request error %s: %s\n%s", self.path, e, traceback.format_exc())
            try:
                self._send_json({"ok": False, "error": f"服务器内部错误：{e}"}, 500)
            except Exception:
                pass

    def _handle_api(self, method, path, params):
        if method == "POST":
            if not self._post_guard(path):
                return
            if path == "/api/shutdown":
                self._send_json({"ok": True})
                srv = _server_ref
                if srv is not None:
                    threading.Thread(target=lambda: (time.sleep(0.25), srv.shutdown()), daemon=True).start()
                return
            body = self._read_body()
            if path == "/api/favorite":
                return self._send_json(api_favorite(body))
            if path == "/api/launch":
                try:
                    session = launcher.launch(int(body.get("id")), body.get("core") or None)
                    return self._send_json({"ok": True, "session": session})
                except LaunchError as e:
                    return self._send_json({"ok": False, "error": e.message, "code": e.code, **e.extra}, 400)
                except Exception as e:
                    return self._send_json({"ok": False, "error": f"启动失败：{e}", "code": "launch_error"}, 500)
            if path == "/api/session/stop":
                return self._send_json(launcher.stop_session())
            if path == "/api/session/focus":
                return self._send_json(launcher.focus_game())
            if path == "/api/focus-frontend":
                return self._send_json(launcher.focus_frontend_api())
            if path == "/api/scan":
                return self._send_json({"ok": True, "scan": start_scan_async()})
            if path == "/api/cores/install":
                return self._send_json(api_core_install(body))
            if path == "/api/settings":
                return self._send_json(api_settings_update(body))
            if path == "/api/open":
                return self._send_json(api_open(body))
            if path == "/api/pick":
                return self._send_json(api_pick(body))
            if path == "/api/external/add":
                return self._send_json(api_external_add(body))
            if path == "/api/external/remove":
                return self._send_json(api_external_remove(body))
            if path == "/api/external/refresh":
                return self._send_json(api_external_refresh(body))
            if path == "/api/game/rename":
                return self._send_json(api_game_rename(body))
            if path == "/api/covers/start":
                return self._send_json(api_covers_start(body))
            if path == "/api/covers/pause":
                return self._send_json(api_covers_pause(body))
            if path == "/api/covers/fetch":
                return self._send_json(api_covers_fetch(body))
            if path == "/api/cover/local":
                return self._send_json(api_cover_local(body))
            if path == "/api/game/meta":
                return self._send_json(api_game_meta(body))
            if path == "/api/games/batch":
                return self._send_json(api_games_batch(body))
            if path == "/api/backup/create":
                return self._send_json(api_backup_create(body))
            if path == "/api/backup/restore":
                return self._send_json(api_backup_restore(body))
            if path == "/api/backup/delete":
                return self._send_json(api_backup_delete(body))
            if path == "/api/game/saves/backup":
                return self._send_json(api_game_saves_backup(body))
            if path == "/api/game/saves/restore":
                return self._send_json(api_game_saves_restore(body))
            if path == "/api/game/saves/delete":
                return self._send_json(api_game_saves_delete(body))
            if path == "/api/update/check":
                return self._send_json(api_update_check(body))
            if path == "/api/update/open":
                return self._send_json(api_update_open(body))
            if path == "/api/update/ignore":
                return self._send_json(api_update_ignore(body))
            if path == "/api/diagnostics/export":
                return self._send_json(api_diagnostics_export(body))
            return self._send_json({"ok": False, "error": "未知接口"}, 404)

        # GET
        if path == "/api/ping":
            return self._send_json(api_ping())
        if path == "/api/home":
            return self._send_json(api_home())
        if path == "/api/games":
            return self._send_json(api_games(params))
        if path == "/api/backup/list":
            return self._send_json(api_backup_list())
        if path == "/api/backup/file":
            name = (params.get("name") or [""])[0]
            p = backup.backup_path(name)
            if not p:
                return self.send_error(404)
            return self._send_download(p, p.name)
        if path == "/api/save/file":
            try:
                gid = int((params.get("id") or ["0"])[0])
            except ValueError:
                return self.send_error(404)
            kind = (params.get("kind") or [""])[0]
            rel = (params.get("rel") or [""])[0]
            p = saves.resolve_game_file(gid, kind, rel)
            if not p:
                return self.send_error(404)
            return self._send_file(str(p), cache="no-store")
        if path == "/api/game/saves/backup/file":
            try:
                gid = int((params.get("id") or ["0"])[0])
            except ValueError:
                return self.send_error(404)
            p = saves.backup_file_path(gid, (params.get("name") or [""])[0])
            if not p:
                return self.send_error(404)
            return self._send_download(p, p.name)
        if path == "/api/update/check":
            return self._send_json(api_update_check({}))
        if path == "/api/diagnostics":
            return self._send_json(api_diagnostics())
        if path == "/api/diagnostics/file":
            p = diagnostics.bundle_path((params.get("name") or [""])[0])
            if not p:
                return self.send_error(404)
            return self._send_download(p, p.name)
        if path.startswith("/api/game/") and path.endswith("/saves"):
            mid = path[len("/api/game/"):-len("/saves")].strip("/")
            try:
                gid = int(mid)
            except ValueError:
                return self._send_json({"ok": False, "error": "无效的游戏编号"}, 400)
            return self._send_json(api_game_saves(gid))
        if path.startswith("/api/game/"):
            try:
                gid = int(path.rsplit("/", 1)[-1])
            except ValueError:
                return self._send_json({"ok": False, "error": "无效的游戏编号"}, 400)
            detail = api_game_detail(gid)
            if detail is None:
                return self._send_json({"ok": False, "error": "游戏不存在"}, 404)
            return self._send_json(detail)
        if path.startswith("/api/cover/"):
            try:
                gid = int(path.rsplit("/", 1)[-1])
            except ValueError:
                self.send_error(404)
                return
            conn = get_conn()
            try:
                row = conn.execute("SELECT cover_path FROM games WHERE id=?", (gid,)).fetchone()
            finally:
                conn.close()
            if not row or not row["cover_path"] or not os.path.isfile(row["cover_path"]):
                self.send_error(404)
                return
            return self._send_file(row["cover_path"])
        if path.startswith("/api/video/"):
            try:
                gid = int(path.rsplit("/", 1)[-1])
            except ValueError:
                self.send_error(404)
                return
            conn = get_conn()
            try:
                row = conn.execute("SELECT video_path FROM games WHERE id=?", (gid,)).fetchone()
            finally:
                conn.close()
            if not row or not row["video_path"] or not os.path.isfile(row["video_path"]):
                self.send_error(404)
                return
            return self._send_video(row["video_path"])
        if path == "/api/session":
            return self._send_json(launcher.get_state())
        if path == "/api/cores":
            return self._send_json(api_cores())
        if path == "/api/scan/status":
            return self._send_json(get_scan_status())
        if path == "/api/settings":
            return self._send_json({"settings": public_settings(load_settings())})
        if path == "/api/random":
            return self._send_json(api_random(params))
        if path == "/api/covers/status":
            return self._send_json(api_covers_status())
        if path == "/api/state":
            conn = get_conn()
            try:
                stats = build_stats(conn, include_dups=bool(load_settings().get("show_duplicates")))
                plats = platform_list(conn, include_dups=False, sort_by_count=True)
            finally:
                conn.close()
            return self._send_json({"stats": stats, "platforms": plats, "scan": get_scan_status()})
        return self._send_json({"ok": False, "error": "未知接口"}, 404)

    def _handle_static(self, path):
        if path in ("/", "/index.html"):
            f = WEB_DIR / "index.html"
            if not f.is_file():
                self.send_error(404, "web assets missing")
                return
            return self._send_file(f, "text/html; charset=utf-8", cache="no-store")
        if path.startswith("/static/"):
            rel = path[len("/static/"):].lstrip("/")
            target = (WEB_DIR / rel).resolve()
            try:
                target.relative_to(WEB_DIR.resolve())
            except ValueError:
                self.send_error(403)
                return
            if not target.is_file():
                self.send_error(404)
                return
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if target.suffix.lower() in (".html", ".js", ".css"):
                ctype += "; charset=utf-8"
            cache = "no-store" if target.suffix.lower() in (".html", ".js", ".css") else "public, max-age=3600"
            return self._send_file(target, ctype, cache=cache)
        if path == "/favicon.ico":
            f = WEB_DIR / "favicon.ico"
            if f.is_file():
                return self._send_file(f, "image/x-icon", cache="public, max-age=3600")
            self.send_error(404)
            return
        self.send_error(404)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def bootstrap():
    ensure_dirs()
    init_db()
    try:
        daily_snapshot()
    except Exception as e:
        logger.warning("daily snapshot failed: %s", e)
    settings = load_settings()
    save_settings(settings)
    launcher.write_retroarch_config(settings)
    roots = get_rom_roots(settings)
    if roots:
        try:
            stage_bios(roots, logger)
            ensure_romlinks(roots)
        except Exception as e:
            logger.warning("bootstrap staging failed: %s", e)
    conn = get_conn()
    try:
        n = conn.execute("SELECT COUNT(*) AS n FROM games").fetchone()["n"]
    finally:
        conn.close()
    if (settings.get("auto_scan", True) and settings.get("wizard_done") and roots
            and (n == 0 or settings.get("last_scan_root") != roots_signature(roots))):
        logger.info("initial scan triggered (games=%s)", n)
        start_scan_async()
    else:
        # 启动后在后台快速同步本地 Windows / Steam / 串流游戏
        def _sync_ext_bg():
            try:
                ext.sync_external(settings=load_settings())
            except Exception as e:
                logger.warning("bootstrap external sync failed: %s", e)
        threading.Thread(target=_sync_ext_bg, daemon=True, name="ext-sync").start()
    if settings.get("auto_cover_fetch", True) and settings.get("wizard_done"):
        def _covers_bg():
            try:
                covers.start_missing(force=False)
            except Exception as e:
                logger.warning("bootstrap cover fetch failed: %s", e)
        threading.Thread(target=_covers_bg, daemon=True, name="cover-boot").start()


def run_server(port=PORT):
    global _server_ref
    server = Server(("127.0.0.1", port), Handler)
    _server_ref = server
    return server
