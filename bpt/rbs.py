"""RBS rules for 3 kg LPG cylinders, in grams so 0,05 kg steps stay exact.

Weight rules: the client's gtm-os/lib/lpg/retest.py (checked against rows of the paper form). Everything else:
Pertamina's Panduan BPT 2025 (~/Desktop/MotionClone/_library/pertamina/STANDARD.md, `§x.y p.N` = PDF page).
Self-check: `python -m bpt.rbs`.
"""

BERAT_TERTULIS = 5000  # g, marked tare weight
PLAT = 50  # g, one balancing plate
PLAT_MAKS = 4  # more plates than this cannot be balanced -> afkir
TOL_MIN, TOL_MAX = 4950, 5050  # accepted final weight; TOL_MIN is also the no-plate threshold
BATAS_PENGEMBANGAN = 10.0  # % permanent expansion (P2 / P1) above which the cylinder is afkir (§7.9 p.61)
INTERVAL_TAHUN = 5  # next retest; the stamp is the last one + 5 years (§7.15 p.64)
# Panduan BPT 2025, shown on gauges, trail and screens
UJI_BOCOR = 8  # kg/cm², leakage test awal and akhir, tabung submerged in the bak test (§7.5, §7.19)
UJI_VALVE = 12  # kg/cm², test valve awal (§7.7)
UJI_TEKAN, TAHAN_DETIK = 18.6, 30  # kg/cm² and seconds, functional test / uji tekan (§7.9)
TEBAL_MIN = 1.905  # mm, 3 kg plate at the head; thinner is afkir (§7.11, Tabel 7.2)
CAT_MIN = 40  # µm paint (Tabel 4.2 #16); thinner goes back to the booth, it is not afkir
TORSI = 11  # Nm, valve (Tabel 4.2 #19)
# Job class (Tabel 4.2 #18): R1 Retest, R2 Repaint, R3 Retest-Repaint, R4 Repair Welding dan Annealing.
# The stations each class skips, by role key (setup.KUNCI), not number: each BPT numbers its own layout (Jesse
# 2026-10-29). R1 isn't blasted; R2 skips uji tekan and stamping; every class passes the seal tape. R4 needs an
# annealing station: only a BPT with one (Ciayu, setup.TATA["CYM"]; Jesse 2026-11-03) does R4, and only R4 passes it.
TANPA = {"R1": {"blast"}, "R2": {"hydro", "stamp"}, "R3": set(), "R4": set()}


def jumlah_plat(aktual_g: int) -> int:
	"""Plates to weld. 0 = none needed; > PLAT_MAKS = cannot be balanced."""
	if aktual_g >= TOL_MIN:
		return 0
	return (BERAT_TERTULIS - aktual_g) // PLAT


def persen_pengembangan(p1: int | None, p2: int | None) -> float:
	return round(100 * (p2 or 0) / p1, 2) if p1 else 0.0


def alasan_afkir(aktual_g: int | None, p1: int | None, p2: int | None, bocor=False, tebal_mm=None) -> str | None:
	"""In §7 order, the first check that fails: leakage test, uji tekan, plate thickness, weighing. A BPT may weigh
	before it checks the plate (SMD); the seed never makes a cylinder that fails both, so the orders agree."""
	if bocor:
		return "Bocor"
	if persen_pengembangan(p1, p2) > BATAS_PENGEMBANGAN:
		return "Pengembangan"
	if tebal_mm and tebal_mm < TEBAL_MIN:
		return "Tebal Plat"
	if aktual_g and jumlah_plat(aktual_g) > PLAT_MAKS:
		return "Berat"
	return None


# the station (role key) where each afkir reason stops the trail, in §7 order; its number is the BPT's own
LANGKAH_AFKIR = {"Bocor": "leak", "Pengembangan": "hydro", "Tebal Plat": "ut", "Berat": "pas"}


def berat_akhir(aktual_g: int) -> int:
	return aktual_g + jumlah_plat(aktual_g) * PLAT


def jalur(aktual_g: int | None, p1: int | None, p2: int | None) -> str:
	"""PERTA PAS output lane: OK, T1..T4 (plates) or AFKIR. Empty when rejected before PAS (leak, uji tekan, plate)."""
	if not aktual_g:
		return ""
	n = jumlah_plat(aktual_g)
	return "AFKIR" if n > PLAT_MAKS else "OK" if n == 0 else f"T{n}"


def _check():
	# rows of the client's paper form: 4,88 -> 2 · 4,86 -> 2 · 4,84 -> 3 · 4,82 -> 3 · 4,98 -> 0 · 4,94 -> 1
	for g, n in [(4880, 2), (4860, 2), (4840, 3), (4820, 3), (4980, 0), (4940, 1), (4950, 0), (4760, 4), (4750, 5)]:
		assert jumlah_plat(g) == n, (g, jumlah_plat(g), n)
	assert berat_akhir(4880) == 4980 and berat_akhir(4760) == 4960 and berat_akhir(5040) == 5040
	assert all(TOL_MIN <= berat_akhir(g) <= TOL_MAX for g in range(4760, 5050, 10))
	assert persen_pengembangan(32, 2) == 6.25 and alasan_afkir(4900, 35, 4) == "Pengembangan"
	assert alasan_afkir(4740, 35, 1) == "Berat" and alasan_afkir(4880, 35, 2) is None
	assert jalur(4880, 35, 2) == "T2" and jalur(4990, 35, 1) == "OK" and jalur(4740, 35, 1) == "AFKIR"
	assert jalur(None, 35, 5) == ""
	# §7 order: a leak wins over everything, a thin plate over the weight
	assert alasan_afkir(4740, 35, 9, bocor=True) == "Bocor" and alasan_afkir(4740, 35, 1, tebal_mm=1.9) == "Tebal Plat"
	assert alasan_afkir(4880, 35, 1, tebal_mm=TEBAL_MIN) is None and alasan_afkir(4880, None, None) is None  # R2: no P1/P2
	assert list(LANGKAH_AFKIR) == ["Bocor", "Pengembangan", "Tebal Plat", "Berat"]  # §7 order, as dasbor lists them
	# by role key, never a station number: SMD's layout numbers them its own way (Jesse 2026-10-29)
	assert all(isinstance(k, str) for k in [*LANGKAH_AFKIR.values(), *set().union(*TANPA.values())])
	assert TANPA["R1"] == {"blast"} and TANPA["R2"] == {"hydro", "stamp"} and LANGKAH_AFKIR["Berat"] == "pas"


if __name__ == "__main__":
	_check()
	print("RBS rules ok")
