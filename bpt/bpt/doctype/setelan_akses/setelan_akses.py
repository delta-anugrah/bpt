import frappe
from frappe.model.document import Document


class SetelanAkses(Document):
	def validate(self):
		# only bpt.akses writes it (simpan, pastikan): the form or frappe.client would skip the cloud lock, the audit
		# line and the session end
		if not frappe.flags.bpt_akses:
			frappe.throw("Setelan Akses hanya diubah dari layar Setelan Akses.")

	def on_update(self):
		from bpt import akses

		akses.lupa()  # this request's cached rows
