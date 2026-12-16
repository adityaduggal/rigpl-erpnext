#  Copyright (c) 2026. Rohit Industries Group Private Limited and Contributors.
#  For license information, please see license.txt
"""
Every UOM has a UOM Category (its dimension), and a conversion only links UOMs of one category
(#335). The categories follow UN/CEFACT Recommendation 20 and UCUM: Mass, Length, Area, Volume,
Time, Count (Nos, Pair, Set) and so on. Existing UOMs load without a category; the check runs
when a UOM, a conversion or an Item is saved. A UOM that has none takes the category of its UOM
Conversion Factor rows (utils/uom_utils.py).
"""

import frappe

from ...utils.uom_utils import clear_category_cache, get_category, get_row_category

ITEM_UOM_FIELDS = ("stock_uom", "weight_uom", "sales_uom", "purchase_uom")
STANDARD = "UN/CEFACT Recommendation 20 and UCUM"


def validate(doc, method=None):
	"""A UOM without a category gets the one category of its UOM Conversion Factor rows."""
	clear_category_cache()
	if not doc.get("rig_uom_category"):
		category = get_row_category(doc.name) if doc.name and not doc.is_new() else None
		if not category:
			throw_no_category(doc.name or doc.uom_name)
		doc.rig_uom_category = category


def validate_conversion_factor(doc, method=None):
	"""The category of the row is the category of both UOMs."""
	clear_category_cache()
	if frappe.flags.in_install or frappe.flags.in_import:
		return
	if not doc.category:
		frappe.throw("Select the UOM Category of the conversion first.", title="UOM Category missing")
	for uom in (doc.from_uom, doc.to_uom):
		own = frappe.db.get_value("UOM", uom, "rig_uom_category")
		if own and own != doc.category:
			frappe.throw(
				f"{uom} is a {own} unit, not a {doc.category} unit. A conversion needs two units of "
				f"the category of the row.",
				title="UOM Category differs",
			)


def onload(doc, method=None):
	"""Shows the category of the conversion rows on a UOM that has none stored yet."""
	if not doc.get("rig_uom_category"):
		doc.rig_uom_category = get_row_category(doc.name)


def on_update_conversion_factor(doc, method=None):
	"""The UOMs of a saved row take its category when they have none (validate has checked it)."""
	for uom in (doc.from_uom, doc.to_uom):
		if not frappe.db.get_value("UOM", uom, "rig_uom_category"):
			frappe.db.set_value("UOM", uom, "rig_uom_category", doc.category, update_modified=False)
	clear_category_cache()


def validate_item_uoms(doc):
	"""New Items and changed UOM fields only, so that old Items still save."""
	for field in ITEM_UOM_FIELDS:
		uom = doc.get(field)
		if uom and (doc.is_new() or doc.has_value_changed(field)) and not get_category(uom):
			throw_no_category(uom, f"It is the {doc.meta.get_label(field)} of {doc.name}.")
	weight_uom = doc.get("weight_uom")
	if weight_uom and doc.has_value_changed("weight_uom") and get_category(weight_uom) not in (None, "Mass"):
		frappe.throw(f"Weight UOM {weight_uom} is not a Mass UOM.", title="Weight UOM")


def throw_no_category(uom, extra=""):
	categories = ", ".join(frappe.get_all("UOM Category", pluck="name", order_by="name"))
	frappe.throw(
		f"UOM {uom} has no UOM Category. {extra}<br>Open the UOM and link the category of its "
		f"dimension, as in {STANDARD}.<br>Available: {categories}. For counted units (Nos, Pair, "
		f"Set) create the category Count.",
		title="UOM Category missing",
	)
