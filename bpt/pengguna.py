"""Mode tunggal's User form "Pengguna Baru" (Abel 2026-11-09): the admin picks one BPT role, the company (and the
BPT for an operator) and the password on the first tab; the roles checklist and Role Profiles are hidden
(`public/js/user.js`). The scope comes from `peran.atur` / `atur_mor`, never from hand-made User Permissions.

The fields (`bpt_peran`, `bpt_perusahaan`, `bpt_bpt`, `bpt_sandi`; `bpt_mor` already existed) are permlevel 1, so only a
System Manager writes them; `sebelum` checks that again. Nothing happens outside mode tunggal: the cloud and the copy
manage accounts on their Pengguna screens. Paket Max, PC BPT and Admin Pertamina are never chosen here."""

import frappe

from bpt import peran
from bpt.replikasi import mode

# an SPBE's owner and operator too (Jesse 2026-10-30), scoped by `atur` like a BPT's
PERAN = (
	peran.PERTAMINA, peran.PERTAMINA_MOR, peran.PEMILIK, peran.OPERATOR, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE,
	"System Manager",
)
TERCAKUP = peran.TERCAKUP
OPERATOR = (peran.OPERATOR, peran.OPERATOR_SPBE)  # given one site
DIPILIH = ("bpt_peran", "bpt_perusahaan", "bpt_bpt", "bpt_mor")


def _aktif(doc) -> bool:
	return (
		mode() == "tunggal"
		and doc.name not in ("Administrator", "Guest")
		and not frappe.flags.bpt_peran  # peran.atur's own Paket Max save
		and "System Manager" in frappe.get_roles()
	)


def _boleh_sandi(doc) -> bool:
	"""Whether this save may set the user's password from the Peran BPT section: mode tunggal and a System Manager,
	never Guest, and Administrator only by Administrator."""
	return (
		mode() == "tunggal"
		and doc.name != "Guest"
		and (doc.name != "Administrator" or frappe.session.user == "Administrator")
		and "System Manager" in frappe.get_roles()
	)


def isi(doc, method=None):
	"""doc_events User `onload`: the form shows the user's real role and scope, whatever wrote them."""
	if not _aktif(doc):
		return
	punya = [r.role for r in doc.get("roles", []) if r.role in PERAN]
	# more than one BPT role (made before this form): left blank, so a save changes nothing
	doc.bpt_peran = punya[0] if len(punya) == 1 else None
	izin = frappe.get_all("User Permission", filters={"user": doc.name, "allow": ("in", ("Company", "Plant Floor"))},
		fields=["allow", "for_value"])
	doc.bpt_perusahaan = next((i.for_value for i in izin if i.allow == "Company"), None)
	pfs = [i.for_value for i in izin if i.allow == "Plant Floor"]
	doc.bpt_bpt = pfs[0] if doc.bpt_peran in OPERATOR and len(pfs) == 1 else None


def sebelum(doc, method=None):
	"""doc_events User `before_validate`, before Frappe's validate sets the user type and asks for a role."""
	# never stored: they only feed Frappe's own new_password
	sandi, ulang = doc.get("bpt_sandi"), doc.get("bpt_sandi_ulang")
	doc.bpt_sandi = doc.bpt_sandi_ulang = None
	pilih = doc.get("bpt_peran")
	if sandi or ulang:
		# a typed password is set or refused, never dropped: Administrator's was dropped while the save said
		# "Disimpan" (demo 2026-11-19). Administrator's own password only by Administrator.
		if not _boleh_sandi(doc):
			frappe.throw("Kata sandi akun ini tidak bisa diganti dari form ini.")
		if sandi != ulang:
			frappe.throw("Konfirmasi kata sandi tidak sama.")
		doc.new_password = sandi
	if not _aktif(doc):
		return
	# only a choice made now: a stored value gone stale (scope moved by User Permissions, a script) must not come
	# back on a list toggle or an add_roles save (leak hunt 2026-11-09)
	if not pilih or not any(doc.has_value_changed(f) for f in DIPILIH):
		return
	doc.flags.bpt_pengguna = True
	from bpt.replikasi import akun

	if {r.role for r in doc.get("roles", [])} & {*akun.PERAN_PC, akun.ADMIN}:
		frappe.throw("Akun PC BPT, akun PC SPBE dan Admin Pertamina tidak diatur dari form ini.")
	if pilih not in PERAN:
		frappe.throw("Peran tidak dikenal.")
	if pilih in TERCAKUP and not doc.get("bpt_perusahaan"):
		frappe.throw("Pilih Perusahaan untuk peran ini.")
	if pilih in OPERATOR and not doc.get("bpt_bpt"):
		frappe.throw("Pilih BPT untuk operator.")
	if pilih in OPERATOR and frappe.db.get_value("Plant Floor", doc.bpt_bpt, "company") != doc.bpt_perusahaan:
		frappe.throw(f"BPT {doc.bpt_bpt} bukan milik {doc.bpt_perusahaan}.")  # before any write; atur checks again
	if pilih == peran.PERTAMINA_MOR and not doc.get("bpt_mor"):
		frappe.throw("Pilih MOR untuk peran Pertamina MOR.")
	if pilih != peran.PERTAMINA_MOR:
		doc.bpt_mor = None
	if pilih not in TERCAKUP:
		doc.bpt_perusahaan = None
	if pilih not in OPERATOR:
		doc.bpt_bpt = None
	# Paket Max goes with the scope: atur gives it back to an owner or operator of a Max company
	buang = set(PERAN) | ({peran.MAX} if pilih not in TERCAKUP else set())
	doc.set("roles", [r for r in doc.get("roles", []) if r.role not in buang])
	doc.append("roles", {"role": pilih})


def sesudah(doc, method=None):
	"""doc_events User `on_update`, after peran.ubah (which scopes a MOR user by `bpt_mor`)."""
	pilih = doc.get("bpt_peran")
	if not _aktif(doc) or not pilih or not doc.flags.bpt_pengguna:
		return
	if pilih in peran.PEMILIK_SEMUA:
		peran.atur(doc.name, doc.bpt_perusahaan)
	elif pilih in OPERATOR:
		peran.atur(doc.name, doc.bpt_perusahaan, doc.bpt_bpt)  # refuses a BPT of another company
	elif pilih != peran.PERTAMINA_MOR:
		peran._tulis(doc.name, set())  # Pertamina and System Manager read every BPT: no scope rows left behind


# the User list's Peran, Perusahaan and Paket columns (Abel 2026-12-09): read live from the roles and User Permissions
# each time the list renders, never stored, so they can't go stale; the columns' own fields stay empty
TAMPIL = (*PERAN, "Admin Pertamina", "PC BPT", "Gate SPBE")
BATAS_DAFTAR = 2500  # the list's largest page


@frappe.whitelist(methods=["POST"])
def daftar(users):
	"""{user: {peran, pt, paket}} for the User list (`public/js/user_list.js`); System Manager only."""
	frappe.only_for("System Manager")
	users = frappe.parse_json(users)
	if not isinstance(users, list) or len(users) > BATAS_DAFTAR or not all(isinstance(u, str) for u in users):
		frappe.throw("Daftar pengguna tidak valid.")
	if not users:
		return {}
	# keyed by the names the DB returns: `in` matches case-insensitively, so a differently cased name must not 500
	hasil = {}
	baru = lambda u: hasil.setdefault(u, {"peran": [], "pt": [], "paket": ""})
	for r in frappe.get_all("Has Role", filters={"parenttype": "User", "parent": ("in", users),
			"role": ("in", (*TAMPIL, peran.MAX))}, fields=["parent", "role"], order_by="idx"):
		baru(r.parent)["peran"].append(r.role)
	for u in frappe.get_all("User Permission", filters={"user": ("in", users), "allow": "Company"},
			fields=["user", "for_value"], order_by="creation"):
		baru(u.user)["pt"].append(u.for_value)
	for u in frappe.get_all("User", filters={"name": ("in", users), "bpt_mor": ("is", "set")}, fields=["name", "bpt_mor"]):
		if peran.PERTAMINA_MOR in baru(u.name)["peran"]:
			baru(u.name)["pt"].append(u.bpt_mor)
	for h in hasil.values():
		# one tier per owner (peran.atur): Paket Max or not; Pertamina's own plan isn't a package
		if set(h["peran"]) & set(TERCAKUP):
			h["paket"] = "Max" if peran.MAX in h["peran"] else "Pro"
		h["peran"] = ", ".join(r for r in h["peran"] if r != peran.MAX)
		h["pt"] = ", ".join(dict.fromkeys(h["pt"]))
	return hasil


def _check():
	"""bench --site bpt.localhost execute bpt.pengguna._check: each role through the form's save path; rolled back."""
	from bpt.replikasi import konfig_uji

	pf = frappe.get_all("Plant Floor", filters=peran.BPT, fields=["name", "company"], limit=2)
	assert pf, "needs seed_demo"
	email = "uji-pengguna-baru@contoh.test"
	izin = lambda allow: frappe.get_all("User Permission", filters={"user": email, "allow": allow}, pluck="for_value")
	asli = frappe.session.user
	# nothing may commit: a hook on the password path (`replikasi.akun._hapus_kunci`) committed mid-check, so on the
	# demo the rollback below kept Administrator's test password and four test accounts, a System Manager among them
	# (2026-11-19)
	asli_commit = frappe.db.commit
	frappe.db.commit = lambda *a, **k: None
	try:
		frappe.set_user("Administrator")
		with konfig_uji(bpt_mode="tunggal"):
			u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "Uji", "send_welcome_email": 0,
				"bpt_peran": peran.OPERATOR, "bpt_perusahaan": pf[0].company, "bpt_bpt": pf[0].name,
				"bpt_sandi": "Uji-Sandi-Baru-9137", "bpt_sandi_ulang": "Uji-Sandi-Baru-9137"}).insert()
			assert set(frappe.get_roles(email)) & set(PERAN) == {peran.OPERATOR}, frappe.get_roles(email)
			assert u.user_type == "System User", u.user_type
			assert izin("Company") == [pf[0].company] and izin("Plant Floor") == [pf[0].name]
			assert izin("Workstation"), "operator without its stations"
			from frappe.utils.password import check_password, get_decrypted_password

			assert check_password(email, "Uji-Sandi-Baru-9137"), "password not set"
			assert not get_decrypted_password("User", email, "bpt_sandi", raise_exception=False), "bpt_sandi stored"
			assert not frappe.get_doc("User", email).get("bpt_sandi"), "bpt_sandi stored"

			u = frappe.get_doc("User", email)
			u.run_method("onload")
			assert (u.bpt_peran, u.bpt_perusahaan, u.bpt_bpt) == (peran.OPERATOR, pf[0].company, pf[0].name)

			u.bpt_peran = peran.PEMILIK
			u.save()
			assert set(frappe.get_roles(email)) & set(PERAN) == {peran.PEMILIK}
			assert set(izin("Plant Floor")) == set(peran.bpt_dari(pf[0].company))

			u.reload()
			u.update({"bpt_peran": peran.PERTAMINA_MOR, "bpt_mor": "MOR 3"})
			u.save()
			roles = set(frappe.get_roles(email))
			assert roles & set(PERAN) == {peran.PERTAMINA_MOR} and peran.MAX not in roles, roles
			assert not izin("Company"), "MOR user kept a Company permission"
			mor3 = set(frappe.get_all("Plant Floor", filters={"bpt_mor": "MOR 3", "bpt_kode": ("is", "set")}, pluck="name"))
			assert set(izin("Plant Floor")) == mor3

			u.reload()
			u.bpt_peran = peran.PERTAMINA
			u.save()
			assert set(frappe.get_roles(email)) & set(PERAN) == {peran.PERTAMINA}
			assert not frappe.get_all("User Permission", filters={"user": email, "allow": ("in", peran.DIATUR)})
			assert not frappe.db.get_value("User", email, "bpt_mor")

			# an operator needs its BPT; a BPT of another company is refused by atur
			u.reload()
			u.update({"bpt_peran": peran.OPERATOR, "bpt_perusahaan": pf[0].company, "bpt_bpt": None})
			try:
				u.save()
				raise AssertionError("operator saved without a BPT")
			except frappe.ValidationError:
				pass
			lain = next((p for p in pf if p.company != pf[0].company), None)
			assert lain, "needs a second company's BPT (seed_demo)"
			# a stale stored choice never comes back: scope moved past the form, then a list toggle saves the user
			u.reload()
			u.update({"bpt_peran": peran.OPERATOR, "bpt_perusahaan": pf[0].company, "bpt_bpt": pf[0].name})
			u.save()
			peran.atur(email, lain.company, lain.name)
			frappe.client.set_value("User", email, "enabled", 1)
			assert izin("Company") == [lain.company], izin("Company")
			if lain:
				u.reload()
				u.update({"bpt_peran": peran.OPERATOR, "bpt_perusahaan": pf[0].company, "bpt_bpt": lain.name})
				try:
					u.save()
					raise AssertionError("operator saved with another company's BPT")
				except frappe.ValidationError:
					pass

			# a mistyped confirmation saves nothing; a System Manager is made like any other role (demo 2026-11-09:
			# Frappe's new form had marked every Desk-made account as an owner's, which refused this)
			sm = {"doctype": "User", "email": "uji-pengguna-sm@contoh.test", "first_name": "Uji", "send_welcome_email": 0,
				"bpt_peran": "System Manager", "bpt_sandi": "Uji-Sandi-Baru-9137", "bpt_sandi_ulang": "Uji-Sandi-Lain-9137"}
			try:
				frappe.get_doc(dict(sm)).insert()
				raise AssertionError("saved with a different password confirmation")
			except frappe.ValidationError:
				pass
			assert not frappe.db.exists("User", sm["email"])
			frappe.get_doc(sm | {"bpt_sandi_ulang": sm["bpt_sandi"]}).insert()
			assert "System Manager" in frappe.get_roles(sm["email"])
			from bpt.replikasi import akun

			assert not akun.dibuat_pemilik(sm["email"]), "a Desk-made account carries the owner-created mark"

			# patch tanda_pemilik_salah: an admin-made account loses a stray mark; an owner-made one keeps it, even
			# when its owner is gone (leak hunt 2026-11-09: H1 would come back)
			from bpt.patches import tanda_pemilik_salah

			frappe.db.set_value("User", sm["email"], akun.FIELD_PEMILIK, pf[0].company)
			frappe.db.set_value("User", email, {akun.FIELD_PEMILIK: pf[0].company, "owner": "pemilik-hilang@contoh.test"})
			tanda_pemilik_salah.execute()
			assert not akun.dibuat_pemilik(sm["email"]), "the patch left an admin-made account's mark"
			assert akun.dibuat_pemilik(email) == pf[0].company, "the patch cleared an owner-made account's mark"

			# a machine account is never given a BPT role here
			m = frappe.get_doc({"doctype": "User", "email": "uji-pengguna-pc@contoh.test", "first_name": "Uji",
				"send_welcome_email": 0, "roles": [{"role": "PC BPT"}]}).insert()
			m.bpt_peran = peran.PERTAMINA
			try:
				m.save()
				raise AssertionError("a machine account got a BPT role")
			except frappe.ValidationError:
				pass
			# nor a SPBE PC's account (Gate SPBE, Task 2.2b)
			g = frappe.get_doc({"doctype": "User", "email": "uji-pengguna-spbe@contoh.test", "first_name": "Uji",
				"send_welcome_email": 0, "roles": [{"role": "Gate SPBE"}]}).insert()
			g.bpt_peran = peran.PERTAMINA
			try:
				g.save()
				raise AssertionError("a Gate SPBE account got a BPT role")
			except frappe.ValidationError:
				pass

			# Administrator's own password from the form (demo 2026-11-19: it was dropped while the save said
			# "Disimpan"); another System Manager may not set it
			admin = frappe.get_doc("User", "Administrator")
			admin.bpt_sandi = admin.bpt_sandi_ulang = "Uji-Sandi-Admin-9137"
			admin.save()
			assert check_password("Administrator", "Uji-Sandi-Admin-9137"), "Administrator's password not set"
			frappe.set_user(sm["email"])
			admin = frappe.get_doc("User", "Administrator")
			admin.bpt_sandi = admin.bpt_sandi_ulang = "Uji-Sandi-Lain-9137"
			try:
				sebelum(admin)
				raise AssertionError("another System Manager set Administrator's password")
			except frappe.ValidationError:
				pass
			assert not admin.get("new_password")
			frappe.set_user("Administrator")

		# outside tunggal a typed password is refused, never dropped
		with konfig_uji(bpt_mode="sumber"):
			u = frappe.get_doc("User", email)
			u.bpt_sandi = u.bpt_sandi_ulang = "Uji-Sandi-Lain-9137"
			try:
				sebelum(u)
				raise AssertionError("a password was dropped outside tunggal")
			except frappe.ValidationError:
				pass
		# outside tunggal the fields change nothing
		with konfig_uji(bpt_mode="sumber"):
			u = frappe.get_doc("User", email)
			sebelum_ = set(frappe.get_roles(email))
			u.bpt_peran = "System Manager"
			sebelum(u)
			assert "System Manager" not in {r.role for r in u.roles}, "the form acted outside tunggal"
			assert set(frappe.get_roles(email)) == sebelum_
	finally:
		frappe.db.commit = asli_commit
		frappe.set_user(asli)
		frappe.db.rollback()
	assert not frappe.db.exists("User", email), "pengguna._check left its test account"
	_cek_daftar()
	print("ok")


def _cek_daftar():
	"""The User list's columns: System Manager only; a wrongly cased name doesn't 500 (leak hunt 2026-12-09)."""
	import json

	asli = frappe.session.user
	try:
		frappe.set_user("Administrator")
		d = daftar(json.dumps(["ADMINISTRATOR", "pemilik@sumedang.test", "tidak-ada@contoh.invalid"]))
		assert d.get("pemilik@sumedang.test", {}).get("paket") in ("Max", "Pro"), d
		for u in ("pemilik@sumedang.test", "operator@sumedang.test", "pertamina@contoh.test", "mor3@contoh.test", "Guest"):
			if not frappe.db.exists("User", u):
				continue
			frappe.set_user(u)
			try:
				daftar("[]")
				raise AssertionError(f"pengguna.daftar answered {u}")
			except frappe.PermissionError:
				pass
	finally:
		frappe.set_user(asli)
