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
new temporary password), `ubah_paket` and `aktifkan` (`Plant Floor.bpt_nonaktif`; deactivation disables owners,
operators and the PCs' accounts and ends their sessions, reactivation brings back only the owners and PCs
deactivation switched off). A PC (a machine or a SPBE gate) is added with `perangkat.tambah` (a one-time code, not
a key; Phase 2), and `daftar` lists each bengkel's PCs. A deactivated bengkel refuses every method but `aktifkan`,
`ubah_paket` and `daftar`. A temporary password (typed in `pwd_sementara` or random) is in that one response only:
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
TEKS_EMAIL_ADA = "Email ini sudah dipakai akun lain."
PERAN_PEMILIK = frozenset({peran.PEMILIK, peran.MAX})  # an owner's own roles, all of them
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
		_salah_di("singkatan", "Singkatan 2 sampai 5 huruf besar atau angka.")
	if frappe.db.exists("Company", {"abbr": nilai}):
		_salah_di("singkatan", "Singkatan ini sudah dipakai perusahaan lain.")
	return nilai


def _cek_kode(nilai, data: dict) -> str:
	if not isinstance(nilai, str) or not RE_KODE.match(nilai):
		_salah_di("kode", "Kode BPT 2 sampai 5 huruf besar atau angka.")
	if frappe.db.exists("Plant Floor", {"bpt_kode": nilai}):
		_salah_di("kode", "Kode BPT ini sudah dipakai.")
	# `pasang_situs` names the stations "<kode>-NN <name>": a leftover station of that code would clash with the new
	# bengkel's (the code is [A-Z0-9], no LIKE wildcard)
	if frappe.db.sql("select name from `tabWorkstation` where name like %s limit 1", (f"{nilai}-%",)):
		_salah_di("kode", "Kode BPT ini sudah dipakai stasiun lain.")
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


def _pemilik(company: str) -> list[dict]:
	from frappe.twofactor import get_default

	keluar = []
	for u in _pengguna_peran(company, peran.PEMILIK):
		row = frappe.db.get_value("User", u, ["full_name", "enabled", akun.FIELD_SANDI], as_dict=True)
		keluar.append(
			{
				"email": u,
				"nama": row.full_name or "",
				"aktif": int(bool(row.enabled)),
				"terdaftar_otp": bool(get_default(f"{u}_otplogin")),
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
)  # never `kode_hash` or `sidik`: the list is for the screen, not for the wire's secrets


def _pc(plant_floor: str) -> list[dict]:
	"""The BPT's site PCs (`Perangkat Lokasi`), newest first. The activation code's hash and the certificate
	fingerprint are not among the columns."""
	return frappe.get_all(
		perangkat.DOCTYPE, filters={"plant_floor": plant_floor}, fields=list(PC_KOLOM), order_by="creation desc"
	)


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""Every bengkel (a Plant Floor with a BPT code and its Company) with its owners, operator count and PCs (`pc`);
	the registered PTs that are not a bengkel yet (the form's pick); whether PCs can be activated here: the device
	host's gate secret set and the device CA usable (the config values themselves are never sent); the SPBEs (Tambah
	PC's pick for a PC SPBE) and the SPBE PCs (`pc_spbe`, which belong to a SPBE, not a bengkel)."""
	_jaga("bengkel:daftar")
	bengkel = []
	for pf in frappe.get_all(
		"Plant Floor",
		filters=peran.BPT,  # an SPBE is no bengkel
		fields=[
			"name", "company", "bpt_kode", "bpt_mor", "bpt_kota", "bpt_wilayah", "bpt_lintang", "bpt_bujur",
			"bpt_nonaktif",
		],
		order_by="name asc",
	):
		c = frappe.db.get_value("Company", pf.company, ["abbr", "bpt_paket"], as_dict=True) or frappe._dict()
		mor = (pf.bpt_mor or "").removeprefix("MOR ")
		bengkel.append(
			{
				"company": pf.company,
				"singkatan": c.abbr or "",
				"paket": c.bpt_paket or "Max",  # blank counts as Max (CLAUDE.md, Packages)
				"plant_floor": pf.name,
				"kode": pf.bpt_kode,
				"mor": int(mor) if mor.isdigit() else None,
				"kota": pf.bpt_kota or "",
				"wilayah": pf.bpt_wilayah or "",
				"lintang": pf.bpt_lintang,
				"bujur": pf.bpt_bujur,
				"nonaktif": int(bool(pf.bpt_nonaktif)),
				"pemilik": _pemilik(pf.company),
				"operator": len(_pengguna_peran(pf.company, peran.OPERATOR)),
				"pc": _pc(pf.name),
			}
		)
	ada = _nama_bengkel()
	terdaftar = [
		{"nama": t["nama"], "mor": t["mor"], "kota": t.get("kota") or "", "lat": t.get("lat"), "lon": t.get("lon")}
		for t in alokasi.terdaftar()
		if lipat_nama(t["nama"]) not in ada
	]
	# activation needs only the gate secret and the CA (Phase 4 Task 2)
	pc_aktif = bool(konfig("bpt_perangkat_gerbang")) and perangkat.ca_siap()
	spbe = frappe.get_all("SPBE", fields=["name as nama", "nama_spbe", "mor"], order_by="name asc")
	pc_spbe = frappe.get_all(
		perangkat.DOCTYPE,
		filters={"jenis": "SPBE"},
		fields=[*PC_KOLOM, "spbe"],
		order_by="creation desc",
	)
	return {
		"bengkel": bengkel,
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
	nama = v["nama_pt"]
	frappe.db.savepoint("bengkel_buat")
	try:
		pf = setup.pasang_situs(
			{
				"pf": nama, "kode": v["kode"], "company": nama, "abbr": v["singkatan"], "kota": v["kota"],
				"wilayah": v["wilayah"], "mor": v["mor"], "lintang": v["lintang"], "bujur": v["bujur"],
			},
			contoh=False,
		)
		ada = frappe.db.count("Workstation", {"plant_floor": pf})
		if ada != len(setup._tata(v["kode"])["stasiun"]):  # never a bengkel with fewer stations: all rolls back
			raise RuntimeError(f"pasang_situs made {ada} Workstations")
		if frappe.db.get_value("Company", nama, "bpt_paket") != v["paket"]:
			# through the document, so `peran.ubah` re-scopes the company's users and Paket Max follows
			c = frappe.get_doc("Company", nama)
			c.bpt_paket = v["paket"]
			c.save(ignore_permissions=True)
	except Exception as e:
		jenis = type(e).__name__
		try:
			frappe.db.rollback(save_point="bengkel_buat")
		except Exception:
			# a deadlock rolls the whole transaction back and takes the savepoint with it (MariaDB 1305 "SAVEPOINT
			# does not exist"): roll back all of it, still one readable answer, never a raw 500
			frappe.db.rollback()
		frappe.clear_messages()  # an ERPNext message must not reach the screen as a dialog
		akun.audit("galat", aksi, jenis=jenis)
		frappe.throw(GAGAL, frappe.ValidationError)
	akun.audit(aksi, pf, company=nama, kode=v["kode"], paket=v["paket"], dari_daftar=v["dari_daftar"])
	return {"plant_floor": pf, "company": nama}


# ---------- owner, machines, package, deactivate ----------


def _nonaktif(company: str) -> bool:
	return bool(frappe.db.exists("Plant Floor", {"company": company, "bpt_nonaktif": 1}))


def _lantai(plant_floor, aksi: str, target: str = "") -> frappe._dict:
	"""A bengkel's Plant Floor (a BPT, not an SPBE site: it has a BPT code and a company) that is not deactivated;
	anything else is the one refusal (only System Managers reach it, so no oracle worth hiding beyond that)."""
	pf = isinstance(plant_floor, str) and frappe.db.get_value(
		"Plant Floor", plant_floor, ["name", "company", "bpt_kode", "bpt_jenis"], as_dict=True
	)
	if not pf or not pf.bpt_kode or not pf.company or pf.bpt_jenis != "BPT":
		akun._tidak(aksi, target or plant_floor, "bpt")
	if _nonaktif(pf.company):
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
SQL_NONAKTIF = "select name from `tabPlant Floor` where company = %s and bpt_nonaktif = 1 for update"


def _pemilik_aktif(company: str) -> list[str]:
	"""The company's enabled owners (own Has Role rows), by a locking read."""
	return sorted({r[0] for r in frappe.db.sql(SQL_PEMILIK_AKTIF, (peran.PEMILIK, company))})


def _user_ada(email: str) -> bool:
	"""Whether the account exists, by a locking read."""
	return bool(frappe.db.get_value("User", email, "name", for_update=True))


@frappe.whitelist(methods=["POST"])
@akun._tertutup("bengkel:buat_pemilik")
def buat_pemilik(plant_floor, email, nama, pwd_sementara=None) -> str:
	"""The bengkel's owner: a System User with exactly Pemilik BPT (Paket Max follows the package through
	`peran.atur`), no welcome mail (its reset key would skip the OTP), scoped to the company, and a temporary
	password returned once: random, or the one our team typed (`pwd_sementara`). One owner per bengkel (spec,
	call 9): a company with an enabled owner is refused; a lost phone or a new person goes through
	`reset_pemilik`. The Company row is locked first, so a double click or a second tab waits there; after the
	lock the owner, e-mail and deactivation checks are locking reads, which see the first tab's commit (a plain
	select would read the snapshot taken before the wait: two owners, or a duplicate-key GAGAL; Review Focus 3).
	Every check comes before the first write."""
	aksi = "bengkel:buat_pemilik"
	_jaga(aksi, email if isinstance(email, str) else "")
	pf = _lantai(plant_floor, aksi)
	email = _di("email", lambda x: akun._email(x, aksi), email)
	nama = _di("nama", akun._nama, nama)
	pwd = _sandi(email, pwd_sementara)
	frappe.db.get_value("Company", pf.company, "name", for_update=True)
	if frappe.db.sql(SQL_NONAKTIF, pf.company):  # deactivated while this tab waited
		akun._tidak(aksi, pf.name, "nonaktif")
	if _pemilik_aktif(pf.company):
		_salah_di("email", TEKS_ADA_PEMILIK)
	if _user_ada(email):
		_salah_di("email", TEKS_EMAIL_ADA)
	doc = frappe.new_doc("User")
	doc.update({"email": email, "first_name": nama, "user_type": "System User", "send_welcome_email": 0})
	doc.set("roles", [{"role": peran.PEMILIK}])
	doc.flags.no_welcome_mail = True
	doc.flags.ignore_permissions = True  # the caller is a System Manager, the input was checked above
	doc.insert()
	peran.atur(doc.name, pf.company)
	if not akun.peran_user(doc.name) <= PERAN_PEMILIK:  # nothing above may add a role; fail loudly
		frappe.throw(akun.TIDAK, frappe.PermissionError)
	pw = akun.beri_sandi_sementara(doc.name, pwd)
	akun.audit(aksi, doc.name, company=pf.company, plant_floor=pf.name, diketik=pwd is not None)
	return pw


@frappe.whitelist(methods=["POST"])
@akun._tertutup("bengkel:reset_pemilik")
def reset_pemilik(email, pwd_sementara=None) -> str:
	"""A lost phone or a new person: `akun.reset_otp` for a bengkel's owner (its OTP enrolment, sessions and
	sign-ins in progress forgotten), with the temporary password random or typed. The target is judged from its own
	rows: Has Role within {Pemilik BPT, Paket Max} and holding Pemilik BPT, exactly one Company permission, a
	company with a BPT that is not deactivated (a disabled owner of a deactivated bengkel stays shut, Review
	Focus 5). Administrator, System Managers, operators, machines and Pertamina accounts are the one refusal."""
	aksi = "bengkel:reset_pemilik"
	_jaga(aksi, email if isinstance(email, str) else "")
	email = akun._email(email, aksi)
	nama = frappe.db.get_value("User", email, "name")
	roles = akun.peran_user(nama) if nama else set()
	company = (
		frappe.get_all(
			"User Permission", filters={"user": nama, "allow": "Company"}, pluck="for_value", distinct=True
		)
		if nama
		else []
	)
	if (
		not nama
		or nama in akun.BEBAS
		or peran.PEMILIK not in roles
		or not roles <= PERAN_PEMILIK
		or len(company) != 1
	):
		akun._tidak(aksi, email, "target")
	if not peran.bpt_dari(company[0]):
		akun._tidak(aksi, email, "bpt")
	if _nonaktif(company[0]):
		akun._tidak(aksi, email, "nonaktif")
	pwd = _sandi(nama, pwd_sementara)
	akun._kunci_user(nama)
	akun.lupakan_otp(nama)
	pw = akun.beri_sandi_sementara(nama, pwd)
	akun.audit(aksi, nama, company=company[0], diketik=pwd is not None, sandi_sementara_baru=True)
	return pw


def _company_bengkel(company, aksi: str) -> list[str]:
	"""The company's BPTs; a company without one (or not a string) is the one refusal."""
	pfs = peran.bpt_dari(company) if isinstance(company, str) else []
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


FIELD_NONAKTIF = "bpt_nonaktif_bengkel"  # User: switched off by aktifkan(0), so aktifkan(1) brings it back

# `aktifkan`'s targets, read with locking reads after the Company lock (leak hunt RISK 2): an owner `buat_pemilik`
# or an operator `akun_pemilik.simpan_user` committed while this request waited on the lock is not in its
# REPEATABLE READ snapshot, so a plain select would leave that account enabled in a deactivated bengkel
SQL_AKUN_COMPANY = (
	"select distinct up.user from `tabUser Permission` up"
	" join `tabHas Role` hr on hr.parent = up.user and hr.parenttype = 'User' and hr.role in %s"
	" where up.allow = 'Company' and up.for_value = %s for update"
)
SQL_PC_BPT = "select name from `tabUser` where bpt_mesin_bpt in %s for update"
SQL_PERAN_KUNCI = "select role from `tabHas Role` where parent = %s and parenttype = 'User' for update"


def _peran_kunci(user: str) -> set[str]:
	"""`akun.peran_user` by a locking read (the latest committed rows, not the snapshot)."""
	return {r[0] for r in frappe.db.sql(SQL_PERAN_KUNCI, user)}


def _akun_bengkel(company: str, pfs: list[str], operator: bool) -> list[str]:
	"""The bengkel's accounts `aktifkan` switches: its owners, its machines and (`operator`) its operators, all by
	locking reads. Administrator and anyone holding System Manager are never among them (a team member scoped to a
	company for a test must not lock itself out)."""
	peran_ = peran.TERCAKUP if operator else peran.PEMILIK_SEMUA
	daftar_ = sorted(r[0] for r in frappe.db.sql(SQL_AKUN_COMPANY, (peran_, company)))
	# only a PC BPT's account has a `bpt_mesin_bpt`; a SPBE PC's is empty (`perangkat.siapkan_spbe`), so it follows
	# no bengkel (`perangkat.jaga` skips the check without a Plant Floor): only Cabut stops it
	pc = set(akun.PERAN_PC)
	daftar_ += sorted(u for (u,) in frappe.db.sql(SQL_PC_BPT, [tuple(pfs)]) if pc & _peran_kunci(u))
	return [u for u in dict.fromkeys(daftar_) if u not in akun.BEBAS and akun.SYSMAN not in _peran_kunci(u)]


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
def aktifkan(company, aktif) -> None:
	"""Deactivate (`aktif` 0) or reactivate (1) a bengkel (spec, answer B). Sets `Plant Floor.bpt_nonaktif` on
	each of its BPTs through the document (the change log records it, the copy shows the marker), then: on 0 the
	enabled owners, operators and machines are disabled, marked `User.bpt_nonaktif_bengkel`, and every session of
	theirs ends (a disabled PC fails token auth; `perangkat.lapor`, `akun_pemilik.simpan_user` and the sign-in
	refuse the BPT besides); on 1 only the marked owners and machines come back (one disabled on purpose before
	stays off: a departed owner, a machine whose key leaked), marked operators stay off for the owner to decide,
	and every mark is cleared. Records, the Plant Floor and its Workstations stay.
	Atomic: the Company row is locked first and the targets read with locking reads (a second tab's new owner or
	operator is seen, RISK 2), the saves never commit (RISK 1), so any failure leaves nothing half done."""
	aksi = "bengkel:aktifkan"
	_jaga(aksi, company if isinstance(company, str) else "")
	pfs = _company_bengkel(company, aksi)
	if isinstance(aktif, bool) or aktif not in (0, 1, "0", "1"):
		_salah_di("aktif", "Status aktif tidak valid.")
	aktif = int(aktif)
	frappe.db.get_value("Company", company, "name", for_update=True)  # buat_pemilik's and simpan_user's lock
	sasaran = _akun_bengkel(company, pfs, operator=True)
	berubah = 0
	with _TanpaLogout():
		if not aktif and sasaran:
			akun._akhiri_sesi(sasaran)  # before the saves too: nothing left for Frappe to clear
		for nama in pfs:
			doc = frappe.get_doc("Plant Floor", nama, for_update=True)
			if int(doc.bpt_nonaktif or 0) != 1 - aktif:
				doc.bpt_nonaktif = 1 - aktif
				doc.flags.ignore_permissions = True  # permlevel 1: written by this method only
				doc.save()
		if not aktif:
			# a code made before Nonaktifkan dies with it (leak-hunter 2.4a; `aktivasi` refuses it too). Perangkat
			# Lokasi is not replicated (skema) and runs no controller here: a direct write needs no change log
			frappe.db.set_value(
				perangkat.DOCTYPE,
				{"plant_floor": ("in", pfs), "status": perangkat.STATUS[0]},
				{"kode_hash": "", "kode_berlaku_sampai": None},
			)
		for u in sasaran:
			d = frappe.get_doc("User", u, for_update=True)
			if not aktif and d.enabled:
				d.enabled = 0
				d.set(FIELD_NONAKTIF, 1)
			elif aktif and d.get(FIELD_NONAKTIF):
				roles = _peran_kunci(u)
				# owners (BPT or SPBE) and PCs come back, never operators of either kind
				if roles & set(peran.PEMILIK_SEMUA) or not roles & {peran.OPERATOR, peran.OPERATOR_SPBE}:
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
	akun.audit(aksi, company, company=company, aktif=aktif, akun=len(sasaran), berubah=berubah)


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

	panggil = (
		lambda: daftar(),
		lambda: buat_bengkel("PT Uji Jaga", "UJJ", "UJJ", 3, -6.9, 107.6, "Pro"),
		lambda: buat_pemilik("PT Sumedang Indah", "jaga@uji.invalid", "Jaga"),
		lambda: reset_pemilik(PEMILIK_UJI),
		lambda: perangkat.tambah("PT Sumedang Indah", "BPT"),
		lambda: ubah_paket("PT Sumedang Indah", "Pro"),
		lambda: aktifkan("PT Sumedang Indah", 0),
		lambda: daftar_spbe("CEK-JAGA", "SPBE Jaga", "MOR 3", "", _spbe_lantai()),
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
	assert set(d) == {"bengkel", "terdaftar", "pc_aktif", "spbe", "pc_spbe", "lokasi_spbe"}, d.keys()
	b = next((x for x in d["bengkel"] if x["company"] == "PT Uji Bengkel"), None)
	assert b, "daftar left the new bengkel out"
	assert set(b) == KUNCI_BARIS, f"daftar's row keys: {sorted(b)}"
	assert b["pemilik"] == [] and b["pc"] == [] and b["operator"] == 0, b
	assert b["singkatan"] == "UJX" and b["paket"] == "Pro" and b["kode"] == "UJX" and b["mor"] == 3, b
	assert b["nonaktif"] == 0 and b["plant_floor"] == "PT Uji Bengkel", b
	smd = next(x for x in d["bengkel"] if x["kode"] == "SMD")
	assert PEMILIK_UJI in {p["email"] for p in smd["pemilik"]}, smd["pemilik"]
	assert smd["operator"] >= 1, smd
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
	"pemilik", "operator", "pc",
}  # a `daftar` row: `pc` replaced the old machine column (Task 2.2c)
KUNCI_PC = {
	"nama", "jenis", "status", "kode_berlaku_sampai", "sertifikat_sampai", "terakhir_lapor", "antrian", "karantina",
	"versi_agen",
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
	_salah(lambda: buat_pemilik(BENGKEL_DUA, PEMILIK_BARU, "Pemilik Dua"), "email", TEKS_EMAIL_ADA)
	_salah(lambda: buat_pemilik(BENGKEL_DUA, OPERATOR_UJI, "Pemilik Dua"), "email", TEKS_EMAIL_ADA)
	pw2 = buat_pemilik(BENGKEL_DUA, PEMILIK_DUA, "Pemilik Dua", pwd_sementara=SANDI_KETIK)
	rahasia.append(pw2)
	assert pw2 == SANDI_KETIK, "the typed password was not the one returned"
	check_password(PEMILIK_DUA, SANDI_KETIK)
	assert akun.peran_user(PEMILIK_DUA) == {peran.PEMILIK, peran.MAX}, akun.peran_user(PEMILIK_DUA)
	assert akun._sandi_terikat(PEMILIK_DUA)


def _cek_dua_kali():
	"""Review Focus 3: a second "Tambah Pemilik" or "Bengkel Baru" is refused cleanly."""
	_salah(lambda: buat_pemilik(BENGKEL_UJI, "pemilik.lain@uji.invalid", "Lain"), "email", TEKS_ADA_PEMILIK)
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
	assert {"nama": spbe, "nama_spbe": f"SPBE Uji {spbe}", "mor": "MOR 3"} in semua["spbe"], semua["spbe"]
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


def _spbe_lantai() -> str:
	"""The seeded sample SPBE's Plant Floor (TPM), for `_cek_daftar_spbe` and `_cek_jaga`."""
	pf = next(s["pf"] for s in setup.SITUS if s["jenis"] == "SPBE")
	assert frappe.db.exists("Plant Floor", pf), f"{pf} is not seeded: run bpt.setup.seed_demo first"
	return pf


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
		doc.flags.bpt_lepas_lokasi = True  # it may hold data (kendaraan_desk's SPBE-UJI-TPM): SPBE.validate refuses that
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
		frappe.local.request = frappe._dict(path="/api/method/login")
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


def _user_lain(db2, email: str, *roles: str, company: str | None = None):
	"""An account the "first tab" made: rows written and committed by another connection (raw SQL: the second
	connection has no ORM of its own; nothing here is replicated)."""
	db2.sql(
		"insert into `tabUser` (name, email, first_name, full_name, enabled, user_type, creation, modified, owner, "
		"modified_by) values (%s, %s, 'Cek Paralel', 'Cek Paralel', 1, 'System User', now(), now(), "
		"'Administrator', 'Administrator')",
		(email, email),
	)
	for r in roles:
		db2.sql(akun.SQL_PERAN, (frappe.generate_hash(length=10), email, r))
	if company:
		db2.sql(
			"insert into `tabUser Permission` (name, user, allow, for_value, apply_to_all_doctypes, creation, "
			"modified) values (%s, %s, 'Company', %s, 1, now(), now())",
			(frappe.generate_hash(length=10), email, company),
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
			_user_lain(db2, PARALEL_OPERATOR, peran.OPERATOR, company=BENGKEL_TIGA)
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

			# two tabs, two e-mails: the second owner is refused
			_salah(lambda: buat_pemilik(BENGKEL_TIGA, PARALEL_KEDUA, "Tab Dua"), "email", TEKS_ADA_PEMILIK)
			assert not frappe.db.exists("User", PARALEL_KEDUA), "a second owner"

			# the same e-mail in two tabs: the second gets the "exists" text, not a duplicate-key GAGAL (on a bengkel
			# with no owner: the owner check comes first)
			buat_bengkel(BENGKEL_EMPAT, "UJE", "UJE", 3, -6.9, 107.6, "Pro")
			_salah(lambda: buat_pemilik(BENGKEL_EMPAT, PARALEL_EMAIL, "Tab Dua"), "email", TEKS_EMAIL_ADA)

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
	for fn in (buat_bengkel, buat_pemilik, reset_pemilik, ubah_paket, aktifkan, daftar_spbe):
		assert fn in frappe.whitelisted, f"{fn.__name__} is not whitelisted"
		assert frappe.allowed_http_methods_for_whitelisted_func[fn] == ["POST"], fn.__name__
	buka = {
		n for n, f in vars(sys.modules[__name__]).items() if callable(f) and f in frappe.whitelisted
		and getattr(f, "__module__", None) == __name__
	}
	assert buka == {
		"daftar", "buat_bengkel", "buat_pemilik", "reset_pemilik", "ubah_paket", "aktifkan", "daftar_spbe"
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
			_cek_ubah_paket()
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
