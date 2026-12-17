# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
Item Weight Check (#335): the Calculated Weight of the Net Weight Formula against the actual
weight (Weight Per Unit) of the variants where somebody entered one. Use the error % to tune
the formula of each template. It lists all variants of the templates with a formula; the error %
is shown only where both weights exist.
"""

import frappe
from frappe.utils import flt
from pypika.terms import Criterion

from rigpl_erpnext.utils.attribute_query import QUERY_ATTRIBUTES
from rigpl_erpnext.utils.item_attribute_utils import (
	attribute_filters,
	chunks,
	get_attribute_details,
	get_attribute_map,
	get_item_sort_keys,
)
from rigpl_erpnext.utils.report_utils import blank_zeros, explainer_html
from rigpl_erpnext.utils.uom_utils import get_category, get_factors_to

# Filter fieldname: Item Attribute. Quality is one of 3 attributes (QUERY_ATTRIBUTES).
ATTRIBUTE_FILTERS = {
	"bm": "Base Material",
	"tt": "Tool Type",
	"brand": "Brand",
	"series": "Series",
	"spl": "Special Treatment",
	"purpose": "Purpose",
	"type": "Type Selector",
	"mtm": "Material to Machine",
}


@frappe.whitelist()
def get_explainer():
	"""The help below the report: its use, its results and its columns."""
	about = [
		(
			"Purpose",
			"Check that the Net Weight Formula of each Item template gives the right weight, against weights measured by hand.",
		),
		(
			"How it works",
			"It lists the variants of the templates that have a formula. Calculated is the formula result. Actual is Weight Per Unit, entered on a sample item after weighing it.",
		),
		(
			"How to use it",
			"1. Run it for one template. 2. Weigh some items that have no Actual weight, in different sizes, and enter Weight Per Unit on them. 3. Read Error % by size. 4. Change the formula on the template and run it again.",
		),
		(
			"Final result",
			"A formula with a small mean absolute error. The calculated weights then feed Scrap Mass Balance and other weight based work, so a missing or wrong formula makes their kg wrong.",
		),
		(
			"Limits",
			"A template without a formula is not listed at all. Difference and Error % show only where both weights exist.",
		),
	]
	columns = [
		("Item, Description, Template", "The variant and its template."),
		("Attribute columns", "The attribute values that the formula can use."),
		("UOM", "Weight UOM of the item, or the one chosen in Weight in."),
		("Actual, Calculated", "Weight measured by hand, and weight from the formula."),
		("Difference, Error %", "Calculated less Actual, and that as a share of Actual."),
		("Formula", "The Net Weight Formula of the template."),
		(
			"Cards above the table",
			"Variants listed, how many have an Actual weight, and the mean absolute error %.",
		),
	]
	managers = [
		(
			"Formula",
			"On the Item template, field Net Weight Formula. Saving it recalculates the variants in the background.",
		),
		("Actual weight", "Weight Per Unit on the variant Item, in its Weight UOM."),
	]
	filters = [
		(
			"Weight in",
			"Show the weights in this Mass UOM. Empty: the Weight UOM of each template. Error % does not change.",
		),
		("Only with Actual Weight", "Only the variants that somebody weighed, to judge a formula."),
		("Template", "Only the variants of this template."),
		("Base Material, Tool Type, Quality", "Narrow the variants by these attributes."),
		("Brand, Series, Special Treatment", "Narrow the variants by these attributes."),
		("Purpose, Type Selector, Material to Machine", "Narrow the variants by these attributes."),
	]
	return explainer_html(columns, managers, about, filters)


def execute(filters=None):
	items = get_items(frappe._dict(filters or {}))
	att_details = get_attribute_details(list(dict.fromkeys(item.variant_of for item in items)))
	return get_columns(att_details, items), get_rows(items, att_details), None, None, get_summary(items)


def get_columns(att_details, items=()):
	columns = [
		{
			"label": "Item",
			"fieldname": "item",
			"fieldtype": "Link",
			"options": "Item",
			"width": text_width([item.name for item in items]),
		},
		{"label": "Description", "fieldname": "description", "fieldtype": "Data", "width": 300},
		{"label": "Template", "fieldname": "template", "fieldtype": "Link", "options": "Item", "width": 150},
	]
	for att in att_details:
		columns.append(
			{
				"label": att.name_in_template,
				"fieldname": frappe.scrub(att.name),
				"fieldtype": "Float" if att.numeric_values == 1 else "Data",
				"precision": 3,
				"width": 10 * min(att.max_length, 10) + 40,
			}
		)
	return [
		*columns,
		{"label": "UOM", "fieldname": "weight_uom", "fieldtype": "Link", "options": "UOM", "width": 60},
		{"label": "Actual", "fieldname": "actual", "fieldtype": "Float", "precision": 3, "width": 90},
		{"label": "Calculated", "fieldname": "calculated", "fieldtype": "Float", "precision": 3, "width": 90},
		{"label": "Difference", "fieldname": "difference", "fieldtype": "Float", "precision": 3, "width": 90},
		{"label": "Error %", "fieldname": "error", "fieldtype": "Percent", "precision": 1, "width": 80},
		{"label": "Formula", "fieldname": "formula", "fieldtype": "Data", "width": 300},
	]


def get_items(filters):
	"""
	Permitted variants of the templates that have a formula, narrowed by the filters. A variant
	without an Actual Weight is listed too, so that you see which items to weigh. Each item gets
	the formula and Weight UOM of its template.
	"""
	templates = get_templates(filters)
	if not templates:
		return []
	item_filters = {"variant_of": ["in", list(templates)]}
	if filters.only_actual:
		item_filters["weight_per_unit"] = [">", 0]
	items = frappe.get_list(
		"Item",
		filters=item_filters,
		fields=[
			"name",
			"description",
			"variant_of",
			"weight_uom",
			"weight_per_unit",
			"rig_calculated_weight",
		],
		order_by="variant_of, name",
		limit_page_length=0,
	)
	if any(filters.get(key) for key in (*ATTRIBUTE_FILTERS, "quality")):
		names = get_names_with_attributes([item.name for item in items], filters)
		items = [item for item in items if item.name in names]
	for item in items:
		template = templates[item.variant_of]
		item.formula = template.rig_net_weight_formula
		item.weight_uom = item.weight_uom or template.weight_uom
	if filters.weight_in:
		show_weights_in(items, filters.weight_in)
	return items


def show_weights_in(items, weight_in):
	"""Converts the weights with the UOM Conversion Factor table (1 query). Error % does not change."""
	if get_category(weight_in) != "Mass":
		frappe.throw(f"{weight_in} is not a Mass UOM", title="Weight in")
	factors = get_factors_to(weight_in)
	no_chain = sorted({item.weight_uom for item in items if item.weight_uom not in factors})
	if no_chain:
		frappe.msgprint(
			f"No UOM Conversion Factor chain from {', '.join(map(str, no_chain))} to {weight_in}, so those "
			f"weights are blank. Add a row of the Mass category, for example Kg to {no_chain[0]}.",
			title="Weight in",
			indicator="orange",
		)
	for item in items:
		factor = factors.get(item.weight_uom)
		for field in ("weight_per_unit", "rig_calculated_weight"):
			item[field] = flt(item[field]) * factor if factor else None
		item.weight_uom = weight_in


def get_templates(filters):
	"""{template: {rig_net_weight_formula, weight_uom}} of the permitted templates with a formula."""
	template_filters = {"has_variants": 1, "rig_net_weight_formula": ["is", "set"]}
	if filters.template:
		template_filters["name"] = filters.template
	rows = frappe.get_list(
		"Item",
		filters=template_filters,
		fields=["name", "rig_net_weight_formula", "weight_uom"],
		limit_page_length=0,
	)
	return {row.name: row for row in rows}


def get_names_with_attributes(names, filters):
	it = frappe.qb.DocType("Item")
	criteria = [attribute_filters(it.name, {att: filters.get(key) for key, att in ATTRIBUTE_FILTERS.items()})]
	if filters.get("quality"):
		criteria.append(
			Criterion.any(
				[attribute_filters(it.name, {att: filters.quality}) for att in QUERY_ATTRIBUTES["quality"]]
			)
		)
	found = set()
	for chunk in chunks(names):
		query = frappe.qb.from_(it).select(it.name).where(it.name.isin(chunk)).where(Criterion.all(criteria))
		found.update(row[0] for row in query.run())
	return found


def text_width(texts, per_char=8, padding=40, minimum=100):
	"""Column width in px that shows the longest text."""
	return max([minimum] + [len(text) * per_char + padding for text in texts])


def get_rows(items, att_details):
	"""One list for each item, in the item order of all reports (get_item_sort_keys)."""
	names = [item.name for item in items]
	att_names = [att.name for att in att_details]
	numeric = {att.name for att in att_details if att.numeric_values == 1}
	att_map = get_attribute_map(names, att_names)
	sort_keys = get_item_sort_keys(names)
	rows = []
	for item in sorted(items, key=lambda item: sort_keys[item.name]):
		values = att_map.get(item.name, {})
		weights = [
			item.weight_uom,
			item.weight_per_unit,
			item.rig_calculated_weight,
			difference(item),
			error_percent(item),
		]
		cells = [get_cell(values.get(att), att in numeric) for att in att_names]
		rows.append(
			[item.name, item.description, item.variant_of, *cells, *blank_zeros(weights), item.formula]
		)
	return rows


def get_cell(value, is_numeric):
	return flt(value) if is_numeric and value is not None else value


def has_both(item):
	return flt(item.weight_per_unit) > 0 and flt(item.rig_calculated_weight) > 0


def difference(item):
	return item.rig_calculated_weight - item.weight_per_unit if has_both(item) else None


def error_percent(item):
	if not has_both(item):
		return None
	return (item.rig_calculated_weight - item.weight_per_unit) / item.weight_per_unit * 100


def get_summary(items):
	checked = [item for item in items if has_both(item)]
	summary = [
		{"label": "Variants", "value": len(items), "datatype": "Int"},
		{"label": "With Actual Weight", "value": len(checked), "datatype": "Int"},
	]
	if checked:
		mean_error = sum(abs(error_percent(item)) for item in checked) / len(checked)
		summary.append({"label": "Mean absolute error %", "value": flt(mean_error, 1), "datatype": "Float"})
	return summary
