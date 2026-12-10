import frappe

from budget_mis.ai.flow import grant_flow_user_role


def execute():
	"""Budi (the Flow agent) is open to every user the "Flow User" role reaches, and each of its
	tools scopes by the calling user's own permissions. Give the role to every existing enabled
	System User; new ones get it via the User `after_insert` hook."""
	if not frappe.db.exists("Role", "Flow User"):
		return  # Frappe without Flow
	for name in frappe.get_all("User", filters={"enabled": 1, "user_type": "System User"}, pluck="name"):
		grant_flow_user_role(frappe.get_doc("User", name))
