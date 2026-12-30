// Kejadian Gate: bpt/kejadian.py and public/js/kejadian_gate.bundle.js. Desk caches page scripts, so everything lives in the bundle.
frappe.pages["kejadian-gate"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Kejadian Gate", single_column: true });
	frappe.require("kejadian_gate.bundle.js").then(() => bpt.kejadian.pasang(page, wrapper));
};
