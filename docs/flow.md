# Frappe Flow (AI agents)

[Frappe Flow](https://github.com/frappe/frappe/tree/version-16/flow) is the
AI-agent framework built into Frappe from **v16.61**. This app adds a
read-only budget-analyst agent to it, named after Master Settings' **Assistant Name** (the same name Budi shows; "Budget Analyst" if that is blank). **Budi** (the assistant panel in
the Vue app, `ai/assistant.py`) is separate and unchanged.

## What the app adds

| Piece | Where |
|---|---|
| Tools (6, grouped): `get_context`, `get_figures`, `compare_units`, `create_report`, `browse_records`, `frappe_reports` | `budget_mis/ai/flow.py`, registered under `flow_tools` in `hooks.py` |
| Agent `budget_mis/<Assistant Name>` | `agents()` in the same file, registered under `flow_agents` |

- **Grouped tools.** The model carries 6 tool schemas, not 18: `get_context` (today / access / operating_units / operating_unit / data_freshness), `get_figures` (budget / actuals / line_items / monthly_mis), `compare_units` (table or chart per Unit, Operating Unit or head), `create_report`, `browse_records` (list_doctypes / meta / search / get) and `frappe_reports` (list / run). A selector argument (`topic`, `kind`, `action`, `view`) picks the behaviour; a wrong value returns an `error` naming the valid ones. The old per-purpose functions are plain helpers (`_budget`, `_actuals`, `_group_rows`...). The Report Builder agent (`studio_agent.py`) uses the same grouped tools. After changing the tool set, re-sync both agents (migrate or `agents()[0].sync()`), since an existing agent keeps its old tool list.
- **Thin wrappers.** Each tool wraps the matching Budi tool in
  `ai/tools.py` and reuses its description, so both assistants behave the
  same.
- **Flow-only tools.** `get_figures(kind='line_items')` (budget vs actual per line item under each head/sub-head, via `get_actuals_summary(include_items=True)`, which Budi's schema doesn't expose) and `get_context(topic='data_freshness')` (last ERP sync time/status for a month, from `ERP Data`; metadata only, no figures).
- **Cached.** `get_figures(kind='budget')` is cached for 2 minutes per user (key includes the session user, so scoping is never shared). Monthly MIS and actuals are already cached underneath.
- **Read-only.** Budi's `create_record`, `update_record`,
  `export_to_excel`, `propose_guide_point` and `list_users` are **not**
  exposed.
- **Access-scoped.** Flow runs every tool as the session's owner, and the
  Budi tools scope by `frappe.session.user` (`get_allowed_units()`). A
  restricted user only gets their own units.
- **Crores are pre-formatted.** Amount results carry a ready-made `<key>_cr`
  string (`_with_inr`, full rupees with Indian grouping, e.g. `₹2,96,00,54,013`) and the agent is told to quote it and never to use crores. In testing the model converted rupees to crores wrongly on its own (₹2,960 Cr came out as ₹29.60 Cr).
- **Short, Flow-specific instructions.** `INSTRUCTIONS` in `flow.py` (about 3 KB) replaces Budi's prompt (about 21 KB: the whole AI Assistant Guide), which was mostly Budi-only (create/update records, `propose_guide_point`, backend notes) and told the model to ask for a month, contradicting Flow's default. Tool descriptions and argument hints are short too. Together the fixed prompt sent on every model round trip fell by about two thirds. Edits to the AI Assistant Guide no longer reach the Budget Analyst: change `INSTRUCTIONS` instead.
- **Asks when unsure.** `INSTRUCTIONS` has a "Clarifying" section: the agent asks the user one short question when a request is genuinely ambiguous (units, month, metric, head), but not where a default applies ("so far", "across the units"), and after two failed tool calls it stops and says what it needs instead of trying other tools.
- **Tables and charts.** Flow's chat renders Markdown (tables, code blocks) but cannot draw graphics, and a tool cannot inject a chart widget. Tables come from the model, per the instructions. `compare_units(view='chart')` builds a block-character bar chart (in a code block) plus a Markdown table for budget vs actual or utilization per Unit, Operating Unit or head. It fetches the figures itself (`compare_units(view='table')` shares the code): when the model copied numbers into a chart tool it got them wrong. Results are cached 5 minutes per user (the key carries the session user).

## Opening it from the Vue app

Frappe adds Flow's **launcher** script to `/budget-mis` pages (this app lists
`/budget-mis` in `add_to_apps_screen`), but only for users who may use Flow.
The script defines `window.flow`, and `frontend/src/data/flow.js` uses that
as the permission check.

| Where | How |
|---|---|
| Top bar (desktop) | **<Assistant Name> Flow** button, next to the assistant's own button |
| Anywhere | **Ctrl/Cmd + I** toggles the panel |
| Search palette | "Ask <Assistant Name> (Flow)" |
| Phone | Profile sheet → "<Assistant Name> (Flow)"; the panel opens full screen |

- **What a click opens:** Flow's chat panel beside the page, on a Budget
  Analyst chat.
- **Click outside closes it.** `data/flow.js` listens for `pointerdown` on the page and calls `window.flow.toggle()` when the panel is open. Flow's launcher exposes no "is open" or "close", so the open state is read from the `<flow-launcher>` shadow DOM (`.panel[inert]`). Clicks inside the panel, on the Flow buttons, and inside dialogs/menus/popovers (`KEEP_OPEN_SELECTOR`) are ignored. If Flow's launcher changes its internals, this check is the thing to update. Budi's own panel (`AiAssistant.vue`) is deliberately not click-outside-to-close.
- **Which chat:** it starts one through
  `frappe.flow.api.api.create_session` the first time, then reuses it
  (remembered in the browser as `budget-mis:flow-session:<agent>`).
- **Who sees the entry points:** no one else. Users without Flow access
  never get the launcher, so none of these appear for them.

## Naming

The agent, the panel's chat title and every entry point use Master Settings' **Assistant Name**
(`flow_agent_name()` in `ai/assistant.py`; `get_assistant_config` returns `flow_agent` and
`flow_name` to the Vue app). Both assistants share the name, so entry points say
"<name> (Flow)" to tell them apart.

Flow refuses to rename a code-owned agent or one with chats, so changing the Assistant Name
creates a **new** agent (on saving Master Settings, `sync_agent_name`; or on the next migrate)
and `adopt_previous_agent` copies the old one's enabled state, model and Roles to it, then
disables the old one. Its chats stay readable in Flow. Each name has its own remembered
chat in the browser, so users start a fresh chat after a rename. Delete disabled old agents
in Desk when no longer needed.

## Who can use it

To limit the Budget Analyst to some roles, open the Flow Agent in Desk and set its **Roles** (empty = every Flow user). Sync never overwrites that field.

Only **System Managers** and users with the **Flow User** role (created by
Flow) can open `/flow`. Give Flow User only to people who should use it.
Flow's own built-in assistant (`frappe/Flow`) can do anything its user can
do, including running Python code once the user approves it.

## Setup on a site

1. Frappe must be **v16.61 or later** (`frappe.flow` exists).
2. Start the Flow server (a daemon shared by the bench):
   `bench flow-server setup` (first time), `bench flow-server status`.
   Nothing restarts it after a reboot or crash: run
   `bench flow-server start`, or put `bench flow-server serve` under
   Supervisor in production (see Flow's README). On the dev bench the
   `Procfile` has a `flow:` line (`FLOW_SERVER_MANAGER=supervisor bench
   flow-server serve`), so `bench start` runs it and replaces a detached
   one. The first run sets `flow_server_manager` to `supervisor` in
   `common_site_config.json`; after that, `bench flow-server start` only
   waits for the process manager, so start the bench rather than the daemon.
3. Add a model. Either open `/flow` and follow its setup, or in Desk add a
   **Flow Provider** (API key) and a **Flow Model**. Localhost uses
   OpenRouter with `google/gemini-3.1-flash-lite`, the same as Budi
   (model "Gemini 3.1 Flash Lite").
4. Run `bench --site <site> migrate`. This syncs the tools and creates the
   Budget Analyst agent. `agents()` returns nothing until a Flow Model
   exists, so run migrate again after adding the first model.
5. Open `/flow`, pick **budget_mis/<Assistant Name>**, and ask, for example,
   "What is the budget and actual spend up to October 2026-27?".

After changing `flow.py` (instructions, tools), run `bench migrate` again,
or `budget_mis.ai.flow.agents()[0].sync()` from a console.

## Production

Production (Frappe Cloud) needs the same three things:

- a Frappe version of 16.61 or later;
- the Flow server running;
- a model set up on the site.

Until then the `flow_*` hooks are inert. Only Flow reads them, so nothing
imports `flow.py` on an older Frappe.

- **Report pages (System Manager and Finance MIS Admin only).** `create_report` saves a `Budi Report` (a definition only: group by, metric, month, names; no figures) and returns a link to the Vue page `/budget-mis/ai-report/<name>` (`pages/BudiReport.vue`: Chart.js bar chart plus a table in the app's `.fc-table` colours, full rupee numbers). Other roles get `allowed: false` and the agent falls back to the text chart. The role is enforced in the tool AND in `api/budi_reports.py` (`get_report`/`list_reports`, on a direct HTTP call), and the figures are computed for whoever is VIEWING, so a report opened by a restricted user never shows the creator's wider numbers. The `Finance MIS Admin` role (the app's own `is_finance_admin()` admin role, never created before) is created by the `create_finance_admin_role` pre-model-sync patch. The Flow chat's own Markdown tables can't be restyled from this app (Flow renders them in its own island), so the colour pattern lives on the report page.
- **First name.** The agent instructions are Jinja, filled in per user by Flow (`full_name` is in the context): `__INSTRUCTIONS__` greets the user by first name. The older Budi panel does the same from `assistant._addressing_rule()`.

- **Data access by role.** System Manager and Finance MIS Admin (`tools.is_admin_tier()` = `is_finance_admin()`) may read ANY doctype (`browse_records`) and any report they can open (`frappe_reports`). Everyone else gets only budget_mis doctypes (modules Main/Master/Child) that their own Frappe permissions allow. For every role: `SECRET_DOCTYPES` (credentials, provider keys, user/role/permission tables) are never readable, Password fields are stripped, and writing is still limited to `ALLOWED_DOCTYPES`. Frappe's own report checks still decide who may run a given report, so a Finance MIS Admin who isn't a System Manager gets the reports their roles allow.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Panel shows "Live updates are unavailable for this conversation", and answers stay on "Working" or arrive very late | The panel's socket.io connection was refused. It joins the relay under `window.site_name`, which `www/budget_mis.py` puts in the page's boot data. Without it the panel used the browser's hostname (e.g. `127.0.0.1` for the site `localhost`), the relay refused it, and the panel fell back to slow polling. Also check the bench's socketio process is running. |
| Answers are slow | Each model round trip costs a few seconds. The actuals and Monthly MIS tools default to the current year up to the last completed month, so "so far" questions don't need a separate `get_context(topic='today')` call first. Typical: about 10 s for a first question, about 5 s for a follow-up. A faster model on the Flow Agent helps further. |
| Chat says "flow server unreachable: ConnectionError: [Errno 111] Connection refused" | The Flow daemon died and left a stale `flow-server/flow.sock`. `bench flow-server status`, then `bench flow-server start` (or restart `bench start`, which runs it via the Procfile `flow:` line). |
| Same error keeps coming back minutes after `bench flow-server start` | The daemon was started from an AI-agent/IDE shell: its sandbox kills everything in its process scope when the turn ends, even a detached daemon. Start it from your own terminal (`bench start`, via the Procfile `flow:` line) or under its own unit: `systemd-run --user --unit=budget-flow-server -p WorkingDirectory=<bench> --setenv=FLOW_SERVER_MANAGER=supervisor bench flow-server serve`. Stop that unit (`systemctl --user stop budget-flow-server`) before using `bench start`. |
| The Flow button isn't shown | The user isn't a System Manager or a Flow User, Flow has no model yet, or the Flow server isn't running (`bench flow-server status`). |
