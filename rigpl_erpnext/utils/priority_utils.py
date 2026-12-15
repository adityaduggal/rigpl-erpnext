# Copyright (c) 2026, Rohit Industries Ltd. and contributors
# For license information, please see license.txt
"""
One priority for Process Sheets, Job Cards and the stock reports (#323). The levels and the
numbers are in docs/superpowers/specs/2026-12-13-priority-helper-design.md.
"""
from typing import Dict, List, Set, Tuple

import frappe
from frappe.utils import cint, flt, getdate, now_datetime, nowdate

from ..manufacturing_rigpl.utils.batch_qty_utils import get_item_rows
from .sales_utils import get_open_so_lines
from .stock_utils import get_quantities_for_items, parse_class_values

SO_RANGE = (1, 20)
PRODUCTION_RANGE = (21, 40)
LEVEL_WIDTH = 5
PLAN, OK, OVER, NO_NEED, NO_SO = 70, 80, 85, 91, 999
DEFAULT_LIMITS = "41:0.25, 46:0.5, 51:0.75, 56:1"
DEFAULT_AGE_DAYS, DEFAULT_AGE_CAP = 30, 6
# Ready stock: WIP is left out, because it is supply of the Process Sheets
READY_FIELDS = ("finished_qty", "raw_material_qty", "dead_qty", "on_po", "on_indent")
SHEET_FIELDS = ["name", "docstatus", "status", "priority", "production_item", "quantity", "produced_qty",
    "sales_order_item", "creation"]
OPEN_SHEETS = [["docstatus", "<", 2], ["status", "is", "set"],
    ["status", "not in", ["Completed", "Short Closed", "Stopped"]]]


def get_open_sheets(items=None) -> List[frappe._dict]:
    """The open Process Sheets (Draft or Submitted), of `items` when given"""
    filters = OPEN_SHEETS + ([["production_item", "in", list(items)]] if items else [])
    return frappe.get_all("Process Sheet", filters=filters, fields=SHEET_FIELDS, order_by="creation asc")


def get_priorities(sheets) -> Tuple[Dict[str, int], Set[str]]:
    """get_process_sheet_priorities for `sheets`, with the item data read in batches"""
    item_rows = get_item_rows({sheet.production_item for sheet in sheets})
    qty_maps = get_quantities_for_items(item_rows.values())
    return get_process_sheet_priorities(sheets, item_rows, qty_maps, get_open_so_lines(list(item_rows)))


def get_sheet_priority(doc) -> int:
    """The priority of 1 Process Sheet as it is now, in the queue of the open sheets of its item"""
    sheets = [sheet for sheet in get_open_sheets([doc.production_item]) if sheet.name != doc.name]
    sheets.append(frappe._dict(name=doc.name, docstatus=doc.docstatus, production_item=doc.production_item,
        quantity=doc.quantity, produced_qty=doc.produced_qty, sales_order_item=doc.sales_order_item,
        creation=doc.creation or now_datetime()))
    priorities, _ = get_priorities(sheets)
    return priorities.get(doc.name, NO_NEED)


def get_process_sheet_priorities(sheets, item_rows, qty_maps, so_lines) -> Tuple[Dict[str, int], Set[str]]:
    """
    Returns ({Process Sheet: priority}, {Draft Process Sheets to delete}) for the open Process
    Sheets of the items. `sheets` have name, docstatus, production_item, quantity, produced_qty,
    sales_order_item and creation. `qty_maps` come from get_quantities_for_items and `so_lines`
    from get_open_so_lines.
    """
    settings = get_priority_settings()
    by_item = {}
    for sheet in sheets:
        by_item.setdefault(sheet.production_item, []).append(sheet)
    grades, to_delete = [], set()
    for item, item_sheets in by_item.items():
        itd = item_rows.get(item)
        if itd is None:
            continue
        lines = so_lines.get(item, [])
        if cint(itd.made_to_order):
            grades += [grade_made_to_order(sheet, lines) for sheet in item_sheets]
            continue
        queue = ItemQueue(qty_maps[item], lines, settings.limits)
        grades += queue.grade(item_sheets)
        to_delete |= queue.to_delete
    return rank(grades, settings), to_delete


class ItemQueue:
    """
    The supply queue of 1 stock item. Supply covers the needs in order: Sales Order qty, qty
    reserved for production, the gap to the ROL. Each lot gets the level of the position before it.
    """

    def __init__(self, qty_dict, so_lines, limits):
        self.qd = qty_dict
        self.rol = max(flt(qty_dict.re_order_level), 0)
        self.roq = (flt(qty_dict.re_order_qty) or self.rol) if self.rol else 0
        self.rate = flt(qty_dict.valuation_rate)
        self.limits = limits
        self.so_left = flt(qty_dict.on_so)
        # Oldest Sales Order first: the oldest order is covered first
        self.so_lines = sorted((with_rate(line) for line in so_lines), key=lambda line: line.so_date)
        self.position = sum(flt(qty_dict.get(field)) for field in READY_FIELDS) - self.so_left \
            - flt(qty_dict.reserved_for_prd)
        self.to_delete = set()

    def grade(self, sheets) -> List[frappe._dict]:
        if flt(self.qd.dead_qty) > 0:
            self.to_delete = {sheet.name for sheet in sheets if sheet.docstatus == 0}
            return [fixed(sheet.name, NO_NEED) for sheet in sheets if sheet.docstatus == 1]
        grades = []
        for sheet, qty in self.lots(sheets):
            if sheet.docstatus == 0 and (flt(sheet.quantity) <= 0 or self.is_over()):
                self.to_delete.add(sheet.name)
                continue
            grades.append(self.grade_lot(sheet.name, qty))
            self.position += qty
        return grades

    def lots(self, sheets):
        """(sheet, qty) in queue order: WIP of submitted sheets, left over WIP, planned, Draft."""
        sheets = sorted(sheets, key=lambda sheet: str(sheet.creation))
        submitted = [sheet for sheet in sheets if sheet.docstatus == 1]
        wip, lots = flt(self.qd.wip_qty), []
        for sheet in submitted:
            qty = min(flt(sheet.produced_qty), wip)
            if qty > 0:
                lots.append((sheet, qty))
                wip -= qty
        self.position += wip
        lots += [(sheet, flt(sheet.quantity) - flt(sheet.produced_qty)) for sheet in submitted
            if flt(sheet.quantity) > flt(sheet.produced_qty)]
        return lots + [(sheet, flt(sheet.quantity)) for sheet in sheets if sheet.docstatus == 0]

    def grade_lot(self, name, qty) -> frappe._dict:
        if self.position < 0 and self.so_left > 0:
            return self.grade_so(name, min(qty, -self.position, self.so_left))
        if self.position < 0:
            return ranked(name, PRODUCTION_RANGE, min(qty, -self.position) * self.rate)
        if not self.rol:
            return fixed(name, NO_NEED)
        for first, share in self.limits:
            if self.position < share * self.rol:
                gap = min(qty, share * self.rol - self.position)
                return ranked(name, (first, first + LEVEL_WIDTH - 1), gap * self.rate)
        if self.position < self.rol + self.roq / 2:
            return fixed(name, PLAN)
        return fixed(name, OK if self.position < self.rol + self.roq else OVER)

    def grade_so(self, name, qty) -> frappe._dict:
        """Covers `qty` of the oldest open Sales Order lines. Value = qty value x days old."""
        self.so_left -= qty
        value, age = 0, 0
        while qty > 0 and self.so_lines:
            line = self.so_lines[0]
            take = min(qty, flt(line.pending_qty))
            value += take * line.rate * days_old(line)
            age = max(age, days_old(line))
            line.pending_qty = flt(line.pending_qty) - take
            qty -= take
            if line.pending_qty <= 0:
                self.so_lines.pop(0)
        return ranked(name, SO_RANGE, value, age=age)

    def is_over(self):
        return self.rol > 0 and self.position >= self.rol + self.roq


def grade_made_to_order(sheet, so_lines) -> frappe._dict:
    line = next((line for line in so_lines if line.so_detail == sheet.sales_order_item), None)
    if line is None:
        return fixed(sheet.name, NO_SO)
    qty = min(flt(sheet.quantity), flt(line.pending_qty))
    return ranked(sheet.name, SO_RANGE, qty * with_rate(line).rate * days_old(line), age=days_old(line))


def rank(grades, settings) -> Dict[str, int]:
    """
    Returns {name: priority}. In each range the highest value gets the first number, by
    percentile, so the steps need no currency. Sales Orders older than the age cap days rank
    inside 1 to the age cap. A sheet with more lots gets its best number.
    """
    aged_span = (SO_RANGE[0], settings.age_cap)
    groups = {}
    for grade in grades:
        span = aged_span if grade.span == SO_RANGE and grade.age >= settings.age_days else grade.span
        groups.setdefault(span, []).append(grade)
    priorities = {}
    for span, members in groups.items():
        members.sort(key=lambda grade: -grade.value)
        for index, grade in enumerate(members):
            priority = span[0] + index * (span[1] - span[0] + 1) // len(members) if span[1] else span[0]
            priorities[grade.name] = min(priority, priorities.get(grade.name, priority))
    return priorities


def get_priority_settings() -> frappe._dict:
    def get(field):
        return frappe.get_cached_value("RIGPL Settings", "RIGPL Settings", field)

    limits = parse_class_values(get("priority_level_limits") or DEFAULT_LIMITS)
    return frappe._dict(
        limits=sorted(((cint(first), share) for first, share in limits.items()), key=lambda pair: pair[1]),
        age_days=cint(get("so_priority_age_days")) or DEFAULT_AGE_DAYS,
        age_cap=cint(get("so_priority_age_cap")) or DEFAULT_AGE_CAP,
    )


def ranked(name, span, value, age=0):
    return frappe._dict(name=name, span=span, value=flt(value), age=age)


def fixed(name, priority):
    return frappe._dict(name=name, span=(priority, 0), value=0, age=0)


def with_rate(line):
    """A copy of a get_open_so_lines row with the rate of its pending qty"""
    pending = flt(line.pending_qty)
    return frappe._dict(line, rate=flt(line.balance_amt) / pending if pending else 0)


def days_old(line):
    return (getdate(nowdate()) - getdate(line.so_date)).days + 1
