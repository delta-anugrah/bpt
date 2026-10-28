"""Archive instead of delete, on the on-prem copy (design §6.3 "Hapus jadi arsip", A7, T7). Why this module exists:

The cloud deleting a record must never delete Pertamina's copy (a breached or broken cloud could otherwise wipe it).
The puller (Task 5) calls `arsipkan` for a delete in a page: the parent row and its children move whole into
`Arsip Replikasi` (a JSON of every local column) and leave the tables the screens read. `lewat_batas` is its brake:
a page that would archive more than `BATAS_JUMLAH` rows, or more than `BATAS_PERSEN` percent of what the copy holds,
is stopped before anything is applied. The floor and the percentage count the DocType's rows archived that day
(`Status Replikasi.arsip_harian`), so small pages cannot add up to a wipe, and the percentage's base is the smaller of
the DocType's count at the day's first check and its live count, so upserts cannot raise it; up to `BATAS_LANTAI` a day always pass
(one ordinary delete at pilot scale: 1 of 18 stations is already over 5 %). A held page goes through only on our
team's decision: `setujui` (bench only, audited, one shot) lets exactly that page archive the approved rows.

Getting a record back (`pulihkan`) or removing it for good (`hapus_permanen`) is a bench command run by our team on
Pertamina's written approval (A7), System Manager only, never a whitelisted method. Both audit through
`replikasi.audit` (names and ids, never record content).
"""

import datetime
import decimal
import hashlib
import json

import frappe

from bpt.replikasi import audit, mode, skema

BATAS_JUMLAH = 100  # most rows one page may archive
BATAS_PERSEN = 5  # most percent of the local rows of a DocType one page may archive
BATAS_LANTAI = 2  # rows of a DocType one page may always archive, whatever the percentage
IZIN_MAKS = 1000  # most rows one approval lets through (a page carries at most sumber.BATAS_HALAMAN deletes)
MAKS_NAMA = 140


def _lewat(n: int, lokal: int, sebelumnya: int = 0) -> bool:
	"""True when archiving `n` more rows of a DocType that has `lokal` local rows, after `sebelumnya` archived today,
	is over a limit (exactly at a limit is allowed). The floor (`BATAS_LANTAI`) and the percentage count the day's
	total, so a run of small pages cannot empty a small table; `BATAS_JUMLAH` is per page."""
	if n <= 0:
		return False
	total = n + max(0, sebelumnya)
	if total <= BATAS_LANTAI:
		return False
	return n > BATAS_JUMLAH or total * 100 > BATAS_PERSEN * (lokal + max(0, sebelumnya))


def _json_status(field: str):
	teks = frappe.db.get_single_value("Status Replikasi", field, cache=False)
	try:
		return json.loads(teks) if teks else None
	except ValueError:
		return None


def harian() -> dict[str, int]:
	"""{doctype: rows} archived today without an approval (`Status Replikasi.arsip_harian`); {} on another day or a
	broken value (the day change resets it)."""
	x = _json_status("arsip_harian")
	if (
		not isinstance(x, dict)
		or x.get("tanggal") != frappe.utils.nowdate()
		or not isinstance(x.get("doctype"), dict)
	):
		return {}
	return {dt: n for dt, n in x["doctype"].items() if dt in skema.REPLIKA and type(n) is int and n > 0}


def dasar_hari() -> dict[str, int]:
	"""{doctype: rows the copy held at its first archive check today} (`arsip_harian.awal`); {} on another day or a
	broken value. The percentage is taken from it, so upserts that inflate a DocType cannot buy a bigger delete."""
	x = _json_status("arsip_harian")
	if (
		not isinstance(x, dict)
		or x.get("tanggal") != frappe.utils.nowdate()
		or not isinstance(x.get("awal"), dict)
	):
		return {}
	return {dt: n for dt, n in x["awal"].items() if dt in skema.REPLIKA and type(n) is int and n >= 0}


def dasar_baru() -> dict[str, int]:
	"""The live local count of every replicated DocType that has no base for today yet. The page applier takes it
	before the page writes anything and `harian_baru` stores it (the day's first page, even one that only upserts or
	is held), so no later upsert of the day can raise the brake's percentage base (final leak-hunt RISK P)."""
	have = dasar_hari()
	return {dt: frappe.db.count(dt) for dt in skema.REPLIKA if dt not in have}


def harian_baru(diarsip: dict[str, int], izin: dict | None = None, dasar: dict | None = None) -> str:
	"""`arsip_harian` after a page archived `diarsip` ({doctype: rows}); the DocTypes an approval covered are not
	counted (our team decided on them). `dasar` is the local count `lewat_batas` saw per DocType before the page
	wrote anything: the first one of the day is kept as the day's base (`dasar_hari`)."""
	hari = harian()
	awal = dasar_hari()
	for dt, n in (dasar or {}).items():
		awal.setdefault(dt, n)
	for dt, n in diarsip.items():
		if n > 0 and not (izin and dt in izin):
			hari[dt] = hari.get(dt, 0) + n
	return json.dumps(
		{"tanggal": frappe.utils.nowdate(), "doctype": hari, "awal": awal}, separators=(",", ":")
	)


def lewat_batas(
	doctype: str,
	n: int,
	izin: dict | None = None,
	hari: dict | None = None,
	dasar: dict | None = None,
) -> bool:
	"""True when archiving `n` rows of `doctype` in one page is more than allowed: counts the local rows and what was
	archived today (`hari`, default `harian()`). The percentage base is the smaller of the DocType's count at the
	day's first check (stored in `arsip_harian`, or the live count now, noted in `dasar` for `harian_baru`) and the
	live count, so a breached cloud cannot inflate a DocType with upserts and then delete 5 % of the inflated total
	(final leak-hunt RISK P). `izin` is this page's approval (`izin()`): up to its number of rows of `doctype` pass."""
	n = int(n)
	if izin and n <= izin.get(doctype, 0):
		return False
	if hari is None:
		hari = harian()
	sebelumnya = hari.get(doctype, 0)
	live = frappe.db.count(doctype)
	awal = dasar_hari().get(doctype)
	if awal is None:
		awal = dasar.setdefault(doctype, live) if dasar is not None else live
	lokal = max(0, min(awal, live + sebelumnya) - sebelumnya)
	return _lewat(n, lokal, sebelumnya)


def sidik_halaman(hapus: list[dict], ganti: list[dict]) -> str:
	"""SHA-256 of what a page would archive or rename: its `hapus` (doctype, name) and `ganti_nama` (doctype, old,
	new), sorted. An approval is bound to it: a cloud that rebuilds the held page with other deletes gets no pass."""
	isi = sorted(
		[("h", x["doctype"], x["nama"]) for x in hapus]
		+ [("g", x["doctype"], x["lama"], x["baru"]) for x in ganti]
	)
	return hashlib.sha256(json.dumps(isi, separators=(",", ":")).encode()).hexdigest()


def _baca_izin() -> dict | None:
	"""The stored approval `{"kursor": int, "sidik": hex, "doctype": {doctype: rows}}`, or None when there is none or
	it is broken (a broken one approves nothing)."""
	x = _json_status("izin_arsip")
	if (
		not isinstance(x, dict)
		or type(x.get("kursor")) is not int
		or not isinstance(x.get("sidik"), str)
		or not isinstance(x.get("doctype"), dict)
	):
		return None
	if not all(
		dt in skema.REPLIKA and type(n) is int and 0 < n <= IZIN_MAKS for dt, n in x["doctype"].items()
	):
		return None
	return x


def izin(kursor: int, sidik: str) -> dict[str, int]:
	"""{doctype: rows} that `setujui` approved for exactly this page: the page after `kursor` (the copy's stored
	cursor) whose `sidik_halaman` is `sidik`; else {}."""
	x = _baca_izin()
	return dict(x["doctype"]) if x and x["kursor"] == int(kursor) and x["sidik"] == sidik else {}


def ditahan() -> dict | None:
	"""The page the brake held last (`{"kursor", "sidik"}`, written by the puller's stop), or None."""
	x = _json_status("arsip_ditahan")
	if isinstance(x, dict) and type(x.get("kursor")) is int and isinstance(x.get("sidik"), str):
		return x
	return None


def setujui(doctype: str, jumlah: int, commit: bool = True) -> dict:
	"""Bench only, our team, on a decision about a page the brake held (tahap Berhenti, alasan
	`batas-arsip:<doctype>`): `bench --site <copy> execute bpt.replikasi.arsip.setujui --kwargs "{'doctype':
	'Workstation', 'jumlah': 18}"`. Lets exactly that page (same cursor, same deletes and renames: `sidik_halaman`)
	archive up to `jumlah` rows of `doctype`; when the page then stops on another DocType, approving that one adds up.
	One shot: the next applied page spends it. Refused unless the stop is the brake's (any other stop: fix the cause,
	then `salinan.lanjutkan`) and while a round runs (the puller's lock); clears the stop. System Manager, mode
	salinan, audited, never a whitelisted method. Commits unless `commit` is False (only the checks)."""
	from bpt.replikasi import salinan

	_pastikan_admin()
	_pastikan_salinan()
	_pastikan_replika(doctype)
	if isinstance(jumlah, bool) or not isinstance(jumlah, int) or not 1 <= jumlah <= IZIN_MAKS:
		frappe.throw(f"jumlah harus bilangan bulat 1 sampai {IZIN_MAKS}.", frappe.ValidationError)
	kunci = salinan._kunci()
	if frappe.db.sql("select get_lock(%s, 0)", kunci)[0][0] != 1:
		frappe.throw("Penarik sedang jalan; coba lagi sebentar.", frappe.ValidationError)
	try:
		alasan = frappe.db.get_single_value(salinan.STATUS, "alasan", cache=False) or ""
		if alasan != f"batas-arsip:{doctype}":
			frappe.throw(
				f"Salinan tidak ditahan rem arsip {doctype} (alasan: {alasan or '-'}). Perbaiki penyebabnya, lalu "
				"salinan.lanjutkan.",
				frappe.ValidationError,
			)
		kursor = int(frappe.db.get_single_value(salinan.STATUS, "kursor", cache=False) or 0)
		tahan = ditahan()
		if not tahan or tahan["kursor"] != kursor:
			frappe.throw("Halaman yang ditahan tidak tercatat untuk kursor ini.", frappe.ValidationError)
		lama = _baca_izin()
		sama = lama and lama["kursor"] == kursor and lama["sidik"] == tahan["sidik"]
		daftar = dict(lama["doctype"]) if sama else {}
		daftar[doctype] = jumlah
		isi = {"kursor": kursor, "sidik": tahan["sidik"], "doctype": daftar}
		salinan.tulis_status(
			{
				"izin_arsip": json.dumps(isi, separators=(",", ":")),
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
	audit(hasil="arsip:setujui", doctype=doctype, jumlah=jumlah, kursor=kursor, oleh=frappe.session.user)
	return isi


def _nilai(v):
	"""A column value as JSON: pymysql gives date, datetime, Decimal and timedelta (TIME) values; MariaDB takes
	their text back on insert unchanged."""
	if isinstance(v, datetime.timedelta):
		s = int(v.total_seconds())
		sisa = v - datetime.timedelta(seconds=s) if v.total_seconds() >= 0 else datetime.timedelta(0)
		teks = f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
		return teks + (f".{sisa.microseconds:06d}" if sisa.microseconds else "")
	if isinstance(v, (datetime.datetime, datetime.date, datetime.time, decimal.Decimal)):
		return str(v)
	if isinstance(v, bytes):
		frappe.throw("Kolom biner tidak bisa diarsipkan.", frappe.ValidationError)
	return v


def _bersih(baris: dict) -> dict:
	return {k: _nilai(v) for k, v in baris.items()}


def _anak(doctype: str) -> dict:
	return skema.REPLIKA[doctype].get("anak", {})


def _pastikan_replika(doctype) -> None:
	if not isinstance(doctype, str) or doctype not in skema.REPLIKA:
		frappe.throw("DocType tidak direplikasi.", frappe.ValidationError)


def _pastikan_salinan() -> None:
	if mode() != "salinan":
		frappe.throw("Arsip hanya jalan di mode salinan.", frappe.ValidationError)


def arsipkan(doctype: str, nama: list[str], urutan: int) -> int:
	"""Move the named parents (and their children) into `Arsip Replikasi`, one archive row each, and delete them
	from the tables. Names that do not exist are skipped. `urutan` is the log number of the delete. Returns how
	many were archived. Does not commit: the page's transaction owns it. `select *` is fine here: the rows
	stay on this machine."""
	_pastikan_salinan()
	_pastikan_replika(doctype)
	nama = list(dict.fromkeys(nama))
	if not nama:
		return 0
	if any(not isinstance(x, str) or not x or len(x) > MAKS_NAMA for x in nama):
		frappe.throw("Nama tidak valid.", frappe.ValidationError)
	induk = frappe.db.sql(
		f"select * from `tab{doctype}` where name in %s order by name", (nama,), as_dict=True
	)
	if not induk:
		return 0
	sekarang = frappe.utils.now()
	for d in induk:
		isi = {"doctype": doctype, "baris": _bersih(d), "anak": {}}
		for fieldname, dt_anak in _anak(doctype).items():
			isi["anak"][fieldname] = [
				_bersih(a)
				for a in frappe.db.sql(
					f"select * from `tab{dt_anak}` where parenttype = %s and parentfield = %s and parent = %s "
					"order by idx, name",
					(doctype, fieldname, d["name"]),
					as_dict=True,
				)
			]
		sebelumnya = frappe.flags.bpt_replikasi
		frappe.flags.bpt_replikasi = True  # ArsipReplikasi.validate refuses every other save
		try:
			frappe.get_doc(
				{
					"doctype": "Arsip Replikasi",
					"ref_doctype": doctype,
					"nama": d["name"],
					"isi": json.dumps(isi, separators=(",", ":")),
					"urutan": int(urutan),
					"waktu": sekarang,
					"status": "Diarsip",
				}
			).insert(ignore_permissions=True)
		finally:
			frappe.flags.bpt_replikasi = sebelumnya
	ada = [d["name"] for d in induk]
	for fieldname, dt_anak in _anak(doctype).items():
		frappe.db.sql(
			f"delete from `tab{dt_anak}` where parenttype = %s and parentfield = %s and parent in %s",
			(doctype, fieldname, ada),
		)
	frappe.db.sql(f"delete from `tab{doctype}` where name in %s", (ada,))
	return len(ada)


def _pastikan_admin() -> None:
	if "System Manager" not in frappe.get_roles():
		frappe.throw("Hanya System Manager.", frappe.PermissionError)


def _ambil(arsip_nama: str, *status: str):
	"""The archive row in one of `status`, with its `isi`, read by the locking query itself: `for update` reads the
	latest committed row, not the transaction's older snapshot, so a run racing a `hapus_permanen` cannot act on
	content just erased. Nothing else reads the row for the decision."""
	if not isinstance(arsip_nama, (str, int)):
		frappe.throw("Arsip tidak ada.", frappe.ValidationError)
	baris = frappe.db.sql(
		"select `name`, `status`, `ref_doctype`, `nama`, `isi` from `tabArsip Replikasi` where `name` = %s "
		"for update",
		(arsip_nama,),
		as_dict=True,
	)
	if not baris:
		frappe.throw("Arsip tidak ada.", frappe.ValidationError)
	d = baris[0]
	if d.status not in status:
		frappe.throw(f"Arsip berstatus {d.status}, bukan {' atau '.join(status)}.", frappe.ValidationError)
	return d


def _sisip(tabel: str, baris: dict) -> None:
	# Column names are checked against the real table (the archive text is data, never trusted into SQL)
	ada = set(frappe.db.get_table_columns(tabel))
	salah = [k for k in baris if k not in ada]
	if salah or "name" not in baris:
		frappe.throw("Isi arsip tidak cocok dengan tabel.", frappe.ValidationError)
	kolom = list(baris)
	frappe.db.sql(
		f"insert into `tab{tabel}` ({', '.join(f'`{k}`' for k in kolom)}) "
		f"values ({', '.join(['%s'] * len(kolom))})",
		[baris[k] for k in kolom],
	)


def pulihkan(arsip_nama: str, commit: bool = True) -> None:
	"""Put an archived record (and its children) back, exactly as it was. System Manager, mode salinan. Refuses
	when the name exists again (the cloud made it anew and the puller applied it). Commits unless `commit` is
	False (only `_check`, which rolls back)."""
	_pastikan_admin()
	_pastikan_salinan()
	d = _ambil(arsip_nama, "Diarsip")
	try:
		isi = json.loads(d.isi)
		doctype, baris, anak = isi["doctype"], isi["baris"], isi["anak"]
		if doctype != d.ref_doctype or baris.get("name") != d.nama:
			raise ValueError
		_pastikan_replika(doctype)
		if set(anak) != set(_anak(doctype)):
			raise ValueError
	except ValueError, KeyError, TypeError, AttributeError:
		frappe.throw("Isi arsip rusak.", frappe.ValidationError)
	if frappe.db.exists(doctype, d.nama):
		frappe.throw("Nama itu sudah ada lagi di salinan.", frappe.ValidationError)
	frappe.db.savepoint("arsip_pulihkan")
	try:
		_sisip(doctype, baris)
		for fieldname, dt_anak in _anak(doctype).items():
			for a in anak[fieldname]:
				if (
					a.get("parent") != d.nama
					or a.get("parenttype") != doctype
					or a.get("parentfield") != fieldname
				):
					frappe.throw("Isi arsip tidak cocok dengan tabel.", frappe.ValidationError)
				_sisip(dt_anak, a)
		frappe.db.set_value("Arsip Replikasi", d.name, "status", "Dipulihkan", update_modified=False)
	except BaseException:
		frappe.db.rollback(save_point="arsip_pulihkan")
		raise
	if commit:
		frappe.db.commit()
	audit(hasil="arsip:pulihkan", arsip=d.name, doctype=doctype, nama=d.nama, oleh=frappe.session.user)


def hapus_permanen(arsip_nama: str, commit: bool = True) -> None:
	"""Erase an archived record's content for good (Pertamina admin's written approval, A7). The archive row stays
	as a trace with status Dihapus and an empty `isi`. System Manager, mode salinan. Commits unless `commit` is False (only `_check`)."""
	_pastikan_admin()
	_pastikan_salinan()
	d = _ambil(arsip_nama, "Diarsip", "Dipulihkan")
	frappe.db.set_value("Arsip Replikasi", d.name, {"status": "Dihapus", "isi": ""}, update_modified=False)
	if commit:
		frappe.db.commit()
	audit(hasil="arsip:hapus", arsip=d.name, doctype=d.ref_doctype, nama=d.nama, oleh=frappe.session.user)


def _rekam(doctype: str, nama: str) -> dict:
	"""Every column of one record and its children, as the database holds it (for the round-trip comparison)."""
	hasil = {"induk": frappe.db.sql(f"select * from `tab{doctype}` where name = %s", (nama,), as_dict=True)}
	for fieldname, dt_anak in _anak(doctype).items():
		hasil[fieldname] = frappe.db.sql(
			f"select * from `tab{dt_anak}` where parent = %s order by idx, name", (nama,), as_dict=True
		)
	return hasil


def _tolak(fn, *arg, galat=frappe.ValidationError, **kw):
	"""Assert `fn` is refused with `galat`."""
	try:
		fn(*arg, **kw)
	except galat:
		frappe.clear_messages()
		return
	raise AssertionError(f"{fn.__name__} was not refused")


def _check():
	"""`bench --site bpt.localhost execute bpt.replikasi.arsip._check` (needs seed_demo). Never commits: pulihkan
	and hapus_permanen run with commit=False and everything is rolled back, even after a crash; the end asserts
	that no record and no archive row persisted."""
	from bpt.replikasi import konfig_uji

	DT = "Retest Tabung"
	nama = frappe.db.get_value(DT, {"status": "Lulus"}, "name", order_by="name")
	assert nama, "run bpt.setup.seed_demo first"
	awal = (frappe.db.count(DT), frappe.db.count("Jejak Proses Tabung"), frappe.db.count("Arsip Replikasi"))
	try:
		_cek(DT, nama, konfig_uji)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
	akhir = (frappe.db.count(DT), frappe.db.count("Jejak Proses Tabung"), frappe.db.count("Arsip Replikasi"))
	assert akhir == awal and frappe.db.exists(DT, nama), f"the check left changes behind: {awal} -> {akhir}"
	print("ok")


def _cek(DT, nama, konfig_uji):
	# limits
	assert lewat_batas(DT, 101), "101 rows is over the count limit"
	assert not _lewat(0, 0) and not _lewat(-1, 10)
	assert _lewat(3, 20) and not _lewat(3, 60) and _lewat(4, 60) and _lewat(3, 0)
	assert not _lewat(5, 100) and _lewat(6, 100) and not _lewat(100, 5000) and _lewat(101, 10**6)
	# the floor: one ordinary delete at pilot scale passes (1 of 18 stations, 1 of 8 BPTs, 1 of 2 Workstation Types)
	assert BATAS_LANTAI == 2
	for n, lokal in ((1, 18), (1, 8), (1, 2), (2, 2), (2, 0)):
		assert not _lewat(n, lokal), f"{n} of {lokal} rows tripped the brake"
	assert not lewat_batas("Workstation Type", 1), "1 row of Workstation Type tripped the brake"

	# the day's count: the floor and the percentage count what was archived today (final leak-hunt RISK L)
	assert not _lewat(1, 8, 1) and _lewat(1, 8, 2) and _lewat(2, 8, 1), (
		"the floor is not counted over the day"
	)
	assert not _lewat(1, 100, 4) and _lewat(1, 100, 5)

	# the percentage base is the day's first count, not the live one (final leak-hunt RISK P): stored base 20 against
	# many more live rows (upserts after the first check) keeps 3 deletes held, and one ordinary delete still passes
	live = frappe.db.count(DT)
	assert live > 60, "run seed_demo: the check needs more than 60 retests"
	assert not lewat_batas(DT, 3, hari={}, dasar={}), (
		"3 of many rows tripped the brake before any base was stored"
	)
	frappe.db.set_single_value(
		"Status Replikasi",
		"arsip_harian",
		json.dumps({"tanggal": frappe.utils.nowdate(), "doctype": {}, "awal": {DT: 20}}),
	)
	frappe.db.value_cache.pop("Status Replikasi", None)
	assert dasar_hari() == {DT: 20}
	assert lewat_batas(DT, 3), "deletes were not held at the start-of-day base"
	assert not lewat_batas(DT, 1), "one ordinary delete tripped the brake"
	assert not lewat_batas(DT, 2) and not lewat_batas("Plant Floor", 1)
	# first check of the day notes the live count; harian_baru keeps the earlier base
	d = {}
	lewat_batas("Plant Floor", 1, hari={}, dasar=d)
	assert d == {"Plant Floor": frappe.db.count("Plant Floor")}
	x = json.loads(harian_baru({DT: 1}, None, {DT: 999, "Plant Floor": 7}))
	assert x["awal"] == {DT: 20, "Plant Floor": 7} and x["doctype"] == {DT: 1}, x
	# the day's first page records a base for every replicated DocType, even one that deletes nothing
	assert set(dasar_baru()) == set(skema.REPLIKA) - {DT}, "dasar_baru repeated a stored base or missed one"
	x = json.loads(harian_baru({}, None, dasar_baru()))
	assert x["doctype"] == {} and x["awal"][DT] == 20 and set(x["awal"]) == set(skema.REPLIKA), x
	# another day starts over
	frappe.db.set_single_value(
		"Status Replikasi",
		"arsip_harian",
		json.dumps({"tanggal": "2000-01-01", "doctype": {}, "awal": {DT: 20}}),
	)
	frappe.db.value_cache.pop("Status Replikasi", None)
	assert dasar_hari() == {} and not lewat_batas(DT, 3)
	frappe.db.set_single_value("Status Replikasi", "arsip_harian", "")
	frappe.db.value_cache.pop("Status Replikasi", None)

	# the approval: bench only (not whitelisted, System Manager, mode salinan), only for the brake's own stop of
	# that DocType, bound to the held page (cursor and sidik_halaman), adds up per DocType (final leak-hunt RISK M)
	S = "Status Replikasi"

	def tahan(alasan, kursor, sidik):
		frappe.db.set_single_value(
			S,
			{
				"tahap": "Berhenti",
				"alasan": alasan,
				"arsip_ditahan": json.dumps({"kursor": kursor, "sidik": sidik}),
				"izin_arsip": "",
			},
		)
		frappe.db.value_cache.pop(S, None)

	with konfig_uji(bpt_mode="tunggal"):
		_tolak(setujui, DT, 5, commit=False)
	with konfig_uji(bpt_mode="salinan"):
		kursor = int(frappe.db.get_single_value(S, "kursor", cache=False) or 0)
		sidik = sidik_halaman([{"doctype": DT, "nama": nama}], [])
		assert sidik != sidik_halaman([{"doctype": DT, "nama": nama + "x"}], [])
		tahan(f"batas-arsip:{DT}", kursor, sidik)
		for salah in ((DT, 0), (DT, IZIN_MAKS + 1), (DT, True), (DT, "5"), ("User", 5), (None, 5)):
			_tolak(setujui, *salah, commit=False)
		_tolak(setujui, "Workstation", 5, commit=False)  # the stop names another DocType
		for alasan in (
			"kursor-di-depan",
			"cloud-anjlok",
			"",
		):  # not the brake's stop: lanjutkan, after the fix
			tahan(alasan, kursor, sidik)
			_tolak(setujui, DT, 5, commit=False)
			assert frappe.db.get_single_value(S, "tahap", cache=False) == "Berhenti", (
				f"setujui lifted {alasan!r}"
			)
		tahan(f"batas-arsip:{DT}", kursor + 1, sidik)  # the held page is of another cursor
		_tolak(setujui, DT, 5, commit=False)
		tahan(f"batas-arsip:{DT}", kursor, sidik)
		assert izin(kursor, sidik) == {}, "an approval exists before the check gave one"
		assert setujui(DT, 150, commit=False) == {"kursor": kursor, "sidik": sidik, "doctype": {DT: 150}}
		assert frappe.db.get_single_value(S, "tahap", cache=False) == "Normal"
		frappe.db.set_single_value(S, {"tahap": "Berhenti", "alasan": "batas-arsip:Workstation"})
		frappe.db.value_cache.pop(S, None)
		setujui("Workstation", 18, commit=False)  # the same page stopped again on another DocType: adds up
		assert izin(kursor, sidik) == {DT: 150, "Workstation": 18}, izin(kursor, sidik)
		assert izin(kursor + 1, sidik) == {} and izin(kursor, "0" * 64) == {}, (
			"an approval covered another page"
		)
		z = izin(kursor, sidik)
		assert lewat_batas(DT, 101, hari={}) and not lewat_batas(DT, 101, z) and not lewat_batas(DT, 150, z)
		assert lewat_batas(DT, 151, z, hari={}), "an approval let more rows through than approved"
		assert lewat_batas("Plant Floor", 10**6, z), "an approval of one DocType let another through"
		for rusak in (
			"{",
			'{"kursor": "1", "doctype": {}}',
			f'{{"kursor": {kursor}, "doctype": {{"{DT}": 5}}}}',
		):
			frappe.db.set_single_value(S, "izin_arsip", rusak)
			frappe.db.value_cache.pop(S, None)
			assert izin(kursor, sidik) == {}, f"a broken approval {rusak!r} approved something"
		# taken while a round runs: refused (the puller's lock, held by a second connection)
		from bpt.replikasi import log, salinan

		tahan(f"batas-arsip:{DT}", kursor, sidik)
		db2 = log._koneksi_kedua()
		try:
			assert db2.sql("select get_lock(%s, 0)", salinan._kunci())[0][0] == 1
			_tolak(setujui, DT, 5, commit=False)
		finally:
			db2.sql("select release_all_locks()")
			db2.close()
		for user in ("pemilik@sumedang.test", "pertamina@contoh.test"):
			frappe.set_user(user)
			try:
				_tolak(setujui, DT, 5, commit=False, galat=frappe.PermissionError)
			finally:
				frappe.set_user("Administrator")
	assert setujui not in frappe.whitelisted

	# locks: nothing here is a whitelisted method, and no BPT role or Guest can read the archive
	import sys

	for k, v in vars(sys.modules[__name__]).items():
		if callable(v) and getattr(v, "__module__", None) == __name__:
			assert v not in frappe.whitelisted, f"arsip.{k} is whitelisted"
	pengguna = {
		"BPT User": "operator@sumedang.test",
		"Pemilik BPT": "pemilik@sumedang.test",
		"Pertamina": "pertamina@contoh.test",
		"Pertamina MOR": "mor3@contoh.test",
		"Guest": "Guest",
	}
	for peran, user in pengguna.items():
		assert user == "Guest" or frappe.db.exists("User", user), f"demo user {user} missing: run seed_demo"
		assert user == "Guest" or peran in frappe.get_roles(user), f"{user} lacks {peran}"
	assert "Paket Max" in frappe.get_roles("pemilik@sumedang.test"), (
		"pemilik@sumedang.test should have Paket Max"
	)
	for peran, user in pengguna.items():
		frappe.set_user(user)
		try:
			assert not frappe.has_permission("Arsip Replikasi", "read"), f"{peran} can read the archive"
			try:
				assert not frappe.get_list("Arsip Replikasi"), f"{peran} listed the archive"
			except frappe.PermissionError:
				frappe.clear_messages()
			if user != "Guest":
				_tolak(pulihkan, "1", galat=frappe.PermissionError)
				_tolak(hapus_permanen, "1", galat=frappe.PermissionError)
		finally:
			frappe.set_user("Administrator")

	with konfig_uji(bpt_mode="tunggal"):
		for fn, arg in ((arsipkan, (DT, [nama], 1)), (pulihkan, ("1",)), (hapus_permanen, ("1",))):
			_tolak(fn, *arg)
	assert frappe.db.exists(DT, nama)

	with konfig_uji(bpt_mode="salinan"):
		assert arsipkan(DT, ["RTB-TIDAK-ADA"], 1) == 0, "a missing name is skipped"
		assert arsipkan(DT, [], 1) == 0
		for salah in (["x" * 141], [None], [""]):
			_tolak(arsipkan, DT, salah, 1)
		_tolak(arsipkan, "User", ["Administrator"], 1)

		sebelum = _rekam(DT, nama)
		anak_awal = sebelum["jejak_proses"]
		assert sebelum["induk"] and anak_awal, f"{nama} has no rows or no Jejak rows"
		assert arsipkan(DT, [nama, nama, "RTB-TIDAK-ADA"], 77) == 1

		assert not frappe.db.exists(DT, nama), "the parent is still there"
		assert not frappe.db.exists("Jejak Proses Tabung", {"parent": nama}), "the children are still there"
		baris = frappe.get_all("Arsip Replikasi", {"nama": nama}, ["name", "status", "urutan"])
		assert len(baris) == 1 and baris[0].status == "Diarsip" and baris[0].urutan == 77
		arsip_nama = baris[0].name
		asli = frappe.db.get_value("Arsip Replikasi", arsip_nama, "isi")
		isi = json.loads(asli)
		assert isi["baris"]["name"] == nama and len(isi["anak"]["jejak_proses"]) == len(anak_awal)

		def tidak_ada_sisa(pesan):
			assert not frappe.db.exists(DT, nama), f"{pesan}: a parent row remains"
			assert not frappe.db.exists("Jejak Proses Tabung", {"parent": nama}), (
				f"{pesan}: child rows remain"
			)
			assert frappe.db.get_value("Arsip Replikasi", arsip_nama, "status") == "Diarsip", pesan

		def rusak_lalu_tolak(ubah, pesan):
			x = json.loads(asli)
			ubah(x)
			frappe.db.set_value("Arsip Replikasi", arsip_nama, "isi", json.dumps(x))
			try:
				pulihkan(arsip_nama, commit=False)
				raise AssertionError(f"{pesan}: a tampered archive was restored")
			except Exception as e:  # ValidationError, or the driver's IntegrityError for a duplicate name
				if not isinstance(e, frappe.ValidationError) and type(e).__name__ != "IntegrityError":
					raise
				frappe.clear_messages()
			tidak_ada_sisa(pesan)

		def kolom_palsu(x):
			x["baris"]["kolom_palsu`; drop table x; --"] = 1

		def anak_induk_lain(x):  # the parent goes in first, then a child fails on its parent key
			x["anak"]["jejak_proses"][-1]["parent"] = "RTB-LAIN"

		def anak_ganda(x):  # a duplicate child name fails at the database, after the parent went in
			x["anak"]["jejak_proses"][-1]["name"] = x["anak"]["jejak_proses"][0]["name"]

		def doctype_lain(x):
			x["doctype"] = "User"

		rusak_lalu_tolak(kolom_palsu, "unknown column")
		rusak_lalu_tolak(anak_induk_lain, "child of another parent")
		rusak_lalu_tolak(anak_ganda, "duplicate child name")
		rusak_lalu_tolak(doctype_lain, "other doctype")
		frappe.db.set_value("Arsip Replikasi", arsip_nama, "isi", asli)

		pulihkan(arsip_nama, commit=False)
		assert frappe.db.get_value("Arsip Replikasi", arsip_nama, "status") == "Dipulihkan"
		assert _rekam(DT, nama) == sebelum, "the restored rows differ from the originals"
		_tolak(pulihkan, arsip_nama, commit=False)  # not twice

		# permanent delete empties the content and keeps a trace
		assert arsipkan(DT, [nama], 78) == 1
		neu = frappe.get_all("Arsip Replikasi", {"nama": nama, "status": "Diarsip"}, pluck="name")[0]
		hapus_permanen(neu, commit=False)
		d = frappe.db.get_value("Arsip Replikasi", neu, ["status", "isi"], as_dict=True)
		assert d.status == "Dihapus" and not d.isi
		_tolak(pulihkan, neu, commit=False)
		_tolak(hapus_permanen, neu, commit=False)
		# a document save or delete is refused, Administrator's included: an edited `isi` would be restored later
		from frappe.client import delete as hapus_dok
		from frappe.client import set_value

		_tolak(set_value, "Arsip Replikasi", arsip_nama, "status", "Diarsip", galat=frappe.PermissionError)
		_tolak(hapus_dok, "Arsip Replikasi", arsip_nama, galat=frappe.PermissionError)
		assert frappe.db.exists("Arsip Replikasi", arsip_nama), "the archive row was deleted through a document"
