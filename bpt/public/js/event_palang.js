// Event Palang SPBE's action: the shared code OPEN reads "Belum dipakai" (an unused SPA/LO, setup.TERJEMAHAN), so a barrier
// needs its own words. Loaded with the list and the form (hooks.py).
(() => {
	const aksi = (v) => ({ OPEN: "Dibuka", CLOSE: "Ditutup" })[v] || frappe.utils.escape_html(v || "");
	frappe.listview_settings["Event Palang SPBE"] = { formatters: { action: aksi } };
	const df = frappe.meta.get_docfield("Event Palang SPBE", "action");
	if (df) df.formatter = aksi;
	frappe.ui.form.on("Event Palang SPBE", {
		refresh: (frm) => {
			frm.fields_dict.action.df.formatter = aksi;
			frm.refresh_field("action");
		},
	});
})();
