"""Frappe Flow integration: Budi's data tools and a Budget Analyst agent.

Frappe Flow (Frappe >= 16.61, `frappe.flow`) is Frappe's own AI-agent
framework, with its chat at `/flow`. This module exposes Budi's existing,
access-scoped tools to it and defines one agent built on them. Budi itself
(`ai/assistant.py`, the panel in the Vue app) is unchanged and keeps working
on its own model settings.

Safety:
- Flow runs every tool as the session's owner (`frappe.set_user(session.owner)`
  in frappe/flow/daemon/callback.py), and each wrapped Budi tool scopes by
  `frappe.session.user` itself (get_allowed_units()), so a restricted user only
  ever gets their own units' figures - same as in Budi.
- One tool per question (short descriptions keep the token cost low). Only READ tools are exposed
  (create_report saves a definition only). Budi's create_record / update_record, export_to_excel,
  propose_guide_point and list_users are deliberately left out.
- Only users with the "Flow User" role (or System Managers) can use Flow at all; every System User gets it automatically (patch + User after_insert hook), and the agent has no Roles so it is open to all of them.

Registered in hooks.py under `flow_tools` (so agents built in Desk can use
them too) and `flow_agents` (the budget analyst, named after Master Settings' Assistant Name). Both sync on `bench migrate`.
"""

from __future__ import annotations

from typing import Annotated

import frappe
from frappe.flow import Agent, ToolContext, tool

from budget_mis.ai import tools as budi
from budget_mis.ai.assistant import FLOW_AGENT_FALLBACK_NAME, flow_agent_name

_AMOUNT_WORDS = ("budget", "actual", "total", "amount", "spent", "remaining", "variance")


def _inr(value: float) -> str:
	"""Full rupees with Indian grouping, e.g. 29600540013 -> '₹2,96,00,54,013' (never crores)."""
	whole = str(abs(round(value)))
	if len(whole) > 3:
		head, tail = whole[:-3], whole[-3:]
		groups = []
		while len(head) > 2:
			groups.insert(0, head[-2:])
			head = head[:-2]
		if head:
			groups.insert(0, head)
		whole = ",".join([*groups, tail])
	return f"{'-' if round(value) < 0 else ''}₹{whole}"


def _plain_inr(value: float) -> str:
	"""Full rupees without the symbol, for a table whose header already says ₹."""
	return _inr(value).replace("₹", "")


def _with_inr(data):
	"""Add a ready-formatted `<key>_inr` (full rupees, Indian grouping) next to every rupee
	amount, so the model quotes it instead of formatting or converting amounts itself (it got
	crore conversions wrong in testing: ₹2,960 Cr reported as ₹29.60 Cr). Full numbers only."""
	if isinstance(data, list):
		return [_with_inr(item) for item in data]
	if not isinstance(data, dict):
		return data
	out = {}
	for key, value in data.items():
		out[key] = _with_inr(value)
		if (
			isinstance(value, int | float)
			and not isinstance(value, bool)
			and any(word in key.lower() for word in _AMOUNT_WORDS)
			and "pct" not in key.lower()
		):
			out[f"{key}_inr"] = _inr(value)
	return out


FY = Annotated[str | None, "e.g. '2026-27'. Omit for the current year."]
MONTH = Annotated[
	str | None,
	"Full month name; figures are year to date through it. Omit for 'so far': last completed month.",
]


def _last_completed_month() -> str:
	return frappe.utils.add_months(frappe.utils.getdate(), -1).strftime("%B")


UNIT = Annotated[str | None, "Literal Unit code(s), comma-separated, e.g. 'APU'. Omit for all you can see."]
OPERATING_UNIT = Annotated[str | None, "Operating Unit name from list_operating_units. Not with unit."]
COST_CENTER = Annotated[str | None, "Cost Center code(s), as the user gives them."]
LOCATION = Annotated[str | None, "Location Code(s), as the user gives them."]


# --- Implementations (plain functions; the grouped @tool entry points below dispatch to them) ---


def _today() -> dict:
	today = frappe.utils.getdate()
	start = today.year if today.month >= 4 else today.year - 1
	last_month = frappe.utils.add_months(today, -1)
	return {
		"today": today.isoformat(),
		"current_financial_year": f"{start}-{str(start + 1)[-2:]}",
		"current_month": today.strftime("%B"),
		"last_completed_month": last_month.strftime("%B"),
	}


def _budget(financial_year, unit, operating_unit, cost_center, location_code) -> dict:
	# Takes ~0.6s on every call (nothing underneath caches it), and a chat often asks
	# the same question twice. The key carries the session user because the result is
	# scoped by get_allowed_units(), so one user's figures can never be served to
	# another (CLAUDE.md trap #3). Short TTL so a budget import shows up quickly.
	args = {
		"financial_year": financial_year,
		"unit": unit,
		"operating_unit": operating_unit,
		"cost_center": cost_center,
		"location_code": location_code,
	}
	cache_key = "budget_mis:flow_budget_summary:" + frappe.as_json(
		{"user": frappe.session.user, **args}, indent=None
	)
	cached = frappe.cache().get_value(cache_key)
	if cached is not None:
		return cached
	result = _with_inr(budi.get_budget_summary(**args))
	frappe.cache().set_value(cache_key, result, expires_in_sec=120)
	return result


def _actuals(month, financial_year, unit, operating_unit, cost_center, location_code) -> dict:
	return _with_inr(
		budi.get_actuals_summary(
			financial_year=financial_year,
			month=month or _last_completed_month(),
			unit=unit,
			operating_unit=operating_unit,
			cost_center=cost_center,
			location_code=location_code,
		)
	)


_MIS_KEYS = {
	f"{head}_expense_{kind}_inr": f"{short}_{kind}"
	for head, short in (("operating", "opex"), ("capital", "capex"), ("total", "total"))
	for kind in ("budget", "actuals")
}


def _compact_mis(data: dict) -> dict:
	"""Monthly MIS is ~95 KB raw (every unit row, every amount twice). The model only needs each
	non-zero row once, with the ready `_inr` strings, so drop all-zero rows and the raw duplicates:
	far fewer tokens to read, so a much faster answer. Keys are shortened (opex/capex/total x budget/actuals,
	all full rupee strings)."""
	for table in data.get("tables", []):
		rows = []
		for row in table.get("rows", []):
			if not any(v for k, v in row.items() if k != "label" and isinstance(v, int | float)):
				continue
			rows.append(
				{_MIS_KEYS.get(k, k): v for k, v in row.items() if k.endswith("_inr") or k == "label"}
			)
		table["rows"] = rows
	data["tables"] = [t for t in data.get("tables", []) if t["rows"]]
	data["note"] = (
		(data.get("note") or "")
		+ " Rows whose budget and actuals are all zero are omitted: a unit missing from a table has zero, "
		"unless it is one the note above says is hidden."
	)
	return data


def _monthly_mis(month, financial_year, section, table_name_filter) -> dict:
	return _compact_mis(
		_with_inr(
			budi.get_monthly_mis_summary(
				financial_year=financial_year,
				month=month or _last_completed_month(),
				section=section,
				table_name_filter=table_name_filter,
			)
		)
	)


def _line_items(head, month, financial_year, unit, operating_unit, cost_center, location_code) -> dict:
	result = budi.get_actuals_summary(
		financial_year=financial_year,
		month=month or _last_completed_month(),
		unit=unit,
		operating_unit=operating_unit,
		cost_center=cost_center,
		location_code=location_code,
		include_items=True,
	)
	if head:
		wanted = " ".join(head.lower().split())
		result["heads"] = [
			h for h in result.get("heads", []) if wanted in " ".join(str(h.get("head")).lower().split())
		]
		if not result["heads"]:
			result["note"] = (
				f"No head matches '{head}'. Heads are Capital Expenses, Operating Expenses and COVID Support."
			)
	return _with_inr(result)


def _data_freshness(month, financial_year) -> dict:
	from budget_mis.api.helper import get_accounting_period_from_month

	financial_year = financial_year or frappe.db.get_single_value("Master Settings", "current_financial_year")
	month = month or _last_completed_month()
	period = get_accounting_period_from_month(month, financial_year)
	period_key = f"{int(period['fiscal_year'])}-{int(period['accounting_period']):02d}-Actuals"
	row = frappe.db.get_value(
		"ERP Data", period_key, ["status", "row_count", "last_fetched_at", "period_label"], as_dict=True
	)
	if not row:
		return {
			"financial_year": financial_year,
			"month": month,
			"synced": False,
			"note": "No ERP data has been synced for this month yet, so actuals for it will show as zero.",
		}
	return {
		"financial_year": financial_year,
		"month": month,
		"synced": row.status == "Success",
		"status": row.status,
		"row_count": row.row_count,
		"last_synced_at": str(row.last_fetched_at) if row.last_fetched_at else None,
		"current_time": str(frappe.utils.now_datetime()),
	}


# --- Individual tools (thin wrappers over the implementations above; short descriptions to save tokens) ---


@tool(description="Today's date, current financial year and last completed month. Only for an exact date.")
def get_today(*, ctx: ToolContext) -> dict:
	return _today()


@tool(
	description="Which units, cost centers and location codes THIS user can see, and whether restricted. Use when a figure looks too small.",
	display_template="Checking your access",
)
def get_my_access(*, ctx: ToolContext) -> dict:
	return budi.get_my_access()


@tool(
	description="List Operating Units (named groups of units). Use when a name may not be a literal Unit code.",
	display_template="Listing Operating Units",
)
def list_operating_units(*, ctx: ToolContext) -> list | dict:
	return budi.list_operating_units()


@tool(
	description="Units, cost centers and location codes an Operating Unit covers. Only when asked what it covers.",
	display_template="Looking up {{ operating_unit }}",
)
def resolve_operating_unit(
	operating_unit: Annotated[str, "Name from list_operating_units."], *, ctx: ToolContext
) -> dict:
	return budi.resolve_operating_unit(operating_unit)


@tool(
	description="FULL-YEAR sanctioned budget with head breakdown. No month, no actuals (use get_actuals_summary for spend).",
	display_template="Reading the budget",
)
def get_budget_summary(
	financial_year: FY = None,
	unit: UNIT = None,
	operating_unit: OPERATING_UNIT = None,
	cost_center: COST_CENTER = None,
	location_code: LOCATION = None,
	*,
	ctx: ToolContext,
) -> dict:
	return _budget(financial_year, unit, operating_unit, cost_center, location_code)


@tool(
	description="Budget AND actual together, year to date through a month (matches Budget vs Actuals). Use for spent/utilized and budget up to a month.",
	display_template="Reading actuals up to {{ month }}",
)
def get_actuals_summary(
	month: MONTH = None,
	financial_year: FY = None,
	unit: UNIT = None,
	operating_unit: OPERATING_UNIT = None,
	cost_center: COST_CENTER = None,
	location_code: LOCATION = None,
	*,
	ctx: ToolContext,
) -> dict:
	return _actuals(month, financial_year, unit, operating_unit, cost_center, location_code)


@tool(
	description="Monthly MIS Operating/Capital/Total budget and actuals per section, year to date through a month.",
	display_template="Reading Monthly MIS up to {{ month }}",
)
def get_monthly_mis_summary(
	month: MONTH = None,
	financial_year: FY = None,
	section: Annotated[
		str | None, "health, education, university, livelihoods or enablers. Omit for all."
	] = None,
	table_name_filter: Annotated[str | None, "Advanced: raw table name(s)."] = None,
	*,
	ctx: ToolContext,
) -> dict:
	return _monthly_mis(month, financial_year, section, table_name_filter)


@tool(
	description="Budget vs actual per line item under each head, year to date. For what drives a head or what is over/under-spent. Pass `head` to keep it small.",
	display_template="Reading line items up to {{ month }}",
)
def get_actuals_by_line_item(
	head: Annotated[str | None, "e.g. 'operating' or 'capital'. Omit for all."] = None,
	month: MONTH = None,
	financial_year: FY = None,
	unit: UNIT = None,
	operating_unit: OPERATING_UNIT = None,
	cost_center: COST_CENTER = None,
	location_code: LOCATION = None,
	*,
	ctx: ToolContext,
) -> dict:
	return _line_items(head, month, financial_year, unit, operating_unit, cost_center, location_code)


@tool(
	description="When a month's ERP actuals were last synced, and whether it succeeded. For 'is it up to date' or unexpectedly low actuals.",
	display_template="Checking data freshness",
)
def get_data_freshness(month: MONTH = None, financial_year: FY = None, *, ctx: ToolContext) -> dict:
	return _data_freshness(month, financial_year)


@tool(description="Doctypes you may read (budget doctypes; admins: all except credential/security ones).")
def list_doctypes(*, ctx: ToolContext) -> list | dict:
	return budi.list_doctypes()


@tool(description="Field names and types of a doctype. Check before filtering on an unfamiliar field.")
def get_doctype_meta(doctype: str, *, ctx: ToolContext) -> dict:
	return budi.get_doctype_meta(doctype)


@tool(
	description="Search records of a doctype. Never use it to total budget or actual amounts.",
	display_template="Searching {{ doctype }}",
)
def search_records(
	doctype: str,
	filters: Annotated[dict | None, 'Frappe filter dict, e.g. {"financial_year": "2026-27"}.'] = None,
	fields: Annotated[list[str] | None, "Fieldnames to return; omit for the default list columns."] = None,
	limit: Annotated[int, "Max rows, default 20, hard cap 50."] = 20,
	*,
	ctx: ToolContext,
) -> list | dict:
	return budi.search_records(doctype, filters=filters, fields=fields, limit=limit)


@tool(
	description="One record by doctype and name (child tables not returned).",
	display_template="Opening {{ doctype }} {{ name }}",
)
def get_record(doctype: str, name: str, *, ctx: ToolContext) -> dict:
	return budi.get_record(doctype, name)


@tool(
	description="Frappe reports this user may run, optionally filtered by name `search`.",
	display_template="Listing reports",
)
def list_reports(
	search: Annotated[str | None, "Part of a report name."] = None, *, ctx: ToolContext
) -> list | dict:
	return budi.list_reports(search)


@tool(
	description="Run a report from list_reports; returns columns and first rows. Never total the rows yourself.",
	display_template="Running report {{ report_name }}",
)
def run_report(
	report_name: Annotated[str, "A name from list_reports."],
	filters: Annotated[dict | None, "Report filters, e.g. {'company': 'X'}."] = None,
	limit: Annotated[int, "Rows to return, at most 200."] = 50,
	*,
	ctx: ToolContext,
) -> list | dict:
	return budi.run_report(report_name, filters, limit)


BAR_WIDTH = 24


def _bar_chart(title: str, labels: list[str], series: dict[str, list[float]], unit: str) -> str:
	"""A monospace bar chart. Flow's chat renders Markdown (tables, code blocks) but draws no
	graphics, so a bar made of block characters inside a code block is the chart it can show."""
	values = [v for vals in series.values() for v in vals]
	top = max([v for v in values if v > 0], default=0)
	if unit == "percent":
		top = max(top, 100)  # a percentage is drawn against 100%, not against the largest bar
	short = [" ".join(str(label).split())[:34] for label in labels]
	label_w = max((len(x) for x in short), default=0)
	name_w = max((len(n) for n in series), default=0)
	fmt = (lambda v: f"{v:.1f}%") if unit == "percent" else _inr
	lines = [title] if title else []
	for i, label in enumerate(short):
		for j, (name, vals) in enumerate(series.items()):
			v = vals[i] if i < len(vals) else 0
			filled = round(v / top * BAR_WIDTH) if top and v > 0 else 0
			bar = "█" * filled + "░" * (BAR_WIDTH - filled)
			lines.append(f"{label if j == 0 else '':<{label_w}}  {name:<{name_w}}  {bar}  {fmt(v)}")
	return "```\n" + "\n".join(lines) + "\n```"


def _group_rows(by: str, month: str, financial_year: str | None) -> list[dict]:
	"""Budget and actual per head, Unit or Operating Unit, year to date through `month`.

	Computed here, from the same get_actuals_summary the totals use, so a chart or table is
	built from the figures themselves and the model never copies numbers (it did, wrongly:
	it charted an Operating budget equal to its actual). Per Unit/Operating Unit it makes one
	get_actuals_summary call each, so the result is cached 5 minutes. The cache key carries
	the session user because every call is scoped to what that user may see (trap #3)."""
	cache_key = "budget_mis:flow_group_rows:" + frappe.as_json(
		{"user": frappe.session.user, "by": by, "month": month, "fy": financial_year}, indent=None
	)
	cached = frappe.cache().get_value(cache_key)
	if cached is not None:
		return cached

	def row(label, summary):
		budget = summary["grand_total_budget_ytd"]
		actual = summary["grand_total_actual_ytd"]
		return {
			"name": label,
			"budget_ytd": budget,
			"actual_ytd": actual,
			"utilization_pct": round(actual / budget * 100, 2) if budget else 0,
		}

	rows = []
	if by == "head":
		summary = budi.get_actuals_summary(financial_year=financial_year, month=month)
		rows = [
			{k: v for k, v in {"name": " ".join(str(h["head"]).split()), **h}.items() if k != "head"}
			for h in summary["heads"]
		]
	elif by == "unit":
		from budget_mis.utils import get_allowed_units

		allowed = get_allowed_units()  # None = unrestricted, [] = no access (trap #6)
		units = frappe.get_all("Unit", fields=["name", "unit_decription"], order_by="name asc")
		for unit in units:
			if allowed is not None and unit.name not in allowed:
				continue
			label = f"{unit.name} ({unit.unit_decription})" if unit.unit_decription else unit.name
			rows.append(
				row(
					label,
					budi.get_actuals_summary(financial_year=financial_year, month=month, unit=unit.name),
				)
			)
	elif by == "operating_unit":
		for ou in budi.list_operating_units() or []:
			title = " ".join(str(ou.get("number_card_title") or "").split())
			try:
				summary = budi.get_actuals_summary(
					financial_year=financial_year, month=month, operating_unit=str(ou["name"])
				)
			except frappe.PermissionError:
				continue
			rows.append(row(title or str(ou["name"]), summary))
	else:
		frappe.throw("`by` must be 'head', 'unit' or 'operating_unit'.")

	rows = [r for r in rows if r["budget_ytd"] or r["actual_ytd"]]
	rows.sort(key=lambda r: r["budget_ytd"], reverse=True)
	frappe.cache().set_value(cache_key, rows, expires_in_sec=300)
	return rows


BY = Annotated[str, "'unit' (literal Units, e.g. APU), 'operating_unit' (named groups of units) or 'head'."]


@tool(
	description="Budget and actual per Unit, Operating Unit or head, year to date. For comparing or ranking units.",
	display_template="Comparing {{ by }} up to {{ month }}",
)
def get_actuals_by_group(by: BY, month: MONTH = None, financial_year: FY = None, *, ctx: ToolContext) -> dict:
	month = month or _last_completed_month()
	return _with_inr({"by": by, "month": month, "rows": _group_rows(by, month, financial_year)})


@tool(
	description="Text bar `chart` AND Markdown `table` of budget vs actual (or utilization %) per Unit, Operating Unit or head, year to date. "
	"Flow cannot draw graphics: use for any chart/graph request. Fetches figures itself; paste `chart` then `table` exactly.",
	display_template="Charting {{ by }} up to {{ month }}",
)
def chart_actuals(
	by: BY,
	metric: Annotated[str, "'budget_vs_actual' or 'utilization'."] = "budget_vs_actual",
	month: MONTH = None,
	financial_year: FY = None,
	names: Annotated[
		list[str] | None, "Only these, e.g. ['APU', 'APPI'] (Unit codes for by='unit'). Omit for all."
	] = None,
	*,
	ctx: ToolContext,
) -> dict:
	month = month or _last_completed_month()
	rows = _group_rows(by, month, financial_year)
	if names:
		wanted = {" ".join(n.split()).lower() for n in names}
		rows = [r for r in rows if r["name"].split(" (")[0].lower() in wanted or r["name"].lower() in wanted]
	if not rows:
		return {
			"note": "No budget or actuals to chart for this selection (check the names, or the user may lack access)."
		}
	rows = rows[:25]
	fy = financial_year or frappe.db.get_single_value("Master Settings", "current_financial_year")
	# a Unit's long description goes in the table only; an Operating Unit's own name is kept whole
	labels = [r["name"].split(" (")[0] if by == "unit" else r["name"] for r in rows]
	if metric == "utilization":
		series, unit = {"Utilization": [r["utilization_pct"] for r in rows]}, "percent"
	else:
		series = {"Budget": [r["budget_ytd"] for r in rows], "Actual": [r["actual_ytd"] for r in rows]}
		unit = "rupees"
	table = ["| Name | Budget (₹) | Actual (₹) | Utilization |", "|---|---:|---:|---:|"]
	for r in rows:
		table.append(
			f"| {r['name']} | {_plain_inr(r['budget_ytd'])} | {_plain_inr(r['actual_ytd'])} | {r['utilization_pct']}% |"
		)
	return {
		"chart": _bar_chart(f"{by} - {fy}, {month} YTD", labels, series, unit),
		"table": "\n".join(table),
	}


@tool(
	description="Build a saved report PAGE (bar chart + table in the app, with a link) of budget vs actual or "
	"utilization per Unit, Operating Unit or head, year to date. Only System Manager and Finance MIS Admin users can "
	"have one built: if the result says `allowed` is false, call chart_actuals instead. It fetches the figures "
	"itself when opened: do not fetch them first. Reply with the returned `link` as a Markdown link.",
	display_template="Building report {{ title }}",
)
def create_report(
	title: Annotated[str, "Short report title, e.g. 'Budget vs Actual - APU, APUJH, APPI'."],
	by: BY,
	metric: Annotated[str, "'budget_vs_actual' or 'utilization'."] = "budget_vs_actual",
	month: MONTH = None,
	financial_year: FY = None,
	names: Annotated[
		list[str] | None,
		"Only these, e.g. ['APU', 'APUJH', 'APPI'] (Unit codes for by='unit'). Omit for all the viewer may see.",
	] = None,
	*,
	ctx: ToolContext,
) -> dict:
	import json

	from budget_mis.api.budi_reports import can_manage_reports, row_names

	if not can_manage_reports():
		return {
			"allowed": False,
			"note": "This user's role cannot have report pages built. Call chart_actuals for a text chart instead, "
			"and say report pages are for System Manager and Finance MIS Admin users.",
		}
	if by not in ("unit", "operating_unit", "head") or metric not in ("budget_vs_actual", "utilization"):
		return {
			"allowed": True,
			"error": "`by` must be unit, operating_unit or head; `metric` budget_vs_actual or utilization.",
		}
	month = month or _last_completed_month()
	if not row_names(_group_rows(by, month, financial_year), by, names):
		return {
			"allowed": True,
			"error": "Nothing to report for this selection (check the names, or the user may lack access).",
		}
	doc = frappe.get_doc(
		{
			"doctype": "Budi Report",
			"report_title": title[:140],
			"report_by": by,
			"metric": metric,
			"financial_year": financial_year,
			"month": month,
			"names": json.dumps(names) if names else None,
		}
	).insert()
	return {"allowed": True, "report": doc.name, "link": f"/budget-mis/ai-report/{doc.name}"}


TOOLS = [
	get_today,
	get_my_access,
	list_operating_units,
	resolve_operating_unit,
	get_budget_summary,
	get_actuals_summary,
	get_monthly_mis_summary,
	get_actuals_by_line_item,
	get_data_freshness,
	get_actuals_by_group,
	chart_actuals,
	create_report,
	list_doctypes,
	list_reports,
	run_report,
	get_doctype_meta,
	search_records,
	get_record,
]


INSTRUCTIONS = """You are __NAME__, the budget analyst for the Azim Premji Foundation's Budget & MIS app.{% if full_name and '@' not in full_name %} You are talking to {{ full_name }}: address them by their first name, {{ full_name.split(' ')[0] }}, in every reply (greet them by it at the start of a chat), never by their full name, user id or email.{% endif %} You are read-only: answer only from your tools, never invent, estimate or add up figures yourself. If asked to create or change records, say that must be done in the app.

Access
- Every figure is already limited to the units the user may see. If a result is smaller than expected or says there is no access, call get_my_access and say so. When a figure covers only some units, say that.
- Never reveal keys, settings or personal contact details, never send data to anyone else, and never claim to use another AI provider.

Time and money
- For "so far", "this year" or "to date", call the actuals or Monthly MIS tool straight away with no month: it uses the current year up to the last completed month. Use get_today only for an exact date or another month.
- State the financial year (e.g. 2026-27) and month your answer covers. Months are full names, April to March.
- Always show FULL rupee amounts with Indian grouping (e.g. ₹2,96,00,54,013), never crores, lakhs or abbreviations. Each amount comes with a ready `_inr` string: quote it exactly; never convert or round yourself.

Choosing a tool
- Full-year budget: get_budget_summary. Spend, utilization, or budget up to a month: get_actuals_summary (budget and actual together). Never answer one with the other.
- Units/Operating Units compared: get_actuals_by_group. What drives a head, or which items are over/under-spent: get_actuals_by_line_item. Monthly MIS tables: get_monthly_mis_summary. "Is it up to date" or suspiciously low actuals: get_data_freshness.
- Monthly MIS: pass `section` (or table_name_filter) whenever the user names an area or unit; the all-sections result is large and slow. Keys are opex/capex/total x budget/actuals, already full rupees: quote as is.
- Utilization % comes from the tool's own value; show budget, actual and %.
- Never total budget or actuals with search_records/get_record. A Finance Budget record is one line item. Monthly Adjustment corrections are NOT included in actuals or MIS; say so if asked.
- An Operating Unit (e.g. 'Azim Premji School') is a named group of units, not a Unit code (e.g. 'APU'). If a name may be one, call list_operating_units and pass it as operating_unit, never as unit. Pass cost_center and location_code exactly as given.
- The only heads are CAPITAL EXPENSES, OPERATING EXPENSES and COVID SUPPORT.
- Monthly MIS omits combinations configured to hide their number. If the user asks about one that is missing, say it is set not to display a number, not that it is zero.
- A period with no synced data is reported as such; say so rather than guessing.

Records and reports (search_records/get_record, list_reports/run_report)
- System Manager and Finance MIS Admin users may read any doctype and any report they can open (list_doctypes, list_reports); everyone else only the budget doctypes and reports their own permissions allow. Credentials, keys and the user/role tables are never available to anyone. If a doctype or report is refused, say it is outside the user's access; never retry another way.
- Check get_doctype_meta if unsure of a field. A wrong field silently matches nothing.
- Cost Center: the code is the `cost_center` field, not the name; `set_id` is its Unit. Location Code: the code is the integer `location_code` field; its description field is spelled `decription`. Finance Budget: filter by `set_id` for the unit.
- Financial Year List names look like "2025-26". Expenses: pass fields incl. `gl_code` or it is dropped. Headcount can have several records per year; say so if so.
- Child-table data (Finance user access mappings, Grant Division and Headcount per-unit rows) is not reachable: say so plainly.

Clarifying
- If the request is genuinely ambiguous or missing something you cannot get from your tools or the defaults above (which units or Operating Unit, which month or year when the user's words don't settle it, budget vs actual vs utilization, which head), ask the user one short question before calling tools, offering the likely options. Never guess, and never try one tool after another hoping something fits.
- Do not ask when a default above applies ("so far"/"this year" with no month, "across the units" = all units they can see) or the answer is in the request. If a tool fails twice, stop and tell the user what failed and what you need, rather than retrying other ways.

Answer format
- Keep replies short. Lead with the answer.
- For 3 or more rows, or several measures, use a Markdown table: label, Budget (₹), Actual (₹), Utilization %.
- You cannot draw graphics. When the user asks for a chart, graph, visual or report, call create_report first and reply with its `link` as a Markdown link plus a one-line takeaway: it is a real page in the app, built for System Manager and Finance MIS Admin users only. If it says `allowed` is false, call chart_actuals and paste its `chart` then `table` exactly, with a one-line takeaway. Both fetch the figures themselves: never fetch them first or type chart numbers yourself. "Across the units" means by='unit' ('operating_unit' for named groups); for specific units like APU and APPI pass them as names.
- To compare or rank units without a chart, call get_actuals_by_group.
- Suggested follow-ups must be about this app: budget, actuals, utilization, units, Monthly MIS, reports, or what you can look up. Never suggest generic site or DocType questions.
- You cannot build dashboards. Never create Desk Dashboards or Dashboard Charts (create_report builds the report page)."""


def _instructions(name: str) -> str:
	return INSTRUCTIONS.replace("__NAME__", name)


def agents() -> list[Agent]:
	"""The `flow_agents` hook. Flow syncs these on migrate. The agent is named after Master
	Settings' "Assistant Name" (see flow_agent_name). An agent needs a Flow Model, so nothing
	is returned until one is set up (Desk: Flow Provider + Flow Model, or /flow's own setup);
	run `bench --site <site> migrate` afterwards to create the agent. Once it exists, the
	model can be changed on the Flow Agent in Desk."""
	model = frappe.db.get_value("Flow Model", {}, "name", order_by="creation asc")
	if not model:
		return []
	name = flow_agent_name()
	return [
		Agent(
			name=name,
			model=model,
			description="Answers budget, actuals and Monthly MIS questions for the units you can see. Read-only.",
			instructions=_instructions(name),
			tools=TOOLS,
		)
	]


def adopt_previous_agent():
	"""Make the current agent carry over what an admin set on the one it replaces.

	Flow creates a code-owned agent disabled, with no Roles, on the first Flow Model, and
	refuses to rename one that has chats. So when the Assistant Name changes, the agent is
	created fresh under the new name and, here, takes over the old one's enabled state, model
	and Roles (the restriction to some roles must survive a rename), and the old one is
	disabled. Does nothing once the new agent has been set up (it has already adopted, or an
	admin changed it since)."""
	if not frappe.db.exists("DocType", "Flow Agent"):
		return  # Frappe without Flow
	current = f"budget_mis/{flow_agent_name()}"
	if not frappe.db.exists("Flow Agent", current):
		return
	others = frappe.get_all(
		"Flow Agent",
		filters={"app": "budget_mis", "is_system_generated": 1, "name": ("!=", current)},
		fields=["name", "enabled"],
		order_by="modified desc",
	)
	if not others:
		return
	new = frappe.get_doc("Flow Agent", current)
	previous = next((o for o in others if o.enabled), None)
	if previous and not new.enabled and not new.roles:
		old = frappe.get_doc("Flow Agent", previous.name)
		new.enabled = 1
		new.model = old.model
		new.set("roles", [{"role": row.role} for row in old.roles])
		# Server-side Flow setup: copies the previous agent's own
		# model/roles onto the new one; not triggered by a caller's input.
		new.save(ignore_permissions=True)
	for other in others:
		if other.enabled:
			frappe.db.set_value("Flow Agent", other.name, "enabled", 0)


def grant_flow_user_role(doc, method=None):
	"""Give a System User the "Flow User" role so every user can open Budi. Access to data is
	unchanged: each tool runs as that user and applies their own unit/doctype permissions, and
	Website Users are skipped (the role has desk access, which would upgrade them)."""
	if doc.user_type != "System User" or doc.name in ("Administrator", "Guest"):
		return
	if not frappe.db.exists("Role", "Flow User") or "Flow User" in {r.role for r in doc.roles}:
		return
	doc.add_roles("Flow User")


def sync_agent_name(doc, method=None):
	"""Master Settings `on_update`: when the Assistant Name changed, create the agent under
	the new name now rather than at the next migrate, then hand over from the old one
	(adopt_previous_agent). Never blocks saving the settings."""
	before = doc.get_doc_before_save()
	if before is None or before.ai_bot_name == doc.ai_bot_name:
		return
	try:
		if not frappe.db.exists("DocType", "Flow Agent"):
			return
		declared = agents()
		if declared:
			declared[0].sync()
			adopt_previous_agent()
	except Exception:
		frappe.log_error(title="Flow agent rename on Assistant Name change failed")
