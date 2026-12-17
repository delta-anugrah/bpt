"""Persediaan BPT: cylinders in and out, consumables and spare parts, as ERPNext Stock Entries (no money).

Cylinders belong to Pertamina, so everything is valued at 0 (allow_zero_valuation_rate) and the company runs without
perpetual inventory: stock moves post no GL. A BPT has one gudang (Jesse 2026-10-20), so stock only says how many
cylinders are on site; passed, afkir or shipped is each Tabung LPG's status. A day is closed once (`tutup_hari`), from
its Retest Tabung records: the day's cylinders received into the gudang, that day's consumables issued from it."""

import frappe
from frappe.utils import getdate, nowdate

from bpt.replikasi import log, salinan_atau_asing

TABUNG = "TBG-3KG"
GUDANG = "Gudang BPT"
# the non-group warehouses ERPNext makes with every company (Company.create_default_warehouses), in English or, named in
# the site language, Indonesian ("Toko - SMD"): BPT has one gudang, so ensure_masters deletes these while empty
GUDANG_ERPNEXT = ("Stores", "Work In Progress", "Finished Goods", "Goods In Transit")
# (item code, name, group, uom)
BARANG = [
	(TABUNG, "Tabung LPG 3 kg", "Products", "Nos"),
	("PLAT-50G", "Plat Penyeimbang 50 g", "Consumable", "Nos"),
	("CAT", "Cat Tabung", "Consumable", "Kg"),
	("SEAL-TAPE", "Seal Tape Katup", "Consumable", "Meter"),
	("PASIR-BLAST", "Pasir Sandblast", "Consumable", "Kg"),
	("KATUP", "Katup Tabung 3 kg", "Consumable", "Nos"),
	("SC-NOZZLE-BLAST", "Nozzle Sandblast", "Consumable", "Nos"),
	("SC-SEAL-HIDRO", "Seal Mesin Hidrostatik", "Consumable", "Nos"),
	("SC-ELEKTRODA-LAS", "Elektroda Las", "Consumable", "Kg"),
]
# DATA CONTOH: use per cylinder that passed a station -> (item, the station's role key, qty per cylinder). By key, since
# each BPT numbers its own layout (Workstation.bpt_kunci; SMD's seal tape is 10, the default's 16, Jesse 2026-10-29).
# Valves are counted from the records instead (Retest Tabung.valve_diganti: valve afkir at the valve test, a new one fitted).
PEMAKAIAN = [("PASIR-BLAST", "blast", 0.5), ("CAT", "cat", 0.12), ("SEAL-TAPE", "seal", 0.3)]


def gudang(company: str) -> str:
	return f"{GUDANG} - {frappe.get_cached_value('Company', company, 'abbr')}"


def ensure_masters(company: str):
	"""The gudang and the items. Idempotent; runs from setup._siapkan_perusahaan for every BPT company (and the default
	one). ERPNext's four default warehouses (GUDANG_ERPNEXT) are deleted while they have no stock ledger: one BPT, one
	gudang. Any other warehouse stays: an SPBE's tanks, or a gudang someone added (until 2026-10-30 every empty warehouse
	went, an SPBE's too). ponytail: one BPT per company (tutup_hari's closed-day check is per company); a second BPT of
	one company needs a gudang and a check per plant."""
	wh = gudang(company)
	if not frappe.db.exists("Warehouse", wh):
		induk = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ("is", "not set")})
		frappe.get_doc(
			{"doctype": "Warehouse", "warehouse_name": GUDANG, "company": company, "parent_warehouse": induk}
		).insert(ignore_permissions=True)
	# no site-wide default gudang: it would point every company's forms at one BPT's, and other companies' users couldn't
	# read Stock Settings at all (a Link outside their User Permissions). Each user's own gudang is their default.
	# Cleared before the deletes: on a fresh site the wizard points it at "Stores", which then can't be deleted.
	if frappe.db.get_single_value("Stock Settings", "default_warehouse"):
		frappe.db.set_single_value("Stock Settings", "default_warehouse", None)
	bawaan = (*GUDANG_ERPNEXT, *(frappe._(n, lang="id") for n in GUDANG_ERPNEXT))
	for lain in frappe.get_all("Warehouse", filters={"company": company, "is_group": 0, "warehouse_name": ("in", bawaan)}, pluck="name"):
		if not frappe.db.exists("Stock Ledger Entry", {"warehouse": lain}):
			frappe.delete_doc("Warehouse", lain, ignore_permissions=True)
	# BPT sites only: an SPBE of the same company has no gudang (a blank bpt_jenis counts as BPT, as ensure_setup fills it)
	filters = {"company": company, "warehouse": ("is", "not set"), "bpt_jenis": ("!=", "SPBE")}
	for pf in frappe.get_all("Plant Floor", filters=filters, pluck="name"):
		frappe.db.set_value("Plant Floor", pf, "warehouse", wh)
		log.catat("Plant Floor", pf)
	for code, name, group, uom in BARANG:
		if not frappe.db.exists("Item", code):
			frappe.get_doc(
				{
					"doctype": "Item", "item_code": code, "item_name": name, "item_group": group, "stock_uom": uom,
					"is_stock_item": 1, "include_item_in_manufacturing": 0, "valuation_rate": 0,
				}
			).insert(ignore_permissions=True)


def entry(company: str, purpose: str, rows: list[tuple], tanggal=None, jam="17:00:00", **extra) -> str | None:
	"""Submit one zero-valued Material Receipt (into the gudang) or Material Issue (out of it). rows: (item, qty)."""
	wh = gudang(company)
	items = [
		{
			"item_code": item, "qty": qty, "allow_zero_valuation_rate": 1, "basic_rate": 0,
			"s_warehouse": wh if purpose == "Material Issue" else None,
			"t_warehouse": wh if purpose == "Material Receipt" else None,
		}
		for item, qty in rows
		if qty > 0
	]
	if not items:
		return None
	se = frappe.get_doc(
		{
			"doctype": "Stock Entry", "stock_entry_type": purpose, "company": company, "items": items,
			"set_posting_time": 1, "posting_date": tanggal or nowdate(), "posting_time": jam, **extra,
		}
	)
	se.insert(ignore_permissions=True)
	se.submit()
	return se.name


@frappe.whitelist()
def tutup_hari(plant_floor: str, tanggal: str) -> str:
	"""Post one day's cylinder and consumable movements from its Retest Tabung records. Once per day."""
	frappe.only_for(("System Manager", "Stock Manager"))
	tanggal = getdate(tanggal)
	company = frappe.db.get_value("Plant Floor", plant_floor, "company")
	if frappe.db.exists("Stock Entry", {"company": company, "bpt_tanggal": tanggal, "docstatus": 1}):
		return f"{tanggal} sudah ditutup"
	hasil = dict(
		frappe.db.sql(
			"select status, count(*) from `tabRetest Tabung` where plant_floor = %s and tanggal = %s group by status",
			(plant_floor, tanggal),
		)
	)
	if not hasil:
		return f"{tanggal}: tidak ada retest"
	plat, katup = frappe.db.sql(
		"""select coalesce(sum(jumlah_plat), 0), coalesce(sum(valve_diganti), 0) from `tabRetest Tabung`
		where plant_floor = %s and tanggal = %s""",
		(plant_floor, tanggal),
	)[0]
	lewat = dict(
		frappe.db.sql(
			"""select j.langkah, count(*) from `tabJejak Proses Tabung` j join `tabRetest Tabung` r on r.name = j.parent
			where r.plant_floor = %s and r.tanggal = %s group by j.langkah""",
			(plant_floor, tanggal),
		)
	)
	# the trail counts steps by this BPT's station numbers
	no = dict(frappe.get_all("Workstation", filters={"plant_floor": plant_floor, "bpt_kunci": ("is", "set")},
		fields=["bpt_kunci", "bpt_stasiun"], as_list=True))
	lulus, afkir = hasil.get("Lulus", 0), hasil.get("Afkir", 0)
	kw = dict(tanggal=tanggal, bpt_tanggal=tanggal)
	entry(company, "Material Receipt", [(TABUNG, lulus + afkir)], jam="16:00:00", **kw)
	# ponytail: fails the whole day when a consumable runs out (no negative stock); restock and run it again
	bahan = [("PLAT-50G", plat), ("KATUP", katup)]
	bahan += [(item, round(lewat.get(no.get(kunci), 0) * per, 2)) for item, kunci, per in PEMAKAIAN]
	entry(company, "Material Issue", bahan, **kw)
	return f"{tanggal}: {lulus} lulus, {afkir} afkir, {plat} plat"


def tutup_terakhir(company: str):
	"""The last closed day: cylinders retested up to then are in the warehouses."""
	return frappe.db.sql(
		"select max(bpt_tanggal) from `tabStock Entry` where company = %s and docstatus = 1", company
	)[0][0]


def hari_terbuka(plant_floor: str) -> list:
	"""Days before today with retests and no closing yet, oldest first."""
	return frappe.db.sql_list(
		"""select distinct r.tanggal from `tabRetest Tabung` r where r.plant_floor = %s and r.tanggal < %s
		and not exists (select 1 from `tabStock Entry` s where s.company = %s and s.bpt_tanggal = r.tanggal
		and s.docstatus = 1) order by r.tanggal""",
		(plant_floor, nowdate(), frappe.db.get_value("Plant Floor", plant_floor, "company")),
	)


def bpt_tutup() -> list[str]:
	"""The Plant Floors whose days `tutup_kemarin` closes: BPTs (an SPBE has no retests) with sample data
	(`bpt_data_contoh` 1). A real bengkel's consumables use sample rates (`PEMAKAIAN`) and would fail every day on an
	empty gudang (Bengkel Baru spec call 7, Abel 2026-11-06), so it is left out."""
	from bpt import peran  # peran imports stok

	return frappe.get_all("Plant Floor", filters=peran.BPT | {"bpt_data_contoh": 1}, pluck="name")


def tutup_kemarin():
	"""Daily scheduler: close every open day before today, oldest first, per BPT plant floor. A failing day (say a
	consumable ran out) is logged and stops that plant there, so no later day posts over the hole. The on-prem copy has
	no stock (its records come from the cloud, which closes its own days): it does nothing."""
	if salinan_atau_asing():  # an unknown mode counts as a copy
		return
	for pf in bpt_tutup():
		for day in hari_terbuka(pf):
			try:
				tutup_hari(pf, day)
				frappe.db.commit()
			except Exception:
				frappe.db.rollback()
				frappe.log_error(f"BPT: tutup hari {pf} {day} gagal")
				break
