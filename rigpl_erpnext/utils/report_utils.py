"""
Display helpers for Script Reports.

A report cell shows nothing for a 0 number, so the values that matter are easy to see.
Use `blank_zeros` on each row before it goes into the report data, and set
`"formatter": rigpl_erpnext.report.blank_zero_formatter` in the report JS
(`public/js/report_formatter.js`). Frappe shows an empty Float cell as "0.000"; the formatter
shows it as empty, so the "> 0" column filter removes it.

Rows must respect permissions (#206). `frappe.get_all`, `frappe.qb` and `frappe.db.sql` skip role
permissions and User Permissions. Read the base DocType with `frappe.get_list`, or keep only the rows
whose name is in `permitted_names`.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional, Sequence

import frappe
from frappe.utils import escape_html
from frappe.utils.nestedset import get_descendants_of


def blank_if_zero(value: Any, precision: int = 3) -> Any:
	"""Return None for a number that is 0 when rounded to `precision` decimals, for example 0 or
	1e-10. Return all other values as they are."""
	if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
		if round(value, precision) == 0:
			return None
	return value


def blank_zeros(row: Sequence[Any], precision: int = 3) -> list[Any]:
	"""Return the row with each number that rounds to 0 changed to None."""
	return [blank_if_zero(value, precision) for value in row]


def tree_and_descendants(doctype: str, name: str) -> list[str]:
	"""Return a tree node (Territory, Sales Person, Customer Group) and all the nodes under it,
	for an `isin` report filter. 2 queries. The old reports read the tree without permissions."""
	if not frappe.db.exists(doctype, name):
		frappe.throw(frappe._("{0} {1} not found").format(doctype, name))
	return [name, *get_descendants_of(doctype, name, ignore_permissions=True)]


def employees_with_left(emp_filters: dict, fields: list[str], to_date) -> tuple[dict, set[str]]:
	"""Employees the user can read (#206), plus every employee who left on or before `to_date` (same filters).
	A user with a User Permission must still see the balance of a left employee. Return the rows by name and
	the names that only this exception adds; `fields` must have `name`. 2 queries."""
	rows = {
		row.name: row
		for row in frappe.get_list("Employee", filters=emp_filters, fields=fields, limit_page_length=0)
	}
	# "is set" is needed: Frappe reads an empty date as 0001-01-01 in "<=", so every working employee would match.
	left_filters = [["Employee", field, "=", value] for field, value in emp_filters.items()] + [
		["Employee", "relieving_date", "is", "set"],
		["Employee", "relieving_date", "<=", to_date],
	]
	left = frappe.get_all("Employee", filters=left_filters, fields=fields, limit_page_length=0)
	extra = {row.name for row in left} - set(rows)
	rows.update({row.name: row for row in left if row.name in extra})
	return rows, extra


def permitted_names(doctype: str, filters: Optional[dict] = None) -> set[str]:
	"""Names of `doctype` that the session user can read, with User Permissions applied. Use it to
	limit the rows of a raw `frappe.qb` or `frappe.db.sql` read in a report."""
	return set(frappe.get_list(doctype, filters=filters or {}, pluck="name", limit_page_length=0))


def explainer_html(
	columns: Sequence[tuple[str, str]],
	managers: Sequence[tuple[str, str]],
	about: Sequence[tuple[str, str]] = (),
	filters: Sequence[tuple[str, str]] = (),
) -> str:
	"""
	Returns the explainer of a report (#330): collapsed sections, "Intended use and results" from `about` and "Filters" from `filters` (if given), "What each column means" from
	`columns` and "For managers: how to change it" from `managers`. Both are (name, text) pairs.
	"""

	def section(title, rows):
		body = "".join(
			f"<tr><td><b>{escape_html(name)}</b></td><td>{escape_html(text)}</td></tr>" for name, text in rows
		)
		return (
			f"<details class='mb-2'><summary><b>{escape_html(title)}</b></summary>"
			f"<table class='table table-bordered table-sm mt-2'>{body}</table></details>"
		)

	intro = section("Intended use and results", about) if about else ""
	if filters:
		intro += section("Filters: what each one does", filters)
	return (
		intro
		+ section("What each column means", columns)
		+ section("For managers: how to change it", managers)
	)
