// The "Pengguna Baru" form (bpt/pengguna.py), mode tunggal and the cloud (sumber): one BPT role on the first tab, so
// ERPNext's roles checklist, Role Profiles and module access (the whole Roles & Permissions tab) are hidden; a new
// account also gets no Pengaturan tab (desk, theme and API settings are the user's own later). Frappe's own refresh
// shows them again, so this runs after it. On the cloud the owner roles are made on the Bengkel page and a typed
// password is a temporary one (the server refuses both otherwise too).
const MODE_FORM = ["tunggal", "sumber"];
const PEMILIK = ["Pemilik BPT", "Pemilik SPBE"];

frappe.ui.form.on("User", {
	refresh(frm) {
		const mode = frappe.boot.bpt_mode;
		if (!MODE_FORM.includes(mode) || frm.doc.name === "Administrator") return;
		frm.toggle_display("sb1", false);
		// a Tab Break is not a field: toggle_display leaves its link; Tab.refresh reads df.hidden
		for (const tab of frm.layout.tabs || []) {
			const f = tab.df.fieldname;
			if (f === "roles_permissions_tab") tab.df.hidden = 1;
			if (f === "settings_tab") tab.df.hidden = frm.is_new() ? 1 : 0;
			tab.refresh();
		}
		frm.set_query("bpt_bpt", () => ({
			filters: { company: frm.doc.bpt_perusahaan || "", bpt_kode: ["is", "set"] },
		}));
		if (mode === "sumber") {
			const df = frappe.meta.get_docfield("User", "bpt_peran", frm.doc.name);
			// an existing owner keeps its value shown; the list offers no owner role
			const opsi = (df?.options || "").split("\n").filter((o) => !PEMILIK.includes(o) || o === frm.doc.bpt_peran);
			frm.set_df_property("bpt_peran", "options", opsi.join("\n"));
			frm.set_df_property(
				"bpt_peran",
				"description",
				"Pemilik BPT/SPBE dibuat dari halaman Lokasi (menu Developer).",
			);
			frm.set_df_property(
				"bpt_sandi",
				"description",
				"Sandi sementara: berlaku 24 jam, wajib diganti saat masuk pertama. Peran yang wajib OTP (System Manager selalu, lainnya menurut Setelan Akses) memindai QR OTP saat masuk.",
			);
		}
	},
	bpt_perusahaan(frm) {
		frm.set_value("bpt_bpt", "");
	},
	validate(frm) {
		// the server refuses it too (pengguna.sebelum); a toast here, no dialog
		if ((frm.doc.bpt_sandi || frm.doc.bpt_sandi_ulang) && frm.doc.bpt_sandi !== frm.doc.bpt_sandi_ulang) {
			frappe.show_alert({ message: "Konfirmasi kata sandi tidak sama.", indicator: "red" });
			frappe.validated = false;
			return;
		}
		frm.bpt_sandi_dikirim = !!frm.doc.bpt_sandi;
	},
	after_save(frm) {
		if (frm.bpt_sandi_dikirim && frappe.boot.bpt_mode === "sumber") {
			frappe.show_alert(
				{ message: "Sandi sementara disimpan. Berlaku 24 jam, wajib diganti saat masuk pertama.", indicator: "green" },
				8,
			);
		}
		frm.bpt_sandi_dikirim = false;
	},
});
