// Deleting an SPBE from Desk's own lists and form (bpt/hapus.py, Abel 2026-12-24/27). Desk's Delete stops at the first
// linked record (stations, permissions, gate data), so these count what goes along and ask for the code again.
// `lokasi` is the site (Plant Floor), `gerbang` the gate row only (DocType SPBE). bpt.hapus checks the role again.
const ISI = {
	stasiun: "stasiun", pc: "PC", perusahaan: "perusahaan dari tablet", kendaraan: "kendaraan dari tablet", awak: "AMT dari tablet",
	"Kunjungan SPBE": "kunjungan", "Dokumen SPBE": "dokumen", "Mutasi Stok SPBE": "mutasi stok",
	"Override SPBE": "catatan truk ditahan", "Ketidaksesuaian SPBE": "ketidaksesuaian", "Event Palang SPBE": "catatan palang",
	"Transaksi SPBE": "transaksi", "Kejadian Gate SPBE": "kejadian gate", "Wajah Gagal SPBE": "wajah gagal",
};
const aman = (t) => frappe.utils.escape_html(t);
const panggil = (method, args, freeze) => frappe.call({ method: `bpt.hapus.${method}`, type: "POST", args, freeze });

async function tanya({ judul, rencana, hapus, args, kode, sesudah }) {
	const { message: r } = await panggil(rencana, args);
	kode = kode || r.kode;
	const ada = Object.entries(ISI).filter(([k]) => r[k]).map(([k, l]) => `${r[k]} ${l}`);
	const kata = [ada.length ? `Ikut terhapus: ${ada.join(", ")}.` : "SPBE ini belum punya data."];
	if (r.pt) kata.push(`${aman(r.pt)} juga dihapus, karena tidak punya lokasi lain.`);
	if (r.akun) kata.push(`${r.akun} akun SPBE ini dinonaktifkan.`);
	if (r.tetap) kata.push(`${r.tetap} data dari tablet yang juga dipakai SPBE lain tetap ada di Data SPBE.`);
	const d = frappe.prompt(
		{ fieldname: "yakin", fieldtype: "Data", reqd: 1, label: `Ketik ${aman(kode)} untuk memastikan`, description: kata.join(" ") },
		async ({ yakin }) => {
			const { message: h } = await panggil(hapus, { ...args, yakin }, true);
			const sisa = r.pt && !h.pt ? ` ${aman(r.pt)} tetap ada, karena masih dipakai data lain.` : "";
			frappe.show_alert({ message: `SPBE ${aman(kode)} terhapus.${sisa}`, indicator: "green" });
			sesudah();
		},
		judul,
		"Hapus"
	);
	d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
}

export const boleh = () => frappe.user.has_role("System Manager") && frappe.boot.bpt_mode !== "salinan";
export const gerbang = (kode, sesudah) =>
	tanya({ judul: "Hapus SPBE beserta datanya", rencana: "rencana_spbe", hapus: "spbe", args: { kode }, kode, sesudah });
export const lokasi = (plant_floor, sesudah) =>
	tanya({ judul: "Hapus lokasi SPBE", rencana: "rencana_lokasi", hapus: "lokasi", args: { plant_floor }, sesudah });

// The list's own Delete runs `hapus(name, done)` for the rows `cocok` accepts, one at a time: each needs its code typed.
export function pasang(lv, hapus, cocok = () => true) {
	if (!boleh()) return;
	const menu = lv.get_actions_menu_items;
	const label = __("Delete", null, "Button in list view actions menu");
	lv.get_actions_menu_items = function () {
		return menu.call(this).map((i) => {
			if (i.label !== label) return i;
			return {
				...i,
				action: () => {
					const baris = this.get_checked_items();
					if (!baris.some(cocok)) return i.action();
					if (baris.length > 1) return frappe.show_alert({ message: "Hapus SPBE satu per satu: centang satu saja.", indicator: "orange" });
					hapus(baris[0].name, () => {
						this.clear_checked_items();
						this.last_args = null; // Frappe skips the same query within 3 s
						this.refresh();
					});
				},
			};
		});
	};
	lv.page.clear_actions_menu();
	lv.set_actions_menu_items();
}
