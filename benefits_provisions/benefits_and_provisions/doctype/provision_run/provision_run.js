// Copyright (c) 2026, Ammar Yasser and contributors
// For license information, please see license.txt

frappe.ui.form.on("Provision Run", {
	setup(frm) {
		frm.set_query("provision_type", () => ({ filters: { enabled: 1 } }));
		frm.set_query("opening_contra_account", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 0 && frm.doc.provision_type) frm.add_custom_button(__("Calculate"), () => benefits_provisions.preview(frm));
		benefits_provisions.entry_buttons(frm, [["journal_entry", __("Open Journal Entry")]]);
		if (frm.doc.docstatus === 0)
			frm.set_intro(__("Review the figures, then submit. A draft journal entry is created for the accountant to approve."), "blue");
	},
	provision_type: set_period,
	run_type: set_period,
	to_date(frm) {
		if (frm.doc.to_date && frm.doc.docstatus === 0) frm.set_value("posting_date", frm.doc.to_date);
	},
	on_submit: benefits_provisions.open_entry_after_submit,
});

function set_period(frm) {
	if (!frm.doc.provision_type || frm.doc.docstatus !== 0) return;
	frappe
		.call("benefits_provisions.benefits_and_provisions.doctype.provision_run.provision_run.next_period", {
			provision_type: frm.doc.provision_type,
			run_type: frm.doc.run_type,
		})
		.then((r) => {
			Object.assign(frm.doc, r.message);
			frm.refresh_fields();
			benefits_provisions.preview(frm);
		});
}
