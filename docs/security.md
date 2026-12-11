# Security

## Access-control model

| Layer | How it works |
|---|---|
| Login | Frappe sessions (email + password, optional OTP, optional Office 365 SSO via Social Login Key). `/login` is served by the Vue app. |
| Roles | **System Manager** and **Finance MIS Admin** are "finance admins": they see all units (`is_finance_admin`). Other users are scoped. |
| Data scope | `Finance user access` maps a user to Units / Cost Centers / Location Codes. `get_allowed_units()` / `get_allowed_cost_centers()` / `get_allowed_location_codes()` return `None` (unrestricted) or a list (only these; `[]` means nothing). |
| Admin-only features | Trial Balance Check, Combination Reconciliation, ERP Actuals, Data Import, Foundation Consolidated and Settings & Master Data. Their tiles are hidden by `App Module Setting.restrict_by_role`, **and** their endpoints check the role on the server. |
| Doctype permissions | Financial and configuration doctypes (ERP Data, ERP Credentials, Opening Balance, Monthly Adjustment, ERP Actuals Call Log) are System Manager only, so they can't be read through `/api/resource/...` by anyone else. |
| Responses | Endpoints decorated with `@guest_api` are AES-GCM encrypted in transit (`response_crypto.py`) when called directly over HTTP. The key is **not in any source or JS bundle**: it comes from `site_config.json` (`budget_mis_response_key`, 64 hex chars; if unset it is derived per site from the site's `encryption_key`) and is handed to logged-in browsers by `get_response_key` (login required, `no-store`). Rotate with `bench --site SITE set-config budget_mis_response_key $(openssl rand -hex 32)`; open tabs re-fetch it on reload. This still only hides data from the Network tab of someone who is already logged in. It is **not** access control. |
| Data at rest | `ERP Data.response_json` is encrypted with the site's own `encryption_key` (from `site_config.json`; never sent to the browser). |
| CSRF | `www/budget_mis.py` puts the session CSRF token into the page (`no_cache = 1`); `fetch()`-based calls send `X-Frappe-CSRF-Token`. |

### `@guest_api`

`@guest_api` registers an endpoint with `allow_guest=True` (so Frappe dispatches
to it) and then calls `require_login()`, which **always** rejects guests. There
is no testing or bypass mode. To call an endpoint from Postman, send an API
key/secret (`Authorization: token <key>:<secret>`) for a real user; responses
to direct calls are AES-GCM encrypted. Endpoints that also check System Manager
or unit scope enforce them for every user, including via `/api/v2/method/...`.

## Checklist for a new or changed endpoint

1. **Login.** Use `@guest_api` or `@frappe.whitelist()`. Never use
   `allow_guest=True` unless it really is public. Today only the SSO
   provider list, branding and the PWA manifest / service worker are.
2. **Role.** If the page is admin-only, check `"System Manager" in
   frappe.get_roles()` on a direct call (`is_direct_http_call(fn)`). A
   hidden menu entry is not enough.
3. **Data scope.** If it returns unit / cost-center / location-scoped
   figures, apply `require_unit_access()` / `get_allowed_units()` on a
   direct call:
   - treat `None` and `[]` correctly;
   - when it wraps another endpoint, scope its **own** output.
4. **Cache keys.** Build them **after** scoping (developer-notes trap 3).
5. **SQL.** Use the ORM (`frappe.get_all`, `frappe.db.get_value`). If raw
   SQL is unavoidable, pass values as parameters, never through
   f-strings.
6. **Input.** Cast numbers with `int()` / `flt()`, check enum-like values
   against an allowed set, and cap list sizes.
7. **Writes.** Check `frappe.has_permission` or the role. Don't use
   `ignore_permissions=True` on user-supplied data.

### Helpers

- `require_system_manager_on_direct_call(fn)` (`utils.py`): use at the top
  of an admin-only endpoint (or in a caching decorator, **before** the
  cache lookup).
- `_force_scope_to_allowed_units`: when a public endpoint builds its result
  from other endpoints' functions (e.g. `export_monthly_mis`), it passes
  its own `is_direct_http_call(...)` result down so the inner calls scope
  to the caller's units.
- Desk Script Reports open to non-admin roles must filter by
  `get_allowed_units()` themselves; report roles don't scope data.

## Audit, November 2026

Every whitelisted endpoint was reviewed against the checklist above. Found
and fixed:

| Finding | Fix |
|---|---|
| `export_monthly_mis` returned Foundation-wide figures to restricted users (the page itself was scoped) | Scopes every data call to the caller's units |
| Foundation Consolidated data endpoints (`get_*_page_data`, `get_headcount_with_plan_data`, `get_actuals_quarter_and_month_breakup`) had no role check, so any user could read them; a cached result was also returned before any check | System Manager only on a direct call, checked before the cache |
| `erp_actuals.get_actuals_from_erp_month_wise` returned raw, unscoped PeopleSoft rows to any user (and a live ERP call on a cache miss) | System Manager only on a direct call |
| `get_unit_wise_plan_budget` (Dashboard) and `get_unit_wise_actuals_breakup` returned every unit's budget | Scoped to the caller's units on a direct call |
| Consolidated Budget Unit Desk report (role Finance Field) returned any unit's budget | Limited to the user's own units |

Checked and fine: the `erp_actuals` / `grouped_actuals` / `adjustments`
endpoints (scoped via `_scope_rows_to_allowed_units`), budget import and
template download, AI assistant and guide review, drill-down export,
`export_reports.*` (they only format data the browser sends), raw SQL
(parameterised), `v-html` uses (escaped), no secrets in the repo.

Accepted: `number_card_settings.*` return card configuration (which units
make up each card, no amounts) to any logged-in user; the Dashboard needs it.

## Exports

| Risk | Rule |
|---|---|
| Spreadsheet formula injection | openpyxl saves any text starting with `=` as a live formula. Call `neutralize_formulas(wb)` (`drilldown_export.py`) before saving any workbook that contains text from the request, the ERP or the database. `export_reports.py` writes `=SUM` formulas on purpose and handles its own text. |
| HTML / PDF injection | Escape every value (`html.escape`) before building PDF HTML. |
| SSRF through PDF | wkhtmltopdf fetches remote URLs (Frappe disables JavaScript and local file access, but not network). Never put request data into `style`, `src`, `href` or CSS `url()`. The drill-down export only accepts `#hex` colours (`_safe_color`). |
| Size | Cap the number of rows (drill-down export: 20,000). Frappe rejects request bodies over 25 MB. |

## Secrets

- PeopleSoft credentials live in **ERP Credentials** as Password fields,
  read with `get_decrypted_password`. Never log them or return them.
- Never commit `site_config.json`, `.env` files, tokens or passwords. If
  a credential is ever pasted into a chat, an issue or a commit, rotate
  it.
- The browser-side response key in `response_crypto.py` is public by
  design. Don't reuse it for anything secret.

## Reporting an issue

Raise it through the Helpdesk (see the in-app User Guide, *Help &
Support*), or email tech4socialsector@azimpremjifoundation.org. Don't
post details of an exploitable issue in a public place.
