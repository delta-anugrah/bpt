from frappe.model.document import Document


class SetelanAkses(Document):
	def on_update(self):
		from bpt import akses

		akses.lupa()  # this request's cached rows
