import frappe
from frappe.tests import IntegrationTestCase

from budget_mis.api import response_crypto as rc

OLD_HARDCODED = "555798abb956b8fb14293010eab1fec7ac706904bddc29756505f866a913bc0b"


class TestResponseKey(IntegrationTestCase):
	def test_key_is_not_the_old_hardcoded_one(self):
		self.assertNotEqual(rc._get_key().hex(), OLD_HARDCODED)
		self.assertEqual(len(rc._get_key()), 32)

	def test_configured_key_wins_and_is_validated(self):
		frappe.conf.budget_mis_response_key = "ab" * 32
		try:
			# the configured value is the MASTER secret: the served key is derived from it
			derived = rc._get_key()
			self.assertEqual(len(derived), 32)
			self.assertNotEqual(derived.hex(), "ab" * 32)
			frappe.conf.budget_mis_response_key = "cd" * 32
			self.assertNotEqual(rc._get_key(), derived)
			frappe.conf.budget_mis_response_key = "abcd"
			with self.assertRaises(frappe.ValidationError):
				rc._get_key()
		finally:
			frappe.conf.pop("budget_mis_response_key", None)

	def test_derived_key_differs_per_site_encryption_key(self):
		original = frappe.conf.get("encryption_key")
		a = rc._get_key()
		frappe.conf.encryption_key = "another-site-key"
		try:
			self.assertNotEqual(a, rc._get_key())
		finally:
			frappe.conf.encryption_key = original

	def test_get_response_key_rejects_guest(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				rc.get_response_key()
		finally:
			frappe.set_user("Administrator")

	def test_roundtrip_with_served_key(self):
		import base64
		import json

		from cryptography.hazmat.primitives.ciphers.aead import AESGCM

		env = rc.encrypt_payload({"a": 1})
		key = bytes.fromhex(rc.get_response_key())
		pt = AESGCM(key).decrypt(base64.b64decode(env["iv"]), base64.b64decode(env["data"]), None)
		self.assertEqual(json.loads(pt), {"a": 1})

	def test_key_is_bound_to_the_caller(self):
		frappe.set_user("Administrator")
		admin_key = rc._get_key()
		frappe.set_user("Guest")
		guest_key = rc._get_key()
		frappe.set_user("Administrator")
		self.assertNotEqual(admin_key, guest_key)
		# stable for the same caller
		self.assertEqual(admin_key, rc._get_key())
