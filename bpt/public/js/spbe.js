// SPBE: Desk's own Delete stops at the first linked record, so a test SPBE goes through bpt.hapus.spbe, which takes
// its PCs and gate data along after the code is typed again (Abel 2026-12-24).
const ISI = {
	pc: "PC", perusahaan: "perusahaan dari tablet", kendaraan: "kendaraan dari tablet", awak: "AMT dari tablet",
	"Kunjungan SPBE": "kunjungan", "Dokumen SPBE": "dokumen", "Mutasi Stok SPBE": "mutasi stok",
	"Override SPBE": "catatan truk ditahan", "Ketidaksesuaian SPBE": "ketidaksesuaian", "Event Palang SPBE": "catatan palang",
	"Transaksi SPBE": "transaksi",
};

frappe.ui.form.on("SPBE", {
	refresh(frm) {
		if (frm.is_new() || !frappe.user.has_role("System Manager") || frappe.boot.bpt_mode === "salinan") return;
		frm.add_custom_button("Hapus SPBE beserta datanya", async () => {
			const kode = frm.doc.name;
			const { message: r } = await frappe.call({ method: "bpt.hapus.rencana_spbe", type: "POST", args: { kode } });
			const ada = Object.entries(ISI).filter(([k]) => r[k]).map(([k, l]) => `${r[k]} ${l}`);
			frappe.prompt(
				{
					fieldname: "yakin", fieldtype: "Data", reqd: 1, label: `Ketik ${frappe.utils.escape_html(kode)} untuk memastikan`,
					description: (ada.length ? `Ikut terhapus: ${ada.join(", ")}.` : "SPBE ini belum punya data.") +
						(r.tetap ? ` ${r.tetap} data dari tablet yang juga dipakai SPBE lain tetap ada di Data SPBE.` : ""),
				},
				async ({ yakin }) => {
					await frappe.call({ method: "bpt.hapus.spbe", type: "POST", args: { kode, yakin }, freeze: true });
					frappe.show_alert({ message: `SPBE ${frappe.utils.escape_html(kode)} terhapus.`, indicator: "green" });
					frappe.set_route("List", "SPBE");
				},
				"Hapus SPBE beserta datanya",
				"Hapus"
			);
		});
	},
});
