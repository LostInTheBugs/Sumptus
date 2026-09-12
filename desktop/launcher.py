"""Sumptus Desktop — starts the local server, then opens the app window.

Double-click Sumptus.exe: the backend (FastAPI + uvicorn) starts on a free
local port (127.0.0.1) and the app opens in a native window. All the data
lives in the "data" folder next to the executable — backup = copy that
folder, nothing ever leaves the machine.

Environment variables:
  SUMPTUS_NO_WINDOW=1  -> headless mode (no window; tests, CI)
  SUMPTUS_PORT=<port>  -> fixed port (default: automatic free port)
"""

import os
import socket
import sys
import threading
import time
from pathlib import Path


def base_dir() -> Path:
    """Working directory: next to the executable (bundle) or repo root (dev)."""
    if getattr(sys, "frozen", False):  # PyInstaller executable
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Bundled resources (_MEIPASS when frozen, repo root in dev)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return base_dir()


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_server(port: int, tries: int = 200) -> bool:
    for _ in range(tries):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def screen_size() -> tuple:
    """Screen size (Windows) so the window never opens larger than the screen."""
    try:
        import ctypes

        u = ctypes.windll.user32
        return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
    except Exception:
        return 1280, 800


class DesktopApi:
    """JS -> Python API exposed to the page (window.pywebview.api.*).

    Downloads through <a download> are silently blocked in the Windows
    WebView: the backup exports (JSON / CSV) therefore go through a native
    "Save as" dialog — see saveTextFile() in static/app.js.
    """

    def save_file(self, filename: str, content: str, path=None, b64: bool = False) -> dict:
        import base64 as _base64
        from pathlib import Path as _Path

        if not path:
            import webview

            win = webview.windows[0] if webview.windows else None
            if win is None:
                return {"ok": False, "error": "no-window"}
            chosen = win.create_file_dialog(webview.SAVE_DIALOG, save_filename=filename)
            if not chosen:
                return {"ok": False, "cancelled": True}
            path = chosen[0] if isinstance(chosen, (list, tuple)) else chosen
        data = _base64.b64decode(content) if b64 else str(content).encode("utf-8")
        _Path(str(path)).write_bytes(data)
        return {"ok": True, "path": str(path)}


def main() -> None:
    base = base_dir()
    data = base / "data"
    data.mkdir(exist_ok=True)

    # Configuration BEFORE importing the app (db.py / main.py read the env at import).
    os.environ.setdefault("DB_PATH", str(data / "sumptus.db"))
    static = resource_dir() / "app" / "static"
    if not getattr(sys, "frozen", False):
        # dev: importable backend package + repository static files
        sys.path.insert(0, str(base / "backend"))
        if not static.is_dir():
            static = base / "backend" / "app" / "static"
    os.environ.setdefault("STATIC_DIR", str(static))
    # the desktop package always starts with an empty, private database
    os.environ.setdefault("SEED_DEMO", "0")

    # Windowed binary (console=False): stdout/stderr are None under Windows,
    # which crashes uvicorn's logging setup (isatty on None).
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    import uvicorn
    from app.main import app

    port = int(os.environ.get("SUMPTUS_PORT") or 0) or free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    threading.Thread(target=server.run, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"
    wait_server(port)

    if os.environ.get("SUMPTUS_NO_WINDOW") == "1":
        # headless mode (tests/CI): stdout may be absent (windowed binary)
        try:
            print(url, flush=True)
        except Exception:
            pass
        try:
            (base / "url.txt").write_text(url + "\n", encoding="utf-8")
        except Exception:
            pass
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
        return

    try:
        import webview  # native window (WebView2 under Windows)

        sw, sh = screen_size()
        w = min(1320, max(900, sw - 80))
        h = min(880, max(600, sh - 120))
        webview.create_window("Sumptus", url, width=w, height=h, min_size=(760, 540),
                              js_api=DesktopApi())
        webview.start()  # blocks until the window is closed
        return
    except Exception:  # window unavailable -> default browser
        import webbrowser

        webbrowser.open(url)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    try:
        main()
    except Exception:  # windowed binary: record the crash in error.log
        import traceback

        try:
            (base_dir() / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        except Exception:
            pass
        raise
