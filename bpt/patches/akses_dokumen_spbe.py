"""SPA/LO from the cloud (Abel 2026-12-15): `dokumen_spbe` (Pertamina's three and the SPBE roles) and
`dokumen_spbe_ubah` (Pertamina's three and Pemilik SPBE) are on by default (`akses.BAWAAN`). A site whose switches were
already stored keeps its rows, so add these once. Union only, nothing removed; like `akses_asisten_spbe`."""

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
	baru = {
		r: akses.BAWAAN[r] & {"dokumen_spbe", "dokumen_spbe_ubah"}
		for r in (peran.PERTAMINA, peran.PERTAMINA_MOR, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE)
	}
	akses._tulis({r: tabel.get(r, set()) | baru.get(r, set()) for r in akses.ATUR})
	akses.terapkan()
