# Copyright (c) 2026, Jesse Samuel and contributors

from frappe.model.document import Document


class SuratPerintahKerja(Document):
	"""A BPT's Surat Perintah Kerja from Pertamina: the scanned, signed PDF plus its number and period (Abel
	2026-11-15). The rules live in bpt.spk."""

	def validate(self):
		from bpt import spk

		spk.periksa(self)
