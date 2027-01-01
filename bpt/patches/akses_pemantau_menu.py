"""Pemantau SPBE views SPBE's whole menu since 2026-12-31 (Abel: our internal developers hold it). A site whose switches
were already stored has only its first rows: add the new defaults once; what a System Manager switched on or off for the
other roles stays. `ensure_setup` projects the rows after the patches."""

import frappe

from bpt import akses, peran

BARU = {"spbe", "stasiun", "data_kendaraan", "spbe_live", "cctv", "wajah_gagal", "dokumen_spbe"}


def execute():
	if not frappe.db.table_exists("Akses Peran") or not akses._terisi():
		return
	akses.lupa()
	# the stored rows, never `akses.baris()`: on an error that answers the defaults (see patch akses_spbe_live)
	tabel: dict[str, set[str]] = {r: set() for r in akses.ATUR}
	for r in frappe.get_all(
		"Akses Peran", filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"}, fields=["peran", "fitur"]
	):
		tabel.setdefault(r.peran, set()).add(r.fitur)
	tabel[peran.PEMANTAU_SPBE] |= BARU
	akses._tulis(tabel)
