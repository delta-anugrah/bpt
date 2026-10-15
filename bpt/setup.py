import random
from datetime import datetime, time, timedelta

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission
from frappe.utils import add_years, getdate, now_datetime, nowdate

from bpt import rbs

ROLE = "BPT User"
# The twin's 14 stations: (number, name, workstation type, fixed operators). Manual = an operator works there.
# Station 14 has no fixed operator: the seal-tape operators come out to load the truck. The troli and the
# unhook operator have no station; they are the plant floor's `bpt_operator_keliling`.
STATIONS = [
	(1, "Pengosongan Gas", "Otomatis", 0),
	(2, "Uji Kebocoran", "Otomatis", 0),
	(3, "Uji Hidrostatik", "Otomatis", 0),
	(4, "Cek Fisik", "Otomatis", 0),
	(5, "Cek Berat", "Otomatis", 0),
	(6, "Plat + Las", "Manual", 2),
	(7, "Lepas Katup", "Otomatis", 0),
	(8, "Uji Katup", "Otomatis", 0),
	(9, "Seal Tape Katup", "Manual", 2),
	(10, "Sandblast", "Manual", 1),
	(11, "Cat Ulang", "Manual", 2),
	(12, "Uji Kebocoran Ulang", "Otomatis", 0),
	(13, "Tebal Cat", "Manual", 1),
	(14, "Timbang Akhir", "Manual", 0),
]
SUMBER = {
	1: "Rak purging · sensor tekanan",
	2: "Rangka uji bocor · sensor",
	3: "Kit audit S1 · CAM 1",
	4: "Press straightener · kamera",
	5: "PERTA PAS · CAM 2 · timbangan",
	6: "Gudang las · operator las",
	7: "Mesin lepas katup",
	8: "Bangku uji katup",
	9: "Mesin seal tape",
	10: "Shot blasting",
	11: "Booth cat · konveyor gantung",
	12: "Rangka uji bocor · sensor",
	13: "Alat ukur tebal cat",
	14: "Timbangan inline",
}
# minutes from the PERTA PAS weighing (station 5) to each station; the troli and the paint chain add the waits
MENIT = {1: -6, 2: -4.5, 3: -3, 4: -1.5, 5: 0, 6: 8, 7: 14, 8: 15, 9: 16, 10: 20, 11: 35, 12: 50, 13: 52, 14: 55}
PABRIKAN = ["DLC", "BRP", "RSPK", "WIK", "MKT"]


def ensure_setup():
	"""Custom fields, workstation types and read access for BPT users. Safe to run again (install and migrate)."""
	create_custom_fields(
		{
			"Plant Floor": [
				dict(fieldname="bpt_sec", fieldtype="Section Break", label="BPT", insert_after="company"),
				dict(fieldname="bpt_kode", fieldtype="Data", label="Kode BPT", insert_after="bpt_sec"),
				dict(fieldname="bpt_kota", fieldtype="Data", label="Kota / Kabupaten", insert_after="bpt_kode"),
				dict(fieldname="bpt_wilayah", fieldtype="Data", label="Wilayah", insert_after="bpt_kota"),
				dict(fieldname="bpt_col", fieldtype="Column Break", insert_after="bpt_wilayah"),
				dict(fieldname="bpt_target_harian", fieldtype="Int", label="Target Harian (tabung)", insert_after="bpt_col"),
				dict(
					fieldname="bpt_operator_keliling",
					fieldtype="Int",
					label="Operator Keliling",
					description="Operator tanpa stasiun tetap (troli, turun gantungan)",
					insert_after="bpt_target_harian",
				),
				dict(fieldname="bpt_data_contoh", fieldtype="Check", label="Data Contoh", insert_after="bpt_operator_keliling"),
			],
			"Workstation": [
				dict(
					fieldname="bpt_stasiun",
					fieldtype="Int",
					label="Stasiun BPT (1–14)",
					insert_after="workstation_type",
					in_list_view=1,
				),
				dict(fieldname="bpt_jumlah_operator", fieldtype="Int", label="Jumlah Operator", insert_after="bpt_stasiun"),
			],
		},
		update=True,
	)
	for wtype in ("Otomatis", "Manual"):
		if not frappe.db.exists("Workstation Type", wtype):
			frappe.get_doc({"doctype": "Workstation Type", "workstation_type": wtype}).insert(ignore_permissions=True)
	# the twin reads its plant floor and stations; ERPNext only grants these to System / Manufacturing roles
	for dt in ("Plant Floor", "Workstation", "Workstation Type"):
		if frappe.db.exists("Role", ROLE) and not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": ROLE, "permlevel": 0}):
			add_permission(dt, ROLE)


def seed_demo(days: int = 7, per_day: int = 1450, seed: int = 26) -> str:
	"""Sample BPT for the demo (DATA CONTOH): PT Sumedang Indah, its 14 stations and `days` of retests ending today.

	Explicit only (never on install). Idempotent: the plant and stations are created once and records are only
	seeded when the plant has none. Bulk-inserted, so the RBS rules are applied here (same functions as validate)."""
	ensure_setup()
	pf = "PT Sumedang Indah"
	if not frappe.db.exists("Plant Floor", pf):
		company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
		frappe.get_doc(
			{
				"doctype": "Plant Floor",
				"floor_name": pf,
				"company": company,
				"bpt_kode": "SMD",
				"bpt_kota": "Kab. Sumedang",
				"bpt_wilayah": "Jawa Barat",
				"bpt_target_harian": 2000,
				"bpt_operator_keliling": 2,
				"bpt_data_contoh": 1,
			}
		).insert(ignore_permissions=True)
	for no, name, wtype, ops in STATIONS:
		wname = f"SMD-{no:02d} {name}"
		if not frappe.db.exists("Workstation", wname):
			frappe.get_doc(
				{
					"doctype": "Workstation",
					"workstation_name": wname,
					"plant_floor": pf,
					"workstation_type": wtype,
					"bpt_stasiun": no,
					"bpt_jumlah_operator": ops,
					"production_capacity": 1,
					"status": "Production",
				}
			).insert(ignore_permissions=True)
	if frappe.db.exists("Retest Tabung", {"plant_floor": pf}):
		frappe.db.commit()
		return "plant and stations ready; retest records already seeded"

	rng, today, now = random.Random(seed), getdate(nowdate()), now_datetime()
	std = {"creation": now, "modified": now, "owner": "Administrator", "modified_by": "Administrator", "docstatus": 0}
	tabung, retest, jejak, used = [], [], [], set()
	n = 0
	for back in range(days - 1, -1, -1):
		day = today - timedelta(days=back)
		for secs in sorted(rng.uniform(7 * 3600, 16 * 3600) for _ in range(round(rng.gauss(per_day, 60)))):
			n += 1
			name, waktu = f"RTB-{n:07d}", datetime.combine(day, time()) + timedelta(seconds=secs)
			code = None
			while not code or code in used:
				kode, seri = rng.choice(PABRIKAN), str(rng.randrange(10**6, 10**7))
				code = f"{kode}-{seri}"
			used.add(code)
			hydro = rng.random() < 0.0065
			berat = not hydro and rng.random() < 0.013
			p1 = rng.randint(30, 36)
			p2 = rng.randint(4, 5) if hydro else rng.randint(0, 2)
			g = None if hydro else int(round(rng.uniform(4640, 4749) if berat else rng.uniform(4760, 5040), -1))   # 10 g steps
			alasan = rbs.alasan_afkir(g, p1, p2)
			plat = rbs.jumlah_plat(g) if g else None
			akhir = rbs.berat_akhir(g) if g and not alasan else None
			lane = rbs.jalur(g, p1, p2)
			retest.append(
				{
					**std, "name": name, "tabung": code, "plant_floor": pf, "waktu_baca": waktu, "tanggal": day, "retest_ke": 1,
					"status": "Afkir" if alasan else "Lulus", "alasan_afkir": alasan or "", "jalur_pas": lane, "source": "Mesin",
					"berat_tertulis": 5.0, "berat_aktual": g / 1000 if g else None, "jumlah_plat": plat,
					"berat_akhir": akhir / 1000 if akhir else None, "p1": p1, "p2": p2,
					"persen_pengembangan": rbs.persen_pengembangan(p1, p2),
					"kode_stempel": f"{day:%m%y}-SMD" if not alasan else "", "stempel_terbaca": 0 if alasan else 1,
				}
			)
			tabung.append(
				{
					**std, "name": code, "tabung_code": code, "kode_pabrikan": kode, "no_seri": seri,
					"tahun_pembuatan": rng.randint(2008, 2021), "berat_tertulis": 5.0, "status": "Afkir" if alasan else "Beredar",
					"retest_terakhir": day, "bpt_terakhir": pf, "retest_berikutnya": None if alasan else add_years(day, rbs.INTERVAL_TAHUN),
					"jumlah_retest": 1,
				}
			)
			last = 3 if alasan == "Pengembangan" else 5 if alasan == "Berat" else 14
			idx = 0
			for k in range(1, last + 1):
				if (k == 6 and not plat) or (k == 13 and n % 20):  # no plates needed: no gudang las; tebal cat samples 1 in 20
					continue
				idx += 1
				jam = (waktu + timedelta(minutes=MENIT[k] + rng.uniform(0, 1))).time().replace(microsecond=0)
				gagal = k == last and alasan is not None
				jejak.append(
					{
						**std, "name": f"{name}-{k:02d}", "parent": name, "parenttype": "Retest Tabung", "parentfield": "jejak_proses",
						"idx": idx, "langkah": k, "stasiun": STATIONS[k - 1][1], "waktu": jam, "sumber": SUMBER[k],
						"hasil": _hasil(k, g, plat, akhir, p1, p2, gagal, rng), "status": "Gagal" if gagal else "Lulus",
						"bukti": f"IMG-SMD-{k:02d}-{jam:%H%M%S}.jpg" if k in (3, 5) else "",
					}
				)
	_bulk("Tabung LPG", tabung)
	_bulk("Retest Tabung", retest)
	_bulk("Jejak Proses Tabung", jejak)
	frappe.db.sql(
		"insert into `tabSeries` (name, current) values ('RTB-', %s) on duplicate key update current = greatest(current, %s)",
		(n, n),
	)
	frappe.db.commit()
	return f"seeded {len(retest)} retests, {len(tabung)} cylinders, {len(jejak)} trail rows for {pf}"


def _kg(g: int) -> str:
	return f"{g / 1000:.2f}".replace(".", ",")


def _hasil(k, g, plat, akhir, p1, p2, gagal, rng) -> str:
	exp = rbs.persen_pengembangan(p1, p2)
	if k == 3:
		return f"P2/P1 {exp:.1f}% · gagal".replace(".", ",") if gagal else f"31,{1 + int(exp) % 3} kg/cm² · P1 {p1} / P2 {p2}"
	if k == 5:
		return f"{_kg(g)} kg → afkir" if gagal else f"{_kg(g)} kg → jalur {rbs.jalur(g, p1, p2)}"
	if k == 6:
		return f"{plat} plat · {_kg(akhir)} kg"
	if k == 13:
		return f"{rng.randint(60, 80)} µm"
	if k == 14:
		return f"{_kg(akhir)} kg (4,95–5,05)"
	return {1: "Sisa 0,0 bar", 2: "Tanpa bocor", 4: "Tanpa penyok", 7: "Katup dilepas", 8: "Katup rapat",
		9: "Katup diseal tape", 10: "Siklus selesai", 11: "Selesai", 12: "Tanpa bocor"}[k]


def _bulk(doctype: str, rows: list[dict]):
	if rows:
		fields = list(rows[0])
		frappe.db.bulk_insert(doctype, fields, [[r[f] for f in fields] for r in rows], chunk_size=5000)
