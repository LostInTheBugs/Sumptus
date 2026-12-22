"""Update client: compares the installed version with the latest GitHub release.

Nothing about the household is ever sent: the only outgoing requests are plain
GETs to GitHub. Installing depends on how Sumptus is deployed:

  docker   the container cannot (and must not) control Docker. It drops a
           request file in <data>/update, picked up by scripts/update.sh on
           the host (cron), which rebuilds the container on the release tag.
  desktop  the window links to the zip of the new release.
  source   the window links to the release page.
"""
import json
import os
import random
import re
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import certifi
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import db

REPO = "LostInTheBugs/Sumptus"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
CHANGELOG_URL = f"https://raw.githubusercontent.com/{REPO}/{{tag}}/CHANGELOG.md"

DEFAULT_INTERVAL = 3600
MIN_INTERVAL = 900
MAX_INTERVAL = 7 * 86400
MANUAL_CHECK_SPACING = 30   # seconds between two manual checks
AGENT_FRESHNESS = 300       # the host script runs every minute
RUNNING_TIMEOUT = 3600      # a "running" status older than this is a dead run
MAX_BYTES = 2_000_000
BACKUPS_KEPT = 3

VERSION_RE = re.compile(r"(\d{4})\.(\d{2})\.(\d{3})(?:-c(\d+))?")


def parse_version(text: str) -> tuple | None:
    """2026.09.014-c2 -> (2026, 9, 14, 2); None when it is not a release number."""
    m = VERSION_RE.fullmatch((text or "").strip())
    return tuple(int(g or 0) for g in m.groups()) if m else None


def is_newer(candidate: str, installed: str) -> bool:
    a, b = parse_version(candidate), parse_version(installed)
    return bool(a and b and a > b)


def changelog_between(text: str, installed: str, latest: str) -> str:
    """CHANGELOG sections newer than `installed`, up to `latest` included."""
    low, high = parse_version(installed), parse_version(latest)
    if not low or not high:
        return ""
    kept, keep = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            m = VERSION_RE.search(line)
            v = parse_version(m.group(0)) if m else None
            keep = bool(v and low < v <= high)
        if keep:
            kept.append(line)
    return "\n".join(kept).strip()


class RateLimited(Exception):
    def __init__(self, until: float):
        super().__init__("rate limited")
        self.until = until


def _http_get(url: str, headers: dict | None = None) -> tuple[int, dict, bytes]:
    """GET -> (status, lower-case headers, body). 304 is a normal answer."""
    # certifi on top of the system store: frozen macOS builds have no CA file.
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(certifi.where())
    req = urllib.request.Request(url, headers={"User-Agent": "Sumptus-updater", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            body = resp.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("response too large")
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, body
    except urllib.error.HTTPError as e:
        heads = {k.lower(): v for k, v in e.headers.items()}
        if e.code == 304:
            return 304, heads, b""
        if e.code == 429 or (e.code == 403 and (
                heads.get("x-ratelimit-remaining") == "0" or "retry-after" in heads)):
            raise RateLimited(_retry_at(heads)) from e
        raise


def _retry_at(heads: dict) -> float:
    now = time.time()
    try:
        if "retry-after" in heads:
            until = now + int(heads["retry-after"])
        else:
            until = float(heads["x-ratelimit-reset"])
    except (KeyError, ValueError):
        until = now + 3600
    return min(max(until, now + 60), now + 86400)


def _env_interval() -> int:
    try:
        value = int(os.environ.get("UPDATE_INTERVAL") or DEFAULT_INTERVAL)
    except ValueError:
        value = DEFAULT_INTERVAL
    return min(max(value, MIN_INTERVAL), MAX_INTERVAL)


class Updater:
    def __init__(self, version: str):
        self.version = version
        self.release: dict | None = None
        self.changelog = ""
        self.etag = ""
        self.checked_at: float | None = None
        self.attempted_at = 0.0
        self.blocked_until = 0.0
        self.error: str | None = None
        self._check_lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------- configuration ----------

    @property
    def allowed(self) -> bool:
        """UPDATE_CHECK=0 turns the feature off, whatever the saved settings say."""
        return os.environ.get("UPDATE_CHECK", "1").strip().lower() not in ("0", "false", "no", "off")

    @property
    def mode(self) -> str:
        mode = os.environ.get("SUMPTUS_DEPLOY", "source")
        return mode if mode in ("docker", "desktop") else "source"

    def settings(self) -> dict:
        conn = db.get_conn()
        try:
            rows = {r["key"]: r["value"] for r in conn.execute(
                "SELECT key, value FROM settings WHERE key LIKE 'update\\_%' ESCAPE '\\'")}
        finally:
            conn.close()
        try:
            interval = int(rows["update_interval"])
        except (KeyError, ValueError):
            interval = _env_interval()
        return {
            "check_enabled": rows.get("update_check", "1") == "1",
            "interval_seconds": min(max(interval, MIN_INTERVAL), MAX_INTERVAL),
            "auto_update": rows.get("update_auto", "0") == "1",
        }

    def save_settings(self, check_enabled: bool, interval_seconds: int, auto_update: bool) -> None:
        conn = db.get_conn()
        try:
            conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", [
                ("update_check", "1" if check_enabled else "0"),
                ("update_interval", str(interval_seconds)),
                ("update_auto", "1" if auto_update else "0"),
            ])
            conn.commit()
        finally:
            conn.close()
        self._wake.set()

    # ---------- check ----------

    @property
    def available(self) -> bool:
        return bool(self.release and is_newer(self.release["tag"], self.version))

    def check(self) -> None:
        """Ask GitHub once. Never raises: failures end up in self.error."""
        with self._check_lock:
            now = time.time()
            if now < self.blocked_until:
                return
            self.attempted_at = now
            try:
                headers = {"Accept": "application/vnd.github+json"}
                if self.etag:
                    headers["If-None-Match"] = self.etag   # a 304 is free of quota
                status, heads, body = _http_get(LATEST_URL, headers)
                if status != 304:
                    data = json.loads(body)
                    tag = data["tag_name"]
                    if not parse_version(tag):
                        raise ValueError("unexpected release tag")
                    release = {
                        "tag": tag,
                        "url": f"https://github.com/{REPO}/releases/tag/{tag}",
                        "published_at": data.get("published_at"),
                        "notes": data.get("body") or "",
                        "assets": [a["name"] for a in data.get("assets", [])],
                    }
                    if not self.release or self.release["tag"] != tag:
                        self.changelog = ""
                    self.release = release
                    self.etag = heads.get("etag", "")
                if self.available and not self.changelog:
                    self.changelog = self._fetch_changelog(self.release["tag"])
                self.checked_at = time.time()
                self.error = None
            except RateLimited as e:
                self.blocked_until = e.until
                self.error = "GitHub limite les requêtes, nouvel essai plus tard."
            except Exception as e:
                print(f"Update check failed: {type(e).__name__}: {e}")
                self.error = "Impossible de joindre GitHub."

    def _fetch_changelog(self, tag: str) -> str:
        try:
            _, _, body = _http_get(CHANGELOG_URL.format(tag=tag))
            return changelog_between(body.decode("utf-8"), self.version, tag)
        except Exception as e:   # the release notes are shown instead
            print(f"Changelog download failed: {type(e).__name__}: {e}")
            return ""

    # ---------- install (Docker: request to the host script) ----------

    @property
    def dir(self) -> Path:
        return Path(db.DB_PATH).parent / "update"

    def agent_ready(self) -> bool:
        """True when scripts/update.sh ran on the host recently."""
        if self.mode != "docker":
            return False
        try:
            return time.time() - (self.dir / "agent").stat().st_mtime < AGENT_FRESHNESS
        except OSError:
            return False

    def job(self) -> dict | None:
        """Last install: {"state": requested|running|done|failed, "tag", "message"}."""
        try:
            tag = (self.dir / "request").read_text(encoding="utf-8").strip()
            return {"state": "requested", "tag": tag, "message": ""}
        except OSError:
            pass
        try:
            path = self.dir / "status"
            state, tag, message = (path.read_text(encoding="utf-8").strip().split("|", 2) + ["", ""])[:3]
            if state == "running" and time.time() - path.stat().st_mtime > RUNNING_TIMEOUT:
                state, message = "failed", "Mise à jour interrompue"
            return {"state": state, "tag": tag, "message": message}
        except OSError:
            return None

    def _backup_db(self) -> None:
        target = self.dir / f"sumptus-{self.version}-{time.strftime('%Y%m%d-%H%M%S')}.db"
        src, dst = db.get_conn(), sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        for old in sorted(self.dir.glob("sumptus-*.db"), key=lambda p: p.stat().st_mtime)[:-BACKUPS_KEPT]:
            old.unlink()

    def request_install(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self._backup_db()
        tmp = self.dir / "request.tmp"
        tmp.write_text(self.release["tag"] + "\n", encoding="utf-8")
        tmp.replace(self.dir / "request")

    def _auto_install(self) -> None:
        if not (self.available and self.agent_ready()):
            return
        job = self.job()
        # One automatic attempt per version: a failed one waits for a human.
        if job and (job["state"] in ("requested", "running") or job["tag"] == self.release["tag"]):
            return
        self.request_install()

    # ---------- background loop ----------

    def start(self) -> None:
        if not self.allowed or self._thread:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="update-check", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=1)
            self._thread = None

    def _run(self) -> None:
        # Jitter: projects restarted together do not all hit GitHub at once.
        self._stop.wait(random.uniform(5, 60))
        while not self._stop.is_set():
            self._wake.clear()
            delay = 60.0
            try:
                delay = self.tick()
            except Exception as e:
                print(f"Update loop error: {type(e).__name__}: {e}")
            self._wake.wait(delay)

    def tick(self) -> float:
        """Check if due, install if asked to; returns the seconds to wait."""
        conf = self.settings()
        if not conf["check_enabled"]:
            return 3600.0
        due = max(self.attempted_at + conf["interval_seconds"], self.blocked_until)
        if time.time() >= due:
            self.check()
            due = max(self.attempted_at + conf["interval_seconds"], self.blocked_until)
        if conf["auto_update"]:
            self._auto_install()
        return max(due - time.time(), 1.0)

    # ---------- API view ----------

    def view(self) -> dict:
        out = {
            "allowed": self.allowed,
            "installed": self.version,
            "mode": self.mode,
            "settings": self.settings(),
            "available": self.available,
            "latest": None,
            "changelog": "",
            "checked_at": self.checked_at,
            "error": self.error,
            "can_install": self.agent_ready(),
            "job": self.job() if self.mode == "docker" else None,
        }
        if self.release:
            out["latest"] = self.release
            if self.available:
                out["changelog"] = self.changelog or self.release["notes"]
        return out


class UpdateSettingsIn(BaseModel):
    check_enabled: bool
    interval_seconds: int = Field(ge=MIN_INTERVAL, le=MAX_INTERVAL)
    auto_update: bool


class InstallIn(BaseModel):
    tag: str


def build_router(updater: Updater) -> APIRouter:
    router = APIRouter(prefix="/api/update")

    def require_allowed():
        if not updater.allowed:
            raise HTTPException(403, "Les mises à jour sont désactivées sur ce serveur")

    @router.get("")
    def get_update():
        return updater.view()

    @router.post("/check")
    def check_now():
        require_allowed()
        if time.time() - updater.attempted_at >= MANUAL_CHECK_SPACING:
            updater.check()
        return updater.view()

    @router.put("/settings")
    def put_settings(body: UpdateSettingsIn):
        require_allowed()
        updater.save_settings(**body.model_dump())
        return updater.view()

    @router.post("/install")
    def install(body: InstallIn):
        require_allowed()
        if not updater.available or body.tag != updater.release["tag"]:
            raise HTTPException(409, "Cette version n'est plus la dernière : relancez la vérification")
        if not updater.agent_ready():
            raise HTTPException(409, "Le script de mise à jour n'est pas actif sur le serveur")
        job = updater.job()
        if not (job and job["state"] in ("requested", "running")):
            updater.request_install()
        return updater.view()

    return router
