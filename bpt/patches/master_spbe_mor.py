"""SPBE masters belong to a MOR (Abel 2026-12-16, master-spbe design decision 12): every gate-made company, vehicle
and crew row gets its SPBE's MOR, and a company with no status is ACTIVE. Ids are kept (the PC already uses them),
nothing is deleted. Not on a copy: its rows follow the cloud. Replicated DocTypes, so each bulk write is logged for
the copy (`log.catat_banyak`)."""

import frappe

from bpt import replikasi
from bpt.replikasi import log


def _isi(dt: str, status: bool = False) -> dict:
	mor = dict(frappe.get_all("SPBE", fields=["name", "mor"], as_list=True))
	baru = {}
	for b in frappe.get_all(dt, fields=["name", "spbe", "mor", *(["status"] if status else [])], limit_page_length=0):
		ubah = {}
		if not b.mor and mor.get(b.spbe):
			ubah["mor"] = mor[b.spbe]
		if status and not b.status:
			ubah["status"] = "ACTIVE"
		if ubah:
			baru[b.name] = ubah
	return baru


def execute():
	replikasi.pastikan_mode()
	if replikasi.mode() == "salinan":
		return
	for dt in ("Perusahaan SPBE", "Kendaraan SPBE", "Awak SPBE"):
		frappe.reload_doc("bpt", "doctype", frappe.scrub(dt))
	baru = _isi("Perusahaan SPBE", status=True)
	if baru:
		frappe.db.bulk_update("Perusahaan SPBE", baru, update_modified=False)
		log.catat_banyak("Perusahaan SPBE", list(baru))
	baru = _isi("Kendaraan SPBE")
	if baru:
		frappe.db.bulk_update("Kendaraan SPBE", baru, update_modified=False)
		log.catat_banyak("Kendaraan SPBE", list(baru))
	baru = _isi("Awak SPBE")
	if baru:
		frappe.db.bulk_update("Awak SPBE", baru, update_modified=False)
		log.catat_banyak("Awak SPBE", list(baru))
