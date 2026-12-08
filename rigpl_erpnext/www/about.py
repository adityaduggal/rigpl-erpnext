"""
Core's /about, with an alt text on the team photos. Frappe writes none, also in v16 (checked
2026-12-08). Delete this file and `about.html` when it does.
"""
from functools import partial

from frappe.www import about

from rigpl_erpnext.website_rigpl.seo.images import fill_team_photos

sitemap = about.sitemap


def get_context(context):
    about.get_context(context)
    context.fill_photos = partial(fill_team_photos, context.doc)
