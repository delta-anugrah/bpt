// Tabung LPG: Siap Kirim green, Afkir red, Beredar blue, Dalam Retest orange (Abel 2026-12-09)
frappe.listview_settings["Tabung LPG"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		const warna = { "Siap Kirim": "green", Afkir: "red", Beredar: "blue", "Dalam Retest": "orange" }[doc.status];
		if (warna) return [doc.status, warna, "status,=," + doc.status];
	},
};
