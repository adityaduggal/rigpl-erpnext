"""User guides in `docs/user/`, shown in a desk dialog (#186). They are not web pages."""
from __future__ import unicode_literals

import re

import frappe
from frappe.utils import escape_html, md_to_html

# {guide: DocType that the user must be able to read}
GUIDES = {
    "bom_templates": "BOM Template RIGPL",
    "process_sheet": "Process Sheet",
    "reorder_level": "Item",
    "rigpl_settings": "RIGPL Settings",
    "sales_order_quantity": "Sales Order",
    "warehouse_delivery_rules": "Warehouse",
    "website_seo_audit": "SEO Audit Log",
    "website_seo_rules": "SEO Rule",
    "website_seo_schema": "Schema Template",
    "website_seo_settings": "SEO Settings",
    "website_seo_setup": "SEO Settings",
    "website_seo_sitemap": "SEO Settings",
    "website_theme": "Website Theme",
}


@frappe.whitelist()
def get_user_guide(guide):
    """Returns the guide as HTML for a user who can read its DocType."""
    doctype = GUIDES.get(guide)
    if not doctype:
        frappe.throw("Unknown guide: {}".format(guide))
    if not frappe.has_permission(doctype, "read"):
        frappe.throw("Not permitted to read this guide", frappe.PermissionError)
    with open(frappe.get_app_path("rigpl_erpnext", "docs", "user", guide + ".md")) as guide_file:
        text = guide_file.read()
    return get_collapsed_html(text)


def get_collapsed_html(text, level=2):
    """Each `##` section is shown collapsed, and each `###` section inside it."""
    intro, *sections = re.split(r"^{0} ".format("#" * level), text, flags=re.MULTILINE)
    # md_to_html gives None for an empty text
    html = [md_to_html(intro) or ""]
    for section in sections:
        title, body = section.split("\n", 1)
        content = get_collapsed_html(body, 3) if level == 2 else md_to_html(body) or ""
        html.append("<details{0}><summary><b>{1}</b></summary>{2}</details>".format(
            ' class="ml-3"' if level == 3 else "", escape_html(title), content))
    return "".join(html)
