"""Sample DOs had one customer, "SPPBE Contoh (DATA CONTOH)", on all of them (Abel 2026-12-09: it looked fake on a demo).
The seed now spreads them over `setup.PELANGGAN`; this gives the DOs an older seed made the same spread, by the BPT and
the posting date, so a rerun picks the same customer. Only on a site that still has the old customer (a seeded demo or
dev site, never a real one) and never on the copy. The customer is only a label here: a DO posts no GL and no
customer-linked stock move. Delivery Note is not replicated, so the change log needs no entry."""

import frappe

from bpt import replikasi, setup


def execute():
	replikasi.pastikan_mode()
	if replikasi.mode() == "salinan" or not frappe.db.exists("Customer", setup.PELANGGAN_LAMA):
		return
	setup.buat_pelanggan()
	for dn in frappe.get_all(
		"Delivery Note", {"customer": setup.PELANGGAN_LAMA}, ["name", "company", "posting_date"]
	):
		pf = frappe.db.get_value("Plant Floor", {"company": dn.company, "bpt_jenis": "BPT"}) or dn.company
		nama = setup.pelanggan_do(pf, dn.posting_date)
		frappe.db.set_value(
			"Delivery Note", dn.name, {"customer": nama, "customer_name": nama}, update_modified=False
		)
