# Copyright (c) 2013, Rohit Industries Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe.query_builder.functions import IfNull
from frappe.utils import cint, flt, nowdate
from ....utils.item_attribute_utils import attribute_filters, get_attribute_map, get_item_sort_keys
from ....utils.report_utils import blank_zeros
from ....utils.stock_utils import REORDER_SO, get_quantities_for_items, get_reorder_plan, get_stock_position, \
    get_wh_wise_qty_for_items
from ....utils.warehouse_utils import get_listed_warehouses

TEXT_COLUMNS = [
    ("is_rm", "Is RM"),
    ("brand", "Brand"),
    ("series", "Series"),
    ("spl", "Special Treatment"),
    ("tt", "Tool Type"),
]
NUMERIC_COLUMNS = ["d1", "w1", "l1", "d2", "l2"]
NUMERIC_ATTS = ["d1_mm", "w1_mm", "l1_mm", "d2_mm", "l2_mm"]
ZN_ATT = "Number of Flutes Zn"


def execute(filters=None):
    wh_dict = [wh for wh in get_listed_warehouses() if not wh.rig_is_subcontracting_warehouse]
    columns = get_columns(wh_dict)
    data = get_items(filters, wh_dict)
    return columns, data


def get_columns(wh_dict):
    columns = [
        "Item:Link/Item:120",

        # Item Attribute fields
        "RM::30", "Brand::50", "Series::50", "Qual::50", "SPL::50", "TT::60",
        "D1:Float:40", "W1:Float:40", "L1:Float:50",
        "D2:Float:40", "L2:Float:40", "Zn:Float:40",
        # Item Attribute fields

        "CUT::120", "URG::120",
        "Total:Float:60",
        "RO:Int:40", "SO:Int:40", "PO:Int:40",
        "PL:Int:40", "PRD_RES:Int:40"
    ]

    for wh in wh_dict:
        if wh.rig_listing_serial < 10:
            columns += [wh.rig_short_code + ":Float:50"]
    columns += ["Description::400"]
    for wh in wh_dict:
        if wh.rig_listing_serial >= 10:
            columns += [wh.rig_short_code + ":Float:50"]

    columns += ["JW:Int:30", "Pur:Int:30", "Sale:Int:30"]

    return columns


def get_items(filters, wh_dict):
    """
    Returns the rows with the 1 Order for SO rows first. Without a Base Material it returns only those.
    """
    ordered, others = [], []
    bm = filters.get("bm")
    items = get_item_list(filters)
    names = [d.name for d in items]
    attributes = [att for _, att in TEXT_COLUMNS] + [ZN_ATT] + NUMERIC_ATTS
    # Without the filter, the Quality attribute comes from the Base Material of each item
    attributes = attributes + ["%s Quality" % bm] if bm else None
    att_map = get_attribute_map(names, attributes)
    # No made_to_order in the rows: a made to order item shows its Bin quantities too
    qty_by_item = get_quantities_for_items(items)
    qty_dicts = get_wh_wise_qty_for_items(names, non_zero=True)
    sort_keys = get_item_sort_keys(names)
    items.sort(key=lambda d: sort_keys[d.name])
    for d in items:
        values = att_map.get(d.name, {})
        quality = "%s Quality" % (bm or values.get("Base Material"))
        for column, attribute in TEXT_COLUMNS + [("qual", quality)]:
            d[column] = values[attribute] if values.get(attribute) is not None else "-"
        for column, attribute in zip(NUMERIC_COLUMNS, NUMERIC_ATTS):
            value = values.get(attribute)
            d[column] = None if value is None else round(flt(value), 3)
        zn = values.get(ZN_ATT)
        d.zn = None if zn is None else cint(zn)
        qd = qty_by_item[d.name]
        d.rol = qd.re_order_level or None
        d.update({"on_so":0, "on_po":0, "plan":0, "prd":0, "total": 0})
        for q in qty_dicts.get(d.name, []):
            if q.subcon == 1:
                d["on_po"] += flt(q.actual)
            else:
                d["on_po"] += flt(q.on_po)
                d["on_so"] += flt(q.on_so)
                d["prd"] += flt(q.prd)
                d["plan"] += flt(q.plan)
                d[q.scode] = flt(q.actual)
        set_urgency(d, qd)
        d["total"] = get_stock_position(qd)
        row = [d.name, d.is_rm, d.brand, d.series, d.qual, d.spl, d.tt, d.d1, d.w1, d.l1, d.d2, d.l2, d.zn,
            d.cut_urg, d.prd_urg, d.total if d.get("total", 0) > 0 else None,
            d.rol if flt(d.get("rol", 0)) > 0 else None,
            d.on_so if flt(d.get("on_so", 0)) > 0 else None, d.on_po if flt(d.get("on_po", 0)) > 0 else None,
            d.plan if flt(d.get("plan", 0)) > 0 else None, d.prd if flt(d.get("prd", 0)) > 0 else None]
        for wh in wh_dict:
            if wh.rig_listing_serial < 10:
                row += [d.get(wh.rig_short_code, 0) if d.get(wh.rig_short_code, 0) > 0 else None]
        row += [d.description]
        for wh in wh_dict:
            if wh.rig_listing_serial >= 10:
                row += [d.get(wh.rig_short_code, 0) if d.get(wh.rig_short_code, 0) > 0 else None]
        row += [d.jw if d.jw > 0 else None, d.pur if d.pur > 0 else None, d.sale if d.sale > 0 else None]
        (ordered if d.cut_urg.startswith(REORDER_SO) else others).append(blank_zeros(row))
    return ordered + others if bm else ordered


def get_item_list(filters):
    """
    Returns the Items that are not End of Life and match the filters
    """
    it = frappe.qb.DocType("Item")
    query = (
        frappe.qb.from_(it)
        .select(
            it.name,
            it.description,
            it.is_job_work.as_("jw"),
            it.is_purchase_item.as_("pur"),
            it.is_sales_item.as_("sale"),
            it.valuation_rate,
            it.lead_time_days,
        )
        .where(IfNull(it.end_of_life, "2099-12-31") > nowdate())
        .where(attribute_filters(it.name, get_attribute_values(filters)))
    )
    if not filters.get("bm"):
        # Only an item with an open Sales Order qty can be 1 Order for SO. These are few
        on_order = frappe.get_all("Bin", filters={"reserved_qty": (">", 0)}, pluck="item_code")
        if not on_order:
            return []
        query = query.where(it.name.isin(list(set(on_order))))
    if filters.get("show_in_website") == 1:
        query = query.where(it.pl_item == 1)
    if filters.get("item"):
        query = query.where(it.name == filters["item"])
    if filters.get("variant_of"):
        query = query.where(it.variant_of == filters["variant_of"])
    return query.run(as_dict=True)


def set_urgency(itd, qd):
    """
    Sets cut_urg (start a Process Sheet) and prd_urg (finish the WIP) of the item row from its
    quantities (get_quantities_for_items)
    """
    plan = get_reorder_plan(qd)
    is_rm = itd.is_rm == "Yes"
    # A Raw Material item counts Raw Material warehouses as finished stock, other items as WIP
    ready = ("finished_qty", "dead_qty") + (("raw_material_qty",) if is_rm else ())
    wip_qty = flt(qd.wip_qty) + (0 if is_rm else flt(qd.raw_material_qty))
    finish = get_reorder_plan(qd, fields=ready)
    if flt(qd.dead_qty) > 0:
        # No Process Sheet can be made for an item with Dead Stock
        itd.cut_urg = itd.prd_urg = "Dead Stock"
        return
    itd.cut_urg = get_urgency_text(plan.status, plan.order_qty)
    itd.prd_urg = get_urgency_text(finish.status, min(finish.order_qty, wip_qty))


def get_urgency_text(status, qty):
    return "%s Qty= %s" % (status, int(qty)) if qty >= 1 else status


def get_attribute_values(filters):
    """
    Returns {attribute: value} for the attribute filters
    """
    return {
        "Is RM": filters.get("rm"),
        "Base Material": filters.get("bm"),
        "Series": filters.get("series"),
        "%s Quality" % filters.get("bm"): filters.get("quality") if filters.get("bm") else None,
        "Special Treatment": filters.get("spl"),
        "Tool Type": filters.get("tt"),
    }
