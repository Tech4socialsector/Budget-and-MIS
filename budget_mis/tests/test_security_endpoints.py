"""Every endpoint exposed by budget_mis.api / budget_mis.ai must be closed to
Guest, except an explicit allow-list of genuinely public endpoints.

Two kinds of exposure exist:

* `@guest_api` (utils.py) registers the function allow_guest=True so Frappe
  dispatches to it, and gates it itself with require_login() as the FIRST
  statement. For these we call the function as Guest and require
  PermissionError. Because the gate runs before any argument is touched,
  ANY other exception type is a failure here (it would mean the function
  ran past/without the gate), so nothing is treated as inconclusive.
* plain `@frappe.whitelist()` (allow_guest=False): Frappe's dispatcher
  rejects Guest in frappe.is_whitelisted() before the function runs; calling
  the function directly would skip that gate, so we assert the gate itself
  (method not in frappe.guest_methods and is_whitelisted raises for Guest).
"""

import importlib
import inspect
import pkgutil

import frappe
from frappe.tests import IntegrationTestCase

# Genuinely public endpoints (login page / PWA shell before sign-in). Keep small.
PUBLIC_ENDPOINTS = {
	# Login page lists enabled SSO providers; returns only public OAuth redirect URLs.
	"budget_mis.api.sso.get_sso_providers",
	# Branding (logo/name/colours) is shown on the login page.
	"budget_mis.api.branding.get_app_branding",
	# PWA manifest and icons are fetched by the browser without credentials.
	"budget_mis.api.pwa.get_pwa_manifest",
	"budget_mis.api.pwa.get_pwa_icon",
}


def _load_endpoints():
	for pkg in ("budget_mis.api", "budget_mis.ai"):
		module = importlib.import_module(pkg)
		for info in pkgutil.iter_modules(module.__path__):
			importlib.import_module(f"{pkg}.{info.name}")

	out = {}
	for fn in frappe.whitelisted:
		mod = getattr(fn, "__module__", "") or ""
		if mod.startswith(("budget_mis.api.", "budget_mis.ai.")):
			out[f"{mod}.{fn.__name__}"] = fn
	return out


def _dummy_kwargs(fn):
	kwargs = {}
	for name, p in inspect.signature(fn).parameters.items():
		if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
			continue
		if p.default is inspect.Parameter.empty:
			kwargs[name] = "x"
	return kwargs


class TestEndpointsRejectGuest(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.endpoints = _load_endpoints()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_discovery_found_endpoints(self):
		# Guards against the discovery silently finding nothing.
		self.assertGreater(len(self.endpoints), 50)
		for public in PUBLIC_ENDPOINTS:
			self.assertIn(public, self.endpoints)

	def test_guest_methods_are_only_the_allow_list_or_login_gated(self):
		"""Anything registered allow_guest must be an allow-listed public
		endpoint or a guest_api function that raises PermissionError."""
		frappe.set_user("Guest")
		offenders = []
		checked = 0
		for path, fn in sorted(self.endpoints.items()):
			if fn not in frappe.guest_methods or path in PUBLIC_ENDPOINTS:
				continue
			checked += 1
			try:
				fn(**_dummy_kwargs(fn))
			except frappe.PermissionError:
				continue
			except Exception as e:  # gate did not fire first
				offenders.append(f"{path}: raised {type(e).__name__} instead of PermissionError")
			else:
				offenders.append(f"{path}: returned without PermissionError")
		self.assertGreater(checked, 20)
		self.assertEqual(offenders, [], "Guest-callable endpoints:\n" + "\n".join(offenders))

	def test_plain_whitelisted_endpoints_blocked_by_dispatcher(self):
		frappe.set_user("Guest")
		offenders = []
		checked = 0
		for path, fn in sorted(self.endpoints.items()):
			if fn in frappe.guest_methods:
				continue
			checked += 1
			try:
				frappe.is_whitelisted(fn)
			except frappe.PermissionError:
				continue
			offenders.append(path)
		self.assertGreater(checked, 20)
		self.assertEqual(offenders, [], f"Reachable by Guest: {offenders}")

	def test_allow_list_does_not_grow_silently(self):
		"""Public (allow_guest) endpoints that are NOT login-gated must be
		exactly the allow-list: a new unauthenticated endpoint has to be added
		above on purpose. Detected as: guest-registered and callable as Guest
		without PermissionError."""
		frappe.set_user("Guest")
		open_endpoints = set()
		for path, fn in self.endpoints.items():
			if fn not in frappe.guest_methods:
				continue
			try:
				fn(**_dummy_kwargs(fn))
			except frappe.PermissionError:
				continue
			except Exception:
				# Reached past any gate (e.g. no DB data for dummy args) - so it
				# is not login-gated: counts as open.
				pass
			open_endpoints.add(path)
		self.assertEqual(open_endpoints, PUBLIC_ENDPOINTS)
