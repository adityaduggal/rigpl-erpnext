from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase, change_settings
from frappe.utils import escape_html
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.manufacturing_rigpl.utils.job_card_utils import (
    check_rm_consumption,
    match_existing_job_cards,
)
from rigpl_erpnext.manufacturing_rigpl.utils.manufacturing_utils import (
    FG_RULES_CACHE_KEY,
    age_adjusted_rate,
    best_rm_message_html,
    calculate_scrap_qty,
    clear_fg_rules_cache,
    find_item_quantities,
    get_best_rm_bypass,
    get_candidate_templates,
    get_fg_failures,
    get_fg_restriction_rules,
    get_free_qty_map,
    get_items_for_rules,
    get_produced_qty_changes,
    get_ps_so_detail,
    get_qty_for_prod,
    get_qty_for_prod_map,
    get_qty_to_manufacture,
    get_rm_age_discount_settings,
    get_rm_check_settings,
    get_rm_excess,
    get_rm_row_failure,
    get_rm_rule_errors,
    get_rule_failures,
    get_template_formula_errors,
    get_template_usage,
    group_text_rules,
    is_rm_available,
    match_bom_templates,
    match_bom_templates_bulk,
    merge_wip_items,
    operation_applies,
    prepare_fg_rules,
    prepare_template_fg_rules,
    rank_rm_rows,
    round_up_qty,
    rule_passes,
    set_wip_row_quantities,
    split_allowed_values,
    validate_template_formulas,
)
from rigpl_erpnext.tests.test_check_update_bin_values import (
    insert_bin,
    insert_process_sheet,
    insert_stock_item,
)
from rigpl_erpnext.tests.test_variant_table import D1, L1, insert_item, insert_numeric_attribute
from rigpl_erpnext.utils.guide_utils import get_collapsed_html, get_user_guide
from rigpl_erpnext.utils.item_attribute_utils import get_size_sort_keys


def att(attribute, value, numeric=0):
    return frappe._dict(attribute=attribute, attribute_value=value, numeric_values=numeric)


def rule(attribute, allowed="", numeric=0, formula="", source=None):
    return frappe._dict(
        attribute=attribute, allowed_values=allowed, is_numeric=numeric, rule=formula, value_source=source
    )


def rule_row(row, idx):
    row.idx = idx
    return row


def rm_map(fg_attribute, fg_value, rm_attribute, rm_values):
    return frappe._dict(
        fg_attribute=fg_attribute, fg_value=fg_value, rm_attribute=rm_attribute, rm_values=rm_values
    )


ITEM = [att("Base Material", "HSS"), att("Tool Type", "Drill"), att("d1_mm", "6", numeric=1)]


def match(rules, item, priority=None, usage=None):
    return match_bom_templates(prepare_fg_rules(rules, priority), item, usage)


class TestMatchBomTemplates(FrappeTestCase):
    def test_text_rules(self):
        rules = {
            "BT1": [rule("Base Material", "HSS"), rule("Tool Type", "Drill")],
            "BT2": [rule("Base Material", "HSS"), rule("Tool Type", "Reamer")],
            "BT3": [rule("Base Material", "Carbide")],
        }
        self.assertEqual(match(rules, ITEM), ["BT1"])

    def test_missing_attribute_does_not_match(self):
        rules = {"BT1": [rule("Base Material", "HSS"), rule("Series", "C3HS")]}
        self.assertEqual(match(rules, ITEM), [])

    def test_template_without_rules_matches_all(self):
        self.assertEqual(match({"BT1": []}, ITEM), ["BT1"])
        self.assertEqual(match({"BT1": []}, []), ["BT1"])

    def test_numeric_rule(self):
        rules = {
            "BT1": [rule("Base Material", "HSS"), rule("d1_mm", numeric=1, formula="fg_d1_mm >= 5")],
            "BT2": [rule("Base Material", "HSS"), rule("d1_mm", numeric=1, formula="fg_d1_mm > 10")],
        }
        self.assertEqual(match(rules, ITEM), ["BT1"])

    def test_multi_value_rule(self):
        rules = {
            "BT1": [rule("Base Material", "Carbide\nHSS"), rule("Tool Type", "Reamer\n Drill ")],
            "BT2": [rule("Base Material", "Carbide\nCobalt")],
        }
        self.assertEqual(match(rules, ITEM), ["BT1"])
        self.assertEqual(split_allowed_values(" A\n\nB \n"), {"A", "B"})

    def test_repeated_attribute_is_or_other_attribute_is_and(self):
        rules = {
            "BT1": [
                rule("Base Material", "Carbide"),
                rule("Base Material", "HSS"),
                rule("Tool Type", "Reamer"),
                rule("Tool Type", "Drill"),
            ],
            "BT2": [
                rule("Base Material", "Carbide"),
                rule("Base Material", "HSS"),
                rule("Tool Type", "Reamer"),
            ],
            "BT3": [
                rule("Base Material", "HSS"),
                rule("d1_mm", numeric=1, formula="fg_d1_mm > 2"),
                rule("d1_mm", numeric=1, formula="fg_d1_mm < 5"),
            ],
        }
        self.assertEqual(match(rules, ITEM), ["BT1"])

    def test_fg_failures(self):
        template = prepare_template_fg_rules(
            [
                rule("Base Material", "Carbide"),
                rule("Base Material", "Cobalt"),
                rule("d1_mm", numeric=1, formula="fg_d1_mm > 10"),
            ]
        )
        self.assertEqual(
            get_fg_failures(template, ITEM),
            ["Base Material = HSS, allowed: Carbide, Cobalt", "fg_d1_mm > 10"],
        )
        missing = prepare_template_fg_rules([rule("Series", "C3HS")])
        self.assertEqual(get_fg_failures(missing, ITEM), ["Series is not an attribute of the item"])

    def test_template_with_a_rule_that_cannot_run_is_not_matched(self):
        """#359: fg_d1_mm = 6 (single =) must not throw, the other template still matches."""
        rules = {
            "BT1": [
                rule("Base Material", "HSS"),
                rule_row(rule("d1_mm", numeric=1, formula="fg_d1_mm = 6"), 3),
            ],
            "BT2": [rule("Base Material", "HSS"), rule("d1_mm", numeric=1, formula="fg_d1_mm == 6")],
        }
        invalid = {}
        prepared = prepare_fg_rules(rules)
        self.assertEqual(match_bom_templates(prepared, ITEM, invalid=invalid), ["BT2"])
        self.assertEqual(list(invalid), ["BT1"])
        self.assertIn("Row# 3: fg_d1_mm = 6 (it has a single =", invalid["BT1"][0])
        failures = get_fg_failures(prepared["templates"]["BT1"], ITEM)
        self.assertIn("The rule cannot run", failures[0])
        self.assertEqual(get_fg_failures(prepared["templates"]["BT2"], ITEM), [])

    def test_empty_text_row_means_the_item_must_not_have_the_attribute(self):
        rules = {
            "BT1": [rule("Tool Type", "Drill"), rule("Coolant Holes", "")],
            "BT2": [rule("Tool Type", "Drill"), rule("Coolant Holes", "Through Coolant")],
            "BT3": [rule("Tool Type", "Drill")],
        }
        coolant = [*ITEM, att("Coolant Holes", "Through Coolant")]
        self.assertEqual(match(rules, coolant), ["BT2", "BT3"])
        self.assertEqual(match(rules, ITEM), ["BT1", "BT3"])
        self.assertEqual(
            get_fg_failures(prepare_template_fg_rules(rules["BT1"]), coolant),
            ["Coolant Holes = Through Coolant, the template needs the item without Coolant Holes"],
        )

    def test_empty_row_with_value_rows_of_the_same_attribute_is_not_a_missing_rule(self):
        template = prepare_template_fg_rules(
            [rule("Coolant Holes", ""), rule("Coolant Holes", "Through Coolant")]
        )
        self.assertEqual(template.missing, set())

    def test_no_is_a_value_in_the_fg_rules(self):
        self.assertEqual(match({"BT1": [rule("Tool Type", "No")]}, ITEM), [])

    def test_sort_priority_then_item_usage_then_name(self):
        rules = {name: [rule("Base Material", "HSS")] for name in ("BT4", "BT3", "BT2", "BT1")}
        self.assertEqual(match(rules, ITEM), ["BT1", "BT2", "BT3", "BT4"])
        self.assertEqual(
            match(rules, ITEM, priority={"BT4": 5}, usage={"BT3": 9, "BT2": 2, "BT4": 1}),
            ["BT4", "BT3", "BT2", "BT1"],
        )

    def test_index_checks_only_the_item_key(self):
        rules = {
            "BT1": [rule("Base Material", "HSS"), rule("Tool Type", "Drill")],
            "BT2": [rule("Base Material", "HSS"), rule("Tool Type", "Reamer\nTap")],
            "BT3": [rule("Tool Type", "Drill")],
            "BT4": [rule("Base Material", "Carbide")],
            "BT5": [],
        }
        self.assertEqual(get_candidate_templates(prepare_fg_rules(rules), ITEM), {"BT1", "BT3", "BT5"})


class TestRuleCheck(FrappeTestCase):
    def test_rule_passes(self):
        values = {"rm_d1_mm": 6.0, "fg_d1_mm": 4.5}
        self.assertTrue(rule_passes("rm_d1_mm == fg_d1_mm + 1.5", values))
        self.assertTrue(rule_passes("rm_d1_mm >= ceiling(fg_d1_mm)  and  rm_d1_mm <= 6", values))
        self.assertFalse(rule_passes("rm_d1_mm < CEILING(fg_d1_mm)", values))

    def test_missing_value_does_not_pass(self):
        self.assertFalse(rule_passes("rm_l1_mm > 5", {"rm_d1_mm": 6.0}))

    def test_decimal_values_on_the_limit_pass(self):
        # In float 2.2 + 0.2 is 2.4000000000000004, which is more than 2.4 (PS2701163)
        values = {"rm_d1_mm": 2.4, "fg_d1_mm": 2.2}
        self.assertTrue(rule_passes("rm_d1_mm <= (fg_d1_mm + 2) and rm_d1_mm >= (fg_d1_mm + 0.2)", values))
        self.assertTrue(rule_passes("rm_d1_mm == fg_d1_mm + .2", values))
        self.assertFalse(rule_passes("rm_d1_mm > fg_d1_mm + 0.2", values))

    def test_rule_failures_of_one_item(self):
        restrictions = [
            rule("Base Material", "HSS\nCarbide"),
            rule("Tool Type", "No"),
            rule("d1_mm", numeric=1, formula="rm_d1_mm >= fg_d1_mm && rm_d1_mm <= fg_d1_mm + 2"),
        ]
        known = {"fg_d1_mm": 6.0}
        self.assertEqual(
            get_rule_failures(restrictions, known, "rm", [att("Base Material", "HSS"), att("d1_mm", "7", 1)]),
            [],
        )
        self.assertEqual(
            get_rule_failures(
                restrictions, known, "rm", [att("Base Material", "Cobalt"), att("d1_mm", "9", 1)]
            ),
            [
                "Base Material = Cobalt, allowed: Carbide, HSS",
                "rm_d1_mm >= fg_d1_mm && rm_d1_mm <= fg_d1_mm + 2",
            ],
        )
        self.assertEqual(
            get_rule_failures(restrictions, known, "rm", [att("d1_mm", "7", 1)]),
            ["Base Material = not set, allowed: Carbide, HSS"],
        )


class TestGroupTextRules(FrappeTestCase):
    MAP = (
        rm_map("Carbide Quality", "C-3X", "Carbide Quality", "C-3X\nRC-XF1"),
        rm_map("Carbide Quality", "C-3X", "Carbide Quality", "RC-TCHE"),
        rm_map("Carbide Quality", "C-4X", "Carbide Quality", "C-4X"),
    )
    FG: ClassVar[dict] = {
        "fg": {"Carbide Quality": "C-3X", "Base Material": "Carbide"},
        "rm": {"Carbide Quality": "RC-XF1"},
    }

    def test_repeated_rows_are_joined_and_no_is_any(self):
        rows = [
            rule("Tool Type", "Drill"),
            rule("Tool Type", "Tap\nReamer"),
            rule("Series", "No"),
            rule("d1_mm", numeric=1, formula="rm_d1_mm > 1"),
        ]
        self.assertEqual(group_text_rules(rows), {"Tool Type": {"Drill", "Tap", "Reamer"}, "Series": None})
        self.assertEqual(group_text_rules([rule("Series", "No")], no_means_any=False), {"Series": {"No"}})

    def test_same_as_fg_and_same_as_rm(self):
        self.assertEqual(
            group_text_rules([rule("Carbide Quality", source="Same as FG")], self.FG),
            {"Carbide Quality": {"C-3X"}},
        )
        self.assertEqual(
            group_text_rules([rule("Carbide Quality", source="Same as RM")], self.FG),
            {"Carbide Quality": {"RC-XF1"}},
        )
        self.assertEqual(group_text_rules([rule("Grade", source="Same as FG")], self.FG), {"Grade": set()})

    def test_rm_map(self):
        self.assertEqual(
            group_text_rules([rule("Base Material", "Carbide")], self.FG, self.MAP),
            {"Base Material": {"Carbide"}, "Carbide Quality": {"C-3X", "RC-XF1", "RC-TCHE"}},
        )
        other = {"fg": {"Carbide Quality": "C-1X"}}
        self.assertEqual(group_text_rules([], other, self.MAP), {"Carbide Quality": set()})
        # A rule row and the map for the same attribute: both must pass (the save refuses this)
        self.assertEqual(
            group_text_rules([rule("Carbide Quality", "C-3X")], self.FG, self.MAP),
            {"Carbide Quality": {"C-3X"}},
        )


class TestOperationApplies(FrappeTestCase):
    def test_conditions(self):
        coating = frappe._dict(
            condition_attribute="Special Treatment", condition_type="Not In", condition_values="None"
        )
        self.assertTrue(operation_applies(coating, {"Special Treatment": "TiAlN"}))
        self.assertFalse(operation_applies(coating, {"Special Treatment": "None"}))
        self.assertTrue(operation_applies(coating, {}))
        only = frappe._dict(
            condition_attribute="Purpose", condition_type="In", condition_values="General\nSteel"
        )
        self.assertTrue(operation_applies(only, {"Purpose": "Steel"}))
        self.assertFalse(operation_applies(only, {}))
        self.assertTrue(operation_applies(frappe._dict(operation="Marking"), {}))


class TestRankRmRows(FrappeTestCase):
    def test_lowest_cost_first_and_no_rate_last(self):
        rows = [
            frappe._dict(item_code="RM-A", calculated_qty=866),
            frappe._dict(item_code="RM-B", calculated_qty=2600),
            frappe._dict(item_code="RM-C", calculated_qty=100),
            frappe._dict(item_code="RM-D", calculated_qty=2600),
        ]
        rank_rm_rows(rows, {"RM-A": 2960, "RM-B": 200, "RM-D": 300}, settings=(100, 5))
        self.assertEqual([d.item_code for d in rows], ["RM-B", "RM-D", "RM-A", "RM-C"])
        self.assertEqual([d.idx for d in rows], [1, 2, 3, 4])
        self.assertEqual(rows[0].rm_cost, 520000)
        self.assertEqual(rows[0].adjusted_rm_cost, 520000)
        self.assertEqual(rows[3].valuation_rate, 0)

    def test_old_stock_ranks_by_its_discount(self):
        rows = [
            frappe._dict(item_code="RM-NEW", calculated_qty=10, average_stock_age=30),
            frappe._dict(item_code="RM-OLD", calculated_qty=10, average_stock_age=1000),
            frappe._dict(item_code="RM-OLD-DEAR", calculated_qty=10, average_stock_age=1000),
        ]
        rank_rm_rows(rows, {"RM-NEW": 100, "RM-OLD": 150, "RM-OLD-DEAR": 250}, settings=(100, 5))
        # 1000 days = 10 steps of 5%: 150 -> 75 is first, 250 -> 125 is after the new 100
        self.assertEqual([d.item_code for d in rows], ["RM-OLD", "RM-NEW", "RM-OLD-DEAR"])
        self.assertEqual(rows[0].age_adjusted_rate, 75)
        self.assertEqual(rows[0].rm_cost, 1500)
        self.assertEqual(rows[0].adjusted_rm_cost, 750)

    def test_same_cost_sorts_by_size(self):
        # Item code order is A, B, C; size order is C (d1 3), A (d1 10), B (d1 12)
        size_keys = {
            "RM-A": ("T", ((0, 10.0, ""),), "RM-A"),
            "RM-B": ("T", ((0, 12.0, ""),), "RM-B"),
            "RM-C": ("T", ((0, 3.0, ""),), "RM-C"),
        }
        no_rate = [frappe._dict(item_code=code, calculated_qty=1) for code in ("RM-A", "RM-B", "RM-C")]
        rank_rm_rows(no_rate, {}, settings=(100, 5), size_keys=size_keys)
        self.assertEqual([d.item_code for d in no_rate], ["RM-C", "RM-A", "RM-B"])

        same_rate = [frappe._dict(item_code=code, calculated_qty=1) for code in ("RM-A", "RM-B", "RM-C")]
        rank_rm_rows(same_rate, {"RM-A": 80, "RM-B": 50, "RM-C": 50}, settings=(100, 5), size_keys=size_keys)
        self.assertEqual([d.item_code for d in same_rate], ["RM-C", "RM-B", "RM-A"])

    def test_without_size_keys_same_cost_sorts_by_item_code(self):
        rows = [frappe._dict(item_code=code, calculated_qty=1) for code in ("RM-B", "RM-C", "RM-A")]
        rank_rm_rows(rows, {}, settings=(100, 5))
        self.assertEqual([d.item_code for d in rows], ["RM-A", "RM-B", "RM-C"])


class TestProcessSheetRmStock(FrappeTestCase):
    """The RM table shows only RM that cover the full qty, or only the others with Show Unavailable RM (#281)."""

    PS_MODULE = "rigpl_erpnext.manufacturing_rigpl.doctype.process_sheet.process_sheet"

    def make_sheet(self, show_unavailable=0):
        ps = frappe.new_doc("Process Sheet")
        ps.raw_material_source_warehouse = "WH-RM"
        ps.show_unavailable_rm = show_unavailable
        # insert() makes the empty tables (_set_defaults). new_doc does not
        ps.set("rm_consumed", [])
        return ps

    def qty_row(self, code, actual, reserved=0, warehouse="WH-RM"):
        return frappe._dict(
            item_code=code,
            warehouse=warehouse,
            actual_qty=actual,
            reserved_for_prd=reserved,
            stock_uom="Kg",
            prd_qty=reserved,
            on_so=0,
            on_po=0,
            planned=0,
        )

    def qty_rows(self):
        return [
            self.qty_row("RM-FULL", 10),
            self.qty_row("RM-EXACT", 8),
            self.qty_row("RM-PART", 5),
            self.qty_row("RM-ZERO", 0),
            self.qty_row("RM-RESERVED", 10, reserved=7),
            self.qty_row("RM-OTHER", 9, warehouse="WH-OTHER"),
        ]

    CALC: ClassVar[dict] = {
        code: 8
        for code in ("RM-FULL", "RM-EXACT", "RM-PART", "RM-ZERO", "RM-RESERVED", "RM-OTHER", "RM-NOBIN")
    }

    def rm_items(self):
        return [frappe._dict(name=code) for code in self.CALC]

    def test_unchecked_keeps_only_rm_that_covers_the_full_qty(self):
        kept = self.make_sheet(0).filter_rm_by_stock(self.rm_items(), self.qty_rows(), self.CALC)
        self.assertEqual([d.name for d in kept], ["RM-FULL", "RM-EXACT"])

    def test_checked_keeps_the_zero_partial_and_reserved_rm(self):
        kept = self.make_sheet(1).filter_rm_by_stock(self.rm_items(), self.qty_rows(), self.CALC)
        self.assertEqual(
            [d.name for d in kept], ["RM-PART", "RM-ZERO", "RM-RESERVED", "RM-OTHER", "RM-NOBIN"]
        )

    def sheet_with_rows(self, show_unavailable):
        ps = self.make_sheet(show_unavailable)
        for code, rate in (("RM-DEAR", 90), ("RM-PART", 1), ("RM-CHEAP", 10)):
            ps.append(
                "rm_consumed",
                {
                    "item_code": code,
                    "valuation_rate": rate,
                    "calculated_qty": 8,
                    "source_warehouse": "WH-RM",
                },
            )
        ps.docstatus = 0
        return ps

    def run_onload(self, ps):
        qty_rows = [self.qty_row("RM-DEAR", 8), self.qty_row("RM-PART", 5), self.qty_row("RM-CHEAP", 20)]
        with patch(self.PS_MODULE + ".find_item_quantities", return_value=qty_rows), patch(
            self.PS_MODULE + ".get_stock_ages", return_value={}
        ), patch(self.PS_MODULE + ".get_size_sort_keys", return_value={}), patch(
            "rigpl_erpnext.manufacturing_rigpl.utils.manufacturing_utils.get_rm_age_discount_settings",
            return_value=(100, 5),
        ):
            ps.onload()

    def test_onload_uses_the_current_stock_and_ranks_again(self):
        ps = self.sheet_with_rows(0)
        self.run_onload(ps)
        self.assertEqual([d.item_code for d in ps.rm_consumed], ["RM-CHEAP", "RM-DEAR"])
        self.assertEqual([d.idx for d in ps.rm_consumed], [1, 2])

    def test_onload_with_unavailable_checked_shows_only_the_partial_rm(self):
        ps = self.sheet_with_rows(1)
        self.run_onload(ps)
        self.assertEqual([d.item_code for d in ps.rm_consumed], ["RM-PART"])

    def test_no_rm_leaves_the_rm_table_blank_without_an_error(self):
        ps = self.make_sheet()
        ps.append("item_manufactured", {"item_code": "WIP-OLD"})
        bt_doc = frappe._dict(operations=[frappe._dict(allow_consumption_of_rm=1)])
        with patch.object(ps, "get_rm_items_from_template", return_value=[]), patch.object(
            ps, "get_calculated_qtys", return_value={}
        ), patch(self.PS_MODULE + ".find_item_quantities", return_value=[]):
            ps.get_rm_sizes(bt_doc)
        self.assertEqual(ps.rm_consumed or [], [])
        self.assertEqual(ps.item_manufactured, [])

    def test_no_rule_match_skips_the_rm_formulas(self):
        ps = self.make_sheet()
        ps.bom_template, ps.routing = "BT-X", "ROUTING-X"
        with patch.object(ps, "get_item_list", return_value=[]), patch.object(ps, "get_routing"), patch(
            self.PS_MODULE + ".get_req_sizes_from_template", return_value=[]
        ), patch(self.PS_MODULE + ".calculate_batch_size") as batch_size, patch(
            self.PS_MODULE + ".calculate_operation_cost"
        ), patch(self.PS_MODULE + ".update_warehouse_from_bt"):
            ps.get_routing_from_template(frappe._dict(), frappe._dict(name="BT-X"))
        batch_size.assert_not_called()

    def test_submit_without_rm_is_blocked(self):
        ps = self.make_sheet()
        ps.bom_template, ps.quantity = "BT-X", 10
        ps.append("operations", {"operation": "Cutting", "allow_consumption_of_rm": 1})
        bt_doc = frappe._dict(operations=[])
        with patch.object(frappe, "get_doc", return_value=bt_doc), patch(
            self.PS_MODULE + ".update_ps_operations"
        ):
            self.assertRaisesRegex(
                frappe.ValidationError, "Raw Material Consumption is Required", ps.on_submit
            )

    def test_so_detail_is_not_read_when_given(self):
        with patch.object(frappe.db, "get_value") as get_value:
            self.assertEqual(get_ps_so_detail(None, ""), "")
            self.assertEqual(get_ps_so_detail("PS-X", "SOI-1"), "SOI-1")
            get_value.assert_not_called()
            get_value.return_value = "SOI-2"
            self.assertEqual(get_ps_so_detail("PS-X"), "SOI-2")


class TestMergeWipItems(FrappeTestCase):
    def test_duplicate_does_not_skip_later_items(self):
        wip = lambda name: frappe._dict(name=name, description=name)  # noqa: E731
        merged = merge_wip_items([[wip("W-1"), wip("W-2")], [wip("W-2"), wip("W-3")], None, [wip("W-12")]])
        self.assertEqual([d.name for d in merged], ["W-1", "W-2", "W-3", "W-12"])


SIZE_TEMPLATE = "_Test RIGPL PS Size Template"


class TestSizeSortKeys(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_sorts_by_template_attributes_in_table_order(self):
        for attribute in (D1, L1):
            if not frappe.db.exists("Item Attribute", attribute):
                insert_numeric_attribute(attribute)
        insert_item(SIZE_TEMPLATE, attributes=[(D1, ""), (L1, "")])
        # Item code order is A, B, C, D; size order is d1, then l1, with "10" after "9"
        sizes = {"A": ("10", "50"), "B": ("9", "60"), "C": ("9", "40"), "D": ("10", "5")}
        for code, (d1, l1) in sizes.items():
            insert_item(f"_Test RIGPL PS Size {code}", SIZE_TEMPLATE, attributes=[(D1, d1), (L1, l1)])
        items = [f"_Test RIGPL PS Size {code}" for code in sizes]
        get_size_sort_keys(items)  # fills the meta cache

        with assert_max_queries(3, test_case=self):
            keys = get_size_sort_keys(items)
        ordered = sorted(items, key=keys.get)
        self.assertEqual([name[-1] for name in ordered], ["C", "B", "D", "A"])
        self.assertEqual(get_size_sort_keys([]), {})


class TestAgeAdjustedRate(FrappeTestCase):
    def test_full_steps_only_and_never_below_zero(self):
        for age, rate in ((0, 100), (99, 100), (100, 95), (1000, 50), (1999, 5), (2500, 0)):
            self.assertAlmostEqual(age_adjusted_rate(100, age, 100, 5), rate, msg=age)

    def test_no_step_days_gives_no_discount(self):
        self.assertEqual(age_adjusted_rate(100, 1000, 0, 5), 100)

    @change_settings("RIGPL Settings", {"rm_age_step_days": 50, "rm_age_step_discount": 10})
    def test_settings(self):
        self.assertEqual(get_rm_age_discount_settings(), (50, 10))

    @change_settings("RIGPL Settings", {"rm_age_step_days": 0})
    def test_empty_step_days_uses_the_default(self):
        self.assertEqual(get_rm_age_discount_settings()[0], 100)


class TestBestRmBypass(FrappeTestCase):
    """The best RM is an RM with free stock of any matching template, and the leeway is 3000 (#281)."""

    def kept(self, cost=160000, item="RM-Z", rate=10):
        return frappe._dict(item_code=item, valuation_rate=rate, adjusted_rm_cost=cost)

    def cand(self, item, cost, free=1000, calc=1000, template="BT-1"):
        return frappe._dict(
            item_code=item, bom_template=template, adjusted_rm_cost=cost, free_qty=free, calculated_qty=calc
        )

    def test_cheaper_rm_above_the_leeway_is_a_bypass(self):
        kept, better = get_best_rm_bypass([self.kept()], [self.cand("RM-Y", 150000)], 3000, "BT-1")
        self.assertEqual(kept.item_code, "RM-Z")
        self.assertEqual([(d.item_code, d.saving) for d in better], [("RM-Y", 10000)])

    def test_saving_below_the_leeway_is_not_a_bypass(self):
        self.assertIsNone(get_best_rm_bypass([self.kept()], [self.cand("RM-Y", 157000)], 3000, "BT-1"))
        self.assertIsNone(get_best_rm_bypass([self.kept()], [self.cand("RM-Y", 150000)], 10000, "BT-1"))

    def test_partial_stock_saves_only_on_the_part_it_covers(self):
        # 160000 - 100000 = 60000 for the full qty, but 50 of 1000 pcs is 5% = 3000
        small = self.cand("RM-X", 100000, free=50)
        self.assertIsNone(get_best_rm_bypass([self.kept()], [small], 3000, "BT-1"))
        big = self.cand("RM-Y", 100000, free=800)
        found = get_best_rm_bypass([self.kept()], [small, big], 3000, "BT-1")
        self.assertEqual([(d.item_code, round(d.saving, 2)) for d in found[1]], [("RM-Y", 48000)])

    def test_other_template_is_listed_but_the_same_rm_of_the_same_template_is_not(self):
        same = self.cand("RM-Z", 100000, template="BT-1")
        other = self.cand("RM-Z", 100000, template="BT-2")
        self.assertIsNone(get_best_rm_bypass([self.kept()], [same], 3000, "BT-1"))
        found = get_best_rm_bypass([self.kept()], [same, other], 3000, "BT-1")
        self.assertEqual([d.bom_template for d in found[1]], ["BT-2"])

    def test_reserved_rm_is_not_a_candidate_so_the_last_rm_is_the_best(self):
        # X and Y have no free stock because submitted sheets reserve it: only Z is left
        qty_rows = [
            frappe._dict(item_code="RM-X", warehouse="WH", actual_qty=50, reserved_for_prd=50),
            frappe._dict(item_code="RM-Y", warehouse="WH", actual_qty=800, reserved_for_prd=800),
            frappe._dict(item_code="RM-Z", warehouse="WH", actual_qty=1000, reserved_for_prd=0),
        ]
        free = get_free_qty_map(qty_rows)
        self.assertEqual(free[("RM-X", "WH")], 0)
        candidates = [self.cand(code, 150000) for code in ("RM-X", "RM-Y", "RM-Z") if free[(code, "WH")] > 0]
        self.assertIsNone(get_best_rm_bypass([self.kept(150000)], candidates, 3000, "BT-1"))

    def test_kept_rm_without_a_rate_is_not_checked(self):
        self.assertIsNone(get_best_rm_bypass([self.kept(0, rate=0)], [self.cand("RM-Y", 1)], 3000, "BT-1"))

    def test_message_lists_template_rm_and_value_difference(self):
        kept, better = get_best_rm_bypass([self.kept()], [self.cand("RM-Y", 150000, free=500)], 3000, "BT-1")
        html = best_rm_message_html(kept, better)
        # 10000 less x 500 of 1000 pcs covered (50%) = 5000
        for text in ("RM-Z", "RM-Y", "BT-1", "150000", "<td>5000.0</td>", "<td>50</td>"):
            self.assertIn(text, html)


class TestRmAvailable(FrappeTestCase):
    def test_full_cover_is_available_and_zero_or_partial_is_not(self):
        self.assertTrue(is_rm_available(10, 8))
        self.assertTrue(is_rm_available(8, 8))
        self.assertFalse(is_rm_available(5, 8))
        self.assertFalse(is_rm_available(0, 8))
        self.assertFalse(is_rm_available(None, 8))
        self.assertTrue(is_rm_available(3, 0))


RM_SETTINGS = frappe._dict(min_value=3000, percent=5, qty_percent=20, max_value=25000)


class TestRmExcess(FrappeTestCase):
    def rows(self, *rows):
        return [frappe._dict(item_code=item, qty=qty, calculated_qty=calc) for item, qty, calc in rows]

    def test_only_use_above_the_calculated_qty_is_excess(self):
        excess = get_rm_excess(
            self.rows(("RM-A", 12, 10), ("RM-B", 3, 5)), {"RM-A": 1000, "RM-B": 50}, RM_SETTINGS
        )
        self.assertEqual((excess.excess_qty, excess.excess_value, excess.used_value), (2, 2000, 12150))
        self.assertEqual(excess.allowed, 3000)

    def test_allowed_is_between_the_min_value_and_the_ceiling(self):
        for calc, allowed in ((10, 3000), (100, 5000), (1000, 25000)):
            self.assertEqual(
                get_rm_excess(self.rows(("RM-A", 1, calc)), {"RM-A": 1000}, RM_SETTINGS).allowed, allowed
            )

    @change_settings(
        "RIGPL Settings",
        {
            "min_rm_excess_value": 2000,
            "rm_excess_percent": 3,
            "rm_max_qty_difference_percent": 15,
            "rm_max_difference_value": 9000,
        },
    )
    def test_settings(self):
        self.assertEqual(
            get_rm_check_settings(), {"min_value": 2000, "percent": 3, "qty_percent": 15, "max_value": 9000}
        )


class TestRmRowFailure(FrappeTestCase):
    def check(self, cases):
        """Each case is (qty, calculated qty, rate, made qty, a bypass is needed)."""
        for qty, calc, rate, made, fails in cases:
            with self.subTest(qty=qty, calc=calc, rate=rate, made=made):
                row = frappe._dict(qty=qty, calculated_qty=calc)
                self.assertEqual(bool(get_rm_row_failure(row, rate, made, RM_SETTINGS)), fails)

    def test_nothing_made(self):
        self.check([(0, 10, 100, 0, False), (10, 10, 100, 0, True), (1, 10, 0, 0, True)])

    def test_no_consumption(self):
        self.check([(0, 10, 100, 5, True), (0, 1, 0, 5, True), (0, 0, 100, 5, True)])

    def test_no_calculated_qty(self):
        self.check([(1, 0, 0, 5, True)])

    def test_qty_difference(self):
        self.check(
            [
                (8, 10, 100, 10, False),
                (12, 10, 100, 10, False),
                (10, 10, 100, 10, False),
                (7.9, 10, 100, 10, True),
                (12.1, 10, 100, 10, True),
                (39, 10, 100, 10, True),
                (2, 1, 100, 1, True),
                (3, 4, 100, 4, True),
                (1.2, 1, 100, 1, False),
            ]
        )

    def test_value_difference(self):
        self.check(
            [
                (7, 10, 1000, 10, True),  # 30% is above the qty limit
                (95, 100, 1000, 10, False),
                (94, 100, 1000, 10, True),
                (105, 100, 1000, 10, False),
                (106, 100, 1000, 10, True),
                (975, 1000, 1000, 10, False),
                (974, 1000, 1000, 10, True),  # the ceiling
            ]
        )

    def test_no_rate(self):
        self.check([(800, 1000, 0, 10, False), (799, 1000, 0, 10, True)])


class TestCheckRmConsumption(FrappeTestCase):
    def job_card(self, *rows, made=10):
        rm = [
            frappe._dict(idx=idx, item_code="RM-A", qty=qty, calculated_qty=10, bypass_qty_check=bypass)
            for idx, (qty, bypass) in enumerate(rows, start=1)
        ]
        return frappe._dict(rm_consumed=rm, total_completed_qty=made, total_rejected_qty=0)

    def check(self, jc_doc):
        with patch(
            "rigpl_erpnext.manufacturing_rigpl.utils.job_card_utils.get_item_rates",
            return_value={"RM-A": 100},
        ):
            check_rm_consumption(jc_doc)

    def test_no_consumption_stops_the_submit(self):
        self.assertRaises(frappe.ValidationError, self.check, self.job_card((0, 0)))

    def test_bypass_allows_that_row(self):
        self.check(self.job_card((0, 1)))

    def test_bypass_of_another_row_does_not_count(self):
        self.assertRaises(frappe.ValidationError, self.check, self.job_card((10, 1), (0, 0)))

    def test_no_rm_row(self):
        self.assertRaises(frappe.ValidationError, self.check, self.job_card())
        self.check(self.job_card(made=0))


class TestScrapQty(FrappeTestCase):
    def test_formula_with_qty_and_attributes(self):
        fg, rm = [att("oal", "120", 1)], [att("oal", "150", 1), att("d1_mm", "10", 1)]
        formula = "rm_qty * (rm_oal - fg_oal * int(rm_oal / fg_oal)) * rm_d1_mm * rm_d1_mm * 0.0001"
        self.assertEqual(calculate_scrap_qty(formula, 8, fg, rm, [], rm_qty=8), 2.4)
        self.assertEqual(calculate_scrap_qty("qty * 0.01", 250, fg, rm, []), 2.5)
        self.assertEqual(calculate_scrap_qty("qty - 1000", 5, [], [], []), 0)


class TestRoundUpQty(FrappeTestCase):
    def test_round_up(self):
        self.assertEqual(round_up_qty(25.7), 26)
        self.assertEqual(round_up_qty(26.06158079999999), 27)
        self.assertEqual(round_up_qty(26.0000001), 26)
        self.assertEqual(round_up_qty(26), 26)


class TestUserGuide(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")

    def test_guides(self):
        self.assertIn("<h1", get_user_guide("bom_templates"))
        self.assertIn("<h1", get_user_guide("process_sheet"))
        self.assertIn("<details><summary>", get_user_guide("sales_order_quantity"))
        self.assertIn("<details><summary>", get_user_guide("rigpl_settings"))
        self.assertRaises(frappe.ValidationError, get_user_guide, "../../hooks")
        frappe.set_user("Guest")
        self.assertRaises(frappe.PermissionError, get_user_guide, "process_sheet")
        self.assertRaises(frappe.PermissionError, get_user_guide, "sales_order_quantity")
        self.assertRaises(frappe.PermissionError, get_user_guide, "rigpl_settings")

    def test_sub_sections_are_collapsed_inside_their_section(self):
        html = get_collapsed_html("# Top\n\n## One\n\nText\n\n### Two\n\nMore\n\n## Three\n\nEnd\n")
        one, three = html.split("<summary><b>Three</b>")
        self.assertIn("<summary><b>Two</b></summary>", one)
        self.assertNotIn("<h3", html)
        # One, Two inside it, and the opening tag of Three
        self.assertEqual(one.count("<details"), 3)
        self.assertEqual((one.count("</details>"), three.count("</details>")), (2, 1))

    def test_settings_guide_has_each_field(self):
        # One collapsed section for each section of the form, with one for each field inside it
        html = get_user_guide("rigpl_settings")
        fields = frappe.get_meta("RIGPL Settings").fields
        sections = [d.label for d in fields if d.fieldtype == "Section Break"]
        missing = [
            label
            for label in sections
            if "<details><summary><b>{0}</b>".format(escape_html(label)) not in html
        ]
        missing += [
            d.label
            for d in fields
            if d.fieldtype not in ("Section Break", "Column Break")
            and '<details class="ml-3"><summary><b>{0}</b>'.format(escape_html(d.label)) not in html
        ]
        self.assertEqual(missing, [])


class TestFgRulesCache(FrappeTestCase):
    def tearDown(self):
        clear_fg_rules_cache()

    def test_cache_is_used_and_cleared(self):
        clear_fg_rules_cache()
        get_fg_restriction_rules()
        self.assertIsNotNone(frappe.cache().get_value(FG_RULES_CACHE_KEY))
        with assert_max_queries(0, test_case=self):
            get_fg_restriction_rules()
        clear_fg_rules_cache()
        self.assertIsNone(frappe.cache().get_value(FG_RULES_CACHE_KEY))

    def test_disabled_template_is_not_read(self):
        disabled = frappe.get_all("BOM Template RIGPL", filters={"disabled": 1}, pluck="name")
        if not disabled:
            self.skipTest("No disabled BOM Template on this site")
        clear_fg_rules_cache()
        self.assertFalse(set(disabled) & set(get_fg_restriction_rules()["rules"]))


class TestMatchBomTemplatesBulk(FrappeTestCase):
    def test_bulk_is_same_as_single_with_fixed_queries(self):
        items = frappe.get_all(
            "Item",
            filters={"disabled": 0, "include_item_in_manufacturing": 1, "variant_of": ("is", "set")},
            pluck="name",
            limit=50,
        )
        if not items:
            self.skipTest("No manufacturing variants on this site")
        match_bom_templates_bulk(items[:1])
        # 1 attribute query and 1 usage query for the chunk; the rules come from the cache
        with assert_max_queries(2, test_case=self):
            bulk = match_bom_templates_bulk(items)
        prepared = get_fg_restriction_rules()
        usage = get_template_usage(items)
        for item in items:
            single = match_bom_templates(
                prepared,
                frappe.get_all(
                    "Item Variant Attribute",
                    filters={"parent": item, "parenttype": "Item"},
                    fields=["attribute", "attribute_value", "numeric_values"],
                    order_by="idx",
                ),
                usage.get(item),
            )
            self.assertEqual(bulk[item], single, item)


TEST_BM = "_Test RIGPL BM"


class TestItemsForRules(FrappeTestCase):
    def setUp(self):
        for name, d1, l1 in (
            ("_Test RIGPL RM 6x50", "6", "50"),
            ("_Test RIGPL RM 8x50", "8", "50"),
            ("_Test RIGPL RM 6x20", "6", "20"),
        ):
            insert_item(
                name,
                variant_of="_Test RIGPL RM",
                attributes=[("Base Material", TEST_BM), ("d1_mm", d1), ("l1_mm", l1)],
            )
            frappe.db.set_value("Item", name, "end_of_life", "2099-12-31")
        insert_item(
            "_Test RIGPL RM other",
            variant_of="_Test RIGPL RM",
            attributes=[("Base Material", "_Test RIGPL other"), ("d1_mm", "6"), ("l1_mm", "50")],
        )
        frappe.db.set_value("Item", "_Test RIGPL RM other", "end_of_life", "2099-12-31")

    def tearDown(self):
        frappe.db.rollback()

    def test_text_and_numeric_rules(self):
        restrictions = [
            rule("Base Material", TEST_BM + "2\n" + TEST_BM),
            rule("d1_mm", numeric=1, formula="rm_d1_mm == fg_d2_mm || rm_d1_mm == fg_d2_mm + 2"),
            rule("l1_mm", numeric=1, formula="rm_l1_mm >= fg_l2_mm"),
        ]
        known = {"fg": [att("d2_mm", "6", 1), att("l2_mm", "40", 1)]}
        names = [d.name for d in get_items_for_rules(restrictions, known, "rm", allow_zero_rol=1)]
        self.assertEqual(names, ["_Test RIGPL RM 6x50", "_Test RIGPL RM 8x50"])

    def test_rm_rows_that_fail_the_rules(self):
        insert_item(
            "_Test RIGPL FG 6x40", variant_of="_Test RIGPL FG", attributes=[("d2_mm", "6"), ("l2_mm", "40")]
        )
        bt_doc = frappe._dict(
            name="_Test RIGPL BT",
            rm_restrictions=[
                rule("Base Material", TEST_BM),
                rule("d1_mm", numeric=1, formula="rm_d1_mm == fg_d2_mm"),
                rule("l1_mm", numeric=1, formula="rm_l1_mm >= fg_l2_mm"),
            ],
        )
        rows = [frappe._dict(idx=1, item_code="_Test RIGPL RM 6x50")]
        get_rm_rule_errors(bt_doc, "_Test RIGPL FG 6x40", None, rows)  # loads the meta into the cache
        with assert_max_queries(3, test_case=self):
            self.assertEqual(get_rm_rule_errors(bt_doc, "_Test RIGPL FG 6x40", None, rows), [])

        rows += [
            frappe._dict(idx=2, item_code="_Test RIGPL RM 8x50"),
            frappe._dict(idx=3, item_code="_Test RIGPL RM 6x20"),
            frappe._dict(idx=4, item_code="_Test RIGPL RM other"),
        ]
        with assert_max_queries(3, test_case=self):
            errors = get_rm_rule_errors(bt_doc, "_Test RIGPL FG 6x40", None, rows)
        self.assertEqual(
            [(row.idx, failures) for row, failures in errors],
            [
                (2, ["rm_d1_mm == fg_d2_mm"]),
                (3, ["rm_l1_mm >= fg_l2_mm"]),
                (4, ["Base Material = _Test RIGPL other, allowed: " + TEST_BM]),
            ],
        )

    def test_repeated_rows_same_as_and_rm_map(self):
        known = {"fg": [att("Base Material", TEST_BM)], "rm": [att("Base Material", "_Test RIGPL other")]}
        both = [
            rule("Base Material", TEST_BM),
            rule("Base Material", "_Test RIGPL other"),
            rule("l1_mm", numeric=1, formula="rm_l1_mm >= 50"),
        ]
        names = [d.name for d in get_items_for_rules(both, known, "rm", allow_zero_rol=1)]
        self.assertEqual(names, ["_Test RIGPL RM 6x50", "_Test RIGPL RM 8x50", "_Test RIGPL RM other"])
        same = [rule("Base Material", source="Same as FG")]
        names = [d.name for d in get_items_for_rules(same, known, "rm", allow_zero_rol=1)]
        self.assertEqual(names, ["_Test RIGPL RM 6x20", "_Test RIGPL RM 6x50", "_Test RIGPL RM 8x50"])
        wip = [rule("Base Material", source="Same as RM")]
        names = [d.name for d in get_items_for_rules(wip, known, "wip", allow_zero_rol=1)]
        self.assertEqual(names, ["_Test RIGPL RM other"])
        mapping = [rm_map("Base Material", TEST_BM, "Base Material", "_Test RIGPL other")]
        names = [d.name for d in get_items_for_rules([], known, "rm", allow_zero_rol=1, rm_map=mapping)]
        self.assertEqual(names, ["_Test RIGPL RM other"])
        self.assertEqual(get_items_for_rules([], {"fg": []}, "rm", allow_zero_rol=1, rm_map=mapping), [])

    def test_rule_failures_with_a_map(self):
        mapping = [rm_map("Base Material", TEST_BM, "Base Material", "_Test RIGPL other")]
        known_text = {"fg": {"Base Material": TEST_BM}}
        failures = get_rule_failures([], {}, "rm", [att("Base Material", TEST_BM)], known_text, mapping)
        self.assertEqual(failures, [f"Base Material = {TEST_BM}, allowed: _Test RIGPL other"])
        self.assertEqual(
            get_rule_failures([], {}, "rm", [att("Base Material", "_Test RIGPL other")], known_text, mapping),
            [],
        )

    def test_no_value_is_not_a_filter_and_rol_filter(self):
        restrictions = [rule("Base Material", TEST_BM), rule("Tool Type", "No")]
        self.assertEqual(len(get_items_for_rules(restrictions, {}, "rm", allow_zero_rol=1)), 3)
        self.assertEqual(get_items_for_rules(restrictions, {}, "rm", allow_zero_rol=0), [])


def op(operation, consume=0):
    return frappe._dict(operation=operation, allow_consumption_of_rm=consume)


def jc(name, consume=0, transfer=0):
    return frappe._dict(name=name, allow_consumption_of_rm=consume, transfer_entry=transfer)


class TestMatchExistingJobCards(FrappeTestCase):
    def test_transfer_operation_matches_transfer_job_cards(self):
        cards = [jc("JC1", transfer=1), jc("JC2", transfer=0)]
        found = match_existing_job_cards([op("Coating")], "Coating", cards, {}, [])
        self.assertEqual([d.name for d in found], ["JC1"])

    def test_rm_operation_needs_the_same_rm(self):
        cards = [jc("JC1", consume=1), jc("JC2", consume=1), jc("JC3", consume=0)]
        jc_rm = {"JC1": ["RM-A", "RM-B"], "JC2": ["RM-A", "RM-C"]}
        found = match_existing_job_cards(
            [op("Cutting", consume=1)], "Cutting", cards, jc_rm, ["RM-B", "RM-A"]
        )
        self.assertEqual([d.name for d in found], ["JC1"])

    def test_other_operation_and_repeated_rows(self):
        cards = [jc("JC1", transfer=1)]
        ops = [op("Coating"), op("Grinding"), op("Coating")]
        found = match_existing_job_cards(ops, "Coating", cards, {}, [])
        self.assertEqual([d.name for d in found], ["JC1", "JC1"])
        self.assertEqual(match_existing_job_cards(ops, "Marking", cards, {}, []), [])


def sheet(status="Submitted", quantity=100, produced=0, short_closed=0):
    return frappe._dict(
        status=status, quantity=quantity, produced_qty=produced, short_closed_qty=short_closed
    )


def card(completed, short_close=0):
    return frappe._dict(total_completed_qty=completed, short_close_operation=short_close)


def row(idx=1, planned=100):
    return frappe._dict(idx=idx, planned_qty=planned)


class TestProducedQtyChanges(FrappeTestCase):
    def test_submit_first_operation_in_progress(self):
        op_values, ps_values = get_produced_qty_changes(card(40), "Submit", sheet(), row(), 40)
        self.assertEqual(op_values, {"completed_qty": 40, "status": "In Progress"})
        self.assertEqual(ps_values, {"status": "In Progress", "produced_qty": 40})

    def test_submit_first_operation_completes_sheet(self):
        op_values, ps_values = get_produced_qty_changes(
            card(60), "Submit", sheet("In Progress", produced=40), row(), 100
        )
        self.assertEqual(op_values, {"completed_qty": 100, "status": "Completed"})
        self.assertEqual(ps_values, {"produced_qty": 100, "status": "Completed"})

    def test_submit_short_close(self):
        op_values, ps_values = get_produced_qty_changes(
            card(30, short_close=1), "Submit", sheet("In Progress", produced=40), row(), 70
        )
        self.assertEqual(op_values, {"completed_qty": 70, "status": "Completed"})
        self.assertEqual(ps_values, {"produced_qty": 100, "short_closed_qty": 30, "status": "Short Closed"})

    def test_submit_later_operation_writes_only_the_operation(self):
        op_values, ps_values = get_produced_qty_changes(
            card(40), "Submit", sheet("In Progress"), row(idx=2), 40
        )
        self.assertEqual(op_values, {"completed_qty": 40, "status": "In Progress"})
        self.assertEqual(ps_values, {})

    def test_cancel_first_operation(self):
        op_values, ps_values = get_produced_qty_changes(
            card(40), "Cancel", sheet("In Progress", produced=40), row(), 0
        )
        self.assertEqual(op_values, {"completed_qty": 0, "status": "In Progress"})
        self.assertEqual(ps_values, {"produced_qty": 0})

    def test_cancel_short_closed(self):
        op_values, ps_values = get_produced_qty_changes(
            card(30, short_close=1), "Cancel", sheet("Short Closed", produced=100, short_closed=30), row(), 40
        )
        self.assertEqual(op_values, {"completed_qty": 40, "status": "In Progress"})
        self.assertEqual(ps_values, {"produced_qty": 40, "short_closed_qty": 0})


def ps_op(operation="Grinding", status="Pending", completed_qty=0, planned_qty=10):
    return frappe._dict(
        operation=operation, status=status, completed_qty=completed_qty, planned_qty=planned_qty
    )


def totals(comp_qty=None, sc_op=None):
    return frappe._dict(comp_qty=comp_qty, sc_op=sc_op)


class TestGetOperationValues(FrappeTestCase):
    TEMPLATE: ClassVar[set] = {"Grinding"}

    def values(self, opd, jc, ps_status="In Progress"):
        from rigpl_erpnext.manufacturing_rigpl.utils.process_sheet_utils import get_operation_values

        return get_operation_values(opd, jc, ps_status, self.TEMPLATE)

    def test_no_job_cards_is_pending(self):
        self.assertEqual(self.values(ps_op(status=None), None), (0, "Pending"))

    def test_partly_done_is_in_progress(self):
        self.assertEqual(self.values(ps_op(), totals(4)), (4, "In Progress"))

    def test_fully_done_is_completed(self):
        self.assertEqual(self.values(ps_op(), totals(10)), (10, "Completed"))

    def test_short_closed(self):
        self.assertEqual(self.values(ps_op(), totals(4, 1)), (4, "Short Closed"))
        self.assertEqual(self.values(ps_op(), totals(0, 1)), (0, "Short Closed"))

    def test_stopped_sheet(self):
        self.assertEqual(self.values(ps_op(), totals(4), "Stopped"), (4, "Stopped"))
        self.assertEqual(self.values(ps_op(), None, "Stopped"), (0, "Stopped"))

    def test_operation_not_in_template_is_obsolete(self):
        self.assertEqual(self.values(ps_op("Coating"), None), (0, "Obsolete"))
        self.assertEqual(self.values(ps_op("Coating"), totals(4)), (4, "Obsolete"))
        self.assertEqual(self.values(ps_op("Coating"), totals(10)), (10, "Completed"))


QTY_ITEM = "_Test RIGPL O'Brien RM"
QTY_WH = "_Test RIGPL O'Brien RM WH"
SUBCON_WH = "_Test RIGPL O'Brien Subcon WH"


class TestItemQuantityQueries(FrappeTestCase):
    def setUp(self):
        insert_stock_item(QTY_ITEM)
        for name, subcon in ((QTY_WH, 0), (SUBCON_WH, 1)):
            frappe.get_doc(
                doctype="Warehouse",
                name=name,
                warehouse_name=name,
                rig_short_code=name[-4:],
                rig_is_subcontracting_warehouse=subcon,
            ).db_insert()

    def tearDown(self):
        frappe.db.rollback()

    def test_find_item_quantities_adds_subcon_stock_for_name_rows(self):
        insert_bin(QTY_ITEM, QTY_WH, actual_qty=10, reserved_qty=2, ordered_qty=3)
        insert_bin(QTY_ITEM, SUBCON_WH, actual_qty=4)

        rows = find_item_quantities([{"name": QTY_ITEM}])

        self.assertEqual(sorted((r.warehouse, r.actual_qty) for r in rows), [(QTY_WH, 10), (SUBCON_WH, 4)])
        self.assertEqual({(r.on_so, r.on_po) for r in rows}, {(2, 7)})

    def test_wip_totals_are_not_added_per_bin(self):
        wip = frappe._dict(item_code=QTY_ITEM)
        qty_rows = [
            frappe._dict(
                item_code=QTY_ITEM, stock_uom="Nos", actual_qty=qty, on_so=2, on_po=3, prd_qty=1, planned=4
            )
            for qty in (10, 4)
        ]

        set_wip_row_quantities(wip, qty_rows)

        self.assertEqual((wip.qty_available, wip.current_projected_qty, wip.projected_qty), (14, 11, 18))

    def test_qty_for_prod_of_open_process_sheets(self):
        insert_process_sheet(
            "_Test RIGPL O'Brien FG", QTY_WH, 1, rm_item=QTY_ITEM, rm_warehouse=QTY_WH, rm_qty=5
        )
        insert_process_sheet(
            "_Test RIGPL O'Brien FG", QTY_WH, 1, rm_item=QTY_ITEM, rm_warehouse=SUBCON_WH, rm_qty=2
        )

        self.assertEqual(get_qty_for_prod(QTY_ITEM, QTY_WH, "rm_consumed"), 5)
        with assert_max_queries(1, test_case=self):
            qtys = get_qty_for_prod_map([(QTY_ITEM, QTY_WH), (QTY_ITEM, SUBCON_WH)], "rm_consumed")
        self.assertEqual(qtys, {(QTY_ITEM, QTY_WH): 5, (QTY_ITEM, SUBCON_WH): 2})


class TestRolIsAReorderLevel(FrappeTestCase):
    """The ROL is the demand of the lead time plus safety stock: the lead time is not used again"""

    def qty_dict(self, **kwargs):
        qd = dict(
            lead_time=67,
            on_so=0,
            on_po=0,
            reserved_for_prd=0,
            finished_qty=100,
            dead_qty=0,
            wip_qty=0,
            planned_qty=0,
            re_order_level=525,
            valuation_rate=10,
        )
        qd.update(kwargs)
        return qd

    def plan(self, **kwargs):
        plan = get_qty_to_manufacture(None, self.qty_dict(re_order_qty=200, **kwargs))
        return plan.min_qty, plan.order_qty, plan.max_qty

    def test_at_the_rol_nothing_is_suggested(self):
        # The maximum is the ROL 525 + ROQ 200 less the stock
        self.assertEqual(self.plan(finished_qty=525), (0, 0, 200))

    def test_below_the_rol_the_roq_is_suggested(self):
        self.assertEqual(self.plan(finished_qty=500), (25, 200, 225))

    def test_far_below_the_rol_the_qty_up_to_it_is_suggested(self):
        self.assertEqual(self.plan(), (425, 425, 625))

    def test_lead_time_does_not_change_the_qty(self):
        self.assertEqual(self.plan(lead_time=30), self.plan(lead_time=120))

    def test_open_documents_count(self):
        # 100 finished + 150 WIP + 100 planned + 75 PO + 50 indent + 50 RM - SO 20 - PRD 5 = 500
        self.assertEqual(
            self.plan(
                wip_qty=150,
                planned_qty=100,
                on_po=75,
                on_indent=50,
                raw_material_qty=50,
                on_so=20,
                reserved_for_prd=5,
            ),
            (25, 200, 225),
        )

    def test_over_stocked_has_no_qty(self):
        self.assertEqual(self.plan(finished_qty=1000), (0, 0, 0))

    def test_item_without_rol_is_made_for_its_orders_only(self):
        # The ROQ of an item without ROL is not used
        self.assertEqual(self.plan(re_order_level=0, on_so=30, finished_qty=10), (20, 20, 20))
        self.assertEqual(self.plan(re_order_level=0), (0, 0, 0))

    def test_min_order_qty_when_it_is_more_than_the_roq(self):
        self.assertEqual(self.plan(min_order_qty=200)[1], 600)

    def test_rol_without_roq_uses_the_rol(self):
        plan = get_qty_to_manufacture(None, self.qty_dict(finished_qty=500))
        self.assertEqual(plan.order_qty, 525)


class TestTemplateFormulaErrors(FrappeTestCase):
    """The formulas of 1 BOM Template are checked before a save and a Process Sheet save (#359)."""

    def template(self, **values):
        bt = frappe._dict(
            name=None, formula="", fg_restrictions=[], rm_restrictions=[], wip_restrictions=[], operations=[]
        )
        bt.update(values)
        return bt

    def errors(self, bt):
        with patch.object(frappe, "get_all", return_value=["d1_mm", "d2_mm"]):
            return get_template_formula_errors(bt)

    def test_valid_template_has_no_errors(self):
        bt = self.template(
            formula="rm_d1_mm * qty",
            fg_restrictions=[rule_row(rule("d1_mm", numeric=1, formula="fg_d1_mm <= fg_d2_mm"), 1)],
            operations=[
                frappe._dict(
                    operation="Cut",
                    idx=1,
                    time_based_on_formula=1,
                    operation_time_formula="fg_d1_mm * 2",
                    batch_size_based_on_formula=0,
                    scrap_qty_formula="",
                )
            ],
        )
        self.assertEqual(self.errors(bt), [])

    def test_each_formula_kind_is_checked(self):
        bt = self.template(
            formula="rm_d3_mm * qty",
            fg_restrictions=[rule_row(rule("d1_mm", numeric=1, formula="fg_d2_mm = fg_d1_mm"), 2)],
            rm_restrictions=[rule_row(rule("d1_mm", numeric=1, formula="rm_d1_mm == fg_d2_mm"), 1)],
            operations=[
                frappe._dict(
                    operation="Cut",
                    idx=1,
                    time_based_on_formula=1,
                    operation_time_formula="fg_d1_mm *",
                    batch_size_based_on_formula=1,
                    batch_size_formula="fg_d9_mm",
                    scrap_qty_formula="rm_d1_mm = 1",
                )
            ],
        )
        errors = self.errors(bt)
        self.assertEqual(len(errors), 5)
        self.assertTrue(errors[0].startswith("Row# 2 of FG Rules: fg_d2_mm = fg_d1_mm (it has a single ="))
        self.assertTrue(errors[1].startswith("RM Qty Formula: rm_d3_mm * qty (it uses rm_d3_mm"))

    def test_fg_rule_can_only_use_fg_names(self):
        bt = self.template(fg_restrictions=[rule_row(rule("d1_mm", numeric=1, formula="rm_d1_mm > 1"), 1)])
        self.assertEqual(len(self.errors(bt)), 1)

    def test_a_formula_that_is_off_is_not_checked(self):
        bt = self.template(
            operations=[
                frappe._dict(
                    operation="Cut",
                    idx=1,
                    time_based_on_formula=0,
                    operation_time_formula="a = b",
                    batch_size_based_on_formula=0,
                    batch_size_formula="",
                    scrap_qty_formula="",
                )
            ]
        )
        self.assertEqual(self.errors(bt), [])

    def test_validate_throws_with_each_error(self):
        bt = self.template(formula="qty = 1")
        with patch.object(frappe, "get_all", return_value=[]):
            with self.assertRaises(frappe.ValidationError):
                validate_template_formulas(bt)
