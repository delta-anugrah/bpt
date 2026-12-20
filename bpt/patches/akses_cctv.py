"""The gate camera live view (2026-12-20): `cctv` is on by default for Pertamina's three (`akses.BAWAAN`). A site whose
switches were already stored keeps its rows, so add it once. Union only, nothing removed; like `akses_dokumen_spbe_edit`."""

import frappe

from bpt import akses, peran
from bpt.replikasi import akun


def execute():
	if not frappe.db.table_exists("Akses Peran") or not akses._terisi():
		return
	akses.lupa()
	tabel: dict[str, set[str]] = {}
	for r in frappe.get_all(
		"Akses Peran", filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"}, fields=["peran", "fitur"]
	):
		tabel.setdefault(r.peran, set()).add(r.fitur)
	baru = {r: akses.BAWAAN[r] & {"cctv"} for r in (peran.PERTAMINA, peran.PERTAMINA_MOR, akun.ADMIN)}
	akses._tulis({r: tabel.get(r, set()) | baru.get(r, set()) for r in akses.ATUR})
	akses.terapkan()
