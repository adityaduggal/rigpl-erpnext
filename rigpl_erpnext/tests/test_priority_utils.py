import unittest
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from rigpl_erpnext.utils import priority_utils as pu

SETTINGS = frappe._dict(limits=[(41, 0.25), (46, 0.5), (51, 0.75), (56, 1.0)], age_days=30, age_cap=6)
ITEM = "_Test RIGPL Priority Item"


def qty(**values):
    fields = ("on_so", "on_po", "on_indent", "finished_qty", "wip_qty", "raw_material_qty", "dead_qty",
        "reserved_for_prd", "re_order_level", "re_order_qty", "valuation_rate")
    return frappe._dict({field: values.get(field, 0) for field in fields})


def sheet(name, docstatus, quantity, produced=0, day=1, so_item=None):
    return frappe._dict(name=name, docstatus=docstatus, production_item=ITEM, quantity=quantity,
        produced_qty=produced, sales_order_item=so_item, creation="2026-01-%02d" % day)


def so_line(pending, value, days_old=1, so_detail="SOD-1"):
    return frappe._dict(so_detail=so_detail, pending_qty=pending, balance_amt=value,
        so_date=add_days(nowdate(), 1 - days_old))


def run(sheets, qd, lines=(), made_to_order=0):
    items = {ITEM: frappe._dict(name=ITEM, made_to_order=made_to_order)}
    with patch.object(pu, "get_priority_settings", return_value=SETTINGS):
        return pu.get_process_sheet_priorities(sheets, items, {ITEM: qd}, {ITEM: list(lines)})


class TestSupplyQueue(unittest.TestCase):
    def test_older_sheet_covers_sales_order_newer_gets_stock_level(self):
        # SO 6, no stock, ROL 42: PS1 (35) covers the SO, PS2 starts at 35 - 6 = 29 = 0.69 ROL
        qd = qty(on_so=6, re_order_level=42, re_order_qty=40, valuation_rate=100)
        priorities, to_delete = run([sheet("PS1", 1, 35, day=1), sheet("PS2", 0, 40, day=2)], qd,
            [so_line(6, 600)])
        self.assertTrue(1 <= priorities["PS1"] <= 20)
        self.assertTrue(51 <= priorities["PS2"] <= 55)
        self.assertFalse(to_delete)

    def test_rod_cutting_does_not_change_the_priority(self):
        # At rod cutting the planned qty of PS1 goes to WIP: produced_qty 35, WIP 35
        qd = qty(on_so=6, wip_qty=35, re_order_level=42, re_order_qty=40, valuation_rate=100)
        before, _ = run([sheet("PS1", 1, 35, day=1), sheet("PS2", 0, 40, day=2)],
            qty(on_so=6, re_order_level=42, re_order_qty=40, valuation_rate=100), [so_line(6, 600)])
        after, _ = run([sheet("PS1", 1, 35, produced=35, day=1), sheet("PS2", 0, 40, day=2)], qd,
            [so_line(6, 600)])
        self.assertEqual(before, after)

    def test_qty_reserved_for_production_without_sales_order(self):
        qd = qty(reserved_for_prd=10, re_order_level=20, valuation_rate=100)
        priorities, _ = run([sheet("PS1", 1, 30)], qd)
        self.assertTrue(21 <= priorities["PS1"] <= 40)

    def test_stock_levels_by_position(self):
        # ROL 100: finished stock 10, 30, 60, 90 gives levels 2, 3, 4 and 5
        for stock, first in ((10, 41), (30, 46), (60, 51), (90, 56)):
            priorities, _ = run([sheet("PS1", 0, 50)], qty(finished_qty=stock, re_order_level=100,
                re_order_qty=100, valuation_rate=10))
            self.assertEqual(priorities["PS1"], first, stock)

    def test_plan_ok_and_over_stocked(self):
        qd = dict(re_order_level=100, re_order_qty=100, valuation_rate=10)
        self.assertEqual(run([sheet("PS1", 1, 5)], qty(finished_qty=120, **qd))[0]["PS1"], pu.PLAN)
        self.assertEqual(run([sheet("PS1", 1, 5)], qty(finished_qty=170, **qd))[0]["PS1"], pu.OK)
        self.assertEqual(run([sheet("PS1", 1, 5)], qty(finished_qty=250, **qd))[0]["PS1"], pu.OVER)

    def test_cron_deletes_only_draft_sheets_with_no_need(self):
        over = qty(finished_qty=250, re_order_level=100, re_order_qty=100)
        priorities, to_delete = run([sheet("PS1", 1, 5, day=1), sheet("PS2", 0, 5, day=2),
            sheet("PS3", 0, 0, day=3)], over)
        self.assertEqual(to_delete, {"PS2", "PS3"})
        self.assertEqual(priorities, {"PS1": pu.OVER})

    def test_dead_stock(self):
        priorities, to_delete = run([sheet("PS1", 1, 5), sheet("PS2", 0, 5, day=2)],
            qty(dead_qty=1, re_order_level=10))
        self.assertEqual((priorities, to_delete), ({"PS1": pu.NO_NEED}, {"PS2"}))

    def test_no_rol_and_no_sales_order_is_no_need(self):
        self.assertEqual(run([sheet("PS1", 1, 5)], qty())[0], {"PS1": pu.NO_NEED})

    def test_made_to_order_without_sales_order_line_keeps_999(self):
        priorities, _ = run([sheet("PS1", 1, 5, so_item="SOD-X")], qty(), [so_line(5, 500)], made_to_order=1)
        self.assertEqual(priorities, {"PS1": pu.NO_SO})


class TestRank(unittest.TestCase):
    def test_highest_value_gets_first_number_by_percentile(self):
        grades = [pu.ranked("A", pu.SO_RANGE, 4), pu.ranked("B", pu.SO_RANGE, 3),
            pu.ranked("C", pu.SO_RANGE, 2), pu.ranked("D", pu.SO_RANGE, 1)]
        self.assertEqual(pu.rank(grades, SETTINGS), {"A": 1, "B": 6, "C": 11, "D": 16})

    def test_old_sales_orders_rank_by_percentile_inside_the_age_cap(self):
        # Older than 30 days: 1 to 6 by value. Newer orders keep 1 to 20.
        grades = [pu.ranked("A", pu.SO_RANGE, 3, age=40), pu.ranked("B", pu.SO_RANGE, 2, age=40),
            pu.ranked("C", pu.SO_RANGE, 1, age=40), pu.ranked("D", pu.SO_RANGE, 9),
            pu.ranked("E", pu.SO_RANGE, 8)]
        self.assertEqual(pu.rank(grades, SETTINGS), {"A": 1, "B": 3, "C": 5, "D": 1, "E": 11})

    def test_sheet_with_two_lots_gets_its_best_number(self):
        grades = [pu.ranked("A", (41, 45), 10), pu.fixed("A", pu.PLAN)]
        self.assertEqual(pu.rank(grades, SETTINGS), {"A": 41})


class TestPriorityColor(unittest.TestCase):
    def test_urgent_priorities_have_a_shade_and_the_others_none(self):
        for priority in (1, 20, 21, 40, 41, 60):
            self.assertTrue(pu.get_priority_color(priority).startswith("hsl("))
        for priority in (0, 61, 70, pu.NO_NEED, None):
            self.assertIsNone(pu.get_priority_color(priority))

    def test_first_number_of_a_band_is_deeper_and_the_hues_differ(self):
        self.assertEqual(pu.get_priority_color(1), "hsl(0, 90%, 68%)")
        self.assertEqual(pu.get_priority_color(20), "hsl(0, 90%, 92%)")
        self.assertEqual(pu.get_priority_color(21), "hsl(280, 90%, 68%)")
        self.assertEqual(pu.get_priority_color(41), "hsl(50, 90%, 68%)")

    def test_boot_has_the_shade_of_each_urgent_priority(self):
        bootinfo = frappe._dict()
        pu.boot_priority_colors(bootinfo)
        self.assertEqual(sorted(bootinfo.rigpl_priority_colors), list(range(1, pu.LAST_URGENT + 1)))
        self.assertEqual(bootinfo.rigpl_priority_colors[21], pu.get_priority_color(21))
