// Bengkel (System Manager, cloud): bpt/bengkel.py and public/js/bengkel.bundle.js. Desk caches page scripts, so
// everything lives in the bundle.
frappe.pages["bengkel"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Bengkel", single_column: true });
	frappe.require("bengkel.bundle.js").then(() => (wrapper.bengkel = bpt.bengkel.pasang(page)));
};
// back on the page: hook the live refresh again (a list view in between drops every list_update handler)
frappe.pages["bengkel"].on_page_show = function (wrapper) {
	wrapper.bengkel?.tampil();
};
