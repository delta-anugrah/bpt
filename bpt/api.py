import frappe
from frappe.utils import formatdate, get_datetime, now_datetime

from bpt import akses, alokasi, ingatan, peran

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
	the cylinders that went through the uji tekan station's pressure test (8 by default, 3 at SMD, 9 at CMG) (p1 is read only there: R2 and a Bocor afkir skip it)."""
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


def _hari_singgah(pf: str):
	"""_hari, cached until the BPT's next change (utils.publish raises its version) or a minute (bpt/ingatan.py): the map
	read it for every BPT on every refetch (68 queries for Pertamina), the twin on each of its users' refetches. Only
	for screens; the seed and the checks read _hari itself."""
	return ingatan.ingat("hari", [pf, ingatan.versi(pf)], lambda: _hari(pf))


def _per_stasiun(pf: str, day) -> dict:
	"""Cylinders per station number at `pf` on `day` (the trail's steps), cached like _hari_singgah: it joins Jejak
	Proses Tabung, the largest table."""

	def hitung():
		return {
			int(k): v
			for k, v in frappe.db.sql(
				"""select j.langkah, count(*) from `tabJejak Proses Tabung` j join `tabRetest Tabung` r on j.parent = r.name
				where j.parenttype = 'Retest Tabung' and r.plant_floor = %s and r.tanggal = %s group by j.langkah""",
				(pf, day),
			)
		}

	return ingatan.ingat("per_stasiun", [pf, day, ingatan.versi(pf)], hitung)


@frappe.whitelist(methods=["GET"])
def peta() -> dict:
	"""The Pertamina map in BPT Live: the BPTs this user may read, where they are, and their latest day."""
	akses.wajib("bpt_live")
	frappe.has_permission("Retest Tabung", "read", throw=True)
	sites = frappe.get_list(
		"Plant Floor",
		filters=peran.BPT,  # BPTs only: the bundle's TWIN_SENDIRI and map copies know no SPBE
		fields=["name", "bpt_kode", "bpt_kota", "bpt_wilayah", "bpt_lintang", "bpt_bujur", "bpt_data_contoh", "bpt_mor"],
		order_by="creation asc",
	)
	# a deactivated bengkel (bengkel.aktifkan, Abel 2026-11-06) stays on the map, marked: the flag is permlevel 1, so it is
	# read past get_list's field permissions, for the BPTs get_list already scoped
	nonaktif = set(
		frappe.get_all("Plant Floor", filters={"name": ("in", [p.name for p in sites]), "bpt_nonaktif": 1}, pluck="name")
	) if sites else set()
	out = []
	for p in sites:
		day, _, kpis = _hari_singgah(p.name)
		out.append(
			{
				"name": p.name,
				"kode": p.bpt_kode,
				"area": ", ".join(x for x in (p.bpt_kota, p.bpt_wilayah) if x),
				"mor": int(p.bpt_mor.split()[-1]) if p.bpt_mor else None,
				"lintang": p.bpt_lintang or None,
				"bujur": p.bpt_bujur or None,
				"data_contoh": bool(p.bpt_data_contoh),
				"nonaktif": p.name in nonaktif,
				"date_label": formatdate(day, "d MMM yyyy") if day else "belum ada data",
				"kpis": kpis,
			}
		)
	# a Pertamina MOR user's map opens on its region (bpt/peran.py)
	mor = frappe.db.get_value("User", frappe.session.user, "bpt_mor") if peran.PERTAMINA_MOR in frappe.get_roles() else None
	# Pertamina's registered list for the map copies, only to whom may see it (never in the public bundle)
	terdaftar = alokasi.terdaftar_terlihat()
	alokasi.otomasi_peta(out, terdaftar)  # each pin's colour (Samuel 2026-11-13)
	alokasi.nama_situs(terdaftar, {s["name"] for s in out})  # a site registered under another name: no copy beside it
	return {"sites": out, "mor": int(mor.split()[-1]) if mor else None, "terdaftar": terdaftar}


@frappe.whitelist(methods=["GET"])
def twin_snapshot(plant_floor: str | None = None) -> dict:
	"""BPT Live's snapshot, behind its Setelan Akses switch. Status Stasiun and the Asisten read `snapshot` itself:
	their own switches decide them."""
	akses.wajib("bpt_live")
	return snapshot(plant_floor)


def snapshot(plant_floor: str | None = None) -> dict:
	"""Everything BPT Live shows from the records: the plant, its stations (§7 order) and the latest day's totals.

	The moving cylinders are the twin's own simulation; nothing here describes them."""
	frappe.has_permission("Retest Tabung", "read", throw=True)
	pf = plant_floor or default_plant_floor()
	# one answer for "no such BPT" and "not yours", so nobody learns another company's BPT names; an SPBE is no BPT (its
	# own twin is the page spbe-live)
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
	day, rows, totals = _hari_singgah(pf)
	per_station = _per_stasiun(pf, day)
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
		"per_station": per_station,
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
		# station 12's camera (bpt/kamera.py): the newest panoramas; the private file URL opens only for who may read
		# the retest. No confidence: who read a cylinder (nexio, Claude, the team) is internal (bpt/baca_manual.py)
		"kamera": frappe.get_all(
			"Retest Tabung",
			filters={"plant_floor": pf, "foto_kamera": ["is", "set"]},
			fields=[
				"name",
				"tabung",
				"waktu_baca",
				"kamera_status",
				"kamera_no_seri",
				"kamera_produksi",
				"kamera_cocok",
				"foto_kamera",
			],
			order_by="creation desc",
			limit=6,
		),
	}


@frappe.whitelist(methods=["GET"])
def status_salinan() -> dict | None:
	"""BPT Live's "Data per" badge on the on-prem copy: when its data was last current with the cloud.

	None everywhere but a copy, and for a signed-in user who may not open the BPT Live page. Guest is refused.
	Status Replikasi is System Manager read only, so it is read here with no permission check, and only these three
	derived values leave: `data_per` ("HH:MM" in the site's time zone, "" when never pulled), `jeda_menit` (whole
	minutes since then, 0 when never pulled) and `tahap`. Never the cursor, the reason code or any error."""
	from bpt.replikasi import salinan_atau_asing
	from bpt.replikasi.salinan import STATUS

	if frappe.session.user == "Guest":
		raise frappe.PermissionError
	if not salinan_atau_asing():  # an unknown mode counts as a copy
		return None
	try:  # a copy not yet migrated has no Status Replikasi table: the badge stays silent, never a 500
		if not frappe.get_cached_doc("Page", "bpt-live").is_permitted():
			return None
		terakhir = frappe.db.get_single_value(STATUS, "data_per")
		tahap = frappe.db.get_single_value(STATUS, "tahap")
	except Exception:
		frappe.clear_last_message()
		return None
	hasil = {"data_per": "", "jeda_menit": 0, "tahap": tahap if tahap in ("Normal", "Gagal", "Berhenti") else ""}
	waktu = get_datetime(terakhir) if terakhir else None
	if waktu and waktu.year > 2000:  # a cleared Datetime can read back as 0001-01-01
		hasil["data_per"] = waktu.strftime("%H:%M")
		hasil["jeda_menit"] = max(0, int((now_datetime() - waktu).total_seconds() // 60))
	return hasil


@frappe.whitelist(methods=["GET"])
def find(q: str) -> dict | None:
	"""Search-box fallback in BPT Live: a Retest Tabung, a Tabung LPG code or a cylinder serial number."""
	q = (q or "").strip()
	for doctype in ("Retest Tabung", "Tabung LPG"):
		if frappe.db.exists(doctype, q) and peran.boleh(doctype, "read", doc=q):
			return {"doctype": doctype, "name": q}
	# a serial is not unique (a machine can create a cylinder with another BPT's serial): the first match the
	# user may read, never the first match overall checked afterwards, which would hide the user's own cylinder
	if q and peran.boleh("Tabung LPG", "read"):
		for name in frappe.get_list("Tabung LPG", filters={"no_seri": q}, pluck="name", limit=20):
			if peran.boleh("Tabung LPG", "read", doc=name):
				return {"doctype": "Tabung LPG", "name": name}
	return None
