# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# A site PC release pulled from GitHub with a verified signature (bpt/rilis.py). Only bpt.rilis writes it, with
# `frappe.flags.bpt_rilis` set: a Desk or API save would skip the signature check and the audit (the Perangkat Lokasi
# fence). Not replicated.


class RilisPerangkat(Document):
	def validate(self):
		_tolak()

	def on_trash(self):
		_tolak()


def _tolak():
	if frappe.flags.bpt_rilis:
		return
	frappe.throw("Rilis PC hanya diubah oleh sistem.", frappe.PermissionError)
