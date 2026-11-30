# ERP Data Sync

Reports never call PeopleSoft while a user waits. Actuals and trial balance
are copied into the **`ERP Data`** doctype ahead of time, and every report
reads that copy.

## The `ERP Data` record

- **One record per period and type.** The record name is
  `"<fiscal_year>-<period:02d>-<data_type>"`, for example
  `2026-07-Actuals` or `2026-07-Trial Balance`.
  - `fiscal_year` is the ERP's year (2026 means FY 2026-27).
  - `accounting_period` runs 1 = April … 12 = March.
  - `data_type` is `Actuals` or `Trial Balance`.
- **`response_json` is the raw PeopleSoft response, gzip-compressed and
  then encrypted** with the site's own `encryption_key`
  (`frappe.utils.password.encrypt`). Compression is required: a raw
  period is about 6 MB, more than MySQL's `max_allowed_packet` allows.
  Encryption means a database dump alone does not expose the figures.
- **Status, row count and last-synced time are stored alongside.**
  Permissions are System Manager only.
- **Reading** goes through `erp_data.get_actuals_data()` /
  `get_trial_balance_data()`. There is **no live fallback**: a missing
  period returns `status: "failed"` with a clear message, and the page
  shows it.

## How records are filled

| Path | Entry point | When |
|---|---|---|
| Scheduled sync | `erp_data_sync.refresh_erp_data` (cron every 5 min) | Refreshes only the periods older than **ERP Credentials → ERP Actuals Sync Interval (minutes)** (default 30), and creates the current period when a new month starts |
| One-time backfill | `bench --site <site> execute budget_mis.api.erp_data_backfill.run_backfill` | A new site, or to rebuild everything |
| Manual | **Sync Now** button on an `ERP Data` record (`erp_data_backfill.sync_now`, System Manager only) | Pull one period again immediately |

Which periods the sync covers (`_BACKFILL_PLANS`):

- **Actuals:** the current financial year and all of the previous one,
  because Monthly MIS shows year-over-year figures.
- **Trial Balance:** the current financial year only.

## Hard constraint: one PeopleSoft request at a time

PeopleSoft cannot handle several heavy queries at once. Overlapping
requests time out or fail. To prevent that:

- **One shared lock.** Every fetch path (scheduled, backfill, Sync Now)
  takes the same Redis lock (`_SYNC_LOCK_KEY`, 20-minute TTL), and runs
  strictly one period at a time.
- **Skipped ticks are harmless.** A scheduled tick that can't get the lock
  just returns; the next tick catches up.
- **Sync Now while busy.** If a sync is already running, Sync Now refuses
  with a "sync in progress" message rather than queueing.
- **Lock TTL.** The TTL has to be longer than the slowest real run. If you
  add more periods or data types, raise it, or the lock can expire under a
  run that's still going and let a second run start.

## Logging

Every real PeopleSoft call is written to **`ERP Actuals Call Log`**: type,
period, status, duration and error. The log is kept for 30 days. Check it
first when data looks stale or a sync fails.

## The ERP Actuals page is different

The **ERP Actuals** page (System Manager) still calls PeopleSoft live
(`erp_actuals.get_actuals_from_erp_month_wise`), so users can see raw
rows on demand:

- Results are reused for **ERP Credentials → ERP Actuals Cache Duration
  (minutes)** (default 15) via `cache_with_single_flight`, so only one
  request goes to PeopleSoft for each period while the cache is cold.
- That lock's TTL (`LOCK_TTL_SEC` in `helper.py`) must be longer than the
  slowest PeopleSoft response (about 90-120 s). See
  [developer-notes.md](developer-notes.md) trap 7.

## Troubleshooting

| Symptom | Check |
|---|---|
| Page says "No ERP Data record ... hasn't been backfilled/synced" | The period has no record. Run `sync_now` for it, or the backfill. Is the scheduler running? (`bench --site <site> scheduler status`) |
| Figures look out of date | The record's last-synced time; the sync interval setting; recent failures in ERP Actuals Call Log |
| Sync failing | ERP Credentials username / password; PeopleSoft availability; the error message in the call log |
| Sync Now says a sync is in progress | Wait for the running sync to finish (at most the lock TTL) |
