// Status Stasiun: bpt/bpt/report/status_stasiun/status_stasiun.py. Plain filter objects, fieldname first: Asisten BPT
// reads them (asisten.filter_laporan).
frappe.query_reports["Status Stasiun"] = {
	filters: [{ fieldname: "plant_floor", label: "BPT", fieldtype: "Link", options: "Plant Floor" }],
};
