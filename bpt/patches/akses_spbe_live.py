"""SPBE Live (Abel 2026-11-30) is a new Setelan Akses feature, `spbe_live`, on by default (`akses.BAWAAN`) for Pertamina,
Pertamina MOR, Admin Pertamina, Pemilik SPBE and SPBE User. A site whose switches were already stored (`terisi`) keeps
its stored rows and would never get it, so add those rows once. Union only: every other row stays as it is, nothing is
removed. A site not yet seeded gets its defaults from `akses.pastikan` (ensure_setup)."""

import frappe

from bpt import akses


def execute():
	if not frappe.db.table_exists("Akses Peran") or not akses._terisi():
		return
	akses.lupa()
	# the stored rows read directly, never `akses.baris()`: on an error that falls back to the defaults, and writing those
	# back would switch on every feature a System Manager had turned off (leak hunt 2026-11-30)
	tabel: dict[str, set[str]] = {}
	for r in frappe.get_all(
		"Akses Peran",
		filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"},
		fields=["peran", "fitur"],
	):
		tabel.setdefault(r.peran, set()).add(r.fitur)
	akses._tulis({r: tabel.get(r, set()) | (akses.bawaan()[r] & {"spbe_live"}) for r in akses.ATUR})
	akses.terapkan()
