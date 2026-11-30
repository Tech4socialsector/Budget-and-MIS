import frappe


def execute():
	"""Delete the old "Trial Balance Check" Home tile.

	Trial Balance Check is now a tab inside Monthly MIS. Its standalone
	App Module Setting record was removed from the fixture, but `bench
	migrate` never deletes a record that disappears from a fixture, so it
	stayed on existing sites and kept showing as a Home tile.
	"""
	if frappe.db.exists("App Module Setting", "trial_balance_check"):
		frappe.delete_doc("App Module Setting", "trial_balance_check", ignore_permissions=True, force=True)
