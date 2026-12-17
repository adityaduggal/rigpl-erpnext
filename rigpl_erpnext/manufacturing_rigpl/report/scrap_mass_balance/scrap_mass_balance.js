// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

/* global rigpl_erpnext */

frappe.query_reports["Scrap Mass Balance"] = {
	filters: [
		{
			fieldname: "view",
			label: __("View"),
			fieldtype: "Select",
			reqd: 1,
			default: "Mass Balance",
			options: ["Mass Balance", "Scrap Items", "Suggested Scrap %"].join("\n"),
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -12),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "baseline_from_date",
			label: __("Baseline From"),
			fieldtype: "Date",
			default: "2018-01-01",
		},
		{
			fieldname: "baseline_to_date",
			label: __("Baseline To"),
			fieldtype: "Date",
			default: "2018-12-31",
		},
		{
			fieldname: "bm",
			label: __("Base Material"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: () => ({ query: "rigpl_erpnext.utils.attribute_query.attribute_bm_query" }),
		},
		{
			fieldname: "tt",
			label: __("Tool Type"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: () => ({ query: "rigpl_erpnext.utils.attribute_query.attribute_tt_query" }),
		},
		{
			fieldname: "quality",
			label: __("Quality"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: () => ({
				query: "rigpl_erpnext.utils.attribute_query.attribute_quality_query",
			}),
		},
		{
			fieldname: "series",
			label: __("Series"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: () => ({
				query: "rigpl_erpnext.utils.attribute_query.attribute_series_query",
			}),
		},
		{
			fieldname: "spl",
			label: __("Special Treatment"),
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: () => ({
				query: "rigpl_erpnext.utils.attribute_query.attribute_spl_query",
			}),
		},
		{
			fieldname: "bom_template",
			label: __("BOM Template"),
			fieldtype: "Link",
			options: "BOM Template RIGPL",
		},
		{
			fieldname: "operation",
			label: __("Operation"),
			fieldtype: "Link",
			options: "Operation",
		},
		{
			fieldname: "group_by",
			label: __("Group By"),
			fieldtype: "Select",
			default: "Attributes",
			options: ["Attributes", "BOM Template", "Operation"].join("\n"),
		},
		{
			fieldname: "attribute_columns",
			label: __("Attribute Columns"),
			fieldtype: "MultiSelectList",
			default: ["Base Material", "Tool Type"],
			get_data: (txt) => frappe.db.get_link_options("Item Attribute", txt),
		},
	],
	after_datatable_render: function () {
		rigpl_erpnext.report.show_explainer(
			"rigpl_erpnext.manufacturing_rigpl.report.scrap_mass_balance.scrap_mass_balance.get_explainer"
		);
	},
	formatter: rigpl_erpnext.report.blank_zero_formatter,
};
