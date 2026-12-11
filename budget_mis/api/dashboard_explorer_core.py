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

* States are Monthly MIS's: a row's state is the label of the first card in
  Monthly MIS's state tables (STATE_TABLES) whose grouped units match the
  row, using the same matching rules, when that label is a State record.
  Everything else (central work, Core School, cards not named after a
  state, rows no card matches) is NON_STATE.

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


# Monthly MIS's breakup tables whose cards are states (MonthlyMis.vue and
# monthly_mis_export.py show these under a "States" column).
STATE_TABLES = (
	"Education - District Institutes",
	"Education- Azim Premji Schools",
	"Livelihoods",
)
NON_STATE = "Non State based"

# Monthly MIS's breakup tables (monthly_mis_export.BREAKUP_LABELS). A row's
# sub operating unit is the first of these whose cards match it; rows none
# match have no sub operating unit (the page shows their operating unit).
SUB_OU_TABLES = (
	"Education - District Institutes",
	"Education- Azim Premji Schools",
	"Azim Premji University (Bangalore Campus)",
	"Azim Premji University (Bhopal Campus)",
	"Azim Premji University (Ranchi Campus)",
	"Azim Premji University (Guwahati Campus)",
	"Enablers",
	"Livelihoods",
	"Urban Primary care work",
	"Rural Primary care work",
	"Central Initiatives",
	"Hospital",
	"Health Programs Team & Enablers",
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


def state_entries(settings, known_states=None):
	"""Entries (as explorer_entries) for the cards of Monthly MIS's state
	tables, each labelled with its card's name. Sub-items are skipped; hidden
	cards are kept, since hide_number only blanks a row's display.
	known_states: State record names; cards named otherwise are left out, so
	their rows fall to NON_STATE."""
	known = None if known_states is None else {" ".join(str(s).split()).lower() for s in known_states}
	out = []
	for card in settings or []:
		combos = card.get("combination_settings") or []
		if not any(not c.get("is_this_sub_item") for c in combos):
			continue
		label = " ".join(str(card.get("label") or "").split())
		if not label or (known is not None and label.lower() not in known):
			continue
		for gu in card.get("grouped_units") or []:
			out.append(
				{
					"card": label,
					"unit": gu.get("unit"),
					"cost_centers": [c for c in gu.get("cost_centers") or [] if c],
					"locations": [loc for loc in gu.get("locations") or [] if loc],
					"cost_centers_erp": [c for c in gu.get("cost_centers_erp") or [] if c],
					"locations_erp": [loc for loc in gu.get("locations_erp") or [] if loc],
				}
			)
	return out


class StateFinder:
	"""Which Monthly MIS state a budget or actual row falls in.
	labels: the state names in card order, then NON_STATE; of_* return an
	index into labels."""

	def __init__(self, entries, fallback=NON_STATE):
		self.labels = []
		pos = {}
		self._by_unit = {}
		for e in entries or []:
			if e["card"] not in pos:
				pos[e["card"]] = len(self.labels)
				self.labels.append(e["card"])
			self._by_unit.setdefault(str(e["unit"]), []).append((pos[e["card"]], e))
		self.other = len(self.labels)
		self.labels.append(fallback)
		self._memo = {}

	def _find(self, kind, key, unit, matches, row):
		memo_key = (kind, *key)
		hit = self._memo.get(memo_key)
		if hit is None:
			hit = next(
				(i for i, e in self._by_unit.get(str(unit), []) if matches(e, row)),
				self.other,
			)
			self._memo[memo_key] = hit
		return hit

	def of_budget(self, parent):
		key = (str(parent.get("set_id")), parent.get("cost_center"), parent.get("location_code"))
		return self._find("b", key, parent.get("set_id"), budget_parent_matches, parent)

	def of_actual(self, row):
		key = (str(row.get("business_unit")), row.get("deptid"), row.get("operating_unit"))
		return self._find("a", key, row.get("business_unit"), actual_row_matches, row)


def table_entries(settings_by_table):
	"""Entries labelled with their table's name: {table: settings} -> the
	entries of every card in each table, sub-items skipped."""
	out = []
	for table, settings in settings_by_table.items():
		for e in state_entries(settings):
			out.append({**e, "card": table})
	return out


def sub_item_entries(trees):
	"""Entries for the sub-item overview number cards under each operating
	unit's card, each labelled with its sub-item's title.

	trees: resolve_grouped_units_tree() of each operating unit's card. A
	sub-item covers its own rows and every card under it."""

	def units_of(node):
		out = list(node.get("grouped_units") or [])
		for child in node.get("children") or []:
			out += units_of(child)
		return out

	out = []
	for tree in trees:
		for child in tree.get("children") or []:
			label = " ".join(str(child.get("label") or "").split())
			if not label:
				continue
			for gu in units_of(child):
				out.append(
					{
						"card": label,
						"unit": gu.get("unit"),
						"cost_centers": [c for c in gu.get("cost_centers") or [] if c],
						"locations": [loc for loc in gu.get("locations") or [] if loc],
						"cost_centers_erp": [c for c in gu.get("cost_centers_erp") or [] if c],
						"locations_erp": [loc for loc in gu.get("locations_erp") or [] if loc],
					}
				)
	return out


class PairFinder:
	"""Two finders as one: index = a * len(b.labels) + b_index, so a row's
	state and sub operating unit travel as one number."""

	def __init__(self, a, b):
		self.a, self.b = a, b
		self.labels = a.labels
		self.n = len(b.labels)

	def of_budget(self, parent):
		return self.a.of_budget(parent) * self.n + self.b.of_budget(parent)

	def of_actual(self, row):
		return self.a.of_actual(row) * self.n + self.b.of_actual(row)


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
	entries,
	item_index,
	budget_parents,
	budget_rows_by_parent,
	actual_rows,
	sequence_map,
	last_period=12,
	states=None,
):
	"""Sum budget and actual per (entry, state, item, month).

	budget_parents: Finance Budget rows {name, set_id, cost_center, location_code}
	for one financial year.
	budget_rows_by_parent: {parent name: [Finance Budget Amounts rows with the
	twelve month fields and type_of_expense]}.
	actual_rows: group_actuals_by_gl_mapping rows for the same year (each row
	is one month: accounting_period 1 = April ... 12 = March).
	last_period: actuals after this period are ignored.
	states: a StateFinder; without one every row is state 0.

	Returns {(entry_idx, state_idx, item_idx, month_idx): [budget, actual]}."""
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
			s_idx = states.of_budget(parent) if states else 0
			for amount_row in budget_rows_by_parent.get(parent.get("name"), []):
				i_idx = item_index.get(budget_item_key(amount_row, sequence_map))
				if i_idx is None:
					continue
				for m_idx, field in enumerate(MONTH_FIELDS):
					add((e_idx, s_idx, i_idx, m_idx), 0, to_number(amount_row.get(field)))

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
			s_idx = states.of_actual(row) if states else 0
			add((e_idx, s_idx, i_idx, period - 1), 1, to_number(row.get("total_posted_amt")))

	return cells


def gl_breakup(entries, actual_rows, sequence_ids, from_period, through_period, states=None):
	"""Actuals by expense item and GL code across the given entries, for
	accounting periods from_period..through_period (1 = April). sequence_ids
	limits the expense items (None = every item). Mirrors
	get_actual_gl_breakup's last level: actuals only, budgets are not set per
	GL code.

	entries: entry dicts, or with states (a StateFinder) (entry, state_idx)
	pairs, so a row counts only for the state it falls in."""
	wanted = None if sequence_ids is None else set(sequence_ids)
	totals = {}
	types = {}
	for row in actual_rows or []:
		seq = row.get("sequence_id")
		if wanted is not None and seq not in wanted:
			continue
		try:
			period = int(row.get("accounting_period"))
		except (TypeError, ValueError):
			continue
		if period < from_period or period > through_period:
			continue
		if states is None:
			if not any(actual_row_matches(entry, row) for entry in entries):
				continue
		else:
			s_idx = states.of_actual(row)
			if not any(s == s_idx and actual_row_matches(e, row) for e, s in entries):
				continue
		account = str(row.get("account") or "").strip() or "Unspecified"
		key = (seq, account)
		totals[key] = totals.get(key, 0.0) + to_number(row.get("total_posted_amt"))
		types.setdefault(key, row.get("actuals_type_of_expenses") or row.get("type_of_expense") or "")
	return sorted(
		(
			{
				"sequence_id": seq,
				"gl_code": gl,
				"type_of_expense": types.get((seq, gl), ""),
				"total_posted_amt": round(v, 2),
			}
			for (seq, gl), v in totals.items()
		),
		key=lambda r: -abs(r["total_posted_amt"]),
	)
