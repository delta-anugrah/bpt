"""Setelan Akses: which features each role has, switched from Desk (Abel 2026-11-24).

A feature is a screen or a right (`FITUR`); a role's switches are stored as rows of the Single DocType Setelan Akses
(`Akses Peran`: one row = one feature on for one role). `BAWAAN` is what every role has today, so a site with no rows,
or with the DocType not migrated yet, behaves exactly as before. Only the seven `ATUR` roles can be changed; the four
`KUNCI` roles are shown locked. The data boundary (own site, own MOR, own companies), the Developer menu, Administrator
and the OTP are never switches. `boleh` is the one question the rest of the app asks.
"""

import json

import frappe
from frappe.rate_limiter import rate_limit

from bpt import akun_pc, peran, replikasi
from bpt.replikasi import akun

# key -> label of the screen's rows, in screen order
FITUR = {
	"login": "Boleh login cloud",
	"bpt_live": "BPT Live (peta + 3D)",
	"asisten": "Asisten BPT (chat)",
	"suara": "Suara Asisten",
	"beranda": "Beranda BPT",
	"retest": "Retest Tabung & Tabung LPG",
	"stasiun": "Stasiun & Downtime BPT",
	"stok": "Stok, Barang, Gudang",
	"kirim": "DO & Pelanggan",
	"dasbor": "Dasbor Proses",
	"rekap": "Rekap Harian",
	"status_stasiun": "Status Stasiun",
	"unduh": "Unduh Excel/PDF",
	"alokasi_lihat": "Lihat Alokasi",
	"alokasi_ubah": "Ubah Alokasi",
	"spk_lihat": "Lihat SPK",
	"spk_ubah": "Upload / batal SPK",
	"spbe": "SPBE + stasiunnya",
	"data_kendaraan": "Data Kendaraan",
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
)
PC = (akun_pc.PERAN, akun_pc.PERAN_SPBE)
KUNCI = ("System Manager", peran.MAX, *PC)

# a TERCAKUP role counts these only when the user also holds Paket Max; Pertamina's roles need no package.
# `spbe` is not here: the SPBE Plant Floor is on for Pro too (its stations stay Max through Paket Max's own grant).
PERLU_MAX = frozenset({"bpt_live", "asisten", "suara", "beranda", "stasiun", "stok", "kirim"})

# Defaults = what each role reaches today (CLAUDE.md "Packages", peran.py, setup.BACA*, page/report/icon roles), plus
# Abel's 2026-11-24 changes: `login` off for the three Pertamina roles (the cloud refuses them; they sign in on the
# copy), Admin Pertamina = Pertamina + `pengguna_pertamina`, Pertamina without it, `data_kendaraan` for the SPBE roles.
_PROSES = {"retest", "dasbor", "rekap", "status_stasiun", "unduh", "alokasi_lihat"}  # every BPT role, any package
_MAKS = PERLU_MAX  # Max beside a BPT role
# Pertamina: BPT Live, Asisten (+ voice), the records and reports, Alokasi and SPK (edits too: it fills them on the
# copy), Data Kendaraan. No Beranda, stations, stock, DOs or SPBE sidebar (peran.boot drops it for Pertamina).
_PERTAMINA = {
	"bpt_live", "asisten", "suara", "retest", "dasbor", "rekap", "status_stasiun", "unduh",
	"alokasi_lihat", "alokasi_ubah", "spk_lihat", "spk_ubah", "data_kendaraan",
}  # fmt: skip
# an SPBE role: its Plant Floor and (Max) stations, plus the Stock sidebar and DOs that Paket Max's BACA grants an
# SPBE-only Max user today (no BPT Live, Beranda, Asisten, retests, reports or Alokasi: peran.md, SPBE roles)
_SPBE = {"login", "spbe", "data_kendaraan", "stasiun", "stok", "kirim"}
BAWAAN: dict[str, frozenset[str]] = {
	# login off; the region's rows only, but the same screens and edits (Alokasi, SPK) as Pertamina
	peran.PERTAMINA: frozenset(_PERTAMINA),
	peran.PERTAMINA_MOR: frozenset(_PERTAMINA),
	akun.ADMIN: frozenset(_PERTAMINA | {"pengguna_pertamina"}),
	# owner: operator's screens, plus its own SPK (read only) and its operators' accounts (page pengguna-bengkel)
	peran.PEMILIK: frozenset({"login", "spk_lihat", "pengguna_bengkel"} | _PROSES | _MAKS),
	# operator: its own site's screens; no SPK (no DocPerm), Alokasi read of its BPT's row only, no accounts screen
	peran.OPERATOR: frozenset({"login"} | _PROSES | _MAKS),
	peran.PEMILIK_SPBE: frozenset(_SPBE),
	peran.OPERATOR_SPBE: frozenset(_SPBE),
}

# the screen's row groups, every FITUR key once, in FITUR's order
GRUP = (
	("Akun", ["login"]),
	("BPT Live & Asisten", ["bpt_live", "asisten", "suara", "beranda"]),
	("Data BPT", ["retest", "stasiun", "stok", "kirim"]),
	("Laporan", ["dasbor", "rekap", "status_stasiun", "unduh"]),
	("Alokasi & SPK", ["alokasi_lihat", "alokasi_ubah", "spk_lihat", "spk_ubah"]),
	("SPBE", ["spbe", "data_kendaraan"]),
	("Kelola akun", ["pengguna_bengkel", "pengguna_pertamina"]),
)
# On the cloud the copy owns Alokasi and SPK and pushes them every minute: a cloud edit would be overwritten silently
# (Abel 2026-11-24), so these switches cannot be turned on there.
TERKUNCI_SUMBER = {"alokasi_ubah": "diisi di on-prem", "spk_ubah": "diisi di on-prem"}
MODE = ("tunggal", "sumber")  # the copy's roles are managed on the copy's own Pengguna screen

_CACHE = "bpt_akses_baris"
_PERAN = "bpt_akses_peran"  # user -> own Has Role rows, per request (boleh is asked many times per request)


def lupa() -> None:
	"""Drop this request's cached rows and roles (after a save, and in checks)."""
	setattr(frappe.local, _CACHE, None)
	setattr(frappe.local, _PERAN, None)


def _terisi() -> bool:
	"""Has Setelan Akses been seeded or saved? Before that the rows mean nothing and `BAWAAN` holds."""
	return bool(frappe.db.get_single_value("Setelan Akses", "terisi", cache=False))


def baris() -> dict[str, frozenset[str]]:
	"""Role -> features on. The stored rows once `terisi`, else `BAWAAN` (not yet seeded, DocType missing, or any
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
			hasil = BAWAAN
	except Exception:
		hasil = BAWAAN
	setattr(frappe.local, _CACHE, hasil)
	return hasil


def peran_boleh(peran_: str, fitur: str) -> bool:
	return fitur in baris().get(peran_, frozenset())


def boleh(fitur: str, user: str | None = None) -> bool:
	"""May `user` (default: the session's) use `fitur`? The union over its own Has Role rows in `ATUR`; for an owner or
	operator role a `PERLU_MAX` feature also needs Paket Max. Roles come from the Has Role rows, never
	`frappe.get_roles` (Administrator holds them all)."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	memo = getattr(frappe.local, _PERAN, None)
	if memo is None:
		memo = {}
		setattr(frappe.local, _PERAN, memo)
	if user not in memo:
		memo[user] = frozenset(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role"))
	roles = memo[user]
	if "System Manager" in roles:
		return True
	if not roles & set(ATUR):  # a PC account (or nobody) has no features, whatever else it holds
		return False
	max_ = peran.MAX in roles
	return any(
		peran_boleh(r, fitur) and (max_ or r not in peran.TERCAKUP or fitur not in PERLU_MAX)
		for r in roles & set(ATUR)
	)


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
	"""Once, while Setelan Akses is not `terisi`: seed `BAWAAN` when there are no rows (rows already there are kept),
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
		_tulis(BAWAAN)


def terapkan() -> None:
	"""Apply the switches to Desk's own permissions (DocPerms, pages, icons). Filled in Task 3."""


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


def terkunci() -> dict[str, str]:
	"""Feature -> why it cannot be turned on in this mode."""
	return dict(TERKUNCI_SUMBER) if replikasi.mode() == "sumber" else {}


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
		"bawaan": {r: _urut(f) for r, f in BAWAAN.items()},
		"perlu_max": _urut(PERLU_MAX),
		"terkunci": terkunci(),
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
	drop the boot of every affected user and end the sessions of users who lost `login` through every role."""
	_jaga("akses-simpan")
	baru = _baca(aktif)
	lama = baris()
	kunci = terkunci()
	for r, f in baru.items():
		tambah = (f - lama.get(r, frozenset())) & set(kunci)
		if tambah:
			frappe.throw(f"{FITUR[sorted(tambah)[0]]}: {kunci[sorted(tambah)[0]]}.")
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
		keluar = [u for u in calon if u not in ("Administrator", "Guest") and not boleh("login", u)]
		if keluar:
			akun._akhiri_sesi(keluar)  # not frappe.sessions.clear_sessions: its delete_session commits mid-request
	akun.audit("akses-simpan", "Setelan Akses", berubah=berubah, sesi_diakhiri=len(keluar))
	return daftar()


def _check() -> None:
	"""Rolled back. The tables, `baris` (defaults, ignored junk), `boleh` (package, union, PC accounts)."""
	assert len(FITUR) == 21, len(FITUR)
	assert not set(ATUR) & set(KUNCI), "ATUR and KUNCI must be disjoint"
	assert set(BAWAAN) == set(ATUR), "BAWAAN holds exactly the ATUR roles"
	for r, f in BAWAAN.items():
		assert f <= set(FITUR), (r, f - set(FITUR))
	assert PERLU_MAX <= set(FITUR)
	for r in (peran.PERTAMINA, peran.PERTAMINA_MOR, akun.ADMIN):
		assert "login" not in BAWAAN[r], r  # the cloud refuses them today
	for r in (peran.PEMILIK, peran.OPERATOR, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE):
		assert "login" in BAWAAN[r], r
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
	finally:
		frappe.db.rollback()
		frappe.set_user("Administrator")
		lupa()
	print("akses._check: ok")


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

	# the cloud: alokasi_ubah / spk_ubah locked, adding them refused, keeping a stored one allowed
	with konfig_uji(bpt_mode="sumber"):
		d = daftar()
		assert d["terkunci"] == {"alokasi_ubah": "diisi di on-prem", "spk_ubah": "diisi di on-prem"}, d["terkunci"]
	sebelum = baris()
	pemilik = sorted(sebelum[peran.PEMILIK])
	assert "alokasi_ubah" not in pemilik and "alokasi_ubah" in sebelum[peran.PERTAMINA]
	ditolak("Administrator", json.dumps({peran.PEMILIK: [*pemilik, "alokasi_ubah"]}), mode="sumber")
	ditolak("Administrator", json.dumps({peran.PEMILIK: [*pemilik, "spk_ubah"]}), mode="sumber")
	with konfig_uji(bpt_mode="sumber"):
		simpan.__wrapped__(json.dumps({peran.PERTAMINA: sorted(sebelum[peran.PERTAMINA] - {"rekap"})}))
	lupa()
	assert "alokasi_ubah" in baris()[peran.PERTAMINA] and "rekap" not in baris()[peran.PERTAMINA]
