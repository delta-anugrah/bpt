// Wajah Gagal: bpt/wajah_gagal.py and public/js/wajah_gagal.bundle.js. Desk caches page scripts, so everything lives in the bundle.
frappe.pages["wajah-gagal"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Wajah Gagal", single_column: true });
	frappe.require("wajah_gagal.bundle.js").then(() => bpt.wajah.pasang(page));
};
