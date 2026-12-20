import frappe
from frappe.tests.utils import FrappeTestCase

from rigpl_erpnext.rigpl_erpnext.report.item_weight_check import item_weight_check as report
from rigpl_erpnext.rigpl_erpnext.validations import uom as uom_validation
from rigpl_erpnext.utils import item_wt_utils as wt
from rigpl_erpnext.utils.attribute_query import get_uom_factor_map, get_uom_factors

BAR = "d1_mm * l1_mm * 8 / 1000"


def rows(**attributes):
	return [frappe._dict(attribute=k, attribute_value=str(v)) for k, v in attributes.items()]


def make_uom(name, category):
	return frappe.get_doc({"doctype": "UOM", "uom_name": name, "rig_uom_category": category}).insert()


class TestNetWeightFormula(FrappeTestCase):
	def test_formula_uses_numeric_attributes(self):
		att = rows(d1_mm=10, l1_mm=100) + rows(**{"Base Material": "HSS"})
		self.assertEqual(wt.calculate_net_weight(BAR, att), 8)

	def test_caret_is_a_power(self):
		self.assertAlmostEqual(wt.calculate_net_weight("(d1_mm/2)^2 * 4", rows(d1_mm=10)), 100)

	def test_missing_attribute_throws(self):
		with self.assertRaises(frappe.ValidationError):
			wt.calculate_net_weight(BAR, rows(d1_mm=10))

	def test_unsafe_formula_throws(self):
		with self.assertRaises(frappe.ValidationError):
			wt.calculate_net_weight("__import__('os').getcwd()", rows(d1_mm=1))

	def test_round_is_allowed_in_template_formula(self):
		doc = frappe._dict(
			has_variants=1,
			rig_net_weight_formula="round ( 0.006165376 * (d1_mm^2) * l1_mm )",
			attributes=rows(d1_mm=0, l1_mm=0),
		)
		wt.validate_template(doc)
		self.assertEqual(wt.calculate_net_weight(doc.rig_net_weight_formula, rows(d1_mm=10, l1_mm=100)), 62)

	def test_template_formula_only_uses_template_attributes(self):
		doc = frappe._dict(has_variants=1, rig_net_weight_formula=BAR, attributes=rows(d1_mm=0, l1_mm=0))
		wt.validate_template(doc)
		doc.rig_net_weight_formula = "d1_mm * w1_mm"
		with self.assertRaises(frappe.ValidationError):
			wt.validate_template(doc)

	def test_syntax_error_in_template_formula_throws(self):
		doc = frappe._dict(has_variants=1, rig_net_weight_formula="d1_mm *", attributes=[])
		with self.assertRaises(frappe.ValidationError):
			wt.validate_template(doc)


class TestUomCategory(FrappeTestCase):
	def tearDown(self):
		frappe.db.rollback()

	def test_mass_uom_has_no_weight(self):
		make_uom("_Test RIGPL Kg", "Mass")
		self.assertTrue(wt.is_mass_uom("_Test RIGPL Kg"))
		self.assertEqual(wt.calculate_for_item(BAR, "_Test RIGPL Kg", rows(d1_mm=10, l1_mm=100)), 0)
		self.assertEqual(wt.calculate_for_item(None, "Nos", rows(d1_mm=10)), 0)

	def test_new_uom_without_category_is_refused(self):
		doc = frappe.get_doc({"doctype": "UOM", "uom_name": "_Test RIGPL X"})
		with self.assertRaises(frappe.ValidationError):
			uom_validation.validate(doc)

	def test_conversion_category_must_match_the_uoms(self):
		make_uom("_Test RIGPL Gram", "Mass")
		make_uom("_Test RIGPL Metre", "Length")
		ok = frappe._dict(category="Mass", from_uom="_Test RIGPL Gram", to_uom="_Test RIGPL Gram")
		uom_validation.validate_conversion_factor(ok)
		bad = frappe._dict(category="Mass", from_uom="_Test RIGPL Gram", to_uom="_Test RIGPL Metre")
		with self.assertRaises(frappe.ValidationError):
			uom_validation.validate_conversion_factor(bad)
		with self.assertRaises(frappe.ValidationError):
			uom_validation.validate_conversion_factor(frappe._dict(from_uom="a", to_uom="b"))


def make_item(**values):
	item = frappe._dict(
		name="_Test RIGPL Item",
		is_stock_item=1,
		has_variants=0,
		variant_of=None,
		stock_uom="Nos",
		weight_per_unit=0,
		weight_uom=None,
		rig_net_weight_formula=None,
		item_group="Products",
		sales_uom=None,
		purchase_uom=None,
	)
	item.update(values)
	return item


class TestMandatoryWeight(FrappeTestCase):
	def test_template_needs_a_formula(self):
		with self.assertRaises(frappe.ValidationError):
			wt.validate_weight_fields(make_item(has_variants=1))
		wt.validate_weight_fields(make_item(has_variants=1, rig_net_weight_formula=BAR))

	def test_item_needs_weight_and_weight_uom(self):
		with self.assertRaises(frappe.ValidationError):
			wt.validate_weight_fields(make_item())
		with self.assertRaises(frappe.ValidationError):
			wt.validate_weight_fields(make_item(weight_per_unit=2))
		wt.validate_weight_fields(make_item(weight_per_unit=2, weight_uom="Kg"))

	def test_no_weight_needed(self):
		wt.validate_weight_fields(make_item(stock_uom="Kg"))
		wt.validate_weight_fields(make_item(variant_of="_Test RIGPL Template"))
		wt.validate_weight_fields(make_item(is_stock_item=0))

	def test_weight_uom_rules(self):
		with self.assertRaises(frappe.ValidationError):
			uom_validation.validate_weight_uom(make_item(weight_per_unit=1))
		with self.assertRaises(frappe.ValidationError):
			uom_validation.validate_weight_uom(make_item(weight_per_unit=1, weight_uom="Nos"))
		uom_validation.validate_weight_uom(make_item(weight_per_unit=1, weight_uom="Kg"))

	def test_scrap_item_is_a_stock_item_in_kg(self):
		group = "Scrap"
		wt.validate_scrap_item(make_item(item_group="Products", stock_uom="Nos"))
		wt.validate_scrap_item(make_item(item_group=group, stock_uom="Kg"))
		with self.assertRaises(frappe.ValidationError):
			wt.validate_scrap_item(make_item(item_group=group, stock_uom="Nos"))
		with self.assertRaises(frappe.ValidationError):
			wt.validate_scrap_item(make_item(item_group=group, stock_uom="Kg", is_stock_item=0))


class TestUomConversions(FrappeTestCase):
	def test_same_uom_needs_no_conversion(self):
		uom_validation.validate_uom_conversions(make_item(sales_uom="Nos", purchase_uom="Nos", uoms=[]))

	def test_missing_conversion_is_refused(self):
		item = make_item(sales_uom="_Test RIGPL None", uoms=[])
		with self.assertRaises(frappe.ValidationError):
			uom_validation.validate_uom_conversions(item)

	def test_global_factor_and_item_row_are_enough(self):
		uom_validation.validate_uom_conversions(make_item(stock_uom="Kg", sales_uom="Gram", uoms=[]))
		row = frappe._dict(uom="_Test RIGPL None", conversion_factor=6)
		uom_validation.validate_uom_conversions(make_item(sales_uom="_Test RIGPL None", uoms=[row]))


class TestUomFactors(FrappeTestCase):
	def test_reverse_factor_is_one_over_value(self):
		factors = get_uom_factor_map(["Inch", "mm"])
		self.assertAlmostEqual(factors["Inch"]["mm"], 25.4)
		self.assertAlmostEqual(factors["mm"]["Inch"], 1 / 25.4)

	def test_same_uom_and_unknown_pair(self):
		self.assertEqual(get_uom_factors("Inch", "Inch"), {"lft": 1, "rgt": 1})
		self.assertEqual(get_uom_factors("Inch", "_Test RIGPL None"), {"lft": None, "rgt": None})


class TestItemWeightCheckReport(FrappeTestCase):
	def test_text_width_covers_longest_text(self):
		self.assertEqual(report.text_width(["a"]), 100)
		self.assertEqual(report.text_width(["x" * 20, "y"]), 20 * 8 + 40)

	def test_error_percent(self):
		item = frappe._dict(weight_per_unit=100, rig_calculated_weight=110)
		self.assertAlmostEqual(report.error_percent(item), 10)

	def test_columns_match_row_cells(self):
		template = frappe.db.get_value("Item", {"has_variants": 1, "rig_net_weight_formula": ["is", "set"]})
		if not template:
			self.skipTest("no template with a formula")
		columns, data = report.execute({"template": template})[:2]
		self.assertTrue(data)
		self.assertEqual({len(row) for row in data}, {len(columns)})

	def test_no_error_without_both_weights(self):
		item = frappe._dict(weight_per_unit=0, rig_calculated_weight=110)
		self.assertIsNone(report.error_percent(item))
		self.assertIsNone(report.difference(item))

	def test_summary_is_mean_absolute_error(self):
		items = [
			frappe._dict(weight_per_unit=100, rig_calculated_weight=110),
			frappe._dict(weight_per_unit=100, rig_calculated_weight=90),
			frappe._dict(weight_per_unit=0, rig_calculated_weight=50),
		]
		summary = {s["label"]: s["value"] for s in report.get_summary(items)}
		self.assertEqual(summary["Mean absolute error %"], 10)
		self.assertEqual(summary["Variants"], 3)
		self.assertEqual(summary["With Actual Weight"], 2)
