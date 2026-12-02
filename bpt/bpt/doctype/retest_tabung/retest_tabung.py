# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document
from frappe.utils import add_years, get_datetime, getdate

from bpt import rbs
from bpt.utils import publish


class RetestTabung(Document):
	def validate(self):
		"""Everything derived from the measurements follows the RBS rules (bpt/rbs.py), never typed in."""
		# id_mesin is the retest core's idempotency key (bpt/retest.py _tulis sets flags.bpt_mesin; both stored names,
		# kept): anything else keeps the stored value, or none on a new record, so nobody pre-stores a sender's key and
		# makes its real retest answer `sudah`
		if not self.flags.bpt_mesin:
			self.id_mesin = None if self.is_new() else (self.get_db_value("id_mesin") or None)
		g = round(self.berat_aktual * 1000) if self.berat_aktual else None
		# whole seconds: Desk's list filter (a click on the value) rejects a time with microseconds
		self.waktu_baca = get_datetime(self.waktu_baca).replace(microsecond=0) if self.waktu_baca else self.waktu_baca
		self.tanggal = getdate(self.waktu_baca)
		self.persen_pengembangan = rbs.persen_pengembangan(self.p1, self.p2)
		alasan = rbs.alasan_afkir(g, self.p1, self.p2, bocor=self.bocor_awal, tebal_mm=self.tebal_plat)
		self.status = "Afkir" if alasan else "Lulus"
		self.alasan_afkir = alasan or ""
		self.jumlah_plat = rbs.jumlah_plat(g) if g else None
		self.berat_akhir = rbs.berat_akhir(g) / 1000 if g and not alasan else None
		self.jalur_pas = rbs.jalur(g, self.p1, self.p2)
		# the station 12 camera's read is never the identity: it only says whether it matches the registered serial.
		# A PC BPT's retest carries its own (its last camera matched the session, retest._tulis sets the flag); a later
		# save keeps the stored value unless the read itself changed (the second reader settling it)
		tetap = (
			(self.flags.bpt_mesin and self.flags.bpt_kamera_cocok)
			or (not self.is_new() and not self.has_value_changed("kamera_no_seri"))
			or (not self.is_new() and self.flags.bpt_cocok_tetap)  # kamera._pasang on a PC BPT's retest
		)
		if not tetap:
			seri = frappe.db.get_value("Tabung LPG", self.tabung, "no_seri") if self.kamera_no_seri else None
			self.kamera_cocok = int(bool(seri) and _angka(self.kamera_no_seri) == _angka(seri))

	def after_insert(self):
		# a locking read: a plain one sees this transaction's snapshot, so two retests of one cylinder committed
		# side by side (two machine batches) would both write the same jumlah_retest + 1
		tabung = frappe.get_doc("Tabung LPG", self.tabung, for_update=True)
		tabung.retest_terakhir = self.tanggal
		tabung.bpt_terakhir = self.plant_floor
		tabung.jumlah_retest = (tabung.jumlah_retest or 0) + 1
		tabung.status = "Afkir" if self.status == "Afkir" else "Siap Kirim"  # Beredar once a DO ships it (pengiriman.py)
		tabung.retest_berikutnya = None if self.status == "Afkir" else add_years(self.tanggal, rbs.INTERVAL_TAHUN)
		tabung.save(ignore_permissions=True)
		publish(self.plant_floor)


def _angka(teks) -> str:
	"""Digits only: an NRP is printed "106-002-170315", read as "106002170315" or "NRP 106 002 170315"."""
	return "".join(c for c in str(teks or "") if c.isdigit())
