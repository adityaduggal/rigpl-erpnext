from __future__ import unicode_literals
import frappe
from frappe.query_builder.functions import Count
from frappe.utils import add_days, add_months, cint, escape_html, flt, fmt_money, getdate
from ....utils.lead_time_utils import get_items_lead_time, get_lead_time_settings
from ....utils.report_utils import blank_zeros
from ....utils.stock_utils import ADI_CUTOFF, CV2_CUTOFF, ROL_FREQUENCY_CLASSES, \
    ROL_MIN_CUSTOMERS, ROL_FEW_CUSTOMERS_MIN_ORDERS, ROL_RARE_MONTHS, explain_rol_limits, \
    get_abc_cuts, get_consumption_lines_for_items, get_items_for_rol, get_minimum_rol_value, \
    get_order_lines_for_items, get_other_rol, get_receipt_lines_for_items, get_rol_data_for_items, \
    get_rol_settings, get_roq_from_rol, get_roq_steps, get_sales_rol


def execute(filters=None):
    if not filters: filters = {}

    periods = get_periods(filters)
    columns = get_columns()
    items = get_items_for_rol([filters.get("item")])
    if not items:
        return columns, []
    data = get_rol_data(filters, items[0], periods)
    message = get_rol_message(filters, items[0])

    return columns, data, message


def get_periods(filters):
    """
    Returns the periods in months in ascending order
    """
    periods = []
    for p in filters.get("months").split(","):
        if flt(p) <= 0 or flt(p) != cint(p):
            frappe.throw("Only Whole Numbers above ZERO are allowed in Period. Use Comma Separated "
                "Values Like 3,6,12")
        if flt(p) > 99:
            frappe.throw("Max period is 99 months")
        periods.append(cint(p))
    return sorted(set(periods))


def get_columns():
    return [
        "Period::90", "From Date:Date:90", "To Date:Date:90", "Months:Int:60",
        "Sold:Float:80", "Sold per Month:Float:80", "# Customers:Int:80", "# SO:Int:60",
        "# SI:Int:60", "Consumed:Float:80", "Consumed per Month:Float:80", "# STE:Int:60",
        "SR Removed:Float:80", "Purchased:Float:80", "Purchased per Month:Float:80",
        "# PO:Int:60", "Calculated ROL:Float:100",
    ]


def get_rol_data(filters, itm, periods):
    """
    Returns a row for each period. Cumulative periods all end on the To Date (3, 6, 12 months
    before it). Otherwise each period starts where the previous one ends, so for 3,6,12 the
    rows are 0-3, 3-6 and 6-12 months before the To Date.
    """
    to_date = getdate(filters.get("to_date"))
    cumulative = cint(filters.get("cumulative"))
    data = []
    prev_period = 0
    for period in periods:
        if cumulative:
            months, period_to, label = period, to_date, f"{period} Months"
        else:
            months, period_to = period - prev_period, add_months(to_date, -prev_period)
            label = f"{prev_period}-{period} Months"
        period_from = add_months(to_date, -period)
        rol_data = get_rol_data_for_items([itm], period=months, to_date=period_to,
            from_date=period_from)[itm.name]
        data.append(blank_zeros([
            label, period_from, period_to, months,
            rol_data.sold, rol_data.sold_avg, rol_data.customers, rol_data.no_of_so,
            get_no_of_sales_invoices(itm.name, period_from, period_to),
            rol_data.consumed, rol_data.con_avg, rol_data.no_of_ste,
            rol_data.sred, rol_data.purchased, rol_data.po_avg, rol_data.no_of_po,
            rol_data.calculated_rol,
        ]))
        prev_period = period
    return data


def get_no_of_sales_invoices(item_name, from_date, to_date):
    """
    Returns the number of submitted Sales Invoices with the item, from from_date to the day before
    to_date. Only the count is returned, so it is read without Sales Invoice permission: users of
    this report need not read Sales Invoices (same as # SO and # Customers).
    """
    si, sii = frappe.qb.DocType("Sales Invoice"), frappe.qb.DocType("Sales Invoice Item")
    res = (frappe.qb.from_(si).join(sii).on(sii.parent == si.name)
        .select(Count(si.name).distinct().as_("cnt"))
        .where((si.docstatus == 1) & (si.posting_date >= from_date) & (si.posting_date < to_date)
            & (sii.item_code == item_name)).run(as_dict=True))
    return cint(res[0].cnt) if res else 0


def get_rol_message(filters, itm):
    """
    Returns the steps of the ROL that the quarterly job would set now, with the settings that
    change each step (docs/user/reorder_level.md)
    """
    to_date = getdate(filters.get("to_date"))
    cfg = get_rol_settings()
    lead = get_items_lead_time([itm.name], to_date)[itm.name]
    saved_lead_time = cint(itm.lead_time_days)
    # The quarterly job saves the new lead time first, and the ROL uses it
    itm.lead_time_days = lead.lead_time
    from_date = add_months(to_date, -ROL_RARE_MONTHS)
    consumption = get_consumption_lines_for_items([itm.name], from_date, to_date).get(itm.name, [])
    if itm.is_sales_item == 1:
        orders = get_order_lines_for_items([itm.name], from_date, to_date).get(itm.name, [])
        res = get_sales_rol(itm, orders, consumption, to_date, lead, get_abc_cuts(to_date), cfg)
    else:
        receipts = get_receipt_lines_for_items([itm.name], from_date, to_date).get(itm.name, [])
        res = get_other_rol(itm, consumption, receipts, to_date, lead, get_abc_cuts(to_date), cfg)
    itm.daily_demand, itm.abc = flt(res.daily_demand), res.abc
    limits = explain_rol_limits(itm, res.rol, res.is_rare, cfg)
    description = frappe.get_cached_value("Item", itm.name, "description")
    roq = itm.reorder_rows[0].warehouse_reorder_qty if itm.reorder_rows else 0
    html = [f"""<p><b>{esc(itm.name)}</b>: {esc(description)}<br>
        Existing ROL {flt(itm.existing_rol):g}, ROQ {flt(roq):g}, Valuation Rate
        {fmt_money(itm.valuation_rate)}, Min Order Qty {flt(itm.min_order_qty):g}.
        <b>Calculated ROL {flt(res.rol, 1):g}, with Settings Limits {flt(limits.limited):g},
        Applied ROL {flt(limits.applied):g}, ROQ {flt(get_roq_from_rol(itm, limits.applied)):g}</b>.
        The guide <b>Lead Time and ROL Help</b> explains each step.</p>"""]
    if res.get("suggested_safety"):
        html.append(f"<p><b>Suggested Safety Stock {res.suggested_safety:g}, value "
            f"{fmt_money(res.suggested_safety * flt(itm.valuation_rate))}: the "
            f"{res.pattern_source} are {res.pattern}, but all the demand is {res.all_pattern}. "
            f"With it on the Item, the ROL is {flt(res.lead_time_demand, 1):g} + "
            f"{res.suggested_safety:g}.</b></p>")
    html.append("<details><summary><b>Explanation: each step and the settings that change it"
        "</b></summary>")
    html.append(get_table("1. Lead time", get_lead_time_rows(lead, saved_lead_time)))
    html.append(get_table("2. Demand", get_demand_rows(itm, res, cfg)))
    if not res.is_rare:
        html.append(get_table("3. Pattern and service level", get_service_rows(res)))
        html.append(get_table("4. ROL formula", get_formula_rows(res, cfg)))
    html.append(get_table("5. Settings limits", [(step, value, why)
        for step, value, why in limits.steps]))
    html.append(get_table("6. Re Order Qty", get_roq_rows(itm, limits.applied)))
    html.append("</details>")
    return "".join(html)


def get_lead_time_rows(lead, saved_lead_time):
    ltc = get_lead_time_settings()
    rows = [("Lead time used", f"{lead.lead_time} days", f"saved now: {saved_lead_time} days. "
            "The quarterly job saves the new lead time first."),
        ("Source", lead.source, f"based on {lead.based_on}")]
    if lead.lots:
        rows.append(("Measured", f"{flt(lead.flow, 1):g} + gap {flt(lead.gap, 1):g} days",
            f"{lead.lots} lots in {lead.window} months, P50 {lead.p50}, P90 {lead.p90}"))
    rows += [("Template", f"min {lead.t_min}, prior {flt(lead.prior, 1):g}, max "
            f"{flt(lead.t_max, 1):g}" if lead.t_max else f"min {lead.t_min}, prior "
            f"{flt(lead.prior, 1):g}, no max (purchased)",
            f"Lead Time Min % of Template {ltc.min_share * 100:g}%, Max % over Template "
            f"{(ltc.max_share - 1) * 100:g}%"),
        ("Pull to the template", f"(n x measured + {ltc.weight:g} x prior) / (n + {ltc.weight:g})",
            "Lead Time Template Weight: few lots stay near the prior")]
    return rows


def get_demand_rows(itm, res, cfg):
    classes = ", ".join(f"{name} {minimum}+" for name, minimum, _months in ROL_FREQUENCY_CLASSES)
    if itm.is_sales_item == 1:
        divisor = res.get("divisor", 1)
        rows = [("Sales Orders in 12 months", res.get("no_of_orders"),
                f"from {res.get('no_of_customers')} customers. Below {ROL_MIN_CUSTOMERS} customers "
                f"an item needs {ROL_FEW_CUSTOMERS_MIN_ORDERS} orders for a class"),
            ("Consumption entries in 12 months", res.get("no_of_con"),
                "Stock Entry lines out of a warehouse without a target (not Dead or Recoverable "
                "Stock)"),
            ("Customer divisor", "orders not used" if divisor == 0 else f"/ {divisor:g}",
                f"ROL Customer Divisors: {format_pairs(cfg.customer_divisors)}")]
    else:
        rows = [("Consumption entries in 12 months", res.get("no_of_con"), ""),
            ("Receipts in 12 months", res.get("no_of_rec"), "Purchase Receipts and Invoices"),
            ("Demand used", res.get("source") or "", "the source with more entries, never both")]
    rows.append(("Class", res.get("class_name") or "Rare", f"{classes} entries in 12 months: "
        "Fast 6, Regular 12, Occasional 24 months of data. Rare: no ROL"))
    if res.is_rare:
        return rows
    for label, capped in (("Orders", res.get("orders")), ("Consumption", res.get("consumption")),
            (res.get("source"), res.get("source_lines"))):
        if not capped:
            continue
        rows.append((f"{label} in {res.months} months", f"{flt(capped.raw_qty):g}",
            f"{capped.capped} big lines cut to {flt(capped.cap, 1):g}, counted {flt(capped.qty, 1):g}"
            if capped.capped else "no line above the big order limit"))
    rows.append(("Big Order Limit (Deviations)", f"{cfg.mad_multiple:g}",
        "a line above median + this x 1.4826 x MAD counts up to the limit"))
    rows.append(("Demand per day", f"{flt(res.daily_demand, 3):g}",
        f"{flt(res.total_demand, 1):g} over {res.days} days"))
    return rows


def get_service_rows(res):
    adi = f"{flt(res.adi, 2):g}" if res.adi is not None else "no demand"
    return [("ADI, CV²", f"{adi}, {flt(res.cv2, 2):g}", f"ADI below {ADI_CUTOFF} is frequent, CV² "
            f"below {CV2_CUTOFF} is steady, of the demand in buckets of {res.bucket_days} days "
            "(the lead time)"),
        ("Pattern", res.pattern, "Smooth (X), Erratic or Intermittent (Y), Lumpy (Z). Taken "
            f"from the {res.pattern_source or 'demand'} only. All the demand together: "
            f"{res.all_pattern}"),
        ("ABC class", res.abc, f"demand value of 12 months {fmt_money(res.abc_value)}. A: top 80% "
            "of the value of all sales items, B: next 15%, C: the rest"),
        ("Service level", f"{res.service * 100:g}% ({res.service_key})",
            f"ROL Service Levels, z = {flt(res.z, 3):g}")]


def get_formula_rows(res, cfg):
    spread = (f"cut from {flt(res.measured_sigma_l, 1):g} so that z x sL is at most "
        f"{cfg.spread_share * 100:g}% of L (Lead Time Spread Max %)" if res.spread_capped
        else f"z x sL is within {cfg.spread_share * 100:g}% of L (Lead Time Spread Max %)")
    rows = [("Lead time variation sL", f"{flt(res.sigma_l, 1):g} days", spread)]
    formula_rol = res.lead_time_demand + res.formula_safety
    floor_note = " (raised to d x L: the quantile of Lumpy demand was lower)" if res.floored else ""
    if res.window and res.sigma_dl is None:
        rows += [("Window", f"{res.window} days", f"L {cint(res.lead_time)} + z x sL"),
            ("ROL of the formula", f"{flt(formula_rol, 1):g}", f"the {res.service * 100:g}% "
                f"highest demand of all windows of {res.window} days in the data ({res.pattern} "
                f"demand){floor_note}")]
    else:
        rows += [("ROL of the formula", f"{flt(formula_rol, 1):g}",
            f"d x L + z x sqrt(L x sd² + d² x sL²) = {flt(res.daily_demand, 3):g} x "
            f"{cint(res.lead_time)} + {flt(res.z, 3):g} x {flt(res.sigma_dl, 2):g}")]
    rows.append(("Demand in the lead time", f"{flt(res.lead_time_demand, 1):g}",
        f"d x L = {flt(res.daily_demand, 3):g} x {cint(res.lead_time)}"))
    if res.safety_stock:
        rows += [("Safety part", f"{res.safety_stock:g}", "the Safety Stock of the Item, in place "
                f"of {flt(res.formula_safety, 1):g} of the formula"),
            ("Calculated ROL", f"{flt(res.rol, 1):g}", "demand in the lead time + Safety Stock")]
    else:
        rows += [("Safety part", f"{flt(res.formula_safety, 1):g}", "from the formula: the Item has "
                "no Safety Stock"),
            ("Calculated ROL", f"{flt(res.rol, 1):g}", "the ROL of the formula")]
    return rows


def get_roq_rows(itm, applied):
    if flt(applied) <= 0:
        return [("ROQ", "0", "no ROL, so made or bought only for the orders")]
    steps = get_roq_steps(itm, applied)
    if steps.demand:
        rows = [("Demand to cover", f"{flt(steps.demand, 1):g}", f"demand per day "
            f"{flt(itm.daily_demand, 3):g} x 30 x {steps.months:g} months of class {itm.abc} "
            "(ROQ Months of Demand)")]
    else:
        rows = [("Demand to cover", f"{flt(applied):g}", "no demand, so the ROL")]
    rows += [("Minimum ROL Value / rate", f"{flt(steps.min_qty, 1):g}",
            f"the ROQ is worth at least {fmt_money(get_minimum_rol_value())}"),
        ("Rounded up", f"{flt(steps.rounded):g}", "to 200 above 1,000, 100 above 500, 50 above "
            "100, else 10"),
        ("Min Order Qty", f"{flt(itm.min_order_qty):g}", "the ROQ is rounded up to a multiple of "
            "it" if flt(itm.min_order_qty) else "none on the Item"),
        ("ROQ", f"{flt(steps.roq):g}", "ordered when the stock and the open orders, less the "
            "Sales Orders, fall below the ROL")]
    return rows


def get_table(title, rows):
    body = "".join(f"<tr><td>{esc(step)}</td><td><b>{esc(value)}</b></td><td>{esc(why)}</td></tr>"
        for step, value, why in rows)
    return (f"<h6 class='mt-3'>{esc(title)}</h6><table class='table table-bordered table-sm'>"
        f"<tr><th>Step</th><th>Value</th><th>How, and the setting</th></tr>{body}</table>")


def format_pairs(pairs):
    return ", ".join(f"{key}:{value:g}" for key, value in sorted(pairs.items()))


def esc(value):
    return escape_html("" if value is None else str(value))
