"""The change log of the hybrid split: which replicated records changed, in commit order (spec §6.1).

Why a log and not "modified > last sync": a row's `modified` is set when the transaction starts, but the row
becomes visible when it commits, so a slow transaction can commit a row with an older `modified` after a
reader has moved past it. The log row is written in the same transaction as the change; its `urutan` is assigned
later by the sequencer at the start of each `tarik`, under GET_LOCK (spec §6.1), so a reader that follows `urutan`
never skips a change.

Only mode `sumber` records, and only DocTypes in `skema.REPLIKA`. A child row is recorded as its parent.
"""

import re
import time
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import frappe

from bpt.replikasi import konfig, konfig_uji, mode, skema

JENIS = ("simpan", "hapus", "ganti_nama", "gabung")  # gabung = rename with merge

_SEQ = "log_replikasi_id_seq"
_BATCH = 1000


def _aktif(doctype: str) -> bool:
	return mode() == "sumber" and doctype in skema.REPLIKA


def _sisip(doctype: str, baris: list[tuple], db=None) -> None:
	"""One multi-row INSERT of (nama, jenis, nama_lama) rows, in the caller's transaction (on `db`, default
	frappe.db; `_check` passes a second connection)."""
	db = db or frappe.db
	user = frappe.session.user
	now = frappe.utils.now()
	satu = f"(nextval(`{_SEQ}`), %s, %s, %s, %s, NULL, %s, %s, %s, %s, 0, 0)"
	for i in range(0, len(baris), _BATCH):
		potong = baris[i : i + _BATCH]
		nilai = []
		for nama, jenis, lama in potong:
			nilai += [doctype, nama, jenis, lama, now, now, user, user]
		db.sql(
			"insert into `tabLog Replikasi` (name, ref_doctype, nama, jenis, nama_lama, urutan, creation, "
			"modified, modified_by, owner, docstatus, idx) values " + ", ".join([satu] * len(potong)),
			nilai,
		)


def catat(doctype: str, nama: str, jenis: str = "simpan", nama_lama: str | None = None) -> None:
	"""Record one change; a no-op unless mode is sumber and `doctype` is a replicated parent DocType."""
	if not _aktif(doctype):
		return
	assert jenis in JENIS, jenis
	_sisip(doctype, [(nama, jenis, nama_lama)])


def catat_banyak(doctype: str, nama: Iterable[str], jenis: str = "simpan") -> None:
	"""Record many changes of one kind, 1,000 rows per INSERT (for bulk writes that skip doc_events)."""
	if not _aktif(doctype):
		return
	assert jenis in JENIS, jenis
	baris = [(n, jenis, None) for n in nama]
	if baris:
		_sisip(doctype, baris)


def catat_doc(doc, method=None, *args) -> None:
	"""doc_events "*" handler: on_change -> simpan, after_delete -> hapus, after_rename -> ganti_nama/gabung."""
	if mode() != "sumber":
		return
	dt, nama = doc.doctype, doc.name
	if getattr(doc, "parenttype", None) and dt in skema.ANAK:
		dt, nama = doc.parenttype, doc.parent
		catat(dt, nama)  # any of on_change, after_delete, after_rename changes the parent
		return
	if method == "on_change":
		if not doc.flags.in_delete:
			catat(dt, nama)
	elif method == "after_delete":
		catat(dt, nama, "hapus")
	elif method == "after_rename":
		lama, baru, gabung = args[:3]
		catat(dt, baru, "gabung" if gabung else "ganti_nama", lama)


def tolak_gabung(doc, method=None, lama=None, baru=None, gabung=False, *args, **kwargs) -> None:
	"""doc_events "*" before_rename: no merge of a replicated record outside mode tunggal. The copy never merges
	(`periksa` refuses a `gabung` row), so a merge on the cloud would stop it for good; Desk's rename dialog offers
	"merge with existing" for Workstation, Workstation Type and Plant Floor. Company too, though it is not replicated: the
	Developer menu opens it on the cloud (Abel 2026-12-27) and a merge would hand one PT's customers and sites to the other
	PT's owner. An unknown mode refuses too (fail
	closed, like the copy's fences); a standalone site is unaffected."""
	if mode() == "tunggal" or doc.doctype not in (*skema.REPLIKA, "Company"):
		return
	if isinstance(gabung, str):
		gabung = gabung.strip().lower() not in ("", "0", "false")
	if gabung:
		frappe.throw(
			"Menggabungkan PT tidak diizinkan: hak akses kedua pemiliknya akan tercampur."
			if doc.doctype == "Company"
			else "Menggabungkan data tidak diizinkan: salinan on-prem tidak bisa mengikutinya. Ganti nama saja.",
			frappe.ValidationError,
		)


KUNCI = (
	"bpt_replikasi_urutan"  # GET_LOCK name prefix; `_kunci()` adds the database (lock names are server-wide)
)


def _kunci() -> str:
	"""This site's sequencer lock: one sequencer per database, not one for every site on the server."""
	return f"{KUNCI}:{frappe.conf.db_name}"


def urutan_terakhir() -> int:
	"""The highest number given so far, 0 when none."""
	return frappe.db.sql("select coalesce(max(urutan), 0) from `tabLog Replikasi`")[0][0]


def urutan_terendah() -> int:
	"""The lowest number still in the log (rows below it were purged), 0 when none is numbered."""
	return frappe.db.sql("select coalesce(min(urutan), 0) from `tabLog Replikasi`")[0][0]


def tanda(urutan: int) -> str:
	"""The fingerprint of the log row numbered `urutan` (spec §6.2): its name (autoincrement) and its `creation` to
	the microsecond. "" for 0 or a number no row holds. A cloud restored from a backup numbers new rows again from
	its old maximum and reuses autoincrement names, but their `creation` differs: the copy's cursor then no longer
	matches the row at its number."""
	if not urutan:
		return ""
	baris = frappe.db.sql(
		"select `name`, `creation` from `tabLog Replikasi` where `urutan` = %s", (int(urutan),), as_dict=True
	)
	if len(baris) != 1 or not baris[0].creation:
		return ""
	return f"{baris[0].name}:{baris[0].creation:%Y-%m-%d %H:%M:%S.%f}"


def tanda_kursor(urutan: int | None = None) -> dict:
	"""Bench only, on the cloud (mode sumber, System Manager): the cursor and fingerprint a copy is set to with
	`salinan.setel_kursor` (recovery from "Kursor terlalu lama" or a restored cloud; runbook in
	.claude/rules/replikasi.md). Numbers pending rows first; `urutan` None means the newest numbered row."""
	if mode() != "sumber":
		frappe.throw("tanda_kursor hanya untuk mode sumber", frappe.ValidationError)
	if "System Manager" not in frappe.get_roles():
		frappe.throw("Hanya untuk System Manager.", frappe.PermissionError)
	urutkan()
	if urutan is None:
		urutan = urutan_terakhir()
	if isinstance(urutan, bool) or not isinstance(urutan, int) or urutan < 0:
		frappe.throw("urutan harus bilangan bulat >= 0", frappe.ValidationError)
	t = tanda(urutan)
	if urutan and not t:
		frappe.throw("Tidak ada baris log dengan urutan itu.", frappe.ValidationError)
	return {"kursor": urutan, "tanda": t}


def _beri_urutan(maks: int = 50_000) -> int:
	"""Number up to `maks` unnumbered rows that this transaction can see, in name order; return how many.

	The rows are found by a consistent read (no lock), so a row of a transaction that has not committed is
	simply not there yet and gets a higher number later. The UPDATE names every row by primary key: an UPDATE
	`where urutan is null` would be a locking range scan and wait on the rows an open transaction inserted.
	"""
	nama = frappe.db.sql(
		"select name from `tabLog Replikasi` where urutan is null order by name limit %s", maks, pluck=True
	)
	dasar = urutan_terakhir()
	for i in range(0, len(nama), _BATCH):
		potong = nama[i : i + _BATCH]
		nilai = []
		for j, n in enumerate(potong, start=dasar + i + 1):
			nilai += [n, j]
		frappe.db.sql(
			"update `tabLog Replikasi` set urutan = case name "
			+ " ".join(["when %s then %s"] * len(potong))
			+ " end where name in ("
			+ ", ".join(["%s"] * len(potong))
			+ ")",
			[*nilai, *potong],
		)
	return len(nama)


def urutkan(maks: int = 50_000) -> int:
	"""The sequencer (spec 6.1): number the committed, unnumbered log rows; return how many (0 when busy).

	It COMMITS the caller's transaction, twice: call it only at the start of a request (`tarik`), never from a
	doc_event or with work of your own open. Inside a hook Frappe turns `commit()` into a silent no-op, so the
	numbers would be released with the lock uncommitted; it refuses there. On any error it rolls back before
	releasing the lock, so no uncommitted number outlives the lock (`urutan` is not unique; a second sequencer
	would hand out the same numbers again).

	`get_lock(..., 0)` does not wait: if another `tarik` is numbering, this one reads what is numbered already
	instead of queueing behind it. Under the lock, commit first so the read below starts a fresh snapshot
	(REPEATABLE READ takes it at the first read after START TRANSACTION) that sees every row committed so far,
	including the numbers the previous holder committed before releasing the lock.
	"""
	if frappe.db._disable_transaction_control:
		frappe.throw("urutkan cannot run inside a doc_event: commit is disabled there")
	kunci = _kunci()
	if frappe.db.sql("select get_lock(%s, 0)", kunci)[0][0] != 1:
		return 0
	try:
		frappe.db.commit()
		n = _beri_urutan(maks)
		frappe.db.commit()
		return n
	except BaseException:
		frappe.db.rollback()
		raise
	finally:
		frappe.db.sql("select release_lock(%s)", kunci)


RETENSI_HARI = 30  # a numbered row is purged only after this many days (spec 6.1)
_KURSOR = "bpt_replikasi_kursor:"  # Redis key prefix of a client's confirmed cursor
_POTONG = 10_000


def isi_awal(doctype: tuple[str, ...] | None = None) -> dict[str, int]:
	"""Log a `simpan` for every existing record of each replicated DocType; run once when the cloud enters mode
	sumber, so a puller starting from cursor 0 receives the data that existed before the log did.

	DocTypes go in `REPLIKA` order (links exist before the record), names by `creation`, 10,000 per chunk with a
	commit per chunk. `doctype` narrows it (for `_check`). Returns the count per DocType."""
	if mode() != "sumber":
		frappe.throw("isi_awal hanya untuk mode sumber", frappe.ValidationError)
	if doctype is not None and not isinstance(doctype, (tuple, list)):
		frappe.throw("doctype harus tuple atau list", frappe.ValidationError)
	hasil = {}
	for dt in skema.REPLIKA:
		if doctype is not None and dt not in doctype:
			continue
		nama = frappe.db.sql(f"select name from `tab{dt}` order by creation, name", pluck=True)
		for i in range(0, len(nama), _POTONG):
			catat_banyak(dt, nama[i : i + _POTONG])
			frappe.db.commit()
		hasil[dt] = len(nama)
	return hasil


def konfirmasi(user: str, kursor: int) -> None:
	"""Remember the highest cursor `user` has confirmed (it never goes back). Kept in Redis: `set_default`
	would clear the whole site cache. A lost key means "no confirmation", which only stops purging (safe)."""
	kursor = int(kursor)
	if kursor < 0:
		frappe.throw("kursor tidak boleh negatif", frappe.ValidationError)
	lama = frappe.cache.get_value(_KURSOR + user) or 0
	frappe.cache.set_value(_KURSOR + user, max(lama, kursor))


def bersihkan() -> int:
	"""Daily job: delete numbered log rows every client has confirmed and that are older than RETENSI_HARI.

	The bound is the lowest confirmed cursor over `bpt_replikasi_klien`; no clients, or one that never confirmed,
	means 0. Only rows below it go: the row AT a confirmed cursor stays, since `tarik` checks the copy's cursor
	against that row's fingerprint (`tanda`). The newest numbered row always stays too, so numbering never restarts.
	It takes the sequencer's lock without waiting and skips (0) when busy, so it never runs beside `urutkan`.
	Returns how many rows were deleted."""
	if mode() != "sumber":
		return 0
	if frappe.db._disable_transaction_control:
		frappe.throw("bersihkan cannot run inside a doc_event: commit is disabled there")
	klien = konfig("bpt_replikasi_klien")
	if not isinstance(klien, dict) or not klien:
		return 0
	kursor = [frappe.cache.get_value(_KURSOR + u) for u in klien]
	if not kursor or any(k is None for k in kursor):
		return 0
	kunci = _kunci()
	if frappe.db.sql("select get_lock(%s, 0)", kunci)[0][0] != 1:
		return 0
	try:
		frappe.db.commit()
		batas = min(min(kursor), urutan_terakhir())
		batas_waktu = frappe.utils.add_days(frappe.utils.now(), -RETENSI_HARI)
		total = 0
		while True:
			nama = frappe.db.sql(
				"select name from `tabLog Replikasi` where urutan < %s and creation < %s order by urutan limit %s",
				(batas, batas_waktu, _POTONG),
				pluck=True,
			)
			if not nama:
				return total
			frappe.db.sql(
				"delete from `tabLog Replikasi` where name in (" + ", ".join(["%s"] * len(nama)) + ")", nama
			)
			frappe.db.commit()
			total += len(nama)
	except BaseException:
		frappe.db.rollback()
		raise
	finally:
		frappe.db.sql("select release_lock(%s)", kunci)


# --- allowlist begin (the scanner skips this block, so its keys need no entries of their own)
# (path relative to the repo root, matched text) -> (how many times it occurs there, why it is safe without a
# log row). A different count is reported, so a new copy of the same text cannot hide behind an entry.
TULIS_TERCATAT: dict[tuple[str, str], tuple[int, str]] = {
	("bpt/pengiriman.py", "update `tabTabung LPG`"): (1, "_pindah: logged by catat_banyak right after"),
	("bpt/pengiriman.py", 'frappe.db.set_value("Tabung LPG"'): (2, "_check test setup, rolled back"),
	("bpt/laporan_layar.py", 'frappe.db.set_value("Dokumen SPBE"'): (1, "_check test setup, rolled back"),
	("bpt/laporan_layar.py", 'frappe.db.set_value("SPBE"'): (2, "_check test setup, rolled back"),
	("bpt/cctv.py", 'frappe.db.set_value("SPBE"'): (2, "_check test setup, rolled back"),
	("bpt/akun_pc.py", 'frappe.db.set_value("Plant Floor"'): (1, "_check: a long bpt_kode, rolled back"),
	("bpt/retest_demo.py", 'frappe.db.set_value("Plant Floor"'): (
		6,
		"_check: a deactivated or non-sample BPT (single and Semua), rolled back",
	),
	("bpt/bengkel.py", "update `tabPlant Floor`"): (
		2,
		"_check_paralel: a second connection marks SMD deactivated and puts it back in finally; tunggal site only "
		"(mode tunggal records no log)",
	),
	("bpt/bengkel.py", "insert into `tabPlant Floor`"): (
		1,
		"_check_paralel: a second connection commits a bare SPBE site (two tabs, one PT); tunggal site only "
		"(mode tunggal records no log)",
	),
	("bpt/bengkel.py", "delete from `tabPlant Floor`"): (1, "_check_paralel: removes that throwaway site in finally"),
	("bpt/bengkel.py", 'frappe.db.set_value("Plant Floor"'): (
		2,
		"_cek_nonaktif_lokasi (inside _check): an SPBE site's bpt_nonaktif set and put back, rolled back",
	),
	("bpt/dokumen_spbe.py", "insert into `tabDokumen SPBE`"): (
		1,
		"_check_paralel: a second connection commits a throwaway row and deletes it in finally; tunggal site only "
		"(mode tunggal records no log)",
	),
	("bpt/dokumen_spbe.py", "delete from `tabDokumen SPBE`"): (1, "_check_paralel: removes that throwaway row"),
	("bpt/spbe.py", "update `tabDokumen SPBE`"): (
		1,
		"_uji_tarik: ages the check's own rows past SETTLE, inside _check_kirim's rollback",
	),
	("bpt/spbe.py", 'frappe.db.set_value("Dokumen SPBE"'): (
		2,
		"_uji_cek: flips belum_lengkap (`tidak` in skema, never sent) and back, inside _check_kirim's rollback",
	),
	("bpt/spbe.py", "frappe.db.set_value(INDUK,"): (
		3,
		"Kunjungan SPBE's foto_masuk, `tidak` in skema (never sent): _check_foto_lihat (rolled back); _check_foto sets "
		"and clears deleted_at inside its rollback",
	),
	("bpt/spbe.py", "frappe.db.set_value(dt,"): (
		1,
		"unggah_foto: a visit's (`tidak` in skema) or a gate event's (not replicated) photo field, update_modified=False",
	),
	("bpt/spbe.py", 'frappe.db.set_value("Awak SPBE"'): (
		5,
		"_wajah and lupa_wajah: the Face ID status `wajah_di` (`tidak` in skema), update_modified=False; _uji_awak's test rows, "
		"inside _check_kirim's rollback",
	),
	("bpt/spbe.py", "frappe.db.set_value(kejadian.DT,"): (1, "_check_foto_lihat (rolled back): the event is not replicated"),
	("bpt/wajah_gagal.py", 'frappe.db.set_value("SPBE"'): (2, "_uji: links its own test SPBE to a site, rolled back"),
	("bpt/master_spbe.py", "update `tab{"): (
		2,
		"_uji_tarik: ages the check's own master rows past SETTLE, inside _check's rollback; segarkan: logged by"
		" catat_banyak right after",
	),
	('bpt/master_spbe.py', 'frappe.db.set_value("SPBE"'): (
		3,
		"_uji_admin: flips the gate row's daftar_tablet (`tidak` in skema, never sent) inside _check's rollback",
	),
	("bpt/setup.py", '_bulk("Tabung LPG"'): (1, "seed: _bulk logs its rows"),
	("bpt/setup.py", '_bulk("Retest Tabung"'): (1, "seed: _bulk logs its rows"),
	("bpt/setup.py", '_bulk("Jejak Proses Tabung"'): (1, "seed: a child row; its parent is logged by _bulk"),
	("bpt/setup.py", "update `tabTabung LPG`"): (1, "_seed_stok: logged by catat_banyak right after"),
	("bpt/patches/jejak_tanpa_sudut.py", "update `tabJejak Proses Tabung`"): (
		1,
		"patch: a child row; its parents are logged by catat_banyak right after",
	),
	("bpt/patches/dokumen_bentrok_lama.py", 'frappe.db.bulk_update("Dokumen SPBE"'): (
		1,
		"patch: logged by catat_banyak right after",
	),
	("bpt/patches/master_spbe_mor.py", 'frappe.db.bulk_update("Perusahaan SPBE"'): (1, "patch: logged by catat_banyak right after"),
	("bpt/patches/master_spbe_mor.py", 'frappe.db.bulk_update("Kendaraan SPBE"'): (1, "patch: logged by catat_banyak right after"),
	("bpt/patches/master_spbe_mor.py", 'frappe.db.bulk_update("Awak SPBE"'): (1, "patch: logged by catat_banyak right after"),
	("bpt/setup.py", 'frappe.db.set_value("Plant Floor"'): (
		1,
		"pasang_situs: logged by catat right after",
	),
	("bpt/stok.py", 'frappe.db.set_value("Plant Floor"'): (1, "ensure_masters: logged by catat right after"),
	(
		"bpt/asisten.py",
		'frappe.db.set_value("Tabung LPG"',
	): (2, "_check probe of lock 4 (refused) and a write undone by rollback"),
	("bpt/asisten.py", "update `tabTabung LPG`"): (1, "_check probe of lock 4: the database refuses it"),
	("bpt/utils.py", "update `tabWorkstation Type`"): (1, "_check probe: a name past validate, rolled back"),
	("bpt/utils.py", "update `tabPlant Floor`"): (1, "_check probe: a bpt_kode past validate, rolled back"),
	("bpt/utils.py", "update `tabSPBE`"): (1, "_check probe: a SPBE kota past validate, rolled back"),
	("bpt/peran.py", "update `tab{"): (
		2,
		"_check probe on Alokasi Tabung, which is not replicated; rolled back",
	),
	("bpt/peran.py", 'frappe.db.set_value("Plant Floor"'): (2, "_check: L1 moved-BPT probe, rolled back"),
	("bpt/peran.py", 'frappe.db.set_value("Workstation"'): (
		3,
		"_cek_spbe_kosong: a throwaway SPBE station's downtime start; _cek_tulis_max: a station's site emptied and put"
		" back; rolled back",
	),
	("bpt/asisten.py", 'frappe.db.set_value("Plant Floor"'): (
		1,
		"_check_topik: the sample SPBE made a real one (no scale data), rolled back",
	),
	("bpt/setup.py", "update `tabPlant Floor`"): (
		1,
		"ensure_setup: bpt_jenis backfill, logged by catat_banyak right after",
	),
	("bpt/setup.py", 'frappe.db.set_value("Workstation"'): (1, "_isi_kunci: logged by catat right after"),
	("bpt/replikasi/simpan.py", "insert into `tab{"): (1, "simpan: logged by catat_banyak at its end"),
	("bpt/replikasi/arsip.py", "delete from `tab{"): (
		2,
		"arsipkan moves parents and children into Arsip Replikasi: runs only in mode salinan, "
		"where the change log is off",
	),
	("bpt/replikasi/arsip.py", "insert into `tab{"): (
		1,
		"_sisip (pulihkan) puts archived rows back: runs only in mode salinan, where the change log is off",
	),
	(
		"bpt/replikasi/simpan.py",
		"delete from `tab{",
	): (1, "simpan: children of a parent that simpan logs at its end"),
	(
		"bpt/blokir.py",
		"frappe.qb.update(",
	): (4, "writes DocType.restrict_to_domain and Role.restrict_to_domain, neither DocType is replicated"),
	("bpt/akses.py", "frappe.db.delete(tabel,"): (
		3,
		"_check: Akses Peran rows (Setelan Akses's switches, not replicated), rolled back",
	),
	("bpt/replikasi/cocok.py", "update `tabRetest Tabung`"): (
		5,
		"_check and _check_salinan: drift that skips the log on purpose (the hash must see it), rolled back",
	),
	("bpt/replikasi/cocok.py", "update `tabWorkstation`"): (
		1,
		"_check_salinan: a status set like ERPNext's Job Card (no log row), rolled back",
	),
	("bpt/replikasi/cocok.py", "delete from `tabRetest Tabung`"): (
		2,
		"_check_salinan: records lost on the copy (one older than every other), to be repaired; rolled back",
	),
	("bpt/replikasi/cocok.py", "delete from `tabJejak Proses Tabung`"): (
		2,
		"_check_salinan: the lost records' trails, to be repaired; rolled back",
	),
	("bpt/replikasi/cocok.py", "insert into `tabRetest Tabung`"): (
		1,
		"_check_salinan: a record only the copy has, to be reported; rolled back",
	),
	("bpt/replikasi/cocok.py", "update `tabJejak Proses Tabung`"): (
		1,
		"_check: a child change that skips the log on purpose (the hash must see it), rolled back",
	),
	("bpt/replikasi/cocok.py", "insert into `tabSPBE`"): (1, "_isi_spbe: the checks' test SPBE, rolled back"),
	("bpt/replikasi/cocok.py", "insert into `tabKunjungan SPBE`"): (
		1,
		"_isi_spbe: test visits on two days and a NULL date, rolled back",
	),
	("bpt/replikasi/cocok.py", "insert into `tab{"): (
		1,
		"_isi_spbe: a test Transaksi and Override SPBE row, rolled back",
	),
	("bpt/replikasi/cocok.py", "update `tabKunjungan SPBE`"): (
		2,
		"_check and _check_salinan: test visits' drift that skips the log on purpose (the hash must see it), rolled back",
	),
	("bpt/replikasi/cocok.py", "delete from `tabKunjungan SPBE`"): (
		1,
		"_check_salinan: a test visit lost on the copy, to be repaired; rolled back",
	),
	("bpt/replikasi/cocok.py", "delete from `tab{"): (
		1,
		"_hapus_spbe: the test SPBE's data rows, rolled back",
	),
	("bpt/replikasi/cocok.py", "delete from `tabSPBE`"): (1, "_hapus_spbe: the test SPBE, rolled back"),
	("bpt/replikasi/log.py", 'frappe.db.set_value("Tabung LPG"'): (
		1,
		"the scanner probe in _check: a test string",
	),
	("bpt/replikasi/log.py", "update `tabRetest Tabung`"): (1, "the scanner probe in _check: a test string"),
	("bpt/replikasi/log.py", 'frappe.db.bulk_update("Retest Tabung"'): (
		1,
		"the scanner probe in _check: a test string",
	),
	("bpt/replikasi/log.py", "frappe.db.set_value(dt,"): (1, "the scanner probe in _check: a test string"),
	("bpt/alokasi.py", "frappe.db.set_value(DT,"): (5, "Alokasi Tabung, which is not replicated"),
	("bpt/baca_manual.py", "frappe.db.set_value(DT,"): (3, "_check: Baca Kamera, not replicated, rolled back"),
	("bpt/baca_manual.py", "frappe.db.set_value( DT,"): (3, "_check: Baca Kamera, not replicated, rolled back"),
	("bpt/baca_manual.py", 'frappe.db.set_value( "Retest Tabung"'): (1, "_check: a sample read's id_mesin, rolled back"),
	("bpt/baca_manual.py", 'frappe.db.set_value("Retest Tabung"'): (
		1,
		"_check: a simulated read settled NG (Simulasi salah baca), rolled back",
	),
	("bpt/replikasi/sumber.py", "frappe.db.set_value( DT,"): (
		1,
		"alokasi: the copy's push on the cloud; Alokasi Tabung tidak di REPLIKA (design §6.6)",
	),
	("bpt/replikasi/salinan.py", "frappe.db.delete(DT,"): (
		1,
		"_check_alokasi drops its duplicate Alokasi Tabung row (not replicated); rolled back",
	),
	("bpt/replikasi/sumber.py", "frappe.db.set_value(al.DT,"): (
		1,
		"_check unlinks an Alokasi Tabung row (not replicated) for the renamed-BPT case; put back in finally",
	),
	("bpt/replikasi/sumber.py", "frappe.db.set_value(DT_ALOKASI,"): (
		1,
		"_check puts back the Alokasi Tabung rows its push changed; Alokasi Tabung tidak di REPLIKA",
	),
	("bpt/replikasi/sumber.py", "frappe.db.set_value(spk.DT,"): (
		1,
		"spk: the copy's push updates an SPK's metadata on the cloud; Surat Perintah Kerja is not replicated (skema)",
	),
	("bpt/replikasi/sumber.py", "frappe.db.delete(spk.DT,"): (
		1,
		"_check drops its SPK-CEK rows; Surat Perintah Kerja is not replicated (skema)",
	),
	("bpt/replikasi/salinan.py", "frappe.db.set_value(DT,"): (
		5,
		"_check_spk stamps modified, a bad nomor and a wrong sidik on its SPKs; Surat Perintah Kerja is not"
		" replicated; rolled back",
	),
	("bpt/setup.py", "frappe.db.bulk_insert(doctype,"): (1, "_bulk: logs its rows right after"),
	("bpt/setup.py", 'frappe.db.bulk_update("Retest Tabung"'): (
		1,
		"isi_proses_contoh: logged by catat_banyak at its end",
	),
	("bpt/setup.py", "frappe.db.delete(J,"): (
		2,
		"isi_proses_contoh: Jejak rows of retests it logs at its end",
	),
	("bpt/setup.py", "frappe.db.set_value(J,"): (
		1,
		"isi_proses_contoh: Jejak rows of retests it logs at its end",
	),
	(
		"bpt/replikasi/log.py",
		'_bulk("Workstation Type"',
	): (1, "_check calls setup._bulk, which logs it; asserted there"),
	("bpt/perangkat.py", "frappe.db.set_value( DOCTYPE,"): (
		3,
		"aktivasi, jaga (sidik_lama cleared), lapor; _check_umur's alarm fixture: Perangkat Lokasi is not replicated"
		" (skema)",
	),
	("bpt/hapus.py", "insert into `tabPlant Floor`"): (
		1,
		"_check_paralel: a second connection commits a bare BPT site and deletes it in finally; tunggal site only"
		" (Log Replikasi asserted empty)",
	),
	("bpt/hapus.py", "delete from `tabPlant Floor`"): (1, "_check_paralel: removes that throwaway site in finally"),
	("bpt/hapus.py", "frappe.db.set_value(perangkat.DOCTYPE,"): (
		3,
		"_check and _check_lokasi (rolled back): Perangkat Lokasi is not replicated (skema)",
	),
	("bpt/perangkat.py", "frappe.db.set_value(DOCTYPE,"): (
		9,
		"perpanjang, cabut; _check, _check_aktivasi and _check_umur (rolled back, the alarm's drain race included): Perangkat"
		" Lokasi is not replicated (skema)",
	),
	("bpt/bengkel.py", "frappe.db.set_value( perangkat.DOCTYPE,"): (
		2,
		"aktifkan(0) clears waiting activation codes, its BPT's PCs and its SPBE's PC SPBEs: Perangkat Lokasi is not"
		" replicated (skema)",
	),
	("deploy/droplet/hapus_contoh.py", "delete from `tab{"): (
		1,
		"wipes the sample BPTs before a reseed on new layouts; refused unless mode tunggal (no change log)",
	),
	("deploy/droplet/hapus_contoh.py", 'frappe.db.set_value("Plant Floor"'): (
		2,
		"resets bpt_operator_keliling in mode tunggal only (no change log); --cek's non-sample probe, rolled back",
	),
	("bpt/perangkat.py", 'frappe.db.set_value("Plant Floor"'): (
		11,
		"_check_aktivasi and _check_umur: a deactivated bengkel on a tunggal check site, and the alarm's and the"
		" no-account replay's empty bpt_kode (no change log), put back, rolled back",
	),
	("bpt/rilis.py", "frappe.db.set_value( perangkat.DOCTYPE,"): (
		3,
		"atur, sekarang, bawaan move a PC's update target: Perangkat Lokasi is not replicated (skema)",
	),
	("bpt/rilis.py", "frappe.db.set_value(perangkat.DOCTYPE,"): (
		10,
		"rilis._check's PC fixtures (rolled back): Perangkat Lokasi is not replicated (skema)",
	),
	("bpt/rilis.py", "frappe.db.set_value(DOCTYPE,"): (
		1,
		"a release's status: Rilis Perangkat is not replicated (skema)",
	),
	("bpt/cctv.py", "frappe.db.delete(perangkat.DOCTYPE,"): (
		2,
		"cctv's PC-state test helpers (dev *.localhost only): throwaway PCs; Perangkat Lokasi is not replicated (skema)",
	),
	("bpt/cctv.py", "frappe.db.set_value(perangkat.DOCTYPE,"): (
		2,
		"cctv's PC-state test helpers: a throwaway PC's terakhir_lapor; Perangkat Lokasi is not replicated (skema)",
	),
	("bpt/kejadian.py", "frappe.db.set_value(DT,"): (
		5,
		"bersihkan: photos past their age cleared; Kejadian Gate SPBE is not replicated (skema); isi_uji (bench only): two test rows; _check_laporan: two, rolled back",
	),
	("bpt/kejadian.py", "frappe.db.delete(DT,"): (
		3,
		"bersihkan: events past a year; not replicated, and no Deleted Document wanted; hapus_spbe: a deleted SPBE's, its"
		" Deleted Document rows inserted; isi_uji (bench only): the test SPBE's old rows",
	),
	("bpt/wajah_gagal.py", "frappe.db.delete(DT,"): (
		1,
		"_buang: failed face scans past 30 days or of a deleted SPBE; Wajah Gagal SPBE is not replicated (skema)",
	),
	("bpt/hapus.py", "frappe.db.set_value(kejadian.DT,"): (
		1,
		"_kunjungan: a deleted visit's events keep, without the visit; Kejadian Gate SPBE is not replicated (skema)",
	),
	("bpt/pantau.py", "frappe.db.set_value(dt,"): (1, "_uji (rolled back): the test day's own rows"),
	("bpt/pantau.py", "frappe.db.set_value(\"SPBE\""): (2, "_uji (rolled back): the bench gate row's site link moved to the test SPBE"),
	("bpt/pantau.py", "frappe.db.set_value(kejadian.DT,"): (1, "_uji (rolled back): a test event; not replicated"),
	("bpt/pantau.py", "frappe.db.set_value(perangkat.DOCTYPE,"): (2, "_uji (rolled back): a throwaway PC's report times; not replicated"),
	("bpt/pantau.py", "frappe.db.delete(\"Override SPBE\""): (1, "_uji (rolled back): the test day's own row"),
}
# --- allowlist end

_SENDIRI = "bpt/replikasi/log.py"  # only this file may hide a block from the scanner
_ALLOWLIST = re.compile(r"# --- allowlist begin.*?# --- allowlist end", re.S)
_SQL = r"(?:update|insert\s+into|delete\s+from|replace\s+into)\s+"


def _pola() -> re.Pattern:
	"""One pattern for every way to write a replicated DocType (or an unknown table) behind doc_events' back."""
	nama = "|".join(re.escape(d) for d in [*skema.REPLIKA, *skema.ANAK])
	return re.compile(
		rf"{_SQL}`tab(?:{nama})`"  # SQL on a known table
		rf"|{_SQL}`tab\{{"  # SQL on a table whose name is a variable
		rf"|frappe\.db\.(?:set_value|delete|bulk_insert|bulk_update)\(\s*[\"'](?:{nama})[\"']"
		# a doctype in a variable may be a replicated one at run time: every such write must be accounted for
		r"|frappe\.db\.(?:set_value|delete|bulk_insert|bulk_update)\(\s*[A-Za-z_][\w.]*\s*,"
		rf"|_bulk\(\s*[\"'](?:{nama})[\"']"
		r"|frappe\.qb\.update\(",
		re.I,
	)


def _pindai(teks: str) -> list[str]:
	"""The pieces of `teks` that write a replicated DocType (or a variable table) without going through doc_events."""
	return [re.sub(r"\s+", " ", m.group(0)) for m in _pola().finditer(teks)]


def _ganjil(rel: str, teks: str) -> list[str]:
	"""Findings of one file's text: matches whose count differs from the allowlist, as "path: text (n, expected m)"."""
	if rel == _SENDIRI:
		teks = _ALLOWLIST.sub("", teks)
	hasil = []
	for potong, n in sorted(Counter(_pindai(teks)).items()):
		harap = TULIS_TERCATAT.get((rel, potong), (0, ""))[0]
		if n != harap:
			hasil.append(f"{rel}: {potong} (found {n}, allowed {harap})")
	return hasil


def tulis_tak_tercatat() -> list[str]:
	"""Writes found in bpt/**/*.py and deploy/**/*.py that TULIS_TERCATAT does not cover, as "path: text"."""
	akar = Path(__file__).resolve().parents[2]
	hasil = []
	for pola in ("bpt/**/*.py", "deploy/**/*.py"):
		for f in sorted(akar.glob(pola)):
			hasil += _ganjil(f.relative_to(akar).as_posix(), f.read_text())
	# an allowlist entry whose text is gone is stale
	for (rel, potong), (n, _) in TULIS_TERCATAT.items():
		# deploy/ is not in the image (.dockerignore): its entries are judged only where the folder exists
		if n and not (akar / rel).exists() and (akar / rel.split("/")[0]).is_dir():
			hasil.append(f"{rel}: {potong} (file missing)")
	return hasil


def _jumlah(**filter) -> int:
	return frappe.db.count("Log Replikasi", filter)


def _check():
	"""`bench --site bpt.localhost execute bpt.replikasi.log._check` (needs seed_demo).

	Part 1 is rolled back. Part 2 commits (it needs a second connection), so it runs only on a standalone site
	with an empty log and deletes every log row it made."""
	try:
		_check_bagian_1()
	finally:
		frappe.db.rollback()
	_check_bagian_2()
	print("ok")


def _check_bagian_1():
	ws = frappe.db.get_value("Workstation", {}, "name", order_by="name")
	rt_src = frappe.db.get_value("Retest Tabung", {"status": "Lulus"}, "name", order_by="name")
	assert ws and rt_src, "run bpt.setup.seed_demo first"

	def maks():
		return frappe.db.sql("select coalesce(max(name), 0) from `tabLog Replikasi`")[0][0]

	def baris(dt, nama=None, **kw):
		return _jumlah(ref_doctype=dt, **({"nama": nama} if nama else {}), **kw)

	# standalone: nothing recorded (an override, not the real config: this part must hold on any site)
	with konfig_uji(bpt_mode=None):
		sebelum = maks()
		frappe.get_doc("Workstation", ws).save(ignore_permissions=True)
		assert maks() == sebelum, "standalone mode must not write the log"

	with konfig_uji(bpt_mode="sumber"):
		# a status change on a Workstation
		doc = frappe.get_doc("Workstation", ws)
		doc.status = "Problem" if doc.status != "Problem" else "Off"
		doc.save(ignore_permissions=True)
		assert baris("Workstation", ws, jenis="simpan") >= 1

		# a new Retest Tabung records itself and its Tabung LPG
		asli = frappe.get_doc("Retest Tabung", rt_src)
		d = asli.as_dict(no_default_fields=True, convert_dates_to_str=True)
		for k in ("name", "creation", "modified", "owner", "modified_by", "docstatus", "idx", "jejak_proses"):
			d.pop(k, None)
		d["doctype"] = "Retest Tabung"
		rt = frappe.get_doc(d).insert(ignore_permissions=True)
		assert baris("Retest Tabung", rt.name, jenis="simpan") >= 1
		assert baris("Tabung LPG", rt.tabung, jenis="simpan") >= 1

		# create, rename, delete
		frappe.get_doc({"doctype": "Workstation Type", "workstation_type": "Cek Log A"}).insert(
			ignore_permissions=True
		)
		assert baris("Workstation Type", "Cek Log A", jenis="simpan") >= 1
		frappe.rename_doc("Workstation Type", "Cek Log A", "Cek Log B", force=True)
		assert baris("Workstation Type", "Cek Log B", jenis="ganti_nama", nama_lama="Cek Log A") == 1
		frappe.delete_doc("Workstation Type", "Cek Log B", ignore_permissions=True)
		assert baris("Workstation Type", "Cek Log B", jenis="hapus") == 1
		assert baris("Workstation Type", "Cek Log B", jenis="simpan") == 0, "delete must not log simpan"

		# a merge of a replicated record is refused on the cloud (the copy could never follow it); a plain rename
		# goes on. Through the real doc_event: a stale hooks cache (clear-cache, restart bench start) fails here
		for n in ("Cek Log C", "Cek Log D"):
			frappe.get_doc({"doctype": "Workstation Type", "workstation_type": n}).insert(
				ignore_permissions=True
			)
		m0 = maks()
		for gabung in (True, 1, "1"):
			try:
				frappe.rename_doc("Workstation Type", "Cek Log C", "Cek Log D", force=True, merge=gabung)
				raise AssertionError(f"a merge (merge={gabung!r}) of a replicated record went through")
			except frappe.ValidationError:
				frappe.clear_messages()
		assert frappe.db.exists("Workstation Type", "Cek Log C") and maks() == m0, (
			"a refused merge left a trace"
		)
		assert not baris("Workstation Type", "Cek Log D", jenis="gabung")
		tolak_gabung(
			frappe._dict(doctype="ToDo"), "before_rename", "a", "b", True
		)  # not replicated: may merge
		try:
			tolak_gabung(frappe._dict(doctype="Company"), "before_rename", "a", "b", True)
			raise AssertionError("two companies could be merged on the cloud")
		except frappe.ValidationError:
			frappe.clear_messages()
		tolak_gabung(frappe._dict(doctype="Workstation Type"), "before_rename", "a", "b", "0")
	for m in ("sumbr", "salinan"):  # fail closed on an unknown mode
		with konfig_uji(bpt_mode=m):
			try:
				tolak_gabung(frappe._dict(doctype="Plant Floor"), "before_rename", "a", "b", True)
				raise AssertionError(f"a merge in mode {m!r} was not refused")
			except frappe.ValidationError:
				frappe.clear_messages()
	with konfig_uji(bpt_mode=None):
		tolak_gabung(
			frappe._dict(doctype="Plant Floor"), "before_rename", "a", "b", True
		)  # tunggal: unaffected
	with konfig_uji(bpt_mode="sumber"):
		# a child row recorded as its parent
		rt = frappe.get_doc("Retest Tabung", rt_src)
		n0 = baris("Retest Tabung", rt_src, jenis="simpan")
		rt.jejak_proses[0].db_set("hasil", "x")
		assert baris("Retest Tabung", rt_src, jenis="simpan") == n0 + 1
		assert baris("Jejak Proses Tabung") == 0

		# an unreplicated DocType
		m0 = maks()
		frappe.get_doc({"doctype": "ToDo", "description": "cek log"}).insert(ignore_permissions=True)
		assert maks() == m0, "ToDo must not be logged"

		# catat_banyak
		nama = frappe.get_all("Tabung LPG", pluck="name", limit=3, order_by="name")
		assert len(nama) == 3
		m0 = maks()
		catat_banyak("Tabung LPG", nama)
		assert frappe.db.sql("select count(*) from `tabLog Replikasi` where name > %s", m0)[0][0] == 3
		catat_banyak("Jejak Proses Tabung", ["a", "b"])
		catat_banyak("User", ["Administrator"])
		assert frappe.db.sql("select count(*) from `tabLog Replikasi` where name > %s", m0)[0][0] == 3

		# a child deleted on its own is recorded as a change of its parent
		anak = frappe.db.get_value("Jejak Proses Tabung", {"parent": rt_src}, "name")
		n0 = baris("Retest Tabung", rt_src, jenis="simpan")
		frappe.delete_doc("Jejak Proses Tabung", anak, ignore_permissions=True, force=True)
		assert baris("Retest Tabung", rt_src, jenis="simpan") > n0, "child delete must log its parent"

		_check_jalur_tanpa_hook(maks, baris)

	# mode tunggal writes nothing, whatever the site config says
	with konfig_uji(bpt_mode=None):
		m0 = maks()
		frappe.get_doc("Workstation", ws).save(ignore_permissions=True)
		catat("Workstation", ws)
		catat_banyak("Tabung LPG", nama)
		assert maks() == m0, "mode tunggal must not write the log"


def _check_jalur_tanpa_hook(maks, baris):
	"""Writes that skip doc_events are recorded by hand; the scanner finds the ones nobody recorded (spec 6.1)."""
	from bpt import pengiriman, setup
	from bpt.replikasi import simpan

	now = frappe.utils.now()
	pf = frappe.db.get_value("Tabung LPG", {"status": "Siap Kirim"}, "bpt_terakhir", order_by="name")
	siap = frappe.get_all(
		"Tabung LPG",
		filters={"status": "Siap Kirim", "bpt_terakhir": pf},
		pluck="name",
		limit=2,
		order_by="name",
	)
	assert pf and len(siap) == 2, "run bpt.setup.seed_demo first (Siap Kirim cylinders)"
	m0 = maks()
	pengiriman._pindah(  # _pindah moves only cylinders at the DO company's BPTs
		frappe._dict(
			company=frappe.db.get_value("Plant Floor", pf, "company"),
			bpt_tabung=[frappe._dict(tabung=t) for t in siap],
		),
		("Siap Kirim", None),
		("Beredar", "DN-CEK"),
	)
	rows = frappe.db.sql("select ref_doctype, nama from `tabLog Replikasi` where name > %s", m0)
	assert sorted(rows) == sorted(("Tabung LPG", t) for t in siap), rows

	m0 = maks()
	wt = {
		"workstation_type": "Cek Bulk",
		"name": "Cek Bulk",
		"creation": now,
		"modified": now,
		"owner": "Administrator",
		"modified_by": "Administrator",
		"docstatus": 0,
	}
	setup._bulk("Workstation Type", [wt])
	assert baris("Workstation Type", "Cek Bulk", jenis="simpan") == 1

	simpan.simpan(
		"Workstation Type", [{**wt, "name": "Cek Simpan", "workstation_type": "Cek Simpan"}], "Administrator"
	)
	assert baris("Workstation Type", "Cek Simpan", jenis="simpan") == 1

	# the scan bites
	assert len(_pindai("frappe.db.sql('update `tabRetest Tabung` set a = 1')")) == 1
	assert len(_pindai('frappe.db.bulk_update("Retest Tabung", rows)')) == 1, "bulk_update must be seen"
	assert len(_pindai("frappe.db.set_value(dt, name, values)")) == 1, "a doctype in a variable must be seen"
	# an extra copy of an allowed text is reported, and so is text in a file with no entry
	un = 'frappe.db.set_value("Tabung LPG", x, "status", 1)\n'
	assert not _ganjil("bpt/pengiriman.py", un * 2), "the allowed count must pass"
	assert _ganjil("bpt/pengiriman.py", un * 3), "a third copy must be reported"
	assert _ganjil("bpt/lain.py", un), "an unlisted file must be reported"
	trap = "# --- allowlist begin\n" + un + "# --- allowlist end\n"
	assert _ganjil("bpt/lain.py", trap), "markers outside log.py must not hide a write"
	own = Path(__file__).read_text()
	marks = [ln for ln in own.splitlines() if ln.startswith("# --- allowlist ")]
	assert [m.split()[3] for m in marks] == ["begin", "end"], "log.py needs exactly one allowlist block"
	assert not tulis_tak_tercatat(), (
		f"unlogged writes: {tulis_tak_tercatat()}. Log it with log.catat/catat_banyak, then add it to "
		"TULIS_TERCATAT with the reason"
	)


def _koneksi_kedua():
	"""A second connection to this site's database, for the concurrency checks."""
	c = frappe.conf
	return frappe.database.get_db(
		host=c.db_host, port=c.db_port, user=c.db_user, password=c.db_password, cur_db_name=c.db_name
	)


def _check_bagian_2():
	"""Part 2, committed: the checks that need a second connection. Each step is a `_check_*(db2)`."""
	# the real config, not a konfig_uji override: a committing check must never number a real log
	tunggal = (frappe.conf.get("bpt_mode") or "tunggal") == "tunggal"
	assert tunggal and not _jumlah(), (
		"Log Replikasi has rows or the site is not tunggal: look before running the check"
	)
	from bpt.utils import relax_snapshot_isolation

	relax_snapshot_isolation()  # bench execute skips before_request; match what a request sees
	awal = frappe.db.sql(f"select nextval(`{_SEQ}`)")[0][0]  # every row made below has name > awal
	tunggu = frappe.db.sql("select @@session.innodb_lock_wait_timeout")[0][0]
	db2 = None
	try:
		db2 = _koneksi_kedua()
		db2.sql("set session innodb_snapshot_isolation = OFF")
		_check_pengurut(db2)
		_check_isi_dan_bersih(db2, awal)
	finally:
		# main first (its open rows would block db2's delete), then db2 (its own open row goes with it)
		frappe.db.rollback()
		if db2:
			db2.sql("delete from `tabLog Replikasi` where name >= %s", awal)
			db2.commit()
			db2.close()
		frappe.db.sql("delete from `tabLog Replikasi` where name >= %s", awal)
		frappe.db.commit()
		frappe.db.sql("set session innodb_lock_wait_timeout = %s", tunggu)
		frappe.cache.delete_keys(_KURSOR + "cek-")


def _check_pengurut(db2):
	"""The sequencer numbers committed rows only, never waits for an open transaction, and never runs twice."""

	def nomor(nama):
		return frappe.db.get_value("Log Replikasi", {"nama": nama}, "urutan")

	# rolled back: three rows get consecutive numbers in name order
	with konfig_uji(bpt_mode="sumber"):
		for n in ("CEK-URUT-1", "CEK-URUT-2", "CEK-URUT-3"):
			catat("Workstation", n)
	dasar = urutan_terakhir()
	assert _beri_urutan() == 3
	rows = frappe.db.sql(
		"select urutan from `tabLog Replikasi` where nama like 'CEK-URUT-%%' order by name", pluck=True
	)
	assert rows == [dasar + 1, dasar + 2, dasar + 3], rows
	assert _beri_urutan() == 0, "a numbered row was numbered again"
	frappe.db.rollback()

	# db2 opens a transaction with a log row and leaves it open; main commits a later row
	with konfig_uji(bpt_mode="sumber"):
		_sisip("Workstation", [("CEK-DB2", "simpan", None)], db=db2)
		catat("Workstation", "CEK-UTAMA")
	frappe.db.commit()
	frappe.db.sql("set session innodb_lock_wait_timeout = 1")
	mulai = time.monotonic()
	assert urutkan() == 1, "only the committed row gets a number"
	assert time.monotonic() - mulai < 1, "the sequencer waited for an open transaction"

	# once db2 commits, its row (an older name) gets a later number
	db2.commit()
	assert urutkan() == 1
	assert nomor("CEK-DB2") > nomor("CEK-UTAMA"), (nomor("CEK-DB2"), nomor("CEK-UTAMA"))

	# another sequencer holds the lock: return at once, number nothing
	assert db2.sql("select get_lock(%s, 0)", _kunci())[0][0] == 1
	try:
		mulai = time.monotonic()
		assert urutkan() == 0, "two sequencers ran at once"
		assert time.monotonic() - mulai < 1, "the sequencer waited for the lock"
	finally:
		db2.sql("select release_lock(%s)", _kunci())

	def kunci_bebas():
		return db2.sql("select is_free_lock(%s)", _kunci())[0][0] == 1

	# an error after numbering: the numbers are rolled back before the lock is released
	with konfig_uji(bpt_mode="sumber"):
		catat("Workstation", "CEK-GAGAL")
	frappe.db.commit()
	asli = globals()["_beri_urutan"]

	def gagal(maks):
		asli(maks)
		raise RuntimeError("cek")

	globals()["_beri_urutan"] = gagal
	try:
		urutkan()
		raise AssertionError("urutkan swallowed an error")
	except RuntimeError:
		pass
	finally:
		globals()["_beri_urutan"] = asli
	assert nomor("CEK-GAGAL") is None, "an error left a number behind"
	assert kunci_bebas(), "an error kept the sequencer lock"

	# inside a doc_event commit is a no-op: refuse, and leave the lock free
	frappe.db._disable_transaction_control += 1
	try:
		urutkan()
		raise AssertionError("urutkan ran with transaction control disabled")
	except frappe.ValidationError:
		frappe.clear_messages()
	finally:
		frappe.db._disable_transaction_control -= 1
	assert kunci_bebas(), "the refusal took the sequencer lock"
	assert urutkan() == 1 and nomor("CEK-GAGAL"), "the sequencer did not recover"


def _clear_rows(awal):
	frappe.db.sql("delete from `tabLog Replikasi` where name >= %s", awal)
	frappe.db.commit()


def _check_isi_dan_bersih(db2, awal):
	"""Initial fill, confirmed cursors (Redis) and retention."""
	a, b = "cek-a@contoh.invalid", "cek-b@contoh.invalid"
	_clear_rows(awal)
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien={a: {}, b: {}}):
		# initial fill: every name once, parents in REPLIKA order
		dt = ("Workstation Type", "Plant Floor")
		hasil = isi_awal(dt)
		assert hasil == {d: frappe.db.count(d) for d in dt}, hasil
		urut = {}
		for d in dt:
			urut[d] = frappe.db.sql(
				"select min(name), max(name) from `tabLog Replikasi` where ref_doctype=%s and jenis='simpan'",
				d,
			)[0]
			assert _jumlah(ref_doctype=d) == hasil[d], d
		assert urut["Workstation Type"][1] < urut["Plant Floor"][0], "REPLIKA order not kept"
		_clear_rows(awal)

		# a confirmation never goes back
		konfirmasi(a, 5)
		konfirmasi(a, 3)
		assert frappe.cache.get_value(_KURSOR + a) == 5

		# retention: below the lowest confirmed cursor, older than RETENSI_HARI, never the newest numbered row
		for n in ("CEK-RET-1", "CEK-RET-2", "CEK-RET-3"):
			catat("Workstation", n)
		frappe.db.commit()
		assert urutkan() == 3
		frappe.db.sql(
			"update `tabLog Replikasi` set creation = date_sub(now(), interval 40 day) where nama like 'CEK-RET-%%'"
		)
		frappe.db.commit()
		tertinggi = urutan_terakhir()
		# fresh clients (a's confirmation above never goes back); their keys go with the check's "cek-" cleanup
		c, d = "cek-c@contoh.invalid", "cek-d@contoh.invalid"
		with konfig_uji(bpt_replikasi_klien={c: {}, d: {}}):
			konfirmasi(c, tertinggi - 1)
			assert bersihkan() == 0, "client d has not confirmed: nothing may be purged"
			konfirmasi(d, tertinggi)
			assert db2.sql("select get_lock(%s, 0)", _kunci())[0][0] == 1
			try:
				assert bersihkan() == 0, "bersihkan ran while the sequencer lock was held"
			finally:
				db2.sql("select release_lock(%s)", _kunci())
			# the row at the lowest confirmed cursor stays: tarik checks the cursor against its fingerprint (tanda)
			assert bersihkan() == 1, "only the row below c's cursor may go"
			assert _jumlah(nama="CEK-RET-2") == 1 and tanda(tertinggi - 1), (
				"the row at a confirmed cursor was purged"
			)
			konfirmasi(c, tertinggi)
			assert bersihkan() == 1, "the newest numbered row must stay"
		assert _jumlah(nama="CEK-RET-3") == 1 and not _jumlah(nama="CEK-RET-2")
		t = tanda(tertinggi)
		assert t.startswith(f"{frappe.db.get_value('Log Replikasi', {'urutan': tertinggi}, 'name')}:"), t
		assert tanda(0) == "" and tanda(tertinggi + 10**6) == ""
		assert tanda_kursor() == {"kursor": tertinggi, "tanda": t}
		catat("Workstation", "CEK-RET-4")
		frappe.db.commit()
		assert urutkan() == 1
		assert frappe.db.get_value("Log Replikasi", {"nama": "CEK-RET-4"}, "urutan") > tertinggi

	for jelek in (1, True, ["x@y"], "x@y"):
		with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=jelek):
			assert bersihkan() == 0, jelek
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien={a: {}}):
		for salah in (-1, "abc"):
			try:
				konfirmasi(a, salah)
				raise AssertionError("konfirmasi accepted a bad cursor")
			except frappe.ValidationError, ValueError:
				frappe.clear_messages()
		konfirmasi(a, "7")
		assert frappe.cache.get_value(_KURSOR + a) >= 7
		try:
			isi_awal("Plant Floor")
			raise AssertionError("isi_awal accepted a string")
		except frappe.ValidationError:
			frappe.clear_messages()
		frappe.db._disable_transaction_control += 1
		try:
			bersihkan()
			raise AssertionError("bersihkan ran with transaction control disabled")
		except frappe.ValidationError:
			frappe.clear_messages()
		finally:
			frappe.db._disable_transaction_control -= 1
	with konfig_uji(bpt_mode=None, bpt_replikasi_klien={a: {}}):
		assert bersihkan() == 0
		try:
			isi_awal(("Plant Floor",))
			raise AssertionError("isi_awal ran in mode tunggal")
		except frappe.ValidationError:
			frappe.clear_messages()
