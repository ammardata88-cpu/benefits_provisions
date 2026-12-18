// Copyright (c) 2026, Ammar Yasser and contributors
// For license information, please see license.txt

frappe.ui.form.on("Provision Type", {
	setup(frm) {
		const leaf = () => ({ filters: { company: frm.doc.company, is_group: 0 } });
		["expense_account", "direct_expense_account", "provision_account", "cost_center"].forEach((f) => frm.set_query(f, leaf));
		frm.set_query("base_account", () => ({ filters: { company: frm.doc.company } }));
		frm.set_query("direct_salary_structure", () => ({ filters: { company: frm.doc.company, docstatus: 1 } }));
		frm.set_query("payroll_component", () => ({ filters: { type: "Deduction" } }));
		frm.set_query("direct_payroll_component", () => ({ filters: { type: "Deduction" } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("New Provision Run"), () => frappe.new_doc("Provision Run", { provision_type: frm.doc.name }));
		if (["End of Service (Employees)", "Annual Leave (Employees)"].includes(frm.doc.basis)) {
			frm.add_custom_button(__("Reset Wage Components"), () =>
				frappe.call("benefits_provisions.benefits_and_provisions.utils.default_components").then((r) => {
					frm.clear_table("wage_components");
					(r.message || []).forEach((c) => frm.add_child("wage_components", c));
					frm.refresh_field("wage_components");
					frm.dirty();
				})
			);
		}
	},
});
