# Copyright (c) 2026, Jesse Samuel and contributors

from frappe.model.document import Document

TEKS = ("kode", "nama_spbe", "kota")  # typed text that is replicated and drawn on screens


class SPBE(Document):
	# the Plant Floor rule (utils.nama_aman): a `<` or `>` stops the on-prem copy pulling (periksa), and every one of
	# utils.NAMA_HTML is a stored-XSS vector on a screen that draws the name as HTML
	def validate(self):
		from bpt import utils

		for f in TEKS:
			utils._tolak_html(self.get(f))
