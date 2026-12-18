# Copyright (c) 2026, Ammar Yasser and contributors
# For license information, please see license.txt

"""End-to-end check on a scratch site: bench --site SITE execute benefits_provisions.tests.flow.run

Creates its own company, employees and leave, runs every document and checks the figures and the
journal entries. Do not run it on a live site.
"""

import frappe
from frappe.utils import add_days, flt, getdate

CO = "BP Flow Test"
ABBR = "BPF"
results = []


def check(label, got, want, tol=0.02):
	ok = abs(flt(got) - flt(want)) <= tol if isinstance(want, (int, float)) else got == want
	results.append((ok, label, got, want))


def acc(name, parent, root=None, account_type=None):
	full = f"{name} - {ABBR}"
	if not frappe.db.exists("Account", full):
		frappe.get_doc({"doctype": "Account", "account_name": name, "parent_account": parent, "company": CO, "account_type": account_type or ""}).insert()
	return full


def group(root_type):
	return (frappe.db.get_value("Account", {"company": CO, "root_type": root_type, "is_group": 1, "parent_account": ("is", "set")}, "name", order_by="lft")
		or frappe.db.get_value("Account", {"company": CO, "root_type": root_type, "is_group": 1}, "name", order_by="lft"))


def setup():
	if not frappe.db.exists("Company", CO) and not frappe.get_all("Company", limit=1):
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete
		setup_complete({"language": "English", "country": "Saudi Arabia", "timezone": "Asia/Riyadh", "currency": "SAR", "full_name": "Test", "email": "test@example.com",
			"company_name": CO, "company_abbr": ABBR, "chart_of_accounts": "Standard", "fy_start_date": "2026-01-01", "fy_end_date": "2026-12-31", "setup_demo": 0})
	if not frappe.db.exists("Company", CO):
		frappe.get_doc({"doctype": "Company", "company_name": CO, "abbr": ABBR, "default_currency": "SAR", "country": "Saudi Arabia",
			"chart_of_accounts": "Standard"}).insert()
	frappe.db.set_value("Company", CO, "default_payroll_payable_account", acc("Payroll Payable", group("Liability"), account_type="Payable"))
	if not frappe.db.exists("Gender", "Male"):
		frappe.get_doc({"doctype": "Gender", "gender": "Male"}).insert()
	hl = "BP Holidays"
	if not frappe.db.exists("Holiday List", hl):
		frappe.get_doc({"doctype": "Holiday List", "holiday_list_name": hl, "from_date": "2024-01-01", "to_date": "2027-12-31"}).insert()
	frappe.db.set_value("Company", CO, "default_holiday_list", hl)
	if frappe.db.exists("DocType", "Holiday List Assignment") and not frappe.db.exists("Holiday List Assignment", {"assigned_to": CO, "docstatus": 1}):
		frappe.get_doc({"doctype": "Holiday List Assignment", "applicable_for": "Company", "assigned_to": CO, "holiday_list": hl, "from_date": "2024-01-01"}).submit()  # v16
	for lt in ("BP Annual Leave",):
		if not frappe.db.exists("Leave Type", lt):
			frappe.get_doc({"doctype": "Leave Type", "leave_type_name": lt, "allow_encashment": 1, "include_holiday": 1, "max_leaves_allowed": 30}).insert()
	for c, t in (("BP Basic", "Earning"), ("BP Housing", "Earning"), ("Leave Pay Deduction", "Deduction")):
		if not frappe.db.exists("Salary Component", c):
			frappe.get_doc({"doctype": "Salary Component", "salary_component": c, "salary_component_abbr": c.replace(" ", "")[:6], "type": t}).insert()
	ss = "BP Structure"
	if not frappe.db.exists("Salary Structure", ss):
		d = frappe.get_doc({"doctype": "Salary Structure", "name": ss, "__newname": ss, "company": CO, "payroll_frequency": "Monthly", "currency": "SAR", "is_active": "Yes",
			"earnings": [{"salary_component": "BP Basic", "abbr": "BPB", "amount_based_on_formula": 1, "formula": "base", "depends_on_payment_days": 1}]})
		d.insert(); d.submit()
	exp, liab = group("Expense"), group("Liability")
	accounts = dict(eos_exp=acc("EOS Expense", exp), lv_exp=acc("Leave Expense", exp), eos=acc("EOS Provision", liab),
		lv=acc("Leave Provision", liab, account_type="Payable"), opening=acc("Opening Difference", group("Equity")), audit_exp=acc("Audit Fee Expense", exp),
		audit=acc("Audit Fee Accrual", liab), bank=frappe.db.get_value("Account", {"company": CO, "account_type": "Bank", "is_group": 0}, "name"),
		adv=acc("Employee Advances BP", group("Asset"), account_type="Receivable"))
	cc = frappe.db.get_value("Company", CO, "cost_center")
	employees = []
	for i, (doj, base) in enumerate((("2016-01-01", 10000), ("2024-06-01", 6000), ("2026-03-15", 3000))):
		fn = f"BP Emp {i}"
		name = frappe.db.get_value("Employee", {"first_name": fn, "company": CO})
		if not name:
			e = frappe.get_doc({"doctype": "Employee", "first_name": fn, "gender": "Male", "date_of_birth": "1990-01-01", "date_of_joining": doj, "company": CO,
				"status": "Active", "holiday_list": hl, "payroll_cost_center": cc})
			e.insert(); name = e.name
			a = frappe.get_doc({"doctype": "Salary Structure Assignment", "employee": name, "salary_structure": ss, "company": CO, "from_date": doj, "base": base, "currency": "SAR"})
			a.insert(); a.submit()
			al = frappe.get_doc({"doctype": "Leave Allocation", "employee": name, "leave_type": "BP Annual Leave", "from_date": "2026-01-01", "to_date": "2026-12-31", "new_leaves_allocated": 30})
			al.insert(); al.submit()
		employees.append(name)
	return accounts, cc, employees


def ptype(name, **kw):
	if frappe.db.exists("Provision Type", name):
		return frappe.get_doc("Provision Type", name)
	d = frappe.get_doc(dict({"doctype": "Provision Type", "provision_name": name, "company": CO, "frequency": "Monthly", "start_date": "2026-08-01", "enabled": 1, "auto_create": 0}, **kw))
	d.insert()
	return d


def je_lines(name):
	return frappe.get_all("Journal Entry Account", filters={"parent": name}, fields=["account", "party", "debit_in_account_currency as dr", "credit_in_account_currency as cr"])


def submit_je(name):
	j = frappe.get_doc("Journal Entry", name)
	j.submit()


def run_doc(ptype_name, run_type, a, b, **kw):
	d = frappe.get_doc(dict({"doctype": "Provision Run", "provision_type": ptype_name, "run_type": run_type, "from_date": a, "to_date": b, "posting_date": b}, **kw))
	d.insert()
	d.submit()
	return d


def run():
	frappe.set_user("Administrator")
	A, cc, E = setup()
	eos = ptype("BP EOS", basis="End of Service (Employees)", expense_account=A["eos_exp"], provision_account=A["eos"], cost_center=cc)
	lv = ptype("BP Leave", basis="Annual Leave (Employees)", expense_account=A["lv_exp"], provision_account=A["lv"], cost_center=cc, payroll_component="Leave Pay Deduction", leave_type="BP Annual Leave")
	check("wage components filled", bool(eos.wage_components) and eos.wage_components[0].fieldname, "base")

	# an old balance booked by hand without employee names
	old = frappe.get_doc({"doctype": "Journal Entry", "company": CO, "posting_date": "2026-07-31", "accounts": [
		{"account": A["eos_exp"], "debit_in_account_currency": 50000, "cost_center": cc}, {"account": A["eos"], "credit_in_account_currency": 50000, "cost_center": cc}]})
	old.insert(); old.submit()

	# a periodic run must be blocked while the unnamed balance exists
	d = frappe.get_doc({"doctype": "Provision Run", "provision_type": eos.name, "run_type": "Periodic Accrual", "from_date": "2026-08-01", "to_date": "2026-08-31", "posting_date": "2026-08-31"})
	d.insert()
	try:
		d.submit(); check("periodic blocked by unnamed balance", "not blocked", "blocked")
	except frappe.ValidationError:
		check("periodic blocked by unnamed balance", "blocked", "blocked")
	d.reload(); d.delete()

	# opening balance at 31 July
	op = run_doc(eos.name, "Opening Balance", "2026-07-01", "2026-07-31", opening_contra_account=A["opening"])
	y0 = (getdate("2026-07-31") - getdate("2016-01-01")).days / 365 + 1 / 365
	check("opening e0 required", op.details[0].required, round((2.5 + y0 - 5) * 10000, 2))
	check("opening unallocated", op.unallocated_balance, 50000)
	lines = je_lines(op.journal_entry)
	check("opening uses old balance first", sum(l.dr for l in lines if l.account == A["eos"] and not l.party), 50000)
	check("opening difference", sum(l.dr for l in lines if l.account == A["opening"]), op.total_charge - 50000)
	submit_je(op.journal_entry)

	# August: only the month's increase
	aug = run_doc(eos.name, "Periodic Accrual", "2026-08-01", "2026-08-31")
	check("august charge e0", aug.details[0].charge, round(31 / 365 * 10000, 2), 0.05)
	check("august charge = total", aug.total_charge, sum(r.charge for r in aug.details))
	check("draft entry", frappe.db.get_value("Journal Entry", aug.journal_entry, "docstatus"), 0)
	# the next period is blocked until the August entry is submitted
	sep = frappe.get_doc({"doctype": "Provision Run", "provision_type": eos.name, "run_type": "Periodic Accrual", "from_date": "2026-09-01", "to_date": "2026-09-30", "posting_date": "2026-09-30"})
	sep.insert()
	try:
		sep.submit(); check("blocked while previous entry is a draft", "not blocked", "blocked")
	except frappe.ValidationError:
		check("blocked while previous entry is a draft", "blocked", "blocked")
	submit_je(aug.journal_entry)
	sep.reload(); sep.submit()
	check("september charge e0", sep.details[0].charge, round(30 / 365 * 10000, 2), 0.05)
	submit_je(sep.journal_entry)
	bal = frappe.db.sql("select sum(credit-debit) from `tabGL Entry` where account=%s and is_cancelled=0", A["eos"])[0][0]
	check("EOS account = required at 30 Sep", bal, sep.total_required)

	# leave provision
	lvo = run_doc(lv.name, "Opening Balance", "2026-07-01", "2026-07-31", opening_contra_account=A["opening"])
	check("leave days from HRMS", lvo.details[0].units, 30)
	check("leave required e0", lvo.details[0].required, 10000)
	submit_je(lvo.journal_entry)

	# Leave Pay: 10 days in September for employee 1 (wage 6000)
	la = frappe.get_doc({"doctype": "Leave Application", "employee": E[1], "leave_type": "BP Annual Leave", "from_date": "2026-09-25", "to_date": "2026-10-04",
		"status": "Approved", "company": CO, "posting_date": "2026-09-20", "leave_approver": "Administrator"})
	la.insert(); la.submit()
	lp = frappe.get_doc({"doctype": "Leave Pay", "employee": E[1], "leave_application": la.name, "posting_date": "2026-09-24", "stop_salary": 1,
		"advances_to_deduct": 200, "advance_account": A["adv"], "bank_account": A["bank"]})
	lp.insert(); lp.submit(); lp.reload()
	check("leave pay", lp.leave_pay, 2000)
	check("net payable", lp.net_payable, 1800)
	ads = frappe.get_all("Additional Salary", filters={"ref_docname": lp.name, "docstatus": 1}, fields=["amount", "payroll_date"], order_by="payroll_date")
	check("payroll deductions per month", [(str(x.payroll_date), x.amount) for x in ads], [("2026-09-30", 1200.0), ("2026-10-04", 800.0)])
	lines = je_lines(lp.journal_entry)
	check("leave pay from provision", sum(l.dr for l in lines if l.account == A["lv"] and l.party == E[1]), 2000)
	check("payment draft", frappe.db.get_value("Journal Entry", lp.payment_entry, "docstatus"), 0)
	je_name = lp.journal_entry
	lp.cancel()
	check("cancel removes deductions", frappe.db.count("Additional Salary", {"ref_docname": lp.name, "docstatus": 1}), 0)
	check("cancel deletes drafts", frappe.db.exists("Journal Entry", je_name), None)

	# End of service: resignation after ~2.3 years (one third) and termination after ~10.75 years
	for emp, reason, years_from, frac in ((E[1], "Resignation", "2024-06-01", 1 / 3), (E[0], "Termination or Contract End", "2016-01-01", 1)):
		es = frappe.get_doc({"doctype": "End of Service Settlement", "employee": emp, "reason": reason, "last_working_date": "2026-09-30"})
		es.insert()
		y = ((getdate("2026-09-30") - getdate(years_from)).days + 1) / 365
		months = y * 0.5 if y <= 5 else 2.5 + y - 5
		check(f"{reason} award", es.award, round(months * es.monthly_wage * frac, 2))
		check(f"{reason} leave days", es.unused_leave_days, 30 - (6 if emp == E[1] else 0))  # 25-30 Sep of the approved leave is already used
		es.submit(); es.reload()
		lines = je_lines(es.journal_entry)
		check(f"{reason} entry balances", round(sum(l.dr - l.cr for l in lines), 2), 0)
		check(f"{reason} payable", sum(l.cr for l in lines if l.party == emp and l.cr), es.net_settlement)
	frappe.db.rollback() if False else None

	# general provision
	audit = ptype("BP Audit", basis="Annual Amount Spread Monthly", amount=24000, expense_account=A["audit_exp"], provision_account=A["audit"], cost_center=cc)
	g = run_doc(audit.name, "Periodic Accrual", "2026-08-01", "2026-08-31")
	check("general provision", g.total_charge, 2000)

	# preview used by the forms
	from benefits_provisions.benefits_and_provisions.utils import preview
	p = preview(frappe.get_doc({"doctype": "Provision Run", "provision_type": eos.name, "from_date": "2026-10-01", "to_date": "2026-10-31", "run_type": "Periodic Accrual"}).as_dict())
	check("preview works", p["employee_count"] >= 2, True)

	from benefits_provisions.benefits_and_provisions.doctype.provision_run.provision_run import next_period
	check("next period", str(next_period(eos.name)["from_date"]), "2026-10-01")

	frappe.db.commit()
	failed = [r for r in results if not r[0]]
	for ok, label, got, want in results:
		print(("PASS " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
	print(f"{len(results) - len(failed)}/{len(results)} passed")
