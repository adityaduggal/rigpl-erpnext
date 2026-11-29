"""The website values of RIGPL Settings (#274)."""
import frappe
from frappe.tests.utils import FrappeTestCase

from rigpl_erpnext.website_rigpl.catalog import get_stock_cap_settings
from rigpl_erpnext.website_rigpl.settings import get_int_setting, get_setting

DOCTYPE = "RIGPL Settings"


def clear_settings_cache() -> None:
    frappe.local.document_cache.clear()
    frappe.clear_document_cache(DOCTYPE, DOCTYPE)


def set_settings(**values) -> None:
    for fieldname, value in values.items():
        frappe.db.set_value(DOCTYPE, None, fieldname, value)
    clear_settings_cache()


class TestWebsiteSettings(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()
        clear_settings_cache()

    def test_empty_field_gives_the_doctype_default(self):
        set_settings(website_stock_cap=0, website_stock_cap_label=None, website_zero_stock_label=None)
        self.assertEqual(get_stock_cap_settings(), (100, "{cap}+", "On request"))
        set_settings(website_max_category_weightage=None)
        self.assertEqual(get_int_setting("website_max_category_weightage"), 1000)

    def test_set_value_wins(self):
        set_settings(website_zero_stock_label="Ask us")
        self.assertEqual(get_setting("website_zero_stock_label"), "Ask us")

    def test_unknown_usage_purpose_stops_the_save(self):
        settings = frappe.get_doc(DOCTYPE, DOCTYPE)
        settings.website_usage_purposes = "Repack\nNot a purpose"
        with self.assertRaises(frappe.ValidationError):
            settings.validate_website_usage_purposes()

    def test_negative_value_stops_the_save(self):
        settings = frappe.get_doc(DOCTYPE, DOCTYPE)
        settings.website_max_category_weightage = -1
        with self.assertRaises(frappe.NonNegativeError):
            settings.save()
