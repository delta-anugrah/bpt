# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document


def _tolak():
	if frappe.flags.bpt_perangkat:
		return
	frappe.throw("Perangkat Lokasi hanya diubah oleh sistem.", frappe.PermissionError)


class PerangkatLokasi(Document):
	# rows change only through bpt.perangkat (tambah, aktivasi, lapor, perpanjang, cabut), which set the flag;
	# a Desk or API save would skip their checks and audit (the Status Replikasi pattern, replikasi.md)
	def validate(self):
		_tolak()
		# Frappe enforces mandatory_depends_on in the form only: a Mesin PC needs its BPT on the server too
		if self.jenis == "Mesin" and not self.plant_floor:
			frappe.throw("BPT wajib untuk PC Mesin.", frappe.MandatoryError)

	def on_trash(self):
		_tolak()
