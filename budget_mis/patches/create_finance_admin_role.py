import frappe


def execute():
	"""The "Finance MIS Admin" role (the app's `is_finance_admin()` already treats it as an admin, but it was never created), which (with System Manager) may have Budi build report pages
	(budi_report.py / ai/flow.py create_report). Runs before doctype sync because the Budi Report
	doctype's permissions name this role."""
	if not frappe.db.exists("Role", "Finance MIS Admin"):
		frappe.get_doc({"doctype": "Role", "role_name": "Finance MIS Admin", "desk_access": 1}).insert(
			ignore_permissions=True
		)
