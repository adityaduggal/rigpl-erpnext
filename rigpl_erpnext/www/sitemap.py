"""
`/sitemap.xml` (#273). This page replaces Frappe's `www/sitemap`, because the later app wins.
"""
from rigpl_erpnext.website_rigpl.seo.sitemap import get_links

no_cache = 1
base_template_path = "templates/www/sitemap.xml"


def get_context(context):
    return {"links": get_links()}
