"""
The photos of a location. A photo is a public image File of the Address, named
`photo_<address name>_<N>.<ext>`: N is 1 to 99, and the photos show in the order of N.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

import frappe
from frappe.utils import escape_html
from frappe.website.render import clear_cache

from .organization import get_public_url

PHOTO_PREFIX = "photo_"
PHOTO_EXTENSIONS = ("jpg", "jpeg", "png", "webp")
PHOTO_LIMIT = 99
NAME_RULE = (
    "Name the file photo_<address name>_<N>.jpg: N is 1 to 99, "
    "and the type is jpg, jpeg, png or webp"
)


def photo_number(file_name: str, address: str) -> Optional[int]:
    """The N of a photo file of the Address, or None. Frappe can add 6 hex characters before
    the extension to a file name that exists."""
    pattern = r"^{}{}_(\d{{1,2}})(?:[0-9a-f]{{6}})?\.({})$".format(
        PHOTO_PREFIX, re.escape((address or "").lower()), "|".join(PHOTO_EXTENSIONS)
    )
    match = re.match(pattern, (file_name or "").lower())
    number = int(match.group(1)) if match else 0
    return number if 1 <= number <= PHOTO_LIMIT else None


def get_photo_files(names: List[str]) -> Dict[str, List[str]]:
    """{address name: public photo URLs in the order of N} of the Addresses, in one query."""
    if not names:
        return {}
    filters = {
        "attached_to_doctype": "Address",
        "attached_to_name": ["in", names],
        "is_private": 0,
        # `_` is a wildcard here: `photo_number` checks the whole name
        "file_name": ["like", PHOTO_PREFIX + "%"],
    }
    rows = frappe.get_all("File", filters=filters, fields=["file_name", "file_url", "attached_to_name"])
    found = {}
    for row in rows:
        number = photo_number(row.file_name, row.attached_to_name)
        if number is not None:
            found.setdefault(row.attached_to_name, []).append((number, row.file_name, row.file_url))
    photos = {}
    for name, items in found.items():
        urls = [get_public_url(url) for _, _, url in sorted(items)]
        photos[name] = [url for url in urls if url][:PHOTO_LIMIT]
    return photos


def validate_photo_file(doc, method=None) -> None:
    """File validate. Stops an upload of a photo that the markup would not use."""
    name = doc.file_name or ""
    if doc.attached_to_doctype != "Address" or not name.lower().startswith(PHOTO_PREFIX):
        return
    if doc.is_private:
        message = "A location photo must be a public file"
    elif doc.attached_to_name and photo_number(name, doc.attached_to_name) is None:
        message = NAME_RULE
    else:
        return
    frappe.throw(escape_html(message), title="Location photo", exc=frappe.ValidationError)


def clear_photo_cache(doc, method=None) -> None:
    """File on_update and on_trash: the pages show the new photos at once."""
    if doc.attached_to_doctype == "Address" and photo_number(doc.file_name, doc.attached_to_name):
        clear_cache()
