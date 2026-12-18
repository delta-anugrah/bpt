"""Laporan SPBE (Abel 2026-11-30): a daily recap per SPBE of the PERTA PAS scales, from sample figures (DATA CONTOH).

No SPBE sends scale readings yet, so every figure is made up on the fly, fixed per SPBE and day (the same numbers on
every visit, nothing stored), and kept in line with SPBE Live's simulation: about 2-4 % of the empties under 4,95 kg
go back to the truck, 3-6 % come out short at Timbang Isi and are refilled (still loaded), a few in a thousand leak in
the basin. Without an ID the scales give totals and averages only, never a before/after pair per cylinder.

The page `laporan-spbe` (its own desktop icon and sidebar `Laporan SPBE`; SPBE Live hides every sidebar) is behind
Setelan Akses `spbe_live` like the twin: the SPBEs
are the SPBE Plant Floors the user already reads (`frappe.get_list` with its own permissions), as SPBE Live lists them.
"""

import random
import zlib

import frappe
from frappe.utils import add_days, date_diff, getdate, today

from bpt import akses

HARI_MAKS = 92  # one quarter per request
BARIS_MAKS = 5000  # rows per answer: with many SPBEs (600 planned) the range is cut, never refused
KOSONG_MIN, ISI_MIN = 4.95, 7.98  # the twin's scale limits (twin_spbe.js MIN_KOSONG, MIN_ISI)


def _spbe(plant_floor=None) -> list[dict]:
	"""The SPBE sites the user reads, by Frappe's own permissions (User Permissions, a MOR user's scope). None without a
	Plant Floor read (an SPBE role with Setelan Akses `spbe` off): get_list would show a "not permitted" dialog."""
	if not frappe.has_permission("Plant Floor", "read"):
		return []
	baris = frappe.get_list(
		"Plant Floor",
		filters={"bpt_jenis": "SPBE", "bpt_kode": ["is", "set"]},
		fields=["name", "bpt_kode"],
		order_by="name asc",
		limit_page_length=0,
	)
	return [b for b in baris if not plant_floor or b.name == plant_floor]


def _acak(*bagian) -> random.Random:
	"""Fixed per SPBE and day (crc32, not hash(): Python salts str hashes per process)."""
	return random.Random(zlib.crc32("|".join(map(str, bagian)).encode()))


def hari(nama: str, tanggal) -> dict:
	"""One SPBE's sample day. Its size is fixed per SPBE (8.000-12.000 empties a day), Sundays about 60 %."""
	besar = _acak(nama).randint(8000, 12000)
	r = _acak(nama, tanggal)
	ditimbang = round(besar * r.uniform(0.9, 1.08) * (0.6 if getdate(tanggal).weekday() == 6 else 1))
	tolak = round(ditimbang * r.uniform(0.02, 0.04))
	diisi = ditimbang - tolak
	kurang = round(diisi * r.uniform(0.03, 0.06))
	bocor = round(diisi * r.uniform(0.001, 0.004))
	kosong, isi = round(r.gauss(5.02, 0.008), 2), round(r.gauss(8.05, 0.006), 2)
	return {
		"tanggal": str(getdate(tanggal)),
		"plant_floor": nama,
		"ditimbang": ditimbang,
		"tolak_kosong": tolak,
		"diisi": diisi,
		"kurang_isi": kurang,
		"bocor": bocor,
		"dimuat": diisi - bocor,
		"rata_kosong": kosong,
		"rata_isi": isi,
		"rata_gas": round(isi - kosong, 2),
	}


@frappe.whitelist(methods=["GET"])
def situs() -> list[dict]:
	"""SPBE Live's sites: the SPBE Plant Floors the user reads, each with `nonaktif` (Abel 2026-12-18: a deactivated SPBE
	kept its blue pin). The flag is permlevel 1, so it is read past get_list's field permissions for the names get_list
	already scoped, as `api.peta` does for BPTs; the map greys the pin and tags its card."""
	akses.wajib("spbe_live")
	if not frappe.has_permission("Plant Floor", "read"):
		return []
	baris = frappe.get_list(
		"Plant Floor",
		filters={"bpt_jenis": "SPBE", "bpt_kode": ["is", "set"]},
		fields=["name", "bpt_kode", "bpt_kota", "bpt_wilayah", "bpt_mor", "bpt_lintang", "bpt_bujur"],
		order_by="name asc",
		limit_page_length=0,
	)
	mati = set(
		frappe.get_all("Plant Floor", filters={"name": ("in", [b.name for b in baris]), "bpt_nonaktif": 1}, pluck="name")
	) if baris else set()
	for b in baris:
		b["nonaktif"] = b.name in mati
	return baris


@frappe.whitelist(methods=["GET"])
def data(dari=None, sampai=None, plant_floor=None) -> dict:
	"""The page's one read: rows per day and SPBE, oldest first, and the SPBEs for its picker. Default: the last 7 days.
	A range the page's date fields can send is fixed, never refused (an error dialog on a kept screen): reversed dates are
	swapped, a long range cut to its last days; the page shows the dates it got back."""
	akses.wajib("spbe_live")
	sampai = getdate(sampai or today())
	dari = getdate(dari or add_days(sampai, -6))
	dari, sampai = min(dari, sampai), max(dari, sampai)
	spbe = _spbe()
	pilih = [s for s in spbe if not plant_floor or s.name == plant_floor]
	hari_maks = min(HARI_MAKS, max(1, BARIS_MAKS // max(1, len(pilih))))
	dari = max(dari, getdate(add_days(sampai, -(hari_maks - 1))))
	baris = [hari(s.name, add_days(dari, i)) for i in range(date_diff(sampai, dari) + 1) for s in pilih]
	return {
		"dari": str(dari),
		"sampai": str(sampai),
		"spbe": [{"name": s.name, "kode": s.bpt_kode} for s in spbe],
		"baris": baris,
	}


def _check() -> None:
	"""No writes. Fixed figures, sums that add up, the twin's ranges, date limits."""
	a, b = hari("PT Uji", "2026-11-30"), hari("PT Uji", "2026-11-30")
	assert a == b, "a sample day must be the same on every call"
	assert hari("PT Uji", "2026-11-29") != a, "another day must differ"
	for t in range(28):
		h = hari("PT Uji", add_days("2026-11-01", t))
		assert h["ditimbang"] == h["tolak_kosong"] + h["diisi"] and h["dimuat"] == h["diisi"] - h["bocor"], h
		assert (
			0.02 <= h["tolak_kosong"] / h["ditimbang"] <= 0.041 and h["kurang_isi"] <= 0.061 * h["diisi"]
		), h
		assert h["rata_kosong"] >= KOSONG_MIN and h["rata_isi"] >= ISI_MIN, h
		assert abs(h["rata_gas"] - (h["rata_isi"] - h["rata_kosong"])) < 0.011, h
	assert hari("PT Uji", "2026-11-29")["ditimbang"] < 0.75 * hari("PT Uji", "2026-11-30")["ditimbang"], (
		"Sunday is lighter"
	)
	frappe.set_user("Administrator")
	try:
		d = data("2026-11-30", "2026-11-24")
		assert (d["dari"], d["sampai"]) == ("2026-11-24", "2026-11-30"), "reversed dates are swapped"
		assert len(d["baris"]) == 7 * len(d["spbe"]), "one row per day and SPBE"
		assert all(s["kode"] for s in d["spbe"]), "only SPBEs with a code (as SPBE Live lists them)"
		# SPBE Live's list: the same SPBEs, each with its deactivation flag
		s = situs()
		assert [x.name for x in s] == [x["name"] for x in d["spbe"]], "situs lists the SPBEs data reads"
		assert all(
			x["nonaktif"] == bool(frappe.db.get_value("Plant Floor", x.name, "bpt_nonaktif")) for x in s
		), "situs carries bpt_nonaktif"
		d = data("2026-01-01", "2026-12-31")
		assert d["sampai"] == "2026-12-31" and len({b["tanggal"] for b in d["baris"]}) <= HARI_MAKS, (
			"a long range is cut"
		)
		# per role, as seed_demo's users (skipped when unseeded): own SPBEs only, a BPT-only owner refused
		if frappe.db.exists("User", "operator@chunur.test"):
			frappe.set_user("operator@chunur.test")
			assert {s["name"] for s in data()["spbe"]} == {"PT Chunur"}, (
				"CNR's operator reads its SPBE only"
			)
			frappe.set_user("pemilik@sumedang.test")
			assert {s["name"] for s in data()["spbe"]} == {"PT Chunur"}, (
				"SMD's owner reads its own SPBE only"
			)
			frappe.set_user("mor3@contoh.test")
			mor = {s["name"] for s in data()["spbe"]}
			assert all(frappe.db.get_value("Plant Floor", n, "bpt_mor") == "MOR 3" for n in mor), mor
			frappe.set_user("pemilik@mebidangro.test")
			try:
				data()
			except frappe.PermissionError:
				pass
			else:
				raise AssertionError("a BPT-only owner read Laporan SPBE")
		else:
			print("spbe_laporan._check: seed_demo's users missing, per-role part skipped")
	finally:
		frappe.set_user("Administrator")
	print("spbe_laporan._check: ok")
