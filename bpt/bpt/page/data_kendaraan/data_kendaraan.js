// Data Kendaraan: bpt/spbe.py `data` and public/js/data_kendaraan.bundle.js. Desk caches page scripts, so everything lives in the bundle.
frappe.pages["data-kendaraan"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Data Kendaraan", single_column: true });
	frappe.require("data_kendaraan.bundle.js").then(() => (wrapper.kendaraan = bpt.kendaraan.pasang(page, wrapper)));
};
