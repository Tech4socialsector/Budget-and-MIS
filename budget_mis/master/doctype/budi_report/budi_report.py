"""A saved Budget vs Actual chart + table that Budi built for a user (see
budget_mis/ai/flow.py `create_report` and the Vue page BudiReport.vue). It stores
only the DEFINITION - what to group by, which period, which names - never any
figures: the page computes them on every open, scoped to whoever is VIEWING it
(budget_mis/api/budi_reports.py), so a report shared with a more restricted user
never shows the creator's wider numbers."""

import json

import frappe
from frappe.model.document import Document


class BudiReport(Document):
	def validate(self):
		if not self.names:
			return
		try:
			names = json.loads(self.names)
		except ValueError:
			names = None
		if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
			frappe.throw("'Only These' must be a JSON list of text values, e.g. [\"APU\", \"APPI\"].")
