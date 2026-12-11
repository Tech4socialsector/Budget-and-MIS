"""Pure aggregation for the Dashboard's Explore tab (no frappe import).

The Explore tab lets a user look at the same figures from several sides
(Operating Unit, geography, expense, time). It needs one flat list of
budget and actual amounts at the finest grain the dashboard knows:

    card entry (Operating Unit card x Unit x Cost Center x Location)
    x expense item (head / sub head / type of expense)
    x financial year x month

Everything here mirrors the rules today's dashboard and reports already
use, so the Explore totals agree with them:

* Card entries come from the same "Number Card" settings as
  foundation_consolidated.get_unit_wise_plan_budget, and skip the same
  rows its Overall Grand Total skips (sub-items and hide_number).
* A budget row matches an entry like budget_summary.get_budget_ytd_by_sequence:
  set_id is the entry's unit, and cost_center / location_code are in the
  entry's lists when those lists are not empty.
* An actual row matches like budget_actuals_combined.get_combined_actuals:
  business_unit is the unit, deptid / operating_unit are in the entry's
  ERP-code lists when those lists are not empty (developer-notes trap 1).
* Both sides land on the Expenses structure through the same keys as
  get_combined_actuals: (sequence_id, type_of_expense). Rows whose key is
  not in the structure are dropped there, and here.

One known difference: get_combined_actuals keeps the LAST budget item when
two budget items share a (sequence_id, name) key; this module adds them.
check_parity in dashboard_explorer.py reports any card where that matters.

Kept free of frappe so the logic can be unit tested without a site.
"""

MONTH_FIELDS = (
	"april",
	"may",
	"june",
	"july",
	"august",
	"september",
	"october",
	"november",
	"december",
	"january",
	"february",
	"march",
)


def normalize(val):
	"""Same as helper.normalize: collapse whitespace and uppercase."""
	return " ".join(str(val or "").split()).upper()


def to_number(x):
	if x is None:
		return 0.0
	try:
		return float(x)
	except (TypeError, ValueError):
		return 0.0


def build_item_index(structure):
	"""Flatten the Expenses structure (budget_actuals_combined._get_expense_structure)
	into a list of items and a lookup from (sequence_id, name) to the item's
	position. Each item is {"head", "sub", "name", "seq"}; a head without sub
	heads (Capital, Covid) uses the head as its sub head, like the reports'
	drill-down does when it shows a head's own items."""
	items = []
	index = {}

	def add(head_name, sub_name, item):
		key = (item.get("sequence_id"), item.get("name"))
		if key in index:
			return
		index[key] = len(items)
		items.append(
			{
				"head": head_name,
				"sub": sub_name,
				"name": item.get("name"),
				"seq": item.get("sequence_id"),
			}
		)

	for head in structure or []:
		for item in head.get("items") or []:
			add(head.get("name"), head.get("name"), item)
		for sub in head.get("sub_heads") or []:
			for item in sub.get("items") or []:
				add(head.get("name"), sub.get("name"), item)

	return items, index


def explorer_entries(settings, allowed_units=None):
	"""One entry per grouped-unit row of every card that counts towards the
	dashboard's Overall Grand Total.

	settings: number_card_settings.get_combination_table_settings_1("Number Card").
	allowed_units: None for an unrestricted user, else the set of units the
	user may see. Like get_unit_wise_plan_budget, rows for other units are
	left out (scoping is by unit, as on today's dashboard)."""
	entries = []
	for card in settings or []:
		for combo in card.get("combination_settings") or []:
			if combo.get("is_this_sub_item") or combo.get("hide_number"):
				continue
			for gu in card.get("grouped_units") or []:
				unit = gu.get("unit")
				if allowed_units is not None and str(unit) not in allowed_units:
					continue
				entries.append(
					{
						"card": card.get("label") or card.get("settings_doc"),
						"settings_doc": card.get("settings_doc"),
						"unit": unit,
						"cost_centers": [c for c in gu.get("cost_centers") or [] if c],
						"locations": [loc for loc in gu.get("locations") or [] if loc],
						"cost_centers_erp": [c for c in gu.get("cost_centers_erp") or [] if c],
						"locations_erp": [loc for loc in gu.get("locations_erp") or [] if loc],
					}
				)
	return entries


def budget_parent_matches(entry, parent):
	"""parent: a Finance Budget row {set_id, cost_center, location_code}."""
	if str(parent.get("set_id")) != str(entry["unit"]):
		return False
	if entry["cost_centers"] and parent.get("cost_center") not in entry["cost_centers"]:
		return False
	if entry["locations"] and parent.get("location_code") not in entry["locations"]:
		return False
	return True


def actual_row_matches(entry, row):
	"""row: a group_actuals_by_gl_mapping row."""
	if str(row.get("business_unit")) != str(entry["unit"]):
		return False
	if entry["cost_centers_erp"] and row.get("deptid") not in entry["cost_centers_erp"]:
		return False
	if entry["locations_erp"] and row.get("operating_unit") not in entry["locations_erp"]:
		return False
	return True


def budget_item_key(amount_row, sequence_map):
	"""The (sequence_id, name) key get_combined_actuals uses for a budget item."""
	name = str(amount_row.get("type_of_expense") or "UNKNOWN ITEM").strip()
	return (sequence_map.get(normalize(name), 9999), name)


def aggregate(
	entries, item_index, budget_parents, budget_rows_by_parent, actual_rows, sequence_map, last_period=12
):
	"""Sum budget and actual per (entry, item, month).

	budget_parents: Finance Budget rows {name, set_id, cost_center, location_code}
	for one financial year.
	budget_rows_by_parent: {parent name: [Finance Budget Amounts rows with the
	twelve month fields and type_of_expense]}.
	actual_rows: group_actuals_by_gl_mapping rows for the same year (each row
	is one month: accounting_period 1 = April ... 12 = March).
	last_period: actuals after this period are ignored.

	Returns {(entry_idx, item_idx, month_idx): [budget, actual]}."""
	cells = {}

	def add(key, slot, value):
		if not value:
			return
		cell = cells.get(key)
		if cell is None:
			cell = cells[key] = [0.0, 0.0]
		cell[slot] += value

	parents_by_unit = {}
	for parent in budget_parents or []:
		parents_by_unit.setdefault(str(parent.get("set_id")), []).append(parent)

	actuals_by_unit = {}
	for row in actual_rows or []:
		actuals_by_unit.setdefault(str(row.get("business_unit")), []).append(row)

	for e_idx, entry in enumerate(entries):
		unit = str(entry["unit"])

		for parent in parents_by_unit.get(unit, []):
			if not budget_parent_matches(entry, parent):
				continue
			for amount_row in budget_rows_by_parent.get(parent.get("name"), []):
				i_idx = item_index.get(budget_item_key(amount_row, sequence_map))
				if i_idx is None:
					continue
				for m_idx, field in enumerate(MONTH_FIELDS):
					add((e_idx, i_idx, m_idx), 0, to_number(amount_row.get(field)))

		for row in actuals_by_unit.get(unit, []):
			if not actual_row_matches(entry, row):
				continue
			try:
				period = int(row.get("accounting_period"))
			except (TypeError, ValueError):
				continue
			if period < 1 or period > min(12, last_period):
				continue
			i_idx = item_index.get((row.get("sequence_id"), row.get("type_of_expense")))
			if i_idx is None:
				continue
			add((e_idx, i_idx, period - 1), 1, to_number(row.get("total_posted_amt")))

	return cells


def gl_breakup(entries, actual_rows, sequence_id, through_period):
	"""Actuals by GL code for one expense item across the given entries, up to
	and including through_period. Mirrors get_actual_gl_breakup's last level:
	actuals only, budgets are not set per GL code."""
	totals = {}
	types = {}
	for row in actual_rows or []:
		if row.get("sequence_id") != sequence_id:
			continue
		try:
			period = int(row.get("accounting_period"))
		except (TypeError, ValueError):
			continue
		if period < 1 or period > through_period:
			continue
		if not any(actual_row_matches(entry, row) for entry in entries):
			continue
		account = str(row.get("account") or "").strip() or "Unspecified"
		totals[account] = totals.get(account, 0.0) + to_number(row.get("total_posted_amt"))
		types.setdefault(account, row.get("actuals_type_of_expenses") or row.get("type_of_expense") or "")
	return sorted(
		(
			{"gl_code": gl, "type_of_expense": types.get(gl, ""), "total_posted_amt": round(v, 2)}
			for gl, v in totals.items()
		),
		key=lambda r: -abs(r["total_posted_amt"]),
	)


def adjustment_matches(entry, adj):
	"""adj: an Adjustment Items row {unit, cost_center, location_code,
	cost_center_erp, location_code_erp}. Matched on the same ERP codes as
	actuals, falling back to the record names when an ERP code is missing."""
	if str(adj.get("unit")) != str(entry["unit"]):
		return False
	if entry["cost_centers_erp"] or entry["cost_centers"]:
		if (
			adj.get("cost_center_erp") not in entry["cost_centers_erp"]
			and adj.get("cost_center") not in entry["cost_centers"]
		):
			return False
	if entry["locations_erp"] or entry["locations"]:
		if (
			adj.get("location_code_erp") not in entry["locations_erp"]
			and adj.get("location_code") not in entry["locations"]
		):
			return False
	return True
