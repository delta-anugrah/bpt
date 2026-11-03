import frappe
from frappe.utils import formatdate

from bpt import alokasi, peran

LANES = ("OK", "T1", "T2", "T3", "T4", "AFKIR")


@frappe.whitelist(methods=["GET"])
def default_plant_floor() -> str | None:
	"""The first BPT (a Plant Floor with a BPT code) this user may read (bpt/peran.py)."""
	return next(iter(bpt_terlihat()), None)


def bpt_terlihat() -> list[str]:
	"""The BPTs this user may read, oldest first: every BPT for Pertamina, its own for an owner or operator. BPTs only
	(peran.BPT): an owner's SPBE is in its scope, not on BPT screens."""
	return frappe.get_list("Plant Floor", filters=peran.BPT, pluck="name", order_by="creation asc")


def _hari(pf: str):
	"""The latest day with retests at `pf`, and that day's counts by status, reject reason and PAS lane. `functional_test`:
	the cylinders that went through the uji tekan station's pressure test (8 by default, 3 at SMD, 9 at CYM) (p1 is read only there: R2 and a Bocor afkir skip it)."""
	day = frappe.db.sql("select max(tanggal) from `tabRetest Tabung` where plant_floor = %s", pf)[0][0]
	rows = frappe.db.sql(
		"""select status, alasan_afkir, jalur_pas, count(*) n, sum(p1 > 0) uji from `tabRetest Tabung`
		where plant_floor = %s and tanggal = %s group by status, alasan_afkir, jalur_pas""",
		(pf, day),
		as_dict=True,
	)
	processed = sum(r.n for r in rows)
	lulus = sum(r.n for r in rows if r.status == "Lulus")
	kpis = {
		"processed": processed,
		"lulus": lulus,
		"afkir": processed - lulus,
		"pass_rate": round(100 * lulus / processed, 1) if processed else 0,
		"functional_test": int(sum(r.uji or 0 for r in rows)),
	}
	return day, rows, kpis


@frappe.whitelist(methods=["GET"])
def peta() -> dict:
	"""The Pertamina map in BPT Live: the BPTs this user may read, where they are, and their latest day."""
	frappe.has_permission("Retest Tabung", "read", throw=True)
	sites = frappe.get_list(
		"Plant Floor",
		filters=peran.BPT,  # BPTs only: the bundle's TWIN_SENDIRI and map copies know no SPBE
		fields=["name", "bpt_kode", "bpt_kota", "bpt_wilayah", "bpt_lintang", "bpt_bujur", "bpt_data_contoh", "bpt_mor"],
		order_by="creation asc",
	)
	out = []
	for p in sites:
		day, _, kpis = _hari(p.name)
		out.append(
			{
				"name": p.name,
				"kode": p.bpt_kode,
				"area": ", ".join(x for x in (p.bpt_kota, p.bpt_wilayah) if x),
				"mor": int(p.bpt_mor.split()[-1]) if p.bpt_mor else None,
				"lintang": p.bpt_lintang or None,
				"bujur": p.bpt_bujur or None,
				"data_contoh": bool(p.bpt_data_contoh),
				"date_label": formatdate(day, "d MMM yyyy") if day else "belum ada data",
				"kpis": kpis,
			}
		)
	# a Pertamina MOR user's map opens on its region (bpt/peran.py)
	mor = frappe.db.get_value("User", frappe.session.user, "bpt_mor") if peran.PERTAMINA_MOR in frappe.get_roles() else None
	# Pertamina's registered list for the map copies, only to whom may see it (never in the public bundle)
	return {"sites": out, "mor": int(mor.split()[-1]) if mor else None, "terdaftar": alokasi.terdaftar_terlihat()}


@frappe.whitelist(methods=["GET"])
def twin_snapshot(plant_floor: str | None = None) -> dict:
	"""Everything BPT Live shows from the records: the plant, its stations (§7 order) and the latest day's totals.

	The moving cylinders are the twin's own simulation; nothing here describes them."""
	frappe.has_permission("Retest Tabung", "read", throw=True)
	pf = plant_floor or default_plant_floor()
	# one answer for "no such BPT" and "not yours", so nobody learns another company's BPT names; an SPBE is no BPT (its
	# own twin comes in Phase 3)
	if not isinstance(pf, str) or not frappe.db.exists("Plant Floor", peran.BPT | {"name": pf}) or not peran.boleh("Plant Floor", "read", doc=pf):
		frappe.throw("Belum ada BPT yang bisa Anda lihat.", frappe.PermissionError if pf else frappe.ValidationError)
	plant = frappe.db.get_value(
		"Plant Floor",
		pf,
		["name", "company", "bpt_kode", "bpt_kota", "bpt_wilayah", "bpt_target_harian", "bpt_operator_keliling", "bpt_data_contoh"],
		as_dict=True,
	)
	stations = frappe.get_all(
		"Workstation",
		filters={"plant_floor": pf, "bpt_stasiun": [">", 0]},
		fields=[
			"name", "workstation_name", "workstation_type", "bpt_stasiun", "bpt_kunci", "bpt_jumlah_operator", "status",
			"bpt_mati_sejak",
		],
		order_by="bpt_stasiun asc",
	)
	day, rows, totals = _hari(pf)
	per_station = dict(
		frappe.db.sql(
			"""select j.langkah, count(*) from `tabJejak Proses Tabung` j join `tabRetest Tabung` r on j.parent = r.name
			where j.parenttype = 'Retest Tabung' and r.plant_floor = %s and r.tanggal = %s group by j.langkah""",
			(pf, day),
		)
	)
	lanes = {lane: sum(r.n for r in rows if r.jalur_pas == lane) for lane in LANES}
	recent_fields = ["name", "tabung", "waktu_baca", "berat_aktual", "jumlah_plat", "jalur_pas", "status", "alasan_afkir"]
	buka_ws = peran.boleh("Workstation")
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
				# the twin places a record by this role key, not by `no` (setup.KUNCI; Jesse 2026-10-29)
				"kunci": s.bpt_kunci or None,
				"name": s.workstation_name.split(" ", 1)[-1] if s.workstation_name.startswith(f"{plant.bpt_kode}-") else s.workstation_name,
				# the twin's "Buka workstation" link: only for who may open it (not Pertamina, not the Pro package)
				"workstation": s.name if buka_ws else None,
				"auto": s.workstation_type != "Manual",
				"operators": s.bpt_jumlah_operator or 0,
				"status": s.status or "Production",
				"berhenti_sejak": s.bpt_mati_sejak,  # Laporan's Status Stasiun; the twin doesn't show it
			}
			for s in stations
		],
		"date": str(day) if day else None,
		"date_label": formatdate(day, "d MMM yyyy") if day else "belum ada data",
		"kpis": {
			**totals,
			"afkir_pengembangan": sum(r.n for r in rows if r.alasan_afkir == "Pengembangan"),
			"afkir_berat": sum(r.n for r in rows if r.alasan_afkir == "Berat"),
			"afkir_bocor": sum(r.n for r in rows if r.alasan_afkir == "Bocor"),
			"afkir_tebal": sum(r.n for r in rows if r.alasan_afkir == "Tebal Plat"),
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
		if frappe.db.exists(doctype, q) and peran.boleh(doctype, "read", doc=q):
			return {"doctype": doctype, "name": q}
	name = frappe.db.get_value("Tabung LPG", {"no_seri": q}, "name")
	if name and peran.boleh("Tabung LPG", "read", doc=name):
		return {"doctype": "Tabung LPG", "name": name}
	return None
