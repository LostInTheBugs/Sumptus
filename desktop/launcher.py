"""Sumptus Desktop — starts the local server, then opens the app window.

Double-click Sumptus.exe (Windows) or Sumptus.app (macOS): the backend
(FastAPI + uvicorn) starts on a free local port (127.0.0.1) and the app
opens in a native window. All the data lives in the "data" folder next to
the application — backup = copy that folder, nothing ever leaves the
machine.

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
    """Working directory: next to the application (bundle) or repo root (dev).

    macOS: the binary lives in « Sumptus.app/Contents/MacOS/ » — data goes
    NEXT TO the .app (never inside it), like next to the .exe on Windows.
    """
    if getattr(sys, "frozen", False):  # PyInstaller executable
        exe = Path(sys.executable).resolve()
        if sys.platform == "darwin":
            for parent in exe.parents:
                if parent.suffix == ".app":
                    return parent.parent
        return exe.parent
    return Path(__file__).resolve().parent.parent


def data_dir(base: Path) -> Path:
    """The « data » folder: next to the application when writable.

    macOS fallback (read-only location — Gatekeeper translocation, mounted
    image): ~/Library/Application Support/Sumptus/data.
    """
    cand = base / "data"
    try:
        cand.mkdir(parents=True, exist_ok=True)
        probe = cand / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return cand
    except OSError:
        if sys.platform == "darwin":
            alt = Path.home() / "Library" / "Application Support" / "Sumptus" / "data"
            alt.mkdir(parents=True, exist_ok=True)
            return alt
        raise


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


def log_desktop(base: Path, line: str) -> None:
    """Small native-window journal (diagnostics): written next to the app."""
    try:
        (base / "desktop.log").write_text(line + "\n", encoding="utf-8")
    except Exception:
        pass


def screen_size() -> tuple:
    """Screen size (Windows / macOS) so the window never opens larger."""
    if sys.platform == "darwin":
        try:  # pywebview API; AppKit fallback; sane-size fallback
            import webview

            s = webview.screens[0]
            return int(s.width), int(s.height)
        except Exception:
            try:
                from AppKit import NSScreen

                f = NSScreen.mainScreen().frame()
                return int(f.size.width), int(f.size.height)
            except Exception:
                return 1280, 800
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

    The port changes at every start, so the page cannot remember the chosen
    language by itself: it is kept in a small file of the data folder.
    """

    def __init__(self, data) -> None:
        self._language_file = data / "language.txt"

    def save_language(self, code: str) -> None:
        self._language_file.write_text(str(code)[:2], encoding="utf-8")

    def _language(self) -> str:
        try:
            code = self._language_file.read_text(encoding="utf-8").strip()
        except OSError:
            return ""
        return code if len(code) == 2 and code.isascii() and code.isalpha() else ""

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
    data = data_dir(base)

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
    os.environ.setdefault("SUMPTUS_DEPLOY", "desktop")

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
    # Local server URL (diagnostics & CI; removed from the shipped zip)
    try:
        (base / "url.txt").write_text(url + "\n", encoding="utf-8")
    except Exception:
        pass

    if os.environ.get("SUMPTUS_NO_WINDOW") == "1":
        # headless mode (tests/CI): stdout may be absent (windowed binary)
        try:
            print(url, flush=True)
        except Exception:
            pass
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
        return

    try:
        import webview  # native window (WebView2 on Windows, WKWebView on macOS)

        sw, sh = screen_size()
        w = min(1320, max(900, sw - 80))
        h = min(880, max(600, sh - 120))
        api = DesktopApi(data)
        language = api._language()
        webview.create_window("Sumptus", url + (f"?lang={language}" if language else ""), width=w, height=h, min_size=(760, 540),
                              js_api=api)
        # The start() callback runs once the window is up: proof of a native
        # window, recorded in desktop.log (support & CI).
        webview.start(lambda: log_desktop(base, f"native window open — server {url}"))
        log_desktop(base, "window closed — application finished")
        return
    except Exception:  # window unavailable -> default browser
        import traceback

        log_desktop(
            base,
            "native window unavailable — opening in the browser\n\n"
            + traceback.format_exc(),
        )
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
