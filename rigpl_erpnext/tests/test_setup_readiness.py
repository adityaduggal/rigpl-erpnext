"""
Setup Readiness (#348): the data gaps of each Scrap Setup onboarding step. The pure checks take plain rows.
"""

import json
import os
from html.parser import HTMLParser

import frappe
from frappe.tests.utils import FrappeTestCase

from rigpl_erpnext.manufacturing_rigpl.report.setup_readiness import setup_readiness as sr
from rigpl_erpnext.tests.test_selling_reports import ReportTestCase, raw

ITEM = "_Test RIGPL Readiness Scrap"
USER = "_test_rigpl_readiness@example.com"
STEPS = ["S1", "S2", "S3", "S4", "S6", "S7"]


def item(name, item_name, item_group="Scrap", stock_uom="Kg"):
	return frappe._dict(name=name, item_name=item_name, item_group=item_group, stock_uom=stock_uom)


def sample(template, actual, calculated):
	return frappe._dict(variant_of=template, weight_per_unit=actual, rig_calculated_weight=calculated)


def operation(parent, name, scrap_item=None):
	return frappe._dict(parent=parent, operation=name, scrap_item=scrap_item)


def anchor(html):
	"""The attributes and the text of the link, as the browser reads them."""
	attrs, text = {}, []
	parser = HTMLParser()
	parser.handle_starttag = lambda tag, pairs: attrs.update(pairs)
	parser.handle_data = text.append
	parser.feed(html)
	return attrs, "".join(text)


class TestReadinessChecks(FrappeTestCase):
	def test_scrap_item_gaps(self):
		items = [
			item("A", "Carbide Scrap"),
			item("B", "HSS Scrap", stock_uom="Nos"),
			item("C", "Steel Scrap", item_group="Default"),
		]
		self.assertEqual(sr.scrap_item_gaps(items), (["B", "C"], 3))

	def test_weight_uom_gaps(self):
		self.assertEqual(sr.weight_uom_gaps({"Kg", "Gram", "Pood"}, {"Kg": 1, "Gram": 0.001}), ["Pood"])

	def test_formula_gaps(self):
		templates = [
			frappe._dict(name="NO-FORMULA", rig_net_weight_formula=None),
			frappe._dict(name="FORMULA", rig_net_weight_formula="1"),
			frappe._dict(name="NO-VARIANT", rig_net_weight_formula=None),
		]
		self.assertEqual(sr.formula_gaps(templates, {"NO-FORMULA", "FORMULA"}), (["NO-FORMULA"], 2))

	def test_sample_gaps(self):
		templates = ["NONE", "GOOD", "BAD", "UNWEIGHED"]
		samples = [
			sample("GOOD", 100, 105),
			sample("GOOD", 100, 95),
			sample("BAD", 100, 115),
			sample("UNWEIGHED", 0, 10),
		]
		self.assertEqual(sr.sample_gaps(templates, samples, 10), (["NONE", "BAD", "UNWEIGHED"], 4))

	def test_scrap_operation_gaps(self):
		rows = [
			operation("BT1", "CNC Grinding"),
			operation("BT2", "CNC Grinding", "Carbide Solid Scrap"),
			operation("BT1", "Marking"),
		]
		gaps, total = sr.scrap_operation_gaps(rows)
		self.assertEqual(([row.parent for row in gaps], total), (["BT1"], 2))

	def test_gap_link(self):
		self.assertEqual(sr.gap_link("Item", []), "")
		names = ['1/2" Drill <A&B>'] + [f"ITEM-{i}" for i in range(350)]
		attrs, text = anchor(sr.gap_link("BOM Template RIGPL", names))
		self.assertEqual((attrs["href"], attrs["class"]), ("#", "rigpl-gap-link"))
		self.assertEqual(attrs["data-doctype"], "BOM Template RIGPL")
		self.assertEqual(json.loads(attrs["data-names"]), names)
		self.assertEqual(text, "Open 351")

	def test_onboarding_step_descriptions(self):
		folder = os.path.join(os.path.dirname(sr.__file__), "..", "..", "onboarding_step")
		names = sorted(os.listdir(folder))
		self.assertEqual(len(names), 6)
		for name in names:
			with open(os.path.join(folder, name, f"{name}.json")) as f:
				description = json.load(f)["description"]
			self.assertTrue(description, name)
			# v13 sanitises a saved description and escapes the summary tag, so keep it plain markdown
			self.assertIn("\n## What to do\n", description, name)
			self.assertNotIn("<details", description, name)
			self.assertNotIn("<summary", description, name)


class TestSetupReadinessReport(ReportTestCase):
	def test_execute_has_one_row_per_step(self):
		rows = sr.execute(frappe._dict())[1]
		self.assertEqual([row[0] for row in rows], STEPS)

	def test_step_filter(self):
		rows = sr.execute({"step": "S3"})[1]
		self.assertEqual([row[0] for row in rows], ["S3"])

	def test_user_sees_only_permitted_items(self):
		raw("Item", name=ITEM, item_code=ITEM, item_name=ITEM, item_group="Scrap", stock_uom="Nos")
		raw(
			"User",
			name=USER,
			email=USER,
			first_name="_Test RIGPL Readiness",
			user_type="System User",
			enabled=1,
		)
		raw("Has Role", parent=USER, parenttype="User", parentfield="roles", role="System Manager")
		frappe.clear_cache(user=USER)
		frappe.get_doc(
			dict(doctype="User Permission", user=USER, allow="Item", for_value=ITEM, apply_to_all_doctypes=1)
		).insert(ignore_permissions=True)

		self.assertGreaterEqual(sr.execute({"step": "S1"})[1][0][4], 2)
		frappe.set_user(USER)
		self.assertTrue(frappe.has_permission("Item", "report"))
		row = sr.execute({"step": "S1"})[1][0]
		self.assertEqual((row[3], row[4]), (1, 1))
