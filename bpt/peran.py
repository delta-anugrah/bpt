"""Who sees which site (Jesse 2026-10-20). Six roles, plus Paket Max (`MAX`) for owners and operators on the Max package:

- Pertamina reads every BPT: retests, cylinders, BPT Live, Laporan and Asisten. No stock, DOs or customers, and no
  station or downtime screens (it has no DocPerms for them, see setup.ensure_setup; BPT Live reads stations through
  the BPT).
- Pertamina MOR reads the same, for the sites of one MOR (Pertamina's 8 regions; User.bpt_mor, Plant Floor.bpt_mor).
- Pemilik BPT (an owner) reads everything of its companies' BPT sites, like BPT User (Pemilik SPBE the SPBE sites; an owner
  of one PT's two sites holds both roles). An owner may hold several companies (a BPT and an SPBE are usually two PTs, Jesse
  2026-10-30) and reads the union of their scopes.
- BPT User (an operator) reads one site.
- Pemilik SPBE and SPBE User: the same for an SPBE (Jesse 2026-10-30). An owner of a BPT and an SPBE holds both owner
  roles and reads the union. Without a BPT role (`PERAN_BPT`) there is no BPT screen, Paket Max or not: no BPT icon,
  sidebar, BPT Live, Beranda or Asisten (`boot`, asisten), no Retest Tabung or Tabung LPG. Their sidebar is SPBE's.
- Admin SPBE (Abel 2026-12-22): one SPBE site's own admin, scoped like SPBE User, never Paket Max (`PERAN_PAKET`). It
  writes its own SPBE's Master SPBE rows and SPA/LO and nothing else; its SPBE sidebar keeps those pages only.
- Pemantau SPBE (Abel 2026-12-30; our internal developers' role, so SPBE's whole menu since 2026-12-31): reads the SPBE
  sites our team picked (`atur_pantau`: Plant Floor and station permissions, no company, no package, no writes). Not in
  `PERAN_SPBE`: it is no account of the site it watches.

A site is a Plant Floor with a code (`LOKASI`), one per company: a BPT or an SPBE (Plant Floor.bpt_jenis). Scope covers
every site; BPT-only screens (BPT Live, the map, Alokasi, Laporan) filter on `BPT`.

Scope is plain Frappe User Permissions, written only here. One Company permission per owner or operator is not
enough: Frappe filters on a document's own Link fields only, and Retest Tabung and Tabung LPG link a Plant Floor,
Downtime Entry a Workstation, the stock reports a Warehouse. So `atur` writes all four (Company, the company's root
Warehouse, its sites' Plant Floors, their Workstations) in one `_tulis`, and Frappe's own filtering then covers lists,
forms, link search, get_list, number cards and the query reports' rows. Pertamina gets none, which in Frappe means
every row. Only users with a `TERCAKUP` role are scoped: a Company permission alone gives nothing.

A user with a `TERCAKUP` role or Paket Max and no Company or no Plant Floor permission sees every BPT (Frappe's default):
`saring` refuses them (fail closed) and `_check` lists them. Set one up:
`bench --site bpt.localhost execute bpt.peran.atur --kwargs "{'user': '…', 'company': '…'}"`, or add a Company User
Permission in Desk, before or after the role: the rest follows (`sinkron`), editing it moves the rest, and removing it (or
the role) takes the rest away.
"""

import json
import re

import frappe

from bpt import stok

PERTAMINA = "Pertamina"
PERTAMINA_MOR = "Pertamina MOR"
PEMILIK = "Pemilik BPT"
OPERATOR = "BPT User"
# an SPBE's owner and operator (Jesse 2026-10-30): scoped like a BPT's, on the SPBE sidebar, no BPT screen
PEMILIK_SPBE = "Pemilik SPBE"
OPERATOR_SPBE = "SPBE User"
# one SPBE's own admin (Abel 2026-12-22, design 2026-12-22-admin-spbe): scoped to one SPBE site like SPBE User, writes
# its own SPBE's Master SPBE rows and SPA/LO only (master_spbe.boleh_tulis, dokumen_spbe._boleh_tulis); never Paket Max,
# never made by an owner (akun_pemilik), cloud only (akun.PERAN_CLOUD)
ADMIN_SPBE = "Admin SPBE"
# watches the SPBEs our team picked (Abel 2026-12-30, design 2026-12-30-pantau-spbe): `atur_pantau`, never in TERCAKUP
PEMANTAU_SPBE = "Pemantau SPBE"
# owners and operators of a company on the Max package (Company.bpt_paket; blank counts as Max): BPT Live, Asisten PERTA PAS,
# stations, downtime, stock and DOs. Pro keeps retests, cylinders and Laporan (Jesse 2026-10-22). Given only by `atur`.
MAX = "Paket Max"
# "Perusahaan (Paket)" and the demo switches live in the Developer sidebar since 2026-11-19 (System Manager only, by mode:
# `blokir.DEVELOPER_MODE`), no longer in the BPT and System sidebars
DIATUR = ("Company", "Warehouse", "Plant Floor", "Workstation")  # the User Permissions this module owns
TERCAKUP = (PEMILIK, OPERATOR, PEMILIK_SPBE, OPERATOR_SPBE, ADMIN_SPBE)  # the roles `atur` scopes by company
# the roles a company's package applies to (Paket Max): an Admin SPBE alone never gets it, so no stations or DOs
PERAN_PAKET = (PEMILIK, OPERATOR, PEMILIK_SPBE, OPERATOR_SPBE)
PERAN_GUDANG = (PEMILIK, OPERATOR)  # the roles that get the company's root Warehouse permission (an SPBE has no gudang)
PEMILIK_SEMUA = (PEMILIK, PEMILIK_SPBE)  # owners read the union of their companies' sites; operators keep their site(s)
# the roles with BPT screens. Paket Max alone (an SPBE-only owner or operator) is no BPT's: no BPT Live, Beranda, BPT
# icon or Asisten, though their pages and icon take Max (Phase 2, 2026-10-30)
PERAN_BPT = (PEMILIK, OPERATOR, PERTAMINA, PERTAMINA_MOR)
PERAN_SPBE = (PEMILIK_SPBE, OPERATOR_SPBE, ADMIN_SPBE)  # SPBE-site roles: scope (`lingkup_spbe`), no stock or DOs
# the SPBE icon and the whole SPBE sidebar; anyone else (Pertamina's, an Admin SPBE) keeps only its pages' items (`boot`)
PERAN_SPBE_SIDEBAR = (PEMILIK_SPBE, OPERATOR_SPBE, PEMANTAU_SPBE)
# every site, BPT or SPBE (scope), and a BPT only (BPT Live, the map, Alokasi, Laporan). Plant Floor.bpt_jenis, 2026-10-30
LOKASI = {"bpt_kode": ("is", "set")}
BPT = LOKASI | {"bpt_jenis": "BPT"}
# Pertamina's Marketing Operation Regions (Jesse 2026-10-20)
MOR = {
	1: "Sumatera Bagian Utara", 2: "Sumatera Bagian Selatan", 3: "DKI Jakarta, Jawa Barat, Banten",
	4: "Jawa Tengah, DI Yogyakarta", 5: "Jawa Timur, Bali, Nusa Tenggara", 6: "Kalimantan", 7: "Sulawesi", 8: "Maluku, Papua",
}
MOR_OPSI = "\n" + "\n".join(f"MOR {n}" for n in MOR)


def bpt_dari(company: str) -> list[str]:
	return frappe.get_all("Plant Floor", filters=BPT | {"company": company}, pluck="name", order_by="creation")


def atur(user: str, company: str | list, plant_floor: str | list | None = None):
	"""Scope `user` to `company` (one or several): an owner (`PEMILIK_SEMUA`) to the sites of those and of the companies it
	already holds that match its owner roles' kind (Pemilik BPT the BPTs, Pemilik SPBE the SPBEs; both roles, both; leak
	hunt 2026-12-17), so a one-company call (seed_demo, deploy/droplet/akun_demo.py, the CLI) never drops its other PT; an
	operator to the given site(s) (an empty list is none, never all: fix round 2 I5), else (`plant_floor` None) every site
	of the companies. An account an owner created stays that company's (leak hunt H1). Idempotent: one `_tulis` drops what
	no longer applies. Paket Max if any of the companies isn't Pro (one tier per owner, Jesse 2026-10-30)."""
	from bpt.replikasi import akun

	diminta = [company] if isinstance(company, str) else list(company)
	dibuat = akun.dibuat_pemilik(user)
	if dibuat and set(diminta) != {dibuat}:  # an account an owner created stays that company's (leak hunt H1)
		frappe.throw(akun.TIDAK, frappe.PermissionError)
	pemilik = not dibuat and set(PEMILIK_SEMUA) & set(frappe.get_roles(user))
	lama = frappe.get_all("User Permission", filters={"user": user, "allow": "Company"}, pluck="for_value") if pemilik else []
	perusahaan = frappe.get_all("Company", filters={"name": ("in", diminta + lama)}, fields=["name", "bpt_paket"], order_by="creation")
	companies = [c.name for c in perusahaan]
	if hilang := set(diminta) - set(companies):
		frappe.throw(f"Perusahaan {', '.join(sorted(hilang))} tidak ada.")
	if plant_floor is None:
		sites = frappe.get_all("Plant Floor", filters=LOKASI | {"company": ("in", companies)}, fields=["name", "bpt_jenis"], order_by="creation")
		if pemilik:
			# an owner reads the sites of its roles' kind (leak hunt 2026-12-17): Pemilik BPT the BPTs (blank counts as BPT),
			# Pemilik SPBE the SPBEs; both roles, both kinds. Operators and the rest keep every site of the company
			roles = set(frappe.get_roles(user))
			sites = [s for s in sites if (PEMILIK_SPBE in roles and s.bpt_jenis == "SPBE") or (PEMILIK in roles and s.bpt_jenis != "SPBE")]
		pfs = [s.name for s in sites]
	else:
		pfs = [plant_floor] if isinstance(plant_floor, str) else list(plant_floor)
		if any(frappe.db.get_value("Plant Floor", pf, "company") not in companies for pf in pfs):
			frappe.throw(f"BPT {', '.join(pfs)} bukan milik {', '.join(companies)}.")
	# the gudang is a BPT's: a user holding only SPBE roles gets no Warehouse permission, so the company's stock stays out of
	# an SPBE site of a PT that also owns a BPT (Frappe filters Stock Entry, Bin and the stock reports by Warehouse)
	root = []
	if set(PERAN_GUDANG) & set(frappe.get_roles(user)):
		root = frappe.get_all("Warehouse", filters={"company": ("in", companies), "is_group": 1, "parent_warehouse": ("is", "not set")}, pluck="name")
	ingin = [*(("Company", c) for c in companies), *(("Warehouse", w) for w in root), *(("Plant Floor", pf) for pf in pfs)]
	if pfs:
		ingin += [("Workstation", ws) for ws in frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name")]
	_tulis(user, ingin)
	# no Paket Max without a site, owner or operator (J4, K1): with no Workstation permission Max's downtime
	# list would be every site's, and its screens filter stations by those permissions
	# an Admin SPBE alone has no package (Abel 2026-12-22): Max would give it stations and their screens
	berpaket = bool(set(PERAN_PAKET) & set(frappe.get_roles(user)))
	_paket(user, berpaket and any(c.bpt_paket != "Pro" for c in perusahaan) and bool(pfs))


def _paket(user: str, maks: bool):
	"""Paket Max on or off: `atur` by the companies' package, `sinkron` off for a user that lost its owner or operator role
	(Max stayed, and with it Max's screens on the old scope: review 2026-10-30)."""
	from bpt.replikasi import akun

	# a user holding a role this mode forbids can't be saved (akun.cek_user); it can't sign in either, so skip it
	# instead of failing migrate
	if maks != (MAX in frappe.get_roles(user)) and not akun.terlarang(akun.peran_user(user) | {MAX}):
		frappe.flags.bpt_peran = True  # the User save must not run sinkron again
		try:
			u = frappe.get_doc("User", user)
			# the owner's screen (replikasi.akun_pemilik) runs this in an owner's session, who has no write on
			# User; atur is not whitelisted, its callers check the target first
			u.flags.ignore_permissions = True
			u.add_roles(MAX) if maks else u.remove_roles(MAX)
		finally:
			frappe.flags.bpt_peran = False


def atur_mor(user: str, mor: int):
	"""Scope a Pertamina MOR user to the BPTs of `mor` and their stations. No Company permission: the role reads no
	stock. Idempotent."""
	pfs = frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_mor": f"MOR {mor}"}, pluck="name", order_by="creation")
	# a MOR without BPTs leaves no permission (one must name a real BPT); saring then refuses the user's requests
	ws = frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name") if pfs else []
	_tulis(user, [*(("Plant Floor", pf) for pf in pfs), *(("Workstation", w) for w in ws)])


def atur_pantau(user: str, situs: list[str]):
	"""Scope a Pemantau SPBE to exactly these SPBE sites (Plant Floors) and their stations. Nothing else: the role reads no
	company or stock. None left: `saring` refuses its requests. Idempotent."""
	if set(situs) - set(frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_jenis": "SPBE", "name": ("in", situs)}, pluck="name")):
		frappe.throw("Pilih SPBE yang terdaftar saja.")
	ws = frappe.get_all("Workstation", filters={"plant_floor": ("in", situs)}, pluck="name") if situs else []
	_tulis(user, [*(("Plant Floor", pf) for pf in situs), *(("Workstation", w) for w in ws)])


def _tulis(user: str, ingin: list):
	"""Make this user's DIATUR permissions exactly `ingin`, [(allow, value)]. Company and Plant Floor keep one is_default
	each (Frappe fills new forms from it and refuses a second): the current one if it stays, else the first in `ingin`."""
	frappe.flags.bpt_peran = True  # our own inserts must not trigger sinkron again
	try:
		ada = frappe.get_all("User Permission", filters={"user": user, "allow": ("in", DIATUR)},
			fields=["name", "allow", "for_value", "is_default", "apply_to_all_doctypes"])
		tetap = set(ingin)
		for up in ada:
			if (up.allow, up.for_value) not in tetap:
				frappe.delete_doc("User Permission", up.name, ignore_permissions=True)
		# the default is an apply-to-all row's: a row Desk limited to one doctype ("Applicable For") may share its value,
		# and making both default is refused (it broke every migrate in sinkron, review 2026-10-30)
		utama = {}
		for allow in ("Company", "Plant Floor"):
			nilai = [v for a, v in ingin if a == allow]
			lama = [up.for_value for up in ada if up.allow == allow and up.is_default and up.apply_to_all_doctypes and up.for_value in nilai]
			if nilai:
				utama[allow] = (lama or nilai)[0]
		ganti = []
		for up in ada:
			jadi = int(utama.get(up.allow) == up.for_value)
			if up.apply_to_all_doctypes and (up.allow, up.for_value) in tetap and jadi != up.is_default:
				ganti.append((jadi, up.name))
		for jadi, name in sorted(ganti):  # the old default first (0 sorts before 1): Frappe refuses a second
			doc = frappe.get_doc("User Permission", name)
			doc.is_default = jadi
			doc.save(ignore_permissions=True)
		punya = {(up.allow, up.for_value) for up in ada}
		for allow, value in dict.fromkeys(ingin):
			if (allow, value) not in punya:
				frappe.get_doc(
					{"doctype": "User Permission", "user": user, "allow": allow, "for_value": value, "apply_to_all_doctypes": 1,
					"is_default": int(utama.get(allow) == value)}
				).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_peran = False
	# User Permission clears the cached scope inside the transaction; a request of this user running meanwhile
	# caches the old rows again, so clear it once more after commit (sweep 2026-10-21: a stale MOR scope)
	frappe.db.after_commit.add(lambda: frappe.cache.hdel("user_permissions", user))


def sinkron(user: str | None = None):
	"""Re-derive Plant Floor, Workstation and Warehouse permissions from each scoped user's Company permissions (owners,
	operators; one `atur` per user over all its companies) or MOR (Pertamina MOR): a new site or station shows up for
	them. Operators keep the site(s) they were given, a Pemantau SPBE those that are still SPBEs. A Company permission without a `TERCAKUP` role is left alone: it
	made anyone holding one Paket Max (2026-10-30)."""
	for u in frappe.get_all("User", filters={"bpt_mor": ("is", "set"), "enabled": 1} | ({"name": user} if user else {}), fields=["name", "bpt_mor"]):
		if PERTAMINA_MOR in frappe.get_roles(u.name):
			atur_mor(u.name, int(u.bpt_mor.split()[-1]))
	for u in frappe.get_all("Has Role", filters={"parenttype": "User", "role": PEMANTAU_SPBE} | ({"parent": user} if user else {}), pluck="parent"):
		if set(frappe.get_roles(u)) & {*TERCAKUP, MAX, PERTAMINA, PERTAMINA_MOR, "System Manager"}:
			continue  # a hand-made mix: the other role's scope is written above or below
		punya = frappe.get_all("User Permission", filters={"user": u, "allow": "Plant Floor"}, pluck="for_value", order_by="creation")
		sah = set(frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_jenis": "SPBE", "name": ("in", punya)}, pluck="name")) if punya else set()
		atur_pantau(u, [pf for pf in dict.fromkeys(punya) if pf in sah])
	from bpt.replikasi import akun

	per_user = {}
	for up in frappe.get_all("User Permission", filters={"allow": "Company"} | ({"user": user} if user else {}), fields=["user", "for_value"], order_by="creation"):
		per_user.setdefault(up.user, []).append(up.for_value)
	for u, companies in per_user.items():
		if frappe.db.get_value("User", u, "enabled") is None:
			continue
		# an owner-created account with a Company permission of another company (written past atur): no scope at
		# all, fail closed, instead of failing a migrate or another user's save (leak hunt H1)
		if (d := akun.dibuat_pemilik(u)) and any(c != d for c in companies):
			_tulis(u, [])
			continue
		roles = set(frappe.get_roles(u))
		if not roles & set(TERCAKUP):
			_paket(u, False)  # the owner or operator role taken away: Max goes with it
			continue
		if roles & set(PEMILIK_SEMUA):
			atur(u, companies)
		else:
			pfs = frappe.get_all("User Permission", filters={"user": u, "allow": "Plant Floor"}, pluck="for_value")
			atur(u, companies, [pf for pf in pfs if frappe.db.get_value("Plant Floor", pf, "company") in companies])


def jaga_izin(doc, method=None):
	"""doc_events User Permission `validate` (insert and edit): an account an owner created
	(`User.bpt_dibuat_pemilik`) gets no Company, Plant Floor, Workstation or Warehouse permission outside that
	company, whoever writes it (fix round 2 I1: an edited Company row skipped `ubah`, which runs on insert
	only). `_tulis` (flag `bpt_peran`) writes only what `atur` derived after its own company check."""
	if frappe.flags.bpt_peran or doc.allow not in DIATUR:
		return
	from bpt.replikasi import akun

	dibuat = akun.dibuat_pemilik(doc.user)
	if not dibuat:
		return
	situs = set(frappe.get_all("Plant Floor", filters=LOKASI | {"company": dibuat}, pluck="name"))  # a BPT or an SPBE
	sah = {
		"Company": lambda v: v == dibuat,
		"Plant Floor": lambda v: v in situs,
		"Workstation": lambda v: frappe.db.get_value("Workstation", v, "plant_floor") in situs,
		"Warehouse": lambda v: frappe.db.get_value("Warehouse", v, "company") == dibuat,
	}[doc.allow]
	if not sah(doc.for_value):
		frappe.throw(akun.TIDAK, frappe.PermissionError)


def ubah(doc, method=None):
	"""doc_events: a new or moved Workstation / Plant Floor, a Company permission added, edited or removed in Desk, a
	scoped role given or taken, or a company's package. The doc that fired it is reloaded when sinkron may have saved it
	again (the first Company permission made default, Paket Max on the User): Desk got the stale copy, and its next save
	was "modified after you have opened it" (review 2026-10-30)."""
	if frappe.flags.bpt_peran or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	if doc.doctype == "Company":
		if doc.has_value_changed("bpt_paket"):
			from bpt.replikasi import akun

			for user in frappe.get_all("User Permission", filters={"allow": "Company", "for_value": doc.name}, pluck="user", distinct=True):
				sinkron(user)
				akun._bersih_boot(user)  # an Admin SPBE's Asisten follows the package with no role to save (akses.paket_admin)
	elif doc.doctype == "User Permission":
		# on insert, every edit that changes the row (K2) and after_delete. An edit may move the row to another company,
		# user or doctype: the old user is re-scoped too (review 2026-10-30). A Plant Floor added in Desk after the Company
		# brings its stations and Paket Max now (J1: without its Workstation permissions a Max operator's downtime list
		# was every BPT's until the next sinkron)
		lama = doc.get_doc_before_save() or doc
		berubah = lama is doc or (lama.user, lama.allow, lama.for_value) != (doc.user, doc.allow, doc.for_value)
		if berubah and {"Company", "Plant Floor"} & {doc.allow, lama.allow}:
			if method != "after_delete" and doc.allow == "Company":
				from bpt.replikasi import akun

				dibuat = akun.dibuat_pemilik(doc.user)
				if dibuat and dibuat != doc.for_value:  # refuse in Desk, not clear (H1)
					frappe.throw(akun.TIDAK, frappe.PermissionError)
			for user in dict.fromkeys((doc.user, lama.user)):
				sinkron(user)
				# sinkron walks only users that still hold a Company permission: the last one gone takes the rest with it.
				# Only for users peran scopes: anyone else's hand-set restrictions stay
				roles = set(frappe.get_roles(user))
				if roles & {*TERCAKUP, MAX} and PERTAMINA_MOR not in roles and not frappe.db.exists(
					"User Permission", {"user": user, "allow": "Company"}
				):
					_tulis(user, [])
			if frappe.db.exists(doc.doctype, doc.name):  # gone on after_delete, or when _tulis dropped it
				doc.reload()
	elif doc.doctype == "User":  # every save: the role may come after the MOR or the Company permission (idempotent, one user)
		# Max too: unticking the owner or operator role leaves it, and sinkron takes it away
		if doc.get("bpt_mor") or {r.role for r in doc.get("roles", [])} & {PERTAMINA_MOR, MAX, PEMANTAU_SPBE, *TERCAKUP}:
			sinkron(doc.name)
			doc.reload()
	# in_insert: a new one always counts. has_value_changed alone missed a new station (2026-10-30): utils.catat_downtime's
	# db_set runs first and loads the just-inserted row as the doc before save
	elif doc.doctype == "Workstation" and (doc.flags.in_insert or doc.has_value_changed("plant_floor")):
		sinkron()
	elif doc.doctype == "Plant Floor" and (
		doc.flags.in_insert
		or any(doc.has_value_changed(f) for f in ("company", "bpt_kode", "bpt_jenis", "bpt_mor", "bpt_nonaktif"))
	):
		if doc.flags.in_insert or any(doc.has_value_changed(f) for f in ("company", "bpt_kode", "bpt_jenis", "bpt_mor")):
			sinkron()
		# an SPBE site's MOR move carries its gate row, through the document so the change log sends it (leak hunt RISK 2:
		# the old MOR would keep reading that SPBE's gate data)
		if not doc.flags.in_insert and doc.has_value_changed("bpt_mor"):
			gerbang = frappe.db.get_value("SPBE", {"plant_floor": doc.name})
			if gerbang:
				g = frappe.get_doc("SPBE", gerbang)
				g.mor = doc.bpt_mor
				g.save(ignore_permissions=True)
		# its Alokasi row, MOR and Nonaktif mark now, not at the next migrate (alokasi imports peran)
		from bpt import alokasi

		alokasi.sinkron()


def jaga_mor_spbe(doc, method=None):
	"""Plant Floor `validate`: an SPBE site whose gate row is linked keeps a MOR and stays an SPBE. `ubah` carries the MOR
	to the gate row, whose `mor` is required, so clearing it failed with Frappe's "Nilai yang hilang untuk SPBE: MOR"
	(2026-12-01); a site turned BPT left the gate row on a BPT, and its next save failed the same way (leak hunt)."""
	if doc.is_new() or not frappe.db.exists("SPBE", {"plant_floor": doc.name}):
		return
	if not doc.get("bpt_mor"):
		frappe.throw("MOR wajib diisi: SPBE ini sudah terdaftar sebagai gate.", title="Data tidak valid")
	if doc.get("bpt_jenis") != "SPBE":
		frappe.throw("Jenis lokasi tidak bisa diubah: SPBE ini sudah terdaftar sebagai gate.", title="Data tidak valid")


def jaga_gabung_spbe(doc, method=None, old=None, new=None, merge=False):
	"""Plant Floor `before_rename`: no merge of an SPBE site its gate row links. A merge rewrites `SPBE.plant_floor` by SQL,
	past `SPBE.validate`, so a gate with data moved to the target site's owner (mode tunggal; `log.tolak_gabung` refuses
	it elsewhere; leak hunt 2026-12-01)."""
	if merge and frappe.db.exists("SPBE", {"plant_floor": old}):
		frappe.throw("SPBE yang sudah terdaftar sebagai gate tidak bisa digabung.", title="Data tidak valid")


# ---------- generic Frappe and ERPNext paths that would step around the scope (tenant leak hunt 2026-10-20) ----------
# Closed for everyone but Administrator and System Manager, who are never scoped. Every other user here only reads.
CETAK = ("frappe.www.printview.", "frappe.utils.print_format.", "frappe.utils.weasyprint.")
# The only ERPNext methods BPT's screens call for these roles (crawled 2026-10-20: every list, form and report in the
# BPT sidebar, as an owner, Pertamina and Pertamina MOR). ERPNext has many whitelisted stock helpers without a
# permission check (get_latest_stock_qty, get_projected_qty, ...), so everything else is refused.
ERPNEXT_BOLEH = {
	"erpnext.accounts.doctype.account.chart_of_accounts.chart_of_accounts.get_charts_for_country",  # Company form; templates only
	"erpnext.accounts.doctype.accounting_dimension.accounting_dimension.get_dimensions",
	"erpnext.controllers.taxes_and_totals.get_round_off_applicable_accounts",
	"erpnext.controllers.taxes_and_totals.get_rounding_tax_settings",
	"erpnext.manufacturing.doctype.plant_floor.plant_floor.get_stock_summary",  # overridden: stok_lantai
	"erpnext.manufacturing.doctype.workstation.workstation.get_job_cards",
	"erpnext.manufacturing.doctype.workstation.workstation.get_workstations",  # overridden: stasiun_lantai
	"erpnext.stock.dashboard.item_dashboard.get_data",
	"erpnext.stock.doctype.inventory_dimension.inventory_dimension.get_inventory_dimensions",
	"erpnext.stock.doctype.stock_settings.stock_settings.get_enable_stock_uom_editing",
	"erpnext.stock.get_item_details.get_bin_details",  # overridden: stok_bin
}
# The Delivery Note form's own calls (Paket Max writes DOs, setup.TULIS; crawled 2026-12-09): only for a user who may
# create a DO beside a BPT role, with only the arguments Desk sends (anything else is refused: get_party_details'
# posting_date went into tax_rule.get_tax_template's SQL as is, and company_address rendered any Address; leak hunt
# 2026-12-09), fixed values where Desk sends one, and every company, warehouse, customer and address one the user reads
# (`_cek_do`). Value: (the arguments allowed, the fixed values, the argument naming the company when it isn't `company`).
ERPNEXT_DO = {
	"erpnext.accounts.party.get_party_details": (
		{"party", "party_type", "company", "posting_date", "bill_date", "price_list", "currency", "doctype",
		 "fetch_payment_terms_template"},
		{"doctype": "Delivery Note", "party_type": "Customer"}, None),
	"erpnext.setup.doctype.company.company.get_default_company_address": (
		{"name", "existing_address", "sort_key"}, {}, "name"),
	"erpnext.controllers.accounts_controller.get_default_taxes_and_charges": (
		{"master_doctype", "tax_template", "company"}, {"master_doctype": "Sales Taxes and Charges Template"}, None),
	"erpnext.stock.get_item_details.apply_price_list": ({"ctx", "args", "doc", "as_doc"}, {}, None),
	"erpnext.accounts.doctype.pricing_rule.pricing_rule.apply_pricing_rule": ({"args", "doc"}, {}, None),
}  # fmt: skip
# the item row's fetch (transaction.js item_code); saves nothing. Its own arguments besides the document
DOK_DO = {("Delivery Note", "process_item_selection"): {"item_idx"}}
FORM_DO = {"cmd", "_"}  # Frappe's own form keys, on every call
# a document-like argument (ctx, args, doc, docs) names only these doctypes: the DO, its child tables
DT_DO = {"Delivery Note", "Delivery Note Item", "Tabung Dikirim", "Packed Item", "Sales Taxes and Charges",
	"Sales Team", "Pricing Rule Detail", "Payment Schedule"}  # fmt: skip
KUNCI_DO = {"company": "Company", "customer": "Customer", "warehouse": "Warehouse", "set_warehouse": "Warehouse",
	"target_warehouse": "Warehouse", "from_warehouse": "Warehouse", "set_target_warehouse": "Warehouse"}  # fmt: skip
ALAMAT_DO = {"customer_address", "company_address", "shipping_address_name", "dispatch_address_name",
	"party_address", "existing_address"}  # Address names (a DO's shipping_address/dispatch_address are printed text)
KOSONG_DO = {"pos_profile", "is_pos", "account", "debit_to", "party_account", "tax_template"}  # nothing a DO form sends
TANGGAL = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
JAM = re.compile(r"[0-9]{1,2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?")
# document methods that only read, run on load by a form a read-only role opens
BACA_SAJA = {("Company", "check_if_transactions_exist")}
LAPORAN = ("frappe.desk.query_report.run", "frappe.desk.query_report.export_query")
# refused outright: the tree views' raw queries (every company's and warehouse's names), and a background report, whose job
# runs the report as the user with no hold on its filters and no `laporan`: every company's stock and downtime, in a
# file the user may download (leak hunt 2026-10-31; no kept report is a prepared one). And Frappe's mapper: it calls any
# whitelisted method with positional arguments no rule here sees (get_link_title with a filter for a name listed every
# company's customers; leak hunt 2026-12-27); no screen of a scoped user maps a document
DILARANG = ("frappe.desk.treeview.", "frappe.model.mapper.", "frappe.core.doctype.prepared_report.prepared_report.make_prepared_report")
STOK = ("Stock Projected Qty", "Stock Ledger", "Stock Balance")  # rows have no Company column: Frappe's row filter lets
# another company's rows through, so the company filter itself is held to the user's own
TOLAK = "Tidak diizinkan untuk BPT Anda."
# single-record reads and permission probes: a child row named here is judged by its parent DocType alone (Frappe's
# has_child_permission finds no parent_doc on a name or a row loaded on its own), so a Delivery Note reader read
# another BPT's Delivery Note Item by name (leak hunt 2026-11-14). Desk reads child rows only through the parent.
ANAK_METODE = {
	"frappe.client.get", "frappe.client.has_permission", "frappe.client.get_doc_permissions",
	"frappe.desk.form.load.getdoc", "frappe.desk.form.load.get_docinfo", "frappe.realtime.has_permission",
}
ANAK_API = {"read_doc", "copy_doc"}  # /api/resource/<dt>/<name>, /api/v2/document/<dt>/<name>[/copy]
# ...and no write of a child row on its own either: its parent's permlevel-1 table reset reloads from the database, so
# a Workstation Working Hour saved by itself kept the change (leak hunt 2026-12-09). Desk saves rows with the parent.
ANAK_TULIS_METODE = {
	"frappe.client.save", "frappe.client.insert", "frappe.client.insert_many", "frappe.client.delete",
	"frappe.client.submit", "frappe.client.cancel", "frappe.client.bulk_update", "frappe.desk.form.save.savedocs",
}
ANAK_TULIS_API = {
	"create_doc", "update_doc", "delete_doc", "bulk_update_docs", "bulk_delete_docs",
	"execute_bulk_update_docs", "execute_bulk_delete_docs",
}  # fmt: skip
# Document methods that skip every check: rename(validate_rename=False) skips before_rename (utils.nama_aman), the
# permission check and validate_name, so any name, HTML included, is stored; discard sets docstatus 2 by db_set. And
# the renames that only ask write (update_document_title, client.rename_doc). No scoped user renames anything.
DOK_TOLAK = {"rename", "discard"}
GANTI_NAMA = {"frappe.model.rename_doc.update_document_title", "frappe.client.rename_doc"}
# DocTypes Paket Max writes (setup.TULIS): Desk runs none of their document methods, so a scoped user runs none
# (Workstation.start_job/complete_job and Delivery Note.repost_accounting_entries save other DocTypes with
# ignore_permissions)
TANPA_METODE = ("Workstation", "Delivery Note")


def boleh(doctype, ptype="read", doc=None, user=None) -> bool:
	"""frappe.has_permission without a message to the user. With a doc it isn't silent: when the doc check fails,
	Frappe's permissions.py asks has_permission(doc.doctype) again with print_logs left on, and a role without the doctype
	gets "does not have doctype access" in a dialog, even when nobody throws. Asking for the doctype first skips that."""
	return frappe.has_permission(doctype, ptype, user=user) and frappe.has_permission(doctype, ptype, doc=doc, user=user)


def _bebas(user: str) -> bool:
	return user in ("Administrator", "Guest") or "System Manager" in frappe.get_roles(user)


def saring(*args, **kwargs):
	"""before_request, after blokir.tolak: no request parameter may switch the scope off, and the paths that read
	stock or other tenants without a permission check are refused."""
	if not getattr(frappe.local, "request", None) or _bebas(frappe.session.user):
		return
	from bpt.blokir import _docs, dalam, panggilan

	fd, user = frappe.form_dict, frappe.session.user
	kind, nama, args = panggilan()  # resolved as Frappe will run it: no spelling of the path slips past
	method = nama if kind == "method" else ""
	path = nama if kind == "web" else frappe.request.path
	# ganti_sandi is open to every user, scope or not: a marked account (temporary password) must reach it
	# with an empty scope; it changes only the caller's own password, needs the old one, is rate-limited and
	# works wherever 2FA is required (sumber, salinan)
	if method in ("logout", "frappe.auth.logout", "login", "bpt.replikasi.akun.ganti_sandi") or kind == "web":
		pass
	elif _tanpa_cakupan_saya(user):  # a scoped role with no scope would see every BPT: refuse instead
		frappe.throw("Akun Anda belum diberi BPT. Hubungi admin.", frappe.PermissionError)
	fd.pop("ignore_user_permissions", None)  # reportview, get_list, link search honour it where a field allows it
	if method == "frappe.client.validate_link_and_fetch" and fd.get("doctype") in ("Address", "Contact") and (
		set(PERAN_BPT) & set(frappe.get_roles(user)) and boleh("Delivery Note", "create", user=user)):
		# the DO form checks the address and contact detail_pihak put on it; no scoped role reads either, so the same answer for
		# a missing one and one not linked to a Customer or Company the user reads, else `pengiriman.cek_tautan`
		# answers with its name only
		_cek_alamat(fd.get("docname"), user, fd.get("doctype"))
		frappe.flags.bpt_alamat_dicek = (fd.get("doctype"), fd.get("docname"))
	if method.startswith("frappe.desk.search.search_") or method == "frappe.client.validate_link_and_fetch":
		fd.pop("query", None)  # ERPNext's custom link queries run raw SQL on any table (get_filtered_child_rows)
		_tanpa_saringan_pihak(fd)
	for m in filter(None, (method, dalam(method))):  # the mapper's `method` is a call of its own
		if m == method and m in ERPNEXT_DO:
			_cek_do(user, fd, *ERPNEXT_DO[m])
			if m == "erpnext.accounts.party.get_party_details":
				# its render_address checked Address read, which no scoped role has: a customer with an address was
				# refused (demo 2026-12-09). _cek_do has checked the party; the addresses are that party's own
				# defaults (no address argument is allowed) and the company's, so `pengiriman.detail_pihak` (the
				# override; Frappe drops an `ignore_permissions` argument) skips ERPNext's second check
				frappe.flags.bpt_pihak_dicek = True
		elif m.startswith("erpnext.") and m not in ERPNEXT_BOLEH:
			frappe.throw(TOLAK, frappe.PermissionError)
		if m.startswith(DILARANG):
			frappe.throw(TOLAK, frappe.PermissionError)
	if method.endswith("user_permission.get_user_permissions"):
		fd["user"] = user  # Frappe pins it only when called by its short name
	if method == "frappe.desk.form.linked_with.get_submitted_linked_docs":  # its tree walk reads with get_all
		if not boleh(fd.get("doctype"), "cancel", doc=fd.get("name")):
			frappe.throw(TOLAK, frappe.PermissionError)
	if method == "frappe.realtime.has_permission" and not fd.get("name"):
		# a doctype room's list_update carries every record's name and who saved it, of every BPT
		if any(frappe.permissions.get_user_permissions(user).get(dt) for dt in DIATUR):
			frappe.throw(TOLAK, frappe.PermissionError)
	anak = []
	if method in ANAK_METODE:
		# every candidate: get_docinfo judges `doc` even when `doctype` names a parent
		anak = [fd.get("doctype"), *(d.get("doctype") for d in _docs())]
	elif method in ANAK_TULIS_METODE:
		anak = [fd.get("doctype"), *(d.get("doctype") for d in _docs())]
		docs = fd.get("docs")  # insert_many's list
		docs = frappe.parse_json(docs) if isinstance(docs, str) and docs.lstrip()[:1] == "[" else docs
		anak += [d.get("doctype") for d in (docs if isinstance(docs, list) else []) if isinstance(d, dict)]
	elif kind == "api" and nama in ANAK_API | ANAK_TULIS_API:
		anak = [args.get("doctype")]
	if any(dt and frappe.is_table(str(dt)) for dt in anak):
		frappe.throw(TOLAK, frappe.PermissionError)
	if method in GANTI_NAMA:
		frappe.throw(TOLAK, frappe.PermissionError)
	# discard sets docstatus 2 by db_set: on a station (not submittable) it hid the record. A draft DO only, which
	# Document.discard checks write on (`tersimpan`, the stored record)
	if method == "frappe.desk.form.save.discard" and fd.get("doctype") != "Delivery Note":
		frappe.throw(TOLAK, frappe.PermissionError)
	# a document's methods (e.g. Plant Floor.make_stock_entry fills any warehouse's qty) need write permission, also
	# through REST: /api/v2/document/<dt>/<name>/method/<m>, and v1's run_method (GET runs it with read only)
	doc = None
	if method in ("run_doc_method", "runserverobj"):
		# as Frappe's run_doc_method: `dt`/`dn` when sent, else the sent document (a `docs` beside a `dt` is a decoy)
		docs = fd.get("docs") or fd.get("document")
		doc = {"doctype": fd.get("dt"), "name": fd.get("dn") or fd.get("dt")} if fd.get("dt") or not docs else (
			json.loads(docs) if isinstance(docs, str) else docs)
	elif kind == "api" and (nama == "execute_doc_method" or "run_method" in fd):
		doc = {"doctype": args.get("doctype"), "name": args.get("name")}
	if doc is not None:
		if not isinstance(doc, dict):
			frappe.throw(TOLAK, frappe.PermissionError)
		dt, dn = doc.get("doctype"), doc.get("name")
		# the method Frappe runs: v2's from the path (a `method` field beside it is a decoy), v1's `run_method`
		m = (args.get("method") or fd.get("run_method")) if kind == "api" else fd.get("method")
		if (dt, m) in DOK_DO:
			metode_arg = DOK_DO[(dt, m)] | ({"method"} if kind == "api" else {"docs", "document", "dt", "dn", "method", "args", "arg"})
			_cek_do(user, fd, metode_arg, {}, None)
		elif m in DOK_TOLAK or dt in TANPA_METODE:
			frappe.throw(TOLAK, frappe.PermissionError)
		ptype = "read" if (dt, m) in BACA_SAJA else "write"
		if not dt or not boleh(dt, ptype, doc=dn if dn and frappe.db.exists(dt, dn) else None):
			frappe.throw(TOLAK, frappe.PermissionError)
	# Frappe answers a record the user can't read with a 500 (IndexError hiding the PermissionError) and an Error Log
	if method == "frappe.desk.notifications.get_open_count":
		if not (fd.get("doctype") and boleh(fd.get("doctype"), "read", doc=fd.get("name"))):
			frappe.throw(TOLAK, frappe.PermissionError)
		hitung = _hitung_boleh(fd.get("doctype"), fd.get("items"))
		# a record every company reads (an Item, a sample or company-less Customer): Frappe counts the linked rows with
		# get_all, so another company's DOs to it showed; a scoped user gets no count of a per-company DocType there
		if _pt_saya(user) is not None and (fd.get("doctype") == "Item" or (fd.get("doctype") == "Customer" and not (
			isinstance(fd.get("name"), str) and frappe.db.get_value("Customer", fd.get("name"), "bpt_perusahaan")))):
			hitung = [d for d in hitung if not frappe.get_meta(d).has_field("company")]
		fd["items"] = json.dumps(hitung)
	# Customer shows its name for its ID (blokir.rapikan_form); Frappe answers a title with no permission check
	if method == "frappe.desk.search.get_link_title" and fd.get("doctype") == "Customer":
		_cek_nilai("Customer", fd.get("docname"), user)
	# Frappe's whitelisted get_default_address names any party's address with no check (leak hunt 2026-12-09)
	if method == "frappe.contacts.doctype.address.address.get_default_address" and _pt_saya(user) is not None:
		dt, dn = fd.get("doctype"), fd.get("name")
		if not (isinstance(dt, str) and isinstance(dn, str) and frappe.db.exists("DocType", dt)
			and frappe.db.exists(dt, dn) and boleh(dt, "read", doc=dn)):  # fmt: skip
			frappe.throw(TOLAK, frappe.PermissionError)
	if path == "/printview" or method.startswith(CETAK):
		dt = fd.get("doctype") or fd.get("doc")
		names = fd.get("name")
		names = json.loads(names) if isinstance(names, str) and names.startswith("[") else [names]
		# a child row is judged by its parent DocType alone (boleh with a name has no parent_doc), so a Delivery Note
		# reader printed another company's Delivery Note Item: no print of a table at all (leak hunt 2026-11-14)
		if any(frappe.is_table(str(t)) for t in _dt_cetak(fd)) or (
			dt and any(n and not boleh(dt, "read", doc=n) for n in names)
		):
			if path == "/printview":  # a page: Frappe's 404, as blokir answers, not its error page with the traceback
				from frappe.website.page_renderers.not_found_page import NotFoundPage
				from werkzeug.exceptions import HTTPException

				raise HTTPException(response=NotFoundPage(path).render())
			frappe.throw(TOLAK, frappe.PermissionError)
	if method in LAPORAN:
		if not fd.get("report_name"):  # export_query reads it from the top level: inside form_params it crashed (500)
			frappe.throw(TOLAK, frappe.PermissionError)
		fd.pop("user", None)  # run() filters the rows as this user: never another one
		fd["filters"] = _filter_laporan(fd.get("report_name"), fd.get("filters"))
	_fitur_metode(method, fd)


def _cek_do(user: str, nilai, boleh_arg: set, tetap: dict, kunci_company: str | None) -> None:
	"""The DO form's calls (ERPNEXT_DO, DOK_DO): a user who may create a DO beside a BPT role; only the arguments in
	`boleh_arg` (besides Frappe's own), `tetap`'s values as given, and anywhere in the arguments (JSON strings, nested
	rows): every company, warehouse, customer and address one it reads, a doctype of the DO's own, a date or time in its
	plain form, and no POS profile or account. ERPNext's helpers check none of it (leak hunt 2026-12-09)."""
	if not (set(PERAN_BPT) & set(frappe.get_roles(user)) and boleh("Delivery Note", "create", user=user)):
		frappe.throw(TOLAK, frappe.PermissionError)
	nilai = dict(nilai)
	if set(nilai) - boleh_arg - FORM_DO or any(nilai.get(k) not in (None, "", v) for k, v in tetap.items()):
		frappe.throw(TOLAK, frappe.PermissionError)
	if kunci_company:
		_cek_nilai("Company", nilai.get(kunci_company), user)

	def jalan(v, kedalaman=0):
		if kedalaman > 6:  # Desk sends doc -> items -> row; deeper is not a form's call
			frappe.throw(TOLAK, frappe.PermissionError)
		if isinstance(v, str) and v.lstrip()[:1] in ("{", "["):
			try:
				v = json.loads(v)
			except ValueError:
				frappe.throw(TOLAK, frappe.PermissionError)
		if isinstance(v, dict):
			for k, x in v.items():
				if not isinstance(k, str):
					frappe.throw(TOLAK, frappe.PermissionError)
				_cek_kunci_do(k, x, v, user)
				jalan(x, kedalaman + 1)
		elif isinstance(v, list):
			for x in v:
				jalan(x, kedalaman + 1)

	jalan(nilai)


def _cek_kunci_do(k: str, x, induk: dict, user: str) -> None:
	"""One key of a DO-form call's arguments (`_cek_do`)."""
	if k in KUNCI_DO:
		_cek_nilai(KUNCI_DO[k], x, user)
	elif k == "party" and x:  # get_party_details: a DO's party is a Customer, nothing else
		if induk.get("party_type") not in (None, "", "Customer"):
			frappe.throw(TOLAK, frappe.PermissionError)
		_cek_nilai("Customer", x, user)
	elif k in ALAMAT_DO and x:
		_cek_alamat(x, user)
	elif k in KOSONG_DO and x and not (k == "tax_template" and _templat_saya(x, induk, user)):
		frappe.throw(TOLAK, frappe.PermissionError)
	elif k in ("doctype", "parenttype") and x and x not in DT_DO:
		frappe.throw(TOLAK, frappe.PermissionError)
	elif k == "transaction_type" and x not in (None, "", "selling"):  # buying read every company's last purchase rate
		frappe.throw(TOLAK, frappe.PermissionError)
	elif k in ("name", "parent") and x and isinstance(x, str) and (
		frappe.db.exists("Delivery Note", x) and not boleh("Delivery Note", "read", doc=x, user=user)
	):  # pricing reads a stored DO's posting_date by name, at any level and with or without a doctype beside it
		frappe.throw(TOLAK, frappe.PermissionError)
	elif (k.endswith("_date") or k == "date") and x and not (isinstance(x, str) and TANGGAL.fullmatch(x)):
		frappe.throw(TOLAK, frappe.PermissionError)  # tax_rule.get_tax_template pastes posting_date into its SQL
	elif k.endswith("_time") and x and not (isinstance(x, str) and JAM.fullmatch(x)):
		frappe.throw(TOLAK, frappe.PermissionError)


def _tanpa_saringan_pihak(fd) -> None:
	"""An Item link search without ERPNext's item_query (popped above) took the DO form's `customer`/`supplier` filter
	as Item's own `customer` field, so once a customer was chosen TBG-3KG never showed (demo 2026-12-09). item_query
	itself drops them (erpnext/controllers/queries.py); so do we. A filter that does not parse is left to Frappe."""
	if fd.get("doctype") != "Item" or not fd.get("filters"):
		return
	f = fd["filters"]
	try:
		f = json.loads(f) if isinstance(f, str) else f
	except ValueError:
		return
	if isinstance(f, dict) and ({"customer", "supplier"} & set(f)):
		fd["filters"] = json.dumps({k: v for k, v in f.items() if k not in ("customer", "supplier")})


def _cek_alamat(nama, user: str, dt: str = "Address") -> None:
	"""An Address (or Contact) the DO form names: one linked to a Company or a Customer the user reads (same answer for missing)."""
	links = frappe.get_all("Dynamic Link", filters={"parenttype": dt, "parent": nama if isinstance(nama, str) else "",
		"link_doctype": ("in", ("Company", "Customer"))}, fields=["link_doctype", "link_name"])  # fmt: skip
	if not any(boleh(r.link_doctype, "read", doc=r.link_name, user=user) for r in links):
		frappe.throw(TOLAK, frappe.PermissionError)


def _templat_saya(nama, induk: dict, user: str) -> bool:
	"""get_default_taxes_and_charges' tax_template: a Sales Taxes and Charges Template of the company sent beside it."""
	return isinstance(nama, str) and bool(induk.get("company")) and frappe.db.get_value(
		"Sales Taxes and Charges Template", nama, "company") == induk.get("company")


def _cek_nilai(doctype: str, nama, user: str) -> None:
	if nama in (None, ""):
		return
	if not isinstance(nama, str) or not frappe.db.exists(doctype, nama) or not boleh(doctype, "read", doc=nama, user=user):
		frappe.throw(TOLAK, frappe.PermissionError)  # one answer for missing and foreign: no oracle


# Setelan Akses (bpt/akses.py, Abel 2026-11-24): method (exact, or a prefix ending in ".") -> the feature it needs
# (a set: any one of them; a tuple: every one of them).
# ganti_sandi stays open to everyone (a marked account's own password change), so it is not akun's here.
METODE_FITUR = {
	"bpt.pantau.": "pantau_spbe",
	"bpt.asisten.tanya": "asisten",
	"bpt.asisten.unduh": ("asisten", "unduh"),  # a download is a download, from the Asisten too (leak hunt RISK 3)
	"bpt.suara.": ("asisten", "suara"),  # Gemini Live: the Asisten's voice (suara.sesi, suara.alat)
	"bpt.halo.daftar": ("asisten", "suara"),  # the "Halo Perta" voices; hapus stays open to the owner (PDP erasure)
	"bpt.halo.simpan": ("asisten", "suara"),
	"bpt.halo.ganti_nama": ("asisten", "suara"),
	"bpt.api.twin_snapshot": "bpt_live",
	"bpt.api.peta": "bpt_live",
	"bpt.dasbor.data": "dasbor",
	"bpt.dasbor.hari_terakhir": {"dasbor", "rekap"},  # Rekap Harian's default dates too (rekap_harian.js)
	"frappe.desk.query_report.export_query": "unduh",
	"frappe.desk.reportview.export_query": "unduh",
	"bpt.spbe.data": "data_kendaraan",
	**{f"bpt.kejadian.{m}": "data_kendaraan" for m in ("lewat", "semua", "laporan")},  # not `terima`, the PC's door
	"bpt.kejadian.rinci": {"data_kendaraan", "pantau_spbe"},  # Pantau SPBE opens an event too
	"bpt.wajah_gagal.daftar": "wajah_gagal",
	"bpt.wajah_gagal.foto": "wajah_gagal",
	"bpt.unduh.buat": "unduh",  # a screen's report as Excel/PDF (bpt/unduh.py; each report also asks its screen's switch)
	"bpt.spbe_laporan.data": "spbe_live",
	"bpt.spbe_laporan.situs": "spbe_live",
	"bpt.spbe_live.": "spbe_live",  # the twin's real-visit feed and Simulasi truk (each method checks again)
	"bpt.dokumen_spbe.": "dokumen_spbe",  # every method of the SPA/LO page; the writes also need the next two
	"bpt.dokumen_spbe.buat": "dokumen_spbe_ubah",
	"bpt.dokumen_spbe.batal": "dokumen_spbe_ubah",
	"bpt.dokumen_spbe.simulasi": "dokumen_spbe_ubah",
	"bpt.dokumen_spbe.impor_pratinjau": "dokumen_spbe_ubah",
	"bpt.dokumen_spbe.impor": "dokumen_spbe_ubah",
	"bpt.dokumen_spbe.ubah": "dokumen_spbe_edit",
	"bpt.master_spbe.": "dokumen_spbe",  # Master SPBE's page; its writes also need Pertamina MOR or System Manager
	"bpt.pelanggan.": "kirim",  # Tambah Pelanggan (its guard also needs Paket Max and a BPT's owner or operator)
	"bpt.cctv.": "cctv",  # the gate camera live view (daftar, tiket; jwks is Guest's, which the switches never judge)
	"bpt.replikasi.akun_pemilik.": "pengguna_bengkel",
	**{f"bpt.replikasi.akun.{m}": "pengguna_pertamina" for m in ("daftar", "simpan_user", "sandi_sementara", "reset_2fa")},
}


def _fitur_metode(method: str, fd) -> None:
	"""saring's last step: a method behind a switch that is off answers 403; a report (run or export) by its name too."""
	from bpt import akses

	perlu = []
	for m, f in METODE_FITUR.items():
		if method == m or (m.endswith(".") and method.startswith(m)):
			perlu += [{x} for x in f] if isinstance(f, tuple) else [{f} if isinstance(f, str) else f]
	if method in LAPORAN:  # any one of the report's features (LAPORAN_FITUR)
		perlu.append(akses.LAPORAN_FITUR.get(_nama_laporan(fd.get("report_name")), set()))
	if any(p and not any(akses._lolos(f) for f in p) for p in perlu):
		frappe.throw(akses.TOLAK, frappe.PermissionError)


def _hitung_boleh(doctype: str, items) -> list[str]:
	"""get_open_count's `items` (the client's, or the form dashboard's own) without the DocTypes the user may not read:
	Frappe counts them with get_all, so an operator learned its BPT's SPK count from the Alokasi form."""
	if items is None:
		items = [i for g in frappe.get_meta(doctype).get_dashboard_data().transactions for i in g.get("items")]
	elif isinstance(items, str):
		try:
			items = json.loads(items)
		except ValueError:
			items = []
	if not isinstance(items, list):
		return []
	from bpt import akses

	# `boleh` alone passes a DocType on Paket Max's own DocPerms, which Setelan Akses never projects: an SPBE operator of a
	# PT that also runs a BPT counted the BPT's DOs and stock (leak hunt 2026-12-17), so the feature switches count too
	return [d for d in items if isinstance(d, str) and frappe.db.exists("DocType", d) and boleh(d, "read") and akses._boleh_dt(d, None)]


def _dt_cetak(fd) -> list:
	"""Every DocType a print request names: `doctype`, `doc`, a JSON doc's `doctype` and each key of
	download_multi_pdf's dict form {doctype: [names]}."""
	hasil = []
	for v in (fd.get("doctype"), fd.get("doc")):
		if isinstance(v, str) and v.lstrip().startswith("{"):
			try:
				v = json.loads(v)
			except ValueError:
				pass
		if isinstance(v, dict):
			hasil += [v.get("doctype"), *v]
		elif v:
			hasil.append(v)
	return [t for t in hasil if t]


def _tanpa_cakupan_saya(user: str) -> bool:
	roles = set(frappe.get_roles(user))
	if PERTAMINA in roles or not roles & {*TERCAKUP, MAX, PERTAMINA_MOR, PEMANTAU_SPBE}:
		return False
	up = frappe.permissions.get_user_permissions(user)
	if not roles & {*TERCAKUP, MAX}:
		return not up.get("Plant Floor")
	# both: a Company permission alone (its company has no site yet) filters no Plant Floor link, so every retest
	return not (up.get("Company") and up.get("Plant Floor"))


def satu_pilihan() -> dict[str, str]:
	"""{kind: its only value ("" for none)} for each kind of place the session user has at most one of: Desk leaves a filter
	with nothing to choose out (blokir.bundle.js's `add_field`; Abel 2026-12-28). Looks only: it opens and closes nothing.
	"Lokasi" counts every site, "BPT" the BPTs alone (an owner of a BPT and an SPBE has one BPT but two sites)."""
	jenis = {
		"Lokasi": ("Plant Floor", LOKASI),
		"BPT": ("Plant Floor", BPT),
		"SPBE": ("SPBE", {}),
		"Company": ("Company", {}),
		"Warehouse": ("Warehouse", {"is_group": 0}),
		"Alokasi Tabung": ("Alokasi Tabung", {}),
	}
	hasil = {}
	for nama, (dt, saring) in jenis.items():
		if frappe.has_permission(dt, "read"):
			ada = frappe.get_list(dt, filters=saring, pluck="name", limit=2)
			if len(ada) < 2:
				hasil[nama] = ada[0] if ada else ""
	# Pertamina and System Manager read every MOR (Alokasi's registered BPTs too), whatever sites exist
	if not set(frappe.get_roles()) & {"System Manager", PERTAMINA} and frappe.has_permission("Plant Floor", "read"):
		mor = {m for m in frappe.get_list("Plant Floor", filters=LOKASI, pluck="bpt_mor") if m}
		if len(mor) < 2:
			hasil["MOR"] = mor.pop() if mor else ""
	return hasil


def boot(bootinfo):
	"""extend_bootinfo: ERPNext's boot lists every company (name, abbreviation, default accounts); keep the ones this
	user may read. First the copy's flags (every user, Administrator too), which never fail Desk."""
	try:
		from bpt import asisten
		from bpt.replikasi import kunci, mode

		bootinfo.bpt_mode = mode()
		bootinfo.bpt_hanya_baca = kunci.hanya_baca()
		bootinfo.bpt_asisten = asisten.aktif()
		# the Asisten's topics, BPT and/or SPBE (Abel 2026-12-09): the panel mounts only with one
		bootinfo.bpt_asisten_topik = sorted(asisten.topik()) if bootinfo.bpt_asisten else []
		# "Halo Perta" listens only for a user who may talk: judged per side like suara.sesi (asisten.sisi_fitur; leak hunt)
		bootinfo.bpt_asisten_suara = bool(bootinfo.bpt_asisten_topik) and bool(asisten.sisi_fitur("suara"))
		# an account with a temporary password: Desk shows the change-password dialog (replikasi/akun.py)
		from bpt.replikasi import akun

		bootinfo.bpt_sandi_sementara = akun.perlu_ganti(frappe.session.user)
		from bpt import cctv

		bootinfo.bpt_cctv = cctv._terbuka()  # the CCTV Gate page's "only on the cloud" line (a relay URL is set)
		from bpt import akses

		bootinfo.bpt_unduh = akses._lolos("unduh")  # the screens' Unduh button (bpt/unduh.py; the server checks again)
		# the features this user has, less those the cloud locks while a copy is connected: which Panduan missions show and
		# whether the SPK form opens for editing on the cloud; grants nothing, no server gate reads it
		kunci_cloud = akses.terkunci()
		bootinfo.bpt_fitur = [f for f in akses.FITUR if f not in kunci_cloud and akses.boleh(f)]
		bootinfo.bpt_satu = satu_pilihan()
	except Exception:
		try:
			frappe.log_error("BPT: peran.boot kunci")
		except Exception:  # boot must never fail, not even in its error path
			pass
		# no Asisten button when the flags are unknown (fail closed); the server fence answers any write anyway
		bootinfo.setdefault("bpt_asisten", False)
		bootinfo.setdefault("bpt_asisten_topik", [])
		bootinfo.setdefault("bpt_asisten_suara", False)
		bootinfo.setdefault("bpt_hanya_baca", [])
		bootinfo.setdefault("bpt_sandi_sementara", False)
		bootinfo.setdefault("bpt_cctv", False)
		bootinfo.setdefault("bpt_unduh", False)
		bootinfo.setdefault("bpt_fitur", [])
		bootinfo.setdefault("bpt_satu", {})  # unknown: every filter shows
	try:  # boot must never fail: any error (a sidebar or doc of an unexpected shape, a permission check) fails closed
		if _bebas(frappe.session.user):
			return
		# Frappe lists a module's sidebar for anyone reading one doctype in it, and a page picks the first sidebar that lists
		# it: Pro and Pertamina read Plant Floor, so its form opened under a Manufacturing sidebar of that one item. Without
		# Max: no Manufacturing or Stock sidebar; Pro (owners and operators) no BPT sidebar either: Laporan and Alokasi are its only ones.
		roles, sidebar = set(frappe.get_roles()), bootinfo.get("workspace_sidebar_item") or {}
		# a second layer under blokir._pangkas (skipped by bpt_buka_semua or its own error): our team's Developer menu,
		# and the package link a BPT sidebar row not yet migrated may still hold (before 2026-11-19 it was there)
		sidebar.pop("developer", None)
		if isinstance((sidebar.get("bpt") or {}).get("items"), list):
			sidebar["bpt"]["items"] = [
				i for i in sidebar["bpt"]["items"] if not (isinstance(i, dict) and i.get("link_to") == "Company")
			]
		if MAX not in roles:
			for s in ("manufacturing", "stock"):
				sidebar.pop(s, None)
			if roles & {OPERATOR, PEMILIK} and not roles & {PERTAMINA, PERTAMINA_MOR}:
				sidebar.pop("bpt", None)
			elif roles & {PERTAMINA, PERTAMINA_MOR} and not roles & {OPERATOR, PEMILIK}:
				# Pertamina's plan (Jesse 2026-10-22): the twin, Laporan, Alokasi and the Asisten. BPT's sidebar is BPT Live alone:
				# the records are Laporan's (its Data section)
				if sidebar.get("bpt"):
					items = sidebar["bpt"].get("items") or []
					sidebar["bpt"] = {**sidebar["bpt"], "items": [i for i in items if i.get("link_to") == "bpt-live"]}
		# SPBE's sidebar is the one menu of every SPBE screen (Abel 2026-12-25; before, four more tiles). Its module is Desk,
		# which every account reads (Frappe sends a sidebar only to readers of its module), so an Admin SPBE, who reads no
		# Plant Floor, gets it too; whoever has no SPBE screen loses it here
		from bpt import akses
		from bpt.blokir import _tanpa_tertutup

		# a link of a feature follows its switch for everyone; the rest (Plant Floor, stations, downtime) is the SPBE owner's,
		# operator's and Pemantau SPBE's alone: never Pertamina's, an Admin SPBE's or that of a role a System Manager gave one switch
		fitur = {
			"spbe-live": "spbe_live", "laporan-spbe": "spbe_live", "dokumen-spa-lo": "dokumen_spbe", "master-spbe": "dokumen_spbe",
			"cctv-gate": "cctv", "data-kendaraan": "data_kendaraan", "kejadian-gate": "data_kendaraan", "SPBE": "data_kendaraan",
			"pantau-spbe": "pantau_spbe",
			"wajah-gagal": "wajah_gagal",
		}
		buka = {h for h, f in fitur.items() if akses.boleh(f)}
		penuh = bool(roles & set(PERAN_SPBE_SIDEBAR))
		items = _tanpa_tertutup([
			i for i in (sidebar.get("spbe") or {}).get("items") or []
			if isinstance(i, dict)
			and (i.get("type") == "Section Break" or i.get("link_to") in buka or (penuh and i.get("link_to") not in fitur))
		], {})  # no group left empty
		if any(i.get("type") == "Link" for i in items):
			sidebar["spbe"] = {**sidebar["spbe"], "items": items}
		else:  # and no tile that opens nothing (leak hunt 2026-12-25)
			sidebar.pop("spbe", None)
			bootinfo.desktop_icons = [i for i in bootinfo.get("desktop_icons") or [] if i.get("label") != "SPBE"]
		# an SPBE-only owner or operator on Max: BPT's icon, sidebar, BPT Live and Beranda all take Paket Max, but none is
		# theirs. Typed, /desk/bpt-live and /desk/bpt show "not found" (blokir.bundle.js halamanAsing: not in page_info)
		if not roles & set(PERAN_BPT):
			sidebar.pop("bpt", None)
			bootinfo.desktop_icons = [i for i in bootinfo.get("desktop_icons") or [] if i.get("label") != "BPT"]
			(bootinfo.get("page_info") or {}).pop("bpt-live", None)
			# nor a DO: an SPBE has no cylinders to ship, and `tersimpan` refuses its write (no New button for one)
			u = bootinfo.get("user") or {}
			for k in ("can_create", "can_write", "can_submit", "can_cancel"):
				if isinstance(u.get(k), list):
					u[k] = [d for d in u[k] if d != "Delivery Note"]
			if isinstance(bootinfo.get("workspaces"), dict):
				bootinfo.workspaces["pages"] = [w for w in bootinfo.workspaces.get("pages") or [] if w.get("name") != "BPT"]
		try:  # Setelan Akses: the screens of the features this user has off. Navigation only (the gates are the lock), so
			# an error here skips the pruning instead of closing everyone's boot
			akses.pangkas(bootinfo)
		except Exception:
			try:
				frappe.log_error("BPT: akses.pangkas")
			except Exception:
				pass
		bootinfo.docs = [
			d for d in bootinfo.get("docs") or []
			if d.get("doctype") != ":Company" or boleh("Company", "read", doc=d.get("name"))
		]
	except Exception:
		_boot_tertutup(bootinfo)


def _boot_tertutup(bootinfo):
	"""boot's error path: no BPT, Manufacturing, Stock, SPBE or Developer sidebar and no company in the
	boot, rather than more than the user may see. Never raises."""
	try:
		sidebar = bootinfo.get("workspace_sidebar_item")
		if isinstance(sidebar, dict):
			for s in ("bpt", "manufacturing", "stock", "spbe", "developer"):
				sidebar.pop(s, None)
	except Exception:
		pass
	try:
		bootinfo.docs = [d for d in bootinfo.get("docs") or [] if isinstance(d, dict) and d.get("doctype") != ":Company"]
	except Exception:
		try:
			bootinfo.docs = []
		except Exception:
			pass
	try:
		frappe.log_error("BPT: peran.boot")
	except Exception:
		pass


def _situs_saya(user: str) -> set | None:
	"""The sites a scoped user (`TERCAKUP`, Max or Pemantau SPBE) may read, its Plant Floor permissions; None for whom no
	site scope applies (Pertamina and MOR users read no downtime). Fail closed: a scoped user with none reads none (review
	2026-10-31)."""
	if _bebas(user) or not set(frappe.get_roles(user)) & {*TERCAKUP, MAX, PEMANTAU_SPBE}:
		return None
	return {p.doc for p in frappe.permissions.get_user_permissions(user).get("Plant Floor", [])}


def kondisi_downtime(user=None) -> str:
	"""permission_query_conditions for Downtime Entry: its site (bpt_plant_floor) is one of the user's (Phase 2,
	2026-10-30). Frappe filters it by its Workstation only, and a Max user whose sites have no station yet holds no
	Workstation permission: it read every company's downtime. Fail closed: a downtime with no site shows nobody scoped."""
	situs = _situs_saya(user or frappe.session.user)
	if situs is None:
		return ""
	if not situs:
		return "1=0"
	return f"`tabDowntime Entry`.bpt_plant_floor in ({', '.join(frappe.db.escape(p) for p in sorted(situs))})"


def boleh_downtime(doc, ptype=None, user=None) -> bool:
	"""has_permission for Downtime Entry: the same rule per record (a form opened by its name)."""
	situs = _situs_saya(user or frappe.session.user)
	return situs is None or doc.get("bpt_plant_floor") in situs


BACA_PTYPE = (None, "read", "report", "print", "export", "email", "select", "share")


def _pt_saya(user: str) -> set | None:
	"""The companies a scoped user (`TERCAKUP` or Max) works for, its Company permissions; None as `_situs_saya`."""
	if _bebas(user) or not set(frappe.get_roles(user)) & {*TERCAKUP, MAX}:
		return None
	return {p.doc for p in frappe.permissions.get_user_permissions(user).get("Company", [])}


def kondisi_pelanggan(user=None) -> str:
	"""permission_query_conditions for Customer: its company (`bpt_perusahaan`) is one of the user's, or it is a shared
	sample customer (leak hunt 2026-12-09: every company read every customer). Fail closed: no company, only samples."""
	pt = _pt_saya(user or frappe.session.user)
	if pt is None:
		return ""
	milik = f"`tabCustomer`.bpt_perusahaan in ({', '.join(frappe.db.escape(p) for p in sorted(pt))})" if pt else "1=0"
	return f"({milik} or `tabCustomer`.bpt_data_contoh = 1)"


def boleh_alamat(doc, ptype=None, user=None) -> bool:
	"""has_permission for Address and Contact: only our team writes them in Desk. Frappe lets every account make one and
	change its own (role All, if_owner), so an address could be hung on another company's customer (leak hunt
	2026-12-27). bpt.pelanggan and Frappe's own User contact save without a permission check."""
	return ptype in BACA_PTYPE or _bebas(user or frappe.session.user)


def boleh_pelanggan(doc, ptype=None, user=None) -> bool:
	"""has_permission for Customer: read its own company's and the samples; anything else only its own company's, as
	stored (a sample is nobody's to change)."""
	pt = _pt_saya(user or frappe.session.user)
	if pt is None:
		return True
	if isinstance(doc, str):
		doc = frappe.get_doc("Customer", doc)
	tersimpan_ = frappe.db.get_value("Customer", doc.name, ["bpt_perusahaan", "bpt_data_contoh"], as_dict=True) if (
		doc.name and not doc.is_new()) else None
	if not doc.is_new() and not tersimpan_:
		return False  # a name that isn't stored: never judged on the values sent
	sumber = tersimpan_ or doc
	if ptype in BACA_PTYPE and sumber.get("bpt_data_contoh"):
		return True
	return sumber.get("bpt_perusahaan") in pt


def tersimpan(doc, ptype=None, user=None) -> bool:
	"""has_permission, first for Workstation and Delivery Note (Paket Max writes them, setup.TULIS): a change to a stored
	record is judged on the record as stored. Frappe checks write on the values the request sent, so a sent `company` or
	`plant_floor` of the user's own passed, and permlevel 1 then put the stored one back: another company's DO
	cancelled and taken over, another company's station status changed (leak hunt 2026-12-09). A DO is written only
	beside a BPT role: an SPBE has no cylinders to ship."""
	user = user or frappe.session.user
	if ptype in BACA_PTYPE or _bebas(user):
		return True
	if doc.doctype == "Delivery Note" and not set(PERAN_BPT) & set(frappe.get_roles(user)):
		return False
	if doc.is_new() or not frappe.db.exists(doc.doctype, doc.name):
		return True  # a new record: Frappe's User Permission check on the sent links is the right one
	if doc.doctype == "Workstation":  # Frappe lets an empty link through: a station with no site is nobody's
		situs = _situs_saya(user)
		if situs is not None and frappe.db.get_value("Workstation", doc.name, "plant_floor") not in situs:
			return False
	# read on the stored record: the user's Company / Plant Floor / Workstation permissions on what is in the database
	return boleh(doc.doctype, "read", doc=doc.name, user=user)


# DocType -> its Plant Floor link that User Permissions scope (kondisi_situs)
KOLOM_SITUS = {"Retest Tabung": "plant_floor", "Tabung LPG": "bpt_terakhir"}


def kondisi_situs(user=None, doctype=None) -> str:
	"""permission_query_conditions for Retest Tabung and Tabung LPG: `AND <link> IN (the user's Plant Floor
	permissions)`, beside Frappe's own `(ifnull(<link>, '') = '' OR <link> IN (...))`. Frappe's OR keeps MariaDB off
	the link's index: an owner's list read every retest (0.96 s, its count 0.49 s; load test 2026-11-19). The same
	permissions as Frappe's (applicable to this DocType or to all), so the scope only narrows: a row with an empty link,
	which Frappe lets through, is hidden from a scoped user (the field is required on Retest Tabung and always set on
	Tabung LPG). No permission (Pertamina, Administrator, System Manager): no condition, as Frappe."""
	kolom = KOLOM_SITUS.get(doctype)
	if not kolom:
		return ""
	izin = frappe.permissions.get_user_permissions(user or frappe.session.user).get("Plant Floor", [])
	situs = sorted({p.get("doc") for p in izin if not p.get("applicable_for") or p.get("applicable_for") == doctype})
	if not situs:
		return ""
	return f"`tab{doctype}`.`{kolom}` in ({', '.join(frappe.db.escape(p) for p in situs)})"


def _nama_laporan(nama) -> str:
	"""The report Frappe runs for `nama`: MariaDB finds a Report by its name in any case, so "downtime analysis" ran
	Downtime Analysis past every exact-case check here (leak hunt 2026-10-31); a Custom Report runs its reference."""
	r = frappe.db.get_value("Report", nama, ["name", "report_type", "reference_report"], as_dict=True) if nama and isinstance(nama, str) else None
	if not r:
		return nama
	return r.reference_report if r.report_type == "Custom Report" and r.reference_report else r.name


def _filter_laporan(report: str, filters):
	"""A scoped user's report: its company filter is one of its own (a stock report without one gets the user's default
	company: refusing an owner of several PTs was an error dialog), a warehouse filter one it may read."""
	report = _nama_laporan(report)
	izin = frappe.permissions.get_user_permissions(frappe.session.user)
	up = izin.get("Company", [])
	companies = [p.doc for p in up]
	# Frappe filters Downtime Analysis' rows by their workstation only, and export_query runs it without `laporan`: a user
	# with no station yet has no downtime of its own, so its range starts after any (an empty report, not every company's).
	# Before the company rule: a Pemantau SPBE holds stations and no company
	kosong = report == "Downtime Analysis" and not izin.get("Workstation") and (
		companies or izin.get("Plant Floor") or _situs_saya(frappe.session.user) is not None
	)
	if not companies and not kosong:
		return filters
	f = json.loads(filters) if isinstance(filters, str) else dict(filters or {})
	if not isinstance(f, dict):
		frappe.throw(TOLAK, frappe.PermissionError)
	if kosong:
		f["from_date"] = "9999-12-31"
	if not companies:
		return json.dumps(f)
	if f.get("company") or report in STOK:
		if f.get("company") not in companies:
			if f.get("company"):
				frappe.throw(TOLAK, frappe.PermissionError)
			f["company"] = next((p.doc for p in up if p.is_default), companies[0])
	for key in ("warehouse", "parent_warehouse"):
		for wh in f.get(key) if isinstance(f.get(key), list) else [f.get(key)]:
			if wh and not boleh("Warehouse", "read", doc=wh):
				frappe.throw(TOLAK, frappe.PermissionError)
	return json.dumps(f)


@frappe.whitelist()
@frappe.read_only()
def laporan(report_name, filters=None, user=None, ignore_prepared_report=False, custom_columns=None, is_tree=False,
	parent_field=None, are_default_filters=True, js_filters=None, skip_total_calculation=False):
	"""frappe.desk.query_report.run, whose rows Frappe filters per user but whose chart some reports build from every
	row (Downtime Analysis): a scoped user's chart is rebuilt from its own rows. Its stop reasons are translated. A user
	with no station has no rows of its own: `_filter_laporan` empties its range (Frappe's row filter let every row through)."""
	from frappe.desk.query_report import run

	if not _bebas(frappe.session.user):
		user = None  # rows as the asking user, never another one (saring pops it too)
		filters = _filter_laporan(report_name, filters)  # also here, so no in-process caller skips it
	res = run(report_name, filters, user, ignore_prepared_report, custom_columns, is_tree, parent_field, are_default_filters,
		js_filters, skip_total_calculation)
	nama = _nama_laporan(report_name)
	if nama == "Downtime Analysis":  # a Data column, so Desk shows the Select value as stored: in English
		for r in res.get("result") or []:
			if isinstance(r, dict) and r.get("stop_reason"):
				r["stop_reason"] = frappe._(r["stop_reason"])
	if nama == "Downtime Analysis" and res.get("chart") and not _bebas(frappe.session.user):
		from erpnext.manufacturing.report.downtime_analysis.downtime_analysis import get_chart_data

		rows = [frappe._dict(r) for r in res.get("result") or [] if isinstance(r, dict) and r.get("workstation")]
		res["chart"] = get_chart_data(rows, None)
	return res


# ERPNext endpoints with no permission check of their own: checked here, then ERPNext's function
@frappe.whitelist()
def cari_global(text, start=0, limit=20, doctype=""):
	"""global_search.search (the search bar's "search for" results): Frappe checks only that the user may read the
	doctype, so an owner was shown other BPTs' DOs and warehouses. Keeps the records the user may read and that still
	exist (the index keeps rows of records rolled back or deleted by SQL)."""
	from frappe.utils.global_search import search

	return [
		r for r in search(text, start, limit, doctype)
		if frappe.db.exists(r.doctype, r.name) and boleh(r.doctype, "read", doc=r.name)
	]


@frappe.whitelist()
def stok_lantai(warehouse, start=0, item_code=None, item_group=None):
	"""Plant Floor's Stock Summary tab (plant_floor.get_stock_summary)."""
	from erpnext.manufacturing.doctype.plant_floor.plant_floor import get_stock_summary

	if not boleh("Warehouse", "read", doc=warehouse):
		return []  # Pertamina reads no stock, an owner no other company's: the form's Stock Summary stays empty, no error
	return get_stock_summary(warehouse, start=start, item_code=item_code, item_group=item_group)


@frappe.whitelist()
def stok_bin(item_code, warehouse, company=None, include_child_warehouses=False):
	"""get_item_details.get_bin_details: the stock of one item in one warehouse."""
	from erpnext.stock.get_item_details import get_bin_details

	frappe.has_permission("Warehouse", "read", doc=warehouse, throw=True)
	return get_bin_details(item_code, warehouse, company, include_child_warehouses)


BARU_LANTAI = "new-plant-floor-"  # Frappe's name for a Plant Floor form not saved yet


@frappe.whitelist()
def stasiun_lantai(**kwargs):
	"""workstation.get_workstations: the Plant Floor visual's stations and their status."""
	from erpnext.manufacturing.doctype.workstation.workstation import get_workstations

	pf = kwargs.get("plant_floor")
	# an unsaved Plant Floor form asks with its temporary name: the read check answered 404 and a red dialog for a
	# System Manager on the cloud (e2e crawl, 2026-11-06). Only that name shape, so no other name becomes an oracle
	if isinstance(pf, str) and pf.startswith(BARU_LANTAI) and not frappe.db.exists("Plant Floor", pf):
		return []
	if not pf or not boleh("Plant Floor", "read", doc=pf):  # without a plant it lists every station
		frappe.throw(TOLAK, frappe.PermissionError)
	if not boleh("Workstation"):  # the station board is Max (Pro and Pertamina have no station screens): none
		return []
	kwargs.pop("cmd", None)
	baris = get_workstations(**kwargs)
	for b in baris:  # ERPNext's board template prints the status as is, no __(): "Production" (Abel 2026-10-28)
		if isinstance(b, dict) and b.get("status"):
			b["status"] = frappe._(b["status"])
	return baris


def dn_web(doc, ptype="read", user=None, verbose=False):
	"""has_website_permission for Delivery Note. Frappe needs every hook to agree; ERPNext's lets any DO through whose
	customer the user can read (the sample customer is shared), so a print or the /shipments page would show another
	company's DO. A DO is visible to whoever may read it in Desk."""
	return boleh("Delivery Note", "read", doc=doc, user=user)


# SPBE Gate data (Phase 4): Pertamina reads every SPBE, a Pertamina MOR user its MOR's, an SPBE's owner and operator
# (Pemilik SPBE, SPBE User; Setelan Akses `data_kendaraan`, 2026-11-24) the gate rows linked (`SPBE.plant_floor`) to one
# of their own Plant Floors, nobody else anything. A gate row with no Plant Floor is Pertamina's, MOR's and System
# Manager's only. Frappe's User Permission filter knows no MOR and no gate row's Plant Floor, so the scope is two
# hooks per DocType (hooks.py), like Alokasi Tabung's. The boundary is never a switch: Setelan Akses only narrows it
SPBE_DATA = (
	"Perusahaan SPBE",
	"Kendaraan SPBE",
	"Awak SPBE",
	"Dokumen SPBE",
	"Kunjungan SPBE",
	"Transaksi SPBE",
	"Override SPBE",
	"Ketidaksesuaian SPBE",
	"Event Palang SPBE",
)
# per SPBE like SPBE_DATA but not replicated: the SPBE's stock book (GR/GI, bpt.spbe.gi) and its gate events
# (bpt.kejadian)
SPBE_LAIN = ("Mutasi Stok SPBE", "Kejadian Gate SPBE")
# master data scoped by `mor`, not by one SPBE (Abel 2026-12-16): a MOR makes them on the cloud and every SPBE of that MOR
# knows them. A gate-made row gets its SPBE's MOR (patch master_spbe_mor). Tag RFID SPBE is not gate data: System
# Manager's DocPerm only, scoped the same way as a second layer
MASTER_MOR = ("Perusahaan SPBE", "Kendaraan SPBE", "Awak SPBE", "Tag RFID SPBE")


def lingkup_spbe(user: str) -> None | str | list[str]:
	"""The SPBE gate rows `user` reads: None every one (Administrator, System Manager, Pertamina); a MOR ("MOR 3") for
	a Pertamina MOR user whose `bpt_mor` is one of MOR ("" without a valid one); for Pemilik SPBE, SPBE User, Admin SPBE and Pemantau SPBE the
	codes of the gate rows whose `plant_floor` is one of the user's Plant Floor permissions (a list, maybe empty);
	"" none for anyone else (a BPT-only owner or operator included)."""
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or roles & {"System Manager", PERTAMINA}:
		return None
	if PERTAMINA_MOR in roles:
		mor = frappe.db.get_value("User", user, "bpt_mor") or ""
		return mor if mor in {f"MOR {n}" for n in MOR} else ""
	if roles & {*PERAN_SPBE, PEMANTAU_SPBE}:
		return kode_situs(user)
	return ""


def kode_situs(user: str) -> list[str]:
	"""The gate rows linked to the user's own Plant Floor permissions. A row without plant_floor never matches `in`:
	Pertamina's, MOR's and System Manager's only."""
	situs = {p.doc for p in frappe.permissions.get_user_permissions(user).get("Plant Floor", [])}
	return sorted(frappe.get_all("SPBE", filters={"plant_floor": ("in", sorted(situs))}, pluck="name")) if situs else []


def gerbang_admin(user: str) -> list[str]:
	"""The SPBE gate rows an Admin SPBE writes at (Abel 2026-12-22): those linked to its own Plant Floor permissions,
	judged by its own Has Role rows (never `frappe.get_roles`: Administrator holds every role). [] for anyone else."""
	from bpt.replikasi import akun

	return kode_situs(user) if ADMIN_SPBE in akun.peran_user(user) else []


def _spbe_di(kolom: str, lingkup: str | list[str]) -> str:
	"""SQL: the SPBE code in `kolom` is within `lingkup` (a MOR or a list of codes, escaped); nothing matches "1=0"."""
	if isinstance(lingkup, list):
		return f"{kolom} in ({', '.join(frappe.db.escape(k) for k in lingkup)})" if lingkup else "1=0"
	if not lingkup:
		return "1=0"
	return f"{kolom} in (select `name` from `tabSPBE` where `mor` = {frappe.db.escape(lingkup)})"


def kondisi_spbe(user=None) -> str:
	"""permission_query_conditions of SPBE."""
	lingkup = lingkup_spbe(user or frappe.session.user)
	if lingkup is None:
		return ""
	if isinstance(lingkup, str):
		return f"`tabSPBE`.`mor` = {frappe.db.escape(lingkup)}" if lingkup else "1=0"
	return _spbe_di("`tabSPBE`.`name`", lingkup)


def mor_lingkup(lingkup: str | list[str]) -> list[str]:
	"""The MORs a `lingkup_spbe` answer (not None) covers: its MOR, or the MORs of its SPBE codes."""
	if isinstance(lingkup, list):
		return sorted(set(frappe.get_all("SPBE", filters={"name": ("in", lingkup)}, pluck="mor")) - {None, ""}) if lingkup else []
	return [lingkup] if lingkup else []


def awak_terbagi(p: str, lingkup: list[str]) -> str:
	"""SQL: the crew row (column prefix `p`, e.g. "`tabAwak SPBE`.") is one an SPBE's owner or operator with these gate
	codes may see: MOR-made, its own gate's, shared once (`dibagi_mor`) or its gate's "Daftar dari tablet" on now. A
	crew name another gate typed and never shared stays that gate's (leak hunt 2026-12-22, personal data)."""
	return (
		f"(ifnull({p}`spbe`, '') = '' or {_spbe_di(f'{p}`spbe`', lingkup)} or {p}`dibagi_mor` = 1"
		f" or {p}`spbe` in (select `name` from `tabSPBE` where `daftar_tablet` = 1))"
	)


def awak_boleh(spbe, dibagi, lingkup: list[str]) -> bool:
	"""`awak_terbagi` for one stored crew's `spbe` and `dibagi_mor`."""
	return bool(not spbe or spbe in lingkup or dibagi or frappe.db.get_value("SPBE", spbe, "daftar_tablet"))


def kondisi_data_spbe(user=None, doctype=None) -> str:
	"""permission_query_conditions of the SPBE_DATA and MASTER_MOR DocTypes (Frappe passes `doctype`; without one, none).
	A master row is read by its `mor`: an SPBE's owner and operator read their SPBEs' MORs' masters (a crew only under
	`awak_terbagi`)."""
	lingkup = lingkup_spbe(user or frappe.session.user)
	if lingkup is None:
		return ""
	if doctype in MASTER_MOR:
		mor = mor_lingkup(lingkup)
		if not mor:
			return "1=0"
		syarat = f"`tab{doctype}`.`mor` in ({', '.join(frappe.db.escape(m) for m in mor)})"
		if doctype == "Awak SPBE" and isinstance(lingkup, list):
			syarat += f" and {awak_terbagi('`tabAwak SPBE`.', lingkup)}"
		return syarat
	if doctype not in SPBE_DATA and doctype not in SPBE_LAIN:
		return "1=0"
	return _spbe_di(f"`tab{doctype}`.`spbe`", lingkup)


def kondisi_langkah(user=None) -> str:
	"""permission_query_conditions of Langkah Kunjungan, a second layer: Frappe's qb engine already scopes a child
	list by the parent's conditions and a single row by `has_child_permission` on the parent; this holds the visit's
	rule should Frappe go back to db_query, which checked only the parent's read (review of Phase 4 Task 1)."""
	lingkup = lingkup_spbe(user or frappe.session.user)
	if lingkup is None:
		return ""
	syarat = _spbe_di("k.`spbe`", lingkup)
	if syarat == "1=0":
		return syarat
	return (
		"`tabLangkah Kunjungan`.`parenttype` = 'Kunjungan SPBE' and `tabLangkah Kunjungan`.`parent` in "
		f"(select k.`name` from `tabKunjungan SPBE` k where {syarat})"
	)


def boleh_spbe(doc, ptype=None, user=None) -> bool:
	"""has_permission of SPBE, SPBE_DATA and Langkah Kunjungan (its visit's SPBE): the same rule per row. The
	Langkah branch is a second layer: Frappe judges a child row by `has_child_permission` on its parent visit first."""
	lingkup = lingkup_spbe(user or frappe.session.user)
	if lingkup is None:
		return True
	if not lingkup:
		return False
	if doc.doctype in MASTER_MOR:
		if doc.doctype == "Awak SPBE" and isinstance(lingkup, list) and not awak_boleh(doc.get("spbe"), doc.get("dibagi_mor"), lingkup):
			return False
		return bool(doc.get("mor")) and doc.mor in mor_lingkup(lingkup)
	if doc.doctype == "SPBE":
		spbe, punya = doc.name, doc.mor
	else:
		spbe = doc.spbe if doc.doctype in (*SPBE_DATA, *SPBE_LAIN) else frappe.db.get_value("Kunjungan SPBE", doc.parent, "spbe")
		punya = None
	if not spbe:
		return False
	if isinstance(lingkup, list):
		return spbe in lingkup
	return (punya or frappe.db.get_value("SPBE", spbe, "mor")) == lingkup


def ditolak(fn, siapa):
	try:
		fn()
	except frappe.PermissionError:
		frappe.clear_messages()
		return
	raise AssertionError(f"{siapa}: {fn} was not refused")


def tanpa_cakupan() -> list[str]:
	"""Enabled users `_tanpa_cakupan_saya` would refuse, judged from the database: a `TERCAKUP` / Paket Max
	holder with no Company or no Plant Floor permission (owners too, L1), and a Pertamina MOR or Pemantau SPBE (without those
	roles) with no Plant Floor permission. Pertamina reads every BPT anyway. Without the refusal they would see
	every BPT."""
	bpt_peran = {*TERCAKUP, MAX}
	roles: dict[str, set] = {}
	saring_peran = {"role": ("in", (*bpt_peran, PERTAMINA_MOR, PEMANTAU_SPBE, PERTAMINA)), "parenttype": "User"}
	for r in frappe.get_all("Has Role", filters=saring_peran, fields=["parent", "role"]):
		roles.setdefault(r.parent, set()).add(r.role)
	izin: dict[str, set] = {}
	saring_izin = {"allow": ("in", ("Company", "Plant Floor"))}
	for up in frappe.get_all("User Permission", filters=saring_izin, fields=["user", "allow"]):
		izin.setdefault(up.user, set()).add(up.allow)

	def kosong(u, rs):
		if PERTAMINA in rs or not rs & (bpt_peran | {PERTAMINA_MOR, PEMANTAU_SPBE}):
			return False
		ada = izin.get(u, set())
		if not rs & bpt_peran:
			return "Plant Floor" not in ada
		return "Company" not in ada or "Plant Floor" not in ada  # owners too (L1)

	return sorted(
		u
		for u, rs in roles.items()
		if u != "Administrator" and kosong(u, rs) and frappe.db.get_value("User", u, "enabled")
	)


def _cek_anak(minta):
	"""A child row read on its own (leak hunt 2026-11-14): Frappe's has_child_permission judged it by the parent
	DocType only, so any Delivery Note or Retest Tabung reader opened another BPT's row by name, and
	`has_permission(child, doc=<name>)` answered for it. Replays every door `saring` shuts and Tabung Dikirim's own
	load_from_db; no SPBE DocType, so it runs on main too."""
	from frappe.client import get as ambil

	from bpt import setup

	situs = {s["kode"]: s for s in setup.SITUS}
	smd, mbd = situs["SMD"], situs["MBD"]

	def baris(dt, company=None, pf=None):
		if pf:
			induk = frappe.get_all("Retest Tabung", filters={"plant_floor": pf}, pluck="name", limit=1)
		else:
			induk = frappe.get_all("Delivery Note", filters={"company": company}, pluck="name", limit=20)
		nama = frappe.db.get_value(dt, {"parent": ("in", induk or [""])}, "name")
		assert nama, f"no {dt} row of {company or pf}: run bpt.setup.seed_demo first"
		return nama

	dikirim = {k: baris("Tabung Dikirim", company=s["company"]) for k, s in (("SMD", smd), ("MBD", mbd))}
	item_smd = baris("Delivery Note Item", company=smd["company"])
	jejak = {k: baris("Jejak Proses Tabung", pf=s["pf"]) for k, s in (("SMD", smd), ("MBD", mbd))}

	def sebagai(user, fungsi):
		frappe.set_user(user)
		try:
			return fungsi()
		finally:
			frappe.set_user("Administrator")
			frappe.local.form_dict = frappe._dict()

	def baca(dt, nama):
		try:
			ambil(dt, nama)
		except frappe.PermissionError:
			frappe.clear_messages()
			return False
		return True

	m = "/api/method/"
	for user in (mbd["operator"], mbd["pemilik"]):
		assert MAX in frappe.get_roles(user) and boleh("Delivery Note", user=user), f"{user} must read DOs (Max)"
		# the controllers' own load_from_db (muat_induk), behind saring's refusal
		for dt, punya in (("Tabung Dikirim", dikirim), ("Jejak Proses Tabung", jejak)):
			assert not sebagai(user, lambda: baca(dt, punya["SMD"])), f"{user} opens SMD's {dt} by frappe.client.get"
			assert sebagai(user, lambda: baca(dt, punya["MBD"])), f"{user} can't open its own {dt}"
		for dt, nama in (("Tabung Dikirim", dikirim["SMD"]), ("Delivery Note Item", item_smd),
			("Jejak Proses Tabung", jejak["SMD"])):
			assert sebagai(user, lambda: minta(m + "frappe.client.get", doctype=dt, name=nama)), (
				f"{user} reads {dt} {nama} by frappe.client.get"
			)
		# prints: a child row is judged by its parent DocType alone there too, so every print door refuses a table
		dni = "Delivery Note Item"
		for path, form in (
			("/printview", {"doctype": dni, "name": item_smd, "format": "Standard"}),
			("/printview/", {"doctype": dni, "name": item_smd, "format": "Standard"}),
			(m + "frappe.utils.print_format.download_pdf", {"doctype": dni, "name": item_smd}),
			(m + "bpt.cetak.pdf", {"doctype": dni, "name": item_smd}),
			(m + "frappe.utils.print_format.download_multi_pdf", {"doctype": dni, "name": json.dumps([item_smd])}),
			(m + "frappe.utils.print_format.download_multi_pdf", {"doctype": json.dumps({dni: [item_smd]}), "name": "x"}),
			(m + "frappe.www.printview.get_html_and_style", {"doc": dni, "name": item_smd}),
		):
			assert sebagai(user, lambda: minta(path, **form)), f"{user} prints {dni} {item_smd} through {path}"
		do_mbd = frappe.db.get_value("Tabung Dikirim", dikirim["MBD"], "parent")
		assert not sebagai(user, lambda: minta("/printview", doctype="Delivery Note", name=do_mbd, format="Standard")), (
			f"{user} can't print its own DO {do_mbd}"
		)

	def cetak_anak(dt, nama):
		from bpt import cetak

		try:
			cetak.pdf(dt, nama)
		except frappe.PermissionError:
			frappe.clear_messages()
			return False
		return True

	# cetak's own layer, behind saring: a direct call (a job, a future caller) refuses a table too
	for dt, nama in (("Jejak Proses Tabung", jejak["SMD"]), ("Delivery Note Item", item_smd)):
		assert not sebagai(mbd["operator"], lambda: cetak_anak(dt, nama)), f"cetak.pdf prints SMD's {dt} for the MBD operator"
	# Pertamina reads every Retest Tabung, still no child row on its own
	assert sebagai(setup.PERTAMINA_USER, lambda: minta(m + "frappe.client.get", doctype="Jejak Proses Tabung",
		name=jejak["SMD"])), "Pertamina reads a Jejak row by frappe.client.get"
	assert not sebagai(setup.PERTAMINA_USER, lambda: minta(m + "frappe.desk.form.load.getdoc", doctype="Retest Tabung",
		name=frappe.db.get_value("Jejak Proses Tabung", jejak["SMD"], "parent"))), "Pertamina's Retest Tabung form is refused"
	for user in (mbd["operator"], setup.MOR_USER):
		nama = jejak["SMD"] if user != setup.MOR_USER else jejak["MBD"]  # mor3 is MOR 3: MBD is MOR 1
		dt = "Jejak Proses Tabung"
		for path, form in (
			(m + "frappe.client.has_permission", {"doctype": dt, "docname": nama}),
			(m + "frappe.client.get_doc_permissions", {"doctype": dt, "docname": nama}),
			(m + "frappe.realtime.has_permission", {"doctype": dt, "name": nama}),
			(m + "frappe.desk.form.load.getdoc", {"doctype": dt, "name": nama}),
			(m + "frappe.desk.form.load.get_docinfo", {"doctype": dt, "name": nama}),
			# a parent in `doctype`, the child in `doc`: get_docinfo judges `doc`
			(m + "frappe.desk.form.load.get_docinfo", {
				"doctype": "Retest Tabung", "doc": frappe.as_json({"doctype": dt, "name": nama}),
			}),
			(m + "frappe.client.get/", {"doctype": dt, "name": nama}),  # v1 drops what follows a "/"
			("/api/method/run", {"cmd": "frappe.client.get", "doctype": dt, "name": nama}),
			(f"/api/resource/{dt}/{nama}", {}),
			(f"/api/v2/document/{dt}/{nama}", {}),
			(f"/api/v2/document/{dt}/{nama}/copy", {}),
		):
			assert sebagai(user, lambda: minta(path, **form)), f"{user} reaches {dt} {nama} through {path}"
	# what a parent form needs stays open: the list of its rows with parent=, and the parent itself
	assert not sebagai(mbd["operator"], lambda: minta(
		m + "frappe.client.get_list", doctype="Tabung Dikirim", parent="Delivery Note", fields='["name"]'
	)), "a child list with parent= is refused"
	assert not sebagai(mbd["operator"], lambda: minta(
		m + "frappe.desk.form.load.getdoc", doctype="Delivery Note",
		name=frappe.db.get_value("Tabung Dikirim", dikirim["MBD"], "parent"),
	)), "the operator's own DO form is refused"
	assert not sebagai(mbd["operator"], lambda: minta(
		m + "frappe.desk.form.load.getdoc", doctype="Retest Tabung",
		name=frappe.db.get_value("Jejak Proses Tabung", jejak["MBD"], "parent"),
	)), "the operator's own Retest Tabung form (with its Jejak rows) is refused"


def _cek_situs():
	"""kondisi_situs against made-up User Permissions: Frappe's applicable_for rule, escaping, no condition without one."""
	asli = frappe.permissions.get_user_permissions
	izin = {"Plant Floor": [{"doc": "A"}, {"doc": "B'x", "applicable_for": "Tabung LPG"}, {"doc": "C", "applicable_for": "Workstation"}]}
	frappe.permissions.get_user_permissions = lambda user=None: izin
	try:
		assert kondisi_situs("x", "Retest Tabung") == "`tabRetest Tabung`.`plant_floor` in ('A')", kondisi_situs("x", "Retest Tabung")
		assert kondisi_situs("x", "Tabung LPG") == f"`tabTabung LPG`.`bpt_terakhir` in ('A', {frappe.db.escape("B'x")})"
		assert kondisi_situs("x", "Downtime Entry") == "", "kondisi_situs on a DocType it doesn't know"
		izin["Plant Floor"] = [{"doc": "C", "applicable_for": "Workstation"}]
		assert kondisi_situs("x", "Retest Tabung") == "", "a permission for another DocType only must not narrow (Frappe's rule)"
		izin.clear()
		assert kondisi_situs("x", "Retest Tabung") == "", "no Plant Floor permission (Pertamina): no condition"
	finally:
		frappe.permissions.get_user_permissions = asli
	hook = frappe.get_hooks("permission_query_conditions")
	assert all("bpt.peran.kondisi_situs" in hook.get(dt, []) for dt in KOLOM_SITUS), (
		"kondisi_situs is not hooked: restart bench start, then clear-cache")


def _cek_tembolok():
	"""Dasbor Proses and Rekap Harian through the screens' cache (bpt/ingatan.py), before _check writes anything (a writing
	transaction skips the cache): an operator after Pertamina warmed it gets its own BPT's figures only, nothing of
	another BPT, and Pertamina after it every BPT again (leak hunt 2026-11-19)."""
	from bpt import api, dasbor, setup
	from bpt.bpt.report.rekap_harian.rekap_harian import execute

	assert not frappe.db.transaction_writes, "_cek_tembolok must run before _check's first write"
	pf = dict(frappe.get_all("Plant Floor", filters={"bpt_kode": ("in", ["SMD", "MBD"])}, fields=["bpt_kode", "name"], as_list=True))
	assert len(pf) == 2, "run bpt.setup.seed_demo first"
	rentang = {"from_date": "2000-01-01", "to_date": "2100-01-01"}

	def sebaran(d):  # every retest falls in one bucket of the gas histogram
		return sum(next(g for g in d["grafik"] if g["judul"] == "Sisa gas per tabung (kg)")["data"]["datasets"][0]["values"])

	try:
		for user in (setup.PERTAMINA_USER, setup.OPERATOR, setup.PERTAMINA_USER):
			frappe.set_user(user)
			n = frappe.db.count("Retest Tabung", {"plant_floor": ("in", api.bpt_terlihat())})
			assert user != setup.OPERATOR or api.bpt_terlihat() == [pf["SMD"]], "the SMD operator reads another BPT"
			for _ in range(2):  # the second answer comes from the cache
				assert sebaran(dasbor.data(**rentang)) == n, (user, "Dasbor through the cache")
				assert execute(dict(rentang))[4][0]["value"] == n, (user, "Rekap Harian through the cache")
		frappe.set_user(setup.OPERATOR)
		assert not dasbor.data(**rentang, plant_floor=pf["MBD"])["ada"], "the SMD operator got MBD's Dasbor"
		assert not execute({**rentang, "plant_floor": pf["MBD"]})[1], "the SMD operator got MBD's Rekap Harian"
	finally:
		frappe.set_user("Administrator")


def _cek_satu_pilihan():
	"""`satu_pilihan`: the SMD operator has one of each place, MOR 3 one MOR and several BPTs, Pertamina every MOR; an owner of
	two PTs one BPT but two sites."""
	from bpt import setup

	try:
		for user, ada, tidak in (
			(setup.OPERATOR, {"Lokasi", "BPT", "Company", "Warehouse", "MOR"}, set()),
			(setup.MOR_USER, {"MOR"}, {"Lokasi", "BPT"}),
			(setup.PERTAMINA_USER, set(), {"Lokasi", "BPT", "MOR"}),
			("pemilik@sumedang.test", {"BPT", "MOR"}, {"Lokasi", "Company"}),
		):
			frappe.set_user(user)
			satu = satu_pilihan()
			assert ada <= set(satu) and not tidak & set(satu), (user, satu)
			assert "BPT" not in ada or satu["BPT"] == "PT Sumedang Indah", (user, satu)
	finally:
		frappe.set_user("Administrator")


def _cek_dasbor(pfs: set, user: str):
	"""Dasbor Proses as the current user: every figure from its own BPTs only (dasbor.data runs SQL over bpt_terlihat)."""
	from bpt import dasbor

	akhir = frappe.db.sql("select max(tanggal) from `tabRetest Tabung` where plant_floor in %s", [list(pfs)])[0][0]
	assert dasbor.hari_terakhir()["to_date"] == str(akhir), (user, dasbor.hari_terakhir())
	d = dasbor.data("2000-01-01", "2100-01-01")
	g = {x["judul"]: x["data"] for x in d["grafik"]}
	# Rekonsiliasi (sample BPTs only): cards, the per-day gaps and the per-hour line agree with each other and with SQL
	contoh = frappe.get_all("Plant Floor", filters={"name": ("in", list(pfs)), "bpt_data_contoh": 1}, pluck="name")
	kartu = {k["label"]: int(k["value"].replace(".", "")) for k in d["kartu"] if k["label"].startswith(("Tabung masuk", "Siklus", "Selisih"))}
	if contoh:
		masuk = frappe.db.count("Retest Tabung", {"plant_floor": ("in", contoh)})
		assert kartu["Tabung masuk (BPT contoh)"] == masuk, (user, "Rekonsiliasi: Tabung masuk", kartu, masuk)
		assert kartu["Selisih evakuasi"] == abs(masuk - kartu["Siklus mesin evakuasi"]), (user, kartu)
		harian = g["Selisih per hari per mesin"]["datasets"]
		assert all(v >= 0 for ds in harian for v in ds["values"]) and sum(harian[0]["values"]) >= kartu["Selisih evakuasi"], (user, kartu)
		jam = next(x for x in d["grafik"] if x["judul"].startswith("Tabung masuk vs siklus mesin"))["data"]["datasets"]
		akhir_contoh = frappe.db.sql("select max(tanggal) from `tabRetest Tabung` where plant_floor in %s", [contoh])[0][0]
		di_akhir = frappe.db.sql("""select count(*) from `tabRetest Tabung` where plant_floor in %s and tanggal = %s
			and waktu_baca is not null""", [contoh, akhir_contoh])[0][0]
		assert jam[0]["values"][-1] == di_akhir, (user, "Rekonsiliasi: the per-hour line ends at the last day's count")
		assert jam[0]["values"] == sorted(jam[0]["values"]) and jam[1]["values"] == sorted(jam[1]["values"]), (user, "cumulative")
	else:
		assert not kartu and not any(j.startswith(("Tabung masuk vs", "Selisih per hari")) for j in g), (user, "Rekonsiliasi on a real BPT")
	n, bocor, blast, dicat = frappe.db.sql("""select count(*), sum(alasan_afkir = 'Bocor'),
		sum(ifnull(alasan_afkir, '') not in ('Bocor', 'Pengembangan') and ifnull(kelas, '') != 'R1'), sum(tebal_cat > 0)
		from `tabRetest Tabung` where plant_floor in %s""", [list(pfs)])[0]
	jumlah = lambda judul, i=None: sum(sum(ds["values"]) for k, ds in enumerate(g[judul]["datasets"]) if i in (None, k))  # noqa: E731
	assert jumlah("Sisa gas per tabung (kg)") == n, (user, "gas histogram")
	assert jumlah("Tabung bocor per hari") == bocor and jumlah("Sandblast per hari", 0) == blast, user
	assert jumlah("Sebaran tebal cat (µm)") == dicat, (user, "paint histogram")
	kode = set(frappe.get_all("Plant Floor", filters={"name": ("in", list(pfs))}, pluck="bpt_kode"))
	assert (set(g["Gas dibuang per BPT (kg)"]["labels"]) == kode) if len(pfs) > 1 else "Gas dibuang per BPT (kg)" not in g, user


def _cek_nonaktif(pf: str, pertamina: str):
	"""A deactivated bengkel (`Plant Floor.bpt_nonaktif`, Abel 2026-11-06) is marked "Nonaktif" on BPT Live's map
	(`api.peta`), its Alokasi row and Rekap Harian's Status column. Writes inside _check's rollback."""
	from frappe.desk.query_report import run

	from bpt import alokasi, api, utils

	frappe.set_user(pertamina)
	sites = api.peta()["sites"]
	assert sites and all(type(s.get("nonaktif")) is bool for s in sites), "api.peta sends no nonaktif per site"
	assert not any(s["nonaktif"] for s in sites), "a seeded BPT is nonaktif: reactivate it (bengkel.aktifkan)"
	frappe.set_user("Administrator")
	utils.relax_snapshot_isolation()  # MariaDB 1020 on the document save
	doc = frappe.get_doc("Plant Floor", pf)
	doc.bpt_nonaktif = 1
	doc.save(ignore_permissions=True)
	frappe.set_user(pertamina)
	assert {s["name"] for s in api.peta()["sites"] if s["nonaktif"]} == {pf}, "api.peta: the deactivated BPT is not nonaktif"
	frappe.set_user("Administrator")
	# on the save itself (peran.ubah), and still after a migrate's sinkron
	assert frappe.db.get_value(alokasi.DT, {"plant_floor": pf}, "nonaktif") == 1, (
		"its Alokasi row is not nonaktif on save (peran.ubah; restart bench start after a hooks.py edit?)")
	alokasi.sinkron()
	assert frappe.db.get_value(alokasi.DT, {"plant_floor": pf}, "nonaktif") == 1, "its Alokasi row is not nonaktif"
	assert not frappe.db.count(alokasi.DT, {"nonaktif": 1, "plant_floor": ("!=", pf)}), "another Alokasi row is nonaktif"
	frappe.set_user(pertamina)
	rows = run("Rekap Harian", {"from_date": "2000-01-01", "to_date": "2100-01-01"})["result"]
	assert any(r["plant_floor"] == pf for r in rows), "no Rekap Harian row for the deactivated BPT"
	assert all(r.get("status") == ("Nonaktif" if r["plant_floor"] == pf else "") for r in rows), "Rekap Harian's Status"
	frappe.set_user("Administrator")
	doc.reload()
	doc.bpt_nonaktif = 0
	doc.save(ignore_permissions=True)
	assert not frappe.db.count(alokasi.DT, {"nonaktif": 1}), "reactivated, its Alokasi row stays nonaktif"


SPBE_UJI = (  # (kode, MOR, a visit's name) of the two test SPBEs `_cek_spbe` inserts inside _check's rollback
	("CEK-SPBE-1", "MOR 1", "0b5c1f0e-1111-4c1e-9a11-000000000001"),
	("CEK-SPBE-3", "MOR 3", "0b5c1f0e-3333-4c1e-9a11-000000000003"),
)


def _cek_spbe_gerbang(pemilik: str, operator: str, minta=None):
	"""SPBE data (Phase 4): Pertamina reads every SPBE and its visits, a MOR user its MOR's only (an empty
	`bpt_mor`: none), owners and operators nothing. Writes inside _check's rollback."""
	from bpt import setup

	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	assert frappe.db.exists("DocType", "SPBE"), "no DocType SPBE: run bench --site bpt.localhost migrate"
	ingin = {
		"permission_query_conditions": {
			"SPBE": "bpt.peran.kondisi_spbe",
			**{dt: "bpt.peran.kondisi_data_spbe" for dt in SPBE_DATA},
			"Langkah Kunjungan": "bpt.peran.kondisi_langkah",
		},
		"has_permission": {dt: "bpt.peran.boleh_spbe" for dt in ("SPBE", *SPBE_DATA, "Langkah Kunjungan")},
	}
	for hook, per_dt in ingin.items():
		h = frappe.get_hooks(hook)
		for dt, fungsi in per_dt.items():
			# first: the scope; Setelan Akses's switch (akses.kondisi / boleh_doc) may follow it
			assert (h.get(dt) or [None])[0] == fungsi, (
				f"hooks.py {hook}[{dt}] is {h.get(dt)}, want [{fungsi}, …] (keep _SPBE_DATA in step)")
	frappe.set_user("Administrator")
	# no HTML in a SPBE's typed text: it is replicated (the copy stops on a `<`) and drawn on screens
	# (Frappe's own validate_name refuses `<`/`>` in a name; the kode case checks one it lets through)
	for field, nilai in (("kode", "CEK&1"), ("nama_spbe", "SPBE <b>"), ("kota", "Kota ' Co")):
		isi = {"doctype": "SPBE", "kode": "CEK-SPBE-HTML", "nama_spbe": "SPBE Uji", "mor": "MOR 1", field: nilai}
		try:
			frappe.get_doc(isi).insert(ignore_permissions=True)
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"SPBE.{field} {nilai!r} was stored")
	langkah = {}
	for kode, mor, nama in SPBE_UJI:
		frappe.get_doc({"doctype": "SPBE", "kode": kode, "nama_spbe": f"SPBE Uji {kode}", "mor": mor}).insert(
			ignore_permissions=True
		)
		k = frappe.get_doc(
			{"doctype": "Kunjungan SPBE", "name": nama, "spbe": kode, "flow": "RECEIVING", "langkah": [{"jenis": "qc"}]}
		).insert(ignore_permissions=True)
		langkah[kode] = k.langkah[0].name
	kode_uji = [k for k, _, _ in SPBE_UJI]
	nama_uji = [n for _, _, n in SPBE_UJI]

	def lihat_langkah(user):
		"""The test visits' steps `user` lists as a child table (`frappe.client.get_list` with parent_doctype)."""
		from frappe.client import get_list

		frappe.set_user(user)
		try:
			baris = get_list(
				"Langkah Kunjungan", fields=["name"], filters={"parent": ("in", nama_uji)},
				parent="Kunjungan SPBE", limit_page_length=0,
			)
			return {b["name"] for b in baris}
		except frappe.PermissionError:
			frappe.clear_messages()
			return set()
		finally:
			frappe.set_user("Administrator")

	assert lihat_langkah(setup.PERTAMINA_USER) == set(langkah.values()), "Pertamina must read every visit's steps"
	assert lihat_langkah(setup.MOR_USER) == {langkah["CEK-SPBE-3"]}, (
		f"mor3 lists another MOR's steps: {lihat_langkah(setup.MOR_USER)} (restart bench start after a hooks.py edit?)"
	)
	for user in (pemilik, operator):
		assert lihat_langkah(user) == set(), f"{user} lists SPBE visit steps"
	langkah_1 = frappe.get_doc("Langkah Kunjungan", langkah["CEK-SPBE-1"])
	assert not boleh_spbe(langkah_1, "read", setup.MOR_USER), "mor3 may read MOR 1's step"
	assert boleh_spbe(frappe.get_doc("Langkah Kunjungan", langkah["CEK-SPBE-3"]), "read", setup.MOR_USER)
	# Frappe's own door for a child row: judged through its parent visit (has_child_permission)
	assert not frappe.has_permission("Langkah Kunjungan", doc=langkah_1, user=setup.MOR_USER), (
		"frappe.has_permission lets mor3 read MOR 1's step"
	)
	frappe.clear_messages()
	langkah_3 = frappe.get_doc("Langkah Kunjungan", langkah["CEK-SPBE-3"])
	assert frappe.has_permission("Langkah Kunjungan", doc=langkah_3, user=setup.MOR_USER), "mor3 can't read its step"

	def lihat(user):
		"""(SPBEs, visits) of the test rows `user` lists; a refusal counts as none."""
		frappe.set_user(user)
		try:
			return (
				set(frappe.get_list("SPBE", filters={"name": ("in", kode_uji)}, pluck="name")),
				set(frappe.get_list("Kunjungan SPBE", filters={"name": ("in", nama_uji)}, pluck="name")),
			)
		except frappe.PermissionError:
			frappe.clear_messages()
			return set(), set()
		finally:
			frappe.set_user("Administrator")

	assert lihat(setup.PERTAMINA_USER) == (set(kode_uji), set(nama_uji)), "Pertamina must read every SPBE and visit"
	assert lihat(setup.MOR_USER) == ({"CEK-SPBE-3"}, {SPBE_UJI[1][2]}), (
		f"mor3 must read MOR 3's SPBE only: {lihat(setup.MOR_USER)} (restart bench start after a hooks.py edit?)"
	)
	for user in (pemilik, operator):
		assert lihat(user) == (set(), set()), f"{user} reads SPBE data"
	assert not frappe.has_permission("Kunjungan SPBE", doc=SPBE_UJI[0][2], user=setup.MOR_USER), (
		"mor3 may open MOR 1's visit"
	)
	frappe.clear_messages()
	assert frappe.has_permission("Kunjungan SPBE", doc=SPBE_UJI[1][2], user=setup.MOR_USER), "mor3 can't open its visit"
	# pemilik.smd also owns CNR (Pemilik SPBE): a list of the gate rows linked to its sites, none of the test rows
	assert lingkup_spbe(setup.PERTAMINA_USER) is None and lingkup_spbe(setup.MOR_USER) == "MOR 3", "lingkup_spbe"
	assert lingkup_spbe(operator) == "" and not set(lingkup_spbe(pemilik) or []) & set(kode_uji), "lingkup_spbe"
	mor = frappe.db.get_value("User", setup.MOR_USER, "bpt_mor")
	frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", "", update_modified=False)
	try:
		assert lihat(setup.MOR_USER) == (set(), set()), "a MOR user with no bpt_mor reads SPBE data"
	finally:
		frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", mor, update_modified=False)
	assert kondisi_data_spbe(setup.MOR_USER) == "1=0", "kondisi_data_spbe without a doctype must be 1=0"
	_cek_bentrok_hop(pemilik, kode_uji)
	_cek_spbe_pintu(nama_uji, minta)


def _cek_bentrok_hop(pemilik: str, kode_uji: list):
	"""Leak hunt 2026-12-16: `bentrok_dengan` points at another SPBE's document. As a Link, a list field or filter
	`bentrok_dengan.company_name` joined that row past its scope (Frappe checks only the DocType's read on a join); it
	is plain Data now. mor3 and an SPBE owner list, count and filter through it and learn nothing of the other row."""
	import uuid

	from frappe.desk import reportview

	from bpt import setup

	rahasia = "PT Rahasia Hop Uji"
	asing = frappe.get_doc(
		{
			"doctype": "Dokumen SPBE", "name": str(uuid.uuid4()), "spbe": kode_uji[0], "type": "LO", "number": "HOP/1",
			"company_name": rahasia, "status": "OPEN",
		}
	).insert(ignore_permissions=True)
	tempat = [(setup.MOR_USER, kode_uji[1])]
	milik = lingkup_spbe(pemilik)
	if milik:
		tempat.append((pemilik, milik[0]))
	else:
		print("peran._check: SMD's owner has no SPBE gate row; the owner's join case is skipped (run SPBE Demo once)")
	for user, spbe in tempat:
		frappe.get_doc(
			{
				"doctype": "Dokumen SPBE", "name": str(uuid.uuid4()), "spbe": spbe, "type": "LO", "number": "HOP/1",
				"company_name": "PT Sendiri", "status": "OPEN", "bentrok_dengan": asing.name,
			}
		).insert(ignore_permissions=True)
		pintu = (
			lambda: frappe.get_list("Dokumen SPBE", fields=["name", "bentrok_dengan.company_name"], limit_page_length=0),
			lambda: frappe.get_list(
				"Dokumen SPBE", filters=[["bentrok_dengan.company_name", "=", rahasia]], pluck="name", limit_page_length=0
			),
			lambda: frappe.get_list(
				"Dokumen SPBE", filters=[["bentrok_dengan.spbe", "=", kode_uji[0]]], pluck="name", limit_page_length=0
			),
			lambda: _reportview(
				reportview.get, doctype="Dokumen SPBE", fields='["`tabDokumen SPBE`.`name`", "bentrok_dengan.company_name"]'
			),
			lambda: _reportview(
				reportview.get_count, doctype="Dokumen SPBE", filters=json.dumps([["bentrok_dengan.company_name", "=", rahasia]])
			),
		)
		frappe.set_user(user)
		try:
			for i, fn in enumerate(pintu):
				try:
					hasil = fn()
				except Exception:  # a refused or unknown field: nothing learned
					frappe.clear_messages()
					continue
				teks = frappe.as_json(hasil)
				assert rahasia not in teks, (
					f"{user}: door {i} reads the other SPBE's document through bentrok_dengan: {teks[:300]}"
				)
				if i in (1, 2):
					assert hasil == [], f"{user}: door {i} filters on the other SPBE's document: {hasil}"
				if i == 4:
					assert not hasil, f"{user}: get_count through bentrok_dengan answered {hasil}"
		finally:
			frappe.set_user("Administrator")


def _reportview(fungsi, **form):
	"""Call a reportview method the way Desk does (it reads frappe.form_dict)."""
	frappe.local.form_dict = frappe._dict(form)
	try:
		return fungsi()
	finally:
		frappe.local.form_dict = frappe._dict()


def _cek_spbe_pintu(nama_uji: list, minta):
	"""Frappe's other list doors over the test rows of `_cek_spbe` (Phase 4 Task 2 review, extra 6): a child list of
	Jejak Proses Tabung, reportview's count, the sidebar's group-by count, a child get_value, the doctype-wide room.
	Each guards against a Frappe change (e.g. back to db_query, which checked only the parent's read)."""
	from frappe.client import get_list, get_value
	from frappe.desk.listview import get_group_by_count
	from frappe.desk.reportview import get_count

	from bpt import setup

	situs = {s["kode"]: s for s in setup.SITUS}
	rtb = {k: frappe.db.get_value("Retest Tabung", {"plant_floor": situs[k]["pf"]}, "name") for k in ("SMD", "MBD")}
	assert all(rtb.values()), f"no SMD or MBD retest: run bpt.setup.seed_demo first ({rtb})"
	mor_spbe_3 = set(frappe.get_all("SPBE", filters={"mor": "MOR 3"}, pluck="name"))

	def sebagai(user, fungsi):
		frappe.set_user(user)
		try:
			return fungsi()
		finally:
			frappe.set_user("Administrator")
			frappe.local.form_dict = frappe._dict()

	for user, kode in ((situs["MBD"]["operator"], "MBD"), (setup.MOR_USER, "SMD")):
		induk = sebagai(user, lambda: {r["parent"] for r in get_list(
			"Jejak Proses Tabung", parent="Retest Tabung", fields=["parent"],
			filters={"parent": ("in", list(rtb.values()))}, limit_page_length=0,
		)})
		assert induk == {rtb[kode]}, f"{user} lists Jejak rows of {induk}, want only {rtb[kode]}"

	def hitung():
		frappe.local.form_dict = frappe._dict(doctype="Kunjungan SPBE", filters=json.dumps({"name": ["in", nama_uji]}))
		return get_count()

	assert sebagai(setup.MOR_USER, hitung) == 1, "mor3's reportview count holds another MOR's visit"
	grup = sebagai(setup.MOR_USER, lambda: get_group_by_count("Kunjungan SPBE", "[]", "spbe"))
	assert {g["name"] for g in grup} <= mor_spbe_3 and "CEK-SPBE-3" in {g["name"] for g in grup}, (
		f"mor3's group-by count holds another MOR's SPBE: {grup}"
	)
	lain = sebagai(setup.MOR_USER, lambda: get_value(
		"Langkah Kunjungan", "name", {"parent": SPBE_UJI[0][2]}, parent="Kunjungan SPBE"
	))
	assert not lain, f"mor3 reads MOR 1's visit step by get_value: {lain}"
	# a child row opened on its own (frappe.client.get, /api/resource): Frappe judged it by the parent DocType only
	# (a standalone child has no parent_doc), so every reader of the parent read another tenant's rows (Task 4 extra 5)
	from frappe.client import get as ambil
	from frappe.model.document import Document

	jejak = {k: frappe.db.get_value("Jejak Proses Tabung", {"parent": r}, "name") for k, r in rtb.items()}
	step_1 = frappe.db.get_value("Langkah Kunjungan", {"parent": SPBE_UJI[0][2]}, "name")
	for user, dt, nama in (
		(situs["MBD"]["operator"], "Jejak Proses Tabung", jejak["SMD"]),
		(setup.MOR_USER, "Langkah Kunjungan", step_1),
	):
		def baca(dt=dt, nama=nama):
			try:
				ambil(dt, nama)
			except frappe.PermissionError:
				frappe.clear_messages()
				return False
			return True

		assert not sebagai(user, baca), f"{user} opens {dt} {nama} of another tenant by frappe.client.get"
	assert sebagai(situs["MBD"]["operator"], lambda: bool(ambil("Jejak Proses Tabung", jejak["MBD"]))), "own Jejak row"
	assert isinstance(frappe.get_doc("Langkah Kunjungan", step_1).parent_doc, Document), "a loaded step has no parent"
	if minta:
		frappe.set_user(setup.MOR_USER)
		try:
			assert minta("/api/method/frappe.realtime.has_permission", doctype="Kunjungan SPBE", name=""), (
				"mor3 may join the doctype-wide Kunjungan SPBE room"
			)

			def ruang(nama):  # the SPBE's doc room (Data Kendaraan's live door): saring, then Frappe's own check
				if minta("/api/method/frappe.realtime.has_permission", doctype="SPBE", name=nama):
					return False
				from frappe.realtime import has_permission as boleh_ruang

				try:
					return boleh_ruang("SPBE", nama)
				except frappe.PermissionError:
					frappe.clear_messages()
					return False

			assert not ruang("CEK-SPBE-1"), "mor3 may join MOR 1's SPBE doc room"
			assert ruang("CEK-SPBE-3"), "mor3 can't join its own SPBE doc room"
			# a visit step by name on every single-record door (follow-ups Task 3, item 8): `has_permission(child,
			# doc=<name>)` was an exists-only oracle; saring refuses a table there, Langkah Kunjungan like Jejak
			m, dt = "/api/method/", "Langkah Kunjungan"
			for path, form in (
				(m + "frappe.client.has_permission", {"doctype": dt, "docname": step_1}),
				(m + "frappe.client.get_doc_permissions", {"doctype": dt, "docname": step_1}),
				(m + "frappe.realtime.has_permission", {"doctype": dt, "name": step_1}),
				(m + "frappe.desk.form.load.getdoc", {"doctype": dt, "name": step_1}),
				(m + "frappe.desk.form.load.get_docinfo", {"doctype": dt, "name": step_1}),
				(m + "frappe.desk.form.load.get_docinfo", {
					"doctype": "Kunjungan SPBE", "doc": frappe.as_json({"doctype": dt, "name": step_1}),
				}),
				(m + "frappe.client.get", {"doctype": dt, "name": step_1}),
				(f"/api/resource/{dt}/{step_1}", {}),
				(f"/api/v2/document/{dt}/{step_1}", {}),
				(f"/api/v2/document/{dt}/{step_1}/copy", {}),
			):
				assert minta(path, **form), f"mor3 reaches {dt} {step_1} through {path}"
		finally:
			frappe.set_user("Administrator")
			frappe.local.form_dict = frappe._dict()


def _check():
	"""Each seeded user sees exactly its own BPTs, through lists, reports, the twin and the APIs; Pertamina sees every
	BPT but no stock. Read-only: `bench --site bpt.localhost execute bpt.peran._check` (after setup.seed_demo)."""
	from frappe.desk.query_report import run
	from werkzeug.exceptions import HTTPException
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import api, blokir, pengiriman, setup

	_cek_situs()
	_cek_tembolok()
	_cek_satu_pilihan()

	def minta(path, verb="GET", **form):  # saring on a request as Frappe would route it; True = refused
		frappe.local.request = Request(EnvironBuilder(path=path, method=verb).get_environ())
		frappe.local.form_dict = frappe._dict(form)
		try:
			blokir.tolak()
			saring()
			return False
		except (frappe.PermissionError, HTTPException):  # blokir answers a refused web page with its 404 page
			frappe.clear_messages()
			return True
		finally:
			frappe.local.request = None

	def jalan_pintas(user, pf, lain_company):  # the sweep of 2026-10-21: other spellings of refused paths
		m = "/api/method/"
		assert minta("/api/v2/method/Stock Entry/get_bin_details", item_code=stok.TABUNG, warehouse="x"), user
		assert minta("/api/v2/method/Company/get_children"), user
		assert minta("/api/v2/method/Delivery Note/update_delivery_note_status", "POST", docname="x", status="Closed"), user
		assert minta(m + "erpnext.stock.utils.get_stock_balance/", item_code=stok.TABUNG), user
		assert minta(m + "frappe.desk.treeview.get_children/x"), user
		assert minta(f"/api/v2/document/Plant Floor/{pf}/method/make_stock_entry"), user
		assert minta(f"/api/resource/Plant Floor/{pf}", run_method="make_stock_entry"), user
		assert minta("/orders/") and minta("/Orders"), user
		# aliases and go-betweens (recheck 2026-10-21): judged by the function, and the method a mapper is asked to call
		assert minta(m + "frappe.model.mapper.make_mapped_doc", method="erpnext.stock.utils.get_latest_stock_qty",
			source_name=stok.TABUNG), user
		assert minta(m + "frappe.model.mapper.map_docs", method="frappe.desk.doctype.number_card.number_card.create_number_card",
			source_names="[]", target_doc="{}"), user
		assert minta(m + "frappe.client.search_widget", doctype="Delivery Note Item",
			query="erpnext.controllers.queries.get_filtered_child_rows") is False and "query" not in frappe.form_dict, user
		minta(m + "frappe.model.create_new.get_user_permissions", user="Administrator")
		assert frappe.form_dict.get("user") == user, "get_user_permissions alias not pinned"
		assert minta("/api/v2/method/Stock Entry/get_bin_details"), user  # an alias of an overridden method
		if lain_company:
			assert minta(m + "bpt.peran.laporan", report_name="Stock Ledger", filters=json.dumps({"company": lain_company})), user
			assert minta(m + "frappe.desk.query_report.run/", report_name="Stock Ledger", filters=json.dumps({"company": lain_company})), user
		assert minta(m + "frappe.desk.query_report.export_query", "POST",
			form_params=json.dumps({"report_name": "Stock Balance", "file_format_type": "Excel"})), user
		assert minta(m + DILARANG[1], "POST", report_name="Stock Balance", filters="{}"), f"{user}: a background report"
		assert not minta(m + "frappe.desk.form.load.getdoc", doctype="Plant Floor", name=pf), user

	situs = {s["kode"]: s for s in setup.SITUS if s["pemilik"] and s["jenis"] == "BPT"}  # the BPTs with demo owners and operators
	# every seeded site of a demo user: SMD's owner also owns the sample SPBE (its other PT)
	milik = lambda user: {x["pf"] for x in setup.SITUS if user in (x["pemilik"], x["operator"]) and frappe.db.exists("Plant Floor", x["pf"])}  # noqa: E731
	semua = frappe.get_all("Plant Floor", filters=BPT, pluck="name")
	assert len(semua) >= 2, "run bpt.setup.seed_demo first"
	assert not tanpa_cakupan(), f"BPT users without a Company and a Plant Floor permission see every BPT: {tanpa_cakupan()}"
	hasil = {}
	# no search index rows for the throwaway records: a worker moves the queue into __global_search (MyISAM) after the rollback
	cari, frappe.local.conf.disable_global_search = frappe.local.conf.get("disable_global_search"), 1
	try:
		# an operator whose BPTs are all another company's gets no BPT, never every BPT: atur's [] is none,
		# None is all (fix round 2 I5); with no BPT it has no scope, so saring refuses it outright
		cek, smd, mbd = "cek-peran-kosong@contoh.invalid", situs["SMD"], situs["MBD"]
		frappe.get_doc({"doctype": "User", "email": cek, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}]}).insert(ignore_permissions=True)
		atur(cek, smd["company"], [])
		assert not frappe.db.count("User Permission", {"user": cek, "allow": "Plant Floor"}), (
			"atur([]) gave every BPT")
		frappe.db.set_value("Company", smd["company"], "bpt_paket", "Max")  # rolled back at the end
		atur(cek, smd["company"], [])
		assert MAX not in set(frappe.get_all("Has Role", filters={"parent": cek}, pluck="role")), (
			"atur gave Paket Max to an operator with no BPT (J4)")
		_tulis(cek, {("Company", smd["company"]), ("Plant Floor", mbd["pf"])})
		sinkron(cek)
		assert not frappe.db.count("User Permission", {"user": cek, "allow": "Plant Floor"}), (
			"sinkron widened an operator with only foreign BPTs")
		assert cek in tanpa_cakupan() and _tanpa_cakupan_saya(cek), (
			"an operator with no BPT is not refused as scope-less")
		frappe.set_user(cek)
		assert minta("/api/method/frappe.client.get_list", doctype="Retest Tabung"), (
			"a BPT-less operator listed retests")
		frappe.set_user("Administrator")
		frappe.delete_doc("User", cek, force=True, ignore_permissions=True)
		# J5: a Pertamina MOR who also holds BPT User, with a Company but no BPT permission, is listed too
		cek_mor = "cek-peran-mor@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_mor, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}, {"role": PERTAMINA_MOR}]}).insert(ignore_permissions=True)
		_tulis(cek_mor, {("Company", smd["company"])})
		assert _tanpa_cakupan_saya(cek_mor) and cek_mor in tanpa_cakupan(), (
			"tanpa_cakupan missed a MOR + BPT User")
		frappe.delete_doc("User", cek_mor, force=True, ignore_permissions=True)
		# J1: an operator scoped in Desk, a Company and then a Plant Floor permission (no manual sinkron),
		# gets the BPT's stations and Paket Max, and its downtime list stays inside them
		cek_desk = "cek-peran-desk@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_desk, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}]}).insert(ignore_permissions=True)
		for allow, nilai in (("Company", smd["company"]), ("Plant Floor", smd["pf"])):
			frappe.get_doc({"doctype": "User Permission", "user": cek_desk, "allow": allow,
				"for_value": nilai, "apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
		ws_smd = set(frappe.get_all("Workstation", filters={"plant_floor": smd["pf"]}, pluck="name"))
		ws_cek = set(frappe.get_all("User Permission", filters={"user": cek_desk, "allow": "Workstation"},
			pluck="for_value"))
		assert ws_smd and ws_cek == ws_smd, (
			f"a Desk-scoped operator got stations {len(ws_cek)} of {len(ws_smd)}")
		peran_desk = set(frappe.get_all("Has Role", filters={"parent": cek_desk}, pluck="role"))
		assert MAX in peran_desk, "no Paket Max on Max"
		frappe.clear_cache(user=cek_desk)
		frappe.set_user(cek_desk)
		mati = {d.workstation
			for d in frappe.get_list("Downtime Entry", fields=["workstation"], limit_page_length=0)}
		frappe.set_user("Administrator")
		assert mati <= ws_smd, (
			f"a Desk-scoped operator listed other BPTs' downtime: {sorted(mati - ws_smd)[:5]}")
		frappe.delete_doc("User", cek_desk, force=True, ignore_permissions=True)
		# K1: an owner of a Max company with no BPT yet gets no Paket Max: with no Workstation permission its
		# downtime list (no company field) would be every BPT's. A bare Company row (db_insert: no chart of
		# accounts), rolled back
		kosong = "Cek Peran Tanpa BPT"
		frappe.get_doc({"doctype": "Company", "company_name": kosong, "abbr": "CPTB",
			"default_currency": "IDR", "country": "Indonesia", "bpt_paket": "Max"}).db_insert()
		cek_pemilik = "cek-peran-pemilik@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_pemilik, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": PEMILIK}]}).insert(ignore_permissions=True)
		atur(cek_pemilik, kosong)
		assert MAX not in set(frappe.get_all("Has Role", filters={"parent": cek_pemilik}, pluck="role")), (
			"atur gave Paket Max to an owner with no BPT (K1)")
		frappe.clear_cache(user=cek_pemilik)
		frappe.set_user(cek_pemilik)
		try:
			mati = frappe.get_list("Downtime Entry", pluck="name", limit_page_length=0)
		except frappe.PermissionError:
			frappe.clear_messages()
			mati = []
		frappe.set_user("Administrator")
		assert not mati, f"an owner with no BPT listed {len(mati)} downtime entries (K1)"
		# L1: an owner with a Company but no Plant Floor permission is scope-less: Retest Tabung and Tabung
		# LPG link only a Plant Floor, so Frappe would list every BPT's rows. Refused outright (fail closed)
		assert _tanpa_cakupan_saya(cek_pemilik) and cek_pemilik in tanpa_cakupan(), (
			"an owner with no BPT is not scope-less (L1)")
		frappe.set_user(cek_pemilik)
		for dt in ("Retest Tabung", "Tabung LPG"):
			assert minta("/api/method/frappe.client.get_list", doctype=dt), (
				f"an owner with no BPT listed {dt} (L1)")
		frappe.set_user("Administrator")
		frappe.delete_doc("User", cek_pemilik, force=True, ignore_permissions=True)
		# L1: an owner whose only BPT moved to another company keeps its Company permission and loses the BPT:
		# refused, never every BPT's rows. Plant Floor's company is set only once in a form, so by SQL plus
		# the next sinkron (migrate's); moved back afterwards
		frappe.db.set_value("Plant Floor", mbd["pf"], "company", smd["company"])
		sinkron(mbd["pemilik"])
		try:
			assert not frappe.db.count("User Permission", {"user": mbd["pemilik"], "allow": "Plant Floor"}), (
				"an owner kept a BPT that moved to another company (L1)")
			frappe.clear_cache(user=mbd["pemilik"])
			assert _tanpa_cakupan_saya(mbd["pemilik"]), "an owner whose BPT moved away is not scope-less (L1)"
			frappe.set_user(mbd["pemilik"])
			for dt in ("Retest Tabung", "Tabung LPG"):
				assert minta("/api/method/frappe.client.get_list", doctype=dt), (
					f"an owner whose BPT moved away listed {dt} (L1)")
		finally:
			frappe.set_user("Administrator")
			frappe.db.set_value("Plant Floor", mbd["pf"], "company", mbd["company"])
			sinkron(mbd["pemilik"])
		pf_pemilik = set(frappe.get_all("User Permission",
			filters={"user": mbd["pemilik"], "allow": "Plant Floor"}, pluck="for_value"))
		assert pf_pemilik == {mbd["pf"]}, "moving the BPT back did not restore its owner's scope"
		# K2: an unmarked operator's Plant Floor permission edited in Desk to another company's BPT re-runs
		# sinkron: no station of that BPT, and it doesn't see it
		cek_edit = "cek-peran-edit@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_edit, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}]}).insert(ignore_permissions=True)
		atur(cek_edit, smd["company"], smd["pf"])
		up = frappe.get_doc("User Permission", {"user": cek_edit, "allow": "Plant Floor"})
		up.for_value = mbd["pf"]
		up.save(ignore_permissions=True)
		ws_mbd = set(frappe.get_all("Workstation", filters={"plant_floor": mbd["pf"]}, pluck="name"))
		ws_cek = set(frappe.get_all("User Permission", filters={"user": cek_edit, "allow": "Workstation"},
			pluck="for_value"))
		assert not ws_cek & ws_mbd and ws_cek <= ws_smd, (
			f"an edited Plant Floor permission kept or gave stations: {len(ws_cek)} (K2)")
		pf_cek = set(frappe.get_all("User Permission", filters={"user": cek_edit, "allow": "Plant Floor"},
			pluck="for_value"))
		assert mbd["pf"] not in pf_cek, (
			"sinkron kept another company's Plant Floor permission after an edit (K2)")
		ws_pf = {frappe.db.get_value("Workstation", w, "plant_floor") for w in ws_cek}
		assert ws_pf <= pf_cek, (
			f"stations of {sorted(ws_pf - pf_cek)} stayed after their Plant Floor permission was edited (K2)")
		frappe.clear_cache(user=cek_edit)
		frappe.set_user(cek_edit)
		try:
			terlihat = set(api.bpt_terlihat())
		except frappe.PermissionError:
			frappe.clear_messages()
			terlihat = set()
		frappe.set_user("Administrator")
		assert mbd["pf"] not in terlihat, (
			"an edited Plant Floor permission let an operator see another company's BPT (K2)")
		frappe.delete_doc("User", cek_edit, force=True, ignore_permissions=True)
		for s in situs.values():
			lain = [x for x in semua if x != s["pf"]]
			for user in (s["pemilik"], s["operator"]):
				frappe.set_user(user)
				lihat = lambda dt, field: set(frappe.get_list(dt, pluck=field, distinct=True))  # noqa: E731
				assert lihat("Plant Floor", "name") == milik(user), (user, lihat("Plant Floor", "name"))
				assert lihat("Retest Tabung", "plant_floor") == {s["pf"]}, user
				assert lihat("Tabung LPG", "bpt_terakhir") <= {s["pf"], None}, user
				assert lihat("Workstation", "plant_floor") == milik(user), user
				ws = lihat("Workstation", "name")
				assert {d.workstation for d in frappe.get_list("Downtime Entry", fields=["workstation"])} <= ws, user
				assert lihat("Stock Entry", "company") == {s["company"]} and lihat("Delivery Note", "company") <= {s["company"]}, user
				assert api.default_plant_floor() == s["pf"] and [x["name"] for x in api.peta()["sites"]] == [s["pf"]], user
				assert all(x["workstation"] for x in api.twin_snapshot(s["pf"])["stations"]), f"{user} (Max) lost the station links"
				for pf in lain:
					try:
						api.twin_snapshot(pf)
						raise AssertionError(f"{user} read the twin of {pf}")
					except frappe.PermissionError:
						frappe.clear_messages()
				other = {frappe.db.get_value("Plant Floor", pf, "company") for pf in lain}
				for company in other:
					try:
						pengiriman.isi(5, company)
						raise AssertionError(f"{user} listed {company}'s cylinders")
					except frappe.PermissionError:
						frappe.clear_messages()
				assert frappe.has_permission("Stock Settings", "read"), f"{user}'s Stock Entry form can't read Stock Settings"
				pt = {frappe.db.get_value("Plant Floor", pf, "company") for pf in milik(user)}
				for r in cari_global("Gudang BPT"):  # the search bar listed every company's gudang and DOs
					assert r.doctype != "Warehouse" or frappe.db.get_value("Warehouse", r.name, "company") in pt, (user, r.name)
				# query reports: rows only through their Link columns
				dt = run("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"})["result"]
				assert {r.get("workstation") for r in dt if isinstance(r, dict)} <= ws, user
				sp = run("Stock Projected Qty", {"company": s["company"]})["result"]
				assert {r.get("warehouse") for r in sp if isinstance(r, dict) and r.get("warehouse")} <= {stok.gudang(s["company"])}, user
				# the leak hunt's paths (2026-10-20): reports held to the user's company, ERPNext endpoints checked
				dt = laporan("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"})
				assert set((dt.get("chart") or {}).get("data", {}).get("labels", [])) <= ws, (user, dt.get("chart"))
				# the name in another case is the same report (MariaDB), and gets the same holds (leak hunt 2026-10-31)
				rentang = json.dumps({"from_date": "2000-01-01", "to_date": "2100-01-01"})
				assert not minta("/api/method/frappe.desk.query_report.run", report_name="downtime analysis", filters=rentang), user
				dt = laporan(**frappe.form_dict)
				assert {r.get("workstation") for r in dt["result"] if isinstance(r, dict)} <= ws, user
				assert set((dt.get("chart") or {}).get("data", {}).get("labels", [])) <= ws, (user, "'downtime analysis' chart")
				assert not minta("/api/method/frappe.desk.query_report.run", report_name="STOCK PROJECTED QTY", filters="{}"), user
				gudang = {r["warehouse"] for r in laporan(**frappe.form_dict)["result"] if isinstance(r, dict) and r.get("warehouse")}
				assert gudang and {frappe.db.get_value("Warehouse", w, "company") for w in gudang} <= pt, (user, "'STOCK PROJECTED QTY'", gudang)
				assert json.loads(_filter_laporan("Stock Projected Qty", {}))["company"] == s["company"]
				for company in other:
					ditolak(lambda c=company: _filter_laporan("Stock Projected Qty", {"company": c}), user)
					ditolak(lambda c=company: _filter_laporan("Stock Ledger", {"company": c}), user)
					assert stok_lantai(stok.gudang(company)) == [], user
					ditolak(lambda c=company: stok_bin(stok.TABUNG, stok.gudang(c)), user)
					assert not dn_web(frappe.get_last_doc("Delivery Note", {"company": company}), user=user), user
				for pf in lain:
					ditolak(lambda p=pf: stasiun_lantai(plant_floor=p), user)
				ditolak(lambda: stasiun_lantai(), user)
				# an unsaved form's temporary name: empty, no 404 dialog (e2e crawl 2026-11-06)
				assert stasiun_lantai(plant_floor=BARU_LANTAI + "abcdefghij") == [], user
				jalan_pintas(user, s["pf"], sorted(other)[0])
				hasil[user] = len(lihat("Retest Tabung", "name"))
				# the lists' scope condition (kondisi_situs, load test 2026-11-19): its own BPT, nothing lost to it
				# an owner of two PTs (SMD's also owns the SPBE CNR) lists both sites: the condition is its whole scope
				lingkup = sorted(frappe.get_all("User Permission", filters={"user": user, "allow": "Plant Floor"},
					pluck="for_value", distinct=True))
				assert s["pf"] in lingkup, user
				assert kondisi_situs(user, "Retest Tabung") == "`tabRetest Tabung`.`plant_floor` in ({})".format(
					", ".join(frappe.db.escape(p) for p in lingkup)), user
				assert hasil[user] == frappe.db.count("Retest Tabung", {"plant_floor": ["in", lingkup]}), (user, "kondisi_situs hid a retest")
				assert len(lihat("Tabung LPG", "name")) == frappe.db.count("Tabung LPG", {"bpt_terakhir": ["in", lingkup]}), (user, "Tabung LPG")
				# Laporan: rows, chart and summary from its own BPT only; the latest day equals BPT Live's KPIs
				rh = run("Rekap Harian", {"from_date": "2000-01-01", "to_date": "2100-01-01"})
				assert {r["plant_floor"] for r in rh["result"]} == {s["pf"]}, user
				assert rh["report_summary"][0]["value"] == hasil[user], (user, rh["report_summary"])
				hari, baris_hari, kpi = api._hari(s["pf"])
				baris = next(r for r in rh["result"] if r["tanggal"] == hari)
				assert (baris["tabung"], baris["lulus"], baris["functional_test"]) == (kpi["processed"], kpi["lulus"], kpi["functional_test"]), user
				assert all(baris[f"jalur_{j.lower()}"] == sum(r.n for r in baris_hari if r.jalur_pas == j) for j in api.LANES[:5]), user
				# Status Stasiun is BPT Live's station table: same stations, statuses and cylinders per station
				snap, ss = api.twin_snapshot(s["pf"]), run("Status Stasiun", {})["result"]
				assert {r["plant_floor"] for r in ss} == {s["pf"]}, user
				assert [(r["no"], r["diproses"]) for r in ss] == [(x["no"], snap["per_station"].get(x["no"], 0)) for x in snap["stations"]], user
				_cek_dasbor({s["pf"]}, user)
		frappe.set_user(setup.PERTAMINA_USER)
		assert set(frappe.get_list("Plant Floor", filters=LOKASI, pluck="name")) == set(
			frappe.get_all("Plant Floor", filters=LOKASI, pluck="name")), "Pertamina doesn't read every site"
		assert {x["name"] for x in api.peta()["sites"]} == set(semua)
		for pf in semua:
			st = api.twin_snapshot(pf)["stations"]
			assert st and not any(x["workstation"] for x in st), f"BPT Live of {pf}: no stations, or a station link Pertamina can't open"
		# no stock, DOs or customers, and no station or downtime screens (2026-10-22): BPT Live reads them through the BPT
		for dt in ("Stock Entry", "Delivery Note", "Customer", "Item", "Stock Ledger Entry", "Warehouse", "Workstation",
				"Workstation Type", "Downtime Entry"):
			assert not frappe.has_permission(dt, "read"), f"Pertamina reads {dt}"
		roles = set(frappe.get_roles())
		assert not any({r.role for r in frappe.get_doc("Desktop Icon", i).roles} & roles for i in ("Manufacturing", "Stock", "AutoERP", "ERPNext")
			if frappe.db.exists("Desktop Icon", i))
		ditolak(lambda: run("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"}), "Pertamina")
		assert minta("/api/method/" + DILARANG[1], "POST", report_name="Stock Balance", filters="{}"), "Pertamina: a background report"
		assert stasiun_lantai(plant_floor=semua[0]) == [], "Pertamina sees the station board"
		# its plan (Jesse 2026-10-22): the twin, Laporan, Alokasi and the Asisten; BPT's sidebar is BPT Live alone, no Beranda
		bpt_items = [{"link_to": "bpt-live"}, {"link_to": "BPT"}, {"type": "Section Break"}, {"link_to": "Retest Tabung"}]
		bi = frappe._dict(workspace_sidebar_item={"bpt": {"items": bpt_items}, "laporan": {}, "alokasi": {}, "manufacturing": {}, "stock": {},
			"spbe": {}}, docs=[])
		boot(bi)
		assert bi.workspace_sidebar_item == {"bpt": {"items": [{"link_to": "bpt-live"}]}, "laporan": {}, "alokasi": {}}, bi.workspace_sidebar_item
		# boot never fails: a BPT sidebar without items, or with an item of another shape (the second drops it)
		bi = frappe._dict(workspace_sidebar_item={"bpt": {"label": "BPT"}, "laporan": {}}, docs=[])
		boot(bi)
		assert bi.workspace_sidebar_item == {"bpt": {"label": "BPT", "items": []}, "laporan": {}}, bi.workspace_sidebar_item
		bi = frappe._dict(workspace_sidebar_item={"bpt": {"items": [1, {"link_to": "bpt-live"}]}, "laporan": {}}, docs=[])
		log_asli = frappe.log_error
		frappe.log_error = lambda *a, **k: None  # nothing written to Error Log by the check
		try:
			boot(bi)
		finally:
			frappe.log_error = log_asli
		assert bi.workspace_sidebar_item == {"laporan": {}}, bi.workspace_sidebar_item
		# the Company filter's permission check failing: boot still answers, with no company (fail closed)
		import bpt.peran as ini

		boleh_asli, ini.boleh = ini.boleh, lambda *a, **k: 1 / 0
		frappe.log_error = lambda *a, **k: None
		try:
			bi = frappe._dict(
				workspace_sidebar_item={"bpt": {"items": bpt_items}, "laporan": {}},
				docs=[{"doctype": ":Company", "name": "x"}, {"doctype": "Lain", "name": "y"}],
			)
			boot(bi)
		finally:
			ini.boleh, frappe.log_error = boleh_asli, log_asli
		assert bi.docs == [{"doctype": "Lain", "name": "y"}], bi.docs
		assert bi.workspace_sidebar_item == {"laporan": {}}, bi.workspace_sidebar_item
		# "Perusahaan (Paket)" and the demo switches moved to the Developer sidebar (2026-11-19; its modes and roles:
		# blokir._check): the BPT and System sidebars no longer carry them, so an owner (who reads Company) never sees
		# the package link
		bpt_link = {i.link_to for i in frappe.get_doc("Workspace Sidebar", "BPT").items}
		assert "Company" not in bpt_link, "the BPT sidebar still links Company: run bench migrate"
		if frappe.db.exists("Workspace Sidebar", "System"):
			sistem = {i.link_to or i.label for i in frappe.get_doc("Workspace Sidebar", "System").items}
			assert not {"Retest Demo", "SPBE Demo", "Demo"} & sistem, "the System sidebar keeps the demo switches: migrate"
		pemilik_mbd = situs["MBD"]["pemilik"]
		# boot's own second layer (leak hunt 2026-11-19): blokir._pangkas may be skipped (bpt_buka_semua) or fail
		for user in (pemilik_mbd, situs["MBD"]["operator"]):
			frappe.set_user(user)
			b = frappe._dict(workspace_sidebar_item={"developer": {"items": [{"type": "Link", "link_to": "Setelan Kamera"}]},
				"bpt": {"items": [{"link_to": "Plant Floor"}, {"link_to": "Company"}]}, "laporan": {}}, docs=[])
			boot(b)
			assert "developer" not in b.workspace_sidebar_item, f"{user} got the Developer sidebar"
			assert "Company" not in [i["link_to"] for i in b.workspace_sidebar_item.get("bpt", {}).get("items", [])], user
		frappe.set_user("Administrator")
		b = frappe._dict(workspace_sidebar_item={"developer": {"items": []}, "spbe": {"items": []}}, docs=[])
		_boot_tertutup(b)
		assert "developer" not in b.workspace_sidebar_item, "_boot_tertutup keeps the Developer sidebar"
		assert "spbe" not in b.workspace_sidebar_item, "_boot_tertutup keeps the SPBE sidebar"
		assert frappe.has_permission("Company", "read", user=pemilik_mbd), "the owner no longer reads Company: drop this test"
		frappe.set_user(pemilik_mbd)  # the list a typed /desk/company opens: its own company, read only
		assert frappe.get_list("Company", pluck="name") == [situs["MBD"]["company"]], "the owner lists another company"
		assert not frappe.has_permission("Company", "write"), "the owner writes Company (its package)"
		for user in (setup.PERTAMINA_USER, setup.MOR_USER):
			assert not frappe.has_permission("Company", "read", user=user), f"{user} reads Company"
		frappe.set_user(setup.PERTAMINA_USER)
		assert not {r.role for r in frappe.get_doc("Workspace", "BPT").roles} & roles, "Pertamina has Beranda"
		for ikon in ("BPT", "Laporan", "Alokasi"):
			assert {r.role for r in frappe.get_doc("Desktop Icon", ikon).roles} & roles, f"Pertamina lost the {ikon} icon"
		assert frappe.has_permission("Retest Tabung", "export"), "Pertamina can't export Laporan to Excel"
		frappe.local.message_log = []
		assert stok_lantai(stok.gudang(situs["SMD"]["company"])) == [], "Pertamina reads a stock summary"
		assert not frappe.local.message_log, "the Plant Floor form shows Pertamina a permission dialog"
		ditolak(lambda: stok_bin(stok.TABUNG, stok.gudang(situs["SMD"]["company"])), "Pertamina")
		# DO numbers are stock and shipping: Tabung LPG.do_terakhir sits on permlevel 1, which Pertamina lacks
		tab = frappe.get_list("Tabung LPG", filters={"status": "Beredar"}, limit=1, pluck="name")[0]
		assert not frappe.get_doc("Tabung LPG", tab).has_permlevel_access_to("do_terakhir"), "Pertamina reads do_terakhir"
		hasil[setup.PERTAMINA_USER] = frappe.db.count("Retest Tabung")
		# Pertamina MOR: operations only, the BPTs of its MOR
		frappe.set_user(setup.MOR_USER)
		mor = frappe.db.get_value("User", setup.MOR_USER, "bpt_mor")
		punya = set(frappe.get_all("Plant Floor", filters=BPT | {"bpt_mor": mor}, pluck="name"))  # its BPTs; its scope: every site
		lokasi = set(frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_mor": mor}, pluck="name"))
		assert punya and set(frappe.get_list("Plant Floor", filters=LOKASI, pluck="name")) == lokasi, (mor, lokasi)
		assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == punya
		assert api.peta()["mor"] == int(mor.split()[-1]) and {x["name"] for x in api.peta()["sites"]} == punya
		for pf in set(semua) - punya:
			ditolak(lambda p=pf: api.twin_snapshot(p), "Pertamina MOR")
		for dt in ("Stock Entry", "Delivery Note", "Warehouse", "Workstation", "Downtime Entry"):
			assert not frappe.has_permission(dt, "read"), f"Pertamina MOR reads {dt}"
		assert not frappe.get_doc("Tabung LPG", frappe.get_list("Tabung LPG", limit=1, pluck="name")[0]).has_permlevel_access_to("do_terakhir")
		hasil[setup.MOR_USER] = len(frappe.get_list("Retest Tabung", pluck="name"))
		jalan_pintas(setup.MOR_USER, sorted(punya)[0], None)
		# its own User record: the MOR is permlevel 1 (System Manager), so a self-chosen MOR is dropped on save
		diri = frappe.get_doc("User", setup.MOR_USER)
		diri.bpt_mor = "MOR 1" if mor != "MOR 1" else "MOR 2"
		diri.save()
		assert frappe.db.get_value("User", setup.MOR_USER, "bpt_mor") == mor, "a MOR user moved itself"
		assert set(frappe.get_all("User Permission", filters={"user": setup.MOR_USER, "allow": "Plant Floor"}, pluck="for_value")) == lokasi
		frappe.set_user("Administrator")  # the role given after the MOR still scopes the user (leak hunt 2026-10-20)
		baru = frappe.get_doc({"doctype": "User", "email": "uji-mor@contoh.test", "first_name": "Uji", "send_welcome_email": 0,
			"bpt_mor": "MOR 1"}).insert(ignore_permissions=True)
		baru.add_roles(PERTAMINA_MOR)
		assert set(frappe.get_all("User Permission", filters={"user": baru.name, "allow": "Plant Floor"}, pluck="for_value")) == set(
			frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_mor": "MOR 1"}, pluck="name")), "role after MOR"
		assert not _tanpa_cakupan_saya(baru.name)
		for user, punya_bpt in ((setup.PERTAMINA_USER, set(semua)), (setup.MOR_USER, punya)):   # Laporan: back for Pertamina
			frappe.set_user(user)
			assert {r["plant_floor"] for r in run("Rekap Harian", {"from_date": "2000-01-01", "to_date": "2100-01-01"})["result"]} == punya_bpt, user
			assert {r["plant_floor"] for r in run("Status Stasiun", {})["result"]} == punya_bpt, user
			_cek_dasbor(punya_bpt, user)
		# Alokasi (Jesse 2026-10-22): Pertamina edits every row, a MOR user its own MOR's, an owner or operator reads its own
		from bpt import alokasi
		from bpt.bengkel import lipat_nama

		frappe.set_user("Administrator")
		assert not alokasi.sinkron(), "sinkron created rows on a second run"
		n_semua = frappe.db.count(alokasi.DT)
		# a row per BPT (UJB under its registered name) and per registered BPT, one where they fold alike
		sebagai = {s["pf"]: s["terdaftar"] for s in setup.SITUS if s["terdaftar"]}
		harap = {lipat_nama(sebagai.get(p, p)) for p in semua} | {lipat_nama(t["nama"]) for t in alokasi.terdaftar()}
		assert n_semua >= len(harap), (n_semua, len(harap))
		mbd_baris = frappe.db.get_value(alokasi.DT, {"plant_floor": situs["MBD"]["pf"]})
		# a renamed Plant Floor (Frappe renames the link, not the row) keeps its one row (audit 2026-10-26)
		frappe.db.sql(f"update `tab{alokasi.DT}` set name = 'BPT UJI LAMA', bpt = 'BPT UJI LAMA' where name = %s", mbd_baris)
		assert not alokasi.sinkron(), "a renamed BPT got a second Alokasi row"
		frappe.db.sql(f"update `tab{alokasi.DT}` set name = %s, bpt = %s where name = 'BPT UJI LAMA'", (mbd_baris, mbd_baris))
		frappe.set_user(setup.PERTAMINA_USER)  # Pertamina's registered list only to its roles (api.peta; not in the bundle)
		# api.peta adds each registered BPT's automation level (the pin colour, alokasi.otomasi_peta)
		def daftar_peta():
			return [{k: v for k, v in t.items() if k != "otomasi"} for t in api.peta()["terdaftar"]]

		def harap_peta(mor=None):  # the list, a site registered under another name (UJB) under its own name (nama_situs)
			exp = [t for t in alokasi.terdaftar() if mor in (None, f"MOR {t['mor']}")]
			alokasi.nama_situs(exp, set(frappe.get_all("Plant Floor", filters=BPT, pluck="name")))
			return exp

		assert daftar_peta() == harap_peta(), "Pertamina gets the whole registered list"
		# UJB (setup.SITUS `terdaftar`): its registered entry carries the site's name, so the map draws no copy beside it
		for s in setup.SITUS:
			if s["terdaftar"] and frappe.db.exists("Plant Floor", s["pf"]):
				nama = {lipat_nama(t["nama"]) for t in daftar_peta()}
				assert lipat_nama(s["pf"]) in nama and lipat_nama(s["terdaftar"]) not in nama, (s["pf"], "a map copy beside it")
		frappe.set_user(setup.PERTAMINA_USER)
		assert len(frappe.get_list(alokasi.DT, pluck="name")) == n_semua, "Pertamina sees every allocation"
		d = frappe.get_doc(alokasi.DT, mbd_baris)
		mor_mbd = d.mor
		d.alokasi_harian, d.annealing, d.mor = 1800, 1, "MOR 2"
		d.save()  # Pertamina writes every row but not its MOR (permlevel 1): Frappe puts it back without a word
		assert frappe.db.get_value(alokasi.DT, mbd_baris, ["mor", "alokasi_harian"]) == (mor_mbd, 1800), "Pertamina moved a row"
		frappe.set_user(setup.MOR_USER)
		mor_ini = frappe.db.get_value("User", setup.MOR_USER, "bpt_mor")
		lihat_mor = frappe.get_list(alokasi.DT, fields=["name", "mor"])
		assert lihat_mor and {r.mor for r in lihat_mor} == {mor_ini}, ("mor3 allocations", {r.mor for r in lihat_mor})
		d = frappe.get_doc(alokasi.DT, lihat_mor[0].name)
		d.alokasi_harian = 900
		d.save()
		# BPT and MOR are permlevel 1, which only System Manager writes: the form shows them read-only (audit 2026-10-26; it
		# used to let them be edited, then refused the save in a dialog); an API save that moves the row is still refused
		assert not any(d.has_permlevel_access_to(f, permission_type="write") for f in ("bpt", "mor")), "mor3 can edit BPT or MOR"
		d.mor = "MOR 1"
		ditolak(d.save, "mor3 moves a row to another MOR")
		exp = harap_peta(mor_ini)
		assert exp and daftar_peta() == exp, "mor3 gets its MOR's registered BPTs, and only those"
		frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", "MOR 1", update_modified=False)  # no registered BPT there
		assert not api.peta()["terdaftar"], "a MOR 1 user gets MOR 3's registered BPTs"
		frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", mor_ini, update_modified=False)
		frappe.set_user("Guest")
		assert not alokasi.terdaftar_terlihat() and alokasi.kondisi() == "1=0", "Guest sees the registered list"
		frappe.set_user(setup.MOR_USER)
		ditolak(lambda: frappe.get_doc(alokasi.DT, mbd_baris).check_permission("read"), "mor3 reads MOR 1's allocation")
		for kode in ("SMD", "MBD"):
			for user in (situs[kode]["pemilik"], situs[kode]["operator"]):
				frappe.set_user(user)
				baris = frappe.get_list(alokasi.DT, fields=["name", "plant_floor"])
				assert [r.plant_floor for r in baris] == [situs[kode]["pf"]], (user, baris)
				assert not api.peta()["terdaftar"], f"{user} gets Pertamina's registered list"
				ditolak(lambda b=baris[0].name: frappe.get_doc(alokasi.DT, b).check_permission("write"), f"{user} writes its allocation")
				# on the cloud (mode sumber) the figures are the copy's (§6.6; leak hunt Task 11): no save path opens them, and a
				# client's `flags` (in_insert would make cek_tulis treat the row as new) never reach the document. Both with a
				# copy connected (the leak hunt's case) and without one (Setelan Akses: no owner or operator holds alokasi_ubah)
				from bpt.replikasi import konfig_uji

				for klien in ({"cek-klien@contoh.invalid": {}}, None):
					with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=klien):
						b = baris[0].name
						sebelum = frappe.db.get_value(alokasi.DT, b, ["alokasi_harian", "annealing", "modified"])
						ditolak(lambda b=b: frappe.client.set_value(alokasi.DT, b, "alokasi_harian", 5), f"{user} sets its allocation (cloud, {klien})")
						simpan = {"doctype": alokasi.DT, "name": b, "alokasi_harian": 0, "annealing": 0, "modified": str(sebelum[2]),
							"flags": {"in_insert": 1, "ignore_validate": 1, "ignore_permissions": 1}}
						ditolak(lambda s=simpan: frappe.client.save(dict(s)), f"{user} saves its allocation with flags (cloud, {klien})")
						assert frappe.db.get_value(alokasi.DT, b, ["alokasi_harian", "annealing", "modified"]) == sebelum, f"{user} changed it"
		# a MOR user (alokasi_ubah on) is refused on the cloud as before while a copy is connected
		frappe.set_user(setup.MOR_USER)
		with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien={"cek-klien@contoh.invalid": {}}):
			b = frappe.get_list(alokasi.DT, filters={"plant_floor": ("is", "set")}, pluck="name", limit=1)[0]
			sebelum = frappe.db.get_value(alokasi.DT, b, ["alokasi_harian", "modified"])
			ditolak(lambda b=b: frappe.client.set_value(alokasi.DT, b, "alokasi_harian", 5), "mor3 sets its allocation (cloud, copy connected)")
			assert frappe.db.get_value(alokasi.DT, b, ["alokasi_harian", "modified"]) == sebelum, "mor3 changed it"
		frappe.set_user("Administrator")
		# the Pro package (Jesse 2026-10-22): retests, cylinders and Laporan stay; BPT Live, the Asisten, stations, downtime,
		# stock and DOs go. Saving the company re-scopes its users (doc_events; after editing hooks.py restart bench start)
		from bpt import asisten

		frappe.set_user("Administrator")
		mbd = situs["MBD"]
		perusahaan = frappe.get_doc("Company", mbd["company"])
		perusahaan.bpt_paket = "Pro"
		perusahaan.save()
		for user in (mbd["pemilik"], mbd["operator"]):
			assert MAX not in frappe.get_roles(user), f"{user} kept {MAX} on Pro (Company doc_event missing: restart bench start?)"
			frappe.set_user(user)
			assert not frappe.get_doc("Page", "bpt-live").is_permitted(), user
			ditolak(lambda: frappe.only_for(asisten.PERAN), user)
			for dt in ("Workstation", "Downtime Entry", "Stock Entry", "Delivery Note", "Item", "Warehouse", "Customer"):
				assert not frappe.has_permission(dt, "read"), f"{user} on Pro reads {dt}"
			for ikon in ("BPT", "Manufacturing", "Stock"):  # Pro's desktop: Laporan and Alokasi
				assert not {r.role for r in frappe.get_doc("Desktop Icon", ikon).roles} & set(frappe.get_roles(user)), (user, ikon)
			assert {r.role for r in frappe.get_doc("Desktop Icon", "Laporan").roles} & set(frappe.get_roles(user)), user
			assert not {r.role for r in frappe.get_doc("Workspace", "BPT").roles} & set(frappe.get_roles(user)), user
			bi = frappe._dict(workspace_sidebar_item={"bpt": {}, "laporan": {}, "manufacturing": {}, "stock": {}}, docs=[])
			boot(bi)
			assert list(bi.workspace_sidebar_item) == ["laporan"], (user, bi.workspace_sidebar_item)
			assert stasiun_lantai(plant_floor=mbd["pf"]) == [], f"{user} on Pro sees the station board"
			tab = frappe.get_list("Tabung LPG", limit=1, pluck="name")[0]
			assert not frappe.get_doc("Tabung LPG", tab).has_permlevel_access_to("do_terakhir"), user
			assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == {mbd["pf"]}, user
			assert frappe.has_permission("Plant Floor", "read") and not _tanpa_cakupan_saya(user), user
			assert {r["plant_floor"] for r in run("Rekap Harian", {})["result"]} <= {mbd["pf"]}, user
			assert {r["plant_floor"] for r in run("Status Stasiun", {})["result"]} == {mbd["pf"]}, user
		frappe.set_user(situs["SMD"]["operator"])
		assert frappe.get_doc("Page", "bpt-live").is_permitted() and frappe.has_permission("Stock Entry", "read"), "SMD lost Max"
		bi = frappe._dict(workspace_sidebar_item={"bpt": {}, "laporan": {}, "manufacturing": {}, "stock": {}}, docs=[])
		boot(bi)
		assert len(bi.workspace_sidebar_item) == 4, "Max lost a sidebar"
		assert stasiun_lantai(plant_floor=situs["SMD"]["pf"]), "Max lost the station board"
		frappe.set_user("Administrator")
		perusahaan.reload()
		perusahaan.bpt_paket = "Max"
		perusahaan.save()
		assert MAX in frappe.get_roles(mbd["pemilik"]) and MAX in frappe.get_roles(mbd["operator"]), "Max not given back"
		_cek_spbe_contoh(minta)
		_cek_spbe(minta)
		_cek_spbe_kosong(minta)
		_cek_dua_pemilik()
		_cek_dua_lokasi(minta)
		_cek_nonaktif(situs["SMD"]["pf"], setup.PERTAMINA_USER)
		_cek_anak(minta)
		_cek_tulis_max(situs, minta)
		_cek_spbe_gerbang(situs["SMD"]["pemilik"], situs["SMD"]["operator"], minta)
	finally:
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()
		frappe.local.conf.disable_global_search = cari
		frappe.db.rollback()
		# __global_search is MyISAM, outside the rollback: rows of this check's throwaway records (uji-mor's from before 2026-10-30)
		frappe.db.sql("delete from `__global_search` where name in %s or name like %s or name like %s",
			[(UJI_SPBE, UJI_PEMILIK, UJI_OPERATOR, UJI_DUA, "uji-mor@contoh.test", "UJS-06 Uji Kebocoran", UJI_STASIUN,
			UJI_DUA_LOKASI, f"{UJI_DUA_LOKASI} - SPBE", "Uji Pelanggan Dua Lokasi"), "% - UJS", "% - UDL"])
		# redis kept what was read from rolled-back rows (roles, User Permissions, the throwaway company); ERPNext's
		# Company insert clears every cache too
		frappe.clear_cache()
	return f"ok: retests visible {hasil}"


def _cek_tulis_max(situs: dict, minta):
	"""Paket Max writes its own stations' status and its own company's DOs, nothing else (`setup.TULIS`, Abel
	2026-12-09), and none of the leak hunt's bypasses of that day: a write judged on the values sent, renames and
	discard, document methods, child rows on their own, a return or amendment of another company's DO. Writes inside
	`_check`'s transaction, which rolls back."""
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import alokasi, pengiriman, setup

	smd, mbd = situs["SMD"], situs["MBD"]
	ws = frappe.get_all("Workstation", filters={"plant_floor": smd["pf"]}, pluck="name", order_by="name", limit=1)[0]
	ws_lain = frappe.get_all("Workstation", filters={"plant_floor": mbd["pf"]}, pluck="name", limit=1)[0]
	kunci = ["bpt_stasiun", "bpt_jumlah_operator", "workstation_type", "plant_floor", "disabled", "hour_rate"]
	asli = frappe.db.get_value("Workstation", ws, kunci, as_dict=True)
	company = smd["company"]
	tutup = stok.tutup_terakhir(company)
	siap = frappe.get_all("Tabung LPG", filters={"bpt_terakhir": smd["pf"], "retest_terakhir": ("<=", tutup),
		"status": "Siap Kirim"}, pluck="name", limit=4)
	assert len(siap) == 4, "run bpt.setup.seed_demo first (SMD needs Siap Kirim cylinders of a closed day)"
	dn_lain = frappe.db.get_value("Delivery Note", {"company": mbd["company"], "docstatus": 1}, ["name", "customer"], as_dict=True)
	assert dn_lain, "run bpt.setup.seed_demo first (MBD needs a submitted DO)"
	assert "bpt.peran.tersimpan" in frappe.get_hooks("has_permission").get("Delivery Note", []), (
		"Delivery Note's stored-record hook isn't loaded: bench clear-cache, and restart bench start after editing hooks.py")
	jam = frappe.db.get_value("Workstation Working Hour", {"parent": ws}) or "x"
	m = "/api/method/"

	# customers are per company (leak hunt 2026-12-09); throwaway ones, rolled back
	def pelanggan_baru(nama, **f):
		return frappe.get_doc({"doctype": "Customer", "customer_name": nama, "customer_type": "Company",
			"customer_group": "Commercial", "territory": "Indonesia", **f}).insert(ignore_permissions=True).name  # fmt: skip

	try:
		pelanggan_baru("Uji Tanpa PT")
		raise AssertionError("a customer without a company was saved")
	except frappe.ValidationError:
		frappe.clear_messages()
	pel_smd = pelanggan_baru("Uji Pelanggan SMD", bpt_perusahaan=company)
	pel_mbd = pelanggan_baru("Uji Pelanggan MBD", bpt_perusahaan=mbd["company"])
	pel_contoh = pelanggan_baru("Uji Pelanggan Contoh", bpt_data_contoh=1)

	def do(perusahaan, kode, pelanggan=None):
		return frappe.get_doc({
			"doctype": "Delivery Note", "customer": pelanggan or pel_smd, "company": perusahaan,
			"items": [{"item_code": stok.TABUNG, "qty": len(kode), "rate": 0, "allow_zero_valuation_rate": 1,
				"warehouse": stok.gudang(perusahaan)}],
			"bpt_tabung": [{"tabung": k} for k in kode],
		})

	# addresses: one of the DO's customer (ERPNext's validate renders it; no BPT role reads Address, demo 2026-12-09)
	# and one of MBD's company, never on SMD's DO
	def alamat(dt, nama):
		return frappe.get_doc({"doctype": "Address", "address_title": f"Uji {nama}", "address_type": "Shipping",
			"address_line1": "Jl. Uji", "city": "Uji", "country": "Indonesia",
			"links": [{"link_doctype": dt, "link_name": nama}]}).insert(ignore_permissions=True).name  # fmt: skip

	alamat_sendiri = alamat("Customer", pel_smd)
	alamat_mbd = alamat("Customer", pel_mbd)
	alamat_lain = alamat("Company", mbd["company"])

	def kontak(nama):  # a customer added with a phone (bpt/pelanggan.py) has one, and the DO form checks its link
		return frappe.get_doc({"doctype": "Contact", "first_name": f"Uji {nama}",
			"links": [{"link_doctype": "Customer", "link_name": nama}]}).insert(ignore_permissions=True).name  # fmt: skip

	kontak_sendiri, kontak_mbd = kontak(pel_smd), kontak(pel_mbd)
	try:
		for i, user in enumerate((smd["operator"], smd["pemilik"])):
			frappe.set_user(user)
			assert boleh("Workstation", "write", doc=ws), f"{user}: Max can't write its own station"
			assert not boleh("Workstation", "write", doc=ws_lain), f"{user}: Max writes another company's station"
			for p in ("create", "delete"):
				assert not frappe.has_permission("Workstation", p), f"{user}: Max may {p} a station"
			assert not frappe.has_permission("Delivery Note", "delete"), f"{user}: Max may delete a DO"
			doc = frappe.get_doc("Workstation", ws)
			doc.status = ("Problem", "Off")[i]
			# level-1 fields: Frappe puts them back (`setup.STASIUN_UBAH`), the save still goes through
			doc.update({"bpt_stasiun": 99, "bpt_jumlah_operator": 42, "disabled": 1, "hour_rate": 7})
			doc.save()
			sesudah = frappe.db.get_value("Workstation", ws, ["status", *kunci], as_dict=True)
			assert sesudah.status == ("Problem", "Off")[i], f"{user}: the status didn't change"
			assert all(sesudah[k] == asli[k] for k in kunci), f"{user}: a locked station field changed: {sesudah}"
			doc = frappe.get_doc("Workstation", ws)
			doc.plant_floor = mbd["pf"]
			try:  # moving a station to another company's BPT: refused, or put back
				doc.save()
			except frappe.PermissionError:
				frappe.clear_messages()
			assert frappe.db.get_value("Workstation", ws, "plant_floor") == smd["pf"], f"{user}: moved a station"
			try:  # another company's DO
				do(mbd["company"], []).insert()
				raise AssertionError(f"{user}: made another company's DO")
			except (frappe.PermissionError, frappe.ValidationError):
				frappe.clear_messages()
			# renames and discard, document methods, child rows on their own (leak hunt 2026-12-09)
			naskah = json.dumps({"name": "<img src=x onerror=alert(1)>", "validate_rename": False})
			assert minta(m + "run_doc_method", "POST", dt="Workstation", dn=ws, method="rename", args=naskah), user
			assert minta(f"/api/v2/document/Workstation/{ws}/method/rename", "POST", name="x", validate_rename=0), user
			for metode in ("discard", "start_job"):
				assert minta(m + "run_doc_method", "POST", dt="Workstation", dn=ws, method=metode), (user, metode)
			assert minta(m + "run_doc_method", "POST", dt="Delivery Note", dn=dn_lain.name, method="repost_accounting_entries"), user
			assert minta(m + "frappe.client.rename_doc", "POST", doctype="Workstation", old_name=ws, new_name="x"), user
			assert minta(m + "frappe.model.rename_doc.update_document_title", "POST", doctype="Workstation", docname=ws, name="x"), user
			assert minta(f"/api/resource/Workstation Working Hour/{jam}", "PUT"), user
			# a customer's name by its ID (show_title_field_in_link): own only, and never through Frappe's mapper
			judul = "frappe.desk.search.get_link_title"
			assert not minta(m + judul, "GET", doctype="Customer", docname=pel_smd), f"{user}: own customer's name refused"
			assert minta(m + judul, "GET", doctype="Customer", docname=pel_mbd), f"{user} reads another company's customer's name"
			for peta in ("map_docs", "make_mapped_doc"):
				for dalam_ in (judul, "frappe.contacts.doctype.address.address.get_default_address", "frappe.desk.search.search_link"):
					assert minta(m + f"frappe.model.mapper.{peta}", "POST", method=dalam_, source_names='["Customer"]',
						source_name="Customer", target_doc=pel_mbd), f"{user}: {dalam_} through {peta}"  # fmt: skip
			assert minta(m + "frappe.client.save", "POST", doc=json.dumps({"doctype": "Workstation Working Hour", "name": jam})), user
			baris_jam = json.dumps({"doctype": "Workstation Working Hour", "name": jam, "parent": ws})
			assert minta(m + "frappe.desk.form.save.savedocs", "POST", doc=baris_jam, action="Save"), f"{user} savedocs a row"
			assert minta(m + "frappe.client.bulk_update", "POST", docs=json.dumps([{**json.loads(baris_jam), "docname": jam}])), user
			# discard: a station (docstatus 2 on a record that is never submitted) refused; a DO goes on to Frappe's check
			assert minta(m + "frappe.desk.form.save.discard", "POST", doctype="Workstation", name=ws), f"{user} discards a station"
			assert not minta(m + "frappe.desk.form.save.discard", "POST", doctype="Delivery Note", name="x"), user
			# REST document methods: the path's method, not a `method` field sent beside it
			assert minta(f"/api/v2/document/Delivery Note/{dn_lain.name}/method/repost_accounting_entries", "POST",
				method="process_item_selection"), f"{user}: a decoy method field"
			# the DO form's ERPNext calls (ERPNEXT_DO, DOK_DO): own company, warehouse and customer pass; another's, a
			# missing one, a Supplier party or a run on a station are refused, each with the same answer
			gp, alamat = m + "erpnext.accounts.party.get_party_details", m + "erpnext.setup.doctype.company.company.get_default_company_address"
			pelanggan = pel_smd
			# another company's customer: not listed, not read, its details, address and DO refused; a sample is read only
			assert set(frappe.get_list("Customer", pluck="name", filters={"name": ("like", "Uji Pelanggan%")})) == {
				pel_smd, pel_contoh}, f"{user}: Customer list"
			assert not boleh("Customer", "read", doc=pel_mbd) and boleh("Customer", "read", doc=pel_contoh), user
			assert not boleh("Customer", "write", doc=pel_contoh), f"{user} writes a sample customer"
			assert minta(m + "erpnext.accounts.party.get_party_details", "POST", party=pel_mbd, party_type="Customer",
				company=company, doctype="Delivery Note"), f"{user}: MBD's customer's details"
			assert minta(m + "frappe.client.validate_link_and_fetch", doctype="Address", docname=alamat_mbd), user
			ditolak(do(company, [], pel_mbd).insert, f"{user}: a DO to MBD's customer")
			alamat_awal = m + "frappe.contacts.doctype.address.address.get_default_address"
			assert minta(alamat_awal, doctype="Customer", name=pel_mbd), f"{user}: MBD's customer's default address"
			assert minta(alamat_awal, doctype="Company", name=mbd["company"]), f"{user}: MBD's default address"
			assert not minta(alamat_awal, doctype="Customer", name=pel_smd), f"{user}: its own customer's address"
			# a shared record's dashboard counts no per-company rows (Frappe's get_all would count MBD's DOs too)
			hitung = m + "frappe.desk.notifications.get_open_count"
			assert not minta(hitung, doctype="Customer", name=pel_contoh, items=json.dumps(["Delivery Note"])) and (
				json.loads(frappe.local.form_dict["items"]) == []), f"{user}: a sample customer's DO count"
			assert not minta(hitung, doctype="Customer", name=pel_smd, items=json.dumps(["Delivery Note"])) and (
				json.loads(frappe.local.form_dict["items"]) == ["Delivery Note"]), f"{user}: its own customer's DO count"
			assert not minta(gp, "POST", party=pelanggan, party_type="Customer", company=company), f"{user}: own party details"
			assert minta(gp, "POST", party=pelanggan, party_type="Customer", company=mbd["company"]), f"{user}: MBD's party details"
			assert minta(gp, "POST", party="tidak-ada", party_type="Customer", company=company), f"{user}: a missing customer"
			assert minta(gp, "POST", party=pelanggan, party_type="Supplier", company=company), f"{user}: a Supplier party"
			# only Desk's arguments, its fixed values, a plain date: posting_date went into tax_rule's SQL as is, and a
			# purchase doctype rendered any company_address (leak hunt 2026-12-09)
			sendiri = {"party": pelanggan, "party_type": "Customer", "company": company, "doctype": "Delivery Note"}
			assert not minta(gp, "POST", posting_date="2026-12-09", **sendiri), f"{user}: a plain posting_date"
			for salah in ({"posting_date": "2000-01-01') or 1=1 -- -"}, {"posting_date": "09-12-2026"},
				{"doctype": "Purchase Order"}, {"company_address": "x-Billing"}, {"account": "x"}, {"pos_profile": "x"}):
				assert minta(gp, "POST", **{**sendiri, **salah}), f"{user}: get_party_details with {salah}"
			# a customer with an address: render_address checked Address read, which Max lacks (Abel's demo
			# 2026-12-09); saring sets ignore_permissions itself after _cek_do, and refuses one the client sends
			frappe.flags.bpt_pihak_dicek = None
			assert not minta(gp, "POST", **sendiri) and frappe.flags.pop("bpt_pihak_dicek", None), user
			assert minta(gp, "POST", party=pelanggan, party_type="Customer", company=mbd["company"]) and not frappe.flags.get(
				"bpt_pihak_dicek"), f"{user}: a refused call marked checked"
			assert frappe.get_hooks("override_whitelisted_methods").get(gp.removeprefix(m)) == [
				"bpt.pengiriman.detail_pihak"], "restart bench start (hooks.py changed)"
			# the override itself: Address read only behind saring's mark; called by its own name it is ERPNext's
			ditolak(lambda: pengiriman.detail_pihak(**sendiri), f"{user}: detail_pihak without saring's mark")
			frappe.flags.bpt_pihak_dicek = True
			assert pengiriman.detail_pihak(**sendiri).get("customer_address"), user  # its default, maybe not ours
			# the form then checks that address's link: its name only, and only for an address of its own customer
			vl = m + "frappe.client.validate_link_and_fetch"
			assert not minta(vl, doctype="Address", docname=alamat_sendiri, query="x", filters="{}") and (
				pengiriman.cek_tautan("Address", alamat_sendiri) == {"name": alamat_sendiri}), user
			assert minta(vl, doctype="Address", docname=alamat_lain), f"{user}: MBD's address link"
			assert not minta(vl, doctype="Contact", docname=kontak_sendiri) and (
				pengiriman.cek_tautan("Contact", kontak_sendiri) == {"name": kontak_sendiri}), user
			assert minta(vl, doctype="Contact", docname=kontak_mbd), f"{user}: MBD's contact link"
			assert minta(vl, doctype="Address", docname="tidak-ada"), f"{user}: a missing address link"
			frappe.local.request = Request(EnvironBuilder(path="/", method="POST").get_environ())  # Frappe's reads it
			try:
				assert not pengiriman.cek_tautan("Address", alamat_sendiri), f"{user}: cek_tautan without the mark"
			finally:
				frappe.local.request = None
			assert minta(gp, "POST", ignore_permissions=1, **sendiri), f"{user}: a client's ignore_permissions"
			# the item row's search: the DO's customer filter would hide TBG-3KG once item_query is popped
			cari = json.dumps({"customer": pelanggan, "is_sales_item": 1, "has_variants": 0})
			assert not minta(m + "frappe.desk.search.search_link", "POST", doctype="Item", txt="", filters=cari,
				query="erpnext.controllers.queries.item_query"), user
			assert json.loads(frappe.local.form_dict["filters"]) == {"is_sales_item": 1, "has_variants": 0}, user
			assert "query" not in frappe.local.form_dict, user
			pajak = m + "erpnext.controllers.accounts_controller.get_default_taxes_and_charges"
			assert not minta(pajak, "POST", master_doctype="Sales Taxes and Charges Template", tax_template="", company=company), user
			assert minta(pajak, "POST", master_doctype="Purchase Taxes and Charges Template", company=company), f"{user}: master_doctype"
			assert not minta(alamat, "POST", name=company), f"{user}: own company address"
			assert minta(alamat, "POST", name=mbd["company"]), f"{user}: MBD's company address"
			harga = m + "erpnext.stock.get_item_details.apply_price_list"
			ctx = lambda wh: json.dumps({"company": company, "items": [{"item_code": stok.TABUNG, "warehouse": wh}]})  # noqa: E731
			assert not minta(harga, "POST", ctx=ctx(stok.gudang(company))), f"{user}: own price list call"
			assert minta(harga, "POST", ctx=ctx(stok.gudang(mbd["company"]))), f"{user}: MBD's warehouse in a price list call"
			baru = {"doctype": "Delivery Note", "name": "new-delivery-note-1", "company": company,
				"items": [{"doctype": "Delivery Note Item", "item_code": stok.TABUNG, "warehouse": stok.gudang(company)}]}
			pilih = {"method": "process_item_selection", "args": json.dumps({"item_idx": 1})}
			assert not minta(m + "run_doc_method", "POST", docs=json.dumps(baru), **pilih), f"{user}: own item fetch"
			baru["items"][0]["warehouse"] = stok.gudang(mbd["company"])
			assert minta(m + "run_doc_method", "POST", docs=json.dumps(baru), **pilih), f"{user}: MBD's warehouse in an item fetch"
			baru["items"][0]["warehouse"] = stok.gudang(company)
			assert not minta(m + "run_doc_method", "POST", docs=json.dumps({**baru, "shipping_address": "<p>x</p>"}), **pilih), (
				f"{user}: a DO's printed shipping address")
			harga_lain = json.dumps({"company": company, "transaction_type": "buying", "items": []})
			assert minta(harga, "POST", ctx=harga_lain), f"{user}: a buying price list call"
			assert minta(harga, "POST", ctx=json.dumps({"company": company, "doctype": "Delivery Note", "name": dn_lain.name})), (
				f"{user}: another company's DO named in a price list call")
			assert minta(harga, "POST", ctx=json.dumps({"company": company, "items": [{"name": dn_lain.name}]})), (
				f"{user}: another company's DO named in an item row")
			assert minta(harga, "POST", ctx=json.dumps({"company": company, "items": [{"parent": dn_lain.name}]})), (
				f"{user}: another company's DO as an item row's parent")
			for salah in ({"is_pos": 1, "pos_profile": "x"}, {"posting_date": "x' or '1"}, {"posting_date": "２０２６-12-09"},
				{"doctype": "Sales Invoice"}):
				assert minta(m + "run_doc_method", "POST", docs=json.dumps({**baru, **salah}), **pilih), f"{user}: item fetch {salah}"
			# Frappe runs dt/dn when both are sent: an own new DO in docs is no cover for another company's DO
			assert minta(m + "run_doc_method", "POST", docs=json.dumps(baru), dt="Delivery Note", dn=dn_lain.name, **pilih), (
				f"{user}: docs decoy beside dt/dn")
			assert minta(m + "run_doc_method", "POST", dt="Workstation", dn=ws, **pilih), f"{user}: item fetch on a station"
			# a station whose site is empty is nobody's (Frappe lets an empty link through)
			frappe.db.set_value("Workstation", ws_lain, "plant_floor", None, update_modified=False)
			assert not boleh("Workstation", "write", doc=ws_lain), f"{user} writes a station with no site"
			frappe.db.set_value("Workstation", ws_lain, "plant_floor", mbd["pf"], update_modified=False)
			# another company's submitted DO, cancelled with the user's own company sent (the action "cancel" skips validate)
			lain = frappe.get_doc("Delivery Note", dn_lain.name)
			lain.update({"company": company, "docstatus": 2})
			ditolak(lain.save, f"{user} cancelling {dn_lain.name}")
			assert frappe.db.get_value("Delivery Note", dn_lain.name, ["company", "docstatus"]) == (mbd["company"], 1), (
				f"{user} took {dn_lain.name}")
			# a return of it: refused before ERPNext's own checks, whose texts named its customer
			retur = do(company, [])
			retur.update({"is_return": 1, "return_against": dn_lain.name})
			try:
				retur.insert()
				raise AssertionError(f"{user}: returned another company's DO")
			except frappe.PermissionError as e:
				frappe.clear_messages()
				assert dn_lain.customer not in str(e), f"{user}: the refusal names {dn_lain.customer}"
			asing = do(company, [])
			asing.company_address = alamat_lain
			ditolak(asing.insert, f"{user}: MBD's address on its DO")
			asing = do(company, [])
			asing.customer_address = alamat_lain  # an address, but not of the DO's customer
			ditolak(asing.insert, f"{user}: another party's address as customer_address")
			dn = do(company, siap[2 * i : 2 * i + 2]).insert()
			assert not dn.flags.ignore_permissions and "bpt_alamat" not in dn.flags, f"{user}: a DO kept the lifted check"
			dn.submit()
			assert not dn.flags.ignore_permissions and "bpt_alamat" not in dn.flags, f"{user}: a submit kept it"
			assert set(frappe.get_all("Tabung LPG", filters={"name": ("in", siap[2 * i : 2 * i + 2])}, pluck="status")) == {
				"Beredar"}, f"{user}: its DO didn't ship"
			dn.cancel()
			assert set(frappe.get_all("Tabung LPG", filters={"name": ("in", siap[2 * i : 2 * i + 2])}, pluck="status")) == {
				"Siap Kirim"}, f"{user}: cancelling its DO didn't bring the cylinders back"
		# no Max, no write: Pertamina and a MOR user
		for user in (setup.PERTAMINA_USER, setup.MOR_USER):
			frappe.set_user(user)
			for dt, p in (("Workstation", "write"), ("Delivery Note", "create"), ("Delivery Note", "submit")):
				assert not frappe.has_permission(dt, p), f"{user} may {p} {dt}"
		# a MOR user's Alokasi write is judged on the stored and the sent row: another MOR's row sent with its own `mor`
		# (alokasi.boleh; its own row sent with another MOR is replayed in _check, "mor3 moves a row to another MOR")
		frappe.set_user(setup.MOR_USER)
		mor = frappe.db.get_value("User", setup.MOR_USER, "bpt_mor")
		baris = frappe.db.get_value(alokasi.DT, {"mor": ("!=", mor)}, ["name", "alokasi_harian"], as_dict=True)
		doc = frappe.get_doc(alokasi.DT, baris.name)
		doc.update({"mor": mor, "alokasi_harian": (baris.alokasi_harian or 0) + 7})
		ditolak(doc.save, f"{setup.MOR_USER} writing {baris.name}")
		assert frappe.db.get_value(alokasi.DT, baris.name, "alokasi_harian") == baris.alokasi_harian, f"{baris.name} changed"
		naskah = json.dumps({"name": "x", "validate_rename": False})
		assert minta(m + "run_doc_method", "POST", dt=alokasi.DT, dn=baris.name, method="rename", args=naskah), "mor3 rename"
	finally:
		frappe.set_user("Administrator")


_IKON_SPBE_LAMA = {"Laporan SPBE", "Dokumen SPA LO", "Data Kendaraan", "CCTV Gate"}  # tiles merged into SPBE (2026-12-25)
UJI_SPBE = "PT Uji SPBE (cek)"  # _check's throwaway SPBE: its company and Plant Floor (abbr UJS), and their owner
UJI_PEMILIK = "uji-dua@contoh.test"
UJI_OPERATOR = "uji-tiga@contoh.test"  # an SPBE operator on Max whose site has no station yet
UJI_DUA = "uji-empat@contoh.test"  # an owner holding Pemilik BPT and Pemilik SPBE
UJI_STASIUN = "UJS-01 Bongkar Tabung Kosong"
UJI_DUA_LOKASI = "PT Uji Dua Lokasi (cek)"  # `_cek_dua_lokasi`'s throwaway PT (abbr UDL) with a BPT site and an SPBE site


def _boot():
	"""The current user's boot lists as Desk builds them: Frappe's sidebars and desktop icons, then blokir.boot and boot."""
	from frappe.boot import get_allowed_pages, get_sidebar_items
	from frappe.desk.desktop import get_workspace_sidebar_items
	from frappe.desk.doctype.desktop_icon.desktop_icon import get_desktop_icons

	from bpt import blokir

	# Frappe's get_bootinfo builds them through load_user; unbuilt, the sidebars and icons came back empty from a warm
	# cache, and every "not in" assert passed on nothing (review 2026-10-31)
	frappe.get_user().build_permissions()
	frappe.cache.hdel("desktop_icons", frappe.session.user)
	bi = frappe._dict(
		workspaces=get_workspace_sidebar_items(), page_info=get_allowed_pages(), docs=[],
		# can_read as load_user sends it (akses.pangkas trims it, akses._check asserts that)
		user=frappe._dict(all_reports=frappe.get_user().get_all_reports(), can_read=list(frappe.get_user().get_can_read())),
	)  # fmt: skip
	bi.workspace_sidebar_item = get_sidebar_items([w["name"] for w in bi.workspaces["pages"]])
	bi.desktop_icons = get_desktop_icons(bootinfo=bi)
	blokir.boot(bi)
	boot(bi)
	bi.ikon = {i.label for i in bi.desktop_icons if not i.hidden}
	return bi


def _cek_spbe_contoh(minta):
	"""The sample SPBE (setup.SITUS; Phase 2, Jesse 2026-10-30). Its owner is SMD's: both PTs, BPT screens SMD only, both
	icons and sidebars. Its operator on Max: its site and stations, nothing of BPT's (no records, cylinders, BPT Live,
	Beranda, BPT icon or Asisten). A BPT's owner gets no SPBE sidebar or icon; Pertamina gets them with SPBE Live alone."""
	from frappe.desk.query_report import run

	from bpt import api, asisten, blokir, dasbor, setup

	spbe = next(x for x in setup.SITUS if x["jenis"] == "SPBE")
	if not frappe.db.exists("Plant Floor", spbe["pf"]):
		print(f"peran: {spbe['pf']} is not seeded (bpt.setup.seed_demo): the sample SPBE is not replayed")
		return
	tpm, smd = spbe["pf"], next(x for x in setup.SITUS if x["kode"] == "SMD")
	frappe.set_user(spbe["pemilik"])
	assert set(frappe.get_list("Plant Floor", pluck="name")) == {smd["pf"], tpm}, f"{spbe['pemilik']} doesn't read both sites"
	assert set(frappe.get_list("Company", pluck="name")) == {smd["company"], spbe["company"]}, f"{spbe['pemilik']} doesn't read both PTs"
	assert api.bpt_terlihat() == [smd["pf"]] and [x["name"] for x in api.peta()["sites"]] == [smd["pf"]], "an SPBE on a BPT screen"
	assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == {smd["pf"]}, "an SPBE owner reads another BPT"
	ditolak(lambda: api.twin_snapshot(tpm), "BPT Live of an SPBE")
	# Laporan with the SPBE typed in: its empty state, no dialog; the filters' link search (get_query) offers BPTs only
	for nama in ("Rekap Harian", "Status Stasiun"):
		assert not run(nama, {"plant_floor": tpm})["result"], f"{nama} shows an SPBE"
	assert not dasbor.data(plant_floor=tpm)["ada"], "Dasbor Proses shows an SPBE"
	cari = [r["value"] for r in blokir.cari_tautan("Plant Floor", "", filters={"bpt_jenis": "BPT"})]
	assert cari == [smd["pf"]], f"the BPT filter's link search: {cari}"
	bi = _boot()
	assert {"bpt", "spbe"} <= set(bi.workspace_sidebar_item) and {"BPT", "SPBE"} <= bi.ikon, (spbe["pemilik"], bi.ikon)
	frappe.set_user(spbe["operator"])
	assert MAX in frappe.get_roles() and not _tanpa_cakupan_saya(spbe["operator"]), f"{spbe['operator']}: no Max, or refused"
	assert frappe.get_list("Plant Floor", pluck="name") == [tpm], f"{spbe['operator']} reads another site"
	ws = {f"{spbe['kode']}-{no:02d} {nama}" for no, nama, _, _ in setup.STATIONS_SPBE}
	assert set(frappe.get_list("Workstation", pluck="name")) == ws, f"{spbe['operator']} doesn't read exactly its 8 stations"
	assert not minta("/api/method/frappe.desk.form.load.getdoc", doctype="Plant Floor", name=tpm), "saring refuses an SPBE operator"
	# Tabung LPG: Paket Max's level-0 row (Frappe needs one beside its level-1 do_terakhir) is select only, no read
	for dt in ("Retest Tabung", "Tabung LPG", "Alokasi Tabung"):
		assert not frappe.has_permission(dt, "read"), f"an SPBE operator reads {dt}"
	assert not frappe.get_list("Tabung LPG", pluck="name"), f"{spbe['operator']} lists cylinders (Paket Max's select on Tabung LPG)"
	for pf in (tpm, smd["pf"]):
		ditolak(lambda p=pf: api.twin_snapshot(p), f"{spbe['operator']}: BPT Live of {pf}")
	# the Asisten on its SPBE topic alone (Abel 2026-12-09; refused until then): asisten._check_topik replays the rest
	frappe.local.cache.pop("bpt_asisten_topik", None)
	asisten._penanya()
	assert asisten.topik() == {"spbe"}, f"{spbe['operator']}'s Asisten topics: {asisten.topik()}"
	assert minta("/api/method/" + DILARANG[1], "POST", report_name="Downtime Analysis", filters="{}"), "an SPBE operator's background report"
	bi = _boot()
	assert "spbe" in bi.workspace_sidebar_item and "SPBE" in bi.ikon, f"{spbe['operator']} lost the SPBE sidebar or icon"
	assert "bpt" not in bi.workspace_sidebar_item and "BPT" not in bi.ikon, f"{spbe['operator']} (Max) got BPT's sidebar or icon"
	assert "bpt-live" not in bi.page_info and "BPT" not in {w["name"] for w in bi.workspaces["pages"]}, "BPT Live or Beranda by URL"
	assert bi.bpt_asisten_topik == ["spbe"], f"{spbe['operator']}'s panel topics: {bi.bpt_asisten_topik}"
	links = [i.get("link_to") for i in bi.workspace_sidebar_item.get("spbe", {}).get("items") or []]
	assert "cctv-gate" not in bi.page_info and "cctv-gate" not in links, f"{spbe['operator']} is offered CCTV Gate"
	assert {"spbe-live", "data-kendaraan", "kejadian-gate", "laporan-spbe", "dokumen-spa-lo", "Workstation", "SPBE"} <= set(links), f"{spbe['operator']}'s SPBE sidebar: {links}"
	assert not bi.ikon & _IKON_SPBE_LAMA, f"an old SPBE tile is left: {bi.ikon & _IKON_SPBE_LAMA}"
	user = next(x["pemilik"] for x in setup.SITUS if x["kode"] == "MBD")
	frappe.set_user(user)
	bi = _boot()
	assert "bpt" in bi.workspace_sidebar_item and "BPT" in bi.ikon, f"{user}: no BPT sidebar or icon (boot unbuilt?): the next assert proves nothing"
	assert "spbe" not in bi.workspace_sidebar_item and "SPBE" not in bi.ikon, f"{user} got the SPBE sidebar or icon"
	_cek_admin_spbe(spbe)
	_cek_pemantau(spbe, minta)
	# Pertamina (Abel 2026-11-30, 2026-12-25): the SPBE icon, its sidebar holding the SPBE pages (no Plant Floor, stations, downtime)
	frappe.set_user(setup.PERTAMINA_USER)
	bi = _boot()
	items = [i.get("link_to") for i in bi.workspace_sidebar_item.get("spbe", {}).get("items") or [] if i.get("type") == "Link"]
	assert items == ["spbe-live", "cctv-gate", "data-kendaraan", "kejadian-gate", "laporan-spbe", "dokumen-spa-lo"] + ["master-spbe"] * 3 + ["SPBE"] and "SPBE" in bi.ikon, f"Pertamina's SPBE sidebar: {items}, icon {'SPBE' in bi.ikon}"
	assert not bi.ikon & _IKON_SPBE_LAMA, f"an old SPBE tile is left: {bi.ikon & _IKON_SPBE_LAMA}"
	frappe.set_user("Administrator")


def _cek_asisten_admin(user: str, pt: str, gerbang: str) -> None:
	"""The Asisten of an Admin SPBE (Abel 2026-12-27) follows its PT's package and its own switches: SPBE topic, its own
	gate row alone, no station or BPT record, no Paket Max; nothing on Pro or with the switch off. Inside `_check`'s rollback."""
	from bpt import akses, asisten

	nyala = {**akses.BAWAAN, ADMIN_SPBE: akses.BAWAAN[ADMIN_SPBE] | {"asisten", "suara", "data_kendaraan"}}
	paket = frappe.db.get_value("Company", pt, "bpt_paket")
	situs = frappe.db.get_value("SPBE", gerbang, "plant_floor")

	def segar(isi_paket, tabel):
		frappe.db.set_value("Company", pt, "bpt_paket", isi_paket, update_modified=False)
		akses.lupa()
		setattr(frappe.local, akses._CACHE, tabel)
		frappe.local.cache.pop("bpt_asisten_topik", None)
		frappe.local.cache.pop("bpt_asisten_allowed", None)

	asli = akses.baris()
	try:
		# the switches as `simpan` applies them, DocPerms included (the visits need theirs); put back in `finally`
		akses._tulis(nyala)
		akses.terapkan()
		segar("Max", nyala)
		assert asisten.topik(user) == {"spbe"} and asisten.sisi_fitur("suara") == {"spbe"}, "Admin SPBE on Max has no Asisten"
		asisten._penanya()
		assert MAX not in frappe.get_roles(user), "the Asisten gave an Admin SPBE Paket Max"
		assert not any(akses.boleh(f, user) for f in ("stasiun", "bpt_live", "beranda", "stok", "kirim")), "Admin SPBE got a Max screen"
		# the tool itself, not run_tool: its READ ONLY transaction would end the check's own one
		assert "cari_data" in asisten.alat_boleh(), "Admin SPBE's Asisten has no cari_data"
		cari = asisten.TOOL_FNS["cari_data"]
		baca = json.dumps(cari(doctype="SPBE", fields=["name"]), default=str)
		assert gerbang in baca, baca
		frappe.local.cache.pop("bpt_layar_spbe", None)
		assert [s["spbe"] for s in asisten.ringkasan_spbe()["spbe"]] == [situs], "Admin SPBE's Asisten has not its one SPBE"
		assert situs in asisten._konteks_spbe(), "the Asisten's context misses the Admin's SPBE"
		milik = frappe.get_list("Dokumen SPBE", pluck="spbe", distinct=True) + frappe.get_list("Kunjungan SPBE", pluck="spbe", distinct=True)
		assert set(milik) <= {gerbang}, f"Admin SPBE reads another SPBE's rows: {milik}"
		for dt in ("Retest Tabung", "Tabung LPG", "Workstation", "Delivery Note"):
			try:
				cari(doctype=dt, fields=["name"])
			except ValueError as e:
				assert "di luar jangkauan" in str(e), e
			else:
				raise AssertionError(f"Admin SPBE's Asisten reads {dt}")
		bi = _boot()
		assert bi.bpt_asisten_topik == ["spbe"] and bi.bpt_asisten_suara, bi.bpt_asisten_topik
		for isi_paket, tabel in (("Pro", nyala), ("Max", {**nyala, ADMIN_SPBE: nyala[ADMIN_SPBE] - {"asisten"}})):
			segar(isi_paket, tabel)
			assert not asisten.topik(user), f"Admin SPBE has the Asisten on {isi_paket}"
			ditolak(asisten._penanya, f"Admin SPBE's Asisten on {isi_paket}")
		segar("Max", {**nyala, ADMIN_SPBE: nyala[ADMIN_SPBE] - {"suara"}})
		assert asisten.topik(user) and not asisten.sisi_fitur("suara"), "Admin SPBE's voice with `suara` off"
	finally:
		akses._tulis(asli)
		akses.terapkan()
		segar(paket, None)


def _cek_admin_spbe(spbe: dict) -> None:
	"""Admin SPBE (Abel 2026-12-22) on the sample SPBE, inside `_check`'s rollback: scoped to its site and gate row, no
	Paket Max, no BPT screen or CCTV; its one tile is SPBE, whose sidebar holds Dokumen SPA/LO and Master SPBE alone."""
	from bpt import akses

	frappe.set_user("Administrator")
	gerbang = frappe.db.get_value("SPBE", {"plant_floor": spbe["pf"]})
	if not gerbang:
		gerbang = "CEK-ADM"
		frappe.get_doc({"doctype": "SPBE", "kode": gerbang, "nama_spbe": "SPBE Uji Admin", "mor": "MOR 3", "plant_floor": spbe["pf"]}).insert(
			ignore_permissions=True
		)
	user = "cek-admin-spbe-peran@contoh.invalid"
	assert not frappe.db.exists("User", user), f"{user} exists: delete the leftover test user"
	frappe.get_doc({
		"doctype": "User", "email": user, "first_name": "Cek Admin SPBE", "user_type": "System User",
		"send_welcome_email": 0, "roles": [{"role": ADMIN_SPBE}],
	}).insert(ignore_permissions=True)  # fmt: skip
	atur(user, spbe["company"], spbe["pf"])
	akses.lupa()
	assert MAX not in frappe.get_roles(user), "Admin SPBE got Paket Max (peran.PERAN_PAKET)"
	assert not _tanpa_cakupan_saya(user), "Admin SPBE has no scope: peran.atur wrote no Company and Plant Floor permission"
	assert lingkup_spbe(user) == [gerbang] and gerbang_admin(user) == [gerbang], (lingkup_spbe(user), gerbang_admin(user))
	assert not akses.boleh("cctv", user) and not akses.boleh("stok", user), "Admin SPBE got cctv or stok"
	frappe.set_user(user)
	assert frappe.get_list("SPBE", pluck="name") == [gerbang], "Admin SPBE reads another gate row"
	bi = _boot()
	assert "SPBE" in bi.ikon and "BPT" not in bi.ikon and not bi.ikon & _IKON_SPBE_LAMA, f"Admin SPBE's tiles: {bi.ikon}"
	items = [i.get("link_to") for i in bi.workspace_sidebar_item.get("spbe", {}).get("items") or [] if i.get("type") == "Link"]
	assert items == ["dokumen-spa-lo"] + ["master-spbe"] * 3, f"Admin SPBE's SPBE sidebar: {items}"
	assert "bpt" not in bi.workspace_sidebar_item, "Admin SPBE got the BPT sidebar"
	assert "cctv-gate" not in bi.page_info and "spbe-live" not in bi.page_info, "Admin SPBE is offered CCTV Gate or SPBE Live"
	_cek_asisten_admin(user, spbe["company"], gerbang)
	# with `spbe` alone on it has no SPBE screen: no sidebar, and no tile that opens nothing (leak hunt 2026-12-25)
	boleh_asli, akses.boleh = akses.boleh, lambda f, *a: f == "spbe"
	try:
		bi = _boot()
	finally:
		akses.boleh = boleh_asli
	assert "spbe" not in bi.workspace_sidebar_item and "SPBE" not in bi.ikon, "Admin SPBE got an SPBE tile that opens nothing"
	# the menus are everyone's: Frappe's Desk User may write them, `blokir.boleh_menu` refuses
	for dt, nama in (("Workspace Sidebar", "SPBE"), ("Workspace", "BPT"), ("Desktop Icon", "SPBE")):
		menu = frappe.get_doc(dt, nama)
		for hak in ("write", "delete", "create"):
			assert not frappe.has_permission(dt, hak, doc=menu, user=user), f"a Desk user may {hak} {dt} {nama}"
			assert frappe.has_permission(dt, hak, doc=menu, user="Administrator"), (dt, hak)
	frappe.set_user("Administrator")


def _cek_pemantau(spbe: dict, minta) -> None:
	"""Pemantau SPBE (Abel 2026-12-30, SPBE's whole menu since 2026-12-31) on the sample SPBE, inside `_check`'s rollback: its
	own gate row and stations, no write, no other SPBE's row by a list, a form or a report, no company, stock, BPT screen or
	Asisten, and refused with no site."""
	from bpt import akses, cctv, wajah_gagal

	frappe.set_user("Administrator")
	gerbang = frappe.db.get_value("SPBE", {"plant_floor": spbe["pf"]})
	assert gerbang, "no gate row on the sample SPBE (_cek_admin_spbe makes one)"
	lain = "CEK-PTU"
	doc = frappe.get_doc({"doctype": "SPBE", "kode": lain, "nama_spbe": "SPBE Uji Lain", "mor": "MOR 3"})
	doc.flags.tanpa_lokasi = True
	doc.insert(ignore_permissions=True)
	baris = {}
	for dt in ("Kunjungan SPBE", "Kejadian Gate SPBE"):
		for kode in (gerbang, lain):
			d = frappe.new_doc(dt)
			d.update({"spbe": kode, "name": frappe.generate_hash(length=20), **({"code": "PASSAGE"} if dt == "Kejadian Gate SPBE" else {})})
			d.db_insert()
			baris[dt, kode] = d.name
	user = "cek-pemantau-spbe@contoh.invalid"
	assert not frappe.db.exists("User", user), f"{user} exists: delete the leftover test user"
	frappe.get_doc({
		"doctype": "User", "email": user, "first_name": "Cek Pemantau", "user_type": "System User",
		"send_welcome_email": 0, "roles": [{"role": PEMANTAU_SPBE}],
	}).insert(ignore_permissions=True)  # fmt: skip
	akses.lupa()
	assert _tanpa_cakupan_saya(user) and user in tanpa_cakupan(), "a Pemantau SPBE with no site is not refused"
	bpt = frappe.get_all("Plant Floor", filters=BPT, pluck="name", limit=1)
	for salah in (bpt, [spbe["pf"], "TIDAK-ADA"]):
		try:
			atur_pantau(user, salah)
			raise AssertionError(f"a Pemantau SPBE scoped to {salah}")
		except frappe.ValidationError:
			frappe.clear_messages()
	atur_pantau(user, [spbe["pf"]])
	izin = frappe.get_all("User Permission", filters={"user": user}, fields=["allow", "for_value"])
	ws = set(frappe.get_all("Workstation", {"plant_floor": spbe["pf"]}, pluck="name"))
	harap = {("Plant Floor", spbe["pf"]), *(("Workstation", w) for w in ws)}
	assert ws and {(i.allow, i.for_value) for i in izin} == harap, izin
	sinkron(user)
	assert frappe.db.count("User Permission", {"user": user}) == len(harap), "sinkron changed a Pemantau SPBE's scope"
	# a BPT given by hand is taken away again, a station given back
	frappe.get_doc({"doctype": "User Permission", "user": user, "allow": "Plant Floor", "for_value": bpt[0], "apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	frappe.db.delete("User Permission", {"user": user, "allow": "Workstation"})
	sinkron(user)
	izin = frappe.get_all("User Permission", filters={"user": user}, fields=["allow", "for_value"])
	assert {(i.allow, i.for_value) for i in izin} == harap, izin
	frappe.clear_cache(user=user)
	assert not _tanpa_cakupan_saya(user) and lingkup_spbe(user) == [gerbang] and not gerbang_admin(user), lingkup_spbe(user)
	assert MAX not in frappe.get_roles(user) and {f for f in akses.FITUR if akses.boleh(f, user)} == akses.BAWAAN[PEMANTAU_SPBE]
	# its own SPBE's camera, live and stored
	assert cctv.boleh_lihat(gerbang, user) and not cctv.boleh_lihat(lain, user) and cctv._lingkup_lihat(user) == [gerbang]
	frappe.set_user(user)
	assert frappe.get_list("SPBE", pluck="name") == [gerbang], "a Pemantau SPBE reads another gate row"
	for dt in ("Kunjungan SPBE", "Kejadian Gate SPBE"):
		milik, asing = baris[dt, gerbang], baris[dt, lain]
		assert set(frappe.get_list(dt, pluck="spbe")) == {gerbang} and not frappe.get_list(dt, filters={"name": asing}), dt
		assert frappe.has_permission(dt, "read", doc=milik) and not frappe.has_permission(dt, "read", doc=asing), dt
	# every DocType behind SPBE's menu is read, none written
	for dt in (*SPBE_DATA, *SPBE_LAIN, "SPBE", "Plant Floor", "Workstation", "Downtime Entry"):
		assert frappe.has_permission(dt, "read"), f"a Pemantau SPBE does not read {dt}"
		assert not any(frappe.has_permission(dt, h) for h in ("write", "create", "delete", "submit", "cancel")), f"a Pemantau SPBE writes {dt}"
	assert frappe.get_list("Plant Floor", pluck="name") == [spbe["pf"]], "a Pemantau SPBE reads another site"
	assert set(frappe.get_list("Workstation", pluck="name", limit=0)) == ws, "a Pemantau SPBE reads another site's stations"
	assert set(frappe.get_list("Downtime Entry", pluck="bpt_plant_floor", limit=0)) <= {spbe["pf"]}, "another site's downtime"
	ws_bpt = frappe.get_all("Workstation", {"plant_floor": bpt[0]}, pluck="name", limit=1)[0]
	assert not boleh("Workstation", "read", doc=ws_bpt) and not boleh("Plant Floor", "read", doc=bpt[0]), "a BPT's station by name"
	# Downtime Analysis holds no other site's rows, and with no station none at all (it holds no company either)
	jangka = {"from_date": "2000-01-01", "to_date": "2099-12-31"}
	baris_lap = [r for r in laporan("Downtime Analysis", jangka)["result"] if isinstance(r, dict)]
	assert {r["workstation"] for r in baris_lap if r.get("workstation")} <= ws, baris_lap[:3]
	frappe.db.delete("User Permission", {"user": user, "allow": "Workstation"})
	frappe.clear_cache(user=user)
	assert not [r for r in laporan("Downtime Analysis", jangka)["result"] if isinstance(r, dict) and r.get("workstation")], "every company's downtime"
	sinkron(user)
	frappe.clear_cache(user=user)
	# nothing of a BPT, no tag, no history, no stored face scan but through its own page
	for dt in ("Tag RFID SPBE", "Riwayat Dokumen SPBE", "Wajah Gagal SPBE", "Perangkat Lokasi", "Company", "Retest Tabung", "Tabung LPG",
			"Delivery Note", "Stock Entry", "Warehouse", "Customer", "Alokasi Tabung", "Surat Perintah Kerja", "Activity Log"):
		assert not frappe.has_permission(dt, "read"), f"a Pemantau SPBE reads {dt}"
	for metode in ("bpt.asisten.tanya", "bpt.suara.sesi", "bpt.api.peta", "bpt.api.twin_snapshot", "bpt.dasbor.data"):
		assert minta("/api/method/" + metode), f"a Pemantau SPBE calls {metode}"
	for metode in ("bpt.pantau.ringkasan", "bpt.pantau.daftar", "bpt.kejadian.rinci", "bpt.spbe.data", "bpt.kejadian.lewat", "bpt.cctv.daftar",
			"bpt.dokumen_spbe.daftar", "bpt.master_spbe.daftar", "bpt.spbe_live.kunjungan", "bpt.wajah_gagal.daftar"):
		assert not minta("/api/method/" + metode), f"a Pemantau SPBE is refused {metode}"
	# it views only: no SPA/LO, master row or simulated truck, here or at another SPBE
	from bpt import dokumen_spbe, master_spbe, spbe_live

	mor_g = frappe.db.get_value("SPBE", gerbang, "mor")
	assert not dokumen_spbe._boleh_tulis(gerbang) and not dokumen_spbe._boleh_tulis(gerbang, fitur="dokumen_spbe_edit")
	assert not master_spbe.boleh_tulis(mor_g) and not dokumen_spbe._spbe_boleh(lain)
	for fn in (
		lambda: dokumen_spbe.buat(gerbang, "LO", "X/1", "x", "LPG_3KG", "2026-01-01", "2026-01-02"),
		lambda: dokumen_spbe.batal("x", "alasan cukup"), lambda: dokumen_spbe.ubah("x", "alasan cukup"),
	):
		ditolak(fn, "a Pemantau SPBE writes")
	asli = spbe_live.DATA_ASLI
	spbe_live.DATA_ASLI = (gerbang,)  # else it is refused for the SPBE, not for the role
	try:
		ditolak(lambda: spbe_live.simulasi(gerbang), "a Pemantau SPBE simulates a truck")
	finally:
		spbe_live.DATA_ASLI = asli
	bi = _boot()
	assert bi.ikon == {"SPBE"}, f"a Pemantau SPBE's tiles: {bi.ikon}"
	items = [i.get("link_to") for i in bi.workspace_sidebar_item["spbe"]["items"] if i.get("type") == "Link"]
	assert items == [
		"spbe-live", "cctv-gate", "data-kendaraan", "kejadian-gate", "wajah-gagal", "laporan-spbe", "pantau-spbe", "dokumen-spa-lo",
		"master-spbe", "master-spbe", "master-spbe", "Plant Floor", "SPBE", "Workstation", "Downtime Entry",
	], items
	lain_ = {k: v["items"] for k, v in bi.workspace_sidebar_item.items() if k != "spbe" and v.get("items")}
	assert not {"bpt", "manufacturing", "stock", "laporan", "alokasi"} & set(lain_), lain_  # an empty sidebar shows nothing
	assert not bi.bpt_asisten_topik, bi.bpt_asisten_topik
	assert "bpt-live" not in bi.page_info
	# never beside another role (leak hunt 2026-12-31): refused on the User form and as a bare Has Role row ...
	from bpt.replikasi import akun

	frappe.set_user("Administrator")
	for r in (PERTAMINA, PERTAMINA_MOR, OPERATOR_SPBE, ADMIN_SPBE, MAX):
		doc = frappe.get_doc("User", user)
		doc.append("roles", {"role": r})
		baris_ = frappe.get_doc({"doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles", "role": r})
		for fn in (doc.save, lambda: baris_.insert(ignore_permissions=True)):  # noqa: B023
			try:
				fn()
			except frappe.ValidationError as e:
				assert str(e) == akun.TOLAK_CAMPUR, e
				frappe.clear_messages()
			else:
				raise AssertionError(f"Pemantau SPBE beside {r} was saved")
	# ... and an old mix opens nothing through the monitoring role's switches, with or without its sites
	for r, situs_ in ((PERTAMINA, False), (PERTAMINA_MOR, True), (OPERATOR_SPBE, True)):
		h = frappe.get_doc({"doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles", "role": r})
		h.name = frappe.generate_hash(length=10)
		h.db_insert()
		if not situs_:
			frappe.db.delete("User Permission", {"user": user})
		akses.lupa()
		frappe.clear_cache(user=user)
		punya = {f for f in akses.FITUR if akses.boleh(f, user)}
		assert punya <= akses.baris()[r], f"{r} + Pemantau SPBE: {punya - akses.baris()[r]}"
		for b in (cctv._lingkup_lihat(user), cctv._lingkup_foto(user)):
			assert b is False or "cctv" in akses.baris()[r], f"{r} + Pemantau SPBE: the camera through Pemantau's switch"
		assert wajah_gagal._cakupan(user) is None or "wajah_gagal" in akses.baris()[r], f"{r} + Pemantau SPBE: failed scans"
		if r != OPERATOR_SPBE:
			frappe.set_user(user)
			assert not frappe.get_list("Workstation") and not frappe.get_list("Downtime Entry"), f"{r} + Pemantau SPBE reads stations"
			frappe.set_user("Administrator")
		frappe.get_doc("User", user).save(ignore_permissions=True)  # nothing added: an old mix blocks no package change or migrate
		frappe.db.delete("Has Role", {"name": h.name})
		atur_pantau(user, [spbe["pf"]])
		akses.lupa()
		frappe.clear_cache(user=user)
	# the watched: no page, no link, no method, even with a stored row on
	frappe.set_user(spbe["operator"])
	assert minta("/api/method/bpt.pantau.ringkasan"), "the watched open Pantau SPBE"
	assert "pantau-spbe" not in _boot().page_info
	frappe.set_user("Administrator")


def _cek_spbe_kosong(minta):
	"""Downtime by site (Phase 2): an SPBE operator on Max whose site has no station yet holds no Workstation permission,
	and Frappe filtered Downtime Entry by its workstation only: it read every company's downtime, in lists and in
	Downtime Analysis. On UJS (from _cek_spbe), its station deleted, inside _check's rollback."""
	from frappe.desk.query_report import run
	from frappe.desk.reportview import get

	frappe.set_user("Administrator")
	assert frappe.db.count("Downtime Entry"), "no downtime to hide: run bpt.setup.seed_demo"
	assert "bpt.peran.kondisi_downtime" in frappe.get_hooks("permission_query_conditions").get("Downtime Entry", []), (
		"Downtime Entry's scope hook isn't loaded: bench clear-cache, and restart bench start after editing hooks.py")
	for ws in frappe.get_all("Workstation", filters={"plant_floor": UJI_SPBE}, pluck="name"):
		frappe.delete_doc("Workstation", ws, ignore_permissions=True)
	frappe.db.set_value("Company", UJI_SPBE, "bpt_paket", "Max")  # _cek_spbe left it on Pro
	frappe.get_doc({"doctype": "User", "email": UJI_OPERATOR, "first_name": "Uji", "send_welcome_email": 0,
		"roles": [{"role": OPERATOR_SPBE}]}).insert(ignore_permissions=True)
	atur(UJI_OPERATOR, UJI_SPBE, UJI_SPBE)
	assert MAX in frappe.get_roles(UJI_OPERATOR) and not frappe.db.exists("User Permission", {"user": UJI_OPERATOR, "allow": "Workstation"})
	rentang = {"from_date": "2000-01-01", "to_date": "2100-01-01"}
	frappe.set_user(UJI_OPERATOR)
	assert not _tanpa_cakupan_saya(UJI_OPERATOR), "an SPBE operator with no station yet is refused"
	assert not frappe.get_list("Downtime Entry"), "an SPBE with no station reads every company's downtime (Downtime Entry.bpt_plant_floor?)"
	assert not minta("/api/method/frappe.desk.reportview.get", doctype="Downtime Entry", fields=json.dumps(["name"]),
		ignore_user_permissions=1), "saring refuses the downtime list"
	assert not get(), "the downtime list (reportview.get) shows other companies' downtime"
	lap = laporan("Downtime Analysis", rentang)
	assert not lap["result"] and not (lap.get("chart") or {}).get("data", {}).get("labels"), f"Downtime Analysis: {lap['result'][:2]}"
	# the name in another case is the same report (MariaDB), past every exact-case check (leak hunt 2026-10-31)
	assert not minta("/api/method/frappe.desk.query_report.run", report_name="downtime analysis", filters=json.dumps(rentang))
	lap = laporan(**frappe.form_dict)
	assert not lap["result"] and not (lap.get("chart") or {}).get("data", {}).get("labels"), f"'downtime analysis': {lap['result'][:2]}"
	assert not run(frappe.form_dict.report_name, frappe.form_dict.filters)["result"], "'downtime analysis' export"
	# export_query runs Frappe's own report (not `laporan`) on the filters saring held: still nothing
	assert not run("Downtime Analysis", json.loads(_filter_laporan("Downtime Analysis", rentang)))["result"], "Downtime Analysis' export"
	lain = frappe.db.get_value("Downtime Entry", {"bpt_plant_floor": ("!=", UJI_SPBE)})
	assert not boleh("Downtime Entry", "read", doc=lain), f"an SPBE with no station opens {lain} (has_permission hook?)"
	# Max with no Workstation permission: another company's station sent with its own plant_floor, which permlevel 1 then
	# put back, changed that station's status (leak hunt 2026-12-09; peran.tersimpan)
	asing = frappe.get_all("Workstation", filters={"plant_floor": ("!=", UJI_SPBE)}, fields=["name", "status"], limit=1)[0]
	doc = frappe.get_doc("Workstation", asing.name)
	doc.update({"status": "Off" if asing.status == "Problem" else "Problem", "plant_floor": UJI_SPBE})
	ditolak(doc.save, f"{UJI_OPERATOR} changing {asing.name}")
	assert frappe.db.get_value("Workstation", asing.name, "status") == asing.status, f"{UJI_OPERATOR} changed {asing.name}"
	# its first station: its downtime, filed by utils.catat_downtime (ignore_permissions), carries its site, and shows
	frappe.set_user("Administrator")
	ws = frappe.get_doc({"doctype": "Workstation", "workstation_name": UJI_STASIUN, "plant_floor": UJI_SPBE,
		"workstation_type": "Manual", "bpt_stasiun": 1, "production_capacity": 1, "status": "Production"}).insert(ignore_permissions=True)
	ws.status = "Problem"
	ws.save(ignore_permissions=True)
	frappe.db.set_value("Workstation", ws.name, "bpt_mati_sejak", frappe.utils.add_to_date(None, minutes=-10), update_modified=False)
	ws.reload()
	ws.status = "Production"
	ws.save(ignore_permissions=True)
	dt = frappe.get_last_doc("Downtime Entry", {"workstation": ws.name})
	assert dt.bpt_plant_floor == UJI_SPBE, f"catat_downtime's Downtime Entry has no site: {dt.bpt_plant_floor}"
	frappe.set_user(UJI_OPERATOR)
	assert frappe.get_list("Downtime Entry", pluck="name") == [dt.name], "an SPBE operator doesn't read exactly its own downtime"
	baris = [r for r in laporan("Downtime Analysis", rentang)["result"] if isinstance(r, dict)]
	assert [r["workstation"] for r in baris] == [ws.name], f"Downtime Analysis: {baris}"
	# an SPBE-only Max makes no DO: no New button (boot), and the write refused (tersimpan)
	bi = frappe._dict(user=frappe._dict(can_create=list(frappe.get_user().can_create)))
	boot(bi)
	assert "Delivery Note" not in bi.user.can_create, f"{UJI_OPERATOR}: Desk offers a new DO"
	assert not tersimpan(frappe.new_doc("Delivery Note"), "create", UJI_OPERATOR), f"{UJI_OPERATOR} may create a DO"
	# fail closed: a scoped user left with no site reads no downtime (the hooks let Frappe's Workstation-only filter decide)
	frappe.set_user("Administrator")
	frappe.delete_doc("User Permission", frappe.db.get_value("User Permission", {"user": UJI_OPERATOR, "allow": "Plant Floor"}),
		ignore_permissions=True)
	assert kondisi_downtime(UJI_OPERATOR) == "1=0" and not boleh_downtime(dt, user=UJI_OPERATOR), "a scoped user with no site reads downtime"


def _cek_dua_pemilik():
	"""An owner of a BPT and an SPBE holding both owner roles (Phase 2): scoped to both PTs, given in Desk's order (the
	role, then each Company permission), reading the sites of its roles' kind (Pemilik SPBE alone the SPBE's, both roles
	both); one default each, the first given; Paket Max while either PT is Max."""
	from bpt import api

	frappe.set_user("Administrator")
	mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, ["name", "company"], as_dict=True)
	frappe.get_doc({"doctype": "User", "email": UJI_DUA, "first_name": "Uji", "send_welcome_email": 0,
		"roles": [{"role": PEMILIK_SPBE}]}).insert(ignore_permissions=True)
	for company in (UJI_SPBE, mbd.company):
		frappe.get_doc({"doctype": "User Permission", "user": UJI_DUA, "allow": "Company", "for_value": company,
			"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	izin = lambda: {(up.allow, up.for_value): up.is_default for up in frappe.get_all(  # noqa: E731
		"User Permission", filters={"user": UJI_DUA}, fields=["allow", "for_value", "is_default"])}
	akar = frappe.get_all("Warehouse", filters={"company": ("in", (UJI_SPBE, mbd.company)), "is_group": 1,
		"parent_warehouse": ("is", "not set")}, pluck="name")
	# an owner reads the sites of its roles' kind (leak hunt 2026-12-17): Pemilik SPBE alone the SPBE's, with Pemilik BPT the
	# BPT's too (and the gudang); both PTs' Company permissions stay either way
	def lantai(*pfs):
		return {("Plant Floor", p) for p in pfs} | {("Workstation", w) for w in frappe.get_all(
			"Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name")}

	ingin = {("Company", UJI_SPBE), ("Company", mbd.company), *lantai(UJI_SPBE)}
	for peran_ in ("Pemilik SPBE alone", "both owner roles"):
		if peran_ == "both owner roles":
			frappe.get_doc("User", UJI_DUA).add_roles(PEMILIK)
			ingin |= lantai(mbd.name) | {("Warehouse", w) for w in akar}  # the gudang only beside a BPT role (`PERAN_GUDANG`)
		assert set(izin()) == ingin, f"{peran_}: an owner of a BPT and an SPBE isn't scoped to both: {set(izin()) ^ ingin}"
		utama = sorted(k for k, d in izin().items() if d)
		assert utama == [("Company", UJI_SPBE), ("Plant Floor", UJI_SPBE)], f"{peran_}: not one default each, the first given: {utama}"
	assert MAX in frappe.get_roles(UJI_DUA), "an owner of two Max PTs has no Paket Max"
	frappe.db.set_value("Company", mbd.company, "bpt_paket", "Pro")  # set, not saved: MBD's own users stay as they are
	sinkron(UJI_DUA)
	assert MAX in frappe.get_roles(UJI_DUA), "Pro on the BPT took Paket Max while the SPBE is Max"
	frappe.db.set_value("Company", UJI_SPBE, "bpt_paket", "Pro")
	sinkron(UJI_DUA)
	assert MAX not in frappe.get_roles(UJI_DUA), "Pro on both PTs kept Paket Max"
	frappe.db.set_value("Company", mbd.company, "bpt_paket", "Max")
	frappe.set_user(UJI_DUA)
	assert set(frappe.get_list("Plant Floor", pluck="name")) == {UJI_SPBE, mbd.name}, "the dual owner doesn't read both sites"
	assert api.bpt_terlihat() == [mbd.name], "an SPBE on the dual owner's BPT screens"
	frappe.set_user("Administrator")


def _cek_dua_lokasi(minta):
	"""One PT with a BPT and an SPBE (design 2026-12-17): stock, gudang, DOs and customers are the BPT's. Its SPBE
	operator lists none of them (no Warehouse permission from `atur`, `stok` and `kirim` locked for the SPBE roles) and
	only its own stations; its BPT operator no SPBE station; its owner (both owner roles) reads both sites. On a throwaway
	Max PT inside _check's rollback."""
	from bpt import akses, setup

	def lihat(dt, **kw):  # the rows a list gives; a refused read counts as none
		try:
			return frappe.get_list(dt, pluck="name", limit_page_length=0, **kw)
		except frappe.PermissionError:
			frappe.clear_messages()
			return []

	frappe.set_user("Administrator")
	pt = UJI_DUA_LOKASI
	bpt_s = setup._S(pt, "UDL", "Kab. Uji", "Jawa Barat", 3, -6.9, 107.9, 1, 1)
	spbe_s = {**bpt_s, "pf": f"{pt} - SPBE", "kode": "UDLS", "jenis": "SPBE"}
	lang = frappe.local.lang
	try:
		bpt_pf = setup.pasang_situs(bpt_s, contoh=False)
		spbe_pf = setup.pasang_situs(spbe_s, contoh=False)
	finally:
		frappe.local.lang = lang
	frappe.db.set_value("Company", pt, "bpt_paket", "Max")
	assert frappe.db.get_value("Plant Floor", bpt_pf, "warehouse") and not frappe.db.get_value("Plant Floor", spbe_pf, "warehouse"), (
		"the gudang is on the BPT site only (stok.ensure_masters)")
	stok.ensure_masters(pt)  # a second run must not hand the gudang to the SPBE
	assert not frappe.db.get_value("Plant Floor", spbe_pf, "warehouse"), "ensure_masters gave the SPBE site a gudang"
	ws_bpt = set(frappe.get_all("Workstation", filters={"plant_floor": bpt_pf}, pluck="name"))
	ws_spbe = set(frappe.get_all("Workstation", filters={"plant_floor": spbe_pf}, pluck="name"))
	assert ws_bpt and ws_spbe, "pasang_situs made no stations"
	se = stok.entry(pt, "Material Receipt", [(stok.TABUNG, 5)])
	assert se, "no Stock Entry made"
	dn = frappe.get_doc({"doctype": "Delivery Note", "customer": frappe.db.get_value("Customer", {}), "company": pt,
		"items": [{"item_code": stok.TABUNG, "qty": 1, "rate": 0, "warehouse": stok.gudang(pt)}]})
	dn.flags.ignore_validate = True  # the DO's own rules need shipped cylinders; only its scope is judged here
	dn = dn.insert(ignore_permissions=True, ignore_mandatory=True).name
	pel = frappe.get_doc({"doctype": "Customer", "customer_name": "Uji Pelanggan Dua Lokasi", "customer_type": "Company",
		"customer_group": "Commercial", "territory": "Indonesia", "bpt_perusahaan": pt}).insert(ignore_permissions=True).name

	akun_ = {}
	for kunci, roles in (("pemilik", [PEMILIK, PEMILIK_SPBE]), ("bpt", [OPERATOR]), ("spbe", [OPERATOR_SPBE])):
		akun_[kunci] = f"uji-dualokasi-{kunci}@contoh.test"
		frappe.get_doc({"doctype": "User", "email": akun_[kunci], "first_name": "Uji", "send_welcome_email": 0,
			"roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
	atur(akun_["pemilik"], pt)
	atur(akun_["bpt"], pt, bpt_pf)
	atur(akun_["spbe"], pt, spbe_pf)
	akses.lupa()
	izin = lambda user: {(up.allow, up.for_value) for up in frappe.get_all(  # noqa: E731
		"User Permission", filters={"user": user}, fields=["allow", "for_value"])}
	assert not {a for a, _ in izin(akun_["spbe"])} & {"Warehouse"}, "an SPBE operator got a Warehouse permission"
	assert {a for a, _ in izin(akun_["bpt"])} >= {"Warehouse"} and {a for a, _ in izin(akun_["pemilik"])} >= {"Warehouse"}, (
		"a BPT operator or the owner lost the gudang's Warehouse permission")
	for kunci in ("pemilik", "bpt", "spbe"):
		assert MAX in frappe.get_roles(akun_[kunci]), f"{kunci} has no Paket Max: the stock lists below would prove nothing"

	frappe.set_user(akun_["spbe"])
	for dt in ("Stock Entry", "Stock Ledger Entry", "Delivery Note", "Customer", "Warehouse", "Bin"):
		assert not lihat(dt), f"an SPBE operator of a PT with a BPT lists {dt}: {lihat(dt)[:3]}"
	assert set(lihat("Workstation")) == ws_spbe, "an SPBE operator doesn't read exactly its own stations"
	assert not lihat("Downtime Entry", filters={"workstation": ("in", list(ws_bpt))}), "an SPBE operator reads the BPT's downtime"
	assert not akses.boleh("stok") and not akses.boleh("kirim"), "boleh gave an SPBE operator stok or kirim"
	# the Company form's open counts (get_open_count) count with get_all: Paket Max's DocPerms passed `boleh` for the BPT's
	# DOs and stock, so the SPBE operator counted them (leak hunt 2026-12-17)
	hitung = "/api/method/frappe.desk.notifications.get_open_count"
	stok_dt = ["Delivery Note", "Stock Entry", "Stock Ledger Entry"]
	assert not minta(hitung, doctype="Company", name=pt, items=json.dumps(stok_dt)), "saring refused the SPBE operator's open count"
	assert json.loads(frappe.local.form_dict["items"]) == [], f"an SPBE operator counts the BPT's stock: {frappe.local.form_dict['items']}"
	assert not minta(hitung, doctype="Company", name=pt) and not set(json.loads(frappe.local.form_dict["items"])) & set(stok_dt), (
		"the Company form's own dashboard counts the BPT's stock for an SPBE operator")
	# the stock helpers: no rows, or a refusal
	from erpnext.stock.dashboard.item_dashboard import get_data

	gudang = stok.gudang(pt)
	assert not get_data(), "an SPBE operator reads the item dashboard"
	assert not get_data(warehouse=gudang, item_code=stok.TABUNG), "an SPBE operator reads the BPT's bins in the item dashboard"
	assert not stok_lantai(gudang), "an SPBE operator reads the BPT's stock summary"
	ditolak(lambda: stok_bin(stok.TABUNG, gudang), f"{akun_['spbe']}: stok_bin")
	# the Stock Ledger report: run in-process it filters by Warehouse permission only (an SPBE operator has none: every row),
	# so the request gate (`saring`, `_fitur_metode`: Setelan Akses `stok`) is what refuses it
	buku = "/api/method/frappe.desk.query_report.run"
	laporan_stok = {"report_name": "Stock Ledger", "filters": json.dumps({"company": pt, "from_date": "2000-01-01", "to_date": "2100-01-01"})}
	assert minta(buku, **laporan_stok), "an SPBE operator runs the BPT's Stock Ledger"
	frappe.set_user(akun_["bpt"])
	assert not minta(buku, **laporan_stok), "a BPT operator can't run its own Stock Ledger"
	assert set(lihat("Workstation")) == ws_bpt, "a BPT operator doesn't read exactly its own stations"
	assert se in lihat("Stock Entry") and dn in lihat("Delivery Note") and pel in lihat("Customer"), (
		"a BPT operator lost the PT's stock, DO or customer")
	for kunci in ("bpt", "pemilik"):  # the switch keeps what the roles' own features give
		frappe.set_user(akun_[kunci])
		assert not minta(hitung, doctype="Company", name=pt, items=json.dumps(stok_dt)), f"saring refused {kunci}'s open count"
		assert json.loads(frappe.local.form_dict["items"]) == stok_dt, f"{kunci} lost the PT's stock counts: {frappe.local.form_dict['items']}"
	frappe.set_user(akun_["pemilik"])
	assert set(lihat("Workstation")) == ws_bpt | ws_spbe, "the owner doesn't read both sites' stations"
	assert se in lihat("Stock Entry") and dn in lihat("Delivery Note"), "the owner lost the PT's stock or DO"
	assert set(lihat("Plant Floor")) == {bpt_pf, spbe_pf}, "the owner doesn't read both sites"
	# an owner by role kind (leak hunt 2026-12-17): Pemilik BPT alone reads the BPT's site, stations and downtime and none of
	# the SPBE's; Pemilik SPBE added, both; Pemilik SPBE alone, the SPBE's only
	frappe.set_user("Administrator")
	henti = {}
	for ws, pf in ((next(iter(ws_bpt)), bpt_pf), (next(iter(ws_spbe)), spbe_pf)):
		henti[pf] = frappe.get_doc({"doctype": "Downtime Entry", "workstation": ws, "from_time": "2026-12-01 08:00:00",
			"to_time": "2026-12-01 09:00:00", "stop_reason": "Machine malfunction"}).insert(ignore_permissions=True).name
		assert frappe.db.get_value("Downtime Entry", henti[pf], "bpt_plant_floor") == pf, "a downtime without its site"
	satu = "uji-dualokasi-satu@contoh.test"
	frappe.get_doc({"doctype": "User", "email": satu, "first_name": "Uji", "send_welcome_email": 0,
		"roles": [{"role": PEMILIK}]}).insert(ignore_permissions=True)
	atur(satu, pt)

	def kind(*ws_ada, pf_ada):
		frappe.set_user(satu)
		assert set(lihat("Plant Floor")) == set(pf_ada), f"{satu} reads the sites {lihat('Plant Floor')}, not {pf_ada}"
		assert set(lihat("Workstation")) == set().union(*ws_ada), f"{satu} reads the stations {lihat('Workstation')}"
		assert set(lihat("Downtime Entry", filters={"name": ("in", list(henti.values()))})) == {henti[p] for p in pf_ada}, (
			f"{satu} reads the downtime {lihat('Downtime Entry')}")
		frappe.set_user("Administrator")

	kind(ws_bpt, pf_ada=[bpt_pf])  # Pemilik BPT alone
	frappe.get_doc("User", satu).add_roles(PEMILIK_SPBE)
	kind(ws_bpt, ws_spbe, pf_ada=[bpt_pf, spbe_pf])
	frappe.get_doc("User", satu).remove_roles(PEMILIK)
	kind(ws_spbe, pf_ada=[spbe_pf])  # Pemilik SPBE alone
	assert not {a for a, _ in izin(satu)} & {"Warehouse"}, "a Pemilik SPBE alone got the gudang's Warehouse permission"
	frappe.set_user("Administrator")


def _cek_spbe(minta):
	"""The owner side for BPT + SPBE (Jesse 2026-10-30), on a throwaway SPBE company inside _check's rollback: an owner of
	two PTs reads the union of their sites, one default each; an SPBE is in scope but on no BPT screen; ERPNext's default
	warehouses go, an SPBE's tank stays."""
	from bpt import alokasi, api, setup

	frappe.set_user("Administrator")
	lang, frappe.local.lang = frappe.local.lang, "id"  # ERPNext names the company's warehouses in the site language
	try:
		frappe.get_doc(
			{"doctype": "Company", "company_name": UJI_SPBE, "abbr": "UJS", "default_currency": "IDR", "country": "Indonesia",
			"create_chart_of_accounts_based_on": "Standard Template", "chart_of_accounts": "Standard"}
		).insert(ignore_permissions=True)
	finally:
		frappe.local.lang = lang
	induk = frappe.db.get_value("Warehouse", {"company": UJI_SPBE, "is_group": 1, "parent_warehouse": ("is", "not set")})
	tangki = frappe.get_doc(
		{"doctype": "Warehouse", "warehouse_name": "Tangki LPG", "company": UJI_SPBE, "parent_warehouse": induk}
	).insert(ignore_permissions=True).name
	bawaan = [f"{frappe._(n, lang='id')} - UJS" for n in stok.GUDANG_ERPNEXT]
	assert all(frappe.db.exists("Warehouse", w) for w in bawaan), f"ERPNext's default warehouses are named otherwise: {bawaan}"
	# accounting off on every company; the gudang only on a BPT's
	setup._siapkan_perusahaan()
	assert not frappe.db.get_value("Company", UJI_SPBE, "enable_perpetual_inventory"), "_siapkan_perusahaan left an SPBE's accounting on"
	assert not frappe.db.exists("Warehouse", stok.gudang(UJI_SPBE)), "_siapkan_perusahaan gave an SPBE company a Gudang BPT"
	stok.ensure_masters(UJI_SPBE)
	assert frappe.db.exists("Warehouse", tangki), "ensure_masters deleted an SPBE's empty tank (only GUDANG_ERPNEXT may go)"
	assert not any(frappe.db.exists("Warehouse", w) for w in bawaan), "ensure_masters kept ERPNext's default warehouses named in id"
	# a Company permission without a scoped role gives nothing (sinkron made anyone holding one Paket Max)
	pengguna = frappe.get_doc({"doctype": "User", "email": UJI_PEMILIK, "first_name": "Uji", "send_welcome_email": 0}).insert(
		ignore_permissions=True).name
	izin = lambda: {  # noqa: E731
		(up.allow, up.for_value): up.is_default
		for up in frappe.get_all("User Permission", filters={"user": pengguna}, fields=["allow", "for_value", "is_default"])
	}
	utama = lambda: sorted(x for x, d in izin().items() if d)  # noqa: E731
	frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": UJI_SPBE,
		"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	assert set(izin()) == {("Company", UJI_SPBE)} and MAX not in frappe.get_roles(pengguna), f"no role, yet scoped: {izin()}"
	# the role after the Company permission (Desk's order) scopes the user; with no site yet it is refused (fail closed)
	# and gets no Paket Max (K1: atur gives it only with a site)
	u = frappe.get_doc("User", pengguna)
	u.add_roles(PEMILIK, PEMILIK_SPBE)  # both kinds: an owner reads the sites of its roles' kind (2026-12-17), SMD's BPT below
	assert ("Warehouse", induk) in izin() and MAX not in frappe.get_roles(pengguna), f"ubah missed the role given second: {izin()}"
	segar = lambda d: d.modified == frappe.db.get_value(d.doctype, d.name, "modified")  # noqa: E731
	assert MAX not in {r.role for r in u.roles} and segar(u), "Desk's User form kept a stale copy (TimestampMismatchError next)"
	assert _tanpa_cakupan_saya(pengguna) and pengguna in tanpa_cakupan(), "an owner with no Plant Floor permission isn't refused"
	frappe.set_user(pengguna)
	assert minta("/api/method/bpt.api.default_plant_floor"), "saring let an owner with no Plant Floor permission through"
	frappe.set_user("Administrator")
	# an SPBE site: in its owner's scope; no Alokasi row, no BPT role key
	frappe.get_doc({"doctype": "Plant Floor", "floor_name": UJI_SPBE, "company": UJI_SPBE, "warehouse": tangki, "bpt_kode": "UJS",
		"bpt_jenis": "SPBE"}).insert(ignore_permissions=True)
	ws = frappe.get_doc(
		{"doctype": "Workstation", "workstation_name": "UJS-06 Uji Kebocoran", "plant_floor": UJI_SPBE, "workstation_type": "Otomatis",
		"bpt_stasiun": 6, "production_capacity": 1, "status": "Production"}
	).insert(ignore_permissions=True).name
	assert {("Plant Floor", UJI_SPBE), ("Workstation", ws)} <= set(izin()), f"an SPBE isn't in its owner's scope: {izin()}"
	assert MAX in frappe.get_roles(pengguna), "the owner's first site didn't bring Paket Max (a Max company)"
	assert not _tanpa_cakupan_saya(pengguna), "an owner of an SPBE is refused"
	assert not alokasi.sinkron() and not frappe.db.exists(alokasi.DT, {"plant_floor": UJI_SPBE}), "an SPBE got an Alokasi row"
	setup._isi_kunci()
	assert not frappe.db.get_value("Workstation", ws, "bpt_kunci"), "_isi_kunci gave an SPBE station a BPT role key"
	# a second PT: the union of both, one default each (the one it had), and sinkron again changes nothing for anyone
	smd = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
	frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": smd.company,
		"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	akar = frappe.db.get_value("Warehouse", {"company": smd.company, "is_group": 1, "parent_warehouse": ("is", "not set")})
	ingin = {("Company", UJI_SPBE), ("Company", smd.company), ("Warehouse", induk), ("Warehouse", akar), ("Plant Floor", UJI_SPBE),
		("Plant Floor", smd.name), *(("Workstation", w) for w in frappe.get_all("Workstation", filters={"plant_floor": ("in", [UJI_SPBE, smd.name])}, pluck="name"))}
	assert set(izin()) == ingin, f"an owner of two PTs isn't scoped to both: {set(izin()) ^ ingin}"
	assert utama() == [("Company", UJI_SPBE), ("Plant Floor", UJI_SPBE)], f"not one default each, the one it had: {utama()}"
	semua_izin = lambda: frappe.get_all("User Permission", fields=["name", "user", "allow", "for_value", "is_default"], order_by="name")  # noqa: E731
	sebelum = semua_izin()
	sinkron()
	assert semua_izin() == sebelum, "a second sinkron changed someone's User Permissions"
	# BPT screens show the BPT only; another company stays refused; a stock report gets the default company
	mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, ["name", "company"], as_dict=True)
	frappe.set_user(pengguna)
	assert set(frappe.get_list("Plant Floor", pluck="name")) == {UJI_SPBE, smd.name}, "the owner doesn't read both sites"
	assert api.bpt_terlihat() == [smd.name] and [x["name"] for x in api.peta()["sites"]] == [smd.name], "an SPBE on a BPT screen"
	assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == {smd.name}, "an owner of two PTs reads another BPT"
	assert not minta("/api/method/bpt.api.default_plant_floor"), "saring refuses an owner of two PTs"
	ditolak(lambda: api.twin_snapshot(mbd.name), pengguna)
	ditolak(lambda: _filter_laporan("Stock Projected Qty", {"company": mbd.company}), pengguna)
	assert json.loads(_filter_laporan("Stock Projected Qty", {}))["company"] == UJI_SPBE, "a stock report without a company: not the default"
	assert json.loads(_filter_laporan("Stock Ledger", {"company": smd.company}))["company"] == smd.company, "its second PT refused"
	# Pertamina reads the SPBE's Plant Floor, but no BPT screen shows it
	frappe.set_user(setup.PERTAMINA_USER)
	assert UJI_SPBE in frappe.get_list("Plant Floor", pluck="name"), "Pertamina doesn't read an SPBE"
	assert UJI_SPBE not in api.bpt_terlihat() and UJI_SPBE not in {x["name"] for x in api.peta()["sites"]}, "an SPBE on Pertamina's map"
	# one tier per owner: Max while any of its companies is Max
	frappe.set_user("Administrator")
	uji = frappe.get_doc("Company", UJI_SPBE)
	uji.bpt_paket = "Pro"
	uji.save()  # doc_event: re-scopes its users
	assert MAX in frappe.get_roles(pengguna), "Pro on one of two PTs took Paket Max"
	paket = frappe.db.get_value("Company", smd.company, "bpt_paket")
	frappe.db.set_value("Company", smd.company, "bpt_paket", "Pro")  # set, not saved: SMD's own users stay as they are
	sinkron(pengguna)
	assert MAX not in frappe.get_roles(pengguna), "Pro on both PTs kept Paket Max"
	frappe.db.set_value("Company", smd.company, "bpt_paket", paket)
	# removing a company in Desk (after_delete) takes its site, stations and gudang; the last one takes everything
	frappe.delete_doc("User Permission", frappe.db.get_value("User Permission", {"user": pengguna, "allow": "Company", "for_value": UJI_SPBE}),
		ignore_permissions=True)
	ingin = {x for x in ingin if x[1] not in (UJI_SPBE, induk, ws)}
	assert set(izin()) == ingin, f"a removed company left its scope (User Permission after_delete hook?): {set(izin()) ^ ingin}"
	assert utama() == [("Company", smd.company), ("Plant Floor", smd.name)], f"the default didn't move to the PT left: {utama()}"
	# an edit in Desk moving the row to another PT moves the scope (on_update; review 2026-10-30: it kept the old PT's sites)
	up = frappe.get_doc("User Permission", frappe.db.get_value("User Permission", {"user": pengguna, "allow": "Company"}))
	up.for_value = mbd.company
	up.save(ignore_permissions=True)
	assert ("Plant Floor", mbd.name) in izin() and not set(izin()) & ingin, f"an edited Company permission kept the old PT: {izin()}"
	frappe.delete_doc("User Permission", up.name, ignore_permissions=True)
	assert not izin(), f"the last company removed left permissions: {izin()}"
	# the role first, then the first Company permission (Desk leaves Is Default off): _tulis makes it the default, and the
	# form gets that copy back
	up = frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": smd.company,
		"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	assert up.is_default and segar(up), "Desk's User Permission form kept the copy from before it became the default"
	# a second row for the same PT, limited to one doctype (Frappe allows it), never becomes a second default (broke migrate)
	frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": smd.company,
		"apply_to_all_doctypes": 0, "applicable_for": "Delivery Note"}).insert(ignore_permissions=True)
	assert frappe.db.count("User Permission", {"user": pengguna, "allow": "Company", "is_default": 1}) == 1, "two default companies"
	# the owner role taken away takes Paket Max (it kept Max's screens on the old scope); peran then leaves the user alone:
	# removing its Company permissions wipes nothing set by hand
	u.reload()
	u.remove_roles(PEMILIK, PEMILIK_SPBE)
	assert MAX not in frappe.get_roles(pengguna) and MAX not in {r.role for r in u.roles} and segar(u), "Paket Max outlived the owner role"
	for name in frappe.get_all("User Permission", filters={"user": pengguna, "allow": "Company"}, pluck="name"):
		frappe.delete_doc("User Permission", name, ignore_permissions=True)
	assert ("Plant Floor", smd.name) in izin(), "removing a Company permission wiped a user peran doesn't scope"

