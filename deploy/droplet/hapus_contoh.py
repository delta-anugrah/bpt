"""Wipe the sample BPTs' records and stations so seed_panjang.py lays them out again on setup.TATA's layouts
(reseed-layout.sh; Abel 2026-11-18). refresh-demo.sh would restore the base backup of 2026-11-08 and lose every
account, SPK and setting made since; this keeps users, companies, Plant Floors, Alokasi and SPK, and deletes the
retests, their trails and camera photos, cylinders, downtime, DOs, stock and the stations (with their User
Permissions). Plant Floor.bpt_operator_keliling is reset to the layout's (pasang_situs sets it on insert only).

Refused unless mode tunggal, every Plant Floor is sample data (bpt_data_contoh 1) and HAPUS_CONTOH equals the site
name. One transaction: a failure deletes nothing. Run inside `tools`:
  cd sites && HAPUS_CONTOH=<site> ../env/bin/python /out/hapus_contoh.py
  cd sites && ../env/bin/python /out/hapus_contoh.py --cek    # the refusals only, rolled back
"""

import os
import sys

import frappe

DEMO = ("Retest Demo", "SPBE Demo")  # switched off: no demo writes while the tables are emptied


def tolak(site: str) -> str | None:
	"""Why this site must not be wiped, or None."""
	from bpt.replikasi import mode

	if os.environ.get("HAPUS_CONTOH") != site:
		return f"set HAPUS_CONTOH={site} untuk mengonfirmasi penghapusan data contoh situs ini."
	if mode() != "tunggal":
		return f"situs ini mode {mode()}, bukan tunggal: data contoh hanya dihapus di mode tunggal."
	asing = frappe.get_all("Plant Floor", filters={"bpt_data_contoh": 0}, pluck="name")
	if asing:
		return "ada BPT yang bukan data contoh (" + ", ".join(asing) + "): tidak ada yang dihapus."
	if not frappe.db.count("Plant Floor"):
		return "tidak ada BPT contoh."
	return None


def _hapus(tabel: str, where: str = "", nilai: dict | None = None) -> int:
	"""Delete the rows of one table (`where` without the keyword) and say how many."""
	syarat = f" where {where}" if where else ""
	nilai = nilai or ()  # frappe.db.sql passes None on to the driver, which then refuses the query
	n = frappe.db.sql(f"select count(*) from `tab{tabel}`{syarat}", nilai)[0][0]
	frappe.db.sql(f"delete from `tab{tabel}`{syarat}", nilai)
	print(f"  {tabel}: {n} baris dihapus", flush=True)
	return n


def _berkas_foto() -> list[str]:
	"""Disk paths of the Retest Tabung attachments that no other File row uses (Retest Demo borrows one photo for
	many retests, `kamera.pinjam_foto`, so a path is listed once)."""
	# two plain reads: tabFile.file_url has no index, so a correlated "not exists" scans the table once per row
	foto = "select distinct file_url from `tabFile` where file_url is not null and "
	retest = {u for (u,) in frappe.db.sql(foto + "attached_to_doctype = 'Retest Tabung'")}
	lain = {u for (u,) in frappe.db.sql(foto + "ifnull(attached_to_doctype, '') != 'Retest Tabung'")}
	jalur = []
	for url in sorted(retest - lain):
		for awal, folder in (("/private/files/", "private/files"), ("/files/", "public/files")):
			if url.startswith(awal) and "/" not in url[len(awal) :]:
				jalur.append(frappe.get_site_path(folder, url[len(awal) :]))
	return jalur


def hapus() -> None:
	from bpt import setup

	c = {"c": tuple(frappe.get_all("Plant Floor", pluck="company", distinct=True))}
	pf = {"pf": tuple(frappe.get_all("Plant Floor", pluck="name"))}
	foto = _berkas_foto()
	_hapus("File", "attached_to_doctype = 'Retest Tabung'")
	_hapus("Jejak Proses Tabung", "parenttype = 'Retest Tabung'")
	_hapus("Retest Tabung")
	_hapus("Tabung LPG")
	_hapus("Downtime Entry")
	dn = "parenttype = 'Delivery Note' and parent in (select name from `tabDelivery Note` where company in %(c)s)"
	for t in ("Tabung Dikirim", "Packed Item", "Delivery Note Item"):
		_hapus(t, dn, c)
	_hapus("Delivery Note", "company in %(c)s", c)
	_hapus(
		"Stock Entry Detail",
		"parenttype = 'Stock Entry' and parent in (select name from `tabStock Entry` where company in %(c)s)",
		c,
	)
	_hapus("Stock Entry", "company in %(c)s", c)
	_hapus("Stock Ledger Entry", "company in %(c)s", c)
	_hapus("Bin", "warehouse in (select name from `tabWarehouse` where company in %(c)s)", c)
	_hapus("Repost Item Valuation", "company in %(c)s", c)
	ws = "select name from `tabWorkstation` where plant_floor in %(pf)s"
	_hapus("Workstation Working Hour", f"parenttype = 'Workstation' and parent in ({ws})", pf)
	_hapus("User Permission", f"allow = 'Workstation' and for_value in ({ws})", pf)
	_hapus("Workstation", "plant_floor in %(pf)s", pf)
	for s in setup.SITUS:
		if frappe.db.exists("Plant Floor", s["pf"]):
			keliling = setup._tata_situs(s)["keliling"]
			# tunggal only (tolak), where the change log is off: no log.catat needed
			frappe.db.set_value("Plant Floor", s["pf"], "bpt_operator_keliling", keliling)
	frappe.db.commit()
	# after the commit: a rollback above keeps the photos the File rows point to
	for p in foto:
		if os.path.isfile(p):
			os.remove(p)
	print(f"  berkas foto: {len(foto)} dihapus dari disk", flush=True)


def _cek(site: str) -> None:
	"""The refusals, rolled back: no HAPUS_CONTOH, another site's name, mode sumber, a non-sample Plant Floor."""
	from bpt.replikasi import konfig_uji

	lama = os.environ.pop("HAPUS_CONTOH", None)
	try:
		assert "HAPUS_CONTOH" in (tolak(site) or ""), "no confirmation must be refused"
		os.environ["HAPUS_CONTOH"] = site + "x"
		assert "HAPUS_CONTOH" in (tolak(site) or ""), "another site's name must be refused"
		os.environ["HAPUS_CONTOH"] = site
		assert tolak(site) is None, (
			"this site should pass: every Plant Floor sample, mode tunggal",
			tolak(site),
		)
		with konfig_uji(bpt_mode="sumber"):
			assert "sumber" in (tolak(site) or ""), "mode sumber must be refused"
		pf = frappe.get_all("Plant Floor", pluck="name", limit=1)[0]
		frappe.db.set_value("Plant Floor", pf, "bpt_data_contoh", 0)  # rolled back below
		assert pf in (tolak(site) or ""), "a non-sample Plant Floor must be refused"
	finally:
		frappe.db.rollback()
		if lama is None:
			os.environ.pop("HAPUS_CONTOH", None)
		else:
			os.environ["HAPUS_CONTOH"] = lama
	print("hapus_contoh --cek: lulus", flush=True)


def main() -> int:
	site = os.environ["SITE"]
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	from bpt import utils

	# bench execute and this script skip before_request: without it MariaDB 11.8 answers error 1020
	utils.relax_snapshot_isolation()
	try:
		if sys.argv[1:] == ["--cek"]:
			_cek(site)
			return 0
		alasan = tolak(site)
		if alasan:
			print(f"hapus_contoh ditolak: {alasan}", file=sys.stderr, flush=True)
			return 2
		for dt in DEMO:
			frappe.db.set_single_value(dt, {"aktif": 0, "sampai": None})
		frappe.db.commit()
		print(f"hapus_contoh {site}: mulai", flush=True)
		hapus()
		print("hapus_contoh selesai", flush=True)
		return 0
	finally:
		frappe.destroy()


if __name__ == "__main__":
	sys.exit(main())
