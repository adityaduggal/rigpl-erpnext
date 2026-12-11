# -*- coding: utf-8 -*-
# Copyright (c) 2020, Rohit Industries Group Pvt Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
import time
from frappe.utils import cint, flt, fmt_money
from rohit_common.utils.background_doc_processing import enqueue_once
from ...utils.batch_write_utils import NARROW_COLUMN_WIDTH, RUPEE_FORMAT, WIDE_COLUMN_WIDTH, bulk_set_values, \
    read_preview_sheet, write_preview_workbook
from ...utils.item_attribute_utils import chunks
from ...utils.lead_time_utils import get_items_lead_time
from ...utils.other_utils import auto_round_down
from ...utils.stock_utils import compute_rol_for_items, get_abc_cuts, get_items_for_rol, \
    get_roq_from_rol, has_new_roq, set_item_reorder_levels

REVIEW_FILE = "lead_time_rol_review.xlsx"
ITEMS_SHEET = "Items"
INSTRUCTIONS_SHEET = "Instructions"
# Calculated: the method of the guide without any limit of the settings. With Settings Limits:
# after the change limits and the Minimum ROL Value of RIGPL Settings. Applied: what the apply
# step saves, also after the ROL Dead Band %.
ITEMS_HEADER = ["Item Code", "Description", "Variant of", "Existing Lead Time",
    "Calculated Lead Time", "Existing ROL", "Existing ROQ", "Calculated ROL", "Calculated ROQ",
    "Calculated ROL with Settings Limits", "Applied ROL", "Applied ROQ", "ROL Basis", "Lead Time Source", "Lead Time Based On",
    "Window Months", "Lots", "Flow Days", "Gap Days", "P50 Days", "P90 Days", "Template Min",
    "Template Prior", "Template Max", "Valuation Rate", "Existing ROL Value", "Is Sales Item",
    "Is Purchase Item", "Include in Manufacturing", "ROL Value Difference"]
ITEMS_LAYOUT = {
    "freeze": "J2",
    "widths": {"Item Code": 16.31, "Description": 36.65, "Variant of": 26.23,
        "Existing Lead Time": 10.08, "Calculated Lead Time": 10.08, "Existing ROL": 9.33,
        "Existing ROQ": 9.43, "Calculated ROL": 7.58, "Calculated ROQ": 9.86,
        "Calculated ROL with Settings Limits": 10.08, "Applied ROL": 6.61,
        "Applied ROQ": 8.34, "ROL Basis": 24.07, "Lead Time Source": 11.7,
        "Lead Time Based On": 14.41, "Window Months": 8.17, "Lots": 8.17, "Flow Days": 8.17,
        "Gap Days": 8.17, "P50 Days": 8.17, "P90 Days": 8.17, "Template Min": 8.17,
        "Template Prior": 8.17, "Template Max": 8.17, "Valuation Rate": 11.64,
        "Existing ROL Value": 12.61, "Is Sales Item": NARROW_COLUMN_WIDTH,
        "Is Purchase Item": NARROW_COLUMN_WIDTH, "Include in Manufacturing": NARROW_COLUMN_WIDTH,
        "ROL Value Difference": WIDE_COLUMN_WIDTH},
    "number_formats": {"Valuation Rate": RUPEE_FORMAT, "Existing ROL Value": RUPEE_FORMAT,
        "ROL Value Difference": RUPEE_FORMAT},
}
APPLY_COMMAND = ("bench --site <site> execute rigpl_erpnext.rigpl_erpnext.scheduled_tasks."
    "auto_reorder.execute --kwargs '{\"apply_preview\": 1}'")
INSTRUCTIONS = [
    "Lead Time and Re Order Level review",
    "This workbook is a dry run. Nothing is saved yet. The method is in the guide Lead Time and "
    "Re Order Level (button Lead Time and ROL Help on the Item form and the ROL reports).",
    "",
    "How to review and apply",
    "1. Open the sheet Items. The items with the highest Existing ROL Value are first.",
    "2. Compare Existing Lead Time with Calculated Lead Time, and Existing ROL with Applied ROL.",
    "3. Delete the row of each item whose change you do not approve. A deleted row changes nothing "
    "for that item, for the lead time and for the ROL.",
    "4. For a bigger change than the limits of RIGPL Settings allow, type the value you want in "
    "Applied ROL (for example the Calculated ROL) or in Calculated Lead Time. The apply step saves "
    "these 2 columns as they are, and the Applied ROQ, which you can also change. Do not change "
    "the other values. Do not rename the sheet or the columns.",
    "5. Save the workbook as " + REVIEW_FILE + " in the site folder, in the same place.",
    "6. Run: " + APPLY_COMMAND,
    "7. The apply step saves the lead times first, then the ROL and ROQ. It skips an item whose "
    "lead time or ROL changed after the dry run, and prints the skipped items.",
    "",
    "Columns of the sheet Items",
    "Existing Lead Time, Existing ROL, Existing ROQ: the values of the item now.",
    "Calculated Lead Time: the lead time that the apply step saves.",
    "Calculated ROL, Calculated ROQ: the result of the method, without any limit of RIGPL "
    "Settings. The ROL uses the Calculated Lead Time. The ROQ is the demand of the ROQ Months of "
    "Demand of the ABC class.",
    "Calculated ROL with Settings Limits: the Calculated ROL after the change limits of RIGPL "
    "Settings (ROL Value Percentages, ROL Qty Percentages, Max ROL Fluctuation) and the Minimum "
    "ROL Value.",
    "Applied ROL, Applied ROQ: the values that the apply step saves. The Applied ROL is the "
    "Calculated ROL with Settings Limits, or the Existing ROL when the change is within the ROL "
    "Dead Band % (the ROL Basis then ends with within Dead Band).",
    "ROL Basis: the steps of the ROL: the class from the orders and consumption entries (sales "
    "items) or from the consumption or receipt entries (other items), demand pattern, ABC and XYZ "
    "class, service level, formula, lead time and months of data.",
    "Lead Time Based On: for an item that is both manufactured and purchased, the source with "
    "more qty per month.",
    "Lead Time Source: Measured, Template, Bulk Entry (job cards entered together), Raised to "
    "Minimum (90% of the template Lead Time Days) or Cut to Template Max.",
    "Lead Time Based On: Process Job Card (manufactured) or Purchase Order (purchased).",
    "Window Months, Lots: the months of data (12 or 24) and the number of lots in them.",
    "Flow Days, Gap Days: the time from the first to the last counted operation, and from there to "
    "the last operation (median of the template).",
    "P50 Days, P90 Days: the median and the 90th percentile of the flow time.",
    "Template Min, Template Prior, Template Max: the Lead Time Days of the template, the median and "
    "the P90 of its most used variants.",
    "Is Sales Item, Is Purchase Item, Include in Manufacturing: the flags of the item (1 = yes).",
    "ROL Value Difference: (Applied ROL - Existing ROL) x Valuation Rate.",
]


def enqueue_rol_job():
    enqueue_once("rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_reorder.execute", queue="long", timeout=21600)


def execute(dry_run=0, apply_preview=0):
    """
    Sets the Lead Time Days and then the Re Order Level of all items which are not made to order,
    with the method of docs/user/reorder_level.md. The quarterly job runs it without arguments: the
    ROL changes stay within the limits of RIGPL Settings.
    - dry_run: nothing is saved. lead_time_rol_review.xlsx in the site folder gets all items, by
      existing ROL value, with their lead time and their existing, calculated and applied ROL and
      ROQ. The ROL uses the calculated lead time, and a sheet has the instructions.
    - apply_preview: saves the lead times and the applied ROL of the rows of the workbook. Delete
      the rows that are not approved first.
    """
    st_time = time.time()
    if cint(apply_preview):
        return apply_review()
    dry_run = cint(dry_run)
    error_items, review = [], []
    item_list = frappe.db.sql("""SELECT it.name, it.description, it.variant_of, it.is_sales_item,
    it.is_purchase_item, it.include_item_in_manufacturing,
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
    # Read once for all items: the lead times and the ABC classes
    lead_times = get_items_lead_time(names)
    abc_cuts = get_abc_cuts()
    print(f"Lead Times and ABC read in {int(time.time() - st_time)} seconds")
    sno, changes = 0, 0
    # Each chunk is read with a fixed number of queries, written in one go and committed
    for chunk in chunks(names):
        items = get_items_for_rol(chunk)
        existing_lead_times = {itm.name: cint(itm.lead_time_days) for itm in items}
        # The ROL uses the new lead time, which the run saves first (the review shows both)
        for itm in items:
            itm.lead_time_days = lead_times[itm.name].lead_time
        if not dry_run:
            changes += save_lead_times({itm.name: itm.lead_time_days for itm in items},
                existing_lead_times)
        calculated, limited = {}, {}
        new_rols = compute_rol_for_items(items, lead_times=lead_times, abc_cuts=abc_cuts,
            calculated=calculated, limited=limited)
        item_rols = []
        for itm in items:
            sno += 1
            ex_rol = itm.existing_rol
            new_rol, basis, ch_type = new_rols[itm.name]
            if dry_run:
                review.append(get_review_row(itm, item_info[itm.name], lead_times[itm.name],
                    existing_lead_times[itm.name], calculated.get(itm.name), limited.get(itm.name),
                    new_rol, basis))
                continue
            if new_rol != ex_rol:
                print(f"{sno}. Changing ROL for {itm.name} from {ex_rol} to New ROL= {new_rol} with "
                    f"Value Difference = {fmt_money(int(new_rol - ex_rol) * itm.valuation_rate)} "
                    f"with {ch_type} Type Change Based on {basis}")
                item_rols.append((itm, new_rol))
            elif has_new_roq(itm, new_rol):
                item_rols.append((itm, new_rol))
        if dry_run:
            print(f"Checked {sno} Items, Time Elapsed = {int(time.time() - st_time)}")
            continue
        skipped = set_item_reorder_levels(item_rols)
        error_items += skipped
        changes += len(item_rols) - len(skipped)
        frappe.db.commit()
        print(f"Committing Changes to Database after {changes} lead time and ROL changes, Total "
            f"Time Elapsed = {int(time.time() - st_time)}")

    if dry_run:
        write_review(review)
    if error_items:
        print(f"Unable to save Below Items since they have no Default Warehouse:\n\n {error_items}")

    tot_time = int(time.time() - st_time)
    print(f"Total Time Taken {tot_time} seconds")


def save_lead_times(new, old):
    """
    Saves the Lead Time Days {item: days} that differ from old {item: days}. Returns the number
    saved. The caller commits.
    """
    changed = {name: max(cint(days), 1) for name, days in new.items() if cint(days) != old.get(name)}
    if not changed:
        return 0
    return len(bulk_set_values("Item", "lead_time_days", changed, old))


def get_review_row(itm, info, ldt, existing_lead_time, calculated, limited, applied_rol, basis):
    """
    Returns the row of an item for the sheet Items, in the order of ITEMS_HEADER
    """
    existing_roq = flt(itm.reorder_rows[0].warehouse_reorder_qty) if itm.reorder_rows else 0
    calc_rol = auto_round_down(flt(calculated))
    return [itm.name, info.description, info.variant_of, existing_lead_time, ldt.lead_time,
        flt(itm.existing_rol), existing_roq, calc_rol,
        get_roq_from_rol(itm, calc_rol), flt(limited),
        applied_rol,
        get_roq_from_rol(itm, applied_rol), basis, ldt.source, ldt.based_on,
        ldt.window, ldt.lots, rounded(ldt.flow), rounded(ldt.gap), ldt.p50, ldt.p90, ldt.t_min,
        rounded(ldt.prior), rounded(ldt.t_max), flt(itm.valuation_rate),
        flt(itm.existing_rol) * flt(itm.valuation_rate), cint(info.is_sales_item),
        cint(info.is_purchase_item), cint(info.include_item_in_manufacturing),
        (flt(applied_rol) - flt(itm.existing_rol)) * flt(itm.valuation_rate)]


def rounded(value):
    return None if value is None else round(flt(value), 1)


def write_review(review):
    """
    Saves the review workbook in the site folder and prints a summary
    """
    path = write_preview_workbook(REVIEW_FILE, [
        (INSTRUCTIONS_SHEET, [[line] for line in INSTRUCTIONS]),
        (ITEMS_SHEET, [ITEMS_HEADER] + review, ITEMS_LAYOUT),
    ])
    rows = [frappe._dict(zip(ITEMS_HEADER, row)) for row in review]
    lead_changes = [row for row in rows if row["Calculated Lead Time"] != row["Existing Lead Time"]]
    rol_changes = [row for row in rows if row["Applied ROL"] != row["Existing ROL"]]
    ups = sum(1 for row in rol_changes if row["Applied ROL"] > row["Existing ROL"])
    print(f"\nDRY RUN, nothing is saved. Of {len(rows)} Items, {len(lead_changes)} lead times and "
        f"{len(rol_changes)} ROLs would change: {ups} ROLs up, {len(rol_changes) - ups} down.")
    print("Biggest changes of the applied ROL:")
    for row in sorted(rol_changes, key=lambda row: abs(row["Applied ROL"] - row["Existing ROL"]),
            reverse=True)[:20]:
        print(f"  {row['Item Code']}: ROL {row['Existing ROL']} -> applied {row['Applied ROL']}, "
            f"calculated {row['Calculated ROL']}, lead time {row['Existing Lead Time']} -> "
            f"{row['Calculated Lead Time']} ({row['ROL Basis']})")
    print(f"All items are in {path}. Read the sheet {INSTRUCTIONS_SHEET}, delete the rows which are "
        f"not approved, then run with apply_preview=1")


def apply_review():
    """
    Saves the Calculated Lead Time and then the Applied ROL of the rows of the review workbook, for
    the items whose values are still the existing values of the row
    """
    rows = {row["Item Code"]: row for row in read_preview_sheet(REVIEW_FILE, ITEMS_SHEET)}
    stale = apply_review_lead_times(rows)
    item_rols = []
    rol_rows = {name: row for name, row in rows.items()
        if flt(row["Applied ROL"]) != flt(row["Existing ROL"])
        or (flt(row["Applied ROL"]) > 0 and flt(row["Applied ROQ"]) != flt(row["Existing ROQ"]))}
    for itm in get_items_for_rol(list(rol_rows)):
        row = rol_rows[itm.name]
        if flt(itm.existing_rol) != flt(row["Existing ROL"]):
            stale.append(itm.name)
            continue
        itm.approved_roq = flt(row["Applied ROQ"])
        item_rols.append((itm, flt(row["Applied ROL"])))
    error_items, changes = [], 0
    for start in range(0, len(item_rols), 1000):
        batch = item_rols[start:start + 1000]
        skipped = set_item_reorder_levels(batch)
        error_items += skipped
        changes += len(batch) - len(skipped)
        frappe.db.commit()
    print(f"Applied {changes} ROLs from {REVIEW_FILE}.")
    if stale:
        print(f"Skipped {len(stale)} changes of Items whose value changed after the dry run: "
            f"{stale[:50]}")
    if error_items:
        print(f"Unable to save Below Items since they have no Default Warehouse:\n\n {error_items}")


def apply_review_lead_times(rows):
    """
    Saves the Calculated Lead Time of the rows where it differs from the Existing Lead Time.
    Returns the items that were skipped since their lead time changed after the dry run.
    """
    lead_rows = {name: row for name, row in rows.items()
        if cint(row["Calculated Lead Time"]) != cint(row["Existing Lead Time"])}
    current = {}
    for chunk in chunks(list(lead_rows)):
        current.update(dict(frappe.get_all("Item", filters={"name": ["in", chunk]},
            fields=["name", "lead_time_days"], as_list=True)))
    new, stale = {}, []
    for name, row in lead_rows.items():
        if name not in current or cint(current[name]) != cint(row["Existing Lead Time"]):
            stale.append(name)
            continue
        new[name] = max(cint(row["Calculated Lead Time"]), 1)
    changes = 0
    for chunk in chunks(list(new)):
        changes += len(bulk_set_values("Item", "lead_time_days", {name: new[name] for name in chunk},
            {name: cint(current[name]) for name in chunk}))
        frappe.db.commit()
    print(f"Applied {changes} Lead Times from {REVIEW_FILE}.")
    return stale
