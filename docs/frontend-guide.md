# Frontend Guide

How the Vue app at `/budget-mis` is put together, and how to change it
safely. The code is in `frontend/src/`.

## Running and building

```bash
cd apps/budget_mis/frontend
yarn dev     # Vite dev server, proxied through bench
yarn build   # production build -> budget_mis/public/frontend/
```

- `yarn build` rewrites `budget_mis/www/budget-mis.html` (the page that
  hosts the app). Commit it with your source changes.
- `budget_mis/public/frontend/` is git-ignored; Frappe Cloud rebuilds it
  on deploy (the root `package.json` runs `npm install && npm run build`,
  so `package-lock.json` is what production uses; `yarn.lock` is for local
  work).
- Watch the build's warnings for chunks over 500 kB.

## The app shell

| File | Role |
|---|---|
| `layouts/AppLayout.vue` | Wraps every page: sidebar (only when a sidebar module is open), top bar, `<main>`, the AI panel. On phones it renders `MobileShell` instead. **Loaded on every page** - keep it light. |
| `components/TopNavbar.vue` | The top bar (see below) |
| `components/AppSidebar.vue` | The left sidebar of a sidebar module (today only Settings & Master Data) |
| `components/MobileShell.vue`, `MobileNav.vue` | Phone layout: header (logo, page title, theme switch) and a bottom bar with **Home, Budi, Search, Profile**. Search opens the same command palette as desktop (it also covers Settings & Master Data lists, so there's no menu drawer); Profile opens a bottom sheet with the account items. `MobileShell` mounts its own `AppCommandPalette` and `ProfileSettingsModal`, since `TopNavbar` isn't rendered on phones. |
| `components/PwaUpdatePrompt.vue` | Registers the service worker and applies updates |

### Top bar (`TopNavbar.vue`)

The design follows the Janadhikara app's header.

- **Height and look:** `h-[3.25rem]`, a bottom border, no shadow.
- **Brand:** when no sidebar is shown, the logo and app title sit on the
  left and link to Home. The logo is `h-8 max-w-[7.5rem]` - keep that size.
  With a sidebar open, the brand is in the sidebar header instead.
- **Breadcrumbs:** built by the `breadcrumbItems` computed from the route
  and `pageTitle`. One step per level, and **every step is a link**,
  including the current page:

  | Route | Trail |
  |---|---|
  | `DoctypeList` | Home / *module* / *list* |
  | `DoctypeForm`, `DoctypeNew` | Home / *module* / *list* / *record or "New …"* |
  | A page inside a sidebar module | Home / *module* / *page* |
  | Any other page | Home / *page title* |
  | `UserGuide` with a topic | Home / User Guide / *topic* |

  The *module* step only appears for a sidebar module and links to the
  module's first item (the same place its Home tile opens). The list label
  is the sidebar's label for that DocType. Hidden on Home.
- **Right side:** Search (opens the command palette, also Ctrl/Cmd+K),
  theme toggle, the Budi button (only when the assistant is enabled), and
  the account menu.
- **Account menu:** the trigger is a pill with the picture, first name
  and a chevron. The menu is a frappe-ui `Dropdown` with groups. The first
  group's `#group-label` slot is a tinted header with the picture, name,
  email and an access badge (*Administrator access* when
  `get_app_config.can_manage_settings`, otherwise *Finance user*); then Profile
  Settings and Go to Desk; Reload and Clear Cache; Logout. The sidebar
  footer has the same items (`AppSidebar.vue`'s `profileMenuOptions`) -
  keep both in step.

## The Home page

`pages/Home.vue` has two columns:

- **Modules (left half):** the role-filtered modules as wide list cards
  (standard 4.5rem icon on the left; name and a one-line description from
  `MODULE_BLURBS` on the right), under section headings from `HOME_GROUPS`
  (Reports, Budget Planning, Administration, Help), keyed by App Module
  Setting name. Two cards per row, three from 1600 px wide. A module not in
  any group is **not shown** on Home (add a new module's name to the right
  group); a group with no modules for the user is hidden.
- **Budget Pulse (right):** `components/HomeOverview.vue`. One call to
  `budget_vs_actual.get_combined_actuals_report` with **no unit**, which
  the server scopes to `get_allowed_units()` on a direct call - so the
  figures are always the user's own scope. The period is fixed: the
  current financial year up to the last completed month (no picker). From that one tree it builds
  the KPI cards, the by-head bars, the "Watch list" (sub-heads over
  budget) and "Where the money is going" (top sub-heads by spend). `filter_options.get_units` gives the
  scope chip (`restricted` flag) and the no-access state.
- On a phone the overview comes first, then the modules.

## Modules, Home tiles and the sidebar

Home tiles and the sidebar come from **App Module Setting** records,
returned role-filtered by `api/modules.get_app_modules` and loaded by
`data/modules.js`.

| Field | Meaning |
|---|---|
| `enabled`, `sort_order`, `label`, `icon` | Whether and where the tile shows |
| `is_sidebar_module` | On: the tile opens a sidebar of items (`doctypes` table). Off: a **direct** module, one destination |
| `direct_item_type` + `direct_page_route` / `direct_doctype_name` / `direct_url` | A direct module's destination: a Vue page, a DocType list, or an external URL (Help & Support) |
| `restrict_by_role` + `roles` | Hide the tile from everyone else. **This is only UI** - the endpoints must check the role themselves (developer-notes trap 5) |

- The router's `beforeEach` (`router.js`) resolves which module a route
  belongs to and calls `setActiveModule` / `clearActiveModule`. The
  sidebar shows only for a sidebar module; direct modules never get one.
- `findModuleByRoute` / `findModuleByPageRoute` (`data/modules.js`) map a
  route back to its module item; the breadcrumbs use them too.
- App Module Setting ships as a **fixture**. Re-export after editing it
  in Desk (`bench --site <site> export-fixtures --app budget_mis`).
- Don't give `get_app_modules` a `cacheKey` (developer-notes trap 9).

## Routing

- `router.js` lazy-loads every page (`component: () => import(...)`).
  Never import a page component statically elsewhere.
- Generic master-data routes: `/:doctypeRoute` (list), `/:doctypeRoute/new`
  and `/:doctypeRoute/:name` (form). The guard resolves the DocType from
  the module item and puts it in `route.meta.resolvedDoctype`; an unknown
  route goes Home.
- Not logged in → `/login?redirect=…`.

## Data layer (`src/data/`)

- **`decrypt.js`'s `call()`** - use it instead of frappe-ui's `call`: it
  decrypts the encrypted responses.
- **`useCall` and `cacheKey`** - only for responses that don't depend on
  the user's role or access (branding, doctype meta). A cache-keyed
  response is shown from IndexedDB on the next load before the fetch
  finishes.
- **Formatters:** `formatCr`, `formatINR` (`budgetTotals.js`),
  `formatCrDash` (`foundationConsolidatedData.js`), `fmtPct`
  (`monthlyMisData.js`).
- **Report builders:** `monthlyMisData.js` (Monthly MIS tables),
  `dashboardData.js` (utilization, tree totals), `budgetTotals.js`.
- **Shared state:** `activeModule.js`, `pageTitle.js` (set by pages for
  the breadcrumb and tab title), `theme.js`, `session.js`.

## Drill-down modals

- `BudgetDrilldownModal.vue` (most pages),
  `monthlyMis/TrialBalanceDrilldownModal.vue`,
  `monthlyMis/AdjustmentDrilldownModal.vue`.
- Each one uses `DrilldownSearch.vue` (search box, "x of y", TOTAL of the
  matching rows) and `DrilldownExportButton.vue` (Excel / PDF via
  `drilldown_export.export_drilldown`).
- A modal provides `exportPayload()` describing exactly the rows on
  screen; the export reproduces that, so a search also limits the export.
- Reuse these pieces for a new modal rather than writing another search
  or export.

## Lazy loading

`AppLayout.vue` and `TopNavbar.vue` are in the chunk every page loads.
Anything opened on demand (dialogs, panels) uses `defineAsyncComponent` -
see `AiAssistant` in `AppLayout.vue` and `ProfileSettingsModal` in
`TopNavbar.vue`. Large data modules (for example `userGuideContent.js`)
are imported dynamically where the shell needs them.

## The in-app User Guide

- **Content:** `data/userGuideContent.js`, one entry in `GUIDE_SECTIONS`
  per topic (`id`, `title`, `icon`, `summary`, `html`, and optionally
  `moduleName`, `systemManagerOnly`, a hero `image`). The page is
  `pages/UserGuide.vue`.
- **Icons in the text:** `${icon('name')}` at the start of a list item.
  Only names in `assets/lucide-icon-subset.json` render; an unknown name
  renders nothing. (`LucideIcon.vue` falls back to loading the full
  ~660 kB icon set for a name outside the subset - so when you use a new
  icon anywhere in the app, add it to the subset from
  `node_modules/lucide-static/icon-nodes.json`.) Check with:

  ```bash
  cd frontend/src && python3 -c "import json,re; d=json.load(open('assets/lucide-icon-subset.json')); print(sorted(set(re.findall(r\"icon\('([a-z0-9-]+)'\)\", open('data/userGuideContent.js').read()))-set(d)))"
  ```

- **Screenshots:** save under `assets/user-guide/`, import at the top of
  `userGuideContent.js`, and place with
  `<img src="${…}" alt="…" class="guide-inline-image" />`. Add
  `guide-inline-image-narrow` for a small image (a menu) so it isn't
  stretched to full width.
  - Take them at 1440 px wide in light mode, and crop to the part that
    matters; a full-page shot shrinks the text until it's unreadable.
  - Hide toasts ("The app is ready to work offline") before capturing.
  - Write a real `alt` text describing what the image shows.
  - Screenshots carry real figures from the site they were taken on, and
    any signed-in user can open an image by its URL. Use a site with test
    data, or blur amounts, if that matters.
- When a page changes, update its guide topic in the same pull request.

## Service worker and reloads

`window.location.reload()` can race the service worker into a second
reload when an update is waiting. A single `beforeunload` guard in
`PwaUpdatePrompt.vue` covers every plain `reload()` / `href` change. A new
kind of navigation that replaces the page must still fire `beforeunload`.

## Styling notes

- frappe-ui's text-size utilities carry their own font weight, so a plain
  `font-bold` next to `text-sm` can lose. Use a small dedicated class (see
  `.navbar-brand-bold` in `TopNavbar.vue`).
- Report table body cells use Gill Sans where the viewer has it
  (`.fc-td` in `index.css`), falling back to similar fonts.
- Dark mode: check new UI in both themes (toggle in the top bar).
