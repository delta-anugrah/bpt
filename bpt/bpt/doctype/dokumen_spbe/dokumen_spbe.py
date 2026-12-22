# Copyright (c) 2026, Jesse Samuel and contributors

from frappe.model.document import Document


class DokumenSPBE(Document):
	def before_save(self):
		# the clash lookup's key: the same rule the gate and the cloud use (bpt.spbe.nomor_kunci)
		from bpt import spbe

		self.nomor_kunci = spbe.nomor_kunci(self.type, self.number) if self.type and self.number else None
		if not self.type and self.number and self.sumber == "Import Excel":
			# "?:<number>": a draft without its type still holds its number against a second import
			self.nomor_kunci = spbe.nomor_kunci("?", self.number)
		# an Excel import may store a draft the gate cannot use yet; spbe.tarik_dokumen skips it until complete
		if self.sumber == "Import Excel":
			from bpt import dokumen_spbe

			self.belum_lengkap = 1 if dokumen_spbe.kurang(self) else 0
		else:
			self.belum_lengkap = 0
