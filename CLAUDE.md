# Budget MIS: notes for Claude Code

Budget MIS is a Frappe app (`budget_mis/`) with a Vue 3 single-page frontend
(`frontend/`, frappe-ui + Vite + Tailwind) served at `/budget-mis`. Read
`docs/architecture.md`, `docs/developer-notes.md` and `docs/frontend-guide.md`
before larger changes.

This file covers the Home page rework on branch `hrishidash`: what it does,
where the code is, the decisions behind it, and how to work on it.

## What changed

The old Home page and the separate Budget Dashboard are gone. **Home is the
Explore page** (`/budget-mis/home`); `/budget-dashboard` redirects to it.
Modules moved into a **Modules** menu in the top bar (and the phone bar).

Top to bottom, the page is:

1. **Perspective** switch: Organisation, Geography, Programme expense, Time.
   Each is an ordered list of levels:
   - Organisation: Operating Unit → Sub Operating Unit → State → Location → Cost Center
   - Geography: State → Location → Sub Operating Unit → Cost Center
   - Programme expense: Head → Sub Head → Type of Expense → Sub Operating Unit
   - Time: Quarter → Month → Sub Head → Type of Expense
2. **Period**: year, then YTD / Month / Range, and a Full numbers switch.
3. **Number cards**, one per level: click the count to list that level, or
   Filter to choose values. **Clear all filters** is always shown.
4. **Figures**: one compact strip of 8 that wraps by itself:
   Budget, Actual, Utilisation, Left to spend (or Over budget), Last year
   (actual, same months, with % change), Year budget, Year used, Year unspent.
   Clicking one opens its breakdown with **Break down by** (Operating Unit,
   Sub Operating Unit, State, Head, Sub Head, Type of Expense, Month,
   Location, Cost Center).
5. **The level table** (with a Total row). A row opens its **record**.
6. Month by month, and GL codes (actuals only) in a record.

A **record** is a large popup: figures (not clickable), a breakdown with the
same full Break down by list (starting on the next level of the page's
perspective), month by month and GL codes. A row in it opens that row's own
record; Back steps back. The drill is two clicks deep by design: choose,
click, full detail.

## Data rules

- **States** come from Monthly MIS's state tables (`STATE_TABLES` in
  `dashboard_explorer_core.py`): a row's state is the first matching card in
  those tables, **only if the card is named after a State record**. Everything
  else (central work, Core School, unmatched rows) is **"Non State based"**,
  always listed below every state.
- **Sub Operating Unit**: the first match of
  1. Monthly MIS's break-up tables (`SUB_OU_TABLES`: District Institutes,
     Azim Premji Schools, University campuses, Health areas of work, Enablers,
     Livelihoods), then
  2. the sub-item overview number cards under the operating unit's own card
     (`sub_item_entries`, a sub-item covers the cards nested under it), then
  3. none: the page shows the operating unit's name.
- State and sub operating unit travel as **one index** per row
  (`PairFinder`: `state * len(sub_ous) + sub`), so the GL lookup takes
  `[entry, index]` pairs unchanged. The frontend splits it in
  `explorerData.js` `decode()`.
- **Location / Cost Center labels** are "Description (code)": first the
  description saved on the card settings' grouping rows, then the Cost Center
  / Location Code masters, then the bare code. Both masters are
  autoincrement, so names are compared as strings.
- Adjustments are not on Home (a System Manager view, not for leadership).
- Months and quarters always keep calendar order; other lists sort by value.

## Design rules (from the product owner; keep them)

- **No judgements in figures**: no on-track bands, no good/bad colours, no
  verdict labels, no forecasts or "needed per month". Plain facts only.
- Comparisons must say what they compare ("Actual 2025-26", actual vs actual
  for the same months).
- No highlights, no charts on Home. Space is premium: compact, mobile-first.
- Plain, short labels. Every table gets a Total row.

## Where the code is

| What | File |
|---|---|
| Endpoints `get_explorer_data`, `get_explorer_gl_breakup`, `check_parity` | `budget_mis/api/dashboard_explorer.py` |
| Pure logic (entries, `StateFinder`, `PairFinder`, `aggregate`, `gl_breakup`) | `budget_mis/api/dashboard_explorer_core.py` |
| Tests (no Frappe needed) | `budget_mis/tests/test_dashboard_explorer_core.py` |
| Facets, perspectives, decode, URL state | `frontend/src/data/explorerData.js` |
| Page: filters, number cards, level table | `frontend/src/components/explorer/ExploreTab.vue` |
| Figures, record breakdown, month by month, GL codes | `frontend/src/components/explorer/ExploreSummary.vue` |
| Figure breakdown and record popups | `frontend/src/components/explorer/ExplorePopups.vue` |
| Modules menu | `frontend/src/data/moduleMenu.js`, `TopNavbar.vue`, `MobileNav.vue` |
| Styles (`.tfss` scope, `--t-*` variables) | `frontend/src/styles/tfss.css` |
| User guide text (Home section) | `frontend/src/data/userGuideContent.js` |

The payload is cached in Redis for 5 minutes under
`budget_mis:explorer6:{fy}:{scope}`. **Bump the version number whenever the
payload shape or labels change**, or users see stale data for 5 minutes.

## Working on it

- Python tests: `python -m unittest budget_mis.tests.test_dashboard_explorer_core`
- Python lint: `ruff check` and `ruff format` (tabs, per `pyproject.toml`).
- Frontend: `cd frontend && yarn build`. Format changed files with
  `prettier@2.7.1`; lint JS with `eslint@8.44.0`. Don't reformat
  `userGuideContent.js`, `main.js`, `router.js` or `AppShellSkeleton.vue`
  wholesale (they weren't prettier-clean before; edit text only).
- After a build, `frontend/auto-imports.d.ts` may change: restore it.
  `components.d.ts` changes are real.
- Several files use CRLF line endings; keep them as they are.
- On a site, compare totals with Monthly MIS / Budget vs Actuals:
  `bench --site <site> execute budget_mis.api.dashboard_explorer.check_parity --kwargs "{'financial_year': '2026-27'}"`

## House rules

- Use mock data locally; never real or production data on a dev machine.
- The repo is public: no credentials, `site_config.json`, `.env`, or
  exploitable details in commits, PRs or issues.
- Commits and PRs go under the developer's own name.

## Open ideas

- Enablers is one sub operating unit; its function cards could be split out.
- Restyle the other dashboards (e.g. `BudgetDrilldownModal.vue`) the same way.
- Retake the user guide screenshots for the new Home page.
