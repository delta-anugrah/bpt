# Copyright (c) 2026, Jesse Samuel and contributors

from frappe.model.document import Document


class SPBE(Document):
	# the Plant Floor rule (utils.nama_aman, NAMA_FIELD/TEKS_FIELD): a `<` or `>` stops the on-prem copy pulling
	# (periksa), and every one of utils.NAMA_HTML is a stored-XSS vector on a screen that draws the name as HTML
	def validate(self):
		from bpt import utils

		utils.nama_aman(self, "validate")

	def before_rename(self, old, new, merge=False):
		from bpt import utils

		utils.nama_aman(self, "before_rename", old, new)  # rename skips validate
