// SPBE: Desk's own Delete stops at the first linked record, so a test SPBE goes through bpt.hapus.spbe, which takes
// its PCs and gate data along after the code is typed again (Abel 2026-12-24; the prompt: hapus_spbe.js).
frappe.ui.form.on("SPBE", {
	refresh(frm) {
		if (frm.is_new() || !bpt.hapus_spbe.boleh()) return;
		frm.add_custom_button("Hapus SPBE beserta datanya", () =>
			bpt.hapus_spbe.gerbang(frm.doc.name, () => frappe.set_route("List", "SPBE"))
		);
	},
});
