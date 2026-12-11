"""
One place that knows which Warehouses a stock report shows and what kind of stock each one holds (#309).
The fields Listing Serial and Short Code of the Warehouse say which warehouses are listed and in which
order. The Warehouse Type says the bucket. A report reads them here and has no warehouse name in its code.
"""
import frappe

READY = "ready"
RAW_MATERIAL = "raw_material"
WIP = "wip"
CONSUMABLE = "consumable"
SUBCONTRACTING = "subcontracting"
RECOVERABLE = "recoverable"

FINISHED_STOCK = "Finished Stock"
DEAD_STOCK = "Dead Stock"

BUCKET_BY_TYPE = {
    FINISHED_STOCK: READY,
    DEAD_STOCK: READY,
    "Raw Material": RAW_MATERIAL,
    "Work In Progress": WIP,
    "Consumable": CONSUMABLE,
    "Subcontracting": SUBCONTRACTING,
    "Recoverable Stock": RECOVERABLE,
}

# Bin actual_qty goes to this qty_dict key (get_quantities_for_items) for each Warehouse Type. Finished and
# Dead Stock are 1 bucket but 2 keys.
ACTUAL_QTY_BY_WH_TYPE = {
    FINISHED_STOCK: "finished_qty",
    "Work In Progress": "wip_qty",
    "Consumable": "consumeable_qty",
    "Raw Material": "raw_material_qty",
    DEAD_STOCK: "dead_qty",
    "Recoverable Stock": "rejected_qty",
    "Subcontracting": "on_po",
}


def get_stock_bucket(warehouse_type):
    """The bucket of a Warehouse Type. A blank or new type is WIP, as the stock reports always counted it."""
    return BUCKET_BY_TYPE.get(warehouse_type, WIP)


def get_listed_warehouses():
    """
    1 query: the warehouses that are not groups or disabled and have a Listing Serial, by Listing Serial.
    """
    wh = frappe.qb.DocType("Warehouse")
    return (
        frappe.qb.from_(wh)
        .select(wh.name, wh.rig_short_code, wh.rig_listing_serial, wh.warehouse_type,
            wh.rig_is_subcontracting_warehouse, wh.rig_delivery_rule)
        .where((wh.is_group == 0) & (wh.disabled == 0) & (wh.rig_listing_serial != 0))
        .orderby(wh.rig_listing_serial)
        .run(as_dict=1)
    )


def get_warehouses_by_type():
    """1 query: {warehouse type: [warehouse names]} of the warehouses that are not groups."""
    wh = frappe.qb.DocType("Warehouse")
    rows = frappe.qb.from_(wh).select(wh.name, wh.warehouse_type).where(wh.is_group == 0).orderby(wh.name) \
        .run(as_dict=1)
    result = {}
    for row in rows:
        result.setdefault(row.warehouse_type, []).append(row.name)
    return result


def get_warehouses_by_bucket(by_type=None):
    """
    {bucket: [warehouse names]}, every bucket of BUCKET_BY_TYPE present. Pass the result of
    get_warehouses_by_type when the caller has it, to save the query.
    """
    by_type = get_warehouses_by_type() if by_type is None else by_type
    result = {bucket: [] for bucket in set(BUCKET_BY_TYPE.values())}
    for warehouse_type, names in by_type.items():
        result[get_stock_bucket(warehouse_type)] += names
    return result


def names_or_blank(names):
    """For an IN list: an empty list makes invalid SQL, so it becomes one name that does not exist."""
    return list(names) or [""]
