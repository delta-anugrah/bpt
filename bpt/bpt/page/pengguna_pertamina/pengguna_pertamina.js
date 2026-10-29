// Pengguna Pertamina (Admin Pertamina, on-prem copy): bpt/replikasi/akun.py and public/js/pengguna.bundle.js. Desk caches page
// scripts, so everything lives in the bundle.
frappe.pages["pengguna-pertamina"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Pengguna Pertamina", single_column: true });
	frappe.require("pengguna.bundle.js").then(() => (wrapper.pengguna = bpt.pengguna.pasang(page, "pertamina")));
};
