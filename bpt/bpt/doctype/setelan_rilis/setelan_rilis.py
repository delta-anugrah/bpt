import frappe
from frappe.model.document import Document


class SetelanRilis(Document):
	def validate(self):
		# only bpt.rilis writes it (setelan, jeda, bawaan): the form or frappe.client would skip the window check, the
		# rate limit and the audit (the Setelan Akses pattern)
		if not frappe.flags.bpt_rilis:
			frappe.throw("Setelan Rilis hanya diubah lewat tombolnya.", frappe.PermissionError)
