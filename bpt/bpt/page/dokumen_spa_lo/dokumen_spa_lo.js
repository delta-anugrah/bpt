// Dokumen SPA/LO: bpt/dokumen_spbe.py and public/js/dokumen_spa_lo.bundle.js. Desk caches page scripts, so everything lives in the bundle.
frappe.pages["dokumen-spa-lo"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Dokumen SPA/LO", single_column: true });
	frappe.require("dokumen_spa_lo.bundle.js").then(() => (wrapper.dokumen = bpt.dokumen.pasang(page, wrapper)));
};
