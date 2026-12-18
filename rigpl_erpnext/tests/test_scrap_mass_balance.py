from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from rigpl_erpnext.manufacturing_rigpl.report.scrap_mass_balance import scrap_mass_balance as smb


def period(rows, scrap=None, job_cards=True):
	return frappe._dict(
		rows=rows, scrap=scrap or {}, group_by="Attributes", job_cards=job_cards, coverage=100
	)


def row(rm_kg, fg_kg, material, templates=()):
	return frappe._dict(
		rm_kg=rm_kg, fg_kg=fg_kg, rejected_kg=0, materials={material}, templates=set(templates)
	)


class TestScrapMassBalance(FrappeTestCase):
	def test_balance_compares_with_base_material_baseline(self):
		now = period({("HSS", "Drill"): row(100, 60, "HSS")})
		old = period({("HSS", ""): row(200, 150, "HSS")}, job_cards=False)
		data = smb.get_balance_rows(frappe._dict(), now, old)[1]
		self.assertEqual(data, [["HSS", "Drill", 100, 0, 60, 0, 40, 40, 25, 15]])

	def test_base_material_is_the_first_attribute_column(self):
		filters = frappe._dict(attribute_columns='["Tool Type", "d1_mm"]')
		self.assertEqual(smb.get_group_attributes(filters), ["Base Material", "Tool Type", "d1_mm"])

	def test_scrap_items_ratio_and_change(self):
		now = period({("HSS", "Drill"): row(100, 60, "HSS")}, {"HSS Grinding Dust Scrap": (10, 8)})
		old = period({("HSS", ""): row(200, 150, "HSS")}, {"HSS Grinding Dust Scrap": (40, 40)}, False)
		data = smb.get_scrap_item_rows(now, old)[1]
		self.assertEqual(data, [["HSS Grinding Dust Scrap", 10, 8, 40, 25, 40, 40, 80, -75]])

	def test_suggestion_shares_scrap_by_loss(self):
		now = period(
			{("HSS", "Drill"): row(100, 70, "HSS"), ("HSS", "Reamer"): row(100, 90, "HSS")},
			{"HSS Grinding Dust Scrap": (20, 0)},
		)
		data = smb.get_suggestion_rows(now)[1]
		self.assertEqual([(d[3], d[6], d[7]) for d in data], [("Drill", 15, 15), ("Reamer", 5, 5)])

	def test_period_cannot_cross_job_card_start(self):
		self.assertRaises(frappe.ValidationError, smb.get_period, frappe._dict(), "2019-06-01", "2020-06-01")

	def test_scrap_skips_excluded_receipts(self):
		if not frappe.db.exists("Stock Entry", "STE202104742"):
			self.skipTest("Needs the stock entries of 2020-09-30")
		day = ("2020-09-30", "2020-09-30")
		counted = smb.get_scrap(frappe._dict(), *day)
		with patch.object(smb, "EXCLUDED_SCRAP_RECEIPTS", ()):
			unfiltered = smb.get_scrap(frappe._dict(), *day)
		carbide = "Carbide Solid Scrap"
		self.assertEqual(unfiltered[carbide][0] - counted.get(carbide, (0, 0))[0], 14000)
		self.assertEqual(counted["HSS Grinding Dust Scrap"], unfiltered["HSS Grinding Dust Scrap"])
		self.assertGreaterEqual(counted["HSS Grinding Dust Scrap"][0], 14000)

	def test_report_runs_for_both_methods(self):
		for view in ("Mass Balance", "Scrap Items"):
			smb.execute(
				{
					"view": view,
					"from_date": "2025-01-01",
					"to_date": "2025-01-31",
					"baseline_from_date": "2018-01-01",
					"baseline_to_date": "2018-01-31",
				}
			)
