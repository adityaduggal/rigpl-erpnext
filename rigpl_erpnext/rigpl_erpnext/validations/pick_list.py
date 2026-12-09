# Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
# For license information, please see license.txt
from rigpl_erpnext.utils.sales_utils import validate_delivery_warehouses


def validate(doc, method):
    """A Pick List for delivery picks only from the Warehouses that allow a delivery (#306)."""
    if doc.purpose == "Delivery" and getattr(doc, "_action", None) == "submit":
        validate_delivery_warehouses(doc, doc.locations)
