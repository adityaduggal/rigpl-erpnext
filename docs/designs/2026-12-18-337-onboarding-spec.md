[Docs index](../index.md) <!-- docs-index -->

# Spec: scrap voucher exclusion (#337) and Scrap Setup onboarding (#348)

Date: 2026-12-18. Repo: rigpl_erpnext, branch from `version-13` as `feat/348-scrap-setup-onboarding` (or one branch per part, see Open decisions).
Final home: `docs/designs/2026-12-18-337-onboarding-spec.md`, after the user agrees.

> **For agentic workers:** use superpowers:subagent-driven-development (one fresh subagent per task) or superpowers:executing-plans. Each task: write the failing test, then the code. Steps use `- [ ]`. Read `.claude/skills/rigpl-erpnext/SKILL.md` first. Never run bench migrate or run-tests; give the user the commands at the end of this file.

## Goal

A. Scrap Mass Balance stops counting 14,000 kg of HSS sludge that was received as Carbide Solid Scrap in STE202104742.
B. The System Manager gets a "Scrap Setup" onboarding on the Manufacturing RIGPL workspace (steps S1-S4, S6, S7), and a "Setup Readiness" report that counts the data gaps of each step.

## Out of scope

S5 (see Open decisions), S8, S9, Margin Setup, the Costing RIGPL workspace, a patch for `enable_onboarding`, cancelling old vouchers.

## Facts checked (dev-rigpl-v12 and v13 source)

- SLE rows on 2020-09-30: STE202104742 (Material Receipt) +14000 Carbide Solid Scrap; STE202104743 (Repack) -14000 Carbide Solid Scrap and +14000 HSS Grinding Dust Scrap. `get_scrap()` counts only `actual_qty > 0` and skips only purpose Material Transfer, so today it counts both +14000 rows.
- No Module Onboarding or Onboarding Step fixture exists in the app. The workspace JSON has no `onboarding` key. System Settings `enable_onboarding` = 0 on dev.
- Sync (`frappe/model/sync.py` `get_doc_files`): for each app module folder it imports `<module>/onboarding_step/<folder>/<folder>.json` and `<module>/module_onboarding/<folder>/<folder>.json`, after `workspace`. No `__init__.py` is needed (ERPNext folders have none). Import sets `ignore_links`, so the workspace can link the onboarding before it exists.
- A file imports only when its `modified` is newer than the DB row. Re-import deletes and re-inserts the doc, so a changed step file resets `is_complete` of that step. Bump `modified` on every fixture change.
- Onboarding Step: `autoname` Prompt (name is global; ERPNext has steps such as "Warehouse", so prefix ours). `before_export` resets `is_complete`/`is_skipped`. Module Onboarding requires `title`, `subtitle`, `module`, `success_message`, `documentation_url`, `steps`, `allow_roles`; System Manager is always allowed.
- Workspace `onboarding` (Link to Module Onboarding): `desk/desktop.py get_onboarding_doc` shows it only when `enable_onboarding` = 1, the onboarding is not complete, and the user has an allowed role. When every step is complete or skipped, `is_complete` is set and the widget is gone for good.
- Actions (`public/js/frappe/widgets/onboarding_widget.js`):
  - View Report: needs `reference_report` and `report_description`. It routes to the report without filters and marks the step complete when the dialog closes.
  - Go to Page: needs `path`. It marks the step complete on click and calls `frappe.set_route(path)`. In the v13 router, `query-report/Setup Readiness?step=S1` sets `frappe.route_options = {step: "S1"}` (`router.js set_route_options_from_url`), and `query_report.js set_route_filters` applies it. Verify in a browser once (task B6).
  - Create Entry / Update Settings: need `reference_document`; not used here.
- List links with filters: `/app/item?name=["in",[...]]` fails with many names (nginx 414 Request-URI Too Large at 189 items). Set `frappe.route_options = {name: ["in", names]}` and call `frappe.set_route("List", doctype, "List")`: `route_options` stays in memory and `list_view.js parse_filters_from_route_options` applies it.
- Field names: scrap group `SCRAP_ITEM_GROUP = "Scrap"` (`manufacturing_rigpl/doctype/bom_template_rigpl/bom_template_rigpl.py`); dev has the group and 6 items, all Kg. Net weight formula `Item.rig_net_weight_formula` and `Item.weight_uom` on the template; Calculated Weight `Item.rig_calculated_weight`; **Actual Weight is the standard `Item.weight_per_unit`** (no custom field). UOM category `UOM.rig_uom_category`; conversions in `UOM Conversion Factor` (`category`, `from_uom`, `to_uom`, `value`); `uom_utils.get_factors_to("Kg")` returns every UOM with a chain to Kg. **No weight tolerance field exists anywhere.** Scrap item per operation: `BOM Operation.scrap_item` on `BOM Template RIGPL.operations` (active = `disabled` 0).
- Dev numbers: 203 enabled templates with enabled variants, 14 with a formula; 0 variants with `weight_per_unit` > 0; 2 of about 1,090 scrap-making operation rows have a scrap item; Gram has no `rig_uom_category` (it gets Mass from its rows).

## Design

### A. Excluded scrap receipts

In `rigpl_erpnext/manufacturing_rigpl/report/scrap_mass_balance/scrap_mass_balance.py`:

```python
# Receipts that were not scrap of their item (#334). STE202104742 received 14,000 kg of HSS sludge as
# Carbide Solid Scrap; its repack STE202104743 into HSS Grinding Dust Scrap stays counted. #339 reuses it.
EXCLUDED_SCRAP_RECEIPTS = (("STE202104742", "Carbide Solid Scrap"),)
```

In `get_scrap()`, build the `received` query in a variable and add one condition per pair before `.groupby`:

```python
for voucher_no, item_code in EXCLUDED_SCRAP_RECEIPTS:
	query = query.where(~((sle.voucher_no == voucher_no) & (sle.item_code == item_code)))
```

Add one row to the `managers` list of `get_explainer()`:
`("Excluded receipts", "STE202104742 received 14,000 kg of HSS sludge as Carbide Solid Scrap on 2020-09-30. It is not counted. Its repack STE202104743 counts as HSS Grinding Dust Scrap.")`

### B1. Setup Readiness report

Script report `Setup Readiness`, module Manufacturing-RIGPL, `ref_doctype` Item, role System Manager only, `disable_prepared_report` 1. One filter `step` (Select: blank, S1, S2, S3, S4, S6, S7).

Columns: Step (Data 50), Setup (Data 220), Check (Data 300), Gaps (Int 70), Total (Int 70), Status (Data 80), Rows with Gaps (HTML 160).
Status: `OK` when gaps = 0 and total > 0, `Gaps` when gaps > 0, `Not Set` when total = 0.
Rows with Gaps: `<a href="#" class="rigpl-gap-link" data-doctype="{doctype}" data-names="{JSON list, HTML-escaped}">Open {n}</a>`, or empty when there is no gap. The link holds all names. A delegated click handler in `setup_readiness.js` opens the filtered list. S7 has a plain report URL.

Each check is a fetch function (reads with `frappe.get_list`, or `frappe.get_all` only on names that `get_list` returned) plus a pure function that the tests call with plain rows. All reads are grouped; no read per row.

| Step | Setup | Check (pure function) | Total | Link |
|---|---|---|---|---|
| S1 | Item group Scrap; scrap items in it, stock UOM Kg | `scrap_item_gaps(items)`: enabled items in group Scrap with `stock_uom` != Kg, plus enabled items whose `item_name` contains "Scrap" and that are not in the group. If the group does not exist, all scrap-named items are gaps. | items in the group + scrap-named items outside it | Item, `name in` gaps |
| S2 | UOM category and weight conversions | `weight_uom_gaps(mass_uoms, reachable)`: Mass UOMs not in `get_factors_to("Kg")`. Mass UOMs = enabled UOMs with `rig_uom_category` = Mass, plus UOMs in UOM Conversion Factor rows of category Mass. | Mass UOMs | UOM, `name in` gaps |
| S3 | Net Weight Formula on each item template | `formula_gaps(templates, with_variants)`: enabled templates (`has_variants` 1) that have an enabled variant and no `rig_net_weight_formula`. | templates with an enabled variant | Item, `name in` gaps |
| S4 | Actual Weight (Weight Per Unit) on sample variants; formula error in tolerance | `sample_gaps(templates, samples, tolerance)`: templates with a formula and with no variant that has both `weight_per_unit` > 0 and `rig_calculated_weight` > 0, or whose mean absolute error % (reuse `error_percent` from `rigpl_erpnext/rigpl_erpnext/report/item_weight_check/item_weight_check.py`) is above `WEIGHT_TOLERANCE_PERCENT = 10`. | templates with a formula and an enabled variant | Item, `name in` gaps |
| S6 | Scrap Item on each active BOM Template operation that makes scrap | `scrap_operation_gaps(rows)`: operation rows of active templates whose `operation` is in `SCRAP_OPERATIONS` and that have no `scrap_item`. Gaps count rows; the link lists their templates. | such operation rows | BOM Template RIGPL, `name in` templates |
| S7 | Review the Scrap Mass Balance | Onboarding Step `RIGPL S7 Review Scrap Mass Balance` is not complete (`frappe.db.get_value`). | 1 | `/app/query-report/Scrap Mass Balance` |

`SCRAP_OPERATIONS` comes from the scrap item list in `rigpl_erpnext/docs/user/bom_templates.md` (line 154): ROD Cutting, CNC Grinding, Round FG, Round FG CYL, Blank Prep CNC Grinding, Finished Grinding, Bandsaw Cutting, HSSG Cutting, Rough Grinding, Round RG. Keep it as a `frozenset` constant in the report.

`execute(filters)` returns `columns, [blank_zeros(row) for row in rows]`; with `filters.step` only that row. Add `get_explainer()` (purpose, how to use, each column, the step filter, the tolerance and `SCRAP_OPERATIONS` for managers) and the JS `after_datatable_render` + `formatter` pattern of `scrap_mass_balance.js`.

### B2. Onboarding fixtures

Module Onboarding `Scrap Setup` in `rigpl_erpnext/manufacturing_rigpl/module_onboarding/scrap_setup/scrap_setup.json`: module Manufacturing-RIGPL, title "Set up scrap tracking", subtitle "Scrap items, weights, weight UOMs and the scrap item of each operation.", success_message "Scrap setup is done. Keep the Setup Readiness report at 0 gaps.", documentation_url `https://github.com/adityaduggal/rigpl-erpnext/issues/348` (see Open decisions), allow_roles System Manager only, steps in order S1, S2, S3, S4, S6, S7, `is_complete` 0.

Onboarding Steps in `rigpl_erpnext/manufacturing_rigpl/onboarding_step/<folder>/<folder>.json` (folder = `frappe.scrub(name)`):

| Name (= folder scrubbed) | Action | Key fields |
|---|---|---|
| RIGPL S1 Scrap Item Group | Go to Page | `path` `query-report/Setup Readiness?step=S1` |
| RIGPL S2 Weight UOM Conversions | Go to Page | `path` `...?step=S2` |
| RIGPL S3 Net Weight Formula | Go to Page | `path` `...?step=S3` (shared later with Margin Setup) |
| RIGPL S4 Sample Actual Weights | Go to Page | `path` `...?step=S4` |
| RIGPL S6 Scrap Item per Operation | Go to Page | `path` `...?step=S6` |
| RIGPL S7 Review Scrap Mass Balance | View Report | `reference_report` Scrap Mass Balance, `report_type` Script Report, `report_reference_doctype` Process Job Card RIGPL, `report_description` "Read Scrap Items against the baseline. Investigate a scrap item far below it." |

Every step: `title` (short, plain), `description` (markdown: what to set, where, and "the Setup Readiness report counts the gaps"), `action_label` "Open Setup Readiness" (S7: "Open Scrap Mass Balance"), `callback_title` "Fix the gaps", `callback_message` "Fix the rows with gaps, then run the report again.", `is_complete` 0, `is_skipped` 0, `validate_action` 0, `show_full_form` 0, `show_form_tour` 0, `is_single` 0, `creation` and `modified` = the build time, `owner`/`modified_by` Administrator, `docstatus` 0, `idx` 0. Copy the key layout of `erpnext/accounts/onboarding_step/chart_of_accounts/chart_of_accounts.json`.

Workspace `rigpl_erpnext/manufacturing_rigpl/workspace/manufacturing_rigpl/manufacturing_rigpl.json`: add `"onboarding": "Scrap Setup"`, add a Link `Setup Readiness` (Report, `is_query_report` 1) as the first link of the card "Material and Scrap Reports", bump `modified`.

Steps stay **draft** in #348 while #336 and #337 are open; S2-S4 are final (#335 closed).

## Files

New (the user agrees to each):

1. `rigpl_erpnext/manufacturing_rigpl/report/setup_readiness/__init__.py` (empty; a report package needs it)
2. `rigpl_erpnext/manufacturing_rigpl/report/setup_readiness/setup_readiness.json`
3. `rigpl_erpnext/manufacturing_rigpl/report/setup_readiness/setup_readiness.py`
4. `rigpl_erpnext/manufacturing_rigpl/report/setup_readiness/setup_readiness.js`
5. `rigpl_erpnext/tests/test_setup_readiness.py`
6. `rigpl_erpnext/manufacturing_rigpl/module_onboarding/scrap_setup/scrap_setup.json`
7. `rigpl_erpnext/manufacturing_rigpl/onboarding_step/rigpl_s1_scrap_item_group/rigpl_s1_scrap_item_group.json`
8. `rigpl_erpnext/manufacturing_rigpl/onboarding_step/rigpl_s2_weight_uom_conversions/rigpl_s2_weight_uom_conversions.json`
9. `rigpl_erpnext/manufacturing_rigpl/onboarding_step/rigpl_s3_net_weight_formula/rigpl_s3_net_weight_formula.json`
10. `rigpl_erpnext/manufacturing_rigpl/onboarding_step/rigpl_s4_sample_actual_weights/rigpl_s4_sample_actual_weights.json`
11. `rigpl_erpnext/manufacturing_rigpl/onboarding_step/rigpl_s6_scrap_item_per_operation/rigpl_s6_scrap_item_per_operation.json`
12. `rigpl_erpnext/manufacturing_rigpl/onboarding_step/rigpl_s7_review_scrap_mass_balance/rigpl_s7_review_scrap_mass_balance.json`

Changed: `scrap_mass_balance.py`, `rigpl_erpnext/tests/test_scrap_mass_balance.py`, the workspace JSON, and in the docs step `docs/ai/manufacturing.md` (one line on the onboarding and the report) and the #348 step table.

## Tasks

### A1. Exclusion test (fails first)
- [ ] In `rigpl_erpnext/tests/test_scrap_mass_balance.py` add `from unittest.mock import patch` and:

```python
	def test_scrap_skips_excluded_receipts(self):
		if not frappe.db.exists("Stock Entry", "STE202104742"):
			self.skipTest("Needs the stock entries of 2020-09-30")
		day = ("2020-09-30", "2020-09-30")
		counted = smb.get_scrap(frappe._dict(), *day)
		with patch.object(smb, "EXCLUDED_SCRAP_RECEIPTS", ()):
			unfiltered = smb.get_scrap(frappe._dict(), *day)
		carbide = "Carbide Solid Scrap"
		self.assertEqual(unfiltered[carbide][0] - counted.get(carbide, (0, 0))[0], 14000)
		self.assertEqual(counted["HSS Grinding Dust Scrap"], unfiltered["HSS Grinding Dust Scrap"])
		self.assertGreaterEqual(counted["HSS Grinding Dust Scrap"][0], 14000)
```
- [ ] It fails: `patch.object` raises AttributeError (no constant yet).

### A2. Exclusion code
- [ ] Add the constant and the loop in `get_scrap()` (Design A). Keep the tab indent.
- [ ] Add the explainer row.

### B1. Readiness pure checks (tests first)
- [ ] Create `rigpl_erpnext/tests/test_setup_readiness.py` (`FrappeTestCase`, `import ... setup_readiness as sr`) with one test per pure function, using `frappe._dict` rows:
  - `scrap_item_gaps`: a Scrap item in Nos and a "Steel Scrap" item in group Default are gaps; a Scrap item in Kg is not; total 3.
  - `weight_uom_gaps({"Kg", "Gram", "Pood"}, {"Kg": 1, "Gram": 0.001})` returns `["Pood"]`.
  - `formula_gaps`: a template without formula and with a variant is a gap; one without variants is not counted.
  - `sample_gaps`: no sample = gap; samples with mean error 5% pass, 15% fail at tolerance 10.
  - `scrap_operation_gaps`: CNC Grinding without scrap item = gap; Marking without scrap item is not counted; total counts only `SCRAP_OPERATIONS` rows.
  - `gap_link("Item", [])` is `""`; `gap_link` with 351 names, one with a double quote, returns a `rigpl-gap-link` whose `data-names` reads back as the same list, with the text "Open 351".
- [ ] Each fails on import (module missing).

### B2. Readiness report code
- [ ] Create files 1-4. Each check function returns `frappe._dict(step, setup, check, gaps, total, link)`. Status from Design B1.
- [ ] Pure tests pass.

### B3. Report run and permission tests
- [ ] Add `test_execute_has_one_row_per_step` (steps S1, S2, S3, S4, S6, S7) and `test_step_filter` (`execute({"step": "S3"})` gives 1 row).
- [ ] Add `test_user_sees_only_permitted_items`, following `TestProcessSheetAnalysis` in `rigpl_erpnext/tests/test_manufacturing_reports.py` and `docs/ai/security.md`: insert item `_Test RIGPL Readiness Scrap` (group Scrap, UOM Nos) with `raw()`; a user `_test_rigpl_readiness@example.com` with only the role System Manager and a User Permission on Item for that item. As the user, `frappe.has_permission("Item", "report")` is true. As Administrator S1 total >= 2; as the user S1 total = 1 and gaps = 1.

### B4. Onboarding fixtures
- [ ] Create files 6-12 (Design B2). Check that each JSON parses (`python3 -m json.tool <file> >/dev/null`).
- [ ] Check that each step `name` scrubbed equals its folder name.

### B5. Workspace
- [ ] Add `onboarding`, the Setup Readiness link, bump `modified`.

### B6. Manual check after migrate (user)
- [ ] Tick System Settings > Enable Onboarding.
- [ ] Open Manufacturing RIGPL as System Manager: the Scrap Setup widget shows 6 steps.
- [ ] Click S1: Setup Readiness opens with Step = S1. If the filter is not set, change the 5 paths to `query-report/Setup Readiness` (no query string) and bump `modified`.
- [ ] Click S7: Scrap Mass Balance opens with the dialog.

## Commands for the user

```bash
bench --site dev-rigpl-v12 run-tests --skip-before-tests --skip-test-records --module rigpl_erpnext.tests.test_scrap_mass_balance
bench --site dev-rigpl-v12 run-tests --skip-before-tests --skip-test-records --module rigpl_erpnext.tests.test_setup_readiness
bench --site dev-rigpl-v12 migrate
```

Run migrate before B3's tests if they read the onboarding step (S7 check returns gap 1 when the step does not exist yet; the test must not depend on it).

## Open decisions (recommendation first)

1. **S5 (RM qty formula)**: leave it out of Scrap Setup now. The field is the template-level `BOM Template RIGPL.formula` ("Formula for Total Qty"), not a field on the RM rows as #348 says. Dev: 479 of 486 active templates have it. It belongs to #165 and no #334 sub-issue owns it. Add it later as a shared step when Margin Setup is built; fix the #348 wording now.
2. **S4 tolerance**: a constant `WEIGHT_TOLERANCE_PERCENT = 10` in the report. Move it to RIGPL Settings only if the user wants to change it without a deploy.
3. **S6 operation list**: the `SCRAP_OPERATIONS` constant from the user guide. Count the Tool Steel / Die Steel templates (BT0000145, BT0000146, BT0000240, BT0000485) as gaps until they are decided; do not add an exclusion list.
4. **S3 scope**: all enabled templates with enabled variants (dev: 189 gaps of 203). If non-tool templates (packing, services) should not need a formula, add an item group filter later.
5. **Step action**: Go to Page with `?step=Sx` (verified in the router source, not yet in a browser). Fallback: same path without the query string.
6. **documentation_url** (mandatory): the public #348 issue URL. Alternative: a new user guide page, which is one more new file.
7. **Report name**: one `Setup Readiness` report now; the Margin rows come later with a role check per row. Alternative: `Scrap Setup Readiness` now and a separate costing report later, which keeps costing roles apart without row checks.
8. **Branches**: one branch and PR for A and B, since #337 closes only when S7 exists. Alternative: A alone first (small, closes the voucher point of #337).
9. **Carbide Sludge Scrap**: the item keeps its name; S1 does not rename it.
