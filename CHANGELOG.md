# Changelog

All notable changes to Sumptus are documented in this file.

## [2026.12.006] — 2026-12-25

### Added

- **German and Luxembourgish interface**, next to French and English. The
  language still follows the browser and can be changed in the settings.

### Changed

- Percentages in Details use the decimal separator of the language.

### Fixed

- On a phone, the expense list scrolls inside its own frame: the whole page no
  longer moves sideways.

## [2026.12.005] — 2026-12-25

### Added

- **English interface**, next to French. Sumptus follows the language of the
  browser, and Settings → "Langue" / "Language" changes it for one device.
  Amounts, dates, error messages and the CSV export follow it too. Your own
  categories and labels are never translated.

### Changed

- Every chart now writes its amounts in the same way (`1 234,50 €`).

## [2026.12.004] — 2026-12-23

### Added

- **Monthly budgets per category**: set one in Settings → "Catégories", and the
  dashboard shows what was spent, what is left and what went over, month by
  month. Categories without a budget are not listed.
- JSON backups include the budgets, and the demo data comes with a few.

## [2026.12.003] — 2026-12-22

### Added

- **Recurring expenses**: choose a repetition (week, month, 3 months, year)
  when adding an expense, and Sumptus creates the next ones on their due date.
  If it was stopped, it catches up when it starts again.
- The Expenses page lists them, with buttons to pause, edit or stop each one.
  Expenses created this way carry a 🔁.
- JSON backups include the recurring expenses.

### Fixed

- Editing an expense no longer clears the account it was paid from.

## [2026.12.002] — 2026-12-22

### Added

- **Optional household password** (Settings → "Mot de passe"): once set, every
  device has to sign in, and stays signed in for 30 days. Changing the
  password signs the other devices out. Off by default.
- Forgotten password: `python -m app.auth reset` on the server.
- `PASSWORD_PROTECTION=0` turns the feature off (used by the public demo).

### Changed

- The Windows and macOS packages are attached to each release automatically.

## [2026.12.001] — 2026-12-22

### Added

- **Update check**: Sumptus looks for a new release on GitHub every hour. The
  frequency can be changed and the check turned off in Settings → "Mises à
  jour", or for the whole server with `UPDATE_CHECK=0`.
- **What's new window**: lists every change between the installed version and
  the latest one.
- **One-click and automatic install on Docker** through `scripts/update.sh`, a
  script run by the host: database backup first, return to the previous
  version if the new one does not start.
- Desktop: direct download link to the new version.

### Changed

- Desktop user guides mention this check, the application's only connection to
  the Internet.

## [2026.09.014] — 2026-09-14

### Added

- **Details → "Evolution by category" panel**: pick a category and follow its
  spending trend — month by month (grouped bars, one bar per year) or year by
  year (one bar per year in the category colour). Tooltips show the amount and
  the number of expenses for each bar; categories are listed by total spent
  and the chosen category is kept when the data reloads.
- `GET /api/stats` now also returns `by_category_month` (per-category,
  per-month totals and counts) to feed that chart.

## [2026.09.013] — 2026-09-13

### Added

- **macOS desktop build** — `Sumptus-macOS.zip`: a self-contained
  `Sumptus.app` for Apple Silicon (no Python, no Docker), built by CI on
  macOS runners and attached to each release alongside `Sumptus-Windows.zip`.
  Data lives in a `data/` folder next to the app (fallback:
  `~/Library/Application Support/Sumptus` when the app runs from a
  read-only location); user guides in FR / EN / DE / LU included.

### Changed

- Desktop launcher: a `desktop.log` file now records the native-window
  state (opened / browser fallback) next to the app, for support.

## [2026.09.012] — 2026-09-12

Renamed to **Sumptus** — the app is now published as an open-source project with a public demo.

### Added
- Brand identity: Sumptus logo (emblem, wordmark, tagline), favicons, header badge
- Built-in demo dataset (`SEED_DEMO=1`): fictional two-person household, ~24 months of expenses (inserted on an empty database only)
- JSON backup: full export / restore from the Settings page (all-or-nothing import) + CSV export of the expense list
- `GET /api/health` and `GET /api/version` endpoints
- Windows desktop package (PyInstaller, `desktop/`) with user guides in FR / EN / DE / LU
- Public demo compose (Traefik) + separate private LAN compose; the Docker image now ships the `VERSION` file

### Changed
- App renamed from "Dépenses du foyer" to **Sumptus**
- Default SQLite file renamed to `sumptus.db` (was `depenses.db`)

## [2026.09.011] — 2026-09-12

### Added
- Settings: new "Labels → categories" panel — link a label to a category (add, edit, delete), plus a one-click "✨ From history" button that creates the missing links using each label's most used category (ambiguous histories below 60% are skipped, existing links are never overwritten)
- Picking (or typing) a label now preselects its linked category in the add form and the edit modal — still freely changeable per expense
- Label matching also treats œ/æ as oe/ae ("boeuf" finds "Le Bœuf d'or")

### Fixed
- A mis-encoded label (`Le Bœuf d'or`, œ stored as a raw 0x9C byte) was repaired in the database, along with its link

### Changed
- `GET/PUT /api/label-categories` expose the links (stored in the settings table under the `label_categories` key)

## [2026.09.010] — 2026-09-12

### Added
- Label field (add form and edit modal) is now a combobox: click it to browse every existing label (most used first), or type to filter — matching ignores case and accents ("crem" finds "La Cremaillère"), the matching part is highlighted and each suggestion shows its usage count
- Keyboard support: ↓/↑ to move through suggestions, Enter to pick, Escape to close
- Free text still works: a label that does not exist yet is simply created on save

### Fixed
- "Payé par" select had no selection on first page load (submitting without touching it sent `paid_by: null` and failed with an unreadable 422) — it now defaults to the first member
- API error messages are now readable: FastAPI validation details are formatted (`champ : message`) instead of showing "[object Object]"
- VERSION file and FastAPI app version were still 2026.08.003 (stale since the August releases), now aligned with the current version

## [2026.09.009] — 2026-09-01

### Added
- Expense list: sortable columns (▲▼ arrows on each header, active direction highlighted, default = date desc)
- Expense list: per-column filters opened by clicking the column label — category and payer: checkboxes with "All"/"None" shortcuts (plus a "— no category —" entry when needed); amount: min/max fields; date: from/to fields
- Active filters are highlighted on the column label, a "↺ Filters" button appears to reset all column filters at once

## [2026.09.008] — 2026-09-01

### Added
- New "Details" tab (🔍): "By category", "By month" and "By label" breakdowns moved here from the dashboard (which now shows only the summary cards + balance)
- Discreet mode (🙈 button in the header): masks every amount (•••) and blurs charts, one click to toggle, persisted between visits

### Removed
- Dashboard panel selection settings (panels are now fixed: dashboard = cards + balance, details = category/month/label breakdowns)

## [2026.09.007] — 2026-09-01

### Fixed
- Dashboard panel uncheck crashed ("Assignment to constant variable") — checkboxes can now be unchecked again

## [2026.09.006] — 2026-09-01

### Added
- Customizable dashboard: in Settings you can check/uncheck the panels (Balance, Categories, Months, Labels) and reorder them with ▲▼; the dashboard shows only the selected panels in the chosen order
- Dashboard tab is now the default page

### Changed
- `GET/PUT /api/settings` expose `dashboard_panels` (ordered list of panel ids, validated)

## [2026.09.005] — 2026-09-01

### Changed
- Description field is now a large full-width textarea in both add and edit forms (readable multi-line text)
- Virement expenses: description set to "compte commun" (16 entries, amounts 400-1500 €; the 16.20 € one left untouched)

## [2026.09.004] — 2026-09-01

### Added
- Optional `description` field on expenses (add + edit forms, stored in DB, not shown in the list), `PUT/POST /api/expenses` support it

### Changed
- Amazon expenses: label normalized to "Amazon", detail text moved to description (e.g. "Amazon: café nespresso" → label "Amazon", description "café nespresso")

## [2026.09.003] — 2026-09-01

### Changed
- Expense editing now opens in a modal overlay (the expense list stays visible behind it), closes on Cancel or backdrop click

## [2026.09.002] — 2026-09-01

### Added
- Edit any expense: ✏️ button in the list loads the expense into the form (date, label, amount, category, payer, custom split), `PUT /api/expenses/{id}` endpoint

### Changed
- Label "Compte commun" renamed to "Virement" (category Virements)

## [2026.09.001] — 2026-09-01

### Added
- Dashboard "Par mois" now offers two views (toggle): a yearly table (one row per year with total, count and year-over-year evolution) and grouped bar chart (12 months on the X axis, one bar per year)
- New "Par libellé" panel on the dashboard: total spent per label, per year, with live search filter (`/api/stats/labels` endpoint)

## [2026.08.004] — 2026-08-31

### Added
- Charts page (📈) with Chart.js (bundled locally): total per year, category donut, monthly evolution per year, stacked category × year

## [2026.08.003] — 2026-08-31

### Added
- Inline editing (rename, color, icon) for members, accounts and categories in settings

## [2026.08.002] — 2026-08-31

### Added
- Dedicated "Add expense" page as the default view (form moved out of the list)
- Global default split settings (equal or custom percentages per member), applied to new expenses and overridable per expense

### Changed
- Removed the account field from the expense form (account = payer's own)
- App renamed to "Dépenses du foyer"

## [2026.08.001] — 2026-08-31

### Added
- Initial release: household expense tracking web app
- Members, accounts (joint/personal) and categories management
- Expenses with equal or custom split between members
- Balance view: who paid vs who owed, net debts (who owes whom)
- Statistics: totals, per-category breakdown, per-month chart
- Month and category filters on the expense list
- SQLite storage, Docker deployment, LAN-only
