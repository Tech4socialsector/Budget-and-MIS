# Budget & MIS - Developer Documentation

This folder is for developers and administrators working on the
`budget_mis` app. End-user help lives in the app itself, at
`/budget-mis/user-guide`; its source is
`frontend/src/data/userGuideContent.js`.

| Document | What's in it |
|---|---|
| [setup-guide.md](setup-guide.md) | Local environment from scratch: bench, site, frontend, ERP credentials, first backfill |
| [architecture.md](architecture.md) | Data flow, backend modules, doctypes, frontend structure, scheduled jobs |
| [erp-data-sync.md](erp-data-sync.md) | How actuals and trial balance get from PeopleSoft into the app, and how to operate it |
| [developer-notes.md](developer-notes.md) | Conventions and known traps - **read before changing code** |
| [security.md](security.md) | Access-control model and the checklist for every new endpoint or export |
| [deployment-guide.md](deployment-guide.md) | Branches, pull requests, Frappe Cloud deploy and post-deploy checks |
| [admin-guide.md](admin-guide.md) | Configuring master data, card mappings, user access, ERP settings and the AI Assistant |

## Keeping these docs current

- When you add a page or change how one works, update its section in
  `frontend/src/data/userGuideContent.js`. If a new page needs a
  screenshot, save it under `frontend/src/assets/user-guide/`.
- When you find a new trap (a bug that could easily happen again), add it
  to [developer-notes.md](developer-notes.md) with what went wrong and the
  rule that prevents it.
- When you add an endpoint or export, check it against
  [security.md](security.md).
