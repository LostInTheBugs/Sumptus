"""Update client tests. GitHub is never contacted: _http_get is always replaced."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, updates

ROOT = Path(__file__).resolve().parents[2]
CHANGELOG = """# Changelog

## [2026.10.001] — 2026-10-02
- not published yet

## [2026.09.015-c1] — 2026-09-20
- fix

## [2026.09.015] — 2026-09-18
- feature

## [2026.09.014] — 2026-09-14
- installed
"""


class FakeGitHub:
    def __init__(self, tag="2026.09.015-c1"):
        self.tag, self.calls, self.error = tag, [], None

    def __call__(self, url, headers=None):
        self.calls.append((url, headers or {}))
        if self.error:
            raise self.error
        if url == updates.LATEST_URL:
            if (headers or {}).get("If-None-Match") == self.tag:
                return 304, {}, b""
            body = {"tag_name": self.tag, "published_at": "2026-09-20T00:00:00Z", "body": "notes",
                    "assets": [{"name": "Sumptus-Windows.zip"}]}
            return 200, {"etag": self.tag}, json.dumps(body).encode()
        return 200, {}, CHANGELOG.encode()


@pytest.fixture()
def github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(updates, "_http_get", fake)
    return fake


@pytest.fixture()
def up(tmp_path, monkeypatch, github):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("SUMPTUS_DEPLOY", "docker")
    monkeypatch.setenv("UPDATE_CHECK", "1")
    monkeypatch.delenv("UPDATE_INTERVAL", raising=False)
    db.init_db()
    return updates.Updater("2026.09.014")


@pytest.fixture()
def client(up):
    app = FastAPI()
    app.include_router(updates.build_router(up))
    return TestClient(app)


def _agent(up):
    up.dir.mkdir(exist_ok=True)
    (up.dir / "agent").touch()


def test_versions():
    assert updates.is_newer("2026.09.015", "2026.09.014")
    assert updates.is_newer("2026.09.014-c1", "2026.09.014")
    assert updates.is_newer("2026.09.014-c10", "2026.09.014-c9")
    assert updates.is_newer("2026.10.001", "2026.09.014-c3")
    assert not updates.is_newer("2026.09.014", "2026.09.014")
    assert not updates.is_newer("2026.09.013", "2026.09.014")
    assert not updates.is_newer("2026.09.015", "unreleased")
    assert updates.parse_version("v2026.09.015") is None


def test_check_lists_every_missed_version(up):
    up.check()
    view = up.view()
    assert view["available"] and view["latest"]["tag"] == "2026.09.015-c1"
    assert "- fix" in view["changelog"] and "- feature" in view["changelog"]
    assert "installed" not in view["changelog"] and "not published" not in view["changelog"]


def test_check_uses_etag(up, github):
    up.check()
    up.check()
    assert github.calls[-1][1]["If-None-Match"] == "2026.09.015-c1"
    assert up.available and up.error is None


def test_check_failure_is_not_fatal(up, github):
    up.check()
    github.error = OSError("offline")
    up.check()
    assert up.error and up.available


def test_rate_limit_is_respected(up, github):
    github.error = updates.RateLimited(time.time() + 500)
    up.check()
    calls = len(github.calls)
    up.check()
    assert len(github.calls) == calls
    assert up.tick() > 400


def test_hourly_schedule(up, github):
    assert 3590 < up.tick() <= 3600
    calls = len(github.calls)
    up.tick()
    assert len(github.calls) == calls       # not due yet
    up.attempted_at -= 3601
    up.tick()
    assert len(github.calls) > calls


def test_disabled_checks_never_call_github(up, github):
    up.save_settings(False, 3600, True)
    up.tick()
    assert github.calls == []


def test_settings(client):
    body = {"check_enabled": True, "interval_seconds": 86400, "auto_update": True}
    assert client.put("/api/update/settings", json=body).json()["settings"] == body
    assert client.get("/api/update").json()["settings"] == body
    assert client.put("/api/update/settings", json={**body, "interval_seconds": 5}).status_code == 422


def test_kill_switch(client, github, monkeypatch, up):
    monkeypatch.setenv("UPDATE_CHECK", "0")
    assert client.get("/api/update").json()["allowed"] is False
    assert client.post("/api/update/check").status_code == 403
    assert client.post("/api/update/install", json={"tag": "2026.09.015-c1"}).status_code == 403
    up.start()
    assert up._thread is None and github.calls == []


def test_install_needs_host_script(client, up):
    client.post("/api/update/check")
    assert client.post("/api/update/install", json={"tag": "2026.09.015-c1"}).status_code == 409
    _agent(up)
    os.utime(up.dir / "agent", (1, 1))      # script stopped long ago
    assert client.post("/api/update/install", json={"tag": "2026.09.015-c1"}).status_code == 409


def test_install_request(client, up):
    client.post("/api/update/check")
    _agent(up)
    assert client.post("/api/update/install", json={"tag": "2026.09.099"}).status_code == 409
    r = client.post("/api/update/install", json={"tag": "2026.09.015-c1"})
    assert r.json()["job"]["state"] == "requested"
    assert (up.dir / "request").read_text().strip() == "2026.09.015-c1"
    assert len(list(up.dir.glob("sumptus-*.db"))) == 1


def test_auto_install_tries_once(up):
    _agent(up)
    up.tick()
    assert not (up.dir / "request").exists()        # off by default
    up.save_settings(True, 3600, True)
    up.tick()
    assert (up.dir / "request").exists()
    (up.dir / "request").unlink()
    (up.dir / "status").write_text("failed|2026.09.015-c1|broken")
    up.tick()
    assert not (up.dir / "request").exists()


# ---------- scripts/update.sh, with a real git clone and a fake docker ----------

@pytest.fixture()
def host(tmp_path):
    if not all(shutil.which(t) for t in ("bash", "git", "flock")):
        pytest.skip("needs bash, git and flock")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "WAIT_TRIES": "1",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}

    def git(*args, cwd):
        return subprocess.run(["git", *args], cwd=cwd, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    origin, clone = tmp_path / "origin", tmp_path / "clone"
    (origin / "scripts").mkdir(parents=True)
    git("init", "-q", "-b", "main", cwd=origin)
    shutil.copy(ROOT / "scripts" / "update.sh", origin / "scripts")
    (origin / ".gitignore").write_text("data/\n")
    for i, v in enumerate(("2026.09.014", "2026.09.015")):
        (origin / "VERSION").write_text(v + "\n")
        git("add", ".", cwd=origin)
        git("commit", "-qm", v, cwd=origin)
        git("tag", v, cwd=origin)
        if i == 0:
            git("clone", "-q", str(origin), str(clone), cwd=tmp_path)
    # Fake docker: "up" records the built version, "exec" compares the health check
    (tmp_path / "bin").mkdir()
    docker = tmp_path / "bin" / "docker"
    docker.write_text(f"""#!/bin/bash
if [ "$4" = up ]; then cp VERSION {tmp_path}/running; exit 0; fi
v="${{@: -1}}"
[ "$v" != "$BROKEN" ] && [ "$v" = "$(cat {tmp_path}/running)" ]
""")
    docker.chmod(0o755)

    class Host:
        dir = clone / "data" / "update"

        def run(self, tag=None, **extra):
            self.dir.mkdir(parents=True, exist_ok=True)
            if tag:
                (self.dir / "request").write_text(tag + "\n")
            subprocess.run([str(clone / "scripts" / "update.sh")], env={**env, **extra},
                           capture_output=True, text=True, timeout=60)
            status = self.dir / "status"
            return status.read_text().strip().split("|") if status.exists() else None

        def version(self):
            return (clone / "VERSION").read_text().strip()

        path = clone
        git = staticmethod(lambda *a: git(*a, cwd=clone))
    return Host()


def test_script_idle_only_signals_presence(host):
    assert host.run() is None
    assert (host.dir / "agent").exists()


@pytest.mark.parametrize("detached", [False, True])
def test_script_updates(host, detached):
    if detached:
        host.git("checkout", "-q", "--detach", "2026.09.014")
    assert host.run("2026.09.015") == ["done", "2026.09.015", ""]
    assert host.version() == "2026.09.015"
    assert not (host.dir / "request").exists()


@pytest.mark.parametrize("detached", [False, True])
def test_script_rolls_back(host, detached):
    if detached:
        host.git("checkout", "-q", "--detach", "2026.09.014")
    state, tag, message = host.run("2026.09.015", BROKEN="2026.09.015")
    assert (state, tag) == ("failed", "2026.09.015") and "retour à 2026.09.014" in message
    assert host.version() == "2026.09.014"


@pytest.mark.parametrize("tag", ["2026.09.014", "2026.08.001", "2026.09.099", "main", "$(touch pwned)", "--help"])
def test_script_refuses(host, tag):
    assert host.run(tag)[0] == "failed"
    assert host.version() == "2026.09.014"
    assert not (host.path / "pwned").exists()


def test_script_keeps_local_changes(host):
    (host.path / ".gitignore").write_text("data/\nmine\n")
    assert host.run("2026.09.015")[0] == "failed"
    assert "mine" in (host.path / ".gitignore").read_text()
