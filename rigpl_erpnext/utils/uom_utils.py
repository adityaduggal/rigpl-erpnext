#  Copyright (c) 2026. Rohit Industries Group Private Limited and Contributors.
#  For license information, please see license.txt
"""
UOM categories and conversions from the UOM Conversion Factor table (#335).

Each row of the table has a category, and 1 `from_uom` = `value` `to_uom`. The standard rows of a
category form a star around one UOM (Kg for Mass), so Gram to Milligram has no row of its own.
`get_factors_to` walks the rows of the category, so such a pair converts through the hub. No base
UOM is stored anywhere. A UOM without its own `rig_uom_category` gets the one category of the rows
that mention it.
"""

from __future__ import annotations

from collections import deque
from typing import Iterable, Optional

import frappe
from frappe.utils import cstr, flt

from .batch_write_utils import bulk_set_values

CACHE = "uom_categories"


def get_category(uom: Optional[str]) -> Optional[str]:
	"""The category of the UOM, or None when it has none or its rows have several."""
	if not uom:
		return None
	cache = get_cache()
	if uom not in cache:
		cache[uom] = frappe.db.get_value("UOM", uom, "rig_uom_category") or get_row_category(uom)
	return cache[uom]


def get_row_category(uom: str) -> Optional[str]:
	ucf = frappe.qb.DocType("UOM Conversion Factor")
	rows = (
		frappe.qb.from_(ucf)
		.select(ucf.category)
		.distinct()
		.where((ucf.from_uom == uom) | (ucf.to_uom == uom))
	).run()
	categories = {row[0] for row in rows if row[0]}
	return categories.pop() if len(categories) == 1 else None


@frappe.whitelist()
def fill_uom_categories(category=None):
	"""Button on the UOM Category and UOM Conversion Factor forms (fill_missing_categories)."""
	if not frappe.has_permission("UOM", "write"):
		raise frappe.PermissionError
	several = fill_missing_categories(category)
	msg = "The UOMs got their category from the UOM Conversion Factor rows."
	if several:
		msg += f"<br>Rows in several categories, set by hand: {', '.join(several)}"
	frappe.msgprint(msg, title="UOM Category")
	return several


def fill_missing_categories(category=None):
	"""
	Stores `rig_uom_category` on the UOMs that have none, from the category of their UOM Conversion
	Factor rows, when all rows agree. With `category`, only the UOMs of that category. Also by hand:
	bench --site <site> execute rigpl_erpnext.utils.uom_utils.fill_missing_categories
	Returns the UOMs with rows in several categories, which you set yourself.
	"""
	ucf = frappe.qb.DocType("UOM Conversion Factor")
	rows = []
	for column in (ucf.from_uom, ucf.to_uom):
		rows += frappe.qb.from_(ucf).select(column, ucf.category).distinct().where(ucf.category != "").run()
	categories = {}
	for uom, category in rows:
		categories.setdefault(uom, set()).add(category)
	empty = frappe.get_all("UOM", filters={"rig_uom_category": ["in", ["", None]]}, pluck="name")
	new = {uom: next(iter(categories[uom])) for uom in empty if len(categories.get(uom, ())) == 1}
	if category:
		new = {uom: value for uom, value in new.items() if value == category}
	bulk_set_values("UOM", "rig_uom_category", new, {uom: None for uom in new})
	clear_category_cache()
	several = sorted(uom for uom in empty if len(categories.get(uom, ())) > 1)
	print(f"{len(new)} UOMs got a category. Several categories (set by hand): {several}")
	return several


def clear_category_cache():
	frappe.local.flags[CACHE] = {}


def get_cache() -> dict:
	if CACHE not in frappe.local.flags:
		frappe.local.flags[CACHE] = {}
	return frappe.local.flags[CACHE]


def get_factor_map(uoms: Iterable[str]) -> dict[str, dict[str, float]]:
	"""
	Returns {from UOM: {to UOM: factor}} for the pairs of `uoms` that have a row. A pair that has
	only one direction gets the other as 1 / value. One query. No chains: see get_factors_to.
	"""
	uoms = list(dict.fromkeys(uoms))
	if len(uoms) < 2:
		return {}
	ucf = frappe.qb.DocType("UOM Conversion Factor")
	rows = (
		frappe.qb.from_(ucf)
		.select(ucf.from_uom, ucf.to_uom, ucf.value)
		.where(ucf.from_uom.isin(uoms) & ucf.to_uom.isin(uoms))
	).run()
	factors = {}
	for from_uom, to_uom, value in rows:
		factors.setdefault(from_uom, {})[to_uom] = value
	for from_uom, to_uom, value in rows:
		if value:
			factors.setdefault(to_uom, {}).setdefault(from_uom, 1 / value)
	return factors


def get_factors_to(to_uom: str) -> dict[str, float]:
	"""
	Returns {UOM: factor} for each UOM of the category of `to_uom`, so that
	value in UOM x factor = value in `to_uom`. 2 queries at most.
	"""
	category = get_category(to_uom)
	if not category:
		frappe.throw(f"UOM {to_uom} has no UOM Category", title="UOM Category missing")
	ucf = frappe.qb.DocType("UOM Conversion Factor")
	rows = (
		frappe.qb.from_(ucf).select(ucf.from_uom, ucf.to_uom, ucf.value).where(ucf.category == category)
	).run()
	edges = {}
	for from_uom, row_to, value in rows:
		if value:
			edges.setdefault(from_uom, []).append((row_to, flt(value), True))
			edges.setdefault(row_to, []).append((from_uom, flt(value), False))
	return walk(edges, to_uom)


def walk(edges: dict[str, list], start: str) -> dict[str, float]:
	"""Breadth first, so each UOM has the factor of its shortest chain of rows."""
	factors = {start: 1.0}
	queue = deque([start])
	while queue:
		known = queue.popleft()
		for other, value, known_is_from in edges.get(known, []):
			if other in factors:
				continue
			# known is from_uom: 1 other = 1 / value known, so factor(other) = factor(known) / value
			factors[other] = factors[known] / value if known_is_from else factors[known] * value
			queue.append(other)
	return factors


def get_factor(from_uom: str, to_uom: str) -> float:
	if from_uom == to_uom:
		return 1.0
	factors = get_factors_to(to_uom)
	if from_uom not in factors:
		frappe.throw(
			f"There is no chain of UOM Conversion Factor rows from {from_uom} to {to_uom}.",
			title="UOM conversion missing",
		)
	return factors[from_uom]


def convert(value: float, from_uom: str, to_uom: str, precision: Optional[int] = None) -> float:
	return flt(flt(value) * get_factor(from_uom, to_uom), precision)


def convert_many(values_by_uom: dict[str, Iterable[float]], to_uom: str) -> dict[str, list]:
	"""
	Converts lists of values, each in its own UOM, to `to_uom`: {UOM: [values]} gives
	{UOM: [converted]}. A UOM with no chain gets None for each value.
	"""
	factors = get_factors_to(to_uom)
	return {
		uom: [None if value is None or uom not in factors else value * factors[uom] for value in values]
		for uom, values in values_by_uom.items()
	}


@frappe.whitelist()
def get_uom_query(doctype, txt, searchfield, start, page_len, filters):
	"""
	Link search of UOM for the UOM Conversion Factor form: with filters {"category": c}, the
	UOMs of the category: its own category is c, or it has none and a row of category c mentions it.
	"""
	category = (filters or {}).get("category") if isinstance(filters, dict) else None
	return frappe.db.sql(
		"""SELECT uom.name FROM `tabUOM` uom
        WHERE uom.enabled = 1 AND uom.name LIKE %(txt)s
        AND (%(category)s = '' OR uom.rig_uom_category = %(category)s
            OR (IFNULL(uom.rig_uom_category, '') = '' AND (
                uom.name IN (SELECT from_uom FROM `tabUOM Conversion Factor` WHERE category = %(category)s)
                OR uom.name IN (SELECT to_uom FROM `tabUOM Conversion Factor` WHERE category = %(category)s))))
        ORDER BY uom.name LIMIT %(start)s, %(page_len)s""",
		{"txt": f"%{cstr(txt)}%", "category": cstr(category), "start": int(start), "page_len": int(page_len)},
	)
