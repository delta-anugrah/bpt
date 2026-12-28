// Rekap Harian: bpt/bpt/report/rekap_harian/rekap_harian.py. Plain filter objects, fieldname first: Asisten PERTA PAS reads them
// (asisten.filter_laporan).
frappe.query_reports["Rekap Harian"] = {
	filters: [
		{ fieldname: "from_date", label: "Dari Tanggal", fieldtype: "Date", reqd: 1 },
		{ fieldname: "to_date", label: "Sampai Tanggal", fieldtype: "Date", reqd: 1 },
		// BPTs only: an owner of a BPT and an SPBE reads both sites (an SPBE typed in gives no rows)
		{ fieldname: "plant_floor", label: "BPT", fieldtype: "Link", options: "Plant Floor", get_query: () => ({ filters: { bpt_jenis: "BPT" } }) },
	],
	// the last 7 days with retests (bpt.dasbor.hari_terakhir; the sample data stops on its seed day); dates from a link or
	// Asisten stay
	onload(report) {
		bpt.unduh.laporan(report, "rekap_harian");
		if (report.get_filter_value("from_date") && report.get_filter_value("to_date")) return;
		return frappe
			.xcall("bpt.dasbor.hari_terakhir", { plant_floor: report.get_filter_value("plant_floor") }, "GET")
			.then((d) => report.set_filter_value(d));
	},
};
