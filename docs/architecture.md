# Architecture

## Big picture

```
            PeopleSoft ERP (prod)
                    |
   scheduled sync (every 5 min tick, refreshes stale periods)
   one-time backfill / "Sync Now"
                    v
   ERP Data doctype  (one record per fiscal_year + period + data_type,
                      response gzip-compressed + encrypted)
                    |
   grouped_actuals / trial_balance  (read stored data, map GL -> Expenses)
                    v
   budget_actuals_combined.get_combined_actuals  <---  Finance Budget (budgets)
                    |
   report endpoints (monthly_mis, budget_vs_actual, budget_summary,
                     foundation_consolidated, trial_balance, ...)
                    v
   Vue app at /budget-mis  (responses AES-GCM encrypted in transit)
```

Two halves meet in every report:

- **Budget** is entered by Finance through the import flow and stored as
  `Finance Budget` records, with monthly `Finance Budget Amounts` rows.
- **Actuals** come from PeopleSoft. The reports never call PeopleSoft
  directly. They read the stored `ERP Data` copy (see
  [erp-data-sync.md](erp-data-sync.md)).

Exceptions that still call PeopleSoft live:

- The **ERP Actuals** page (`erp_actuals.fetch_actuals_ytd` /
  `fetch_actuals_month_wise`). Its results are kept in Redis through
  `cache_with_single_flight` for `actuals_cache_duration_minutes`.
- The **GL account master sync** (`gl_code_sync`).

## How a GL code becomes a report line

Actuals rows arrive as `(business_unit, account (GL code), deptid,
operating_unit, accounting_period, posted_total_amt)`. The mapping to report
lines goes:

1. **GL code → Expenses.** The `GL code Mapping` child table of
   `Expenses` gives each GL code its *Head* (Capital, Operating, Other
   Operating, Medical, COVID Support), *Sub Head* and *Type of Expense*. A
   GL code with no mapping is dropped from reports.
2. **ERP codes → app records.** `deptid` is the ERP cost-center code and
   `operating_unit` is the ERP location code. They match `Cost
   Center.cost_center` and `Location Code.location_code`, which are *not*
   the records' own names (see trap 1 in
   [developer-notes.md](developer-notes.md)).
3. **Cards and Operating Units.** `Overview number cards settings` groups
   Unit / Cost Center / Location combinations into the cards and Operating
   Units that Monthly MIS and the filters show. `resolve_grouped_units()`
   and `get_theme_mappings()` expand a card or Operating Unit into its
   real combinations.
4. **Monthly Adjustments.** These are **not** added to the report actuals
   (which come from `ERP Data` through `grouped_actuals`). They are merged
   into the live ERP Actuals page rows, and listed in Trial Balance
   Check's Adjustment tables to explain TB vs MIS differences. See
   [reports.md](reports.md#where-budget-and-actuals-come-from).

For how each report then calculates its figures, see
[reports.md](reports.md).

## Backend (`budget_mis/`)

### `api/`: endpoints and shared logic

| Module | Purpose |
|---|---|
| `helper.py` | Shared helpers: `cache_with_single_flight`, financial-year / accounting-period conversions, actuals-tree consolidation |
| `erp_data.py` | Read and write `ERP Data` (encode = gzip + encrypt with the site key) |
| `erp_data_backfill.py` | Backfill plans, `refresh_period`, `run_backfill`, `sync_now` (System Manager), the shared sync lock |
| `erp_data_sync.py` | `refresh_erp_data`, the scheduled job |
| `erp_actuals.py` | Live PeopleSoft calls (actuals, trial balance), the ERP Actuals page endpoints and its Excel export |
| `grouped_actuals.py` | Actuals read from `ERP Data`, grouped and joined to Expenses (`group_actuals_ytd` and friends) |
| `budget_actuals_combined.py` | `get_combined_actuals`, the budget + actuals tree every report builds on |
| `budget_summary.py`, `budget_vs_actual.py` | Budget Summary and Budget vs Actuals pages, GL-level drill-down |
| `monthly_mis.py`, `monthly_mis_export.py` | Monthly MIS page data, and its Excel / PDF / PowerPoint export |
| `foundation_consolidated.py`, `export_reports.py` | Foundation Consolidated tabs and their Excel exports |
| `trial_balance.py` | Trial Balance Check: TB vs MIS table, adjustment tables and drill-downs (System Manager) |
| `combination_reconciliation.py` | Finds ERP combinations not mapped on any card (System Manager) |
| `drilldown_export.py` | Excel / PDF export of whatever a drill-down modal is showing |
| `adjustments.py` | Monthly Adjustment reads used by actuals |
| `number_card_settings.py`, `filter_options.py` | Card / Operating Unit resolution and the filter-bar options |
| `budget_import.py`, `budget_import_template.py` | Budget template download and two-phase import (preview, then commit) |
| `gl_code_sync.py` | Pulls missing GL accounts from PeopleSoft into `Expenses Line Items` (System Manager) |
| `modules.py` | Role-filtered Home tiles / sidebar (`get_app_modules`) |
| `response_crypto.py` | Response encryption, `is_direct_http_call`, testing mode |
| `branding.py`, `icons.py`, `pwa.py`, `sso.py` | Branding, icons, PWA manifest / service worker, SSO provider list for login |

### Other backend folders

- `ai/`: the AI Assistant. `assistant.py` (chat endpoint, system prompt,
  rate limit), `tools.py` (functions the model can call, all access-scoped),
  `guide_builder.py` / `guide_review.py` (AI Assistant Guide content).
- `utils.py`: `guest_api` decorator, `get_allowed_units` /
  `get_allowed_cost_centers` / `get_allowed_location_codes`,
  `require_unit_access`, `is_finance_admin`.
- `startup.py`, `tasks.py`: cache-clearing doc events and the hourly
  testing-mode expiry.
- `www/budget_mis.py`: renders `/budget-mis`, with the per-session CSRF
  token and `no_cache`.

### Doctypes

| Folder | Doctypes |
|---|---|
| `main/` | Finance Budget, Monthly Adjustment, Opening Balance, Headcount; Desk pages `erp_actuals`, `phase_sheet`; workspaces |
| `master/` | Unit, Cost Center, Location Code, State, GL code, Expenses, Expenses Line Items, Financial Year List, Months List, Operating Units, Grant Division Details, Overview number cards settings, Finance user access, Import Templates, App Module Setting, Master Settings, ERP Credentials, ERP Data, ERP Actuals Call Log, AI Assistant Guide / Export, Budget Import Email Settings, Table Name |
| `child/` | Finance Budget Amounts, GL code Mapping, Adjustment Items, Opening Balance Items, Combination of unit settings, card / link tables, user access tables |

### `hooks.py` essentials

- `website_route_rules`: `/budget-mis/*` and `/login` go to the Vue app.
- `scheduler_events`:
  - every 5 minutes: `erp_data_sync.refresh_erp_data`;
  - hourly: `tasks.expire_testing_mode`.
- `doc_events`: clear caches when Overview number cards settings, Expenses
  or AI Assistant Guide change.
- `fixtures`: `App Module Setting`, `AI Assistant Guide`.
- `default_log_clearing_doctypes`: `ERP Actuals Call Log` is kept for 30
  days.

## Frontend (`frontend/`)

See [frontend-guide.md](frontend-guide.md) for the shell, modules,
breadcrumbs and the User Guide.

- **Routing:** `src/router.js`. Every page is lazy-loaded. Generic
  `/:doctype` list and form routes cover master data.
- **App shell:** `src/layouts/AppLayout.vue` (sidebar, top bar, AI panel
  trigger). It loads on every page, so anything that isn't needed right
  away should use `defineAsyncComponent`.
- **Pages:** `src/pages/`. These are Home, Dashboard (`BudgetDashboard`),
  Budget Summary, Budget vs Actual, Monthly MIS (with
  `components/monthlyMis/TrialBalanceCheckTab.vue`), Foundation
  Consolidated, ERP Actuals, Budget Import Template / Upload, Data Import,
  Combination Reconciliation, AI Guide Review and User Guide.
- **Shared drill-down pieces:**
  - `BudgetDrilldownModal.vue`, used by most pages.
  - `monthlyMis/TrialBalanceDrilldownModal.vue` and
    `AdjustmentDrilldownModal.vue`.
  - `DrilldownSearch.vue` and `DrilldownExportButton.vue`, with helpers in
    `data/drilldownExport.js`.
- **Data layer:** `src/data/`.
  - `decrypt.js`'s `call()` is a drop-in for frappe-ui's `call` that
    decrypts responses.
  - `budgetTotals.js` holds the formatters (`formatCr`, `formatINR`) and the
    chart palette.
- **Build output:** `budget_mis/public/frontend/`, git-ignored and rebuilt
  on deploy. `budget_mis/www/budget-mis.html` is tracked.
- **PWA:** `components/PwaUpdatePrompt.vue` registers the service worker
  and auto-updates.

## Processes and concurrency

Several processes run at once:

- the web server and its gunicorn workers;
- `worker` and `worker_long`;
- the scheduler.

A Python dict or a `threading.Lock` is **not** shared between them. Use
`frappe.cache()` (Redis) for anything that must be consistent or exclusive
across processes. The ERP sync lock and `cache_with_single_flight` already
do this.
