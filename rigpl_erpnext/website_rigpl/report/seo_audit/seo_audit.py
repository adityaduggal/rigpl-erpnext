# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""The faults of the last SEO audit, grouped by type and page (#276)."""
import frappe

from rigpl_erpnext.utils.item_attribute_utils import chunks


def execute(filters=None):
    return get_columns(), get_data(frappe._dict(filters or {}))


def get_columns():
    return [
        {"label": "Fault Type", "fieldname": "fault_type", "fieldtype": "Data", "width": 140},
        {"label": "Route", "fieldname": "route", "fieldtype": "Data", "width": 300},
        {"label": "Detail", "fieldname": "detail", "fieldtype": "Data", "width": 420},
        {"label": "Page Type", "fieldname": "reference_doctype", "fieldtype": "Data", "width": 120},
        {"label": "Checked On", "fieldname": "checked_on", "fieldtype": "Datetime", "width": 150},
        {"label": "Log", "fieldname": "log", "fieldtype": "Link", "options": "SEO Audit Log", "width": 120},
    ]


def get_data(filters):
    log_filters = {"fault_count": [">", 0]}
    if filters.reference_doctype:
        log_filters["reference_doctype"] = filters.reference_doctype
    # `get_list` applies the permissions of the user
    logs = frappe.get_list(
        "SEO Audit Log",
        filters=log_filters,
        fields=["name", "route", "reference_doctype", "checked_on"],
        limit_page_length=0,
    )
    logs = {log.name: log for log in logs}

    rows = []
    for names in chunks(list(logs)):
        fault_filters = {"parent": ["in", names]}
        if filters.fault_type:
            fault_filters["fault_type"] = filters.fault_type
        faults = frappe.get_all(
            "SEO Audit Fault", filters=fault_filters, fields=["parent", "fault_type", "detail"]
        )
        for fault in faults:
            log = logs[fault.parent]
            rows.append(
                {
                    "fault_type": fault.fault_type,
                    "route": log.route,
                    "detail": fault.detail,
                    "reference_doctype": log.reference_doctype,
                    "checked_on": log.checked_on,
                    "log": log.name,
                }
            )
    return sorted(rows, key=lambda row: (row["fault_type"], row["route"] or "", row["detail"]))
