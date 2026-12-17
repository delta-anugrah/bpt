"""Editing an SPA/LO from the cloud (Abel 2026-12-16): `dokumen_spbe_edit` is on by default for Pertamina's three and
Pemilik SPBE (`akses.BAWAAN`). A site whose switches were already stored keeps its rows, so add it once. Union only,
nothing removed; like `akses_dokumen_spbe`."""

import frappe

from bpt import akses, peran


def execute():
	if not frappe.db.table_exists("Akses Peran") or not akses._terisi():
		return
	akses.lupa()
	tabel: dict[str, set[str]] = {}
	for r in frappe.get_all(
		"Akses Peran", filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"}, fields=["peran", "fitur"]
	):
		tabel.setdefault(r.peran, set()).add(r.fitur)
	baru = {r: akses.BAWAAN[r] & {"dokumen_spbe_edit"} for r in (peran.PERTAMINA, peran.PERTAMINA_MOR, peran.PEMILIK_SPBE)}
	akses._tulis({r: tabel.get(r, set()) | baru.get(r, set()) for r in akses.ATUR})
	akses.terapkan()
