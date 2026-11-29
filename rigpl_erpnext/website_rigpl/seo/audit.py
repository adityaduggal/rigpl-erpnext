"""
The SEO audit (#276). It renders each route of the sitemap as a Guest, checks the page and
keeps one SEO Audit Log for each route that has a fault. Each run replaces the logs.
"""
from __future__ import annotations

import hashlib
from typing import List

import frappe
from frappe.utils import get_url, now
from frappe.website import render
from rohit_common.utils.background_doc_processing import enqueue_once

from ...utils.batch_write_utils import bulk_insert_rows
from ...utils.item_attribute_utils import chunks
from .context import as_guest
from .meta import get_limit
from .page_check import check_page
from .sitemap import SitemapLinks, get_links, get_route

LOG = "SEO Audit Log"
FAULT = "SEO Audit Fault"
RUN = "rigpl_erpnext.website_rigpl.seo.audit.run_audit"
TIMEOUT = 4 * 60 * 60
BATCH_SIZE = 100
STANDARD_FIELDS = ("name", "creation", "modified", "owner", "modified_by")
LOG_FIELDS = STANDARD_FIELDS + (
    "route",
    "reference_doctype",
    "reference_name",
    "checked_on",
    "fault_count",
)
FAULT_FIELDS = STANDARD_FIELDS + ("parent", "parenttype", "parentfield", "idx", "fault_type", "detail")


def enqueue_audit() -> bool:
    """The weekly cron. False if the audit is queued or running already."""
    return enqueue_once(RUN, queue="long", timeout=TIMEOUT)


@frappe.whitelist()
def run_audit_now() -> bool:
    check_permission()
    return enqueue_audit()


@frappe.whitelist()
def check_again(log: str) -> int:
    """Audits the page of one log now. The number of faults: with 0, the log is deleted."""
    check_permission()
    if not frappe.db.exists(LOG, log):
        frappe.throw("The SEO Audit Log does not exist", frappe.DoesNotExistError)
    return SiteAudit().check_log(log, frappe.db.get_value(LOG, log, "route") or "")


def check_permission() -> None:
    if not frappe.has_permission("SEO Settings", "write"):
        frappe.throw("No permission to write SEO Settings", frappe.PermissionError)


def run_audit() -> None:
    SiteAudit().run()


def get_log_name(route: str) -> str:
    return hashlib.sha1(route.encode()).hexdigest()[:20]


class SiteAudit:
    def __init__(self):
        self.routes = list(dict.fromkeys(get_route(link["loc"]) for link in get_links()))
        self.documents = get_documents()
        self.limits = {field: get_limit(field) for field in ("title", "description")}
        self.home = frappe.db.get_single_value("Website Settings", "home_page")

    def run(self) -> None:
        for batch in chunks(self.routes, BATCH_SIZE):
            write_logs([self.make_log(route) for route in batch])
            frappe.db.commit()
            # the documents of thousands of pages must not stay in memory
            frappe.local.document_cache.clear()
            frappe.clear_messages()
        delete_other_logs([get_log_name(route) for route in self.routes])
        frappe.db.commit()

    def check_log(self, name: str, route: str) -> int:
        # as a full run, a route that the sitemap does not list has no log
        if route not in self.routes:
            delete_logs([name])
            return 0
        log = self.make_log(route)
        write_logs([log])
        return len(log["faults"])

    def make_log(self, route: str) -> dict:
        document = self.documents.get(route) or {}
        return {
            "name": get_log_name(route),
            "route": route,
            "reference_doctype": document.get("doctype"),
            "reference_name": document.get("name"),
            "faults": self.check_route(route),
        }

    def check_route(self, route: str) -> list:
        """A page that fails gives a fault, and the audit goes on."""
        try:
            with as_guest(route):
                response = render.render(route)
                status, html = response.status_code, response.get_data(as_text=True)
            if status != 200:
                return [("Page Status", "The page gives status {}".format(status))]
            return check_page(html, route, self.limits, is_home=route in ("", self.home))
        except Exception as e:
            frappe.log_error(frappe.get_traceback(), "SEO audit failed: {}".format(route)[:140])
            return [("Page Status", "{}: {}".format(type(e).__name__, e))]


def get_documents() -> dict:
    """{route: {"doctype", "name"}} of the routes that come from a document."""
    source = SitemapLinks([])
    groups = {group.route: {"doctype": "Item Group", "name": group.name} for group in source.get_groups()}
    return dict(source.documents, **groups)


def write_logs(logs: List[dict]) -> None:
    """Replaces the logs of these routes. A route with no fault keeps no log."""
    delete_logs([log["name"] for log in logs])
    timestamp, user = now(), frappe.session.user
    standard = (timestamp, timestamp, user, user)
    rows, fault_rows = [], []
    for log in (log for log in logs if log["faults"]):
        values = (log["route"], log["reference_doctype"], log["reference_name"], timestamp)
        rows.append((log["name"],) + standard + values + (len(log["faults"]),))
        for idx, (fault_type, detail) in enumerate(log["faults"], 1):
            row = (frappe.generate_hash(length=12),) + standard
            fault_rows.append(row + (log["name"], LOG, "faults", idx, fault_type, detail))
    bulk_insert_rows(LOG, LOG_FIELDS, rows)
    bulk_insert_rows(FAULT, FAULT_FIELDS, fault_rows)


def delete_other_logs(names: list) -> None:
    """The logs of routes that the sitemap does not list now."""
    delete_logs(list(set(frappe.get_all(LOG, pluck="name")) - set(names)))


def delete_logs(names: list) -> None:
    for chunk in chunks(names):
        frappe.db.delete(FAULT, {"parent": ["in", chunk]})
        frappe.db.delete(LOG, {"name": ["in", chunk]})
