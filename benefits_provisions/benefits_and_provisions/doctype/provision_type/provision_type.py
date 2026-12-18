# Copyright (c) 2026, Ammar Yasser and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from benefits_provisions.benefits_and_provisions.utils import EMPLOYEE_BASES, default_wage_components


class ProvisionType(Document):
	def validate(self):
		if self.basis in EMPLOYEE_BASES and not self.wage_components:
			self.set("wage_components", default_wage_components())
		if self.basis in ("Fixed Amount per Month", "Annual Amount Spread Monthly") and not flt(self.amount):
			frappe.throw(_("Enter the amount."))
		if self.basis in ("Percentage of Account Balance", "Percentage of Account Movement") and (not flt(self.percent) or not self.base_account):
			frappe.throw(_("Enter the percentage and the base account."))
		if self.expense_account == self.provision_account:
			frappe.throw(_("The expense account and the provision account must be different."))
		for field in ("expense_account", "direct_expense_account", "provision_account", "base_account"):
			account = self.get(field)
			if account and frappe.db.get_value("Account", account, "company") != self.company:
				frappe.throw(_("{0} does not belong to company {1}.").format(account, self.company))
