"""SPA/LO are made, edited and cancelled by the SPBE's MOR only (Abel 2026-12-16): `dokumen_spbe_ubah` and
`dokumen_spbe_edit` leave every stored role but Pertamina MOR. `akses.TANPA_CAKUPAN` already refuses them for those
roles whatever is stored; this drops the stale rows so the screen shows them off. Removal only."""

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
	akses._tulis(
		{r: tabel.get(r, set()) - (set() if r == peran.PERTAMINA_MOR else akses._SPA_TULIS) for r in akses.ATUR}
	)
	akses.terapkan()
