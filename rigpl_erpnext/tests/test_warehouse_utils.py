import frappe
from frappe.tests.utils import FrappeTestCase
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.tests.test_selling_reports import insert_warehouse
from rigpl_erpnext.utils.warehouse_utils import (
    ACTUAL_QTY_BY_WH_TYPE, BUCKET_BY_TYPE, READY, RECOVERABLE, WIP, get_listed_warehouses, get_stock_bucket, get_warehouses_by_bucket, names_or_blank)

TYPES = {"Finished Stock": READY, "Dead Stock": READY, "Work In Progress": WIP, "Recoverable Stock": RECOVERABLE}


class TestWarehouseUtils(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_bucket_of_a_type(self):
        for warehouse_type, bucket in TYPES.items():
            self.assertEqual(get_stock_bucket(warehouse_type), bucket)
        self.assertEqual(get_stock_bucket(None), WIP)

    def test_listed_warehouses_are_ordered_and_skip_disabled_and_unlisted(self):
        insert_warehouse("_Test RIGPL WU B", "Finished Stock", 9902)
        insert_warehouse("_Test RIGPL WU A", "Dead Stock", 9901)
        insert_warehouse("_Test RIGPL WU Off", "Finished Stock", 9903, disabled=1)
        insert_warehouse("_Test RIGPL WU Zero", "Finished Stock", 0)

        with assert_max_queries(1, test_case=self):
            listed = [wh.name for wh in get_listed_warehouses() if wh.name.startswith("_Test RIGPL WU")]

        self.assertEqual(listed, ["_Test RIGPL WU A", "_Test RIGPL WU B"])

    def test_warehouses_by_bucket(self):
        insert_warehouse("_Test RIGPL WU Fin", "Finished Stock", 9901)
        insert_warehouse("_Test RIGPL WU Rej", "Recoverable Stock", 9902)

        with assert_max_queries(1, test_case=self):
            buckets = get_warehouses_by_bucket()

        self.assertIn("_Test RIGPL WU Fin", buckets[READY])
        self.assertIn("_Test RIGPL WU Rej", buckets[RECOVERABLE])
        self.assertNotIn("_Test RIGPL WU Rej", buckets[READY])

    def test_empty_in_list(self):
        self.assertEqual(names_or_blank([]), [""])
        self.assertEqual(names_or_blank(["A"]), ["A"])

    def test_every_type_has_a_bucket_and_a_qty_key(self):
        self.assertEqual(set(ACTUAL_QTY_BY_WH_TYPE), set(BUCKET_BY_TYPE))
