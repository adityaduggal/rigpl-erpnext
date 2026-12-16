// UOM Category: give the UOMs of its UOM Conversion Factor rows this category (#335).

frappe.ui.form.on("UOM Category", {
	refresh: function (frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("Fill UOMs of this Category"), () =>
				frappe.call({
					method: "rigpl_erpnext.utils.uom_utils.fill_uom_categories",
					args: { category: frm.doc.name },
					freeze: true,
				})
			);
		}
	},
});
