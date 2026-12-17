"""Alokasi: Pertamina's daily tabung allocation per BPT, and whether the BPT has annealing (Jesse 2026-10-22).

One Alokasi Tabung row per BPT in Pertamina's network: every BPT with records (a Plant Floor with a BPT code, linked)
and every BPT on Pertamina's registered list (bpt/terdaftar.json, by name; the map's copies). Pertamina
edits every row, a Pertamina MOR user its own MOR's, an owner or operator reads its own BPT's row only. Frappe's User
Permission filter lets a row with an empty plant_floor through, so the scope is a query condition and a has_permission
hook of its own (hooks.py).

In the hybrid split (design §6.6) the on-prem copy owns the figures: Pertamina edits them there and the puller pushes
them to the cloud (`replikasi.salinan.dorong_alokasi` -> `replikasi.sumber.alokasi`), the one write path copy -> cloud.
On the cloud (mode sumber) with a copy connected (`akses.ada_salinan`) `alokasi_harian` and `annealing` are read-only
for everyone, System Manager included: a Property Setter (`baca_saja_cloud`, from `setup.ensure_setup`) so no screen
offers an edit, and `cek_tulis` as the last fence. While on-prem is pending (no copy connected, Abel 2026-11-24) the
cloud owns them: Pertamina and Pertamina MOR edit them there by Setelan Akses `alokasi_ubah`. Each side still
creates its own rows (`sinkron`); a push is matched by the row's Plant Floor, not its name (a renamed BPT's row keeps
the name it was created with), and registered BPTs' rows (no Plant Floor) are not pushed.
"""

import hashlib

import frappe

from bpt import peran

DT = "Alokasi Tabung"
# what the copy pushes (§6.6); on the cloud only replication writes them
DIKIRIM = ("alokasi_harian", "annealing")
# the cloud's record of the newest push applied per row (sumber.alokasi): a hand edit could block or replay pushes
DIJAGA = (*DIKIRIM, "diubah_salinan")
ALOKASI_MAKS = 100_000  # tabung a day; the cloud refuses a push above it, so the copy refuses to store one
# how automated a BPT is, shown as its pin colour on BPT Live's map (red, blue, green; Jesse and Samuel 2026-11-13).
# Our team sets it (permlevel 1, System Manager); not a figure, so neither pushed nor guarded on the cloud
OTOMASI = ("Manual", "Semi Otomatis", "Otomatis Penuh")
TOLAK_CLOUD = "Alokasi diisi Pertamina di salinan on-prem; di cloud hanya bisa dibaca."


def terdaftar() -> list[dict]:
	"""Pertamina's registered BPTs that have no records here (one source, also for BPT Live's map): MOR 3 from "LIST BPT
	TERBARU TAHUN 2026" (6 sales areas, 106 BPTs; Jesse 2026-10-22). Locations researched 2026-10-22: presisi "titik" =
	the BPT's own map listing, "alamat" = a geocoded street address, "kecamatan" = only the district, "tidak_ditemukan" =
	not found (no dot, still counted). Sources and notes per BPT: tools/bpt_mor3_2026.json."""
	return frappe.get_file_json(frappe.get_app_path("bpt", "terdaftar.json"))


def terdaftar_terlihat() -> list[dict]:
	"""The registered list as this user may see it (bpt.api.peta, the Asisten's map copies): Pertamina and System Managers
	all of it, a Pertamina MOR user its own MOR's rows, anyone else none. Served from here, never in a bundle: /assets is
	public, and the list is Pertamina's (audit 2026-10-26)."""
	scope = _lingkup(frappe.session.user)
	if scope is None:
		return terdaftar()
	if isinstance(scope, str):
		return [t for t in terdaftar() if scope and f"MOR {t['mor']}" == scope]
	return []


def _lingkup(user: str):
	"""None: every row; a MOR ("MOR 3"); or the set of Plant Floors whose rows this user may read."""
	if user == "Guest":  # peran._bebas lets Guest through (Frappe gates it); here it would be every row and the whole list
		return set()
	if peran._bebas(user):
		return None
	roles = set(frappe.get_roles(user))
	if peran.PERTAMINA in roles:
		return None
	if peran.PERTAMINA_MOR in roles:
		return frappe.db.get_value("User", user, "bpt_mor") or ""
	if roles & {peran.OPERATOR, peran.PEMILIK}:
		return {up.get("doc") for up in frappe.permissions.get_user_permissions(user).get("Plant Floor", [])}
	return set()


def kondisi(user=None) -> str:
	"""permission_query_conditions: lists, reports and get_list hold to the user's rows."""
	scope = _lingkup(user or frappe.session.user)
	if scope is None:
		return ""
	if isinstance(scope, str):
		return f"`tab{DT}`.mor = {frappe.db.escape(scope)}" if scope else "1=0"
	return f"`tab{DT}`.plant_floor in ({', '.join(frappe.db.escape(p) for p in sorted(scope))})" if scope else "1=0"


def boleh(doc, ptype=None, user=None) -> bool:
	"""has_permission: the same rule per row; an owner or operator only reads its own BPT's row."""
	scope = _lingkup(user or frappe.session.user)
	if scope is None:
		return True
	def dalam(d) -> bool:
		if isinstance(scope, str):
			return bool(scope) and d.mor == scope
		return ptype in (None, "read", "report", "print", "export") and d.plant_floor in scope

	# a stored row by what is stored AND what is sent: a MOR user sent another MOR's row with its own `mor`, and
	# permlevel 1 put the stored one back after the check (leak hunt 2026-12-09); its own row sent with another MOR stays
	# refused, not silently put back
	nama = doc.get("name")
	ada = nama and not doc.is_new() and frappe.db.get_value(DT, nama, ["mor", "plant_floor"], as_dict=True)
	return dalam(doc) and (not ada or dalam(ada))


def sinkron() -> int:
	"""A row for every BPT that has none yet (idempotent, every migrate); never touches an allocation or annealing. A BPT
	with records keeps its link, MOR and `nonaktif` in step with its Plant Floor. Names match by `bengkel.lipat_nama` (spaces
	trimmed and collapsed, upper case), the fold the Bengkel Baru screen refuses a typed name by (Abel 2026-11-06)."""
	from bpt.bengkel import lipat_nama  # bengkel imports this module
	from bpt.setup import SITUS  # setup imports this module

	# a sample site registered under another name (setup.SITUS `terdaftar`, UJB) takes that registered row
	daftar_sebagai = {s["pf"]: s["terdaftar"] for s in SITUS if s.get("terdaftar")}
	ada = {lipat_nama(n): n for n in frappe.get_all(DT, pluck="name")}
	# a renamed Plant Floor keeps its row (Frappe renames the link, not the row): match the link first
	per_pf = dict(frappe.get_all(DT, filters={"plant_floor": ("is", "set")}, fields=["plant_floor", "name"], as_list=True))
	baru = 0

	def tambah(bpt, mor, plant_floor=None, nonaktif=0):
		nonlocal baru
		frappe.get_doc(
			{"doctype": DT, "bpt": bpt, "mor": mor, "plant_floor": plant_floor, "nonaktif": nonaktif}
		).insert(ignore_permissions=True)
		ada[lipat_nama(bpt)] = bpt
		baru += 1

	# `nonaktif` follows its Plant Floor's `bpt_nonaktif` (Abel 2026-11-06): not a figure, so cek_tulis lets it change on
	# the cloud, and not replicated (each side derives it from its own Plant Floor)
	for pf in frappe.get_all(
		"Plant Floor", filters=peran.BPT, fields=["name", "company", "bpt_mor", "bpt_nonaktif"], order_by="creation"
	):
		# a BPT added to an SPBE's PT is named `<PT> - BPT` (bengkel.tambah_lokasi): its row, registered or not, is the PT's
		sebagai = daftar_sebagai.get(pf.name) or (pf.company if pf.name == f"{pf.company} - BPT" else pf.name)
		nama, na = per_pf.get(pf.name) or ada.get(lipat_nama(sebagai)), int(bool(pf.bpt_nonaktif))
		if not nama:
			tambah(sebagai, pf.bpt_mor, pf.name, na)
		elif tuple(frappe.db.get_value(DT, nama, ["plant_floor", "mor", "nonaktif"])) != (pf.name, pf.bpt_mor, na):
			frappe.db.set_value(DT, nama, {"plant_floor": pf.name, "mor": pf.bpt_mor, "nonaktif": na})
	for t in terdaftar():
		if lipat_nama(t["nama"]) not in ada:
			tambah(t["nama"], f"MOR {t['mor']}")
	from bpt import spk  # spk imports this module

	spk.ikut_alokasi()  # the set_value above skipped doc_events: SPKs follow their row's new link or MOR
	return baru


def _nilai(field: str, x):
	if field == "diubah_salinan":
		return frappe.utils.get_datetime(x) if x else None
	return frappe.utils.cint(x)


def cek_tulis(doc, method=None):
	"""doc_event `validate` and `on_update` of Alokasi Tabung (on_update too: `flags.ignore_validate` skips
	validate). While no copy is connected (`akses.ubah_cloud`, Abel 2026-11-24) a user with `alokasi_ubah` writes the
	figures on the cloud; the rest below holds for everyone else. On the cloud (mode sumber) the figures are the
	copy's (§6.6): a change of `alokasi_harian`,
	`annealing` or `diubah_salinan` without `frappe.flags.bpt_replikasi` is refused, whatever the path (form, Report
	grid, frappe.client.set_value, bulk edit, import all save the document). A new row may only carry zeros, as
	`sinkron` creates it: an import or a delete-and-recreate would otherwise set figures the copy never sent. In
	tunggal and salinan it does nothing. The Property Setter keeps screens from offering the edit, so nobody sees
	this refusal in normal use."""
	from bpt import akses  # akses imports peran, which this module imports
	from bpt.replikasi import mode

	if mode() != "sumber" or frappe.flags.bpt_replikasi:
		return
	if akses.ubah_cloud("alokasi_ubah"):  # no copy connected: the cloud owns the figures (Abel 2026-11-24)
		return
	if doc.is_new() or doc.flags.in_insert:
		berubah = any(_nilai(f, doc.get(f)) for f in DIJAGA)
	else:
		lama = doc.get_doc_before_save()
		if lama is None:
			if method != "validate":
				frappe.throw(TOLAK_CLOUD, frappe.PermissionError)  # nothing to compare with: fail closed
			lama = frappe.db.get_value(DT, doc.name, list(DIJAGA), as_dict=True) or frappe._dict()
		berubah = any(_nilai(f, doc.get(f)) != _nilai(f, lama.get(f)) for f in DIJAGA)
	if berubah:
		frappe.throw(TOLAK_CLOUD, frappe.PermissionError)


def baca_saja_cloud() -> None:
	"""From `setup.ensure_setup` (every migrate): in mode sumber with a copy connected (`akses.ada_salinan`) the two
	figures are read-only on every screen (Property Setter `read_only`, so the form and the Report grid never offer an
	edit that `cek_tulis` would refuse with a dialog); otherwise the Property Setters are removed. Setting
	`bpt_replikasi_klien` takes effect in `cek_tulis` at once; the screens follow at the next migrate (or `bench execute
	bpt.alokasi.baca_saja_cloud`), part of the on-prem hand-over (`docs/deploy-prep.md`)."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	from bpt import akses
	from bpt.replikasi import mode

	if mode() == "sumber" and akses.ada_salinan():
		for f in DIKIRIM:
			make_property_setter(DT, f, "read_only", 1, "Check", validate_fields_for_doctype=False)
		return
	ada = frappe.get_all(
		"Property Setter",
		filters={"doc_type": DT, "field_name": ("in", DIKIRIM), "property": "read_only"},
		pluck="name",
	)
	for n in ada:
		frappe.delete_doc("Property Setter", n, ignore_permissions=True, force=True)
	if ada:
		frappe.clear_cache(doctype=DT)


def contoh() -> str:
	"""Sample allocations (DATA CONTOH, Jesse 2026-10-22), fixed per BPT name so a rerun gives the same figures. A BPT with
	records gets about 5 % above its latest day's volume (api._hari), rounded to 50, and annealing where it has an
	annealing station (Workstation bpt_kunci "anneal", Ciayu; only there are sample retests R4, Jesse 2026-11-03); a
	registered BPT gets 800-1,800 tabung a day in steps of 50 and annealing about one in three. A row a person edited
	(modified_by isn't Administrator) keeps its figures: seed_demo wiped Pertamina's edits of PT ADAM JAYA ABADI and PT
	SAMUDERA INDONESIA TERBARU on 2026-10-30. Overwrites the rest: `bench --site bpt.localhost execute
	bpt.alokasi.contoh`, or setup.seed_demo."""
	from bpt.api import _hari
	from bpt.replikasi import mode

	if mode() == "sumber":
		frappe.throw(
			"Alokasi contoh tidak jalan di mode sumber: angkanya dari salinan on-prem.", frappe.ValidationError
		)
	anneal = set(frappe.get_all("Workstation", filters={"bpt_kunci": "anneal"}, pluck="plant_floor"))
	for r in frappe.get_all(DT, fields=["name", "plant_floor", "modified_by"]):
		if r.modified_by != "Administrator":
			continue
		h = int(hashlib.md5(r.name.encode()).hexdigest(), 16)
		if r.plant_floor:
			alokasi = round((_hari(r.plant_floor)[2]["processed"] or 1200) * 1.05 / 50) * 50
			annealing = int(r.plant_floor in anneal)
		else:
			alokasi, annealing = 800 + h % 21 * 50, int(h >> 8 & 0xFF < 85)
		frappe.db.set_value(DT, r.name, {"alokasi_harian": alokasi, "annealing": annealing}, update_modified=False)
	frappe.db.commit()
	n = frappe.db.count(DT)
	return f"{n} allocations, {frappe.db.count(DT, {'annealing': 1})} with annealing, total {int(frappe.db.sql(f'select sum(alokasi_harian) from `tab{DT}`')[0][0] or 0):,} tabung a day"


def otomasi_contoh() -> int:
	"""Samuel 2026-11-13 ("acak dulu"): a random automation level, fixed per BPT name, for every row still without one,
	but only on a site with sample BPTs (`bpt_data_contoh`): a real server's rows wait for our team. A level set by
	hand is never overwritten. From setup.seed_demo and patch otomasi_contoh."""
	if not frappe.db.exists("Plant Floor", {"bpt_data_contoh": 1}):
		return 0
	contoh = set(frappe.get_all("Plant Floor", filters={"bpt_data_contoh": 1}, pluck="name"))
	n = 0
	for r in frappe.get_all(DT, filters={"otomasi": ("in", ("", None))}, fields=["name", "plant_floor"]):
		if r.plant_floor and r.plant_floor not in contoh:  # a real bengkel beside the samples
			continue
		h = int(hashlib.md5(f"otomasi:{r.name}".encode()).hexdigest(), 16)
		frappe.db.set_value(DT, r.name, "otomasi", OTOMASI[h % len(OTOMASI)], update_modified=False)
		n += 1
	return n


def otomasi_peta(sites: list[dict], terdaftar_: list[dict]) -> None:
	"""api.peta: each site's (by its Plant Floor) and registered BPT's (by folded name) automation level, "" when unset.
	Read past permissions (the field is permlevel 1) for the BPTs peta has already scoped."""
	from bpt.bengkel import lipat_nama

	rows = frappe.get_all(DT, filters={"otomasi": ("is", "set")}, fields=["name", "plant_floor", "otomasi"])
	per_pf = {r.plant_floor: r.otomasi for r in rows if r.plant_floor}
	per_nama = {lipat_nama(r.name): r.otomasi for r in rows}
	for s in sites:
		s["otomasi"] = per_pf.get(s["name"], "")
	for t in terdaftar_:
		t["otomasi"] = per_nama.get(lipat_nama(t["nama"]), "")


def nama_situs(terdaftar_: list[dict], sites: set) -> None:
	"""api.peta: a registered BPT whose Alokasi row links one of `sites` (the Plant Floors this user sees) under another
	name (UJB, registered as PT PATRA TRADING UJUNG BERUNG) is renamed to it in place, so the map's name match
	(peta.js `lipat`) draws no copy pin beside the real site and the MOR's registered count stays."""
	from bpt.bengkel import lipat_nama

	pf = {
		lipat_nama(r.name): r.plant_floor
		for r in frappe.get_all(DT, filters={"plant_floor": ("in", list(sites) or [""])}, fields=["name", "plant_floor"])
	}
	for t in terdaftar_:
		if (p := pf.get(lipat_nama(t["nama"]))) and lipat_nama(p) != lipat_nama(t["nama"]):
			t["nama"] = p


def _check_otomasi():
	"""`bench --site bpt.localhost execute bpt.alokasi._check_otomasi` (after seed_demo; rolled back): every sample BPT has
	a level, api.peta sends it per site and per registered BPT, otomasi_contoh never overwrites a level set by hand,
	and only a System Manager may write the field (permlevel 1)."""
	from bpt import api

	try:
		frappe.set_user("Administrator")
		kosong = frappe.get_all(
			DT, filters={"otomasi": ("in", ("", None)), "plant_floor": ("is", "set")}, fields=["plant_floor"]
		)
		contoh = set(frappe.get_all("Plant Floor", filters={"bpt_data_contoh": 1}, pluck="name"))
		assert contoh, "no sample BPT: run bpt.setup.seed_demo first"
		assert not [r for r in kosong if r.plant_floor in contoh], "a sample BPT has no otomasi: run patch otomasi_contoh"
		d = api.peta()
		assert all(s.get("otomasi") in (*OTOMASI, "") for s in d["sites"]), "api.peta: a site's otomasi"
		assert all(t.get("otomasi") in (*OTOMASI, "") for t in d["terdaftar"]), "api.peta: a registered BPT's otomasi"
		assert {s["otomasi"] for s in d["sites"] if s["name"] in contoh} <= set(OTOMASI), "a sample site without a level"
		nama = frappe.db.get_value(DT, {"plant_floor": ("in", sorted(contoh))}, "name")
		lain = next(o for o in OTOMASI if o != frappe.db.get_value(DT, nama, "otomasi"))
		frappe.db.set_value(DT, nama, "otomasi", lain, update_modified=False)
		otomasi_contoh()
		assert frappe.db.get_value(DT, nama, "otomasi") == lain, "otomasi_contoh overwrote a level set by hand"
		meta = frappe.get_meta(DT).get_field("otomasi")
		assert meta.permlevel == 1 and "System Manager" in meta.read_only_depends_on, "otomasi must be our team's"
		tulis = {p.role for p in frappe.get_meta(DT).permissions if p.permlevel == 1 and p.write}
		assert tulis == {"System Manager"}, f"permlevel 1 writers: {tulis}"
		# Pertamina and a MOR user write their rows' figures, never the level: Frappe puts a permlevel-1 field back
		from bpt import setup

		for user in (setup.PERTAMINA_USER, setup.MOR_USER):
			frappe.set_user(user)
			baris = frappe.get_list(DT, filters={"plant_floor": ("in", sorted(contoh))}, pluck="name", limit=1)
			assert baris, f"{user} reads no sample BPT's Alokasi row"
			d = frappe.get_doc(DT, baris[0])
			lama = frappe.db.get_value(DT, d.name, "otomasi")
			d.otomasi = next(o for o in OTOMASI if o != lama)
			d.save()
			assert frappe.db.get_value(DT, d.name, "otomasi") == lama, f"{user} changed a BPT's otomasi"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
	return "otomasi ok"


def _jejak() -> tuple:
	"""Row count and a checksum of every row's figures and `modified`: a check must leave both as they were."""
	return tuple(
		frappe.db.sql(
			"select count(*), md5(group_concat(concat_ws(0x1f, `name`, `alokasi_harian`, `annealing`, "
			f"`modified`, ifnull(`diubah_salinan`, '')) order by `name`)) from `tab{DT}`"
		)[0]
	)


def _baca_saja() -> list[str]:
	return sorted(
		frappe.get_all(
			"Property Setter",
			filters={"doc_type": DT, "field_name": ("in", DIKIRIM), "property": "read_only"},
			pluck="field_name",
		)
	)


def _check_mode(kosong=False):
	"""`bench --site bpt.localhost execute bpt.alokasi._check_mode`. Rolled back (a savepoint per case): on the cloud
	(mode sumber, faked by konfig_uji) every path that saves a row refuses a change of the copy's figures
	without `frappe.flags.bpt_replikasi`, `contoh()` is refused, and the Property Setters make the two fields
	read-only only there. Asserts the Alokasi Tabung rows and Property Setters are unchanged afterwards.
	`kosong` (first-time server setup): with no BPT yet, a registered BPT's row stands in."""
	import inspect

	from bpt import hooks, setup
	from bpt.replikasi import konfig_uji

	# on_update also carries spk.ikut_alokasi (an SPK follows its Alokasi row's MOR and Plant Floor)
	pasang = {"validate": "bpt.alokasi.cek_tulis", "on_update": ["bpt.alokasi.cek_tulis", "bpt.spk.ikut_alokasi"]}
	assert hooks.doc_events.get(DT) == pasang, hooks.doc_events.get(DT)
	aktif = frappe.get_hooks("doc_events").get(DT, {})
	assert all("bpt.alokasi.cek_tulis" in aktif.get(e, []) for e in pasang), (
		f"the cached hooks lack cek_tulis ({aktif}): restart bench start, then clear-cache"
	)
	assert "alokasi.baca_saja_cloud()" in inspect.getsource(setup.ensure_setup)
	nama = frappe.db.get_value(DT, {"plant_floor": ("is", "set")}, "name", order_by="name")
	if not nama and kosong:
		# an empty server has only the registered list's rows; cek_tulis judges them the same way
		nama = frappe.db.get_value(DT, {}, "name", order_by="name")
	assert nama, "no Alokasi Tabung row with a BPT: run bpt.setup.seed_demo first"
	asli, ps_awal = _jejak(), _baca_saja()
	# figures to protect (the site may hold zeros); rolled back with the rest
	frappe.db.set_value(DT, nama, {"alokasi_harian": 1250, "annealing": 1}, update_modified=False)
	awal = _jejak()
	frappe.set_user("Administrator")

	def ditolak(langkah, galat=frappe.PermissionError, ditulis_dulu=False):
		"""Refused, and nothing written before the refusal (checked before the rollback). `ditulis_dulu`: an
		on_update refusal comes after Frappe's write; the request's rollback undoes it, as here."""
		frappe.db.savepoint("cek_alokasi")
		try:
			try:
				langkah()
			except galat:
				frappe.clear_messages()
			else:
				raise AssertionError(f"{langkah.__doc__}: not refused")
			assert ditulis_dulu or _jejak() == awal, f"{langkah.__doc__}: the row changed before the refusal"
		finally:
			frappe.db.rollback(save_point="cek_alokasi")
		assert _jejak() == awal, f"{langkah.__doc__}: the row changed"

	def lolos(langkah):
		frappe.db.savepoint("cek_alokasi")
		try:
			langkah()
		finally:
			frappe.db.rollback(save_point="cek_alokasi")

	def ubah(**nilai):
		flags = nilai.pop("_flags", {})

		def langkah():
			doc = frappe.get_doc(DT, nama)
			doc.update(nilai)
			doc.flags.update(flags)
			doc.save(ignore_permissions=True)

		langkah.__doc__ = f"save {sorted(nilai)}"
		return langkah

	lama = frappe.db.get_value(DT, nama, ["alokasi_harian", "annealing"], as_dict=True)
	# a copy connected (`akses.ada_salinan`): the copy owns the figures, every refusal of before 2026-11-24 holds
	klien = {"bpt_replikasi_klien": {"cek-klien@contoh.invalid": {}}}
	try:
		with konfig_uji(bpt_mode="sumber", **klien):
			ditolak(ubah(alokasi_harian=(lama.alokasi_harian or 0) + 50))
			ditolak(ubah(annealing=1 - (lama.annealing or 0)))
			ditolak(ubah(alokasi_harian=str((lama.alokasi_harian or 0) + 50)))  # a string from a client
			ditolak(ubah(diubah_salinan="2026-01-01 00:00:00"))
			# ignore_validate skips validate: on_update refuses
			ditolak(
				ubah(alokasi_harian=(lama.alokasi_harian or 0) + 50, _flags={"ignore_validate": True}),
				ditulis_dulu=True,
			)

			def simpan_flags():
				"""frappe.client.save with flags in_insert and zeroed figures (would pass as a new row)"""
				m = frappe.db.get_value(DT, nama, "modified")
				frappe.client.save(
					{
						"doctype": DT,
						"name": nama,
						"alokasi_harian": 0,
						"annealing": 0,
						"modified": str(m),
						"flags": {"in_insert": 1, "ignore_validate": 1},
					}
				)

			ditolak(simpan_flags)

			def set_value():
				"""frappe.client.set_value (the Report grid's in-place edit)"""
				frappe.client.set_value(DT, nama, "alokasi_harian", (lama.alokasi_harian or 0) + 50)

			ditolak(set_value)

			def bulk():
				"""frappe.client.bulk_update (catches the error and reports it)"""
				hasil = frappe.client.bulk_update(
					frappe.as_json([{"doctype": DT, "docname": nama, "alokasi_harian": 7}])
				)
				assert hasil["failed_docs"], hasil
				raise frappe.PermissionError

			ditolak(bulk)

			def baru_isi():
				"""a new row with figures (import, delete and recreate)"""
				frappe.get_doc(
					{"doctype": DT, "bpt": "Cek Alokasi Baru", "mor": "MOR 3", "alokasi_harian": 100}
				).insert(ignore_permissions=True)

			ditolak(baru_isi)
			ditolak(lambda: contoh(), frappe.ValidationError)
			lolos(ubah())  # nothing changed: a save passes
			lolos(ubah(mor=lama.get("mor") or "MOR 3"))
			lolos(
				lambda: frappe.get_doc({"doctype": DT, "bpt": "Cek Alokasi Baru", "mor": "MOR 3"}).insert(
					ignore_permissions=True
				)
			)

			def sinkron_lagi():
				t = terdaftar()[0]["nama"]
				frappe.delete_doc(DT, t, ignore_permissions=True, force=True)
				assert sinkron() == 1, "sinkron did not recreate the row on the cloud"

			lolos(sinkron_lagi)

			def replikasi():
				lama_flag = frappe.flags.bpt_replikasi
				frappe.flags.bpt_replikasi = True
				try:
					ubah(alokasi_harian=(lama.alokasi_harian or 0) + 50, annealing=1)()
				finally:
					frappe.flags.bpt_replikasi = lama_flag

			lolos(replikasi)

			frappe.db.savepoint("cek_ps")
			baca_saja_cloud()
			assert _baca_saja() == sorted(DIKIRIM), _baca_saja()
			frappe.clear_cache(doctype=DT)
			assert all(frappe.get_meta(DT).get_field(f).read_only for f in DIKIRIM), "fields not read-only"
			for m in ("tunggal", "salinan", None):
				with konfig_uji(bpt_mode=m):
					baca_saja_cloud()
					assert _baca_saja() == [], f"{m}: the read-only Property Setters stayed"
			frappe.db.rollback(save_point="cek_ps")
		frappe.clear_cache(doctype=DT)

		# no copy connected (on-prem pending, Abel 2026-11-24): the cloud is the figures' owner, by `alokasi_ubah`
		with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
			frappe.db.savepoint("cek_ps")
			from frappe.custom.doctype.property_setter.property_setter import make_property_setter

			for f in DIKIRIM:  # what an earlier migrate with a copy connected left
				make_property_setter(DT, f, "read_only", 1, "Check", validate_fields_for_doctype=False)
			baca_saja_cloud()
			assert _baca_saja() == [], f"no copy connected: the read-only Property Setters stayed {_baca_saja()}"
			frappe.db.rollback(save_point="cek_ps")
			ditolak(lambda: contoh(), frappe.ValidationError)  # sample data never on the cloud
			lolos(ubah(alokasi_harian=(lama.alokasi_harian or 0) + 50, annealing=1 - (lama.annealing or 0)))
		frappe.clear_cache(doctype=DT)
		_check_cloud_tanpa_salinan(kosong, klien, ditolak, lolos)

		for m in ("tunggal", "salinan"):
			with konfig_uji(bpt_mode=m):
				lolos(
					ubah(alokasi_harian=(lama.alokasi_harian or 0) + 50, annealing=1 - (lama.annealing or 0))
				)
				ditolak(ubah(alokasi_harian=ALOKASI_MAKS + 1), frappe.ValidationError)
				lolos(ubah(alokasi_harian=ALOKASI_MAKS))

		# `nonaktif` follows the Plant Floor only (leak hunt RISK 4, Bengkel Baru): permlevel 1, so a Pertamina user,
		# who writes the figures on the copy, can't flip it through set_value (Frappe puts a level-1 value back)
		pertamina = frappe.db.get_value("User", {"name": "pertamina@contoh.test", "enabled": 1})
		if pertamina or not kosong:
			assert pertamina, "no pertamina@contoh.test: run bpt.setup.seed_demo first"
			with konfig_uji(bpt_mode="salinan"):
				frappe.db.savepoint("cek_nonaktif")
				na = frappe.db.get_value(DT, nama, "nonaktif")
				try:
					frappe.set_user(pertamina)
					try:
						frappe.client.set_value(DT, nama, "nonaktif", 1 - (na or 0))
					except frappe.PermissionError:
						frappe.clear_messages()
					assert frappe.db.get_value(DT, nama, "nonaktif") == na, "Pertamina flipped Alokasi nonaktif"
				finally:
					frappe.set_user("Administrator")
					frappe.db.rollback(save_point="cek_nonaktif")
	finally:
		frappe.db.rollback()
		frappe.clear_cache(doctype=DT)
	assert _jejak() == asli, f"the check left Alokasi Tabung changed: {asli} -> {_jejak()}"
	assert _baca_saja() == ps_awal, f"Property Setters changed: {ps_awal} -> {_baca_saja()}"
	return "ok"


def _check_cloud_tanpa_salinan(kosong, klien, ditolak, lolos) -> None:
	"""Inside `_check_mode`'s rollback: the cloud with no copy connected, per role (Task 6, Abel 2026-11-24). Pertamina
	with `alokasi_ubah` sets a figure through the Report grid's path, a MOR user only on its own MOR's row, an operator
	is refused with the old text, Pertamina with the switch off is refused, and with a copy connected Pertamina is
	refused `TOLAK_CLOUD` again. Skipped on an empty server (no sample users)."""
	from bpt import akses, setup
	from bpt.replikasi import konfig_uji

	pertamina, mor3, operator = setup.PERTAMINA_USER, setup.MOR_USER, setup.OPERATOR
	if kosong and not frappe.db.exists("User", pertamina):
		return
	for u in (pertamina, mor3, operator):
		assert frappe.db.exists("User", {"name": u, "enabled": 1}), f"no {u}: run bpt.setup.seed_demo first"
	mor = frappe.db.get_value("User", mor3, "bpt_mor")
	op_pf = frappe.get_all("User Permission", {"user": operator, "allow": "Plant Floor"}, pluck="for_value")
	sendiri = frappe.db.get_value(DT, {"mor": mor, "plant_floor": ("is", "set")}, "name", order_by="name")
	lain = frappe.db.get_value(DT, {"mor": ("!=", mor), "plant_floor": ("is", "set")}, "name", order_by="name")
	milik_op = frappe.db.get_value(DT, {"plant_floor": ("in", op_pf or [""])}, "name")
	assert sendiri and lain and milik_op, "no Alokasi rows for MOR 3, another MOR and the operator: run seed_demo"

	def set_nilai(user, nama, nilai):
		def langkah():
			frappe.set_user(user)
			try:
				frappe.client.set_value(DT, nama, "alokasi_harian", nilai)
			finally:
				frappe.set_user("Administrator")

		langkah.__doc__ = f"{user} sets {nama}"
		return langkah

	def teks(langkah, harus=TOLAK_CLOUD):
		frappe.db.savepoint("cek_teks")
		try:
			langkah()
		except frappe.PermissionError as e:
			frappe.clear_messages()
			assert harus in str(e), f"{langkah.__doc__}: refused with {e!s:.120}, not {harus}"
		else:
			raise AssertionError(f"{langkah.__doc__}: not refused")
		finally:
			frappe.db.rollback(save_point="cek_teks")
			frappe.set_user("Administrator")

	def sendiri_tersimpan():
		set_nilai(pertamina, lain, 1234)()
		assert frappe.db.get_value(DT, lain, "alokasi_harian") == 1234, "Pertamina's figure was not stored"
		set_nilai(mor3, sendiri, 777)()
		assert frappe.db.get_value(DT, sendiri, "alokasi_harian") == 777, "the MOR user's figure was not stored"

	try:
		akses._tulis(akses.BAWAAN)
		with konfig_uji(bpt_mode="sumber", bpt_replikasi_klien=None):
			lolos(sendiri_tersimpan)
			# the MOR scope is not a switch: another MOR's row stays closed
			ditolak(set_nilai(mor3, lain, 777), frappe.PermissionError)

			def operator_simpan():
				frappe.set_user(operator)
				doc = frappe.get_doc(DT, milik_op)
				doc.alokasi_harian = (doc.alokasi_harian or 0) + 50
				doc.save(ignore_permissions=True)  # past its DocPerms: cek_tulis is the fence

			operator_simpan.__doc__ = "an operator's save past its DocPerms"
			teks(operator_simpan)
			akses._tulis({**akses.BAWAAN, peran.PERTAMINA: akses.BAWAAN[peran.PERTAMINA] - {"alokasi_ubah"}})
			akses.terapkan()  # its DocPerm write goes with the switch; cek_tulis refuses a save past it too

			def pertamina_tanpa():
				frappe.set_user(pertamina)
				doc = frappe.get_doc(DT, lain)
				doc.alokasi_harian = (doc.alokasi_harian or 0) + 50
				doc.save(ignore_permissions=True)

			pertamina_tanpa.__doc__ = "Pertamina with alokasi_ubah off"
			teks(pertamina_tanpa)
			akses._tulis(akses.BAWAAN)
			akses.terapkan()
		# a copy connected: Pertamina's save is refused with the old text, whatever its switch
		with konfig_uji(bpt_mode="sumber", **klien):
			teks(set_nilai(pertamina, lain, 1234))
	finally:
		frappe.set_user("Administrator")
		akses.lupa()
