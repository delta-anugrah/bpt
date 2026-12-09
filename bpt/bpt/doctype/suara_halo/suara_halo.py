# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document


class SuaraHalo(Document):
	# rows are written only through bpt.halo, which checks the shape and the owner and sets the flag: a Desk or API
	# save could put another account's voice on a user (the Baca Kamera pattern). Deleting stays open to System Manager
	# (the person's right to have it erased) and to bpt.halo.hapus for the owner.
	def validate(self):
		if not frappe.flags.bpt_suara_halo:
			frappe.throw("Suara Halo hanya diubah oleh sistem.", frappe.PermissionError)

	def on_trash(self):
		# Frappe copies the deleted row into Deleted Document from this same object, by db_insert (no hooks run):
		# emptying the features here keeps them out of that copy (PDP erasure; leak hunt 2026-12-09)
		self.templat = None
