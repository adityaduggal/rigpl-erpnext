[Docs index](../index.md) <!-- docs-index -->

# Website (website_rigpl)

The Frappe v13 website for rigpl.com. It extends ERPNext Website Item through the `update_website_context` hook, with no separate product DocTypes. Data comes from Website Item (published, variant_of).

- `catalog.py`, `product_listing.py`, `item_page.py`, `product_info.py`, `cart.py`: catalog and pages.
- `routes.py`, `route_sync.py`, `legacy_routes.py`: URL rules (max 75 chars, shared routes).
- `contact_lead.py`: the contact form on `/contact-us` (#351). It overrides the Web Form `accept` for `contact-us` only and makes the Lead. `/contact` redirects to it (`website_redirects` in `hooks.py`). The Turnstile keys are in RIGPL Settings > Website Settings. A mandatory Lead field needs a form field or a value in `WEB_LEAD_DEFAULTS`; `tests/test_lead.py` checks it.
- `item_sync.py`, `sales_rank.py`, `website_data/`: sync from Item, the ranking cron, the v12 data import.
- `import_website_once` runs the v12 import from `after_migrate`, because patches run before the Web Templates sync. A Patch Log row stops it from running again. It reads the seed files only one time, so a new CSS section for existing sites needs its own patch (see `add_v12_rules_to_website_theme`).
- Table styles live in the Website Theme `rigpl-v12` Custom SCSS, not in app SCSS. It compiles with Node 14 only. Table style changes go in the one patch `update_table_styles_in_website_theme`.

`website_rigpl/README.md` is large (33k). Open only the section you need:
§1 v12 changes · §2 web templates · §3 v12 import · §4 theme · §5 v13 vs v12 · §6 template pages · §7 open items.

Issues: epic #93 (label `website`). SEO, GEO and JSON-LD are built in Frappe, from the database (decision of 2026-11-28, WordPress retired). Design: `docs/superpowers/specs/2026-11-28-website-seo-schema-design.md`. Do not override or copy a core template. Exception: `www/about.html` and `templates/generators/rigpl_blog_post.html` extend core and copy nothing. They add alt text to photos of people.
