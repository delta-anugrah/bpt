"""RBS rules for 3 kg LPG cylinders, in grams so 0,05 kg steps stay exact.

Same rule engine as the client's gtm-os/lib/lpg/retest.py (checked against rows of the paper form).
Self-check: `python -m bpt.rbs`.
"""

BERAT_TERTULIS = 5000  # g, marked tare weight
PLAT = 50  # g, one balancing plate
PLAT_MAKS = 4  # more plates than this cannot be balanced -> afkir
TOL_MIN, TOL_MAX = 4950, 5050  # accepted final weight; TOL_MIN is also the no-plate threshold
BATAS_PENGEMBANGAN = 10.0  # % permanent expansion (P2 / P1) above which the cylinder is afkir
INTERVAL_TAHUN = 5  # next retest


def jumlah_plat(aktual_g: int) -> int:
	"""Plates to weld. 0 = none needed; > PLAT_MAKS = cannot be balanced."""
	if aktual_g >= TOL_MIN:
		return 0
	return (BERAT_TERTULIS - aktual_g) // PLAT


def persen_pengembangan(p1: int | None, p2: int | None) -> float:
	return round(100 * (p2 or 0) / p1, 2) if p1 else 0.0


def alasan_afkir(aktual_g: int | None, p1: int | None, p2: int | None) -> str | None:
	"""'Pengembangan' (hydro test, station 3) is checked first; 'Berat' (PERTA PAS, station 5) needs a weight."""
	if persen_pengembangan(p1, p2) > BATAS_PENGEMBANGAN:
		return "Pengembangan"
	if aktual_g and jumlah_plat(aktual_g) > PLAT_MAKS:
		return "Berat"
	return None


def berat_akhir(aktual_g: int) -> int:
	return aktual_g + jumlah_plat(aktual_g) * PLAT


def jalur(aktual_g: int | None, p1: int | None, p2: int | None) -> str:
	"""PERTA PAS output lane: OK, T1..T4 (plates) or AFKIR. Empty when rejected at the hydro test, before PAS."""
	alasan = alasan_afkir(aktual_g, p1, p2)
	if alasan == "Pengembangan" or not aktual_g:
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


if __name__ == "__main__":
	_check()
	print("RBS rules ok")
