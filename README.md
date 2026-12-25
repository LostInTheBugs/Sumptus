# Sumptus

![Sumptus logo](backend/app/static/brand/sumptus-lockup.png)

**Sumptus — Data Sovereignty.** Self-hosted household expense tracking: who paid
what, who owes whom, and where the money goes — by category, by month, by label.
Built for a family or a shared flat; everything stays on your own machine.

## Live demo

A public instance with **fictional data** (a two-person household with ~2 years
of expenses) is hosted for review:

**https://sumptus.cloudfr.net**

- No account needed: browse, add and edit freely.
- The demo is reset every night — nothing you type there is kept, and no real
  data is ever connected to it.

## Features

- **Expenses** — date, label, description, amount, category, paid by, paid-from account
- **Recurring expenses** — weekly, monthly, quarterly or yearly; created on their due date, can be paused
- **Monthly budgets** — optional, per category, followed on the dashboard month by month
- **French, English, German and Luxembourgish** — follows the browser language, can be changed for each device in Settings
- **Label combobox** — browse or type-to-filter your own label history (accent-insensitive),
  and label → category links that preselect the category as you type
- **Splitting** — equal split, custom percentage default, or a custom amount per member (validated)
- **Balance** — paid vs owed per member, with a simplified "who owes whom" settlement
- **Details** — per-category, per-month and per-label breakdowns (label totals by year)
- **Charts** — yearly totals, category donut, monthly trend, category × year stacked bars (Chart.js, bundled)
- **List tools** — sort on every column, per-column filters (category, payer, amount range, date range)
- **Discreet mode** — hides every amount (keeps the charts readable)
- **Settings** — members, accounts (joint / personal), categories; inline editing
- **SQLite** — zero external dependencies
- **Demo dataset** — `SEED_DEMO=1` inserts the fictional household on first boot (empty database only)
- **Backup** — full JSON export / restore from the Settings page (all-or-nothing import; the desktop build saves through a native dialog), plus a CSV export of the expense list
- **Household password** — optional, one for the whole household (Settings page)
- **Updates** — hourly check of the GitHub releases (configurable, can be turned off), window listing
  everything that changed since your version, one-click or automatic install on Docker
- **Desktop builds (Windows / macOS)** — standalone packages (`Sumptus-Windows.zip`, `Sumptus-macOS.zip`, attached to each release):
  no Python, no Docker, data next to the app

## Stack

- Backend: Python FastAPI + SQLite (stdlib, no ORM)
- Frontend: vanilla JS + Chart.js (single page, bundled)
- Deploy: Docker — private LAN compose + Traefik demo compose

## Install (dev)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8020
```

## Install (Docker)

Private LAN (no reverse proxy, never exposed to the internet):

```bash
cp .env.example .env   # adjust PORT / SEED_DEMO if needed
docker compose -f docker-compose.lan.yml up -d --build
# open http://localhost:8020
```

Public demo (Traefik + Let's Encrypt; create the DNS record first):

```bash
echo "DOMAIN=your-domain.example.com" >> .env
docker compose up -d --build
```

## Household password

Off by default. Set one in **Settings → Password**, and Sumptus asks for it
on every device, then remembers the device for 30 days. Changing it signs the
other devices out.

Forgotten password: remove it from the server, your data is not affected.

```bash
docker compose -f docker-compose.lan.yml exec sumptus python -m app.auth reset
```

The password protects the page, not the files: whoever can read `data/` or a
backup can read the expenses. Without HTTPS it also travels in clear on your
network, so put a reverse proxy with HTTPS in front before exposing Sumptus to
the Internet.

The desktop application does not offer it (it only listens to its own
computer), nor does the public demo (`PASSWORD_PROTECTION=0`).

## Updates

Sumptus asks GitHub every hour whether a new release exists and shows a badge
when there is one. Nothing about your household is sent. The schedule, and the
check itself, can be changed in **Settings → Updates**.

On Docker, installing from the page needs a small script on the host, because
the container has no access to Docker. Add it once to **root's** crontab:

```bash
sudo crontab -e
# add this line, with the path of your clone:
* * * * * /path/to/Sumptus/scripts/update.sh >> /var/log/sumptus-update.log 2>&1
```

It needs a git clone without local changes. For each update it saves the
database in `data/update/` (last 3 kept), moves the clone to the release tag,
rebuilds the container, and goes back to the previous version if the new one
does not start. It uses `docker-compose.lan.yml`; set `COMPOSE_FILE` in the
crontab line to use another file.

Without the script, update by hand:
`git pull && docker compose -f docker-compose.lan.yml up -d --build`.

Without a household password, anyone who can open the page can start an update
to the latest official release. Set `UPDATE_CHECK=0` to disable the feature (the
public demo compose does).

On desktop, the window gives the download link of the new version: close
Sumptus, unzip it, and move your `data` folder next to the new application.

## Desktop builds (Windows / macOS)

Each release ships standalone desktop packages:

- `Sumptus-Windows.zip`: unzip anywhere (avoid `Program Files`),
  double-click `Sumptus.exe` — the app opens in its own window.
- `Sumptus-macOS.zip`: unzip anywhere, double-click `Sumptus.app`
  (first launch: right-click → Open, unsigned build).

In both cases data lives in the `data/` folder next to the app (on macOS
it falls back to `~/Library/Application Support/Sumptus` if that folder is
read-only, e.g. launched from a mounted image); backup = copy that folder.
Each zip includes user guides in **French, English, German and
Luxembourgish**.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `PORT` | `8020` | HTTP port |
| `DB_PATH` | `/data/sumptus.db` | SQLite database file (container: `/data`) |
| `SEED_DEMO` | `0` | `1` = insert the fictional demo dataset on first boot (empty database only) |
| `PASSWORD_PROTECTION` | `1` | `0` = ignore the household password and hide its setting (demo compose: `0`) |
| `UPDATE_CHECK` | `1` | `0` = never contact GitHub, feature hidden (demo compose: `0`) |
| `UPDATE_INTERVAL` | `3600` | Seconds between two checks (900 to 604800), until changed in the Settings page |

## API endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Liveness + app name + version |
| GET | `/api/version` | Current version |
| GET/POST | `/api/members` | List / create members |
| PUT/DELETE | `/api/members/{id}` | Edit / delete member (delete blocked if expenses exist) |
| GET/POST | `/api/accounts` | List / create accounts (joint or personal) |
| PUT/DELETE | `/api/accounts/{id}` | Edit / delete account |
| GET/POST | `/api/categories` | List / create categories |
| PUT/DELETE | `/api/categories/{id}` | Edit / delete category |
| GET | `/api/expenses?month=YYYY-MM&category_id=N` | List expenses (filtered) |
| POST | `/api/expenses` | Create expense (equal or custom split) |
| PUT/DELETE | `/api/expenses/{id}` | Edit / delete expense |
| GET/POST | `/api/recurring` | List / create recurring expenses |
| PUT/DELETE | `/api/recurring/{id}` | Edit (future expenses only) / stop |
| PUT | `/api/recurring/{id}/active` | Pause or resume |
| GET | `/api/balance` | Balances + net debts |
| GET | `/api/stats?month=YYYY-MM` | Totals, per category, per month |
| GET | `/api/stats/analytics` | Chart datasets (year / category / month) |
| GET | `/api/stats/labels` | Per-label totals and per-year breakdown |
| GET/PUT | `/api/settings` | Default split + dashboard panels |
| GET/PUT | `/api/label-categories` | Label → category links |
| GET | `/api/auth` | Is a password set, is this device signed in |
| POST | `/api/auth/login`, `/api/auth/logout` | Open / close a session (cookie) |
| PUT | `/api/auth/password` | Set, change or remove the password |
| GET | `/api/update` | Installed / latest version, changelog between the two, settings |
| POST | `/api/update/check` | Check GitHub now |
| PUT | `/api/update/settings` | Check on/off, interval, automatic install |
| POST | `/api/update/install` | Ask the host script to install the latest release (Docker) |
| GET | `/api/export` | Full JSON backup (members, accounts, categories, recurring rules, expenses + shares, settings) |
| POST | `/api/import` | Restore a JSON backup (replaces all data, all-or-nothing) |
| GET | `/api/export/csv` | Expense list as CSV (Excel-friendly) |

## Project structure

```
backend/
├── app/
│   ├── main.py          # FastAPI app (health/version endpoints, startup seed)
│   ├── db.py            # SQLite schema + connection
│   ├── seed.py          # fictional demo household (SEED_DEMO=1)
│   ├── routes/api.py    # API routes
│   ├── auth.py          # optional household password
│   ├── recurring.py     # recurring expenses
│   ├── updates.py       # update client (GitHub releases)
│   └── static/          # frontend (single page) + brand assets
└── tests/               # pytest suite
scripts/update.sh        # host side of the update button (Docker)
desktop/                 # Desktop packages (PyInstaller: Windows + macOS)
```

## License

MIT — see [LICENSE](LICENSE).
