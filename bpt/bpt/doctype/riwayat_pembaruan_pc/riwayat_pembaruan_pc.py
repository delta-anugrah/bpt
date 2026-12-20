# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# The audit trail of site PC updates (bpt/rilis.py, bpt/perangkat.py lapor): who set a target, a pause or "Update
# sekarang", and every result a PC reports. Only `rilis.catat` writes it, with `flags.bpt_riwayat`; a Desk save or
# delete (even as Administrator) would rewrite who changed what, so both are refused (Riwayat Dokumen SPBE's pattern).
# Not replicated.


class RiwayatPembaruanPC(Document):
	def validate(self):
		_tolak(self)

	def on_trash(self):
		_tolak(self)


def _tolak(doc):
	if doc.flags.bpt_riwayat:
		return
	frappe.throw("Riwayat pembaruan hanya ditulis oleh sistem.", frappe.PermissionError)
