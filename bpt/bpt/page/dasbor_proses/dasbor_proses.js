// Dasbor Proses: bpt/dasbor.py and public/js/dasbor.bundle.js. Desk caches page scripts, so everything lives in the bundle.
frappe.pages["dasbor-proses"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Dasbor Proses", single_column: true });
	frappe.require("dasbor.bundle.js").then(() => (wrapper.dasbor = bpt.dasbor.pasang(page)));
};
