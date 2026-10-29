"""The owner's account screen on the cloud (design: docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md
§7.2 B, Abel 2026-10-29): a Pemilik BPT manages the operators of its own company (BPT User, plus the Paket Max that
`peran.atur` gives by the company's package) without waiting for our team. Page `pengguna-bengkel` (Task 3) draws it.

Why a module of its own: the target rule differs from Admin Pertamina's (`akun._kelola`, a role rule on the copy).
Here a target is judged by role AND scope: every Has Role row among `PERAN_OPERATOR` with BPT User among them,
exactly one Company permission (the owner's company) and Plant Floor permissions only to that company's BPTs
(`kelola`). Anything else (another company's operator, an owner, the owner itself, Administrator, a System Manager,
a machine, the replication user, a role written with SQL, an operator scoped to two companies or to another
company's BPT, a user with no role) is the same "Tidak diizinkan." through `akun._tidak`, with the reason only in
`logs/bpt.akun.log`. The caller is judged the same way (`_jaga`): mode exactly sumber (a typo closes the screen), the
owner's own Has Role rows hold Pemilik BPT, and it has exactly one Company permission; Administrator is not an owner
(it has the bench).

The machinery is `akun.py`'s, reused, not copied: the audit log and the throttled refusal, the input checks, the
temporary password and its gate (`akun.beri_sandi_sementara`, marker, 24 h expiry, `ganti_sandi`), the OTP reset
(`akun.lupakan_otp`), `_tertutup` around every method that holds a password, and the scope (`peran.atur`, the same
call the seed makes). On the cloud /login shows the enrolment QR only to an account with a fresh temporary password
(`akun._boleh_daftar`), so `reset_2fa` also issues one and returns it, and the page asks `sandi_sementara` right after
creating an active operator (the pattern of `pengguna.bundle.js`).
"""

import frappe

from bpt import mesin, peran, replikasi
from bpt.replikasi import akun, mode

PERAN_OPERATOR = {peran.OPERATOR, peran.MAX}
HALAMAN = "pengguna-bengkel"


def _jaga(aksi: str, target="") -> tuple[str, str]:
	"""First line of every method: the cloud, a signed-in owner (its own Has Role rows), one company. Returns
	(owner, company)."""
	pengguna = frappe.session.user
	if mode() != "sumber":
		akun._tidak(aksi, target, "mode")
	if pengguna in akun.BEBAS:
		akun._tidak(aksi, target, "tamu" if pengguna != "Administrator" else "bukan-pemilik")
	if peran.PEMILIK not in akun.peran_user(pengguna):
		akun._tidak(aksi, target, "bukan-pemilik")
	company = frappe.get_all(
		"User Permission", filters={"user": pengguna, "allow": "Company"}, pluck="for_value", distinct=True
	)
	if len(company) != 1:
		akun._tidak(aksi, target, "tanpa-perusahaan")
	return pengguna, company[0]


def _izin(user: str, allow: str) -> list[str]:
	return sorted(
		set(frappe.get_all("User Permission", filters={"user": user, "allow": allow}, pluck="for_value"))
	)


def kelola(user: str, company: str) -> bool:
	"""Whether the owner of `company` may manage this account: an operator of that company and nothing more. Judged
	from the database's own Has Role and User Permission rows (a role or a permission written with SQL counts)."""
	if not user or user in akun.BEBAS:
		return False
	roles = akun.peran_user(user)
	if peran.OPERATOR not in roles or not roles <= PERAN_OPERATOR:
		return False
	if _izin(user, "Company") != [company]:
		return False
	pfs = _izin(user, "Plant Floor")
	return bool(pfs) and set(pfs) <= set(peran.bpt_dari(company))


def _target(email, aksi: str, company: str) -> str:
	"""The stored name of an operator the owner manages; missing or anyone else is the same refusal."""
	email = akun._email(email, aksi)
	nama = frappe.db.get_value("User", email, "name")
	if not nama or not kelola(nama, company):
		akun._tidak(aksi, email, "target")
	return nama


def _bpt(user: str) -> str:
	return ", ".join(_izin(user, "Plant Floor"))


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""The owner's BPTs (for the form's choice) and the operators it manages, as the screen draws them."""
	from frappe.twofactor import get_default

	_, company = _jaga("pemilik:daftar")
	bpt = [
		{"nama": pf.name, "kode": pf.bpt_kode or ""}
		for pf in frappe.get_all(
			"Plant Floor",
			filters={"name": ("in", peran.bpt_dari(company) or [""])},
			fields=["name", "bpt_kode"],
			order_by="name asc",
		)
	]
	kandidat = frappe.get_all(
		"User Permission", filters={"allow": "Company", "for_value": company}, pluck="user", distinct=True
	)
	boleh = [u for u in kandidat if kelola(u, company)]
	pengguna = []
	for u in frappe.get_all(
		"User",
		filters={"name": ("in", boleh or [""])},
		fields=["name", "full_name", "enabled", "last_login"],
		order_by="full_name asc, name asc",
		limit_page_length=akun.DAFTAR_MAKS,
	):
		pengguna.append(
			{
				"email": u.name,
				"nama": u.full_name or "",
				"bpt": _bpt(u.name),
				"aktif": int(bool(u.enabled)),
				"otp": bool(get_default(f"{u.name}_otplogin")),
				"login_terakhir": str(u.last_login) if u.last_login else None,
			}
		)
	return {"bpt": bpt, "pengguna": pengguna}


@frappe.whitelist(methods=["POST"])
def simpan_user(email: str, nama: str, plant_floor: str, aktif: int = 1) -> dict:
	"""Create or change one operator of the owner's company: name, BPT, active. A new account gets exactly BPT User,
	System User, no welcome mail (its reset key would skip the OTP) and no password (`sandi_sementara` gives the
	first). An existing one keeps its roles; `peran.atur` then writes the scope and gives or takes Paket Max by the
	package. Every check comes before the first write."""
	aksi = "pemilik:simpan_user"
	_, company = _jaga(aksi, email if isinstance(email, str) else "")
	email, nama, aktif = akun._email(email, aksi), akun._nama(nama), akun._aktif(aktif)
	if not isinstance(plant_floor, str) or plant_floor not in peran.bpt_dari(company):
		akun._tidak(aksi, email, "bpt")
	ada = frappe.db.get_value("User", email, "name")
	sebelum = None
	if ada:
		if not kelola(ada, company):
			akun._tidak(aksi, email, "target")
		akun._kunci_user(ada)
		lama = frappe.db.get_value("User", ada, ["first_name", "enabled"], as_dict=True)
		sebelum = {"nama": lama.first_name, "bpt": _bpt(ada), "aktif": int(bool(lama.enabled))}
		doc = frappe.get_doc("User", ada)
		# a Role Profile would replace the roles at validate, a custom User Type too: neither may change them here
		doc.set("role_profiles", [])
		doc.role_profile_name = None
		# save() writes every column: put back the password state the database holds under the lock (a
		# sandi_sementara that ran after the document was read must not be undone)
		doc.update(frappe.db.get_value("User", ada, akun.STATUS_SANDI, for_update=True, as_dict=True))
	else:
		doc = frappe.new_doc("User")
		doc.email = email
		doc.set("roles", [{"role": peran.OPERATOR}])
	doc.first_name = nama
	doc.middle_name = doc.last_name = None
	doc.enabled = aktif
	doc.user_type = "System User"
	doc.send_welcome_email = 0
	doc.flags.ignore_permissions = (
		True  # the one place: the caller, the target and the input were checked above
	)
	doc.save() if ada else doc.insert()
	peran.atur(doc.name, company, plant_floor)
	roles = akun.peran_user(doc.name)
	if (
		peran.OPERATOR not in roles or not roles <= PERAN_OPERATOR
	):  # nothing above may add a role; fail loudly
		frappe.throw(akun.TIDAK, frappe.PermissionError)
	if not aktif:
		akun._akhiri_sesi([doc.name])
	baru = {"nama": nama, "bpt": plant_floor, "aktif": aktif}
	ubah = sorted(k for k in baru if sebelum and sebelum[k] != baru[k])
	akun.audit(aksi, doc.name, perusahaan=company, **baru, baru_akun=not ada, sebelum=sebelum, berubah=ubah)
	return {"email": doc.name, "nama": nama, "bpt": plant_floor, "aktif": aktif, "baru": not ada}


@frappe.whitelist(methods=["POST"])
@akun._tertutup("pemilik:sandi_sementara")
def sandi_sementara(email: str) -> str:
	"""A temporary password for the operator, returned once (never logged). The operator must change it at its next
	sign-in (`akun._gerbang_sandi`), it stops signing in after `akun.JAM_SEMENTARA` hours, and while it is fresh /login
	shows an unenrolled operator its QR."""
	aksi = "pemilik:sandi_sementara"
	_, company = _jaga(aksi, email if isinstance(email, str) else "")
	email = _target(email, aksi, company)
	pw = akun.beri_sandi_sementara(email)
	akun.audit(aksi, email, perusahaan=company)
	return pw


@frappe.whitelist(methods=["POST"])
@akun._tertutup("pemilik:reset_2fa")
def reset_2fa(email: str) -> str:
	"""A lost phone: forget the operator's OTP enrolment (its sessions and sign-ins in progress end) and give it a
	temporary password, returned once: on the cloud only a fresh temporary password sees the enrolment QR on /login,
	and whoever knew the old password must not enrol first."""
	aksi = "pemilik:reset_2fa"
	_, company = _jaga(aksi, email if isinstance(email, str) else "")
	email = _target(email, aksi, company)
	akun.lupakan_otp(email)
	pw = akun.beri_sandi_sementara(email)
	akun.audit(aksi, email, perusahaan=company, sandi_sementara_baru=True)
	return pw


# ---------- self-check ----------

UJI = tuple(f"cek-pemilik-{x}@contoh.invalid" for x in "abcdefghijklmnop")


def _up(user: str, allow: str, nilai: str):
	"""A User Permission written past `peran.sinkron` (which would re-derive the scope): the odd shapes the check needs."""
	frappe.flags.bpt_peran = True
	try:
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": allow,
				"for_value": nilai,
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_peran = False


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check`. Rolled back (the log lines it
	writes stay, they hold no password). Fakes the cloud (`konfig_uji(bpt_mode="sumber")`) and acts as a throwaway owner
	of SMD: the whitelist, the mode, the callers refused, creating and changing an operator (scope, Paket Max by the
	package, sessions), Review Focus 1 (odd operators of the owner's company and every other account refused by every
	method and missing from `daftar`) and 2 (another company's BPT writes nothing), the temporary password, the 2FA
	reset, extra arguments, and the audit log. Needs `seed_demo` (SMD and MBD)."""
	import os

	from frappe.twofactor import get_default, set_default
	from frappe.utils.password import check_password

	from bpt.replikasi import konfig_uji

	pf_smd = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
	pf_mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, ["name", "company"], as_dict=True)
	assert pf_smd and pf_mbd, "no SMD or MBD BPT: run bpt.setup.seed_demo first"
	smd, mbd = pf_smd.company, pf_mbd.company
	op_smd, pemilik_smd, op_mbd = (
		"operator@sumedang.test",
		"pemilik@sumedang.test",
		"operator@mebidangro.test",
	)
	for u in (op_smd, pemilik_smd, op_mbd):
		assert frappe.db.exists("User", u), f"no {u}: run bpt.setup.seed_demo first"
	assert frappe.db.has_column("User", akun.FIELD_SANDI), "run bench migrate first: User.bpt_sandi_sementara"

	for fn in (daftar, simpan_user, sandi_sementara, reset_2fa):
		assert fn in frappe.whitelisted, fn.__name__
	for fn in (simpan_user, sandi_sementara, reset_2fa):
		assert frappe.allowed_http_methods_for_whitelisted_func[fn] == ["POST"], fn.__name__
	assert frappe.allowed_http_methods_for_whitelisted_func[daftar] == ["GET"]
	for fn in (
		akun.reset_otp,
		akun.reset_otp_admin,
		akun.beri_sandi_sementara,
		akun.lupakan_otp,
		kelola,
		peran.atur,
	):
		assert fn not in frappe.whitelisted, f"{fn.__name__} must not be whitelisted"

	pemilik, baru, baru2, sysman, tanpa, dua_pemilik, mesin_u, repl, op_sm, op_pf, op_dua, kosong = UJI[:12]
	tabel = ("User", "Has Role", "User Permission", "DefaultValue", "Sessions", "Email Queue", "Role")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	berkas = frappe.get_site_path("logs", "bpt.akun.log")
	mulai = os.path.getsize(berkas) if os.path.exists(berkas) else 0
	lama_user = frappe.session.user
	sandi = []

	def ditolak(fn, jenis=frappe.PermissionError):
		try:
			fn()
		except jenis as e:
			frappe.clear_messages()
			if jenis is frappe.PermissionError:
				assert akun.TIDAK in str(e), f"the refusal said {str(e)!r}"
			return True
		return False

	def keadaan(user):
		"""Everything the methods could change about a user."""
		return (
			sorted(akun.peran_user(user)),
			frappe.db.get_value("User", user, ["enabled", "first_name", akun.FIELD_SANDI, "user_type"]),
			sorted(
				(x.allow, x.for_value)
				for x in frappe.get_all(
					"User Permission", filters={"user": user}, fields=["allow", "for_value"]
				)
			),
			get_default(f"{user}_otplogin"),
			get_default(f"{user}_otpsecret"),
			frappe.db.count("Sessions", {"user": user}),
			frappe.db.sql(
				"select password from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'",
				user,
			),
		)

	def semua_ditolak(target):
		"""Every method refuses `target` (as the acting owner), changes nothing and `daftar` leaves it out."""
		awal = keadaan(target)
		assert ditolak(lambda: simpan_user(target, "Nama Baru", pf_smd.name)), f"simpan_user took {target}"
		assert ditolak(lambda: simpan_user(target, "Nama Baru", pf_smd.name, 0)), f"simpan_user took {target}"
		assert ditolak(lambda: sandi_sementara(target)), f"sandi_sementara took {target}"
		assert ditolak(lambda: reset_2fa(target)), f"reset_2fa took {target}"
		assert keadaan(target) == awal, f"a refused call changed {target}"
		assert target not in {p["email"] for p in daftar()["pengguna"]}, f"daftar listed {target}"

	def sesi(user, sid):
		frappe.db.sql(
			"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values (%s, %s, now(), '{}')",
			(sid, user),
		)

	frappe.cache.delete_keys("bpt_akun_tolak:")  # the refusal audit is throttled per minute
	frappe.set_user("Administrator")
	try:
		with konfig_uji(bpt_mode="sumber"):
			akun._user_uji(pemilik, peran.PEMILIK)
			peran.atur(pemilik, smd)
			akun._user_uji(sysman, akun.SYSMAN)
			akun._user_uji(tanpa, peran.PEMILIK)  # an owner with no Company permission
			akun._user_uji(dua_pemilik, peran.PEMILIK)
			peran.atur(dua_pemilik, smd)
			_up(dua_pemilik, "Company", mbd)
			akun._user_uji(mesin_u, mesin.PERAN)
			if not frappe.db.exists("Role", replikasi.PERAN):
				frappe.get_doc({"doctype": "Role", "role_name": replikasi.PERAN, "desk_access": 0}).insert(
					ignore_permissions=True
				)
			akun._user_uji(repl, replikasi.PERAN)
			akun._user_uji(op_sm, peran.OPERATOR)  # an operator of SMD who also got System Manager by SQL
			peran.atur(op_sm, smd, pf_smd.name)
			akun._peran_sql(op_sm, akun.SYSMAN)
			akun._user_uji(op_pf, peran.OPERATOR)  # Company SMD, but MBD's BPT
			_up(op_pf, "Company", smd)
			_up(op_pf, "Plant Floor", pf_mbd.name)
			akun._user_uji(op_dua, peran.OPERATOR)  # two Company permissions
			peran.atur(op_dua, smd, pf_smd.name)
			_up(op_dua, "Company", mbd)
			akun._user_uji(kosong)  # no role at all, scoped to SMD
			_up(kosong, "Company", smd)
			_up(kosong, "Plant Floor", pf_smd.name)
			frappe.set_user(pemilik)

			# 1. the mode: every method refuses outside sumber, a typo too (Review Focus 4)
			for mode_uji in ("tunggal", "salinan", "sumbr"):
				with konfig_uji(bpt_mode=mode_uji):
					for fn, arg in (
						(daftar, ()),
						(simpan_user, (baru, "Nama", pf_smd.name)),
						(sandi_sementara, (op_smd,)),
						(reset_2fa, (op_smd,)),
					):
						assert ditolak(lambda fn=fn, arg=arg: fn(*arg)), (
							f"{fn.__name__} ran in mode {mode_uji}"
						)
			assert not frappe.db.exists("User", baru)

			# 2. the caller: an operator, a System Manager, Administrator, Guest, an owner with no or two companies
			for siapa in (op_smd, sysman, "Administrator", "Guest", tanpa, dua_pemilik, mesin_u, repl):
				frappe.set_user(siapa)
				for fn, arg in (
					(daftar, ()),
					(simpan_user, (baru, "Nama", pf_smd.name)),
					(sandi_sementara, (op_smd,)),
					(reset_2fa, (op_smd,)),
				):
					assert ditolak(lambda fn=fn, arg=arg: fn(*arg)), f"{siapa} ran {fn.__name__}"
			assert not frappe.db.exists("User", baru)
			frappe.set_user(pemilik)

			# 3. create an operator: exactly BPT User (+ Paket Max by the package), the scope, no mail
			smd_pro = frappe.db.get_value("Company", smd, "bpt_paket") == "Pro"
			antre = frappe.db.count("Email Queue")
			hasil = simpan_user(baru.upper(), "  Operator Satu ", pf_smd.name)
			assert hasil == {
				"email": baru,
				"nama": "Operator Satu",
				"bpt": pf_smd.name,
				"aktif": 1,
				"baru": True,
			}, hasil
			assert akun.peran_user(baru) == ({peran.OPERATOR} if smd_pro else {peran.OPERATOR, peran.MAX}), (
				akun.peran_user(baru)
			)
			u = frappe.db.get_value(
				"User", baru, ["user_type", "enabled", "send_welcome_email"], as_dict=True
			)
			assert u.user_type == "System User" and u.enabled == 1 and not u.send_welcome_email, u
			gudang = frappe.db.get_value(
				"Warehouse", {"company": smd, "is_group": 1, "parent_warehouse": ("is", "not set")}
			)
			ws = set(frappe.get_all("Workstation", filters={"plant_floor": pf_smd.name}, pluck="name"))
			assert _izin(baru, "Company") == [smd] and _izin(baru, "Plant Floor") == [pf_smd.name]
			assert _izin(baru, "Warehouse") == [gudang] and set(_izin(baru, "Workstation")) == ws, (
				"scope not written"
			)
			assert frappe.db.count("Email Queue") == antre, "creating an operator sent mail"
			assert kelola(baru, smd) and not kelola(baru, mbd)
			# the package: Pro takes Paket Max away on the next save, Max gives it back
			frappe.db.set_value("Company", smd, "bpt_paket", "Pro")
			simpan_user(baru, "Operator Satu", pf_smd.name)
			assert akun.peran_user(baru) == {peran.OPERATOR}, "Pro kept Paket Max"
			frappe.db.set_value("Company", smd, "bpt_paket", "Max")
			simpan_user(baru, "Operator Satu", pf_smd.name)
			assert akun.peran_user(baru) == {peran.OPERATOR, peran.MAX}, "Max gave no Paket Max"
			# extra arguments over frappe.call give no role
			frappe.call(
				simpan_user,
				email=baru,
				nama="Operator Satu",
				plant_floor=pf_smd.name,
				roles=[{"role": akun.SYSMAN}],
				peran=akun.SYSMAN,
				role_profile_name="x",
			)
			assert akun.peran_user(baru) <= PERAN_OPERATOR, akun.peran_user(baru)

			# 4. Review Focus 2: another company's BPT in the request writes nothing
			assert ditolak(lambda: simpan_user(baru2, "X", pf_mbd.name)), "an MBD BPT was accepted"
			assert not frappe.db.exists("User", baru2)
			assert not frappe.db.count("User Permission", {"user": baru2})
			awal = keadaan(baru)
			assert ditolak(lambda: simpan_user(baru, "X", pf_mbd.name)), "an operator moved to MBD"
			for pf in (None, "", [pf_smd.name], "PT Tidak Ada", pf_smd.name + " "):
				assert ditolak(lambda pf=pf: simpan_user(baru2, "X", pf)), f"BPT {pf!r} accepted"
			assert keadaan(baru) == awal and not frappe.db.exists("User", baru2)

			# 5. Review Focus 1: every account outside the owner's operators is refused by every method
			for target in (
				op_mbd,
				pemilik_smd,
				pemilik,
				sysman,
				mesin_u,
				repl,
				op_sm,
				op_pf,
				op_dua,
				kosong,
				tanpa,
				dua_pemilik,
			):
				semua_ditolak(target)
			frappe.set_user("Administrator")
			admin_awal = keadaan("Administrator")
			frappe.set_user(pemilik)
			for target in ("Administrator", "administrator", "guest", "Guest"):
				assert ditolak(lambda target=target: simpan_user(target, "X", pf_smd.name)), target
				assert ditolak(lambda target=target: sandi_sementara(target)), target
				assert ditolak(lambda target=target: reset_2fa(target)), target
			assert keadaan("Administrator") == admin_awal, "a refused call changed Administrator"
			assert ditolak(lambda: sandi_sementara("tidak-ada@contoh.invalid")), "a missing account answered"
			assert ditolak(lambda: simpan_user("bukan-email", "X", pf_smd.name), frappe.ValidationError)
			assert ditolak(lambda: simpan_user(baru2, "<b>X</b>", pf_smd.name), frappe.ValidationError)
			assert ditolak(lambda: simpan_user(baru2, "X", pf_smd.name, 2), frappe.ValidationError)
			assert not frappe.db.exists("User", baru2)

			# 6. daftar: exactly SMD's operators, the keys as the screen expects them
			d = daftar()
			assert d["bpt"] == sorted(
				(
					{"nama": pf, "kode": frappe.db.get_value("Plant Floor", pf, "bpt_kode")}
					for pf in peran.bpt_dari(smd)
				),
				key=lambda x: x["nama"],
			), d["bpt"]
			assert {p["email"] for p in d["pengguna"]} == {op_smd, baru}, d["pengguna"]
			for p in d["pengguna"]:
				assert set(p) == {"email", "nama", "bpt", "aktif", "otp", "login_terakhir"}, p
			assert next(p for p in d["pengguna"] if p["email"] == baru)["bpt"] == pf_smd.name

			# 7. change the name and the BPT (a second BPT of SMD), deactivate ends the sessions
			frappe.set_user("Administrator")
			pf2 = frappe.get_doc(
				{
					"doctype": "Plant Floor",
					"floor_name": "Cek Pemilik Dua",
					"company": smd,
					"bpt_kode": "CKP",
					"bpt_mor": frappe.db.get_value("Plant Floor", pf_smd.name, "bpt_mor"),
				}
			).insert(ignore_permissions=True)
			frappe.set_user(pemilik)
			assert pf2.name in peran.bpt_dari(smd)
			hasil = simpan_user(baru, "Operator Dua", pf2.name)
			assert not hasil["baru"] and hasil["bpt"] == pf2.name
			assert _izin(baru, "Plant Floor") == [pf2.name], _izin(baru, "Plant Floor")
			assert frappe.db.get_value("User", baru, "first_name") == "Operator Dua"
			sesi(baru, "cekpemilik1")
			sesi(op_smd, "cekpemilik2")
			hasil = simpan_user(baru, "Operator Dua", pf2.name, 0)
			assert hasil["aktif"] == 0 and not frappe.db.get_value("User", baru, "enabled")
			assert not frappe.db.count("Sessions", {"user": baru}), "a deactivated operator kept its session"
			assert frappe.db.count("Sessions", {"user": op_smd}), "another operator's session ended"
			assert kelola(baru, smd), "a deactivated operator left the owner's reach"
			simpan_user(baru, "Operator Dua", pf_smd.name, "1")

			# 8. the temporary password and the 2FA reset
			pw = sandi_sementara(baru)
			sandi.append(pw)
			assert isinstance(pw, str) and len(pw) == 16, pw
			check_password(baru, pw)
			assert frappe.db.get_value("User", baru, akun.FIELD_SANDI), "no temporary-password marker"
			set_default(f"{baru}_otplogin", 1)
			set_default(f"{baru}_otpsecret", "rahasia")
			sesi(baru, "cekpemilik3")
			pw2 = reset_2fa(baru)
			sandi.append(pw2)
			assert not get_default(f"{baru}_otplogin") and not get_default(f"{baru}_otpsecret"), "OTP kept"
			assert not frappe.db.count("Sessions", {"user": baru}), "reset_2fa kept a session"
			assert isinstance(pw2, str) and len(pw2) == 16 and pw2 != pw
			check_password(baru, pw2)
			assert frappe.db.get_value("User", baru, akun.FIELD_SANDI)
			assert ditolak(lambda: check_password(baru, pw), frappe.AuthenticationError), (
				"the old password works"
			)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for u in UJI:
			frappe.cache.hdel("bootinfo", u)
		frappe.clear_cache()
		frappe.set_user(lama_user)
	nanti = {t: frappe.db.count(t) for t in tabel}
	assert nanti == sebelum, f"the check left rows behind: {sebelum} -> {nanti}"
	assert not frappe.db.exists("User", {"name": ("like", "cek-pemilik-%")})

	# the audit log: every action, the company, the refusals, no password
	with open(berkas) as fh:
		fh.seek(mulai)
		isi = fh.read()
	for aksi in ("pemilik:simpan_user", "pemilik:sandi_sementara", "pemilik:reset_2fa"):
		assert f'"aksi":"{aksi}"' in isi, f"no audit line for {aksi}"
	assert f'"perusahaan":"{smd}"' in isi, "the audit lacks the company"
	assert '"sebelum":{' in isi and '"berubah":[' in isi and '"baru_akun":true' in isi
	for alasan in ("mode", "bukan-pemilik", "tanpa-perusahaan", "target", "bpt", "standar"):
		assert f'"alasan":"{alasan}"' in isi, f"no refusal line for {alasan}"
	for rahasia in (*sandi, "pwd", "password"):
		assert rahasia not in isi, f"the audit log holds {rahasia!r}"
	return f"ok, rows before == after: {sebelum}"
