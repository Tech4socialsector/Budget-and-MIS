import frappe


def execute():
	"""Testing Mode was removed: drop its stored values so no stale flag lingers."""
	frappe.db.delete(
		"Singles",
		{
			"doctype": "ERP Credentials",
			"field": [
				"in",
				[
					"testing_mode",
					"testing_mode_duration_minutes",
					"testing_mode_enabled_at",
					"testing_mode_expires_at",
				],
			],
		},
	)
	frappe.cache().delete_value("budget_mis_testing_mode")
