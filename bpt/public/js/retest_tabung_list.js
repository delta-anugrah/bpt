// Retest Tabung: Lulus green, Afkir red (Abel 2026-12-09), so a demo's list reads at a glance
frappe.listview_settings["Retest Tabung"] = {
	add_fields: ["status", "alasan_afkir"],
	get_indicator(doc) {
		if (doc.status === "Lulus") return ["Lulus", "green", "status,=,Lulus"];
		if (doc.status === "Afkir") return [doc.alasan_afkir ? "Afkir: " + doc.alasan_afkir : "Afkir", "red", "status,=,Afkir"];
	},
};
