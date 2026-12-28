// Status Stasiun: bpt/bpt/report/status_stasiun/status_stasiun.py. Plain filter objects, fieldname first: Asisten PERTA PAS
// reads them (asisten.filter_laporan).
frappe.query_reports["Status Stasiun"] = {
	// BPTs only: an owner of a BPT and an SPBE reads both sites (an SPBE typed in gives no rows)
	filters: [{ fieldname: "plant_floor", label: "BPT", fieldtype: "Link", options: "Plant Floor", get_query: () => ({ filters: { bpt_jenis: "BPT" } }) }],
	onload: (report) => bpt.unduh.laporan(report, "status_stasiun"),
};
