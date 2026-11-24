"""On-prem is pending, so Pertamina works on the cloud (Abel 2026-11-24): Setelan Akses's defaults (`akses.BAWAAN`)
gained `login` for Pertamina, Pertamina MOR and Admin Pertamina. A site whose switches were already stored (`terisi`)
keeps its stored rows and would never get it, so add those three rows once. Union only: every other row stays as it
is, nothing is removed. `alokasi_ubah` and `spk_ubah` were in the defaults before, so a missing one was a person's
choice and stays missing. A site not yet seeded gets the whole new defaults from `akses.pastikan` (ensure_setup)."""

import frappe

from bpt import akses


def execute():
	if not frappe.db.table_exists("Akses Peran") or not akses._terisi():
		return
	akses.lupa()
	tabel = akses.baris()
	tambah = {r: {"login"} if r in akses.PERTAMINA_SEMUA else set() for r in akses.ATUR}
	akses._tulis({r: tabel.get(r, frozenset()) | tambah[r] for r in akses.ATUR})
	akses.terapkan()  # `login` projects no Desk row today; kept so the rows and Desk never part
