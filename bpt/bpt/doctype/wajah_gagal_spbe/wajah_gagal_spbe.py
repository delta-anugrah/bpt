# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# A failed face scan a PC SPBE sent (contract 2026-12-30-kontrak-wajah-gagal-v1): only bpt.wajah_gagal writes it
# (flags.bpt_wajah). Its photo is a private File attached to the row.


class WajahGagalSPBE(Document):
	def validate(self):
		_tolak(self)

	def on_trash(self):
		_tolak(self)


def _tolak(doc):
	if doc.flags.bpt_wajah:
		return
	frappe.throw("Wajah gagal SPBE hanya ditulis oleh sistem.", frappe.PermissionError)
