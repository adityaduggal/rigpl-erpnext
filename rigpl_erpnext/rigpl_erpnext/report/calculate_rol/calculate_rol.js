frappe.query_reports["Calculate ROL"] = {
	"formatter": rigpl_erpnext.report.blank_zero_formatter,
	"onload": rigpl_erpnext.add_rol_guide_button,
	"filters": [
		{
			"fieldname":"months",
			"label": "Period",
			"fieldtype": "Data",
			"reqd": 1,
			"default": "3,6,12,24,48",
		},
		{
			"fieldname":"to_date",
			"label": "To Date",
			"fieldtype": "Date",
			"default": frappe.datetime.get_today(),
			"reqd": 1,
		},
		{
			"fieldname":"item",
			"label": "Item Code",
			"fieldtype": "Link",
			"options": "Item",
			"reqd": 1,
			"get_query": function(){ return {'filters': [['Item', 'has_variants','=', 0]]}}
		},
		{
			"fieldname":"cumulative",
			"label": "Cumulative",
			"fieldtype": "Check",
			"default": 1,
		}
	]
}
