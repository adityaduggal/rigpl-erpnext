"""
The SEO faults of one rendered page (#276, design §5.4). It reads only the HTML and the
arguments.
"""
from __future__ import annotations

import json
from typing import Iterator, List, Optional, Tuple
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

from . import required

FAULT_TYPES = (
    "Page Status",
    "Title",
    "Description",
    "H1",
    "Heading Order",
    "Image Alt",
    "JSON-LD",
    "Missing Property",
    "Canonical",
    "Noindex",
    "Breadcrumb",
)
HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]
# a variant above the variant limit has only these keys
REFERENCE_KEYS = {"@type", "@id", "sku", "url"}

Fault = Tuple[str, str]


def check_page(html: str, route: str, limits: dict, is_home: bool = False) -> List[Fault]:
    """`limits` has the longest `title` and `description`. A fault is (type, detail)."""
    return PageCheck(html, route, limits, is_home).faults()


class PageCheck:
    def __init__(self, html: str, route: str, limits: dict, is_home: bool):
        self.soup = BeautifulSoup(html, "lxml")
        self.route = route
        self.limits = limits
        self.is_home = is_home
        self.graph_errors: List[Fault] = []
        self.nodes = list(self.read_nodes())

    def faults(self) -> List[Fault]:
        checks = (
            self.check_texts,
            self.check_headings,
            self.check_images,
            self.check_properties,
            self.check_canonical,
            self.check_robots,
            self.check_breadcrumb,
        )
        found = [fault for check in checks for fault in check()]
        # the same fault of two nodes or two images is one row
        return list(dict.fromkeys(self.graph_errors + found))

    def check_texts(self) -> Iterator[Fault]:
        title = self.soup.title.get_text() if self.soup.title else ""
        for fault_type, text in (("Title", title), ("Description", self.meta("description"))):
            text = " ".join(text.split())
            limit = self.limits[fault_type.lower()]
            if not text:
                yield fault_type, "Missing"
            elif len(text) > limit:
                yield fault_type, "{} characters, the limit is {}: {}".format(len(text), limit, text)

    def check_headings(self) -> Iterator[Fault]:
        # the headings of the Frappe footer are not part of the content, and we do not change it
        headings = [tag for tag in self.soup.find_all(HEADINGS) if not tag.find_parent("footer")]
        count = sum(heading.name == "h1" for heading in headings)
        if count != 1:
            yield "H1", "The page has {} H1 headings".format(count)
        previous = 0
        for heading in headings:
            level = int(heading.name[1])
            if previous and level > previous + 1:
                yield "Heading Order", "H{} comes after H{}: {}".format(level, previous, text_of(heading))
            previous = level

    def check_images(self) -> Iterator[Fault]:
        for image in self.soup.find_all("img"):
            decoration = image.get("aria-hidden") == "true" or image.get("role") in ("presentation", "none")
            if not decoration and not (image.get("alt") or "").strip():
                yield "Image Alt", image.get("src") or image.get("data-src") or "An image with no address"

    def check_properties(self) -> Iterator[Fault]:
        for node in self.nodes:
            if set(node) <= REFERENCE_KEYS:
                continue
            types = node["@type"] if isinstance(node["@type"], list) else [node["@type"]]
            for schema_type in types:
                missing = required.missing(required.required_groups(schema_type, False), node)
                if missing:
                    name = node.get("@id") or node.get("name") or ""
                    detail = "{} {} has no {}".format(schema_type, name, ", ".join(missing))
                    yield "Missing Property", " ".join(detail.split())

    def check_canonical(self) -> Iterator[Fault]:
        link = self.soup.find("link", rel="canonical")
        href = link.get("href") if link else ""
        if not href:
            yield "Canonical", "Missing"
            return
        path = unquote(urlsplit(href).path).strip("/")
        if path != self.route and not (self.is_home and not path):
            yield "Canonical", "{} is not the route".format(href)

    def check_robots(self) -> Iterator[Fault]:
        robots = self.meta("robots").lower()
        if "noindex" in robots or robots.strip() == "none":
            yield "Noindex", "The page is in the sitemap and has robots: {}".format(robots)

    def check_breadcrumb(self) -> Iterator[Fault]:
        headings = self.soup.find_all("h1")
        crumb = self.last_crumb()
        if len(headings) == 1 and crumb is not None and crumb != text_of(headings[0]):
            yield "Breadcrumb", "The last breadcrumb is {}, the H1 is {}".format(crumb, text_of(headings[0]))

    def last_crumb(self) -> Optional[str]:
        for node in self.nodes:
            if node["@type"] != "BreadcrumbList":
                continue
            items = node.get("itemListElement") or []
            items = items if isinstance(items, list) else [items]
            if items:
                last = max(items, key=lambda item: item.get("position") or 0)
                return " ".join(str(last.get("name") or "").split())
        return None

    def meta(self, name: str) -> str:
        tag = self.soup.find("meta", attrs={"name": name})
        return (tag.get("content") or "") if tag else ""

    def read_nodes(self) -> Iterator[dict]:
        """Each object of the JSON-LD that has a type, also a nested one."""
        for script in self.soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
            except ValueError as e:
                self.graph_errors.append(("JSON-LD", "It does not parse: {}".format(e)))
                continue
            yield from typed_objects(data)


def typed_objects(value) -> Iterator[dict]:
    if isinstance(value, dict):
        if "@type" in value:
            yield value
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from typed_objects(item)


def text_of(tag) -> str:
    return " ".join(tag.get_text().split())
