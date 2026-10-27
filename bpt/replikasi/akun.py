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

On the copy `pastikan` also turns on 2FA (OTP app) for the three copy roles. Other modes keep their 2FA settings.
Pastikan also creates the role Admin Pertamina, which Task 10's screen needs, and lets it read the copy's archive
and status (never Status Replikasi for Pertamina or Pertamina MOR).
"""

import frappe

from bpt import peran, replikasi
from bpt.replikasi import mode

ADMIN = "Admin Pertamina"
PERAN_SALINAN = (peran.PERTAMINA, peran.PERTAMINA_MOR, ADMIN)
PERAN_CLOUD = (peran.PEMILIK, peran.OPERATOR, peran.MAX)
TOLAK = "Peran ini tidak dipakai di server ini."
BEBAS = ("Administrator", "Guest", "")
# what the copy's System Settings must say; the roles in PERAN_SALINAN get Role.two_factor_auth = 1
DUA_FAKTOR = {
	"enable_two_factor_auth": 1,
	"two_factor_method": "OTP App",
	"bypass_2fa_for_retricted_ip_users": 0,
	"force_user_to_reset_password": 90,
	"otp_issuer_name": "PERTA PAS",
}
BACA_ADMIN = ("Arsip Replikasi", "Status Replikasi")


def terlarang(roles) -> set[str]:
	"""The roles that may not exist on this server: the copy's on the cloud, the cloud's on the copy, none anywhere
	else (standalone, and an unknown mode, whose own checks fail closed elsewhere)."""
	roles = set(roles or ())
	if mode() == "sumber":
		return roles & set(PERAN_SALINAN)
	if mode() == "salinan":
		return roles & set(PERAN_CLOUD)
	return set()


def peran_user(user: str) -> set[str]:
	"""A user's own Has Role rows, read from the database (not the cache, not the automatic roles)."""
	return set(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role"))


def cek_user(doc, method=None):
	"""doc_events User `validate`. It runs after the controller's validate, which has already turned Role Profiles
	into roles, so `doc.roles` is the final list."""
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


def _tolak_user(user: str, jenis: str, peran_ini: set):
	"""Audit (one line per user per minute: a forbidden user can retry in a loop) and end its session if it has one."""
	info = {"hasil": "tolak:akun-mode", "user": user, "peran": sorted(peran_ini), "mode": mode()}
	if getattr(frappe.local, "request", None):
		info["path"] = replikasi.jalur()
	replikasi.audit_terbatas(jenis, user, **info)
	sid = frappe.session.sid
	# only a real Sessions row (a token login leaves sid = the user, and the check's set_user does too)
	if (
		frappe.session.user == user
		and sid
		and sid != "Guest"
		and frappe.db.exists("Sessions", {"sid": sid, "user": user})
	):
		from frappe.sessions import delete_session

		delete_session(sid, user=user, reason="Peran tidak dipakai di server ini")


def cek_login(login_manager=None, *args, **kwargs):
	"""on_session_creation: a sign-in of a user who holds a forbidden role makes no session. Password, OTP, OAuth and
	social logins all reach `make_session`, so this is the one place for all of them."""
	user = getattr(login_manager, "user", None) or ""
	if user in BEBAS:
		return
	ini = terlarang(peran_user(user))
	if ini:
		_tolak_user(user, "akun-login", ini)
		frappe.throw(TOLAK, frappe.AuthenticationError)


def tolak_sesi(*args, **kwargs):
	"""before_request: a session that was open before its user became forbidden (the mode was set later, or a role
	was written with SQL) ends at its next request. A token request is Guest here and is limited by
	`auth.saring_token`."""
	if mode() not in ("sumber", "salinan") or not getattr(frappe.local, "request", None):
		return
	user = frappe.session.user
	if user in BEBAS:
		return
	ini = terlarang(peran_user(user))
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
	reads the copy's archive and status. On the copy also: 2FA by OTP app on the three copy roles. Idempotent; the
	other modes' 2FA settings are never touched (P5 turns 2FA on for owners on the cloud)."""
	from frappe.permissions import add_permission

	_peran_ada(ADMIN)
	for dt in BACA_ADMIN:
		if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": ADMIN, "permlevel": 0}):
			add_permission(dt, ADMIN)  # copies the DocType's own permissions into Custom DocPerm first
			frappe.clear_cache(doctype=dt)
	if mode() != "salinan":
		return
	berubah = False
	for kunci, nilai in DUA_FAKTOR.items():
		if frappe.db.get_single_value("System Settings", kunci) != nilai:
			frappe.db.set_single_value("System Settings", kunci, nilai)
			berubah = True
	for nama in PERAN_SALINAN:
		_peran_ada(nama)
		if not frappe.db.get_value("Role", nama, "two_factor_auth"):
			frappe.db.set_value("Role", nama, "two_factor_auth", 1)
			berubah = True
	if berubah:
		frappe.clear_cache()


AKUN_UJI = ("cek-akun-a@contoh.invalid", "cek-akun-b@contoh.invalid")
PROFIL_UJI = "Cek Akun Profil"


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


def _ditolak(fn, jenis=frappe.ValidationError) -> bool:
	try:
		fn()
	except jenis:
		frappe.clear_messages()
		return True
	return False


def _pengaturan() -> dict:
	return {k: frappe.db.get_single_value("System Settings", k) for k in DUA_FAKTOR}


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.akun._check`. Part 1 is rolled back (the rule,
	the hooks, the demo users, 2FA); part 2 drives real sign-ins through Frappe's WSGI app and COMMITS (a request
	opens its own connection), so it runs only on a standalone site (real config) with an empty Log Replikasi, and
	deletes its throwaway users in `finally`. Run `clear-cache` after editing hooks.py: a stale cache fails the
	first asserts."""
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
	assert "bpt.replikasi.akun.cek_user" in (hooks["doc_events"].get("User", {}).get("validate") or []), (
		"doc_events User validate lacks akun.cek_user"
	)
	for ev in ("before_insert", "validate"):
		assert "bpt.replikasi.akun.cek_peran_baru" in (hooks["doc_events"].get("Has Role", {}).get(ev) or [])

	tabel = ("User", "Has Role", "Role", "Custom DocPerm", "Sessions", "Role Profile", "Log Replikasi")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	awal = _pengaturan()
	role2fa = frappe.db.count("Role", {"two_factor_auth": 1})
	semua = {*PERAN_SALINAN, *PERAN_CLOUD}
	lama_user = frappe.session.user
	frappe.set_user("Administrator")
	try:
		# the rule: standalone allows everything, each mode refuses the other's roles
		assert terlarang(semua) == set()
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang(semua) == set(PERAN_SALINAN)
		with konfig_uji(bpt_mode="salinan"):
			assert terlarang(semua) == set(PERAN_CLOUD)
		with konfig_uji(bpt_mode="sumbr"):
			assert terlarang(semua) == set()  # an unknown mode is refused by pastikan_mode, not here
		pastikan()
		assert frappe.db.exists("Role", ADMIN) and frappe.db.get_value("Role", ADMIN, "desk_access") == 1
		for dt in BACA_ADMIN:
			assert frappe.db.exists("Custom DocPerm", {"parent": dt, "role": ADMIN, "read": 1}), dt
			assert frappe.db.exists("Custom DocPerm", {"parent": dt, "role": "System Manager", "read": 1}), (
				f"{dt} lost System Manager's read"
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
			frappe.db.sql(
				"insert into `tabHas Role` (name, parent, parenttype, parentfield, role, creation, modified) "
				"values (%s, %s, 'User', 'roles', %s, now(), now())",
				(frappe.generate_hash(length=10), pemilik.name, peran.PERTAMINA),
			)
			lm = frappe._dict(user=pemilik.name)
			assert _ditolak(lambda: cek_login(lm), frappe.AuthenticationError), (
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
			frappe.delete_doc("User", pemilik.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Role Profile", PROFIL_UJI, force=True, ignore_permissions=True)
			# no demo Pertamina users on the cloud
			ada = {u for u in (setup.PERTAMINA_USER, setup.MOR_USER) if frappe.db.exists("User", u)}
			setup._pengguna_pertamina()
			assert {
				u for u in (setup.PERTAMINA_USER, setup.MOR_USER) if frappe.db.exists("User", u)
			} == ada, "seeded Pertamina demo users on the cloud"

		# the copy: a Pemilik BPT can't be saved, Pertamina MOR can, 2FA is on for Pertamina's roles
		with konfig_uji(bpt_mode="salinan"):
			for r in PERAN_CLOUD:
				assert _ditolak(lambda r=r: _user_uji(AKUN_UJI[0], r)), f"a {r} user was saved on the copy"
			assert not frappe.db.exists("User", AKUN_UJI[0])
			mor = _user_uji(AKUN_UJI[0], peran.PERTAMINA_MOR)
			assert mor.name == AKUN_UJI[0]
			assert _ditolak(lambda: mor.add_roles(peran.PEMILIK)), "add_roles gave Pemilik BPT on the copy"
			lm = frappe._dict(user=mor.name)
			cek_login(lm)  # a MOR user may sign in on the copy
			frappe.db.sql(
				"insert into `tabHas Role` (name, parent, parenttype, parentfield, role, creation, modified) "
				"values (%s, %s, 'User', 'roles', %s, now(), now())",
				(frappe.generate_hash(length=10), mor.name, peran.PEMILIK),
			)
			assert _ditolak(lambda: cek_login(lm), frappe.AuthenticationError), (
				"an owner signed in on the copy"
			)
			frappe.db.sql(
				"delete from `tabHas Role` where parent = %s and role = %s", (mor.name, peran.PEMILIK)
			)
			from frappe.twofactor import two_factor_is_enabled_for_

			assert not two_factor_is_enabled_for_(mor.name), "2FA is on before pastikan"
			pastikan()
			assert _pengaturan() == DUA_FAKTOR, _pengaturan()
			frappe.clear_cache()
			for r in PERAN_SALINAN:
				assert frappe.db.get_value("Role", r, "two_factor_auth") == 1, r
			assert two_factor_is_enabled_for_(mor.name), "2FA is off for a Pertamina MOR user after pastikan"
			assert not two_factor_is_enabled_for_("Administrator")
			assert frappe.db.get_value("Role", peran.PEMILIK, "two_factor_auth") in (0, None), (
				"2FA turned on for owners on the copy"
			)
			pastikan()  # idempotent
			assert _pengaturan() == DUA_FAKTOR
			setup._login_demo()  # no demo user on the copy at all
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_cache()  # the rolled-back settings may still sit in the cache
		frappe.set_user(lama_user)
	nanti = {t: frappe.db.count(t) for t in tabel}
	assert nanti == sebelum, f"part 1 left rows behind: {sebelum} -> {nanti}"
	assert _pengaturan() == awal, "System Settings 2FA changed"
	assert frappe.db.count("Role", {"two_factor_auth": 1}) == role2fa, "a role's 2FA flag stayed on"

	_check_http()
	assert _pengaturan() == awal, "System Settings 2FA changed"
	return f"ok, rows before == after: {sebelum}"


def _check_http():
	"""Part 2, commits: real sign-ins. A throwaway user signs in on a standalone site (control), then the mode flips
	in this process only (`konfig_uji`) and the same password gets no session; an open session ends."""
	import frappe.app
	from frappe.utils.password import update_password
	from werkzeug.test import Client

	from bpt.replikasi import konfig_uji

	app, site = frappe.app.application, frappe.local.site

	def masuk(email, pw, client):
		resp = client.post(
			"/api/method/login",
			data={"usr": email, "pwd": pw},
			environ_overrides={"HTTP_HOST": site, "HTTP_X_FORWARDED_FOR": "127.0.0.1"},
		)
		for kue in resp.headers.getlist("Set-Cookie"):
			if kue.startswith("sid="):
				return resp.status_code, kue.split(";", 1)[0][4:]
		return resp.status_code, None

	def halaman(client, sid):
		resp = client.get(
			"/api/method/frappe.auth.get_logged_user",
			environ_overrides={
				"HTTP_HOST": site,
				"HTTP_X_FORWARDED_FOR": "127.0.0.1",
				"HTTP_COOKIE": f"sid={sid}",
			},
		)
		return resp.status_code, resp.get_data(as_text=True)[:200]

	from bpt.utils import relax_snapshot_isolation

	frappe.set_user("Administrator")
	relax_snapshot_isolation()  # this connection already holds a snapshot while the requests write to the same rows
	pw = frappe.generate_hash(length=24) + "aA1!"
	kasus = ((AKUN_UJI[0], peran.PERTAMINA, "sumber"), (AKUN_UJI[1], peran.PEMILIK, "salinan"))
	try:
		for email, role, mode_uji in kasus:
			frappe.db.rollback()
			relax_snapshot_isolation()
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, force=True, ignore_permissions=True)
			_user_uji(email, role)
			update_password(email, pw)
			frappe.db.commit()
			# control: on a standalone site the same sign-in works, so the refusal below is the mode's
			c = Client(app)
			code, sid = masuk(email, pw, c)
			frappe.set_user("Administrator")
			assert code == 200 and sid and sid != "Guest", f"control sign-in of {email}: {code} {sid}"
			assert halaman(c, sid)[0] != 401, halaman(c, sid)  # an unscoped owner gets 403 from peran.saring
			frappe.set_user("Administrator")
			with konfig_uji(bpt_mode=mode_uji):
				# an open session ends at its next request, and its Sessions row is gone
				assert halaman(c, sid)[0] == 401, "a forbidden user's open session went on"
				frappe.set_user("Administrator")
				assert not frappe.db.exists("Sessions", {"sid": sid}), "the session row stayed"
				# a new sign-in makes no session
				c2 = Client(app)
				code, sid2 = masuk(email, pw, c2)
				frappe.set_user("Administrator")
				assert code in (401, 403) and sid2 in (None, "Guest", ""), (
					f"{email} signed in on mode {mode_uji}: {code} {sid2}"
				)
				assert not frappe.db.exists("Sessions", {"user": email}), "a forbidden sign-in left a session"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		relax_snapshot_isolation()
		for email in AKUN_UJI:
			if frappe.db.exists("User", email):
				frappe.db.delete("Sessions", {"user": email})
				frappe.delete_doc("User", email, force=True, ignore_permissions=True)
		frappe.db.commit()
