"""Desk home's tile figures (Abel 2026-12-20: the home in mySAP's "My Home" look). One count per tile, each behind the
tile's own Setelan Akses feature and read through `frappe.get_list`, so the user's scope and the list hooks apply: a
tile never shows more than its own screen does. Read only; a figure that fails is left out, never an error (the home is
a kept screen)."""

import re

import frappe

from bpt import akses, api, spbe_laporan

HIDUP = {"deleted_at": ("is", "not set")}  # spbe.HIDUP: a row the PC deleted is no live data


def _bpt():
	return len(api.bpt_terlihat()) if frappe.has_permission("Plant Floor", "read") else None


# tile label -> its figures: (feature, caption, how to count; None leaves it out). The first the user has is the big
# number, the rest are lines under its caption (one SPBE tile since 2026-12-25)
ANGKA = {
	"BPT": [("bpt_live", "BPT", _bpt)],
	"SPBE": [
		("spbe_live", "SPBE", lambda: len(spbe_laporan._spbe())),  # SPBE Live's own sites
		("data_kendaraan", "truk di dalam", lambda: _hitung("Kunjungan SPBE", {"state": "IN_SITE", **HIDUP})),
		("dokumen_spbe", "SPA/LO terbuka", lambda: _hitung("Dokumen SPBE", {"status": "OPEN", **HIDUP})),
	],
}


def _hitung(doctype: str, filters: dict):
	# no read right: no figure, and no PermissionError to fill the Error Log on every home visit
	if not frappe.has_permission(doctype, "read"):
		return None
	return len(frappe.get_list(doctype, filters=filters, pluck="name", limit_page_length=0))


@frappe.whitelist(methods=["POST"])
def angka() -> dict:
	"""{tile label: {"n": count, "teks": caption}} for the figures whose feature this user has."""
	if frappe.session.user == "Guest":
		frappe.throw("Silakan masuk.", frappe.PermissionError)
	hasil = {}
	for label, fitur, teks, hitung in ((label, *a) for label, isi in ANGKA.items() for a in isi):
		try:
			n = hitung() if akses.boleh(fitur) else None
			if n is None:
				continue
			if label in hasil:
				hasil[label]["teks"] += f"\n{int(n)} {teks}"
			else:
				hasil[label] = {"n": int(n), "teks": teks}
		except Exception as e:
			frappe.clear_messages()  # a refusal's message must not reach the kept home as a dialog
			if not isinstance(e, frappe.PermissionError):
				frappe.log_error(title=f"bpt.beranda.angka {label}")
	return hasil


def _check():
	"""bench --site bpt.localhost execute bpt.beranda._check: each demo user's figures equal its own screens' scope
	(Pertamina every SPBE, mor3 MOR 3 only, a BPT operator no SPBE figure), Guest refused. Needs seed_demo; no writes."""
	asli = frappe.session.user
	log = {"method": ("like", "bpt.beranda.angka%")}
	sebelum = frappe.db.count("Error Log", log)
	try:
		frappe.set_user("pertamina@contoh.test")
		semua = angka()
		assert {"BPT", "SPBE"} == set(semua), semua
		lain = lambda r: [int(x) for x in re.findall(r"\n(\d+) ", r["SPBE"]["teks"])]  # noqa: E731  trucks inside, open SPA/LO
		assert re.fullmatch(r"SPBE\n\d+ truk di dalam\n\d+ SPA/LO terbuka", semua["SPBE"]["teks"]), semua
		frappe.set_user("mor3@contoh.test")
		mor3 = angka()
		assert mor3["SPBE"]["n"] <= semua["SPBE"]["n"], (mor3, semua)
		assert mor3["SPBE"]["n"] == len(spbe_laporan._spbe()), mor3  # SPBE Live's own sites
		assert len(lain(mor3)) == 2 and all(a <= b for a, b in zip(lain(mor3), lain(semua))), (mor3, semua)
		frappe.set_user("operator@sumedang.test")
		smd = angka()
		assert "SPBE" not in smd, smd
		assert smd.get("BPT", {}).get("n") == 1, smd  # its own BPT only
		frappe.set_user("operator@chunur.test")
		cnr = angka()
		assert "BPT" not in cnr and cnr.get("SPBE", {"n": 0})["n"] <= 1, cnr  # an SPBE operator: no BPT, its own SPBE at most
		frappe.set_user("Guest")
		try:
			angka()
			raise AssertionError("Guest got figures")
		except frappe.PermissionError:
			pass
	finally:
		frappe.set_user(asli)
	assert frappe.db.count("Error Log", log) == sebelum, "a figure failed: see Error Log bpt.beranda.angka"
	print("beranda._check: lulus", semua, mor3, smd, cnr)
