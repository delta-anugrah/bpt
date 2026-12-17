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
- partitions (`PARTISI`): one total `""` for Workstation Type, Plant Floor and SPBE; per BPT `"<plant_floor>"` for
  Workstation; per bucket `"<MOD(CRC32(name), EMBER)>"` for Tabung LPG and the master-like SPBE DocTypes (MariaDB's
  CRC32 of the name, EMBER = 64); per place and day `"<place>|<YYYY-MM-DD>"` for the DocTypes that grow per event
  (`HARIAN`): Retest Tabung by `plant_floor` and `tanggal`; Kunjungan, Transaksi, Override, Ketidaksesuaian and Event
  Palang SPBE by `spbe` and the
  day of `created_at`. A NULL place counts as ""; a NULL date is the key `"<place>|"`, part of every ringkasan
  whatever the range, so such rows are still reconciled.

Changing a formula, a key shape or `kolom()` changes what the copy compares: cloud and copy upgrade together (the
2026-11-15 move of the three SPBE event DocTypes from buckets to days is such a change).
"""

import json
import re
import time
from datetime import date, datetime

import frappe

from bpt.replikasi import skema

EMBER = 64
PARTISI = {
	"Workstation Type": None,
	"Plant Floor": None,
	"Workstation": "plant_floor",
	"Tabung LPG": "ember",
	"Retest Tabung": "plant_floor,tanggal",
	"SPBE": None,
	# shortcut: ember partitions cap a DocType at 64 x DAFTAR_MAKS rows (320k); fine for these masters, give Dokumen
	# SPBE (one per SPA/LO) a date partition too if one site ever nears that
	"Perusahaan SPBE": "ember",
	"Kendaraan SPBE": "ember",
	"Awak SPBE": "ember",
	"Dokumen SPBE": "ember",
	# one row per event, without bound: per SPBE and day of the PC's own `created_at` (contract section 2: required
	# on every item and set once by spbe-gate when it made the row, so a row keeps its day; a PC backlog sent late
	# still lands on the day it happened, unlike Frappe's `creation`)
	"Kunjungan SPBE": "spbe,created_at",
	"Transaksi SPBE": "spbe,created_at",
	"Override SPBE": "spbe,created_at",
	"Ketidaksesuaian SPBE": "spbe,created_at",
	"Event Palang SPBE": "spbe,created_at",
}


def _harian(doctype: str) -> tuple[str, str] | None:
	"""(place column, date column) of a DocType partitioned per place and day, else None."""
	jenis = PARTISI[doctype]
	return tuple(jenis.split(",")) if jenis and "," in jenis else None


HARIAN = tuple(dt for dt in PARTISI if _harian(dt))
# indexes on the date-partitioned SPBE DocTypes: ringkasan's range reads (date), daftar's partition (place, date).
# Retest Tabung has its own (retest.INDEKS holds (plant_floor, tanggal)).
INDEKS = ("bpt_cocok_tanggal", "bpt_cocok_tempat_tanggal")


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: INDEKS on every HARIAN DocType but Retest Tabung. Idempotent."""
	for dt in HARIAN:
		if dt != "Retest Tabung":
			tempat, tgl = _harian(dt)
			frappe.db.add_index(dt, [tgl], INDEKS[0])
			frappe.db.add_index(dt, [tempat, tgl], INDEKS[1])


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
	if h := _harian(doctype):
		return f"concat(ifnull(a.`{h[0]}`, ''), '|', ifnull(date(a.`{h[1]}`), ''))"
	return f"ifnull(a.`{jenis}`, '')"


def _akhir(hari: date) -> datetime:
	"""The last microsecond of `hari`: a range bound on a Date or Datetime column without date() (which would skip
	an index) and without `hari + 1 day` (OverflowError on 9999-12-31)."""
	return datetime.combine(hari, datetime.max.time())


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
	h = _harian(doctype)
	if h is None:
		kolom, tempat, hari = jenis, partisi, None
	else:
		kolom = h[0]
		tempat, pisah, hari = partisi.rpartition("|")
		if not pisah or (hari and not _TANGGAL.fullmatch(hari)):
			raise ValueError("partisi")
		hari = date.fromisoformat(hari) if hari else None  # ValueError on 2026-02-30
	if len(tempat) > PANJANG_NAMA:
		raise ValueError("partisi")
	# "" stands for a NULL or empty place (the key's IFNULL); a real one uses the index
	where = f"a.`{kolom}` = %s" if tempat else f"ifnull(a.`{kolom}`, '') = %s"
	if h is None:
		return where, (tempat,)
	if hari is None:
		return f"{where} and a.`{h[1]}` is null", (tempat,)  # the key "<place>|"
	return f"{where} and a.`{h[1]}` between %s and %s", (tempat, hari, _akhir(hari))


def _anak(doctype: str) -> list[tuple[str, str]]:
	return list(skema.REPLIKA[doctype].get("anak", {}).items())


def ringkasan(
	dari: date, sampai: date, tenggat: float | None = None, hanya: tuple[str, ...] | None = None
) -> dict[str, dict[str, list]]:
	"""Per replicated DocType, partition key -> `[jumlah, hash_hex16]`. The `HARIAN` DocTypes only for a date in
	`[dari, sampai]` plus their rows with a NULL date (key `"<place>|"`, in every range); the other DocTypes always
	whole. A total-only DocType always has its "" key, [0, "0"*16] when empty, so an empty cloud reads as empty, not
	as missing. `tenggat`: see `_jatah`. `hanya`: these DocTypes only (the copy's later windows of `penuh` compare
	the `HARIAN` DocTypes alone)."""
	hasil = {}
	for dt in skema.REPLIKA:
		if hanya is not None and dt not in hanya:
			continue
		if h := _harian(dt):
			where = f"(a.`{h[1]}` between %s and %s or a.`{h[1]}` is null)"
			param = (dari, _akhir(sampai))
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


_SPBE = "UJI-COCOK"  # the checks' own SPBE


def _isi_spbe(h: date) -> list[str]:
	"""Test rows by SQL (the caller rolls back or deletes them): SPBE `_SPBE`, three visits created at the last
	microsecond of `h`, the first of the day before and NULL, and one transaction and one override on `h`. Returns
	the visits' names in that order."""
	assert not frappe.db.exists("SPBE", _SPBE), f"SPBE {_SPBE} exists; remove it first"
	frappe.db.sql(
		"insert into `tabSPBE` (`name`, `kode`, `nama_spbe`, `mor`, `creation`, `modified`) "
		"values (%s, %s, 'Uji Cocok', 'MOR 3', now(), now())",
		(_SPBE, _SPBE),
	)
	nama = [f"00000000-0000-4000-8000-0000c0c0c00{i}" for i in range(3)]  # UUIDs: periksa's name rule
	kemarin = datetime.combine(frappe.utils.add_days(h, -1), datetime.min.time())
	for n, t in zip(nama, (_akhir(h), kemarin, None), strict=True):
		frappe.db.sql(
			"insert into `tabKunjungan SPBE` (`name`, `spbe`, `created_at`, `updated_at`, `plate`, `creation`, "
			"`modified`) values (%s, %s, %s, %s, 'B 1 UJI', now(), now())",
			(n, _SPBE, t, t or _akhir(h)),
		)
	for dt, n in (
		("Transaksi SPBE", "00000000-0000-4000-8000-0000c0c0c0f0"),
		("Override SPBE", "00000000-0000-4000-8000-0000c0c0c0f1"),
	):
		frappe.db.sql(
			f"insert into `tab{dt}` (`name`, `spbe`, `created_at`, `updated_at`, `creation`, `modified`) "
			"values (%s, %s, %s, %s, now(), now())",
			(n, _SPBE, h, h),
		)
	return nama


def _hapus_spbe() -> None:
	for dt in ("Kunjungan SPBE", "Transaksi SPBE", "Override SPBE"):
		frappe.db.sql(f"delete from `tab{dt}` where `spbe` = %s", _SPBE)
	frappe.db.sql("delete from `tabSPBE` where `name` = %s", _SPBE)


def _check():
	"""Self-check, rolled back: `bench --site bpt.localhost execute bpt.replikasi.cocok._check`. Needs seed_demo."""
	global DAFTAR_MAKS

	assert set(PARTISI) == set(skema.REPLIKA), (
		f"PARTISI must cover exactly REPLIKA: {set(PARTISI) ^ set(skema.REPLIKA)}"
	)
	assert HARIAN == (
		"Retest Tabung", "Kunjungan SPBE", "Transaksi SPBE", "Override SPBE", "Ketidaksesuaian SPBE", "Event Palang SPBE"
	), HARIAN
	for dt in HARIAN:
		assert set(_harian(dt)) <= set(skema.kolom(dt)), (
			f"{dt}: a partition column is not sent, so the copy could not compute the same key"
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

		# the SPBE event DocTypes: per SPBE and day of created_at (the day's last microsecond is still that day), a
		# NULL created_at in "<spbe>|" whatever the range
		KJ = "Kunjungan SPBE"
		k_hari, k_kemarin, k_null = _isi_spbe(h)
		kemarin = frappe.utils.add_days(h, -1)
		kh, kk, kn = f"{_SPBE}|{h.isoformat()}", f"{_SPBE}|{kemarin.isoformat()}", f"{_SPBE}|"

		def milik(r, dt=KJ):
			return {k: v for k, v in r[dt].items() if k.startswith(f"{_SPBE}|")}

		assert set(milik(ringkasan(h, h))) == {kh, kn}, milik(ringkasan(h, h))
		s2 = ringkasan(kemarin, h)
		assert set(milik(s2)) == {kh, kk, kn} and all(n == 1 for n, _ in milik(s2).values()), milik(s2)
		for dt in ("Transaksi SPBE", "Override SPBE"):
			assert set(milik(s2, dt)) == {kh}, milik(s2, dt)
		# the HARIAN SPBE DocTypes' queries read cocok.INDEKS (made by `pastikan` on migrate), never a full scan
		for dt in HARIAN[1:]:
			for sql, param, indeks in (
				(  # ringkasan's WHERE
					f"select count(*) from `tab{dt}` a where (a.`created_at` between %s and %s or a.`created_at` is null)",
					(h, _akhir(h)),
					INDEKS[0],
				),
				(f"select count(*) from `tab{dt}` a where {urai(dt, kh)[0]}", urai(dt, kh)[1], INDEKS[1]),
			):
				baris = frappe.db.sql("explain " + sql, param, as_dict=True)
				assert all(b["type"] != "ALL" for b in baris) and indeks in (
					baris[0]["possible_keys"] or ""
				), f"{dt}: {sql} does not use {indeks} (run migrate): {baris}"
		assert milik(ringkasan(h, h, hanya=HARIAN)) == milik(ringkasan(h, h)), "hanya=HARIAN differs"
		for k, n in ((kh, k_hari), (kk, k_kemarin), (kn, k_null)):
			assert list(daftar(KJ, k)) == [n], (k, daftar(KJ, k))
		assert daftar(KJ, f"{_SPBE}|9999-12-31") == {}, "the last date must not overflow"
		# a raw change moves its own day only
		frappe.db.sql("update `tabKunjungan SPBE` set `plate` = 'B 2 UJI' where `name` = %s", k_kemarin)
		s3 = milik(ringkasan(kemarin, h))
		assert s3[kk] != milik(s2)[kk], "a visit changed but its day's hash did not"
		assert {k: v for k, v in s3.items() if k != kk} == {k: v for k, v in milik(s2).items() if k != kk}
		for p in (
			_SPBE,
			"5",
			f"{_SPBE}|2026-02-30",
			f"{_SPBE}|26-11-15",
			f"{_SPBE}|{h.isoformat()}' or '1'='1",
			"x" * 141 + "|",
		):
			try:
				urai(KJ, p)
			except ValueError:
				continue
			raise AssertionError(f"urai({KJ!r}, {p!r}) must raise ValueError")
		assert PARTISI["Kendaraan SPBE"] == "ember" and urai("Kendaraan SPBE", "5")[1] == (5,)
	finally:
		frappe.db.rollback()
	return "ok"


# --- the on-prem matcher (P3 Task 7, §6.4, T16) -------------------------------------------------------------------
# Nothing here is whitelisted: the scheduler (`malam` daily_long, `penuh` weekly_long) and `bench execute` call it.

AMBIL_POTONGAN = 100  # names per `ambil` at most ...
AMBIL_BYTE = (
	6000  # ... and at most this many bytes of encoded query: the names go in a GET (nginx's 8 KB buffer)
)
# days of the HARIAN DocTypes per window: the nightly run's span and `penuh`'s step (a 400-day ringkasan would
# pass the cloud's 30 s budget at pilot scale)
HARI_MALAM = 35
# `penuh` stops after this many windows in a row with no dated row of a HARIAN DocType on either side ...
JENDELA_KOSONG = 3
TAHUN_MAKS = 10  # ... and never goes back further than this
TUNGGU_KUNCI = 120  # seconds a scheduled run waits for the puller's lock (a manual cocokkan does not wait)
# Budgets of the scheduled runs, which run on the long queue (RQ timeout 1500 s). A run checks the deadline before
# each window, each request and each partition, so after it passes at most one request (salinan.WAKTU_PERMINTAAN,
# 160 s) and the apply of one partition (TULIS_DETIK) still run. The lock wait is spent inside the budget.
DETIK_MALAM = 600
DETIK_PENUH = 1200
TULIS_DETIK = 60
BATAS_JOB_PANJANG = 1440  # the bound the arithmetic must keep (asserted in _check_salinan), under RQ's 1500 s
RINGKASAN_LOKAL_DETIK = 180  # the copy's own ringkasan in a manual run without a deadline (statement limits)
# Review Focus 4: a cloud with far fewer rows than the copy is a failed restore or an attack, not a reason to repair.
# A DocType collapsed when its cloud total is below ANJLOK_PERSEN % of the copy's while the copy holds at least
# ANJLOK_MIN rows, or when the cloud has none while the copy has any.
ANJLOK_PERSEN = 50
ANJLOK_MIN = 20
_HEX16 = re.compile(r"[0-9a-f]{16}")
_UTUH = tuple(skema.REPLIKA)


class _Tolak(Exception):
	"""One partition (or the summary) from the cloud is refused; `alasan` is a short code."""

	def __init__(self, alasan: str):
		super().__init__(alasan)
		self.alasan = alasan


class _Habis(Exception):
	"""The run's deadline passed: stop before the next request, keep what is committed."""


def _cek_waktu(tenggat: float | None) -> None:
	if tenggat is not None and time.monotonic() >= tenggat:
		raise _Habis


def _ringkasan_awan(pesan, dari: date, sampai: date, hanya: tuple[str, ...]) -> dict[str, dict[str, list]]:
	"""The cloud's summary, checked for shape: only `REPLIKA` DocTypes, keys of each DocType's partition shape
	(a `HARIAN` key's day inside [dari, sampai], or empty for NULL), values `[count >= 0, 16 lowercase hex]`. A
	missing DocType counts as empty (so the collapse rule sees it). Anything else raises
	`_Tolak("ringkasan-bentuk")`. Returns the DocTypes in `hanya` only."""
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
			hari = k.rpartition("|")[2] if dt in HARIAN else ""
			if hari and not dari <= date.fromisoformat(hari) <= sampai:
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
	return {dt: hasil.get(dt, {}) for dt in hanya}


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
	"""The first compared DocType whose cloud total collapsed against the copy's, or None."""
	for dt in lokal:
		n_awan = sum(n for n, _ in awan[dt].values())
		n_lokal = sum(n for n, _ in lokal[dt].values())
		if n_lokal and not n_awan:
			return dt
		if n_lokal >= ANJLOK_MIN and n_awan * 100 < n_lokal * ANJLOK_PERSEN:
			return dt
	return None


def potong(nama: list[str]) -> list[list[str]]:
	"""`nama` in batches for `ambil`: at most AMBIL_POTONGAN names and AMBIL_BYTE bytes of encoded query each (the
	JSON list as `requests` sends it)."""
	from urllib.parse import urlencode

	hasil, kini = [], []
	for n in nama:
		coba = [*kini, n]
		if kini and (len(coba) > AMBIL_POTONGAN or len(urlencode({"nama": json.dumps(coba)})) > AMBIL_BYTE):
			hasil.append(kini)
			coba = [n]
		kini = coba
	if kini:
		hasil.append(kini)
	return hasil


def _ambil(klien, dt: str, nama: list[str], tenggat: float | None) -> dict:
	"""The cloud's current rows of `nama`, in `potong` batches, each answer validated with the very rules a `tarik`
	page meets (`periksa.halaman`, so reconciliation is no way around them). Returns the cleaned rows; a name the
	cloud no longer has is left out. A row the copy did not ask for, or a parent or child name twice across the
	batches (periksa sees one batch at a time; the DB would refuse the second INSERT), refuses the partition."""
	from bpt.replikasi import periksa, sumber

	diminta = {periksa._lipat(n) for n in nama}
	baris = []
	for bagian in potong(nama):
		_cek_waktu(tenggat)
		rows = klien.ambil(dt, bagian)
		if not isinstance(rows, list) or len(rows) > len(bagian):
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
	for fieldname, dt_anak in skema.REPLIKA[dt].get("anak", {}).items():
		anak = [periksa._lipat(a["name"]) for r in baris for a in r[fieldname]]
		if len(set(anak)) != len(anak):
			raise _Tolak(f"nama-ganda:{dt_anak}")
	return {dt: baris} if baris else {}


def _partisi(klien, dt: str, k: str, ada_awan: bool, hasil: dict, tenggat: float | None) -> None:
	"""Compare one partition name by name and repair it in its own transaction (the caller commits). Names only
	the copy has go to `hasil["lebih"]`; nothing is ever deleted."""
	import pymysql

	from bpt.replikasi import periksa, salinan

	try:
		d_lokal = daftar(dt, k)
	except PartisiBesar:
		frappe.clear_messages()
		raise _Tolak("partisi-besar-lokal") from None
	_cek_waktu(tenggat)
	d_awan = _daftar_awan(klien.daftar(dt, k)) if ada_awan else {}
	awan_lipat = {periksa._lipat(n) for n in d_awan}
	hasil["lebih"] += [
		{"doctype": dt, "nama": n} for n in sorted(d_lokal) if periksa._lipat(n) not in awan_lipat
	]
	perlu = sorted(n for n, x in d_awan.items() if d_lokal.get(n) != x)
	if not perlu:
		return
	rekaman = _ambil(klien, dt, perlu, tenggat)
	if not rekaman:
		return
	tulis = frappe._dict(rekaman={}, hapus=[], ganti_nama=[], plant_floor=set(), struktur=False)
	try:
		salinan.tulis_rekaman(rekaman, tulis)
	except periksa.HalamanDitolak as e:
		raise _Tolak(e.alasan) from None
	except pymysql.err.IntegrityError, pymysql.err.DataError:
		raise _Tolak("db") from None  # what the checks above missed: refuse this partition, not the run
	if tulis.struktur:
		# as in salinan.terapkan: in the same transaction, so a move of a BPT's MOR or company never leaves the old
		# User Permission open (fail closed)
		from bpt import alokasi, peran

		peran.sinkron()
		alokasi.sinkron()
	hasil["diperbaiki"] += len(rekaman[dt])
	hasil["_diperbaiki"] |= {(dt, periksa._lipat(r["name"])) for r in rekaman[dt]}
	hasil["_tulis"] = tulis


def cocokkan(
	klien, dari: date, sampai: date, tenggat: float | None = None, utuh: bool = True, tunggu: int = 0
) -> dict:
	"""Reconcile the copy with the cloud (§6.4): compare the per-partition content hashes (the `HARIAN` DocTypes for
	`dari`..`sampai` and their NULL-date rows; with `utuh` the other DocTypes whole too), then for every partition
	that differs compare names and row hashes, fetch what is missing or different (`ambil`, validated like a page)
	and upsert it (`simpan`), one transaction per partition, committed. Names only the copy has are reported in `lebih`, never
	deleted.

	Holds the puller's lock the whole time (no page applied while repairing); waits `tunggu` seconds for it, then
	`sibuk`. Repairs only while `Status Replikasi.tahap` is Normal (Berhenti → `berhenti`, anything else → `lewat`).
	Before any repair: a probe `klien.tarik(stored cursor, 1)` (its page is never applied); a cloud restored from an
	old backup answers KursorDitolak → tahap Berhenti with the puller's code. Then a cloud total that collapsed
	against the copy's (`_anjlok`) or a malformed summary stops everything: tahap Berhenti, alasan `cloud-anjlok` /
	`ringkasan-bentuk`, until `salinan.lanjutkan`. A refused partition (periksa's code, a name not asked for, a name
	twice, a broken name list, the DB) is rolled back, reported in `ditolak`, and the run goes on. Mode salinan only;
	it commits, so never call it in a transaction you mean to roll back. `tenggat` (time.monotonic()): checked
	before each request and partition; past it the partition in flight is rolled back and `selesai` is False.

	Returns `hasil` (ok, gagal, berhenti, lewat, sibuk, bukan-salinan), `alasan` (a code or ""), `diperbaiki`
	(records written), `lebih` ([{doctype, nama}], minus names repaired anywhere in the run), `partisi_beda`,
	`ditolak` ([{doctype, partisi, alasan}]), `selesai`, `harian` (dated partitions of the `HARIAN` DocTypes on
	either side; `penuh` stops on windows without any)."""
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
		"harian": 0,
		"_diperbaiki": set(),
	}

	def keluar(h):
		h = dict(h)
		repaired = h.pop("_diperbaiki")
		h.pop("_tulis", None)
		from bpt.replikasi import periksa

		h["lebih"] = [x for x in h["lebih"] if (x["doctype"], periksa._lipat(x["nama"])) not in repaired]
		return h

	if replikasi.mode() != "salinan":
		return keluar({**hasil, "hasil": "bukan-salinan"})
	if (
		not isinstance(dari, date)
		or not isinstance(sampai, date)
		or not 0 <= (sampai - dari).days < sumber.RENTANG_MAKS
	):
		frappe.throw("Rentang tanggal tidak valid.", frappe.ValidationError)
	kunci = salinan._kunci()
	if frappe.db.sql("select get_lock(%s, %s)", (kunci, tunggu))[0][0] != 1:
		replikasi.audit_terbatas("sibuk", "cocok", hasil="sibuk", metode="cocok")
		return keluar({**hasil, "hasil": "sibuk"})
	mulai = time.monotonic()
	try:
		frappe.db.commit()  # a fresh snapshot after the lock: a round that just finished moved data
		hasil = _cocokkan(klien, dari, sampai, tenggat, utuh, hasil)
	except _Habis:
		frappe.db.rollback()
		hasil["selesai"] = False
	except salinan.KursorDitolak as e:
		# the cloud is older than what the copy already holds: repairing would roll newer data back
		frappe.db.rollback()
		salinan.tulis_status({"tahap": "Berhenti", "alasan": e.kode, "gagal_terakhir": frappe.utils.now()})
		frappe.db.commit()
		hasil.update(hasil="berhenti", alasan=salinan.alasan_aman(e.kode))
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
	hasil = keluar(hasil)
	replikasi.audit(
		hasil=hasil["hasil"],
		metode="cocok",
		alasan=hasil["alasan"],
		dari=dari,
		sampai=sampai,
		utuh=utuh,
		partisi_beda=hasil["partisi_beda"],
		diperbaiki=hasil["diperbaiki"],
		lebih=len(hasil["lebih"]),
		ditolak=len(hasil["ditolak"]),
		selesai=hasil["selesai"],
		ms=round((time.monotonic() - mulai) * 1000),
	)
	return hasil


def _ringkasan_lokal(dari: date, sampai: date, tenggat: float | None, hanya: tuple[str, ...]) -> dict:
	"""The copy's own summary under statement limits (`_jatah`); the connection's max_statement_time is put back.
	A spent deadline is `_Habis`; a statement killed by the limit without one is `_Tolak("waktu-habis-lokal")`."""
	from bpt.replikasi import sumber

	batas = tenggat if tenggat is not None else time.monotonic() + RINGKASAN_LOKAL_DETIK
	lama = frappe.db.sql("select @@session.max_statement_time")[0][0]
	try:
		return ringkasan(dari, sampai, batas, hanya)
	except WaktuHabis:
		raise _Habis from None
	except Exception as e:
		if sumber._waktu_kueri_habis(e):
			_cek_waktu(tenggat)
			raise _Tolak("waktu-habis-lokal") from None
		raise
	finally:
		frappe.db.sql("set session max_statement_time = %s", (lama,))


def _cocokkan(klien, dari: date, sampai: date, tenggat, utuh: bool, hasil: dict) -> dict:
	from bpt.replikasi import salinan

	tahap = frappe.db.get_single_value(salinan.STATUS, "tahap", cache=False)
	if tahap == "Berhenti":
		return {**hasil, "hasil": "berhenti"}
	if tahap != "Normal":
		return {**hasil, "hasil": "lewat"}  # backing off (Gagal) or never synced: the pull decides first
	hanya = _UTUH if utuh else HARIAN
	_cek_waktu(tenggat)
	# a cloud restored from an old backup answers 417 here (salinan.KursorDitolak: the cursor is ahead of the cloud,
	# or the log row at it is not the one the copy pulled, by its fingerprint); the page itself is not applied
	klien.tarik(
		int(frappe.db.get_single_value(salinan.STATUS, "kursor", cache=False) or 0),
		1,
		frappe.db.get_single_value(salinan.STATUS, "tanda_kursor", cache=False) or "",
	)
	_cek_waktu(tenggat)
	try:
		awan = _ringkasan_awan(klien.ringkasan(dari.isoformat(), sampai.isoformat()), dari, sampai, hanya)
		try:
			lokal = _ringkasan_lokal(dari, sampai, tenggat, hanya)
		except _Tolak as e:
			return {**hasil, "hasil": "gagal", "alasan": e.alasan}
		if _anjlok(awan, lokal):
			raise _Tolak("cloud-anjlok")
	except _Tolak as e:
		# a collapsed or malformed cloud: nothing repaired, the puller stops too, an alarm for a person
		frappe.db.rollback()
		salinan.tulis_status({"tahap": "Berhenti", "alasan": e.alasan, "gagal_terakhir": frappe.utils.now()})
		frappe.db.commit()
		return {**hasil, "hasil": "berhenti", "alasan": e.alasan}
	# the "<place>|" keys (NULL date) are in every window, so they never count as a window with data
	hasil["harian"] = sum(
		len({k for k in set(awan[dt]) | set(lokal[dt]) if not k.endswith("|")}) for dt in HARIAN
	)

	for dt in hanya:
		for k in sorted(set(awan[dt]) | set(lokal[dt])):
			if awan[dt].get(k) == lokal[dt].get(k):
				continue
			_cek_waktu(tenggat)
			hasil["partisi_beda"] += 1
			sebelum = (hasil["diperbaiki"], len(hasil["lebih"]), set(hasil["_diperbaiki"]))
			try:
				_partisi(klien, dt, k, k in awan[dt], hasil, tenggat)
			except (_Tolak, salinan.GagalSumber) as e:
				if isinstance(e, salinan.GagalSumber) and e.kode != "partisi-besar":
					raise
				frappe.db.rollback()
				hasil["diperbaiki"], hasil["_diperbaiki"] = sebelum[0], sebelum[2]
				del hasil["lebih"][sebelum[1] :]
				alasan = e.alasan if isinstance(e, _Tolak) else "partisi-besar"
				hasil["ditolak"].append({"doctype": dt, "partisi": k, "alasan": salinan.alasan_aman(alasan)})
				continue
			except _Habis:
				hasil["diperbaiki"], hasil["_diperbaiki"] = sebelum[0], sebelum[2]
				del hasil["lebih"][sebelum[1] :]
				raise
			frappe.db.commit()
			tulis = hasil.pop("_tulis", None)
			if tulis:
				salinan.setelah_commit(tulis)
				frappe.db.commit()  # utils.publish is sent after a commit
	return hasil


def _terjadwal(klien, metode: str, detik: int, jalan) -> str:
	"""A scheduled run: mode salinan only, skipped while the copy is stopped, `jalan(klien, tenggat)` inside one
	budget of `detik` seconds. Never raises to the scheduler: an error is rolled back and audited (class name
	only)."""
	from bpt import replikasi
	from bpt.replikasi import salinan

	try:
		if replikasi.mode() != "salinan":
			return "bukan-salinan"
		frappe.db.commit()  # a fresh snapshot: the puller may just have stopped the copy
		if frappe.db.get_single_value(salinan.STATUS, "tahap", cache=False) == "Berhenti":
			return "berhenti"
		tenggat = time.monotonic() + detik
		if klien is None:
			klien = salinan.Klien()
		return jalan(klien, tenggat)
	except Exception as e:
		try:
			frappe.db.rollback()
			replikasi.audit(hasil="galat", metode=metode, sebab=type(e).__name__)
		except Exception:
			pass
		return "galat"


def _hasil(h: dict) -> str:
	return h["hasil"] if h["selesai"] or h["hasil"] != "ok" else "belum-selesai"


def malam(klien=None) -> str:
	"""Daily (long queue): the last HARI_MALAM days of the HARIAN DocTypes and every other DocType whole."""

	def jalan(klien, tenggat):
		hari = frappe.utils.getdate()
		dari = frappe.utils.add_days(hari, -(HARI_MALAM - 1))
		return _hasil(cocokkan(klien, dari, hari, tenggat, utuh=True, tunggu=TUNGGU_KUNCI))

	return _terjadwal(klien, "cocok-malam", DETIK_MALAM, jalan)


def jendela_penuh(hari: date):
	"""`penuh`'s windows of HARI_MALAM days, newest first, from `hari` back to TAHUN_MAKS years before it."""
	batas = frappe.utils.add_years(hari, -TAHUN_MAKS)
	sampai = hari
	while sampai >= batas:
		dari = max(frappe.utils.add_days(sampai, -(HARI_MALAM - 1)), batas)
		yield dari, sampai
		sampai = frappe.utils.add_days(dari, -1)


def penuh(klien=None) -> str:
	"""Weekly (long queue): every partition (§6.4 "semua partisi"). Windows of HARI_MALAM days from today back,
	the whole DocTypes in the first window only, the HARIAN DocTypes in every window; it stops after JENDELA_KOSONG
	windows in a row with no dated row of a HARIAN DocType on either side (`harian`), or at TAHUN_MAKS years, so a
	cloud retest or SPBE visit older than every local one is still compared."""

	def jalan(klien, tenggat):
		kosong = 0
		for i, (dari, sampai) in enumerate(jendela_penuh(frappe.utils.getdate())):
			if time.monotonic() >= tenggat:
				return "belum-selesai"
			h = cocokkan(klien, dari, sampai, tenggat, utuh=i == 0, tunggu=TUNGGU_KUNCI)
			if h["hasil"] != "ok" or not h["selesai"]:
				return _hasil(h)
			kosong = 0 if h["harian"] else kosong + 1
			if kosong >= JENDELA_KOSONG:
				break
		return "ok"

	return _terjadwal(klien, "cocok-penuh", DETIK_PENUH, jalan)


# --- self-check of the on-prem matcher ----------------------------------------------------------------------------

_LEBIH = "RTB-9900011"  # a retest only the copy has


class _AwanPalsu:
	"""A fake `salinan.Klien` for `_check_salinan`. Without `isi` it freezes "the cloud" from the local data before
	the check breaks it: the summary of [dari, sampai], the name lists of every partition but Tabung LPG's (asked
	live: the check never touches it) and, through `rekam()`, the rows of named records. `isi` is a summary to
	answer as it is. `hidup=True` answers everything live (cloud == copy), except what `timpa()` overlays.
	`tarik` answers an empty page, or raises `tarik_galat`."""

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
		self.timpaan: dict[str, list] = {}  # hidup: Retest Tabung partitions answered from a snapshot
		self.panggil = []
		self.tarik_galat = None
		self.setelah_ambil = None  # called after every ambil (the clock test)

	def rekam(self, dt, nama):
		from bpt.replikasi import salinan

		for row in salinan._json(skema.baca(dt, nama)):
			self.rek.setdefault(dt, {})[row["name"]] = row

	def timpa(self, kunci):
		"""Freeze one Retest Tabung partition (summary, names, rows) for a `hidup` cloud."""
		from bpt.replikasi import salinan

		hari = date.fromisoformat(kunci[-10:])
		r = salinan._json(ringkasan(hari, hari, hanya=("Retest Tabung",)))
		self.timpaan[kunci] = r["Retest Tabung"][kunci]
		self.d[("Retest Tabung", kunci)] = daftar("Retest Tabung", kunci)
		self.rekam("Retest Tabung", list(self.d[("Retest Tabung", kunci)]))

	def tarik(self, kursor, batas, tanda=""):
		from bpt.replikasi import sumber

		self.panggil.append(("tarik", kursor, batas))
		self.tanda = tanda
		if self.tarik_galat:
			raise self.tarik_galat
		return {"versi": sumber.VERSI, "rekaman": {}, "hapus": [], "ganti_nama": [], "ada_lagi": False}

	def ringkasan(self, dari, sampai):
		from bpt.replikasi import salinan, sumber

		self.panggil.append(("ringkasan", dari, sampai))
		if not self.hidup:
			return {"versi": sumber.VERSI, "ringkasan": self.r}
		d, s = date.fromisoformat(dari), date.fromisoformat(sampai)
		r = salinan._json(ringkasan(d, s))
		for k, v in self.timpaan.items():
			if d <= date.fromisoformat(k[-10:]) <= s:
				r["Retest Tabung"][k] = v
		return {"versi": sumber.VERSI, "ringkasan": r}

	def daftar(self, doctype, partisi):
		from bpt.replikasi import sumber

		self.panggil.append(("daftar", doctype, partisi))
		d = self.d[(doctype, partisi)] if (doctype, partisi) in self.d else daftar(doctype, partisi)
		return {"versi": sumber.VERSI, "daftar": d}

	def ambil(self, doctype, nama):
		import copy

		from bpt.replikasi import salinan

		self.panggil.append(("ambil", doctype, list(nama)))
		assert len(nama) <= AMBIL_POTONGAN, f"ambil asked {len(nama)} names at once"
		simpanan = self.rek.get(doctype, {})
		if self.hidup:
			hidup = salinan._json(skema.baca(doctype, [n for n in nama if n not in simpanan]))
			hasil = hidup + [copy.deepcopy(simpanan[n]) for n in nama if n in simpanan]
		else:
			hasil = [copy.deepcopy(simpanan[n]) for n in nama if n in simpanan]
		if self.setelah_ambil:
			self.setelah_ambil(doctype)
		return hasil

	def jenis(self, j):
		return [p for p in self.panggil if p[0] == j]


class _Jam:
	"""Stands in for the module's `time` inside the check: `monotonic()` plus `geser` seconds."""

	def __init__(self):
		self.geser = 0.0

	def monotonic(self):
		import time as t

		return t.monotonic() + self.geser

	def sleep(self, n):
		import time as t

		t.sleep(n)


def _check_salinan():
	"""`bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan` (needs seed_demo). Rolled back:
	`salinan._commit_semu` turns every commit into a savepoint, the end rolls back and asserts every touched table's
	row count is what it was. A second DB connection holds the puller's lock for the "sibuk" cases."""
	from bpt.replikasi import konfig_uji, log, salinan

	awal = salinan._hitung()
	db2 = None
	modul = globals()
	asli = {k: modul[k] for k in ("time", "TUNGGU_KUNCI")}
	asli_tulis = salinan.tulis_rekaman
	try:
		db2 = log._koneksi_kedua()
		with konfig_uji(bpt_mode="salinan"), salinan._commit_semu():
			_cek_salinan(db2)
	finally:
		modul.update(asli)
		salinan.tulis_rekaman = asli_tulis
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
	import pymysql

	from bpt import hooks
	from bpt.replikasi import konfig_uji, salinan

	modul = globals()
	RT, JEJAK = "Retest Tabung", "jejak_proses"
	# nothing here is reachable over HTTP but the cloud's own endpoints in sumber.py; the scheduler is the caller
	for nama, x in list(modul.items()):
		assert not (callable(x) and x in frappe.whitelisted), f"cocok.{nama} is whitelisted"
	ev = hooks.scheduler_events
	assert ev["daily_long"] == ["bpt.replikasi.cocok.malam"] and ev["weekly_long"] == [
		"bpt.replikasi.cocok.penuh"
	]
	assert not any("cocok" in j for q in ("daily", "weekly") for j in ev.get(q, [])), (
		"cocok on the short queue"
	)
	# after the deadline at most one request and one partition's apply run; the long queue kills a job at 1500 s
	for detik in (DETIK_MALAM, DETIK_PENUH):
		assert detik + salinan.WAKTU_PERMINTAAN + TULIS_DETIK <= BATAS_JOB_PANJANG < 1500, detik
	assert AMBIL_POTONGAN == 100 and AMBIL_BYTE <= 6000
	# ambil batches: by count, and by encoded bytes for long names
	from urllib.parse import urlencode

	assert [len(x) for x in potong([f"RTB-{i:07d}" for i in range(250)])] == [100, 100, 50]
	panjang = potong(["x" * 140 for _ in range(100)])
	assert len(panjang) > 1 and all(len(urlencode({"nama": json.dumps(x)})) <= AMBIL_BYTE for x in panjang)
	assert sum(len(x) for x in panjang) == 100
	# penuh's windows: contiguous, HARI_MALAM days, down to TAHUN_MAKS years and no further
	hari = frappe.utils.getdate()
	jendela = list(jendela_penuh(hari))
	assert jendela[0][1] == hari and jendela[-1][0] == frappe.utils.add_years(hari, -TAHUN_MAKS), jendela[-1]
	assert all(0 <= (s - d).days < HARI_MALAM for d, s in jendela)
	assert all(jendela[i + 1][1] == frappe.utils.add_days(jendela[i][0], -1) for i in range(len(jendela) - 1))

	def status():
		return (
			frappe.db.get_single_value(salinan.STATUS, "tahap", cache=False),
			frappe.db.get_single_value(salinan.STATUS, "alasan", cache=False) or "",
		)

	def normal():
		salinan.tulis_status({"tahap": "Normal", "alasan": ""})

	def rusak(*nama):
		frappe.db.sql(
			"update `tabRetest Tabung` set `tebal_cat` = `tebal_cat` + 7 where `name` in %s", (nama,)
		)

	h = frappe.db.sql("select max(`tanggal`) from `tabRetest Tabung`")[0][0]
	assert h, "run bpt.setup.seed_demo first"
	assert not frappe.db.exists(RT, _LEBIH), f"{_LEBIH} exists; remove it first"
	pf = frappe.db.sql(
		"select `plant_floor` from `tabRetest Tabung` where `tanggal` = %s and ifnull(`plant_floor`, '') != '' "
		"group by `plant_floor` having count(*) >= 110 order by `plant_floor` limit 1",
		h,
	)[0][0]
	kunci = f"{pf}|{h.isoformat()}"
	nama = frappe.get_all(RT, filters={"tanggal": h, "plant_floor": pf}, pluck="name", order_by="name")
	a, b = nama[0], nama[1]
	ws, ws_status = frappe.db.sql(
		"select `name`, `status` from `tabWorkstation` where `plant_floor` = %s order by `name` limit 1", pf
	)[0]

	def ws_rusak(nilai):
		frappe.db.sql("update `tabWorkstation` set `status` = %s where `name` = %s", (nilai, ws))

	normal()

	# 1. another mode: home at once, nothing asked
	for m in ("tunggal", "sumber", "salinn"):
		awan = _AwanPalsu(h, h, isi={})
		with konfig_uji(bpt_mode=m):
			assert cocokkan(awan, h, h)["hasil"] == "bukan-salinan" and not awan.panggil, m
			assert malam(awan) == "bukan-salinan" and penuh(awan) == "bukan-salinan" and not awan.panggil, m

	# 2. the puller's lock is held elsewhere: a manual run goes home at once, a scheduled one waits TUNGGU_KUNCI
	assert db2.sql("select get_lock(%s, 0)", salinan._kunci())[0][0] == 1
	try:
		awan = _AwanPalsu(h, h, isi={})
		sebelum = (salinan._hitung(), status())
		assert cocokkan(awan, h, h)["hasil"] == "sibuk" and not awan.panggil
		modul["TUNGGU_KUNCI"] = 1
		mulai = time.monotonic()
		assert malam(awan) == "sibuk" and not awan.panggil
		assert time.monotonic() - mulai >= 0.9, "a scheduled run did not wait for the lock"
		modul["TUNGGU_KUNCI"] = 120
		assert (salinan._hitung(), status()) == sebelum
	finally:
		db2.sql("select release_lock(%s)", salinan._kunci())

	# 3. the cloud as it is now; then the copy drifts the ways the change log can miss
	awan = _AwanPalsu(h, h)
	awan.rekam(RT, nama)
	awan.rekam("Workstation", frappe.get_all("Workstation", pluck="name"))
	d_awan = awan.d[(RT, kunci)]
	ws_awan = awan.d[("Workstation", pf)]
	jejak_b = frappe.db.count("Jejak Proses Tabung", {"parent": b})
	rusak(a)
	frappe.db.sql("delete from `tabJejak Proses Tabung` where `parent` = %s", b)
	frappe.db.sql("delete from `tabRetest Tabung` where `name` = %s", b)
	# ERPNext's Job Card sets a Workstation's status with db.set_value: no doc_event, no log row
	ws_rusak("Problem" if ws_status != "Problem" else "Off")
	frappe.db.sql(
		"insert into `tabRetest Tabung` (`name`, `plant_floor`, `tanggal`, `creation`, `modified`) "
		"values (%s, %s, %s, now(), now())",
		(_LEBIH, pf, h),
	)
	salinan.tulis_status({"tanda_kursor": "7:2026-10-27 09:15:00.123456"})
	hasil = cocokkan(awan, h, h)
	assert hasil["hasil"] == "ok", hasil
	assert awan.jenis("tarik") == [("tarik", int(salinan._nilai("kursor") or 0), 1)], "no probe of the cursor"
	assert awan.tanda == "7:2026-10-27 09:15:00.123456", "the probe did not send the cursor's fingerprint"
	assert hasil["diperbaiki"] == 3, hasil  # a, b and the Workstation
	assert hasil["partisi_beda"] == 2, hasil
	assert hasil["lebih"] == [{"doctype": RT, "nama": _LEBIH}], hasil["lebih"]
	assert not hasil["ditolak"], hasil["ditolak"]
	d = daftar(RT, kunci)
	assert {k: v for k, v in d.items() if k != _LEBIH} == d_awan, (
		"the repaired partition differs from the cloud"
	)
	assert daftar("Workstation", pf) == ws_awan, "the Workstation status was not repaired"
	assert frappe.db.exists(RT, _LEBIH), "a row only the copy has was deleted"
	assert frappe.db.count("Jejak Proses Tabung", {"parent": b}) == jejak_b, "b's trail was not restored"
	assert sorted(n for p in awan.jenis("ambil") for n in p[2]) == sorted([a, b, ws]), awan.jenis("ambil")
	assert status() == ("Normal", ""), status()

	# 4. again: nothing left to repair, the extra row still reported
	awan.panggil.clear()
	hasil = cocokkan(awan, h, h)
	assert hasil["diperbaiki"] == 0 and hasil["partisi_beda"] == 1 and not awan.jenis("ambil"), hasil
	assert hasil["lebih"] == [{"doctype": RT, "nama": _LEBIH}]

	# 4b. the SPBE event DocTypes' day partitions: a change on one day, a row lost on the other and a change in the
	# NULL-date partition are all repaired; utuh=False compares the HARIAN DocTypes only
	KJ = "Kunjungan SPBE"
	kemarin = frappe.utils.add_days(h, -1)
	k_spbe = _isi_spbe(h)
	sp_awan = _AwanPalsu(kemarin, h)
	sp_awan.rekam(KJ, k_spbe)

	def kj_rusak(*n):
		frappe.db.sql("update `tabKunjungan SPBE` set `plate` = 'B 9 UJI' where `name` in %s", (n,))

	kj_rusak(k_spbe[0], k_spbe[2])
	frappe.db.sql("delete from `tabKunjungan SPBE` where `name` = %s", k_spbe[1])
	hasil = cocokkan(sp_awan, kemarin, h)
	assert hasil["hasil"] == "ok" and not hasil["ditolak"] and not hasil["lebih"], hasil
	assert (hasil["diperbaiki"], hasil["partisi_beda"]) == (3, 3), hasil
	assert hasil["harian"] > 0, hasil
	for k in (f"{_SPBE}|{h.isoformat()}", f"{_SPBE}|{kemarin.isoformat()}", f"{_SPBE}|"):
		assert daftar(KJ, k) == sp_awan.d[(KJ, k)], f"{k} not repaired"
	kj_rusak(k_spbe[1])
	sp_awan.panggil.clear()
	hasil = cocokkan(sp_awan, kemarin, h, utuh=False)
	assert (hasil["diperbaiki"], hasil["partisi_beda"]) == (1, 1), hasil
	assert {p[1] for p in sp_awan.jenis("daftar")} == {KJ}, sp_awan.jenis("daftar")
	_hapus_spbe()  # the frozen `awan` of the later steps holds none of these rows

	# 5. a hostile record from the cloud: refused with a code, its partition left as it is, the run goes on
	rusak(a)
	ws_rusak("Maintenance")
	cat_lokal = frappe.db.get_value(RT, a, "tebal_cat")
	asli = awan.rek[RT][a]
	awan.rek[RT][a] = {**asli, "tebal_cat": "<b>x</b>"}
	hasil = cocokkan(awan, h, h)
	assert hasil["ditolak"] == [
		{"doctype": RT, "partisi": kunci, "alasan": "tipe:Retest Tabung.tebal_cat"}
	], hasil["ditolak"]
	assert frappe.db.get_value(RT, a, "tebal_cat") == cat_lokal, "a refused record was written"
	assert daftar("Workstation", pf) == ws_awan, "a refused partition stopped the rest of the run"
	assert status()[0] == "Normal", status()
	# a record the copy did not ask for is refused too
	awan.rek[RT][a] = {**asli, "name": nama[2]}
	hasil = cocokkan(awan, h, h)
	assert [x["alasan"] for x in hasil["ditolak"]] == ["ambil-asing"], hasil["ditolak"]
	awan.rek[RT][a] = asli
	assert cocokkan(awan, h, h)["diperbaiki"] == 1
	# a broken name list from the cloud: refused for that partition only
	awan.d[(RT, kunci)] = {a: 5}
	rusak(a)
	hasil = cocokkan(awan, h, h)
	assert [x["alasan"] for x in hasil["ditolak"]] == ["daftar-bentuk"], hasil["ditolak"]
	awan.d[(RT, kunci)] = d_awan
	assert cocokkan(awan, h, h)["diperbaiki"] == 1

	# 6. leak-hunter: the same Jejak name in two ambil batches (each passes periksa alone) refuses that partition
	# with a code; the run goes on and is not galat
	seratus = nama[:102]
	rusak(*seratus)
	ws_rusak("Maintenance")
	ganda = awan.rek[RT][seratus[101]]
	asli_jejak = ganda[JEJAK][0]["name"]
	ganda[JEJAK][0]["name"] = awan.rek[RT][seratus[0]][JEJAK][0]["name"]
	hasil = cocokkan(awan, h, h)
	assert hasil["hasil"] == "ok", hasil
	assert [x["alasan"] for x in hasil["ditolak"]] == ["nama-ganda:Jejak Proses Tabung"], hasil["ditolak"]
	assert [len(p[2]) for p in awan.jenis("ambil") if p[1] == RT][-2:] == [100, 2], "not two batches"
	assert daftar("Workstation", pf) == ws_awan, "the other partition was not repaired"
	ganda[JEJAK][0]["name"] = asli_jejak
	# what the checks miss and the database refuses: that partition only, code "db"
	ws_rusak("Maintenance")

	def tulis_gagal(rekaman, tulis):
		if RT in rekaman:
			raise pymysql.err.IntegrityError(1062, "duplicate")
		return asli_tulis(rekaman, tulis)

	asli_tulis = salinan.tulis_rekaman
	salinan.tulis_rekaman = tulis_gagal
	try:
		hasil = cocokkan(awan, h, h)
	finally:
		salinan.tulis_rekaman = asli_tulis
	assert hasil["hasil"] == "ok" and [x["alasan"] for x in hasil["ditolak"]] == ["db"], hasil
	assert daftar("Workstation", pf) == ws_awan

	# 7. the budget: checked before each ambil batch; the partition in flight is rolled back, earlier ones stay
	jam = _Jam()
	modul["time"] = jam
	ws_rusak("Maintenance")
	awan.panggil.clear()

	def lompat(dt):
		if dt == RT:
			jam.geser = 10_000.0

	awan.setelah_ambil = lompat
	try:
		hasil = cocokkan(awan, h, h, tenggat=jam.monotonic() + 600)
	finally:
		awan.setelah_ambil = None
		modul["time"] = time
	assert hasil["hasil"] == "ok" and hasil["selesai"] is False, hasil
	assert daftar("Workstation", pf) == ws_awan, "the partition before the deadline was not kept"
	assert len([p for p in awan.jenis("ambil") if p[1] == RT]) == 1, "a batch after the deadline was asked"
	assert frappe.db.get_value(RT, seratus[0], "tebal_cat") != awan.rek[RT][seratus[0]]["tebal_cat"]
	awan.panggil.clear()
	hasil = cocokkan(awan, h, h, tenggat=time.monotonic() - 1)
	assert hasil["selesai"] is False and not awan.panggil, "a spent deadline still asked the cloud"
	hasil = cocokkan(awan, h, h)
	assert hasil["diperbaiki"] == 102 and not hasil["ditolak"], hasil
	assert {k: v for k, v in daftar(RT, kunci).items() if k != _LEBIH} == d_awan

	# 8. lebih leaves out a name repaired elsewhere in the run (a retest whose day moved on the copy)
	kemarin = frappe.utils.add_days(h, -1)
	dua = _AwanPalsu(kemarin, h)
	dua.rekam(RT, [a])
	frappe.db.sql("update `tabRetest Tabung` set `tanggal` = %s where `name` = %s", (kemarin, a))
	hasil = cocokkan(dua, kemarin, h)
	# this frozen cloud has _LEBIH too; `a` sits in yesterday's partition only on the copy, then moves back
	assert hasil["diperbaiki"] == 1 and hasil["partisi_beda"] == 2 and hasil["lebih"] == [], hasil
	assert frappe.db.get_value(RT, a, "tanggal") == h

	# 9. only while Normal: Gagal (backing off) skips without asking or writing
	rusak(a)
	salinan.tulis_status({"tahap": "Gagal", "alasan": "jaringan"})
	awan.panggil.clear()
	assert cocokkan(awan, h, h)["hasil"] == "lewat" and not awan.panggil
	assert frappe.db.get_value(RT, a, "tebal_cat") != asli["tebal_cat"]
	# an old cloud backup (the probe's cursor is refused): stop with the puller's code, nothing repaired
	for kode in ("kursor-di-depan", "kursor-terlalu-lama"):
		normal()
		awan.tarik_galat = salinan.KursorDitolak(417, kode)
		awan.panggil.clear()
		hasil = cocokkan(awan, h, h)
		assert (hasil["hasil"], hasil["alasan"]) == ("berhenti", kode), hasil
		assert [p[0] for p in awan.panggil] == ["tarik"] and status() == ("Berhenti", kode), status()
		assert frappe.db.get_value(RT, a, "tebal_cat") != asli["tebal_cat"], "an old cloud repaired the copy"
	awan.tarik_galat = None

	# 10. Review Focus 4: an empty cloud, or one with far fewer rows, stops before repairing anything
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

	# 11. a malformed summary: stop, nothing written
	for isi in (
		{"User": {"": [1, "0" * 16]}},
		{**awan.r, RT: {"x' or 1=1": [1, "0" * 16]}},
		{**awan.r, RT: {f"{pf}|2001-01-01": [1, "0" * 16]}},  # outside the asked range
		{**awan.r, "Kunjungan SPBE": {f"{_SPBE}|2001-01-01": [1, "0" * 16]}},  # a SPBE day outside it too
		{**awan.r, "Kunjungan SPBE": {"7": [1, "0" * 16]}},  # a bucket key: no longer the shape
		{**awan.r, "Plant Floor": {"": [1, "xyz"]}},
		{**awan.r, "Plant Floor": {"": [True, "0" * 16]}},
		{**awan.r, "Plant Floor": []},
	):
		normal()
		palsu = _AwanPalsu(h, h, isi=isi)
		hasil = cocokkan(palsu, h, h)
		assert hasil["hasil"] == "berhenti" and hasil["alasan"] == "ringkasan-bentuk", (isi.keys(), hasil)
		assert not palsu.jenis("daftar") and status() == ("Berhenti", "ringkasan-bentuk")

	# 12. the scheduled runs. malam asks the last 35 days. penuh sweeps back in 35-day windows, the whole DocTypes
	# in the first only, until JENDELA_KOSONG empty windows: a cloud retest older than every local one is repaired
	from bpt.replikasi import sumber

	normal()
	hidup = _AwanPalsu(h, h, hidup=True)
	assert malam(hidup) == "ok", "malam"
	assert hidup.jenis("ringkasan") == [
		("ringkasan", frappe.utils.add_days(hari, -(HARI_MALAM - 1)).isoformat(), hari.isoformat())
	], hidup.jenis("ringkasan")

	tertua = frappe.db.sql("select min(`tanggal`) from `tabRetest Tabung`")[0][0]
	tua = frappe.utils.add_days(tertua, -50)
	r_tua = nama[-1]
	frappe.db.sql("update `tabRetest Tabung` set `tanggal` = %s where `name` = %s", (tua, r_tua))
	kunci_tua = f"{pf}|{tua.isoformat()}"
	hidup = _AwanPalsu(h, h, hidup=True)
	hidup.timpa(kunci_tua)
	d_tua = hidup.d[(RT, kunci_tua)]
	frappe.db.sql("delete from `tabJejak Proses Tabung` where `parent` = %s", r_tua)
	frappe.db.sql("delete from `tabRetest Tabung` where `name` = %s", r_tua)
	assert frappe.db.sql("select min(`tanggal`) from `tabRetest Tabung`")[0][0] > tua
	assert penuh(hidup) == "ok", "penuh"
	assert daftar(RT, kunci_tua) == d_tua, "penuh did not repair a cloud retest older than every local one"
	jendela = [(date.fromisoformat(p[1]), date.fromisoformat(p[2])) for p in hidup.jenis("ringkasan")]
	assert jendela == list(jendela_penuh(hari))[: len(jendela)], jendela
	assert all((s - d).days < min(HARI_MALAM, sumber.RENTANG_MAKS) for d, s in jendela)
	i_tua = next(i for i, (d, s) in enumerate(jendela) if d <= tua <= s)
	assert len(jendela) == i_tua + 1 + JENDELA_KOSONG, (len(jendela), i_tua)
	daftar_utuh = {p[1] for p in hidup.jenis("daftar")}
	assert daftar_utuh <= set(HARIAN), f"whole DocTypes compared after the first window: {daftar_utuh}"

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
