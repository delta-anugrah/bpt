// The "Pengguna Baru" form (bpt/pengguna.py), mode tunggal and the cloud (sumber): one BPT role on the first tab, so
// ERPNext's roles checklist, Role Profiles and module access (the whole Roles & Permissions tab) are hidden; a new
// account also gets no Pengaturan tab (desk, theme and API settings are the user's own later). Frappe's own refresh
// shows them again, so this runs after it. On the cloud the owner roles are made on the Bengkel page and a typed
// password is a temporary one (the server refuses both otherwise too).
const MODE_FORM = ["tunggal", "sumber"];
const PEMILIK = ["Pemilik BPT", "Pemilik SPBE"];
// Everyone but a System Manager only ever opens its own profile; it keeps name, e-mail, time zone, the password change
// and Sesi (Abel 2026-12-20: fewer choices). The rest is unused here (email is off, no social login, no API keys) or
// lets a user hide its own notifications or pick a home page BPT blocks. Cosmetic only: the fields stay the user's own.
const RINGKAS_FIELD = [
	"middle_name",
	"language",
	"desk_settings_section",
	"navigation_settings_section",
	"list_settings_section",
	"form_settings_section",
	"document_follow_notifications_section",
	"email_settings",
	"workspace_section",
	"app_section",
	"third_party_authentication",
	"sb3",
	"api_access",
];
const RINGKAS_TAB = ["short_bio", "connections_tab"];
// the Password menu's mail and OTP resets: mail is off, and outside tunggal both are refused (akun.lupa_sandi, blokir),
// so there nobody sees them, our team included (Abel 2026-12-27: "ga works"); a new password goes in Kata Sandi
const RINGKAS_TOMBOL = ["Reset Password", "Reset OTP Secret"];

// Indonesia's three zones only (pengguna.ZONA, which refuses any other new or changed zone; Abel 2026-12-22)
const ZONA = [
	{ value: "Asia/Jakarta", label: "WIB, Asia/Jakarta" },
	{ value: "Asia/Makassar", label: "WITA, Asia/Makassar" },
	{ value: "Asia/Jayapura", label: "WIT, Asia/Jayapura" },
];

function zona(frm) {
	const f = frm.fields_dict.time_zone;
	if (!f) return;
	// Frappe's before_load fills the full list, from a call that may answer after us: this field keeps ours
	if (!f.bpt_zona) {
		const asli = f.set_data.bind(f);
		f.set_data = () => asli(ZONA.map((z) => ({ ...z })));
		f.bpt_zona = true;
	}
	f.set_data();
	if (frm.is_new() && !ZONA.some((z) => z.value === frm.doc.time_zone)) frm.set_value("time_zone", ZONA[0].value);
}

function ringkas(frm) {
	const tim = frappe.user.has_role("System Manager");
	if (!tim || frappe.boot.bpt_mode !== "tunggal")
		for (const label of RINGKAS_TOMBOL) frm.remove_custom_button(label, "Password");
	if (tim) return;
	frm.toggle_display(RINGKAS_FIELD, false);
	for (const tab of frm.layout.tabs || []) {
		if (!RINGKAS_TAB.includes(tab.df.fieldname)) continue;
		tab.df.hidden = 1;
		tab.refresh();
	}
	frm.fields_dict.change_password?.collapse(false);
	// comments, the activity timeline and the side panel (assign, attach, tag, share, like)
	frm.footer?.wrapper.addClass("hide");
	frm.page.sidebar.addClass("hide");
}

frappe.ui.form.on("User", {
	before_load(frm) {
		zona(frm);
	},
	refresh(frm) {
		zona(frm);
		ringkas(frm);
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
		frm.set_query("bpt_pantau", () => ({ filters: { bpt_jenis: "SPBE", bpt_kode: ["is", "set"] } }));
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
