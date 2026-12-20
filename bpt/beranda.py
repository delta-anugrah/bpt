"""Desk home's tile figures (Abel 2026-12-20: the home in mySAP's "My Home" look). One count per tile, each behind the
tile's own Setelan Akses feature and read through `frappe.get_list`, so the user's scope and the list hooks apply: a
tile never shows more than its own screen does. Read only; a figure that fails is left out, never an error (the home is
a kept screen)."""

import frappe

from bpt import akses, api, spbe_laporan

HIDUP = {"deleted_at": ("is", "not set")}  # spbe.HIDUP: a row the PC deleted is no live data


def _bpt():
	return len(api.bpt_terlihat()) if frappe.has_permission("Plant Floor", "read") else None


# tile label -> (feature, the figure's caption, how to count; None leaves the tile without a figure)
ANGKA = {
	"BPT": ("bpt_live", "BPT", _bpt),
	"SPBE": ("spbe_live", "SPBE", lambda: len(spbe_laporan._spbe())),  # SPBE Live's own sites
	"Data Kendaraan": ("data_kendaraan", "truk di dalam", lambda: _hitung("Kunjungan SPBE", {"state": "IN_SITE", **HIDUP})),
	"Dokumen SPA LO": ("dokumen_spbe", "dokumen terbuka", lambda: _hitung("Dokumen SPBE", {"status": "OPEN", **HIDUP})),
}


def _hitung(doctype: str, filters: dict):
	# no read right: no figure, and no PermissionError to fill the Error Log on every home visit
	if not frappe.has_permission(doctype, "read"):
		return None
	return len(frappe.get_list(doctype, filters=filters, pluck="name", limit_page_length=0))


@frappe.whitelist(methods=["POST"])
def angka() -> dict:
	"""{tile label: {"n": count, "teks": caption}} for the tiles whose feature this user has."""
	if frappe.session.user == "Guest":
		frappe.throw("Silakan masuk.", frappe.PermissionError)
	hasil = {}
	for label, (fitur, teks, hitung) in ANGKA.items():
		try:
			n = hitung() if akses.boleh(fitur) else None
			if n is not None:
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
		assert {"BPT", "SPBE", "Data Kendaraan", "Dokumen SPA LO"} <= set(semua), semua
		frappe.set_user("mor3@contoh.test")
		mor3 = angka()
		assert mor3["SPBE"]["n"] <= semua["SPBE"]["n"], (mor3, semua)
		assert mor3["SPBE"]["n"] == len(spbe_laporan._spbe()), mor3  # SPBE Live's own sites
		assert mor3["Dokumen SPA LO"]["n"] <= semua["Dokumen SPA LO"]["n"], (mor3, semua)
		frappe.set_user("operator@sumedang.test")
		smd = angka()
		assert not {"SPBE", "Data Kendaraan", "Dokumen SPA LO"} & set(smd), smd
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
