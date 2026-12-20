#  Copyright (c) 2026. Rohit Industries Group Private Limited and Contributors.
#  For license information, please see license.txt
"""
Calculated Weight of variants (#335). A template holds a Net Weight Formula in its attributes,
e.g. `d1_mm * l1_mm * 8 / 1000`, and a Weight UOM. Each variant gets `rig_calculated_weight`
from it. `weight_per_unit` stays the actual weight, entered by hand. Item Weight Check compares
the two. Items stocked in a Mass UOM (Kg, Gram, ...) need no weight: their stock qty is the weight.
"""

from __future__ import annotations

from typing import Iterable, Optional

import frappe
from frappe.utils import flt

from .batch_write_utils import bulk_set_fields
from .formula_utils import FORMULA_FUNCTIONS, clean_formula, evaluate_formula
from .item_attribute_utils import chunks, get_attribute_rows
from .uom_utils import get_category

WEIGHT_FIELD = "rig_calculated_weight"
PRECISION = 6
MASS = "Mass"
WEIGHT_LABELS = (("weight_per_unit", "Weight Per Unit"), ("weight_uom", "Weight UOM"))


def is_mass_uom(uom: Optional[str]) -> bool:
	return get_category(uom) == MASS


def validate_weight_fields(doc):
	"""
	Item validate (#355): a stock item that is not stocked by weight needs a weight. A template
	needs the Net Weight Formula. An item that is not a variant needs Weight Per Unit and Weight
	UOM. A variant takes its weight from the template. Weight UOM is a Mass UOM, and it is
	mandatory when Weight Per Unit is above 0.
	"""
	if not doc.is_stock_item or is_mass_uom(doc.stock_uom) or doc.variant_of:
		return
	if doc.has_variants:
		if not doc.get("rig_net_weight_formula"):
			frappe.throw(
				f"Net Weight Formula is mandatory for template {doc.name}, because it is a stock item "
				f"that is not stocked by weight (Stock UOM {doc.stock_uom}).",
				title="Net Weight Formula",
			)
		return
	missing = [label for field, label in WEIGHT_LABELS if not doc.get(field)]
	if missing:
		frappe.throw(
			f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} mandatory for {doc.name}, because it is a stock item that is not "
			f"stocked by weight (Stock UOM {doc.stock_uom}).",
			title="Weight missing",
		)


def validate_scrap_item(doc):
	"""Item validate (#355): an item of the Scrap group is a stock item in Kg (as in Setup Readiness S1)."""
	from ..manufacturing_rigpl.doctype.bom_template_rigpl.bom_template_rigpl import SCRAP_ITEM_GROUP

	if doc.item_group != SCRAP_ITEM_GROUP:
		return
	if doc.stock_uom != "Kg" or not doc.is_stock_item:
		frappe.throw(
			f"{doc.name} is in the item group {SCRAP_ITEM_GROUP}: it must be a stock item with the "
			f"Stock UOM Kg.",
			title="Scrap item",
		)


def validate_template(doc):
	"""Item validate of a template: the formula uses only attributes of the template."""
	if not doc.has_variants or not doc.get("rig_net_weight_formula"):
		return
	formula = clean_formula(doc.rig_net_weight_formula)
	try:
		names = compile(formula, "<net weight formula>", "eval").co_names
	except SyntaxError as e:
		frappe.throw(f"Net Weight Formula is not valid: {e.msg}", title="Net Weight Formula")
	allowed = {row.attribute for row in doc.attributes}
	unknown = sorted(set(names) - allowed - FORMULA_FUNCTIONS)
	if unknown:
		frappe.throw(
			f"Net Weight Formula uses {', '.join(unknown)}, which are not attributes of this template. "
			f"Use only: {', '.join(sorted(allowed))}.",
			title="Net Weight Formula",
		)


def set_variant_weight(doc):
	"""Item validate of a variant: copy the Weight UOM and calculate the weight."""
	template = frappe.get_cached_value(
		"Item", doc.variant_of, ["weight_uom", "rig_net_weight_formula"], as_dict=True
	)
	if template.weight_uom and doc.weight_uom != template.weight_uom:
		doc.weight_uom = template.weight_uom
	doc.rig_calculated_weight = calculate_for_item(
		template.rig_net_weight_formula, doc.stock_uom, doc.get("attributes") or []
	)


def calculate_for_item(formula: Optional[str], stock_uom: str, attribute_rows: Iterable) -> float:
	"""Returns 0 when there is no formula or the item is stocked by weight."""
	if not formula or is_mass_uom(stock_uom):
		return 0
	return calculate_net_weight(formula, attribute_rows)


def calculate_net_weight(formula: str, attribute_rows: Iterable) -> float:
	"""Evaluates the formula with the numeric attributes of one variant as variables."""
	values = get_formula_values(attribute_rows)
	try:
		result = evaluate_formula(formula, values)
	except NameError as e:
		frappe.throw(f"Net Weight Formula needs an attribute that the item does not have: {e}")
	except Exception as e:
		frappe.throw(f"Net Weight Formula failed: {e}<br>Formula: {formula}")
	return flt(result, PRECISION)


def get_formula_values(attribute_rows: Iterable) -> dict[str, float]:
	values = {}
	for row in attribute_rows:
		try:
			values[row.attribute] = float(row.attribute_value)
		except (TypeError, ValueError):
			continue
	return values


def on_template_update(doc, method=None):
	"""Item on_update of a template: a changed formula or Weight UOM recalculates the variants."""
	if not doc.has_variants or doc.is_new():
		return
	if doc.has_value_changed("rig_net_weight_formula") or doc.has_value_changed("weight_uom"):
		frappe.enqueue(
			"rigpl_erpnext.utils.item_wt_utils.recalculate_template",
			queue="long",
			timeout=1800,
			template=doc.name,
		)


@frappe.whitelist()
def recalculate_weights(template: str):
	"""Button on the template form."""
	if not frappe.has_permission("Item", "write", template):
		raise frappe.PermissionError
	if not frappe.db.get_value("Item", template, "has_variants"):
		frappe.throw(f"{template} is not an Item template")
	frappe.enqueue(
		"rigpl_erpnext.utils.item_wt_utils.recalculate_template",
		queue="long",
		timeout=1800,
		template=template,
	)
	frappe.msgprint("The Calculated Weight of the variants is updating in the background.")


def recalculate_template(template: str):
	variants = frappe.get_all("Item", filters={"variant_of": template}, pluck="name")
	failed = []
	for chunk in chunks(variants):
		failed += list(set_calculated_weight(chunk).items())
		frappe.db.commit()
	if failed:
		lines = "\n".join(f"{name}: {error}" for name, error in failed[:50])
		frappe.log_error(
			f"{len(failed)} variants of {template} failed (first 50):\n{lines}", "Net Weight Formula"
		)


def set_calculated_weight(item_names: list[str]) -> dict[str, str]:
	"""
	Writes `rig_calculated_weight` and `weight_uom` of variants in batch (no Item save).
	Returns {name: error} of the items whose formula failed: they keep their old values.
	"""
	items = frappe.get_all(
		"Item",
		filters={"name": ["in", item_names]},
		fields=["name", "variant_of", "stock_uom", "weight_uom", WEIGHT_FIELD],
	)
	templates = get_template_settings({item.variant_of for item in items if item.variant_of})
	rows = get_attribute_rows([item.name for item in items])
	new, old, failed = {}, {}, {}
	for item in items:
		template = templates.get(item.variant_of) or frappe._dict()
		old[item.name] = {WEIGHT_FIELD: flt(item[WEIGHT_FIELD]), "weight_uom": item.weight_uom}
		try:
			weight = calculate_for_item(template.formula, item.stock_uom, rows.get(item.name, []))
		except frappe.ValidationError as e:
			frappe.local.message_log = []
			failed[item.name] = str(e)
			continue
		new[item.name] = {WEIGHT_FIELD: weight, "weight_uom": template.weight_uom or item.weight_uom}
	bulk_set_fields("Item", new, old)
	return failed


def get_template_settings(templates: Iterable[str]) -> dict[str, frappe._dict]:
	"""{template: {formula, weight_uom}}"""
	rows = frappe.get_all(
		"Item",
		filters={"name": ["in", list(templates)]},
		fields=["name", "rig_net_weight_formula", "weight_uom"],
	)
	return {
		row.name: frappe._dict(formula=row.rig_net_weight_formula, weight_uom=row.weight_uom) for row in rows
	}
