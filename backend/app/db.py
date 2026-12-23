"""Connexion SQLite + schéma."""
import os
import sqlite3
from pathlib import Path

DB_PATH = os.environ.get("DB_PATH", str(Path(__file__).resolve().parent.parent / "data" / "sumptus.db"))


def get_conn() -> sqlite3.Connection:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    color TEXT DEFAULT '#4f8ef7'
);

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    owner_id INTEGER REFERENCES members(id) ON DELETE SET NULL,
    type TEXT NOT NULL DEFAULT 'joint'   -- joint | perso
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    icon TEXT DEFAULT '🛒',
    color TEXT DEFAULT '#4f8ef7',
    budget REAL                          -- budget mensuel, NULL = aucun
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    label TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    amount REAL NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    paid_by INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
    split_mode TEXT NOT NULL DEFAULT 'equal',  -- equal | custom
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Parts individuelles (split custom) : montant dû par chaque membre
CREATE TABLE IF NOT EXISTS expense_shares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    amount REAL NOT NULL,
    UNIQUE (expense_id, member_id)
);

-- Réglages globaux (clé-valeur)
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Dépenses récurrentes : modèle recopié dans expenses à chaque échéance
CREATE TABLE IF NOT EXISTS recurring (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    amount REAL NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    paid_by INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL,
    split_mode TEXT NOT NULL DEFAULT 'equal',
    frequency TEXT NOT NULL,             -- weekly | monthly | quarterly | yearly
    anchor_day INTEGER NOT NULL,         -- jour du mois voulu (31 = dernier jour)
    next_date TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS recurring_shares (
    recurring_id INTEGER NOT NULL REFERENCES recurring(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    amount REAL NOT NULL,
    PRIMARY KEY (recurring_id, member_id)
);

-- Connexions ouvertes (mot de passe facultatif) : hash du cookie seulement
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL
);
"""


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        # Migration : colonne description sur les DB existantes
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(expenses)").fetchall()]
        if "description" not in cols:
            conn.execute("ALTER TABLE expenses ADD COLUMN description TEXT NOT NULL DEFAULT ''")
        cat_cols = [r["name"] for r in conn.execute("PRAGMA table_info(categories)").fetchall()]
        if "budget" not in cat_cols:
            conn.execute("ALTER TABLE categories ADD COLUMN budget REAL")
        if "recurring_id" not in cols:
            conn.execute("ALTER TABLE expenses ADD COLUMN recurring_id INTEGER "
                         "REFERENCES recurring(id) ON DELETE SET NULL")
        conn.commit()
    finally:
        conn.close()
