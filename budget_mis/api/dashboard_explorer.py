"""Data for the Explore home page.

Two endpoints:

* get_explorer_data(financial_year): budget and actuals per card entry x
  Monthly MIS state x expense item x month, for the chosen year and the
  one before it, plus the labels the page needs.
* get_explorer_gl_breakup(...): the GL-code last level, per expense item,
  for a range of months, actuals only, as in the Budget vs Actuals
  drill-down.

Both ALWAYS scope to the session user (get_allowed_units), whether reached
over HTTP or from Python. They don't use is_direct_http_call, so there is
no unscoped path to them. Scoping is by unit, as on today's dashboard
(get_unit_wise_plan_budget).

check_parity(financial_year) is not whitelisted. Run it on a site with
    bench --site <site> execute budget_mis.api.dashboard_explorer.check_parity --kwargs "{'financial_year': '2026-27'}"
to compare the Explore totals with the unit-wise plan budget (Monthly MIS)
and Budget vs Actuals.
"""

import re
import time

import frappe
from frappe import _

from budget_mis.api.budget_actuals_combined import _get_expense_structure
from budget_mis.api.budget_summary import _get_sequence_map
from budget_mis.api.dashboard_explorer_core import (
	MONTH_FIELDS,
	STATE_TABLES,
	SUB_OU_TABLES,
	PairFinder,
	StateFinder,
	aggregate,
	build_item_index,
	explorer_entries,
	gl_breakup,
	state_entries,
	sub_item_entries,
	table_entries,
)
from budget_mis.api.grouped_actuals import group_actuals_by_gl_mapping
from budget_mis.api.number_card_settings import (
	get_combination_table_settings_1,
	resolve_grouped_units_tree,
)
from budget_mis.utils import get_allowed_units, guest_api

_FY_RE = re.compile(r"^(\d{4})-(\d{2})$")
# A copy younger than _FRESH_SEC is served as is. An older one is still served
# at once while a background job rebuilds it, so nobody waits for a rebuild;
# copies are dropped after _KEEP_SEC.
_FRESH_SEC = 300
_KEEP_SEC = 24 * 3600
_MAX_GL_ENTRIES = 2000


def _states():
	"""Monthly MIS's states, from the cards of its state tables that are named
	after a State record."""
	settings = get_combination_table_settings_1(",".join(STATE_TABLES))
	states = StateFinder(state_entries(settings, frappe.get_all("State", pluck="name")))
	# Sub operating units: Monthly MIS's breakup tables, one per table; where
	# none matches, the sub-item overview number cards under the operating
	# unit's own card.
	trees = []
	for card in get_combination_table_settings_1("Number Card"):
		doc = frappe.get_cached_doc("Overview number cards settings", card["settings_doc"])
		trees.append(resolve_grouped_units_tree(doc))
	subs = StateFinder(
		table_entries({t: get_combination_table_settings_1(t) for t in SUB_OU_TABLES})
		+ sub_item_entries(trees),
		fallback="",
	)
	return PairFinder(states, subs)


def _parse_fy(financial_year):
	m = _FY_RE.match(str(financial_year or "").strip())
	if not m:
		frappe.throw(_("Financial Year must look like 2026-27"))
	return int(m.group(1))


def _fy_label(start_year):
	return f"{start_year}-{str(start_year + 1)[-2:]}"


def _last_actuals_period(fiscal_year):
	"""Latest synced ERP Data period for the year (0 when none)."""
	rows = frappe.get_all(
		"ERP Data",
		filters={"fiscal_year": fiscal_year, "data_type": "Actuals", "status": "Success"},
		fields=["accounting_period"],
		order_by="accounting_period desc",
		limit=1,
	)
	return int(rows[0].accounting_period) if rows else 0


def _actual_rows(fiscal_year):
	"""(rows, last_period). Each period record holds every month up to it, so
	the latest one is enough. Rows are unscoped here; callers only keep rows
	that match an entry, and entries are already limited to allowed units."""
	last = _last_actuals_period(fiscal_year)
	if not last:
		return [], 0
	result = group_actuals_by_gl_mapping(fiscal_year, last)
	if result.get("status") != "success":
		return [], 0
	return result.get("data") or [], last


def _budget_rows(financial_year, units):
	filters = {"financial_year": financial_year}
	if units is not None:
		filters["set_id"] = ["in", list(units)]
	parents = frappe.get_all(
		"Finance Budget",
		filters=filters,
		fields=["name", "set_id", "cost_center", "location_code"],
	)
	if not parents:
		return [], {}
	rows = frappe.get_all(
		"Finance Budget Amounts",
		filters={"parent": ["in", [p.name for p in parents]], "parenttype": "Finance Budget"},
		fields=["parent", "type_of_expense", *MONTH_FIELDS],
	)
	by_parent = {}
	for row in rows:
		by_parent.setdefault(row.parent, []).append(row)
	return parents, by_parent


def _scope():
	"""The units the session user may see (None = all)."""
	allowed = get_allowed_units()
	return None if allowed is None else {str(u) for u in allowed}


def _labels(entries):
	"""Display labels for the units, cost centers and locations the entries use."""
	units = {e["unit"] for e in entries}
	unit_desc = {
		u.name: u.unit_decription
		for u in frappe.get_all(
			"Unit", filters={"name": ["in", list(units) or [""]]}, fields=["name", "unit_decription"]
		)
	}
	cc_by_name, cc_by_erp = {}, {}
	for c in frappe.get_all("Cost Center", fields=["name", "cost_center", "cc_descr", "set_id"]):
		# Cost Center and Location Code are autoincrement: names come back as
		# integers, while the settings hold them as text.
		cc_by_name[str(c.name)] = c
		cc_by_erp[(str(c.set_id), str(c.cost_center))] = c
	loc_by_name, loc_by_erp = {}, {}
	for loc in frappe.get_all("Location Code", fields=["name", "location_code", "decription", "unit"]):
		loc_by_name[str(loc.name)] = loc
		loc_by_erp[(str(loc.unit), str(loc.location_code))] = loc

	# The card settings' own rows carry each cost center's and location's
	# description (fetched from the masters when the row was saved): the first
	# place to look, by link name and by (unit, ERP code).
	cc_desc, loc_desc = {}, {}
	for g in frappe.get_all(
		"Cost Centre and Location Code Grouping",
		fields=[
			"unit",
			"cost_center",
			"cost_center_erp",
			"cost_center_description",
			"location_code",
			"location_code_erp",
			"location_code_description",
		],
	):
		if g.cost_center_description:
			cc_desc.setdefault(("n", str(g.cost_center)), g.cost_center_description)
			cc_desc.setdefault((str(g.unit), str(g.cost_center_erp)), g.cost_center_description)
		if g.location_code_description:
			loc_desc.setdefault(("n", str(g.location_code)), g.location_code_description)
			loc_desc.setdefault((str(g.unit), str(g.location_code_erp)), g.location_code_description)

	def named(desc, code):
		desc = " ".join(str(desc or "").split())
		code = str(code or "").strip()
		if desc and code and desc != code:
			return f"{desc} ({code})"
		return desc or code

	def cc_label(e):
		docs = [cc_by_name.get(str(n)) for n in e["cost_centers"]]
		docs += [cc_by_erp.get((str(e["unit"]), str(c))) for c in e["cost_centers_erp"]]
		docs = list({d.name: d for d in docs if d}.values())
		if docs:
			return ", ".join(
				named(cc_desc.get(("n", str(d.name))) or d.cc_descr, d.cost_center or d.name) for d in docs
			)
		out = [named(cc_desc.get(("n", str(c))), c) for c in e["cost_centers"]]
		out += [named(cc_desc.get((str(e["unit"]), str(c))), c) for c in e["cost_centers_erp"]]
		return ", ".join(dict.fromkeys(out)) or "All cost centers"

	def loc_docs(e):
		docs = [loc_by_name.get(str(n)) for n in e["locations"]]
		docs += [loc_by_erp.get((str(e["unit"]), str(code))) for code in e["locations_erp"]]
		return list({d.name: d for d in docs if d}.values())

	def loc_label(e):
		docs = loc_docs(e)
		if docs:
			return ", ".join(
				named(loc_desc.get(("n", str(d.name))) or d.decription, d.location_code or d.name)
				for d in docs
			)
		out = [named(loc_desc.get(("n", str(c))), c) for c in e["locations"]]
		out += [named(loc_desc.get((str(e["unit"]), str(c))), c) for c in e["locations_erp"]]
		return ", ".join(dict.fromkeys(out)) or "All locations"

	return [
		[
			e["card"],
			f"{unit_desc.get(e['unit']) or e['unit']} ({e['unit']})"
			if unit_desc.get(e["unit"])
			else str(e["unit"]),
			cc_label(e),
			loc_label(e),
		]
		for e in entries
	]


def build_explorer_data(financial_year, allowed_units):
	start = _parse_fy(financial_year)
	# Actuals are synced for the current and previous financial year only; the
	# previous year is loaded for the "same months last year" comparison.
	years = [_fy_label(start - 1), _fy_label(start)]

	entries = explorer_entries(get_combination_table_settings_1("Number Card"), allowed_units)
	items, item_index = build_item_index(_get_expense_structure())
	sequence_map = _get_sequence_map()
	units = {str(e["unit"]) for e in entries}
	states = _states()

	rows, last_periods = [], []
	for y_idx, fy in enumerate(years):
		parents, by_parent = _budget_rows(fy, units) if entries else ([], {})
		actual_rows, last = _actual_rows(_parse_fy(fy)) if entries else ([], 0)
		last_periods.append(last)
		cells = aggregate(
			entries, item_index, parents, by_parent, actual_rows, sequence_map, last or 12, states
		)
		for (e_idx, s_idx, i_idx, m_idx), (b, a) in cells.items():
			rows.append([e_idx, s_idx, i_idx, y_idx, m_idx, round(b, 2), round(a, 2)])

	return {
		"years": years,
		# Months with synced actuals per year (0 = none yet). Before that month
		# the page compares like with like; after it, actuals are not in.
		"last_periods": last_periods,
		"entries": _labels(entries),
		# Monthly MIS states; the last one is NON_STATE.
		"states": states.a.labels,
		# Sub operating units; "" (the last) = none, shown as the operating unit.
		# A row's state index is state * len(sub_ous) + sub operating unit.
		"sub_ous": states.b.labels,
		"items": [[it["head"], it["sub"], it["name"], it["seq"]] for it in items],
		# [entry, state, item, year index, month index (0 = April), budget, actual]
		"rows": rows,
	}


@guest_api
def get_explorer_data(financial_year: str):
	_parse_fy(financial_year)
	allowed_units = _scope()
	if allowed_units is not None and not allowed_units:
		return {
			"years": [],
			"last_periods": [],
			"entries": [],
			"states": [],
			"sub_ous": [],
			"items": [],
			"rows": [],
		}

	# Cache key built from the RESOLVED scope (developer-notes trap 3).
	scope_key = "all" if allowed_units is None else ",".join(sorted(allowed_units))
	cache_key = f"budget_mis:explorer7:{financial_year}:{scope_key}"
	cached = frappe.cache().get_value(cache_key)
	if cached is not None:
		if time.time() - cached["at"] > _FRESH_SEC:
			frappe.enqueue(
				"budget_mis.api.dashboard_explorer.refresh_explorer_cache",
				queue="short",
				job_id=cache_key,
				deduplicate=True,
				financial_year=financial_year,
				allowed_units=None if allowed_units is None else sorted(allowed_units),
				cache_key=cache_key,
			)
		return cached["data"]
	return refresh_explorer_cache(financial_year, allowed_units, cache_key)


def refresh_explorer_cache(financial_year, allowed_units, cache_key):
	"""Build the payload and keep it, stamped with when it was built. Runs in
	the request on a cold cache, else as a background job (see above)."""
	units = None if allowed_units is None else set(allowed_units)
	result = build_explorer_data(financial_year, units)
	frappe.cache().set_value(cache_key, {"at": time.time(), "data": result}, expires_in_sec=_KEEP_SEC)
	return result


@guest_api
def get_explorer_gl_breakup(
	financial_year: str,
	entries: str | list,
	from_period: int = 1,
	through_period: int = 12,
	sequence_ids: str | list | None = None,
):
	"""GL codes for the given entries ([entry, state] index pairs into
	get_explorer_data's entries and states), accounting periods
	from_period..through_period (1 = April), actuals only, per expense item
	(sequence_ids limits the items; none = every item). The entries are rebuilt on the server for the session user;
	an index the user can't see is ignored."""
	_parse_fy(financial_year)
	try:
		from_period = max(1, min(12, int(from_period)))
		through_period = max(1, min(12, int(through_period)))
	except (TypeError, ValueError):
		frappe.throw(_("Invalid from_period or through_period"))
	idx = frappe.parse_json(entries) if isinstance(entries, str) else entries
	if not isinstance(idx, list) or len(idx) > _MAX_GL_ENTRIES:
		frappe.throw(_("Invalid entries"))
	seqs = frappe.parse_json(sequence_ids) if isinstance(sequence_ids, str) else sequence_ids
	if seqs is not None:
		if not isinstance(seqs, list) or len(seqs) > _MAX_GL_ENTRIES:
			frappe.throw(_("Invalid sequence_ids"))
		try:
			seqs = [int(x) for x in seqs]
		except (TypeError, ValueError):
			frappe.throw(_("Invalid sequence_ids"))

	allowed_units = _scope()
	if allowed_units is not None and not allowed_units:
		return []
	all_entries = explorer_entries(get_combination_table_settings_1("Number Card"), allowed_units)
	pairs = set()
	for pair in idx:
		if isinstance(pair, list | tuple) and len(pair) == 2:
			try:
				pairs.add((int(pair[0]), int(pair[1])))
			except (TypeError, ValueError):
				continue
	chosen = [(all_entries[e], st) for e, st in pairs if 0 <= e < len(all_entries)]
	if not chosen:
		return []
	actual_rows, last = _actual_rows(_parse_fy(financial_year))
	through_period = min(through_period, last or 12)
	if from_period > through_period:
		return []
	return gl_breakup(chosen, actual_rows, seqs, from_period, through_period, _states())


def check_parity(financial_year):
	"""Compare Explore totals with today's dashboard and Budget vs Actuals, as
	an unrestricted user. Prints one line per card; returns the differences."""
	from budget_mis.api.budget_actuals_combined import get_combined_actuals
	from budget_mis.api.foundation_consolidated import get_unit_wise_plan_budget
	from budget_mis.api.grouped_actuals import _group_actuals_ytd_raw
	from budget_mis.api.helper import _safe_join

	data = build_explorer_data(financial_year, None)
	y = len(data["years"]) - 1
	last = data["last_periods"][y] or 12
	entries = explorer_entries(get_combination_table_settings_1("Number Card"), None)

	budget_by_card, actual_by_card = {}, {}
	for e_idx, _s, _i, y_idx, _m, b, a in data["rows"]:
		if y_idx != y:
			continue
		card = data["entries"][e_idx][0]
		budget_by_card[card] = budget_by_card.get(card, 0) + b
		actual_by_card[card] = actual_by_card.get(card, 0) + a

	dashboard = {
		r["label"]: next((h["ytd"] for h in r["actuals"] if h.get("sequence_id") == 9999), 0)
		for r in get_unit_wise_plan_budget(financial_year, "March", "Number Card")
		if r["label"] != "CONSOLIDATED TOTAL" and not r.get("is_this_sub_item") and not r.get("hide_number")
	}

	month = MONTH_FIELDS[last - 1].capitalize()
	ytd = _group_actuals_ytd_raw(_parse_fy(financial_year), last).get("data") or []
	bva = {}
	for e in entries:
		tree = get_combined_actuals(
			financial_year=financial_year,
			month=month,
			unit=e["unit"],
			cost_center=_safe_join(e["cost_centers"]),
			location_code=_safe_join(e["locations"]),
			erp_cost_center_value=_safe_join(e["cost_centers_erp"]),
			erp_loc_value=_safe_join(e["locations_erp"]),
			grouped_actuals_data=ytd,
		)
		bva[e["card"]] = bva.get(e["card"], 0) + sum(h.get("total_posted_amt_ytd") or 0 for h in tree)

	diffs = []
	for card in sorted(set(dashboard) | set(budget_by_card)):
		db, eb = round(dashboard.get(card, 0), 2), round(budget_by_card.get(card, 0), 2)
		ba, ea = round(bva.get(card, 0), 2), round(actual_by_card.get(card, 0), 2)
		ok = abs(db - eb) < 1 and abs(ba - ea) < 1
		print(
			f"{'OK  ' if ok else 'DIFF'} {card}: budget dashboard={db} explore={eb} | "
			f"actual to {month} B-v-A={ba} explore={ea}"
		)
		if not ok:
			diffs.append({"card": card, "budget": [db, eb], "actual": [ba, ea]})
	print(f"{len(diffs)} card(s) differ")
	return diffs
