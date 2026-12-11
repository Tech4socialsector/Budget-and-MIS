"""Regression tests for the request-identity / login helpers in
budget_mis.api.response_crypto (CLAUDE.md trap #4)."""

import frappe
from frappe.tests import IntegrationTestCase

from budget_mis.api import grouped_actuals, response_crypto
from budget_mis.api.response_crypto import is_direct_http_call, require_login, resolve_scope_flag
from budget_mis.tests._helpers import fake_http_request

TARGET = grouped_actuals.group_actuals_ytd
TARGET_PATH = "budget_mis.api.grouped_actuals.group_actuals_ytd"
OTHER_PATH = "budget_mis.api.grouped_actuals.group_actuals_by_gl_code"


class TestIsDirectHttpCall(IntegrationTestCase):
	def test_no_request_is_false(self):
		# console / scheduler / background job: no frappe.local.request
		with fake_http_request():
			del frappe.local.request
			frappe.local.request = None
			self.assertFalse(is_direct_http_call(TARGET))

	def test_v1_cmd(self):
		with fake_http_request(path="/api/method/x", cmd=TARGET_PATH):
			self.assertTrue(is_direct_http_call(TARGET))

	def test_v1_cmd_other_function(self):
		with fake_http_request(path="/api/method/x", cmd=OTHER_PATH):
			self.assertFalse(is_direct_http_call(TARGET))

	def test_v2_path_never_sets_cmd(self):
		with fake_http_request(path=f"/api/v2/method/{TARGET_PATH}"):
			self.assertTrue(is_direct_http_call(TARGET))

	def test_v2_path_other_function(self):
		with fake_http_request(path=f"/api/v2/method/{OTHER_PATH}"):
			self.assertFalse(is_direct_http_call(TARGET))

	def test_reexported_alias_is_recognised(self):
		# foundation_consolidated re-exports grouped_actuals.group_actuals_ytd;
		# identity (not name) comparison must still match.
		alias = "budget_mis.api.foundation_consolidated.group_actuals_ytd"
		self.assertIs(
			__import__("inspect").unwrap(frappe.get_attr(alias)),
			__import__("inspect").unwrap(TARGET),
		)
		with fake_http_request(path=f"/api/v2/method/{alias}"):
			self.assertTrue(is_direct_http_call(TARGET))
		with fake_http_request(path="/api/method/x", cmd=alias):
			self.assertTrue(is_direct_http_call(TARGET))

	def test_unresolvable_path_is_false(self):
		with fake_http_request(path="/api/v2/method/budget_mis.api.nope.nothing"):
			self.assertFalse(is_direct_http_call(TARGET))

	def test_non_method_request_is_false(self):
		with fake_http_request(path="/app/home"):
			self.assertFalse(is_direct_http_call(TARGET))


class TestResolveScopeFlag(IntegrationTestCase):
	def test_internal_call_honours_override(self):
		self.assertTrue(resolve_scope_flag(TARGET, True))
		self.assertFalse(resolve_scope_flag(TARGET, False))
		self.assertFalse(resolve_scope_flag(TARGET, None))

	def test_direct_call_ignores_client_override(self):
		with fake_http_request(path=f"/api/v2/method/{TARGET_PATH}"):
			self.assertTrue(resolve_scope_flag(TARGET, False))
			self.assertTrue(resolve_scope_flag(TARGET, None))
		with fake_http_request(path="/api/method/x", cmd=TARGET_PATH):
			self.assertTrue(resolve_scope_flag(TARGET, False))

	def test_http_call_to_other_function_is_internal_for_this_one(self):
		with fake_http_request(path="/api/method/x", cmd=OTHER_PATH):
			self.assertFalse(resolve_scope_flag(TARGET, False))


class TestRequireLogin(IntegrationTestCase):
	def test_guest_rejected(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				require_login()
		finally:
			frappe.set_user("Administrator")

	def test_logged_in_passes(self):
		frappe.set_user("Administrator")
		self.assertIsNone(require_login())
