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


def gp_press(page, index, hold=110, settle=120):
    page.evaluate("([i, v]) => window.__setBtn(i, v)", [index, True])
    page.wait_for_timeout(hold)
    page.evaluate("([i, v]) => window.__setBtn(i, v)", [index, False])
    page.wait_for_timeout(settle)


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
            fake = {"active": None, "launches": 0, "focuses": 0, "stops": 0}

            def mock_api(route, tag):
                if tag == "launch":
                    body = json.loads(route.request.post_data or "{}")
                    sess = {"id": "mock-sess-1", "game_id": body.get("id", 1), "title": "UI Smoke Alpha",
                            "platform": "nes", "platform_name": "NES", "core": "nestopia", "core_name": "Nestopia",
                            "status": "running", "started_ts": int(time.time())}
                    fake["active"] = sess
                    fake["launches"] += 1
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "session": sess}))
                elif tag == "session":
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "active": fake["active"]}))
                elif tag == "focus":
                    fake["focuses"] += 1
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
                elif tag == "stop":
                    fake["stops"] += 1
                    fake["active"] = None
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
                else:
                    route.continue_()

            ctx.route("**/api/launch", lambda r: mock_api(r, "launch"))
            ctx.route("**/api/session/focus", lambda r: mock_api(r, "focus"))
            ctx.route("**/api/session/stop", lambda r: mock_api(r, "stop"))
            ctx.route("**/api/session", lambda r: mock_api(r, "session") if r.request.url.rstrip("/").endswith("/api/session") else r.continue_())

            page = ctx.new_page()
            page.add_init_script("""
                (() => {
                  const st = { buttons: new Array(16).fill(false), axes: [0, 0, 0, 0] };
                  const pad = { id: 'Mock Xbox Controller', index: 0, connected: true, mapping: 'standard',
                    get buttons() { return st.buttons.map(v => ({ pressed: !!v, touched: !!v, value: v ? 1 : 0 })); },
                    get axes() { return st.axes.slice(); } };
                  navigator.getGamepads = () => [pad];
                  window.__setBtn = (i, v) => { st.buttons[i] = v; };
                  window.__setAxis = (i, v) => { st.axes[i] = v; };
                })();
            """)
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
            check("sidebar shows v1.0.8", "1.0.8" in ver, ver)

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

            # --- gamepad full controller-only flows (mock navigator.getGamepads)
            page.goto(base + "/#/library", wait_until="domcontentloaded")
            page.wait_for_selector(".game-card", timeout=15000)
            page.wait_for_timeout(300)
            # first input activates gamepad focus ring on default library card
            gp_press(page, 12, hold=80, settle=160)  # D-Pad up (activates focus on first card)
            check("gamepad first input focuses a game card",
                  page.evaluate("document.querySelector('.gp-focus')?.classList.contains('game-card') === true"))

            # L3 toggles focus to sidebar nav and back
            gp_press(page, 10, hold=90, settle=150)
            check("L3 moves focus to sidebar navigation",
                  page.evaluate("document.querySelector('.gp-focus')?.classList.contains('nav-item') === true"))
            gp_press(page, 10, hold=90, settle=180)
            check("L3 second press returns focus to main content",
                  page.evaluate("document.querySelector('.gp-focus')?.classList.contains('game-card') === true"))

            # LT / RT platform filter cycling in library
            gp_press(page, 7, hold=80, settle=450)  # RT cycles platform filter to first platform
            hash_after_rt = page.evaluate("location.hash")
            check("RT changes platform filter in library", "platform=" in hash_after_rt, hash_after_rt)
            gp_press(page, 6, hold=80, settle=450)  # LT cycles back to All platforms
            check("LT cycles platform filter back to all", page.evaluate("location.hash") == "#/library",
                  page.evaluate("location.hash"))

            # Start global menu navigation + B close
            gp_press(page, 9, hold=90, settle=200)
            check("Start button opens global quick menu",
                  page.locator('[data-gp-kind="menu"]').count() == 1)
            check("global menu focused inside layer",
                  page.evaluate("!!document.querySelector('[data-gp-kind=\"menu\"] .gp-focus')"))
            gp_press(page, 7, hold=80, settle=120)  # RT -> last item
            last_cmd = page.evaluate("document.querySelector('[data-gp-kind=\"menu\"] .gp-focus')?.dataset.gpCmd || ''")
            check("RT in menu jumps to last action", last_cmd == "home", last_cmd)
            gp_press(page, 6, hold=80, settle=120)  # LT -> first item
            gp_press(page, 1, hold=90, settle=160)  # B closes menu only
            check("B closes global menu and restores focus",
                  page.locator('[data-gp-kind="menu"]').count() == 0 and page.evaluate("!!document.querySelector('.gp-focus')"))

            # Select opens search OSK; A types focused key, B backspaces; live results + LT jump + A opens detail
            gp_press(page, 8, hold=90, settle=200)
            check("Select opens search on-screen keyboard", page.locator('[data-gp-kind="osk"]').count() == 1)
            gp_press(page, 0, hold=90, settle=140)  # A on default focused key types it
            typed_len = page.evaluate("document.querySelector('#osk-preview-text')?.textContent.length || 0")
            check("OSK A key types highlighted character", typed_len == 1, str(typed_len))
            gp_press(page, 1, hold=90, settle=140)  # B in OSK = backspace
            typed_after = page.evaluate("document.querySelector('#osk-preview-text')?.textContent.length || 0")
            check("OSK B button backspaces without closing keyboard", typed_after == 0 and page.locator('[data-gp-kind="osk"]').count() == 1)
            for ch in ("s", "m", "o"):
                page.click(f'[data-osk-key="{ch}"]')
            page.wait_for_selector(".osk-res", timeout=8000)
            check("OSK live search returns matching games", page.locator(".osk-res").count() >= 1)
            gp_press(page, 6, hold=90, settle=150)  # LT focuses first result
            check("LT jumps focus to first search result",
                  page.evaluate("document.querySelector('.gp-focus')?.classList.contains('osk-res') === true"))
            gp_press(page, 0, hold=100, settle=250)  # A opens detail of result and closes OSK
            page.wait_for_selector("#detail-play", timeout=10000)
            check("selecting OSK result opens game detail modal",
                  page.locator('[data-gp-kind="osk"]').count() == 0 and page.locator("#detail-play").count() == 1)

            # Y in detail modal quick-launches game
            gp_press(page, 3, hold=100, settle=300)
            page.wait_for_selector("#launch-overlay:not(.hidden)", timeout=8000)
            check("Y quick-launches game from detail modal", fake["launches"] == 1, str(fake["launches"]))

            # B on running overlay minimizes to floating mini bar instead of stopping game
            gp_press(page, 1, hold=90, settle=250)
            check("B on running overlay minimizes to background mini bar",
                  page.evaluate("document.querySelector('#launch-overlay').classList.contains('hidden')") and
                  page.evaluate("!document.querySelector('#session-mini').classList.contains('hidden')") and
                  fake["stops"] == 0)

            # Start menu top item switches back to running game
            gp_press(page, 9, hold=90, settle=180)
            gp_press(page, 0, hold=90, settle=300)  # A on first item (切回正在运行的游戏)
            page.wait_for_selector("#launch-overlay:not(.hidden)", timeout=5000)
            check("Start menu first action switches back to running game",
                  page.evaluate("!document.querySelector('#launch-overlay').classList.contains('hidden')") and fake["focuses"] >= 1,
                  str(fake["focuses"]))

            # Move focus to End Game and press A -> confirmation defaults to Cancel, no immediate stop
            for _ in range(6):
                if page.evaluate("document.querySelector('#launch-stop')?.classList.contains('gp-focus')"):
                    break
                gp_press(page, 15, hold=70, settle=100)  # D-Pad right
            check("gamepad can reach End Game button", page.evaluate("document.querySelector('#launch-stop')?.classList.contains('gp-focus')"))
            gp_press(page, 0, hold=90, settle=180)
            check("End Game opens confirmation and does NOT stop game immediately",
                  fake["stops"] == 0 and page.locator('[data-gp-kind="confirm"]').count() == 1)
            check("End Game confirmation defaults to Cancel",
                  page.evaluate("document.querySelector('[data-gp-kind=\"confirm\"] .gp-focus')?.dataset.gpCmd === 'cancel'"))
            gp_press(page, 0, hold=90, settle=180)  # A on Cancel
            check("A on Cancel keeps game running and closes dialog",
                  fake["stops"] == 0 and page.locator('[data-gp-kind="confirm"]').count() == 0 and
                  page.evaluate("!document.querySelector('#launch-overlay').classList.contains('hidden')"))

            # Now focus OK via D-Pad right and end game cleanly
            gp_press(page, 0, hold=90, settle=160)
            gp_press(page, 15, hold=80, settle=120)  # right from Cancel -> OK
            gp_press(page, 0, hold=90, settle=1400)
            check("confirming End Game stops session and hides overlays",
                  fake["stops"] == 1 and page.evaluate("document.querySelector('#launch-overlay').classList.contains('hidden')") and
                  page.evaluate("document.querySelector('#session-mini').classList.contains('hidden')"), str(fake["stops"]))

            # After game stopped: ensure back on library view via gamepad RB cycling
            page.wait_for_timeout(400)
            for _ in range(6):
                if page.evaluate("location.hash").startswith("#/library"):
                    break
                gp_press(page, 5, hold=90, settle=450)  # RB cycles sections
            check("RB can cycle sections back to library", page.evaluate("location.hash").startswith("#/library"),
                  page.evaluate("location.hash"))
            page.wait_for_selector(".game-card", timeout=10000)

            # navigate up to reach a <select> and open picker with A
            sel_probe = "(() => { const f = document.querySelector('.gp-focus'); if (!f) return null; const s = f.tagName === 'SELECT' ? f : f.querySelector('select'); return s ? { id: s.id, value: s.value } : null; })()"
            found_sel = False
            for _ in range(10):
                cur_sel = page.evaluate(sel_probe)
                if cur_sel:
                    found_sel = True
                    break
                gp_press(page, 12, hold=70, settle=90)
            check("gamepad can focus a <select> dropdown", found_sel)
            if found_sel:
                cur_sel = page.evaluate(sel_probe)
                sel_id = cur_sel["id"]
                before_val = cur_sel["value"]
                gp_press(page, 0, hold=90, settle=180)
                check("A on <select> opens option picker modal", page.locator('[data-gp-kind="pick"]').count() == 1)
                gp_press(page, 13, hold=70, settle=100)  # move highlight in options
                gp_press(page, 1, hold=90, settle=180)   # B cancels
                after_val = page.evaluate(f"document.getElementById('{sel_id}')?.value")
                check("B cancels option picker without changing value", page.locator('[data-gp-kind="pick"]').count() == 0 and after_val == before_val, f"{before_val} -> {after_val}")

            # Ensure a game card is focused deterministically via L3 roundtrip, then X quick menu favorite
            gp_press(page, 10, hold=90, settle=160)  # L3 -> sidebar active item
            gp_press(page, 10, hold=90, settle=200)  # L3 -> back to default first card
            check("card focused before X menu", page.evaluate("document.querySelector('.gp-focus')?.classList.contains('game-card') === true"))
            gp_press(page, 2, hold=90, settle=200)
            check("X opens game quick actions menu", page.locator('[data-gp-kind="menu"]').count() == 1 and
                  page.locator('[data-gp-cmd="play"]').count() == 1 and page.locator('[data-gp-cmd="fav"]').count() == 1)
            # pick favorite action (second item)
            gp_press(page, 13, hold=80, settle=120)
            gp_press(page, 0, hold=90, settle=500)
            favs = api_get(port, "/api/games?favorites=1").get("items") or []
            check("X quick actions menu favorite action works and closes menu",
                  len(favs) >= 1 and page.locator('[data-gp-kind="menu"]').count() == 0, str(len(favs)))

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
