"""The User form "Pengguna Baru" (Abel 2026-11-09, mode tunggal; the cloud too since 2026-12-16): the admin picks one
BPT role, the company (and the site for an operator) and the password on the first tab; the roles checklist and Role
Profiles are hidden (`public/js/user.js`). The scope comes from `peran.atur` / `atur_mor`, never from hand-made User
Permissions.

The fields (`bpt_peran`, `bpt_perusahaan`, `bpt_bpt`, `bpt_sandi`; `bpt_mor` already existed) are permlevel 1, so only a
System Manager writes them; `sebelum` checks that again. Paket Max, PC BPT and Admin Pertamina are never chosen here.

On the cloud (mode sumber) the cloud's own rules stay: the owners are made per bengkel on the Bengkel page (one owner per
bengkel, `bengkel.md`), so the owner roles are refused here; a typed password becomes a temporary password
(`akun.beri_sandi_sementara`: 24 hours, changed at the first sign-in, which shows the OTP QR), never a plain one, and
not for Administrator (bench only, `akun.reset_otp`); `akun.cek_user` still refuses a role whose Setelan Akses `login` is
off. The copy (salinan) keeps its Admin Pertamina screen: nothing happens there."""

import frappe

from bpt import peran
from bpt.replikasi import mode

# an SPBE's owner and operator too (Jesse 2026-10-30), scoped by `atur` like a BPT's
PERAN = (
	peran.PERTAMINA, peran.PERTAMINA_MOR, peran.PEMILIK, peran.OPERATOR, peran.PEMILIK_SPBE, peran.OPERATOR_SPBE,
	peran.ADMIN_SPBE, peran.PEMANTAU_SPBE, "System Manager",
)
TERCAKUP = peran.TERCAKUP
OPERATOR = (peran.OPERATOR, peran.OPERATOR_SPBE, peran.ADMIN_SPBE)  # given one site (Admin SPBE: Abel 2026-12-22)
# the site kind each operator role may be given
JENIS_OPERATOR = {peran.OPERATOR: "BPT", peran.OPERATOR_SPBE: "SPBE", peran.ADMIN_SPBE: "SPBE"}
TOLAK_LOKASI = "Lokasi tidak cocok dengan peran: BPT User di BPT, SPBE User dan Admin SPBE di SPBE."
DIPILIH = ("bpt_peran", "bpt_perusahaan", "bpt_bpt", "bpt_mor")
MODE_FORM = ("tunggal", "sumber")
# the cloud's owners come from the Bengkel page (one owner per bengkel, its company and package), never this form
BENGKEL_SAJA = tuple(peran.PEMILIK_SEMUA)
TOLAK_PEMILIK = "Pemilik dibuat dari halaman Lokasi (menu Developer)."
# an owner may have reset an existing account's 2FA and password (leak hunt N3), so no existing account becomes the
# gate's admin, which issues gate passes (leak hunt 2026-12-22): a fresh account instead
TOLAK_ADMIN_OPERATOR = "Akun yang sudah ada tidak bisa dijadikan Admin SPBE. Buat akun baru."
TOLAK_PEMANTAU = "Akun yang sudah ada tidak bisa dijadikan Pemantau SPBE. Buat akun baru."  # the same reason
# who may get a typed (temporary) password on the cloud: an existing account only with these roles, a new one also
# as System Manager (never an owner: `BENGKEL_SAJA`)
SANDI_CLOUD = frozenset(
	{peran.PERTAMINA, peran.PERTAMINA_MOR, peran.OPERATOR, peran.OPERATOR_SPBE, peran.ADMIN_SPBE, peran.PEMANTAU_SPBE, peran.MAX}
)
SANDI_BARU = SANDI_CLOUD | {"System Manager"}
# Indonesia's three zones only (Abel 2026-12-22): a demo account got Asia/Kolkata and its DO times were 1.5 h off;
# `public/js/user.js` offers the same three, `setup._ensure_brand` makes the first the new-form default
ZONA = ("Asia/Jakarta", "Asia/Makassar", "Asia/Jayapura")
TOLAK_ZONA = "Zona waktu hanya WIB, WITA atau WIT."


def _aktif(doc) -> bool:
	return (
		mode() in MODE_FORM
		and doc.name not in ("Administrator", "Guest")
		and not frappe.flags.bpt_peran  # peran.atur's own Paket Max save
		and "System Manager" in frappe.get_roles()
	)


def _boleh_sandi(doc) -> bool:
	"""Whether this save may set the user's password from the Peran BPT section: mode tunggal or sumber and a System
	Manager, never Guest; Administrator's only by Administrator in tunggal, never on the cloud (`akun.reset_otp`)."""
	return (
		mode() in MODE_FORM
		and doc.name != "Guest"
		and (doc.name != "Administrator" or (mode() == "tunggal" and frappe.session.user == "Administrator"))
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
	if doc.bpt_peran == peran.PEMANTAU_SPBE and set(_dipantau(doc)) != set(pfs):
		doc.set("bpt_pantau", [{"lokasi": pf} for pf in pfs])


def _dipantau(doc) -> list[str]:
	return list(dict.fromkeys(r.lokasi for r in doc.get("bpt_pantau") or [] if r.lokasi)) if doc else []


def sebelum(doc, method=None):
	"""doc_events User `before_validate`, before Frappe's validate sets the user type and asks for a role."""
	cek_zona(doc)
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
		if mode() == "sumber":
			_cek_sandi_cloud(doc, sandi)
		else:
			doc.new_password = sandi
	if not _aktif(doc):
		return
	# only a choice made now: a stored value gone stale (scope moved by User Permissions, a script) must not come
	# back on a list toggle or an add_roles save (leak hunt 2026-11-09)
	# a table always counts as changed for has_value_changed
	pantau = pilih == peran.PEMANTAU_SPBE and set(_dipantau(doc)) != set(_dipantau(doc.get_doc_before_save()))
	if not pilih or not (pantau or any(doc.has_value_changed(f) for f in DIPILIH)):
		return
	from bpt.replikasi import akun

	# the stored roles too: a save that leaves a role row out must not strip it and act on the account (leak hunt
	# 2026-12-16)
	if _peran(doc) & {*akun.PERAN_PC, akun.ADMIN}:
		frappe.throw("Akun PC BPT, akun PC SPBE dan Admin Pertamina tidak diatur dari form ini.")
	if pilih not in PERAN:
		frappe.throw("Peran tidak dikenal.")
	if mode() == "sumber" and pilih in BENGKEL_SAJA:
		# an owner the Bengkel page made opens with its role filled in (`isi`): saving its name or enabled flag must
		# not fail, and the form never re-scopes it; only giving the role here is refused
		if pilih in _tersimpan(doc):
			return
		frappe.throw(TOLAK_PEMILIK)
	doc.flags.bpt_pengguna = True
	if pilih in TERCAKUP and not doc.get("bpt_perusahaan"):
		frappe.throw("Pilih Perusahaan untuk peran ini.")
	if pilih in OPERATOR and not doc.get("bpt_bpt"):
		frappe.throw("Pilih BPT untuk operator.")
	if pilih in OPERATOR and frappe.db.get_value("Plant Floor", doc.bpt_bpt, "company") != doc.bpt_perusahaan:
		frappe.throw(f"BPT {doc.bpt_bpt} bukan milik {doc.bpt_perusahaan}.")  # before any write; atur checks again
	# one PT may hold a BPT and an SPBE: an operator's role must match its site's kind (a blank bpt_jenis is a BPT)
	if pilih in OPERATOR and (frappe.db.get_value("Plant Floor", doc.bpt_bpt, "bpt_jenis") or "BPT") != JENIS_OPERATOR[pilih]:
		frappe.throw(TOLAK_LOKASI)
	# any existing account, not only a current operator: a role changed in between would launder one (leak hunt
	# 2026-12-22); an Admin SPBE kept, or moved to another SPBE, stays allowed
	tersimpan = _tersimpan(doc)
	lama = not doc.is_new()  # an account without any role too: someone may hold its password (leak hunt 2026-12-31)
	if pilih == peran.ADMIN_SPBE and lama and peran.ADMIN_SPBE not in tersimpan:
		frappe.throw(TOLAK_ADMIN_OPERATOR)
	if pilih == peran.PEMANTAU_SPBE:
		if lama and pilih not in tersimpan:
			frappe.throw(TOLAK_PEMANTAU)
		if not _dipantau(doc):
			frappe.throw("Pilih SPBE yang dipantau.")
	else:
		doc.set("bpt_pantau", [])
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


def cek_zona(doc):
	"""Every mode, every save path: an empty zone becomes WIB (before Frappe's `set_time_zone` copies System Settings'),
	a new or changed zone must be one of `ZONA`; an old account keeping another stored zone still saves."""
	if not doc.get("time_zone"):
		doc.time_zone = ZONA[0]
	lama = doc.get_doc_before_save()
	if doc.time_zone not in ZONA and (not lama or lama.get("time_zone") != doc.time_zone):
		frappe.throw(TOLAK_ZONA)


def _tersimpan(doc) -> set[str]:
	"""The account's own Has Role rows in the database (none for a new one), never the roles the client sent."""
	from bpt.replikasi import akun

	nama = doc.name or doc.email
	return akun.peran_user(nama) if nama and frappe.db.exists("User", nama) else set()


def _peran(doc) -> set[str]:
	return _tersimpan(doc) | {r.role for r in doc.get("roles", [])}


def _cek_sandi_cloud(doc, sandi):
	"""The cloud: a typed password is only ever a temporary one, set after the save (`sesudah`). A temporary password
	opens the OTP QR at the next sign-in (`akun._boleh_daftar`), so whoever types it enrols the phone: it is refused for
	an existing account other than a plain Pertamina, MOR or operator one (`SANDI_CLOUD`, judged on the stored roles
	too: never a System Manager, an owner, Admin Pertamina, a PC or the replication user), an owner-made account (the
	owner's own screen) and the caller itself (`ganti_sandi`). Leak hunt 2026-12-16: with Frappe's web OTP reset a
	System Manager took over a peer this way (`blokir.TUNGGAL_METODE` refuses that reset too). Its strength is judged
	here, before the save writes anything (`akun.sandi_lemah`); never stored or logged."""
	from bpt.replikasi import akun

	nama = doc.name or doc.email
	ada = bool(nama) and bool(frappe.db.exists("User", nama))
	pilih = doc.get("bpt_peran")
	roles = _peran(doc) | ({pilih} if pilih and pilih not in BENGKEL_SAJA else set())  # an owner: TOLAK_PEMILIK below
	if (
		nama == frappe.session.user
		or roles - (SANDI_CLOUD if ada else SANDI_BARU)
		or (ada and akun.dibuat_pemilik(nama))
	):
		frappe.throw("Kata sandi akun ini tidak bisa diganti dari form ini.")
	lemah = akun.sandi_lemah(doc.name or doc.email, sandi)
	if lemah:
		frappe.throw(lemah)
	doc.flags.bpt_sandi_sementara = sandi


def sesudah(doc, method=None):
	"""doc_events User `on_update`, after peran.ubah (which scopes a MOR user by `bpt_mor`)."""
	sandi = doc.flags.pop("bpt_sandi_sementara", None)
	if sandi and mode() == "sumber":
		from bpt.replikasi import akun

		akun.beri_sandi_sementara(doc.name, sandi)  # sets the password, the marker and the QR binding
		nama = doc.name
		# only once the save is committed: a later refusal rolls the password back
		frappe.db.after_commit.add(lambda: akun.audit("pengguna:sandi_sementara", nama))
	pilih = doc.get("bpt_peran")
	if not _aktif(doc) or not pilih or not doc.flags.bpt_pengguna:
		return
	if pilih in peran.PEMILIK_SEMUA:
		peran.atur(doc.name, doc.bpt_perusahaan)
	elif pilih in OPERATOR:
		peran.atur(doc.name, doc.bpt_perusahaan, doc.bpt_bpt)  # refuses a BPT of another company
	elif pilih == peran.PEMANTAU_SPBE:
		peran.atur_pantau(doc.name, _dipantau(doc))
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
	pantau = [u for u, h in hasil.items() if peran.PEMANTAU_SPBE in h["peran"]]
	for u in frappe.get_all("User Permission", filters={"user": ("in", pantau), "allow": "Plant Floor"},
			fields=["user", "for_value"], order_by="creation") if pantau else []:
		baru(u.user)["pt"].append(u.for_value)
	for h in hasil.values():
		# one tier per owner (peran.atur): Paket Max or not; Pertamina's own plan isn't a package
		if set(h["peran"]) & set(peran.PERAN_PAKET):  # an Admin SPBE has no package
			h["paket"] = "Max" if peran.MAX in h["peran"] else "Pro"
		h["peran"] = ", ".join(r for r in h["peran"] if r != peran.MAX)
		h["pt"] = ", ".join(dict.fromkeys(h["pt"]))
	return hasil


def _uji_pemantau(ada, situs: str, bpt: str) -> None:
	"""Pemantau SPBE (Abel 2026-12-30): a new account only, at least one SPBE, never a BPT; the scope is exactly the picked
	sites, shown again by the form, changed by it, and left alone by any other save."""
	lain = frappe.get_doc({"doctype": "Plant Floor", "floor_name": "SPBE Uji Pantau", "company": frappe.db.get_value("Plant Floor", situs, "company"),
		"bpt_kode": "UJPTU", "bpt_jenis": "SPBE", "bpt_mor": "MOR 3"}).insert(ignore_permissions=True).name
	email, ada_pt = "uji-pemantau@contoh.test", frappe.db.get_value("Plant Floor", situs, "company")
	izin = lambda: {(i.allow, i.for_value) for i in frappe.get_all("User Permission", {"user": email, "allow": ("!=", "Workstation")}, ["allow", "for_value"])}  # noqa: E731
	baru = lambda *s: frappe.get_doc({"doctype": "User", "email": email, "first_name": "Uji", "send_welcome_email": 0,  # noqa: E731
		"bpt_peran": peran.PEMANTAU_SPBE, "bpt_pantau": [{"lokasi": x} for x in s]})

	def tolak(simpan, pesan):
		try:
			simpan()
		except frappe.ValidationError as e:
			assert pesan in str(e), e
			frappe.clear_messages()
			return
		raise AssertionError(f"not refused: {pesan}")

	ada.reload()
	ada.update({"bpt_peran": peran.PEMANTAU_SPBE, "bpt_pantau": [{"lokasi": situs}]})
	tolak(ada.save, TOLAK_PEMANTAU)
	kosong = frappe.get_doc({"doctype": "User", "email": "uji-tanpa-peran@contoh.test", "first_name": "Uji", "send_welcome_email": 0}).insert(ignore_permissions=True)
	kosong.reload()
	for pilih, isi_ in ((peran.PEMANTAU_SPBE, {"bpt_pantau": [{"lokasi": situs}]}), (peran.ADMIN_SPBE, {"bpt_bpt": situs, "bpt_perusahaan": ada_pt})):
		kosong.reload()
		kosong.update({"bpt_peran": pilih, **isi_})
		tolak(kosong.save, TOLAK_PEMANTAU if pilih == peran.PEMANTAU_SPBE else TOLAK_ADMIN_OPERATOR)
	tolak(baru().insert, "Pilih SPBE yang dipantau.")
	frappe.db.savepoint("uji_pantau")
	tolak(baru(situs, bpt).insert, "Pilih SPBE yang terdaftar saja.")
	frappe.db.rollback(save_point="uji_pantau")
	u = baru(situs, lain).insert()
	assert izin() == {("Plant Floor", situs), ("Plant Floor", lain)} and set(frappe.get_roles(email)) & set(PERAN) == {peran.PEMANTAU_SPBE}
	assert set(daftar([email])[email]["pt"].split(", ")) == {situs, lain}, daftar([email])
	u.reload()
	u.set("bpt_pantau", [{"lokasi": lain}])
	u.save()
	assert izin() == {("Plant Floor", lain)}, izin()
	u.reload()
	u.set("bpt_pantau", [])
	tolak(u.save, "Pilih SPBE yang dipantau.")
	# a site given by hand shows in the form, and a save from elsewhere doesn't bring the stored list back
	peran.atur_pantau(email, [situs])
	u = frappe.get_doc("User", email)
	u.first_name = "Uji Dua"
	u.save()
	assert izin() == {("Plant Floor", situs)}, izin()
	ws = lambda: set(frappe.get_all("User Permission", {"user": email, "allow": "Workstation"}, pluck="for_value"))  # noqa: E731
	assert ws() == set(frappe.get_all("Workstation", {"plant_floor": situs}, pluck="name")), "its SPBE's stations, no other"
	u = frappe.get_doc("User", email)
	u.run_method("onload")
	assert _dipantau(u) == [situs], _dipantau(u)
	# another role: the scope goes with it
	u.bpt_peran = peran.PERTAMINA
	u.save()
	assert not izin() and not ws() and not frappe.db.exists("SPBE Dipantau", {"parent": email}), izin()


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
		# the role's shown name (setup.TERJEMAHAN, Abel 2026-12-27): that one role only, its record name unchanged
		tampil = [frappe._(r, lang="id") for r in (peran.PERTAMINA, peran.PERTAMINA_MOR, "Admin Pertamina")]
		assert tampil == ["Pertamina Pusat", "Pertamina MOR", "Admin Pertamina"], f"run bench migrate first: {tampil}"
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

				# the role matches the site's kind: BPT User only on a BPT, SPBE User only on an SPBE (one PT may hold both)
				spbe = frappe.get_all("Plant Floor", filters=peran.LOKASI | {"bpt_jenis": "SPBE"}, fields=["name", "company"], limit=1)
				assert spbe, "needs the sample SPBE (seed_demo)"
				for rol, perusahaan, lokasi in ((peran.OPERATOR, spbe[0].company, spbe[0].name),
						(peran.OPERATOR_SPBE, pf[0].company, pf[0].name)):
					u.reload()
					u.update({"bpt_peran": rol, "bpt_perusahaan": perusahaan, "bpt_bpt": lokasi})
					try:
						u.save()
						raise AssertionError(f"{rol} saved on {lokasi}, a site of the other kind")
					except frappe.ValidationError as e:
						assert TOLAK_LOKASI in str(e), f"{rol} on {lokasi}: refused for another reason: {e}"
				u.reload()
				u.update({"bpt_peran": peran.OPERATOR_SPBE, "bpt_perusahaan": spbe[0].company, "bpt_bpt": spbe[0].name})
				u.save()
				assert izin("Plant Floor") == [spbe[0].name], "an SPBE User on its SPBE is not scoped to it"
				# Admin SPBE (Abel 2026-12-22): an SPBE site only, scoped like SPBE User, never Paket Max
				u.reload()
				u.update({"bpt_peran": peran.ADMIN_SPBE, "bpt_perusahaan": pf[0].company, "bpt_bpt": pf[0].name})
				try:
					u.save()
					raise AssertionError("Admin SPBE saved on a BPT")
				except frappe.ValidationError as e:
					assert TOLAK_LOKASI in str(e), f"Admin SPBE on a BPT: refused for another reason: {e}"
				# on its SPBE too: an existing operator never becomes the gate's admin (leak hunt 2026-12-22)
				u.reload()
				u.update({"bpt_peran": peran.ADMIN_SPBE, "bpt_perusahaan": spbe[0].company, "bpt_bpt": spbe[0].name})
				try:
					u.save()
					raise AssertionError("an SPBE User made an Admin SPBE")
				except frappe.ValidationError as e:
					assert TOLAK_ADMIN_OPERATOR in str(e), e
				_uji_pemantau(u, spbe[0].name, pf[0].name)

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
			_cek_zona()

		_cek_cloud(pf)
		# the copy: a typed password is refused, never dropped, and the fields change nothing
		with konfig_uji(bpt_mode="salinan"):
			u = frappe.get_doc("User", email)
			u.bpt_sandi = u.bpt_sandi_ulang = "Uji-Sandi-Lain-9137"
			try:
				sebelum(u)
				raise AssertionError("a password was dropped on the copy")
			except frappe.ValidationError:
				pass
			u = frappe.get_doc("User", email)
			sebelum_ = set(frappe.get_roles(email))
			u.bpt_peran = "System Manager"
			sebelum(u)
			assert "System Manager" not in {r.role for r in u.roles}, "the form acted on the copy"
			assert set(frappe.get_roles(email)) == sebelum_
	finally:
		frappe.db.commit = asli_commit
		frappe.set_user(asli)
		frappe.db.rollback()
	assert not frappe.db.exists("User", email), "pengguna._check left its test account"
	_cek_daftar()
	print("ok")


def _cek_zona():
	"""Zona Waktu: WIB, WITA or WIT only; a new user gets WIB; an old account keeping another stored zone still saves.
	Runs inside `_check`'s no-commit, rolled-back block."""
	assert frappe.db.get_default("time_zone") in ZONA, "the new-form time zone default is not WIB/WITA/WIT: run migrate"
	def baru(email, **f):
		return frappe.get_doc({"doctype": "User", "email": email, "first_name": "Uji", "send_welcome_email": 0} | f)

	u = baru("uji-pengguna-zona@contoh.test").insert()
	assert u.time_zone == "Asia/Jakarta", f"a new user got {u.time_zone}, not Asia/Jakarta"
	for langkah, simpan in (
		("a new user", lambda: baru("uji-pengguna-zona-lain@contoh.test", time_zone="Asia/Kolkata").insert()),
		("a change", lambda: frappe.get_doc("User", u.name).update({"time_zone": "Asia/Kolkata"}).save()),
	):
		try:
			simpan()
			raise AssertionError(f"Asia/Kolkata saved on {langkah}")
		except frappe.ValidationError as e:
			assert TOLAK_ZONA in str(e), f"{langkah} refused for another reason: {e}"
	assert not frappe.db.exists("User", "uji-pengguna-zona-lain@contoh.test")
	u = frappe.get_doc("User", u.name)
	u.time_zone = "Asia/Makassar"
	u.save()
	# an account made before this rule keeps its zone as long as a save leaves it alone
	frappe.db.set_value("User", u.name, "time_zone", "Asia/Kolkata")
	u = frappe.get_doc("User", u.name)
	u.first_name = "Uji Lama"
	u.save()
	assert frappe.db.get_value("User", u.name, "time_zone") == "Asia/Kolkata", "an old account's zone changed"


def _cek_cloud(pf):
	"""The cloud (Abel 2026-12-16): the form makes Pertamina and operator accounts with a temporary password; owners,
	Administrator's password, a weak password and a PC or Admin Pertamina account's password are refused. Runs inside
	`_check`'s no-commit, rolled-back block."""
	from frappe.utils.password import check_password

	from bpt.replikasi import akun, konfig_uji

	sandi = "Uji-Sandi-Cloud-7351"
	with konfig_uji(bpt_mode="sumber"):
		frappe.set_user("Administrator")
		baru = lambda email, **f: frappe.get_doc({"doctype": "User", "email": email, "first_name": "Uji",
			"send_welcome_email": 0, "bpt_sandi": sandi, "bpt_sandi_ulang": sandi} | f)
		from bpt import akses

		# a Pertamina account follows its Setelan Akses `login` switch (akun.cek_user): made with it on, refused off
		if akses.peran_boleh(peran.PERTAMINA, "login"):
			p = baru("uji-pengguna-cloud@contoh.test", bpt_peran=peran.PERTAMINA).insert()
			assert set(frappe.get_roles(p.name)) & set(PERAN) == {peran.PERTAMINA}, frappe.get_roles(p.name)
			assert check_password(p.name, sandi), "temporary password not set"
			assert frappe.db.get_value("User", p.name, akun.FIELD_SANDI), "no temporary-password marker"
			assert not frappe.db.get_value("User", p.name, "bpt_sandi"), "bpt_sandi stored"
		else:
			try:
				baru("uji-pengguna-cloud@contoh.test", bpt_peran=peran.PERTAMINA).insert()
				raise AssertionError("a Pertamina account made with its login switch off")
			except frappe.ValidationError:
				pass
			assert not frappe.db.exists("User", "uji-pengguna-cloud@contoh.test")

		o = baru("uji-pengguna-cloud-op@contoh.test", bpt_peran=peran.OPERATOR, bpt_perusahaan=pf[0].company,
			bpt_bpt=pf[0].name).insert()
		assert frappe.db.get_value("User", o.name, akun.FIELD_SANDI), "operator without the marker"
		assert set(frappe.get_all("User Permission", filters={"user": o.name, "allow": "Plant Floor"},
			pluck="for_value")) == {pf[0].name}
		# an Admin SPBE (Abel 2026-12-22) gets a temporary password like SPBE User, on an SPBE site
		spbe = frappe.get_all("Plant Floor", filters=peran.LOKASI | {"bpt_jenis": "SPBE"}, fields=["name", "company"], limit=1)
		assert spbe, "needs the sample SPBE (seed_demo)"
		ad = baru("uji-pengguna-cloud-adm@contoh.test", bpt_peran=peran.ADMIN_SPBE, bpt_perusahaan=spbe[0].company,
			bpt_bpt=spbe[0].name).insert()
		assert frappe.db.get_value("User", ad.name, akun.FIELD_SANDI), "Admin SPBE without the marker"
		assert peran.MAX not in frappe.get_roles(ad.name), "Admin SPBE got Paket Max on the cloud"
		assert frappe.get_all("User Permission", filters={"user": ad.name, "allow": "Plant Floor"}, pluck="for_value") == [
			spbe[0].name
		], "an Admin SPBE on its SPBE is not scoped to it"
		# an existing operator (an owner could reset its 2FA) never becomes the gate's admin (leak hunt 2026-12-22)
		o.reload()
		o.update({"bpt_peran": peran.ADMIN_SPBE, "bpt_perusahaan": spbe[0].company, "bpt_bpt": spbe[0].name})
		try:
			o.save()
			raise AssertionError("an operator made an Admin SPBE")
		except frappe.ValidationError as e:
			assert TOLAK_ADMIN_OPERATOR in str(e), e
		assert peran.ADMIN_SPBE not in frappe.get_roles(o.name)

		# owners come from the Bengkel page only: nothing is written
		for r in (peran.PEMILIK, peran.PEMILIK_SPBE):
			try:
				baru("uji-pengguna-cloud-pm@contoh.test", bpt_peran=r, bpt_perusahaan=pf[0].company).insert()
				raise AssertionError(f"{r} made from the cloud's User form")
			except frappe.ValidationError:
				pass
			assert not frappe.db.exists("User", "uji-pengguna-cloud-pm@contoh.test")

		# a weak password is refused before anything is written
		try:
			baru("uji-pengguna-cloud-lemah@contoh.test", bpt_peran=peran.PERTAMINA, bpt_sandi="12345678",
				bpt_sandi_ulang="12345678").insert()
			raise AssertionError("a weak password was accepted")
		except frappe.ValidationError:
			pass
		assert not frappe.db.exists("User", "uji-pengguna-cloud-lemah@contoh.test")

		# Administrator's password is bench only on the cloud, even typed by Administrator itself
		admin = frappe.get_doc("User", "Administrator")
		admin.bpt_sandi = admin.bpt_sandi_ulang = sandi
		try:
			sebelum(admin)
			raise AssertionError("Administrator's password set from the cloud's form")
		except frappe.ValidationError:
			pass
		assert not admin.get("new_password") and not admin.flags.get("bpt_sandi_sementara")

		# a PC or Admin Pertamina account's password belongs to its own screen
		for role in ("PC BPT", akun.ADMIN):
			a = frappe.get_doc({"doctype": "User", "email": f"uji-pengguna-cloud-{role[:2].lower()}@contoh.test",
				"first_name": "Uji", "send_welcome_email": 0, "roles": [{"role": role}]})
			a.bpt_sandi = a.bpt_sandi_ulang = sandi
			try:
				sebelum(a)
				raise AssertionError(f"a {role} account's password set from the form")
			except frappe.ValidationError:
				pass

	# existing accounts (leak hunt 2026-12-16): made in tunggal, judged on the cloud by their STORED roles
	with konfig_uji(bpt_mode="tunggal"):
		akun_ = {}
		for kunci, roles in (("sm", ["System Manager"]), ("adm", [akun.ADMIN, peran.PERTAMINA]), ("pm", [])):
			akun_[kunci] = frappe.get_doc({"doctype": "User", "email": f"uji-pengguna-ada-{kunci}@contoh.test",
				"first_name": "Uji", "send_welcome_email": 0, "roles": [{"role": r} for r in roles]}).insert().name
		frappe.get_doc("User", akun_["pm"]).add_roles(peran.PEMILIK)
		peran.atur(akun_["pm"], pf[0].company)  # an owner as the Bengkel page makes it
	with konfig_uji(bpt_mode="sumber"):
		# a peer System Manager, or Admin Pertamina with its role row left out of the save: refused, nothing set
		for kunci in ("sm", "adm"):
			u = frappe.get_doc("User", akun_[kunci])
			u.set("roles", [r for r in u.roles if r.role != akun.ADMIN])
			u.bpt_sandi = u.bpt_sandi_ulang = sandi
			try:
				u.save()
				raise AssertionError(f"a temporary password set on an existing {kunci} account")
			except frappe.ValidationError:
				pass
			assert not frappe.db.get_value("User", akun_[kunci], akun.FIELD_SANDI), kunci
			assert akun.ADMIN in akun.peran_user(akun_["adm"]), "Admin Pertamina stripped by a save"
		# an existing operator gets a new temporary password
		frappe.db.set_value("User", "uji-pengguna-cloud-op@contoh.test", akun.FIELD_SANDI, None)
		o = frappe.get_doc("User", "uji-pengguna-cloud-op@contoh.test")
		o.bpt_sandi = o.bpt_sandi_ulang = "Uji-Sandi-Cloud-8462"
		o.save()
		assert check_password(o.name, "Uji-Sandi-Cloud-8462") and frappe.db.get_value("User", o.name, akun.FIELD_SANDI)
		# an existing owner opens with its role filled in and saves a name change: no refusal, no re-scope
		u = frappe.get_doc("User", akun_["pm"])
		u.run_method("onload")
		assert u.bpt_peran == peran.PEMILIK, u.bpt_peran
		u.first_name = "Uji Ganti"
		u.save()
		assert peran.PEMILIK in akun.peran_user(u.name)
		try:  # but no password for it (the Bengkel page resets an owner)
			u.reload()
			u.bpt_sandi = u.bpt_sandi_ulang = sandi
			u.save()
			raise AssertionError("a temporary password set on an owner from the form")
		except frappe.ValidationError:
			pass
		# never the caller's own (ganti_sandi)
		frappe.set_user(akun_["sm"])
		u = frappe.get_doc("User", akun_["sm"])
		u.bpt_sandi = u.bpt_sandi_ulang = sandi
		try:
			sebelum(u)
			raise AssertionError("own password set from the cloud's form")
		except frappe.ValidationError:
			pass
		frappe.set_user("Administrator")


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
