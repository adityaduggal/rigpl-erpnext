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
