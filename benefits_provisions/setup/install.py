# Copyright (c) 2026, Ammar Yasser and contributors
# For license information, please see license.txt

import frappe

DOCTYPES = ("Provision Type", "Provision Run", "Provision Run Detail", "Provision Wage Component", "Leave Pay", "End of Service Settlement")
MODULE = "Benefits and Provisions"


def before_install():
	"""Take over DocTypes of the same name created from the desk (custom DocTypes) so their records are kept."""
	for name in DOCTYPES:
		if frappe.db.exists("DocType", name) and frappe.db.get_value("DocType", name, "custom"):
			frappe.db.set_value("DocType", name, {"custom": 0, "module": MODULE}, update_modified=False)
	for script in frappe.get_all("Client Script", filters={"dt": ("in", DOCTYPES)}, pluck="name"):
		frappe.delete_doc("Client Script", script, ignore_permissions=True, force=True)
	if frappe.db.exists("Workspace", MODULE) and frappe.db.get_value("Workspace", MODULE, "module") != MODULE:
		frappe.delete_doc("Workspace", MODULE, ignore_permissions=True, force=True)


def after_install():
	after_migrate()
	if not frappe.db.exists("Salary Component", "Leave Pay Deduction"):
		frappe.get_doc({"doctype": "Salary Component", "salary_component": "Leave Pay Deduction", "salary_component_abbr": "LPD",
			"type": "Deduction", "depends_on_payment_days": 0, "remove_if_zero_valued": 1,
			"description": "Salary of leave days already paid through Leave Pay."}).insert(ignore_permissions=True)


def after_migrate():
	"""Give every employee Provision Type its wage components (also maps the old include_* tick boxes)."""
	from benefits_provisions.benefits_and_provisions.utils import EMPLOYEE_BASES, NOT_WAGE, default_wage_components

	# totals such as CTC / Annual Gross Earning (v16) are never part of the monthly wage
	frappe.db.delete("Provision Wage Component", {"parenttype": "Provision Type", "fieldname": ("in", list(NOT_WAGE))})

	legacy = {k: frappe.db.has_column("Provision Type", k) for k in ("include_basic", "include_housing", "include_transport", "include_other")}
	for name in frappe.get_all("Provision Type", filters={"basis": ("in", EMPLOYEE_BASES)}, pluck="name"):
		doc = frappe.get_doc("Provision Type", name)
		if doc.wage_components:
			continue
		rows = default_wage_components()
		old = {k: frappe.db.get_value("Provision Type", name, k) for k, has in legacy.items() if has}
		for row in rows:
			key = ("include_basic" if row["fieldname"] == "base" else "include_housing" if "housing" in row["fieldname"]
				else "include_transport" if "transport" in row["fieldname"] else "include_other")
			if key in old:
				row["include"] = 1 if old[key] else 0
		doc.set("wage_components", rows)
		doc.flags.ignore_permissions = True
		doc.save()
