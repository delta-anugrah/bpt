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
	"""The archive row, locked, in one of `status`, with its parsed `isi`."""
	if not frappe.db.exists("Arsip Replikasi", arsip_nama):
		frappe.throw("Arsip tidak ada.", frappe.ValidationError)
	d = frappe.get_doc("Arsip Replikasi", arsip_nama)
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


def pulihkan(arsip_nama: str) -> None:
	"""Put an archived record (and its children) back, exactly as it was. System Manager, mode salinan. Refuses
	when the name exists again (the cloud made it anew and the puller applied it). Commits."""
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
	frappe.db.commit()
	audit(hasil="arsip:pulihkan", arsip=d.name, doctype=doctype, nama=d.nama, oleh=frappe.session.user)


def hapus_permanen(arsip_nama: str) -> None:
	"""Erase an archived record's content for good (Pertamina admin's written approval, A7). The archive row stays
	as a trace with status Dihapus and an empty `isi`. System Manager, mode salinan. Commits."""
	_pastikan_admin()
	_pastikan_salinan()
	d = _ambil(arsip_nama, "Diarsip", "Dipulihkan")
	frappe.db.set_value("Arsip Replikasi", d.name, {"status": "Dihapus", "isi": ""}, update_modified=False)
	frappe.db.commit()
	audit(hasil="arsip:hapus", arsip=d.name, doctype=d.ref_doctype, nama=d.nama, oleh=frappe.session.user)


def _tabel(doctype: str) -> dict:
	"""Every column of a record and its children, as the database holds it (for the round-trip comparison)."""
	hasil = {
		"induk": frappe.db.sql(f"select * from `tab{doctype}` order by name", as_dict=True),
	}
	for fieldname, dt_anak in _anak(doctype).items():
		hasil[fieldname] = frappe.db.sql(f"select * from `tab{dt_anak}` order by name", as_dict=True)
	return hasil


def _check():
	"""`bench --site bpt.localhost execute bpt.replikasi.arsip._check` (needs seed_demo). Rolled back."""
	from bpt.replikasi import konfig_uji

	DT = "Retest Tabung"
	try:
		nama = frappe.db.get_value(DT, {"status": "Lulus"}, "name", order_by="name")
		assert nama, "run bpt.setup.seed_demo first"
		awal_arsip = frappe.db.count("Arsip Replikasi")

		# limits
		assert lewat_batas(DT, 101), "101 rows is over the count limit"
		assert not _lewat(0, 0) and not _lewat(-1, 10)
		assert _lewat(1, 10) and not _lewat(1, 20) and _lewat(2, 20) and _lewat(1, 0)
		assert not _lewat(5, 100) and _lewat(6, 100) and not _lewat(100, 5000) and _lewat(101, 10**6)
		lokal = frappe.db.count("Workstation Type")
		assert lewat_batas("Workstation Type", 1) == (lokal < 20), "1 row of Workstation Type vs 5 percent"

		with konfig_uji(bpt_mode="tunggal"):
			for fn, arg in ((arsipkan, (DT, [nama], 1)), (pulihkan, ("1",)), (hapus_permanen, ("1",))):
				try:
					fn(*arg)
				except frappe.ValidationError:
					frappe.clear_messages()
					continue
				raise AssertionError(f"{fn.__name__} ran outside mode salinan")
		assert frappe.db.exists(DT, nama)

		with konfig_uji(bpt_mode="salinan"):
			assert arsipkan(DT, ["RTB-TIDAK-ADA"], 1) == 0, "a missing name is skipped"
			assert arsipkan(DT, [], 1) == 0
			for salah in (["x" * 141], [None], [""]):
				try:
					arsipkan(DT, salah, 1)
				except frappe.ValidationError:
					frappe.clear_messages()
					continue
				raise AssertionError(f"arsipkan accepted {salah!r}")
			try:
				arsipkan("User", ["Administrator"], 1)
				raise AssertionError("arsipkan took a DocType outside REPLIKA")
			except frappe.ValidationError:
				frappe.clear_messages()

			sebelum = _tabel(DT)
			assert any(r["name"] == nama for r in sebelum["induk"])
			anak_awal = [a for a in sebelum["jejak_proses"] if a["parent"] == nama]
			assert anak_awal, f"{nama} has no Jejak rows"
			assert arsipkan(DT, [nama, nama, "RTB-TIDAK-ADA"], 77) == 1

			assert not frappe.db.exists(DT, nama), "the parent is still there"
			assert not frappe.db.exists("Jejak Proses Tabung", {"parent": nama}), (
				"the children are still there"
			)
			baris = frappe.get_all("Arsip Replikasi", {"nama": nama}, ["name", "status", "urutan"])
			assert len(baris) == 1 and baris[0].status == "Diarsip" and baris[0].urutan == 77
			isi = json.loads(frappe.db.get_value("Arsip Replikasi", baris[0].name, "isi"))
			assert isi["baris"]["name"] == nama and len(isi["anak"]["jejak_proses"]) == len(anak_awal)
			assert frappe.db.count("Arsip Replikasi") == awal_arsip + 1

			# who may restore
			arsip_nama = baris[0].name
			try:
				frappe.set_user("Guest")
				pulihkan(arsip_nama)
				raise AssertionError("Guest restored an archive")
			except frappe.PermissionError:
				frappe.clear_messages()
			finally:
				frappe.set_user("Administrator")

			# a tampered archive is refused and writes nothing
			asli = frappe.db.get_value("Arsip Replikasi", arsip_nama, "isi")
			rusak = json.loads(asli)
			rusak["baris"]["kolom_palsu`; drop table x; --"] = 1
			frappe.db.set_value("Arsip Replikasi", arsip_nama, "isi", json.dumps(rusak))
			try:
				pulihkan(arsip_nama)
				raise AssertionError("a tampered archive was restored")
			except frappe.ValidationError:
				frappe.clear_messages()
			frappe.db.set_value("Arsip Replikasi", arsip_nama, "isi", asli)
			assert not frappe.db.exists(DT, nama)

			pulihkan(arsip_nama)
			assert frappe.db.get_value("Arsip Replikasi", arsip_nama, "status") == "Dipulihkan"
			assert _tabel(DT) == sebelum, "the restored rows differ from the originals"
			for fn in (pulihkan,):
				try:
					fn(arsip_nama)
					raise AssertionError("a restored archive was restored twice")
				except frappe.ValidationError:
					frappe.clear_messages()

			# permanent delete empties the content and keeps a trace; the name existing again blocks a restore
			assert arsipkan(DT, [nama], 78) == 1
			neu = frappe.get_all("Arsip Replikasi", {"nama": nama, "status": "Diarsip"}, pluck="name")[0]
			hapus_permanen(neu)
			d = frappe.db.get_value("Arsip Replikasi", neu, ["status", "isi"], as_dict=True)
			assert d.status == "Dihapus" and not d.isi
			try:
				pulihkan(neu)
				raise AssertionError("a deleted archive was restored")
			except frappe.ValidationError:
				frappe.clear_messages()
	finally:
		frappe.db.rollback()
	print("ok")
