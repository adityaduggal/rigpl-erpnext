# -*- coding: utf-8 -*-
# Copyright (c) 2021, Rohit Industries Group Pvt. Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import time
from collections import Counter
import frappe
from frappe.utils import cint, flt
from rohit_common.utils.background_doc_processing import enqueue_once
from ...utils.batch_write_utils import bulk_set_values, read_preview_csv, write_preview_csv
from ...utils.item_attribute_utils import chunks
from ...utils.lead_time_utils import get_items_lead_time

PREVIEW_FILE = "lead_time_preview.csv"
PREVIEW_HEADER = ["Item", "Template", "ROL", "ROL Value", "Old Lead Time", "New Lead Time", "Change",
    "Source", "Based On", "Window Months", "Lots", "Flow Days", "Gap Days", "P50 Days", "P90 Days",
    "Template Min", "Template Prior", "Template Max"]


def enqueue_job():
    enqueue_once("rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_calculate_lead_times.execute", queue="long", timeout=14400)


def execute(dry_run=0, apply_preview=0):
    """
    Sets the Lead Time Days of all enabled variants which are not made to order, with the method of
    docs/user/reorder_level.md.
    - dry_run: nothing is saved. The changes go to lead_time_preview.csv in the site folder.
    - apply_preview: saves the New Lead Time of each row of lead_time_preview.csv. Delete the rows
      that are not approved first. A row is skipped when the lead time of the item changed after
      the dry run.
    """
    st_time = time.time()
    if cint(apply_preview):
        return apply_lead_time_preview()
    item_list = frappe.db.sql("""SELECT it.name, it.lead_time_days FROM `tabItem` it
        WHERE it.has_variants = 0 AND it.disabled = 0 AND it.made_to_order = 0
        AND it.variant_of IS NOT NULL ORDER BY it.name""", as_dict=1)
    old_lead_times = {itm.name: cint(itm.lead_time_days) for itm in item_list}
    print(f"Total Items to be Checked = {len(old_lead_times)}")
    lead_times = get_items_lead_time(list(old_lead_times))
    changed = {name: ldt.lead_time for name, ldt in lead_times.items()
        if ldt.lead_time != old_lead_times[name]}
    print(f"Lead Times calculated in {int(time.time() - st_time)} seconds, {len(changed)} to change")
    if cint(dry_run):
        rows = [get_preview_row(lead_times[name], old_lead_times[name]) for name in changed]
        rows.sort(key=lambda row: row[3], reverse=True)
        path = write_preview_csv(PREVIEW_FILE, PREVIEW_HEADER, rows)
        print_summary(lead_times, old_lead_times, changed, path)
        return

    changes = 0
    # Each chunk is written in one go and committed
    for chunk in chunks(list(changed)):
        changes += len(bulk_set_values("Item", "lead_time_days", {name: changed[name] for name in chunk},
            old_lead_times))
        frappe.db.commit()
    print(f"Total Items Changed = {changes} and Total Time Taken {int(time.time() - st_time)} seconds")


def get_preview_row(ldt, old):
    return [ldt.item_name, ldt.template, ldt.rol, round(flt(ldt.rol_value)), old, ldt.lead_time,
        ldt.lead_time - old, ldt.source, ldt.based_on, ldt.window, ldt.lots, rounded(ldt.flow),
        rounded(ldt.gap), ldt.p50, ldt.p90, ldt.t_min, rounded(ldt.prior), rounded(ldt.t_max)]


def rounded(value):
    return None if value is None else round(flt(value), 1)


def print_summary(lead_times, old_lead_times, changed, path):
    up = sum(1 for name, new in changed.items() if new > old_lead_times[name])
    print(f"\nDRY RUN, nothing is saved. {len(changed)} of {len(lead_times)} Items would change: "
        f"{up} up, {len(changed) - up} down.")
    print("Items by source:", dict(Counter(ldt.source for ldt in lead_times.values())))
    print("Biggest changes:")
    for name in sorted(changed, key=lambda n: abs(changed[n] - old_lead_times[n]), reverse=True)[:20]:
        ldt = lead_times[name]
        print(f"  {name}: {old_lead_times[name]} -> {ldt.lead_time} days ({ldt.source})")
    print(f"All changes are in {path}. Delete the rows which are not approved, then run with "
        f"apply_preview=1")


def apply_lead_time_preview():
    rows = read_preview_csv(PREVIEW_FILE)
    names = [row["Item"] for row in rows]
    current = {}
    for chunk in chunks(names):
        current.update(dict(frappe.get_all("Item", filters={"name": ["in", chunk]},
            fields=["name", "lead_time_days"], as_list=True)))
    new, stale = {}, []
    for row in rows:
        name = row["Item"]
        if name not in current or cint(current[name]) != cint(row["Old Lead Time"]):
            stale.append(name)
            continue
        new[name] = max(cint(row["New Lead Time"]), 1)
    changes = 0
    for chunk in chunks(list(new)):
        changes += len(bulk_set_values("Item", "lead_time_days", {name: new[name] for name in chunk},
            {name: cint(current[name]) for name in chunk}))
        frappe.db.commit()
    print(f"Applied {changes} Lead Times from {PREVIEW_FILE}.")
    if stale:
        print(f"Skipped {len(stale)} Items whose lead time changed after the dry run: {stale[:50]}")
