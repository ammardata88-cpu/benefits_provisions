# Copyright (c) 2026, Ammar Yasser and contributors
# For license information, please see license.txt

"""Shared calculations for employee and general provisions."""

import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, get_last_day, getdate

EOS = "End of Service (Employees)"
LEAVE = "Annual Leave (Employees)"
EMPLOYEE_BASES = (EOS, LEAVE)
MONTHS = {"Monthly": 1, "Quarterly": 3, "Semi-Annual": 6, "Annual": 12}
# Currency fields of Salary Structure Assignment that are not part of the monthly wage
NOT_WAGE = {"annual_gross_earning", "ctc", "variable", "taxable_earnings_till_date", "tax_deducted_till_date", "leave_encashment_amount_per_day", "max_benefits"}


def r2(value):
	return flt(value, 2)


def service_days(start, end):
	return date_diff(end, start) + 1


def eos_months(years):
	"""Saudi Labor Law, Article 84: half a month per year for 5 years, then a full month per year."""
	years = flt(years)
	return years * 0.5 if years <= 5 else 2.5 + (years - 5)


# ------------------------------------------------------------------ wage
def assignment_wage_fields():
	meta = frappe.get_meta("Salary Structure Assignment")
	out = [frappe._dict(fieldname="base", label=_("Base"))]
	for df in meta.fields:
		if df.fieldtype == "Currency" and df.fieldname != "base" and df.fieldname not in NOT_WAGE:
			out.append(frappe._dict(fieldname=df.fieldname, label=df.label or df.fieldname))
	return out


def default_wage_components():
	return [dict(fieldname=f.fieldname, label=f.label, include=1, in_payroll=1) for f in assignment_wage_fields()]


def copy_components(rows):
	return [dict(fieldname=r.fieldname, label=r.label, include=cint(r.include), in_payroll=cint(r.in_payroll)) for r in rows]


def latest_assignments(date, company=None, employee=None):
	filters = {"docstatus": 1, "from_date": ("<=", getdate(date))}
	if company:
		filters["company"] = company
	if employee:
		filters["employee"] = employee
	out = {}
	for row in frappe.get_all("Salary Structure Assignment", filters=filters, fields=["*"], order_by="from_date asc, creation asc"):
		out[row.employee] = row
	return out


def latest_assignment(employee, date):
	return latest_assignments(date, employee=employee).get(employee)


def wage_of(assignment, components, payroll_only=False):
	if not assignment:
		return 0
	total = 0
	for c in components:
		if c.get("fieldname") in NOT_WAGE:
			continue
		if cint(c.get("include")) and (not payroll_only or cint(c.get("in_payroll"))):
			total += flt(assignment.get(c.get("fieldname")))
	return r2(total)


def set_component_amounts(doc, assignment):
	for row in doc.wage_components:
		row.amount = r2(assignment.get(row.fieldname)) if assignment else 0


# ------------------------------------------------------------------ leave
def leave_types(provision_type=None):
	if provision_type and provision_type.get("leave_type"):
		return [provision_type.leave_type]
	return frappe.get_all("Leave Type", filters={"allow_encashment": 1}, pluck="name")


def leave_balance(employee, date, types):
	from hrms.hr.doctype.leave_application.leave_application import get_leave_balance_on

	return sum(flt(get_leave_balance_on(employee, lt, getdate(date))) for lt in types)


# ------------------------------------------------------------------ ledger
def booked_balances(account, date):
	"""Credit balance of a provision account per employee, and the part that carries no employee."""
	by, none = {}, 0
	rows = frappe.db.sql(
		"""select party_type, party, sum(credit - debit) as balance from `tabGL Entry`
		where account = %s and is_cancelled = 0 and posting_date <= %s group by party_type, party""",
		(account, getdate(date)),
		as_dict=True,
	)
	for r in rows:
		if r.party_type == "Employee" and r.party:
			by[r.party] = flt(by.get(r.party)) + flt(r.balance)
		else:
			none += flt(r.balance)
	return frappe._dict(by=by, none=r2(none), total=r2(sum(by.values()) + none))


def get_provision_type(company, basis):
	name = frappe.db.get_value("Provision Type", {"company": company, "basis": basis, "enabled": 1}, "name")
	return frappe.get_doc("Provision Type", name) if name else None


def employee_cost_center(employee, default):
	return frappe.db.get_value("Employee", employee, "payroll_cost_center") or default


def is_direct(provision_type, assignment):
	return 1 if provision_type.direct_salary_structure and assignment and assignment.salary_structure == provision_type.direct_salary_structure else 0


def expense_account(provision_type, direct):
	return provision_type.direct_expense_account if direct and provision_type.direct_expense_account else provision_type.expense_account


def from_provision(amount, balance):
	"""Part of an employee amount that the booked provision can cover."""
	return max(0, min(r2(amount), r2(balance)))


# ------------------------------------------------------------------ journal entries
def line(account, amount, cost_center, employee=None):
	amount = r2(amount)
	row = {"account": account, "cost_center": cost_center, "debit_in_account_currency": amount if amount > 0 else 0, "credit_in_account_currency": -amount if amount < 0 else 0}
	if employee:
		row.update(party_type="Employee", party=employee)
	return row


def make_journal_entry(company, posting_date, reference, remark, lines):
	"""Create one draft journal entry per reference, or return the one that already exists."""
	existing = frappe.db.get_value("Journal Entry", {"cheque_no": reference, "company": company, "docstatus": ("<", 2)}, "name")
	if existing:
		return existing
	rows = [r for r in lines if r["debit_in_account_currency"] or r["credit_in_account_currency"]]
	if not rows:
		return None
	if any(not r["account"] for r in rows):
		frappe.throw(_("An account is missing in the journal entry. Check the Provision Type and this document."))
	debit = sum(r["debit_in_account_currency"] for r in rows)
	credit = sum(r["credit_in_account_currency"] for r in rows)
	if abs(debit - credit) > 0.005:
		frappe.throw(_("The journal entry does not balance: debit {0}, credit {1}.").format(r2(debit), r2(credit)))
	je = frappe.get_doc({"doctype": "Journal Entry", "voucher_type": "Journal Entry", "company": company, "posting_date": posting_date,
		"cheque_no": reference, "cheque_date": posting_date, "user_remark": remark, "accounts": rows})
	je.flags.ignore_permissions = True
	je.insert()
	return je.name


def release_journal_entries(doc, fields):
	"""Delete the draft entries a document created when it is cancelled. A submitted entry must be cancelled first."""
	status = {f: frappe.db.get_value("Journal Entry", doc.get(f), "docstatus") for f in fields if doc.get(f)}
	for f, s in status.items():
		if s == 1:
			frappe.throw(_("Cancel journal entry {0} first.").format(frappe.bold(doc.get(f))))
	for f, s in status.items():
		name = doc.get(f)
		if s == 0 or s is None:
			doc.db_set(f, None)
		if s == 0:
			frappe.delete_doc("Journal Entry", name, ignore_permissions=True)


# ------------------------------------------------------------------ form helpers
@frappe.whitelist()
def preview(doc):
	"""Run the calculation of an unsaved document and return it, so the form shows figures before saving."""
	doc = frappe.get_doc(json.loads(doc) if isinstance(doc, str) else doc)
	if doc.doctype not in ("Provision Run", "Leave Pay", "End of Service Settlement"):
		frappe.throw(_("Not allowed."))
	doc.check_permission("write" if doc.docstatus == 0 else "read")
	doc.calculate()
	return doc.as_dict()


@frappe.whitelist()
def default_components():
	frappe.has_permission("Provision Type", "write", throw=True)
	return default_wage_components()


def month_slices(from_date, to_date):
	"""Split a date range by calendar month: [(start, end), ...]."""
	out, start, end = [], getdate(from_date), getdate(to_date)
	while start <= end:
		last = getdate(get_last_day(start))
		out.append((start, min(last, end)))
		start = add_days(last, 1)
	return out
