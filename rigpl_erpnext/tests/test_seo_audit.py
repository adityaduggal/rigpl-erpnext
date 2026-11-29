"""The SEO audit, its logs and the report SEO Audit (#276)."""
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.website.render import clear_cache
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.website_rigpl.report.seo_audit import seo_audit
from rigpl_erpnext.website_rigpl.seo import audit, context
from rigpl_erpnext.website_rigpl.seo.page_check import check_page

from .test_selling_reports import raw

ROUTE = "test-rigpl-audit"
OTHER = "test-rigpl-audit-other"
LIMITS = {"title": 60, "description": 160}
USER = "_test_rigpl_seo_audit@example.com"


def page(title="Drill", description="A drill", head="", body="<h1>Drill</h1>", canonical="/" + ROUTE):
    return (
        '<html><head><title>{}</title><meta name="description" content="{}">'
        '<link rel="canonical" href="https://example.com{}">{}</head><body>{}</body></html>'
    ).format(title, description, canonical, head, body)


def graph(*nodes):
    text = frappe.as_json({"@graph": list(nodes)})
    return '<script type="application/ld+json">{}</script>'.format(text)


def types(html, **values):
    return [fault_type for fault_type, _ in check_page(html, ROUTE, LIMITS, **values)]


class TestPageCheck(FrappeTestCase):
    def test_good_page_has_no_fault(self):
        self.assertEqual(types(page()), [])

    def test_title_of_70_characters_is_a_fault(self):
        self.assertEqual(types(page(title="x" * 70)), ["Title"])

    def test_missing_and_long_description(self):
        self.assertEqual(types(page(description="")), ["Description"])
        self.assertEqual(types(page(description="x" * 161)), ["Description"])

    def test_headings(self):
        self.assertEqual(types(page(body="<p>x</p>")), ["H1"])
        self.assertEqual(types(page(body="<h1>a</h1><h1>b</h1>")), ["H1"])
        self.assertEqual(types(page(body="<h1>a</h1><h3>b</h3>")), ["Heading Order"])

    def test_footer_headings_are_ignored(self):
        body = "<h1>Drill</h1><footer><h5>Social</h5></footer>"
        self.assertEqual(types(page(body=body)), [])

    def test_image_without_alt(self):
        body = (
            '<h1>Drill</h1><img src="a.png"><img src="b.png" alt="B">'
            '<img src="c.png" alt="" role="presentation">'
        )
        self.assertEqual(check_page(page(body=body), ROUTE, LIMITS), [("Image Alt", "a.png")])

    def test_json_ld_that_does_not_parse(self):
        head = '<script type="application/ld+json">{</script>'
        self.assertEqual(types(page(head=head)), ["JSON-LD"])

    def test_nested_node_misses_a_property(self):
        node = {"@type": "WebPage", "offers": {"@type": "Offer", "url": "x", "sku": "y", "name": "z"}}
        self.assertEqual(types(page(head=graph(node))), ["Missing Property"])

    def test_variant_above_the_limit_is_no_fault(self):
        node = {"@type": "Product", "@id": "x#product", "sku": "A", "url": "x"}
        self.assertEqual(types(page(head=graph(node))), [])

    def test_canonical(self):
        self.assertEqual(types(page(canonical="/other")), ["Canonical"])
        self.assertEqual(types(page(canonical="/")), ["Canonical"])
        self.assertEqual(types(page(canonical="/"), is_home=True), [])

    def test_noindex(self):
        head = '<meta name="robots" content="noindex, follow">'
        self.assertEqual(types(page(head=head)), ["Noindex"])

    def test_last_breadcrumb_is_the_h1(self):
        crumbs = [
            {"@type": "ListItem", "position": 2, "name": "Other"},
            {"@type": "ListItem", "position": 1, "name": "Home"},
        ]
        node = {"@type": "BreadcrumbList", "itemListElement": crumbs}
        self.assertEqual(types(page(head=graph(node))), ["Breadcrumb"])


class AuditTestCase(FrappeTestCase):
    def setUp(self):
        frappe.db.delete("SEO Audit Fault")
        frappe.db.delete("SEO Audit Log")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def run_audit(self, routes, faults):
        links = [{"loc": frappe.utils.get_url("/") + route} for route in routes]
        # a commit would keep the deleted logs of the site
        with patch.object(audit, "get_links", return_value=links), patch.object(
            audit.frappe.db, "commit"
        ), patch.object(audit.SiteAudit, "check_route", side_effect=faults):
            audit.run_audit()


class TestRun(AuditTestCase):
    def test_each_run_replaces_the_logs(self):
        self.run_audit([ROUTE, OTHER], [[("Title", "a"), ("H1", "b")], []])
        self.run_audit([ROUTE], [[("Title", "c")]])
        self.assertEqual(frappe.get_all("SEO Audit Log", pluck="route"), [ROUTE])
        log = frappe.get_doc("SEO Audit Log", audit.get_log_name(ROUTE))
        self.assertEqual((log.fault_count, [row.detail for row in log.faults]), (1, ["c"]))
        self.assertEqual(frappe.db.count("SEO Audit Fault"), 1)

    def test_failed_page_is_a_fault(self):
        with patch.object(audit.render, "render", side_effect=ValueError("boom")), patch.object(
            audit.frappe, "log_error"
        ):
            faults = audit.SiteAudit().check_route(ROUTE)
        self.assertEqual(faults, [("Page Status", "ValueError: boom")])

    def test_check_route_renders_as_guest_and_restores_the_session(self):
        frappe.get_doc(
            {
                "doctype": "Web Page",
                "title": "_Test RIGPL Audit",
                "route": ROUTE,
                "published": 1,
                "content_type": "HTML",
                "main_section_html": '<img src="/files/_test_rigpl_audit.png">',
            }
        ).insert()
        clear_cache()
        user, flag = frappe.session.user, frappe.flags.get(context.PREVIEW_FLAG)
        faults = audit.SiteAudit().check_route(ROUTE)
        self.assertEqual((frappe.session.user, frappe.flags.get(context.PREVIEW_FLAG)), (user, flag))
        self.assertNotIn("Page Status", [fault_type for fault_type, _ in faults])

    def test_run_now_needs_write_permission(self):
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            audit.run_audit_now()


class TestCheckAgain(AuditTestCase):
    def setUp(self):
        super().setUp()
        self.run_audit([ROUTE], [[("Title", "a"), ("H1", "b")]])
        self.name = audit.get_log_name(ROUTE)

    def check_again(self, routes, faults):
        links = [{"loc": frappe.utils.get_url("/") + route} for route in routes]
        with patch.object(audit, "get_links", return_value=links), patch.object(
            audit.SiteAudit, "check_route", side_effect=faults
        ):
            return audit.check_again(self.name)

    def test_remaining_faults_replace_the_log(self):
        self.assertEqual(self.check_again([ROUTE], [[("H1", "b")]]), 1)
        log = frappe.get_doc("SEO Audit Log", self.name)
        self.assertEqual([row.fault_type for row in log.faults], ["H1"])

    def test_page_with_no_fault_loses_its_log(self):
        self.assertEqual(self.check_again([ROUTE], [[]]), 0)
        self.assertFalse(frappe.db.exists("SEO Audit Log", self.name))
        self.assertEqual(frappe.db.count("SEO Audit Fault"), 0)

    def test_route_that_left_the_sitemap_loses_its_log(self):
        self.assertEqual(self.check_again([], []), 0)
        self.assertFalse(frappe.db.exists("SEO Audit Log", self.name))

    def test_needs_write_permission(self):
        frappe.set_user("Guest")
        with self.assertRaises(frappe.PermissionError):
            audit.check_again(self.name)


class TestReport(AuditTestCase):
    def setUp(self):
        super().setUp()
        self.run_audit([ROUTE, OTHER], [[("Title", "x" * 70)], [("H1", "b")]])

    def test_report_lists_the_faults_by_type(self):
        with assert_max_queries(12, test_case=self):
            rows = seo_audit.execute()[1]
        self.assertEqual([(row["fault_type"], row["route"]) for row in rows], [("H1", OTHER), ("Title", ROUTE)])
        self.assertEqual(len(seo_audit.execute({"fault_type": "Title"})[1]), 1)

    def test_report_shows_only_the_permitted_logs(self):
        # db_insert, no hooks: `User.on_update` commits in tests
        raw("User", name=USER, email=USER, first_name="_Test RIGPL Audit", user_type="System User", enabled=1)
        raw("Has Role", parent=USER, parenttype="User", parentfield="roles", role="Website Manager")
        frappe.clear_cache(user=USER)
        frappe.get_doc(
            dict(
                doctype="User Permission",
                user=USER,
                allow="SEO Audit Log",
                for_value=audit.get_log_name(ROUTE),
                apply_to_all_doctypes=1,
            )
        ).insert(ignore_permissions=True)
        frappe.set_user(USER)
        self.assertEqual([row["route"] for row in seo_audit.execute()[1]], [ROUTE])
