# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
Setup Readiness (#348): 1 row for each step of the Scrap Setup onboarding with the count of its data
gaps. Each step has a check, which reads the rows, and a pure function, which finds the gaps in them.
"""

import json
from urllib.parse import quote

import frappe

from ....rigpl_erpnext.report.item_weight_check.item_weight_check import error_percent, has_both
from ....utils.item_attribute_utils import chunks
from ....utils.report_utils import blank_zeros, explainer_html
from ....utils.uom_utils import get_category, get_factors_to
from ...doctype.bom_template_rigpl.bom_template_rigpl import SCRAP_ITEM_GROUP

MAX_LINK_NAMES = 300
WEIGHT_TOLERANCE_PERCENT = 10
# The operations that make scrap: the scrap item list of docs/user/bom_templates.md
SCRAP_OPERATIONS = frozenset(
	(
		"ROD Cutting",
		"CNC Grinding",
		"Round FG",
		"Round FG CYL",
		"Blank Prep CNC Grinding",
		"Finished Grinding",
		"Bandsaw Cutting",
		"HSSG Cutting",
		"Rough Grinding",
		"Round RG",
	)
)
REVIEW_STEP = "RIGPL S7 Review Scrap Mass Balance"


@frappe.whitelist()
def get_explainer():
	"""The help below the report: its use, its results and its columns."""
	about = [
		(
			"Purpose",
			"Scrap tracking needs scrap items, weight UOMs, weights and the scrap item of each operation. This report counts what is still missing for each step of the Scrap Setup onboarding.",
		),
		(
			"How to use it",
			"1. Run it for all steps or for one step. 2. Open the rows with gaps of a step. 3. Fix them. 4. Run the report again until each step is OK.",
		),
	]
	columns = [
		("Step", "The step of the Scrap Setup onboarding."),
		("Setup", "What the step sets up."),
		("Check", "What counts as a gap."),
		("Gaps", "The count of rows with a gap. For S6 these are BOM Template operation rows."),
		("Total", "The count of rows that the check looked at."),
		("Status", "OK: no gap. Gaps: at least 1 gap. Not Set: there is nothing to check."),
		(
			"Rows with Gaps",
			f"Opens the list of the rows with a gap, at most the first {MAX_LINK_NAMES}. For S6 it lists the BOM Templates.",
		),
	]
	managers = [
		(
			"Weight tolerance",
			f"S4: the mean absolute error of the weighed variants of a template must not be above {WEIGHT_TOLERANCE_PERCENT}%.",
		),
		("Operations that make scrap", f"S6 checks: {', '.join(sorted(SCRAP_OPERATIONS))}."),
		(
			"Permissions",
			"The counts cover only the Items and BOM Templates that you can read. A step is left out if you cannot read its DocType.",
		),
	]
	filters = [("Step", "Show only this step. Empty: all steps.")]
	return explainer_html(columns, managers, about, filters)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = [
		{"label": "Step", "fieldname": "step", "fieldtype": "Data", "width": 50},
		{"label": "Setup", "fieldname": "setup", "fieldtype": "Data", "width": 220},
		{"label": "Check", "fieldname": "check", "fieldtype": "Data", "width": 300},
		{"label": "Gaps", "fieldname": "gaps", "fieldtype": "Int", "width": 70},
		{"label": "Total", "fieldname": "total", "fieldtype": "Int", "width": 70},
		{"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 80},
		{"label": "Rows with Gaps", "fieldname": "link", "fieldtype": "HTML", "width": 160},
	]
	rows = []
	templates = None  # S3 and S4 share one read
	for step, doctype, check in (
		("S1", "Item", check_scrap_items),
		("S2", None, check_weight_uoms),
		("S3", "Item", check_formulas),
		("S4", "Item", check_samples),
		("S6", "BOM Template RIGPL", check_scrap_operations),
		("S7", None, check_review),
	):
		if filters.step and filters.step != step:
			continue
		if doctype and not frappe.has_permission(doctype):
			continue
		if step in ("S3", "S4"):
			templates = templates or get_templates()
			d = check(*templates)
		else:
			d = check()
		rows.append([d.step, d.setup, d.check, d.gaps, d.total, get_status(d.gaps, d.total), d.link])
	return columns, [blank_zeros(row) for row in rows]


def get_status(gaps, total):
	if gaps:
		return "Gaps"
	return "OK" if total else "Not Set"


def make_row(step, setup, check, gaps, total, link):
	return frappe._dict(step=step, setup=setup, check=check, gaps=gaps, total=total, link=link)


def gap_link(doctype, names):
	"""A link to the list of the gaps. Empty without a gap."""
	if not names:
		return ""
	shown = names[:MAX_LINK_NAMES]
	text = f"Open first {MAX_LINK_NAMES}" if len(names) > MAX_LINK_NAMES else f"Open {len(names)}"
	slug = frappe.scrub(doctype).replace("_", "-")
	return f'<a href="/app/{slug}?name={quote(json.dumps(["in", shown]), safe="")}">{text}</a>'


def scrap_item_gaps(items):
	"""(names of the gaps, total). `items`: the scrap group items and the scrap-named items."""
	gaps = [d.name for d in items if d.item_group != SCRAP_ITEM_GROUP or d.stock_uom != "Kg"]
	return gaps, len(items)


def check_scrap_items():
	fields = ["name", "item_name", "item_group", "stock_uom"]
	items = {}
	for filters in ({"item_group": SCRAP_ITEM_GROUP}, {"item_name": ("like", "%Scrap%")}):
		for d in frappe.get_list(
			"Item", filters={"disabled": 0, **filters}, fields=fields, limit_page_length=0
		):
			items[d.name] = d
	gaps, total = scrap_item_gaps(list(items.values()))
	return make_row(
		"S1",
		f"Item group {SCRAP_ITEM_GROUP}; scrap items in it, stock UOM Kg",
		"Scrap items with a stock UOM other than Kg or outside the group",
		len(gaps),
		total,
		gap_link("Item", gaps),
	)


def weight_uom_gaps(mass_uoms, reachable):
	"""The Mass UOMs without a conversion chain to Kg."""
	return sorted(set(mass_uoms) - set(reachable))


def check_weight_uoms():
	# UOM and UOM Conversion Factor are master data, which only the System Manager can read with get_list
	mass_uoms = set(frappe.get_all("UOM", filters={"enabled": 1, "rig_uom_category": "Mass"}, pluck="name"))
	for d in frappe.get_all(
		"UOM Conversion Factor", filters={"category": "Mass"}, fields=["from_uom", "to_uom"]
	):
		mass_uoms.update((d.from_uom, d.to_uom))
	gaps = weight_uom_gaps(mass_uoms, get_factors_to("Kg") if get_category("Kg") else {})
	return make_row(
		"S2",
		"UOM category and weight conversions",
		"Mass UOMs without a conversion chain to Kg",
		len(gaps),
		len(mass_uoms),
		gap_link("UOM", gaps),
	)


def formula_gaps(templates, with_variants):
	"""(templates without a formula, total) of the templates that have an enabled variant."""
	used = [d for d in templates if d.name in with_variants]
	return [d.name for d in used if not d.rig_net_weight_formula], len(used)


def get_templates():
	"""The enabled templates and the names of those with an enabled variant."""
	templates = frappe.get_list(
		"Item",
		filters={"disabled": 0, "has_variants": 1},
		fields=["name", "rig_net_weight_formula"],
		order_by="name",
		limit_page_length=0,
	)
	with_variants = set()
	for chunk in chunks([d.name for d in templates]):
		with_variants.update(
			d.variant_of
			for d in frappe.get_list(
				"Item",
				filters={"disabled": 0, "variant_of": ("in", chunk)},
				fields=["variant_of"],
				group_by="variant_of",
				order_by="variant_of",
				limit_page_length=0,
			)
		)
	return templates, with_variants


def check_formulas(templates, with_variants):
	gaps, total = formula_gaps(templates, with_variants)
	return make_row(
		"S3",
		"Net Weight Formula on each item template",
		"Templates with variants and no Net Weight Formula",
		len(gaps),
		total,
		gap_link("Item", gaps),
	)


def sample_gaps(templates, samples, tolerance):
	"""
	(templates without a weighed variant or with a mean absolute error % above `tolerance`, total).
	A weighed variant has both the actual and the calculated weight.
	"""
	errors = {}
	for d in samples:
		if has_both(d):
			errors.setdefault(d.variant_of, []).append(abs(error_percent(d)))
	gaps = [t for t in templates if t not in errors or sum(errors[t]) / len(errors[t]) > tolerance]
	return gaps, len(templates)


def check_samples(templates, with_variants):
	names = [d.name for d in templates if d.rig_net_weight_formula and d.name in with_variants]
	samples = []
	for chunk in chunks(names):
		samples += frappe.get_list(
			"Item",
			filters={"disabled": 0, "variant_of": ("in", chunk), "weight_per_unit": (">", 0)},
			fields=["variant_of", "weight_per_unit", "rig_calculated_weight"],
			limit_page_length=0,
		)
	gaps, total = sample_gaps(names, samples, WEIGHT_TOLERANCE_PERCENT)
	return make_row(
		"S4",
		"Actual Weight (Weight Per Unit) on sample variants",
		f"Templates without a sample or with a formula error above {WEIGHT_TOLERANCE_PERCENT}%",
		len(gaps),
		total,
		gap_link("Item", gaps),
	)


def scrap_operation_gaps(rows):
	"""(rows without a Scrap Item, total) of the operation rows that make scrap."""
	scrap_rows = [d for d in rows if d.operation in SCRAP_OPERATIONS]
	return [d for d in scrap_rows if not d.scrap_item], len(scrap_rows)


def check_scrap_operations():
	templates = frappe.get_list(
		"BOM Template RIGPL", filters={"disabled": 0}, pluck="name", limit_page_length=0
	)
	rows = []
	for chunk in chunks(templates):
		rows += frappe.get_all(
			"BOM Operation",
			filters={
				"parenttype": "BOM Template RIGPL",
				"parentfield": "operations",
				"parent": ("in", chunk),
				"operation": ("in", sorted(SCRAP_OPERATIONS)),
			},
			fields=["parent", "operation", "scrap_item"],
		)
	gaps, total = scrap_operation_gaps(rows)
	return make_row(
		"S6",
		"Scrap Item on each active BOM Template operation that makes scrap",
		"Operation rows without a Scrap Item",
		len(gaps),
		total,
		gap_link("BOM Template RIGPL", sorted({d.parent for d in gaps})),
	)


def check_review():
	# A step that does not exist yet is a gap too
	gaps = 0 if frappe.db.get_value("Onboarding Step", REVIEW_STEP, "is_complete") else 1
	link = f'<a href="/app/query-report/{quote("Scrap Mass Balance")}">Open {gaps}</a>' if gaps else ""
	return make_row(
		"S7", "Review the Scrap Mass Balance", "The onboarding step is not complete", gaps, 1, link
	)
