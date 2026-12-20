"""A clash mark (`Dokumen SPBE.bentrok_dengan`) stayed after its other row was cancelled or deleted, because
`spbe.tandai_bentrok` only ever set it (Abel 2026-12-20). Recompute every marked row once with the new rule, so stale
marks go away. Document saves, so the change log follows; nothing is deleted. Not on a copy: its rows follow the
cloud."""

import frappe

from bpt import replikasi, spbe


def execute():
	replikasi.pastikan_mode()
	if replikasi.mode() == "salinan" or not frappe.db.has_column("Dokumen SPBE", "bentrok_dengan"):
		return
	for nama in frappe.get_all("Dokumen SPBE", filters={"bentrok_dengan": ("is", "set")}, pluck="name"):
		spbe.tandai_bentrok(nama)
