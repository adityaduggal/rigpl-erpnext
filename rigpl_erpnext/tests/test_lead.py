"""
A new Lead makes its Contact and Address already linked to the Lead, so rohit_common does not refuse
them as orphans. A Sales Representative with no create right on Contact can still save a Lead.
"""
from unittest.mock import Mock, patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.website.redirect import resolve_redirect

from rigpl_erpnext.website_rigpl import contact_lead
from rigpl_erpnext.tests.test_lead_share import ensure_share_rule
from rigpl_erpnext.tests.test_selling_reports import raw

EMAIL = "_test_rigpl_lead@example.com"
REP = "_test_rigpl_lead_rep@example.com"


class TestLead(FrappeTestCase):
    def setUp(self):
        raw("Global Emails", name=EMAIL, email_id=EMAIL)
        # The ERPNext Call Log hook on Contact commits once per phone number
        for target in (patch.object(frappe.db, "commit"),
                       patch("rohit_common.rohit_common.validations.address.check_need_for_geocode")):
            target.start()
            self.addCleanup(target.stop)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def make_lead(self, **values):
        lead = frappe.get_doc(dict(doctype="Lead", lead_name="_Test RIGPL Lead", company_name="_Test RIGPL Co",
                                   email_id=EMAIL, mobile_no="9876543210", requirement=1,
                                   territory=frappe.get_all("Territory", {"is_group": 0}, pluck="name", limit=1)[0],
                                   country="India", **values))
        lead.insert()
        return lead

    def linked(self, doctype, lead):
        return frappe.get_all("Dynamic Link", filters={"parenttype": doctype, "link_doctype": "Lead",
                                                       "link_name": lead.name}, pluck="parent")

    def test_contact_is_linked_to_lead(self):
        lead = self.make_lead()
        contacts = self.linked("Contact", lead)
        self.assertEqual(len(contacts), 1)
        self.assertEqual(len(frappe.get_doc("Contact", contacts[0]).links), 1)
        self.assertFalse(self.linked("Address", lead))

    def test_address_is_linked_to_lead(self):
        lead = self.make_lead(address_title="_Test RIGPL Lead", address_type="Billing", address_line1="Plot 1",
                              city="Gurugram", state="Haryana", pincode="122001")
        addresses = self.linked("Address", lead)
        self.assertEqual(len(addresses), 1)
        address = frappe.get_doc("Address", addresses[0])
        self.assertEqual(address.state_rigpl, "Haryana")
        self.assertEqual(address.gstin, "NA")
        self.assertEqual(len(address.links), 1)
        self.assertEqual(len(self.linked("Contact", lead)), 1)

    def test_sales_representative_can_make_lead(self):
        raw("User", name=REP, email=REP, first_name="_Test RIGPL Lead Rep", user_type="System User", enabled=1)
        raw("Has Role", parent=REP, parenttype="User", parentfield="roles", role="Sales Representative")
        # Reps have User Permissions on Contact and Address for their Customers, so only a share opens new ones
        ensure_share_rule("Address")
        for doctype in ("Contact", "Address"):
            raw("User Permission", user=REP, allow=doctype, for_value="_Test RIGPL Other " + doctype,
                apply_to_all_doctypes=1)
        frappe.clear_cache(user=REP)
        self.assertFalse(frappe.has_permission("Contact", "create", user=REP))
        frappe.set_user(REP)
        lead = self.make_lead(lead_owner=REP, address_title="_Test RIGPL Lead", address_type="Billing",
                              address_line1="Plot 1", city="Gurugram", state="Haryana", pincode="122001")
        frappe.set_user("Administrator")
        for doctype in ("Contact", "Address"):
            names = self.linked(doctype, lead)
            self.assertEqual(len(names), 1)
            self.assertTrue(frappe.has_permission(doctype, "read", names[0], user=REP), doctype)


CONTACT_EMAIL = "_test_rigpl_contact@example.com"


class TestContactForm(FrappeTestCase):
    """The contact form on /contact-us makes the Lead (#351)."""

    def setUp(self):
        raw("Global Emails", name=CONTACT_EMAIL, email_id=CONTACT_EMAIL)
        for target in (patch.object(frappe.db, "commit"),
                       patch("rohit_common.rohit_common.validations.address.check_need_for_geocode")):
            target.start()
            self.addCleanup(target.stop)

    def tearDown(self):
        frappe.db.rollback()

    def data(self, **values):
        base = dict(lead_name="_Test RIGPL Visitor", company_name="_Test RIGPL Visitor Co", email_id=CONTACT_EMAIL,
                    mobile_no="+919876543210", country="India", city="Gurugram", remark="Need drills")
        return frappe._dict(base, **values)

    def leads(self):
        return frappe.get_all("Lead", {"email_id": CONTACT_EMAIL}, pluck="name")

    def test_valid_form_makes_lead_with_contact(self):
        result = contact_lead.submit_contact(self.data())
        lead = frappe.get_doc("Lead", result["name"])
        self.assertEqual(lead.territory, "India")
        self.assertEqual(lead.source, "Website")
        self.assertEqual(lead.mobile_no, "+919876543210")
        self.assertEqual(lead.country, "India")
        self.assertTrue(frappe.get_all("Dynamic Link", {"link_doctype": "Lead", "link_name": lead.name,
                                                        "parenttype": "Contact"}))

    def test_known_designation_is_linked(self):
        designation = frappe.get_all("Designation", pluck="name", limit=1)[0]
        lead = frappe.get_doc("Lead", contact_lead.submit_contact(self.data(designation=designation))["name"])
        self.assertEqual(lead.designation, designation)

    def test_other_designation_goes_to_remark(self):
        lead = frappe.get_doc("Lead", contact_lead.submit_contact(self.data(designation="Chief Fantasy Officer"))["name"])
        self.assertFalse(lead.designation)
        self.assertIn("Designation: Chief Fantasy Officer", lead.remark)
        self.assertFalse(frappe.db.exists("Designation", "Chief Fantasy Officer"))

    def test_bad_email_and_phone_give_a_plain_error(self):
        for values in ({"email_id": "not-an-email"}, {"mobile_no": "12"}, {"mobile_no": ""}, {"country": ""}):
            with self.assertRaises(frappe.ValidationError, msg=str(values)):
                contact_lead.submit_contact(self.data(**values))
        self.assertFalse(self.leads())

    def test_filled_honeypot_saves_nothing(self):
        self.assertEqual(contact_lead.submit_contact(self.data(website_url="http://spam.example")), {})
        self.assertFalse(self.leads())

    def test_repeat_email_adds_a_communication_not_a_lead(self):
        first = contact_lead.submit_contact(self.data())["name"]
        contact_lead.submit_contact(self.data(remark="One more question"))
        self.assertEqual(self.leads(), [first])
        content = frappe.get_all("Communication", {"reference_doctype": "Lead", "reference_name": first},
                                 pluck="content")
        self.assertEqual(content, ["One more question"])

    def test_territory_from_country(self):
        def known(*names):
            return lambda doctype, name=None: doctype == "Territory" and name in names

        with patch.object(frappe.db, "exists", side_effect=known("India", "Exports", "Germany")):
            self.assertEqual(contact_lead.territory_for_country("India"), "India")
            self.assertEqual(contact_lead.territory_for_country("Germany"), "Germany")
            self.assertEqual(contact_lead.territory_for_country("Chile"), "Exports")
        with patch.object(frappe.db, "exists", side_effect=known()):
            self.assertEqual(contact_lead.territory_for_country("Chile"), frappe.db.get_default("territory"))

    def test_lead_failure_gives_a_friendly_error_and_a_log(self):
        with patch.object(frappe, "log_error") as log:
            with self.assertRaises(frappe.ValidationError):
                contact_lead.submit_contact(self.data(company_name=""))
        log.assert_called_once()
        self.assertEqual(log.call_args[0][1], "Contact Form Lead")


class TestContactFormBots(FrappeTestCase):
    def setUp(self):
        for target in (patch.object(contact_lead, "get_setting", return_value="site-key"),
                       patch.object(contact_lead, "get_decrypted_password", return_value="secret")):
            target.start()
            self.addCleanup(target.stop)

    def reply(self, success):
        return Mock(json=Mock(return_value={"success": success}))

    def test_missing_or_failed_token_stops_the_form(self):
        with self.assertRaises(frappe.ValidationError):
            contact_lead.verify_turnstile("")
        with patch.object(contact_lead.requests, "post", return_value=self.reply(False)):
            with self.assertRaises(frappe.ValidationError):
                contact_lead.verify_turnstile("token")

    def test_passed_token_goes_on(self):
        with patch.object(contact_lead.requests, "post", return_value=self.reply(True)) as post:
            contact_lead.verify_turnstile("token")
        self.assertEqual(post.call_args[1]["data"]["response"], "token")

    def test_cloudflare_down_does_not_lose_the_lead(self):
        error = contact_lead.requests.ConnectionError()
        with patch.object(contact_lead.requests, "post", side_effect=error), patch.object(frappe, "log_error"):
            contact_lead.verify_turnstile("token")

    def test_no_keys_skips_the_check(self):
        with patch.object(contact_lead, "get_setting", return_value=""):
            contact_lead.verify_turnstile("")


class TestContactFormSetup(FrappeTestCase):
    def test_every_mandatory_lead_field_has_a_value(self):
        """Make a Lead field mandatory and this fails until the form asks for it or WEB_LEAD_DEFAULTS has a value"""
        self.assertEqual(contact_lead.get_uncovered_required_fields(), [])

    def test_uncovered_field_is_found(self):
        df = frappe._dict(fieldname="_test_new_required", fieldtype="Data", reqd=1, default=None)
        self.assertFalse(contact_lead.is_covered(df))
        df.fieldname = "requirement"
        self.assertTrue(contact_lead.is_covered(df))

    def test_new_mandatory_field_warns_in_the_desk(self):
        field = frappe._dict(doctype="Custom Field", dt="Lead", fieldname="_test_new_required", fieldtype="Data",
                             reqd=1, default=None)
        with patch.object(frappe, "msgprint") as msgprint:
            contact_lead.warn_new_required_field(field)
            msgprint.assert_called_once()
            msgprint.reset_mock()
            field.dt = "Item"
            contact_lead.warn_new_required_field(field)
            msgprint.assert_not_called()

    def test_contact_redirects_to_contact_us(self):
        frappe.cache().hdel("website_redirects", "contact")
        with self.assertRaises(frappe.Redirect):
            resolve_redirect("contact")
        self.assertEqual(frappe.flags.redirect_location, "/contact-us")
        self.assertIsNone(resolve_redirect("contact-us"))

    def test_other_web_forms_use_frappes_accept(self):
        with patch.object(contact_lead, "core_accept", return_value="core") as core:
            self.assertEqual(contact_lead.accept.__wrapped__("issues", "{}"), "core")
        core.assert_called_once_with("issues", "{}", False)

    def test_old_endpoint_asks_for_the_form(self):
        with self.assertRaises(frappe.ValidationError):
            contact_lead.send_message("a@example.com", "hi")

    def test_every_form_field_is_a_lead_field(self):
        meta = frappe.get_meta("Lead")
        for fieldname in contact_lead.get_form_fieldnames():
            self.assertTrue(meta.has_field(fieldname), fieldname)
