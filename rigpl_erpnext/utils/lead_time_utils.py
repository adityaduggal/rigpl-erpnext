# -*- coding: utf-8 -*-
# Copyright (c) 2021, Rohit Industries Group Pvt. Ltd. and contributors
# For license information, please see license.txt
"""
Lead time of items for the Re Order Level. The method is in docs/user/reorder_level.md.

- Manufactured items: the flow time from the first operation to the last operation counted in
  the lead time, from the Process Job Cards of the item (cumulative flow and Little's law, in
  flow_utils).
- Purchased items: the days from each Purchase Order line to each of its receipts, weighted by
  the qty received.
- An item that is both manufactured and purchased uses the source with more qty in its window.

The measured lead time of an item is shrunk toward the lead time of the most used variants of its
template (empirical Bayes). It does not go below Lead Time Min % of Template of the template Lead
Time Days. A manufactured item does not go above the template Lead Time Days plus Lead Time Max %
over Template. A purchased item has no maximum: the production cycle of the supplier differs
from item to item.
"""

from __future__ import unicode_literals
import math
import statistics
import frappe
from frappe.query_builder.functions import Max, Sum
from frappe.utils import add_months, cint, flt, getdate, nowdate
from .flow_utils import SHARES, Z_P90, get_flow_delays, get_share_dates, percentile, summarize_days
from .item_attribute_utils import chunks
from .purchase_utils import get_base_po_creation, get_grn_for_po_items

# Months of data: the first window with MIN_LOTS lots is used, else the last one
LEAD_TIME_WINDOWS = (12, 24)
MIN_LOTS = 5
# A flow time at or below this is job cards entered together, not a measurement
BULK_ENTRY_DAYS = 2
# The template prior comes from the top share of the measured variants by ROL value
TOP_SHARE = 0.2
MIN_TOP_ITEMS = 5

SETTINGS = (
    # (field, default when empty or 0)
    ("default_lead_time_days", 30),
    ("lead_time_prior_weight", 5),
    ("lead_time_max_lot_days", 60),
    ("lead_time_max_purchase_lot_days", 180),
    ("lead_time_min_percent", 80),
    ("lead_time_max_over_percent", 50),
)


def get_lead_time_settings():
    """
    Returns the lead time settings of RIGPL Settings with their defaults
    """
    values = {}
    for field, default in SETTINGS:
        values[field] = flt(frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", field)) or default
    return frappe._dict(default_days=cint(values["default_lead_time_days"]),
        weight=values["lead_time_prior_weight"], max_days=cint(values["lead_time_max_lot_days"]),
        purchase_max_days=cint(values["lead_time_max_purchase_lot_days"]),
        min_share=values["lead_time_min_percent"] / 100,
        max_share=1 + values["lead_time_max_over_percent"] / 100)


def get_default_lead_time():
    """
    Returns the lead time in days used for an item without one
    """
    return get_lead_time_settings().default_days


def get_item_lead_time(item_name, to_date=None):
    """
    Returns the lead time dict of get_items_lead_time for one item
    """
    return get_items_lead_time([item_name], to_date=to_date).get(item_name)


def get_items_lead_time(item_names, to_date=None, with_detail=False):
    """
    Returns {item: lead time dict} for the items. The dict has lead_time (days), source, the
    measurement (based_on, window, lots, flow, gap, p50, p90, sigma) and the template range
    (template, t_min, prior, t_max). All enabled variants of the templates are measured too, for
    the prior and the range of each template.
    """
    to_date = getdate(to_date or nowdate())
    cfg = get_lead_time_settings()
    items = get_lead_time_items(item_names)
    templates = {itm.variant_of for itm in items.values() if itm.variant_of}
    population = dict(get_template_variants(templates))
    population.update(items)
    measured = measure_items(population.values(), to_date, cfg, with_detail)
    stats = get_template_stats(templates, population, measured, cfg)
    return {name: get_lead_time(itm, measured.get(name), stats.get(itm.variant_of), cfg)
        for name, itm in items.items()}


def get_lead_time(itm, measure, stat, cfg):
    """
    Returns the lead time dict of an item from its measurement and the stats of its template
    """
    stat = stat or get_no_template_stat(cfg)
    res = frappe._dict(item_name=itm.name, template=itm.variant_of, rol=flt(itm.rol),
        rol_value=itm.rol_value, t_min=stat.t_min,
        prior=stat.prior, t_max=stat.t_max, gap=stat.gap, based_on=get_based_on(itm),
        window=None, lots=0, flow=None, p50=None, p90=None, rows=[])
    if measure:
        res.update(dict(based_on=measure.based_on, window=measure.window, lots=measure.lots,
            flow=measure.flow, p50=measure.p50, p90=measure.p90, rows=measure.rows or []))
    if measure and measure.reliable:
        measured = measure.flow + stat.gap
        res.measured = measured
        value = shrink(measured, measure.lots, stat.prior, cfg.weight)
        res.sigma = max(flt(measure.p90) - flt(measure.p50), 0) / Z_P90
        source = "Measured"
    else:
        value = stat.prior
        res.sigma = stat.sigma
        source = "Bulk Entry, Template" if measure and measure.flow is not None else "Template"
    floor = cfg.min_share * stat.t_min
    # A purchased item has no maximum: the supplier cycle differs from item to item
    t_max = None if res.based_on == "Purchase Order" else stat.t_max
    res.t_max = t_max
    if value < floor:
        value, source = floor, source + ", Raised to Minimum"
    elif t_max and value > t_max:
        value, source = t_max, source + ", Cut to Template Max"
    res.lead_time = max(int(round(value)), 1)
    res.source = source
    return res


def shrink(measured, lots, prior, weight):
    """
    Returns the measured value pulled toward the prior: (n x measured + k x prior) / (n + k)
    """
    if lots + weight <= 0:
        return measured
    return (lots * measured + weight * prior) / (lots + weight)


def get_based_on(itm):
    if itm.include_item_in_manufacturing == 1:
        return "Process Job Card"
    if itm.is_purchase_item == 1:
        return "Purchase Order"
    return "None"


def get_no_template_stat(cfg):
    return frappe._dict(t_min=cfg.default_days, prior=cfg.default_days,
        t_max=cfg.max_share * cfg.default_days, gap=0, sigma=0, reliable=0, top=0)


def get_template_stats(templates, population, measured, cfg):
    """
    Returns {template: stats} with t_min (template Lead Time Days or the default), t_max (t_min
    plus Lead Time Max % over Template), the prior (median of the top variants by ROL value), the
    median gap after the last counted operation and the median sigma of its measured variants
    """
    t_min = get_template_lead_times(templates)
    by_template = {}
    for itm in population.values():
        if itm.variant_of in templates:
            by_template.setdefault(itm.variant_of, []).append(itm)
    stats = {}
    for template in templates:
        variants = by_template.get(template, [])
        minimum = cint(t_min.get(template)) or cfg.default_days
        gaps = [measured[v.name].gap for v in variants
            if measured.get(v.name) and measured[v.name].gap is not None]
        gap = statistics.median(gaps) if gaps else 0
        reliable = [v for v in variants if measured.get(v.name) and measured[v.name].reliable]
        stat = frappe._dict(t_min=minimum, prior=minimum, t_max=cfg.max_share * minimum, gap=gap,
            sigma=0, reliable=len(reliable), top=0)
        if len(reliable) >= MIN_TOP_ITEMS:
            reliable.sort(key=lambda v: flt(v.rol_value), reverse=True)
            top = reliable[:max(MIN_TOP_ITEMS, int(math.ceil(len(reliable) * TOP_SHARE)))]
            values = [measured[v.name].flow + gap for v in top]
            stat.update(dict(prior=max(statistics.median(values), cfg.min_share * minimum),
                top=len(top),
                sigma=statistics.median([max(flt(measured[v.name].p90) - flt(measured[v.name].p50), 0)
                    / Z_P90 for v in top])))
        stats[template] = stat
    return stats


def summarize(measure, delays):
    """
    Sets flow (mean), p50 and p90 of the delays on the measurement
    """
    if delays:
        days = summarize_days(delays)
        measure.update(dict(flow=days.mean, p50=days.p50, p90=days.p90))
    return measure


def measure_items(items, to_date, cfg, with_detail=False):
    """
    Returns {item: measurement} for manufactured and purchased items. Manufactured lots count up
    to Max Days for a Lot in Lead Time, purchase lots up to Max Days for a Purchase Lot. An item
    that is both manufactured and purchased gets the measurement with more qty for each month of
    its window: the way most of its stock comes in.
    """
    items = list(items)
    manuf = [itm.name for itm in items if itm.include_item_in_manufacturing == 1]
    purchase = [itm.name for itm in items if itm.is_purchase_item == 1]
    measured = get_manuf_measurements(manuf, to_date, cfg.max_days, with_detail)
    bought = get_purchase_measurements(purchase, to_date, cfg.purchase_max_days, with_detail)
    for name, measure in bought.items():
        made = measured.get(name)
        if not made or get_monthly_qty(measure) > get_monthly_qty(made):
            measured[name] = measure
    return measured


def get_monthly_qty(measure):
    return flt(measure.qty) / (measure.window or 1)


def get_manuf_measurements(item_names, to_date, max_days, with_detail=False):
    """
    Returns {item: measurement} from the Process Job Cards of the items. The operations come from
    the latest Process Sheet: the flow runs from its first operation to its last operation
    counted in the lead time, and the gap from there to its last operation.
    """
    # process_sheet_utils imports stock_utils, which imports this module
    from ..manufacturing_rigpl.utils.process_sheet_utils import pick_last_operation

    measured = {}
    from_date = add_months(to_date, -max(LEAD_TIME_WINDOWS))
    for chunk in chunks(item_names):
        latest = get_latest_process_sheets(chunk)
        if not latest:
            continue
        operations = get_ps_operations([psd.name for psd in latest.values()])
        op_flags, bt_flags = get_lead_time_operation_flags({psd.bom_template for psd in latest.values()})
        cards = get_job_cards(list(latest), from_date, to_date)
        for name, psd in latest.items():
            op_names = operations.get(psd.name, [])
            end_op = pick_last_operation(op_names, op_flags, bt_flags.get(psd.bom_template, {}),
                no_cons_ld_time=1)
            if not end_op:
                continue
            gap_op = op_names[-1] if op_names[-1] != end_op else None
            measured[name] = measure_flow(cards.get(name, []), op_names[0], end_op, gap_op, to_date,
                max_days, with_detail)
    return measured


def measure_flow(cards, start_op, end_op, gap_op, to_date, max_days, with_detail=False):
    """
    Returns the measurement of the flow from start_op to end_op for the cards [(date, qty, op)]
    """
    for months in LEAD_TIME_WINDOWS:
        from_date = add_months(to_date, -months)
        in_window = [(getdate(dt), flt(qty), op) for dt, qty, op in cards if getdate(dt) >= from_date]
        start = [(dt, qty) for dt, qty, op in in_window if op == start_op]
        end = [(dt, qty) for dt, qty, op in in_window if op == end_op]
        if len(start) >= MIN_LOTS and len(end) >= MIN_LOTS:
            break
    measure = frappe._dict(based_on="Process Job Card", window=months, lots=min(len(start), len(end)),
        start_op=start_op, end_op=end_op, gap_op=gap_op, flow=None, gap=None, reliable=False, rows=[],
        qty=sum(qty for _dt, qty in end))
    delays = get_flow_delays(start, end, max_days)
    summarize(measure, delays)
    measure.reliable = bool(delays) and measure.flow > BULK_ENTRY_DAYS
    if gap_op:
        gap_events = [(dt, qty) for dt, qty, op in in_window if op == gap_op]
        if len(gap_events) >= MIN_LOTS and len(end) >= MIN_LOTS:
            measure.gap = statistics.mean(get_flow_delays(end, gap_events, max_days))
    if with_detail and delays:
        starts, ends = get_share_dates(start), get_share_dates(end)
        measure.rows = [frappe._dict(share=round(SHARES[idx] * 100), start_date=starts[idx],
            end_date=ends[idx], days=delays[idx]) for idx in range(9, 100, 10)]
    return measure


def get_purchase_measurements(item_names, to_date, max_days, with_detail=False):
    """
    Returns {item: measurement} from the Purchase Order lines of the items: each line is a lot.
    Each receipt of a line counts with its qty, and its days run from the first version of the
    Purchase Order to the receipt. A line received in 3 parts gives 3 values.
    """
    measured = {}
    from_date = add_months(to_date, -max(LEAD_TIME_WINDOWS))
    for chunk in chunks(item_names):
        po_rows = get_po_lines(chunk, from_date, to_date)
        if not po_rows:
            continue
        base_creation = get_base_po_creation(po_rows)
        grn_by_pod = get_grn_for_po_items([row.po_detail for row in po_rows])
        lots_by_item = {}
        for row in po_rows:
            start = getdate(base_creation.get(row.trans_name) or row.creation)
            receipts = [frappe._dict(po=row.trans_name, po_date=row.transaction_date,
                start_date=start, end_date=grn.sub_trans_date, qty=flt(grn.sub_trans_qty),
                days=min(max((getdate(grn.sub_trans_date) - start).days + 1, 1), max_days))
                for grn in grn_by_pod.get(row.po_detail, []) if flt(grn.sub_trans_qty) > 0]
            if receipts:
                lots_by_item.setdefault(row.item_code, []).append(receipts)
        for item, lots in lots_by_item.items():
            measured[item] = measure_lots(lots, to_date, with_detail)
    return measured


def measure_lots(lots, to_date, with_detail=False):
    """
    Returns the measurement of the purchase lots of an item in the first window with MIN_LOTS lots.
    lots are the Purchase Order lines, each a list of its receipts. Each receipt counts by its
    qty: a sample of 1 piece received in a day does not pull the lead time of the lots of hundreds
    down.
    """
    for months in LEAD_TIME_WINDOWS:
        from_date = add_months(to_date, -months)
        in_window = [lot for lot in lots if getdate(lot[0].po_date) >= from_date]
        if len(in_window) >= MIN_LOTS:
            break
    receipts = [receipt for lot in in_window for receipt in lot]
    measure = frappe._dict(based_on="Purchase Order", window=months, lots=len(in_window), flow=None,
        gap=None, reliable=bool(in_window), rows=receipts if with_detail else [],
        qty=sum(receipt.qty for receipt in receipts))
    if receipts:
        measure.update(get_weighted_days([(receipt.days, receipt.qty) for receipt in receipts]))
    return measure


def get_weighted_days(days_and_weights):
    """
    Returns dict(flow, p50, p90) of [(days, weight)]: the weighted mean and percentiles. Without
    any weight, each lot counts once.
    """
    if sum(weight for _days, weight in days_and_weights) <= 0:
        days_and_weights = [(days, 1) for days, _weight in days_and_weights]
    total = sum(weight for _days, weight in days_and_weights)
    ranked = sorted(days_and_weights)

    def weighted_percentile(share):
        cum = 0
        for days, weight in ranked:
            cum += weight
            if cum >= share * total:
                return days
        return ranked[-1][0]

    return dict(flow=sum(days * weight for days, weight in ranked) / total,
        p50=weighted_percentile(0.5), p90=weighted_percentile(0.9))


def get_lead_time_items(item_names):
    """
    Returns {item: row} with the fields for the lead time and the ROL value of the item
    """
    rows = {}
    for chunk in chunks(list(item_names)):
        for row in get_item_rows(chunk):
            rows[row.name] = row
    return {name: rows[name] for name in item_names if name in rows}


def get_template_variants(templates):
    """
    Returns {item: row} of the enabled variants of the templates
    """
    if not templates:
        return {}
    it_tab = frappe.qb.DocType("Item")
    names = [name for (name,) in frappe.qb.from_(it_tab).select(it_tab.name)
        .where(it_tab.variant_of.isin(list(templates)) & (it_tab.disabled == 0)
            & (it_tab.has_variants == 0)).run()]
    return get_lead_time_items(names)


def get_item_rows(item_names):
    it_tab = frappe.qb.DocType("Item")
    ro_tab = frappe.qb.DocType("Item Reorder")
    rows = (
        frappe.qb.from_(it_tab)
        .left_join(ro_tab)
        .on((ro_tab.parent == it_tab.name) & (ro_tab.parenttype == "Item")
            & (ro_tab.parentfield == "reorder_levels"))
        .select(it_tab.name, it_tab.variant_of, it_tab.include_item_in_manufacturing,
            it_tab.is_purchase_item, it_tab.lead_time_days, it_tab.valuation_rate,
            Max(ro_tab.warehouse_reorder_level).as_("rol"))
        .where(it_tab.name.isin(item_names))
        .groupby(it_tab.name)
        .run(as_dict=True)
    )
    for row in rows:
        row.rol_value = flt(row.rol) * flt(row.valuation_rate)
    return rows


def get_template_lead_times(templates):
    if not templates:
        return {}
    it_tab = frappe.qb.DocType("Item")
    return dict(frappe.qb.from_(it_tab).select(it_tab.name, it_tab.lead_time_days)
        .where(it_tab.name.isin(list(templates))).run())


def get_latest_process_sheets(item_names):
    """
    Returns {item: its latest submitted Process Sheet with produced qty}
    """
    ps_tab = frappe.qb.DocType("Process Sheet")
    rows = (
        frappe.qb.from_(ps_tab)
        .select(ps_tab.name, ps_tab.production_item, ps_tab.date, ps_tab.bom_template)
        .where((ps_tab.docstatus == 1) & (ps_tab.produced_qty > 0)
            & ps_tab.production_item.isin(item_names))
        .orderby(ps_tab.production_item)
        .orderby(ps_tab.date)
        .orderby(ps_tab.name)
        .run(as_dict=True)
    )
    # The rows are in date order, so the last row of each item is its latest
    return {row.production_item: row for row in rows}


def get_job_cards(item_names, from_date, to_date):
    """
    Returns {item: [(posting date, completed qty, operation)]} of the submitted Process Job Cards
    in date order
    """
    pjc = frappe.qb.DocType("Process Job Card RIGPL")
    rows = (
        frappe.qb.from_(pjc)
        .select(pjc.production_item, pjc.posting_date, pjc.total_completed_qty, pjc.operation)
        .where((pjc.docstatus == 1) & (pjc.total_completed_qty > 0)
            & pjc.production_item.isin(item_names))
        .where((pjc.posting_date >= from_date) & (pjc.posting_date <= to_date))
        .orderby(pjc.posting_date)
        .orderby(pjc.posting_time)
        .run()
    )
    cards = {}
    for item, posting_date, qty, operation in rows:
        cards.setdefault(item, []).append((posting_date, qty, operation))
    return cards


def get_po_lines(item_names, from_date, to_date):
    po_tab = frappe.qb.DocType("Purchase Order")
    pod_tab = frappe.qb.DocType("Purchase Order Item")
    return (
        frappe.qb.from_(pod_tab)
        .join(po_tab)
        .on(pod_tab.parent == po_tab.name)
        .select(
            po_tab.name.as_("trans_name"),
            po_tab.creation,
            po_tab.transaction_date,
            po_tab.amended_from,
            pod_tab.name.as_("po_detail"),
            pod_tab.item_code,
            pod_tab.received_qty,
        )
        .where((po_tab.docstatus == 1) & (pod_tab.received_qty > 0) & pod_tab.item_code.isin(item_names))
        .where((po_tab.transaction_date >= from_date) & (po_tab.transaction_date <= to_date))
        .run(as_dict=True)
    )


def get_ps_operations(ps_names):
    """
    Returns {Process Sheet: [operation names in the order of the operations table]}
    """
    bop = frappe.qb.DocType("BOM Operation")
    operations = {}
    for chunk in chunks(ps_names):
        rows = (
            frappe.qb.from_(bop)
            .select(bop.parent, bop.operation)
            .where((bop.parenttype == "Process Sheet") & (bop.parentfield == "operations"))
            .where(bop.parent.isin(chunk))
            .orderby(bop.parent)
            .orderby(bop.idx)
            .run(as_dict=True)
        )
        for row in rows:
            operations.setdefault(row.parent, []).append(row.operation)
    return operations


def get_lead_time_operation_flags(bom_templates):
    """
    Returns the "Don't Consider in Lead Time" flags as ({operation: flag},
    {BOM Template: {operation: sum of flags}})
    """
    op_flags = dict(frappe.get_all("Operation", fields=["name", "dont_consider_in_lead_time"],
        as_list=True))
    bt_flags = {}
    bom_templates = [bt for bt in bom_templates if bt]
    if bom_templates:
        bop = frappe.qb.DocType("BOM Operation")
        rows = (
            frappe.qb.from_(bop)
            .select(bop.parent, bop.operation, Sum(bop.dont_consider_in_lead_time))
            .where((bop.parenttype == "BOM Template RIGPL") & bop.parent.isin(bom_templates))
            .groupby(bop.parent, bop.operation)
            .run()
        )
        for parent, operation, flag in rows:
            bt_flags.setdefault(parent, {})[operation] = flag
    return op_flags, bt_flags


def get_so_to_dn_days(item_names, to_date=None):
    """
    Returns {item: (delivered qty, P90 days, % of qty delivered more than 2 days after the Sales
    Order)} for the Delivery Notes of the last 12 months. It shows when the stock was not there.
    """
    to_date = getdate(to_date or nowdate())
    dn = frappe.qb.DocType("Delivery Note")
    dni = frappe.qb.DocType("Delivery Note Item")
    so = frappe.qb.DocType("Sales Order")
    soi = frappe.qb.DocType("Sales Order Item")
    lines = {}
    for chunk in chunks(item_names):
        rows = (
            frappe.qb.from_(dni)
            .join(dn).on(dn.name == dni.parent)
            .join(soi).on(soi.name == dni.so_detail)
            .join(so).on(so.name == soi.parent)
            .select(dni.item_code, so.transaction_date, dn.posting_date, dni.stock_qty)
            .where((dn.docstatus == 1) & (so.docstatus == 1) & dni.item_code.isin(chunk))
            .where((dn.posting_date > add_months(to_date, -12)) & (dn.posting_date <= to_date))
            .run()
        )
        for item, so_date, dn_date, qty in rows:
            lines.setdefault(item, []).append((max((dn_date - so_date).days, 0), flt(qty)))
    result = {}
    for item, item_lines in lines.items():
        total = sum(qty for _days, qty in item_lines)
        late = sum(qty for days, qty in item_lines if days > 2)
        result[item] = (total, percentile([days for days, _qty in item_lines], 0.9),
            100 * late / total if total else 0)
    return result
