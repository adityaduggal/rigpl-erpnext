// Weight UOM links show the UOMs of the category Mass only (#335). Item has the field itself,
// the other doctypes have it on their item table.
(function () {
	const QUERY = "rigpl_erpnext.utils.uom_utils.get_uom_query";
	const ITEM_TABLES = {
		Quotation: "items",
		"Sales Order": "items",
		"Sales Invoice": "items",
		"POS Invoice": "items",
		"Delivery Note": "items",
		"Packing Slip": "items",
		"Supplier Quotation": "items",
		"Purchase Order": "items",
		"Purchase Invoice": "items",
		"Purchase Receipt": "items",
	};
	const mass_filters = () => ({ query: QUERY, filters: { category: "Mass" } });

	frappe.ui.form.on("Item", {
		setup: function (frm) {
			frm.set_query("weight_uom", mass_filters);
		},
		refresh: function (frm) {
			if (frm.doc.has_variants && !frm.is_new()) {
				frm.add_custom_button(
					__("Recalculate Weights"),
					() =>
						frappe.call({
							method: "rigpl_erpnext.utils.item_wt_utils.recalculate_weights",
							args: { template: frm.doc.name },
						}),
					__("Actions")
				);
			}
		},
	});
	Object.keys(ITEM_TABLES).forEach((doctype) => {
		frappe.ui.form.on(doctype, {
			setup: function (frm) {
				frm.set_query("weight_uom", ITEM_TABLES[doctype], mass_filters);
			},
		});
	});
})();
