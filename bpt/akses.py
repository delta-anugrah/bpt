"""Setelan Akses: which features each role has, switched from Desk (Abel 2026-11-24).

A feature is a screen or a right (`FITUR`); a role's switches are stored as rows of the Single DocType Setelan Akses
(`Akses Peran`: one row = one feature on for one role). `BAWAAN` is what every role has today, so a site with no rows,
or with the DocType not migrated yet, behaves exactly as before. Only the seven `ATUR` roles can be changed; the four
`KUNCI` roles are shown locked. The data boundary (own site, own MOR, own companies), the Developer menu, Administrator
and the OTP are never switches. `boleh` is the one question the rest of the app asks.
"""

import frappe

from bpt import akun_pc, peran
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
_MAKS = {"bpt_live", "asisten", "suara", "beranda", "stasiun", "stok", "kirim"}  # Max beside a BPT role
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

_CACHE = "bpt_akses_baris"


def lupa() -> None:
	"""Drop this request's cached rows (after a save, and in checks)."""
	setattr(frappe.local, _CACHE, None)


def baris() -> dict[str, frozenset[str]]:
	"""Role -> features on. The stored rows, else `BAWAAN` (no rows, DocType missing, or any error: boot never fails).
	Rows for an unknown role or feature are ignored; once any row exists a role with none is all off."""
	ada = getattr(frappe.local, _CACHE, None)
	if ada is not None:
		return ada
	try:
		rows = frappe.get_all(
			"Akses Peran",
			filters={"parent": "Setelan Akses", "parenttype": "Setelan Akses"},
			fields=["peran", "fitur"],
		)
		if rows:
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
	roles = set(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role"))
	if "System Manager" in roles:
		return True
	if not roles & set(ATUR):  # a PC account (or nobody) has no features, whatever else it holds
		return False
	max_ = peran.MAX in roles
	return any(
		peran_boleh(r, fitur) and (max_ or r not in peran.TERCAKUP or fitur not in PERLU_MAX)
		for r in roles & set(ATUR)
	)


def pastikan() -> None:
	"""Seed `BAWAAN` once, when Setelan Akses has no rows. Never touches rows a person saved."""
	if not frappe.db.table_exists("Akses Peran"):
		return
	if frappe.db.count("Akses Peran", {"parent": "Setelan Akses", "parenttype": "Setelan Akses"}):
		return
	doc = frappe.get_doc("Setelan Akses")
	for r in ATUR:
		for f in FITUR:
			if f in BAWAAN[r]:
				doc.append("baris", {"peran": r, "fitur": f})
	doc.flags.ignore_permissions = True
	doc.save()
	lupa()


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

	try:
		# defaults, whatever is stored now: no rows -> BAWAAN
		frappe.db.delete(tabel, where)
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
		assert baris()[peran.PEMILIK] == {"retest"}, baris()[peran.PEMILIK]
		assert baris()[peran.OPERATOR] == frozenset() and "Peran Asing" not in baris()
		assert boleh("retest", uji["pemilik"]) and not boleh("dasbor", uji["pemilik"])

		# emptied again: back to the defaults
		frappe.db.delete(tabel, where)
		lupa()
		assert baris() == BAWAAN
	finally:
		frappe.db.rollback()
		lupa()
	print("akses._check: ok")
