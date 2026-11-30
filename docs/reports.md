# Reports and Calculations

What each page shows, where its numbers come from, and how they are
calculated. Read this before changing a report, or when a figure looks
wrong and you need to know which function produced it.

## Common rules

These apply to every report unless a section below says otherwise.

### Periods

- **Financial year** runs April to March and is written `2026-27`.
  PeopleSoft calls the same year `2026` (`fiscal_year`), and numbers its
  months as **accounting periods** 1 = April … 12 = March.
  `helper.get_accounting_period_from_month(month, financial_year)` converts
  between the two.
- **YTD (year to date)** means from April up to and including the month
  picked in the filter. Budget YTD adds up that many months of the
  `Finance Budget Amounts` rows; actuals YTD adds up the same periods of
  ERP data.
- **Previous year** columns (Monthly MIS) use the same month of the
  previous financial year, so the two years cover the same number of
  months.

### Where budget and actuals come from

| Side | Source | Read by |
|---|---|---|
| Budget | `Finance Budget` records with monthly `Finance Budget Amounts` rows, entered through Budget Import | `budget_actuals_combined.get_combined_actuals`, `budget_summary.get_budget_summary` |
| Actuals | The stored `ERP Data` copy of PeopleSoft (see [erp-data-sync.md](erp-data-sync.md)) | `grouped_actuals.group_actuals_ytd` and friends |

`get_combined_actuals` puts the two together into one tree:
**Head → Sub Head → Item (Type of Expense)**, each node carrying `ytd`
(budget) and `total_posted_amt_ytd` (actual). Almost every report is built
on this tree.

**Monthly Adjustments are not added to the report actuals.** Reports read
`ERP Data` through `grouped_actuals`, which doesn't merge adjustments. The
adjustments are only:

- merged into the rows of the live ERP Actuals page
  (`erp_actuals._get_actuals_from_erp_month_wise_raw`,
  `erp_actuals.fetch_actuals_ytd`);
- listed in Trial Balance Check's Adjustment tables, to explain the
  difference between the trial balance and MIS.

If reports should include adjustments, that's a change to
`grouped_actuals`, not just to this document.

### How a GL code reaches a report line

1. Each actuals row is `(business_unit, account, deptid, operating_unit,
   accounting_period, posted_total_amt)`.
2. `account` (the GL code) is looked up in the **GL code Mapping** child
   table of `Expenses`. That gives its Head, Sub Head and Type of Expense.
   **A GL code with no mapping is dropped from every report.**
3. `deptid` is the ERP cost-center code and `operating_unit` the ERP
   location code. They match the `cost_center` / `location_code` *fields*
   of Cost Center and Location Code, not the record names (developer-notes
   trap 1).
4. Cards (`Overview number cards settings`) group Unit / Cost Center /
   Location combinations into the lines Monthly MIS shows. A combination
   that isn't on any card doesn't appear on Monthly MIS; Combination
   Reconciliation lists those.

### Access scope

- A user with `Finance user access` rows sees only those Units, Cost
  Centers and Location Codes. System Manager and Finance MIS Admin see
  everything.
- Scoping happens on the server, on a direct HTTP call
  (`is_direct_http_call`). Totals are therefore totals of what the user is
  allowed to see, not Foundation-wide totals.
- Exports follow the same scope as the page.

### Number display

- **Cr (crore)** = ₹1,00,00,000. With **Show full numbers** off, amounts
  are divided by 10^7 and rounded; on, they are full rupees with Indian
  digit grouping (1,23,45,678).
- **`-`** means a true zero. On Trial Balance Check, **0.00** means a real
  amount too small to show in Cr (under 0.005 Cr).
- **% of Budget** (Monthly MIS) = actual ÷ budget × 100, one decimal;
  `-` when the budget is zero (`fmtPct` in `data/monthlyMisData.js`).
- **Utilization %** (Dashboard, Budget vs Actuals, drill-downs) = actual ÷
  budget × 100, rounded; 0 when the budget is zero. Colour: green under
  60%, orange 60-100%, red over 100% (`data/dashboardData.js`).
- **Variance** (Budget vs Actuals) = budget − actual, the amount left. A
  negative variance (overspent) is shown in red.

## Page → endpoint map

| Page | Main endpoints |
|---|---|
| Dashboard | `budget_summary.get_budget_summary`, `foundation_consolidated.get_unit_wise_plan_budget`, `number_card_settings.get_number_card_settings` |
| Budget Summary | `budget_summary.get_budget_summary`, `budget_summary.export_phase_sheet_excel` |
| Budget vs Actual | `budget_vs_actual.get_combined_actuals_report`, `budget_vs_actual.get_actual_gl_breakup` (GL drill-down), `export_reports.export_budget_vs_actual` |
| Monthly MIS | `monthly_mis.get_monthly_mis_page_data`, `monthly_mis.get_monthly_mis_prev_drilldown`, `monthly_mis_export.export_monthly_mis` |
| Monthly MIS → Trial Balance Check | `trial_balance.get_trial_balance_from_erp`, `trial_balance.get_adjustment_breakup`, `trial_balance.get_adjustment_unit_drilldown` |
| Foundation Consolidated | `foundation_consolidated.get_*_page_data` (one per tab), `export_reports.export_*` |
| ERP Actuals | `erp_actuals.fetch_actuals_ytd`, `erp_actuals.fetch_actuals_month_wise`, `erp_actuals.export_actuals_excel` |
| Combination Reconciliation | `combination_reconciliation.find_unmapped_combinations` |
| Budget Import Template / Budget Import | `budget_import_template.*`, `budget_import.preview_budget_import`, `budget_import.commit_budget_import` |
| Any drill-down | `drilldown_export.export_drilldown` (Excel / PDF of what the modal shows) |
| Filters (all pages) | `filter_options.*` (financial years, units, cost centers, location codes, Operating Units) |
| AI Assistant | `ai.assistant.send_message`, `ai.assistant.get_assistant_config` |

All of these are `@guest_api` endpoints: login is required and the
response is encrypted in transit (see [security.md](security.md)).

## Dashboard

A Foundation-wide (or scope-wide) overview: budget, actual and
utilization cards, a unit breakdown and charts.

- **Data:** `get_budget_summary` for the head totals, and
  `get_unit_wise_plan_budget` for the per-unit budget (scoped to the
  user's units on a direct call).
- **Cards:** the number cards are configured in `Overview number cards
  settings`; `get_number_card_settings` returns which combinations make up
  each card (configuration only, no amounts).
- **Role redirect:** for the **Finance Unit Coordinator** role, the
  Dashboard tile opens Budget vs Actual instead
  (`DASHBOARD_REDIRECT_BY_ROLE` in `api/modules.py`). The tile's label is
  passed as `?tileLabel=` so the page keeps the "Dashboard" title.

## Budget Summary

The budget only, no actuals: every Head → Sub Head → Item for the chosen
financial year, unit and filters, with quarter and month phasing.

- **Data:** `get_budget_summary`. Budget YTD is cached per filter set
  (`_get_cached_budget_ytd`).
- **Filters:** Financial Year, Unit, Cost Center, Location Code, Operating
  Unit. An Operating Unit is expanded into its real units first
  (developer-notes trap 2).
- **Export:** the phase sheet (`export_phase_sheet_excel`) and the
  table's own Excel export.

## Budget vs Actuals

Budget against actual spend for the chosen period, from summary cards
down to GL codes.

- **Data:** `get_combined_actuals_report`, built on `get_combined_actuals`.
- **Filters and the doc-name / ERP-code split:** the Cost Center and
  Location Code filters are sent twice, as the record names (for the
  budget side) and as `erp_cost_center_value` / `erp_loc_value` (for the
  actuals side). Sending only one leaves the other side unfiltered
  (developer-notes trap 1).
- **Several Units at once** (no Operating Unit): one `get_combined_actuals`
  call per Unit, then summed (`_per_unit_filter_sets`, developer-notes
  trap 8). One call with all the lists would also match one unit's cost
  center against another unit's location.
- **Operating Unit:** `_get_combined_actuals_by_theme` resolves it into its
  real combinations and calls once per combination.
- **Drill-down:** cards and rows open `BudgetDrilldownModal`; the last
  level (GL codes) comes from `get_actual_gl_breakup`.

## Monthly MIS

The monthly management report, YTD for the chosen month, current year
against previous year. Data comes from `get_monthly_mis_page_data`, which
fetches current-year and previous-year actuals **one after the other**
(never in parallel - PeopleSoft-era constraint kept for the stored data
too) and passes the same grouped actuals to every section.

Each section is built from cards tagged with a particular **table name**
in their combination settings:

| Section | Table name on the card | Builder |
|---|---|---|
| Operating Expense, Capital Expense | `Monthly MIS Capex & Opex` | `buildExpRows` / `buildExpTotals` |
| Overall Foundation | `Monthly MIS Capex & Opex` | `buildConsolidatedRows` |
| Education, Health, Livelihoods, University, Enablers | One table per area (e.g. `Education - District Institutes`) | `BreakupTable.vue` |
| Operating Expenses Breakdown | `Operating Expenses Breakdown` | `buildUnitDetailGrid` |

The builders are in `frontend/src/data/monthlyMisData.js`; the export
repeats the same rules in `monthly_mis_export.py` (Excel, PowerPoint and
PDF each have their own copy - change all of them together).

### Totals

- **Sub items** ("Is this sub item") are indented and **not** added to
  Total, because their figures are already inside their parent row.
- **Covid-19** is pulled out of Total: tables end with **Total** (every
  other top-level row), **Covid-19**, and **Grand Total** = Total +
  Covid-19.
- **"Hide number?"** on a row of the Operating / Capital / Overall tables
  blanks that row's cells and disables its drill-down, but its figures
  **still count** in Total and Grand Total. The backend always returns the
  real figures (`get_monthly_mis_break_up` and
  `get_unit_wise_actuals_breakup` never blank them); the page and export
  only hide them.
- The backend's own `CONSOLIDATED TOTAL` entry follows the same rules.

### Operating Expenses Breakdown

- **Total Foundation** first: every main (non-sub) card added up by
  expense category.
- Then one table per card, ordered by the Sequence ID of its "Operating
  Expenses Breakdown" row.
- Each table ends with **Total** (Operating Expenses only), then -
  only when the card has a Covid amount - **Covid-19** and **Grand
  Total**.
- A card with "Hide number?" on its Breakdown row gets no table, but its
  figures still count in Total Foundation.

### Export

`export_monthly_mis(financial_year, month, export_format, show_full_numbers)`:

- **Formats:** Excel (openpyxl), PowerPoint (python-pptx) and PDF
  (wkhtmltopdf, 1280 × 720 px slides).
- **Show full numbers** is passed from the page; full numbers use Indian
  grouping (`INR_FULL_FORMAT` in Excel, `_indian_grouping` in PowerPoint
  and PDF).
- **Scope:** every data call is made with
  `_force_scope_to_allowed_units`, so a restricted user's file has only
  their units, like the page.
- **Font:** Gill Sans MT (`EXPORT_FONT`). Excel and PowerPoint only store
  the font name; the PDF falls back through `PDF_FONT_STACK` on a server
  without Gill Sans.

## Trial Balance Check

A tab on Monthly MIS, System Manager only. It compares each unit's ERP
trial balance (TB) with the MIS actual for the same unit and period.

- **Data:** `get_trial_balance_from_erp(fiscal_year, accounting_period)`
  reads the stored `Trial Balance` ERP Data for the period and builds the
  table with `build_trial_balance_table`.
- **Columns:** Capital Expenses; Operating Expenses (seven sub-heads:
  Program, Partner, People, Travel, Student Support, Other Operating,
  Medical) and Total Operating Expenses; Covid-19; Total; Variance.
- **TB figure:** per unit and category, **debit − credit**, where a
  positive posted amount is a debit and a negative one a credit. For
  Capital Expenses the **Opening Balance** for the financial year is also
  subtracted ("debit − credit − opening balance").
- **MIS figure:** `_get_mis_totals_by_unit` calls `get_combined_actuals`
  once per Unit and sums the same categories. Both sides use the same
  category mapping (`CATEGORY_COLUMNS`, `_HEAD_TO_CATEGORY`,
  `_SUB_HEAD_TO_CATEGORY`; developer-notes trap 11), otherwise a false
  variance appears.
- **Variance** = TB − MIS, split into Capex, Opex and Total.
- **Adjustment tables:** YTD Monthly Adjustments by category and by unit,
  one column per method (Deletion, Profit on sale of assets, Inter entity
  rent, Inter-entity transfers, Capital Advance), signed by Add / Minus.
  These usually explain the variance.
- **Drill-downs:** a unit row opens GL codes (debit, credit, opening
  balance, net) and a cost center / location breakdown; a column header
  opens that category across all units.

## Foundation Consolidated

System Manager only. Six tabs, each loaded on demand by its own
`get_*_page_data` endpoint: PPT, Summary INR, Headcount, Annual Budget,
Actuals, Budget & Actuals.

- The page-data endpoints are cached per financial year
  (`_page_data_cache`); the role check runs **before** the cache lookup.
- Exports (`export_reports.export_*`) format the data the browser sends
  back and intentionally write `=SUM` formulas.

## Combination Reconciliation

System Manager only. `find_unmapped_combinations` takes the YTD actuals
for the period and lists every Unit / Cost Center / Location combination
with spending that isn't on any card, with the amount affected.

- A card with **Ignore Location Code In Reconciliation** only needs Unit +
  Cost Center to match.
- A green banner means everything is mapped; a red one lists the gaps.

## ERP Actuals

System Manager only. The one page that calls PeopleSoft live
(`fetch_actuals_ytd` / `fetch_actuals_month_wise`), shown as raw rows with
column filters and an Excel export.

- Live results are reused for **ERP Credentials → ERP Actuals Cache
  Duration** (default 15 minutes) through `cache_with_single_flight`.
- These rows **do** include Monthly Adjustments (merged in by
  `_get_actuals_from_erp_month_wise_raw` / `fetch_actuals_ytd`), unlike
  the reports.
