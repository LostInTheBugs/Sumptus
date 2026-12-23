"""Monthly budgets tests."""
import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "budget.db"))
    db.init_db()
    c = TestClient(app)
    c.post("/api/members", json={"name": "Alex"})
    return c


def test_set_change_remove(api):
    cat = api.post("/api/categories", json={"name": "Courses", "budget": 450}).json()
    assert cat["budget"] == 450
    url = f"/api/categories/{cat['id']}"
    assert api.put(url, json={"name": "Courses", "budget": 400.5}).json()["budget"] == 400.5
    assert api.put(url, json={"name": "Marché"}).json()["budget"] == 400.5      # not sent: unchanged
    assert api.put(url, json={"name": "Marché", "budget": None}).json()["budget"] is None
    assert api.post("/api/categories", json={"name": "Loisirs"}).json()["budget"] is None


@pytest.mark.parametrize("budget", [0, -5, 1e12, "beaucoup"])
def test_invalid_budget(api, budget):
    assert api.post("/api/categories", json={"name": "Courses", "budget": budget}).status_code == 422


def test_backup(api):
    api.post("/api/categories", json={"name": "Courses", "budget": 450})
    data = api.get("/api/export").json()
    assert api.post("/api/import", json=data).status_code == 200
    assert api.get("/api/categories").json()[0]["budget"] == 450
    bad = {**data, "categories": [{**data["categories"][0], "budget": -1}]}
    assert api.post("/api/import", json=bad).status_code == 422
    old = {**data, "categories": [{k: v for k, v in data["categories"][0].items() if k != "budget"}]}
    assert api.post("/api/import", json=old).status_code == 200
    assert api.get("/api/categories").json()[0]["budget"] is None


def test_existing_database_is_migrated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "old.db"))
    with db.get_conn() as conn:
        conn.executescript("""
            CREATE TABLE categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
                                     icon TEXT, color TEXT);
            INSERT INTO categories (name, icon, color) VALUES ('Courses', '🛒', '#fff');""")
    db.init_db()
    db.init_db()
    assert TestClient(app).get("/api/categories").json()[0]["budget"] is None
