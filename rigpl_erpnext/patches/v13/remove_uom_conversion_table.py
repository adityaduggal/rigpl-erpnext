# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
Removes the Custom Fields `uoms` (Table) and `variance_allowed` of UOM (#335). Nothing reads
variance_allowed. The variant dialog now reads UOM Conversion Factor instead of the UOM table, so
the rows of the table go too. A row whose pair has no UOM Conversion Factor is kept with its field,
and the patch prints it: add the conversion first, then run the patch again.
"""

import frappe

FIELDS = ("uoms", "variance_allowed")


def execute():
	rows = frappe.get_all(
		"UOM Conversion Detail", filters={"parenttype": "UOM"}, fields=["name", "parent", "uom"]
	)
	missing = [row for row in rows if not has_conversion(row.parent, row.uom)]
	for row in missing:
		print(f"UOM table row {row.parent} to {row.uom} has no UOM Conversion Factor. Not removed.")
	if missing:
		remove_field("variance_allowed")
		return
	frappe.db.delete("UOM Conversion Detail", {"parenttype": "UOM"})
	for field in FIELDS:
		remove_field(field)


def has_conversion(from_uom, to_uom):
	return bool(
		frappe.db.exists("UOM Conversion Factor", {"from_uom": from_uom, "to_uom": to_uom})
		or frappe.db.exists("UOM Conversion Factor", {"from_uom": to_uom, "to_uom": from_uom})
	)


def remove_field(fieldname):
	name = f"UOM-{fieldname}"
	if frappe.db.exists("Custom Field", name):
		frappe.delete_doc("Custom Field", name, force=True, ignore_permissions=True)
