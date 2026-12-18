# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""
Scrap Mass Balance (#337): RM kg in less FG kg out is the loss, compared with the scrap received and
sold. Periods from JOB_CARD_START use the Job Cards; older periods use purchase, stock and sales.
An item without a weight stays out of the kg totals and lowers the coverage.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import flt, getdate

from ....utils.item_attribute_utils import chunks, get_attribute_map, get_attribute_values
from ....utils.report_utils import blank_zeros, explainer_html, permitted_names
from ...doctype.bom_template_rigpl.bom_template_rigpl import SCRAP_ITEM_GROUP
from ...utils.rm_cost_utils import (
	get_fg_attribute_values,
	get_fg_shares,
	get_item_weights,
	get_rm_costs,
	get_rm_job_cards,
)

JOB_CARD_START = getdate("2020-01-01")
# The default attribute columns. Base Material is always the first: scrap items match on it
ATTRIBUTES = ("Base Material", "Tool Type")
# Filters that only a Job Card period can apply
JOB_CARD_FILTERS = ("tt", "quality", "series", "spl", "bom_template", "operation")
PURCHASE_VOUCHERS = ("Purchase Receipt", "Purchase Invoice")
JC = "Process Job Card RIGPL"
# Receipts that were not scrap of their item (#334). STE202104742 received 14,000 kg of HSS sludge as
# Carbide Solid Scrap; its repack STE202104743 into HSS Grinding Dust Scrap stays counted. #339 reuses it.
EXCLUDED_SCRAP_RECEIPTS = (("STE202104742", "Carbide Solid Scrap"),)


@frappe.whitelist()
def get_explainer():
	"""The help below the report: its use, its results and its columns."""
	about = [
		(
			"Purpose",
			"Scrap was entered only when it was sold, so no record says how much scrap a period should give. This report estimates that standard scrap and compares it with the scrap actually received and sold.",
		),
		(
			"How it works",
			"Loss = RM kg that went in minus FG kg that came out. From 2020 the RM comes from the Job Card Stock Entries and the FG from the completed qty x net weight. Where a Job Card also made WIP pieces, the BOM Template formula splits its RM, and only the part of the finished pieces is in RM Kg In. Before 2020 RM used = RM purchased less the change in RM stock, and FG made = FG sold plus the change in FG stock.",
		),
		(
			"How to use it",
			"1. Set the period and a baseline period (default 2018). 2. Read the weight coverage in the message at the top. 3. View Scrap Items to see which scrap dropped against the baseline. 4. View Mass Balance to see where the loss is. 5. View Suggested Scrap % and use it to write the Scrap Qty Formula of the BOM Template operations.",
		),
		(
			"Final result",
			"For each scrap item the kg received and sold against the loss, and a suggested scrap % for each scrap item and FG type. Investigate a scrap item whose received kg or scrap / loss % is far below the baseline.",
		),
		(
			"Limits",
			"An item without a weight is left out of the kg totals. Where the coverage is low, Loss and Suggested Scrap % are not reliable and can be above 100%. Received and sold kg do not depend on weights. The split by operation is not measured: the operation column only shows where a BOM Template maps the scrap item.",
		),
	]
	columns = [
		(
			"RM Kg In / FG Kg Out",
			"The raw material used for the finished goods and the finished goods made, in kg.",
		),
		(
			"RM Kg to WIP",
			"The RM that went into WIP pieces of the same Job Cards. It is not in RM Kg In or in Loss.",
		),
		(
			"Attribute columns",
			"The FG attributes of the row. Base Material is always first. A blank cell means the item does not have that attribute.",
		),
		(
			"Rejected Kg",
			"The rejected qty of all Job Cards of the same Process Sheets, in FG weight. For information.",
		),
		("Loss Kg, Loss %", "RM Kg In less FG Kg Out, and that as a share of RM Kg In."),
		(
			"Baseline Loss %, Change in Loss %",
			"The loss % of the baseline period and the difference in percentage points.",
		),
		(
			"Kg Received, Kg Sold",
			"Scrap received by Stock Entry (not Material Transfer), and scrap sold on the Sales Invoices you can read.",
		),
		("Scrap / Loss %", "Kg Received as a share of the loss of the same Base Material."),
		("Change in Kg Received %", "Kg Received against the baseline period. A negative number is a drop."),
		(
			"Allocated Scrap Kg, Suggested Scrap %",
			"The scrap received, shared between FG types by their loss, and that as a share of their RM Kg In.",
		),
	]
	managers = [
		(
			"Coverage",
			"Add the Net Weight Formula on the FG Item templates and weights on the RM Items. Check them in Item Weight Check.",
		),
		(
			"Periods",
			"A period cannot start before 2020-01-01 and end after it. Only the Base Material filter works before 2020.",
		),
		(
			"Scrap items",
			"Items of the item group Scrap. An item code starting with HSS or Carbide gives its Base Material.",
		),
		(
			"Excluded receipts",
			"STE202104742 received 14,000 kg of HSS sludge as Carbide Solid Scrap on 2020-09-30. It is not counted. Its repack STE202104743 counts as HSS Grinding Dust Scrap.",
		),
	]
	filters = [
		("View", "Mass Balance, Scrap Items or Suggested Scrap %. The next three rows explain them."),
		("View: Mass Balance", "RM in, FG out and loss for each group, against the loss % of the baseline."),
		(
			"View: Scrap Items",
			"Each scrap item: kg received and sold, against the loss and the baseline. It needs no item weights for the received and sold kg.",
		),
		(
			"View: Suggested Scrap %",
			"The received scrap shared between FG types, as a % of RM in, to write the BOM Template scrap formulas. It needs a period from 2020 and Group By = Attributes.",
		),
		("From Date, To Date", "The period to check. Default: the last 12 months."),
		(
			"Baseline From, Baseline To",
			"The period to compare with. Default: 2018. Clear a date to drop the comparison.",
		),
		("Base Material", "Only this material, also for the scrap items."),
		("Tool Type", "Only this tool type. Needs a period from 2020."),
		("Quality", "Only this quality. Select Base Material first. Needs a period from 2020."),
		("Series", "Only this series. Needs a period from 2020."),
		("Special Treatment", "Only this treatment. Needs a period from 2020."),
		(
			"Attribute Columns",
			"With Group By Attributes: the Item Attributes that make 1 row. Default: Base Material and Tool Type.",
		),
		("BOM Template", "Only Job Cards of this BOM Template. Needs a period from 2020."),
		(
			"Operation",
			"Only Job Cards of this RM operation. Needs a period from 2020. With any filter but Base Material, a baseline before 2020 is left out.",
		),
		(
			"Group By",
			"Mass Balance rows: Attributes (see Attribute Columns), BOM Template or Operation.",
		),
	]
	return explainer_html(columns, managers, about, filters)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	view = filters.get("view") or "Mass Balance"
	period = get_period(filters, filters.from_date, filters.to_date)
	baseline = None
	if filters.get("baseline_from_date") and filters.get("baseline_to_date") and has_baseline(filters):
		baseline = get_period(filters, filters.baseline_from_date, filters.baseline_to_date)

	if view == "Scrap Items":
		columns, data = get_scrap_item_rows(period, baseline)
	elif view == "Suggested Scrap %":
		columns, data = get_suggestion_rows(period)
	else:
		columns, data = get_balance_rows(filters, period, baseline)
	return columns, [blank_zeros(row) for row in data], get_message(period, baseline)


def has_baseline(filters):
	"""A baseline before the Job Cards cannot use the Job Card filters."""
	job_card_filters = any(filters.get(f) for f in JOB_CARD_FILTERS)
	return not job_card_filters or getdate(filters.baseline_from_date) >= JOB_CARD_START


def get_period(filters, from_date, to_date):
	"""The mass balance and the scrap of one period."""
	from_date, to_date = getdate(from_date), getdate(to_date)
	if from_date > to_date:
		frappe.throw(_("From Date is after To Date"))
	if from_date < JOB_CARD_START <= to_date:
		frappe.throw(_("A period cannot start before {0} and end after it").format(JOB_CARD_START))
	if from_date >= JOB_CARD_START:
		period = get_job_card_balance(filters, from_date, to_date)
	else:
		period = get_stock_balance(filters, from_date, to_date)
	period.scrap = get_scrap(filters, from_date, to_date)
	return period


def new_row():
	return frappe._dict(rm_kg=0.0, wip_kg=0.0, fg_kg=0.0, rejected_kg=0.0)


def get_group_attributes(filters):
	"""The attribute columns of the rows, Base Material first."""
	chosen = filters.get("attribute_columns") or ATTRIBUTES
	chosen = frappe.parse_json(chosen) if isinstance(chosen, str) else chosen
	return list(dict.fromkeys([ATTRIBUTES[0], *chosen]))


def get_wanted_attributes(filters):
	"""{attribute: value} of the attribute filters."""
	if filters.get("quality") and not filters.get("bm"):
		frappe.throw(_("Select Base Material to filter by Quality"))
	return {a: v for a, v in get_attribute_values(filters).items() if v}


def get_job_card_balance(filters, from_date, to_date):
	job_cards = get_rm_job_cards(from_date, to_date, filters.get("bom_template"))
	jc_filters = {"docstatus": 1, "posting_date": ("between", [from_date, to_date])}
	if filters.get("operation"):
		jc_filters["operation"] = filters.operation
	operations = {
		d.name: d.operation
		for d in frappe.get_list(JC, filters=jc_filters, fields=["name", "operation"], limit_page_length=0)
	}
	job_cards = [d for d in job_cards if d.name in operations]

	group_attributes, wanted = get_group_attributes(filters), get_wanted_attributes(filters)
	attributes = get_fg_attribute_values(job_cards, list(dict.fromkeys([*group_attributes, *wanted])))
	job_cards = [d for d in job_cards if all(attributes[d.name].get(a) == v for a, v in wanted.items())]
	rm_costs = get_rm_costs(d.name for d in job_cards)
	shares = get_fg_shares(job_cards, rm_costs)
	costs = {}
	for (job_card, item_code), (qty, _cost) in rm_costs.items():
		costs.setdefault(job_card, []).append((item_code, qty))
	weights = get_item_weights(
		[d.production_item for d in job_cards] + [item for rows in costs.values() for item, _qty in rows]
	)

	group_by = filters.get("group_by") or "Attributes"
	rows, sheets, total_qty, weighed_qty = {}, {}, 0.0, 0.0
	for d in job_cards:
		total_qty += flt(d.total_completed_qty)
		rm = costs.get(d.name)
		if not rm or d.production_item not in weights or any(item not in weights for item, _qty in rm):
			continue
		weighed_qty += flt(d.total_completed_qty)
		values = attributes[d.name]
		if group_by == "BOM Template":
			key = (d.bom_template or "",)
		elif group_by == "Operation":
			key = (operations[d.name] or "",)
		else:
			key = tuple(values.get(a) or "" for a in group_attributes)
		row = rows.setdefault(key, new_row())
		for item, qty in rm:
			kg, share = qty * weights[item], shares.get((d.name, item), 1)
			row.rm_kg += kg * share
			row.wip_kg += kg * (1 - share)
		row.fg_kg += flt(d.total_completed_qty) * weights[d.production_item]
		row.setdefault("templates", set()).add(d.bom_template)
		row.setdefault("materials", set()).add(values.get("Base Material"))
		sheets[d.process_sheet] = (row, weights[d.production_item])

	add_rejected(sheets, from_date, to_date)
	return frappe._dict(
		rows=rows,
		group_by=group_by,
		attributes=group_attributes,
		job_cards=True,
		coverage=weighed_qty / total_qty * 100 if total_qty else 0,
	)


def add_rejected(sheets, from_date, to_date):
	"""Adds the rejected kg of all the Job Cards of the Process Sheets to their rows."""
	for chunk in chunks(sheets):
		for d in frappe.get_list(
			JC,
			filters={
				"docstatus": 1,
				"process_sheet": ("in", chunk),
				"posting_date": ("between", [from_date, to_date]),
				"total_rejected_qty": (">", 0),
			},
			fields=["process_sheet", "total_rejected_qty"],
			limit_page_length=0,
		):
			row, kg = sheets[d.process_sheet]
			row.rejected_kg += flt(d.total_rejected_qty) * kg


def get_sales_qty(from_date, to_date):
	"""{item: stock qty} of the Sales Invoices that the user can read."""
	names = permitted_names(
		"Sales Invoice", {"docstatus": 1, "posting_date": ("between", [from_date, to_date])}
	)
	sii = frappe.qb.DocType("Sales Invoice Item")
	qtys = {}
	for chunk in chunks(names):
		rows = (
			frappe.qb.from_(sii)
			.select(sii.item_code, Sum(sii.stock_qty))
			.where(sii.parent.isin(chunk))
			.groupby(sii.item_code)
			.run()
		)
		for item, qty in rows:
			qtys[item] = qtys.get(item, 0) + flt(qty)
	return qtys


def get_stock_balance(filters, from_date, to_date):
	"""
	RM used = RM purchased less the change of RM stock. FG made = FG sold plus the change of FG
	stock. Only Base Material splits the RM, so the rows are by Base Material.
	"""
	if any(filters.get(f) for f in JOB_CARD_FILTERS):
		frappe.throw(_("Only the Base Material filter works before {0}").format(JOB_CARD_START))
	sle = frappe.qb.DocType("Stock Ledger Entry")
	movements = (
		frappe.qb.from_(sle)
		.select(sle.item_code, sle.voucher_type, Sum(sle.actual_qty))
		.where(sle.is_cancelled == 0)
		.where(sle.posting_date[from_date:to_date])
		.groupby(sle.item_code, sle.voucher_type)
		.run()
	)
	change, purchased = {}, {}
	for item, voucher_type, qty in movements:
		change[item] = change.get(item, 0) + flt(qty)
		if voucher_type in PURCHASE_VOUCHERS:
			purchased[item] = purchased.get(item, 0) + flt(qty)
	sold = get_sales_qty(from_date, to_date)

	items = set(change) | set(sold)
	attributes = get_attribute_map(items, ["Base Material", "Is RM"])
	weights = get_item_weights(items)
	rows, total_qty, weighed_qty = {}, 0.0, 0.0
	for item in items:
		values = attributes.get(item, {})
		material = values.get("Base Material")
		if not material or (filters.get("bm") and material != filters.bm):
			continue
		is_rm = values.get("Is RM") == "Yes"
		if is_rm:
			qty = purchased.get(item, 0) - change.get(item, 0)
		else:
			qty = sold.get(item, 0) + change.get(item, 0)
		total_qty += abs(qty)
		if item not in weights:
			continue
		weighed_qty += abs(qty)
		row = rows.setdefault((material, ""), new_row())
		row.setdefault("materials", set()).add(material)
		row["rm_kg" if is_rm else "fg_kg"] += qty * weights[item]
	return frappe._dict(
		rows=rows,
		group_by="Attributes",
		job_cards=False,
		coverage=weighed_qty / total_qty * 100 if total_qty else 0,
	)


def get_scrap_material(item_code):
	"""The Base Material of a scrap item, from the start of its code. None for General Scrap."""
	return next((m for m in ("Carbide", "HSS") if item_code.startswith(m)), None)


def get_scrap(filters, from_date, to_date):
	"""{scrap item: (kg received, kg sold)}. A Material Transfer is not a receipt."""
	items = frappe.get_all("Item", filters={"item_group": SCRAP_ITEM_GROUP}, pluck="name")
	if filters.get("bm"):
		items = [d for d in items if get_scrap_material(d) == filters.bm]
	if not items:
		return {}
	sle = frappe.qb.DocType("Stock Ledger Entry")
	ste = frappe.qb.DocType("Stock Entry")
	query = (
		frappe.qb.from_(sle)
		.join(ste)
		.on((ste.name == sle.voucher_no) & (sle.voucher_type == "Stock Entry"))
		.select(sle.item_code, Sum(sle.actual_qty))
		.where(sle.item_code.isin(items))
		.where(sle.is_cancelled == 0)
		.where(sle.actual_qty > 0)
		.where(ste.purpose != "Material Transfer")
		.where(sle.posting_date[from_date:to_date])
	)
	for voucher_no, item_code in EXCLUDED_SCRAP_RECEIPTS:
		query = query.where(~((sle.voucher_no == voucher_no) & (sle.item_code == item_code)))
	received = dict(query.groupby(sle.item_code).run())
	sold = get_sales_qty(from_date, to_date)
	return {d: (flt(received.get(d)), flt(sold.get(d))) for d in items if d in received or d in sold}


def get_loss_by_material(period):
	"""{Base Material: loss kg} of the rows that have only 1 Base Material."""
	loss = {}
	for row in period.rows.values():
		materials = row.get("materials") or set()
		if len(materials) == 1:
			material = next(iter(materials))
			loss[material] = loss.get(material, 0) + row.rm_kg - row.fg_kg
	return loss


def percent(part, whole):
	return part / whole * 100 if whole > 0 else 0


def get_attribute_columns(period):
	return [f"{a}::{120 if a == ATTRIBUTES[0] else 150}" for a in period.get("attributes") or ATTRIBUTES]


def get_balance_rows(filters, period, baseline):
	if period.group_by == "BOM Template":
		labels = ["BOM Template:Link/BOM Template RIGPL:150"]
	elif period.group_by == "Operation":
		labels = ["Operation:Link/Operation:180"]
	else:
		labels = get_attribute_columns(period)
	columns = [
		*labels,
		"RM Kg In:Float:120",
		"RM Kg to WIP:Float:130",
		"FG Kg Out:Float:120",
		"Rejected Kg:Float:110",
		"Loss Kg:Float:120",
		"Loss %:Percent:90",
		"Baseline Loss %:Percent:120",
		"Change in Loss %:Float:130",
	]
	# The baseline can be before the Job Cards: it has only Base Material rows
	old_rows = baseline.rows if baseline and baseline.group_by == period.group_by else {}
	old_materials = {}
	if baseline and period.group_by == "Attributes" and not baseline.job_cards:
		old_materials = {key[0]: row for key, row in baseline.rows.items()}

	data = []
	for key in sorted(period.rows):
		row = period.rows[key]
		loss = row.rm_kg - row.fg_kg
		loss_percent = percent(loss, row.rm_kg)
		old = old_rows.get(key) or old_materials.get(key[0])
		old_percent = percent(old.rm_kg - old.fg_kg, old.rm_kg) if old else 0
		data.append(
			[
				*key,
				row.rm_kg,
				row.get("wip_kg", 0),
				row.fg_kg,
				row.rejected_kg,
				loss,
				loss_percent,
				old_percent,
				loss_percent - old_percent if old else 0,
			]
		)
	return columns, data


def get_scrap_item_rows(period, baseline):
	columns = [
		"Scrap Item:Link/Item:220",
		"Kg Received:Float:120",
		"Kg Sold:Float:110",
		"Loss Kg:Float:120",
		"Scrap / Loss %:Percent:120",
		"Baseline Kg Received:Float:160",
		"Baseline Kg Sold:Float:140",
		"Baseline Scrap / Loss %:Percent:170",
		"Change in Kg Received %:Float:180",
	]
	loss = get_loss_by_material(period)
	old_loss = get_loss_by_material(baseline) if baseline else {}
	old_scrap = baseline.scrap if baseline else {}
	data = []
	for item in sorted(set(period.scrap) | set(old_scrap)):
		received, sold = period.scrap.get(item, (0, 0))
		old_received, old_sold = old_scrap.get(item, (0, 0))
		material = get_scrap_material(item)
		data.append(
			[
				item,
				received,
				sold,
				loss.get(material, 0),
				percent(received, loss.get(material, 0)),
				old_received,
				old_sold,
				percent(old_received, old_loss.get(material, 0)),
				(received - old_received) / old_received * 100 if old_received else 0,
			]
		)
	return columns, data


def get_suggestion_rows(period):
	"""
	The scrap of a scrap item goes to the FG types in proportion to their loss. The operations are
	those of the BOM Templates that map the Scrap Item: the Job Cards cannot split loss by operation.
	"""
	if not period.job_cards or period.group_by != "Attributes":
		frappe.throw(
			_("Suggested Scrap % needs a period from {0} and Group By Attributes").format(JOB_CARD_START)
		)
	columns = [
		"Scrap Item:Link/Item:220",
		"Operation::220",
		*get_attribute_columns(period),
		"RM Kg In:Float:120",
		"Loss Kg:Float:110",
		"Allocated Scrap Kg:Float:150",
		"Suggested Scrap %:Percent:140",
	]
	templates = {t for row in period.rows.values() for t in row.templates if t}
	operations = {}
	for chunk in chunks(templates):
		for d in frappe.get_all(
			"BOM Operation",
			filters={
				"parenttype": "BOM Template RIGPL",
				"parent": ("in", chunk),
				"scrap_item": ("is", "set"),
			},
			fields=["parent", "operation", "scrap_item"],
		):
			operations.setdefault((d.parent, d.scrap_item), set()).add(d.operation)

	loss = get_loss_by_material(period)
	data = []
	for item, (received, _sold) in sorted(period.scrap.items()):
		material = get_scrap_material(item)
		for key, row in sorted(period.rows.items()):
			row_loss = row.rm_kg - row.fg_kg
			if not received or key[0] != material or row_loss <= 0 or loss.get(material, 0) <= 0:
				continue
			allocated = received * row_loss / loss[material]
			names = set()
			for template in row.templates:
				names |= operations.get((template, item), set())
			data.append(
				[
					item,
					", ".join(sorted(names)),
					*key,
					row.rm_kg,
					row_loss,
					allocated,
					percent(allocated, row.rm_kg),
				]
			)
	return columns, data


def get_message(period, baseline):
	parts = [f"Weight coverage of the period: {period.coverage:.1f}% of the qty."]
	if baseline:
		parts.append(f"Baseline: {baseline.coverage:.1f}%.")
	parts.append(
		"Items without a weight are not in the kg totals. "
		"Loss and Suggested Scrap % are not reliable where the coverage is low."
	)
	return " ".join(parts)
