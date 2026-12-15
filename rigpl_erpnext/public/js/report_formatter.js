/* global rigpl_erpnext */
// Shared formatter for Script Reports (#143).
// Frappe shows an empty Float cell as "0.000", and the "> 0" column filter then compares the text
// "0.000" > "0", which is true. This formatter shows an empty cell for an empty or 0 number, so
// the cell is easy to read and the "> 0" filter removes it.
// Use it in a report: "formatter": rigpl_erpnext.report.blank_zero_formatter,
frappe.provide("rigpl_erpnext.report");

rigpl_erpnext.report.NUMBER_TYPES = ["Float", "Currency", "Int", "Percent"];

rigpl_erpnext.report.blank_zero_formatter = function (
    value,
    row,
    column,
    data,
    default_formatter
) {
    if (column && rigpl_erpnext.report.NUMBER_TYPES.includes(column.fieldtype)) {
        const precision =
            column.fieldtype === "Int"
                ? 0
                : cint(column.precision) || cint(frappe.boot.sysdefaults.float_precision) || 3;
        if (value === null || value === undefined || value === "" || flt(value, precision) === 0) {
            return "";
        }
    }
    return default_formatter(value, row, column, data);
};

// Fills the whole cell. The margin covers the cell padding of the datatable
rigpl_erpnext.report.fill_cell = function (html, color) {
    return `<div style="margin: -8px; padding: 8px; color: #000;
        background-color: ${color}">${html || "&nbsp;"}</div>`;
};

// The shade of a priority comes from the priority helper (utils/priority_utils.py,
// get_priority_color) through the boot session (#331). Returns undefined for a priority that is
// not urgent
rigpl_erpnext.report.priority_color = function (priority) {
    return (frappe.boot.rigpl_priority_colors || {})[cint(priority)];
};

// A report formatter with colour: blank_zero_formatter, then the cell is filled with the colour
// that get_color(data, column) returns. No colour: the cell stays as it is.
// Use it in a report: "formatter": rigpl_erpnext.report.color_formatter(data => ...),
rigpl_erpnext.report.color_formatter = function (get_color) {
    return function (value, row, column, data, default_formatter) {
        const html = rigpl_erpnext.report.blank_zero_formatter(
            value,
            row,
            column,
            data,
            default_formatter
        );
        const color = data && get_color(data, column);
        return color ? rigpl_erpnext.report.fill_cell(html, color) : html;
    };
};

// Shades a level column by its priority column, for example {make_or_buy: "make_pri"} (#323).
// Only urgent levels get a colour: the other cells stay white.
rigpl_erpnext.report.level_formatter = function (priority_of) {
    return rigpl_erpnext.report.color_formatter(
        (data, column) =>
            column &&
            priority_of[column.fieldname] &&
            rigpl_erpnext.report.priority_color(data[priority_of[column.fieldname]])
    );
};

// IFP style (#329): the whole row takes the shade of its row priority, for example "make_pri".
// A column with its own priority, for example {push: "push_pri"}, takes the shade of that priority
// and, when it is not urgent or blank, the shade of the row.
rigpl_erpnext.report.row_level_formatter = function (row_priority, priority_of) {
    return rigpl_erpnext.report.color_formatter((data, column) => {
        const own = column && priority_of[column.fieldname];
        return (
            (own && rigpl_erpnext.report.priority_color(data[own])) ||
            rigpl_erpnext.report.priority_color(data[row_priority])
        );
    });
};

// Shows the explainer of a report below its data (#330): `method` is a whitelisted method that
// returns the HTML. Call it from after_datatable_render of the report.
rigpl_erpnext.report.show_explainer = function (method) {
    const main = frappe.query_report.page.main;
    frappe.call({
        method: method,
        callback: function (r) {
            main.find(".rigpl-explainer").remove();
            $('<div class="rigpl-explainer mt-4">').html(r.message).appendTo(main);
        },
    });
};
