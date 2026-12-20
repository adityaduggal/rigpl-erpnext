import frappe

FIELDS = ("pl_item", "stock_maintained")

# Custom Fields that hold a formula. They become Code fields with the JS mode (#364).
FORMULA_FIELDS = {
    "BOM Operation": ("operation_time_formula", "batch_size_formula", "scrap_qty_formula"),
    "Item": ("rig_net_weight_formula",),
}
TEXT_TYPES = ("Data", "Small Text", "Text")


def execute():
    convert_yes_no_to_check()
    convert_formula_fields_to_code()


def convert_yes_no_to_check():
    """
    Item `pl_item` and `stock_maintained` change from a Yes/No Select to a Check (#106).
    "Yes" becomes 1. "No" and empty become 0. Migrate runs the patches before it syncs the
    custom fields, so this patch converts the values while the column is still text, then
    changes the Custom Field and the column itself. Idempotent: a field that is a Check
    already is skipped.
    """
    item = frappe.qb.DocType("Item")
    changed = False
    for field in FIELDS:
        custom_field = frappe.db.get_value(
            "Custom Field", {"dt": "Item", "fieldname": field}, ["name", "fieldtype"], as_dict=True
        )
        if not custom_field or custom_field.fieldtype == "Check":
            continue

        yes_before = frappe.db.count("Item", {field: "Yes"})
        frappe.qb.update(item).set(item[field], "1").where(item[field] == "Yes").run()
        frappe.qb.update(item).set(item[field], "0").where(item[field].isnull() | (item[field] != "1")).run()
        frappe.db.set_value(
            "Custom Field", custom_field.name, {"fieldtype": "Check", "options": None, "default": "0"}
        )
        changed = True
        print(f"Item {field}: {yes_before} Yes became 1, the other Items became 0.")

    if not changed:
        return

    frappe.clear_cache(doctype="Item")
    frappe.db.updatedb("Item")  # the columns become int(1)
    for field in FIELDS:
        yes_after = frappe.db.count("Item", {field: 1})
        print(f"Item {field}: {yes_after} Items are 1 after the change.")


def convert_formula_fields_to_code():
    """
    The formula Custom Fields change from Data, Small Text or Text to Code with the JS mode (#364).
    The Code editor shows the matching bracket, and the 140 character limit of Data goes away.
    Frappe v13 does not allow Data to Code in a Custom Field, so this patch sets the type in the
    database, and the column becomes longtext. It runs before the custom/*.json sync, and the JSON
    has the same type. The values stay as they are. Idempotent: a field that is Code already is skipped.
    """
    for doctype, fieldnames in FORMULA_FIELDS.items():
        changed = []
        for fieldname in fieldnames:
            custom_field = frappe.db.get_value(
                "Custom Field", {"dt": doctype, "fieldname": fieldname}, ["name", "fieldtype"], as_dict=True
            )
            if not custom_field or custom_field.fieldtype not in TEXT_TYPES:
                continue
            frappe.db.set_value("Custom Field", custom_field.name, {"fieldtype": "Code", "options": "JS"})
            changed.append(fieldname)
        if not changed:
            continue
        frappe.clear_cache(doctype=doctype)
        frappe.db.updatedb(doctype)  # the columns become longtext
        print(f"{doctype}: {', '.join(changed)} are Code fields now.")
