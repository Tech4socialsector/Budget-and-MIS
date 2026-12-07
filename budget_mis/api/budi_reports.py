"""Backend for the Budi report page (frontend/src/pages/BudiReport.vue): the chart + table
that Budi's `create_report` tool saves as a Budi Report and links to.

Only System Manager and Finance MIS Admin may open or list these (the same roles Budi lets
create them). The role is enforced HERE, on a genuine HTTP call, not just by the page
(CLAUDE.md trap #5). A report stores only its definition; the figures are computed on every
open from `_group_rows` - which scopes by the VIEWING user (get_allowed_units, trap #6) and
whose cache key carries that user (trap #3) - so a report opened by a more restricted user
never shows the creator's wider numbers."""

import json

import frappe

from budget_mis.api.response_crypto import is_direct_http_call
from budget_mis.utils import guest_api, is_finance_admin

MAX_ROWS = 25


def can_manage_reports(user: str | None = None) -> bool:
	"""System Manager or Finance MIS Admin - the app's own is_finance_admin()."""
	return is_finance_admin(user)


def _require_role(fn):
	if is_direct_http_call(fn) and not can_manage_reports():
		frappe.throw("Not permitted", frappe.PermissionError)


def row_names(rows: list[dict], by: str, wanted: list[str] | None) -> list[dict]:
	"""Keep only the rows the report names (Unit code, Operating Unit name or head), matching
	the label before ' (' too, since a Unit row's label is 'APU (Azim Premji University)'."""
	if not wanted:
		return rows
	keep = {" ".join(str(n).split()).lower() for n in wanted}
	return [
		r for r in rows if r["name"].lower() in keep or r["name"].split(" (")[0].lower() in keep
	]


@guest_api
def get_report(name: str) -> dict:
	from budget_mis.ai import flow  # lazy: needs frappe.flow, which only newer Frappe has

	_require_role(get_report)
	doc = frappe.get_doc("Budi Report", name)
	doc.check_permission("read")
	month = doc.month or flow._last_completed_month()
	financial_year = doc.financial_year or frappe.db.get_single_value(
		"Master Settings", "current_financial_year"
	)
	wanted = json.loads(doc.names) if doc.names else None
	rows = row_names(flow._group_rows(doc.report_by, month, doc.financial_year or None), doc.report_by, wanted)
	return {
		"name": doc.name,
		"title": doc.report_title,
		"by": doc.report_by,
		"metric": doc.metric,
		"month": month,
		"financial_year": financial_year,
		"created_by": doc.owner,
		"created_on": str(doc.creation),
		"rows": rows[:MAX_ROWS],
		"truncated": len(rows) > MAX_ROWS,
	}


@guest_api
def list_reports() -> list[dict]:
	_require_role(list_reports)
	return frappe.get_list(
		"Budi Report",
		fields=["name", "report_title", "report_by", "metric", "month", "financial_year", "owner", "creation"],
		order_by="creation desc",
		limit=100,
	)
