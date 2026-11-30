# Deployment Guide

## Environments

| Environment | Where | Branch |
|---|---|---|
| Local development | Your bench (for example site `localhost`) | `develop` |
| Production | `budgets-mis.m.frappe.cloud` (Frappe Cloud) | `main` |

Production can only be changed through **deploy + migrate**. Records
someone edits in Desk on localhost do not reach production unless they
are in a fixture or a patch.

## Release flow

1. Work on `develop`. Commit and push it.
2. Before raising the pull request:
   - `cd frontend && yarn build`: commit the rebuilt
     `budget_mis/www/budget-mis.html` along with your source changes;
   - `ruff check budget_mis` passes;
   - open the pages you changed and check them in the browser;
   - re-export fixtures if you changed App Module Setting or AI Assistant
     Guide records (`bench --site <site> export-fixtures --app budget_mis`);
   - check any new endpoint against [security.md](security.md).
3. Raise a pull request **develop → main**. Describe what changed and
   anything that has to be done by hand after deploying.
4. An admin reviews and merges into `main`.
5. In Frappe Cloud, deploy the new `main`. The deploy runs `bench
   build` (the frontend) and `bench migrate` (doctype changes, patches and
   fixtures).

### How production builds the frontend

The app's root `package.json` runs `cd frontend && npm install && npm run
build` during `bench build`. Two consequences:

- Production installs from **`frontend/package-lock.json`**, not
  `yarn.lock`. When you add or upgrade a frontend dependency, update the
  lock file too (`npm install` in `frontend/`), or production may build
  with different versions than you tested.
- The build must pass on a clean checkout. Run `yarn build` before raising
  the pull request; a build error stops the whole deploy.

## After deploying

- Open `/budget-mis` and sign in. Check Home, Monthly MIS (including the
  Trial Balance Check tab, as a System Manager), Budget vs Actuals and one
  drill-down export.
- Check the scheduler is enabled on the site. The ERP Data sync depends on
  it.
- Do any manual steps listed in the pull request.

Doctype changes apply on their own. Removed fixture records do not (see
below).

## Things a migrate does **not** do

| Situation | What to do |
|---|---|
| A record removed from a fixture file (for example an old App Module Setting tile) | Delete it on the site in Desk, or ship a patch (`budget_mis/patches.txt` + `budget_mis/patches/*.py`) |
| A hand-edited Workspace JSON for a Workspace that already exists | Make the edit in Desk's Workspace editor, or delete that Workspace record and migrate again (see developer-notes.md) |
| New ERP Data periods for a new site | Run the backfill (`erp_data_backfill.run_backfill`) once |
| Master data / mappings | Enter them on that site; they are not fixtures |

### Old Trial Balance Check tile

The old **Trial Balance Check** Home tile (`App Module Setting:
trial_balance_check`) stayed on production after it was removed from the
fixture. The patch `budget_mis.patches.remove_trial_balance_check_tile`
deletes it on the next migrate. Trial Balance Check is a tab inside Monthly
MIS.

## Rolling back

- **Code:** revert the merge commit on `main` and deploy again.
- **Doctype changes** that dropped columns or data can't be undone by
  reverting code. Back up the site in Frappe Cloud before deploying a
  risky schema change.

## Git notes

- Commit-message style: `Fix : <summary>`, followed by bullet lines.
- Never commit `site_config.json`, credentials, `.env` files or build
  output other than `www/budget-mis.html`. `public/frontend/` is
  git-ignored.
