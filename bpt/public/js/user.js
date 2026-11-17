// Mode tunggal's "Pengguna Baru" form (bpt/pengguna.py): one BPT role on the first tab, so ERPNext's roles checklist,
// Role Profiles and module access (the whole Roles & Permissions tab) are hidden; a new account also gets no Pengaturan
// tab (desk, theme and API settings are the user's own later). Frappe's own refresh shows them again, so this runs after it.
frappe.ui.form.on("User", {
	refresh(frm) {
		if (frappe.boot.bpt_mode !== "tunggal" || frm.doc.name === "Administrator") return;
		frm.toggle_display("sb1", false);
		// a Tab Break is not a field: toggle_display leaves its link; Tab.refresh reads df.hidden
		for (const tab of frm.layout.tabs || []) {
			const f = tab.df.fieldname;
			if (f === "roles_permissions_tab") tab.df.hidden = 1;
			if (f === "settings_tab") tab.df.hidden = frm.is_new() ? 1 : 0;
			tab.refresh();
		}
		frm.set_query("bpt_bpt", () => ({
			filters: { company: frm.doc.bpt_perusahaan || "", bpt_kode: ["is", "set"] },
		}));
	},
	bpt_perusahaan(frm) {
		frm.set_value("bpt_bpt", "");
	},
	validate(frm) {
		// the server refuses it too (pengguna.sebelum); a toast here, no dialog
		if ((frm.doc.bpt_sandi || frm.doc.bpt_sandi_ulang) && frm.doc.bpt_sandi !== frm.doc.bpt_sandi_ulang) {
			frappe.show_alert({ message: "Konfirmasi kata sandi tidak sama.", indicator: "red" });
			frappe.validated = false;
		}
	},
});
