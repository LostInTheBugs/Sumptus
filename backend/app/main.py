"""DepensesMaison — petite app web de gestion des dépenses du foyer."""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import init_db
from .routes.api import router as api_router

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Dépenses du foyer", version="2026.08.003")
app.include_router(api_router)


@app.on_event("startup")
def _startup():
    init_db()


@app.get("/")
def index():
    resp = FileResponse(STATIC_DIR / "index.html")
    resp.headers["Cache-Control"] = "no-store"
    return resp


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
