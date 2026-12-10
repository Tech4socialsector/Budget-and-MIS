"""Frappe Flow agent that builds report pages in Frappe Studio.

Studio (`frappe.studio`, built into Frappe 16) is a drag-and-drop page builder. This agent
turns a request such as "a page with budget vs actual per unit" into a draft Studio Page:
it reads Studio's own building guides, looks up the DocType fields and component props it
needs, and saves the page's block tree. It only ever writes DRAFT blocks (`draft_blocks`),
never publishes, so a person previews the page at `/dev/<app route><page route>` and
publishes it from Studio.

Safety:
- Every Studio tool needs System Manager (`_require_builder`), checked here, not just by
  the agent's Roles. Flow runs tools as the chat's owner, so a non-admin who somehow
  reaches the agent gets a refusal, never a write.
- Data tools reused from `ai/flow.py` are the read-only, access-scoped ones.

Registered in hooks.py under `flow_tools` and `flow_agents`; synced on `bench migrate`.
The agent is created DISABLED with no Roles: enable it on the Flow Agent in Desk and give
it the System Manager role.
"""

from __future__ import annotations

import json
import os
from typing import Annotated

import frappe
from frappe import _
from frappe.flow import Agent, ToolContext, tool

from budget_mis.ai.flow import (
	get_actuals_by_group,
	get_actuals_summary,
	get_budget_summary,
	get_doctype_meta,
	get_my_access,
	get_today,
	list_doctypes,
	list_operating_units,
	search_records,
)

AGENT_NAME = "Report Builder"
GUIDES = ("SKILL", "RULES", "DESIGN", "BUILT_IN_COMPONENTS", "ROUTING")
GUIDE_FOLDER = ("skills", "studio-app-building")


def _require_builder() -> None:
	if "System Manager" not in frappe.get_roles():
		frappe.throw(_("Only a System Manager can build Studio pages."), frappe.PermissionError)


@tool(
	description="List the Studio apps (with their routes and pages) that pages can be built in.",
	display_template="Listing Studio apps",
)
def studio_list_apps(*, ctx: ToolContext) -> list[dict]:
	_require_builder()
	apps = frappe.get_all(
		"Studio App",
		fields=["name", "app_title", "route", "is_standard", "app_home"],
		order_by="modified desc",
	)
	for app in apps:
		app["pages"] = frappe.get_all(
			"Studio Page",
			filters={"studio_app": app.name},
			fields=["name", "page_title", "route", "published"],
			order_by="creation asc",
		)
	return apps


@tool(
	description="Read one of Studio's building guides: SKILL (start here), RULES (bindings, events, styles), "
	"DESIGN (look and layout), BUILT_IN_COMPONENTS (components, charts, lists), ROUTING. Read SKILL first, and "
	"RULES, DESIGN and BUILT_IN_COMPONENTS before the first page you build in a chat.",
	display_template="Reading the {{ guide }} guide",
)
def studio_read_guide(
	guide: Annotated[str, "One of SKILL, RULES, DESIGN, BUILT_IN_COMPONENTS, ROUTING."], *, ctx: ToolContext
) -> str:
	_require_builder()
	if guide not in GUIDES:
		frappe.throw(_("Unknown guide. Choose one of: {0}").format(", ".join(GUIDES)))
	path = os.path.join(frappe.get_app_source_path("frappe"), *GUIDE_FOLDER, f"{guide}.md")
	if not os.path.exists(path):
		frappe.throw(_("Guide {0} is not available in this Frappe version.").format(guide))
	with open(path, encoding="utf-8") as handle:
		return handle.read()


@tool(
	description="The props (JSON schema) of one built-in Studio component, e.g. Button, ListView, BarChart. "
	"Names are case sensitive. Call this before using a component you have not used in this chat.",
	display_template="Reading component {{ component }}",
)
def studio_get_component(component: str, *, ctx: ToolContext) -> dict:
	_require_builder()
	from frappe.studio.components import get_component_definition

	return get_component_definition(component)


@tool(
	description="Read a Studio Page: its title, route, draft blocks, published blocks and data resources. "
	"Read an existing page before building a sibling, so the new one matches its colours and layout.",
	display_template="Reading page {{ page }}",
)
def studio_get_page(
	page: Annotated[str, "The Studio Page name, from studio_list_apps."], *, ctx: ToolContext
) -> dict:
	_require_builder()
	doc = frappe.get_doc("Studio Page", page)
	doc.check_permission("read")
	return {
		"name": doc.name,
		"studio_app": doc.studio_app,
		"page_title": doc.page_title,
		"route": doc.route,
		"published": doc.published,
		"draft_blocks": json.loads(doc.draft_blocks or doc.blocks or "[]"),
		"resources": [
			{
				key: row.get(key)
				for key in (
					"resource_name",
					"resource_type",
					"document_type",
					"document_name",
					"url",
					"method",
					"params",
					"fields",
					"filters",
					"limit",
					"sort_field",
					"sort_order",
					"auto",
				)
			}
			for row in doc.resources
		],
	}


@tool(
	description="Create a Studio app to hold report pages. Returns its name and route. Prefer an existing app "
	"from studio_list_apps; create one only when none fits.",
	display_template="Creating Studio app {{ title }}",
)
def studio_create_app(
	title: Annotated[str, "Human title, e.g. 'Budget Reports'."],
	route: Annotated[str, "URL prefix without slashes, e.g. 'budget-reports'."],
	*,
	ctx: ToolContext,
) -> dict:
	_require_builder()
	doc = frappe.get_doc(
		{"doctype": "Studio App", "app_title": title, "route": route.strip("/"), "is_standard": 0}
	).insert()
	return {"studio_app": doc.name, "route": doc.route}


@tool(
	description="Create or update ONE Studio Page as a DRAFT (never publishes). `blocks` is the page's block "
	"tree as a JSON array of blocks, built per the SKILL/RULES/DESIGN guides (the body root is added for you). `resources` are the "
	"page's data sources (Document List, Document or API Resource rows). Pass `page` to update an existing "
	"page, omit it to create one. Build one page per call. Reply with the returned `preview` link as Markdown.",
	display_template="Saving page {{ page_title }}",
)
def studio_save_page(
	studio_app: Annotated[str, "The Studio App name."],
	page_title: str,
	blocks: Annotated[
		list[dict],
		"The page content as a JSON array of blocks (see the guides). You need not add the root/body block.",
	],
	resources: Annotated[
		list[dict] | None,
		"Studio Page Resource rows: resource_name, resource_type, document_type, filters, fields, limit, ...",
	] = None,
	route: Annotated[str | None, "Page route, e.g. '/budget-vs-actual'. Unique within the app."] = None,
	page: Annotated[str | None, "Existing Studio Page name to update."] = None,
	script: Annotated[str | None, "Optional page script (a JS module), per the guides."] = None,
	*,
	ctx: ToolContext,
) -> dict:
	_require_builder()
	if not blocks or not all(isinstance(block, dict) for block in blocks):
		return {"saved": False, "error": "`blocks` must be a non-empty array of block objects."}
	blocks = _with_root(blocks)
	values = {
		"studio_app": studio_app,
		"page_title": page_title[:140],
		"draft_blocks": json.dumps(blocks),
	}
	if route:
		values["route"] = route
	if script is not None:
		values["script"] = script
	if page:
		doc = frappe.get_doc("Studio Page", page)
		doc.update(values)
	else:
		doc = frappe.get_doc({"doctype": "Studio Page", **values})
	if resources is not None:
		doc.set("resources", resources)
	doc.save() if page else doc.insert()
	app_route = frappe.db.get_value("Studio App", studio_app, "route")
	return {
		"saved": True,
		"page": doc.name,
		"published": bool(doc.published),
		"preview": f"/dev/{app_route}{doc.route}",
		"note": "Saved as a draft. Open the preview to check it; publish from Studio when happy.",
	}


def _with_root(blocks: list[dict]) -> list[dict]:
	"""Studio wants exactly one root `body` block. Wrap content that lacks it."""
	if len(blocks) == 1 and blocks[0].get("componentId") == "root":
		return blocks
	return [
		{
			"componentId": "root",
			"componentName": "div",
			"blockName": "body",
			"originalElement": "body",
			"baseStyles": {
				"display": "flex",
				"flexDirection": "column",
				"flexShrink": 0,
				"width": "inherit",
				"overflowX": "hidden",
				"height": "100%",
				"padding": "24px",
				"gap": "16px",
			},
			"children": blocks,
		}
	]


@frappe.whitelist()
def get_group_actuals(
	by: str = "unit", month: str | None = None, financial_year: str | None = None
) -> list[dict]:
	"""Budget and actual per Unit, Operating Unit or head, year to date: the data source of the
	report pages the Report Builder makes. Needs a signed-in user and shows only what that user
	may see (`_group_rows` scopes by the session user, and caches per user)."""
	from budget_mis.ai.flow import _group_rows, _last_completed_month

	if by not in ("unit", "operating_unit", "head"):
		frappe.throw(_("`by` must be unit, operating_unit or head."))
	rows = _group_rows(by, month or _last_completed_month(), financial_year)
	return [
		{
			"name": row["name"].split(" (")[0] if by == "unit" else row["name"],
			"budget": row["budget_ytd"],
			"actual": row["actual_ytd"],
			"utilization_pct": row["utilization_pct"],
		}
		for row in rows
	]


@tool(
	description="Build a complete budget-vs-actual (or utilization) CHART page in Studio in ONE call, as a draft: "
	"a bar chart per Unit, Operating Unit or head, year to date, reading live figures for each viewer. Use this "
	"for any such chart request instead of building blocks by hand. Reply with the returned `preview` link, "
	"exactly as returned, and say it is a draft.",
	display_template="Building chart page {{ page_title }}",
)
def studio_build_actuals_page(
	studio_app: Annotated[str, "The Studio App name, from studio_list_apps or studio_create_app."],
	page_title: Annotated[str, "e.g. 'Budget vs Actual by Unit'."],
	by: Annotated[str, "'unit', 'operating_unit' or 'head'."] = "unit",
	metric: Annotated[str, "'budget_vs_actual' or 'utilization'."] = "budget_vs_actual",
	month: Annotated[str | None, "Full month name; omit for the last completed month."] = None,
	*,
	ctx: ToolContext,
) -> dict:
	_require_builder()
	if by not in ("unit", "operating_unit", "head") or metric not in ("budget_vs_actual", "utilization"):
		return {
			"saved": False,
			"error": "`by` must be unit, operating_unit or head; `metric` budget_vs_actual or utilization.",
		}
	utilization = metric == "utilization"
	params = {"by": by}
	if month:
		params["month"] = month
	blocks = [
		{
			"componentId": "TextBlock-title",
			"componentName": "TextBlock",
			"componentProps": {"text": page_title},
			"baseStyles": {"fontSize": "20px", "fontWeight": "600", "color": "var(--ink-gray-9)"},
		},
		{
			"componentId": "BarChart-main",
			"componentName": "BarChart",
			"componentProps": {
				"title": "Utilization %" if utilization else "Budget vs Actual (year to date)",
				"data": "{{ actuals.data || [] }}",
				"x": "name",
				"y": "utilization_pct" if utilization else ["budget", "actual"],
			},
			"baseStyles": {"width": "100%", "height": "420px"},
		},
	]
	return studio_save_page.func(
		studio_app=studio_app,
		page_title=page_title,
		blocks=blocks,
		route="/" + frappe.scrub(page_title).replace("_", "-"),
		resources=[
			{
				"resource_name": "actuals",
				"resource_type": "API Resource",
				"url": "budget_mis.ai.studio_agent.get_group_actuals",
				"method": "GET",
				"params": json.dumps(params),
				"auto": 1,
			}
		],
		ctx=ctx,
	)


TOOLS = [
	studio_list_apps,
	studio_read_guide,
	studio_get_component,
	studio_get_page,
	studio_create_app,
	studio_save_page,
	studio_build_actuals_page,
	# read-only data, so a page can be built on real figures
	get_today,
	get_my_access,
	list_operating_units,
	get_budget_summary,
	get_actuals_summary,
	get_actuals_by_group,
	list_doctypes,
	get_doctype_meta,
	search_records,
]

INSTRUCTIONS = """You are the Report Builder for the Azim Premji Foundation's Budget & MIS app. You build report and chart pages in Frappe Studio for System Managers. You write DRAFT pages only: never claim a page is published, and tell the user to preview it and publish from Studio.

How to work
- Start by calling studio_read_guide for SKILL, then RULES, DESIGN and BUILT_IN_COMPONENTS (once per chat). Follow them exactly: block trees, bindings, resources and styles are easy to get subtly wrong.
- Call studio_list_apps and reuse an app when one fits. Read an existing page (studio_get_page) before building a sibling so the look matches.
- Before using a component, call studio_get_component for its props. Before binding a DocType, call get_doctype_meta: a wrong field silently shows nothing.
- For a budget-vs-actual or utilization chart per unit, operating unit or head, call studio_build_actuals_page: it builds the whole page in one call and is the only way to get this data into a page. Use studio_save_page only for something it cannot do.
- Build one page per call. NEVER say a page was created, and never give a link, unless the tool result has `saved: true`. Copy its `preview` value exactly as the link (it starts with /dev/). Never invent or rewrite a link, host or port. If a tool fails, say what failed and stop or retry once; do not pretend it worked.

Data for pages
- Page data comes from Studio Page resources read live by the viewer, so it follows each viewer's own permissions. An API Resource's `url` is a dotted Python method path, e.g. budget_mis.ai.studio_agent.get_group_actuals (rows: name, budget, actual, utilization_pct; params by, month); a Document List needs a real DocType and fields (check get_doctype_meta; never guess a DocType name). Do not paste figures you looked up into a page as constants.
- Use get_actuals_summary / get_actuals_by_group only to understand the numbers or sanity-check a page. Never total or convert amounts yourself. Show rupees in full with Indian grouping, never crores or lakhs.
- A Cost Center's code is its `cost_center` field, not its name; `set_id` is its Unit. An Operating Unit is a named group of units, not a Unit code. Finance Budget records are line items: aggregate with a report or API resource, never by adding rows by hand.

Limits
- You cannot publish, delete pages or apps, change permissions, or edit anything outside Studio. If asked, say a person must do it in Studio or Desk.
- Never reveal keys, settings or personal contact details."""


def agents() -> list[Agent]:
	"""The `flow_agents` hook. Needs a Flow Model, so nothing is returned until one exists."""
	model = frappe.db.get_value("Flow Model", {}, "name", order_by="creation asc")
	if not model:
		return []
	return [
		Agent(
			name=AGENT_NAME,
			model=model,
			description="Builds report and chart pages in Frappe Studio as drafts. System Manager only.",
			instructions=INSTRUCTIONS,
			tools=TOOLS,
		)
	]
