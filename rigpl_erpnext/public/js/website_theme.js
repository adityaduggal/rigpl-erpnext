// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

frappe.ui.form.on("Website Theme", {
    refresh(frm) {
        frm.add_custom_button(__("Help"), () => rigpl_erpnext.show_user_guide(
            "website_theme", __("Website Theme")));
    }
});
