# -*- coding: utf-8 -*-
# Copyright (c) 2020, Rohit Industries Group Pvt. Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import math
import statistics
from datetime import date
import frappe
from frappe.query_builder.functions import Count, IfNull, Max, Sum
from frappe.utils import nowdate, nowtime, add_months, cint, cstr, flt, fmt_money, get_time, getdate, now
from pypika.terms import Case, Criterion, Tuple
from .batch_write_utils import bulk_insert_rows, bulk_insert_versions, clear_document_cache
from .item_attribute_utils import chunks
from .lead_time_utils import get_default_lead_time, get_items_lead_time
from .other_utils import auto_round_down, auto_round_up, round_up
from .warehouse_utils import ACTUAL_QTY_BY_WH_TYPE


def get_qty_available_to_sell(it_doc):
    """
    Returns Qty available to Sell for an Item
    """
    return available_to_sell(get_quantities_for_item(it_doc))


def get_qtys_available_to_sell(items):
    """
    Returns {item: qty available to sell} for item rows or docs (see get_quantities_for_items)
    """
    return {name: available_to_sell(qty_dict) for name, qty_dict in get_quantities_for_items(items).items()}


def available_to_sell(qty_dict):
    return qty_dict.planned_qty + qty_dict.finished_qty + qty_dict.wip_qty + \
        qty_dict.raw_material_qty + qty_dict.dead_qty - qty_dict.on_so - qty_dict.reserved_for_prd


QTY_FIELDS = ("on_so", "on_po", "on_indent", "planned_qty", "reserved_for_prd", "finished_qty",
    "wip_qty", "consumeable_qty", "raw_material_qty", "dead_qty", "rejected_qty", "lead_time",
    "re_order_level", "re_order_qty", "min_order_qty")


def get_quantities_for_item(it_doc, so_item=None):
    """
    Returns a Dictionary for Item Doc and its quantities on Sales Order, On Indent etc
    """
    if it_doc.made_to_order != 1:
        return get_quantities_for_items([it_doc])[it_doc.name]
    qty_dict = frappe._dict({key: 0 for key in QTY_FIELDS})
    if so_item:
        so = frappe.qb.DocType("Sales Order")
        soi = frappe.qb.DocType("Sales Order Item")
        on_so = (
            frappe.qb.from_(soi).join(so).on(soi.parent == so.name)
            .select(soi.qty - soi.delivered_qty)
            .where((so.docstatus == 1) & (so.status != "Closed"))
            .where((soi.qty > soi.delivered_qty) & (soi.name == so_item))
            .run()
        )
        po = frappe.qb.DocType("Purchase Order")
        poi = frappe.qb.DocType("Purchase Order Item")
        on_po = (
            frappe.qb.from_(poi).join(po).on(poi.parent == po.name)
            .select(poi.qty - poi.received_qty)
            .where((po.docstatus == 1) & (po.status != "Closed"))
            .where((poi.qty > poi.received_qty) & (poi.so_detail == so_item))
            .run()
        )
        if on_so:
            qty_dict["on_so"] += on_so[0][0]
        if on_po:
            qty_dict["on_po"] += on_po[0][0]
    return qty_dict


def get_quantities_for_items(items):
    """
    Returns {item: qty_dict} like get_quantities_for_item for items that are not made to order,
    with 2 queries for each chunk. `items` are rows or docs with name, made_to_order,
    valuation_rate and lead_time_days. A made to order item gets all quantities 0.
    """
    default_lead_time = get_default_lead_time()
    result = {}
    stock_items = {}
    for it in items:
        if it.made_to_order == 1:
            result[it.name] = frappe._dict({key: 0 for key in QTY_FIELDS})
        else:
            stock_items[it.name] = it
    reorder_rows, bins_by_item = {}, {}
    for chunk in chunks(stock_items):
        reorder_rows.update(get_first_reorder_rows(chunk))
        for row in get_bin_qty_by_wh_type(chunk):
            bins_by_item.setdefault(row.item_code, []).append(row)
    for name, it in stock_items.items():
        qty_dict = frappe._dict({key: 0 for key in QTY_FIELDS})
        reorder = reorder_rows.get(name) or {}
        qty_dict["re_order_level"] = flt(reorder.get("warehouse_reorder_level"))
        qty_dict["re_order_qty"] = flt(reorder.get("warehouse_reorder_qty"))
        qty_dict["min_order_qty"] = flt(reorder.get("min_order_qty"))
        qty_dict["valuation_rate"] = flt(it.valuation_rate)
        qty_dict["lead_time"] = flt(it.lead_time_days) if flt(it.lead_time_days) > 0 else default_lead_time
        for bnd in bins_by_item.get(name, []):
            qty_dict["on_so"] += flt(bnd.reserved_qty)
            qty_dict["on_po"] += flt(bnd.ordered_qty)
            qty_dict["on_indent"] += flt(bnd.indented_qty)
            qty_dict["planned_qty"] += flt(bnd.planned_qty)
            qty_dict["reserved_for_prd"] += flt(bnd.reserved_qty_for_production)
            key = ACTUAL_QTY_BY_WH_TYPE.get(bnd.warehouse_type)
            if key:
                qty_dict[key] += flt(bnd.actual_qty)
        result[name] = qty_dict
    return result


def get_first_reorder_rows(items):
    """
    Returns {item: _dict(warehouse_reorder_level, warehouse_reorder_qty, min_order_qty)} of its
    first Item Reorder row
    """
    rol = frappe.qb.DocType("Item Reorder")
    it = frappe.qb.DocType("Item")
    rows = (
        frappe.qb.from_(rol)
        .join(it).on(it.name == rol.parent)
        .select(rol.parent, rol.warehouse_reorder_level, rol.warehouse_reorder_qty, it.min_order_qty)
        .where((rol.parenttype == "Item") & (rol.parentfield == "reorder_levels"))
        .where(rol.parent.isin(items))
        .orderby(rol.idx)
        .run(as_dict=True)
    )
    first_rows = {}
    for row in rows:
        first_rows.setdefault(row.parent, row)
    return first_rows


# One rule for when to reorder and how much, for all reports and the Process Sheet. The rule is in
# docs/user/reorder_level.md, section When to order and how much.
STOCK_FIELDS = ("finished_qty", "wip_qty", "raw_material_qty", "dead_qty")
ON_ORDER_FIELDS = ("on_po", "on_indent", "planned_qty")
REORDER_SO, REORDER_URGENT, REORDER_NOW, REORDER_OK, REORDER_OVER = (
    "1 Order for SO", "2 Urgent", "3 Order Now", "4 OK", "5 Over Stocked")


def get_stock_position(qty_dict, fields=STOCK_FIELDS + ON_ORDER_FIELDS):
    """
    Returns the stock and the open orders less the Sales Orders and the qty reserved for
    production, of a qty_dict of get_quantities_for_items. Pass fewer `fields` to leave out, for
    example, the open orders.
    """
    return sum(flt(qty_dict.get(field)) for field in fields) - flt(qty_dict.get("on_so")) \
        - flt(qty_dict.get("reserved_for_prd"))


def get_reorder_plan(qty_dict, fields=STOCK_FIELDS + ON_ORDER_FIELDS):
    """
    Returns frappe._dict(position, status, min_qty, order_qty, max_qty) of a qty_dict of
    get_quantities_for_items:
    - order_qty: 0 at or above the ROL. Below it the ROQ, or the qty up to the ROL when that is more
    - min_qty: the qty up to the ROL
    - max_qty: the qty up to ROL + ROQ. The item is over stocked above that
    """
    position = get_stock_position(qty_dict, fields)
    rol = max(flt(qty_dict.get("re_order_level")), 0)
    # The ROQ of an item without ROL is not used: it is only made or bought for its orders
    roq = (flt(qty_dict.get("re_order_qty")) or rol) if rol else 0
    min_qty = max(ceil_qty(rol - position), 0)
    order_qty = 0
    if position < rol:
        order_qty = max(roq, round_to_min_order_qty(min_qty, qty_dict.get("min_order_qty")))
    max_qty = max(ceil_qty(rol + roq - position), order_qty, 0)
    return frappe._dict(position=position, status=get_reorder_status(position, rol, roq),
        min_qty=min_qty, order_qty=order_qty, max_qty=max_qty)


def get_reorder_status(position, rol, roq):
    if position < 0:
        return REORDER_SO
    if rol <= 0:
        return ""
    if position < rol / 2:
        return REORDER_URGENT
    if position < rol:
        return REORDER_NOW
    return REORDER_OVER if position > rol + roq else REORDER_OK


def ceil_qty(qty):
    """Returns the qty rounded up to a whole number, without the error of float sums"""
    return math.ceil(qty - 1e-9)


def get_bin_qty_by_wh_type(items):
    """
    Returns the Bin quantities of `items` summed for each item and Warehouse Type
    """
    bn = frappe.qb.DocType("Bin")
    wh = frappe.qb.DocType("Warehouse")
    return (
        frappe.qb.from_(bn)
        .join(wh).on(bn.warehouse == wh.name)
        .select(
            bn.item_code, wh.warehouse_type,
            Sum(bn.reserved_qty).as_("reserved_qty"),
            Sum(bn.actual_qty).as_("actual_qty"),
            Sum(bn.ordered_qty).as_("ordered_qty"),
            Sum(bn.indented_qty).as_("indented_qty"),
            Sum(bn.planned_qty).as_("planned_qty"),
            Sum(bn.reserved_qty_for_production).as_("reserved_qty_for_production"),
        )
        .where(bn.item_code.isin(items))
        .groupby(bn.item_code, wh.warehouse_type)
        .run(as_dict=True)
    )


def auto_compute_rol_for_item(item_doc):
    '''
    Auto compute would check the first period calculated ROL if its within range then change
    If the ROL is out of range then check for next period till it gets within range and
    if not then set to limit. Also min ROL value should be satisfied else set the ROL to
    ZERO is min ROL value is NOT Satisfied
    '''
    return compute_rol_for_items(get_items_for_rol([item_doc.name]))[item_doc.name]


# The ROL of items. The method and its sources are in docs/user/reorder_level.md.
# Frequency classes, checked in order: (name, minimum Sales Orders, or consumption or receipt
# entries for an item that is not sold, in the last 12 months, months of data)
ROL_FREQUENCY_CLASSES = (
    ("Fast", 53, 6),
    ("Regular", 13, 12),
    ("Occasional", 4, 24),
)
# Items with fewer orders are Rare. With orders from fewer than ROL_MIN_CUSTOMERS customers an
# item needs ROL_FEW_CUSTOMERS_MIN_ORDERS orders in 12 months to be in a class.
ROL_MIN_CUSTOMERS = 3
ROL_FEW_CUSTOMERS_MIN_ORDERS = 13
ROL_RARE_MONTHS = 24
# Consumption is demand too: Stock Entry lines out of a warehouse without a target warehouse, for
# example a 4x100 round used to make a 3x100 punch. Lines out of these warehouse types are scrap or
# rejects, not demand.
NON_CONSUMPTION_WAREHOUSE_TYPES = ("Dead Stock", "Recoverable Stock")
ROL_BUCKET_DAYS = 7
# The pattern is judged on buckets of the lead time (at least ROL_BUCKET_DAYS), with at least this
# many buckets in the data
ROL_MIN_BUCKETS = 6
# Syntetos-Boylan-Croston classification of the demand pattern
ADI_CUTOFF = 1.32
CV2_CUTOFF = 0.49
XYZ_BY_PATTERN = {"Smooth": "X", "Erratic": "Y", "Intermittent": "Y", "Lumpy": "Z"}
# ABC: the items with the top 80% of the demand value are A, the next 15% B, the rest C
ABC_SHARES = (0.8, 0.95)
DEFAULT_SERVICE_LEVELS = "AX:97, AY:95, AZ:93, BX:95, BY:93, BZ:90, CX:92, CY:90, CZ:85"
DEFAULT_SERVICE_LEVEL = 90
# The ROQ is the demand of this number of months, by ABC class
DEFAULT_ROQ_MONTHS = "A:1, B:2, C:4"
# The order demand of an item with few customers is divided, so that the stock does not go dead
# when a customer stops buying. 0 leaves the orders out. More customers use all orders.
DEFAULT_CUSTOMER_DIVISORS = "1:0, 2:2, 3:1.5"
# Robust scale of the MAD for normal data, and of the mean absolute deviation when the MAD is 0
MAD_SCALE = 1.4826
MEAN_AD_SCALE = 1.2533


def get_rol_settings():
    """
    Returns the ROL settings of RIGPL Settings with their defaults
    """
    def get(field):
        return frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", field)

    service_levels = parse_class_values(get("rol_service_levels") or DEFAULT_SERVICE_LEVELS)
    roq_months = parse_class_values(DEFAULT_ROQ_MONTHS)
    roq_months.update(parse_class_values(get("roq_months_of_demand")))
    customer_divisors = {}
    for pair in cstr(get("rol_customer_divisors") or DEFAULT_CUSTOMER_DIVISORS).split(","):
        if ":" in pair:
            key, value = pair.split(":", 1)
            customer_divisors[cint(key)] = flt(value)
    return frappe._dict(mad_multiple=flt(get("big_order_mad_multiple")) or 3,
        dead_band=flt(get("rol_dead_band_percent")) or 10, service_levels=service_levels,
        customer_divisors=customer_divisors, roq_months=roq_months,
        spread_share=(flt(get("lead_time_spread_max_percent")) or 50) / 100)


def parse_class_values(text):
    """
    Returns {class: value} of a text like AX:97, AY:95
    """
    pairs = (pair.split(":", 1) for pair in cstr(text).split(",") if ":" in pair)
    return {key.strip().upper(): flt(value) for key, value in pairs}


def compute_rol_for_items(items, to_date=None, order_lines=None, lead_times=None, abc_cuts=None,
        calculated=None, limited=None, consumption_lines=None, receipt_lines=None):
    """
    Returns {item name: (new_rol, basis, change type)} like auto_compute_rol_for_item, for the
    item rows from get_items_for_rol with a fixed number of queries for each chunk.
    Sales items get their ROL from their orders plus their consumption (get_sales_rol), other
    items from their consumption or their receipts (get_other_rol), with the same demand method.
    The optional arguments let a caller read the data once for many calls, each in the
    ROL_RARE_MONTHS before to_date:
    - order_lines: get_order_lines_for_items
    - consumption_lines: get_consumption_lines_for_items
    - receipt_lines: get_receipt_lines_for_items
    - lead_times: get_items_lead_time of the items, for the variation of the lead time
    - abc_cuts: get_abc_cuts
    With a dict `calculated`, it also gets {item: calculated ROL}, before the limits of the
    settings. With a dict `limited`, it gets {item: ROL after the change limits and the Minimum
    ROL Value}, before the ROL Dead Band %.
    Each item row gets daily_demand and abc, which get_roq_from_rol uses.
    """
    to_date = getdate(to_date or date.today())
    if not items:
        return {}
    sales_names = [itm.name for itm in items if itm.is_sales_item == 1]
    other_names = [itm.name for itm in items if itm.is_sales_item != 1]
    from_date = add_months(to_date, -ROL_RARE_MONTHS)
    if order_lines is None:
        order_lines = get_order_lines_for_items(sales_names, from_date, to_date)
    if consumption_lines is None:
        consumption_lines = get_consumption_lines_for_items(sales_names + other_names, from_date,
            to_date)
    if receipt_lines is None:
        receipt_lines = get_receipt_lines_for_items(other_names, from_date, to_date)
    if lead_times is None:
        lead_times = get_items_lead_time([itm.name for itm in items], to_date)
    if abc_cuts is None:
        abc_cuts = get_abc_cuts(to_date)
    cfg = get_rol_settings()
    new_rols = {}
    for itm in items:
        if itm.is_sales_item == 1:
            res = get_sales_rol(itm, order_lines.get(itm.name, []),
                consumption_lines.get(itm.name, []), to_date, lead_times.get(itm.name), abc_cuts, cfg)
        else:
            res = get_other_rol(itm, consumption_lines.get(itm.name, []),
                receipt_lines.get(itm.name, []), to_date, lead_times.get(itm.name), abc_cuts, cfg)
        itm.daily_demand, itm.abc = flt(res.daily_demand), res.abc
        if calculated is not None:
            calculated[itm.name] = flt(res.rol)
        new_rols[itm.name] = limit_rol_change(itm, res.rol, res.basis, res.is_rare, cfg)
        if limited is not None:
            limited[itm.name] = get_limited_rol(itm, res.rol, res.is_rare)
    return new_rols


def get_sales_rol(itm, order_lines, consumption_lines, to_date, lead=None, abc_cuts=None,
        cfg=None):
    """
    Returns frappe._dict(rol, basis, is_rare and the steps) for a sales item:
    1. The class comes from the Sales Orders of 12 months, or from the consumption entries of 12
       months when they give a more frequent class. It gives the months of data. A Rare item gets
       no ROL.
    2. The demand is the Sales Order lines plus the consumption lines (get_consumption_lines_for_
       items). Big lines are capped at the median + k robust deviations, for the orders and the
       consumption each. With few customers in 12 months, the order lines are divided by the ROL
       Customer Divisors.
    3. The pattern (Smooth, Erratic, Intermittent, Lumpy) comes from the demand in buckets of the
       lead time, and the service level from the ABC class of the demand value and the pattern.
       The pattern uses one source, the one that gives the class: the Sales Orders or the
       consumption.
    4. Smooth demand: ROL = d x L + z x sqrt(L x sd^2 + d^2 x sL^2). Other patterns: the service
       level quantile of the real demand in all windows of L + z x sL days.
    """
    cfg = cfg or get_rol_settings()
    year_ago = add_months(to_date, -12)
    last_year = [line for line in order_lines if line.transaction_date >= year_ago]
    no_of_orders = len({line.sales_order for line in last_year})
    no_of_customers = len({line.customer for line in last_year})
    no_of_con = len({ste for dt, _qty, ste in consumption_lines if getdate(dt) >= year_ago})
    divisor = cfg.customer_divisors.get(no_of_customers, 1)

    few_customers_min = 0 if no_of_customers >= ROL_MIN_CUSTOMERS else ROL_FEW_CUSTOMERS_MIN_ORDERS
    # Orders of a single customer are not demand (divisor 0): they do not give a class either
    order_class = next((idx for idx, cls in enumerate(ROL_FREQUENCY_CLASSES)
        if divisor and no_of_orders >= max(cls[1], few_customers_min)), None)
    con_class = next((idx for idx, cls in enumerate(ROL_FREQUENCY_CLASSES)
        if no_of_con >= cls[1]), None)
    orders_text = (f"({no_of_orders} Orders from {no_of_customers} Customers, {no_of_con} "
        f"Consumptions in 12 months)")
    if divisor != 1:
        orders_text += f", Orders {f'/ {divisor:g}' if divisor else 'not used'}"
    classes = [idx for idx in (order_class, con_class) if idx is not None]
    if not classes:
        return frappe._dict(rol=0, is_rare=True, basis=f"Rare {orders_text}, no ROL")
    class_name, _min_entries, months = ROL_FREQUENCY_CLASSES[min(classes)]

    from_date = add_months(to_date, -months)
    # Orders and consumption are capped each with its own median: a consumption lot is often
    # much bigger than an order line
    orders = get_capped_lines([(getdate(line.transaction_date), flt(line.stock_qty))
        for line in order_lines if getdate(line.transaction_date) >= from_date], cfg.mad_multiple)
    consumption = get_capped_lines([(getdate(dt), flt(qty)) for dt, qty, _ste in consumption_lines
        if getdate(dt) >= from_date], cfg.mad_multiple)
    order_part = [(dt, qty / divisor) for dt, qty in orders.lines] if divisor else []
    lines = order_part + consumption.lines
    # The pattern has one source, the one that gives the class
    if order_class == min(classes):
        pattern_source, pattern_lines = "Orders", order_part
    else:
        pattern_source, pattern_lines = "Consumptions", consumption.lines
    res = get_demand_rol(itm, lines, from_date, to_date, lead, abc_cuts, cfg, pattern_lines)
    res.basis = f"{class_name} {orders_text}, {res.steps}, {months} months Data"
    res.update(dict(pattern_source=pattern_source, months=months, class_name=class_name,
        no_of_orders=no_of_orders,
        no_of_customers=no_of_customers, no_of_con=no_of_con, divisor=divisor, orders=orders,
        consumption=consumption))
    return res


def get_other_rol(itm, consumption_lines, receipt_lines, to_date, lead=None, abc_cuts=None,
        cfg=None):
    """
    Returns frappe._dict(rol, basis, is_rare and the steps) for an item that is not sold, with the
    demand method of get_sales_rol:
    1. The demand is the consumption: Stock Entry lines out of a warehouse without a target. An
       item with more receipts (Purchase Receipt or Invoice) than consumption entries in 12 months,
       for example a consumable issued without Stock Entries, uses its receipts.
    2. The number of these entries in 12 months gives the class and the months of data, like the
       orders of a sales item. A Rare item gets no ROL.
    consumption_lines and receipt_lines are [(posting_date, qty, voucher)].
    """
    cfg = cfg or get_rol_settings()
    year_ago = add_months(to_date, -12)
    no_of_con = len({vch for dt, _qty, vch in consumption_lines if getdate(dt) >= year_ago})
    no_of_rec = len({vch for dt, _qty, vch in receipt_lines if getdate(dt) >= year_ago})
    if no_of_con >= no_of_rec:
        source, src_lines, entries = "Consumptions", consumption_lines, no_of_con
    else:
        source, src_lines, entries = "Receipts", receipt_lines, no_of_rec
    text = f"({entries} {source} in 12 months)"
    rol_class = next((cls for cls in ROL_FREQUENCY_CLASSES if entries >= cls[1]), None)
    if not rol_class:
        return frappe._dict(rol=0, is_rare=True, basis=f"Rare {text}, no ROL")
    class_name, _min_entries, months = rol_class
    from_date = add_months(to_date, -months)
    source_lines = get_capped_lines([(getdate(dt), flt(qty)) for dt, qty, _vch in src_lines
        if getdate(dt) >= from_date], cfg.mad_multiple)
    res = get_demand_rol(itm, source_lines.lines, from_date, to_date, lead, abc_cuts, cfg)
    res.basis = f"{class_name} {text}, {res.steps}, {months} months Data"
    res.update(dict(pattern_source=source, months=months, class_name=class_name, source=source,
        no_of_con=no_of_con,
        no_of_rec=no_of_rec, source_lines=source_lines))
    return res


def get_demand_rol(itm, lines, from_date, to_date, lead=None, abc_cuts=None, cfg=None,
        pattern_lines=None):
    """
    Returns frappe._dict(rol, is_rare, steps and the values) for the demand lines [(date, qty)]
    of an item from from_date to to_date:
    1. The pattern (Smooth, Erratic, Intermittent, Lumpy) comes from the demand in buckets of the
       lead time (get_bucket_days), and the service level from the ABC class of the demand value
       and the pattern. The pattern uses one source: pattern_lines (the Sales Orders or the
       consumption of a sales item, see get_sales_rol), or all lines without pattern_lines.
    2. The lead time variation sL is cut so that z x sL is at most Lead Time Spread Max % of the
       lead time L.
    3. Smooth demand: ROL = d x L + z x sqrt(L x sd^2 + d^2 x sL^2). Other patterns: the service
       level quantile of the real demand in all windows of L + z x sL days. d, sd and the windows
       use all lines.
    4. Lumpy demand: the quantile of the windows is below d x L when most windows have no order.
       The ROL is then d x L, so the safety part is never negative.
    5. An item with a Safety Stock uses it for the safety part: ROL = d x L + Safety Stock.
    6. When all lines have a less steady pattern than the source of the pattern, the result has
       suggested_safety: the safety part of the pattern of all lines at the DEFAULT_SERVICE_LEVELS.
       The service levels of the settings can be near 50%, which gives no safety part.
    """
    cfg = cfg or get_rol_settings()
    year_ago = add_months(to_date, -12)
    daily = get_daily_series(lines, from_date, to_date)
    lead_time = flt(itm.lead_time_days) or get_default_lead_time()
    bucket_days = get_bucket_days(lead_time, len(daily))
    buckets = get_buckets(daily, bucket_days)
    all_pattern = get_demand_pattern(buckets)
    if pattern_lines is None:
        pattern_buckets = buckets
    else:
        pattern_buckets = get_buckets(get_daily_series(pattern_lines, from_date, to_date),
            bucket_days)
    adi, cv2 = get_pattern_stats(pattern_buckets)
    pattern = get_demand_pattern(pattern_buckets)
    abc_value = sum(qty for dt, qty in lines if dt >= year_ago) * flt(itm.valuation_rate)
    abc = get_abc_class(abc_value, abc_cuts)
    service_key = abc + XYZ_BY_PATTERN[pattern]
    service = get_service_level(cfg, service_key)
    measured_sigma_l = flt(lead.sigma) if lead else 0
    spread_share = cfg.get("spread_share") or 0.5
    formula = get_formula_rol(pattern, service, daily, buckets, bucket_days, lead_time,
        measured_sigma_l, spread_share)
    rol, method, z, sigma_l = formula.rol, formula.method, formula.z, formula.sigma_l
    lead_time_demand = formula.daily_demand * lead_time
    formula_safety = rol - lead_time_demand
    safety_stock = flt(itm.get("safety_stock"))
    suggested_safety = 0
    if XYZ_BY_PATTERN[all_pattern] > XYZ_BY_PATTERN[pattern] and safety_stock <= 0:
        all_service = get_service_level(
            frappe._dict(service_levels=parse_class_values(DEFAULT_SERVICE_LEVELS)),
            abc + XYZ_BY_PATTERN[all_pattern])
        all_rol = get_formula_rol(all_pattern, all_service, daily, buckets, bucket_days,
            lead_time, measured_sigma_l, spread_share).rol
        if all_rol - lead_time_demand > formula_safety:
            suggested_safety = math.ceil(all_rol - lead_time_demand)
    if safety_stock > 0:
        # The Safety Stock of the Item replaces the safety part of the formula
        rol, method = lead_time_demand + safety_stock, f"Item Safety Stock {safety_stock:g}"
    steps = (f"{pattern} {abc}{XYZ_BY_PATTERN[pattern]} {round(service * 100)}%, {method}, "
        f"LT {cint(lead_time)} days")
    return frappe._dict(rol=rol, is_rare=False, steps=steps, pattern=pattern, abc=abc,
        service=service, method=method, daily_demand=formula.daily_demand,
        daily_sigma=formula.daily_sigma, sigma_l=sigma_l, measured_sigma_l=measured_sigma_l,
        spread_capped=sigma_l < measured_sigma_l, adi=adi, cv2=cv2, abc_value=abc_value,
        service_key=service_key, z=z, lead_time=lead_time, window=formula.window,
        sigma_dl=formula.sigma_dl, bucket_days=bucket_days, days=len(daily), from_date=from_date,
        total_demand=sum(daily), lead_time_demand=lead_time_demand, formula_safety=formula_safety,
        safety_stock=safety_stock, floored=formula.floored, all_pattern=all_pattern,
        suggested_safety=suggested_safety)


def get_service_level(cfg, service_key):
    """
    Returns the service level (0.5 to 0.999) of a class like AY from the ROL Service Levels
    """
    service = cfg.service_levels.get(service_key, DEFAULT_SERVICE_LEVEL) / 100
    return min(max(service, 0.5), 0.999)


def get_formula_rol(pattern, service, daily, buckets, bucket_days, lead_time, measured_sigma_l,
        spread_share):
    """
    Returns frappe._dict(rol, method, z, sigma_l, window, sigma_dl, daily_demand, daily_sigma,
    floored) of the ROL formula of a pattern: the normal formula for Smooth demand, else the
    service level quantile of the windows (with the d x L floor for Lumpy demand)
    """
    z = statistics.NormalDist().inv_cdf(service)
    sigma_l = measured_sigma_l
    if z > 0 and z * sigma_l > spread_share * lead_time:
        sigma_l = spread_share * lead_time / z
    daily_demand = sum(daily) / len(daily)
    daily_sigma = statistics.pstdev(buckets) / math.sqrt(bucket_days)
    window = max(int(round(lead_time + z * sigma_l)), 1)
    sigma_dl = None
    if pattern != "Smooth" and len(daily) >= 2 * window:
        rol, method = get_empirical_lead_time_demand(daily, window, service), f"Empirical {window} days"
    else:
        sigma_dl = math.sqrt(lead_time * daily_sigma ** 2 + daily_demand ** 2 * sigma_l ** 2)
        rol, method = daily_demand * lead_time + z * sigma_dl, "Normal"
    floored = pattern == "Lumpy" and rol < daily_demand * lead_time
    if floored:
        rol = daily_demand * lead_time
    return frappe._dict(rol=rol, method=method, z=z, sigma_l=sigma_l, window=window,
        sigma_dl=sigma_dl, daily_demand=daily_demand, daily_sigma=daily_sigma, floored=floored)


def get_capped_lines(lines, mad_multiple):
    """
    Returns frappe._dict(lines, cap, capped, raw_qty, qty): the lines of cap_big_orders, the cap
    (None without one), the number of lines cut to it and the qty before and after
    """
    capped_lines = cap_big_orders(lines, mad_multiple)
    caps = [qty for (_dt, qty), (_dt2, raw) in zip(capped_lines, lines) if qty < raw]
    return frappe._dict(lines=capped_lines, cap=caps[0] if caps else None, capped=len(caps),
        raw_qty=sum(qty for _dt, qty in lines), qty=sum(qty for _dt, qty in capped_lines))


def cap_big_orders(lines, mad_multiple):
    """
    Returns [(date, qty)] where a qty above the median + mad_multiple robust deviations is cut to
    that limit (winsorizing). The robust deviation is 1.4826 x MAD, or 1.2533 x the mean absolute
    deviation when the MAD is 0 (Iglewicz and Hoaglin).
    """
    if len(lines) < 3:
        return lines
    qtys = [qty for _dt, qty in lines]
    median = statistics.median(qtys)
    deviations = [abs(qty - median) for qty in qtys]
    scale = MAD_SCALE * statistics.median(deviations) or MEAN_AD_SCALE * statistics.mean(deviations)
    if not scale:
        return lines
    cap = median + mad_multiple * scale
    return [(dt, min(qty, cap)) for dt, qty in lines]


def get_daily_series(lines, from_date, to_date):
    """
    Returns the demand of each day from from_date to the day before to_date
    """
    days = max((getdate(to_date) - getdate(from_date)).days, 1)
    daily = [0.0] * days
    for dt, qty in lines:
        idx = (getdate(dt) - getdate(from_date)).days
        if 0 <= idx < days:
            daily[idx] += qty
    return daily


def get_bucket_days(lead_time, days):
    """
    Returns the days of a bucket of demand: the lead time, but at least ROL_BUCKET_DAYS and at most
    a ROL_MIN_BUCKETS-th of the days of data. Weekly buckets judge an item with a long lead time on
    a finer timing than its ROL covers, so bulk consumption looks intermittent.
    """
    return int(max(ROL_BUCKET_DAYS, min(lead_time, days // ROL_MIN_BUCKETS)))


def get_buckets(daily, bucket_days):
    return [sum(daily[start:start + bucket_days]) for start in range(0, len(daily), bucket_days)]


def get_demand_pattern(buckets):
    """
    Returns Smooth, Erratic, Intermittent or Lumpy from the average demand interval (ADI) and the
    squared coefficient of variation (CV²) of the non-zero buckets (Syntetos, Boylan and Croston)
    """
    adi, cv2 = get_pattern_stats(buckets)
    if adi is None:
        return "Lumpy"
    if adi < ADI_CUTOFF:
        return "Smooth" if cv2 < CV2_CUTOFF else "Erratic"
    return "Intermittent" if cv2 < CV2_CUTOFF else "Lumpy"


def get_pattern_stats(buckets):
    """
    Returns (ADI, CV²) of the buckets, or (None, None) without demand
    """
    non_zero = [qty for qty in buckets if qty > 0]
    if not non_zero:
        return None, None
    mean = statistics.mean(non_zero)
    return len(buckets) / len(non_zero), (statistics.pstdev(non_zero) / mean) ** 2 if mean else 0


def get_empirical_lead_time_demand(daily, window, service):
    """
    Returns the service quantile of the demand in all windows of `window` days in the daily series
    """
    sums, total = [], sum(daily[:window])
    sums.append(total)
    for idx in range(window, len(daily)):
        total += daily[idx] - daily[idx - window]
        sums.append(total)
    sums.sort()
    return sums[min(int(math.ceil(service * len(sums))) - 1, len(sums) - 1)]


def get_abc_class(value, abc_cuts):
    if not abc_cuts or value <= 0:
        return "C"
    if value >= abc_cuts.a:
        return "A"
    return "B" if value >= abc_cuts.b else "C"


def get_abc_cuts(to_date=None):
    """
    Returns frappe._dict(a, b): the demand values of 12 months (Sales Orders plus consumption, at
    the valuation rate) above which a sales item is A or B. The A items have the top 80% of the
    value of all sales items, the B items the next 15%.
    """
    to_date = getdate(to_date or date.today())
    from_date = add_months(to_date, -12)
    so, sod = frappe.qb.DocType("Sales Order"), frappe.qb.DocType("Sales Order Item")
    ste, sted = frappe.qb.DocType("Stock Entry"), frappe.qb.DocType("Stock Entry Detail")
    wh = frappe.qb.DocType("Warehouse")
    # The Item table is read after the sums: a join with it makes MariaDB scan all items first
    sales = (
        frappe.qb.from_(sod).join(so).on(so.name == sod.parent)
        .select(sod.item_code, Sum(sod.stock_qty))
        .where(so.docstatus == 1)
        .where((so.transaction_date >= from_date) & (so.transaction_date < to_date))
        .groupby(sod.item_code)
        .run()
    )
    consumption = (
        frappe.qb.from_(sted).join(ste).on(ste.name == sted.parent)
        .join(wh).on(wh.name == sted.s_warehouse)
        .select(sted.item_code, Sum(sted.transfer_qty))
        .where(ste.docstatus == 1)
        .where(IfNull(wh.warehouse_type, "").notin(NON_CONSUMPTION_WAREHOUSE_TYPES))
        .where(sted.t_warehouse.isnull() | (sted.t_warehouse == ""))
        .where((ste.posting_date >= from_date) & (ste.posting_date < to_date))
        .groupby(sted.item_code)
        .run()
    )
    qtys = {}
    for item, qty in list(sales) + list(consumption):
        qtys[item] = qtys.get(item, 0) + flt(qty)
    it = frappe.qb.DocType("Item")
    values = []
    for chunk in chunks(list(qtys)):
        values += [qtys[name] * flt(rate) for name, rate in frappe.qb.from_(it)
            .select(it.name, it.valuation_rate)
            .where(it.name.isin(chunk) & (it.is_sales_item == 1)).run()]
    ranked = sorted((value for value in values if value > 0), reverse=True)
    total = sum(ranked)
    cuts = frappe._dict(a=float("inf"), b=float("inf"))
    cum = 0
    for value in ranked:
        cum += value
        if cuts.a == float("inf") and cum >= ABC_SHARES[0] * total:
            cuts.a = value
        if cum >= ABC_SHARES[1] * total:
            cuts.b = value
            break
    return cuts


def get_consumption_lines_for_items(item_names, from_date, to_date):
    """
    Returns {item_code: [(posting_date, qty, Stock Entry)]} of the consumption in the period:
    submitted Stock Entry lines out of a warehouse without a target warehouse, of any purpose
    (Repack, Material Issue). Lines out of NON_CONSUMPTION_WAREHOUSE_TYPES are left out.
    """
    ste = frappe.qb.DocType("Stock Entry")
    sted = frappe.qb.DocType("Stock Entry Detail")
    wh = frappe.qb.DocType("Warehouse")
    lines = {}
    for chunk in chunks(item_names):
        rows = (
            frappe.qb.from_(sted)
            .join(ste).on(sted.parent == ste.name)
            .join(wh).on(wh.name == sted.s_warehouse)
            .select(sted.item_code, ste.posting_date, sted.transfer_qty, ste.name)
            .where(ste.docstatus == 1)
            .where(IfNull(wh.warehouse_type, "").notin(NON_CONSUMPTION_WAREHOUSE_TYPES))
            .where(sted.t_warehouse.isnull() | (sted.t_warehouse == ""))
            .where(sted.item_code.isin(chunk))
            .where((ste.posting_date >= from_date) & (ste.posting_date < to_date))
            .run()
        )
        for item_code, posting_date, qty, ste_name in rows:
            lines.setdefault(item_code, []).append((posting_date, qty, ste_name))
    return lines


def get_receipt_lines_for_items(item_names, from_date, to_date):
    """
    Returns {item_code: [(posting_date, qty, voucher)]} of the receipts in the period: Stock Ledger
    Entries of Purchase Receipts and Purchase Invoices that add stock
    """
    sle = frappe.qb.DocType("Stock Ledger Entry")
    lines = {}
    for chunk in chunks(item_names):
        rows = (
            frappe.qb.from_(sle)
            .select(sle.item_code, sle.posting_date, sle.actual_qty, sle.voucher_no)
            .where(sle.voucher_type.isin(["Purchase Receipt", "Purchase Invoice"]))
            .where((sle.is_cancelled == 0) & (sle.actual_qty > 0))
            .where(sle.item_code.isin(chunk))
            .where((sle.posting_date >= from_date) & (sle.posting_date < to_date))
            .run()
        )
        for item_code, posting_date, qty, voucher in rows:
            lines.setdefault(item_code, []).append((posting_date, qty, voucher))
    return lines


def limit_rol_change(itm, calc_rol, basis, is_rare=False, cfg=None):
    """
    Returns (new_rol, basis, change type) with the change from the existing ROL limited by the
    qty and value rules of RIGPL Settings (get_min_max_rol_qty) and the Minimum ROL Value.
    A change within the ROL Dead Band % keeps the existing ROL.
    A Rare item without ROL goes to 0 at once, since the limits would keep its old ROL.
    """
    if is_rare and not calc_rol:
        return 0, basis, "decrease" if itm.existing_rol > 0 else "same"
    cfg = cfg or get_rol_settings()
    new_rol = auto_round_down(calc_rol)
    if itm.existing_rol > 0 and abs(new_rol - itm.existing_rol) * 100 < cfg.dead_band * itm.existing_rol:
        return itm.existing_rol, basis + ", within Dead Band", "same"
    if new_rol > itm.existing_rol:
        ch_type = "increase"
    elif new_rol < itm.existing_rol:
        ch_type = "decrease"
    else:
        ch_type = "same"
    return get_limited_rol(itm, calc_rol, is_rare), basis, ch_type


def get_limited_rol(itm, calc_rol, is_rare=False):
    """
    Returns the ROL after the change limits of RIGPL Settings (ROL Value or Qty Percentages, Max
    ROL Fluctuation) and the Minimum ROL Value, without the ROL Dead Band %
    """
    if is_rare and not calc_rol:
        return 0
    new_rol = auto_round_down(calc_rol)
    min_max_dict = get_min_max_rol_qty(itm, ex_rol=itm.existing_rol)
    if new_rol > min_max_dict["max_allowed_rol_qty"]:
        new_rol = auto_round_down(min_max_dict["max_allowed_rol_qty"])
    elif new_rol < min_max_dict["min_allowed_rol_qty"]:
        new_rol = auto_round_down(min_max_dict["min_allowed_rol_qty"])
    return get_actual_rol_based_on_min_rol_value(itm, new_rol)


def explain_rol_limits(itm, calc_rol, is_rare=False, cfg=None):
    """
    Returns frappe._dict(steps, limited, applied) with the steps of limit_rol_change for a
    calculated ROL: [(step, value, why)]
    """
    cfg = cfg or get_rol_settings()
    ex_rol = flt(itm.existing_rol)
    steps = [("Existing ROL", ex_rol, f"value {fmt_money(ex_rol * flt(itm.valuation_rate))}")]
    if is_rare and not calc_rol:
        steps.append(("Applied ROL", 0, "Rare item: ROL 0 at once, the limits do not apply"))
        return frappe._dict(steps=steps, limited=0, applied=0)
    rounded = auto_round_down(calc_rol)
    steps.append(("Calculated ROL, rounded down", rounded, f"from {flt(calc_rol, 2)}"))
    mmd = get_min_max_rol_qty(itm, ex_rol=ex_rol)
    steps.append(("Allowed range", f"{flt(mmd.min_allowed_rol_qty)} to {flt(mmd.max_allowed_rol_qty)}",
        mmd.get("why") or ""))
    limited = rounded
    if rounded > mmd.max_allowed_rol_qty:
        limited = auto_round_down(mmd.max_allowed_rol_qty)
        steps.append(("Cut to the maximum", limited, "the change is above the allowed range"))
    elif rounded < mmd.min_allowed_rol_qty:
        limited = auto_round_down(mmd.min_allowed_rol_qty)
        steps.append(("Raised to the minimum", limited, "the change is below the allowed range"))
    min_value = get_minimum_rol_value()
    final = get_actual_rol_based_on_min_rol_value(itm, limited)
    if final != limited:
        steps.append(("Minimum ROL Value", final, f"{limited} x {fmt_money(itm.valuation_rate)} is "
            f"not above the Minimum ROL Value {fmt_money(min_value)}"))
    steps.append(("Calculated ROL with Settings Limits", final, ""))
    applied = final
    if ex_rol > 0 and abs(rounded - ex_rol) * 100 < cfg.dead_band * ex_rol:
        applied = ex_rol
        steps.append(("ROL Dead Band %", applied, f"{rounded} is within {flt(cfg.dead_band):g}% of "
            f"{ex_rol}: the existing ROL stays"))
    steps.append(("Applied ROL", applied, ""))
    return frappe._dict(steps=steps, limited=final, applied=applied)


def get_minimum_rol_value():
    return flt(frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", "minimum_rol_value")) \
        or 10000


def get_order_lines_for_items(item_names, from_date, to_date):
    """
    Returns {item_code: submitted Sales Order lines in the period} with sales_order, customer,
    transaction_date and stock_qty
    """
    so = frappe.qb.DocType("Sales Order")
    sod = frappe.qb.DocType("Sales Order Item")
    order_lines = {}
    for chunk in chunks(item_names):
        rows = (
            frappe.qb.from_(sod)
            .join(so)
            .on(sod.parent == so.name)
            .select(
                sod.item_code,
                so.name.as_("sales_order"),
                so.customer,
                so.transaction_date,
                sod.stock_qty,
            )
            .where((so.docstatus == 1) & sod.item_code.isin(chunk))
            .where((so.transaction_date >= from_date) & (so.transaction_date < to_date))
            .run(as_dict=True)
        )
        for row in rows:
            order_lines.setdefault(row.item_code, []).append(row)
    return order_lines


def get_selling_data_from_lines(order_lines, from_date, to_date):
    """
    Returns {item_code: frappe._dict(no_of_customers, no_of_so)} like
    get_selling_data_for_items, from the lines of get_order_lines_for_items in the period
    """
    from_date, to_date = getdate(from_date), getdate(to_date)
    selling = {}
    for item_code, lines in order_lines.items():
        in_period = [line for line in lines if from_date <= line.transaction_date < to_date]
        if in_period:
            selling[item_code] = frappe._dict(
                no_of_customers=len({line.customer for line in in_period}),
                no_of_so=len({line.sales_order for line in in_period}))
    return selling


def get_min_max_rol_qty(item_doc, ex_rol=None):
    """
    Returns the Min and Max ROL Qty for an Item Doc based on RULES basically for Min Max ROL Qty
    there are 2 types of RULES:
    1. If Valuation Rate >0 then there are 3 Rules to be Followed:
        a. Fluctuation should be within the max percentage based on Value
        b. Maximum Fluctuation is also limited by the Max Fluctuation defined in Settings
        c. Minimum value of ROL should be greater than the Min defined in the Settings
    2. If Valuation Rate is Zero then qty should be within permissible percentage defined in
    settings this case is more or less simple
    min_max_dict has following keys:
        min_allowed_rol_qty, max_allowed_rol_qty
    """
    if ex_rol is None:
        ex_rol = get_existing_rol_for_item(item_doc.name)
    if item_doc.valuation_rate > 0:
        min_max_dict = get_min_max_qty_with_vr(item_doc, ex_rol)
    else:
        min_max_dict = get_min_max_qty_zero_vr(item_doc, ex_rol)
    return min_max_dict


def get_min_max_qty_zero_vr(item_doc, ex_rol):
    """
    Returns a dictionary with min and max allowed ROL qty for an item with VR===0
    If Valuation Rate is Zero then qty should be within permissible percentage defined in
    settings this case is more or less simple
    """
    mmd = frappe._dict({})
    per_allowed = get_percentage_change_for_qty(ex_rol)
    if ex_rol == 0:
        mmd["min_allowed_rol_qty"] = 0
        mmd["max_allowed_rol_qty"] = per_allowed
        mmd["why"] = (f"no Valuation Rate and no ROL: up to {per_allowed:g}, the pair for qty 0 of "
            "ROL Qty Percentages")
    else:
        min_rol_qty = ex_rol * (1 - per_allowed/100)
        max_rol_qty = ex_rol * (1 + per_allowed/100)
        mmd["min_allowed_rol_qty"] = min_rol_qty
        mmd["max_allowed_rol_qty"] = max_rol_qty
        mmd["why"] = (f"no Valuation Rate: {per_allowed:g}% of the existing ROL {ex_rol:g}, from "
            "ROL Qty Percentages")
    return mmd


def get_percentage_change_for_qty(ex_qty):
    """
    Returns percentage Change for Qty as per the rules defined in RIGPL Setttings
    Also would define the Case when Existing Qty = 0 then max qty in that case
    """
    per_rule = frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", "rol_qty_percentages")
    per_rule = per_rule.split(",")
    if not per_rule[0]:
        per_rule = ["1000:10, 500:20, 100:30, 50:50, 25:75, 1:100, 0:10"]
    per_rule_list = get_rule_list_frm_txt(per_rule)
    for val in per_rule_list:
        if ex_qty >= val.value:
            return val.percent
    return 100


def get_min_max_qty_with_vr(item_doc, ex_rol):
    """
    Returns a dictionary with min and max allowed ROL qty for an item with VR>0
    Case when VR is More than ZERO return min_max_dict based on 3 rules
        a. Fluctuation should be within the max percentage based on Value
        b. Maximum Fluctuation is also limited by the Max Fluctuation defined in Settings
        c. Minimum value of ROL should be greater than the Min defined in the Settings
    """
    mmd = frappe._dict({})
    min_rol_value = flt(frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", "minimum_rol_value"))
    if min_rol_value == 0:
        min_rol_value = 10000
    max_rol_flt = flt(frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", "max_rol_fluctuation"))
    if max_rol_flt == 0:
        max_rol_flt = 100000
    vrate = item_doc.valuation_rate
    if ex_rol == 0:
        mmd["min_allowed_rol_qty"] = 0
        mmd["max_allowed_rol_qty"] = auto_round_up(3*min_rol_value/vrate)
        mmd["why"] = (f"no existing ROL: up to 3 x the Minimum ROL Value {fmt_money(min_rol_value)}"
            f" / {fmt_money(vrate)}")
    else:
        e_val = ex_rol * vrate
        per_allowed = get_percentage_change_for_value(e_val)
        why = (f"the existing ROL value {fmt_money(e_val)} may change by {per_allowed:g}% (ROL "
            "Value Percentages)")
        if per_allowed * e_val / 100 > max_rol_flt:
            per_allowed = max_rol_flt/ e_val * 100
            why += (f", cut to {per_allowed:.1f}% = Max ROL Fluctuation {fmt_money(max_rol_flt)}")
        min_rol = auto_round_down(ex_rol * (1 - per_allowed/100))
        max_rol = auto_round_down(ex_rol * (1 + per_allowed/100))
        mmd["min_allowed_rol_qty"] = get_actual_rol_based_on_min_rol_value(item_doc, min_rol)
        mmd["max_allowed_rol_qty"] = get_actual_rol_based_on_min_rol_value(item_doc, max_rol)
        if mmd["min_allowed_rol_qty"] != min_rol:
            why += f". The minimum {min_rol} is below the Minimum ROL Value, so it is 0"
        mmd["why"] = why
    return mmd


def get_percentage_change_for_value(ex_val):
    """
    Returns percentage for value as per the rules defined in RIGPL Setttings
    """
    per_rule = frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", "rol_value_percentages")
    per_rule = per_rule.split(",")
    if not per_rule[0]:
        per_rule = ["500000:10, 100000:20, 50000:30, 25000:50, 10000:75, 5000:100"]
    per_rule_list = get_rule_list_frm_txt(per_rule)
    for val in per_rule_list:
        if ex_val >= val.value:
            return val.percent
    return 100


def get_rule_list_frm_txt(rule_txt):
    per_rule_list = []
    for dval in rule_txt:
        multi_dict = frappe._dict({})
        dval = dval.split(":")
        multi_dict["value"] = flt(dval[0])
        multi_dict["percent"] = flt(dval[1])
        per_rule_list.append(multi_dict.copy())
    per_rule_list = sorted(per_rule_list, key=lambda i: i["value"], reverse=True)
    return per_rule_list


REORDER_FIELDS = (
    "name",
    "creation",
    "modified",
    "modified_by",
    "owner",
    "docstatus",
    "parent",
    "parentfield",
    "parenttype",
    "idx",
    "warehouse_group",
    "warehouse",
    "warehouse_reorder_level",
    "warehouse_reorder_qty",
    "material_request_type",
)
REORDER_VALUE_FIELDS = REORDER_FIELDS[10:]


def set_item_reorder_levels(item_rols):
    """
    Writes the Re Order Level for [(item row from get_items_for_rol, rol)] like an Item.save()
    of its reorder_levels would, with one query for each 1000 rows, and adds the
    Versions. Returns the names of the items without a Default Warehouse, which are skipped.
    """
    timestamp, user = now(), frappe.session.user
    rows, diffs, no_default_wh = [], {}, []
    for itm, rol in item_rols:
        if not itm.default_warehouses:
            no_default_wh.append(itm.name)
            continue
        level = get_actual_rol_based_on_min_rol_value(itm, rol)
        new_values = {
            "warehouse_group": itm.warehouse_group,
            # Item validate (validate_reoder) sets the warehouse of the last Item Default
            "warehouse": itm.default_warehouses[-1],
            "warehouse_reorder_level": level,
            "warehouse_reorder_qty": get_roq_from_rol(itm, level),
            "material_request_type": "Purchase" if itm.is_purchase_item == 1 else "Manufacture",
        }
        diff = {"row_changed": [], "added": []}
        existing_rows = itm.reorder_rows or [
            frappe._dict(name=frappe.generate_hash(length=10), idx=1, is_new=True)
        ]
        for i, row in enumerate(existing_rows):
            rows.append(
                (row.name, timestamp, timestamp, user, user, 0, itm.name, "reorder_levels", "Item",
                row.idx) + tuple(new_values.values())
            )
            if row.is_new:
                diff["added"].append(["reorder_levels", dict(name=row.name, **new_values)])
                continue
            changed = [[field, row.get(field), value] for field, value in new_values.items()
                if row.get(field) != value]
            if changed:
                diff["row_changed"].append(["reorder_levels", i, row.name, changed])
        diffs[itm.name] = diff

    bulk_insert_rows("Item Reorder", REORDER_FIELDS, rows,
        update_fields=("modified", "modified_by") + REORDER_VALUE_FIELDS)
    clear_document_cache("Item", diffs)
    bulk_insert_versions("Item", diffs)
    return no_default_wh


def get_actual_rol_based_on_min_rol_value(itd, rol):
    """
    Checks if the ROL multiplied by Valuation Rate is More than Minimum ROL Value
    """
    min_rol_value = flt(frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", "minimum_rol_value"))
    if min_rol_value == 0:
        min_rol_value = 10000
    if rol * itd.valuation_rate > min_rol_value:
        return rol
    else:
        if itd.valuation_rate != 0:
            return 0
        else:
            return rol


def get_roq_from_rol(itm, rol):
    """
    Returns the Re Order Quantity of an item row: see get_roq_steps. An item without ROL has none.
    approved_roq on the row replaces it (the review workbook).
    """
    if flt(rol) <= 0:
        return 0
    return flt(itm.get("approved_roq")) or get_roq_steps(itm, rol).roq


def get_roq_steps(itm, rol):
    """
    Returns frappe._dict(months, demand, min_qty, rounded, roq). The ROQ is the demand of the ROQ
    Months of Demand of the ABC class, from daily_demand and abc of the item row, but worth at
    least the Minimum ROL Value. It does not use the lead time, which is in the ROL already.
    Without demand, for an ROL set by hand, it starts from the ROL.
    """
    months = flt(get_rol_settings().roq_months.get(itm.get("abc"))) or 1
    demand = flt(itm.get("daily_demand")) * 30 * months
    rate = flt(itm.get("valuation_rate"))
    min_qty = get_minimum_rol_value() / rate if rate else 0
    rounded = round_roq(max(demand or flt(rol), min_qty))
    return frappe._dict(months=months, demand=demand, min_qty=min_qty, rounded=rounded,
        roq=round_to_min_order_qty(rounded, itm.get("min_order_qty")))


def has_new_roq(itm, rol):
    """
    True if an item that keeps its ROL gets a different ROQ
    """
    if not itm.reorder_rows or rol <= 0 or get_actual_rol_based_on_min_rol_value(itm, rol) != rol:
        return False
    return get_roq_from_rol(itm, rol) != flt(itm.reorder_rows[0].warehouse_reorder_qty)


def round_to_min_order_qty(roq, min_order_qty):
    """
    Returns the ROQ rounded up to a multiple of the Minimum Order Qty of the item, if it has one.
    For a Minimum Order Qty of 400, an ROQ of 900 becomes 1,200.
    """
    min_order_qty = flt(min_order_qty)
    if roq <= 0 or min_order_qty <= 0:
        return roq
    return math.ceil(flt(roq) / min_order_qty - 1e-9) * min_order_qty


def round_roq(rol):
    """
    Returns a Re Order Quantity rounded up by its size
    """
    if rol > 1000:
        return round_up(rol, 200)
    if rol > 500:
        return round_up(rol, 100)
    if rol > 100:
        return round_up(rol, 50)
    return round_up(rol, 10) if rol > 0 else 0


def get_rol_for_item(item_name, period=1, to_date=None):
    """
    Returns a dictionary for ROL and various other values for an Item for a given period
    """
    return get_rol_data_for_items(get_items_for_rol([item_name]), period, to_date)[item_name]


def get_items_for_rol(item_names):
    """
    Returns the Item rows for the ROL calculation in the order of item_names: name, disabled,
    valuation_rate, is_sales_item, is_purchase_item, lead_time_days, existing_rol, reorder_rows,
    default_warehouses and warehouse_group. Uses 4 queries for each chunk of items.
    """
    it_tab = frappe.qb.DocType("Item")
    ro_tab = frappe.qb.DocType("Item Reorder")
    idf_tab = frappe.qb.DocType("Item Default")
    wh_tab = frappe.qb.DocType("Warehouse")
    items = []
    for chunk in chunks(item_names):
        item_dict = {
            row.name: row
            for row in frappe.qb.from_(it_tab)
            .select(
                it_tab.name,
                it_tab.disabled,
                it_tab.valuation_rate,
                it_tab.is_sales_item,
                it_tab.is_purchase_item,
                it_tab.lead_time_days,
                it_tab.min_order_qty,
                it_tab.safety_stock,
            )
            .where(it_tab.name.isin(chunk))
            .run(as_dict=True)
        }
        for itm in item_dict.values():
            itm.update({"existing_rol": None, "reorder_rows": [], "default_warehouses": []})
        reorder_rows = (
            frappe.qb.from_(ro_tab)
            .select(
                ro_tab.name,
                ro_tab.parent,
                ro_tab.parentfield,
                ro_tab.idx,
                ro_tab.warehouse,
                ro_tab.warehouse_group,
                ro_tab.warehouse_reorder_level,
                ro_tab.warehouse_reorder_qty,
                ro_tab.material_request_type,
            )
            .where(ro_tab.parent.isin(chunk) & (ro_tab.parenttype == "Item"))
            .orderby(ro_tab.parent)
            .orderby(ro_tab.idx)
            .run(as_dict=True)
        )
        for row in reorder_rows:
            itm = item_dict[row.parent]
            if itm.existing_rol is None:
                itm.existing_rol = flt(row.warehouse_reorder_level)
            if row.parentfield == "reorder_levels":
                itm.reorder_rows.append(row)
        default_rows = (
            frappe.qb.from_(idf_tab)
            .select(idf_tab.parent, idf_tab.default_warehouse)
            .where(idf_tab.parent.isin(chunk) & (idf_tab.parenttype == "Item"))
            .where(idf_tab.parentfield == "item_defaults")
            .orderby(idf_tab.parent)
            .orderby(idf_tab.idx)
            .run(as_dict=True)
        )
        for row in default_rows:
            item_dict[row.parent].default_warehouses.append(row.default_warehouse)
        warehouses = {wh for itm in item_dict.values() for wh in itm.default_warehouses if wh}
        wh_groups = {}
        if warehouses:
            wh_groups = dict(
                frappe.qb.from_(wh_tab)
                .select(wh_tab.name, wh_tab.parent_warehouse)
                .where(wh_tab.name.isin(list(warehouses)))
                .run()
            )
        for name in chunk:
            itm = item_dict.get(name)
            if not itm:
                continue
            itm.existing_rol = flt(itm.existing_rol)
            if itm.default_warehouses:
                itm.warehouse_group = wh_groups.get(itm.default_warehouses[0])
            items.append(itm)
    return items


def get_rol_data_for_items(items, period=1, to_date=None, from_date=None, consumption=None,
        selling=None):
    """
    Returns {item name: ROL dictionary} for a given period like get_rol_for_item, for the
    item rows from get_items_for_rol with 4 grouped queries for each chunk of items.
    period is the number of months used for the averages. from_date is by default the
    period before to_date. consumption is optional, the {item: row} of the period from
    get_consumption_by_window. selling is optional, the {item: row} of the period from
    get_selling_data_from_lines.
    """
    to_date = to_date or date.today()
    from_date = from_date or add_months(to_date, period * (-1))
    rol_data = {}
    for start in range(0, len(items), 1000):
        item_rows = items[start : start + 1000]
        names = [itm.name for itm in item_rows]
        if selling is None:
            selling = get_selling_data_for_items(names, from_date, to_date)
        sle_qty = get_sle_qty_by_group(names, {
            "sold": ["Delivery Note", "Sales Invoice"],
            "purchased": ["Purchase Receipt", "Purchase Invoice"],
        }, from_date, to_date)
        sold, purchased = sle_qty["sold"], sle_qty["purchased"]
        if consumption is None:
            consumed = get_consumption_for_items(names, from_date, to_date)
        else:
            consumed = consumption
        sred = get_sr_qty_for_items(names, from_date, to_date)
        for itm in item_rows:
            rol_dict = frappe._dict({})
            rol_dict["item_name"] = itm.name
            rol_dict["months"] = period
            rol_dict["v_rate"] = itm.valuation_rate
            rol_dict["is_sale"] = itm.is_sales_item
            rol_dict["is_purchase"] = itm.is_purchase_item
            ex_row = itm.reorder_rows[0] if itm.reorder_rows and not itm.disabled else None
            rol_dict["ex_rol"] = ex_row.warehouse_reorder_level if ex_row else 0
            rol_dict["ex_rqty"] = ex_row.warehouse_reorder_qty if ex_row else 0

            so_data = selling.get(itm.name)
            rol_dict["customers"] = so_data.no_of_customers if so_data else 0
            rol_dict["no_of_so"] = so_data.no_of_so if so_data else 0

            sold_qty = sold.get(itm.name, frappe._dict())
            rol_dict["sold"] = flt(sold_qty.qty) * -1 if sold_qty.qty else 0
            rol_dict["sold_avg"] = rol_dict["sold"] / period
            rol_dict["avg_sold_value"] = rol_dict["sold_avg"] * rol_dict["v_rate"]

            con = consumed.get(itm.name, frappe._dict())
            rol_dict["consumed"] = flt(con.qty)
            rol_dict["no_of_ste"] = flt(con.no_of_ste)
            if flt(con.no_of_ste) > 2:
                rol_dict["con_avg"] = flt(con.qty)/period
            else:
                rol_dict["con_avg"] = flt(con.qty)/period/2
            rol_dict["avg_con_value"] = rol_dict["con_avg"] * rol_dict["v_rate"]

            rol_dict["sred"] = flt(sred.get(itm.name))
            rol_dict["sr_avg"] = rol_dict["sred"]/period
            rol_dict["avg_sr_value"] = rol_dict["sr_avg"] * rol_dict["v_rate"]

            po_data = purchased.get(itm.name, frappe._dict())
            rol_dict["purchased"] = flt(po_data.qty)
            rol_dict["no_of_po"] = po_data.transactions or 0
            rol_dict["po_avg"] = flt(po_data.qty)/period

            if rol_dict["is_sale"] == 1:
                # More than 2 customers is good but 2 customers = half of Sale ROL and in Case of
                # 1 customer ROL should be ZERO
                if rol_dict["customers"] > 2:
                    # Case where customers in Period is More than 2 then set the ROL
                    rol_dict["calculated_rol"] = rol_dict["con_avg"] + rol_dict["sold_avg"]
                elif rol_dict["customers"] == 2:
                    rol_dict["calculated_rol"] = rol_dict["con_avg"] + (rol_dict["sold_avg"]/2)
                else:
                    # Half of the sold average since low customers
                    rol_dict["calculated_rol"] = rol_dict["con_avg"]
            else:
                # Base the Purchase Items on PO avg instead of Consumed Average since many times no STE or
                # it could be that Item is Non-Stock Item and hence NO STE could be there. But also check
                # if the #PO is more or #STE is more Whichever is More then base on that value so if you
                # have more STE then base on consumption if more PO then base on PO
                if rol_dict["no_of_po"] >= rol_dict["no_of_ste"]:
                    rol_dict["calculated_rol"] = rol_dict["po_avg"] + rol_dict["sold_avg"]
                else:
                    rol_dict["calculated_rol"] = rol_dict["con_avg"] + rol_dict["sold_avg"]
            rol_data[itm.name] = rol_dict
    return rol_data


def get_sle_qty_for_items(item_names, voucher_types, from_date, to_date):
    """
    Returns {item_code: frappe._dict(qty, transactions)} from the Stock Ledger for the voucher
    types in the period. transactions is the number of distinct vouchers.
    """
    return get_sle_qty_by_group(item_names, {0: voucher_types}, from_date, to_date)[0]


def get_sle_qty_by_group(item_names, groups, from_date, to_date):
    """
    Returns {group: {item_code: frappe._dict(qty, transactions)}} from the Stock Ledger in the
    period, for groups {group: voucher types}, with one query. transactions is the number of
    distinct vouchers. An item without vouchers of a group is not in that group.
    """
    sle = frappe.qb.DocType("Stock Ledger Entry")
    group_terms = []
    for idx, voucher_types in enumerate(groups.values()):
        in_group = sle.voucher_type.isin(voucher_types)
        group_terms += [
            Sum(Case().when(in_group, sle.actual_qty)).as_(f"qty_{idx}"),
            Count(Case().when(in_group, sle.voucher_no)).distinct().as_(f"transactions_{idx}"),
        ]
    all_types = [vtype for voucher_types in groups.values() for vtype in voucher_types]
    rows = (
        frappe.qb.from_(sle)
        .select(sle.item_code, *group_terms)
        .where(sle.voucher_type.isin(all_types) & (sle.is_cancelled == 0))
        .where(sle.item_code.isin(item_names))
        .where((sle.posting_date >= from_date) & (sle.posting_date < to_date))
        .groupby(sle.item_code)
        .run(as_dict=True)
    )
    return split_by_group(rows, groups, ("qty", "transactions"), "transactions")


def get_consumption_for_items(item_names, from_date, to_date):
    """
    Returns {item_code: frappe._dict(qty, no_of_ste)} for the qty consumed with Stock Entries
    (source warehouse only) in the period
    """
    return get_consumption_by_window(item_names, {0: (from_date, to_date)})[0]


def get_consumption_by_window(item_names, windows):
    """
    Returns {window: {item_code: frappe._dict(qty, no_of_ste)}} for the qty consumed with Stock
    Entries (source warehouse only, as get_consumption_lines_for_items), for windows {window: (from_date, to_date)} with one query
    for each chunk of items. An item without consumption in a window is not in that window.
    """
    ste = frappe.qb.DocType("Stock Entry")
    sted = frappe.qb.DocType("Stock Entry Detail")
    wh = frappe.qb.DocType("Warehouse")
    window_terms = []
    for idx, (from_date, to_date) in enumerate(windows.values()):
        in_window = (ste.posting_date >= from_date) & (ste.posting_date < to_date)
        window_terms += [
            Sum(Case().when(in_window, sted.qty)).as_(f"qty_{idx}"),
            Count(Case().when(in_window, ste.name)).as_(f"no_of_ste_{idx}"),
        ]
    min_date = min(getdate(dates[0]) for dates in windows.values())
    max_date = max(getdate(dates[1]) for dates in windows.values())
    rows = []
    for chunk in chunks(item_names):
        rows += (
            frappe.qb.from_(sted)
            .join(ste)
            .on(sted.parent == ste.name)
            .join(wh)
            .on(wh.name == sted.s_warehouse)
            .select(sted.item_code, *window_terms)
            .where(ste.docstatus == 1)
            .where(IfNull(wh.warehouse_type, "").notin(NON_CONSUMPTION_WAREHOUSE_TYPES))
            .where(sted.t_warehouse.isnull() | (sted.t_warehouse == ""))
            .where(sted.item_code.isin(chunk))
            .where((ste.posting_date >= min_date) & (ste.posting_date < max_date))
            .groupby(sted.item_code)
            .run(as_dict=True)
        )
    return split_by_group(rows, windows, ("qty", "no_of_ste"), "no_of_ste")


def split_by_group(rows, groups, fields, count_field):
    """
    Returns {group: {item_code: frappe._dict(fields)}} from rows with the columns
    <field>_<index of the group>. Items with count_field 0 in a group are left out.
    """
    result = {key: {} for key in groups}
    for row in rows:
        for idx, key in enumerate(groups):
            if row.get(f"{count_field}_{idx}"):
                result[key][row.item_code] = frappe._dict(
                    {field: row.get(f"{field}_{idx}") for field in fields})
    return result


def get_sr_qty_for_items(item_names, from_date, to_date):
    """
    Returns {item_code: qty removed with Stock Reconciliations in the period}
    """
    sr = frappe.qb.DocType("Stock Reconciliation")
    srd = frappe.qb.DocType("Stock Reconciliation Item")
    rows = (
        frappe.qb.from_(srd)
        .join(sr)
        .on(srd.parent == sr.name)
        .select(srd.item_code, Sum(srd.current_qty - srd.qty))
        .where((sr.docstatus == 1) & (srd.qty != srd.current_qty))
        .where(srd.item_code.isin(item_names))
        .where((sr.posting_date >= from_date) & (sr.posting_date < to_date))
        .groupby(srd.item_code)
        .run()
    )
    return dict(rows)


def get_selling_data_for_items(item_names, from_date, to_date):
    """
    Returns {item_code: frappe._dict(no_of_customers, no_of_so)} for the submitted Sales
    Orders in the period
    """
    so = frappe.qb.DocType("Sales Order")
    sod = frappe.qb.DocType("Sales Order Item")
    rows = (
        frappe.qb.from_(so)
        .join(sod)
        .on(sod.parent == so.name)
        .select(
            sod.item_code,
            Count(so.customer).distinct().as_("no_of_customers"),
            Count(so.name).distinct().as_("no_of_so"),
        )
        .where((so.docstatus == 1) & sod.item_code.isin(item_names))
        .where((so.transaction_date >= from_date) & (so.transaction_date < to_date))
        .groupby(sod.item_code)
        .run(as_dict=True)
    )
    return {row.item_code: row for row in rows}


def get_warehouses(warehouse=None):
    """Return the enabled warehouses that are not groups. With `warehouse`, return only that
    warehouse, or for a group warehouse the warehouses under it."""
    wh = frappe.qb.DocType("Warehouse")
    query = frappe.qb.from_(wh).select(wh.name).where((wh.is_group == 0) & (wh.disabled == 0))
    if warehouse:
        lft_rgt = frappe.db.get_value("Warehouse", warehouse, ["lft", "rgt"])
        if not lft_rgt:
            return []
        query = query.where((wh.lft >= lft_rgt[0]) & (wh.rgt <= lft_rgt[1]))
    return [d[0] for d in query.run()]


def get_bin_qty(items, warehouses):
    """Return {(item, warehouse): actual_qty} from the Bin."""
    bin_qty = {}
    if not warehouses:
        return bin_qty
    bin_tab = frappe.qb.DocType("Bin")
    for chunk in chunks(items):
        query = (
            frappe.qb.from_(bin_tab)
            .select(bin_tab.item_code, bin_tab.warehouse, bin_tab.actual_qty)
            .where(bin_tab.item_code.isin(chunk) & bin_tab.warehouse.isin(warehouses))
        )
        for item, warehouse, qty in query.run():
            bin_qty[(item, warehouse)] = flt(qty)
    return bin_qty


def get_sle_for_items(items, warehouses, to_date):
    if not warehouses:
        return []
    sle = frappe.qb.DocType("Stock Ledger Entry")
    return get_sle(sle.item_code.isin(items) & sle.warehouse.isin(warehouses), to_date)


def get_sle_for_pairs(pairs, to_date):
    """`pairs` are (item, warehouse) tuples. The tuple filter uses the item_warehouse index."""
    sle = frappe.qb.DocType("Stock Ledger Entry")
    return get_sle(Tuple(sle.item_code, sle.warehouse).isin([Tuple(*pair) for pair in pairs]), to_date)


def get_stock_ages(pairs, to_date=None):
    """
    Returns {(item, warehouse): (oldest age, average age)} in days of the FIFO stock on `to_date`
    (default today), with 1 SLE query per chunk. A pair with no stock is not in the result.
    The ages are calculated as in the Stock Ageing RIGPL report.
    """
    from erpnext.stock.report.stock_ageing.stock_ageing import FIFOSlots, get_average_age

    to_date = getdate(to_date or nowdate())
    pairs = sorted(set(pairs))
    ages = {}
    for start in range(0, len(pairs), 1000):
        sle = get_sle_for_pairs(pairs[start : start + 1000], to_date)
        if not sle:
            continue
        fifo = FIFOSlots(filters={"show_warehouse_wise_stock": True}, sle=sle).generate()
        for key, fifo_dict in fifo.items():
            queue = sorted((slot for slot in fifo_dict["fifo_queue"] if slot[1]), key=lambda slot: slot[1])
            if queue and flt(fifo_dict.get("total_qty"), 3) > 0:
                ages[tuple(key)] = ((to_date - getdate(queue[0][1])).days, get_average_age(queue, to_date))
    return ages


def get_sle(criterion, to_date):
    """Return the SLE rows in time order, with the fields that ERPNext FIFOSlots uses.
    Sort in Python: an SQL ORDER BY on these wide rows takes longer than the fetch."""
    sle = frappe.qb.DocType("Stock Ledger Entry")
    rows = (
        frappe.qb.from_(sle)
        .select(
            sle.item_code.as_("name"), sle.warehouse, sle.voucher_type, sle.voucher_no,
            sle.serial_no, sle.actual_qty, sle.qty_after_transaction, sle.valuation_rate,
            sle.stock_value, sle.posting_date, sle.posting_time, sle.creation,
        )
        .where(criterion)
        .where((sle.is_cancelled == 0) & (sle.posting_date <= to_date))
        .run(as_dict=True)
    )
    rows.sort(key=lambda d: (d.posting_date, d.posting_time, d.creation))
    return rows


def get_reconciliations_after(pairs, posting_date, posting_time, inclusive=True):
    """Return {(item, warehouse): SLE row} with the first Stock Reconciliation that is not
    cancelled, after the posting date and time. With `inclusive`, one at the same time counts."""
    pairs = {pair for pair in pairs if all(pair)}
    if not pairs:
        return {}
    sle = frappe.qb.DocType("Stock Ledger Entry")
    posting_date, posting_time = getdate(posting_date), str(get_time(posting_time))
    same_day = sle.posting_time >= posting_time if inclusive else sle.posting_time > posting_time
    rows = (
        frappe.qb.from_(sle)
        .select(sle.item_code, sle.warehouse, sle.voucher_no, sle.posting_date, sle.posting_time)
        .where(Tuple(sle.item_code, sle.warehouse).isin([Tuple(*pair) for pair in sorted(pairs)]))
        .where((sle.voucher_type == "Stock Reconciliation") & (sle.is_cancelled == 0))
        .where((sle.posting_date > posting_date) | ((sle.posting_date == posting_date) & same_day))
        .orderby(sle.posting_date)
        .orderby(sle.posting_time)
        .run(as_dict=True)
    )
    first = {}
    for row in rows:
        first.setdefault((row.item_code, row.warehouse), row)
    return first


def get_stock_shortfalls(pairs_qty):
    """Return {(item, warehouse): units short} for the pairs whose total `{(item, warehouse): qty}`
    is more than the Bin actual quantity. One Bin query for all pairs; a pair without a Bin has 0 stock."""
    pairs_qty = {pair: qty for pair, qty in pairs_qty.items() if all(pair) and flt(qty) > 0}
    if not pairs_qty:
        return {}
    bin_ = frappe.qb.DocType("Bin")
    stock = {}
    for chunk in chunks(sorted(pairs_qty)):
        for item, warehouse, actual in (
            frappe.qb.from_(bin_)
            .select(bin_.item_code, bin_.warehouse, bin_.actual_qty)
            .where(Tuple(bin_.item_code, bin_.warehouse).isin([Tuple(*pair) for pair in chunk]))
            .run()
        ):
            stock[(item, warehouse)] = flt(actual)
    short = {pair: flt(qty - stock.get(pair, 0), 6) for pair, qty in pairs_qty.items()}
    return {pair: qty for pair, qty in short.items() if qty > 0}


def make_sales_job_work_ste(so_no):
    """
    Utility checks Sales Order if there any Job Work Items then it would Receive the
    Items via a Stock Entry
    """
    so_doc = frappe.get_doc("Sales Order", so_no)
    ste_item_table = []
    for itm in so_doc.items:
        it_doc = frappe.get_doc("Item", itm.item_code)
        if it_doc.sales_job_work == 1:
            ste_item_table = make_ste_table(so_row=itm, ste_it_tbl=ste_item_table, it_doc=it_doc)
    if ste_item_table:
        make_stock_entry(so_no=so_no, item_table=ste_item_table)


def make_ste_table(so_row, ste_it_tbl, it_doc):
    """
    Makes Item Table for Stock Entry for Given Sales Order Row
    """
    it_dict = {}
    it_dict.setdefault("item_code", so_row.item_code)
    it_dict.setdefault("allow_zero_valuation_rate", 1)
    it_dict.setdefault("t_warehouse", it_doc.sales_job_work_warehouse)
    it_dict.setdefault("qty", so_row.qty)
    ste_it_tbl.append(it_dict.copy())
    return ste_it_tbl


def make_stock_entry(so_no, item_table):
    """
    Submit stock entry for the given item table for stock entry
    """
    ste = frappe.new_doc("Stock Entry")
    ste.flags.ignore_permissions = True
    ste.stock_entry_type = "Material Receipt"
    ste.sales_order = so_no
    ste.posting_date = nowdate()
    ste.posting_time = nowtime()
    ste.remarks = "For SO# {} Material Received for Job Work Material".format(so_no)
    for i in item_table:
        ste.append("items", i)
    ste.save()
    ste.submit()
    frappe.msgprint("Submitted {}".format(frappe.get_desk_link(ste.doctype, ste.name)))


def cancel_delete_ste_from_name(ste_name):
    """
    Cancel and delete stock entry for given stock entry name does not put it in Deleted Docs
    """
    ste_doc = frappe.get_doc("Stock Entry", ste_name)
    ste_doc.flags.ignore_permissions = True
    if ste_doc.docstatus == 1:
        ste_doc.cancel()
    frappe.delete_doc('Stock Entry', ste_name, for_reload=True)
    sle_names = frappe.get_all("Stock Ledger Entry",
        filters={"voucher_type": "Stock Entry", "voucher_no": ste_name}, pluck="name")
    for sle_name in sle_names:
        frappe.delete_doc('Stock Ledger Entry', sle_name, for_reload=True)


def get_existing_rol_for_item(item_name):
    """
    Returns Existing ROL for Item Name
    """
    return flt(frappe.db.get_value("Item Reorder", {"parent": item_name, "parenttype": "Item"},
        "warehouse_reorder_level"))


def get_wh_wise_qty(item_name):
    """
    Returns a dictionary for quantities for Item in Various Warehouses
    """
    return get_wh_wise_qty_for_items([item_name]).get(item_name, [])


def get_reorder_levels(items):
    """
    Returns {item: highest warehouse reorder level}
    """
    ro = frappe.qb.DocType("Item Reorder")
    rol_dict = {}
    for chunk in chunks(items):
        rows = (
            frappe.qb.from_(ro)
            .select(ro.parent, Max(ro.warehouse_reorder_level))
            .where(ro.parent.isin(chunk) & (ro.parenttype == "Item"))
            .groupby(ro.parent)
            .run()
        )
        rol_dict.update(dict(rows))
    return rol_dict


def get_wh_wise_qty_for_items(items, non_zero=False):
    """
    Returns {item_code: [Bin quantities per Warehouse]} for many items, one query per chunk.
    With non_zero, leave out the Bins where all quantities are 0 (most Bins are).
    """
    bin_tab = frappe.qb.DocType("Bin")
    wh_tab = frappe.qb.DocType("Warehouse")
    qty_dict = {}
    qty_fields = (
        bin_tab.actual_qty,
        bin_tab.reserved_qty,
        bin_tab.ordered_qty,
        bin_tab.planned_qty,
        bin_tab.reserved_qty_for_production,
    )
    for chunk in chunks(items):
        query = (
            frappe.qb.from_(bin_tab)
            .join(wh_tab)
            .on(wh_tab.name == bin_tab.warehouse)
            .select(
                bin_tab.item_code,
                bin_tab.reserved_qty.as_("on_so"),
                bin_tab.actual_qty.as_("actual"),
                bin_tab.warehouse,
                bin_tab.ordered_qty.as_("on_po"),
                bin_tab.planned_qty.as_("plan"),
                bin_tab.projected_qty.as_("proj"),
                bin_tab.reserved_qty_for_production.as_("prd"),
                wh_tab.rig_is_subcontracting_warehouse.as_("subcon"),
                wh_tab.rig_short_code.as_("scode"),
            )
            .where(bin_tab.item_code.isin(chunk))
        )
        if non_zero:
            query = query.where(Criterion.any([field != 0 for field in qty_fields]))
        for row in query.run(as_dict=True):
            qty_dict.setdefault(row.item_code, []).append(row)
    return qty_dict
