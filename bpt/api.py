import frappe
from frappe.utils import formatdate

LANES = ("OK", "T1", "T2", "T3", "T4", "AFKIR")


@frappe.whitelist(methods=["GET"])
def default_plant_floor() -> str | None:
	"""The first BPT (a Plant Floor with a BPT code)."""
	return frappe.db.get_value("Plant Floor", {"bpt_kode": ["is", "set"]}, "name", order_by="creation asc")


@frappe.whitelist(methods=["GET"])
def twin_snapshot(plant_floor: str | None = None) -> dict:
	"""Everything BPT Live shows from the records: the plant, its 14 stations and the latest day's totals.

	The moving cylinders are the twin's own simulation; nothing here describes them."""
	frappe.has_permission("Retest Tabung", "read", throw=True)
	pf = plant_floor or default_plant_floor()
	if not pf or not frappe.db.exists("Plant Floor", pf):
		frappe.throw("Belum ada BPT: buat Plant Floor dengan Kode BPT, atau jalankan bpt.setup.seed_demo.")
	frappe.has_permission("Plant Floor", "read", doc=pf, throw=True)
	plant = frappe.db.get_value(
		"Plant Floor",
		pf,
		["name", "company", "bpt_kode", "bpt_kota", "bpt_wilayah", "bpt_target_harian", "bpt_operator_keliling", "bpt_data_contoh"],
		as_dict=True,
	)
	stations = frappe.get_all(
		"Workstation",
		filters={"plant_floor": pf, "bpt_stasiun": [">", 0]},
		fields=["name", "workstation_name", "workstation_type", "bpt_stasiun", "bpt_jumlah_operator", "status"],
		order_by="bpt_stasiun asc",
	)
	day = frappe.db.sql("select max(tanggal) from `tabRetest Tabung` where plant_floor = %s", pf)[0][0]
	rows = frappe.db.sql(
		"""select status, alasan_afkir, jalur_pas, count(*) n from `tabRetest Tabung`
		where plant_floor = %s and tanggal = %s group by status, alasan_afkir, jalur_pas""",
		(pf, day),
		as_dict=True,
	)
	per_station = dict(
		frappe.db.sql(
			"""select j.langkah, count(*) from `tabJejak Proses Tabung` j join `tabRetest Tabung` r on j.parent = r.name
			where j.parenttype = 'Retest Tabung' and r.plant_floor = %s and r.tanggal = %s group by j.langkah""",
			(pf, day),
		)
	)
	lanes = {lane: sum(r.n for r in rows if r.jalur_pas == lane) for lane in LANES}
	processed = sum(r.n for r in rows)
	lulus = sum(r.n for r in rows if r.status == "Lulus")
	recent_fields = ["name", "tabung", "waktu_baca", "berat_aktual", "jumlah_plat", "jalur_pas", "status", "alasan_afkir"]
	return {
		"plant": {
			"name": plant.name,
			"kode": plant.bpt_kode,
			"area": ", ".join(x for x in (plant.bpt_kota, plant.bpt_wilayah) if x),
			"target": plant.bpt_target_harian or 0,
			"data_contoh": bool(plant.bpt_data_contoh),
		},
		"stations": [
			{
				"no": s.bpt_stasiun,
				"name": s.workstation_name.split(" ", 1)[-1] if s.workstation_name.startswith(f"{plant.bpt_kode}-") else s.workstation_name,
				"workstation": s.name,
				"auto": s.workstation_type != "Manual",
				"operators": s.bpt_jumlah_operator or 0,
				"status": s.status or "Production",
			}
			for s in stations
		],
		"date": str(day) if day else None,
		"date_label": formatdate(day, "d MMM yyyy") if day else "belum ada data",
		"kpis": {
			"processed": processed,
			"lulus": lulus,
			"afkir": processed - lulus,
			"afkir_pengembangan": sum(r.n for r in rows if r.alasan_afkir == "Pengembangan"),
			"afkir_berat": sum(r.n for r in rows if r.alasan_afkir == "Berat"),
			"pass_rate": round(100 * lulus / processed, 1) if processed else 0,
			"lanes": lanes,
			"operators": sum(s.bpt_jumlah_operator or 0 for s in stations) + (plant.bpt_operator_keliling or 0),
		},
		"per_station": {int(k): v for k, v in per_station.items()},
		"recent": frappe.get_all(
			"Retest Tabung", filters={"plant_floor": pf, "tanggal": day}, fields=recent_fields, order_by="waktu_baca desc", limit=6
		),
		"recent_afkir": frappe.get_all(
			"Retest Tabung",
			filters={"plant_floor": pf, "status": "Afkir"},
			fields=recent_fields,
			order_by="waktu_baca desc",
			limit=4,
		),
	}


@frappe.whitelist(methods=["GET"])
def find(q: str) -> dict | None:
	"""Search-box fallback in BPT Live: a Retest Tabung, a Tabung LPG code or a cylinder serial number."""
	q = (q or "").strip()
	for doctype in ("Retest Tabung", "Tabung LPG"):
		if frappe.db.exists(doctype, q) and frappe.has_permission(doctype, "read", doc=q):
			return {"doctype": doctype, "name": q}
	name = frappe.db.get_value("Tabung LPG", {"no_seri": q}, "name")
	if name and frappe.has_permission("Tabung LPG", "read", doc=name):
		return {"doctype": "Tabung LPG", "name": name}
	return None
