"""Abel 2026-12-10: the pressure test station is "Functional Test" on every layout (it was "Functional Test / Uji
Tekan Tabung", SMD's "Uji Hidrostatik", CMG's "Fungsional Test", UJB's "Hydrostatic Test"). This renames the stations
already made, "<KODE>-NN <old>" to "<KODE>-NN Functional Test" (Workstation is `field:workstation_name`, so
rename_doc changes both and the links to it). Not on the copy: it follows the cloud's rename through replication (the
change log records `after_rename` in mode sumber). The trails keep the old text (millions of rows on the demo);
`setup._jejak_salah` reads it through `setup.nama_baru`."""

import frappe

from bpt import replikasi, setup


def execute():
	replikasi.pastikan_mode()
	if replikasi.mode() == "salinan":
		return
	for lama in setup.NAMA_LAMA:
		for nama in frappe.get_all("Workstation", {"name": ("like", f"%-__ {lama}")}, pluck="name"):
			baru = setup.nama_baru(nama)
			if baru != nama and not frappe.db.exists("Workstation", baru):
				frappe.rename_doc("Workstation", nama, baru, force=True, show_alert=False)
