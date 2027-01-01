"""Pantau SPBE: one SPBE's whole day on one page (design 2026-12-30-pantau-spbe-design.md), for our team and a
Pemantau SPBE on the SPBEs picked for it.

`_dasar` reads the sources of one SPBE-day, `_hari` turns them into the cards, the flags and the rows of the six tabs, and
`daftar` searches, sorts and pages those rows. Read only: nothing is stored. Vehicle figures are `kejadian`'s own.

No data is never shown as zero: a figure whose source is missing is None with the reason in `ket`. A check is a truck's
only by its visit, its attempt, or its lane, time and plate together; otherwise it is "Tidak tercatat", never guessed.
Never sent: what was typed in a failed sign-in, IP addresses, a tag's EPC, `baris_excel`, face scores. The flags and the
devices (card, tab, PC, their timeline rows) are our team's only (`_untuk`, Abel 2026-12-31)."""

import json
from bisect import bisect_left
from collections import Counter
from datetime import timedelta

import frappe
from frappe.utils import cint, get_datetime, getdate, now_datetime

from bpt import akses, cctv, ingatan, kejadian, peran, perangkat
from bpt.replikasi.akun import peran_user

BATAS = 120  # calls per user per minute, both methods together
SERING = "Terlalu sering memuat. Coba lagi sebentar lagi."
MAKS = 10000  # rows read per source: twice a day's cap of gate events (kejadian.BATAS_HARIAN)
PER = (10, 25, 50, 100)
SIMPAN_LOGIN = 90  # days Frappe keeps Activity Log
JENDELA = timedelta(minutes=15)  # a truck's checks happen at most this long before it passes
DEKAT = timedelta(minutes=2)  # a visit and a passing of the same plate this close are the same truck
SESUDAH = timedelta(seconds=60)  # and its barrier rows at most this long after
# the flags' thresholds (design 5)
IZIN_TRUK, IZIN_BAGIAN = 3, 0.2
PUTUS_MENIT = 15
TERTAHAN_MENIT = 60

BAGIAN = ("waktu", "periksa", "tanpa", "data", "pakai", "alat")
CEK = ("rfid", "plat_", "wajah", "dokumen", "palang")  # `plat` is the plate itself
HASIL = {
	"lolos": "Lolos", "gagal": "Gagal", "izin": "Diizinkan petugas", "lewati": "Dilewati", "rekaman": "Terbaca dari rekaman",
	"ragu": "Tidak pasti", "tidak": "Tidak dicek", "kosong": "Tidak tercatat",
}  # fmt: skip
# which check a hold code belongs to; any other code goes to the row's note
TAHAN = {
	"rfid": ("RFID_MISSING", "TAG_CHOICE"),
	"plat_": ("ANPR_MISS", "PLATE_RFID_MISMATCH"),
	"wajah": ("FACE_MISMATCH", "FACE_TIMEOUT", "LIVENESS_FAIL", "NO_ENROLLED_CREW", "CREW_SUBSTITUTE", "LICENSE_EXPIRED"),
	"dokumen": (
		"DOC_NOT_FOUND", "DOCUMENT_NOT_FOUND", "DOC_CONFLICT", "DOC_CANCELLED", "DOC_USED", "DOC_NOT_YET", "DOC_EXPIRED",
		"DOC_WRONG_TYPE", "DOC_WRONG_VEHICLE", "DOC_WRONG_COMPANY", "NO_DOCUMENT", "QTY_MISMATCH", "PRODUCT_MISMATCH",
	),
}  # fmt: skip
TAG_ASING = "Tag tidak terdaftar"
CEK_KODE = {kode: cek for cek, daftar in TAHAN.items() for kode in daftar}
JENIS = {
	"masuk": "Login", "data": "Data", "kendaraan": "Kendaraan", "periksa": "Pemeriksaan", "palang": "Palang",
	"alat": "Alat",
}  # fmt: skip
KEADAAN_ALAT = {"putus": "Putus", "pulih": "Sudah tersambung lagi", "aman": "Tidak ada catatan putus", "belum": "Tidak diketahui"}
DARURAT = ("HAND", "EMERGENCY")
MASTER = (("Perusahaan SPBE", "Perusahaan", "nama"), ("Kendaraan SPBE", "Kendaraan", "plate_display"), ("Awak SPBE", "AMT", "nama"))
# per tab: its sort keys (the first is the default), and its filters {name: row key}
URUT = {
	"waktu": ("at", "jenis", "teks", "oleh"),
	"periksa": ("at", "arah", "plat", "perusahaan", "amt", *CEK),
	"tanpa": ("at", "plat", "perusahaan", "arah", "cara"),
	"data": ("at", "jenis", "nama", "aksi", "oleh", "asal"),
	"pakai": ("akhir", "nama", "peran", "awal", "kali", "gagal", "data"),
	"alat": ("nama", "keadaan", "menit", "kali", "akhir"),
}
SARING = {
	"waktu": {"jenis": "jenis"}, "periksa": {"arah": "arah", "hasil": "hasil"}, "tanpa": {"cara": "kode_cara", "arah": "arah"},
	"data": {"jenis": "jenis", "aksi": "aksi", "asal": "asal"}, "pakai": {}, "alat": {},
}  # fmt: skip


# ---------- small helpers ----------


def _plat(v) -> str:
	return "".join(str(v or "").split()).upper()


def _jam(t) -> str:
	return f"{t:%H.%M}"


def _lama(menit: int) -> str:
	return f"{menit} menit" if menit < 60 else f"{menit // 60} jam {menit % 60} menit" if menit % 60 else f"{menit // 60} jam"


def _menit(rentang) -> int:
	return round(sum((b - a for a, b in kejadian._gabung(rentang)), timedelta()).total_seconds() / 60)


def _kode(v) -> str:
	from bpt.laporan_layar import _label

	return _label(v)


def _nama_user(user: str | None) -> str:
	return (user and frappe.db.get_value("User", user, "full_name")) or user or ""


# ---------- guard ----------


def _jaga() -> list:
	"""First line of both methods: the cloud (or tunggal), Setelan Akses `pantau_spbe` by the user's own Has Role rows, the
	call limit. Answers the SPBEs the user reads (`peran.kondisi_spbe`); every other read here names one of them."""
	user = frappe.session.user
	kejadian.jaga_salinan()
	if not akses.boleh("pantau_spbe", user):
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	if not cctv._batas(user, frappe.cache.make_key(f"bpt_pantau:{user}"), BATAS):
		frappe.throw(SERING)
	return frappe.get_list("SPBE", fields=["name", "nama_spbe", "mor"], order_by="name asc", limit_page_length=0)


def _untuk(d: dict) -> dict:
	"""`_hari`'s answer for the asker: whole for Administrator and a System Manager by its own Has Role rows; anyone else gets
	no flags and nothing of the devices. The figures keep their "tidak terpantau" note, or a gap would read as a quiet gate."""
	user = frappe.session.user
	if user == "Administrator" or "System Manager" in peran_user(user):
		return d
	bagian = {k: v for k, v in d["bagian"].items() if k != "alat"}
	bagian["waktu"] = [b for b in bagian["waktu"] if b["jenis"] != "alat"]
	return {**d, "kartu": [k for k in d["kartu"] if k["kunci"] != "alat"], "tanda": [], "pc": [], "bagian": bagian}


def _tanggal(v):
	"""The day asked; today without one, and for a day still to come."""
	try:
		hari = getdate(v or frappe.utils.today())
		sah = 2000 <= hari.year < 2100
	except Exception:
		sah = False
	if not sah:
		frappe.clear_messages()
		frappe.throw("Tanggal tidak sah.")
	return min(hari, now_datetime().date())


def _baca_hari(spbe: str, hari) -> dict:
	"""`_hari`, cached per SPBE and day until its next gate data (`utils.publish_spbe`) or a minute."""
	return ingatan.ingat("pantau", [spbe, str(hari), ingatan.versi(f"pantau:{spbe}")], lambda: _hari(spbe, hari))


@frappe.whitelist(methods=["GET"])
def ringkasan(spbe: str | None = None, tanggal: str | None = None) -> dict:
	"""The cards, the flags and the PC of one SPBE-day. A foreign or unknown SPBE gets the same empty answer."""
	daftar_, hari = _jaga(), _tanggal(tanggal)
	pilih = _pilih(daftar_, spbe)
	kosong = {"kartu": [], "tanda": [], "pc": [], "gate": None}
	d = _untuk(_baca_hari(pilih, hari)) if pilih else kosong
	return {"spbe": daftar_, "pilih": pilih, "tanggal": str(hari), **{k: d[k] for k in kosong}}


def _pilih(daftar_, spbe) -> str | None:
	if spbe in (None, ""):
		return daftar_[0].name if daftar_ else None
	return spbe if isinstance(spbe, str) and spbe in {s.name for s in daftar_} else None


# `turun`, `mulai` and `per` untyped: a bad one falls back instead of raising a dialog
@frappe.whitelist(methods=["GET"])
def daftar(
	bagian: str, spbe: str | None = None, tanggal: str | None = None, cari: str | None = None, saring: str | None = None,
	urut: str | None = None, turun=1, mulai=0, per=25,
) -> dict:  # fmt: skip
	"""One page of a tab's rows. `saring`: a JSON object {filter: value} of `SARING`."""
	daftar_, hari = _jaga(), _tanggal(tanggal)
	pilih = _pilih(daftar_, spbe)
	hasil = {"baris": [], "total": 0, "opsi": {}, "catatan": "", "boleh_foto": False}
	if not pilih or bagian not in BAGIAN:
		return hasil
	d = _untuk(_baca_hari(pilih, hari))
	if bagian not in d["bagian"]:
		return hasil
	semua = d["bagian"][bagian]
	try:
		pilihan = json.loads(saring) if isinstance(saring, str) and saring and len(saring) < 1000 else {}
	except (ValueError, RecursionError):
		pilihan = {}
	pilihan = pilihan if isinstance(pilihan, dict) else {}
	baris = _saring(bagian, semua, cari, pilihan)
	kunci = urut if urut in URUT[bagian] else URUT[bagian][0]
	baris = _urutkan(baris, kunci, cint(turun))
	per = cint(per)
	per = per if per in PER else PER[1]
	mulai = max(0, cint(mulai))
	lihat = cctv.boleh_lihat(pilih)
	return {
		"baris": [b if lihat else {**b, "foto": []} for b in baris[mulai : mulai + per]],
		"total": len(baris),
		"opsi": {k: _opsi(k, kolom, semua) for k, kolom in SARING[bagian].items()},
		"catatan": d["catatan"][bagian],
		"boleh_foto": lihat,
	}


def _saring(bagian: str, semua: list, cari, pilihan: dict) -> list:
	def cocok(b):
		for k, kolom in SARING[bagian].items():
			v = pilihan.get(k)
			if v and isinstance(v, str) and (v not in b[kolom] if isinstance(b[kolom], list) else b[kolom] != v):
				return False
		return all(_plat(kata) in b["_cari"] for kata in kata_cari)

	kata_cari = cari[:100].split() if isinstance(cari, str) else []
	return [{k: v for k, v in b.items() if k != "_cari"} for b in semua if cocok(b)]


def _urutkan(baris: list, kunci: str, turun: int) -> list:
	"""Empty values last both ways; equal ones newest first (rows come oldest first; `at` holds whole seconds)."""
	nilai = lambda b: b[kunci]["t"] if isinstance(b[kunci], dict) else b[kunci]  # noqa: E731
	hampa = lambda b: nilai(b) in (None, "")  # noqa: E731
	lipat = lambda v: v.casefold() if isinstance(v, str) else v  # noqa: E731
	asal = baris if kunci == "at" and not turun else reversed(baris)
	baris = sorted(asal, key=lambda b: str(b.get("at") or b.get("akhir") or ""), reverse=True)
	isi = sorted((b for b in baris if not hampa(b)), key=lambda b: lipat(nilai(b)), reverse=bool(turun))
	return isi + [b for b in baris if hampa(b)]


def _opsi(k: str, kolom: str, semua: list) -> list:
	"""The filter's choices among the day's rows, in the screen's words."""
	ada = {x for b in semua for x in (b[kolom] if isinstance(b[kolom], list) else [b[kolom]]) if x}
	kata = {"cara": kejadian.LABEL["opened_by"], "hasil": HASIL}.get(k, JENIS if ada <= set(JENIS) else {})
	return sorted(([x, kata.get(x, x)] for x in ada), key=lambda x: x[1])


# ---------- reading ----------


def _di(kolom: str, awal, akhir) -> list:
	return [[kolom, ">=", str(awal)], [kolom, "<", str(akhir)]]


def _dasar(spbe: str, hari) -> frappe._dict:
	"""Every source of one SPBE-day. The caller has judged the scope; each read names the SPBE."""
	awal = get_datetime(f"{hari} 00:00:00")
	akhir, kini = awal + timedelta(days=1), now_datetime()
	d = frappe._dict(spbe=spbe, hari=hari, awal=awal, akhir=akhir, batas=min(akhir, kini), kini=kini, hari_ini=hari == kini.date())
	hidup = ["deleted_at", "is", "not set"]

	def baca(dt, kolom, fields, a=awal, b=akhir, **k):
		return frappe.get_all(
			dt, filters=[["spbe", "=", spbe], hidup, *_di(kolom, a, b)], fields=fields, order_by=f"{kolom} asc, name asc",
			limit_page_length=MAKS, **k,
		)  # fmt: skip

	d.gate = kejadian._hitung(spbe, hari, hari)
	d.kejadian = frappe.get_all(
		kejadian.DT, filters=[["spbe", "=", spbe], *_di("at", awal - JENDELA, akhir + SESUDAH)],
		fields=list(kejadian.KOLOM_BARIS), order_by="at asc, name asc", limit_page_length=MAKS,
	)  # fmt: skip
	dicek = kejadian._dicek(spbe)
	for e in d.kejadian:
		kejadian._keadaan(e, dicek)
		data = json.loads(e.data or "{}")
		e.data = data if isinstance(data, dict) else {}
		# only PASSAGE keeps the plate in its column for sure; the others have it in `data`
		e.plat = _plat(e.plate or (e.data.get("plate") if isinstance(e.data.get("plate"), str) else ""))
	kolom = [
		"name", "plate", "company_name", "driver_name", "state", "gate_in_at", "gate_out_at", "document_type", "document_number",
		"in_attempt_id", "out_attempt_id", "penanda", "manual", "foto_masuk", "foto_keluar",
	]  # fmt: skip
	asli = [["simulasi", "=", 0]]
	kunjungan = {}
	for sisi in ("gate_in_at", "gate_out_at"):
		for v in frappe.get_all(
			"Kunjungan SPBE", filters=[["spbe", "=", spbe], hidup, *asli, *_di(sisi, awal, akhir)], fields=kolom,
			order_by="gate_in_at asc, name asc", limit_page_length=MAKS,
		):  # fmt: skip
			kunjungan[v.name] = v
	d.kunjungan = list(kunjungan.values())
	# inside at the end of the day (or now): came in, not cancelled, and not out before then
	d.di_dalam = frappe.db.sql(
		"""select count(*) n, sum(gate_in_at < %(awal)s) lama from `tabKunjungan SPBE` where spbe = %(spbe)s and deleted_at is null
		and simulasi = 0 and gate_in_at < %(akhir)s and (state = 'IN_SITE' or (state = 'COMPLETED' and gate_out_at >= %(akhir)s))""",
		{"spbe": spbe, "awal": awal, "akhir": akhir}, as_dict=True,
	)[0]  # fmt: skip
	d.pernah = bool(frappe.get_all("Kunjungan SPBE", filters=[["spbe", "=", spbe], hidup, *asli, ["gate_in_at", "<", str(akhir)]], limit=1))
	d.izin = baca("Override SPBE", "created_at", [
		"name", "attempt_id", "hold_code", "action", "reason", "lane_code", "plate", "user_code", "created_at",
	], awal - JENDELA, akhir + SESUDAH)  # fmt: skip
	d.palang = baca("Event Palang SPBE", "at", ["name", "gate", "action", "basis", "at", "visit_id", "user_name", "user_code"], awal - JENDELA, akhir + SESUDAH)
	d.selisih = baca("Ketidaksesuaian SPBE", "created_at", ["name", "visit_id", "check_code", "gate", "decision", "decided_by_name", "reason", "created_at"])
	d.data = _baca_data(d, baca)
	_baca_login(d)
	_baca_petugas(d)
	_baca_alat(d)
	d.keadaan_gate, d.sebab_gate = _keadaan_gate(d)
	return d


def _keadaan_gate(d) -> tuple[str, str]:
	"""("ada" | "putus" | "belum", why) for everything the gate events say."""
	g = d.gate
	if not g["sejak"]:
		return "belum", "Gate ini belum pernah mengirim kejadian."
	if g["sejak"].date() > d.hari:
		return "belum", f"Catatan gate baru mulai {g['sejak']:%d-%m-%Y}."
	if g["buta_menit"]:
		return "putus", f"{_lama(g['buta_menit'])} tidak terpantau"
	if not any(d.awal <= e.at < d.akhir for e in d.kejadian):
		return "belum", "Tidak ada kejadian sama sekali: gate sepi, atau pencatatannya mati."
	return "ada", ""


def _baca_data(d, baca) -> list:
	"""What was made or changed that day in this SPBE's own data. `updated_at`, not `modified`: sharing a gate's rows
	touches only the latter. The MOR's own masters carry no SPBE, so they are nobody's here."""
	hasil = []
	nama = {}

	def oleh(user):
		if user not in nama:
			nama[user] = "" if user and user.endswith(".invalid") else _nama_user(user)
		return nama[user]

	def catat(at, jenis, isi, aksi, user, asal, siapa=None):
		pc = bool(user and user.endswith(".invalid"))
		# a master made on the tablet carries the PC's account, not the person
		hasil.append(frappe._dict(
			at=at, jenis=jenis, nama=isi or "", aksi=aksi, oleh=siapa or ("Lewat tablet" if pc else oleh(user)),
			asal=asal or ("Tablet" if pc else "Cloud"), user=None if pc else user,
		))  # fmt: skip

	for dt, jenis, judul in MASTER:
		fields = ["name", f"{judul} as judul", "created_at", "updated_at", "owner", "modified_by"]
		for r in baca(dt, "created_at", fields):
			catat(r.created_at, jenis, r.judul, "Dibuat", r.owner, None)
		for r in baca(dt, "updated_at", fields):
			if r.created_at and r.created_at < d.awal:
				catat(r.updated_at, jenis, r.judul, "Diubah", r.modified_by, None)
	pc = frappe.get_all(perangkat.DOCTYPE, filters={"jenis": "SPBE", "spbe": d.spbe}, pluck="name")
	if pc:
		for kolom, aksi in (("didaftar_pada", "Dibuat"), ("pensiun_pada", "Dilepas")):
			for r in frappe.get_all(
				"Tag RFID SPBE", filters=[["perangkat", "in", pc], *_di(kolom, d.awal, d.akhir)], limit_page_length=MAKS,
				fields=["plate", "didaftar_oleh", f"{kolom} as pada", "modified_by"],
			):  # fmt: skip
				if aksi == "Dibuat":
					catat(r.pada, "Tag RFID", r.plate, aksi, None, "Tablet", r.didaftar_oleh)
				else:
					catat(r.pada, "Tag RFID", r.plate, aksi, r.modified_by, None)
	asal = {"Cloud": "Cloud", "Manual gate": "Tablet"}
	for r in baca("Dokumen SPBE", "created_at", ["name", "type", "number", "sumber", "dibuat_oleh", "owner", "created_at"]):
		catat(r.created_at, "SPA/LO", f"{r.type or ''} {r.number or ''}".strip(), "Dibuat", r.owner, asal.get(r.sumber, r.sumber), r.dibuat_oleh)
	for r in frappe.get_all(
		"Riwayat Dokumen SPBE", filters=[["dokumen.spbe", "=", d.spbe], *_di("waktu", d.awal, d.akhir)], limit_page_length=MAKS,
		fields=["waktu", "oleh", "asal", "owner", "dokumen.type as type", "dokumen.number as number"],
	):  # fmt: skip
		catat(r.waktu, "SPA/LO", f"{r.type or ''} {r.number or ''}".strip(), "Diubah", r.owner, "Tablet" if r.asal == "Gate" else "Cloud", r.oleh)
	return sorted(hasil, key=lambda r: r.at)


def _baca_login(d) -> None:
	"""The site's accounts (their Plant Floor permission and own Has Role rows) and their sign-ins to the cloud. A failed
	sign-in is logged with whatever was typed, a password too: only rows of exactly these accounts are read, and only
	counted."""
	pf = frappe.db.get_value("SPBE", d.spbe, "plant_floor")
	izin = pf and frappe.get_all("User Permission", filters={"allow": "Plant Floor", "for_value": pf}, pluck="user")
	per = {}
	if izin:
		for r in frappe.get_all(
			"Has Role", filters={"parenttype": "User", "parent": ("in", izin), "role": ("in", peran.PERAN_SPBE)}, fields=["parent", "role"]
		):
			per.setdefault(r.parent, []).append(r.role)
	d.akun = {u: frappe._dict(peran=", ".join(sorted(p)), berhasil=[], gagal=0) for u, p in per.items()}
	lipat = {u.casefold(): u for u in d.akun}
	if lipat:
		for r in frappe.get_all(
			"Activity Log", filters=[["operation", "=", "Login"], ["user", "in", list(d.akun)], *_di("creation", d.awal, d.akhir)],
			fields=["user", "status", "creation"], order_by="creation asc", limit_page_length=MAKS,
		):  # fmt: skip
			a = d.akun.get(lipat.get(r.user.casefold()))
			if a and r.status == "Success":
				a.berhasil.append(r.creation)
			elif a:
				a.gagal += 1
	if not d.akun:
		d.sebab_login = "Belum ada akun BPT Auto untuk lokasi ini."
	elif (d.kini.date() - d.hari).days >= SIMPAN_LOGIN:
		d.sebab_login = f"Catatan login hanya disimpan {SIMPAN_LOGIN} hari."
	else:
		d.sebab_login = ""
	d.masuk = sorted((t, u) for u, a in d.akun.items() for t in a.berhasil)


def _baca_petugas(d) -> None:
	"""`d.petugas` {code: ...}: who used the gate's tablet that day, from its own events; `d.sebab_petugas` when this gate
	has sent none up to that day. A wrong sign-in with an unknown code has no name: the gate sends nothing of it."""
	d.petugas = {}
	teks = lambda v: v[:100] if isinstance(v, str) else ""  # noqa: E731
	for e in d.kejadian:
		if e.code not in kejadian.PETUGAS or not d.awal <= e.at < d.akhir:
			continue
		kode = teks(e.data.get("who"))
		p = d.petugas.setdefault(kode, frappe._dict(berhasil=[], gagal=0, data=0, nama="", peran=""))
		p.nama, p.peran = teks(e.data.get("name")) or p.nama, teks(e.data.get("role")) or p.peran
		if e.code == "SIGN_IN" and e.data.get("result") == "ok":
			p.berhasil.append(e.at)
		elif e.code == "SIGN_IN":
			p.gagal += 1
		elif e.code == "STAFF_ACTION" and e.data.get("act"):
			p.data += 1
	pernah = d.petugas or frappe.get_all(
		kejadian.DT, filters=[["spbe", "=", d.spbe], ["code", "in", kejadian.PETUGAS], ["at", "<", str(d.akhir)]], limit=1
	)
	d.sebab_petugas = "" if pernah else "Login di tablet gate belum terkirim ke cloud."


def _nama_petugas(kode: str, p) -> str:
	return f"{p.nama or 'Petugas'} ({kode})" if kode else "Kode tidak dikenal"


def _baca_alat(d) -> None:
	"""`d.putus` {(kind, code): [(start, end, still open)]} clipped to the day, a PC gone quiet as the gate application."""
	v = {"spbe": d.spbe, "awal": d.awal, "akhir": d.akhir}
	d.putus = {}
	for r in kejadian._rentang_putus(v):
		a, b = max(r.at, d.awal), min(r.until or d.batas, d.batas)
		if a < b and r.alat in kejadian.LABEL["device"]:
			d.putus.setdefault((r.alat, r.kode or ""), []).append((a, b, not r.until))
	pc = d.gate["pc"]
	if pc and pc["basi"] and pc["lapor"] and (diam := max(get_datetime(pc["lapor"]), d.awal)) < d.batas:
		d.putus.setdefault(("edge", ""), []).append((diam, d.batas, True))


# ---------- the day ----------


def _angka(d) -> dict:
	"""The six cards' figures: {card: (value or None, prefix, note)}."""
	k, buta = d.gate["kartu"], d.keadaan_gate == "putus"
	if d.keadaan_gate == "belum":
		kendaraan = tanpa = (None, "", d.sebab_gate)
	elif buta and not k["total"]:
		kendaraan = tanpa = (None, "", f"Tidak ada yang tercatat, {d.sebab_gate}.")
	else:
		awalan = "minimal" if buta else ""
		ket = f"{k['proses']} lewat proses, {k['belum']} belum pasti"
		kendaraan = (k["total"], awalan, f"{ket}, {d.sebab_gate}" if d.sebab_gate else ket)
		# a low figure beside many uncertain ones is no good news: say so on this card too
		tanpa = (k["tanpa"], awalan, f"{k['tanpa_terdaftar']} truk terdaftar" + (f", {k['belum']} lagi belum pasti" if k["belum"] else ""))
	akun_ = {u for _, u in d.masuk}
	tablet = [t for p in d.petugas.values() for t in p.berhasil]
	orang = len(akun_) + sum(1 for p in d.petugas.values() if p.berhasil)
	if d.sebab_login and d.sebab_petugas:
		pakai = (None, "", d.sebab_login)
	else:
		pertama = min([*(t for t, _ in d.masuk), *tablet], default=None)
		ket = f"{sum(1 for p in d.petugas.values() if p.berhasil)} di tablet gate" if not d.sebab_petugas else f"dari {len(d.akun)} akun BPT Auto"
		pakai = (orang, "", f"pertama {_jam(pertama)}, {ket}" if pertama else ket)
	n, lama = cint(d.di_dalam.n), cint(d.di_dalam.lama)
	dalam = (n, "", f"{lama} masuk sebelum hari ini" if lama and d.hari_ini else f"{lama} masuk hari sebelumnya" if lama else "dari kunjungan yang tercatat") if d.pernah else (None, "", "Belum pernah ada kunjungan tercatat.")
	buat = sum(1 for r in d.data if r.aksi == "Dibuat")
	putus = _menit((a, b) for x in d.putus.values() for a, b, _ in x)
	alat = (None, "", d.sebab_gate) if d.keadaan_gate == "belum" and not putus else (putus, "", f"{len(d.putus)} alat" if putus else "tidak ada catatan putus")
	return {
		"pakai": pakai, "kendaraan": kendaraan, "tanpa": tanpa, "dalam": dalam,
		"data": (buat, "", f"{len(d.data) - buat} perubahan lain" if len(d.data) > buat else ""), "alat": alat,
	}  # fmt: skip


KARTU = (
	("kendaraan", "Kendaraan lewat", "", "periksa"), ("dalam", "Truk di dalam", "", "periksa"), ("tanpa", "Tanpa proses", "", "tanpa"),
	("data", "Data baru", "", "data"), ("pakai", "Login", "akun", "pakai"), ("alat", "Alat putus", "menit", "alat"),
)  # fmt: skip


def _hari(spbe: str, hari) -> dict:
	d = _dasar(spbe, hari)
	kini, lalu = _angka(d), _angka(_dasar(spbe, hari - timedelta(days=1)))
	periksa = _periksa(d)
	bagian = {
		"periksa": periksa, "tanpa": _tanpa(d), "data": _data(d), "pakai": _pakai(d), "alat": _alat(d), "waktu": _waktu(d, periksa),
	}  # fmt: skip
	for baris in bagian.values():
		for b in baris:
			b["_cari"] = _plat(" ".join(str(v["t"] if isinstance(v, dict) else v) for k, v in b.items() if v and k not in ("id", "foto", "kejadian")))
	belum = d.keadaan_gate == "belum"
	return {
		"kartu": [
			{
				"kunci": k, "judul": judul, "satuan": satuan, "bagian": tab, "nilai": kini[k][0], "awalan": kini[k][1], "ket": kini[k][2],
				"kemarin": lalu[k][0], "kemarin_awalan": lalu[k][1],
			}
			for k, judul, satuan, tab in KARTU
		],
		"tanda": _tanda(d, periksa),
		"pc": _pc(d),
		"gate": {"keadaan": d.keadaan_gate, "sebab": d.sebab_gate},
		"bagian": bagian,
		"catatan": {
			"waktu": d.sebab_gate if belum else "",
			"periksa": "Catatan gate belum ada, jadi hasilnya belum bisa dipastikan." if belum
				else "Tidak tercatat: catatannya tidak ada, belum tentu dilewati. Tidak dicek: truk keluar cukup dengan tag RFID. "
				"Terbaca dari rekaman: plat dibaca dari rekaman kamera, bukan saat proses gate.",
			"tanpa": d.sebab_gate if belum else "Masih diuji, cek fotonya."
				+ (f" {d.gate['kartu']['belum']} kendaraan lain belum pasti, lihat tab Kendaraan." if d.gate["kartu"]["belum"] else ""),
			"data": "Tidak termasuk data dari MOR.",
			"pakai": " ".join(x for x in (d.sebab_login or "Hanya login baru yang dihitung.", d.sebab_petugas) if x),
			"alat": d.sebab_gate if belum else "",
		},
	}  # fmt: skip


def _pc(d) -> list:
	"""The SPBE's PCs as they are now, whatever the day shown."""
	from bpt.perangkat import MENIT_BASI

	basi = d.kini - timedelta(minutes=MENIT_BASI)
	return [
		{
			"nama": p.name, "status": p.status, "online": bool(p.status == "Aktif" and p.terakhir_lapor and p.terakhir_lapor > basi),
			"lapor": p.terakhir_lapor and str(p.terakhir_lapor)[:19], "versi_app": p.versi_app, "versi_agen": p.versi_agen,
			"antrian": cint(p.antrian), "tertua": p.tertua and str(p.tertua)[:19], "karantina": cint(p.karantina),
		}
		for p in frappe.get_all(
			perangkat.DOCTYPE, filters={"jenis": "SPBE", "spbe": d.spbe, "status": ("!=", perangkat.STATUS[2])}, order_by="name asc",
			fields=["name", "status", "terakhir_lapor", "versi_app", "versi_agen", "antrian", "tertua", "karantina"],
		)
	]  # fmt: skip


# ---------- the checks of each truck ----------


def _periksa(d) -> list:
	"""One row per visit side and per passing without a visit."""
	# shortcut: visits times passings, fine for a day of hundreds; index the passings by lane and plate for thousands
	lewat = [e for e in d.kejadian if e.code == "PASSAGE" and e.process not in kejadian.BUKAN]
	ujung = lambda e: max(e.until or e.at, e.at)  # noqa: E731
	pakai, hasil = set(), []

	def pasangan(v, arah, at):
		"""The passing of this side of the visit: by the visit's id, else the only one of its plate, way and time."""
		cocok = [e for e in lewat if e.id not in pakai and e.visit_id == v.name and (e.direction or arah) == arah and abs(e.at - at) <= JENDELA]
		if cocok:
			return min(cocok, key=lambda e: abs(e.at - at))
		cocok = [
			e for e in lewat
			if e.id not in pakai and not e.visit_id and e.process == "YES" and e.direction == arah and e.plat and e.plat == _plat(v.plate)
			and abs(e.at - at) <= DEKAT
		]  # fmt: skip
		return cocok[0] if len(cocok) == 1 else None

	for v in d.kunjungan:
		for arah, at, upaya, foto in (("IN", v.gate_in_at, v.in_attempt_id, v.foto_masuk), ("OUT", v.gate_out_at, v.out_attempt_id, v.foto_keluar)):
			if at and d.awal <= at < d.akhir:
				e = pasangan(v, arah, at)
				if e:
					pakai.add(e.id)
				hasil.append(_baris_periksa(d, lewat, ujung, e, v, arah, at, upaya, foto))
	hasil += [
		_baris_periksa(d, lewat, ujung, e, None, e.direction, e.at, None, None)
		for e in lewat
		if e.id not in pakai and d.awal <= e.at < d.akhir
	]
	return hasil


def _baris_periksa(d, lewat, ujung, e, v, arah, at, upaya, foto) -> dict:
	plat = _plat(v.plate if v else e.plate)
	jalur = e.lane if e else None
	tiba = min(e.at, at) if e else at
	awal, akhir = tiba - JENDELA, (max(ujung(e), at) if e else at) + SESUDAH
	sendiri = bool(jalur)  # nobody else could own an event of the lane without a plate
	if e:
		akhir = ujung(e)
		for x in lewat:
			if x is e or x.lane != jalur:
				continue
			if x.at <= e.at:
				awal = max(awal, ujung(x))
				sendiri &= ujung(x) <= e.at
			else:
				sendiri &= x.at >= akhir
		sendiri &= e.reason != "CLOSE_BEHIND"
	mulai = bisect_left(d.kejadian, awal, key=lambda x: x.at)
	dekat = []
	for x in d.kejadian[mulai:]:
		if x.at > akhir + SESUDAH:
			break
		if x.code in ("TAG", "PLATE", "FACE", "HOLD", "TAILGATE"):
			dekat.append(x)
	di_jalur = [x for x in dekat if jalur and x.lane == jalur and x.at <= akhir]
	id_jalur = {x.id for x in di_jalur}
	sendiri &= not any(x.code == "TAILGATE" or (x.plat and x.plat != plat) for x in di_jalur) and bool(plat)

	def milik(x):
		if x.visit_id:
			return bool(v) and x.visit_id == v.name
		if x.plat:
			return x.plat == plat and (x.id in id_jalur if jalur else x.at <= akhir)
		return sendiri and x.id in id_jalur

	bukti = [x for x in dekat if milik(x)]
	izin = [
		o for o in d.izin
		if (o.attempt_id == upaya if upaya else jalur and o.lane_code == jalur and plat and _plat(o.plate) == plat and awal <= o.created_at <= akhir)
	]  # fmt: skip
	tanda = [p.strip() for p in (v.penanda or "").split(",") if p.strip()] if v else []
	# a visit's flags do not say at which gate: the entry's, but for the count at the exit
	sel = {k: _sel(k, bukti, izin, [t for t in tanda if arah != "OUT" or t == "QTY_MISMATCH"]) for k in ("rfid", "plat_", "wajah", "dokumen")}
	if e:
		_dari_lewat(sel, e, plat)
	if arah == "OUT":  # the exit asks for the tag only
		sel |= {k: _hasil("tidak") for k in ("plat_", "wajah", "dokumen") if sel[k]["s"] == "kosong"}
	if sel["dokumen"]["s"] == "kosong" and v and arah == "IN" and v.document_number:
		sel["dokumen"] = _hasil("lolos", f"{v.document_type or ''} {v.document_number}".strip())
	sel["palang"] = _sel_palang(d, e, v, arah, at)
	lain = [_kode(k) for k in tanda if k not in CEK_KODE]
	lain += [f"{_kode(o.hold_code)}: {_kode(o.action).lower()} {o.user_code or ''}, {o.reason or ''}".strip(" ,") for o in izin if o.hold_code not in CEK_KODE]
	if v and v.manual:
		lain.append("Dicatat manual")
	label = kejadian.LABEL
	return {
		"id": f"{v.name}:{arah}" if v else e.id, "kejadian": e.id if e else None, "at": str(at)[:19], "arah": label["direction"].get(arah or "", ""),
		"plat": (v.plate if v else e.plate) or "", "perusahaan": (v.company_name if v else e.company_name) or "", "amt": (v.driver_name if v else "") or "",
		**sel, "proses": label["process"].get(e.process, "") if e else "Lewat proses",
		"sebab": label["reason"].get(e.reason, "") if e and e.process == "UNKNOWN" else "", "catatan": "; ".join(dict.fromkeys(lain)),
		"hasil": sorted({x["s"] for x in sel.values()}), "foto": [f for f in (foto, e and e.foto_cctv, e and e.foto_plat) if f],
	}  # fmt: skip


def _hasil(s: str, ket: str = "", teks: str = "") -> dict:
	return {"s": s, "t": teks or HASIL[s], "ket": ket}


def _dari_lewat(sel: dict, e, plat: str) -> None:
	"""What the passing itself says of the tag and the plate, for a check no event of the process answers."""
	if sel["rfid"]["s"] == "kosong":
		if e.tag_plate and plat and _plat(e.tag_plate) != plat:
			sel["rfid"] = _hasil("ragu", f"plat di tag {e.tag_plate}", "Beda dengan plat")
		elif e.tag_plate:
			sel["rfid"] = _hasil("lolos", "" if plat else f"plat di tag {e.tag_plate}")
		elif isinstance(e.data.get("seen_by"), list) and "tag" in e.data["seen_by"]:
			sel["rfid"] = _hasil("gagal", "", TAG_ASING)
	if sel["plat_"]["s"] == "kosong" and plat and _plat(e.plate) == plat:
		oleh = e.data.get("plate_by")
		if oleh == "tag":
			sel["plat_"] = _hasil("lewati", "plat diambil dari tag RFID")
		elif oleh in ("camera", "claude"):
			sel["plat_"] = _hasil("rekaman", kejadian.LABEL["by"]["local" if oleh == "camera" else "claude"])


def _sel(cek: str, bukti: list, izin: list, tanda: list) -> dict:
	"""One check. An officer's allowance first (the check itself did not pass), then proof that it passed, then what failed."""
	izin = [o for o in izin if CEK_KODE.get(o.hold_code) == cek]
	for o in izin:
		if o.action == "ALLOW":
			return _hasil("izin", ", ".join(x for x in (_kode(o.hold_code), o.user_code, o.reason) if x))
	wajah = [x.data["result"] for x in bukti if x.code == "FACE" and isinstance(x.data.get("result"), str)]
	plat = [x.data.get("by") for x in bukti if x.code == "PLATE"]
	tag = [x.plat for x in bukti if x.code == "TAG"]  # its truck's plate; none: a tag of no registered truck
	if cek == "rfid" and any(tag):
		return _hasil("lolos")
	if cek == "plat_" and any(b in ("local", "claude") for b in plat):
		return _hasil("lolos")
	if cek == "wajah" and "MATCH" in wajah:
		return _hasil("lolos")
	for o in izin:
		return _hasil("gagal", ", ".join(x for x in (_kode(o.hold_code), "ditolak", o.user_code, o.reason) if x))
	if cek == "rfid" and tag:
		return _hasil("gagal", "", TAG_ASING)
	if cek == "wajah" and wajah:
		return _hasil("gagal", kejadian.LABEL["face"].get(wajah[-1], ""))
	tahan = [x.data.get("hold") for x in bukti if x.code == "HOLD"]
	for k in (*tahan, *tanda):
		if isinstance(k, str) and CEK_KODE.get(k) == cek:
			return _hasil("gagal", _kode(k))
	if cek == "plat_" and "tag" in plat:
		return _hasil("lewati", "plat diambil dari tag RFID")
	return _hasil("kosong")


def _sel_palang(d, e, v, arah, at) -> dict:
	buka = [
		p for p in d.palang
		if p.action == "OPEN" and p.gate == arah and (p.visit_id == v.name if v and p.visit_id else not p.visit_id and abs(p.at - at) <= DEKAT)
	]  # fmt: skip
	# without the visit's id a barrier row counts only when it is the only one
	p = next((x for x in buka if x.visit_id), None) or (buka[0] if len(buka) == 1 else None)
	nama = (p.user_name or p.user_code or "") if p else ""
	cara = e.opened_by if e else None
	if cara == "PASS" or (not cara and p and p.basis == "AUTO"):
		if p and p.basis == "OVERRIDE":
			return _hasil("izin", nama)
		return _hasil("lolos", "otomatis dari proses")
	if cara in DARURAT:
		return _hasil("izin", ", ".join(x for x in (kejadian.LABEL["opened_by"][cara], nama) if x), "Dibuka petugas")
	if cara == "NOT_APP":
		return _hasil("gagal", "kemungkinan remote", "Bukan dari aplikasi")
	if not cara and p and p.basis in ("OVERRIDE", "MANUAL"):
		return _hasil("izin", nama, "" if p.basis == "OVERRIDE" else "Dibuka petugas")
	return _hasil("ragu" if cara == "UNKNOWN" else "kosong")


# ---------- the other tabs ----------


def _tanpa(d) -> list:
	label = kejadian.LABEL
	return [
		{
			"id": e.id, "kejadian": e.id, "at": str(e.at)[:19], "plat": e.plate or "", "perusahaan": e.company_name or "",
			"terdaftar": bool(e.vehicle_id), "arah": label["direction"][e.direction or ""], "kode_cara": e.opened_by or "",
			"cara": "Bukan dari aplikasi (kemungkinan remote)" if e.opened_by == "NOT_APP" else label["opened_by"].get(e.opened_by, ""),
			"foto": [f for f in (e.foto_cctv, e.foto_plat) if f],
		}
		for e in d.kejadian if e.code == "PASSAGE" and e.process == "NO" and d.awal <= e.at < d.akhir
	]  # fmt: skip


def _data(d) -> list:
	return [
		{"id": f"d{i}", "at": str(r.at)[:19], **{k: r[k] for k in ("jenis", "nama", "aksi", "oleh", "asal")}} for i, r in enumerate(d.data)
	]


def _pakai(d) -> list:
	"""The site's accounts, then whoever else changed this SPBE's data that day."""
	buat = Counter(r.user for r in d.data if r.user)
	ada = lambda t: str(t)[:19] if t else None  # noqa: E731
	hasil = [
		{
			"id": u, "nama": _nama_user(u), "peran": a.peran, "lokasi": True, "awal": ada(a.berhasil and a.berhasil[0]),
			"akhir": ada(a.berhasil and a.berhasil[-1]), "kali": None if d.sebab_login else len(a.berhasil),
			"gagal": None if d.sebab_login else a.gagal, "data": buat.pop(u, 0),
		}
		for u, a in sorted(d.akun.items())
	]  # fmt: skip
	hasil += [
		{
			"id": f"tablet:{k}", "nama": _nama_petugas(k, p), "peran": f"{p.peran or 'Petugas'}, tablet gate" if k else "Tablet gate", "lokasi": True,
			"awal": ada(p.berhasil and p.berhasil[0]), "akhir": ada(p.berhasil and p.berhasil[-1]), "kali": len(p.berhasil), "gagal": p.gagal, "data": p.data,
		}
		for k, p in sorted(d.petugas.items())
	]  # fmt: skip
	return hasil + [
		{"id": u, "nama": _nama_user(u), "peran": "Bukan akun lokasi", "lokasi": False, "awal": None, "akhir": None, "kali": None, "gagal": None, "data": n}
		for u, n in sorted(buat.items())
	]


def _nama_alat(jenis: str, kode: str) -> str:
	return f"{kejadian.LABEL['device'][jenis]} {kode}".strip()


def _alat(d) -> list:
	"""One row per kind of device, and one per device that was down. A device that never failed is not known by name."""
	hasil = []
	buta = any(buka for (jenis, _), x in d.putus.items() if jenis == "edge" for *_, buka in x)
	for jenis in kejadian.LABEL["device"]:
		kode = [k for j, k in d.putus if j == jenis] or [""]
		for k in sorted(kode):
			x = sorted(d.putus.get((jenis, k), []))
			keadaan = "putus" if any(b[2] for b in x) else "belum" if d.keadaan_gate == "belum" or (buta and jenis != "edge") else "pulih" if x else "aman"
			hasil.append({
				"id": f"{jenis}:{k}", "nama": _nama_alat(jenis, k), "kode_keadaan": keadaan, "keadaan": KEADAAN_ALAT[keadaan],
				"menit": None if keadaan == "belum" and not x else _menit((a, b) for a, b, _ in x), "kali": None if keadaan == "belum" and not x else len(x),
				"akhir": str(x[-1][0])[:19] if x else None,
				"rincian": ", ".join(f"{_jam(a)} sampai {'sekarang' if buka and d.hari_ini else _jam(b) if b < d.akhir else '24.00'}" for a, b, buka in x),
			})  # fmt: skip
	return hasil


HAL = {"COMPANY": "perusahaan", "VEHICLE": "kendaraan", "CREW": "sopir atau kenek", "TAG": "tag RFID", "DOCUMENT": "SPA/LO"}
PERBUATAN = {"ADD": "Menambah", "CHANGE": "Mengubah", "REMOVE": "Menghapus"}


def _kalimat_petugas(e) -> tuple[str, str]:
	"""(sentence, colour) of a staff event; values the contract does not name fall back to a plain sentence."""
	kata = lambda peta, k: peta.get(e.data.get(k)) if isinstance(e.data.get(k), str) else None  # noqa: E731
	if e.code == "SIGN_IN":
		return ("Login di tablet gate", "") if e.data.get("result") == "ok" else ("Gagal login di tablet gate", "awas")
	if e.code == "SIGN_OUT":
		return "Keluar dari tablet gate", ""
	lajur = f" di {e.lane}" if e.lane else ""
	if khusus := kata({"SCAN": "Menekan Mulai scan", "RESET": "Menekan Reset", "SKIP_REST": "Melewati jeda tag"}, "what"):
		return khusus + lajur, "awas" if e.data["what"] in ("RESET", "SKIP_REST") else ""
	return f"{kata(PERBUATAN, 'act') or 'Mengerjakan'} {kata(HAL, 'what') or 'data'} di tablet gate", ""


def _waktu(d, periksa) -> list:
	"""Everything of the day in one list, a plain sentence each."""
	hasil = []

	def catat(at, jenis, teks, oleh="", nada="", kejadian_=None, foto=()):
		if d.awal <= at < d.akhir:
			hasil.append({
				"id": f"w{len(hasil)}", "at": str(at)[:19], "jenis": jenis, "teks": teks, "oleh": oleh or "", "nada": nada, "kejadian": kejadian_,
				"foto": [f for f in foto if f],
			})  # fmt: skip

	for t, u in d.masuk:
		catat(t, "masuk", "Login ke BPT Auto", _nama_user(u))
	for e in d.kejadian:
		if e.code in kejadian.PETUGAS:
			teks, nada = _kalimat_petugas(e)
			kode = e.data.get("who") if isinstance(e.data.get("who"), str) else ""
			siapa = d.petugas.get(kode[:100])
			catat(e.at, "data" if e.data.get("act") else "masuk" if e.code != "STAFF_ACTION" else "periksa", teks, siapa and kode and _nama_petugas(kode[:100], siapa), nada)
	for r in d.data:
		catat(r.at, "data", f"{r.jenis} {r.nama} {r.aksi.lower()} ({r.asal})", r.oleh)
	per = {b["kejadian"]: b for b in periksa if b["kejadian"]}
	label = kejadian.LABEL
	for b in periksa:
		if not b["kejadian"]:
			catat(get_datetime(b["at"]), "kendaraan", f"Truk {b['plat'] or 'tanpa plat'} {b['arah'].lower()}", b["amt"], foto=b["foto"])
	for e in d.kejadian:
		if e.code == "PASSAGE":
			b = per.get(e.id)
			arah = {"IN": " masuk", "OUT": " keluar"}.get(e.direction, " lewat")
			if e.process in kejadian.BUKAN:
				catat(e.at, "kendaraan", "Motor di depan palang" if e.process == "MOTORCYCLE" else "Loop menyala, tidak ada kendaraan", kejadian_=e.id, foto=(e.foto_cctv, e.foto_plat))
				continue
			teks = f"Kendaraan {(b and b['plat']) or e.plate or 'tanpa plat terbaca'}{arah}: {label['process'].get(e.process, '').lower()}"
			if e.process == "UNKNOWN" and e.reason in label["reason"]:
				teks += f" ({label['reason'][e.reason]})"
			if e.process != "YES" and e.opened_by != "UNKNOWN":
				teks += f", palang {label['opened_by'].get(e.opened_by, '').lower()}"
			catat(e.at, "kendaraan", teks, b["amt"] if b else "", "buruk" if e.process == "NO" else "", e.id, (e.foto_cctv, e.foto_plat))
		elif e.code == "FACE":
			hasil_ = label["face"].get(e.data.get("result"), "") if isinstance(e.data.get("result"), str) else ""
			catat(e.at, "periksa", f"Cek wajah: {hasil_}", "", "" if e.data.get("result") == "MATCH" else "awas", e.id)
		elif e.code == "HOLD":
			tahan = e.data.get("hold")
			catat(e.at, "periksa", f"Kendaraan ditahan: {_kode(tahan) if isinstance(tahan, str) else 'alasan tidak dikenal'}", "", "awas", e.id)
		elif e.code == "TAILGATE":
			catat(e.at, "kendaraan", "Kendaraan menempel di belakang truk lain", "", "awas", e.id)
		elif e.code == "BARRIER" and e.data.get("result") in ("unconfirmed", "refused"):
			catat(e.at, "palang", f"Perintah palang: {label['result'][e.data['result']]}", "", "awas", e.id)
	for o in d.izin:
		plat = f" truk {o.plate}" if o.plate else ""
		catat(o.created_at, "periksa", f"Penahanan{plat} {_kode(o.action).lower()}: {_kode(o.hold_code)}" + (f", {o.reason}" if o.reason else ""), o.user_code, "awas")
	for x in d.selisih:
		catat(x.created_at, "periksa", f"Ketidaksesuaian {_kode(x.check_code)}: {_kode(x.decision).lower() or 'belum diputuskan'}" + (f", {x.reason}" if x.reason else ""), x.decided_by_name, "awas")
	DASAR = {"AUTO": "otomatis", "OVERRIDE": "dengan izin petugas", "MANUAL": "lewat tombol", "POWER": "karena listrik"}
	for p in d.palang:
		gerbang = {"IN": "masuk", "OUT": "keluar"}.get(p.gate, "")
		catat(p.at, "palang", f"Palang {gerbang} {'dibuka' if p.action == 'OPEN' else 'ditutup'} {DASAR.get(p.basis, '')}".strip(), p.user_name or p.user_code, "awas" if p.basis == "MANUAL" else "")
	for (jenis, kode), x in d.putus.items():
		for a, b, buka in x:
			catat(a, "alat", f"{_nama_alat(jenis, kode)} putus" + ("" if a > d.awal else " (sejak hari sebelumnya)"), "", "buruk")
			if not buka and b < d.akhir:
				catat(b, "alat", f"{_nama_alat(jenis, kode)} tersambung lagi", "", "baik")
	return hasil


def _tanda(d, periksa) -> list:
	"""The red flags (design 5): {kode, nada, teks, bagian, saring}."""
	k = d.gate["kartu"] if d.keadaan_gate != "belum" else {"total": 0, "tanpa": 0}
	masuk = sum(1 for v in d.kunjungan if v.gate_in_at and d.awal <= v.gate_in_at < d.akhir)
	kendaraan = max(k["total"], len(d.kunjungan))
	hasil = []

	def tanda(kode, teks, bagian, nada="buruk", **saring):
		hasil.append({"kode": kode, "nada": nada, "teks": teks, "bagian": bagian, "saring": saring})

	if k["tanpa"]:
		tanda("tanpa-proses", f"{k['tanpa']} kendaraan lewat tanpa proses", "tanpa")
	if kendaraan and not d.sebab_login and not d.masuk and not d.petugas:
		tanda("tanpa-login", "Ada truk lewat, tapi tidak ada yang login" if not d.sebab_petugas else "Ada truk lewat, tapi tidak ada yang login ke BPT Auto", "pakai", "awas")
	if k["total"] and not masuk:
		tanda("tanpa-kunjungan", "Ada kendaraan lewat, tapi kunjungannya tidak tercatat", "periksa")
	for cara, teks in (("HAND", "dibuka dari tombol tablet"), ("EMERGENCY", "dibuka lewat Palang Darurat")):
		n = sum(1 for e in d.kejadian if e.code == "PASSAGE" and e.process != kejadian.DICEK and e.opened_by == cara and d.awal <= e.at < d.akhir)
		if n:
			tanda(f"palang-{cara.lower()}", f"{n} kali palang {teks}", "tanpa", "awas", cara=cara)
	upaya = {a for v in d.kunjungan for a in (v.in_attempt_id, v.out_attempt_id) if a}
	izin = {o.attempt_id or _plat(o.plate) for o in d.izin if o.action == "ALLOW" and d.awal <= o.created_at < d.akhir and (not o.attempt_id or o.attempt_id in upaya)}
	if len(izin) >= IZIN_TRUK and len(izin) > IZIN_BAGIAN * len(d.kunjungan):
		tanda("banyak-izin", f"{len(izin)} dari {len(d.kunjungan)} kunjungan diizinkan petugas", "periksa", "awas", hasil="izin")
	putus = _menit((a, b) for x in d.putus.values() for a, b, _ in x)
	mati = d.hari_ini and any(buka for x in d.putus.values() for *_, buka in x)
	if putus >= PUTUS_MENIT or mati:
		terlama = max(d.putus, key=lambda p: _menit((a, b) for a, b, _ in d.putus[p]))
		tanda("alat-putus", f"{_nama_alat(*terlama)} {'sedang putus' if mati and any(b[2] for b in d.putus[terlama]) else 'putus'} {_lama(_menit((a, b) for a, b, _ in d.putus[terlama]))}", "alat")
	if d.hari_ini:
		pc = _pc(d)
		if pc and not any(p["online"] for p in pc):
			lapor = max((p["lapor"] for p in pc if p["lapor"]), default=None)
			tanda("pc-diam", f"PC tidak lapor sejak {get_datetime(lapor):%d-%m %H.%M}" if lapor else "PC belum pernah lapor", "alat")
		tahan = sum(p["karantina"] for p in pc)
		tua = min((get_datetime(p["tertua"]) for p in pc if p["tertua"]), default=None)
		if tahan or (tua and d.kini - tua > timedelta(minutes=TERTAHAN_MENIT)):
			tanda("data-tertahan", f"{tahan} data ditolak dan tertahan di PC" if tahan else f"Data tertahan di PC sejak {tua:%d-%m %H.%M}", "alat", "awas")
	if d.keadaan_gate == "belum":
		tanda("gate-belum", f"Belum ada data gate. {d.sebab_gate}", "alat", "info")
	return hasil


# ---------- check ----------


def _check() -> str:
	"""`bench --site bpt.localhost execute bpt.pantau._check`: the figures of a made SPBE-day against its rows and
	`kejadian.laporan`; a missing source is "belum", an outage "minimal", never 0; the day's edges; each truck's checks and
	what is not guessed; every flag on and off; a password typed as a user name never in an answer or a file; who may
	read; bad parameters. Rolled back; needs seed_demo (PT Chunur's accounts)."""
	from unittest.mock import patch

	kini = [get_datetime("2026-12-28 20:00:00")]
	frappe.set_user("Administrator")
	try:
		with perangkat._tanpa_commit(), patch("frappe.utils.now_datetime", lambda: kini[0]), patch.object(cctv, "now_datetime", lambda: kini[0]):
			with patch.dict(globals(), now_datetime=lambda: kini[0]):
				_uji(kini)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for u in ("Administrator", "cek-pantau@contoh.invalid"):
			frappe.cache.delete(frappe.cache.make_key(f"bpt_pantau:{u}"))
		akses.lupa()
	return "ok"


def _uji(kini) -> None:
	import uuid

	from bpt import laporan, laporan_layar

	A, B, H = "CEK-PA", "CEK-PB", "2026-12-28"
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "CNR"}, "name")
	assert pf and frappe.db.exists("User", "operator@chunur.test"), "run bpt.setup.seed_demo first"
	for s in (A, B):
		assert not frappe.db.exists("SPBE", s), f"SPBE {s} exists: delete the leftover test row"
		perangkat._spbe_uji(s)
	hari = getdate(H)

	def baris(dt, **k):
		k.setdefault("spbe", A)
		doc = frappe.new_doc(dt)
		doc.update(k)
		doc.name = k.get("name") or str(uuid.uuid4())
		doc.db_insert()
		for f in ("owner", "modified_by", "creation"):
			if f in k:
				frappe.db.set_value(dt, doc.name, f, k[f], update_modified=False)
		return doc.name

	def gate(at, code="PASSAGE", data=None, **k):
		isi = data or {}
		k = {kejadian.KOLOM.get(x, x): v for x, v in k.items()}
		return baris(kejadian.DT, code=code, at=f"{H} {at}" if len(at) < 16 else at, revision=1, data=json.dumps(isi), **k)

	def kartu(d):
		return {k["kunci"]: k for k in d["kartu"]}

	def tanda(d):
		return {t["kode"] for t in d["tanda"]}

	# ---- nothing yet: no figure is a zero that nobody measured
	d = _hari(A, hari)
	k = kartu(d)
	assert k["kendaraan"]["nilai"] is k["tanpa"]["nilai"] is k["dalam"]["nilai"] is k["alat"]["nilai"] is None, k
	assert k["pakai"]["nilai"] is None and "akun" in k["pakai"]["ket"], k["pakai"]
	assert k["data"]["nilai"] == 0 and tanda(d) == {"gate-belum"}, (k["data"], d["tanda"])
	assert {b["kode_keadaan"] for b in d["bagian"]["alat"]} == {"belum"}

	# ---- sign-ins: the site's own accounts, a failed one counted, what was typed never shown
	frappe.db.set_value("SPBE", {"plant_floor": pf}, "plant_floor", None, update_modified=False)  # one gate row per site
	frappe.db.set_value("SPBE", A, "plant_floor", pf, update_modified=False)
	op, rahasia = "operator@chunur.test", "KataSandi-Rahasia-77"
	frappe.db.delete("Activity Log", {"operation": "Login"})  # the bench's own sign-ins; rolled back
	k = kartu(_hari(A, hari))
	assert k["pakai"]["nilai"] == 0 and "akun" in k["pakai"]["ket"], k["pakai"]
	for user, status, at in (
		(op, "Success", f"{H} 00:00:00"), (op, "Success", f"{H} 23:59:59.900000"), (op, "Failed", f"{H} 08:00:00"),
		(op, "Success", "2026-12-27 23:59:59"), (rahasia, "Failed", f"{H} 08:01:00"), ("mor3@contoh.test", "Success", f"{H} 09:00:00"),
	):  # fmt: skip
		baris("Activity Log", spbe=None, user=user, operation="Login", status=status, subject=f"{user} gagal {rahasia}", creation=at)
	kini[0] = get_datetime("2026-12-29 12:00:00")
	d = _hari(A, hari)
	p = {b["id"]: b for b in d["bagian"]["pakai"]}
	assert (p[op]["kali"], p[op]["gagal"], p[op]["awal"][11:], p[op]["akhir"][11:]) == (2, 1, "00:00:00", "23:59:59"), p[op]
	assert "mor3@contoh.test" not in p and kartu(d)["pakai"]["nilai"] == kartu(d)["pakai"]["kemarin"] == 1, kartu(d)["pakai"]
	kini[0] = get_datetime("2027-04-01 12:00:00")
	assert kartu(_hari(A, hari))["pakai"]["nilai"] is None, "older than Frappe keeps sign-ins"
	kini[0] = get_datetime(f"{H} 20:00:00")

	# ---- the gate: one truck with every check, one an officer let in, one nobody can place, two without the process
	def kunjungan(plate, masuk=None, keluar=None, **k):
		return baris("Kunjungan SPBE", plate=plate, gate_in_at=masuk, gate_out_at=keluar, state="COMPLETED" if keluar else "IN_SITE",
			created_at=masuk, updated_at=masuk, **k)  # fmt: skip

	gate("2026-12-20 08:00:00", "LOOP")  # recording since long before
	v1 = kunjungan("D 1 CEK", f"{H} 08:00:00", f"{H} 10:00:00", document_type="SPA", document_number="SPA/1", in_attempt_id="u1", driver_name="Asep")
	gate("07:58:00", "TAG", {"plate": "D 1 CEK"}, lane="IN-1")
	gate("07:58:10", "PLATE", {"plate": "D 1 CEK", "by": "local"}, lane="IN-1")
	gate("07:58:20", "FACE", {"result": "NO_MATCH"}, lane="IN-1")
	gate("07:58:40", "FACE", {"result": "MATCH"}, lane="IN-1")
	gate("08:00:05", process="YES", opened_by="PASS", direction="IN", plate="D 1 CEK", lane="IN-1", visit_id=v1, until=f"{H} 08:00:20")
	gate("10:00:05", process="YES", opened_by="PASS", direction="OUT", plate="D 1 CEK", lane="OUT-1", until=f"{H} 10:00:20")
	gate("09:59:00", "FACE", {"result": {"x": 1}}, lane="OUT-1")  # the door does not judge a result's type: no proof, no crash
	gate("09:59:10", "FACE", {"result": ["MATCH"]}, lane="OUT-1")
	v2 = kunjungan("D 2 CEK", f"{H} 09:00:00", in_attempt_id="u2", penanda="ANPR_MISS,KIR_EXPIRED")
	baris("Override SPBE", attempt_id="u2", hold_code="FACE_MISMATCH", action="ALLOW", reason="wajah tertutup", user_code="SP-01", plate="D 2 CEK", created_at=f"{H} 08:59:00")
	baris("Event Palang SPBE", gate="IN", action="OPEN", basis="OVERRIDE", at=f"{H} 09:00:00", visit_id=v2, user_name="Budi")
	gate("08:59:30", "PLATE", {"plate": "D 2 CEK", "by": "tag"}, lane="IN-1")
	kunjungan("D 9 SIM", f"{H} 09:30:00", simulasi=1)
	d = _hari(A, hari)
	r = {(b["plat"], b["arah"]): b for b in d["bagian"]["periksa"]}
	s = lambda b: [b[c]["s"] for c in CEK]  # noqa: E731
	assert len(r) == len(d["bagian"]["periksa"]) == 3, r.keys()
	assert s(r["D 1 CEK", "Masuk"]) == ["lolos"] * 5, r["D 1 CEK", "Masuk"]
	assert s(r["D 1 CEK", "Keluar"]) == ["kosong", *["tidak"] * 3, "lolos"], "the entry's checks are not the exit's, which asks for the tag only"
	assert s(r["D 2 CEK", "Masuk"]) == ["kosong", "gagal", "izin", "kosong", "izin"], r["D 2 CEK", "Masuk"]
	assert "SP-01" in r["D 2 CEK", "Masuk"]["wajah"]["ket"] and "Budi" in r["D 2 CEK", "Masuk"]["palang"]["ket"] and "KIR" in r["D 2 CEK", "Masuk"]["catatan"]
	k = kartu(d)
	assert (k["kendaraan"]["nilai"], k["tanpa"]["nilai"], k["dalam"]["nilai"]) == (2, 0, 1), k
	assert not tanda(d), d["tanda"]

	# a face between two trucks close behind is nobody's; a tag keeps its own plate
	gate("11:00:00", process="YES", opened_by="PASS", direction="IN", plate="D 3 CEK", lane="IN-1", until=f"{H} 11:00:40")
	gate("11:00:30", process="YES", opened_by="PASS", direction="IN", plate="D 4 CEK", lane="IN-1", until=f"{H} 11:00:50", reason="CLOSE_BEHIND")
	gate("10:59:00", "TAG", {"plate": "D 3 CEK"}, lane="IN-1")
	gate("10:59:30", "FACE", {"result": "MATCH"}, lane="IN-1")
	r = {b["plat"]: b for b in _hari(A, hari)["bagian"]["periksa"]}
	assert (r["D 3 CEK"]["rfid"]["s"], r["D 3 CEK"]["wajah"]["s"], r["D 4 CEK"]["rfid"]["s"], r["D 4 CEK"]["wajah"]["s"]) == ("lolos", "kosong", "kosong", "kosong"), r

	# no process: a tag of no truck is no pass, the plate read from the recording says so, and why nothing is certain
	def lewat_uji(plat, arah, tag=None, seen=("loop", "camera", "tag"), **k):
		at = f"2026-12-22 {k.pop('jam')}"
		k = {"process": "UNKNOWN", "opened_by": "UNKNOWN", "reason": "EDGE_GAP", **k}
		return gate(at, data={"seen_by": list(seen), "plate_by": k.pop("oleh", "camera")}, plate=plat, tag_plate=tag, direction=arah, lane="IN-1", **k)

	gate("2026-12-22 07:59:50", "TAG", {"plate": None}, lane="IN-1")
	lewat_uji("D 1 REK", "IN", jam="08:00:00")
	lewat_uji("D 2 REK", "IN", jam="09:00:00", oleh="claude", seen=["camera"])
	lewat_uji("D 3 REK", "OUT", jam="10:00:00")  # the tag was first seen by another lane's reader: `seen_by` alone says it
	lewat_uji("D 4 REK", "IN", "D 44 REK", jam="11:00:00")
	lewat_uji(None, "IN", "D 5 REK", jam="12:00:00")
	v6 = kunjungan("D 6 REK", "2026-12-22 06:00:00", "2026-12-22 13:00:00", penanda="ANPR_MISS,FACE_MISMATCH")
	x = _hari(A, getdate("2026-12-22"))
	r = {(b["plat"], b["arah"]): b for b in x["bagian"]["periksa"]}
	teks = lambda *k: [r[k][c]["t"] for c in CEK]  # noqa: E731
	assert teks("D 1 REK", "Masuk") == [TAG_ASING, "Terbaca dari rekaman", "Tidak tercatat", "Tidak tercatat", "Tidak pasti"], teks("D 1 REK", "Masuk")
	assert (r["D 1 REK", "Masuk"]["rfid"]["s"], r["D 1 REK", "Masuk"]["sebab"]) == ("gagal", kejadian.SEBAB["EDGE_GAP"])
	assert teks("D 2 REK", "Masuk")[:2] == ["Tidak tercatat", "Terbaca dari rekaman"] and "AI" in r["D 2 REK", "Masuk"]["plat_"]["ket"]
	assert teks("D 3 REK", "Keluar") == [TAG_ASING, "Terbaca dari rekaman", "Tidak dicek", "Tidak dicek", "Tidak pasti"], teks("D 3 REK", "Keluar")
	assert "D 44 REK" in r["D 4 REK", "Masuk"]["rfid"]["ket"] and r["D 4 REK", "Masuk"]["rfid"]["s"] == "ragu"
	assert r["", "Masuk"]["rfid"]["s"] == "lolos" and "D 5 REK" in r["", "Masuk"]["rfid"]["ket"]
	assert [r["D 6 REK", a]["plat_"]["s"] for a in ("Masuk", "Keluar")] == ["gagal", "tidak"], (v6, "the entry's flags are not the exit's")
	assert "5 lagi belum pasti" in kartu(x)["tanpa"]["ket"] and "5 kendaraan lain belum pasti" in x["catatan"]["tanpa"], kartu(x)["tanpa"]

	# a person or a motorcycle at the post, and a passing still being checked: told in the timeline, no vehicle, no flag
	D = "2026-12-21"
	lama, kini[0] = kini[0], get_datetime(f"{D} 09:00:00")
	gate(f"{D} 08:00:00", process="UNKNOWN", opened_by="HAND", reason="NO_VEHICLE", lane="IN-1")
	gate(f"{D} 08:10:00", process="UNKNOWN", opened_by="NOT_APP", reason="MOTORCYCLE", lane="IN-1")
	gate(f"{D} 08:20:00", process="NO", opened_by="HAND", photo_note="WAITING", lane="IN-1")
	x = _hari(A, getdate(D))
	assert (kartu(x)["kendaraan"]["nilai"], kartu(x)["tanpa"]["nilai"]) == (0, 0) and not tanda(x) and not x["bagian"]["tanpa"], (kartu(x), x["tanda"])
	assert [b["proses"] for b in x["bagian"]["periksa"]] == ["Sedang dicek"], x["bagian"]["periksa"]
	t = [(b["teks"], b["nada"]) for b in x["bagian"]["waktu"]]
	assert ("Loop menyala, tidak ada kendaraan", "") in t and ("Motor di depan palang", "") in t, t
	assert any("sedang dicek" in a and not n for a, n in t), t
	kini[0] = get_datetime(f"{D} 12:00:00")
	assert {"tanpa-proses", "palang-hand"} <= tanda(_hari(A, getdate(D))), "a PC that never finished hides a passing"
	kini[0] = lama

	# without the process, at the day's edges; the figures are kejadian's own
	foto_ = "/private/files/rahasia-pantau.webp"
	gate("00:00:00", process="NO", opened_by="HAND", plate="D 5 CEK", lane="IN-1")
	gate("23:59:59.500000", process="NO", opened_by="NOT_APP", lane="IN-1", foto_cctv=foto_)
	gate("2026-12-27 23:59:59.900000", process="NO", opened_by="EMERGENCY", lane="IN-1")
	gate("2026-12-29 00:00:00", process="NO", opened_by="EMERGENCY", lane="IN-1")
	kini[0] = get_datetime("2026-12-29 12:00:00")
	d, lap = _hari(A, hari), kejadian.laporan(A, H, H)
	k = kartu(d)
	assert (k["tanpa"]["nilai"], k["kendaraan"]["nilai"]) == (lap["kartu"]["tanpa"], lap["kartu"]["total"]) == (2, 6), (k, lap["kartu"])
	assert k["tanpa"]["kemarin"] == 1 and len(d["bagian"]["tanpa"]) == 2 and tanda(d) == {"tanpa-proses", "palang-hand"}, d["tanda"]
	assert all(b["at"].startswith(H) for t in ("waktu", "periksa", "tanpa", "data") for b in d["bagian"][t])

	# an outage: "minimal", and the flag from 15 minutes
	x = gate("13:00:00", "DEVICE", {"device": "rfid:RFID-1"}, until=f"{H} 13:14:00")
	d = _hari(A, hari)
	assert kartu(d)["alat"]["nilai"] == 14 and "alat-putus" not in tanda(d) and kartu(d)["kendaraan"]["awalan"] == ""
	frappe.db.set_value(kejadian.DT, x, {"until": f"{H} 13:15:00", "data": json.dumps({"device": "io:RELAY-1"})}, update_modified=False)
	d = _hari(A, hari)
	assert "alat-putus" in tanda(d) and kartu(d)["kendaraan"]["awalan"] == "minimal" and "15 menit" in kartu(d)["kendaraan"]["ket"], kartu(d)
	assert next(b for b in d["bagian"]["alat"] if b["id"] == "io:RELAY-1")["rincian"] == "13.00 sampai 13.15"
	# a day nobody watched and nothing seen: no figure, not 0
	gate("2026-12-25 23:00:00", "SYSTEM", {"what": "EDGE_GAP"}, until="2026-12-27 01:00:00")
	k = kartu(_hari(A, getdate("2026-12-26")))
	assert k["kendaraan"]["nilai"] is None and "tidak terpantau" in k["kendaraan"]["ket"], k["kendaraan"]
	assert kartu(_hari(A, getdate("2026-12-24")))["kendaraan"]["nilai"] is None, "a day without any event"

	# ---- data made and changed, by whom; the PC's account is no person
	pc = "spbe-cek-pa-uji@pc-spbe.invalid"
	baris("Perusahaan SPBE", nama="PT Baru", created_at=f"{H} 07:00:00", updated_at=f"{H} 07:00:00", owner=op, modified_by=op)
	baris("Kendaraan SPBE", plate_display="D 6 CEK", created_at="2026-12-01 07:00:00", updated_at=f"{H} 07:10:00", owner=pc, modified_by=pc)
	baris("Awak SPBE", nama="Dihapus", created_at=f"{H} 07:00:00", updated_at=f"{H} 07:00:00", deleted_at=f"{H} 08:00:00")
	baris("Awak SPBE", spbe=B, nama="SPBE Lain", created_at=f"{H} 07:00:00", updated_at=f"{H} 07:00:00")
	dok = baris("Dokumen SPBE", type="LO", number="LO/CEK/1", sumber="Import Excel", dibuat_oleh="Siti", created_at="2026-12-27 07:00:00", baris_excel=json.dumps({"x": rahasia}))
	baris("Riwayat Dokumen SPBE", spbe=None, dokumen=dok, waktu=f"{H} 07:20:00", oleh="Siti", asal="Cloud", alasan="salah ketik", owner="mor3@contoh.test")
	d = _hari(A, hari)
	assert sorted((b["jenis"], b["nama"], b["aksi"], b["asal"]) for b in d["bagian"]["data"]) == [
		("Kendaraan", "D 6 CEK", "Diubah", "Tablet"), ("Perusahaan", "PT Baru", "Dibuat", "Cloud"), ("SPA/LO", "LO LO/CEK/1", "Diubah", "Cloud"),
	], d["bagian"]["data"]  # fmt: skip
	assert (kartu(d)["data"]["nilai"], kartu(d)["data"]["kemarin"]) == (1, 1), kartu(d)["data"]
	p = {b["id"]: b for b in d["bagian"]["pakai"]}
	assert p[op]["data"] == 1 and p["mor3@contoh.test"]["peran"] == "Bukan akun lokasi" and pc not in p, p

	# ---- the other flags
	frappe.db.delete("Activity Log", {"user": op})
	assert "tanpa-login" in tanda(_hari(A, hari))

	# ---- who used the gate's tablet
	d = _hari(A, hari)
	assert "belum terkirim" in d["catatan"]["pakai"] and not any(b["id"].startswith("tablet:") for b in d["bagian"]["pakai"])
	budi = {"who": "SPV-007", "name": "Budi Uji", "role": "Petugas Gate"}
	gate("07:00:00", "SIGN_IN", {"result": "wrong", **budi})
	gate("07:00:30", "SIGN_IN", {"result": "ok", **budi})
	gate("07:01:00", "SIGN_IN", {"result": "wrong"})  # a code of nobody
	gate("07:30:00", "STAFF_ACTION", {"what": "VEHICLE", "act": "ADD", **budi})
	gate("07:31:00", "STAFF_ACTION", {"what": "SCAN", **budi}, lane="IN-1")
	gate("07:32:00", "STAFF_ACTION", {"what": {"x": 1}, "act": ["ADD"], "who": 5})  # shapes the contract never names
	gate("15:00:00", "SIGN_OUT", budi)
	gate("2026-12-29 00:00:00", "SIGN_IN", {"result": "ok", **budi})
	d = _hari(A, hari)
	p = {b["id"]: b for b in d["bagian"]["pakai"]}
	x = p["tablet:SPV-007"]
	assert (x["nama"], x["kali"], x["gagal"], x["data"], x["awal"]) == ("Budi Uji (SPV-007)", 1, 1, 1, f"{H} 07:00:30"), x
	assert p["tablet:"]["nama"] == "Kode tidak dikenal" and p["tablet:"]["gagal"] == 1, p["tablet:"]
	assert kartu(d)["pakai"]["nilai"] == 1 and "tanpa-login" not in tanda(d) and "belum terkirim" not in d["catatan"]["pakai"], kartu(d)["pakai"]
	x = {b["teks"]: b["oleh"] for b in d["bagian"]["waktu"]}
	for teks in ("Login di tablet gate", "Gagal login di tablet gate", "Menambah kendaraan di tablet gate", "Menekan Mulai scan di IN-1", "Keluar dari tablet gate"):
		assert teks in x, (teks, x)
	assert x["Menambah kendaraan di tablet gate"] == "Budi Uji (SPV-007)"
	for i in range(2):
		baris("Override SPBE", attempt_id=f"x{i}", hold_code="RFID_MISSING", action="ALLOW", plate=f"D 7{i} CEK", created_at=f"{H} 12:0{i}:00")
		kunjungan(f"D 7{i} CEK", f"{H} 12:0{i}:30", in_attempt_id=f"x{i}")
	d = _hari(A, hari)
	assert "banyak-izin" in tanda(d), d["tanda"]
	frappe.db.delete("Override SPBE", {"spbe": A, "attempt_id": "x1"})
	assert "banyak-izin" not in tanda(_hari(A, hari)), "two trucks are not many"
	assert "tanpa-kunjungan" in tanda(_hari(A, getdate("2026-12-27"))) and "tanpa-kunjungan" not in tanda(d)
	kini[0] = get_datetime(f"{H} 23:30:00")
	nama_pc = cctv._pc_uji(A, "Aktif", kini[0])
	assert not {"pc-diam", "data-tertahan"} & tanda(_hari(A, hari))
	frappe.db.set_value(perangkat.DOCTYPE, nama_pc, "tertua", "2026-12-28 22:31:00")
	assert "data-tertahan" not in tanda(_hari(A, hari))
	frappe.db.set_value(perangkat.DOCTYPE, nama_pc, {"tertua": "2026-12-28 22:29:00", "terakhir_lapor": "2026-12-28 20:00:00"})
	d = _hari(A, hari)
	assert {"pc-diam", "data-tertahan"} <= tanda(d) and next(b for b in d["bagian"]["alat"] if b["id"] == "edge:")["kode_keadaan"] == "putus", d["tanda"]

	# ---- the doors: pages, search, sort, filters, bad parameters, photos, nothing secret
	kini[0] = get_datetime("2026-12-29 12:00:00")
	x = daftar("periksa", A, H, per=10, urut="at", turun=0)
	assert x["total"] == len(d["bagian"]["periksa"]) and [b["at"] for b in x["baris"]] == sorted(b["at"] for b in x["baris"]), x["total"]
	assert daftar("periksa", A, H, cari="d1cek")["total"] == 2 and daftar("periksa", A, H, cari="tidak ada")["total"] == 0
	assert {b["plat"] for b in daftar("periksa", A, H, saring='{"hasil": "izin"}')["baris"]} == {"D 2 CEK", "D 5 CEK", "D 70 CEK"}
	assert daftar("periksa", A, H, urut="plat", turun=1)["baris"][-1]["plat"] == "", "empty values stay last"
	detik = [{"at": f"{H} 07:00:00", "n": n} for n in "ab"]
	assert ["".join(b["n"] for b in _urutkan(detik, "at", t)) for t in (1, 0)] == ["ba", "ab"], "one second keeps its order"
	asing = lambda b: (b["baris"], b["total"])  # noqa: E731
	for salah in (("periksa", "TIDAK-ADA"), ("periksa", ["like", "%"]), ("_hari", A), ("", A)):
		assert asing(daftar(*salah, H)) == ([], 0), salah
	assert daftar("waktu", A, H, saring="[1]", urut="name; drop", per="x", mulai=-5, turun="x")["total"]
	assert daftar("waktu", A, H, saring="[" * 900)["total"] and daftar("waktu", A, H, saring='{"jenis": ["masuk"]}')["total"]
	assert ringkasan("TIDAK-ADA", H)["kartu"] == [] and ringkasan(A, "2099-01-01")["tanggal"] == "2026-12-29"
	try:
		ringkasan(A, "bukan tanggal")
		raise AssertionError("a bad date was accepted")
	except frappe.ValidationError:
		frappe.clear_messages()
	assert any(b["foto"] == [foto_] for b in daftar("tanpa", A, H)["baris"])
	from unittest.mock import patch

	with patch.object(cctv, "boleh_lihat", lambda *a: False):
		x = daftar("tanpa", A, H)
		assert not x["boleh_foto"] and foto_ not in json.dumps(x, default=str), "a photo without the CCTV right"
	lap = laporan_layar.susun("pantau_spbe", {"spbe": A, "tanggal": H})
	assert [b["judul"] for b in lap["bagian"]] == ["Kendaraan", "Tanpa proses", "Data", "Login", "Alat", "Semua kejadian"]
	assert len(laporan.xlsx(lap)) > 1000 and laporan.pdf(lap)[:5] == b"%PDF-"
	semua = json.dumps([_hari(A, hari), ringkasan(A, H), *(daftar(b, A, H, per=100) for b in BAGIAN), lap], default=str)
	assert rahasia not in semua and foto_ not in json.dumps(lap, default=str) and "epc" not in semua.lower()

	# ---- a Pemantau SPBE of A: our own answers for A, nothing of B by any door, nothing at all with its site taken away
	lain = gate("20:00:00", spbe=B, plate="B 9 LAIN")
	milik = frappe.get_all(kejadian.DT, {"spbe": A}, pluck="name", limit=1)[0]
	dekat = gate("13:00:30", "TAG", {})  # beside the relay that dropped at 13.00
	alat = frappe.get_all(kejadian.DT, {"spbe": A, "code": ("in", kejadian.AWALAN_ALAT)}, pluck="name")
	assert {"DEVICE"} <= {x["code"] for x in kejadian.rinci(dekat)["sekitar"]}, "no device beside the event to hide"
	kami, isi_kami = ringkasan(A, H), {b: daftar(b, A, H, per=100) for b in BAGIAN}
	assert kami["tanda"] and kami["pc"] and isi_kami["alat"]["total"] and any(b["jenis"] == "alat" for b in isi_kami["waktu"]["baris"]), "nothing to hide"
	pantau = "cek-pantau@contoh.invalid"
	assert not frappe.db.exists("User", pantau), f"{pantau} exists: delete the leftover test user"
	frappe.get_doc({"doctype": "User", "email": pantau, "first_name": "Cek Pantau", "send_welcome_email": 0, "roles": [{"role": peran.PEMANTAU_SPBE}]}).insert()
	peran.atur_pantau(pantau, [pf])
	# first with Pantau SPBE alone: the devices' own rows are Kejadian Gate's (`data_kendaraan`)
	akses._tulis({**akses.BAWAAN, peran.PEMANTAU_SPBE: frozenset({"login", "unduh", "pantau_spbe"})})
	frappe.set_user(pantau)
	akses.lupa()
	d = ringkasan(None, H)
	assert [s.name for s in d["spbe"]] == [A] and d["pilih"] == A, d["spbe"]
	assert d["tanda"] == d["pc"] == [] and d["kartu"] == [k for k in kami["kartu"] if k["kunci"] != "alat"], "its cards, no flags, no devices"
	assert asing(daftar("alat", A, H)) == ([], 0), "the devices' tab"
	w = daftar("waktu", A, H, per=100)
	assert w["baris"] == [b for b in isi_kami["waktu"]["baris"] if b["jenis"] != "alat"] and "alat" not in dict(w["opsi"]["jenis"]), "its timeline"
	assert all(daftar(b, A, H, per=100) == isi_kami[b] for b in BAGIAN if b not in ("alat", "waktu")), "a Pemantau SPBE's rows are not ours"
	lap = laporan_layar.susun("pantau_spbe", {"spbe": A, "tanggal": H})
	assert [b["judul"] for b in lap["bagian"]] == ["Kendaraan", "Tanpa proses", "Data", "Login", "Semua kejadian"], lap["bagian"]
	assert not lap["poin"] and "Alat" not in json.dumps([lap["kpi"], lap["bagian"][-1]], default=str), "devices in its report"
	assert len(laporan.xlsx(lap)) > 1000 and laporan.pdf(lap)[:5] == b"%PDF-"
	assert ringkasan(B, H)["kartu"] == [] and all(asing(daftar(b, B, H)) == ([], 0) for b in BAGIAN), "another SPBE's day"
	assert frappe.get_list(kejadian.DT, filters={"spbe": A, "code": "SIGN_IN"}), "a Pemantau SPBE reads who used the tablet"
	assert kejadian.rinci(milik)["kejadian"] and not kejadian.rinci(lain)["kejadian"], "rinci"
	sekitar = {x["code"] for x in kejadian.rinci(dekat)["sekitar"]}
	assert not sekitar & set(kejadian.AWALAN_ALAT), f"devices around an event: {sekitar}"
	assert not frappe.get_list(kejadian.DT, filters={"code": ("in", kejadian.AWALAN_ALAT)}), "devices in a list"
	assert alat and not any(frappe.has_permission(kejadian.DT, "read", x) or kejadian.rinci(x)["kejadian"] for x in alat), "a device's own row"
	try:
		laporan_layar.susun("pantau_spbe", {"spbe": B, "tanggal": H})
		raise AssertionError("another SPBE's report")
	except ValueError:
		pass
	for f in (lambda: kejadian.lewat(A, H, H), lambda: kejadian.semua(A, H, H), lambda: laporan_layar.susun("kejadian_gate", {"spbe": A})):
		try:
			f()
			raise AssertionError("a Pemantau SPBE read another screen")
		except frappe.PermissionError:
			frappe.clear_messages()
	# with SPBE's whole menu (the defaults since 2026-12-31): Kejadian Gate with its devices, still A alone
	frappe.set_user("Administrator")
	akses._tulis(akses.BAWAAN)
	frappe.set_user(pantau)
	assert set(frappe.get_list(kejadian.DT, filters={"code": ("in", kejadian.AWALAN_ALAT)}, pluck="spbe")) == {A}, "devices in Kejadian Gate"
	assert [s.name for s in kejadian.lewat(A, H, H)["spbe"]] == [A], "Kejadian Gate's SPBEs"
	assert not kejadian.lewat(B, H, H)["total"] and not kejadian.rinci(lain)["kejadian"], "another SPBE's Kejadian Gate"
	assert ringkasan(A, H)["tanda"] == [], "the flags are our System Managers' only"
	frappe.set_user("Administrator")
	peran._tulis(pantau, [])
	frappe.set_user(pantau)
	assert ringkasan(A, H)["spbe"] == [] and ringkasan(A, H)["kartu"] == [] and not kejadian.rinci(milik)["kejadian"], "no site: no rows"
	frappe.set_user("Administrator")

	# ---- who: our own System Manager and a Pemantau SPBE only, and a limit
	staf = frappe.get_all(kejadian.DT, {"spbe": A, "code": ("in", kejadian.PETUGAS)}, pluck="name")
	assert len(staf) == 8, staf
	for user in ("operator@chunur.test", "pertamina@contoh.test", "mor3@contoh.test", "Guest"):
		frappe.set_user(user)
		if user != "Guest":  # reads A's events, never who used the tablet, by any door
			ada = {r.code for r in frappe.get_list(kejadian.DT, filters={"spbe": A}, fields=["code"], limit_page_length=0)}
			assert "PASSAGE" in ada and not ada & set(kejadian.PETUGAS), (user, ada)
			assert not any(frappe.has_permission(kejadian.DT, "read", s) for s in staf), user
			assert not kejadian.rinci(staf[0])["kejadian"] and kejadian.semua(A, H, H, code="SIGN_IN")["total"] == 0, user
			assert "SIGN_IN" not in kejadian.semua(A, H, H)["label"]["code"], user
		for f in (lambda: ringkasan(A, H), lambda: daftar("waktu", A, H), lambda: laporan_layar.susun("pantau_spbe", {"spbe": A})):
			try:
				f()
			except frappe.PermissionError:
				frappe.clear_messages()
				continue
			raise AssertionError(f"{user} read Pantau SPBE")
	frappe.set_user("Administrator")
	from bpt.replikasi import konfig_uji

	for mode in ("salinan", "sumbr"):
		with konfig_uji(bpt_mode=mode):
			try:
				ringkasan(A, H)
				raise AssertionError(f"open in {mode}")
			except frappe.PermissionError:
				frappe.clear_messages()
	frappe.cache.set(frappe.cache.make_key("bpt_pantau:Administrator"), BATAS, ex=60)
	try:
		ringkasan(A, H)
		raise AssertionError("no call limit")
	except frappe.ValidationError:
		frappe.clear_messages()
