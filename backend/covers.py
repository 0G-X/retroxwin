# -*- coding: utf-8 -*-
"""Background cover-art fetcher for games that have no local artwork.

Features:
- 并发工作线程（默认 3 个）+ 自适应退避，避免触发搜索站点限流
- 优先处理可见（未隐藏）、最近玩过、评分高、较新的游戏
- 失败原因分类（empty_title / not_found / no_image / network / other）
- 第二图源回退（360 图片搜索失败或无有效结果时回退 Bing 图片搜索）
- 支持暂停 / 继续、仅重试失败项
- 使用 Pillow 校验图片并缓存到 data/covers/
"""
import html
import io
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime

from PIL import Image

from config import DATA_DIR, get_logger
from db import get_conn

COVERS_DIR = DATA_DIR / "covers"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
WORKERS = 3
SEARCH_DELAY = 1.0          # 单个工作线程每次任务后的节流间隔
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MIN_SIDE = 80
MAX_RATIO = 4.0
MAX_CANDIDATES = 4
MAX_CONSECUTIVE_ERRORS = 5

FAIL_CODES = ("empty_title", "not_found", "no_image", "network", "other")
FAIL_LABELS = {
    "empty_title": "标题为空",
    "not_found": "未找到相关图片",
    "no_image": "图片无法下载或不合格",
    "network": "网络/搜索接口异常",
    "other": "其他错误",
}

_BAD_WORDS = ("攻略", "金手指", "修改器", "破解版", "解说", "实况", "通关", "流程图",
              "壁纸", "头像", "表情包", "漫画", "小说", "视频", "下载", "在线玩")
_SUFFIX_RE = re.compile(
    r"(?:"
    r"(?:简体|繁体|中文|汉化|修改|重制|重置|复刻|加强|完整|特别|简易|无敌|变态|同人|虐敌|穿墙|剧情|免费|高清|原版)?"
    r"(?:版|版本)(?:\s*\d+(?:\.\d+)*)?"
    r"|修改|重制|重置|复刻|同人|变态|无敌|穿墙|剧情|汉化|中文|免费"
    r"|ver\.?\d+(?:\.\d+)*|v\d+(?:\.\d+)*"
    r"|游戏|下载|攻略|封面|图片|壁纸|视频|解说|流程|实况|通关|大全|合集|在线"
    r"|fc|sfc|gba|gbc|gb|nes|md|n64|ps1|psp|nds|dos|pc"
    r")$", re.I)
_BRACKET_RE = re.compile(r"[\(（\[【].*?[\)）\]】]")
_ROMAN_RE = re.compile(r"(viii|vii|vi|iv|iii|ii|ix|v)$", re.I)

_lock = threading.RLock()
_cond = threading.Condition(_lock)
_queue = []
_queued_keys = set()
_threads = []
_results = {}  # game id -> {"ok": bool, "ts": float, "code": str}，供前端确认单款抓取结果
_backoff_until = 0.0
_consecutive_errors = 0
_state = {
    "running": False, "paused": False, "total": 0, "done": 0, "ok": 0, "failed": 0,
    "current": "", "current_id": None, "started_at": None, "finished_at": None, "last_error": "",
    "workers": 0, "worker_count": WORKERS, "backoff_until": 0.0,
}

logger = get_logger()


# ---------------------------------------------------------------------------
# Title matching helpers
# ---------------------------------------------------------------------------
def _plain(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or ""))


def _norm(s):
    s = _plain(s).lower()
    return re.sub(r"[^0-9a-z\u3400-\u9fff]+", "", s)


def _core(s):
    """Normalize a title for relevance comparison (drops brackets and version suffixes)."""
    s = _BRACKET_RE.sub(" ", _plain(s))
    for sep in ("-", "－", "—", "：", ":", "|", "·"):
        if sep in s:
            head = s.split(sep, 1)[0]
            if len(_norm(head)) >= 3:
                s = head
                break
    s = _norm(s)
    for _ in range(8):
        n = _SUFFIX_RE.sub("", s)
        if n == s:
            break
        s = n
    return s or _norm(_plain(s))


def _bigrams(s):
    if len(s) <= 1:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _score(q_core, q_raw, title):
    """Return relevance score (0 = reject)."""
    if not q_core:
        return 0
    t = _core(title)
    if not t:
        return 0
    if q_core in t:
        score = 100 + min(20.0, len(q_core) / max(1, len(t)) * 20.0)
    elif t in q_core and len(t) >= max(2, int(len(q_core) * 0.6)):
        score = 85.0
    else:
        a, b = _bigrams(q_core), _bigrams(t)
        coef = 2.0 * len(a & b) / max(1, len(a) + len(b))
        if coef < 0.55:
            return 0
        score = 60.0 * coef
    for d in re.findall(r"\d+", q_core):
        if d not in t:
            return 0
    qr = _ROMAN_RE.search(q_core)
    tr = _ROMAN_RE.search(t)
    if qr and tr and qr.group(1) != tr.group(1):
        return 0
    if tr and not qr and tr.group(1) not in ("v",):
        score -= 15
    plain_title = _plain(title)
    for w in _BAD_WORDS:
        if w in plain_title and w not in (q_raw or ""):
            score -= 22
    if "封面" in plain_title or "box" in plain_title.lower():
        score += 10
    return score


def _build_queries(title, platform):
    base = re.sub(r"\s*@\s*$", "", (title or "").strip())
    base = re.sub(r"\s+", " ", base)
    if not base:
        return []
    has_cjk = bool(re.search(r"[\u3400-\u9fff]", base))
    if has_cjk:
        return [base, base + " 封面"]
    return [base, base + " cover"]


# ---------------------------------------------------------------------------
# Network helpers
# ---------------------------------------------------------------------------
class SearchError(Exception):
    pass


def _http_get(url, headers=None, timeout=12, max_bytes=None):
    h = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if max_bytes:
            data = resp.read(max_bytes + 1)
            if len(data) > max_bytes:
                return None
            return data
        return resp.read()


def _search360(query):
    url = ("https://image.so.com/j?q=" + urllib.parse.quote(query) +
           "&src=srp&correct=" + urllib.parse.quote(query) + "&sn=0&pn=24")
    try:
        raw = _http_get(url, {"Accept": "application/json, text/javascript, */*; q=0.01",
                              "Referer": "https://image.so.com/i?q=" + urllib.parse.quote(query)})
        data = json.loads(raw.decode("utf-8", errors="replace"))
        items = data.get("list") or []
        out = []
        for it in items:
            img = it.get("img") or it.get("thumb") or ""
            if img:
                out.append((it.get("title") or "", img, it.get("thumb") or ""))
        return out
    except Exception as e:
        raise SearchError(str(e))


def _search_bing(query):
    """第二图源：Bing 图片异步搜索，解析 iusc 结果块中的 murl/t。"""
    url = ("https://www.bing.com/images/async?q=" + urllib.parse.quote(query) +
           "&first=0&count=35&mmasync=1&setlang=zh-Hans")
    try:
        raw = _http_get(url, {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Referer": "https://www.bing.com/images/search?q=" + urllib.parse.quote(query),
        })
        text = html.unescape(raw.decode("utf-8", errors="replace"))
        out = []
        for m in re.finditer(r'm="(\{[^{}]*\})"', text):
            try:
                obj = json.loads(m.group(1))
            except Exception:
                continue
            murl = obj.get("murl") or ""
            if not murl:
                continue
            out.append((obj.get("t") or "", murl, obj.get("turl") or ""))
        if not out:
            # 兜底：直接按 murl 字段提取
            murls = re.findall(r'"murl":"(https?://[^"]+)"', text)
            for u in murls:
                out.append(("", u.replace("\\/", "/"), ""))
        return out
    except Exception as e:
        raise SearchError(str(e))


def _download_image(url):
    if not url or not url.lower().startswith(("http://", "https://")):
        return None
    referer = "https://image.so.com/" if "360" in url or "qhimg" in url or "so.com" in url else "https://www.bing.com/"
    try:
        data = _http_get(url, {"Accept": "image/avif,image/webp,image/*,*/*;q=0.8", "Referer": referer},
                         timeout=12, max_bytes=MAX_IMAGE_BYTES)
    except Exception:
        return None
    if not data:
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        w, h = im.size
        if min(w, h) < MIN_SIDE:
            return None
        if max(w, h) / max(1, min(w, h)) > MAX_RATIO:
            return None
        if im.mode in ("RGBA", "LA", "P"):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (15, 17, 30))
            bg.paste(rgba, mask=rgba.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        if max(w, h) > 720:
            im.thumbnail((720, 720), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        return buf.getvalue()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------
def _set_status(gid, status, cover_path=None, error=None):
    conn = get_conn()
    try:
        with conn:
            now = datetime.now().isoformat(timespec="seconds")
            if cover_path is not None:
                conn.execute("UPDATE games SET cover_path=?, cover_status=?, cover_error=?, cover_tried_at=? WHERE id=?",
                             (cover_path, status, error or "", now, gid))
            elif error is not None:
                conn.execute("UPDATE games SET cover_status=?, cover_error=?, cover_tried_at=? WHERE id=?",
                             (status, error, now, gid))
            else:
                conn.execute("UPDATE games SET cover_status=?, cover_tried_at=? WHERE id=?",
                             (status, now, gid))
    except Exception as e:
        logger.warning("cover status update failed: %s", e)
    finally:
        conn.close()


def _remove_old_cover(path):
    if not path:
        return
    try:
        p = os.path.abspath(path)
        base = os.path.abspath(str(COVERS_DIR))
        if os.path.dirname(p).lower() == base.lower() and os.path.isfile(p):
            os.remove(p)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Fetch one game
# ---------------------------------------------------------------------------
def _collect_candidates(search_fn, queries, q_core, display):
    """Run a search source over queries. Returns (candidates, any_search_ok)."""
    candidates = []
    any_ok = False
    for qi, q in enumerate(queries):
        results = search_fn(q)
        any_ok = True
        for title, img, thumb in results:
            sc = _score(q_core, display, title)
            if sc > 0:
                candidates.append((sc, title, img, thumb))
        if candidates and qi == 0:
            best = max(c[0] for c in candidates)
            if best >= 105:
                break
        if qi + 1 < len(queries):
            time.sleep(SEARCH_DELAY * 0.6)
    candidates.sort(key=lambda x: -x[0])
    seen = set()
    picked = []
    for sc, title, img, thumb in candidates:
        if img in seen:
            continue
        seen.add(img)
        picked.append((sc, title, img, thumb))
        if len(picked) >= MAX_CANDIDATES:
            break
    return picked, any_ok


def _try_download_pick(gid, old_cover, display, picked):
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    for sc, title, img, thumb in picked:
        data = _download_image(img)
        if not data and thumb and thumb != img:
            data = _download_image(thumb)
        if not data:
            continue
        fname = f"c{gid}_{int(time.time() * 1000)}.jpg"
        target = COVERS_DIR / fname
        tmp = target.with_suffix(".tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, target)
        except OSError:
            continue
        _set_status(gid, "ok", str(target), error="")
        if old_cover and os.path.normcase(os.path.abspath(old_cover)) != os.path.normcase(str(target)):
            _remove_old_cover(old_cover)
        logger.info("cover fetched game=%s title=%s score=%.0f", gid, display, sc)
        return True
    return False


def fetch_game_cover(gid, force=False):
    """Fetch a cover for one game. Returns (ok, fail_code)."""
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return False, "other"
    old_cover = row["cover_path"] or ""
    if old_cover and os.path.isfile(old_cover) and not force:
        _set_status(gid, "ok")
        return True, ""
    display = (row["custom_title"] or "").strip() or row["title"] or ""
    platform = row["platform"] or ""
    _set_status(gid, "fetching")
    queries = _build_queries(display, platform)
    if not queries:
        _set_status(gid, "failed", error="empty_title")
        return False, "empty_title"
    q_core = _core(display)

    any_search_ok = False
    had_candidates = False
    last_err = ""

    # 图源 1：360 图片
    picked = []
    try:
        picked, ok1 = _collect_candidates(_search360, queries, q_core, display)
        any_search_ok = any_search_ok or ok1
    except SearchError as e:
        last_err = str(e)
        logger.info("cover source1 failed game=%s: %s", gid, e)
    if picked:
        had_candidates = True
        if _try_download_pick(gid, old_cover, display, picked):
            return True, ""

    # 图源 2：Bing 图片（第一图源无候选或图片均不合格时回退）
    picked2 = []
    try:
        picked2, ok2 = _collect_candidates(_search_bing, queries, q_core, display)
        any_search_ok = any_search_ok or ok2
    except SearchError as e:
        last_err = last_err or str(e)
        logger.info("cover source2 failed game=%s: %s", gid, e)
    if picked2:
        had_candidates = True
        if _try_download_pick(gid, old_cover, display, picked2):
            return True, ""

    if not any_search_ok:
        _set_status(gid, "failed", error="network")
        logger.info("cover fetch network error game=%s: %s", gid, last_err)
        return False, "network"
    if not had_candidates:
        _set_status(gid, "failed", error="not_found")
        return False, "not_found"
    _set_status(gid, "failed", error="no_image")
    return False, "no_image"


def set_local_cover(gid, src_path):
    """将本地图片设为指定游戏的封面。返回 (ok, error_message)。"""
    src = (src_path or "").strip().strip('"')
    if not src or not os.path.isfile(src):
        return False, "图片文件不存在"
    if os.path.splitext(src)[1].lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"):
        return False, "无法识别的图片文件，请选择 JPG / PNG / WEBP / BMP / GIF 图片"
    try:
        if os.path.getsize(src) > MAX_IMAGE_BYTES:
            return False, "图片文件过大（最大 12MB）"
        with Image.open(src) as im:
            im.load()
            w, h = im.size
            if min(w, h) < 32:
                return False, "图片尺寸过小（至少 32×32）"
            if im.mode in ("RGBA", "LA", "P"):
                rgba = im.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (15, 17, 30))
                bg.paste(rgba, mask=rgba.split()[-1])
                im = bg
            else:
                im = im.convert("RGB")
            if max(w, h) > 1024:
                im.thumbnail((1024, 1024), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=90)
            data = buf.getvalue()
    except Exception:
        return False, "无法识别的图片文件，请选择 JPG / PNG / WEBP / BMP / GIF 图片"
    conn = get_conn()
    try:
        row = conn.execute("SELECT id, cover_path FROM games WHERE id=?", (int(gid),)).fetchone()
        if row is None:
            return False, "游戏不存在"
        old_cover = row["cover_path"] or ""
        COVERS_DIR.mkdir(parents=True, exist_ok=True)
        target = COVERS_DIR / f"u{int(gid)}_{int(time.time() * 1000)}.jpg"
        tmp = target.with_suffix(".tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, target)
        except OSError as e:
            return False, f"保存封面失败：{e}"
        with conn:
            conn.execute(
                "UPDATE games SET cover_path=?, cover_status=?, cover_error='', cover_tried_at=? WHERE id=?",
                (str(target), "local", datetime.now().isoformat(timespec="seconds"), int(gid)),
            )
    finally:
        conn.close()
    if old_cover and os.path.normcase(os.path.abspath(old_cover)) != os.path.normcase(str(target)):
        _remove_old_cover(old_cover)
    logger.info("local cover set game=%s src=%s", gid, src)
    return True, ""


# ---------------------------------------------------------------------------
# Queue / worker pool
# ---------------------------------------------------------------------------
def _finish_if_idle_locked():
    if _queue:
        return
    if _state["workers"] <= 0:
        _state["workers"] = 0
        _state["running"] = False
        _state["paused"] = False
        _state["current"] = ""
        _state["current_id"] = None
        _state["finished_at"] = datetime.now().isoformat(timespec="seconds")


def _worker_loop():
    global _consecutive_errors, _backoff_until
    while True:
        with _cond:
            while True:
                if not _queue:
                    _state["workers"] = max(0, int(_state.get("workers", 1)) - 1)
                    _finish_if_idle_locked()
                    _cond.notify_all()
                    return
                if _state["paused"]:
                    _cond.wait(timeout=1.0)
                    continue
                wait = _backoff_until - time.time()
                if wait > 0:
                    _cond.wait(timeout=min(wait, 1.0))
                    continue
                job = _queue.pop(0)
                _queued_keys.discard((job["id"], job["force"]))
                _state["current"] = job["label"]
                _state["current_id"] = job["id"]
                break
        ok = False
        code = ""
        try:
            ok, code = fetch_game_cover(job["id"], force=job["force"])
        except SearchError as e:
            ok, code = False, "network"
            logger.warning("cover search error game=%s: %s", job["id"], e)
        except Exception as e:
            ok, code = False, "other"
            logger.warning("cover fetch failed game=%s: %s", job["id"], e)
        with _cond:
            if ok:
                _consecutive_errors = 0
            elif code == "network":
                _consecutive_errors += 1
                backoff = min(45.0, 2.0 * (2 ** min(_consecutive_errors - 1, 4)))
                _backoff_until = time.time() + backoff
                _state["backoff_until"] = _backoff_until
                if _consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    _state["last_error"] = "search: network unavailable"
                    _queue.clear()
                    _queued_keys.clear()
                    _state["total"] = _state["done"]
            _state["done"] += 1
            if ok:
                _state["ok"] += 1
            else:
                _state["failed"] += 1
                _state["last_error"] = code or "other"
            _results[job["id"]] = {"ok": bool(ok), "ts": time.time(), "code": code}
            if len(_results) > 200:
                for old_k in sorted(_results, key=lambda k: _results[k]["ts"])[:len(_results) - 120]:
                    _results.pop(old_k, None)
            _cond.notify_all()
        if not ok and code == "network":
            time.sleep(min(2.0, 0.4 * max(1, _consecutive_errors)))
        elif _queue:
            time.sleep(SEARCH_DELAY)
        else:
            time.sleep(0.05)


def _ensure_workers():
    global _threads
    with _cond:
        alive = [t for t in _threads if t.is_alive()]
        _threads = alive
        if alive:
            if not _state["running"]:
                _state["running"] = True
                _state["paused"] = False
            return
        _state["running"] = True
        _state["paused"] = False
        if _state["done"] == 0 or _state["finished_at"]:
            _state["done"] = 0
            _state["ok"] = 0
            _state["failed"] = 0
            _state["started_at"] = datetime.now().isoformat(timespec="seconds")
            _state["finished_at"] = None
            _state["last_error"] = ""
        n = min(WORKERS, max(1, len(_queue)))
        _state["workers"] = n
        for i in range(n):
            t = threading.Thread(target=_worker_loop, daemon=True, name=f"cover-fetch-{i + 1}")
            _threads.append(t)
            t.start()


def _enqueue(items, force=False, front=False):
    with _cond:
        added = 0
        for gid, label in items:
            key = (int(gid), bool(force))
            if key in _queued_keys:
                continue
            _queued_keys.add(key)
            job = {"id": int(gid), "label": label, "force": bool(force)}
            if front:
                _queue.insert(0, job)
            else:
                _queue.append(job)
            added += 1
        if not added:
            return 0
        alive = any(t.is_alive() for t in _threads)
        _state["total"] = (_state["done"] if alive else 0) + len(_queue) + (int(_state.get("workers", 0)) if alive else 0)
        _ensure_workers()
        return added


def set_paused(paused):
    with _cond:
        _state["paused"] = bool(paused)
        _cond.notify_all()
    return status()


def start_missing(force=False, ids=None, only_failed=False):
    """Queue games without covers.

    - only_failed=True: 仅重试抓取失败的条目
    - force=True: 包含之前失败过的条目
    排序：可见（未隐藏）优先 → 最近玩过 → 评分高 → 较新加入。
    """
    conn = get_conn()
    try:
        order = ("ORDER BY hidden ASC, (last_played IS NULL) ASC, last_played DESC, "
                 "(rating > 0) DESC, rating DESC, id DESC")
        if ids:
            ids = [int(x) for x in ids]
            ph = ",".join("?" for _ in ids)
            rows = conn.execute(
                f"SELECT id, title, custom_title FROM games WHERE is_dup=0 AND id IN ({ph}) {order}",
                ids,
            ).fetchall()
        elif only_failed:
            rows = conn.execute(
                "SELECT id, title, custom_title FROM games WHERE is_dup=0 "
                "AND (cover_path IS NULL OR cover_path='') AND COALESCE(cover_status,'')='failed' "
                + order
            ).fetchall()
        else:
            where = "is_dup=0 AND (cover_path IS NULL OR cover_path='')"
            if not force:
                where += " AND COALESCE(cover_status,'') != 'failed'"
            rows = conn.execute(
                f"SELECT id, title, custom_title FROM games WHERE {where} {order}"
            ).fetchall()
    finally:
        conn.close()
    items = [(r["id"], (r["custom_title"] or "").strip() or r["title"] or "") for r in rows]
    if only_failed:
        force = True
    return _enqueue(items, force=force)


def fetch_one(gid, force=True):
    """Queue a single game (manual fetch / refetch)."""
    conn = get_conn()
    try:
        row = conn.execute("SELECT id, title, custom_title FROM games WHERE id=?", (int(gid),)).fetchone()
        if row is None:
            return 0
        if force:
            with conn:
                conn.execute("UPDATE games SET cover_status='', cover_error='' WHERE id=? AND cover_status='failed'",
                             (int(gid),))
    finally:
        conn.close()
    label = (row["custom_title"] or "").strip() or row["title"] or ""
    return _enqueue([(row["id"], label)], force=force, front=True)


def status():
    with _lock:
        st = dict(_state)
        st["queued"] = len(_queue)
        st["results"] = {str(k): v for k, v in _results.items()}
        st["workers"] = int(_state.get("workers", 0))
        st["worker_count"] = WORKERS
        st["backoff_remaining"] = max(0.0, round(_backoff_until - time.time(), 1)) if _backoff_until else 0.0
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT "
            "SUM(CASE WHEN cover_path IS NULL OR cover_path='' THEN 1 ELSE 0 END) AS missing, "
            "SUM(CASE WHEN COALESCE(cover_status,'')='failed' THEN 1 ELSE 0 END) AS failed_total, "
            "COUNT(*) AS total "
            "FROM games WHERE is_dup=0 AND hidden=0"
        ).fetchone()
        st["missing"] = row["missing"] or 0
        st["failed_total"] = row["failed_total"] or 0
        st["games_total"] = row["total"] or 0
        reasons = {}
        for r in conn.execute(
            "SELECT COALESCE(NULLIF(cover_error,''),'other') AS code, COUNT(*) AS n FROM games "
            "WHERE is_dup=0 AND hidden=0 AND COALESCE(cover_status,'')='failed' GROUP BY code"
        ):
            reasons[r["code"]] = r["n"]
        st["fail_reasons"] = reasons
    finally:
        conn.close()
    return st
