"""Native desktop entry point for AI Container Loading Planner.

Used both for source-mode desktop window (python desktop_main.py) and for the
PyInstaller single-file executable (AI Container Loading Planner.exe).

It starts the Flask backend on a free local port without any console window, then opens a genuine
native desktop window using pywebview (Edge WebView2 runtime). If WebView2/pywebview is
unavailable it falls back to a chrome-less Edge/Chrome app window or the default browser.
"""
import ctypes
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request

APP_NAME = "AI Container Loading Planner"
APP_TITLE = "AI 智能集装箱装箱规划"


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> str:
    if frozen():
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


def exe_dir() -> str:
    if frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def data_dir() -> str:
    if frozen():
        base = exe_dir()
        candidate = os.path.join(base, "data")
        try:
            os.makedirs(candidate, exist_ok=True)
            probe = os.path.join(candidate, ".write_probe")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
            return candidate
        except Exception:
            fb = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                              APP_NAME, "data")
            os.makedirs(fb, exist_ok=True)
            return fb
    return os.path.join(app_root(), "data")


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_server(port: int, timeout: float = 30.0) -> bool:
    url = f"http://127.0.0.1:{port}/api/bootstrap"
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=1.2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.15)
    return False


def screen_size():
    try:
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        return int(sw), int(sh)
    except Exception:
        return 1920, 1080


def find_edge():
    roots = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.environ.get("ProgramFiles", r"C:\Program Files"),
             os.environ.get("LOCALAPPDATA", "")]
    for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for r in roots:
            if not r:
                continue
            p = os.path.join(r, rel)
            if os.path.exists(p):
                return p
    return None


def message_box(text: str, title: str = APP_NAME):
    try:
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
    except Exception:
        pass


def fallback_browser(url: str, title: str) -> int:
    """Used only when the native WebView2 window cannot be created."""
    ddir = data_dir()
    profile = os.path.join(ddir, "webprofile")
    os.makedirs(profile, exist_ok=True)
    sw, sh = screen_size()
    w = max(1000, min(1480, sw - 80))
    h = max(700, min(930, sh - 60))
    edge = find_edge()
    if edge:
        try:
            proc = subprocess.Popen([
                edge, f"--app={url}", f"--user-data-dir={profile}",
                f"--window-size={w},{h}", "--no-first-run", "--no-default-browser-check",
                "--disable-background-mode", "--disable-sync",
            ])
            proc.wait()
            return 0
        except Exception:
            traceback.print_exc()
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass
    message_box("软件已在默认浏览器中打开。\n\n使用完毕后点击「确定」即可关闭后台服务。\n\n"
                "提示：安装 Microsoft Edge WebView2 Runtime 可获得原生桌面窗口体验。")
    return 0


def main() -> int:
    os.environ.setdefault("CLP_NO_BROWSER", "1")
    os.environ.setdefault("CLP_DESKTOP", "1")
    os.environ["CLP_NO_BROWSER"] = "1"
    os.environ["CLP_DESKTOP"] = "1"
    os.environ["CLP_EXE_DIR"] = exe_dir()
    os.environ.setdefault("PYTHONUTF8", "1")

    # In a windowed (no console) build sys.stdout/stderr may be None; redirect to a log file.
    ddir = data_dir()
    log_dir = os.path.join(ddir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_fp = None
    try:
        if sys.stdout is None or sys.stderr is None:
            log_fp = open(os.path.join(log_dir, "desktop.log"), "a", encoding="utf-8", buffering=1)
            if sys.stdout is None:
                sys.stdout = log_fp
            if sys.stderr is None:
                sys.stderr = log_fp
    except Exception:
        pass

    # Single instance of the desktop app (skip when running automated source tests with CLP_AUTOCLOSE)
    autoclose = 0
    try:
        autoclose = int(os.environ.get("CLP_AUTOCLOSE") or 0)
    except Exception:
        autoclose = 0
    mutex_handle = None
    if os.name == "nt" and not autoclose:
        try:
            kernel32 = ctypes.windll.kernel32
            mutex_handle = kernel32.CreateMutexW(None, False, "Local\\CLP_Desktop_App_v1")
            if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
                message_box("软件已在运行中。\nThe application is already running.")
                return 0
        except Exception:
            mutex_handle = None

    # Import backend after env so data dir resolution uses the executable folder.
    try:
        import app as backend
        from werkzeug.serving import make_server
    except Exception as e:
        traceback.print_exc()
        message_box("核心模块加载失败：\n" + str(e))
        return 1

    try:
        from packing.samplegen import ensure_sample_files
        ensure_sample_files()
    except Exception:
        traceback.print_exc()

    port = free_port()
    server = None
    try:
        server = make_server("127.0.0.1", port, backend.app, threaded=True)
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        if not wait_server(port, 30.0):
            message_box("本地服务启动超时，请查看日志：\n" + os.path.join(log_dir, "desktop.log"))
            return 2
        url = f"http://127.0.0.1:{port}/?desktop=1"
        sw, sh = screen_size()
        w = max(1100, min(1480, sw - 80))
        h = max(720, min(930, sh - 80))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        webview_mod = None
        try:
            import webview as webview_mod
        except Exception:
            webview_mod = None

        if webview_mod is not None and os.name == "nt":
            try:
                storage = os.path.join(ddir, "webview")
                os.makedirs(storage, exist_ok=True)
                icon_path = os.path.join(app_root(), "static", "favicon.ico")
                if not os.path.exists(icon_path):
                    icon_path = os.path.join(app_root(), "static", "icon.png")
                window = webview_mod.create_window(
                    APP_TITLE, url, width=w, height=h, x=x, y=y, min_size=(1100, 680),
                    resizable=True, confirm_close=False, text_select=True, background_color="#142B45",
                    zoomable=False,
                )
                if autoclose > 0:
                    def _closer():
                        time.sleep(autoclose)
                        try:
                            window.destroy()
                        except Exception:
                            os._exit(0)
                    threading.Thread(target=_closer, daemon=True).start()
                print(f"[desktop] native window starting on {url}", flush=True)
                webview_mod.start(
                    gui="edgechromium", debug=False, private_mode=False, storage_path=storage,
                    icon=icon_path if os.path.exists(icon_path) else None,
                )
                print("[desktop] window closed", flush=True)
                return 0
            except Exception:
                traceback.print_exc()
        # fallback: chrome-less Edge app window or default browser
        return fallback_browser(url, APP_TITLE)
    finally:
        try:
            if server is not None:
                server.shutdown()
        except Exception:
            pass
        try:
            if log_fp is not None:
                log_fp.flush()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
