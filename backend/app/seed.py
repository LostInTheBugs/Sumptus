"""Sumptus demo dataset — inserted on first boot when SEED_DEMO=1.

Fictional two-person household with ~24 months of expenses, a joint account
plus one personal account per member, 12 categories and label-to-category
links. Deterministic (fixed RNG seed): every reset recreates the same story,
with the current month running up to today. Never touches a non-empty
database — safe to leave enabled on the public demo instance.
"""
from __future__ import annotations

import calendar
import random
from datetime import date

MEMBERS = [("Camille", "#ef5b6d"), ("Alex", "#4f8ef7")]

ACCOUNTS = [
    ("Compte joint", None, "joint"),
    ("Compte de Camille", "Camille", "perso"),
    ("Compte d'Alex", "Alex", "perso"),
]

CATEGORIES = [
    ("Courses", "🛒", "#35c07a"),
    ("Maison", "🏠", "#a55eea"),
    ("Énergie", "⚡", "#f7b731"),
    ("Abonnements", "📶", "#4f8ef7"),
    ("Transport", "🚗", "#45aaf2"),
    ("Enfants", "🧸", "#fd79a8"),
    ("Resto & sorties", "🍽️", "#ef5b6d"),
    ("Santé", "💊", "#20bf6b"),
    ("Loisirs", "🎬", "#fd9644"),
    ("Vacances", "✈️", "#00b894"),
    ("Cadeaux", "🎁", "#e84393"),
    ("Divers", "🧾", "#95a5a6"),
]

# monthly budgets (dashboard panel)
BUDGETS = {"Courses": 450.0, "Transport": 180.0, "Resto & sorties": 120.0, "Loisirs": 80.0}

# label -> parts (fraction of the amount owed by each member)
CUSTOM_SPLITS = {
    "Essence (voiture de Camille)": {"Camille": 0.70, "Alex": 0.30},
    "Cadeau belle-mère": {"Camille": 1.00},
    "Abonnement foot Alex": {"Alex": 1.00},
    "Week-end thalasso": {"Camille": 0.60, "Alex": 0.40},
}

# (day, label, category, amount, jitter, payer|"rand", account)
RECURRING = [
    (2, "Loyer", "Maison", 1150.0, 0.0, "alt", "Compte joint"),
    (3, "Électricité EDF", "Énergie", 96.0, 0.18, "rand", "Compte joint"),
    (5, "Internet Orange", "Abonnements", 39.99, 0.0, "rand", "Compte joint"),
    (5, "Téléphone Free", "Abonnements", 19.99, 0.0, "rand", "Compte joint"),
    (6, "Mutuelle santé", "Santé", 74.50, 0.0, "Camille", "Compte joint"),
    (7, "Assurance habitation", "Maison", 24.90, 0.0, "Alex", "Compte joint"),
    (8, "Assurance auto", "Transport", 62.30, 0.0, "Alex", "Compte joint"),
    (10, "Netflix", "Abonnements", 13.49, 0.0, "rand", "Compte joint"),
    (12, "Spotify Famille", "Abonnements", 16.99, 0.0, "rand", "Compte joint"),
    (15, "Cours de judo", "Enfants", 42.0, 0.0, "Camille", "Compte joint"),
    (20, "Cantine scolaire", "Enfants", 78.0, 0.06, "Alex", "Compte joint"),  # school months only
    (25, "Abonnement foot Alex", "Loisirs", 32.0, 0.0, "Alex", "Compte d'Alex"),
]

GROCERIES = [
    ("Courses Leclerc", 96.0, 0.12, 0.34),
    ("Courses Lidl", 52.0, 0.12, 0.27),
    ("Marché", 34.0, 0.15, 0.22),
    ("Biocoop", 41.0, 0.12, 0.17),
]

# (label, category, frequency, max_count, amount, jitter, payer|"rand", account, description)
OCCASIONAL = [
    ("Restaurant", "Resto & sorties", 0.75, 2, 62.0, 0.35, "rand", "Compte joint", ""),
    ("Pizza à emporter", "Resto & sorties", 0.35, 1, 26.0, 0.20, "rand", "Compte joint", ""),
    ("Cinéma", "Loisirs", 0.35, 1, 21.0, 0.25, "rand", "Compte joint", ""),
    ("Pharmacie", "Santé", 0.80, 2, 24.0, 0.60, "rand", "Compte joint", ""),
    ("Essence (voiture de Camille)", "Transport", 0.60, 2, 58.0, 0.20, "Camille", "Compte joint", ""),
    ("SNCF", "Transport", 0.30, 1, 46.0, 0.40, "rand", "Compte joint", ""),
    ("Amazon", "Divers", 0.80, 2, 47.0, 0.55, "rand", "Compte joint", ""),
    ("Vêtements enfants", "Enfants", 0.45, 1, 58.0, 0.30, "Camille", "Compte joint", ""),
    ("Librairie", "Loisirs", 0.30, 1, 26.0, 0.30, "Alex", "Compte joint", ""),
    ("IKEA", "Maison", 0.18, 1, 84.0, 0.45, "rand", "Compte joint", ""),
    ("Castorama", "Maison", 0.30, 1, 52.0, 0.50, "rand", "Compte joint", ""),
    ("Coiffeur", "Divers", 0.50, 2, 30.0, 0.20, "rand", "Compte joint", ""),
    ("Cadeau anniversaire", "Cadeaux", 0.30, 1, 38.0, 0.35, "rand", "Compte joint", ""),
    ("Fleurs", "Cadeaux", 0.25, 1, 22.0, 0.30, "rand", "Compte joint", ""),
    ("Cadeau belle-mère", "Cadeaux", 0.10, 1, 55.0, 0.20, "Camille", "Compte de Camille", ""),
]


def _months(start_y: int, start_m: int, end_y: int, end_m: int):
    y, m = start_y, start_m
    while (y, m) <= (end_y, end_m):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def seed_demo(conn) -> dict:
    """Insert the fictional household. No-op (returns seeded=False) if the
    database already contains members or expenses."""
    if conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]:
        return {"seeded": False, "reason": "members exist"}
    if conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]:
        return {"seeded": False, "reason": "expenses exist"}

    today = date.today()
    rnd = random.Random(20260912)

    member_ids: dict[str, int] = {}
    for name, color in MEMBERS:
        cur = conn.execute("INSERT INTO members (name, color) VALUES (?, ?)", (name, color))
        member_ids[name] = cur.lastrowid

    account_ids: dict[str, int] = {}
    for name, owner, atype in ACCOUNTS:
        cur = conn.execute(
            "INSERT INTO accounts (name, owner_id, type) VALUES (?, ?, ?)",
            (name, member_ids.get(owner) if owner else None, atype),
        )
        account_ids[name] = cur.lastrowid

    category_ids: dict[str, int] = {}
    for name, icon, color in CATEGORIES:
        cur = conn.execute(
            "INSERT INTO categories (name, icon, color) VALUES (?, ?, ?)", (name, icon, color)
        )
        category_ids[name] = cur.lastrowid
    for name, budget in BUDGETS.items():
        conn.execute("UPDATE categories SET budget = ? WHERE id = ?", (budget, category_ids[name]))

    balance = {name: 0.0 for name, _ in MEMBERS}

    def payer_of(spec: str) -> str:
        """Pick who fronts the money for the next expense.

        "rand" pays like a household that settles as it goes: when one
        member is clearly behind, they pay the next bills — the demo then
        ends on a small, believable settlement instead of a huge debt."""
        if spec != "rand":
            return spec
        diff = balance["Camille"] - balance["Alex"]
        if abs(diff) < 300.0:
            return rnd.choice(["Camille", "Alex"])
        return "Camille" if diff < 0 else "Alex"

    def insert_expense(d: date, label: str, cat: str, amount: float, payer: str,
                       account: str, description: str = "") -> None:
        amount = round(amount, 2)
        custom = label in CUSTOM_SPLITS
        cur = conn.execute(
            """INSERT INTO expenses (date, label, description, amount, category_id,
                                     paid_by, account_id, split_mode)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (d.isoformat(), label, description, amount, category_ids[cat],
             member_ids[payer], account_ids[account], "custom" if custom else "equal"),
        )
        eid = cur.lastrowid
        balance[payer] += amount
        if custom:
            parts = CUSTOM_SPLITS[label]
            first = round(amount * parts.get("Camille", 0.0), 2)
            second = round(amount - first, 2)
            balance["Camille"] -= first
            balance["Alex"] -= second
            for mname, share in (("Camille", first), ("Alex", second)):
                if share > 0.001:
                    conn.execute(
                        "INSERT INTO expense_shares (expense_id, member_id, amount) VALUES (?, ?, ?)",
                        (eid, member_ids[mname], share),
                    )
        else:
            half = round(amount / 2, 2)
            for mname in ("Camille", "Alex"):
                balance[mname] -= half
                conn.execute(
                    "INSERT INTO expense_shares (expense_id, member_id, amount) VALUES (?, ?, ?)",
                    (eid, member_ids[mname], half),
                )

    start_y, start_m = (today.year, today.month - 23) if today.month > 23 else (today.year - 2, today.month + 1)
    # normalize (month arithmetic)
    y_off, m_off = divmod(start_m - 1, 12)
    start_y, start_m = start_y + y_off, m_off + 1

    n_expenses = 0
    for yr, mo in _months(start_y, start_m, today.year, today.month):
        dim = calendar.monthrange(yr, mo)[1]
        cap = min(dim, today.day) if (yr, mo) == (today.year, today.month) else dim

        def day(pref: int) -> int:
            return min(pref, cap)

        # --- récurrents ---
        school = mo in (9, 10, 11, 12, 1, 2, 3, 4, 5, 6)
        for pref_d, label, cat, base, jitter, pspec, account in RECURRING:
            if label == "Cantine scolaire" and not school:
                continue
            amount = base * (1 + rnd.uniform(-jitter, jitter)) if jitter else base
            if pspec == "alt":
                payer = "Camille" if (yr + mo) % 2 == 0 else "Alex"
            else:
                payer = payer_of(pspec)
            insert_expense(date(yr, mo, day(pref_d)), label, cat, amount, payer, account)
            n_expenses += 1

        # --- courses (5-7 par mois) ---
        for _ in range(rnd.randint(5, 7)):
            label, base, jitter, _w = rnd.choices(GROCERIES, weights=[g[3] for g in GROCERIES])[0]
            insert_expense(date(yr, mo, rnd.randint(1, cap)), label, "Courses",
                           base * (1 + rnd.uniform(-jitter, jitter)), payer_of("rand"), "Compte joint")
            n_expenses += 1
        for _ in range(rnd.randint(1, 2)):
            insert_expense(date(yr, mo, rnd.randint(1, cap)), "Boulangerie", "Courses",
                           7.5 * (1 + rnd.uniform(-0.4, 0.4)), payer_of("rand"), "Compte joint")
            n_expenses += 1

        # --- occasionnels ---
        for label, cat, freq, maxc, base, jitter, pspec, account, desc in OCCASIONAL:
            count = rnd.randint(1, maxc) if rnd.random() < freq else 0
            for _ in range(count):
                insert_expense(date(yr, mo, rnd.randint(1, cap)), label, cat,
                               base * (1 + rnd.uniform(-jitter, jitter)),
                               payer_of(pspec), account, desc)
                n_expenses += 1

        # --- saisonniers ---
        if mo == 8:  # pré-rentrée
            insert_expense(date(yr, mo, day(25)), "Fournitures scolaires", "Enfants",
                           65.0 * (1 + rnd.uniform(-0.2, 0.2)), "Camille", "Compte joint")
            n_expenses += 1
        if mo == 9:
            insert_expense(date(yr, mo, day(10)), "Inscription club sport", "Enfants",
                           95.0, "Alex", "Compte joint")
            n_expenses += 1
        if mo == 12:
            for pref_d, amt in ((5, 150.0), (12, 120.0), (19, 95.0)):
                insert_expense(date(yr, mo, day(pref_d)), "Cadeaux de Noël", "Cadeaux",
                               amt * (1 + rnd.uniform(-0.15, 0.15)), payer_of("rand"),
                               "Compte joint", "liste commune")
                n_expenses += 1
            insert_expense(date(yr, mo, day(8)), "Sapin & déco", "Maison", 42.0,
                           "Camille", "Compte joint")
            n_expenses += 1
        if mo == 2:
            insert_expense(date(yr, mo, day(14)), "Location ski", "Vacances", 640.0,
                           "Alex", "Compte joint", "semaine de février — appartement")
            n_expenses += 1
            insert_expense(date(yr, mo, day(15)), "Forfaits ski", "Vacances", 265.0,
                           "Alex", "Compte joint")
            n_expenses += 1
            insert_expense(date(yr, mo, day(14)), "Trajet station", "Vacances", 115.0,
                           "Camille", "Compte joint")
            n_expenses += 1
        if mo == 5:
            insert_expense(date(yr, mo, day(17)), "Week-end thalasso", "Vacances", 380.0,
                           "Camille", "Compte joint", "deux nuits")
            n_expenses += 1
        if mo == 4 or mo == 6:
            insert_expense(date(yr, mo, day(22)), "Entretien jardinier", "Maison", 85.0,
                           "Alex", "Compte joint")
            n_expenses += 1
        if mo == 7:
            insert_expense(date(yr, mo, day(8)), "Location vacances", "Vacances",
                           915.0 * (1 + rnd.uniform(-0.08, 0.08)), "Camille", "Compte joint",
                           "deux semaines en famille")
            n_expenses += 1
            insert_expense(date(yr, mo, day(8)), "Trajet vacances", "Vacances", 138.0,
                           "Alex", "Compte joint")
            n_expenses += 1
        if mo == 8:
            for pref_d in (10, 20):
                insert_expense(date(yr, mo, day(pref_d)), "Restaurant (vacances)", "Resto & sorties",
                               78.0 * (1 + rnd.uniform(-0.25, 0.25)), payer_of("rand"), "Compte joint")
                n_expenses += 1
            insert_expense(date(yr, mo, day(14)), "Musée & activités", "Loisirs", 54.0,
                           "Camille", "Compte joint")
            n_expenses += 1

    # --- liaisons libellé → catégorie (déduites de l'historique) ---
    rows = conn.execute(
        """SELECT e.label, c.id AS cid FROM expenses e
           JOIN categories c ON c.id = e.category_id GROUP BY e.label"""
    ).fetchall()
    mapping = {r["label"]: r["cid"] for r in rows}
    import json as _json
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                 ("label_categories", _json.dumps(mapping, ensure_ascii=False)))
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                 ("default_split_mode", "equal"))

    return {"seeded": True, "members": len(MEMBERS), "accounts": len(ACCOUNTS),
            "categories": len(CATEGORIES), "expenses": n_expenses,
            "label_links": len(mapping)}
