// The cloud refuses a pushed allocation above 100.000 tabung a day (replikasi/sumber.py, ALOKASI_MAKS), and the
// controller refuses to store one. Stop it in the form first, with a toast instead of the server's dialog. The
// Report grid's in-place edit does not run form scripts: there the server's message is the last fence.
const ALOKASI_MAKS = 100000;

frappe.ui.form.on("Alokasi Tabung", {
	alokasi_harian(frm) {
		if ((frm.doc.alokasi_harian || 0) > ALOKASI_MAKS) {
			frappe.show_alert({ message: "Alokasi paling banyak 100.000 tabung per hari.", indicator: "orange" });
			frm.set_value("alokasi_harian", ALOKASI_MAKS);
		}
	},
});
