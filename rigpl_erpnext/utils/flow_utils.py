# -*- coding: utf-8 -*-
# Copyright (c) 2026, Rohit Industries Group Pvt. Ltd. and contributors
# For license information, please see license.txt
"""
Flow time of a process from its start and end events, with Little's law. Use it for any process
where a qty starts and later ends: production (first to last job card), purchase (Purchase Order
to Purchase Receipt), sales (Sales Order to Delivery Note), stock (receipt to issue).

Events are [(date, qty)] in date order. Little's law: L = λ x W. The average qty in the process
(L, the work in process) is the throughput (λ, qty per day) times the average time in the process
(W, days). See docs/user/reorder_level.md.
"""

from __future__ import unicode_literals
import statistics
import frappe
from frappe.utils import flt, getdate

# 100 shares of the cumulative qty, at the middle of each 1%
SHARES = [(idx + 0.5) / 100 for idx in range(100)]
# (P90 - P50) / Z_P90 is the standard deviation of normal data
Z_P90 = 1.2816


def littles_law_time(average_wip, throughput):
    """
    Returns W = L / λ: the average days in the process from the average qty in it and the qty
    that leaves it each day. 0 when nothing leaves.
    """
    return flt(average_wip) / flt(throughput) if flt(throughput) > 0 else 0


def littles_law_wip(throughput, flow_time):
    """
    Returns L = λ x W: the average qty in the process from the qty that leaves it each day and the
    average days in it. Use it to size a buffer, for example the stock that covers a lead time.
    """
    return flt(throughput) * flt(flow_time)


def get_throughput(end_events, from_date, to_date):
    """
    Returns λ: the qty that left the process each day in the period
    """
    days = max((getdate(to_date) - getdate(from_date)).days, 1)
    return sum(flt(qty) for dt, qty in end_events
        if getdate(from_date) <= getdate(dt) < getdate(to_date)) / days


def get_average_wip(start_events, end_events, from_date, to_date, normalize=False):
    """
    Returns L: the average of (cumulative started qty - cumulative ended qty) over the days of the
    period, which is the area between the two cumulative curves divided by the days. With
    normalize, each curve is a share of its own total, so a qty that leaves the process on the way
    (scrap, moved to other items) does not count as waiting. The result is then a share of the
    total, not a qty.
    """
    from_date, to_date = getdate(from_date), getdate(to_date)
    days = max((to_date - from_date).days, 1)
    start_total = sum(flt(qty) for _dt, qty in start_events) if normalize else 1
    end_total = sum(flt(qty) for _dt, qty in end_events) if normalize else 1
    if not start_total or not end_total:
        return 0
    started = get_daily_cumulative(start_events, from_date, days)
    ended = get_daily_cumulative(end_events, from_date, days)
    return sum(start / start_total - end / end_total for start, end in zip(started, ended)) / days


def get_daily_cumulative(events, from_date, days):
    """
    Returns the cumulative qty at the end of each day of the period, with the qty before it
    """
    daily = [0.0] * days
    before = 0.0
    for dt, qty in events:
        idx = (getdate(dt) - from_date).days
        if idx < 0:
            before += flt(qty)
        elif idx < days:
            daily[idx] += flt(qty)
    cumulative, total = [], before
    for qty in daily:
        total += qty
        cumulative.append(total)
    return cumulative


def get_share_dates(events, shares=SHARES):
    """
    Returns the date when the cumulative qty of the events reaches each share of their total
    """
    total = sum(flt(qty) for _dt, qty in events)
    dates, idx, cum = [], 0, flt(events[0][1])
    for share in shares:
        while cum < share * total and idx < len(events) - 1:
            idx += 1
            cum += flt(events[idx][1])
        dates.append(getdate(events[idx][0]))
    return dates


def get_flow_delays(start_events, end_events, max_days=None, shares=SHARES):
    """
    Returns the days between the dates when the start and the end events reach the same share of
    their own totals, each at least 1 and at most max_days. This is the horizontal distance
    between the two cumulative flow curves. Matching shares, not quantities, keeps the delays
    right when part of the qty leaves the process on the way.
    """
    if not start_events or not end_events:
        return []
    starts, ends = get_share_dates(start_events, shares), get_share_dates(end_events, shares)
    delays = [max((end - start).days + 1, 1) for start, end in zip(starts, ends)]
    return [min(days, max_days) for days in delays] if max_days else delays


def get_flow_time(start_events, end_events, max_days=None):
    """
    Returns frappe._dict(mean, p50, p90, sigma, delays) of the flow delays, or None without
    events. The mean is the average time in the process (W of Little's law).
    """
    delays = get_flow_delays(start_events, end_events, max_days)
    return summarize_days(delays) if delays else None


def summarize_days(days):
    """
    Returns frappe._dict(mean, p50, p90, sigma, delays) of a list of days. sigma is
    (P90 - P50) / 1.2816, a standard deviation that one long delay does not change much.
    """
    p50, p90 = percentile(days, 0.5), percentile(days, 0.9)
    return frappe._dict(mean=statistics.mean(days), p50=p50, p90=p90,
        sigma=max(p90 - p50, 0) / Z_P90, delays=days)


def percentile(values, share):
    """
    Returns the value at the share of the sorted values (nearest rank)
    """
    values = sorted(values)
    return values[min(int(share * len(values)), len(values) - 1)]
