# -*- coding: utf-8 -*-
# Copyright (c) 2020, Rohit Industries Group Pvt Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
import time
from frappe.utils import cint, flt, fmt_money
from rohit_common.utils.background_doc_processing import enqueue_once
from ...utils.batch_write_utils import read_preview_csv, write_preview_csv
from ...utils.item_attribute_utils import chunks
from ...utils.lead_time_utils import get_items_lead_time
from ...utils.other_utils import auto_round_down
from ...utils.stock_utils import compute_rol_for_items, get_abc_cuts, get_items_for_rol, \
    get_roq_from_rol, round_roq, set_item_reorder_levels

PREVIEW_FILE = "rol_preview.csv"
# Calculated: the method of the guide without any limit of the settings. Applied: what the job
# saves, after the change limits and the Minimum ROL Value of RIGPL Settings.
PREVIEW_HEADER = ["Item Code", "Description", "Variant of", "Existing ROL", "Existing ROQ",
    "Calculated ROL", "Calculated ROQ", "Applied ROL", "Applied ROQ", "Basis"]


def enqueue_rol_job():
    enqueue_once("rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_reorder.execute", queue="long", timeout=21600)


def execute(dry_run=0, apply_preview=0):
    """
    Sets the Re Order Level of all items which are not made to order, with the method of
    docs/user/reorder_level.md.
    - dry_run: nothing is saved. All items go to rol_preview.csv in the site folder, by existing ROL
      value, with the existing, the calculated and the applied ROL and ROQ.
    - apply_preview: saves the Applied ROL of each row of rol_preview.csv that differs from the
      Existing ROL. Delete the rows that are not approved first. A row is skipped when the ROL of
      the item changed after the dry run.
    """
    st_time = time.time()
    if cint(apply_preview):
        return apply_rol_preview()
    error_items, preview = [], []
    item_list = frappe.db.sql("""SELECT it.name, it.description, it.variant_of,
    IFNULL(rol.warehouse_reorder_level, 0) as rol_qty,
    it.valuation_rate, (IFNULL(rol.warehouse_reorder_level, 0) * it.valuation_rate) as rol_value
    FROM `tabItem` it
    LEFT JOIN `tabItem Reorder` rol ON it.name = rol.parent AND rol.parentfield = 'reorder_levels'
        AND rol.parenttype = 'Item'
    WHERE it.has_variants = 0 AND it.disabled = 0 AND it.made_to_order = 0
    AND it.variant_of IS NOT NULL
    ORDER BY rol_value DESC, it.valuation_rate DESC, rol.warehouse_reorder_level DESC,
    it.name""", as_dict=1)
    item_info = {it.name: it for it in item_list}
    names = list(dict.fromkeys(it.name for it in item_list))
    print(f"Total Items to be Checked = {len(names)}")
    # Read once for all items: the lead time variation and the ABC classes
    lead_times = get_items_lead_time(names)
    abc_cuts = get_abc_cuts()
    print(f"Lead Times and ABC read in {int(time.time() - st_time)} seconds")
    sno, changes = 0, 0
    # Each chunk is read with a fixed number of queries, written in one go and committed
    for chunk in chunks(names):
        items = get_items_for_rol(chunk)
        calculated = {}
        new_rols = compute_rol_for_items(items, lead_times=lead_times, abc_cuts=abc_cuts,
            calculated=calculated)
        item_rols = []
        for itm in items:
            sno += 1
            ex_rol = itm.existing_rol
            new_rol, basis, ch_type = new_rols[itm.name]
            if cint(dry_run):
                preview.append(get_preview_row(itm, item_info[itm.name], calculated, new_rol, basis))
                continue
            if new_rol != ex_rol:
                print(f"{sno}. Changing ROL for {itm.name} from {ex_rol} to New ROL= {new_rol} with "
                    f"Value Difference = {fmt_money(int(new_rol - ex_rol) * itm.valuation_rate)} "
                    f"with {ch_type} Type Change Based on {basis}")
                item_rols.append((itm, new_rol))
        if cint(dry_run):
            print(f"Checked {sno} Items, Time Elapsed = {int(time.time() - st_time)}")
            continue
        skipped = set_item_reorder_levels(item_rols)
        error_items += skipped
        changes += len(item_rols) - len(skipped)
        frappe.db.commit()
        print(f"Committing Changes to Database after {changes}, Total Time Elapsed = "
            f"{int(time.time() - st_time)}")

    if cint(dry_run):
        print_rol_preview(preview, len(names))
    if error_items:
        print(f"Unable to save Below Items since they have no Default Warehouse:\n\n {error_items}")

    tot_time = int(time.time() - st_time)
    print(f"Total Time Taken {tot_time} seconds")


def get_preview_row(itm, info, calculated, applied_rol, basis):
    """
    Returns the preview row of an item: the existing ROL and ROQ, the calculated ones without the
    limits of the settings, and the applied ones that the job saves
    """
    existing_roq = flt(itm.reorder_rows[0].warehouse_reorder_qty) if itm.reorder_rows else 0
    calc_rol = auto_round_down(flt(calculated.get(itm.name)))
    return [itm.name, info.description, info.variant_of, flt(itm.existing_rol), existing_roq,
        calc_rol, round_roq(calc_rol), applied_rol,
        get_roq_from_rol(itm, applied_rol) if applied_rol else 0, basis]


def print_rol_preview(preview, total_items):
    """
    Saves the dry run to rol_preview.csv in the site folder, in the order of the existing ROL
    value, and prints a summary
    """
    path = write_preview_csv(PREVIEW_FILE, PREVIEW_HEADER, preview)
    changed = [row for row in preview if row[7] != row[3]]
    print(f"\nDRY RUN, nothing is saved. {len(changed)} of {total_items} Items would change: "
        f"{sum(1 for row in changed if row[7] > row[3])} up, "
        f"{sum(1 for row in changed if row[7] < row[3])} down.")
    print("Biggest changes of the applied ROL:")
    for row in sorted(changed, key=lambda row: abs(row[7] - row[3]), reverse=True)[:20]:
        print(f"  {row[0]}: ROL {row[3]} -> applied {row[7]}, calculated {row[5]} ({row[9]})")
    print(f"All items are in {path}. Delete the rows which are not approved, then run with "
        f"apply_preview=1")


def apply_rol_preview():
    """
    Saves the Applied ROL of the rows of rol_preview.csv that differ from the Existing ROL, when the
    existing ROL of the item is still the Existing ROL of the row
    """
    rows = {row["Item Code"]: row for row in read_preview_csv(PREVIEW_FILE)
        if flt(row["Applied ROL"]) != flt(row["Existing ROL"])}
    item_rols, stale = [], []
    for itm in get_items_for_rol(list(rows)):
        row = rows[itm.name]
        if flt(itm.existing_rol) != flt(row["Existing ROL"]):
            stale.append(itm.name)
            continue
        item_rols.append((itm, flt(row["Applied ROL"])))
    error_items, changes = [], 0
    for start in range(0, len(item_rols), 1000):
        batch = item_rols[start:start + 1000]
        skipped = set_item_reorder_levels(batch)
        error_items += skipped
        changes += len(batch) - len(skipped)
        frappe.db.commit()
    print(f"Applied {changes} ROLs from {PREVIEW_FILE}.")
    if stale:
        print(f"Skipped {len(stale)} Items whose ROL changed after the dry run: {stale[:50]}")
    if error_items:
        print(f"Unable to save Below Items since they have no Default Warehouse:\n\n {error_items}")
