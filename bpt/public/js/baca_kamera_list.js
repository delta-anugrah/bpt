// Baca Kamera: who read each doubtful or spot-checked read, coloured (bpt.warna, Abel 2026-12-14): waiting orange,
// read green, unread or past the deadline red; the spot check Benar green, Salah red, Dikoreksi blue, "-" when none
frappe.listview_settings["Baca Kamera"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		if (doc.status) return [doc.status, bpt.warna.warna(doc.status), "status,=," + doc.status];
	},
	formatters: {
		cek: (value) => bpt.warna.pil(value, "cek"),
		no_seri: bpt.warna.atau_strip("no_seri"),
	},
};
