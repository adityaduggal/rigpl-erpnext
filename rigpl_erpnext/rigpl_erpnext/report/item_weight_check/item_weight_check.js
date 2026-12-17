// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt
/* global rigpl_erpnext */

frappe.query_reports["Item Weight Check"] = {
	after_datatable_render: function () {
		rigpl_erpnext.report.show_explainer(
			"rigpl_erpnext.rigpl_erpnext.report.item_weight_check.item_weight_check.get_explainer"
		);
	},
	formatter: rigpl_erpnext.report.blank_zero_formatter,
	filters: [
		{
			fieldname: "weight_in",
			label: "Weight in",
			fieldtype: "Link",
			options: "UOM",
			description: "A Mass UOM, e.g. Milligram. Empty: the Weight UOM of the template.",
			get_query: function () {
				return {
					query: "rigpl_erpnext.utils.uom_utils.get_uom_query",
					filters: { category: "Mass" },
				};
			},
		},
		{
			fieldname: "only_actual",
			label: "Only with Actual Weight",
			fieldtype: "Check",
		},
		{
			fieldname: "template",
			label: "Template",
			fieldtype: "Link",
			options: "Item",
			get_query: function () {
				return { filters: { has_variants: 1 } };
			},
		},
		{
			fieldname: "bm",
			label: "Base Material",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_bm_query" };
			},
		},
		{
			fieldname: "tt",
			label: "Tool Type",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_tt_query" };
			},
		},
		{
			fieldname: "quality",
			label: "Quality",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_quality_query" };
			},
		},
		{
			fieldname: "brand",
			label: "Brand",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_brand_query" };
			},
		},
		{
			fieldname: "series",
			label: "Series",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_series_query" };
			},
		},
		{
			fieldname: "spl",
			label: "Special Treatment",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_spl_query" };
			},
		},
		{
			fieldname: "purpose",
			label: "Purpose",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_purpose_query" };
			},
		},
		{
			fieldname: "type",
			label: "Type Selector",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_type_query" };
			},
		},
		{
			fieldname: "mtm",
			label: "Material to Machine",
			fieldtype: "Link",
			options: "Item Attribute Value",
			ignore_link_validation: true,
			get_query: function () {
				return { query: "rigpl_erpnext.utils.attribute_query.attribute_mtm_query" };
			},
		},
	],
};
