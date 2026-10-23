"""The change log of the hybrid split: which replicated records changed, in commit order (spec §6.1).

Why a log and not "modified > last sync": a row's `modified` is set when the transaction starts, but the row
becomes visible when it commits, so a slow transaction can commit a row with an older `modified` after a
reader has moved past it. The log row is written in the same transaction as the change, and its `urutan` is
assigned later (at commit time, in order), so a reader that follows `urutan` never skips a change.

Only mode `sumber` records, and only DocTypes in `skema.REPLIKA`. A child row is recorded as its parent.
"""

from collections.abc import Iterable

import frappe

from bpt.replikasi import konfig_uji, mode, skema

JENIS = ("simpan", "hapus", "ganti_nama", "gabung")  # gabung = rename with merge

_SEQ = "log_replikasi_id_seq"
_BATCH = 1000


def _aktif(doctype: str) -> bool:
	return mode() == "sumber" and doctype in skema.REPLIKA


def _sisip(doctype: str, baris: list[tuple]) -> None:
	"""One multi-row INSERT of (nama, jenis, nama_lama) rows, in the caller's transaction."""
	user = frappe.session.user
	satu = f"(nextval(`{_SEQ}`), %s, %s, %s, %s, NULL, NOW(6), NOW(6), %s, %s, 0, 0)"
	for i in range(0, len(baris), _BATCH):
		potong = baris[i : i + _BATCH]
		nilai = []
		for nama, jenis, lama in potong:
			nilai += [doctype, nama, jenis, lama, user, user]
		frappe.db.sql(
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
		if method == "on_change":
			catat(dt, nama)
		return
	if method == "on_change":
		if not doc.flags.in_delete:
			catat(dt, nama)
	elif method == "after_delete":
		catat(dt, nama, "hapus")
	elif method == "after_rename":
		lama, baru, gabung = args[:3]
		catat(dt, baru, "gabung" if gabung else "ganti_nama", lama)


def _jumlah(**filter) -> int:
	return frappe.db.count("Log Replikasi", filter)


def _check():
	"""Part 1, rolled back: `bench --site bpt.localhost execute bpt.replikasi.log._check` (needs seed_demo)."""
	try:
		_check_bagian_1()
	finally:
		frappe.db.rollback()
	print("ok")


def _check_bagian_1():
	ws = frappe.db.get_value("Workstation", {}, "name", order_by="name")
	rt_src = frappe.db.get_value("Retest Tabung", {"status": "Lulus"}, "name", order_by="name")
	assert ws and rt_src, "run bpt.setup.seed_demo first"

	def maks():
		return frappe.db.sql("select coalesce(max(name), 0) from `tabLog Replikasi`")[0][0]

	def baris(dt, nama=None, **kw):
		return _jumlah(ref_doctype=dt, **({"nama": nama} if nama else {}), **kw)

	# standalone: nothing recorded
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
