"""Pemantau SPBE (Abel 2026-12-30) is a new ATUR role: a site whose switches were already stored has no rows for it, so it
would be all off. Add its `akses.BAWAAN` row once; every other role's rows stay as stored. No `terapkan` here: the role
is created by `ensure_setup` after the patches, which projects the rows itself."""

import frappe

from bpt import akses, peran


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
	if tabel.get(peran.PEMANTAU_SPBE):
		return
	akses._tulis(
		{
			**{r: tabel.get(r, set()) for r in akses.ATUR},
			peran.PEMANTAU_SPBE: set(akses.BAWAAN[peran.PEMANTAU_SPBE]),
		}
	)
