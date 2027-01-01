"""Accounts per mode and two-factor sign-in for the hybrid cloud/on-prem split (design: docs/superpowers/specs/
2026-10-23-bpt-onprem-cloud-design.md, §7.1 and T27). Why this module exists:

Pertamina's people (Pertamina, Pertamina MOR, Admin Pertamina) have accounts only on the on-prem copy, and the BPT
owners, operators and site PCs (Pemilik BPT, BPT User, Paket Max, PC BPT) only on the cloud. On the cloud nobody
at Pertamina may hold an account (their credentials would sit on a server Pertamina does not run); on the copy
nobody else may (the copy is Pertamina's, read-only, and has no BPT companies). Since 2026-11-24 (Abel) the
cloud's rule is Setelan Akses's `login` switch per role (`_tanpa_login`): `akses.BAWAAN` (on-prem pending) has it on
for every role, so Pertamina's three work on the cloud; `akses.BAWAAN_ONPREM` (the defaults of a cloud with a copy
connected) has it off for them, the rule from before. Once a copy is connected (`akses.ada_salinan`) the cloud refuses
Pertamina's three whatever the switch says; the copy's rule is unchanged.

`terlarang` is the one rule. It is enforced at four places so that no single bypass opens it:
- `cek_user` (User validate, after Frappe has applied the Role Profiles) and `cek_peran_baru` (a Has Role row
  inserted on its own) refuse to save the role;
- `cek_login` (on_session_creation) refuses a sign-in of a user who holds one anyway (a role written with SQL, or
  held before the mode was set). That covers password, OTP, OAuth, social, LDAP and key-link logins: every one ends
  in `LoginManager.make_session`;
- `tolak_sesi` (before_request) ends a session that was already open when the user became forbidden (the mode was
  set later). A token request is not a session: `auth.saring_token` already lets only admins, the replication
  user and machine accounts in by token, and nobody at all on the copy.
Administrator and Guest are never refused: Administrator holds every role, so a naive role check would lock it out.
Roles are read from the user's own Has Role rows, never from `frappe.get_roles`.

On the copy and on the cloud (`replikasi.wajib_2fa`: every mode but standalone, spec §7.1 and §7.2 A)
`pastikan` also turns on 2FA (OTP app) for every user: Role.two_factor_auth on that server's own roles
(`PERLU_2FA[mode]`), System Manager and the automatic role "All" (Frappe's `two_factor_is_enabled_for_` counts
it for every user, Website Users included: the cloud's machines and replication user sign in by token only,
the copy has none). Frappe exempts Administrator from 2FA by name (`two_factor_is_enabled_for_`); on the copy
and the cloud `_2fa_admin` wraps that check, so Administrator always signs in with an OTP, as System Manager
does (Abel 2026-10-29); the copy asks it of every account. Since 2026-12-20 (Abel) the cloud asks the OTP per user
(`perlu_otp`): Administrator and System Manager always, the eight Setelan Akses roles only where their `otp` switch
is on (off by default), any other or unreadable case the OTP; the copy and an unknown mode still ask everyone. An
account the cloud lets in by password alone still signs in only through the password POST of /api/method/login
(`_sandi_lolos`), and a session it opens carries no OTP mark (`TANDA_OTP`), so `tolak_sesi` ends it once its user
needs the OTP. Only a session the bench makes itself
(`frappe.flags.bpt_sesi_bench`, which no request can set; tools/desk_crawl.mjs) skips the OTP: whoever runs
the bench can set any password anyway. Every account enrols its OTP app at its first sign-in: /login shows
the QR (`_qr_login`, no e-mail); on the cloud only with a fresh temporary password, and Administrator there
only from the bench (`reset_otp` prints its key: `_boleh_daftar`); a lost phone: `reset_2fa` (Admin
Pertamina) or `reset_otp` (bench, any account, which also issues a temporary password). Frappe's sign-in
has side doors that skip the OTP (a password reset key, login by e-mailed key, social/OAuth/LDAP,
impersonation, a role flag or an IP bypass that turns 2FA off), so
there `cek_login` refuses EVERY user who needs the OTP, Administrator included, unless the session comes from the
one request that proves the OTP: the POST of /api/method/login with a verified OTP (it reached post_login with 2FA
on for the user; `login()` stops before that unless the OTP was verified; no method check); a password-only cloud
account likewise unless it comes from that request's password step. A refused reset-key
`update_password` has already committed the new password (Session.start commits before this hook), so
`cek_login` clears the reset key (no reuse) and the user signs in again, with the OTP. When `pastikan` turns
2FA on, every session but Guest's ends: a session opened by password before that has no OTP behind it. Tokens
(machines, the replication user) make no session and never meet the OTP: `auth.saring_token` is their gate.
`force_user_to_reset_password` stays 0 there: Frappe checks password age BEFORE 2FA and answers with a reset
key whose `update_password` signs in without an OTP. Standalone keeps its 2FA settings. Pastikan also creates
the role Admin Pertamina, which Task 10's screen needs, and lets it read the copy's archive and status (never
Status Replikasi for Pertamina or Pertamina MOR).

Task 10, the Admin Pertamina screen (`pengguna-pertamina`, bench-side `buat_admin`): Admin Pertamina manages Pertamina's
accounts on the copy through the whitelisted methods below. They are the only door: `simpan_user` writes the User
(`flags.ignore_permissions`, here and nowhere else), and a target is managed only when ALL its roles are among
`PERAN_SALINAN`, so Administrator, System Manager, the replication user, an owner and any other account are refused
with one generic text. A temporary password is not Frappe's forced reset (that hands out a reset key before the OTP,
see above): it sets the password and a server-side marker (`User.bpt_sandi_sementara`, permlevel 1), and while the
marker is set `tolak_sesi` refuses every request but `ganti_sandi`, logout and the Desk shell that draws the
non-dismissable change-password dialog. Only `ganti_sandi` clears it, and a temporary password older than
`JAM_SEMENTARA` hours no longer signs in. Every action writes one JSON line (never a password) to logs/bpt.akun.log.
The marker says a temporary password was issued, not that the stored password is still it (leak hunt
N1): wherever 2FA is required Frappe's forgot-password and `update_password` are refused (`lupa_sandi`,
`perbarui_sandi`, hooks.py overrides), and `_boleh_daftar` shows the QR to a marked account only while its
stored password is the one `beri_sandi_sementara` set (`ikat_sandi`, `_sandi_terikat`).
"""

import functools
import hashlib
import hmac
import json
import logging
import re
import secrets
import unicodedata
from contextlib import contextmanager
from datetime import timedelta

import frappe
from frappe.utils import get_datetime, now_datetime

from bpt import akun_pc, peran, replikasi
from bpt.replikasi import mode, wajib_2fa

ADMIN = "Admin Pertamina"
# where the Admin Pertamina screen and `buat_admin` work: the copy, and the cloud (behind Setelan Akses `login`)
MODE_ADMIN = ("salinan", "sumber")
PERAN_SALINAN = (peran.PERTAMINA, peran.PERTAMINA_MOR, ADMIN)
# The accounts of site PCs: PC BPT (bpt/akun_pc.py) and Gate SPBE (`perangkat.PERAN_SPBE`; a literal here because
# perangkat imports this module, `_check` asserts they agree). They reach the cloud only, by token, so the copy
# refuses them like an owner and nobody signs in with a password. An SPBE's owner and operator (Jesse 2026-10-30)
# are owners' accounts like a BPT's (peran.TERCAKUP)
PERAN_PC = (akun_pc.PERAN, "Gate SPBE")
PERAN_CLOUD = (*peran.TERCAKUP, peran.PEMANTAU_SPBE, peran.MAX, *PERAN_PC)
SYSMAN = "System Manager"
SEMUA = "All"  # the automatic role of every user, Website Users too: its flag turns 2FA on for everyone
# the roles whose 2FA flag `pastikan` turns on, per mode: the copy's people and the cloud's (All covers every
# user, the named ones keep it on if someone clears All's flag by hand)
PERLU_2FA: dict[str, tuple[str, ...]] = {
	"salinan": (*PERAN_SALINAN, SYSMAN, SEMUA),
	"sumber": (*peran.TERCAKUP, peran.PEMANTAU_SPBE, peran.MAX, SYSMAN, SEMUA),
}
# the name the OTP app shows next to the code: one per server, so a phone holding both accounts tells them
# apart
PENERBIT_OTP = {"salinan": "PERTA PAS", "sumber": "PERTA PAS Cloud"}
TOLAK = "Peran ini tidak dipakai di server ini."
GENERIK = "Invalid login credentials"  # Frappe's own wording: a refused sign-in is no oracle for the password
BEBAS = ("Administrator", "Guest", "")
# what the System Settings of the cloud and the copy must say (plus `otp_issuer_name` = PENERBIT_OTP[mode]);
# the roles in PERLU_2FA[mode] get Role.two_factor_auth = 1
DUA_FAKTOR = {
	"enable_two_factor_auth": 1,
	"two_factor_method": "OTP App",
	"bypass_2fa_for_retricted_ip_users": 0,
	"force_user_to_reset_password": 0,
	"enable_password_policy": 1,
	"minimum_password_score": "2",  # a Select: its value is a string
}
# Frappe's own login lockout stays off (0), pinned: it tracks existing accounts only, so its "account locked" answer
# told a real e-mail from an unknown one (leak hunt 2026-12-20). `_batas_login` counts every typed name instead.
# Pinned with DUA_FAKTOR, but a change of it alone ends no session
BATAS_LOGIN = {"allow_consecutive_login_attempts": 0}
BACA_ADMIN = ("Arsip Replikasi", "Status Replikasi")


def setelan_2fa(mode_ini: str) -> dict:
	"""The System Settings `pastikan` pins in `mode_ini` (sumber or salinan)."""
	return {**DUA_FAKTOR, **BATAS_LOGIN, "otp_issuer_name": PENERBIT_OTP[mode_ini]}


FIELD_SANDI = (
	"bpt_sandi_sementara"  # User field (Datetime, permlevel 1): when the temporary password was issued
)
# what simpan_user puts back from the locked row before save() (a stale document must not undo a password reset)
STATUS_SANDI = (
	FIELD_SANDI,
	"reset_password_key",
	"last_password_reset_date",
	"last_reset_password_key_generated_on",
)
# the roles an owner's operator may hold, a BPT's or an SPBE's (Abel 2026-12-07); an account the owner's screen
# created never holds any other (leak hunt H1, replikasi.akun_pemilik)
PERAN_OPERATOR = frozenset({peran.OPERATOR, peran.OPERATOR_SPBE, peran.MAX})
# User field (Link Company, permlevel 1): the owner's company that created the account
FIELD_PEMILIK = "bpt_dibuat_pemilik"
JAM_SEMENTARA = 24  # a temporary password older than this no longer signs in
# Frappe's `__2fa` default (never sent in boot, unlike global defaults) holding a keyed fingerprint of the
# password hash `beri_sandi_sementara` set: the marker says a temporary password was issued, this says the
# password now stored is still that one (leak-hunt N1: a forgot-password reset kept a fresh marker and
# enrolled a phone)
SIDIK_SANDI = "{}_bpt_sandi_sementara"
# Frappe's self-service password doors, refused wherever 2FA is required (`lupa_sandi`, `perbarui_sandi`): a
# reset key sets the password without our marker or OTP; `ganti_sandi` is the one way to change one there
METODE_RESET = (
	"frappe.core.doctype.user.user.reset_password",
	"frappe.core.doctype.user.user.update_password",
)
# their refusal answers like Frappe's own (login.js has no 403 handler: a red English dialog): forgot-password
# "not allowed" plus RESET_DITOLAK under this response key, which bpt_login.bundle.js writes into the button;
# update_password Frappe's 410 "invalid link", which /update-password shows with the same text
TANDA_RESET = "bpt_reset_ditolak"
RESET_DITOLAK = "Reset sandi sendiri tidak tersedia. Hubungi admin akun Anda."
SANDI_MIN = 10
SKOR_MIN = 2  # zxcvbn score (0-4) a new password needs at least, whatever the System Settings say
DAFTAR_MAKS = 1000
GANTI = "bpt.replikasi.akun.ganti_sandi"
# what a marked account may still call: the change and logging out (Frappe's short name and the dotted one), and
# the sign-in itself: its OTP step runs after the session exists, and Desk then shows the change-password dialog
METODE_SANDI = {GANTI, "frappe.auth.logout", "logout", "login"}
# the Desk shell that draws the dialog (HTML, boot included) and the static files it loads; no data comes with them
HALAMAN_SANDI = ("/desk", "/app")
HALAMAN_SANDI_PERSIS = ("/", "/login")
TIDAK = "Tidak diizinkan."
TOLAK_SANDI = "Ganti sandi sementara dulu."
RE_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")
RE_KONTROL = re.compile(r"[\x00-\x1f\x7f]")


def terlarang(roles) -> set[str]:
	"""The roles that may not exist on this server: the copy's on the cloud, the cloud's on the copy, none in
	standalone. An unknown mode fails closed: every role of either side is refused. On the cloud Setelan Akses's
	`login` decides instead (`_tanpa_login`): nothing at `akses.BAWAAN` (on-prem pending), the copy's three at
	`BAWAAN_ONPREM` and always once a copy is connected."""
	roles = set(roles or ())
	if mode() == "tunggal":
		return set()
	if mode() == "sumber":
		return _tanpa_login(roles)
	if mode() == "salinan":
		return roles & set(PERAN_CLOUD)
	return roles & {*PERAN_SALINAN, *PERAN_CLOUD}


def _tanpa_login(roles: set) -> set[str]:
	"""The cloud's refused roles by Setelan Akses `login` (Abel 2026-11-24), judged per side: Pertamina's three
	(`PERAN_SALINAN`) are refused unless one of them the user holds has `login` on (an Admin Pertamina also holds
	Pertamina), the owners and operators (`peran.TERCAKUP`) and a Pemantau SPBE likewise. One side's switch never lets the other side's
	roles in. At `akses.BAWAAN` (on-prem pending) every side is let in; at `BAWAAN_ONPREM` Pertamina's three are refused
	(the rule from before Setelan Akses). On a cloud with a copy connected (`akses.ada_salinan`) Pertamina's three are
	refused whatever the switch says (leak hunt RISK 1: switches stored before the copy came would keep them signing in;
	fail closed, an unreadable config counts as connected). Paket Max and the PC roles are no switch's. `akses.baris`
	falls back to `akses.bawaan()` on any error."""
	from bpt import akses  # akses imports this module

	hasil = set()
	if mode() == "sumber" and akses.ada_salinan():
		hasil |= roles & set(PERAN_SALINAN)
	for sisi in (PERAN_SALINAN, peran.TERCAKUP, (peran.PEMANTAU_SPBE,)):
		ada = roles & set(sisi)
		if ada and not any(akses.peran_boleh(r, "login") for r in ada):
			hasil |= ada
	return hasil


def peran_user(user: str) -> set[str]:
	"""A user's own Has Role rows, read from the database (not the cache, not the automatic roles)."""
	return set(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role"))


def user_terlarang(user: str) -> set[str]:
	"""The forbidden roles a user holds in the database. Free in standalone mode, and for Administrator and Guest."""
	if mode() == "tunggal" or user in BEBAS:
		return set()
	return terlarang(peran_user(user))


# an owner's sites (through its Company permissions): has a deactivated site, has an active one (a code, not deactivated)
SQL_BENGKEL_NONAKTIF = (
	"select max(ifnull(pf.bpt_nonaktif, 0)), sum(ifnull(pf.bpt_kode, '') != '' and ifnull(pf.bpt_nonaktif, 0) = 0"
	" and coalesce(nullif(pf.bpt_jenis, ''), 'BPT') in %s)"
	" from `tabUser Permission` up join `tabPlant Floor` pf on pf.company = up.for_value"
	" where up.user = %s and up.allow = 'Company'"
)


def jenis_pemilik(roles) -> tuple:
	"""The site kinds an owner's roles cover (Pemilik BPT: BPT, a blank kind counts as BPT; Pemilik SPBE: SPBE): only a
	site of one of these is an active site of that owner (2026-12-17). Never empty, so an SQL `in` stays valid."""
	return tuple(j for r, j in ((peran.PEMILIK, "BPT"), (peran.PEMILIK_SPBE, "SPBE")) if r in roles) or ("-",)
# an operator's own sites (its Plant Floor permissions): how many are deactivated, how many are active and coded; and
# how many sites of its Company permissions are deactivated (the fail-closed case of an operator with no site permission)
SQL_OPERATOR_NONAKTIF = (
	"select"
	" (select count(*) from `tabUser Permission` up join `tabPlant Floor` pf on pf.name = up.for_value"
	"  where up.user = %s and up.allow = 'Plant Floor' and ifnull(pf.bpt_nonaktif, 0) = 1),"
	" (select count(*) from `tabUser Permission` up join `tabPlant Floor` pf on pf.name = up.for_value"
	"  where up.user = %s and up.allow = 'Plant Floor' and ifnull(pf.bpt_kode, '') != ''"
	"  and ifnull(pf.bpt_nonaktif, 0) = 0),"
	" (select count(*) from `tabUser Permission` up join `tabPlant Floor` pf on pf.company = up.for_value"
	"  where up.user = %s and up.allow = 'Company' and ifnull(pf.bpt_nonaktif, 0) = 1)"
)


def bengkel_nonaktif(user: str, peran_ini: set | None = None) -> bool:
	"""Whether `user` is an owner or operator (its own Has Role rows) who has lost its sites to a deactivation
	(Bengkel Baru, leak hunt RISK 2, Abel 2026-11-06; per site since 2026-12-17): defense in depth behind `aktifkan(0)`'s
	disable, so an account that slipped through it (a race, a hand edit) signs in to nothing (`cek_login`, `tolak_sesi`).
	An owner (BPT or SPBE) is refused when a site of its companies is deactivated and none of the kind of its
	roles is active, so it keeps signing in while one of its own kind runs (a PT with a BPT and an SPBE, or two PTs; a Company permission with no site never
	counts as active, leak hunt 2026-12-07); an operator is refused when any Plant Floor permission of its is
	deactivated, or (fail closed) when it holds no active site and a company of its has a deactivated one. Nothing deactivated: never refused. Administrator and Guest never; a site that has not run migrate (no
	column) has no deactivated BPT."""
	if user in BEBAS:
		return False
	if peran_ini is None:
		peran_ini = peran_user(user)
	if not peran_ini & set(peran.TERCAKUP) or SYSMAN in peran_ini:  # aktifkan never locks one out
		return False
	try:
		if not peran_ini & set(peran.PEMILIK_SEMUA):
			mati_izin, hidup_izin, mati_pt = (int(n or 0) for n in frappe.db.sql(SQL_OPERATOR_NONAKTIF, [user] * 3)[0])
			# refused for a deactivated site of its own; and, failing closed, with no active site of its own while a
			# company of its has a deactivated one (a hand-made operator holding a Company permission only)
			return bool(mati_izin) or (not hidup_izin and bool(mati_pt))
		# an active site counts only when its kind matches one of the owner's roles (a Pemilik BPT of a PT whose BPT
		# is deactivated gets nothing from the PT's SPBE: its scope would be empty)
		mati, hidup = frappe.db.sql(SQL_BENGKEL_NONAKTIF, (jenis_pemilik(peran_ini), user))[0]
		return bool(int(mati or 0)) and not int(hidup or 0)
	except Exception as e:
		if frappe.db.is_missing_column(e):
			return False
		raise


def dibuat_pemilik(user: str) -> str | None:
	"""The company whose owner created this account on its screen (`akun_pemilik.simpan_user`), or None. A
	site that has not run migrate yet has no column: no marker."""
	try:
		return frappe.db.get_value("User", user, FIELD_PEMILIK)
	except Exception as e:
		if frappe.db.is_missing_column(e):
			return None
		raise


def _cek_dibuat_pemilik(doc):
	"""An account an owner created stays an operator of that owner's company for good (leak hunt H1: an owner
	could pre-create an e-mail, enrol its phone, and keep both if our team later made that account an owner
	elsewhere or a System Manager). The marker is set at insert only and never changes; no role outside
	`PERAN_OPERATOR`. Our team creates a fresh account instead."""
	lama = doc.get_doc_before_save()
	tanda, tanda_lama = doc.get(FIELD_PEMILIK) or None, (lama.get(FIELD_PEMILIK) or None) if lama else None
	if lama is not None and tanda != tanda_lama:
		frappe.throw(TIDAK, frappe.ValidationError)
	if tanda and not {r.role for r in doc.get("roles") or []} <= PERAN_OPERATOR:
		frappe.throw(TIDAK, frappe.ValidationError)


TOLAK_CAMPUR = "Peran Pemantau SPBE tidak bisa digabung dengan peran lain. Buat akun baru."


def _campur_pemantau(roles: set) -> bool:
	"""Pemantau SPBE beside another role of Setelan Akses or Paket Max: its DocPerms (stations, downtime) would open under
	the other role's scope (leak hunt 2026-12-31)."""
	from bpt import akses

	return peran.PEMANTAU_SPBE in roles and bool(roles & ({*akses.ATUR, peran.MAX} - {peran.PEMANTAU_SPBE}))


def cek_user(doc, method=None):
	"""doc_events User `validate` and `on_update` (`ignore_validate` skips the first). `validate` runs after the
	controller's, which has already turned Role Profiles into roles, so `doc.roles` is the final list."""
	if doc.name not in BEBAS:
		_cek_dibuat_pemilik(doc)
	if doc.name in BEBAS:
		return
	baru = {r.role for r in doc.get("roles") or []}
	if doc.enabled and _campur_pemantau(baru):
		# an old mix can still be disabled, and saved enabled when nothing is added: else it blocks its company's package
		# change (`peran._paket`, whose save sets the flag) and migrate (leak hunt 2027-01-01)
		lama = doc.get_doc_before_save()
		if not frappe.flags.bpt_peran and not (lama and lama.enabled and baru <= {r.role for r in lama.get("roles") or []}):
			frappe.throw(TOLAK_CAMPUR, frappe.ValidationError)
	ini = terlarang(r.role for r in doc.get("roles") or [])
	if not ini:
		return
	# the cloud: `login` is a runtime switch, so a user whose role lost it must still be saved disabled (an admin's or
	# owner's deactivation, bengkel.aktifkan(0)); only an enabled user with a refused role is refused (Abel 2026-11-24).
	# A disabled save never ADDS a refused role (leak hunt RISK 4): it may only keep the ones it already held
	if mode() == "sumber" and not doc.enabled:
		lama = doc.get_doc_before_save()
		if lama is not None and ini <= {r.role for r in lama.get("roles") or []}:
			return
	frappe.throw(TOLAK, frappe.ValidationError)


def cek_peran_baru(doc, method=None):
	"""doc_events Has Role `before_insert` and `validate`: a role row inserted on its own (frappe.client.insert,
	a script) does not pass User.validate."""
	if doc.get("parenttype") != "User" or doc.get("parent") in BEBAS:
		return
	if doc.get("role") not in PERAN_OPERATOR and dibuat_pemilik(doc.get("parent")):
		frappe.throw(TIDAK, frappe.ValidationError)  # an owner-created account stays an operator (H1)
	if terlarang([doc.get("role")]):
		frappe.throw(TOLAK, frappe.ValidationError)
	ada = frappe.get_all("Has Role", filters={"parent": doc.get("parent"), "parenttype": "User"}, pluck="role")
	if _campur_pemantau({doc.get("role"), *ada}):
		frappe.throw(TOLAK_CAMPUR, frappe.ValidationError)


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


def _otp_peran(roles: set) -> bool:
	"""Has any of these ATUR roles Setelan Akses `otp` on? Read straight from the stored rows, not `akses.baris`
	(which falls back to the defaults on an error: off): any error raises, and the caller fails closed. Not seeded yet
	(`terisi` 0): the defaults, where `otp` is off for every role."""
	from bpt import akses

	if not akses._terisi():
		return any("otp" in akses.bawaan().get(r, ()) for r in roles)
	return bool(
		frappe.get_all(
			"Akses Peran",
			filters={
				"parent": "Setelan Akses",
				"parenttype": "Setelan Akses",
				"fitur": "otp",
				"peran": ("in", sorted(roles)),
			},
			limit=1,
		)
	)


def perlu_otp(user: str) -> bool:
	"""Does `user`'s sign-in need the OTP here (Abel 2026-12-20)? Standalone: never. The copy and an unknown mode:
	always. The cloud: Administrator and any account holding System Manager always (never a switch); otherwise only
	when one of its ATUR roles (`akses.ATUR`) has Setelan Akses `otp` on. Fail closed: no own role, a role outside
	ATUR and Paket Max (a developer's other role, the replication user, a PC, a role written by hand), or any error
	reading the roles or the switches: the OTP."""
	try:
		if mode() == "tunggal":
			return False
		if mode() != "sumber" or user == "Administrator":
			return True
		from frappe.permissions import ALL_USER_ROLE, GUEST_ROLE, SYSTEM_USER_ROLE

		from bpt import akses

		# the automatic roles carry nothing; the role Administrator does (a user holding it needs the OTP)
		roles = peran_user(user) - {ALL_USER_ROLE, GUEST_ROLE, SYSTEM_USER_ROLE}
		atur = roles & set(akses.ATUR)
		if not atur or roles - atur - {peran.MAX}:
			return True
		return _otp_peran(atur)
	except Exception:
		return True


def _2fa_admin():
	"""Frappe's `two_factor_is_enabled_for_` answers False for Administrator by name. On the cloud and the
	copy (or an unknown mode: `wajib_2fa`) the wrapper answers True, so Frappe's own login asks Administrator
	for the OTP too, and notes that it did (`frappe.flags.bpt_2fa_admin`, reset every request): `cek_login`
	wants that note. On the cloud it answers `perlu_otp` for every other user too (Abel 2026-12-20): the OTP per
	role, while the Role flags `pastikan` keeps on stay the fail-closed answer of a worker without the wrapper.
	Frappe signs in inside `HTTPRequest()`, BEFORE the before_request hooks, so in a fresh
	worker nothing has imported this module yet when `login()` asks `should_run_2fa`: the `before_login` hook
	(`pasang_2fa`, login()'s first line) installs it, and without the note a late install fails closed
	(leak-hunter 2026-10-29). Installed on import too, idempotent; the wrapper reads the mode on every call.
	`should_run_2fa` looks the name up in its module at call time, so replacing it there is enough."""
	from frappe import twofactor

	asli = twofactor.two_factor_is_enabled_for_
	if getattr(asli, "bpt", False):
		return

	def dua_faktor_untuk(user):
		nama = user if isinstance(user, str) else getattr(user, "name", "")
		if nama == "Administrator" and wajib_2fa():
			frappe.flags.bpt_2fa_admin = True
			return True
		if mode() == "sumber":
			ya = perlu_otp(nama)
			# `_otp_lolos` wants the LAST answer for this user to be yes: Frappe's authenticate() asks too, earlier,
			# so a mere "asked once" note let a mid-request switch flip skip login()'s OTP (leak hunt round 3)
			frappe.flags.bpt_2fa_ya = {**(frappe.flags.bpt_2fa_ya or {}), nama: bool(ya)}
			return ya
		return asli(user)

	dua_faktor_untuk.bpt = True
	twofactor.two_factor_is_enabled_for_ = dua_faktor_untuk


_2fa_admin()


def _boleh_daftar(user: str) -> bool:
	"""May this sign-in see the OTP app's secret? Only a user `cek_login` would let in after the OTP: no
	forbidden role, no machine, no expired temporary password. Otherwise whoever holds a stale password could
	enrol a phone (Frappe marks the enrolment done on the first right code, before `cek_login` refuses) and
	lock the real user out. Frappe's own `post_login` checks (the user's allowed IPs and login hours) come
	later than that mark too, so they are asked here first (leak-hunter 2026-10-29); any error refuses.
	Outside the copy (the cloud, an unknown mode) an account also needs a fresh temporary password (leak-hunt
	R1 of the cloud-accounts plan): every cloud account is unenrolled the day 2FA turns on, with passwords set
	before any policy (the demo's shared one included), so a known old password must not enrol a phone;
	`reset_otp` (bench) or the owner's screen gives the temporary password. On the copy every account starts
	from a temporary password (`sandi_sementara`, `buat_admin`) or is enrolled at setup (the developer,
	`daftar_otp_bench`). Administrator enrols at its first
	sign-in on the copy only (Abel 2026-10-29); on the cloud and in an unknown mode never over the web, only
	from the bench (`reset_otp`, fix round 2 F1)."""
	from frappe.auth import LoginManager, validate_ip_address

	try:
		validate_ip_address(user)
		LoginManager.validate_hour(frappe._dict(user=user))
	except Exception:
		return False
	if user == "Administrator":
		# the copy: Administrator enrols at its first sign-in (Abel 2026-10-29). Elsewhere (the cloud, an
		# unknown mode) never over the web: whoever learnt its password first would own its OTP (fix round 2
		# F1); the bench enrols it (`reset_otp`)
		return mode() == "salinan"
	peran_ini = peran_user(user)
	tanda = _tanda(user)
	if mode() != "salinan" and not tanda:
		return False
	if tanda and not _sandi_terikat(user):
		return False  # the password changed after the temporary one was issued (N1), in every mode
	return not (peran_ini & set(PERAN_PC) or terlarang(peran_ini) or _kedaluwarsa(tanda))


def _qr_login():
	"""On the cloud and the copy (`wajib_2fa`), a user's first OTP sign-in shows the authenticator QR on
	/login (Abel 2026-10-29) instead of Frappe's QR e-mail: the copy may have no outgoing mail, and the
	cloud's would carry the secret through a mailbox. Frappe's `authenticate_for_2factor` runs only after the
	password was right and asks `get_verification_obj` at call time, so the wrapper answers there: not
	enrolled yet (`<user>_otplogin` unset) and `_boleh_daftar` → `qrcode` = the SVG (base64) and the manual
	key, which `bpt_login.bundle.js` draws; refused → no secret, "ask your account admin". Frappe sets
	`_otplogin` itself on the first right code, so the QR stops showing then. Enrolled users and other modes
	get Frappe's own answer. Installed with `_2fa_admin` (import and before_login), idempotent."""
	from frappe import twofactor

	asli = twofactor.get_verification_obj
	if getattr(asli, "bpt", False):
		return

	def verifikasi(user, token, otp_secret):
		if (
			not wajib_2fa()
			or twofactor.get_verification_method() != "OTP App"
			or twofactor.get_default(f"{user}_otplogin")
		):
			return asli(user, token, otp_secret)
		hasil = {"method": "OTP App", "setup": False}
		if _boleh_daftar(user):
			import pyotp

			uri = pyotp.TOTP(otp_secret).provisioning_uri(
				user, issuer_name=frappe.get_system_settings("otp_issuer_name")
			)
			hasil["qrcode"] = {"svg": frappe.safe_decode(twofactor.get_qr_svg_code(uri)), "kunci": otp_secret}
		replikasi.audit_terbatas("akun-qr", user, user=user, qr="qrcode" in hasil)
		return hasil

	verifikasi.bpt = True
	twofactor.get_verification_obj = verifikasi


_qr_login()


def pasang_2fa(*args, **kwargs):
	"""before_login: importing this module (and calling it) puts `_2fa_admin` and `_qr_login` in place before
	Frappe's login asks whether the user needs the OTP and how to ask for it."""
	_2fa_admin()
	_qr_login()
	_batas_login()


# bpt's own sign-in lockout on the cloud and the copy (leak hunt 2026-12-20), in place of Frappe's: Frappe tracks
# failures per existing account only, so a locked real e-mail answered "account locked" and an unknown one "Invalid
# login credentials" (an oracle for who exists). Here every attempt counts against the typed name, lowercased, whether
# or not an account has it, and a locked name gets Frappe's generic answer. A success (`cek_login`) clears it.
BATAS_GAGAL = 10
JENDELA_GAGAL = 600  # seconds, from the first attempt of the window


def _akun_login(nama):
	"""The account a typed name signs in as (e-mail, username or mobile number, matched by the database's
	accent- and case-blind collation, as Frappe's own `find_by_credentials` does), else the name itself: every
	spelling of one account shares one count (leak hunt 2026-12-20)."""
	if not isinstance(nama, (str, bytes)):
		return nama
	from frappe.core.doctype.user.user import User

	try:
		akun = User.find_by_credentials(frappe.safe_decode(nama).strip(), None, validate_password=False)
	except Exception:
		akun = None
	return akun["name"] if akun else nama


def _kunci_login(nama) -> str | None:
	if not isinstance(nama, (str, bytes)):
		return None
	nama = unicodedata.normalize("NFKC", frappe.safe_decode(nama)).strip().casefold()
	if not nama:
		return None
	return frappe.cache.make_key("bpt_login_coba:" + hashlib.sha256(nama.encode()).hexdigest()[:40])


def _batas_login():
	"""before_login: count this attempt against the typed name (the OTP step's name comes from Frappe's own tmp_id
	cache) and refuse past BATAS_GAGAL in JENDELA_GAGAL with the generic answer, before the password is checked.
	Every attempt counts; a session made clears the count, so a user who gets in never stays near the limit."""
	if not wajib_2fa():
		return
	tmp = frappe.form_dict.get("tmp_id")
	nama = None
	if tmp and isinstance(tmp, str):
		# the OTP step: Frappe signs in the tmp_id's cached user and ignores a typed `usr`, so count against that
		# user (a changing `usr` beside a real tmp_id guessed OTP codes without limit, leak hunt 2026-12-20).
		# Exactly Frappe's rule (`authenticate`): the cache only when both its user and password are there, else
		# the typed `usr`; a made-up tmp_id must not move the count off the account it checks (leak hunt round 3)
		c_usr, c_pwd = frappe.cache.get(f"{tmp}_usr"), frappe.cache.get(f"{tmp}_pwd")
		if c_usr and c_pwd:
			nama = c_usr
	if not nama:
		nama = frappe.form_dict.get("usr") or (f"tmp:{tmp}" if tmp else None)
	kunci = _kunci_login(_akun_login(nama))
	if not kunci:
		return
	frappe.flags.bpt_kunci_login = kunci
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA_GAGAL)
	if n > BATAS_GAGAL:
		if n == BATAS_GAGAL + 1:
			audit("tolak", "login", alasan="batas-login", nama=frappe.safe_decode(nama)[:200])
		_gagal()


def _lepas_batas_login():
	"""A session was made: the name's count starts again."""
	kunci = frappe.flags.pop("bpt_kunci_login", None)
	if kunci:
		frappe.cache.delete(kunci)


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
	# on the cloud the answer can change mid-request (`otp` switched on after login() let the user in by
	# password): only the wrapper's note that login() asked this user counts (leak hunt 2026-12-20)
	if mode() == "sumber" and user != "Administrator" and not (frappe.flags.bpt_2fa_ya or {}).get(user):
		return False
	return bool(should_run_2fa(user))


def _sandi_lolos() -> bool:
	"""True when this session comes from the password POST of /api/method/login: the one request on which
	`LoginManager` runs `login()` (password checked by `authenticate`). Every other sign-in path (reset key, login
	key, social/OAuth/LDAP, impersonation, invitation) runs elsewhere; on that path the v1 handler sets `cmd` from
	the path, so no form field reroutes it. For an account the cloud lets in without the OTP (`perlu_otp`). POST
	only: Frappe also signs in on a GET, which would put the password in access logs and browser history."""
	req = getattr(frappe.local, "request", None)
	return bool(req) and req.path == "/api/method/login" and getattr(req, "method", None) == "POST"


def _catat_sandi(user: str):
	"""Audit a password-only sign-in on the cloud (one line per user per minute: no OTP behind it, so a stolen
	password would show here first)."""
	replikasi.audit_terbatas("akun-sandi-saja", user, hasil="masuk:sandi-saja", user=user, mode=mode())


# the session data key that says this session's sign-in passed the OTP (or was the bench's own): `tolak_sesi` ends,
# on the cloud, a session without it whose user needs the OTP now (a role changed, System Manager granted, `otp`
# switched on, or opened before this code existed)
TANDA_OTP = "bpt_otp"


def _tandai_otp(user: str):
	"""Mark the session `cek_login` is creating as OTP-verified: stored in Frappe's own session data (Sessions row and
	cache, like `set_impersonated`), which no request can write. Only a real session of this user (a check's
	`set_user` has none)."""
	sesi = getattr(frappe.local, "session_obj", None)
	sid = getattr(sesi, "sid", None)
	if not sesi or getattr(sesi, "user", None) != user or sid in (None, "", "Guest", user):
		return
	sesi.data.data[TANDA_OTP] = 1
	sesi.update(force=True)


def jaga_otp_pengelola(aksi: str, target: str):
	"""On the cloud a manager signed in by password alone must not reset the password, the OTP, the role or the
	active state of an account that needs the OTP: it could enrol its own phone there (leak hunt 2026-12-20). The
	caller's own session must carry the OTP mark. The copy needs no check: every session there passed the OTP."""
	if mode() == "sumber" and perlu_otp(target) and _sesi_tanpa_otp(frappe.session.user):
		_tidak(aksi, target, "otp-pengelola")


def _hapus_kunci(user: str):
	"""Clear a user's reset key (committed), so it can't be replayed. `perbarui_sandi` refuses the key path
	before anything is written wherever 2FA is required and clears the presented key here; `cek_login` still
	calls it on every refused sign-in (a machine account in standalone, where the key path is Frappe's own; a
	stale hook cache without the override), where Frappe's `update_password` has already committed the new
	password before the refused session."""
	if frappe.db.get_value("User", user, "reset_password_key"):
		frappe.db.set_value("User", user, "reset_password_key", "", update_modified=False)
		frappe.db.commit()


def cek_login(login_manager=None, *args, **kwargs):
	"""on_session_creation: a sign-in of a user who holds a forbidden role makes no session. Password, OTP,
	OAuth and social logins all reach `make_session`, so this is the one place for all of them. On the cloud
	and the copy (`wajib_2fa`) a user who needs the OTP (`perlu_otp`: everyone on the copy, Administrator and
	System Manager always) also needs the verified-OTP request (`_otp_lolos`), whatever Frappe's own settings say
	now, and its session is marked (`_tandai_otp`); a cloud account let in by password alone needs the password
	request itself (`_sandi_lolos`, audited per minute). A session the bench makes itself
	(`frappe.flags.bpt_sesi_bench`, which no request can set) skips the OTP for any user, never the
	forbidden-role or machine refusal. The answer is Frappe's generic one, the reason only in the audit log. A
	refusal clears the user's reset key and commits that (the request's rollback would undo it; Session.start
	has already committed the new password)."""
	user = getattr(login_manager, "user", None) or ""
	if user == "Administrator" and wajib_2fa() and not frappe.flags.bpt_sesi_bench:
		# Abel 2026-10-29: Administrator needs the OTP on the copy and the cloud too. Read the note before
		# `_otp_lolos`, whose own should_run_2fa call would write it: only Frappe's login() asking earlier in
		# this request counts
		diminta = frappe.flags.bpt_2fa_admin
		if not (diminta and _otp_lolos(user)):
			_tolak_user(user, "akun-2fa", set(), "akun-2fa")
			_hapus_kunci(user)
			_gagal()
	if user == "Administrator" and wajib_2fa():
		_tandai_otp(user)  # its OTP (or the bench) passed just above
	if user in BEBAS:
		_lepas_batas_login()
		return
	peran_ini = peran_user(user)
	pc = peran_ini & set(PERAN_PC)
	if pc:  # a PC account signs in by token only, in every mode (auth._saring_pc)
		_tolak_user(user, "akun-login", pc, "akun-pc")
		_hapus_kunci(user)
		_gagal()
	if mode() == "tunggal":
		return
	ini = terlarang(peran_ini)
	if ini:
		_tolak_user(user, "akun-login", ini)
		_hapus_kunci(user)
		_gagal()
	if bengkel_nonaktif(user, peran_ini):
		_tolak_user(user, "akun-login", set(), "akun-nonaktif")
		_hapus_kunci(user)
		_gagal()
	if not wajib_2fa():
		return
	# the mark follows what was proven here, never a second `perlu_otp` read (a switch flipped mid-request)
	otp_lolos = bool(frappe.flags.bpt_sesi_bench)
	if not otp_lolos:
		# an unknown mode requires the OTP too (fail closed). An account the cloud lets in by password alone
		# (`perlu_otp` False, Abel 2026-12-20) still needs the password request itself: every side door (reset
		# key, e-mailed login key, social/OAuth/LDAP, impersonation, invitation) stays refused for everyone
		if perlu_otp(user):
			if not _otp_lolos(user):
				_tolak_user(user, "akun-2fa", set(), "akun-2fa")
				_hapus_kunci(user)
				_gagal()
			otp_lolos = True
		elif not _sandi_lolos():
			_tolak_user(user, "akun-login", set(), "akun-jalan-samping")
			_hapus_kunci(user)
			_gagal()
		else:
			_catat_sandi(user)
	if _kedaluwarsa(_tanda(user)):
		_tolak_user(user, "akun-sandi", set(), "akun-sandi-kedaluwarsa")
		_gagal()
	if otp_lolos:
		_tandai_otp(user)  # the OTP (or the bench) passed above: tolak_sesi keeps this session
	_lepas_batas_login()


def tolak_sesi(*args, **kwargs):
	"""before_request: a session that was open before its user became forbidden (the mode was set later, or a role
	was written with SQL) ends at its next request. A token request is Guest here and is limited by
	`auth.saring_token`. On the cloud and the copy (`wajib_2fa`) it is also the temporary-password gate
	(`_gerbang_sandi`), and on the cloud it ends a session opened without the OTP whose user needs it now
	(`_sesi_tanpa_otp`, `perlu_otp`)."""
	if mode() == "tunggal" or not getattr(frappe.local, "request", None):
		return
	user = frappe.session.user
	ini = user_terlarang(user)
	if ini:
		_tolak_user(user, "akun-sesi", ini)
		frappe.throw(TOLAK, frappe.AuthenticationError)
	if user not in BEBAS and bengkel_nonaktif(user):  # a deactivated bengkel's session (Bengkel Baru, RISK 2)
		_tolak_user(user, "akun-sesi", set(), "akun-nonaktif")
		frappe.throw(TOLAK, frappe.AuthenticationError)
	if mode() == "sumber" and _sesi_tanpa_otp(user) and perlu_otp(user):
		# opened by password alone, and the user needs the OTP now (Abel 2026-12-20): ends; it signs in again
		_tolak_user(user, "akun-sesi", set(), "akun-otp")
		frappe.throw(TOLAK, frappe.AuthenticationError)
	if wajib_2fa() and user not in BEBAS:  # an unknown mode too (fail closed)
		_gerbang_sandi(user)


def _sesi_tanpa_otp(user: str) -> bool:
	"""A real session of `user` (not Guest, not a token or a check's `set_user`, whose sid is the user name) that
	`cek_login` did not mark OTP-verified (`TANDA_OTP`)."""
	sid = frappe.session.sid
	if user == "Guest" or sid in (None, "", "Guest", user):
		return False
	return not (frappe.session.get("data") or {}).get(TANDA_OTP)


def _peran_ada(nama: str):
	if not frappe.db.exists("Role", nama):
		frappe.get_doc({"doctype": "Role", "role_name": nama, "desk_access": 1}).insert(
			ignore_permissions=True
		)


# where `pastikan` remembers the mode it last turned 2FA on under: a DefaultValue row read and written by SQL
# (no frappe.defaults call, whose cache clear drops the whole site cache)
INGAT_MODE = {"parent": "__bpt_akun", "defkey": "mode_2fa"}


def _mode_2fa() -> str | None:
	return frappe.db.get_value("DefaultValue", INGAT_MODE, "defvalue")


def _ingat_mode(nilai: str | None) -> None:
	frappe.db.delete("DefaultValue", INGAT_MODE)
	if nilai:
		frappe.db.sql(
			"insert into `tabDefaultValue` (name, parent, parenttype, parentfield, defkey, defvalue, "
			"creation, modified, owner, modified_by) values (%s, %s, '__default', 'system_defaults', %s, %s, "
			"now(), now(), 'Administrator', 'Administrator')",
			(frappe.generate_hash(length=10), INGAT_MODE["parent"], INGAT_MODE["defkey"], nilai),
		)


def pastikan():
	"""Called by `setup.ensure_setup` right after `pastikan_mode`. Every mode: the role Admin Pertamina exists
	and reads the copy's archive and status. On the cloud and the copy also (spec §7.1, §7.2 A): 2FA by OTP
	app for every user (`setelan_2fa`, `PERLU_2FA[mode]`), and when that changes anything every session but
	Guest's ends (one opened by password before has no OTP behind it). Idempotent; standalone's 2FA settings
	are never touched."""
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
	if mode() not in ("salinan", "sumber"):
		if _mode_2fa() is not None:  # back to standalone: a later switch must end the sessions again
			_ingat_mode(None)
		return
	# a site that switches mode with the settings already pinned has nothing to change below, yet its sessions
	# predate the switch (leak-hunt R4): the mode itself counts as a change
	berubah = _mode_2fa() != mode()
	if berubah:
		_ingat_mode(mode())
	for kunci, nilai in setelan_2fa(mode()).items():
		if frappe.db.get_single_value("System Settings", kunci) != nilai:
			frappe.db.set_single_value("System Settings", kunci, nilai)
			if kunci in BATAS_LOGIN:
				frappe.clear_cache()
			else:
				berubah = True
	for nama in PERLU_2FA[mode()]:
		_peran_ada(nama)
		if not frappe.db.get_value("Role", nama, "two_factor_auth"):
			frappe.db.set_value("Role", nama, "two_factor_auth", 1)
			berubah = True
	if berubah:
		frappe.clear_cache()
		_akhiri_sesi()


def _akhiri_sesi(pengguna=None):
	"""End the sessions of `pengguna` (default: everyone but Guest, Administrator included): one opened by
	password before the site had 2FA has no OTP behind it. No commit (migrate commits); the cached copies go
	with the rows."""
	if pengguna:
		sid = frappe.db.sql_list("select sid from `tabSessions` where user in %s", [tuple(pengguna)])
	else:
		sid = frappe.db.sql_list("select sid from `tabSessions` where user != 'Guest'")
	for x in sid:
		frappe.db.sql("delete from `tabSessions` where sid = %s", [x])
		frappe.cache.hdel("session", x)
		# again after the commit: a request of that user meanwhile reads the uncommitted row and caches it anew
		frappe.db.after_commit.add(lambda x=x: frappe.cache.hdel("session", x))


# ---------- Task 10: Admin Pertamina manages Pertamina's accounts on the copy ----------


def _tanda(user: str):
	"""When the user's temporary password was issued, or None. A site that has not run migrate yet has no column: no
	marker (the gate must not take every request down between the code update and migrate)."""
	try:
		return frappe.db.get_value("User", user, FIELD_SANDI)
	except Exception as e:
		if frappe.db.is_missing_column(e):
			return None
		raise


def _sidik_sandi(user: str) -> str | None:
	"""A keyed fingerprint (HMAC-SHA256 with the site's encryption key) of the user's stored password hash, or
	None without one. passlib salts every hash, so any new password, the same text included, gives another."""
	from frappe.utils.password import Auth, get_encryption_key

	baris = (
		frappe.qb.from_(Auth)
		.select(Auth.password)
		.where((Auth.doctype == "User") & (Auth.name == user) & (Auth.fieldname == "password"))
		.run()
	)
	if not baris or not baris[0][0]:
		return None
	return hmac.new(
		get_encryption_key().encode(), frappe.safe_encode(baris[0][0]), hashlib.sha256
	).hexdigest()


def ikat_sandi(user: str) -> None:
	"""Remember which stored password is the temporary one (`beri_sandi_sementara`, right after it is set)."""
	from frappe.twofactor import set_default

	set_default(SIDIK_SANDI.format(user), _sidik_sandi(user) or "")


def lepas_sandi(user: str) -> None:
	from frappe.twofactor import clear_default

	clear_default(SIDIK_SANDI.format(user))


def _sandi_terikat(user: str) -> bool:
	"""True when the stored password is still the one `beri_sandi_sementara` set. A marker issued before this
	check existed has no fingerprint: no QR until a new temporary password (fail closed)."""
	from frappe.twofactor import get_default

	simpan, kini = get_default(SIDIK_SANDI.format(user)) or "", _sidik_sandi(user)
	return bool(simpan and kini) and hmac.compare_digest(simpan, kini)


def _tolak_reset(aksi: str, target: str = ""):
	"""Audit a refused self-service reset (throttled); the caller answers like Frappe's own refusal."""
	if _terbatas(f"{aksi}:reset", getattr(frappe.local, "request_ip", None) or frappe.session.user):
		audit("tolak", str(target)[:200], yang=aksi, alasan="reset-mandiri", mode=mode())


@frappe.whitelist(allow_guest=True, methods=["POST"])
def lupa_sandi(user: str) -> str:
	"""Override of Frappe's forgot-password (`reset_password`, hooks.py). Wherever 2FA is required it is
	refused for every address, existing or not (no oracle) and before any key is made: the e-mailed key would
	set a password outside our marker (leak-hunt N1). The answer is Frappe's own "not allowed" (HTTP 200;
	login.js writes it into the button, a 403 would be a red English dialog) plus `RESET_DITOLAK` under
	`TANDA_RESET` for bpt_login.bundle.js, the same for every address. Standalone (the demo) calls Frappe's
	own, rate limit included."""
	from frappe.core.doctype.user import user as user_frappe

	if wajib_2fa():
		_tolak_reset("reset_password", user if isinstance(user, str) else "")
		frappe.local.response[TANDA_RESET] = RESET_DITOLAK
		return "not allowed"
	return user_frappe.reset_password(user=user)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def perbarui_sandi(
	new_password: str, logout_all_sessions: int = 0, key: str | None = None, old_password: str | None = None
):
	"""Override of Frappe's `update_password` (hooks.py). Wherever 2FA is required both paths are refused
	before anything is written: the key path sets a password outside our marker (N1), and the old-password
	path signs in again without an OTP (`cek_login` would refuse after the password was committed);
	`ganti_sandi` is the way there. A presented key is cleared and committed, so it can't be replayed after a
	mode change. The answer is Frappe's own invalid link (410, which /update-password shows as a message)
	with `RESET_DITOLAK`. Standalone calls Frappe's own."""
	from frappe.core.doctype.user import user as user_frappe

	if wajib_2fa():
		if key and isinstance(key, str):
			from frappe.utils.data import sha256_hash

			pemilik = frappe.db.get_value("User", {"reset_password_key": sha256_hash(key)}, "name")
			if pemilik:
				_hapus_kunci(pemilik)
		_tolak_reset("update_password")
		frappe.local.response.http_status_code = 410
		return RESET_DITOLAK
	return user_frappe.update_password(
		new_password, logout_all_sessions=logout_all_sessions, key=key, old_password=old_password
	)


def _kedaluwarsa(tanda) -> bool:
	return bool(tanda) and now_datetime() - get_datetime(tanda) > timedelta(hours=JAM_SEMENTARA)


def perlu_ganti(user: str) -> bool:
	"""Boot's flag: the account has a temporary password that is still valid, so Desk shows the dialog. Asks the
	same question as the gate (`tolak_sesi`), so the dialog is up wherever the gate is."""
	if not wajib_2fa() or user in BEBAS:
		return False
	tanda = _tanda(user)
	return bool(tanda) and not _kedaluwarsa(tanda)


def _gerbang_sandi(user: str):
	"""While the marker is set the server refuses every request but the change, logging out and the Desk shell. Fail
	closed: a request it can't classify is refused. An expired marker ends the session (the password no longer signs
	in, so neither may a session opened with it)."""
	tanda = _tanda(user)
	if not tanda:
		return
	if _kedaluwarsa(tanda):
		_tolak_user(user, "akun-sesi", set(), "akun-sandi-kedaluwarsa")
		frappe.throw(TOLAK, frappe.AuthenticationError)
	from bpt.blokir import panggilan

	jenis, nama, _ = panggilan()
	if jenis == "method" and nama in METODE_SANDI:
		return
	if jenis == "web" and (
		nama in HALAMAN_SANDI_PERSIS
		or any(nama == p or nama.startswith(p + "/") for p in HALAMAN_SANDI)
		or nama.startswith("/assets/")
	):
		return
	replikasi.audit_terbatas(
		"akun-sandi", user, hasil="tolak:akun-sandi-sementara", user=user, path=replikasi.jalur()
	)
	frappe.throw(TOLAK_SANDI, frappe.PermissionError)


def audit(aksi: str, target: str, **isi) -> None:
	"""One JSON line per action in sites/<site>/logs/bpt.akun.log: who, what, on whom, never a password."""
	if {"sandi", "pwd", "password", "pwd_baru", "pwd_lama", "sandi_baru", "sandi_lama"} & set(isi):
		raise ValueError("a password in an audit line")  # a real check: asserts vanish under python -O
	log = frappe.logger("bpt.akun", max_size=10_000_000, file_count=10)
	log.setLevel(logging.INFO)
	info = {"aksi": aksi, "target": target, "oleh": frappe.session.user, "waktu": str(now_datetime()), **isi}
	if getattr(frappe.local, "request", None):
		info["ip"] = getattr(frappe.local, "request_ip", None)
	log.info(json.dumps(info, separators=(",", ":"), default=str))


def _terbatas(jenis: str, user: str) -> bool:
	"""True once per user and kind per JENDELA_TOLAK: a refused caller can loop, and a line each would flush the log."""
	kunci = frappe.cache.make_key(f"bpt_akun_tolak:{jenis}:{user}")
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, replikasi.JENDELA_TOLAK)
	return n == 1


def _tidak(aksi: str, target, alasan: str):
	"""The one refusal text; the method, the target and a reason code go to the audit log (throttled)."""
	if _terbatas(f"{aksi}:{alasan}", frappe.session.user):
		audit("tolak", str(target)[:200], yang=aksi, alasan=alasan)
	frappe.throw(TIDAK, frappe.PermissionError)


def _tertutup(aksi: str):
	"""Wrap a method whose arguments or locals hold a password. `frappe.log_error` would store the request's form (and
	Sentry the raw one) and Frappe's error snapshot the locals, so nothing here calls it: the error is cut to its class
	name, written to bpt.akun.log, and the client gets a 417 with a generic text. Our own refusals pass untouched; the
	method's writes are undone (savepoint). The password arguments are also named `pwd_*`, which Frappe's log sanitizer
	masks wherever a form dict is logged anyway.

	Everything that can fail runs inside the `try` (leak hunt 2026-11-19): the savepoint, the method, and a decorator
	under this one (Kunci API's `rate_limit`, which reads Redis). The `pwd_*` values leave `form_dict` first (Frappe
	already passed them as arguments), and the arguments are dropped before the generic error, so neither a failing
	Redis nor a failing database leaves a password in a frame or form that Frappe's error snapshot stores. The callers
	above (frappe.call, the whitelist's type check) still hold the arguments; Frappe snapshots only a 5xx, never this
	417, except with developer_mode on, which bpt sites never set (CLAUDE.md)."""

	def hias(fn):
		@functools.wraps(fn)
		def bungkus(*a, **k):
			for n in [n for n in frappe.form_dict or {} if str(n).startswith("pwd_")]:
				frappe.form_dict.pop(n, None)
			try:
				frappe.db.savepoint("akun_aksi")
				return fn(*a, **k)
			except (frappe.ValidationError, frappe.PermissionError) as e:
				# a refusal (ours, rate_limit's) passes; a 5xx one (QueueOverloaded from an enqueue) would be
				# snapshotted with every frame's locals, so it gets the generic answer
				if getattr(e, "http_status_code", 500) < 500:
					raise
				nama = type(e).__name__
			except Exception as e:
				nama = type(e).__name__
			a = k = None  # the error snapshot reads this frame's locals
			try:
				frappe.db.rollback(save_point="akun_aksi")
			except Exception:
				try:
					frappe.db.rollback()  # the savepoint itself failed: undo the whole request
				except Exception:
					pass
			try:
				audit("galat", aksi, jenis=nama)
			except Exception:
				pass
			frappe.throw("Gagal memproses. Coba lagi.", frappe.ValidationError)

		return bungkus

	return hias


def _kunci_user(user: str):
	"""Lock the User row until the transaction ends: several methods write the marker, simpan_user saves the row."""
	frappe.db.get_value("User", user, "name", for_update=True)


def _bersih_boot(user: str):
	"""The cached boot still holds the old `bpt_sandi_sementara`: drop it now and again after the commit (a request
	running meanwhile may cache it anew)."""
	frappe.cache.hdel("bootinfo", user)
	frappe.db.after_commit.add(lambda: frappe.cache.hdel("bootinfo", user))


def _lupa_login_otp(user: str):
	"""Drop the user's in-progress OTP sign-ins: Frappe keeps `<tmp_id>_usr/_pwd/_otp_secret/_token` (raw keys, tmp_id
	8 characters) for a few minutes, and one started before a reset or a new password must not finish. The whole cache
	keyspace is scanned (SCAN in batches of 1000, a few ms per thousand keys; it runs only on an admin's click or a
	password change), never cut short: an error propagates, and the callers run under `_tertutup`, so the action
	fails and rolls back instead of reporting a revocation that stopped halfway. A per-user "invalid before" time
	checked at sign-in would not need the scan, but Frappe does not keep when the password step started (only the
	keys, which expire), so the scan stays. The keys carry no site name and the cache Redis may be shared by a bench's
	sites, so a site with the same e-mail loses an in-progress sign-in too (the user just signs in again): accepted."""
	for kunci in frappe.cache.scan_iter(match="????????_usr", count=1000):
		if frappe.safe_decode(frappe.cache.get(kunci)) == user:
			dasar = frappe.safe_decode(kunci)[: -len("_usr")]
			for akhiran in ("_usr", "_pwd", "_otp_secret", "_token"):
				frappe.cache.delete(dasar + akhiran)


def _jaga_admin(aksi: str, target="") -> str:
	"""First line of every method: the copy or the cloud (Abel 2026-11-24), and an Admin Pertamina (Administrator is
	the bench's own). On the cloud also one whose sign-in Setelan Akses allows (a session that outlived the switch)."""
	pengguna = frappe.session.user
	if mode() not in MODE_ADMIN:
		_tidak(aksi, target, "mode")
	if pengguna == "Guest":
		_tidak(aksi, target, "tamu")
	if pengguna != "Administrator" and ADMIN not in peran_user(pengguna):
		_tidak(aksi, target, "bukan-admin")
	if pengguna != "Administrator" and user_terlarang(pengguna):
		_tidak(aksi, target, "login")
	return pengguna


def _email(nilai, aksi: str) -> str:
	"""A normalised address. Administrator and Guest are named before the format check, so they get the refusal text."""
	if not isinstance(nilai, str):
		frappe.throw("Email tidak valid.", frappe.ValidationError)
	nilai = nilai.strip().lower()
	if nilai in ("administrator", "guest"):
		_tidak(aksi, nilai, "standar")
	if len(nilai) > 140 or not RE_EMAIL.match(nilai):
		frappe.throw("Email tidak valid.", frappe.ValidationError)
	return nilai


def _nama(nilai) -> str:
	from bpt.utils import NAMA_HTML

	if not isinstance(nilai, str):
		frappe.throw("Nama tidak valid.", frappe.ValidationError)
	nilai = nilai.strip()
	if not nilai or len(nilai) > 140 or RE_KONTROL.search(nilai) or any(c in nilai for c in NAMA_HTML):
		frappe.throw(
			"Nama tidak valid: 1 sampai 140 karakter, tanpa tanda < > \" ' & `.", frappe.ValidationError
		)
	return nilai


def _aktif(nilai) -> int:
	if isinstance(nilai, bool):
		return int(nilai)
	if nilai in (0, 1, "0", "1"):
		return int(nilai)
	frappe.throw("Status aktif tidak valid.", frappe.ValidationError)


def _kelola(user: str) -> bool:
	"""Whether Admin Pertamina may manage this account: it holds at least one role and every one is among the copy's
	three. Judged from the database's own Has Role rows (a role written with SQL counts)."""
	roles = peran_user(user)
	return user not in BEBAS and bool(roles) and roles <= set(PERAN_SALINAN)


def _target(email: str, aksi: str) -> str:
	"""The stored name of an account an admin may manage; anything else (missing, Administrator, System Manager, the
	replication user, an owner, a plain desk user) is the same refusal, so the answer is no oracle for who exists."""
	nama = frappe.db.get_value("User", email, "name")
	if not nama or not _kelola(nama):
		_tidak(aksi, email, "target")
	return nama


def _peer(target: str) -> bool:
	"""Another Admin Pertamina (the spec is silent on admins managing admins: allowed, audited)."""
	return target != frappe.session.user and ADMIN in peran_user(target)


def _peran_utama(roles) -> str:
	return next(r for r in (ADMIN, peran.PERTAMINA_MOR, peran.PERTAMINA) if r in roles)


def _roles_untuk(peran_baru: str) -> list[dict]:
	"""An Admin Pertamina also holds Pertamina (it reads the BPTs); the others exactly their one role."""
	return [{"role": r} for r in ((ADMIN, peran.PERTAMINA) if peran_baru == ADMIN else (peran_baru,))]


def _akhiri_sesi_lain(user: str):
	"""End the user's other sessions (keeps the one making this request)."""
	for sid in frappe.db.sql_list(
		"select sid from `tabSessions` where user = %s and sid != %s", [user, frappe.session.sid or ""]
	):
		frappe.db.sql("delete from `tabSessions` where sid = %s", [sid])
		frappe.cache.hdel("session", sid)


def beri_sandi_sementara(email: str, pwd: str | None = None) -> str:
	"""A temporary password, the marker, no reset key, no old session, no OTP sign-in in progress; an account
	not enrolled yet also loses its OTP secret (one /login showed with an earlier password dies with it).
	Without `pwd` it is random (secrets.token_urlsafe(12): 16 characters); with `pwd` (typed on the Bengkel
	Baru screen, Abel 2026-11-06) that password, refused before any write when `sandi_lemah` refuses it (its
	text only, never the password). Returns the password used, once; nothing logs it. No target checks: every
	caller (Admin Pertamina's screen, `buat_admin`, `reset_otp`, the owner's screen, `bengkel`) checks the
	target first."""
	from frappe.twofactor import clear_default, get_default
	from frappe.utils.password import update_password

	if pwd is not None:
		lemah = sandi_lemah(email, pwd) if isinstance(pwd, str) else "Sandi tidak valid."
		if lemah:
			frappe.throw(lemah, frappe.ValidationError)
	_kunci_user(email)
	pw = secrets.token_urlsafe(12) if pwd is None else pwd
	update_password(email, pw)
	ikat_sandi(email)
	frappe.db.set_value(
		"User", email, {FIELD_SANDI: now_datetime(), "reset_password_key": ""}, update_modified=False
	)
	if not get_default(f"{email}_otplogin"):
		clear_default(f"{email}_otpsecret")
	_akhiri_sesi([email])
	_lupa_login_otp(email)
	_bersih_boot(email)
	return pw


@frappe.whitelist(methods=["GET"])
def daftar() -> list[dict]:
	"""The accounts this screen manages, as the screen draws them."""
	_jaga_admin("daftar")
	kandidat = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "role": ("in", PERAN_SALINAN), "parent": ("not in", BEBAS)},
		pluck="parent",
	)
	if not kandidat:
		return []
	roles: dict[str, set] = {}
	for r in frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "parent": ("in", list(set(kandidat)))},
		fields=["parent", "role"],
	):
		roles.setdefault(r.parent, set()).add(r.role)
	boleh = [u for u, rs in roles.items() if rs <= set(PERAN_SALINAN)]
	hasil = []
	for u in frappe.get_all(
		"User",
		filters={"name": ("in", boleh or [""])},
		fields=["name", "full_name", "bpt_mor", "enabled", "last_login", "creation"],
		order_by="creation desc, name desc",  # newest first; the screen re-sorts (Abel 2026-12-22)
		limit_page_length=DAFTAR_MAKS,
	):
		hasil.append(
			{
				"email": u.name,
				"nama": u.full_name or "",
				"peran": _peran_utama(roles[u.name]),
				"mor": u.bpt_mor or "",
				"aktif": int(bool(u.enabled)),
				"login_terakhir": str(u.last_login) if u.last_login else None,
				"dibuat": str(u.creation),  # the screen's Urutkan Terbaru/Terlama
			}
		)
	return hasil


@frappe.whitelist(methods=["POST"])
def simpan_user(email: str, nama: str, peran: str, mor: str | None = None, aktif: int = 1) -> dict:
	"""Create or change one account: exactly one of the copy's three roles (an admin also Pertamina), a MOR for
	Pertamina MOR (cleared for the others, with the MOR's permissions), System User, no welcome mail (its reset key
	would skip the OTP). A new account has no password: `sandi_sementara` gives the first one."""
	from bpt import peran as modul_peran

	admin = _jaga_admin("simpan_user", email if isinstance(email, str) else "")
	email, nama, aktif = _email(email, "simpan_user"), _nama(nama), _aktif(aktif)
	if not isinstance(peran, str) or peran not in PERAN_SALINAN:
		frappe.throw("Peran tidak valid.", frappe.ValidationError)
	if peran == modul_peran.PERTAMINA_MOR:
		if not isinstance(mor, str) or mor not in {f"MOR {n}" for n in modul_peran.MOR}:
			frappe.throw("Pilih MOR untuk peran Pertamina MOR.", frappe.ValidationError)
	else:
		mor = None
	ada = frappe.db.get_value("User", email, "name")
	sebelum = None
	if ada:
		_target(email, "simpan_user")
		if ada == admin and (not aktif or peran != ADMIN):
			_tidak("simpan_user", ada, "diri-sendiri")  # an admin can't lock itself out
		_kunci_user(ada)
		lama = frappe.db.get_value("User", ada, ["first_name", "bpt_mor", "enabled"], as_dict=True)
		sebelum = {
			"peran": _peran_utama(peran_user(ada)),
			"mor": lama.bpt_mor or None,
			"aktif": int(bool(lama.enabled)),
			"nama": lama.first_name,
		}
		# a role, MOR or switch-on change; switching an account off stays open (the safe direction)
		if (sebelum["peran"], sebelum["mor"]) != (peran, mor) or (aktif and not sebelum["aktif"]):
			jaga_otp_pengelola("simpan_user", ada)
	peer = bool(ada) and _peer(ada)
	if ada:
		doc = frappe.get_doc("User", ada)
		doc.set("role_profiles", [])  # a profile would bring its roles back at validate
		doc.role_profile_name = None
		# save() writes every column: the marker is not this method's, so put back what the database holds under the
		# lock (a sandi_sementara that ran after the document was read must not be undone)
		doc.update(frappe.db.get_value("User", ada, STATUS_SANDI, for_update=True, as_dict=True))
	else:
		doc = frappe.new_doc("User")
		doc.email = email
	doc.first_name = nama
	doc.middle_name = doc.last_name = None
	doc.enabled = aktif
	doc.user_type = "System User"
	doc.send_welcome_email = 0
	doc.bpt_mor = mor
	doc.set("roles", _roles_untuk(peran))
	doc.flags.ignore_permissions = True  # the one place: the target and roles were checked above
	doc.save() if ada else doc.insert()
	if ada and (sebelum["peran"], sebelum["mor"]) != (peran, mor):
		# asked again on the new roles: moving a password-only account into a role with `otp` on, then giving it a
		# temporary password, let a password-only admin enrol its own phone (leak hunt 2026-12-20); the refusal
		# rolls the save back
		jaga_otp_pengelola("simpan_user", ada)
	if not mor:
		modul_peran._tulis(
			doc.name, set()
		)  # the MOR's Plant Floor and Workstation permissions go with the role
	if not aktif:
		_akhiri_sesi([doc.name])
	baru = {"peran": peran, "mor": mor, "aktif": aktif, "nama": nama}
	ubah = sorted(k for k in baru if sebelum and sebelum[k] != baru[k])
	audit("simpan_user", doc.name, **baru, baru_akun=not ada, sebelum=sebelum, berubah=ubah, peer=peer)
	return {
		"email": doc.name,
		"nama": nama,
		"peran": peran,
		"mor": mor or "",
		"aktif": aktif,
		"baru": not ada,
	}


@frappe.whitelist(methods=["POST"])
@_tertutup("sandi_sementara")
def sandi_sementara(email: str) -> str:
	"""A temporary password for the account, returned once. The account must change it at its next sign-in (the
	server enforces it, see the module docstring) and it stops signing in after `JAM_SEMENTARA` hours. Not for the
	admin itself (it has `ganti_sandi`: a marker on one's own account would only lock the admin out). An account not
	enrolled yet also gets a new OTP secret: one /login showed with an earlier password (`_qr_login`) dies with it."""
	_jaga_admin("sandi_sementara", email if isinstance(email, str) else "")
	email = _target(_email(email, "sandi_sementara"), "sandi_sementara")
	if email == frappe.session.user:
		_tidak("sandi_sementara", email, "diri-sendiri")
	jaga_otp_pengelola("sandi_sementara", email)
	peer = _peer(email)
	pw = beri_sandi_sementara(email)
	audit("sandi_sementara", email, peer=peer)
	return pw


@frappe.whitelist(methods=["POST"])
@_tertutup("reset_2fa")
def reset_2fa(email: str) -> None:
	"""Forget the account's OTP enrolment: its next sign-in shows a new QR on /login (`_qr_login`, no e-mail). Its
	sessions and any OTP sign-in in progress end."""
	_jaga_admin("reset_2fa", email if isinstance(email, str) else "")
	email = _target(_email(email, "reset_2fa"), "reset_2fa")
	jaga_otp_pengelola("reset_2fa", email)
	peer = _peer(email)
	lupakan_otp(email)
	audit("reset_2fa", email, peer=peer)


def lupakan_otp(user: str) -> None:
	"""Forget a user's OTP enrolment: the enrolment mark, the secret, the QR files, its sessions and any OTP
	sign-in in progress, so its next sign-in shows a new QR on /login (`_qr_login`). No checks and no audit:
	the callers (`reset_2fa`, `reset_otp`, the owner's screen) check the target and write their own line."""
	from frappe.twofactor import clear_default, delete_qrimage

	clear_default(f"{user}_otplogin")
	clear_default(f"{user}_otpsecret")
	delete_qrimage(user)
	_akhiri_sesi([user])
	_lupa_login_otp(user)


@_tertutup("buat_admin")
def buat_admin(email: str) -> str:
	"""Bench only (never whitelisted): the first Admin Pertamina of a copy, or of the cloud when Setelan Akses lets
	Admin Pertamina sign in there (`pasang.cloud` switches it on first), with the roles Admin Pertamina and Pertamina.
	Returns its temporary password; `bench --site <site> execute bpt.replikasi.akun.buat_admin --args '["a@b.id"]'`."""
	if mode() not in MODE_ADMIN:
		_tidak("buat_admin", email if isinstance(email, str) else "", "mode")
	if terlarang(r["role"] for r in _roles_untuk(ADMIN)):
		_tidak("buat_admin", email if isinstance(email, str) else "", "login")
	email = _email(email, "buat_admin")
	if frappe.db.exists("User", email):
		frappe.throw("Akun sudah ada.", frappe.ValidationError)
	doc = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": email.split("@")[0],
			"user_type": "System User",
			"send_welcome_email": 0,
			"roles": _roles_untuk(ADMIN),
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	pw = beri_sandi_sementara(doc.name)
	audit("buat_admin", doc.name)
	return pw


def daftar_otp_bench(user: str = "Administrator") -> dict:
	"""An enrolment from the bench only: a fresh OTP secret, stored the way Frappe stores it and marked enrolled,
	so /login asks for a code and never shows a QR. Returns the otpauth URI and the key once; nothing logs them.
	Administrator on the cloud (on the copy it enrols on /login, Abel 2026-10-29), and a developer whose password
	was typed at setup on both: a typed password has no temporary-password time limit, so it must not open the QR
	(leak hunt 2026-10-31; on the cloud `_boleh_daftar` would refuse it anyway)."""
	if mode() not in ("sumber", "salinan") or (user == "Administrator" and mode() != "sumber"):
		_tidak("reset_otp", user, "mode")
	import pyotp
	from frappe.twofactor import set_default
	from frappe.utils.password import encrypt

	kunci = pyotp.random_base32()
	set_default(f"{user}_otpsecret", encrypt(kunci))
	set_default(f"{user}_otplogin", 1)
	uri = pyotp.TOTP(kunci).provisioning_uri(
		user, issuer_name=frappe.get_system_settings("otp_issuer_name") or "PERTA PAS"
	)
	return {"uri": uri, "kunci": kunci}


@_tertutup("reset_otp")
def reset_otp(email: str = "Administrator") -> str | dict | None:
	"""Bench only (never whitelisted): forget one account's OTP enrolment on the cloud or the copy (a lost
	phone: an owner, a developer, Administrator). Its sessions and any sign-in in progress end; its next
	sign-in shows a new QR on /login (`_qr_login`). The screens' `reset_2fa` refuse Administrator, System
	Managers and owners. The account also gets a new temporary password, returned once (bench execute prints
	it; never logged): whoever knew the old one must not enrol first (leak-hunt R2), and on the cloud only a
	temporary password sees the QR. Administrator keeps its password: the temporary-password gate and
	`ganti_sandi` skip it, so its marker would never clear, and whoever runs the bench holds Administrator
	anyway. On the copy its next sign-in shows the QR (None is returned); on the cloud it never enrols over
	the web, so this enrols it here and returns `{"uri", "kunci"}` for the OTP app, once (fix round 2 F1). A
	machine account or the replication user (tokens only, no OTP) is "no account" like a missing one. `bench
	--site <site> execute bpt.replikasi.akun.reset_otp --args '["owner@example.id"]'`."""
	target = email if isinstance(email, str) else ""
	if mode() not in ("sumber", "salinan"):
		_tidak("reset_otp", target, "mode")
	if isinstance(email, str) and email.strip().lower() == "administrator":
		lupakan_otp("Administrator")
		if mode() == "salinan":
			audit("reset_otp", "Administrator")
			return None
		hasil = daftar_otp_bench()
		audit("reset_otp", "Administrator", kunci_baru=True)
		return hasil
	if email != "Administrator":
		if isinstance(email, str) and email.strip().lower() == "guest":
			frappe.throw("Akun tidak ada.", frappe.ValidationError)
		email = _email(email, "reset_otp")
		nama = frappe.db.get_value("User", email, "name")
		if (
			not nama
			or nama == "Guest"
			or peran_user(nama) & set(PERAN_PC)
			or replikasi.PERAN in peran_user(nama)
		):
			frappe.throw("Akun tidak ada.", frappe.ValidationError)
		email = nama
	lupakan_otp(email)
	pw = beri_sandi_sementara(email)
	audit("reset_otp", email, sandi_sementara_baru=True)  # bench execute commits
	return pw


def reset_otp_admin() -> dict | None:
	"""Bench only: `reset_otp("Administrator")`, kept for the runbooks that name it."""
	return reset_otp("Administrator")


def _skor_minimal() -> int:
	return max(SKOR_MIN, int(frappe.get_system_settings("minimum_password_score") or 0))


def sandi_lemah(user: str, pwd: str) -> str | None:
	"""Why this new password is refused, or None. Judged here whatever the System Settings say (pastikan also
	pins the policy on)."""
	from frappe.auth import MAX_PASSWORD_SIZE
	from frappe.utils.password_strength import test_password_strength

	if not SANDI_MIN <= len(pwd) <= MAX_PASSWORD_SIZE:
		return f"Sandi baru minimal {SANDI_MIN} karakter."
	dasar = [user, *(frappe.db.get_value("User", user, ["first_name", "last_name"]) or ())]
	if test_password_strength(pwd, [x for x in dasar if x]).get("score", 0) < _skor_minimal():
		return "Sandi terlalu mudah ditebak. Pakai campuran huruf, angka, dan simbol."
	return None


def setel_sandi_bench(user: str, pwd: str) -> None:
	"""Bench only (never whitelisted): the password a person typed at setup (`pasang.sandi_akhir`). Not a
	temporary one: any marker and fingerprint go, and every session and sign-in in progress ends. No checks but
	the caller's `sandi_lemah`; the password is never returned or logged."""
	from frappe.utils import today
	from frappe.utils.password import update_password

	_kunci_user(user)
	update_password(user, pwd)
	lepas_sandi(user)
	frappe.db.set_value(
		"User",
		user,
		{FIELD_SANDI: None, "last_password_reset_date": today(), "reset_password_key": ""},
		update_modified=False,
	)
	_akhiri_sesi([user])
	_lupa_login_otp(user)
	_bersih_boot(user)
	audit("sandi_diketik", user)


@frappe.whitelist(methods=["POST"])
@_tertutup("ganti_sandi")
def ganti_sandi(pwd_lama: str, pwd_baru: str) -> None:
	"""The signed-in user changes its own password (the old one is required). The only call, with logout, that a
	marked account may make; clears the marker and ends the user's other sessions. Frappe's own `update_password`
	signs in again, which the copy refuses without an OTP. Every refusal is a 417, never a 401: a 401 would log the
	user out (`app.py` clears the cookies), and the user could never change the password."""
	from frappe.auth import MAX_PASSWORD_SIZE
	from frappe.utils import today
	from frappe.utils.password import check_password, update_password

	user = frappe.session.user
	if not wajib_2fa() or user in BEBAS:  # wherever the gate is up, its one way out works
		_tidak("ganti_sandi", user, "mode")
	if not isinstance(pwd_lama, str) or not isinstance(pwd_baru, str) or not pwd_lama:
		frappe.throw("Sandi tidak valid.", frappe.ValidationError)
	if not SANDI_MIN <= len(pwd_baru) <= MAX_PASSWORD_SIZE:
		frappe.throw(f"Sandi baru minimal {SANDI_MIN} karakter.", frappe.ValidationError)
	if pwd_baru == pwd_lama:
		frappe.throw("Sandi baru harus berbeda dari yang lama.", frappe.ValidationError)
	kunci = frappe.cache.make_key(f"bpt_ganti_sandi:{user}")
	if int(frappe.cache.get(kunci) or 0) >= 10:  # ten wrong old passwords in ten minutes
		frappe.throw("Terlalu banyak percobaan. Coba lagi nanti.", frappe.ValidationError)
	try:
		check_password(user, pwd_lama)
	except frappe.AuthenticationError:
		if frappe.cache.incrby(kunci, 1) == 1 or frappe.cache.ttl(kunci) == -1:
			frappe.cache.expire(kunci, 600)
		# name the temporary password only while one is being changed (the marker is set)
		frappe.throw(
			"Sandi sementara salah." if _tanda(user) else "Sandi lama salah.", frappe.ValidationError
		)
	lemah = sandi_lemah(user, pwd_baru)
	if lemah:
		frappe.throw(lemah, frappe.ValidationError)
	_kunci_user(user)
	update_password(user, pwd_baru)
	lepas_sandi(user)
	frappe.db.set_value(
		"User",
		user,
		{FIELD_SANDI: None, "last_password_reset_date": today(), "reset_password_key": ""},
		update_modified=False,
	)
	_akhiri_sesi_lain(user)
	_lupa_login_otp(user)
	_bersih_boot(user)
	frappe.cache.delete(kunci)
	audit("ganti_sandi", user)


# Frappe's rate limit of login_via_key (5 an hour per IP); part 2 calls it three times a run
BATAS_KUNCI_LOGIN = "rl:frappe.www.login.login_via_key:*"
AKUN_UJI = tuple(f"cek-akun-{x}@contoh.invalid" for x in "abcdefghij")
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
	return {k: frappe.db.get_single_value("System Settings", k) for k in setelan_2fa("salinan")}


@contextmanager
def dua_faktor_uji(mode_uji: str = "sumber"):
	"""For `_check`s only (never running code): the System Settings and Role flags `pastikan` writes in
	`mode_uji`. On entry it writes them and COMMITS (with whatever the caller had pending), so real WSGI
	requests see the cloud's (or the copy's) 2FA. On exit it ROLLS BACK the caller's uncommitted work, then
	writes the previous values back and commits. It ends nobody's session (a real `pastikan` would end the
	developer's own)."""
	roles = sorted({r for rs in PERLU_2FA.values() for r in rs})
	setelan_awal = _pengaturan()
	flag_awal = {r: frappe.db.get_value("Role", r, "two_factor_auth") for r in roles}
	try:
		for k, v in setelan_2fa(mode_uji).items():
			frappe.db.set_single_value("System Settings", k, v)
		for r in PERLU_2FA[mode_uji]:
			frappe.db.set_value("Role", r, "two_factor_auth", 1)
		frappe.db.commit()
		frappe.clear_cache()
		yield
	finally:
		frappe.db.rollback()
		for k, v in setelan_awal.items():
			frappe.db.set_single_value("System Settings", k, v)
		for r, v in flag_awal.items():
			if v is not None:
				frappe.db.set_value("Role", r, "two_factor_auth", v or 0)
		frappe.db.commit()
		frappe.clear_cache()


def kode_otp_uji(rahasia: str) -> str:
	"""For `_check`s only: the current OTP code, never one about to expire. Frappe verifies a code without a
	window, so a code read in the last seconds of its 30 s step and checked in the next fails at random."""
	import time

	import pyotp

	sisa = 30 - time.time() % 30
	if sisa < 3:
		time.sleep(sisa + 0.2)
	return pyotp.TOTP(rahasia).now()


def daftar_otp_uji(email: str) -> str:
	"""For `_check`s only: mark `email` enrolled (no QR on /login) and return its OTP secret; commits."""
	from frappe.twofactor import get_otpsecret_for_, set_default

	set_default(f"{email}_otplogin", 1)
	rahasia = get_otpsecret_for_(email)
	frappe.db.commit()
	return rahasia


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
	# Admin SPBE (Abel 2026-12-22) is a cloud role: refused on the copy, 2FA-flagged and `otp`-switched on the cloud
	assert peran.ADMIN_SPBE in PERAN_CLOUD and peran.ADMIN_SPBE in PERLU_2FA["sumber"], "Admin SPBE missing from akun's tables"
	# Pemantau SPBE (Abel 2026-12-30) likewise, and its cloud sign-in needs the OTP at the defaults
	pantau = peran.PEMANTAU_SPBE
	assert pantau in PERAN_CLOUD and pantau in PERLU_2FA["sumber"], "Pemantau SPBE missing from akun's tables"
	from bpt import akses

	with konfig_uji(bpt_mode="sumber"):
		asli_baris, akses.baris = akses.baris, lambda: akses.BAWAAN
		try:
			assert _otp_peran({pantau}) and not _otp_peran({peran.ADMIN_SPBE}) and not _tanpa_login({pantau})
			akses.baris = lambda: {**akses.BAWAAN, pantau: frozenset()}
			assert _tanpa_login({pantau}) == {pantau}, "Pemantau SPBE signs in with its login switch off"
		finally:
			akses.baris = asli_baris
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
	ganti = hooks.get("override_whitelisted_methods") or {}
	for asal, ke in zip(METODE_RESET, ("lupa_sandi", "perbarui_sandi"), strict=True):
		assert (ganti.get(asal) or [None])[-1] == f"bpt.replikasi.akun.{ke}", (
			f"override_whitelisted_methods lacks {asal}: edit hooks.py, restart bench start, then clear-cache"
		)
	# N1: standalone (the demo) keeps Frappe's own forgot-password and change; every other mode refuses both
	from frappe.core.doctype.user import user as user_frappe

	asli_reset, asli_ubah, dipanggil = user_frappe.reset_password, user_frappe.update_password, []
	user_frappe.reset_password = lambda **k: dipanggil.append("reset") or "ok"
	user_frappe.update_password = lambda *a, **k: dipanggil.append("ubah") or "ok"
	try:
		with konfig_uji(bpt_mode=None):
			assert lupa_sandi("x@contoh.invalid") == "ok" and perbarui_sandi("x", key="k") == "ok"
		assert dipanggil == ["reset", "ubah"], f"standalone lost Frappe's own reset: {dipanggil}"
		# I1: Frappe's login.js has no 403 handler (a red English dialog on /login), so the refusal is its own
		# "not allowed" (HTTP 200, written into the button; bpt_login.bundle.js shows RESET_DITOLAK), the same
		# for every address; /update-password gets Frappe's 410 "invalid link" with our text
		for mode_uji in ("sumber", "salinan", "sumbr"):
			with konfig_uji(bpt_mode=mode_uji):
				for siapa in ("x@contoh.invalid", "Administrator"):
					frappe.local.response = frappe._dict()
					assert lupa_sandi(siapa) == "not allowed", f"{mode_uji}: forgot-password for {siapa}"
					assert frappe.local.response.get("http_status_code") in (None, 200)
					assert frappe.local.response.get(TANDA_RESET) == RESET_DITOLAK
				for arg in ({"key": "k"}, {"old_password": "y"}):
					frappe.local.response = frappe._dict()
					assert perbarui_sandi("x", **arg) == RESET_DITOLAK, f"{mode_uji}: update_password {arg}"
					assert frappe.local.response.get("http_status_code") == 410
		frappe.local.response = frappe._dict()
		assert dipanggil == ["reset", "ubah"], f"a 2FA mode reached Frappe's own reset: {dipanggil}"
	finally:
		user_frappe.reset_password, user_frappe.update_password = asli_reset, asli_ubah
	# the mode memory (`INGAT_MODE`) and Frappe's `__2fa` defaults are DefaultValue rows: no web method may
	# write them
	from frappe import client as frappe_client

	for nama in ("set_default", "clear_default", "set_global", "add_default"):
		fn = getattr(frappe_client, nama, None)
		assert fn is None or fn not in frappe.whitelisted, f"frappe.client.{nama} is whitelisted"

	tabel = ("User", "Has Role", "Role", "Custom DocPerm", "Sessions", "Role Profile", "Log Replikasi")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	awal = _pengaturan()
	role2fa = frappe.db.count("Role", {"two_factor_auth": 1})
	semua = {*PERAN_SALINAN, *PERAN_CLOUD}
	from bpt import perangkat

	assert perangkat.PERAN_SPBE in PERAN_CLOUD, "the copy must refuse a SPBE PC's account (PERAN_CLOUD)"
	assert set(PERAN_PC) == set(perangkat.JENIS.values()), "akun.PERAN_PC and perangkat.JENIS differ"
	lama_user = frappe.session.user
	lama_req, lama_form = getattr(frappe.local, "request", None), frappe.local.form_dict
	frappe.set_user("Administrator")
	try:
		# the rule: standalone allows everything, each mode refuses the other's roles, an unknown mode both
		from bpt import akses

		# the defaults (on-prem pending, Abel 2026-11-24): the cloud lets every role in; rolled back
		akses._tulis(akses.BAWAAN)
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang(semua) == set(), "at the defaults the cloud keeps Pertamina's three"
		# once on-prem is installed (`BAWAAN_ONPREM`): the cloud refuses Pertamina's three as before
		akses._tulis(akses.BAWAAN_ONPREM)
		assert terlarang(semua) == set()
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang(semua) == set(PERAN_SALINAN)
		with konfig_uji(bpt_mode="salinan"):
			assert terlarang(semua) == set(PERAN_CLOUD)
		# Setelan Akses `login` (Abel 2026-11-24): on the cloud each side is let in when one of its roles the user
		# holds has the switch on; one side's switch never opens the other side's roles; the copy is unchanged
		pt, mor, pem, op = peran.PERTAMINA, peran.PERTAMINA_MOR, peran.PEMILIK, peran.OPERATOR

		def dengan(**ubah):
			akses._tulis({r: akses.BAWAAN_ONPREM[r] ^ ({"login"} if r in ubah.values() else set()) for r in akses.ATUR})

		dengan(a=pt)
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang(semua) == set(), "Pertamina's switch on: no role refused"
			assert terlarang({mor}) == {mor} and terlarang({ADMIN}) == {ADMIN}, "MOR and Admin keep their own switch"
			assert terlarang({ADMIN, pt}) == set() and terlarang({pem, pt}) == set()
		with konfig_uji(bpt_mode="salinan"):
			assert terlarang(semua) == set(PERAN_CLOUD), "the copy ignores the switches"
		dengan(a=ADMIN)
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang({ADMIN, pt}) == set(), "an Admin Pertamina (also Pertamina) signs in on its switch"
			assert terlarang({pt}) == {pt}
		dengan(a=pem)
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang({pem}) == {pem}, "an owner with login off is refused on the cloud"
			assert terlarang({pem, op}) == set(), "an operator role with login on lets the user in"
			assert terlarang({pem, pt}) == {pem, pt}, "both sides off: both refused"
		akses._tulis(akses.BAWAAN_ONPREM)
		with konfig_uji(bpt_mode="sumber"):
			assert terlarang({pem, pt}) == {pt}, "an owner's switch never lets a Pertamina role in"
		with konfig_uji(bpt_mode=None):
			assert terlarang(semua) == set(), "standalone ignores the switches"
		akses._tulis(akses.BAWAAN_ONPREM)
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
		from frappe import twofactor
		from frappe.twofactor import should_run_2fa, two_factor_is_enabled_for_
		from werkzeug.test import EnvironBuilder
		from werkzeug.wrappers import Request

		import bpt.replikasi.akun as modul

		def minta_uji(path, verb="POST"):
			frappe.local.request = Request(EnvironBuilder(path=path, method=verb).get_environ())
			frappe.local.form_dict = frappe._dict()

		semua_2fa = sorted({r for rs in PERLU_2FA.values() for r in rs})

		def flag_2fa(roles):
			return {r: frappe.db.get_value("Role", r, "two_factor_auth") for r in roles}

		rahasia = "JBSWY3DPEHPK3PXP"  # not get_otpsecret_for_: it commits
		# standalone (Review Focus 4): none of the 2FA regime, exactly as before this plan
		flag_tunggal = flag_2fa(semua_2fa)
		pastikan()
		assert _pengaturan() == awal, "pastikan changed 2FA on a standalone site"
		assert flag_2fa(semua_2fa) == flag_tunggal, "pastikan changed a role's 2FA flag on a standalone site"
		assert not modul.wajib_2fa()
		pemilik_t = _user_uji(AKUN_UJI[3], peran.PEMILIK)
		frappe.local.request, frappe.local.form_dict = None, frappe._dict()
		cek_login(frappe._dict(user=pemilik_t.name))  # no request, no OTP: standalone signs in by password
		frappe.db.set_single_value("System Settings", "two_factor_method", "OTP App")  # rolled back
		twofactor.set_default(f"{pemilik_t.name}_otplogin", 1)  # enrolled: Frappe's own answer sends no mail
		v = twofactor.get_verification_obj(pemilik_t.name, 123456, rahasia)
		assert v == {"method": "OTP App", "setup": True}, f"standalone's OTP step is not Frappe's own: {v}"
		frappe.db.set_single_value("System Settings", "two_factor_method", awal["two_factor_method"])
		frappe.db.set_value("User", pemilik_t.name, FIELD_SANDI, now_datetime())
		assert not perlu_ganti(pemilik_t.name), "standalone raised the temporary-password gate"
		frappe.set_user(pemilik_t.name)
		minta_uji("/api/method/frappe.client.get_list")
		try:
			tolak_sesi()  # a no-op on a standalone site, marker or not
		finally:
			frappe.local.request, frappe.local.form_dict = None, frappe._dict()
			frappe.set_user("Administrator")
		frappe.delete_doc("User", pemilik_t.name, force=True, ignore_permissions=True)

		# the cloud (spec §7.2 A): the copy's 2FA regime with the cloud's own roles. Rolled back to the
		# savepoint afterwards, so the copy's block below starts from standalone's settings
		frappe.db.savepoint("akun_cloud_2fa")
		with konfig_uji(bpt_mode="sumber"):
			flag_pertamina = flag_2fa(PERAN_SALINAN)
			asli, dipanggil = modul._akhiri_sesi, []
			modul._akhiri_sesi = lambda *a, **k: dipanggil.append(1)
			try:
				pastikan()
				assert dipanggil == [1], (
					"pastikan did not end the old sessions when it turned 2FA on the cloud"
				)
				pastikan()
				assert dipanggil == [1], "pastikan ended the cloud's sessions again with nothing to change"
			finally:
				modul._akhiri_sesi = asli
			assert _pengaturan() == setelan_2fa("sumber"), _pengaturan()
			assert _pengaturan()["otp_issuer_name"] == "PERTA PAS Cloud", "the cloud's OTP issuer"
			# leak-hunt R4: a site that becomes the cloud with the 2FA settings already pinned (nothing to
			# change) still ends the sessions opened before, once: pastikan remembers the mode it last ran
			# under
			with konfig_uji(bpt_mode=None):
				pastikan()  # standalone forgets the mode
			assert _mode_2fa() is None, "standalone kept the remembered 2FA mode"
			dipanggil.clear()
			modul._akhiri_sesi = lambda *a, **k: dipanggil.append(1)
			try:
				pastikan()
				assert dipanggil == [1], "a tunggal -> sumber flip with 2FA already on kept the old sessions"
				pastikan()
				assert dipanggil == [1], "pastikan ended the sessions again in the same mode"
			finally:
				modul._akhiri_sesi = asli
			assert _mode_2fa() == "sumber"
			frappe.clear_cache()
			for r in PERLU_2FA["sumber"]:
				assert frappe.db.get_value("Role", r, "two_factor_auth") == 1, f"2FA off for {r} on the cloud"
			assert flag_2fa(PERAN_SALINAN) == flag_pertamina, "the cloud changed Pertamina's roles' 2FA flag"
			pemilik_c = _user_uji(AKUN_UJI[3], peran.PEMILIK)
			operator_c = _user_uji(AKUN_UJI[4], peran.OPERATOR)
			sysman_c = _user_uji(AKUN_UJI[5], SYSMAN)
			# the OTP per role (Abel 2026-12-20): Administrator and System Manager always; an owner or operator only
			# where Setelan Akses `otp` is on, off at the stored defaults (BAWAAN_ONPREM, written above)
			for u in (sysman_c.name, "Administrator"):
				assert two_factor_is_enabled_for_(u) and perlu_otp(u), f"2FA is off for {u} on the cloud"
			for u in (pemilik_c.name, operator_c.name):
				assert not two_factor_is_enabled_for_(u) and not perlu_otp(u), f"{u} needs the OTP with otp off"
			stok_c = _user_uji(AKUN_UJI[7], "Stock User")
			max_c = _user_uji(AKUN_UJI[8], peran.PEMILIK, peran.MAX)
			kosong_c = _user_uji(AKUN_UJI[9])
			assert not perlu_otp(max_c.name), "Paket Max beside an owner role asked the OTP"
			assert perlu_otp(stok_c.name), "a role outside Setelan Akses skipped the OTP (fail closed)"
			assert perlu_otp(kosong_c.name), "a user with no role skipped the OTP (fail closed)"
			_peran_sql(max_c.name, SYSMAN)
			assert perlu_otp(max_c.name), "an owner who is also System Manager skipped the OTP"
			_peran_sql(kosong_c.name, "Administrator")
			assert perlu_otp(kosong_c.name), "a user holding the role Administrator skipped the OTP"
			asli_terisi = akses._terisi
			akses._terisi = lambda: (_ for _ in ()).throw(RuntimeError("uji"))
			try:
				assert perlu_otp(pemilik_c.name), "an unreadable Setelan Akses skipped the OTP (fail closed)"
			finally:
				akses._terisi = asli_terisi
			with konfig_uji(bpt_mode=None):
				assert not perlu_otp(sysman_c.name) and not perlu_otp("Administrator"), "standalone asks no OTP"
			for m in ("salinan", "sumbr"):
				with konfig_uji(bpt_mode=m):
					assert perlu_otp(pemilik_c.name), f"{m} let an owner in without the OTP"
			# switched on for Pemilik BPT only: the owner needs it, the operator still not
			dengan_otp = {r: f | {"otp"} if r == pem else f for r, f in akses.BAWAAN_ONPREM.items()}
			akses._tulis(dengan_otp)
			assert perlu_otp(pemilik_c.name) and two_factor_is_enabled_for_(pemilik_c.name), "otp on: no OTP"
			assert not perlu_otp(operator_c.name), "the owner's switch reached the operator"
			assert perlu_otp(max_c.name)
			akses._tulis(akses.BAWAAN_ONPREM)
			assert not perlu_otp(pemilik_c.name)
			# the sign-in: a user who needs the OTP makes a session only on the request that verified one
			# (Administrator, System Manager, an owner with `otp` on); every user only on the password POST
			kasus = (
				(None, {}),
				("/api/method/login", {"usr": "x", "pwd": "x"}),  # a password alone
				(
					# a reset key: fields can't fake it
					"/api/method/frappe.core.doctype.user.user.update_password",
					{"otp": "123456", "tmp_id": "abc"},
				),
			)
			for u in (sysman_c.name, "Administrator"):
				for jalan, isian in kasus:
					frappe.local.request = frappe._dict(path=jalan) if jalan else None
					frappe.local.form_dict = frappe._dict(isian)
					frappe.flags.bpt_2fa_admin = False
					assert _ditolak(
						lambda u=u: cek_login(frappe._dict(user=u)), frappe.AuthenticationError, login=True
					), f"{u} signed in on the cloud without an OTP ({jalan})"
			# an owner with `otp` off: the password POST signs in, every side door stays refused
			for jalan, isian in (
				(None, {}),
				("/api/method/frappe.core.doctype.user.user.update_password", {"otp": "123456", "tmp_id": "abc"}),
				("/api/method/frappe.www.login.login_via_key", {"key": "x"}),
				("/api/method/frappe.core.doctype.user.user.impersonate", {"user": pemilik_c.name}),
				("/api/v2/method/login", {"usr": "x", "pwd": "x"}),
				("/api/method/login/x", {"usr": "x", "pwd": "x"}),
			):
				frappe.local.request = frappe._dict(path=jalan) if jalan else None
				frappe.local.form_dict = frappe._dict(isian)
				assert _ditolak(
					lambda: cek_login(frappe._dict(user=pemilik_c.name)), frappe.AuthenticationError, login=True
				), f"a password-only owner signed in by a side door ({jalan})"
			frappe.local.request = frappe._dict(path="/api/method/login", method="GET")
			frappe.local.form_dict = frappe._dict(usr=pemilik_c.name, pwd="x")
			assert _ditolak(
				lambda: cek_login(frappe._dict(user=pemilik_c.name)), frappe.AuthenticationError, login=True
			), "a password-only owner signed in by a GET (the password in access logs)"
			frappe.local.request = frappe._dict(path="/api/method/login", method="POST")
			cek_login(frappe._dict(user=pemilik_c.name))  # the password POST: fine with otp off
			# the mark follows what cek_login proved, not a second `perlu_otp` read: a switch flipped between them
			# leaves a password session unmarked, and tolak_sesi ends it
			urutan = iter([False])
			asli_perlu, asli_sesi = modul.perlu_otp, getattr(frappe.local, "session_obj", None)
			palsu = frappe._dict(
				user=pemilik_c.name, sid=frappe.generate_hash(), data=frappe._dict(data={}), update=lambda **k: None
			)
			frappe.local.session_obj = palsu
			modul.perlu_otp = lambda u: next(urutan, True)
			try:
				cek_login(frappe._dict(user=pemilik_c.name))
			finally:
				modul.perlu_otp, frappe.local.session_obj = asli_perlu, asli_sesi
			assert TANDA_OTP not in palsu.data.data, "a password session was marked by a second perlu_otp read"
			akses._tulis(dengan_otp)
			assert _ditolak(
				lambda: cek_login(frappe._dict(user=pemilik_c.name)), frappe.AuthenticationError, login=True
			), "an owner with otp on signed in by password alone"
			frappe.local.form_dict = frappe._dict(otp="123456", tmp_id="abc")
			# login() let the user in by password (the switch was off then) and `otp` went on before cek_login: junk
			# otp/tmp_id fields without the wrapper's note are no proof of an OTP
			frappe.flags.bpt_2fa_ya = None
			assert _ditolak(
				lambda: cek_login(frappe._dict(user=pemilik_c.name)), frappe.AuthenticationError, login=True
			), "an OTP sign-in passed without login() having asked for the OTP"
			# the last answer was no (authenticate() asked yes, then login() no after a switch flip): no proof
			frappe.flags.bpt_2fa_ya = {pemilik_c.name: False}
			assert _ditolak(
				lambda: cek_login(frappe._dict(user=pemilik_c.name)), frappe.AuthenticationError, login=True
			), "an OTP sign-in passed although login()'s last answer was no OTP"
			frappe.flags.bpt_2fa_ya = {pemilik_c.name: True}  # Frappe's login() asked this user (the wrapper's note)
			cek_login(frappe._dict(user=pemilik_c.name))  # the OTP request: fine
			frappe.flags.bpt_2fa_ya = None
			from frappe import twofactor

			assert twofactor.two_factor_is_enabled_for_(pemilik_c.name), "the wrapper let an otp-on owner skip it"
			assert (frappe.flags.bpt_2fa_ya or {}).get(pemilik_c.name), "the wrapper left no note for _otp_lolos"
			frappe.flags.bpt_2fa_ya = None
			akses._tulis(akses.BAWAAN_ONPREM)
			# an open session: one without the OTP mark ends once its user needs the OTP (a check's set_user has
			# no real sid, so one is made up here; no Sessions row, so nothing is deleted)
			def sesi(user, ditandai):
				frappe.set_user(user)
				frappe.local.session.sid = frappe.generate_hash()
				frappe.local.session.data = frappe._dict({TANDA_OTP: 1} if ditandai else {})
				minta_uji("/api/method/frappe.client.get_list")

			try:
				sesi(pemilik_c.name, False)
				tolak_sesi()  # otp off: the password session goes on
				frappe.set_user("Administrator")
				akses._tulis(dengan_otp)
				sesi(pemilik_c.name, False)
				assert _ditolak(tolak_sesi, frappe.AuthenticationError), "otp on: a password session went on"
				sesi(pemilik_c.name, True)
				tolak_sesi()  # an OTP session goes on
				frappe.set_user("Administrator")
				akses._tulis(akses.BAWAAN_ONPREM)
				for u in (sysman_c.name, max_c.name, "Administrator"):
					sesi(u, False)
					assert _ditolak(tolak_sesi, frappe.AuthenticationError), f"{u}'s session without an OTP went on"
					sesi(u, True)
					tolak_sesi()
					frappe.set_user("Administrator")
			finally:
				frappe.set_user("Administrator")
			# a manager signed in by password alone resets nobody who needs the OTP (it could enrol its own phone
			# there): Admin Pertamina with `otp` off against a Pertamina MOR account with `otp` on
			akses._tulis({r: f | {"otp"} if r == peran.PERTAMINA_MOR else f for r, f in akses.BAWAAN.items()})
			admin_c = _user_uji(AKUN_UJI[6], ADMIN, peran.PERTAMINA)
			mor_c = _user_uji(AKUN_UJI[7], peran.PERTAMINA_MOR, bpt_mor="MOR 3")
			assert perlu_otp(mor_c.name) and not perlu_otp(admin_c.name)
			try:
				for fn in (
					lambda: sandi_sementara(mor_c.name),
					lambda: reset_2fa(mor_c.name),
					lambda: simpan_user(mor_c.name, "Cek Akun", peran.PERTAMINA),
				):
					sesi(admin_c.name, False)
					assert _ditolak(fn, frappe.PermissionError, teks=TIDAK), "a password-only admin reset an OTP account"
				sesi(admin_c.name, False)
				simpan_user(mor_c.name, "Cek Akun Baru", peran.PERTAMINA_MOR, "MOR 3")  # the name alone: open
				sesi(admin_c.name, True)
				assert sandi_sementara(mor_c.name), "an OTP-marked admin was refused"
				reset_2fa(mor_c.name)
				# into a role with `otp` on: judged on the new roles too (a password-only admin moved a password-only
				# account in, then gave it a temporary password and enrolled its own phone)
				simpan_user(mor_c.name, "Cek Akun Baru", peran.PERTAMINA)  # an OTP-marked admin moves it out
				assert not perlu_otp(mor_c.name)
				sesi(admin_c.name, False)
				frappe.db.savepoint("pindah_otp")
				assert _ditolak(
					lambda: simpan_user(mor_c.name, "Cek Akun Baru", peran.PERTAMINA_MOR, "MOR 3"),
					frappe.PermissionError,
					teks=TIDAK,
				), "a password-only admin moved an account into a role with otp on"
				frappe.db.rollback(save_point="pindah_otp")
				assert not perlu_otp(mor_c.name), "the refused move kept the new role"
			finally:
				frappe.set_user("Administrator")
				akses._tulis(akses.BAWAAN_ONPREM)
			# the verified-OTP request again, for Administrator below
			frappe.local.request = frappe._dict(path="/api/method/login")
			frappe.local.form_dict = frappe._dict(otp="123456", tmp_id="abc")
			frappe.flags.bpt_2fa_admin = False
			assert _ditolak(
				lambda: cek_login(frappe._dict(user="Administrator")), frappe.AuthenticationError, login=True
			), "Administrator signed in on the cloud with no OTP step asked (fresh worker)"
			frappe.flags.bpt_2fa_admin = False
			assert should_run_2fa("Administrator") and frappe.flags.bpt_2fa_admin  # what login() does first
			cek_login(frappe._dict(user="Administrator"))
			frappe.flags.bpt_2fa_admin = False
			# a session the bench makes itself skips the OTP for anyone, never the machine refusal
			pc_c = _user_uji(AKUN_UJI[6])
			_peran_sql(pc_c.name, akun_pc.PERAN)
			frappe.local.request, frappe.local.form_dict = None, frappe._dict()
			frappe.flags.bpt_sesi_bench = True
			try:
				cek_login(frappe._dict(user=pemilik_c.name))
				cek_login(frappe._dict(user="Administrator"))
				assert _ditolak(
					lambda: cek_login(frappe._dict(user=pc_c.name)), frappe.AuthenticationError, login=True
				), "a machine signed in by a bench session on the cloud"
				# a SPBE PC's account (Gate SPBE) is refused the same way (Task 2.2b)
				spbe_c = _user_uji("cek-akun-spbe@contoh.invalid")
				_peran_sql(spbe_c.name, "Gate SPBE")
				assert _ditolak(
					lambda: cek_login(frappe._dict(user=spbe_c.name)), frappe.AuthenticationError, login=True
				), "a Gate SPBE account signed in by a bench session on the cloud"
			finally:
				frappe.flags.bpt_sesi_bench = False
			# the QR on /login goes only to a fresh temporary password on the cloud (leak-hunt R1: every cloud
			# account is unenrolled when 2FA turns on, and an old or demo password must not enrol a phone); an
			# expired one gets no secret either. Administrator never enrols over the web on the cloud (fix
			# round 2 F1): only the bench's reset_otp gives it a key
			frappe.local.request = frappe._dict(path="/api/method/login")
			frappe.local.request_ip = "10.9.9.9"
			twofactor.clear_default(f"{pemilik_c.name}_otplogin")
			frappe.db.set_value("User", pemilik_c.name, FIELD_SANDI, None)
			v = twofactor.get_verification_obj(pemilik_c.name, 123456, rahasia)
			assert "qrcode" not in v and "prompt" not in v, f"an old cloud password enrolled a phone: {v}"
			with konfig_uji(bpt_mode="sumbr"):
				assert not _boleh_daftar(pemilik_c.name), "an unknown mode let an old password enrol"
			beri_sandi_sementara(pemilik_c.name)
			v = twofactor.get_verification_obj(pemilik_c.name, 123456, rahasia)
			assert (v.get("qrcode") or {}).get("kunci") == rahasia and "prompt" not in v, (
				f"a fresh temporary password got no QR on the cloud: {v}"
			)
			# leak-hunt N1: the marker says a temporary password was issued, not that this password is it.
			# One set outside beri_sandi_sementara/ganti_sandi (a reset key, the User form, SQL) enrols none
			from frappe.utils.password import update_password as sandi_luar

			sandi_luar(pemilik_c.name, frappe.generate_hash(length=20))
			assert _tanda(pemilik_c.name), "the marker went with the outside password (the case needs it)"
			v = twofactor.get_verification_obj(pemilik_c.name, 123456, rahasia)
			assert "qrcode" not in v and "prompt" not in v, (
				f"a password set outside our functions got the QR while the marker was fresh: {sorted(v)}"
			)
			beri_sandi_sementara(pemilik_c.name)
			assert twofactor.get_verification_obj(pemilik_c.name, 123456, rahasia).get("qrcode"), (
				"a new temporary password after an outside change got no QR"
			)
			# Bengkel Baru: a typed temporary password. A weak one is refused before any write (password,
			# fingerprint and marker untouched); a good one is stored as given, marked and bound, never logged
			import glob

			from frappe.utils.password import check_password

			sidik_awal, tanda_awal = _sidik_sandi(pemilik_c.name), _tanda(pemilik_c.name)
			assert _ditolak(lambda: beri_sandi_sementara(pemilik_c.name, "pendek"), teks=None), (
				"a weak typed temporary password was accepted"
			)
			assert _sidik_sandi(pemilik_c.name) == sidik_awal and _tanda(pemilik_c.name) == tanda_awal, (
				"a refused typed password changed the password or the marker"
			)
			frappe.db.set_value("User", pemilik_c.name, FIELD_SANDI, None)
			diketik = "Kuda-Lari-Pagi-73"
			assert beri_sandi_sementara(pemilik_c.name, diketik) == diketik, "the typed password was not used"
			assert _tanda(pemilik_c.name), "a typed temporary password set no marker"
			assert _sandi_terikat(pemilik_c.name), "a typed temporary password is not bound (no QR)"
			check_password(pemilik_c.name, diketik)
			for f in glob.glob(frappe.get_site_path("logs", "bpt.akun.log*")):
				with open(f) as berkas:
					assert diketik not in berkas.read(), f"the typed temporary password is in {f}"
			assert not _boleh_daftar("Administrator"), "Administrator could enrol over the web on the cloud"
			twofactor.clear_default("Administrator_otplogin")
			v = twofactor.get_verification_obj("Administrator", 123456, rahasia)
			assert "qrcode" not in v and "prompt" not in v, (
				f"/login offered Administrator's QR on the cloud: {v}"
			)
			with konfig_uji(bpt_mode="sumbr"):
				assert not _boleh_daftar("Administrator"), (
					"an unknown mode let Administrator enrol over the web"
				)
			frappe.db.set_value(
				"User", pemilik_c.name, FIELD_SANDI, now_datetime() - timedelta(hours=JAM_SEMENTARA + 1)
			)
			v = twofactor.get_verification_obj(pemilik_c.name, 123456, rahasia)
			assert "qrcode" not in v and "prompt" not in v, "an expired temporary password got the OTP secret"
			frappe.local.request_ip = None
			# the temporary-password gate holds on the cloud too; ganti_sandi passes it
			frappe.db.set_value("User", pemilik_c.name, FIELD_SANDI, now_datetime())
			assert perlu_ganti(pemilik_c.name), "no temporary-password dialog on the cloud"
			frappe.set_user(pemilik_c.name)
			try:
				minta_uji("/api/method/frappe.client.get_list")
				assert _ditolak(tolak_sesi, frappe.PermissionError, TOLAK_SANDI), (
					"a marked owner's Desk call passed the gate on the cloud"
				)
				minta_uji(f"/api/method/{GANTI}")
				tolak_sesi()  # the way out
			finally:
				frappe.local.request, frappe.local.form_dict = None, frappe._dict()
				frappe.set_user("Administrator")
		frappe.db.rollback(save_point="akun_cloud_2fa")
		frappe.clear_cache()
		assert _pengaturan() == awal and flag_2fa(semua_2fa) == flag_tunggal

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
			# Setelan Akses: with Pertamina's `login` on the cloud keeps a Pertamina account (saved, signed in, per
			# request); MOR keeps its own switch; switched off again, the same account is refused at both doors
			dengan(a=pt)
			pt_uji = _user_uji(AKUN_UJI[7], pt)
			assert _ditolak(lambda: _user_uji(AKUN_UJI[8], mor)), "a MOR user was saved with only Pertamina's switch on"
			lm_pt = frappe._dict(user=pt_uji.name)
			frappe.flags.bpt_sesi_bench = True
			try:
				cek_login(lm_pt)
			finally:
				frappe.flags.bpt_sesi_bench = False
			frappe.set_user(pt_uji.name)
			frappe.local.request = frappe._dict(path="/app")
			try:
				tolak_sesi()
			finally:
				frappe.local.request = None
				frappe.set_user("Administrator")
			# leak hunt RISK 1: a copy connected to a cloud whose switches were stored with Pertamina's `login` on
			# keeps Pertamina off the cloud at once, whatever the switch says (sign-in, open session, the screen)
			akses._tulis(akses.BAWAAN)
			with konfig_uji(bpt_replikasi_klien={"klien@contoh.invalid": {}}):
				assert terlarang({pt}) == {pt} and terlarang({mor, ADMIN}) == {mor, ADMIN}, (
					"a connected copy left Pertamina's roles on the cloud"
				)
				assert terlarang({pem, op}) == set(), "a connected copy refused the cloud's own roles"
				frappe.flags.bpt_sesi_bench = True
				try:
					assert _ditolak(lambda: cek_login(lm_pt), frappe.AuthenticationError, login=True), (
						"cek_login let a Pertamina user in with a copy connected"
					)
				finally:
					frappe.flags.bpt_sesi_bench = False
				frappe.set_user(pt_uji.name)
				frappe.local.request = frappe._dict(path="/app")
				try:
					assert _ditolak(tolak_sesi, frappe.AuthenticationError), "tolak_sesi kept Pertamina with a copy connected"
				finally:
					frappe.local.request = None
					frappe.set_user("Administrator")
				assert "login" in akses.daftar()["terkunci_peran"][pt], "login not locked for Pertamina with a copy"
				try:
					akses.simpan.__wrapped__(json.dumps({pt: sorted(akses.BAWAAN[pt])}))
				except frappe.ValidationError:
					frappe.clear_messages()
					raise AssertionError("simpan refused a save that keeps the stored login") from None
				akses._tulis(akses.BAWAAN_ONPREM)
				assert _ditolak(lambda: akses.simpan.__wrapped__(json.dumps({pt: sorted(akses.BAWAAN[pt])})), teks=None), (
					"simpan turned Pertamina's login on with a copy connected"
				)
			akses._tulis(akses.BAWAAN_ONPREM)
			assert _ditolak(lambda: cek_login(lm_pt), frappe.AuthenticationError, login=True), (
				"cek_login let a Pertamina user in with its switch off"
			)
			frappe.set_user(pt_uji.name)
			frappe.local.request = frappe._dict(path="/app")
			try:
				assert _ditolak(tolak_sesi, frappe.AuthenticationError), "tolak_sesi kept a switched-off Pertamina user"
			finally:
				frappe.local.request = None
				frappe.set_user("Administrator")
			# fix round 1: an Admin Pertamina (its own `login` on) still deactivates that user after Pertamina's switch
			# went off, and cannot enable it again
			dengan(a=ADMIN)
			adm_uji = _user_uji(AKUN_UJI[8], ADMIN, pt)
			frappe.set_user(adm_uji.name)
			try:
				simpan_user(pt_uji.name, "Cek Akun", pt, aktif=0)
				assert not frappe.db.get_value("User", pt_uji.name, "enabled"), "the deactivation did not save"
				assert _ditolak(lambda: simpan_user(pt_uji.name, "Cek Akun", pt, aktif=1)), (
					"a Pertamina user was enabled again with its switch off"
				)
			finally:
				frappe.set_user("Administrator")
			assert not frappe.db.get_value("User", pt_uji.name, "enabled")
			akses._tulis(akses.BAWAAN_ONPREM)
			# leak hunt RISK 4: a disabled user is saved with a role it already held, never given a forbidden one
			with konfig_uji(bpt_replikasi_klien={"klien@contoh.invalid": {}}):
				mati = _user_uji(AKUN_UJI[9], pem)
				mati.enabled = 0
				mati.save(ignore_permissions=True)
				mati.append("roles", {"role": pt})
				assert _ditolak(lambda: mati.save(ignore_permissions=True)), "a disabled user gained Pertamina on the cloud"
				assert pt not in peran_user(mati.name)
				frappe.delete_doc("User", mati.name, force=True, ignore_permissions=True)
			frappe.delete_doc("User", adm_uji.name, force=True, ignore_permissions=True)
			frappe.delete_doc("User", pt_uji.name, force=True, ignore_permissions=True)
			# owner on the cloud: the role rule lets it in (its OTP is replayed above; a bench session skips
			# it)
			frappe.flags.bpt_sesi_bench = True
			try:
				cek_login(lm)
				# Administrator and Guest are never refused a role, whatever Has Role says
				for nama in ("Administrator", "Guest"):
					cek_login(frappe._dict(user=nama))
					assert user_terlarang(nama) == set()
			finally:
				frappe.flags.bpt_sesi_bench = False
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
			assert _pengaturan() == setelan_2fa("salinan"), _pengaturan()
			assert _pengaturan()["otp_issuer_name"] == "PERTA PAS"
			assert DUA_FAKTOR["force_user_to_reset_password"] == 0, "a reset key would sign in without an OTP"
			frappe.clear_cache()
			for r in PERLU_2FA["salinan"]:
				assert frappe.db.get_value("Role", r, "two_factor_auth") == 1, r
			assert two_factor_is_enabled_for_(mor.name), "2FA is off for a Pertamina MOR user after pastikan"
			assert two_factor_is_enabled_for_(sysman.name), "2FA is off for a System Manager on the copy"
			assert two_factor_is_enabled_for_(stok.name), "2FA is off for an ordinary desk user on the copy"
			assert two_factor_is_enabled_for_("Administrator"), "Administrator skips the OTP on the copy"
			assert frappe.db.get_value("Role", peran.PEMILIK, "two_factor_auth") in (0, None), (
				"2FA turned on for owners on the copy"
			)
			pastikan()  # idempotent
			assert _pengaturan() == setelan_2fa("salinan")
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
			# Administrator: the OTP too (Abel 2026-10-29), however its 2FA flags stand; only the bench's own session
			# (a flag no request can set) skips it
			for jalan, isian in (
				(None, {}),
				("/api/method/login", {"usr": "Administrator", "pwd": "x"}),
				(
					"/api/method/frappe.core.doctype.user.user.update_password",
					{"otp": "123456", "tmp_id": "abc"},
				),
			):
				frappe.local.request = frappe._dict(path=jalan) if jalan else None
				frappe.local.form_dict = frappe._dict(isian)
				assert _ditolak(
					lambda: cek_login(frappe._dict(user="Administrator")),
					frappe.AuthenticationError,
					login=True,
				), f"Administrator signed in on the copy without an OTP ({jalan})"
			frappe.local.request = frappe._dict(path="/api/method/login")
			frappe.local.form_dict = frappe._dict(usr="Administrator", pwd="x", otp="1", tmp_id="x")
			# a fresh worker: Frappe's login() asked the unwrapped check (no OTP step), only cek_login's import
			# installed the wrapper; the note is missing, so it fails closed (leak-hunter 2026-10-29)
			frappe.flags.bpt_2fa_admin = False
			assert _ditolak(
				lambda: cek_login(frappe._dict(user="Administrator")), frappe.AuthenticationError, login=True
			), "Administrator signed in with otp/tmp_id fields but no OTP step (fresh worker)"
			assert "bpt.replikasi.akun.pasang_2fa" in (frappe.get_hooks("before_login") or []), (
				"before_login lacks akun.pasang_2fa: a fresh worker skips Administrator's OTP step"
			)
			frappe.flags.bpt_2fa_admin = False
			from frappe.twofactor import should_run_2fa

			assert should_run_2fa("Administrator") and frappe.flags.bpt_2fa_admin  # what login() does first
			cek_login(frappe._dict(user="Administrator"))  # the OTP request after login() asked: fine
			frappe.flags.bpt_2fa_admin = False
			frappe.local.request, frappe.local.form_dict = None, frappe._dict()
			frappe.flags.bpt_sesi_bench = True
			try:
				cek_login(frappe._dict(user="Administrator"))
			finally:
				frappe.flags.bpt_sesi_bench = False
			frappe.local.request = frappe._dict(path="/api/method/login")
			frappe.local.form_dict, frappe.local.request_ip = frappe._dict(), "10.9.9.9"
			# a first OTP sign-in shows the QR on /login, never by e-mail; a stale or refused account gets no secret
			from frappe import twofactor

			assert getattr(twofactor.get_verification_obj, "bpt", False), (
				"the login QR wrapper is not installed"
			)
			assert "bpt_login.bundle.js" in (frappe.get_hooks("web_include_js") or []), (
				"/login lacks the QR script"
			)
			rahasia = "JBSWY3DPEHPK3PXP"  # not get_otpsecret_for_: it commits
			twofactor.clear_default(f"{mor.name}_otplogin")
			v = twofactor.get_verification_obj(mor.name, 123456, rahasia)
			assert v.get("setup") is False and "prompt" not in v, f"a first sign-in went the e-mail way: {v}"
			assert v["qrcode"]["kunci"] == rahasia and v["qrcode"]["svg"], "no QR on a first sign-in"
			frappe.db.set_value(
				"User", mor.name, FIELD_SANDI, now_datetime() - timedelta(hours=JAM_SEMENTARA + 1)
			)
			v = twofactor.get_verification_obj(mor.name, 123456, rahasia)
			assert "qrcode" not in v and "prompt" not in v, "an expired temporary password got the OTP secret"
			frappe.db.set_value("User", mor.name, FIELD_SANDI, None)
			# Frappe's post_login refusals (allowed IPs, login hours) come after the enrolment mark: no secret either
			for isian in ({"restrict_ip": "192.0.2.1"}, {"login_after": 23, "login_before": 1}):
				frappe.db.set_value("User", mor.name, isian)
				frappe.clear_document_cache("User", mor.name)
				v = twofactor.get_verification_obj(mor.name, 123456, rahasia)
				assert "qrcode" not in v, f"the QR went to a sign-in Frappe refuses after the OTP: {isian}"
				frappe.db.set_value(
					"User", mor.name, {"restrict_ip": None, "login_after": 0, "login_before": 0}
				)
				frappe.clear_document_cache("User", mor.name)
			assert twofactor.get_verification_obj(mor.name, 123456, rahasia).get("qrcode"), (
				"the QR is gone for good"
			)
			twofactor.set_default(f"{mor.name}_otplogin", 1)
			v = twofactor.get_verification_obj(mor.name, 123456, rahasia)
			assert v.get("setup") is True and "qrcode" not in v, f"an enrolled user saw the QR again: {v}"
			assert _boleh_daftar("Administrator")
			frappe.local.request_ip = None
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
		assert frappe.db.count(t) == sebelum[t], f"part 2 left rows in {t}: {sebelum[t]} -> {frappe.db.count(t)}"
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
	3. On the cloud: a System Manager with a Pertamina role written by SQL loses its API token.
	4. On the cloud (Review Focus 5): an owner's session opened by password before 2FA ends when `pastikan`
	   turns it on. With Setelan Akses `otp` off (the default since 2026-12-20) a password alone signs the owner
	   in and its session works, an e-mailed login key makes none, and the session ends once System Manager is
	   granted or `otp` is switched on for Pemilik BPT; then a password alone makes no session and shows no QR, a
	   temporary password's first OTP sign-in shows the QR, its code signs in (the session keeps its OTP mark),
	   and a reset key or an e-mailed login key make no session.
	5. Pertamina's `login` switch on the cloud (its `otp` on)."""
	import frappe.app
	from frappe.twofactor import get_otpsecret_for_, set_default
	from frappe.utils import now_datetime
	from frappe.utils.data import sha256_hash
	from frappe.utils.password import update_password
	from werkzeug.test import Client

	from bpt.replikasi import konfig_uji
	from bpt.utils import relax_snapshot_isolation

	app, site = frappe.app.application, frappe.local.site
	GANTI_URL = f"/api/method/{GANTI}"

	jar: dict = {}
	jaga_batas = {}  # non-empty: keep the sign-in counts (the lockout's own test)

	def minta(path, data=None, sid=None, auth=None, method="POST"):
		"""One request; (status, new sid cookie or None, JSON body). The throwaway users' sign-in counts start
		again (`_batas_login`: this part signs them in far more than BATAS_GAGAL times), except under `jaga_batas`."""
		if not jaga_batas:
			for n in (*AKUN_UJI, "cek-akun-tidak-ada@contoh.invalid"):
				frappe.cache.delete(_kunci_login(n))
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

	def sandi_cocok(user, sandi):
		from frappe.utils.password import check_password

		try:
			check_password(user, sandi, delete_tracker_cache=False)
			return True
		except frappe.AuthenticationError:
			return False

	def masuk(email, pw):
		return minta("/api/method/login", {"usr": email, "pwd": pw})

	def masuk_otp(email, pw):
		"""Both steps of a 2FA sign-in; (status, sid, body) of the second."""
		code, _, isi = masuk(email, pw)
		tmp = isi.get("tmp_id")
		assert code == 200 and tmp, f"step 1 of the 2FA sign-in of {email}: {code} {str(isi)[:200]}"
		segar()
		otp = kode_otp_uji(get_otpsecret_for_(email))
		return minta("/api/method/login", {"otp": otp, "tmp_id": tmp})

	def sesi_ada(email):
		segar()
		return frappe.db.count("Sessions", {"user": email})

	frappe.set_user("Administrator")
	relax_snapshot_isolation()  # this connection already holds a snapshot while the requests write to the same rows
	pw = frappe.generate_hash(length=24) + "aA1!"
	a, b, c, d, e, f, g, h, i, _j = AKUN_UJI
	flag_awal = {
		r: frappe.db.get_value("Role", r, "two_factor_auth")
		for r in {x for rs in PERLU_2FA.values() for x in rs}
	}
	setelan_awal = _pengaturan()

	def kembali():
		"""The 2FA settings and role flags as they were before the check, committed."""
		frappe.db.rollback()
		relax_snapshot_isolation()
		for r, v in flag_awal.items():
			frappe.db.set_value("Role", r, "two_factor_auth", v or 0)
		for k, v in setelan_awal.items():
			frappe.db.set_single_value("System Settings", k, v)
		_ingat_mode(None)  # pastikan remembered the faked mode
		frappe.db.commit()
		frappe.clear_cache()

	from bpt import akses

	try:
		# the switches the cloud judges by: Pertamina's three without cloud `login`, `otp` off for every role (the
		# defaults); put back in `finally`
		segar()
		akses_awal = (akses.baris(), frappe.db.get_single_value("Setelan Akses", "terisi", cache=False))
		akses._tulis(akses.BAWAAN_ONPREM)
		frappe.db.commit()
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

		# 2. a copy: the OTP is the only way in (Administrator's own refusal is replayed in part 1)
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
			# a temporary password (Task 10): the OTP sign-in itself gets through the gate (Frappe signs in inside
			# init_request, so before_request already sees the marked user on /api/method/login), then every Desk
			# call is refused until ganti_sandi, which lifts the gate for the same session
			segar()
			frappe.db.delete("Sessions", {"user": c})
			frappe.db.set_value("User", c, FIELD_SANDI, now_datetime(), update_modified=False)
			frappe.db.commit()
			code, sid, isi = masuk_otp(c, pw)
			assert code == 200 and sid, f"a marked user's OTP sign-in: {code} {str(isi)[:200]}"
			assert halaman(sid) == 403, "a marked user's Desk call passed the gate"
			code, _, isi = minta(GANTI_URL, {"pwd_lama": pw, "pwd_baru": pw + "Zq9!"}, sid=sid)
			assert code == 200, f"ganti_sandi of a marked user: {code} {str(isi)[:200]}"
			segar()
			assert not frappe.db.get_value("User", c, FIELD_SANDI), "ganti_sandi left the marker"
			assert halaman(sid) == 200, "the gate stayed after ganti_sandi"
			update_password(c, pw)  # the cases below sign in with pw
			frappe.db.commit()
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
						# N1: refused before it sets anything (the standalone control above set pw + "x")
						assert sandi_cocok(g, pw + "x"), "a refused reset key changed the copy's password"
				if mode_uji == "tunggal":
					assert sid, (
						f"control: a reset key makes a session on a standalone site: {code} {str(isi)[:200]}"
					)
				else:
					assert not sid and not sesi_ada(g), f"a reset key signed in on the copy: {code} {sid}"
					# I1: Frappe's own invalid-link answer, which /update-password shows as a message
					assert code == 410 and isi.get("message") == RESET_DITOLAK, (code, str(isi)[:200])
			# the e-mailed one-time login link (login_as, no OTP): control standalone, then the copy
			for mode_uji in ("tunggal", "salinan"):
				segar()
				frappe.db.delete("Sessions", {"user": h})
				frappe.db.commit()
				kunci = frappe.generate_hash(length=32)
				frappe.cache.set_value(f"one_time_login_key:{kunci}", h, expires_in_sec=300)
				frappe.cache.delete_keys(BATAS_KUNCI_LOGIN)  # 5 an hour per IP: reruns of this check hit it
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
			bagus = kode_otp_uji(get_otpsecret_for_(h))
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

		# 3. the cloud: a System Manager's token is refused (it would skip the OTP: leak-hunt R3), with a
		# Pertamina role written by SQL too; standalone still takes it (control)
		segar()
		key, secret = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
		_user_uji(e, SYSMAN, api_key=key, api_secret=secret)
		frappe.db.commit()
		auth = f"token {key}:{secret}"
		code, _, isi = minta("/api/method/frappe.auth.get_logged_user", auth=auth, method="GET")
		assert code == 200 and isi.get("message") == e, (
			f"control: an admin's token on a standalone site: {code} {isi}"
		)
		with konfig_uji(bpt_mode="sumber"):
			code, _, isi = minta("/api/method/frappe.auth.get_logged_user", auth=auth, method="GET")
			assert code in (401, 403) or isi.get("exc_type") == "PermissionError", (
				f"an admin's token skipped the OTP on the cloud: {code} {str(isi)[:200]}"
			)
			segar()
			_peran_sql(e, peran.PERTAMINA)
			frappe.db.commit()
			code, _, isi = minta("/api/method/frappe.auth.get_logged_user", auth=auth, method="GET")
			assert code in (401, 403) or isi.get("exc_type") == "PermissionError", (
				f"a forbidden role kept its token: {code} {str(isi)[:200]}"
			)

		# 4. the cloud (Review Focus 5): back to standalone's settings first (part 2 left the copy's on)
		kembali()
		_user_uji(i, peran.PEMILIK)
		update_password(i, pw)
		frappe.db.commit()
		code, sid, _ = masuk(i, pw)
		assert sid and sesi_ada(i), f"control: an owner's password session on a standalone site: {code} {sid}"
		modul._akhiri_sesi = lambda pengguna=None: asli(AKUN_UJI)  # only the throwaway users
		try:
			with konfig_uji(bpt_mode="sumber"):
				pastikan()
		finally:
			modul._akhiri_sesi = asli
		frappe.db.commit()
		frappe.clear_cache()
		assert not sesi_ada(i), "the owner's password session outlived 2FA on the cloud"
		with konfig_uji(bpt_mode="sumber"):
			# Setelan Akses `otp` off (Abel 2026-12-20): the owner signs in by password alone, its session works;
			# an e-mailed login key still makes none
			code, sid, isi = masuk(i, pw)
			assert code == 200 and sid and not isi.get("tmp_id"), (
				f"password-only sign-in of an owner with otp off: {code} {sid} {str(isi)[:200]}"
			)
			# 403: this owner has no BPT yet (peran.saring's scope refusal), not the session's end (401)
			assert halaman(sid) == 403 and sesi_ada(i), "an owner's password session was refused with otp off"
			kunci = frappe.generate_hash(length=32)
			frappe.cache.set_value(f"one_time_login_key:{kunci}", i, expires_in_sec=300)
			frappe.cache.delete_keys(BATAS_KUNCI_LOGIN)
			code2, sid2, _ = minta(f"/api/method/frappe.www.login.login_via_key?key={kunci}", method="GET")
			frappe.cache.delete_value(f"one_time_login_key:{kunci}")
			assert not sid2, f"login_via_key signed in a password-only owner: {code2} {sid2}"
			# the password on a GET (Frappe signs in on GET too: the password would sit in access logs): no session
			from urllib.parse import urlencode

			code2, sid2, _ = minta("/api/method/login?" + urlencode({"usr": i, "pwd": pw}), method="GET")
			assert not sid2, f"a GET sign-in made a session for a password-only owner: {code2} {sid2}"
			# the lockout (`_batas_login`): a real and an unknown name answer alike, before and after the limit, and
			# a locked real name refuses even its right password with the same answer
			jaga_batas["ya"] = 1
			tak_ada = "cek-akun-tidak-ada@contoh.invalid"
			try:
				for n in (i, tak_ada):
					frappe.cache.delete(_kunci_login(n))
				for _ in range(BATAS_GAGAL):
					jawab = {n: masuk(n, pw + "salah") for n in (i, tak_ada)}
					assert {(c, b.get("message")) for c, _s, b in jawab.values()} == {(401, GENERIK)}, jawab
				jawab = {n: masuk(n, pw) for n in (i.upper(), tak_ada)}
				assert {(c, s, b.get("message")) for c, s, b in jawab.values()} == {(401, None, GENERIK)}, (
					f"a locked name signed in, or a real and an unknown name answered apart: {jawab}"
				)
				# another spelling of the same account (an accent the collation ignores) shares its count
				varian = i.replace("e", "é", 1)
				code, s, b = masuk(varian, pw)
				assert (code, s, b.get("message")) == (401, None, GENERIK), f"a spelling variant got past: {code} {s}"
				# the OTP step counts against the tmp_id's own user, never a typed `usr` beside it
				tmp = frappe.generate_hash(length=16)
				frappe.cache.set(f"{tmp}_usr", i, 60)
				frappe.cache.set(f"{tmp}_pwd", pw, 60)
				n0 = int(frappe.cache.get(_kunci_login(i)) or 0)
				minta("/api/method/login", {"tmp_id": tmp, "otp": "000000", "usr": "acak-" + tmp})
				assert int(frappe.cache.get(_kunci_login(i)) or 0) == n0 + 1, "the OTP step was counted elsewhere"
				frappe.cache.delete(f"{tmp}_usr")
				frappe.cache.delete(f"{tmp}_pwd")
				# a made-up tmp_id: Frappe then checks the typed usr/pwd, so the count stays on that account and a
				# locked one's right password still gets the generic refusal (leak hunt round 3)
				n0 = int(frappe.cache.get(_kunci_login(i)) or 0)
				palsu = frappe.generate_hash(length=16)
				code, s, b = minta("/api/method/login", {"tmp_id": palsu, "usr": i, "pwd": pw + "salah"})
				assert int(frappe.cache.get(_kunci_login(i)) or 0) == n0 + 1, "a made-up tmp_id moved the count"
				code, s, b = minta("/api/method/login", {"tmp_id": frappe.generate_hash(length=16), "usr": i, "pwd": pw})
				assert (code, s, b.get("message")) == (401, None, GENERIK), f"a made-up tmp_id got past: {code} {s}"
			finally:
				jaga_batas.clear()
			code, sid3, _ = masuk(i, pw)  # the count cleared (minta), then a success clears it too
			assert sid3 and not frappe.cache.get(_kunci_login(i)), f"no sign-in after the lockout: {code}"
			minta("/api/method/logout", sid=sid3)  # POST only; the checks below count the owner's sessions
			segar()
			# System Manager granted later (by SQL: no hook): that password session ends at its next request
			segar()
			_peran_sql(i, SYSMAN)
			frappe.db.commit()
			frappe.clear_cache(user=i)
			kode_sm = halaman(sid)
			assert kode_sm == 401 and not sesi_ada(i), (
				f"a password session outlived System Manager: {kode_sm}, sessions {sesi_ada(i)}"
			)
			segar()
			frappe.db.sql("delete from `tabHas Role` where parent = %s and role = %s", (i, SYSMAN))
			frappe.db.commit()
			frappe.clear_cache(user=i)
			# `otp` switched on for Pemilik BPT: the open password session ends, a password alone no longer signs in
			code, sid, _ = masuk(i, pw)
			assert sid and halaman(sid) == 403 and sesi_ada(i), f"the owner's second password session: {code} {sid}"
			segar()
			akses._tulis({r: f | {"otp"} if r == peran.PEMILIK else f for r, f in akses.BAWAAN_ONPREM.items()})
			frappe.db.commit()
			assert halaman(sid) == 401 and not sesi_ada(i), "a password session outlived otp switched on"
			code, sid, isi = masuk(i, pw)
			assert code == 200 and not sid and isi.get("tmp_id"), (
				f"password only on the cloud: {code} {sid} {str(isi)[:200]}"
			)
			assert not sesi_ada(i), "a password alone made a session on the cloud"
			# the old password enrols no phone (leak-hunt R1): only a temporary password gets the QR
			assert not (isi.get("verification") or {}).get("qrcode"), f"an old password got the QR: {isi}"
			segar()
			pw_baru = beri_sandi_sementara(i)
			frappe.db.commit()
			code, sid, isi = masuk(i, pw_baru)
			assert code == 200 and not sid and isi.get("tmp_id"), f"temporary password, step 1: {code} {sid}"
			kunci_otp = ((isi.get("verification") or {}).get("qrcode") or {}).get("kunci")
			assert kunci_otp, f"no QR for a temporary password on the cloud: {str(isi)[:300]}"
			segar()
			code, sid, isi = minta(
				"/api/method/login", {"otp": kode_otp_uji(kunci_otp), "tmp_id": isi["tmp_id"]}
			)
			assert sid and sesi_ada(i), f"the owner's OTP sign-in on the cloud: {code} {str(isi)[:200]}"
			# its session carries the OTP mark (`_tandai_otp`): tolak_sesi keeps it. The temporary password's gate
			# answers 403 on a Desk call, never 401
			assert halaman(sid) == 403 and sesi_ada(i), "the owner's OTP session was ended (no OTP mark?)"
			# a reset key: no session (the refused call has already set the new password)
			segar()
			frappe.db.delete("Sessions", {"user": i})
			kunci = frappe.generate_hash(length=32)
			frappe.db.set_value(
				"User",
				i,
				{
					"reset_password_key": sha256_hash(kunci),
					"last_reset_password_key_generated_on": now_datetime(),
				},
				update_modified=False,
			)
			frappe.db.commit()
			code, sid, isi = minta(
				"/api/method/frappe.core.doctype.user.user.update_password",
				{"new_password": pw + "x", "key": kunci},
			)
			assert not sid and not sesi_ada(i), f"a reset key signed in on the cloud: {code} {sid}"
			# leak-hunt N1: the key path is refused before it sets anything (the password stays the user's);
			# I1: as Frappe's own invalid link (410), which /update-password shows in Indonesian
			assert code == 410 and isi.get("message") == RESET_DITOLAK, (
				f"Frappe's reset-key update_password ran on the cloud: {code} {str(isi)[:200]}"
			)
			segar()
			assert not frappe.db.get_value("User", i, "reset_password_key"), "the cloud kept the reset key"
			assert sandi_cocok(i, pw_baru), "a refused reset key changed the password on the cloud"
			# and Frappe's forgot-password issues no key at all (an unknown e-mail gets the same answer)
			# (I1: Frappe's own "not allowed", HTTP 200, so login.js writes it into the button, no dialog)
			jawab = set()
			for siapa in (i, "tidak-ada@contoh.invalid"):
				code, sid, isi = minta(
					"/api/method/frappe.core.doctype.user.user.reset_password", {"user": siapa}
				)
				assert code == 200 and isi.get("message") == "not allowed" and not sid, (
					f"Frappe's forgot-password answered on the cloud for {siapa}: {code} {str(isi)[:200]}"
				)
				assert isi.get(TANDA_RESET) == RESET_DITOLAK, str(isi)[:200]
				assert not isi.get("_server_messages"), str(isi)[:200]
				jawab.add(json.dumps(isi, sort_keys=True))
			assert len(jawab) == 1, f"forgot-password tells addresses apart: {jawab}"
			segar()
			assert not frappe.db.get_value("User", i, "reset_password_key"), "forgot-password wrote a key"
			# the e-mailed one-time login link (login_as, no OTP)
			kunci = frappe.generate_hash(length=32)
			frappe.cache.set_value(f"one_time_login_key:{kunci}", i, expires_in_sec=300)
			frappe.cache.delete_keys(BATAS_KUNCI_LOGIN)
			code, sid, _ = minta(f"/api/method/frappe.www.login.login_via_key?key={kunci}", method="GET")
			frappe.cache.delete_value(f"one_time_login_key:{kunci}")
			assert not sid and not sesi_ada(i), f"login_via_key signed in on the cloud: {code} {sid}"

		# 5. the cloud and Setelan Akses (Abel 2026-11-24, Review Focus 1): with Pertamina's `login` off (on-prem
		# installed, `BAWAAN_ONPREM`) a Pertamina user's OTP sign-in makes no session; at the defaults (on-prem
		# pending) it signs in with its OTP; switched off again through `akses.simpan`, that open session answers 401
		# at its next request and its Sessions row is gone. Pertamina's `otp` is on here (off by default since
		# 2026-12-20), so the sign-in is the OTP one
		def otp_pertamina(tabel):
			return {r: f | {"otp"} if r == peran.PERTAMINA else f for r, f in tabel.items()}

		segar()
		akses._tulis(otp_pertamina(akses.BAWAAN_ONPREM))
		_user_uji(_j, peran.PERTAMINA)
		update_password(_j, pw)
		set_default(f"{_j}_otplogin", 1)
		frappe.db.commit()
		with konfig_uji(bpt_mode="sumber"):
			code, sid, isi = masuk_otp(_j, pw)
			assert not sid and not sesi_ada(_j), (
				f"a Pertamina user signed in on the cloud with its login off: {code} {sid}"
			)
			assert isi.get("message") == GENERIK, f"the refusal is an oracle: {str(isi)[:200]}"
			segar()
			akses._tulis(otp_pertamina(akses.BAWAAN))
			frappe.db.commit()
			code, sid, isi = masuk_otp(_j, pw)
			assert code == 200 and sid and sesi_ada(_j), f"at the defaults, OTP sign-in: {code} {str(isi)[:200]}"
			assert halaman(sid) == 200, "a Pertamina user's session was refused at the defaults"
			segar()
			frappe.set_user("Administrator")
			akses.simpan.__wrapped__(json.dumps({peran.PERTAMINA: sorted(akses.BAWAAN_ONPREM[peran.PERTAMINA])}))
			frappe.db.commit()
			assert not sesi_ada(_j), "akses.simpan left the session of a user who lost login"
			code, _, isi = minta("/api/method/frappe.auth.get_logged_user", sid=sid, method="GET")
			# the row is gone, so Frappe resumes the sid as an expired session: Guest, `session_expired`, cookies
			# cleared, and a Guest call of a login-only method is its 403 (tolak_sesi's 401 needs the row)
			assert code in (401, 403) and isi.get("session_expired") == 1, (
				f"a switched-off Pertamina session went on: {code} {str(isi)[:300]}"
			)
			assert not sesi_ada(_j), "the switched-off session came back"
	finally:
		frappe.set_user("Administrator")
		if "akses_awal" in locals():
			frappe.db.rollback()
			akses._tulis(akses_awal[0])
			frappe.db.set_single_value("Setelan Akses", "terisi", akses_awal[1] or 0)
			frappe.db.commit()
			akses.lupa()
		kembali()
		for email in AKUN_UJI:
			frappe.db.delete("Sessions", {"user": email})
			frappe.db.delete("DefaultValue", {"parent": "__2fa", "defkey": ("like", f"{email}%")})
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, force=True, ignore_permissions=True)
		frappe.db.commit()
		frappe.clear_cache()


ADMIN_UJI = tuple(f"cek-admin-{x}@contoh.invalid" for x in "abcdefghij")


def _check_admin():
	"""Self-check of the Admin Pertamina methods: `bench --site bpt.localhost execute bpt.replikasi.akun._check_admin`.
	Rolled back (the log lines it writes stay, they hold no password). It acts as a throwaway Admin Pertamina on a
	faked copy and replays the Review Focus 1 refusals (Administrator, System Manager, the replication user, an owner,
	a role outside the copy's three, disabling oneself), the temporary-password marker and its gate, the 24 h expiry,
	the password change, the 2FA reset and the audit log. Needs `migrate` first (the User field and the role)."""
	import os

	from frappe.client import set_value
	from frappe.twofactor import clear_default, get_default, set_default
	from frappe.utils import add_to_date, now_datetime
	from frappe.utils.password import check_password, update_password
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt.replikasi import konfig_uji

	assert frappe.db.exists("Role", ADMIN) and frappe.db.has_column("User", FIELD_SANDI), (
		"run bench migrate first: the role Admin Pertamina and User.bpt_sandi_sementara"
	)
	for fn in (daftar, simpan_user, sandi_sementara, reset_2fa, ganti_sandi):
		assert fn in frappe.whitelisted, fn.__name__
	for fn in (simpan_user, sandi_sementara, reset_2fa, ganti_sandi):
		assert frappe.allowed_http_methods_for_whitelisted_func[fn] == ["POST"], fn.__name__
	assert frappe.allowed_http_methods_for_whitelisted_func[daftar] == ["GET"]
	assert buat_admin not in frappe.whitelisted, "buat_admin must be bench-only"
	for fn in (reset_otp, reset_otp_admin):
		assert fn not in frappe.whitelisted, f"{fn.__name__} must be bench-only"
	a, b, c, d, e, f, g, h, i, j = ADMIN_UJI

	tabel = ("User", "Has Role", "DefaultValue", "Sessions", "User Permission", "File", "Email Queue", "Role")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	berkas = frappe.get_site_path("logs", "bpt.akun.log")
	mulai = os.path.getsize(berkas) if os.path.exists(berkas) else 0
	lama_user = frappe.session.user
	lama_req, lama_form = getattr(frappe.local, "request", None), frappe.local.form_dict
	dipanggil = []

	def minta(path, verb="POST", **form):
		frappe.local.request = Request(EnvironBuilder(path=path, method=verb).get_environ())
		frappe.local.form_dict = frappe._dict(form)

	def tanpa_minta():
		frappe.local.request, frappe.local.form_dict = None, frappe._dict()

	def ditolak(fn, jenis=(frappe.PermissionError, frappe.ValidationError)):
		try:
			fn()
		except jenis:
			frappe.clear_messages()
			return True
		return False

	def sandi_cocok(user, pw):
		try:
			check_password(user, pw)
		except frappe.AuthenticationError:
			return False
		return True

	def keadaan(user):
		"""Everything the methods could change about a user."""
		return (
			sorted(peran_user(user)),
			frappe.db.get_value("User", user, ["enabled", "bpt_mor", FIELD_SANDI, "first_name"]),
			get_default(f"{user}_otplogin"),
			frappe.db.sql(
				"select password from `__Auth` where doctype = 'User' and name = %s and fieldname = 'password'",
				user,
			),
		)

	def semua_ditolak(target, saya):
		"""Every method refuses `target` (as the acting admin) and changes nothing."""
		awal = keadaan(target)
		assert ditolak(lambda: simpan_user(target, "Nama Baru", peran.PERTAMINA)), (
			f"simpan_user took {target}"
		)
		assert ditolak(lambda: simpan_user(target, "Nama Baru", ADMIN)), f"simpan_user took {target}"
		assert ditolak(lambda: sandi_sementara(target)), f"sandi_sementara took {target}"
		assert ditolak(lambda: reset_2fa(target)), f"reset_2fa took {target}"
		assert keadaan(target) == awal, f"a refused call changed {target}"

	frappe.cache.delete_keys("bpt_akun_tolak:")  # the refusal audit is throttled per minute
	frappe.cache.delete(frappe.cache.make_key(f"bpt_ganti_sandi:{c}"))
	frappe.set_user("Administrator")
	try:
		with konfig_uji(bpt_mode="salinan"):
			_user_uji(a, ADMIN)
			_user_uji(h, peran.PERTAMINA)  # an ordinary Pertamina user: not an admin
			frappe.set_user(a)
			tanpa_minta()

			# 1. the mode and the caller: every method answers "Tidak diizinkan." before it looks at anything. The
			# cloud too while Admin Pertamina's Setelan Akses `login` is off (on-prem installed, `BAWAAN_ONPREM`): its
			# sign-in is refused there
			from bpt import akses

			akses._tulis(akses.BAWAAN_ONPREM)
			for mode_uji in ("tunggal", "sumber", "sumbr"):
				with konfig_uji(bpt_mode=mode_uji):
					for fn, arg in (
						(daftar, ()),
						(simpan_user, (c, "Nama", peran.PERTAMINA)),
						(sandi_sementara, (a,)),
						(reset_2fa, (a,)),
					):
						assert ditolak(lambda fn=fn, arg=arg: fn(*arg), frappe.PermissionError), (
							f"{fn.__name__} ran in mode {mode_uji}"
						)
					assert ditolak(lambda: buat_admin(c), frappe.PermissionError), (
						f"buat_admin ran in {mode_uji}"
					)
			assert not frappe.db.exists("User", c)
			# with its `login` on (the default while on-prem is pending), the cloud opens the screen to an Admin
			# Pertamina (Abel 2026-11-24): it lists, and the bench makes the first one there; a plain Pertamina user
			# still gets nothing
			frappe.set_user("Administrator")
			akses._tulis(akses.BAWAAN)
			frappe.set_user(a)
			with konfig_uji(bpt_mode="sumber"):
				assert isinstance(daftar(), list), "an Admin Pertamina with login on was refused on the cloud"
				frappe.set_user(h)
				assert ditolak(daftar, frappe.PermissionError), "a plain Pertamina user listed the accounts on the cloud"
				frappe.set_user("Administrator")
				buat_admin(j)
				assert {ADMIN, peran.PERTAMINA} <= peran_user(j), "buat_admin made no Admin Pertamina on the cloud"
			frappe.set_user("Administrator")
			frappe.delete_doc("User", j, force=True, ignore_permissions=True)
			akses._tulis(akses.BAWAAN_ONPREM)
			frappe.set_user(h)
			for fn, arg in (
				(daftar, ()),
				(simpan_user, (c, "Nama", peran.PERTAMINA)),
				(sandi_sementara, (a,)),
				(reset_2fa, (a,)),
			):
				assert ditolak(lambda fn=fn, arg=arg: fn(*arg), frappe.PermissionError), (
					f"a plain Pertamina user ran {fn.__name__}"
				)
			frappe.set_user("Guest")
			assert ditolak(daftar, frappe.PermissionError), "Guest listed the accounts"
			frappe.set_user(a)

			# 2. a Pertamina MOR user: its MOR's scope is written; changing the role drops it and the MOR
			if not frappe.db.exists("Plant Floor", {"bpt_mor": "MOR 3", "bpt_kode": ("is", "set")}):
				raise AssertionError("no BPT in MOR 3: run bpt.setup.seed_demo first")
			hasil = simpan_user(c.upper(), "  Budi Santoso ", peran.PERTAMINA_MOR, "MOR 3")
			assert (
				hasil["email"] == c and hasil["peran"] == peran.PERTAMINA_MOR and hasil["mor"] == "MOR 3"
			), hasil
			assert hasil["baru"] and hasil["nama"] == "Budi Santoso"
			assert peran_user(c) == {peran.PERTAMINA_MOR}, peran_user(c)
			u = frappe.db.get_value(
				"User", c, ["user_type", "enabled", "bpt_mor", "send_welcome_email"], as_dict=True
			)
			assert u.user_type == "System User" and u.enabled == 1 and u.bpt_mor == "MOR 3", u
			assert not u.send_welcome_email, "a welcome mail carries a reset key: the OTP would be skipped"
			assert frappe.db.exists("User Permission", {"user": c, "allow": "Plant Floor"}), (
				"MOR 3's scope not written"
			)
			assert not frappe.db.count("Email Queue") - sebelum["Email Queue"], (
				"creating an account sent mail"
			)
			# a MOR is required for Pertamina MOR, nothing else keeps one
			for mor in (None, "", "MOR 9", "mor 3", 3, "MOR 3\nMOR 4"):
				assert ditolak(
					lambda mor=mor: simpan_user(c, "Budi", peran.PERTAMINA_MOR, mor), frappe.ValidationError
				), mor
			hasil = simpan_user(c, "Budi Santoso", peran.PERTAMINA, "MOR 5")
			assert hasil["peran"] == peran.PERTAMINA and not hasil["mor"] and not hasil["baru"], hasil
			assert not frappe.db.get_value("User", c, "bpt_mor"), "a Pertamina user kept its MOR"
			assert peran_user(c) == {peran.PERTAMINA}
			assert not frappe.db.exists("User Permission", {"user": c, "allow": ("in", peran.DIATUR)}), (
				"a Pertamina user kept the MOR's scope"
			)
			simpan_user(c, "Budi Santoso", peran.PERTAMINA_MOR, "MOR 3")
			assert frappe.db.exists("User Permission", {"user": c, "allow": "Plant Floor"})
			# deactivating ends its sessions and keeps the rest
			frappe.db.sql(
				"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values ('cekadmin1', %s, now(), '{}')",
				c,
			)
			hasil = simpan_user(c, "Budi Santoso", peran.PERTAMINA_MOR, "MOR 3", 0)
			assert hasil["aktif"] == 0 and not frappe.db.get_value("User", c, "enabled")
			assert not frappe.db.count("Sessions", {"user": c}), "a deactivated account kept its session"
			simpan_user(c, "Budi Santoso", peran.PERTAMINA_MOR, "MOR 3", "1")

			# 3. the bad input: wrong types, sizes, HTML, odd emails
			for kw in (
				dict(email=["x@y.id"]),
				dict(email="x" * 141 + "@y.id"),
				dict(email="bukan-email"),
				dict(email="a b@y.id"),
				dict(email="a@y.id, b@y.id"),
				dict(email="<a@y.id>"),
				dict(email=None),
				dict(nama="<b>x</b>"),
				dict(nama='a"b'),
				dict(nama="x" * 141),
				dict(nama=""),
				dict(nama="   "),
				dict(nama=["x"]),
				dict(nama="a\nb"),
				dict(peran=["Pertamina"]),
				dict(peran="Pertamina "),
				dict(aktif="2"),
				dict(aktif=2),
				dict(aktif="ya"),
				dict(aktif=None),
			):
				arg = dict(email=j, nama="Siti", peran=peran.PERTAMINA, mor=None, aktif=1) | kw
				assert ditolak(lambda arg=arg: simpan_user(**arg), frappe.ValidationError), f"accepted {kw}"
			assert not frappe.db.exists("User", j)
			for baru in (
				"System Manager",
				"Pemilik BPT",
				"BPT User",
				"Paket Max",
				"Replikasi BPT",
				"Administrator",
				"All",
			):
				assert ditolak(lambda baru=baru: simpan_user(j, "Siti", baru)), f"role {baru} accepted"
			assert not frappe.db.exists("User", j)
			for fn in (sandi_sementara, reset_2fa):
				assert ditolak(lambda fn=fn: fn(["x"]), frappe.ValidationError)
				assert ditolak(lambda fn=fn: fn("tidak-ada@contoh.invalid"))
				assert ditolak(lambda fn=fn: fn("x" * 141))

			# 4. Review Focus 1: the accounts an admin must not touch (generic text, nothing changes)
			for nama in ("Administrator", "Guest", "administrator"):
				assert ditolak(
					lambda nama=nama: simpan_user(nama, "X", peran.PERTAMINA), frappe.PermissionError
				), nama
				assert ditolak(lambda nama=nama: sandi_sementara(nama), frappe.PermissionError), nama
				assert ditolak(lambda nama=nama: reset_2fa(nama), frappe.PermissionError), nama
			sysman = _user_uji(d, SYSMAN)
			if not frappe.db.exists("Role", replikasi.PERAN):
				frappe.get_doc({"doctype": "Role", "role_name": replikasi.PERAN}).insert(
					ignore_permissions=True
				)
			_user_uji(e, replikasi.PERAN)
			_user_uji(f, peran.PERTAMINA)
			_peran_sql(f, peran.PEMILIK)  # an owner on the copy: User.validate refuses it, SQL doesn't
			_user_uji(g, "Stock User")
			_user_uji(i, peran.PERTAMINA)
			_peran_sql(i, SYSMAN)  # a Pertamina user who is also System Manager
			for target in (d, e, f, g, i):
				set_default(f"{target}_otplogin", 1)
				semua_ditolak(target, a)
				assert not frappe.db.get_value("User", target, FIELD_SANDI)
				assert get_default(f"{target}_otplogin") == "1", "reset_2fa cleared a refused target's OTP"
			assert sysman.name == d
			# nothing lets an admin give System Manager or any role outside the copy's three
			for r in (SYSMAN, peran.PEMILIK, "Stock User"):
				assert r not in peran_user(c)
			# an admin may not deactivate itself, nor lose its own role
			assert ditolak(lambda: simpan_user(a, "Admin", ADMIN, None, 0), frappe.PermissionError)
			assert ditolak(lambda: simpan_user(a, "Admin", peran.PERTAMINA), frappe.PermissionError)
			assert frappe.db.get_value("User", a, "enabled") == 1 and peran_user(a) == {ADMIN}
			simpan_user(a, "Admin Uji", ADMIN)  # its own name is fine
			assert peran_user(a) == {ADMIN, peran.PERTAMINA}, (
				"simpan_user and buat_admin disagree on an admin's roles"
			)

			# 5. daftar: only the accounts an admin manages, with the fields the screen draws
			baris = {x["email"]: x for x in daftar()}
			assert {a, c, h} <= set(baris), sorted(baris)
			assert not {d, e, f, g, i, "Administrator", "Guest"} & set(baris), (
				"daftar lists an account it can't manage"
			)
			assert (
				baris[c]["peran"] == peran.PERTAMINA_MOR
				and baris[c]["mor"] == "MOR 3"
				and baris[c]["aktif"] == 1
			)
			assert baris[a]["peran"] == ADMIN and set(baris[c]) == {
				"email",
				"nama",
				"peran",
				"mor",
				"aktif",
				"login_terakhir",
				"dibuat",
			}
			assert baris[c]["nama"] == "Budi Santoso"

			# 6. the temporary password: random, works, marks the account, ends its sessions, never logged
			set_default(f"{c}_otplogin", 1)
			frappe.db.sql(
				"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values ('cekadmin2', %s, now(), '{}')",
				c,
			)
			frappe.db.set_value("User", c, "reset_password_key", "kunci-lama", update_modified=False)
			pw = sandi_sementara(c)
			pw2 = sandi_sementara(c)
			assert isinstance(pw, str) and len(pw) == 16 and pw != pw2, (
				"the temporary password isn't random 16 characters"
			)
			assert sandi_cocok(c, pw2) and not sandi_cocok(c, pw), "the temporary password doesn't log in"
			assert frappe.db.get_value("User", c, FIELD_SANDI), "no marker after sandi_sementara"
			assert not frappe.db.get_value("User", c, "reset_password_key"), (
				"a reset key outlived the temporary password"
			)
			assert not frappe.db.count("Sessions", {"user": c}), (
				"old sessions outlived the temporary password"
			)
			assert get_default(f"{c}_otplogin") == "1", "sandi_sementara touched the OTP"
			# not enrolled yet: the secret a first sign-in's QR showed goes with the old password
			clear_default(f"{c}_otplogin")
			set_default(f"{c}_otpsecret", "lama")
			sandi_sementara(c)
			assert get_default(f"{c}_otpsecret") is None, "a QR secret outlived the temporary password"
			set_default(f"{c}_otplogin", 1)
			assert DUA_FAKTOR["force_user_to_reset_password"] == 0, (
				"Frappe's forced reset hands out a key before the OTP"
			)
			pw = pw2
			# an admin's own writes never clear the marker
			tanda = frappe.db.get_value("User", c, FIELD_SANDI)
			simpan_user(c, "Budi Santoso", peran.PERTAMINA_MOR, "MOR 3")
			assert frappe.db.get_value("User", c, FIELD_SANDI) == tanda, "simpan_user cleared the marker"
			assert perlu_ganti(c) and not perlu_ganti(h) and not perlu_ganti("Administrator")

			# 7. the gate: while marked, the server refuses everything but the password change and logging out
			frappe.set_user(c)
			for path, verb, form in (
				("/api/method/frappe.client.get_list", "POST", dict(doctype="Plant Floor")),
				("/api/method/frappe.desk.form.load.getdoc", "GET", dict(doctype="Plant Floor", name="x")),
				("/api/method/frappe.desk.search.search_link", "GET", dict(doctype="Plant Floor", txt="")),
				("/api/method/bpt.api.peta", "GET", {}),
				("/api/method/bpt.api.twin_snapshot", "GET", dict(plant_floor="x")),
				(
					"/api/method/frappe.core.doctype.user.user.update_password",
					"POST",
					dict(new_password="x" * 20),
				),
				(
					"/api/method/frappe.client.set_value",
					"POST",
					dict(doctype="User", name=c, fieldname=FIELD_SANDI, value=""),
				),
				("/api/method/bpt.replikasi.akun.daftar", "GET", {}),
				("/api/method/bpt.replikasi.akun.sandi_sementara", "POST", dict(email=c)),
				("/api/resource/User", "GET", {}),
				("/api/v2/document/User", "GET", {}),
				("/api/method/ping", "GET", dict(cmd="frappe.client.get_list", doctype="Plant Floor")),
				("/printview", "GET", {}),
				("/files/rahasia.pdf", "GET", {}),
				("/api/method/frappe.auth.get_logged_user.x", "GET", {}),
			):
				minta(path, verb, **form)
				assert ditolak(tolak_sesi, frappe.PermissionError), f"the gate let {verb} {path} through"
			for path, verb, form in (
				("/api/method/bpt.replikasi.akun.ganti_sandi", "POST", dict(pwd_lama="x", pwd_baru="y")),
				("/api/method/logout", "POST", {}),
				("/api/method/frappe.auth.logout", "POST", {}),
				("/desk", "GET", {}),
				("/desk/pengguna-pertamina", "GET", {}),
				("/app", "GET", {}),
				("/login", "GET", {}),
			):
				minta(path, verb, **form)
				tolak_sesi()  # must not raise
			tanpa_minta()
			tolak_sesi()  # no request (bench, scheduler): the gate is for requests
			frappe.set_user(a)

			# 8. the gate in the sign-in: the password works, the OTP request makes a session, a 25 h old password doesn't
			asli_akhiri = globals()["_akhiri_sesi"]
			globals()["_akhiri_sesi"] = lambda *x, **k: dipanggil.append(1)
			try:
				pastikan()  # the copy's 2FA, so that should_run_2fa is true for c in this transaction
			finally:
				globals()["_akhiri_sesi"] = asli_akhiri
			frappe.clear_cache()
			frappe.local.request = frappe._dict(path="/api/method/login")
			frappe.local.form_dict = frappe._dict(otp="123456", tmp_id="abc")
			cek_login(frappe._dict(user=c))  # fresh: signs in (then the gate asks for a new password)
			frappe.db.set_value("User", c, FIELD_SANDI, add_to_date(now_datetime(), hours=-25))
			assert ditolak(
				lambda: cek_login(frappe._dict(user=c)),
				frappe.AuthenticationError,
			), "a temporary password older than 24 h signed in"
			assert frappe.local.response.get("message") == GENERIK, "the expiry told why"
			frappe.clear_messages()
			frappe.db.set_value("User", c, FIELD_SANDI, add_to_date(now_datetime(), hours=-23))
			cek_login(frappe._dict(user=c))
			tanpa_minta()
			# a session that is still open when the 24 h pass ends at its next request
			frappe.db.set_value("User", c, FIELD_SANDI, add_to_date(now_datetime(), hours=-25))
			assert not perlu_ganti(c), "boot asks for a password change on an expired password"
			frappe.set_user(c)
			minta("/desk", "GET")
			assert ditolak(tolak_sesi, frappe.AuthenticationError), (
				"an expired temporary password still had a session"
			)
			tanpa_minta()
			frappe.set_user(a)
			pw = sandi_sementara(c)  # the admin issues a new one

			# 9. the change: wrong old, weak, short, same, not logged in, then it clears the marker
			frappe.set_user(c)
			tanda = frappe.db.get_value("User", c, FIELD_SANDI)
			bagus = "Kopi-Hitam-7391-Pagi!"
			# a wrong old password is a 417 with a text, never a 401 (that would log the user out)
			try:
				ganti_sandi("salah-salah-1234", bagus)
				raise AssertionError("a wrong old password was accepted")
			except frappe.AuthenticationError:
				raise AssertionError(
					"a wrong old password answered 401: the user would be logged out"
				) from None
			except frappe.ValidationError as e:
				assert "Sandi sementara salah." in str(e) and e.http_status_code == 417, (
					str(e),
					e.http_status_code,
				)
				frappe.clear_messages()
			for lama, baru, jenis in (
				(pw, "pendek1!", frappe.ValidationError),
				(pw, "aaaaaaaaaaaaaaaa", frappe.ValidationError),
				(pw, pw, frappe.ValidationError),
				(None, bagus, frappe.ValidationError),
				(pw, ["x" * 12], frappe.ValidationError),
				(pw, "x" * 1000, frappe.ValidationError),
			):
				assert ditolak(lambda lama=lama, baru=baru: ganti_sandi(lama, baru), jenis), (
					f"accepted {lama!r} {baru!r}"
				)
				assert frappe.db.get_value("User", c, FIELD_SANDI) == tanda, (
					"a refused change cleared the marker"
				)
				assert sandi_cocok(c, pw)
			# a field write from the client can't clear it (permlevel 1); whatever Frappe answers, the value stays
			try:
				doc = frappe.get_doc("User", c)
				doc.set(FIELD_SANDI, None)
				doc.save()
			except Exception:
				frappe.clear_messages()
			assert frappe.db.get_value("User", c, FIELD_SANDI) == tanda, (
				"the client cleared the marker with a field write"
			)
			try:
				set_value("User", c, FIELD_SANDI, None)
			except Exception:
				frappe.clear_messages()
			assert frappe.db.get_value("User", c, FIELD_SANDI) == tanda, (
				"frappe.client.set_value cleared the marker"
			)
			frappe.db.sql(
				"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values ('cekadmin3', %s, now(), '{}')",
				c,
			)
			ganti_sandi(pw, bagus)
			assert not frappe.db.get_value("User", c, FIELD_SANDI), "the password change left the marker"
			assert sandi_cocok(c, bagus) and not sandi_cocok(c, pw)
			assert not perlu_ganti(c)
			assert not frappe.db.count("Sessions", {"user": c}), (
				"other sessions of the user outlived the password change"
			)
			minta("/api/method/frappe.client.get_list", "POST", doctype="Plant Floor")
			tolak_sesi()  # unmarked: the gate is open
			tanpa_minta()
			# an unmarked user can change its password too (old password required), and a Pertamina user is no exception
			ganti_sandi(bagus, bagus + "x1")
			# M6: without a marker a wrong old password is not called a temporary one
			try:
				ganti_sandi("salah-salah-1234", bagus + "x2")
				raise AssertionError("a wrong old password was accepted")
			except frappe.ValidationError as e:
				assert "Sandi lama salah." in str(e) and e.http_status_code == 417, str(e)
				frappe.clear_messages()
			frappe.set_user("Administrator")
			assert ditolak(lambda: ganti_sandi("a", "b" * 12), frappe.PermissionError), (
				"Administrator changed via the screen method"
			)
			frappe.set_user(a)

			# 10. reset_2fa: the OTP secret and the enrolment flag are gone, the sessions end, the QR files go
			set_default(f"{c}_otpsecret", "rahasia")
			set_default(f"{c}_otplogin", 1)
			frappe.db.sql(
				"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values ('cekadmin4', %s, now(), '{}')",
				c,
			)
			assert reset_2fa(c) is None
			assert get_default(f"{c}_otplogin") is None and get_default(f"{c}_otpsecret") is None, (
				"OTP defaults stayed"
			)
			assert not frappe.db.count("Sessions", {"user": c}), "reset_2fa left the sessions"
			assert not frappe.db.get_value("User", c, FIELD_SANDI), "reset_2fa set a marker"
			assert not frappe.db.count("Email Queue") - sebelum["Email Queue"], "reset_2fa sent mail"
			# reset_otp (bench, any account; a lost phone): the same forgetting, in sumber and salinan only
			set_default(f"{c}_otpsecret", "rahasia")
			set_default(f"{c}_otplogin", 1)
			frappe.db.sql(
				"insert into `tabSessions` (sid, user, lastupdate, sessiondata) "
				"values ('cekadmin6', %s, now(), '{}')",
				c,
			)
			with konfig_uji(bpt_mode="tunggal"):
				assert ditolak(lambda: reset_otp(c), frappe.PermissionError), (
					"reset_otp ran on a standalone site"
				)
			assert get_default(f"{c}_otplogin") == "1", "a refused reset_otp forgot the OTP"
			# a machine account or the replication user (roles written with SQL: the copy refuses them on
			# save) is no account to reset: the same answer as a missing one (fix round 2 F4)
			for email, peran_x in (
				("cek-otp-pc@contoh.invalid", akun_pc.PERAN),
				("cek-otp-spbe@contoh.invalid", "Gate SPBE"),
				("cek-otp-replikasi@contoh.invalid", replikasi.PERAN),
			):
				_user_uji(email)
				_peran_sql(email, peran_x)
				frappe.clear_cache(user=email)
			for nama in (
				"Guest",
				"guest",
				"tidak-ada@contoh.invalid",
				"cek-otp-pc@contoh.invalid",
				"cek-otp-spbe@contoh.invalid",
				"cek-otp-replikasi@contoh.invalid",
			):
				try:
					reset_otp(nama)
					raise AssertionError(f"reset_otp took {nama}")
				except frappe.ValidationError as galat:
					assert "Akun tidak ada." in str(galat), f"reset_otp({nama}) said {galat}"
					frappe.clear_messages()
			frappe.db.set_value("User", c, FIELD_SANDI, None)

			# a failing scan fails reset_otp whole (`_tertutup`, fix round 3 G1): the enrolment and the old
			# password stay, no marker is written, and the answer is the generic 417
			def pindai_rusak(*x, **k):
				raise ConnectionError("redis hilang")

			frappe.cache.scan_iter = pindai_rusak
			try:
				try:
					reset_otp(c)
					raise AssertionError("reset_otp reported success after a scan error")
				except frappe.ValidationError as galat:
					assert "Gagal memproses" in str(galat), f"reset_otp's scan error said {galat}"
					frappe.clear_messages()
			finally:
				del frappe.cache.scan_iter
			assert get_default(f"{c}_otplogin") == "1" and get_default(f"{c}_otpsecret"), (
				"a failed reset_otp forgot the OTP"
			)
			assert sandi_cocok(c, bagus + "x1"), "a failed reset_otp changed the password"
			assert not frappe.db.get_value("User", c, FIELD_SANDI), "a failed reset_otp wrote a marker"
			pw_otp = reset_otp(c)
			assert get_default(f"{c}_otplogin") is None and get_default(f"{c}_otpsecret") is None, (
				"reset_otp left the OTP defaults"
			)
			assert not frappe.db.count("Sessions", {"user": c}), "reset_otp left the sessions"
			# leak-hunt R2: whoever knew the old password must not enrol first: a new temporary password, once
			assert isinstance(pw_otp, str) and len(pw_otp) == 16, "reset_otp issued no temporary password"
			lama_c = bagus + "x1"  # c's password since step 9
			assert sandi_cocok(c, pw_otp) and not sandi_cocok(c, lama_c), "reset_otp kept the old password"
			assert frappe.db.get_value("User", c, FIELD_SANDI) and perlu_ganti(c), "reset_otp set no marker"
			with konfig_uji(bpt_mode="sumber"):
				pw_otp2 = reset_otp(c)  # the cloud too
				assert sandi_cocok(c, pw_otp2) and perlu_ganti(c)
			update_password(c, lama_c)  # the cases below expect it, unmarked
			frappe.db.set_value("User", c, FIELD_SANDI, None)
			# Administrator keeps its password (its marker would never clear: the gate and ganti_sandi skip
			# it), in any spelling
			admin_pw = frappe.db.sql(
				"select password from `__Auth` where doctype = 'User' and name = 'Administrator' "
				"and fieldname = 'password'"
			)
			for nama in ("Administrator", "ADMINISTRATOR", " administrator "):
				set_default("Administrator_otplogin", 1)
				assert reset_otp(nama) is None, f"reset_otp({nama!r}) issued a password for Administrator"
				assert get_default("Administrator_otplogin") is None, (
					f"reset_otp({nama!r}) kept the enrolment"
				)
			set_default("Administrator_otplogin", 1)
			reset_otp_admin()
			assert get_default("Administrator_otplogin") is None, (
				"reset_otp_admin left Administrator's enrolment"
			)
			assert (
				frappe.db.sql(
					"select password from `__Auth` where doctype = 'User' and name = 'Administrator' "
					"and fieldname = 'password'"
				)
				== admin_pw
			), "reset_otp changed Administrator's password"
			# the bench's Administrator enrolment is the cloud's only (fix round 3 G3): refused on the copy
			assert ditolak(daftar_otp_bench, frappe.PermissionError), (
				"the copy enrolled Administrator by bench"
			)
			# the cloud (fix round 2 F1): Administrator never enrols over the web there; the bench enrols it
			# and hands out the key once, and Frappe's OTP step accepts a code from it
			import pyotp
			from frappe.twofactor import confirm_otp_token, get_otpsecret_for_, get_verification_obj

			with konfig_uji(bpt_mode="sumber"):
				clear_default("Administrator_otplogin")
				clear_default("Administrator_otpsecret")
				kunci_admin = reset_otp("Administrator")
				assert isinstance(kunci_admin, dict) and kunci_admin.get("kunci"), (
					f"the cloud's reset_otp gave Administrator no key: {kunci_admin}"
				)
				assert (
					kunci_admin["uri"].startswith("otpauth://totp/")
					and kunci_admin["kunci"] in kunci_admin["uri"]
				)
				assert get_default("Administrator_otplogin") == "1", (
					"Administrator is not enrolled after reset_otp"
				)
				assert get_otpsecret_for_("Administrator") == kunci_admin["kunci"], (
					"the key is not the stored one"
				)
				v = get_verification_obj("Administrator", 1, kunci_admin["kunci"])
				assert v.get("setup") is True and "qrcode" not in v, f"/login still offers a QR: {v}"
				tmp = "cekadm01"
				frappe.cache.set(tmp + "_otp_secret", get_otpsecret_for_("Administrator"), 60)
				try:
					assert confirm_otp_token(
						frappe._dict(user="Administrator"), pyotp.TOTP(kunci_admin["kunci"]).now(), tmp
					), "Frappe refused a code from the bench's key"
				finally:
					frappe.cache.delete(tmp + "_otp_secret")
				kunci_baru = reset_otp_admin()  # the runbook's name: same path, a new key each time
				assert isinstance(kunci_baru, dict) and kunci_baru["kunci"] != kunci_admin["kunci"], (
					kunci_baru
				)

			# 11. a peer admin: allowed (the spec is silent), audited
			simpan_user(b, "Admin Kedua", ADMIN)
			assert peran_user(b) == {ADMIN, peran.PERTAMINA}, "an admin holds Admin Pertamina and Pertamina"
			sandi_sementara(b)
			reset_2fa(b)
			assert ADMIN in peran_user(b) and SYSMAN not in peran_user(b)

			# 12. buat_admin: bench only, mode salinan only; the admin gets both roles and a marker
			pw_admin = buat_admin(j)
			assert (
				len(pw_admin) == 16 and sandi_cocok(j, pw_admin) and peran_user(j) == {ADMIN, peran.PERTAMINA}
			)
			assert frappe.db.get_value("User", j, FIELD_SANDI) and perlu_ganti(j)
			assert ditolak(lambda: buat_admin(j), frappe.ValidationError), "buat_admin took an existing user"
			assert ditolak(lambda: buat_admin("bukan-email"), frappe.ValidationError)

			# 13. the other roles: a cloud role is still refused if someone smuggles it in through simpan_user
			assert not any(r in peran_user(x) for x in (a, b, c, h, j) for r in PERAN_CLOUD)

			# 14. fix round 1: the rate limit, 5xx without passwords, stale boot, the marker race, the policy, the
			# scope-less MOR, OTP sign-ins in progress, no temporary password for oneself
			from frappe.sessions import get as ambil_boot
			from frappe.utils import password as modul_pw

			from bpt import peran as modul_peran

			pwc = bagus + "x1"  # c's password after step 9
			kunci_coba = frappe.cache.make_key(f"bpt_ganti_sandi:{c}")
			frappe.cache.delete(kunci_coba)
			frappe.set_user(c)
			for _ in range(10):
				try:
					ganti_sandi("salah-salah-1234", "Kopi-Hitam-8842-Siang!")
					raise AssertionError("a wrong old password was accepted")
				except frappe.AuthenticationError:
					raise AssertionError("401 on a wrong old password") from None
				except frappe.ValidationError:
					frappe.clear_messages()
			try:
				ganti_sandi(pwc, "Kopi-Hitam-8842-Siang!")  # the right one, but ten wrong ones came first
				raise AssertionError("the rate limit let the eleventh try through")
			except frappe.AuthenticationError:
				raise AssertionError("401 on the rate limit") from None
			except frappe.ValidationError as e:
				assert "Terlalu banyak" in str(e), str(e)
				frappe.clear_messages()
			assert sandi_cocok(c, pwc)
			frappe.cache.delete(kunci_coba)

			# the policy switched off: a weak password is still refused (the strength is judged in ganti_sandi)
			frappe.db.set_single_value("System Settings", "enable_password_policy", 0)
			frappe.clear_cache()
			assert ditolak(lambda: ganti_sandi(pwc, "aaaaaaaaaaaa"), frappe.ValidationError), (
				"a weak password passed with the policy off"
			)
			assert sandi_cocok(c, pwc)
			frappe.db.set_single_value("System Settings", "enable_password_policy", 1)
			frappe.clear_cache()

			# an unexpected error never reaches the Error Log (its metadata holds the request's form) or Sentry: nothing
			# calls log_error, the class name goes to bpt.akun.log, the client gets a 417
			dicatat, asli_log, asli_update = [], frappe.log_error, modul_pw.update_password
			n_galat = frappe.db.count("Error Log")

			def meledak(user, pwd, *x, **k):
				raise RuntimeError(f"boom {pwd}")

			def catat_asli(*x, **k):
				dicatat.append((x, k))
				return asli_log(*x, **k)

			frappe.log_error = catat_asli
			modul_pw.update_password = meledak
			baru5 = "Kopi-Hitam-8842-Siang!"
			try:
				# the request carries both passwords in its form, as a real call does
				minta("/api/method/bpt.replikasi.akun.ganti_sandi", "POST", pwd_lama=pwc, pwd_baru=baru5)
				assert ditolak(lambda: ganti_sandi(pwc, baru5), frappe.ValidationError), (
					"a 5xx escaped ganti_sandi"
				)
				frappe.set_user(a)
				tanda_a = frappe.db.get_value("User", c, FIELD_SANDI)
				assert ditolak(lambda: sandi_sementara(c), frappe.ValidationError), (
					"a 5xx escaped sandi_sementara"
				)
				assert frappe.db.get_value("User", c, FIELD_SANDI) == tanda_a, (
					"a failed sandi_sementara left a marker"
				)
				assert ditolak(lambda: buat_admin("cek-admin-z@contoh.invalid"), frappe.ValidationError)
				assert not frappe.db.exists("User", "cek-admin-z@contoh.invalid"), (
					"a failed buat_admin kept the user"
				)
			finally:
				frappe.log_error, modul_pw.update_password = asli_log, asli_update
				tanpa_minta()
			assert not dicatat, f"the 5xx path called log_error: {dicatat}"
			assert frappe.db.count("Error Log") == n_galat, "the 5xx path wrote an Error Log row"
			assert not frappe.db.exists("Error Log", {"metadata": ("like", f"%{pwc}%")}), (
				"a password is in Error Log.metadata"
			)
			assert not frappe.db.exists("Error Log", {"error": ("like", f"%{baru5}%")}), (
				"a password is in Error Log.error"
			)
			assert sandi_cocok(c, pwc) and not sandi_cocok(c, baru5), "a failed change changed the password"
			frappe.set_user(c)

			# the boot cache: the flag is fresh after a temporary password and after the change
			frappe.set_user(a)
			pw6 = sandi_sementara(c)
			frappe.set_user(c)
			assert ambil_boot().get("bpt_sandi_sementara") is True, "boot lacks the flag"
			assert ambil_boot().get("from_cache"), "the second boot wasn't cached: the test proves nothing"
			ganti_sandi(pw6, "Kopi-Hitam-9953-Malam!")
			assert ambil_boot().get("bpt_sandi_sementara") is False, "a stale boot brings the dialog back"

			# the marker race: a User document read before sandi_sementara must not undo it when simpan_user saves
			frappe.set_user(a)
			frappe.db.set_value("User", c, "reset_password_key", "kunci-lama", update_modified=False)
			basi = frappe.get_doc("User", c)
			assert not basi.get(FIELD_SANDI) and basi.reset_password_key == "kunci-lama"
			sandi_sementara(c)
			tanda_c = frappe.db.get_value("User", c, FIELD_SANDI)
			basi.modified = frappe.db.get_value(
				"User", c, "modified"
			)  # only the marker is stale, not the timestamp
			asli_get_doc, sekali = (
				frappe.get_doc,
				[basi],
			)  # only simpan_user's own read is stale, not Frappe's reload

			def get_doc_basi(*x, **k):
				return sekali.pop() if x == ("User", c) and sekali else asli_get_doc(*x, **k)

			frappe.get_doc = get_doc_basi
			try:
				simpan_user(c, "Budi Santoso Baru", peran.PERTAMINA_MOR, "MOR 3")
			finally:
				frappe.get_doc = asli_get_doc
			assert frappe.db.get_value("User", c, FIELD_SANDI) == tanda_c, (
				"simpan_user wrote back a stale marker"
			)
			assert not frappe.db.get_value("User", c, "reset_password_key"), (
				"simpan_user wrote back a stale reset key"
			)
			assert frappe.db.get_value("User", c, "first_name") == "Budi Santoso Baru"

			# a marked MOR user with no BPT in its MOR: saring would refuse everything, ganti_sandi must still pass
			frappe.db.delete("User Permission", {"user": c, "allow": ("in", modul_peran.DIATUR)})
			frappe.cache.hdel("user_permissions", c)
			frappe.set_user(c)
			minta("/api/method/bpt.replikasi.akun.ganti_sandi", "POST", pwd_lama="x", pwd_baru="y")
			modul_peran.saring()  # must not raise
			minta("/api/method/frappe.client.get_list", "POST", doctype="Plant Floor")
			assert ditolak(modul_peran.saring, frappe.PermissionError), (
				"a scope-less MOR user was not refused by saring"
			)
			tanpa_minta()

			# OTP sign-ins in progress end with a reset or a new password; another user's stay
			frappe.set_user(a)
			for kunci, nilai in (
				("zz11aa22_usr", c),
				("zz11aa22_pwd", "x"),
				("zz11aa22_otp_secret", "y"),
				("yy33bb44_usr", h),
				("yy33bb44_otp_secret", "z"),
				("xx55cc66_usr", c),
				("xx55cc66_otp_secret", "y"),
			):
				frappe.cache.set(kunci, nilai, 180)
			reset_2fa(c)
			assert all(
				frappe.cache.get(k) is None for k in ("zz11aa22_usr", "zz11aa22_pwd", "zz11aa22_otp_secret")
			), "an OTP sign-in started before the reset could still finish"
			assert frappe.cache.get("xx55cc66_usr") is None, "a second sign-in of the user stayed"
			assert frappe.cache.get("yy33bb44_usr"), "reset_2fa dropped another user's sign-in"
			frappe.cache.set("xx55cc66_usr", c, 180)
			frappe.cache.set("xx55cc66_otp_secret", "y", 180)
			sandi_sementara(c)
			assert (
				frappe.cache.get("xx55cc66_usr") is None and frappe.cache.get("xx55cc66_otp_secret") is None
			)
			assert frappe.cache.get("yy33bb44_usr") and frappe.cache.get("yy33bb44_otp_secret"), (
				"another user's sign-in dropped"
			)

			# a failing scan fails the action: nothing is half revoked
			set_default(f"{c}_otplogin", 1)
			set_default(f"{c}_otpsecret", "rahasia")
			frappe.db.sql(
				"insert into `tabSessions` (sid, user, lastupdate, sessiondata) values ('cekadmin5', %s, now(), '{}')",
				c,
			)

			def pindai_gagal(*x, **k):
				raise ConnectionError("redis hilang")

			frappe.cache.scan_iter = pindai_gagal
			try:
				assert ditolak(lambda: reset_2fa(c), frappe.ValidationError), (
					"reset_2fa reported success after a scan error"
				)
			finally:
				del frappe.cache.scan_iter
			assert get_default(f"{c}_otplogin") == "1" and get_default(f"{c}_otpsecret"), (
				"a failed reset left it half done"
			)
			assert frappe.db.count("Sessions", {"user": c}), "a failed reset ended the sessions"

			# no temporary password for oneself (it would only lock the admin out: it has ganti_sandi)
			assert ditolak(lambda: sandi_sementara(a), frappe.PermissionError)
			assert not frappe.db.get_value("User", a, FIELD_SANDI)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for k in ("zz11aa22", "yy33bb44", "xx55cc66"):  # raw cache keys: a rollback doesn't take them back
			for akhiran in ("_usr", "_pwd", "_otp_secret", "_token"):
				frappe.cache.delete(k + akhiran)
		frappe.cache.delete(frappe.cache.make_key(f"bpt_ganti_sandi:{c}"))
		frappe.cache.hdel("bootinfo", c)
		frappe.clear_cache()
		frappe.local.request, frappe.local.form_dict = lama_req, lama_form
		frappe.set_user(lama_user)
	nanti = {t: frappe.db.count(t) for t in tabel}
	assert nanti == sebelum, f"the check left rows behind: {sebelum} -> {nanti}"
	assert not frappe.db.exists("User", {"name": ("like", "cek-admin-%")})

	# the audit log: every action, the actor, no password
	with open(berkas) as fh:
		fh.seek(mulai)
		isi = fh.read()
	for aksi in ("simpan_user", "sandi_sementara", "reset_2fa", "ganti_sandi", "buat_admin"):
		assert f'"aksi":"{aksi}"' in isi, f"no audit line for {aksi}"
	assert a in isi and c in isi and '"peer":true' in isi, (
		"the audit lacks the actor, the target or the peer flag"
	)
	assert '"aksi":"tolak"' in isi and '"alasan":"target"' in isi, "no audit line for a refused attempt"
	assert '"sebelum":{' in isi and '"berubah":[' in isi, "the audit lacks the before-values"
	for rahasia in (
		pw,
		pw2,
		pw_admin,
		bagus,
		pwc,
		pw6,
		baru5,
		pw_otp,
		pw_otp2,
		kunci_admin["kunci"],
		"pwd",
		"pwd_baru",
		"pwd_lama",
		"password",
	):
		assert rahasia not in isi, f"the audit log holds {rahasia!r}"
	return f"ok, rows before == after: {sebelum}"
