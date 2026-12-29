# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# Every gate event a PC SPBE sends (design 2026-12-29-gate-events): only bpt.kejadian writes it (flags.bpt_kejadian);
# a Desk save or delete would change what the gate reported.


class KejadianGateSPBE(Document):
	def validate(self):
		_tolak(self)

	def on_trash(self):
		_tolak(self)


def _tolak(doc):
	if doc.flags.bpt_kejadian:
		return
	frappe.throw("Kejadian gate SPBE hanya ditulis oleh sistem.", frappe.PermissionError)
