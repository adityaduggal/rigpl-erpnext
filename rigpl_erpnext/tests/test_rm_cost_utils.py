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
