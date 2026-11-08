"""`User.bpt_dibuat_pemilik` (an owner made this account, `replikasi/akun_pemilik.py`) was filled in by Frappe's new-form
defaults: a Link to Company took the creator's default company, so an account a System Manager made in Desk was marked
too, and then refused any role but operator ("Tidak diizinkan.", demo-bpt 2026-11-09). The field now has
`ignore_user_permissions`. Clear only the marks of accounts a Desk admin created (the row's `owner` is Administrator or
a System Manager, and no owner): a mark whose owner was later deleted or demoted stays, else H1 would come back (leak
hunt 2026-11-09). User is not replicated."""

import frappe

from bpt import peran
from bpt.replikasi import akun


def execute():
	if not frappe.db.has_column("User", akun.FIELD_PEMILIK):
		return
	peran_dari = lambda r: set(frappe.get_all("Has Role", filters={"role": r, "parenttype": "User"}, pluck="parent"))  # noqa: E731
	pemilik, admin = peran_dari(peran.PEMILIK), peran_dari("System Manager") | {"Administrator"}
	for u in frappe.get_all("User", filters={akun.FIELD_PEMILIK: ("is", "set")}, fields=["name", "owner"]):
		if u.owner in admin and u.owner not in pemilik:
			frappe.db.set_value("User", u.name, akun.FIELD_PEMILIK, None, update_modified=False)
