// Tambah / Ubah Pelanggan (bpt/pelanggan.py) for a BPT's owner and operator on Paket Max, who have no write right on
// Customer; our team uses the form itself. Loaded for the list and the form alike (hooks.py).
(() => {
	const boleh = () =>
		frappe.boot.bpt_mode !== "salinan" && !frappe.user.has_role("System Manager") && frappe.user.has_role("Paket Max") &&
		(frappe.user.has_role("Pemilik BPT") || frappe.user.has_role("BPT User"));
	const panggil = (method, args) => frappe.xcall(`bpt.pelanggan.${method}`, args, "POST");

	async function dialog(pelanggan, selesai) {
		const isi = await panggil("data", { pelanggan });
		const d = new frappe.ui.Dialog({
			title: pelanggan ? "Ubah Pelanggan" : "Tambah Pelanggan",
			fields: [
				...(!pelanggan && isi.perusahaan.length > 1
					? [{ fieldname: "perusahaan", fieldtype: "Autocomplete", label: "Perusahaan", options: isi.perusahaan, reqd: 1 }]
					: []),
				{ fieldname: "nama", fieldtype: "Data", label: "Nama pelanggan", length: 100, reqd: 1, default: isi.nama },
				{ fieldname: "hp", fieldtype: "Data", label: "No. HP", length: 20, placeholder: "0812 3456 7890", default: isi.hp },
				{ fieldname: "alamat", fieldtype: "Data", label: "Alamat", length: 200, default: isi.alamat },
				{ fieldname: "kota", fieldtype: "Data", label: "Kota/Kabupaten", length: 100, default: isi.kota },
				...(pelanggan
					? [{
						fieldname: "aktif", fieldtype: "Check", label: "Aktif", default: isi.aktif,
						description: "Yang tidak aktif tidak muncul lagi saat membuat surat jalan. Surat jalan lama tetap memakai nama lamanya.",
					}]
					: []),
			],
			primary_action_label: "Simpan",
			async primary_action(v) {
				d.disable_primary_action(); // one click, one customer
				try {
					const r = await panggil("simpan", { ...v, pelanggan });
					d.hide();
					frappe.show_alert({ message: "Pelanggan tersimpan.", indicator: "green" });
					selesai(r.pelanggan);
				} catch {
					// refused: Frappe has shown why, the dialog stays for a correction
				} finally {
					d.enable_primary_action();
				}
			},
		});
		d.show();
	}
	const s = (frappe.listview_settings["Customer"] = frappe.listview_settings["Customer"] || {});
	s.hide_name_column = true; // the ID is random (bpt/pelanggan.py), the name is the row
	const lama = s.onload;
	s.onload = function (listview) {
		lama && lama.call(this, listview);
		if (!boleh()) return;
		// Frappe draws its own button again after every row selection, and none for a user without create
		const segar = () => {
			listview.last_args = null; // or Frappe skips a refresh within 3 s of the last one
			listview.refresh();
		};
		listview.set_primary_action = () => listview.page.set_primary_action("Tambah Pelanggan", () => dialog(null, segar), "add");
		listview.set_primary_action();
	};
	if (window.bpt_pelanggan) return; // the list part above runs again whenever ERPNext's settings are loaded again
	window.bpt_pelanggan = true;
	frappe.ui.form.on("Customer", {
		refresh(frm) {
			if (frm.is_new() || !boleh() || frm.doc.bpt_data_contoh) return;
			frm.add_custom_button("Ubah", () => dialog(frm.doc.name, () => frm.reload_doc()));
		},
	});
})();
