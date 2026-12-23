"""Recurring expenses tests."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import db, recurring
from app.main import app

TODAY = date(2026, 3, 15)


class FakeDate(date):
    current = TODAY

    @classmethod
    def today(cls):
        return cls.current


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "rec.db"))
    monkeypatch.setattr(recurring, "date", FakeDate)
    monkeypatch.setattr(FakeDate, "current", TODAY)
    db.init_db()
    c = TestClient(app)
    for name in ("Alex", "Camille"):
        c.post("/api/members", json={"name": name})
    return c


def _body(day, frequency="monthly", **extra):
    return {"date": day, "label": "Loyer", "amount": 1000, "paid_by": 1, "frequency": frequency, **extra}


def _dates(c):
    return sorted(e["date"] for e in c.get("/api/expenses").json())


def _move_to(monkeypatch, d):
    monkeypatch.setattr(FakeDate, "current", d)
    return recurring.create_due()


@pytest.mark.parametrize("start,frequency,anchor,expected", [
    ("2026-01-31", "monthly", 31, ["2026-02-28", "2026-03-31", "2026-04-30"]),
    ("2027-12-31", "monthly", 31, ["2028-01-31", "2028-02-29", "2028-03-31"]),
    ("2026-11-30", "quarterly", 30, ["2027-02-28", "2027-05-30", "2027-08-30"]),
    ("2024-02-29", "yearly", 29, ["2025-02-28", "2026-02-28", "2027-02-28", "2028-02-29"]),
    ("2026-12-28", "weekly", 28, ["2027-01-04", "2027-01-11"]),
])
def test_calendar(start, frequency, anchor, expected):
    d, got = date.fromisoformat(start), []
    for _ in expected:
        d = recurring.following(d, frequency, anchor)
        got.append(d.isoformat())
    assert got == expected


def test_first_date_in_the_past_is_saved_once(api):
    r = api.post("/api/recurring", json=_body("2026-01-05")).json()
    assert r["expense"]["date"] == "2026-01-05" and r["recurring"]["next_date"] == "2026-04-05"
    assert r["expense"]["recurring_id"] == r["recurring"]["id"]
    recurring.create_due()
    assert _dates(api) == ["2026-01-05"]


def test_today_creates_one_expense(api):
    r = api.post("/api/recurring", json=_body("2026-03-15")).json()
    assert r["recurring"]["next_date"] == "2026-04-15"
    recurring.create_due()
    assert _dates(api) == ["2026-03-15"]


def test_due_dates_and_catch_up(api, monkeypatch):
    r = api.post("/api/recurring", json=_body("2026-03-31")).json()
    assert r["expense"] is None and _dates(api) == []
    assert _move_to(monkeypatch, date(2026, 3, 30)) == 0
    assert _move_to(monkeypatch, date(2026, 6, 1)) == 3       # stopped for two months
    assert _move_to(monkeypatch, date(2026, 6, 1)) == 0
    assert _dates(api) == ["2026-03-31", "2026-04-30", "2026-05-31"]
    assert api.get("/api/recurring").json()[0]["next_date"] == "2026-06-30"
    assert api.get("/api/expenses").json()[0]["shares"] == [
        {"member_id": 1, "amount": 500}, {"member_id": 2, "amount": 500}]


def test_custom_split(api, monkeypatch):
    shares = [{"member_id": 1, "amount": 700}, {"member_id": 2, "amount": 300}]
    bad = _body("2026-04-01", split_mode="custom", shares=shares[:1])
    assert api.post("/api/recurring", json=bad).status_code == 422
    assert api.get("/api/recurring").json() == []
    api.post("/api/recurring", json=_body("2026-04-01", split_mode="custom", shares=shares))
    _move_to(monkeypatch, date(2026, 4, 1))
    assert api.get("/api/expenses").json()[0]["shares"] == shares


def test_edit_changes_the_future_only(api, monkeypatch):
    rid = api.post("/api/recurring", json=_body("2026-01-31")).json()["recurring"]["id"]
    _move_to(monkeypatch, date(2026, 4, 30))
    assert api.put(f"/api/recurring/{rid}", json=_body("2026-04-30")).status_code == 422
    # same next date: the rule stays on the last day of the month
    r = api.put(f"/api/recurring/{rid}", json={**_body("2026-05-31"), "amount": 1100}).json()
    assert r["amount"] == 1100 and r["anchor_day"] == 31
    _move_to(monkeypatch, date(2026, 6, 30))
    amounts = {e["date"]: e["amount"] for e in api.get("/api/expenses").json()}
    assert amounts == {"2026-01-31": 1000, "2026-03-31": 1000, "2026-04-30": 1000,
                       "2026-05-31": 1100, "2026-06-30": 1100}


def test_pause_skips_the_missed_dates(api, monkeypatch):
    rid = api.post("/api/recurring", json=_body("2026-04-01")).json()["recurring"]["id"]
    api.put(f"/api/recurring/{rid}/active", json={"active": False})
    assert _move_to(monkeypatch, date(2026, 6, 10)) == 0
    r = api.put(f"/api/recurring/{rid}/active", json={"active": True}).json()
    assert r["active"] and r["next_date"] == "2026-07-01" and _dates(api) == []


def test_delete_keeps_expenses(api):
    rid = api.post("/api/recurring", json=_body("2026-03-01")).json()["recurring"]["id"]
    assert api.delete(f"/api/recurring/{rid}").status_code == 200
    assert [e["recurring_id"] for e in api.get("/api/expenses").json()] == [None]


def test_member_and_category_deletion(api):
    cat = api.post("/api/categories", json={"name": "Maison"}).json()["id"]
    api.post("/api/recurring", json=_body("2026-04-01", category_id=cat))
    assert api.delete("/api/members/1").status_code == 409
    api.delete(f"/api/categories/{cat}")
    assert api.get("/api/recurring").json()[0]["category_id"] is None


def test_unknown_member_or_frequency(api):
    assert api.post("/api/recurring", json={**_body("2026-04-01"), "paid_by": 99}).status_code == 422
    assert api.post("/api/recurring", json=_body("2026-04-01", "daily")).status_code == 422


def test_one_broken_rule_does_not_stop_the_others(api, monkeypatch):
    for label in ("Broken", "Fine"):
        api.post("/api/recurring", json={**_body("2026-04-01"), "label": label})
    with db.get_conn() as conn:
        conn.execute("UPDATE recurring SET amount = -1 WHERE label = 'Broken'")
    assert _move_to(monkeypatch, date(2026, 4, 1)) == 1


def test_backup_round_trip(api):
    shares = [{"member_id": 1, "amount": 700}, {"member_id": 2, "amount": 300}]
    api.post("/api/recurring", json=_body("2026-03-01", split_mode="custom", shares=shares))
    before = api.get("/api/recurring").json()
    data = api.get("/api/export").json()
    assert api.post("/api/import", json=data).status_code == 200
    assert api.get("/api/recurring").json() == before
    assert api.get("/api/expenses").json()[0]["recurring_id"] == before[0]["id"]
    broken = {**data, "recurring": [{**data["recurring"][0], "frequency": "daily"}]}
    assert api.post("/api/import", json=broken).status_code == 422
    assert api.get("/api/recurring").json() == before
    # backup made before this version
    old = {k: v for k, v in data.items() if k != "recurring"}
    assert api.post("/api/import", json=old).status_code == 200
    assert api.get("/api/recurring").json() == []


def test_existing_database_is_migrated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "old.db"))
    with db.get_conn() as conn:
        conn.executescript("""
            CREATE TABLE members (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, color TEXT);
            CREATE TABLE expenses (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, label TEXT NOT NULL,
                amount REAL NOT NULL, category_id INTEGER, paid_by INTEGER NOT NULL, account_id INTEGER,
                split_mode TEXT NOT NULL DEFAULT 'equal', created_at TEXT);
            INSERT INTO members (name) VALUES ('Alex');
            INSERT INTO expenses (date, label, amount, paid_by) VALUES ('2026-01-01', 'Old', 5, 1);""")
    db.init_db()
    db.init_db()
    c = TestClient(app)
    assert c.get("/api/expenses").json()[0]["recurring_id"] is None
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert c.post("/api/recurring", json=_body(tomorrow)).status_code == 200
