// Master SPBE: bpt/master_spbe.py and public/js/master_spbe.bundle.js. Desk caches page scripts, so everything lives in the bundle.
frappe.pages["master-spbe"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Master SPBE", single_column: true });
	frappe.require("master_spbe.bundle.js").then(() => (wrapper.master = bpt.master.pasang(page, wrapper)));
};
