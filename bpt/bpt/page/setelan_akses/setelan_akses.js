// Setelan Akses (System Manager, modes tunggal/sumber): bpt/akses.py and public/js/setelan_akses.bundle.js. Desk
// caches page scripts, so everything lives in the bundle.
frappe.pages["setelan-akses"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Setelan Akses", single_column: true });
	frappe.require("setelan_akses.bundle.js").then(() => (wrapper.akses = bpt.akses.pasang(page)));
};
frappe.pages["setelan-akses"].on_page_show = function (wrapper) {
	wrapper.akses?.muat();
};
