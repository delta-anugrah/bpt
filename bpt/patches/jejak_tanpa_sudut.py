"""Station 10's afkir trail text was "min 1,8xx mm < 1,905 → afkir" (setup._hasil). The on-prem copy refuses "<"
and ">" in every replicated value (replikasi/periksa.py: `simpan` writes raw SQL, so Frappe's sanitizing never runs),
so the first page with such a row stopped the puller for good (tahap Berhenti, `html:Jejak Proses Tabung.hasil`;
found by Task 13's two-site run). This rewrites the stored text to setup.TEBAL_AFKIR's words and logs the retests
for replication (a no-op outside mode sumber). Not on a copy: its rows come from the cloud. An unknown `bpt_mode`
throws (`pastikan_mode`) instead of returning, so Frappe does not log the patch as done and it runs again once the
mode is fixed (patches run before after_migrate's own mode check)."""

import frappe

from bpt.replikasi import log, mode, pastikan_mode

LAMA = " < 1,905 → afkir"
BARU = " di bawah 1,905 → afkir"


def execute():
	pastikan_mode()
	if mode() == "salinan":
		return
	induk = frappe.db.sql_list(
		"select distinct parent from `tabJejak Proses Tabung` where hasil like %s", (f"%{LAMA}",)
	)
	if not induk:
		return
	frappe.db.sql(
		"update `tabJejak Proses Tabung` set hasil = replace(hasil, %s, %s) where hasil like %s",
		(LAMA, BARU, f"%{LAMA}"),
	)
	log.catat_banyak("Retest Tabung", induk)  # the change log carries parents; their trail comes along
