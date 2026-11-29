// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

frappe.query_reports["SEO Audit"] = {
    filters: [
        {
            fieldname: "fault_type",
            label: __("Fault Type"),
            fieldtype: "Select",
            // as `FAULT_TYPES` of seo/page_check.py
            options: [""].concat([
                "Page Status",
                "Title",
                "Description",
                "H1",
                "Heading Order",
                "Image Alt",
                "JSON-LD",
                "Missing Property",
                "Canonical",
                "Noindex",
                "Breadcrumb"
            ])
        },
        {
            fieldname: "reference_doctype",
            label: __("Page Type"),
            fieldtype: "Select",
            options: ["", "Web Page", "Website Item", "Item Group", "Blog Post", "Blog Category"]
        }
    ],

    onload(report) {
        report.page.add_inner_button(__("Run Audit Now"), () => {
            frappe.call({method: "rigpl_erpnext.website_rigpl.seo.audit.run_audit_now"}).then(r => {
                frappe.msgprint(r.message
                    ? __("The audit started. Refresh the report after some minutes.")
                    : __("The audit is already running."));
            });
        });
        report.page.add_inner_button(__("Help"), () => rigpl_erpnext.show_user_guide(
            "website_seo_audit", __("SEO Audit")));
    }
};
