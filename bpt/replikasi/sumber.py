"""The cloud's read-only replication endpoint (mode `sumber`; design §6.2). Pertamina's on-prem copy pulls the change
log through `tarik`; this module decides who may call it, and Task 12's page building sits behind that.

Five layers must all pass, outside in. Each exists because of how Frappe and nginx behave:
1. Cloud firewall: port 443 of the replication host is open to Pertamina's egress IPs only.
2. nginx, a server block of its own: TLS 1.3, a client certificate from our private CA (`ssl_verify_client on` + CRL),
   `allow` Pertamina's IPs, exact `location =` for the replication methods only (an allowlist, so oauth2,
   upload_file and every other path never reach the app), `limit_req`, small bodies, short timeouts.
3. nginx to the app: nginx OVERWRITES `X-BPT-Gerbang` (a shared secret), `X-BPT-Sertifikat`
   (`$ssl_client_escaped_cert`) and `X-BPT-IP` (`$remote_addr`) and clears `X-Forwarded-For`; the main vhost
   strips `X-BPT-*`. The app trusts these headers only because the gate secret proves nginx set them.
4. `auth_hooks` (`replikasi.auth.saring_token`): Frappe runs `before_request` BEFORE `validate_auth` turns an API key
   into a user, so a token request is still Guest there; the hook runs after. (a) only admins and the replication
   user may log in by `Authorization`; (b) the replication user may only call `METODE`, by token, in mode sumber,
   judged by `blokir.panggilan()` (every spelling of a path), and never with a cookie session.
5. `_jaga()`, first in every endpoint: mode sumber; the gate compared in constant time; the user is a registered
   client; the SHA-256 of its client certificate (PEM unescaped, DER hashed) is registered FOR THAT USER, so a leaked
   API key is useless without its certificate; `X-BPT-IP` in that client's networks (Frappe takes
   `request_ip` from the first `X-Forwarded-For` entry, which a client can forge, and API-key login ignores
   `User.restrict_ip`); our own Redis rate limit per certificate fingerprint (`frappe.rate_limiter.rate_limit` keys on
   a form field or the forgeable IP).
Frappe compares the API secret with `==`, not in constant time. That is acceptable only because layers 1-3 and the
certificate binding stand in front of it (tested end to end in P4).

Every refusal is the same generic text with a request id (`replikasi.tolak`); the reason is only in the audit log
`sites/<site>/logs/bpt.replikasi.log`, which never holds the gate, a PEM or a record.
"""

import hashlib
import hmac
import ipaddress
import os
import secrets
import ssl
from urllib.parse import unquote

import frappe

from bpt import replikasi

METODE = ("bpt.replikasi.sumber.tarik",)  # what the replication user may call (layer 4b)
VERSI = 1  # wire format version
BATAS_PANGGIL = 120  # calls per JENDELA s per certificate; config bpt_replikasi_batas_panggil overrides
JENDELA = 60


def sidik(pem_escaped: str | None) -> str:
	"""SHA-256 (hex) of the DER of a URL-escaped PEM certificate, as nginx's `$ssl_client_escaped_cert` sends it.
	Anything that is not a certificate gives ""."""
	try:
		der = ssl.PEM_cert_to_DER_cert(unquote(pem_escaped))
		return hashlib.sha256(der).hexdigest() if der else ""
	except Exception:
		return ""


def _kunci_batas(s: str) -> str:
	return frappe.cache.make_key(f"bpt_replikasi_batas:{s}")


def _daftar(nilai) -> list[str] | None:
	"""A config list of non-empty strings, else None (a broken config refuses)."""
	if isinstance(nilai, list) and nilai and all(isinstance(x, str) and x for x in nilai):
		return nilai
	return None


def _jaga() -> frappe._dict:
	"""Layer 5, first in every endpoint. Returns the caller (`user`, `sidik`, `ip`, `id`) or refuses."""
	user = frappe.session.user
	ip = (frappe.get_request_header("X-BPT-IP") or "")[:64]
	info = {"user": user, "ip": ip}
	if replikasi.mode() != "sumber":
		replikasi.tolak("mode", **info)

	gerbang = replikasi.konfig("bpt_replikasi_gerbang")
	kiriman = frappe.get_request_header("X-BPT-Gerbang") or ""
	if not isinstance(gerbang, str) or len(gerbang) < 32:
		replikasi.tolak("gerbang-config", **info)
	if not hmac.compare_digest(gerbang.encode(), kiriman.encode("utf-8", "replace")):
		replikasi.tolak("gerbang", **info)

	klien = replikasi.konfig("bpt_replikasi_klien")
	data = klien.get(user) if isinstance(klien, dict) else None
	if not replikasi.pengguna_replikasi(user) or not isinstance(data, dict):
		replikasi.tolak("klien", **info)
	daftar_sidik, daftar_ip = _daftar(data.get("sidik")), _daftar(data.get("ip"))
	if not daftar_sidik or not daftar_ip:
		replikasi.tolak("klien-config", **info)

	s = sidik(frappe.get_request_header("X-BPT-Sertifikat"))
	info["sidik"] = s
	if not s or s not in {x.lower() for x in daftar_sidik}:
		replikasi.tolak("sertifikat", **info)

	try:
		alamat = ipaddress.ip_address(ip)
		jaringan = [ipaddress.ip_network(x, strict=False) for x in daftar_ip]
	except ValueError:
		replikasi.tolak("ip-rusak", **info)
	if not any(alamat in j for j in jaringan):
		replikasi.tolak("ip", **info)

	# our own limit per certificate (frappe/rate_limiter.py's pattern): the IP-keyed one can be forged
	batas = replikasi.konfig("bpt_replikasi_batas_panggil", BATAS_PANGGIL)
	kunci = _kunci_batas(s)
	if frappe.cache.get(kunci) is None:
		frappe.cache.setex(kunci, JENDELA, 0)
	if frappe.cache.incrby(kunci, 1) > int(batas):
		id = secrets.token_hex(8)
		replikasi.audit(hasil="tolak:batas", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)

	id = secrets.token_hex(8)
	replikasi.audit(hasil="ok", id=id, path=frappe.request.path, **info)
	return frappe._dict(user=user, sidik=s, ip=ip, id=id)


@frappe.whitelist(methods=["GET"])
def tarik(versi: int, kursor: int, batas: int = 500) -> dict:
	"""One page of the change log after `kursor` (Task 12 fills the page; for now only the guard runs)."""
	jaga = _jaga()
	return {"versi": VERSI, "id": jaga.id}


def buat_klien(email: str, keluar: str) -> str:
	"""Create or rotate the replication client (mode sumber only): a Website User whose only role is `PERAN`, no
	password, a fresh API key and secret (the old key stops working) written as `key:secret` to `keluar`, 0600 from
	the start. `bench --site <site> execute bpt.replikasi.sumber.buat_klien --kwargs "{'email': ..., 'keluar': ...}"`"""
	if replikasi.mode() != "sumber":
		frappe.throw("buat_klien hanya untuk bpt_mode sumber.", frappe.ValidationError)
	if not frappe.db.exists("Role", replikasi.PERAN):
		frappe.get_doc(doctype="Role", role_name=replikasi.PERAN, desk_access=0).insert(
			ignore_permissions=True
		)
	if frappe.db.exists("User", email):
		user = frappe.get_doc("User", email)
	else:
		user = frappe.new_doc("User")
		user.update({"email": email, "first_name": "Replikasi BPT", "send_welcome_email": 0})
	user.user_type = "Website User"
	user.enabled = 1
	user.set("roles", [{"role": replikasi.PERAN}])
	user.api_key = secrets.token_hex(16)
	user.api_secret = secrets.token_hex(32)
	user.flags.no_welcome_mail = True
	user.save(ignore_permissions=True)
	key, secret = user.api_key, user.get_password("api_secret")
	frappe.db.commit()

	# created 0600 from the start (deploy/droplet/akun_demo.py): the secret never sits in a world-readable file
	with os.fdopen(os.open(keluar, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
		os.fchmod(f.fileno(), 0o600)
		f.write(f"{key}:{secret}\n")
	return (
		f"Kunci {email} ditulis ke {keluar}. Daftarkan di site config bpt_replikasi_klien: "
		f'{{"{email}": {{"sidik": ["<sha256 sertifikat>"], "ip": ["<IP/CIDR Pertamina>"]}}}}'
	)


AKUN_UJI = "cek-sumber@contoh.invalid"


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.sumber._check`.

	Real HTTP through Frappe's WSGI app, like `auth._check`, so it COMMITS: it runs only on a standalone site (real
	config) with an empty Log Replikasi table, and deletes its throwaway user, key file and rate-limit key in
	`finally`."""
	import os
	import re
	import secrets
	import tempfile
	from datetime import UTC, datetime, timedelta
	from urllib.parse import quote

	import frappe.app
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import ec
	from cryptography.x509.oid import NameOID
	from werkzeug.test import Client, EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt.replikasi import auth

	# the real config, not a konfig_uji override: a committing check must never touch a real log
	tunggal = (frappe.conf.get("bpt_mode") or "tunggal") == "tunggal"
	assert tunggal and not frappe.db.count("Log Replikasi"), (
		"Log Replikasi has rows or the site is not tunggal: look before running the check"
	)

	def sertifikat(cn):
		kunci = ec.generate_private_key(ec.SECP256R1())
		nama = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
		now = datetime.now(UTC)
		cert = (
			x509.CertificateBuilder()
			.subject_name(nama)
			.issuer_name(nama)
			.public_key(kunci.public_key())
			.serial_number(x509.random_serial_number())
			.not_valid_before(now - timedelta(minutes=1))
			.not_valid_after(now + timedelta(days=1))
			.sign(kunci, hashes.SHA256())
		)
		return cert, cert.public_bytes(serialization.Encoding.PEM).decode()

	cert_a, pem_a = sertifikat("cek-a")
	_cert_b, pem_b = sertifikat("cek-b")

	# 1. the fingerprint, against an independent implementation
	sidik_a = cert_a.fingerprint(hashes.SHA256()).hex()
	assert sidik(quote(pem_a)) == sidik_a, "sidik() does not match the certificate's SHA-256"
	assert sidik("rusak") == "" and sidik(None) == ""

	# 6. Administrator has every role but is not the replication user; its token path is untouched
	assert replikasi.pengguna_replikasi("Administrator") is False
	lama_req, lama_fd = getattr(frappe.local, "request", None), frappe.local.form_dict
	frappe.set_user("Administrator")
	frappe.local.request = Request(
		EnvironBuilder(path="/api/method/frappe.auth.get_logged_user").get_environ()
	)
	frappe.local.form_dict = frappe._dict()
	try:
		auth.saring_token()  # must not throw
	finally:
		frappe.local.request, frappe.local.form_dict = lama_req, lama_fd

	app = frappe.app.application
	site = frappe.local.site
	gerbang = secrets.token_hex(32)
	fd, keluar = tempfile.mkstemp(prefix="bpt-cek-sumber-")
	os.close(fd)
	os.unlink(keluar)  # buat_klien creates it 0600 itself
	kunci_rl = _kunci_batas(sidik_a)
	tarik_url = "/api/method/bpt.replikasi.sumber.tarik?versi=1&kursor=0"

	def call(path, client=None, method="GET", headers=None, **form):
		kw = {"method": method, "headers": headers or {}, "base_url": f"http://{site}/"}
		if form:
			kw["data"] = form
		resp = (client or Client(app)).open(path, **kw)
		body = resp.get_data(as_text=True)
		try:
			data = frappe.parse_json(body)
		except Exception:
			data = {}
		frappe.set_user("Administrator")  # the WSGI call re-inits frappe.local
		return resp.status_code, data, body

	def lengkap(token, **ganti):
		h = {
			"Authorization": f"token {token}",
			"X-BPT-Gerbang": gerbang,
			"X-BPT-Sertifikat": quote(pem_a),
			"X-BPT-IP": "203.0.113.7",
		}
		h.update(ganti)
		return {k: v for k, v in h.items() if v is not None}

	def id_dari(body):
		m = re.search(r"ID ([0-9a-f]{16})", body)
		return m and m.group(1)

	klien = {AKUN_UJI: {"sidik": [sidik_a], "ip": ["203.0.113.0/24"]}}
	peran_ada = frappe.db.exists("Role", replikasi.PERAN)  # leave a real one alone
	try:
		with replikasi.konfig_uji(
			bpt_mode="sumber", bpt_replikasi_gerbang=gerbang, bpt_replikasi_klien=klien
		):
			frappe.cache.delete(kunci_rl)
			buat_klien(AKUN_UJI, keluar)
			token = open(keluar).read().strip()

			# 2. every header right: 200
			code, data, _ = call(tarik_url, headers=lengkap(token))
			assert code == 200 and data.get("message", {}).get("versi") == 1, f"full headers: {code} {data}"
			id_ok = data["message"]["id"]

			# 3. each missing or wrong piece: 403, and the same body once the id is gone
			kasus = {
				"tanpa gerbang": lengkap(token, **{"X-BPT-Gerbang": None}),
				"gerbang salah": lengkap(token, **{"X-BPT-Gerbang": secrets.token_hex(32)}),
				"sertifikat B": lengkap(token, **{"X-BPT-Sertifikat": quote(pem_b)}),
				"tanpa sertifikat": lengkap(token, **{"X-BPT-Sertifikat": None}),
				"IP lain": lengkap(token, **{"X-BPT-IP": "198.51.100.1"}),
				"X-Forwarded-For": lengkap(
					token, **{"X-BPT-IP": "198.51.100.1", "X-Forwarded-For": "203.0.113.9"}
				),
			}
			badan = {}
			for nama, h in kasus.items():
				code, data, body = call(tarik_url, headers=h)
				assert code == 403, f"{nama}: {code} {body[:200]}"
				badan[nama] = body
			with replikasi.konfig_uji(bpt_mode=None):
				code, data, body = call(tarik_url, headers=lengkap(token))
				assert code == 403, f"bpt_mode unset: {code} {body[:200]}"
				badan["mode"] = body
			id_tolak = id_dari(badan["gerbang salah"])
			assert id_tolak, f"no request id in the refusal: {badan['gerbang salah'][:200]}"
			# our request id, and Frappe's own per-exception id (`__frappe_exc_id`, 8 hex)
			bersih = {n: re.sub(r"[0-9a-f]{16}|[0-9a-f]{8}", "", b) for n, b in badan.items()}
			assert len(set(bersih.values())) == 1, f"refusals differ: {bersih}"

			# 4. the token reaches only the replication methods
			# (a Website User gets 403 on these from Frappe's permissions anyway, so the body must be our gate's, and
			# get_logged_user, which any logged-in user may call, proves the gate on its own)
			for path in (
				"/api/method/frappe.client.get_list?doctype=Retest%20Tabung",
				"/api/resource/Retest Tabung",
				"/api/method/frappe.auth.get_logged_user",
			):
				code, _, body = call(path, headers=lengkap(token))
				assert code == 403 and id_dari(body), f"replication token on {path}: {code} {body[:200]}"
			code, data, body = call(
				"/api/v2/method/bpt.replikasi.sumber.tarik?versi=1&kursor=0", headers=lengkap(token)
			)
			assert code == 200, f"v2 tarik: {code} {body[:200]}"

			# 5. a cookie session of the replication user is refused
			from frappe.utils.password import update_password

			pw = secrets.token_urlsafe(24) + "aA1!"
			update_password(AKUN_UJI, pw)
			frappe.db.commit()
			c = Client(app)
			code, _, body = call("/api/method/login", client=c, method="POST", usr=AKUN_UJI, pwd=pw)
			# Frappe logs in inside init_request, before validate_auth, so the gate refuses the login request itself:
			# the user authenticated (its name is in the body) yet got a 403, and the session cookie it was issued is
			# refused too
			assert code == 403 and "Replikasi BPT" in body and id_dari(body), (
				f"login of the replication user: {code} {body[:200]}"
			)
			sid = c.get_cookie("sid", domain=site)
			assert sid and sid.value not in ("", "Guest"), (
				"login issued no session cookie, so 5 proves nothing"
			)
			code, _, body = call("/api/method/frappe.auth.get_logged_user", client=c)
			assert code == 403, f"cookie session of the replication user: {code} {body[:200]}"
			id_sesi = id_dari(body)
			# 7. rate limit per fingerprint
			frappe.cache.delete(kunci_rl)
			with replikasi.konfig_uji(bpt_replikasi_batas_panggil=6):
				for i in range(6):
					code, _, body = call(tarik_url, headers=lengkap(token))
					assert code == 200, f"call {i + 1} of 6: {code} {body[:200]}"
				code, _, body = call(tarik_url, headers=lengkap(token))
				assert code == 429, f"call 7 of 6: {code} {body[:200]}"
			frappe.cache.delete(kunci_rl)

			# 8. running buat_klien again rotates the key
			buat_klien(AKUN_UJI, keluar)
			baru = open(keluar).read().strip()
			assert baru != token
			code, _, body = call(tarik_url, headers=lengkap(token))
			assert code in (401, 403), f"the old key still works: {code} {body[:200]}"
			code, _, body = call(tarik_url, headers=lengkap(baru))
			assert code == 200, f"the new key: {code} {body[:200]}"
			peran = frappe.get_all(
				"Has Role", filters={"parent": AKUN_UJI, "parenttype": "User"}, pluck="role"
			)
			assert peran == [replikasi.PERAN], f"roles of the replication user: {peran}"
			assert frappe.db.get_value("User", AKUN_UJI, "user_type") == "Website User"
			assert os.stat(keluar).st_mode & 0o777 == 0o600, oct(os.stat(keluar).st_mode)

		# 9. the audit log: a success and a refusal, each with "hasil"; never the gate or a PEM
		isi = open(frappe.get_site_path("logs", "bpt.replikasi.log")).read()
		for i in (id_ok, id_tolak):
			baris = [b for b in isi.splitlines() if i in b]
			assert baris and all('"hasil"' in b for b in baris), f"audit line for {i}: {baris}"
		assert any(id_sesi in b and AKUN_UJI in b and "bukan-token" in b for b in isi.splitlines()), (
			"the cookie-session refusal was not the replication user's gate"
		)
		assert gerbang not in isi and "BEGIN CERTIFICATE" not in isi, "the audit log holds a secret or a PEM"
	finally:
		frappe.set_user("Administrator")
		if frappe.db.exists("User", AKUN_UJI):
			frappe.delete_doc("User", AKUN_UJI, force=True, ignore_permissions=True)
		if not peran_ada and frappe.db.exists("Role", replikasi.PERAN):
			frappe.delete_doc("Role", replikasi.PERAN, force=True, ignore_permissions=True)
		if os.path.exists(keluar):
			os.unlink(keluar)
		frappe.cache.delete(kunci_rl)
		frappe.db.commit()
	return "ok"
