# Copyright (c) 2026, Jesse Samuel and contributors

from frappe.model.document import Document


class DokumenSPBE(Document):
	def before_save(self):
		# the clash lookup's key: the same rule the gate and the cloud use (bpt.spbe.nomor_kunci)
		from bpt import spbe

		self.nomor_kunci = spbe.nomor_kunci(self.type, self.number) if self.type and self.number else None
