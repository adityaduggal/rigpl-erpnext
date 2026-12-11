# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import frappe
from rigpl_erpnext.utils.delivery_rules import validate_delivery_rules


def validate(doc, method):
    if doc.rig_is_subcontracting_warehouse == 1:
        # Allow only 1 Subcontracting Warehouse in System
        other_subcontracting_warehouse = frappe.db.get_value("Warehouse", {"docstatus": 0,
            "rig_is_subcontracting_warehouse": 1, "name": ("!=", doc.name)})
        if other_subcontracting_warehouse:
            frappe.throw(("Warehouse {0} already allotted as Subcontracting Warehouse and only 1 Subcontracting "
                          "Warehouse is Allowed").format(other_subcontracting_warehouse))
    if doc.is_group == 0:
        if not doc.warehouse_type:
            frappe.throw("Type of Warehouse is Mandatory for {}".format(doc.name))
        other_serial = frappe.db.get_value("Warehouse", {"docstatus": 0, "is_group": 0, "name": ("!=", doc.name),
            "rig_listing_serial": doc.rig_listing_serial})
        if other_serial:
            frappe.throw(
                "Listing Serial: {} already Assigned to Warehouse {}".format(doc.rig_listing_serial, other_serial))

        if doc.rig_short_code:
            oth_short_code = frappe.db.get_value("Warehouse", {"docstatus": 0, "is_group": 0,
                "name": ("!=", doc.name), "rig_short_code": doc.rig_short_code})
            if oth_short_code:
                frappe.throw(
                    "Short Code: {} already Assigned to Warehouse {}".format(doc.rig_short_code, oth_short_code))
        else:
            frappe.throw("Short Code is Mandatory for {}".format(doc.name))
    validate_delivery_rules(doc)
