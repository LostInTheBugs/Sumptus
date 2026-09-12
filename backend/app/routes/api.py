"""Routes API — membres, comptes, catégories, dépenses, balance, stats."""
import json
import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..db import get_conn

router = APIRouter(prefix="/api")


# ---------- Schémas ----------

class MemberIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str = "#4f8ef7"


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    owner_id: int | None = None
    type: str = "joint"


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    icon: str = "🛒"
    color: str = "#4f8ef7"


class ShareIn(BaseModel):
    member_id: int
    amount: float = Field(gt=0)


class DefaultShareIn(BaseModel):
    member_id: int
    percent: float = Field(gt=0)


class SettingsIn(BaseModel):
    default_split_mode: str = "equal"  # equal | custom
    default_shares: list[DefaultShareIn] = []
    dashboard_panels: list[str] = []  # ids ordonnés des panneaux du dashboard


class ExpenseIn(BaseModel):
    date: str
    label: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    amount: float = Field(gt=0)
    category_id: int | None = None
    paid_by: int
    account_id: int | None = None
    split_mode: str = "equal"
    shares: list[ShareIn] | None = None  # requis si split_mode == "custom"


def _member_row(r):
    return {"id": r["id"], "name": r["name"], "color": r["color"]}


def _account_row(r):
    return {"id": r["id"], "name": r["name"], "owner_id": r["owner_id"], "type": r["type"]}


def _category_row(r):
    return {"id": r["id"], "name": r["name"], "icon": r["icon"], "color": r["color"]}


def _validate_date(d: str) -> str:
    try:
        date.fromisoformat(d)
    except ValueError:
        raise HTTPException(422, "Date invalide (format YYYY-MM-DD)")
    return d


# ---------- Membres ----------

@router.get("/members")
def list_members():
    with get_conn() as c:
        rows = c.execute("SELECT * FROM members ORDER BY name").fetchall()
    return [_member_row(r) for r in rows]


@router.post("/members")
def create_member(body: MemberIn):
    with get_conn() as c:
        try:
            cur = c.execute("INSERT INTO members (name, color) VALUES (?, ?)", (body.name.strip(), body.color))
            c.commit()
            row = c.execute("SELECT * FROM members WHERE id = ?", (cur.lastrowid,)).fetchone()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Ce membre existe déjà")
    return _member_row(row)


@router.put("/members/{mid}")
def update_member(mid: int, body: MemberIn):
    with get_conn() as c:
        cur = c.execute("UPDATE members SET name = ?, color = ? WHERE id = ?",
                        (body.name.strip(), body.color, mid))
        c.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Membre introuvable")
        row = c.execute("SELECT * FROM members WHERE id = ?", (mid,)).fetchone()
    return _member_row(row)


@router.delete("/members/{mid}")
def delete_member(mid: int):
    with get_conn() as c:
        # Les dépenses payées par ce membre empêchent la suppression (RESTRICT)
        try:
            c.execute("DELETE FROM members WHERE id = ?", (mid,))
            c.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Impossible : ce membre a des dépenses ou parts liées")
    return {"ok": True}


# ---------- Comptes ----------

@router.get("/accounts")
def list_accounts():
    with get_conn() as c:
        rows = c.execute("SELECT * FROM accounts ORDER BY name").fetchall()
    return [_account_row(r) for r in rows]


@router.post("/accounts")
def create_account(body: AccountIn):
    with get_conn() as c:
        try:
            cur = c.execute("INSERT INTO accounts (name, owner_id, type) VALUES (?, ?, ?)",
                            (body.name.strip(), body.owner_id, body.type))
            c.commit()
            row = c.execute("SELECT * FROM accounts WHERE id = ?", (cur.lastrowid,)).fetchone()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Ce compte existe déjà")
    return _account_row(row)


@router.put("/accounts/{aid}")
def update_account(aid: int, body: AccountIn):
    with get_conn() as c:
        cur = c.execute("UPDATE accounts SET name = ?, owner_id = ?, type = ? WHERE id = ?",
                        (body.name.strip(), body.owner_id, body.type, aid))
        c.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Compte introuvable")
        row = c.execute("SELECT * FROM accounts WHERE id = ?", (aid,)).fetchone()
    return _account_row(row)


@router.delete("/accounts/{aid}")
def delete_account(aid: int):
    with get_conn() as c:
        try:
            c.execute("DELETE FROM accounts WHERE id = ?", (aid,))
            c.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Impossible : des dépenses utilisent ce compte")
    return {"ok": True}


# ---------- Catégories ----------

@router.get("/categories")
def list_categories():
    with get_conn() as c:
        rows = c.execute("SELECT * FROM categories ORDER BY name").fetchall()
    return [_category_row(r) for r in rows]


@router.post("/categories")
def create_category(body: CategoryIn):
    with get_conn() as c:
        try:
            cur = c.execute("INSERT INTO categories (name, icon, color) VALUES (?, ?, ?)",
                            (body.name.strip(), body.icon, body.color))
            c.commit()
            row = c.execute("SELECT * FROM categories WHERE id = ?", (cur.lastrowid,)).fetchone()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Cette catégorie existe déjà")
    return _category_row(row)


@router.put("/categories/{cid}")
def update_category(cid: int, body: CategoryIn):
    with get_conn() as c:
        cur = c.execute("UPDATE categories SET name = ?, icon = ?, color = ? WHERE id = ?",
                        (body.name.strip(), body.icon, body.color, cid))
        c.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Catégorie introuvable")
        row = c.execute("SELECT * FROM categories WHERE id = ?", (cid,)).fetchone()
    return _category_row(row)


@router.delete("/categories/{cid}")
def delete_category(cid: int):
    with get_conn() as c:
        try:
            c.execute("DELETE FROM categories WHERE id = ?", (cid,))
            c.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Impossible : des dépenses utilisent cette catégorie")
    return {"ok": True}


# ---------- Dépenses ----------

def _expense_full(c, eid: int):
    row = c.execute("""
        SELECT e.*, cat.name AS category_name, cat.icon AS category_icon,
               m.name AS paid_by_name, a.name AS account_name
        FROM expenses e
        LEFT JOIN categories cat ON cat.id = e.category_id
        LEFT JOIN members m ON m.id = e.paid_by
        LEFT JOIN accounts a ON a.id = e.account_id
        WHERE e.id = ?
    """, (eid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["category_name"] = row["category_name"]
    d["category_icon"] = row["category_icon"]
    d["paid_by_name"] = row["paid_by_name"]
    d["account_name"] = row["account_name"]
    shares = c.execute("SELECT member_id, amount FROM expense_shares WHERE expense_id = ?", (eid,)).fetchall()
    d["shares"] = [{"member_id": s["member_id"], "amount": s["amount"]} for s in shares]
    return d


@router.get("/expenses")
def list_expenses(month: str | None = None, category_id: int | None = None):
    """Filtre optionnel : ?month=YYYY-MM et/ou ?category_id=N"""
    where, params = [], []
    if month:
        try:
            datetime.strptime(month, "%Y-%m")
        except ValueError:
            raise HTTPException(422, "month invalide (format YYYY-MM)")
        where.append("substr(e.date,1,7) = ?")
        params.append(month)
    if category_id:
        where.append("e.category_id = ?")
        params.append(category_id)
    sql = """
        SELECT e.id FROM expenses e
        {where}
        ORDER BY e.date DESC, e.id DESC
    """.format(where="WHERE " + " AND ".join(where) if where else "")
    with get_conn() as c:
        ids = [r["id"] for r in c.execute(sql, params).fetchall()]
        return [_expense_full(c, i) for i in ids]


@router.post("/expenses")
def create_expense(body: ExpenseIn):
    _validate_date(body.date)
    with get_conn() as c:
        cur = c.execute("""
            INSERT INTO expenses (date, label, description, amount, category_id, paid_by, account_id, split_mode)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (body.date, body.label.strip(), body.description.strip(), body.amount, body.category_id,
              body.paid_by, body.account_id, body.split_mode))
        eid = cur.lastrowid
        if body.split_mode == "custom":
            if not body.shares:
                raise HTTPException(422, "split_mode=custom nécessite la liste shares")
            total = 0.0
            for s in body.shares:
                c.execute("INSERT INTO expense_shares (expense_id, member_id, amount) VALUES (?, ?, ?)",
                          (eid, s.member_id, s.amount))
                total += s.amount
            if abs(total - body.amount) > 0.01:
                raise HTTPException(422, "La somme des parts ne correspond pas au montant")
        else:
            # split égal entre tous les membres
            members = c.execute("SELECT id FROM members ORDER BY id").fetchall()
            if not members:
                raise HTTPException(422, "Créez d'abord au moins un membre")
            part = round(body.amount / len(members), 2)
            for m in members:
                c.execute("INSERT INTO expense_shares (expense_id, member_id, amount) VALUES (?, ?, ?)",
                          (eid, m["id"], part))
        c.commit()
        return _expense_full(c, eid)


@router.put("/expenses/{eid}")
def update_expense(eid: int, body: ExpenseIn):
    _validate_date(body.date)
    with get_conn() as c:
        cur = c.execute("""
            UPDATE expenses SET date=?, label=?, description=?, amount=?, category_id=?, paid_by=?, account_id=?, split_mode=?
            WHERE id=?
        """, (body.date, body.label.strip(), body.description.strip(), body.amount, body.category_id,
              body.paid_by, body.account_id, body.split_mode, eid))
        if cur.rowcount == 0:
            raise HTTPException(404, "Dépense introuvable")
        # remplace les parts (equal recalculé, custom repris tel quel)
        c.execute("DELETE FROM expense_shares WHERE expense_id = ?", (eid,))
        if body.split_mode == "custom":
            if not body.shares:
                raise HTTPException(422, "split_mode=custom nécessite la liste shares")
            total = 0.0
            for s in body.shares:
                c.execute("INSERT INTO expense_shares (expense_id, member_id, amount) VALUES (?, ?, ?)",
                          (eid, s.member_id, s.amount))
                total += s.amount
            if abs(total - body.amount) > 0.01:
                raise HTTPException(422, "La somme des parts ne correspond pas au montant")
        else:
            members = c.execute("SELECT id FROM members ORDER BY id").fetchall()
            if not members:
                raise HTTPException(422, "Créez d'abord au moins un membre")
            part = round(body.amount / len(members), 2)
            for m in members:
                c.execute("INSERT INTO expense_shares (expense_id, member_id, amount) VALUES (?, ?, ?)",
                          (eid, m["id"], part))
        c.commit()
        return _expense_full(c, eid)


@router.delete("/expenses/{eid}")
def delete_expense(eid: int):
    with get_conn() as c:
        c.execute("DELETE FROM expenses WHERE id = ?", (eid,))
        c.commit()
    return {"ok": True}


# ---------- Balance ----------

@router.get("/balance")
def balance():
    """Solde par membre : payé vs dû. Dettes nettes simplifiées."""
    with get_conn() as c:
        members = c.execute("SELECT * FROM members ORDER BY id").fetchall()
        if not members:
            return {"members": [], "debts": []}

        paid = {m["id"]: 0.0 for m in members}
        owed = {m["id"]: 0.0 for m in members}
        for r in c.execute("SELECT paid_by, amount FROM expenses").fetchall():
            paid[r["paid_by"]] += r["amount"]
        for r in c.execute("SELECT member_id, amount FROM expense_shares").fetchall():
            owed[r["member_id"]] += r["amount"]

        out = []
        for m in members:
            balance_val = round(paid[m["id"]] - owed[m["id"]], 2)
            out.append({"member_id": m["id"], "name": m["name"], "color": m["color"],
                        "paid": round(paid[m["id"]], 2), "owed": round(owed[m["id"]], 2),
                        "balance": balance_val})

        # Dettes nettes (greedy) : négatif doit à positif — copies, ne pas toucher aux soldes affichés
        creditors = [dict(o) for o in out if o["balance"] > 0.01]
        debtors = [dict(o) for o in out if o["balance"] < -0.01]
        debts = []
        i, j = 0, 0
        while i < len(debtors) and j < len(creditors):
            d, ccred = debtors[i], creditors[j]
            amount = round(min(-d["balance"], ccred["balance"]), 2)
            if amount >= 0.01:
                debts.append({"from_id": d["member_id"], "from_name": d["name"],
                              "to_id": ccred["member_id"], "to_name": ccred["name"],
                              "amount": amount})
            d["balance"] += amount
            ccred["balance"] -= amount
            if d["balance"] > -0.01:
                i += 1
            if ccred["balance"] < 0.01:
                j += 1
        return {"members": out, "debts": debts}


# ---------- Réglages globaux ----------

def _get_setting(c, key: str, default: str = "") -> str:
    row = c.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


VALID_DASH_PANELS = ["balance", "categories", "months", "labels"]


@router.get("/settings")
def get_settings():
    """Répartition par défaut + panneaux du dashboard (ids ordonnés)."""
    with get_conn() as c:
        mode = _get_setting(c, "default_split_mode", "equal")
        shares_raw = _get_setting(c, "default_shares", "[]")
        try:
            shares = json.loads(shares_raw)
        except json.JSONDecodeError:
            shares = []
        panels_raw = _get_setting(c, "dashboard_panels", "")
        try:
            panels = json.loads(panels_raw) if panels_raw else []
        except json.JSONDecodeError:
            panels = []
        if not panels:
            panels = list(VALID_DASH_PANELS)
    return {"default_split_mode": mode, "default_shares": shares, "dashboard_panels": panels}


@router.put("/settings")
def update_settings(body: SettingsIn):
    if body.default_split_mode not in ("equal", "custom"):
        raise HTTPException(422, "default_split_mode doit être equal ou custom")
    shares = []
    if body.default_split_mode == "custom":
        if not body.default_shares:
            raise HTTPException(422, "default_split_mode=custom nécessite default_shares")
        total = sum(s.percent for s in body.default_shares)
        if abs(total - 100.0) > 0.01:
            raise HTTPException(422, f"La somme des pourcentages doit faire 100 (actuel : {total})")
        shares = [{"member_id": s.member_id, "percent": s.percent} for s in body.default_shares]
    # validation des panneaux du dashboard
    seen = set()
    for p in body.dashboard_panels:
        if p not in VALID_DASH_PANELS:
            raise HTTPException(422, f"Panneau de dashboard inconnu : {p}")
        if p in seen:
            raise HTTPException(422, "Panneau de dashboard en double")
        seen.add(p)
    with get_conn() as c:
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                  ("default_split_mode", body.default_split_mode))
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                  ("default_shares", json.dumps(shares)))
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                  ("dashboard_panels", json.dumps(body.dashboard_panels)))
        c.commit()
    return {"default_split_mode": body.default_split_mode, "default_shares": shares,
            "dashboard_panels": body.dashboard_panels}


# ---------- Liaisons libellé → catégorie ----------

class LabelCategoriesIn(BaseModel):
    mapping: dict[str, int] = {}


@router.get("/label-categories")
def get_label_categories():
    """Liaisons libellé → catégorie (catégorie présélectionnée quand on saisit ce libellé)."""
    with get_conn() as c:
        raw = _get_setting(c, "label_categories", "{}")
    try:
        mapping = json.loads(raw)
        if not isinstance(mapping, dict):
            mapping = {}
    except json.JSONDecodeError:
        mapping = {}
    out: dict[str, int] = {}
    for k, v in mapping.items():
        try:
            out[str(k)] = int(v)
        except (TypeError, ValueError):
            continue
    return {"mapping": out}


@router.put("/label-categories")
def update_label_categories(body: LabelCategoriesIn):
    clean: dict[str, int] = {}
    for label, cid in body.mapping.items():
        label = str(label).strip()
        if not label or len(label) > 200:
            continue  # même limite que le champ libellé des dépenses
        clean[label] = int(cid)
    with get_conn() as c:
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                  ("label_categories", json.dumps(clean, ensure_ascii=False)))
        c.commit()
    return {"mapping": clean}


# ---------- Stats ----------

@router.get("/stats/analytics")
def stats_analytics():
    """Données pour les graphiques : par année, par catégorie, catégorie×année, mensuel."""
    with get_conn() as c:
        years = c.execute("""
            SELECT substr(date,1,4) AS year, SUM(amount) AS total, COUNT(*) AS n
            FROM expenses GROUP BY year ORDER BY year
        """).fetchall()

        cat_year = c.execute("""
            SELECT substr(e.date,1,4) AS year, e.category_id AS cid,
                   COALESCE(c.name,'Autres') AS name, COALESCE(c.icon,'🧾') AS icon,
                   COALESCE(c.color,'#95a5a6') AS color, SUM(e.amount) AS total
            FROM expenses e LEFT JOIN categories c ON c.id = e.category_id
            GROUP BY year, e.category_id ORDER BY year
        """).fetchall()

        monthly = c.execute("""
            SELECT substr(date,1,7) AS month, SUM(amount) AS total
            FROM expenses GROUP BY month ORDER BY month
        """).fetchall()

        cats = c.execute("""
            SELECT e.category_id AS cid, COALESCE(c.name,'Autres') AS name,
                   COALESCE(c.icon,'🧾') AS icon, COALESCE(c.color,'#95a5a6') AS color,
                   SUM(e.amount) AS total, COUNT(*) AS n
            FROM expenses e LEFT JOIN categories c ON c.id = e.category_id
            GROUP BY e.category_id ORDER BY total DESC
        """).fetchall()

    return {
        "by_year": [dict(r) for r in years],
        "by_category": [dict(r) for r in cats],
        "by_category_year": [dict(r) for r in cat_year],
        "by_month": [dict(r) for r in monthly],
    }


@router.get("/stats/labels")
def stats_labels():
    """Dépenses par libellé : total global + ventilation par année."""
    with get_conn() as c:
        rows = c.execute("""
            SELECT e.label, substr(e.date,1,4) AS year, SUM(e.amount) AS total, COUNT(*) AS n
            FROM expenses e GROUP BY e.label, year
        """).fetchall()
    by_label: dict[str, dict] = {}
    for r in rows:
        d = by_label.setdefault(r["label"], {"label": r["label"], "total": 0.0, "count": 0, "years": {}})
        d["total"] += r["total"]
        d["count"] += r["n"]
        d["years"][r["year"]] = round(r["total"], 2)
    out = sorted(by_label.values(), key=lambda x: -x["total"])
    for d in out:
        d["total"] = round(d["total"], 2)
    return out


@router.get("/stats")
def stats(month: str | None = None):
    """Totaux + répartition par catégorie + par mois. ?month=YYYY-MM filtre la vue détail."""
    with get_conn() as c:
        totals = c.execute("SELECT COALESCE(SUM(amount),0) AS t FROM expenses").fetchone()["t"]
        count = c.execute("SELECT COUNT(*) AS n FROM expenses").fetchone()["n"]

        by_cat = c.execute("""
            SELECT cat.id, cat.name, cat.icon, cat.color, SUM(e.amount) AS total
            FROM expenses e JOIN categories cat ON cat.id = e.category_id
            GROUP BY cat.id ORDER BY total DESC
        """).fetchall()

        by_month = c.execute("""
            SELECT substr(date,1,7) AS month, SUM(amount) AS total, COUNT(*) AS n
            FROM expenses GROUP BY month ORDER BY month
        """).fetchall()

        detail = None
        if month:
            try:
                datetime.strptime(month, "%Y-%m")
            except ValueError:
                raise HTTPException(422, "month invalide")
            detail = {
                "total": c.execute("SELECT COALESCE(SUM(amount),0) AS t FROM expenses WHERE substr(date,1,7)=?",
                                   (month,)).fetchone()["t"],
                "by_category": [dict(r) for r in c.execute("""
                    SELECT cat.name, cat.icon, cat.color, SUM(e.amount) AS total
                    FROM expenses e JOIN categories cat ON cat.id = e.category_id
                    WHERE substr(e.date,1,7)=? GROUP BY cat.id ORDER BY total DESC
                """, (month,)).fetchall()],
                "by_member": [dict(r) for r in c.execute("""
                    SELECT m.name, m.color, SUM(e.amount) AS total
                    FROM expenses e JOIN members m ON m.id = e.paid_by
                    WHERE substr(e.date,1,7)=? GROUP BY m.id ORDER BY total DESC
                """, (month,)).fetchall()],
            }

        return {
            "totals": {"total": round(totals, 2), "count": count},
            "by_category": [dict(r) for r in by_cat],
            "by_month": [dict(r) for r in by_month],
            "detail": detail,
        }
