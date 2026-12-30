// Pantau SPBE: bpt/pantau.py and public/js/pantau_spbe.bundle.js. Desk caches page scripts, so everything lives in the bundle.
frappe.pages["pantau-spbe"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Pantau SPBE", single_column: true });
	frappe.require("pantau_spbe.bundle.js").then(() => bpt.pantau.pasang(page, wrapper));
};
