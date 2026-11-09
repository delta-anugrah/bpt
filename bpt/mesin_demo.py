"""The demo switch (Abel 2026-11-09): a sample machine an Administrator turns on from Desk ("Mesin Demo", BPT sidebar,
Mesin) so a client sees today's figures move during a demo, and turns off afterwards so the server's database is not
filled for nothing. It stores retests through the machine path itself (`mesin.periksa_retest` and `mesin._simpan`:
the same checks, controller, `id_mesin` key, daily cap per BPT and realtime update of BPT Live), from a scheduler job
inside the site: no token, no machine account, no `bpt_mesin` config and nothing opened to the internet. Only in mode
tunggal (the demo), only for a sample BPT (`bpt_data_contoh` 1, not deactivated), and it switches itself off after
`durasi_jam` or at the daily cap. Retests carry `id_mesin` `mesin-demo:TIRUAN-<seri>-<n>` and source Mesin; the next
`refresh-demo.sh` (it restores the base backup) removes them."""

import time
from datetime import datetime, timedelta

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime

from bpt import mesin, tiruan
from bpt.replikasi import mode

DT = "Mesin Demo"
PENGIRIM = "mesin-demo"  # the idempotency key's account part (`mesin._simpan`); not a User
BAGIAN = 4  # bursts per minute, one every JEDA seconds: BPT Live's counter moves every 15 s
JEDA = 15
PER_MENIT = (1, 60)
DURASI_JAM = (1, 12)
KUNCI = "bpt_mesin_demo_jalan"  # one run at a time (a run takes ~46 s, the cron fires every minute)


def _bpt_sah(pf) -> bool:
	if not pf:
		return False
	b = frappe.db.get_value("Plant Floor", pf, ["bpt_data_contoh", "bpt_nonaktif", "bpt_kode"], as_dict=True)
	return bool(b and b.bpt_data_contoh and not b.bpt_nonaktif and b.bpt_kode)


def periksa(doc) -> None:
	"""Mesin Demo `validate`: a switch turned on (or moved to another BPT or duration) starts a new run."""
	if not doc.aktif:
		doc.sampai = None
		return
	if mode() != "tunggal":
		frappe.throw("Mesin Demo hanya untuk situs demo (mode tunggal).")
	if not _bpt_sah(doc.plant_floor):
		frappe.throw("Pilih BPT data contoh yang aktif.")
	if not PER_MENIT[0] <= (doc.per_menit or 0) <= PER_MENIT[1]:
		frappe.throw(f"Retest per menit harus {PER_MENIT[0]} sampai {PER_MENIT[1]}.")
	if not DURASI_JAM[0] <= (doc.durasi_jam or 0) <= DURASI_JAM[1]:
		frappe.throw(f"Durasi harus {DURASI_JAM[0]} sampai {DURASI_JAM[1]} jam.")
	lama = doc.get_doc_before_save()
	if not lama or not lama.aktif or lama.plant_floor != doc.plant_floor or lama.durasi_jam != doc.durasi_jam:
		doc.sampai = add_to_date(now_datetime(), hours=doc.durasi_jam)
		doc.terkirim, doc.terakhir, doc.berikut = 0, None, 1
		doc.seri = int(time.time())  # new cylinder codes and keys per run: TRN<seri>-<n>, TIRUAN-<seri>-<n>


def _nilai(field: str):
	"""A fresh read of one field, past the per-request cache of Singles (another request may have switched it off)."""
	r = frappe.db.sql("select value from `tabSingles` where doctype = %s and field = %s", (DT, field))
	return r[0][0] if r else None


def _matikan() -> None:
	frappe.db.set_single_value(DT, {"aktif": 0, "sampai": None})
	frappe.db.commit()


def jalan() -> None:
	"""Cron every minute (hooks.py). Off, or outside mode tunggal: one cheap read and out. Never raises."""
	try:
		if mode() != "tunggal" or str(_nilai("aktif") or "0") != "1":
			return
		kunci = frappe.cache.make_key(KUNCI)
		if not frappe.cache.set(kunci, 1, nx=True, ex=JEDA * BAGIAN - 2):
			return
		try:
			_jalan()
		finally:
			frappe.cache.delete(kunci)
	except Exception:
		frappe.db.rollback()
		try:
			frappe.log_error("BPT: mesin demo")
		except Exception:
			pass


def _jalan(jeda: float = JEDA) -> int:
	"""One minute of retests in BAGIAN bursts. Returns how many were stored."""
	d = frappe.get_single(DT)
	if not d.aktif:
		return 0
	harian = (
		mesin.batas_harian()
	)  # the site's own cap, like a real machine's (fail closed: a broken one stops it)
	if (
		not d.sampai
		or now_datetime() >= get_datetime(d.sampai)
		or not _bpt_sah(d.plant_floor)
		or harian is None
	):
		_matikan()
		return 0
	pf, seri, nomor, terkirim = d.plant_floor, d.seri, d.berikut or 1, d.terkirim or 0
	stasiun = mesin._stasiun(pf)
	jaga = frappe._dict(user=PENGIRIM, plant_floor=pf, harian=harian, tabung_baru=0)
	hari, baru, tolak = {}, 0, {}
	porsi = [d.per_menit // BAGIAN + (i < d.per_menit % BAGIAN) for i in range(BAGIAN)]
	for i, n in enumerate(porsi):
		if i:
			# shortcut: holds a worker ~46 s a minute while on (the demo has one worker for every queue, so other jobs
			# wait under a minute); the switch is on only during a demo. Upgrade to one burst per job if that matters.
			time.sleep(jeda)
			# switched off, or turned on again (a new seri) while this run slept: stop without writing
			if str(_nilai("aktif") or "0") != "1" or str(_nilai("seri")) != str(seri):
				break
		sekarang = datetime.now(tiruan.ZONA)
		for k in range(n):
			data, kode = mesin.periksa_retest(
				tiruan.bangkit(seri, nomor, sekarang + timedelta(seconds=k)), pf
			)
			nomor += 1
			h = {"hasil": "tolak", "alasan": kode} if kode else mesin._simpan(jaga, data, stasiun, hari)
			if h["hasil"] == "baru":
				baru += 1
			elif h["hasil"] == "tolak":
				tolak[h["alasan"]] = tolak.get(h["alasan"], 0) + 1
		frappe.db.set_single_value(
			DT, {"berikut": nomor, "terkirim": terkirim + baru, "terakhir": now_datetime()}
		)
		frappe.db.commit()
		if tolak.get("batas-harian"):  # the BPT's daily machine cap (mesin.BATAS_HARIAN): stop for today
			_matikan()
			break
	mesin.audit(hasil="demo", user=PENGIRIM, plant_floor=pf, baru=baru, tolak=tolak)
	return baru


def _check():
	"""`bench --site bpt.localhost execute bpt.mesin_demo._check`: the switch's rules and one run, rolled back
	(frappe.db.commit is a no-op inside it; row counts compared). Needs seed_demo."""
	from bpt.replikasi import konfig_uji

	tabel = ("Retest Tabung", "Jejak Proses Tabung", "Tabung LPG")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	contoh = frappe.db.get_value(
		"Plant Floor", {"bpt_data_contoh": 1, "bpt_nonaktif": 0, "bpt_kode": ("is", "set")}
	)
	assert contoh, "no sample BPT: run bpt.setup.seed_demo first"
	commit_asli = frappe.db.commit
	frappe.db.commit = lambda *a, **k: None
	try:

		def simpan(**isi):
			d = frappe.get_single(DT)
			d.update(isi)
			d.save(ignore_permissions=True)
			return frappe.get_single(DT)

		def ditolak(teks, **isi):
			try:
				simpan(**isi)
			except frappe.ValidationError as e:
				assert teks in str(e), (teks, str(e))
				frappe.clear_messages()
				return
			raise AssertionError(f"accepted: {isi}")

		dasar = dict(aktif=1, plant_floor=contoh, per_menit=8, durasi_jam=1)
		with konfig_uji(bpt_mode="sumber"):
			ditolak("mode tunggal", **dasar)
		frappe.db.set_value("Plant Floor", contoh, "bpt_nonaktif", 1)  # a deactivated BPT (rolled back)
		ditolak("data contoh", **dasar)
		frappe.db.set_value("Plant Floor", contoh, "bpt_nonaktif", 0)
		ditolak("per menit", **{**dasar, "per_menit": 0})
		ditolak("per menit", **{**dasar, "per_menit": 61})
		ditolak("Durasi", **{**dasar, "durasi_jam": 13})
		d = simpan(**dasar)
		assert d.aktif and d.seri and d.berikut == 1 and d.terkirim == 0, d.as_dict()
		assert get_datetime(d.sampai) > now_datetime(), "sampai not set"
		seri = d.seri
		assert simpan(per_menit=10).seri == seri, "a rate change restarted the run"

		n0 = frappe.db.count("Retest Tabung", {"plant_floor": contoh, "source": "Mesin"})
		assert _jalan(jeda=0) == 10, "one run stores per_menit retests"
		assert frappe.db.count("Retest Tabung", {"plant_floor": contoh, "source": "Mesin"}) == n0 + 10
		d = frappe.get_single(DT)
		assert d.terkirim == 10 and d.berikut == 11, d.as_dict()
		r = frappe.get_all(
			"Retest Tabung", filters={"id_mesin": f"{PENGIRIM}:TIRUAN-{seri}-1"}, fields=["status", "tanggal"]
		)
		assert r and str(r[0].tanggal) == frappe.utils.today(), r

		# the site's daily machine cap applies (leak hunt 2026-11-09): a cap below today's count stores nothing
		with konfig_uji(bpt_mesin_batas_harian=1):
			assert _jalan(jeda=0) == 0, "the demo ignored bpt_mesin_batas_harian"
		with konfig_uji(bpt_mesin_batas_harian="rusak"):
			assert _jalan(jeda=0) == 0 and str(_nilai("aktif")) != "1", "a broken cap did not switch it off"
		simpan(**dasar)
		# a BPT that stops being sample data while running (a real bengkel) is never written: the run switches off
		frappe.db.set_value("Plant Floor", contoh, "bpt_data_contoh", 0)
		assert _jalan(jeda=0) == 0 and str(_nilai("aktif")) != "1", "a non-sample BPT was written"
		frappe.db.set_value("Plant Floor", contoh, "bpt_data_contoh", 1)
		simpan(**dasar)

		frappe.db.set_single_value(DT, "sampai", add_to_date(now_datetime(), minutes=-1))
		assert _jalan(jeda=0) == 0 and str(_nilai("aktif")) != "1", "an expired run did not switch off"

		d = simpan(aktif=0)
		assert not d.aktif and not d.sampai
		assert _jalan(jeda=0) == 0, "an off switch stored retests"
		jalan()  # the cron entry: off, so a no-op that never raises
	finally:
		frappe.db.commit = commit_asli
		frappe.db.rollback()
		frappe.cache.delete(frappe.cache.make_key(KUNCI))
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return {"ok": True}
