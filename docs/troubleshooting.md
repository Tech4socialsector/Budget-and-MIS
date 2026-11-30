# Troubleshooting and Glossary

Common problems, what usually causes them, and where to look. For ERP
sync problems specifically, see also
[erp-data-sync.md](erp-data-sync.md#troubleshooting).

## A figure looks wrong

| Symptom | Likely cause | Check |
|---|---|---|
| An actual is **0** or far too low, with no error | A doc name was passed where an ERP code was wanted (or the other way round) | Developer-notes trap 1. Does the call send `erp_cost_center_value` / `erp_loc_value`? |
| Picking an **Operating Unit** returns nothing | Its display name was passed as `unit=` | Developer-notes trap 2; resolve it with `get_theme_mappings()` |
| A total is **higher** when several Units are picked | One combined call matched one unit's cost center with another's location | Developer-notes trap 8 (`_per_unit_filter_sets`) |
| Monthly MIS and Budget vs Actuals disagree for the same scope | Different fan-out or card mapping | Same as above; also a combination on two cards in one table is counted twice |
| Spending is missing from Monthly MIS | Its Unit / Cost Center / Location isn't on any card | Run **Combination Reconciliation** and map it |
| A GL code's spending is missing everywhere | The GL code has no **GL code Mapping** row in Expenses | Add the mapping; **Fetch Missing GL Codes** in Expenses Line Items for new accounts |
| Trial Balance Check shows a Variance | Usually Monthly Adjustments; otherwise a mapping or category difference | Compare with the Adjustment tables; developer-notes trap 11 |
| A row shows its name but no figures | "Hide number?" is ticked on its card | Intended: its figures still count in Total. See [admin-guide.md](admin-guide.md) |
| A restricted user sees other units' figures | A missing `is_direct_http_call` scope check | [security.md](security.md) checklist; fix the endpoint |

## The page says something is missing

| Message / symptom | Cause | Fix |
|---|---|---|
| "No ERP Data record … hasn't been backfilled/synced" | That period was never fetched | Sync Now on the ERP Data record, or run the backfill; check the scheduler is on |
| Figures are hours or days old | The scheduler is off, or syncs are failing | `bench --site <site> scheduler status`; **ERP Actuals Call Log** for errors |
| "Sync in progress" on Sync Now | Another sync holds the shared lock | Wait (at most the lock TTL, 20 minutes) |
| Operating Expenses Breakdown says "No data available" | No card is tagged with the "Operating Expenses Breakdown" table | Tag the cards ([admin-guide.md](admin-guide.md)) |
| A Home tile is missing | `App Module Setting` disabled or role-restricted, or not on this site | Check the record; it's a fixture, so it ships through migrate |
| An old tile is still there after it was removed | `migrate` doesn't delete records removed from a fixture | Delete it in Desk ([deployment-guide.md](deployment-guide.md)) |

## The browser shows old or odd behaviour

| Symptom | Fix |
|---|---|
| The page looks like the previous version after a deploy | Account menu → **Reload**; if that's not enough, **Clear Cache**. The service worker picks up the new build on the next load. |
| A menu or setting from another user / role appears briefly | A permission-dependent `useCall` has a `cacheKey` (developer-notes trap 9) |
| The page reloads twice | A navigation that skips `beforeunload` (see [frontend-guide.md](frontend-guide.md#service-worker-and-reloads)) |
| The Settings dialog's App Settings tab is missing | Only System Managers see it (`can_manage_settings` from `get_app_config`) |

## Exports

| Symptom | Cause |
|---|---|
| PDF slides look small with wide margins locally | The local wkhtmltopdf ignores zoom; production fills the page. Don't add `zoom` (developer-notes, Exports). |
| PowerPoint / Excel shows a different font | Gill Sans MT isn't installed on that computer; Office substitutes a similar font. Windows with Office has it. |
| "python-pptx required" | `bench pip install python-pptx` |
| A cell in an Excel export runs as a formula | `neutralize_formulas(wb)` wasn't called before saving ([security.md](security.md)) |

## Sign-in and access

| Symptom | Check |
|---|---|
| A user can sign in but sees no figures | They have no `Finance user access` rows (an empty list means no access) |
| A user sees everything | They have System Manager or Finance MIS Admin |
| Guests can call endpoints | **ERP Credentials → Testing Mode** is on. Turn it off; it also switches itself off after its duration |

## Where to look

- **Error Log** (Desk) for server exceptions.
- **ERP Actuals Call Log** for every PeopleSoft request: type, period,
  status, duration and error.
- **ERP Data** records for each period's status, row count and last sync.
- The browser console and Network tab for frontend errors. Responses are
  encrypted, so the Network tab shows ciphertext; log the decrypted value
  from `call()` in development instead.

## Glossary

| Term | Meaning |
|---|---|
| **Actuals** | Real spending posted in PeopleSoft |
| **Budget / Plan** | The amounts entered through Budget Import (`Finance Budget`) |
| **YTD** | Year to date: April up to and including the chosen month |
| **Financial year (FY)** | April-March, written `2026-27`; PeopleSoft's `fiscal_year` is `2026` |
| **Accounting period** | PeopleSoft month number: 1 = April … 12 = March |
| **Cr** | Crore, ₹1,00,00,000 |
| **Unit** | A business unit (APET, APES, APU, …), PeopleSoft `business_unit` |
| **Cost Center** | PeopleSoft `deptid`; the record's `cost_center` field holds this code |
| **Location Code** | PeopleSoft `operating_unit`; the record's `location_code` field holds this code |
| **Combination** | One Unit + Cost Center + Location Code |
| **Card** | An `Overview number cards settings` record: a named group of combinations that becomes a line in Monthly MIS or a Dashboard card |
| **Table name** | Which report section a card's combination settings feed (e.g. `Monthly MIS Capex & Opex`, `Operating Expenses Breakdown`) |
| **Operating Unit / theme** | A card used as a filter that stands for several units / combinations (e.g. "Azim Premji Schools") |
| **Head / Sub Head / Type of Expense** | The three levels of the `Expenses` tree (e.g. Operating Expenses → People Expenses → an item) |
| **GL code** | A PeopleSoft account; mapped to an Expenses line through **GL code Mapping** |
| **TB** | Trial balance from PeopleSoft |
| **MIS** | The management-report figure the app computes from actuals and cards |
| **Variance** | Budget vs Actuals: budget − actual. Trial Balance Check: TB − MIS |
| **Utilization** | Actual as a % of budget |
| **Monthly Adjustment** | A manual adjustment line (Deletion, Inter-entity transfer, …) for a month |
| **Opening Balance** | Per-year balance by unit and GL code, used for Capital Expenses in Trial Balance Check |
| **ERP Data** | The stored, encrypted copy of a period's PeopleSoft actuals or trial balance |
| **Sidebar module / direct module** | A Home tile that opens a sidebar of items, or one that opens a single page / list / URL |
| **Budi** | The AI assistant (name set in Master Settings) |
