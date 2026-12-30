"""Layer 0 of the device host `perangkat.<domain>` (integrasi-lokasi plan Phase 1, Task 1.2), the twin of the replication
gate's `sumber.saring_gerbang` (`.claude/rules/replikasi.md`, Endpoint guard), keyed on `X-BPT-Gerbang-Perangkat`.

Why it exists: nginx's device block pins the path (`location =` for exactly `METODE`) and the query, but it cannot see
a body, and Frappe dispatches on a `cmd` field (query or body) and resumes a `sid` field before it looks at the path.
So an allowed device path could run any allow_guest method as Guest, or any whitelisted method as a Desk user, and
`bpt.perangkat.aktivasi` is itself allow_guest and open without a client certificate. This hook (before_request, right
after `sumber.saring_gerbang`) judges a request that carries `X-BPT-Gerbang-Perangkat`, uses one of `JALUR`, or runs a
`METODE` method by any spelling (`cmd`, /api/v2, a trailing slash); it then needs mode tunggal or sumber, the gate
secret (`bpt_perangkat_gerbang`, constant time), exactly a device path, no `cmd`, no `sid` and no session, the path's own
method (`blokir.panggilan()`), and a PEM-shaped client certificate (`X-BPT-Sertifikat`, nginx's escaped PEM; only its
base64 between the PEM markers is decoded here, nginx verified the chain) except
on `TANPA_SERTIFIKAT`. Every refusal is `replikasi.tolak_terbatas` ("Ditolak. ID ...", the reason `0m:<alasan>` only in
`logs/bpt.replikasi.log*`, throttled per user and reason); never the secret, a body or a certificate in the log."""

import hmac
import secrets
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import frappe

from bpt import replikasi

# the device host's methods (integrasi-lokasi plan Task 1.2); nginx's `location =` list must match (render.py periksa)
METODE = (
	"bpt.spbe.kirim",
	"bpt.spbe.tarik_dokumen",
	"bpt.spbe.cek_dokumen",
	"bpt.spbe.tarik_master",
	"bpt.spbe.cari",
	"bpt.spbe.daftar_tag",
	"bpt.spbe.gi",
	"bpt.spbe.unggah_foto",
	"bpt.kejadian.terima",
	"bpt.wajah_gagal.terima",
	"bpt.retest.kirim",
	"bpt.kamera.unggah",
	"bpt.perangkat.lapor",
	"bpt.perangkat.perpanjang",
	"bpt.perangkat.unduh",
	"bpt.perangkat.aktivasi",
)
# a PC that is not activated yet has no certificate: only this one passes without one
TANPA_SERTIFIKAT = ("bpt.perangkat.aktivasi",)
MODE = ("tunggal", "sumber")
JALUR = {f"/api/method/{m}": m for m in METODE}


def sidik() -> str:
	"""SHA-256 (hex) of this request's client certificate (`X-BPT-Sertifikat`), "" when absent or not PEM-shaped.
	Trustworthy only on a request layer 0 judged and passed: the gate secret proves nginx wrote the header. Phase 2
	calls it inside the device methods only."""
	from bpt.replikasi import sumber

	return sumber.sidik(frappe.get_request_header("X-BPT-Sertifikat"))


def _dinilai(req, kiriman: str) -> bool:
	"""Whether layer 0 judges this request (`sumber._dinilai_gerbang` with this host's tables): it came through the
	device host (`X-BPT-Gerbang-Perangkat` set: the main vhost empties it), its path is a device path, or it runs a device
	method by another spelling (`cmd`, /api/v2, a trailing slash). If the call cannot be resolved, `blokir.tolak`
	fails on it next."""
	if kiriman or req.path in JALUR:
		return True
	if not (req.path.startswith("/api/") or frappe.form_dict.get("cmd")):
		return False  # a page or an asset: no method runs
	from bpt import blokir

	try:
		kind, nama, _args = blokir.panggilan()
	except Exception:
		return False
	return kind == "method" and nama in METODE


def saring() -> None:
	"""Layer 0 of the device host (before_request, right after `sumber.saring_gerbang`; the module docstring has why).
	Same order and session handling as `sumber.saring_gerbang`, with the certificate last. Frappe has resumed the
	session by now but not read a token, so a device call is Guest here. A broken gate config refuses."""
	req = getattr(frappe.local, "request", None)
	if not req:
		return
	kiriman = frappe.get_request_header("X-BPT-Gerbang-Perangkat") or ""
	if not _dinilai(req, kiriman):
		return
	from bpt import blokir

	sesi = getattr(frappe.local, "session", None) or frappe._dict()
	user = sesi.get("user") or "Guest"
	info = {"user": user, "path": replikasi.jalur()}
	if replikasi.mode() not in MODE:
		replikasi.tolak_terbatas("0m:mode", **info)
	gerbang = replikasi.konfig("bpt_perangkat_gerbang")
	if not isinstance(gerbang, str) or len(gerbang) < 32:
		replikasi.tolak_terbatas("0m:gerbang-config", **info)
	if not hmac.compare_digest(gerbang.encode(), kiriman.encode("utf-8", "replace")):
		replikasi.tolak_terbatas("0m:gerbang", **info)
	info["ip"] = (frappe.get_request_header("X-BPT-IP") or "")[:64]  # set by nginx: the secret matched
	nama = JALUR.get(req.path)
	if not nama:
		replikasi.tolak_terbatas("0m:jalur", **info)
	# Frappe dispatches on `cmd` before the path: refused in any form (query, form body, JSON body: form_dict holds all)
	if "cmd" in frappe.form_dict or "cmd" in req.args or "cmd" in req.form:
		replikasi.tolak_terbatas("0m:cmd", **info)
	# a `sid` field is popped from form_dict before this hook: judged on the raw query and form, and by the session
	kue = req.cookies.get("sid") or "Guest"
	if "sid" in req.args or "sid" in req.form or kue != "Guest":
		replikasi.tolak_terbatas("0m:sid", **info)
	if user != "Guest" or (sesi.get("sid") or "Guest") != "Guest":
		replikasi.tolak_terbatas("0m:sesi", **info)
	try:
		kind, dipanggil, _args = blokir.panggilan()
	except Exception:
		kind = dipanggil = None  # an unresolvable call is refused like a wrong one, never a raw 500
	if kind != "method" or dipanggil != nama:
		replikasi.tolak_terbatas("0m:metode", **info)
	if nama not in TANPA_SERTIFIKAT and not sidik():
		replikasi.tolak_terbatas("0m:sertifikat", **info)


def _sertifikat_uji() -> str:
	"""For checks: the URL-escaped PEM (as nginx's `$ssl_client_escaped_cert`) of a fresh self-signed EC P-256
	certificate valid for one day."""
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import ec
	from cryptography.x509.oid import NameOID

	kunci = ec.generate_private_key(ec.SECP256R1())
	nama = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "cek-perangkat")])
	kini = datetime.now(UTC)
	sert = (
		x509.CertificateBuilder()
		.subject_name(nama)
		.issuer_name(nama)
		.public_key(kunci.public_key())
		.serial_number(x509.random_serial_number())
		.not_valid_before(kini - timedelta(minutes=5))
		.not_valid_after(kini + timedelta(days=1))
		.sign(kunci, hashes.SHA256())
	)
	return quote(sert.public_bytes(serialization.Encoding.PEM).decode(), safe="")


@contextmanager
def _tanpa_saring():
	"""For checks: layer 0 off inside, so the layers behind it can be tested alone. Frappe resolves a hook by name on
	every request (`frappe.call`), so swapping the module attribute reaches in-process WSGI calls."""
	global saring
	asli = saring

	def mati() -> None:
		return

	saring = mati
	try:
		yield
	finally:
		saring = asli


AKUN_DESK = "cek-gerbang-pc-desk@contoh.invalid"  # a Desk user whose session id rides a device call


def _check():
	"""Self-check of layer 0: `bench --site cloud.localhost execute bpt.perangkat_gerbang._check` (a tunggal site
	works too; mode salinan is refused). Only on a dev test site, `*.localhost` but not bpt.localhost, or a site whose
	real config holds `bpt_cek_gerbang: 1` (`sumber.cek_gerbang_boleh`). Real HTTP through Frappe's WSGI app in a faked
	mode sumber with a test gate secret, so it COMMITS a throwaway Desk user with a real session, deleted in `finally`.
	Replays Review Focus 1 and 2 of the Phase 1 plan: a device method by another door, and a Guest `cmd` or a Desk `sid`
	riding `aktivasi` (query, form, JSON, multipart, cookie), are refused before any method runs."""
	import glob
	import re
	from urllib.parse import unquote, urlencode

	from frappe.app import application as app
	from frappe.sessions import Session
	from werkzeug.test import Client, EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import blokir
	from bpt.replikasi import sumber
	from bpt.utils import relax_snapshot_isolation

	site = frappe.local.site
	sumber.cek_gerbang_boleh(site, frappe.conf)  # its refused fixtures are tested in sumber._check_gerbang
	nyata = frappe.conf.get("bpt_mode") or "tunggal"
	assert nyata in MODE, f"run on a tunggal or sumber site, not {nyata!r}"
	kait = frappe.get_hooks("before_request")
	rep = "bpt.replikasi.sumber.saring_gerbang"
	assert rep in kait and kait[kait.index(rep) + 1 :][:1] == ["bpt.perangkat_gerbang.saring"], (
		"the cached hooks lack the device layer 0 right after sumber.saring_gerbang: restart bench start, then clear-cache"
	)

	from bpt import perangkat

	gerbang = secrets.token_hex(24)
	sert = _sertifikat_uji()

	# the method table: real, POST only, only aktivasi open to Guest (its own check is perangkat._check_aktivasi).
	# Leak-hunter L2 of Phase 2: the device methods identify a PC only by the session user's row plus its sidik, so
	# Administrator (a session or a token) presenting a PC certificate with the right gate secret is refused
	for m in METODE:
		fn = frappe.get_attr(m)
		assert fn in frappe.whitelisted, f"{m} is not whitelisted"
		cara = frappe.allowed_http_methods_for_whitelisted_func.get(fn)
		assert cara == ["POST"], f"{m} allows {cara}, want POST only"
		assert (fn in frappe.guest_methods) == (m in TANPA_SERTIFIKAT), f"{m}: allow_guest must be aktivasi's only"
		if m == "bpt.perangkat.aktivasi":
			continue
		replikasi.reset_tolak()
		with (
			replikasi.konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=gerbang),
			perangkat._gerbang_uji(gerbang),
			perangkat._sidik_uji(sumber.sidik(sert)),
		):
			e = perangkat._harus(fn, frappe.PermissionError, "Ditolak. ID")
		# spbe.kirim asks for a Gate SPBE account before the device check (Phase 4 Task 2), the retest and photo doors
		# for a PC BPT account (jalur retest C2, C3)
		harap = {
			"bpt.spbe.kirim": "tolak:spbe:bukan-spbe",
			"bpt.spbe.tarik_dokumen": "tolak:spbe:bukan-spbe",
			"bpt.spbe.cek_dokumen": "tolak:spbe:bukan-spbe",
			"bpt.spbe.tarik_master": "tolak:spbe:bukan-spbe",
			"bpt.spbe.cari": "tolak:spbe:bukan-spbe",
			"bpt.spbe.daftar_tag": "tolak:spbe:bukan-spbe",
			"bpt.spbe.gi": "tolak:spbe:bukan-spbe",
			"bpt.spbe.unggah_foto": "tolak:spbe:bukan-spbe",
			"bpt.kejadian.terima": "tolak:spbe:bukan-spbe",
			"bpt.wajah_gagal.terima": "tolak:spbe:bukan-spbe",
			"bpt.retest.kirim": "tolak:retest:bukan-pc",
			"bpt.kamera.unggah": "tolak:kamera:bukan-pc",
		}.get(m, "tolak:perangkat:tidak-ada")
		assert perangkat._sebab(e) == harap, f"{m} as Administrator: {perangkat._sebab(e)}"

	rahasia_badan = "badan-" + secrets.token_hex(8)  # a body value that must never reach the audit log
	pfx = "/api/method/"
	aktivasi = pfx + "bpt.perangkat.aktivasi"
	g = {"X-BPT-Gerbang-Perangkat": gerbang, "X-BPT-IP": "203.0.113.7"}
	gs = {**g, "X-BPT-Sertifikat": sert}
	ajax = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}

	def call(path, method="POST", headers=None, client=None, form=None, json_body=None, tahan=False):
		if not tahan:
			replikasi.reset_tolak()  # one audit line per call, so every refusal's reason can be read by its id
		kw = {"method": method, "headers": headers or {}, "base_url": f"http://{site}/"}
		if form is not None:
			kw["data"] = form
		if json_body is not None:
			kw["json"] = json_body
		resp = (client or Client(app)).open(path, **kw)
		body = resp.get_data(as_text=True)
		frappe.set_user("Administrator")  # the WSGI call re-inits frappe.local
		try:
			data = frappe.parse_json(body)
		except Exception:
			data = {}
		return resp.status_code, data if isinstance(data, dict) else {}, body

	def log_isi():
		return "".join(open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")))

	def baris_0m():
		return {b for b in log_isi().splitlines() if '"hasil":"tolak:0m:' in b}

	def sebab(body):
		"""The audit reason (`hasil`) of the refusal whose id the body carries."""
		m = re.search(r"Ditolak\. ID ([0-9a-f]{16})", body)
		assert m, f"no generic refusal in the answer: {body[:200]}"
		for b in log_isi().splitlines():
			if m.group(1) in b:
				return frappe.parse_json(b[b.index("{") :]).get("hasil")
		raise AssertionError(f"no audit line for refusal {m.group(1)}")

	def ditolak(alasan, code, body, apa):
		assert code == 403, f"{apa}: want 403, got {code}: {body[:200]}"
		got = sebab(body)
		assert got == f"tolak:0m:{alasan}", f"{apa}: refused by {got!r}, want tolak:0m:{alasan}"

	def belum(code, body, apa):
		"""aktivasi reached past layer 0: 503 (no `bpt_ca_perangkat` here, or not mode sumber) or 417 (the fields)."""
		from bpt import perangkat

		assert (code, perangkat.TEKS_BELUM in body) == (503, True) or (code, perangkat.TEKS_PARAM in body) == (
			417,
			True,
		), f"{apa}: want 503 {perangkat.TEKS_BELUM} or 417 {perangkat.TEKS_PARAM}, got {code}: {body[:200]}"

	def bersihkan_akun():
		"""The throwaway user and the Contact Frappe makes for it."""
		frappe.db.rollback()
		relax_snapshot_isolation()
		if frappe.db.exists("User", AKUN_DESK):
			frappe.delete_doc("User", AKUN_DESK, force=True, ignore_permissions=True)
		for c in frappe.get_all("Contact", filters={"email_id": AKUN_DESK}, pluck="name"):
			frappe.delete_doc("Contact", c, force=True, ignore_permissions=True)
		frappe.db.commit()

	relax_snapshot_isolation()  # bench execute skips before_request; match what a request sees
	bersihkan_akun()
	frappe.get_doc(doctype="User", email=AKUN_DESK, first_name="Cek Gerbang PC", send_welcome_email=0).insert(
		ignore_permissions=True
	)
	frappe.db.commit()
	sid = None
	lama_req = getattr(frappe.local, "request", None)
	frappe.local.request = Request(EnvironBuilder(path="/").get_environ())
	frappe.local.request_ip = "127.0.0.1"
	try:
		sesi = Session(user=AKUN_DESK, resume=False, full_name="Cek Gerbang PC", user_type="System User")
		# OTP-verified, as cek_login marks a real sign-in: a role-less user needs the OTP on the cloud (perlu_otp),
		# and tolak_sesi would end an unmarked session before the gate is even reached
		from bpt.replikasi.akun import TANDA_OTP

		sesi.data.data[TANDA_OTP] = 1
		sesi.update(force=True)
		sid = sesi.sid
	finally:
		frappe.local.request = lama_req
		frappe.set_user("Administrator")
	frappe.db.commit()
	try:
		with replikasi.konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=gerbang):
			# controls: a request layer 0 does not judge is untouched, and the session is real
			code, data, body = call(pfx + "ping", "GET")
			assert code == 200 and data.get("message") == "pong", f"control: ping: {code} {body[:200]}"
			code, data, body = call(pfx + "frappe.auth.get_logged_user?" + urlencode({"sid": sid}), "GET")
			assert code == 200 and data.get("message") == AKUN_DESK, (
				f"control: the Desk sid outside the gate: {code} {body[:200]}"
			)

			# pass: aktivasi with or without a certificate reaches the method; the others reach Frappe's Guest refusal
			code, _, body = call(aktivasi, headers=g)
			belum(code, body, "POST aktivasi without a certificate")
			code, _, body = call(aktivasi, headers=gs)
			belum(code, body, "POST aktivasi with a certificate")
			# the 503 (no CA here; mode tunggal) is a plain response: Frappe snapshots the frames' locals (the code,
			# the CSR) into Error Log for any exception answered >= 500 (Phase 2 Task 2.2a review, Important 1)
			galat_awal = frappe.db.count("Error Log")
			penanda = "PENANDA" + secrets.token_hex(8)
			badan = {"kode": penanda, "jenis": "BPT", "csr": penanda, "versi_agen": "1.0.0"}
			for apa, mode_uji in (("no CA", "sumber"), ("mode tunggal", "tunggal")):
				# pinned: a cloud whose real config holds a CA must still meet the no-CA case
				with replikasi.konfig_uji(bpt_mode=mode_uji, bpt_ca_perangkat=None):
					code, _, body = call(aktivasi, headers=g, json_body=badan)
				assert code == 503 and "Aktivasi belum tersedia." in body, f"aktivasi, {apa}: {code} {body[:200]}"
			frappe.db.rollback()  # a fresh snapshot: the WSGI calls committed on their own
			assert frappe.db.count("Error Log") == galat_awal, "a 503 of aktivasi wrote an Error Log row"
			assert not frappe.db.sql(
				"select name from `tabError Log` where error like %s limit 1", f"%{penanda}%"
			), "an Error Log row holds aktivasi's body"
			# log_error_snapshot inserts deferred: its rows wait in a Redis list until the scheduler flushes them
			antre = b"".join(frappe.cache.lrange("insert_queue_for_Error Log", 0, -1) or [])
			assert penanda.encode() not in antre, "the deferred Error Log queue holds aktivasi's body"
			for m in METODE:
				if m in TANPA_SERTIFIKAT:
					continue
				lama = baris_0m()
				code, _, body = call(pfx + m, headers=gs)
				assert code == 403 and "Ditolak. ID" not in body, f"POST {m} with a certificate: {code} {body[:200]}"
				assert not baris_0m() - lama, f"POST {m} with a certificate wrote a layer 0 refusal"
				# cert: no certificate, a forged one, an empty one
				for apa, h in (
					("no certificate", g),
					("a forged certificate", {**g, "X-BPT-Sertifikat": "palsu"}),
					("an empty certificate", {**g, "X-BPT-Sertifikat": ""}),
				):
					code, _, body = call(pfx + m, headers=h)
					ditolak("sertifikat", code, body, f"POST {m} with {apa}")

			# cmd on the aktivasi path (form, JSON, multipart, query), any allow_guest method
			for apa, kw in (
				("form cmd=ping", {"form": {"cmd": "ping", "usr": rahasia_badan}}),
				("form cmd=login", {"form": {"cmd": "login", "usr": rahasia_badan, "pwd": rahasia_badan}}),
				("JSON cmd=ping", {"json_body": {"cmd": "ping", "usr": rahasia_badan}}),
				('JSON {"cmd": ""}', {"json_body": {"cmd": ""}}),
			):
				code, _, body = call(aktivasi, headers=g, **kw)
				ditolak("cmd", code, body, f"POST aktivasi {apa}")
			batas_mp = "bpt" + secrets.token_hex(8)
			for apa, nama_mp in (("multipart cmd", 'name="cmd"'), ("multipart name*", "name*=utf-8''%63md")):
				badan = (
					f'--{batas_mp}\r\nContent-Disposition: form-data; name="kode"\r\n\r\n1\r\n'
					f"--{batas_mp}\r\nContent-Disposition: form-data; {nama_mp}\r\n\r\nping\r\n"
					f'--{batas_mp}\r\nContent-Disposition: form-data; name="berkas"; filename="a.txt"\r\n'
					f"Content-Type: text/plain\r\n\r\n{rahasia_badan}\r\n--{batas_mp}--\r\n"
				).encode()
				mp = {**g, "Content-Type": f"multipart/form-data; boundary={batas_mp}"}
				code, _, body = call(aktivasi, headers=mp, form=badan)
				ditolak("cmd", code, body, f"POST aktivasi {apa}")
			for apa, q in (
				("?cmd=ping", "?cmd=ping"),
				("?%63md=ping", "?%63md=ping"),
				("cmd naming aktivasi itself", "?" + urlencode({"cmd": "bpt.perangkat.aktivasi"})),
			):
				code, _, body = call(aktivasi + q, headers=g)
				ditolak("cmd", code, body, f"POST aktivasi{apa}")
			code, _, body = call(pfx + "bpt.spbe.kirim", headers=gs, form={"cmd": "ping"})
			ditolak("cmd", code, body, "POST spbe.kirim form cmd=ping")
			code, _, body = call(pfx + "bpt.retest.kirim", headers=gs, json_body={"cmd": "ping", "versi": 1})
			ditolak("cmd", code, body, "POST retest.kirim JSON cmd=ping")
			# the photo door is multipart: a `cmd` part rides beside the file
			batas_f = "bpt" + secrets.token_hex(8)
			badan_f = (
				f'--{batas_f}\r\nContent-Disposition: form-data; name="cmd"\r\n\r\nping\r\n'
				f'--{batas_f}\r\nContent-Disposition: form-data; name="berkas"; filename="a.webp"\r\n'
				f"Content-Type: image/webp\r\n\r\n{rahasia_badan}\r\n--{batas_f}--\r\n"
			).encode()
			code, _, body = call(
				pfx + "bpt.kamera.unggah",
				headers={**gs, "Content-Type": f"multipart/form-data; boundary={batas_f}"},
				form=badan_f,
			)
			ditolak("cmd", code, body, "POST kamera.unggah multipart cmd")

			# a Desk sid: query, form, cookie; a JSON sid is resumed by Frappe (the user is set)
			code, _, body = call(aktivasi + "?" + urlencode({"sid": sid}), headers=g)
			ditolak("sid", code, body, "aktivasi?sid")
			code, _, body = call(aktivasi, headers=g, form={"sid": sid, "kode": "1"})
			ditolak("sid", code, body, "POST aktivasi form sid")
			c = Client(app)
			c.set_cookie("sid", sid, domain=site)
			code, _, body = call(aktivasi, headers=g, client=c)
			ditolak("sid", code, body, "aktivasi with a session cookie")
			code, _, body = call(aktivasi, headers=g, json_body={"sid": sid, "kode": "1"})
			ditolak("sesi", code, body, "POST aktivasi JSON sid")
			q = urlencode({"cmd": "frappe.auth.get_logged_user", "sid": sid})
			code, _, body = call(aktivasi + "?" + q, headers=g)
			assert code == 403 and AKUN_DESK not in body, f"aktivasi?cmd&sid: {code} {body[:200]}"
			assert sebab(body) in ("tolak:0m:cmd", "tolak:0m:sid"), sebab(body)

			# the path: another spelling or another method through the device host
			code, _, body = call("/api/v2/method/bpt.perangkat.aktivasi", headers=g)
			ditolak("jalur", code, body, "v2 path through the device host")
			code, _, body = call(pfx + "frappe.auth.get_logged_user", headers=g)
			ditolak("jalur", code, body, "another method through the device host")
			code, _, body = call(pfx + "bpt.replikasi.sumber.tarik", "GET", headers={"X-BPT-Gerbang-Perangkat": gerbang})
			assert code == 403 and (sebab(body) or "").startswith("tolak:0:"), (
				f"tarik through the device host: the replication layer 0 must answer first: {code} {body[:200]}"
			)

			# the secret: missing, wrong, broken config
			code, _, body = call(aktivasi, headers={"X-BPT-IP": "203.0.113.7"})
			ditolak("gerbang", code, body, "aktivasi without the gate secret")
			code, _, body = call(aktivasi, headers={**g, "X-BPT-Gerbang-Perangkat": "x" * 48})
			ditolak("gerbang", code, body, "a wrong gate secret")
			for apa, nilai in (
				("unset", None),
				("short", "x" * 31),
				("not text", 12345678901234567890123456789012),
			):
				with replikasi.konfig_uji(bpt_perangkat_gerbang=nilai):
					kirim = {**g, "X-BPT-Gerbang-Perangkat": nilai if isinstance(nilai, str) else gerbang}
					code, _, body = call(aktivasi, headers=kirim)
				ditolak("gerbang-config", code, body, f"gate secret {apa}")

			# Review Focus 1: a device method by another door (the main vhost empties X-BPT-Gerbang-Perangkat)
			for path in (
				"/?" + urlencode({"cmd": "bpt.perangkat.aktivasi"}),
				"/api/v2/method/bpt.perangkat.aktivasi",
				"/api/method/bpt.perangkat.aktivasi/",
				"/api/method/bpt.perangkat.lapor/",
				"/app?" + urlencode({"cmd": "bpt.perangkat.lapor"}),
			):
				code, _, body = call(path, headers=ajax)
				ditolak("gerbang", code, body, f"device method outside the gate: {path}")
			# a private file's path with a form `cmd` and no header
			code, _, body = call("/private/files/x", headers=ajax, form={"cmd": "bpt.perangkat.lapor"})
			ditolak("gerbang", code, body, "private file path with form cmd=bpt.perangkat.lapor")

			# the mode
			for m in ("salinan", "sumbr"):
				with replikasi.konfig_uji(bpt_mode=m):
					code, _, body = call(aktivasi, headers=g)
				ditolak("mode", code, body, f"mode {m!r}")
			with replikasi.konfig_uji(bpt_mode="tunggal"):
				code, _, body = call(aktivasi, headers=g)
			belum(code, body, "mode tunggal")

			# a call the dispatcher cannot resolve is the generic refusal, never a raw 500
			asli_panggilan = blokir.panggilan

			def rusak():
				raise ValueError("cek")

			blokir.panggilan = rusak
			try:
				code, _, body = call(aktivasi, headers=g)
			finally:
				blokir.panggilan = asli_panggilan
			ditolak("metode", code, body, "panggilan() raising")

			# a loop of one refusal writes one line a minute; no line holds the secret, a body, the sid or the cert
			replikasi.reset_tolak()
			lama = {b for b in baris_0m() if '"hasil":"tolak:0m:cmd"' in b}
			for _ in range(5):
				code, _, _body = call(aktivasi, headers=g, form={"cmd": "ping"}, tahan=True)
				assert code == 403, f"looped cmd=ping: {code}"
			baru = {b for b in baris_0m() if '"hasil":"tolak:0m:cmd"' in b} - lama
			assert len(baru) == 1, f"5 refused calls wrote {len(baru)} audit lines, want 1"
			isi = log_isi()
			b64 = [x for x in unquote(sert).splitlines() if len(x) == 64]
			assert b64 and not any(x in isi for x in b64), "the audit log holds the test certificate"
			assert gerbang not in isi and rahasia_badan not in isi and sid not in isi, (
				"the audit log holds the gate secret, a body value or a session id"
			)

			# _tanpa_saring switches layer 0 off for the checks of the layers behind it, and back on afterwards
			with _tanpa_saring():
				code, _, body = call(aktivasi, form={"cmd": "ping"})
			assert "Ditolak. ID" not in body or not (sebab(body) or "").startswith("tolak:0m:"), (
				f"_tanpa_saring left layer 0 on: {code} {body[:200]}"
			)
			code, _, body = call(aktivasi, form={"cmd": "ping"})
			ditolak("gerbang", code, body, "after _tanpa_saring")
	finally:
		frappe.set_user("Administrator")
		replikasi.reset_tolak()
		frappe.db.delete("Sessions", {"user": AKUN_DESK})
		if sid:
			frappe.cache.hdel("session", sid)
		bersihkan_akun()
		frappe.db.commit()
	return "ok"
