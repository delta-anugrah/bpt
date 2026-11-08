// Mode tunggal's "Pengguna Baru" form (bpt/pengguna.py): one BPT role on the first tab, so ERPNext's roles checklist
// and Role Profiles are hidden. Frappe's own refresh shows that section again, so this runs after it.
frappe.ui.form.on("User", {
	refresh(frm) {
		if (frappe.boot.bpt_mode !== "tunggal" || frm.doc.name === "Administrator") return;
		frm.toggle_display("sb1", false);
		frm.set_query("bpt_bpt", () => ({
			filters: { company: frm.doc.bpt_perusahaan || "", bpt_kode: ["is", "set"] },
		}));
	},
	bpt_perusahaan(frm) {
		frm.set_value("bpt_bpt", "");
	},
});
