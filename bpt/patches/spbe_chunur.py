"""The sample SPBE PT Tampomas Elpiji (TPM, Kab. Sumedang) became PT Chunur (CNR, Kab. Cianjur), after the proposal
film's "SPBE CHUNUR COMPANY" (Abel 2026-12-09). A seeded site keeps its records and links: Company, Plant Floor and the
eight Workstations are renamed (rename_doc moves every Link: User Permissions, SPBE.plant_floor), not deleted and
reseeded; then its code, town and map point, and its operator account (renamed, or made when someone deleted it).
Only a sample site (`bpt_data_contoh` 1); never on the copy, whose data comes from the cloud. The Company's abbreviation
stays TPM (ERPNext's abbreviation change rewrites every account and cost center; an SPBE posts nothing)."""

import frappe

from bpt import replikasi, setup

LAMA, OPERATOR_LAMA, KODE_LAMA = "PT Tampomas Elpiji", "operator@tampomas.test", "TPM"


def execute():
	replikasi.pastikan_mode()
	if replikasi.mode() == "salinan":
		return
	s = next(x for x in setup.SITUS if x["jenis"] == "SPBE")
	if not frappe.db.get_value("Plant Floor", LAMA, "bpt_data_contoh") or frappe.db.exists(
		"Plant Floor", s["pf"]
	):
		return
	if frappe.db.get_value("Plant Floor", LAMA, "company") == LAMA and not frappe.db.exists(
		"Company", s["company"]
	):
		frappe.rename_doc("Company", LAMA, s["company"], force=True)
	frappe.rename_doc("Plant Floor", LAMA, s["pf"], force=True)
	for ws in frappe.get_all("Workstation", {"plant_floor": s["pf"]}, pluck="name"):
		if ws.startswith(KODE_LAMA + "-"):
			frappe.rename_doc("Workstation", ws, s["kode"] + ws[len(KODE_LAMA) :], force=True)
	pf = frappe.get_doc("Plant Floor", s["pf"])
	pf.update(
		{
			"bpt_kode": s["kode"],
			"bpt_kota": s["kota"],
			"bpt_wilayah": s["wilayah"],
			"bpt_lintang": s["lintang"],
			"bpt_bujur": s["bujur"],
		}
	)
	pf.save(ignore_permissions=True)  # doc_events: peran.ubah re-scopes, the change log and BPT Live see it
	if frappe.db.exists("User", OPERATOR_LAMA) and not frappe.db.exists("User", s["operator"]):
		frappe.rename_doc("User", OPERATOR_LAMA, s["operator"], force=True)
		# User is not replicated: no change-log entry needed
		frappe.db.set_value(
			"User", s["operator"], {"email": s["operator"], "last_name": "Chunur", "username": "operator.cnr"}
		)
	setup._pengguna_situs(s)  # the operator back if it was deleted, and both scoped by peran.atur
