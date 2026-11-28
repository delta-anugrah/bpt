"""Drop `kamera_yakin` from Retest Tabung's Version rows (leak hunt 2026-11-18): a Version's diff reached every reader
of the retest through getdoc's docinfo, permlevel ignored, so nexio's confidence (permlevel 1 since v0.0.37) was still
readable. `kamera._pasang` writes no Version since; this cleans the rows written before. Version is not replicated."""

import json

import frappe


def execute():
	for v in frappe.get_all(
		"Version",
		filters={"ref_doctype": "Retest Tabung", "data": ["like", "%kamera_yakin%"]},
		fields=["name", "data"],
	):
		try:
			data = json.loads(v.data)
		except ValueError:
			continue
		data["changed"] = [c for c in data.get("changed") or [] if not (c and c[0] == "kamera_yakin")]
		if not any(data.get(k) for k in ("changed", "added", "removed", "row_changed")):
			frappe.db.delete("Version", v.name)
		else:
			frappe.db.set_value("Version", v.name, "data", json.dumps(data, indent=1), update_modified=False)
