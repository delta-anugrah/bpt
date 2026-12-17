"""Dokumen SPBE learned `nomor_kunci` (the normalised type and number, `bpt.spbe.nomor_kunci`) and `bentrok_dengan`.
Old rows have neither: fill the key for every row, then mark the numbers that two live rows already share, the
newer one pointing at the older. Nothing is deleted. Not on a copy: the key is not replicated and its rows follow the
cloud. Dokumen SPBE is replicated, so the bulk write is logged for the copy (`log.catat_banyak`)."""

import frappe

from bpt import replikasi, spbe
from bpt.replikasi import log


def execute():
	replikasi.pastikan_mode()
	if replikasi.mode() == "salinan" or not frappe.db.has_column("Dokumen SPBE", "nomor_kunci"):
		return
	baris = frappe.get_all("Dokumen SPBE", fields=["name", "type", "number", "nomor_kunci"], limit_page_length=0)
	baru = {
		b.name: {"nomor_kunci": spbe.nomor_kunci(b.type, b.number)}
		for b in baris
		if b.type and b.number and b.nomor_kunci != spbe.nomor_kunci(b.type, b.number)
	}
	if baru:
		frappe.db.bulk_update("Dokumen SPBE", baru, update_modified=False)
		log.catat_banyak("Dokumen SPBE", list(baru))
	for b in baris:
		spbe.tandai_bentrok(b.name)
