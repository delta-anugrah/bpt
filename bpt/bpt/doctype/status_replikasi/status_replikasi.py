# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# The puller's state: only bpt.replikasi.salinan.tulis_status writes it (frappe.db.set_single_value, no controller),
# called by the puller, arsip.setujui and salinan.setel_kursor, each checked and audited. A document save (Desk,
# frappe.client.set_value, even as Administrator) would skip those checks and the audit line, so validate refuses
# every one, whatever the field (final leak-hunt RISK N, O: jalan_lagi, data_per and the alokasi_* marks too)


class StatusReplikasi(Document):
	def validate(self):
		if frappe.flags.bpt_replikasi:
			return
		frappe.throw(
			"Status Replikasi hanya diubah oleh penarik dan perintah bench (setujui, setel_kursor).",
			frappe.PermissionError,
		)
