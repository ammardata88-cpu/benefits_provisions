// Copyright (c) 2026, Ammar Yasser and contributors
// For license information, please see license.txt

frappe.ui.form.on("Leave Pay", {
	setup(frm) {
		frm.set_query("leave_application", () => ({ filters: { employee: frm.doc.employee, docstatus: 1, status: "Approved" } }));
		frm.set_query("advance_account", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		frm.set_query("bank_account", () => ({ filters: { company: frm.doc.company, is_group: 0, account_type: ["in", ["Bank", "Cash"]] } }));
	},
	refresh(frm) {
		benefits_provisions.entry_buttons(frm, [["journal_entry", __("Open Leave Pay Entry")], ["payment_entry", __("Open Payment Entry")]]);
	},
	employee(frm) {
		frm.set_value("leave_application", "");
		frm.clear_table("wage_components");
		frm.refresh_field("wage_components");
	},
	leave_application: (frm) => frm.doc.leave_application && benefits_provisions.preview(frm),
	stop_salary: (frm) => frm.doc.leave_application && benefits_provisions.preview(frm),
	advances_to_deduct: (frm) => frm.doc.leave_application && benefits_provisions.preview(frm),
	on_submit: benefits_provisions.open_entry_after_submit,
});

frappe.ui.form.on("Provision Wage Component", {
	include: (frm) => frm.doc.doctype === "Leave Pay" && frm.doc.leave_application && benefits_provisions.preview(frm),
	in_payroll: (frm) => frm.doc.doctype === "Leave Pay" && frm.doc.leave_application && benefits_provisions.preview(frm),
});
