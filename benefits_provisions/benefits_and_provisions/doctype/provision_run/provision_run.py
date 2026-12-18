# Copyright (c) 2026, Ammar Yasser and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_months, flt, getdate

from benefits_provisions.benefits_and_provisions import utils as u


class ProvisionRun(Document):
	def validate(self):
		self.calculate()

	def calculate(self):
		pt = frappe.get_doc("Provision Type", self.provision_type)
		if getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("The period end date is before its start date."))
		self.company, self.basis = pt.company, pt.basis
		self.posting_date = self.posting_date or self.to_date
		if pt.basis not in u.EMPLOYEE_BASES:
			self.run_type = "Periodic Accrual"
		booked = u.booked_balances(pt.provision_account, self.to_date)
		self.set("details", [])
		notes = []
		if pt.basis in u.EMPLOYEE_BASES:
			self.calculate_employees(pt, booked, notes)
		else:
			self.calculate_general(pt, booked, notes)
		self.calc_notes = "\n".join(notes)

	def calculate_employees(self, pt, booked, notes):
		eos = pt.basis == u.EOS
		to_date = getdate(self.to_date)
		employees = frappe.get_all("Employee", filters={"company": pt.company, "date_of_joining": ("<=", to_date)},
			fields=["name", "employee_name", "status", "date_of_joining", "relieving_date", "payroll_cost_center"], order_by="name asc")
		assignments = u.latest_assignments(to_date, company=pt.company)
		settled = set(frappe.get_all("End of Service Settlement", filters={"docstatus": 1, "company": pt.company}, pluck="employee"))
		types = [] if eos else u.leave_types(pt)
		skipped = []
		for e in employees:
			s, old = assignments.get(e.name), u.r2(booked.by.get(e.name))
			left = e.name in settled or (e.relieving_date and getdate(e.relieving_date) <= to_date)
			if (left or e.status != "Active") and not old:
				continue
			wage, units, required = 0, 0, 0
			if left or e.status == "Left":
				required = 0 if e.name in settled else old
				note = _("Settled: the remaining balance is released.") if e.name in settled else _("Left: balance kept until the End of Service Settlement.")
			elif not s:
				skipped.append(f"{e.name} {e.employee_name}")
				if not old:
					continue
				required, note = old, _("No salary structure assignment: not calculated.")
			else:
				wage = u.wage_of(s, pt.wage_components)
				if eos:
					years = u.service_days(e.date_of_joining, to_date) / 365
					units = flt(u.eos_months(years), 4)
					required = u.r2(u.eos_months(years) * wage)
					note = _("{0} years of service = {1} months of wage").format(flt(years, 3), units)
				else:
					units = flt(u.leave_balance(e.name, to_date, types), 3)
					required = u.r2(max(units, 0) * wage / 30)
					note = _("{0} days x wage / 30").format(units)
			if not required and not old:
				continue
			self.append("details", {"employee": e.name, "employee_name": e.employee_name, "cost_center": e.payroll_cost_center or pt.cost_center,
				"is_direct": u.is_direct(pt, s), "joining_date": e.date_of_joining, "monthly_wage": wage, "units": units,
				"required": required, "booked": old, "charge": u.r2(required - old), "remarks": note})
		total = lambda f: u.r2(sum(flt(r.get(f)) for r in self.details))
		self.employee_count = len(self.details)
		self.total_required, self.total_booked, self.total_charge = total("required"), total("booked"), total("charge")
		self.unallocated_balance = booked.none
		if self.run_type == "Opening Balance":
			notes.append(_("Opening balance: the amount already in the account without employee names is allocated to employees. Any shortfall goes to the opening difference account."))
		else:
			notes.append(_("Period charge = required balance at period end less the balance booked for each employee."))
			if abs(booked.none) > 0.005 and not self.has_opening():
				notes.append(_("WARNING: {0} in {1} has no employee name. Run an Opening Balance first, otherwise this amount is booked twice.").format(booked.none, pt.provision_account))
		if skipped:
			notes.append(_("Not calculated, no salary structure assignment: {0}").format(", ".join(skipped)))

	def calculate_general(self, pt, booked, notes):
		a, b = getdate(self.from_date), getdate(self.to_date)
		months = (b.year - a.year) * 12 + b.month - a.month + 1
		if pt.basis == "Fixed Amount per Month":
			charge = flt(pt.amount) * months
			notes.append(_("{0} x {1} month(s)").format(flt(pt.amount), months))
		elif pt.basis == "Annual Amount Spread Monthly":
			charge = flt(pt.amount) / 12 * months
			notes.append(_("{0} / 12 x {1} month(s)").format(flt(pt.amount), months))
		elif pt.basis == "Manual Amount":
			charge = flt(self.manual_amount)
			notes.append(_("Amount entered manually."))
		else:
			lft, rgt = frappe.db.get_value("Account", pt.base_account, ["lft", "rgt"])
			accounts = frappe.get_all("Account", filters={"company": pt.company, "lft": (">=", lft), "rgt": ("<=", rgt), "is_group": 0}, pluck="name")
			cond = " and posting_date >= %(from)s" if pt.basis == "Percentage of Account Movement" else ""
			value = abs(flt(frappe.db.sql(f"""select sum(debit - credit) from `tabGL Entry` where account in %(acc)s and is_cancelled = 0
				and posting_date <= %(to)s{cond}""", {"acc": tuple(accounts) or ("",), "to": b, "from": a})[0][0]))
			charge = value * flt(pt.percent) / 100
			if pt.basis == "Percentage of Account Balance":
				charge -= booked.total
			notes.append(_("{0}% of {1} in {2}").format(flt(pt.percent), u.r2(value), pt.base_account)
				+ (_(", less the balance already booked") if pt.basis == "Percentage of Account Balance" else ""))
		self.employee_count, self.unallocated_balance = 0, 0
		self.total_booked, self.total_charge = booked.total, u.r2(charge)
		self.total_required = u.r2(booked.total + charge)

	def has_opening(self):
		return frappe.db.exists("Provision Run", {"provision_type": self.provision_type, "run_type": "Opening Balance", "docstatus": 1, "name": ("!=", self.name)})

	def opening_split(self):
		from_old = u.from_provision(self.total_charge, self.unallocated_balance)
		return from_old, u.r2(flt(self.total_charge) - from_old)

	def before_submit(self):
		others = frappe.get_all("Provision Run", filters={"provision_type": self.provision_type, "docstatus": 1, "name": ("!=", self.name)},
			fields=["name", "from_date", "to_date", "run_type", "journal_entry", "total_charge"])
		for p in others:
			if p.run_type == self.run_type and getdate(p.from_date) <= getdate(self.to_date) and getdate(p.to_date) >= getdate(self.from_date):
				frappe.throw(_("{0} already covers this period.").format(p.name))
			if flt(p.total_charge) and (not p.journal_entry or frappe.db.get_value("Journal Entry", p.journal_entry, "docstatus") != 1):
				frappe.throw(_("The journal entry of {0} is not submitted yet. Submit it first, otherwise the same amount is booked twice.").format(p.name))
		if self.basis in u.EMPLOYEE_BASES:
			if self.run_type == "Opening Balance" and self.opening_split()[1] and not self.opening_contra_account:
				frappe.throw(_("Choose the opening difference account for {0}.").format(self.opening_split()[1]))
			if self.run_type == "Periodic Accrual" and abs(flt(self.unallocated_balance)) > 0.005 and not self.has_opening() and not self.allow_unallocated:
				frappe.throw(_("{0} in the provision account has no employee name, so it would be booked twice. Run an Opening Balance first, or tick 'Old Balance Is Handled Separately'.").format(self.unallocated_balance))

	def on_submit(self):
		pt = frappe.get_doc("Provision Type", self.provision_type)
		remark = f"{pt.provision_name} - {self.run_type} {self.from_date} : {self.to_date} - {self.name}"
		self.db_set("journal_entry", u.make_journal_entry(self.company, self.posting_date, self.name, remark, self.entry_lines(pt)))

	def entry_lines(self, pt):
		if self.basis not in u.EMPLOYEE_BASES:
			return [u.line(pt.expense_account, self.total_charge, pt.cost_center), u.line(pt.provision_account, -flt(self.total_charge), pt.cost_center)]
		lines, expense = [], {}
		for r in self.details:
			if not flt(r.charge, 2):
				continue
			cc = r.cost_center or pt.cost_center
			lines.append(u.line(pt.provision_account, -flt(r.charge), cc, r.employee))
			key = (u.expense_account(pt, r.is_direct), cc)
			expense[key] = flt(expense.get(key)) + flt(r.charge)
		if self.run_type == "Opening Balance":
			from_old, rest = self.opening_split()
			head = [u.line(pt.provision_account, from_old, pt.cost_center)]
			if rest:
				head.append(u.line(self.opening_contra_account, rest, pt.cost_center))
			return head + lines
		return [u.line(acc, amt, cc) for (acc, cc), amt in expense.items()] + lines

	def on_cancel(self):
		u.release_journal_entries(self, ["journal_entry"])


@frappe.whitelist()
def next_period(provision_type, run_type="Periodic Accrual"):
	pt = frappe.get_doc("Provision Type", provision_type)
	if run_type == "Opening Balance" and pt.basis in u.EMPLOYEE_BASES:
		end = add_days(getdate(pt.start_date), -1)
		start = end.replace(day=1)
	else:
		last = frappe.get_all("Provision Run", filters={"provision_type": pt.name, "run_type": "Periodic Accrual", "docstatus": ("<", 2)},
			fields=["to_date"], order_by="to_date desc", limit=1)
		start = add_days(getdate(last[0].to_date), 1) if last else getdate(pt.start_date)
		end = add_days(add_months(start, u.MONTHS.get(pt.frequency, 1)), -1)
	return {"company": pt.company, "basis": pt.basis, "from_date": start, "to_date": end, "posting_date": end}


def create_due_drafts():
	"""Daily: create the draft run of every period that has ended, for types set to create drafts automatically."""
	today = getdate()
	for name in frappe.get_all("Provision Type", filters={"enabled": 1, "auto_create": 1}, pluck="name"):
		try:
			for _i in range(12):
				p = next_period(name)
				if getdate(p["to_date"]) >= today:
					break
				doc = frappe.get_doc({"doctype": "Provision Run", "provision_type": name, "run_type": "Periodic Accrual",
					"from_date": p["from_date"], "to_date": p["to_date"], "posting_date": p["posting_date"], "remarks": _("Created automatically. Review and submit.")})
				doc.flags.ignore_permissions = True
				doc.insert()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Provision Run draft for {name}")
