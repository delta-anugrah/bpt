// Surat Perintah Kerja: Dibatalkan, Belum berlaku, Berlaku (today within the period) or Kedaluwarsa (bpt/spk.py)
frappe.listview_settings["Surat Perintah Kerja"] = {
	add_fields: ["dibatalkan", "berlaku_dari", "berlaku_sampai"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const hari = frappe.datetime.get_today();
		if (doc.dibatalkan) return ["Dibatalkan", "red", "dibatalkan,=,1"];
		if (doc.berlaku_dari > hari) return ["Belum berlaku", "blue", "berlaku_dari,>," + hari];
		if (doc.berlaku_sampai < hari) return ["Kedaluwarsa", "gray", "berlaku_sampai,<," + hari];
		return ["Berlaku", "green", "berlaku_dari,<=," + hari];
	},
	onload(listview) {
		// no "Tambah" button on the cloud for who bpt.spk.cek_tulis refuses there (as in surat_perintah_kerja.js)
		if (frappe.boot.bpt_mode === "sumber" && !frappe.boot.bpt_fitur?.includes("spk_ubah")) listview.page.clear_primary_action();
	},
};
