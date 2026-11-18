"""The SPBE Demo switch (Abel 2026-11-16): the SPBE Gate twin of Retest Demo (`bpt/retest_demo.py`). An Administrator
turns it on from Desk (sidebar Sistem, Demo) so a client sees Data Kendaraan move during a demo: the first minute
fills 10 hours of history (companies, vehicles, documents, visits with their driver's name, overrides), then
every minute one truck leaves and one comes in (`spbe.demo_langkah`, through `spbe.proses`: the same checks as a real PC's
`spbe.kirim`, realtime by `publish_spbe`). Only in mode tunggal (the demo), and it switches itself off after its
Durasi. The data is invented (DEMO_PT, DEMO_KENDARAAN in `bpt/spbe.py`); `refresh-demo.sh` removes it on the droplet."""

import re

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime

from bpt import retest_demo
from bpt.replikasi import mode

DT = "SPBE Demo"
POLA_KODE = re.compile(r"[A-Z0-9-]{1,20}")
MOR = tuple(f"MOR {i}" for i in range(1, 9))


def periksa(doc) -> None:
	"""SPBE Demo `validate`: a switch turned on (or moved to another SPBE or duration) starts a new run."""
	if not doc.aktif:
		doc.sampai = None
		return
	if mode() != "tunggal":
		frappe.throw("SPBE Demo hanya untuk situs demo (mode tunggal).")
	doc.spbe = (doc.spbe or "").strip().upper()
	if not POLA_KODE.fullmatch(doc.spbe):
		frappe.throw("Kode SPBE hanya huruf besar, angka dan tanda minus, paling panjang 20.")
	if doc.mor not in MOR:
		frappe.throw("Pilih MOR.")
	ada = frappe.db.get_value("SPBE", doc.spbe, "mor")
	if ada and ada != doc.mor:
		frappe.throw(f"SPBE {doc.spbe} sudah ada di {ada}.")
	menit = retest_demo._menit(doc)
	if not menit:
		frappe.throw(f"Pilih durasi, atau isi Custom {retest_demo.DURASI_MENIT[0]} sampai {retest_demo.DURASI_MENIT[1]} menit.")
	lama = doc.get_doc_before_save()
	if not lama or not lama.aktif or (lama.spbe, lama.durasi, lama.durasi_menit) != (doc.spbe, doc.durasi, doc.durasi_menit):
		doc.sampai = add_to_date(now_datetime(), minutes=menit)
		doc.terkirim, doc.terakhir = 0, None


def _nilai(field: str):
	"""A fresh read of one field, past the per-request cache of Singles (another request may have switched it off)."""
	r = frappe.db.sql("select value from `tabSingles` where doctype = %s and field = %s", (DT, field))
	return r[0][0] if r else None


def jalan() -> None:
	"""Cron every minute (hooks.py). Off, or outside mode tunggal: one cheap read and out. On: one step (well under a
	second), then the counters. Past its Durasi it switches itself off. Never raises: an error is rolled back, logged and
	switches it off (a broken switch must not log every minute)."""
	try:
		if mode() != "tunggal" or str(_nilai("aktif") or "0") != "1":
			return
		sampai = _nilai("sampai")
		if not sampai or get_datetime(sampai) <= now_datetime():
			_matikan()
			return
		from bpt import spbe

		hasil = spbe.demo_langkah(_nilai("spbe"), _nilai("mor"))
		terkirim = int(_nilai("terkirim") or 0) + hasil["baru"]
		frappe.db.set_single_value(DT, {"terkirim": terkirim, "terakhir": now_datetime()})
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		try:
			frappe.log_error("BPT: SPBE demo")
			_matikan()
		except Exception:
			pass


def _matikan() -> None:
	frappe.db.set_single_value(DT, {"aktif": 0, "sampai": None})
	frappe.db.commit()


def _check() -> str:
	"""The switch's guards and three steps (history, then a truck each), rolled back.
	bench --site bpt.localhost execute bpt.spbe_demo._check"""
	from unittest import mock

	assert mode() == "tunggal", "run it on a tunggal site (bpt.localhost)"
	frappe.set_user("Administrator")
	kode = "CEK-SPBE-DEMO"
	jumlah = lambda: frappe.db.count("Kunjungan SPBE", {"spbe": kode})  # noqa: E731
	try:
		with mock.patch.object(frappe.db, "commit", lambda *a, **k: None):
			doc = frappe.get_single(DT)
			doc.update({"aktif": 1, "spbe": "bad code<", "mor": "MOR 3", "durasi": "30 menit"})
			try:
				doc.save(ignore_permissions=True)
				raise AssertionError("a code with < was accepted")
			except frappe.ValidationError:
				frappe.clear_messages()
			doc = frappe.get_single(DT)  # the refused save left this object's timestamp behind
			doc.update({"aktif": 1, "spbe": kode.lower(), "mor": "MOR 3", "durasi": "30 menit"})
			doc.save(ignore_permissions=True)
			assert doc.spbe == kode and doc.sampai, "the code is not upper-cased or the run has no end"
			jalan()
			sesudah_riwayat = jumlah()
			assert sesudah_riwayat >= 14, f"the first minute filled {sesudah_riwayat} visits, not the history"
			jalan()
			jalan()
			dalam = frappe.db.count("Kunjungan SPBE", {"spbe": kode, "state": "IN_SITE"})
			assert 2 <= dalam <= 3, f"{dalam} demo trucks inside, not 2 to 3"
			assert int(_nilai("terkirim")) > 0 and str(_nilai("aktif")) == "1", "counters not written or switched off"
			for jenis in ("Dokumen SPBE", "Override SPBE"):
				assert frappe.db.count(jenis, {"spbe": kode}), f"no {jenis} in the demo data"
			# the five jenis the cloud keeps (2026-11-17): no crews, transactions or proses records; drivers named
			for jenis in ("Awak SPBE", "Transaksi SPBE"):
				assert not frappe.db.count(jenis, {"spbe": kode}), f"{jenis} in the demo data"
			kosong = frappe.db.count("Kunjungan SPBE", {"spbe": kode, "driver_name": ("in", ("", None))})
			assert not kosong, f"{kosong} demo visits without a driver's name"
			frappe.db.set_single_value(DT, "sampai", add_to_date(now_datetime(), minutes=-1))
			jalan()
			assert str(_nilai("aktif")) == "0", "a run past its Durasi did not switch off"
	finally:
		frappe.db.rollback()
	return "spbe_demo._check: ok"
