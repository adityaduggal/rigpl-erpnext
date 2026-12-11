# Location photos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Photos attached to an Address as `photo_<address>_<N>.<ext>` feed `image` and `hasMap` of each LocalBusiness, and `image` of the Organization.

**Architecture:** `seo/locations.py` finds and validates the photo Files, in the style of the working-hours CSV. `make_location()` adds `photos` and `map_url`. `get_organization()` adds `photos` of the primary location. Schema templates read the new keys.

**Tech Stack:** Frappe v13, Python 3, `FrappeTestCase`.

**Spec:** `docs/superpowers/specs/2026-12-09-seo-location-photos-design.md`

## Global Constraints

- File name rule: `photo_<address name>_<N>.<ext>`, `<N>` integer 1 to 99, `<ext>` one of `jpg`, `jpeg`, `png`, `webp` in any letter case.
- Limit of 99 photos for each location, sorted by the integer `<N>`.
- A file in `/private/` is never output (`get_public_url` in `seo/organization.py`).
- No new DocType, no new field on SEO Settings or Address.
- Frappe adds a suffix before the extension when a file name exists (`working_hours_BGH-1a1b2c3.csv`). The match allows it.
- The tests run on the real bench site and the owner runs them, with `--skip-before-tests --skip-test-records` and `--module`. Do not run `bench migrate` or `run-tests`.
- No commit before the owner says "commit". The issue in `adityaduggal/rigpl-erpnext` comes first.

## Review Focus

- `photo_Dealer-Billing-11.jpg` must not be a photo of `Dealer-Billing-1`. Task 1 test.
- `_2` must sort before `_10`. Task 1 test.
- A Frappe suffix such as `photo_BGH-1_2a1b2c3.png` must give N=2. Task 1 test.
- A private file or an unknown extension must not reach the markup. Task 2 test.
- A primary location with no photo must keep the logo in the Organization `image`. Task 2 test.

---

### Task 1: Photo file name and upload check

**Files:**
- Modify: `rigpl_erpnext/website_rigpl/seo/locations.py`
- Modify: `rigpl_erpnext/hooks.py:185-189` (File hooks)
- Test: `rigpl_erpnext/tests/test_seo_seed.py` (class `TestLocations`, near `test_hours_file_name`)

**Interfaces:**
- Produces: `PHOTO_PREFIX = "photo_"`, `PHOTO_EXTENSIONS = ("jpg", "jpeg", "png", "webp")`, `PHOTO_LIMIT = 99`,
  `photo_number(file_name: str, address: str) -> Optional[int]` (the `<N>`, or `None` when the name is not a photo of that Address),
  `validate_photo_file(doc, method=None) -> None`.

- [ ] **Step 1: Write the failing tests** in `TestLocations`:
  `test_photo_file_name` asserts `photo_number("photo_BGH-1_2.jpg", "BGH-1") == 2`, `("photo_BGH-1_2a1b2c3.PNG", "BGH-1") == 2`, `("photo_BGH-1_10.webp", "BGH-1") == 10`, `("photo_BGH-1_1.jpg", "BGH") is None`, `("photo_BGH-11.jpg", "BGH-1") is None`, `("photo_BGH-1_0.jpg", "BGH-1") is None`, `("photo_BGH-1_100.jpg", "BGH-1") is None`, `("photo_BGH-1_1.gif", "BGH-1") is None`.
  `test_bad_photo_upload_is_refused` uses `frappe._dict(attached_to_doctype="Address", file_name=..., is_private=...)` as `test_bad_hours_file_stops_the_upload` does. It asserts `validate_photo_file` raises `frappe.ValidationError` for a private `photo_BGH-1_1.jpg`, for `photo_BGH-1_1.gif` and for `photo_BGH-1_0.jpg`, and does not raise for a public `photo_BGH-1_1.jpg` or for a file not named `photo_*`.

- [ ] **Step 2: Run the module** `bench --site dev-rb-v12 run-tests --app rigpl_erpnext --module rigpl_erpnext.tests.test_seo_seed --skip-before-tests --skip-test-records`. Expected: the two new tests FAIL with an AttributeError. The owner runs this.

- [ ] **Step 3: Implement `photo_number` in `locations.py`.** Match with one compiled regex on the lower-cased name: `^photo_<escaped lower address>_(\d{1,2})(?:[0-9a-f]{6})?\.(jpg|jpeg|png|webp)$`. Return the integer when it is 1 to 99, else `None`. The optional 6-hex group is the Frappe suffix, and regex backtracking gives `_1` + suffix `123456` the value 1.

- [ ] **Step 4: Implement `validate_photo_file(doc, method=None)`** like `validate_hours_file`. It returns when `doc.attached_to_doctype != "Address"` or the name does not start with `PHOTO_PREFIX`. Otherwise `frappe.throw(escape_html(message), title="Location photo", exc=frappe.ValidationError)` when the file is private, the extension is not allowed, or `<N>` (the text after the last `_`, before any suffix and the extension) is not 1 to 99. Use the address name `doc.attached_to_name` with `photo_number`.

- [ ] **Step 5: Register the hooks.** In `hooks.py` the three File entries each become a list: add `validate_photo_file` to `validate`. For `on_update` and `on_trash` add a new `clear_photo_cache(doc, method=None)` in `locations.py` that calls `clear_cache()` when `photo_number(doc.file_name, doc.attached_to_name)` is not `None` and `doc.attached_to_doctype == "Address"`.

- [ ] **Step 6: Re-run the module.** Expected: PASS. The owner runs this.

### Task 2: Photos and map link in the location data

**Files:**
- Modify: `rigpl_erpnext/website_rigpl/seo/locations.py`
- Modify: `rigpl_erpnext/website_rigpl/seo/organization.py`
- Test: `rigpl_erpnext/tests/test_seo_seed.py`

**Interfaces:**
- Consumes: `photo_number`, `PHOTO_LIMIT` (Task 1); `get_public_url` (`organization.py`).
- Produces: `get_photo_files(names: list) -> dict` mapping address name to a list of `File` public URLs, sorted by `<N>`, at most `PHOTO_LIMIT`; `make_location()` keys `photos: list` and `map_url: str`; `get_organization()` key `photos: list`.

- [ ] **Step 1: Write the failing tests.**
  `test_photos_sorted_by_number` creates public `File` rows attached to a test Address, named `_2` and `_10` and one `_1` of a different Address, and asserts `get_photo_files([address])[address]` lists `_2` before `_10` and has no other Address's file.
  `test_private_and_other_files_are_not_photos` asserts a private `photo_<address>_1.jpg` and a public `photo_<address>_1.gif` are not in the result.
  `test_map_url` asserts `make_location()["map_url"] == "https://www.google.com/maps?q=<lat>,<lng>"` for an Address with coordinates and `""` without them.
  `test_organization_photos_fall_back` asserts `get_organization()["photos"]` is the primary location's `photos`, and `[]` for a primary location with no photo, with `logo` unchanged.

- [ ] **Step 2: Run the module.** Expected: the four new tests FAIL. The owner runs this.

- [ ] **Step 3: Implement `get_photo_files(names)`** in `locations.py`: one `frappe.get_all("File")` with `attached_to_doctype="Address"`, `attached_to_name` in `names`, `file_name` like `photo\_%`, `is_private=0`, fields `file_name`, `file_url`, `attached_to_name`. Keep a row when `photo_number` is not `None`, sort each Address's rows by the integer, map `file_url` with `get_public_url`, cut at `PHOTO_LIMIT`.

- [ ] **Step 4: Change `get_locations()` and `make_location()`.** `get_locations()` calls `get_photo_files(names)` once and passes the Address's list to `make_location(name, file_name, holidays, photos)`. `make_location` adds `photos` and `map_url`, the Google Maps URL `https://www.google.com/maps?q={latitude},{longitude}` when both coordinates are set, else `""`.

- [ ] **Step 5: Change `get_organization()`** to add `"photos"`: `get_locations()[0]["photos"]` when a location exists, else `[]`. The primary location is first (`get_location_names` orders by `is_primary_address desc`). Avoid a second set of queries: if `get_locations` is already cached in the request context, reuse it, else call `get_photo_files` for the first name only.

- [ ] **Step 6: Re-run the module.** Expected: PASS, and the existing `get_organization` tests in the module still pass. The owner runs this.

### Task 3: Templates, help text and rollout

**Files:**
- Modify: `rigpl_erpnext/website_rigpl/website_data/seo/records.py:217-232` (Local Business) and `:221-` (Company)
- Modify: `rigpl_erpnext/website_rigpl/doctype/seo_settings/seo_settings.json:80-84` (`addresses` description)
- Test: `rigpl_erpnext/tests/test_seo_seed.py` (or `test_seo_schema.py`, where the LocalBusiness output is tested)

**Interfaces:**
- Consumes: `row.photos`, `row.map_url`, `site.organization.photos` (Task 2).

- [ ] **Step 1: Write the failing test.** Build the graph for a contact page with one location that has two photo URLs and coordinates. Assert the `LocalBusiness` node has `image == [url1, url2]` and `hasMap` equal to the map URL. Assert the Organization node `image` is the primary location's photos, and equals the logo when there are none.

- [ ] **Step 2: Run the module.** Expected: FAIL. The owner runs this.

- [ ] **Step 3: Edit `records.py`.** Local Business: `expression("image", "row.photos or site.organization.logo")` and `expression("hasMap", "row.map_url")`. Company: `expression("image", "site.organization.photos or site.organization.logo")`.

- [ ] **Step 4: Edit the `addresses` description** in `seo_settings.json` to add: `Photos: attach public images to the Address, named photo_<address name>_<N>.jpg (N 1 to 99; jpg, jpeg, png or webp). Example: photo_Rohit-Billing_1.jpg. In a Schema Template read them as row.photos (a location) or site.organization.photos (the primary location), as in website_data/seo/records.py.`

- [ ] **Step 5: Re-run the module.** Expected: PASS. The owner runs this.

- [ ] **Step 6: Rollout note for the owner.** `importer.insert_missing` adds only missing templates and never changes an existing one, so a site that has the templates keeps the old `image`. On `rigb.rigpl.com` edit the two templates in the desk: "Local Business" gets `image` = `row.photos or site.organization.logo` and a new `hasMap` = `row.map_url`; "Company" gets `image` = `site.organization.photos or site.organization.logo`. Then run `bench --site rigb.rigpl.com clear-cache` and `clear-website-cache`.

- [ ] **Step 7: Commit** only after the owner says "commit": issue first, then one commit per the commit-and-deploy flow.
