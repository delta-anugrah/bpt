# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document
from frappe.utils import add_years, getdate

from bpt import rbs
from bpt.utils import publish


class RetestTabung(Document):
	def validate(self):
		"""Everything derived from the measurements follows the RBS rules (bpt/rbs.py), never typed in."""
		g = round(self.berat_aktual * 1000) if self.berat_aktual else None
		self.tanggal = getdate(self.waktu_baca)
		self.persen_pengembangan = rbs.persen_pengembangan(self.p1, self.p2)
		alasan = rbs.alasan_afkir(g, self.p1, self.p2)
		self.status = "Afkir" if alasan else "Lulus"
		self.alasan_afkir = alasan or ""
		self.jumlah_plat = rbs.jumlah_plat(g) if g else None
		self.berat_akhir = rbs.berat_akhir(g) / 1000 if g and not alasan else None
		self.jalur_pas = rbs.jalur(g, self.p1, self.p2)

	def after_insert(self):
		tabung = frappe.get_doc("Tabung LPG", self.tabung)
		tabung.retest_terakhir = self.tanggal
		tabung.bpt_terakhir = self.plant_floor
		tabung.jumlah_retest = (tabung.jumlah_retest or 0) + 1
		tabung.status = "Afkir" if self.status == "Afkir" else "Beredar"
		tabung.retest_berikutnya = None if self.status == "Afkir" else add_years(self.tanggal, rbs.INTERVAL_TAHUN)
		tabung.save(ignore_permissions=True)
		publish(self.plant_floor)
