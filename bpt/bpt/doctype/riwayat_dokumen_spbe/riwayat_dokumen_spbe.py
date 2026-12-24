# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# The edit history of a Dokumen SPBE (SPA/LO edited with a reason, Abel 2026-12-16). Only bpt.dokumen_spbe (a cloud
# edit) and bpt.spbe._tulis (a gate's edit) write it, through `spbe.catat_riwayat`, which sets `flags.bpt_riwayat`.
# A Desk save or delete (even as Administrator) would rewrite who changed what and why, so both are refused, in the
# style of Arsip Replikasi. Not replicated. The `dokumen` Link blocks a delete of its Dokumen SPBE: a hard delete
# must remove the document's history first (rows deleted with `flags.bpt_riwayat` set); only bpt.bersihkan_spbe (/bersihkan-spbe and bpt.hapus.spbe, one SPBE's data) does, history first.


class RiwayatDokumenSPBE(Document):
	def validate(self):
		_tolak(self)

	def on_trash(self):
		_tolak(self)


def _tolak(doc):
	if doc.flags.bpt_riwayat:
		return
	frappe.throw(
		"Riwayat dokumen hanya ditulis oleh sistem saat dokumen diubah.", frappe.PermissionError,
	)
