// Copyright (c) 2026, Ammar Yasser and contributors
// For license information, please see license.txt

// Shared form helpers for Provision Run, Leave Pay and End of Service Settlement.
frappe.provide("benefits_provisions");

benefits_provisions.preview = function (frm) {
	if (frm.doc.docstatus !== 0 || frm.__previewing) return;
	frm.__previewing = true;
	return frappe
		.call({ method: "benefits_provisions.benefits_and_provisions.utils.preview", args: { doc: frm.doc }, freeze: true })
		.then((r) => {
			if (!r.message) return;
			const keep = ["name", "__islocal", "__unsaved", "docstatus", "owner", "creation", "modified"];
			Object.keys(r.message).forEach((k) => {
				if (keep.includes(k)) return;
				if (Array.isArray(r.message[k])) {
					frm.clear_table(k);
					r.message[k].forEach((row) => {
						const child = frm.add_child(k);
						Object.keys(row).forEach((f) => !["name", "parent", "parenttype", "parentfield", "doctype", "idx"].includes(f) && (child[f] = row[f]));
					});
				} else frm.doc[k] = r.message[k];
			});
			frm.refresh_fields();
			frm.dirty();
		})
		.finally(() => (frm.__previewing = false));
};

benefits_provisions.entry_buttons = function (frm, fields) {
	fields.forEach(([field, label]) => {
		if (frm.doc[field]) frm.add_custom_button(label, () => frappe.set_route("Form", "Journal Entry", frm.doc[field]));
	});
};

benefits_provisions.open_entry_after_submit = function (frm) {
	if (frm.doc.journal_entry) {
		frappe.show_alert({ message: __("Draft journal entry {0} created", [frm.doc.journal_entry]), indicator: "green" }, 7);
		frappe.set_route("Form", "Journal Entry", frm.doc.journal_entry);
	}
};
