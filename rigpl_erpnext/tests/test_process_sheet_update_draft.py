
import unittest
from unittest.mock import MagicMock, patch

from rigpl_erpnext.manufacturing_rigpl.doctype.process_sheet.process_sheet import RMNotAllowedError
from rigpl_erpnext.rigpl_erpnext.scheduled_tasks import process_sheet_update as psu

MOD = psu.__name__


class TestUpdateDraftQty(unittest.TestCase):
    def test_saves_when_rm_rules_pass(self):
        doc = MagicMock()
        with patch(MOD + ".frappe.get_doc", return_value=doc), patch(MOD + ".try_template") as tt:
            psu.update_draft_qty("PS-1", 5)
        doc.save.assert_called_once()
        tt.assert_not_called()

    def test_tries_next_template_after_rm_failure(self):
        doc = MagicMock()
        doc.save.side_effect = RMNotAllowedError
        with patch(MOD + ".frappe.get_doc", return_value=doc), \
                patch(MOD + ".get_bom_template_from_item", return_value=["BT1", "BT2"]), \
                patch(MOD + ".try_template", side_effect=[False, True]) as tt:
            psu.update_draft_qty("PS-1", 5)
        self.assertEqual([c.args[2] for c in tt.call_args_list], ["BT1", "BT2"])

    def test_keeps_only_qty_when_no_template_works(self):
        doc = MagicMock()
        doc.save.side_effect = [RMNotAllowedError, None]
        with patch(MOD + ".frappe.get_doc", return_value=doc), \
                patch(MOD + ".get_bom_template_from_item", return_value=["BT1"]), \
                patch(MOD + ".try_template", return_value=False), \
                patch(MOD + ".reset_draft", return_value=doc):
            psu.update_draft_qty("PS-1", 5)
        self.assertTrue(doc.flags.ignore_mandatory)
        self.assertEqual(doc.save.call_count, 2)
