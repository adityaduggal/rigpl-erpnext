"""
Renames the Custom Fields of rigpl_erpnext to rig_<name> (#308) and drops the fields that nothing uses.

Frappe v13 runs the patches first, then the schema sync and sync_customizations. So this patch runs
before custom/*.json creates any field. Frappe's rename_field cannot be used here: it needs the new
field in the meta. The patch renames the column in place (no data copy), then the Custom Field row,
then every reference. It runs on dev, on prod and twice: a step runs only when its old name exists
and its new name does not.

A later doctype adds an entry to RENAMES (and DROPS with a check) and a new suffix in patches.txt.
"""

import json
import re

import frappe
from frappe.model.utils.rename_field import (
    update_property_setters, update_reports, update_user_settings, update_users_report_view_settings)

RENAMES = {
    "Warehouse": {
        "is_subcontracting_warehouse": "rig_is_subcontracting_warehouse",
        "listing_serial": "rig_listing_serial",
        "short_code": "rig_short_code",
        "valuation_rule": "rig_valuation_rule",
        "valuation_rule_value": "rig_valuation_rule_value",
        "delivery_sb": "rig_delivery_sb",
        "delivery_rule": "rig_delivery_rule",
        "deliver_made_to_order_items": "rig_deliver_made_to_order_items",
        "delivery_rules": "rig_delivery_rules",
    },
}

DROPS = {"Warehouse": ["type_of_warehouse"]}

# The only difference that a drop accepts: Warehouse Type "Subcontracting" with the old value "Consumable".
KNOWN_TYPE_DIFFERENCE = ("Subcontracting", "Consumable")


def execute():
    for doctype, fields in RENAMES.items():
        for old, new in fields.items():
            rename_custom_field(doctype, old, new)
    for doctype, fields in DROPS.items():
        for fieldname in fields:
            drop_custom_field(doctype, fieldname)
    for doctype in set(RENAMES) | set(DROPS):
        frappe.clear_cache(doctype=doctype)


def has_column(doctype, fieldname):
    return bool(frappe.db.sql("SHOW COLUMNS FROM `tab{}` WHERE Field = %s".format(doctype), fieldname))


def get_column_definition(doctype, fieldname):
    """The type, null and default of a column, so that CHANGE keeps them. MariaDB 10.3 has no RENAME COLUMN."""
    col = frappe.db.sql("SHOW COLUMNS FROM `tab{}` WHERE Field = %s".format(doctype), fieldname, as_dict=1)[0]
    definition = col.Type
    if col.Null == "NO":
        definition += " NOT NULL"
    if col.Default is not None:
        definition += " DEFAULT {}".format(frappe.db.escape(col.Default))
    elif col.Null == "YES":
        definition += " DEFAULT NULL"
    return definition


def rename_custom_field(doctype, old, new):
    if has_column(doctype, old) and not has_column(doctype, new):
        frappe.db.sql_ddl("ALTER TABLE `tab{0}` CHANGE `{1}` `{2}` {3}".format(
            doctype, old, new, get_column_definition(doctype, old)))
    old_name, new_name = "{}-{}".format(doctype, old), "{}-{}".format(doctype, new)
    if frappe.db.exists("Custom Field", old_name) and not frappe.db.exists("Custom Field", new_name):
        frappe.db.sql(
            "UPDATE `tabCustom Field` SET name = %s, fieldname = %s WHERE name = %s", (new_name, new, old_name))
    if has_column(doctype, new) or frappe.db.exists("Custom Field", new_name):
        rename_references(doctype, old, new)


def rename_references(doctype, old, new):
    # insert_after of the other Custom Fields and the Property Setters
    update_property_setters(doctype, old, new)
    word = re.compile(r"\b{}\b".format(re.escape(old)))
    for column in ("depends_on", "mandatory_depends_on", "read_only_depends_on"):
        for name, value in frappe.db.sql(
                "SELECT name, `{0}` FROM `tabCustom Field` WHERE dt = %s AND `{0}` LIKE %s".format(column),
                (doctype, "%{}%".format(old))):
            frappe.db.set_value("Custom Field", name, column, word.sub(new, value), update_modified=False)
    # table field: the child rows keep the field name in parentfield
    frappe.db.sql(
        "UPDATE `tabItem Variant Restrictions` SET parentfield = %s WHERE parenttype = %s AND parentfield = %s",
        (new, doctype, old))
    update_reports(doctype, old, new)
    update_users_report_view_settings(doctype, old, new)
    update_user_settings(doctype, old, new)


def get_unexpected_differences(doctype, fieldname):
    """Rows where the old field differs from warehouse_type, except the one known difference."""
    return frappe.db.sql(
        """SELECT name, warehouse_type, `{0}` FROM `tab{1}`
        WHERE IFNULL(`{0}`, '') != IFNULL(warehouse_type, '')
        AND NOT (IFNULL(warehouse_type, '') = %s AND IFNULL(`{0}`, '') = %s)""".format(fieldname, doctype),
        KNOWN_TYPE_DIFFERENCE)


def check_type_of_warehouse(doctype, fieldname):
    """type_of_warehouse equals warehouse_type in every row, except the known one. Log that one."""
    unexpected = get_unexpected_differences(doctype, fieldname)
    if unexpected:
        frappe.throw("{}.{} differs from warehouse_type in {}. Nothing is dropped.".format(
            doctype, fieldname, unexpected))
    for row in frappe.db.sql(
            "SELECT name, warehouse_type, `{0}` FROM `tab{1}` WHERE warehouse_type = %s AND `{0}` = %s".format(
                fieldname, doctype), KNOWN_TYPE_DIFFERENCE):
        print("Dropping {}.{}: {} has warehouse_type {} and value {}".format(doctype, fieldname, *row))


# A drop never runs without its check.
DROP_CHECKS = {("Warehouse", "type_of_warehouse"): check_type_of_warehouse}


def drop_custom_field(doctype, fieldname):
    if not has_column(doctype, fieldname) and not frappe.db.exists("Custom Field", "{}-{}".format(doctype, fieldname)):
        return
    check = DROP_CHECKS.get((doctype, fieldname))
    if not check:
        frappe.throw("No drop check for {}.{}".format(doctype, fieldname))
    if has_column(doctype, fieldname):
        check(doctype, fieldname)
    frappe.delete_doc("Custom Field", "{}-{}".format(doctype, fieldname), ignore_missing=True, force=True)
    if has_column(doctype, fieldname):
        frappe.db.sql_ddl("ALTER TABLE `tab{}` DROP COLUMN `{}`".format(doctype, fieldname))
    remove_from_user_settings(doctype, fieldname)


def remove_from_user_settings(doctype, fieldname):
    """A saved list view that still asks for a dropped column fails to load."""
    for user, data in frappe.db.sql(
            "SELECT user, data FROM `__UserSettings` WHERE doctype = %s AND data LIKE %s",
            (doctype, "%{}%".format(fieldname))):
        settings = json.loads(data)
        for key in ("fields", "filters"):
            settings[key] = [item for item in settings.get(key) or [] if fieldname not in json.dumps(item)]
        if fieldname in (settings.get("sort_by") or ""):
            settings.pop("sort_by")
            settings.pop("sort_order", None)
        frappe.db.sql(
            "UPDATE `__UserSettings` SET data = %s WHERE user = %s AND doctype = %s",
            (json.dumps(settings), user, doctype))
