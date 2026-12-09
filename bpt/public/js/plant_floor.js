// ERPNext's add_workstation (on every refresh of a saved Plant Floor) adds a primary "Create Workstation" without
// asking whether the user may create one: read-only roles got a button whose dialog fails on save. This handler runs
// right after it, on the same event.
frappe.ui.form.on("Plant Floor", {
	add_workstation(frm) {
		if (!frappe.model.can_create("Workstation")) frm.remove_custom_button(__("Create Workstation"));
	},
	// Pertamina, MOR and Pro read no stations or stock (peran.stasiun_lantai and stok_lantai answer nothing): their tabs
	// showed an empty board, and the stock tab's Item filter a permission dialog (demo 2026-12-09)
	refresh(frm) {
		const tutup = { workstations_tab: !frappe.model.can_read("Workstation"), stock_summary_tab: !frappe.model.can_read("Item") };
		// a Tab Break isn't in fields_dict (toggle_display does nothing): hide it through the layout's own tabs
		const tabs = frm.layout?.tabs || [];
		for (const t of tabs) {
			if (!tutup[t.df?.fieldname]) continue;
			t.df.hidden = 1;
			t.refresh();
		}
		if (tabs.some((t) => t.is_active() && t.hidden)) tabs.find((t) => !t.hidden)?.set_active();
	},
});
