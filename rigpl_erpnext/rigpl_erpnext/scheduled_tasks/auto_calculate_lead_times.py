# -*- coding: utf-8 -*-
# Copyright (c) 2021, Rohit Industries Group Pvt. Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import time
import frappe
from frappe.utils import cint
from rohit_common.utils.background_doc_processing import enqueue_once
from ...utils.batch_write_utils import bulk_set_values
from ...utils.item_attribute_utils import chunks
from ...utils.lead_time_utils import get_items_lead_time


def enqueue_job():
    enqueue_once("rigpl_erpnext.rigpl_erpnext.scheduled_tasks.auto_calculate_lead_times.execute", queue="long", timeout=14400)


def execute():
    """
    Sets only the Lead Time Days of all enabled variants which are not made to order, with the
    method of docs/user/reorder_level.md. The quarterly job auto_reorder.execute sets the lead
    times and then the ROL: run this only to update the lead times alone. To check the changes
    first, use the review workbook of auto_reorder.execute(dry_run=1).
    """
    st_time = time.time()
    old_lead_times = get_review_items()
    print(f"Total Items to be Checked = {len(old_lead_times)}")
    lead_times = get_items_lead_time(list(old_lead_times))
    changed = {name: ldt.lead_time for name, ldt in lead_times.items()
        if ldt.lead_time != old_lead_times[name]}
    changes = 0
    # Each chunk is written in one go and committed
    for chunk in chunks(list(changed)):
        changes += len(bulk_set_values("Item", "lead_time_days", {name: changed[name] for name in chunk},
            old_lead_times))
        frappe.db.commit()
    print(f"Total Items Changed = {changes} and Total Time Taken {int(time.time() - st_time)} seconds")


def get_review_items():
    """
    Returns {item: Lead Time Days} of the enabled variants which are not made to order
    """
    rows = frappe.db.sql("""SELECT it.name, it.lead_time_days FROM `tabItem` it
        WHERE it.has_variants = 0 AND it.disabled = 0 AND it.made_to_order = 0
        AND it.variant_of IS NOT NULL ORDER BY it.name""", as_dict=1)
    return {row.name: cint(row.lead_time_days) for row in rows}
