"""Reconciliation of the on-prem copy against the cloud (design: docs/superpowers/specs/
2026-10-23-bpt-onprem-cloud-design.md, §6.4). This part is the cloud's: content hashes per partition, served by
`sumber.ringkasan`/`daftar`/`ambil`; the on-prem matcher comes in P3 Task 7.

The change log misses what skips doc_events outside `bpt/**` (ERPNext's Job Card sets Workstation status with
`db.set_value`), a lost page, or a hand edit. So the copy compares content, not `modified`: every sent column
(`skema.kolom()`) of every row counts, and a value changed without touching `modified` still shows.

Why the hash is computed in MariaDB: both sides run the same SQL over the same column list on the same engine, so the
same row gives the same bytes and the same hash (no Python formatting of dates, decimals or NULLs to keep in step);
no row is pulled into Python, so a summary of 600 BPTs is a few grouped scans, not millions of dicts.

The formulas, which both sides must match exactly:
- row hash = `CAST(CONV(LEFT(MD5(CONCAT_WS(0x1f, IFNULL(c1, ''), IFNULL(c2, ''), ...)), 16), 16, 10) AS UNSIGNED)`,
  the columns in `skema.kolom()` order (IFNULL: CONCAT_WS skips NULLs, so NULL, '' would otherwise hash like '').
  Numeric columns are NOT NULL DEFAULT 0, so `simpan` storing None as 0 never makes a difference.
- a child row (Jejak Proses Tabung) hashes `skema.kolom(child)` plus `parent`, and is XORed into its parent's hash.
- partition hash = `BIT_XOR` of its rows' hashes (children included), so row order does not matter; written as 16
  hex digits. A partition is `[jumlah, hash]`, `jumlah` counting parent rows.
- partitions (`PARTISI`): one total `""` for Workstation Type and Plant Floor; per BPT `"<plant_floor>"` for
  Workstation; per bucket `"<MOD(CRC32(name), EMBER)>"` for Tabung LPG (MariaDB's CRC32 of the name, EMBER = 64); per BPT
  and day `"<plant_floor>|<YYYY-MM-DD>"` for Retest Tabung. A NULL plant_floor counts as "".
"""

import re
import time
from datetime import date

import frappe

from bpt.replikasi import skema

EMBER = 64
PARTISI = {
	"Workstation Type": None,
	"Plant Floor": None,
	"Workstation": "plant_floor",
	"Tabung LPG": "ember",
	"Retest Tabung": "plant_floor,tanggal",
}
DAFTAR_MAKS = 5000  # most rows one daftar answers; the copy asks for a larger partition in no other way
PANJANG_NAMA = 140  # Frappe's name column (varchar(140))
JATAH_MAKS = 30.0  # seconds: the most one statement may run inside a budget (`tenggat`)


class PartisiBesar(frappe.ValidationError):
	"""A partition over DAFTAR_MAKS rows (the endpoint answers it apart from a bad parameter)."""


class WaktuHabis(Exception):
	"""The request's time budget ran out before the next query."""


def _jatah(tenggat: float | None) -> None:
	"""Before each query of a budgeted call: refuse once `tenggat` (time.monotonic()) has passed, else let the next
	statement run at most what is left (at least 1 s, at most JATAH_MAKS). max_statement_time is per statement, so
	without this the six grouped scans of one ringkasan could hold the database 6 x 30 s, past gunicorn's timeout.
	The caller (`sumber._batas_waktu`) puts the connection's own value back."""
	if tenggat is None:
		return
	sisa = tenggat - time.monotonic()
	if sisa <= 0:
		raise WaktuHabis
	frappe.db.sql("set session max_statement_time = %s", (min(JATAH_MAKS, max(1.0, sisa)),))


_TANGGAL = re.compile(r"\d{4}-\d{2}-\d{2}")


def _hash(doctype: str, alias: str) -> str:
	"""The row hash expression. Column names only from `skema.kolom()`, backticked; a child adds `parent`."""
	kol = skema.kolom(doctype) + (("parent",) if doctype in skema.ANAK else ())
	isi = ", ".join(f"ifnull({alias}.`{k}`, '')" for k in kol)
	return f"cast(conv(left(md5(concat_ws(0x1f, {isi})), 16), 16, 10) as unsigned)"


def _kunci(doctype: str) -> str:
	"""The partition key expression over the parent alias `a`."""
	jenis = PARTISI[doctype]
	if jenis is None:
		return "''"
	if jenis == "ember":
		return f"mod(crc32(a.`name`), {EMBER})"
	if jenis == "plant_floor":
		return "ifnull(a.`plant_floor`, '')"
	return "concat(ifnull(a.`plant_floor`, ''), '|', ifnull(a.`tanggal`, ''))"


def urai(doctype: str, partisi: str) -> tuple[str, tuple]:
	"""The WHERE (over alias `a`) and parameters of one partition, or ValueError when `doctype` is not replicated or
	`partisi` is not the shape of that DocType's key. Input never reaches the SQL text, only `%s`."""
	if not isinstance(doctype, str) or doctype not in PARTISI or not isinstance(partisi, str):
		raise ValueError("doctype")
	jenis = PARTISI[doctype]
	if jenis is None:
		if partisi != "":
			raise ValueError("partisi")
		return "1=1", ()
	if jenis == "ember":
		if not partisi.isascii() or not partisi.isdigit() or not 0 <= int(partisi) < EMBER:
			raise ValueError("partisi")
		return f"mod(crc32(a.`name`), {EMBER}) = %s", (int(partisi),)
	if jenis == "plant_floor":
		bpt, hari = partisi, None
	else:
		bpt, pisah, hari = partisi.rpartition("|")
		if not pisah or not _TANGGAL.fullmatch(hari):
			raise ValueError("partisi")
		hari = date.fromisoformat(hari)  # ValueError on 2026-02-30
	if len(bpt) > PANJANG_NAMA:
		raise ValueError("partisi")
	# "" stands for a NULL or empty plant_floor (the key's IFNULL); a real one uses the index
	where = "a.`plant_floor` = %s" if bpt else "ifnull(a.`plant_floor`, '') = %s"
	if hari is None:
		return where, (bpt,)
	return f"{where} and a.`tanggal` = %s", (bpt, hari)


def _anak(doctype: str) -> list[tuple[str, str]]:
	return list(skema.REPLIKA[doctype].get("anak", {}).items())


def ringkasan(dari: date, sampai: date, tenggat: float | None = None) -> dict[str, dict[str, list]]:
	"""Per replicated DocType, partition key -> `[jumlah, hash_hex16]`. Retest Tabung only for `tanggal` in
	`[dari, sampai]`; the other DocTypes always whole. A total-only DocType always has its "" key, [0, "0"*16] when
	empty, so an empty cloud reads as empty, not as missing. `tenggat`: see `_jatah`."""
	hasil = {}
	for dt in skema.REPLIKA:
		if dt == "Retest Tabung":
			where, param = "a.`tanggal` between %s and %s", (dari, sampai)
		else:
			where, param = "1=1", ()
		kunci = _kunci(dt)
		per: dict[str, list] = {}
		_jatah(tenggat)
		for k, n, h in frappe.db.sql(
			f"select {kunci} as k, count(*), bit_xor({_hash(dt, 'a')}) from `tab{dt}` a where {where} group by k",
			param,
		):
			per[str(k)] = [int(n), int(h)]
		for fieldname, dt_anak in _anak(dt):
			_jatah(tenggat)
			for k, h in frappe.db.sql(
				f"select {kunci} as k, bit_xor({_hash(dt_anak, 'j')}) from `tab{dt}` a join `tab{dt_anak}` j "
				f"on j.`parent` = a.`name` and j.`parenttype` = %s and j.`parentfield` = %s where {where} group by k",
				(dt, fieldname, *param),
			):
				per.setdefault(str(k), [0, 0])[1] ^= int(h)
		if PARTISI[dt] is None:
			per.setdefault("", [0, 0])
		hasil[dt] = {k: [n, f"{h:016x}"] for k, (n, h) in per.items()}
	return hasil


def daftar(doctype: str, partisi: str, tenggat: float | None = None) -> dict[str, str]:
	"""Name -> row hash (children XORed in) of one partition, at most DAFTAR_MAKS rows, else PartisiBesar.
	A broken `doctype`/`partisi` is a plain ValidationError. `tenggat`: see `_jatah`."""
	try:
		where, param = urai(doctype, partisi)
	except ValueError:
		frappe.throw("Parameter tidak valid.", frappe.ValidationError)
	_jatah(tenggat)
	baris = frappe.db.sql(
		f"select a.`name`, {_hash(doctype, 'a')} from `tab{doctype}` a where {where} order by a.`name` limit %s",
		(*param, DAFTAR_MAKS + 1),
	)
	if len(baris) > DAFTAR_MAKS:
		frappe.throw(f"Partisi lebih dari {DAFTAR_MAKS} baris.", PartisiBesar)
	hash_ = {n: int(h) for n, h in baris}
	for fieldname, dt_anak in _anak(doctype):
		_jatah(tenggat)
		for n, h in frappe.db.sql(
			f"select a.`name`, bit_xor({_hash(dt_anak, 'j')}) from `tab{doctype}` a join `tab{dt_anak}` j "
			f"on j.`parent` = a.`name` and j.`parenttype` = %s and j.`parentfield` = %s where {where} "
			"group by a.`name`",
			(doctype, fieldname, *param),
		):
			if n in hash_:
				hash_[n] ^= int(h)
	return {n: f"{h:016x}" for n, h in hash_.items()}


def _check():
	"""Self-check, rolled back: `bench --site bpt.localhost execute bpt.replikasi.cocok._check`. Needs seed_demo."""
	global DAFTAR_MAKS

	assert set(PARTISI) == set(skema.REPLIKA), (
		f"PARTISI must cover exactly REPLIKA: {set(PARTISI) ^ set(skema.REPLIKA)}"
	)
	h = frappe.db.sql("select max(`tanggal`) from `tabRetest Tabung`")[0][0]
	assert h, "run bpt.setup.seed_demo first"
	try:
		r1 = ringkasan(h, h)
		assert set(r1) == set(skema.REPLIKA), r1.keys()
		rt = r1["Retest Tabung"]
		assert rt and all(k.endswith(f"|{h.isoformat()}") for k in rt), (
			f"partitions outside {h}: {list(rt)[:3]}"
		)
		assert sum(n for n, _ in rt.values()) == frappe.db.count("Retest Tabung", {"tanggal": h})
		assert sum(n for n, _ in r1["Tabung LPG"].values()) == frappe.db.count("Tabung LPG")
		assert all(0 <= int(k) < EMBER for k in r1["Tabung LPG"]), "an ember outside 0..63"
		assert set(r1["Plant Floor"]) == {""} and set(r1["Workstation Type"]) == {""}
		assert all(len(x) == 16 for p in r1.values() for _, x in p.values())

		nama, pf, cat = frappe.db.sql(
			"select `name`, `plant_floor`, `tebal_cat` from `tabRetest Tabung` where `tanggal` = %s order by `name` "
			"limit 1",
			h,
		)[0]
		kunci = f"{pf or ''}|{h.isoformat()}"
		modified = frappe.db.get_value("Retest Tabung", nama, "modified")
		# a raw write that leaves `modified` alone (what the change log misses) must still change the hash
		frappe.db.sql(
			"update `tabRetest Tabung` set `tebal_cat` = %s where `name` = %s", ((cat or 0) + 7, nama)
		)
		assert frappe.db.get_value("Retest Tabung", nama, "modified") == modified
		r2 = ringkasan(h, h)
		assert r2["Retest Tabung"][kunci] != rt[kunci], "tebal_cat changed but the partition hash did not"
		assert r2["Retest Tabung"][kunci][0] == rt[kunci][0]
		lain = {k: v for k, v in r2["Retest Tabung"].items() if k != kunci}
		assert lain == {k: v for k, v in rt.items() if k != kunci}, "another partition's hash moved"
		assert {k: v for k, v in r2.items() if k != "Retest Tabung"} == {
			k: v for k, v in r1.items() if k != "Retest Tabung"
		}

		d1 = daftar("Retest Tabung", kunci)
		semua = set(frappe.get_all("Retest Tabung", filters={"tanggal": h, "plant_floor": pf}, pluck="name"))
		assert set(d1) == semua, f"daftar names differ: {len(set(d1) ^ semua)}"

		frappe.db.sql("update `tabRetest Tabung` set `tebal_cat` = %s where `name` = %s", (cat, nama))
		assert ringkasan(h, h) == r1, "the original value did not give the original hash back"
		d0 = daftar("Retest Tabung", kunci)
		assert d0[nama] != d1[nama] and {k: v for k, v in d0.items() if k != nama} == {
			k: v for k, v in d1.items() if k != nama
		}, "daftar: only the changed row's hash may differ"

		# a child row's change moves its parent's hash
		j, hasil_j = frappe.db.sql(
			"select `name`, `hasil` from `tabJejak Proses Tabung` where `parent` = %s order by `idx` limit 1",
			nama,
		)[0]
		frappe.db.sql(
			"update `tabJejak Proses Tabung` set `hasil` = %s where `name` = %s", ((hasil_j or "") + "x", j)
		)
		assert ringkasan(h, h)["Retest Tabung"][kunci] != rt[kunci], (
			"a Jejak change did not move the partition"
		)
		assert daftar("Retest Tabung", kunci)[nama] != d0[nama], (
			"a Jejak change did not move its parent's hash"
		)

		# other doctypes and the shapes of their keys
		ws = daftar("Workstation", pf or "")
		assert len(ws) == frappe.db.count("Workstation", {"plant_floor": pf}) and ws
		e = next(iter(r1["Tabung LPG"]))
		assert len(daftar("Tabung LPG", e)) == r1["Tabung LPG"][e][0]
		assert len(daftar("Plant Floor", "")) == frappe.db.count("Plant Floor")
		for dt, p in (
			("User", ""),
			("Jejak Proses Tabung", ""),
			("Plant Floor", "x"),
			("Tabung LPG", "64"),
			("Tabung LPG", "-1"),
			("Tabung LPG", "1 or 1=1"),
			("Tabung LPG", "\u0661"),  # a digit to str.isdigit, not to int()
			("Retest Tabung", pf or ""),
			("Retest Tabung", f"{pf}|2026-02-30"),
			("Retest Tabung", f"{pf}|{h.isoformat()}' or '1'='1"),
			("Workstation", "x" * 141),
			("Workstation", None),
		):
			try:
				daftar(dt, p)
			except PartisiBesar:
				raise AssertionError(f"daftar({dt!r}, {p!r}): a bad parameter is not PartisiBesar") from None
			except frappe.ValidationError:
				frappe.clear_messages()
				continue
			raise AssertionError(f"daftar({dt!r}, {p!r}) must raise ValidationError")

		for f in (lambda t: ringkasan(h, h, t), lambda t: daftar("Retest Tabung", kunci, t)):
			try:
				f(time.monotonic() - 1)
				raise AssertionError("a passed tenggat must raise WaktuHabis")
			except WaktuHabis:
				pass

		lama = DAFTAR_MAKS
		DAFTAR_MAKS = 3
		try:
			daftar("Retest Tabung", kunci)
			raise AssertionError("daftar over DAFTAR_MAKS must raise PartisiBesar")
		except PartisiBesar:
			frappe.clear_messages()
		finally:
			DAFTAR_MAKS = lama
	finally:
		frappe.db.rollback()
	return "ok"


# --- the on-prem matcher (P3 Task 7, §6.4, T16) -------------------------------------------------------------------
# Nothing here is whitelisted: the scheduler (`malam` daily, `penuh` weekly) and `bench execute` are the callers.

AMBIL_POTONGAN = 100  # names per `ambil`: they go in a GET query string, and nginx's header buffer is 8 KB
HARI_MALAM = 35  # days of Retest Tabung the nightly run compares
DETIK_COCOK = 120  # a scheduled run starts no new partition after this many seconds (RQ's 300 s job timeout:
# 120 + one request at worst salinan.WAKTU_PERMINTAAN 160 s + applying one partition stays under it)
# Review Focus 4: a cloud with far fewer rows than the copy is a failed restore or an attack, not a reason to repair
ANJLOK_PERSEN = 50  # cloud total of a DocType below this share of the copy's ...
ANJLOK_MIN = (
	20  # ... once the copy holds at least this many rows; an empty cloud under a non-empty copy always
)
_HEX16 = re.compile(r"[0-9a-f]{16}")


class _Tolak(Exception):
	"""One partition (or the summary) from the cloud is refused; `alasan` is a short code."""

	def __init__(self, alasan: str):
		super().__init__(alasan)
		self.alasan = alasan


def _ringkasan_awan(pesan, dari: date, sampai: date) -> dict[str, dict[str, list]]:
	"""The cloud's summary, checked for shape: only `REPLIKA` DocTypes, keys of each DocType's partition shape
	(Retest Tabung's day inside [dari, sampai]), values `[count >= 0, 16 lowercase hex]`. A missing DocType counts
	as empty (so the collapse rule sees it). Anything else raises `_Tolak("ringkasan-bentuk")`."""
	r = pesan.get("ringkasan") if isinstance(pesan, dict) else None
	if not isinstance(r, dict):
		raise _Tolak("ringkasan-bentuk")
	hasil = {}
	for dt, per in r.items():
		if dt not in skema.REPLIKA or not isinstance(per, dict):
			raise _Tolak("ringkasan-bentuk")
		for k, v in per.items():
			try:
				urai(dt, k)
			except ValueError:
				raise _Tolak("ringkasan-bentuk") from None
			if PARTISI[dt] == "plant_floor,tanggal" and not dari <= date.fromisoformat(k[-10:]) <= sampai:
				raise _Tolak("ringkasan-bentuk")
			if (
				not isinstance(v, list)
				or len(v) != 2
				or not isinstance(v[0], int)
				or isinstance(v[0], bool)
				or v[0] < 0
				or not isinstance(v[1], str)
				or not _HEX16.fullmatch(v[1])
			):
				raise _Tolak("ringkasan-bentuk")
		hasil[dt] = per
	for dt in skema.REPLIKA:
		hasil.setdefault(dt, {})
	return hasil


def _daftar_awan(pesan) -> dict[str, str]:
	d = pesan.get("daftar") if isinstance(pesan, dict) else None
	if not isinstance(d, dict) or len(d) > DAFTAR_MAKS:
		raise _Tolak("daftar-bentuk")
	for n, x in d.items():
		if (
			not isinstance(n, str)
			or not 0 < len(n) <= PANJANG_NAMA
			or not isinstance(x, str)
			or not _HEX16.fullmatch(x)
		):
			raise _Tolak("daftar-bentuk")
	return d


def _anjlok(awan: dict, lokal: dict) -> str | None:
	"""The first DocType whose cloud total collapsed against the copy's, or None."""
	for dt in skema.REPLIKA:
		n_awan = sum(n for n, _ in awan[dt].values())
		n_lokal = sum(n for n, _ in lokal[dt].values())
		if n_lokal and not n_awan:
			return dt
		if n_lokal >= ANJLOK_MIN and n_awan * 100 < n_lokal * ANJLOK_PERSEN:
			return dt
	return None


def _ambil(klien, dt: str, nama: list[str]) -> dict:
	"""The cloud's current rows of `nama`, `AMBIL_POTONGAN` names per request, each answer validated with the very
	rules a `tarik` page meets (`periksa.halaman`, so reconciliation is no way around them). Returns the cleaned
	rows; a name the cloud no longer has is left out. A row the copy did not ask for is refused."""
	from bpt.replikasi import periksa, sumber

	diminta = {periksa._lipat(n) for n in nama}
	baris = []
	for i in range(0, len(nama), AMBIL_POTONGAN):
		rows = klien.ambil(dt, nama[i : i + AMBIL_POTONGAN])
		if not isinstance(rows, list) or len(rows) > AMBIL_POTONGAN:
			raise _Tolak("ambil-bentuk")
		h = {
			"versi": sumber.VERSI,
			"waktu_server": frappe.utils.now(),
			"rekaman": {dt: rows},
			"hapus": [],
			"ganti_nama": [],
			"urutan_terakhir": 0,
			"ada_lagi": False,
		}
		try:
			bersih = periksa.halaman(h, 0, sumber.VERSI)["rekaman"].get(dt, [])
		except periksa.HalamanDitolak as e:
			raise _Tolak(e.alasan) from None
		for r in bersih:
			if periksa._lipat(r["name"]) not in diminta:
				raise _Tolak("ambil-asing")
		baris += bersih
	if len({periksa._lipat(r["name"]) for r in baris}) != len(baris):
		raise _Tolak(f"nama-ganda:{dt}")
	return {dt: baris} if baris else {}


def _partisi(klien, dt: str, k: str, ada_awan: bool, hasil: dict) -> None:
	"""Compare one partition name by name and repair it in its own transaction (the caller commits). Names only
	the copy has go to `hasil["lebih"]`; nothing is ever deleted."""
	from bpt.replikasi import periksa, salinan

	try:
		d_lokal = daftar(dt, k)
	except PartisiBesar:
		frappe.clear_messages()
		raise _Tolak("partisi-besar-lokal") from None
	d_awan = _daftar_awan(klien.daftar(dt, k)) if ada_awan else {}
	awan_lipat = {periksa._lipat(n) for n in d_awan}
	hasil["lebih"] += [
		{"doctype": dt, "nama": n} for n in sorted(d_lokal) if periksa._lipat(n) not in awan_lipat
	]
	perlu = sorted(n for n, x in d_awan.items() if d_lokal.get(n) != x)
	if not perlu:
		return
	rekaman = _ambil(klien, dt, perlu)
	if not rekaman:
		return
	tulis = frappe._dict(rekaman={}, hapus=[], ganti_nama=[], plant_floor=set(), struktur=False)
	try:
		salinan.tulis_rekaman(rekaman, tulis)
	except periksa.HalamanDitolak as e:
		raise _Tolak(e.alasan) from None
	if tulis.struktur:
		# as in salinan.terapkan: in the same transaction, so a move of a BPT's MOR or company never leaves the old
		# User Permission open (fail closed)
		from bpt import alokasi, peran

		peran.sinkron()
		alokasi.sinkron()
	hasil["diperbaiki"] += len(rekaman[dt])
	hasil["_tulis"] = tulis


def cocokkan(klien, dari: date, sampai: date, tenggat: float | None = None) -> dict:
	"""Reconcile the copy with the cloud (§6.4): compare the per-partition content hashes (Retest Tabung for
	`dari`..`sampai`, the rest whole), then for every partition that differs compare names and row hashes, fetch
	what is missing or different (`ambil`, validated like a page) and upsert it (`simpan`), one transaction per
	partition, committed. Names only the copy has are reported in `lebih`, never deleted.

	Before any repair: a cloud total of a DocType that collapsed against the copy's (`_anjlok`) or a malformed
	summary stops everything: `Status Replikasi` tahap Berhenti, alasan `cloud-anjlok`/`ringkasan-bentuk`, until
	`salinan.lanjutkan`. A refused partition (a record periksa refuses, a name not asked for, a broken name list) is
	rolled back, reported in `ditolak` with a code, and the run goes on. Holds the puller's lock the whole time, so
	no page is applied while repairing; busy returns at once. Runs only in mode salinan; it commits, so never call
	it in a transaction you mean to roll back. `tenggat` (time.monotonic()): no new partition after it.

	Returns `hasil` (ok, gagal, berhenti, sibuk, bukan-salinan), `alasan` (a code or ""), `diperbaiki` (records
	written), `lebih` ([{doctype, nama}]), `partisi_beda`, `ditolak` ([{doctype, partisi, alasan}]), `selesai`
	(False when `tenggat` cut it short)."""
	import requests

	from bpt import replikasi
	from bpt.replikasi import salinan, sumber

	hasil = {
		"hasil": "ok",
		"alasan": "",
		"diperbaiki": 0,
		"lebih": [],
		"partisi_beda": 0,
		"ditolak": [],
		"selesai": True,
	}
	if replikasi.mode() != "salinan":
		return {**hasil, "hasil": "bukan-salinan"}
	if (
		not isinstance(dari, date)
		or not isinstance(sampai, date)
		or not 0 <= (sampai - dari).days < sumber.RENTANG_MAKS
	):
		frappe.throw("Rentang tanggal tidak valid.", frappe.ValidationError)
	kunci = salinan._kunci()
	if frappe.db.sql("select get_lock(%s, 0)", kunci)[0][0] != 1:
		replikasi.audit_terbatas("sibuk", "cocok", hasil="sibuk", metode="cocok")
		return {**hasil, "hasil": "sibuk"}
	mulai = time.monotonic()
	try:
		frappe.db.commit()  # a fresh snapshot after the lock: a round that just finished moved data
		hasil = _cocokkan(klien, dari, sampai, tenggat, hasil)
	except salinan.GagalSumber as e:
		frappe.db.rollback()
		hasil.update(hasil="gagal", alasan=salinan.alasan_aman(f"sumber:{e.status} {e.kode}"))
	except requests.RequestException:
		frappe.db.rollback()
		hasil.update(hasil="gagal", alasan="jaringan")
	except salinan.ConfigSalinan:
		frappe.db.rollback()
		hasil.update(hasil="gagal", alasan="config-salinan")
	except BaseException:
		frappe.db.rollback()
		raise
	finally:
		frappe.db.sql("select release_lock(%s)", kunci)
	replikasi.audit(
		hasil=hasil["hasil"],
		metode="cocok",
		alasan=hasil["alasan"],
		dari=dari,
		sampai=sampai,
		partisi_beda=hasil["partisi_beda"],
		diperbaiki=hasil["diperbaiki"],
		lebih=len(hasil["lebih"]),
		ditolak=len(hasil["ditolak"]),
		selesai=hasil["selesai"],
		ms=round((time.monotonic() - mulai) * 1000),
	)
	return hasil


def _cocokkan(klien, dari: date, sampai: date, tenggat, hasil: dict) -> dict:
	from bpt.replikasi import salinan

	if frappe.db.get_single_value(salinan.STATUS, "tahap", cache=False) == "Berhenti":
		return {**hasil, "hasil": "berhenti"}
	try:
		awan = _ringkasan_awan(klien.ringkasan(dari.isoformat(), sampai.isoformat()), dari, sampai)
		lokal = ringkasan(dari, sampai)
		if _anjlok(awan, lokal):
			raise _Tolak("cloud-anjlok")
	except _Tolak as e:
		# a collapsed or malformed cloud: nothing repaired, the puller stops too, an alarm for a person
		frappe.db.rollback()
		salinan.tulis_status({"tahap": "Berhenti", "alasan": e.alasan, "gagal_terakhir": frappe.utils.now()})
		frappe.db.commit()
		return {**hasil, "hasil": "berhenti", "alasan": e.alasan}

	for dt in skema.REPLIKA:
		for k in sorted(set(awan[dt]) | set(lokal[dt])):
			if awan[dt].get(k) == lokal[dt].get(k):
				continue
			if tenggat is not None and time.monotonic() >= tenggat:
				return {**hasil, "selesai": False}
			hasil["partisi_beda"] += 1
			sebelum = (hasil["diperbaiki"], len(hasil["lebih"]))
			try:
				_partisi(klien, dt, k, k in awan[dt], hasil)
			except _Tolak as e:
				frappe.db.rollback()
				hasil["diperbaiki"] = sebelum[0]
				del hasil["lebih"][sebelum[1] :]
				hasil["ditolak"].append(
					{"doctype": dt, "partisi": k, "alasan": salinan.alasan_aman(e.alasan)}
				)
				continue
			except salinan.GagalSumber as e:
				if e.kode != "partisi-besar":
					raise
				frappe.db.rollback()
				hasil["ditolak"].append({"doctype": dt, "partisi": k, "alasan": "partisi-besar"})
				continue
			frappe.db.commit()
			tulis = hasil.pop("_tulis", None)
			if tulis:
				salinan.setelah_commit(tulis)
				frappe.db.commit()  # utils.publish is sent after a commit
	return hasil


def _terjadwal(klien, rentang: list[tuple[date, date]], metode: str) -> str:
	"""A scheduled run over `rentang` (newest first) inside one time budget. Mode salinan only; skipped while the
	copy is stopped (Berhenti). Never raises to the scheduler: an error is rolled back and audited (class name
	only). Returns the first result other than ok, else ok."""
	from bpt import replikasi
	from bpt.replikasi import salinan

	try:
		if replikasi.mode() != "salinan":
			return "bukan-salinan"
		frappe.db.commit()  # a fresh snapshot: the puller may just have stopped the copy
		if frappe.db.get_single_value(salinan.STATUS, "tahap", cache=False) == "Berhenti":
			return "berhenti"
		if klien is None:
			klien = salinan.Klien()
		tenggat = time.monotonic() + DETIK_COCOK
		for dari, sampai in rentang:
			h = cocokkan(klien, dari, sampai, tenggat)
			if h["hasil"] != "ok" or not h["selesai"]:
				return h["hasil"]
		return "ok"
	except Exception as e:
		try:
			frappe.db.rollback()
			replikasi.audit(hasil="galat", metode=metode, sebab=type(e).__name__)
		except Exception:
			pass
		return "galat"


def malam(klien=None) -> str:
	"""Daily (scheduler): reconcile the last HARI_MALAM days of Retest Tabung and every other DocType whole."""
	hari = frappe.utils.getdate()
	return _terjadwal(klien, [(frappe.utils.add_days(hari, -(HARI_MALAM - 1)), hari)], "cocok-malam")


def penuh(klien=None) -> str:
	"""Weekly (scheduler): reconcile every partition, Retest Tabung in windows of at most sumber.RENTANG_MAKS days
	from today back to the copy's oldest retest, newest first, inside one time budget."""
	from bpt.replikasi import sumber

	hari = frappe.utils.getdate()
	tertua = frappe.db.sql("select min(`tanggal`) from `tabRetest Tabung`")[0][0] or hari
	rentang = []
	sampai = hari
	while True:
		dari = frappe.utils.add_days(sampai, -(sumber.RENTANG_MAKS - 1))
		rentang.append((dari, sampai))
		if dari <= tertua:
			break
		sampai = frappe.utils.add_days(dari, -1)
	return _terjadwal(klien, rentang, "cocok-penuh")


# --- self-check of the on-prem matcher ----------------------------------------------------------------------------

_LEBIH = "RTB-9900011"  # a retest only the copy has


class _AwanPalsu:
	"""A fake `salinan.Klien` for `_check_salinan`. `rekam()` freezes "the cloud" from the local data before the
	check breaks it: the summary, the name lists of every partition but Tabung LPG's (asked live: the check never
	touches it) and the rows of the named records. `hidup=True` answers everything live (cloud == copy)."""

	def __init__(self, dari, sampai, isi=None, hidup=False):
		from bpt.replikasi import salinan

		self.hidup = hidup
		self.r = isi if isi is not None else (None if hidup else salinan._json(ringkasan(dari, sampai)))
		self.d = {}
		if isi is None and not hidup:
			for dt, per in self.r.items():
				if dt != "Tabung LPG":
					for k in per:
						self.d[(dt, k)] = daftar(dt, k)
		self.rek: dict[str, dict] = {}
		self.panggil = []

	def rekam(self, dt, nama):
		from bpt.replikasi import salinan

		for row in salinan._json(skema.baca(dt, nama)):
			self.rek.setdefault(dt, {})[row["name"]] = row

	def ringkasan(self, dari, sampai):
		from bpt.replikasi import sumber

		self.panggil.append(("ringkasan", dari, sampai))
		if self.hidup:
			from bpt.replikasi import salinan

			r = salinan._json(ringkasan(date.fromisoformat(dari), date.fromisoformat(sampai)))
		else:
			r = self.r
		return {"versi": sumber.VERSI, "ringkasan": r}

	def daftar(self, doctype, partisi):
		from bpt.replikasi import sumber

		self.panggil.append(("daftar", doctype, partisi))
		d = self.d.get((doctype, partisi)) if (doctype, partisi) in self.d else daftar(doctype, partisi)
		return {"versi": sumber.VERSI, "daftar": d}

	def ambil(self, doctype, nama):
		import copy

		self.panggil.append(("ambil", doctype, list(nama)))
		assert len(nama) <= AMBIL_POTONGAN, f"ambil asked {len(nama)} names at once"
		if self.hidup:
			from bpt.replikasi import salinan

			return salinan._json(skema.baca(doctype, list(nama)))
		return [copy.deepcopy(self.rek[doctype][n]) for n in nama if n in self.rek.get(doctype, {})]

	def jenis(self, j):
		return [p for p in self.panggil if p[0] == j]


def _check_salinan():
	"""`bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan` (needs seed_demo). Rolled back:
	`salinan._commit_semu` turns every commit into a savepoint, the end rolls back and asserts every touched table's
	row count is what it was. A second DB connection holds the puller's lock for the "sibuk" case."""
	from bpt.replikasi import konfig_uji, log, salinan

	awal = salinan._hitung()
	db2 = None
	try:
		db2 = log._koneksi_kedua()
		with konfig_uji(bpt_mode="salinan"), salinan._commit_semu():
			_cek_salinan(db2)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		if db2:
			db2.sql("select release_lock(%s)", salinan._kunci())
			db2.close()
		frappe.clear_document_cache("Retest Tabung", _LEBIH)
	akhir = salinan._hitung()
	assert akhir == awal, f"the check left rows behind: {awal} -> {akhir}"
	print("ok")


def _cek_salinan(db2):
	from bpt import hooks
	from bpt.replikasi import konfig_uji, salinan

	# nothing here is reachable over HTTP but the cloud's own endpoints in sumber.py; the scheduler is the caller
	for nama, x in list(globals().items()):
		assert not (callable(x) and x in frappe.whitelisted), f"cocok.{nama} is whitelisted"
	assert "bpt.replikasi.cocok.malam" in hooks.scheduler_events["daily"]
	assert hooks.scheduler_events["weekly"] == ["bpt.replikasi.cocok.penuh"]
	assert AMBIL_POTONGAN == 100, "ambil sends names in a GET query: at most 100 (nginx's 8 KB header buffer)"

	def status():
		return frappe.db.get_single_value(salinan.STATUS, "tahap"), frappe.db.get_single_value(
			salinan.STATUS, "alasan"
		)

	def normal():
		salinan.tulis_status({"tahap": "Normal", "alasan": ""})

	h = frappe.db.sql("select max(`tanggal`) from `tabRetest Tabung`")[0][0]
	assert h, "run bpt.setup.seed_demo first"
	assert not frappe.db.exists("Retest Tabung", _LEBIH), f"{_LEBIH} exists; remove it first"
	pf = frappe.db.sql(
		"select `plant_floor` from `tabRetest Tabung` where `tanggal` = %s and ifnull(`plant_floor`, '') != '' "
		"group by `plant_floor` having count(*) >= 3 order by `plant_floor` limit 1",
		h,
	)[0][0]
	kunci = f"{pf}|{h.isoformat()}"
	nama = frappe.get_all(
		"Retest Tabung", filters={"tanggal": h, "plant_floor": pf}, pluck="name", order_by="name"
	)
	a, b = nama[0], nama[1]
	ws, ws_status = frappe.db.sql(
		"select `name`, `status` from `tabWorkstation` where `plant_floor` = %s order by `name` limit 1", pf
	)[0]
	normal()

	# 1. another mode: home at once, nothing asked
	for m in ("tunggal", "sumber", "salinn"):
		awan = _AwanPalsu(h, h, isi={})
		with konfig_uji(bpt_mode=m):
			assert cocokkan(awan, h, h)["hasil"] == "bukan-salinan" and not awan.panggil, m
			assert malam(awan) == "bukan-salinan" and penuh(awan) == "bukan-salinan" and not awan.panggil, m

	# 2. the puller's lock is held elsewhere: home at once, nothing asked or written
	assert db2.sql("select get_lock(%s, 0)", salinan._kunci())[0][0] == 1
	try:
		awan = _AwanPalsu(h, h, isi={})
		sebelum = (salinan._hitung(), status())
		assert cocokkan(awan, h, h)["hasil"] == "sibuk" and not awan.panggil
		assert (salinan._hitung(), status()) == sebelum
	finally:
		db2.sql("select release_lock(%s)", salinan._kunci())

	# 3. the cloud as it is now; then the copy drifts the ways the change log can miss
	awan = _AwanPalsu(h, h)
	awan.rekam("Retest Tabung", nama)
	awan.rekam("Workstation", frappe.get_all("Workstation", pluck="name"))
	d_awan = awan.d[("Retest Tabung", kunci)]
	ws_awan = awan.d[("Workstation", pf)]
	jejak_b = frappe.db.count("Jejak Proses Tabung", {"parent": b})
	frappe.db.sql("update `tabRetest Tabung` set `tebal_cat` = `tebal_cat` + 7 where `name` = %s", a)
	frappe.db.sql("delete from `tabJejak Proses Tabung` where `parent` = %s", b)
	frappe.db.sql("delete from `tabRetest Tabung` where `name` = %s", b)
	# ERPNext's Job Card sets a Workstation's status with db.set_value: no doc_event, no log row
	frappe.db.sql(
		"update `tabWorkstation` set `status` = %s where `name` = %s",
		("Problem" if ws_status != "Problem" else "Off", ws),
	)
	frappe.db.sql(
		"insert into `tabRetest Tabung` (`name`, `plant_floor`, `tanggal`, `creation`, `modified`) "
		"values (%s, %s, %s, now(), now())",
		(_LEBIH, pf, h),
	)
	hasil = cocokkan(awan, h, h)
	assert hasil["hasil"] == "ok", hasil
	assert hasil["diperbaiki"] == 3, hasil  # a, b and the Workstation
	assert hasil["partisi_beda"] == 2, hasil
	assert hasil["lebih"] == [{"doctype": "Retest Tabung", "nama": _LEBIH}], hasil["lebih"]
	assert not hasil["ditolak"], hasil["ditolak"]
	d = daftar("Retest Tabung", kunci)
	assert {k: v for k, v in d.items() if k != _LEBIH} == d_awan, (
		"the repaired partition differs from the cloud"
	)
	assert daftar("Workstation", pf) == ws_awan, "the Workstation status was not repaired"
	assert frappe.db.exists("Retest Tabung", _LEBIH), "a row only the copy has was deleted"
	assert frappe.db.count("Jejak Proses Tabung", {"parent": b}) == jejak_b, "b's trail was not restored"
	assert sorted(n for p in awan.jenis("ambil") for n in p[2]) == sorted([a, b, ws]), awan.jenis("ambil")
	assert status() == ("Normal", None) or status() == ("Normal", ""), status()

	# 4. again: nothing left to repair, the extra row still reported
	awan.panggil.clear()
	hasil = cocokkan(awan, h, h)
	assert hasil["diperbaiki"] == 0 and hasil["partisi_beda"] == 1 and not awan.jenis("ambil"), hasil
	assert hasil["lebih"] == [{"doctype": "Retest Tabung", "nama": _LEBIH}]

	# 5. a hostile record from the cloud: refused with a code, its partition left as it is, the run goes on
	frappe.db.sql("update `tabRetest Tabung` set `tebal_cat` = `tebal_cat` + 7 where `name` = %s", a)
	frappe.db.sql("update `tabWorkstation` set `status` = %s where `name` = %s", ("Maintenance", ws))
	cat_lokal = frappe.db.get_value("Retest Tabung", a, "tebal_cat")
	asli = awan.rek["Retest Tabung"][a]
	awan.rek["Retest Tabung"][a] = {**asli, "tebal_cat": "<b>x</b>"}
	hasil = cocokkan(awan, h, h)
	assert hasil["ditolak"] == [
		{"doctype": "Retest Tabung", "partisi": kunci, "alasan": "tipe:Retest Tabung.tebal_cat"}
	], hasil["ditolak"]
	assert frappe.db.get_value("Retest Tabung", a, "tebal_cat") == cat_lokal, "a refused record was written"
	assert daftar("Workstation", pf) == ws_awan, "a refused partition stopped the rest of the run"
	assert status()[0] == "Normal", status()
	# a record the copy did not ask for is refused too
	awan.rek["Retest Tabung"][a] = {**asli, "name": nama[2]}
	hasil = cocokkan(awan, h, h)
	assert [x["alasan"] for x in hasil["ditolak"]] == ["ambil-asing"], hasil["ditolak"]
	awan.rek["Retest Tabung"][a] = asli
	assert cocokkan(awan, h, h)["diperbaiki"] == 1
	# a broken name list from the cloud: refused for that partition only
	awan.d[("Retest Tabung", kunci)] = {a: 5}
	frappe.db.sql("update `tabRetest Tabung` set `tebal_cat` = `tebal_cat` + 7 where `name` = %s", a)
	hasil = cocokkan(awan, h, h)
	assert [x["alasan"] for x in hasil["ditolak"]] == ["daftar-bentuk"], hasil["ditolak"]
	awan.d[("Retest Tabung", kunci)] = d_awan
	assert cocokkan(awan, h, h)["diperbaiki"] == 1

	# 6. Review Focus 4: an empty cloud, or one with far fewer rows, stops before repairing anything
	frappe.db.sql("update `tabRetest Tabung` set `tebal_cat` = `tebal_cat` + 7 where `name` = %s", a)
	tabung = awan.r["Tabung LPG"]
	separuh = dict(list(tabung.items())[: len(tabung) // 3])
	for isi in ({}, {dt: {} for dt in skema.REPLIKA}, {**awan.r, "Tabung LPG": separuh}):
		normal()
		palsu = _AwanPalsu(h, h, isi=isi)
		sebelum = (salinan._hitung()[:-1], ringkasan(h, h))  # [:-1]: Status Replikasi's own Singles rows
		hasil = cocokkan(palsu, h, h)
		assert hasil["hasil"] == "berhenti" and hasil["alasan"] == "cloud-anjlok", hasil
		assert not palsu.jenis("daftar") and not palsu.jenis("ambil"), palsu.panggil
		assert (salinan._hitung()[:-1], ringkasan(h, h)) == sebelum, "a collapsed cloud changed the copy"
		assert status() == ("Berhenti", "cloud-anjlok"), status()
	# a stopped copy: the scheduled runs skip, nothing asked
	palsu = _AwanPalsu(h, h, isi={})
	assert malam(palsu) == "berhenti" and penuh(palsu) == "berhenti" and not palsu.panggil
	assert cocokkan(palsu, h, h)["hasil"] == "berhenti" and not palsu.panggil

	# 7. a malformed summary: stop, nothing written
	for isi in (
		{"User": {"": [1, "0" * 16]}},
		{**awan.r, "Retest Tabung": {"x' or 1=1": [1, "0" * 16]}},
		{**awan.r, "Retest Tabung": {f"{pf}|2001-01-01": [1, "0" * 16]}},  # outside the asked range
		{**awan.r, "Plant Floor": {"": [1, "xyz"]}},
		{**awan.r, "Plant Floor": {"": [True, "0" * 16]}},
		{**awan.r, "Plant Floor": []},
	):
		normal()
		palsu = _AwanPalsu(h, h, isi=isi)
		hasil = cocokkan(palsu, h, h)
		assert hasil["hasil"] == "berhenti" and hasil["alasan"] == "ringkasan-bentuk", (isi.keys(), hasil)
		assert not palsu.jenis("daftar") and status() == ("Berhenti", "ringkasan-bentuk")

	# 8. the scheduled runs: malam asks the last 35 days; penuh every window of at most RENTANG_MAKS days down to
	# the oldest local retest; neither ever raises
	from bpt.replikasi import sumber

	normal()
	hidup = _AwanPalsu(h, h, hidup=True)
	assert malam(hidup) == "ok", "malam"
	hari = frappe.utils.getdate()
	assert hidup.jenis("ringkasan") == [
		("ringkasan", frappe.utils.add_days(hari, -34).isoformat(), hari.isoformat())
	], hidup.jenis("ringkasan")
	hidup.panggil.clear()
	assert penuh(hidup) == "ok", "penuh"
	jendela = [(date.fromisoformat(p[1]), date.fromisoformat(p[2])) for p in hidup.jenis("ringkasan")]
	tertua = frappe.db.sql("select min(`tanggal`) from `tabRetest Tabung`")[0][0]
	assert jendela[0][1] == hari and jendela[-1][0] <= tertua, jendela
	assert all(0 <= (s - d).days < sumber.RENTANG_MAKS for d, s in jendela), jendela
	assert all(jendela[i + 1][1] == frappe.utils.add_days(jendela[i][0], -1) for i in range(len(jendela) - 1))

	class _Rusak(_AwanPalsu):
		def ringkasan(self, dari, sampai):
			raise RuntimeError("boom")

	assert malam(_Rusak(h, h, isi={})) == "galat" and penuh(_Rusak(h, h, isi={})) == "galat"
	assert status()[0] == "Normal", "a failed scheduled run must not stop the puller"
	gagal = _AwanPalsu(h, h, isi={})
	gagal.ringkasan = lambda dari, sampai: (_ for _ in ()).throw(salinan.GagalSumber(503, "http"))
	r = cocokkan(gagal, h, h)
	assert (r["hasil"], r["alasan"]) == ("gagal", "sumber:503 http"), r
	assert status()[0] == "Normal", "a cloud that failed once must not stop the puller"
