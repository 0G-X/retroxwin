# -*- coding: utf-8 -*-
"""RetroX Win UI smoke test (Playwright + Microsoft Edge, headless).

Starts the backend against an isolated data directory and a tiny temporary ROM
folder, then verifies:
  * first-run setup wizard (choose folder -> scan -> finish)
  * home / library rendering and version label
  * settings cards (backup / update / diagnostics) and appearance switch
  * English language switch

Usage:  python tests/smoke_ui.py
Requires: pip install playwright  (uses the installed Microsoft Edge channel)
"""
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


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_ping(port, timeout=25):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1.5) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            time.sleep(0.3)
    return None


def api_post(port, path, body=None, headers=None):
    data = json.dumps(body or {}).encode("utf-8")
    h = {"X-RetroX": "1", "Content-Type": "application/json", "X-Lang": "zh"}
    h.update(headers or {})
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def api_get(port, path, headers=None):
    h = {"X-Lang": "zh"}
    h.update(headers or {})
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=h)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def make_roms(base):
    roms = Path(base) / "roms"
    nes = roms / "nes"
    nes.mkdir(parents=True, exist_ok=True)
    (nes / "UI Smoke Alpha.nes").write_bytes(b"NES\x1a" + b"A" * 64)
    (nes / "UI Smoke Beta.nes").write_bytes(b"NES\x1a" + b"B" * 64)
    return roms


def main():
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        print("Playwright not available:", e)
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="retrox_smoke_ui_"))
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
        proc = subprocess.Popen(
            [PY, str(BACKEND / "main.py"), "--no-browser", "--port", str(port),
             "--data-dir", str(data_dir), "--instance-policy", "replace"],
            cwd=str(BACKEND), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        info = wait_ping(port)
        check("server starts", bool(info and info.get("ok")), str(info))
        if not info:
            return 1
        base = f"http://127.0.0.1:{port}"

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            ctx = browser.new_context(viewport={"width": 1366, "height": 860})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/#/home", wait_until="domcontentloaded")
            page.wait_for_selector(".wizard-card", timeout=15000)
            check("first-run wizard shown on empty fresh data", True)
            check("global scan overlay hidden on wizard open",
                  page.evaluate("document.querySelector('#scan-overlay').classList.contains('hidden')"))

            # step 1: enter ROM folder
            page.fill("#wiz-rom-dir", str(roms))
            page.click("#wiz-next")
            page.wait_for_selector("#wiz-scan", timeout=5000)
            # step 2: scan
            page.click("#wiz-scan")
            page.wait_for_timeout(800)
            check("global scan overlay stays hidden during wizard scan",
                  page.evaluate("document.querySelector('#scan-overlay').classList.contains('hidden')"))
            page.wait_for_selector("#wiz-next", timeout=40000)
            check("wizard scan finished and next enabled", True)
            page.click("#wiz-next")
            page.wait_for_selector("#wiz-finish", timeout=5000)
            # step 3: finish without network cover fetching
            page.uncheck("#wiz-auto-covers")
            page.click("#wiz-finish")
            page.wait_for_selector(".wizard-card", state="detached", timeout=8000)
            page.wait_for_timeout(1200)
            st = api_get(port, "/api/settings").get("settings") or {}
            check("wizard saved wizard_done=true", st.get("wizard_done") is True, str(st.get("wizard_done")))
            check("wizard saved rom root", any(os.path.normcase(x) == os.path.normcase(str(roms)) for x in (st.get("rom_roots") or [])),
                  str(st.get("rom_roots")))
            check("wizard saved auto_cover_fetch=false", st.get("auto_cover_fetch") is False, str(st.get("auto_cover_fetch")))

            # library view with games
            page.goto(base + "/#/library", wait_until="domcontentloaded")
            page.wait_for_selector(".game-card, .game-row", timeout=15000)
            check("library renders scanned games", page.locator(".game-card, .game-row").count() >= 2,
                  str(page.locator(".game-card, .game-row").count()))
            ver = page.inner_text("#side-version")
            check("sidebar shows v1.0.7", "1.0.7" in ver, ver)

            # settings view
            page.goto(base + "/#/settings", wait_until="domcontentloaded")
            page.wait_for_selector("#backup-card", timeout=15000)
            check("settings shows backup/update/diagnostics cards",
                  page.locator("#backup-card").count() == 1 and page.locator("#update-card").count() == 1
                  and page.locator("#diag-card").count() == 1)
            check("settings has setup wizard rerun button", page.locator("#btn-rerun-wizard").count() == 1)

            # appearance switch
            page.click('[data-appearance-pick="light"]')
            page.wait_for_function("document.documentElement.dataset.appearance === 'light'", timeout=8000)
            filt = page.evaluate("getComputedStyle(document.querySelector('.main')).filter")
            check("light appearance applied to UI", "invert" in (filt or ""), filt)
            page.wait_for_timeout(300)
            st = api_get(port, "/api/settings").get("settings") or {}
            check("light appearance persisted", st.get("appearance") == "light", str(st.get("appearance")))
            page.click('[data-appearance-pick="dark"]')
            page.wait_for_function("document.documentElement.dataset.appearance === 'dark'", timeout=8000)
            check("dark appearance restored", True)

            # rerun wizard from settings then skip
            page.click("#btn-rerun-wizard")
            page.wait_for_selector(".wizard-card", timeout=5000)
            page.click("#wiz-skip")
            page.wait_for_selector(".wizard-card", state="detached", timeout=8000)
            check("wizard can be reopened and skipped", True)

            # English language switch
            api_post(port, "/api/settings", {"language": "en"})
            page.goto(base + "/#/home", wait_until="domcontentloaded")
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector(".nav-item", timeout=10000)
            page.wait_for_timeout(800)
            home_label = page.inner_text('.nav-item[data-nav="home"] .nav-label')
            check("english language applied", home_label.strip() == "Home", home_label)
            check("no JS page errors", not errors, "; ".join(errors[:3]))

            ctx.close()
            browser.close()

        api_post(port, "/api/shutdown", {}, headers={"X-RetroX-Action": "shutdown"})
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
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if failures:
        print(f"FAILED ({len(failures)}): " + ", ".join(failures))
        return 1
    print("ALL UI SMOKE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
