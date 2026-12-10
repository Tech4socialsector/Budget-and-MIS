# Developer Notes

Conventions and known traps. Every trap below caused a real bug in this
app at least once. Read this before changing backend or frontend code.

## General rules

- **One API folder.** All backend code lives in `budget_mis/api/`. An
  earlier parallel `api_1/` was merged back; don't create a second one.
- **Same function name, different modules.** `erp_actuals.py` and
  `grouped_actuals.py` each define functions with the same names but
  different behaviour (`group_actuals_ytd`,
  `group_actuals_by_dimension`, …). Check which module a caller imports.
- **Never assume localhost matches production.** They have drifted
  before. Content that must exist on every site belongs in a fixture,
  not a one-off Desk edit (see Fixtures below).
- **Use Redis for anything shared between processes.** Use
  `frappe.cache()` for anything that must be consistent or exclusive
  across processes. A Python dict or `threading.Lock` only works inside
  one process.
- **Scratch scripts stay out of the repo.** Keep them outside, and delete
  them when you're done.

## Correctness traps

### 1. Doc name vs ERP code

A Cost Center or Location Code has two identities:

- its Frappe **record name**, which budget-side filters expect (for
  example `Finance Budget.cost_center`);
- its own **`cost_center` / `location_code` field**: the real ERP code,
  which actuals-side filters use against raw PeopleSoft rows, through
  `erp_cost_center_value` / `erp_loc_value`.

Passing one where the other is expected **doesn't raise an error**. It
returns zero or unfiltered results. Always resolve explicitly:

- ERP code → record name:
  `frappe.get_all("Cost Center", filters={"cost_center": [...]})`.
- Record name → ERP code: read the `erp_*` fields already fetched.

### 2. Operating Unit is not a Unit

An Operating Unit (for example "Azim Premji Schools") is a configured
*grouping* of Units, Cost Centers and Location Codes. They are `Overview
number cards settings` records tagged with table "Operating Unit Filter
Option", and an Operating Unit has no record name you can filter on.
Passing its display name as `unit=` matches nothing. Resolve it through
`get_theme_mappings()` / `resolve_grouped_units()` first.

### 3. Scope permissions before building a cache key

When an endpoint both scopes by permission (an omitted `unit` resolves to
the user's allowed units via `get_allowed_units()`) and caches:

1. resolve the scope first;
2. then build the cache key from the resolved value.

If the key is built from the raw input, two users who both pass
`unit=None` share a cached result. See `get_combined_actuals` in
`budget_actuals_combined.py` for the right order.

### 4. `is_direct_http_call(fn)`

This distinguishes a genuine HTTP call to `fn` from an internal Python
call to the same function.

- **Permission scoping runs only on the HTTP call.** That means
  `require_unit_access()` and falling back to `get_allowed_units()`.
- **Internal callers deliberately pass `unit=None` to mean "the full,
  trusted result".**
- **Every new endpoint that returns financial data scoped by unit, cost
  center or location needs this check.**
- **When one endpoint calls another directly in Python, the inner
  function's check does not fire.** The **outer** endpoint must scope its
  own output.

Four `erp_actuals.py` endpoints once leaked org-wide actuals this way.

### 5. Hiding a menu entry is not a permission check

`App Module Setting.restrict_by_role` only hides a Home tile or sidebar
entry. The endpoint behind it must check the role itself, for example
`"System Manager" in frappe.get_roles()`, gated by
`is_direct_http_call` as in trap 4.

`find_unmapped_combinations` was once reachable by any logged-in user
for exactly this reason.

### 6. `None` vs `[]` from `get_allowed_units()` / `_cost_centers()` / `_location_codes()`

| Value | Meaning |
|---|---|
| `None` | Unrestricted (admin): apply no filter |
| `[]` | No access: return nothing |

Never treat `[]` as falsy and skip the filter; that hands full access to
a user who should have none. Always check `is not None` first.

### 7. `cache_with_single_flight` lock TTL

The lock TTL (`LOCK_TTL_SEC` in `helper.py`) must be longer than the
slowest fetch it guards. Otherwise the lock expires while the fetch is
still running, and a second request starts a duplicate PeopleSoft call.

A 30-second TTL against a 90-120-second PeopleSoft call once caused
intermittent Monthly MIS failures. If you wrap something slower, raise
the TTL. The same rule applies to the ERP Data sync lock (see
[erp-data-sync.md](erp-data-sync.md)).

### 8. Several Units at once: one `get_combined_actuals` call per Unit

`get_combined_actuals` ANDs three independent sets: units, cost centers
and locations. Passing units {A, B} with both units' cost centers and
locations in one call also matches A's cost center against B's location,
which inflates totals.

- **Several Units picked by hand:** call it once per Unit and add up the
  results (`_per_unit_filter_sets` in `budget_vs_actual.py`).
- **An Operating Unit theme:** use `_get_combined_actuals_by_theme`.

Budget vs Actuals and Monthly MIS once disagreed for exactly this reason.

### 9. No `cacheKey` on permission-dependent `useCall`s

A frappe-ui `useCall` with a `cacheKey` saves its response to IndexedDB.
The next page load shows that saved copy before the real request returns.

- Fine for static data (branding, doctype meta).
- A bug for anything that depends on the user's role.

`get_app_modules` (modules.js) and `get_app_config` (appConfig.js,
`can_manage_settings`) both showed a previous user's value until their
`cacheKey` was removed.

### 10. "Hide number?" is display-only

`Combination of unit settings.hide_number` only blanks the cells on
Monthly MIS's Operating / Capital Expense and Overall Foundation tables.
The row's real figures still count in that table's Total and Grand Total
(page, exports and the backend's CONSOLIDATED TOTAL entry).

- Backend functions (`get_monthly_mis_break_up`,
  `get_unit_wise_actuals_breakup`, `get_unit_wise_plan_budget`) must
  always return the real numbers, plus the flag.
- On the Operating Expenses Breakdown (page and export), a card with the
  flag set on its "Operating Expenses Breakdown" row gets **no table of
  its own**. Its real figures are **still counted in Total Foundation**.

Blanking the numbers in the backend once zeroed them out for every
consumer.

### 11. Trial Balance Check categories must match MIS

In `trial_balance.py`, `CATEGORY_COLUMNS` / `_HEAD_TO_CATEGORY` /
`_SUB_HEAD_TO_CATEGORY` decide which column a GL code lands in.

- **The TB side** (`_category_for_expense`) and **the MIS side**
  (`_get_mis_totals_by_unit`) must agree. Otherwise TB vs MIS shows false
  variances.
- **The unit drill-downs** (`_build_gl_code_table`,
  `_build_cost_center_breakdown`) must use the same set, so their totals
  add up to the Total column.
- **Grouping:**
  - Capital Expenses and COVID SUPPORT are whole-head columns.
  - Medical Expenses and Other Operating Expenses are folded into
    Operating Expenses as sub-heads.

### 12. Every budget total must come from the same row-matching rule

Budget Summary (`api/budget_summary.py`) used to drop `Finance Budget
Amounts` rows whose `type_of_expense_id` was empty, while Budget vs Actual
(`budget_actuals_combined.py`) matches by expense NAME and counts them, so
the full-year APU budget differed by about ₹19.9 Cr between the two (and
Budi's `get_budget_summary` vs `get_actuals_summary(month="march")`).
Budget Summary now resolves a missing id by name. If you add another budget
aggregation, check it against both: full-year total == YTD-through-March.

### 13. `frappe.get_doc("File", ...)` does not check permissions

`budget_import._read_rows` takes a client-supplied `file_url`. Without
`file_doc.check_permission("read")`, any logged-in user could have another
user's private upload parsed and echoed back in the preview. Check
permission (and the extension) before reading any `File` named by a request.

### 14. Enqueue per-user jobs with a `job_id` and `deduplicate=True`

`start_budget_template_generation` queues a 30-minute job on the `long`
queue. Without `job_id=f"budget_template_{user}", deduplicate=True`, a
double-click queues a second job that races the first on the same cache key.

## Frontend

- **`AppLayout.vue` loads on every page.** Load modals and panels with
  `defineAsyncComponent` (see the AI panel and Profile Settings). Pages are
  already lazy-loaded through the router; never import a whole page
  component statically. Watch `yarn build`'s warnings about chunks over
  500 kB.
- **Use `call` from `@/data/decrypt`, not frappe-ui's.** It decrypts the
  encrypted responses.
- **Number formats:** `formatCr` / `formatINR` (`data/budgetTotals.js`)
  and `formatCrDash` (`data/foundationConsolidatedData.js`). Reports share
  one "Show full numbers" switch via `provide('misShowFullNumbers')` on
  Monthly MIS.
- **Drill-down modals** get search and Excel/PDF export from
  `DrilldownSearch.vue` and `DrilldownExportButton.vue`.
  - A modal provides `exportPayload()`, which describes exactly the rows
    on screen.
  - Rows go through `matchesSearch()`, and while a search is active the
    TOTAL row adds up only the filtered rows.
  - Reuse these pieces for any new modal.
- **Reloads and the service worker.** `window.location.reload()` can race
  the PWA service worker into a second reload. A `beforeunload` guard in
  `PwaUpdatePrompt.vue` covers every plain `reload()` / `href` assignment.
  A new kind of navigation must still fire `beforeunload`.
- **Dark mode has three traps.** Check every new screen in dark mode.
  - *Hover/focus variants need their own `dark:` twin.* `bg-white
    group-hover:bg-white dark:bg-gray-800` still turns white on hover;
    add `dark:group-hover:bg-...`. (This made the Home tile icons flash
    white.)
  - *The `fc-*` colours in `tailwind.config.js` are fixed hexes.*
    `text-fc-blue-mid`/`-dark` are ~2:1 on a dark surface and
    `bg-fc-gt-col` is pale blue under light-grey `.fc-td` text, so
    `index.css` re-themes them under `[data-theme='dark']`. Add a new `fc-*`
    token there too.
  - *Native UI follows `color-scheme`, not Tailwind.* `index.css` sets it
    for dark, and `index.html` applies the saved theme before first paint
    (key `annual-budget-theme`, same as `data/theme.js`) so a reload
    doesn't flash white.

## Fixtures

`budget_mis/fixtures/*.json` together with `hooks.py`'s `fixtures = [...]`
is how Desk-configured content ships to every site. Today that is `App
Module Setting` and `AI Assistant Guide`. After editing those records in
Desk:

```bash
bench --site <site> export-fixtures --app budget_mis
```

- Child-table rows are included inside the parent's JSON.
- **`bench migrate` never deletes a record you remove from a fixture
  file.** Delete it on each site by hand in Desk, or with a patch.

## Workspaces

- **Hand edits don't sync.** Editing `budget_mis/main/workspace/*/*.json`
  by hand is **not** picked up by `bench migrate` if the Workspace
  already exists.
- **How to apply a change:** make the same edit in Desk's Workspace
  editor. Or delete that one Workspace record and run `bench migrate` to
  recreate it from the file.
- **Don't use
  `frappe.reload_doc(..., dt="Workspace", ..., force=True)`.** Twice, the
  next `bench migrate` treated the Workspace as orphaned and deleted it.
- **Recovering a deleted Workspace.** Load the JSON from its `Deleted
  Document` record, then `doc = frappe.get_doc(data)`. Set
  `doc.flags.ignore_links`, `ignore_permissions` and `ignore_validate` to
  `True`, then call `doc.insert(ignore_mandatory=True)`.

## Exports

| Export | Where |
|---|---|
| Monthly MIS (Excel / PDF / PowerPoint) | `monthly_mis_export.py` |
| Foundation Consolidated (Excel, intentionally contains `=SUM` formulas) | `export_reports.py` |
| ERP Actuals (Excel) | `erp_actuals.export_actuals_excel` |
| Any drill-down (Excel / PDF) | `drilldown_export.export_drilldown` |

**Checking a PDF export locally.** The local `wkhtmltopdf` is the
"unpatched Qt" build. It ignores `--disable-smart-shrinking` and `--zoom`,
so the Monthly MIS slides (laid out at 1280 x 720 px) render at about 75%
of the page there. Production's patched build fills the page. Don't
add a `zoom` to compensate. Judge layout by proportions, not by the empty
margin. The exports use Gill Sans MT (`EXPORT_FONT` /
`PDF_FONT_STACK` in `monthly_mis_export.py`). The server has no Gill Sans,
so the PDF falls back to the next font in the stack.

A new export that writes request or database text into a spreadsheet
must call `neutralize_formulas(wb)`. A PDF export must escape every
value, and must never put raw request data into a style or URL (see
[security.md](security.md)).


## Operating Unit passed as an int silently returned org-wide actuals

`Overview number cards settings` docs have numeric names (e.g. `157`).
`_resolve_operating_unit_name()` returned that int, and the AI tool handed it
to `get_combined_actuals_report(theme_names=...)`, whose `_to_list()` ignores a
non-string. The theme was dropped and **every Operating Unit returned the
organization-wide total**. The same internal call also never applied per-user
scoping (it only does on a genuine HTTP call), so a restricted user would have
seen a whole Operating Unit. `get_actuals_summary` (`ai/tools.py`) now calls
`_get_combined_actuals_by_theme([str(theme)], ..., scope_to_allowed_units=True)`
directly. Any new caller of a theme-based function must pass a `str` theme name
and scope explicitly.

## Budi report pages and amounts

- Budi shows FULL rupee amounts (Indian grouping), never crores: the Flow tools add a ready `<key>_inr` string (`flow._with_inr`), and the older panel's `DATA_HANDLING_RULES` say the same. Don't reintroduce `_cr` strings.
- `create_report` (ai/flow.py) / `api/budi_reports.py` / `pages/BudiReport.vue`: a report stores only its definition; figures are computed per VIEWER through `flow._group_rows` (scoped by `get_allowed_units()`, cache key carries the user). The role (System Manager / Finance MIS Admin, i.e. `is_finance_admin()`) is checked in the tool and on direct HTTP calls, not just by the page (trap #5).
- Budi's doctype/report reach is role-based (`ai/tools.py` `is_admin_tier`, `SECRET_DOCTYPES`): admin tier reads any non-secret doctype with `ignore_permissions=True` (READ only; writes stay on `ALLOWED_DOCTYPES`), everyone else is limited to budget_mis doctypes they have Frappe read permission on. Add any new credential-bearing doctype to `SECRET_DOCTYPES`.

## Mobile and type scale

- **Type scale** (rem, so it follows `--root-px`): caption 12px (`text-xs`,
  `text-p-*xs`), body 13px (`text-sm`/`text-base`, tables, cards, inputs),
  subhead 16px (`text-lg`), heading 20px, title 24px. Don't add one-off
  `text-[0.6875rem]`-style sizes. Inputs are raised to 16px only under
  `(pointer: coarse)` to stop iOS zooming on focus.
- **Never write `h-screen h-dvh` together.** Tailwind emits `.h-screen`
  after `.h-dvh`, so `h-screen` wins. Use `h-dvh` alone.
- Tailwind runs with `future.hoverOnlyWhenSupported`, so `hover:` classes
  don't stick after a tap. Plain-CSS `:hover` rules must be wrapped in
  `@media (hover: hover) and (pointer: fine)`.
- **CI** pins actions to their latest major (`gh release view --repo
  <owner>/<repo>`). Pass `github.event.*` values to `run:` steps through
  `env:`, never inline `${{ }}`.
