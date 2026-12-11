# -*- coding: utf-8 -*-
# Copyright (c) 2021, Rohit Industries Group Pvt. Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from .item_attribute_utils import chunks


def get_base_po_creation(po_rows):
    """
    Returns {Purchase Order: creation of its first version} for the amended Purchase Orders, like
    get_base_doc but one query for each level of amendments
    """
    po_tab = frappe.qb.DocType("Purchase Order")
    amended_from = {row.trans_name: row.amended_from for row in po_rows}
    to_read = {name for name in amended_from.values() if name and name not in amended_from}
    while to_read:
        rows = (
            frappe.qb.from_(po_tab)
            .select(po_tab.name, po_tab.amended_from)
            .where(po_tab.name.isin(list(to_read)))
            .run()
        )
        amended_from.update(dict(rows))
        # A missing Purchase Order ends the chain
        amended_from.update({name: None for name in to_read if name not in amended_from})
        to_read = {name for name in amended_from.values() if name and name not in amended_from}

    base_po = {}
    for row in po_rows:
        name = row.trans_name
        while amended_from.get(name):
            name = amended_from[name]
        if name != row.trans_name:
            base_po[row.trans_name] = name
    creation = {}
    if base_po:
        creation = dict(
            frappe.qb.from_(po_tab)
            .select(po_tab.name, po_tab.creation)
            .where(po_tab.name.isin(list(set(base_po.values()))))
            .run()
        )
    return {name: creation.get(base) for name, base in base_po.items()}


def get_grn_for_po_items(po_detail_names):
    """
    Returns {Purchase Order Item: submitted GRN rows ordered by posting date}
    """
    pr_tab = frappe.qb.DocType("Purchase Receipt")
    pri_tab = frappe.qb.DocType("Purchase Receipt Item")
    grn_by_pod = {}
    for chunk in chunks(po_detail_names):
        rows = (
            frappe.qb.from_(pri_tab)
            .join(pr_tab)
            .on(pr_tab.name == pri_tab.parent)
            .select(
                pr_tab.name.as_("sub_trans_name"),
                pr_tab.posting_date.as_("sub_trans_date"),
                pri_tab.qty.as_("sub_trans_qty"),
                pri_tab.purchase_order_item,
            )
            .where(pri_tab.purchase_order_item.isin(chunk) & (pr_tab.docstatus == 1))
            .orderby(pr_tab.posting_date)
            .orderby(pr_tab.posting_time)
            .run(as_dict=True)
        )
        for row in rows:
            grn_by_pod.setdefault(row.purchase_order_item, []).append(row)
    return grn_by_pod
