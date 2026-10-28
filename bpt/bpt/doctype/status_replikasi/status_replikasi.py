# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# The puller's state: only bpt.replikasi.salinan.tulis_status writes it (frappe.db.set_single_value, no controller),
# called by the puller, arsip.setujui and salinan.setel_kursor, each checked and audited. A document save (Desk,
# frappe.client.set_value, even as Administrator) would skip those checks and the audit line (final leak-hunt RISK N)
JAGA = (
	"kursor",
	"tanda_kursor",
	"izin_arsip",
	"tahap",
	"alasan",
	"arsip_harian",
	"arsip_ditahan",
)


def _teks(x) -> str:
	return "" if x in (None, "", 0) else str(x)


class StatusReplikasi(Document):
	def validate(self):
		if frappe.flags.bpt_replikasi:
			return
		lama = frappe.db.get_singles_dict(self.doctype, cast=True)
		ubah = [f for f in JAGA if _teks(self.get(f)) != _teks(lama.get(f))]
		if ubah:
			frappe.throw(
				"Status Replikasi hanya diubah oleh penarik dan perintah bench (setujui, setel_kursor).",
				frappe.PermissionError,
			)
