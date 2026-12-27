"""The owner's account screen on the cloud (design:
docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md §7.2 B, Abel 2026-10-29): a Pemilik BPT manages
the operators of its own company (BPT User, plus the Paket Max that `peran.atur` gives by the company's
package) without waiting for our team. Page `pengguna-bengkel` (Task 3) draws it.

Why a module of its own: the target rule differs from Admin Pertamina's (`akun._kelola`, a role rule on the
copy). Here a target is judged by role AND scope: every Has Role row among `PERAN_OPERATOR` with BPT User
among them, exactly one Company permission (the owner's company) and Plant Floor permissions only to that
company's BPTs (`kelola`). Anything else (another company's operator, an owner, the owner itself,
Administrator, a System Manager, a machine, the replication user, a role written with SQL, an operator scoped
to two companies or to another company's BPT or holding any permission outside the owner's company, a user
with no role) is the same "Tidak diizinkan." through `akun._tidak`, with the reason only in
`logs/bpt.akun.log`. One oracle is accepted (as on the Admin Pertamina screen): `simpan_user` creates an
account for an unused e-mail and refuses one that exists, so an owner learns that an e-mail has an account on
the cloud; per-owner limits (`BATAS`) keep that slow. The caller is judged the same way (`_jaga`): mode
exactly sumber (a typo closes the screen), the owner's own Has Role rows hold Pemilik BPT or Pemilik SPBE, and it
has at least one Company permission; Administrator is not an owner (it has the bench).

SPBE (Abel 2026-12-07): a Pemilik SPBE manages its SPBE's operators (SPBE User) the same way, and an owner of a BPT
and an SPBE (two PTs) both. Each operator stays one company's and one kind's (`kelola`: exactly one of BPT User and
SPBE User, its Plant Floors of that kind in that one company); an owner sees only the kinds its own roles name
(`_jaga`'s `jenis`).

The machinery is `akun.py`'s, reused, not copied: the audit log and the throttled refusal, the input checks,
the temporary password and its gate (`akun.beri_sandi_sementara`, marker, 24 h expiry, `ganti_sandi`), the OTP
reset (`akun.lupakan_otp`), `_tertutup` around every method that holds a password, and the scope
(`peran.atur`, the same call the seed makes). On the cloud /login shows the enrolment QR only to an account
with a fresh temporary password (`akun._boleh_daftar`), so `reset_2fa` also issues one and returns it, and the
page asks `sandi_sementara` right after creating an active operator (the pattern of `pengguna.bundle.js`).

Leak hunt 2026-10-29 (H1-H5): an account created here carries `User.bpt_dibuat_pemilik` (the owner's company),
and `akun.cek_user`/`cek_peran_baru`/`peran.atur` keep it that company's operator for good, so an owner can't
pre-create an e-mail our team later makes an owner or a System Manager; per-owner limits per hour on new
accounts (Frappe's `throttle_user_creation` is site-wide, one owner could use it up for everyone) and on
temporary passwords and 2FA resets (the new-account limit counts new accounts only: at it an owner still edits
and deactivates its operators); `kelola` refuses a target holding any User Permission outside the owner's
company or marked by another company. Round 2: `peran.jaga_izin` (User Permission validate) keeps every scope
permission of a marked account inside its company, inserted or edited.
"""

import frappe

from bpt import akses, akun_pc, peran, replikasi
from bpt.replikasi import akun, mode

PERAN_OPERATOR = akun.PERAN_OPERATOR
HALAMAN = "pengguna-bengkel"
# per owner per `JENDELA` seconds: new accounts ("buat") and temporary passwords + 2FA resets together
# ("sandi")
BATAS = {"buat": 10, "sandi": 10}
JENDELA = 3600


def _kunci_batas(jenis: str, owner: str) -> str:
	return frappe.cache.make_key(f"bpt_pemilik_batas:{jenis}:{owner}")


def _batas_habis(jenis: str, owner: str) -> bool:
	return int(frappe.cache.get(_kunci_batas(jenis, owner)) or 0) >= BATAS[jenis]


def _hitung(jenis: str, owner: str) -> int:
	"""One more against the owner's limit; incrby first, then expire, so a key never lives without a TTL."""
	kunci = _kunci_batas(jenis, owner)
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA)
	return n


# Abel 2026-12-07: an SPBE's owner manages its SPBE's operators (SPBE User) the same way, and an owner of a BPT and an
# SPBE (two PTs, Jesse 2026-10-30) both kinds, each scoped to one of its sites
JENIS_PEMILIK = {peran.PEMILIK: "BPT", peran.PEMILIK_SPBE: "SPBE"}  # an owner role -> the sites whose operators it makes
OPERATOR_JENIS = {"BPT": peran.OPERATOR, "SPBE": peran.OPERATOR_SPBE}


class Pemilik(tuple):
	"""`_jaga`'s answer: (owner, companies), plus `jenis`, the site kinds whose operators it manages."""

	jenis: tuple = ()


def _jaga(aksi: str, target="") -> Pemilik:
	"""First line of every method: the cloud, a signed-in owner (its own Has Role rows hold Pemilik BPT or Pemilik
	SPBE), at least one company. Returns (owner, companies) with `jenis` set."""
	pengguna = frappe.session.user
	if mode() != "sumber":
		akun._tidak(aksi, target, "mode")
	if pengguna in akun.BEBAS:
		akun._tidak(aksi, target, "tamu" if pengguna != "Administrator" else "bukan-pemilik")
	roles = akun.peran_user(pengguna)
	# Per side, like akun._tanpa_login: METODE_FITUR's union must not let Pemilik BPT's switch open SPBE operators.
	tabel = akses.baris()
	jenis = tuple(
		sorted({j for r, j in JENIS_PEMILIK.items() if r in roles and "pengguna_bengkel" in tabel.get(r, ())})
	)
	if not jenis:
		akun._tidak(aksi, target, "bukan-pemilik")
	company = sorted(
		frappe.get_all("User Permission", filters={"user": pengguna, "allow": "Company"}, pluck="for_value", distinct=True)
	)
	if not company:
		akun._tidak(aksi, target, "tanpa-perusahaan")
	hasil = Pemilik((pengguna, company))
	hasil.jenis = jenis
	return hasil


def _izin(user: str, allow: str) -> list[str]:
	return sorted(
		set(frappe.get_all("User Permission", filters={"user": user, "allow": allow}, pluck="for_value"))
	)


def situs(company: str | list, jenis: tuple = ("BPT", "SPBE")) -> dict[str, frappe._dict]:
	"""The sites (Plant Floors with a code) of `company` of the given kinds: name -> {company, jenis, kode}."""
	daftar_ = [company] if isinstance(company, str) else list(company)
	return {
		p.name: frappe._dict(company=p.company, jenis=p.bpt_jenis, kode=p.bpt_kode or "")
		for p in frappe.get_all(
			"Plant Floor",
			filters=peran.LOKASI | {"company": ("in", daftar_ or [""]), "bpt_jenis": ("in", list(jenis))},
			fields=["name", "company", "bpt_jenis", "bpt_kode"],
			order_by="name asc",
		)
	}


def kelola(user: str, company: str | list, jenis: tuple = ("BPT", "SPBE")) -> str | None:
	"""The company (one of `company`) whose owner may manage this account: an operator of exactly one of those
	companies, of one kind of site (a BPT's BPT User or an SPBE's SPBE User, among `jenis`), and nothing more; None
	otherwise. Judged from the database's own Has Role and User Permission rows (a role or a permission written with SQL
	counts)."""
	if not user or user in akun.BEBAS:
		return None
	milik = [company] if isinstance(company, str) else list(company)
	roles = akun.peran_user(user)
	if not roles <= PERAN_OPERATOR:
		return None
	jenis_op = [j for j, r in OPERATOR_JENIS.items() if r in roles]
	if len(jenis_op) != 1 or jenis_op[0] not in jenis:  # one kind of operator, of a kind this owner runs
		return None
	izin = frappe.get_all("User Permission", filters={"user": user}, fields=["allow", "for_value"])
	if any(x.allow not in peran.DIATUR for x in izin):  # a permission of another kind: not ours to judge (H5)
		return None
	per = {a: {x.for_value for x in izin if x.allow == a} for a in peran.DIATUR}
	if len(per["Company"]) != 1 or not per["Company"] <= set(milik):
		return None
	(c,) = per["Company"]
	if akun.dibuat_pemilik(user) not in (None, c):  # another company's owner made it (I2)
		return None
	lantai = set(situs(c, (jenis_op[0],)))
	if not per["Plant Floor"] or not per["Plant Floor"] <= lantai:
		return None
	# the root gudang and the stations atur writes: each must exist and be the company's (one of its sites')
	for allow, kolom, sah in (("Warehouse", "company", {c}), ("Workstation", "plant_floor", lantai)):
		if per[allow]:
			isi = frappe.get_all(allow, filters={"name": ("in", list(per[allow]))}, pluck=kolom)
			if len(isi) != len(per[allow]) or not set(isi) <= sah:
				return None
	return c


def _target(email, aksi: str, p: Pemilik) -> str:
	"""The stored name of an operator the owner manages; missing or anyone else is the same refusal."""
	email = akun._email(email, aksi)
	nama = frappe.db.get_value("User", email, "name")
	if not nama or not kelola(nama, p[1], p.jenis):
		akun._tidak(aksi, email, "target")
	akun.jaga_otp_pengelola(aksi, nama)  # both callers reset a password or the OTP
	return nama


def _bpt(user: str) -> str:
	return ", ".join(_izin(user, "Plant Floor"))


def _jaga_aktif(aksi: str, email: str, company: str) -> None:
	"""The operator's own site is not deactivated (the PT's other site does not count): a password or OTP reset of a
	deactivated site's operator is refused like `simpan_user`'s switch-on, behind the Company lock and a locking read of
	the mark (`bengkel.aktifkan` takes both; leak hunt 2026-12-17)."""
	from bpt import bengkel

	frappe.db.get_value("Company", company, "name", for_update=True)
	if any(bengkel._status_situs(pf) != 0 for pf in _izin(email, "Plant Floor")):
		akun._tidak(aksi, email, "nonaktif")


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""The owner's sites (for the form's choice: its BPTs if it holds Pemilik BPT, its SPBEs if Pemilik SPBE) and the
	operators it manages, as the screen draws them. The key stays `bpt` (the screen's name for a site)."""
	from frappe.twofactor import get_default

	p = _jaga("pemilik:daftar")
	company = p[1]
	bpt = [{"nama": n, "kode": s.kode, "jenis": s.jenis} for n, s in situs(company, p.jenis).items()]
	kandidat = frappe.get_all(
		"User Permission", filters={"allow": "Company", "for_value": ("in", company)}, pluck="user", distinct=True
	)
	boleh = [u for u in kandidat if kelola(u, company, p.jenis)]
	pengguna = []
	for u in frappe.get_all(
		"User",
		filters={"name": ("in", boleh or [""])},
		fields=["name", "full_name", "enabled", "last_login", "creation"],
		order_by="creation desc, name desc",  # newest first; the screen re-sorts (Abel 2026-12-22)
		limit_page_length=akun.DAFTAR_MAKS,
	):
		pengguna.append(
			{
				"email": u.name,
				"nama": u.full_name or "",
				"bpt": _bpt(u.name),
				"aktif": int(bool(u.enabled)),
				"otp": bool(get_default(f"{u.name}_otplogin")),
				# False: the operator signs in by password alone (Setelan Akses `otp` off, Abel 2026-12-20)
				"otp_wajib": akun.perlu_otp(u.name),
				"login_terakhir": str(u.last_login) if u.last_login else None,
				"dibuat": str(u.creation),  # the screen's Urutkan Terbaru/Terlama
			}
		)
	return {"bpt": bpt, "pengguna": pengguna}


@frappe.whitelist(methods=["POST"])
def simpan_user(email: str, nama: str, plant_floor: str, aktif: int = 1) -> dict:
	"""Create or change one operator of one of the owner's sites: name, site, active. A new account gets exactly BPT
	User for a BPT or SPBE User for an SPBE (Abel 2026-12-07), System User, no welcome mail (its reset key would skip the OTP) and no password (`sandi_sementara`
	gives the first). An existing one keeps its roles; `peran.atur` then writes the scope and gives or takes
	Paket Max by the package. While that site is deactivated (`Plant Floor.bpt_nonaktif`; its PT's other site does not
	count) only `aktif` 0 is accepted. An existing operator moves only to a site of its own company and kind. Every check
	comes before the first write."""
	aksi = "pemilik:simpan_user"
	p = _jaga(aksi, email if isinstance(email, str) else "")
	owner = p[0]
	email, nama, aktif = akun._email(email, aksi), akun._nama(nama), akun._aktif(aktif)
	milik = situs(p[1], p.jenis) if isinstance(plant_floor, str) else {}
	if not isinstance(plant_floor, str) or plant_floor not in milik:
		akun._tidak(aksi, email, "bpt")
	company, peran_op = milik[plant_floor].company, OPERATOR_JENIS[milik[plant_floor].jenis]
	# a deactivated site (Bengkel Baru, Abel 2026-11-06; per site since 2026-12-17): no operator of it is switched on or
	# created active while its site is marked; deactivating stays open (a dismissed employee). The Company row is
	# locked first (`bengkel.aktifkan` takes it too) and the mark read with a locking read: a plain select reads
	# this request's snapshot, which misses an `aktifkan(0)` committed meanwhile (leak hunt RISK 2)
	from bpt import bengkel

	frappe.db.get_value("Company", company, "name", for_update=True)
	nonaktif = bengkel._status_situs(plant_floor)  # the operator's own site, not its PT's other one
	if nonaktif is None or (aktif and nonaktif):  # deleted meanwhile (`hapus.lokasi`): no account on a dead scope
		akun._tidak(aksi, email, "nonaktif")
	ada = frappe.db.get_value("User", email, "name")
	sebelum = None
	if ada:
		akun._kunci_user(ada)
		# judged under the lock: a concurrent change of its roles or scope commits before or waits
		# the operator's own company and kind: an owner of two PTs can't move one across them
		if kelola(ada, company, (milik[plant_floor].jenis,)) != company:
			akun._tidak(aksi, email, "target")
		lama = frappe.db.get_value("User", ada, ["first_name", "enabled"], as_dict=True)
		sebelum = {"nama": lama.first_name, "bpt": _bpt(ada), "aktif": int(bool(lama.enabled))}
		if aktif and not sebelum["aktif"]:  # switching on; switching off stays open (the safe direction)
			akun.jaga_otp_pengelola(aksi, ada)
		doc = frappe.get_doc("User", ada)
		# a Role Profile would replace the roles at validate, a custom User Type too: neither may change them
		# here
		doc.set("role_profiles", [])
		doc.role_profile_name = None
		# save() writes every column: put back the password state the database holds under the lock (a
		# sandi_sementara that ran after the document was read must not be undone)
		doc.update(frappe.db.get_value("User", ada, akun.STATUS_SANDI, for_update=True, as_dict=True))
	else:
		# only a new account counts (I3): at the limit the owner still edits and deactivates its operators (a
		# dismissed employee); checked after the lookup, which the accepted oracle (H3) already answers.
		# incrby first: two requests at once can't both pass
		if _batas_habis("buat", owner) or _hitung("buat", owner) > BATAS["buat"]:
			akun._tidak(aksi, email, "batas-buat")
		doc = frappe.new_doc("User")
		doc.email = email
		doc.set("roles", [{"role": peran_op}])
		doc.set(akun.FIELD_PEMILIK, company)  # stays this company's operator for good (H1)
	doc.first_name = nama
	doc.middle_name = doc.last_name = None
	doc.enabled = aktif
	doc.user_type = "System User"
	doc.send_welcome_email = 0
	# the one place: the caller, the target and the input were checked above
	doc.flags.ignore_permissions = True
	doc.save() if ada else doc.insert()
	peran.atur(doc.name, company, plant_floor)
	roles = akun.peran_user(doc.name)
	# nothing above may add a role; fail loudly
	if peran_op not in roles or not roles <= PERAN_OPERATOR or kelola(doc.name, company) != company:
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
	"""A temporary password for the operator, returned once (never logged). The operator must change it at its
	next sign-in (`akun._gerbang_sandi`), it stops signing in after `akun.JAM_SEMENTARA` hours, and while it
	is fresh /login shows an unenrolled operator its QR."""
	aksi = "pemilik:sandi_sementara"
	p = _jaga(aksi, email if isinstance(email, str) else "")
	owner = p[0]
	if _batas_habis("sandi", owner):  # before the lookup: no oracle at the limit (H4)
		akun._tidak(aksi, email, "batas-sandi")
	email = _target(email, aksi, p)
	company = kelola(email, p[1], p.jenis)
	_jaga_aktif(aksi, email, company)
	pw = akun.beri_sandi_sementara(email)
	_hitung("sandi", owner)
	akun.audit(aksi, email, perusahaan=company)
	return pw


@frappe.whitelist(methods=["POST"])
@akun._tertutup("pemilik:reset_2fa")
def reset_2fa(email: str) -> str:
	"""A lost phone: forget the operator's OTP enrolment (its sessions and sign-ins in progress end) and give
	it a temporary password, returned once: on the cloud only a fresh temporary password sees the enrolment QR
	on /login, and whoever knew the old password must not enrol first."""
	aksi = "pemilik:reset_2fa"
	p = _jaga(aksi, email if isinstance(email, str) else "")
	owner = p[0]
	if _batas_habis("sandi", owner):  # before the lookup: no oracle at the limit (H4)
		akun._tidak(aksi, email, "batas-sandi")
	email = _target(email, aksi, p)
	company = kelola(email, p[1], p.jenis)
	_jaga_aktif(aksi, email, company)
	akun.lupakan_otp(email)
	pw = akun.beri_sandi_sementara(email)
	_hitung("sandi", owner)
	akun.audit(aksi, email, perusahaan=company, sandi_sementara_baru=True)
	return pw


# ---------- self-check ----------

UJI = tuple(f"cek-pemilik-{x}@contoh.invalid" for x in "abcdefghijklmnopqrstuvwxyz")


def _up(user: str, allow: str, nilai: str):
	"""A User Permission written past `peran.sinkron` (which would re-derive the scope): the odd shapes the
	check needs."""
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
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check`. Rolled back (the
	log lines it writes stay, they hold no password). Fakes the cloud (`konfig_uji(bpt_mode="sumber")`) and
	acts as a throwaway owner of SMD: the whitelist, the mode, the callers refused, creating and changing an
	operator (scope, Paket Max by the package, sessions), Review Focus 1 (odd operators of the owner's company
	and every other account refused by every method and missing from `daftar`) and 2 (another company's BPT
	writes nothing), the temporary password, the 2FA reset, extra arguments, and the audit log. Needs
	`seed_demo` (SMD and MBD)."""
	import os

	from frappe.twofactor import get_default, set_default
	from frappe.utils.password import check_password

	from bpt import api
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

	pemilik, baru, baru2, sysman, tanpa, dua_pemilik, pc_u, repl, op_sm, op_pf, op_dua, kosong = UJI[:12]
	op_ws, op_gd, op_lain, baru3, baru4, op_tanda = UJI[12:18]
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
				"select password from `__Auth` where doctype = 'User' and name = %s "
				"and fieldname = 'password'",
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

	def metode(target):
		"""The four methods, each called on `target` (simpan_user with SMD's BPT)."""
		return (
			(daftar, ()),
			(simpan_user, (target, "Nama", pf_smd.name)),
			(sandi_sementara, (target,)),
			(reset_2fa, (target,)),
		)

	def lepas_batas(owner):
		for jenis in BATAS:
			frappe.cache.delete(_kunci_batas(jenis, owner))

	def tolak_teks(fn, teks=akun.TIDAK):
		"""A refusal of any kind whose text is `teks` (the H1 fences answer ValidationError)."""
		try:
			fn()
		except (frappe.PermissionError, frappe.ValidationError) as e:
			frappe.clear_messages()
			assert teks in str(e), f"the refusal said {str(e)!r}"
			return True
		return False

	def sesi(user, sid):
		frappe.db.sql(
			"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values (%s, %s, now(), '{}')",
			(sid, user),
		)

	frappe.cache.delete_keys("bpt_akun_tolak:")  # the refusal audit is throttled per minute
	lepas_batas(pemilik)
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
			akun._user_uji(pc_u, akun_pc.PERAN)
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
			# H5: an SMD operator with one more permission outside SMD (a station, a gudang) or of another
			# kind
			ws_mbd = frappe.db.get_value("Workstation", {"plant_floor": pf_mbd.name}, "name")
			gd_mbd = frappe.db.get_value("Warehouse", {"company": mbd}, "name")
			assert ws_mbd and gd_mbd, "no MBD station or gudang: run bpt.setup.seed_demo first"
			for u, allow, nilai in (
				(op_ws, "Workstation", ws_mbd),
				(op_gd, "Warehouse", gd_mbd),
				(op_lain, "User", op_smd),
			):
				akun._user_uji(u, peran.OPERATOR)
				peran.atur(u, smd, pf_smd.name)
				assert kelola(u, smd), f"control: {u} is an SMD operator before the extra permission"
				_up(u, allow, nilai)
			# I2: an account another company's owner created, re-scoped to SMD past atur
			akun._user_uji(op_tanda, peran.OPERATOR, **{akun.FIELD_PEMILIK: mbd})
			_up(op_tanda, "Company", smd)
			_up(op_tanda, "Plant Floor", pf_smd.name)
			assert not kelola(op_tanda, smd), "an MBD owner's account counted as SMD's operator"
			frappe.set_user(pemilik)

			# 1. the mode: every method refuses outside sumber, a typo too (Review Focus 4)
			for mode_uji in ("tunggal", "salinan", "sumbr"):
				with konfig_uji(bpt_mode=mode_uji):
					for fn, arg in metode(baru):
						assert ditolak(lambda fn=fn, arg=arg: fn(*arg)), (
							f"{fn.__name__} ran in mode {mode_uji}"
						)
			assert not frappe.db.exists("User", baru)

			# 2. the caller: an operator, a System Manager, Administrator, Guest, an owner with no company
			for siapa in (op_smd, sysman, "Administrator", "Guest", tanpa, pc_u, repl):
				frappe.set_user(siapa)
				for fn, arg in metode(baru):
					assert ditolak(lambda fn=fn, arg=arg: fn(*arg)), f"{siapa} ran {fn.__name__}"
			assert not frappe.db.exists("User", baru)
			# an owner of two PTs (Abel 2026-12-07: Bengkel's "akun pemilik yang sudah ada") sees both companies'
			# sites, and only the kinds its roles name
			frappe.set_user(dua_pemilik)
			lokasi = {x["nama"]: x["jenis"] for x in daftar()["bpt"]}
			assert {pf_smd.name, pf_mbd.name} <= set(lokasi) and set(lokasi.values()) == {"BPT"}, lokasi
			_cek_spbe(pemilik, ditolak)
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
			# Frappe fills an empty Link of a new document from the creator's User Permissions: the owner's Plant
			# Floor permission landed in the operator's `bpt_mesin_bpt` (e2e check 10, 2026-11-06). The field
			# ignores User Permissions (setup.py), so only `akun_pc.siapkan_pc_bpt` ever sets it
			assert not frappe.db.get_value("User", baru, "bpt_mesin_bpt"), (
				"an operator got bpt_mesin_bpt from the owner's permissions: run migrate (ignore_user_permissions)"
			)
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
				user_type="Website User",
				new_password="Bukan Sandi 123!",
				bpt_dibuat_pemilik=mbd,
			)
			assert akun.peran_user(baru) <= PERAN_OPERATOR, akun.peran_user(baru)
			assert not frappe.db.sql(
				"select 1 from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'", baru
			), "an extra argument set a password"
			assert frappe.db.get_value("User", baru, "user_type") == "System User"

			# an owner signed in by password alone (no OTP mark) resets no operator whose `otp` is on: it could enrol
			# its own phone there (leak hunt 2026-12-20); an OTP-marked owner may. A check's set_user has no real sid,
			# so one is made up
			from bpt import akses as modul_akses

			akses_lama = modul_akses.baris()
			modul_akses._tulis({**akses_lama, peran.OPERATOR: akses_lama[peran.OPERATOR] | {"otp"}})
			assert akun.perlu_otp(baru) and not akun.perlu_otp(pemilik), "otp on for BPT User only"
			lepas_batas(pemilik)
			frappe.local.session.sid, frappe.local.session.data = frappe.generate_hash(), frappe._dict()
			try:
				assert ditolak(lambda: sandi_sementara(baru)), "a password-only owner reset an OTP operator"
				assert ditolak(lambda: reset_2fa(baru)), "a password-only owner reset an OTP operator's 2FA"
				frappe.local.session.data = frappe._dict({akun.TANDA_OTP: 1})
				assert sandi_sementara(baru), "an OTP-marked owner was refused"
			finally:
				frappe.set_user(pemilik)
				modul_akses._tulis(akses_lama)
				lepas_batas(pemilik)
			frappe.db.set_value("User", baru, akun.FIELD_SANDI, None, update_modified=False)
			frappe.db.sql("delete from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'", baru)

			# H1: an account the owner created stays an SMD operator, whoever saves it
			assert akun.dibuat_pemilik(baru) == smd, "the owner-created marker is missing"
			assert not akun.dibuat_pemilik(op_smd), "a seeded operator got the marker"
			frappe.set_user("Administrator")
			frappe.db.savepoint("cek_h1")
			for role in (peran.PEMILIK, akun.SYSMAN, peran.PERTAMINA):
				assert tolak_teks(lambda role=role: frappe.get_doc("User", baru).add_roles(role)), (
					f"an owner-created account was given {role}"
				)
				assert tolak_teks(
					lambda role=role: frappe.get_doc(
						{
							"doctype": "Has Role",
							"parent": baru,
							"parenttype": "User",
							"parentfield": "roles",
							"role": role,
						}
					).insert(ignore_permissions=True)
				), f"a Has Role row {role} was inserted on an owner-created account"
			# H1 holds at the defaults, where Setelan Akses lets Pertamina sign in on the cloud (Abel 2026-11-24)
			from bpt import akses

			akses._tulis(akses.BAWAAN)
			assert tolak_teks(lambda: frappe.get_doc("User", baru).add_roles(peran.PERTAMINA)), (
				"an owner-created account was given Pertamina while its switch is on"
			)
			u = frappe.get_doc("User", baru)
			u.set(akun.FIELD_PEMILIK, None)
			assert tolak_teks(u.save), "the owner-created marker was cleared"
			u = frappe.get_doc("User", op_smd)
			u.set(akun.FIELD_PEMILIK, smd)
			assert tolak_teks(u.save), "the marker was set on an existing account"
			assert tolak_teks(lambda: peran.atur(baru, mbd, pf_mbd.name)), "atur moved it to MBD"
			assert tolak_teks(
				lambda: frappe.get_doc(
					{"doctype": "User Permission", "user": baru, "allow": "Company", "for_value": mbd}
				).insert(ignore_permissions=True)
			), "a Desk Company permission of MBD was added"
			# I1: every DIATUR permission outside the marker's company, inserted or edited, as Administrator
			up = frappe.get_doc("User Permission", {"user": baru, "allow": "Company"})
			up.for_value = mbd
			assert tolak_teks(lambda: up.save(ignore_permissions=True)), (
				"X's Company permission was edited to MBD"
			)
			up = frappe.get_doc("User Permission", {"user": baru, "allow": "Company"})
			up.for_value = mbd
			up.flags.ignore_validate = True  # validate skipped: on_update still refuses (J2)
			assert tolak_teks(lambda: up.save(ignore_permissions=True)), (
				"an edit past validate moved X to MBD"
			)
			for allow, nilai in (
				("Plant Floor", pf_mbd.name),
				("Workstation", ws_mbd),
				("Warehouse", gd_mbd),
			):
				assert tolak_teks(
					lambda allow=allow, nilai=nilai: frappe.get_doc(
						{"doctype": "User Permission", "user": baru, "allow": allow, "for_value": nilai}
					).insert(ignore_permissions=True)
				), f"an MBD {allow} permission was added to X"
			frappe.db.rollback(save_point="cek_h1")  # the refused after_insert left its row until here
			frappe.db.savepoint("cek_h1")
			# a foreign Company permission written past atur: sinkron clears the whole scope (fail closed)
			_up(baru, "Company", mbd)
			peran.sinkron(baru)
			assert not frappe.db.count("User Permission", {"user": baru, "allow": ("in", peran.DIATUR)}), (
				"sinkron kept the scope of an owner-created account with a foreign company"
			)
			frappe.db.rollback(save_point="cek_h1")
			assert akun.dibuat_pemilik(baru) == smd and kelola(baru, smd)
			frappe.set_user(baru)
			terlihat = set(api.bpt_terlihat())
			frappe.set_user("Administrator")
			assert pf_smd.name in terlihat and pf_mbd.name not in terlihat, terlihat
			frappe.set_user(pemilik)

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
				op_tanda,
				op_ws,
				op_gd,
				op_lain,
				op_mbd,
				pemilik_smd,
				pemilik,
				sysman,
				pc_u,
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
					{"nama": pf, "kode": frappe.db.get_value("Plant Floor", pf, "bpt_kode"), "jenis": "BPT"}
					for pf in peran.bpt_dari(smd)
				),
				key=lambda x: x["nama"],
			), d["bpt"]
			# the screen draws nama and kode as a Select label (escaped there too); the server fences both
			# (utils.nama_aman, TEKS_FIELD)
			from bpt.utils import NAMA_HTML

			assert not any(c in x["nama"] + x["kode"] for x in d["bpt"] for c in NAMA_HTML), d["bpt"]
			# derived from the seed, not from kelola: users with BPT User whose only Company permission is SMD
			# and whose BPTs are SMD's, none of this check's odd ones
			op_seed = {
				u
				for u in frappe.get_all(
					"Has Role", filters={"role": peran.OPERATOR, "parenttype": "User"}, pluck="parent"
				)
				if u not in UJI
				and _izin(u, "Company") == [smd]
				and set(_izin(u, "Plant Floor")) <= set(peran.bpt_dari(smd))
			}
			assert op_smd in op_seed, op_seed
			assert {p["email"] for p in d["pengguna"]} == op_seed | {baru}, d["pengguna"]
			for p in d["pengguna"]:
				assert set(p) == {"email", "nama", "bpt", "aktif", "otp", "otp_wajib", "login_terakhir", "dibuat"}, p
				assert p["otp_wajib"] == akun.perlu_otp(p["email"]), p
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

			# 7b. a deactivated bengkel (Bengkel Baru, Plant Floor.bpt_nonaktif): the owner can't switch an
			# operator back on, nor create an active one; deactivating still works. Rolled back with the rest
			frappe.set_user("Administrator")
			# a worker may have saved this Plant Floor since the check's snapshot: without this MariaDB 11.6+
			# answers the save with error 1020 (seen once), as a request would without the before_request hook
			from bpt.utils import relax_snapshot_isolation

			relax_snapshot_isolation()
			lantai = frappe.get_doc("Plant Floor", pf_smd.name)
			lantai.bpt_nonaktif = 1
			lantai.save(ignore_permissions=True)
			frappe.set_user(pemilik)
			awal = keadaan(baru)
			assert ditolak(lambda: simpan_user(baru, "Operator Dua", pf_smd.name, 1)), (
				"an operator of a deactivated bengkel was saved active"
			)
			assert keadaan(baru) == awal, "a refused save changed the operator"
			assert ditolak(lambda: simpan_user(baru3, "X", pf_smd.name)), (
				"an active account in a deactivated bengkel"
			)
			assert not frappe.db.exists("User", baru3)
			assert simpan_user(baru, "Operator Dua", pf_smd.name, 0)["aktif"] == 0, (
				"deactivating was refused in a deactivated bengkel"
			)
			frappe.set_user("Administrator")
			lantai.reload()
			lantai.bpt_nonaktif = 0
			lantai.save(ignore_permissions=True)
			frappe.set_user(pemilik)
			simpan_user(baru, "Operator Dua", pf_smd.name, 1)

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

			# H4: temporary passwords and 2FA resets, 10 an hour per owner together, refused before the lookup
			awal = keadaan(baru)
			frappe.cache.set(_kunci_batas("sandi", pemilik), BATAS["sandi"])
			for fn in (sandi_sementara, reset_2fa):
				assert ditolak(lambda fn=fn: fn(baru)), f"{fn.__name__} past the limit"
			assert keadaan(baru) == awal, "a call past the limit changed the operator"
			frappe.cache.set(_kunci_batas("sandi", pemilik), BATAS["sandi"] - 1)
			sandi.append(sandi_sementara(baru))
			assert ditolak(lambda: reset_2fa(baru)), "reset_2fa and sandi_sementara are not counted together"
			lepas_batas(pemilik)

			# H2/I3: new accounts, 10 an hour per owner; at the limit it still edits and deactivates its
			# operators
			frappe.cache.set(_kunci_batas("buat", pemilik), BATAS["buat"])
			assert ditolak(lambda: simpan_user(baru3, "X", pf_smd.name)), "a new account past the limit"
			assert not frappe.db.exists("User", baru3)
			assert simpan_user(baru, "Nama Lain", pf_smd.name, 0)["aktif"] == 0, (
				"at the limit an edit was refused"
			)
			assert not frappe.db.get_value("User", baru, "enabled")
			simpan_user(baru, "Operator Dua", pf_smd.name, 1)
			frappe.cache.set(_kunci_batas("buat", pemilik), BATAS["buat"] - 1)
			assert simpan_user(baru3, "X", pf_smd.name)["baru"]
			assert ditolak(lambda: simpan_user(baru4, "X", pf_smd.name)), "the 11th new account"
			assert not frappe.db.exists("User", baru4)
			lepas_batas(pemilik)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		lepas_batas(pemilik)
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
	for alasan in (
		"mode",
		"bukan-pemilik",
		"tanpa-perusahaan",
		"target",
		"bpt",
		"standar",
		"batas-buat",
		"batas-sandi",
		"nonaktif",
	):
		assert f'"alasan":"{alasan}"' in isi, f"no refusal line for {alasan}"
	for rahasia in (*sandi, "pwd", "password", "Bukan Sandi 123!"):
		assert rahasia not in isi, f"the audit log holds {rahasia!r}"
	return f"ok, rows before == after: {sebelum}; " + _check_http()


def _cek_spbe(pemilik_bpt: str, ditolak) -> None:
	"""Section 2b of `_check` (Abel 2026-12-07): an SPBE's owner on the seeded CNR. Its sites are CNR alone, it creates
	an SPBE User scoped to CNR (never a BPT User), is refused SMD's BPT, and SMD's BPT owner can't reach that operator
	(and the SPBE owner can't reach SMD's operators). Runs inside `_check`'s rollback and fake cloud."""
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "CNR", "bpt_jenis": "SPBE"}, ["name", "company"], as_dict=True)
	assert pf, "no CNR SPBE site: run bpt.setup.seed_demo first"
	pf_smd = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "name")
	pemilik, op = UJI[18], UJI[19]
	for jenis in BATAS:  # Redis outlives the rollback: a rerun within the hour starts clean
		frappe.cache.delete(_kunci_batas(jenis, pemilik))
	frappe.set_user("Administrator")
	akun._user_uji(pemilik, peran.PEMILIK_SPBE)
	peran.atur(pemilik, pf.company)
	frappe.set_user(pemilik)
	d = daftar()
	assert d["bpt"] == [{"nama": pf.name, "kode": "CNR", "jenis": "SPBE"}], d["bpt"]
	assert "operator@sumedang.test" not in {p["email"] for p in d["pengguna"]}
	assert ditolak(lambda: simpan_user(op, "Operator SPBE", pf_smd)), "an SPBE owner made a BPT operator"
	assert ditolak(lambda: sandi_sementara("operator@sumedang.test")), "an SPBE owner reached SMD's operator"
	hasil = simpan_user(op, "Operator SPBE", pf.name)
	assert hasil["baru"] and hasil["bpt"] == pf.name
	roles = akun.peran_user(op)
	assert peran.OPERATOR_SPBE in roles and peran.OPERATOR not in roles, roles
	assert _izin(op, "Plant Floor") == [pf.name] and _izin(op, "Company") == [pf.company]
	assert akun.dibuat_pemilik(op) == pf.company
	assert kelola(op, pf.company) == pf.company and not kelola(op, pf.company, ("BPT",))
	assert op in {p["email"] for p in daftar()["pengguna"]}
	frappe.set_user(pemilik_bpt)
	assert ditolak(lambda: sandi_sementara(op)), "SMD's BPT owner reached an SPBE operator"
	assert op not in {p["email"] for p in daftar()["pengguna"]}
	# leak hunt 2026-12-07: a dual owner moves no operator across kinds, and Pemilik SPBE's switch off closes the
	# SPBE side only (METODE_FITUR judges the union)
	dua = UJI[20]  # its own account: pemilik_bpt is SMD-only for the sections after this one
	for jenis in BATAS:
		frappe.cache.delete(_kunci_batas(jenis, dua))
	frappe.set_user("Administrator")
	akun._user_uji(dua, peran.PEMILIK)
	frappe.get_doc("User", dua).add_roles(peran.PEMILIK_SPBE)
	peran.atur(dua, [frappe.db.get_value("Plant Floor", pf_smd, "company"), pf.company])
	frappe.set_user(dua)
	assert {b["jenis"] for b in daftar()["bpt"]} == {"BPT", "SPBE"}
	assert kelola(op, _jaga("cek")[1], ("BPT", "SPBE")) == pf.company
	assert ditolak(lambda: simpan_user(op, "Operator SPBE", pf_smd)), "an SPBE operator moved to a BPT"
	tabel = dict(akses.baris())
	tabel[peran.PEMILIK_SPBE] = frozenset(tabel.get(peran.PEMILIK_SPBE, ())) - {"pengguna_bengkel"}
	setattr(frappe.local, akses._CACHE, tabel)
	try:
		assert {b["jenis"] for b in daftar()["bpt"]} == {"BPT"}, "Pemilik SPBE's switch off still lists SPBE sites"
		assert op not in {p["email"] for p in daftar()["pengguna"]}
		assert ditolak(lambda: sandi_sementara(op)), "Pemilik SPBE's switch off still reached an SPBE operator"
		assert ditolak(lambda: simpan_user(op, "Operator SPBE", pf.name))
	finally:
		setattr(frappe.local, akses._CACHE, None)


UJI_HTTP = tuple(f"cek-pemilik-http-{x}@contoh.invalid" for x in "abcd")


def _check_http() -> str:
	"""Part 2, commits: real requests through the WSGI app on a faked cloud (`konfig_uji` +
	`akun.dua_faktor_uji`, restored in `finally`). A throwaway SMD owner signs in (by password, or with its OTP
	where Setelan Akses `otp` is on for Pemilik BPT) and posts
	`simpan_user` with extra form fields (roles, a role profile, a user type, a password, the marker): no
	extra role, no password, the marker is SMD; `daftar` answers its session. The owner's API token, as
	`token` and as `Basic`, gets nothing from any of the four methods. Refuses unless the real site is
	standalone with an empty Log Replikasi (like `akun._check`)."""
	import base64

	import frappe.app
	from frappe.twofactor import get_otpsecret_for_
	from frappe.utils.password import update_password
	from werkzeug.test import Client

	from bpt.replikasi import konfig_uji
	from bpt.utils import relax_snapshot_isolation

	assert mode() == "tunggal" and not frappe.db.count("Log Replikasi"), (
		"part 2 commits: run it on a standalone site with an empty Log Replikasi (bpt.localhost)"
	)
	pf_smd = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
	assert pf_smd, "no SMD BPT: run bpt.setup.seed_demo first"
	app, site = frappe.app.application, frappe.local.site
	pemilik, op, op_token, _ = UJI_HTTP
	pw = frappe.generate_hash(length=24) + "aA1!"
	key, secret = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
	jar: dict = {}
	jalur = "/api/method/bpt.replikasi.akun_pemilik."

	def minta(path, data=None, sid=None, auth=None, method="POST"):
		env = {"HTTP_HOST": site, "HTTP_X_FORWARDED_FOR": "127.0.0.1"}
		if auth:
			env["HTTP_AUTHORIZATION"] = auth
		klien = jar.get(sid) or Client(app)
		resp = klien.open(path, method=method, data=data, environ_overrides=env)
		baru = None
		for kue in resp.headers.getlist("Set-Cookie"):
			if kue.startswith("sid=") and not baru:
				baru = kue.split(";", 1)[0][4:]
				baru = baru if baru not in ("Guest", "") else None
				if baru:
					jar[baru] = klien
		try:
			isi = frappe.parse_json(resp.get_data(as_text=True))
		except Exception:
			isi = {}
		frappe.set_user("Administrator")
		return resp.status_code, baru, isi if isinstance(isi, dict) else {}

	def segar():
		frappe.db.rollback()
		relax_snapshot_isolation()

	def sandi_ada(user):
		return frappe.db.sql(
			"select 1 from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'", user
		)

	def tunggu_kontak():
		"""User.on_update enqueues `create_contact` after commit, so a worker makes the Contact a moment
		later: wait up to 15 s for this check's jobs and drop any still queued, so the cleanup finds every
		Contact."""
		import time

		from frappe.utils.background_jobs import get_queue, get_queue_list, get_running_jobs_in_queue

		def kami(job):
			k = job.kwargs or {}
			u = (k.get("kwargs") or {}).get("user")
			return (
				k.get("site") == site
				and k.get("method") == "frappe.core.doctype.user.user.create_contact"
				and getattr(u, "name", None) in UJI_HTTP
			)

		try:
			batas = time.monotonic() + 15
			while True:
				antre, jalan = [], []
				for nama in get_queue_list():
					q = get_queue(nama)
					antre += [j for j in q.jobs if kami(j)]
					jalan += [j for j in get_running_jobs_in_queue(q) if kami(j)]
				if not (antre or jalan) or time.monotonic() > batas:
					break
				time.sleep(0.5)
			for j in antre:
				j.delete()
		except Exception:
			pass  # no queue Redis: no worker made a Contact either

	def bersih():
		tunggu_kontak()
		segar()
		for email in UJI_HTTP:
			frappe.db.delete("Sessions", {"user": email})
			frappe.db.delete("DefaultValue", {"parent": "__2fa", "defkey": ("like", f"{email}%")})
			frappe.db.delete("DefaultValue", {"parent": email})  # the user's time_zone default
			frappe.db.delete("User Permission", {"user": email})
			frappe.db.delete("Activity Log", {"user": email})
			kontak = frappe.get_all(
				"Contact", or_filters={"email_id": email, "user": email}, pluck="name", distinct=True
			)
			for nama in kontak:
				frappe.delete_doc(
					"Contact", nama, force=True, ignore_permissions=True, delete_permanently=True
				)
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, force=True, ignore_permissions=True, delete_permanently=True)
			# what deleting leaves: User's on_trash deletes its Notification Settings into Deleted Document,
			# and every delete writes a "Deleted" feed Comment whose subject ends with the name
			for nama in (email, *kontak):
				frappe.db.delete("Version", {"docname": nama})
				frappe.db.delete("Comment", {"reference_name": nama})
				frappe.db.delete("Comment", {"comment_type": "Deleted", "subject": ("like", f"% {nama}")})
				frappe.db.delete("Deleted Document", {"deleted_name": nama})
			for jenis in BATAS:
				frappe.cache.delete(_kunci_batas(jenis, email))
		frappe.db.commit()
		frappe.clear_cache()

	frappe.set_user("Administrator")
	relax_snapshot_isolation()
	bersih()
	tabel = (
		"User",
		"Has Role",
		"User Permission",
		"DefaultValue",
		"Sessions",
		"Activity Log",
		"Deleted Document",
		"Version",
		"Comment",
		"Contact",
	)
	sebelum = {t: frappe.db.count(t) for t in tabel}
	try:
		akun._user_uji(pemilik, peran.PEMILIK, api_key=key, api_secret=secret)
		update_password(pemilik, pw)
		peran.atur(pemilik, pf_smd.company)
		frappe.db.commit()
		with konfig_uji(bpt_mode="sumber"), akun.dua_faktor_uji("sumber"):
			akun.daftar_otp_uji(pemilik)
			code, sid, isi = minta("/api/method/login", {"usr": pemilik, "pwd": pw})
			if akun.perlu_otp(pemilik):  # Setelan Akses `otp` on for Pemilik BPT on this site
				assert code == 200 and isi.get("tmp_id"), f"owner sign-in, step 1: {code} {str(isi)[:200]}"
				segar()
				otp = akun.kode_otp_uji(get_otpsecret_for_(pemilik))
				code, sid, isi = minta("/api/method/login", {"otp": otp, "tmp_id": isi["tmp_id"]})
				assert code == 200 and sid, f"owner sign-in, OTP step: {code} {str(isi)[:200]}"
			else:  # off, the default (Abel 2026-12-20): the password alone
				assert code == 200 and sid and not isi.get("tmp_id"), f"owner sign-in: {code} {str(isi)[:200]}"

			ekstra = {
				"roles": frappe.as_json([{"role": akun.SYSMAN}]),
				"role_profile_name": "Cek",
				"role_profiles": frappe.as_json([{"role_profile": "Cek"}]),
				"user_type": "Website User",
				"new_password": pw,
				"bpt_dibuat_pemilik": "PT Mebidangro Gas",
				"peran": akun.SYSMAN,
			}
			data = {"email": op, "nama": "Operator HTTP", "plant_floor": pf_smd.name, **ekstra}
			code, _, isi = minta(jalur + "simpan_user", data, sid=sid)
			assert code == 200 and (isi.get("message") or {}).get("baru"), (
				f"simpan_user over HTTP: {code} {isi}"
			)
			segar()
			assert akun.peran_user(op) <= PERAN_OPERATOR and peran.OPERATOR in akun.peran_user(op), (
				akun.peran_user(op)
			)
			assert frappe.db.get_value("User", op, "user_type") == "System User"
			assert akun.dibuat_pemilik(op) == pf_smd.company, "the form set another company's marker"
			assert not sandi_ada(op), "a form field set the new operator's password"
			code, _, isi = minta(jalur + "simpan_user", {**data, "nama": "Operator HTTP Dua"}, sid=sid)
			assert code == 200 and not isi["message"]["baru"], f"an edit over HTTP: {code} {isi}"
			segar()
			assert not sandi_ada(op) and akun.peran_user(op) <= PERAN_OPERATOR, "an edit took a form field"
			code, _, isi = minta(jalur + "daftar", sid=sid, method="GET")
			assert code == 200 and op in {p["email"] for p in isi["message"]["pengguna"]}, f"daftar: {code}"
			code, _, isi = minta(jalur + "simpan_user", data, sid=sid, method="GET")
			assert code != 200, f"simpan_user answered a GET: {code}"

			# the owner's own token, both spellings, opens none of the four methods
			basic = "Basic " + base64.b64encode(f"{key}:{secret}".encode()).decode()
			for auth in (f"token {key}:{secret}", basic):
				for nama, verb, form in (
					("daftar", "GET", None),
					("simpan_user", "POST", {"email": op_token, "nama": "X", "plant_floor": pf_smd.name}),
					("sandi_sementara", "POST", {"email": op}),
					("reset_2fa", "POST", {"email": op}),
				):
					code, _, isi = minta(jalur + nama, form, auth=auth, method=verb)
					assert code in (401, 403) and "message" not in isi, f"{nama} by {auth[:5]}: {code} {isi}"
			segar()
			assert not frappe.db.exists("User", op_token), "a token created an account"
			assert not sandi_ada(op) and not frappe.db.get_value("User", op, akun.FIELD_SANDI), (
				"a token set a temporary password"
			)
	finally:
		frappe.set_user("Administrator")
		bersih()
	nanti = {t: frappe.db.count(t) for t in tabel}
	assert nanti == sebelum, f"part 2 left rows behind: {sebelum} -> {nanti}"
	return "http ok"
