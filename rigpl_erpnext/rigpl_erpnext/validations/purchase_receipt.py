#  Copyright (c) 2021. Rohit Industries Group Private Limited and Contributors.
#  For license information, please see license.txt
# -*- coding: utf-8 -*-
from __future__ import unicode_literals
import frappe
from rohit_common.rohit_common.validations.sales_invoice import check_validated_gstin
from ...manufacturing_rigpl.utils.job_card_utils import get_next_job_card, update_job_card_qty_available
from ...utils.item_attribute_utils import chunks

JOB_CARD = "Process Job Card RIGPL"


def rows_by_name(doctype, names, fields):
    """
    Returns {name: row} of the distinct names, read in chunks
    """
    rows = {}
    for chunk in chunks([name for name in names if name]):
        for row in frappe.get_all(doctype, filters={"name": ["in", chunk]}, fields=["name"] + fields):
            rows[row.name] = row
    return rows


def get_po_items(doc):
    """
    Returns {Purchase Order Item: reference_dt, reference_dn, subcontracted_item} of the rows of the document
    """
    return rows_by_name("Purchase Order Item", [d.purchase_order_item for d in doc.items],
        ["reference_dt", "reference_dn", "subcontracted_item"])


def get_po_item(pois, row):
    poi = pois.get(row.purchase_order_item)
    if not poi:
        frappe.throw(f"Purchase Order Item {row.purchase_order_item} of Row# {row.idx} does not exist")
    return poi


def get_next_job_card_names(pois):
    """
    Returns {Job Card: name of its next draft Job Card}, one lookup for each distinct Job Card
    """
    next_names = {}
    for jc_no in {poi.reference_dn for poi in pois.values() if poi.reference_dt == JOB_CARD}:
        next_jc = get_next_job_card(jc_no)
        if next_jc:
            next_names[jc_no] = next_jc[0][0]
    return next_names


def validate(doc, method):
    add_list = [doc.shipping_address, doc.supplier_address]
    for add in add_list:
        check_validated_gstin(add, doc)
    update_warehouses_for_job_card_items(doc)

    warehouses = rows_by_name("Warehouse", [d.warehouse for d in doc.items], ["warehouse_type"])
    for d in doc.items:
        wh = warehouses.get(d.warehouse)
        if wh and wh.warehouse_type == 'Subcontracting':
            frappe.throw("Subcontracted Warehouse is Not Allowed Check Row# {0}".format(d.idx))


def on_submit(doc, method):
    chk = check_subpo(doc, method)
    if chk == 1:
        chk_ste = get_existing_ste(doc, method)
        if chk_ste:
            if len(chk_ste) > 1:
                frappe.throw("More than 1 Stock Entry Exists for the Same GRN. ERROR!!!")
            else:
                name = chk_ste[0][0]
                ste_exist = frappe.get_doc("Stock Entry", name)
                ste_exist.flags.ignore_permissions = True
                ste_exist.submit()
                frappe.msgprint('Submitted {}'.format(frappe.get_desk_link(ste_exist.doctype, ste_exist.name)))
                update_job_card_status_from_grn(doc)
        else:
            create_ste(doc, method, chk_ste)



def on_cancel(doc, method):
    chk = check_subpo(doc, method)
    if chk == 1:
        chk_ste = get_existing_ste(doc, method)
        if chk_ste:
            if len(chk_ste) > 1:
                frappe.throw("More than 1 Stock Entry Exists for the Same GRN. ERROR!!!")
            else:
                name = chk_ste[0][0]
                ste_exist = frappe.get_doc("Stock Entry", name)
                ste_exist.flags.ignore_permissions = True
                ste_exist.cancel()
                frappe.msgprint('{0}{1}'.format("Cancelled STE# ", ste_exist.name))
        else:
            frappe.msgprint("No Stock Entry Found for this PO")


def create_ste(doc, method, chk_ste=None):
    ste_items = get_ste_items(doc, method)
    if chk_ste is None:
        chk_ste = get_existing_ste(doc, method)
    if chk_ste:
        if len(chk_ste) > 1:
            frappe.throw("More than 1 Stock Entry Exists for the Same GRN. ERROR!!!")
        else:
            ste_name = chk_ste[0][0]
            ste_exist = frappe.get_doc("Stock Entry", ste_name)
            ste_exist.flags.ignore_permissions = True
            ste_exist.items = []
            for i in ste_items:
                ste_exist.append("items", i)
            ste_exist.posting_date = doc.posting_date
            ste_exist.posting_time = doc.posting_time
            ste_exist.stock_entry_type = "Material Transfer"
            ste_exist.purchase_receipt_no = doc.name
            ste_exist.difference_account = "Stock Adjustment - RIGPL"
            ste_exist.remarks = "Material Transfer Entry for GRN#" + doc.name
            ste_exist.save()
            frappe.msgprint('Updated {}'.format(frappe.get_desk_link(ste_exist.doctype, ste_exist.name)))
    else:
        ste = frappe.get_doc({
            "doctype": "Stock Entry",
            "stock_entry_type": "Material Transfer",
            "posting_date": doc.posting_date,
            "posting_time": doc.posting_time,
            "purchase_receipt_no": doc.name,
            "difference_account": "Stock Adjustment - RIGPL",
            "remarks": "Material Transfer Entry for GRN#" + doc.name,
            "items": ste_items
        })
        ste.flags.ignore_permissions = True
        ste.insert()
        ste.submit()
        frappe.msgprint('Created and Submitted {}'.format(frappe.get_desk_link(ste.doctype, ste.name)))


def get_ste_items(doc, method):
    ste_items = []
    source_warehouse = frappe.db.sql("""SELECT name FROM `tabWarehouse` 
    WHERE rig_is_subcontracting_warehouse = 1""", as_list=1)
    source_warehouse = source_warehouse[0][0]
    orders = rows_by_name("Purchase Order", [d.purchase_order for d in doc.items], ["is_subcontracting"])
    pois = get_po_items(doc)
    items = rows_by_name("Item", [poi.subcontracted_item for poi in pois.values()], ["stock_uom"])
    for d in doc.items:
        ste_temp = {}
        po = orders.get(d.purchase_order)
        if not po:
            frappe.throw(f"Purchase Order {d.purchase_order} of Row# {d.idx} does not exist")
        if po.is_subcontracting == 1:
            pod = get_po_item(pois, d)
            ste_temp.setdefault("s_warehouse", source_warehouse)
            ste_temp.setdefault("t_warehouse", d.warehouse)
            ste_temp.setdefault("item_code", pod.subcontracted_item)
            item = items.get(pod.subcontracted_item)
            if not item:
                frappe.throw(f"Subcontracted Item {pod.subcontracted_item} of Row# {d.idx} does not exist")
            if d.stock_uom == item.stock_uom:
                ste_temp.setdefault("qty", d.qty)
            else:
                ste_temp.setdefault("qty", d.conversion_factor)
            ste_items.append(ste_temp)
    return ste_items


def get_existing_ste(doc, method):
    return frappe.get_all("Stock Entry", filters={"docstatus": ("!=", 2), "purchase_receipt_no": doc.name},
        as_list=True)


def update_warehouses_for_job_card_items(doc):
    pois = get_po_items(doc)
    next_names = get_next_job_card_names(pois)
    next_jcs = rows_by_name(JOB_CARD, next_names.values(), ["s_warehouse"])
    for d in doc.items:
        if not d.purchase_order_item:
            frappe.throw("PO is Mandatory for Row# {} in {}".format(d.idx, frappe.get_desk_link(doc.doctype, doc.name)))
        poi = get_po_item(pois, d)
        if poi.reference_dt == JOB_CARD and poi.reference_dn in next_names:
            s_warehouse = next_jcs[next_names[poi.reference_dn]].s_warehouse
            if s_warehouse and d.warehouse != s_warehouse:
                d.warehouse = s_warehouse


def update_job_card_status_from_grn(doc):
    """
    Updates the quantity available of the next draft Job Card of each Job Card of the receipt
    """
    pois = get_po_items(doc)
    for next_name in dict.fromkeys(get_next_job_card_names(pois).values()):
        nxt_jc_doc = frappe.get_doc(JOB_CARD, next_name)
        update_job_card_qty_available(nxt_jc_doc)
        nxt_jc_doc.save()


def check_subpo(doc, method):
    # Old Sub Contracting PO are based on Work Orders chk=1
    # New Sub Contracting PO are based on Process Job Card RIGPL chk=2
    chk = 0
    orders = rows_by_name("Purchase Order", [d.purchase_order for d in doc.items], ["is_subcontracting"])
    for d in doc.items:
        po = orders.get(d.purchase_order)
        if po and po.is_subcontracting == 1:
            chk = 1
        else:
            if chk == 1:
                frappe.throw(f"{d.purchase_order} is Not Sub Contracting but there are Items with Sub Contracting"
                             f"Cannot Mix Sub Contracting PO with Non Sub Contracting PO.")
    return chk
