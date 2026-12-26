"""Surat Perintah Kerja (SPK): Pertamina's work order to a BPT, kept as the scanned, signed PDF (Abel 2026-11-15, request
from Pertamina; spec docs/superpowers/specs/2026-11-15-spk-alokasi.md).

Every SPK stays (a history per BPT, never overwritten): a wrong one is marked `dibatalkan`, not deleted. Pertamina
uploads for every BPT, a Pertamina MOR user for its own MOR's BPTs; an owner (Pemilik BPT) only reads and downloads its
own BPT's; an operator (BPT User) sees nothing. The scope follows Alokasi Tabung's (`alokasi._lingkup`): Frappe's User
Permission filter lets a row with an empty `plant_floor` (a registered BPT without records) through, so it is a query
condition and a has_permission hook of its own (hooks.py). The PDF is a private File attached to the SPK: Frappe serves
`/private/files/...` only to a user who may read that SPK (`File.has_permission`), so `boleh` is the download fence.

In the hybrid split the on-prem copy owns the SPKs and pushes them, file included, to the cloud
(`replikasi.salinan.dorong_spk` -> `replikasi.sumber.spk`), where owners sign in. On the cloud (mode sumber) with a
copy connected (`akses.ada_salinan`) nothing but that push (`frappe.flags.bpt_replikasi`) inserts, changes or deletes
an SPK or a File attached to one. While on-prem is pending (no copy connected, Abel 2026-11-24) Pertamina and
Pertamina MOR upload and cancel on the cloud by Setelan Akses `spk_ubah`; nothing deletes one there either.
"""

import hashlib
import os
import re

import frappe

from bpt import alokasi, peran

DT = "Surat Perintah Kerja"
BERKAS_MAKS = 10 * 1024 * 1024  # bytes: a scanned letter of a few pages; the cloud endpoint takes no more
TEKS_MAKS = 1000  # keterangan, alasan_batal
NOMOR_MAKS = 140
# the metadata the copy pushes (plus name, plant_floor, sidik, diubah); the file goes once, with the row's first push
KIRIM = ("nomor", "tanggal", "berlaku_dari", "berlaku_sampai", "keterangan", "dibatalkan", "alasan_batal")
# which BPT and which document an SPK is: fixed after insert, or the history would lie
TETAP = ("alokasi", "berkas")
BACA = (None, "read", "report", "print", "export")
TOLAK_CLOUD = "SPK diunggah di server Pertamina; di BPT Auto hanya bisa dilihat."
TOLAK_HAPUS = "SPK tidak bisa dihapus. Tandai Dibatalkan dan isi alasannya."
TOLAK_TETAP = "BPT dan dokumen SPK tidak bisa diubah setelah disimpan. Batalkan SPK ini dan buat yang baru."
TOLAK_BERKAS = "Dokumen SPK yang sudah disimpan tidak bisa diubah atau dihapus. Batalkan SPK-nya."
TOLAK_SAMA = "Dokumen yang sama sudah dipakai SPK lain."
# control characters; a Small Text keeps line breaks and tabs, a one-line field nothing
_KENDALI = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_KENDALI_SATU_BARIS = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def periksa_pdf(isi: bytes) -> str:
	"""The only PDF check (the controller and the cloud endpoint): 1 byte to BERKAS_MAKS, starting with `%PDF-`.
	Returns the SHA-256 hex; raises ValueError otherwise."""
	if not isinstance(isi, bytes | bytearray) or not 0 < len(isi) <= BERKAS_MAKS or not isi.startswith(b"%PDF-"):
		raise ValueError("bukan PDF yang sah")
	return hashlib.sha256(isi).hexdigest()


def teks_sah(nilai, maks: int, satu_baris: bool = False) -> bool:
	"""A str of at most `maks` characters with no `<` or `>` (Desk and BPT Live draw texts into HTML) and no control
	character but line break and tab (`satu_baris`: none at all). Shared by the controller and the cloud endpoint."""
	return (
		isinstance(nilai, str)
		and len(nilai) <= maks
		and "<" not in nilai
		and ">" not in nilai
		and not (_KENDALI_SATU_BARIS if satu_baris else _KENDALI).search(nilai)
	)


def _lingkup(user: str):
	"""alokasi._lingkup, but an operator gets nothing (Abel 2026-11-15): None every row, a MOR, or the owner's Plant
	Floors."""
	scope = alokasi._lingkup(user)
	if isinstance(scope, set) and peran.PEMILIK not in frappe.get_roles(user):
		return set()
	return scope


def kondisi(user=None) -> str:
	"""permission_query_conditions: lists, reports and get_list hold to the user's SPKs."""
	scope = _lingkup(user or frappe.session.user)
	if scope is None:
		return ""
	if isinstance(scope, str):
		return f"`tab{DT}`.mor = {frappe.db.escape(scope)}" if scope else "1=0"
	return f"`tab{DT}`.plant_floor in ({', '.join(frappe.db.escape(p) for p in sorted(scope))})" if scope else "1=0"


def kondisi_berkas(user=None, doctype=None) -> str:
	"""permission_query_conditions of File, ANDed with Frappe's own (which lets every row attached to a readable
	DocType through): a File attached to an SPK only when the user may read that SPK. Frappe's condition ends in
	`OR (attached_to_doctype IN (...))` without outer parentheses, so this one binds to that branch only, the one
	SPK rows (always private, always attached) come through."""
	k = kondisi(user)
	if not k:
		return ""
	return (
		f"(ifnull(`tabFile`.attached_to_doctype, '') != {frappe.db.escape(DT)}"
		f" or `tabFile`.attached_to_name in (select `tab{DT}`.name from `tab{DT}` where {k}))"
	)


def ikut_alokasi(doc=None, method=None) -> None:
	"""Every SPK's `plant_floor` and `mor` follow its Alokasi row (`modified` bumped, so `salinan.dorong_spk` sends
	it again): `alokasi.sinkron` links a registered BPT's row to its new Plant Floor or moves it to another MOR with
	db.set_value, and a System Manager may change them on the Alokasi form (doc_events on_update). One SQL update;
	SPK is not replicated, so no change log (table names spelled out: log.py's write scanner reads `tab{` as a
	possibly replicated table)."""
	frappe.db.sql(
		"""update `tabSurat Perintah Kerja` s join `tabAlokasi Tabung` a on a.name = s.alokasi
		set s.plant_floor = a.plant_floor, s.mor = a.mor, s.modified = %s
		where not (s.plant_floor <=> a.plant_floor and s.mor <=> a.mor)""",
		frappe.utils.now_datetime(),
	)


def _baris(doc) -> tuple:
	"""(mor, plant_floor) to judge a document by: what is stored for a saved SPK, its Alokasi row's for a new one. Never
	the values the client sent: a MOR user could send another MOR's SPK with its own MOR in `mor`, or a new SPK
	carrying the `name` of one of its own MOR's (Document.insert checks create before it sets the name)."""
	nama = doc.get("name")
	if nama and not doc.is_new() and (ada := frappe.db.get_value(DT, nama, ["mor", "plant_floor"])):
		return tuple(ada)
	if doc.get("alokasi") and (ada := frappe.db.get_value(alokasi.DT, doc.get("alokasi"), ["mor", "plant_floor"])):
		return tuple(ada)
	return None, None


def boleh(doc, ptype=None, user=None) -> bool:
	"""has_permission: Pertamina and System Managers every SPK; a MOR user its MOR's (read, write, create); an owner
	reads its own BPT's; anyone else nothing. The DocPerms decide which of these a role may do at all."""
	scope = _lingkup(user or frappe.session.user)
	if scope is None:
		return True
	mor, plant_floor = _baris(doc)
	if isinstance(scope, str):
		if mor is None:
			# a blank new form (Frappe asks "write" of one before an upload): no BPT yet, the insert asks again
			return bool(scope) and ptype in ("create", "write") and not doc.get("alokasi")
		return bool(scope) and mor == scope
	return ptype in BACA and bool(plant_floor) and plant_floor in scope


def periksa(doc) -> None:
	"""The controller's `validate`: BPT and document fixed after insert, the BPT's MOR and Plant Floor from its Alokasi
	row, the texts, the dates, the PDF and its fingerprint."""
	replikasi = bool(frappe.flags.bpt_replikasi)
	lama = None
	if not doc.is_new():
		lama = doc.get_doc_before_save() or frappe.db.get_value(DT, doc.name, list(TETAP), as_dict=True)
		lama = lama or frappe._dict()
		if not replikasi and any((doc.get(f) or "") != (lama.get(f) or "") for f in TETAP):
			frappe.throw(TOLAK_TETAP, frappe.PermissionError)
	baris = doc.alokasi and frappe.db.get_value(alokasi.DT, doc.alokasi, ["mor", "plant_floor"], as_dict=True)
	if not baris:
		frappe.throw("BPT tidak ditemukan di Alokasi Tabung.", title="SPK tidak valid")
	doc.mor, doc.plant_floor = baris.mor, baris.plant_floor
	if not teks_sah(doc.nomor, NOMOR_MAKS, satu_baris=True) or not (doc.nomor or "").strip():
		frappe.throw(f"Nomor SPK 1-{NOMOR_MAKS} karakter, satu baris, tanpa < atau >.", title="SPK tidak valid")
	for f, label in (("keterangan", "Keterangan"), ("alasan_batal", "Alasan dibatalkan")):
		if not teks_sah(doc.get(f) or "", TEKS_MAKS):
			frappe.throw(f"{label} paling banyak {TEKS_MAKS} karakter, tanpa < atau >.", title="SPK tidak valid")
	if frappe.utils.cint(doc.dibatalkan) and not (doc.alasan_batal or "").strip():
		frappe.throw("Isi alasan SPK dibatalkan.", title="SPK tidak valid")
	# getdate(None) is today: compare only when both are set
	if doc.berlaku_dari and doc.berlaku_sampai:
		if frappe.utils.getdate(doc.berlaku_sampai) < frappe.utils.getdate(doc.berlaku_dari):
			frappe.throw("Berlaku sampai tidak boleh sebelum Berlaku dari.", title="SPK tidak valid")
	if lama is None or (doc.berkas or "") != (lama.get("berkas") or ""):
		_periksa_berkas(doc)
	# the scope again, now that mor and plant_floor come from the Alokasi row: Document.insert checked create before
	# the name and the BPT were settled
	if not replikasi and not boleh(doc, "create" if doc.is_new() else "write"):
		frappe.throw(peran.TOLAK, frappe.PermissionError)


def _periksa_berkas(doc) -> None:
	"""`berkas` names a private File that is attached to this SPK already, or that the session user uploaded and is
	unattached (or hangs on this form's temporary name: Frappe's uploader attaches a new form's file to
	`new-surat-perintah-kerja-…` and relinks it after insert). Nobody points an SPK at someone else's private file. Its
	content passes `periksa_pdf`, whose fingerprint becomes `sidik`."""
	url = doc.berkas or ""
	if not url.startswith("/private/files/"):
		frappe.throw(
			"Dokumen SPK harus diunggah sebagai berkas privat. Unggah ulang PDF-nya dengan pilihan Privat.",
			title="Dokumen SPK",
		)
	user, sementara = frappe.session.user, doc.get("__temporary_name")

	def sah(f) -> bool:
		if f.attached_to_doctype == DT and f.attached_to_name == doc.name:
			return True
		if f.owner != user:
			return False
		return not f.attached_to_doctype or bool(
			sementara and f.attached_to_doctype == DT and f.attached_to_name == sementara
		)

	calon = frappe.get_all(
		"File",
		filters={"file_url": url, "is_private": 1, "is_folder": 0},
		fields=["name", "owner", "attached_to_doctype", "attached_to_name"],
		order_by="creation desc",
	)
	f = next((f for f in calon if sah(f)), None)
	if not f:
		frappe.throw("Dokumen SPK tidak ditemukan. Unggah ulang PDF-nya.", title="Dokumen SPK")
	# one File per SPK document: Frappe gives an upload of the same content the existing file_url, and a second row
	# on that URL would let its owner download, or make public, another SPK's PDF. The cloud's push may share
	# (the same bytes under two SPKs, nothing to leak)
	if not frappe.flags.bpt_replikasi and frappe.db.count("File", {"file_url": url}) != 1:
		frappe.throw(TOLAK_SAMA, title="Dokumen SPK")
	try:
		jalur = frappe.get_doc("File", f.name).get_full_path()
		if os.path.getsize(jalur) > BERKAS_MAKS:
			raise ValueError("terlalu besar")
		with open(jalur, "rb") as h:
			doc.sidik = periksa_pdf(h.read(BERKAS_MAKS + 1))
	except (OSError, ValueError):
		frappe.throw("Dokumen SPK harus PDF, paling besar 10 MB.", title="Dokumen SPK")


def cek_tulis(doc, method=None) -> None:
	"""doc_events `validate`, `on_update` (`flags.ignore_validate` skips validate) and `on_trash` of an SPK. On the
	cloud (mode sumber) with a copy connected the copy owns SPKs: no write without `frappe.flags.bpt_replikasi`; while
	none is (`akses.ubah_cloud`, Abel 2026-11-24) a user with `spk_ubah` uploads and cancels there, its scope still
	`boleh`'s. Outside tunggal nothing deletes one (a history: cancel, never delete); in tunggal the DocPerm (System
	Manager) decides."""
	from bpt import akses  # akses imports peran, which this module imports
	from bpt.replikasi import mode

	if frappe.flags.bpt_replikasi:
		return
	m = mode()
	if m == "sumber" and not akses.ubah_cloud("spk_ubah"):
		frappe.throw(TOLAK_CLOUD, frappe.PermissionError)
	if method == "on_trash" and m != "tunggal":
		frappe.throw(TOLAK_HAPUS, frappe.PermissionError)


def jaga_berkas(doc, method=None) -> None:
	"""doc_events of File (before_insert, before_validate, validate, on_update) and `kunci.BerkasKunci.on_trash` (File's
	own on_trash removes the file from disk before any doc_events hook). On the cloud no File attached to an SPK is
	written without `frappe.flags.bpt_replikasi`; everywhere, a saved SPK's own document (its `berkas`) is neither
	changed nor deleted while the SPK exists. Frappe's attach and relink use db.set_value and never reach here."""
	from bpt.replikasi import mode

	if frappe.flags.bpt_replikasi:
		return
	baru = doc.is_new() or doc.flags.in_insert
	lama = (
		None
		if baru
		else frappe.db.get_value(
			"File",
			doc.name,
			["attached_to_doctype", "attached_to_name", "file_url", "is_private"],
			as_dict=True,
		)
	)
	pindah = lama and (
		(lama.file_url or "") != (doc.get("file_url") or "")
		or frappe.utils.cint(lama.is_private) != frappe.utils.cint(doc.get("is_private"))
	)
	# another row on an SPK's document (Frappe's content dedupe gives a new upload the existing file_url): it would be
	# downloadable by its own owner, and its is_private toggle moves the SPK's PDF to public. New rows sharing the URL
	# or the content are refused, and so is moving one (file_url, is_private); deleting one keeps the shared file
	if method != "on_trash" and (baru or pindah) and _dipakai_spk(doc):
		frappe.throw(TOLAK_SAMA, frappe.PermissionError)
	pasangan = {(doc.get("attached_to_doctype"), doc.get("attached_to_name"))}
	if lama:
		pasangan.add((lama.attached_to_doctype, lama.attached_to_name))
	pasangan = {n for dt, n in pasangan if dt == DT and n}
	if not pasangan:
		return
	from bpt import akses

	# the cloud: only the push, or (no copy connected) a user with `spk_ubah`, whose write on the SPK is checked below
	if mode() == "sumber" and not akses.ubah_cloud("spk_ubah"):
		frappe.throw(TOLAK_CLOUD, frappe.PermissionError)
	# frappe.client.insert or set_value of attached_to skips upload_file's write check: a stranger's PDF would show in
	# another MOR's SPK attachments. A new form's temporary name is no SPK yet (its scope is checked on save)
	for n in pasangan:
		if frappe.db.exists(DT, n) and not frappe.get_doc(DT, n).has_permission("write"):
			frappe.throw(TOLAK_BERKAS, frappe.PermissionError)
	if baru:
		return
	url = {doc.get("file_url"), lama.file_url if lama else None} - {None, ""}
	if pindah or any(frappe.db.get_value(DT, n, "berkas") in url for n in pasangan):
		frappe.throw(TOLAK_BERKAS, frappe.PermissionError)


def _dipakai_spk(doc) -> bool:
	"""Another File attached to an SPK (a saved one or a new form's temporary name) on this row's file_url or with
	its content."""
	url, hash_ = doc.get("file_url") or "", doc.get("content_hash") or ""
	if not url and not hash_:
		return False
	return bool(
		frappe.db.sql(
			"select 1 from `tabFile` where attached_to_doctype = %s and name != %s"
			" and ((%s != '' and file_url = %s) or (%s != '' and content_hash = %s)) limit 1",
			(DT, doc.name or "", url, url, hash_, hash_),
		)
	)


def pdf_contoh(tanda: str = "", isi: int = 0) -> bytes:
	"""A valid one-page PDF for the checks (Frappe parses an uploaded `.pdf` for JavaScript and refuses a broken one),
	`tanda` in a comment to make it unique, padded with `isi` bytes of comment."""
	kepala = b"%PDF-1.4\n%" + tanda.encode() + b"\n" + (b"%" + b"0" * isi + b"\n" if isi else b"")
	objek = (
		b"<< /Type /Catalog /Pages 2 0 R >>",
		b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
		b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
	)
	out, letak = kepala, []
	for i, o in enumerate(objek, 1):
		letak.append(len(out))
		out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
	xref = len(out)
	out += f"xref\n0 {len(objek) + 1}\n0000000000 65535 f \n".encode()
	out += b"".join(f"{n:010d} 00000 n \n".encode() for n in letak)
	out += f"trailer\n<< /Size {len(objek) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
	return out


# DocPerms (role, permlevel) -> the ptypes it holds, in PTYPE order
PTYPE = ("read", "write", "create", "delete", "report", "export", "print")
HAK = {
	("System Manager", 0): (1, 1, 1, 1, 1, 1, 1),
	("Pertamina", 0): (1, 1, 1, 0, 1, 1, 0),
	("Pertamina MOR", 0): (1, 1, 1, 0, 1, 0, 0),
	("Pemilik BPT", 0): (1, 0, 0, 0, 1, 0, 0),
}
FIELD = {
	"alokasi": "Link",
	"mor": "Data",
	"plant_floor": "Link",
	"nomor": "Data",
	"tanggal": "Date",
	"berlaku_dari": "Date",
	"berlaku_sampai": "Date",
	"berkas": "Attach",
	"keterangan": "Small Text",
	"dibatalkan": "Check",
	"alasan_batal": "Small Text",
	"sidik": "Data",
	"diubah_salinan": "Datetime",
}


def _check():
	"""`bench --site bpt.localhost execute bpt.spk._check` (after seed_demo; rolled back): the DocType and its
	DocPerms, the hooks, the scope per role (get_list and has_permission), the `berkas` rules, fixed fields, dates,
	texts, deletes, the cloud's refusals in a faked sumber, and the private-file download decision per role."""
	import inspect

	from bpt import hooks, setup
	from bpt.replikasi import konfig_uji, kunci, skema

	smd, mbd = setup.SITUS[0], setup.SITUS[1]
	pertamina, mor3, operator = setup.PERTAMINA_USER, setup.MOR_USER, setup.OPERATOR
	pemilik_smd, pemilik_mbd = smd["pemilik"], mbd["pemilik"]
	for u in (pertamina, mor3, operator, pemilik_smd, pemilik_mbd):
		assert frappe.db.exists("User", {"name": u, "enabled": 1}), f"no {u}: run bpt.setup.seed_demo first"
	al_smd = frappe.db.get_value(alokasi.DT, {"plant_floor": smd["pf"]}, "name")
	al_mbd = frappe.db.get_value(alokasi.DT, {"plant_floor": mbd["pf"]}, "name")
	assert al_smd and al_mbd, "no Alokasi Tabung row for SMD or MBD: run bpt.setup.seed_demo first"

	# the DocType, its DocPerms, the hooks
	meta = frappe.get_meta(DT)
	assert not meta.is_submittable and meta.autoname == "SPK-.YYYY.-.#####", meta.autoname
	assert meta.title_field == "nomor" and meta.track_changes and meta.sort_field == "tanggal", "SPK meta"
	jenis = {f.fieldname: f.fieldtype for f in meta.fields}
	assert jenis == FIELD, f"SPK fields: {jenis} (run migrate)"
	assert all(meta.get_field(f).read_only for f in ("mor", "plant_floor", "sidik", "diubah_salinan"))
	assert DT not in skema.REPLIKA and DT not in skema.ANAK, "SPK is pushed on its own path, never pulled"
	hak = {(p.role, p.permlevel): tuple(int(p.get(k) or 0) for k in PTYPE) for p in meta.permissions}
	assert hak == HAK, f"SPK DocPerms: {hak}"
	assert "bpt.spk.kondisi" in hooks.permission_query_conditions.get(DT), "permission_query_conditions"
	assert "bpt.spk.boleh" in hooks.has_permission.get(DT), "has_permission"
	assert "bpt.spk.kondisi_berkas" in frappe.get_hooks("permission_query_conditions").get("File", []), (
		"the cached hooks lack spk.kondisi_berkas on File: restart bench start, then clear-cache"
	)
	assert "jaga_url" in inspect.getsource(kunci.BerkasKunci.before_insert), "BerkasKunci.before_insert"
	assert "jaga_url" in inspect.getsource(kunci.BerkasKunci.validate), "BerkasKunci.validate"
	aktif = frappe.get_hooks("doc_events")
	assert "bpt.spk.ikut_alokasi" in aktif.get(alokasi.DT, {}).get("on_update", []), (
		"the cached hooks lack spk.ikut_alokasi on Alokasi Tabung: restart bench start, then clear-cache"
	)
	assert all("bpt.spk.cek_tulis" in aktif.get(DT, {}).get(e, []) for e in ("validate", "on_update", "on_trash")), (
		"the cached hooks lack spk.cek_tulis: restart bench start, then clear-cache"
	)
	assert all(
		"bpt.spk.jaga_berkas" in aktif.get("File", {}).get(e, [])
		for e in ("before_insert", "before_validate", "validate", "on_update")
	), "the cached hooks lack spk.jaga_berkas on File: restart bench start, then clear-cache"
	assert "spk.jaga_berkas" in inspect.getsource(kunci.BerkasKunci.on_trash), "BerkasKunci.on_trash"

	# periksa_pdf and teks_sah alone
	assert len(periksa_pdf(b"%PDF-" + b"0" * (BERKAS_MAKS - 5))) == 64
	for salah in (b"", b"%PDF", b"PDF-1.4", b"%PDF-" + b"0" * (BERKAS_MAKS - 4), "%PDF-1.4"):
		try:
			periksa_pdf(salah)
		except ValueError:
			pass
		else:
			raise AssertionError(f"periksa_pdf took {salah[:12]!r}… ({len(salah)} bytes)")
	assert teks_sah("", 5) and teks_sah("a\nb\tc", 5) and not teks_sah("a\nb", 5, satu_baris=True)
	assert not teks_sah("<b>", 9) and not teks_sah("a>b", 9) and not teks_sah("x" * 6, 5) and not teks_sah(None, 5)
	assert not teks_sah("a\x00", 5) and not teks_sah("a\x85", 5)

	def pdf(user, isi=None, privat=1, nama="spk-cek.pdf"):
		frappe.set_user(user)
		isi = pdf_contoh(frappe.generate_hash()) if isi is None else isi
		f = frappe.get_doc({"doctype": "File", "file_name": nama, "content": isi, "is_private": privat})
		f.flags.skip_file_size_check = True
		return f.insert(ignore_permissions=True)

	def spk_baru(user, al, berkas, **lain):
		frappe.set_user(user)
		return frappe.get_doc(
			{
				"doctype": DT,
				"alokasi": al,
				"nomor": "CEK/SPK/001",
				"tanggal": "2026-11-01",
				"berlaku_dari": "2026-11-01",
				"berlaku_sampai": "2027-10-31",
				"berkas": berkas,
				**lain,
			}
		).insert()

	def ubah(user, nama, **nilai):
		frappe.set_user("Administrator")
		d = frappe.get_doc(DT, nama)
		d.update(nilai)
		frappe.set_user(user)
		d.save()

	def ditolak(langkah, galat=(frappe.ValidationError, frappe.PermissionError)) -> bool:
		frappe.db.savepoint("cek_spk")
		try:
			langkah()
		except galat:
			frappe.clear_messages()
			return True
		else:
			return False
		finally:
			frappe.db.rollback(save_point="cek_spk")
			frappe.set_user("Administrator")

	def lolos(langkah):
		frappe.db.savepoint("cek_spk")
		try:
			return langkah()
		finally:
			frappe.db.rollback(save_point="cek_spk")
			frappe.set_user("Administrator")

	try:
		frappe.set_user("Administrator")
		a = pdf("Administrator")
		s_smd = spk_baru("Administrator", al_smd, a.file_url)
		s_mbd = spk_baru("Administrator", al_mbd, pdf("Administrator").file_url, nomor="CEK/SPK/002")
		assert (s_smd.mor, s_smd.plant_floor) == (f"MOR {smd['mor']}", smd["pf"]), (s_smd.mor, s_smd.plant_floor)
		assert (s_mbd.mor, s_mbd.plant_floor) == (f"MOR {mbd['mor']}", mbd["pf"]), (s_mbd.mor, s_mbd.plant_floor)
		assert s_smd.sidik == hashlib.sha256(a.get_content()).hexdigest(), "sidik is not the PDF's SHA-256"
		assert re.fullmatch(r"SPK-\d{4}-\d{5,}", s_smd.name), s_smd.name
		terpasang = frappe.db.get_value("File", a.name, ["attached_to_doctype", "attached_to_name"])
		assert tuple(terpasang) == (DT, s_smd.name), f"the PDF is not attached to its SPK: {terpasang}"

		# Pertamina creates through its own permissions; the client's mor is never trusted
		def buat_pertamina():
			d = spk_baru(pertamina, al_mbd, pdf(pertamina).file_url, mor="MOR 3")
			assert d.mor == f"MOR {mbd['mor']}", "the client's mor was stored"

		lolos(buat_pertamina)

		# scope per role: get_list and has_permission
		dua = [s_smd.name, s_mbd.name]

		def lihat(user):
			frappe.set_user(user)
			try:
				return set(frappe.get_list(DT, filters={"name": ("in", dua)}, pluck="name"))
			finally:
				frappe.set_user("Administrator")

		harap = {
			pertamina: {s_smd.name, s_mbd.name},
			mor3: {s_smd.name},
			pemilik_smd: {s_smd.name},
			pemilik_mbd: {s_mbd.name},
		}
		for user, nama in harap.items():
			assert lihat(user) == nama, f"{user} lists {lihat(user)}, not {nama}"
		assert ditolak(lambda: lihat(operator), frappe.PermissionError), "an operator listed SPKs"
		matriks = (
			# user, SPK, ptype, allowed
			(pertamina, s_smd.name, "write", True),
			(pertamina, s_mbd.name, "write", True),
			(mor3, s_smd.name, "write", True),
			(mor3, s_mbd.name, "read", False),
			(mor3, s_mbd.name, "write", False),
			(pemilik_smd, s_smd.name, "read", True),
			(pemilik_smd, s_smd.name, "write", False),
			(pemilik_smd, s_mbd.name, "read", False),
			(pemilik_mbd, s_mbd.name, "read", True),
			(pemilik_mbd, s_smd.name, "read", False),
			(operator, s_smd.name, "read", False),
			("Guest", s_smd.name, "read", False),
		)
		for user, nama, ptype, harus in matriks:
			bisa = peran.boleh(DT, ptype, doc=nama, user=user)
			frappe.clear_messages()
			assert bool(bisa) == harus, f"{user} {ptype} {nama}: {bisa}"
		assert kondisi("Guest") == "1=0" and kondisi(operator) == "1=0" and kondisi(pertamina) == ""

		# a MOR user creates and writes for its own MOR only, an owner never writes
		assert not ditolak(lambda: spk_baru(mor3, al_smd, pdf(mor3).file_url)), "mor3 could not create for MOR 3"
		assert ditolak(lambda: spk_baru(mor3, al_mbd, pdf(mor3).file_url)), "mor3 created for MOR 1"
		assert ditolak(lambda: spk_baru(mor3, al_mbd, pdf(mor3).file_url, mor="MOR 3")), "mor3 forged mor"
		assert not ditolak(lambda: ubah(mor3, s_smd.name, keterangan="Cek")), "mor3 could not edit a MOR 3 SPK"
		assert ditolak(lambda: ubah(mor3, s_mbd.name, keterangan="Cek")), "mor3 edited a MOR 1 SPK"
		assert ditolak(lambda: ubah(mor3, s_mbd.name, keterangan="Cek", mor="MOR 3")), "mor3 forged mor on save"
		assert ditolak(lambda: ubah(pemilik_smd, s_smd.name, keterangan="Cek")), "an owner edited its SPK"
		assert ditolak(lambda: spk_baru(pemilik_smd, al_smd, pdf(pemilik_smd).file_url)), "an owner created an SPK"
		assert ditolak(lambda: spk_baru(operator, al_smd, pdf(operator).file_url)), "an operator created an SPK"
		# Document.insert checks create before set_new_name: an own-MOR SPK's name must not carry another MOR's BPT
		nama_lain = lambda: spk_baru(mor3, al_mbd, pdf(mor3).file_url, name=s_smd.name)  # noqa: E731
		assert ditolak(nama_lain, frappe.PermissionError), "mor3 created a MOR 1 SPK under a MOR 3 SPK's name"

		# berkas
		publik = lambda: spk_baru("Administrator", al_smd, pdf("Administrator", privat=0).file_url)  # noqa: E731
		assert ditolak(publik), "a public file passed"
		assert ditolak(lambda: spk_baru(pertamina, al_smd, pdf(mor3).file_url)), "someone else's file passed"
		assert ditolak(lambda: spk_baru("Administrator", al_smd, a.file_url)), "another SPK's file passed"
		assert ditolak(lambda: spk_baru(pertamina, al_smd, "/private/files/tidak-ada-cek.pdf")), "a missing file"
		assert ditolak(lambda: spk_baru(pertamina, al_smd, "/files/../private/files/x.pdf")), "a crafted url"
		bukan = b"bukan pdf " + frappe.generate_hash().encode()
		assert ditolak(lambda: spk_baru(pertamina, al_smd, pdf(pertamina, bukan, nama="spk.txt").file_url)), "non-PDF"
		besar = pdf_contoh(frappe.generate_hash(), isi=BERKAS_MAKS)
		assert ditolak(lambda: spk_baru(pertamina, al_smd, pdf(pertamina, besar).file_url)), "a PDF over the cap"

		def kembar():
			"""two rows on one file (Frappe dedupes the same content): the SPK is refused"""
			isi = pdf_contoh(frappe.generate_hash())
			satu, dua = pdf(pertamina, isi), pdf(pertamina, isi)
			assert satu.file_url == dua.file_url, "Frappe did not dedupe"
			spk_baru(pertamina, al_smd, satu.file_url)

		assert ditolak(kembar), "an SPK on a file another row shares"

		# leak hunt 2026-11-15: a File row is a download key (owner == user). A bare file_url (upload_file without a
		# file part) on another BPT's SPK PDF, or a crafted path to it, gave the caller a row it owns on that PDF
		b_url = s_mbd.berkas
		nama_b = b_url.rsplit("/", 1)[1]

		def kunci_url(user, url, isi=None, privat=1):
			frappe.set_user(user)
			d = {"doctype": "File", "file_url": url, "is_private": privat}
			if isi is not None:
				d.update(content=isi, file_name="x.pdf")
			f = frappe.get_doc(d)
			f.flags.skip_file_size_check = True
			return f.insert(ignore_permissions=True)

		for user, url, isi in (
			(mor3, b_url, None),
			(pemilik_smd, b_url, None),
			(pemilik_smd, b_url, pdf(pemilik_smd).get_content()),  # own content, the victim's URL
			(pemilik_smd, f"/files/../../private/files/{nama_b}", None),
			(pemilik_smd, f"/private/files/./{nama_b}", None),
			(pemilik_smd, f"/private/files/{nama_b.replace('.', '%2E', 1)}", None),
			(pemilik_mbd, b_url, None),  # may download it, but no second row on an SPK's PDF
			("Administrator", b_url, None),  # a System Manager neither (spk.jaga_berkas)
		):
			assert ditolak(lambda u=user, x=url, c=isi: kunci_url(u, x, c), frappe.PermissionError), (user, url)
		with open(frappe.get_doc("File", {"file_url": b_url}).get_full_path(), "rb") as h:
			isi_b = h.read()
		# the same content uploaded again (Frappe hands it the SPK's file_url): refused, System Manager too
		assert ditolak(lambda: pdf("Administrator", isi_b), frappe.PermissionError), "a new row on an SPK's content"
		sendiri = pdf(mor3)
		assert lolos(lambda: kunci_url(mor3, sendiri.file_url).file_url) == sendiri.file_url, "own file by URL"

		def pindah_url():
			f = pdf(pemilik_smd)
			f.file_url = b_url
			f.save(ignore_permissions=True)

		assert ditolak(pindah_url, frappe.PermissionError), "a row moved onto another BPT's SPK PDF"

		def publik_bersama():
			isi = pdf_contoh(frappe.generate_hash())
			pdf(mor3, isi)
			f = pdf(mor3, isi)
			f.is_private = 0
			f.save(ignore_permissions=True)

		assert ditolak(publik_bersama, frappe.PermissionError), "a shared private file made public"

		# re-hunt 2026-11-15: a subfolder URL naming another's private file, with is_private 1 -> 0, moved it to public
		def pindah_publik():
			f = pdf(pemilik_smd)
			f.file_url, f.is_private = f"/files/x/{nama_b}", 0
			f.save(ignore_permissions=True)

		assert ditolak(pindah_publik, frappe.PermissionError), "a subfolder URL plus is_private 1 -> 0 passed"
		assert os.path.exists(frappe.get_doc("File", {"file_url": b_url}).get_full_path()), "the SPK's PDF moved"

		def tempel_lain():  # mor3 hangs its own PDF on MOR 1's SPK, past upload_file's write check
			frappe.set_user(mor3)
			f = frappe.get_doc({"doctype": "File", "file_name": "tempel.pdf", "content": pdf_contoh(frappe.generate_hash()),
				"is_private": 1, "attached_to_doctype": DT, "attached_to_name": s_mbd.name})
			f.flags.skip_file_size_check = True
			f.insert(ignore_permissions=True)

		assert ditolak(tempel_lain, frappe.PermissionError), "a File attached to another MOR's SPK"

		# fixed after insert (System Manager too); the replication may set them
		assert ditolak(lambda: ubah("Administrator", s_smd.name, alokasi=al_mbd)), "alokasi changed"
		assert ditolak(lambda: ubah("Administrator", s_smd.name, berkas=pdf("Administrator").file_url)), "berkas changed"

		def ganti_replikasi():
			b = pdf("Administrator")
			frappe.flags.bpt_replikasi = True
			try:
				ubah("Administrator", s_smd.name, berkas=b.file_url)
			finally:
				frappe.flags.bpt_replikasi = False
			assert frappe.db.get_value(DT, s_smd.name, "sidik") == hashlib.sha256(b.get_content()).hexdigest()

		lolos(ganti_replikasi)
		assert ditolak(lambda: spk_baru(pertamina, "Tidak Ada BPT Cek", pdf(pertamina).file_url)), "no Alokasi row"

		# dates and texts
		buat = lambda **x: spk_baru(pertamina, al_smd, pdf(pertamina).file_url, **x)  # noqa: E731
		assert ditolak(lambda: buat(berlaku_dari="2026-12-01", berlaku_sampai="2026-11-30")), "dates reversed"
		assert not ditolak(lambda: buat(berlaku_dari="2026-12-01", berlaku_sampai="2026-12-01")), "a one-day SPK"
		for nilai in ("<b>x</b>", "A\nB", "x" * (NOMOR_MAKS + 1), "   "):
			assert ditolak(lambda: buat(nomor=nilai)), f"nomor {nilai[:12]!r} passed"
		assert ditolak(lambda: buat(keterangan="x" * (TEKS_MAKS + 1))), "keterangan over the cap"
		assert ditolak(lambda: buat(keterangan="a > b")), "keterangan with >"
		assert not ditolak(lambda: buat(keterangan="baris satu\nbaris dua")), "a two-line keterangan"
		assert ditolak(lambda: buat(dibatalkan=1)), "dibatalkan without alasan"
		assert ditolak(lambda: buat(dibatalkan=1, alasan_batal="<i>")), "alasan with <"
		assert not ditolak(lambda: buat(dibatalkan=1, alasan_batal="Salah nomor")), "a cancelled SPK"

		# deletes: only a System Manager in tunggal; nobody outside it; the saved PDF stays while its SPK exists
		hapus = lambda user: (frappe.set_user(user), frappe.delete_doc(DT, s_smd.name))  # noqa: E731
		assert ditolak(lambda: hapus(pertamina)), "Pertamina deleted an SPK"

		def hapus_baru():
			"""a throwaway SPK: a delete removes its PDF from disk, which no rollback brings back"""
			d = spk_baru("Administrator", al_smd, pdf("Administrator").file_url)
			frappe.delete_doc(DT, d.name)
			assert not frappe.db.exists("File", {"attached_to_doctype": DT, "attached_to_name": d.name})

		assert not ditolak(hapus_baru), "a System Manager could not delete in tunggal"
		for m in ("salinan", "sumber", "Salinan"):
			with konfig_uji(bpt_mode=m):
				assert ditolak(lambda: hapus("Administrator")), f"an SPK was deleted in mode {m!r}"
		jalur = a.get_full_path()
		assert ditolak(lambda: frappe.delete_doc("File", a.name, ignore_permissions=True)), "its PDF was deleted"
		assert os.path.exists(jalur), "the refused delete removed the PDF from disk"

		def privat_lepas():
			f = frappe.get_doc("File", a.name)
			f.is_private = 0
			f.save(ignore_permissions=True)

		assert ditolak(privat_lepas), "its PDF was made public"

		# the cloud with no copy connected (on-prem pending, Abel 2026-11-24): `spk_ubah` uploads and cancels, the scope
		# stays the MOR's, an owner never writes, nothing deletes an SPK or its PDF
		from bpt import akses

		def teks(langkah, harus):
			frappe.db.savepoint("cek_spk")
			try:
				langkah()
			except (frappe.ValidationError, frappe.PermissionError) as e:
				frappe.clear_messages()
				return harus in str(e)
			else:
				return False
			finally:
				frappe.db.rollback(save_point="cek_spk")
				frappe.set_user("Administrator")

		def form_buka(user):  # what surat_perintah_kerja.js reads: the form opens for editing on the cloud
			frappe.set_user(user)
			try:
				b = frappe._dict(workspace_sidebar_item={}, docs=[])
				peran.boot(b)
				return "spk_ubah" in b.bpt_fitur
			finally:
				frappe.set_user("Administrator")

		akses._tulis(akses.BAWAAN)
		with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
			assert form_buka(pertamina) and form_buka(mor3), "the SPK form is locked for who may upload on the cloud"
			assert not form_buka(pemilik_smd), "the SPK form opens for an owner on the cloud"
			assert not ditolak(lambda: spk_baru(pertamina, al_mbd, pdf(pertamina).file_url)), "Pertamina upload, cloud"
			assert not ditolak(lambda: spk_baru(mor3, al_smd, pdf(mor3).file_url)), "mor3 upload for MOR 3, cloud"
			assert ditolak(lambda: spk_baru(mor3, al_mbd, pdf(mor3).file_url)), "mor3 uploaded for MOR 1 on the cloud"
			assert ditolak(lambda: spk_baru(pemilik_smd, al_smd, pdf(pemilik_smd).file_url)), "an owner uploaded, cloud"
			assert not ditolak(lambda: ubah(pertamina, s_smd.name, dibatalkan=1, alasan_batal="Salah nomor")), "cancel"
			assert ditolak(lambda: hapus(pertamina)), "Pertamina deleted an SPK on the cloud"
			assert teks(lambda: hapus("Administrator"), TOLAK_HAPUS), "a System Manager deleted an SPK on the cloud"
			assert ditolak(lambda: frappe.delete_doc("File", a.name, ignore_permissions=True)), "its PDF was deleted"
			assert os.path.exists(jalur), "the refused delete removed the PDF from disk"
			assert ditolak(tempel_lain, frappe.PermissionError), "a File attached to another MOR's SPK on the cloud"
			# its switch off: Pertamina is refused with the old text
			akses._tulis({**akses.BAWAAN, peran.PERTAMINA: akses.BAWAAN[peran.PERTAMINA] - {"spk_ubah"}})
			assert teks(
				lambda: ubah(pertamina, s_smd.name, keterangan="Cek"), TOLAK_CLOUD
			), "Pertamina edited an SPK on the cloud with spk_ubah off"
			akses._tulis(akses.BAWAAN)
		# a copy connected: every refusal of before, Pertamina's upload with TOLAK_CLOUD
		klien = {"bpt_replikasi_klien": {"cek-klien@contoh.invalid": {}}}
		with konfig_uji(bpt_mode="sumber", **klien):
			assert not form_buka(pertamina) and not form_buka("Administrator"), "the SPK form opens with a copy connected"
			assert teks(lambda: spk_baru(pertamina, al_mbd, pdf(pertamina).file_url), TOLAK_CLOUD), "upload, copy on"
			assert teks(lambda: ubah(pertamina, s_smd.name, keterangan="Cek"), TOLAK_CLOUD), "edit, copy on"

		# the cloud with a copy connected: nothing but the push writes an SPK or its files
		with konfig_uji(bpt_mode="sumber", **klien):
			assert ditolak(lambda: spk_baru("Administrator", al_smd, pdf("Administrator").file_url)), "insert on cloud"
			assert ditolak(lambda: ubah("Administrator", s_smd.name, keterangan="Cek")), "edit on cloud"

			def tempel():
				frappe.get_doc(
					{
						"doctype": "File",
						"file_name": "lain.pdf",
						"content": pdf_contoh(frappe.generate_hash()),
						"is_private": 1,
						"attached_to_doctype": DT,
						"attached_to_name": s_smd.name,
					}
				).insert(ignore_permissions=True)

			assert ditolak(tempel), "a File attached to an SPK on the cloud"
			assert ditolak(lambda: frappe.delete_doc("File", a.name, ignore_permissions=True)), "File delete on cloud"
			assert os.path.exists(jalur), "the refused delete removed the PDF from disk"

			def dorong():
				frappe.flags.bpt_replikasi = True
				try:
					ubah("Administrator", s_smd.name, keterangan="Dari salinan")
					spk_baru("Administrator", al_mbd, pdf("Administrator").file_url, nomor="CEK/SPK/003")
				finally:
					frappe.flags.bpt_replikasi = False

			lolos(dorong)

		# the download fence: Frappe serves a private file to whoever may read the SPK it hangs on
		b = frappe.db.get_value("File", {"attached_to_doctype": DT, "attached_to_name": s_mbd.name}, "name")
		assert b, "the MBD SPK's PDF is not attached"
		unduh = {
			pertamina: (True, True),
			mor3: (True, False),
			pemilik_smd: (True, False),
			pemilik_mbd: (False, True),
			operator: (False, False),
			"Guest": (False, False),
		}
		for user, harus in unduh.items():
			frappe.set_user(user)
			bisa = tuple(bool(frappe.get_doc("File", n).is_downloadable()) for n in (a.name, b))
			frappe.clear_messages()
			assert bisa == harus, f"{user} downloads (SMD, MBD) {bisa}, not {harus}"

		# the File list: an SPK's File only for who may read that SPK (Frappe's own condition lets every row attached
		# to a readable DocType through)
		def berkas_terlihat(user):
			frappe.set_user(user)
			try:
				return set(
					frappe.get_list("File", filters={"attached_to_doctype": DT, "file_url": ("in", url_dua)}, pluck="file_url")
				)
			except frappe.PermissionError:
				frappe.clear_messages()
				return set()
			finally:
				frappe.set_user("Administrator")

		url_dua = [s_smd.berkas, s_mbd.berkas]
		for user, harus in {
			pertamina: set(url_dua),
			mor3: {s_smd.berkas},
			pemilik_smd: {s_smd.berkas},
			pemilik_mbd: {s_mbd.berkas},
			operator: set(),
		}.items():
			assert berkas_terlihat(user) == harus, f"{user} lists the SPK Files {berkas_terlihat(user)}, not {harus}"
		assert kondisi_berkas(pertamina) == "" and "1=0" in kondisi_berkas(operator)

		# get_open_count on Alokasi Tabung: no SPK count for a role that may not read SPKs, even when asked for
		for user, harus in ((operator, []), (pemilik_smd, [DT])):
			frappe.set_user(user)
			try:
				assert peran._hitung_boleh(alokasi.DT, None) == harus, (user, peran._hitung_boleh(alokasi.DT, None))
				assert peran._hitung_boleh(alokasi.DT, f'["{DT}", "Tidak Ada", 5]') == harus, user
				assert peran._hitung_boleh(alokasi.DT, "bukan json") == [], user
			finally:
				frappe.set_user("Administrator")

		# an SPK's plant_floor and mor follow its Alokasi row: sinkron (db.set_value skips doc_events) and ikut_alokasi
		def ikut():
			sebelum = frappe.db.get_value(DT, s_smd.name, "modified")
			frappe.db.set_value(
				"Surat Perintah Kerja", s_smd.name, {"mor": "MOR 8", "plant_floor": None}, update_modified=False
			)
			alokasi.sinkron()
			sesudah = frappe.db.get_value(DT, s_smd.name, ["mor", "plant_floor", "modified"], as_dict=True)
			assert (sesudah.mor, sesudah.plant_floor) == (f"MOR {smd['mor']}", smd["pf"]), sesudah
			assert sesudah.modified > sebelum, "modified not bumped: the push would never send it"
			frappe.db.set_value("Alokasi Tabung", al_smd, {"mor": "MOR 8", "plant_floor": mbd["pf"]}, update_modified=False)
			ikut_alokasi()
			assert tuple(frappe.db.get_value(DT, s_smd.name, ["mor", "plant_floor"])) == ("MOR 8", mbd["pf"])

		lolos(ikut)

		# dates: a missing one is a missing field, never compared with today
		buat = lambda **x: spk_baru(pertamina, al_smd, pdf(pertamina).file_url, **x)  # noqa: E731
		assert ditolak(lambda: buat(berlaku_dari="2026-12-01", berlaku_sampai=None), frappe.MandatoryError), "no date"
	finally:
		frappe.flags.bpt_replikasi = False
		frappe.set_user("Administrator")
		frappe.db.rollback()
	return "spk ok"
