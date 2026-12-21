// CCTV Gate: bpt/cctv.py and public/js/cctv_gate.bundle.js. Desk caches page scripts, so everything lives in the bundle.
// Desk keeps a page's DOM for the whole session: the stream stops while the page is hidden.
frappe.pages["cctv-gate"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "CCTV Gate", single_column: true });
	frappe.require("cctv_gate.bundle.js").then(() => (wrapper.cctv = bpt.cctv.pasang(page, wrapper)));
};
