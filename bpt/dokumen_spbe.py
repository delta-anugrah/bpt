"""SPA/LO issued in the cloud (page "Dokumen SPA/LO", Abel 2026-12-15; plan 2026-12-15-spa-lo-dari-cloud).

Pertamina, a MOR user or an SPBE's owner lists the Dokumen SPBE rows the SPBE gate checks a truck against. The SPBE's MOR,
its Admin SPBE and a System Manager create, edit and cancel them (Abel 2026-12-16); so does Pertamina at every SPBE once
Setelan Akses switches it on (off by default, Abel 2026-12-31). These are Desk methods for a person; the PC's own door is `bpt.spbe.kirim` (kept apart: that is a
device contract). A write here is judged twice: the feature switch (`akses.wajib`, Setelan Akses) and the SPBE's scope
(`peran.lingkup_spbe`), on the STORED row for a cancel (the `peran.tersimpan` lesson: never on what the client sends).
Creating and cancelling are refused on the read-only copy (mode salinan); the rows are replicated like any other
(a document save, so the change log follows). A number clash across SPBEs is refused here and only flagged, never
refused, when it comes from a gate (`spbe.tandai_bentrok`, decision 6)."""

import base64
import contextlib
import csv
import io
import json
import random
import re
import uuid
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import frappe
from frappe.utils import add_days, get_datetime, getdate, now_datetime

from bpt import akses, peran, replikasi, retest
from bpt import spbe as spbe_mod
from bpt.replikasi import akun

DT = "Dokumen SPBE"
HALAMAN = 100
# the list's sort choices (Abel 2026-12-22), newest first by default; the page sends one of these keys
URUT = {
	"baru": "creation desc, name desc", "lama": "creation asc, name asc",
	"az": "number asc, name asc", "za": "number desc, name desc",
}
CARI_MAKS = 500  # rows a search matches before the page (newest first)
JENIS = ("SPA", "LO")
STATUS = ("OPEN", "IN_USE", "CONSUMED", "CANCELLED")
SIMULASI = "Simulasi mySAP"  # a cloud-made origin: the gate gets it as CLOUD (spbe._item)
IMPOR = "Import Excel"  # a cloud-made origin too (Abel 2026-12-22); an incomplete row is a draft (`belum_lengkap`)
SUMBER = ("Cloud", "Manual gate", SIMULASI, IMPOR)
BUATAN_CLOUD = ("Cloud", SIMULASI, IMPOR)  # what `batal` may cancel
# the SPBEs Simulasi mySAP may fill: a simulated SPA/LO is a real pass at the gate, so test SPBEs only; empty it before
# go-live and remove the feature once mySAP is connected (Abel 2026-12-21)
SIMULASI_SPBE = ("UJBS",)
SIMULASI_MAKS = 10  # per type, per press
SIMULASI_PER_JAM = 30  # presses per user per hour
PRODUK = ("LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG")
HIDUP = {"deleted_at": ("is", "not set")}
KOLOM = (
	"name", "type", "number", "spbe", "company_name", "plate", "product", "qty", "uom", "status", "sumber", "dibuat_oleh",
	"alasan", "cek_cloud", "bentrok_dengan", "valid_from", "valid_to", "alasan_batal", "diubah_di_gate", "belum_lengkap",
)  # label fields only: never `company_id` or `vehicle_id`
TOLAK = "Tidak diizinkan."
ALASAN_EDIT_MIN = 2  # the same rule runs on the gate (Task 8)
RIWAYAT_MAKS = 100
TAHUN = (2001, 2099)  # a validity date's years (`_waktu`)

# Excel import (Abel 2026-12-22): every row of a mySAP export is taken; a row the gate could not use yet (it skips a
# pulled document without company, product or validity, spbe-gate `inbox_dokumen.py`) is stored as a draft for the
# admin to complete with Lengkapi (`ubah`), never refused. A row missing only the vehicle or the quantity is complete.
IMPOR_BYTE = 2 * 1024 * 1024  # the file
IMPOR_ZIP = 30 * 1024 * 1024  # an xlsx unpacked (a zip bomb stops here, before openpyxl)
IMPOR_BARIS = 1000  # data rows
IMPOR_KOLOM = 60
IMPOR_SEL = 200  # characters kept of one cell in the stored raw row
IMPOR_PER_JAM = 60  # previews and imports together, per user
# field -> header synonyms (Indonesian, English, mySAP-ish), compared after `_kepala` folds them. shortcut: guessed
# without a real mySAP export; add the real headers here once a sample arrives
KOLOM_IMPOR = {
	"number": (
		"nomor", "no", "no dokumen", "nomor dokumen", "no dok", "document number", "document no", "number", "do", "no do",
		"nomor do", "do number", "spa", "no spa", "nomor spa", "lo", "no lo", "nomor lo", "no spa lo", "nomor spa lo",
		"sales document", "delivery", "delivery number", "outbound delivery",
	),
	"type": ("jenis", "tipe", "type", "jenis dokumen", "tipe dokumen", "document type", "doc type"),
	"company": (
		"perusahaan", "nama perusahaan", "agen", "nama agen", "kode agen", "sold to", "sold to party", "ship to",
		"ship to party", "customer", "customer name", "transportir", "nama transportir", "company", "pt",
	),
	"plate": (
		"plat", "plat nomor", "nopol", "no pol", "no polisi", "nomor polisi", "kendaraan", "vehicle", "plate",
		"license plate", "truck", "truk", "no kendaraan",
	),
	"product": ("produk", "material", "material description", "deskripsi material", "product", "nama produk"),
	"qty": ("qty", "jumlah", "kuantitas", "quantity", "order quantity", "volume", "delivery quantity"),
	"valid_from": (
		"berlaku dari", "berlaku mulai", "mulai berlaku", "tanggal", "tgl", "tanggal dokumen", "valid from",
		"document date", "date", "delivery date",
	),
	"valid_to": (
		"berlaku sampai", "sampai", "berlaku hingga", "kadaluarsa", "kedaluwarsa", "expired", "expiry", "valid to",
		"valid until", "tanggal kadaluarsa",
	),
}
LABEL_IMPOR = {
	"number": "Nomor", "type": "Jenis", "company": "Perusahaan", "plate": "Plat", "product": "Produk", "qty": "Jumlah",
	"valid_from": "Berlaku mulai", "valid_to": "Berlaku sampai",
}
FORMAT_TANGGAL = (
	"%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y",
	"%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d-%m-%Y",
	"%Y/%m/%d", "%Y%m%d",
)


class SudahAda(frappe.ValidationError):
	"""A number already live somewhere (`_simpan_baru`)."""


def kurang(doc) -> list:
	"""What a stored row lacks before the gate can use it, as the labels the page shows (the controller marks
	`belum_lengkap` from it)."""
	hasil = []
	if doc.get("type") not in JENIS:
		hasil.append("Jenis")
	if not doc.get("company_id"):
		hasil.append("Perusahaan")
	if not doc.get("product"):
		hasil.append("Produk")
	if not doc.get("valid_from") or not doc.get("valid_to"):
		hasil.append("Masa berlaku")
	return hasil


def _jaga_mode() -> None:
	if replikasi.mode() not in ("tunggal", "sumber"):
		frappe.throw("Dokumen SPA/LO hanya bisa diubah di BPT Auto.", frappe.PermissionError)


def _spbe_boleh(kode) -> bool:
	"""Is gate row `kode` inside the session user's scope (`peran.lingkup_spbe`)? Missing and foreign alike: no."""
	if not isinstance(kode, str) or not kode or not frappe.db.exists("SPBE", kode):
		return False
	lingkup = peran.lingkup_spbe(frappe.session.user)
	if lingkup is None:
		return True
	if isinstance(lingkup, list):
		return kode in lingkup
	return bool(lingkup) and frappe.db.get_value("SPBE", kode, "mor") == lingkup


def _pusat_tulis(user: str, fitur: str) -> bool:
	"""Pertamina or Admin Pertamina with its OWN switch on: every SPBE (Abel 2026-12-31)."""
	return akses.boleh_peran(fitur, akses._peran_user(user) & {peran.PERTAMINA, akun.ADMIN})


def _boleh_tulis(kode, admin: bool = True, fitur: str = "dokumen_spbe_ubah") -> bool:
	"""A MOR user writes at its own MOR's SPBEs. One holding Pertamina too (a hand-made mix) reads every SPBE through
	`lingkup_spbe`, but writes outside its MOR only when Pertamina's own switch for `fitur` is on (leak hunt
	2026-12-16). An Admin SPBE writes at its own gate rows only (`peran.gerbang_admin`, Abel 2026-12-22). `admin=False`
	(Simulasi mySAP) leaves Pertamina and the Admin SPBE out."""
	user = frappe.session.user
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or "System Manager" in roles:
		return _spbe_boleh(kode)
	if not _spbe_boleh(kode):
		return False
	mor = (frappe.db.get_value("User", user, "bpt_mor") or "") if peran.PERTAMINA_MOR in roles else ""
	if mor in {f"MOR {n}" for n in peran.MOR} and frappe.db.get_value("SPBE", kode, "mor") == mor:
		return True
	return admin and (_pusat_tulis(user, fitur) or kode in peran.gerbang_admin(user))


# a spreadsheet reads a cell starting with these as a formula: Desk's list export would hand a Pertamina user a file
# that runs an imported "=HYPERLINK(...)" (leak hunt 2026-12-22)
RUMUS = ("=", "+", "-", "@", "\t", "\r")


def _mor(spbe: str) -> str:
	return frappe.db.get_value("SPBE", spbe, "mor") or ""


def _terlihat(spbe: str, rows: list) -> list:
	"""The master rows (with `spbe`, `dibagi_mor`) a document at `spbe` may name: every row of the MOR for its MOR
	writer and a Pertamina that may write here, else only those the gate's own PC may read (`master_spbe._boleh_baca`): an Admin SPBE never names another
	gate's unshared company or truck (leak hunt 2026-12-22)."""
	from bpt import master_spbe

	mor = _mor(spbe)
	user = frappe.session.user
	if master_spbe.penulis_mor(mor) or any(_pusat_tulis(user, f) for f in ("dokumen_spbe_ubah", "dokumen_spbe_edit")):
		return rows
	jaga = frappe._dict(spbe=spbe)
	return [x for x in rows if master_spbe._boleh_baca(x.get("spbe"), jaga, mor, x.get("dibagi_mor"))]


def _wajib_spbe(kode, tulis: bool = False, admin: bool = True, fitur: str = "dokumen_spbe_ubah") -> None:
	if not (_boleh_tulis(kode, admin, fitur) if tulis else _spbe_boleh(kode)):
		frappe.throw(TOLAK, frappe.PermissionError)  # one answer for missing and foreign: no oracle


def _teks(nama: str, x, lo: int, hi: int) -> str:
	if not isinstance(x, str) or not (lo <= len(x.strip()) <= hi):
		frappe.throw(f"{nama} harus {lo}-{hi} karakter.")
	if "<" in x or ">" in x:
		frappe.throw(f"{nama} tidak boleh memuat tanda < atau >.")
	hasil = " ".join(x.split())  # line breaks and tabs become one space
	# what is left (a NUL, another control character, a lone surrogate) the gate would refuse: never stored
	if retest._KONTROL.search(hasil) or not retest._utf8(hasil):
		frappe.throw(f"{nama} memuat karakter yang tidak diizinkan.")
	return hasil


def _waktu(x):
	"""A sent date or datetime as a datetime; anything else (missing, malformed, not a string) is a plain refusal.
	`get_datetime` answers "now" for an empty value, so empty is refused first. Years 2001..2099 only: the gate takes
	2000..2200 in UTC, and 2000-01-01 at +07 would fall before it."""
	if not isinstance(x, str) or not x.strip():
		frappe.throw("Tanggal tidak valid.")
	try:
		t = get_datetime(x)
	except Exception:
		frappe.throw("Tanggal tidak valid.")
	if not t or not TAHUN[0] <= t.year <= TAHUN[1]:
		frappe.throw(f"Tanggal harus antara tahun {TAHUN[0]} dan {TAHUN[1]}.")
	return t


def _jumlah(x, type: str) -> float:
	"""A sent quantity: optional (empty is stored as 0, "no quantity given", Abel 2026-12-16), else more than 0, at
	most `spbe.QTY_MAKS` (the gate's numeric(14,3)), at most 3 decimals, whole for an LO (cylinders). A refusal names
	the rule."""
	if x is None or (isinstance(x, str) and not x.strip()):
		return 0.0
	if isinstance(x, bool) or not isinstance(x, (str, int, float)):
		frappe.throw("Jumlah tidak valid.")
	try:
		d = Decimal(str(x).strip())
	except InvalidOperation:
		frappe.throw("Jumlah tidak valid.")
	if not d.is_finite():
		frappe.throw("Jumlah tidak valid.")
	if d < 0:
		frappe.throw("Jumlah tidak boleh negatif.")
	if d > spbe_mod.QTY_MAKS:
		frappe.throw("Jumlah terlalu besar.")
	if d != d.quantize(Decimal("0.001")):
		frappe.throw("Jumlah paling banyak 3 angka di belakang koma.")
	if type == "LO" and d != d.to_integral_value():
		frappe.throw("Jumlah tabung harus bilangan bulat.")
	return float(d)


_label = spbe_mod.label


def alasan_jelas(x) -> bool:
	"""An edit's reason: at least `ALASAN_EDIT_MIN` characters once trimmed, and not one character repeated."""
	if not isinstance(x, str):
		return False
	x = x.strip()
	return len(x) >= ALASAN_EDIT_MIN and len(set(x)) > 1


def _tolak_status(ada) -> None:
	"""Decision 12: a document in use, consumed or cancelled is neither edited nor cancelled. For IN_USE the plate and
	the time come from the open visit (a locking read, like every check that decides a write)."""
	if ada.status == "IN_USE":
		k = frappe.db.sql(
			"select plate, gate_in_at from `tabKunjungan SPBE` where document_id = %s and state = 'IN_SITE' "
			"and deleted_at is null order by gate_in_at desc limit 1 for update",
			ada.name, as_dict=True,
		)
		if not k or not k[0].plate or not k[0].gate_in_at:
			frappe.throw("Dokumen sedang dipakai truk lain dan tidak bisa diubah.")
		plat = k[0].plate
		jam = get_datetime(k[0].gate_in_at).strftime("%H:%M")
		frappe.throw(f"Dokumen ini sedang dipakai truk {plat} di gate sejak {jam}. Tidak bisa dibatalkan atau diedit.")
	if ada.status == "CONSUMED":
		frappe.throw("Dokumen ini sudah selesai dipakai.")
	if ada.status == "CANCELLED":
		frappe.throw("Dokumen ini sudah dibatalkan.")


@frappe.whitelist(methods=["POST"])
def pilihan(spbe: str) -> dict:
	"""The active companies and vehicles of one in-scope SPBE's MOR (masters are the MOR's, Abel 2026-12-16), for the
	Buat dialog's dependent selects."""
	akses.wajib("dokumen_spbe")
	_wajib_spbe(spbe)
	mor = _mor(spbe)
	perusahaan = frappe.get_list(
		"Perusahaan SPBE", filters={"mor": mor, "status": ("!=", "INACTIVE"), **HIDUP}, fields=["name", "nama", "code", "spbe", "dibagi_mor"],
		order_by="nama asc", limit_page_length=0,
	)
	kendaraan = frappe.get_list(
		"Kendaraan SPBE", filters={"mor": mor, "status": ("!=", "BLOCKED"), **HIDUP}, fields=["name", "plate_display", "company_id", "spbe", "dibagi_mor"],
		order_by="plate_display asc", limit_page_length=0,
	)
	bersih = lambda rows, kolom: [{k: x[k] for k in kolom} for x in _terlihat(spbe, rows)]  # noqa: E731
	return {
		"perusahaan": bersih(perusahaan, ("name", "nama", "code")),
		"kendaraan": bersih(kendaraan, ("name", "plate_display", "company_id")),
	}


@frappe.whitelist(methods=["POST"])
def daftar(
	spbe=None, jenis=None, status=None, sumber=None, bentrok=0, dari=None, sampai=None, mulai=0, belum=0, cari=None,
	urut="baru",
) -> dict:
	"""SPA/LO rows (and Excel drafts of any type), 100 a page in `urut` order (`URUT`, newest first by default);
	`cari` matches number, company or plate.
	Scope is `frappe.get_list` (`peran.kondisi_data_spbe`)."""
	akses.wajib("dokumen_spbe")
	baris = _baris(spbe, jenis, status, sumber, bentrok, dari, sampai, mulai, belum, cari, urut, HALAMAN + 1)
	ada_lagi = len(baris) > HALAMAN
	baris = baris[:HALAMAN]
	# whether the page offers Buat and Batalkan (the server refuses them anyway): the switch on and not the read-only copy
	from bpt import hapus

	cloud = replikasi.mode() in ("tunggal", "sumber")
	return {
		"baris": baris, "bisa_hapus": hapus.boleh(), "ada_lagi": ada_lagi, "bisa_ubah": bool(cloud and akses._lolos("dokumen_spbe_ubah")),
		"bisa_edit": bool(cloud and akses._lolos("dokumen_spbe_edit")), "bisa_simulasi": _simulasi_spbe(),
	}


def _baris(
	spbe=None, jenis=None, status=None, sumber=None, bentrok=0, dari=None, sampai=None, mulai=0, belum=0, cari=None,
	urut="baru", batas=HALAMAN, kolom=(),
) -> list:
	"""`daftar`'s filtered rows with their labels, at most `batas` of them; `bpt/laporan_layar.py` reads the same
	selection for its report, with `kolom` more fields."""
	if not isinstance(urut, str) or urut not in URUT:
		frappe.throw("Urutan tidak dikenal.")
	filter_ = [[DT, "deleted_at", "is", "not set"]]
	if str(belum) in ("1", "true", "True"):
		filter_.append([DT, "belum_lengkap", "=", 1])
	if cari not in (None, ""):
		if not isinstance(cari, str) or len(cari) > 100:
			frappe.throw("Pencarian terlalu panjang.")
		kata = " ".join(cari.replace("%", " ").replace("_", " ").split())
		if kata:
			cocok = frappe.get_list(
				DT, filters=[[DT, "deleted_at", "is", "not set"]], pluck="name", limit_page_length=CARI_MAKS,
				or_filters=[[DT, f, "like", f"%{kata}%"] for f in ("number", "company_name", "plate")],
				order_by="creation desc",
			)
			filter_.append([DT, "name", "in", cocok or [""]])
	for field, nilai, sah in (("type", jenis, JENIS), ("status", status, STATUS), ("sumber", sumber, SUMBER)):
		if nilai not in (None, ""):
			if nilai not in sah:
				frappe.throw("Filter tidak dikenal.")
			filter_.append([DT, field, "=", nilai])
	if spbe not in (None, ""):
		if not isinstance(spbe, str):
			frappe.throw("Filter tidak dikenal.")
		filter_.append([DT, "spbe", "=", spbe])
	if str(bentrok) in ("1", "true", "True"):
		filter_.append([DT, "bentrok_dengan", "is", "set"])
	try:  # the created day, whole days: `sampai` through its last second
		if dari not in (None, ""):
			filter_.append([DT, "creation", ">=", str(getdate(dari))])
		if sampai not in (None, ""):
			filter_.append([DT, "creation", "<", str(add_days(getdate(sampai), 1))])
		mulai = max(0, int(mulai or 0))
	except Exception:  # getdate raises a Frappe ValidationError or a ValueError; either is a bad filter, never a 500
		frappe.clear_messages()
		frappe.throw("Tanggal tidak valid.")
	baris = frappe.get_list(
		DT, filters=filter_, fields=[*KOLOM, "company_id", *kolom], order_by=URUT[urut],
		or_filters=[[DT, "type", "in", JENIS], [DT, "belum_lengkap", "=", 1]],  # a draft may not have its type yet
		limit_start=mulai, limit_page_length=batas,
	)
	nama = {s.name: s.nama_spbe for s in frappe.get_list("SPBE", fields=["name", "nama_spbe"], limit_page_length=0)}
	for b in baris:
		b["spbe_nama"] = nama.get(b.spbe, b.spbe)
		b["kurang"] = kurang(b) if b.belum_lengkap else []
		b.pop("company_id")  # labels only leave the server
	return baris


@frappe.whitelist(methods=["POST"])
def buat(spbe, type, number, company_id, product, valid_from, valid_to, qty=None, vehicle_id=None) -> dict:
	"""Issue one SPA or LO at an in-scope SPBE. `uom` follows the type; a number already live anywhere is refused."""
	akses.wajib("dokumen_spbe_ubah")
	_jaga_mode()
	_wajib_spbe(spbe, tulis=True)
	if type not in JENIS:
		frappe.throw("Jenis dokumen harus SPA atau LO.")
	# the wire's limit (contract 4.8 `number` 1..50): a longer cloud number would be dropped by the gate's pull
	number = _teks("Nomor dokumen", number, 1, spbe_mod.NO_DOK[2])
	if product not in PRODUK:
		frappe.throw("Produk tidak dikenal.")
	qty = _jumlah(qty, type)
	dari, sampai = _waktu(valid_from), _waktu(valid_to)
	if not sampai > dari:
		frappe.throw("Berlaku sampai harus setelah berlaku mulai.")
	if type == "SPA":
		if product != "LPG_BULK":
			frappe.throw("SPA hanya untuk produk LPG curah.")
		if not vehicle_id:
			frappe.throw("SPA harus menyebut kendaraan.")
		uom = "KG"
	else:
		if product == "LPG_BULK":
			frappe.throw("LO tidak boleh berisi LPG curah.")
		if qty != int(qty):
			frappe.throw("Jumlah tabung harus bilangan bulat.")
		uom = "CYL"
	pt = frappe.db.get_value(
		"Perusahaan SPBE", {"name": company_id if isinstance(company_id, str) else "", "mor": _mor(spbe), **HIDUP},
		["nama", "code", "spbe", "dibagi_mor"], as_dict=True,
	)
	if not pt or not _terlihat(spbe, [pt]):
		frappe.throw("Perusahaan tidak ada di MOR SPBE ini.")
	plat = None
	if vehicle_id:
		kend = frappe.db.get_value(
			"Kendaraan SPBE",
			{"name": vehicle_id if isinstance(vehicle_id, str) else "", "mor": _mor(spbe), "company_id": company_id, **HIDUP},
			["plate_display", "spbe", "dibagi_mor"], as_dict=True,
		)
		if not kend or not _terlihat(spbe, [kend]):
			frappe.throw("Kendaraan tidak ada di MOR dan perusahaan ini.")
		plat = kend.plate_display
	nama_dok = _simpan_baru(spbe, type, number, company_id, pt, vehicle_id, plat, product, qty, uom, dari, sampai, "Cloud", _oleh())
	spbe_mod.audit(hasil="ok", aksi="buat-cloud", user=frappe.session.user, spbe=spbe, jenis=type, dokumen=nama_dok)
	return {"name": nama_dok}


def _oleh() -> str:
	return frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user


def kunci_nomor(type, number) -> list:
	"""Every `nomor_kunci` a new row of this number must not meet: its type's (both types' when unknown), plus an Excel
	draft's untyped "?:<number>" (the controller's)."""
	return [*(spbe_mod.nomor_kunci(t, number) for t in ((type,) if type in JENIS else JENIS)), spbe_mod.nomor_kunci("?", number)]


def _simpan_baru(
	spbe, type, number, company_id, pt, vehicle_id, plat, product, qty, uom, dari, sampai, sumber, oleh, **lain
) -> str:
	"""Insert one checked OPEN SPA/LO under its number's lock and commit; a number live anywhere is refused
	(`SudahAda`). An Excel draft may come without a type, a company (`pt` None) or dates: its number is then held
	against both types. `lain` sets further fields (the draft's raw row)."""
	kunci = kunci_nomor(type, number)
	kini = now_datetime()
	nama_dok = str(uuid.uuid7())
	try:
		with contextlib.ExitStack() as tahan:
			for k in kunci:  # held through the commit: another creator must see this row
				tahan.enter_context(spbe_mod.kunci_dokumen(k))
			# a locking read: it sees the latest committed rows, while a plain SELECT sees this request's older snapshot
			# (REPEATABLE READ) and would miss a row another user committed while we waited for the lock
			ada = frappe.db.sql(
				"select spbe, status from `tabDokumen SPBE` where nomor_kunci in %s and status != 'CANCELLED' "
				"and deleted_at is null limit 1 for update",
				[tuple(kunci)], as_dict=True,
			)
			if ada:
				di = frappe.db.get_value("SPBE", ada[0].spbe, "nama_spbe") or ada[0].spbe
				frappe.throw(
					f"Nomor {type or 'dokumen'} {number} sudah ada di {di} (status {_label(ada[0].status)}). "
					"Dokumen tidak dibuat.", SudahAda,
				)
			frappe.get_doc(
				{
					"doctype": DT, "spbe": spbe, "seq": 0, "created_at": kini, "updated_at": kini, "type": type,
					"number": number, "company_id": company_id, "company_code": pt.code if pt else None,
					"company_name": pt.nama if pt else None, "vehicle_id": vehicle_id or None, "plate": plat,
					"product": product, "qty": qty, "uom": uom, "valid_from": dari, "valid_to": sampai, "status": "OPEN",
					"sumber": sumber, "cek_cloud": "Sudah dicek", "dibuat_oleh": oleh, **lain,
				}
			).insert(ignore_permissions=True, set_name=nama_dok)
			frappe.db.commit()
	except frappe.QueryDeadlockError:
		frappe.clear_messages()
		frappe.throw("Nomor ini sedang dibuat oleh pengguna lain. Coba lagi sebentar.")
	return nama_dok


def _simulasi_spbe() -> list:
	"""The allowed SPBEs (`SIMULASI_SPBE`) the session user may write at, as `{name, nama}`; [] off the cloud."""
	if replikasi.mode() not in ("tunggal", "sumber") or not akses._lolos("dokumen_spbe_ubah"):
		return []
	return [
		{"name": k, "nama": frappe.db.get_value("SPBE", k, "nama_spbe") or k} for k in SIMULASI_SPBE if _boleh_tulis(k, admin=False)
	]


@frappe.whitelist(methods=["POST"])
def simulasi(spbe, jumlah) -> dict:
	"""Simulasi mySAP (Abel 2026-12-21): make SPA/LO as if Pertamina's mySAP sent them, until mySAP is connected.
	`jumlah` is `{"SPA": n, "LO": m}` (JSON), each 0..SIMULASI_MAKS. Company and truck come from the SPBE's MOR's
	Master SPBE, the rest is made up. The gate pulls them like any cloud SPA/LO and lets a truck through on them, so
	only the SPBEs in `SIMULASI_SPBE` take them."""
	akses.wajib("dokumen_spbe_ubah")
	_jaga_mode()
	_wajib_spbe(spbe, tulis=True, admin=False)  # the MOR and our team alone: a simulated SPA is a real pass
	if spbe not in SIMULASI_SPBE:
		frappe.throw("Simulasi mySAP tidak dibuka untuk SPBE ini.")
	if isinstance(jumlah, str):
		try:
			jumlah = json.loads(jumlah)
		except ValueError:
			jumlah = None
	if (
		not isinstance(jumlah, dict) or not set(jumlah) <= set(JENIS)
		or any(type(n) is not int or not 0 <= n <= SIMULASI_MAKS for n in jumlah.values()) or not sum(jumlah.values())
	):
		frappe.throw(f"Jumlah per jenis harus 0-{SIMULASI_MAKS}, paling sedikit satu dokumen.")
	# per user, after the checks (frappe's rate_limit keys by IP: one office's users would share it)
	hitung = frappe.cache.make_key(f"bpt_simulasi_mysap:{frappe.session.user}")
	n = frappe.cache.incr(hitung)
	if n == 1:
		frappe.cache.expire(hitung, 3600)
	if n > SIMULASI_PER_JAM:
		frappe.throw(f"Batas {SIMULASI_PER_JAM} simulasi per jam tercapai, coba lagi nanti.")
	mor = _mor(spbe)
	pt = {
		p.name: p for p in frappe.get_all(
			"Perusahaan SPBE", filters={"mor": mor, "status": ("!=", "INACTIVE"), **HIDUP}, fields=["name", "nama", "code"],
		)
	}
	truk = frappe.get_all(
		"Kendaraan SPBE", filters={"mor": mor, "status": ("!=", "BLOCKED"), "company_id": ("in", list(pt) or [""]), **HIDUP},
		fields=["name", "plate_display", "company_id"],
	)
	if jumlah.get("SPA") and not truk:
		frappe.throw("Belum ada kendaraan aktif di Data SPBE MOR ini. SPA butuh kendaraan.")
	if not pt:
		frappe.throw("Belum ada perusahaan aktif di Data SPBE MOR ini.")
	acak = random.SystemRandom()
	oleh = f"{SIMULASI} ({_oleh()})"[:140]
	dari = now_datetime()
	sampai = add_days(dari, 3)
	dibuat = []
	for jenis in JENIS:
		for _ in range(jumlah.get(jenis, 0)):
			k = acak.choice(truk) if truk else None
			pid = k.company_id if k else acak.choice(list(pt))
			if jenis == "SPA":
				produk, qty, uom = "LPG_BULK", float(acak.randint(5, 20) * 1000), "KG"
			else:
				produk, qty, uom = acak.choice(PRODUK[1:]), float(acak.randint(5, 56) * 10), "CYL"
			# shortcut: a random number may clash once in a million and stop the batch there; fine for a simulator
			nomor = f"SIM/{jenis}/{dari:%y%m%d}/{acak.randrange(10**6):06d}"
			dibuat.append(_simpan_baru(
				spbe, jenis, nomor, pid, pt[pid], k.name if k else None, k.plate_display if k else None, produk, qty, uom,
				dari, sampai, SIMULASI, oleh,
			))
	spbe_mod.audit(hasil="ok", aksi="simulasi-mysap", user=frappe.session.user, spbe=spbe, jumlah=len(dibuat))
	return {"dibuat": len(dibuat)}


@frappe.whitelist(methods=["POST"])
def batal(name, alasan) -> dict:
	"""Cancel an OPEN cloud-made SPA/LO. Judged on the stored row's SPBE, not on anything the client sends."""
	akses.wajib("dokumen_spbe_ubah")
	_jaga_mode()
	if not isinstance(name, str) or not name:
		frappe.throw(TOLAK, frappe.PermissionError)
	# a soft-deleted row (the gate removed it) is as missing as an unknown one
	ada = frappe.db.get_value(
		DT, {"name": name, "deleted_at": ("is", "not set")}, ["name", "spbe", "sumber", "status", "type", "belum_lengkap"],
		as_dict=True,
		for_update=True,
	)
	if not ada:
		frappe.throw(TOLAK, frappe.PermissionError)
	_wajib_spbe(ada.spbe, tulis=True)
	if ada.type in JENIS:
		_tolak_status(ada)
	# an Excel draft may lack its type until Lengkapi
	if ada.sumber not in BUATAN_CLOUD or ada.status != "OPEN" or (ada.type not in JENIS and not ada.belum_lengkap):
		frappe.throw("Hanya dokumen buatan BPT Auto yang belum dipakai yang bisa dibatalkan.")
	alasan = _teks("Alasan pembatalan", alasan, ALASAN_EDIT_MIN, 300)
	doc = frappe.get_doc(DT, name)
	doc.status, doc.alasan_batal, doc.updated_at = "CANCELLED", alasan, now_datetime()
	doc.save(ignore_permissions=True)
	spbe_mod.tandai_bentrok(name)  # a row that clashed with this one is no longer marked
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="batal-cloud", user=frappe.session.user, spbe=ada.spbe, jenis=ada.type, dokumen=name)
	return {"name": name}


@frappe.whitelist(methods=["POST"])
def ubah(
	name, alasan, company_id=None, vehicle_id=None, qty=None, valid_from=None, valid_to=None, type=None, product=None
) -> dict:
	"""Edit an OPEN SPA/LO (a cloud one or one a gate keeper typed) with a reason; every change is a history row.
	Only what is sent changes. Scope is judged on the STORED row, the state on a locking read inside the number's lock.
	`type` and `product` change only on an Excel draft (Lengkapi); a completed draft is pulled by the gate."""
	akses.wajib("dokumen_spbe_edit")
	_jaga_mode()
	if not isinstance(name, str) or not name:
		frappe.throw(TOLAK, frappe.PermissionError)
	awal = frappe.db.get_value(DT, name, ["spbe", "nomor_kunci", "number"], as_dict=True)  # spbe and number never change
	if not awal:
		frappe.throw(TOLAK, frappe.PermissionError)
	_wajib_spbe(awal.spbe, tulis=True, fitur="dokumen_spbe_edit")
	if not alasan_jelas(alasan):
		frappe.throw(f"Alasan harus minimal {ALASAN_EDIT_MIN} karakter dan bukan satu huruf yang diulang.")
	alasan = _teks("Alasan", alasan, ALASAN_EDIT_MIN, 500)
	if type is not None and type not in JENIS:
		frappe.throw("Jenis dokumen harus SPA atau LO.")
	if product is not None and product not in PRODUK:
		frappe.throw("Produk tidak dikenal.")
	# a draft gaining its type takes that number's lock, so a creator of the same number waits for this one
	kunci = (spbe_mod.nomor_kunci(type, awal.number) if type and awal.number else None) or awal.nomor_kunci or name
	try:
		with spbe_mod.kunci_dokumen(kunci):
			ada = frappe.db.get_value(
				DT, {"name": name, "deleted_at": ("is", "not set")}, ["name", "status", "type", "belum_lengkap"],
				as_dict=True, for_update=True,
			)
			if not ada or (ada.type not in JENIS and not ada.belum_lengkap):
				frappe.throw(TOLAK, frappe.PermissionError)
			if (type is not None or product is not None) and not ada.belum_lengkap:
				frappe.throw("Jenis dan produk hanya bisa diubah pada dokumen import Excel yang belum lengkap.")
			_tolak_status(ada)
			doc = frappe.get_doc(DT, name, for_update=True)
			baru = {}
			jenis = type or doc.type
			if type is not None or product is not None:
				produk = product or doc.product
				if jenis == "SPA" and produk and produk != "LPG_BULK":
					frappe.throw("SPA hanya untuk produk LPG curah.")
				if jenis == "LO" and produk == "LPG_BULK":
					frappe.throw("LO tidak boleh berisi LPG curah.")
				if type is not None and type != doc.type:
					_wajib_nomor_bebas(spbe_mod.nomor_kunci(type, doc.number), name, type, doc.number)
					baru.update(type=type, uom="KG" if type == "SPA" else "CYL")
				if product is not None:
					baru["product"] = product
			if qty is not None:
				baru["qty"] = _jumlah(qty, jenis)
			elif "type" in baru and jenis == "LO" and doc.qty and doc.qty != int(doc.qty):
				frappe.throw("Jumlah tabung harus bilangan bulat.")
			if valid_from is not None or valid_to is not None:
				# a stored row may lack a date (a gate-typed one): then both are required, never judged against "now"
				dari = _waktu(valid_from) if valid_from is not None else (get_datetime(doc.valid_from) if doc.valid_from else None)
				sampai = _waktu(valid_to) if valid_to is not None else (get_datetime(doc.valid_to) if doc.valid_to else None)
				if dari is None or sampai is None:
					frappe.throw("Berlaku mulai dan berlaku sampai harus diisi keduanya.")
				if not sampai > dari:
					frappe.throw("Berlaku sampai harus setelah berlaku mulai.")
				if valid_from is not None:
					baru["valid_from"] = dari
				if valid_to is not None:
					baru["valid_to"] = sampai
			pt_id = company_id if company_id is not None else doc.company_id
			# vehicle_id: None = unchanged, "" = cleared (an LO only: an SPA must name its vehicle)
			kend_id = doc.vehicle_id if vehicle_id is None else (vehicle_id or None)
			if vehicle_id is not None and not vehicle_id and jenis == "SPA":
				frappe.throw("SPA harus menyebut kendaraan.")
			if company_id is not None:
				pt = frappe.db.get_value(
					"Perusahaan SPBE", {"name": company_id if isinstance(company_id, str) else "", "mor": _mor(doc.spbe), **HIDUP},
					["nama", "code", "spbe", "dibagi_mor"], as_dict=True,
				)
				if not pt or not _terlihat(doc.spbe, [pt]):
					frappe.throw("Perusahaan tidak ada di MOR SPBE ini.")
				baru.update(company_name=pt.nama, company_id=company_id, company_code=pt.code)
			if kend_id and (company_id is not None or vehicle_id is not None):
				plat = frappe.db.get_value(
					"Kendaraan SPBE",
					{"name": kend_id if isinstance(kend_id, str) else "", "mor": _mor(doc.spbe), "company_id": pt_id, **HIDUP},
					["plate_display", "spbe", "dibagi_mor"], as_dict=True,
				)
				plat = plat.plate_display if plat and _terlihat(doc.spbe, [plat]) else None
				if not plat:
					frappe.throw("Kendaraan tidak ada di MOR dan perusahaan ini.")
				baru["plate"] = plat
			elif vehicle_id is not None and not kend_id:
				baru["plate"] = ""  # cleared: `selisih` sees "" (not None) and records "Plat: X -> -"
			lama = {f: doc.get(f) for f in (*spbe_mod.RIWAYAT_FIELD, "company_id", "company_code")}
			perubahan = spbe_mod.selisih(lama, baru)
			if not perubahan:
				frappe.throw("Tidak ada yang berubah.")
			for f in ("type", "uom", "product", "qty", "valid_from", "valid_to", "company_name", "company_id", "company_code"):
				if f in baru:
					doc.set(f, baru[f])
			if vehicle_id is not None:
				doc.vehicle_id = kend_id
				doc.plate = baru.get("plate") or None
			elif "plate" in baru:
				doc.plate = baru["plate"]
			kini = now_datetime()
			doc.updated_at = kini
			doc.save(ignore_permissions=True)
			oleh = frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user
			spbe_mod.catat_riwayat(name, "Cloud", oleh, alasan, perubahan, kini)
			frappe.db.commit()
	except frappe.QueryDeadlockError:
		frappe.clear_messages()
		frappe.throw("Dokumen ini sedang diubah oleh pengguna lain. Coba lagi sebentar.")
	spbe_mod.audit(hasil="ok", aksi="ubah-cloud", user=frappe.session.user, spbe=awal.spbe, dokumen=name)
	return {"name": name}


def _wajib_nomor_bebas(kunci: str, nama: str, type: str, number: str) -> None:
	"""A draft taking its type: no other live row may hold that number (a locking read, as in `_simpan_baru`)."""
	ada = frappe.db.sql(
		"select spbe, status from `tabDokumen SPBE` where nomor_kunci = %s and name != %s and status != 'CANCELLED' "
		"and deleted_at is null limit 1 for update",
		(kunci, nama), as_dict=True,
	)
	if ada:
		di = frappe.db.get_value("SPBE", ada[0].spbe, "nama_spbe") or ada[0].spbe
		frappe.throw(f"Nomor {type} {number} sudah ada di {di} (status {_label(ada[0].status)}).", SudahAda)


# ---------- Excel import ----------


def _kepala(x) -> str:
	"""A header folded for matching: lower case, anything but letters and digits a space."""
	return " ".join(re.sub(r"[^0-9a-z]+", " ", str(x or "").lower()).split())


def _sel(x) -> str:
	"""A cell as text: a whole float without its ".0" (Excel stores numbers as floats), a date as ISO."""
	if x is None:
		return ""
	if isinstance(x, bool):
		return str(x)
	if isinstance(x, float) and x.is_integer():
		return str(int(x))
	if isinstance(x, (datetime, date)):
		return x.isoformat(sep=" ") if isinstance(x, datetime) else x.isoformat()
	return " ".join(str(x).split())


def _baca_berkas(berkas, nama) -> list:
	"""The uploaded file (base64) as rows of cells, empty rows dropped. xlsx (first sheet) or csv; at most
	`IMPOR_BYTE`, `IMPOR_BARIS` data rows (plus the header and up to 10 rows above it), `IMPOR_KOLOM` columns."""
	if not isinstance(berkas, str) or not isinstance(nama, str) or len(nama) > 200:
		frappe.throw("Berkas tidak valid.")
	if len(berkas) > (IMPOR_BYTE * 4) // 3 + 8:  # judged before decoding
		frappe.throw("Berkas terlalu besar. Maksimal 2 MB.")
	try:
		isi = base64.b64decode(berkas.split(",", 1)[-1], validate=True)
	except ValueError:
		frappe.throw("Berkas tidak valid.")
	if len(isi) > IMPOR_BYTE:
		frappe.throw("Berkas terlalu besar. Maksimal 2 MB.")
	if not isi:
		frappe.throw("Berkas kosong.")
	akhiran = nama.lower().rsplit(".", 1)[-1] if "." in nama else ""
	maks = IMPOR_BARIS + 11
	baris = []
	if akhiran in ("xls",) or isi[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
		frappe.throw("Format .xls lama belum didukung. Simpan ulang sebagai .xlsx atau .csv.")
	if isi[:2] == b"PK":
		try:
			with zipfile.ZipFile(io.BytesIO(isi)) as z:
				info = z.infolist()
				if len(info) > 1000 or sum(i.file_size for i in info) > IMPOR_ZIP:
					frappe.throw("Isi berkas Excel terlalu besar.")
			import openpyxl

			wb = openpyxl.load_workbook(io.BytesIO(isi), read_only=True, data_only=True)
			try:
				for r in wb.worksheets[0].iter_rows(max_col=IMPOR_KOLOM, values_only=True):
					if any(c not in (None, "") for c in r):
						baris.append(list(r))
						if len(baris) > maks:
							break
			finally:
				wb.close()
		except frappe.ValidationError:
			raise
		except Exception:
			frappe.throw("Berkas Excel tidak bisa dibaca. Simpan ulang sebagai .xlsx atau .csv.")
	else:
		try:
			teks = isi.decode("utf-8-sig")
		except UnicodeDecodeError:
			teks = isi.decode("latin-1")
		contoh = teks[:4096]
		pemisah = max(",;\t", key=contoh.count)
		try:
			for r in csv.reader(io.StringIO(teks), delimiter=pemisah):
				r = r[:IMPOR_KOLOM]
				if any(c.strip() for c in r):
					baris.append(r)
					if len(baris) > maks:
						break
		except csv.Error:
			frappe.throw("Berkas CSV tidak bisa dibaca.")
	return baris


def _pisah_kepala(baris: list):
	"""(header, data rows): the header is the first row of the first ten with at least two filled cells."""
	for i, r in enumerate(baris[:10]):
		if sum(1 for c in r if _sel(c)) >= 2:
			data = baris[i + 1 :]
			if len(data) > IMPOR_BARIS:
				frappe.throw(f"Maksimal {IMPOR_BARIS} baris per import. Bagi berkasnya jadi beberapa.")
			return [_sel(c)[:100] for c in r], data
	frappe.throw("Baris judul kolom tidak ditemukan. Baris pertama harus berisi nama kolom.")


def _peta(kepala: list, peta) -> dict:
	"""field -> column index. `peta` (JSON, the admin's own choice on the preview) wins whole; else each field takes
	the first column whose folded header is one of its synonyms."""
	if peta not in (None, ""):
		if isinstance(peta, str):
			try:
				peta = json.loads(peta)
			except ValueError:
				peta = None
		if not isinstance(peta, dict) or not set(peta) <= set(KOLOM_IMPOR) or any(
			v is not None and (type(v) is not int or not 0 <= v < len(kepala)) for v in peta.values()
		):
			frappe.throw("Pemetaan kolom tidak valid.")
		return {f: peta.get(f) for f in KOLOM_IMPOR}
	hasil, dipakai = dict.fromkeys(KOLOM_IMPOR), set()
	for f, sinonim in KOLOM_IMPOR.items():
		for i, k in enumerate(kepala):
			if i not in dipakai and _kepala(k) in sinonim:
				hasil[f] = i
				dipakai.add(i)
				break
	return hasil


def _produk(x: str):
	if x in PRODUK:
		return x
	t = x.lower()
	if not t:
		return None
	if "curah" in t or "bulk" in t:
		return "LPG_BULK"
	for pola, kode in ((r"5\s*[.,]\s*5", "LPG_5_5KG"), (r"\b50\b", "LPG_50KG"), (r"\b12\b", "LPG_12KG"), (r"\b3\b", "LPG_3KG")):
		if re.search(pola, t):
			return kode
	return None


def _angka(x):
	"""A quantity cell (a number, or text in Indonesian or English format) as a Decimal; None when unreadable."""
	if isinstance(x, (int, float)) and not isinstance(x, bool):
		return Decimal(str(x))
	t = re.sub(r"[^0-9.,-]", "", _sel(x))
	if not t:
		return None
	if "," in t and "." in t:  # the later one is the decimal mark
		t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
	elif "," in t:
		t = t.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
	elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
		t = t.replace(".", "")  # 1.000 is a thousand in Indonesian
	try:
		return Decimal(t)
	except InvalidOperation:
		return None


def _tanggal(x, akhir: bool):
	"""A date cell as a datetime; a date without a time is the day's start, or its last second for `akhir`."""
	if isinstance(x, datetime):
		t = x
		hanya_tanggal = t.hour == t.minute == t.second == 0
	elif isinstance(x, date):
		t, hanya_tanggal = datetime(x.year, x.month, x.day), True
	else:
		s, t = _sel(x), None
		for f in FORMAT_TANGGAL:
			try:
				t = datetime.strptime(s, f)
				break
			except ValueError:
				continue
		if t is None:
			return None
		hanya_tanggal = "%H" not in f
	if not TAHUN[0] <= t.year <= TAHUN[1]:
		return None
	if hanya_tanggal and akhir:
		t = t.replace(hour=23, minute=59, second=59)
	return t.replace(tzinfo=None, microsecond=0)


def _plat(x) -> str:
	return re.sub(r"[^0-9A-Z]", "", _sel(x).upper())


def _master(spbe: str) -> tuple:
	"""The SPBE's MOR's active companies and vehicles, as lookups for matching."""
	mor = _mor(spbe)
	pt = frappe.get_all(
		"Perusahaan SPBE", filters={"mor": mor, "status": ("!=", "INACTIVE"), **HIDUP},
		fields=["name", "nama", "code", "spbe", "dibagi_mor"],
	)
	kend = frappe.get_all(
		"Kendaraan SPBE", filters={"mor": mor, "status": ("!=", "BLOCKED"), **HIDUP},
		fields=["name", "plate_display", "company_id", "spbe", "dibagi_mor"],
	)
	return _terlihat(spbe, pt), _terlihat(spbe, kend)


def _cocok_pt(teks: str, pt: list):
	"""A company by its code, else by its name (case and spaces folded); only a single match counts."""
	lipat = " ".join(teks.lower().split())
	if not lipat:
		return None
	for kunci in ("code", "nama"):
		hasil = [p for p in pt if " ".join((p.get(kunci) or "").lower().split()) == lipat]
		if len(hasil) == 1:
			return hasil[0]
	return None


def _tafsir(data: list, peta: dict, spbe: str) -> list:
	"""Each data row read into what would be stored, with its state: siap, belum_lengkap (what it lacks in `kurang`),
	sudah_ada (live anywhere, or twice in the file) or gagal (no usable number). Writes nothing."""
	pt, kend = _master(spbe)
	pt_id = {p.name: p for p in pt}
	hasil, terlihat = [], set()

	def ambil(r, f):
		i = peta.get(f)
		return r[i] if i is not None and i < len(r) else None

	for no, r in enumerate(data, start=1):
		catatan = []
		nomor = _sel(ambil(r, "number"))
		try:
			nomor = _teks("Nomor dokumen", nomor, 1, spbe_mod.NO_DOK[2])
			if nomor[0] in RUMUS:
				frappe.throw("Nomor dokumen tidak boleh diawali = + - @.")
		except frappe.ValidationError as e:
			frappe.clear_messages()
			hasil.append({"no": no, "number": nomor[:60], "status": "gagal", "kurang": [], "catatan": [str(e)]})
			continue
		jenis_teks = _sel(ambil(r, "type")).upper()
		produk_teks = _sel(ambil(r, "product"))
		produk = _produk(produk_teks)
		if produk_teks and not produk:
			catatan.append(f"Produk {produk_teks[:40]} tidak dikenal.")
		if jenis_teks in JENIS:
			jenis = jenis_teks
		elif jenis_teks:
			jenis = None
			catatan.append(f"Jenis {jenis_teks[:20]} bukan SPA atau LO.")
		elif nomor.upper().startswith(JENIS):
			jenis = next(j for j in JENIS if nomor.upper().startswith(j))
		elif produk:
			jenis = "SPA" if produk == "LPG_BULK" else "LO"
		else:
			jenis = None
		if jenis == "SPA" and not produk_teks:
			produk = "LPG_BULK"  # an SPA is always bulk LPG
		if (jenis == "SPA" and produk not in (None, "LPG_BULK")) or (jenis == "LO" and produk == "LPG_BULK"):
			catatan.append("Produk tidak cocok dengan jenis dokumen.")
			produk = None
		# the company by code or name, else through the plate's vehicle
		pt_teks = _sel(ambil(r, "company"))[:140]
		perusahaan = _cocok_pt(pt_teks, pt)
		if pt_teks and not perusahaan:
			try:  # a draft keeps the typed name as its label, so it obeys the same text rules
				pt_teks = _teks("Perusahaan", pt_teks, 1, 140)
				if pt_teks[0] in RUMUS:
					pt_teks = ""
			except frappe.ValidationError:
				frappe.clear_messages()
				pt_teks = ""
		plat_teks = _sel(ambil(r, "plate"))
		kendaraan = None
		if plat_teks:
			calon = [k for k in kend if _plat(k.plate_display) == _plat(plat_teks)]
			if perusahaan:
				calon = [k for k in calon if k.company_id == perusahaan.name] or calon
			if len(calon) == 1 and (not perusahaan or calon[0].company_id == perusahaan.name):
				kendaraan = calon[0]
			elif len(calon) == 1:
				catatan.append(f"Kendaraan {plat_teks[:20]} milik perusahaan lain, tidak dipakai.")
			else:
				catatan.append(f"Plat {plat_teks[:20]} tidak ada di Data SPBE.")
		if not perusahaan and kendaraan and kendaraan.company_id in pt_id:
			perusahaan = pt_id[kendaraan.company_id]
		if pt_teks and not perusahaan:
			catatan.append(f"Perusahaan {pt_teks[:60]} tidak ada di Data SPBE MOR ini.")
		if jenis == "SPA" and not kendaraan:
			catatan.append("SPA tanpa kendaraan: gate akan meminta plat.")
		qty = 0.0
		sel_qty = ambil(r, "qty")
		if _sel(sel_qty):
			d = _angka(sel_qty)
			try:
				qty = _jumlah(format(d, "f") if d is not None else "x", jenis or "SPA")
			except frappe.ValidationError as e:
				frappe.clear_messages()
				catatan.append(f"Jumlah diabaikan: {e}")
				qty = 0.0
		dari, sampai = _tanggal(ambil(r, "valid_from"), False), _tanggal(ambil(r, "valid_to"), True)
		for f, t in (("valid_from", dari), ("valid_to", sampai)):
			if _sel(ambil(r, f)) and t is None:
				catatan.append(f"Tanggal {_sel(ambil(r, f))[:30]} tidak terbaca.")
		if dari and sampai and not sampai > dari:
			catatan.append("Berlaku sampai harus setelah berlaku mulai.")
			dari = sampai = None
		baris = frappe._dict(
			type=jenis, number=nomor, company_id=perusahaan.name if perusahaan else None, product=produk,
			valid_from=dari, valid_to=sampai,
		)
		k = kurang(baris)
		status = "belum_lengkap" if k else "siap"
		# the same rule as the database: the row would hold its own key and must meet none of `kunci_nomor`
		if not terlihat.isdisjoint(kunci_nomor(jenis, nomor)):
			status = "sudah_ada"
			catatan.append("Nomor ini muncul lebih dari sekali di berkas.")
		terlihat.add(spbe_mod.nomor_kunci(jenis or "?", nomor))
		hasil.append({
			"no": no, "number": nomor, "type": jenis, "company_id": baris.company_id,
			"company_name": perusahaan.nama if perusahaan else (pt_teks[:140] or None),
			"company_code": perusahaan.code if perusahaan else None,
			"vehicle_id": kendaraan.name if kendaraan else None, "plate": kendaraan.plate_display if kendaraan else None,
			"product": produk, "qty": qty, "valid_from": dari, "valid_to": sampai, "status": status, "kurang": k,
			"catatan": catatan, "mentah": r,
		})
	# a number live anywhere (one query for the file)
	kunci = {k for h in hasil if h["status"] != "gagal" for k in kunci_nomor(h["type"], h["number"])}
	hidup = set()
	if kunci:
		hidup = set(frappe.db.sql_list(
			"select nomor_kunci from `tabDokumen SPBE` where nomor_kunci in %s and status != 'CANCELLED' "
			"and deleted_at is null",
			[tuple(kunci)],
		))
	for h in hasil:
		if h["status"] in ("siap", "belum_lengkap") and not hidup.isdisjoint(kunci_nomor(h["type"], h["number"])):
			h["status"] = "sudah_ada"
			h["catatan"].append("Nomor ini sudah ada di BPT Auto.")
	return hasil


def _impor_jaga(spbe) -> None:
	"""The `buat` checks, then the per-user hourly cap (frappe's rate_limit keys by IP)."""
	akses.wajib("dokumen_spbe_ubah")
	_jaga_mode()
	_wajib_spbe(spbe, tulis=True)
	hitung = frappe.cache.make_key(f"bpt_impor_spa_lo:{frappe.session.user}")
	n = frappe.cache.incr(hitung)
	if n == 1:
		frappe.cache.expire(hitung, 3600)
	if n > IMPOR_PER_JAM:
		frappe.throw(f"Batas {IMPOR_PER_JAM} import per jam tercapai, coba lagi nanti.")


def _tampil_baris(h: dict) -> dict:
	"""A preview row for the page: labels only, never an id or the raw cells."""
	return {
		"no": h["no"], "number": h["number"], "type": h.get("type"), "company_name": h.get("company_name"),
		"plate": h.get("plate"), "product": _label(h["product"]) if h.get("product") else None, "qty": h.get("qty"),
		"valid_from": str(h["valid_from"]) if h.get("valid_from") else None,
		"valid_to": str(h["valid_to"]) if h.get("valid_to") else None, "status": h["status"],
		"kurang": h.get("kurang", []), "catatan": h.get("catatan", []),
	}


@frappe.whitelist(methods=["POST"])
def impor_pratinjau(spbe, berkas, nama, peta=None) -> dict:
	"""Read an xlsx or csv (base64 `berkas`, file name `nama`) and answer the header, the proposed column mapping and
	each row's state. Writes nothing."""
	_impor_jaga(spbe)
	kepala, data = _pisah_kepala(_baca_berkas(berkas, nama))
	p = _peta(kepala, peta)
	hasil = _tafsir(data, p, spbe) if p.get("number") is not None else []
	jumlah = {s: sum(1 for h in hasil if h["status"] == s) for s in ("siap", "belum_lengkap", "sudah_ada", "gagal")}
	return {
		"kolom": kepala, "peta": p, "field": [{"field": f, "label": LABEL_IMPOR[f]} for f in KOLOM_IMPOR],
		"baris": [_tampil_baris(h) for h in hasil], "jumlah": jumlah, "ada_nomor": p.get("number") is not None,
	}


@frappe.whitelist(methods=["POST"])
def impor(spbe, berkas, nama, peta=None) -> dict:
	"""Store every usable row of the file at `spbe`: a complete one ready for the gate, an incomplete one as a draft
	(`belum_lengkap`). Each row commits alone, so one bad row never fails the rest; a number live anywhere is skipped."""
	_impor_jaga(spbe)
	kepala, data = _pisah_kepala(_baca_berkas(berkas, nama))
	p = _peta(kepala, peta)
	if p.get("number") is None:
		frappe.throw("Pilih kolom Nomor dulu.")
	oleh = f"{IMPOR} ({_oleh()})"[:140]
	jumlah = dict.fromkeys(("dibuat", "belum_lengkap", "sudah_ada", "gagal"), 0)
	masalah = []
	for h in _tafsir(data, p, spbe):
		if h["status"] in ("sudah_ada", "gagal"):
			jumlah[h["status"]] += 1
			masalah.append(_tampil_baris(h))
			continue
		mentah = {(kepala[i] if i < len(kepala) and kepala[i] else f"Kolom {i + 1}"): _sel(c)[:IMPOR_SEL] for i, c in enumerate(h["mentah"])}
		# the raw row stays on the cloud (`skema` tidak); < and > escaped anyway, as JSON allows
		mentah = json.dumps(mentah, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e")
		jenis = h["type"]
		uom = {"SPA": "KG", "LO": "CYL"}.get(jenis)
		pt = frappe._dict(nama=h["company_name"], code=h["company_code"]) if h["company_name"] else None
		titik = f"impor_{h['no']}"
		frappe.db.savepoint(titik)
		try:
			_simpan_baru(
				spbe, jenis, h["number"], h["company_id"], pt, h["vehicle_id"], h["plate"], h["product"], h["qty"], uom,
				h["valid_from"], h["valid_to"], IMPOR, oleh, baris_excel=mentah,
			)
		except SudahAda:
			frappe.db.rollback(save_point=titik)
			frappe.clear_messages()
			h["status"] = "sudah_ada"
			h["catatan"].append("Nomor ini sudah ada di BPT Auto.")
		except Exception as e:
			frappe.db.rollback(save_point=titik)
			frappe.clear_messages()
			h["status"] = "gagal"
			h["catatan"].append(str(e)[:200] if isinstance(e, frappe.ValidationError) else "Gagal disimpan.")
		else:
			jumlah["dibuat" if h["status"] == "siap" else "belum_lengkap"] += 1
			if h["status"] == "belum_lengkap":
				masalah.append(_tampil_baris(h))
			continue
		jumlah[h["status"]] += 1
		masalah.append(_tampil_baris(h))
	spbe_mod.audit(hasil="ok", aksi="impor-excel", user=frappe.session.user, spbe=spbe, **jumlah)
	return {**jumlah, "baris": masalah[:200]}


def _baris_sendiri(name):
	"""The stored SPBE of one document, after the feature switch and the scope check; a missing and a foreign row alike
	are "Tidak diizinkan."."""
	akses.wajib("dokumen_spbe")
	if not isinstance(name, str) or not name:
		frappe.throw(TOLAK, frappe.PermissionError)
	spbe = frappe.db.get_value(DT, name, "spbe")
	if not spbe:
		frappe.throw(TOLAK, frappe.PermissionError)
	_wajib_spbe(spbe)
	return spbe


@frappe.whitelist(methods=["POST"])
def detail(name) -> dict:
	"""The ids the Ubah dialog preselects: the document's own SPBE, company and vehicle, nothing else (`daftar` sends
	labels only). Same scope as `riwayat`."""
	spbe = _baris_sendiri(name)
	v = frappe.db.get_value(DT, name, ["company_id", "vehicle_id"], as_dict=True)
	return {"spbe": spbe, "company_id": v.company_id, "vehicle_id": v.vehicle_id}


@frappe.whitelist(methods=["POST"])
def riwayat(name) -> list:
	"""The edit history of one in-scope SPA/LO, newest first (cloud and gate edits). The history is not replicated."""
	_baris_sendiri(name)
	if replikasi.mode() not in ("tunggal", "sumber"):
		frappe.throw("Riwayat hanya ada di BPT Auto.")
	baris = frappe.get_all(
		"Riwayat Dokumen SPBE", filters={"dokumen": name}, fields=["waktu", "oleh", "asal", "alasan", "perubahan"],
		order_by="waktu desc, creation desc, name desc", limit_page_length=RIWAYAT_MAKS,
	)
	for b in baris:
		b["perubahan"] = json.loads(b.perubahan) if isinstance(b.perubahan, str) and b.perubahan else (b.perubahan or [])
	return baris


# ---------- check ----------

def _check() -> str:
	"""`bench --site bpt.localhost execute bpt.dokumen_spbe._check`: create and cancel as Pertamina, mor3, CNR's owner
	and operator over two test SPBEs (CEK-A linked to CNR's Plant Floor in MOR 3, CEK-B in MOR 1); needs seed_demo.
	Rolled back (`frappe.db.commit` a no-op inside)."""
	from bpt import perangkat, setup

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	tpm = next(s for s in setup.SITUS if s["jenis"] == "SPBE")
	assert frappe.db.exists("Plant Floor", tpm["pf"]), f"{tpm['pf']} is not seeded: run bpt.setup.seed_demo first"
	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	assert not frappe.db.exists("SPBE", "CEK-B"), "SPBE CEK-B exists: delete the leftover test row"
	sebelum = {t: frappe.db.count(t) for t in (DT, "Perusahaan SPBE", "Kendaraan SPBE", "SPBE")}
	akses.lupa()
	try:
		with perangkat._tanpa_commit():
			_uji(tpm, setup)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		akses.lupa()
		frappe.local.message_log = []
	sesudah = {t: frappe.db.count(t) for t in sebelum}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return "ok"


def _uji(tpm, setup):
	import contextlib

	a = frappe.db.get_value("SPBE", {"plant_floor": tpm["pf"]})
	if not a:
		a = "CEK-A"
		frappe.get_doc(
			{"doctype": "SPBE", "kode": a, "nama_spbe": "SPBE Uji CEK-A", "mor": "MOR 3", "plant_floor": tpm["pf"]}
		).insert(ignore_permissions=True)
	b_doc = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-B", "nama_spbe": "SPBE Uji CEK-B", "mor": "MOR 1"})
	b_doc.flags.tanpa_lokasi = True
	b_doc.insert(ignore_permissions=True)
	b = "CEK-B"
	master = {}
	for s in (a, b):
		pt = frappe.get_doc({"doctype": "Perusahaan SPBE", "name": str(uuid.uuid4()), "spbe": s, "mor": frappe.db.get_value("SPBE", s, "mor"), "code": f"P-{s}", "nama": f"PT Uji {s}", "kind": "TRANSPORTER"}).insert(ignore_permissions=True)
		kd = frappe.get_doc(
			{"doctype": "Kendaraan SPBE", "name": str(uuid.uuid4()), "spbe": s, "mor": frappe.db.get_value("SPBE", s, "mor"), "plate_display": f"B 1 {s[-1]}", "company_id": pt.name,
			"company_name": pt.nama, "type": "SKID_TANK", "status": "ACTIVE"}
		).insert(ignore_permissions=True)
		master[s] = (pt.name, kd.name)
	kini = now_datetime()
	dari, sampai = str(kini), str(add_days(kini, 3))

	def isi(s, **ubah):
		x = dict(spbe=s, type="LO", number="LO/CEK/1", company_id=master[s][0], product="LPG_3KG", qty=100, valid_from=dari, valid_to=sampai)
		x.update(ubah)
		return x

	def sebagai(user, fn, *a, **k):
		frappe.set_user(user)
		try:
			return fn(*a, **k)
		finally:
			frappe.set_user("Administrator")

	def ditolak(user, fn, *a, jenis=frappe.ValidationError, **k):
		try:
			sebagai(user, fn, *a, **k)
		except jenis as e:
			frappe.clear_messages()
			return str(e)
		raise AssertionError(f"{user}: {fn.__name__} {k} was not refused")

	pert, mor, pemilik, operator = setup.PERTAMINA_USER, setup.MOR_USER, tpm["pemilik"], tpm["operator"]
	adm = "Administrator"  # every SPBE; Pertamina pusat and the owner only view (Abel 2026-12-16)
	# only the SPBE's MOR (and System Manager) writes: Pertamina pusat, the owner and the SPBE User view
	for u in (pert, pemilik, operator):
		ditolak(u, buat, **isi(a, number="LO/CEK/X"), jenis=frappe.PermissionError)
		assert not sebagai(u, daftar)["bisa_ubah"] and not sebagai(u, daftar)["bisa_edit"], u
	assert sebagai(mor, daftar)["bisa_ubah"] and sebagai(mor, daftar)["bisa_edit"], "MOR may write"
	m3 = sebagai(mor, buat, **isi(a, number="LO/CEK/M"))["name"]
	sebagai(mor, batal, m3, "salah ketik nomor")
	# the System Manager creates at CEK-A
	r = sebagai(adm, buat, **isi(a))
	row = frappe.db.get_value(DT, r["name"], ["sumber", "status", "cek_cloud", "uom", "nomor_kunci", "dibuat_oleh", "plate"], as_dict=True)
	assert uuid.UUID(r["name"]).version == 7 and row.sumber == "Cloud" and row.status == "OPEN", row
	assert row.cek_cloud == "Sudah dicek" and row.uom == "CYL" and row.nomor_kunci == "LO:LO/CEK/1" and row.dibuat_oleh, row
	# the same number, another case and spaces, at another SPBE: refused, naming the first SPBE
	m = ditolak(adm, buat, **isi(b, number="  lo/cek/1 "))
	assert frappe.db.get_value("SPBE", a, "nama_spbe") in m and "Belum dipakai" in m and "Dokumen tidak dibuat" in m, m
	# scope: MOR 3 at a MOR 1 SPBE
	ditolak(mor, buat, **isi(b, number="LO/CEK/2"), jenis=frappe.PermissionError)
	# a MOR user given Pertamina by hand reads every SPBE but still writes only at its own MOR (leak hunt 2026-12-16)
	frappe.get_doc({"doctype": "Has Role", "parent": mor, "parenttype": "User", "parentfield": "roles", "role": peran.PERTAMINA}).db_insert()
	frappe.clear_cache(user=mor)
	ditolak(mor, buat, **isi(b, number="LO/CEK/2"), jenis=frappe.PermissionError)
	frappe.db.delete("Has Role", {"parent": mor, "role": peran.PERTAMINA})
	frappe.clear_cache(user=mor)
	# validation
	ditolak(adm, buat, **isi(a, number="SPA/CEK/1", type="SPA", product="LPG_BULK"))  # SPA without a vehicle
	ditolak(adm, buat, **isi(a, number="LO/CEK/3", valid_to=dari))
	ditolak(adm, buat, **isi(a, number="LO/CEK/3", product="LPG_BULK"))
	ditolak(adm, buat, **isi(a, number="LO/CEK/3", qty=-1))
	# no quantity (Abel 2026-12-16): empty and 0 stored as 0, which the gate shows as "–"
	for i, kosong in enumerate((None, "", 0)):
		q = sebagai(adm, buat, **isi(a, number=f"LO/CEK/KOSONG{i}", qty=kosong))["name"]
		assert frappe.db.get_value(DT, q, "qty") == 0, kosong
	ditolak(adm, buat, **isi(a, number="LO/<b>"))
	ditolak(adm, buat, **isi(a, number="LO/CEK/3", qty=10.5))  # tabung come whole
	for salah in ("", None, "bukan tanggal", "2026-13-45", 5):
		assert "Tanggal tidak valid" in ditolak(adm, buat, **isi(a, number="LO/CEK/3", valid_from=salah)), salah
		assert "Tanggal tidak valid" in ditolak(adm, buat, **isi(a, number="LO/CEK/3", valid_to=salah)), salah
	for salah in ("bukan tanggal", "2026-13-45"):
		assert "Tanggal tidak valid" in ditolak(pert, daftar, dari=salah)
		assert "Tanggal tidak valid" in ditolak(pert, daftar, sampai=salah)
	ditolak(adm, buat, **isi(a, number="LO/CEK/3", company_id=master[b][0]))  # another MOR's company
	ditolak(adm, buat, **isi(a, number="LO/CEK/3", vehicle_id=master[b][1]))
	spa = sebagai(adm, buat, **isi(a, number="SPA/CEK/1", type="SPA", product="LPG_BULK", vehicle_id=master[a][1], qty=5000))
	assert frappe.db.get_value(DT, spa["name"], ["uom", "plate"]) == ("KG", f"B 1 {a[-1]}"), "SPA is kg, with its plate"
	_uji_aturan_gate(a, master, isi, sebagai, ditolak, adm)
	# a gate-made row can't be cancelled; a cloud one can, once
	g = frappe.get_doc(
		{"doctype": DT, "name": str(uuid.uuid4()), "spbe": a, "type": "LO", "number": "LO/CEK/G", "status": "OPEN", "sumber": "Manual gate"}
	).insert(ignore_permissions=True)
	ditolak(adm, batal, g.name, "alasan cukup panjang")
	ditolak(adm, batal, r["name"], "a")
	ditolak(adm, batal, r["name"], "alasan <b> panjang")
	ditolak(mor, batal, str(uuid.uuid4()), "alasan cukup panjang", jenis=frappe.PermissionError)
	# a gate row at another SPBE with r's number clashes with r; cancelling r takes the mark away (Abel 2026-12-20)
	nomor = frappe.db.get_value(DT, r["name"], "number")
	gb = frappe.get_doc(
		{"doctype": DT, "name": str(uuid.uuid4()), "spbe": b, "type": "LO", "number": nomor, "status": "OPEN", "sumber": "Manual gate"}
	).insert(ignore_permissions=True)
	assert spbe_mod.tandai_bentrok(gb.name) == r["name"] and frappe.db.get_value(DT, gb.name, "bentrok_dengan") == r["name"]
	sebagai(adm, batal, r["name"], "salah ketik nomor")
	assert frappe.db.get_value(DT, r["name"], ["status", "alasan_batal"]) == ("CANCELLED", "salah ketik nomor")
	assert not frappe.db.get_value(DT, gb.name, "bentrok_dengan"), "the mark stayed after its other row was cancelled"
	gb.delete(ignore_permissions=True)
	ditolak(adm, batal, r["name"], "salah ketik nomor")
	# a cancelled number is free again; a cancel is judged on the stored row's SPBE
	sebagai(adm, buat, **isi(b))
	k = sebagai(adm, buat, **isi(b, number="LO/CEK/9"))["name"]
	ditolak(pemilik, batal, k, "alasan cukup panjang", jenis=frappe.PermissionError)
	# SPBE User: reads, never writes (feature off)
	d = sebagai(operator, daftar, spbe=a, cari="LO/CEK")  # a dev site may hold pages of older test rows
	assert d["baris"] and not d["ada_lagi"], d
	ditolak(operator, buat, **isi(a, number="LO/CEK/4"), jenis=frappe.PermissionError)
	ditolak(operator, batal, spa["name"], "alasan cukup panjang", jenis=frappe.PermissionError)
	assert b not in {x.spbe for x in d["baris"]}
	# no raw ids, scope and filters
	for x in sebagai(pert, daftar, spbe=a, jenis="LO", status="OPEN", sumber="Cloud")["baris"]:
		assert "company_id" not in x and "vehicle_id" not in x and x.spbe == a and x.type == "LO", x
	assert {x.spbe for x in sebagai(mor, daftar)["baris"]} <= {s for s in frappe.get_all("SPBE", {"mor": "MOR 3"}, pluck="name")}
	assert not sebagai(mor, daftar, spbe=b)["baris"], "mor3 lists MOR 1's documents"
	assert all(x.bentrok_dengan for x in sebagai(pert, daftar, bentrok=1)["baris"])
	ditolak(pert, daftar, status="X")
	# Urutkan (Abel 2026-12-22): newest first by default, the four keys only
	for u in URUT:
		nama = [x.name for x in sebagai(pert, daftar, spbe=a, urut=u)["baris"]]
		harap = frappe.get_all(DT, {"name": ("in", nama or [""])}, pluck="name", order_by=URUT[u])
		assert len(nama) > 1 and nama == harap, (u, nama, harap)
	assert [x.name for x in sebagai(pert, daftar, spbe=a)["baris"]] == [x.name for x in sebagai(pert, daftar, spbe=a, urut="baru")["baris"]]
	for salah in ("x", "creation desc", ["baru"]):
		assert "Urutan tidak dikenal" in ditolak(pert, daftar, urut=salah)
	assert set(sebagai(pert, pilihan, a)) == {"perusahaan", "kendaraan"}
	ditolak(mor, pilihan, b, jenis=frappe.PermissionError)
	_uji_ubah(a, b, isi, sebagai, ditolak, adm, mor, pemilik, operator, master, spbe_mod, pert)
	_uji_simulasi(a, b, sebagai, ditolak, adm, mor, pert, pemilik, operator)
	_uji_admin_spbe(a, b, tpm, isi, sebagai, ditolak)
	_uji_impor(a, b, master, sebagai, ditolak, adm, mor, pert, pemilik, operator)
	baris = akses.baris()
	_uji_pusat(a, b, baris, isi, sebagai, ditolak, pert, mor, operator)
	# Setelan Akses: the MOR's creating switched off; a stored "on" for an SPBE User is refused anyway
	akses._tulis({
		**baris,
		peran.PERTAMINA_MOR: baris[peran.PERTAMINA_MOR] - {"dokumen_spbe_ubah"},
		peran.OPERATOR_SPBE: baris[peran.OPERATOR_SPBE] | {"dokumen_spbe_ubah"},
	})
	try:
		ditolak(mor, buat, **isi(a, number="LO/CEK/5"), jenis=frappe.PermissionError)
		ditolak(operator, buat, **isi(a, number="LO/CEK/5"), jenis=frappe.PermissionError)
		assert sebagai(mor, daftar, spbe=a)["baris"], "MOR still lists"
	finally:
		akses.lupa()
	with contextlib.suppress(Exception):
		frappe.clear_messages()


def _uji_pusat(a, b, baris, isi, sebagai, ditolak, pert, mor, operator):
	"""Pertamina with its SPA/LO switches (Abel 2026-12-31): off, it only views (`_uji`); on, it writes at every SPBE, each
	switch its own right, never Simulasi mySAP or a master row. Inside `_uji`'s rollback."""
	from bpt import master_spbe

	nyala = lambda *f: akses._tulis({**baris, peran.PERTAMINA: baris[peran.PERTAMINA] | set(f)})  # noqa: E731
	try:
		nyala("dokumen_spbe_ubah")
		assert sebagai(pert, daftar)["bisa_ubah"] and not sebagai(pert, daftar)["bisa_edit"]
		dok = {s: sebagai(pert, buat, **isi(s, number=f"LO/PUSAT/{s}"))["name"] for s in (a, b)}
		ditolak(pert, ubah, dok[a], "salah ketik jumlah", qty=7, jenis=frappe.PermissionError)
		assert not sebagai(pert, daftar)["bisa_simulasi"] and not sebagai(pert, master_spbe.boleh_tulis, "MOR 3")
		ditolak(pert, simulasi, a, '{"LO": 1}', jenis=frappe.PermissionError)
		# a MOR user given Pertamina by hand writes past its MOR only through Pertamina's own switch
		frappe.get_doc({"doctype": "Has Role", "parent": mor, "parenttype": "User", "parentfield": "roles", "role": peran.PERTAMINA}).db_insert()
		frappe.clear_cache(user=mor)
		akses.lupa()
		ditolak(mor, ubah, dok[b], "salah ketik jumlah", qty=7, jenis=frappe.PermissionError)
		sebagai(mor, batal, dok[b], "salah ketik nomor")
		frappe.db.delete("Has Role", {"parent": mor, "role": peran.PERTAMINA})
		frappe.clear_cache(user=mor)
		nyala("dokumen_spbe_edit")
		ditolak(pert, batal, dok[a], "salah ketik nomor", jenis=frappe.PermissionError)
		sebagai(pert, ubah, dok[a], "salah ketik jumlah", qty=7)
		assert frappe.db.get_value(DT, dok[a], "qty") == 7
		ditolak(operator, ubah, dok[a], "salah ketik jumlah", qty=8, jenis=frappe.PermissionError)
	finally:
		frappe.set_user("Administrator")
		akses._tulis(baris)


def _uji_admin_spbe(a, b, tpm, isi, sebagai, ditolak):
	"""Admin SPBE (Abel 2026-12-22) at `a`: it creates, edits and cancels its own SPBE's SPA/LO, and is refused another
	SPBE's, Simulasi mySAP and the camera. Inside `_uji`'s rollback."""
	global SIMULASI_SPBE
	from bpt import master_spbe

	adm, tolak = master_spbe.ADMIN_UJI, frappe.PermissionError
	assert not frappe.db.exists("User", adm), f"{adm} exists: delete the leftover test user"
	frappe.get_doc({
		"doctype": "User", "email": adm, "first_name": "Cek Admin SPBE", "user_type": "System User",
		"send_welcome_email": 0, "roles": [{"role": peran.ADMIN_SPBE}],
	}).insert(ignore_permissions=True)  # fmt: skip
	peran.atur(adm, frappe.db.get_value("Plant Floor", tpm["pf"], "company"), tpm["pf"])
	akses.lupa()
	assert akses.boleh("dokumen_spbe_ubah", adm) and akses.boleh("dokumen_spbe_edit", adm), (
		"Admin SPBE cannot write SPA/LO: run bench migrate (patch akses_admin_spbe)"
	)
	assert not akses.boleh("cctv", adm), "Admin SPBE has cctv: off by default (akses.BAWAAN), or switched on here in Setelan Akses"
	r = sebagai(adm, buat, **isi(a, number="LO/CEK/ADM"))["name"]
	assert frappe.db.get_value(DT, r, ["spbe", "sumber"]) == (a, "Cloud"), "Admin SPBE's SPA/LO not at its SPBE"
	sebagai(adm, ubah, r, "jumlah tabung salah ketik", qty=7)
	assert frappe.db.get_value(DT, r, "qty") == 7, "Admin SPBE's edit not stored"
	sebagai(adm, batal, r, "salah ketik nomor")
	ditolak(adm, buat, **isi(b, number="LO/CEK/ADM2"), jenis=tolak)
	# another gate of its MOR, switch off and never shared: its company and truck are not the admin's to name
	lain = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-ADMX", "nama_spbe": "SPBE Uji ADMX", "mor": _mor(a)})
	lain.flags.tanpa_lokasi = True
	lain.insert(ignore_permissions=True)
	pt_x = frappe.get_doc({"doctype": "Perusahaan SPBE", "name": str(uuid.uuid4()), "spbe": "CEK-ADMX", "mor": _mor(a),
		"code": "P-ADMX", "nama": "PT Uji ADMX", "kind": "TRANSPORTER"}).insert(ignore_permissions=True)  # fmt: skip
	kd_x = frappe.get_doc({"doctype": "Kendaraan SPBE", "name": str(uuid.uuid4()), "spbe": "CEK-ADMX", "mor": _mor(a),
		"plate_display": "B 9 ADMX", "company_id": pt_x.name, "type": "AGENT_TRUCK"}).insert(ignore_permissions=True)  # fmt: skip
	p = sebagai(adm, pilihan, a)
	assert pt_x.name not in {x["name"] for x in p["perusahaan"]}, "Admin SPBE offered another gate's unshared company"
	assert kd_x.name not in {x["name"] for x in p["kendaraan"]}, "Admin SPBE offered another gate's unshared truck"
	assert all(set(x) == {"name", "nama", "code"} for x in p["perusahaan"]), p["perusahaan"][:1]
	assert "Perusahaan tidak ada" in ditolak(adm, buat, **isi(a, number="LO/CEK/ADM3", company_id=pt_x.name))
	assert pt_x.name in {x["name"] for x in sebagai("Administrator", pilihan, a)["perusahaan"]}, "a MOR writer lost the row"
	assert {x.spbe for x in sebagai(adm, daftar)["baris"]} <= {a}, "Admin SPBE lists another SPBE's documents"
	lama = SIMULASI_SPBE
	SIMULASI_SPBE = (a,)
	try:
		assert not sebagai(adm, daftar)["bisa_simulasi"], "Admin SPBE offered Simulasi mySAP"
		ditolak(adm, simulasi, a, json.dumps({"SPA": 0, "LO": 1}), jenis=tolak)
	finally:
		SIMULASI_SPBE = lama


def _uji_impor(a, b, master, sebagai, ditolak, adm, mor, pert, pemilik, operator):
	"""Excel import: the preview's mapping and states, the import's counts, drafts, Lengkapi, search, refusals."""
	import openpyxl

	frappe.cache.delete_value([frappe.cache.make_key(f"bpt_impor_spa_lo:{u}") for u in (adm, mor)])
	plat = frappe.db.get_value("Kendaraan SPBE", master[a][1], "plate_display")

	def b64(teks: str) -> str:
		return base64.b64encode(teks.encode()).decode()

	frappe.get_doc(
		{"doctype": DT, "name": str(uuid.uuid4()), "spbe": b, "type": "LO", "number": "IMP/HIDUP/1", "status": "OPEN", "sumber": "Manual gate"}
	).insert(ignore_permissions=True)
	kepala = "No. SPA/LO;Tipe;Sold-to Party;Nopol;Material;Qty;Berlaku Dari;Kadaluarsa"
	csv_ = b64("\n".join((
		kepala,
		# siap, 1.000 is a thousand; by its code, case-folded: `_uji_ubah` left a second "PT Uji <a>", so the name is
		# ambiguous (a draft, as it should be)
		f"IMP/LO/1;LO; p-{a.lower()} ;;LPG 3 kg;1.000;22.12.2026;25.12.2026",
		"IMP/LO/2;LO;PT Belum Terdaftar;;LPG 3 kg;50;22.12.2026;25.12.2026",  # draft: no company
		f"IMP/DO/3;DO;P-{a};;LPG 3 kg;5;;",  # draft: no type, no validity
		f"IMP/SPA/5;SPA;;{plat};;5000;2026-12-22;2026-12-24",  # siap: the company through the plate, bulk LPG
		"imp/hidup/1;LO;;;;;;",  # live already, at another SPBE
		"IMP/LO/1;LO;;;;;;",  # twice in the file
		"<b>;LO;;;;;;",  # no usable number
	)))
	p = sebagai(mor, impor_pratinjau, a, csv_, "export.csv")
	assert p["peta"] == {f: i for i, f in enumerate(KOLOM_IMPOR)}, p["peta"]
	assert p["jumlah"] == {"siap": 2, "belum_lengkap": 2, "sudah_ada": 2, "gagal": 1}, (
		p["jumlah"], [(x["number"], x["status"], x.get("kurang")) for x in p["baris"]]
	)
	st = {x["number"]: x for x in p["baris"]}
	rumus = sebagai(mor, impor_pratinjau, a, b64(kepala + "\n=HYPERLINK(1);LO;=1+1;;LPG 3 kg;5;22.12.2026;25.12.2026"), "r.csv")
	assert [x["status"] for x in rumus["baris"]] == ["gagal"], rumus["baris"]  # a formula never stored as a number
	assert st["IMP/LO/2"]["kurang"] == ["Perusahaan"] and st["IMP/DO/3"]["kurang"] == ["Jenis", "Masa berlaku"], st
	assert all("company_id" not in x and "vehicle_id" not in x and "mentah" not in x for x in p["baris"])
	# the admin's own mapping wins whole: no Qty column, every quantity 0
	peta = json.dumps({**p["peta"], "qty": None})
	assert all(x["qty"] in (0, None) for x in sebagai(mor, impor_pratinjau, a, csv_, "export.csv", peta)["baris"])
	for salah in ('{"number": 99}', '{"x": 1}', "[1]", '{"number": true}'):
		assert "Pemetaan" in ditolak(mor, impor_pratinjau, a, csv_, "x.csv", salah), salah
	# import: every usable row stored, drafts included (rows a committed Desk test left, e.g. IMP/PW/..., not counted)
	lama = set(frappe.get_all(DT, {"spbe": a, "sumber": IMPOR}, pluck="name"))
	r = sebagai(mor, impor, a, csv_, "export.csv")
	assert {k: r[k] for k in ("dibuat", "belum_lengkap", "sudah_ada", "gagal")} == {
		"dibuat": 2, "belum_lengkap": 2, "sudah_ada": 2, "gagal": 1}, r
	baris = {x.number: x for x in frappe.get_all(
		DT, {"spbe": a, "sumber": IMPOR}, ["name", "number", "type", "qty", "uom", "product", "company_id", "vehicle_id",
		"belum_lengkap", "nomor_kunci", "baris_excel", "status", "dibuat_oleh"]) if x.name not in lama}
	assert set(baris) == {"IMP/LO/1", "IMP/LO/2", "IMP/DO/3", "IMP/SPA/5"}, baris
	assert baris["IMP/LO/1"].qty == 1000 and baris["IMP/LO/1"].uom == "CYL" and not baris["IMP/LO/1"].belum_lengkap
	assert baris["IMP/SPA/5"].company_id == master[a][0] and baris["IMP/SPA/5"].product == "LPG_BULK", baris["IMP/SPA/5"]
	assert baris["IMP/LO/2"].belum_lengkap and baris["IMP/DO/3"].belum_lengkap and not baris["IMP/DO/3"].type
	assert baris["IMP/DO/3"].nomor_kunci == "?:IMP/DO/3" and "Sold-to Party" in baris["IMP/LO/1"].baris_excel
	assert all(x.status == "OPEN" and x.dibuat_oleh.startswith(f"{IMPOR} (") for x in baris.values())
	# the gate gets a complete import as a cloud document
	d = frappe.db.get_value(DT, baris["IMP/LO/1"].name, list(spbe_mod.KOLOM_TARIK), as_dict=True)
	assert spbe_mod._item(d, {})["source"] == "CLOUD"
	# a second import of the same file makes nothing new
	r2 = sebagai(mor, impor, a, csv_, "export.csv")
	assert r2["dibuat"] == r2["belum_lengkap"] == 0 and r2["sudah_ada"] == 6, r2
	# the list: search by number, company or plate; drafts with what they lack, never an id
	assert {x.number for x in sebagai(pert, daftar, spbe=a, cari="imp/")["baris"] if x.name not in lama} == set(baris)
	assert {x.number for x in sebagai(pert, daftar, spbe=a, cari=plat)["baris"]} >= {"IMP/SPA/5"}
	assert "IMP/LO/2" in {x.number for x in sebagai(pert, daftar, spbe=a, cari="belum terdaftar")["baris"]}
	draf = {x.number: x for x in sebagai(pert, daftar, spbe=a, belum=1)["baris"]}
	assert set(draf) >= {"IMP/LO/2", "IMP/DO/3"} and draf["IMP/DO/3"].kurang == ["Jenis", "Masa berlaku"], draf
	assert all("company_id" not in x for x in draf.values()) and "IMP/LO/1" not in draf
	assert not sebagai(mor, daftar, spbe=a, cari="x" * 50)["baris"]
	ditolak(pert, daftar, cari="x" * 101)
	# Lengkapi: through `ubah`, with a history row; then complete
	kini = now_datetime()
	sebagai(mor, ubah, baris["IMP/DO/3"].name, "melengkapi data import", type="LO", valid_from=str(kini), valid_to=str(add_days(kini, 2)))
	v = frappe.db.get_value(DT, baris["IMP/DO/3"].name, ["type", "uom", "belum_lengkap", "nomor_kunci"], as_dict=True)
	assert v.type == "LO" and v.uom == "CYL" and not v.belum_lengkap and v.nomor_kunci == "LO:IMP/DO/3", v
	assert frappe.db.count("Riwayat Dokumen SPBE", {"dokumen": baris["IMP/DO/3"].name}) == 1
	sebagai(mor, ubah, baris["IMP/LO/2"].name, "melengkapi perusahaan", company_id=master[a][0])
	assert not frappe.db.get_value(DT, baris["IMP/LO/2"].name, "belum_lengkap")
	assert "hanya bisa diubah" in ditolak(mor, ubah, baris["IMP/LO/1"].name, "ganti jenis", type="SPA")
	# the dialog's "Unduh template": every column recognised, and its hint row, defaults and sample sheet are no data
	with open(frappe.get_app_path("bpt", "public", "berkas", "Template-Import-SPA-LO.xlsx"), "rb") as f:
		k, isi = _pisah_kepala(_baca_berkas(base64.b64encode(f.read()).decode(), "template.xlsx"))
	assert _peta(k, None) == {f: i for i, f in enumerate(KOLOM_IMPOR)} and not isi, (k[:8], isi)
	# xlsx: real date cells; a draft is cancelled like a cloud one
	wb = openpyxl.Workbook()
	wb.active.append(["Nomor Dokumen", "Perusahaan", "Tanggal"])
	wb.active.append(["IMP/X/9", "", kini.date()])
	berkas = io.BytesIO()
	wb.save(berkas)
	x = base64.b64encode(berkas.getvalue()).decode()
	assert sebagai(mor, impor_pratinjau, a, x, "mysap.xlsx")["jumlah"]["belum_lengkap"] == 1
	assert sebagai(mor, impor, a, x, "mysap.xlsx")["belum_lengkap"] == 1
	dx = frappe.db.get_value(DT, {"spbe": a, "number": "IMP/X/9"}, ["name", "valid_from"], as_dict=True)
	assert dx.valid_from and not frappe.db.get_value(DT, dx.name, "valid_to"), dx
	# the untyped draft holds its number against Buat too
	assert "sudah ada" in ditolak(
		adm, buat, spbe=b, type="LO", number="imp/x/9", company_id=master[b][0], product="LPG_3KG",
		valid_from=str(kini), valid_to=str(add_days(kini, 1)),
	)
	sebagai(mor, batal, dx.name, "salah berkas")
	assert frappe.db.get_value(DT, dx.name, "status") == "CANCELLED"
	# refusals: who, where, the file's size and rows, an old .xls
	for u in (pert, pemilik, operator):
		ditolak(u, impor_pratinjau, a, csv_, "x.csv", jenis=frappe.PermissionError)
		ditolak(u, impor, a, csv_, "x.csv", jenis=frappe.PermissionError)
	ditolak(mor, impor, b, csv_, "x.csv", jenis=frappe.PermissionError)  # another MOR's SPBE
	assert "terlalu besar" in ditolak(mor, impor, a, "A" * (IMPOR_BYTE * 2), "x.csv")
	assert "Maksimal" in ditolak(mor, impor, a, b64("\n".join([kepala] + [f"N{i};LO" for i in range(IMPOR_BARIS + 1)])), "x.csv")
	assert ".xls" in ditolak(mor, impor, a, base64.b64encode(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64).decode(), "x.xls")
	assert "Berkas tidak valid" in ditolak(mor, impor, a, "bukan base64!", "x.csv")
	# the hourly cap is per user
	kunci = frappe.cache.make_key(f"bpt_impor_spa_lo:{mor}")
	while frappe.cache.incr(kunci) < IMPOR_PER_JAM:
		pass
	assert "per jam" in ditolak(mor, impor_pratinjau, a, csv_, "x.csv")
	frappe.cache.delete_value(kunci)


def _uji_simulasi(a, b, sebagai, ditolak, adm, mor, pert, pemilik, operator):
	"""Simulasi mySAP: who, which SPBE, the counts, what it stores and what the gate is sent."""
	global SIMULASI_SPBE
	sim = simulasi
	frappe.cache.delete_value([frappe.cache.make_key(f"bpt_simulasi_mysap:{u}") for u in (adm, mor)])
	asli = SIMULASI_SPBE
	assert asli == ("UJBS",), asli  # the shipped list: widen it only on purpose
	SIMULASI_SPBE = ()
	try:
		assert not sebagai(adm, daftar)["bisa_simulasi"]
		assert "tidak dibuka" in ditolak(adm, sim, a, {"LO": 1})
		SIMULASI_SPBE = (a, b)
		assert [x["name"] for x in sebagai(mor, daftar)["bisa_simulasi"]] == [a], "mor3 is offered only its own MOR's"
		assert [x["name"] for x in sebagai(adm, daftar)["bisa_simulasi"]] == [a, b]
		for u in (pert, pemilik, operator):
			assert not sebagai(u, daftar)["bisa_simulasi"], u
			ditolak(u, sim, a, {"LO": 1}, jenis=frappe.PermissionError)
		ditolak(mor, sim, b, {"LO": 1}, jenis=frappe.PermissionError)  # another MOR's SPBE
		for salah in ({}, {"LO": 0, "SPA": 0}, {"LO": SIMULASI_MAKS + 1}, {"DO": 1}, {"LO": True}, {"LO": -1}, {"LO": "2"}, "x", [1]):
			assert "paling sedikit" in ditolak(adm, sim, a, salah), salah
		sebelum = set(frappe.get_all(DT, {"spbe": a}, pluck="name"))
		assert sebagai(mor, sim, a, json.dumps({"SPA": 2, "LO": 3})) == {"dibuat": 5}
		baru = frappe.get_all(
			DT, {"spbe": a, "name": ("not in", list(sebelum))},
			["name", "type", "number", "sumber", "status", "uom", "qty", "vehicle_id", "plate", "dibuat_oleh", "product", "company_id"],
		)
		assert sorted(x.type for x in baru) == ["LO", "LO", "LO", "SPA", "SPA"], baru
		for x in baru:
			assert x.sumber == SIMULASI and x.status == "OPEN" and x.number.startswith(f"SIM/{x.type}/"), x
			assert x.dibuat_oleh.startswith(f"{SIMULASI} (") and x.company_id, x
			assert frappe.db.get_value("Perusahaan SPBE", x.company_id, "mor") == "MOR 3", x
			if x.type == "SPA":
				assert x.uom == "KG" and x.product == "LPG_BULK" and x.vehicle_id and x.plate, x
			else:
				assert x.uom == "CYL" and x.product != "LPG_BULK" and x.qty == int(x.qty) > 0, x
		# the gate gets a cloud document, its maker saying it is simulated
		d = frappe.db.get_value(DT, baru[0].name, list(spbe_mod.KOLOM_TARIK), as_dict=True)
		w = spbe_mod._item(d, {})
		assert w["source"] == "CLOUD" and w["created_by_name"].startswith(SIMULASI) and w["reason"] is None, w
		assert {x.name for x in sebagai(pert, daftar, sumber=SIMULASI)["baris"]} >= {x.name for x in baru}
		# cancelled like a cloud one
		sebagai(mor, batal, baru[0].name, "simulasi selesai")
		assert frappe.db.get_value(DT, baru[0].name, "status") == "CANCELLED"
		# no master vehicle at MOR 1's b: an SPA is refused, nothing made
		for k in frappe.get_all("Kendaraan SPBE", {"mor": "MOR 1"}, pluck="name"):
			kd = frappe.get_doc("Kendaraan SPBE", k)
			kd.status = "BLOCKED"
			kd.save(ignore_permissions=True)
		n = frappe.db.count(DT)
		assert "butuh kendaraan" in ditolak(adm, sim, b, {"SPA": 1})
		assert frappe.db.count(DT) == n
		assert sebagai(adm, sim, b, {"LO": 1}) == {"dibuat": 1}  # an LO goes without a vehicle
		assert not frappe.db.get_value(DT, {"spbe": b, "sumber": SIMULASI}, "vehicle_id")
		from bpt.replikasi import konfig_uji

		with konfig_uji(bpt_mode="salinan"):
			ditolak(adm, sim, a, {"LO": 1}, jenis=Exception)
		# the hourly cap is per user: mor3 at its cap is refused, Administrator still passes
		kunci = frappe.cache.make_key(f"bpt_simulasi_mysap:{mor}")
		while frappe.cache.incr(kunci) < SIMULASI_PER_JAM:
			pass
		assert "Batas" in ditolak(mor, sim, a, {"LO": 1})
		assert sebagai(adm, sim, a, {"LO": 1}) == {"dibuat": 1}
	finally:
		SIMULASI_SPBE = asli
		frappe.cache.delete_value([f"bpt_simulasi_mysap:{u}" for u in (adm, mor)])  # delete_value adds the key prefix itself


def _uji_aturan_gate(a, master, isi, sebagai, ditolak, pert):
	"""The gate skips an item outside its rules (qty numeric(14,3), dates 2000..2200, text without control
	characters), so the cloud never stores one; a row the gate deleted is neither cancelled nor edited (review and
	leak hunt 2026-12-16)."""
	spa = dict(type="SPA", product="LPG_BULK", vehicle_id=master[a][1])
	maks = str(spbe_mod.QTY_MAKS)
	assert "terlalu besar" in ditolak(pert, buat, **isi(a, number="SPA/QTY/1", **spa, qty="100000000000"))
	assert "terlalu besar" in ditolak(pert, buat, **isi(a, number="SPA/QTY/1", **spa, qty=1e12))
	assert "3 angka" in ditolak(pert, buat, **isi(a, number="SPA/QTY/1", **spa, qty="1.2345"))
	for salah in (True, "abc", "nan", "inf", [], -1):
		ditolak(pert, buat, **isi(a, number="SPA/QTY/1", **spa, qty=salah))
	q = sebagai(pert, buat, **isi(a, number="SPA/QTY/1", **spa, qty=maks))["name"]
	assert format(Decimal(str(frappe.db.get_value(DT, q, "qty"))), "f").startswith("99999999999.99"), "QTY_MAKS"
	assert "terlalu besar" in ditolak(pert, ubah, q, "salah ketik jumlah", qty="100000000000")
	assert "3 angka" in ditolak(pert, ubah, q, "salah ketik jumlah", qty="5.0001")
	# years outside 2001..2099 (the gate's 2000..2200 in UTC, minus the +07 edge)
	for dari_, sampai_ in (("2000-12-31 23:00:00", "2026-12-31 00:00:00"), ("2026-12-01 00:00:00", "2100-01-01 00:00:00")):
		assert "Tanggal harus antara" in ditolak(pert, buat, **isi(a, number="LO/TGL/1", valid_from=dari_, valid_to=sampai_))
	assert "Tanggal harus antara" in ditolak(pert, ubah, q, "perpanjang masa berlaku", valid_to="2100-01-01 00:00:00")
	# a NUL (or another control character) never reaches a stored number, reason or cancel reason
	for nomor in ("LO/NUL\x00/1", "LO/\x07/1"):
		assert "tidak diizinkan" in ditolak(pert, buat, **isi(a, number=nomor)), repr(nomor)
	assert "tidak diizinkan" in ditolak(pert, ubah, q, "salah ketik\x00 jumlah", qty=6000)
	assert "tidak diizinkan" in ditolak(pert, batal, q, "salah ketik\x00 nomor")
	# a row the gate deleted: as missing as an unknown one
	hapus = sebagai(pert, buat, **isi(a, number="LO/HAPUS/1"))["name"]
	d = frappe.get_doc(DT, hapus)
	d.deleted_at = now_datetime()
	d.save(ignore_permissions=True)
	ditolak(pert, batal, hapus, "salah ketik nomor", jenis=frappe.PermissionError)
	ditolak(pert, ubah, hapus, "salah ketik jumlah", qty=7, jenis=frappe.PermissionError)


def _uji_ubah(a, b, isi, sebagai, ditolak, pert, mor, pemilik, operator, master, spbe_mod, pusat):
	"""Task 2b: edit with a reason and the history, from the cloud and from a gate's `edited_*` fields."""
	from datetime import datetime, timedelta, timezone

	# the defaults (a stored site gets them from patch akses_dokumen_spbe_edit); the check judges them whatever is stored
	assert "dokumen_spbe_edit" in akses.BAWAAN[peran.PERTAMINA_MOR]
	for r in (peran.PERTAMINA, akses.akun.ADMIN, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE):
		assert "dokumen_spbe_edit" not in akses.BAWAAN[r], r
	baris = akses.baris()
	akses._tulis({r: baris[r] | ({"dokumen_spbe_edit"} if "dokumen_spbe_ubah" in akses.BAWAAN[r] else set()) for r in baris})
	try:
		assert not alasan_jelas("aaaaaaaaaa") and not alasan_jelas("a") and not alasan_jelas("aa")
		assert not alasan_jelas("  a   ") and not alasan_jelas("")
		assert alasan_jelas("ok") and alasan_jelas("salah") and alasan_jelas("  ab ab ab ab  ")
		e = sebagai(pert, buat, **isi(a, number="LO/CEK/E1", qty=560))["name"]
		for salah in ("aaaaaaaaaa", "a", "aa", "", None):
			ditolak(pert, ubah, e, salah, qty=600)
		ditolak(pert, ubah, e, "alasan <b> panjang", qty=600)
		assert "Tidak ada yang berubah" in ditolak(pert, ubah, e, "tidak jadi ubah apa-apa")
		assert "Tidak ada yang berubah" in ditolak(pert, ubah, e, "tidak jadi ubah apa-apa", qty=560)
		assert not frappe.db.exists("Riwayat Dokumen SPBE", {"dokumen": e}), "a refused edit left history"
		ditolak(pert, ubah, e, "salah ketik jumlah", qty=-5)
		ditolak(pert, ubah, e, "salah ketik jumlah", qty=10.5)  # tabung come whole
		ditolak(pert, ubah, e, "salah ketik jumlah", valid_to=str(add_days(now_datetime(), -1)))
		assert "Tanggal tidak valid" in ditolak(pert, ubah, e, "salah ketik jumlah", valid_from="bukan tanggal")
		ditolak(pert, ubah, e, "salah ketik jumlah", company_id=master[b][0])  # another MOR's company
		ditolak(pert, ubah, e, "salah ketik jumlah", vehicle_id=master[b][1])
		sebagai(pert, ubah, e, "salah ketik jumlah", qty=600)
		assert frappe.db.get_value(DT, e, "qty") == 600
		r = sebagai(pert, riwayat, e)
		assert len(r) == 1 and r[0]["perubahan"] == [{"field": "Jumlah", "lama": "560", "baru": "600"}], r
		assert r[0]["asal"] == "Cloud" and r[0]["alasan"] == "salah ketik jumlah" and r[0]["oleh"], r
		# a second edit: newest first, the company shown by its name and a date as the screens show it
		sebagai(pert, ubah, e, "perpanjang masa berlaku", valid_to=str(add_days(now_datetime(), 9)))
		r = sebagai(pert, riwayat, e)
		assert len(r) == 2 and r[0]["alasan"] == "perpanjang masa berlaku" and r[0]["perubahan"][0]["field"] == "Berlaku sampai", r
		assert all(x["lama"] and x["baru"] and "LPG" not in x["lama"] for y in r for x in y["perubahan"]), r
		# scope on the STORED row, and the same refusal for a missing row
		bb = sebagai(pert, buat, **isi(b, number="LO/CEK/E2"))["name"]
		ditolak(mor, ubah, bb, "salah ketik jumlah", qty=5, jenis=frappe.PermissionError)
		ditolak(pemilik, ubah, bb, "salah ketik jumlah", qty=5, jenis=frappe.PermissionError)
		ditolak(mor, ubah, str(uuid.uuid4()), "salah ketik jumlah", qty=5, jenis=frappe.PermissionError)
		ditolak(mor, riwayat, bb, jenis=frappe.PermissionError)
		ditolak(pemilik, ubah, e, "salah ketik lagi", qty=601, jenis=frappe.PermissionError)
		ditolak(pusat, ubah, e, "salah ketik lagi", qty=601, jenis=frappe.PermissionError)
		assert sebagai(mor, ubah, e, "salah ketik lagi", qty=601)["name"] == e, "the MOR edits its own MOR's"
		# the SPBE User reads the history, never edits
		assert len(sebagai(operator, riwayat, e)) == 3
		ditolak(operator, ubah, e, "salah ketik lagi", qty=7, jenis=frappe.PermissionError)
		assert sebagai(mor, daftar, spbe=a)["bisa_edit"] and not sebagai(operator, daftar, spbe=a)["bisa_edit"]
		# a gate-typed OPEN row may be fixed from the cloud too, and the history says so
		g = frappe.get_doc(
			{"doctype": DT, "name": str(uuid.uuid4()), "spbe": a, "type": "LO", "number": "LO/CEK/GE", "nomor_kunci": "LO:LO/CEK/GE",
			"status": "OPEN", "sumber": "Manual gate", "qty": 50, "uom": "CYL", "product": "LPG_3KG"}
		).insert(ignore_permissions=True)
		sebagai(pert, ubah, g.name, "gate salah ketik jumlah", qty=60)
		assert frappe.db.get_value(DT, g.name, "qty") == 60
		# the state refusals (Decision 12): in use names the plate and the time, consumed, cancelled
		c = frappe.get_doc(DT, e)
		c.status = "IN_USE"
		c.save(ignore_permissions=True)
		frappe.get_doc(
			{"doctype": "Kunjungan SPBE", "name": str(uuid.uuid4()), "spbe": a, "document_id": e, "state": "IN_SITE",
			"plate": "B 7 XY", "gate_in_at": "2026-12-15 08:07:00", "flow": "RECEIVING"}
		).insert(ignore_permissions=True)
		m = ditolak(pert, ubah, e, "salah ketik lagi", qty=7)
		assert m == "Dokumen ini sedang dipakai truk B 7 XY di gate sejak 08:07. Tidak bisa dibatalkan atau diedit.", m
		assert ditolak(pert, batal, e, "alasan cukup panjang") == m
		c.reload()
		c.status = "CONSUMED"
		c.save(ignore_permissions=True)
		assert ditolak(pert, ubah, e, "salah ketik lagi", qty=7) == "Dokumen ini sudah selesai dipakai."
		assert ditolak(pert, batal, e, "alasan cukup panjang") == "Dokumen ini sudah selesai dipakai."
		x = sebagai(pert, buat, **isi(a, number="LO/CEK/E3"))["name"]
		sebagai(pert, batal, x, "salah ketik nomor")
		assert ditolak(pert, ubah, x, "salah ketik lagi", qty=7) == "Dokumen ini sudah dibatalkan."
		assert "Hanya dokumen buatan BPT Auto" in ditolak(pert, batal, g.name, "alasan cukup panjang")
		# the switch: the MOR's editing off, still reading history
		baris2 = akses.baris()
		akses._tulis({**baris2, peran.PERTAMINA_MOR: baris2[peran.PERTAMINA_MOR] - {"dokumen_spbe_edit"}})
		ditolak(mor, ubah, e, "salah ketik jumlah", qty=5, jenis=frappe.PermissionError)
		assert sebagai(mor, riwayat, e)
		akses._tulis(baris2)
		# Riwayat Dokumen SPBE: no Desk save or delete, and no other role reads it
		nama = frappe.get_all("Riwayat Dokumen SPBE", {"dokumen": e}, pluck="name")[0]
		assert uuid.UUID(nama).version == 7, nama
		for fn in (lambda: frappe.get_doc("Riwayat Dokumen SPBE", nama).save(), lambda: frappe.delete_doc("Riwayat Dokumen SPBE", nama, force=1)):
			try:
				fn()
			except frappe.PermissionError:
				frappe.clear_messages()
			else:
				raise AssertionError("a history row was changed from Desk")
		assert not frappe.has_permission("Riwayat Dokumen SPBE", "read", user=pusat)
		# review fixes: vehicle and company edits, the SPA keeps its vehicle, stored dates, odd states, the copy
		sp = sebagai(pert, buat, **isi(a, number="SPA/CEK/E9", type="SPA", product="LPG_BULK", vehicle_id=master[a][1], qty=5000))["name"]
		assert sebagai(pert, detail, sp) == {"spbe": a, "company_id": master[a][0], "vehicle_id": master[a][1]}
		ditolak(mor, detail, bb, jenis=frappe.PermissionError)
		assert "SPA harus menyebut kendaraan." in ditolak(pert, ubah, sp, "kendaraan salah dihapus", vehicle_id="")
		pt2 = frappe.get_doc(
			{"doctype": "Perusahaan SPBE", "name": str(uuid.uuid4()), "spbe": a, "mor": frappe.db.get_value("SPBE", a, "mor"), "code": "P2-A", "nama": f"PT Uji {a}", "kind": "TRANSPORTER"}
		).insert(ignore_permissions=True)
		assert "Kendaraan tidak ada" in ditolak(pert, ubah, sp, "ganti perusahaan saja", company_id=pt2.name)  # its vehicle is the old PT's
		lo = sebagai(pert, buat, **isi(a, number="LO/CEK/E7"))["name"]
		sebagai(pert, ubah, lo, "tambah kendaraan lupa", vehicle_id=master[a][1])
		assert frappe.db.get_value(DT, lo, "plate") == f"B 1 {a[-1]}"
		assert sebagai(pert, riwayat, lo)[0]["perubahan"] == [{"field": "Plat", "lama": "-", "baru": f"B 1 {a[-1]}"}]
		sebagai(pert, ubah, lo, "kendaraan salah dipilih", vehicle_id="")
		row = frappe.db.get_value(DT, lo, ["vehicle_id", "plate"])
		assert not row[0] and not row[1], row
		assert sebagai(pert, riwayat, lo)[0]["perubahan"] == [{"field": "Plat", "lama": f"B 1 {a[-1]}", "baru": "-"}]
		sebagai(pert, ubah, lo, "tambah kendaraan lagi", vehicle_id=master[a][1])
		assert "Kendaraan tidak ada" in ditolak(pert, ubah, lo, "ganti perusahaan saja", company_id=pt2.name)
		sebagai(pert, ubah, lo, "ganti perusahaan dan lepas", company_id=pt2.name, vehicle_id="")
		assert sebagai(pert, riwayat, lo)[0]["perubahan"] == [
			{"field": "Perusahaan", "lama": f"PT Uji {a} (P-{a})", "baru": f"PT Uji {a} (P2-A)"},
			{"field": "Plat", "lama": f"B 1 {a[-1]}", "baru": "-"},
		]
		assert frappe.db.get_value(DT, lo, "company_id") == pt2.name
		# a stored row with no validity dates: both dates or neither
		assert "keduanya" in ditolak(pert, ubah, g.name, "tanggal diisi satu saja", valid_to=str(add_days(now_datetime(), 3)))
		sebagai(pert, ubah, g.name, "tanggal diisi keduanya", valid_from=str(now_datetime()), valid_to=str(add_days(now_datetime(), 3)))
		# in use with no open visit
		iu = sebagai(pert, buat, **isi(a, number="LO/CEK/E8"))["name"]
		c2 = frappe.get_doc(DT, iu)
		c2.status = "IN_USE"
		c2.save(ignore_permissions=True)
		assert ditolak(pert, ubah, iu, "salah ketik lagi", qty=7) == "Dokumen sedang dipakai truk lain dan tidak bisa diubah."
		# the history is a central thing: the copy answers a clear refusal
		from bpt.replikasi import konfig_uji

		with konfig_uji(bpt_mode="salinan"):
			assert "hanya ada di BPT Auto" in ditolak(pert, riwayat, e)
		# the gate's edit: `edited_*` on a dokumen item adds a Gate row (also when the item loses the race), once
		jaga = frappe._dict(id="cek", user="cek", spbe=a, harian=10**6)
		dasar = datetime.now(UTC) - timedelta(minutes=5)
		z = lambda s: (dasar + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
		gid = str(uuid.uuid4())
		urut = iter(range(900000, 900100))

		def item(upd, edit=None, qty="100", seq=None, id=None, eid=None):
			d = {
				"id": id or gid, "created_at": z(0), "updated_at": z(upd), "deleted_at": None, "type": "LO", "number": "LO/CEK/G9",
				"company_id": str(uuid.uuid4()), "vehicle_id": None, "qty": qty, "uom": "CYL", "product": "LPG_3KG",
				"valid_from": z(0), "valid_to": z(86400), "status": "OPEN", "erp_ref": None, "company_code": "TRP-9",
				"company_name": "PT Gate Uji", "plate": None,
			}
			if edit:
				d.update(edited_at=z(edit), edited_by_name="Budi Gate", edit_reason="Salah ketik jumlah")
			if eid:
				d["edit_id"] = eid
			k, alasan = spbe_mod.periksa_kejadian({"event_id": str(uuid.uuid4()), "seq": seq or next(urut), "jenis": "dokumen", "data": d})
			assert not alasan, alasan
			return k

		def hist():
			return frappe.get_all("Riwayat Dokumen SPBE", {"dokumen": gid, "asal": "Gate"}, ["oleh", "alasan", "perubahan", "waktu"], order_by="waktu asc")

		assert spbe_mod._tulis(jaga, item(10)) == "baru" and not hist()
		assert not frappe.db.get_value(DT, gid, "diubah_di_gate")
		kesatu = item(20, edit=15, qty="150")
		assert spbe_mod._tulis(jaga, kesatu) == "baru"
		h = hist()
		assert len(h) == 1 and h[0].oleh == "Budi Gate" and h[0].alasan == "Salah ketik jumlah", h
		assert json.loads(h[0].perubahan) == [{"field": "Jumlah", "lama": "100", "baru": "150"}], h
		assert frappe.db.get_value(DT, gid, ["qty", "diubah_di_gate"]) == (150, 1)
		assert spbe_mod._tulis(jaga, kesatu) == "sudah" and len(hist()) == 1, "the same item twice added a row"
		ulang = item(25, edit=15, qty="150")
		assert spbe_mod._tulis(jaga, ulang) == "baru" and len(hist()) == 1, "the same edit under a newer seq added a row"
		kalah = item(12, edit=30, qty="175")  # older updated_at, newer edited_at: loses the race, stays recorded
		assert spbe_mod._tulis(jaga, kalah) == "sudah"
		h = hist()
		assert len(h) == 2 and json.loads(h[1].perubahan) == [{"field": "Jumlah", "lama": "150", "baru": "175"}], h
		assert frappe.db.get_value(DT, gid, "qty") == 150, "a losing edit changed the row"
		# an edit on a row that is no longer OPEN is not recorded (a cancelled cloud row here)
		assert spbe_mod._tulis(jaga, item(5, edit=40, qty="9", id=x)) == "sudah"
		assert not frappe.db.exists("Riwayat Dokumen SPBE", {"dokumen": x, "asal": "Gate"}), "a gate edit on a cancelled row was recorded"
		# the gate's fields are never stored on the document itself
		assert not any(f.startswith("edit") for f in frappe.get_meta(DT).get_valid_columns())
		# the cloud shows it, newest first
		assert [x["asal"] for x in sebagai(pert, riwayat, gid)] == ["Gate", "Gate"]
		# `edit_id` (E2E B1): the history row takes the gate's own id, so a resent payload adds none and the pull hands
		# the gate back the id it already holds; without one a uuid7 as before (the rows above)
		assert all(uuid.UUID(r).version == 7 for r in frappe.get_all("Riwayat Dokumen SPBE", {"dokumen": gid}, pluck="name"))
		gid = str(uuid.uuid4())  # hist() follows the new document
		e1, e2 = str(uuid.uuid4()), str(uuid.uuid4())
		assert spbe_mod._tulis(jaga, item(10, edit=5, eid=e1)) == "baru"
		assert frappe.db.get_value("Riwayat Dokumen SPBE", e1, "dokumen") == gid, "the new row's history is not named by edit_id"
		assert spbe_mod._tulis(jaga, item(20, edit=15, qty="120", eid=e1)) == "baru" and len(hist()) == 1, (
			"a resent edit_id added a row"
		)
		assert spbe_mod._tulis(jaga, item(30, edit=25, qty="130", eid=e2)) == "baru"
		assert sorted(frappe.get_all("Riwayat Dokumen SPBE", {"dokumen": gid}, pluck="name")) == sorted([e1, e2])
		# another document's edit_id: refused whole, neither a new document nor a history row
		asing = str(uuid.uuid4())
		assert spbe_mod._terapkan(jaga, item(10, edit=5, id=asing, eid=e1)) == ("tolak", "edit_id-lain")
		assert not frappe.db.exists(DT, asing) and frappe.db.get_value("Riwayat Dokumen SPBE", e1, "dokumen") == gid
		assert spbe_mod._terapkan(jaga, item(40, edit=35, eid=e1, id=x)) == ("tolak", "edit_id-lain")
		# a bad edit_id is refused at the check
		assert spbe_mod.SPEK["dokumen"]["edit_id"] == (("id",), False)
		for buruk in (e1.upper(), "bukan-uuid", 7):
			try:
				spbe_mod._nilai("edit_id", buruk, ("id",))
				raise AssertionError(f"edit_id {buruk!r} passed")
			except spbe_mod._Tolak as t:
				assert t.kode == "edit_id-tipe", t.kode
	finally:
		akses.lupa()


def _check_paralel() -> str:
	"""`bench --site bpt.localhost execute bpt.dokumen_spbe._check_paralel`: the stale-snapshot race. MariaDB reads at
	REPEATABLE READ, so a request whose snapshot opened before another user's commit cannot see that commit with a plain
	SELECT, even after it holds the number's lock. The "first tab" is a second connection that commits a live row with
	number N after this connection's snapshot is open: `buat` with N must refuse, and `spbe.tandai_bentrok` must still see
	the row and flag the clash. Commits through the second connection only (two throwaway rows, deleted in `finally`),
	so it runs on a standalone (tunggal) site with an empty Log Replikasi, like `bengkel._check_paralel`."""
	from bpt import perangkat, utils
	from bpt.replikasi import log

	assert (frappe.conf.get("bpt_mode") or "tunggal") == "tunggal" and not frappe.db.count("Log Replikasi"), (
		"Log Replikasi has rows or the site is not tunggal: look before running the check"
	)
	assert not frappe.db.exists("SPBE", "CEK-P"), "SPBE CEK-P exists: delete the leftover test row"
	utils.relax_snapshot_isolation()  # as every real request does
	lain = [str(uuid.uuid4()), str(uuid.uuid4())]
	db2 = log._koneksi_kedua()
	db2.sql("set session innodb_snapshot_isolation = OFF")
	try:
		with perangkat._tanpa_commit():
			frappe.set_user("Administrator")
			b_doc = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-P", "nama_spbe": "SPBE Uji CEK-P", "mor": "MOR 3"})
			b_doc.flags.tanpa_lokasi = True
			b_doc.insert(ignore_permissions=True)
			pt = frappe.get_doc(
				{"doctype": "Perusahaan SPBE", "name": str(uuid.uuid4()), "spbe": "CEK-P", "mor": "MOR 3", "code": "P-P", "nama": "PT Uji P", "kind": "TRANSPORTER"}
			).insert(ignore_permissions=True)
			frappe.db.count(DT)  # this transaction's read view opens here
			for nama, nomor in zip(lain, ("LO/PAR/1", "LO/PAR/2")):
				db2.sql(
					"insert into `tabDokumen SPBE` (name, creation, modified, modified_by, owner, docstatus, idx, spbe, type, "
					"number, nomor_kunci, status, sumber) values (%s, now(6), now(6), 'Administrator', 'Administrator', 0, 0, "
					"'CEK-Q', 'LO', %s, %s, 'OPEN', 'Manual gate')",
					(nama, nomor, f"LO:{nomor}"),
				)
			db2.commit()
			kini = now_datetime()
			isi = dict(
				spbe="CEK-P", type="LO", number="lo/par/1", company_id=pt.name, product="LPG_3KG", qty=10,
				valid_from=str(kini), valid_to=str(add_days(kini, 1)),
			)
			try:
				buat(**isi)
			except frappe.ValidationError as e:
				frappe.clear_messages()
				assert "sudah ada" in str(e), e
			else:
				raise AssertionError("buat made a second row with a number another connection had committed")
			assert not frappe.db.exists(DT, {"spbe": "CEK-P"}), "a refused buat left a row"
			# the same race through the gate's path: the clash is found, not missed
			baru = str(uuid.uuid4())
			frappe.get_doc(
				{"doctype": DT, "name": baru, "spbe": "CEK-P", "type": "LO", "number": "LO/PAR/2", "status": "OPEN", "sumber": "Manual gate"}
			).insert(ignore_permissions=True)
			assert spbe_mod.tandai_bentrok(baru) == lain[1], "tandai_bentrok missed a row committed after its snapshot"
			assert frappe.db.get_value(DT, baru, "bentrok_dengan") == lain[1], "the newer row was not marked"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for nama in lain:
			db2.sql("delete from `tabDokumen SPBE` where name = %s", nama)
		db2.commit()
		db2.close()
		frappe.local.message_log = []
	return "ok"
