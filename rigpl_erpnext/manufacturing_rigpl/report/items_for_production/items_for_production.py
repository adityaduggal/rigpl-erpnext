# Copyright (c) 2013, Rohit Industries Ltd. and contributors
# For license information, please see license.txt


import frappe
from frappe.query_builder.functions import IfNull
from frappe.utils import cint, flt, nowdate

from ....utils.item_attribute_utils import attribute_filters, get_attribute_map, get_item_sort_keys
from ....utils.priority_utils import (
    LAST_URGENT,
    LEVEL_NAMES,
    LEVEL_WIDTH,
    get_priority_settings,
    get_report_levels,
)
from ....utils.report_utils import blank_zeros, explainer_html
from ....utils.stock_utils import get_quantities_for_items, get_stock_position, get_wh_wise_qty_for_items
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


@frappe.whitelist()
def get_explainer():
    """
    Returns the explainer below the report (#330): the columns, and the settings that change them.
    The level limits and the ages are the live RIGPL Settings.
    """
    settings = get_priority_settings()
    limits = ", ".join("%s: below %g x ROL (priority %s-%s)" % (name, share, first, first + LEVEL_WIDTH - 1)
        for name, (first, share) in zip(LEVEL_NAMES, settings.limits))
    columns = [
        ("Make or Buy", "What to make or buy now. The position is the stock, the WIP, the submitted Process Sheets, "
            "the open Purchase Orders and the indents, less the open Sales Orders and the qty reserved for production. "
            "A Draft Process Sheet is not in PLAN and does not count. Below 0 the level is 1 Order for SO (an open "
            "Sales Order) or 1 For Production (another Process Sheet needs the item). Above 0 the level is set by the "
            "ROL: %s. Then 6 Plan, 7 OK (up to ROL + ROQ) and 8 Over Stocked. The qty is the qty to make or buy." % limits),
        ("Make Pri", "The priority number of the Make or Buy level. A low number is more urgent. 1-20 is a Sales "
            "Order, 21-40 is for production, 41-60 is below the ROL. A Sales Order older than %s days ranks "
            "inside 1-%s. A blank level has no priority." % (settings.age_days, settings.age_cap)),
        ("Push", "What to finish or chase. It uses only the ready stock (finished stock, and for a Raw Material item "
            "the Raw Material stock), without the WIP and the open orders. It shows only when the level is urgent "
            "(priority %s or lower) and there is open supply to finish: the WIP, the planned qty, the open "
            "Purchase Orders, the indents, and for other than Raw Material items the Raw Material stock. Its qty "
            "is not more than that supply." % LAST_URGENT),
        ("Push Pri", "The priority number of the Push level, in the same ranges as Make Pri."),
        ("Row color", "The row has the color of Make Pri: red 1-20, purple 21-40, yellow 41-60, deep to light. "
            "The Push cell has the color of Push Pri. With no color the level is 6 Plan or less urgent."),
        ("Total", "The stock position: the stock and the open orders, less the Sales Orders and the qty reserved for production."),
        ("RO, SO, PO, PL, PRD_RES", "The ROL, the open Sales Order qty, the open Purchase Order qty (and the "
            "stock at a subcontractor), the planned qty of the submitted Process Sheets, and the qty reserved for production."),
        ("Warehouse columns", "The actual qty in each listed warehouse, by its short code."),
        ("JW, Pur, Sale", "1 when the item is a job work, purchase or sales item."),
        ("Rows on load", "With no Base Material filter the report shows only the items whose open Sales Order qty is more "
            "than their supply: the stock, the WIP and the submitted Process Sheets, Purchase Orders and indents. "
            "These items need a Process Sheet or a Purchase Order now. A Draft is not supply. "
            "With a Base Material it shows all the items of that material, these items first."),
    ]
    managers = [
        ("Filters", "Base Material and Quality list all the items of that material. The other filters (Is RM, "
            "Series, Special Treatment, Tool Type, Item Code) narrow the list."),
        ("Level limits", "RIGPL Settings > Priority Settings > Priority Level Limits: the first priority and the "
            "share of the ROL of each level 2 to 5. Now: %s." % limits),
        ("Sales Order age", "RIGPL Settings > Priority Settings > SO Priority Age Days (now %s) and SO Priority Age "
            "Cap (now %s): an older Sales Order ranks inside 1 to the cap." % (settings.age_days, settings.age_cap)),
        ("ROL and ROQ", "On the Item (Reorder Levels). The quarterly job sets them. Check one in the report "
            "Calculate ROL. The guide Lead Time and ROL Help explains each step."),
        ("More", "The guide docs/user/reorder_level.md, section Priority levels, has the full rules."),
    ]
    return explainer_html(columns, managers)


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

        "Make or Buy::150", "Make Pri:Int:40", "Push::150", "Push Pri:Int:40",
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
    Returns the rows of the on-load items first. Without a Base Material it returns only those. An
    item is on-load when its open Sales Order qty is more than its supply: stock, WIP and the submitted
    Process Sheets, Purchase Orders and indents (manual-ai-instructions.md). A Draft is not supply.
    """
    ordered, others = [], []
    bm = filters.get("bm")
    items = get_item_list(filters)
    names = [d.name for d in items]
    attributes = [att for _, att in TEXT_COLUMNS] + [ZN_ATT] + NUMERIC_ATTS
    # Without the filter, the Quality attribute comes from the Base Material of each item
    attributes = [*attributes, "%s Quality" % bm] if bm else None
    att_map = get_attribute_map(names, attributes)
    # No made_to_order in the rows: a made to order item shows its Bin quantities too
    qty_by_item = get_quantities_for_items(items)
    qty_dicts = get_wh_wise_qty_for_items(names, non_zero=True)
    settings = get_priority_settings()
    sort_keys = get_item_sort_keys(names)
    items.sort(key=lambda d: sort_keys[d.name])
    for d in items:
        values = att_map.get(d.name, {})
        quality = "%s Quality" % (bm or values.get("Base Material"))
        for column, attribute in [*TEXT_COLUMNS, ("qual", quality)]:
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
        levels = get_report_levels(qd, is_rm=d.is_rm == "Yes", settings=settings)
        d["total"] = get_stock_position(qd)
        row = [d.name, d.is_rm, d.brand, d.series, d.qual, d.spl, d.tt, d.d1, d.w1, d.l1, d.d2, d.l2, d.zn,
            levels.make, levels.make_priority, levels.push, levels.push_priority, d.total if d.get("total", 0) > 0 else None,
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
        # The position is the supply less the Sales Orders and the qty reserved for production
        (ordered if is_short_for_so(qd) else others).append(blank_zeros(row))
    return ordered + others if bm else ordered


def is_short_for_so(qd):
    """The open Sales Order qty is more than the supply: stock, WIP, submitted sheets, PO and indents"""
    return flt(qd.on_so) > 0 and get_stock_position(qd) + flt(qd.reserved_for_prd) < 0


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
