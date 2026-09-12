# Dépenses du foyer (DepensesMaison)

Small self-hosted web app to track household expenses: who paid what, the balance between members (who owes whom), and where the money goes (categories, monthly totals).

## Features

- **Expenses** — date, label, amount, category, paid by (member), split equal or custom
- **Label combobox** — in the add/edit forms, browse or type-to-filter existing labels (accent-insensitive); label → category links (managed in settings, with one-click fill from history) preselect the category
- **Balance** — per-member paid vs owed, net debt settlement (who owes whom, how much)
- **Stats** — totals, per-category breakdown, per-month chart
- **Default split** — configure the default repartition (equal or custom percentages) in settings, overridable per expense
- **Filtering** — by month and category
- **SQLite** — zero external dependencies, data stays on your LAN

## Install (dev)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8020
```

## Install (Docker)

```bash
cp .env.example .env   # adjust PORT if needed
docker compose up -d --build
# open http://localhost:8020
```

## Configuration

| Variable | Default | Description |
|---|---|---|
| `PORT` | `8020` | HTTP port |
| `DB_PATH` | `/data/depenses.db` | SQLite database file (container: `/data`) |

## API endpoints

| Method | Path | Description |
|---|---|---|
| GET/POST | `/api/members` | List / create members |
| DELETE | `/api/members/{id}` | Delete member (blocked if expenses exist) |
| GET/POST | `/api/accounts` | List / create accounts (joint or personal) |
| DELETE | `/api/accounts/{id}` | Delete account |
| GET/POST | `/api/categories` | List / create categories |
| DELETE | `/api/categories/{id}` | Delete category |
| GET | `/api/expenses?month=YYYY-MM&category_id=N` | List expenses (filtered) |
| POST | `/api/expenses` | Create expense (equal or custom split) |
| DELETE | `/api/expenses/{id}` | Delete expense |
| GET | `/api/balance` | Balances + net debts |
| GET | `/api/stats?month=YYYY-MM` | Totals, per category, per month |
| GET/PUT | `/api/label-categories` | Label → category links (default category when a label is picked) |

## Project structure

```
backend/
├── app/
│   ├── main.py          # FastAPI app
│   ├── db.py            # SQLite schema + connection
│   ├── routes/api.py    # API routes
│   └── static/          # Frontend (single page)
└── tests/               # pytest suite
```

## License

MIT — see [LICENSE](LICENSE).
