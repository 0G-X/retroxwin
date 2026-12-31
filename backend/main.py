# -*- coding: utf-8 -*-
"""RetroX Win entry point: local server + Edge app window."""
import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))


def _preparse_data_dir(argv):
    for i, a in enumerate(argv):
        if a == "--data-dir" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--data-dir="):
            return a.split("=", 1)[1]
    return ""


_early_data_dir = _preparse_data_dir(sys.argv[1:])
if _early_data_dir:
    os.environ["RETROX_DATA_DIR"] = os.path.abspath(_early_data_dir)

from config import (  # noqa: E402
    APP_NAME, APP_VERSION, PORT, ROOT, DATA_DIR, BROWSER_PROFILE, get_logger, ensure_dirs, load_settings,
)
import platform_support as ps  # noqa: E402
from platform_support import IS_WINDOWS  # noqa: E402


def find_browser():
    return ps.find_browser() or None


def ping(port, timeout=1.2):
    return ping_info(port, timeout) is not None


def ping_info(port, timeout=1.2):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=timeout) as r:
            if r.status != 200:
                return None
            data = json.loads(r.read(65536).decode("utf-8", errors="replace"))
            return data if isinstance(data, dict) else {"ok": True}
    except Exception:
        return None


def _norm_ver(v):
    return str(v or "").strip().lstrip("vV")


def _same_path(a, b):
    if not a or not b:
        return False
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except Exception:
        return False


def _message_box(text, title):
    ps.message_box(text, title, "ok")


def ask_conflict(existing):
    old_ver = _norm_ver(existing.get("version")) or "?"
    if _norm_ver(existing.get("version")) != _norm_ver(APP_VERSION):
        reason = f"检测到正在运行的 RetroX Win 版本为 v{old_ver}，当前启动的版本为 v{APP_VERSION}。"
    else:
        reason = "检测到同一端口上已有一个使用不同数据目录的 RetroX Win 实例正在运行。"
    text = (reason + "\n\n是否关闭旧版并启动当前版本？\n\n"
            "· 选择「是」：关闭旧版并启动当前版本\n"
            "· 选择「否」：保留旧版，直接打开已有窗口\n"
            "· 选择「取消」：不启动")
    res = ps.message_box(text, f"{APP_NAME} v{APP_VERSION}", "yesnocancel")
    if res == "yes":
        return "replace"
    if res == "no":
        return "keep"
    return "cancel"


def stop_instance(port, info):
    """请求旧实例优雅退出，必要时结束其进程。返回端口是否已释放。"""
    logger = get_logger()
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/shutdown", data=b"{}", method="POST",
            headers={"Content-Type": "application/json", "X-RetroX-Action": "shutdown"},
        )
        with urllib.request.urlopen(req, timeout=2) as r:
            r.read()
    except Exception as e:
        logger.warning("graceful shutdown request failed: %s", e)
    for _ in range(20):
        if not ping(port, 0.4):
            return True
        time.sleep(0.15)
    pid = info.get("pid")
    if pid:
        try:
            ps.kill_pid(int(pid), force=True)
        except Exception as e:
            logger.warning("force stop old instance failed: %s", e)
    for _ in range(20):
        if not ping(port, 0.4):
            return True
        time.sleep(0.15)
    return False


def open_app_window(port):
    url = f"http://127.0.0.1:{port}/"
    browser = find_browser()
    if not browser:
        webbrowser.open(url)
        return None
    BROWSER_PROFILE.mkdir(parents=True, exist_ok=True)
    args = [
        browser,
        f"--app={url}",
        f"--user-data-dir={BROWSER_PROFILE}",
        "--window-size=1500,940",
        "--window-position=120,60",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-mode",
        "--disable-sync",
        "--disable-extensions",
        "--disable-component-update",
        "--hide-crash-restore-bubble",
        "--disable-features=Translate,msEdgeTranslate,msEdgeOnRamp,msEdgeSidebarV2,EdgeCollections",
        "--noerrdialogs",
    ]
    try:
        return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        webbrowser.open(url)
        return None


def main():
    parser = argparse.ArgumentParser(description="RetroX Win")
    parser.add_argument("--no-browser", action="store_true", help="只启动本地服务，不打开窗口")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--data-dir", default="", help="使用独立的数据目录（Windows 默认程序目录下的 data，Linux 默认 ~/.local/share/retroxwin）")
    parser.add_argument("--instance-policy", choices=("prompt", "replace", "keep", "cancel"), default="prompt",
                        help="端口上已有旧实例时的处理方式：prompt 弹窗询问 / replace 关闭旧版启动新版 / keep 保留旧版 / cancel 放弃启动")
    parser.add_argument("--scan-only", action="store_true", help="仅扫描游戏库后退出")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args()

    if args.version:
        print(f"{APP_NAME} {APP_VERSION}")
        return 0

    try:
        os.chdir(str(ROOT))
    except Exception:
        pass
    ensure_dirs()
    logger = get_logger()
    logger.info("starting %s %s data_dir=%s", APP_NAME, APP_VERSION, DATA_DIR)

    if args.scan_only:
        from server import bootstrap, get_scan_status
        import time as _t
        bootstrap()
        while True:
            st = get_scan_status()
            if not st["running"] and st["phase"] != "idle":
                print(st)
                return 0 if st.get("error") is None else 1
            _t.sleep(0.5)

    port = args.port
    existing = ping_info(port)
    if existing:
        logger.info("existing instance detected on port %s: %s", port, existing)
        same = (_norm_ver(existing.get("version")) == _norm_ver(APP_VERSION)
                and _same_path(existing.get("data_dir"), str(DATA_DIR)))
        if same:
            if not args.no_browser:
                open_app_window(port)
            return 0
        policy = args.instance_policy
        if policy == "prompt":
            interactive = (not args.no_browser) and not os.environ.get("RETROX_NO_DIALOG")
            policy = ask_conflict(existing) if interactive else "cancel"
        if policy == "replace":
            logger.info("replacing existing instance (version=%s pid=%s)", existing.get("version"), existing.get("pid"))
            if not stop_instance(port, existing):
                logger.error("old instance on port %s could not be stopped", port)
                if not args.no_browser and not os.environ.get("RETROX_NO_DIALOG"):
                    _message_box("旧版实例未能关闭，请手动退出后重试。", f"{APP_NAME} v{APP_VERSION}")
                return 1
        elif policy == "keep":
            if not args.no_browser:
                open_app_window(port)
            return 0
        else:
            logger.info("aborted due to existing instance on port %s", port)
            return 0

    # Import server modules only after path setup.
    from server import bootstrap, run_server, start_scan_async  # noqa: E402

    bootstrap()
    try:
        server = run_server(port)
    except OSError as e:
        logger.error("cannot bind port %s: %s", port, e)
        if ping(port):
            if not args.no_browser:
                open_app_window(port)
            return 0
        return 1

    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()
    logger.info("%s %s listening on http://127.0.0.1:%s (data=%s)", APP_NAME, APP_VERSION, port, DATA_DIR)

    if args.no_browser:
        try:
            while srv_thread.is_alive():
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        try:
            server.shutdown()
        except Exception:
            pass
        return 0

    # Wait for the server to become ready, then open the app window.
    for _ in range(50):
        if ping(port, 0.5):
            break
        time.sleep(0.1)
    browser_proc = open_app_window(port)
    if browser_proc is None:
        try:
            while srv_thread.is_alive():
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        try:
            server.shutdown()
        except Exception:
            pass
        return 0

    started = time.time()
    try:
        code = browser_proc.wait()
        elapsed = time.time() - started
        logger.info("browser process exited code=%s after %.1fs", code, elapsed)
        if elapsed > 3.0:
            # The app window was closed by the user: stop the backend.
            try:
                server.shutdown()
            except Exception:
                pass
            return 0
        # Edge may have handed off to an existing profile process; keep serving.
        while srv_thread.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        try:
            browser_proc.terminate()
        except Exception:
            pass
        server.shutdown()
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
