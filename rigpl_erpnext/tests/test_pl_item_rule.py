from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from rigpl_erpnext.rigpl_erpnext.validations import item as item_validations
from rigpl_erpnext.rigpl_erpnext.validations.item import validate_pl_item_rule
from rigpl_erpnext.tests.test_variant_table import insert_item
from rigpl_erpnext.website_rigpl.item_sync import get_pl_item_mismatches, on_item_update

TEMPLATE = "_Test RIGPL PL Template"
VARIANT = "_Test RIGPL PL Variant"
OTHER_VARIANT = "_Test RIGPL PL Variant 2"


class TestPlItemRule(FrappeTestCase):
    def setUp(self):
        insert_item(TEMPLATE)
        insert_item(VARIANT, variant_of=TEMPLATE)
        insert_item(OTHER_VARIANT, variant_of=TEMPLATE)

    def tearDown(self):
        frappe.db.rollback()

    def set_pl_item(self, **values):
        for name, pl_item in values.items():
            frappe.db.set_value("Item", name, "pl_item", pl_item, update_modified=False)

    def item(self, name, **changes):
        doc = frappe.get_doc("Item", name)
        doc.update(changes)
        return doc

    def test_variant_cannot_be_pl_item_under_template_that_is_not(self):
        self.set_pl_item(**{TEMPLATE: 0})
        with self.assertRaises(frappe.ValidationError):
            validate_pl_item_rule(self.item(VARIANT, pl_item=1))

    def test_variant_can_be_pl_item_or_not_under_pl_template(self):
        self.set_pl_item(**{TEMPLATE: 1})
        validate_pl_item_rule(self.item(VARIANT, pl_item=1))
        validate_pl_item_rule(self.item(VARIANT, pl_item=0))

    def test_template_cannot_stop_being_pl_item_while_variants_are(self):
        self.set_pl_item(**{TEMPLATE: 1, VARIANT: 1})
        with self.assertRaises(frappe.ValidationError):
            validate_pl_item_rule(self.item(TEMPLATE, pl_item=0))

    def test_template_can_stop_being_pl_item_when_no_variant_is(self):
        self.set_pl_item(**{TEMPLATE: 1})
        doc = self.item(TEMPLATE, pl_item=0)
        validate_pl_item_rule(doc)
        self.assertIsNone(doc.flags.variants_to_unlist)

    def test_disabled_template_turns_off_pl_item_on_its_variants(self):
        self.set_pl_item(**{TEMPLATE: 1, VARIANT: 1})
        doc = self.item(TEMPLATE, pl_item=0, disabled=1)
        validate_pl_item_rule(doc)
        self.assertEqual(doc.flags.variants_to_unlist, [VARIANT])

        frappe.db.set_value("Item", TEMPLATE, {"pl_item": 0, "disabled": 1}, update_modified=False)
        on_item_update(
            SimpleNamespace(name=TEMPLATE, variant_of=None, flags=frappe._dict(variants_to_unlist=[VARIANT]))
        )
        self.assertEqual(frappe.db.get_value("Item", VARIANT, "pl_item"), 0)

    def test_mismatch_report_lists_template_with_count(self):
        self.set_pl_item(**{TEMPLATE: 0, VARIANT: 1, OTHER_VARIANT: 1})
        rows = {row.name: row.variants for row in get_pl_item_mismatches()}
        self.assertEqual(rows.get(TEMPLATE), 2)

        self.set_pl_item(**{TEMPLATE: 1})
        self.assertNotIn(TEMPLATE, {row.name for row in get_pl_item_mismatches()})


class TestItemEndOfLife(FrappeTestCase):
    """Item validate sets disabled from the End of Life date (#353: it failed on datetime.strptime)."""

    HELPERS = (
        "validate_item_uoms",
        "validate_template",
        "validate_variants",
        "validate_attribute_numeric",
        "validate_reoder",
        "sync_roq_with_min_order_qty",
        "web_catalog",
    )

    def run_validate(self, end_of_life, disabled=0):
        doc = frappe._dict(
            name="_Test EOL Item",
            variant_of=None,
            has_variants=0,
            pl_item=1,
            disabled=disabled,
            end_of_life=end_of_life,
            flags=frappe._dict(),
        )
        patches = [patch.object(item_validations, name) for name in self.HELPERS]
        patches.append(
            patch.object(item_validations, "generate_description", return_value=("desc", "long desc"))
        )
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        item_validations.validate(doc, "validate")
        return doc

    def test_end_of_life_2099_keeps_item_enabled(self):
        doc = self.run_validate("2099-12-31")
        self.assertEqual(doc.disabled, 0)
        self.assertEqual(doc.pl_item, 1)

    def test_empty_end_of_life_keeps_item_enabled(self):
        doc = self.run_validate(None)
        self.assertEqual(doc.disabled, 0)
        self.assertEqual(doc.pl_item, 1)

    def test_past_end_of_life_disables_item_and_clears_pl_item(self):
        doc = self.run_validate("2000-01-01")
        self.assertEqual(doc.disabled, 1)
        self.assertEqual(doc.pl_item, 0)
        self.assertEqual(getdate(doc.end_of_life), getdate("2000-01-01"))

    def test_end_of_life_today_disables_item(self):
        doc = self.run_validate(nowdate())
        self.assertEqual(doc.disabled, 1)
        self.assertEqual(doc.pl_item, 0)

    def test_future_end_of_life_keeps_item_enabled_until_the_date(self):
        future = add_days(nowdate(), 90)
        doc = self.run_validate(future)
        self.assertEqual(doc.disabled, 0)
        self.assertEqual(doc.pl_item, 1)
        self.assertEqual(getdate(doc.end_of_life), getdate(future))

    def test_disabling_an_item_with_future_end_of_life_moves_it_to_today(self):
        doc = self.run_validate(add_days(nowdate(), 90), disabled=1)
        self.assertEqual(doc.disabled, 1)
        self.assertEqual(getdate(doc.end_of_life), getdate(nowdate()))
