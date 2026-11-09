"""Sample machine retests, flat as spec §6.7's batch wants them. Standard library only (no frappe import), so both
`tools/mesin_tiruan.py` (a fake machine posting over HTTP) and `bpt/mesin_demo.py` (the demo switch, inside the
site) build the same retests."""

import random
from datetime import datetime, timedelta, timezone

ZONA = timezone(timedelta(hours=7))  # +07:00, WIB
KELAS = (("R1", 0.25), ("R2", 0.10), ("R3", 0.65))  # same mix as setup.KELAS (no R4: needs an annealing zone)
PABRIKAN = ["DLC", "BRP", "RSPK", "WIK", "MKT"]
# stations a job class skips (rbs.TANPA): R1 isn't blasted, R2 skips uji tekan and stamping
TANPA = {"R1": {9}, "R2": {8, 14}, "R3": set()}
# minutes from the weighing (station 12) to each station (setup.MENIT)
MENIT = {
	1: -23.8,
	2: -22.2,
	3: -17.6,
	4: -15.4,
	5: -14,
	6: -12.1,
	7: -11.2,
	8: -8.1,
	9: -3.8,
	10: -2.2,
	11: -1.3,
}
MENIT.update({12: 0, 13: 9.3, 14: 11.9, 15: 46.8, 16: 66.4, 17: 69.2, 18: 75.4})
LANGKAH_AFKIR = {"Bocor": 4, "Pengembangan": 8, "Tebal Plat": 10, "Berat": 12}  # rbs.LANGKAH_AFKIR
TEBAL_MIN, BATAS_PENGEMBANGAN, PLAT_MAKS = 1.905, 10.0, 4  # mm, %, plates (rbs)


def _plat(g: int) -> int:
	return 0 if g >= 4950 else (5000 - g) // 50


def bangkit(seed: int, nomor: int, sekarang: datetime) -> dict:
	"""One retest, flat as spec 6.7 wants it, with the spread of `setup._buat_retest`: leak about 0.5 %, expansion
	about 0.65 %, weights 4.64-5.04 kg, a trail of steps 1-18 cut by the class and the first failed check."""
	rng = random.Random(f"{seed}:{nomor}")  # a retest is the same whenever it is rebuilt
	waktu = sekarang
	kelas = rng.choices([k for k, _ in KELAS], [w for _, w in KELAS])[0]
	uji_tekan = kelas != "R2"
	bocor = rng.random() < 0.005
	p1, p2 = (rng.randint(30, 36), rng.randint(0, 2)) if uji_tekan else (None, None)
	if uji_tekan and not bocor and rng.random() < 0.0065:
		p2 = rng.randint(4, 5)
	if bocor:  # afkir at the leak test: it never reaches uji tekan
		p1 = p2 = None
	tebal = round(rng.uniform(1.80, 1.90) if rng.random() < 0.003 else rng.uniform(1.95, 2.30), 3)
	alasan = None
	if bocor:
		alasan = "Bocor"
	elif p1 and 100 * p2 / p1 > BATAS_PENGEMBANGAN:
		alasan = "Pengembangan"
	elif tebal < TEBAL_MIN:
		alasan = "Tebal Plat"
	g = None
	if alasan not in ("Bocor", "Pengembangan", "Tebal Plat"):
		g = 2 * round((rng.uniform(4640, 4749) if rng.random() < 0.013 else rng.uniform(4760, 5040)) / 2)
		if not alasan and _plat(g) > PLAT_MAKS:
			alasan = "Berat"
	plat = _plat(g) if g else 0
	akhir = g + plat * 50 if g and not alasan else None
	gas = 0.0 if rng.random() < 0.1 else round(rng.uniform(0.02, 0.8), 3)
	cat = (rng.randint(48, 85) if kelas != "R1" else 0) if not alasan else None
	stempel = f"{waktu:%m}{(waktu.year + 5) % 100:02d}-TRN" if not alasan and kelas != "R2" else None
	valve = not bocor and rng.random() < 0.04
	pabrik, seri = rng.choice(PABRIKAN), str(rng.randrange(10**6, 10**7))
	r = dict(
		awal=2 * round(rng.uniform(5100, 5300) / 2), g=g, p1=p1, p2=p2, tebal=tebal, cat=cat, akhir=akhir
	)
	last = LANGKAH_AFKIR[alasan] if alasan else 18
	jejak = []
	for k in range(1, last + 1):
		if k in TANPA[kelas] or (k == 13 and not plat):  # no plates needed: no welding
			continue
		jam = (waktu + timedelta(minutes=MENIT[k] + rng.uniform(0, 1))).strftime("%H:%M:%S")
		gagal = k == last and alasan is not None
		baris = {"langkah": k, "waktu": jam, "hasil": _hasil(k, kelas, r, gas, valve, bocor, gagal)}
		baris["status"] = "Gagal" if gagal else "Lulus"
		if k in (8, 12):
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
		"tebal_plat": None if alasan in ("Bocor", "Pengembangan") else tebal,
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


def _hasil(k: int, kelas: str, r: dict, gas: float, valve: bool, bocor: bool, gagal: bool) -> str:
	"""The trail's result text per station. Plain text: the cloud refuses < > " ' & in text."""
	if k == 2:
		return f"Kelas {kelas}, seri terbaca, {_kg(r['awal'])} kg"
	if k == 3:
		return f"Manometer 0, {str(gas).replace('.', ',')} kg dibuang" if gas else "Manometer 0, kosong"
	if k == 4:
		return "8 kg/cm2, " + ("bocor body, afkir" if gagal else "tanpa bocor")
	if k == 6:
		return "12 kg/cm2, " + ("valve diganti baru" if valve else "rapat")
	if k == 8:
		return f"18,6 kg/cm2, 30 dtk, P1 {r['p1']} P2 {r['p2']}" + (", afkir" if gagal else "")
	if k == 10:
		return f"min {r['tebal']:.3f} mm".replace(".", ",") + (", afkir" if gagal else ", lulus")
	if k == 12:
		return f"{_kg(r['g'])} kg, " + ("afkir" if gagal else "lulus")
	if k == 13:
		return f"{(r['akhir'] - r['g']) // 50} plat, {_kg(r['akhir'])} kg"
	if k == 15:
		return "Sablon, neck ring merah" if kelas == "R1" else f"{r['cat']} um, sablon, neck ring merah"
	if k == 16:
		return "11 Nm, seal tape"
	if k == 17:
		return "8 kg/cm2, tanpa bocor"
	if k == 18:
		return f"{_kg(r['akhir'])} kg" + (f", cat {r['cat']} um" if r["cat"] else "")
	return "OK"
