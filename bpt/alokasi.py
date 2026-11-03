"""Alokasi: Pertamina's daily tabung allocation per BPT, and whether the BPT has annealing (Jesse 2026-10-22).

One Alokasi Tabung row per BPT in Pertamina's network: every BPT with records (a Plant Floor with a BPT code, linked)
and every BPT on Pertamina's registered list (bpt/terdaftar.json, by name; the map's copies). Pertamina
edits every row, a Pertamina MOR user its own MOR's, an owner or operator reads its own BPT's row only. Frappe's User
Permission filter lets a row with an empty plant_floor through, so the scope is a query condition and a has_permission
hook of its own (hooks.py).
"""

import hashlib

import frappe

from bpt import peran

DT = "Alokasi Tabung"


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
	if isinstance(scope, str):
		return bool(scope) and doc.mor == scope
	return ptype in (None, "read", "report", "print", "export") and doc.plant_floor in scope


def sinkron() -> int:
	"""A row for every BPT that has none yet (idempotent, every migrate); never touches an allocation or annealing. A BPT
	with records keeps its link and MOR in step with its Plant Floor."""
	ada = {n.upper(): n for n in frappe.get_all(DT, pluck="name")}
	# a renamed Plant Floor keeps its row (Frappe renames the link, not the row): match the link first
	per_pf = dict(frappe.get_all(DT, filters={"plant_floor": ("is", "set")}, fields=["plant_floor", "name"], as_list=True))
	baru = 0

	def tambah(bpt, mor, plant_floor=None):
		nonlocal baru
		frappe.get_doc({"doctype": DT, "bpt": bpt, "mor": mor, "plant_floor": plant_floor}).insert(ignore_permissions=True)
		ada[bpt.upper()] = bpt
		baru += 1

	for pf in frappe.get_all("Plant Floor", filters=peran.BPT, fields=["name", "bpt_mor"], order_by="creation"):
		nama = per_pf.get(pf.name) or ada.get(pf.name.upper())
		if not nama:
			tambah(pf.name, pf.bpt_mor, pf.name)
		elif tuple(frappe.db.get_value(DT, nama, ["plant_floor", "mor"])) != (pf.name, pf.bpt_mor):
			frappe.db.set_value(DT, nama, {"plant_floor": pf.name, "mor": pf.bpt_mor})
	for t in terdaftar():
		if t["nama"].upper() not in ada:
			tambah(t["nama"], f"MOR {t['mor']}")
	return baru


def contoh() -> str:
	"""Sample allocations (DATA CONTOH, Jesse 2026-10-22), fixed per BPT name so a rerun gives the same figures. A BPT with
	records gets about 5 % above its latest day's volume (api._hari), rounded to 50, and annealing where it has an
	annealing station (Workstation bpt_kunci "anneal", Ciayu; only there are sample retests R4, Jesse 2026-11-03); a
	registered BPT gets 800-1,800 tabung a day in steps of 50 and annealing about one in three. A row a person edited
	(modified_by isn't Administrator) keeps its figures: seed_demo wiped Pertamina's edits of PT ADAM JAYA ABADI and PT
	SAMUDERA INDONESIA TERBARU on 2026-10-30. Overwrites the rest: `bench --site bpt.localhost execute
	bpt.alokasi.contoh`, or setup.seed_demo."""
	from bpt.api import _hari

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
