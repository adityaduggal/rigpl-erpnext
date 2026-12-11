// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

frappe.ui.form.on("Warehouse", {
    refresh(frm) {
        frm.add_custom_button(__("Delivery Rules Guide"), () => rigpl_erpnext.show_user_guide(
            "warehouse_delivery_rules", __("Warehouse Delivery Rules")));
    }
});
