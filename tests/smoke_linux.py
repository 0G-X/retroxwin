# -*- coding: utf-8 -*-
"""RetroX Win Linux platform smoke test.

Runs only on Linux (skips elsewhere). Uses an isolated temporary data dir and a
fake RetroArch shell script to verify the Linux port end to end:
  * XDG data directory, platform helpers (/proc process enumeration, memory, distro)
  * system / portable RetroArch discovery and config generation (gl driver, no wasapi)
  * symlink based ROM links and ASCII alias preparation
  * libretro .so core discovery and core install detection
  * Linux feature gating (Windows games / Steam hidden, streaming launcher works)
  * full launch -> stop cycle against the fake RetroArch

Usage:  python tests/smoke_linux.py
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

if not sys.platform.startswith("linux"):
    print("SKIP: Linux-only smoke test (current platform: %s)" % sys.platform)
    sys.exit(0)

TMP = Path(tempfile.mkdtemp(prefix="retrox_linux_smoke_"))
DATA = TMP / "data"
os.environ["RETROX_DATA_DIR"] = str(DATA)
os.environ["XDG_DATA_HOME"] = str(TMP / "xdg")

failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  [PASS] {name}")
    else:
        print(f"  [FAIL] {name} {detail}")
        failures.append(name)


def main():
    import platform_support as ps
    check("platform is linux", ps.IS_LINUX and ps.PLATFORM == "linux", ps.PLATFORM)
    check("core suffix is .so", ps.CORE_SUFFIX == ".so", ps.CORE_SUFFIX)

    # --- data dir under XDG (RETROX_DATA_DIR overrides here)
    import config
    check("data dir honours RETROX_DATA_DIR", str(config.DATA_DIR) == str(DATA), str(config.DATA_DIR))
    check("runtime dir lives under data dir on Linux",
          str(config.RUNTIME_DIR) == str(DATA / "runtime"), str(config.RUNTIME_DIR))

    # --- platform helpers
    kw = ps.popen_kwargs(new_group=True)
    check("popen_kwargs uses start_new_session", kw.get("start_new_session") is True, str(kw))
    pids = ps.iter_processes_posix()
    check("iter_processes_posix sees current process", any(p == os.getpid() for p, _ in pids), str(len(pids)))
    ct = ps.process_creation_time_posix(os.getpid())
    check("process_creation_time_posix returns timestamp", ct > 1_000_000_000, str(ct))
    mem = ps.memory_info()
    check("memory_info reports total_mb", int(mem.get("total_mb") or 0) > 0, str(mem))
    check("distro_info non-empty", bool(ps.distro_info()), ps.distro_info())

    config.ensure_dirs()
    from db import init_db, get_conn
    init_db()
    import scanner
    import launcher as launcher_mod
    import external as ext
    import catalog

    # --- fake RetroArch (portable bundle under DATA_DIR/runtime/retroarch)
    ra_dir = config.RETROARCH_DIR
    ra_dir.mkdir(parents=True, exist_ok=True)
    fake_ra = ra_dir / "retroarch"
    args_file = TMP / "fake_ra_args.txt"
    fake_ra.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$@\" > '{args_file}'\n"
        "echo 'Content ran for a total of: 0 days, 0 hours, 0 minutes, 1 seconds'\n"
        "sleep 30\n",
        encoding="utf-8",
    )
    os.chmod(fake_ra, 0o755)
    settings = config.load_settings()
    settings.update({"rom_roots": [], "wizard_done": True, "auto_cover_fetch": False, "retroarch_path": ""})
    config.save_settings(settings)
    resolved = ps.resolve_retroarch(settings)
    check("resolve_retroarch finds portable bundle", resolved is not None and Path(resolved) == fake_ra, str(resolved))
    manual_settings = dict(settings, retroarch_path=str(fake_ra))
    check("retroarch_path manual override works", ps.resolve_retroarch(manual_settings) == fake_ra)

    # --- config generation for Linux
    launcher = launcher_mod.Launcher()
    cfg_path = launcher.write_retroarch_config(settings)
    cfg_text = Path(cfg_path).read_text(encoding="utf-8")
    check("config uses OpenGL driver on Linux", 'video_driver = "gl"' in cfg_text, "")
    check("config has no d3d11 / wasapi", "d3d11" not in cfg_text and "wasapi" not in cfg_text, "")
    check("config keeps system/save directories",
          "system_directory" in cfg_text and "savefile_directory" in cfg_text, "")
    check("hotkeys config written", launcher.hotkeys_path().is_file(), str(launcher.hotkeys_path()))

    # --- cores (.so)
    core_name = catalog.PLATFORM_BY_ID["nes"]["cores"][0]
    core_file = config.CORES_DIR / f"{core_name}_libretro.so"
    core_file.parent.mkdir(parents=True, exist_ok=True)
    core_file.write_bytes(b"\x7fELF" + b"\x00" * 60_000)
    check("core_installed detects .so core", launcher.core_installed(core_name), str(core_file))
    check("core_path resolves .so core", Path(launcher.core_path(core_name)) == core_file, str(launcher.core_path(core_name)))
    check("find_core_file locates .so", ps.find_core_file(core_name) == core_file, str(ps.find_core_file(core_name)))

    # --- bootstrap gating (wizard_done / auto_scan)
    import server as server_mod
    calls = {"scan": 0, "cover": 0}
    orig_scan_async = server_mod.start_scan_async
    orig_cover_missing = server_mod.covers.start_missing
    orig_sync_ext = ext.sync_external
    server_mod.start_scan_async = lambda *a, **kw: calls.__setitem__("scan", calls["scan"] + 1)
    server_mod.covers.start_missing = lambda *a, **kw: calls.__setitem__("cover", calls["cover"] + 1)
    ext.sync_external = lambda *a, **kw: {}
    try:
        s0 = config.load_settings()
        s0.update({"rom_roots": [], "rom_root": "", "wizard_done": False, "auto_scan": True})
        s0.pop("auto_cover_fetch", None)
        config.save_settings(s0)
        server_mod.bootstrap()
        time.sleep(0.3)
        check("bootstrap skips scan/covers before wizard_done", calls["scan"] == 0 and calls["cover"] == 0, str(calls))

        s1 = config.load_settings()
        s1.update({"rom_roots": [str(TMP)], "rom_root": str(TMP), "wizard_done": True, "auto_scan": False, "auto_cover_fetch": True})
        config.save_settings(s1)
        server_mod.bootstrap()
        time.sleep(0.3)
        check("bootstrap honours auto_scan=false but fetches covers after wizard", calls["scan"] == 0 and calls["cover"] >= 1, str(calls))

        s2 = config.load_settings()
        s2.update({"auto_scan": True, "auto_cover_fetch": False})
        config.save_settings(s2)
        server_mod.bootstrap()
        time.sleep(0.3)
        check("bootstrap scans when wizard_done and auto_scan=true", calls["scan"] == 1, str(calls))
    finally:
        server_mod.start_scan_async = orig_scan_async
        server_mod.covers.start_missing = orig_cover_missing
        ext.sync_external = orig_sync_ext
        s_clean = config.load_settings()
        s_clean.update({"rom_roots": [], "rom_root": "", "wizard_done": True, "auto_cover_fetch": False})
        config.save_settings(s_clean)

    # --- ROM folder, symlink links and scan
    roms = TMP / "roms"
    (roms / "nes").mkdir(parents=True, exist_ok=True)
    (roms / "nes" / "Smoke Test.nes").write_bytes(b"NES\x1a" + b"L" * 64)
    settings = config.load_settings()
    settings["rom_roots"] = [str(roms)]
    settings["rom_root"] = str(roms)
    config.save_settings(settings)
    scanner.stage_bios([str(roms)])
    scanner.ensure_romlinks([str(roms)])
    link = config.LINK_JUNCTION
    check("romlinks is a symlink on Linux", link.is_symlink(), str(link))
    check("romlinks points to .retrox_links", os.path.samefile(str(link), str(roms / ".retrox_links")), "")
    summary = scanner.scan_library()
    check("scan_library imports NES game", bool(summary and summary.get("ok")), str(summary)[:160])
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM games WHERE platform='nes' AND is_dup=0").fetchone()
    finally:
        conn.close()
    check("game row exists", row is not None, "")
    if row is None:
        return 1
    gid = row["id"]

    # --- Linux feature gating for external games
    ok_win, msg_win, _ = ext.add_win_entry("/bin/true")
    check("add_win_entry rejected on Linux", not ok_win and "不支持" in msg_win, msg_win)
    check("detect_steam_dir disabled on Linux", ext.detect_steam_dir(settings) == "", "")
    ok_stream, msg_stream, _ = ext.add_stream_entry("Linux Launcher", "/bin/true")
    check("add_stream_entry works on Linux", ok_stream, str(msg_stream))
    ext_summary = ext.sync_external(settings=config.load_settings(), fetch_media=False)
    check("sync_external skips win/steam and keeps stream",
          ext_summary.get("win") == 0 and ext_summary.get("steam") == 0 and ext_summary.get("stream") == 1,
          str(ext_summary))

    # --- launch against fake RetroArch
    os.environ["RETROX_FAKE_ARGS"] = str(args_file)
    try:
        sess = launcher.launch(gid)
        check("launch returns starting session", bool(sess and sess.get("id")), str(sess)[:120])
        deadline = time.time() + 6
        while time.time() < deadline and not args_file.is_file():
            time.sleep(0.1)
        args = args_file.read_text(encoding="utf-8").splitlines() if args_file.is_file() else []
        check("fake RetroArch received --config", "--config" in args, str(args))
        check("fake RetroArch received --appendconfig", "--appendconfig" in args, str(args))
        check("fake RetroArch loaded .so core via -L", "-L" in args and any(a.endswith("_libretro.so") for a in args), str(args))
        check("alias path uses ASCII g<id> name", any(Path(a).name.startswith(f"g{gid}.") for a in args), str(args))
        alias_dir = roms / ".retrox_links" / "nes"
        alias_names = [p.name for p in alias_dir.iterdir()] if alias_dir.is_dir() else []
        check("alias file created under .retrox_links", any(n.startswith(f"g{gid}.") for n in alias_names), str(alias_names))
        launcher.stop_session()
        deadline = time.time() + 8
        while time.time() < deadline and launcher.get_state().get("active"):
            time.sleep(0.2)
        st = launcher.get_state()
        check("stop_session ends the session", st.get("active") is None, str(st.get("active")))
    except Exception as e:
        check("launch cycle", False, repr(e))

    return 0


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print()
    if failures:
        print(f"FAILED ({len(failures)}): " + ", ".join(failures))
        sys.exit(1)
    print("ALL LINUX SMOKE CHECKS PASSED")
    sys.exit(rc or 0)
