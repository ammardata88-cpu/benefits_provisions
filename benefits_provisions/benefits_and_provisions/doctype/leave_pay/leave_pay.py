# Copyright (c) 2026, Ammar Yasser and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

from benefits_provisions.benefits_and_provisions import utils as u


class LeavePay(Document):
	def validate(self):
		self.calculate()

	def calculate(self):
		la = frappe.get_doc("Leave Application", self.leave_application)
		if la.docstatus != 1 or la.status != "Approved":
			frappe.throw(_("The leave application must be approved and submitted."))
		if la.employee != self.employee:
			frappe.throw(_("This leave application belongs to another employee."))
		pt = u.get_provision_type(la.company, u.LEAVE)
		if not pt:
			frappe.throw(_("Create an enabled Provision Type with the basis {0} first.").format(u.LEAVE))
		s = u.latest_assignment(self.employee, la.from_date)
		if not s:
			frappe.throw(_("No submitted salary structure assignment found for {0} on {1}.").format(self.employee, la.from_date))
		if not self.wage_components:
			self.set("wage_components", u.copy_components(pt.wage_components))
		u.set_component_amounts(self, s)
		self.update({"company": la.company, "provision_type": pt.name, "leave_type": la.leave_type, "from_date": la.from_date,
			"to_date": la.to_date, "leave_days": la.total_leave_days, "is_direct": u.is_direct(pt, s)})
		self.monthly_wage = u.wage_of(s, self.wage_components)
		self.daily_wage = u.r2(self.monthly_wage / 30)
		self.leave_pay = u.r2(self.monthly_wage / 30 * flt(self.leave_days))
		self.net_payable = u.r2(self.leave_pay - flt(self.advances_to_deduct))
		if self.net_payable < 0:
			frappe.throw(_("Advances to deduct are more than the leave pay."))
		if flt(self.advances_to_deduct) and not self.advance_account:
			frappe.throw(_("Choose the advance account."))
		self.payroll_deduction, self.payroll_note = 0, ""
		if cint(self.stop_salary):
			months = self.payroll_months(s)
			self.payroll_deduction = u.r2(sum(m.amount for m in months))
			notes = [f"{m.month}: {m.days} " + _("days") + f" = {m.amount}" for m in months]
			for slip in self.salary_slips(months):
				notes.append(_("WARNING: salary slip {0} for {1} is already submitted.").format(slip.name, slip.month) if slip.docstatus == 1
					else _("Draft salary slip {0} for {1} must be saved again after this document is submitted.").format(slip.name, slip.month))
			self.payroll_note = "\n".join(notes)

	def payroll_months(self, assignment):
		"""Salary of the leave days to take out of each monthly slip."""
		calendar = u.service_days(self.from_date, self.to_date)
		factor = min(1, flt(self.leave_days) / calendar) if calendar else 0
		paid = u.wage_of(assignment, self.wage_components, payroll_only=True)
		out = []
		for start, end in u.month_slices(self.from_date, self.to_date):
			days = u.service_days(start, end) * factor
			out.append(frappe._dict(month=start.strftime("%Y-%m"), date=end, days=flt(days, 2), amount=min(u.r2(paid / 30 * days), paid)))
		return out

	def salary_slips(self, months):
		out = []
		for m in months:
			slip = frappe.get_all("Salary Slip", filters={"employee": self.employee, "docstatus": ("<", 2), "start_date": ("<=", m.date), "end_date": (">=", m.date)},
				fields=["name", "docstatus"], limit=1)
			if slip:
				out.append(frappe._dict(slip[0], month=m.month))
		return out

	def deduction_component(self):
		pt = frappe.get_doc("Provision Type", self.provision_type)
		return pt.direct_payroll_component if self.is_direct and pt.direct_payroll_component else pt.payroll_component

	def before_submit(self):
		other = frappe.db.get_value("Leave Pay", {"leave_application": self.leave_application, "docstatus": 1, "name": ("!=", self.name)})
		if other:
			frappe.throw(_("{0} already pays this leave application.").format(other))
		if not cint(self.stop_salary):
			return
		if not self.deduction_component():
			frappe.throw(_("Choose the payroll deduction component in Provision Type {0}.").format(self.provision_type))
		done = [s for s in self.salary_slips(self.payroll_months(u.latest_assignment(self.employee, self.from_date))) if s.docstatus == 1]
		if done:
			frappe.throw(_("Salary slip {0} for {1} is already submitted, so these leave days were already paid. Cancel the slip first, or untick 'Do Not Pay These Days in the Monthly Salary'.").format(done[0].name, done[0].month))

	def on_submit(self):
		pt = frappe.get_doc("Provision Type", self.provision_type)
		payable = frappe.get_cached_value("Company", self.company, "default_payroll_payable_account")
		if not payable:
			frappe.throw(_("Set the default payroll payable account in company {0}.").format(self.company))
		cc = u.employee_cost_center(self.employee, pt.cost_center)
		used = u.from_provision(self.leave_pay, u.booked_balances(pt.provision_account, self.posting_date).by.get(self.employee))
		lines = [u.line(pt.provision_account, used, cc, self.employee), u.line(u.expense_account(pt, self.is_direct), flt(self.leave_pay) - used, cc),
			u.line(self.advance_account, -flt(self.advances_to_deduct), cc, self.employee), u.line(payable, -flt(self.net_payable), cc, self.employee)]
		values = {"journal_entry": u.make_journal_entry(self.company, self.posting_date, self.name,
			f"Leave pay {self.name} - {self.employee_name} {self.from_date} : {self.to_date}", lines)}
		if self.bank_account and flt(self.net_payable):
			values["payment_entry"] = u.make_journal_entry(self.company, self.posting_date, self.name + "-PAY", f"Payment of leave pay {self.name} - {self.employee_name}",
				[u.line(payable, self.net_payable, cc, self.employee), u.line(self.bank_account, -flt(self.net_payable), cc)])
		if cint(self.stop_salary):
			values["additional_salaries"] = ", ".join(self.make_payroll_deductions())
		self.db_set(values)

	def make_payroll_deductions(self):
		component, currency = self.deduction_component(), frappe.get_cached_value("Company", self.company, "default_currency")
		names = []
		for m in self.payroll_months(u.latest_assignment(self.employee, self.from_date)):
			if not m.amount:
				continue
			ad = frappe.get_doc({"doctype": "Additional Salary", "employee": self.employee, "company": self.company, "currency": currency,
				"salary_component": component, "type": "Deduction", "amount": m.amount, "payroll_date": m.date,
				"overwrite_salary_structure_amount": 0, "ref_doctype": "Leave Pay", "ref_docname": self.name})
			ad.flags.ignore_permissions = True
			ad.insert()
			ad.submit()
			names.append(ad.name)
		return names

	def on_cancel(self):
		ads = frappe.get_all("Additional Salary", filters={"ref_doctype": "Leave Pay", "ref_docname": self.name, "docstatus": 1}, fields=["name", "payroll_date"])
		for ad in ads:
			if frappe.db.exists("Salary Slip", {"employee": self.employee, "docstatus": 1, "start_date": ("<=", ad.payroll_date), "end_date": (">=", ad.payroll_date)}):
				frappe.throw(_("A submitted salary slip already used deduction {0}. Cancel the slip first.").format(ad.name))
		for ad in ads:
			doc = frappe.get_doc("Additional Salary", ad.name)
			doc.flags.ignore_permissions = True
			doc.cancel()
		u.release_journal_entries(self, ["payment_entry", "journal_entry"])
