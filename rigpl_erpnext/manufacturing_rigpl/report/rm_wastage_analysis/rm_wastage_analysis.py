# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
The RM that the Job Cards used against their Calculated Qty, by value, from actual data (#164), per
finished piece, with the pieces, lengths and weights of what they made (#337).
"""

import frappe
from frappe.utils import add_days, cint, date_diff, flt, strip_html_tags

from rigpl_erpnext.manufacturing_rigpl.report.rm_cost_of_items_made.rm_cost_of_items_made import (
	get_sales_order_lines,
)
from rigpl_erpnext.manufacturing_rigpl.utils.manufacturing_utils import (
	get_rm_check_settings,
	get_rm_row_failure,
	get_rm_value_limit,
)
from rigpl_erpnext.manufacturing_rigpl.utils.rm_cost_utils import (
	MANUAL_PURPOSES,
	get_fg_attribute_values,
	get_fg_shares,
	get_item_weights,
	get_manual_rm_costs,
	get_mto_docs,
	get_rm_costs,
	get_rm_job_cards,
	get_rm_rows,
	get_wip_rows,
	parse_job_card_names,
)
from rigpl_erpnext.utils.item_attribute_utils import (
	chunks,
	get_attribute_details,
	get_attribute_map,
	get_attribute_values,
	get_item_sort_keys,
)
from rigpl_erpnext.utils.report_utils import blank_zeros, explainer_html, permitted_names

MTO_DOCTYPE = "Made to Order Item Attributes"
# A suggested manual Stock Entry is this many days before or after the Job Card, at most this many
SUGGEST_DAYS, SUGGEST_COUNT = 7, 3
# Attributes that are not a column: the same for every RM, or a tax code
HIDDEN_ATTRIBUTES = ("Is RM", "CETSH Number")
NUMBERS = ("calculated_qty", "qty", "excess_qty", "used_value", "excess_value", "qty_fg", "qty_wip")
# (produced field, consumed field): a ratio and its totals only use the rows that have both
PAIRS = (("produced_m", "consumed_m"), ("produced_kg", "consumed_kg"))
# View: the fields of 1 group
VIEW_KEYS = {
	"FG Item": ("production_item", "item_code"),
	"Made to Order": ("sales_order_item", "item_code"),
	"RM Item": ("item_code",),
	"BOM Template": ("bom_template",),
}


@frappe.whitelist()
def get_explainer():
	"""The help below the report: its use, its results and its columns."""
	settings = get_rm_check_settings()
	about = [
		(
			"Purpose",
			"Find where the Job Cards used more raw material than the BOM Template formula calculated, what it cost, how much each finished piece took, and who entered it.",
		),
		(
			"How it works",
			"It reads the submitted Job Cards of the raw material operations in the dates. Calculated Qty comes from the template formula for all pieces. The rate is the real cost in the Stock Entry of the Job Card. An RM that only a manual entry used has its own row, with no Calculated Qty and no excess. Where a Job Card also made WIP pieces, the formula splits the RM between the finished and the WIP pieces.",
		),
		(
			"How to use it",
			"1. Set the dates. 2. View FG Item, RM Item or BOM Template to find the biggest losses: rows are sorted by Excess Value. 3. View Job Cards and tick Over Limit Only or Bypassed Only to see the single Job Cards and reasons. 4. Compare Produced and Consumed Length to check a length formula.",
		),
		(
			"Final result",
			"A list of the excess raw material in qty and money, and the RM per finished piece. Use the top groups to correct a wrong formula or weight in the BOM Template, or to follow up a user or a machine that wastes material.",
		),
		(
			"Limits",
			"Only actual Job Card data from 2020. Excess counts only use above the Calculated Qty. A wrong formula shows as wastage, so check the template first. Lengths need l1_mm, and Consumed Length needs an RM stocked in Nos. Weights need the item weight.",
		),
	]
	columns = [
		(
			"Calculated Qty, Used Qty, Excess Qty",
			"RM the formula needs, RM used, and the use above the calculated qty. In the RM stock UOM.",
		),
		(
			"FG Pieces, WIP Pieces",
			"Completed plus rejected finished pieces, and the WIP pieces made with them.",
		),
		("RM Qty to FG, RM Qty to WIP", "Used Qty split by what the formula needs for each."),
		(
			"Used per FG Piece, Calculated per FG Piece",
			"RM Qty to FG, and the same part of Calculated Qty, divided by FG Pieces.",
		),
		(
			"Produced Length m, Consumed Length m",
			"l1 of the finished and WIP pieces times their qty, and l1 of the RM times Used Qty.",
		),
		(
			"Length Yield %, Weight Yield %",
			"Produced against consumed. Below 100 because of cut allowance and end pieces.",
		),
		("Produced Kg, Consumed Kg", "The same by item weight. Empty when an item has no weight."),
		(
			"RM Rate, RM Value Used, Excess Value",
			"The real cost per unit, the value used and the value of the excess.",
		),
		("Allowed Difference Value", "The value difference the rules allow for this row."),
		("Over Limit, Reason", "The row breaks today's qty or value rule, and why."),
		("Bypass, User", "The user ticked Bypass Qty Check, and who last changed the Job Card."),
		(
			"Stock Entry, STE Source",
			"Named: a manual Stock Entry has the Job Card number in its remarks, and its RM counts in this row. Named, other RM: the named entries used a different RM, which has its own row. Suggested: no entry names the Job Card, these issued the same RM near its date. They do not count.",
		),
		("Suggested Qty, Suggested Kg", "The RM of the suggested Stock Entry nearest in date."),
		("Excess % of Value", "In a grouped view: Excess Value as a share of RM Value Used."),
		("Attribute columns", "The sizes and quality of the item. With RM in the name, of the raw material."),
	]
	managers = [
		("Qty limit", "RIGPL Settings, RM Max Qty Difference Percent. Now: %g%%." % settings.qty_percent),
		(
			"Value limit",
			(
				"The higher of Min RM Excess Value (now %g) and RM Excess Percent (now %g%%), but not more than "
				"RM Max Difference Value (now %g)."
			)
			% (settings.min_value, settings.percent, settings.max_value),
		),
		("Effect", "Over Limit uses the settings of today, also for old Job Cards."),
		(
			"Manual entries",
			"Write the Job Card number in the remarks, for example JC2727451. Then the entry counts for that Job Card.",
		),
	]
	filters = [
		("From Date, To Date", "Job Cards posted in these dates. Default: the last month."),
		("View", "Chooses what 1 row is. The five options are below."),
		(
			"View: Job Cards",
			"One row for each RM row of a Job Card, with the reason, the user and Stock Entries.",
		),
		(
			"View: FG Item",
			"One row for each standard finished item and RM item. Made to order items are not in this view.",
		),
		("View: Made to Order", "One row for each Sales Order line and RM item of the made to order items."),
		("View: RM Item", "One row for each raw material."),
		("View: BOM Template", "One row for each BOM Template."),
		(
			"Attributes Of",
			"Says which item the five attribute filters below look at: the finished item or the raw material.",
		),
		("Base Material", "Only items of this material, for example HSS."),
		("Tool Type", "Only items of this tool type."),
		("Quality", "Only items of this quality. Select Base Material first."),
		("Series", "Only items of this series."),
		("Special Treatment", "Only items with this treatment."),
		("FG Item", "Only this finished item."),
		("FG Template", "Only finished items that are variants of this template."),
		("RM Item", "Only this raw material."),
		("RM Template", "Only raw materials that are variants of this template."),
		("Over Limit Only", "Only the rows that break the qty or value limit of today."),
		("Bypassed Only", "Only the rows where a user ticked Bypass Qty Check."),
	]
	return explainer_html(columns, managers, about, filters)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	view = filters.view or "Job Cards"
	rows, items = get_rows(filters)
	if view == "Job Cards":
		add_suggestions(rows)
	elif view == "FG Item":
		rows = [r for r in rows if not items.get(r.production_item, {}).get("made_to_order")]
	elif view == "Made to Order":
		rows = add_sales_orders([r for r in rows if items.get(r.production_item, {}).get("made_to_order")])
	data = get_groups(rows, VIEW_KEYS[view]) if view in VIEW_KEYS else rows
	columns, data = build(view, data, items)
	return columns, data, None, None, get_summary(rows)


def get_rows(filters):
	"""
	Returns (rows, {item: Item fields}). 1 row for each RM row of the submitted RM Job Cards in the
	dates that the user can read and that pass the filters. The rate is the real cost of the RM in the
	Stock Entries (Stock Ledger), not today's rate. Over Limit and the allowed difference are the
	rule of today (RIGPL Settings, get_rm_row_failure).
	"""
	job_cards = get_job_cards(filters)
	names = [d.name for d in job_cards]
	rm_rows, costs, wip_rows = get_rm_rows(names), get_rm_costs(names), get_wip_rows(names)
	entry_names = {}
	manual = get_manual_rm_costs(job_cards, entry_names)
	add_manual_only_rows(rm_rows, manual)
	items = get_items(job_cards, rm_rows, wip_rows)
	rm_atts = get_attribute_map(row.item_code for rows in rm_rows.values() for row in rows)
	job_cards, fg_atts = filter_job_cards(filters, job_cards, items)
	keys = [(d.name, row.item_code) for d in job_cards for row in rm_rows.get(d.name, [])]
	shares = get_fg_shares(job_cards, keys, wip_rows)
	weights = get_item_weights(items)
	settings = get_rm_check_settings()

	data = []
	for jc in job_cards:
		made_qty = flt(jc.total_completed_qty) + flt(jc.total_rejected_qty)
		lines = []
		for row in rm_rows.get(jc.name, []):
			key = (jc.name, row.item_code)
			linked_qty, linked_value = costs.get(key, (0, 0))
			manual_qty, manual_kg, manual_value = manual.get(key, (0, 0, 0))
			qty = flt(row.qty) + manual_qty
			value = (linked_value / linked_qty * flt(row.qty) if linked_qty else 0) + manual_value
			rate = value / qty if qty else 0
			calculated = flt(row.calculated_qty)
			excess_qty = max(0, qty - calculated) if calculated else 0
			reason = None
			if calculated:
				reason = get_rm_row_failure(frappe._dict(row, qty=qty), rate, made_qty, settings)
			share = shares.get(key, 1)
			weight = weights.get(row.item_code)
			kg = flt(row.qty) * weight if weight else None
			if manual_qty:
				linked_kg = kg if flt(row.qty) else 0
				kg = None if linked_kg is None or manual_kg is None else linked_kg + manual_kg
			lines.append(
				frappe._dict(
					job_card=jc.name,
					posting_date=jc.posting_date,
					bom_template=jc.bom_template,
					production_item=jc.production_item,
					sales_order_item=jc.sales_order_item,
					item_code=row.item_code,
					fg_pieces=made_qty,
					wip_pieces=sum(flt(w.qty) for w in wip_rows.get(jc.name, [])),
					calculated_qty=calculated,
					qty=qty,
					excess_qty=excess_qty,
					qty_fg=qty * share,
					qty_wip=qty * (1 - share),
					calculated_fg=calculated * share,
					rate=rate,
					used_value=value,
					excess_value=excess_qty * rate,
					allowed=get_rm_value_limit(calculated * rate, settings),
					over_limit=cint(bool(reason)),
					bypass=row.bypass_qty_check,
					reason=reason,
					user=jc.modified_by,
					ste=", ".join(entry_names.get(key, [])),
					ste_source="Named" if key in entry_names else None,
					consumed_kg=kg or None,
					consumed_m=get_consumed_length(qty, items.get(row.item_code), rm_atts.get(row.item_code)),
					fg_values=fg_atts[jc.name],
					rm_values=rm_atts.get(row.item_code, {}),
				)
			)
		set_other_rm_entries(lines)
		set_produced(lines, jc, wip_rows.get(jc.name, []), fg_atts, weights)
		data += [line for line in lines if passes(filters, line, items)]
	return data, items


def set_other_rm_entries(lines):
	"""A row without RM, on a Job Card whose named entries used a different RM, shows those entries."""
	named = [line.ste for line in lines if line.ste]
	for line in lines:
		if named and not line.qty:
			line.ste = ", ".join(dict.fromkeys(", ".join(named).split(", ")))
			line.ste_source = "Named, other RM"


def get_job_cards(filters):
	"""The RM Job Cards of the dates that the user can read, narrowed by the FG item filters."""
	permitted = permitted_names(
		"Process Job Card RIGPL",
		{"docstatus": 1, "posting_date": ("between", [filters.from_date, filters.to_date])},
	)
	return [
		d
		for d in get_rm_job_cards(filters.from_date, filters.to_date)
		if d.name in permitted and filters.item_code in (None, "", d.production_item)
	]


def add_manual_only_rows(rm_rows, manual):
	"""A row for an RM that only a manual Stock Entry used. It has no Calculated Qty."""
	for job_card, item in manual:
		rows = rm_rows.setdefault(job_card, [])
		if all(r.item_code != item for r in rows):
			rows.append(frappe._dict(item_code=item, qty=0, calculated_qty=0, bypass_qty_check=1))


def get_items(job_cards, rm_rows, wip_rows):
	names = {d.production_item for d in job_cards}
	names.update(r.item_code for rows in rm_rows.values() for r in rows)
	names.update(r.item_code for rows in wip_rows.values() for r in rows)
	items = {}
	for chunk in chunks(names):
		for d in frappe.get_all(
			"Item",
			filters={"name": ("in", chunk)},
			fields=["name", "description", "variant_of", "made_to_order", "stock_uom"],
		):
			items[d.name] = d
	return items


def get_wanted_attributes(filters):
	if filters.quality and not filters.bm:
		frappe.throw("Select Base Material to filter by Quality")
	return {a: v for a, v in get_attribute_values(filters).items() if v}


def filter_job_cards(filters, job_cards, items):
	"""
	Returns (Job Cards, {Job Card: FG attribute values}) after the FG filters. The values of a made
	to order item come from its Sales Order line, so the filters work for it too.
	"""
	if filters.item_template:
		job_cards = [
			d
			for d in job_cards
			if items.get(d.production_item, {}).get("variant_of") == filters.item_template
		]
	values = get_fg_attribute_values(job_cards, frappe.get_all("Item Attribute", pluck="name"))
	if filters.attributes_of != "RM Item":
		wanted = get_wanted_attributes(filters)
		job_cards = [d for d in job_cards if all(values[d.name].get(a) == v for a, v in wanted.items())]
	return job_cards, values


def passes(filters, line, items):
	"""The filters on 1 RM row."""
	if filters.over_limit_only and not line.over_limit:
		return False
	if filters.bypassed_only and not line.bypass:
		return False
	if filters.rm_item and line.item_code != filters.rm_item:
		return False
	if filters.rm_template and items.get(line.item_code, {}).get("variant_of") != filters.rm_template:
		return False
	if filters.attributes_of == "RM Item":
		wanted = get_wanted_attributes(filters)
		return all(line.rm_values.get(a) == v for a, v in wanted.items())
	return True


def get_consumed_length(qty, item, attributes):
	"""Metres of RM used. Only for an RM stocked in pieces that has a length."""
	length = flt((attributes or {}).get("l1_mm"))
	if not (item and item.stock_uom == "Nos" and length and qty):
		return None
	return qty * length / 1000


def get_output_total(outputs, per_piece):
	"""The sum of qty x per_piece(item) of [(item, qty)], or None when an item has no value."""
	total = 0
	for item, qty in outputs:
		value = per_piece(item)
		if not value:
			return None
		total += qty * value
	return total or None


def set_produced(lines, jc, wip_rows, fg_atts, weights):
	"""
	The length and weight of the FG and WIP pieces of 1 Job Card, shared over its RM rows by the RM
	that each used. The pieces count on 1 row, so a total does not count them twice.
	"""
	if not lines:
		return
	outputs = [(jc.production_item, lines[0].fg_pieces)] + [(w.item_code, flt(w.qty)) for w in wip_rows]
	outputs = [(item, qty) for item, qty in outputs if qty]
	wip_lengths = get_attribute_map([w.item_code for w in wip_rows], ["l1_mm"]) if wip_rows else {}

	def length(item):
		values = fg_atts[jc.name] if item == jc.production_item else wip_lengths.get(item, {})
		return flt(values.get("l1_mm")) / 1000

	totals = {
		"produced_m": get_output_total(outputs, length),
		"produced_kg": get_output_total(outputs, weights.get),
	}
	used = sum(line.qty for line in lines)
	for i, line in enumerate(lines):
		share = line.qty / used if used else int(i == 0)
		for fieldname, total in totals.items():
			line[fieldname] = total * share if total else None


def add_suggestions(rows):
	"""
	Puts on each row without RM the manual Stock Entries near its date that issued its RM and that
	name no Job Card. They are suggestions: no total counts them.
	"""
	empty = [r for r in rows if not r.qty and not r.ste_source]
	if not empty:
		return
	dates = [r.posting_date for r in empty]
	issues = get_unnamed_issues(
		add_days(min(dates), -SUGGEST_DAYS),
		add_days(max(dates), SUGGEST_DAYS),
		{r.item_code for r in empty},
	)
	weights = get_item_weights(r.item_code for r in empty)
	for row in empty:
		near = get_nearest_issues(row.posting_date, issues.get(row.item_code, []))
		if not near:
			continue
		row.ste = ", ".join(d.name for d in near)
		row.ste_source = "Suggested"
		row.suggested_qty = near[0].qty
		weight = weights.get(row.item_code)
		row.suggested_kg = near[0].qty * weight if weight else None


def get_nearest_issues(date, issues):
	near = [d for d in issues if abs(date_diff(d.posting_date, date)) <= SUGGEST_DAYS]
	near.sort(key=lambda d: (abs(date_diff(d.posting_date, date)), d.name))
	return near[:SUGGEST_COUNT]


def get_unnamed_issues(from_date, to_date, rm_items):
	"""{RM item: [(name, posting_date, qty)]} of the manual entries that name no Job Card."""
	entries = {
		d.name: d.posting_date
		for d in frappe.get_list(
			"Stock Entry",
			filters={
				"docstatus": 1,
				"purpose": ("in", MANUAL_PURPOSES),
				"posting_date": ("between", [from_date, to_date]),
				"process_job_card": ("is", "not set"),
			},
			fields=["name", "posting_date", "remarks"],
			limit_page_length=0,
		)
		if not parse_job_card_names(d.remarks)
	}
	issues = {}
	for chunk in chunks(entries):
		for d in frappe.get_all(
			"Stock Entry Detail",
			filters={
				"parent": ("in", chunk),
				"item_code": ("in", list(rm_items)),
				"s_warehouse": ("is", "set"),
			},
			fields=["parent", "item_code", "sum(transfer_qty) as qty"],
			group_by="parent, item_code",
		):
			issues.setdefault(d.item_code, []).append(
				frappe._dict(name=d.parent, posting_date=entries[d.parent], qty=flt(d.qty))
			)
	return issues


def add_sales_orders(rows):
	"""Adds the Sales Order, customer and description of each line that the user can read."""
	lines = get_sales_order_lines({r.sales_order_item for r in rows if r.sales_order_item})
	rows = [r for r in rows if r.sales_order_item in lines]
	for row in rows:
		line = lines[row.sales_order_item]
		row.sales_order = line.parent
		row.customer = line.order.customer_name
		row.so_description = strip_html_tags(line.description or "").strip()
	return rows


def get_groups(rows, keys):
	"""The rows summed by `keys`, the highest Excess Value first."""
	groups = {}
	for row in rows:
		groups.setdefault(tuple(row[k] for k in keys), []).append(row)
	data = [sum_group(group) for group in groups.values()]
	data.sort(key=lambda g: (-g.excess_value, -g.used_value))
	return data


def sum_group(rows):
	group = frappe._dict(rows[0])
	for n in (*NUMBERS, "calculated_fg"):
		group[n] = sum(flt(r[n]) for r in rows)
	# 1 Job Card counts its pieces once, also with 2 RM rows
	pieces = {r.job_card: r for r in rows}
	group.job_cards = len(pieces)
	for n in ("fg_pieces", "wip_pieces"):
		group[n] = sum(r[n] for r in pieces.values())
	for produced, consumed in PAIRS:
		both = [r for r in rows if r.get(produced) and r.get(consumed)]
		group[produced] = sum(r[produced] for r in both) or None
		group[consumed] = sum(r[consumed] for r in both) or None
	group.excess_percent = group.excess_value / group.used_value * 100 if group.used_value else 0
	group.over_limit = len({r.job_card for r in rows if r.over_limit})
	group.bypassed = sum(cint(r.bypass) for r in rows)
	return group


def add_ratios(row, per_piece):
	for field, qty in (("used_per_piece", row.qty_fg), ("calculated_per_piece", row.calculated_fg)):
		row[field] = qty / row.fg_pieces if per_piece and row.fg_pieces else None
	for field, (produced, consumed) in zip(("length_yield", "weight_yield"), PAIRS):
		both = row.get(produced) and row.get(consumed)
		row[field] = row[produced] / row[consumed] * 100 if both else None


def column(fieldname, label, fieldtype="Float", width=100, options=None):
	return {
		"fieldname": fieldname,
		"label": label,
		"fieldtype": fieldtype,
		"width": width,
		"options": options,
	}


def item_columns(rows, items, field, values_field, prefix):
	"""
	The description and attribute columns of the items in `field`, set on the rows. The attribute
	columns come from the Item templates, or the Made to Order Item Attributes of a special item.
	"""
	names = {r[field] for r in rows}
	templates = {items.get(d, {}).get("variant_of") for d in names} - {None, ""}
	special = [
		r for r in rows if field == "production_item" and not items.get(r[field], {}).get("variant_of")
	]
	docs = (
		get_mto_docs({r.sales_order_item for r in special if r.sales_order_item}).values() if special else []
	)
	details = get_attribute_details([*templates, *docs], ("Item", MTO_DOCTYPE))
	details = [
		a
		for a in details
		if a.name not in HIDDEN_ATTRIBUTES and any(r[values_field].get(a.name) is not None for r in rows)
	]
	columns = [column(f"{prefix}description", f"{prefix.upper().replace('_', ' ')}Description", "Data", 300)]
	for i, att in enumerate(details):
		label = f"{prefix.upper().replace('_', ' ')}{att.name_in_template}"
		numeric = att.numeric_values
		columns.append(
			column(f"{prefix}att_{i}", label, "Float" if numeric else "Data", 80 if numeric else 110)
		)
	for row in rows:
		row[f"{prefix}description"] = items.get(row[field], {}).get("description")
		for i, att in enumerate(details):
			value = row[values_field].get(att.name)
			row[f"{prefix}att_{i}"] = flt(value) if att.numeric_values and value is not None else value
	return columns


def build(view, rows, items):
	"""(columns, data) of the view."""
	grouped = view in VIEW_KEYS
	has_fg = view in ("Job Cards", "FG Item", "Made to Order")
	has_rm = view != "BOM Template"
	sort_keys = get_item_sort_keys(r.production_item for r in rows)
	if not grouped:
		rows.sort(key=lambda r: (r.posting_date, r.job_card))
	elif view == "FG Item":
		rows.sort(key=lambda r: (-r.excess_value, sort_keys.get(r.production_item, ())))
	for row in rows:
		add_ratios(row, has_rm)

	columns = []
	if view == "Job Cards":
		columns += [
			column("job_card", "Job Card", "Link", 110, "Process Job Card RIGPL"),
			column("posting_date", "Date", "Date", 90),
		]
	if view == "Made to Order":
		columns += [
			column("sales_order", "Sales Order", "Link", 120, "Sales Order"),
			column("customer", "Customer", "Data", 180),
			column("so_description", "SO Description", "Data", 300),
		]
	if view in ("Job Cards", "BOM Template"):
		columns.append(column("bom_template", "BOM Template", "Link", 110, "BOM Template RIGPL"))
	if has_fg:
		columns.append(column("production_item", "FG Item", "Link", 130, "Item"))
		columns += item_columns(rows, items, "production_item", "fg_values", "")
	if has_rm:
		columns.append(column("item_code", "RM Item", "Link", 130, "Item"))
		columns += item_columns(rows, items, "item_code", "rm_values", "rm_")
		for row in rows:
			row.rm_uom = items.get(row.item_code, {}).get("stock_uom")
		columns.append(column("rm_uom", "RM UOM", "Data", 70))
	columns += get_number_columns(view)
	fields = [c["fieldname"] for c in columns]
	return columns, [blank_zeros([row.get(f) for f in fields]) for row in rows]


def get_number_columns(view):
	grouped = view in VIEW_KEYS
	has_rm = view != "BOM Template"
	columns = [column("job_cards", "Job Cards", "Int", 90)] if grouped else []
	columns += [column("fg_pieces", "FG Pieces"), column("wip_pieces", "WIP Pieces")]
	if has_rm:
		columns += [
			column("calculated_qty", "Calculated Qty", width=110),
			column("qty", "Used Qty"),
			column("excess_qty", "Excess Qty"),
			column("qty_fg", "RM Qty to FG", width=110),
			column("qty_wip", "RM Qty to WIP", width=110),
			column("used_per_piece", "Used per FG Piece", width=120),
			column("calculated_per_piece", "Calculated per FG Piece", width=150),
		]
	columns += [
		column("produced_m", "Produced Length m", width=140),
		column("consumed_m", "Consumed Length m", width=140),
		column("length_yield", "Length Yield %", "Percent", 110),
		column("produced_kg", "Produced Kg", width=110),
		column("consumed_kg", "Consumed Kg", width=110),
		column("weight_yield", "Weight Yield %", "Percent", 110),
	]
	if not grouped:
		columns.append(column("rate", "RM Rate", "Currency", 90))
	columns += [
		column("used_value", "RM Value Used", "Currency", 120),
		column("excess_value", "Excess Value", "Currency", 110),
	]
	if grouped:
		return [
			*columns,
			column("excess_percent", "Excess % of Value", "Percent", 110),
			column("over_limit", "Over Limit", "Int", 90),
			column("bypassed", "Bypassed", "Int", 90),
		]
	return [
		*columns,
		column("allowed", "Allowed Difference Value", "Currency", 120),
		column("over_limit", "Over Limit", "Check", 80),
		column("bypass", "Bypass", "Check", 70),
		column("reason", "Reason", "Data", 300),
		column("user", "User", "Link", 140, "User"),
		column("ste", "Stock Entry", "Data", 200),
		column("ste_source", "STE Source", "Data", 90),
		column("suggested_qty", "Suggested Qty", width=110),
		column("suggested_kg", "Suggested Kg", width=110),
	]


def get_summary(rows):
	"""The total cards of the rows. A yield counts only the rows that have both of its values."""

	def card(label, value, datatype="Float"):
		return {"label": label, "value": value, "datatype": datatype}

	cards = [
		card("RM Value Used", sum(r.used_value for r in rows), "Currency"),
		card("Excess Value", sum(r.excess_value for r in rows), "Currency"),
	]
	for (produced, consumed), kind, unit in zip(PAIRS, ("Length", "Weight"), ("m", "Kg")):
		both = [r for r in rows if r.get(produced) and r.get(consumed)]
		made, used = sum(r[produced] for r in both), sum(r[consumed] for r in both)
		cards += [
			card(f"Produced {unit}", made),
			card(f"Consumed {unit}", used),
			card(f"{kind} Yield %", made / used * 100 if used else 0, "Percent"),
			card(f"Rows without {kind}", len(rows) - len(both), "Int"),
		]
	return cards
