"""Shared helpers for the security regression tests (not a test module)."""

import contextlib
from types import SimpleNamespace

import frappe

_MISSING = object()


@contextlib.contextmanager
def fake_http_request(path="/", cmd=None):
	"""Pretend the current request is an HTTP request to `path`, with an
	optional v1 form_dict.cmd. Restores the previous frappe.local state."""
	old_request = getattr(frappe.local, "request", _MISSING)
	old_form = getattr(frappe.local, "form_dict", _MISSING)
	frappe.local.request = SimpleNamespace(path=path)
	frappe.local.form_dict = frappe._dict({"cmd": cmd} if cmd else {})
	try:
		yield
	finally:
		if old_request is _MISSING:
			del frappe.local.request
		else:
			frappe.local.request = old_request
		if old_form is _MISSING:
			del frappe.local.form_dict
		else:
			frappe.local.form_dict = old_form


def make_user(email):
	"""Plain desk user with no roles that grant Finance admin."""
	if frappe.db.exists("User", email):
		return frappe.get_doc("User", email)
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "SecTest",
			"send_welcome_email": 0,
			"enabled": 1,
		}
	)
	user.flags.ignore_permissions = True
	user.insert()
	return user


def make_finance_access(user, unit_rows, name="SECTEST-TMP"):
	"""Create a Finance user access doc for `user` with mapping rows
	[{unit, cost_center, location_code}]. Names are forced (naming-series
	counter is out of sync) and link/mandatory checks are skipped, so the
	rows may reference fake master data. Rolled back by the test framework."""
	doc = frappe.get_doc(
		{
			"doctype": "Finance user access",
			"user": user,
			"mapping": [dict(r) for r in unit_rows],
		}
	)
	doc.flags.name_set = True
	doc.name = name
	doc.flags.ignore_mandatory = True
	doc.flags.ignore_links = True
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc
