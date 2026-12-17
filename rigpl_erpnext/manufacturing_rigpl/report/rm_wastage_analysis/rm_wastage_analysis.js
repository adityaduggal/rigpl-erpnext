// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

/* global rigpl_erpnext */

frappe.query_reports["RM Wastage Analysis"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "group_by",
			label: __("Group By"),
			fieldtype: "Select",
			options: "\nBOM Template\nFG Item\nRM Item",
		},
		{
			fieldname: "bom_template",
			label: __("BOM Template"),
			fieldtype: "Link",
			options: "BOM Template RIGPL",
		},
		{
			fieldname: "over_limit_only",
			label: __("Over Limit Only"),
			fieldtype: "Check",
		},
		{
			fieldname: "bypassed_only",
			label: __("Bypassed Only"),
			fieldtype: "Check",
		},
	],
	after_datatable_render: function () {
		rigpl_erpnext.report.show_explainer(
			"rigpl_erpnext.manufacturing_rigpl.report.rm_wastage_analysis.rm_wastage_analysis.get_explainer"
		);
	},
	formatter: rigpl_erpnext.report.blank_zero_formatter,
};
