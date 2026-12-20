"""
The contact form on /contact-us (#351). One server path makes the Lead for the Web Form `contact-us`:
the visitor sees plain messages, a mandatory field with a default never stops a Lead, and a Lead that
fails to save leaves an Error Log. Bots meet a Cloudflare Turnstile check, a honeypot and a rate limit.
"""

from __future__ import annotations

import json
from typing import Optional

import frappe
import requests
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import escape_html, validate_email_address
from frappe.utils.password import get_decrypted_password
from frappe.website.doctype.web_form.web_form import accept as core_accept
from rohit_common.utils.email_utils import single_email_validations
from rohit_common.utils.phone_utils import single_phone_validations

from .settings import get_setting

WEB_FORM = "contact-us"
TURNSTILE_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
SUBMITS_PER_HOUR = 5
OTHER_FORMS_PER_HOUR = 1000  # Frappe's own limit for a Web Form is 5 each minute

# A mandatory Lead field that the form does not ask for gets its value from here, or from `derived`
WEB_LEAD_DEFAULTS = {"source": "Website", "naming_series": "LEAD", "requirement": 1000, "status": "Open"}
# Values that the server works out from the form
DERIVED_FIELDS = ("territory",)
# Keys that the page script adds to the form data
TOKEN_KEY = "turnstile_token"
HONEYPOT_KEY = "website_url"
LAYOUT_FIELDS = ("Section Break", "Column Break", "Tab Break", "HTML", "Button")


def get_submit_limit() -> int:
	return SUBMITS_PER_HOUR if frappe.form_dict.get("web_form") == WEB_FORM else OTHER_FORMS_PER_HOUR


@frappe.whitelist(allow_guest=True)
@rate_limit(key="web_form", limit=get_submit_limit, seconds=3600)
def accept(web_form, data, for_payment=False):
	"""The Web Form `contact-us` goes through `submit_contact`, any other form through Frappe's `accept`."""
	if web_form != WEB_FORM:
		return core_accept(web_form, data, for_payment)
	return submit_contact(frappe._dict(frappe.parse_json(data)))


@frappe.whitelist(allow_guest=True)
def send_message(sender=None, message=None, subject=None):
	"""The old /contact page posted here. It needs the form on /contact-us for the fields of a Lead."""
	frappe.throw(_("Please use the contact form at /contact-us."))


@frappe.whitelist(allow_guest=True)
def get_page_config() -> dict:
	"""What the script of the form needs: the Turnstile site key and the details of the company."""
	settings = frappe.get_cached_doc("Contact Us Settings")
	return {
		"site_key": get_setting("turnstile_site_key") or "",
		"introduction": settings.introduction or "",
		"address": get_address_html(settings),
	}


def get_address_html(settings) -> str:
	lines = [settings.address_title, settings.address_line1, settings.address_line2]
	city = ", ".join(filter(None, [settings.city, settings.state, settings.pincode]))
	lines += [city, settings.country, settings.phone, settings.email_id]
	return "<br>".join(escape_html(line) for line in lines if line)


def submit_contact(data: frappe._dict) -> dict:
	if data.get(HONEYPOT_KEY):
		# A bot filled the hidden field. It sees the same answer as a visitor.
		return {}
	verify_turnstile(data.get(TOKEN_KEY))
	email = get_valid_email(data.get("email_id"))
	country = get_country(data.get("country"))
	mobile = get_valid_mobile(data.get("mobile_no"), country)

	existing = find_party(email)
	if existing:
		add_message_to_party(existing, email, data)
		return {}
	return {"doctype": "Lead", "name": make_lead(data, email, mobile, country).name}


def verify_turnstile(token: Optional[str]) -> None:
	"""Nothing is checked until the site key and the secret key are in RIGPL Settings."""
	secret = get_decrypted_password(
		"RIGPL Settings", "RIGPL Settings", "turnstile_secret_key", raise_exception=False
	)
	if not (get_setting("turnstile_site_key") and secret):
		return
	if not token:
		frappe.throw(_("Please confirm that you are not a robot."))
	try:
		reply = requests.post(
			TURNSTILE_URL,
			data={"secret": secret, "response": token, "remoteip": frappe.local.request_ip},
			timeout=10,
		)
		passed = reply.json().get("success")
	except (requests.RequestException, ValueError) as error:
		# Cloudflare is down: keep the honeypot and the rate limit, and do not lose the lead
		frappe.log_error(f"Turnstile check failed: {type(error).__name__}", "Contact Form Turnstile")
		return
	if not passed:
		frappe.throw(_("Please confirm that you are not a robot."))


def get_valid_email(email: Optional[str]) -> str:
	message = _("Please check your email address.")
	valid = validate_email_address(email or "", throw=False)
	if not valid:
		frappe.throw(message)
	# Bouncify answers with an empty email when it cannot be delivered
	checked = single_email_validations(valid, backend=False)
	frappe.clear_messages()
	if not checked:
		frappe.throw(message)
	return checked


def get_country(country: Optional[str]) -> str:
	if not (country and frappe.db.exists("Country", country)):
		frappe.throw(_("Please select your country."))
	return country


def get_valid_mobile(mobile: Optional[str], country: str) -> str:
	message = _("Please check your mobile number. Add the country code, for example +91 98765 43210.")
	code = frappe.db.get_value("Country", country, "code")
	result = single_phone_validations(mobile or "", (code or "").upper(), backend=False)
	frappe.clear_messages()
	# phone_validation 0 is a number that is not possible, 2 is possible but not valid
	if not result.get("phone") or result.get("phone_validation") == 0:
		frappe.throw(message)
	return result.phone


def territory_for_country(country: str) -> str:
	"""India, a Territory with the name of the country, else Exports. The sales team sets the region."""
	group = "India" if country == "India" else "Exports"
	for name in (country, group):
		if frappe.db.exists("Territory", name):
			return name
	return frappe.db.get_default("territory")


def find_party(email: str) -> Optional[dict]:
	"""A Customer through its Contact, else a Lead, with the same email."""
	customer = frappe.db.sql(
		"""select dl.link_name from `tabDynamic Link` dl
        join `tabContact Email` ce on ce.parent = dl.parent and dl.parenttype = 'Contact'
        where dl.link_doctype = 'Customer' and ce.email_id = %s limit 1""",
		email,
	)
	if customer:
		return {"doctype": "Customer", "name": customer[0][0]}
	lead = frappe.db.get_value("Lead", {"email_id": email})
	return {"doctype": "Lead", "name": lead} if lead else None


def add_message_to_party(party: dict, email: str, data: frappe._dict) -> None:
	"""The visitor is known, so the message goes to the timeline of the Customer or the Lead."""
	frappe.get_doc(
		{
			"doctype": "Communication",
			# A Communication would end the open follow-ups of the party (validations/communication.py)
			"communication_type": "Automated Message",
			"communication_medium": "Email",
			"sent_or_received": "Received",
			"subject": _("Website contact form"),
			"sender": email,
			"content": escape_html(data.get("remark") or ""),
			"reference_doctype": party["doctype"],
			"reference_name": party["name"],
		}
	).insert(ignore_permissions=True)


def make_lead(data: frappe._dict, email: str, mobile: str, country: str):
	values = {
		"doctype": "Lead",
		"lead_name": data.get("lead_name"),
		"company_name": data.get("company_name"),
		"email_id": email,
		"mobile_no": mobile,
		"country": country,
		"city": data.get("city"),
		"territory": territory_for_country(country),
	}
	values.update(get_designation_values(data))
	for fieldname, default in WEB_LEAD_DEFAULTS.items():
		values.setdefault(fieldname, default)
	lead = frappe.get_doc(values)
	try:
		lead.insert(ignore_permissions=True)
	except frappe.ValidationError:
		# includes MandatoryError. Keep the cause for the admin and give the visitor a plain message.
		frappe.db.rollback()
		frappe.log_error(
			frappe.get_traceback() + "\n\n" + json.dumps(values, default=str), "Contact Form Lead"
		)
		frappe.db.commit()
		email_id = frappe.db.get_single_value("Contact Us Settings", "email_id") or ""
		frappe.throw(_("We could not save your request. Please email {0}.").format(email_id))
	# The hooks of a new Lead, for example a Notification that cannot send, must not show to the visitor
	frappe.clear_messages()
	return lead


def get_designation_values(data: frappe._dict) -> dict:
	"""A name from the Designation master is linked. Other text is part of the remark, so website
	visitors do not make master rows."""
	remark = data.get("remark") or ""
	designation = (data.get("designation") or "").strip()
	if designation and not frappe.db.exists("Designation", designation):
		remark = f"{remark}\n\nDesignation: {designation}".strip()
		designation = ""
	return {"remark": remark, "designation": designation}


def get_form_fieldnames() -> list[str]:
	"""The fields that the Web Form `contact-us` asks for, as exported in the app."""
	path = frappe.get_app_path("rigpl_erpnext", "rigpl_erpnext", "web_form", "contact_us", "contact_us.json")
	with open(path) as handle:
		fields = json.load(handle)["web_form_fields"]
	return [field["fieldname"] for field in fields if field["fieldname"]]


def is_covered(df) -> bool:
	"""The form, the defaults or the server give a value to this Lead field."""
	return (
		df.fieldname in get_form_fieldnames()
		or df.fieldname in WEB_LEAD_DEFAULTS
		or df.fieldname in DERIVED_FIELDS
		or bool(df.default)
		or df.fieldtype in LAYOUT_FIELDS
	)


def get_uncovered_required_fields() -> list[str]:
	"""Mandatory Lead fields that a visitor cannot fill and that have no default."""
	meta = frappe.get_meta("Lead")
	return [df.fieldname for df in meta.fields if df.reqd and not is_covered(df)]


def warn_new_required_field(doc, method=None) -> None:
	"""A desk warning when a Lead field becomes mandatory and the website form does not cover it."""
	if doc.doctype == "Property Setter":
		doctype, is_required = doc.doc_type, doc.property == "reqd" and doc.value == "1"
		df = frappe.get_meta("Lead").get_field(doc.field_name)
	else:
		# the meta of Lead does not have a new Custom Field yet, but the Custom Field has the same properties
		doctype, is_required, df = doc.dt, doc.reqd, doc
	if doctype != "Lead" or not is_required:
		return
	if df and not is_covered(df):
		frappe.msgprint(
			_(
				"The website contact form does not ask for {0}. Add a value for it to WEB_LEAD_DEFAULTS in contact_lead.py."
			).format(df.fieldname),
			indicator="orange",
		)
