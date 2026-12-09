# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""Which Warehouse a Delivery Note (and a stock Sales Invoice or Pick List) may ship from (#306).

Each Warehouse has a `rig_delivery_rule`: Always, Item Rule or Never. An Item Rule warehouse lists the
items that it may ship in `rig_delivery_rules` (Item Variant Restrictions, as in BOM Template RIGPL) and
can also ship made to order items. Guide: docs/user/warehouse_delivery_rules.md
"""

import frappe
from frappe.utils import cint

from .item_attribute_utils import chunks, get_attribute_map
from .other_utils import split_allowed_values
from .warehouse_utils import READY, get_stock_bucket

ALWAYS, ITEM_RULE, NEVER = "Always", "Item Rule", "Never"


def get_delivery_errors(rows, made_to_order=None):
    """{row.idx: why the row cannot ship from its warehouse}. Rows are items with item_code, warehouse, idx."""
    return DeliveryRules(rows, made_to_order).get_errors()


def get_default_delivery_rule(warehouse_type):
    """Warehouses of these types shipped before the rules existed, so a blank rule keeps them open."""
    return ALWAYS if get_stock_bucket(warehouse_type) == READY else NEVER


class DeliveryRules:
    """Batched: 1 query for the warehouses, and the rows, attributes and Items only when a rule needs them."""

    def __init__(self, rows, made_to_order=None):
        self.rows = rows
        # Set of the made to order item codes when the caller has it already
        self._made_to_order = made_to_order
        self.warehouses = get_warehouse_data([row.warehouse for row in rows])
        self._rule_groups = None
        self._attributes = None

    def get_errors(self):
        errors = {}
        for row in self.rows:
            error = self.get_error(row)
            if error:
                errors[row.idx] = error
        return errors

    def get_error(self, row):
        wh = self.warehouses.get(row.warehouse)
        link = frappe.get_desk_link("Warehouse", row.warehouse)
        if not wh or wh.is_group:
            return "{} is not a Warehouse that can hold stock".format(link)
        if not self.is_rule_passed(wh, row.item_code):
            return "{} does not allow the delivery of this Item".format(link)
        if wh.disabled == 1:
            return "{} is Disabled Warehouse".format(link)

    def is_rule_passed(self, wh, item_code):
        rule = wh.rig_delivery_rule or get_default_delivery_rule(wh.warehouse_type)
        if rule == ALWAYS:
            return True
        if rule != ITEM_RULE:
            return False
        if cint(wh.rig_deliver_made_to_order_items) and item_code in self.get_made_to_order():
            return True
        return any(self.is_group_matching(group, item_code) for group in self.get_rule_groups(wh.name))

    def is_group_matching(self, group, item_code):
        """A group is the rows of 1 Rule #. Rows of the same attribute are OR, different attributes are AND."""
        values = self.get_attributes().get(item_code, {})
        return all(values.get(attribute) in allowed for attribute, allowed in group.items())

    def get_made_to_order(self):
        if self._made_to_order is None:
            self._made_to_order = set(frappe.get_all("Item", pluck="name", filters={
                "name": ["in", [row.item_code for row in self.rows]], "made_to_order": 1}))
        return self._made_to_order

    def get_rule_groups(self, warehouse):
        """[{attribute: {allowed values}}] with 1 dict for each Rule # of the warehouse."""
        if self._rule_groups is None:
            self._rule_groups = self.load_rule_groups()
        return self._rule_groups.get(warehouse, [])

    def load_rule_groups(self):
        names = [name for name, wh in self.warehouses.items() if wh.rig_delivery_rule == ITEM_RULE]
        rows = frappe.get_all("Item Variant Restrictions", order_by="parent, item_number, idx",
            fields=["parent", "item_number", "attribute", "allowed_values"],
            filters={"parenttype": "Warehouse", "parentfield": "rig_delivery_rules", "parent": ["in", names or [""]]})
        by_rule = {}
        for rule_row in rows:
            group = by_rule.setdefault((rule_row.parent, rule_row.item_number or 1), {})
            group.setdefault(rule_row.attribute, set()).update(split_allowed_values(rule_row.allowed_values))
        groups = {}
        for (warehouse, _rule_no), group in by_rule.items():
            groups.setdefault(warehouse, []).append(group)
        return groups

    def get_attributes(self):
        if self._attributes is None:
            attributes = {attribute for groups in self._rule_groups.values() for group in groups
                for attribute in group}
            self._attributes = get_attribute_map({row.item_code for row in self.rows}, attributes)
        return self._attributes


def get_warehouse_data(warehouses):
    """{warehouse: Warehouse fields that the rules need}"""
    names = list(set(warehouses))
    found = {}
    for chunk in chunks(names):
        for wh in frappe.get_all("Warehouse", filters={"name": ["in", chunk]}, fields=[
                "name", "warehouse_type", "disabled", "is_group", "rig_delivery_rule", "rig_deliver_made_to_order_items"]):
            found[wh.name] = wh
    return found


def validate_delivery_rules(doc):
    """Warehouse validate: a rule row must be a plain text rule."""
    if doc.is_group == 1:
        return
    if not doc.rig_delivery_rule:
        doc.rig_delivery_rule = get_default_delivery_rule(doc.warehouse_type)
    rows = doc.get("rig_delivery_rules") or []
    if doc.rig_delivery_rule != ITEM_RULE:
        if rows or cint(doc.rig_deliver_made_to_order_items):
            frappe.throw("Delivery Rules and Deliver Made to Order Items are only for the Delivery Rule {}".format(
                ITEM_RULE))
        return
    if not rows and not cint(doc.rig_deliver_made_to_order_items):
        frappe.throw("Delivery Rule {} needs at least 1 Delivery Rules row or Deliver Made to Order Items".format(
            ITEM_RULE))
    for row in rows:
        validate_rule_row(row)


def validate_rule_row(row):
    if row.is_numeric == 1:
        frappe.throw("Row# {}: A numeric rule is not allowed in the Delivery Rules".format(row.idx))
    if row.value_source or row.rename_field == 1:
        frappe.throw("Row# {}: Value Source and Rename Field are only for BOM Template".format(row.idx))
    if not split_allowed_values(row.allowed_values):
        frappe.throw("Row# {}: Allowed Values is mandatory for the attribute {}".format(row.idx, row.attribute))
    if not row.item_number:
        row.item_number = 1
