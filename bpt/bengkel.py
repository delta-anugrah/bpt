"""Bengkel Baru: our team registers a bengkel (a BPT company), and later its owner and its machine, from Desk on
the cloud (design: docs/superpowers/specs/2026-11-06-bengkel-baru-design.md, Abel 2026-11-06).

Why: after deploy our team never goes into the server's terminal again; the terminal is only for `make setup-*`
(Abel 2026-11-06). Before this a bengkel's Company, gudang, Plant Floor and 18 Workstations existed only through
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

Validation errors (`Salah`) carry the field they belong to: the exception's `field`, and the response key
`KUNCI_SALAH` ("bpt_salah") set to that field name before the throw, so `frappe.call({..., silent: true})`'s
error handler reads `r.bpt_salah` (the HTTP 417 body) and the bundle writes the text (`exc_type` "Salah", the
message in `_server_messages`) under that field, with no dialog. Anything else that fails half way rolls the
whole creation back to a savepoint and answers `GAGAL` (the class name only to bpt.akun.log, never
`frappe.log_error`, which would store the request form).
"""

import math
import re

import frappe

from bpt import alokasi, peran, setup, stok, utils
from bpt.replikasi import akun, konfig, mode

KUNCI_SALAH = "bpt_salah"  # response key: the field a validation error belongs to (the bundle reads it)
JUDUL_SALAH = "Data tidak valid"
GAGAL = "Gagal memproses. Coba lagi."  # akun._tertutup's text
TEKS_TERDAFTAR = "PT ini sudah ada di daftar Pertamina, pilih dari daftar."
TEKS_ADA = "PT ini sudah terdaftar sebagai bengkel."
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


def _mesin(plant_floor: str) -> list[dict]:
	from bpt import mesin

	keluar = []
	for u in frappe.get_all(
		"User",
		filters={"bpt_mesin_bpt": plant_floor},
		fields=["name", "full_name", "enabled"],
		order_by="name asc",
	):
		if mesin.PERAN not in akun.peran_user(u.name):
			continue
		pola = u.name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + ":%"
		terakhir = frappe.db.sql(
			"select max(creation) from `tabRetest Tabung` where plant_floor = %s and id_mesin like %s",
			(plant_floor, pola),
		)[0][0]
		keluar.append(
			{
				"email": u.name,
				"nama": u.full_name or "",
				"aktif": int(bool(u.enabled)),
				"terakhir": str(terakhir) if terakhir else None,
			}
		)
	return keluar


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""Every bengkel (a Plant Floor with a BPT code and its Company) with its owners, operator count and machines;
	the registered PTs that are not a bengkel yet (the form's pick); whether machine ingestion is switched on (the
	config values themselves are never sent)."""
	_jaga("bengkel:daftar")
	bengkel = []
	for pf in frappe.get_all(
		"Plant Floor",
		filters={"bpt_kode": ("is", "set")},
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
				"mesin": _mesin(pf.name),
			}
		)
	ada = _nama_bengkel()
	terdaftar = [
		{"nama": t["nama"], "mor": t["mor"], "kota": t.get("kota") or "", "lat": t.get("lat"), "lon": t.get("lon")}
		for t in alokasi.terdaftar()
		if lipat_nama(t["nama"]) not in ada
	]
	mesin_aktif = konfig("bpt_mesin") in (1, "1") and bool(konfig("bpt_mesin_gerbang"))
	return {"bengkel": bengkel, "terdaftar": terdaftar, "mesin_aktif": mesin_aktif}


@frappe.whitelist(methods=["POST"])
def buat_bengkel(
	nama_pt, singkatan, kode, mor, lintang, bujur, paket, kota="", wilayah="", dari_daftar=0
) -> dict:
	"""Register a bengkel: its Company (no accounting, the package), gudang, Plant Floor and the 18 Workstations
	of `setup.STATIONS`, through `setup.pasang_situs` (the seed's code). Every check comes before the first write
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
		if frappe.db.get_value("Company", nama, "bpt_paket") != v["paket"]:
			# through the document, so `peran.ubah` re-scopes the company's users and Paket Max follows
			c = frappe.get_doc("Company", nama)
			c.bpt_paket = v["paket"]
			c.save(ignore_permissions=True)
	except Exception as e:
		jenis = type(e).__name__
		frappe.db.rollback(save_point="bengkel_buat")
		frappe.clear_messages()  # an ERPNext message must not reach the screen as a dialog
		akun.audit("galat", aksi, jenis=jenis)
		frappe.throw(GAGAL, frappe.ValidationError)
	akun.audit(aksi, pf, company=nama, kode=v["kode"], paket=v["paket"], dari_daftar=v["dari_daftar"])
	return {"plant_floor": pf, "company": nama}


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
	hasil = buat_bengkel("PT Uji Bengkel", "UJB", "UJB", 3, -6.9, 107.6, "Pro")
	assert hasil == {"plant_floor": "PT Uji Bengkel", "company": "PT Uji Bengkel"}, hasil
	c = frappe.db.get_value("Company", "PT Uji Bengkel", ["abbr", "bpt_paket"], as_dict=True)
	assert c and c.abbr == "UJB" and c.bpt_paket == "Pro", c
	gd = stok.gudang("PT Uji Bengkel")
	assert frappe.db.exists("Warehouse", gd), f"no gudang {gd}"
	pf = frappe.db.get_value(
		"Plant Floor",
		"PT Uji Bengkel",
		["company", "bpt_kode", "bpt_data_contoh", "bpt_mor", "warehouse", "bpt_lintang", "bpt_bujur"],
		as_dict=True,
	)
	assert pf and pf.company == "PT Uji Bengkel" and pf.bpt_kode == "UJB" and pf.bpt_mor == "MOR 3", pf
	assert pf.bpt_data_contoh == 0 and pf.warehouse == gd, pf
	ws = sorted(frappe.get_all("Workstation", filters={"plant_floor": "PT Uji Bengkel"}, pluck="name"))
	assert len(ws) == 18, ws
	assert ws == sorted(f"UJB-{no:02d} {nama}" for no, nama, _, _ in setup.STATIONS), ws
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
	assert set(d) == {"bengkel", "terdaftar", "mesin_aktif"}, d.keys()
	b = next((x for x in d["bengkel"] if x["company"] == "PT Uji Bengkel"), None)
	assert b, "daftar left the new bengkel out"
	assert b["pemilik"] == [] and b["mesin"] == [] and b["operator"] == 0, b
	assert b["singkatan"] == "UJB" and b["paket"] == "Pro" and b["kode"] == "UJB" and b["mor"] == 3, b
	assert b["nonaktif"] == 0 and b["plant_floor"] == "PT Uji Bengkel", b
	smd = next(x for x in d["bengkel"] if x["kode"] == "SMD")
	assert PEMILIK_UJI in {p["email"] for p in smd["pemilik"]}, smd["pemilik"]
	assert smd["operator"] >= 1, smd
	assert not {lipat_nama(x["company"]) for x in d["bengkel"]} & {lipat_nama(t["nama"]) for t in d["terdaftar"]}
	assert d["terdaftar"] and set(d["terdaftar"][0]) == {"nama", "mor", "kota", "lat", "lon"}, d["terdaftar"][:1]
	assert isinstance(d["mesin_aktif"], bool)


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
		("singkatan", "UJB"),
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


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.bengkel._check`. Fakes the cloud (`konfig_uji`), runs
	as Administrator and the seed's users, and rolls everything back (the audit lines in bpt.akun.log stay; they
	hold no secret). Needs `seed_demo` (SMD and its owner and operator)."""
	from bpt.replikasi import konfig_uji

	assert frappe.db.exists("Plant Floor", {"bpt_kode": "SMD"}), "no SMD BPT: run bpt.setup.seed_demo first"
	for u in (PEMILIK_UJI, OPERATOR_UJI, PERTAMINA_UJI):
		assert frappe.db.exists("User", u), f"no {u}: run bpt.setup.seed_demo first"
	assert frappe.db.has_column("Plant Floor", "bpt_nonaktif"), "run bench migrate first: Plant Floor.bpt_nonaktif"
	assert daftar in frappe.whitelisted and buat_bengkel in frappe.whitelisted
	assert frappe.allowed_http_methods_for_whitelisted_func[daftar] == ["GET"]
	assert frappe.allowed_http_methods_for_whitelisted_func[buat_bengkel] == ["POST"]
	assert _jaga not in frappe.whitelisted and lipat_nama not in frappe.whitelisted

	utils.relax_snapshot_isolation()
	frappe.cache.delete_keys("bpt_akun_tolak:")
	awal = _hitung_tabel()
	lama_user = frappe.session.user
	commit_asli = frappe.db.commit

	def tanpa_commit(*a, **k):
		raise AssertionError("a commit inside bengkel._check")

	frappe.db.commit = tanpa_commit
	try:
		with konfig_uji(bpt_mode="sumber"):
			_cek_jaga()
			_cek_buat()
			_cek_lipat()
			_cek_salah()
			_cek_gagal_tengah()
	finally:
		frappe.db.commit = commit_asli
		frappe.set_user(lama_user)
		frappe.db.rollback()
		frappe.local.response.pop(KUNCI_SALAH, None)
	assert _hitung_tabel() == awal, f"rows left behind: {_hitung_tabel()} vs {awal}"
	print("bengkel._check: ok")
