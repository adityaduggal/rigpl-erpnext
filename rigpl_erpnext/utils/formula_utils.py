"""
One way to run the formulas and rules that users write (#345): Item net weight, BOM Template RM qty,
operation time, batch size, scrap qty, BOM Template, Item and Pricing Rule rules.

It is a thin wrapper over `frappe.safe_eval` (RestrictedPython). The sandbox stays Frappe's, so
Frappe updates apply here. This module only adds the text clean-up and a few functions.
"""

import math
import re
from typing import Mapping

import frappe

# Frappe allows int, float and round (frappe/utils/safe_exec.py WHITELISTED_SAFE_EVAL_GLOBALS)
EXTRA_FUNCTIONS = {"ceiling": math.ceil, "CEILING": math.ceil, "min": min, "max": max, "abs": abs}
FORMULA_FUNCTIONS = {"int", "float", "round"} | set(EXTRA_FUNCTIONS)

REPLACEMENTS = (("&&", " and "), ("||", " or "), ("&gt;", ">"), ("&lt;", "<"), ("^", "**"))
WORDS = ((re.compile(r"\btrue\b"), "True"), (re.compile(r"\bfalse\b"), "False"))
# ! is "not", but != stays
NOT = re.compile(r"!(?!=)")


def clean_formula(formula: str) -> str:
	"""Turns spreadsheet and JavaScript style (^, &&, ||, !, true) into Python. Running it twice is safe."""
	formula = formula or ""
	for old, new in REPLACEMENTS:
		formula = formula.replace(old, new)
	for pattern, new in WORDS:
		formula = pattern.sub(new, formula)
	return NOT.sub(" not ", formula).strip()


def evaluate_formula(formula: str, values: Mapping):
	"""Returns the result of the formula with `values` as its variables. Errors are raised as they are."""
	return frappe.safe_eval(clean_formula(formula), dict(EXTRA_FUNCTIONS), dict(values))
