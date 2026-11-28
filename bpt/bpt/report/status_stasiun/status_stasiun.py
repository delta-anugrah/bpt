"""Status Stasiun: BPT Live's station table as a report (Jesse 2026-10-22: Pro's reports are the twin's panels, plainer
and not live). Read from api.snapshot (BPT Live's own, without its switch), for every BPT the user may read, so
the numbers are the twin's."""

import frappe

from bpt.api import bpt_terlihat, snapshot

# the twin's words for a station that isn't running (DOWN in tools/port_twin.py); anything else runs
BERHENTI = {"Off": "Mati", "Problem": "Gangguan", "Maintenance": "Perawatan", "Setup": "Persiapan"}


def execute(filters=None):
	f = frappe._dict(filters or {})
	columns = [
		{"fieldname": "plant_floor", "label": "BPT", "fieldtype": "Link", "options": "Plant Floor", "width": 180},
		{"fieldname": "no", "label": "No.", "fieldtype": "Int", "width": 60},
		{"fieldname": "stasiun", "label": "Stasiun", "fieldtype": "Data", "width": 260},
		{"fieldname": "jenis", "label": "Jenis", "fieldtype": "Data", "width": 90},
		{"fieldname": "operator", "label": "Operator", "fieldtype": "Int", "width": 90},
		{"fieldname": "status", "label": "Status", "fieldtype": "Data", "width": 100},
		{"fieldname": "berhenti_sejak", "label": "Berhenti Sejak", "fieldtype": "Datetime", "width": 160},
		{"fieldname": "tanggal", "label": "Tanggal", "fieldtype": "Date", "width": 110},
		{"fieldname": "diproses", "label": "Diproses", "fieldtype": "Int", "width": 100},
	]
	data, operator = [], 0
	for pf in (p for p in bpt_terlihat() if not f.plant_floor or p == f.plant_floor):
		snap = snapshot(pf)
		operator += snap["kpis"]["operators"]
		data += [
			{
				"plant_floor": pf, "no": s["no"], "stasiun": s["name"], "jenis": "Otomatis" if s["auto"] else "Manual",
				"operator": s["operators"], "status": BERHENTI.get(s["status"], "Jalan"), "berhenti_sejak": s["berhenti_sejak"],
				"tanggal": snap["date"], "diproses": snap["per_station"].get(s["no"], 0),
			}
			for s in snap["stations"]
		]
	jalan = sum(d["status"] == "Jalan" for d in data)
	summary = [
		{"label": "Stasiun Jalan", "value": jalan, "datatype": "Int", "indicator": "Green"},
		{"label": "Stasiun Berhenti", "value": len(data) - jalan, "datatype": "Int", "indicator": "Red" if len(data) > jalan else "Grey"},
		{"label": "Operator", "value": operator, "datatype": "Int", "indicator": "Blue"},
	]
	return columns, data, None, None, summary
