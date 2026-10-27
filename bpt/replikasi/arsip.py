"""Archive instead of delete, on the on-prem copy (design §6.3 "Hapus jadi arsip", A7, T7). Why this module exists:

The cloud deleting a record must never delete Pertamina's copy (a breached or broken cloud could otherwise wipe it).
The puller (Task 5) calls `arsipkan` for a delete in a page: the parent row and its children move whole into
`Arsip Replikasi` (a JSON of every local column) and leave the tables the screens read. `lewat_batas` is its brake:
a page that would archive more than `BATAS_JUMLAH` rows, or more than `BATAS_PERSEN` percent of what the copy holds,
is stopped before anything is applied.

Getting a record back (`pulihkan`) or removing it for good (`hapus_permanen`) is a bench command run by our team on
Pertamina's written approval (A7), System Manager only, never a whitelisted method. Both audit through
`replikasi.audit` (names and ids, never record content).
"""

import datetime
import decimal
import json

import frappe

from bpt.replikasi import audit, mode, skema

BATAS_JUMLAH = 100  # most rows one page may archive
BATAS_PERSEN = 5  # most percent of the local rows of a DocType one page may archive
MAKS_NAMA = 140


def _lewat(n: int, lokal: int) -> bool:
	"""True when archiving `n` of `lokal` local rows is over either limit (exactly at a limit is allowed)."""
	if n <= 0:
		return False
	return n > BATAS_JUMLAH or n * 100 > BATAS_PERSEN * lokal


def lewat_batas(doctype: str, n: int) -> bool:
	"""True when archiving `n` rows of `doctype` is more than a page may do. Counts the local rows."""
	return _lewat(int(n), frappe.db.count(doctype))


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
	assert _lewat(1, 10) and not _lewat(1, 20) and _lewat(2, 20) and _lewat(1, 0)
	assert not _lewat(5, 100) and _lewat(6, 100) and not _lewat(100, 5000) and _lewat(101, 10**6)
	lokal = frappe.db.count("Workstation Type")
	assert lewat_batas("Workstation Type", 1) == (lokal < 20), "1 row of Workstation Type vs 5 percent"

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
