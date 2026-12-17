import re

import frappe
from frappe.tests.utils import FrappeTestCase

from rigpl_erpnext.manufacturing_rigpl.report.rm_cost_of_items_made import rm_cost_of_items_made as report
from rigpl_erpnext.manufacturing_rigpl.utils import rm_cost_utils


def ledger(item, qty, value):
	return frappe._dict(item_code=item, actual_qty=qty, stock_value_difference=value)


class TestRmCostUtils(FrappeTestCase):
	def test_job_card_names_in_remarks(self):
		remarks = "JC2727451 FOR USE, jc 2725390 and JCR#2727451. Size 4x305, PS2707293"
		self.assertEqual(rm_cost_utils.parse_job_card_names(remarks), ["JC2727451", "JC2725390"])

	def test_repack_is_net_of_the_rm_that_came_back(self):
		rows = [ledger("ROD", -10, -1000), ledger("OFFCUT", 4, 400), ledger("BLANK", 5, 500)]
		used = rm_cost_utils.net_entry(rows, {"ROD", "OFFCUT"}, {"ROD": 2, "OFFCUT": 2})
		self.assertEqual(used, {"ROD": (6, 12, 600)})

	def test_kg_is_blank_without_a_weight(self):
		used = rm_cost_utils.net_entry([ledger("ROD", -3, -90)], set(), {})
		self.assertEqual(used, {"ROD": (3, None, 90)})

	def test_entry_is_split_by_pieces(self):
		shares = rm_cost_utils.split_by_pieces(["A", "B"], {"A": 30, "B": 10})
		self.assertEqual(shares, {"A": 0.75, "B": 0.25})

	def test_wip_pieces_take_their_share_of_the_rm(self):
		self.assertEqual(rm_cost_utils.fg_share(30, 10), 0.75)
		self.assertEqual(rm_cost_utils.fg_share(0, 0), 1)
		self.assertEqual(rm_cost_utils.stored_fg_share(1, 4), 0.75)
		self.assertEqual(rm_cost_utils.stored_fg_share(1, 0), 1)

	def test_formula_rm_of_an_output(self):
		bt = frappe._dict(formula="fg_l1_mm * qty / rm_l1_mm", rm_restrictions=[], wip_restrictions=[])
		rm = [frappe._dict(attribute="l1_mm", attribute_value="300")]
		wip = [frappe._dict(attribute="l1_mm", attribute_value="100")]
		self.assertEqual(rm_cost_utils.get_formula_rm(bt, rm, wip, 6, "wip"), 2)

	def test_item_wise_row(self):
		jc = frappe._dict(name="A", production_item="FG", total_completed_qty=8, total_rejected_qty=2)
		usage = {"A": {"ROD": frappe._dict(qty=5, kg=1.5, cost=200, manual_cost=50)}}
		values = {"A": {"Base Material": "HSS", "HSS Quality": "M2", "d1_mm": "6"}}
		rows = report.get_item_wise_rows([(2, [jc], values, usage)])
		columns, data = report.build_item_wise(
			frappe._dict(), rows, {}, {}, {"ROD": {"d1_mm": "8"}}, {"FG": 100, "ROD": 5}
		)
		row = dict(zip([c["fieldname"] for c in columns], data[0]))
		self.assertEqual((row["att_1"], row["att_4"], row["rm_item"]), ("M2", 6, "ROD"))
		self.assertEqual((row["p2_pieces"], row["p2_rm_kg"], row["p2_per_piece"]), (10, 1.5, 20))
		self.assertEqual((row["rol"], row["rm_rol"], row["rm_att_4"]), (100, 5, 8))

	def test_made_to_order_lowest_margin_first(self):
		def jc(name, line):
			return frappe._dict(name=name, sales_order_item=line, total_completed_qty=2)

		def line(order, amount):
			return frappe._dict(
				parent=order,
				order=frappe._dict(),
				item_code="CSP",
				description="<p>Special</p>",
				qty=2,
				base_net_rate=amount / 2,
				base_net_amount=amount,
			)

		used = {"ROD": frappe._dict(kg=None, cost=60, manual_cost=0)}
		lines = {"L1": line("SO1", 200), "L2": line("SO2", 80), "L3": line("SO3", 0)}
		job_cards = [jc("A", "L1"), jc("B", "L2"), jc("C", "L3")]
		columns, data = report.build_made_to_order(
			lines, job_cards, {d.name: {} for d in job_cards}, {d.name: used for d in job_cards}, {}
		)
		rows = [dict(zip([c["fieldname"] for c in columns], d)) for d in data]
		self.assertEqual([r["sales_order"] for r in rows], ["SO2", "SO1", "SO3"])
		self.assertEqual(
			(rows[0]["margin"], rows[0]["margin_percent"], rows[0]["description"]), (20, 25, "Special")
		)
		self.assertIsNone(rows[2]["margin"])

	def test_change_splits_into_price_and_usage(self):
		p1 = frappe._dict(pieces=10, rm={"ROD": [1, 500]})
		p2 = frappe._dict(pieces=10, rm={"ROD": [1.1, 660]})
		old, new, price = report.split_change(p1, p2)
		self.assertEqual((old, new, round(price, 6)), (50, 66, 11))

	def test_change_of_rm_is_not_a_price_change(self):
		p1 = frappe._dict(pieces=10, rm={"ROD": [1, 500]})
		p2 = frappe._dict(pieces=10, rm={"BAR": [2, 800]})
		self.assertEqual(report.split_change(p1, p2), (50, 80, 0))


class TestReportHelp(FrappeTestCase):
	def test_every_filter_has_help(self):
		"""A new report filter needs a row in the Filters section of get_explainer."""
		for report_module in (
			"manufacturing_rigpl.report.rm_cost_of_items_made.rm_cost_of_items_made",
			"manufacturing_rigpl.report.rm_wastage_analysis.rm_wastage_analysis",
			"manufacturing_rigpl.report.scrap_mass_balance.scrap_mass_balance",
			"rigpl_erpnext.report.item_weight_check.item_weight_check",
		):
			module = frappe.get_module(f"rigpl_erpnext.{report_module}")
			with open(module.__file__[:-3] + ".js") as js:
				labels = re.findall(r'label: (?:__\()?"([^"]+)"', js.read())
			html = module.get_explainer()
			filters = html[html.index("Filters: what each one does") :].split("</details>")[0]
			self.assertTrue(labels, report_module)
			self.assertEqual([label for label in labels if label not in filters], [], report_module)
