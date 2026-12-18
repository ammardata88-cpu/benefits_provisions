# Benefits and Provisions

Leave pay, end of service settlements and monthly provisions for **Frappe HR**, built for Saudi Arabia.
Works on **Frappe / ERPNext / HRMS v15 and v16**. It adds nothing to the Employee form: everything comes from the
data HRMS already keeps (Salary Structure Assignment, Leave Application, leave balances).

## Features

**Employee provisions (IAS 19 / Saudi Labor Law)**
- End of service provision per employee: half a month of wage per year for the first 5 years, then one month per year (Article 84).
- Annual leave provision per employee: unused days from the HRMS leave balance × monthly wage / 30.
- Every liability line carries the employee's name, so each employee has a clear balance.
- Opening Balance run that spreads an old balance (booked without employee names) over the employees, with the difference going to an account you choose.
- Separate expense accounts for direct and indirect employees, picked by salary structure.
- Cost center taken from the employee's payroll cost center.

**General provisions (not linked to employees)**
- Fixed amount per month, annual amount spread monthly, percentage of an account balance, percentage of an account movement, or a manual amount.
- Useful for audit fees, bonuses, doubtful debts, warranties and similar accruals.

**Leave Pay**
- Pick an approved Leave Application; leave pay = monthly wage / 30 × leave days.
- Taken from the leave provision first; only a shortfall becomes new expense.
- Optional: stops the same days from being paid again in the monthly salary slip, by creating an Additional Salary deduction for each month of the leave.
- Optional draft payment entry from a bank or cash account.

**End of Service Settlement**
- Reason for leaving, last working date, service in days and years.
- Resignation rules of Article 85 (none before 2 years, one third, two thirds, full after 10 years), Article 80 dismissal, Article 87 cases.
- Unused leave days from HRMS, or entered by hand, paid at wage / 30.
- Other dues, advances and other deductions, each with its account.
- Award and leave taken from the provisions first.

**Control**
- Wage components are options: tick which Salary Structure Assignment fields count as wage, per provision type and per document.
- Every journal entry is created as a **draft** for the accountant to review and submit, and opens right after you submit the document.
- A run cannot be submitted while the previous run's entry is still a draft, or while an old balance without employee names would be booked twice.
- Cancelling a document deletes its draft entries and cancels its payroll deductions.
- Drafts can be created automatically at the end of every period (daily scheduler).

## Installation

```bash
cd frappe-bench
bench get-app https://github.com/ammardata88-cpu/benefits_provisions
bench --site your.site install-app benefits_provisions
bench --site your.site migrate
```

Requires ERPNext and HRMS. The same branch works on v15 and v16 (`version-15` and `version-16` branches are also published for bench).

Tested on:

| Frappe | ERPNext | HRMS |
|---|---|---|
| 15.131 | 15.129 | 15.64 |
| 16.67 | 16.64 | 16.61 |

End-to-end check (creates its own test company, run it on a test site only):

```bash
bench --site test.local execute benefits_provisions.benefits_and_provisions.tests.flow.run
```

## Setup

1. **Provision Type** → create one with basis *End of Service (Employees)* and one with *Annual Leave (Employees)*:
   expense account(s), provision (liability) account, default cost center, first period start.
2. Check the **Wage Components** table: one row per Salary Structure Assignment amount field. Untick what should not count.
3. For leave, choose a **Payroll Deduction Component** (a Deduction salary component; *Leave Pay Deduction* is created on install).
   Give it the same account as basic salary so the salary expense is not booked twice.
4. Company → set the **Default Payroll Payable Account**.
5. If the provision accounts already have balances, run an **Opening Balance** first (see below).

## Monthly use

1. **Provision Run** → choose the type: the period fills in by itself → **Calculate** → review → **Submit**.
2. The draft journal entry opens. The accountant reviews and submits it.
3. Leave: **Leave Pay** from the approved leave application, before running payroll for that month.
4. Leaving: **End of Service Settlement**.

### Opening Balance

If the provision account already holds an amount booked without employee names (manual entries before the app),
create a Provision Run with Entry Type **Opening Balance** for the month before the first period. It credits each employee
with their balance, takes the old amount out of the unnamed part, and books any difference to the account you choose.
Then run the periods normally.

## Notes

- Payroll deductions are added to salary slips created after the Leave Pay is submitted. Draft slips must be saved again.
- If the whole month is leave, do not add allowances for that month; recover the employee's GOSI share separately if needed.
- DocTypes with the same names created from the desk are taken over on install, so their records are kept.

## License

MIT — Copyright (c) 2026 Ammar Yasser
