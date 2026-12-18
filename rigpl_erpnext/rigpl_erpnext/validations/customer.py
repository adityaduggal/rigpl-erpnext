#  Copyright (c) 2022. Rohit Industries Group Private Limited and Contributors.
#  For license information, please see license.txt

# -*- coding: utf-8 -*-
from __future__ import unicode_literals
from rigpl_erpnext.utils.rigpl_perm import (
    get_customer_allowed_ids,
    get_dl_parent,
    sync_value_permissions,
)
import frappe.permissions
import re
from ...utils.sales_utils import compare_cust_pmt_terms


def on_update(doc, method):
    # Check if Customer Login ID is not Repeated
    if doc.customer_login_id:
        other_login_id = frappe.db.get_value("Customer", {"customer_login_id": doc.customer_login_id,
                                                          "name": ("!=", doc.name)})
        if other_login_id:
            frappe.throw("Customer {0} already linked to User ID {1}".format(other_login_id,
                                                                             doc.customer_login_id))
    # Check for From Lead field and don't allow duplication.
    if doc.lead_name:
        other_lead = frappe.db.get_value("Customer", {"lead_name": doc.lead_name, "name": ("!=", doc.name)})
        if other_lead:
            frappe.throw("Lead {0} already linked to Customer {1}".format(doc.lead_name, other_lead))

    allowed_ids = get_customer_allowed_ids(doc.name, doc)
    sync_value_permissions({
        "Customer": [doc.name],
        "Contact": [row[0] for row in get_dl_parent(dt='Contact', linked_dt='Customer', linked_dn=doc.name)],
        "Address": [row[0] for row in get_dl_parent(dt='Address', linked_dt='Customer', linked_dn=doc.name)],
    }, allowed_ids)


def validate(doc, method):
    compare_cust_pmt_terms(doc)
