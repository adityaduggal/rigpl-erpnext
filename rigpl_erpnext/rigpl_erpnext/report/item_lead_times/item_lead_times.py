# Copyright (c) 2013, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
Lead times of items with the steps of the calculation (docs/user/reorder_level.md)
"""

from __future__ import unicode_literals
import frappe
from frappe.query_builder.functions import IfNull
from frappe.utils import flt, nowdate
from pypika.terms import Case
from ....utils.item_attribute_utils import attribute_filters, get_item_sort_keys, get_attribute_map
from ....utils.lead_time_utils import get_items_lead_time, get_so_to_dn_days
from ....utils.report_utils import blank_zeros


def execute(filters=None):
    if not filters:
        filters = {}
    columns = get_columns(filters)
    data = get_data(filters)
    return columns, data


def get_columns(filters):
    if filters.get("detail") == 1:
        return [
            "Item:Link/Item:130", "Based On::110",
            {"label": "Purchase Order", "fieldname": "po", "fieldtype": "Link", "options": "Purchase Order",
                "width": 120},
            "Share %:Int:70", "Start Date:Date:90", "End Date:Date:90", "Days:Int:60", "Qty:Float:80",
        ]
    return [
        "Item:Link/Item:130", "ROL:Int:60", "Based On::110", "Window Months:Int:70", "Lots:Int:50",
        "Flow Days:Float:70", "Gap Days:Float:70", "P50 Days:Int:70", "P90 Days:Int:70",
        "Template Min:Int:80", "Template Prior:Float:80", "Template Max:Float:80",
        "Current Lead Time:Int:80", "Calculated Lead Time:Int:80", "Lead Time Diff:Int:80",
        "Source::180", "SO to DN P90 Days:Int:80", "Late Delivery %:Percent:80",
        "BM::60", "Brand::60", "Quality::60", "TT::130", "SPL::50",
        "D1 MM:Float:50", "W1 MM:Float:50", "L1 MM:Float:60",
        "D2 MM:Float:50", "L2 MM:Float:60",
        "Description::450", "Template:Link/Item:150"
    ]


TEXT = ["Base Material", "Brand", "{bm} Quality", "Tool Type", "Special Treatment"]
NUMERIC = ["d1_mm", "w1_mm", "l1_mm", "d2_mm", "l2_mm"]
# filter: attribute
ATTRIBUTE_FILTERS = {"rm": "Is RM", "bm": "Base Material", "brand": "Brand", "quality": "{bm} Quality",
    "tt": "Tool Type"}


def get_data(filters):
    if filters.get("detail") == 1:
        if not filters.get("item"):
            frappe.throw("Please Select Item Code to Get Transaction Wise Details", title="Item Needed")
        return get_detail(filters)
    return get_summary(filters)


def get_detail(filters):
    """
    Manufactured items: the dates when the first and the last counted operation reached each 10%
    of their qty and the days between them. Purchased items: each Purchase Order line.
    """
    item = filters.get("item")
    ldt = get_items_lead_time([item], to_date=filters.get("to_date"), with_detail=True).get(item)
    if not ldt:
        return []
    data = []
    for row in ldt.rows:
        data.append(blank_zeros([item, ldt.based_on, row.get("po"), row.get("share"), row.start_date,
            row.end_date, row.days, row.get("qty")]))
    return data


def get_summary(filters):
    """
    The items of the filters with their lead times. The attributes come from get_attribute_map
    (#131, #187), in place of 13 self-joins, and the lead times from get_items_lead_time.
    """
    bm = filters.get("bm") or ""
    text = [att.format(bm=bm) for att in TEXT]
    items = get_item_rows(filters, bm)
    names = [itm.name for itm in items]
    att_map = get_attribute_map(names, text + NUMERIC)
    sort_keys = get_item_sort_keys(names)
    items.sort(key=lambda itm: sort_keys[itm.name])
    lead_times = get_items_lead_time(names, to_date=filters.get("to_date"))
    # Delivery Notes show the stock-outs, for users who can read them
    so_to_dn = get_so_to_dn_days(names, filters.get("to_date")) \
        if frappe.has_permission("Delivery Note", "read") else {}
    data = []
    for itm in items:
        ldt = lead_times[itm.name]
        values = att_map.get(itm.name, {})
        lead = itm.lead_time_days or 0
        _qty, dn_p90, late = so_to_dn.get(itm.name, (0, None, None))
        data.append(blank_zeros([itm.name, itm.rol, ldt.based_on, ldt.window, ldt.lots,
            rounded(ldt.flow), rounded(ldt.gap), ldt.p50, ldt.p90, ldt.t_min, rounded(ldt.prior),
            rounded(ldt.t_max), lead, ldt.lead_time, ldt.lead_time - lead, ldt.source, dn_p90, late]
            + [values.get(att) or "-" for att in text]
            + [flt(values[att], 3) if values.get(att) is not None else None for att in NUMERIC]
            + [itm.description, itm.variant_of]))
    return data


def rounded(value):
    return None if value is None else round(flt(value), 1)


def get_item_rows(filters, bm):
    it = frappe.qb.DocType("Item")
    ro = frappe.qb.DocType("Item Reorder")
    rol = Case().when(ro.warehouse_reorder_level == 0, None).else_(ro.warehouse_reorder_level)
    query = (
        frappe.qb.from_(it)
        .left_join(ro).on(ro.parent == it.name)
        .select(it.name, rol.as_("rol"), it.lead_time_days, it.description, it.variant_of)
        .where(IfNull(it.end_of_life, "2099-12-31") > nowdate())
        .where(it.has_variants == 0)
        .where(attribute_filters(it.name, {ATTRIBUTE_FILTERS[key].format(bm=bm): filters.get(key)
            for key in ATTRIBUTE_FILTERS}))
        .orderby(it.name)
    )
    if filters.get("item"):
        query = query.where(it.name == filters["item"])
    if filters.get("template"):
        query = query.where(it.variant_of == filters["template"])
    return query.run(as_dict=1)
