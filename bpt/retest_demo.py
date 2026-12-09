"""The demo switch (Abel 2026-11-09): sample retests an Administrator turns on from Desk ("Retest Demo", sidebar
Sistem, Demo) so a client sees today's figures move during a demo, and turns off afterwards so the server's database
is not filled for nothing. It stores retests through the retest core (`retest.periksa_retest` and `retest._simpan`:
the same checks, controller, `id_mesin` key, daily cap per BPT and realtime update of BPT Live), from a scheduler job
inside the site: no token, no account and nothing opened to the internet. Only in mode tunggal (the demo), only for a
sample BPT (`bpt_data_contoh` 1, not deactivated), and it switches itself off after its Durasi (`durasi`, or
`durasi_menit` for Custom) or at the daily cap. Retests carry `id_mesin` `mesin-demo:TIRUAN-<seri>-<n>` (a stored
prefix, kept) and source Mesin; the next `refresh-demo.sh` (it restores the base backup) removes them."""

import time
from datetime import datetime, timedelta

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime

from bpt import kamera, peran, retest, tiruan
from bpt.replikasi import mode

DT = "Retest Demo"
PENGIRIM = "mesin-demo"  # the idempotency key's sender part (`retest._simpan`; stored in id_mesin, kept); not a User
RENTANG = 56  # seconds a minute's retests are spread over, one by one (the next minute's job starts after it)
CEK = 5  # seconds between checks of the switch (and the status fields on the form)
PER_MENIT = (1, 60)
# the Durasi choices (Abel 2026-11-09), in minutes; "Custom" takes `durasi_menit` within DURASI_MENIT
DURASI = {"30 menit": 30, "60 menit": 60, "120 menit": 120, "180 menit": 180}
DURASI_MENIT = (10, 720)
KUNCI = "bpt_mesin_demo_jalan"  # one minute at a time: the job id and a Redis lock (a run takes ~56 s)
# "Semua BPT contoh" (Abel 2026-11-09: every BPT moves on the map, one tick to switch it on): a fixed total a minute,
# round robin over every sample BPT, each run going on where the last stopped (34 BPTs: 6 each, one every 10 s; 121 since
# Abel 2026-12-09 made every registered BPT a sample one: 1-2 each). The total, not a rate per BPT, so more BPTs never load
# the 2 GB demo more (~5 KB of database per retest, ~60 MB an hour; a 1-vCPU droplet kept up with ~175 a minute)
SEMUA_MENIT = 204
SAH = peran.BPT | {"bpt_data_contoh": 1, "bpt_nonaktif": 0}  # an SPBE has no retests


def _bpt_sah(pf) -> bool:
	if not pf:
		return False
	b = frappe.db.get_value("Plant Floor", pf, ["bpt_data_contoh", "bpt_nonaktif", "bpt_kode", "bpt_jenis"], as_dict=True)
	return bool(b and b.bpt_data_contoh and not b.bpt_nonaktif and b.bpt_kode and b.bpt_jenis == "BPT")


def _semua_bpt() -> list[str]:
	return frappe.get_all("Plant Floor", filters=SAH, pluck="name", order_by="name")


def _menit(doc) -> int | None:
	if doc.durasi == "Custom":
		return doc.durasi_menit if DURASI_MENIT[0] <= (doc.durasi_menit or 0) <= DURASI_MENIT[1] else None
	return DURASI.get(doc.durasi)


def periksa(doc) -> None:
	"""Retest Demo `validate`: a switch turned on (or moved to another BPT or duration) starts a new run."""
	if not doc.aktif:
		doc.sampai = None
		return
	if mode() != "tunggal":
		frappe.throw("Retest Demo hanya untuk situs demo (mode tunggal).")
	if doc.semua:
		if not _semua_bpt():
			frappe.throw("Belum ada BPT data contoh yang aktif.")
	elif not _bpt_sah(doc.plant_floor):
		frappe.throw("Pilih BPT data contoh yang aktif, atau centang Semua BPT contoh.")
	if not PER_MENIT[0] <= (doc.per_menit or 0) <= PER_MENIT[1]:
		frappe.throw(f"Retest per menit harus {PER_MENIT[0]} sampai {PER_MENIT[1]}.")
	menit = _menit(doc)
	if not menit:
		frappe.throw(f"Pilih durasi, atau isi Custom {DURASI_MENIT[0]} sampai {DURASI_MENIT[1]} menit.")
	lama = doc.get_doc_before_save()
	if (
		not lama
		or not lama.aktif
		or bool(lama.semua) != bool(doc.semua)
		or lama.plant_floor != doc.plant_floor
		or lama.durasi != doc.durasi
		or lama.durasi_menit != doc.durasi_menit
	):
		doc.sampai = add_to_date(now_datetime(), minutes=menit)
		doc.terkirim, doc.terakhir, doc.berikut = 0, None, 1
		# new cylinder codes and keys per run: TRN<seri>-<n>, TIRUAN-<seri>-<n>; above the last one, since two runs
		# started in the same second would share keys and the second would store nothing ("sudah")
		doc.seri = max(int(time.time()), ((lama and lama.seri) or 0) + 1)


def _nilai(field: str):
	"""A fresh read of one field, past the per-request cache of Singles (another request may have switched it off)."""
	r = frappe.db.sql("select value from `tabSingles` where doctype = %s and field = %s", (DT, field))
	return r[0][0] if r else None


def _matikan() -> None:
	frappe.db.set_single_value(DT, {"aktif": 0, "sampai": None})
	frappe.db.commit()


def jalan() -> None:
	"""Cron every minute (hooks.py). Off, or outside mode tunggal: one cheap read and out. On: hands the minute to
	`putar` as its own job and returns at once. A Scheduled Job Type without a log stamps `last_execution` when the job
	ends, so a cron job running ~1 min fired only every 2 minutes on the demo (2026-11-10); this one ends in
	milliseconds. Needs the scheduler to tick every minute (`scheduler_tick_interval` 60, deploy/droplet). Never raises."""
	try:
		if mode() != "tunggal" or str(_nilai("aktif") or "0") != "1":
			return
		# one at a time: a minute still running keeps its job id, so this enqueue is skipped
		frappe.enqueue("bpt.retest_demo.putar", queue="default", job_id=KUNCI, deduplicate=True)
	except Exception:
		try:
			frappe.log_error("BPT: retest demo")
		except Exception:
			pass


def putar() -> None:
	"""One minute of retests (the job `jalan` enqueues). Never raises."""
	try:
		kunci = frappe.cache.make_key(KUNCI)
		if not frappe.cache.set(kunci, 1, nx=True, ex=RENTANG * 2):
			return
		try:
			_jalan()
		finally:
			frappe.cache.delete(kunci)
	except Exception:
		frappe.db.rollback()
		try:
			frappe.log_error("BPT: retest demo")
		except Exception:
			pass


def _jalan(rentang: float = RENTANG) -> int:
	"""One minute of retests, one at a time and spread evenly over `rentang` seconds (Abel 2026-11-10: BPT Live counts
	up one by one, not in bursts). Returns how many were stored."""
	d = frappe.get_single(DT)
	if not d.aktif:
		return 0
	harian = retest.batas_harian()  # the site's own cap (fail closed: a broken one stops it)
	# a BPT that stopped being sample data (a real bengkel) is never written: Semua skips it, a single BPT switches off
	daftar = _semua_bpt() if d.semua else [d.plant_floor] if _bpt_sah(d.plant_floor) else []
	if not d.sampai or now_datetime() >= get_datetime(d.sampai) or not daftar or harian is None:
		_matikan()
		return 0
	seri, nomor, terkirim = d.seri, d.berikut or 1, d.terkirim or 0
	tujuan = [
		frappe._dict(
			pf=pf,
			stasiun=retest._stasiun(pf),
			tata=retest._tata(pf),  # its own layout: a step is that BPT's station number (Jesse 2026-10-29)
			jaga=frappe._dict(user=PENGIRIM, plant_floor=pf, harian=harian, tabung_baru=0),
			hari={},
			penuh=False,
		)
		for pf in daftar
	]
	# round robin: Semua takes SEMUA_MENIT turns over the BPTs from where the last run stopped (`nomor` counts every
	# turn), one retest every ~0.27 s; one BPT at 20 a minute: +1 every ~2.8 s
	n = SEMUA_MENIT if d.semua else d.per_menit
	urutan = [tujuan[(nomor - 1 + k) % len(tujuan)] for k in range(n)]
	langkah = rentang / len(urutan)
	foto = kamera.contoh_foto()  # station 12 photos (kamera.isi_contoh); none: retests without one
	baru, tolak, mulai, cek = 0, {}, time.monotonic(), time.monotonic()

	def catat():
		frappe.db.set_single_value(
			DT, {"berikut": nomor, "terkirim": terkirim + baru, "terakhir": now_datetime()}
		)
		frappe.db.commit()

	for k, t in enumerate(urutan):
		if t.penuh:
			continue
		# shortcut: holds the demo's one worker ~56 s a minute while on (other jobs wait under a minute); the switch is on
		# only during a demo. Timed from the run's start, so slow saves never push the run past the minute.
		time.sleep(max(0.0, mulai + k * langkah - time.monotonic()))
		if time.monotonic() - cek >= CEK:
			cek = time.monotonic()
			catat()
			# switched off, or turned on again (a new seri) meanwhile: stop without writing
			if str(_nilai("aktif") or "0") != "1" or str(_nilai("seri")) != str(seri):
				break
		data, kode = retest.periksa_retest(
			tiruan.bangkit(seri, nomor, datetime.now(tiruan.ZONA), t.tata["kunci"], t.tata["menit"]), t.pf
		)
		nomor += 1
		h = {"hasil": "tolak", "alasan": kode} if kode else retest._simpan(t.jaga, data, t.stasiun, t.hari)
		if h["hasil"] == "baru":
			baru += 1
			if foto:
				kamera.pinjam_foto(h["nama"], foto[nomor % len(foto)])
		elif h["hasil"] == "tolak":
			tolak[h["alasan"]] = tolak.get(h["alasan"], 0) + 1
			if h["alasan"] == "batas-harian":  # this BPT's daily cap (retest.batas_harian): done for today
				t.penuh = True
				if all(x.penuh for x in tujuan):  # every BPT at its cap: stop for today
					catat()
					_matikan()
					break
	else:
		catat()
	nama = daftar[0] if len(daftar) == 1 and not d.semua else f"semua ({len(daftar)})"
	retest.audit(hasil="demo", user=PENGIRIM, plant_floor=nama, baru=baru, tolak=tolak)
	return baru


def _check():
	"""`bench --site bpt.localhost execute bpt.retest_demo._check`: the switch's rules and one run, rolled back
	(frappe.db.commit is a no-op inside it; row counts compared). Needs seed_demo."""
	from bpt.replikasi import konfig_uji

	tabel = ("Retest Tabung", "Jejak Proses Tabung", "Tabung LPG")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	contoh = frappe.db.get_value("Plant Floor", SAH)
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

		dasar = dict(aktif=1, semua=0, plant_floor=contoh, per_menit=8, durasi="60 menit", durasi_menit=0)
		with konfig_uji(bpt_mode="sumber"):
			ditolak("mode tunggal", **dasar)
		frappe.db.set_value("Plant Floor", contoh, "bpt_nonaktif", 1)  # a deactivated BPT (rolled back)
		ditolak("data contoh", **dasar)
		frappe.db.set_value("Plant Floor", contoh, "bpt_nonaktif", 0)
		ditolak("per menit", **{**dasar, "per_menit": 0})
		ditolak("per menit", **{**dasar, "per_menit": 61})
		ditolak("durasi", **{**dasar, "durasi": ""})
		ditolak("durasi", **{**dasar, "durasi": "Custom", "durasi_menit": 9})
		ditolak("durasi", **{**dasar, "durasi": "Custom", "durasi_menit": 721})
		d = simpan(**{**dasar, "durasi": "Custom", "durasi_menit": 45})
		menit = (get_datetime(d.sampai) - now_datetime()).total_seconds() / 60
		assert 44 < menit <= 45, f"Custom 45 menit ran {menit:.1f} min"
		d = simpan(**{**dasar, "durasi": "30 menit"})
		menit = (get_datetime(d.sampai) - now_datetime()).total_seconds() / 60
		assert 29 < menit <= 30, f"30 menit ran {menit:.1f} min"
		simpan(aktif=0)
		d = simpan(**dasar)
		assert d.aktif and d.seri and d.berikut == 1 and d.terkirim == 0, d.as_dict()
		assert get_datetime(d.sampai) > now_datetime(), "sampai not set"
		seri = d.seri
		assert simpan(per_menit=10).seri == seri, "a rate change restarted the run"

		n0 = frappe.db.count("Retest Tabung", {"plant_floor": contoh, "source": "Mesin"})
		assert _jalan(rentang=0) == 10, "one run stores per_menit retests"
		assert frappe.db.count("Retest Tabung", {"plant_floor": contoh, "source": "Mesin"}) == n0 + 10
		d = frappe.get_single(DT)
		assert d.terkirim == 10 and d.berikut == 11, d.as_dict()
		r = frappe.get_all(
			"Retest Tabung", filters={"id_mesin": f"{PENGIRIM}:TIRUAN-{seri}-1"}, fields=["status", "tanggal"]
		)
		assert r and str(r[0].tanggal) == frappe.utils.today(), r

		# the site's daily retest cap applies (leak hunt 2026-11-09): a cap below today's count stores nothing
		with konfig_uji(bpt_retest_batas_harian=1):
			assert _jalan(rentang=0) == 0, "the demo ignored bpt_retest_batas_harian"
		with konfig_uji(bpt_retest_batas_harian="rusak"):
			assert _jalan(rentang=0) == 0 and str(_nilai("aktif")) != "1", (
				"a broken cap did not switch it off"
			)
		simpan(**dasar)
		# a BPT that stops being sample data while running (a real bengkel) is never written: the run switches off
		frappe.db.set_value("Plant Floor", contoh, "bpt_data_contoh", 0)
		assert _jalan(rentang=0) == 0 and str(_nilai("aktif")) != "1", "a non-sample BPT was written"
		frappe.db.set_value("Plant Floor", contoh, "bpt_data_contoh", 1)
		simpan(**dasar)

		# Semua BPT contoh: SEMUA_MENIT a run, round robin over every sample BPT, the next run going on where this one
		# stopped, no BPT needed; ticking it starts a new run
		semua = _semua_bpt()
		hitung = lambda: {  # noqa: E731
			pf: frappe.db.count("Retest Tabung", {"plant_floor": pf, "source": "Mesin"}) for pf in semua
		}
		d = simpan(semua=1, plant_floor=None)
		assert d.berikut == 1 and d.terkirim == 0, "ticking Semua did not start a new run"
		awal = hitung()
		assert _jalan(rentang=0) == SEMUA_MENIT, "Semua stored the wrong number"
		assert _jalan(rentang=0) == SEMUA_MENIT, "Semua's second run stored the wrong number"
		tambah = [hitung()[pf] - awal[pf] for pf in semua]
		# two runs: every BPT got its share, none more than one above another
		assert sum(tambah) == 2 * SEMUA_MENIT and max(tambah) - min(tambah) <= 1 and min(tambah) >= 1, tambah
		# a BPT that stops being sample data is skipped, the others go on and the switch stays on
		frappe.db.set_value("Plant Floor", contoh, "bpt_data_contoh", 0)
		awal = hitung()
		assert _jalan(rentang=0) == SEMUA_MENIT and str(_nilai("aktif")) == "1"
		assert hitung()[contoh] == awal[contoh], "Semua wrote a non-sample BPT"
		frappe.db.set_value("Plant Floor", contoh, "bpt_data_contoh", 1)
		# every BPT at the daily cap: nothing stored, switched off
		with konfig_uji(bpt_retest_batas_harian=1):
			assert _jalan(rentang=0) == 0 and str(_nilai("aktif")) != "1", (
				"Semua at the cap did not switch off"
			)
		simpan(**dasar)

		frappe.db.set_single_value(DT, "sampai", add_to_date(now_datetime(), minutes=-1))
		assert _jalan(rentang=0) == 0 and str(_nilai("aktif")) != "1", "an expired run did not switch off"

		d = simpan(aktif=0)
		assert not d.aktif and not d.sampai
		assert _jalan(rentang=0) == 0, "an off switch stored retests"
		jalan()  # the cron entry: off, so a no-op that never raises
	finally:
		frappe.db.commit = commit_asli
		frappe.db.rollback()
		frappe.cache.delete(frappe.cache.make_key(KUNCI))
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return {"ok": True}
