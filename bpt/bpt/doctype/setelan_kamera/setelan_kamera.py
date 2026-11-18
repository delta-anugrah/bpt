import math

import frappe
from frappe.model.document import Document

# Number fields are Data (Frappe stores a blank Int as 0, and batas_harian 0 means Claude off): blank = default
ANGKA = {"batas_menit": float, "yakin_min": float, "batas_harian": int, "acak_harian": int}


class SetelanKamera(Document):
	def validate(self):
		for f, jenis in ANGKA.items():
			nilai = "" if self.get(f) is None else str(self.get(f)).strip()  # 0 stays "0"
			self.set(f, nilai)
			if not nilai:
				continue
			try:
				angka = jenis(nilai)
			except ValueError:
				angka = None
			if angka is None or not math.isfinite(angka) or angka < 0:
				label = self.meta.get_label(f)
				frappe.throw(f"{label}: harus angka 0 atau lebih" + (" tanpa koma." if jenis is int else "."))
