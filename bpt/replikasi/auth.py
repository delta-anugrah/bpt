"""Token and OAuth hardening for the hybrid cloud/on-prem split (design: docs/superpowers/specs/
2026-10-23-bpt-onprem-cloud-design.md, §6.2 layer 4 and §15 items 9-10). Why this module exists:

Frappe runs every `before_request` hook inside `init_request`, BEFORE `validate_auth` turns an API key or
OAuth bearer into a user (frappe/app.py: init_request() then validate_auth()). So during `peran.saring` a
token-authenticated request is still Guest, and `peran._bebas` treats Guest as free: the tenant scope's
hardening in `saring` is skipped for any request that authenticates by `Authorization: token key:secret` or an
OAuth bearer. (`blokir.tolak` never looks at the user, so the module block still applies; native User
Permissions also still filter lists. What is lost is saring's extra hardening.) On top of that, Frappe ships
OAuth dynamic client registration ON, and its oauth2 endpoints are allow_guest, so any logged-in BPT user (or
a stranger) can mint a bearer for themselves and ride that gap.

The fix lives where the user is known: `auth_hooks` run inside `validate_auth`, after the key is resolved. BPT
has no API integrations today, so the rule is simple and strict: a request that authenticated by Authorization
header is refused unless the user is System Manager or Administrator (who are already outside the scope,
`peran._bebas`). The replication user (role `replikasi.PERAN`) is one non-admin token caller: layer 4b lets it
call only `sumber.METODE`, by token, in mode sumber, and refuses every other request of it: a session (cookie
or `sid`), a header that is not exactly key:secret, or another user's key. A bengkel PC's account (role
`akun_pc.PERAN`, PC BPT, `_saring_pc`) is the other one, and so is a SPBE PC's account (`Gate SPBE`): only its role's
methods in `perangkat.METODE_PERAN`, by its own token, in tunggal or sumber, with that role as its only role and
from its IP list when it has one. The OAuth provider is turned off in
setup and blocked in `blokir`.

On the cloud (mode sumber) only the replication user and PC accounts may authenticate by header: every
Desk user, Administrator and System Managers included, signs in with the OTP there (`akun.py`), and a key
skips it (leak-hunt R3 of the cloud-accounts plan). Standalone keeps the admins' tokens. On the copy
(`replikasi.salinan_atau_asing`, an unknown mode included) no request may authenticate by header at all,
Administrator included: an API key or bearer skips the OTP, and the copy requires 2FA for every user,
Administrator included (`akun.py`; only a bench-made session skips it). The copy pulls from the cloud; nothing
calls into it by token.
"""

import hmac

import frappe

# the Gate SPBE pull, lookup and photo doors (contract 4.8a and 12, master-spbe design 3)
_SPBE_PINTU = (
	"bpt.spbe.tarik_dokumen", "bpt.spbe.cek_dokumen", "bpt.spbe.tarik_master", "bpt.spbe.cari", "bpt.spbe.daftar_tag",
	"bpt.spbe.gi", "bpt.spbe.unggah_foto", "bpt.kejadian.terima", "bpt.wajah_gagal.terima",
)

from bpt import replikasi

TOLAK = "API token tidak diizinkan di BPT."
# the PC gate's site config keys before the 2026-11-17 rename (now bpt_perangkat_ip, bpt_perangkat_gerbang): PC tokens
# are refused while either is left, or a server upgraded with only the old keys would lose its per-PC IP list
KONFIG_LAMA = ("bpt_mesin_ip", "bpt_mesin_gerbang")


def _pakai_token() -> bool:
	"""True when this request authenticated by an Authorization header (API key or OAuth bearer), not a session cookie."""
	header = frappe.get_request_header("Authorization") or ""
	return header.split(" ", 1)[0].lower() in ("token", "bearer", "basic")


def saring_token():
	"""auth_hook (runs inside validate_auth, after the key sets the user). A token request is allowed only for users
	already outside the BPT scope; everyone else is refused, because before_request judged them as Guest and skipped
	saring's scope hardening."""
	if not getattr(frappe.local, "request", None):
		return
	user = frappe.session.user
	if user in ("", "Guest"):
		return  # not authenticated: Frappe's own validate_auth raises AuthenticationError
	from bpt.replikasi import akun

	# a role of the other mode (e.g. written with SQL) loses its token, admins included (Administrator is never
	# refused: `user_terlarang` skips it)
	ini = akun.user_terlarang(user)
	if ini:
		replikasi.audit_terbatas(
			"token", user, hasil="tolak:akun-mode", user=user, peran=sorted(ini), path=replikasi.jalur()
		)
		frappe.throw(TOLAK, frappe.PermissionError)
	if _pakai_token() and replikasi.salinan_atau_asing():
		# the copy: a token or bearer skips the OTP, so nobody signs in by header there, Administrator included
		replikasi.audit_terbatas(
			"token", user, hasil="tolak:token-salinan", user=user, path=replikasi.jalur()
		)
		frappe.throw(TOLAK, frappe.PermissionError)
	from bpt import perangkat

	if perangkat.pengguna_pc(user):
		_saring_pc(user)  # every request of a PC account (BPT or SPBE), cookie session included
		return
	if replikasi.pengguna_replikasi(user):
		_saring_replikasi(user)  # every request of this user, cookie session included
		return
	if not _pakai_token():
		return
	if replikasi.mode() == "tunggal" and (
		user == "Administrator" or "System Manager" in frappe.get_roles(user)
	):
		return
	if replikasi.mode() == "sumber":
		# a key or bearer skips the cloud's sign-in rules (the OTP of whoever `akun.perlu_otp` names, the
		# password POST of a password-only account; leak-hunt R3 of the cloud-accounts plan): only the
		# replication user and PC accounts (above) keep a token there
		replikasi.audit_terbatas("token", user, hasil="tolak:token-sumber", user=user, path=replikasi.jalur())
		frappe.throw(TOLAK, frappe.PermissionError)
	# any Desk user can send a token header with its cookie in a loop: one line per minute, so it can't flush the log
	replikasi.audit_terbatas("token", user, hasil="tolak:token", user=user, path=replikasi.jalur())
	frappe.throw(TOLAK, frappe.PermissionError)


def _saring_replikasi(user: str) -> None:
	"""Layer 4b (§6.2): the replication user may only call the replication methods, only by API token, only on the
	cloud. A cookie session, any other path, or another mode is refused with the generic text."""
	from bpt import blokir
	from bpt.replikasi import sumber

	info = {"user": user, "path": replikasi.jalur()}
	cara, _, token = (frappe.get_request_header("Authorization") or "").partition(" ")
	_token_sendiri(user, cara, token, "4b", info)
	if replikasi.mode() != "sumber":
		replikasi.tolak_terbatas("4b:mode", **info)
	kind, nama, _args = blokir.panggilan()
	if kind != "method" or nama not in sumber.METODE:
		replikasi.tolak_terbatas("4b:metode", **info)


def _token_sendiri(user: str, cara: str, token: str, lapis: str, info: dict) -> None:
	"""The request authenticated by `Authorization: token` with exactly this user's own key:secret and no session.
	Frappe keeps a cookie session's user even when a token header comes too (auth.validate_api_key_secret sets
	the user only for Guest), and silently ignores a token that does not split into exactly key:secret. So a
	session (cookie, or a `sid` form field) is refused outright, the header must be exactly key:secret, and the
	key must be this user's own. A token login leaves session.sid = the user (frappe.set_user), never a hash."""
	if cara.lower() != "token":
		replikasi.tolak_terbatas(f"{lapis}:bukan-token", **info)
	# Frappe-Authorization-Source makes Frappe look the key up in another DocType and take its `user` field
	sumber_auth = frappe.get_request_header("Frappe-Authorization-Source")
	if sumber_auth and sumber_auth != "User":
		replikasi.tolak_terbatas(f"{lapis}:sumber-auth", **info)
	kue = frappe.request.cookies.get("sid") or "Guest"
	if kue != "Guest" or frappe.session.sid not in ("Guest", user):
		replikasi.tolak_terbatas(f"{lapis}:sesi", **info)
	bagian = token.strip().split(":")
	if len(bagian) != 2 or not all(bagian):
		replikasi.tolak_terbatas(f"{lapis}:bentuk-token", **info)
	sendiri = frappe.db.get_value("User", user, "api_key")
	if not sendiri or not hmac.compare_digest(bagian[0].encode(), sendiri.encode()):
		replikasi.tolak_terbatas(f"{lapis}:kunci-lain", **info)


def _saring_pc(user: str) -> None:
	"""A site PC's account, both roles (`PC BPT` and `Gate SPBE`, Phase 2): only the methods of its role in
	`perangkat.METODE_PERAN` (the one table of which role may call what), only by its own API token, only in tunggal or
	sumber, only while that role is its one role, and from an address on its IP list when site config
	`bpt_perangkat_ip` has one for it (`X-BPT-IP`, which nginx's `perangkat.<domain>` block overwrites). `X-BPT-IP` is
	trusted only behind the gate secret (like `sumber._jaga`): in mode sumber always, elsewhere when site config
	`bpt_perangkat_gerbang` is set or the PC has an IP list, `X-BPT-Gerbang-Perangkat` (overwritten by the same nginx
	block) must equal it (>= 32 characters); a missing or malformed secret then fails closed. Anything else is refused
	with the generic text; the reason goes to the audit log as `pc:<alasan>`."""
	import ipaddress

	from bpt import blokir, perangkat
	from bpt.replikasi import akun

	info = {"user": user, "path": replikasi.jalur()}
	cara, _, token = (frappe.get_request_header("Authorization") or "").partition(" ")
	_token_sendiri(user, cara, token, "pc", info)
	if replikasi.mode() not in ("tunggal", "sumber"):
		replikasi.tolak_terbatas("pc:mode", **info)
	roles = akun.peran_user(user)
	peran_pc = next(iter(roles)) if len(roles) == 1 else None
	if peran_pc not in perangkat.METODE_PERAN:
		replikasi.tolak_terbatas("pc:peran", **info)  # a PC account holds exactly one role (akun_pc._buat_akun)
	kind, nama, _args = blokir.panggilan()
	if kind != "method" or nama not in perangkat.METODE_PERAN[peran_pc]:
		replikasi.tolak_terbatas("pc:metode", **info)
	# keys renamed 2026-11-17 (mesin -> perangkat): a server still holding one would silently drop its per-PC IP list
	if any(replikasi.konfig(k) is not None for k in KONFIG_LAMA):
		replikasi.tolak_terbatas("pc:konfig-lama", **info)
	daftar_ip = replikasi.konfig("bpt_perangkat_ip")
	if daftar_ip is not None and not isinstance(daftar_ip, dict):
		replikasi.tolak_terbatas("pc:ip-config", **info)  # a malformed list fails closed for every PC
	ada_ip = daftar_ip is not None and user in daftar_ip
	gerbang = replikasi.konfig("bpt_perangkat_gerbang")
	# the cloud always requires the secret, with no opt-out (fail closed): without it a PC token would work on any
	# vhost that forwards Authorization, skipping nginx's body cap and one-path filter
	wajib = replikasi.mode() == "sumber"
	if gerbang is not None or ada_ip or wajib:
		# without the secret nginx adds, X-BPT-IP is whatever the caller wrote (the demo vhost passes headers on)
		kiriman = frappe.get_request_header("X-BPT-Gerbang-Perangkat") or ""
		if not isinstance(gerbang, str) or len(gerbang) < 32:
			replikasi.tolak_terbatas("pc:gerbang-config", **info)
		if not hmac.compare_digest(gerbang.encode(), kiriman.encode("utf-8", "replace")):
			replikasi.tolak_terbatas("pc:gerbang", **info)
	if not ada_ip:
		return
	ip = (frappe.get_request_header("X-BPT-IP") or "")[:64]
	info["ip"] = ip
	jaringan = daftar_ip[user]
	if not isinstance(jaringan, list) or not jaringan:
		replikasi.tolak_terbatas("pc:ip-config", **info)
	try:
		jaringan = [ipaddress.ip_network(str(x), strict=False) for x in jaringan]
	except ValueError:
		replikasi.tolak_terbatas("pc:ip-config", **info)
	try:
		alamat = ipaddress.ip_address(ip.strip())
	except ValueError:
		replikasi.tolak_terbatas("pc:ip-rusak", **info)
	if not any(alamat in j for j in jaringan):
		replikasi.tolak_terbatas("pc:ip", **info)


AKUN_UJI = "cek-replikasi@contoh.invalid"
AKUN_ADMIN = "cek-replikasi-admin@contoh.invalid"  # a throwaway System Manager with its own API key


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.auth._check`. Drives real HTTP requests through
	Frappe's WSGI app (not the hooks directly), so it catches the request-lifecycle ordering a direct hook call cannot:
	init_request (where before_request runs) precedes validate_auth (where the token sets the user and this auth_hook
	runs). Unlike the other _check()s this one must COMMIT, because a WSGI request opens its own connection and can't see
	an uncommitted key. It cleans up in `finally` so it leaves nothing behind: a throwaway non-admin user (not a demo
	user, so it needs no seed) and any OAuth client the probe created are deleted."""
	import glob

	import frappe.app
	from werkzeug.test import Client

	# first, before any write: these two defaults must stay off (a regression guard)
	assert not frappe.db.get_single_value("System Settings", "allow_error_traceback"), (
		"run migrate: setup._ensure_brand turns it off"
	)
	assert not frappe.db.get_single_value("OAuth Settings", "enable_dynamic_client_registration"), (
		"run migrate: setup._ensure_brand turns it off"
	)
	assert not frappe.db.get_single_value("System Settings", "enable_telemetry"), (
		"run migrate: setup._ensure_brand turns telemetry (and with it Sentry) off"
	)

	app = frappe.app.application
	site = frappe.local.site

	def isi_log() -> str:
		"""bpt.replikasi.log and its rotated files, each file closed after reading."""
		isi = []
		for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")):
			with open(f) as b:
				isi.append(b.read())
		return "".join(isi)

	def call(path, method="GET", auth=None, client=None, form=None, kepala=None, **json_body):
		env = {"HTTP_HOST": site, "HTTP_X_FORWARDED_FOR": "127.0.0.1"}
		for k, v in (kepala or {}).items():
			env["HTTP_" + k.upper().replace("-", "_")] = v
		if auth:
			env["HTTP_AUTHORIZATION"] = auth
		kw = {"method": method, "environ_overrides": env}
		if json_body:
			kw["json"] = json_body
		if form:
			kw["data"] = form
		resp = (client or Client(app)).open(path, **kw)
		try:
			data = frappe.parse_json(resp.get_data(as_text=True))
		except Exception:
			data = {}
		return resp.status_code, data

	frappe.set_user("Administrator")
	m = "/api/method/"

	# 1. OAuth dynamic client registration must be refused for an anonymous caller.
	call(
		m + "frappe.integrations.oauth2.register_client",
		"POST",
		client_name="cek-replikasi",
		redirect_uris=["https://x.invalid/cb"],
		grant_types=["authorization_code"],
		response_types=["code"],
	)
	created = frappe.get_all("OAuth Client", filters={"app_name": "cek-replikasi"}, pluck="name")
	for name in created:
		frappe.delete_doc("OAuth Client", name, force=True, ignore_permissions=True)
	frappe.db.commit()
	assert not created, (
		"OAuth dynamic client registration created a client as Guest; run migrate after the fix"
	)

	# 2. A non-admin's API key must not work: the token request is refused, so the before_request scope gate it skipped
	#    can never be reached. Use a throwaway System User (no scope, no System Manager), created and deleted here.
	if frappe.db.exists("User", AKUN_UJI):
		frappe.delete_doc("User", AKUN_UJI, force=True, ignore_permissions=True)
	key, secret = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
	user = frappe.get_doc(
		doctype="User",
		email=AKUN_UJI,
		first_name="Cek Replikasi",
		user_type="System User",
		api_key=key,
		api_secret=secret,
		send_welcome_email=0,
	).insert(ignore_permissions=True)
	frappe.db.commit()
	try:
		code, data = call(
			m + "frappe.client.get_list", "GET", auth=f"token {key}:{secret}", doctype="Tabung LPG"
		)
		refused = code in (401, 403) or (
			isinstance(data, dict) and data.get("exc_type") in ("PermissionError", "AuthenticationError")
		)
		assert refused, f"token request for a non-admin was not refused (status {code}): {str(data)[:200]}"

		# 3. a cookie session that also sends a token header is refused every time, but a loop of such calls writes
		#    at most one audit line per minute (it must not flush the rotated audit log), and the path is cut short
		from frappe.utils.password import update_password

		pw = frappe.generate_hash(length=24) + "aA1!"
		update_password(AKUN_UJI, pw)
		frappe.db.commit()
		frappe.cache.delete(replikasi.kunci_tolak("token", AKUN_UJI))
		c = Client(app)
		code, _ = call(m + "login", "POST", client=c, form={"usr": AKUN_UJI, "pwd": pw})
		assert code == 200, f"login of the throwaway user: {code}"
		frappe.set_user("Administrator")

		def baris_token():
			return [b for b in isi_log().splitlines() if '"tolak:token"' in b and AKUN_UJI in b]

		sebelum = set(baris_token())
		panjang = m + "frappe.auth.get_logged_user" + "x" * 500
		for i in range(3):
			code, data = call(panjang, auth="token x", client=c)
			frappe.set_user("Administrator")
			assert code == 403 and TOLAK in str(data), (
				f"cookie plus token header, call {i + 1}: {code} {data}"
			)
		baru = [b for b in baris_token() if b not in sebelum]
		assert len(baru) <= 1, f"3 refused token calls wrote {len(baru)} audit lines, want at most 1: {baru}"
		assert all(len(frappe.parse_json(b[b.index("{") :])["path"]) <= 200 for b in baru), (
			"audit path not cut"
		)

		# 4. the copy: no header sign-in at all, a System Manager's key and the same key as Basic included (a token
		#    skips the OTP the copy requires), nor on the cloud (it requires the OTP too: leak-hunt R3 of the
		#    cloud-accounts plan); standalone still takes it. An unknown mode is a copy.
		import base64

		from bpt.replikasi import konfig_uji

		if frappe.db.exists("User", AKUN_ADMIN):
			frappe.delete_doc("User", AKUN_ADMIN, force=True, ignore_permissions=True)
		k2, s2 = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
		frappe.get_doc(
			doctype="User",
			email=AKUN_ADMIN,
			first_name="Cek Admin",
			user_type="System User",
			roles=[{"role": "System Manager"}],
			api_key=k2,
			api_secret=s2,
			send_welcome_email=0,
		).insert(ignore_permissions=True)
		frappe.db.commit()
		basic = "Basic " + base64.b64encode(f"{k2}:{s2}".encode()).decode()
		for mode_uji, boleh in (("tunggal", True), ("sumber", False), ("salinan", False), ("Salinan", False)):
			for cara in (f"token {k2}:{s2}", basic):
				frappe.cache.delete(replikasi.kunci_tolak("token", AKUN_ADMIN))
				with konfig_uji(bpt_mode=mode_uji):
					code, data = call(m + "frappe.auth.get_logged_user", auth=cara)
				frappe.set_user("Administrator")
				if boleh:
					assert code == 200 and data.get("message") == AKUN_ADMIN, (
						f"control: a System Manager's {cara.split()[0]} in mode {mode_uji}: {code} {str(data)[:200]}"
					)
				else:
					assert code == 403 and TOLAK in str(data), (
						f"a System Manager's {cara.split()[0]} worked in mode {mode_uji!r}: "
						f"{code} {str(data)[:200]}"
					)
		# a System Manager's OAuth bearer is a header sign-in too: standalone takes it, the cloud refuses it
		# (fix round 2 F2 of the cloud-accounts plan)
		klien_oauth = frappe.get_doc(
			doctype="OAuth Client",
			app_name="Cek BPT",
			scopes="all openid",
			redirect_uris="https://contoh.invalid/cb",
			default_redirect_uri="https://contoh.invalid/cb",
			grant_type="Authorization Code",
			response_type="Code",
		).insert(ignore_permissions=True)
		akses = frappe.generate_hash(length=30)
		frappe.get_doc(
			doctype="OAuth Bearer Token",
			client=klien_oauth.name,
			user=AKUN_ADMIN,
			scopes="all openid",
			access_token=akses,
			refresh_token=frappe.generate_hash(length=30),
			expiration_time=frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=1),
			expires_in=3600,
			status="Active",
		).insert(ignore_permissions=True)
		frappe.db.commit()
		try:
			for mode_uji, boleh in (("tunggal", True), ("sumber", False)):
				frappe.cache.delete(replikasi.kunci_tolak("token", AKUN_ADMIN))
				with konfig_uji(bpt_mode=mode_uji):
					code, data = call(m + "frappe.auth.get_logged_user", auth=f"Bearer {akses}")
				frappe.set_user("Administrator")
				if boleh:
					assert code == 200 and data.get("message") == AKUN_ADMIN, (
						f"control: a System Manager's bearer on a standalone site: {code} {str(data)[:200]}"
					)
				else:
					assert code == 403 and TOLAK in str(data), (
						f"a System Manager's bearer worked on the cloud: {code} {str(data)[:200]}"
					)
		finally:
			frappe.db.delete("OAuth Bearer Token", {"client": klien_oauth.name})
			frappe.delete_doc("OAuth Client", klien_oauth.name, force=True, ignore_permissions=True)
			frappe.db.commit()
		# 5. site PC accounts (integrasi-lokasi Phase 2, Task 2.2b): PC BPT and Gate SPBE are the same kind of
		#    caller, each with its own method table (`perangkat.METODE_PERAN`); both roles at once is `pc:peran`.
		#    Layer 0 is off (it has its own check), so the PC gate behind it is what answers.
		from bpt import perangkat, perangkat_gerbang

		pc = {
			"bpt": ("cek-pc-bpt@contoh.invalid", ("PC BPT",)),
			"spbe": ("cek-pc-spbe@contoh.invalid", ("Gate SPBE",)),
			"ganda": ("cek-pc-ganda@contoh.invalid", ("PC BPT", "Gate SPBE")),
		}
		kunci_pc = {}
		gerbang_pc = frappe.generate_hash(length=40)
		try:
			for nama_pc, (email_pc, peran_pc) in pc.items():
				if frappe.db.exists("User", email_pc):
					frappe.delete_doc("User", email_pc, force=True, ignore_permissions=True)
				kunci_pc[nama_pc] = (frappe.generate_hash(length=15), frappe.generate_hash(length=15))
				frappe.get_doc(
					doctype="User",
					email=email_pc,
					first_name="Cek PC",
					user_type="Website User",
					roles=[{"role": r} for r in peran_pc],
					api_key=kunci_pc[nama_pc][0],
					api_secret=kunci_pc[nama_pc][1],
					send_welcome_email=0,
				).insert(ignore_permissions=True)
			frappe.db.commit()

			def panggil_pc(nama_pc, metode, cara="POST", mode="tunggal", gerbang=gerbang_pc):
				"""One call of a PC account; returns (status, data, the audit reasons of this call). `gerbang` is the
				site's secret (None: unset); the request always sends `gerbang_pc`."""
				email_pc = pc[nama_pc][0]
				replikasi.reset_tolak()
				awal = {b for b in isi_log().splitlines() if email_pc in b}
				with (
					konfig_uji(bpt_mode=mode, bpt_perangkat_gerbang=gerbang),
					perangkat_gerbang._tanpa_saring(),
				):
					code, data = call(
						m + metode,
						cara,
						auth="token {}:{}".format(*kunci_pc[nama_pc]),
						kepala={"X-BPT-Gerbang-Perangkat": gerbang_pc},
					)
				frappe.set_user("Administrator")
				alasan = {
					frappe.parse_json(b[b.index("{") :]).get("hasil")
					for b in isi_log().splitlines()
					if email_pc in b and b not in awal
				}
				return code, data, alasan

			assert perangkat.METODE_PERAN == {
				"PC BPT": (
					"bpt.retest.kirim", "bpt.kamera.unggah", "bpt.perangkat.lapor", "bpt.perangkat.perpanjang",
					"bpt.perangkat.unduh",
				),
				"Gate SPBE": (
					"bpt.spbe.kirim", "bpt.spbe.tarik_dokumen", "bpt.spbe.cek_dokumen", "bpt.spbe.tarik_master",
					"bpt.spbe.cari", "bpt.spbe.daftar_tag", "bpt.spbe.gi", "bpt.spbe.unggah_foto", "bpt.kejadian.terima", "bpt.wajah_gagal.terima",
					"bpt.perangkat.lapor", "bpt.perangkat.perpanjang",
					"bpt.perangkat.unduh",
				),
			}, "perangkat.METODE_PERAN changed: the contract and the agent mirror it"
			assert perangkat.pengguna_pc(pc["bpt"][0]) and perangkat.pengguna_pc(pc["spbe"][0])
			assert not perangkat.pengguna_pc("Administrator") and not perangkat.pengguna_pc("Guest")
			assert not perangkat.pengguna_pc(AKUN_UJI), "a user with no PC role counted as a PC"

			# Gate SPBE: its own method passes the gate (the Phase 1 stub answers 417, or a perangkat refusal later)
			code, data, alasan = panggil_pc("spbe", "bpt.spbe.kirim")
			assert "tolak:pc:metode" not in alasan and code in (417, 403), (
				f"Gate SPBE on bpt.spbe.kirim: {code} {alasan} {str(data)[:200]}"
			)
			code, data, alasan = panggil_pc("spbe", "bpt.mesin.kirim")  # the retired machine door: gone, refused
			assert code == 403 and "tolak:pc:metode" in alasan, (
				f"Gate SPBE on bpt.mesin.kirim: {code} {alasan} {str(data)[:200]}"
			)
			# the cloud always needs the gate secret (fail closed): unset there, a PC token is refused
			code, data, alasan = panggil_pc("bpt", "bpt.perangkat.lapor", mode="sumber", gerbang=None)
			assert code == 403 and "tolak:pc:gerbang-config" in alasan, (
				f"PC BPT on the cloud without a gate secret: {code} {alasan} {str(data)[:200]}"
			)
			# a pre-rename key left in site config refuses every PC token, the right secret sent or not
			for lama in KONFIG_LAMA:
				with konfig_uji(**{lama: "x" * 40}):
					code, data, alasan = panggil_pc("bpt", "bpt.perangkat.lapor", mode="sumber")
				assert code == 403 and "tolak:pc:konfig-lama" in alasan, (
					f"PC BPT with {lama} left in site config: {code} {alasan} {str(data)[:200]}"
				)
			# tunggal without a secret and without an IP list: the token gate lets the method itself answer
			code, data, alasan = panggil_pc("bpt", "bpt.perangkat.lapor", gerbang=None)
			assert not {a for a in alasan if a.startswith("tolak:pc:")}, (
				f"PC BPT in tunggal without a secret: {code} {alasan} {str(data)[:200]}"
			)
			code, data, alasan = panggil_pc("spbe", "bpt.perangkat.lapor", "GET")
			# refused by the HTTP method (POST only), not by the PC method table, which allows lapor
			assert code == 403 and "tolak:pc:metode" not in alasan, (
				f"Gate SPBE GET on bpt.perangkat.lapor (POST only): {code} {alasan} {str(data)[:200]}"
			)
			code, data, alasan = panggil_pc("spbe", "frappe.auth.get_logged_user", "POST")
			assert code == 403 and "tolak:pc:metode" in alasan, (
				f"Gate SPBE on another method: {code} {alasan} {str(data)[:200]}"
			)
			# PC BPT: the shared device methods pass, bpt.spbe.kirim is not its own
			code, data, alasan = panggil_pc("bpt", "bpt.perangkat.lapor")
			assert "tolak:pc:metode" not in alasan and "tolak:pc:peran" not in alasan, (
				f"PC BPT on bpt.perangkat.lapor: {code} {alasan} {str(data)[:200]}"
			)
			for metode in (*_SPBE_PINTU, "bpt.spbe.kirim"):
				code, data, alasan = panggil_pc("bpt", metode)
				assert code == 403 and "tolak:pc:metode" in alasan, f"PC BPT on {metode}: {code} {alasan} {str(data)[:200]}"
			# contract 4.8a: the two pull doors are Gate SPBE's own (in tunggal the door answers `spbe:mode`, past the gate)
			for metode in _SPBE_PINTU:
				code, data, alasan = panggil_pc("spbe", metode)
				assert "tolak:pc:metode" not in alasan and "tolak:pc:peran" not in alasan and code in (403, 417), (
					f"Gate SPBE on {metode}: {code} {alasan} {str(data)[:200]}"
				)
			# jalur retest C2, C3: the retest and photo doors are PC BPT's own (in tunggal the door answers
			# `retest:mode`/`kamera:mode`, past the gate), never a Gate SPBE's
			for metode in ("bpt.retest.kirim", "bpt.kamera.unggah"):
				code, data, alasan = panggil_pc("bpt", metode)
				assert "tolak:pc:metode" not in alasan and "tolak:pc:peran" not in alasan and code in (403, 417), (
					f"PC BPT on {metode}: {code} {alasan} {str(data)[:200]}"
				)
				code, data, alasan = panggil_pc("spbe", metode)
				assert code == 403 and "tolak:pc:metode" in alasan, (
					f"Gate SPBE on {metode}: {code} {alasan} {str(data)[:200]}"
				)
			# both roles: one role only
			for metode in ("bpt.perangkat.lapor", "bpt.spbe.kirim"):
				code, data, alasan = panggil_pc("ganda", metode)
				assert code == 403 and "tolak:pc:peran" in alasan, (
					f"both PC roles on {metode}: {code} {alasan} {str(data)[:200]}"
				)
		finally:
			frappe.set_user("Administrator")
			for email_pc, _ in pc.values():
				frappe.cache.delete(replikasi.kunci_tolak("token", email_pc))
				if frappe.db.exists("User", email_pc):
					frappe.delete_doc("User", email_pc, force=True, ignore_permissions=True)
			frappe.db.commit()
			replikasi.reset_tolak()
		# the held-back count of a throttled refusal keeps its TTL fresh on every hold (a short TTL here: the real one
		# is minutes): a hold, 2 s, a hold, 2 s past the first one's expiry -> the count is still there and is carried
		import time

		jenis, wie = "tolak:cek-tahan", "cek-tahan@contoh.invalid"
		replikasi.reset_tolak()
		lama = replikasi.TAHAN_TTL
		replikasi.TAHAN_TTL = 3
		try:
			assert replikasi.audit_terbatas(jenis, wie, hasil="cek-tahan")  # the window's line
			assert not replikasi.audit_terbatas(jenis, wie, hasil="cek-tahan")  # hold 1 (ttl 3 s)
			time.sleep(2)
			assert not replikasi.audit_terbatas(jenis, wie, hasil="cek-tahan")  # hold 2 renews it
			time.sleep(2)  # 4 s since hold 1: it would be gone without the renewal
			tahan = replikasi.kunci_tolak(jenis + ":ditahan", wie)
			assert int(frappe.cache.get(tahan) or 0) == 2, (
				"the held-back count was lost before its last hold expired"
			)
			frappe.cache.delete(replikasi.kunci_tolak(jenis, wie))  # the window ends
			assert replikasi.audit_terbatas(jenis, wie, hasil="cek-tahan")  # the next line carries it
			assert not frappe.cache.get(tahan), "the held-back count was not consumed"
		finally:
			replikasi.TAHAN_TTL = lama
			replikasi.reset_tolak()
	finally:
		frappe.set_user("Administrator")
		frappe.cache.delete(replikasi.kunci_tolak("token", AKUN_UJI))
		frappe.cache.delete(replikasi.kunci_tolak("token", AKUN_ADMIN))
		frappe.delete_doc("User", user.name, force=True, ignore_permissions=True)
		if frappe.db.exists("User", AKUN_ADMIN):
			frappe.delete_doc("User", AKUN_ADMIN, force=True, ignore_permissions=True)
		frappe.db.commit()

	return "ok"
