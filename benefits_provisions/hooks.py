app_name = "benefits_provisions"
app_title = "Benefits and Provisions"
app_publisher = "Ammar Yasser"
app_description = "Leave pay, end of service settlements and monthly provisions for Frappe HR (v15 and v16)"
app_email = ""
app_license = "mit"

required_apps = ["frappe/erpnext", "frappe/hrms"]

add_to_apps_screen = [
	{
		"name": "benefits_provisions",
		"logo": "/assets/benefits_provisions/images/logo.svg",
		"title": "Benefits and Provisions",
		"route": "/app/benefits-and-provisions",
	}
]

app_include_js = "/assets/benefits_provisions/js/provisions_form.js"

before_install = "benefits_provisions.setup.install.before_install"
after_install = "benefits_provisions.setup.install.after_install"
after_migrate = "benefits_provisions.setup.install.after_migrate"

scheduler_events = {
	"daily": ["benefits_provisions.benefits_and_provisions.doctype.provision_run.provision_run.create_due_drafts"],
}
