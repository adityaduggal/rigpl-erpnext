# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
Batched reads of the RM that the submitted Job Cards used, and its real (FIFO) cost from the
Stock Ledger, for the RM Wastage Analysis and RM Cost of Items Made reports.
"""

import re

import frappe
from frappe.query_builder.functions import Sum
from frappe.utils import add_days, flt

from ...utils.item_attribute_utils import chunks, get_attribute_map, get_attribute_rows
from ...utils.report_utils import permitted_names
from ...utils.uom_utils import get_factors_to

# JC2727451, JC 2725390, JCR#2727451 in the remarks of a manual Stock Entry
JOB_CARD_IN_REMARKS = re.compile(r"JCR?\s*[#-]?\s*(\d{6,7})", re.IGNORECASE)
MANUAL_PURPOSES = ("Material Issue", "Repack")
# A manual Stock Entry is looked for this many days before and after the Job Cards
DAYS_BEFORE, DAYS_AFTER = 180, 90


def get_rm_job_cards(from_date=None, to_date=None, bom_template=None, sales_order_items=None):
	"""
	Returns the submitted Job Cards of the RM operations posted from `from_date` to `to_date`, with
	the BOM Template of their Process Sheet. Give the dates, or the Sales Order Items.
	"""
	jc = frappe.qb.DocType("Process Job Card RIGPL")
	ps = frappe.qb.DocType("Process Sheet")
	query = (
		frappe.qb.from_(jc)
		.join(ps)
		.on(ps.name == jc.process_sheet)
		.select(
			jc.name,
			jc.posting_date,
			jc.production_item,
			jc.sales_order_item,
			jc.process_sheet,
			jc.total_completed_qty,
			jc.total_rejected_qty,
			jc.modified_by,
			ps.bom_template,
		)
		.where(jc.docstatus == 1)
		.where(jc.allow_consumption_of_rm == 1)
		.orderby(jc.posting_date)
	)
	if bom_template:
		query = query.where(ps.bom_template == bom_template)
	if sales_order_items is None:
		return query.where(jc.posting_date[from_date:to_date]).run(as_dict=True)
	job_cards = []
	for chunk in chunks(sales_order_items):
		job_cards += query.where(jc.sales_order_item.isin(chunk)).run(as_dict=True)
	return job_cards


def get_rm_rows(job_cards):
	"""{Job Card: [RM rows (item_code, qty, calculated_qty, bypass_qty_check)]}, 1 query per chunk."""
	rows = {}
	for chunk in chunks(job_cards):
		for row in frappe.get_all(
			"Process Sheet Items",
			filters={
				"parenttype": "Process Job Card RIGPL",
				"parentfield": "rm_consumed",
				"parent": ("in", chunk),
			},
			fields=["parent", "item_code", "qty", "calculated_qty", "bypass_qty_check"],
			order_by="parent, idx",
		):
			rows.setdefault(row.pop("parent"), []).append(row)
	return rows


def get_rm_costs(job_cards):
	"""
	{(Job Card, RM item): (qty out, cost)} from the Stock Ledger rows of the Stock Entries of the
	Job Cards: the outgoing rows only, with their real cost. 1 query per chunk.
	"""
	ste = frappe.qb.DocType("Stock Entry")
	sle = frappe.qb.DocType("Stock Ledger Entry")
	costs = {}
	for chunk in chunks(job_cards):
		rows = (
			frappe.qb.from_(sle)
			.join(ste)
			.on((ste.name == sle.voucher_no) & (sle.voucher_type == "Stock Entry"))
			.select(ste.process_job_card, sle.item_code, Sum(sle.actual_qty), Sum(sle.stock_value_difference))
			.where(ste.process_job_card.isin(chunk))
			.where(ste.docstatus == 1)
			.where(sle.is_cancelled == 0)
			.where(sle.actual_qty < 0)
			.groupby(ste.process_job_card, sle.item_code)
			.run()
		)
		for job_card, item_code, qty, value in rows:
			costs[(job_card, item_code)] = (-flt(qty), -flt(value))
	return costs


def get_fg_attribute_values(job_cards, attributes):
	"""
	{Job Card: {attribute: value}} of the FG items of the Job Cards. A variant uses its own
	attributes; a special item the Made to Order Item Attributes of its Sales Order Item.
	"""
	items = [d.production_item for d in job_cards]
	variant_values = get_attribute_map(items, attributes)
	special = [d for d in job_cards if d.production_item not in variant_values and d.sales_order_item]
	mto_values = {}
	if special:
		docs = {}
		for chunk in chunks(d.sales_order_item for d in special):
			for doc in frappe.get_all(
				"Made to Order Item Attributes",
				filters={"docstatus": 1, "sales_order_item": ("in", chunk)},
				fields=["name", "item_code", "sales_order_item"],
			):
				docs[(doc.item_code, doc.sales_order_item)] = doc.name
		rows = get_attribute_rows(docs.values(), parenttype="Made to Order Item Attributes")
		for key, doc in docs.items():
			mto_values[key] = {
				r.attribute: r.attribute_value for r in rows.get(doc, []) if r.attribute in attributes
			}
	return {
		d.name: variant_values.get(d.production_item)
		or mto_values.get((d.production_item, d.sales_order_item), {})
		for d in job_cards
	}


def get_item_weights(items):
	"""{item: kg of 1 stock unit}. An item without a weight is not in the result. 1 query per chunk."""
	to_kg = get_factors_to("Kg")
	weights = {}
	for chunk in chunks(items):
		for item in frappe.get_all(
			"Item",
			filters={"name": ("in", chunk)},
			fields=["name", "stock_uom", "weight_uom", "weight_per_unit", "rig_calculated_weight"],
		):
			kg = to_kg.get(item.stock_uom)
			if not kg:
				weight = flt(item.weight_per_unit) or flt(item.rig_calculated_weight)
				kg = weight * flt(to_kg.get(item.weight_uom))
			if kg:
				weights[item.name] = kg
	return weights


def parse_job_card_names(remarks):
	"""The Job Card names in the remarks, each once, in order."""
	return list(dict.fromkeys(f"JC{number}" for number in JOB_CARD_IN_REMARKS.findall(remarks or "")))


def net_entry(rows, rm_items, weights):
	"""
	{item: (qty, kg, cost)} that 1 Stock Entry used, from its Stock Ledger rows: what went out, less
	the RM items that came back, shared over the outgoing items. kg is None without a weight.
	"""
	out = [r for r in rows if r.actual_qty < 0]
	back = [r for r in rows if r.actual_qty > 0 and r.item_code in rm_items]

	def total(lines, get):
		return sum(abs(get(r)) for r in lines)

	out_cost = total(out, lambda r: r.stock_value_difference)
	cost_share = max(0, 1 - total(back, lambda r: r.stock_value_difference) / out_cost) if out_cost else 0
	kg_share = None
	if all(r.item_code in weights for r in out + back):
		out_kg = total(out, lambda r: r.actual_qty * weights[r.item_code])
		back_kg = total(back, lambda r: r.actual_qty * weights[r.item_code])
		kg_share = max(0, 1 - back_kg / out_kg) if out_kg else 0

	used = {}
	for r in out:
		qty = -flt(r.actual_qty)
		kg = None if kg_share is None else qty * weights[r.item_code] * kg_share
		old = used.get(r.item_code, (0, None if kg is None else 0, 0))
		used[r.item_code] = (
			old[0] + qty * (cost_share if kg_share is None else kg_share),
			None if kg is None else old[1] + kg,
			old[2] - flt(r.stock_value_difference) * cost_share,
		)
	return used


def split_by_pieces(job_cards, pieces):
	"""{Job Card: share} of an entry that names `job_cards`, equal shares when none made pieces."""
	total = sum(pieces[d] for d in job_cards)
	return {d: pieces[d] / total if total else 1 / len(job_cards) for d in job_cards}


def get_bypassed_pieces(names):
	"""{Job Card: pieces} of the submitted Job Cards in `names` that bypass the RM Qty Check."""
	rm_rows = get_rm_rows(names)
	bypassed = [name for name, rows in rm_rows.items() if any(r.bypass_qty_check for r in rows)]
	pieces = {}
	for chunk in chunks(bypassed):
		for d in frappe.get_all(
			"Process Job Card RIGPL",
			filters={"name": ("in", chunk), "docstatus": 1},
			fields=["name", "total_completed_qty", "total_rejected_qty"],
		):
			pieces[d.name] = flt(d.total_completed_qty) + flt(d.total_rejected_qty)
	return pieces


def get_manual_rm_costs(job_cards):
	"""
	{(Job Card, RM item): (qty, kg, cost)} of the manual Stock Entries of the Job Cards that bypass
	the RM Qty Check. A manual entry has no Job Card field: its remarks name the Job Card.
	"""
	pieces = get_bypassed_pieces([d.name for d in job_cards])
	if not pieces:
		return {}
	dates = [d.posting_date for d in job_cards if d.name in pieces]
	window = [add_days(min(dates), -DAYS_BEFORE), add_days(max(dates), DAYS_AFTER)]
	entries = {}
	for d in frappe.get_list(
		"Stock Entry",
		filters={
			"docstatus": 1,
			"purpose": ("in", MANUAL_PURPOSES),
			"posting_date": ("between", window),
			"remarks": ("like", "%JC%"),
			"process_job_card": ("is", "not set"),
		},
		fields=["name", "remarks"],
		limit_page_length=0,
	):
		named = parse_job_card_names(d.remarks)
		if any(name in pieces for name in named):
			entries[d.name] = named

	# An entry can also name Job Cards outside the period: they keep their share
	others = {name for named in entries.values() for name in named if name not in pieces}
	all_pieces = dict(get_bypassed_pieces(others), **pieces)

	sle = frappe.qb.DocType("Stock Ledger Entry")
	ledger = {}
	for chunk in chunks(entries):
		for row in (
			frappe.qb.from_(sle)
			.select(sle.voucher_no, sle.item_code, sle.actual_qty, sle.stock_value_difference)
			.where(sle.voucher_type == "Stock Entry")
			.where(sle.voucher_no.isin(chunk))
			.where(sle.is_cancelled == 0)
			.run(as_dict=True)
		):
			ledger.setdefault(row.voucher_no, []).append(row)

	items = [r.item_code for rows in ledger.values() for r in rows]
	rm_items = {
		item for item, values in get_attribute_map(items, ["Is RM"]).items() if values.get("Is RM") == "Yes"
	}
	weights = get_item_weights(items)

	costs = {}
	for entry, rows in ledger.items():
		shares = split_by_pieces([d for d in entries[entry] if d in all_pieces], all_pieces)
		for item, (qty, kg, cost) in net_entry(rows, rm_items, weights).items():
			for job_card, share in shares.items():
				if job_card in pieces:
					add_usage(
						costs, (job_card, item), qty * share, None if kg is None else kg * share, cost * share
					)
	return costs


def add_usage(usage, key, qty, kg, cost):
	"""Adds (qty, kg, cost) to usage[key]. kg stays None once a part of it has no weight."""
	old_qty, old_kg, old_cost = usage.get(key, (0, 0, 0))
	usage[key] = (old_qty + qty, None if kg is None or old_kg is None else old_kg + kg, old_cost + cost)
