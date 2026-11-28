"""The on-prem copy's page applier (design: docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md, §6.3,
§15 item 3). Why this module exists:

A page pulled from the cloud's `tarik` endpoint must land whole or not at all, and the cursor must move in the same
transaction, so a crash or a refused page never leaves half a page or a cursor past rows that were not written.
`terapkan` validates the page (`periksa.halaman`), checks the archive brake before writing, then renames, archives,
upserts (`simpan`, raw SQL, never a controller) and moves `Status Replikasi.kursor`. It never commits: the puller
(Task 6) commits, or rolls back everything on any exception. `setelah_commit` then does what `simpan` skips on
purpose: clear document caches, re-derive the MOR scope and Alokasi rows (`peran.sinkron`, `alokasi.sinkron`; on the
cloud `peran.ubah` does both from doc_events) and tell BPT Live to refetch.
"""

import json
import os
import random
import re
import stat
import time
from contextlib import contextmanager

import frappe
import requests
from frappe.model.rename_doc import rename_doc

from bpt import replikasi
from bpt.replikasi import arsip, konfig, mode, periksa, simpan, skema, sumber

PENGGUNA = "Administrator"  # `oleh` for simpan: the copy has no replication user of its own
STATUS = "Status Replikasi"
POTONGAN = 500  # names per IN (...) query
STRUKTUR = ("Plant Floor", "Workstation")  # a change here moves a MOR user's scope or an Alokasi row
# Status Replikasi.alasan holds a short code only (a HalamanDitolak.alasan or a fixed code), never exception text:
# Pertamina's badge may show it, and an exception can carry record content or a path
POLA_ALASAN = re.compile(r"^[a-z-]+(:[A-Za-z0-9 ._-]+)?$")
ALASAN_LAIN = "galat"  # stored instead of anything that is not a code
ALASAN_MAKS = 140


def alasan_aman(alasan) -> str:
	"""`alasan` when it is a short code, else `ALASAN_LAIN`."""
	if isinstance(alasan, str) and len(alasan) <= ALASAN_MAKS and POLA_ALASAN.fullmatch(alasan):
		return alasan
	return ALASAN_LAIN


def tulis_status(nilai: dict) -> None:
	"""Write fields of `Status Replikasi` in the caller's transaction (no controller save). Every writer goes
	through here so `alasan` is always a code."""
	nilai = dict(nilai)
	if nilai.get("alasan") not in (None, ""):  # empty clears it
		nilai["alasan"] = alasan_aman(nilai["alasan"])
	frappe.db.set_single_value(STATUS, nilai)
	# set_single_value leaves Frappe's per-transaction value cache as it was: a read after this write would see
	# the old value until the next commit or rollback
	frappe.db.value_cache.pop(STATUS, None)


def _tolak(alasan: str):
	raise periksa.HalamanDitolak(alasan)


def _link(dt: str) -> list[tuple[str, str]]:
	"""(fieldname, target DocType) of the sent Link fields of `dt` that point at a replicated DocType. Company is
	not replicated, so a link to it is never checked."""
	meta = frappe.get_meta(dt)
	hasil = []
	for fn in skema.kolom(dt):
		f = meta.get_field(fn)
		if f and f.fieldtype == "Link" and f.options in skema.REPLIKA:
			hasil.append((fn, f.options))
	return hasil


def _ada(dt: str, nama: list[str]) -> list[str]:
	"""Stored names of the rows of `dt` that `nama` matches, decided by MariaDB's collation (case, accents)."""
	hasil = []
	for i in range(0, len(nama), POTONGAN):
		hasil += frappe.db.sql(
			f"select `name` from `tab{dt}` where `name` in %s", (nama[i : i + POTONGAN],), pluck=True
		)
	return hasil


def _hilang(dt: str, nilai: set[str]) -> bool:
	"""True when any value in `nilai` is not a row of `dt`. An exact match is enough; any other value is asked
	alone, so case- or accent-only differences are decided by SQL, never by a Python fold."""
	if not nilai:
		return False
	tepat = set(_ada(dt, sorted(nilai)))
	return any(not frappe.db.sql(f"select 1 from `tab{dt}` where `name` = %s", (v,)) for v in nilai - tepat)


def _cek_link(rekaman: dict) -> None:
	"""Every Link of a written row (parent or child) to a replicated DocType must point at a row that exists now:
	written by this page or already local. Run after the page's writes, so SQL decides both."""
	for dt, daftar in rekaman.items():
		for fn, target in _link(dt):
			if _hilang(target, {r[fn] for r in daftar if r.get(fn)}):
				_tolak(f"link:{dt}.{fn}")
		for fieldname, dt_anak in skema.REPLIKA[dt].get("anak", {}).items():
			for fn, target in _link(dt_anak):
				if _hilang(target, {a[fn] for r in daftar for a in r[fieldname] if a.get(fn)}):
					_tolak(f"link:{dt_anak}.{fn}")


def _plant_floor(dt: str, nama: list[str]) -> set[str]:
	"""The BPTs these rows belong to now (before they are renamed, archived or overwritten)."""
	if not nama:
		return set()
	if dt == "Plant Floor":
		return set(_ada(dt, nama))
	if dt not in ("Workstation", "Retest Tabung"):
		return set()
	hasil = set()
	for i in range(0, len(nama), POTONGAN):
		hasil |= set(
			frappe.db.sql(
				f"select `plant_floor` from `tab{dt}` where `name` in %s and ifnull(`plant_floor`, '') != ''",
				(nama[i : i + POTONGAN],),
				pluck=True,
			)
		)
	return hasil


def _spbe(dt: str, nama: list[str]) -> set[str]:
	"""The SPBEs these rows belong to now (before they are renamed, archived or overwritten), like `_plant_floor`:
	a data row moving to another SPBE, or archived, changes its old SPBE's Data Kendaraan page too."""
	from bpt import peran

	if not nama:
		return set()
	if dt == "SPBE":
		return set(_ada(dt, nama))
	if dt not in peran.SPBE_DATA:
		return set()
	hasil = set()
	for i in range(0, len(nama), POTONGAN):
		hasil |= set(
			frappe.db.sql(
				f"select `spbe` from `tab{dt}` where `name` in %s and ifnull(`spbe`, '') != ''",
				(nama[i : i + POTONGAN],),
				pluck=True,
			)
		)
	return hasil


def _ganti_nama(g: dict, urutan: int, sebelum_arsip=None) -> tuple[str | None, list[str]]:
	"""One rename. Never a merge. Returns (the stored old name, or None when skipped; the names archived to free the
	new one).

	An old name missing locally is always skipped (a no-op): `sumber` sends every rename, also of a record created,
	renamed (and maybe deleted, or renamed again in a later page) between two pulls, which this copy never had.
	The record, if it still exists, arrives in `rekaman` of this page or a later one. When the new name belongs to
	another local row (a case- or accent-only rename of the same row is fine; MariaDB's collation decides), that
	row is archived first (`arsip.arsipkan`, log number `urutan`), never lost: the cloud deleted it before renaming
	onto its name between two pulls, or `cocok` inserted the renamed record from the cloud before this rename
	arrived. The page carries the current state of the new name. `sebelum_arsip(doctype)` runs before that archive
	(the page's brake)."""
	dt, lama, baru = g["doctype"], g["lama"], g["baru"]
	baris_lama = frappe.db.sql(
		f"select `name` from `tab{dt}` where `name` = %s for update", (lama,), pluck=True
	)
	if not baris_lama:
		return None, []
	if lama == baru:
		_tolak("ganti-nama")
	baris_baru = frappe.db.sql(
		f"select `name` from `tab{dt}` where `name` = %s for update", (baru,), pluck=True
	)
	ditimpa = [n for n in baris_baru if n != baris_lama[0]]
	if ditimpa:
		if sebelum_arsip:
			sebelum_arsip(dt, len(ditimpa))
		arsip.arsipkan(dt, ditimpa, urutan)
	sebelumnya = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True
	try:
		# rename_doc moves every local Link to the new name, as the cloud's rename did. The model's function (what
		# frappe.rename_doc calls) takes ignore_permissions: the puller is not a Desk user's request
		jadi = rename_doc(
			doctype=dt,
			old=baris_lama[0],
			new=baru,
			force=True,
			merge=False,
			ignore_permissions=True,
			show_alert=False,
			rebuild_search=False,
		)
	finally:
		frappe.flags.bpt_replikasi = sebelumnya
	if jadi != baru:
		_tolak("ganti-nama")  # a before_rename hook changed the name: the copy would drift from the cloud
	return baris_lama[0], ditimpa


def _cek_anak(rekaman: dict) -> None:
	"""Child rows are plain INSERTs (`simpan`): an incoming child name held by a local parent that this page does
	not rewrite would fail at the database. Refuse the page with a reason instead."""
	for dt, daftar in rekaman.items():
		induk = [r["name"] for r in daftar]
		for fieldname, dt_anak in skema.REPLIKA[dt].get("anak", {}).items():
			nama = [a["name"] for r in daftar for a in r[fieldname]]
			for i in range(0, len(nama), POTONGAN):
				if frappe.db.sql(
					f"select 1 from `tab{dt_anak}` where `name` in %s and not (`parenttype` = %s "
					"and `parentfield` = %s and `parent` in %s) limit 1",
					(nama[i : i + POTONGAN], dt, fieldname, induk),
				):
					_tolak(f"anak-bentrok:{dt_anak}")


def tulis_rekaman(rekaman: dict, hasil: frappe._dict) -> None:
	"""Upsert records already cleaned by `periksa.halaman` ({doctype: rows}) in `REPLIKA` order, in the caller's
	transaction: the child-name check before, the link check after. Fills `hasil.rekaman`, `plant_floor` and
	`struktur`, and `spbe` (the SPBEs written: SPBE rows and the old and new `spbe` of SPBE data rows); the caller
	re-derives the scope when `struktur` (shared by `terapkan` and `cocok.cocokkan`)."""
	_cek_anak(rekaman)
	for dt in skema.REPLIKA:
		daftar = rekaman.get(dt)
		if not daftar:
			continue
		nama = [r["name"] for r in daftar]
		hasil.plant_floor |= _plant_floor(dt, nama)  # a Workstation moving away: its old BPT changes too
		# the SPBEs whose Data Kendaraan page must refetch (setelah_commit publishes each once): old and new
		spbe = _spbe(dt, nama)
		simpan.simpan(dt, daftar, PENGGUNA)
		hasil.plant_floor |= _plant_floor(dt, nama)
		hasil.setdefault("spbe", set()).update(spbe | _spbe(dt, nama))
		hasil.rekaman[dt] = nama
		hasil.struktur |= dt in STRUKTUR
	_cek_link(rekaman)


def terapkan(h: dict, kursor: int) -> frappe._dict:
	"""Apply one `tarik` page on the copy, in the caller's transaction; never commits. Raises
	`periksa.HalamanDitolak` (the caller rolls back everything, the cursor stays) for a page that fails validation,
	trips the archive brake, renames onto a taken name or from a missing one, links to a missing record, or
	carries a child name another local parent holds. `kursor` must be the copy's own stored cursor.

	Order: validate; the archive brake (before any write); renames (`urutan` order); archives (`hapus`); upserts in
	`REPLIKA` order; the link check; `peran.sinkron` and `alokasi.sinkron` when a Plant Floor or Workstation changed;
	then `Status Replikasi.kursor` and `data_per`. Archives go before the upserts
	(the spec lists them last): `hapus` and `rekaman` never share a name (periksa), so the result is the same, and a
	deleted parent's child names are free before a new record reuses them.

	Returns `rekaman` ({doctype: [names]}), `hapus` ([{doctype, nama}] archived, also a row archived to free a
	rename's new name), `ganti_nama` ([{doctype, lama, baru}]), `plant_floor` (the BPTs to publish), `spbe` (the
	SPBEs to publish: written, renamed or archived SPBE rows and the old and new `spbe` of such SPBE data rows) and
	`struktur` (a Plant Floor or Workstation changed).

	The archive brake (`arsip.lewat_batas`) counts every row the page archives per DocType, deletes and rename
	collisions together, on top of what was archived today (`arsip.harian`); a refusal carries the page's
	`arsip.sidik_halaman` so the stop records which page was held, and `arsip.setujui` (bench) approves exactly that
	page; an applied page spends the approval."""
	if mode() != "salinan":
		frappe.throw("Penerap halaman hanya jalan di mode salinan.", frappe.ValidationError)
	p = periksa.halaman(h, kursor, sumber.VERSI)
	if kursor != int(frappe.db.get_single_value(STATUS, "kursor") or 0):
		_tolak("kursor-lokal")  # the copy computes its cursor itself; a caller with another one is stale
	sidik = arsip.sidik_halaman(p["hapus"], p["ganti_nama"])
	izin = arsip.izin(kursor, sidik)
	hari = arsip.harian()
	dasar = arsip.dasar_baru()  # the day's base per DocType, taken before this page writes anything

	def batas(dt: str, n: int) -> None:
		if arsip.lewat_batas(dt, n, izin, hari, dasar):
			e = periksa.HalamanDitolak(f"batas-arsip:{dt}")
			e.ditahan = {"kursor": kursor, "sidik": sidik}  # recorded by the stop, for arsip.setujui
			e.dasar = dasar  # the stop keeps the day's base too
			raise e

	hapus: dict[str, list[str]] = {}
	for x in p["hapus"]:
		hapus.setdefault(x["doctype"], []).append(x["nama"])
	awal: dict[str, int] = {}
	for dt, nama in hapus.items():
		# early, before any write: only names the copy holds count (a record created and deleted between two pulls
		# archives nothing). Renames can still move names into `hapus`, so the brake runs again right before
		# archiving, on what will really be archived
		awal[dt] = len(_ada(dt, nama))
		batas(dt, awal[dt])

	tabrak: dict[str, int] = {}  # rows archived to free a rename's new name, per DocType

	def rem_tabrak(dt: str, n: int) -> None:
		tabrak[dt] = tabrak.get(dt, 0) + n
		batas(dt, awal.get(dt, 0) + tabrak[dt])

	hasil = frappe._dict(rekaman={}, hapus=[], ganti_nama=[], plant_floor=set(), struktur=False, spbe=set())
	for g in p["ganti_nama"]:
		dt = g["doctype"]
		hasil.plant_floor |= _plant_floor(dt, [g["lama"], g["baru"]])
		hasil.spbe |= _spbe(dt, [g["lama"], g["baru"]])
		lama, ditimpa = _ganti_nama(g, p["urutan_terakhir"], rem_tabrak)
		if lama is None:
			continue
		hasil.hapus += [{"doctype": dt, "nama": n} for n in ditimpa]
		hasil.ganti_nama.append({"doctype": dt, "lama": lama, "baru": g["baru"]})
		hasil.plant_floor |= _plant_floor(dt, [g["baru"]])
		hasil.spbe |= _spbe(dt, [g["baru"]])
		hasil.struktur |= dt in STRUKTUR

	diarsip = dict(tabrak)  # rows archived per DocType by this page, for the day's count
	for dt in reversed(skema.REPLIKA):  # records before what they link to (no FK, but a readable order)
		nama = _ada(dt, hapus.get(dt, []))
		if not nama:
			continue
		batas(dt, len(nama) + tabrak.get(dt, 0))  # renamed A -> B, then hapus B: the early count saw no B
		diarsip[dt] = diarsip.get(dt, 0) + len(nama)
		hasil.plant_floor |= _plant_floor(dt, nama)
		hasil.spbe |= _spbe(dt, nama)  # an archived visit: its SPBE's page drops it
		arsip.arsipkan(dt, nama, p["urutan_terakhir"])
		hasil.hapus += [{"doctype": dt, "nama": n} for n in nama]
		hasil.struktur |= dt in STRUKTUR

	tulis_rekaman(p["rekaman"], hasil)
	if hasil.struktur:
		# in the page's transaction: a crash between this commit and a later one must not leave an old MOR or
		# company User Permission open (fail closed). simpan skips peran.ubah, which does this on the cloud
		from bpt import alokasi, peran

		peran.sinkron()
		alokasi.sinkron()

	status = {
		"kursor": p["urutan_terakhir"],
		"data_per": p["waktu_server"],
		"tanda_kursor": p.get("tanda") or "",
	}
	if frappe.db.get_single_value(STATUS, "izin_arsip", cache=False):
		status["izin_arsip"] = ""  # one shot: an approval never outlives the page it was given for
	if any(diarsip.values()) or dasar:
		status["arsip_harian"] = arsip.harian_baru(diarsip, izin, dasar)
	tulis_status(status)
	return hasil


def setelah_commit(hasil: frappe._dict) -> None:
	"""After the page's commit: drop cached documents and tell BPT Live to refetch once per BPT. Writes nothing;
	`utils.publish` is sent at the next commit (after_commit), so the caller's next commit or the job's end
	delivers it."""
	from bpt import utils

	for dt, nama in hasil.rekaman.items():
		for n in nama:
			frappe.clear_document_cache(dt, n)
	for x in hasil.hapus:
		frappe.clear_document_cache(x["doctype"], x["nama"])
	for g in hasil.ganti_nama:
		frappe.clear_document_cache(g["doctype"], g["lama"])
		frappe.clear_document_cache(g["doctype"], g["baru"])
	for pf in sorted(hasil.plant_floor):
		utils.publish(pf)
	for s in sorted(hasil.get("spbe") or ()):
		utils.publish_spbe(s)


# --- the puller (§6.3, §6.5) --------------------------------------------------------------------------------------
# Nothing below is whitelisted: the cron hook, `bench execute` and the checks are the only callers.

HALAMAN = 500  # log rows per tarik in a scheduled round
HALAMAN_MAKS_PUTARAN = 20  # pages per round at most
DETIK_PUTARAN = 50  # a round starts no new page after this many seconds (the cron fires every minute)
JEDA_AWAL = 60  # seconds after the first failure; doubles per failure in a row
JEDA_MAKS = 900
JITTER = 0.2  # +-20 % on every backoff, so many copies do not retry in step
WAKTU_SAMBUNG_BACA = (10, 60)  # requests' (connect, read) timeout; read is per socket read
WAKTU_TOTAL = 30  # seconds for a whole response body, checked between chunks: a slow drip still ends
# A cron job runs on the default queue under RQ's 300 s timeout; a killed round would leave its page uncommitted
# but its audit/status unwritten. Worst case of one request: connect 10 + headers 60 + body WAKTU_TOTAL 30 + one
# last stalled read 60 = 160 s (WAKTU_PERMINTAAN). A round starts no page after DETIK_PUTARAN 50 s, so its last
# page ends by 50 + 160 + applying it (500 rows, ~30 s) = 240 s. dorong_alokasi (one more request) runs only
# when the pull ended before DETIK_PUTARAN: at most 50 + 160 = 210 s. dorong_spk starts no call after DETIK_PUTARAN
# either (its `tenggat`), so its last call also ends by 210 s. All stay under 300 s with room.
WAKTU_PERMINTAAN = WAKTU_SAMBUNG_BACA[0] + WAKTU_SAMBUNG_BACA[1] + WAKTU_TOTAL + WAKTU_SAMBUNG_BACA[1]
BATAS_JOB = 240  # the bound the arithmetic above must keep (asserted in _check_putaran)
TOKEN_MAKS = 1024  # bytes of the token file; a longer file is refused, never cut
UKURAN_MAKS = 20 * 1024 * 1024  # bytes of a response body, refused before JSON parsing
KUNCI_PUTARAN = "bpt_salinan"  # GET_LOCK prefix; `_kunci()` adds the database (lock names are server-wide)
METODE_SUMBER = "/api/method/bpt.replikasi.sumber."
_TEKS_KURSOR = (("Kursor di depan sumber", "kursor-di-depan"), ("Kursor terlalu lama", "kursor-terlalu-lama"))
_TEKS_LAIN = (
	("Waktu habis", "waktu-habis"),
	("Parameter tidak valid", "parameter"),
	("Partisi terlalu besar", "partisi-besar"),
	("Ditolak. ID", "ditolak"),
)


class GagalSumber(Exception):
	"""The cloud answered something other than a usable 200. `kode` is a short code, never the response body."""

	def __init__(self, status: int, kode: str):
		super().__init__(f"{status} {kode}")
		self.status = status
		self.kode = kode


class KursorDitolak(GagalSumber):
	"""417 "Kursor di depan sumber" (the cloud was restored from an old backup) or "Kursor terlalu lama" (our cursor
	is below the purge line). Retrying cannot help: the puller stops (tahap Berhenti) for a full resync."""


class ConfigSalinan(frappe.ValidationError):
	"""The copy's client config is missing or unsafe; its text is the code `config-salinan`."""

	def __init__(self):
		super().__init__("config-salinan")


def _galat(status: int, teks: str) -> GagalSumber:
	"""Map a non-200 answer to an exception with a fixed code. The body is only searched for the cloud's own
	texts (sumber.py), never kept: it could carry a path or a traceback."""
	if status == 417:
		for cari, kode in _TEKS_KURSOR:
			if cari in teks:
				return KursorDitolak(status, kode)
	for cari, kode in _TEKS_LAIN:
		if cari in teks:
			return GagalSumber(status, kode)
	if 300 <= status < 400:
		return GagalSumber(status, "alih")
	if status == 429:
		return GagalSumber(status, "batas")
	return GagalSumber(status, "http")


def _file(jalur, rahasia: bool = False) -> str:
	"""A config path that must be an existing regular file; a secret one must not be readable by group or others."""
	if not isinstance(jalur, str) or not jalur:
		raise ConfigSalinan()
	try:
		info = os.stat(jalur)
	except OSError:
		raise ConfigSalinan() from None
	if not stat.S_ISREG(info.st_mode) or (rahasia and stat.S_IMODE(info.st_mode) & 0o077):
		raise ConfigSalinan()
	return jalur


def _baca(r) -> bytes:
	"""The body of a streamed response, at most UKURAN_MAKS bytes and WAKTU_TOTAL seconds. Only an uncompressed body
	is read (the session asks for `identity`): the cap counts decoded bytes, so a compressed one could inflate far
	past it inside a single chunk if the decoder ever stops bounding its output."""
	if (r.headers.get("Content-Encoding") or "identity").strip().lower() != "identity":
		raise GagalSumber(r.status_code, "terkompresi")
	panjang = r.headers.get("Content-Length")
	if panjang and panjang.strip().isdigit() and int(panjang) > UKURAN_MAKS:
		raise GagalSumber(r.status_code, "terlalu-besar")
	isi = bytearray()
	akhir = time.monotonic() + WAKTU_TOTAL
	for potongan in r.iter_content(chunk_size=65536):
		isi += potongan
		if len(isi) > UKURAN_MAKS:
			raise GagalSumber(r.status_code, "terlalu-besar")
		if time.monotonic() > akhir:
			raise GagalSumber(r.status_code, "waktu-habis")
	return bytes(isi)


class Klien:
	"""The copy's mTLS client to the cloud's replication endpoints (§6.3). Config (site config, paths only): the
	cloud URL (https), a token file `key:secret` and the client's private key (neither readable by group or others,
	0400/0600), the client certificate, our private CA (the only trust anchor: never a public CA, never off) and an
	optional HTTPS proxy. Broken config raises `ConfigSalinan` ("config-salinan").

	One `requests.Session`; `trust_env` off, so no environment proxy, CA bundle or netrc applies. Every call is
	streamed with redirects off and a size cap; a non-200 raises `GagalSumber` (or `KursorDitolak`)."""

	def __init__(self):
		url = konfig("bpt_salinan_url")
		if not isinstance(url, str) or not re.fullmatch(r"https://[^\s/?#@]+/?", url):
			raise ConfigSalinan()
		self._dasar = url.rstrip("/")
		try:
			with open(_file(konfig("bpt_salinan_token_file"), rahasia=True)) as f:
				token = f.read(TOKEN_MAKS + 1)
		except OSError:
			raise ConfigSalinan() from None
		if len(token) > TOKEN_MAKS:
			raise ConfigSalinan()
		token = token.strip()
		if not re.fullmatch(r"[^\s:]+:[^\s:]+", token):
			raise ConfigSalinan()
		sertifikat = _file(konfig("bpt_salinan_sertifikat"))
		kunci_privat = _file(konfig("bpt_salinan_kunci_privat"), rahasia=True)
		ca = _file(konfig("bpt_salinan_ca"))
		proxy = konfig("bpt_salinan_proxy")
		if proxy is not None and (not isinstance(proxy, str) or not re.fullmatch(r"https?://\S+", proxy)):
			raise ConfigSalinan()

		sesi = requests.Session()
		sesi.trust_env = False
		sesi.cert = (sertifikat, kunci_privat)
		sesi.verify = ca
		sesi.max_redirects = 0
		if proxy:
			sesi.proxies = {"https": proxy}
		sesi.headers.update(
			{"Authorization": f"token {token}", "Accept": "application/json", "Accept-Encoding": "identity"}
		)
		self._sesi = sesi

	def __repr__(self) -> str:
		return f"<Klien {self._dasar}>"  # never the session headers (the token)

	def _minta(
		self,
		metode: str,
		nama: str,
		params: dict | None = None,
		data: dict | None = None,
		files: dict | None = None,
	) -> dict:
		r = self._sesi.request(
			metode,
			self._dasar + METODE_SUMBER + nama,
			params=params,
			data=data,
			files=files,
			timeout=WAKTU_SAMBUNG_BACA,
			stream=True,
			allow_redirects=False,
		)
		try:
			if 300 <= r.status_code < 400:
				raise _galat(r.status_code, "")  # no body read: a redirect is never followed
			isi = _baca(r)
			if r.status_code != 200:
				raise _galat(r.status_code, isi[:4096].decode("utf-8", "replace"))
		finally:
			r.close()
		try:
			pesan = json.loads(isi)["message"]
		except ValueError, TypeError, KeyError:
			raise GagalSumber(200, "json") from None
		if not isinstance(pesan, dict):
			raise GagalSumber(200, "json")
		v = pesan.get("versi")
		if isinstance(v, bool) or v != sumber.VERSI:
			raise GagalSumber(200, "versi")
		return pesan

	def tarik(self, kursor: int, batas: int, tanda: str = "") -> dict:
		"""`tanda`: the fingerprint of the log row at `kursor` that the last applied page sent (`tanda_kursor`)."""
		return self._minta(
			"GET", "tarik", {"versi": sumber.VERSI, "kursor": kursor, "batas": batas, "tanda": tanda}
		)

	def ringkasan(self, dari: str, sampai: str) -> dict:
		return self._minta("GET", "ringkasan", {"versi": sumber.VERSI, "dari": dari, "sampai": sampai})

	def daftar(self, doctype: str, partisi: str) -> dict:
		return self._minta("GET", "daftar", {"versi": sumber.VERSI, "doctype": doctype, "partisi": partisi})

	def ambil(self, doctype: str, nama: list) -> list:
		pesan = self._minta(
			"GET", "ambil", {"versi": sumber.VERSI, "doctype": doctype, "nama": json.dumps(list(nama))}
		)
		if not isinstance(pesan.get("rekaman"), list):
			raise GagalSumber(200, "json")
		return pesan["rekaman"]

	def alokasi(self, baris: list) -> dict:
		return self._minta("POST", "alokasi", data={"versi": sumber.VERSI, "baris": json.dumps(baris)})

	def spk(self, baris: list, berkas: bytes | None = None, berkas_untuk: str | None = None) -> dict:
		"""`sumber.spk`, always multipart (requests sends it with a Content-Length, never chunked): `versi`,
		`baris`, and with `berkas` (the PDF, at most `spk.BERKAS_MAKS`, checked by the caller) its row's name."""
		bagian = {"versi": (None, str(sumber.VERSI)), "baris": (None, json.dumps(baris))}
		if berkas is not None:
			bagian["berkas_untuk"] = (None, berkas_untuk)
			bagian["berkas"] = (f"{berkas_untuk}.pdf", berkas, "application/pdf")
		return self._minta("POST", "spk", files=bagian)


def _kunci() -> str:
	"""This site's puller lock: one round per database at a time (Review Focus 5)."""
	return f"{KUNCI_PUTARAN}:{frappe.conf.db_name}"


def _jeda(n: int) -> int:
	"""Backoff after the n-th failure in a row: 60, 120, 240 ... at most 900 seconds, +-20 %."""
	dasar = min(JEDA_AWAL * 2 ** (min(n, 20) - 1), JEDA_MAKS)
	return round(dasar * random.uniform(1 - JITTER, 1 + JITTER))


def _nilai(field: str):
	return frappe.db.get_single_value(STATUS, field, cache=False)


def _jawaban_alokasi(j) -> bool:
	"""The shape of `sumber.alokasi`'s answer: counts as ints (never bools) and at most ALOKASI_TIDAK_ADA names."""
	return (
		all(type(j.get(k)) is int and j[k] >= 0 for k in ("diterima", "lewat"))
		and isinstance(j.get("tidak_ada"), list)
		and len(j["tidak_ada"]) <= sumber.ALOKASI_TIDAK_ADA
		and all(isinstance(n, str) for n in j["tidak_ada"])
	)


ALASAN_TIDAK_ADA = "alokasi-tidak-ada"  # the cloud lacks a pushed BPT: kept until a full push finds them all


def _potong_alokasi(kirim: list[dict]) -> list[list[dict]]:
	"""Calls of at most `sumber.ALOKASI_BARIS` rows and `sumber.ALOKASI_BYTE` bytes of JSON as `Klien.alokasi`
	encodes it (`json.dumps`, ASCII-escaped: a non-ASCII name costs up to 6 bytes a character)."""
	return _potong(kirim, sumber.ALOKASI_BARIS, sumber.ALOKASI_BYTE)


def _potong(kirim: list[dict], baris_maks: int, byte_maks: int) -> list[list[dict]]:
	potongan, kini, ukuran = [], [], 2  # "[" and "]"
	for b in kirim:
		n = len(json.dumps(b)) + 2  # the row and ", "
		if kini and (len(kini) >= baris_maks or ukuran + n > byte_maks):
			potongan.append(kini)
			kini, ukuran = [], 2
		kini.append(b)
		ukuran += n
	if kini:
		potongan.append(kini)
	return potongan


def dorong_alokasi(klien) -> dict:
	"""Push the copy's Alokasi Tabung figures to the cloud (§6.6), from the puller after a round that pulled in
	time. Only rows linked to a Plant Floor (a BPT with records): the registered BPTs' figures stay on the copy
	(ruling, Task 11 fix 1), and the cloud matches each row by that Plant Floor, never by the row's name (a
	renamed BPT's row keeps its old name, which may differ per side). Rows whose `modified` is after `Status
	Replikasi.alokasi_terkirim` (the newest `modified` the cloud accepted), or every such row once a day
	(`alokasi_penuh` is not today: a cloud restored from an old backup gets everything back, and so does a row
	whose save committed after a push read past its `modified`), oldest first, cut by `_potong_alokasi`. `>`
	rather than the spec's `>=`: `>=` would resend the newest row every minute, and the one case it adds (another
	save in the same microsecond, committed after the push) is a case of that late commit, which the daily full
	push covers anyway. Each row is exactly `{plant_floor, alokasi_harian, annealing, diubah}`; `diubah` is the
	row's `modified`.

	A row the cloud would refuse with a 417 for the whole call (a figure out of range written past the controller,
	a name `sumber.nama_sah` refuses, a `modified` past `sumber.batas_depan()` after the clock was set back, a
	second row of the same Plant Floor: the older one) is left out and counted `tidak_sah`, so it cannot fail every
	round. Plant Floors the cloud has no row for set alasan `alokasi-tidak-ada` (kept by the puller until a full
	push finds them all). Any failure raises: the puller records alasan `alokasi-gagal` and the next round sends
	the same rows again (the watermark moves only after every call succeeded). Commits the new watermark."""
	from bpt.alokasi import ALOKASI_MAKS, DT

	if mode() != "salinan":
		frappe.throw("Hanya untuk bpt_mode salinan.", frappe.ValidationError)
	hari = frappe.utils.getdate(frappe.utils.nowdate())
	terkirim = _nilai("alokasi_terkirim")
	penuh = _nilai("alokasi_penuh")
	semua = not terkirim or not penuh or frappe.utils.getdate(penuh) != hari
	syarat, nilai = ("", ()) if semua else (" and `modified` > %s", (frappe.utils.get_datetime(terkirim),))
	rows = frappe.db.sql(
		f"select `plant_floor`, `alokasi_harian`, `annealing`, `modified` from `tab{DT}` "
		f"where ifnull(`plant_floor`, '') != ''{syarat} order by `modified`, `name`",
		nilai,
	)
	depan = sumber.batas_depan()
	per_pf, tidak_sah = {}, 0
	for pf, n, an, diubah in rows:
		n, an = n or 0, an or 0
		if not (
			type(n) is int
			and 0 <= n <= ALOKASI_MAKS
			and an in (0, 1)
			and sumber.nama_sah(pf)
			and diubah
			and sumber.diubah_sah(str(diubah), depan)
		):
			tidak_sah += 1
			continue
		kunci = sumber._lipat(pf)
		if kunci in per_pf:
			tidak_sah += 1  # the older row of the same BPT; the cloud would refuse the duplicate
		per_pf[kunci] = {"plant_floor": pf, "alokasi_harian": n, "annealing": int(an), "diubah": str(diubah)}
	kirim = sorted(per_pf.values(), key=lambda b: (b["diubah"], b["plant_floor"]))
	hasil = frappe._dict(
		dikirim=len(kirim), diterima=0, lewat=0, tidak_ada=0, tidak_sah=tidak_sah, penuh=semua, panggil=0
	)
	for potong in _potong_alokasi(kirim):
		j = klien.alokasi(potong)
		if not _jawaban_alokasi(j):
			raise GagalSumber(200, "json")
		hasil.panggil += 1
		hasil.diterima += j["diterima"]
		hasil.lewat += j["lewat"]
		hasil.tidak_ada += len(j["tidak_ada"])
	baru = {}
	if kirim:
		# over the rows sent, never a refused one: a `modified` in the future (the clock jumped forward, then
		# back) would hold every later edit back until the next daily full push
		baru["alokasi_terkirim"] = frappe.utils.get_datetime(max(b["diubah"] for b in kirim))
	if semua:
		baru["alokasi_penuh"] = hari
	if hasil.tidak_ada:
		baru["alasan"] = ALASAN_TIDAK_ADA
	elif semua and _nilai("alasan") == ALASAN_TIDAK_ADA:
		baru["alasan"] = ""  # a full push found every BPT again
	if baru:
		tulis_status(baru)
		frappe.db.commit()
	if kirim or tidak_sah:
		replikasi.audit(hasil=ALASAN_TIDAK_ADA if hasil.tidak_ada else "ok", metode="dorong_alokasi", **hasil)
	return hasil


SPK_BERKAS_PUTARAN = 5  # most PDFs one round sends; the rest wait for the next round
_SPK_TANGGAL = ("tanggal", "berlaku_dari", "berlaku_sampai")


def _jawaban_spk(j, nama: list[str]) -> bool:
	"""The shape of `sumber.spk`'s answer: one code of `sumber.SPK_HASIL` for exactly the names sent."""
	h = j.get("hasil")
	return isinstance(h, dict) and set(h) == set(nama) and all(v in sumber.SPK_HASIL for v in h.values())


def _berkas_spk(nama: str, berkas: str | None, sidik: str) -> bytes | None:
	"""The PDF of SPK `nama` from its attached private File, read at most BERKAS_MAKS + 1 bytes, when it passes
	`spk.periksa_pdf` and hashes to `sidik`; else None (missing, changed on disk, or not a PDF)."""
	from bpt import spk

	try:
		f = frappe.get_all(
			"File",
			filters={"file_url": berkas, "attached_to_doctype": spk.DT, "attached_to_name": nama, "is_private": 1},
			pluck="name",
			limit=1,
		)
		if not berkas or not f:
			return None
		with open(frappe.get_doc("File", f[0]).get_full_path(), "rb") as h:
			isi = h.read(spk.BERKAS_MAKS + 1)
		return isi if spk.periksa_pdf(isi) == sidik else None
	except Exception:  # a local fault of one row: counted tidak_sah by the caller, never a failed round
		return None


def dorong_spk(klien, tenggat: float | None = None) -> dict:
	"""Push the copy's Surat Perintah Kerja to the cloud (spec 2026-11-15, Hybrid push), from the puller after
	`dorong_alokasi`. Rows with a Plant Floor whose `modified` is after `Status Replikasi.spk_terkirim`, or all of
	them once a day (`spk_penuh` not today), oldest first, as exactly `sumber.spk`'s row (`diubah` = `modified`),
	cut in calls of at most `sumber.SPK_BARIS` rows / `sumber.SPK_BYTE` bytes. Then each row the cloud answered
	`perlu_berkas` goes again alone with its PDF (`_berkas_spk`; a missing or changed file is counted `tidak_sah`
	and skipped), at most SPK_BERKAS_PUTARAN files a round. No call starts after `tenggat` (time.monotonic()), so the
	round stays inside the job timeout.

	The watermark moves only over a prefix of fully done rows in `modified` order (answered anything but
	`perlu_berkas`, or sent with their file, or skipped as `tidak_sah`; a row the cloud answers `tolak`, another file
	there, is counted `tidak_sah`, audited and done too, the daily full push sends it again), and stays below the first row still
	waiting, so that row and every later one go again next round. A row the cloud's own checks would refuse
	(`sumber.baris_spk_sah`) is counted `tidak_sah` and left out, so it cannot fail every round. Any failure of a
	call raises (the puller records alasan `spk-gagal`); the watermark is not moved. Commits the new watermark."""
	from bpt import spk

	if mode() != "salinan":
		frappe.throw("Hanya untuk bpt_mode salinan.", frappe.ValidationError)
	hari = frappe.utils.getdate(frappe.utils.nowdate())
	terkirim = _nilai("spk_terkirim")
	penuh = _nilai("spk_penuh")
	semua = not terkirim or not penuh or frappe.utils.getdate(penuh) != hari
	syarat, nilai = ("", ()) if semua else (" and `modified` > %s", (frappe.utils.get_datetime(terkirim),))
	kolom = ", ".join(f"`{k}`" for k in ("name", "plant_floor", "sidik", "modified", "berkas", *spk.KIRIM))
	rows = frappe.db.sql(
		f"select {kolom} from `tab{spk.DT}` where ifnull(`plant_floor`, '') != ''{syarat} "
		"order by `modified`, `name`",
		nilai,
		as_dict=True,
	)
	depan = sumber.batas_depan()
	hasil = frappe._dict(
		dikirim=0, panggil=0, berkas=0, tidak_sah=0, penuh=semua, **{k: 0 for k in sumber.SPK_HASIL}
	)
	urutan, kirim, berkas_dari, selesai = [], [], {}, set()
	for r in rows:
		urutan.append((r.modified, r.name))
		b = {"name": r.name, "plant_floor": r.plant_floor, "sidik": r.sidik, "diubah": str(r.modified)}
		for k in spk.KIRIM:
			v = r[k]
			if k in _SPK_TANGGAL:
				v = None if v is None else str(v)
			elif k == "dibatalkan":
				v = int(v or 0)
			elif v is None:
				v = ""
			b[k] = v
		if sumber.baris_spk_sah(b, depan) is None:
			hasil.tidak_sah += 1
			selesai.add(r.name)
			continue
		kirim.append(b)
		berkas_dari[r.name] = r.berkas

	def waktu_habis() -> bool:
		return tenggat is not None and time.monotonic() >= tenggat

	def jawaban(n: str, v: str) -> None:
		"""Count one row's answer; `tolak` (the cloud holds that SPK with another file) is also `tidak_sah` and
		audited, and done like any answer but `perlu_berkas`: one refused row never holds the watermark back."""
		hasil[v] += 1
		if v == "tolak":
			hasil.tidak_sah += 1
			replikasi.audit(hasil="tolak", metode="dorong_spk", spk=n, sebab="sidik")
		if v != "perlu_berkas":
			selesai.add(n)

	jawab = {}
	for potong in _potong(kirim, sumber.SPK_BARIS, sumber.SPK_BYTE):
		if waktu_habis():
			break
		j = klien.spk(potong)
		if not _jawaban_spk(j, [b["name"] for b in potong]):
			raise GagalSumber(200, "json")
		hasil.panggil += 1
		hasil.dikirim += len(potong)
		jawab.update(j["hasil"])
	for n, v in jawab.items():
		jawaban(n, v)
	for b in kirim:
		n = b["name"]
		if jawab.get(n) != "perlu_berkas":
			continue
		if hasil.berkas >= SPK_BERKAS_PUTARAN or waktu_habis():
			break
		isi = _berkas_spk(n, berkas_dari[n], b["sidik"])
		if isi is None:
			hasil.tidak_sah += 1
			selesai.add(n)
			continue
		j = klien.spk([b], berkas=isi, berkas_untuk=n)
		if not _jawaban_spk(j, [n]):
			raise GagalSumber(200, "json")
		hasil.panggil += 1
		hasil.berkas += 1
		if j["hasil"][n] != "perlu_berkas":
			jawaban(n, j["hasil"][n])

	# the first row still waiting holds the watermark below its own `modified` (equal stamps included)
	blok = next((m for m, n in urutan if n not in selesai), None)
	selesai_awal = [m for m, _n in urutan if blok is None or m < blok]
	baru = {}
	if selesai_awal:
		baru["spk_terkirim"] = max(selesai_awal)
	elif semua and urutan:
		baru["spk_terkirim"] = None  # the oldest row waits: from the start again
	if semua:
		baru["spk_penuh"] = hari
	if baru:
		tulis_status(baru)
		frappe.db.commit()
	if urutan:
		replikasi.audit(hasil="ok", metode="dorong_spk", **hasil)
	return hasil


def putaran(klien: "Klien | None" = None) -> str:
	"""One scheduled round (§6.3): in mode salinan only, never two at once (GET_LOCK, does not wait), not while
	stopped (`Berhenti`, until `lanjutkan`) or backing off. Pulls pages from the stored cursor and applies each in
	its own transaction (`terapkan`, commit, `setelah_commit`, commit), until the cloud has no more, after
	HALAMAN_MAKS_PUTARAN pages, or once DETIK_PUTARAN seconds passed; then pushes Alokasi. Returns a code:
	ok, bukan-salinan, sibuk, berhenti, jeda, ditolak (now Berhenti), gagal (now Gagal, backing off).

	It commits whatever the caller has pending (right after taking the lock, for a fresh snapshot, and per page):
	never call it inside a transaction you expect to roll back."""
	return _putaran(klien, HALAMAN, DETIK_PUTARAN, HALAMAN_MAKS_PUTARAN, abaikan_jeda=False)


def putaran_terjadwal() -> str:
	"""The cron entry (every minute): `putaran` that never raises. An error the round could not record itself is
	recorded here as Gagal `galat`; the audit line names the exception class only."""
	try:
		return _putaran(None, HALAMAN, DETIK_PUTARAN, HALAMAN_MAKS_PUTARAN, abaikan_jeda=False)
	except Exception as e:
		try:
			frappe.db.rollback()
			replikasi.audit(hasil="galat", sebab=type(e).__name__)
			if mode() == "salinan":
				_catat_gagal("galat")
		except Exception:
			pass
		return "galat"


def _wajib_admin() -> None:
	if mode() != "salinan":
		frappe.throw("Hanya untuk bpt_mode salinan.", frappe.ValidationError)
	if "System Manager" not in frappe.get_roles():
		frappe.throw("Hanya untuk System Manager.", frappe.PermissionError)


def lanjutkan() -> str:
	"""Bench only (System Manager): clear a stop or a backoff after the cause is fixed; the next round pulls."""
	_wajib_admin()
	tulis_status({"tahap": "Normal", "alasan": "", "jalan_lagi": None, "gagal_berturut": 0, "jeda_detik": 0})
	frappe.db.commit()
	replikasi.audit(hasil="lanjutkan", user=frappe.session.user)
	return "Normal"


def setel_kursor(kursor: int, tanda: str = "", commit: bool = True) -> dict:
	"""Bench only, our team (System Manager, mode salinan, audited): set the copy's cursor for a documented recovery
	(runbook in .claude/rules/replikasi.md): 417 "Kursor terlalu lama", or a cloud restored from a backup
	("Kursor di depan sumber"). `kursor` and `tanda` come from the cloud's `log.tanda_kursor` (taken before its
	`isi_awal`); cursor 0 has no fingerprint. Clears the stop, the backoff and any archive approval; the next round
	pulls from there. Refused while a round runs (the puller's lock). Commits unless `commit` is False (only the
	checks)."""
	_wajib_admin()
	if isinstance(kursor, bool) or not isinstance(kursor, int) or kursor < 0:
		frappe.throw("kursor harus bilangan bulat >= 0.", frappe.ValidationError)
	if (
		not isinstance(tanda, str)
		or (kursor == 0) != (tanda == "")
		or (tanda and not periksa._TANDA.fullmatch(tanda))
	):
		frappe.throw(
			"tanda harus dari log.tanda_kursor di cloud (kosong hanya untuk kursor 0).",
			frappe.ValidationError,
		)
	kunci = _kunci()
	if frappe.db.sql("select get_lock(%s, 0)", kunci)[0][0] != 1:
		frappe.throw("Penarik sedang jalan; coba lagi sebentar.", frappe.ValidationError)
	try:
		lama = int(_nilai("kursor") or 0)
		tulis_status(
			{
				"kursor": kursor,
				"tanda_kursor": tanda,
				"izin_arsip": "",
				"tahap": "Normal",
				"alasan": "",
				"jalan_lagi": None,
				"gagal_berturut": 0,
				"jeda_detik": 0,
			}
		)
		if commit:
			frappe.db.commit()
	finally:
		frappe.db.sql("select release_lock(%s)", kunci)
	replikasi.audit(hasil="setel_kursor", lama=lama, kursor=kursor, user=frappe.session.user)
	return {"kursor": kursor, "tanda": tanda, "lama": lama}


def muat_awal(batas: int = 1000) -> str:
	"""Bench only, our team (§6.5): the initial load from the cloud's `isi_awal`, through the same `tarik` with
	bigger pages and no time or page limit, until the cloud has no more. One commit per page (Frappe's write
	guard), so Ctrl-C loses at most the page in flight and a rerun continues from the stored cursor. A backoff does
	not hold it back; a stop does (`lanjutkan` first)."""
	_wajib_admin()
	if isinstance(batas, bool) or not isinstance(batas, int) or not 1 <= batas <= sumber.BATAS_HALAMAN:
		frappe.throw(f"batas harus bilangan bulat 1 sampai {sumber.BATAS_HALAMAN}.", frappe.ValidationError)
	return _putaran(None, batas, None, None, abaikan_jeda=True)


def _putaran(klien, batas: int, detik, halaman_maks, abaikan_jeda: bool) -> str:
	if mode() != "salinan":
		return "bukan-salinan"
	kunci = _kunci()
	if frappe.db.sql("select get_lock(%s, 0)", kunci)[0][0] != 1:
		# at most one line a minute: a long muat_awal makes every cron round busy
		replikasi.audit_terbatas("sibuk", "putaran", hasil="sibuk", metode="putaran")
		return "sibuk"
	try:
		# a fresh snapshot after the lock: a round that just finished committed a cursor this transaction may not see
		frappe.db.commit()
		return _jalan(klien, batas, detik, halaman_maks, abaikan_jeda)
	finally:
		frappe.db.sql("select release_lock(%s)", kunci)


def _jalan(klien, batas: int, detik, halaman_maks, abaikan_jeda: bool) -> str:
	if _nilai("tahap") == "Berhenti":
		return "berhenti"
	lagi = _nilai("jalan_lagi")
	if not abaikan_jeda and lagi and frappe.utils.now_datetime() < frappe.utils.get_datetime(lagi):
		return "jeda"
	mulai = time.monotonic()
	jumlah = frappe._dict(halaman=0, rekaman=0)

	def info():
		return {
			"halaman": jumlah.halaman,
			"rekaman": jumlah.rekaman,
			"ms": round((time.monotonic() - mulai) * 1000),
		}

	try:
		if klien is None:
			klien = Klien()
		while True:
			kursor = int(_nilai("kursor") or 0)
			h = klien.tarik(kursor, batas, _nilai("tanda_kursor") or "")
			hasil = terapkan(h, kursor)
			n = sum(len(v) for v in hasil.rekaman.values())
			tulis_status({"rekaman_total": int(_nilai("rekaman_total") or 0) + n})
			frappe.db.commit()
			jumlah.halaman += 1
			jumlah.rekaman += n
			setelah_commit(hasil)
			frappe.db.commit()  # utils.publish is sent after a commit
			if not h["ada_lagi"]:
				break
			if halaman_maks is not None and jumlah.halaman >= halaman_maks:
				break
			if detik is not None and time.monotonic() - mulai >= detik:
				break
	except KursorDitolak as e:
		return _berhenti(e.kode, info())
	except periksa.HalamanDitolak as e:
		return _berhenti(e.alasan, info(), getattr(e, "ditahan", None), getattr(e, "dasar", None))
	except GagalSumber as e:
		return _gagal(f"sumber:{e.status} {e.kode}", info())
	except requests.RequestException:
		return _gagal("jaringan", info())
	except ConfigSalinan:
		return _gagal("config-salinan", info())
	except Exception as e:
		return _gagal("galat", {**info(), "sebab": type(e).__name__})

	tulis_status(
		{
			"tahap": "Normal",
			# a missing BPT on the cloud stays visible until a full Alokasi push finds it (dorong_alokasi)
			"alasan": ALASAN_TIDAK_ADA if _nilai("alasan") == ALASAN_TIDAK_ADA else "",
			"gagal_berturut": 0,
			"jeda_detik": 0,
			"jalan_lagi": None,
			"sukses_terakhir": frappe.utils.now(),
		}
	)
	frappe.db.commit()
	replikasi.audit(hasil="ok", metode="putaran", **info())
	if detik is not None and time.monotonic() - mulai >= detik:
		return "ok"  # no time left for another request inside the job timeout; Alokasi goes next round
	try:
		dorong_alokasi(klien)
	except Exception as e:
		# the pull is committed; Alokasi is tried again next round
		frappe.db.rollback()
		tulis_status({"alasan": "alokasi-gagal"})
		frappe.db.commit()
		replikasi.audit(hasil="alokasi-gagal", sebab=type(e).__name__)
	if detik is not None and time.monotonic() - mulai >= detik:
		return "ok"  # the SPK push goes next round
	try:
		# no SPK call starts after DETIK_PUTARAN: the job-timeout arithmetic above (WAKTU_PERMINTAAN) still holds
		dorong_spk(klien, None if detik is None else mulai + detik)
	except Exception as e:
		# the pull is committed; the SPKs are tried again next round
		frappe.db.rollback()
		tulis_status({"alasan": "spk-gagal"})
		frappe.db.commit()
		replikasi.audit(hasil="spk-gagal", sebab=type(e).__name__)
	return "ok"


def _berhenti(alasan: str, info: dict, ditahan: dict | None = None, dasar: dict | None = None) -> str:
	"""A refused page or cursor: undo the page in flight, stop until `lanjutkan` (or `arsip.setujui` for the brake),
	alarm. `ditahan`: the page the archive brake held (`{kursor, sidik}`), kept for `arsip.setujui`.
	`dasar`: the day's archive base taken before the held page wrote anything, kept in `arsip_harian`."""
	frappe.db.rollback()
	alasan = alasan_aman(alasan)
	status = {
		"tahap": "Berhenti",
		"alasan": alasan,
		"gagal_terakhir": frappe.utils.now(),
		"arsip_ditahan": json.dumps(ditahan, separators=(",", ":")) if ditahan else "",
	}
	if dasar:
		status["arsip_harian"] = arsip.harian_baru({}, None, dasar)
	tulis_status(status)
	frappe.db.commit()
	replikasi.audit(hasil="berhenti", metode="putaran", alasan=alasan, **info)
	return "ditolak"


def _catat_gagal(alasan: str) -> int:
	"""Tahap Gagal with the next backoff, in a fresh transaction, committed. Returns the backoff in seconds."""
	n = int(_nilai("gagal_berturut") or 0) + 1
	jeda = _jeda(n)
	tulis_status(
		{
			"tahap": "Gagal",
			"alasan": alasan,
			"gagal_terakhir": frappe.utils.now(),
			"gagal_berturut": n,
			"jeda_detik": jeda,
			"jalan_lagi": frappe.utils.add_to_date(frappe.utils.now_datetime(), seconds=jeda),
		}
	)
	frappe.db.commit()
	return jeda


def _gagal(alasan: str, info: dict) -> str:
	"""The cloud or the network failed (or a bug): undo the page in flight, back off, try again later."""
	frappe.db.rollback()
	alasan = alasan_aman(alasan)
	jeda = _catat_gagal(alasan)
	replikasi.audit(hasil="gagal", metode="putaran", alasan=alasan, jeda=jeda, **info)
	return "gagal"


# --- self-check ---------------------------------------------------------------------------------------------------

_WT_A, _WT_B, _WT_C = "Cek Salinan A", "Cek Salinan B", "Cek Salinan C"
_WT_E, _WT_F = "Cek Salinan E", "Cek Salinan F"
_PF, _WS = "Cek Salinan PF", "Cek Salinan WS"
_X, _Y, _T, _Z, _W = "RTB-9900001", "RTB-9900002", "RTB-9900003", "RTB-9900004", "RTB-9900005"
_MOR3 = "mor3@contoh.test"
_SPBE, _KUNJUNGAN = "CEK-SPBE-SAL", "0b5c1f0e-5a1a-4c1e-9a11-000000000001"
_SPBE2 = "CEK-SPBE-SAL2"
_DIHITUNG = (
	"Workstation Type",
	"Plant Floor",
	"Workstation",
	"Tabung LPG",
	"Retest Tabung",
	"Jejak Proses Tabung",
	"Arsip Replikasi",
	"User Permission",
	"Alokasi Tabung",
	"Comment",
	"Log Replikasi",
)


def _json(x):
	return json.loads(frappe.as_json(x))


def _hitung() -> tuple:
	singles = frappe.db.sql("select count(*) from `tabSingles` where `doctype` = %s", (STATUS,))[0][0]
	return (*(frappe.db.count(dt) for dt in _DIHITUNG), singles)


def _check_terapkan():
	"""`bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan` (needs seed_demo). Rolled back:
	nothing here commits (setelah_commit runs without a commit before it), and the end asserts every touched
	table's row count is what it was."""
	from bpt.replikasi import konfig_uji

	awal = _hitung()
	try:
		with konfig_uji(bpt_mode="salinan"):
			_cek_terapkan()
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.cache.hdel("user_permissions", _MOR3)
		for dt, n in (
			("Workstation Type", _WT_A),
			("Workstation Type", _WT_B),
			("Workstation Type", _WT_E),
			("Workstation Type", _WT_F),
			("Plant Floor", _PF),
			("Workstation", _WS),
			*(("Retest Tabung", r) for r in (_X, _Y, _T, _Z, _W)),
		):
			frappe.clear_document_cache(dt, n)
	akhir = _hitung()
	assert akhir == awal, f"the check left rows behind: {awal} -> {akhir}"
	print("ok")


def _cek_terapkan():
	from bpt import peran
	from bpt.replikasi import konfig_uji, log

	src = frappe.db.get_value("Retest Tabung", {"status": "Lulus"}, "name", order_by="name")
	ws_src = frappe.db.get_value("Workstation", {"plant_floor": ("is", "set")}, "name", order_by="name")
	assert src and ws_src, "run bpt.setup.seed_demo first"
	assert frappe.db.exists("User", _MOR3) and peran.PERTAMINA_MOR in frappe.get_roles(_MOR3), (
		f"demo user {_MOR3} (Pertamina MOR, MOR 3) missing: run seed_demo"
	)
	for dt, n in (
		("Workstation Type", _WT_A),
		("Workstation Type", _WT_B),
		("Workstation Type", _WT_E),
		("Workstation Type", _WT_F),
		("Plant Floor", _PF),
		("Workstation", _WS),
		*(("Retest Tabung", r) for r in (_X, _Y, _T, _Z, _W)),
	):
		assert not frappe.db.exists(dt, n), f"{dt} {n} exists; remove it first"

	contoh = _json(skema.baca("Retest Tabung", [src]))[0]
	tabung = contoh["tabung"]
	jumlah = frappe.db.get_value("Tabung LPG", tabung, "jumlah_retest")
	WAKTU = "2026-10-27 09:15:00.123456"

	# 0. a record created and renamed between two pulls: the real page builder sends the rename (E -> F) and the
	# record as F; a copy that never had E skips the rename and writes F
	# it numbers pending log rows, so it runs only where no other row waits for a number (a real source's rows
	# would get numbers inside this rolled-back transaction, harmless but not this check's business)
	assert not frappe.db.count("Log Replikasi", {"urutan": ("is", "not set")}), (
		"Log Replikasi has unnumbered rows: run this check on a copy or a standalone site"
	)
	with konfig_uji(bpt_mode="sumber"):
		k_log = log.urutan_terakhir()
		frappe.get_doc(
			{"doctype": "Workstation Type", "workstation_type": _WT_E, "description": "dibuat"}
		).insert(ignore_permissions=True)
		frappe.rename_doc(
			"Workstation Type", _WT_E, _WT_F, force=True, show_alert=False, rebuild_search=False
		)
		log._beri_urutan()
		h0 = _json({"versi": sumber.VERSI, "id": "cek", "waktu_server": WAKTU} | sumber.halaman(k_log, 1000))
	assert h0["ganti_nama"] == [
		{"doctype": "Workstation Type", "lama": _WT_E, "baru": _WT_F, "gabung": False}
	], h0["ganti_nama"]
	assert [r["name"] for r in h0["rekaman"]["Workstation Type"]] == [_WT_F]
	lama_flag = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True  # the fixture's own removal, not Desk (replikasi/kunci.py)
	try:
		frappe.delete_doc(
			"Workstation Type", _WT_F, ignore_permissions=True, force=True
		)  # the copy never had E/F
	finally:
		frappe.flags.bpt_replikasi = lama_flag
	assert not frappe.db.exists("Workstation Type", _WT_E) and not frappe.db.exists("Workstation Type", _WT_F)
	tulis_status({"kursor": k_log})
	hasil = terapkan(h0, k_log)
	assert hasil.ganti_nama == [] and hasil.rekaman == {"Workstation Type": [_WT_F]}, hasil
	assert frappe.db.get_value("Workstation Type", _WT_F, "description") == "dibuat"
	assert not frappe.db.exists("Workstation Type", _WT_E)
	k0 = int(frappe.db.get_single_value(STATUS, "kursor"))
	assert k0 == h0["urutan_terakhir"]

	# the status keeps codes only and is readable by System Manager only
	for masuk, simpanan in (
		("link:Retest Tabung.tabung", "link:Retest Tabung.tabung"),
		("link:Retest Tabung.kode_stempel", "link:Retest Tabung.kode_stempel"),
		("ganti nama: <b>", ALASAN_LAIN),
		("Traceback (most recent call last): <b>x</b>", ALASAN_LAIN),
		("x" * 200, ALASAN_LAIN),
		(12, ALASAN_LAIN),
	):
		tulis_status({"alasan": masuk})
		assert frappe.db.get_single_value(STATUS, "alasan") == simpanan, f"alasan {masuk!r:.40} stored as is"
	from frappe.client import get_single_value as baca_tunggal

	for user in ("pertamina@contoh.test", _MOR3):
		assert not frappe.has_permission(STATUS, "read", user=user), f"{user} reads {STATUS}"
		frappe.set_user(user)
		try:
			baca_tunggal(STATUS, "kursor")
		except frappe.PermissionError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"{user} read {STATUS}.kursor through frappe.client")
		finally:
			frappe.set_user("Administrator")
	DIUBAH = "2026-01-02 03:04:05.123456"

	def halaman(kursor, rekaman=None, hapus=(), ganti=()):
		return _json(
			{
				"versi": sumber.VERSI,
				"id": "cek",
				"waktu_server": WAKTU,
				"rekaman": rekaman or {},
				"hapus": list(hapus),
				"ganti_nama": [{**g, "gabung": False} for g in ganti],
				"urutan_terakhir": kursor + 10,
				"ada_lagi": False,
			}
		)

	def retest(nama, stempel, anak_dari=None, **ubah):
		anak = anak_dari or nama
		r = {**contoh, "name": nama, "plant_floor": _PF, "kode_stempel": stempel, "modified": DIUBAH, **ubah}
		r["jejak_proses"] = [{**a, "name": f"{anak}-{a['idx']:02d}"} for a in contoh["jejak_proses"][:3]]
		return r

	def wt(nama, keterangan):
		return {"name": nama, "workstation_type": nama, "description": keterangan, "modified": DIUBAH}

	pf_src = _json(skema.baca("Plant Floor", [frappe.db.get_value("Workstation", ws_src, "plant_floor")]))[0]
	pf = {**pf_src, "name": _PF, "floor_name": _PF, "bpt_kode": "CSP", "bpt_mor": "MOR 1", "modified": DIUBAH}
	ws = {
		**_json(skema.baca("Workstation", [ws_src]))[0],
		"name": _WS,
		"workstation_name": _WS,
		"workstation_type": _WT_A,
		"plant_floor": _PF,
		"modified": DIUBAH,
	}

	def tolak(kasus, h, kursor, alasan, tanpa_tulis=False):
		"""`tanpa_tulis`: refused before any write, so the counts match even before the rollback."""
		frappe.db.savepoint("cek_salinan")
		sebelum = (_hitung(), frappe.db.get_single_value(STATUS, "kursor"))
		try:
			terapkan(h, kursor)
		except periksa.HalamanDitolak as e:
			assert e.alasan == alasan, f"{kasus}: alasan {e.alasan!r}, expected {alasan!r}"
			if tanpa_tulis:
				assert (_hitung(), frappe.db.get_single_value(STATUS, "kursor")) == sebelum, (
					f"{kasus}: wrote before refusing"
				)
		else:
			raise AssertionError(f"{kasus}: the page was applied")
		finally:
			frappe.db.rollback(save_point="cek_salinan")
			frappe.clear_messages()
		assert (_hitung(), frappe.db.get_single_value(STATUS, "kursor")) == sebelum, f"{kasus}: rows changed"

	# 1. new records: stored as sent, no controller ran, the cursor moved in the same transaction
	k = k0
	rekaman = {
		"Workstation Type": [wt(_WT_A, "lama")],
		"Plant Floor": [pf],
		"Workstation": [ws],
		"Retest Tabung": [retest(_X, "X"), retest(_Y, "Y"), retest(_Z, "Z")],
	}
	hasil = terapkan(halaman(k, rekaman), k)
	assert hasil.rekaman["Retest Tabung"] == [_X, _Y, _Z] and hasil.struktur and _PF in hasil.plant_floor
	for dt, daftar in rekaman.items():
		for r in daftar:
			ada = _json(skema.baca(dt, [r["name"]]))[0]
			assert {x: ada[x] for x in r} == r, f"{dt} {r['name']} differs from the page"
			assert frappe.db.get_value(dt, r["name"], "owner") == PENGGUNA, f"{dt}: owner must be {PENGGUNA}"
	assert frappe.db.get_value("Retest Tabung", _X, "modified").isoformat(" ") == DIUBAH
	assert frappe.db.get_value("Tabung LPG", tabung, "jumlah_retest") == jumlah, "after_insert ran"
	assert int(frappe.db.get_single_value(STATUS, "kursor")) == k + 10, "the cursor did not move"
	assert str(frappe.db.get_single_value(STATUS, "data_per")) == WAKTU, "data_per is not waktu_server"
	setelah_commit(hasil)
	assert not peran.boleh("Plant Floor", "read", doc=_PF, user=_MOR3), "a MOR 3 user reads a MOR 1 BPT"

	# 1b. SPBE data (Phase 4 Task 3): a page holding one visit of a fresh SPBE names that SPBE for publish_spbe
	k += 10
	assert not frappe.db.exists("SPBE", _SPBE), f"SPBE {_SPBE} exists; remove it first"
	lama_flag = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True  # the fixture's own rows, not Desk (replikasi/kunci.py)
	try:
		frappe.get_doc({"doctype": "SPBE", "kode": _SPBE, "nama_spbe": "SPBE Cek Salinan", "mor": "MOR 1"}).insert(
			ignore_permissions=True
		)
		frappe.db.savepoint("cek_spbe")
		frappe.get_doc(
			{"doctype": "Kunjungan SPBE", "name": _KUNJUNGAN, "spbe": _SPBE, "flow": "RECEIVING", "state": "IN_SITE",
			"plate": "B 1 CEK", "company_name": "PT A & B", "modified": DIUBAH}
		).insert(ignore_permissions=True)
		kunjungan = _json(skema.baca("Kunjungan SPBE", [_KUNJUNGAN]))
		frappe.db.rollback(save_point="cek_spbe")  # the copy holds the SPBE only; the visit comes with the page
	finally:
		frappe.flags.bpt_replikasi = lama_flag
	hasil = terapkan(halaman(k, {"Kunjungan SPBE": kunjungan}), k)
	assert hasil.spbe == {_SPBE}, f"terapkan's spbe is {hasil.spbe}, want {{{_SPBE!r}}}"
	assert frappe.db.get_value("Kunjungan SPBE", _KUNJUNGAN, "company_name") == "PT A & B"
	from bpt import utils

	terbit, asli = [], utils.publish_spbe
	utils.publish_spbe = terbit.append
	try:
		setelah_commit(hasil)
	finally:
		utils.publish_spbe = asli
	assert terbit == [_SPBE], f"setelah_commit published {terbit}"

	# 1c. the visit moves to another SPBE, then is archived (follow-ups Task 3): the old SPBE's page refetches too
	k += 10
	frappe.flags.bpt_replikasi = True
	try:
		frappe.get_doc({"doctype": "SPBE", "kode": _SPBE2, "nama_spbe": "SPBE Cek Dua", "mor": "MOR 1"}).insert(
			ignore_permissions=True
		)
	finally:
		frappe.flags.bpt_replikasi = lama_flag
	pindah = [{**kunjungan[0], "spbe": _SPBE2}]
	hasil = terapkan(halaman(k, {"Kunjungan SPBE": pindah}), k)
	assert hasil.spbe == {_SPBE, _SPBE2}, f"a moved visit published {hasil.spbe}, want both SPBEs"
	assert frappe.db.get_value("Kunjungan SPBE", _KUNJUNGAN, "spbe") == _SPBE2
	k += 10
	hasil = terapkan(halaman(k, hapus=[{"doctype": "Kunjungan SPBE", "nama": _KUNJUNGAN}]), k)
	assert hasil.spbe == {_SPBE2}, f"an archived visit published {hasil.spbe}, want {{{_SPBE2!r}}}"
	assert not frappe.db.exists("Kunjungan SPBE", _KUNJUNGAN), "the visit was not archived"

	# 2. rename A -> B plus a new A in one page (Review Focus 3); two retests swap names through T; a deleted
	# retest's child name is reused by a new one
	k += 10
	h = halaman(
		k,
		{
			"Workstation Type": [wt(_WT_A, "baru"), wt(_WT_B, "lama")],
			"Retest Tabung": [
				retest(_X, "Y", anak_dari=_Y),
				retest(_Y, "X", anak_dari=_X),
				retest(_W, "W", jejak_proses=[]),
			],
		},
		hapus=[{"doctype": "Retest Tabung", "nama": _Z}],
		ganti=[
			{"doctype": "Workstation Type", "lama": _WT_A, "baru": _WT_B},
			{"doctype": "Retest Tabung", "lama": _X, "baru": _T},
			{"doctype": "Retest Tabung", "lama": _Y, "baru": _X},
			{"doctype": "Retest Tabung", "lama": _T, "baru": _Y},
		],
	)
	h["rekaman"]["Retest Tabung"][2]["jejak_proses"] = [
		{**contoh["jejak_proses"][0], "name": f"{_Z}-01"}
	]  # Z's child name, free once Z is archived
	hasil = terapkan(h, k)
	assert len(hasil.ganti_nama) == 4 and hasil.hapus == [{"doctype": "Retest Tabung", "nama": _Z}]
	assert not hasil.struktur, "no Plant Floor or Workstation changed"
	assert frappe.db.get_value("Workstation Type", _WT_A, "description") == "baru"
	assert frappe.db.get_value("Workstation Type", _WT_B, "description") == "lama", "B lost the old content"
	assert frappe.db.get_value("Workstation", _WS, "workstation_type") == _WT_B, (
		"the rename did not move links"
	)
	assert frappe.db.get_value("Retest Tabung", _X, "kode_stempel") == "Y"
	assert frappe.db.get_value("Retest Tabung", _Y, "kode_stempel") == "X"
	assert not frappe.db.exists("Retest Tabung", _T)
	anak = lambda p: sorted(frappe.get_all("Jejak Proses Tabung", {"parent": p}, pluck="name"))  # noqa: E731
	assert anak(_X) == [f"{_Y}-0{i}" for i in (1, 2, 3)] and anak(_Y) == [f"{_X}-0{i}" for i in (1, 2, 3)]
	assert not frappe.db.exists("Retest Tabung", _Z) and anak(_W) == [f"{_Z}-01"]
	assert frappe.db.exists("Arsip Replikasi", {"ref_doctype": "Retest Tabung", "nama": _Z}), "Z not archived"
	assert int(frappe.db.get_single_value(STATUS, "kursor")) == k + 10

	# 3. a rename onto a name the copy holds (final review I1): the holder is archived, never lost, then the rename
	# goes on and the page's rekaman brings the current state. (a) the cloud deleted B, then renamed A -> B,
	# between two pulls: the page has no hapus B (B exists on the cloud); the cursor moves, nothing stops
	k += 10
	frappe.db.savepoint("cek_tabrak")
	h = halaman(
		k,
		{"Workstation Type": [wt(_WT_B, "dari A")]},
		ganti=[{"doctype": "Workstation Type", "lama": _WT_A, "baru": _WT_B}],
	)
	h["tanda"] = "42:2026-10-27 09:15:00.123456"
	hasil = terapkan(h, k)
	assert hasil.ganti_nama == [{"doctype": "Workstation Type", "lama": _WT_A, "baru": _WT_B}], hasil
	assert hasil.hapus == [{"doctype": "Workstation Type", "nama": _WT_B}], hasil
	assert not frappe.db.exists("Workstation Type", _WT_A)
	assert frappe.db.get_value("Workstation Type", _WT_B, "description") == "dari A"
	isi = frappe.db.get_value("Arsip Replikasi", {"ref_doctype": "Workstation Type", "nama": _WT_B}, "isi")
	assert isi and json.loads(isi)["baris"]["description"] == "lama", "the old B was not archived whole"
	assert int(frappe.db.get_single_value(STATUS, "kursor")) == k + 10
	# the page's fingerprint is kept beside the cursor: the next tarik echoes it (restore check, §6.2)
	assert frappe.db.get_single_value(STATUS, "tanda_kursor") == "42:2026-10-27 09:15:00.123456"
	frappe.db.rollback(save_point="cek_tabrak")

	# (b) cocok inserted the renamed record from the cloud (tulis_rekaman, its write path) before the rename X -> T
	# arrived; X still holds the old name here
	frappe.db.savepoint("cek_tabrak")
	tulis_rekaman(
		periksa.halaman(halaman(k, {"Retest Tabung": [retest(_T, "XT")]}), k, sumber.VERSI)["rekaman"],
		frappe._dict(rekaman={}, plant_floor=set(), struktur=False),
	)
	assert frappe.db.exists("Retest Tabung", _X) and frappe.db.exists("Retest Tabung", _T)
	hasil = terapkan(
		halaman(
			k,
			{"Retest Tabung": [retest(_T, "XT")]},
			ganti=[{"doctype": "Retest Tabung", "lama": _X, "baru": _T}],
		),
		k,
	)
	assert hasil.hapus == [{"doctype": "Retest Tabung", "nama": _T}] and len(hasil.ganti_nama) == 1, hasil
	assert not frappe.db.exists("Retest Tabung", _X)
	assert frappe.db.get_value("Retest Tabung", _T, "kode_stempel") == "XT"
	assert anak(_T) == [f"{_T}-0{i}" for i in (1, 2, 3)], anak(_T)
	assert frappe.db.exists("Arsip Replikasi", {"ref_doctype": "Retest Tabung", "nama": _T})
	frappe.db.rollback(save_point="cek_tabrak")

	# a rename collision is an archive: the brake counts it (the floor off, so one row of few is over 5 %)
	lantai = arsip.BATAS_LANTAI
	arsip.BATAS_LANTAI = 0
	try:
		assert arsip.lewat_batas("Workstation Type", 1), "Workstation Type has too many rows for this case"
		tolak(
			"rename onto a taken name over the brake",
			halaman(k, ganti=[{"doctype": "Workstation Type", "lama": _WT_A, "baru": _WT_B}]),
			k,
			"batas-arsip:Workstation Type",
		)
		# the brake counts what will really be archived: rename A -> G then hapus G in one page
		tolak(
			"rename then delete",
			halaman(
				k,
				hapus=[{"doctype": "Workstation Type", "nama": "Cek Salinan G"}],
				ganti=[{"doctype": "Workstation Type", "lama": _WT_A, "baru": "Cek Salinan G"}],
			),
			k,
			"batas-arsip:Workstation Type",
		)
	finally:
		arsip.BATAS_LANTAI = lantai
	assert frappe.db.exists("Workstation Type", _WT_A) and not frappe.db.exists(
		"Workstation Type", "Cek Salinan G"
	)
	# 3b. refused pages change nothing
	tolak(
		"rename onto itself",
		halaman(k, ganti=[{"doctype": "Workstation Type", "lama": _WT_A, "baru": _WT_A}]),
		k,
		"ganti-nama",
		tanpa_tulis=True,
	)
	# a rename of a record this copy never had is a no-op: (a) created, renamed and deleted between two pulls;
	# (b) the first link of a chain whose next rename is in a later page (no rekaman for the new name here)
	frappe.db.savepoint("cek_salinan")
	sebelum = _hitung()
	for kasus, h in (
		(
			"a",
			halaman(
				k,
				hapus=[{"doctype": "Workstation Type", "nama": "Cek Salinan D"}],
				ganti=[{"doctype": "Workstation Type", "lama": _WT_C, "baru": "Cek Salinan D"}],
			),
		),
		(
			"b",
			halaman(k + 10, ganti=[{"doctype": "Workstation Type", "lama": _WT_C, "baru": "Cek Salinan D"}]),
		),
	):
		hasil = terapkan(h, int(frappe.db.get_single_value(STATUS, "kursor")))
		assert hasil.ganti_nama == [] and hasil.hapus == [], f"({kasus}) {hasil}"
		assert not frappe.db.exists("Workstation Type", "Cek Salinan D"), f"({kasus})"
	assert _hitung() == sebelum, "a rename of an absent record wrote rows"
	assert int(frappe.db.get_single_value(STATUS, "kursor")) == k + 20
	frappe.db.rollback(save_point="cek_salinan")
	# 4. the archive brake
	seratus = frappe.get_all("Retest Tabung", pluck="name", order_by="name", limit=101)
	assert len(seratus) == 101, "run bpt.setup.seed_demo first (101 retests)"
	tolak(
		"101 deletes",
		halaman(k, hapus=[{"doctype": "Retest Tabung", "nama": n} for n in seratus]),
		k,
		"batas-arsip:Retest Tabung",
		tanpa_tulis=True,
	)
	# our team's approval (arsip.setujui, bench) lets exactly the held page through, and only up to its number; the
	# stop records which page was held (_berhenti writes arsip_ditahan from the refusal); an applied page spends it
	frappe.db.savepoint("cek_izin")
	hapus101 = [{"doctype": "Retest Tabung", "nama": n} for n in seratus]
	h101 = halaman(k, hapus=hapus101)
	sidik101 = arsip.sidik_halaman(hapus101, [])

	def ditahan_oleh(h):
		frappe.db.savepoint("cek_tahan")
		try:
			terapkan(h, k)
		except periksa.HalamanDitolak as e:
			frappe.db.rollback(save_point="cek_tahan")
			frappe.clear_messages()
			# what _berhenti writes (it rolls back the whole transaction, so not called here)
			tulis_status(
				{"tahap": "Berhenti", "alasan": e.alasan, "arsip_ditahan": json.dumps(e.ditahan or {})}
			)
			return e
		raise AssertionError("the brake let the page through")

	def setujui_ditolak(kasus, *arg):
		try:
			arsip.setujui(*arg, commit=False)
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"setujui accepted {kasus}")
		assert frappe.db.get_single_value(STATUS, "tahap") == "Berhenti", f"{kasus}: the stop was cleared"

	e = ditahan_oleh(h101)
	assert e.alasan == "batas-arsip:Retest Tabung" and e.ditahan == {"kursor": k, "sidik": sidik101}, (
		e.ditahan
	)
	# setujui lifts only the brake's own stop, for the DocType it names
	tulis_status({"alasan": "kursor-di-depan"})
	setujui_ditolak("another stop", "Retest Tabung", 101)
	tulis_status({"alasan": "batas-arsip:Retest Tabung"})
	setujui_ditolak("another DocType", "Workstation Type", 1)
	arsip.setujui("Retest Tabung", 100, commit=False)
	assert frappe.db.get_single_value(STATUS, "tahap") == "Normal"
	assert ditahan_oleh(h101).alasan == "batas-arsip:Retest Tabung", "101 rows passed with 100 approved"
	arsip.setujui("Retest Tabung", 101, commit=False)
	assert arsip.izin(k, sidik101) == {"Retest Tabung": 101}, arsip.izin(k, sidik101)
	assert arsip.izin(k + 10, sidik101) == {} and arsip.izin(k, "0" * 64) == {}
	# the cloud rebuilds the held page with other deletes: the approval does not cover it
	lain = frappe.get_all("Retest Tabung", pluck="name", order_by="name", limit_start=101, limit=1)
	tolak(
		"an approved page rebuilt with other names",
		halaman(k, hapus=[{"doctype": "Retest Tabung", "nama": n} for n in [*seratus[:100], *lain]]),
		k,
		"batas-arsip:Retest Tabung",
		tanpa_tulis=True,
	)
	sebelum_hari = arsip.harian().get("Retest Tabung", 0)
	hasil = terapkan(h101, k)
	assert len(hasil.hapus) == 101 and not any(frappe.db.exists("Retest Tabung", n) for n in seratus)
	assert not frappe.db.get_single_value(STATUS, "izin_arsip"), "an applied page did not spend the approval"
	assert arsip.harian().get("Retest Tabung", 0) == sebelum_hari, (
		"approved rows counted toward the day's brake"
	)
	frappe.db.rollback(save_point="cek_izin")
	assert all(frappe.db.exists("Retest Tabung", n) for n in seratus)

	# the day's count (final leak-hunt RISK L): the floor and the percentage add up over the day, so pages of
	# BATAS_LANTAI Plant Floors stop before the table empties; one ordinary delete passes
	frappe.db.savepoint("cek_harian")
	pfs = [n for n in frappe.get_all("Plant Floor", pluck="name", order_by="name") if n != _PF]
	assert len(pfs) >= 5, "want five Plant Floors: run bpt.setup.seed_demo first"
	tulis_status({"arsip_harian": ""})
	kk = k
	# RISK P: the day's first page only upserts (records the base before its upserts); a later page that deletes
	# is held at that base, not at the inflated live count
	pf_aw = frappe.db.count("Plant Floor")
	terapkan(halaman(kk), kk)
	assert arsip.dasar_hari().get("Plant Floor") == pf_aw, arsip.dasar_hari()
	assert arsip.harian() == {}, "an upsert-only page counted as archived"
	tulis_status(
		{
			"arsip_harian": json.dumps(
				{
					"tanggal": frappe.utils.nowdate(),
					"doctype": {},
					"awal": {**arsip.dasar_hari(), "Plant Floor": 20},
				}
			)
		}
	)
	frappe.db.value_cache.pop(STATUS, None)
	kk += 10
	tolak(
		"3 Plant Floors held at the day's base after upserts",
		halaman(kk, hapus=[{"doctype": "Plant Floor", "nama": n} for n in pfs[:3]]),
		kk,
		"batas-arsip:Plant Floor",
		tanpa_tulis=True,
	)
	tulis_status({"arsip_harian": ""})
	hasil = terapkan(halaman(kk, hapus=[{"doctype": "Plant Floor", "nama": pfs[0]}]), kk)
	assert hasil.hapus == [{"doctype": "Plant Floor", "nama": pfs[0]}], "one ordinary delete was held"
	assert arsip.harian() == {"Plant Floor": 1}, arsip.harian()
	kk += 10
	terapkan(halaman(kk, hapus=[{"doctype": "Plant Floor", "nama": pfs[1]}]), kk)  # 2 today: the floor
	kk += 10
	tolak(
		"more Plant Floors the same day",
		halaman(kk, hapus=[{"doctype": "Plant Floor", "nama": n} for n in pfs[2:4]]),
		kk,
		"batas-arsip:Plant Floor",
		tanpa_tulis=True,
	)
	tolak(
		"one more Plant Floor the same day",
		halaman(kk, hapus=[{"doctype": "Plant Floor", "nama": pfs[2]}]),
		kk,
		"batas-arsip:Plant Floor",
		tanpa_tulis=True,
	)
	assert all(frappe.db.exists("Plant Floor", n) for n in pfs[2:])
	# another day starts from zero
	tulis_status({"arsip_harian": json.dumps({"tanggal": "2000-01-01", "doctype": {"Plant Floor": 50}})})
	assert arsip.harian() == {}
	frappe.db.rollback(save_point="cek_harian")

	# Status Replikasi is written only by tulis_status (final leak-hunt RISK N): a document save, even Administrator's
	# frappe.client.set_value on the copy, is refused for the puller's fields
	from frappe.client import set_value

	for field, nilai in (
		("kursor", 999_999_999),
		("tanda_kursor", "1:2026-10-27 09:15:00.123456"),
		("izin_arsip", '{"kursor": 0}'),
		("tahap", "Gagal" if frappe.db.get_single_value(STATUS, "tahap") != "Gagal" else "Normal"),
		("alasan", "cek-n"),
		("arsip_harian", '{"tanggal": "2000-01-01"}'),
		("arsip_ditahan", '{"kursor": 0}'),
		# final leak-hunt RISK O: every field, not only the guarded ones
		("jalan_lagi", "2099-01-01 00:00:00"),
		("data_per", "2099-01-01 00:00:00"),
		("alokasi_terkirim", "2099-01-01 00:00:00"),
		("alokasi_penuh", "2099-01-01 00:00:00"),
		("spk_terkirim", "2099-01-01 00:00:00"),
		("spk_penuh", "2099-01-01"),
	):
		try:
			set_value(STATUS, STATUS, field, nilai)
		except frappe.PermissionError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"frappe.client.set_value changed Status Replikasi.{field}")
	assert int(frappe.db.get_single_value(STATUS, "kursor") or 0) != 999_999_999

	# 5. a link to nothing
	tolak(
		"missing tabung",
		halaman(k, {"Retest Tabung": [retest(_T, "T", tabung="CEK-TIDAK-ADA")]}),
		k,
		"link:Retest Tabung.tabung",
	)
	lain = frappe.db.get_value("Jejak Proses Tabung", {"parent": src}, "name")
	h = halaman(k, {"Retest Tabung": [retest(_T, "T")]})
	h["rekaman"]["Retest Tabung"][0]["jejak_proses"][0]["name"] = lain
	tolak("a child name of another parent", h, k, "anak-bentrok:Jejak Proses Tabung")
	tolak("a stale cursor", halaman(k - 1), k - 1, "kursor-lokal", tanpa_tulis=True)
	with konfig_uji(bpt_mode="tunggal"):
		try:
			terapkan(halaman(k), k)
		except periksa.HalamanDitolak:
			raise AssertionError("outside mode salinan must not reach validation") from None
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError("terapkan ran outside mode salinan")

	# 6. a BPT moved to MOR 3 (§15 item 3). The scope sync is part of the page: when it fails the page fails
	pindah = halaman(k, {"Plant Floor": [{**pf, "bpt_mor": "MOR 3"}]})
	asli_sinkron = peran.sinkron

	def sinkron_rusak(*a, **kw):
		raise RuntimeError("sinkron rusak")

	frappe.db.savepoint("cek_salinan")
	sebelum = (_hitung(), frappe.db.get_single_value(STATUS, "kursor"))
	peran.sinkron = sinkron_rusak
	try:
		terapkan(pindah, k)
	except RuntimeError:
		pass
	else:
		raise AssertionError("terapkan ignored a failing peran.sinkron")
	finally:
		peran.sinkron = asli_sinkron
		frappe.db.rollback(save_point="cek_salinan")
	assert (_hitung(), frappe.db.get_single_value(STATUS, "kursor")) == sebelum, "a failed sync left rows"
	assert frappe.db.get_value("Plant Floor", _PF, "bpt_mor") == "MOR 1", "a failed sync left the page"
	assert not peran.boleh("Plant Floor", "read", doc=_PF, user=_MOR3)

	# ... and when it works, the scope is right before any commit
	hasil = terapkan(pindah, k)
	assert hasil.struktur and hasil.plant_floor == {_PF}
	assert peran.boleh("Plant Floor", "read", doc=_PF, user=_MOR3), (
		"terapkan did not give the MOR 3 user the moved BPT inside the page"
	)
	setelah_commit(hasil)
	assert frappe.db.get_value("Alokasi Tabung", {"plant_floor": _PF}, "mor") == "MOR 3", (
		"Alokasi did not follow"
	)


# --- self-check: the puller ---------------------------------------------------------------------------------------

_WT_PUTARAN = tuple(f"Cek Putaran {c}" for c in "ABCDEF")
_TITIK = "cek_putaran"  # the savepoint a "commit" moves to inside _check_putaran


@contextmanager
def _commit_semu():
	"""Inside a check: `frappe.db.commit()` only moves a savepoint and a plain `rollback()` goes back to it, so the
	puller's commit-per-page and rollback-on-failure behave as in production while nothing is ever committed."""
	asli_rollback = frappe.db.rollback
	frappe.db.savepoint(_TITIK)

	def commit(*, chain=False):
		frappe.db.savepoint(_TITIK)
		frappe.db.value_cache.clear()  # as a real commit does

	def rollback(*, save_point=None, chain=False):
		asli_rollback(save_point=save_point or _TITIK)

	frappe.db.commit, frappe.db.rollback = commit, rollback
	try:
		yield
	finally:
		del frappe.db.commit, frappe.db.rollback


@contextmanager
def _klien_ini(klien):
	"""Inside a check: `Klien()` hands out `klien`."""
	g = globals()
	asli = g["Klien"]
	g["Klien"] = lambda: klien
	try:
		yield
	finally:
		g["Klien"] = asli


class _KlienPalsu:
	"""Hands out `isi` in order: a callable(kursor) -> page, or an exception to raise. Records every tarik."""

	def __init__(self, isi=()):
		self.isi = list(isi)
		self.panggil = []
		self.tanda = []  # the fingerprint sent with each tarik

	def tarik(self, kursor, batas, tanda=""):
		self.panggil.append((kursor, batas))
		self.tanda.append(tanda)
		x = self.isi.pop(0)
		if isinstance(x, BaseException):
			raise x
		return x(kursor)

	def alokasi(self, baris):
		"""The cloud accepting every pushed row (`alokasi_dikirim` records each call)."""
		self.__dict__.setdefault("alokasi_dikirim", []).append(baris)
		return {"versi": sumber.VERSI, "id": "cek", "diterima": len(baris), "lewat": 0, "tidak_ada": []}

	def spk(self, baris, berkas=None, berkas_untuk=None):
		"""The cloud holding every pushed SPK already (`spk_dikirim` records each call)."""
		self.__dict__.setdefault("spk_dikirim", []).append(baris)
		return {"versi": sumber.VERSI, "id": "cek", "hasil": {b["name"]: "lewat" for b in baris}}


class _Jawaban:
	"""A fake `requests.Response` for Klien's reader."""

	def __init__(self, status=200, isi=b"", panjang=None, potongan=None, kode_isi=None):
		self.status_code = status
		self.headers = {} if panjang is None else {"Content-Length": str(panjang)}
		if kode_isi:
			self.headers["Content-Encoding"] = kode_isi
		self._potongan = potongan if potongan is not None else [isi]
		self.ditutup = False

	def iter_content(self, chunk_size=1):
		yield from self._potongan

	def close(self):
		self.ditutup = True


def _status() -> dict:
	return frappe.db.get_singles_dict(STATUS)


def _check_putaran():
	"""`bench --site bpt.localhost execute bpt.replikasi.salinan._check_putaran`. Rolled back: `_commit_semu` turns
	the puller's commits into savepoints, the end rolls back and asserts every touched table's row count is what it
	was. A second DB connection holds the puller's lock for the "sibuk" case (pattern of log._check part 2)."""
	from bpt.replikasi import konfig_uji, log

	awal = _hitung()
	db2 = None
	try:
		db2 = log._koneksi_kedua()
		with konfig_uji(bpt_mode="salinan"), _commit_semu():
			_cek_putaran(db2)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		if db2:
			db2.sql("select release_lock(%s)", _kunci())
			db2.close()
		for n in _WT_PUTARAN:
			frappe.clear_document_cache("Workstation Type", n)
	akhir = _hitung()
	assert akhir == awal, f"the check left rows behind: {awal} -> {akhir}"
	print("ok")


def _cek_putaran(db2):
	import os
	import stat as st
	import tempfile

	import requests

	from bpt import hooks
	from bpt.replikasi import konfig_uji

	modul = globals()
	for n in _WT_PUTARAN:
		assert not frappe.db.exists("Workstation Type", n), f"Workstation Type {n} exists; remove it first"
	WAKTU = "2026-10-27 10:00:00.123456"

	def hal(*nama, ada_lagi=False, versi=sumber.VERSI):
		def buat(kursor):
			rekaman = [
				{"name": n, "workstation_type": n, "description": "putaran", "modified": WAKTU} for n in nama
			]
			return _json(
				{
					"versi": versi,
					"id": "cek",
					"waktu_server": WAKTU,
					"rekaman": {"Workstation Type": rekaman} if rekaman else {},
					"hapus": [],
					"ganti_nama": [],
					"urutan_terakhir": kursor + 10,
					"ada_lagi": ada_lagi,
					"tanda": f"{kursor + 10}:2026-10-27 10:00:00.123456",
				}
			)

		return buat

	def kursor():
		return int(frappe.db.get_single_value(STATUS, "kursor") or 0)

	def bersih():
		tulis_status(
			{"tahap": "Normal", "alasan": "", "jalan_lagi": None, "gagal_berturut": 0, "jeda_detik": 0}
		)

	def kunci_bebas():
		return db2.sql("select is_free_lock(%s)", _kunci())[0][0] == 1

	bersih()
	k0 = kursor()

	# nothing in salinan.py is reachable over HTTP; the cron hook is there
	for nama, x in list(modul.items()):
		assert not (callable(x) and x in frappe.whitelisted), f"salinan.{nama} is whitelisted"
	# beside the Retest Demo's tick (bpt.retest_demo.jalan, same cron)
	assert "bpt.replikasi.salinan.putaran_terjadwal" in hooks.scheduler_events["cron"]["* * * * *"]

	# 1. another mode: home at once, nothing asked
	for m in ("sumber", "tunggal", "sumbr"):
		palsu = _KlienPalsu([hal("x")])
		with konfig_uji(bpt_mode=m):
			assert putaran(palsu) == "bukan-salinan" and not palsu.panggil, m

	# 2. another puller holds the lock (Review Focus 5): home at once, no tarik, no write
	# it leaves one rate-limited audit line (replikasi.audit_terbatas), not one per round
	kunci_audit = replikasi.kunci_tolak("sibuk", "putaran")
	frappe.cache.delete(kunci_audit)
	assert db2.sql("select get_lock(%s, 0)", _kunci())[0][0] == 1
	try:
		palsu = _KlienPalsu([hal(_WT_PUTARAN[0])])
		sebelum = (_hitung(), _status())
		assert putaran(palsu) == "sibuk" and not palsu.panggil
		assert putaran(palsu) == "sibuk" and not palsu.panggil
		assert (_hitung(), _status()) == sebelum, "a busy puller wrote"
		assert int(frappe.cache.get(kunci_audit) or 0) == 2, "sibuk was not counted for the throttled audit"
		assert 0 < frappe.cache.ttl(kunci_audit) <= replikasi.JENDELA_TOLAK, (
			"the sibuk audit key has no window"
		)
	finally:
		db2.sql("select release_lock(%s)", _kunci())
		frappe.cache.delete(kunci_audit)

	# a round, its last request and its push fit RQ's 300 s job timeout (see WAKTU_PERMINTAAN)
	assert DETIK_PUTARAN + WAKTU_PERMINTAAN + 30 <= BATAS_JOB < 300, (DETIK_PUTARAN, WAKTU_PERMINTAAN)

	# 3. three pages: each applied and committed, cursor = the third page's urutan_terakhir
	total = int(frappe.db.get_single_value(STATUS, "rekaman_total") or 0)
	a, b, c = _WT_PUTARAN[:3]
	palsu = _KlienPalsu([hal(a, ada_lagi=True), hal(b, ada_lagi=True), hal(c)])
	assert putaran(palsu) == "ok"
	assert palsu.panggil == [(k0, HALAMAN), (k0 + 10, HALAMAN), (k0 + 20, HALAMAN)], palsu.panggil
	assert kursor() == k0 + 30, (k0, kursor(), _status())
	assert str(frappe.db.get_single_value(STATUS, "data_per")) == WAKTU, _status()
	s = _status()
	assert s.tahap == "Normal" and not s.alasan and s.sukses_terakhir, s
	assert int(s.rekaman_total) == total + 3, "rekaman_total did not count the three records"
	assert all(frappe.db.exists("Workstation Type", n) for n in (a, b, c))
	assert kunci_bebas(), "putaran kept its lock"
	# each tarik echoes the fingerprint the last applied page sent (the restore check, §6.2)
	assert palsu.tanda[1:] == [
		f"{k0 + 10}:2026-10-27 10:00:00.123456",
		f"{k0 + 20}:2026-10-27 10:00:00.123456",
	], palsu.tanda
	assert _nilai("tanda_kursor") == f"{k0 + 30}:2026-10-27 10:00:00.123456"

	# 4. a round stops at HALAMAN_MAKS_PUTARAN pages, or after DETIK_PUTARAN seconds
	k = kursor()
	palsu = _KlienPalsu([hal(ada_lagi=True) for _ in range(HALAMAN_MAKS_PUTARAN + 5)])
	assert putaran(palsu) == "ok" and len(palsu.panggil) == HALAMAN_MAKS_PUTARAN
	assert kursor() == k + 10 * HALAMAN_MAKS_PUTARAN
	asli_detik = modul["DETIK_PUTARAN"]
	modul["DETIK_PUTARAN"] = 0
	try:
		palsu = _KlienPalsu([hal(ada_lagi=True), hal(ada_lagi=True)])
		assert putaran(palsu) == "ok" and len(palsu.panggil) == 1, "DETIK_PUTARAN was not respected"
	finally:
		modul["DETIK_PUTARAN"] = asli_detik

	# 5. a broken second page: the first stays, the cursor stops there, tahap Berhenti, and a stopped puller stays
	# home until lanjutkan
	k = kursor()
	d = _WT_PUTARAN[3]
	palsu = _KlienPalsu([hal(d, ada_lagi=True), hal("Cek Putaran Z", versi=99)])
	assert putaran(palsu) == "ditolak"
	assert kursor() == k + 10 and frappe.db.exists("Workstation Type", d)
	assert not frappe.db.exists("Workstation Type", "Cek Putaran Z")
	s = _status()
	assert s.tahap == "Berhenti" and s.alasan == "versi" and s.gagal_terakhir, s
	palsu = _KlienPalsu([hal()])
	assert putaran(palsu) == "berhenti" and not palsu.panggil
	assert lanjutkan() == "Normal"
	s = _status()
	assert s.tahap == "Normal" and not s.alasan and not s.jalan_lagi, s

	# 6. the cloud fails: 60, 120, 240 s (+-20 %), up to 900; a page applied before the failure stays
	k = kursor()
	e = _WT_PUTARAN[4]
	palsu = _KlienPalsu([hal(e, ada_lagi=True), GagalSumber(503, "http")])
	assert putaran(palsu) == "gagal" and kursor() == k + 10 and frappe.db.exists("Workstation Type", e)
	tulis_status({"jalan_lagi": None})
	for n, jeda, galat, alasan in (
		(2, 120, GagalSumber(503, "http"), "sumber:503 http"),
		(3, 240, GagalSumber(417, "waktu-habis"), "sumber:417 waktu-habis"),
		(4, 480, requests.ConnectionError("tidak tersambung"), "jaringan"),
	):
		sebelum = frappe.utils.now_datetime()
		assert putaran(_KlienPalsu([galat])) == "gagal"
		s = _status()
		assert s.tahap == "Gagal" and s.alasan == alasan and int(s.gagal_berturut) == n, (n, s)
		assert 0.8 * jeda <= int(s.jeda_detik) <= 1.2 * jeda, (n, s.jeda_detik)
		assert frappe.utils.get_datetime(s.jalan_lagi) >= sebelum + frappe.utils.datetime.timedelta(
			seconds=int(s.jeda_detik) - 1
		)
		if n == 3:
			# not yet time: home without asking
			palsu = _KlienPalsu([hal()])
			assert putaran(palsu) == "jeda" and not palsu.panggil
		tulis_status({"jalan_lagi": None})
	tulis_status({"gagal_berturut": 12})
	assert putaran(_KlienPalsu([GagalSumber(502, "http")])) == "gagal"
	assert int(_status().jeda_detik) <= 1.2 * JEDA_MAKS, "the backoff passed JEDA_MAKS"
	tulis_status({"jalan_lagi": None})
	assert putaran(_KlienPalsu([hal()])) == "ok"
	s = _status()
	assert s.tahap == "Normal" and int(s.gagal_berturut) == 0 and not s.jalan_lagi and not s.alasan, s

	# 7. the cloud refuses the cursor: tahap Berhenti with the code, never the body
	for teks, kode in (
		('{"exception": "ValidationError: Kursor di depan sumber. ID ab12"}', "kursor-di-depan"),
		('{"exception": "ValidationError: Kursor terlalu lama. ID ab12"}', "kursor-terlalu-lama"),
	):
		g = _galat(417, teks)
		assert isinstance(g, KursorDitolak) and g.kode == kode, (teks, g)
		assert putaran(_KlienPalsu([g])) == "ditolak"
		s = _status()
		assert s.tahap == "Berhenti" and s.alasan == kode, s
		lanjutkan()
	for status, teks, kode in (
		(417, "Waktu habis. ID ab", "waktu-habis"),
		(417, "Parameter tidak valid. ID ab", "parameter"),
		(403, "Ditolak. ID ab", "ditolak"),
		(429, "", "batas"),
		(302, "", "alih"),
		(500, "<b>Traceback</b> /home/frappe/rahasia", "http"),
	):
		g = _galat(status, teks)
		assert type(g) is GagalSumber and g.status == status and g.kode == kode, (status, g)

	# 8. dorong_alokasi failing does not undo the pull
	k = kursor()
	asli_dorong = modul["dorong_alokasi"]

	def dorong_rusak(klien):
		raise RuntimeError("alokasi rusak")

	modul["dorong_alokasi"] = dorong_rusak
	try:
		assert putaran(_KlienPalsu([hal()])) == "ok" and kursor() == k + 10
		s = _status()
		assert s.tahap == "Normal" and s.alasan == "alokasi-gagal", s
	finally:
		modul["dorong_alokasi"] = asli_dorong
	# dorong_spk failing does not undo the pull either; it gets the round's deadline (salinan._check_spk tests the push)
	k = kursor()
	asli_spk = modul["dorong_spk"]
	tenggat_spk = []

	def spk_rusak(klien, tenggat=None):
		tenggat_spk.append(tenggat)
		raise RuntimeError("spk rusak")

	modul["dorong_spk"] = spk_rusak
	try:
		assert putaran(_KlienPalsu([hal()])) == "ok" and kursor() == k + 10
		s = _status()
		assert s.tahap == "Normal" and s.alasan == "spk-gagal", s
		assert tenggat_spk and tenggat_spk[0] is not None and tenggat_spk[0] > time.monotonic() - DETIK_PUTARAN
	finally:
		modul["dorong_spk"] = asli_spk
	# a round that pulled in time pushes Alokasi through the same client (salinan._check_alokasi tests the push)
	tulis_status({"alokasi_penuh": None})
	palsu = _KlienPalsu([hal()])
	assert putaran(palsu) == "ok" and palsu.__dict__.get("alokasi_dikirim"), "the round pushed no Alokasi"
	assert _status().alasan in (None, ""), _status()
	# a BPT the cloud lacks stays visible through the next successful round (the push above was full: no new one)
	tulis_status({"alasan": ALASAN_TIDAK_ADA})
	assert putaran(_KlienPalsu([hal()])) == "ok" and _status().alasan == ALASAN_TIDAK_ADA, _status()
	tulis_status({"alasan": ""})

	# 9. putaran_terjadwal never raises: missing config is Gagal config-salinan; an unexpected error is "galat"
	kosong = {
		k: None
		for k in (
			"bpt_salinan_url",
			"bpt_salinan_token_file",
			"bpt_salinan_sertifikat",
			"bpt_salinan_kunci_privat",
			"bpt_salinan_ca",
			"bpt_salinan_proxy",
		)
	}
	with konfig_uji(**kosong):
		assert putaran_terjadwal() == "gagal"
		s = _status()
		assert s.tahap == "Gagal" and s.alasan == "config-salinan", s
		tulis_status({"jalan_lagi": None})
		asli = modul["_putaran"]

		def rusak(*a, **kw):
			raise RuntimeError("rusak")

		modul["_putaran"] = rusak
		try:
			assert putaran_terjadwal() == "galat"
		finally:
			modul["_putaran"] = asli
		assert _status().alasan == "galat"
	with konfig_uji(bpt_mode="tunggal"):
		sebelum = (_hitung(), _status())
		assert putaran_terjadwal() == "bukan-salinan"
		assert (_hitung(), _status()) == sebelum
	lanjutkan()

	# 10. muat_awal: no time or page limit, until ada_lagi is false; refuses a broken batas
	k = kursor()
	palsu = _KlienPalsu([hal(ada_lagi=True) for _ in range(HALAMAN_MAKS_PUTARAN + 3)] + [hal()])
	with _klien_ini(palsu):
		assert muat_awal(1000) == "ok"
	assert len(palsu.panggil) == HALAMAN_MAKS_PUTARAN + 4 and palsu.panggil[0] == (k, 1000)
	for salah in (0, 1001, "500", True, None):
		try:
			muat_awal(salah)
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"muat_awal accepted batas {salah!r}")

	# 11a. setel_kursor (bench, recovery runbook): System Manager, mode salinan, a fingerprint for every cursor but 0,
	# not while a round runs; it clears the stop and the next round pulls from there with that fingerprint
	tanda_baru = "77:2026-10-27 10:00:00.123456"
	with konfig_uji(bpt_mode="sumber"):
		try:
			setel_kursor(77, tanda_baru)
			raise AssertionError("setel_kursor ran outside mode salinan")
		except frappe.ValidationError:
			frappe.clear_messages()
	frappe.set_user("pertamina@contoh.test")
	try:
		setel_kursor(77, tanda_baru)
		raise AssertionError("setel_kursor ran for a user without System Manager")
	except frappe.PermissionError:
		frappe.clear_messages()
	finally:
		frappe.set_user("Administrator")
	for salah in (
		(-1, ""),
		(True, ""),
		("77", tanda_baru),
		(77, ""),
		(0, tanda_baru),
		(77, "77:kemarin"),
		(77, None),
	):
		try:
			setel_kursor(*salah)
			raise AssertionError(f"setel_kursor accepted {salah!r}")
		except frappe.ValidationError:
			frappe.clear_messages()
	assert db2.sql("select get_lock(%s, 0)", _kunci())[0][0] == 1
	try:
		setel_kursor(77, tanda_baru)
		raise AssertionError("setel_kursor ran while a round held the lock")
	except frappe.ValidationError:
		frappe.clear_messages()
	finally:
		db2.sql("select release_lock(%s)", _kunci())
	tulis_status(
		{"tahap": "Berhenti", "alasan": "kursor-di-depan", "izin_arsip": '{"kursor":1,"doctype":{}}'}
	)
	assert setel_kursor(77, tanda_baru)["kursor"] == 77
	s = _status()
	assert int(s.kursor) == 77 and s.tanda_kursor == tanda_baru and s.tahap == "Normal" and not s.alasan, s
	assert not s.izin_arsip, "setel_kursor kept an archive approval"
	palsu = _KlienPalsu([hal()])
	assert putaran(palsu) == "ok" and palsu.panggil == [(77, HALAMAN)] and palsu.tanda == [tanda_baru], (
		palsu.panggil,
		palsu.tanda,
	)
	assert setel_kursor(0)["kursor"] == 0 and not _nilai("tanda_kursor")
	assert kunci_bebas(), "setel_kursor kept the lock"

	# 11. Klien: config files, the session, the request, the size cap
	with tempfile.TemporaryDirectory() as d:
		jalur = {n: os.path.join(d, n) for n in ("token", "crt", "key", "ca")}
		for n, isi in (("token", "kunci123:rahasia456\n"), ("crt", "C"), ("key", "K"), ("ca", "A")):
			with open(jalur[n], "w") as f:
				f.write(isi)
		os.chmod(jalur["token"], 0o600)
		os.chmod(jalur["key"], 0o400)
		benar = {
			"bpt_salinan_url": "https://cloud.contoh.test/",
			"bpt_salinan_token_file": jalur["token"],
			"bpt_salinan_sertifikat": jalur["crt"],
			"bpt_salinan_kunci_privat": jalur["key"],
			"bpt_salinan_ca": jalur["ca"],
			"bpt_salinan_proxy": None,
		}

		def salah(kasus, **ganti):
			with konfig_uji(**{**benar, **ganti}):
				try:
					Klien()
				except frappe.ValidationError as e:
					assert str(e) == "config-salinan", (kasus, str(e))
				else:
					raise AssertionError(f"Klien accepted {kasus}")

		with konfig_uji(**benar):
			kl = Klien()
		sesi = kl._sesi
		assert sesi.cert == (jalur["crt"], jalur["key"]) and sesi.verify == jalur["ca"]
		assert sesi.trust_env is False and not sesi.proxies
		assert sesi.headers["Authorization"] == "token kunci123:rahasia456"
		assert sesi.headers["Accept-Encoding"] == "identity", "the session may receive compressed bodies"
		assert "rahasia456" not in repr(kl) and "rahasia456" not in str(vars(kl).keys())
		with konfig_uji(**{**benar, "bpt_salinan_proxy": "http://proxy.pertamina.test:3128"}):
			assert Klien()._sesi.proxies == {"https": "http://proxy.pertamina.test:3128"}
		salah("http url", bpt_salinan_url="http://cloud.contoh.test")
		salah("no ca", bpt_salinan_ca=os.path.join(d, "tidak-ada"))
		salah("a directory as cert", bpt_salinan_sertifikat=d)
		salah("a proxy that is not a URL", bpt_salinan_proxy="proxy:3128")
		for n, mode_ in (("token", 0o644), ("token", 0o640), ("key", 0o644)):
			os.chmod(jalur[n], mode_)
			salah(f"{n} {oct(mode_)}")
			os.chmod(jalur[n], 0o600)
		assert st.S_IMODE(os.stat(jalur["token"]).st_mode) == 0o600
		with open(jalur["token"], "w") as f:
			f.write("a:" + "b" * TOKEN_MAKS)
		salah("a token file over TOKEN_MAKS")
		with open(jalur["token"], "w") as f:
			f.write("tanpa-titik-dua")
		salah("a token without key:secret")

		# the request: no redirects, the timeouts, streamed; the answer's message comes back
		rekam = []
		jawab = [None]

		def minta(method, url, **kw):
			rekam.append((method, url, kw))
			return jawab[0]

		kl._sesi.request = minta
		jawab[0] = _Jawaban(
			isi=frappe.as_json({"message": {"versi": sumber.VERSI, "ringkasan": {}}}).encode()
		)
		assert kl.ringkasan("2026-10-01", "2026-10-27") == {"versi": sumber.VERSI, "ringkasan": {}}
		method, url, kw = rekam[-1]
		assert (
			method == "GET" and url == "https://cloud.contoh.test/api/method/bpt.replikasi.sumber.ringkasan"
		)
		assert kw["allow_redirects"] is False and kw["stream"] is True and kw["timeout"] == (10, 60), kw
		assert kw["params"] == {"versi": sumber.VERSI, "dari": "2026-10-01", "sampai": "2026-10-27"}
		assert jawab[0].ditutup, "the response was not closed"
		jawab[0] = _Jawaban(
			isi=frappe.as_json({"message": {"versi": sumber.VERSI, "rekaman": [{"name": "x"}]}}).encode()
		)
		assert kl.ambil("Workstation Type", ["x"]) == [{"name": "x"}]
		assert rekam[-1][2]["params"]["nama"] == '["x"]'
		jawab[0] = _Jawaban(isi=frappe.as_json({"message": {"versi": sumber.VERSI, "diterima": 1}}).encode())
		assert kl.alokasi([{"bpt": "x"}])["diterima"] == 1 and rekam[-1][0] == "POST"
		# spk: always multipart (requests' `files`), the PDF part only with its row's name
		jawab[0] = _Jawaban(isi=frappe.as_json({"message": {"versi": sumber.VERSI, "hasil": {}}}).encode())
		kl.spk([{"name": "x"}], berkas=b"%PDF-1", berkas_untuk="x")
		method, url, kw = rekam[-1]
		assert method == "POST" and url == "https://cloud.contoh.test/api/method/bpt.replikasi.sumber.spk"
		assert kw["data"] is None and kw["allow_redirects"] is False and kw["stream"] is True, kw
		assert kw["files"] == {
			"versi": (None, str(sumber.VERSI)),
			"baris": (None, '[{"name": "x"}]'),
			"berkas_untuk": (None, "x"),
			"berkas": ("x.pdf", b"%PDF-1", "application/pdf"),
		}, kw["files"]
		kl.spk([])
		assert set(rekam[-1][2]["files"]) == {"versi", "baris"}, rekam[-1][2]["files"]
		kl.tarik(5, 500, "5:2026-10-27 10:00:00.123456")
		assert rekam[-1][2]["params"] == {
			"versi": sumber.VERSI,
			"kursor": 5,
			"batas": 500,
			"tanda": "5:2026-10-27 10:00:00.123456",
		}
		for kasus, j, status, kode in (
			("Content-Length over the cap", _Jawaban(panjang=UKURAN_MAKS + 1), 200, "terlalu-besar"),
			("chunks over the cap", _Jawaban(potongan=[b"x" * 1_048_576] * 21), 200, "terlalu-besar"),
			("a redirect", _Jawaban(status=302), 302, "alih"),
			("a gzip body", _Jawaban(isi=b"x", kode_isi="gzip"), 200, "terkompresi"),
			("a br body", _Jawaban(status=417, isi=b"x", kode_isi="br"), 417, "terkompresi"),
			("not JSON", _Jawaban(isi=b"<html>"), 200, "json"),
			("another wire version", _Jawaban(isi=b'{"message": {"versi": 2}}'), 200, "versi"),
			(
				"a 417 cursor",
				_Jawaban(status=417, isi=b"Kursor di depan sumber. ID 1"),
				417,
				"kursor-di-depan",
			),
		):
			jawab[0] = j
			try:
				kl.ringkasan("2026-10-01", "2026-10-27")
			except GagalSumber as g:
				assert (g.status, g.kode) == (status, kode), (kasus, g.status, g.kode)
			else:
				raise AssertionError(f"Klien accepted {kasus}")
			assert j.ditutup, f"{kasus}: the response was not closed"


# --- self-check: the Alokasi push ----------------------------------------------------------------------------------


class _KlienAlokasi:
	"""Records every `alokasi` call; answers `jawab(baris)` (default: all accepted) or raises it."""

	def __init__(self, jawab=None):
		self.kiriman = []
		self.jawab = jawab

	def alokasi(self, baris):
		self.kiriman.append(baris)
		if isinstance(self.jawab, BaseException):
			raise self.jawab
		if self.jawab is not None:
			return self.jawab(baris)
		return {"versi": sumber.VERSI, "id": "cek", "diterima": len(baris), "lewat": 0, "tidak_ada": []}


def _check_alokasi():
	"""`bench --site bpt.localhost execute bpt.replikasi.salinan._check_alokasi`. Rolled back: `_commit_semu` turns
	the push's commit into a savepoint; a fake client records what would be sent. Asserts Alokasi Tabung and the
	touched tables are unchanged afterwards."""
	from bpt import alokasi
	from bpt.replikasi import konfig_uji

	assert frappe.db.count(alokasi.DT), "no Alokasi Tabung row: run bpt.setup.seed_demo first"
	awal, jejak = _hitung(), alokasi._jejak()
	try:
		with konfig_uji(bpt_mode="salinan"), _commit_semu():
			_cek_alokasi()
		with konfig_uji(bpt_mode="sumber"):
			try:
				dorong_alokasi(_KlienAlokasi())
				raise AssertionError("dorong_alokasi ran outside mode salinan")
			except frappe.ValidationError:
				frappe.clear_messages()
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_cache(doctype=alokasi.DT)
	assert _hitung() == awal, f"the check left rows behind: {awal} -> {_hitung()}"
	assert alokasi._jejak() == jejak, "the check left Alokasi Tabung changed"
	print("ok")


def _cek_alokasi():
	from bpt import alokasi

	DT = alokasi.DT
	KUNCI = {"plant_floor", "alokasi_harian", "annealing", "diubah"}
	hari = frappe.utils.getdate(frappe.utils.nowdate())
	tertaut = f"select count(*) from `tab{DT}` where ifnull(`plant_floor`, '') != ''"
	semua = frappe.db.sql(tertaut)[0][0]
	assert 2 <= semua < frappe.db.count(DT), (
		"want linked and registered Alokasi rows: run bpt.setup.seed_demo first"
	)

	def kirim(klien):
		return [b for k in klien.kiriman for b in k]

	# 1. never pushed (or a new day): every row of a BPT with records, by Plant Floor, never a registered BPT's
	tulis_status({"alokasi_terkirim": None, "alokasi_penuh": None, "alasan": ""})
	k = _KlienAlokasi()
	h = dorong_alokasi(k)
	b = kirim(k)
	assert len(b) == semua and h.penuh and h.diterima == semua, (len(b), semua, h)
	assert all(set(x) == KUNCI for x in b), "a pushed row has other keys"
	assert all(type(x["alokasi_harian"]) is int and x["annealing"] in (0, 1) for x in b)
	pf = dict(
		frappe.db.sql(
			f"select `plant_floor`, `modified` from `tab{DT}` where ifnull(`plant_floor`, '') != ''"
		)
	)
	assert {x["plant_floor"] for x in b} == set(pf), "the push is not exactly the linked rows"
	assert all(frappe.utils.get_datetime(x["diubah"]) == pf[x["plant_floor"]] for x in b), (
		"diubah is not modified"
	)
	s = _status()
	assert frappe.utils.get_datetime(s.alokasi_terkirim) == max(pf.values()), (
		s.alokasi_terkirim,
		max(pf.values()),
	)
	assert frappe.utils.getdate(s.alokasi_penuh) == hari, s.alokasi_penuh

	# 2. nothing changed since: nothing sent, no call
	k = _KlienAlokasi()
	h = dorong_alokasi(k)
	assert k.kiriman == [] and h.dikirim == 0, (k.kiriman, h)

	# a registered BPT's row edited on the copy is never pushed
	daftar = frappe.db.get_value(DT, {"plant_floor": ("is", "not set")}, "name", order_by="name")
	reg = frappe.get_doc(DT, daftar)
	reg.alokasi_harian = (reg.alokasi_harian or 0) + 50
	reg.save(ignore_permissions=True)
	k = _KlienAlokasi()
	dorong_alokasi(k)
	assert k.kiriman == [], f"a registered BPT's figures left the copy: {k.kiriman}"

	# 3. Pertamina edits one linked row on the copy: exactly that row goes, by its Plant Floor
	nama = frappe.db.get_value(DT, {"plant_floor": ("is", "set")}, "name", order_by="name")
	doc = frappe.get_doc(DT, nama)
	doc.alokasi_harian = (doc.alokasi_harian or 0) + 50
	doc.annealing = 1 - (doc.annealing or 0)
	doc.save(ignore_permissions=True)
	doc.reload()
	k = _KlienAlokasi()
	dorong_alokasi(k)
	satu = {
		"plant_floor": doc.plant_floor,
		"alokasi_harian": doc.alokasi_harian,
		"annealing": doc.annealing,
		"diubah": str(doc.modified),
	}
	assert kirim(k) == [satu], kirim(k)
	assert frappe.utils.get_datetime(_status().alokasi_terkirim) == frappe.utils.get_datetime(doc.modified)

	# 4. the cloud failing or answering nonsense: raises, the watermark stays, the same row goes next time
	terkirim = _status().alokasi_terkirim
	doc.alokasi_harian += 50
	doc.save(ignore_permissions=True)
	for jawab, galat in (
		(requests.ConnectionError("x"), requests.ConnectionError),
		(GagalSumber(417, "parameter"), GagalSumber),
		(lambda baris: {"versi": 1, "diterima": True, "lewat": 0, "tidak_ada": []}, GagalSumber),
		(lambda baris: {"versi": 1, "diterima": 1, "lewat": 0, "tidak_ada": ["x"] * 51}, GagalSumber),
		(lambda baris: {"versi": 1, "lewat": 0, "tidak_ada": []}, GagalSumber),
	):
		k = _KlienAlokasi(jawab)
		try:
			dorong_alokasi(k)
			raise AssertionError(f"{jawab!r} was taken as a success")
		except galat:
			pass
		assert _status().alokasi_terkirim == terkirim, "the watermark moved on a failed push"
		assert [x["plant_floor"] for x in kirim(k)] == [doc.plant_floor], kirim(k)
	k = _KlienAlokasi()
	dorong_alokasi(k)
	assert [x["plant_floor"] for x in kirim(k)] == [doc.plant_floor], (
		"the row was not sent again after the failure"
	)

	# 5. rows the cloud would refuse (and so fail the whole call every round) are left out, the rest still go:
	# a figure past the cap and a Plant Floor link with a control character (both written past the controller), a
	# modified past the cloud's 5-minute window (the clock was set back), a second row of the same BPT
	lain = frappe.get_all(
		DT,
		filters={"plant_floor": ("is", "set"), "name": ("!=", nama)},
		pluck="name",
		order_by="name",
		limit=3,
	)
	assert len(lain) == 3, "want four linked Alokasi rows: run bpt.setup.seed_demo first"
	frappe.db.set_value("Alokasi Tabung", lain[0], "alokasi_harian", alokasi.ALOKASI_MAKS + 1)
	pf_lain = frappe.db.get_value(DT, lain[1], "plant_floor")
	frappe.db.set_value("Alokasi Tabung", lain[1], "plant_floor", "Rusak\x01")
	depan = frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=10)
	frappe.db.set_value("Alokasi Tabung", lain[2], "modified", depan, update_modified=False)
	doc.alokasi_harian += 50
	doc.save(ignore_permissions=True)
	dua = frappe.get_doc(
		{"doctype": DT, "bpt": "Cek Alokasi Ganda", "mor": doc.mor, "plant_floor": doc.plant_floor}
	)
	dua.insert(ignore_permissions=True)  # a second row of the same BPT, newer: it wins, doc's row is counted
	k = _KlienAlokasi()
	h = dorong_alokasi(k)
	assert [x["plant_floor"] for x in kirim(k)] == [doc.plant_floor], (kirim(k), h)
	assert kirim(k)[0]["diubah"] == str(frappe.db.get_value(DT, dua.name, "modified")), (
		"the older duplicate went"
	)
	assert h.tidak_sah == 4, h
	frappe.db.delete(DT, {"name": dua.name})
	frappe.db.set_value(
		"Alokasi Tabung", lain[2], "modified", frappe.utils.now_datetime(), update_modified=False
	)
	frappe.db.set_value("Alokasi Tabung", lain[1], "plant_floor", pf_lain)

	# 6. a Plant Floor the cloud lacks: visible as alasan alokasi-tidak-ada, kept by the puller's success, cleared
	# by a full push that finds every BPT
	k = _KlienAlokasi(
		lambda baris: {"versi": 1, "diterima": 0, "lewat": 0, "tidak_ada": [baris[0]["plant_floor"]]}
	)
	tulis_status({"alokasi_penuh": frappe.utils.add_days(hari, -1)})
	h = dorong_alokasi(k)
	assert h.tidak_ada == 1 and _status().alasan == ALASAN_TIDAK_ADA, (h, _status().alasan)
	k = _KlienAlokasi()
	dorong_alokasi(k)  # a delta push with nothing missing does not clear it
	assert _status().alasan == ALASAN_TIDAK_ADA
	tulis_status({"alokasi_penuh": frappe.utils.add_days(hari, -1)})
	h = dorong_alokasi(_KlienAlokasi())
	assert h.penuh and _status().alasan in (None, ""), _status().alasan

	# 7. yesterday's full push: every linked row again (one is still past the cap)
	tulis_status({"alokasi_penuh": frappe.utils.add_days(hari, -1)})
	k = _KlienAlokasi()
	h = dorong_alokasi(k)
	assert len(kirim(k)) == semua - 1 and h.penuh and h.tidak_sah == 1, (len(kirim(k)), semua, h)
	assert frappe.utils.getdate(_status().alokasi_penuh) == hari

	# 8. split by rows (ALOKASI_BARIS) and by bytes as Klien encodes them (ASCII-escaped JSON)
	lama = sumber.ALOKASI_BARIS
	sumber.ALOKASI_BARIS = 3
	try:
		tulis_status({"alokasi_penuh": None})
		k = _KlienAlokasi()
		dorong_alokasi(k)
		n = [len(x) for x in k.kiriman]
		assert len(n) == -(-(semua - 1) // 3) and max(n) == 3 and sum(n) == semua - 1, n
	finally:
		sumber.ALOKASI_BARIS = lama
	baris_berat = [
		{"plant_floor": "Ä" * 140, "alokasi_harian": 1, "annealing": 0, "diubah": "2026-10-27 10:00:00"}
	] * 1000
	potong = _potong_alokasi(baris_berat)
	assert len(potong) > 1 and sum(map(len, potong)) == 1000, [len(p) for p in potong]
	assert all(len(json.dumps(p)) <= sumber.ALOKASI_BYTE for p in potong), "a call over the byte cap"
	assert all(len(p) <= sumber.ALOKASI_BARIS for p in potong)


# --- self-check: the SPK push -------------------------------------------------------------------------------------


class _KlienSpk:
	"""A fake cloud for `dorong_spk`: records every `spk` call as (rows, berkas, berkas_untuk). By default it answers
	like `sumber.spk`: a name it holds (`ada`) `lewat`, a new one sent with its file `baru` (the file must hash to
	the row's sidik), else `perlu_berkas`. `jawab` (a callable(rows, berkas, untuk) or an exception) overrides."""

	def __init__(self, ada=()):
		self.kiriman = []
		self.ada = set(ada)
		self.jawab = None

	def spk(self, baris, berkas=None, berkas_untuk=None):
		import hashlib

		self.kiriman.append((baris, berkas, berkas_untuk))
		if isinstance(self.jawab, BaseException):
			raise self.jawab
		if self.jawab is not None:
			return self.jawab(baris, berkas, berkas_untuk)
		hasil = {}
		for b in baris:
			n = b["name"]
			if n in self.ada:
				hasil[n] = "lewat"
			elif berkas is not None and berkas_untuk == n:
				assert hashlib.sha256(berkas).hexdigest() == b["sidik"], "a file that is not the row's"
				self.ada.add(n)
				hasil[n] = "baru"
			else:
				hasil[n] = "perlu_berkas"
		return {"versi": sumber.VERSI, "id": "cek", "hasil": hasil}

	def baris(self, nama=None) -> list:
		"""Rows of the metadata calls (no file), only `nama` when given."""
		return [b for r, f, _u in self.kiriman if f is None for b in r if nama is None or b["name"] in nama]

	def berkas(self) -> list:
		"""(name, bytes) of every file call."""
		return [(u, f) for _r, f, u in self.kiriman if f is not None]


def _check_spk():
	"""`bench --site bpt.localhost execute bpt.replikasi.salinan._check_spk` (needs seed_demo). Rolled back:
	`_commit_semu` turns the push's commit into a savepoint, a fake client stands in for the cloud; the files the
	check uploads are removed from disk afterwards. Asserts the SPK, File and touched tables' counts are unchanged."""
	from bpt import spk
	from bpt.replikasi import konfig_uji

	assert frappe.db.count("Alokasi Tabung", {"plant_floor": ("is", "set")}) >= 2, "run bpt.setup.seed_demo first"
	awal = (_hitung(), frappe.db.count(spk.DT), frappe.db.count("File"))
	jalur = []  # files written to disk by the check
	try:
		with konfig_uji(bpt_mode="salinan"), _commit_semu():
			_cek_spk(jalur)
		with konfig_uji(bpt_mode="sumber"):
			try:
				dorong_spk(_KlienSpk())
				raise AssertionError("dorong_spk ran outside mode salinan")
			except frappe.ValidationError:
				frappe.clear_messages()
	finally:
		frappe.set_user("Administrator")
		frappe.flags.bpt_replikasi = False
		frappe.db.rollback()
		for url, p in jalur:
			if not frappe.db.exists("File", {"file_url": url}) and os.path.exists(p):
				os.remove(p)
	akhir = (_hitung(), frappe.db.count(spk.DT), frappe.db.count("File"))
	assert akhir == awal, f"the check left rows behind: {awal} -> {akhir}"
	print("ok")


def _cek_spk(jalur: list):
	import hashlib
	from datetime import timedelta
	from unittest.mock import patch

	from bpt import spk

	DT = spk.DT
	KUNCI = {"name", "plant_floor", "sidik", "diubah", *spk.KIRIM}
	hari = frappe.utils.getdate(frappe.utils.nowdate())
	al = frappe.get_all(
		"Alokasi Tabung", filters={"plant_floor": ("is", "set")}, pluck="name", order_by="name", limit=2
	)
	dasar = frappe.utils.now_datetime() + timedelta(seconds=60)
	# SPKs already here that the push reads: the fake cloud holds them
	lain = set(frappe.get_all(DT, filters={"plant_floor": ("is", "set")}, pluck="name"))
	k = _KlienSpk(ada=lain)

	def stempel(nama, detik):
		"""`modified` = dasar + detik: after every row already here, inside the cloud's 300 s window."""
		frappe.db.set_value(DT, nama, "modified", dasar + timedelta(seconds=detik), update_modified=False)
		return frappe.db.get_value(DT, nama, "modified")

	def buat(i, detik, **lain_nilai):
		isi = spk.pdf_contoh(f"cek-salinan-spk-{i}-{frappe.generate_hash()}")
		f = frappe.get_doc({"doctype": "File", "file_name": f"cek-spk-{i}.pdf", "content": isi, "is_private": 1})
		f.insert(ignore_permissions=True)
		jalur.append((f.file_url, f.get_full_path()))
		d = frappe.get_doc(
			{
				"doctype": DT,
				"alokasi": al[i % 2],
				"nomor": f"CEK/SALINAN/{i}",
				"tanggal": "2026-11-01",
				"berlaku_dari": "2026-11-01",
				"berlaku_sampai": "2027-10-31",
				"berkas": f.file_url,
				**lain_nilai,
			}
		).insert(ignore_permissions=True)
		assert d.sidik == hashlib.sha256(isi).hexdigest()
		stempel(d.name, detik)
		return d.name, isi

	def dorong(**kw):
		k.kiriman = []
		return dorong_spk(k, **kw)

	def terkirim():
		return frappe.utils.get_datetime(_status().spk_terkirim) if _status().spk_terkirim else None

	asli_putaran = globals()["SPK_BERKAS_PUTARAN"]
	asli_baris = sumber.SPK_BARIS
	globals()["SPK_BERKAS_PUTARAN"] = 2  # three new SPKs: one waits for the next round
	try:
		(s1, isi1), (s2, isi2), (s3, isi3) = buat(1, 10), buat(2, 20, keterangan=None), buat(3, 30)
		saya = {s1, s2, s3}

		# 1. never pushed: every row once, exactly the wire shape; the files of the new ones, at most 2 a round, and
		# the watermark stays below the row still waiting
		tulis_status({"spk_terkirim": None, "spk_penuh": None})
		h = dorong()
		b = k.baris()
		assert {x["name"] for x in b} >= saya and all(set(x) == KUNCI for x in b), b
		assert len(b) == len({x["name"] for x in b}), "a row sent twice in one round"
		r2 = next(x for x in b if x["name"] == s2)
		m2 = frappe.db.get_value(DT, s2, "modified")
		assert r2["diubah"] == str(m2) and r2["keterangan"] == "" and r2["alasan_batal"] == "", r2
		assert (r2["tanggal"], r2["dibatalkan"], r2["sidik"]) == ("2026-11-01", 0, hashlib.sha256(isi2).hexdigest())
		assert sumber.baris_spk_sah(r2, sumber.batas_depan()), "a pushed row the cloud would refuse"
		assert k.berkas() == [(s1, isi1), (s2, isi2)], [u for u, _ in k.berkas()]
		assert all(len(r) == 1 for r, f, _u in k.kiriman if f is not None), "a file call with other rows"
		assert h.berkas == 2 and h.penuh and h.perlu_berkas == 3 and h.baru == 2, h
		assert terkirim() == m2, (terkirim(), m2)
		assert frappe.utils.getdate(_status().spk_penuh) == hari

		# 2. the next round: the waiting row again, now with its file
		h = dorong()
		assert [x["name"] for x in k.baris()] == [s3] and k.berkas() == [(s3, isi3)], k.kiriman
		assert terkirim() == frappe.db.get_value(DT, s3, "modified") and not h.penuh

		# 3. nothing changed: no call
		dorong()
		assert k.kiriman == [], k.kiriman

		# 4. an edit: exactly that row, metadata only
		doc = frappe.get_doc(DT, s1)
		doc.keterangan = "Diubah di salinan"
		doc.save(ignore_permissions=True)
		m1 = stempel(s1, 40)
		dorong()
		assert [x["name"] for x in k.baris()] == [s1] and k.berkas() == [], k.kiriman
		assert k.baris()[0]["keterangan"] == "Diubah di salinan" and terkirim() == m1

		# 5. the cloud failing or answering nonsense: raises, the watermark stays, the same row goes next time
		m2 = stempel(s2, 50)
		for jawab, galat in (
			(requests.ConnectionError("x"), requests.ConnectionError),
			(GagalSumber(417, "parameter"), GagalSumber),
			(lambda r, f, u: {"versi": 1, "hasil": {}}, GagalSumber),
			(lambda r, f, u: {"versi": 1, "hasil": {s2: "aneh"}}, GagalSumber),
			(lambda r, f, u: {"versi": 1, "hasil": {s2: "lewat", "SPK-2099-00001": "lewat"}}, GagalSumber),
			(lambda r, f, u: {"versi": 1, "hasil": [s2]}, GagalSumber),
			(lambda r, f, u: {"versi": 1}, GagalSumber),
		):
			k.jawab = jawab
			try:
				dorong()
				raise AssertionError(f"{jawab!r} was taken as a success")
			except galat:
				pass
			assert terkirim() == m1, "the watermark moved on a failed push"
			assert [x["name"] for x in k.baris()] == [s2], k.kiriman
		k.jawab = None
		dorong()
		assert [x["name"] for x in k.baris()] == [s2] and terkirim() == m2

		# 6. a row the cloud would refuse (written past the controller) is left out, counted, and passed over
		frappe.db.set_value(DT, s3, "nomor", "<b>x</b>", update_modified=False)
		stempel(s3, 60)
		m1 = stempel(s1, 70)
		h = dorong()
		assert [x["name"] for x in k.baris()] == [s1] and h.tidak_sah == 1 and terkirim() == m1, (k.kiriman, h)
		frappe.db.set_value(DT, s3, "nomor", "CEK/SALINAN/3", update_modified=False)
		stempel(s3, 80)

		# 7. a file that changed on the copy (its sidik no longer matches): counted, no file call, passed over
		s4, isi4 = buat(4, 90)
		sidik4 = frappe.db.get_value(DT, s4, "sidik")
		frappe.db.set_value(DT, s4, "sidik", "0" * 64, update_modified=False)
		h = dorong()
		assert [x["name"] for x in k.baris()] == [s3, s4] and k.berkas() == [], k.kiriman
		assert h.tidak_sah == 1 and terkirim() == frappe.db.get_value(DT, s4, "modified"), h
		m4_lama = terkirim()

		# 8. two rows with the same `modified`, the first done and the second still waiting: the watermark stays
		# below both, so the waiting one goes again (a watermark at their stamp would skip it for good)
		frappe.db.set_value(DT, s4, "sidik", sidik4, update_modified=False)
		m4 = stempel(s4, 100)
		s5, isi5 = buat(5, 100)
		assert s4 < s5 and frappe.db.get_value(DT, s5, "modified") == m4
		k.ada.add(s4)
		k.jawab = lambda r, f, u: {
			"versi": 1,
			"hasil": {x["name"]: "lewat" if x["name"] in k.ada else "perlu_berkas" for x in r},
		}
		h = dorong()
		assert [x["name"] for x in k.baris()] == [s4, s5] and k.berkas() == [(s5, isi5)], k.kiriman
		assert terkirim() == m4_lama, (terkirim(), m4_lama)
		k.jawab = None
		dorong()
		assert k.berkas() == [(s5, isi5)] and terkirim() == m4, k.kiriman

		# 9. past the round's deadline: no call starts, nothing moves
		stempel(s1, 110)
		h = dorong(tenggat=time.monotonic() - 1)
		assert k.kiriman == [] and terkirim() == m4 and h.panggil == 0, (k.kiriman, h)
		dorong()
		assert [x["name"] for x in k.baris()] == [s1]

		# 9b. the cloud refuses one row (it holds that SPK with another file): tolak, counted tidak_sah, audited,
		# and passed over, so it never blocks the later rows
		m1 = stempel(s1, 115)
		k.jawab = lambda r, f, u: {"versi": 1, "hasil": {x["name"]: "tolak" for x in r}}
		with patch.object(replikasi, "audit") as audit:
			h = dorong()
		assert [x["name"] for x in k.baris()] == [s1] and terkirim() == m1, (k.kiriman, terkirim())
		assert h.tolak == 1 and h.tidak_sah == 1, h
		assert any(c.kwargs.get("hasil") == "tolak" and c.kwargs.get("spk") == s1 for c in audit.call_args_list)
		k.jawab = None
		dorong()
		assert k.kiriman == [], "a refused row went again before the daily full push"

		# 10. split by rows (SPK_BARIS); a full push once the day changed
		sumber.SPK_BARIS = 2
		tulis_status({"spk_penuh": frappe.utils.add_days(hari, -1)})
		h = dorong()
		n = [len(r) for r, f, _u in k.kiriman if f is None]
		assert h.penuh and max(n) <= 2 and sum(n) == len(lain) + 5 - h.tidak_sah, (n, h)
		assert frappe.utils.getdate(_status().spk_penuh) == hari
		sumber.SPK_BARIS = asli_baris

		# 11. a full push in which the oldest row waits: the watermark starts over (None), never past it
		tulis_status({"spk_penuh": None})
		k.jawab = lambda r, f, u: {"versi": 1, "hasil": {x["name"]: "perlu_berkas" for x in r}}
		dorong()
		t = terkirim()
		pertama = min(frappe.db.get_value(DT, n, "modified") for n in (s1, s2, s3, s4, s5))
		# None when the oldest row waits; an older SPK already here whose file is gone locally is passed over
		assert t is None if not lain else (t is None or t < pertama), (t, pertama)
		k.jawab = None

		# 12. the answer's shape
		assert _jawaban_spk({"hasil": {"a": "baru", "b": "tidak_ada"}}, ["a", "b"])
		for salah in ({}, {"hasil": None}, {"hasil": {"a": "baru"}}, {"hasil": {"a": "baru", "b": "x"}}):
			assert not _jawaban_spk(salah, ["a", "b"]), salah
	finally:
		globals()["SPK_BERKAS_PUTARAN"] = asli_putaran
		sumber.SPK_BARIS = asli_baris
