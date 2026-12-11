"""Regression tests for the hardening that is not about unit scoping:
POST-only write endpoints, type hints on every whitelisted function, the AI
assistant's read scope, and the removal of Testing Mode."""

import importlib
import inspect
import pkgutil

import frappe
from frappe.tests import IntegrationTestCase

from budget_mis.api import response_crypto as rc
from budget_mis.tests._helpers import fake_http_request, make_user

# Endpoints that write, commit or enqueue: a plain GET (link, image tag, prefetch)
# must never be able to trigger them.
POST_ONLY = {
	"budget_mis.api.erp_data_backfill.sync_now",
	"budget_mis.api.gl_code_sync.sync_missing_expenses_line_items",
	"budget_mis.api.budget_import.commit_budget_import",
	"budget_mis.ai.assistant.send_message",
	"budget_mis.ai.guide_review.approve_guide_suggestion",
	"budget_mis.ai.guide_review.reject_guide_suggestion",
}


def _whitelisted_functions():
	found = {}
	for package in ("budget_mis.api", "budget_mis.ai"):
		pkg = importlib.import_module(package)
		for info in pkgutil.iter_modules(pkg.__path__):
			module = importlib.import_module(f"{package}.{info.name}")
			for name, fn in inspect.getmembers(module, inspect.isfunction):
				if fn.__module__ == module.__name__ and fn in frappe.whitelisted:
					found[f"{module.__name__}.{name}"] = fn
	return found


class TestWriteEndpointsArePostOnly(IntegrationTestCase):
	def test_write_endpoints_only_allow_post(self):
		functions = _whitelisted_functions()
		for path in POST_ONLY:
			self.assertIn(path, functions, f"{path} is no longer whitelisted")
			self.assertEqual(
				list(frappe.allowed_http_methods_for_whitelisted_func[functions[path]]),
				["POST"],
				f"{path} must be POST-only",
			)

	def test_read_endpoints_still_allow_get(self):
		# the frontend downloads/reads these via GET as well as POST
		functions = _whitelisted_functions()
		for path in (
			"budget_mis.api.budget_summary.get_budget_summary",
			"budget_mis.api.monthly_mis_export.export_monthly_mis",
			"budget_mis.api.response_crypto.get_response_key",
		):
			methods = frappe.allowed_http_methods_for_whitelisted_func[functions[path]]
			self.assertIn("GET", methods, f"{path} must stay GET-capable")

	def test_guest_api_works_bare_and_with_methods(self):
		from budget_mis.utils import guest_api

		@guest_api
		def bare(x: int | None = None):
			return x

		@guest_api(methods=["POST"])
		def post_only(x: int | None = None):
			return x

		self.assertIn("GET", frappe.allowed_http_methods_for_whitelisted_func[bare])
		self.assertIn("POST", frappe.allowed_http_methods_for_whitelisted_func[bare])
		self.assertEqual(list(frappe.allowed_http_methods_for_whitelisted_func[post_only]), ["POST"])
		# both stay registered for guests (login is enforced inside) and keep the signature
		self.assertIn(bare, frappe.guest_methods)
		self.assertIn("x", inspect.signature(post_only).parameters)


class TestWhitelistedFunctionsAreTyped(IntegrationTestCase):
	def test_every_parameter_has_a_type_hint(self):
		# Frappe validates arguments against these hints; an unhinted whitelisted
		# function accepts any shape the client sends.
		missing = []
		for path, fn in _whitelisted_functions().items():
			for name, param in inspect.signature(fn).parameters.items():
				if name in ("self", "args", "kwargs") or param.kind in (
					param.VAR_POSITIONAL,
					param.VAR_KEYWORD,
				):
					continue
				if param.annotation is inspect.Parameter.empty:
					missing.append(f"{path}({name})")
		self.assertEqual(missing, [], "whitelisted parameters without a type hint")


class TestAssistantReadScope(IntegrationTestCase):
	def setUp(self):
		from budget_mis.ai import tools

		self.tools = tools
		self.addCleanup(frappe.set_user, "Administrator")

	def _user_with_roles(self, email, *roles):
		user = make_user(email)
		for role in roles:
			if frappe.db.exists("Role", role) and role not in [r.role for r in user.roles]:
				user.append("roles", {"role": role})
		user.flags.ignore_permissions = True
		user.save()
		return user

	def test_system_manager_is_a_full_reader(self):
		frappe.set_user("Administrator")
		self.assertTrue(self.tools._is_full_reader())
		self.tools._require_allowed_doctype("Error Log")  # does not raise

	def test_finance_admin_without_system_manager_is_limited_to_budget_doctypes(self):
		if not frappe.db.exists("Role", "Finance MIS Admin"):
			self.skipTest("Finance MIS Admin role is created by a patch that has not run")
		self._user_with_roles("sectest-fin-admin@example.com", "Finance MIS Admin")
		frappe.set_user("sectest-fin-admin@example.com")
		self.assertFalse(self.tools._is_full_reader())
		with self.assertRaises(frappe.PermissionError):
			self.tools._require_allowed_doctype("Error Log")
		with self.assertRaises(frappe.PermissionError):
			self.tools._require_allowed_doctype("Communication")

	def test_secret_doctypes_are_blocked_even_for_system_manager(self):
		frappe.set_user("Administrator")
		for doctype in ("ERP Credentials", "Master Settings", "User"):
			with self.assertRaises(frappe.PermissionError):
				self.tools._require_allowed_doctype(doctype)

	def test_clean_csv_rejects_values_that_would_disable_scoping(self):
		for value in (",", " ", " , ", [], [""], None, ""):
			self.assertIsNone(self.tools._clean_csv(value), repr(value))
		self.assertEqual(self.tools._clean_csv("A, B"), "A,B")
		self.assertEqual(self.tools._clean_csv(["A", " ", "B"]), "A,B")


class TestTestingModeIsGone(IntegrationTestCase):
	def test_no_bypass_in_code(self):
		for name in ("is_testing_mode", "_testing_mode_expired", "DEFAULT_TESTING_MODE_MAX_MINUTES"):
			self.assertFalse(hasattr(rc, name), f"{name} must not exist")

	def test_erp_credentials_has_no_testing_fields(self):
		fields = {f.fieldname for f in frappe.get_meta("ERP Credentials").fields}
		self.assertFalse({f for f in fields if f.startswith("testing_mode")})

	def test_guests_are_always_rejected(self):
		# guests are rejected unconditionally - there is no setting that can lift this
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				rc.require_login()
		finally:
			frappe.set_user("Administrator")


class TestRequestPathEdgeCases(IntegrationTestCase):
	def test_v2_document_routes_are_not_method_calls(self):
		from budget_mis.api.grouped_actuals import group_actuals_ytd

		for path in (
			"/api/v2/document/User/Administrator",
			"/api/v2/method/",
			"/api/resource/User",
			"/",
		):
			with fake_http_request(path):
				self.assertFalse(rc.is_direct_http_call(group_actuals_ytd), path)

	def test_garbage_cmd_does_not_raise(self):
		from budget_mis.api.grouped_actuals import group_actuals_ytd

		for cmd in ("", "no_dots", "budget_mis.api.nope.missing", "a.b.c.d.e", ".."):
			with fake_http_request("/api/method/x", cmd=cmd):
				self.assertFalse(rc.is_direct_http_call(group_actuals_ytd), cmd)
