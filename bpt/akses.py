"""Setelan Akses: which features each role has, switched from Desk (Abel 2026-11-24).

A feature is a screen or a right (`FITUR`); a role's switches are stored as rows of the Single DocType Setelan Akses
(`Akses Peran`: one row = one feature on for one role). A site with no rows, or with the DocType not migrated yet, runs
on `bawaan()`: `BAWAAN` (on-prem pending: what every role had before, plus Pertamina's three signing in on the cloud
and the SPBE roles' Data Kendaraan), or `BAWAAN_ONPREM` on a cloud with a copy connected (Pertamina's three without
cloud `login`, the rule from before Setelan Akses). Only the nine `ATUR` roles can be changed; the four
`KUNCI` roles are shown locked. The data boundary (own site, own MOR, own companies), the Developer menu, Administrator,
Administrator's and System Manager's OTP and the copy's OTP are never switches; `otp` switches the cloud's OTP per
`ATUR` role (Abel 2026-12-20, `akun.perlu_otp`). `boleh` is the one question the rest of the app asks.
"""

import json

import frappe
from frappe.permissions import setup_custom_perms
from frappe.rate_limiter import rate_limit

from bpt import akun_pc, peran, replikasi
from bpt.replikasi import akun

# key -> label of the screen's rows, in screen order
FITUR = {
	"login": "Boleh login BPT Auto",
	# the OTP at the cloud's sign-in (Abel 2026-12-20): off by default for every ATUR role; Administrator and System
	# Manager always need it, and the copy every user (`akun.perlu_otp`). Gates nothing else: no DocType, page or icon
	"otp": "Wajib OTP (login BPT Auto)",
	"asisten": "Asisten PERTA PAS (chat)",
	"suara": "Suara Asisten",
	"bpt_live": "BPT Live (peta + 3D)",
	"beranda": "Beranda BPT",
	"retest": "Retest Tabung & Tabung LPG",
	"stasiun": "Stasiun BPT & Stasiun Berhenti",
	"stok": "Stok, Barang, Gudang",
	"kirim": "Surat Jalan (DO) & Pelanggan",
	"dasbor": "Dasbor Proses",
	"rekap": "Rekap Harian",
	"status_stasiun": "Status Stasiun",
	"unduh": "Unduh Excel/PDF",
	"alokasi_lihat": "Lihat Alokasi",
	"alokasi_ubah": "Ubah Alokasi",
	"spk_lihat": "Lihat SPK",
	"spk_ubah": "Upload / batal SPK",
	"spbe": "SPBE + stasiunnya",
	"data_kendaraan": "Kunjungan Truk",
	"spbe_live": "SPBE Live (3D) + Laporan SPBE",
	"pantau_spbe": "Pantau SPBE (satu hari penuh)",
	"cctv": "CCTV Gate (live)",
	# photos of people whose scan failed (bpt/wajah_gagal.py): on by default for Pemantau SPBE alone, our own team's role
	# (Abel 2026-12-31); a System Manager turns it on for the others (Abel 2026-12-30)
	"wajah_gagal": "Wajah Gagal (foto scan wajah)",
	"dokumen_spbe": "Dokumen SPA/LO: lihat",
	"dokumen_spbe_ubah": "Dokumen SPA/LO: buat, batalkan dan simulasi mySAP",
	"dokumen_spbe_edit": "Dokumen SPA/LO: ubah",
	"pengguna_bengkel": "Kelola akun operator sendiri",
	"pengguna_pertamina": "Kelola akun Pertamina",
}

# the columns a System Manager can change, and the ones shown locked (System Manager: all on; Paket Max: the package,
# set in Perusahaan (Paket); PC BPT and Gate SPBE: all off, their device rights stay `perangkat.METODE_PERAN`)
ATUR = (
	peran.PERTAMINA,
	peran.PERTAMINA_MOR,
	akun.ADMIN,
	peran.PEMILIK,
	peran.OPERATOR,
	peran.PEMILIK_SPBE,
	peran.OPERATOR_SPBE,
	peran.ADMIN_SPBE,  # the eighth (Abel 2026-12-22)
	peran.PEMANTAU_SPBE,  # the ninth (Abel 2026-12-30)
)
PC =(akun_pc.PERAN, akun_pc.PERAN_SPBE)
KUNCI = ("System Manager", peran.MAX, *PC)

# a TERCAKUP role counts these only when the user also holds Paket Max; Pertamina's roles need no package.
# `spbe` is not here: the SPBE Plant Floor is on for Pro too (its stations stay Max through Paket Max's own grant).
PERLU_MAX = frozenset({"bpt_live", "asisten", "suara", "beranda", "stasiun", "stok", "kirim"})
# what an Admin SPBE gets from its PT's Max package (Abel 2026-12-27: the site manager's account asks the Asisten too).
# Never the role Paket Max itself: that would open the stations and their status (`peran.PERAN_PAKET`, `paket_admin`)
ADMIN_IKUT_PAKET = frozenset({"asisten", "suara"})

# Defaults = what each role reaches today (CLAUDE.md "Packages", peran.py, setup.BACA*, page/report/icon roles), plus
# Abel's 2026-11-24 changes: `login` on for the three Pertamina roles (on-prem is pending, so Pertamina works on the
# cloud; `BAWAAN_ONPREM` is the table once a copy is installed), Admin Pertamina = Pertamina + `pengguna_pertamina`,
# Pertamina without it, `data_kendaraan` for the SPBE roles.
_PROSES = {"retest", "dasbor", "rekap", "status_stasiun", "unduh", "alokasi_lihat"}  # every BPT role, any package
_MAKS = PERLU_MAX  # Max beside a BPT role
# Pertamina: cloud sign-in, BPT Live, Asisten (+ voice), the records and reports, Alokasi and SPK (edits too: on the
# cloud while no copy is connected, `ubah_cloud`, else on the copy), Data Kendaraan, SPBE Live (Abel 2026-11-30). No
# Beranda, stations, stock or DOs; SPBE's sidebar holds SPBE Live alone for Pertamina (peran.boot).
_PERTAMINA = {
	"login", "bpt_live", "asisten", "suara", "retest", "dasbor", "rekap", "status_stasiun", "unduh",
	"alokasi_lihat", "alokasi_ubah", "spk_lihat", "spk_ubah", "data_kendaraan", "spbe_live", "cctv", "dokumen_spbe",
}  # fmt: skip
# SPA/LO are made, edited and cancelled by the MOR of the SPBE (Abel 2026-12-16) and an Admin SPBE at its own; since
# 2026-12-31 a System Manager may switch it on for Pertamina and Admin Pertamina too (every SPBE), off by default
_SPA_TULIS = {"dokumen_spbe_ubah", "dokumen_spbe_edit"}
# an SPBE role: its Plant Floor and (Max) stations (no BPT Live, Beranda, retests, reports or Alokasi: peran.md, SPBE
# roles), and `unduh`: list export and the DO / stock PDFs were theirs on main (final review I1). No `stok` or `kirim`
# since the PT with a BPT and an SPBE (2026-12-17): `TANPA_CAKUPAN` locks them
_SPBE = {"login", "spbe", "data_kendaraan", "spbe_live", "stasiun", "unduh", "asisten", "suara", "dokumen_spbe"}
BAWAAN: dict[str, frozenset[str]] = {
	# the region's rows only, but the same screens and edits (Alokasi, SPK) as Pertamina
	peran.PERTAMINA: frozenset(_PERTAMINA),
	peran.PERTAMINA_MOR: frozenset(_PERTAMINA | _SPA_TULIS),
	akun.ADMIN: frozenset(_PERTAMINA | {"pengguna_pertamina"}),
	# owner: operator's screens, plus its own SPK (read only) and its operators' accounts (page pengguna-bengkel)
	peran.PEMILIK: frozenset({"login", "spk_lihat", "pengguna_bengkel"} | _PROSES | _MAKS),
	# operator: its own site's screens; no SPK (no DocPerm), Alokasi read of its BPT's row only, no accounts screen
	peran.OPERATOR: frozenset({"login"} | _PROSES | _MAKS),
	# an SPBE's owner manages its SPBE's operators on the same screen (Abel 2026-12-07, `akun_pemilik`)
	peran.PEMILIK_SPBE: frozenset(_SPBE | {"pengguna_bengkel"}),
	peran.OPERATOR_SPBE: frozenset(_SPBE),
	# one SPBE's admin (Abel 2026-12-22): its SPA/LO (view, create, cancel, edit) and Master SPBE, its downloads
	peran.ADMIN_SPBE: frozenset({"login", "unduh", "dokumen_spbe", *_SPA_TULIS}),
	# watches the SPBEs our team picked (Abel 2026-12-30): the one role with the OTP on by default, since it reads names and
	# gate photos of several sites. Our internal developers hold it, so it views SPBE's whole menu (Abel 2026-12-31)
	peran.PEMANTAU_SPBE: frozenset({
		"login", "otp", "unduh", "pantau_spbe", "spbe", "stasiun", "data_kendaraan", "spbe_live", "cctv", "wajah_gagal",
		"dokumen_spbe",
	}),
}
# Pertamina's three sign in where Pertamina's data lives: on the copy once it is installed. A cloud with a copy
# connected seeds this table (`bawaan`) and refuses them whatever is stored (`akun._tanpa_login`, `terkunci_peran`), so
# the hand-over needs no manual switch; the checks replay the cloud's refusals with it.
PERTAMINA_SEMUA = (peran.PERTAMINA, peran.PERTAMINA_MOR, akun.ADMIN)
BAWAAN_ONPREM: dict[str, frozenset[str]] = {
	r: f - {"login"} if r in PERTAMINA_SEMUA else f for r, f in BAWAAN.items()
}

# the screen's row groups, every FITUR key once, in FITUR's order
GRUP = (
	("Akun", ["login", "otp"]),
	("Asisten PERTA PAS", ["asisten", "suara"]),  # for BPT and SPBE alike, so not under BPT Live (Abel 2026-12-27)
	("BPT Live & Beranda", ["bpt_live", "beranda"]),
	("Data BPT", ["retest", "stasiun", "stok", "kirim"]),
	("Laporan", ["dasbor", "rekap", "status_stasiun", "unduh"]),
	("Alokasi & SPK", ["alokasi_lihat", "alokasi_ubah", "spk_lihat", "spk_ubah"]),
	("SPBE", ["spbe", "data_kendaraan", "spbe_live", "pantau_spbe", "cctv", "wajah_gagal", "dokumen_spbe", "dokumen_spbe_ubah", "dokumen_spbe_edit"]),
	("Kelola akun", ["pengguna_bengkel", "pengguna_pertamina"]),
)
# On a cloud with a copy connected (`ada_salinan`) the copy owns Alokasi and SPK and pushes them every minute: a cloud
# edit would be overwritten silently (Abel 2026-11-24), so these switches cannot be turned on there.
TERKUNCI_SUMBER = {"alokasi_ubah": "diisi di server Pertamina", "spk_ubah": "diisi di server Pertamina"}
# role -> feature -> why it can never be on: the feature's DocTypes would read the whole network, and the role's User
# Permissions don't narrow them. A MOR user has only Plant Floor and Workstation permissions (`peran.atur_mor`), no
# Company or Warehouse, so stock, DOs and customers would be every company's (review 2026-11-24). Checked per role:
# the owners and operators hold Company/Warehouse scope (and Max), Pertamina reads the whole network by design,
# Admin Pertamina projects only its own screen (`HANYA`); stations, retests, Alokasi, SPK and the SPBE gate data are
# narrowed for a MOR user by its Plant Floor/Workstation permissions or their own MOR hooks.
# Owners and operators never write Alokasi or SPK (Pertamina's; fix round 1, 2026-11-24): never projected (no write
# DocPerm), never `boleh`, so `ubah_cloud` and the cloud's fences never let them in either.
_PERTAMINA_SAJA = {"alokasi_ubah": "hanya Pertamina yang mengisi", "spk_ubah": "hanya Pertamina yang mengisi"}
# SPA/LO writes are the MOR's, an Admin SPBE's at its own SPBE and, once switched on, Pertamina's
# (`dokumen_spbe._boleh_tulis`): locked for the owners and operators, whatever a System Manager stores
_TANPA_SPA = {f: "hanya Pertamina, MOR dan Admin SPBE yang membuat SPA/LO" for f in _SPA_TULIS}
# Stock and DOs are a BPT's: an SPBE has no gudang, and one PT may own a BPT and an SPBE, whose Company-wide stock, DO and
# customer rows an SPBE role would otherwise read (the owner of both keeps them through Pemilik BPT)
_SPBE_TANPA = {"stok": "SPBE tidak pakai gudang", "kirim": "SPBE tidak pakai DO"}
_CCTV = {"cctv": "kamera gate hanya ada di SPBE"}
_WAJAH = {"wajah_gagal": "hanya Pertamina Pusat dan MOR"}
# the package features outside `ADMIN_IKUT_PAKET` never reach an Admin SPBE: shown as unavailable, not as a dead switch
_ADMIN_TANPA = {f: "tidak ada untuk Admin SPBE" for f in ("bpt_live", "beranda", "stasiun")}
# the watched must not see the flags raised on them (design 2026-12-30, section 7)
_PANTAU = {"pantau_spbe": "yang dipantau tidak melihat tandanya"}
TANPA_CAKUPAN = {
	# it views SPBE's menu and nothing else: no writes, and no company that would narrow a BPT screen
	peran.PEMANTAU_SPBE: {f: "Pemantau hanya melihat menu SPBE" for f in FITUR if f not in BAWAAN[peran.PEMANTAU_SPBE]},
	peran.PERTAMINA_MOR: {"stok": "MOR tidak punya cakupan perusahaan", "kirim": "MOR tidak punya cakupan perusahaan"},
	# Admin Pertamina always holds Pertamina too, whose switch it follows: its own would open no page (`HANYA`)
	akun.ADMIN: {"wajah_gagal": "ikut saklar Pertamina"},
	# the gate camera shows drivers' faces (UU PDP): off by default for the SPBE roles, which see their own SPBE's only
	# once switched on (Abel 2026-12-31, `cctv._lingkup_lihat`)
	**{
		r: {
			**_PERTAMINA_SAJA, **({} if r == peran.ADMIN_SPBE else _TANPA_SPA), **_PANTAU, **_WAJAH,
			**(_SPBE_TANPA if r in peran.PERAN_SPBE else _CCTV), **(_ADMIN_TANPA if r == peran.ADMIN_SPBE else {}),
		}
		for r in peran.TERCAKUP
	},
}
MODE = ("tunggal", "sumber")  # the copy's roles are managed on the copy's own Pengguna screen

_CACHE = "bpt_akses_baris"
_PERAN = "bpt_akses_peran"  # user -> own Has Role rows, per request (boleh is asked many times per request)
_PAKET = "bpt_akses_paket"  # user -> an Admin SPBE's PT on Max, per request (`paket_admin`)


def lupa() -> None:
	"""Drop this request's cached rows, roles and packages (after a save, and in checks)."""
	setattr(frappe.local, _CACHE, None)
	setattr(frappe.local, _PERAN, None)
	setattr(frappe.local, _PAKET, None)


def _terisi() -> bool:
	"""Has Setelan Akses been seeded or saved? Before that the rows mean nothing and `BAWAAN` holds."""
	return bool(frappe.db.get_single_value("Setelan Akses", "terisi", cache=False))


def bawaan() -> dict[str, frozenset[str]]:
	"""This site's defaults: `BAWAAN_ONPREM` on a cloud with a copy connected (Pertamina signs in on the copy),
	else `BAWAAN`. A mode that cannot be read gives `BAWAAN_ONPREM` (fail closed: fewer cloud sign-ins)."""
	try:
		salinan = replikasi.mode() == "sumber" and ada_salinan()
	except Exception:
		salinan = True
	return BAWAAN_ONPREM if salinan else BAWAAN


def baris() -> dict[str, frozenset[str]]:
	"""Role -> features on. The stored rows once `terisi`, else `bawaan()` (not yet seeded, DocType missing, or any
	error: boot never fails). Rows for an unknown role or feature are ignored; with `terisi` a role without rows is all
	off, so a System Manager can switch everything off."""
	ada = getattr(frappe.local, _CACHE, None)
	if ada is not None:
		return ada
	try:
		if _terisi():
			rows = frappe.get_all(
				"Akses Peran",
				filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"},
				fields=["peran", "fitur"],
			)
			hasil = {r: set() for r in ATUR}
			for r in rows:
				if r.peran in hasil and r.fitur in FITUR:
					hasil[r.peran].add(r.fitur)
			hasil = {r: frozenset(f) for r, f in hasil.items()}
		else:
			hasil = bawaan()
	except Exception:
		hasil = bawaan()
	setattr(frappe.local, _CACHE, hasil)
	return hasil


def peran_boleh(peran_: str, fitur: str) -> bool:
	return fitur in baris().get(peran_, frozenset())


def _peran_user(user: str) -> frozenset[str]:
	"""The user's own Has Role rows, once per request (`boleh` runs in permission hooks on every list query)."""
	memo = getattr(frappe.local, _PERAN, None)
	if memo is None:
		memo = {}
		setattr(frappe.local, _PERAN, memo)
	if user not in memo:
		memo[user] = frozenset(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role"))
	return memo[user]


def boleh(fitur: str, user: str | None = None, tabel: dict | None = None) -> bool:
	"""May `user` (default: the session's) use `fitur`? The union over its own Has Role rows in `ATUR`; for an owner or
	operator role a `PERLU_MAX` feature also needs Paket Max. Roles come from the Has Role rows, never
	`frappe.get_roles` (Administrator holds them all). `tabel`: the switches to judge by (default `baris()`)."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = _peran_user(user)
	if "System Manager" in roles:
		return True
	if not roles & set(ATUR):  # a PC account (or nobody) has no features, whatever else it holds
		return False
	return boleh_peran(fitur, roles, tabel, paket_admin(user))


def paket_admin(user: str) -> bool:
	"""Is `user` an Admin SPBE whose PT is on Max (blank counts as Max, as in `peran.atur`)? It holds no Paket Max, so
	its PT's package is read here, once per request. No Company permission: no."""
	if peran.ADMIN_SPBE not in _peran_user(user):
		return False
	memo = getattr(frappe.local, _PAKET, None)
	if memo is None:
		memo = {}
		setattr(frappe.local, _PAKET, memo)
	if user not in memo:
		pt = frappe.get_all("User Permission", filters={"user": user, "allow": "Company"}, pluck="for_value")
		paket = frappe.get_all("Company", filters={"name": ("in", pt)}, pluck="bpt_paket") if pt else []
		memo[user] = any(p != "Pro" for p in paket)
	return memo[user]


def tanpa_campur(roles) -> frozenset[str]:
	"""`roles` without Pemantau SPBE when another Setelan Akses role sits beside it, a hand-made mix (`akun.cek_user`
	refuses a new one): the other role's scope is the wider or the watched one's, so the monitoring role's many switches
	never open it. Ask it before narrowing the roles to one side's (leak hunt 2026-12-31)."""
	roles = frozenset(roles)
	return roles - {peran.PEMANTAU_SPBE} if roles & (set(ATUR) - {peran.PEMANTAU_SPBE}) else roles


def boleh_peran(fitur: str, roles, tabel: dict | None = None, paket_admin: bool = False) -> bool:
	"""`boleh` over the given own roles only (one side's: the Asisten's BPT or SPBE topic, `asisten.topik`); Paket Max
	still counts when it is among them, and `paket_admin` (the function above) for an Admin SPBE's `ADMIN_IKUT_PAKET`.
	No Administrator or System Manager shortcut: the caller decides those."""
	roles = frozenset(roles)
	if fitur == "pantau_spbe" and roles & set(peran.TERCAKUP):
		return False  # the watched, whatever other role was added by hand (leak hunt 2026-12-31)
	roles = tanpa_campur(roles)
	tabel = baris() if tabel is None else tabel
	max_ = peran.MAX in roles
	return any(
		fitur in tabel.get(r, frozenset())
		and (
			max_
			or r not in peran.TERCAKUP
			or fitur not in PERLU_MAX
			or (paket_admin and r == peran.ADMIN_SPBE and fitur in ADMIN_IKUT_PAKET)
		)
		and fitur not in TANPA_CAKUPAN.get(r, {})
		for r in roles & set(ATUR)
	)


# ---------- the gate: what the switches refuse at request, permission and boot level (Task 4) ----------
TOLAK = "Fitur ini tidak aktif untuk peran Anda."


def _lolos(fitur: str, user: str | None = None) -> bool:
	"""`boleh` for the gates: a user holding no `ATUR` role (Guest, a PC account, a job's user) is not Setelan Akses's
	to judge, its DocPerms and each method's own guard are; a failing read judges by `BAWAAN`."""
	user = user or frappe.session.user
	if user in ("Administrator", "Guest"):
		return True
	try:
		roles = _peran_user(user)
		if "System Manager" in roles or not roles & set(ATUR):
			return True
		return boleh(fitur, user)
	except Exception:
		return boleh(fitur, user, BAWAAN)


def wajib(fitur: str) -> None:
	"""First line of a method behind a switch: 403 when the session's user has `fitur` off."""
	if not _lolos(fitur):
		frappe.throw(TOLAK, frappe.PermissionError)


def fitur_doctype(doctype) -> frozenset[str] | None:
	"""The features that give a read of `doctype` (any one is enough), or None when none does or it is the data
	boundary (`DASAR`: Plant Floor and Company stay readable to a BPT's owner and operator whatever the SPBE switch
	says)."""
	return _FITUR_DT.get(doctype)


def _boleh_dt(doctype, user) -> bool:
	"""May `user` read `doctype` as far as the switches go? Any of its features on. On error, judged by `BAWAAN`; if
	even that fails, refused (only a broken database gets there)."""
	fs = fitur_doctype(doctype)
	if not fs:
		return True
	try:
		return any(_lolos(f, user) for f in fs)
	except Exception:
		try:
			user = user or frappe.session.user
			roles = _peran_user(user)
			if user in ("Administrator", "Guest") or "System Manager" in roles or not roles & set(ATUR):
				return True
			return any(boleh(f, user, BAWAAN) for f in fs)
		except Exception:
			return False


def kondisi(user=None, doctype=None) -> str:
	"""permission_query_conditions for every DocType a feature reads: "" when allowed, "1=0" when every feature that
	reads it is off. Paket Max's own DocPerms (a KUNCI role, never projected) would otherwise keep a switched-off Max
	feature open. Never raises. The gate's staff and device events only for who may see them (`_kode_tutup`)."""
	if not _boleh_dt(doctype, user):
		return "1=0"
	if doctype == "Kejadian Gate SPBE" and (tutup := _kode_tutup(user)):
		kode = f"`tab{doctype}`.`code`"
		return "(" + " and ".join(f"left({kode}, {len(k)}) != {frappe.db.escape(k)}" for k in tutup) + ")"
	return ""


def _kode_tutup(user) -> tuple[str, ...]:
	"""The gate event codes, by prefix, `user` may not read: who used the tablet without `pantau_spbe`, the devices without
	`data_kendaraan`. On error, both."""
	from bpt import kejadian

	def boleh_(fitur):
		try:
			return boleh(fitur, user)
		except Exception:
			return False

	return (() if boleh_("pantau_spbe") else kejadian.AWALAN_PETUGAS) + (() if boleh_("data_kendaraan") else kejadian.AWALAN_ALAT)


def boleh_doc(doc, ptype=None, user=None) -> bool:
	"""has_permission for the same DocTypes, per record. True when allowed: Frappe's has_controller_permissions reads a
	falsy answer (None too) as a refusal, so "let Frappe decide" is True here, not None. Never raises."""
	dt = getattr(doc, "doctype", None)
	if dt == "Kejadian Gate SPBE" and doc.get("code") and str(doc.code).startswith(_kode_tutup(user)):
		return False
	return _boleh_dt(dt, user)


def _tulis(aktif: dict[str, frozenset[str]]) -> None:
	"""Replace every row with `aktif` and mark Setelan Akses `terisi`; the only save path (the controller refuses the
	rest: the form would skip the cloud lock, the audit line and the session end)."""
	doc = frappe.get_doc("Setelan Akses")
	doc.set("baris", [{"peran": r, "fitur": f} for r in ATUR for f in FITUR if f in aktif.get(r, ())])
	doc.terisi = 1
	doc.flags.ignore_permissions = True
	frappe.flags.bpt_akses = True
	try:
		doc.save()
	finally:
		frappe.flags.bpt_akses = False
	lupa()


def pastikan() -> None:
	"""Once, while Setelan Akses is not `terisi`: seed `bawaan()` when there are no rows (rows already there are kept),
	then mark it `terisi`. Never touches rows a person saved."""
	try:
		if not frappe.db.table_exists("Akses Peran") or _terisi():
			return
	except Exception:  # the field not migrated yet
		return
	lupa()
	ada = frappe.db.count("Akses Peran", {"parent": "Setelan Akses", "parenttype": "Setelan Akses"})
	if ada:
		frappe.db.set_single_value("Setelan Akses", "terisi", 1)
		lupa()
	else:
		_tulis(bawaan())


# Projection: what a feature turns on in Desk's own role tables. Rights per (DocType, permlevel) are unioned over the
# role's features; a row left without `read` is no row (Ubah Alokasi alone opens nothing). The rights are those Desk
# held before Setelan Akses (`_HARI_INI`), and Paket Max's (setup.BACA, add_permission's read + export) for what only
# Max had: a TERCAKUP role never gets a PERLU_MAX feature here, Paket Max's own grant serves it.
DOCTYPE_FITUR: dict[str, tuple[tuple[str, int, str], ...]] = {
	"retest": (("Retest Tabung", 0, "read report export print"), ("Tabung LPG", 0, "read report print")),
	"stasiun": (
		# level 1: every station field but `status` (setup._kunci_stasiun); without it the fields read empty
		("Workstation", 0, "read export"), ("Workstation", 1, "read"), ("Workstation Type", 0, "read export"),
		("Downtime Entry", 0, "read report export"),
	),
	"stok": (
		("Stock Entry", 0, "read report export"), ("Item", 0, "read report export"), ("Warehouse", 0, "read export"),
		("Bin", 0, "read export"), ("Stock Ledger Entry", 0, "read report export"), ("Stock Settings", 0, "read export"),
	),
	"kirim": (("Delivery Note", 0, "read report export print"), ("Customer", 0, "read export")),
	"alokasi_lihat": (("Alokasi Tabung", 0, "read report"), ("Alokasi Tabung", 1, "read")),
	"alokasi_ubah": (("Alokasi Tabung", 0, "write"),),
	"spk_lihat": (("Surat Perintah Kerja", 0, "read report"),),
	"spk_ubah": (("Surat Perintah Kerja", 0, "write create"),),
	# an SPBE's Plant Floor; its stations stay Max through Paket Max's own grant
	"spbe": (("Plant Floor", 0, "read export"),),
	"data_kendaraan": tuple((dt, 0, "read report") for dt in ("SPBE", *peran.SPBE_DATA, *peran.SPBE_LAIN)),
	# the SPA/LO page lists Dokumen SPBE and offers the SPBE's companies and vehicles; writes go through
	# bpt.dokumen_spbe (no DocPerm write: its own scope check and feature gate)
	"dokumen_spbe": tuple((dt, 0, "read report") for dt in ("SPBE", "Dokumen SPBE", "Perusahaan SPBE", "Kendaraan SPBE")),
	# the gate photos of visits and gate events (permlevel 1): who sees the camera sees them; level 1 only, so `cctv`
	# never opens the records themselves (_FITUR_DT counts level 0)
	"cctv": (("Kunjungan SPBE", 1, "read"), ("Kejadian Gate SPBE", 1, "read")),
	# the page's SPBE choice, and its event dialog and photos (level 1), which Frappe serves only to a reader of the record;
	# whose photos is `cctv.boleh_lihat`'s
	"pantau_spbe": (
		("SPBE", 0, "read"), ("Kunjungan SPBE", 0, "read"), ("Kejadian Gate SPBE", 0, "read"),
		("Kunjungan SPBE", 1, "read"), ("Kejadian Gate SPBE", 1, "read"),
	),
}  # fmt: skip
# never a switch (the data boundary): a BPT's owner and operator read their site and company, Pertamina the BPTs, an
# SPBE role its company (setup.BACA_PRO / BACA_PERTAMINA until 2026-11-24)
_SITUS = (("Plant Floor", 0, "read export"), ("Company", 0, "read export"))
DASAR: dict[str, tuple[tuple[str, int, str], ...]] = {
	peran.PEMILIK: _SITUS,
	peran.OPERATOR: _SITUS,
	peran.PERTAMINA: (("Plant Floor", 0, "read export"),),
	peran.PERTAMINA_MOR: (("Plant Floor", 0, "read export"),),
	peran.PEMILIK_SPBE: (("Company", 0, "read export"),),
	peran.OPERATOR_SPBE: (("Company", 0, "read export"),),
}
# extra rights one role had on a row it holds (Pertamina downloads Alokasi and SPK; a MOR user never did)
EKSTRA = {peran.PERTAMINA: {("Alokasi Tabung", 0): "export", ("Surat Perintah Kerja", 0): "export"}}
# Admin Pertamina always also holds Pertamina (akun.buat_admin, simpan_user), which serves its other screens: only its
# own screen is projected for it, so its Desk rows stay as they were
HANYA = {akun.ADMIN: frozenset({"pengguna_pertamina"})}
# Tabung LPG for a BPT role whose `kirim` is on (fix round 2, 2026-11-24): the rights `retest` gives it, never to an
# SPBE role (it ships no cylinders) or Paket Max (an SPBE-only Max user would read the DocType)
KIRIM_TABUNG_PERAN = (peran.PEMILIK, peran.OPERATOR)
KIRIM_TABUNG = tuple(t for t in DOCTYPE_FITUR["retest"] if t[0] == "Tabung LPG")
# Page, Report and Desktop Icon -> the features that put a role on it (any one of them)
HALAMAN_FITUR = {
	"bpt-live": {"bpt_live"}, "dasbor-proses": {"dasbor"}, "data-kendaraan": {"data_kendaraan"}, "kejadian-gate": {"data_kendaraan"},
	"spbe-live": {"spbe_live"}, "laporan-spbe": {"spbe_live"}, "dokumen-spa-lo": {"dokumen_spbe"},  # its sample scale recap rides the same switch
	"master-spbe": {"dokumen_spbe"},  # the MOR's masters the SPA/LO are written against (2026-12-17)
	"pantau-spbe": {"pantau_spbe"},
	"cctv-gate": {"cctv"},  # the gate camera live view (bpt/cctv.py, 2026-12-20)
	"wajah-gagal": {"wajah_gagal"},
	"pengguna-bengkel": {"pengguna_bengkel"}, "pengguna-pertamina": {"pengguna_pertamina"},
}  # fmt: skip
LAPORAN_FITUR = {
	"Rekap Harian": {"rekap"}, "Status Stasiun": {"status_stasiun"},
	"Stock Projected Qty": {"stok"}, "Stock Ledger": {"stok"}, "Downtime Analysis": {"stasiun"},  # setup.LAPORAN
}  # fmt: skip
IKON_FITUR = {
	"BPT": {"bpt_live", "beranda"}, "Laporan": {"retest", "dasbor", "rekap", "status_stasiun"},
	"Alokasi": {"alokasi_lihat", "spk_lihat"}, "SPBE": {"spbe", "spbe_live", "dokumen_spbe", "cctv", "data_kendaraan", "pantau_spbe", "wajah_gagal"},
	"Pengguna": {"pengguna_bengkel", "pengguna_pertamina"},
}  # fmt: skip
_DOCTYPE_DIATUR = tuple(sorted({t[0] for ts in (*DOCTYPE_FITUR.values(), *DASAR.values()) for t in ts}))
# DocTypes a feature uses without owning them: a DO's form searches and fetches its Item and Warehouse (and the
# stock of one, Bin), and `pengiriman.isi` and the Tabung Dikirim picker read Tabung LPG (review 2026-11-24)
JUGA = {"Item": {"kirim"}, "Warehouse": {"kirim"}, "Bin": {"kirim"}, "Tabung LPG": {"kirim"}}
_DASAR_DT = {t[0] for d in DASAR.values() for t in d}
# DocType -> the features whose switches gate its reads, any one on (`kondisi`, `boleh_doc`, hooks.py); DASAR's are
# never gated
_FITUR_DT: dict[str, frozenset[str]] = {}
for _f, _ts in DOCTYPE_FITUR.items():
	for _dt, _lv, _hak in _ts:
		if _lv == 0 and "read" in _hak.split() and _dt not in _DASAR_DT:
			_FITUR_DT[_dt] = _FITUR_DT.get(_dt, frozenset()) | {_f} | JUGA.get(_dt, set())
# Page / Report / Workspace -> the features that keep it in a user's boot (any one); `pangkas`
WORKSPACE_FITUR = {"BPT": {"beranda"}}


def pangkas(bootinfo) -> None:
	"""peran.boot: the screens of every feature this user has off leave its boot: pages, reports, the Beranda workspace,
	sidebar links (a sidebar left with no link goes, and the desktop icon of that name), desktop icons. Navigation only:
	the gate in peran.saring, the methods and the permission hooks are the lock. Raises only what peran.boot catches."""
	mati = {f for f in FITUR if not _lolos(f)}
	if not mati:
		return
	if "asisten" in mati:
		bootinfo.bpt_asisten = False  # the panel mounts only on this flag (asisten.bundle.js)
		bootinfo.bpt_asisten_topik = []

	def tutup(tabel):
		return {n for n, butuh in tabel.items() if not butuh - mati}

	halaman, laporan, ruang = tutup(HALAMAN_FITUR), tutup(LAPORAN_FITUR), tutup(WORKSPACE_FITUR)
	for p in halaman:
		(bootinfo.get("page_info") or {}).pop(p, None)
	user = bootinfo.get("user") or {}
	if isinstance(user.get("all_reports"), dict):
		user["all_reports"] = {k: v for k, v in user["all_reports"].items() if k not in laporan}
	if isinstance(bootinfo.get("workspaces"), dict):
		bootinfo.workspaces["pages"] = [w for w in bootinfo.workspaces.get("pages") or [] if w.get("name") not in ruang]
	from bpt.blokir import _tanpa_tertutup

	kecil = lambda xs: {x.lower() for x in xs}  # noqa: E731
	dt_mati = {dt for dt, fs in _FITUR_DT.items() if fs <= mati}
	# a DocType still readable by a KUNCI role's own DocPerm (Paket Max) stays in Desk's can_* lists, so its typed list
	# URL opened and showed a blank page while the hooks refused its rows (2026-12-01): drop it, and the client sends
	# that route home (blokir.bundle.js `dtAsing`)
	for k, v in list(user.items()):
		if k.startswith("can_") and isinstance(v, list):
			user[k] = [dt for dt in v if dt not in dt_mati]
	ditutup = {
		"doctype": kecil(dt_mati),
		"page": kecil(halaman),
		"report": kecil(laporan),
		"workspace": kecil(ruang),
	}
	sidebar, hilang = bootinfo.get("workspace_sidebar_item") or {}, set()
	tautan = lambda xs: any(isinstance(i, dict) and i.get("type") == "Link" for i in xs)  # noqa: E731
	for key in list(sidebar):
		items = (sidebar[key] or {}).get("items")
		if not isinstance(items, list) or not tautan(items):
			continue
		sidebar[key]["items"] = _tanpa_tertutup(items, ditutup)
		if not tautan(sidebar[key]["items"]):
			hilang |= {key.lower(), str(sidebar[key].get("label") or key).lower()}
			sidebar.pop(key)
	ikon = tutup(IKON_FITUR)
	bootinfo.desktop_icons = [
		i for i in bootinfo.get("desktop_icons") or []
		if i.get("label") not in ikon and str(i.get("label") or "").lower() not in hilang
	]


def _fitur_desk(peran_: str) -> set[str]:
	"""The features `terapkan` projects for a role: its switches, minus PERLU_MAX for an owner or operator, cut to
	`HANYA`."""
	f = set(baris().get(peran_, ()))
	if peran_ in peran.TERCAKUP:
		f -= PERLU_MAX
	f -= set(TANPA_CAKUPAN.get(peran_, ()))
	if peran_ in HANYA:
		f &= HANYA[peran_]
	return f


def _hak_mau() -> dict[tuple[str, str, int], frozenset[str]]:
	"""(doctype, role, permlevel) -> the rights `terapkan` wants, for every managed row (empty: no row)."""
	tingkat = {(t[0], t[1]) for ts in (*DOCTYPE_FITUR.values(), *DASAR.values()) for t in ts}
	mau = {(dt, r, lv): set() for r in ATUR for dt, lv in tingkat}
	for r in ATUR:
		f = _fitur_desk(r)
		for dt, lv, hak in (*DASAR.get(r, ()), *(t for k in f for t in DOCTYPE_FITUR.get(k, ()))):
			mau[(dt, r, lv)] |= set(hak.split())
		for (dt, lv), hak in EKSTRA.get(r, {}).items():
			if mau[(dt, r, lv)]:
				mau[(dt, r, lv)] |= set(hak.split())
		# a BPT's DO ships its cylinders: `kirim` keeps Tabung LPG readable with `retest` off. kirim is PERLU_MAX, so it is
		# never projected for an owner or operator; this row is, and the hook gate (`kondisi`) still refuses a non-Max user
		if r in KIRIM_TABUNG_PERAN and "kirim" in baris().get(r, ()):
			for dt, lv, hak in KIRIM_TABUNG:
				mau[(dt, r, lv)] |= set(hak.split())
	return {k: frozenset(v) if "read" in v else frozenset() for k, v in mau.items()}


def _hak_ada(dt: str) -> dict[tuple[str, int], frozenset[str]]:
	"""(role, permlevel) -> the rights Desk reads for an ATUR role on `dt` now (Custom DocPerm if any, else DocPerm)."""
	tabel = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": dt}) else "DocPerm"
	ada = {}
	for p in frappe.get_all(tabel, filters={"parent": dt, "role": ["in", list(ATUR)]}, fields=["role", "permlevel", *_HAK]):
		ada[(p.role, p.permlevel)] = ada.get((p.role, p.permlevel), frozenset()) | {h for h in _HAK if p.get(h)}
	return ada


def _peran_ada() -> set[str]:
	return set(frappe.get_all("Role", filters={"name": ["in", list(ATUR)]}, pluck="name"))


def _terapkan_doctype(ada_peran: set[str]) -> set[str]:
	"""Make every managed DocPerm row what `_hak_mau` says; returns the DocTypes changed. A DocType still on its JSON
	DocPerms moves to Custom DocPerm (Frappe copies them first) only when a row must change."""
	mau = _hak_mau()
	berubah = set()
	for dt in _DOCTYPE_DIATUR:
		if not frappe.db.exists("DocType", dt):
			continue
		ada = _hak_ada(dt)
		beda = [
			(r, lv, hak)
			for (d, r, lv), hak in mau.items()
			if d == dt and r in ada_peran and ada.get((r, lv), frozenset()) != hak
		]
		if not beda:
			continue
		setup_custom_perms(dt)
		for r, lv, hak in beda:
			frappe.db.delete("Custom DocPerm", {"parent": dt, "role": r, "permlevel": lv})
			if hak:
				frappe.get_doc(
					{
						"doctype": "Custom DocPerm",
						"parent": dt,
						"parenttype": "DocType",
						"parentfield": "permissions",
						"role": r,
						"permlevel": lv,
						**{h: int(h in hak) for h in _HAK},
					}
				).insert(ignore_permissions=True)
		berubah.add(dt)
	return berubah


def _terapkan_peran(ada_peran: set[str]) -> int:
	"""Put each ATUR role on, or off, the Pages, Reports and Desktop Icons of its features: the record's own roles and
	its Custom Role when it has one (a Page allows the union of both, boot reads a Report's Custom Role alone)."""
	fitur = {r: _fitur_desk(r) for r in ada_peran}
	n = 0
	for jenis, tabel in (("Page", HALAMAN_FITUR), ("Report", LAPORAN_FITUR), ("Desktop Icon", IKON_FITUR)):
		for nama, butuh in tabel.items():
			if not frappe.db.exists(jenis, nama):
				continue
			induk = [(jenis, nama)]
			if jenis != "Desktop Icon":
				cr = frappe.db.get_value("Custom Role", {jenis.lower(): nama})
				if cr:
					induk.append(("Custom Role", cr))
			for pt, p in induk:
				punya = set(frappe.get_all("Has Role", filters={"parent": p, "parenttype": pt}, pluck="role"))
				for r in ada_peran:
					mau = bool(fitur[r] & butuh)
					if mau and r not in punya:
						frappe.get_doc(
							{
								"doctype": "Has Role",
								"name": frappe.generate_hash(length=10),
								"parent": p,
								"parenttype": pt,
								"parentfield": "roles",
								"role": r,
								# after the highest: deletes leave gaps, so a count could repeat an idx
								"idx": (frappe.db.sql("select max(idx) from `tabHas Role` where parent=%s and parenttype=%s", (p, pt))[0][0] or 0) + 1,
							}
						).db_insert()
						punya.add(r)
						n += 1
					elif not mau and r in punya:
						frappe.db.delete("Has Role", {"parent": p, "parenttype": pt, "role": r})
						punya.discard(r)
						n += 1
	return n


def _bersih_cache(doctypes) -> None:
	"""Drop what Desk cached from the rows `terapkan` writes: each DocType's meta and permissions, and every user's
	page, report and icon lists and boot (user hashes, all users at once)."""
	for dt in doctypes:
		frappe.clear_cache(doctype=dt)
	frappe.cache.delete_value(["has_role:Page", "has_role:Report", "desktop_icons", "bootinfo"])


def _terapkan() -> int:
	"""`terapkan`'s work; the number of rows changed (0 on a second run)."""
	ada_peran = _peran_ada()
	dts = _terapkan_doctype(ada_peran)
	n = len(dts) + _terapkan_peran(ada_peran)
	if n:
		_bersih_cache(dts)
	return n


def terapkan() -> None:
	"""Apply the switches to Desk's own role tables for the `ATUR` roles: DocPerms (`DOCTYPE_FITUR`, `DASAR`), Page,
	Report and Desktop Icon roles. DB rows only, never JSON; the `KUNCI` roles' rows are never touched. Idempotent. Runs
	last in `setup.ensure_setup`, after migrate synced the JSON roles back, and from `simpan`."""
	_terapkan()


_HAK = ("read", "write", "create", "delete", "submit", "cancel", "amend", "report", "export", "import", "print",
	"email", "share", "select", "if_owner")  # fmt: skip


def potret() -> dict[str, list[str]]:
	"""What Desk grants each `ATUR` role now, as Desk reads it: the effective DocPerms (Custom DocPerm where a DocType
	has any, else its DocPerm) as `dt:<doctype>:<permlevel>:<rights>`, and `page:`, `report:`, `icon:` rows (a Page
	counts its own roles plus its Custom Role; a Report its Custom Role when it has one, else its own; Desktop Icon its
	own). For the checks and the Task 3 baseline."""
	hasil = {r: set() for r in ATUR}
	kustom = set(frappe.get_all("Custom DocPerm", pluck="parent", distinct=True))
	for tabel in ("Custom DocPerm", "DocPerm"):
		for p in frappe.get_all(tabel, filters={"role": ["in", list(ATUR)]}, fields=["parent", "role", "permlevel", *_HAK]):
			if (tabel == "Custom DocPerm") != (p.parent in kustom):
				continue
			hak = ",".join(h for h in _HAK if p.get(h))
			if hak:
				hasil[p.role].add(f"dt:{p.parent}:{p.permlevel}:{hak}")
	cr = {(c.page, c.report): c.name for c in frappe.get_all("Custom Role", fields=["name", "page", "report"])}
	for jenis, kunci in (("Page", "page"), ("Report", "report"), ("Desktop Icon", "icon")):
		for h in frappe.get_all("Has Role", filters={"parenttype": jenis, "role": ["in", list(ATUR)]}, fields=["parent", "role"]):
			if jenis == "Report" and (None, h.parent) in cr:
				continue  # boot reads the Custom Role alone
			hasil[h.role].add(f"{kunci}:{h.parent}")
	for (page, report), nama in cr.items():
		for r in frappe.get_all("Has Role", filters={"parent": nama, "parenttype": "Custom Role", "role": ["in", list(ATUR)]}, pluck="role"):
			hasil[r].add(f"page:{page}" if page else f"report:{report}")
	return {r: sorted(v) for r, v in hasil.items()}


def _jaga(aksi: str) -> str:
	"""First line of `daftar`/`simpan`: modes tunggal/sumber, Administrator or a System Manager by its own Has Role
	rows (`kunci_api._jaga`'s rule)."""
	user = frappe.session.user
	if replikasi.mode() not in MODE:
		akun._tidak(aksi, "Setelan Akses", "mode")
	if not user or user == "Guest":
		akun._tidak(aksi, "Setelan Akses", "tamu")
	if user != "Administrator" and akun.SYSMAN not in akun.peran_user(user):
		akun._tidak(aksi, "Setelan Akses", "bukan-admin")
	return user


def ada_salinan() -> bool:
	"""Is an on-prem copy connected to this cloud? Site config `bpt_replikasi_klien` set (the replication client list
	`sumber.buat_klien`'s runbook fills). While it is, the copy owns Alokasi and SPK and pushes them every minute, so
	the cloud refuses those writes (Abel 2026-11-24: one owner at a time, decided automatically). A config that cannot
	be read counts as connected: fail closed."""
	try:
		return bool(replikasi.konfig("bpt_replikasi_klien"))
	except Exception:
		return True


def ubah_cloud(fitur: str) -> bool:
	"""On the cloud: may the session's user write Alokasi figures (`alokasi_ubah`) or SPKs (`spk_ubah`) itself? Only
	while no copy is connected, and by its own switches (`boleh`: Pertamina's three by their Has Role rows, System
	Manager always, owners and operators not by default). The scope (a MOR user its own MOR) stays the permission hooks'.
	Any error: no."""
	try:
		return not ada_salinan() and boleh(fitur)
	except Exception:
		return False


def terkunci() -> dict[str, str]:
	"""Feature -> why it cannot be turned on in this mode: Alokasi and SPK edits on a cloud with a copy connected."""
	return dict(TERKUNCI_SUMBER) if replikasi.mode() == "sumber" and ada_salinan() else {}


# Pertamina's three on a cloud with a copy connected: they sign in on the copy, so the cloud refuses them whatever the
# stored switch says (`akun._tanpa_login`, leak hunt RISK 1) and the screen shows their `login` locked
TERKUNCI_SALINAN = {"login": "login di server Pertamina"}


def terkunci_peran() -> dict[str, dict[str, str]]:
	"""Role -> feature -> why it cannot be turned on for that role: `TANPA_CAKUPAN` always, plus Pertamina's three's
	`login` on a cloud with a copy connected."""
	hasil = {r: dict(f) for r, f in TANPA_CAKUPAN.items()}
	if replikasi.mode() == "sumber" and ada_salinan():
		for r in PERTAMINA_SEMUA:
			hasil.setdefault(r, {}).update(TERKUNCI_SALINAN)
	return hasil


def _urut(f) -> list[str]:
	return [k for k in FITUR if k in f]


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""What the Setelan Akses screen draws: the rows, columns, current and default switches, what needs Paket Max and
	what is locked in this mode."""
	_jaga("akses-daftar")
	return {
		"fitur": [[k, v] for k, v in FITUR.items()],
		"grup": [[g, list(k)] for g, k in GRUP],
		"atur": list(ATUR),
		"kunci": list(KUNCI),
		"aktif": {r: _urut(f) for r, f in baris().items()},
		"bawaan": {r: _urut(f) for r, f in bawaan().items()},
		"perlu_max": _urut(PERLU_MAX),
		"terkunci": terkunci(),
		"terkunci_peran": terkunci_peran(),
	}


def _baca(aktif) -> dict[str, frozenset[str]]:
	"""The posted `{peran: [fitur]}`, checked whole: a role outside ATUR or a feature outside FITUR refuses all of it."""
	if not isinstance(aktif, str) or len(aktif) > 20000:
		frappe.throw("Data tidak valid.")
	try:
		data = json.loads(aktif)
	except ValueError:
		frappe.throw("Data tidak valid.")
	if not isinstance(data, dict):
		frappe.throw("Data tidak valid.")
	hasil = {}
	for r, f in data.items():
		if r not in ATUR:
			frappe.throw("Peran ini tidak bisa diatur.")
		if not isinstance(f, list) or not all(isinstance(x, str) and x in FITUR for x in f):
			frappe.throw("Fitur tidak dikenal.")
		hasil[r] = frozenset(f)
	return hasil


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=300)
def simpan(aktif=None) -> dict:
	"""Store the switches of the roles in `aktif` (JSON `{peran: [fitur]}`; roles left out keep theirs), apply them,
	drop the boot of every affected user and end the sessions of users the sign-in would now refuse (`login` judged per
	side, `akun._tanpa_login`)."""
	_jaga("akses-simpan")
	baru = _baca(aktif)
	lama = baris()
	kunci, kunci_peran = terkunci(), terkunci_peran()
	for r, f in baru.items():
		k = {**kunci, **kunci_peran.get(r, {})}
		tambah = (f - lama.get(r, frozenset())) & set(k)
		if tambah:
			frappe.throw(f"{FITUR[sorted(tambah)[0]]}: {k[sorted(tambah)[0]]}.")
	semua = {r: baru.get(r, lama.get(r, frozenset())) for r in ATUR}
	berubah = {
		r: {"nyala": _urut(semua[r] - lama.get(r, frozenset())), "mati": _urut(lama.get(r, frozenset()) - semua[r])}
		for r in ATUR
		if semua[r] != lama.get(r, frozenset())
	}
	_tulis(semua)
	terapkan()
	pengguna = frappe.get_all(
		"Has Role", filters={"parenttype": "User", "role": ["in", list(berubah) or [""]]}, pluck="parent", distinct=True
	)
	for u in pengguna:
		akun._bersih_boot(u)
	hilang = [r for r, d in berubah.items() if "login" in d["mati"]]
	keluar = []
	if hilang:
		calon = frappe.get_all(
			"Has Role", filters={"parenttype": "User", "role": ["in", hilang]}, pluck="parent", distinct=True
		)
		# per side, as the sign-in judges (`akun._tanpa_login`): a role of the side that lost login ends the session
		keluar = [u for u in calon if u not in ("Administrator", "Guest") and akun._tanpa_login(akun.peran_user(u))]
		if keluar:
			akun._akhiri_sesi(keluar)  # not frappe.sessions.clear_sessions: its delete_session commits mid-request
	akun.audit("akses-simpan", "Setelan Akses", berubah=berubah, sesi_diakhiri=len(keluar))
	return daftar()


def _check() -> None:
	"""Rolled back. The tables, `baris` (defaults, ignored junk), `boleh` (package, union, PC accounts)."""
	assert len(FITUR) == 29, len(FITUR)
	# the cloud's OTP is off by default for every ATUR role but Pemantau SPBE (Abel 2026-12-20 and 12-30) and gates no screen
	pantau = peran.PEMANTAU_SPBE
	assert all([r for r, f in t.items() if "otp" in f] == [pantau] for t in (BAWAAN, BAWAAN_ONPREM)), "otp's defaults"
	assert [r for r in ATUR if "pantau_spbe" in BAWAAN[r]] == [pantau], "pantau_spbe is on by default for another role"
	assert {f for f in FITUR if boleh_peran(f, {pantau, peran.MAX}, {pantau: frozenset(FITUR)})} == BAWAAN[pantau], "Pemantau SPBE got a screen by a stored row"
	assert not any(boleh_peran("pantau_spbe", {r, peran.MAX}, {r: frozenset(FITUR)}) for r in peran.TERCAKUP), "the watched see their flags"
	assert not any(boleh_peran("pantau_spbe", {r, pantau}, BAWAAN) for r in peran.TERCAKUP), "a watched account that is also a monitor"
	assert "otp" not in PERLU_MAX and all("otp" not in f for f in TANPA_CAKUPAN.values())
	assert "otp" not in DOCTYPE_FITUR and all(
		"otp" not in f for t in (HALAMAN_FITUR, LAPORAN_FITUR, IKON_FITUR) for f in t.values()
	)
	assert not set(ATUR) & set(KUNCI), "ATUR and KUNCI must be disjoint"
	assert set(BAWAAN) == set(ATUR), "BAWAAN holds exactly the ATUR roles"
	for r, f in BAWAAN.items():
		assert f <= set(FITUR), (r, f - set(FITUR))
	assert PERLU_MAX <= set(FITUR)
	for r in ATUR:  # every role exported or printed on main: list export, report export, PDFs (final review I1)
		assert "unduh" in BAWAAN[r] and "unduh" in BAWAAN_ONPREM[r], f"{r} lost unduh at the defaults"
	for r in PERTAMINA_SEMUA:
		assert "login" in BAWAAN[r], r  # on-prem pending: Pertamina works on the cloud (Abel 2026-11-24)
		assert BAWAAN_ONPREM[r] == BAWAAN[r] - {"login"}, r  # the hand-over turns only their login off
		assert {"alokasi_ubah", "spk_ubah"} <= BAWAAN[r], r
	for r in (peran.PEMILIK, peran.OPERATOR, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE, peran.ADMIN_SPBE):
		assert "login" in BAWAAN[r] and BAWAAN_ONPREM[r] == BAWAAN[r], r
		assert not {"alokasi_ubah", "spk_ubah"} & BAWAAN[r], r
	# Admin SPBE (Abel 2026-12-22): its SPA/LO and Master SPBE only; the camera, stock and DOs never, and no package
	adm = peran.ADMIN_SPBE
	assert BAWAAN[adm] == {"login", "unduh", "dokumen_spbe", *_SPA_TULIS}, f"Admin SPBE's defaults: {BAWAAN[adm]}"
	assert {"stok", "kirim"} <= set(TANPA_CAKUPAN[adm]) and not _SPA_TULIS & set(TANPA_CAKUPAN[adm]), (
		"Admin SPBE: stok and kirim must be locked, its SPA/LO writes not (akses.TANPA_CAKUPAN)"
	)
	# the gate camera: a switch for the SPBE roles, off by default; never a BPT owner's or operator's (Abel 2026-12-31)
	for r in peran.TERCAKUP:
		assert "cctv" not in BAWAAN[r], f"{r}: cctv on by default"
		assert boleh_peran("cctv", {r}, {r: frozenset({"cctv"})}) == (r in peran.PERAN_SPBE), f"{r}: cctv switch"
	assert not any("wajah_gagal" in BAWAAN[r] for r in ATUR if r != pantau), "wajah_gagal is on by default for another role"
	assert boleh_peran("dokumen_spbe_ubah", {adm}) and boleh_peran("dokumen_spbe_edit", {adm}), "Admin SPBE lost SPA/LO"
	assert adm not in peran.PERAN_PAKET, "Admin SPBE must never get Paket Max (peran.PERAN_PAKET)"
	# its PT's package opens the Asisten and its voice alone, and only with the switch on (Abel 2026-12-27)
	semua_nyala = {**BAWAAN, adm: frozenset(FITUR)}
	assert {f for f in PERLU_MAX if boleh_peran(f, {adm}, semua_nyala, True)} == ADMIN_IKUT_PAKET, "Admin SPBE on Max"
	assert not any(boleh_peran(f, {adm}, semua_nyala) for f in PERLU_MAX), "Admin SPBE without Max got a Max feature"
	assert not boleh_peran("asisten", {adm}, BAWAAN, True), "Admin SPBE got the Asisten with its switch off"
	assert not boleh_peran("asisten", {peran.OPERATOR_SPBE}, BAWAAN, True), "paket_admin opened another role"
	# ada_salinan: the config set means a copy is connected; unreadable counts as connected (fail closed)
	from bpt.replikasi import konfig_uji

	with konfig_uji(bpt_replikasi_klien=None):
		assert not ada_salinan()
	with konfig_uji(bpt_replikasi_klien={"klien@contoh.invalid": {}}):
		assert ada_salinan()
	asli_konfig = replikasi.konfig
	try:
		replikasi.konfig = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("uji"))
		assert ada_salinan(), "an unreadable config must count as a connected copy"
	finally:
		replikasi.konfig = asli_konfig
	assert BAWAAN[akun.ADMIN] == BAWAAN[peran.PERTAMINA] | {"pengguna_pertamina"}
	assert "pengguna_pertamina" not in BAWAAN[peran.PERTAMINA]

	tabel = "Akses Peran"
	where = {"parent": "Setelan Akses", "parenttype": "Setelan Akses"}
	uji = {k: f"uji-akses-{k}@contoh.invalid" for k in ("pemilik", "max", "dua", "pc", "spbe", "sm")}

	def beri(user, *roles):
		for r in roles:
			frappe.get_doc(
				{
					"doctype": "Has Role",
					"name": frappe.generate_hash(length=10),
					"parent": user,
					"parenttype": "User",
					"parentfield": "roles",
					"role": r,
				}
			).db_insert()
		lupa()  # boleh memoises a user's roles per request

	try:
		# defaults, whatever is stored now: no rows and terisi 0 -> BAWAAN
		frappe.db.delete(tabel, where)
		frappe.db.set_single_value("Setelan Akses", "terisi", 0)
		lupa()
		assert baris() == BAWAAN
		beri(uji["pemilik"], peran.PEMILIK)
		beri(uji["max"], peran.PEMILIK, peran.MAX)
		beri(uji["dua"], peran.PEMILIK, peran.PEMILIK_SPBE)
		beri(uji["pc"], akun_pc.PERAN)
		beri(uji["spbe"], akun_pc.PERAN_SPBE, peran.OPERATOR)  # a PC role next to a real one: the real one counts
		beri(uji["sm"], "System Manager")
		assert not boleh("bpt_live", uji["pemilik"]), "Pro owner: no BPT Live"
		assert boleh("retest", uji["pemilik"])
		assert boleh("bpt_live", uji["max"]), "Max owner: BPT Live"
		assert boleh("pengguna_bengkel", uji["max"]) and not boleh("pengguna_pertamina", uji["max"])
		assert boleh("spbe", uji["dua"]) and boleh("retest", uji["dua"]), "two roles: the union"
		assert not boleh("bpt_live", uji["dua"]), "the union still needs Paket Max"
		assert all(not boleh(f, uji["pc"]) for f in FITUR), "a PC BPT account has nothing"
		assert boleh("retest", uji["spbe"]) and not boleh("bpt_live", uji["spbe"])
		assert all(boleh(f, uji["sm"]) for f in FITUR) and boleh("login", "Administrator")
		assert not boleh("retest", "Guest")

		# stored rows win; junk (unknown feature, unknown role) is ignored, never raised
		def simpan(peran_, fitur):
			frappe.get_doc(
				{
					"doctype": tabel,
					"name": frappe.generate_hash(length=10),
					"parent": "Setelan Akses",
					"parenttype": "Setelan Akses",
					"parentfield": "baris",
					"peran": peran_,
					"fitur": fitur,
				}
			).db_insert()

		simpan(peran.PEMILIK, "retest")
		simpan(peran.PEMILIK, "tidak_ada")
		simpan("Peran Asing", "retest")
		lupa()
		assert baris() == BAWAAN, "rows but terisi 0: still the defaults"
		frappe.db.set_single_value("Setelan Akses", "terisi", 1)
		lupa()
		assert baris()[peran.PEMILIK] == {"retest"}, baris()[peran.PEMILIK]
		assert baris()[peran.OPERATOR] == frozenset() and "Peran Asing" not in baris()
		assert boleh("retest", uji["pemilik"]) and not boleh("dasbor", uji["pemilik"])

		# emptied with terisi 1: everything off, never the defaults (a System Manager may switch all off)
		frappe.db.delete(tabel, where)
		lupa()
		assert all(not f for f in baris().values()) and set(baris()) == set(ATUR), baris()
		# emptied with terisi 0: back to the defaults
		frappe.db.set_single_value("Setelan Akses", "terisi", 0)
		lupa()
		assert baris() == BAWAAN
		# a read that raises falls back to the defaults (boot never fails)
		frappe.db.set_single_value("Setelan Akses", "terisi", 1)
		asli = frappe.get_all
		try:
			frappe.get_all = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("uji"))
			lupa()
			assert baris() == BAWAAN, "a raising read must give BAWAAN"
		finally:
			frappe.get_all = asli
		lupa()

		# pastikan seeds once (terisi 0, no rows) and never overwrites saved rows
		frappe.db.set_single_value("Setelan Akses", "terisi", 0)
		pastikan()
		lupa()
		assert baris() == BAWAAN and frappe.db.get_single_value("Setelan Akses", "terisi", cache=False) == 1
		frappe.db.delete(tabel, {**where, "peran": peran.OPERATOR})
		lupa()
		pastikan()
		lupa()
		assert baris()[peran.OPERATOR] == frozenset(), "pastikan overwrote saved rows"

		_check_simpan(uji, beri)
		_check_terapkan()
		_check_gerbang()
	finally:
		frappe.db.rollback()
		frappe.set_user("Administrator")
		lupa()
		_bersih_cache(_DOCTYPE_DIATUR)  # terapkan cleared caches while its rows existed
		# roles read after the Pro owner lost Paket Max stayed cached past the rollback: asisten._check then failed
		# at _penanya for pemilik.mbd (2026-12-09)
		frappe.clear_cache()
	print("akses._check: ok")


# What Desk granted each ATUR role before Setelan Akses (2026-11-24, `potret()` on bpt.localhost before Task 3's first
# migrate): BACA_PRO/BACA_PERTAMINA from setup.py, the DocType JSON permissions, page, report and icon roles. With
# `BAWAAN`, `terapkan` must give exactly this plus `_BEDA`.
_HARI_INI = {
	peran.PERTAMINA: [
		"dt:Alokasi Tabung:0:read,write,report,export", "dt:Alokasi Tabung:1:read", "dt:Awak SPBE:0:read,report",
		"dt:Dokumen SPBE:0:read,report", "dt:Kendaraan SPBE:0:read,report", "dt:Kunjungan SPBE:0:read,report",
		"dt:Override SPBE:0:read,report", "dt:Perusahaan SPBE:0:read,report", "dt:Plant Floor:0:read,export",
		"dt:Retest Tabung:0:read,report,export,print", "dt:SPBE:0:read,report",
		"dt:Surat Perintah Kerja:0:read,write,create,report,export", "dt:Tabung LPG:0:read,report,print",
		"dt:Transaksi SPBE:0:read,report", "icon:Alokasi", "icon:BPT", "icon:Laporan",
		"page:bpt-live", "page:dasbor-proses", "page:data-kendaraan", "page:kejadian-gate", "report:Rekap Harian", "report:Status Stasiun",
	],
	peran.PERTAMINA_MOR: [
		"dt:Alokasi Tabung:0:read,write,report", "dt:Alokasi Tabung:1:read", "dt:Awak SPBE:0:read,report",
		"dt:Dokumen SPBE:0:read,report", "dt:Kendaraan SPBE:0:read,report", "dt:Kunjungan SPBE:0:read,report",
		"dt:Override SPBE:0:read,report", "dt:Perusahaan SPBE:0:read,report", "dt:Plant Floor:0:read,export",
		"dt:Retest Tabung:0:read,report,export,print", "dt:SPBE:0:read,report",
		"dt:Surat Perintah Kerja:0:read,write,create,report", "dt:Tabung LPG:0:read,report,print",
		"dt:Transaksi SPBE:0:read,report", "icon:Alokasi", "icon:BPT", "icon:Laporan",
		"page:bpt-live", "page:dasbor-proses", "page:data-kendaraan", "page:kejadian-gate", "report:Rekap Harian", "report:Status Stasiun",
	],
	akun.ADMIN: ["dt:Arsip Replikasi:0:read", "dt:Status Replikasi:0:read", "icon:Pengguna", "page:pengguna-pertamina"],
	peran.PEMILIK: [
		"dt:Alokasi Tabung:0:read,report", "dt:Alokasi Tabung:1:read", "dt:Company:0:read,export",
		"dt:Plant Floor:0:read,export", "dt:Retest Tabung:0:read,report,export,print",
		"dt:Surat Perintah Kerja:0:read,report", "dt:Tabung LPG:0:read,report,print", "icon:Alokasi", "icon:Laporan",
		"icon:Pengguna", "page:dasbor-proses", "page:pengguna-bengkel", "report:Rekap Harian", "report:Status Stasiun",
	],
	peran.OPERATOR: [
		"dt:Alokasi Tabung:0:read,report", "dt:Alokasi Tabung:1:read", "dt:Company:0:read,export",
		"dt:Plant Floor:0:read,export", "dt:Retest Tabung:0:read,report,export,print",
		"dt:Tabung LPG:0:read,report,print", "icon:Alokasi", "icon:Laporan", "page:dasbor-proses",
		"report:Rekap Harian", "report:Status Stasiun",
	],
	peran.PEMILIK_SPBE: ["dt:Company:0:read,export", "dt:Plant Floor:0:read,export", "icon:SPBE"],
	peran.OPERATOR_SPBE: ["dt:Company:0:read,export", "dt:Plant Floor:0:read,export", "icon:SPBE"],
	peran.ADMIN_SPBE: [],  # new on 2026-12-22: everything it has is in `_BEDA`
	peran.PEMANTAU_SPBE: [],  # new on 2026-12-30, likewise
}  # fmt: skip
# the one planned difference in Desk's role tables (Abel 2026-11-24): the SPBE roles get Data Kendaraan. The other
# 2026-11-24 changes write no row here: `login` is no Desk grant (akun's gates read it), Admin Pertamina's screen on
# the cloud is `blokir.HALAMAN_MODE`'s, and Pertamina/MOR held Alokasi and SPK write already (`_HARI_INI`); on the
# cloud `alokasi.cek_tulis` and `spk.cek_tulis` decide by `ubah_cloud`
_BEDA = {
	r: ["page:data-kendaraan", "page:kejadian-gate", *(f"dt:{dt}:0:read,report" for dt in ("SPBE", *peran.SPBE_DATA, *peran.SPBE_LAIN))]
	for r in (peran.PEMILIK_SPBE, peran.OPERATOR_SPBE)
}
# SPBE Live (Abel 2026-11-30): its page for Pertamina, its MOR users and the SPBE roles (a page, no DocPerm: it reads
# only the SPBE Plant Floors the user already reads), first in SPBE's sidebar; the SPBE icon for Pertamina's two too
for _r in (peran.PERTAMINA, peran.PERTAMINA_MOR, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE):
	_BEDA[_r] = [*_BEDA.get(_r, ()), "page:spbe-live", "page:laporan-spbe"]
for _r in (peran.PERTAMINA, peran.PERTAMINA_MOR):
	_BEDA[_r].append("icon:SPBE")
# Dokumen SPA/LO (Abel 2026-12-15): its page for the same four roles; its DocTypes were Data Kendaraan's already
for _r in (peran.PERTAMINA, peran.PERTAMINA_MOR, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE):
	_BEDA[_r] += ["page:dokumen-spa-lo", "page:master-spbe"]  # Master SPBE (2026-12-17): the same switch
# Pemilik SPBE manages its SPBE's operators on the owner's Pengguna screen (Abel 2026-12-07)
_BEDA[peran.PEMILIK_SPBE] += ["page:pengguna-bengkel", "icon:Pengguna"]
# the SOP gate flow (2026-12-17): nonconformities, barrier events and the stock book, read under Data Kendaraan
for _r in (peran.PERTAMINA, peran.PERTAMINA_MOR):
	_BEDA[_r] += [f"dt:{dt}:0:read,report" for dt in ("Ketidaksesuaian SPBE", "Event Palang SPBE", *peran.SPBE_LAIN)]
	_BEDA[_r] += ["page:cctv-gate"]  # the gate camera live view (2026-12-20)
	_BEDA[_r] += ["dt:Kunjungan SPBE:1:read", "dt:Kejadian Gate SPBE:1:read"]  # the gate photos, by `cctv`
# Admin SPBE (Abel 2026-12-22): the SPA/LO page's DocTypes, that page and Master SPBE, and the SPBE tile (2026-12-25);
# never Plant Floor, Company or any BPT screen
_BEDA[peran.ADMIN_SPBE] = [
	*(f"dt:{dt}:0:read,report" for dt in ("SPBE", "Dokumen SPBE", "Perusahaan SPBE", "Kendaraan SPBE")),
	"page:dokumen-spa-lo", "page:master-spbe", "icon:SPBE",
]  # fmt: skip
# Pemantau SPBE (2026-12-30; SPBE's whole menu since 2026-12-31): every read right, no write one
_BEDA[peran.PEMANTAU_SPBE] = [
	*(f"dt:{dt}:0:read,report" for dt in ("SPBE", *peran.SPBE_DATA, *peran.SPBE_LAIN)),
	"dt:Kunjungan SPBE:1:read", "dt:Kejadian Gate SPBE:1:read", "dt:Plant Floor:0:read,export",
	"dt:Workstation:0:read,export", "dt:Workstation:1:read", "dt:Workstation Type:0:read,export",
	"dt:Downtime Entry:0:read,report,export", "report:Downtime Analysis", "icon:SPBE",
	*(f"page:{p}" for p in ("pantau-spbe", "data-kendaraan", "kejadian-gate", "spbe-live", "laporan-spbe", "cctv-gate",
		"wajah-gagal", "dokumen-spa-lo", "master-spbe")),
]  # fmt: skip


def _check_terapkan() -> None:
	"""`terapkan` (inside `_check`'s rollback): the defaults give today's grants plus `_BEDA`, a switch moves its role,
	a PERLU_MAX feature gives an owner nothing, a second run changes nothing."""
	harap = {r: sorted(set(_HARI_INI[r]) | set(_BEDA.get(r, ()))) for r in ATUR}
	_tulis(BAWAAN)
	terapkan()
	ada = potret()
	for r in ATUR:
		assert ada[r] == harap[r], (r, "lebih", set(ada[r]) - set(harap[r]), "kurang", set(harap[r]) - set(ada[r]))
	assert _terapkan() == 0, "a second terapkan changed rows"

	# Pertamina's rekap off: off Report Rekap Harian; back on: on again. Nobody else moves.
	_tulis({**BAWAAN, peran.PERTAMINA: BAWAAN[peran.PERTAMINA] - {"rekap"}})
	terapkan()
	ada = potret()
	assert "report:Rekap Harian" not in ada[peran.PERTAMINA], ada[peran.PERTAMINA]
	assert ada[peran.PERTAMINA_MOR] == harap[peran.PERTAMINA_MOR]
	assert "Pertamina" not in frappe.get_all("Has Role", filters={"parent": "Rekap Harian", "parenttype": "Report"}, pluck="role")
	_tulis(BAWAAN)
	terapkan()
	assert "report:Rekap Harian" in potret()[peran.PERTAMINA]

	# a PERLU_MAX feature gives an owner no DocPerm (Paket Max's own grant serves it); Pertamina gets it
	_tulis({**BAWAAN, peran.PERTAMINA: BAWAAN[peran.PERTAMINA] | {"stasiun"}})
	terapkan()
	ada = potret()
	assert not [k for k in ada[peran.PEMILIK] if k.startswith("dt:Workstation:")], ada[peran.PEMILIK]
	assert "dt:Workstation:0:read,export" in ada[peran.PERTAMINA] and "report:Downtime Analysis" in ada[peran.PERTAMINA], ada
	assert "dt:Workstation:1:read" in ada[peran.PERTAMINA], "stasiun on reads the level-1 station fields too"
	# the KUNCI roles' rows are never touched
	assert frappe.db.exists("Custom DocPerm", {"parent": "Workstation", "role": peran.MAX}), "Paket Max lost Workstation"
	_tulis(BAWAAN)
	terapkan()
	assert potret() == harap, "back to the defaults must give today's grants again"
	assert _terapkan() == 0

	# no stock or DO switch for a role without company scope: stored past simpan, still no DocPerm; simpan refuses it
	from bpt.replikasi import konfig_uji

	mor = peran.PERTAMINA_MOR
	_tulis({**BAWAAN, mor: BAWAAN[mor] | {"kirim", "stok"}})
	terapkan()
	bocor = [k for k in potret()[mor] if k.split(":")[1] in {t[0] for f in ("stok", "kirim") for t in DOCTYPE_FITUR[f]}]
	assert not bocor, f"MOR got network-wide stock/DO rows: {bocor}"
	_tulis(BAWAAN)
	terapkan()
	with konfig_uji(bpt_mode="tunggal"):
		assert set(daftar()["terkunci_peran"][mor]) == {"stok", "kirim"}
		for f in ("stok", "kirim"):
			try:
				simpan.__wrapped__(json.dumps({mor: [*sorted(BAWAAN[mor]), f]}))
			except frappe.ValidationError:
				pass
			else:
				raise AssertionError(f"simpan accepted {mor} + {f}")
	lupa()
	assert baris() == BAWAAN, "a refused simpan wrote rows"


def _check_simpan(uji: dict, beri) -> None:
	"""`daftar`/`simpan` (inside `_check`'s rollback): refusals write nothing, a save is read back, the cloud lock."""
	from bpt.replikasi import konfig_uji

	pertamina = "uji-akses-pertamina@contoh.invalid"
	beri(pertamina, peran.PERTAMINA)
	frappe.set_user("Administrator")
	_tulis(BAWAAN)  # start from the defaults (the steps before left BPT User empty)
	sebelum = baris()
	assert sebelum == BAWAAN

	def ditolak(siapa, aktif, galat=frappe.ValidationError, mode="tunggal"):
		with konfig_uji(bpt_mode=mode):
			frappe.set_user(siapa)
			try:
				simpan.__wrapped__(aktif)  # past rate_limit (it keys on a request's IP)
			except galat:
				pass
			else:
				raise AssertionError(f"simpan accepted {siapa} {mode} {aktif[:80]}")
			finally:
				frappe.set_user("Administrator")
		lupa()
		assert baris() == sebelum, f"a refused simpan changed the rows: {aktif[:80]}"

	pt = sorted(sebelum[peran.PERTAMINA])
	ditolak(pertamina, json.dumps({peran.PERTAMINA: pt}), frappe.PermissionError)
	ditolak("Administrator", json.dumps({"System Manager": []}))
	ditolak("Administrator", json.dumps({peran.PERTAMINA: [*pt, "tidak_ada"]}))
	ditolak("Administrator", json.dumps({peran.PERTAMINA: "retest"}))
	ditolak("Administrator", "bukan json")
	ditolak("Administrator", json.dumps({peran.PERTAMINA: pt}), frappe.PermissionError, mode="salinan")

	# Pertamina plus stok, then minus stok: stored and read back, other roles untouched
	with konfig_uji(bpt_mode="tunggal"):
		simpan.__wrapped__(json.dumps({peran.PERTAMINA: [*pt, "stok"]}))
		assert "stok" in daftar()["aktif"][peran.PERTAMINA]
		d = simpan.__wrapped__(json.dumps({peran.PERTAMINA: pt}))
		assert "stok" not in d["aktif"][peran.PERTAMINA], d["aktif"][peran.PERTAMINA]
		d = daftar()
	assert "stok" not in d["aktif"][peran.PERTAMINA]
	assert {r: set(f) for r, f in d["aktif"].items()} == {r: set(f) for r, f in sebelum.items()}
	assert d["terkunci"] == {} and [k for k, _ in d["fitur"]] == list(FITUR) and d["atur"] == list(ATUR)
	assert sum((g[1] for g in GRUP), []) == list(FITUR), "GRUP must list every feature once, in order"
	assert frappe.db.get_single_value("Setelan Akses", "terisi", cache=False) == 1

	# the form is no edit path: a save outside simpan/pastikan is refused
	try:
		frappe.get_doc("Setelan Akses").save()
	except frappe.ValidationError:
		pass
	else:
		raise AssertionError("Setelan Akses saved outside simpan")

	# login off for BPT User: its users' sessions end, a user with another role still allowed keeps them
	operator, dua = "uji-akses-op@contoh.invalid", "uji-akses-op2@contoh.invalid"
	beri(operator, peran.OPERATOR)
	beri(dua, peran.OPERATOR, peran.PEMILIK)
	for u in (operator, dua):
		frappe.db.sql(
			"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values (%s, %s, now(), '{}')",
			(frappe.generate_hash(length=20), u),
		)
	op = sorted(baris()[peran.OPERATOR] - {"login"})
	with konfig_uji(bpt_mode="tunggal"):
		simpan.__wrapped__(json.dumps({peran.OPERATOR: op}))
	sesi = lambda u: frappe.db.count("Sessions", {"user": u})  # noqa: E731
	assert sesi(operator) == 0, "BPT User lost login: its session must end"
	assert sesi(dua) == 1, "an owner keeps login: its session stays"
	# judged per side like the sign-in (`akun._tanpa_login`, final review M3): an owner who also holds Pertamina loses
	# its session when Pertamina's login goes off, since its next request is refused anyway
	campur = "uji-akses-campur@contoh.invalid"
	beri(campur, peran.PERTAMINA, peran.PEMILIK)
	frappe.db.sql(
		"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values (%s, %s, now(), '{}')",
		(frappe.generate_hash(length=20), campur),
	)
	with konfig_uji(bpt_mode="tunggal"):
		simpan.__wrapped__(json.dumps({peran.PERTAMINA: sorted(baris()[peran.PERTAMINA] - {"login"})}))
	assert sesi(campur) == 0, "Pertamina lost login: an owner also holding Pertamina kept its session"
	with konfig_uji(bpt_mode="tunggal"):
		simpan.__wrapped__(json.dumps({peran.PERTAMINA: sorted(baris()[peran.PERTAMINA] | {"login"})}))

	# the cloud with a copy connected (`ada_salinan`): alokasi_ubah / spk_ubah locked, adding them refused, keeping a
	# stored one allowed. Without a copy (on-prem pending) nothing is locked there
	klien = {"bpt_replikasi_klien": {"klien@contoh.invalid": {}}}
	with konfig_uji(bpt_mode="sumber", **klien):
		d = daftar()
		assert d["terkunci"] == {"alokasi_ubah": "diisi di server Pertamina", "spk_ubah": "diisi di server Pertamina"}, d["terkunci"]
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
		assert daftar()["terkunci"] == {}, "no copy connected: Alokasi and SPK are the cloud's to switch"
	sebelum = baris()
	pemilik = sorted(sebelum[peran.PEMILIK])
	assert "alokasi_ubah" not in pemilik and "alokasi_ubah" in sebelum[peran.PERTAMINA]

	# owners and operators never get Alokasi/SPK edits, in any mode (fix round 1): locked, refused, never projected
	for r in peran.TERCAKUP:
		spa = () if r == peran.ADMIN_SPBE else _SPA_TULIS  # an Admin SPBE writes its own SPBE's SPA/LO (Abel 2026-12-22)
		tanpa = {*(_SPBE_TANPA if r in peran.PERAN_SPBE else _CCTV), *(_ADMIN_TANPA if r == peran.ADMIN_SPBE else ())}
		assert set(daftar()["terkunci_peran"][r]) == {"alokasi_ubah", "spk_ubah", *spa, *_PANTAU, *_WAJAH, *tanpa}, r
	# an SPBE role has no stock or DOs, even when the stored rows say on (a PT with a BPT and an SPBE, 2026-12-17)
	for r in peran.PERAN_SPBE:
		assert {"stok", "kirim"} <= set(daftar()["terkunci_peran"][r]) and not {"stok", "kirim"} & BAWAAN[r], r
		for f in ("stok", "kirim"):
			assert not boleh_peran(f, {r, peran.MAX}, {**BAWAAN, r: BAWAAN[r] | {f}}), f"{r} has {f} with a stored row on"
	assert not {"stok", "kirim"} & set(daftar()["terkunci_peran"][peran.PEMILIK]), "an owner of a BPT lost stok or kirim"
	assert boleh_peran("stok", {peran.PEMILIK, peran.PEMILIK_SPBE, peran.MAX}), "an owner of both lost stok"
	# SPA/LO writes: a switch for Pertamina and Admin Pertamina, off by default (Abel 2026-12-31)
	for r in (peran.PERTAMINA, akun.ADMIN):
		assert not _SPA_TULIS & set(daftar()["terkunci_peran"].get(r, {})), r
	with konfig_uji(bpt_mode="tunggal"):
		d = simpan.__wrapped__(json.dumps({peran.PERTAMINA: [*sorted(sebelum[peran.PERTAMINA]), *_SPA_TULIS], peran.OPERATOR_SPBE: [*sorted(sebelum[peran.OPERATOR_SPBE]), "cctv"]}))
	assert _SPA_TULIS <= set(d["aktif"][peran.PERTAMINA]) and "cctv" in d["aktif"][peran.OPERATOR_SPBE], d["aktif"]
	assert "page:cctv-gate" in potret()[peran.OPERATOR_SPBE], "cctv on gave the SPBE User no CCTV Gate page"
	_tulis(sebelum)
	terapkan()
	assert not _SPA_TULIS & set(daftar()["terkunci_peran"].get(peran.PERTAMINA_MOR, {})), "MOR's SPA/LO locked"
	penulis = (peran.PERTAMINA_MOR, peran.ADMIN_SPBE)
	assert _SPA_TULIS <= BAWAAN[peran.PERTAMINA_MOR] and not any(_SPA_TULIS & BAWAAN[r] for r in ATUR if r not in penulis)
	for m in ("tunggal", "sumber"):
		ditolak("Administrator", json.dumps({peran.PEMILIK: [*pemilik, "alokasi_ubah"]}), mode=m)
		ditolak("Administrator", json.dumps({peran.OPERATOR: [*sorted(sebelum[peran.OPERATOR]), "spk_ubah"]}), mode=m)
	_tulis({**sebelum, peran.PEMILIK: sebelum[peran.PEMILIK] | {"spk_ubah", "alokasi_ubah"}})  # past simpan
	terapkan()
	ada = [k for k in potret()[peran.PEMILIK] if k.startswith(("dt:Alokasi Tabung:", "dt:Surat Perintah Kerja:"))]
	assert not [k for k in ada if "write" in k or "create" in k], f"an owner got Alokasi/SPK write: {ada}"
	assert not boleh("spk_ubah", uji["pemilik"]), "boleh gave an owner spk_ubah"
	_tulis(sebelum)
	terapkan()

	# a MOR user's spk_ubah turned off, then on again: refused with a copy connected, accepted without
	mor = peran.PERTAMINA_MOR
	with konfig_uji(bpt_mode="tunggal"):
		simpan.__wrapped__(json.dumps({mor: sorted(sebelum[mor] - {"spk_ubah"})}))
	sebelum = baris()

	def ditolak_salinan(aktif):
		with konfig_uji(**klien):
			ditolak("Administrator", aktif, mode="sumber")

	ditolak_salinan(json.dumps({mor: sorted(sebelum[mor] | {"spk_ubah"})}))
	with konfig_uji(bpt_mode="sumber", **klien):
		simpan.__wrapped__(json.dumps({peran.PERTAMINA: sorted(sebelum[peran.PERTAMINA] - {"rekap"})}))
	lupa()
	assert "alokasi_ubah" in baris()[peran.PERTAMINA] and "rekap" not in baris()[peran.PERTAMINA]
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
		simpan.__wrapped__(json.dumps({mor: sorted(sebelum[mor] | {"spk_ubah"})}))
	lupa()
	assert "spk_ubah" in baris()[mor], "no copy connected: the cloud refused spk_ubah"

	# leak hunt RISK 1: with a copy connected Pertamina's three sign in on the copy only, so their cloud `login` is
	# locked on the screen and turning it on is refused (the sign-in refuses them whatever is stored, akun._tanpa_login)
	with konfig_uji(bpt_mode="sumber", **klien):
		for r in PERTAMINA_SEMUA:
			assert "login" in daftar()["terkunci_peran"][r], f"{r}: login not locked with a copy connected"
		assert "login" not in daftar()["terkunci_peran"].get(peran.PEMILIK, {}), "an owner's login locked"
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
		assert "login" not in daftar()["terkunci_peran"].get(peran.PERTAMINA, {}), "no copy: Pertamina's login locked"
	_tulis({**baris(), peran.PERTAMINA: baris()[peran.PERTAMINA] - {"login"}})
	sebelum = baris()
	ditolak_salinan(json.dumps({peran.PERTAMINA: sorted(sebelum[peran.PERTAMINA] | {"login"})}))
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
		simpan.__wrapped__(json.dumps({peran.PERTAMINA: sorted(sebelum[peran.PERTAMINA] | {"login"})}))
	lupa()
	assert "login" in baris()[peran.PERTAMINA], "no copy connected: the cloud refused Pertamina's login"

	# the defaults per site and the patch (fix round 1): a cloud with a copy connected seeds and keeps BAWAAN_ONPREM
	from bpt.patches import akses_login_pertamina as tambalan

	with konfig_uji(bpt_mode="sumber", **klien):
		assert bawaan() == BAWAAN_ONPREM and daftar()["bawaan"] == {r: _urut(f) for r, f in BAWAAN_ONPREM.items()}
		frappe.db.delete("Akses Peran", {"parent": "Setelan Akses", "parenttype": "Setelan Akses"})
		frappe.db.set_single_value("Setelan Akses", "terisi", 0)
		lupa()
		assert baris() == BAWAAN_ONPREM, "an unseeded cloud with a copy must not let Pertamina in"
		pastikan()
		lupa()
		assert baris() == BAWAAN_ONPREM, "pastikan seeded BAWAAN on a cloud with a copy"
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
		assert bawaan() == BAWAAN
	with konfig_uji(bpt_mode="tunggal", **klien):
		assert bawaan() == BAWAAN, "a copy's config means nothing outside sumber"
	asli = {**BAWAAN_ONPREM, peran.PEMILIK: BAWAAN_ONPREM[peran.PEMILIK] - {"rekap"}}  # a person's choice
	_tulis(asli)
	with konfig_uji(bpt_mode="sumber", **klien):
		tambalan.execute()
		lupa()
		assert baris() == asli, "the patch opened cloud sign-in on a cloud with a copy"
	with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
		tambalan.execute()
		lupa()
		assert baris() == {**BAWAAN, peran.PEMILIK: asli[peran.PEMILIK]}, baris()
		tambalan.execute()  # once more: nothing new
		lupa()
		assert baris() == {**BAWAAN, peran.PEMILIK: asli[peran.PEMILIK]}


def _check_gerbang() -> None:
	"""Task 4 (inside `_check`'s rollback): the switches at request, permission and boot level, as seed_demo's users.
	Global search off while it runs (like peran._check): __global_search is MyISAM, outside the rollback."""
	from bpt import utils

	utils.relax_snapshot_isolation()  # bench execute runs no before_request: MariaDB 11.6+ error 1020 on tabSingles
	cari, frappe.local.conf.disable_global_search = frappe.local.conf.get("disable_global_search"), 1
	try:
		_check_gerbang_isi()
	finally:
		frappe.local.conf.disable_global_search = cari
		frappe.db.sql("delete from `__global_search` where name in %s", [("Uji Akses SPBE", "uji-akses-spbe@contoh.invalid")])


def _check_gerbang_isi() -> None:
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import api, asisten, setup

	smd = next(s for s in setup.SITUS if s["kode"] == "SMD")
	mbd = next(s for s in setup.SITUS if s["kode"] == "MBD")
	tpm = next(s for s in setup.SITUS if s["jenis"] == "SPBE")
	pertamina, operator, op_spbe, pemilik_pro = setup.PERTAMINA_USER, smd["operator"], tpm["operator"], mbd["pemilik"]
	if not frappe.db.exists("User", op_spbe):  # the sample SPBE not seeded: a throwaway SPBE site and operator
		pf = frappe.get_doc(
			{"doctype": "Plant Floor", "floor_name": "Uji Akses SPBE", "company": mbd["company"], "bpt_kode": "UAS",
			 "bpt_jenis": "SPBE", "bpt_mor": "MOR 1"}
		).insert(ignore_permissions=True).name  # fmt: skip
		op_spbe = "uji-akses-spbe@contoh.invalid"
		frappe.get_doc(
			{"doctype": "User", "email": op_spbe, "first_name": "Uji", "send_welcome_email": 0,
			 "roles": [{"role": peran.OPERATOR_SPBE}]}
		).insert(ignore_permissions=True)  # fmt: skip
		peran.atur(op_spbe, mbd["company"], pf)
		print(f"akses: {tpm['pf']} is not seeded: an SPBE User on a throwaway SPBE stands in")
	for u in (pertamina, operator, op_spbe, pemilik_pro):
		assert frappe.db.exists("User", u), f"{u} is missing: run bpt.setup.seed_demo first"

	hook_q, hook_p = frappe.get_hooks("permission_query_conditions"), frappe.get_hooks("has_permission")
	for dt in _FITUR_DT:
		assert "bpt.akses.kondisi" in hook_q.get(dt, []) and "bpt.akses.boleh_doc" in hook_p.get(dt, []), (
			f"{dt}: the Setelan Akses hooks are not loaded: restart bench start, then clear-cache")

	def minta(path, verb="GET", **form):  # peran.saring on a request as Frappe routes it; True = refused
		frappe.local.request = Request(EnvironBuilder(path=path, method=verb).get_environ())
		frappe.local.form_dict = frappe._dict(form)
		try:
			peran.saring()
			return False
		except frappe.PermissionError:
			frappe.clear_messages()
			return True
		finally:
			frappe.local.request = None

	def sebagai(user, aktif=None):  # switches (default BAWAAN), then the session's user with fresh roles
		frappe.set_user("Administrator")
		_tulis(aktif or BAWAAN)
		frappe.clear_cache(user=user)
		lupa()
		frappe.set_user(user)

	def tanpa(r, f):
		return {**BAWAAN, r: BAWAAN[r] - {f}}

	rekap = {"report_name": "Rekap Harian", "filters": "{}"}
	jalur = "/api/method/frappe.desk.query_report.run"
	# Pertamina, rekap off: the report's run refused by saring, and gone from boot (terapkan not run: boot's own pruning)
	sebagai(pertamina)
	assert not minta(jalur, **rekap), "Pertamina's Rekap Harian refused with the defaults"
	assert "Rekap Harian" in peran._boot().user.all_reports, (
		"Rekap Harian not in Pertamina's boot: the next assert proves nothing")
	sebagai(pertamina, tanpa(peran.PERTAMINA, "rekap"))
	assert minta(jalur, **rekap), "Pertamina with rekap off ran Rekap Harian"
	assert minta("/api/method/frappe.desk.query_report.export_query", "POST", **rekap), "export_query past rekap off"
	bi = peran._boot()
	assert "Rekap Harian" not in bi.user.all_reports, "Rekap Harian still in Pertamina's boot"
	assert not any(
		i.get("link_to") == "Rekap Harian" for s in bi.workspace_sidebar_item.values() for i in s.get("items") or []
	), "a sidebar still links Rekap Harian"
	assert not minta("/api/method/bpt.dasbor.data"), "rekap off took Dasbor Proses too"

	# operator.smd, asisten off: tanya refused at the gate and in the method; unduh off: a report export refused
	sebagai(operator)
	assert not minta("/api/method/bpt.asisten.tanya", "POST"), "the SMD operator's Asisten refused with the defaults"
	sebagai(operator, tanpa(peran.OPERATOR, "asisten"))
	assert minta("/api/method/bpt.asisten.tanya", "POST"), "asisten off: tanya passed saring"
	peran.ditolak(asisten._penanya, "asisten off: _penanya")
	assert peran._boot().get("bpt_asisten") is False, "asisten off: boot still mounts the panel"
	# "Halo Perta" (asisten.bundle.js) opens the microphone only on boot's bpt_asisten_suara
	sebagai(operator)
	assert peran._boot().get("bpt_asisten_suara") is True, "the SMD operator may talk by default: no Halo Perta flag"
	sebagai(operator, tanpa(peran.OPERATOR, "suara"))
	assert peran._boot().get("bpt_asisten_suara") is False, "suara off: boot still lets Halo Perta listen"
	sebagai(operator, tanpa(peran.OPERATOR, "unduh"))
	assert minta("/api/method/frappe.desk.query_report.export_query", "POST", **rekap), "unduh off: export passed"
	assert not minta(jalur, **rekap), "unduh off took the report itself"
	# leak hunt RISK 3: the Asisten's download needs unduh too, at the gate and in the method
	assert minta("/api/method/bpt.asisten.unduh", "POST"), "unduh off: the Asisten's download passed saring"
	peran.ditolak(lambda: asisten.unduh("{}", "xlsx"), "unduh off: asisten.unduh")
	# and its report list follows stok/stasiun (in-process, past saring): stok off drops the stock reports
	sebagai(operator)
	frappe.local.cache.pop("bpt_asisten_laporan", None)
	assert "Stock Ledger" in asisten.laporan_boleh().values(), "the SMD operator has no Stock Ledger with the defaults"
	sebagai(operator, tanpa(peran.OPERATOR, "stok"))
	frappe.local.cache.pop("bpt_asisten_laporan", None)
	boleh_lap = set(asisten.laporan_boleh().values())
	assert not boleh_lap & {"Stock Ledger", "Stock Projected Qty"}, f"stok off: the Asisten offers {boleh_lap}"
	sebagai(operator, tanpa(peran.OPERATOR, "stasiun"))
	frappe.local.cache.pop("bpt_asisten_laporan", None)
	assert "Downtime Analysis" not in asisten.laporan_boleh().values(), "stasiun off: the Asisten offers Downtime Analysis"
	frappe.local.cache.pop("bpt_asisten_laporan", None)

	# final review I1: the SPBE roles and a Pro BPT owner keep their exports and prints at the defaults
	sebagai(op_spbe)
	assert not minta("/api/method/frappe.desk.reportview.export_query", "POST", doctype="Plant Floor"), (
		"an SPBE User's list export refused at the defaults")
	wajib("unduh")  # cetak.pdf / _banyak / laporan's first line

	# operator.smd, stok off: Paket Max's own DocPerm still reads Stock Entry, the hooks hide it
	se = frappe.get_all("Stock Entry", filters={"company": smd["company"]}, pluck="name", limit=1)
	assert se, f"no Stock Entry at {smd['company']}: run bpt.setup.seed_demo (and the stock closing) first"
	sebagai(operator)
	assert frappe.get_list("Stock Entry", pluck="name"), "the SMD operator lists no Stock Entry with the defaults"
	assert "Stock Entry" in peran._boot().user.can_read, "the SMD operator's boot can't read Stock Entry with the defaults"
	assert peran.boleh("Stock Entry", "read", doc=se[0]), "the SMD operator can't read its Stock Entry with the defaults"
	sebagai(operator, tanpa(peran.OPERATOR, "stok"))
	assert frappe.get_list("Stock Entry", pluck="name") == [], "stok off: the operator still lists Stock Entry"
	assert not frappe.has_permission("Stock Entry", "read", doc=se[0]), "stok off: one SMD Stock Entry still readable"
	frappe.clear_messages()
	assert frappe.get_list("Delivery Note", pluck="name", limit=1), "stok off took the DOs (kirim) too"
	boot = peran._boot()
	stok = boot.workspace_sidebar_item.get("stock") or {}
	assert not any(i.get("link_to") == "Stock Entry" for i in stok.get("items") or []), "stok off: Stock Entry in a sidebar"
	# its typed list URL showed a blank page while Desk still listed it as readable (2026-12-01)
	assert "Stock Entry" not in boot.user.can_read, "stok off: Stock Entry still in boot can_read"
	assert "Delivery Note" in boot.user.can_read, "stok off took the DOs from boot can_read"

	# a DocType two features read follows either (review 2026-11-24): stok off, kirim on, the DO's own Item and
	# Warehouse stay readable; retest off, kirim on, its cylinders too (hook level: the operator keeps its DocPerms here)
	frappe.set_user("Administrator")
	dn = frappe.get_all("Delivery Note", filters={"company": smd["company"], "docstatus": 1}, pluck="name", limit=1)
	assert dn, f"no submitted DO at {smd['company']}: run bpt.setup.seed_demo first"
	baris = frappe.get_all("Delivery Note Item", filters={"parent": dn[0]}, fields=["item_code", "warehouse"], limit=1)[0]
	sebagai(operator, tanpa(peran.OPERATOR, "stok"))
	assert peran.boleh("Item", "read", doc=baris.item_code), "stok off, kirim on: the DO's Item unreadable"
	assert baris.warehouse in frappe.get_list("Warehouse", pluck="name"), "stok off, kirim on: the DO's gudang not listed"
	assert peran.boleh("Warehouse", "read", doc=baris.warehouse), "stok off, kirim on: the DO's gudang unreadable"
	sebagai(operator, {**BAWAAN, peran.OPERATOR: BAWAAN[peran.OPERATOR] - {"stok", "kirim"}})
	assert not frappe.get_list("Item", pluck="name", limit=1), "stok and kirim off: Item still listed"
	sebagai(operator, tanpa(peran.OPERATOR, "retest"))
	assert frappe.get_list("Tabung LPG", pluck="name", limit=1), "retest off, kirim on: no Tabung LPG for the DO"
	assert not frappe.get_list("Retest Tabung", pluck="name", limit=1), "retest off: Retest Tabung still listed"
	sebagai(operator, {**BAWAAN, peran.OPERATOR: BAWAAN[peran.OPERATOR] - {"retest", "kirim"}})
	assert not frappe.get_list("Tabung LPG", pluck="name", limit=1), "retest and kirim off: Tabung LPG still listed"

	# the same after terapkan (fix round 2): BPT User with retest off and kirim on keeps its Tabung LPG DocPerm, so a
	# Max operator's DO still finds its own cylinders; Retest Tabung goes
	from bpt import pengiriman

	sebagai(operator, tanpa(peran.OPERATOR, "retest"))
	frappe.set_user("Administrator")
	terapkan()
	ada = potret()[peran.OPERATOR]
	assert "dt:Tabung LPG:0:read,report,print" in ada, f"retest off, kirim on: BPT User lost Tabung LPG: {ada}"
	assert not [k for k in ada if k.startswith("dt:Retest Tabung:")], f"retest off: BPT User kept Retest Tabung: {ada}"
	frappe.clear_cache(user=operator)
	frappe.set_user(operator)
	assert frappe.has_permission("Tabung LPG", "read"), "retest off, kirim on: the Max operator can't read Tabung LPG"
	milik = set(frappe.get_list("Tabung LPG", pluck="bpt_terakhir", distinct=True))
	assert milik == {smd["pf"]}, f"retest off, kirim on: the operator's cylinders are {milik}"
	assert pengiriman.isi(3, smd["company"]), "retest off, kirim on: pengiriman.isi finds no cylinder for the DO"
	sebagai(operator)
	frappe.set_user("Administrator")
	terapkan()
	assert "dt:Tabung LPG:0:read,report,print" in potret()[peran.OPERATOR]

	# SPBE User with retest on (and projected): its scope reads no BPT's retests (Review Focus 4)
	sebagai(op_spbe, {**BAWAAN, peran.OPERATOR_SPBE: BAWAAN[peran.OPERATOR_SPBE] | {"retest"}})
	frappe.set_user("Administrator")
	terapkan()
	frappe.clear_cache(user=op_spbe)
	frappe.set_user(op_spbe)
	assert frappe.get_list("Retest Tabung", pluck="name", limit=5) == [], "an SPBE User with retest on lists BPT retests"

	# a Pemilik BPT of a Pro company (no Paket Max) with bpt_live on: no BPT Live in boot, twin_snapshot refused
	frappe.set_user("Administrator")
	_tulis(BAWAAN)
	terapkan()
	assert "bpt_live" in BAWAAN[peran.PEMILIK]
	frappe.db.delete("Has Role", {"parent": pemilik_pro, "parenttype": "User", "role": peran.MAX})
	sebagai(pemilik_pro)
	assert "bpt-live" not in peran._boot().page_info, "a Pro owner got BPT Live in boot"
	peran.ditolak(lambda: api.twin_snapshot(mbd["pf"]), "a Pro owner's twin_snapshot")
	peran.ditolak(api.peta, "a Pro owner's peta")
	assert minta("/api/method/bpt.api.twin_snapshot", plant_floor=mbd["pf"]), "a Pro owner's twin_snapshot passed saring"
	assert not minta("/api/method/frappe.desk.reportview.export_query", "POST", doctype="Retest Tabung"), (
		"a Pro owner's Retest Tabung export refused at the defaults")
	assert not minta("/api/method/frappe.desk.query_report.export_query", "POST", **rekap), (
		"a Pro owner's Rekap Harian export refused at the defaults")

	# boot never fails: Setelan Akses rows gone, broken ones stored
	frappe.set_user("Administrator")
	where = {"parent": "Setelan Akses", "parenttype": "Setelan Akses"}
	frappe.db.delete("Akses Peran", where)
	for r, f in (("Peran Asing", "bpt_live"), (peran.PEMILIK, "tidak_ada"), ("", "")):
		frappe.get_doc(
			{"doctype": "Akses Peran", "name": frappe.generate_hash(length=10), **where, "parentfield": "baris",
			 "peran": r, "fitur": f}
		).db_insert()  # fmt: skip
	frappe.db.set_single_value("Setelan Akses", "terisi", 1)
	demo = (pertamina, operator, op_spbe, pemilik_pro, smd["pemilik"], mbd["operator"])
	for u in demo:
		frappe.clear_cache(user=u)
		lupa()
		frappe.set_user(u)
		bi = peran._boot()
		assert isinstance(bi, dict) and "bpt-live" not in bi.page_info, f"{u}: everything off, BPT Live still in boot"

	# akses itself raising: pangkas is skipped (navigation only), the normal sidebars stay, never _boot_tertutup;
	# kondisi and boleh_doc answer from BAWAAN
	sebagai(operator)
	biasa = set(peran._boot().workspace_sidebar_item)
	assert {"bpt", "stock"} <= biasa, f"the SMD operator's sidebars: {biasa}"
	modul = __import__(__name__, fromlist=["_lolos"])
	asli = modul._lolos
	try:
		modul._lolos = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("uji"))
		assert set(peran._boot().workspace_sidebar_item) == biasa, "a pangkas error changed the operator's sidebars"
		assert kondisi(operator, "Stock Entry") == "", "on error the BAWAAN answer (stok on for a Max operator)"
		assert boleh_doc(frappe._dict(doctype="Stock Entry"), "read", operator) is True
		assert kondisi(pertamina, "Stock Entry") == "1=0", "on error Pertamina (no stok in BAWAAN) must stay refused"
	finally:
		modul._lolos = asli
		frappe.set_user("Administrator")
	lupa()
