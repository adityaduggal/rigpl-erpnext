"""The user guides of the website SEO. The examples of the setup guide must save."""
import os

import frappe

from rigpl_erpnext.utils.guide_utils import GUIDES, get_user_guide
from rigpl_erpnext.website_rigpl.website_data.seo import importer

from .test_seo_seed import SeedTestCase

CARBIDE = {
    "rule_name": "Carbide product pages",
    "reference_doctype": "Website Item",
    "route_pattern": "carbide-tools/*",
    "priority": 20,
    "title_template": "{{ item.name if item.is_template else item.code ~ ' - ' ~ item.category }}",
    "description_template": "Buy {{ item.name }} from {{ site.brand }}. Category: {{ item.category }}.",
    "og_type_template": "product",
    "schema_templates": ["Product Group", "Product"],
}
BLOG_CATEGORY = {
    "rule_name": "Blog category pages",
    "reference_doctype": "Blog Category",
    "priority": 10,
    "title_template": "{{ page.h1 }} | {{ site.brand }}",
    "description_template": "Articles about {{ page.h1 }} from {{ site.brand }}.",
}
HIDDEN = {
    "rule_name": "Hidden campaign pages",
    "route_pattern": "campaign/*",
    "priority": 30,
    "robots_template": "noindex, follow",
}
SERVICE_RULE = {
    "rule_name": "Service pages",
    "route_pattern": "services/*",
    "priority": 20,
    "title_template": "{{ page.h1 }} | {{ site.brand }}",
    "schema_templates": ["Service Page"],
}
SERVICE_TEMPLATES = [
    {
        "template_name": "Service Country",
        "schema_type": "Country",
        "applies_to": "Component",
        "properties": [("name", "Expression", "site.organization.address.country_code")],
    },
    {
        "template_name": "Service Page",
        "schema_type": "Service",
        "applies_to": "Page Type",
        "id_expression": "{{ page.url }}#service",
        "properties": [
            ("name", "Expression", "page.h1"),
            ("url", "Expression", "page.url"),
            ("provider", "Template", "Company Ref"),
            ("areaServed", "Template", "Service Country"),
        ],
    },
]


def make_property(name, value_type, value):
    field = "linked_template" if value_type == "Template" else "value"
    return {"property": name, "value_type": value_type, field: value}


class TestGuides(SeedTestCase):
    def test_each_guide_has_a_file(self):
        for guide in GUIDES:
            path = frappe.get_app_path("rigpl_erpnext", "docs", "user", guide + ".md")
            self.assertTrue(os.path.exists(path), guide)
        self.assertIn("working_hours_BGH-653.csv", get_user_guide("website_seo_setup"))

    def test_setup_examples_save(self):
        importer.create_missing_records()
        for example in SERVICE_TEMPLATES:
            rows = [make_property(*row) for row in example["properties"]]
            frappe.get_doc(dict(example, doctype="Schema Template", enabled=1, properties=rows)).insert()
        for example in (CARBIDE, BLOG_CATEGORY, HIDDEN, SERVICE_RULE):
            rows = [{"schema_template": name} for name in example.get("schema_templates", [])]
            frappe.get_doc(dict(example, doctype="SEO Rule", enabled=1, schema_templates=rows)).insert()

    def test_setup_examples_are_the_text_of_the_guide(self):
        path = frappe.get_app_path("rigpl_erpnext", "docs", "user", "website_seo_setup.md")
        with open(path) as guide:
            # a table cell writes `|` as `\|`
            text = guide.read().replace("\\|", "|")
        for example in (CARBIDE, BLOG_CATEGORY, HIDDEN, SERVICE_RULE, *SERVICE_TEMPLATES):
            for key, value in example.items():
                if key.endswith(("_template", "_pattern", "_expression", "_name")):
                    self.assertIn(value, text)
            for _name, _type, value in example.get("properties", []):
                self.assertIn(value, text)
