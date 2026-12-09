// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

frappe.listview_settings["SEO Audit Log"] = {
    onload(listview) {
        listview.page.add_inner_button(__("Help"), () => rigpl_erpnext.show_user_guide(
            "website_seo_audit", __("SEO Audit")));
    }
};
