"""An SPBE's owner manages its SPBE's operators on the Pengguna screen (Abel 2026-12-07): the Setelan Akses feature
`pengguna_bengkel` is on by default for Pemilik SPBE (`akses.BAWAAN`). A site whose switches were already stored
(`terisi`) would never get it, so add that row once, as `akses_spbe_live` did. Union only: nothing is removed."""

import frappe

from bpt import akses, peran


def execute():
	if not frappe.db.table_exists("Akses Peran") or not akses._terisi():
		return
	akses.lupa()
	# the stored rows read directly, never `akses.baris()` (its error fallback would write the defaults back)
	tabel: dict[str, set[str]] = {}
	for r in frappe.get_all(
		"Akses Peran",
		filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"},
		fields=["peran", "fitur"],
	):
		tabel.setdefault(r.peran, set()).add(r.fitur)
	tambah = {peran.PEMILIK_SPBE: {"pengguna_bengkel"}}
	akses._tulis({r: tabel.get(r, set()) | (akses.bawaan()[r] & tambah.get(r, set())) for r in akses.ATUR})
	akses.terapkan()
