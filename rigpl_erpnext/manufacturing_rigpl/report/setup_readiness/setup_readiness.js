// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

/* global rigpl_erpnext */

frappe.query_reports["Setup Readiness"] = {
	filters: [
		{
			fieldname: "step",
			label: __("Step"),
			fieldtype: "Select",
			options: ["", "S1", "S2", "S3", "S4", "S6", "S7"].join("\n"),
		},
	],
	after_datatable_render: function () {
		rigpl_erpnext.report.show_explainer(
			"rigpl_erpnext.manufacturing_rigpl.report.setup_readiness.setup_readiness.get_explainer"
		);
	},
	formatter: rigpl_erpnext.report.blank_zero_formatter,
};

// The list filter comes from route_options, which stays in memory: the names are too long for a URL
$(document)
	.off("click.rigpl_gap_link")
	.on("click.rigpl_gap_link", "a.rigpl-gap-link", function (e) {
		e.preventDefault();
		const link = $(this);
		// .attr() gives the raw string; .data() would guess its type
		frappe.route_options = { name: ["in", JSON.parse(link.attr("data-names"))] };
		frappe.set_route("List", link.attr("data-doctype"), "List");
	});
