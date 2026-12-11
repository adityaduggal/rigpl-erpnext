from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months

from rigpl_erpnext.rigpl_erpnext.report.calculate_rol import calculate_rol
from rigpl_erpnext.tests.test_variant_table import insert_item
from rigpl_erpnext.utils.flow_utils import (
    get_average_wip,
    get_flow_delays,
    get_flow_time,
    get_throughput,
    littles_law_time,
    littles_law_wip,
)
from rigpl_erpnext.utils.lead_time_utils import get_lead_time, get_weighted_days, measure_items, \
    shrink
from rigpl_erpnext.utils.stock_utils import (
    cancel_delete_ste_from_name,
    cap_big_orders,
    compute_rol_for_items,
    get_abc_class,
    get_demand_pattern,
    get_demand_rol,
    get_bucket_days,
    get_buckets,
    get_daily_series,
    get_empirical_lead_time_demand,
    get_existing_rol_for_item,
    get_other_rol,
    get_roq_from_rol,
    parse_class_values,
    get_sales_rol,
    limit_rol_change,
    round_roq,
    round_to_min_order_qty,
)

# The quotes would break the old '%s' queries
TEMPLATE = "_Test RIGPL O'Brien Template"
VARIANT = "_Test RIGPL O'Brien Variant"


class TestStockUtilsQueries(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_existing_rol_reads_item_with_quote(self):
        insert_item(VARIANT, variant_of=TEMPLATE)
        frappe.get_doc(
            doctype="Item Reorder", name=frappe.generate_hash(length=10), parent=VARIANT,
            parenttype="Item", parentfield="reorder_levels", idx=1, warehouse_reorder_level=25,
        ).db_insert()

        self.assertEqual(get_existing_rol_for_item(VARIANT), 25)
        self.assertEqual(get_existing_rol_for_item("_Test RIGPL No Such Item"), 0)

    def test_cancel_delete_ste_deletes_its_ledger_entries(self):
        ste_name = "_Test RIGPL STE O'Brien"
        frappe.get_doc(doctype="Stock Entry", name=ste_name, docstatus=0,
            stock_entry_type="Material Receipt", purpose="Material Receipt").db_insert()
        for _ in range(2):
            frappe.get_doc(doctype="Stock Ledger Entry", name=frappe.generate_hash(length=10),
                voucher_type="Stock Entry", voucher_no=ste_name, docstatus=1).db_insert()

        cancel_delete_ste_from_name(ste_name)

        self.assertFalse(frappe.db.exists("Stock Entry", ste_name))
        self.assertFalse(frappe.get_all("Stock Ledger Entry", filters={"voucher_no": ste_name}))


CFG = frappe._dict(default_days=30, weight=5, max_days=60, purchase_max_days=180, min_share=0.8,
    max_share=1.5)


def lead_item(variant_of=TEMPLATE):
    return frappe._dict(name=VARIANT, variant_of=variant_of, include_item_in_manufacturing=1, rol=0,
        rol_value=0)


def template_stat(t_min=10, prior=20, t_max=30):
    return frappe._dict(t_min=t_min, prior=prior, t_max=t_max, gap=0, sigma=3)


def measured(flow, lots, reliable=True, based_on="Process Job Card"):
    return frappe._dict(based_on=based_on, window=12, lots=lots, flow=flow, p50=flow,
        p90=flow + 5, reliable=reliable, rows=[])


class TestLittlesLaw(FrappeTestCase):
    """flow_utils: L = λ x W for any process with start and end events"""

    def test_time_and_wip(self):
        self.assertEqual(littles_law_time(20, 4), 5)
        self.assertEqual(littles_law_wip(4, 5), 20)
        self.assertEqual(littles_law_time(20, 0), 0)

    def test_wip_over_throughput_is_the_flow_time(self):
        # 10 pieces start on day 0 and end on day 5: 10 wait for 5 of the 10 days
        start = [(date(2026, 1, 1), 10)]
        end = [(date(2026, 1, 6), 10)]
        frm, to = date(2026, 1, 1), date(2026, 1, 11)
        self.assertEqual(get_average_wip(start, end, frm, to), 5)
        self.assertEqual(get_throughput(end, frm, to), 1)
        self.assertEqual(littles_law_time(get_average_wip(start, end, frm, to),
            get_throughput(end, frm, to)), 5)

    def test_flow_time_summary(self):
        flow = get_flow_time([(date(2026, 1, 1), 10)], [(date(2026, 1, 6), 10)])
        self.assertEqual((flow.mean, flow.p50, flow.p90, flow.sigma), (6, 6, 6, 0))
        self.assertIsNone(get_flow_time([], [(date(2026, 1, 6), 10)]))


class TestLeadTime(FrappeTestCase):
    """Flow time shrunk toward the template (docs/user/reorder_level.md)"""

    def test_flow_compares_shares_not_quantities(self):
        # 100 pieces start on day 1. Only 50 reach the end, all on day 11: half left for other
        # items. Matching quantities would never finish, matching shares gives 11 days.
        start = [(date(2026, 1, 1), 100)]
        end = [(date(2026, 1, 11), 50)]
        self.assertEqual(set(get_flow_delays(start, end, 60)), {11})

    def test_flow_delay_is_capped(self):
        start = [(date(2026, 1, 1), 10)]
        end = [(date(2026, 6, 1), 10)]
        self.assertEqual(set(get_flow_delays(start, end, 60)), {60})

    def test_shrink_pulls_few_lots_to_the_prior(self):
        self.assertAlmostEqual(shrink(80, 1, 20, 5), 30)
        self.assertAlmostEqual(shrink(80, 95, 20, 5), 77)

    def test_lead_time_floor_is_80_percent_of_template_minimum(self):
        ldt = get_lead_time(lead_item(), measured(2.5 + 0.5, 50), template_stat(t_min=10, prior=10), CFG)
        self.assertEqual(ldt.lead_time, 8)
        self.assertIn("Raised to Minimum", ldt.source)

    def test_lead_time_is_cut_to_template_max(self):
        ldt = get_lead_time(lead_item(), measured(100, 50), template_stat(t_max=30), CFG)
        self.assertEqual(ldt.lead_time, 30)
        self.assertIn("Cut to Template Max", ldt.source)

    def test_purchased_item_has_no_template_max(self):
        ldt = get_lead_time(lead_item(), measured(110, 50, based_on="Purchase Order"),
            template_stat(t_max=45), CFG)
        self.assertEqual(ldt.lead_time, 102)
        self.assertIsNone(ldt.t_max)

    def test_purchase_lots_count_by_qty(self):
        # 2 samples of 1 piece in 1 and 4 days, and 400 pieces in 110 days
        days = get_weighted_days([(1, 1), (4, 1), (110, 400)])
        self.assertAlmostEqual(days["flow"], 109.47, places=2)
        self.assertEqual((days["p50"], days["p90"]), (110, 110))
        self.assertEqual(get_weighted_days([(10, 0), (20, 0)])["flow"], 15)

    def test_bulk_entry_and_no_data_use_the_prior(self):
        bulk = get_lead_time(lead_item(), measured(1.5, 20, reliable=False), template_stat(), CFG)
        self.assertEqual((bulk.lead_time, bulk.source), (20, "Bulk Entry, Template"))
        self.assertEqual(get_lead_time(lead_item(), None, template_stat(), CFG).lead_time, 20)

    def test_item_without_template_uses_the_default(self):
        ldt = get_lead_time(lead_item(variant_of=None), None, None, CFG)
        self.assertEqual(ldt.lead_time, 30)


TO_DATE = date(2026, 11, 1)
ITEM = "_Test RIGPL Rare"
NO_ABC = frappe._dict(a=float("inf"), b=float("inf"))


def make_item(existing_rol=32):
    return frappe._dict(name=ITEM, valuation_rate=1000, lead_time_days=30, existing_rol=existing_rol,
        is_sales_item=1)


def make_lines(count, customers=1, qty=10, day=date(2026, 5, 1)):
    return [frappe._dict(sales_order=f"SO-{i}", customer=f"C{i % customers}", stock_qty=qty,
        transaction_date=day) for i in range(count)]


def make_conversions(count, qty=10):
    """count consumption Stock Entries, 1 each week before TO_DATE"""
    return [(add_days(TO_DATE, -7 * (i + 1)), qty, f"STE-{i}") for i in range(count)]


def compute(itm, order_lines, consumption_lines=()):
    return compute_rol_for_items([itm], to_date=TO_DATE,
        order_lines={ITEM: order_lines} if order_lines else {},
        consumption_lines={ITEM: list(consumption_lines)}, receipt_lines={}, lead_times={},
        abc_cuts=NO_ABC)[ITEM]


class TestRareItemRol(FrappeTestCase):
    """Seldom-used sales items get no ROL (#219)"""

    def test_rare_item_gets_zero_rol(self):
        new_rol, basis, ch_type = compute(make_item(), make_lines(2))
        self.assertEqual(new_rol, 0)
        self.assertEqual(ch_type, "decrease")
        self.assertIn("Rare", basis)
        self.assertIn("no ROL", basis)

    def test_item_with_few_orders_from_few_customers_gets_zero_rol(self):
        # 12 orders would be Occasional, but all from 1 customer
        new_rol, _basis, _ch = compute(make_item(), make_lines(12, customers=1))
        self.assertEqual(new_rol, 0)

    def test_item_with_many_orders_from_few_customers_is_not_rare(self):
        # 13 orders from 2 customers is a Regular item
        res = get_sales_rol(make_item(), make_lines(13, customers=2), [], TO_DATE, abc_cuts=NO_ABC)
        self.assertFalse(res.is_rare)
        self.assertIn("Regular", res.basis)

    def test_orders_of_one_customer_are_not_used(self):
        # 13 orders are Regular, but a single customer can stop buying
        res = get_sales_rol(make_item(), make_lines(13, customers=1), [], TO_DATE, abc_cuts=NO_ABC)
        self.assertEqual(res.rol, 0)
        self.assertIn("Orders not used", res.basis)

    def test_orders_of_two_customers_are_halved(self):
        two = get_sales_rol(make_item(), make_lines(13, customers=2), [], TO_DATE, abc_cuts=NO_ABC)
        four = get_sales_rol(make_item(), make_lines(13, customers=4), [], TO_DATE, abc_cuts=NO_ABC)
        self.assertAlmostEqual(two.rol, four.rol / 2)
        self.assertIn("Orders / 2", two.basis)

    def test_limits_do_not_keep_old_rol_of_rare_item(self):
        # The change limits would stop 32 from falling to 0
        itm = make_item(existing_rol=32)
        self.assertEqual(limit_rol_change(itm, 0, "Rare", True), (0, "Rare", "decrease"))
        self.assertEqual(limit_rol_change(make_item(0), 0, "Rare", True), (0, "Rare", "same"))

    def test_occasional_item_is_not_rare(self):
        res = get_sales_rol(make_item(), make_lines(5, customers=5), [], TO_DATE, abc_cuts=NO_ABC)
        self.assertFalse(res.is_rare)
        self.assertIn("Occasional", res.basis)


def make_entries(count, qty=10, prefix="STE"):
    """count entries, 1 each week before TO_DATE"""
    return [(add_days(TO_DATE, -7 * (i + 1)), qty, f"{prefix}-{i}") for i in range(count)]


class TestOtherItemRol(FrappeTestCase):
    """Items that are not sold get their ROL from their consumption or receipts"""

    def test_consumption_is_the_demand(self):
        res = get_other_rol(make_item(), make_entries(20), make_entries(5, 100, "PR"), TO_DATE,
            abc_cuts=NO_ABC)
        self.assertIn("Regular (20 Consumptions in 12 months)", res.basis)
        self.assertGreater(res.rol, 0)

    def test_receipts_are_the_demand_without_consumption(self):
        res = get_other_rol(make_item(), [], make_entries(6, 50, "PR"), TO_DATE, abc_cuts=NO_ABC)
        self.assertIn("Occasional (6 Receipts in 12 months)", res.basis)

    def test_rare_item_gets_no_rol(self):
        res = get_other_rol(make_item(), make_entries(3), [], TO_DATE, abc_cuts=NO_ABC)
        self.assertTrue(res.is_rare)
        self.assertEqual(res.rol, 0)


class TestSalesConsumptionRol(FrappeTestCase):
    """Consumption of a sales item, for example to make other items, is demand of the item"""

    def test_rare_item_with_little_consumption_gets_zero(self):
        new_rol, _basis, _ch = compute(make_item(), make_lines(2), make_conversions(3, qty=500))
        self.assertEqual(new_rol, 0)

    def test_item_without_orders_and_regular_consumption_keeps_rol(self):
        new_rol, basis, _ch = compute(make_item(existing_rol=70), [], make_conversions(8, qty=100))
        self.assertGreater(new_rol, 0)
        self.assertIn("8 Consumptions", basis)
        self.assertNotIn("no ROL", basis)

    def test_consumption_gives_the_class_with_orders_of_one_customer(self):
        res = get_sales_rol(make_item(), make_lines(13, customers=1), make_conversions(20),
            TO_DATE, abc_cuts=NO_ABC)
        self.assertIn("Regular", res.basis)
        self.assertIn("Orders not used", res.basis)
        self.assertGreater(res.rol, 0)

    def test_consumption_adds_to_the_sales_demand(self):
        # Without the change limits, which would cap both ROLs at the same value
        itm = make_item(existing_rol=500)
        # 60 orders, 1 each 3 days: a Fast item with smooth demand
        lines = [line for idx in range(60)
            for line in make_lines(1, qty=10, day=add_days(TO_DATE, -3 * (idx + 1)))]
        for idx, line in enumerate(lines):
            line.update({"sales_order": f"SO-{idx}", "customer": f"C{idx % 10}"})
        with patch("rigpl_erpnext.utils.stock_utils.limit_rol_change",
                side_effect=lambda itm, calc_rol, basis, is_rare, cfg: (calc_rol, basis, "same")):
            sales_only = compute(itm, lines)[0]
            both = compute(itm, lines, make_conversions(8, qty=100))[0]
        self.assertGreater(both, sales_only)

    def test_pattern_source_is_the_one_that_gives_the_class(self):
        # 13 orders and 20 consumptions are both Regular: the orders win
        res = get_sales_rol(make_item(), make_lines(13, customers=4), make_conversions(20),
            TO_DATE, abc_cuts=NO_ABC)
        self.assertEqual(res.pattern_source, "Orders")
        # 5 orders are Occasional, 20 consumptions are Regular
        res = get_sales_rol(make_item(), make_lines(5, customers=5), make_conversions(20),
            TO_DATE, abc_cuts=NO_ABC)
        self.assertEqual(res.pattern_source, "Consumptions")
        # Orders of one customer are not used
        res = get_sales_rol(make_item(), make_lines(13, customers=1), make_conversions(20),
            TO_DATE, abc_cuts=NO_ABC)
        self.assertEqual(res.pattern_source, "Consumptions")


class TestLeadTimeSource(FrappeTestCase):
    """An item that is made and bought uses the source with more qty"""

    def test_source_with_more_qty_per_month_wins(self):
        itm = frappe._dict(name=VARIANT, include_item_in_manufacturing=1, is_purchase_item=1)
        made = frappe._dict(based_on="Process Job Card", window=12, qty=100)
        bought = frappe._dict(based_on="Purchase Order", window=24, qty=1000)
        with patch("rigpl_erpnext.utils.lead_time_utils.get_manuf_measurements",
                side_effect=lambda *args: {VARIANT: made}), \
                patch("rigpl_erpnext.utils.lead_time_utils.get_purchase_measurements",
                side_effect=lambda *args: {VARIANT: bought}):
            self.assertEqual(measure_items([itm], TO_DATE, CFG)[VARIANT].based_on, "Purchase Order")
            bought.qty = 100
            self.assertEqual(measure_items([itm], TO_DATE, CFG)[VARIANT].based_on,
                "Process Job Card")


class TestDemandStatistics(FrappeTestCase):
    def test_roq_is_a_multiple_of_the_min_order_qty(self):
        self.assertEqual(round_to_min_order_qty(900, 400), 1200)
        self.assertEqual(round_to_min_order_qty(800, 400), 800)
        self.assertEqual(round_to_min_order_qty(900, 0), 900)
        self.assertEqual(round_to_min_order_qty(0, 400), 0)

    def get_roq(self, rol=3400, **values):
        itm = frappe._dict(dict(valuation_rate=1000, min_order_qty=0, abc="A", daily_demand=32.5),
            **values)
        cfg = frappe._dict(roq_months=parse_class_values("A:1, B:2, C:4"))
        with patch("rigpl_erpnext.utils.stock_utils.get_rol_settings", return_value=cfg), \
                patch("rigpl_erpnext.utils.stock_utils.get_minimum_rol_value", return_value=10000):
            return get_roq_from_rol(itm, rol)

    def test_roq_is_the_demand_of_the_months_of_the_class(self):
        # 32.5 a day is 975 a month, rounded up
        self.assertEqual([self.get_roq(abc=abc) for abc in "ABC"], [1000, 2000, 4000])

    def test_roq_does_not_depend_on_the_rol(self):
        self.assertEqual(self.get_roq(rol=200), self.get_roq(rol=9000))
        self.assertEqual(self.get_roq(rol=0), 0)

    def test_roq_is_worth_the_minimum_rol_value(self):
        # 10000 / 10 = 1000 pieces, more than the 30 of a month
        self.assertEqual(self.get_roq(daily_demand=1, valuation_rate=10), 1100)

    def test_roq_without_demand_is_the_rol(self):
        self.assertEqual(self.get_roq(rol=45, daily_demand=0), 50)

    def test_roq_min_order_qty_and_approved_roq(self):
        self.assertEqual(self.get_roq(min_order_qty=400), 1200)
        self.assertEqual(self.get_roq(approved_roq=77), 77)

    def test_lead_time_spread_is_capped(self):
        # 52 weekly orders of 70: the window would be 26 + 1.645 x 30 = 75 days without the cap
        lines = [(add_days(TO_DATE, -7 * (i + 1)), 70) for i in range(52)]
        itm = frappe._dict(name=ITEM, valuation_rate=10, lead_time_days=26)
        cfg = frappe._dict(service_levels={"CX": 95}, spread_share=0.5)
        res = get_demand_rol(itm, lines, add_days(TO_DATE, -364), TO_DATE,
            frappe._dict(sigma=30), NO_ABC, cfg)
        self.assertTrue(res.spread_capped)
        self.assertAlmostEqual(res.z * res.sigma_l, 13)
        self.assertEqual(res.measured_sigma_l, 30)

    def test_item_safety_stock_replaces_the_safety_part(self):
        # 52 weekly orders of 70 are 10 a day: 260 in a lead time of 26 days
        lines = [(add_days(TO_DATE, -7 * (i + 1)), 70) for i in range(52)]
        itm = frappe._dict(name=ITEM, valuation_rate=10, lead_time_days=26, safety_stock=80)
        cfg = frappe._dict(service_levels={"CX": 95}, spread_share=0.5)
        res = get_demand_rol(itm, lines, add_days(TO_DATE, -364), TO_DATE, None, NO_ABC, cfg)
        self.assertAlmostEqual(res.rol, res.lead_time_demand + 80)
        self.assertIn("Item Safety Stock 80", res.steps)
        itm.safety_stock = 0
        res = get_demand_rol(itm, lines, add_days(TO_DATE, -364), TO_DATE, None, NO_ABC, cfg)
        self.assertAlmostEqual(res.rol, res.lead_time_demand + res.formula_safety)

    def test_bucket_days_follow_the_lead_time(self):
        self.assertEqual(get_bucket_days(3, 364), 7)
        self.assertEqual(get_bucket_days(26, 364), 26)
        # at least 6 buckets in the data
        self.assertEqual(get_bucket_days(107, 364), 60)
        self.assertEqual(get_bucket_days(107, 180), 30)

    def test_bulk_consumption_with_a_long_lead_time_is_smooth(self):
        # 12 monthly issues of 100: 12 of 52 weeks have demand, but every 60 day bucket has
        lines = [(add_days(TO_DATE, -30 * (i + 1)), 100) for i in range(12)]
        itm = frappe._dict(name=ITEM, valuation_rate=10, lead_time_days=107)
        cfg = frappe._dict(service_levels={"CX": 95}, spread_share=0.5)
        res = get_demand_rol(itm, lines, add_days(TO_DATE, -364), TO_DATE, None, NO_ABC, cfg)
        self.assertEqual(res.bucket_days, 60)
        self.assertEqual(res.pattern, "Smooth")
        weekly = get_demand_pattern(get_buckets(get_daily_series(lines, add_days(TO_DATE, -364),
            TO_DATE), 7))
        self.assertEqual(weekly, "Intermittent")

    def get_mixed_demand_rol(self, with_source=True, **item_values):
        # steady weekly orders of 70, plus 6 consumption lots of very different size
        orders = [(add_days(TO_DATE, -7 * (i + 1)), 70) for i in range(52)]
        lots = [(add_days(TO_DATE, -60 * (i + 1)), qty)
            for i, qty in enumerate([10, 1000, 20, 800, 5, 1200])]
        itm = frappe._dict(name=ITEM, valuation_rate=10, lead_time_days=26, **item_values)
        # Low service levels, which give almost no safety part
        cfg = frappe._dict(service_levels={"CX": 51, "CY": 53, "CZ": 55}, spread_share=0.5)
        return get_demand_rol(itm, orders + lots, add_days(TO_DATE, -364), TO_DATE, None, NO_ABC,
            cfg, orders if with_source else None)

    def test_pattern_comes_from_its_source_and_the_demand_from_all_lines(self):
        res = self.get_mixed_demand_rol()
        self.assertEqual((res.pattern, res.all_pattern), ("Smooth", "Erratic"))
        self.assertEqual(res.total_demand, 52 * 70 + 3035)
        self.assertEqual(self.get_mixed_demand_rol(with_source=False).pattern, "Erratic")

    def test_safety_stock_is_suggested_when_all_the_demand_is_less_steady(self):
        res = self.get_mixed_demand_rol()
        self.assertGreater(res.suggested_safety, res.formula_safety)
        self.assertEqual(self.get_mixed_demand_rol(with_source=False).suggested_safety, 0)
        self.assertEqual(self.get_mixed_demand_rol(safety_stock=100).suggested_safety, 0)

    def test_lumpy_rol_is_not_below_the_demand_in_the_lead_time(self):
        # 6 orders of very different size in a year: most 26 day windows have no order
        sizes = [10, 1000, 20, 800, 5, 1200]
        lines = [(add_days(TO_DATE, -60 * (i + 1)), qty) for i, qty in enumerate(sizes)]
        itm = frappe._dict(name=ITEM, valuation_rate=10, lead_time_days=26)
        cfg = frappe._dict(service_levels={"CZ": 55}, spread_share=0.5)
        res = get_demand_rol(itm, lines, add_days(TO_DATE, -364), TO_DATE, None, NO_ABC, cfg)
        self.assertEqual(res.pattern, "Lumpy")
        self.assertTrue(res.floored)
        self.assertAlmostEqual(res.rol, res.lead_time_demand)
        self.assertAlmostEqual(res.formula_safety, 0)

    def test_big_order_is_capped_at_median_plus_robust_deviations(self):
        lines = [(date(2026, 1, day), qty) for day, qty in enumerate([10, 12, 8, 10, 11, 9, 500], 1)]
        capped = [qty for _dt, qty in cap_big_orders(lines, 3)]
        # median 10, MAD 1, limit 10 + 3 x 1.4826
        self.assertAlmostEqual(capped[-1], 10 + 3 * 1.4826, 3)
        self.assertEqual(capped[:-1], [10, 12, 8, 10, 11, 9])

    def test_equal_orders_are_not_capped(self):
        lines = [(date(2026, 1, day), 10) for day in range(1, 6)]
        self.assertEqual(cap_big_orders(lines, 3), lines)

    def test_demand_patterns(self):
        self.assertEqual(get_demand_pattern([10, 11, 9, 10, 10, 12]), "Smooth")
        self.assertEqual(get_demand_pattern([1, 50, 2, 40, 1, 60]), "Erratic")
        self.assertEqual(get_demand_pattern([10, 0, 0, 11, 0, 0, 9, 0]), "Intermittent")
        self.assertEqual(get_demand_pattern([1, 0, 0, 80, 0, 0, 3, 0]), "Lumpy")

    def test_empirical_lead_time_demand_is_the_quantile_of_window_sums(self):
        # 1 order of 100 every 10 days: a 5 day window has 0 or 100
        daily = [100 if day % 10 == 0 else 0 for day in range(100)]
        self.assertEqual(get_empirical_lead_time_demand(daily, 5, 0.4), 0)
        self.assertEqual(get_empirical_lead_time_demand(daily, 5, 0.95), 100)

    def test_abc_class(self):
        cuts = frappe._dict(a=1000, b=100)
        self.assertEqual([get_abc_class(value, cuts) for value in (5000, 500, 50, 0)], ["A", "B", "C", "C"])

    def test_roq_is_rounded_up_by_size(self):
        # round_up goes to the next step also from an exact multiple: 600 gives 700
        self.assertEqual([round_roq(rol) for rol in (0, 45, 120, 600, 1100)], [0, 50, 150, 700, 1200])

    def test_small_change_is_within_dead_band(self):
        cfg = frappe._dict(dead_band=10)
        self.assertEqual(limit_rol_change(make_item(100), 105, "B", cfg=cfg),
            (100, "B, within Dead Band", "same"))


class TestCalculateRolMessage(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def get_message(self):
        insert_item(VARIANT, variant_of=TEMPLATE)
        frappe.db.set_value("Item", VARIANT, "is_sales_item", 1)
        filters = frappe._dict(item=VARIANT, months="3,12", cumulative=1, to_date=frappe.utils.nowdate())
        return calculate_rol.execute(filters)[2]

    def test_headline_is_open_and_the_steps_are_in_one_collapsed_block(self):
        message = self.get_message()

        self.assertEqual((message.count("<details>"), message.count("</details>")), (1, 1))
        self.assertLess(message.index("Applied ROL"), message.index("<details>"))
        self.assertTrue(message.endswith("</details>"))
        # <details> without the open attribute starts collapsed
        self.assertNotIn("<details open", message)

    def test_all_steps_are_inside_the_block(self):
        message = self.get_message()
        block = message[message.index("<details>"):]

        for title in ("1. Lead time", "2. Demand", "5. Settings limits", "6. Re Order Qty"):
            self.assertIn(title, block)
            self.assertNotIn(title, message[:message.index("<details>")])

    def test_item_name_with_a_quote_is_escaped(self):
        self.assertIn("O&apos;Brien", self.get_message())
