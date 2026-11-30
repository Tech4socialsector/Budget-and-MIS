# Budget & MIS (`budget_mis`)

A Frappe app for the Azim Premji Foundation that plans annual budgets and
tracks them against real spending from the PeopleSoft ERP. Users work in a
Vue 3 single-page app served at **`/budget-mis`**, not in Frappe Desk.

- **Production:** `budgets-mis.m.frappe.cloud` (Frappe Cloud)
- **Branches:** `develop` (development / testing) → pull request → `main` (production)
- **Stack:** Frappe 16, Python 3.14, Vue 3 + frappe-ui + Vite, MariaDB, Redis

## What the app does

| Area | What it covers |
|---|---|
| **Budgets** | Finance downloads a pre-filled Excel template per user (Budget Import Template), fills it in, and uploads it (Budget Import). Data is stored as `Finance Budget` records with monthly `Finance Budget Amounts` rows. |
| **Actuals** | Real spend comes from PeopleSoft. A scheduled job copies each period into the `ERP Data` doctype (gzip-compressed and encrypted). Every report reads that copy, never PeopleSoft directly. |
| **Reports** | Dashboard, Budget Summary, Budget vs Actuals, Monthly MIS (with the Trial Balance Check tab) and Foundation Consolidated. Each combines budget and actuals and drills down from a total to GL codes. Every drill-down can be searched and exported to Excel or PDF. |
| **Reconciliation** | Trial Balance Check compares the ERP trial balance with the MIS figures by unit and category, alongside Monthly Adjustments. Combination Reconciliation finds ERP spend whose Unit/Cost Center/Location is not mapped on any card. |
| **Access control** | Each Finance user is limited to the Units, Cost Centers and Location Codes in `Finance User Access`. Admin-only pages and endpoints check the System Manager role on the server. |
| **AI Assistant ("Budi")** | An in-app chat panel. It answers questions using the same access-scoped functions the reports use. |
| **User Guide** | An in-app guide at `/budget-mis/user-guide`, with one section per page (`frontend/src/data/userGuideContent.js`). |

## Repository layout

```
budget_mis/
  api/            Backend API (whitelisted endpoints + shared helpers)
  ai/             AI Assistant: prompt builder, tools, guide helpers
  main/           Transactional doctypes (Finance Budget, Monthly Adjustment,
                  Opening Balance, Headcount), Desk pages and workspaces
  master/         Configuration and master-data doctypes (Unit, Cost Center,
                  ERP Credentials, ERP Data, Overview number cards settings, ...)
  child/          Child-table doctypes
  fixtures/       Shipped configuration (App Module Setting, AI Assistant Guide)
  www/            /budget-mis page that hosts the Vue app
  hooks.py        Routes, scheduler jobs, doc events, fixtures
frontend/         Vue 3 app (yarn dev / yarn build -> budget_mis/public/frontend/)
docs/             Developer documentation (start at docs/README.md)
```

## Quick start (local)

```bash
# Get the app into a bench and install it on a site
bench get-app <repo-url> --branch develop
bench --site <site> install-app budget_mis
bench --site <site> migrate

# Backend + workers + scheduler
bench start

# Frontend
cd apps/budget_mis/frontend
yarn install
yarn dev      # dev server, proxied through bench
yarn build    # production build -> budget_mis/public/frontend/
```

Then open `http://<site>:<port>/budget-mis`. For the full setup, including ERP
credentials and the first data backfill, see
[docs/setup-guide.md](docs/setup-guide.md).

## Documentation

| Document | Read it when |
|---|---|
| [docs/README.md](docs/README.md) | Index of all developer documentation |
| [docs/setup-guide.md](docs/setup-guide.md) | Setting up a local environment from scratch |
| [docs/architecture.md](docs/architecture.md) | Learning how data flows and where code lives |
| [docs/erp-data-sync.md](docs/erp-data-sync.md) | Working with ERP actuals / trial balance data, backfill, sync |
| [docs/developer-notes.md](docs/developer-notes.md) | **Before changing code** - conventions and known traps |
| [docs/security.md](docs/security.md) | Adding or changing an endpoint, export or permission |
| [docs/deployment-guide.md](docs/deployment-guide.md) | Releasing to production |
| [docs/admin-guide.md](docs/admin-guide.md) | Configuring roles, access, Home tiles, master data, mappings and settings |
| [docs/reports.md](docs/reports.md) | Understanding how a report's figures are calculated |
| [docs/frontend-guide.md](docs/frontend-guide.md) | Changing the Vue app or the in-app User Guide |
| [docs/troubleshooting.md](docs/troubleshooting.md) | A figure looks wrong, data is stale, or an export misbehaves; glossary |

## Contributing

The app uses `pre-commit` (ruff, eslint, prettier, pyupgrade):

```bash
cd apps/budget_mis
pre-commit install
```

Work on `develop` and open a pull request into `main`. Run `yarn build` and
check the pages you touched before raising it. See
[docs/deployment-guide.md](docs/deployment-guide.md) for the release steps.

## License

MIT
