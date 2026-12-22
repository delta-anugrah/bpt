"""SPA/LO issued in the cloud (page "Dokumen SPA/LO", Abel 2026-12-15; plan 2026-12-15-spa-lo-dari-cloud).

Pertamina, a MOR user or an SPBE's owner lists, and only the SPBE's MOR (or a System Manager) creates, edits and
cancels (Abel 2026-12-16), the Dokumen SPBE rows the SPBE gate checks a
truck against. These are Desk methods for a person; the PC's own door is `bpt.spbe.kirim` (kept apart: that is a
device contract). A write here is judged twice: the feature switch (`akses.wajib`, Setelan Akses) and the SPBE's scope
(`peran.lingkup_spbe`), on the STORED row for a cancel (the `peran.tersimpan` lesson: never on what the client sends).
Creating and cancelling are refused on the read-only copy (mode salinan); the rows are replicated like any other
(a document save, so the change log follows). A number clash across SPBEs is refused here and only flagged, never
refused, when it comes from a gate (`spbe.tandai_bentrok`, decision 6)."""

import json
import random
import uuid
from decimal import Decimal, InvalidOperation

import frappe
from frappe.utils import add_days, get_datetime, getdate, now_datetime

from bpt import akses, peran, replikasi, retest
from bpt import spbe as spbe_mod

DT = "Dokumen SPBE"
HALAMAN = 100
JENIS = ("SPA", "LO")
STATUS = ("OPEN", "IN_USE", "CONSUMED", "CANCELLED")
SIMULASI = "Simulasi mySAP"  # a cloud-made origin: the gate gets it as CLOUD (spbe._item)
SUMBER = ("Cloud", "Manual gate", SIMULASI)
# the SPBEs Simulasi mySAP may fill: a simulated SPA/LO is a real pass at the gate, so test SPBEs only; empty it before
# go-live and remove the feature once mySAP is connected (Abel 2026-12-21)
SIMULASI_SPBE = ("UJBS",)
SIMULASI_MAKS = 10  # per type, per press
SIMULASI_PER_JAM = 30  # presses per user per hour
PRODUK = ("LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG")
HIDUP = {"deleted_at": ("is", "not set")}
KOLOM = (
	"name", "type", "number", "spbe", "company_name", "plate", "product", "qty", "uom", "status", "sumber", "dibuat_oleh",
	"alasan", "cek_cloud", "bentrok_dengan", "valid_from", "valid_to", "alasan_batal", "diubah_di_gate",
)  # label fields only: never `company_id` or `vehicle_id`
TOLAK = "Tidak diizinkan."
ALASAN_EDIT_MIN = 2  # the same rule runs on the gate (Task 8)
RIWAYAT_MAKS = 100
TAHUN = (2001, 2099)  # a validity date's years (`_waktu`)


def _jaga_mode() -> None:
	if replikasi.mode() not in ("tunggal", "sumber"):
		frappe.throw("Dokumen SPA/LO hanya bisa diubah di server pusat.", frappe.PermissionError)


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


def _boleh_tulis(kode, admin: bool = True) -> bool:
	"""A write is judged by the MOR alone: a user holding Pertamina beside Pertamina MOR (a hand-made mix) would read
	every SPBE through `lingkup_spbe`, but writes only at its own MOR's (leak hunt 2026-12-16). An Admin SPBE writes
	at its own gate rows only (`peran.gerbang_admin`, Abel 2026-12-22); `admin=False` (Simulasi mySAP) leaves it out."""
	user = frappe.session.user
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or "System Manager" in roles:
		return _spbe_boleh(kode)
	if not _spbe_boleh(kode):
		return False
	mor = (frappe.db.get_value("User", user, "bpt_mor") or "") if peran.PERTAMINA_MOR in roles else ""
	if mor in {f"MOR {n}" for n in peran.MOR} and frappe.db.get_value("SPBE", kode, "mor") == mor:
		return True
	return admin and kode in peran.gerbang_admin(user)


def _mor(spbe: str) -> str:
	return frappe.db.get_value("SPBE", spbe, "mor") or ""


def _wajib_spbe(kode, tulis: bool = False, admin: bool = True) -> None:
	if not (_boleh_tulis(kode, admin) if tulis else _spbe_boleh(kode)):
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
		"Perusahaan SPBE", filters={"mor": mor, "status": ("!=", "INACTIVE"), **HIDUP}, fields=["name", "nama", "code"],
		order_by="nama asc", limit_page_length=0,
	)
	kendaraan = frappe.get_list(
		"Kendaraan SPBE", filters={"mor": mor, "status": ("!=", "BLOCKED"), **HIDUP}, fields=["name", "plate_display", "company_id"],
		order_by="plate_display asc", limit_page_length=0,
	)
	return {"perusahaan": perusahaan, "kendaraan": kendaraan}


@frappe.whitelist(methods=["POST"])
def daftar(spbe=None, jenis=None, status=None, sumber=None, bentrok=0, dari=None, sampai=None, mulai=0) -> dict:
	"""SPA/LO rows, newest first, 100 a page. Scope is `frappe.get_list` (`peran.kondisi_data_spbe`)."""
	akses.wajib("dokumen_spbe")
	filter_ = [[DT, "type", "in", JENIS], [DT, "deleted_at", "is", "not set"]]
	for kolom, nilai, sah in (("type", jenis, JENIS), ("status", status, STATUS), ("sumber", sumber, SUMBER)):
		if nilai not in (None, ""):
			if nilai not in sah:
				frappe.throw("Filter tidak dikenal.")
			filter_.append([DT, kolom, "=", nilai])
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
		DT, filters=filter_, fields=list(KOLOM), order_by="creation desc, name desc",
		limit_start=mulai, limit_page_length=HALAMAN + 1,
	)
	ada_lagi = len(baris) > HALAMAN
	baris = baris[:HALAMAN]
	nama = {s.name: s.nama_spbe for s in frappe.get_list("SPBE", fields=["name", "nama_spbe"], limit_page_length=0)}
	for b in baris:
		b["spbe_nama"] = nama.get(b.spbe, b.spbe)
	# whether the page offers Buat and Batalkan (the server refuses them anyway): the switch on and not the read-only copy
	cloud = replikasi.mode() in ("tunggal", "sumber")
	return {
		"baris": baris, "ada_lagi": ada_lagi, "bisa_ubah": bool(cloud and akses._lolos("dokumen_spbe_ubah")),
		"bisa_edit": bool(cloud and akses._lolos("dokumen_spbe_edit")), "bisa_simulasi": _simulasi_spbe(),
	}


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
		"Perusahaan SPBE", {"name": company_id if isinstance(company_id, str) else "", "mor": _mor(spbe), **HIDUP}, ["nama", "code"],
		as_dict=True,
	)
	if not pt:
		frappe.throw("Perusahaan tidak ada di MOR SPBE ini.")
	plat = None
	if vehicle_id:
		kend = frappe.db.get_value(
			"Kendaraan SPBE",
			{"name": vehicle_id if isinstance(vehicle_id, str) else "", "mor": _mor(spbe), "company_id": company_id, **HIDUP},
			"plate_display",
		)
		if not kend:
			frappe.throw("Kendaraan tidak ada di MOR dan perusahaan ini.")
		plat = kend
	nama_dok = _simpan_baru(spbe, type, number, company_id, pt, vehicle_id, plat, product, qty, uom, dari, sampai, "Cloud", _oleh())
	spbe_mod.audit(hasil="ok", aksi="buat-cloud", user=frappe.session.user, spbe=spbe, jenis=type, dokumen=nama_dok)
	return {"name": nama_dok}


def _oleh() -> str:
	return frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user


def _simpan_baru(spbe, type, number, company_id, pt, vehicle_id, plat, product, qty, uom, dari, sampai, sumber, oleh) -> str:
	"""Insert one checked OPEN SPA/LO under its number's lock and commit; a number live anywhere is refused."""
	kunci = spbe_mod.nomor_kunci(type, number)
	kini = now_datetime()
	nama_dok = str(uuid.uuid7())
	try:
		with spbe_mod.kunci_dokumen(kunci):  # held through the commit: another creator must see this row
			# a locking read: it sees the latest committed rows, while a plain SELECT sees this request's older snapshot
			# (REPEATABLE READ) and would miss a row another user committed while we waited for the lock
			ada = frappe.db.sql(
				"select spbe, status from `tabDokumen SPBE` where nomor_kunci = %s and status != 'CANCELLED' "
				"and deleted_at is null limit 1 for update",
				kunci, as_dict=True,
			)
			if ada:
				di = frappe.db.get_value("SPBE", ada[0].spbe, "nama_spbe") or ada[0].spbe
				frappe.throw(f"Nomor {type} {number} sudah ada di {di} (status {_label(ada[0].status)}). Dokumen tidak dibuat.")
			frappe.get_doc(
				{
					"doctype": DT, "spbe": spbe, "seq": 0, "created_at": kini, "updated_at": kini, "type": type,
					"number": number, "company_id": company_id, "company_code": pt.code, "company_name": pt.nama,
					"vehicle_id": vehicle_id or None, "plate": plat, "product": product, "qty": qty, "uom": uom,
					"valid_from": dari, "valid_to": sampai, "status": "OPEN", "sumber": sumber,
					"cek_cloud": "Sudah dicek", "dibuat_oleh": oleh,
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
	_wajib_spbe(spbe, tulis=True, admin=False)  # never an Admin SPBE: a simulated SPA is a real pass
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
		frappe.throw("Belum ada kendaraan aktif di Master SPBE MOR ini. SPA butuh kendaraan.")
	if not pt:
		frappe.throw("Belum ada perusahaan aktif di Master SPBE MOR ini.")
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
		DT, {"name": name, "deleted_at": ("is", "not set")}, ["name", "spbe", "sumber", "status", "type"], as_dict=True,
		for_update=True,
	)
	if not ada:
		frappe.throw(TOLAK, frappe.PermissionError)
	_wajib_spbe(ada.spbe, tulis=True)
	if ada.type in JENIS:
		_tolak_status(ada)
	if ada.sumber not in ("Cloud", SIMULASI) or ada.status != "OPEN" or ada.type not in JENIS:
		frappe.throw("Hanya dokumen buatan cloud yang masih Terbuka yang bisa dibatalkan.")
	alasan = _teks("Alasan pembatalan", alasan, ALASAN_EDIT_MIN, 300)
	doc = frappe.get_doc(DT, name)
	doc.status, doc.alasan_batal, doc.updated_at = "CANCELLED", alasan, now_datetime()
	doc.save(ignore_permissions=True)
	spbe_mod.tandai_bentrok(name)  # a row that clashed with this one is no longer marked
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="batal-cloud", user=frappe.session.user, spbe=ada.spbe, jenis=ada.type, dokumen=name)
	return {"name": name}


@frappe.whitelist(methods=["POST"])
def ubah(name, alasan, company_id=None, vehicle_id=None, qty=None, valid_from=None, valid_to=None) -> dict:
	"""Edit an OPEN SPA/LO (a cloud one or one a gate keeper typed) with a reason; every change is a history row.
	Only what is sent changes. Scope is judged on the STORED row, the state on a locking read inside the number's lock."""
	akses.wajib("dokumen_spbe_edit")
	_jaga_mode()
	if not isinstance(name, str) or not name:
		frappe.throw(TOLAK, frappe.PermissionError)
	awal = frappe.db.get_value(DT, name, ["spbe", "nomor_kunci"], as_dict=True)  # neither ever changes
	if not awal:
		frappe.throw(TOLAK, frappe.PermissionError)
	_wajib_spbe(awal.spbe, tulis=True)
	if not alasan_jelas(alasan):
		frappe.throw(f"Alasan harus minimal {ALASAN_EDIT_MIN} karakter dan bukan satu huruf yang diulang.")
	alasan = _teks("Alasan", alasan, ALASAN_EDIT_MIN, 500)
	try:
		with spbe_mod.kunci_dokumen(awal.nomor_kunci or name):
			ada = frappe.db.get_value(
				DT, {"name": name, "deleted_at": ("is", "not set")}, ["name", "status", "type"], as_dict=True,
				for_update=True,
			)
			if not ada or ada.type not in JENIS:
				frappe.throw(TOLAK, frappe.PermissionError)
			_tolak_status(ada)
			doc = frappe.get_doc(DT, name, for_update=True)
			baru = {}
			if qty is not None:
				baru["qty"] = _jumlah(qty, doc.type)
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
			if vehicle_id is not None and not vehicle_id and doc.type == "SPA":
				frappe.throw("SPA harus menyebut kendaraan.")
			if company_id is not None:
				pt = frappe.db.get_value(
					"Perusahaan SPBE", {"name": company_id if isinstance(company_id, str) else "", "mor": _mor(doc.spbe), **HIDUP},
					["nama", "code"], as_dict=True,
				)
				if not pt:
					frappe.throw("Perusahaan tidak ada di MOR SPBE ini.")
				baru.update(company_name=pt.nama, company_id=company_id, company_code=pt.code)
			if kend_id and (company_id is not None or vehicle_id is not None):
				plat = frappe.db.get_value(
					"Kendaraan SPBE",
					{"name": kend_id if isinstance(kend_id, str) else "", "mor": _mor(doc.spbe), "company_id": pt_id, **HIDUP},
					"plate_display",
				)
				if not plat:
					frappe.throw("Kendaraan tidak ada di MOR dan perusahaan ini.")
				baru["plate"] = plat
			elif vehicle_id is not None and not kend_id:
				baru["plate"] = ""  # cleared: `selisih` sees "" (not None) and records "Plat: X -> -"
			lama = {f: doc.get(f) for f in (*spbe_mod.RIWAYAT_FIELD, "company_id", "company_code")}
			perubahan = spbe_mod.selisih(lama, baru)
			if not perubahan:
				frappe.throw("Tidak ada yang berubah.")
			for f in ("qty", "valid_from", "valid_to", "company_name", "company_id", "company_code"):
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
		frappe.throw("Riwayat hanya ada di server pusat.")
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
	assert frappe.db.get_value("SPBE", a, "nama_spbe") in m and "Terbuka" in m and "Dokumen tidak dibuat" in m, m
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
	d = sebagai(operator, daftar, spbe=a)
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
	assert set(sebagai(pert, pilihan, a)) == {"perusahaan", "kendaraan"}
	ditolak(mor, pilihan, b, jenis=frappe.PermissionError)
	_uji_ubah(a, b, isi, sebagai, ditolak, adm, mor, pemilik, operator, master, spbe_mod, pert)
	_uji_simulasi(a, b, sebagai, ditolak, adm, mor, pert, pemilik, operator)
	_uji_admin_spbe(a, b, tpm, isi, sebagai, ditolak)
	# Setelan Akses: the MOR's creating switched off; a stored "on" for Pertamina pusat is refused anyway
	baris = akses.baris()
	akses._tulis({
		**baris,
		peran.PERTAMINA_MOR: baris[peran.PERTAMINA_MOR] - {"dokumen_spbe_ubah"},
		peran.PERTAMINA: baris[peran.PERTAMINA] | {"dokumen_spbe_ubah"},
	})
	try:
		ditolak(mor, buat, **isi(a, number="LO/CEK/5"), jenis=frappe.PermissionError)
		ditolak(pert, buat, **isi(a, number="LO/CEK/5"), jenis=frappe.PermissionError)
		assert sebagai(mor, daftar, spbe=a)["baris"], "MOR still lists"
	finally:
		akses.lupa()
	with contextlib.suppress(Exception):
		frappe.clear_messages()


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
	assert not akses.boleh("cctv", adm), "Admin SPBE got cctv (akses.TANPA_CAKUPAN)"
	r = sebagai(adm, buat, **isi(a, number="LO/CEK/ADM"))["name"]
	assert frappe.db.get_value(DT, r, ["spbe", "sumber"]) == (a, "Cloud"), "Admin SPBE's SPA/LO not at its SPBE"
	sebagai(adm, ubah, r, "jumlah tabung salah ketik", qty=7)
	assert frappe.db.get_value(DT, r, "qty") == 7, "Admin SPBE's edit not stored"
	sebagai(adm, batal, r, "salah ketik nomor")
	ditolak(adm, buat, **isi(b, number="LO/CEK/ADM2"), jenis=tolak)
	assert {x.spbe for x in sebagai(adm, daftar)["baris"]} <= {a}, "Admin SPBE lists another SPBE's documents"
	lama = SIMULASI_SPBE
	SIMULASI_SPBE = (a,)
	try:
		assert not sebagai(adm, daftar)["bisa_simulasi"], "Admin SPBE offered Simulasi mySAP"
		ditolak(adm, simulasi, a, json.dumps({"SPA": 0, "LO": 1}), jenis=tolak)
	finally:
		SIMULASI_SPBE = lama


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
		frappe.cache.delete_value([frappe.cache.make_key(f"bpt_simulasi_mysap:{u}") for u in (adm, mor)])


def _uji_aturan_gate(a, master, isi, sebagai, ditolak, pert):
	"""The gate skips an item outside its rules (qty numeric(14,3), dates 2000..2200, text without control
	characters), so the cloud never stores one; a row the gate deleted is neither cancelled nor edited (review and
	leak hunt 2026-12-16)."""
	akses._tulis({**akses.baris(), peran.PERTAMINA: akses.baris()[peran.PERTAMINA] | {"dokumen_spbe_edit"}})
	try:
		_uji_aturan_gate_isi(a, master, isi, sebagai, ditolak, pert)
	finally:
		akses.lupa()


def _uji_aturan_gate_isi(a, master, isi, sebagai, ditolak, pert):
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
		assert "Hanya dokumen buatan cloud" in ditolak(pert, batal, g.name, "alasan cukup panjang")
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
			assert "hanya ada di server pusat" in ditolak(pert, riwayat, e)
		# the gate's edit: `edited_*` on a dokumen item adds a Gate row (also when the item loses the race), once
		jaga = frappe._dict(id="cek", user="cek", spbe=a, harian=10**6)
		dasar = datetime.now(timezone.utc) - timedelta(minutes=5)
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
