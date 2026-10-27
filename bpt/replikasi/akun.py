"""Accounts per mode and two-factor sign-in for the hybrid cloud/on-prem split (design: docs/superpowers/specs/
2026-10-23-bpt-onprem-cloud-design.md, §7.1 and T27). Why this module exists:

Pertamina's people (Pertamina, Pertamina MOR, Admin Pertamina) have accounts only on the on-prem copy, and the BPT
owners and operators (Pemilik BPT, BPT User, Paket Max) only on the cloud. On the cloud nobody at Pertamina may hold
an account (their credentials would sit on a server Pertamina does not run); on the copy nobody else may (the copy
is Pertamina's, read-only, and has no BPT companies).

`terlarang` is the one rule. It is enforced at four places so that no single bypass opens it:
- `cek_user` (User validate, after Frappe has applied the Role Profiles) and `cek_peran_baru` (a Has Role row
  inserted on its own) refuse to save the role;
- `cek_login` (on_session_creation) refuses a sign-in of a user who holds one anyway (a role written with SQL, or
  held before the mode was set). That covers password, OTP, OAuth, social, LDAP and key-link logins: every one ends
  in `LoginManager.make_session`;
- `tolak_sesi` (before_request) ends a session that was already open when the user became forbidden (the mode was
  set later). A token request is not a session: `auth.saring_token` already lets only admins and the replication
  user in by token.
Administrator and Guest are never refused: Administrator holds every role, so a naive role check would lock it out.
Roles are read from the user's own Has Role rows, never from `frappe.get_roles`.

On the copy `pastikan` also turns on 2FA (OTP app) for every user: Role.two_factor_auth on the three copy roles,
System Manager and the automatic role "All" (Frappe's `two_factor_is_enabled_for_` counts it for every user, Website
Users included; there are none on a copy, sign-up is off). Administrator is exempt by Frappe: nobody should use it
day to day on a copy. Frappe's sign-in has side doors that skip the OTP (a password reset key, login by e-mailed
key, social/OAuth/LDAP, impersonation, a role flag or an IP bypass that turns 2FA off), so on the copy `cek_login`
refuses EVERY user but Administrator unless the session comes from the one request that proves the OTP: the POST of
/api/method/login with a verified OTP (it reached post_login with 2FA on for the user; `login()` stops before that
unless the OTP was verified; no method check). A refused reset-key `update_password` has already committed the new
password (Session.start commits before this hook), so `cek_login` clears the reset key (no reuse) and the user signs
in again, with the OTP. When `pastikan` turns 2FA on, every session of a user but Administrator ends: a session
opened by password before that has no OTP behind it. `force_user_to_reset_password` stays 0 there: Frappe checks password age BEFORE 2FA and answers
with a reset key whose `update_password` signs in without an OTP. Other modes keep their 2FA settings.
Pastikan also creates the role Admin Pertamina, which Task 10's screen needs, and lets it read the copy's archive
and status (never Status Replikasi for Pertamina or Pertamina MOR).
"""

import frappe

from bpt import peran, replikasi
from bpt.replikasi import mode

ADMIN = "Admin Pertamina"
PERAN_SALINAN = (peran.PERTAMINA, peran.PERTAMINA_MOR, ADMIN)
PERAN_CLOUD = (peran.PEMILIK, peran.OPERATOR, peran.MAX)
SYSMAN = "System Manager"
SEMUA = "All"  # the automatic role of every user, Website Users too: its flag turns 2FA on for everyone
PERLU_2FA = (*PERAN_SALINAN, SYSMAN, SEMUA)  # the roles whose 2FA flag the copy turns on
TOLAK = "Peran ini tidak dipakai di server ini."
GENERIK = "Invalid login credentials"  # Frappe's own wording: a refused sign-in is no oracle for the password
BEBAS = ("Administrator", "Guest", "")
# what the copy's System Settings must say; the roles in PERLU_2FA get Role.two_factor_auth = 1
DUA_FAKTOR = {
	"enable_two_factor_auth": 1,
	"two_factor_method": "OTP App",
	"bypass_2fa_for_retricted_ip_users": 0,
	"force_user_to_reset_password": 0,
	"otp_issuer_name": "PERTA PAS",
}
BACA_ADMIN = ("Arsip Replikasi", "Status Replikasi")


def terlarang(roles) -> set[str]:
	"""The roles that may not exist on this server: the copy's on the cloud, the cloud's on the copy, none in
	standalone. An unknown mode fails closed: every role of either side is refused."""
	roles = set(roles or ())
	if mode() == "tunggal":
		return set()
	if mode() == "sumber":
		return roles & set(PERAN_SALINAN)
	if mode() == "salinan":
		return roles & set(PERAN_CLOUD)
	return roles & {*PERAN_SALINAN, *PERAN_CLOUD}


def peran_user(user: str) -> set[str]:
	"""A user's own Has Role rows, read from the database (not the cache, not the automatic roles)."""
	return set(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role"))


def user_terlarang(user: str) -> set[str]:
	"""The forbidden roles a user holds in the database. Free in standalone mode, and for Administrator and Guest."""
	if mode() == "tunggal" or user in BEBAS:
		return set()
	return terlarang(peran_user(user))


def cek_user(doc, method=None):
	"""doc_events User `validate` and `on_update` (`ignore_validate` skips the first). `validate` runs after the
	controller's, which has already turned Role Profiles into roles, so `doc.roles` is the final list."""
	if doc.name in BEBAS or terlarang(r.role for r in doc.get("roles") or []) == set():
		return
	frappe.throw(TOLAK, frappe.ValidationError)


def cek_peran_baru(doc, method=None):
	"""doc_events Has Role `before_insert` and `validate`: a role row inserted on its own (frappe.client.insert,
	a script) does not pass User.validate."""
	if doc.get("parenttype") != "User" or doc.get("parent") in BEBAS:
		return
	if terlarang([doc.get("role")]):
		frappe.throw(TOLAK, frappe.ValidationError)


def _tolak_user(user: str, jenis: str, peran_ini: set, alasan: str = "akun-mode"):
	"""Audit (one line per user per minute: a forbidden user can retry in a loop) and end its session if it has one.
	The real reason goes to the audit log only."""
	info = {"hasil": f"tolak:{alasan}", "user": user, "peran": sorted(peran_ini), "mode": mode()}
	if getattr(frappe.local, "request", None):
		info["path"] = replikasi.jalur()
	replikasi.audit_terbatas(jenis, user, **info)
	sid = frappe.session.sid
	# only a real Sessions row (a token login leaves sid = the user, and the check's set_user does too); `exists`
	# on Sessions always answers None, so count
	if (
		frappe.session.user == user
		and sid
		and sid != "Guest"
		and frappe.db.count("Sessions", {"sid": sid, "user": user})
	):
		from frappe.sessions import delete_session

		delete_session(sid, user=user, reason="Peran tidak dipakai di server ini")


def _gagal():
	"""Refuse a sign-in with Frappe's own invalid-login answer, like `LoginManager.fail`."""
	frappe.local.response["message"] = GENERIK
	raise frappe.AuthenticationError


def _otp_lolos(user: str) -> bool:
	"""True when this session comes from /api/method/login with a verified OTP: the only request on which
	`LoginManager` runs `login()`, with 2FA on for the user. `login()` then stops unless the OTP was verified
	(without an OTP it returns before post_login), so reaching `make_session` proves it. Reset keys, e-mailed login
	keys, social/OAuth/LDAP, impersonation and invitations call `post_login`/`login_as` from other paths and never
	pass; form fields can't spoof the path."""
	from frappe.twofactor import should_run_2fa

	req = getattr(frappe.local, "request", None)
	if not req or req.path != "/api/method/login":
		return False
	if not (frappe.form_dict.get("otp") and frappe.form_dict.get("tmp_id")):
		return False
	return bool(should_run_2fa(user))


def _hapus_kunci(user: str):
	"""A refused reset-key `update_password` has already changed the password; its key must not be reusable."""
	if frappe.db.get_value("User", user, "reset_password_key"):
		frappe.db.set_value("User", user, "reset_password_key", "", update_modified=False)
		frappe.db.commit()


def cek_login(login_manager=None, *args, **kwargs):
	"""on_session_creation: a sign-in of a user who holds a forbidden role makes no session. Password, OTP, OAuth and
	social logins all reach `make_session`, so this is the one place for all of them. On the copy every user but
	Administrator also needs the verified-OTP request (`_otp_lolos`), whatever Frappe's own settings say now. The
	answer is Frappe's generic one, the reason only in the audit log. A refusal clears the user's reset key and
	commits that (the request's rollback would undo it; Session.start has already committed the new password)."""
	user = getattr(login_manager, "user", None) or ""
	if user in BEBAS or mode() == "tunggal":
		return
	peran_ini = peran_user(user)
	ini = terlarang(peran_ini)
	if ini:
		_tolak_user(user, "akun-login", ini)
		_hapus_kunci(user)
		_gagal()
	if mode() == "salinan" and not _otp_lolos(user):
		_tolak_user(user, "akun-2fa", set(), "akun-2fa")
		_hapus_kunci(user)
		_gagal()


def tolak_sesi(*args, **kwargs):
	"""before_request: a session that was open before its user became forbidden (the mode was set later, or a role
	was written with SQL) ends at its next request. A token request is Guest here and is limited by
	`auth.saring_token`."""
	if mode() == "tunggal" or not getattr(frappe.local, "request", None):
		return
	user = frappe.session.user
	ini = user_terlarang(user)
	if ini:
		_tolak_user(user, "akun-sesi", ini)
		frappe.throw(TOLAK, frappe.AuthenticationError)


def _peran_ada(nama: str):
	if not frappe.db.exists("Role", nama):
		frappe.get_doc({"doctype": "Role", "role_name": nama, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def pastikan():
	"""Called by `setup.ensure_setup` right after `pastikan_mode`. Every mode: the role Admin Pertamina exists and
	reads the copy's archive and status. On the copy also: 2FA by OTP app for every user (`PERLU_2FA`), and when
	that changes anything every session of a user but Administrator ends. Idempotent; the other modes' 2FA settings
	are never touched (P5 turns 2FA on for owners on the cloud)."""
	from frappe.permissions import add_permission

	_peran_ada(ADMIN)
	for dt in BACA_ADMIN:
		if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": ADMIN, "permlevel": 0}):
			add_permission(dt, ADMIN)  # copies the DocType's own permissions into Custom DocPerm first
			frappe.clear_cache(doctype=dt)
		# read only: add_permission leaves export on (and Frappe may default print/email/report/share on)
		hak = {
			"export": 0,
			"print": 0,
			"email": 0,
			"report": 0,
			"share": 0,
			"write": 0,
			"create": 0,
			"delete": 0,
		}
		for nama in frappe.get_all("Custom DocPerm", {"parent": dt, "role": ADMIN}, pluck="name"):
			if any(frappe.db.get_value("Custom DocPerm", nama, k) for k in hak):
				frappe.db.set_value("Custom DocPerm", nama, hak)
				frappe.clear_cache(doctype=dt)
	if mode() != "salinan":
		return
	berubah = False
	for kunci, nilai in DUA_FAKTOR.items():
		if frappe.db.get_single_value("System Settings", kunci) != nilai:
			frappe.db.set_single_value("System Settings", kunci, nilai)
			berubah = True
	for nama in PERLU_2FA:
		_peran_ada(nama)
		if not frappe.db.get_value("Role", nama, "two_factor_auth"):
			frappe.db.set_value("Role", nama, "two_factor_auth", 1)
			berubah = True
	if berubah:
		frappe.clear_cache()
		_akhiri_sesi()


def _akhiri_sesi(pengguna=None):
	"""End the sessions of `pengguna` (default: everyone but Administrator and Guest): one opened by password before
	the copy had 2FA has no OTP behind it. No commit (migrate commits); the cached copies go with the rows."""
	if pengguna:
		sid = frappe.db.sql_list("select sid from `tabSessions` where user in %s", [tuple(pengguna)])
	else:
		sid = frappe.db.sql_list("select sid from `tabSessions` where user not in ('Administrator', 'Guest')")
	for x in sid:
		frappe.db.sql("delete from `tabSessions` where sid = %s", [x])
		frappe.cache.hdel("session", x)


AKUN_UJI = tuple(f"cek-akun-{x}@contoh.invalid" for x in "abcdefgh")
PROFIL_UJI = "Cek Akun Profil"
SQL_PERAN = (
	"insert into `tabHas Role` (name, parent, parenttype, parentfield, role, creation, modified) "
	"values (%s, %s, 'User', 'roles', %s, now(), now())"
)


def _user_uji(email: str, *roles: str, **lain):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True, ignore_permissions=True)
	return frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "Cek Akun",
			"send_welcome_email": 0,
			"roles": [{"role": r} for r in roles],
			**lain,
		}
	).insert(ignore_permissions=True)


def _peran_sql(user: str, role: str):
	"""A role written with SQL: it skips every doc_events hook."""
	frappe.db.sql(SQL_PERAN, (frappe.generate_hash(length=10), user, role))


def _ditolak(fn, jenis=frappe.ValidationError, teks: str | None = TOLAK, login: bool = False) -> bool:
	"""True when `fn` raises `jenis` with the expected text (None: any text). A refused sign-in (`login`) must carry
	only Frappe's generic answer, never the real reason."""
	try:
		fn()
	except jenis as e:
		pesan = frappe.local.response.get("message")
		frappe.clear_messages()
		if login:
			assert pesan == GENERIK and TOLAK not in str(e), (
				f"a sign-in refusal said {pesan!r}, not the generic text"
			)
		elif teks:
			assert teks in str(e), f"the refusal said {str(e)!r}, not {teks!r}"
		return True
	return False


def _pengaturan() -> dict:
	return {k: frappe.db.get_single_value("System Settings", k) for k in DUA_FAKTOR}


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.akun._check`. Part 1 is rolled back (the rule,
	the hooks, the demo users, 2FA); part 2 drives real sign-ins through Frappe's WSGI app and COMMITS (a request
	opens its own connection), so it runs only on a standalone site (real config) with an empty Log Replikasi, and
	puts everything back in `finally` (throwaway users and their sessions and 2FA secrets, the System Settings and
	Role 2FA flags it switched on to act as a copy). Run `clear-cache` after editing hooks.py: a stale cache fails
	the first asserts."""
	from bpt import setup
	from bpt.replikasi import konfig_uji

	assert (frappe.conf.get("bpt_mode") or "tunggal") == "tunggal" and not frappe.db.count("Log Replikasi"), (
		"Log Replikasi has rows or the site is not tunggal: look before running the check"
	)
	hooks = frappe.get_hooks()
	assert "bpt.replikasi.akun.cek_login" in hooks.get("on_session_creation", []), (
		"on_session_creation lacks akun.cek_login: edit hooks.py, restart bench start, then clear-cache"
	)
	assert "bpt.replikasi.akun.tolak_sesi" in hooks.get("before_request", []), (
		"before_request lacks tolak_sesi"
	)
	for ev in ("validate", "on_update"):
		assert "bpt.replikasi.akun.cek_user" in (hooks["doc_events"].get("User", {}).get(ev) or []), (
			f"doc_events User {ev} lacks akun.cek_user"
		)
	for ev in ("before_insert", "validate"):
		assert "bpt.replikasi.akun.cek_peran_baru" in (hooks["doc_events"].get("Has Role", {}).get(ev) or [])
	assert "bpt.replikasi.auth.saring_token" in hooks.get("auth_hooks", [])

	tabel = ("User", "Has Role", "Role", "Custom DocPerm", "Sessions", "Role Profile", "Log Replikasi")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	awal = _pengaturan()
	role2fa = frappe.db.count("Role", {"two_factor_auth": 1})
	semua = {*PERAN_SALINAN, *PERAN_CLOUD}
	lama_user = frappe.session.user
	lama_req, lama_form = getattr(frappe.local, "request", None), frappe.local.form_dict
	frappe.set_user("Administrator")
	try:
		# the rule: standalone allows everything, each mode refuses the other's roles, an unknown mode both
		assert terlarang(semua) == set()
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang(semua) == set(PERAN_SALINAN)
		with konfig_uji(bpt_mode="salinan"):
			assert terlarang(semua) == set(PERAN_CLOUD)
		with konfig_uji(bpt_mode="sumbr"):
			assert terlarang(semua) == semua, "an unknown mode must fail closed"
		pastikan()
		assert frappe.db.exists("Role", ADMIN) and frappe.db.get_value("Role", ADMIN, "desk_access") == 1
		for dt in BACA_ADMIN:
			assert frappe.db.exists("Custom DocPerm", {"parent": dt, "role": ADMIN, "read": 1}), dt
			assert frappe.db.exists("Custom DocPerm", {"parent": dt, "role": SYSMAN, "read": 1}), (
				f"{dt} lost System Manager's read"
			)
			for hak in ("export", "print", "email", "report", "share", "write", "create", "delete"):
				assert not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": ADMIN, hak: 1}), (
					f"Admin Pertamina may {hak} {dt}: read only"
				)
		for dt in ("Status Replikasi", "Arsip Replikasi"):
			assert not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": peran.PERTAMINA}), dt
			assert not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": peran.PERTAMINA_MOR}), dt
		assert _pengaturan() == awal, "pastikan changed 2FA on a standalone site"
		with konfig_uji(bpt_mode="sumber"):
			pastikan()
			assert _pengaturan() == awal, "pastikan changed 2FA on the cloud"

		# the cloud: a Pertamina account can't be saved (by User, by Role Profile, by a Has Role row alone)
		with konfig_uji(bpt_mode="sumber"):
			for r in PERAN_SALINAN:
				assert _ditolak(lambda r=r: _user_uji(AKUN_UJI[0], r)), f"a {r} user was saved on the cloud"
			assert not frappe.db.exists("User", AKUN_UJI[0])
			profil = frappe.get_doc(
				{"doctype": "Role Profile", "role_profile": PROFIL_UJI, "roles": [{"role": peran.PERTAMINA}]}
			).insert(ignore_permissions=True)
			profil.unlock()  # its on_update queues an action that locks the row; the rollback would leave the lock
			assert _ditolak(lambda: _user_uji(AKUN_UJI[0], role_profiles=[{"role_profile": PROFIL_UJI}])), (
				"a Role Profile with a Pertamina role got through on the cloud"
			)
			assert not frappe.db.exists("User", AKUN_UJI[0])
			pemilik = _user_uji(AKUN_UJI[0], peran.PEMILIK)  # owners are the cloud's own
			assert pemilik.name == AKUN_UJI[0]
			assert _ditolak(lambda: pemilik.add_roles(peran.PERTAMINA_MOR)), "add_roles gave a forbidden role"
			pemilik.reload()
			assert peran.PERTAMINA_MOR not in {r.role for r in pemilik.roles}
			# ignore_validate skips validate: on_update still refuses (a request rolls the write back; here a savepoint)
			frappe.db.savepoint("akun_uji")
			pemilik.append("roles", {"role": peran.PERTAMINA})
			pemilik.flags.ignore_validate = True
			assert _ditolak(pemilik.save), "a save with ignore_validate gave a forbidden role"
			frappe.db.rollback(save_point="akun_uji")
			pemilik.reload()
			assert peran.PERTAMINA not in {r.role for r in pemilik.roles}
			assert _ditolak(
				lambda: frappe.get_doc(
					{
						"doctype": "Has Role",
						"parent": pemilik.name,
						"parenttype": "User",
						"parentfield": "roles",
						"role": ADMIN,
					}
				).insert(ignore_permissions=True)
			), "a Has Role row inserted alone got through"
			# a role written with SQL (or held before the mode was set): login and open sessions stop
			_peran_sql(pemilik.name, peran.PERTAMINA)
			lm = frappe._dict(user=pemilik.name)
			assert _ditolak(lambda: cek_login(lm), frappe.AuthenticationError, login=True), (
				"cek_login let a Pertamina user in"
			)
			frappe.set_user(pemilik.name)
			frappe.local.request = frappe._dict(path="/app")
			try:
				assert _ditolak(tolak_sesi, frappe.AuthenticationError), "tolak_sesi let a Pertamina user on"
			finally:
				frappe.local.request = None
				frappe.set_user("Administrator")
			frappe.db.sql(
				"delete from `tabHas Role` where parent = %s and role = %s", (pemilik.name, peran.PERTAMINA)
			)
			cek_login(lm)  # owner on the cloud: fine
			# Administrator and Guest are never refused, whatever Has Role says
			for nama in ("Administrator", "Guest"):
				cek_login(frappe._dict(user=nama))
				assert user_terlarang(nama) == set()
			frappe.delete_doc("User", pemilik.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Role Profile", PROFIL_UJI, force=True, ignore_permissions=True)
			# no demo Pertamina users on the cloud
			ada = {u for u in (setup.PERTAMINA_USER, setup.MOR_USER) if frappe.db.exists("User", u)}
			setup._pengguna_pertamina()
			assert {
				u for u in (setup.PERTAMINA_USER, setup.MOR_USER) if frappe.db.exists("User", u)
			} == ada, "seeded Pertamina demo users on the cloud"

		# the copy: a Pemilik BPT can't be saved, Pertamina MOR can, 2FA is on for Pertamina's roles and the admin's
		with konfig_uji(bpt_mode="salinan"):
			for r in PERAN_CLOUD:
				assert _ditolak(lambda r=r: _user_uji(AKUN_UJI[0], r)), f"a {r} user was saved on the copy"
			assert not frappe.db.exists("User", AKUN_UJI[0])
			mor = _user_uji(AKUN_UJI[0], peran.PERTAMINA_MOR)
			assert mor.name == AKUN_UJI[0]
			assert _ditolak(lambda: mor.add_roles(peran.PEMILIK)), "add_roles gave Pemilik BPT on the copy"
			sysman = _user_uji(AKUN_UJI[1], SYSMAN)
			stok = _user_uji(AKUN_UJI[2], "Stock User")  # a desk user with no Pertamina role at all
			lm = frappe._dict(user=mor.name)
			_peran_sql(mor.name, peran.PEMILIK)
			assert _ditolak(lambda: cek_login(lm), frappe.AuthenticationError, login=True), (
				"an owner signed in on the copy"
			)
			frappe.db.sql(
				"delete from `tabHas Role` where parent = %s and role = %s", (mor.name, peran.PEMILIK)
			)
			from frappe.twofactor import two_factor_is_enabled_for_

			assert not two_factor_is_enabled_for_(mor.name), "2FA is on before pastikan"
			# pastikan ends the sessions opened before 2FA existed, once (a recorder stands in: a real call would
			# also drop the developer's own session from the cache)
			import bpt.replikasi.akun as modul

			asli, dipanggil = modul._akhiri_sesi, []
			modul._akhiri_sesi = lambda *a, **k: dipanggil.append(1)
			try:
				pastikan()
				assert dipanggil == [1], "pastikan did not end the old sessions when it turned 2FA on"
				pastikan()
				assert dipanggil == [1], "pastikan ended sessions again with nothing to change"
			finally:
				modul._akhiri_sesi = asli
			assert _pengaturan() == DUA_FAKTOR, _pengaturan()
			assert DUA_FAKTOR["force_user_to_reset_password"] == 0, "a reset key would sign in without an OTP"
			frappe.clear_cache()
			for r in PERLU_2FA:
				assert frappe.db.get_value("Role", r, "two_factor_auth") == 1, r
			assert two_factor_is_enabled_for_(mor.name), "2FA is off for a Pertamina MOR user after pastikan"
			assert two_factor_is_enabled_for_(sysman.name), "2FA is off for a System Manager on the copy"
			assert two_factor_is_enabled_for_(stok.name), "2FA is off for an ordinary desk user on the copy"
			assert not two_factor_is_enabled_for_("Administrator")
			assert frappe.db.get_value("Role", peran.PEMILIK, "two_factor_auth") in (0, None), (
				"2FA turned on for owners on the copy"
			)
			pastikan()  # idempotent
			assert _pengaturan() == DUA_FAKTOR
			# the sign-in itself: only the request that verified an OTP may make a session of a 2FA user
			for u in (mor, sysman, stok):
				frappe.local.request, frappe.local.form_dict = None, frappe._dict()
				assert _ditolak(
					lambda u=u: cek_login(frappe._dict(user=u.name)), frappe.AuthenticationError, login=True
				), f"{u.name} signed in on the copy with no request"
				frappe.local.request = frappe._dict(path="/api/method/login")
				frappe.local.form_dict = frappe._dict(usr=u.name, pwd="x")  # a password alone
				assert _ditolak(
					lambda u=u: cek_login(frappe._dict(user=u.name)), frappe.AuthenticationError, login=True
				), f"{u.name} signed in with a password only"
				for jalan in (
					"/api/method/frappe.core.doctype.user.user.update_password",
					"/api/method/login/x",
				):
					frappe.local.request = frappe._dict(
						path=jalan
					)  # a reset key, impersonation, social login...
					frappe.local.form_dict = frappe._dict(
						otp="123456", tmp_id="abc"
					)  # fields can't fake the path
					assert _ditolak(
						lambda u=u: cek_login(frappe._dict(user=u.name)),
						frappe.AuthenticationError,
						login=True,
					), f"{u.name} signed in by {jalan}"
				frappe.local.request = frappe._dict(path="/api/method/login")
				frappe.local.form_dict = frappe._dict(otp="123456", tmp_id="abc")
				cek_login(frappe._dict(user=u.name))  # the OTP request: fine
				# 2FA turned off by hand (role flag): fail closed
				for r in (*(x.role for x in u.roles), SEMUA):
					frappe.db.set_value("Role", r, "two_factor_auth", 0)
				assert not two_factor_is_enabled_for_(u.name)
				assert _ditolak(
					lambda u=u: cek_login(frappe._dict(user=u.name)), frappe.AuthenticationError, login=True
				), f"{u.name} signed in with 2FA off for its role"
				for r in (*(x.role for x in u.roles), SEMUA):
					frappe.db.set_value("Role", r, "two_factor_auth", 1)
			cek_login(frappe._dict(user="Administrator"))  # exempt by Frappe, never refused
			frappe.local.request, frappe.local.form_dict = None, frappe._dict()
			# seed_demo refuses on a copy before it creates any user
			n_user = frappe.db.count("User")
			assert _ditolak(setup.seed_demo, teks=None), "seed_demo ran on a copy"
			assert frappe.db.count("User") == n_user
			setup._login_demo()  # no demo user on the copy at all
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_cache()  # the rolled-back settings may still sit in the cache
		frappe.local.request, frappe.local.form_dict = lama_req, lama_form
		frappe.set_user(lama_user)
	nanti = {t: frappe.db.count(t) for t in tabel}
	assert nanti == sebelum, f"part 1 left rows behind: {sebelum} -> {nanti}"
	assert _pengaturan() == awal, "System Settings 2FA changed"
	assert frappe.db.count("Role", {"two_factor_auth": 1}) == role2fa, "a role's 2FA flag stayed on"

	_check_http()
	assert _pengaturan() == awal, "System Settings 2FA changed"
	assert frappe.db.count("Role", {"two_factor_auth": 1}) == role2fa, "a role's 2FA flag stayed on"
	for t in ("User", "Has Role", "Role", "Custom DocPerm", "Sessions"):
		assert frappe.db.count(t) == sebelum[t], f"part 2 left rows in {t}"
	assert not frappe.db.exists("DefaultValue", {"parent": "__2fa", "defkey": ("like", "cek-akun-%")}), (
		"part 2 left 2FA secrets behind"
	)
	assert not frappe.db.exists("File", {"attached_to_name": ("like", "cek-akun-%")}), "a QR image stayed"
	return f"ok, rows before == after: {sebelum}"


def _check_http():
	"""Part 2, commits: real requests through the WSGI app.
	1. A throwaway user signs in on a standalone site (control), then the mode flips in this process only
	   (`konfig_uji`): the same password gets no session (cloud: Pertamina; copy: owner; unknown mode: both), the
	   answer is the one a wrong password gets, and an open session ends.
	2. On a copy (System Settings and role flags switched on as `pastikan` does, restored in `finally`): a
	   password alone, a reset key and a role with 2FA off make no session; the OTP sign-in works for a Pertamina
	   user and for a System Manager (no lockout).
	3. On the cloud: a System Manager with a Pertamina role written by SQL loses its API token."""
	import frappe.app
	import pyotp
	from frappe.twofactor import get_otpsecret_for_, set_default
	from frappe.utils import now_datetime
	from frappe.utils.data import sha256_hash
	from frappe.utils.password import update_password
	from werkzeug.test import Client

	from bpt.replikasi import konfig_uji
	from bpt.utils import relax_snapshot_isolation

	app, site = frappe.app.application, frappe.local.site

	jar: dict = {}

	def minta(path, data=None, sid=None, auth=None, method="POST"):
		"""One request; (status, new sid cookie or None, JSON body)."""
		env = {"HTTP_HOST": site, "HTTP_X_FORWARDED_FOR": "127.0.0.1"}
		if auth:
			env["HTTP_AUTHORIZATION"] = auth
		# the cookie jar of the client that signed in carries the session (a bare Cookie header is not read in-process)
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
		return (
			resp.status_code,
			(baru if baru not in ("Guest", "") else None),
			isi if isinstance(isi, dict) else {},
		)

	def segar():
		frappe.db.rollback()  # a fresh snapshot: the requests wrote through their own connections
		relax_snapshot_isolation()

	def halaman(sid):
		return minta("/api/method/frappe.auth.get_logged_user", sid=sid, method="GET")[0]

	def masuk(email, pw):
		return minta("/api/method/login", {"usr": email, "pwd": pw})

	def masuk_otp(email, pw):
		"""Both steps of a 2FA sign-in; (status, sid, body) of the second."""
		code, _, isi = masuk(email, pw)
		tmp = isi.get("tmp_id")
		assert code == 200 and tmp, f"step 1 of the 2FA sign-in of {email}: {code} {str(isi)[:200]}"
		segar()
		otp = pyotp.TOTP(get_otpsecret_for_(email)).now()
		return minta("/api/method/login", {"otp": otp, "tmp_id": tmp})

	def sesi_ada(email):
		segar()
		return frappe.db.count("Sessions", {"user": email})

	frappe.set_user("Administrator")
	relax_snapshot_isolation()  # this connection already holds a snapshot while the requests write to the same rows
	pw = frappe.generate_hash(length=24) + "aA1!"
	a, b, c, d, e, f, g, h = AKUN_UJI
	flag_awal = {r: frappe.db.get_value("Role", r, "two_factor_auth") for r in PERLU_2FA}
	setelan_awal = _pengaturan()
	try:
		# 1. the mode refuses the other mode's roles at sign-in, the same way a wrong password does
		kasus = ((a, peran.PERTAMINA, "sumber"), (b, peran.PEMILIK, "salinan"), (a, peran.PERTAMINA, "sumbr"))
		for email, role, mode_uji in kasus:
			segar()
			_user_uji(email, role)
			update_password(email, pw)
			frappe.db.commit()
			# control: on a standalone site the same sign-in works, so the refusal below is the mode's
			code, sid, _ = masuk(email, pw)
			assert code == 200 and sid, f"control sign-in of {email}: {code} {sid}"
			assert sesi_ada(email) and halaman(sid) != 401, (
				f"control: the session of {email} works on a standalone site (mode {mode_uji}): {sesi_ada(email)} {sid}"
			)
			with konfig_uji(bpt_mode=mode_uji):
				# an open session ends at its next request, and its Sessions row is gone
				kode_sesi = halaman(sid)
				assert kode_sesi == 401, (
					f"a forbidden user's open session went on (mode {mode_uji}): {kode_sesi}"
				)
				assert not sesi_ada(email), "the session row stayed"
				# a new sign-in makes no session, and says what a wrong password says
				code, sid2, isi = masuk(email, pw)
				assert code in (401, 403) and not sid2, f"{email} signed in on mode {mode_uji}: {code} {sid2}"
				assert not sesi_ada(email), "a forbidden sign-in left a session"
				_, _, salah = masuk(email, "salah-" + pw)
				assert isi.get("message") == salah.get("message") == GENERIK, (
					f"the refusal is an oracle: {isi.get('message')!r} vs {salah.get('message')!r}"
				)

		# 2. a copy: the OTP is the only way in for every user but Administrator
		import bpt.replikasi.akun as modul

		segar()
		for email, role in (
			(c, peran.PERTAMINA),
			(d, SYSMAN),
			(f, "Stock User"),
			(g, peran.PERTAMINA),
			(h, peran.PERTAMINA),
		):
			_user_uji(email, role)
			update_password(email, pw)
			# enrolled: step 1 sends no QR e-mail (a copy has no outgoing mail)
			set_default(f"{email}_otplogin", 1)
		frappe.db.set_value("User", c, "last_password_reset_date", "2000-01-01", update_modified=False)
		frappe.db.commit()
		# sessions opened by password before the copy had 2FA (a standalone site here): pastikan ends them
		for email in (c, d):
			code, sid, _ = masuk(email, pw)
			assert sid and sesi_ada(email), f"control: a password session of {email} before 2FA: {code}"
		asli = (
			modul._akhiri_sesi
		)  # only the throwaway users: a real call would end the developer's session too
		modul._akhiri_sesi = lambda pengguna=None: asli(AKUN_UJI)
		try:
			with konfig_uji(bpt_mode="salinan"):
				pastikan()
		finally:
			modul._akhiri_sesi = asli
		frappe.db.commit()
		frappe.clear_cache()
		assert not sesi_ada(c) and not sesi_ada(d), "pastikan left the sessions opened before 2FA"
		with konfig_uji(bpt_mode="salinan"):
			# an old password does not turn into a reset key that signs in without the OTP
			code, sid, isi = masuk(c, pw)
			assert code == 200 and not sid and isi.get("tmp_id"), (
				f"password only: {code} {sid} {str(isi)[:200]}"
			)
			assert not isi.get("redirect_to") and "Reset" not in str(isi.get("message")), isi
			assert not sesi_ada(c)
			# the OTP sign-in works for an ordinary desk user too (Role All carries the flag): no lockout
			for email in (c, d, f):
				code, sid, isi = masuk_otp(email, pw)
				assert code == 200 and sid, f"OTP sign-in of {email} on the copy: {code} {str(isi)[:200]}"
				assert halaman(sid) == 200, f"{email}'s OTP session was refused"
			# a reset key (Frappe's update_password signs in with no OTP): control on a standalone site, then the
			# copy. The refused call has already committed the new password (Session.start commits before the
			# hook): no session, the key cleared, so a second use is refused too
			for mode_uji in ("tunggal", "salinan"):
				segar()
				frappe.db.delete("Sessions", {"user": g})
				kunci = frappe.generate_hash(length=32)
				frappe.db.set_value(
					"User",
					g,
					{
						"reset_password_key": sha256_hash(kunci),
						"last_reset_password_key_generated_on": now_datetime(),
					},
					update_modified=False,
				)
				frappe.db.commit()
				with konfig_uji(bpt_mode=mode_uji):
					url = "/api/method/frappe.core.doctype.user.user.update_password"
					code, sid, isi = minta(url, {"new_password": pw + "x", "key": kunci})
					if mode_uji == "salinan":
						segar()
						assert not frappe.db.get_value("User", g, "reset_password_key"), (
							"the reset key stayed"
						)
						code2, sid2, _ = minta(url, {"new_password": pw + "y", "key": kunci})
						assert code2 == 410 and not sid2, (
							f"a refused reset key was usable again: {code2} {sid2}"
						)
				if mode_uji == "tunggal":
					assert sid, (
						f"control: a reset key makes a session on a standalone site: {code} {str(isi)[:200]}"
					)
				else:
					assert not sid and not sesi_ada(g), f"a reset key signed in on the copy: {code} {sid}"
					assert code in (401, 403), code
			# the e-mailed one-time login link (login_as, no OTP): control standalone, then the copy
			for mode_uji in ("tunggal", "salinan"):
				segar()
				frappe.db.delete("Sessions", {"user": h})
				frappe.db.commit()
				kunci = frappe.generate_hash(length=32)
				frappe.cache.set_value(f"one_time_login_key:{kunci}", h, expires_in_sec=300)
				with konfig_uji(bpt_mode=mode_uji):
					code, sid, isi = minta(
						f"/api/method/frappe.www.login.login_via_key?key={kunci}", method="GET"
					)
				frappe.cache.delete_value(f"one_time_login_key:{kunci}")
				if mode_uji == "tunggal":
					assert sid, (
						f"control: login_via_key makes a session on a standalone site: {code} {str(isi)[:200]}"
					)
				else:
					assert not sid and not sesi_ada(h), f"login_via_key signed in on the copy: {code} {sid}"
			# 2FA turned off by hand (every flag the user's roles carry): a password alone must not sign in
			for email, roles in ((c, (peran.PERTAMINA, SEMUA)), (d, (SYSMAN, SEMUA)), (f, (SEMUA,))):
				segar()
				frappe.db.delete("Sessions", {"user": email})  # the OTP sessions above
				for r in roles:
					frappe.db.set_value("Role", r, "two_factor_auth", 0)
				frappe.db.commit()
				frappe.clear_cache()
				code, sid, isi = masuk(email, pw)
				assert not sid and not sesi_ada(email), f"{email} signed in with 2FA off: {code} {sid}"
				segar()
				for r in roles:
					frappe.db.set_value("Role", r, "two_factor_auth", 1)
				frappe.db.commit()
				frappe.clear_cache()
			# replays against the 2FA login: only the right code from this password step makes a session
			segar()
			frappe.db.delete("Sessions", {"user": h})
			frappe.db.commit()
			code, _, isi = masuk(h, pw)
			tmp = isi.get("tmp_id")
			assert code == 200 and tmp, f"step 1 for the replays: {code} {str(isi)[:200]}"
			segar()
			bagus = pyotp.TOTP(get_otpsecret_for_(h)).now()
			# a right code and tmp_id on a path that is not /api/method/login (v2)
			code, sid, _ = minta("/api/v2/method/login", {"usr": h, "pwd": pw, "otp": bagus, "tmp_id": tmp})
			assert not sid and not sesi_ada(h), f"/api/v2/method/login signed in: {code} {sid}"
			# the password with a made-up code and tmp_id
			code, sid, _ = minta(
				"/api/method/login", {"usr": h, "pwd": pw, "otp": "123456", "tmp_id": "abcdefgh"}
			)
			assert not sid and not sesi_ada(h), f"a made-up OTP signed in: {code} {sid}"
			# the right tmp_id with a wrong code (last: it counts as a failed attempt)
			salah = f"{(int(bagus) + 1) % 1000000:06d}"
			code, sid, _ = minta("/api/method/login", {"otp": salah, "tmp_id": tmp})
			assert not sid and not sesi_ada(h), f"a wrong OTP signed in: {code} {sid}"

		# 3. the cloud: a System Manager with a Pertamina role written by SQL has no token
		segar()
		key, secret = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
		_user_uji(e, SYSMAN, api_key=key, api_secret=secret)
		frappe.db.commit()
		auth = f"token {key}:{secret}"
		with konfig_uji(bpt_mode="sumber"):
			code, _, isi = minta("/api/method/frappe.auth.get_logged_user", auth=auth, method="GET")
			assert code == 200 and isi.get("message") == e, (
				f"control: an admin's token on the cloud: {code} {isi}"
			)
			segar()
			_peran_sql(e, peran.PERTAMINA)
			frappe.db.commit()
			code, _, isi = minta("/api/method/frappe.auth.get_logged_user", auth=auth, method="GET")
			assert code in (401, 403) or isi.get("exc_type") == "PermissionError", (
				f"a forbidden role kept its token: {code} {str(isi)[:200]}"
			)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		relax_snapshot_isolation()
		for r, v in flag_awal.items():
			frappe.db.set_value("Role", r, "two_factor_auth", v or 0)
		for k, v in setelan_awal.items():
			frappe.db.set_single_value("System Settings", k, v)
		for email in AKUN_UJI:
			frappe.db.delete("Sessions", {"user": email})
			frappe.db.delete("DefaultValue", {"parent": "__2fa", "defkey": ("like", f"{email}%")})
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, force=True, ignore_permissions=True)
		frappe.db.commit()
		frappe.clear_cache()
