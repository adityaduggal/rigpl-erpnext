// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

frappe.ui.form.on("SEO Audit Log", {
    refresh(frm) {
        frm.add_custom_button(__("Check Again"), () => check_again(frm));
        frm.add_custom_button(__("Open Page"), () => window.open("/" + encodeURI(frm.doc.route || "")));
        frm.add_custom_button(__("Help"), () => rigpl_erpnext.show_user_guide(
            "website_seo_audit", __("SEO Audit")));
    }
});

function check_again(frm) {
    frappe.call({
        method: "rigpl_erpnext.website_rigpl.seo.audit.check_again",
        args: {log: frm.doc.name},
        freeze: true,
        freeze_message: __("Checking the page")
    }).then(r => {
        if (r.message) {
            frappe.show_alert({message: __("{0} faults remain", [r.message]), indicator: "orange"});
            frm.reload_doc();
            return;
        }
        frappe.show_alert({message: __("No faults. The log is deleted."), indicator: "green"});
        frappe.model.remove_from_locals(frm.doctype, frm.docname);
        frappe.set_route("List", frm.doctype);
    });
}
