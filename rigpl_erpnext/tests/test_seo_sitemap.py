"""The sitemap and the Sitemap line of robots.txt (#273)."""
from unittest.mock import patch
from xml.etree import ElementTree

import frappe
from frappe.utils import get_datetime, get_html_for_route, get_url
from frappe.website.router import get_pages
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.website_rigpl.doctype.seo_settings import seo_settings
from rigpl_erpnext.website_rigpl.seo import sitemap

from .test_seo_meta import SeoTestCase, make_rule

ROUTE = "about"
SITEMAP = "https://example.com/sitemap.xml"


def get_dates() -> dict:
    """`lastmod` of each route of the sitemap, or None."""
    base = get_url("/")
    return {link["loc"][len(base) :]: link.get("lastmod") for link in sitemap.get_links()}


def as_date(value) -> str:
    return get_datetime(value).strftime("%Y-%m-%d")


def set_modified(doctype: str, name: str, value: str) -> None:
    frappe.db.set_value(doctype, name, "modified", value, update_modified=False)


def set_route_robots(route: str, value: str) -> None:
    doc = {"doctype": "Website Route Meta", "__newname": route}
    doc["meta_tags"] = [{"key": "robots", "value": value}]
    frappe.get_doc(doc).insert()


class SitemapTestCase(SeoTestCase):
    def setUp(self):
        super().setUp()
        frappe.db.sql("delete from `tabWebsite Meta Tag` where `key` = 'robots'")

    def get_group(self):
        filters = {"show_in_website": 1, "route": ["is", "set"]}
        groups = frappe.get_all("Item Group", filters=filters, fields=["name", "route"], limit=1)
        if not groups:
            self.skipTest("The site has no website Item Group")
        return groups[0]


class TestLinks(SitemapTestCase):
    def test_shown_item_group_is_listed_with_its_date(self):
        group = self.get_group()
        set_modified("Item Group", group.name, "2020-01-02 03:04:05")
        self.assertEqual(get_dates()[group.route], "2020-01-02")

    def test_hidden_item_group_is_not_listed(self):
        group = self.get_group()
        frappe.db.set_value("Item Group", group.name, "show_in_website", 0)
        self.assertNotIn(group.route, get_dates())

    def test_no_route_is_listed_two_times(self):
        locations = [link["loc"] for link in sitemap.get_links()]
        self.assertEqual(len(locations), len(set(locations)))

    def test_static_date_comes_from_its_data(self):
        set_modified("About Us Settings", None, "2020-02-03 00:00:00")
        newest = frappe.db.sql("select max(modified) from `tabWebsite Item` where published = 1")[0][0]
        dates = get_dates()
        self.assertEqual(dates["about"], "2020-02-03")
        if newest:
            self.assertEqual(dates["all-products"], as_date(newest))

    def test_unknown_static_page_has_no_date(self):
        core = [{"loc": get_url("/test-rigpl-static"), "lastmod": "2026-01-01"}]
        with patch.object(sitemap.core_sitemap, "get_context", return_value={"links": core}):
            self.assertIsNone(get_dates()["test-rigpl-static"])

    def test_failure_gives_the_core_links(self):
        core = [{"loc": get_url("/about"), "lastmod": "2026-01-01"}]
        with patch.object(sitemap.core_sitemap, "get_context", return_value={"links": core}):
            with patch.object(sitemap.SitemapLinks, "build", side_effect=ValueError):
                self.assertEqual(sitemap.get_links(), core)

    def test_query_count_does_not_grow_with_routes(self):
        make_rule("All", route_pattern="*", robots_template="index,follow")
        sitemap.get_links()
        with assert_max_queries(12, test_case=self):
            sitemap.get_links()


class TestNoindex(SitemapTestCase):
    def test_static_rule_drops_the_route(self):
        make_rule("A", route_pattern=ROUTE, robots_template="noindex,nofollow")
        dates = get_dates()
        self.assertNotIn(ROUTE, dates)
        self.assertIn("contact-us", dates)
        self.assertNotIn("contact", dates)

    def test_none_means_noindex(self):
        make_rule("A", route_pattern=ROUTE, robots_template="none")
        self.assertNotIn(ROUTE, get_dates())

    def test_jinja_rule_reads_the_document(self):
        group = self.get_group()
        template = "{{ 'noindex' if doc.name == %r else '' }}" % group.name
        make_rule("A", route_pattern=None, reference_doctype="Item Group", robots_template=template)
        self.assertNotIn(group.route, get_dates())

    def test_bad_template_keeps_the_route(self):
        make_rule("A", route_pattern=ROUTE, robots_template="{{ doc.nope.nope }}")
        self.assertIn(ROUTE, get_dates())

    def test_route_meta_drops_the_route(self):
        set_route_robots(ROUTE, "NOINDEX, nofollow")
        self.assertNotIn(ROUTE, get_dates())

    def test_route_meta_beats_the_rule(self):
        make_rule("A", route_pattern=ROUTE, robots_template="noindex")
        set_route_robots(ROUTE, "index,follow")
        self.assertIn(ROUTE, get_dates())


class TestPage(SitemapTestCase):
    def test_page_belongs_to_this_app(self):
        self.assertIn("rigpl_erpnext", get_pages()["sitemap.xml"].controller)

    def test_page_is_valid_xml(self):
        frappe.set_user("Guest")
        try:
            xml = get_html_for_route("sitemap.xml")
        finally:
            frappe.set_user("Administrator")
        root = ElementTree.fromstring(xml.strip())
        self.assertTrue(len(root))


class TestRobots(SitemapTestCase):
    def test_sitemap_line_is_added_one_time(self):
        text = "User-agent: *\nDisallow: /desk"
        new = seo_settings.make_robots(text, [], SITEMAP)
        self.assertIn("Sitemap: " + SITEMAP, new)
        self.assertTrue(new.startswith(text))
        self.assertEqual(seo_settings.make_robots(new, [], SITEMAP), new)

    def test_manager_sitemap_line_stays_alone(self):
        text = "Sitemap: https://example.com/own.xml"
        self.assertEqual(seo_settings.make_robots(text, [], SITEMAP), text)

    def test_save_writes_the_sitemap_line(self):
        frappe.db.set_value("Website Settings", None, "robots_txt", "User-agent: *")
        frappe.get_doc("SEO Settings", "SEO Settings").save()
        robots = frappe.db.get_single_value("Website Settings", "robots_txt", cache=False)
        self.assertEqual(robots.count("Sitemap: " + get_url("/sitemap.xml")), 1)
