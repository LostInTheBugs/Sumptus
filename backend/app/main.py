"""Sumptus — household expense tracking (FastAPI + SQLite)."""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import auth, recurring
from .db import get_conn, init_db
from .routes.api import router as api_router
from .updates import Updater, build_router

STATIC_DIR = Path(os.environ.get("STATIC_DIR") or (Path(__file__).resolve().parent / "static"))


def _read_version() -> str:
    """Version from the VERSION file: repo checkout, Docker image or desktop bundle."""
    here = Path(__file__).resolve()
    candidates = [
        os.environ.get("VERSION_FILE", ""),
        here.parent.parent / "VERSION",          # Docker: /app/VERSION
        here.parent.parent.parent / "VERSION",   # repo checkout: <root>/VERSION
        Path.cwd() / "VERSION",
    ]
    for cand in candidates:
        if cand:
            p = Path(cand)
            try:
                if p.is_file():
                    return p.read_text(encoding="utf-8").strip()
            except OSError:
                continue
    return "unreleased"


APP_VERSION = _read_version()

app = FastAPI(title="Sumptus", version=APP_VERSION)
auth.install(app)
app.include_router(api_router)
app.include_router(recurring.router)

updater = Updater(APP_VERSION)
recurring_scheduler = recurring.Scheduler()
app.include_router(build_router(updater))


@app.on_event("startup")
def _startup():
    init_db()
    if os.environ.get("SEED_DEMO") == "1":
        from .seed import seed_demo
        conn = get_conn()
        try:
            result = seed_demo(conn)
            conn.commit()
            if result.get("seeded"):
                print(f"SEED_DEMO: fictional household seeded — {result}")
            else:
                print(f"SEED_DEMO: skipped ({result.get('reason')})")
        finally:
            conn.close()
    recurring_scheduler.start()
    updater.start()


@app.on_event("shutdown")
def _shutdown():
    updater.stop()
    recurring_scheduler.stop()


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "sumptus", "version": APP_VERSION}


@app.get("/api/version")
def version():
    return {"version": APP_VERSION}


@app.get("/")
def index():
    resp = FileResponse(STATIC_DIR / "index.html")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/favicon.ico")
def favicon():
    return FileResponse(STATIC_DIR / "brand" / "favicon.ico")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
