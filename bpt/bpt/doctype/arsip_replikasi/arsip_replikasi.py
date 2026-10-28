# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# The copy's archive: only bpt.replikasi.arsip writes it (arsipkan inserts under frappe.flags.bpt_replikasi; pulihkan
# and hapus_permanen use frappe.db.set_value, no controller). A document save or delete (Desk, frappe.client.set_value,
# even as Administrator) would let an edited `isi` be restored later, or drop a row the cloud deleted, so both are
# refused (leak-hunt 2026-10-28, after the Desk list was opened to System Manager)


class ArsipReplikasi(Document):
	def validate(self):
		_tolak()

	def on_trash(self):
		_tolak()


def _tolak():
	if frappe.flags.bpt_replikasi:
		return
	frappe.throw(
		"Arsip Replikasi hanya diubah oleh penarik dan perintah bench (pulihkan, hapus_permanen).",
		frappe.PermissionError,
	)
