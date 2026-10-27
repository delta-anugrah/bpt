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
