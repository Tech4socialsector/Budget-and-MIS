"""Unit tests for input-sanitising / SSRF / formula-neutralising helpers."""

from unittest.mock import patch

import openpyxl
from frappe.tests import IntegrationTestCase

from budget_mis.ai import assistant
from budget_mis.ai.tools import _clean_csv
from budget_mis.api import budget_summary, export_reports, sso


class TestCleanUnits(IntegrationTestCase):
	def test_degenerate_values_become_none(self):
		for v in (None, "", ",", " , ,", [], [""], [" ", ""], ", ,"):
			self.assertIsNone(budget_summary._clean_units(v), repr(v))

	def test_values_normalised(self):
		self.assertEqual(budget_summary._clean_units(" A , ,B,"), "A,B")
		self.assertEqual(budget_summary._clean_units(["A", " B ", ""]), "A,B")
		self.assertEqual(budget_summary._clean_units("A"), "A")


class TestCleanCsv(IntegrationTestCase):
	def test_degenerate_values_become_none(self):
		for v in (None, "", ",", " , ", [], ["", " "], set()):
			self.assertIsNone(_clean_csv(v), repr(v))

	def test_values_normalised(self):
		self.assertEqual(_clean_csv("A, B,,"), "A,B")
		self.assertEqual(_clean_csv(["A", " B "]), "A,B")
		self.assertEqual(_clean_csv(5), "5")


class TestSafeRedirectPath(IntegrationTestCase):
	def test_allowed(self):
		for v in ("/app/home", "/frontend/budget?x=1", " /a "):
			self.assertEqual(sso._safe_redirect_path(v), v.strip())

	def test_dropped(self):
		bad = (
			None,
			5,
			"",
			"app/home",
			"https://evil.com",
			"http://evil.com/x",
			"//evil.com",
			"/\\evil.com",
			"/a\\b",
			"/a\nb",
			"/a\x00b",
			"javascript:alert(1)",
		)
		for v in bad:
			self.assertEqual(sso._safe_redirect_path(v), "", repr(v))


class TestValidateBaseUrl(IntegrationTestCase):
	def test_metadata_ip_blocked(self):
		self.assertIsNotNone(assistant._validate_base_url("http://169.254.169.254/latest/meta-data"))

	def test_unspecified_blocked(self):
		self.assertIsNotNone(assistant._validate_base_url("http://0.0.0.0:11434/v1"))

	def test_localhost_allowed(self):
		self.assertIsNone(assistant._validate_base_url("http://localhost:11434/v1"))
		self.assertIsNone(assistant._validate_base_url("http://127.0.0.1:11434/v1"))

	def test_bad_schemes_and_empty_rejected(self):
		for v in (
			"file:///etc/passwd",
			"ftp://example.com",
			"gopher://x",
			"",
			None,
			"localhost:11434",
			"http://",
		):
			self.assertIsNotNone(assistant._validate_base_url(v), repr(v))


class TestNeutralizeForeignFormulas(IntegrationTestCase):
	def test_foreign_formula_becomes_text_own_kept(self):
		wb = openpyxl.Workbook()
		ws = wb.active
		ws["A1"] = "=SUM(B1:B3)"  # own-style formula (matches _OWN_FORMULA)
		ws["A2"] = '=HYPERLINK("http://evil","x")'
		ws["A3"] = "=cmd|'/c calc'!A1"
		ws["A4"] = "plain"
		self.assertEqual(ws["A2"].data_type, "f")
		export_reports._neutralize_foreign_formulas(wb)
		self.assertEqual(ws["A2"].data_type, "s")
		self.assertEqual(ws["A3"].data_type, "s")
		self.assertEqual(ws["A4"].data_type, "s")
		self.assertEqual(ws["A2"].value, '=HYPERLINK("http://evil","x")')
		# Allowed formula shape stays a formula iff the module's own regex says so.
		own = bool(export_reports._OWN_FORMULA.match("=SUM(B1:B3)"))
		self.assertEqual(ws["A1"].data_type, "f" if own else "s")
