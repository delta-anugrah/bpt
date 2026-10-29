"""Administrator signs in with an OTP on a copy too (Abel 2026-10-29, `replikasi.akun._2fa_admin`). A copy set up before
that may still hold Administrator sessions opened by password alone: end them once. Other modes: nothing."""

import frappe

from bpt.replikasi import salinan_atau_asing


def execute():
	if not salinan_atau_asing():
		return
	for sid in frappe.db.sql_list("select sid from `tabSessions` where user = 'Administrator'"):
		frappe.db.sql("delete from `tabSessions` where sid = %s", [sid])
		frappe.cache.hdel("session", sid)
