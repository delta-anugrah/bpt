# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document

# which BPT a row is and where it sits; only a System Manager changes them (a MOR user would move a row out of its MOR)
TETAP = ("bpt", "mor", "plant_floor")


class AlokasiTabung(Document):
	"""Pertamina's daily tabung allocation for one BPT (Jesse 2026-10-22); rows come from bpt.alokasi.sinkron."""

	def validate(self):
		if not self.is_new() and "System Manager" not in frappe.get_roles():
			if any(self.has_value_changed(f) for f in TETAP):
				frappe.throw("BPT, MOR dan data PERTA PAS di alokasi tidak bisa diubah.", frappe.PermissionError)
		if (self.alokasi_harian or 0) < 0:
			frappe.throw("Alokasi tidak boleh negatif.")
