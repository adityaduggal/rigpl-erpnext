"""
The links of `/sitemap.xml` (#273). They start from the links of Frappe's sitemap page. This
module adds the category pages, sets the date of the static pages and removes noindex routes.
Compare `rigpl_erpnext/www/sitemap.*` with Frappe's `www/sitemap.*` at each upgrade.
"""
from __future__ import annotations

from typing import Optional
from urllib.parse import quote, unquote

import frappe
from frappe.utils import get_datetime, get_url
from frappe.www import sitemap as core_sitemap

from .. import item_page
from .builder import log_errors
from .meta import PageMeta, find_rule

NOINDEX = {"noindex", "none"}
# a static page shows the data of this Single DocType
SINGLE_PAGES = {"about": "About Us Settings", "contact-us": "Contact Us Settings"}
# /contact redirects to /contact-us (#351)
REDIRECTED = {"contact"}


def get_links() -> list:
    """A failure is logged and gives the links of Frappe's sitemap."""
    links = core_sitemap.get_context(frappe._dict())["links"]
    try:
        return SitemapLinks(links).build()
    except Exception:
        item_page.log_seo_failure(frappe._dict(path="sitemap.xml"))
        return links


def get_route(loc: str) -> str:
    """The route of the address of a sitemap link."""
    return unquote(loc[len(get_url("/")) :])


def as_date(value) -> Optional[str]:
    return get_datetime(value).strftime("%Y-%m-%d") if value else None


class SitemapLinks:
    def __init__(self, core_links: list):
        self.core_links = core_links
        self.errors: list = []
        # route: document, only for the routes that come from a DocType
        self.documents = dict(core_sitemap.get_public_pages_from_doctypes())

    def build(self) -> list:
        groups = self.get_groups()
        static_dates = self.get_static_dates(groups)
        links = {}
        for link in self.core_links:
            route = get_route(link["loc"])
            if route in REDIRECTED:
                continue
            date = link["lastmod"] if route in self.documents else static_dates.get(route)
            links[route] = {"loc": link["loc"], "lastmod": date}
        # a Web Form is not in Frappe's sitemap
        links["contact-us"] = {"loc": get_url("contact-us"), "lastmod": static_dates.get("contact-us")}
        for group in groups:
            self.documents[group.route] = {"doctype": "Item Group", "name": group.name}
            loc = get_url(quote(group.route))
            links[group.route] = {"loc": loc, "lastmod": as_date(group.modified)}
        indexed = self.remove_noindex(links)
        log_errors(self.errors, "sitemap.xml")
        return indexed

    def get_groups(self) -> list:
        filters = {"show_in_website": 1, "route": ["is", "set"]}
        return frappe.get_all("Item Group", filters=filters, fields=["name", "route", "modified"])

    def get_static_dates(self, groups: list) -> dict:
        """A static page that is not here has no date."""
        dates = {
            route: frappe.db.get_singles_dict(doctype).get("modified")
            for route, doctype in SINGLE_PAGES.items()
        }
        newest = frappe.db.sql("select max(modified) from `tabWebsite Item` where published = 1")
        dates["all-products"] = newest[0][0]
        dates["shop-by-category"] = max((group.modified for group in groups), default=None)
        return {route: as_date(value) for route, value in dates.items()}

    def remove_noindex(self, links: dict) -> list:
        route_robots = self.get_route_robots()
        home = frappe.db.get_single_value("Website Settings", "home_page")
        indexed = []
        for route, link in links.items():
            # as in `meta.PageMeta`, a Website Route Meta row wins over the SEO Rule
            robots = route_robots.get(route or home)
            if robots is None:
                robots = self.get_rule_robots(route)
            if not NOINDEX & {word.strip().lower() for word in robots.split(",")}:
                indexed.append(link)
        return indexed

    def get_route_robots(self) -> dict:
        filters = {"parenttype": "Website Route Meta", "key": "robots"}
        rows = frappe.get_all(
            "Website Meta Tag", filters=filters, fields=["parent", "value"], order_by="idx"
        )
        return {row.parent: row.value or "" for row in rows}

    def get_rule_robots(self, route: str) -> str:
        document = self.documents.get(route)
        rule = find_rule(document and document["doctype"], route)
        source = rule.robots_template if rule else None
        if not source or "{" not in source:
            return source or ""
        # only a Jinja template reads the document, so only it costs queries for each route
        context = frappe._dict(path=route, route=route)
        if document:
            context.doc = frappe.get_doc(document["doctype"], document["name"])
            context.title = context.doc.get_title()
        return PageMeta(context, rule, self.errors).rendered(rule, "robots")
