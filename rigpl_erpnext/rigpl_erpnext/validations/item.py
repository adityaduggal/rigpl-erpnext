# -*- coding: utf-8 -*-
from __future__ import unicode_literals
from rigpl_erpnext.utils.item_utils import *
from datetime import date, datetime
from frappe.utils import cint, flt, getdate
from ...utils.lead_time_utils import get_item_lead_time
from ...utils.stock_utils import round_to_min_order_qty
from rohit_common.utils.rohit_common_utils import fn_check_digit, fn_next_string

def validate(doc, method):
    if doc.variant_of:
        template = frappe.get_doc("Item", doc.variant_of)
        if doc.lead_time_days == 0 and not doc.is_new():
            # Measured, or the lead time of the template (docs/user/reorder_level.md)
            ldt_dict = get_item_lead_time(doc.name)
            if ldt_dict:
                doc.lead_time_days = ldt_dict.lead_time
        if doc.get("__islocal") == 1:
            check_item_defaults(template, doc)
        else:
            check_and_copy_attributes_to_variant(template, doc, insert_type="frontend")

    validate_variants(doc)
    validate_attribute_numeric(doc)
    validate_reoder(doc)
    sync_roq_with_min_order_qty(doc)
    web_catalog(doc)
    description, long_desc = generate_description(doc)
    doc.description = description
    # v13 Item has no web_long_description field. on_update writes it to the Website Item.
    doc.flags.web_long_description = long_desc
    doc.item_name = long_desc
    doc.item_code = doc.name

    if getdate(doc.end_of_life) < datetime.strptime('2099-12-31', "%Y-%m-%d").date():
        doc.disabled = 1
        doc.pl_item = 0

    if doc.disabled == 1:
        if getdate(doc.end_of_life) > date.today():
            doc.end_of_life = date.today()

        doc.pl_item = 0

    validate_pl_item_rule(doc)

    if doc.variant_of is None:
        doc.item_name = doc.name
        doc.item_code = doc.name
        doc.description = doc.name


def sync_roq_with_min_order_qty(doc):
    """
    Keeps the Re Order Qty of each Re Order Level row a multiple of the Minimum Order Qty. An
    empty one starts from the Re Order Level (docs/user/reorder_level.md)
    """
    for row in doc.get("reorder_levels") or []:
        roq = flt(row.warehouse_reorder_qty) or flt(row.warehouse_reorder_level)
        row.warehouse_reorder_qty = round_to_min_order_qty(roq, doc.min_order_qty)


def validate_pl_item_rule(doc):
    """
    A variant can be a PL Item only if its template is one (#107), because the website
    publish rule uses pl_item. A disabled template turns off PL Item on its variants in
    on_update (item_sync.on_item_update), so that a template can be disabled in one save.
    """
    if doc.variant_of:
        if cint(doc.pl_item) and not cint(frappe.db.get_value("Item", doc.variant_of, "pl_item")):
            frappe.throw(
                f"Item {doc.name} cannot be a PL Item, because its template {doc.variant_of} "
                f"is not a PL Item. Set PL Item on the template first.",
                title="Template is not a PL Item",
            )
        return

    if not doc.has_variants or cint(doc.pl_item) or doc.is_new():
        return
    variants = frappe.get_all("Item", filters={"variant_of": doc.name, "pl_item": 1}, pluck="name")
    if not variants:
        return
    if cint(doc.disabled):
        doc.flags.variants_to_unlist = variants
        return
    shown = ", ".join(variants[:10]) + (f" and {len(variants) - 10} more" if len(variants) > 10 else "")
    frappe.throw(
        f"Template {doc.name} cannot stop being a PL Item, because {len(variants)} of its "
        f"variants are PL Items: {shown}. Turn off PL Item on these variants first.",
        title="Variants are PL Items",
    )


def autoname(doc,method):
    if doc.variant_of:
        (serial, code) = generate_item_code(doc,method)
        doc.name = code
        nxt_serial = fn_next_string(doc,serial[0][0])
        frappe.db.set_value("Item Attribute Value", serial[0][1], "serial", nxt_serial)

def generate_item_code(doc,method):
    """
    Returns ([[serial, Item Attribute Value name]], item code) for a variant: the abbr of each
    text attribute used in the item code (by row idx), the Tool Type serial and a check digit
    """
    if doc.variant_of:
        code = ""
        meta = {d.name: d for d in frappe.get_all("Item Attribute",
            filters={"name": ("in", list({d.attribute for d in doc.attributes}))},
            fields=["name", "numeric_values", "use_in_item_code"])}
        rows = [d for d in doc.attributes if meta.get(d.attribute)
            and meta[d.attribute].numeric_values != 1 and meta[d.attribute].use_in_item_code == 1]
        values = get_attribute_value_rows(rows)

        abbr = []
        serial = None
        for d in sorted(rows, key=lambda x: x.idx):
            iav = values.get((d.attribute, d.attribute_value))
            if not iav:
                frappe.throw("No Item Attribute Value {} for Attribute {}".format(d.attribute_value, d.attribute))
            abbr.append(iav.abbr)
            #Get serial from Tool Type (This is HARDCODED)
            #TODO: Put 1 custom field in Item Attribute checkbox "Use for Serial Number"
            #now also add a validation that you cannot use more than 1 attributes which
            #have use for serial no.
            if d.attribute == "Tool Type":
                serial = [[iav.serial, iav.name]]
        if not serial:
            frappe.throw("Tool Type is needed to make the Item Code")

        for a in abbr:
            if a != '""':
                code = code + a
        if len(serial[0][0]) > 2:
            code = code + serial[0][0]
        else:
            frappe.throw("Serial length is lower than 3 characters")
        chk_digit = fn_check_digit(code)
        code = code + str(chk_digit)
        return serial, code


def get_attribute_value_rows(rows):
    """
    Returns {(attribute, value): Item Attribute Value row with abbr, serial and name}
    """
    if not rows:
        return {}
    iav = frappe.qb.DocType("Item Attribute Value")
    found = (
        frappe.qb.from_(iav)
        .select(iav.parent, iav.attribute_value, iav.abbr, iav.serial, iav.name)
        .where(iav.parent.isin(list({d.attribute for d in rows})))
        .where(iav.attribute_value.isin(list({d.attribute_value for d in rows})))
        .orderby(iav.idx)
        .run(as_dict=True)
    )
    values = {}
    for row in found:
        values.setdefault((row.parent, row.attribute_value), row)
    return values
