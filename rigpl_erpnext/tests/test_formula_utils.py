from decimal import Decimal

import frappe
from frappe.tests.utils import FrappeTestCase

from rigpl_erpnext.manufacturing_rigpl.utils import manufacturing_utils as mfg
from rigpl_erpnext.utils import item_wt_utils as wt
from rigpl_erpnext.utils.formula_utils import clean_formula, evaluate_formula, formula_error


def rows(**attributes):
	return [frappe._dict(attribute=k, attribute_value=str(v)) for k, v in attributes.items()]


class TestCleanFormula(FrappeTestCase):
	def test_replacements(self):
		self.assertEqual(clean_formula(" d^2 "), "d**2")
		self.assertEqual(clean_formula("a && b || c"), "a  and  b  or  c")
		self.assertEqual(clean_formula("a &gt; b &lt; c"), "a > b < c")
		self.assertEqual(clean_formula("true || false"), "True  or  False")

	def test_not_keeps_not_equal(self):
		self.assertEqual(clean_formula("a != b"), "a != b")
		self.assertEqual(clean_formula("!(a == b)"), "not (a == b)")

	def test_clean_twice_is_the_same(self):
		formula = "!(a != b) && d^2 > 1"
		self.assertEqual(clean_formula(clean_formula(formula)), clean_formula(formula))


class TestEvaluateFormula(FrappeTestCase):
	def test_caret_is_a_power(self):
		self.assertEqual(evaluate_formula("d^2", {"d": 3}), 9)

	def test_functions(self):
		self.assertEqual(evaluate_formula("ceiling(d) + CEILING(d)", {"d": 2.1}), 6)
		self.assertEqual(evaluate_formula("round(d) + int(d)", {"d": 2.6}), 5)
		self.assertEqual(evaluate_formula("min(a, b) + max(a, b) + abs(-a)", {"a": 1, "b": 2}), 4)

	def test_angle_functions(self):
		self.assertAlmostEqual(evaluate_formula("tan(radians(45))", {}), 1)
		self.assertAlmostEqual(evaluate_formula("sin(radians(30)) + cos(radians(60))", {}), 1)
		self.assertAlmostEqual(evaluate_formula("sqrt(d) * pi", {"d": 4}), 2 * 3.141592653589793)

	def test_rule_operators(self):
		self.assertTrue(evaluate_formula("a != b && (a < b || false)", {"a": 1, "b": 2}))
		self.assertFalse(evaluate_formula("!(a < b)", {"a": 1, "b": 2}))

	def test_unsafe_code_is_refused(self):
		for formula in ("__import__('os')", "().__class__", "open('x')", "compile('1', 'x', 'eval')"):
			with self.assertRaises(Exception, msg=formula):
				evaluate_formula(formula, {})

	def test_values_are_not_changed(self):
		values = {"d": 2}
		evaluate_formula("d * 2", values)
		self.assertEqual(values, {"d": 2})


class TestSameRulesEverywhere(FrappeTestCase):
	"""The weight, BOM Template, scrap and rule paths give the same result for the same formula (#345)."""

	def test_power_in_each_path(self):
		self.assertEqual(wt.calculate_net_weight("d1_mm^2", rows(d1_mm=3)), 9)
		self.assertEqual(mfg.calculate_formula_values("d1_mm^2", {"d1_mm": 3}), 9)
		self.assertEqual(mfg.calculate_scrap_qty("rm_d1_mm^2 * qty", 2, [], rows(d1_mm=3), []), 18)

	def test_ceiling_in_weight_formula(self):
		self.assertEqual(wt.calculate_net_weight("ceiling(d1_mm)", rows(d1_mm=2.1)), 3)

	def test_tapered_section_in_weight_formula(self):
		formula = "round((d1_mm - w1_mm * tan(radians(3))) * w1_mm * l1_mm * 8.14 / 1000)"
		self.assertEqual(wt.calculate_net_weight(formula, rows(d1_mm=2.5, w1_mm=10, l1_mm=75)), 12)

	def test_rules_keep_decimal_maths(self):
		self.assertTrue(mfg.rule_passes("fg_d1_mm + 0.2 >= 2.4", {"fg_d1_mm": 2.2}))
		self.assertTrue(
			mfg.rule_passes(
				"rm_d1_mm <= ceiling(fg_d2_mm) + 0.5 && rm_d1_mm != 7",
				{"rm_d1_mm": Decimal("6.5"), "fg_d2_mm": 6},
			)
		)
		self.assertFalse(mfg.rule_passes("rm_d1_mm > 1", {}))

	def test_unsafe_formula_throws_in_each_path(self):
		with self.assertRaises(frappe.ValidationError):
			mfg.calculate_formula_values("__import__('os')", {})
		with self.assertRaises(frappe.ValidationError):
			wt.calculate_net_weight("().__class__", rows(d1_mm=1))


class TestFormulaError(FrappeTestCase):
	"""A formula that cannot run gets a reason in plain words (#359)."""

	def test_valid_formulas_have_no_error(self):
		for formula in ("fg_d1_mm == fg_d2_mm", "a != b", "a >= 1 && b <= 2", "d^2 > 1", "ceiling(d) + 1"):
			self.assertIsNone(formula_error(formula), formula)

	def test_single_equal_says_to_use_double_equal(self):
		self.assertIn("single =", formula_error("fg_d2_mm = fg_d1_mm"))
		self.assertIn("single =", formula_error("a >= 1 && b = 2"))

	def test_other_grammar_errors(self):
		self.assertIn("not valid", formula_error("(a + 1"))
		self.assertIn("empty", formula_error("  "))

	def test_unknown_names_are_listed(self):
		names = {"fg_d1_mm", "fg_d2_mm"}
		self.assertIsNone(formula_error("fg_d1_mm == ceiling(fg_d2_mm)", names))
		self.assertEqual(formula_error("fg_d3_mm == fg_d1_mm", names), "it uses fg_d3_mm which is not known")
		self.assertIn("fg_d3_mm, fg_d4_mm which are not known", formula_error("fg_d3_mm == fg_d4_mm", names))

	def test_run_error_names_the_source_and_the_reason(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			mfg.calculate_formula_values("a = b", {"a": 1, "b": 2}, "BOM Template BT1, RM Qty Formula")
		message = str(ctx.exception)
		self.assertIn("BOM Template BT1, RM Qty Formula: the formula cannot run.", message)
		self.assertIn("single =", message)
		self.assertIn("Values: {'a': 1, 'b': 2}", message)
