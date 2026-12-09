"""The Asisten for SPBE (Abel 2026-12-09): `asisten` and `suara` are now on by default (`akses.BAWAAN`) for Pemilik SPBE
and SPBE User. A site whose switches were already stored (`terisi`) keeps its stored rows and would never get them, so
add those two rows once for the two SPBE roles. Union only, nothing removed; an unseeded site gets its defaults from
`akses.pastikan`. Like `akses_spbe_live`, the stored rows are read directly, never through `akses.baris()`."""

import frappe

from bpt import akses, peran

PERAN = (peran.PEMILIK_SPBE, peran.OPERATOR_SPBE)
FITUR = {"asisten", "suara"}


def execute():
	if not frappe.db.table_exists("Akses Peran") or not akses._terisi():
		return
	akses.lupa()
	tabel: dict[str, set[str]] = {}
	for r in frappe.get_all(
		"Akses Peran",
		filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"},
		fields=["peran", "fitur"],
	):
		tabel.setdefault(r.peran, set()).add(r.fitur)
	akses._tulis({r: tabel.get(r, set()) | (FITUR if r in PERAN else set()) for r in akses.ATUR})
	akses.terapkan()
