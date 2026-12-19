// SPBE screens in the look of SAP Fiori Horizon (Abel 2026-12-19: Pertamina's people use mySAP every day). This only
// sets `body.bpt-fiori` while an SPBE screen is open; the look itself is fiori_*.bundle.css. An SPBE screen is one of
// the SPBE pages, or any route opened under one of the SPBE sidebars (Plant Floor, Workstation and Downtime lists under
// SPBE's sidebar). BPT screens never get it.
frappe.provide("bpt.fiori");

const HALAMAN = ["spbe-live", "dokumen-spa-lo", "master-spbe", "data-kendaraan", "laporan-spbe"];
const SIDEBAR = ["SPBE", "Master SPBE", "Laporan SPBE", "Data Kendaraan", "Dokumen SPA LO", "Dokumen SPA/LO"];

bpt.fiori.aktif = function () {
	const r = frappe.get_route?.() || [];
	if (HALAMAN.includes(r[0])) return true;
	if (!r.length || r[0] === "" || r[0] === "desktop") return false; // Desk's home holds both sides' tiles
	return SIDEBAR.includes(frappe.app?.sidebar?.sidebar_title);
};

function terapkan() {
	document.body.classList.toggle("bpt-fiori", !!bpt.fiori.aktif());
}
// the sidebar is set up after the route changes, so look again once it has settled
frappe.router.on("change", () => {
	terapkan();
	setTimeout(terapkan, 150);
	setTimeout(terapkan, 600);
});
$(document).on("page-change app_ready", terapkan);
$(terapkan);
