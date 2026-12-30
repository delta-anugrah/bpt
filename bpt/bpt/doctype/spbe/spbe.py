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
		if self.plant_floor:
			lokasi = frappe.db.get_value("Plant Floor", self.plant_floor, ["bpt_jenis", "bpt_mor"], as_dict=True) or {}
			if lokasi.get("bpt_jenis") != "SPBE":
				frappe.throw("SPBE (lokasi) harus Plant Floor jenis SPBE.", title="Data tidak valid")
			# the MOR follows the site (leak hunt RISK 2): another MOR would read this gate's data; a site's MOR move
			# carries the gate row along (peran.ubah)
			if self.mor != lokasi.get("bpt_mor"):
				frappe.throw(f"MOR harus sama dengan MOR lokasinya ({lokasi.get('bpt_mor') or 'belum diisi'}).", title="Data tidak valid")
		# a gate with data never moves to another site: its history would go to that site's owner and operator. Unlinking
		# it is refused too, else clearing the site, saving, then setting another one stepped around this (2026-12-01).
		# `flags.bpt_lepas_lokasi` (code only: a client's flags never reach the document) is for the checks' rollbacks
		lama = (self.get_doc_before_save() or {}).get("plant_floor") if not self.is_new() else None
		if lama and lama != self.plant_floor and not self.flags.bpt_lepas_lokasi and self._punya_data():
			frappe.throw("SPBE yang sudah punya data tidak bisa dipindah atau dilepas dari lokasinya.", title="Data tidak valid")
		# on the cloud a new gate row is registered with its SPBE (bengkel.daftar_spbe); old rows, the copy's applier
		# (SQL, no controller) and spbe.kirim (which never creates an SPBE row) are untouched; `tanpa_lokasi` is the
		# checks' and bench helpers' test SPBEs (perangkat._spbe_uji)
		if self.is_new() and not self.plant_floor and mode() == "sumber" and not self.flags.tanpa_lokasi:
			frappe.throw("Pilih SPBE (lokasi) dulu.", title="Data tidak valid")

	def _punya_data(self) -> bool:
		from bpt import peran, wajah_gagal

		return any(frappe.db.exists(dt, {"spbe": self.name}) for dt in (*peran.SPBE_DATA, *peran.SPBE_LAIN, wajah_gagal.DT))

	def before_rename(self, old, new, merge=False):
		from bpt import utils

		utils.nama_aman(self, "before_rename", old, new)  # rename skips validate
