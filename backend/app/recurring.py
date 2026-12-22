"""Recurring expenses: a rule creates a normal expense at every due date.

Due dates are handled when the app starts, then every half hour. If Sumptus was
stopped, the dates missed meanwhile are caught up.
"""
import calendar
import sqlite3
import threading
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .db import get_conn
from .routes.api import ExpenseIn, ShareIn, _expense_full, _validate_date, insert_expense

MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}
CHECK_SECONDS = 1800
MAX_CATCH_UP = 1000   # expenses created by one rule in one pass


class RecurringIn(ExpenseIn):
    """`date` is the first (or, when editing, the next) due date."""
    frequency: Literal["weekly", "monthly", "quarterly", "yearly"]


class ActiveIn(BaseModel):
    active: bool


def following(d: date, frequency: str, anchor_day: int) -> date:
    """Next due date. anchor_day keeps a "31st" rule on the last day of short
    months without drifting: 31 Jan -> 28 Feb -> 31 Mar."""
    if frequency == "weekly":
        return d + timedelta(days=7)
    year, month0 = divmod(d.year * 12 + d.month - 1 + MONTHS[frequency], 12)
    return date(year, month0 + 1, min(anchor_day, calendar.monthrange(year, month0 + 1)[1]))


def _after_today(d: date, frequency: str, anchor_day: int, include_today: bool) -> date:
    today = date.today()
    while d < today or (d == today and not include_today):
        d = following(d, frequency, anchor_day)
    return d


# ---------- storage ----------

def _shares(c, rid: int) -> list[dict]:
    return [dict(s) for s in c.execute(
        "SELECT member_id, amount FROM recurring_shares WHERE recurring_id = ? ORDER BY member_id", (rid,))]


def _full(c, rid: int) -> dict:
    row = c.execute("""
        SELECT r.*, cat.name AS category_name, cat.icon AS category_icon, m.name AS paid_by_name
        FROM recurring r
        LEFT JOIN categories cat ON cat.id = r.category_id
        LEFT JOIN members m ON m.id = r.paid_by
        WHERE r.id = ?
    """, (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "Dépense récurrente introuvable")
    return {**dict(row), "active": bool(row["active"]), "shares": _shares(c, rid)}


def _save(c, body: RecurringIn, next_date: date, anchor_day: int, rid: int | None = None) -> int:
    values = (body.label.strip(), body.description.strip(), body.amount, body.category_id, body.paid_by,
              body.account_id, body.split_mode, body.frequency, anchor_day, next_date.isoformat())
    if rid is None:
        rid = c.execute("""
            INSERT INTO recurring (label, description, amount, category_id, paid_by, account_id,
                                   split_mode, frequency, anchor_day, next_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", values).lastrowid
    else:
        c.execute("""
            UPDATE recurring SET label=?, description=?, amount=?, category_id=?, paid_by=?, account_id=?,
                                 split_mode=?, frequency=?, anchor_day=?, next_date=?
            WHERE id=?""", (*values, rid))
        c.execute("DELETE FROM recurring_shares WHERE recurring_id = ?", (rid,))
    if body.split_mode == "custom":
        if not body.shares:
            raise HTTPException(422, "split_mode=custom nécessite la liste shares")
        if abs(sum(s.amount for s in body.shares) - body.amount) > 0.01:
            raise HTTPException(422, "La somme des parts ne correspond pas au montant")
        c.executemany("INSERT INTO recurring_shares (recurring_id, member_id, amount) VALUES (?, ?, ?)",
                      [(rid, s.member_id, s.amount) for s in body.shares])
    return rid


# ---------- due dates ----------

def create_due(today: date | None = None) -> int:
    """Creates every expense due up to today; returns how many."""
    limit = (today or date.today()).isoformat()
    conn = get_conn()
    created = 0
    try:
        ids = [r["id"] for r in conn.execute(
            "SELECT id FROM recurring WHERE active = 1 AND next_date <= ? ORDER BY next_date, id", (limit,))]
        for rid in ids:
            try:
                # The expenses and the new due date are saved together: no duplicates.
                conn.execute("BEGIN IMMEDIATE")
                created += _create_for(conn, rid, limit)
                conn.commit()
            except Exception as e:   # one broken rule must not stop the others
                conn.rollback()
                print(f"Recurring expense {rid} failed: {type(e).__name__}: {e}")
    finally:
        conn.close()
    return created


def _create_for(conn, rid: int, limit: str) -> int:
    rule = conn.execute("SELECT * FROM recurring WHERE id = ? AND active = 1", (rid,)).fetchone()
    if not rule:
        return 0
    shares = [ShareIn(**s) for s in _shares(conn, rid)] or None
    due, n = rule["next_date"], 0
    while due <= limit and n < MAX_CATCH_UP:
        insert_expense(conn, ExpenseIn(
            date=due, label=rule["label"], description=rule["description"], amount=rule["amount"],
            category_id=rule["category_id"], paid_by=rule["paid_by"], account_id=rule["account_id"],
            split_mode=rule["split_mode"], shares=shares), rid)
        due = following(date.fromisoformat(due), rule["frequency"], rule["anchor_day"]).isoformat()
        n += 1
    conn.execute("UPDATE recurring SET next_date = ? WHERE id = ?", (due, rid))
    return n


class Scheduler:
    def __init__(self):
        self._stop = threading.Event()

    def start(self) -> None:
        self._stop.clear()
        create_due()   # before the first page is served
        threading.Thread(target=self._run, name="recurring", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(CHECK_SECONDS):
            try:
                create_due()
            except Exception as e:
                print(f"Recurring expenses check failed: {type(e).__name__}: {e}")


# ---------- API ----------

router = APIRouter(prefix="/api/recurring")


@router.get("")
def list_recurring():
    with get_conn() as c:
        ids = [r["id"] for r in c.execute("SELECT id FROM recurring ORDER BY active DESC, next_date, label")]
        return [_full(c, i) for i in ids]


@router.post("")
def create_recurring(body: RecurringIn):
    """A date up to today is saved as an expense right away, and the rule starts
    at the first due date after today. A later date only starts the rule."""
    first = date.fromisoformat(_validate_date(body.date))
    with get_conn() as c:
        try:
            due = _after_today(first, body.frequency, first.day, include_today=False)
            rid = _save(c, body, due, first.day)
            expense = None
            if first <= date.today():
                expense = _expense_full(c, insert_expense(c, body, rid))
            c.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(422, "Membre, catégorie ou compte introuvable")
        return {"recurring": _full(c, rid), "expense": expense}


@router.put("/{rid}")
def update_recurring(rid: int, body: RecurringIn):
    """Changes the future expenses only."""
    due = date.fromisoformat(_validate_date(body.date))
    with get_conn() as c:
        current = _full(c, rid)
        if due <= date.today():
            raise HTTPException(422, "La prochaine échéance doit être après aujourd'hui")
        # Same date: keep the anchor (28 Feb may stand for the 31st)
        anchor = current["anchor_day"] if body.date == current["next_date"] else due.day
        try:
            _save(c, body, due, anchor, rid)
            c.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(422, "Membre, catégorie ou compte introuvable")
        return _full(c, rid)


@router.put("/{rid}/active")
def set_active(rid: int, body: ActiveIn):
    """Pause or resume. The dates that went by during a pause are skipped."""
    with get_conn() as c:
        rule = _full(c, rid)
        due = date.fromisoformat(rule["next_date"])
        if body.active and not rule["active"]:
            due = _after_today(due, rule["frequency"], rule["anchor_day"], include_today=True)
        c.execute("UPDATE recurring SET active = ?, next_date = ? WHERE id = ?",
                  (int(body.active), due.isoformat(), rid))
        c.commit()
    if body.active:
        create_due()
    with get_conn() as c:
        return _full(c, rid)


@router.delete("/{rid}")
def delete_recurring(rid: int):
    """The expenses already created are kept."""
    with get_conn() as c:
        c.execute("DELETE FROM recurring WHERE id = ?", (rid,))
        c.commit()
    return {"ok": True}
