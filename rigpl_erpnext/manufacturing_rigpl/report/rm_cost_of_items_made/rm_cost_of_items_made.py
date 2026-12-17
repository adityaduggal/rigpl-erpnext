# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
The real cost of the RM of the items made in 2 periods, by FG attributes. For example the RM cost
of each HSS Punch in 2025 against 2026.
"""

import frappe
from frappe.utils import add_years, flt, get_first_day, getdate, nowdate, strip_html_tags

from rigpl_erpnext.manufacturing_rigpl.utils.rm_cost_utils import (
	add_usage,
	get_fg_attribute_values,
	get_fg_shares,
	get_item_weights,
	get_manual_rm_costs,
	get_rm_costs,
	get_rm_job_cards,
)
from rigpl_erpnext.utils.attribute_query import QUERY_ATTRIBUTES
from rigpl_erpnext.utils.item_attribute_utils import chunks, get_attribute_map, get_item_sort_keys
from rigpl_erpnext.utils.report_utils import blank_zeros, explainer_html, permitted_names
from rigpl_erpnext.utils.stock_utils import get_reorder_levels

DEFAULT_GROUP_BY = ["Base Material", "Tool Type"]
PERIOD_FIELDS = ("pieces", "rm_qty", "rm_cost", "wip_cost")
QUALITY = "Quality"
# Item Wise attribute columns: (label, attribute, is a number)
ITEM_ATTRIBUTES = (
	("Base Material", "Base Material", False),
	(QUALITY, QUALITY, False),
	("Tool Type", "Tool Type", False),
	("Special Treatment", "Special Treatment", False),
	("d1", "d1_mm", True),
	("w1", "w1_mm", True),
	("l1", "l1_mm", True),
	("d2", "d2_mm", True),
	("l2", "l2_mm", True),
)


@frappe.whitelist()
def get_explainer():
	"""The help below the report: its use, its results and its columns."""
	about = [
		(
			"Purpose",
			"Compare the real raw material cost per piece of the items made in two periods, for example HSS Punches last year against this year.",
		),
		(
			"How it works",
			"It takes the submitted Job Cards of the raw material operations in each period and adds the FIFO cost of the raw material in their Stock Entries. Where a Job Card bypasses the RM Qty Check, it also adds the manual Material Issue and Repack entries that name the Job Card in their remarks. Pieces are completed plus rejected qty. Where a Job Card also made WIP pieces, the BOM Template formula splits its RM, and only the part of the finished pieces counts.",
		),
		(
			"How to use it",
			"1. Set Period 1 and Period 2 (default: last year to the same day, and this year). 2. View Comparison sums by the Group By attributes. View Item Wise shows one row for each finished item and RM item, with the descriptions, sizes and ROL of both. Set Sort By to FG ROL or RM ROL to see the high ROL items first. View Price vs Usage shows why the cost per piece of each item changed between the periods, the largest money impact first. View Made to Order shows one row for each Sales Order line of a made to order item, with its selling value and RM margin, the lowest margin first. 3. Narrow with Item Code, Base Material, Tool Type, template or BOM Template.",
		),
		(
			"Final result",
			"RM cost per piece in each period and the change %. A rise can mean a higher material rate, a different item mix or more waste. Check RM Wastage Analysis to separate waste from price.",
		),
		(
			"Limits",
			"Only raw material cost: no process, labour or overhead cost. Only items with Job Cards, so from 2020. A change in sizes inside a group also moves the cost per piece.",
		),
	]
	columns = [
		(
			"Attribute columns",
			"Comparison: the group of the finished item. Item Wise: the sizes and quality of the item, and with RM in the name those of the raw material.",
		),
		(
			"ROL, RM ROL",
			"Item Wise only: the highest warehouse reorder level of the item and of the raw material.",
		),
		(
			"Made to Order: Sales Order to Selling Value",
			"The Sales Order line: its description, order qty, net rate and net value in company currency. Sizes come from the Made to Order Item Attributes.",
		),
		(
			"Made to Order: RM Margin, RM Margin %",
			"Selling Value less the RM cost of all Job Cards of the line. It is not gross profit: there is no process cost. Check Pieces Made against Order Qty: with fewer pieces made, the margin is too high. Empty without a selling value or an RM cost.",
		),
		(
			"Price vs Usage: From RM Price",
			"The change of the RM rate for the RM used in both periods, at the usage of Period 2. A purchase matter.",
		),
		(
			"Price vs Usage: From Usage and RM Choice",
			"The rest of the change: more or less RM per piece, or a different RM. RM Changed is ticked when the list of RM items differs. A shop floor matter.",
		),
		("Price vs Usage: Cost Impact on P2", "Change per Piece x Pieces P2: what the change cost in money."),
		("Cards above the table", "The totals of the rows of the view."),
		("Pieces P1 / P2", "Completed plus rejected qty of the period."),
		("RM Qty P1 / P2", "Raw material qty used, in its stock UOM. A group can mix units."),
		("RM Kg P1 / P2", "Item Wise only: the weight of that RM. Empty when the RM item has no weight."),
		("Manual STE Cost P1 / P2", "Item Wise only: the part of RM Cost from the manual Stock Entries."),
		("RM Cost P1 / P2", "FIFO cost of that raw material, for the finished pieces only."),
		(
			"RM Cost to WIP P1 / P2",
			"The RM cost that went into WIP pieces of the same Job Cards. It is not in RM Cost.",
		),
		("RM Cost per Piece P1 / P2", "RM Cost divided by Pieces."),
		("Change % (per Piece)", "Period 2 against Period 1. Empty when one period has no pieces."),
	]
	managers = [
		(
			"Data",
			"A wrong value comes from the Job Card or its Stock Entry, or from the purchase rate of the raw material.",
		),
		(
			"Manual entries",
			"Write the Job Card number in the remarks, for example JC2727451. An entry that names several Job Cards is shared by their pieces. RM returned by a Repack is taken off the cost.",
		),
		(
			"Grouping",
			"Groups come from Item attributes. A blank group means the item has no value for that attribute.",
		),
	]
	filters = [
		("View", "Chooses the question the report answers. The four options are below."),
		(
			"View: Comparison",
			"Totals by group, Period 1 against Period 2. Use it for the overall picture: did a type of tool get costlier per piece? Rows are set by Group By.",
		),
		(
			"View: Item Wise",
			"One row for each finished item and RM item, with the descriptions, sizes and ROL of both. Use it to see what RM an item took, how much and at what cost.",
		),
		(
			"View: Price vs Usage",
			"One row for each finished item made in both periods. It splits the change in cost per piece into RM price against usage and choice of RM. Use it to decide if a rise is a purchase or a shop floor matter. No Made to Order items.",
		),
		(
			"View: Made to Order",
			"One row for each Sales Order line of a made to order item, with selling value and RM margin, the lowest first. A Job Card in either period selects the line; its cost counts all its Job Cards.",
		),
		("Item Code", "Only this finished item (not an RM item). All views."),
		(
			"Period 1 From, Period 1 To",
			"The older period, by the posting date of the Job Card. Default: 1 January of last year to the same day as today, one year ago.",
		),
		(
			"Period 2 From, Period 2 To",
			"The newer period. Default: 1 January of this year to today. Change % compares Period 2 with Period 1.",
		),
		(
			"Group By",
			"Comparison only. Item Attributes that make 1 row, for example Base Material and Tool Type (the default when empty), or add d1_mm for a row for each diameter. A blank cell means the item does not have that attribute.",
		),
		("Base Material", "Only finished items of this material, for example HSS or Carbide. All views."),
		("Tool Type", "Only finished items of this tool type, for example Square Tool Bits. All views."),
		("Item Template", "Only the variants of this Item template. All views."),
		("BOM Template", "Only Job Cards whose Process Sheet uses this BOM Template. All views."),
		(
			"Sort By",
			"Item Wise: Item (the usual item order), FG ROL or RM ROL, highest first. Price vs Usage: FG ROL, else the largest money impact first. Not used in Comparison and Made to Order.",
		),
	]
	return explainer_html(columns, managers, about, filters)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if filters.view == "Made to Order":
		columns, data = get_made_to_order(filters)
		return columns, data, None, None, get_made_to_order_summary(columns, data)
	if filters.view == "Price vs Usage":
		return get_price_usage(filters)
	if filters.view == "Item Wise":
		periods = list(get_period_usage(filters, get_item_attributes()))
		columns, data = get_item_wise(filters, periods)
		return columns, data, None, None, get_period_summary(periods) + get_no_kg_summary(columns, data)
	group_by = get_group_by(filters)
	periods = list(get_period_usage(filters, group_by))
	data = get_data(filters, group_by, periods)
	return get_columns(group_by, filters), data, None, None, get_period_summary(periods)


def get_item_attributes():
	"""The Item Attributes behind the ITEM_ATTRIBUTES columns."""
	return [a for _label, a, _number in ITEM_ATTRIBUTES if a != QUALITY] + list(QUERY_ATTRIBUTES["quality"])


def card(label, value, datatype="Currency"):
	return {"label": label, "value": value, "datatype": datatype}


def get_period_summary(periods):
	"""The total cards of the 2 periods: RM cost, and the part of it from manual Stock Entries."""
	cost, manual, wip = {1: 0, 2: 0}, {1: 0, 2: 0}, {1: 0, 2: 0}
	for n, job_cards, _values, usage in periods:
		for jc in job_cards:
			for used in usage.get(jc.name, {}).values():
				cost[n] += used.cost
				manual[n] += used.manual_cost
				wip[n] += used.wip_cost
	return (
		[card(f"RM Cost P{n}", cost[n]) for n in (1, 2)]
		+ [card(f"Manual Entry Cost P{n}", manual[n]) for n in (1, 2)]
		+ [card(f"RM Cost to WIP P{n}", wip[n]) for n in (1, 2)]
	)


def get_values(columns, data, fieldname):
	i = [c["fieldname"] for c in columns].index(fieldname)
	return [row[i] for row in data]


def get_no_kg_summary(columns, data):
	"""The number of Item Wise rows that have an RM cost but no RM weight."""
	missing = set()
	for n in (1, 2):
		costs, kgs = get_values(columns, data, f"p{n}_rm_cost"), get_values(columns, data, f"p{n}_rm_kg")
		missing.update(i for i, (cost, kg) in enumerate(zip(costs, kgs)) if cost and not kg)
	return [card("Rows without RM Kg", len(missing), "Int")]


def get_made_to_order_summary(columns, data):
	"""The totals of the lines that have a margin."""
	margins = get_values(columns, data, "margin")

	def total(fieldname):
		return sum(flt(v) for v, m in zip(get_values(columns, data, fieldname), margins) if m is not None)

	value, margin = total("value"), total("margin")
	kgs = get_values(columns, data, "rm_kg")
	return [
		card("Selling Value", value),
		card("RM Cost", total("rm_cost")),
		card("RM Margin", margin),
		card("RM Margin %", margin / value * 100 if value else 0, "Percent"),
		card("Manual Entry Cost", total("manual_cost")),
		card("Lines without RM Kg", sum(1 for kg in kgs if not kg), "Int"),
	]


def get_group_by(filters):
	group_by = filters.group_by or DEFAULT_GROUP_BY
	return frappe.parse_json(group_by) if isinstance(group_by, str) else list(group_by)


def get_periods(filters):
	"""[(label, from, to)] of the 2 periods. Default: last year, and this year to today."""
	today = getdate(nowdate())
	this_year = get_first_day(today.replace(month=1))
	p1 = (
		getdate(filters.from_date_1 or add_years(this_year, -1)),
		getdate(filters.to_date_1 or add_years(today, -1)),
	)
	p2 = (getdate(filters.from_date_2 or this_year), getdate(filters.to_date_2 or today))
	return [(f"P1 {p1[0]} to {p1[1]}", *p1), (f"P2 {p2[0]} to {p2[1]}", *p2)]


def get_columns(group_by, filters):
	columns = [
		{"fieldname": f"att_{i}", "label": attribute, "fieldtype": "Data", "width": 130}
		for i, attribute in enumerate(group_by)
	]
	for n, (_label, _from, _to) in enumerate(get_periods(filters), start=1):
		columns += [
			{"fieldname": f"p{n}_pieces", "label": f"Pieces P{n}", "fieldtype": "Float", "width": 90},
			{"fieldname": f"p{n}_rm_qty", "label": f"RM Qty P{n}", "fieldtype": "Float", "width": 90},
			{"fieldname": f"p{n}_rm_cost", "label": f"RM Cost P{n}", "fieldtype": "Currency", "width": 110},
			{
				"fieldname": f"p{n}_per_piece",
				"label": f"RM Cost per Piece P{n}",
				"fieldtype": "Currency",
				"width": 120,
			},
		]
	columns.append(
		{"fieldname": "change", "label": "Change % (per Piece)", "fieldtype": "Percent", "width": 110}
	)
	return columns


def get_data(filters, group_by, periods):
	"""
	Returns 1 row for each group of FG attribute values. RM cost is
	the real FIFO cost of the Stock Entries of the submitted RM Job Cards, linked and manual.
	Pieces are the completed and rejected qty of these Job Cards.
	"""
	groups = {}
	for n, job_cards, values, usage in periods:
		for jc in job_cards:
			key = tuple(values[jc.name].get(attribute) or "" for attribute in group_by)
			g = groups.setdefault(
				key, frappe._dict(**{f"p{i}_{f}": 0 for i in (1, 2) for f in PERIOD_FIELDS})
			)
			g[f"p{n}_pieces"] += get_pieces(jc)
			for used in usage.get(jc.name, {}).values():
				g[f"p{n}_rm_qty"] += used.qty
				g[f"p{n}_rm_cost"] += used.cost
				g[f"p{n}_wip_cost"] += used.wip_cost
	data = []
	for key in sorted(groups):
		g = groups[key]
		row = list(key)
		per_piece = []
		for n in (1, 2):
			pieces, cost = g[f"p{n}_pieces"], g[f"p{n}_rm_cost"]
			per_piece.append(cost / pieces if pieces else 0)
			row += [pieces, g[f"p{n}_rm_qty"], cost, per_piece[-1]]
		row.append(change_percent(*per_piece))
		data.append(blank_zeros(row))
	return data


def get_pieces(jc):
	return flt(jc.total_completed_qty) + flt(jc.total_rejected_qty)


def change_percent(old, new):
	return (new - old) / old * 100 if old and new else 0


def get_period_usage(filters, attributes, with_usage=True):
	"""Yields (period number, Job Cards, {Job Card: attribute values}, usage) of the 2 periods."""
	wanted = {
		attribute: value
		for attribute, value in (("Base Material", filters.bm), ("Tool Type", filters.tt))
		if value
	}
	attributes = list(dict.fromkeys([*attributes, *wanted]))
	for n, (_label, from_date, to_date) in enumerate(get_periods(filters), start=1):
		job_cards = get_job_cards(filters, from_date, to_date)
		values = get_fg_attribute_values(job_cards, attributes)
		job_cards = [d for d in job_cards if all(values[d.name].get(a) == v for a, v in wanted.items())]
		yield n, job_cards, values, get_usage(job_cards) if with_usage else {}


def get_job_cards(filters, from_date, to_date):
	"""The RM Job Cards of the period that the user can read, narrowed by the filters."""
	permitted = permitted_names(
		"Process Job Card RIGPL", {"docstatus": 1, "posting_date": ("between", [from_date, to_date])}
	)
	job_cards = [d for d in get_rm_job_cards(from_date, to_date, filters.bom_template) if d.name in permitted]
	if filters.item_code:
		job_cards = [d for d in job_cards if d.production_item == filters.item_code]
	if filters.item_template:
		templates = {}
		for chunk in chunks(d.production_item for d in job_cards):
			templates.update(
				frappe.get_all(
					"Item", filters={"name": ("in", chunk)}, fields=["name", "variant_of"], as_list=True
				)
			)
		job_cards = [d for d in job_cards if templates.get(d.production_item) == filters.item_template]
	return job_cards


def get_usage(job_cards):
	"""
	{Job Card: {RM item: qty, kg, cost, manual_cost, wip_cost}} of the linked and manual Stock
	Entries. All but wip_cost are the part of the FG pieces.
	"""
	linked = get_rm_costs(d.name for d in job_cards)
	manual = get_manual_rm_costs(job_cards)
	weights = get_item_weights([item for _jc, item in linked])
	total = {}
	for (job_card, item), (qty, cost) in linked.items():
		add_usage(total, (job_card, item), qty, qty * weights[item] if item in weights else None, cost)
	for key, (qty, kg, cost) in manual.items():
		add_usage(total, key, qty, kg, cost)
	shares = get_fg_shares(job_cards, total)
	usage = {}
	for (job_card, item), (qty, kg, cost) in total.items():
		manual_cost = manual.get((job_card, item), (0, 0, 0))[2]
		share = shares.get((job_card, item), 1)
		usage.setdefault(job_card, {})[item] = frappe._dict(
			qty=qty * share,
			kg=None if kg is None else kg * share,
			cost=cost * share,
			manual_cost=manual_cost * share,
			wip_cost=cost * (1 - share),
		)
	return usage


def get_item_wise(filters, periods):
	"""1 row for each FG item and RM item, with the sizes and ROL of both, and both periods."""
	attributes = get_item_attributes()
	rows = get_item_wise_rows(periods)
	rm_items = {key[1] for key in rows if key[1]}
	items = {key[0] for key in rows} | rm_items
	details = {}
	for chunk in chunks(items):
		for d in frappe.get_all(
			"Item", filters={"name": ("in", chunk)}, fields=["name", "description", "stock_uom"]
		):
			details[d.name] = d
	return build_item_wise(
		filters,
		rows,
		details,
		get_item_sort_keys(key[0] for key in rows),
		get_attribute_map(rm_items, attributes),
		get_reorder_levels(items),
	)


def get_item_wise_rows(periods):
	"""{(FG item, RM item, attribute values): totals of the 2 periods}. RM item is "" without RM."""
	rows = {}
	for n, job_cards, values, usage in periods:
		for jc in job_cards:
			cells = get_cells(values[jc.name])
			for rm_item, used in (usage.get(jc.name) or {"": None}).items():
				row = rows.setdefault((jc.production_item, rm_item, cells), {1: new_total(), 2: new_total()})
				total = row[n]
				total.pieces += get_pieces(jc)
				if used:
					total.qty += used.qty
					total.cost += used.cost
					total.wip_cost += flt(used.wip_cost)
					total.manual_cost += used.manual_cost
					total.kg = None if total.kg is None or used.kg is None else total.kg + used.kg
	return rows


def get_made_to_order(filters):
	"""
	1 row for each Sales Order line of a Made to Order item that has an RM Job Card in a period:
	its selling value less the RM cost of all its Job Cards. The lowest margin first.
	"""
	attributes = [a for _label, a, _number in ITEM_ATTRIBUTES if a != QUALITY] + list(
		QUERY_ATTRIBUTES["quality"]
	)
	job_cards = [
		jc for _n, cards, _values, _usage in get_period_usage(filters, attributes, False) for jc in cards
	]
	mto_items = set()
	for chunk in chunks(d.production_item for d in job_cards):
		mto_items.update(
			frappe.get_all("Item", filters={"name": ("in", chunk), "made_to_order": 1}, pluck="name")
		)
	lines = get_sales_order_lines(
		{d.sales_order_item for d in job_cards if d.production_item in mto_items and d.sales_order_item}
	)

	# All the Job Cards of a line, also those outside the periods: else the cost is not complete
	permitted = permitted_names("Process Job Card RIGPL", {"docstatus": 1, "sales_order_item": ("is", "set")})
	job_cards = [d for d in get_rm_job_cards(sales_order_items=list(lines)) if d.name in permitted]
	values = get_fg_attribute_values(job_cards, attributes)
	usage = get_usage(job_cards)

	rm_items = {item for used in usage.values() for item in used}
	rm_details = {}
	for chunk in chunks(rm_items):
		for d in frappe.get_all("Item", filters={"name": ("in", chunk)}, fields=["name", "description"]):
			rm_details[d.name] = d.description
	return build_made_to_order(lines, job_cards, values, usage, rm_details)


def get_sales_order_lines(names):
	"""{Sales Order Item: line with its Sales Order} of the submitted Sales Orders the user can read."""
	items = []
	for chunk in chunks(names):
		items += frappe.get_all(
			"Sales Order Item",
			filters={"name": ("in", chunk), "docstatus": 1},
			fields=["name", "parent", "item_code", "description", "qty", "base_net_rate", "base_net_amount"],
		)
	orders = {}
	for chunk in chunks(d.parent for d in items):
		for d in frappe.get_list(
			"Sales Order",
			filters={"name": ("in", chunk)},
			fields=["name", "customer_name", "transaction_date"],
			limit_page_length=0,
		):
			orders[d.name] = d
	return {d.name: frappe._dict(d, order=orders[d.parent]) for d in items if d.parent in orders}


def build_made_to_order(lines, job_cards, values, usage, rm_details):
	"""(columns, data) of the Made to Order view."""
	rows = {}
	for jc in job_cards:
		row = rows.setdefault(
			jc.sales_order_item,
			frappe._dict(cells=get_cells(values[jc.name]), pieces=0, rm=new_total(), rm_items=set()),
		)
		row.pieces += flt(jc.total_completed_qty)
		for rm_item, used in usage.get(jc.name, {}).items():
			row.rm_items.add(rm_item)
			row.rm.cost += used.cost
			row.rm.manual_cost += used.manual_cost
			row.rm.kg = None if row.rm.kg is None or used.kg is None else row.rm.kg + used.kg

	used_attributes = get_used_attributes(row.cells for row in rows.values())
	columns = [
		column("sales_order", "Sales Order", "Link", 120, "Sales Order"),
		column("so_date", "SO Date", "Date", 90),
		column("customer", "Customer", "Data", 200),
		column("item", "Item", "Link", 130, "Item"),
		column("description", "SO Description", "Data", 320),
		*(attribute_column(f"att_{i}", ITEM_ATTRIBUTES[i][0], i) for i in used_attributes),
		column("order_qty", "Order Qty", "Float", 90),
		column("pieces", "Pieces Made", "Float", 100),
		column("rate", "Selling Rate", "Currency", 100),
		column("value", "Selling Value", "Currency", 110),
		column("rm_items", "RM Items", "Data", 140),
		column("rm_description", "RM Description", "Data", 300),
		column("rm_kg", "RM Kg", "Float", 80),
		column("manual_cost", "Manual STE Cost", "Currency", 120),
		column("rm_cost", "RM Cost", "Currency", 110),
		column("margin", "RM Margin", "Currency", 110),
		column("margin_percent", "RM Margin %", "Percent", 100),
	]
	data = []
	for name, row in rows.items():
		line = lines[name]
		value = flt(line.base_net_amount)
		# No margin without a selling value or an RM cost: it would read as a full loss or a full profit
		margin = value - row.rm.cost if value and row.rm.cost else None
		rm_items = sorted(row.rm_items)
		data.append(
			blank_zeros(
				[
					line.parent,
					line.order.transaction_date,
					line.order.customer_name,
					line.item_code,
					strip_html_tags(line.description or "").strip(),
					*(get_value(row.cells, i) for i in used_attributes),
					line.qty,
					row.pieces,
					line.base_net_rate,
					value,
					", ".join(rm_items),
					", ".join(rm_details.get(d) or d for d in rm_items),
					row.rm.kg if rm_items else None,
					row.rm.manual_cost,
					row.rm.cost,
				]
			)
		)
		# A margin of 0 is a result, not an empty cell
		data[-1] += [margin, None if margin is None else margin / value * 100]
	data.sort(key=lambda d: (d[-1] is None, d[-1] or 0, d[0]))
	return columns, data


def get_price_usage(filters):
	"""
	1 row for each FG item made in both periods: the change of its RM cost per piece, split into the
	part from the RM price and the part from the usage and the RM choice. Not for Made to Order items.
	"""
	periods = list(get_period_usage(filters, get_item_attributes()))
	items = get_item_totals(periods)
	rm_items = {item for row in items.values() for n in (1, 2) for item in row[n].rm}
	details = {}
	for chunk in chunks({*items, *rm_items}):
		for d in frappe.get_all(
			"Item", filters={"name": ("in", chunk)}, fields=["name", "description", "made_to_order"]
		):
			details[d.name] = d
	items = {name: row for name, row in items.items() if not details.get(name, {}).get("made_to_order")}
	columns, data = build_price_usage(filters, items, details, get_reorder_levels(set(items)))

	def total(fieldname):
		pieces = get_values(columns, data, "p2_pieces")
		return sum(flt(v) * flt(p) for v, p in zip(get_values(columns, data, fieldname), pieces))

	summary = [
		card("Items Compared", len(data), "Int"),
		card("Cost Impact on P2", total("change_piece")),
		card("From RM Price", total("price_effect")),
		card("From Usage and RM Choice", total("usage_effect")),
	]
	return columns, data, None, None, summary


def get_item_totals(periods):
	"""{FG item: {period: pieces, rm: {RM item: [qty, cost]}}}, and the attribute cells of the item."""
	items = {}
	for n, job_cards, values, usage in periods:
		for jc in job_cards:
			row = items.setdefault(
				jc.production_item,
				{
					"cells": get_cells(values[jc.name]),
					1: frappe._dict(pieces=0, rm={}),
					2: frappe._dict(pieces=0, rm={}),
				},
			)
			row[n].pieces += get_pieces(jc)
			for rm_item, used in usage.get(jc.name, {}).items():
				total = row[n].rm.setdefault(rm_item, [0, 0])
				total[0] += used.qty
				total[1] += used.cost
	return items


def split_change(p1, p2):
	"""
	(cost per piece P1, P2, price effect) of 1 FG item. The price effect is the rate change of the RM
	items used in both periods, at the usage of P2. The rest of the change is usage and RM choice.
	"""
	per_piece = [sum(cost for _qty, cost in p.rm.values()) / p.pieces for p in (p1, p2)]
	price = 0
	for rm_item, (qty, cost) in p2.rm.items():
		old_qty, old_cost = p1.rm.get(rm_item, (0, 0))
		if qty and old_qty:
			price += qty / p2.pieces * (cost / qty - old_cost / old_qty)
	return per_piece[0], per_piece[1], price


def build_price_usage(filters, items, details, levels):
	"""(columns, data), the highest cost impact first, or the highest FG ROL."""
	used = get_used_attributes(row["cells"] for row in items.values())
	columns = [
		column("item", "Item", "Link", 130, "Item"),
		column("description", "Description", "Data", 300),
		column("rol", "ROL", "Float", 80),
		*(attribute_column(f"att_{i}", ITEM_ATTRIBUTES[i][0], i) for i in used),
		column("rm_1", "RM P1", "Data", 130),
		column("rm_description_1", "RM Description P1", "Data", 280),
		column("rm_2", "RM P2", "Data", 130),
		column("rm_description_2", "RM Description P2", "Data", 280),
		column("rm_changed", "RM Changed", "Check", 90),
		column("p1_pieces", "Pieces P1", "Float", 90),
		column("p2_pieces", "Pieces P2", "Float", 90),
		column("p1_per_piece", "RM Cost per Piece P1", "Currency", 120),
		column("p2_per_piece", "RM Cost per Piece P2", "Currency", 120),
		column("change_piece", "Change per Piece", "Currency", 110),
		column("price_effect", "From RM Price", "Currency", 110),
		column("usage_effect", "From Usage and RM Choice", "Currency", 150),
		column("change", "Change % (per Piece)", "Percent", 110),
		column("impact", "Cost Impact on P2", "Currency", 130),
	]
	data = []
	for item, row in items.items():
		p1, p2 = row[1], row[2]
		if not (p1.pieces and p2.pieces and p1.rm and p2.rm):
			continue
		old, new, price = split_change(p1, p2)
		rm = [sorted(p.rm) for p in (p1, p2)]
		rm_cells = []
		for names in rm:
			rm_cells += [
				", ".join(names),
				", ".join((details.get(d) or {}).get("description") or d for d in names),
			]
		data.append(
			[
				item,
				(details.get(item) or {}).get("description"),
				levels.get(item),
				*(get_value(row["cells"], i) for i in used),
				*rm_cells,
				int(rm[0] != rm[1]),
				p1.pieces,
				p2.pieces,
				old,
				new,
				new - old,
				price,
				new - old - price,
				change_percent(old, new),
				(new - old) * p2.pieces,
			]
		)
	rol = [c["fieldname"] for c in columns].index("rol")
	if filters.sort_by == "FG ROL":
		data.sort(key=lambda d: (-flt(d[rol]), d[0]))
	else:
		data.sort(key=lambda d: (-abs(d[-1]), d[0]))
	return columns, [blank_zeros(d) for d in data]


def get_cells(attributes):
	"""The ITEM_ATTRIBUTES values of 1 item. Quality is the attribute of its Base Material."""
	quality = attributes.get(f"{attributes.get('Base Material')} Quality")
	return tuple(
		quality if attribute == QUALITY else attributes.get(attribute)
		for _label, attribute, _number in ITEM_ATTRIBUTES
	)


def new_total():
	return frappe._dict(pieces=0, qty=0, kg=0, cost=0, manual_cost=0, wip_cost=0)


def build_item_wise(filters, rows, details, sort_keys, rm_values, levels):
	"""(columns, data). An attribute column shows only when a row has a value."""
	rm_cells = {item: get_cells(rm_values.get(item, {})) for item in {key[1] for key in rows}}
	fg_used = get_used_attributes(key[2] for key in rows)
	# The RM rows show the size and the quality: its Base Material and Tool Type are those of the FG item
	rm_used = [
		i
		for i in get_used_attributes(rm_cells.values())
		if ITEM_ATTRIBUTES[i][2] or ITEM_ATTRIBUTES[i][0] == QUALITY
	]
	columns = [
		column("item", "Item", "Link", 130, "Item"),
		column("description", "Description", "Data", 300),
		column("rol", "ROL", "Float", 80),
		*(attribute_column(f"att_{i}", ITEM_ATTRIBUTES[i][0], i) for i in fg_used),
		column("rm_item", "RM Item", "Link", 130, "Item"),
		column("rm_description", "RM Description", "Data", 300),
		column("rm_rol", "RM ROL", "Float", 80),
		*(attribute_column(f"rm_att_{i}", f"RM {ITEM_ATTRIBUTES[i][0]}", i) for i in rm_used),
		column("rm_uom", "RM UOM", "Data", 70),
	]
	for n in (1, 2):
		columns += [
			column(f"p{n}_pieces", f"Pieces P{n}", "Float", 90),
			column(f"p{n}_rm_qty", f"RM Qty P{n}", "Float", 90),
			column(f"p{n}_rm_kg", f"RM Kg P{n}", "Float", 90),
			column(f"p{n}_manual_cost", f"Manual STE Cost P{n}", "Currency", 130),
			column(f"p{n}_rm_cost", f"RM Cost P{n}", "Currency", 110),
			column(f"p{n}_wip_cost", f"RM Cost to WIP P{n}", "Currency", 130),
			column(f"p{n}_per_piece", f"RM Cost per Piece P{n}", "Currency", 120),
		]
	columns.append(column("change", "Change % (per Piece)", "Percent", 110))

	def order(key):
		# The highest ROL first when Sort By asks for it, else the item order of all reports
		level_of = {"FG ROL": key[0], "RM ROL": key[1]}.get(filters.sort_by)
		return (-flt(levels.get(level_of)), sort_keys.get(key[0], ()), key[0], key[1])

	data = []
	for key in sorted(rows, key=order):
		item, rm_item, cells = key
		fg, rm = details.get(item) or {}, details.get(rm_item) or {}
		row = [item, fg.get("description"), levels.get(item)]
		row += [get_value(cells, i) for i in fg_used]
		row += [rm_item, rm.get("description"), levels.get(rm_item)]
		row += [get_value(rm_cells[rm_item], i) for i in rm_used]
		row.append(rm.get("stock_uom"))
		per_piece = []
		for n in (1, 2):
			total = rows[key][n]
			per_piece.append(total.cost / total.pieces if total.pieces else 0)
			row += [
				total.pieces,
				total.qty,
				total.kg,
				total.manual_cost,
				total.cost,
				total.wip_cost,
				per_piece[-1],
			]
		row.append(change_percent(*per_piece))
		data.append(blank_zeros(row))
	return columns, data


def get_used_attributes(rows_cells):
	"""The indexes of ITEM_ATTRIBUTES that have a value in a row."""
	rows_cells = list(rows_cells)
	return [i for i in range(len(ITEM_ATTRIBUTES)) if any(cells[i] is not None for cells in rows_cells)]


def get_value(cells, i):
	return flt(cells[i]) if ITEM_ATTRIBUTES[i][2] and cells[i] is not None else cells[i]


def attribute_column(fieldname, label, i):
	number = ITEM_ATTRIBUTES[i][2]
	return column(fieldname, label, "Float" if number else "Data", 80 if number else 110)


def column(fieldname, label, fieldtype, width, options=None):
	return {
		"fieldname": fieldname,
		"label": label,
		"fieldtype": fieldtype,
		"width": width,
		"options": options,
	}
