# Copyright (c) 2013, Rohit Industries Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import cint, flt, nowdate
from pypika.terms import Case
from ....utils.item_attribute_utils import attribute_filters, get_item_sort_keys, chunks, get_attribute_map
from ....utils.report_utils import blank_zeros
from ....utils.priority_utils import get_draft_qty, get_priority_settings, get_report_levels
from ....utils.stock_utils import get_quantities_for_items, get_reorder_plan
from ....utils.warehouse_utils import RAW_MATERIAL, READY, get_listed_warehouses, get_stock_bucket

TEXT = ["Is RM", "Brand", "{bm} Quality", "Special Treatment", "Tool Type"]
NUMERIC = ["d1_mm", "w1_mm", "l1_mm"]
# filter: attribute
ATTRIBUTE_FILTERS = {"rm": "Is RM", "bm": "Base Material", "brand": "Brand", "quality": "{bm} Quality",
    "spl": "Special Treatment", "tt": "Tool Type"}
# The warehouses that get a column: the listed Raw Material and ready (Finished, Dead) ones
COLUMN_BUCKETS = (RAW_MATERIAL, READY)

def execute(filters=None):
    if not filters:
        filters = {}

    warehouses = get_column_warehouses()
    columns = get_columns(warehouses)
    data = get_items(filters, warehouses)

    return columns, data

def get_column_warehouses():
    """The listed Raw Material and ready warehouses by listing serial. A new warehouse gets a column."""
    return [wh for wh in get_listed_warehouses() if get_stock_bucket(wh.warehouse_type) in COLUMN_BUCKETS]


def get_columns(warehouses):
    return [
            "Item:Link/Item:130",
            ###Below are attribute fields
            "RM::30", "Brand::60", "Qual::80", "SPL::50", "TT::120",
            "D1:Float:50", "W1:Float:50", "L1:Float:50",
            ###Above are Attribute fields
            "Make or Buy::150", "Make Pri:Int:40", "Push::150", "Push Pri:Int:40", "Order Qty:Float:70",
            "Lead Time:Int:50", "Total:Float:50",
            "RO:Float:40", "SO:Float:40", "PO:Float:40",
            "PL:Float:40", "IND:Float:50", "PRD:Float:50",
            "Description::300",
    ] + ["{}:Float:50".format(wh.rig_short_code) for wh in warehouses]

def get_items(filters, warehouses):
    """
    The purchase items of the filters that have Bins, with their stock and reorder status. The
    attributes come from get_attribute_map and the stock from grouped Bin queries (#187), in place
    of 10 self-joins. Make or Buy and Order Qty count the open orders, Push does not (priority_utils.get_report_levels).
    """
    bm = filters.get("bm")
    if not bm:
        frappe.throw("Select a Base Material", title="Base Material Needed")
    text = [att.format(bm=bm) for att in TEXT]
    items = get_item_rows(filters, bm)
    names = [it.name for it in items]
    stock = get_stock(names, warehouses)
    qty_by_item = get_quantities_for_items(items)
    att_map = get_attribute_map(names, text + NUMERIC)
    draft_qty = get_draft_qty(names)
    settings = get_priority_settings()
    sort_keys = get_item_sort_keys(names)
    items.sort(key=lambda it: sort_keys[it.name])
    actual_data = []
    for it in items:
        qty = stock.get(it.name, {})
        values = att_map.get(it.name, {})
        qd = qty_by_item[it.name]
        actual = [flt(qty.get(column_key(index))) for index in range(len(warehouses))]

        plan = get_reorder_plan(qd)
        # Purchase items: Raw Material stock is ready stock, the same rule as Items For Production
        levels = get_report_levels(qd, is_rm=True, draft_qty=draft_qty.get(it.name), settings=settings)
        actual_data.append(blank_zeros(
            [it.name] + [values.get(att) or "-" for att in text]
            + [flt(values[att], 3) if values.get(att) is not None else None for att in NUMERIC]
            + [levels.make, levels.make_priority, levels.push, levels.push_priority, plan.order_qty, it.lead_time_days,
                plan.position + qd.on_so, qd.re_order_level, qd.on_so, qd.on_po, qd.planned_qty,
                qd.on_indent, qd.reserved_for_prd, it.description] + actual
        ))

    return actual_data


def get_item_rows(filters, bm):
    """The enabled purchase items that are not templates or end of life, have Bins and the filters."""
    it = frappe.qb.DocType("Item")
    bn = frappe.qb.DocType("Bin")
    query = (
        frappe.qb.from_(it)
        .select(it.name, it.lead_time_days, it.description)
        .where((it.is_purchase_item == 1) & (it.has_variants == 0) & (it.disabled == 0))
        .where(IfNull(it.end_of_life, "2099-12-31") > nowdate())
        .where(it.name.isin(frappe.qb.from_(bn).select(bn.item_code)))
        .where(attribute_filters(it.name, {ATTRIBUTE_FILTERS[key].format(bm=bm): filters.get(key)
            for key in ATTRIBUTE_FILTERS}))
        .orderby(it.name)
    )
    if cint(filters.get("show_in_website")) == 1:
        query = query.where(it.pl_item == 1)
    if filters.get("item"):
        query = query.where(it.name == filters["item"])
    if filters.get("variant_of"):
        query = query.where(it.variant_of == filters["variant_of"])
    return query.run(as_dict=1)


def column_key(index):
    return "wh{}".format(index)


def get_stock(items, warehouses):
    """{item: {column: qty}} of the actual qty of each warehouse of `warehouses`"""
    bn = frappe.qb.DocType("Bin")
    actual = [Sum(Case().when(bn.warehouse == wh.name, bn.actual_qty).else_(0)).as_(column_key(index))
        for index, wh in enumerate(warehouses)]
    stock = {}
    for chunk in chunks(items):
        rows = frappe.qb.from_(bn).select(bn.item_code, *actual).where(bn.item_code.isin(chunk)) \
            .groupby(bn.item_code).run(as_dict=1)
        stock.update({row.item_code: row for row in rows})
    return stock
