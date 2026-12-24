# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# The SPBE's stock book in kg (2026-12-17 SOP gate design, section 4): GR from a skid tank's BAST, GI when an agent truck
# leaves (bpt.spbe.gi). Only bpt.spbe writes it (flags.bpt_stok), only bpt.bersihkan_spbe (a whole SPBE's book) and bpt.hapus (a visit's rows) delete it; a Desk save or delete would change a posted GI.


class MutasiStokSPBE(Document):
	def validate(self):
		_tolak(self)

	def on_trash(self):
		_tolak(self)


def _tolak(doc):
	if doc.flags.bpt_stok:
		return
	frappe.throw("Mutasi stok SPBE hanya ditulis oleh sistem.", frappe.PermissionError)
