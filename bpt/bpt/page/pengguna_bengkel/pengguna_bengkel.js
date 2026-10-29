// Pengguna Bengkel (Pemilik BPT, cloud): bpt/replikasi/akun_pemilik.py and public/js/pengguna.bundle.js. Desk caches page
// scripts, so everything lives in the bundle.
frappe.pages["pengguna-bengkel"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Pengguna Bengkel", single_column: true });
	frappe.require("pengguna.bundle.js").then(() => (wrapper.pengguna = bpt.pengguna.pasang(page, "bengkel")));
};
