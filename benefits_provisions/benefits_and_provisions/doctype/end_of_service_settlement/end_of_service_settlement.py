# Copyright (c) 2026, Ammar Yasser and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

from benefits_provisions.benefits_and_provisions import utils as u

NO_AWARD = "Dismissal under Article 80"


class EndofServiceSettlement(Document):
	def validate(self):
		self.calculate()
		for amount, account in (("advances_to_deduct", "advance_account"), ("other_dues", "other_dues_account"), ("other_deductions", "other_deductions_account")):
			if flt(self.get(amount)) and not self.get(account):
				frappe.throw(_("Choose the account for {0}.").format(_(self.meta.get_label(amount))))

	def calculate(self):
		e = frappe.db.get_value("Employee", self.employee, ["company", "date_of_joining"], as_dict=True)
		if getdate(self.last_working_date) < getdate(e.date_of_joining):
			frappe.throw(_("The last working date is before the joining date."))
		pt = u.get_provision_type(e.company, u.EOS)
		if not pt:
			frappe.throw(_("Create an enabled Provision Type with the basis {0} first.").format(u.EOS))
		s = u.latest_assignment(self.employee, self.last_working_date)
		if not s:
			frappe.throw(_("No submitted salary structure assignment found for {0} on {1}.").format(self.employee, self.last_working_date))
		if not self.wage_components:
			self.set("wage_components", u.copy_components(pt.wage_components))
		u.set_component_amounts(self, s)
		self.update({"company": e.company, "provision_type": pt.name, "joining_date": e.date_of_joining, "is_direct": u.is_direct(pt, s),
			"posting_date": self.posting_date or self.last_working_date})
		self.monthly_wage = u.wage_of(s, self.wage_components)
		self.service_days = u.service_days(self.joining_date, self.last_working_date)
		years = self.service_days / 365
		self.service_years = flt(years, 3)
		fraction, note = 1, _("Full award.")
		if self.reason == "Resignation":
			if years < 2:
				fraction, note = 0, _("Resignation before 2 years of service: no award (Article 85).")
			elif years < 5:
				fraction, note = 1 / 3, _("Resignation after 2 to less than 5 years: one third of the award (Article 85).")
			elif years < 10:
				fraction, note = 2 / 3, _("Resignation after 5 to less than 10 years: two thirds of the award (Article 85).")
			else:
				note = _("Resignation after 10 years or more: full award (Article 85).")
		elif self.reason == NO_AWARD:
			fraction, note = 0, _("Dismissal under Article 80: no award.")
		full = u.eos_months(years) * self.monthly_wage
		self.full_award, self.award_percent, self.award = u.r2(full), flt(fraction * 100, 2), u.r2(full * fraction)
		if not cint(self.edit_leave_days):
			lt = u.get_provision_type(e.company, u.LEAVE)
			self.unused_leave_days = flt(max(u.leave_balance(self.employee, self.last_working_date, u.leave_types(lt)), 0), 3)
		self.leave_encashment = u.r2(flt(self.unused_leave_days) * self.monthly_wage / 30)
		self.net_settlement = u.r2(self.award + self.leave_encashment + flt(self.other_dues) - flt(self.advances_to_deduct) - flt(self.other_deductions))
		self.calc_notes = " ".join([_("Article 84: half a month of wage per year for the first 5 years, then one month per year."), note, _("Leave = days x wage / 30.")])

	def before_submit(self):
		other = frappe.db.get_value("End of Service Settlement", {"employee": self.employee, "docstatus": 1, "name": ("!=", self.name)})
		if other:
			frappe.throw(_("{0} already settles this employee.").format(other))
		if flt(self.net_settlement) < 0:
			frappe.throw(_("The net settlement is negative. Reduce the deductions or recover the difference separately."))

	def on_submit(self):
		pt = frappe.get_doc("Provision Type", self.provision_type)
		lt = u.get_provision_type(self.company, u.LEAVE)
		if flt(self.leave_encashment) and not lt:
			frappe.throw(_("Create an enabled Provision Type with the basis {0} first.").format(u.LEAVE))
		payable = frappe.get_cached_value("Company", self.company, "default_payroll_payable_account")
		if not payable:
			frappe.throw(_("Set the default payroll payable account in company {0}.").format(self.company))
		cc = u.employee_cost_center(self.employee, pt.cost_center)
		lines = []
		for ptype, amount in ((pt, self.award), (lt, self.leave_encashment)):
			if flt(amount):
				used = u.from_provision(amount, u.booked_balances(ptype.provision_account, self.posting_date).by.get(self.employee))
				lines += [u.line(ptype.provision_account, used, cc, self.employee), u.line(u.expense_account(ptype, self.is_direct), flt(amount) - used, cc)]
		lines += [u.line(self.other_dues_account, flt(self.other_dues), cc), u.line(self.advance_account, -flt(self.advances_to_deduct), cc, self.employee),
			u.line(self.other_deductions_account, -flt(self.other_deductions), cc), u.line(payable, -flt(self.net_settlement), cc, self.employee)]
		values = {"journal_entry": u.make_journal_entry(self.company, self.posting_date, self.name, f"End of service settlement {self.name} - {self.employee_name}", lines)}
		if self.bank_account and flt(self.net_settlement) > 0:
			values["payment_entry"] = u.make_journal_entry(self.company, self.posting_date, self.name + "-PAY", f"Payment of end of service settlement {self.name} - {self.employee_name}",
				[u.line(payable, self.net_settlement, cc, self.employee), u.line(self.bank_account, -flt(self.net_settlement), cc)])
		self.db_set(values)

	def on_cancel(self):
		u.release_journal_entries(self, ["payment_entry", "journal_entry"])
