"""Short-lived Redis cache for BPT's heavy read screens (load test 2026-11-18: 100 users at once, MariaDB's one core the
limit from ~50 users; Abel 2026-11-19).

`ingat(nama, bagian, hitung)` caches `hitung()` under a key made of `nama` and `bagian` for `SEGAR` seconds. Scope is
in the key, never in the value: a caller puts in `bagian` everything its answer depends on (the BPTs the user may read,
`api.bpt_terlihat`, computed per request; the dates; a BPT's `versi`), so two users share an answer only when it would
be the same for both, and a role never reads another's.

Stale-while-revalidate: a value is kept `SIMPAN` seconds but is fresh for `SEGAR`. Past that, one request (a Redis
`SET NX` lock) computes it again while the others keep answering the stale value at once; with no value at all the others
wait up to `TUNGGU` seconds for that one request, then compute it themselves. So the cache never sends 100 users' worth of
the same heavy query to MariaDB when it expires, and an answer is at most `SEGAR` seconds old plus one computation.

`versi(pf)` / `naikkan(pf)`: a counter per BPT that `utils.publish` raises after a commit that changed it (a retest, a
station), so a BPT's latest-day figures (`api._hari_singgah`) are fresh on the twin's very next refetch while still cached
between changes. Writes that bypass `utils.publish` (raw SQL, `db.set_value`, a retest deleted) wait out `SEGAR`.

A broken or missing Redis never breaks a screen: every Redis error falls back to computing (`_check`).
"""

import hashlib
import json
import time

import frappe

SEGAR = 60  # seconds a value counts as fresh
SIMPAN = 600  # seconds Redis keeps it: past this it is never served, however stale
TUNGGU = 10  # seconds a request with nothing to serve waits for the one computing it
JEDA = 0.1  # poll interval while waiting
KUNCI_MAKS = 30  # seconds the compute lock lives if its holder dies
VERSI_UMUR = 86400  # seconds a BPT's version counter lives after its last change


def _kunci(nama: str, bagian) -> str:
	sidik = hashlib.sha256(json.dumps(bagian, default=str, separators=(",", ":")).encode()).hexdigest()[:32]
	return f"bpt:ingat:{nama}:{sidik}"


def _baca(kunci):
	"""(made, value) or None. expires=True keeps it out of the request-local cache, which stores a miss as None."""
	try:
		return frappe.cache.get_value(kunci, expires=True)
	except Exception:
		return None


def _tulis(kunci, nilai) -> None:
	try:
		frappe.cache.set_value(kunci, (time.time(), nilai), expires_in_sec=SIMPAN)
	except Exception:
		pass


def ingat(nama: str, bagian, hitung):
	"""`hitung()`, cached per (`nama`, `bagian`); see the module docstring."""
	if getattr(frappe.db, "transaction_writes", 0):
		# this transaction wrote: what it reads is not committed (a _check's rows, rolled back after) and may not be shared
		return hitung()
	kunci = _kunci(nama, bagian)
	ada = _baca(kunci)
	if ada and time.time() - ada[0] < SEGAR:
		return ada[1]
	try:
		kunci_hitung = frappe.cache.make_key(f"{kunci}:hitung")
		dapat = frappe.cache.set(kunci_hitung, 1, nx=True, ex=KUNCI_MAKS)
	except Exception:
		return hitung()  # no Redis: compute every time, as before the cache
	if dapat:
		try:
			nilai = hitung()
			_tulis(kunci, nilai)
			return nilai
		finally:
			try:
				frappe.cache.delete(kunci_hitung)
			except Exception:
				pass
	if ada:
		return ada[1]  # another request is computing it: the stale value now
	akhir = time.monotonic() + TUNGGU
	while time.monotonic() < akhir:
		time.sleep(JEDA)
		ada = _baca(kunci)
		if ada:
			return ada[1]
	return hitung()  # the computing request is slow or died: never fail the screen for it


def versi(pf: str) -> int:
	try:
		return int(frappe.cache.get(frappe.cache.make_key(f"bpt:versi:{pf}")) or 0)
	except Exception:
		return 0


def naikkan(pf: str) -> None:
	try:
		kunci = frappe.cache.make_key(f"bpt:versi:{pf}")
		frappe.cache.incr(kunci)
		# outlives every value keyed by it (SIMPAN), so a counter that lapsed back to 0 can't meet an old value
		frappe.cache.expire(kunci, VERSI_UMUR)
	except Exception:
		pass


def _check():
	"""bench --site bpt.localhost execute bpt.ingatan._check (Redis keys only, cleaned up)."""
	import threading

	nama, bagian = "_check", [frappe.generate_hash()]
	kunci = _kunci(nama, bagian)
	n = []

	def hitung():
		n.append(1)
		return {"n": len(n)}

	try:
		# a miss computes and stores; a hit doesn't compute
		assert ingat(nama, bagian, hitung) == {"n": 1} and ingat(nama, bagian, hitung) == {"n": 1} and len(n) == 1
		# another bagian (another user's BPTs, other dates) is another key
		assert ingat(nama, [*bagian, "lain"], hitung) == {"n": 2}
		# stale with the lock held elsewhere: the stale value at once, no compute
		frappe.cache.set_value(kunci, (time.time() - SEGAR - 1, {"n": "basi"}), expires_in_sec=SIMPAN)
		frappe.cache.set(frappe.cache.make_key(f"{kunci}:hitung"), 1, ex=KUNCI_MAKS)
		mulai = time.monotonic()
		assert ingat(nama, bagian, hitung) == {"n": "basi"} and len(n) == 2 and time.monotonic() - mulai < 1
		# stale and free: this request computes again and releases the lock
		frappe.cache.delete(frappe.cache.make_key(f"{kunci}:hitung"))
		assert ingat(nama, bagian, hitung) == {"n": 3}
		assert not frappe.cache.get(frappe.cache.make_key(f"{kunci}:hitung")), "the compute lock was not released"
		# nothing cached, lock held: wait for the holder's value (stored by another thread meanwhile)
		frappe.cache.delete_value(kunci)
		frappe.cache.set(frappe.cache.make_key(f"{kunci}:hitung"), 1, ex=KUNCI_MAKS)
		situs = frappe.local.site

		def isi():
			frappe.init(situs)
			frappe.connect()
			try:
				time.sleep(0.3)
				_tulis(kunci, {"n": "lain"})
			finally:
				frappe.destroy()

		t = threading.Thread(target=isi)
		t.start()
		assert ingat(nama, bagian, hitung) == {"n": "lain"} and len(n) == 3, "a waiting request computed"
		t.join()
		# the holder died: after TUNGGU it computes itself (shortened here)
		global TUNGGU
		lama, TUNGGU = TUNGGU, 0.3
		try:
			frappe.cache.delete_value(kunci)
			assert ingat(nama, bagian, hitung) == {"n": 4}
		finally:
			TUNGGU = lama
		# a failure in hitung releases the lock and reaches the caller
		frappe.cache.delete(frappe.cache.make_key(f"{kunci}:hitung"))
		frappe.cache.delete_value(kunci)
		try:
			ingat(nama, bagian, lambda: 1 / 0)
			raise AssertionError("hitung's error was swallowed")
		except ZeroDivisionError:
			pass
		assert not frappe.cache.get(frappe.cache.make_key(f"{kunci}:hitung")), "lock kept after a failure"
		# inside a transaction that wrote: computed, neither read from nor stored in the cache
		frappe.db.transaction_writes, tulis = 1, frappe.db.transaction_writes
		try:
			assert ingat(nama, bagian, hitung) == {"n": 5} and not _baca(kunci), "a writing transaction used the cache"
		finally:
			frappe.db.transaction_writes = tulis
		# versi rises by one per naikkan
		pf = f"_check-{bagian[0]}"
		v = versi(pf)
		naikkan(pf)
		assert versi(pf) == v + 1
		assert 0 < frappe.cache.ttl(frappe.cache.make_key(f"bpt:versi:{pf}")) <= VERSI_UMUR, "the version counter never expires"
		# a broken Redis computes every time, never raises
		asli = frappe.cache.get_value, frappe.cache.set

		def rusak(*a, **k):
			raise ConnectionError("redis down")

		frappe.cache.get_value = frappe.cache.set = rusak
		try:
			assert ingat(nama, bagian, hitung) == {"n": 6} and ingat(nama, bagian, hitung) == {"n": 7}
		finally:
			frappe.cache.get_value, frappe.cache.set = asli
	finally:
		for k in (kunci, _kunci(nama, [*bagian, "lain"])):
			frappe.cache.delete_value(k)
		frappe.cache.delete(frappe.cache.make_key(f"{kunci}:hitung"))
		frappe.cache.delete(frappe.cache.make_key(f"bpt:versi:_check-{bagian[0]}"))
	print("ingatan._check: lulus")
