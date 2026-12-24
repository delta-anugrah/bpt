"""The SPBE Demo switch (Abel 2026-11-16): the SPBE Gate twin of Retest Demo (`bpt/retest_demo.py`). An Administrator
turns it on from Desk (sidebar Sistem, Demo) so a client sees Data Kendaraan move during a demo: the first minute
fills 10 hours of history (companies, vehicles, documents, visits with their driver's name, overrides), then
every minute one truck leaves and one comes in (`spbe.demo_langkah`, through `spbe.proses`: the same checks as a real PC's
`spbe.kirim`, realtime by `publish_spbe`). Only in mode tunggal (the demo), and it switches itself off after its
Durasi. The data is invented (DEMO_PT, DEMO_KENDARAAN in `bpt/spbe.py`); `refresh-demo.sh` removes it on the droplet.
Lokasi SPBE (Abel 2026-12-09): with an SPBE site picked, the data goes to that site's gate row (made and linked when
missing, `_gerbang`), so its owner and operator see it too; without one, a test gate row by code, linked to no site.
The demo ids are fixed per SPBE code (uuid5): what `bpt.hapus` deleted never comes back for that code, so after deleting a
whole demo SPBE use a new code."""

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
	if doc.lokasi:
		doc.spbe, doc.mor = _gerbang(doc.lokasi)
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


def _gerbang(lokasi: str) -> tuple[str, str]:
	"""The gate row of an SPBE site (Abel 2026-12-09: the demo fills PT Chunur, so its owner and operator see it through
	`peran.lingkup_spbe`): the linked one, else a new one named by the site's code, as `bengkel.daftar_spbe` makes it."""
	pf = frappe.db.get_value(
		"Plant Floor", lokasi, ["name", "bpt_jenis", "bpt_kode", "bpt_mor"], as_dict=True
	)
	if not pf or pf.bpt_jenis != "SPBE":
		frappe.throw("Lokasi harus SPBE (Plant Floor jenis SPBE).")
	if pf.bpt_mor not in MOR:
		frappe.throw(f"Isi MOR lokasi {pf.name} dulu.")
	ada = frappe.db.get_value("SPBE", {"plant_floor": pf.name}, ["name", "mor"])
	if ada:
		return ada
	kode = (pf.bpt_kode or "").strip().upper()
	if not POLA_KODE.fullmatch(kode):
		frappe.throw(f"Kode lokasi {pf.name} harus huruf besar, angka atau tanda minus.")
	if frappe.db.exists("SPBE", kode):
		frappe.throw(f"Kode SPBE {kode} sudah dipakai SPBE lain yang tidak tertaut ke {pf.name}.")
	frappe.get_doc(
		{"doctype": "SPBE", "kode": kode, "nama_spbe": pf.name, "mor": pf.bpt_mor, "plant_floor": pf.name}
	).insert(ignore_permissions=True)
	return kode, pf.bpt_mor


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
			# Lokasi (2026-12-09): a BPT site is refused; an SPBE site fills its own linked gate row
			bpt = frappe.db.get_value("Plant Floor", {"bpt_jenis": "BPT", "bpt_kode": ["is", "set"]})
			situs = frappe.db.get_value("Plant Floor", {"bpt_jenis": "SPBE", "bpt_kode": ["is", "set"]})
			assert bpt and situs, "no sample BPT or SPBE site: run bpt.setup.seed_demo first"
			doc = frappe.get_single(DT)
			doc.update({"aktif": 1, "lokasi": bpt, "spbe": "", "mor": ""})
			try:
				doc.save(ignore_permissions=True)
				raise AssertionError("a BPT site was accepted as the SPBE Demo's location")
			except frappe.ValidationError:
				frappe.clear_messages()
			doc = frappe.get_single(DT)
			doc.update({"aktif": 1, "lokasi": situs, "spbe": "LAIN", "mor": "MOR 1"})
			doc.save(ignore_permissions=True)
			gerbang = frappe.db.get_value("SPBE", doc.spbe, ["plant_floor", "mor"], as_dict=True)
			pf_mor = frappe.db.get_value("Plant Floor", situs, "bpt_mor")
			assert gerbang and gerbang.plant_floor == situs, (
				f"{doc.spbe} is not the gate row linked to {situs}"
			)
			assert doc.mor == gerbang.mor == pf_mor, f"MOR {doc.mor} is not the site's {pf_mor}"
			jalan()
			assert frappe.db.count("Kunjungan SPBE", {"spbe": doc.spbe}) >= 14, (
				"no history on the site's gate row"
			)
			frappe.get_single(DT).save(ignore_permissions=True)  # jalan() wrote the Single: a fresh copy
			assert frappe.db.count("SPBE", {"plant_floor": situs}) == 1, "a second save made another gate row"
	finally:
		frappe.db.rollback()
	return "spbe_demo._check: ok"
