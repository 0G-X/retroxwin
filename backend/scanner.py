# -*- coding: utf-8 -*-
"""ROM library scanner, metadata indexer and BIOS staging."""
import collections
import concurrent.futures
import ctypes
import hashlib
import json
import os
import re
import shutil
import time
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from platform_support import IS_WINDOWS

from catalog import (
    PLATFORMS, PLATFORM_BY_ID, PLATFORM_ORDER, FOLDER_TO_PLATFORM, platform_exts,
    classify, clean_title, fallback_title, UNSUPPORTED,
)
from config import (
    SYSTEM_DIR, LINK_JUNCTION, load_settings, save_settings, get_logger,
    get_rom_roots, roots_signature,
)
from db import get_conn
from editorial import apply_editorial

try:
    from pypinyin import lazy_pinyin, Style
except Exception:  # pragma: no cover
    lazy_pinyin = None
    Style = None

MEDIA_DIRS = {
    "media", "images", "image", "previews", "preview", "flyer", "flyers", "snap", "snaps",
    "marquee", "video", "videos", "screenshot", "screenshots", "boxart", "cartridge",
    "wheel", "wheels", "title", "titles", "screentitle", "box", "covers",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
VIDEO_EXTS = {".mp4", ".webm"}
DEDUPE_PLATFORMS = {"nes", "snes", "gb", "gbc", "gba", "genesis"}
RAW_ROM_EXTS = {".nes", ".unf", ".unif", ".smc", ".sfc", ".gb", ".gbc", ".gba", ".md", ".gen", ".bin"}

M3U_MARK = "# RetroX Win generated playlist"
_DISC_MARK_RE = re.compile(
    r"^(?P<base>.*?)[\s._\-]*[\(\[]?\s*(?:disc|disk|cd|d)\s*[_\-\s]*([1-9])\s*[\)\]]?\s*$", re.I)
_MANUAL_META_COLS = ("description", "rating", "release_date", "year", "developer", "publisher", "genre", "players")

_scan_lock = None


def _get_scan_lock():
    global _scan_lock
    if _scan_lock is None:
        import threading
        _scan_lock = threading.Lock()
    return _scan_lock


def norm_key(s):
    return re.sub(r"[^0-9a-z\u3400-\u9fff]+", "", (s or "").lower())


def media_key(stem):
    s = re.sub(r"_(screenscraper|custom|arrm)_.*$", "", stem, flags=re.I)
    s = re.sub(r"([-_](image|boxart|screenshot|screentitle|mix|marquee|flyer|snap|title|video|cart|cartridge|wheel))+$", "", s, flags=re.I)
    s = re.sub(r"([-_](image|boxart|screenshot|screentitle|mix|marquee|flyer|snap|title|video|cart|cartridge|wheel))+$", "", s, flags=re.I)
    return norm_key(s)


def set_hidden(path):
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)
    except Exception:
        pass


def romlink_junction(rom_root, roots=None):
    """返回某个 ROM 根目录对应的 ASCII 联接路径。

    首个根目录使用 runtime/romlinks，其余依次使用 runtime/romlinks_2、romlinks_3…
    """
    roots = list(roots) if roots is not None else get_rom_roots()
    for i, r in enumerate(roots):
        if os.path.normcase(os.path.normpath(r)) == os.path.normcase(os.path.normpath(rom_root)):
            return LINK_JUNCTION if i == 0 else LINK_JUNCTION.with_name(f"romlinks_{i + 1}")
    return LINK_JUNCTION


def _remove_link(path):
    """Remove a junction (Windows) or symlink (Linux) without touching its target."""
    p = str(path)
    try:
        if not os.path.lexists(p):
            return
    except OSError:
        return
    if IS_WINDOWS:
        try:
            os.rmdir(p)
            return
        except OSError:
            pass
    try:
        if os.path.islink(p):
            os.unlink(p)
        elif os.path.isdir(p) and not os.path.islink(p):
            os.rmdir(p)
    except OSError:
        pass


def _ensure_junction(target, link_path):
    link_path = Path(link_path)
    try:
        if os.path.lexists(str(link_path)):
            try:
                if os.path.samefile(str(link_path), target):
                    return
            except OSError:
                pass
            _remove_link(link_path)
    except OSError:
        pass
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if IS_WINDOWS:
        try:
            import _winapi
            _winapi.CreateJunction(target, str(link_path))
        except Exception:
            import subprocess
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link_path), target],
                           capture_output=True, text=True)
        return
    # Linux / macOS：符号链接（原生支持 UTF-8 路径）
    try:
        os.symlink(os.path.abspath(target), str(link_path), target_is_directory=True)
    except OSError:
        pass


def ensure_romlinks(rom_root):
    """Create <root>/.retrox_links and an ASCII junction runtime/romlinks -> it.

    支持传入单个目录或多个目录（列表）；返回首个根目录的 .retrox_links 目录。
    """
    roots = [rom_root] if isinstance(rom_root, (str, Path)) else list(rom_root or [])
    roots = [str(r) for r in roots if r and os.path.isdir(str(r))]
    first_linkdir = None
    for i, root in enumerate(roots):
        linkdir = Path(root) / ".retrox_links"
        linkdir.mkdir(parents=True, exist_ok=True)
        set_hidden(linkdir)
        junc = LINK_JUNCTION if i == 0 else LINK_JUNCTION.with_name(f"romlinks_{i + 1}")
        _ensure_junction(str(linkdir), junc)
        if i == 0:
            first_linkdir = linkdir
    # 根目录减少时清理多余的旧联接
    try:
        for extra in LINK_JUNCTION.parent.glob("romlinks_*"):
            suffix = extra.name[len("romlinks_"):]
            if suffix.isdigit() and int(suffix) > len(roots):
                _remove_link(extra)
    except OSError:
        pass
    return first_linkdir


def stage_bios(rom_root, logger=None):
    """Copy the user's BIOS files into the ASCII system directory."""
    logger = logger or get_logger()
    roots = [rom_root] if isinstance(rom_root, (str, Path)) else list(rom_root or [])
    src_roots = []
    for root in roots:
        if not root:
            continue
        src_roots += [Path(root) / "bios", Path(root) / "bios" / "dc"]
    allowed = {".bin", ".rom", ".pce", ".zip", ".img", ".sms", ".gg", ".dat"}
    SYSTEM_DIR.mkdir(parents=True, exist_ok=True)
    copied = 0
    for src_root in src_roots:
        if not src_root.is_dir():
            continue
        for f in src_root.iterdir():
            if not f.is_file():
                continue
            if f.suffix.lower() not in allowed:
                continue
            try:
                if f.stat().st_size > 40 * 1024 * 1024:
                    continue
                dst = SYSTEM_DIR / f.name
                if dst.exists() and dst.stat().st_size == f.stat().st_size:
                    continue
                shutil.copy2(f, dst)
                copied += 1
            except Exception as e:
                logger.warning("BIOS copy failed %s: %s", f.name, e)
    # Flycast (libretro) looks for Dreamcast / NAOMI BIOS files in <system>/dc/.
    dc_dir = SYSTEM_DIR / "dc"
    dc_dir.mkdir(parents=True, exist_ok=True)
    for name in ("dc_boot.bin", "dc_flash.bin", "dc_nvmem.bin", "naomi.zip", "awbios.zip",
                 "naomi_boot.bin", "vmu_save_A1.bin", "vmu_save_B1.bin", "vmu_save_C1.bin",
                 "vmu_save_D1.bin"):
        src = SYSTEM_DIR / name
        if not src.is_file():
            continue
        dst = dc_dir / name
        try:
            if dst.exists() and dst.stat().st_size == src.stat().st_size:
                continue
            shutil.copy2(src, dst)
            copied += 1
        except Exception as e:
            logger.warning("BIOS copy failed dc/%s: %s", name, e)
    return copied


def decode_xml_bytes(data):
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def load_gamelists(rom_root):
    """Return dict: normcase absolute ROM path -> metadata dict (支持多个根目录)."""
    roots = [rom_root] if isinstance(rom_root, (str, Path)) else list(rom_root or [])
    metas = {}
    for root in roots:
        if root:
            _load_gamelists_into(Path(root), metas)
    return metas


def _load_gamelists_into(rom_root, metas):
    gl_root = Path(rom_root) / "gamelist"
    if not gl_root.is_dir():
        return metas
    for xml_path in gl_root.rglob("gamelist.xml"):
        try:
            rel_parts = xml_path.parent.relative_to(gl_root).parts
        except ValueError:
            continue
        if not rel_parts:
            continue
        key = rel_parts[0]
        rom_folder = "msx" if key == "msx2" else key
        if rom_folder not in FOLDER_TO_PLATFORM:
            continue
        base = Path(rom_root) / rom_folder
        try:
            text = decode_xml_bytes(xml_path.read_bytes())
            try:
                root = ET.fromstring(text)
            except ET.ParseError:
                # Some hand-maintained gamelists contain raw '&' characters.
                fixed = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)", "&amp;", text)
                fixed = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", fixed)
                root = ET.fromstring(fixed)
        except Exception:
            continue
        for node in root.findall("game"):
            def _t(tag):
                el = node.find(tag)
                return (el.text or "").strip() if el is not None and el.text else ""
            rel = _t("path").replace("\\", "/")
            if rel.startswith("./"):
                rel = rel[2:]
            if not rel:
                continue
            abs_path = os.path.normcase(os.path.normpath(str(base / rel)))
            img_rel = _t("image").replace("\\", "/")
            vid_rel = _t("video").replace("\\", "/")
            img = None
            vid = None
            if img_rel:
                p = base / img_rel
                if p.is_file():
                    img = str(p)
            if vid_rel:
                p = base / vid_rel
                if p.is_file():
                    vid = str(p)
            meta = {
                "name": _t("name"), "sortname": _t("sortname"), "desc": _t("desc"),
                "rating": _t("rating"), "releasedate": _t("releasedate"),
                "developer": _t("developer"), "publisher": _t("publisher"),
                "genre": _t("genre"), "players": _t("players"),
                "image": img, "video": vid,
            }
            old = metas.get(abs_path)
            if old is None or (not old.get("image") and img) or (not old.get("desc") and meta["desc"]):
                metas[abs_path] = meta
    return metas


def build_media_index(folder_path):
    """Index media files under a platform folder: normalized stem -> [paths]."""
    images = collections.defaultdict(list)
    videos = collections.defaultdict(list)
    base = str(folder_path)
    for dp, dns, fns in os.walk(base):
        low_dirs = [d.lower() for d in dns]
        in_media = any(d in MEDIA_DIRS for d in low_dirs)
        # Prune directories that are clearly game data (pc etc.) only when no media below.
        for fn in fns:
            ext = os.path.splitext(fn)[1].lower()
            if ext not in IMAGE_EXTS and ext not in VIDEO_EXTS:
                continue
            parts = os.path.relpath(dp, base).replace("\\", "/").split("/")
            if not any(p.lower() in MEDIA_DIRS for p in parts):
                continue
            stem = os.path.splitext(fn)[0]
            k = media_key(stem)
            if not k:
                continue
            full = os.path.join(dp, fn)
            (images if ext in IMAGE_EXTS else videos)[k].append(full)
    return {"images": images, "videos": videos}


def lookup_media(index, candidates):
    for c in candidates:
        if not c:
            continue
        k = norm_key(c)
        if not k:
            continue
        for path in index.get(k, ()):
            if os.path.isfile(path):
                return path
        mk = media_key(c)
        for path in index.get(mk, ()):
            if os.path.isfile(path):
                return path
    return None


def _compute_content_key(job):
    plat = job["platform"]
    if plat not in DEDUPE_PLATFORMS:
        return None
    ext = job["ext"]
    path = job["path"]
    try:
        if ext == ".zip":
            with zipfile.ZipFile(path) as z:
                infos = [i for i in z.infolist() if not i.is_dir()]
                if not infos:
                    return None
                big = max(infos, key=lambda i: i.file_size)
                if big.file_size < 64:
                    return None
                return f"z:{big.CRC:08x}:{big.file_size}"
        if ext in RAW_ROM_EXTS:
            with open(path, "rb") as f:
                data = f.read(65536)
            return f"r:{hashlib.md5(data).hexdigest()}:{job['size']}"
    except Exception:
        return None
    return None


def _pinyin_fields(title):
    if lazy_pinyin is None:
        low = title.lower()
        return re.sub(r"\s+", "", low), low
    try:
        py = "".join(lazy_pinyin(title, style=Style.NORMAL))
        py = re.sub(r"\s+", "", py).lower()
        ini = "".join(lazy_pinyin(title, style=Style.FIRST_LETTER)).lower()
        ini = re.sub(r"[^0-9a-z]+", "", ini)
        return py, ini
    except Exception:
        low = title.lower()
        return re.sub(r"\s+", "", low), low


def _parse_rating(raw):
    try:
        r = float(raw)
    except Exception:
        return 0.0
    if r <= 0:
        return 0.0
    if r > 5:
        r = r / 4.0
    return round(max(0.0, min(5.0, r)), 1)


def _collect_jobs(rom_root):
    roots = [rom_root] if isinstance(rom_root, (str, Path)) else list(rom_root or [])
    jobs = []
    for root in roots:
        if not root:
            continue
        for folder, plat in FOLDER_TO_PLATFORM.items():
            base = Path(root) / folder
            if not base.is_dir():
                continue
            allowed = platform_exts(plat)
            for dp, dns, fns in os.walk(base):
                rel_dir = os.path.relpath(dp, base)
                if rel_dir == ".":
                    rel_dir = ""
                if folder == "naomi" and rel_dir:
                    dns[:] = []
                    continue
                if folder == "pc":
                    # DOS 游戏：顶层 .BAT 为入口，GAMES/<游戏名> 为实际游戏目录，不重复收录内部文件
                    dns[:] = [d for d in dns if d.lower() != "games" and d.lower() not in MEDIA_DIRS and not d.startswith(".")]
                else:
                    dns[:] = [d for d in dns if d.lower() not in MEDIA_DIRS and not d.startswith(".")]
                for fn in fns:
                    ext = os.path.splitext(fn)[1].lower()
                    if ext not in allowed:
                        continue
                    full = os.path.join(dp, fn)
                    try:
                        st = os.stat(full)
                    except OSError:
                        continue
                    if st.st_size <= 0:
                        continue
                    jobs.append({
                        "path": full, "root": str(root), "folder": folder, "platform": plat, "ext": ext,
                        "size": st.st_size, "mtime": st.st_mtime, "rel_dir": rel_dir,
                        "filename": fn, "stem": os.path.splitext(fn)[0],
                    })
    # NAOMI: top-level zip + chd with same stem -> keep the zip only.
    if True:
        stems_zip = {j["stem"].lower() for j in jobs if j["platform"] == "naomi" and j["ext"] == ".zip"}
        jobs = [j for j in jobs if not (j["platform"] == "naomi" and j["ext"] == ".chd" and j["stem"].lower() in stems_zip)]
    jobs = _apply_multidisc(jobs)
    return jobs


def _disc_match(stem):
    """识别 “游戏名 (Disc 1)” / “游戏名 CD2” 等碟片文件名，返回 (基础名, 碟号) 或 None。"""
    m = _DISC_MARK_RE.match(stem or "")
    if not m:
        return None
    base = re.sub(r"[\s._\-\(\[【]+$", "", m.group("base") or "").strip()
    if not base:
        return None
    return base, int(m.group(2))


def _m3u_is_ours(path):
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            return f.readline().strip().startswith(M3U_MARK)
    except OSError:
        return False


def _apply_multidisc(jobs):
    """同目录下多张 Disk/CD 的 cue 自动生成并维护 m3u 播放列表。

    生成的 m3u 作为主条目（记录碟片列表），各碟片 cue 标记为重复项并指向 m3u。
    用户自己创建的 m3u 不会被修改，只登记碟片信息。
    """
    groups = collections.defaultdict(list)
    for j in jobs:
        if j["ext"] != ".cue":
            continue
        dm = _disc_match(j["stem"])
        if not dm:
            continue
        base, num = dm
        key = (os.path.normcase(j["root"]), os.path.normcase(os.path.dirname(j["path"])),
               j["platform"], base.lower())
        groups[key].append((num, base, j))
    job_paths = {os.path.normcase(j["path"]): j for j in jobs}
    valid_m3u = set()
    for key, items in groups.items():
        if len(items) < 2:
            continue
        nums = [n for n, _b, _j in items]
        if len(set(nums)) != len(nums):
            continue
        items.sort(key=lambda x: x[0])
        base = items[0][1]
        first = items[0][2]
        m3u_path = os.path.join(os.path.dirname(first["path"]), base + ".m3u")
        disc_names = [j["filename"] for _n, _b, j in items]
        exists = os.path.isfile(m3u_path)
        if not exists or _m3u_is_ours(m3u_path):
            content = M3U_MARK + "\n" + "\n".join(disc_names) + "\n"
            need_write = True
            if exists:
                try:
                    with open(m3u_path, "r", encoding="utf-8-sig", errors="replace") as f:
                        need_write = f.read() != content
                except OSError:
                    need_write = True
            if need_write:
                try:
                    with open(m3u_path, "w", encoding="utf-8", newline="\n") as f:
                        f.write(content)
                except OSError:
                    continue
        if not os.path.isfile(m3u_path):
            continue
        valid_m3u.add(os.path.normcase(m3u_path))
        mj = job_paths.get(os.path.normcase(m3u_path))
        if mj is None:
            try:
                st = os.stat(m3u_path)
            except OSError:
                continue
            rel_dir = os.path.relpath(os.path.dirname(m3u_path),
                                      os.path.join(first["root"], first["folder"]))
            if rel_dir == ".":
                rel_dir = ""
            mj = {
                "path": m3u_path, "root": first["root"], "folder": first["folder"],
                "platform": first["platform"], "ext": ".m3u", "size": st.st_size,
                "mtime": st.st_mtime, "rel_dir": rel_dir,
                "filename": base + ".m3u", "stem": base,
            }
            jobs.append(mj)
            job_paths[os.path.normcase(m3u_path)] = mj
        mj["disc_count"] = len(items)
        mj["discs"] = disc_names
        for idx, (_n, _b, cj) in enumerate(items, start=1):
            cj["disc_child"] = True
            cj["disc_parent"] = m3u_path
            cj["disc_index"] = idx
    # cue 中引用的轨道文件（如 .bin）不再单独作为游戏条目显示
    track_parent = {}
    for j in jobs:
        if j["ext"] != ".cue":
            continue
        try:
            with open(j["path"], "r", encoding="utf-8-sig", errors="replace") as f:
                text = f.read(65536)
        except OSError:
            continue
        parent_dir = os.path.dirname(j["path"])
        parent_ref = j.get("disc_parent") if j.get("disc_child") else j["path"]
        for m in re.finditer(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))', text, re.I | re.M):
            name = m.group(1) or m.group(2)
            tp = os.path.normcase(os.path.normpath(os.path.join(parent_dir, name.replace("\\", "/"))))
            if tp not in track_parent:
                track_parent[tp] = parent_ref
    for j in jobs:
        if j["ext"] == ".cue":
            continue
        tp = os.path.normcase(os.path.normpath(j["path"]))
        if tp in track_parent and not j.get("disc_child"):
            j["disc_child"] = True
            j["disc_parent"] = track_parent[tp]
    # 清理不再对应有效多碟组合、且由本应用生成的 m3u
    for j in list(jobs):
        if j["ext"] == ".m3u" and os.path.normcase(j["path"]) not in valid_m3u and _m3u_is_ours(j["path"]):
            try:
                os.remove(j["path"])
            except OSError:
                pass
            try:
                jobs.remove(j)
            except ValueError:
                pass
    return jobs


def scan_library(progress=None, logger=None):
    """Scan the configured ROM root and update the SQLite library."""
    logger = logger or get_logger()
    lock = _get_scan_lock()
    if not lock.acquire(blocking=False):
        return {"ok": False, "error": "扫描已在进行中"}
    try:
        return _scan_library_inner(progress, logger)
    finally:
        lock.release()


def _scan_library_inner(progress, logger):
    t0 = time.time()
    settings = load_settings()
    roots = get_rom_roots(settings)
    if not roots:
        return {"ok": False, "error": "ROM 目录不存在，请在设置中指定正确的 ROM 根目录"}

    def report(phase, done, total, message=""):
        if progress:
            try:
                progress({"phase": phase, "done": done, "total": total, "message": message})
            except Exception:
                pass

    report("prepare", 0, 1, "准备 BIOS 与路径索引")
    try:
        ensure_romlinks(roots)
    except Exception as e:
        logger.warning("romlinks setup failed: %s", e)
    copied_bios = stage_bios(roots, logger)

    report("metadata", 0, 1, "解析 gamelist 元数据")
    metas = load_gamelists(roots)

    report("walk", 0, 1, "扫描 ROM 文件")
    jobs = _collect_jobs(roots)
    total = len(jobs)

    # Build media indexes for folders that actually have jobs.
    used_folders = sorted({(j["root"], j["folder"]) for j in jobs})
    media_index = {}
    for root, folder in used_folders:
        media_index[(root, folder)] = build_media_index(Path(root) / folder)

    conn = get_conn()
    try:
        existing = {}
        for row in conn.execute("SELECT path, size, mtime, content_key FROM games"):
            existing[row["path"]] = (row["size"], row["mtime"], row["content_key"])
        # 重扫时需要保留的用户数据：手动编辑的资料、已抓取/自定义的封面及其状态
        preserved = {}
        for row in conn.execute(
            "SELECT path, meta_source, cover_path, cover_status, cover_error, cover_tried_at, "
            + ", ".join(_MANUAL_META_COLS) + " FROM games WHERE COALESCE(source,'rom')='rom'"
        ):
            if row["meta_source"] == "manual" or row["cover_path"] or row["cover_status"]:
                preserved[row["path"]] = dict(row)
        disc_children = []
        now_iso = datetime.now().isoformat(timespec="seconds")

        # Reuse keys for unchanged files, compute the rest in parallel.
        need = []
        for j in jobs:
            old = existing.get(j["path"])
            if old and old[0] == j["size"] and abs((old[1] or 0) - j["mtime"]) < 1.0 and old[2]:
                j["content_key"] = old[2]
            elif j["platform"] in DEDUPE_PLATFORMS:
                need.append(j)
            else:
                j["content_key"] = None

        report("hash", 0, max(1, len(need)), "分析 ROM 内容指纹")
        if need:
            done = 0
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                fut_map = {ex.submit(_compute_content_key, j): j for j in need}
                for fut in concurrent.futures.as_completed(fut_map):
                    j = fut_map[fut]
                    try:
                        j["content_key"] = fut.result()
                    except Exception:
                        j["content_key"] = None
                    done += 1
                    if done % 200 == 0 or done == len(need):
                        report("hash", done, len(need), "分析 ROM 内容指纹")

        # Build records.
        records = []
        for idx, j in enumerate(jobs):
            plat = j["platform"]
            pinfo = PLATFORM_BY_ID[plat]
            collection, subcategory, priority = classify(j["folder"], j["rel_dir"])[1:]
            meta = metas.get(os.path.normcase(os.path.normpath(j["path"]))) or {}
            raw_name = meta.get("name") or fallback_title(j["filename"])
            title, tags, raw_clean = clean_title(raw_name)
            if not title:
                title = fallback_title(j["filename"])
            py, initials = _pinyin_fields(title)
            sort_title = py or title.lower()
            m_idx = media_index.get((j["root"], j["folder"]), {"images": {}, "videos": {}})
            cover = meta.get("image") or lookup_media(m_idx["images"], [j["stem"], raw_name, raw_clean, title])
            video = meta.get("video") or lookup_media(m_idx["videos"], [j["stem"], raw_name, raw_clean, title])
            desc = re.sub(r"[ \t]+", " ", meta.get("desc") or "").strip()
            rel_date = meta.get("releasedate") or ""
            m_year = re.match(r"^(\d{4})", rel_date)
            year = int(m_year.group(1)) if m_year else None
            cores = pinfo.get("cores") or []
            core = cores[0] if cores else ""
            fallback = ",".join(cores[1:])
            rel_path = os.path.relpath(j["path"], j["root"])
            rec = {
                "path": j["path"], "rel_path": rel_path, "rom_root": j["root"],
                "folder": j["folder"], "platform": plat,
                "collection": collection or "", "subcategory": subcategory or "",
                "title": title, "raw_title": raw_clean, "filename": j["filename"],
                "sort_title": sort_title, "pinyin": py, "initials": initials,
                "size": j["size"], "mtime": j["mtime"], "ext": j["ext"],
                "core": core, "core_fallback": fallback, "content_key": j["content_key"],
                "is_dup": 0, "dup_of": None, "cover_path": cover, "video_path": video,
                "description": desc, "rating": _parse_rating(meta.get("rating")),
                "release_date": rel_date, "year": year,
                "developer": meta.get("developer") or "", "publisher": meta.get("publisher") or "",
                "genre": meta.get("genre") or "", "players": meta.get("players") or "",
                "tags": json.dumps(tags, ensure_ascii=False),
                "added_at": now_iso, "priority": priority or 0,
                "platform_order": PLATFORM_ORDER.get(plat, 999),
                "meta_source": "gamelist" if meta else ("media" if cover else "fallback"),
                "cover_status": "local" if cover else "",
                "cover_error": "",
                "cover_tried_at": None,
                "disc_count": j.get("disc_count") or 0,
                "discs": json.dumps(j.get("discs") or [], ensure_ascii=False) if j.get("disc_count") else "",
            }
            apply_editorial(plat, title, rec)
            if j.get("disc_child"):
                rec["is_dup"] = 1
                disc_children.append((j.get("disc_parent") or "", j["path"]))
            old = preserved.get(j["path"])
            if old:
                if old.get("meta_source") == "manual":
                    for k in _MANUAL_META_COLS:
                        rec[k] = old.get(k)
                    rec["meta_source"] = "manual"
                old_cover = old.get("cover_path") or ""
                if rec["cover_path"]:
                    rec["cover_status"] = "local"
                    rec["cover_error"] = ""
                elif old_cover and os.path.isfile(old_cover):
                    rec["cover_path"] = old_cover
                    rec["cover_status"] = old.get("cover_status") or ""
                    rec["cover_error"] = old.get("cover_error") or ""
                    rec["cover_tried_at"] = old.get("cover_tried_at")
            records.append(rec)
            if idx % 1000 == 0 or idx == total - 1:
                report("index", idx + 1, max(1, total), "整理游戏资料与封面")

        # De-duplicate within platform by content key.
        groups = collections.defaultdict(list)
        for rec in records:
            if rec["content_key"]:
                groups[(rec["platform"], rec["content_key"])].append(rec)
        dup_updates = []
        for group in groups.values():
            if len(group) < 2:
                continue
            winner = sorted(group, key=lambda r: (-r["priority"], len(r["rel_path"]), r["rel_path"], r["path"]))[0]
            for rec in group:
                if rec is winner:
                    continue
                rec["is_dup"] = 1
                dup_updates.append((winner["path"], rec["path"]))

        report("save", 0, max(1, total), "写入游戏库")
        cols = [
            "path", "rel_path", "rom_root", "folder", "platform", "collection", "subcategory",
            "title", "raw_title", "filename", "sort_title", "pinyin", "initials",
            "size", "mtime", "ext", "core", "core_fallback", "content_key",
            "is_dup", "cover_path", "video_path", "description", "rating",
            "release_date", "year", "developer", "publisher", "genre", "players",
            "tags", "added_at", "priority", "platform_order", "meta_source",
            "cover_status", "cover_error", "cover_tried_at", "disc_count", "discs",
        ]
        placeholders = ",".join("?" for _ in cols)
        update_cols = [c for c in cols if c not in ("path", "added_at")]
        sql = (
            f"INSERT INTO games ({','.join(cols)}) VALUES ({placeholders}) "
            f"ON CONFLICT(path) DO UPDATE SET " + ",".join(f"{c}=excluded.{c}" for c in update_cols)
        )
        with conn:
            conn.execute("CREATE TEMP TABLE IF NOT EXISTS scan_seen (path TEXT PRIMARY KEY)")
            conn.execute("DELETE FROM scan_seen")
            batch = []
            for i, rec in enumerate(records):
                batch.append(tuple(rec[c] for c in cols))
                if len(batch) >= 400:
                    conn.executemany(sql, batch)
                    conn.executemany("INSERT OR IGNORE INTO scan_seen(path) VALUES (?)", [(b[0],) for b in batch])
                    batch = []
                    report("save", i + 1, max(1, total), "写入游戏库")
                rec["_sql_tuple"] = None
            if batch:
                conn.executemany(sql, batch)
                conn.executemany("INSERT OR IGNORE INTO scan_seen(path) VALUES (?)", [(b[0],) for b in batch])
            conn.execute("DELETE FROM games WHERE COALESCE(source,'rom')='rom' AND path NOT IN (SELECT path FROM scan_seen)")
            conn.execute("DELETE FROM scan_seen")
            # Duplicate pointers.
            conn.execute("UPDATE games SET dup_of=NULL WHERE is_dup=0")
            for winner_path, dup_path in dup_updates:
                conn.execute(
                    "UPDATE games SET dup_of=(SELECT id FROM games WHERE path=?) WHERE path=?",
                    (winner_path, dup_path),
                )
            for parent_path, child_path in disc_children:
                conn.execute(
                    "UPDATE games SET dup_of=(SELECT id FROM games WHERE path=?) WHERE path=?",
                    (parent_path, child_path),
                )
            # History keeps title/platform even if game rows change.
            conn.execute("UPDATE play_history SET title=COALESCE((SELECT title FROM games WHERE games.id=play_history.game_id), title), platform=COALESCE((SELECT platform FROM games WHERE games.id=play_history.game_id), platform) WHERE game_id IN (SELECT id FROM games)")

        # 同步本地 Windows / Steam / 串流 外部游戏（不影响 ROM 记录）
        report("external", 0, 1, "同步 Windows / Steam / 串流游戏")
        try:
            from external import sync_external
            ext_summary = sync_external(conn=conn, settings=settings, logger=logger)
        except Exception as e:
            logger.warning("external sync failed: %s", e)
            ext_summary = {}

        visible = sum(1 for r in records if not r["is_dup"])
        covers = sum(1 for r in records if r["cover_path"])
        elapsed = round(time.time() - t0, 1)
        settings["last_scan"] = now_iso
        settings["last_scan_root"] = roots_signature(roots)
        save_settings(settings)
        summary = {
            "ok": True, "roots": len(roots), "total": total, "visible": visible, "duplicates": total - visible,
            "covers": covers, "bios_copied": copied_bios, "elapsed": elapsed,
            "platforms": len({r["platform"] for r in records if not r["is_dup"]}),
            "win": ext_summary.get("win", 0), "steam": ext_summary.get("steam", 0),
            "stream": ext_summary.get("stream", 0), "steam_dir": ext_summary.get("steam_dir", ""),
        }
        logger.info("scan done: %s", summary)
        report("done", total, max(1, total), "扫描完成")
        return summary
    finally:
        conn.close()


def get_unsupported_counts(rom_root):
    roots = [rom_root] if isinstance(rom_root, (str, Path)) else list(rom_root or [])
    roots = [str(r) for r in roots if r]
    out = []
    if not roots:
        return out
    sig = roots_signature(roots)
    now = time.time()
    cache = getattr(get_unsupported_counts, "_cache", None)
    if cache and cache["root"] == sig and now - cache["ts"] < 600:
        return cache["data"]
    totals = {}
    for root in roots:
        for item in UNSUPPORTED:
            p = Path(root) / item["folder"]
            if not p.is_dir():
                continue
            exts = {".zip", ".pak", ".jar", ".png", ".sh", ".p8", ".pbp"}
            count = sum(1 for f in p.rglob("*") if f.is_file() and f.suffix.lower() in exts
                        and not any(part.lower() in MEDIA_DIRS or part.lower() == "previews" for part in f.parts))
            if count:
                key = item["folder"]
                if key in totals:
                    totals[key]["count"] += count
                else:
                    totals[key] = {**item, "count": count}
    out = list(totals.values())
    get_unsupported_counts._cache = {"root": sig, "ts": now, "data": out}
    return out
