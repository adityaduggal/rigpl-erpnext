# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
"""The RM that the Job Cards used against their Calculated Qty, by value, from actual data (#164)."""

import frappe
from frappe.utils import cint, flt

from rigpl_erpnext.manufacturing_rigpl.utils.manufacturing_utils import (
	get_rm_check_settings,
	get_rm_row_failure,
	get_rm_value_limit,
)
from rigpl_erpnext.manufacturing_rigpl.utils.rm_cost_utils import get_rm_costs, get_rm_job_cards, get_rm_rows
from rigpl_erpnext.utils.report_utils import blank_zeros, explainer_html

GROUPS = {"BOM Template": "bom_template", "FG Item": "production_item", "RM Item": "item_code"}
NUMBERS = ("calculated_qty", "qty", "excess_qty", "used_value", "excess_value")


@frappe.whitelist()
def get_explainer():
	"""The help below the report: its use, its results and its columns."""
	settings = get_rm_check_settings()
	about = [
		(
			"Purpose",
			"Find where the Job Cards used more raw material than the BOM Template formula calculated, what it cost, and who entered it.",
		),
		(
			"How it works",
			"It reads the submitted Job Cards of the raw material operations in the dates. Calculated Qty comes from the template formula for the completed and rejected pieces. The rate is the real cost in the Stock Entry of the Job Card, not today's rate.",
		),
		(
			"How to use it",
			"1. Set the dates. 2. Group By BOM Template, FG Item or RM Item to find the biggest losses: groups are sorted by Excess Value. 3. Clear Group By and tick Over Limit Only or Bypassed Only to see the single Job Cards and reasons.",
		),
		(
			"Final result",
			"A list of the excess raw material in qty and money. Use the top groups to correct a wrong formula or weight in the BOM Template, or to follow up a user or a machine that wastes material.",
		),
		(
			"Limits",
			"Only actual Job Card data from 2020. Excess counts only use above the Calculated Qty. A wrong formula shows as wastage, so check the template first.",
		),
	]
	columns = [
		(
			"Calculated Qty, Used Qty, Excess Qty",
			"RM the formula needs, RM used, and the use above the calculated qty.",
		),
		(
			"RM Rate, RM Value Used, Excess Value",
			"The real cost per unit, the value used and the value of the excess.",
		),
		("Allowed Difference Value", "The value difference the rules allow for this row."),
		("Over Limit, Reason", "The row breaks today's qty or value rule, and why."),
		("Bypass, User", "The user ticked Bypass Qty Check, and who last changed the Job Card."),
		("Excess % of Value", "In a grouped view: Excess Value as a share of RM Value Used."),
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
	]
	filters = [
		("From Date, To Date", "Job Cards posted in these dates. Default: the last month."),
		(
			"Group By",
			"Empty: one row for each RM row of a Job Card, with the reason and the user. BOM Template, FG Item or RM Item: totals, the highest Excess Value first.",
		),
		("BOM Template", "Only Job Cards of this BOM Template."),
		("Over Limit Only", "Only the rows that break the qty or value limit of today."),
		("Bypassed Only", "Only the rows where a user ticked Bypass Qty Check."),
	]
	return explainer_html(columns, managers, about, filters)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	rows = get_rows(filters)
	if filters.group_by in GROUPS:
		return get_group_columns(filters.group_by), get_groups(rows, GROUPS[filters.group_by])
	return get_columns(), [blank_zeros([row[c["fieldname"]] for c in get_columns()]) for row in rows]


def get_columns():
	return [
		{
			"fieldname": "job_card",
			"label": "Job Card",
			"fieldtype": "Link",
			"options": "Process Job Card RIGPL",
			"width": 110,
		},
		{"fieldname": "posting_date", "label": "Date", "fieldtype": "Date", "width": 90},
		{
			"fieldname": "bom_template",
			"label": "BOM Template",
			"fieldtype": "Link",
			"options": "BOM Template RIGPL",
			"width": 110,
		},
		{
			"fieldname": "production_item",
			"label": "FG Item",
			"fieldtype": "Link",
			"options": "Item",
			"width": 130,
		},
		{"fieldname": "item_code", "label": "RM Item", "fieldtype": "Link", "options": "Item", "width": 130},
		{"fieldname": "calculated_qty", "label": "Calculated Qty", "fieldtype": "Float", "width": 100},
		{"fieldname": "qty", "label": "Used Qty", "fieldtype": "Float", "width": 90},
		{"fieldname": "excess_qty", "label": "Excess Qty", "fieldtype": "Float", "width": 90},
		{"fieldname": "rate", "label": "RM Rate", "fieldtype": "Currency", "width": 90},
		{"fieldname": "used_value", "label": "RM Value Used", "fieldtype": "Currency", "width": 110},
		{"fieldname": "excess_value", "label": "Excess Value", "fieldtype": "Currency", "width": 100},
		{"fieldname": "allowed", "label": "Allowed Difference Value", "fieldtype": "Currency", "width": 120},
		{"fieldname": "over_limit", "label": "Over Limit", "fieldtype": "Check", "width": 80},
		{"fieldname": "bypass", "label": "Bypass", "fieldtype": "Check", "width": 70},
		{"fieldname": "reason", "label": "Reason", "fieldtype": "Data", "width": 300},
		{"fieldname": "user", "label": "User", "fieldtype": "Link", "options": "User", "width": 140},
	]


def get_rows(filters):
	"""
	Returns 1 row for each RM row of the submitted RM Job Cards in the dates. The rate is the real
	cost of the RM in the Stock Entry of the Job Card (Stock Ledger), not today's rate. Over Limit
	and the allowed difference are the rule of today (RIGPL Settings, get_rm_row_failure).
	"""
	job_cards = get_rm_job_cards(filters.from_date, filters.to_date, filters.bom_template)
	names = [d.name for d in job_cards]
	rm_rows, costs, settings = get_rm_rows(names), get_rm_costs(names), get_rm_check_settings()
	data = []
	for jc in job_cards:
		made_qty = flt(jc.total_completed_qty) + flt(jc.total_rejected_qty)
		for row in rm_rows.get(jc.name, []):
			qty, value = costs.get((jc.name, row.item_code), (0, 0))
			rate = value / qty if qty else 0
			excess_qty = max(0, flt(row.qty) - flt(row.calculated_qty))
			reason = get_rm_row_failure(row, rate, made_qty, settings)
			line = frappe._dict(
				job_card=jc.name,
				posting_date=jc.posting_date,
				bom_template=jc.bom_template,
				production_item=jc.production_item,
				item_code=row.item_code,
				calculated_qty=row.calculated_qty,
				qty=row.qty,
				excess_qty=excess_qty,
				rate=rate,
				used_value=flt(row.qty) * rate,
				excess_value=excess_qty * rate,
				allowed=get_rm_value_limit(flt(row.calculated_qty) * rate, settings),
				over_limit=cint(bool(reason)),
				bypass=row.bypass_qty_check,
				reason=reason,
				user=jc.modified_by,
			)
			if filters.over_limit_only and not reason:
				continue
			if filters.bypassed_only and not row.bypass_qty_check:
				continue
			data.append(line)
	return data


def get_group_columns(group_by):
	key = next(c for c in get_columns() if c["fieldname"] == GROUPS[group_by])
	return [
		key,
		{"fieldname": "job_cards", "label": "Job Cards", "fieldtype": "Int", "width": 90},
		{"fieldname": "calculated_qty", "label": "Calculated Qty", "fieldtype": "Float", "width": 110},
		{"fieldname": "qty", "label": "Used Qty", "fieldtype": "Float", "width": 100},
		{"fieldname": "excess_qty", "label": "Excess Qty", "fieldtype": "Float", "width": 100},
		{"fieldname": "used_value", "label": "RM Value Used", "fieldtype": "Currency", "width": 120},
		{"fieldname": "excess_value", "label": "Excess Value", "fieldtype": "Currency", "width": 110},
		{"fieldname": "excess_percent", "label": "Excess % of Value", "fieldtype": "Percent", "width": 110},
		{"fieldname": "over_limit", "label": "Over Limit", "fieldtype": "Int", "width": 90},
		{"fieldname": "bypassed", "label": "Bypassed", "fieldtype": "Int", "width": 90},
	]


def get_groups(rows, key):
	"""The rows summed by `key`, the highest Excess Value first."""
	groups = {}
	for row in rows:
		g = groups.setdefault(
			row[key],
			frappe._dict(
				{key: row[key], "job_cards": set(), "over": set(), "bypassed": 0, **{n: 0 for n in NUMBERS}}
			),
		)
		g.job_cards.add(row.job_card)
		if row.over_limit:
			g.over.add(row.job_card)
		g.bypassed += cint(row.bypass)
		for n in NUMBERS:
			g[n] += flt(row[n])
	data = []
	for g in sorted(groups.values(), key=lambda g: -g.excess_value):
		percent = g.excess_value / g.used_value * 100 if g.used_value else 0
		data.append(
			blank_zeros(
				[
					g[key],
					len(g.job_cards),
					g.calculated_qty,
					g.qty,
					g.excess_qty,
					g.used_value,
					g.excess_value,
					percent,
					len(g.over),
					g.bypassed,
				]
			)
		)
	return data
