// Copyright (c) 2026, Ammar Yasser and contributors
// For license information, please see license.txt

const eos_ready = (frm) => frm.doc.employee && frm.doc.reason && frm.doc.last_working_date;
const eos_preview = (frm) => eos_ready(frm) && benefits_provisions.preview(frm);

frappe.ui.form.on("End of Service Settlement", {
	setup(frm) {
		const leaf = () => ({ filters: { company: frm.doc.company, is_group: 0 } });
		["advance_account", "other_dues_account", "other_deductions_account"].forEach((f) => frm.set_query(f, leaf));
		frm.set_query("bank_account", () => ({ filters: { company: frm.doc.company, is_group: 0, account_type: ["in", ["Bank", "Cash"]] } }));
	},
	refresh(frm) {
		benefits_provisions.entry_buttons(frm, [["journal_entry", __("Open Settlement Entry")], ["payment_entry", __("Open Payment Entry")]]);
	},
	employee(frm) {
		frm.clear_table("wage_components");
		eos_preview(frm);
	},
	reason: eos_preview,
	last_working_date: eos_preview,
	edit_leave_days: eos_preview,
	unused_leave_days: eos_preview,
	other_dues: eos_preview,
	advances_to_deduct: eos_preview,
	other_deductions: eos_preview,
	on_submit: benefits_provisions.open_entry_after_submit,
});

frappe.ui.form.on("Provision Wage Component", {
	include: (frm) => frm.doc.doctype === "End of Service Settlement" && eos_preview(frm),
});
