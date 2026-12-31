# -*- coding: utf-8 -*-
"""SQLite storage for RetroX Win."""
import sqlite3
from datetime import datetime
from config import DATA_DIR, DB_PATH, ensure_dirs, get_logger

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT UNIQUE NOT NULL,
    rel_path TEXT,
    rom_root TEXT DEFAULT '',
    folder TEXT,
    platform TEXT,
    collection TEXT,
    subcategory TEXT,
    title TEXT,
    raw_title TEXT,
    filename TEXT,
    sort_title TEXT,
    pinyin TEXT,
    initials TEXT,
    size INTEGER DEFAULT 0,
    mtime REAL DEFAULT 0,
    ext TEXT,
    core TEXT,
    core_fallback TEXT,
    content_key TEXT,
    is_dup INTEGER DEFAULT 0,
    dup_of INTEGER,
    cover_path TEXT,
    video_path TEXT,
    description TEXT,
    rating REAL DEFAULT 0,
    release_date TEXT,
    year INTEGER,
    developer TEXT,
    publisher TEXT,
    genre TEXT,
    players TEXT,
    tags TEXT,
    play_count INTEGER DEFAULT 0,
    total_play_sec INTEGER DEFAULT 0,
    last_played TEXT,
    favorite INTEGER DEFAULT 0,
    favorite_at TEXT,
    hidden INTEGER DEFAULT 0,
    added_at TEXT,
    priority INTEGER DEFAULT 0,
    platform_order INTEGER DEFAULT 0,
    meta_source TEXT,
    launch_exe TEXT,
    launch_args TEXT,
    launch_cwd TEXT,
    steam_appid INTEGER,
    source TEXT DEFAULT 'rom'
);
CREATE INDEX IF NOT EXISTS idx_games_platform ON games(platform);
CREATE INDEX IF NOT EXISTS idx_games_title ON games(title);
CREATE INDEX IF NOT EXISTS idx_games_sort ON games(sort_title);
CREATE INDEX IF NOT EXISTS idx_games_pinyin ON games(pinyin);
CREATE INDEX IF NOT EXISTS idx_games_initials ON games(initials);
CREATE INDEX IF NOT EXISTS idx_games_dup ON games(is_dup);
CREATE INDEX IF NOT EXISTS idx_games_favorite ON games(favorite);
CREATE INDEX IF NOT EXISTS idx_games_last_played ON games(last_played);
CREATE INDEX IF NOT EXISTS idx_games_play_count ON games(play_count);
CREATE INDEX IF NOT EXISTS idx_games_content_key ON games(content_key);
CREATE INDEX IF NOT EXISTS idx_games_year ON games(year);

CREATE TABLE IF NOT EXISTS play_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    title TEXT,
    platform TEXT,
    cover_path TEXT,
    started_at TEXT,
    ended_at TEXT,
    duration_sec INTEGER DEFAULT 0,
    core TEXT,
    status TEXT DEFAULT 'ok',
    error TEXT
);
CREATE INDEX IF NOT EXISTS idx_history_game ON play_history(game_id);
CREATE INDEX IF NOT EXISTS idx_history_started ON play_history(started_at);
"""


def get_conn():
    ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


MIGRATIONS = [
    ("launch_exe", "TEXT"),
    ("launch_args", "TEXT"),
    ("launch_cwd", "TEXT"),
    ("steam_appid", "INTEGER"),
    ("source", "TEXT DEFAULT 'rom'"),
    ("custom_title", "TEXT"),
    ("cover_status", "TEXT DEFAULT ''"),
    ("cover_tried_at", "TEXT"),
    ("rom_root", "TEXT DEFAULT ''"),
    ("cover_error", "TEXT DEFAULT ''"),
    ("disc_count", "INTEGER DEFAULT 0"),
    ("discs", "TEXT DEFAULT ''"),
]

HISTORY_MIGRATIONS = [
    ("save_slots", "TEXT DEFAULT ''"),
]


def init_db():
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(games)")}
        for name, decl in MIGRATIONS:
            if name not in cols:
                conn.execute(f"ALTER TABLE games ADD COLUMN {name} {decl}")
        hcols = {row["name"] for row in conn.execute("PRAGMA table_info(play_history)")}
        for name, decl in HISTORY_MIGRATIONS:
            if name not in hcols:
                conn.execute(f"ALTER TABLE play_history ADD COLUMN {name} {decl}")
        conn.commit()
    finally:
        conn.close()
    get_logger().info("database ready: %s", DB_PATH)


SNAPSHOT_KEEP = 7


def daily_snapshot():
    """每天首次启动时为数据库生成一份快照，仅保留最近 7 份。"""
    snap_dir = DATA_DIR / "db_snapshots"
    try:
        snap_dir.mkdir(parents=True, exist_ok=True)
        today = datetime.now().strftime("%Y%m%d")
        target = snap_dir / f"retrox-{today}.db"
        if not target.exists():
            src = get_conn()
            try:
                dst = sqlite3.connect(str(target))
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
            get_logger().info("daily db snapshot created: %s", target)
        files = sorted(snap_dir.glob("retrox-*.db"))
        for old in files[:-SNAPSHOT_KEEP]:
            try:
                old.unlink()
            except OSError:
                pass
        return target
    except Exception as e:
        get_logger().warning("daily db snapshot failed: %s", e)
        return None


def list_snapshots():
    snap_dir = DATA_DIR / "db_snapshots"
    if not snap_dir.is_dir():
        return []
    out = []
    for f in sorted(snap_dir.glob("retrox-*.db"), reverse=True):
        try:
            st = f.stat()
        except OSError:
            continue
        out.append({
            "name": f.name, "size": st.st_size,
            "time": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
        })
    return out
