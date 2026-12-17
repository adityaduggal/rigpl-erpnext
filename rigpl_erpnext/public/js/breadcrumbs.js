// Copyright (c) 2026, Rohit Industries Group Private Limited and contributors
// For license information, please see license.txt

// The module has no workspace of its own. Its pages belong to the Website workspace.
frappe.breadcrumbs.module_map["Website-RIGPL"] = "Website";

// Icon of the Manufacturing RIGPL workspace: a factory with a gear, unlike the building of Manufacturing
$(() => {
	$("body").append(`<svg xmlns="http://www.w3.org/2000/svg" style="display: none">
		<symbol id="icon-manufacturing-rigpl" viewBox="0 0 24 24">
			<path d="M3 21V9l6 4V9l6 4V4h5v17H3z" fill="none" stroke="var(--icon-stroke)" stroke-linejoin="round"/>
			<circle cx="9.5" cy="17" r="1.8" fill="none" stroke="var(--icon-stroke)"/>
			<path d="M9.5 14v1.2M9.5 18.8V20M6.5 17h1.2M11.3 17h1.2M7.4 14.9l.85.85M10.75 18.25l.85.85M7.4 19.1l.85-.85M10.75 15.75l.85-.85" stroke="var(--icon-stroke)" stroke-linecap="round"/>
		</symbol>
	</svg>`);
});
