# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# An RFID tag of a truck (TID + EPC key, Abel 2026-12-16). Only bpt.master_spbe writes it (flags.bpt_master): a Desk
# save or delete would rewrite a truck's tag history, which stays on record (lost, replaced); only bpt.hapus deletes it, with a whole SPBE's unshared trucks.


class TagRFIDSPBE(Document):
	def validate(self):
		_tolak(self)

	def on_trash(self):
		_tolak(self)


def _tolak(doc):
	if doc.flags.bpt_master:
		return
	frappe.throw("Tag RFID hanya ditulis oleh sistem.", frappe.PermissionError)
