from types import SimpleNamespace

import frappe
from frappe.tests.utils import FrappeTestCase
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.rigpl_erpnext.validations import pick_list, sales_invoice
from rigpl_erpnext.tests.test_check_update_bin_values import insert_stock_item
from rigpl_erpnext.tests.test_sales_utils import insert_warehouse, row
from rigpl_erpnext.utils.delivery_rules import get_default_delivery_rule, get_delivery_errors, validate_delivery_rules
from rigpl_erpnext.utils.sales_utils import validate_delivery_warehouses, validate_made_to_order_items

RM_ITEM = "_Test RIGPL Delivery RM Item"
BAR_ITEM = "_Test RIGPL Delivery Bar Item"
MTO_ITEM = "_Test RIGPL Delivery MTO Item"
OTHER_ITEM = "_Test RIGPL Delivery Other Item"
FINISHED_WH = "_Test RIGPL Delivery FS WH"
DEAD_WH = "_Test RIGPL Delivery Dead WH"
WIP_WH = "_Test RIGPL Delivery WIP WH"
RM_WH = "_Test RIGPL Delivery RM WH"
FG_WH = "_Test RIGPL Delivery FG WH"


def insert_attribute(item, attribute, value):
    frappe.get_doc(doctype="Item Variant Attribute", name=frappe.generate_hash(length=10), parent=item,
        parenttype="Item", parentfield="attributes", attribute=attribute, attribute_value=value).db_insert()


def insert_rule(warehouse, attribute, values, rule_no=1, **extra):
    frappe.get_doc(doctype="Item Variant Restrictions", name=frappe.generate_hash(length=10), parent=warehouse,
        parenttype="Warehouse", parentfield="rig_delivery_rules", attribute=attribute, allowed_values=values,
        item_number=rule_no, **extra).db_insert()


def set_rule(warehouse, rule, made_to_order=0):
    frappe.db.set_value("Warehouse", warehouse, {"rig_delivery_rule": rule, "rig_deliver_made_to_order_items": made_to_order},
        update_modified=False)


def rows_of(*pairs):
    return [row(idx=idx, item_code=item, warehouse=warehouse) for idx, (item, warehouse) in enumerate(pairs, 1)]


class TestDeliveryRules(FrappeTestCase):
    def setUp(self):
        for item in (RM_ITEM, BAR_ITEM, MTO_ITEM, OTHER_ITEM):
            insert_stock_item(item)
        frappe.db.set_value("Item", MTO_ITEM, "made_to_order", 1, update_modified=False)
        insert_attribute(RM_ITEM, "Is RM", "Yes")
        insert_attribute(BAR_ITEM, "Base Material", "Carbide")
        insert_attribute(BAR_ITEM, "Tool Type", "Round Tool Bits")
        insert_attribute(OTHER_ITEM, "Base Material", "HSS")
        insert_attribute(OTHER_ITEM, "Tool Type", "Round Tool Bits")
        insert_warehouse(FINISHED_WH, "Finished Stock")
        insert_warehouse(DEAD_WH, "Dead Stock")
        insert_warehouse(WIP_WH, "Work In Progress")
        insert_warehouse(RM_WH, "Raw Material")
        insert_warehouse(FG_WH, "Raw Material")
        set_rule(RM_WH, "Item Rule")
        insert_rule(RM_WH, "Is RM", "Yes")
        set_rule(FG_WH, "Item Rule", made_to_order=1)
        insert_rule(FG_WH, "Base Material", "Carbide")
        insert_rule(FG_WH, "Tool Type", "Round Tool Bits")

    def tearDown(self):
        frappe.db.rollback()

    def errors(self, *pairs):
        return get_delivery_errors(rows_of(*pairs))

    def test_default_rule_by_type(self):
        self.assertEqual(get_default_delivery_rule("Finished Stock"), "Always")
        self.assertEqual(get_default_delivery_rule("Dead Stock"), "Always")
        self.assertEqual(get_default_delivery_rule("Work In Progress"), "Never")
        self.assertEqual(get_default_delivery_rule(None), "Never")

    def test_blank_rule_keeps_finished_and_dead_stock_open(self):
        self.assertEqual(self.errors((OTHER_ITEM, FINISHED_WH), (OTHER_ITEM, DEAD_WH)), {})

    def test_never_refuses(self):
        self.assertEqual(list(self.errors((OTHER_ITEM, WIP_WH))), [1])
        set_rule(FINISHED_WH, "Never")
        self.assertIn("does not allow", self.errors((OTHER_ITEM, FINISHED_WH))[1])

    def test_always_on_other_type(self):
        set_rule(WIP_WH, "Always")
        self.assertEqual(self.errors((OTHER_ITEM, WIP_WH)), {})

    def test_item_rule_attribute_match_and_miss(self):
        self.assertEqual(self.errors((RM_ITEM, RM_WH)), {})
        self.assertEqual(list(self.errors((BAR_ITEM, RM_WH))), [1])

    def test_same_attribute_rows_are_or_and_other_attributes_are_and(self):
        # HSS bar fails the Carbide AND rule; HSS as another value of the same attribute passes
        self.assertEqual(list(self.errors((OTHER_ITEM, FG_WH))), [1])
        insert_rule(FG_WH, "Base Material", "HSS")
        self.assertEqual(self.errors((OTHER_ITEM, FG_WH), (BAR_ITEM, FG_WH)), {})

    def test_different_rule_numbers_are_or(self):
        insert_rule(RM_WH, "Base Material", "Carbide", rule_no=2)
        self.assertEqual(self.errors((RM_ITEM, RM_WH), (BAR_ITEM, RM_WH)), {})
        self.assertEqual(list(self.errors((OTHER_ITEM, RM_WH))), [1])

    def test_blank_rule_number_is_rule_1(self):
        frappe.db.sql("update `tabItem Variant Restrictions` set item_number = 0 where parent = %s", RM_WH)
        self.assertEqual(self.errors((RM_ITEM, RM_WH)), {})

    def test_made_to_order_item_passes_the_tick_only(self):
        self.assertEqual(self.errors((MTO_ITEM, FG_WH)), {})
        self.assertEqual(list(self.errors((MTO_ITEM, RM_WH))), [1])
        set_rule(FG_WH, "Item Rule", made_to_order=0)
        self.assertEqual(list(self.errors((MTO_ITEM, FG_WH))), [1])

    def test_disabled_and_group_warehouse_are_refused(self):
        frappe.db.set_value("Warehouse", FINISHED_WH, "disabled", 1, update_modified=False)
        self.assertIn("Disabled", self.errors((OTHER_ITEM, FINISHED_WH))[1])
        frappe.db.set_value("Warehouse", DEAD_WH, "is_group", 1, update_modified=False)
        self.assertIn("not a Warehouse", self.errors((OTHER_ITEM, DEAD_WH))[1])
        self.assertIn("not a Warehouse", self.errors((OTHER_ITEM, "_Test RIGPL Missing WH"))[1])

    def test_errors_are_keyed_by_row(self):
        errors = self.errors((RM_ITEM, RM_WH), (BAR_ITEM, RM_WH), (OTHER_ITEM, FINISHED_WH), (OTHER_ITEM, WIP_WH))
        self.assertEqual(sorted(errors), [2, 4])

    def test_queries_do_not_depend_on_rows(self):
        get_delivery_errors(rows_of((BAR_ITEM, RM_WH)))
        one = rows_of((BAR_ITEM, RM_WH))
        many = rows_of((BAR_ITEM, RM_WH), (RM_ITEM, RM_WH), (OTHER_ITEM, FG_WH), (MTO_ITEM, FG_WH),
            (RM_ITEM, FINISHED_WH), (BAR_ITEM, DEAD_WH))
        for rows in (one, many):
            # Warehouses, rule rows, attributes and made to order Items
            with assert_max_queries(4, test_case=self):
                get_delivery_errors(rows)
        with assert_max_queries(1, test_case=self):
            get_delivery_errors(rows_of((OTHER_ITEM, FINISHED_WH), (BAR_ITEM, DEAD_WH)))


class TestDeliveryDocuments(FrappeTestCase):
    def setUp(self):
        insert_stock_item(OTHER_ITEM)
        insert_warehouse(FINISHED_WH, "Finished Stock")
        insert_warehouse(WIP_WH, "Work In Progress")

    def tearDown(self):
        frappe.db.rollback()

    def doc(self, doctype, warehouse, **values):
        items = rows_of((OTHER_ITEM, warehouse))
        return SimpleNamespace(doctype=doctype, name="_Test RIGPL Delivery Doc", items=items, locations=items, **values)

    def test_bypass_skips_the_rule_on_a_delivery_note(self):
        doc = self.doc("Delivery Note", WIP_WH, bypass_made_to_order_check=0, so_detail=None)
        self.assertRaises(frappe.ValidationError, validate_made_to_order_items, doc)
        doc.bypass_made_to_order_check = 1
        validate_made_to_order_items(doc)

    def test_stock_sales_invoice_is_checked(self):
        doc = self.doc("Sales Invoice", WIP_WH, update_stock=1, _action="submit")
        self.assertRaises(frappe.ValidationError, sales_invoice.check_delivery_warehouses, doc)
        sales_invoice.check_delivery_warehouses(self.doc("Sales Invoice", FINISHED_WH, update_stock=1,
            _action="submit"))

    def test_sales_invoice_without_update_stock_or_submit_is_not_checked(self):
        sales_invoice.check_delivery_warehouses(self.doc("Sales Invoice", WIP_WH, update_stock=0, _action="submit"))
        sales_invoice.check_delivery_warehouses(self.doc("Sales Invoice", WIP_WH, update_stock=1, _action="save"))

    def test_bypass_field_is_optional_on_other_documents(self):
        doc = self.doc("Sales Invoice", WIP_WH, update_stock=1)
        self.assertRaises(frappe.ValidationError, validate_delivery_warehouses, doc, doc.items)

    def test_pick_list_for_delivery_is_checked(self):
        doc = self.doc("Pick List", WIP_WH, purpose="Delivery", _action="submit")
        self.assertRaises(frappe.ValidationError, pick_list.validate, doc, "validate")
        doc.purpose = "Material Transfer"
        pick_list.validate(doc, "validate")
        doc.purpose, doc._action = "Delivery", "save"
        pick_list.validate(doc, "validate")


class TestWarehouseRuleValidation(FrappeTestCase):
    def warehouse(self, rule="Item Rule", warehouse_type="Raw Material", made_to_order=0, rows=()):
        return SimpleNamespace(is_group=0, warehouse_type=warehouse_type, rig_delivery_rule=rule,
            rig_deliver_made_to_order_items=made_to_order, rig_delivery_rules=list(rows))

    def rule_row(self, **values):
        return frappe._dict(dict(idx=1, attribute="Is RM", allowed_values="Yes", item_number=1, is_numeric=0,
            value_source=None, rename_field=0), **values)

    def validate(self, doc):
        doc.get = lambda key: getattr(doc, key, None)
        validate_delivery_rules(doc)

    def test_blank_rule_is_set_from_the_type(self):
        doc = self.warehouse(rule=None, warehouse_type="Finished Stock")
        self.validate(doc)
        self.assertEqual(doc.rig_delivery_rule, "Always")
        doc = self.warehouse(rule=None, warehouse_type="Raw Material")
        self.validate(doc)
        self.assertEqual(doc.rig_delivery_rule, "Never")

    def test_group_warehouse_is_skipped(self):
        doc = self.warehouse(rule=None)
        doc.is_group = 1
        self.validate(doc)
        self.assertIsNone(doc.rig_delivery_rule)

    def test_item_rule_needs_a_row_or_the_tick(self):
        self.assertRaises(frappe.ValidationError, self.validate, self.warehouse())
        self.validate(self.warehouse(made_to_order=1))
        self.validate(self.warehouse(rows=[self.rule_row()]))

    def test_rows_only_for_item_rule(self):
        self.assertRaises(frappe.ValidationError, self.validate, self.warehouse(rule="Always",
            rows=[self.rule_row()]))
        self.assertRaises(frappe.ValidationError, self.validate, self.warehouse(rule="Never", made_to_order=1))

    def test_bad_rows_are_refused(self):
        for bad in ({"is_numeric": 1}, {"value_source": "Same as FG"}, {"rename_field": 1}, {"allowed_values": " "}):
            self.assertRaises(frappe.ValidationError, self.validate, self.warehouse(rows=[self.rule_row(**bad)]))

    def test_blank_rule_number_becomes_1(self):
        rule_row = self.rule_row(item_number=0)
        self.validate(self.warehouse(rows=[rule_row]))
        self.assertEqual(rule_row.item_number, 1)
