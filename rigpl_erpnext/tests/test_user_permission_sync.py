from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from rohit_common.utils.query_guard import assert_max_queries

from rigpl_erpnext.rigpl_erpnext.scheduled_tasks import user_permission_sync as ups
from rigpl_erpnext.utils.rigpl_perm import (
    get_customer_allowed_ids,
    load_value_permission_context,
    plan_value_permissions,
)

USER = "_test_rigpl_ups@example.com"
OTHER = "_test_rigpl_ups_other@example.com"


def d(**kwargs):
    return frappe._dict(kwargs)


def rule(allow, value=None, role=None, all_roles=0, applicable_for=None, all_doctypes=1):
    return d(role=role, apply_to_all_roles=all_roles, allow_doctype=allow, allow_doctype_value=value,
        apply_to_all_values=0 if value else 1, applicable_for_doctype=applicable_for,
        apply_to_all_doctypes=all_doctypes)


def perm(name, user, allow, value, applicable_for=None, all_doctypes=1):
    return d(name=name, user=user, allow=allow, for_value=value, applicable_for=applicable_for,
        apply_to_all_doctypes=all_doctypes)


def ctx(rules=(), perms=(), roles=None, enabled=(USER,), employees=(), approvers=None):
    return d(enabled=set(enabled), roles=roles or {USER: {"Accounts User"}}, rules=list(rules),
        perms=list(perms), employees=list(employees), approvers=approvers or {})


def keys(perms):
    return [p.name for p in perms]


class TestGetChanges(FrappeTestCase):
    def test_role_value_rule_adds_permission(self):
        to_insert, to_delete = ups.get_changes(ctx([
            rule("Employment Type", "Accounts Employee", role="Accounts User"),
            rule("Issue Type", "Quality Issues", role="Production User"),
        ]))
        self.assertEqual(to_insert, [(USER, "Employment Type", "Accounts Employee", "", 1)])
        self.assertEqual(to_delete, [])

    def test_all_roles_rule_adds_permission_for_each_user(self):
        to_insert, _ = ups.get_changes(ctx([rule("Company", "RIGPL", all_roles=1)],
            roles={USER: {"Accounts User"}, OTHER: set()}, enabled=(USER, OTHER)))
        self.assertCountEqual([key[0] for key in to_insert], [USER, OTHER])

    def test_rule_permission_without_all_values_rule_is_kept(self):
        # The old daily job deleted it and the hourly job added it again
        to_insert, to_delete = ups.get_changes(ctx(
            [rule("Employment Type", "Accounts Employee", role="Accounts User")],
            [perm("UP-1", USER, "Employment Type", "Accounts Employee")],
        ))
        self.assertEqual((to_insert, to_delete), ([], []))

    def test_permission_without_rule_or_role_is_deleted(self):
        _, to_delete = ups.get_changes(ctx(perms=[perm("UP-1", USER, "Issue Type", "Quality Issues")]))
        self.assertEqual(keys(to_delete), ["UP-1"])

    def test_system_manager_and_disabled_users_lose_all_permissions(self):
        to_insert, to_delete = ups.get_changes(ctx(
            [rule("Company", "RIGPL", all_roles=1)],
            [perm("UP-1", USER, "Company", "RIGPL"), perm("UP-2", OTHER, "Company", "RIGPL")],
            roles={USER: {"System Manager"}, OTHER: set()}, enabled=(USER,),
        ))
        self.assertEqual(to_insert, [])
        self.assertEqual(keys(to_delete), ["UP-1", "UP-2"])

    def test_one_doctype_permission_under_all_doctypes_is_deleted(self):
        to_insert, to_delete = ups.get_changes(ctx(
            [rule("Supplier", "S1", role="Accounts User", all_doctypes=0),
             rule("Supplier", role="Accounts User")],
            [perm("UP-1", USER, "Supplier", "S1"), perm("UP-2", USER, "Supplier", "S1", all_doctypes=0)],
        ))
        self.assertEqual(to_insert, [])
        self.assertEqual(keys(to_delete), ["UP-2"])

    def test_all_doctypes_permission_needs_the_role(self):
        rules = [rule("Customer", role="Sales Representative")]
        perms = [perm("UP-1", USER, "Customer", "C1")]
        _, to_delete = ups.get_changes(ctx(rules, perms))
        self.assertEqual(keys(to_delete), ["UP-1"])
        _, to_delete = ups.get_changes(ctx(rules, perms, roles={USER: {"Sales Representative"}}))
        self.assertEqual(to_delete, [])

    def test_employee_permissions(self):
        employees = [
            d(name="EMP-1", status="Active", user_id=USER, create_user_permission=1),
            d(name="EMP-2", status="Left", user_id=None, create_user_permission=1),
            d(name="EMP-3", status="Active", user_id=USER, create_user_permission=0),
        ]
        to_insert, to_delete = ups.get_changes(ctx(
            [rule("Employee", role="Employee")], [perm("UP-1", USER, "Employee", "EMP-2")],
            roles={USER: {"Employee"}}, employees=employees,
        ))
        self.assertEqual(to_insert, [(USER, "Employee", "EMP-1", "", 1)])
        self.assertEqual(keys(to_delete), ["UP-1"])

    def test_account_permissions(self):
        rules = [rule("Account", role="Accounts User", applicable_for="GL Entry", all_doctypes=0)]
        to_insert, to_delete = ups.get_changes(ctx(
            rules,
            [perm("UP-1", USER, "Account", "Cash", "GL Entry", 0),
             perm("UP-2", USER, "Account", "Bank", "Journal Entry", 0)],
            approvers={"Bank": {USER}, "Sales": {USER}},
        ))
        self.assertEqual(to_insert, [(USER, "Account", "Bank", "GL Entry", 0),
            (USER, "Account", "Sales", "GL Entry", 0)])
        self.assertEqual(keys(to_delete), ["UP-1", "UP-2"])


class TestSyncUserPermissions(FrappeTestCase):
    def setUp(self):
        if not frappe.db.exists("User", USER):
            # mobile_no is mandatory on this site (Property Setter) and unique
            frappe.get_doc({"doctype": "User", "email": USER, "first_name": "UPS",
                "mobile_no": "+91-0000000148", "send_welcome_email": 0}).insert(ignore_permissions=True)

    def tearDown(self):
        frappe.db.rollback()

    def test_load_context_runs_a_fixed_number_of_queries(self):
        ups.load_context()  # loads the metas into the cache
        with assert_max_queries(6, test_case=self):
            ups.load_context()

    def test_inserts_once_and_then_has_no_changes(self):
        def test_ctx():
            perms = frappe.get_all("User Permission", filters={"user": USER}, fields=ups.UP_FIELDS)
            return ctx([rule("Role", "Accounts User", role="Accounts User")], perms)

        with patch.object(ups, "load_context", side_effect=test_ctx):
            to_insert, _ = ups.sync_user_permissions()
            self.assertEqual(to_insert, [(USER, "Role", "Accounts User", "", 1)])
            self.assertTrue(frappe.db.exists("User Permission", {"user": USER, "allow": "Role"}))
            self.assertEqual(ups.sync_user_permissions(dry_run=True), ([], []))


class TestValueRolePermissions(FrappeTestCase):
    """The Customer, Contact and Address permissions that Customer on_update sets (#313)"""

    VALUES = {"Customer": ["CUST"], "Contact": ["CON-1", "CON-2"], "Address": ["ADD-1"]}
    RULES = [rule(dt, role="Sales User") for dt in ("Customer", "Contact", "Address")]

    def plan(self, perms=(), roles=None, enabled=(USER,), allowed=(USER,)):
        context = ctx(self.RULES, perms, roles or {USER: {"Sales User"}}, enabled)
        return plan_value_permissions(self.VALUES, list(allowed), context)

    def test_user_with_the_role_gets_each_value(self):
        to_insert, to_delete = self.plan()
        self.assertEqual(to_insert, [(USER, "Customer", "CUST", None, 1), (USER, "Contact", "CON-1", None, 1),
            (USER, "Contact", "CON-2", None, 1), (USER, "Address", "ADD-1", None, 1)])
        self.assertEqual(to_delete, [])

    def test_existing_permission_is_not_added_again(self):
        to_insert, _ = self.plan([perm("UP-1", USER, "Contact", "CON-1")])
        self.assertNotIn((USER, "Contact", "CON-1", None, 1), to_insert)
        self.assertEqual(len(to_insert), 3)

    def test_user_without_the_role_gets_nothing_and_keeps_the_permission(self):
        to_insert, to_delete = self.plan([perm("UP-1", USER, "Customer", "CUST")], roles={USER: set()})
        self.assertEqual((to_insert, to_delete), ([], []))

    def test_system_manager_and_disabled_user_lose_the_permission(self):
        perms = [perm("UP-1", USER, "Customer", "CUST"), perm("UP-2", USER, "Address", "ADD-1")]
        for roles, enabled in (({USER: {"Sales User", "System Manager"}}, (USER,)), (None, ())):
            to_insert, to_delete = self.plan(perms, roles=roles, enabled=enabled)
            self.assertEqual(to_insert, [])
            self.assertEqual(keys(to_delete), ["UP-1", "UP-2"])

    def test_permission_of_a_user_who_is_not_allowed_is_deleted(self):
        _, to_delete = self.plan([perm("UP-1", OTHER, "Contact", "CON-1"), perm("UP-2", USER, "Contact", "CON-1")])
        self.assertEqual(keys(to_delete), ["UP-1"])

    def test_permission_of_another_value_is_left_alone(self):
        _, to_delete = self.plan([perm("UP-1", OTHER, "Contact", "CON-9")])
        self.assertEqual(to_delete, [])

    def test_reads_do_not_grow_with_the_values(self):
        def count(contacts):
            values = {"Customer": ["CUST"], "Contact": contacts, "Address": ["ADD-1"]}
            load_value_permission_context(values, [USER, OTHER])  # warms the meta
            with assert_max_queries(1000, test_case=self) as guard:
                load_value_permission_context(values, [USER, OTHER])
            return guard.count

        self.assertEqual(count(["CON-1"]), count([f"CON-{idx}" for idx in range(300)]))

    def test_allowed_ids_reads_do_not_grow_with_the_sales_team(self):
        def count(persons):
            customer = SimpleNamespace(sales_team=[d(sales_person=name) for name in persons],
                customer_login_id=None, default_sales_partner=None)
            get_customer_allowed_ids("CUST", customer)  # warms the meta
            with assert_max_queries(1000, test_case=self) as guard:
                get_customer_allowed_ids("CUST", customer)
            return guard.count

        self.assertEqual(count(["SP-1"]), count([f"SP-{idx}" for idx in range(10)]))
