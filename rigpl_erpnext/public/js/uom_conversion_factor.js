// UOM Conversion Factor: from and to UOM are limited to the UOMs of the selected category (#335).
frappe.ui.form.on("UOM Conversion Factor", {
	setup: function (frm) {
		["from_uom", "to_uom"].forEach((field) => {
			frm.set_query(field, () => ({
				query: "rigpl_erpnext.utils.uom_utils.get_uom_query",
				filters: { category: frm.doc.category || "" },
			}));
		});
	},
	refresh: function (frm) {
		if (frm.doc.category) {
			frm.add_custom_button(__("Fill UOM Categories"), () =>
				frappe.call({
					method: "rigpl_erpnext.utils.uom_utils.fill_uom_categories",
					args: { category: frm.doc.category },
					freeze: true,
				})
			);
		}
		frm.set_df_property(
			"from_uom",
			"description",
			frm.doc.category ? "" : __("Select the category first")
		);
	},
	category: function (frm) {
		// A UOM of another category stays only if the server accepts it, so clear both
		["from_uom", "to_uom"].forEach((field) => frm.doc[field] && frm.set_value(field, null));
		frm.trigger("refresh");
	},
});
