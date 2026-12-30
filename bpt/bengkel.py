"""Bengkel Baru: our team registers a bengkel (a BPT company), and later its owner and its machine, from Desk on
the cloud (design: docs/superpowers/specs/2026-11-06-bengkel-baru-design.md, Abel 2026-11-06).

Why: after deploy our team never goes into the server's terminal again; the terminal is only for `make setup-*`
(Abel 2026-11-06). Before this a bengkel's Company, gudang, Plant Floor and Workstations existed only through
the sample path of `seed_demo`. `buat_bengkel` builds them through the same code (`setup.pasang_situs`, with
`contoh` False: `bpt_data_contoh` 0, no sample retests, stock or DOs), so the seed and the screen never diverge.

Who: mode exactly sumber (the cloud; a typo closes it) and a caller that is Administrator or whose own Has Role
rows hold System Manager (`akun.peran_user`, never `frappe.get_roles`). On the cloud both sign in only with a
verified OTP and their tokens are refused (`auth.saring_token`), so every call is a cookie session with an OTP
behind it. Every method starts with `_jaga(aksi)`; a refusal is `akun._tidak`'s one text, the reason only in
`logs/bpt.akun.log`.

Names: a PT on Pertamina's registered list (`alokasi.terdaftar()`) is picked from it (`dari_daftar` 1, stored
under exactly the registered spelling); a typed name that folds (`lipat_nama`: spaces trimmed and collapsed,
upper case) to a registered one or to an existing Company or Plant Floor is refused, so a pick and a match land
on the same Alokasi row and BPT Live's map shows one dot. `alokasi.sinkron` matches with the same fold.

After the bengkel: `buat_pemilik` (one enabled owner per bengkel), `reset_pemilik` (a lost phone: OTP forgotten,
new temporary password), `ubah_paket` and `aktifkan` (`Plant Floor.bpt_nonaktif`, per site: deactivation disables
the site's operators and PCs' accounts and the owner once no site of its is active, and ends their sessions;
reactivation brings back only the owners and PCs deactivation switched off). A PC (a machine or a SPBE gate) is added with `perangkat.tambah` (a one-time code, not
a key; Phase 2), and `daftar` lists each bengkel's PCs. A deactivated site refuses the methods that name it
(`buat_pemilik`, `perangkat.tambah`, the owner's operator screen); `aktifkan`, `ubah_paket` and `daftar` stay open. A temporary password (typed in `pwd_sementara` or random) is in that one response only:
those methods run under `akun._tertutup`, and no audit line holds one.

Validation errors (`Salah`) carry the field they belong to: the exception's `field`, and the response key
`KUNCI_SALAH` ("bpt_salah") set to that field name before the throw, so `frappe.call({..., silent: true})`'s
error handler reads `r.bpt_salah` (the HTTP 417 body) and the bundle writes the text (`exc_type` "Salah", the
message in `_server_messages`) under that field, with no dialog. Anything else that fails half way rolls the
whole creation back to a savepoint and answers `GAGAL` (the class name only to bpt.akun.log, never
`frappe.log_error`, which would store the request form).
"""

import json
import math
import re
import sys

import frappe

from bpt import akun_pc, alokasi, peran, perangkat, setup, stok, utils
from bpt.replikasi import akun, konfig, mode

KUNCI_SALAH = "bpt_salah"  # response key: the field a validation error belongs to (the bundle reads it)
JUDUL_SALAH = "Data tidak valid"
GAGAL = "Gagal memproses. Coba lagi."  # akun._tertutup's text
TEKS_TERDAFTAR = "PT ini sudah ada di daftar Pertamina, pilih dari daftar."
TEKS_ADA = "PT ini sudah terdaftar sebagai bengkel."
TEKS_ADA_PEMILIK = "Bengkel ini sudah punya pemilik aktif. Pakai Reset OTP Pemilik."
TEKS_EMAIL_ADA_PEMILIK = (
	"Email ini sudah dipakai. Kalau orangnya pemilik lokasi lain, centang \"Pakai akun pemilik yang sudah ada\"."
)
TEKS_PEMILIK_PT = "PT ini sudah punya pemilik ({email}). Pakai akun pemilik PT ini."  # one owner account per PT
TEKS_LOKASI_NONAKTIF = "Lokasi PT ini nonaktif. Aktifkan dulu."
TEKS_BUKAN_PEMILIK = "Akun ini bukan pemilik bengkel atau SPBE yang aktif."
TEKS_KODE_SPBE_ADA = "Kode ini sudah dipakai SPBE lain."
# an owner's own roles, all of them: a BPT's, an SPBE's, or both (one person running a BPT and an SPBE as two PTs,
# Jesse 2026-10-30; Abel 2026-12-07: an SPBE-only PT is onboarded from this page too)
PERAN_PEMILIK = frozenset({peran.PEMILIK, peran.PEMILIK_SPBE, peran.MAX})
JENIS = ("BPT", "SPBE")  # Plant Floor.bpt_jenis
PEMILIK_JENIS = {"BPT": peran.PEMILIK, "SPBE": peran.PEMILIK_SPBE}  # the owner role a site's jenis gives
OPERATOR_JENIS = {"BPT": peran.OPERATOR, "SPBE": peran.OPERATOR_SPBE}
PAKET = ("Pro", "Max")
RE_KODE = re.compile(r"^[A-Z0-9]{2,5}$")  # abbreviation and BPT code (the gudang is "Gudang BPT - <abbr>")
TEKS_MAKS = 140
LINTANG = (-11.0, 6.0)  # Indonesia's box (design, call 2)
BUJUR = (95.0, 141.0)


class Salah(frappe.ValidationError):
	"""A refused input, carrying the form field it belongs to."""

	def __init__(self, field: str = "", teks: str = ""):
		super().__init__(teks)
		self.field = field


def _salah_di(field: str, teks: str):
	"""Refuse `field` with `teks`: the field into the response (the bundle reads it), then Frappe's throw (the text in
	`_server_messages`, HTTP 417)."""
	frappe.local.response[KUNCI_SALAH] = field
	frappe.throw(teks, Salah(field, teks), title=JUDUL_SALAH)


def lipat_nama(s: str) -> str:
	"""The fold a PT name is matched by: spaces trimmed and collapsed, upper case (`alokasi.sinkron`, the bundle's
	`denganSalinan` and `buat_bengkel` use the same)."""
	return " ".join(s.split()).upper()


def _jaga(aksi: str, target: str = "") -> str:
	"""First line of every method: the cloud, and Administrator or a System Manager by its own Has Role rows.
	Returns the caller."""
	pengguna = frappe.session.user
	if mode() != "sumber":
		akun._tidak(aksi, target, "mode")
	if not pengguna or pengguna == "Guest":
		akun._tidak(aksi, target, "tamu")
	if pengguna != "Administrator" and akun.SYSMAN not in akun.peran_user(pengguna):
		akun._tidak(aksi, target, "bukan-admin")
	return pengguna


# ---------- validation ----------


def _teks(nilai, field: str, label: str, wajib: bool) -> str:
	teks = f"{label} {'1' if wajib else '0'} sampai {TEKS_MAKS} karakter, tanpa tanda < > \" ' & `."
	if nilai is None and not wajib:
		return ""
	if not isinstance(nilai, str):
		_salah_di(field, teks)
	nilai = " ".join(nilai.split())
	if (
		(wajib and not nilai)
		or len(nilai) > TEKS_MAKS
		or akun.RE_KONTROL.search(nilai)
		or any(c in nilai for c in utils.NAMA_HTML)
	):
		_salah_di(field, teks)
	return nilai


def _nama_bengkel() -> set[str]:
	return {lipat_nama(n) for dt in ("Company", "Plant Floor") for n in frappe.get_all(dt, pluck="name")}


def _cek_nama_pt(nilai, data: dict) -> str:
	if data["dari_daftar"]:
		# a pick: exactly the registered spelling, which then is the Company and Plant Floor name
		if not isinstance(nilai, str) or nilai not in {t["nama"] for t in alokasi.terdaftar()}:
			_salah_di("nama_pt", "Pilih PT dari daftar Pertamina.")
	else:
		nilai = _teks(nilai, "nama_pt", "Nama PT", True)
		if lipat_nama(nilai) in {lipat_nama(t["nama"]) for t in alokasi.terdaftar()}:
			_salah_di("nama_pt", TEKS_TERDAFTAR)
	if lipat_nama(nilai) in _nama_bengkel():
		_salah_di("nama_pt", TEKS_ADA)
	return nilai


def _cek_singkatan(nilai, data: dict) -> str:
	if not isinstance(nilai, str) or not RE_KODE.match(nilai):
		_salah_di("singkatan", "Singkatan harus 2 sampai 5 huruf besar atau angka, tanpa spasi atau tanda hubung.")
	if frappe.db.exists("Company", {"abbr": nilai}):
		_salah_di("singkatan", "Singkatan ini sudah dipakai perusahaan lain.")
	return nilai


def _cek_kode(nilai, data: dict) -> str:
	if not isinstance(nilai, str) or not RE_KODE.match(nilai):
		_salah_di("kode", "Kode harus 2 sampai 5 huruf besar atau angka, tanpa spasi atau tanda hubung.")
	if frappe.db.exists("Plant Floor", {"bpt_kode": nilai}):
		_salah_di("kode", "Kode ini sudah dipakai.")
	# `pasang_situs` names the stations "<kode>-NN <name>": a leftover station of that code would clash with the new
	# bengkel's (the code is [A-Z0-9], no LIKE wildcard)
	if frappe.db.sql("select name from `tabWorkstation` where name like %s limit 1", (f"{nilai}-%",)):
		_salah_di("kode", "Kode ini sudah dipakai stasiun lain.")
	return nilai


def _cek_mor(nilai, data: dict) -> int:
	teks = f"Pilih MOR {min(peran.MOR)} sampai {max(peran.MOR)}."
	if isinstance(nilai, bool) or not isinstance(nilai, int | str):
		_salah_di("mor", teks)
	try:
		n = int(nilai)
	except ValueError:
		_salah_di("mor", teks)
	if n not in peran.MOR:
		_salah_di("mor", teks)
	return n


def _koordinat(field: str, label: str, batas: tuple[float, float]):
	def cek(nilai, data: dict) -> float:
		teks = f"{label} harus antara {batas[0]:g} dan {batas[1]:g}."
		if isinstance(nilai, bool) or not isinstance(nilai, int | float | str):
			_salah_di(field, teks)
		try:
			x = float(nilai)
		except ValueError:
			_salah_di(field, teks)
		if not math.isfinite(x) or not batas[0] <= x <= batas[1]:
			_salah_di(field, teks)
		return x

	return cek


def _cek_paket(nilai, data: dict) -> str:
	if nilai not in PAKET:
		_salah_di("paket", "Pilih paket Pro atau Max.")
	return nilai


# checked in this order; each returns the cleaned value or raises `Salah` on its field
ATURAN = (
	("nama_pt", _cek_nama_pt),
	("singkatan", _cek_singkatan),
	("kode", _cek_kode),
	("mor", _cek_mor),
	("lintang", _koordinat("lintang", "Lintang", LINTANG)),
	("bujur", _koordinat("bujur", "Bujur", BUJUR)),
	("paket", _cek_paket),
	("kota", lambda nilai, data: _teks(nilai, "kota", "Kota", False)),
	("wilayah", lambda nilai, data: _teks(nilai, "wilayah", "Wilayah", False)),
)


def _periksa(data: dict) -> dict:
	hasil = {"dari_daftar": data["dari_daftar"]}
	for field, cek in ATURAN:
		hasil[field] = cek(data[field], hasil)
	return hasil


# ---------- methods ----------


def _pemilik(company: str, role: str = peran.PEMILIK) -> list[dict]:
	from frappe.twofactor import get_default

	keluar = []
	for u in _pengguna_peran(company, role):
		row = frappe.db.get_value("User", u, ["full_name", "enabled", akun.FIELD_SANDI], as_dict=True)
		keluar.append(
			{
				"email": u,
				"nama": row.full_name or "",
				"aktif": int(bool(row.enabled)),
				"terdaftar_otp": bool(get_default(f"{u}_otplogin")),
				# False: its roles sign in on the cloud by password alone (Setelan Akses `otp` off, Abel 2026-12-20)
				"wajib_otp": akun.perlu_otp(u),
				"sandi_sementara": bool(row.get(akun.FIELD_SANDI)),
			}
		)
	return keluar


def _pengguna_peran(company: str, role: str) -> list[str]:
	"""The users scoped to `company` (Company permission) whose own Has Role rows hold `role`."""
	kandidat = frappe.get_all(
		"User Permission", filters={"allow": "Company", "for_value": company}, pluck="user", distinct=True
	)
	return sorted(u for u in kandidat if role in akun.peran_user(u))


PC_KOLOM = (
	"name as nama", "jenis", "status", "kode_berlaku_sampai", "sertifikat_sampai", "terakhir_lapor", "antrian",
	"karantina", "versi_agen",
	# site PC updates (bpt/rilis.py): installed and target version, the auto switch, a pending "Update sekarang", the last result
	"versi_app", "versi_tujuan", "update_otomatis", "pembaruan_sekarang", "pembaruan_hasil", "pembaruan_waktu",
	"pembaruan_pesan",
)  # never `kode_hash` or `sidik`: the list is for the screen, not for the wire's secrets


def _pc(plant_floor: str) -> list[dict]:
	"""The BPT's site PCs (`Perangkat Lokasi`), newest first. The activation code's hash and the certificate
	fingerprint are not among the columns."""
	return frappe.get_all(
		perangkat.DOCTYPE, filters={"plant_floor": plant_floor}, fields=list(PC_KOLOM), order_by="creation desc"
	)


def _situs(jenis: str) -> list:
	return frappe.get_all(
		"Plant Floor",
		filters=peran.LOKASI | {"bpt_jenis": jenis},
		fields=[
			"name", "company", "bpt_kode", "bpt_mor", "bpt_kota", "bpt_wilayah", "bpt_lintang", "bpt_bujur",
			"bpt_nonaktif", "creation",
		],
		order_by="name asc",
	)


def saran_kode(company: str, jenis: str, abbr: str | None = None) -> str:
	"""The suggested code of a site added to `company`: `abbr` (a card passes its site's own code) plus S (SPBE) or B (BPT), cut to 5, upper.
	A 5-letter abbreviation cuts back to itself, and a code may be taken (a Plant Floor's `bpt_kode` or a gate row's
	name): then the first 4 letters plus the letter, then the first 3 plus the letter and a digit, the first free one
	(M3, 2026-12-17). `abbr` skips the Company read when the caller has it."""
	if abbr is None:
		abbr = frappe.db.get_value("Company", company, "abbr")
	abbr = (abbr or "").upper()
	suf = "S" if jenis == "SPBE" else "B"
	calon = [(abbr + suf)[:5], abbr[:4] + suf, *(abbr[:3] + suf + str(n) for n in range(2, 10))]
	for k in calon:
		if k != abbr and not frappe.db.exists("Plant Floor", {"bpt_kode": k}) and not frappe.db.exists("SPBE", k):
			return k
	return calon[0]  # all taken: the form's own refusal says so


def _situs_per_pt() -> dict[str, list]:
	"""Every site (BPT or SPBE) by company, oldest first: one query for all the cards' `saudara`."""
	peta: dict[str, list] = {}
	for s in frappe.get_all(
		"Plant Floor", filters=peran.LOKASI, fields=["name", "company", "bpt_jenis", "bpt_kode"], order_by="creation"
	):
		peta.setdefault(s.company, []).append(s)
	return peta


def _saudara(pf, peta: dict[str, list]) -> dict | None:
	"""The other site of the same company (one PT may run a BPT and an SPBE), or None."""
	s = next((x for x in peta.get(pf.company, []) if x.name != pf.name), None)
	return {"plant_floor": s.name, "jenis": s.bpt_jenis or "BPT", "kode": s.bpt_kode} if s else None


def _kartu(pf, jenis: str, peta: dict[str, list], gerbang: str | None = None) -> dict:
	"""One card of the page: a bengkel (jenis BPT, its PCs by Plant Floor) or an SPBE site (its PCs by its gate row).
	`peta` is `_situs_per_pt()`, read once by `daftar`."""
	c = frappe.db.get_value("Company", pf.company, ["abbr", "bpt_paket"], as_dict=True) or frappe._dict()
	saudara = _saudara(pf, peta)
	mor = (pf.bpt_mor or "").removeprefix("MOR ")
	if jenis == "BPT":
		pc = _pc(pf.name)
	elif gerbang:
		pc = frappe.get_all(perangkat.DOCTYPE, filters={"spbe": gerbang}, fields=list(PC_KOLOM), order_by="creation desc")
	else:
		pc = []
	operator = _pengguna_peran(pf.company, OPERATOR_JENIS[jenis])  # by company; the role splits BPT from SPBE
	return {
		"jenis": jenis,
		"company": pf.company,
		"singkatan": c.abbr or "",
		"paket": c.bpt_paket or "Max",  # blank counts as Max (CLAUDE.md, Packages)
		"plant_floor": pf.name,
		"dibuat": pf.creation,  # the page's Urutkan Terbaru/Terlama
		"lokasi": pf.name,  # the site's own name (the PT's name for its first site, `<PT> - SPBE`/`- BPT` for the second)
		"saudara": saudara,
		# from the site's own code (UJB -> UJBS), the PT's abbreviation only when it has none
		"saran_kode": None if saudara else saran_kode(pf.company, "SPBE" if jenis == "BPT" else "BPT", pf.bpt_kode or c.abbr or ""),
		"kode": pf.bpt_kode,
		"mor": int(mor) if mor.isdigit() else None,
		"kota": pf.bpt_kota or "",
		"wilayah": pf.bpt_wilayah or "",
		"lintang": pf.bpt_lintang,
		"bujur": pf.bpt_bujur,
		"nonaktif": int(bool(pf.bpt_nonaktif)),
		"pemilik": _pemilik(pf.company, PEMILIK_JENIS[jenis]),
		"operator": len(operator),
		"operator_email": operator,  # sorted by `_pengguna_peran`
		"pc": pc,
	}


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""Every bengkel (a Plant Floor with a BPT code and its Company) with its owners, operator count, operators' e-mails
	(`operator_email`) and PCs (`pc`);
	the registered PTs that are not a bengkel yet (the form's pick); whether PCs can be activated here: the device
	host's gate secret set and the device CA usable (the config values themselves are never sent); the SPBEs (Tambah
	PC's pick for a PC SPBE) and the SPBE PCs (`pc_spbe`, which belong to a SPBE, not a bengkel)."""
	_jaga("bengkel:daftar")
	peta = _situs_per_pt()
	bengkel = [_kartu(pf, "BPT", peta) for pf in _situs("BPT")]  # an SPBE is no bengkel
	baris_gerbang = frappe.get_all(
		"SPBE", filters={"plant_floor": ("is", "set")}, fields=["name", "plant_floor", "daftar_tablet"]
	)
	gerbang = {g.plant_floor: g.name for g in baris_gerbang}
	tablet = {g.plant_floor: int(bool(g.daftar_tablet)) for g in baris_gerbang}
	# an SPBE site (Plant Floor jenis SPBE): the same card as a bengkel, its PCs those of its gate row (`SPBE`)
	situs_spbe = [
		{**_kartu(pf, "SPBE", peta, gerbang.get(pf.name)), "gerbang": gerbang.get(pf.name), "daftar_tablet": tablet.get(pf.name, 0)}
		for pf in _situs("SPBE")
	]
	ada = _nama_bengkel()
	terdaftar = [
		{"nama": t["nama"], "mor": t["mor"], "kota": t.get("kota") or "", "lat": t.get("lat"), "lon": t.get("lon")}
		for t in alokasi.terdaftar()
		if lipat_nama(t["nama"]) not in ada
	]
	# activation needs only the gate secret and the CA (Phase 4 Task 2)
	pc_aktif = bool(konfig("bpt_perangkat_gerbang")) and perangkat.ca_siap()
	spbe = frappe.get_all("SPBE", fields=["name as nama", "nama_spbe", "mor", "plant_floor"], order_by="name asc")
	pc_spbe = frappe.get_all(
		perangkat.DOCTYPE,
		filters={"jenis": "SPBE"},
		fields=[*PC_KOLOM, "spbe"],
		order_by="creation desc",
	)
	return {
		"bengkel": bengkel,
		"situs_spbe": situs_spbe,  # the SPBE tab's cards (Abel 2026-12-07)
		"terdaftar": terdaftar,
		"pc_aktif": pc_aktif,
		"spbe": spbe,  # the Tambah PC dialog's pick for a PC SPBE
		"lokasi_spbe": _lokasi_spbe(),  # Daftar SPBE's pick: SPBE sites with no gate row yet
		"pc_spbe": pc_spbe,  # SPBE PCs belong to no bengkel: their own section, newest first
	}


@frappe.whitelist(methods=["POST"])
def buat_bengkel(
	nama_pt, singkatan, kode, mor, lintang, bujur, paket, kota="", wilayah="", dari_daftar=0
) -> dict:
	"""Register a bengkel: its Company (no accounting, the package), gudang, Plant Floor and the Workstations of its
	layout (`setup._tata`: the default 19 of `setup.STATIONS`, each with its role key), through `setup.pasang_situs`
	(the seed's code). Every check comes before the first write
	(`ATURAN`, each refusal a `Salah` on its field); the writes run under one savepoint, and any failure there
	(ERPNext's Company insert half way, a race on the abbreviation) rolls all of them back and answers `GAGAL`.
	The Plant Floor's doc_events log it and its Workstations for replication and give it its Alokasi row."""
	aksi = "bengkel:buat"
	_jaga(aksi, nama_pt if isinstance(nama_pt, str) else "")
	v = _periksa(
		{
			"nama_pt": nama_pt, "singkatan": singkatan, "kode": kode, "mor": mor, "lintang": lintang,
			"bujur": bujur, "paket": paket, "kota": kota, "wilayah": wilayah,
			"dari_daftar": dari_daftar in (1, "1"),
		}
	)
	pf = _pasang(aksi, v, "BPT")
	akun.audit(aksi, pf, company=v["nama_pt"], kode=v["kode"], paket=v["paket"], dari_daftar=v["dari_daftar"])
	return {"plant_floor": pf, "company": v["nama_pt"]}


@frappe.whitelist(methods=["POST"])
def buat_spbe(nama_pt, singkatan, kode, mor, lintang, bujur, paket, kota="", wilayah="") -> dict:
	"""Register an SPBE (Abel 2026-12-07: a PT that runs only an SPBE is onboarded here too, no terminal): its Company
	(no accounting, no gudang: an SPBE's stock is not BPT's), the Plant Floor jenis SPBE with its 8 stations
	(`setup.TATA_SPBE`, the seed's SPBE) and its gate row (DocType "SPBE", kode = the site's code, MOR = the site's,
	linked by `plant_floor`), so its owner and operator read its gate data and its PC SPBE can be added at once. The
	same checks and the same all-or-nothing savepoint as `buat_bengkel`; the name is typed (Pertamina's registered
	list holds BPTs) and must not fold to a registered BPT or an existing site. A PT that already runs a BPT gets its SPBE
	from `tambah_lokasi` instead; two separate PTs of one person share the owner (`buat_pemilik(akun_lama=1)`)."""
	aksi = "bengkel:buat_spbe"
	_jaga(aksi, nama_pt if isinstance(nama_pt, str) else "")
	v = _periksa(
		{
			"nama_pt": nama_pt, "singkatan": singkatan, "kode": kode, "mor": mor, "lintang": lintang,
			"bujur": bujur, "paket": paket, "kota": kota, "wilayah": wilayah, "dari_daftar": False,
		}
	)
	if frappe.db.exists("SPBE", v["kode"]):  # the gate row is named by the same code
		_salah_di("kode", TEKS_KODE_SPBE_ADA)
	pf = _pasang(aksi, v, "SPBE")
	akun.audit(aksi, pf, company=v["nama_pt"], kode=v["kode"], paket=v["paket"])
	return {"plant_floor": pf, "company": v["nama_pt"], "spbe": v["kode"]}


# The PT's sites, by a locking read (after the Company lock a second tab's new site is seen, `buat_pemilik`'s reason)
SQL_SITUS_PT = (
	"select name, coalesce(nullif(bpt_jenis, ''), 'BPT') as jenis, bpt_mor, bpt_lintang, bpt_bujur, bpt_kota,"
	" bpt_wilayah, bpt_nonaktif from `tabPlant Floor` where company = %s and ifnull(bpt_kode, '') != ''"
	" order by creation for update"
)


@frappe.whitelist(methods=["POST"])
def tambah_lokasi(company, jenis, kode, lintang=None, bujur=None, kota="", wilayah="") -> dict:
	"""Add the other site to a PT (Abel 2026-12-17: one Company may run one BPT and one SPBE): an SPBE to a BPT's PT or a
	BPT to an SPBE's. The Plant Floor is named `<PT> - SPBE` / `<PT> - BPT` and built on the existing Company through the
	shared `_pasang` (same savepoint, station count, gate row for an SPBE). MOR, coordinates, city and region default to
	the existing site's; the package is the PT's and never written here (`ubah_paket` changes both). Refused, as `Salah`
	on its field: an unknown PT or one whose existing site is deactivated (`company`), a kind the PT has already (`jenis`), a bad
	or taken `kode` (the rules of `buat_bengkel`, and for an SPBE a free gate row name). The Company row is locked first
	and the PT's sites read with a locking read (a second tab adding the same kind waits and is then refused); every
	check comes before the first write."""
	aksi = "bengkel:tambah_lokasi"
	_jaga(aksi, company if isinstance(company, str) else "")
	if not isinstance(company, str) or not frappe.db.exists("Company", company):
		_salah_di("company", "Perusahaan tidak ada.")
	if jenis not in JENIS:
		_salah_di("jenis", "Pilih jenis BPT atau SPBE.")
	frappe.db.get_value("Company", company, "name", for_update=True)
	ada = frappe.db.sql(SQL_SITUS_PT, company, as_dict=True)
	if not ada:
		_salah_di("company", "Perusahaan tidak ada.")
	if any(s.jenis == jenis for s in ada):
		_salah_di("jenis", f"PT ini sudah punya {jenis}.")
	dasar = ada[0]  # the one site the new one joins: a PT holds at most one of each kind and this kind is free
	if dasar.bpt_nonaktif:  # that site is deactivated (aktifkan is per site): the PT's other site stays untouched
		_salah_di("company", TEKS_LOKASI_NONAKTIF)
	lantai = f"{company} - {jenis}"
	if len(lantai) > 140 or lipat_nama(lantai) in _nama_bengkel():
		_salah_di("company", TEKS_ADA)
	kode = _cek_kode(kode, {})
	if jenis == "SPBE" and frappe.db.exists("SPBE", kode):  # the gate row is named by the same code
		_salah_di("kode", TEKS_KODE_SPBE_ADA)
	mor = (dasar.bpt_mor or "").removeprefix("MOR ")
	v = {
		"nama_pt": company,
		"singkatan": frappe.db.get_value("Company", company, "abbr"),
		"kode": kode,
		"mor": _cek_mor(int(mor) if mor.isdigit() else None, {}),
		"lintang": _koordinat("lintang", "Lintang", LINTANG)(
			lintang if lintang not in (None, "") else dasar.bpt_lintang, {}
		),
		"bujur": _koordinat("bujur", "Bujur", BUJUR)(bujur if bujur not in (None, "") else dasar.bpt_bujur, {}),
		"paket": None,  # the PT's own, untouched
		"kota": _teks(kota if kota not in (None, "") else dasar.bpt_kota, "kota", "Kota", False),
		"wilayah": _teks(wilayah if wilayah not in (None, "") else dasar.bpt_wilayah, "wilayah", "Wilayah", False),
	}
	pf = _pasang(aksi, v, jenis, lantai)
	akun.audit(aksi, pf, company=company, jenis=jenis, kode=kode)
	# `pemilik_ada` 1: the PT's owner already holds this kind's owner role, so the page skips the owner step (M2)
	pemilik_ada = int(bool(_pemilik_aktif(company, PEMILIK_JENIS[jenis])))
	return {"plant_floor": pf, "company": company, "spbe": kode if jenis == "SPBE" else None, "pemilik_ada": pemilik_ada}


def _pasang(aksi: str, v: dict, jenis: str, lantai: str | None = None) -> str:
	"""The writes of `buat_bengkel`/`buat_spbe`/`tambah_lokasi`, all under one savepoint: `setup.pasang_situs` (the
	seed's code), the station count of its layout, the package through the Company document (`peran.ubah`; none when
	`v["paket"]` is None: the PT's own stays), and for an SPBE its gate row. `lantai` names the Plant Floor when it is
	not the PT's name (a PT's second site; its Company exists already, so `pasang_situs` only adds the site). Any
	failure rolls all of it back and answers `GAGAL`."""
	nama = v["nama_pt"]
	s = {
		"pf": lantai or nama, "kode": v["kode"], "company": nama, "abbr": v["singkatan"], "kota": v["kota"],
		"wilayah": v["wilayah"], "mor": v["mor"], "lintang": v["lintang"], "bujur": v["bujur"],
	}
	if jenis == "SPBE":
		s["jenis"] = "SPBE"
	frappe.db.savepoint("bengkel_buat")
	try:
		pf = setup.pasang_situs(s, contoh=False)
		ada = frappe.db.count("Workstation", {"plant_floor": pf})
		if ada != len(setup._tata_situs(s)["stasiun"]):  # never a site with fewer stations: all rolls back
			raise RuntimeError(f"pasang_situs made {ada} Workstations")
		if v["paket"] and frappe.db.get_value("Company", nama, "bpt_paket") != v["paket"]:
			# through the document, so `peran.ubah` re-scopes the company's users and Paket Max follows
			c = frappe.get_doc("Company", nama)
			c.bpt_paket = v["paket"]
			c.save(ignore_permissions=True)
		if jenis == "SPBE":
			# through the document: SPBE.validate ties its MOR to the site's, and the change log sends it
			frappe.get_doc(
				{
					"doctype": "SPBE", "kode": v["kode"], "nama_spbe": nama, "mor": f"MOR {v['mor']}",
					"kota": v["kota"], "plant_floor": pf,
				}
			).insert(ignore_permissions=True)
	except Exception as e:
		galat = type(e).__name__
		try:
			frappe.db.rollback(save_point="bengkel_buat")
		except Exception:
			# a deadlock rolls the whole transaction back and takes the savepoint with it (MariaDB 1305 "SAVEPOINT
			# does not exist"): roll back all of it, still one readable answer, never a raw 500
			frappe.db.rollback()
		frappe.clear_messages()  # an ERPNext message must not reach the screen as a dialog
		akun.audit("galat", aksi, jenis=galat)
		frappe.throw(GAGAL, frappe.ValidationError)
	return pf


# ---------- owner, machines, package, deactivate ----------


def _lantai(plant_floor, aksi: str, target: str = "", jenis: tuple = ("BPT",)) -> frappe._dict:
	"""A site's Plant Floor (a BPT by default; `jenis` widens it to an SPBE site: it has a code and a company) that is
	not deactivated (that site, not its PT's other one: deactivation is per site, 2026-12-17); anything else is the one
	refusal (only System Managers reach it, so no oracle worth hiding beyond that)."""
	pf = isinstance(plant_floor, str) and frappe.db.get_value(
		"Plant Floor", plant_floor, ["name", "company", "bpt_kode", "bpt_jenis", "bpt_nonaktif"], as_dict=True
	)
	if not pf or not pf.bpt_kode or not pf.company or pf.bpt_jenis not in jenis:
		akun._tidak(aksi, target or plant_floor, "bpt")
	if pf.bpt_nonaktif:
		akun._tidak(aksi, target or pf.name, "nonaktif")
	return pf


def _di(field: str, fn, nilai):
	"""`akun._email`/`_nama`'s ValidationError as a `Salah` on the form's field (no dialog); their refusals
	(PermissionError: Administrator, Guest) pass untouched."""
	try:
		return fn(nilai)
	except frappe.PermissionError:
		raise
	except frappe.ValidationError as e:
		frappe.clear_messages()
		_salah_di(field, str(e))


def _sandi(user: str, pwd):
	"""The typed temporary password checked before any write (`akun.sandi_lemah`, the rule `ganti_sandi` uses);
	None or blank means a random one. Its text never reaches a message or a log."""
	if pwd is None or pwd == "":
		return None
	if not isinstance(pwd, str):
		_salah_di("pwd_sementara", "Sandi tidak valid.")
	lemah = akun.sandi_lemah(user, pwd)
	if lemah:
		_salah_di("pwd_sementara", lemah)
	return pwd


# Locking reads after the Company or Plant Floor lock. MariaDB's REPEATABLE READ (Frappe sets no isolation level)
# gives a plain select the snapshot of the transaction's first read, which a second tab took before it waited on
# the lock, so it can't see the first tab's commit; a locking read reads the latest committed rows (Review
# Focus 3, task 4 fix round 1). `_check_paralel` proves it with a second connection.
SQL_PEMILIK_AKTIF = (
	"select up.user from `tabUser Permission` up"
	" join `tabHas Role` hr on hr.parent = up.user and hr.parenttype = 'User' and hr.role = %s"
	" join `tabUser` u on u.name = up.user and u.enabled = 1"
	" where up.allow = 'Company' and up.for_value = %s for update"
)


def _status_situs(plant_floor: str) -> int | None:
	"""1 deactivated, 0 active, None deleted meanwhile (`hapus.lokasi`), by a locking read after the Company lock."""
	r = frappe.db.sql("select ifnull(bpt_nonaktif, 0) from `tabPlant Floor` where name = %s for update", plant_floor)
	return int(r[0][0]) if r else None


def _pemilik_aktif(company: str, role: str = peran.PEMILIK, semua: bool = False) -> list[str]:
	"""The company's enabled owners of `role` (own Has Role rows), by a locking read; `semua` counts a disabled one too."""
	sql = SQL_PEMILIK_AKTIF.replace(" and u.enabled = 1", "") if semua else SQL_PEMILIK_AKTIF
	return sorted({r[0] for r in frappe.db.sql(sql, (role, company))})


def _perusahaan(user: str) -> list[str]:
	return frappe.get_all("User Permission", filters={"user": user, "allow": "Company"}, pluck="for_value", distinct=True)


def _pemilik_sah(user: str | None) -> list[str] | None:
	"""An owner account our team may act on (reset, or reuse for another site): its own Has Role rows within
	`PERAN_PEMILIK` holding an owner role, never Administrator, a System Manager or an account an owner made (H1), at
	least one Company permission, and every one of its companies with a site (BPT or SPBE) that is not deactivated (a
	disabled owner of a PT with no active site stays shut, Review Focus 5). Returns its companies, or None."""
	if not user or user in akun.BEBAS or akun.dibuat_pemilik(user):
		return None
	roles = akun.peran_user(user)
	if not roles & set(peran.PEMILIK_SEMUA) or not roles <= PERAN_PEMILIK:
		return None
	company = _perusahaan(user)
	if not company:
		return None
	for c in company:
		if not frappe.db.exists("Plant Floor", peran.LOKASI | {"company": c, "bpt_nonaktif": 0}):  # no active site
			return None
	return company


def _user_ada(email: str) -> bool:
	"""Whether the account exists, by a locking read."""
	return bool(frappe.db.get_value("User", email, "name", for_update=True))


@frappe.whitelist(methods=["POST"])
@akun._tertutup("bengkel:buat_pemilik")
def buat_pemilik(plant_floor, email, nama="", pwd_sementara=None, akun_lama=0) -> str | None:
	"""The site's owner: a bengkel's (Pemilik BPT) or an SPBE's (Pemilik SPBE, Abel 2026-12-07), by the site's jenis.
	A new account is a System User with exactly that role (Paket Max follows the package through `peran.atur`), no
	welcome mail (its reset key would skip the OTP), scoped to the company, and a temporary password returned once:
	random, or the one our team typed (`pwd_sementara`). With `akun_lama` 1 an existing owner of another site (one
	person running a BPT and an SPBE as two PTs, Jesse 2026-10-30) gets this site too: the role added if missing and
	the company added to its scope (`peran.atur` keeps an owner's other companies), its password and OTP untouched, so
	nothing is returned; only an account `_pemilik_sah` accepts, never one an owner made, an operator, a System Manager
	or Administrator. One owner per site (spec, call 9): a company with an enabled owner of that role is refused; a lost
	phone or a new person goes through `reset_pemilik`. The Company row is locked first, so a double click or a second
	tab waits there; after the lock the owner, e-mail and deactivation checks are locking reads, which see the first
	tab's commit (a plain select would read the snapshot taken before the wait: two owners, or a duplicate-key GAGAL;
	Review Focus 3). Every check comes before the first write."""
	aksi = "bengkel:buat_pemilik"
	_jaga(aksi, email if isinstance(email, str) else "")
	pf = _lantai(plant_floor, aksi, jenis=JENIS)
	role = PEMILIK_JENIS[pf.bpt_jenis]
	lama = akun_lama in (1, "1", True)
	email = _di("email", lambda x: akun._email(x, aksi), email)
	if not lama:
		nama = _di("nama", akun._nama, nama)
		pwd = _sandi(email, pwd_sementara)
	frappe.db.get_value("Company", pf.company, "name", for_update=True)
	if _status_situs(pf.name) != 0:  # this site deactivated or deleted while this tab waited
		akun._tidak(aksi, pf.name, "nonaktif")
	# one owner account per PT (a PT may run a BPT and an SPBE, 2026-12-17): another e-mail is refused while the company
	# has an owner of either kind that is enabled, or disabled by `aktifkan` (marked: `aktifkan(1)` brings it back, so a
	# second owner would make two). An owner disabled by hand (unmarked, e.g. departed) is no owner any more: it blocks
	# only `akun_lama` of another account (no foreign PT's owner attached), a brand-new owner account may replace it
	# (I1, final fix wave 2026-12-17); the same account may take the other kind's role with `akun_lama`
	for u in sorted({u for r in peran.PEMILIK_SEMUA for u in _pemilik_aktif(pf.company, r, semua=True)} - {email}):
		hidup, tanda = frappe.db.get_value("User", u, ["enabled", FIELD_NONAKTIF], for_update=True) or (0, 0)
		if hidup or tanda or lama:
			_salah_di("email", TEKS_PEMILIK_PT.format(email=u))
	if _pemilik_aktif(pf.company, role):
		_salah_di("email", TEKS_ADA_PEMILIK)
	if lama:
		return _pemilik_lama(aksi, pf, role, email)
	if _user_ada(email):
		_salah_di("email", TEKS_EMAIL_ADA_PEMILIK)
	doc = frappe.new_doc("User")
	doc.update({"email": email, "first_name": nama, "user_type": "System User", "send_welcome_email": 0})
	doc.set("roles", [{"role": role}])
	doc.flags.no_welcome_mail = True
	doc.flags.ignore_permissions = True  # the caller is a System Manager, the input was checked above
	doc.insert()
	peran.atur(doc.name, pf.company)
	if not akun.peran_user(doc.name) <= PERAN_PEMILIK:  # nothing above may add a role; fail loudly
		frappe.throw(akun.TIDAK, frappe.PermissionError)
	pw = akun.beri_sandi_sementara(doc.name, pwd)
	akun.audit(aksi, doc.name, company=pf.company, plant_floor=pf.name, diketik=pwd is not None)
	return pw


def _pemilik_lama(aksi: str, pf, role: str, email: str) -> None:
	"""`buat_pemilik(akun_lama=1)`: an existing owner takes this site too. Judged under the Company lock, with the
	account's row locked (`akun._kunci_user`), so a concurrent change of its roles or scope commits first or waits."""
	nama = frappe.db.get_value("User", email, "name", for_update=True)
	if nama:
		akun._kunci_user(nama)
	company = _pemilik_sah(nama)
	if company is None or not frappe.db.get_value("User", nama, "enabled"):
		_salah_di("email", TEKS_BUKAN_PEMILIK)
	if pf.company in company and role in akun.peran_user(nama):  # by the site's owner role: the PT's other site is open
		_salah_di("email", "Akun ini sudah pemilik lokasi ini.")
	if role not in akun.peran_user(nama):
		frappe.flags.bpt_peran = True  # the role save must not re-scope before atur below adds the company
		try:
			u = frappe.get_doc("User", nama)
			u.flags.ignore_permissions = True  # the caller is a System Manager, the account was judged above
			u.add_roles(role)
		finally:
			frappe.flags.bpt_peran = False
	peran.atur(nama, pf.company)  # an owner keeps its other companies (the union)
	if not akun.peran_user(nama) <= PERAN_PEMILIK or set(_perusahaan(nama)) != {*company, pf.company}:
		frappe.throw(akun.TIDAK, frappe.PermissionError)  # nothing above may add a role or drop a company
	akun._bersih_boot(nama)  # its next page load shows the new site's screens
	akun.audit(aksi, nama, company=pf.company, plant_floor=pf.name, akun_lama=True)
	return None


@frappe.whitelist(methods=["POST"])
@akun._tertutup("bengkel:reset_pemilik")
def reset_pemilik(email, pwd_sementara=None) -> str:
	"""A lost phone or a new person: `akun.reset_otp` for a site's owner (a bengkel's or an SPBE's; its OTP enrolment,
	sessions and sign-ins in progress forgotten), with the temporary password random or typed. The target is judged
	from its own rows (`_pemilik_sah`): Has Role within `PERAN_PEMILIK` holding an owner role, never an account an
	owner made, at least one Company permission (an owner of two PTs holds two), every company with an active site (a
	disabled owner of a PT whose sites are all deactivated stays shut, Review Focus 5). Administrator, System
	Managers, operators, PCs and Pertamina accounts are the one refusal."""
	aksi = "bengkel:reset_pemilik"
	_jaga(aksi, email if isinstance(email, str) else "")
	email = akun._email(email, aksi)
	nama = frappe.db.get_value("User", email, "name")
	company = _pemilik_sah(nama)
	if company is None:
		akun._tidak(aksi, email, "target")
	pwd = _sandi(nama, pwd_sementara)
	akun._kunci_user(nama)
	akun.lupakan_otp(nama)
	pw = akun.beri_sandi_sementara(nama, pwd)
	akun.audit(aksi, nama, company=",".join(sorted(company)), diketik=pwd is not None, sandi_sementara_baru=True)
	return pw


def _company_bengkel(company, aksi: str) -> list[str]:
	"""The company's sites, BPT or SPBE (an SPBE's package and deactivation are set here too, Abel 2026-12-07); a
	company without one (or not a string) is the one refusal."""
	pfs = (
		frappe.get_all("Plant Floor", filters=peran.LOKASI | {"company": company}, pluck="name", order_by="creation")
		if isinstance(company, str)
		else []
	)
	if not pfs:
		akun._tidak(aksi, company if isinstance(company, str) else "", "bpt")
	return pfs


@frappe.whitelist(methods=["POST"])
def ubah_paket(company, paket) -> None:
	"""The bengkel's package, Pro or Max, saved through the Company document, so `peran.ubah` re-scopes its users
	and gives or takes Paket Max (CLAUDE.md, Packages)."""
	aksi = "bengkel:ubah_paket"
	_jaga(aksi, company if isinstance(company, str) else "")
	_company_bengkel(company, aksi)
	paket = _cek_paket(paket, {})
	c = frappe.get_doc("Company", company)
	sebelum = c.bpt_paket or "Max"  # blank counts as Max
	if c.bpt_paket != paket:
		c.bpt_paket = paket
		c.flags.ignore_permissions = True
		c.save()
	akun.audit(aksi, company, company=company, paket=paket, sebelum=sebelum)


RE_KODE_SPBE = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,19}$")  # bundle's POLA_KODE_SPBE: the code ends up in its PC's e-mail


def _lokasi_spbe() -> list[dict]:
	"""The SPBE sites (Plant Floor jenis SPBE) no gate row links yet: Daftar SPBE's pick."""
	terpakai = set(frappe.get_all("SPBE", filters={"plant_floor": ("is", "set")}, pluck="plant_floor"))
	return [
		{"nama": p.name, "mor": p.bpt_mor or ""}
		for p in frappe.get_all("Plant Floor", filters={"bpt_jenis": "SPBE"}, fields=["name", "bpt_mor"], order_by="name asc")
		if p.name not in terpakai
	]


@frappe.whitelist(methods=["POST"])
def daftar_spbe(kode, nama_spbe, mor="", kota="", plant_floor="") -> dict:
	"""Daftar SPBE (Task 7, 2026-11-24): the SPBE gate row, linked to its SPBE site (`plant_floor`, a Plant Floor of
	jenis SPBE no gate row links yet), so that SPBE's owner and operator read its gate data (`peran.lingkup_spbe`).
	`mor` blank takes the Plant Floor's `bpt_mor`, any other MOR is refused (leak hunt RISK 2). Every check before the
	write; refusals are `Salah` on their field."""
	aksi = "bengkel:daftar_spbe"
	_jaga(aksi, kode if isinstance(kode, str) else "")
	kode = kode.strip().upper() if isinstance(kode, str) else ""
	if not RE_KODE_SPBE.match(kode):
		_salah_di("kode", "Pakai 2 sampai 20 huruf besar, angka atau tanda minus.")
	if frappe.db.exists("SPBE", kode):
		_salah_di("kode", "Kode SPBE ini sudah ada.")
	nama_spbe = _teks(nama_spbe, "nama_spbe", "Nama SPBE", True)
	kota = _teks(kota or None, "kota", "Kota", False)
	if not isinstance(plant_floor, str) or not plant_floor or plant_floor not in {x["nama"] for x in _lokasi_spbe()}:
		_salah_di("plant_floor", "Pilih SPBE (lokasi) yang belum terdaftar.")
	# the gate row's MOR is always its site's: a MOR picked by hand would hand its gate data to that MOR (leak hunt
	# RISK 2); `mor` may only repeat it
	pf_mor = frappe.db.get_value("Plant Floor", plant_floor, "bpt_mor") or ""
	if mor in (None, ""):
		mor = pf_mor
	if not isinstance(mor, str) or mor not in {f"MOR {n}" for n in peran.MOR}:
		_salah_di("mor", f"Pilih MOR {min(peran.MOR)} sampai {max(peran.MOR)}.")
	if mor != pf_mor:
		_salah_di("mor", f"MOR harus sama dengan MOR lokasinya ({pf_mor or 'belum diisi'}).")
	doc = frappe.get_doc(
		{"doctype": "SPBE", "kode": kode, "nama_spbe": nama_spbe, "mor": mor, "kota": kota, "plant_floor": plant_floor}
	)
	frappe.db.savepoint("bengkel_spbe")
	try:
		doc.insert(ignore_permissions=True)
	except (frappe.UniqueValidationError, frappe.DuplicateEntryError) as e:
		# a double submit (two tabs) passed the pre-checks together: the unique index decides, answered like them.
		# The other tab's row is outside this snapshot, so judge by the error: a name clash is the code, a unique
		# column (`plant_floor`, the only one besides the name) the site
		frappe.db.rollback(save_point="bengkel_spbe")
		frappe.clear_messages()
		if isinstance(e, frappe.DuplicateEntryError):
			_salah_di("kode", "Kode SPBE ini sudah ada.")
		_salah_di("plant_floor", "Pilih SPBE (lokasi) yang belum terdaftar.")
	akun.audit(aksi, kode, plant_floor=plant_floor, mor=mor)
	return {"spbe": doc.name, "plant_floor": plant_floor}


@frappe.whitelist(methods=["POST"])
def atur_daftar_tablet(spbe, aktif) -> dict:
	"""The gate row's "Daftar dari tablet" switch (design 2026-12-22-daftar-tablet). On: its tablet registers companies,
	vehicles and tags, drivers and SPA/LO on site, and what that gate made is shared with every SPBE of its MOR
	(`master_spbe.tarik`, `cari`, `daftar_tag`). Off: the old rule, gate-made rows stay their SPBE's. The PC learns it
	on its next master pull (`tarik`'s `setelan`). `SPBE.daftar_tablet` is permlevel 1: written by this method only,
	through the document (`tidak` in skema)."""
	aksi = "bengkel:atur_daftar_tablet"
	nama = spbe if isinstance(spbe, str) else ""
	_jaga(aksi, nama)
	if not nama or not frappe.db.exists("SPBE", nama):
		akun._tidak(aksi, nama, "spbe")
	if isinstance(aktif, bool) or aktif not in (0, 1, "0", "1"):
		_salah_di("aktif", "Status tidak valid.")
	aktif = int(aktif)
	doc = frappe.get_doc("SPBE", nama, for_update=True)
	sebelum = int(doc.daftar_tablet or 0)
	if sebelum != aktif:
		doc.daftar_tablet = aktif
		doc.flags.ignore_permissions = True
		doc.save()
		if aktif:  # the other PCs' cursors are past this gate's old rows: they pull them now
			from bpt import master_spbe

			master_spbe.segarkan(nama)
	akun.audit(aksi, nama, aktif=aktif, sebelum=sebelum)
	return {"spbe": nama, "daftar_tablet": aktif}


FIELD_NONAKTIF = "bpt_nonaktif_bengkel"  # User: switched off by aktifkan(0), so aktifkan(1) brings it back

# `aktifkan`'s targets, read with locking reads after the Company lock (leak hunt RISK 2): an owner `buat_pemilik`
# or an operator `akun_pemilik.simpan_user` committed while this request waited on the lock is not in its
# REPEATABLE READ snapshot, so a plain select would leave that account enabled in a deactivated bengkel.
# The owners of a site are those scoped to its Company, its operators those scoped to the Plant Floor itself
SQL_AKUN_IZIN = (
	"select distinct up.user from `tabUser Permission` up"
	" join `tabHas Role` hr on hr.parent = up.user and hr.parenttype = 'User' and hr.role in %s"
	" where up.allow = %s and up.for_value = %s for update"
)
SQL_OPERATOR_TANPA_LOKASI = (
	"select distinct up.user from `tabUser Permission` up"
	" join `tabHas Role` hr on hr.parent = up.user and hr.parenttype = 'User' and hr.role in %s"
	" where up.allow = 'Company' and up.for_value = %s and not exists (select 1 from `tabUser Permission` pf"
	" where pf.user = up.user and pf.allow = 'Plant Floor') for update"
)
SQL_PC_BPT = "select name from `tabUser` where bpt_mesin_bpt in %s for update"
# an SPBE site's PCs: the accounts of the PC SPBE rows of its gate row (Abel 2026-12-07; before, a PC SPBE followed no
# site and only Cabut stopped it)
SQL_PC_SPBE = (
	"select pl.user from `tabPerangkat Lokasi` pl join `tabSPBE` s on s.name = pl.spbe"
	" where s.plant_floor in %s and pl.user is not null and pl.user != '' for update"
)
SQL_PERAN_KUNCI = "select role from `tabHas Role` where parent = %s and parenttype = 'User' for update"
# the other active sites of an owner: a coded site, not deactivated, other than the one `aktifkan` is switching (a PT's
# second site, or another PT's, of the kind of one of the owner's roles: a Pemilik BPT with only an SPBE left would see
# nothing; a Company permission with no site is no reason to stay enabled, leak hunt 2026-12-07;
# locking read: an aktifkan committed while this one waited is seen)
SQL_LOKASI_HIDUP = (
	"select up.for_value from `tabUser Permission` up where up.user = %s and up.allow = 'Company'"
	" and exists (select 1 from `tabPlant Floor` pf where pf.company = up.for_value and pf.name != %s"
	" and ifnull(pf.bpt_kode, '') != '' and ifnull(pf.bpt_nonaktif, 0) = 0"
	" and coalesce(nullif(pf.bpt_jenis, ''), 'BPT') in %s) for update"  # of the kind of one of the owner's roles (M1)
)


def _peran_kunci(user: str) -> set[str]:
	"""`akun.peran_user` by a locking read (the latest committed rows, not the snapshot)."""
	return {r[0] for r in frappe.db.sql(SQL_PERAN_KUNCI, user)}


def _akun_bengkel(company: str, plant_floor: str) -> list[str]:
	"""The site's accounts `aktifkan` switches (deactivation is per site, Abel 2026-12-17): the owners of its company, its
	operators (scoped to this Plant Floor, so the PT's other site's operators are untouched) and its PCs (a BPT's PC BPT
	accounts, an SPBE's PC SPBE accounts), all by locking reads. Administrator and anyone holding System Manager are
	never among them (a team member scoped to a company for a test must not lock itself out), nor an owner that still
	runs another active site of the kind of its roles (the PT's second site, or another PT's: stopping one must not lock the owner out of the
	other; `akun.bengkel_nonaktif` refuses it only once none of its sites is active)."""
	operator = tuple(r for r in peran.TERCAKUP if r not in peran.PEMILIK_SEMUA)
	daftar_ = sorted(r[0] for r in frappe.db.sql(SQL_AKUN_IZIN, (peran.PEMILIK_SEMUA, "Company", company)))
	daftar_ += sorted(r[0] for r in frappe.db.sql(SQL_AKUN_IZIN, (operator, "Plant Floor", plant_floor)))
	# fail closed: an operator scoped to the company with no Plant Floor permission at all (never made by our screens)
	# belongs to every site of it; the PT's other-site operators hold a Plant Floor permission, so they are not here
	daftar_ += sorted(r[0] for r in frappe.db.sql(SQL_OPERATOR_TANPA_LOKASI, (operator, company)))
	# a PC BPT's account has a `bpt_mesin_bpt`; a PC SPBE's is found through its row's gate row and that row's site
	pc = set(akun.PERAN_PC)
	daftar_ += sorted(u for (u,) in frappe.db.sql(SQL_PC_BPT, [(plant_floor,)]) if pc & _peran_kunci(u))
	daftar_ += sorted(u for (u,) in frappe.db.sql(SQL_PC_SPBE, [(plant_floor,)]) if pc & _peran_kunci(u))
	keluar = []
	for u in dict.fromkeys(daftar_):
		roles = _peran_kunci(u)
		if u in akun.BEBAS or akun.SYSMAN in roles:
			continue
		if roles & set(peran.PEMILIK_SEMUA) and frappe.db.sql(SQL_LOKASI_HIDUP, (u, plant_floor, akun.jenis_pemilik(roles))):
			continue
		keluar.append(u)
	return keluar


class _TanpaLogout:
	"""Frappe's `User.check_enable_disable` calls `login_manager.logout(user)` for a disabled user, whose
	`delete_session` commits mid-request (leak hunt RISK 1: an early disable and `bpt_nonaktif` committed, a later
	failing save leaving operators enabled in a bengkel shown Nonaktif). `aktifkan` ends the sessions itself, with
	no commit, so the saves run with the login manager set aside."""

	def __enter__(self):
		self.asli = getattr(frappe.local, "login_manager", None)
		frappe.local.login_manager = None

	def __exit__(self, *a):
		frappe.local.login_manager = self.asli


@frappe.whitelist(methods=["POST"])
def aktifkan(plant_floor, aktif) -> None:
	"""Deactivate (`aktif` 0) or reactivate (1) one site, a BPT or an SPBE (spec, answer B; per site, not per PT, since
	2026-12-17: a PT may run both). Sets `Plant Floor.bpt_nonaktif` on that site through the document (the change log
	records it, the copy shows the marker), then: on 0 the enabled operators and machines of the site and the owner (once
	none of its sites is left active) are disabled, marked `User.bpt_nonaktif_bengkel`, and every session of theirs ends
	(a disabled PC fails token auth; `perangkat.lapor`, `akun_pemilik.simpan_user` and the sign-in refuse the site
	besides); on 1 only the marked owners and machines come back (one disabled on purpose before stays off: a departed
	owner, a machine whose key leaked), marked operators stay off for the owner to decide, and every mark is cleared.
	Records, the Plant Floor and its Workstations stay. The PT's other site is untouched.
	Atomic: the Company row is locked first and the targets read with locking reads (a second tab's new owner or
	operator is seen, RISK 2), the saves never commit (RISK 1), so any failure leaves nothing half done."""
	aksi = "bengkel:aktifkan"
	nama_pf = plant_floor if isinstance(plant_floor, str) else ""
	_jaga(aksi, nama_pf)
	pf = nama_pf and frappe.db.get_value(
		"Plant Floor", nama_pf, ["name", "company", "bpt_kode", "bpt_jenis"], as_dict=True
	)
	if not pf or not pf.bpt_kode or not pf.company:  # a site (BPT or SPBE) with a code and a company
		akun._tidak(aksi, nama_pf, "bpt")
	if isinstance(aktif, bool) or aktif not in (0, 1, "0", "1"):
		_salah_di("aktif", "Status aktif tidak valid.")
	aktif = int(aktif)
	company = pf.company
	frappe.db.get_value("Company", company, "name", for_update=True)  # buat_pemilik's and simpan_user's lock
	sasaran = _akun_bengkel(company, pf.name)
	berubah = 0
	with _TanpaLogout():
		if not aktif and sasaran:
			akun._akhiri_sesi(sasaran)  # before the saves too: nothing left for Frappe to clear
		doc = frappe.get_doc("Plant Floor", pf.name, for_update=True)
		if int(doc.bpt_nonaktif or 0) != 1 - aktif:
			doc.bpt_nonaktif = 1 - aktif
			doc.flags.ignore_permissions = True  # permlevel 1: written by this method only
			doc.save()
		if not aktif:
			# a code made before Nonaktifkan dies with it (leak-hunter 2.4a; `aktivasi` refuses it too). Perangkat
			# Lokasi is not replicated (skema) and runs no controller here: a direct write needs no change log
			frappe.db.set_value(
				perangkat.DOCTYPE,
				{"plant_floor": pf.name, "status": perangkat.STATUS[0]},
				{"kode_hash": "", "kode_berlaku_sampai": None},
			)
			gerbang = frappe.get_all("SPBE", filters={"plant_floor": pf.name}, pluck="name")
			if gerbang:  # an SPBE site's waiting PC SPBE codes too
				frappe.db.set_value(
					perangkat.DOCTYPE,
					{"spbe": ("in", gerbang), "status": perangkat.STATUS[0]},
					{"kode_hash": "", "kode_berlaku_sampai": None},
				)
		for u in sasaran:
			d = frappe.get_doc("User", u, for_update=True)
			if not aktif and d.enabled:
				d.enabled = 0
				d.set(FIELD_NONAKTIF, 1)
			elif aktif and d.get(FIELD_NONAKTIF):
				roles = _peran_kunci(u)
				# owners (BPT or SPBE) and PCs come back, never operators of either kind nor an Admin SPBE; an owner only when a site of
				# the kind of its roles runs (this one, or another): it keeps its mark and stays off otherwise (M1)
				if roles & set(peran.PEMILIK_SEMUA):
					kinds = akun.jenis_pemilik(roles)
					if (pf.bpt_jenis or "BPT") in kinds or frappe.db.sql(SQL_LOKASI_HIDUP, (u, pf.name, kinds)):
						d.enabled = 1
					else:
						continue
				elif not roles & {peran.OPERATOR, peran.OPERATOR_SPBE, peran.ADMIN_SPBE}:  # the owner or our team brings them back
					d.enabled = 1
				d.set(FIELD_NONAKTIF, 0)
			else:
				continue
			d.flags.ignore_permissions = True  # the mark is permlevel 1
			d.save()
			berubah += 1
		if not aktif and sasaran:
			# akun's own session sweep, not frappe.sessions.clear_sessions: its delete_session commits mid-request
			akun._akhiri_sesi(sasaran)
	akun.audit(aksi, pf.name, company=company, plant_floor=pf.name, aktif=aktif, akun=len(sasaran), berubah=berubah)


# ---------- self-check ----------

PEMILIK_UJI = "pemilik@sumedang.test"
OPERATOR_UJI = "operator@sumedang.test"
PERTAMINA_UJI = "pertamina@contoh.test"
TABEL = ("Company", "Plant Floor", "Workstation", "Warehouse", "Alokasi Tabung", "Log Replikasi")


def _hitung_tabel() -> dict:
	return {t: frappe.db.count(t) for t in TABEL}


def _ditolak(fn) -> bool:
	try:
		fn()
	except frappe.PermissionError as e:
		frappe.clear_messages()
		assert akun.TIDAK in str(e), f"the refusal said {str(e)!r}"
		return True
	return False


def _harus_ditolak(fn, teks: str, gagal: str) -> None:
	"""`fn` must raise a ValidationError whose message holds `teks`; else AssertionError(`gagal`)."""
	try:
		fn()
	except frappe.ValidationError as e:
		pesan = f"{e} {frappe.local.message_log[-1:]}"
		frappe.clear_messages()
		assert teks in pesan, f"{gagal}: refused with {pesan!r}"
		return
	raise AssertionError(gagal)


def _salah(fn, field: str, teks: str | None = None) -> None:
	try:
		fn()
	except Salah as e:
		frappe.clear_messages()
		assert e.field == field, f"Salah on {e.field!r}, expected {field!r} ({e})"
		assert frappe.local.response.get(KUNCI_SALAH) == field, "the field did not reach the response"
		if teks is not None:
			assert str(e) == teks, f"the refusal said {str(e)!r}, expected {teks!r}"
		return
	raise AssertionError(f"no Salah on {field}")


def _cek_jaga():
	"""Every method refuses outside sumber (a typo too) and every caller who is not a System Manager."""
	from bpt.replikasi import konfig_uji

	frappe.set_user("Administrator")
	gerbang_t = perangkat._spbe_uji("CEK-JAGA-T", "MOR 3")
	panggil = (
		lambda: daftar(),
		lambda: buat_bengkel("PT Uji Jaga", "UJJ", "UJJ", 3, -6.9, 107.6, "Pro"),
		lambda: tambah_lokasi("PT Sumedang Indah", "SPBE", "SMDS"),
		lambda: buat_pemilik("PT Sumedang Indah", "jaga@uji.invalid", "Jaga"),
		lambda: reset_pemilik(PEMILIK_UJI),
		lambda: perangkat.tambah("PT Sumedang Indah", "BPT"),
		lambda: ubah_paket("PT Sumedang Indah", "Pro"),
		lambda: aktifkan("PT Sumedang Indah", 0),
		lambda: daftar_spbe("CEK-JAGA", "SPBE Jaga", "MOR 3", "", _spbe_lantai()),
		lambda: atur_daftar_tablet(gerbang_t, 1),
	)
	frappe.set_user("Administrator")
	for m in ("tunggal", "salinan", "Sumber", "sumber "):
		with konfig_uji(bpt_mode=m):
			for fn in panggil:
				assert _ditolak(fn), f"a method ran in mode {m!r}"
	for siapa in ("Guest", PEMILIK_UJI, OPERATOR_UJI, PERTAMINA_UJI):
		frappe.set_user(siapa)
		for fn in panggil:
			assert _ditolak(fn), f"{siapa} ran a method"
	frappe.set_user("Administrator")
	assert not frappe.db.exists("Company", "PT Uji Jaga")
	assert not frappe.db.get_value("SPBE", gerbang_t, "daftar_tablet"), "a refused call switched the tablet on"


def _cek_buat():
	frappe.set_user("Administrator")
	log_awal = frappe.db.count("Log Replikasi")
	hasil = buat_bengkel("PT Uji Bengkel", "UJX", "UJX", 3, -6.9, 107.6, "Pro")
	assert hasil == {"plant_floor": "PT Uji Bengkel", "company": "PT Uji Bengkel"}, hasil
	c = frappe.db.get_value("Company", "PT Uji Bengkel", ["abbr", "bpt_paket"], as_dict=True)
	assert c and c.abbr == "UJX" and c.bpt_paket == "Pro", c
	gd = stok.gudang("PT Uji Bengkel")
	assert frappe.db.exists("Warehouse", gd), f"no gudang {gd}"
	pf = frappe.db.get_value(
		"Plant Floor",
		"PT Uji Bengkel",
		["company", "bpt_kode", "bpt_data_contoh", "bpt_mor", "warehouse", "bpt_lintang", "bpt_bujur"],
		as_dict=True,
	)
	assert pf and pf.company == "PT Uji Bengkel" and pf.bpt_kode == "UJX" and pf.bpt_mor == "MOR 3", pf
	assert pf.bpt_data_contoh == 0 and pf.warehouse == gd, pf
	ws = sorted(frappe.get_all("Workstation", filters={"plant_floor": "PT Uji Bengkel"}, pluck="name"))
	assert len(ws) == len(setup.STATIONS), ws  # the default layout, 19 (Jesse 2026-10-29)
	assert ws == sorted(f"UJX-{no:02d} {nama}" for no, nama, _, _ in setup.STATIONS), ws
	kunci = dict(frappe.get_all("Workstation", filters={"plant_floor": "PT Uji Bengkel"}, fields=["bpt_stasiun", "bpt_kunci"],
		as_list=True))
	assert kunci == setup.KUNCI, ("every station with its role key", kunci)
	assert frappe.db.exists("Alokasi Tabung", {"plant_floor": "PT Uji Bengkel"}), "no Alokasi row"
	baris = frappe.get_all(
		"Log Replikasi",
		filters={"creation": (">=", frappe.db.get_value("Company", "PT Uji Bengkel", "creation"))},
		fields=["ref_doctype", "nama"],
	)
	assert frappe.db.count("Log Replikasi") > log_awal, "no change-log rows"
	assert ("Plant Floor", "PT Uji Bengkel") in {(b.ref_doctype, b.nama) for b in baris}, "Plant Floor not logged"
	assert set(ws) <= {b.nama for b in baris if b.ref_doctype == "Workstation"}, "Workstations not logged"
	d = daftar()
	assert set(d) == {"bengkel", "situs_spbe", "terdaftar", "pc_aktif", "spbe", "pc_spbe", "lokasi_spbe"}, d.keys()
	b = next((x for x in d["bengkel"] if x["company"] == "PT Uji Bengkel"), None)
	assert b, "daftar left the new bengkel out"
	assert set(b) == KUNCI_BARIS, f"daftar's row keys: {sorted(b)}"
	assert b["pemilik"] == [] and b["pc"] == [] and b["operator"] == 0 and b["operator_email"] == [], b
	assert b["singkatan"] == "UJX" and b["paket"] == "Pro" and b["kode"] == "UJX" and b["mor"] == 3, b
	assert b["nonaktif"] == 0 and b["plant_floor"] == "PT Uji Bengkel", b
	smd = next(x for x in d["bengkel"] if x["kode"] == "SMD")
	assert PEMILIK_UJI in {p["email"] for p in smd["pemilik"]}, smd["pemilik"]
	assert smd["operator"] >= 1, smd
	assert OPERATOR_UJI in smd["operator_email"] and len(smd["operator_email"]) == smd["operator"], smd
	assert not {lipat_nama(x["company"]) for x in d["bengkel"]} & {lipat_nama(t["nama"]) for t in d["terdaftar"]}
	assert d["terdaftar"] and set(d["terdaftar"][0]) == {"nama", "mor", "kota", "lat", "lon"}, d["terdaftar"][:1]
	assert isinstance(d["pc_aktif"], bool)
	# Phase 4 Task 2: activation needs the gate secret and the CA only
	from bpt.replikasi import konfig_uji

	assert daftar()["pc_aktif"] is True, "pc_aktif false with the gate secret and the CA"
	with konfig_uji(bpt_perangkat_gerbang=""):
		assert daftar()["pc_aktif"] is False, "pc_aktif without the gate secret"
	with konfig_uji(bpt_ca_perangkat="/tidak/ada.pem"):
		assert daftar()["pc_aktif"] is False, "pc_aktif without the device CA"


def _cek_lipat():
	"""Review Focus 2: a registered PT or an existing bengkel typed with other case or spaces is refused."""
	n = alokasi.terdaftar()[0]["nama"]
	assert lipat_nama(f"  {n.lower()}  ") == n.upper()
	_salah(
		lambda: buat_bengkel(" " + n.lower().replace(" ", "  ") + " ", "UJL", "UJL", 3, -6.9, 107.6, "Pro"),
		"nama_pt",
		TEKS_TERDAFTAR,
	)
	_salah(lambda: buat_bengkel("pt uji  bengkel", "UJL", "UJL", 3, -6.9, 107.6, "Pro"), "nama_pt", TEKS_ADA)
	_salah(lambda: buat_bengkel("PT Uji Bengkel", "UJL", "UJL", 3, -6.9, 107.6, "Pro", dari_daftar=1), "nama_pt")
	# a pick from the list must be the registered spelling exactly
	_salah(lambda: buat_bengkel(n.lower(), "UJL", "UJL", 3, -6.9, 107.6, "Pro", dari_daftar=1), "nama_pt")
	assert not frappe.db.exists("Company", {"abbr": "UJL"})


def _cek_salah():
	baik = dict(nama_pt="PT Uji Salah", singkatan="UJS", kode="UJS", mor=3, lintang=-6.9, bujur=107.6, paket="Pro")
	for field, nilai in (
		("nama_pt", "PT Uji <b>"),
		("nama_pt", 'PT "Uji"'),
		("nama_pt", ""),
		("nama_pt", "x" * 141),
		("singkatan", "ab"),
		("singkatan", "UJX"),
		("singkatan", "SMD"),
		("singkatan", "ABCDEF"),
		("kode", "SMD"),
		("kode", "U&J"),
		("mor", 9),
		("mor", 0),
		("mor", True),
		("mor", "x"),
		("lintang", 7),
		("lintang", "nan"),
		("bujur", 94),
		("bujur", "inf"),
		("paket", "Gold"),
		("kota", "Kota <x>"),
		("wilayah", "w" * 141),
	):
		_salah(lambda field=field, nilai=nilai: buat_bengkel(**{**baik, field: nilai}), field)
	assert not frappe.db.exists("Company", "PT Uji Salah")


def _cek_gagal_tengah():
	"""Review Focus 1: a failure half way leaves nothing behind, one readable message, no Error Log."""
	awal = _hitung_tabel()
	galat = frappe.db.count("Error Log")
	asli, asli_log = stok.ensure_masters, frappe.log_error
	tercatat = []

	def rusak(company):
		raise RuntimeError("uji: ensure_masters rusak")

	stok.ensure_masters = rusak
	frappe.log_error = lambda *a, **k: tercatat.append(a)
	try:
		buat_bengkel("PT Uji Gagal", "UJG", "UJG", 3, -6.9, 107.6, "Max")
		raise AssertionError("buat_bengkel went through a broken ensure_masters")
	except frappe.ValidationError as e:
		frappe.clear_messages()
		assert not isinstance(e, Salah) and str(e) == GAGAL, f"the failure said {str(e)!r}"
	finally:
		stok.ensure_masters, frappe.log_error = asli, asli_log
	assert _hitung_tabel() == awal, f"a half-made bengkel: {_hitung_tabel()} vs {awal}"
	assert not frappe.db.exists("Company", "PT Uji Gagal") and not frappe.db.exists("Company", {"abbr": "UJG"})
	assert frappe.db.count("Error Log") == galat and not tercatat, "an Error Log row"


def _cek_gagal_lain():
	"""Final review 8 and 11: a leftover station of the code is refused before any write; a `pasang_situs` that
	leaves fewer stations than its layout, and a savepoint lost to a deadlock, both answer GAGAL with nothing left."""
	frappe.db.savepoint("cek_sisa")
	frappe.get_doc({"doctype": "Workstation", "workstation_name": "UJW-01 Sisa"}).insert(ignore_permissions=True)
	_salah(lambda: buat_bengkel("PT Uji Sisa", "UJW", "UJW", 3, -6.9, 107.6, "Pro"), "kode")
	assert not frappe.db.exists("Company", "PT Uji Sisa")
	frappe.db.rollback(save_point="cek_sisa")
	awal = _hitung_tabel()

	def gagal(fn):
		try:
			fn()
			raise AssertionError("buat_bengkel went through")
		except frappe.ValidationError as e:
			frappe.clear_messages()
			assert not isinstance(e, Salah) and str(e) == GAGAL, f"the failure said {str(e)!r}"

	asli = setup.pasang_situs

	def kurang(s, contoh=True):
		pf = asli(s, contoh=contoh)
		no, nama, _, _ = setup._tata(s["kode"])["stasiun"][-1]
		terakhir = f"{s['kode']}-{no:02d} {nama}"
		frappe.delete_doc("Workstation", terakhir, force=True, ignore_permissions=True)
		return pf

	setup.pasang_situs = kurang
	try:
		gagal(lambda: buat_bengkel("PT Uji Kurang", "UJK", "UJK", 3, -6.9, 107.6, "Pro"))
	finally:
		setup.pasang_situs = asli
	assert not frappe.db.exists("Company", "PT Uji Kurang")
	assert not frappe.db.exists("Workstation", {"plant_floor": "PT Uji Kurang"})

	# a deadlock rolls the whole transaction back and the savepoint with it: rollback(save_point) raises (1305)
	frappe.db.savepoint("cek_hilang")
	rollback_asli, ensure_asli = frappe.db.rollback, stok.ensure_masters
	penuh = []

	def rollback(save_point=None, **k):
		if save_point == "bengkel_buat":
			import pymysql

			raise pymysql.err.OperationalError(1305, "SAVEPOINT bengkel_buat does not exist")
		penuh.append(1)
		rollback_asli(save_point="cek_hilang")  # stands in for the full rollback: the check's own work stays

	def rusak(company):
		raise frappe.QueryDeadlockError("uji: deadlock")

	frappe.db.rollback, stok.ensure_masters = rollback, rusak
	try:
		gagal(lambda: buat_bengkel("PT Uji Hilang", "UJH", "UJH", 3, -6.9, 107.6, "Pro"))
	finally:
		frappe.db.rollback, stok.ensure_masters = rollback_asli, ensure_asli
	assert penuh, "no full rollback after the lost savepoint"
	assert not frappe.db.exists("Company", "PT Uji Hilang")
	assert _hitung_tabel() == awal, f"rows left behind: {_hitung_tabel()} vs {awal}"


KUNCI_BARIS = {
	"company", "singkatan", "paket", "plant_floor", "kode", "mor", "kota", "wilayah", "lintang", "bujur", "nonaktif",
	"pemilik", "operator", "operator_email", "pc", "jenis", "lokasi", "saudara", "saran_kode", "dibuat",
}  # a `daftar` row: `pc` replaced the old machine column (Task 2.2c); the last three: the PT's two sites (2026-12-17)
KUNCI_PC = {
	"nama", "jenis", "status", "kode_berlaku_sampai", "sertifikat_sampai", "terakhir_lapor", "antrian", "karantina",
	"versi_agen", "versi_app", "versi_tujuan", "update_otomatis", "pembaruan_sekarang", "pembaruan_hasil",
	"pembaruan_waktu", "pembaruan_pesan",
}
BENGKEL_UJI = "PT Uji Bengkel"  # made by _cek_buat (Pro)
BENGKEL_DUA = "PT Uji Bengkel Dua"  # made by _cek_pemilik (Max)
PEMILIK_BARU = "pemilik@uji.invalid"
PEMILIK_DUA = "pemilik.dua@uji.invalid"
OPERATOR_BARU = "operator@uji.invalid"
SYSMAN_UJI = "sysman@uji.invalid"
SANDI_KETIK = "Kuda-Lari-Pagi-73"
PEMILIK_LAMA = "pemilik.lama@uji.invalid"  # a departed owner, disabled by hand


def _sesi(user: str, sid: str):
	frappe.db.sql(
		"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values (%s, %s, now(), '{}')", (sid, user)
	)


def _pc_aktif(plant_floor: str, jenis: str, rahasia: list) -> str:
	"""A PC added and activated in process (`perangkat.tambah`, then `perangkat.aktivasi` as a Guest behind the gate
	header, with a test CSR): returns its account. Needs the check's device CA and gate secret (`_check` sets
	them) and no commit (`perangkat._tanpa_commit`; `aktivasi` commits)."""
	t = perangkat.tambah(plant_floor, jenis)
	rahasia += [t["kode"], t["kode"].replace("-", "")]
	frappe.set_user("Guest")
	try:
		with perangkat._gerbang_uji(konfig("bpt_perangkat_gerbang")), perangkat._tanpa_commit():
			a = frappe._dict(
				perangkat.aktivasi(kode=t["kode"], jenis=jenis, csr=perangkat._csr_uji()[1], versi_agen="1.0.0")
			)
	finally:
		frappe.set_user("Administrator")
		frappe.local.response.pop("http_status_code", None)
	rahasia += [f"{a.api_key}:{a.api_secret}", a.api_secret]
	pengguna = frappe.db.get_value(perangkat.DOCTYPE, t["nama"], "user")
	assert pengguna and frappe.db.get_value("User", pengguna, "enabled"), f"PC {t['nama']} was not activated"
	return pengguna


def _cek_pemilik(rahasia: list):
	from frappe.utils.password import check_password

	frappe.set_user("Administrator")
	pw = buat_pemilik(BENGKEL_UJI, PEMILIK_BARU, "Pemilik Uji")
	rahasia.append(pw)
	assert isinstance(pw, str) and len(pw) == 16, pw
	check_password(PEMILIK_BARU, pw)
	assert akun.peran_user(PEMILIK_BARU) == {peran.PEMILIK}, akun.peran_user(PEMILIK_BARU)  # a Pro bengkel
	u = frappe.db.get_value(
		"User", PEMILIK_BARU, ["user_type", "send_welcome_email", "enabled", akun.FIELD_SANDI], as_dict=True
	)
	assert u.user_type == "System User" and not u.send_welcome_email and u.enabled, u
	assert u.get(akun.FIELD_SANDI), "no temporary-password marker"
	assert akun._sandi_terikat(PEMILIK_BARU), "the temporary password is not bound (no QR at the first sign-in)"
	for allow in ("Company", "Plant Floor"):
		izin = frappe.get_all(
			"User Permission", filters={"user": PEMILIK_BARU, "allow": allow}, pluck="for_value"
		)
		assert izin == [BENGKEL_UJI], (allow, izin)
	assert not frappe.db.exists("Email Queue", {"recipients": ("like", f"%{PEMILIK_BARU}%")}), "a welcome mail"
	b = next(x for x in daftar()["bengkel"] if x["company"] == BENGKEL_UJI)
	assert [p["email"] for p in b["pemilik"]] == [PEMILIK_BARU] and b["pemilik"][0]["sandi_sementara"], b

	# refusals before any write
	assert _ditolak(lambda: buat_pemilik("PT Tidak Ada", "x@uji.invalid", "X")), "an unknown BPT"
	assert _ditolak(lambda: buat_pemilik(BENGKEL_UJI, "Administrator", "X")), "Administrator as owner"
	_salah(lambda: buat_pemilik(BENGKEL_UJI, "bukan email", "X"), "email")
	_salah(lambda: buat_pemilik(BENGKEL_UJI, "x@uji.invalid", "<b>X</b>"), "nama")

	# another bengkel, Max, with a typed password
	buat_bengkel(BENGKEL_DUA, "UJD", "UJD", 5, -7.2, 112.7, "Max")
	_salah(
		lambda: buat_pemilik(BENGKEL_DUA, PEMILIK_DUA, "Pemilik Dua", pwd_sementara="pendek"), "pwd_sementara"
	)
	assert not frappe.db.exists("User", PEMILIK_DUA), "a refused password left a user"
	_salah(lambda: buat_pemilik(BENGKEL_DUA, PEMILIK_BARU, "Pemilik Dua"), "email", TEKS_EMAIL_ADA_PEMILIK)
	_salah(lambda: buat_pemilik(BENGKEL_DUA, OPERATOR_UJI, "Pemilik Dua"), "email", TEKS_EMAIL_ADA_PEMILIK)
	pw2 = buat_pemilik(BENGKEL_DUA, PEMILIK_DUA, "Pemilik Dua", pwd_sementara=SANDI_KETIK)
	rahasia.append(pw2)
	assert pw2 == SANDI_KETIK, "the typed password was not the one returned"
	check_password(PEMILIK_DUA, SANDI_KETIK)
	assert akun.peran_user(PEMILIK_DUA) == {peran.PEMILIK, peran.MAX}, akun.peran_user(PEMILIK_DUA)
	assert akun._sandi_terikat(PEMILIK_DUA)


def _cek_dua_kali():
	"""Review Focus 3: a second "Tambah Pemilik" or "Bengkel Baru" is refused cleanly."""
	_salah(
		lambda: buat_pemilik(BENGKEL_UJI, "pemilik.lain@uji.invalid", "Lain"), "email", TEKS_PEMILIK_PT.format(email=PEMILIK_BARU)
	)
	_salah(lambda: buat_pemilik(BENGKEL_UJI, PEMILIK_BARU, "Pemilik Uji"), "email", TEKS_ADA_PEMILIK)
	assert not frappe.db.exists("User", "pemilik.lain@uji.invalid")
	_salah(lambda: buat_pemilik(BENGKEL_UJI, PEMILIK_BARU, "Pemilik Uji"), "email")
	assert len(_pengguna_peran(BENGKEL_UJI, peran.PEMILIK)) == 1, "two owners"
	_salah(lambda: buat_bengkel(BENGKEL_UJI, "UJX", "UJX", 3, -6.9, 107.6, "Pro"), "nama_pt", TEKS_ADA)


def _cek_reset(rahasia: list):
	from frappe.twofactor import get_default, set_default
	from frappe.utils.password import check_password

	set_default(f"{PEMILIK_BARU}_otplogin", 1)
	set_default(f"{PEMILIK_BARU}_otpsecret", "rahasia-lama")
	_sesi(PEMILIK_BARU, "cekbengkel-reset")
	pw = reset_pemilik(PEMILIK_BARU)
	rahasia.append(pw)
	assert isinstance(pw, str) and len(pw) == 16 and pw not in rahasia[:-1], "no new password"
	check_password(PEMILIK_BARU, pw)
	assert not get_default(f"{PEMILIK_BARU}_otplogin") and not get_default(f"{PEMILIK_BARU}_otpsecret")
	assert not frappe.db.count("Sessions", {"user": PEMILIK_BARU}), "the owner kept its session"
	assert akun._sandi_terikat(PEMILIK_BARU)
	_salah(lambda: reset_pemilik(PEMILIK_DUA, pwd_sementara="pendek"), "pwd_sementara")
	check_password(PEMILIK_DUA, SANDI_KETIK)  # a refused password changed nothing
	akun._user_uji(SYSMAN_UJI, akun.SYSMAN)
	for siapa in (OPERATOR_UJI, "Administrator", SYSMAN_UJI, PERTAMINA_UJI, "tidak.ada@uji.invalid"):
		assert _ditolak(lambda siapa=siapa: reset_pemilik(siapa)), f"reset_pemilik ran on {siapa}"


def _cek_pc(rahasia: list):
	"""Task 2.2c: a PC added through `perangkat.tambah` is a row Menunggu aktivasi in its bengkel's `pc` (newest
	first), and neither the code nor its hash nor a fingerprint is anywhere in `daftar()`'s answer."""
	t = perangkat.tambah(BENGKEL_UJI, "BPT")
	normal = t["kode"].replace("-", "")
	rahasia += [t["kode"], normal]
	b = next(x for x in daftar()["bengkel"] if x["company"] == BENGKEL_UJI)
	assert [p["nama"] for p in b["pc"]] == [t["nama"]], b["pc"]
	p = b["pc"][0]
	assert set(p) == KUNCI_PC, f"a PC row's keys: {sorted(p)}"
	assert (p["jenis"], p["status"]) == ("BPT", perangkat.STATUS[0]), p
	assert p["kode_berlaku_sampai"] and not p["sertifikat_sampai"], p
	kode_hash = frappe.db.get_value(perangkat.DOCTYPE, t["nama"], "kode_hash")
	assert kode_hash, "no code hash stored"
	t2 = perangkat.tambah(BENGKEL_UJI, "BPT")  # a SPBE PC belongs to a SPBE now (Phase 4 Task 1)
	rahasia += [t2["kode"], t2["kode"].replace("-", "")]
	semua = daftar()
	b = next(x for x in semua["bengkel"] if x["company"] == BENGKEL_UJI)
	assert [p["nama"] for p in b["pc"]] == [t2["nama"], t["nama"]], f"not newest first: {b['pc']}"
	teks = json.dumps(semua, default=str)
	for rahasia_pc in (normal, t["kode"], kode_hash, t2["kode"].replace("-", ""), t2["qr"]):
		assert rahasia_pc not in teks, "an activation code or its hash is in daftar()"
	assert not frappe.db.get_value(perangkat.DOCTYPE, t["nama"], "sidik")  # nothing to leak yet, and not a column
	dua = next(x for x in semua["bengkel"] if x["company"] == BENGKEL_DUA)
	assert dua["pc"] == [], "another bengkel lists this PC"
	_salah(lambda: perangkat.tambah(BENGKEL_UJI, "Timbang"), "jenis")
	assert _ditolak(lambda: perangkat.tambah("PT Tidak Ada", "BPT")), "a PC for an unknown BPT"

	# a PC SPBE (Phase 4 Task 2): Tambah PC with jenis SPBE takes a SPBE; it lists under `pc_spbe`, never a bengkel's
	spbe = perangkat._spbe_uji("CEK-BENGKEL", "MOR 3")
	ts = perangkat.tambah(spbe, "SPBE")
	rahasia += [ts["kode"], ts["kode"].replace("-", "")]
	semua = daftar()
	baris = next((x for x in semua["spbe"] if x["nama"] == spbe), None)
	assert baris and (baris["nama_spbe"], baris["mor"], baris.get("plant_floor")) == (f"SPBE Uji {spbe}", "MOR 3", None), baris
	ps = next((p for p in semua["pc_spbe"] if p["nama"] == ts["nama"]), None)
	assert ps and set(ps) == KUNCI_PC | {"spbe"}, ps
	assert (ps["jenis"], ps["status"], ps["spbe"]) == ("SPBE", perangkat.STATUS[0], spbe), ps
	assert all(p["jenis"] == "SPBE" for p in semua["pc_spbe"]), semua["pc_spbe"]
	assert not any(p["nama"] == ts["nama"] for b in semua["bengkel"] for p in b["pc"]), "a bengkel lists a PC SPBE"
	teks = json.dumps(semua, default=str)
	assert ts["kode"].replace("-", "") not in teks and ts["qr"] not in teks, "a PC SPBE's code is in daftar()"
	_salah(lambda: perangkat.tambah("SPBE Tidak Ada", "SPBE"), "lokasi", "SPBE tidak ada.")
	_salah(lambda: perangkat.tambah(BENGKEL_UJI, "SPBE"), "lokasi", "SPBE tidak ada.")  # a bengkel is no SPBE
	perangkat.cabut(ts["nama"])
	ps = next(p for p in daftar()["pc_spbe"] if p["nama"] == ts["nama"])
	assert ps["status"] == "Dicabut", ps


SPBE_UJI = "PT Uji SPBE Baru"  # made by _cek_spbe_baru (Pro): an SPBE-only PT
SPBE_DUA = "PT Uji SPBE Dua"  # made by _cek_spbe_baru (Max): BENGKEL_DUA's owner takes it too (two PTs)
PEMILIK_SPBE_UJI = "pemilik.spbe@uji.invalid"


def _cek_spbe_baru(rahasia: list):
	"""SPBE onboarding (Abel 2026-12-07): `buat_spbe` makes the PT, its SPBE site with 8 stations and its gate row, linked;
	its card is in `situs_spbe`, never `bengkel`; its owner is Pemilik SPBE; an existing owner of another PT takes it with
	`akun_lama` (role added, company added, password untouched, nothing returned) and other accounts are refused;
	Nonaktifkan on the SPBE stops its PC SPBE and its SPBE-only owner, never the owner of two PTs, and brings them back."""
	from frappe.utils.password import check_password

	frappe.set_user("Administrator")
	h = buat_spbe(SPBE_UJI, "USB", "USB", 3, -6.9, 107.6, "Pro", "Kab. Uji")
	pf = h["plant_floor"]
	assert h == {"plant_floor": pf, "company": SPBE_UJI, "spbe": "USB"}, h
	assert frappe.db.get_value("Plant Floor", pf, ["bpt_jenis", "bpt_kode", "company"]) == ("SPBE", "USB", SPBE_UJI)
	assert frappe.db.count("Workstation", {"plant_floor": pf}) == len(setup.STATIONS_SPBE)
	assert frappe.db.get_value("SPBE", "USB", ["plant_floor", "mor"]) == (pf, "MOR 3")
	_salah(lambda: buat_spbe(SPBE_UJI, "USC", "USC", 3, -6.9, 107.6, "Pro"), "nama_pt", TEKS_ADA)
	_salah(lambda: buat_spbe("PT Uji SPBE Lain", "USL", "USB", 3, -6.9, 107.6, "Pro"), "kode")
	semua = daftar()
	k = next(x for x in semua["situs_spbe"] if x["company"] == SPBE_UJI)
	assert set(k) == KUNCI_BARIS | {"gerbang", "daftar_tablet"} and (k["jenis"], k["gerbang"], k["daftar_tablet"]) == ("SPBE", "USB", 0), k
	assert not any(x["company"] == SPBE_UJI for x in semua["bengkel"]), "an SPBE listed as a bengkel"

	pw = buat_pemilik(pf, PEMILIK_SPBE_UJI, "Pemilik SPBE")
	rahasia.append(pw)
	assert akun.peran_user(PEMILIK_SPBE_UJI) == {peran.PEMILIK_SPBE}, akun.peran_user(PEMILIK_SPBE_UJI)
	assert _pemilik_sah(PEMILIK_SPBE_UJI) == [SPBE_UJI]

	# one person, two PTs: BENGKEL_DUA's owner takes SPBE_DUA, and keeps its password
	pf2 = buat_spbe(SPBE_DUA, "USD", "USD", 5, -7.2, 112.7, "Max")["plant_floor"]
	for siapa, teks in (
		(OPERATOR_UJI, TEKS_BUKAN_PEMILIK), (SYSMAN_UJI, TEKS_BUKAN_PEMILIK), ("tidak.ada@uji.invalid", TEKS_BUKAN_PEMILIK),
	):
		_salah(lambda siapa=siapa: buat_pemilik(pf2, siapa, akun_lama=1), "email", teks)
	assert buat_pemilik(pf2, PEMILIK_DUA, akun_lama=1) is None
	assert akun.peran_user(PEMILIK_DUA) == {peran.PEMILIK, peran.PEMILIK_SPBE, peran.MAX}, akun.peran_user(PEMILIK_DUA)
	assert sorted(_pemilik_sah(PEMILIK_DUA)) == sorted([BENGKEL_DUA, SPBE_DUA]), _pemilik_sah(PEMILIK_DUA)
	check_password(PEMILIK_DUA, SANDI_KETIK)  # untouched
	_salah(lambda: buat_pemilik(pf2, PEMILIK_DUA, akun_lama=1), "email", TEKS_ADA_PEMILIK)
	_salah(  # SPBE_UJI has its owner: one per PT
		lambda: buat_pemilik(pf, PEMILIK_DUA, "X"), "email", TEKS_PEMILIK_PT.format(email=PEMILIK_SPBE_UJI)
	)

	# Nonaktifkan SPBE_DUA: its PC SPBE stops, the owner of two PTs stays (BENGKEL_DUA is active)
	pc = _pc_aktif("USD", "SPBE", rahasia)
	aktifkan(SPBE_DUA, 0)
	assert not frappe.db.get_value("User", pc, "enabled"), "a deactivated SPBE's PC stayed enabled"
	assert frappe.db.get_value("User", PEMILIK_DUA, "enabled"), "the owner of two PTs was disabled"
	assert not akun.bengkel_nonaktif(PEMILIK_DUA), "the owner of two PTs is refused while one PT is active"
	assert _ditolak(lambda: perangkat.tambah("USD", "SPBE")), "a PC for a deactivated SPBE"
	assert perangkat._lokasi_nonaktif(None, "USD") and not perangkat._lokasi_nonaktif(None, "USB")
	aktifkan(SPBE_DUA, 1)
	assert frappe.db.get_value("User", pc, "enabled"), "aktifkan(1) left the SPBE's PC off"
	# an SPBE-only owner follows its SPBE, even holding a Company permission of a company with no site (written past
	# peran.atur): that is no active company (leak hunt 2026-12-07)
	tanpa = frappe.get_doc(
		{"doctype": "Company", "company_name": "PT Uji Tanpa Lokasi", "abbr": "UTL", "default_currency": "IDR",
		 "country": "Indonesia", "bpt_paket": "Pro"}  # Pro: the package check after this follows SPBE_UJI alone
	)
	tanpa.name = tanpa.company_name
	tanpa.db_insert()  # a bare row: peran.atur needs the Company to exist, nothing else of it
	frappe.get_doc(
		{"doctype": "User Permission", "user": PEMILIK_SPBE_UJI, "allow": "Company", "for_value": tanpa.name}
	).db_insert()
	aktifkan(SPBE_UJI, 0)
	assert not frappe.db.get_value("User", PEMILIK_SPBE_UJI, "enabled") and akun.bengkel_nonaktif(PEMILIK_SPBE_UJI)
	# an operator is refused on any deactivated company of its, whatever else it holds
	assert akun.bengkel_nonaktif(PEMILIK_SPBE_UJI, {peran.OPERATOR_SPBE})
	aktifkan(SPBE_UJI, 1)
	assert not akun.bengkel_nonaktif(PEMILIK_SPBE_UJI), "a site-less company refused an owner with nothing deactivated"
	assert frappe.db.get_value("User", PEMILIK_SPBE_UJI, "enabled")
	_cek_ubah_paket_spbe()


def _cek_ubah_paket_spbe():
	ubah_paket(SPBE_UJI, "Max")
	assert peran.MAX in akun.peran_user(PEMILIK_SPBE_UJI), "an SPBE owner got no Paket Max"
	ubah_paket(SPBE_UJI, "Pro")
	assert peran.MAX not in akun.peran_user(PEMILIK_SPBE_UJI)


DUA_LOKASI = "PT Uji Dua Lokasi"  # BPT first, an SPBE added (Pro)
DUA_SPBE = "PT Uji Dua SPBE"  # SPBE first, a BPT added (Max)
PEMILIK_DL = "pemilik.dl@uji.invalid"
PEMILIK_DR = "pemilik.dr@uji.invalid"  # the registered PT's owner, both owner roles (M2)


def _cek_dua_lokasi(rahasia: list):
	"""One PT, two sites (Abel 2026-12-17): `tambah_lokasi` adds an SPBE to a BPT's PT and a BPT to an SPBE's, on
	the existing Company (named `<PT> - SPBE` / `<PT> - BPT`, MOR and place inherited, the PT's package untouched);
	refused for a second site of a kind, an unknown PT or one whose site is deactivated, a bad or taken code; the PT
	has one owner, who takes the second owner role with `akun_lama`; `daftar` links the two cards; a BPT added to a
	registered PT lands on its registered Alokasi row; deactivation is per site (`_cek_nonaktif_lokasi`)."""
	from bpt import api

	frappe.set_user("Administrator")
	buat_bengkel(DUA_LOKASI, "UDL", "UDL", 4, -7.3, 110.5, "Pro", "Kab. Uji", "Wilayah Uji")
	pf = f"{DUA_LOKASI} - SPBE"
	assert saran_kode(DUA_LOKASI, "SPBE") == "UDLS" and saran_kode(DUA_LOKASI, "BPT") == "UDLB"
	assert saran_kode("PT Sumedang Indah", "SPBE") == "SMDS"
	# M3: a 5-letter abbreviation would cut back to itself; a taken code (a gate row's name) moves on to a free one
	assert saran_kode(DUA_LOKASI, "SPBE", "ABCDE") == "ABCDS" and saran_kode(DUA_LOKASI, "BPT", "abcde") == "ABCDB"
	perangkat._spbe_uji("UDQS", "MOR 4")
	assert saran_kode(DUA_LOKASI, "SPBE", "UDQ") == "UDQS2", saran_kode(DUA_LOKASI, "SPBE", "UDQ")
	assert saran_kode(DUA_LOKASI, "BPT", "UDQ") == "UDQB"
	aktifkan(DUA_LOKASI, 0)
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "SPBE", "UDLS"), "company", TEKS_LOKASI_NONAKTIF)
	aktifkan(DUA_LOKASI, 1)
	rahasia.append(buat_pemilik(DUA_LOKASI, PEMILIK_DL, "Pemilik DL"))

	# refusals, nothing written
	_salah(lambda: tambah_lokasi("PT Tidak Ada", "SPBE", "UDLS"), "company", "Perusahaan tidak ada.")
	_salah(lambda: tambah_lokasi(["x"], "SPBE", "UDLS"), "company")
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "BPT", "UDLB"), "jenis", "PT ini sudah punya BPT.")
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "Timbang", "UDLS"), "jenis")
	for kode in ("udls", "U", "ABCDEF", "UDL", None):  # the code rules, and a code the first site holds
		_salah(lambda kode=kode: tambah_lokasi(DUA_LOKASI, "SPBE", kode), "kode")
	perangkat._spbe_uji("UDLX", "MOR 4")
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "SPBE", "UDLX"), "kode", TEKS_KODE_SPBE_ADA)
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "SPBE", "UDLS", lintang=7), "lintang")
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "SPBE", "UDLS", bujur="inf"), "bujur")
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "SPBE", "UDLS", kota="Kota <x>"), "kota")
	assert not frappe.db.exists("Plant Floor", pf) and not frappe.db.exists("SPBE", "UDLS"), "a refusal wrote"
	for siapa in (PEMILIK_UJI, OPERATOR_UJI, PERTAMINA_UJI):
		frappe.set_user(siapa)
		assert _ditolak(lambda: tambah_lokasi(DUA_LOKASI, "SPBE", "UDLS")), f"{siapa} added a site"
	frappe.set_user("Administrator")

	# an SPBE added to the BPT's PT: one Company, the site's own Plant Floor, 8 stations, a linked gate row
	h = tambah_lokasi(DUA_LOKASI, "SPBE", "UDLS")
	# pemilik_ada 0: the PT's owner holds Pemilik BPT only, so the page asks for the SPBE owner step (M2)
	assert h == {"plant_floor": pf, "company": DUA_LOKASI, "spbe": "UDLS", "pemilik_ada": 0}, h
	assert frappe.db.count("Company", {"name": DUA_LOKASI}) == 1 and not frappe.db.exists("Company", pf)
	c = frappe.db.get_value("Company", DUA_LOKASI, ["abbr", "bpt_paket"])
	assert c == ("UDL", "Pro"), f"the PT's package or abbr moved: {c}"
	lantai = frappe.db.get_value(
		"Plant Floor",
		pf,
		[
			"company", "bpt_jenis", "bpt_kode", "bpt_mor", "bpt_lintang", "bpt_bujur", "bpt_kota", "bpt_wilayah",
			"warehouse", "bpt_data_contoh",
		],
	)
	asal = (DUA_LOKASI, "SPBE", "UDLS", "MOR 4", -7.3, 110.5, "Kab. Uji", "Wilayah Uji")
	assert tuple(lantai[:8]) == asal, lantai
	assert not lantai[8] and lantai[9] == 0, f"an SPBE site has no gudang: {lantai}"
	assert frappe.db.count("Workstation", {"plant_floor": pf}) == len(setup.STATIONS_SPBE)
	assert frappe.db.get_value("SPBE", "UDLS", ["plant_floor", "mor", "nama_spbe"]) == (pf, "MOR 4", DUA_LOKASI)
	assert frappe.db.count("Workstation", {"plant_floor": DUA_LOKASI}) == len(setup.STATIONS), "BPT stations moved"
	_salah(lambda: tambah_lokasi(DUA_LOKASI, "SPBE", "UDLT"), "jenis", "PT ini sudah punya SPBE.")
	assert not frappe.db.exists("Plant Floor", {"bpt_kode": "UDLT"})

	# one owner per PT, holding the owner role of each kind the PT runs
	ada = TEKS_PEMILIK_PT.format(email=PEMILIK_DL)
	_salah(lambda: buat_pemilik(pf, "lain.dl@uji.invalid", "Lain"), "email", ada)
	_salah(lambda: buat_pemilik(pf, "lain.dl@uji.invalid", akun_lama=1), "email", ada)
	_salah(lambda: buat_pemilik(pf, OPERATOR_UJI, akun_lama=1), "email", ada)
	_salah(lambda: buat_pemilik(pf, PEMILIK_DL, "Pemilik DL"), "email", TEKS_EMAIL_ADA_PEMILIK)
	assert not frappe.db.exists("User", "lain.dl@uji.invalid"), "a second owner"
	# a disabled owner (leak hunt 2026-12-17, I1 of the final fix wave): one `aktifkan` switched off (marked) still holds
	# the PT, since `aktifkan(1)` brings it back; one disabled by hand (unmarked: departed) is a dead end no more
	frappe.db.set_value("User", PEMILIK_DL, {"enabled": 0, FIELD_NONAKTIF: 1})
	_salah(lambda: buat_pemilik(pf, "lain.dl@uji.invalid", "Lain"), "email", ada)
	_salah(lambda: buat_pemilik(pf, "lain.dl@uji.invalid", akun_lama=1), "email", ada)
	frappe.db.set_value("User", PEMILIK_DL, FIELD_NONAKTIF, 0)  # now disabled by hand
	_salah(lambda: buat_pemilik(pf, "lain.dl@uji.invalid", akun_lama=1), "email", ada)  # no foreign owner attached
	_salah(lambda: buat_pemilik(pf, OPERATOR_UJI, akun_lama=1), "email", ada)
	assert not frappe.db.exists("User", "lain.dl@uji.invalid")
	frappe.db.savepoint("i1_pemilik_baru")
	assert buat_pemilik(pf, "lain.dl@uji.invalid", "Lain") is not None, "a brand-new owner may replace a departed one"
	assert frappe.db.exists("User", "lain.dl@uji.invalid") and peran.PEMILIK_SPBE in akun.peran_user("lain.dl@uji.invalid")
	frappe.db.rollback(save_point="i1_pemilik_baru")
	frappe.db.set_value("User", PEMILIK_DL, "enabled", 1)
	assert not frappe.db.exists("User", "lain.dl@uji.invalid"), "a second owner beside an enabled one"
	assert buat_pemilik(pf, PEMILIK_DL, akun_lama=1) is None
	assert akun.peran_user(PEMILIK_DL) == {peran.PEMILIK, peran.PEMILIK_SPBE}, akun.peran_user(PEMILIK_DL)
	izin = frappe.get_all(
		"User Permission", filters={"user": PEMILIK_DL, "allow": "Plant Floor"}, pluck="for_value"
	)
	assert sorted(izin) == sorted([DUA_LOKASI, pf]), f"the owner's Plant Floor permissions: {izin}"
	assert _perusahaan(PEMILIK_DL) == [DUA_LOKASI] and _pemilik_sah(PEMILIK_DL) == [DUA_LOKASI]
	_salah(lambda: buat_pemilik(pf, PEMILIK_DL, akun_lama=1), "email", TEKS_ADA_PEMILIK)

	# the two cards know each other; the suggestion is for the card with no sibling only
	semua = daftar()
	b = next(x for x in semua["bengkel"] if x["company"] == DUA_LOKASI)
	s = next(x for x in semua["situs_spbe"] if x["company"] == DUA_LOKASI)
	assert set(b) == KUNCI_BARIS and set(s) == KUNCI_BARIS | {"gerbang", "daftar_tablet"}, (sorted(b), sorted(s))
	assert (b["lokasi"], s["lokasi"]) == (DUA_LOKASI, pf), (b["lokasi"], s["lokasi"])
	assert b["saudara"] == {"plant_floor": pf, "jenis": "SPBE", "kode": "UDLS"}, b["saudara"]
	assert s["saudara"] == {"plant_floor": DUA_LOKASI, "jenis": "BPT", "kode": "UDL"}, s["saudara"]
	assert b["saran_kode"] is None and s["saran_kode"] is None
	assert [p["email"] for p in b["pemilik"]] == [p["email"] for p in s["pemilik"]] == [PEMILIK_DL]
	assert (s["gerbang"], s["paket"], s["mor"]) == ("UDLS", "Pro", 4), s
	smd = next(x for x in semua["bengkel"] if x["kode"] == "SMD")
	assert smd["saudara"] is None and smd["saran_kode"] == "SMDS", (smd["saudara"], smd["saran_kode"])

	# the other way round: an SPBE-first PT gets a BPT, with its gudang and its Alokasi row
	buat_spbe(DUA_SPBE, "UDB", "UDB", 5, -7.2, 112.7, "Max")
	pf2 = f"{DUA_SPBE} - BPT"
	k = next(x for x in daftar()["situs_spbe"] if x["company"] == DUA_SPBE)
	assert (k["saudara"], k["saran_kode"]) == (None, "UDBB"), k
	h = tambah_lokasi(DUA_SPBE, "BPT", "UDBB", kota="Kota Baru")
	assert h == {"plant_floor": pf2, "company": DUA_SPBE, "spbe": None, "pemilik_ada": 0}, h  # no owner yet
	lantai = frappe.db.get_value(
		"Plant Floor", pf2, ["bpt_jenis", "bpt_kode", "bpt_mor", "warehouse", "bpt_kota", "bpt_data_contoh"]
	)
	assert tuple(lantai) == ("BPT", "UDBB", "MOR 5", stok.gudang(DUA_SPBE), "Kota Baru", 0), lantai
	assert frappe.db.exists("Warehouse", stok.gudang(DUA_SPBE)), "no gudang for the new BPT"
	assert not frappe.db.get_value("Plant Floor", DUA_SPBE, "warehouse"), "the SPBE site got the gudang"
	tata = len(setup._tata("UDBB")["stasiun"])
	assert frappe.db.count("Workstation", {"plant_floor": pf2}) == tata == len(setup.STATIONS)
	assert frappe.db.count("Alokasi Tabung", {"plant_floor": pf2}) == 1, "no Alokasi row for the added BPT"
	assert frappe.db.get_value("Company", DUA_SPBE, "bpt_paket") == "Max"
	_salah(lambda: tambah_lokasi(DUA_SPBE, "BPT", "UDBC"), "jenis", "PT ini sudah punya BPT.")
	assert saran_kode(DUA_SPBE, "BPT") == "UDBB2", "the suggestion took a code a Plant Floor holds"  # M3
	b2 = next(x for x in daftar()["bengkel"] if x["company"] == DUA_SPBE)
	assert b2["saudara"] == {"plant_floor": DUA_SPBE, "jenis": "SPBE", "kode": "UDB"}, b2["saudara"]

	# a registered PT that runs an SPBE (made some other way: SPBE Baru refuses a registered name) gets its BPT on the
	# registered Alokasi row, so the map keeps one pin
	bebas = {"plant_floor": ("is", "not set")}
	libre = next(
		(t for t in daftar()["terdaftar"] if frappe.db.exists("Alokasi Tabung", {"name": t["nama"], **bebas})), None
	)  # one with a free registered row (a sample BPT registered under another name, UJB, holds its own)
	assert libre, "every registered BPT is a site here: nothing to replay with"
	nama = libre["nama"]
	setup.pasang_situs(
		{"pf": nama, "kode": "UDR", "company": nama, "abbr": "UDR", "kota": "", "wilayah": "", "mor": libre["mor"],
		 "lintang": -6.9, "bujur": 107.6, "jenis": "SPBE"},
		contoh=False,
	)
	# M2: the PT's owner already holds Pemilik BPT as well as Pemilik SPBE: the page skips the owner step
	peran.atur(akun._user_uji(PEMILIK_DR, peran.PEMILIK, peran.PEMILIK_SPBE).name, nama)
	h3 = tambah_lokasi(nama, "BPT", "UDRB")
	assert h3["pemilik_ada"] == 1, h3
	pf3 = h3["plant_floor"]
	assert pf3 == f"{nama} - BPT"
	assert frappe.db.get_value("Alokasi Tabung", nama, "plant_floor") == pf3, "the registered row missed the BPT"
	assert not frappe.db.exists("Alokasi Tabung", pf3), "a second Alokasi row for the registered PT"
	peta = api.peta()
	assert pf3 in {x["name"] for x in peta["sites"]}, "the added BPT is not on the map"
	nama_peta = [lipat_nama(t["nama"]) for t in peta["terdaftar"]]
	assert nama_peta.count(lipat_nama(pf3)) == 1 and lipat_nama(nama) not in nama_peta, "a copy pin by the BPT"
	_cek_nonaktif_lokasi(rahasia)


OWNER_DL_BPT = "pemilik.dl.bpt@uji.invalid"  # hand-made Pemilik BPT only, in a PT that also runs an SPBE (M1)
OPERATOR_DL_BPT = "operator.dl.bpt@uji.invalid"
OPERATOR_DL_SPBE = "operator.dl.spbe@uji.invalid"
OPERATOR_DL_TANPA = "operator.dl.tanpa@uji.invalid"  # hand-made: a Company permission, no Plant Floor permission


def _cek_nonaktif_lokasi(rahasia: list):
	"""Deactivation is per site (Abel 2026-12-17): `aktifkan(plant_floor, 0)` on a PT's SPBE stops that site's operator,
	PC SPBE and waiting codes only; the BPT's operator, PC and codes and the owner stay. The owner is stopped once no site of
	its is active, and comes back (marked ones only) with the first site reactivated. `akun.bengkel_nonaktif` follows."""
	pf_b, pf_s = DUA_LOKASI, f"{DUA_LOKASI} - SPBE"  # DUA_LOKASI has its owner (both roles), BPT "UDL" and SPBE "UDLS"
	op_b = akun._user_uji(OPERATOR_DL_BPT, peran.OPERATOR).name
	op_s = akun._user_uji(OPERATOR_DL_SPBE, peran.OPERATOR_SPBE).name
	peran.atur(op_b, DUA_LOKASI, pf_b)
	peran.atur(op_s, DUA_LOKASI, pf_s)
	pc_b = _pc_aktif(pf_b, "BPT", rahasia)
	pc_s = _pc_aktif("UDLS", "SPBE", rahasia)
	tunggu_s = perangkat.tambah("UDLS", "SPBE")
	tunggu_b = perangkat.tambah(pf_b, "BPT")
	rahasia += [tunggu_s["kode"], tunggu_s["kode"].replace("-", ""), tunggu_b["kode"], tunggu_b["kode"].replace("-", "")]

	def hidup(*u) -> list:
		return [int(bool(frappe.db.get_value("User", x, "enabled"))) for x in u]

	def nonaktif(pf) -> int:
		return frappe.db.get_value("Plant Floor", pf, "bpt_nonaktif") or 0

	assert hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s) == [1] * 5, "the accounts are not all enabled before"
	# fail closed: an operator hand-made with a Company permission and no Plant Floor permission belongs to every site of
	# the PT. `bengkel_nonaktif` refuses it once a site of the PT is deactivated (judged apart from `aktifkan`: the flag
	# is set by hand here and put back), and the operator of a site that holds a Plant Floor permission is not touched
	op_x = akun._user_uji(OPERATOR_DL_TANPA, peran.OPERATOR).name
	peran._tulis(op_x, [("Company", DUA_LOKASI)])
	assert not akun.bengkel_nonaktif(op_x), "an operator is refused with nothing deactivated"
	frappe.db.set_value("Plant Floor", pf_s, "bpt_nonaktif", 1)
	assert akun.bengkel_nonaktif(op_x), "a site-less operator signs in to a PT with a deactivated site"
	assert not akun.bengkel_nonaktif(op_b), "the BPT's operator is refused for the PT's SPBE"
	frappe.db.set_value("Plant Floor", pf_s, "bpt_nonaktif", 0)
	# the SPBE alone: its operator, PC and waiting code stop; the BPT's and the owner do not
	aktifkan(pf_s, 0)
	assert (nonaktif(pf_b), nonaktif(pf_s)) == (0, 1), "aktifkan(SPBE) marked the wrong site"
	assert hidup(op_x) == [0] and frappe.db.get_value("User", op_x, FIELD_NONAKTIF) == 1, "site-less operator missed"
	assert akun.bengkel_nonaktif(op_x), "a disabled site-less operator is not refused"
	assert hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s) == [1, 1, 0, 1, 0], hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s)
	assert not frappe.db.get_value(perangkat.DOCTYPE, tunggu_s["nama"], "kode_hash"), "the SPBE's waiting code stayed"
	assert frappe.db.get_value(perangkat.DOCTYPE, tunggu_b["nama"], "kode_hash"), "the BPT's waiting code was cleared"
	assert akun.bengkel_nonaktif(op_s) and not akun.bengkel_nonaktif(op_b) and not akun.bengkel_nonaktif(PEMILIK_DL)
	rahasia.append(perangkat.tambah(pf_b, "BPT")["kode"])  # a PC for the active BPT still works
	assert _ditolak(lambda: perangkat.tambah("UDLS", "SPBE")), "a PC for the deactivated SPBE"
	assert _ditolak(lambda: buat_pemilik(pf_s, PEMILIK_DL, akun_lama=1)), "an owner for the deactivated SPBE"
	# the owner's own screen: it may not switch an operator on at the deactivated SPBE, but may at the active BPT
	from bpt.replikasi import akun_pemilik

	frappe.set_user(PEMILIK_DL)
	assert _ditolak(lambda: akun_pemilik.simpan_user(op_s, "Operator SPBE", pf_s, 1)), "an operator on a deactivated SPBE"
	assert akun_pemilik.simpan_user(op_b, "Operator BPT", pf_b, 1)["aktif"] == 1, "the active BPT was refused"
	# nor a password or OTP reset for the deactivated site's operator (leak hunt 2026-12-17): a reset is a way back in
	assert _ditolak(lambda: akun_pemilik.sandi_sementara(op_s)), "a temporary password for a deactivated SPBE's operator"
	assert _ditolak(lambda: akun_pemilik.reset_2fa(op_s)), "an OTP reset for a deactivated SPBE's operator"
	frappe.set_user("Administrator")
	# the BPT too: no site left, so the owner stops (marked) and the BPT's accounts with it
	aktifkan(pf_b, 0)
	assert hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s) == [0] * 5, hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s)
	assert frappe.db.get_value("User", PEMILIK_DL, FIELD_NONAKTIF) == 1 and akun.bengkel_nonaktif(PEMILIK_DL)
	# the SPBE back: the owner (marked) and the SPBE's PC return, both operators stay off, the BPT's PC too
	aktifkan(pf_s, 1)
	assert (nonaktif(pf_b), nonaktif(pf_s)) == (1, 0)
	assert hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s) == [1, 0, 0, 0, 1], hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s)
	assert not frappe.db.get_value("User", PEMILIK_DL, FIELD_NONAKTIF), "the owner kept its mark"
	assert not akun.bengkel_nonaktif(PEMILIK_DL), "an owner with an active site is refused"
	assert akun.bengkel_nonaktif(op_b), "the deactivated BPT's operator is not refused"
	aktifkan(pf_b, 1)
	assert hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s) == [1, 0, 0, 1, 1], hidup(PEMILIK_DL, op_b, op_s, pc_b, pc_s)
	assert not akun.bengkel_nonaktif(op_b) and not akun.bengkel_nonaktif(op_s)
	# M1: an owner's active site is one of the kind of its roles. A Pemilik BPT only (hand-made beside PEMILIK_DL) of a PT
	# that also runs an SPBE: with the BPT deactivated its scope would be empty, so it stops though the SPBE is active
	solo = akun._user_uji(OWNER_DL_BPT, peran.PEMILIK).name
	peran.atur(solo, DUA_LOKASI)
	assert hidup(solo) == [1] and not akun.bengkel_nonaktif(solo)
	aktifkan(pf_s, 0)  # its own kind runs: it stays
	assert hidup(solo) == [1] and not akun.bengkel_nonaktif(solo), "the owner of the BPT stopped with the SPBE"
	aktifkan(pf_s, 1)
	aktifkan(pf_b, 0)  # the SPBE is active, the BPT is not
	assert hidup(solo, PEMILIK_DL) == [0, 1], hidup(solo, PEMILIK_DL)  # PEMILIK_DL holds Pemilik SPBE too: stays
	assert frappe.db.get_value("User", solo, FIELD_NONAKTIF) == 1 and akun.bengkel_nonaktif(solo)
	assert not akun.bengkel_nonaktif(PEMILIK_DL)
	assert akun.bengkel_nonaktif(solo, {peran.PEMILIK}) and not akun.bengkel_nonaktif(solo, {peran.PEMILIK_SPBE})
	aktifkan(pf_s, 0)  # both off: both owners stop
	assert hidup(solo, PEMILIK_DL) == [0, 0], hidup(solo, PEMILIK_DL)
	aktifkan(pf_s, 1)  # the SPBE alone back: its owner returns, the BPT-only owner stays off and keeps its mark
	assert hidup(solo, PEMILIK_DL) == [0, 1], hidup(solo, PEMILIK_DL)
	assert frappe.db.get_value("User", solo, FIELD_NONAKTIF) == 1, "the BPT-only owner lost its mark"
	aktifkan(pf_b, 1)
	assert hidup(solo) == [1] and not akun.bengkel_nonaktif(solo), "aktifkan(1) left the BPT-only owner off"
	assert not frappe.db.get_value("User", solo, FIELD_NONAKTIF)
	_salah(lambda: aktifkan(pf_b, 2), "aktif")
	assert _ditolak(lambda: aktifkan(f"{DUA_LOKASI} - Tidak Ada", 0)), "aktifkan on an unknown site"


def _spbe_lantai() -> str:
	"""The seeded sample SPBE's Plant Floor (CNR), for `_cek_daftar_spbe` and `_cek_jaga`."""
	pf = next(s["pf"] for s in setup.SITUS if s["jenis"] == "SPBE")
	assert frappe.db.exists("Plant Floor", pf), f"{pf} is not seeded: run bpt.setup.seed_demo first"
	return pf


def _cek_daftar_tablet():
	"""Design 2026-12-22: `atur_daftar_tablet` sets SPBE.daftar_tablet through the document and `daftar`'s SPBE card
	shows it; a bad value is `Salah` on `aktif`, an unknown or malformed SPBE the one refusal; switching it on moves the
	gate's own masters past the other PCs' cursors (`master_spbe.segarkan`); a plain save cannot set it (permlevel 1)."""
	import uuid

	from frappe.utils import now_datetime

	frappe.set_user("Administrator")
	pf = _spbe_lantai()
	g = frappe.db.get_value("SPBE", {"plant_floor": pf})
	assert g, f"no gate row on {pf}: _cek_daftar_spbe runs first"

	def kartu() -> dict:
		return next(x for x in daftar()["situs_spbe"] if x["plant_floor"] == pf)

	assert kartu()["daftar_tablet"] == 0 and kartu()["gerbang"] == g
	for salah in (2, "ya", True, None, ["1"]):
		_salah(lambda a=salah: atur_daftar_tablet(g, a), "aktif")
	for spbe in ("TIDAK-ADA", ["x"], None, ""):
		assert _ditolak(lambda s=spbe: atur_daftar_tablet(s, 1)), spbe
	# a plain save by a System Manager (Administrator skips permlevels) leaves it as it was: only this method writes it
	sm = frappe.get_doc(
		{"doctype": "User", "email": "cek-tablet@contoh.test", "first_name": "Cek Tablet", "send_welcome_email": 0, "roles": [{"role": "System Manager"}]}
	).insert(ignore_permissions=True)
	frappe.set_user(sm.name)
	try:
		doc = frappe.get_doc("SPBE", g)
		doc.daftar_tablet = 1
		doc.save()
	finally:
		frappe.set_user("Administrator")
	assert not frappe.db.get_value("SPBE", g, "daftar_tablet"), "a plain save set daftar_tablet"
	mor = frappe.db.get_value("SPBE", g, "mor")
	pt = frappe.get_doc(
		{"doctype": "Perusahaan SPBE", "spbe": g, "mor": mor, "code": "UJT-1", "nama": "PT Uji Tablet", "kind": "AGENT", "status": "ACTIVE", "seq": 1}
	).insert(ignore_permissions=True, set_name=str(uuid.uuid4()))
	sebelum = now_datetime()
	assert atur_daftar_tablet(g, "1") == {"spbe": g, "daftar_tablet": 1}
	assert frappe.db.get_value("SPBE", g, "daftar_tablet") == 1 and kartu()["daftar_tablet"] == 1
	assert frappe.db.get_value("Perusahaan SPBE", pt.name, "modified") >= sebelum, "segarkan did not touch the gate's company"
	assert atur_daftar_tablet(g, 1) == {"spbe": g, "daftar_tablet": 1}  # again: no change
	assert atur_daftar_tablet(g, 0) == {"spbe": g, "daftar_tablet": 0}
	assert kartu()["daftar_tablet"] == 0


def _cek_daftar_spbe():
	"""Task 7 (2026-11-24): Daftar SPBE links the gate row to its SPBE Plant Floor. Refused: a BPT, an unknown Plant
	Floor, one already linked, a taken or malformed code; the MOR defaults from the Plant Floor; `daftar().lokasi_spbe`
	lists the SPBE Plant Floors with no gate row yet. A new SPBE row on the cloud without a Plant Floor is refused by
	its controller (Desk), the checks' own `_spbe_uji` rows excepted."""
	frappe.set_user("Administrator")
	pf = _spbe_lantai()
	ada = frappe.db.get_value("SPBE", {"plant_floor": pf})
	if ada:  # a real gate row: unlinked inside the rollback, through the document (no unlogged write)
		doc = frappe.get_doc("SPBE", ada)
		doc.plant_floor = None
		doc.flags.bpt_lepas_lokasi = True  # it may hold data (kendaraan_desk's SPBE-UJI-CNR): SPBE.validate refuses that
		doc.save(ignore_permissions=True)
	mor = frappe.db.get_value("Plant Floor", pf, "bpt_mor")
	assert {"nama": pf, "mor": mor} in daftar()["lokasi_spbe"], daftar()["lokasi_spbe"]
	assert all(x["nama"] != "PT Sumedang Indah" for x in daftar()["lokasi_spbe"]), "a BPT offered as an SPBE"
	_salah(lambda: daftar_spbe("CEK-DS1", "SPBE Uji", "", "", "PT Sumedang Indah"), "plant_floor")
	_salah(lambda: daftar_spbe("CEK-DS1", "SPBE Uji", "", "", "PT Tidak Ada"), "plant_floor")
	_salah(lambda: daftar_spbe("CEK-DS1", "SPBE Uji", "", "", ""), "plant_floor")
	_salah(lambda: daftar_spbe("cek ds1", "SPBE Uji", "", "", pf), "kode")
	_salah(lambda: daftar_spbe("CEK-DS1", "SPBE <b>", "", "", pf), "nama_spbe")
	_salah(lambda: daftar_spbe("CEK-DS1", "SPBE Uji", "MOR 9", "", pf), "mor")
	for mor_aneh in (3, ["MOR 3"], {"x": 1}):  # not a string: the field's answer, never a 500 (fix round 1)
		_salah(lambda m=mor_aneh: daftar_spbe("CEK-DS1", "SPBE Uji", m, "", pf), "mor")
	# leak hunt RISK 2: the gate row's MOR is its site's, never one picked by hand (that MOR would read its gate data)
	lain = "MOR 1" if mor != "MOR 1" else "MOR 2"
	_salah(lambda: daftar_spbe("CEK-DS1", "SPBE Uji", lain, "", pf), "mor")
	h = daftar_spbe("CEK-DS1", "SPBE Uji", "", "Sumedang", pf)
	assert h == {"spbe": "CEK-DS1", "plant_floor": pf}, h
	row = frappe.db.get_value("SPBE", "CEK-DS1", ["mor", "plant_floor", "kota"], as_dict=True)
	assert (row.mor, row.plant_floor, row.kota) == (mor, pf, "Sumedang"), f"MOR not from the Plant Floor: {row}"
	_cek_spbe_ikut_lantai(pf, mor, lain)
	assert all(x["nama"] != pf for x in daftar()["lokasi_spbe"]), "a linked SPBE still offered"
	_salah(lambda: daftar_spbe("CEK-DS2", "SPBE Dua", "", "", pf), "plant_floor")  # already linked
	# a second tab that passed the pre-checks before the first committed: the unique index answers inline
	global _lokasi_spbe
	asli = _lokasi_spbe
	_lokasi_spbe = lambda: [{"nama": pf, "mor": mor}]  # noqa: E731
	try:
		_salah(lambda: daftar_spbe("CEK-DS2", "SPBE Dua", "", "", pf), "plant_floor", "Pilih SPBE (lokasi) yang belum terdaftar.")
	finally:
		_lokasi_spbe = asli
	assert not frappe.db.exists("SPBE", "CEK-DS2") and frappe.db.exists("SPBE", "CEK-DS1"), "the race left a row or lost one"
	_salah(lambda: daftar_spbe("CEK-DS1", "SPBE Lagi", "", "", pf), "kode")  # the code is taken
	for siapa in (PEMILIK_UJI, OPERATOR_UJI, PERTAMINA_UJI):
		frappe.set_user(siapa)
		assert _ditolak(lambda: daftar_spbe("CEK-DS3", "SPBE Tiga", "", "", pf)), f"{siapa} registered an SPBE"
	frappe.set_user("Administrator")
	assert not frappe.db.exists("SPBE", "CEK-DS2") and not frappe.db.exists("SPBE", "CEK-DS3")
	# the controller: on the cloud a new gate row needs its SPBE Plant Floor (Desk's New SPBE, frappe.client.insert)
	try:
		frappe.get_doc({"doctype": "SPBE", "kode": "CEK-DS4", "nama_spbe": "SPBE Empat", "mor": "MOR 3"}).insert()
	except frappe.ValidationError:
		frappe.clear_messages()
	else:
		raise AssertionError("a new SPBE without a Plant Floor was saved on the cloud")
	try:
		frappe.get_doc(
			{"doctype": "SPBE", "kode": "CEK-DS4", "nama_spbe": "SPBE Empat", "mor": "MOR 3", "plant_floor": "PT Sumedang Indah"}
		).insert()
	except frappe.ValidationError:
		frappe.clear_messages()
	else:
		raise AssertionError("an SPBE gate row linked to a BPT was saved")
	assert frappe.allowed_http_methods_for_whitelisted_func[daftar_spbe] == ["POST"], "daftar_spbe must be POST only"


def _cek_spbe_ikut_lantai(pf: str, mor: str, lain: str):
	"""Leak hunt RISK 2 (inside `_cek_daftar_spbe`, gate row CEK-DS1 on `pf`): `SPBE.validate` refuses a MOR other
	than its Plant Floor's, a Plant Floor MOR move carries the gate row (through its document, so it is logged), and a
	gate row with data is never moved to another SPBE site (its history would go to that site's owner)."""
	gerbang = frappe.get_doc("SPBE", "CEK-DS1")
	gerbang.mor = lain
	try:
		gerbang.save(ignore_permissions=True)
	except frappe.ValidationError:
		frappe.clear_messages()
	else:
		raise AssertionError("SPBE.validate kept a MOR other than its Plant Floor's")
	lantai = frappe.get_doc("Plant Floor", pf)
	lantai.bpt_mor = lain
	lantai.save(ignore_permissions=True)
	assert frappe.db.get_value("SPBE", "CEK-DS1", "mor") == lain, "a Plant Floor MOR move left its gate row behind"
	lantai.reload()
	lantai.bpt_mor = mor
	lantai.save(ignore_permissions=True)
	assert frappe.db.get_value("SPBE", "CEK-DS1", "mor") == mor
	# clearing the MOR is refused by the site with its own text, not Frappe's missing-field one of the gate row (2026-12-01)
	lantai.reload()
	lantai.bpt_mor = ""
	try:
		lantai.save(ignore_permissions=True)
	except frappe.ValidationError:
		pesan = str(frappe.local.message_log[-1:])
		frappe.clear_messages()
		assert "MOR wajib diisi" in pesan, f"clearing the MOR: {pesan}"
	else:
		raise AssertionError("an SPBE site with a gate row lost its MOR")
	lantai.reload()
	# a second SPBE site, and a data row on the gate: moving the gate there is refused. Global search off meanwhile
	# (like peran._check): __global_search is MyISAM, outside the rollback
	cari, frappe.local.conf.disable_global_search = frappe.local.conf.get("disable_global_search"), 1
	try:
		kedua = frappe.get_doc(
			{"doctype": "Plant Floor", "floor_name": "Cek Bengkel SPBE", "company": lantai.company, "bpt_kode": "CBS",
			 "bpt_jenis": "SPBE", "bpt_mor": mor}
		).insert(ignore_permissions=True).name  # fmt: skip
	finally:
		frappe.local.conf.disable_global_search = cari
		frappe.db.sql("delete from `__global_search` where name = %s", "Cek Bengkel SPBE")
	frappe.db.savepoint("cek_spbe_data")
	# gate events (SPBE_LAIN) alone are data too
	frappe.get_doc(
		{"doctype": "Kejadian Gate SPBE", "name": "cek-ds1-kejadian", "spbe": "CEK-DS1", "code": "SYSTEM"}
	).db_insert()
	assert frappe.get_doc("SPBE", "CEK-DS1")._punya_data(), "a gate row with only gate events counts as empty"
	frappe.db.rollback(save_point="cek_spbe_data")
	frappe.db.savepoint("cek_spbe_data")
	frappe.get_doc(
		{"doctype": "Perusahaan SPBE", "name": "cek-ds1-pt", "spbe": "CEK-DS1", "nama": "PT Cek", "code": "CEK"}
	).db_insert()
	gerbang = frappe.get_doc("SPBE", "CEK-DS1")
	gerbang.plant_floor = kedua
	try:
		gerbang.save(ignore_permissions=True)
	except frappe.ValidationError:
		frappe.clear_messages()
	else:
		raise AssertionError("a gate row with data moved to another SPBE site")
	# the step around it (2026-12-01): clear the site, save, then set another one. Clearing is refused already
	gerbang = frappe.get_doc("SPBE", "CEK-DS1")
	gerbang.plant_floor = None
	try:
		gerbang.save(ignore_permissions=True)
	except frappe.ValidationError:
		frappe.clear_messages()
	else:
		raise AssertionError("a gate row with data was unlinked from its SPBE site")
	# a client can't set the checks' flag: `flags` is a reserved key Frappe drops from a posted doc (leak hunt 2026-12-01)
	from frappe.client import save as simpan_klien

	d = frappe.get_doc("SPBE", "CEK-DS1").as_dict()
	d.update(plant_floor=None, flags={"bpt_lepas_lokasi": 1})
	_harus_ditolak(lambda: simpan_klien(frappe.as_json(d)), "dilepas", "a posted flags.bpt_lepas_lokasi unlinked a gate row")
	# the site stays an SPBE, and is never merged, while its gate row is linked (leak hunt 2026-12-01)
	lantai.reload()
	lantai.bpt_jenis = "BPT"
	_harus_ditolak(lambda: lantai.save(ignore_permissions=True), "Jenis lokasi", "a linked SPBE site turned into a BPT")
	_harus_ditolak(
		lambda: frappe.rename_doc("Plant Floor", pf, kedua, merge=True, force=True), "digabung", "a linked SPBE site was merged"
	)
	assert frappe.db.get_value("SPBE", "CEK-DS1", "plant_floor") == pf, "the merge moved the gate row"
	frappe.db.rollback(save_point="cek_spbe_data")  # the data row goes
	gerbang.reload()
	gerbang.plant_floor = kedua  # no data yet: a fresh gate may still be pointed at the right site
	gerbang.save(ignore_permissions=True)
	gerbang.plant_floor = pf
	gerbang.save(ignore_permissions=True)


def _cek_ubah_paket():
	assert peran.MAX not in akun.peran_user(PEMILIK_BARU)
	ubah_paket(BENGKEL_UJI, "Max")
	assert frappe.db.get_value("Company", BENGKEL_UJI, "bpt_paket") == "Max"
	assert peran.MAX in akun.peran_user(PEMILIK_BARU), "the owner did not gain Paket Max"
	ubah_paket(BENGKEL_UJI, "Pro")
	assert peran.MAX not in akun.peran_user(PEMILIK_BARU), "the owner kept Paket Max on Pro"
	_salah(lambda: ubah_paket(BENGKEL_UJI, "Gold"), "paket")
	assert _ditolak(lambda: ubah_paket("PT Tidak Ada", "Max")), "a package for an unknown company"


def _cek_nonaktif_pintu(mulai: int, rahasia: list):
	"""Review Focus 5: a deactivated bengkel's back doors stay shut."""
	import os

	from bpt.replikasi import akun_pemilik

	frappe.set_user(PEMILIK_BARU)  # the operator, made on the owner's own screen
	akun_pemilik.simpan_user(OPERATOR_BARU, "Operator Uji", BENGKEL_UJI, 1)
	frappe.set_user("Administrator")
	# the bengkel's PCs, activated in process: two PC BPTs (role PC BPT) follow it (a SPBE PC belongs to a SPBE,
	# not a bengkel, since Phase 4 Task 1)
	pc_uji = _pc_aktif(BENGKEL_UJI, "BPT", rahasia)
	pc_dua = _pc_aktif(BENGKEL_UJI, "BPT", rahasia)
	assert akun.peran_user(pc_uji) == {akun_pc.PERAN} and akun.peran_user(pc_dua) == {akun_pc.PERAN}
	# Task 2.4a: a PC still waiting with its code (item 3b) and one our team revokes while deactivated (item 4)
	tunggu = perangkat.tambah(BENGKEL_UJI, "BPT")
	rahasia += [tunggu["kode"], tunggu["kode"].replace("-", "")]
	pc_cabut = _pc_aktif(BENGKEL_UJI, "BPT", rahasia)
	semua = (PEMILIK_BARU, OPERATOR_BARU, pc_uji, pc_dua)
	for i, u in enumerate(semua):
		assert frappe.db.get_value("User", u, "enabled"), f"{u} not enabled before"
		_sesi(u, f"cekbengkel-{i}")
	log_awal = frappe.db.count("Log Replikasi", {"ref_doctype": "Plant Floor", "nama": BENGKEL_UJI})
	smd_awal = frappe.db.get_value("User", OPERATOR_UJI, "enabled")

	# RISK 3: a departed owner and a PC whose key leaked, both disabled by hand before the deactivation
	lama = akun._user_uji(PEMILIK_LAMA, peran.PEMILIK, enabled=0)
	peran.atur(lama.name, BENGKEL_UJI)
	pc_mati = _pc_aktif(BENGKEL_UJI, "BPT", rahasia)
	kunci_mati = frappe.db.get_value("User", pc_mati, "api_key")
	m = frappe.get_doc("User", pc_mati)
	m.enabled = 0
	m.save(ignore_permissions=True)
	assert not frappe.db.get_value("User", pc_mati, "enabled")

	# RISK 1: Frappe's User save calls login_manager.logout for a disabled user, whose delete_session commits (in
	# this check a commit raises AssertionError). A request has a login manager; the stub does what Frappe's does
	from frappe.core.doctype.user.user import User
	from frappe.sessions import clear_sessions

	class Pengelola:
		def logout(self, arg="", user=None):
			clear_sessions(user)

	lm_asli = getattr(frappe.local, "login_manager", None)
	frappe.local.login_manager = Pengelola()
	validate_asli = User.validate
	try:
		# the second save fails: nothing is left half done (and nothing was committed before it)
		simpan = []

		def validate(self, *a, **k):
			simpan.append(self.name)
			if len(simpan) == 2:
				raise RuntimeError("uji: simpan kedua gagal")
			return validate_asli(self, *a, **k)

		frappe.db.savepoint("cek_aktifkan")
		User.validate = validate
		try:
			aktifkan(BENGKEL_UJI, 0)
			raise AssertionError("aktifkan went through a failing save")
		except RuntimeError as e:
			assert str(e) == "uji: simpan kedua gagal", e
		finally:
			User.validate = validate_asli
			frappe.db.rollback(save_point="cek_aktifkan")
		assert len(simpan) == 2 and not frappe.db.get_value("Plant Floor", BENGKEL_UJI, "bpt_nonaktif")
		for u in semua:
			assert frappe.db.get_value("User", u, "enabled"), f"{u} disabled by a failed aktifkan"

		# Setelan Akses (Abel 2026-11-24): with the owner's and operator's cloud `login` off, their accounts are
		# refused roles on the cloud, yet Nonaktifkan still saves them disabled
		from bpt import akses

		akses._tulis({
			**akses.BAWAAN,
			peran.PEMILIK: akses.BAWAAN[peran.PEMILIK] - {"login"},
			peran.OPERATOR: akses.BAWAAN[peran.OPERATOR] - {"login"},
		})
		aktifkan(BENGKEL_UJI, 0)
		akses._tulis(akses.BAWAAN)
	finally:
		User.validate = validate_asli
		frappe.local.login_manager = lm_asli
	assert frappe.db.get_value("Plant Floor", BENGKEL_UJI, "bpt_nonaktif") == 1
	for u in semua:
		assert frappe.db.get_value("User", u, FIELD_NONAKTIF) == 1, f"{u} not marked"
	for u in (PEMILIK_LAMA, pc_mati):
		assert not frappe.db.get_value("User", u, "enabled") and not frappe.db.get_value("User", u, FIELD_NONAKTIF)

	# Task 2.4a item 3b: a code made before Nonaktifkan dies with it; activating with it is a bad code, no account
	assert not frappe.db.get_value(perangkat.DOCTYPE, tunggu["nama"], "kode_hash"), "aktifkan(0) kept a waiting code"
	n_user = frappe.db.count("User")
	frappe.cache.delete_keys("bpt_perangkat_gagal:")
	frappe.set_user("Guest")
	try:
		with perangkat._gerbang_uji(konfig("bpt_perangkat_gerbang")), perangkat._tanpa_commit():
			perangkat._harus(
				lambda: perangkat.aktivasi(
					kode=tunggu["kode"], jenis="BPT", csr=perangkat._csr_uji()[1], versi_agen="1.0.0"
				),
				frappe.PermissionError,
				perangkat.TEKS_KODE,
			)
	finally:
		frappe.set_user("Administrator")
		frappe.cache.delete_keys("bpt_perangkat_gagal:")
	assert frappe.db.get_value(perangkat.DOCTYPE, tunggu["nama"], "status") == perangkat.STATUS[0]
	assert frappe.db.count("User") == n_user, "a deactivated bengkel's code made an account"
	# item 4: revoking a PC of a deactivated bengkel clears its mark, so aktifkan(1) cannot bring it back
	perangkat.cabut(frappe.db.get_value(perangkat.DOCTYPE, {"user": pc_cabut}, "name"))
	assert not frappe.db.get_value("User", pc_cabut, FIELD_NONAKTIF), "cabut kept the deactivation mark"

	# RISK 2's defense in depth: an owner of a deactivated bengkel that slipped through (enabled again by SQL) signs
	# in to nothing and loses its session; another bengkel's owner is untouched
	frappe.db.sql("update `tabUser` set enabled = 1 where name = %s", PEMILIK_BARU)
	otp_asli, gerbang_asli, req_asli = akun._otp_lolos, akun._gerbang_sandi, getattr(frappe.local, "request", None)
	akun._otp_lolos = lambda user: True  # only the deactivation may refuse here
	akun._gerbang_sandi = lambda user: None
	try:
		assert akun.bengkel_nonaktif(PEMILIK_BARU) and not akun.bengkel_nonaktif(PEMILIK_DUA)
		frappe.local.request = frappe._dict(path="/api/method/login", method="POST")  # `_sandi_lolos`: POST only
		assert akun._ditolak(
			lambda: akun.cek_login(frappe._dict(user=PEMILIK_BARU)), frappe.AuthenticationError, None, login=True
		), "a deactivated bengkel's owner signed in"
		akun.cek_login(frappe._dict(user=PEMILIK_DUA))
		frappe.local.request = frappe._dict(path="/app")
		frappe.set_user(PEMILIK_BARU)
		assert akun._ditolak(akun.tolak_sesi, frappe.AuthenticationError, akun.TOLAK), "its session went on"
		frappe.set_user(PEMILIK_DUA)
		akun.tolak_sesi()
	finally:
		akun._otp_lolos, akun._gerbang_sandi, frappe.local.request = otp_asli, gerbang_asli, req_asli
		frappe.set_user("Administrator")
		frappe.db.sql("update `tabUser` set enabled = 0 where name = %s", PEMILIK_BARU)
	assert frappe.db.count("Log Replikasi", {"ref_doctype": "Plant Floor", "nama": BENGKEL_UJI}) > log_awal, (
		"the deactivation was not logged for replication"
	)
	for u in semua:
		assert not frappe.db.get_value("User", u, "enabled"), f"{u} still enabled"
		assert not frappe.db.count("Sessions", {"user": u}), f"{u} kept its session"
	assert frappe.db.get_value("User", OPERATOR_UJI, "enabled") == smd_awal, "another company's operator changed"
	assert frappe.db.get_value("User", PEMILIK_DUA, "enabled"), "another bengkel's owner was disabled"
	assert next(x for x in daftar()["bengkel"] if x["company"] == BENGKEL_UJI)["nonaktif"] == 1
	for fn, apa in (
		(lambda: reset_pemilik(PEMILIK_BARU), "reset_pemilik"),
		(lambda: perangkat.tambah(BENGKEL_UJI, "BPT"), "perangkat.tambah"),
		(lambda: buat_pemilik(BENGKEL_UJI, "pemilik.baru@uji.invalid", "Baru"), "buat_pemilik"),
	):
		assert _ditolak(fn), f"{apa} ran on a deactivated bengkel"
	assert not frappe.db.get_value("User", pc_uji, "enabled"), "a refused call re-enabled the PC"
	frappe.set_user(PEMILIK_BARU)
	assert _ditolak(lambda: akun_pemilik.simpan_user(OPERATOR_BARU, "Operator Uji", BENGKEL_UJI, 1)), (
		"the owner switched its operator back on"
	)
	frappe.set_user("Administrator")
	assert not frappe.db.get_value("User", OPERATOR_BARU, "enabled")
	berkas = frappe.get_site_path("logs", "bpt.akun.log")
	with open(berkas) as f:
		f.seek(mulai if os.path.getsize(berkas) >= mulai else 0)
		baris = f.read()
	assert '"yang":"pemilik:simpan_user","alasan":"nonaktif"' in baris, "no audit line for the owner's refusal"

	aktifkan(BENGKEL_UJI, 1)
	assert frappe.db.get_value("Plant Floor", BENGKEL_UJI, "bpt_nonaktif") == 0
	assert frappe.db.get_value("User", PEMILIK_BARU, "enabled"), "the owner stayed disabled"
	assert frappe.db.get_value("User", pc_uji, "enabled"), "the PC BPT's account stayed disabled"
	assert frappe.db.get_value("User", pc_dua, "enabled"), "the second PC's account stayed disabled"
	assert not frappe.db.get_value("User", OPERATOR_BARU, "enabled"), "reactivation switched an operator on"
	for u in semua:
		assert not frappe.db.get_value("User", u, FIELD_NONAKTIF), f"{u} kept its mark"
	# RISK 3: what was disabled on purpose stays off, and the leaked key with it (a disabled account's token fails)
	assert not frappe.db.get_value("User", PEMILIK_LAMA, "enabled"), "reactivation brought back a departed owner"
	assert not frappe.db.get_value("User", pc_mati, "enabled"), "reactivation brought back a disabled PC"
	assert frappe.db.get_value("User", pc_mati, "api_key") == kunci_mati, "reactivation changed the leaked key"
	assert not frappe.db.get_value("User", pc_cabut, "enabled"), "reactivation turned a revoked PC back on"
	assert _ditolak(lambda: aktifkan("PT Tidak Ada", 0))
	_salah(lambda: aktifkan(BENGKEL_UJI, 2), "aktif")


def _baca_sejak(nama: str, mulai: int) -> str:
	"""A site log from byte `mulai` on (from the start when it rotated meanwhile); "" when it does not exist."""
	import os

	berkas = frappe.get_site_path("logs", nama)
	if not os.path.exists(berkas):
		return ""
	with open(berkas) as f:
		f.seek(mulai if os.path.getsize(berkas) >= mulai else 0)
		return f.read()


def _cek_rahasia(rahasia: list, mulai: int, sejak, mulai_pc: int):
	"""No returned password, activation code or PC secret in bpt.akun.log, bpt.perangkat.log (tambah, aktivasi and
	cabut write there) or an Error Log row made during the check."""
	assert len(rahasia) >= 8, rahasia and len(rahasia)
	teks = _baca_sejak("bpt.akun.log", mulai)
	assert '"aksi":"bengkel:buat_pemilik"' in teks and '"aksi":"bengkel:reset_pemilik"' in teks, "no audit lines"
	teks_pc = _baca_sejak("bpt.perangkat.log", mulai_pc)
	assert '"hasil":"tambah"' in teks_pc and '"hasil":"ok"' in teks_pc, "no PC audit lines in bpt.perangkat.log"
	galat = str(frappe.get_all("Error Log", filters={"creation": (">=", sejak)}, fields=["*"]))
	for s in rahasia:
		assert s not in teks, "a secret in bpt.akun.log"
		assert s not in teks_pc, "a secret in bpt.perangkat.log"
		assert s not in galat, "a secret in an Error Log row"


BENGKEL_TIGA = "PT Uji Bengkel Tiga"  # _check_paralel's own bengkels, never committed
BENGKEL_EMPAT = "PT Uji Bengkel Empat"
PARALEL_EMAIL = "cek-paralel-email@uji.invalid"  # an account another connection committed
PARALEL_PEMILIK = "cek-paralel-pemilik@uji.invalid"  # the first tab's owner, committed by another connection
PARALEL_KEDUA = "cek-paralel-kedua@uji.invalid"  # the second tab's owner, must be refused
PARALEL_PC = "spbe-ujt-pl-00001@pc-spbe.invalid"  # a SPBE PC's account, as `aktivasi` names it
PARALEL_OPERATOR = "cek-paralel-operator@uji.invalid"  # an operator the owner's screen committed meanwhile
PARALEL_BARU = "cek-paralel-baru@uji.invalid"  # simpan_user's new operator, must be refused
PARALEL = (PARALEL_EMAIL, PARALEL_PEMILIK, PARALEL_KEDUA, PARALEL_PC, PARALEL_OPERATOR, PARALEL_BARU)
SMD = "PT Sumedang Indah"  # the seed's BPT; db2 marks it deactivated for one replay and puts it back
PARALEL_SITUS = f"{SMD} - SPBE"  # an SPBE site db2 commits for SMD (the two-tabs `tambah_lokasi` replay), deleted after


def _user_lain(db2, email: str, *roles: str, company: str | None = None, plant_floor: str | None = None):
	"""An account the "first tab" made: rows written and committed by another connection (raw SQL: the second
	connection has no ORM of its own; nothing here is replicated). An operator is scoped by its Plant Floor, an owner
	by its Company."""
	db2.sql(
		"insert into `tabUser` (name, email, first_name, full_name, enabled, user_type, creation, modified, owner, "
		"modified_by) values (%s, %s, 'Cek Paralel', 'Cek Paralel', 1, 'System User', now(), now(), "
		"'Administrator', 'Administrator')",
		(email, email),
	)
	for r in roles:
		db2.sql(akun.SQL_PERAN, (frappe.generate_hash(length=10), email, r))
	for allow, nilai in (("Company", company), ("Plant Floor", plant_floor)):
		if nilai:
			db2.sql(
				"insert into `tabUser Permission` (name, user, allow, for_value, apply_to_all_doctypes, creation, "
				"modified) values (%s, %s, %s, %s, 1, now(), now())",
				(frappe.generate_hash(length=10), email, allow, nilai),
			)
	db2.commit()


def _check_paralel():
	"""Review Focus 3 across connections: `bench --site bpt.localhost execute bpt.bengkel._check_paralel`. The
	first tab is a second connection that commits an owner (or an e-mail, or a PC's account) while this one's
	REPEATABLE READ snapshot is already open, as a second tab that waited on the Company or Plant Floor lock would be.
	Its plain reads can't see that commit, so `buat_pemilik` and `aktifkan` must judge by locking reads: the second
	tab is refused with the "exists" text, never a second owner or a duplicate-key GAGAL. Commits through the second
	connection only (throwaway users, deleted in `finally`), so it runs only on a standalone (tunggal) site with an
	empty Log Replikasi, like the other committing checks; this connection is rolled back."""
	from bpt.replikasi import konfig_uji, log

	assert (frappe.conf.get("bpt_mode") or "tunggal") == "tunggal" and not frappe.db.count("Log Replikasi"), (
		"Log Replikasi has rows or the site is not tunggal: look before running the check"
	)
	for u in PARALEL:
		assert not frappe.db.exists("User", u), f"{u} left by an earlier run: delete it first"
	utils.relax_snapshot_isolation()
	frappe.cache.delete_keys("bpt_akun_tolak:")
	tunggu = frappe.db.sql("select @@session.innodb_lock_wait_timeout")[0][0]
	frappe.db.sql("set session innodb_lock_wait_timeout = 10")  # a lock bug fails in seconds, not 50
	lama_user = frappe.session.user
	commit_asli = frappe.db.commit

	def tanpa_commit(*a, **k):
		raise AssertionError("a commit inside bengkel._check_paralel")

	db2 = None
	frappe.db.commit = tanpa_commit
	try:
		db2 = log._koneksi_kedua()
		db2.sql("set session innodb_snapshot_isolation = OFF")
		db2.sql("set session innodb_lock_wait_timeout = 10")
		with konfig_uji(bpt_mode="sumber"):
			frappe.set_user("Administrator")
			# this transaction's read view opened at its first plain read (the asserts above); the first tab
			# commits after that and before this tab's own writes
			_user_lain(db2, PARALEL_EMAIL)
			_user_lain(db2, PARALEL_PEMILIK, peran.PEMILIK, company=BENGKEL_TIGA)
			_user_lain(db2, PARALEL_PC, perangkat.PERAN_SPBE)
			db2.sql("update `tabUser` set bpt_mesin_bpt = %s where name = %s", (BENGKEL_TIGA, PARALEL_PC))
			_user_lain(db2, PARALEL_OPERATOR, peran.OPERATOR, company=BENGKEL_TIGA, plant_floor=BENGKEL_TIGA)
			for u in (PARALEL_EMAIL, PARALEL_PEMILIK, PARALEL_PC, PARALEL_OPERATOR):
				assert not frappe.db.exists("User", u), f"the snapshot saw {u}: the test proves nothing"

			# leak hunt RISK 2, first (before this tab locks any Plant Floor row): aktifkan(0) committed by another
			# tab, then the owner's screen switches an operator on with a snapshot from before that commit; the
			# locking read after the Company lock refuses it
			from bpt.replikasi import akun_pemilik

			db2.sql("update `tabPlant Floor` set bpt_nonaktif = 1 where name = %s", SMD)
			db2.commit()
			assert not frappe.db.get_value("Plant Floor", SMD, "bpt_nonaktif"), "the snapshot saw the deactivation"
			frappe.set_user(PEMILIK_UJI)
			assert _ditolak(lambda: akun_pemilik.simpan_user(PARALEL_BARU, "Tab Dua", SMD, 1)), (
				"simpan_user switched an operator on in a bengkel deactivated meanwhile"
			)
			frappe.set_user("Administrator")
			assert not frappe.db.sql("select name from `tabUser` where name = %s for update", PARALEL_BARU)
			# SMD's row is locked by that read until this tab rolls back: db2 puts the flag back in `finally`
			buat_bengkel(BENGKEL_TIGA, "UJT", "UJT", 3, -6.9, 107.6, "Pro")
			assert not _pengguna_peran(BENGKEL_TIGA, peran.PEMILIK), "the snapshot saw the first tab's owner"

			# two tabs add the same kind of site to one PT (2026-12-17): the first tab's SPBE is committed (a bare Plant
			# Floor row, as `_user_lain` does for accounts) after this tab's snapshot; this tab's `tambah_lokasi` takes the
			# Company lock, its locking read of the PT's sites finds that SPBE and refuses: one winner, never two SPBEs.
			# Last db2 write to Plant Floor: the scan below locks the table's rows until this tab rolls back
			assert not frappe.db.exists("Plant Floor", {"company": SMD, "bpt_jenis": "SPBE"})
			db2.sql(
				"insert into `tabPlant Floor` (name, company, bpt_jenis, bpt_kode, bpt_mor, creation, modified, owner,"
				" modified_by) values (%s, %s, 'SPBE', 'PRLS', 'MOR 3', now(), now(), 'Administrator', 'Administrator')",
				(PARALEL_SITUS, SMD),
			)
			db2.commit()
			assert not frappe.db.exists("Plant Floor", PARALEL_SITUS), "the snapshot saw the first tab's SPBE"
			_salah(lambda: tambah_lokasi(SMD, "SPBE", "PRLT"), "jenis", "PT ini sudah punya SPBE.")
			assert frappe.db.sql(
				"select count(*) from `tabPlant Floor` where company = %s and bpt_jenis = 'SPBE' for update", SMD
			)[0][0] == 1, "two SPBE sites in one PT"
			assert not frappe.db.exists("Plant Floor", {"bpt_kode": "PRLT"}) and not frappe.db.exists("SPBE", "PRLT")

			# two tabs, two e-mails: the second owner is refused
			_salah(
				lambda: buat_pemilik(BENGKEL_TIGA, PARALEL_KEDUA, "Tab Dua"), "email", TEKS_PEMILIK_PT.format(email=PARALEL_PEMILIK)
			)
			assert not frappe.db.exists("User", PARALEL_KEDUA), "a second owner"

			# the same e-mail in two tabs: the second gets the "exists" text, not a duplicate-key GAGAL (on a bengkel
			# with no owner: the owner check comes first)
			buat_bengkel(BENGKEL_EMPAT, "UJE", "UJE", 3, -6.9, 107.6, "Pro")
			_salah(lambda: buat_pemilik(BENGKEL_EMPAT, PARALEL_EMAIL, "Tab Dua"), "email", TEKS_EMAIL_ADA_PEMILIK)

			# (no "Tambah PC twice" race any more: a PC has no name to collide, its row name is a series)

			# leak hunt RISK 2: "Nonaktifkan" while another tab committed an owner, an operator and a PC account (after
			# this tab's snapshot): aktifkan's locking reads find them, so none stays enabled in a deactivated bengkel
			aktifkan(BENGKEL_TIGA, 0)
			for u in (PARALEL_PEMILIK, PARALEL_OPERATOR, PARALEL_PC):
				aktif = frappe.db.sql("select enabled from `tabUser` where name = %s for update", u)
				assert aktif and aktif[0][0] == 0, f"{u}, committed meanwhile, stayed enabled: {aktif}"
	finally:
		frappe.db.commit = commit_asli
		frappe.set_user(lama_user)
		frappe.db.rollback()  # first: this connection's locks on the users would block db2's deletes
		frappe.local.response.pop(KUNCI_SALAH, None)
		frappe.db.sql("set session innodb_lock_wait_timeout = %s", tunggu)
		if db2:
			db2.sql("update `tabPlant Floor` set bpt_nonaktif = 0 where name = %s", SMD)
			db2.sql("delete from `tabPlant Floor` where name = %s", PARALEL_SITUS)
			for u in PARALEL:
				db2.sql("delete from `tabHas Role` where parent = %s and parenttype = 'User'", u)
				db2.sql("delete from `tabUser Permission` where user = %s", u)
				db2.sql("delete from `tabUser` where name = %s", u)
			db2.commit()
			sisa = db2.sql("select name from `tabUser` where name in %s", [PARALEL])
			db2.close()
			assert not sisa, f"left behind: {sisa}"
	for c in (BENGKEL_TIGA, BENGKEL_EMPAT):
		assert not frappe.db.exists("Company", c), f"{c} survived the rollback"
	print("bengkel._check_paralel: ok")


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.bengkel._check`. Fakes the cloud (`konfig_uji`), runs
	as Administrator and the seed's users, and rolls everything back (the audit lines in bpt.akun.log stay; they
	hold no secret). Needs `seed_demo` (SMD and its owner and operator)."""
	import os
	import secrets
	import shutil
	import tempfile

	from frappe.utils import now_datetime

	from bpt.replikasi import akun_pemilik, konfig_uji

	perangkat._boleh_cek(frappe.local.site, frappe.conf)  # it clears the aktivasi failure counters (2.4a review)
	assert frappe.db.exists("Plant Floor", {"bpt_kode": "SMD"}), "no SMD BPT: run bpt.setup.seed_demo first"
	for u in (PEMILIK_UJI, OPERATOR_UJI, PERTAMINA_UJI):
		assert frappe.db.exists("User", u), f"no {u}: run bpt.setup.seed_demo first"
	assert frappe.db.has_column("Plant Floor", "bpt_nonaktif"), "run bench migrate first: Plant Floor.bpt_nonaktif"
	assert frappe.allowed_http_methods_for_whitelisted_func[daftar] == ["GET"]
	pos = (buat_bengkel, buat_spbe, tambah_lokasi, buat_pemilik, reset_pemilik, ubah_paket, aktifkan, daftar_spbe, atur_daftar_tablet)
	for fn in pos:
		assert fn in frappe.whitelisted, f"{fn.__name__} is not whitelisted"
		assert frappe.allowed_http_methods_for_whitelisted_func[fn] == ["POST"], fn.__name__
	buka = {
		n for n, f in vars(sys.modules[__name__]).items() if callable(f) and f in frappe.whitelisted
		and getattr(f, "__module__", None) == __name__
	}
	assert buka == {
		"daftar", "buat_bengkel", "buat_spbe", "tambah_lokasi", "buat_pemilik", "reset_pemilik", "ubah_paket", "aktifkan",
		"daftar_spbe", "atur_daftar_tablet",
	}, (
		f"whitelisted in bengkel: {sorted(buka)} (the key-only machine helpers are gone, Task 2.2c)"
	)

	utils.relax_snapshot_isolation()
	frappe.cache.delete_keys("bpt_akun_tolak:")
	berkas = frappe.get_site_path("logs", "bpt.akun.log")
	mulai = os.path.getsize(berkas) if os.path.exists(berkas) else 0
	berkas_pc = frappe.get_site_path("logs", "bpt.perangkat.log")
	mulai_pc = os.path.getsize(berkas_pc) if os.path.exists(berkas_pc) else 0
	sejak = now_datetime()
	rahasia: list[str] = []
	awal = _hitung_tabel()
	lama_user = frappe.session.user
	commit_asli = frappe.db.commit

	def tanpa_commit(*a, **k):
		raise AssertionError("a commit inside bengkel._check")

	frappe.db.commit = tanpa_commit
	folder = tempfile.mkdtemp()  # a throwaway device CA: `_pc_aktif` activates PCs in process
	try:
		with konfig_uji(
			bpt_mode="sumber", bpt_ca_perangkat=perangkat._ca_uji(folder), bpt_perangkat_gerbang=secrets.token_hex(24)
		):
			_cek_jaga()
			_cek_buat()
			_cek_lipat()
			_cek_salah()
			_cek_gagal_tengah()
			_cek_gagal_lain()
			_cek_pemilik(rahasia)
			_cek_dua_kali()
			_cek_reset(rahasia)
			_cek_pc(rahasia)
			_cek_daftar_spbe()
			_cek_daftar_tablet()
			_cek_ubah_paket()
			_cek_spbe_baru(rahasia)
			_cek_dua_lokasi(rahasia)
			_cek_nonaktif_pintu(mulai, rahasia)
			_cek_rahasia(rahasia, mulai, sejak, mulai_pc)
	finally:
		frappe.db.commit = commit_asli
		frappe.set_user(lama_user)
		frappe.db.rollback()
		shutil.rmtree(folder, ignore_errors=True)
		frappe.local.response.pop(KUNCI_SALAH, None)
		for jenis in akun_pemilik.BATAS:  # the owner's per-hour limits live in Redis, not in the rollback
			frappe.cache.delete(akun_pemilik._kunci_batas(jenis, PEMILIK_BARU))
	assert _hitung_tabel() == awal, f"rows left behind: {_hitung_tabel()} vs {awal}"
	assert not frappe.db.exists("User", PEMILIK_BARU), "the test owner survived the rollback"
	print("bengkel._check: ok")
