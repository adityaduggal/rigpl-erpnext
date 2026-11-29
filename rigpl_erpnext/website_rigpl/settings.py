"""
The website values of RIGPL Settings (#274). An empty field gives its DocType default, so each
default is in one place.
"""
from __future__ import annotations

import frappe
from frappe.utils import cint

DOCTYPE = "RIGPL Settings"


def get_setting(fieldname: str):
    settings = frappe.get_cached_doc(DOCTYPE, DOCTYPE)
    return settings.get(fieldname) or get_default(fieldname)


def get_int_setting(fieldname: str) -> int:
    return cint(get_setting(fieldname))


def get_default(fieldname: str) -> str:
    return frappe.get_meta(DOCTYPE).get_field(fieldname).default
