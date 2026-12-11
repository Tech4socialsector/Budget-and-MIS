import unittest

from budget_mis.api.dashboard_explorer_core import (
	NON_STATE,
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

STRUCTURE = [
	{
		"name": "OPERATING  EXPENSES",
		"sequence_id": 1,
		"items": [],
		"sub_heads": [
			{
				"name": "Travel Expenses",
				"sequence_id": 10,
				"items": [
					{"name": "Domestic travel", "sequence_id": 11},
					{"name": "Local conveyance", "sequence_id": 12},
				],
			},
		],
	},
	{
		"name": "CAPITAL  EXPENSES",
		"sequence_id": 50,
		"sub_heads": [],
		"items": [
			{"name": "Computers", "sequence_id": 51},
		],
	},
]
SEQ = {"DOMESTIC TRAVEL": 11, "LOCAL CONVEYANCE": 12, "COMPUTERS": 51}

SETTINGS = [
	{
		"settings_doc": "c1",
		"label": "Schools",
		"combination_settings": [{"is_this_sub_item": 0, "hide_number": 0}],
		"grouped_units": [
			{
				"unit": "U1",
				"cost_centers": ["CC-A"],
				"locations": ["L-1"],
				"cost_centers_erp": ["1001"],
				"locations_erp": ["BLR"],
			},
			{"unit": "U2", "cost_centers": [], "locations": [], "cost_centers_erp": [], "locations_erp": []},
		],
	},
	{
		"settings_doc": "c2",
		"label": "Sub card",
		"combination_settings": [{"is_this_sub_item": 1, "hide_number": 0}],
		"grouped_units": [
			{"unit": "U1", "cost_centers": [], "locations": [], "cost_centers_erp": [], "locations_erp": []}
		],
	},
	{
		"settings_doc": "c3",
		"label": "Hidden",
		"combination_settings": [{"is_this_sub_item": 0, "hide_number": 1}],
		"grouped_units": [
			{"unit": "U1", "cost_centers": [], "locations": [], "cost_centers_erp": [], "locations_erp": []}
		],
	},
]


def month_row(name, april=0, may=0, march=0):
	row = {
		m: 0
		for m in (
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
	}
	row.update({"type_of_expense": name, "april": april, "may": may, "march": march})
	return row


class TestExplorerCore(unittest.TestCase):
	def setUp(self):
		self.items, self.index = build_item_index(STRUCTURE)

	def test_item_index_uses_head_for_items_without_sub_head(self):
		names = {(i["head"], i["sub"], i["name"]) for i in self.items}
		self.assertIn(("CAPITAL  EXPENSES", "CAPITAL  EXPENSES", "Computers"), names)
		self.assertIn(("OPERATING  EXPENSES", "Travel Expenses", "Domestic travel"), names)

	def test_entries_skip_sub_items_and_hidden_cards(self):
		entries = explorer_entries(SETTINGS)
		self.assertEqual([e["card"] for e in entries], ["Schools", "Schools"])

	def test_entries_scoped_by_unit(self):
		entries = explorer_entries(SETTINGS, allowed_units={"U2"})
		self.assertEqual([e["unit"] for e in entries], ["U2"])
		self.assertEqual(explorer_entries(SETTINGS, allowed_units=set()), [])

	def test_budget_and_actuals_land_on_the_same_cell(self):
		entries = explorer_entries(SETTINGS)
		parents = [
			{"name": "FB1", "set_id": "U1", "cost_center": "CC-A", "location_code": "L-1"},
			{
				"name": "FB2",
				"set_id": "U1",
				"cost_center": "CC-B",
				"location_code": "L-1",
			},  # other cost center
			{
				"name": "FB3",
				"set_id": "U2",
				"cost_center": "CC-Z",
				"location_code": "L-9",
			},  # empty lists = any
		]
		by_parent = {
			"FB1": [month_row(" Domestic travel ", april=100, may=50)],
			"FB2": [month_row("Domestic travel", april=999)],
			"FB3": [month_row("Computers", march=70), month_row("Not in master", april=5)],
		}
		actuals = [
			{
				"business_unit": "U1",
				"deptid": "1001",
				"operating_unit": "BLR",
				"accounting_period": 1,
				"sequence_id": 11,
				"type_of_expense": "Domestic travel",
				"total_posted_amt": 80,
			},
			{
				"business_unit": "U1",
				"deptid": "9999",
				"operating_unit": "BLR",
				"accounting_period": 1,
				"sequence_id": 11,
				"type_of_expense": "Domestic travel",
				"total_posted_amt": 500,
			},  # other dept
			{
				"business_unit": "U1",
				"deptid": "1001",
				"operating_unit": "BLR",
				"accounting_period": 3,
				"sequence_id": 11,
				"type_of_expense": "Domestic travel",
				"total_posted_amt": 40,
			},  # after last period
		]
		cells = aggregate(entries, self.index, parents, by_parent, actuals, SEQ, last_period=2)
		travel = self.index[(11, "Domestic travel")]
		computers = self.index[(51, "Computers")]
		self.assertEqual(cells[(0, 0, travel, 0)], [100.0, 80.0])
		self.assertEqual(cells[(0, 0, travel, 1)], [50.0, 0.0])
		self.assertEqual(cells[(1, 0, computers, 11)], [70.0, 0.0])
		self.assertNotIn((0, 0, travel, 2), cells)
		total_budget = sum(c[0] for c in cells.values())
		self.assertEqual(total_budget, 220.0)  # FB2 and the unmapped item are dropped

	def test_gl_breakup_actuals_only_and_sorted(self):
		entries = explorer_entries(SETTINGS)[:1]
		rows = [
			{
				"business_unit": "U1",
				"deptid": "1001",
				"operating_unit": "BLR",
				"accounting_period": 1,
				"sequence_id": 11,
				"account": "520110",
				"total_posted_amt": 30,
				"actuals_type_of_expenses": "Air",
			},
			{
				"business_unit": "U1",
				"deptid": "1001",
				"operating_unit": "BLR",
				"accounting_period": 2,
				"sequence_id": 11,
				"account": "520120",
				"total_posted_amt": 70,
			},
			{
				"business_unit": "U1",
				"deptid": "1001",
				"operating_unit": "BLR",
				"accounting_period": 5,
				"sequence_id": 11,
				"account": "520110",
				"total_posted_amt": 1000,
			},
		]
		out = gl_breakup(entries, rows, [11], from_period=1, through_period=2)
		self.assertEqual([r["gl_code"] for r in out], ["520120", "520110"])
		self.assertEqual(out[1]["type_of_expense"], "Air")
		self.assertEqual(out[0]["sequence_id"], 11)
		# a range that starts later leaves out the earlier months
		self.assertEqual(
			[r["gl_code"] for r in gl_breakup(entries, rows, [11], from_period=2, through_period=5)],
			["520110", "520120"],
		)
		# no sequence filter: every item; an unknown item: nothing
		self.assertEqual(len(gl_breakup(entries, rows, None, 1, 12)), 2)
		self.assertEqual(gl_breakup(entries, rows, [99], 1, 12), [])

	def test_sub_operating_unit_is_the_breakup_table(self):
		blank = {"cost_centers": [], "cost_centers_erp": [], "locations": [], "locations_erp": []}
		card = lambda u: {  # noqa: E731
			"label": "Any card",
			"combination_settings": [{"is_this_sub_item": 0, "hide_number": 0}],
			"grouped_units": [{"unit": u, **blank}],
		}
		subs = StateFinder(
			table_entries({"District Institutes": [card("U1")], "Schools": [card("U2")]}), fallback=""
		)
		self.assertEqual(subs.labels, ["District Institutes", "Schools", ""])
		states = StateFinder([{"card": "Karnataka", "unit": "U2", **blank}])
		both = PairFinder(states, subs)
		row = {"set_id": "U2", "cost_center": "C", "location_code": "L"}
		# Karnataka (0) and Schools (1): 0 * 3 + 1.
		self.assertEqual(both.of_budget(row), 1)
		# Neither a state nor a table: Non State based (1) and none (2): 1 * 3 + 2.
		self.assertEqual(both.of_budget({**row, "set_id": "U9"}), 5)

	def test_sub_items_fill_in_where_no_table_matches(self):
		gu = lambda u: {"unit": u, "cost_centers": [], "locations": []}  # noqa: E731
		tree = {
			"label": "Health",
			"children": [
				{
					"label": " Clinics ",
					"grouped_units": [gu("U5")],
					"children": [{"grouped_units": [gu("U6")]}],
				},
				{"label": "", "grouped_units": [gu("U7")]},
			],
		}
		blank = {"cost_centers": [], "cost_centers_erp": [], "locations": [], "locations_erp": []}
		table = [{"card": "Hospital", "unit": "U6", **blank}]
		subs = StateFinder(table + sub_item_entries([tree]), fallback="")
		self.assertEqual(subs.labels, ["Hospital", "Clinics", ""])
		row = {"cost_center": "C", "location_code": "L"}
		self.assertEqual(subs.of_budget({**row, "set_id": "U5"}), 1)  # its sub-item
		self.assertEqual(subs.of_budget({**row, "set_id": "U6"}), 0)  # the table wins
		self.assertEqual(subs.of_budget({**row, "set_id": "U7"}), 2)  # unnamed: none

	def test_states_follow_monthly_mis_state_cards(self):
		blank = {"cost_centers": [], "cost_centers_erp": []}
		state_settings = [
			{
				"label": " Karnataka ",
				"combination_settings": [{"is_this_sub_item": 0, "hide_number": 1}],
				"grouped_units": [{"unit": "U1", "locations": ["L-1"], "locations_erp": ["BLR"], **blank}],
			},
			{
				"label": "Sub row",
				"combination_settings": [{"is_this_sub_item": 1, "hide_number": 0}],
				"grouped_units": [{"unit": "U1", "locations": [], "locations_erp": [], **blank}],
			},
			{
				"label": "Karnataka",
				"combination_settings": [{"is_this_sub_item": 0, "hide_number": 0}],
				"grouped_units": [{"unit": "U2", "locations": ["L-9"], "locations_erp": ["KLB"], **blank}],
			},
		]
		states = StateFinder(state_entries(state_settings, ["Karnataka", "Rajasthan"]))
		# Hidden cards count, sub-items and non-states don't, and the same name is one state.
		self.assertEqual(states.labels, ["Karnataka", NON_STATE])
		self.assertEqual(states.of_budget({"set_id": "U1", "cost_center": "X", "location_code": "L-1"}), 0)
		self.assertEqual(states.of_budget({"set_id": "U1", "cost_center": "X", "location_code": "L-2"}), 1)
		self.assertEqual(states.of_actual({"business_unit": "U2", "deptid": "1", "operating_unit": "KLB"}), 0)
		self.assertEqual(states.of_actual({"business_unit": "U3", "deptid": "1", "operating_unit": "KLB"}), 1)

		entries = explorer_entries(SETTINGS)
		parents = [
			{"name": "FB1", "set_id": "U2", "cost_center": "C", "location_code": "L-9"},
			{"name": "FB2", "set_id": "U2", "cost_center": "C", "location_code": "L-5"},
		]
		by_parent = {"FB1": [month_row("Computers", april=10)], "FB2": [month_row("Computers", april=4)]}
		actuals = [
			{
				"business_unit": "U2",
				"deptid": "1",
				"operating_unit": op,
				"accounting_period": 1,
				"sequence_id": 51,
				"type_of_expense": "Computers",
				"account": gl,
				"total_posted_amt": amt,
			}
			for op, gl, amt in (("KLB", "500", 7), ("XYZ", "600", 3))
		]
		cells = aggregate(entries, self.index, parents, by_parent, actuals, SEQ, states=states)
		computers = self.index[(51, "Computers")]
		self.assertEqual(cells[(1, 0, computers, 0)], [10.0, 7.0])
		self.assertEqual(cells[(1, 1, computers, 0)], [4.0, 3.0])
		# GL codes for one entry in one state leave the other state's rows out.
		out = gl_breakup([(entries[1], 1)], actuals, None, 1, 12, states=states)
		self.assertEqual([r["gl_code"] for r in out], ["600"])
