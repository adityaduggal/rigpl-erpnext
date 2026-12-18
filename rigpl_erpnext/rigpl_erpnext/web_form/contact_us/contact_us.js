// The contact form (#351): the phone keyboards, the check against bots, and the details of the company
frappe.ready(function () {
	const TURNSTILE_SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js";
	let token = "";

	// Frappe makes the fields after this script runs, so the work on the page starts in after_load
	frappe.web_form.after_load = function () {
		// A phone shows the dial pad for the mobile number (it has the + key) and the email keyboard for the email
		set_keyboard("mobile_no", { type: "tel", inputmode: "tel", autocomplete: "tel" });
		set_keyboard("email_id", { inputmode: "email", autocomplete: "email" });
		add_honeypot();
		frappe.call({
			method: "rigpl_erpnext.website_rigpl.contact_lead.get_page_config",
			callback: function (response) {
				const config = response.message || {};
				add_company_details(config);
				if (config.site_key) add_turnstile(config.site_key);
			},
		});
	};

	// The server needs the token and the hidden field with the data of the form
	frappe.web_form.validate = function () {
		frappe.web_form.doc.turnstile_token = token;
		frappe.web_form.doc.website_url = $("#contact-us-website-url").val() || "";
		return true;
	};

	// Frappe shows the message of the form and goes on only when the visitor clicks. So we go on to the
	// success page after the visitor has read the message.
	frappe.web_form.after_save = function () {
		const url = frappe.web_form.success_url;
		if (url)
			setTimeout(function () {
				window.location.href = url;
			}, 3000);
	};

	function set_keyboard(fieldname, attributes) {
		const field = frappe.web_form.fields_dict[fieldname];
		if (field && field.$input) field.$input.attr(attributes);
	}

	function add_honeypot() {
		// People do not see this field. A bot that fills each field does, and the server drops its form.
		$(".web-form-wrapper")
			.first()
			.append(
				'<div style="position:absolute;left:-9999px" aria-hidden="true">' +
					'<input type="text" id="contact-us-website-url" tabindex="-1" autocomplete="off"></div>'
			);
	}

	function add_turnstile(site_key) {
		$(".web-form-footer").first().before('<div id="contact-us-turnstile" class="mb-3"></div>');
		const script = document.createElement("script");
		script.src = TURNSTILE_SCRIPT;
		script.async = true;
		script.onload = function () {
			window.turnstile.render("#contact-us-turnstile", {
				sitekey: site_key,
				callback: function (value) {
					token = value;
				},
				"expired-callback": function () {
					token = "";
				},
			});
		};
		document.head.appendChild(script);
	}

	function add_company_details(config) {
		if (!config.address && !config.introduction) return;
		// The text of Contact Us Settings is HTML that the staff wrote. The address is escaped on the server.
		$(".web-form-footer")
			.first()
			.parent()
			.after(
				'<div class="contact-us-details container my-5">' +
					(config.introduction || "") +
					'<p class="mt-3">' +
					(config.address || "") +
					"</p></div>"
			);
	}
});
