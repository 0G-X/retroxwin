# -*- coding: utf-8 -*-
"""RetroX Win API smoke test.

Runs the backend from source against an isolated data directory and a tiny
temporary ROM folder, exercises the main API surface plus the local-only
security guards, then shuts the server down and cleans up.

Usage:  python tests/smoke_api.py
Exit code 0 = all checks passed.
"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
PY = sys.executable
HEADERS = {"X-RetroX": "1", "X-Lang": "zh"}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Client:
    def __init__(self, port):
        self.port = port
        self.base = f"http://127.0.0.1:{port}"

    def get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=dict(HEADERS, **(headers or {})))
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode("utf-8")), dict(r.headers)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                data = json.loads(raw)
            except Exception:
                data = {"raw": raw}
            return e.code, data, dict(e.headers)

    def post(self, path, body=None, headers=None):
        data = json.dumps(body or {}).encode("utf-8")
        h = dict(HEADERS)
        h["Content-Type"] = "application/json"
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, headers=h, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                data = json.loads(raw)
            except Exception:
                data = {"raw": raw}
            return e.code, data

    def raw(self, method, path, headers=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        hdrs = dict(resp.getheaders())
        conn.close()
        return resp.status, data, hdrs


def wait_ping(port, timeout=25):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1.5) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            time.sleep(0.3)
    return None


def make_roms(base):
    roms = Path(base) / "roms"
    nes = roms / "nes"
    nes.mkdir(parents=True, exist_ok=True)
    # minimal fake NES headers with distinct payloads (avoid content de-dup)
    (nes / "Smoke Test Alpha.nes").write_bytes(b"NES\x1a" + b"A" * 64)
    (nes / "Smoke Test Beta.nes").write_bytes(b"NES\x1a" + b"B" * 64)
    return roms


def main():
    tmp = Path(tempfile.mkdtemp(prefix="retrox_smoke_api_"))
    data_dir = tmp / "data"
    port = free_port()
    proc = None
    failures = []

    def check(name, cond, detail=""):
        if cond:
            print(f"  [PASS] {name}")
        else:
            print(f"  [FAIL] {name} {detail}")
            failures.append(name)

    try:
        roms = make_roms(tmp)
        env = dict(os.environ)
        env["RETROX_NO_DIALOG"] = "1"
        log_path = tmp / "server_console.log"
        log_fh = open(log_path, "wb")
        try:
            proc = subprocess.Popen(
                [PY, str(BACKEND / "main.py"), "--no-browser", "--port", str(port),
                 "--data-dir", str(data_dir), "--instance-policy", "replace"],
                cwd=str(BACKEND), env=env,
                stdout=log_fh, stderr=subprocess.STDOUT,
            )
        finally:
            log_fh.close()
        info = wait_ping(port)
        check("server starts and /api/ping responds", bool(info and info.get("ok")), str(info))
        if not info:
            return 1
        c = Client(port)
        version = info.get("version", "")
        check("ping reports version 1.0.7", version == "1.0.7", version)
        check("ping reports platform", info.get("platform") in ("windows", "linux", "darwin"), str(info.get("platform")))
        st, init_scan, _ = c.get("/api/scan/status")
        check("fresh start before wizard_done does not auto-scan",
              init_scan.get("running") is False and not init_scan.get("error")
              and init_scan.get("phase") == "idle", str(init_scan)[:200])

        # --- static files + security headers
        st, body, hdrs = c.raw("GET", "/")
        check("GET / serves index.html", st == 200 and b"RetroX Win" in body, str(st))
        low = {k.lower(): v for k, v in hdrs.items()}
        check("security headers present",
              low.get("x-content-type-options") == "nosniff" and low.get("x-frame-options") == "DENY"
              and low.get("referrer-policy") == "no-referrer", str(low))
        st, body, _ = c.raw("GET", "/static/ui-kit.js")
        check("ui-kit.js served", st == 200 and b"RetroXUI" in body, str(st))
        st, body, _ = c.raw("GET", "/static/app.js")
        check("app.js served", st == 200 and b"RetroX" in body, str(st))

        # --- local-only security guards
        st, body, _ = c.raw("GET", "/api/ping", headers={"Host": "evil.example.com"})
        check("foreign Host rejected (403)", st == 403, str(st))
        st, body, _ = c.raw("GET", "/api/home", headers={"Host": "127.0.0.1:%d" % port})
        check("loopback Host allowed", st == 200, str(st))
        st, body, _ = c.raw("POST", "/api/settings", headers={"Content-Type": "application/json"},
                            body=b"{}")
        check("POST without X-RetroX rejected (403)", st == 403, str(st))
        st, body, _ = c.raw("POST", "/api/settings", headers={"X-RetroX": "1"},
                            body=b"{}")
        check("POST without JSON content-type rejected (415)", st == 415, str(st))
        st, body, _ = c.raw("POST", "/api/settings", headers={
            "X-RetroX": "1", "Content-Type": "application/json", "Origin": "https://evil.example.com"},
            body=b"{}")
        check("cross-origin POST rejected (403)", st == 403, str(st))
        st, body, _ = c.raw("POST", "/api/settings", headers={
            "X-RetroX": "1", "Content-Type": "application/json",
            "Origin": f"http://127.0.0.1:{port}"}, body=b"{}")
        check("same-origin POST allowed", st == 200, str(st))
        st, body, _ = c.raw("POST", "/api/shutdown", headers={
            "X-RetroX": "1", "Content-Type": "application/json"}, body=b"{}")
        check("shutdown requires X-RetroX-Action (403)", st == 403, str(st))

        # --- settings + scan
        st, res = c.post("/api/settings", {"rom_roots": [str(roms)], "start_scan": False})
        check("settings update with start_scan=false does not scan",
              st == 200 and res.get("ok") and res.get("scan") is None, str(res)[:200])
        time.sleep(0.5)
        st, s0, _ = c.get("/api/scan/status")
        check("scan stays idle after start_scan=false", not s0.get("running") and s0.get("phase") == "idle", str(s0)[:200])
        st, sstart = c.post("/api/scan", {})
        check("explicit /api/scan starts scan", st == 200 and sstart.get("ok") is not False, str(sstart)[:200])
        deadline = time.time() + 30
        status = {}
        while time.time() < deadline:
            st, status, _ = c.get("/api/scan/status")
            if not status.get("running") and status.get("phase") != "idle":
                break
            time.sleep(0.3)
        check("scan completes", not status.get("running") and not status.get("error"), str(status)[:200])

        st, home, _ = c.get("/api/home")
        check("home has games", st == 200 and (home.get("stats") or {}).get("total", 0) >= 2,
              str((home.get("stats") or {}).get("total")))
        check("home app reports platform", (home.get("app") or {}).get("platform") in ("windows", "linux", "darwin"),
              str((home.get("app") or {}).get("platform")))
        st, games, _ = c.get("/api/games?page=1")
        items = games.get("items") or []
        check("games list returns items", len(items) >= 2, str(len(items)))
        gid = items[0]["id"]

        st, detail, _ = c.get(f"/api/game/{gid}")
        check("game detail loads", st == 200 and detail.get("id") == gid, str(st))
        check("detail exposes discs/last_session fields",
              "discs" in detail and "last_session" in detail and "disc_count" in detail,
              str(list(detail.keys())[:20]))

        # --- manual metadata edit
        st, res = c.post("/api/game/meta", {"id": gid, "description": "Smoke desc", "year": 1994,
                                            "genre": "Action", "rating": 4.5, "developer": "Smoke"})
        d = (res.get("detail") or {})
        check("game meta saved", res.get("ok") and d.get("description") == "Smoke desc"
              and d.get("year") == 1994 and d.get("meta_source") == "manual", str(res)[:200])

        # --- batch operations
        st, res = c.post("/api/games/batch", {"ids": [gid], "action": "favorite"})
        check("batch favorite", res.get("ok") and res.get("affected") == 1, str(res))
        st, res = c.post("/api/games/batch", {"ids": [gid], "action": "hide"})
        check("batch hide", res.get("ok") and res.get("affected") == 1, str(res))
        st, g2, _ = c.get("/api/games?page=1")
        check("hidden game excluded from default list",
              all(it["id"] != gid for it in (g2.get("items") or [])), "")
        st, res = c.post("/api/games/batch", {"ids": [gid], "action": "unhide"})
        check("batch unhide", res.get("ok"), str(res))
        st, res = c.post("/api/games/batch", {"ids": [gid], "action": "unfavorite"})
        check("batch unfavorite", res.get("ok"), str(res))

        # --- filters
        st, flt, _ = c.get("/api/games?page=1&year=1994&genre=Action&played=0")
        check("filter params accepted", st == 200 and len(flt.get("items") or []) >= 1, str(flt.get("total")))

        # --- covers control
        st, res = c.post("/api/covers/pause", {"paused": True})
        check("covers pause", res.get("ok") and (res.get("status") or {}).get("paused") is True, str(res)[:160])
        st, res = c.post("/api/covers/pause", {"paused": False})
        check("covers resume", res.get("ok") and (res.get("status") or {}).get("paused") is False, str(res)[:160])
        st, res, _ = c.get("/api/covers/status")
        check("covers status has worker fields",
              res.get("ok") and "worker_count" in (res.get("status") or {}) and "fail_reasons" in (res.get("status") or {}),
              str(list((res.get("status") or {}).keys()))[:160])

        # --- per-game saves
        saves_dir = data_dir / "saves"
        saves_dir.mkdir(parents=True, exist_ok=True)
        (saves_dir / f"g{gid}.sav").write_bytes(b"SAVEDATA" * 8)
        st, res, _ = c.get(f"/api/game/{gid}/saves")
        check("game saves listed", res.get("ok") and (res.get("counts") or {}).get("save", 0) >= 1, str(res)[:160])
        st, res = c.post("/api/game/saves/backup", {"id": gid})
        check("game save backup created", res.get("ok") and (res.get("backup") or {}).get("name"), str(res)[:200])
        bname = (res.get("backup") or {}).get("name", "")
        (saves_dir / f"g{gid}.sav").write_bytes(b"CHANGED!")
        st, res = c.post("/api/game/saves/restore", {"id": gid, "name": bname})
        restored = (saves_dir / f"g{gid}.sav").read_bytes() == b"SAVEDATA" * 8
        check("game save restored", res.get("ok") and restored, str(res)[:200])
        st, res = c.post("/api/game/saves/delete", {"id": gid, "name": bname})
        check("game save backup deleted", res.get("ok"), str(res)[:200])

        # --- full backup / restore / delete
        st, res = c.post("/api/backup/create", {"include_covers": False})
        check("backup created", res.get("ok") and res.get("name"), str(res)[:200])
        backup_name = res.get("name", "")
        st, blist, _ = c.get("/api/backup/list")
        check("backup listed", blist.get("ok") and any(b.get("name") == backup_name for b in blist.get("backups") or []),
              str(blist)[:200])
        check("db snapshot listed", isinstance(blist.get("snapshots"), list), str(blist.get("snapshots"))[:120])
        st, res = c.post("/api/backup/restore", {"name": backup_name})
        check("backup restored", res.get("ok"), str(res)[:200])
        st, res = c.post("/api/backup/delete", {"name": backup_name})
        check("backup deleted", res.get("ok"), str(res)[:200])

        # --- diagnostics
        st, diag, _ = c.get("/api/diagnostics")
        check("diagnostics returned", st == 200 and bool(diag.get("summary_text")) and "library" in diag,
              str(list(diag.keys()))[:160])
        st, res = c.post("/api/diagnostics/export", {})
        check("diagnostics bundle exported", res.get("ok") and res.get("name"), str(res)[:200])

        # --- update check (empty feed -> ok, no update)
        st, res, _ = c.get("/api/update/check")
        check("update check works without feed", st == 200 and res.get("ok") is not False, str(res)[:200])

        # --- appearance setting
        st, res = c.post("/api/settings", {"appearance": "light"})
        check("appearance light saved", res.get("ok") and (res.get("settings") or {}).get("appearance") == "light",
              str((res.get("settings") or {}).get("appearance")))
        st, res = c.post("/api/settings", {"appearance": "dark"})
        check("appearance dark saved", res.get("ok") and (res.get("settings") or {}).get("appearance") == "dark",
              str((res.get("settings") or {}).get("appearance")))

        # --- clean shutdown
        st, res = c.post("/api/shutdown", {}, headers={"X-RetroX-Action": "shutdown"})
        check("shutdown accepted", st == 200 and res.get("ok"), str(st))
        try:
            proc.wait(timeout=8)
        except Exception:
            pass
    finally:
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        time.sleep(0.4)
        if failures or proc is not None and proc.poll() not in (None, 0):
            log_path = tmp / "server_console.log"
            if log_path.is_file():
                print("--- server_console.log (tail) ---")
                print(log_path.read_text(encoding="utf-8", errors="replace")[-8000:])
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if failures:
        print(f"FAILED ({len(failures)}): " + ", ".join(failures))
        return 1
    print("ALL API SMOKE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
