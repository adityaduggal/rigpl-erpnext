/* global rigpl_erpnext */
frappe.query_reports["Items For Production"] = {
    filters: [
        {
            fieldname: "rm",
            label: "Is RM",
            fieldtype: "Link",
            options: "Item Attribute Value",
            ignore_link_validation: true,
            get_query: function () {
                return { query: "rigpl_erpnext.utils.attribute_query.attribute_rm_query" };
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
            fieldname: "series",
            label: "Series",
            fieldtype: "Link",
            options: "Item Attribute Value",
            reqd: 0,
            ignore_link_validation: true,
            get_query: function () {
                return { query: "rigpl_erpnext.utils.attribute_query.attribute_series_query" };
            },
        },
        {
            fieldname: "quality",
            label: "Quality",
            fieldtype: "Link",
            options: "Item Attribute Value",
            reqd: 0,
            ignore_link_validation: true,
            get_query: function () {
                return { query: "rigpl_erpnext.utils.attribute_query.attribute_quality_query" };
            },
        },
        {
            fieldname: "tt",
            label: "Tool Type",
            fieldtype: "Link",
            options: "Item Attribute Value",
            reqd: 0,
            ignore_link_validation: true,
            get_query: function () {
                return { query: "rigpl_erpnext.utils.attribute_query.attribute_tt_query" };
            },
        },
        {
            fieldname: "spl",
            label: "Special Treatment",
            fieldtype: "Link",
            options: "Item Attribute Value",
            reqd: 0,
            ignore_link_validation: true,
            get_query: function () {
                return { query: "rigpl_erpnext.utils.attribute_query.attribute_spl_query" };
            },
        },
        {
            fieldname: "item",
            label: "Item Code",
            fieldtype: "Link",
            options: "Item",
            get_query: function () {
                return { filters: [["Item", "has_variants", "=", 0]] };
            },
        },
    ],
    // The priority of each level gives its shade: docs/user/reorder_level.md, Priority levels
    formatter: rigpl_erpnext.report.level_formatter({ make_or_buy: "make_pri", push: "push_pri" }),
    onload: rigpl_erpnext.add_rol_guide_button,
};
