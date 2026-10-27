"""BPT machine ingestion: a BPT's own machine posts retest results to the cloud (`bpt.mesin.kirim`).

This module holds the constants and the account test the endpoint builds on. The machine is a Website User with
the single role `PERAN`, no Desk and no DocType permission; its BPT is `User.bpt_mesin_bpt`, never anything the
machine sends. `Retest Tabung.id_mesin` is the idempotency key, so a resent batch never enters twice.
"""

import frappe

PERAN = "Mesin BPT"  # the machine account's only role (Website User, no Desk, no DocType permission)
METODE = ("bpt.mesin.kirim",)  # the only method a machine account may call (the endpoint comes with Task 3)
VERSI = 1  # wire version of a batch
BATAS_RETEST = 200  # retests per batch
BATAS_PANGGIL_MESIN = 60  # calls per 60 s per account (site config `bpt_mesin_batas_panggil`)


def pengguna_mesin(user: str) -> bool:
	"""True for a machine account. Administrator has every role, so it is never one (same as replikasi)."""
	if not user or user in ("Administrator", "Guest"):
		return False
	return PERAN in frappe.get_roles(user)


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: create the role Mesin BPT (no Desk). Idempotent; never grants a permission."""
	if not frappe.db.exists("Role", PERAN):
		frappe.get_doc({"doctype": "Role", "role_name": PERAN, "desk_access": 0}).insert(
			ignore_permissions=True
		)


def _check():
	"""Part 1 (read only, no writes): the groundwork exists. Run: bench --site bpt.localhost execute bpt.mesin._check"""
	from bpt.replikasi import skema

	f = frappe.get_meta("Retest Tabung").get_field("id_mesin")
	assert f, "Retest Tabung.id_mesin is missing: run bench --site bpt.localhost migrate"
	assert (
		f.unique == 1 and f.read_only == 1 and f.no_copy == 1 and f.fieldtype == "Data" and f.length == 140
	), "id_mesin must be Data 140, unique, read only, no copy"
	assert "id_mesin" in skema.REPLIKA["Retest Tabung"]["tidak"], "id_mesin must not be replicated"
	assert "id_mesin" not in skema.kolom("Retest Tabung"), "id_mesin leaked into kolom()"
	assert frappe.db.exists("Role", PERAN), f"role {PERAN} is missing: run migrate"
	assert not frappe.db.get_value("Role", PERAN, "desk_access"), "the machine role must have no Desk access"
	u = frappe.get_meta("User").get_field("bpt_mesin_bpt")
	assert u and u.fieldtype == "Link" and u.options == "Plant Floor", (
		"User.bpt_mesin_bpt is missing: run migrate"
	)
	assert u.permlevel == 1 and u.read_only == 1, "User.bpt_mesin_bpt must be permlevel 1 and read only"
	for nama in ("", "Administrator", "Guest"):
		assert pengguna_mesin(nama) is False, f"{nama!r} must not count as a machine"
	assert (METODE, VERSI, BATAS_RETEST, BATAS_PANGGIL_MESIN) == (("bpt.mesin.kirim",), 1, 200, 60)
	print("ok")
