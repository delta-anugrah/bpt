// Perangkat Lokasi: the status the Bengkel page shows, coloured (bpt.warna), and "-" where a PC has no BPT, SPBE or
// report yet (Abel 2026-12-14). An Aktif PC silent for MENIT_BASI minutes reads "Tidak lapor", one that never
// reported "Belum lapor", as on the Bengkel page.
const MENIT_BASI = 5; // perangkat.MENIT_BASI
// both stamps are the system zone, as the Bengkel page reads them
const menit_lalu = (s) => moment(frappe.datetime.system_datetime()).diff(moment(String(s).slice(0, 19)), "minutes");

frappe.listview_settings["Perangkat Lokasi"] = {
	add_fields: ["status", "terakhir_lapor"],
	get_indicator(doc) {
		let teks = doc.status;
		if (teks === "Aktif" && !doc.terakhir_lapor) teks = "Belum lapor";
		else if (teks === "Aktif" && menit_lalu(doc.terakhir_lapor) >= MENIT_BASI) teks = "Tidak lapor";
		if (teks) return [teks, bpt.warna.warna(teks), "status,=," + doc.status];
	},
	formatters: {
		jenis: (value) => bpt.warna.pil(value, "jenis"),
		plant_floor: bpt.warna.atau_strip("plant_floor"),
		spbe: bpt.warna.atau_strip("spbe"),
		terakhir_lapor: (value) => (value ? frappe.datetime.str_to_user(value) : bpt.warna.kosong()),
	},
};
