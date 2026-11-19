import math
import re

import frappe
from frappe.model.document import Document

# Number fields are Data (Frappe stores a blank Int as 0, and batas_harian 0 means Claude off): blank = default.
# Bounds (leak hunt 2026-11-19): a huge deadline overflowed add_to_date and stranded every held read, a huge spot-check
# count flooded the group.
ANGKA = {
	"batas_menit": (float, 0.25, 60),
	"yakin_min": (float, 0, 100),
	"batas_harian": (int, 0, 100000),
	"acak_harian": (int, 0, 500),
}
# a Telegram group id: negative (a positive id is a person or the bot, Abel typed the bot chat's 2026-11-19); the
# webhook compares it as text, so no stray space
POLA_GRUP = re.compile(r"-\d{1,20}")


class SetelanKamera(Document):
	def validate(self):
		for f, (jenis, bawah, atas) in ANGKA.items():
			nilai = "" if self.get(f) is None else str(self.get(f)).strip()  # 0 stays "0"
			self.set(f, nilai)
			if not nilai:
				continue
			try:
				angka = jenis(nilai)
			except ValueError:
				angka = None
			if angka is None or not math.isfinite(angka) or not bawah <= angka <= atas:
				label = self.meta.get_label(f)
				bulat = " bulat" if jenis is int else ""
				frappe.throw(f"{label}: harus angka{bulat} {bawah} sampai {atas}.")
		self.grup = (self.grup or "").strip()
		if self.grup and not POLA_GRUP.fullmatch(self.grup):
			frappe.throw("ID Grup Telegram: angka dengan tanda minus di depan, contoh -1001234567890. Angka tanpa minus itu chat pribadi atau bot, bukan grup.")
		self.model = (self.model or "").strip()
