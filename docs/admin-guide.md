# Admin Guide (configuration)

For System Managers and Finance admins who keep the app's configuration
and master data correct. Most of these records are under **Settings &
Master Data** in the app, or in Desk.

## Master data

| Record | Purpose | Notes |
|---|---|---|
| **Unit** | A business unit (APET, APES, APU, …) | Matches the ERP `business_unit` code |
| **Cost Center** | Cost center, linked to its Unit (`set_id`) | The `cost_center` field holds the **ERP code** (`deptid`); the record name is separate |
| **Location Code** | Location, linked to its Unit | The `location_code` field holds the **ERP code** (`operating_unit`) |
| **Expenses** | Head / Sub Head / Type of Expense lines used by budgets and reports | Its **GL code Mapping** table decides which report line each GL code feeds. A GL code without a mapping is left out of every report. |
| **Expenses Line Items** | GL account master (code → description) | **Fetch Missing GL Codes** in its Desk list view pulls new GL accounts from PeopleSoft |
| **Financial Year List / Months List** | Filter options | |
| **Operating Units**, **Grant Division Details**, **State** | Groupings used by reports | |

## Card mappings (`Overview number cards settings`)

The cards decide which Unit / Cost Center / Location combinations make up
each Monthly MIS line, Area of Work and Operating Unit filter.

- **Every combination with ERP spending should be on a card.** Run
  **Combination Reconciliation** each month and map any combination it
  lists. Unmapped spending is missing from Monthly MIS.
- **A combination should be on only one card per table.** If it's on two,
  its spending is counted twice, and the Monthly MIS total won't match the
  Trial Balance Check MIS total.
- **Ignore Location Code In Reconciliation:** tick this on cards that are
  mapped by Unit + Cost Center only (for example Enablers).
- **Operating Expenses Breakdown** (Monthly MIS's last section, and the
  same section in the Excel / PDF / PowerPoint export) shows **only** the
  cards that have a combination-settings row with table **Operating
  Expenses Breakdown**:
  - **Order:** that row's Sequence ID sets the order of the cards.
  - **Sub item:** "Is this sub item" indents a card and leaves it out of
    the Total Foundation card.
  - **No cards tagged:** the section shows "No data available".
- **Hide number?** (`Combination of unit settings`) does different
  things depending on the table you set it on:
  - On the Monthly MIS Operating / Capital / Overall tables, it blanks
    that row's numbers, but they still count in the table's Total and
    Grand Total.
  - On an **Operating Expenses Breakdown** row, it hides that card's
    table, but the card's figures still count in the **Total Foundation**
    table.

  This applies on the page and in the exports.

Saving a card clears the server-side card cache automatically.

## Roles and user access

| Role | What it gives |
|---|---|
| **System Manager** | Everything: all units, all admin pages (Settings & Master Data, Foundation Consolidated, ERP Actuals, Combination Reconciliation, Data Import, Trial Balance Check), ERP Data and its settings |
| **Finance MIS Admin** | All units in every report (no unit restriction), but not the System Manager-only pages |
| **Finance Unit Coordinator** | Scoped to their units; their **Dashboard** tile opens Budget vs Actual |
| **Finance Field** | Scoped to their units; may run the Desk report *Consolidated Budget Unit* (limited to their own units) |

- **Finance user access** maps each user to the Units, Cost Centers and
  Location Codes they may see. Reports, exports, the Budget Import
  Template and the AI Assistant all follow it.
  - A user with no rows sees **no** figures - an empty list means no
    access, not full access.
  - System Manager and Finance MIS Admin aren't limited by it.
- **Adding a user:** create the User in Desk, give them a role, then add
  their Finance user access rows. Check what they see by asking them for a
  screenshot, or with Desk's *Login As* while developer mode is on locally.

## Home tiles (`App Module Setting`)

One record per Home tile. Open them under **Settings & Master Data → App
Module Settings**.

| Field | Use |
|---|---|
| Enabled, Label, Icon, Sort Order | Whether the tile shows, its name, icon and position (lowest first) |
| Is Sidebar Module | On: the tile opens a sidebar listing the rows of its table (record types or pages). Off: the tile opens one destination |
| Direct Item Type + target | Page (a page of this app), DocType (one record list) or URL (opens in a new tab, e.g. Help & Support) |
| Restrict by Role + Roles | Only these roles see the tile |

Hiding a tile doesn't protect the data behind it - the admin pages also
check the role on the server. App Module Setting is shipped as a fixture:
after changing it on localhost, re-export it so it reaches production
(see [developer-notes.md](developer-notes.md#fixtures)).

Shipped tiles today: Dashboard, Budget Summary, Budget vs Actual,
Foundation - Consolidated Budget (System Manager), Monthly MIS, ERP Actuals
(System Manager), Budget Import Template, Budget Import, Data Import
(System Manager), User Guide, Help & Support, Combination Reconciliation
(System Manager), Settings & Master Data (System Manager).

## Master Settings (singleton)

| Field | Use |
|---|---|
| App Title, App Logo | Branding in the top bar, sidebar and login page. With no logo, the built-in Foundation logo is used |
| Current Financial Year | Default financial year for the filters |
| Helpdesk URL | Where Help & Support points |
| Enable AI Assistant, Assistant Name, Daily Message Limit Per User | Turn Budi on/off, its name, and how many messages a user may send per day |
| API Base URL, Model, API Key | The AI provider the assistant calls |

## Monthly Adjustments and Opening Balance

- **Monthly Adjustment** (one per financial year + month): adjustment lines
  by unit, cost center, location and GL code, with method (Deletion, Profit
  on sale of assets, Inter entity rent, Inter-entity transfers, Capital
  Advance) and Add / Minus.
  - They're listed, year to date, in Trial Balance Check's Adjustment
    tables, where they explain the difference between the trial balance
    and MIS.
  - They're merged into the rows of the live **ERP Actuals** page.
  - They are **not** added to the actuals in Monthly MIS, Budget vs
    Actuals, the Dashboard or other reports (those read the stored ERP
    Data). See [reports.md](reports.md#where-budget-and-actuals-come-from).
  - Enter each month's adjustments in its own record. Entering two months
    in one record shows up as a doubled month in the drill-down.
- **Opening Balance** (per financial year): opening balances by unit and
  GL code. Trial Balance Check uses these for Capital Expenses.

## ERP Credentials (singleton)

| Field | Use |
|---|---|
| PeopleSoft username / password (Production, UAT) | Used by the sync, the ERP Actuals page and the GL sync. Rotate them if they're ever exposed. |
| ERP Actuals Sync Interval (minutes) | How old a stored period can get before the scheduled sync refreshes it (default 30) |
| ERP Actuals Cache Duration (minutes) | How long the ERP Actuals page reuses a live pull (default 15) |
| Testing Mode (+ duration) | Turns off login and encryption on `@guest_api` endpoints for Postman. Switches itself off after the set duration. **Keep it off in production.** |

## ERP Data

Open an **ERP Data** record to see a period's status, row count and last
fetch time. Click **Sync Now** to refresh it immediately. Check **ERP
Actuals Call Log** to see what each sync did. Details:
[erp-data-sync.md](erp-data-sync.md).

## Budget import

- **Import Templates** and the per-user template rows control what each
  user's Budget Import Template contains.
- **Budget Import Email Settings** (singleton) sets who gets the import
  confirmation email and what it says.

## AI Assistant

- **Master Settings** turns the assistant on or off and sets its name,
  daily message limit and provider (see above).
- **AI Assistant Guide** records hold the instructions the assistant
  follows. They're shipped as a fixture, so re-export after editing.
  Suggestions the assistant makes can be reviewed on the AI Guide Review
  page.

## Month-end checklist

1. Check the new month's ERP Data records exist and say Success (the sync
   creates them on its own).
2. Enter that month's Monthly Adjustments.
3. Run **Combination Reconciliation** for the month and map anything
   unmapped.
4. Open **Monthly MIS → Trial Balance Check**. Look into any unit whose
   Variance isn't explained by the Adjustment tables.

## Support (Helpdesk)

Users raise problems through **Help & Support**, which opens the TFSS
Helpdesk (`tech4socialsector.azimpremjifoundation.org/helpdesk`) in a new
tab. The in-app User Guide's *Help & Support* topic walks through raising
a ticket with screenshots. For this app, tickets use the project
**Budget & MIS - Foundation**, with a category of APP, Dashboard or
Reports. Access questions go to tech4socialsector@azimpremjifoundation.org.

When triaging a ticket about a figure, start with
[troubleshooting.md](troubleshooting.md).
