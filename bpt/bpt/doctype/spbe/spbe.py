# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document


class SPBE(Document):
	# the Plant Floor rule (utils.nama_aman, NAMA_FIELD/TEKS_FIELD): a `<` or `>` stops the on-prem copy pulling
	# (periksa), and every one of utils.NAMA_HTML is a stored-XSS vector on a screen that draws the name as HTML
	def validate(self):
		from bpt import utils
		from bpt.replikasi import mode

		utils.nama_aman(self, "validate")
		# `plant_floor` scopes the SPBE's owner and operator (peran.lingkup_spbe): only an SPBE site (Task 7, 2026-11-24)
		if self.plant_floor and frappe.db.get_value("Plant Floor", self.plant_floor, "bpt_jenis") != "SPBE":
			frappe.throw("SPBE (lokasi) harus Plant Floor jenis SPBE.", title="Data tidak valid")
		# on the cloud a new gate row is registered with its SPBE (bengkel.daftar_spbe); old rows, the copy's applier
		# (SQL, no controller) and spbe.kirim (which never creates an SPBE row) are untouched; `tanpa_lokasi` is the
		# checks' and bench helpers' test SPBEs (perangkat._spbe_uji)
		if self.is_new() and not self.plant_floor and mode() == "sumber" and not self.flags.tanpa_lokasi:
			frappe.throw("Pilih SPBE (lokasi) dulu.", title="Data tidak valid")

	def before_rename(self, old, new, merge=False):
		from bpt import utils

		utils.nama_aman(self, "before_rename", old, new)  # rename skips validate
