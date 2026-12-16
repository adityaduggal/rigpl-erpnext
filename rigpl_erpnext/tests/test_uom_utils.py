import frappe
from frappe.tests.utils import FrappeTestCase
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.utils import uom_utils

# Test UOMs: a star around the hub, like the standard Mass rows around Kg.
HUB, GRAM, MILLI, METRE = "_Test RIGPL Hub", "_Test RIGPL Gm", "_Test RIGPL Mg", "_Test RIGPL M"


def make_uom(name, category=None):
	frappe.get_doc({"doctype": "UOM", "uom_name": name, "rig_uom_category": category or "Mass"}).insert()


def make_row(from_uom, to_uom, value, category="Mass"):
	frappe.get_doc(
		{
			"doctype": "UOM Conversion Factor",
			"category": category,
			"from_uom": from_uom,
			"to_uom": to_uom,
			"value": value,
		}
	).insert()


class TestUomUtils(FrappeTestCase):
	def setUp(self):
		for uom in (HUB, GRAM, MILLI):
			make_uom(uom)
		make_uom(METRE, "Length")
		make_row(HUB, GRAM, 1000)
		make_row(HUB, MILLI, 1000000)
		uom_utils.clear_category_cache()

	def tearDown(self):
		frappe.db.rollback()

	def test_factor_same_direct_and_reverse(self):
		self.assertEqual(uom_utils.get_factor(GRAM, GRAM), 1)
		self.assertEqual(uom_utils.get_factor(HUB, GRAM), 1000)
		self.assertAlmostEqual(uom_utils.get_factor(GRAM, HUB), 0.001)

	def test_factor_through_the_hub(self):
		self.assertAlmostEqual(uom_utils.get_factor(GRAM, MILLI), 1000)
		self.assertAlmostEqual(uom_utils.get_factor(MILLI, GRAM), 0.001)
		self.assertAlmostEqual(uom_utils.convert(2.5, GRAM, MILLI), 2500)

	def test_other_category_or_no_chain_throws(self):
		with self.assertRaises(frappe.ValidationError):
			uom_utils.get_factor(GRAM, METRE)

	def test_convert_many_is_in_few_queries(self):
		with assert_max_queries(3, test_case=self):
			result = uom_utils.convert_many({GRAM: [1, 2], HUB: [1], METRE: [5]}, MILLI)
		self.assertEqual(result[GRAM], [1000, 2000])
		self.assertEqual(result[HUB], [1000000])
		self.assertEqual(result[METRE], [None])

	def test_category_comes_from_the_rows(self):
		frappe.db.set_value("UOM", GRAM, "rig_uom_category", None)
		uom_utils.clear_category_cache()
		self.assertEqual(uom_utils.get_category(GRAM), "Mass")
		self.assertIsNone(uom_utils.get_category("_Test RIGPL No Rows"))

	def test_uom_query_lists_only_the_category(self):
		names = [
			row[0]
			for row in uom_utils.get_uom_query("UOM", "_Test RIGPL", "name", 0, 20, {"category": "Mass"})
		]
		self.assertEqual(set(names), {HUB, GRAM, MILLI})

	def test_factor_map_has_reverse(self):
		factors = uom_utils.get_factor_map([HUB, GRAM])
		self.assertEqual(factors[HUB][GRAM], 1000)
		self.assertAlmostEqual(factors[GRAM][HUB], 0.001)

	def test_fill_missing_categories_from_the_rows(self):
		frappe.db.set_value("UOM", GRAM, "rig_uom_category", None)
		# db_insert: no hooks, so that the row does not give GRAM a category
		frappe.get_doc(
			{
				"doctype": "UOM Conversion Factor",
				"name": frappe.generate_hash(length=10),
				"category": "Length",
				"from_uom": GRAM,
				"to_uom": METRE,
				"value": 2,
			}
		).db_insert()
		several = uom_utils.fill_missing_categories()
		self.assertIn(GRAM, several)
		self.assertIsNone(frappe.db.get_value("UOM", GRAM, "rig_uom_category"))
		frappe.db.set_value("UOM", MILLI, "rig_uom_category", None)
		uom_utils.fill_missing_categories()
		self.assertEqual(frappe.db.get_value("UOM", MILLI, "rig_uom_category"), "Mass")
