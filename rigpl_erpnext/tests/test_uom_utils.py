import frappe
from frappe.tests.utils import FrappeTestCase
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.utils import uom_utils

# Test UOMs: a star around the hub, like the standard Mass rows around Kg.
HUB, GRAM, MILLI, METRE = "_Test RIGPL Hub", "_Test RIGPL Gm", "_Test RIGPL Mg", "_Test RIGPL M"
KILO, NO_ROWS = "_Test RIGPL Km", "_Test RIGPL No Rows"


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


def add_row_without_hooks(from_uom, to_uom, value, category):
	"""db_insert: no hooks, so that the row does not give the UOM a category"""
	frappe.get_doc(
		{
			"doctype": "UOM Conversion Factor",
			"name": frappe.generate_hash(length=10),
			"category": category,
			"from_uom": from_uom,
			"to_uom": to_uom,
			"value": value,
		}
	).db_insert()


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
		add_row_without_hooks(GRAM, METRE, 2, "Length")
		result = uom_utils.fill_missing_categories()
		self.assertIn(GRAM, result["several"])
		self.assertIsNone(frappe.db.get_value("UOM", GRAM, "rig_uom_category"))
		frappe.db.set_value("UOM", MILLI, "rig_uom_category", None)
		uom_utils.fill_missing_categories()
		self.assertEqual(frappe.db.get_value("UOM", MILLI, "rig_uom_category"), "Mass")

	def test_category_argument_keeps_its_value(self):
		# The last row read must not replace the category that the button sent (#369)
		make_uom(KILO, "Length")
		make_row(METRE, KILO, 1000, "Length")
		for uom in (MILLI, KILO):
			frappe.db.set_value("UOM", uom, "rig_uom_category", None)
		result = uom_utils.fill_missing_categories("Mass")
		self.assertEqual(result["filled"].get(MILLI), "Mass")
		self.assertNotIn(KILO, result["filled"])
		self.assertIsNone(frappe.db.get_value("UOM", KILO, "rig_uom_category"))

	def test_without_category_all_categories_are_filled(self):
		make_uom(KILO, "Length")
		make_row(METRE, KILO, 1000, "Length")
		for uom in (MILLI, KILO):
			frappe.db.set_value("UOM", uom, "rig_uom_category", None)
		result = uom_utils.fill_missing_categories()
		self.assertEqual(result["filled"][MILLI], "Mass")
		self.assertEqual(result["filled"][KILO], "Length")

	def test_result_counts_and_manual_lists(self):
		frappe.db.set_value("UOM", MILLI, "rig_uom_category", None)
		make_uom(NO_ROWS)
		frappe.db.set_value("UOM", NO_ROWS, "rig_uom_category", None)
		result = uom_utils.fill_missing_categories()
		# The dev data may have other UOMs without category, so count what was filled
		filled = result["filled"]
		self.assertEqual(filled[MILLI], "Mass")
		mass = sum(1 for category in filled.values() if category == "Mass")
		self.assertEqual(result["after"]["Mass"], result["before"]["Mass"] + mass)
		self.assertEqual(result["after"].get("", 0), result["before"][""] - len(filled))
		self.assertIn(NO_ROWS, result["no_rows"])
		self.assertNotIn(MILLI, result["no_rows"])

	def test_message_shows_counts_and_manual_lists(self):
		frappe.db.set_value("UOM", MILLI, "rig_uom_category", None)
		make_uom(NO_ROWS)
		frappe.db.set_value("UOM", NO_ROWS, "rig_uom_category", None)
		message = uom_utils.get_fill_message(uom_utils.fill_missing_categories())
		self.assertIn("Mass", message)
		self.assertIn(MILLI, message)
		self.assertIn("no conversion row", message)
		self.assertIn(NO_ROWS, message)
