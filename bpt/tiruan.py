"""Sample retests, flat as spec §6.7's shape wants them, for the demo switch `bpt/retest_demo.py` and the station 12
camera demo (`bpt/kamera.py`). Standard library only (no frappe import)."""

import random
from datetime import datetime, timedelta, timezone

ZONA = timezone(timedelta(hours=7))  # +07:00, WIB
KELAS = (("R1", 0.25), ("R2", 0.10), ("R3", 0.65))  # same mix as setup.KELAS (no R4: needs an annealing zone)
PABRIKAN = ["DLC", "BRP", "RSPK", "WIK", "MKT"]
# The default layout's station roles by number and the minutes from the weighing (`pas`) to each role: setup.KUNCI and
# setup.MENIT, which this module can't import (setup imports frappe); setup._check_seed asserts they are the same. A
# BPT with its own layout (SMD, CMG, UJB: setup.TATA) passes its own to `bangkit`, which numbers the steps by it.
KUNCI = {
	1: "bongkar",
	2: "seleksi",
	3: "evak",
	4: "leak",
	5: "valve",
	6: "vtest",
	7: "press",
	8: "hydro",
	9: "blast",
	10: "ut",
	11: "dalam",
	12: "pas",
	13: "las",
	14: "stamp",
	15: "cat",
	16: "seal",
	17: "pasang",
	18: "leak2",
	19: "akhir",
}
MENIT = {
	"bongkar": -23.8,
	"seleksi": -22.2,
	"evak": -17.6,
	"leak": -15.4,
	"valve": -14,
	"vtest": -12.1,
	"press": -11.2,
	"hydro": -8.1,
	"blast": -3.8,
	"ut": -2.2,
	"dalam": -1.3,
	"pas": 0,
	"las": 9.3,
	"stamp": 11.9,
	"cat": 46.8,
	"seal": 64.9,
	"pasang": 66.4,
	"leak2": 69.2,
	"akhir": 75.4,
}
TEBAL_MIN, BATAS_PENGEMBANGAN, PLAT_MAKS = 1.905, 10.0, 4  # mm, %, plates (rbs)
# The odds of each afkir reason in the sample data, shared by `setup._buat_retest` (the seed) and `bangkit` (Retest
# Demo, the camera demo). Abel 2026-12-09: a demo with every retest green looks fake, so about 8 % of the cylinders
# fail, spread over the four reasons (they were 0.5, 0.65, 0.3 and 1.3 %, about 2.7 % together).
P_BOCOR, P_KEMBANG, P_TIPIS, P_RINGAN = 0.02, 0.022, 0.012, 0.04  # leak, expansion, thin plate, underweight


def _plat(g: int) -> int:
	return 0 if g >= 4950 else (5000 - g) // 50


def bangkit(
	seed: int, nomor: int, sekarang: datetime, kunci: dict | None = None, menit: dict | None = None
) -> dict:
	"""One retest, flat as spec 6.7 wants it, with the spread of `setup._buat_retest`: the afkir odds above (about 8 %
	in all), weights 4.64-5.04 kg, a trail of the layout's steps cut by the class and the first failed check.
	`kunci` (station number -> role key) and `menit` (role key -> minutes from the weighing) are the BPT's layout
	(setup._tata), the default 19 stations when not given; steps are numbered by it and every rule goes by role key."""
	from bpt.rbs import LANGKAH_AFKIR, TANPA  # standard library too

	kunci, menit = kunci or KUNCI, menit or MENIT
	no = {k: n for n, k in kunci.items()}  # role key -> this layout's station number
	rng = random.Random(f"{seed}:{nomor}")  # a retest is the same whenever it is rebuilt
	waktu = sekarang
	kelas = rng.choices([k for k, _ in KELAS], [w for _, w in KELAS])[0]
	uji_tekan = kelas != "R2"
	bocor = rng.random() < P_BOCOR
	p1, p2 = (rng.randint(30, 36), rng.randint(0, 2)) if uji_tekan else (None, None)
	if uji_tekan and not bocor and rng.random() < P_KEMBANG:
		p2 = rng.randint(4, 5)
	if bocor:  # afkir at the leak test: it never reaches uji tekan
		p1 = p2 = None
	tebal = round(rng.uniform(1.80, 1.90) if rng.random() < P_TIPIS else rng.uniform(1.95, 2.30), 3)
	g = 2 * round((rng.uniform(4640, 4749) if rng.random() < P_RINGAN else rng.uniform(4760, 5040)) / 2)
	if tebal < TEBAL_MIN and _plat(g) > PLAT_MAKS:
		# never both: rbs names the thin plate (§7 order), and SMD weighs before it checks the plate
		g = 2 * round(rng.uniform(4760, 5040) / 2)
	alasan = None
	if bocor:
		alasan = "Bocor"
	elif p1 and 100 * p2 / p1 > BATAS_PENGEMBANGAN:
		alasan = "Pengembangan"
	elif (
		tebal < TEBAL_MIN and "ut" in no
	):  # a layout without a plate-thickness station (UJB) never measures it
		alasan = "Tebal Plat"
	elif _plat(g) > PLAT_MAKS:
		alasan = "Berat"
	last = no[LANGKAH_AFKIR[alasan]] if alasan else max(kunci)
	g = g if no["pas"] <= last else None  # afkir before PERTA PAS: never weighed
	plat = _plat(g) if g else 0
	akhir = g + plat * 50 if g and not alasan else None
	gas = 0.0 if rng.random() < 0.1 else round(rng.uniform(0.02, 0.8), 3)
	cat = (rng.randint(48, 85) if kelas != "R1" else 0) if not alasan else None
	stamp = no.get("stamp", last + 1) <= last and kelas != "R2"
	stempel = f"{waktu:%m}{(waktu.year + 5) % 100:02d}-TRN" if stamp else None
	valve = not bocor and rng.random() < 0.04
	pabrik, seri = rng.choice(PABRIKAN), str(rng.randrange(10**6, 10**7))
	r = dict(
		awal=2 * round(rng.uniform(5100, 5300) / 2),
		g=g,
		p1=p1,
		p2=p2,
		tebal=tebal,
		cat=cat,
		akhir=akhir,
		plat=plat,
		sablon="sablon" in no,
		cat_akhir="tebalcat" not in no,
	)
	uji_cat = bool(cat) and rng.random() < 0.05  # SMD's Tebal Cat station: 1 in 20
	jejak = []
	for k in sorted(kunci):
		if k > last:
			break
		peran = kunci[k]
		# no plates needed: no welding; only R4 is annealed (none here); SMD measures the paint on a sample
		if (
			peran in TANPA[kelas]
			or (peran == "las" and not plat)
			or peran == "anneal"
			or (peran == "tebalcat" and not uji_cat)
		):
			continue
		jam = (waktu + timedelta(minutes=menit[peran] + rng.uniform(0, 1))).strftime("%H:%M:%S")
		gagal = k == last and alasan is not None
		baris = {"langkah": k, "waktu": jam, "hasil": _hasil(peran, kelas, r, gas, valve, bocor, gagal)}
		baris["status"] = "Gagal" if gagal else "Lulus"
		if peran in ("hydro", "pas"):  # CAM 1, CAM 2
			baris["bukti"] = f"IMG-TRN-{k:02d}-{jam.replace(':', '')}.jpg"
		jejak.append(baris)
	retest = {
		"id_mesin": f"TIRUAN-{seed}-{nomor}",
		"waktu_baca": waktu.isoformat(timespec="seconds"),
		"kelas": kelas,
		"kode": f"TRN{seed}-{nomor:06d}",
		"kode_pabrikan": pabrik,
		"no_seri": seri,
		"tahun_pembuatan": rng.randint(2008, 2021),
		"berat_tertulis": 5.0,
		"gas_dibuang": gas,
		"bocor_awal": int(bocor),
		"valve_diganti": int(valve),
		"p1": p1,
		"p2": p2,
		"tebal_plat": tebal if no.get("ut", last + 1) <= last else None,
		"berat_aktual": g / 1000 if g else None,
		"tebal_cat": cat,
		"torsi_valve": 11.0 if not alasan else None,
		"kode_stempel": stempel,
		"stempel_terbaca": int(bool(stempel)),
		"jejak": jejak,
	}
	return {k: v for k, v in retest.items() if v is not None}


def _kg(g) -> str:
	return f"{g / 1000:.3f}".replace(".", ",")


def _hasil(peran: str, kelas: str, r: dict, gas: float, valve: bool, bocor: bool, gagal: bool) -> str:
	"""The trail's result text per station role. Plain text: the cloud refuses < > " ' & in text."""
	if peran == "seleksi":
		return f"Kelas {kelas}, seri terbaca, {_kg(r['awal'])} kg"
	if peran == "evak":
		return f"Manometer 0, {str(gas).replace('.', ',')} kg dibuang" if gas else "Manometer 0, kosong"
	if peran == "leak":
		return "8 kg/cm2, " + ("bocor body, afkir" if gagal else "tanpa bocor")
	if peran == "vtest":
		return "12 kg/cm2, " + ("valve diganti baru" if valve else "rapat")
	if peran == "hydro":
		return f"18,6 kg/cm2, 30 dtk, P1 {r['p1']} P2 {r['p2']}" + (", afkir" if gagal else "")
	if peran == "ut":
		return f"min {r['tebal']:.3f} mm".replace(".", ",") + (", afkir" if gagal else ", lulus")
	if peran == "pas":
		return f"{_kg(r['g'])} kg, " + ("afkir" if gagal else "lulus")
	if peran == "las":
		# SMD welds before it checks the plate: a Tebal Plat afkir there was welded too
		return f"{r['plat']} plat, {_kg(r['g'] + r['plat'] * 50)} kg"
	if peran == "cat":
		if r["sablon"]:  # the printing is its own station (CMG)
			return "Tanpa cat ulang (R1)" if kelas == "R1" else f"{r['cat']} um"
		return "Sablon, neck ring merah" if kelas == "R1" else f"{r['cat']} um, sablon, neck ring merah"
	if peran == "sablon":
		return "Sablon, neck ring merah"
	if peran == "seal":
		return "Seal tape, valve tirus, sisa 3-4 ulir"
	if peran == "pasang":
		return "11 Nm"
	if peran == "leak2":
		return "8 kg/cm2, tanpa bocor"
	if peran == "tebalcat":
		return f"{r['cat']} um"
	if peran == "akhir":
		return f"{_kg(r['akhir'])} kg" + (f", cat {r['cat']} um" if r["cat"] and r["cat_akhir"] else "")
	return "OK"
