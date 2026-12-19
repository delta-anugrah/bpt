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

// Every field in a dialog on an SPBE screen gets a placeholder when its code gave none (Abel 2026-12-20): "Pilih …"
// for a choice, "Ketik …" for typing, from its label without the "(boleh kosong)" note. A Select shows it while empty.
const KATA = { Select: "Pilih", Link: "Cari", "Small Text": "Tulis", Text: "Tulis" };
const WAKTU = { Date: "Pilih tanggal", Datetime: "Pilih tanggal dan jam", Time: "Pilih jam" };
const KETIK = ["Data", "Int", "Float", "Currency", "Small Text", "Text", "Password"];
bpt.fiori.placeholder = function (df) {
	if (df.placeholder || !df.label || df.read_only) return;
	if (WAKTU[df.fieldtype]) return void (df.placeholder = WAKTU[df.fieldtype]);
	if (!(df.fieldtype in KATA) && !KETIK.includes(df.fieldtype)) return;
	let nama = df.label.replace(/\s*\(.*?\)\s*/g, " ").trim();
	if (/^[A-Z][a-z]/.test(nama)) nama = nama[0].toLowerCase() + nama.slice(1); // keep SPBE, MOR, RFID as written
	df.placeholder = frappe.utils.escape_html(`${KATA[df.fieldtype] || "Ketik"} ${nama}`);
};
const make = frappe.ui.FieldGroup.prototype.make;
frappe.ui.FieldGroup.prototype.make = function (...a) {
	if (bpt.fiori.aktif()) (this.fields || []).forEach(bpt.fiori.placeholder);
	return make.apply(this, a);
};
