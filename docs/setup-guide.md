# Setup Guide (local development)

## Requirements

| Tool | Version used |
|---|---|
| Frappe Framework | 16.x (16.61+ for Frappe Flow; localhost runs 16.63.1) |
| Python | 3.14 |
| Node.js | 24.x, with `yarn` |
| MariaDB | 10.6+ |
| Redis | any recent version (bench starts its own cache and queue instances) |
| wkhtmltopdf | needed for PDF exports (Monthly MIS, drill-downs) |

Python packages the app needs beyond Frappe are listed in
`requirements.txt` (`requests`, `Pillow`). PowerPoint export also needs
`python-pptx`: run `bench pip install python-pptx` if it's missing.

## 1. Bench and site

```bash
bench init budget-app --frappe-branch version-16
cd budget-app
bench get-app <repo-url> --branch develop        # app folder: apps/budget_mis
bench new-site <site>
bench --site <site> install-app budget_mis
bench --site <site> migrate
bench --site <site> set-config developer_mode 1
```

`bench migrate` also loads the fixtures: the App Module Setting records
(Home tiles and sidebar) and the AI Assistant Guide.

## 2. Run it

```bash
bench start            # web, socketio, workers (worker + worker_long), scheduler
```

The scheduler must be running. It's what keeps ERP data fresh (see
[erp-data-sync.md](erp-data-sync.md)). Check it with
`bench --site <site> scheduler status`.

## 3. Frontend

```bash
cd apps/budget_mis/frontend
yarn install
yarn dev        # Vite dev server, proxied through bench
yarn build      # production build -> budget_mis/public/frontend/
```

`yarn build` also rewrites `budget_mis/www/budget-mis.html` (the page that
hosts the app). Commit it along with your source changes.

Open `http://<site>:<port>/budget-mis` and sign in. On a fresh site the
only account is `Administrator` (the password you gave `bench new-site`).
`bench --site <site> browse --user Administrator` opens a signed-in
browser session without typing it.

## 4. ERP credentials

In Desk, open **ERP Credentials** and fill in:

- **PeopleSoft ERP Username / Password (Production)**: used for actuals,
  trial balance and the GL account master.
- **UAT username / password**: only needed to test against UAT.
- **ERP Actuals Sync Interval (minutes)**: how often the scheduled sync
  refreshes stored periods (default 30).
- **ERP Actuals Cache Duration (minutes)**: how long the ERP Actuals page's
  own live pull is reused (default 15).

## 5. First data load (backfill)

Reports read actuals and trial balance from the `ERP Data` doctype, which
starts out empty. Load it once:

```bash
bench --site <site> execute budget_mis.api.erp_data_backfill.run_backfill
```

This runs one PeopleSoft request at a time. Actuals cover the current and
previous financial year; Trial Balance covers the current financial year.
Each period can take a minute or more, so expect this to run for a while.
After that, the scheduled job keeps the data current. To refresh one
period by hand, open its **ERP Data** record and click **Sync Now**.

## 6. Master data

Reports only show data once the master data is in place: Units, Cost
Centers, Location Codes, Expenses with their GL code mappings, Overview
number cards settings, and Finance User Access. See
[admin-guide.md](admin-guide.md).

To test against realistic data, you can copy `Overview number cards
settings` and `Finance Budget` (with their child tables) from production
using read-only credentials. Back up your local tables first, because this
replaces them rather than merging. Compare the column lists first, too:
production has occasionally had an extra, always-empty column.

## Useful commands

```bash
# Run a function against the site
bench --site <site> execute <dotted.path> --kwargs '{"arg": "value"}'

# Standalone script needing frappe.init(): run from sites/ with the bench Python
cd sites && ../env/bin/python /path/to/script.py

# Re-export fixtures after editing App Module Setting / AI Assistant Guide in Desk
bench --site <site> export-fixtures --app budget_mis

# Lint
cd apps/budget_mis && ruff check budget_mis
```

Put throwaway test scripts outside the repo, and delete them when you're
done.
