# Location photos for LocalBusiness and Organization

Date: 2026-12-09. Status: approved by the owner, not yet planned or built.

## Intent

The Google Rich Results Test warns "Missing field 'image' (optional)" on the Organization node. Today `Company` uses `site.organization.logo` for `image`. A store photo is a better value for a local business. The owner wants to change the photos over time without a code change. Later, the dealers of the company (many cities, some cities with more than one dealer) must show on a "Where to buy" page, each with photos and a Google location.

## Goals

- Photos of a location are files attached to its Address, so the owner can add, replace or remove a photo in the desk.
- Each `LocalBusiness` location gets an `image` list and a `hasMap` link.
- The Organization `image` is the photo list of the primary location. When the primary location has no photo, the logo stays as the fallback.
- Dealers reuse the same code later, because the dealer addresses are already in the Address table.

## Non-goals

- A "Where to buy" page and the dealer markup. These get their own design.
- A new DocType, or a new field on SEO Settings or Address.
- Custom alt text or captions for each photo.

## Anti-goals

- A bad file name must not fail silently. An upload that breaks the rule is refused.
- A private file must not reach the markup.
- A dealer must not be marked as a branch of the company.

## Constraints

- Frappe and ERPNext v13. The code is in `rigpl_erpnext/website_rigpl/seo/`.
- The builder already outputs list values and skips empty ones, so it does not change.
- Frappe adds a suffix before the extension when a file name already exists. The match must allow it, as `is_hours_file` does for the hours CSV.

## Approaches considered

1. **Photos as files attached to the Address (chosen).** No new field or DocType. Several photos are natural. It follows the existing `working_hours_<address>*.csv` pattern. Weakness: the file name is the only data, so there is no custom alt text and no per-photo switch.
2. **A photos table in SEO Settings now, and an `SEO Dealer` DocType later.** Each photo has alt text and an enabled tick, and a typo is caught by the form. It adds a DocType and duplicates dealer data that already lives in Address. The owner did not choose it.
3. **Photo fields on Address as custom fields.** One mechanism for all locations, but it changes a core DocType.

The owner chose approach 1 because dealer addresses are in the Address table already.

## Design

### File name rule

`photo_<address name>_<N>.<ext>`

- `<N>` is an integer from 1 to 99. It is the text after the last `_` and before the extension (or before the Frappe suffix).
- The `_` separator is necessary. Address names can end in a number, so `photo_Dealer-Billing-11.jpg` would be ambiguous.
- `<ext>` is one of `jpg`, `jpeg`, `png`, `webp`, in any letter case.
- The File must be attached to the Address and must be public. A file in `/private/` is ignored in the markup.

### Data

- `make_location()` in `seo/locations.py` adds `photos`: a list of absolute public URLs, sorted by the integer `<N>`, with a limit of 99.
- A new `get_photo_files(names)` reads the `File` rows of all location Addresses in one query, like `get_hours_files`. A new `is_photo_file(file_name, address)` matches the name, allows the Frappe suffix, and returns `<N>`.
- `get_organization()` in `seo/organization.py` adds `photos`: the `photos` of the primary location, or an empty list.
- `site.organization.logo` stays.

### Schema templates

In `website_data/seo/records.py`:

- `LocalBusiness` gets `expression("image", "row.photos")` and `expression("hasMap", ...)`. `hasMap` is a Google Maps URL built from `row.latitude` and `row.longitude`, with a condition for both values.
- `Company` (Organization) changes `image` to `site.organization.photos or site.organization.logo`.
- The SEO Settings description of Company Addresses states the file name rule with one example line.

### Checks on upload and change

- A `File` validate hook, in the style of `validate_hours_file`, refuses a file named `photo_*` attached to an Address if the file is private, is not an allowed image type, or has `<N>` outside 1 to 99.
- A File `on_update` and `on_trash` hook clears the website cache, in the style of `clear_hours_cache`.
- `hooks.py` registers both hooks.

## Left to the builder

- The exact `hasMap` URL form.
- The names of the helper functions, and the test layout, which follow `tests/test_seo_*.py`.
- Whether the validate hook shares code with `validate_hours_file`.

## Test notes

Tests run on the real bench site and are run by the owner, not by the builder.

- Sort order: `_2` before `_10`.
- Names that look alike: `Dealer-Billing` and `Dealer-Billing-1` each get only their own photos.
- A private file, an unknown extension and `_0` or `_100` are refused.
- The Organization falls back to the logo when the primary location has no photo.

## Open items

None that need the owner. A later design covers the dealer page and its markup.
