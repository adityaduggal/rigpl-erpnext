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
			fieldname: "view",
			label: __("View"),
			fieldtype: "Select",
			options: ["Job Cards", "FG Item", "Made to Order", "RM Item", "BOM Template"].join(
				"\n"
			),
			default: "Job Cards",
		},
		{
			fieldname: "attributes_of",
			label: __("Attributes Of"),
			fieldtype: "Select",
			options: "FG Item\nRM Item",
			default: "FG Item",
		},
		{
			fieldname: "bm",
			label: __("Base Material"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_bm_query" };
			},
		},
		{
			fieldname: "tt",
			label: __("Tool Type"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_tt_query" };
			},
		},
		{
			fieldname: "quality",
			label: __("Quality"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_quality_query" };
			},
		},
		{
			fieldname: "series",
			label: __("Series"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_series_query" };
			},
		},
		{
			fieldname: "spl",
			label: __("Special Treatment"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_spl_query" };
			},
		},
		{
			fieldname: "item_code",
			label: __("FG Item"),
			fieldtype: "Link",
			options: "Item",
		},
		{
			fieldname: "item_template",
			label: __("FG Template"),
			fieldtype: "Link",
			options: "Item",
			get_query: function () {
				return { filters: { has_variants: 1 } };
			},
		},
		{
			fieldname: "rm_item",
			label: __("RM Item"),
			fieldtype: "Link",
			options: "Item",
		},
		{
			fieldname: "rm_template",
			label: __("RM Template"),
			fieldtype: "Link",
			options: "Item",
			get_query: function () {
				return { filters: { has_variants: 1 } };
			},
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
