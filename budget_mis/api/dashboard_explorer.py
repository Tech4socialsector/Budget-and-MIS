"""Data for the Dashboard's Explore tab.

Two endpoints:

* get_explorer_data(financial_year): budget and actuals per card entry x
  expense item x month, for the chosen year and the two before it, plus
  the labels the page needs. Monthly Adjustments are included for System
  Managers only (the doctype is System Manager only, see docs/security.md).
* get_explorer_gl_breakup(...): the GL-code last level for one expense
  item, actuals only, as in today's drill-down.

Both ALWAYS scope to the session user (get_allowed_units), whether reached
over HTTP or from Python. They don't use is_direct_http_call, so there is
no unscoped path to them. Scoping is by unit, as on today's dashboard
(get_unit_wise_plan_budget).

check_parity(financial_year) is not whitelisted. Run it on a site with
    bench --site <site> execute budget_mis.api.dashboard_explorer.check_parity --kwargs "{'financial_year': '2026-27'}"
to compare the Explore totals with today's dashboard and Budget vs Actuals.
"""

import re

import frappe

from budget_mis.api.budget_actuals_combined import _get_expense_structure
from budget_mis.api.budget_summary import _get_sequence_map
from budget_mis.api.dashboard_explorer_core import (
	MONTH_FIELDS,
	adjustment_matches,
	aggregate,
	build_item_index,
	explorer_entries,
	gl_breakup,
)
from budget_mis.api.grouped_actuals import group_actuals_by_gl_mapping
from budget_mis.api.number_card_settings import get_combination_table_settings_1
from budget_mis.utils import get_allowed_units, guest_api

_FY_RE = re.compile(r"^(\d{4})-(\d{2})$")
_CACHE_TTL_SEC = 300
_MAX_GL_ENTRIES = 2000


def _parse_fy(financial_year):
	m = _FY_RE.match(str(financial_year or "").strip())
	if not m:
		frappe.throw("Financial Year must look like 2026-27")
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
	"""(allowed_units, is_system_manager) for the session user."""
	allowed = get_allowed_units()
	return (None if allowed is None else {str(u) for u in allowed}), "System Manager" in frappe.get_roles()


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
		cc_by_name[c.name] = c
		cc_by_erp[(str(c.set_id), str(c.cost_center))] = c
	loc_by_name, loc_by_erp = {}, {}
	for loc in frappe.get_all(
		"Location Code", fields=["name", "location_code", "decription", "state", "unit"]
	):
		loc_by_name[loc.name] = loc
		loc_by_erp[(str(loc.unit), str(loc.location_code))] = loc

	def cc_label(e):
		docs = [cc_by_name.get(n) for n in e["cost_centers"]] or [
			cc_by_erp.get((str(e["unit"]), str(c))) for c in e["cost_centers_erp"]
		]
		docs = [d for d in docs if d]
		if not docs:
			codes = e["cost_centers"] or e["cost_centers_erp"]
			return ", ".join(codes) if codes else "All cost centers"
		return ", ".join(f"{d.cc_descr or d.name} ({d.cost_center or d.name})" for d in docs)

	def loc_docs(e):
		docs = [loc_by_name.get(n) for n in e["locations"]] or [
			loc_by_erp.get((str(e["unit"]), str(code))) for code in e["locations_erp"]
		]
		return [d for d in docs if d]

	def loc_label(e):
		docs = loc_docs(e)
		if not docs:
			codes = e["locations"] or e["locations_erp"]
			return ", ".join(codes) if codes else "All locations"
		return ", ".join(f"{d.decription or d.name} ({d.location_code or d.name})" for d in docs)

	def state(e):
		states = sorted({d.state for d in loc_docs(e) if d.state})
		return ", ".join(states) if states else "State not set"

	return [
		[
			e["card"],
			f"{unit_desc.get(e['unit']) or e['unit']} ({e['unit']})"
			if unit_desc.get(e["unit"])
			else str(e["unit"]),
			cc_label(e),
			loc_label(e),
			state(e),
		]
		for e in entries
	]


def _adjustments(financial_year, entries, item_idx_by_gl):
	"""Monthly Adjustment rows that fall on an entry: [entry_idx, item_idx or -1,
	month_idx, signed amount, method]."""
	out = []
	docs = frappe.get_all(
		"Monthly Adjustment", filters={"financial_year": financial_year, "docstatus": ["<", 2]}, pluck="name"
	)
	if not docs:
		return out
	rows = frappe.get_all(
		"Adjustment Items",
		filters={"parent": ["in", docs], "parenttype": "Monthly Adjustment"},
		fields=[
			"unit",
			"cost_center",
			"location_code",
			"cost_center_erp",
			"location_code_erp",
			"gl_code",
			"adjustment_type",
			"adjustment_method",
			"adjustment_amount",
			"accounting_period",
		],
	)
	for adj in rows:
		try:
			period = int(adj.accounting_period or 0)
		except (TypeError, ValueError):
			continue
		if not 1 <= period <= 12:
			continue
		amount = float(adj.adjustment_amount or 0)
		if (adj.adjustment_type or "").strip().lower() == "minus":
			amount = -amount
		for e_idx, entry in enumerate(entries):
			if adjustment_matches(entry, adj):
				out.append(
					[
						e_idx,
						item_idx_by_gl.get(str(adj.gl_code or "").strip(), -1),
						period - 1,
						round(amount, 2),
						adj.adjustment_method or "",
					]
				)
				break
	return out


def _gl_to_item(item_index):
	"""GL code -> item position, through GL code Mapping (as group_actuals_by_gl_mapping)."""
	expense = {
		str(e.name): (e.sequence_id, (e.type_of_expense or "").strip())
		for e in frappe.get_all("Expenses", fields=["name", "sequence_id", "type_of_expense"])
	}
	out = {}
	for row in frappe.get_all("GL code Mapping", fields=["parent", "gl_code_map"]):
		key = expense.get(str(row.parent))
		if key and key in item_index:
			out[str(row.gl_code_map).strip()] = item_index[key]
	return out


def build_explorer_data(financial_year, allowed_units, include_adjustments):
	start = _parse_fy(financial_year)
	years = [_fy_label(start - 2), _fy_label(start - 1), _fy_label(start)]

	entries = explorer_entries(get_combination_table_settings_1("Number Card"), allowed_units)
	items, item_index = build_item_index(_get_expense_structure())
	sequence_map = _get_sequence_map()
	units = {str(e["unit"]) for e in entries}

	rows, last_periods = [], []
	for y_idx, fy in enumerate(years):
		parents, by_parent = _budget_rows(fy, units) if entries else ([], {})
		actual_rows, last = _actual_rows(_parse_fy(fy)) if entries else ([], 0)
		last_periods.append(last)
		cells = aggregate(entries, item_index, parents, by_parent, actual_rows, sequence_map, last or 12)
		for (e_idx, i_idx, m_idx), (b, a) in cells.items():
			rows.append([e_idx, i_idx, y_idx, m_idx, round(b, 2), round(a, 2)])

	gl_items = _gl_to_item(item_index) if include_adjustments and entries else {}
	return {
		"years": years,
		# Months with synced actuals per year (0 = none yet). Before that month
		# the page compares like with like; after it, actuals are not in.
		"last_periods": last_periods,
		"entries": _labels(entries),
		"items": [[it["head"], it["sub"], it["name"], it["seq"]] for it in items],
		# [entry, item, year index, month index (0 = April), budget, actual]
		"rows": rows,
		"adjustments": _adjustments(years[-1], entries, gl_items)
		if include_adjustments and entries
		else None,
	}


@guest_api
def get_explorer_data(financial_year):
	_parse_fy(financial_year)
	allowed_units, is_sm = _scope()
	if allowed_units is not None and not allowed_units:
		return {"years": [], "last_periods": [], "entries": [], "items": [], "rows": [], "adjustments": None}

	# Cache key built from the RESOLVED scope (developer-notes trap 3).
	scope_key = "all" if allowed_units is None else ",".join(sorted(allowed_units))
	cache_key = f"budget_mis:explorer:{financial_year}:{scope_key}:{int(is_sm)}"
	cached = frappe.cache().get_value(cache_key)
	if cached is not None:
		return cached
	result = build_explorer_data(financial_year, allowed_units, include_adjustments=is_sm)
	frappe.cache().set_value(cache_key, result, expires_in_sec=_CACHE_TTL_SEC)
	return result


@guest_api
def get_explorer_gl_breakup(financial_year, sequence_id, through_period, entries):
	"""GL codes for one expense item over the given entries (indices into
	get_explorer_data's entries), actuals only. The entries are rebuilt on
	the server for the session user; an index the user can't see is ignored."""
	_parse_fy(financial_year)
	try:
		sequence_id = int(sequence_id)
		through_period = max(1, min(12, int(through_period)))
	except (TypeError, ValueError):
		frappe.throw("Invalid sequence_id or through_period")
	idx = frappe.parse_json(entries) if isinstance(entries, str) else entries
	if not isinstance(idx, list) or len(idx) > _MAX_GL_ENTRIES:
		frappe.throw("Invalid entries")

	allowed_units, _ = _scope()
	if allowed_units is not None and not allowed_units:
		return []
	all_entries = explorer_entries(get_combination_table_settings_1("Number Card"), allowed_units)
	chosen = [
		all_entries[i]
		for i in {int(i) for i in idx if str(i).lstrip("-").isdigit()}
		if 0 <= i < len(all_entries)
	]
	if not chosen:
		return []
	actual_rows, last = _actual_rows(_parse_fy(financial_year))
	return gl_breakup(chosen, actual_rows, sequence_id, min(through_period, last or 12))


def check_parity(financial_year):
	"""Compare Explore totals with today's dashboard and Budget vs Actuals, as
	an unrestricted user. Prints one line per card; returns the differences."""
	from budget_mis.api.budget_actuals_combined import get_combined_actuals
	from budget_mis.api.foundation_consolidated import get_unit_wise_plan_budget
	from budget_mis.api.grouped_actuals import _group_actuals_ytd_raw
	from budget_mis.api.helper import _safe_join

	data = build_explorer_data(financial_year, None, include_adjustments=False)
	y = len(data["years"]) - 1
	last = data["last_periods"][y] or 12
	entries = explorer_entries(get_combination_table_settings_1("Number Card"), None)

	budget_by_card, actual_by_card = {}, {}
	for e_idx, _i, y_idx, _m, b, a in data["rows"]:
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
