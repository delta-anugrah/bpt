"""Gate CCTV live view (spec docs/superpowers/specs/2026-12-20-gate-cctv-live-design.md, "bpt app").

The cloud relay (MediaMTX) plays an SPBE gate camera only for a request carrying a short-lived ES256 JWT that this
module signs and the relay verifies against `jwks`. A token allows `read` on exactly one camera path
`spbe/<KODE>/<kamera>`. The video shows drivers' faces (UU PDP): only System Manager and, with Setelan Akses `cctv` on,
Pertamina, Pertamina MOR (its own MOR's SPBEs), Pemantau SPBE (the SPBEs picked for it) and an SPBE's own roles (theirs;
off by default, Abel 2026-12-31). Every token issue is logged, never the token itself.
"""

import hashlib
import json
import logging
import re
import time
from datetime import timedelta

import frappe
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from frappe.installer import update_site_config
from frappe.utils import now_datetime
from jwt.algorithms import ECAlgorithm

from bpt import akses, peran, replikasi
from bpt.replikasi.akun import peran_user

KUNCI = "bpt_cctv_kunci"  # site config: the EC P-256 private key, PEM (made by `pastikan`)
BERLAKU = 600  # seconds a token lives; the page renews it before then
TOLAK = "Kamera tidak tersedia untuk Anda."  # one text for every refusal: no hint which SPBE or camera exists
PERAN_SITUS = (*peran.PERAN_SPBE, peran.PEMANTAU_SPBE)  # they see the SPBEs of their own Plant Floor permissions
BATAS = 60  # tiket calls per user per 60 s (the page renews once per ~10 min); a loop would flood the audit log
SERING = "Terlalu sering meminta akses kamera. Coba lagi sebentar lagi."
POLA_KODE = re.compile(r"[A-Z0-9-]{1,32}")  # fullmatch: an SPBE gate code in the relay path
POLA_KAMERA = re.compile(r"[a-z0-9_-]{1,32}")  # fullmatch: a camera name in the relay path


def pastikan() -> None:
	"""Make the signing key once (migrate): an EC P-256 private key, PEM, in site config. Rotation is by hand: add a
	second key and keep the old one in `jwks` until its tokens expire (not built: one key today)."""
	if frappe.conf.get(KUNCI) or replikasi.salinan_atau_asing():  # the copy never serves the live view
		return
	pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(
		serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
	).decode()
	update_site_config(KUNCI, pem)
	frappe.local.conf[KUNCI] = pem


GALAT = "bpt_cctv_kunci_galat"  # cache key: the missing-key error line, at most once a minute


def _kunci() -> ec.EllipticCurvePrivateKey | None:
	"""The signing key, or None when it is missing or unreadable: `jwks` then answers no keys and `tiket` refuses,
	never a 500. One error line (no key material) at most once a minute: `jwks` is Guest's and unthrottled, so a loop
	must not flush the log."""
	try:
		kunci = serialization.load_pem_private_key(str(replikasi.konfig(KUNCI) or "").encode(), password=None)
		if not isinstance(kunci, ec.EllipticCurvePrivateKey):
			raise TypeError("not an EC key")
		return kunci
	except Exception as e:
		k = frappe.cache.make_key(GALAT)
		n = frappe.cache.incrby(k, 1)
		if n == 1 or frappe.cache.ttl(k) == -1:  # INCRBY makes a missing key without a TTL
			frappe.cache.expire(k, 60)
		if n == 1:
			_log().error(json.dumps({"galat": f"{KUNCI} tidak terbaca", "jenis": type(e).__name__}))
		return None


def _batas(user: str, kunci: str | None = None, maks: int | None = None) -> bool:
	"""At most `maks` calls per user per minute, counted under the cache key `kunci`; by default BATAS `tiket` calls
	(refused ones count too). Frappe's `rate_limit` counts per IP, which a Pertamina office behind one NAT would share,
	and does nothing outside a request."""
	k = kunci or frappe.cache.make_key(f"bpt_cctv_tiket:{user}")
	n = frappe.cache.incrby(k, 1)
	if n == 1 or frappe.cache.ttl(k) == -1:  # INCRBY makes a missing key without a TTL
		frappe.cache.expire(k, 60)
	return n <= (maks or BATAS)


def _kid(publik) -> str:
	der = publik.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
	return hashlib.sha256(der).hexdigest()[:16]


def _berlaku() -> int:
	"""BERLAKU; on a dev `*.localhost` site only, site config `bpt_cctv_berlaku_uji` (int, 30..600 s) instead, so
	tools/cctv_desk.mjs --lokal can cross a token's expiry within a test. Anything else, or another site: BERLAKU."""
	if not str(frappe.local.site).endswith(".localhost"):
		return BERLAKU
	n = replikasi.konfig("bpt_cctv_berlaku_uji")
	return n if type(n) is int and 30 <= n <= 600 else BERLAKU


def _log() -> logging.Logger:
	log = frappe.logger("bpt.cctv", max_size=10_000_000, file_count=10)
	log.setLevel(logging.INFO)  # Frappe's default is ERROR outside the dev server
	return log


def _url() -> str:
	u = replikasi.konfig("bpt_cctv_url")
	return u.rstrip("/") if isinstance(u, str) else ""


def _terbuka() -> bool:
	"""The site serves the live view: the cloud, or a dev standalone `*.localhost` site pointed at a local relay (never
	the demo droplet, which is tunggal too). Needs a relay URL."""
	m = replikasi.mode()
	dev = m == "tunggal" and str(frappe.local.site).endswith(".localhost")
	return bool(_url()) and (m == "sumber" or dev)


def _lingkup_lihat(user: str) -> None | str | bool | list[str]:
	"""Who sees a gate camera's picture, live or a stored gate photo (Abel 2026-12-21): None every SPBE, a MOR ("MOR 3")
	that MOR's SPBEs, a list those SPBE codes, False none. Judged per role that holds the `cctv` switch: a mixed account
	never gets one role's scope through another role's switch."""
	if not user or user == "Guest":
		return False
	if user == "Administrator":
		return None
	roles = akses.tanpa_campur(peran_user(user))
	if "System Manager" in roles or akses.boleh_peran("cctv", roles & {peran.PERTAMINA}):
		return None
	if peran.PERTAMINA_MOR in roles:  # its region or nothing, whatever site role was added by hand
		mor = frappe.db.get_value("User", user, "bpt_mor")
		return mor if mor in {f"MOR {n}" for n in peran.MOR} and akses.boleh_peran("cctv", {peran.PERTAMINA_MOR}) else False
	if not akses.boleh_peran("cctv", roles & set(PERAN_SITUS)):
		return False
	return peran.kode_situs(user) or False


def _lingkup_foto(user: str) -> None | str | bool | list[str]:
	"""`_lingkup_lihat` for the stored photos: also a Pemantau SPBE, for the SPBEs picked for it (a list of codes; design
	2026-12-30), even with its `cctv` off. The live camera stays `_lingkup_lihat`'s."""
	lingkup = _lingkup_lihat(user)
	if lingkup is not False or peran.PEMANTAU_SPBE not in akses.tanpa_campur(peran_user(user)) or not akses.boleh("pantau_spbe", user):
		return lingkup
	milik = peran.lingkup_spbe(user)
	return milik if isinstance(milik, list) and milik else False


def boleh_lihat(spbe: str, user: str | None = None) -> bool:
	"""May `user` (the session's by default) see the gate CCTV photos of SPBE `spbe`? Never raises: any error is no."""
	try:
		user = user or frappe.session.user
		lingkup = _lingkup_foto(user)
		if lingkup is False or not isinstance(spbe, str) or not spbe:
			return False
		if lingkup is None:
			return True
		if isinstance(lingkup, list):
			return spbe in lingkup
		return frappe.db.get_value("SPBE", spbe, "mor") == lingkup
	except Exception:
		return False


# the DocTypes whose private Files are gate photos (a visit's `foto_masuk`/`foto_keluar`, a gate event's
# `foto_cctv`/`foto_plat`); each has its own `spbe`
FOTO_DT = ("Kunjungan SPBE", "Kejadian Gate SPBE")


def kondisi_foto(user: str | None = None, doctype: str | None = None) -> str:
	"""File permission_query_conditions (hooks.py, ANDed with Frappe's and the others): a gate photo (a File attached to
	a FOTO_DT record) lists only under the CCTV rule, for that record's SPBE. Frappe's own condition lets any reader of
	the DocType list it, and an SPBE's owner and operator read their visits and events."""
	user = user or frappe.session.user
	if user == "Administrator":
		return ""
	tanpa = f"ifnull(`tabFile`.`attached_to_doctype`, '') not in ({', '.join(frappe.db.escape(d) for d in FOTO_DT)})"
	try:
		lingkup = _lingkup_foto(user)
	except Exception:
		lingkup = False
	if lingkup is None:
		return ""
	if lingkup is False:
		return f"({tanpa})"
	milik = peran._spbe_di("`spbe`", lingkup)
	boleh = " or ".join(
		f"(`tabFile`.`attached_to_doctype` = {frappe.db.escape(d)} and `tabFile`.`attached_to_name` in "
		f"(select `name` from `tab{d}` where {milik}))"
		for d in FOTO_DT
	)
	return f"({tanpa} or {boleh})"


def boleh_foto(doc, ptype=None, user=None, debug=False) -> bool:
	"""File has_permission (hooks.py) and `kunci.BerkasKunci.is_downloadable`: a gate photo only under the CCTV rule
	for its visit's or event's SPBE. Any other File: no objection (True; Frappe's own check still decides)."""
	dt = doc.get("attached_to_doctype")
	if dt not in FOTO_DT:
		return True
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	spbe = frappe.db.get_value(dt, doc.get("attached_to_name"), "spbe") if doc.get("attached_to_name") else None
	return boleh_lihat(spbe, user)


@frappe.whitelist(methods=["GET"])
def daftar() -> list[dict]:
	"""The SPBEs with a camera the session's user may watch: `[{kode, nama, kamera}]`; empty when refused."""
	user = frappe.session.user
	if not _terbuka():
		return []
	lingkup = _lingkup_lihat(user)
	if lingkup is False:
		return []
	# shortcut: cameras are a site-config list ({"UJBS": ["gate"]}) in step with the relay; a field on the SPBE gate
	# row once a second site has one
	kamera = replikasi.konfig("bpt_cctv_kamera")
	if not isinstance(kamera, dict) or not kamera:
		return []
	filters = {"name": ("in", list(kamera))}
	if isinstance(lingkup, list):
		filters["name"] = ("in", [k for k in kamera if k in lingkup])
	elif lingkup is not None:
		filters["mor"] = lingkup
	rows = frappe.get_all("SPBE", filters=filters, fields=["kode", "nama_spbe"], order_by="kode asc")
	# the code and camera become the relay path `spbe/<kode>/<kamera>`: a shape that could leave that path is left out
	rows = [r for r in rows if isinstance(r.kode, str) and POLA_KODE.fullmatch(r.kode) and isinstance(kamera.get(r.kode), list)]
	pc = _pc([r.kode for r in rows])
	return [
		{
			"kode": r.kode,
			"nama": r.nama_spbe,
			"kamera": [k for k in kamera[r.kode] if isinstance(k, str) and POLA_KAMERA.fullmatch(k)],
			"pc": pc.get(r.kode, {"status": "tidak-ada", "terakhir": None}),
		}
		for r in rows
	]


def _pc(kode: list[str]) -> dict:
	"""Each listed SPBE's PC SPBE, so the page can say why the video does not come (Abel 2026-12-21): `{"status":
	"online"|"offline", "terakhir": "YYYY-MM-DD HH:MM:SS"|None}`. Online: a row Aktif whose last `lapor` is newer than
	perangkat.MENIT_BASI, the Bengkel page's and the alarm's "Tidak lapor" rule; any other row but Dicabut is offline
	(waiting for activation, never reported, gone quiet). `terakhir` is the newest report of those rows."""
	from bpt import perangkat

	if not kode:
		return {}
	basi = now_datetime() - timedelta(minutes=perangkat.MENIT_BASI)
	hasil = {}
	for p in frappe.get_all(
		perangkat.DOCTYPE,
		filters={"jenis": "SPBE", "spbe": ("in", kode), "status": ("!=", perangkat.STATUS[2])},
		fields=["spbe", "status", "terakhir_lapor"],
	):
		h = hasil.setdefault(p.spbe, {"status": "offline", "terakhir": None})
		t = p.terakhir_lapor
		if t and (h["terakhir"] is None or t > h["terakhir"]):
			h["terakhir"] = t
		if p.status == "Aktif" and t and t > basi:
			h["status"] = "online"
	for h in hasil.values():
		h["terakhir"] = str(h["terakhir"].replace(microsecond=0)) if h["terakhir"] else None
	return hasil


def _terbit(user: str, kode: str, kamera: str, berlaku: int) -> str | None:
	kunci = _kunci()
	if kunci is None:
		return None
	iat = int(time.time())
	klaim = {
		"iss": "bpt",
		"sub": user,
		"iat": iat,
		"exp": iat + berlaku,
		"mediamtx_permissions": [{"action": "read", "path": f"spbe/{kode}/{kamera}"}],
	}
	# the audit line first: a logging error then raises before any token exists (none in the frame's locals)
	_log().info(json.dumps({"user": user, "spbe": kode, "kamera": kamera, "exp": klaim["exp"]}, separators=(",", ":")))
	return jwt.encode(klaim, kunci, algorithm="ES256", headers={"kid": _kid(kunci.public_key())})


@frappe.whitelist(methods=["POST"])
def tiket(spbe: str, kamera: str = "gate") -> dict:
	"""A token to watch one camera of one SPBE: `{token, url, berlaku}`, or `{pesan}` (never an error dialog)."""
	if not _batas(frappe.session.user):
		return {"pesan": SERING}
	pilih = next((r for r in daftar() if r["kode"] == spbe), None) if isinstance(spbe, str) and spbe else None
	if not pilih or not isinstance(kamera, str) or kamera not in pilih["kamera"]:
		return {"pesan": TOLAK}
	kode = pilih["kode"]
	berlaku = _berlaku()
	token = _terbit(frappe.session.user, kode, kamera, berlaku)
	if not token:
		return {"pesan": TOLAK}
	return {
		"token": token,
		"url": f"{_url()}/spbe/{kode}/{kamera}/index.m3u8",
		"berlaku": berlaku,
	}


@frappe.whitelist(allow_guest=True, methods=["GET"])
def jwks() -> None:
	"""The relay's key set, public parts only; the body is a bare JWKS (no `message` wrapper)."""
	keys = []
	kunci = _kunci()
	if kunci:
		publik = kunci.public_key()
		jwk = ECAlgorithm.to_jwk(publik, as_dict=True)
		keys.append({**jwk, "kid": _kid(publik), "alg": "ES256", "use": "sig"})
	frappe.response.update({"keys": keys})


def _tiket_uji(user: str, spbe: str, kamera: str = "gate", berlaku: int = 1) -> str:
	"""Bench only, dev `*.localhost` sites: a token with a short lifetime for a local relay test (same key and claims;
	no role or scope check)."""
	if not str(frappe.local.site).endswith(".localhost"):
		frappe.throw("Hanya untuk situs pengembangan (*.localhost).")
	return _terbit(user, spbe, kamera, int(berlaku))


DESK_SM, DESK_SPBE = "cek-cctv-desk-sm@contoh.test", "cek-cctv-desk-spbe@contoh.test"
DESK_KODE, DESK_NAMA = "UJBS", "SPBE Uji CCTV Desk"  # the SPBE row it made carries this name, so cleanup finds it


def _uji_akun() -> str:
	"""Bench only, dev `*.localhost` sites: tools/cctv_desk.mjs's accounts, committed: a System Manager (a viewer) and an
	SPBE User on the site's first SPBE Plant Floor (refused), plus the SPBE gate row UJBS when missing. `_uji_hapus`
	removes them. No password: the test signs in with a bench session."""
	if not str(frappe.local.site).endswith(".localhost"):
		frappe.throw("Hanya untuk situs pengembangan (*.localhost).")
	_uji_hapus()
	pf = frappe.get_all("Plant Floor", filters={"bpt_jenis": "SPBE"}, fields=["name", "company"], limit=1)
	assert pf, "no SPBE Plant Floor on this site"
	for email, peran_ in ((DESK_SM, "System Manager"), (DESK_SPBE, peran.OPERATOR_SPBE)):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Cek CCTV", "send_welcome_email": 0, "roles": [{"role": peran_}]}
		).insert(ignore_permissions=True)
	peran.atur(DESK_SPBE, pf[0].company, pf[0].name)
	if not frappe.db.exists("SPBE", DESK_KODE):
		d = frappe.get_doc({"doctype": "SPBE", "kode": DESK_KODE, "nama_spbe": DESK_NAMA, "mor": "MOR 3"})
		d.flags.tanpa_lokasi = True
		d.insert(ignore_permissions=True)
	frappe.db.commit()
	_uji_pc_desk("online")
	return "ok"


def _uji_pc_desk(keadaan: str) -> str:
	"""Bench only, dev `*.localhost` sites: UJBS's test PC SPBE for tools/cctv_desk.mjs, committed: "online" (reported
	just now), "offline" (last report 10 minutes ago, past perangkat.MENIT_BASI) or "tidak-ada" (none). The test's row is
	an Aktif row without an account, which a real activated PC never is."""
	from bpt import perangkat

	if not str(frappe.local.site).endswith(".localhost"):
		frappe.throw("Hanya untuk situs pengembangan (*.localhost).")
	frappe.db.delete(perangkat.DOCTYPE, {"spbe": DESK_KODE, "status": "Aktif", "user": ("is", "not set")})
	if keadaan != "tidak-ada":
		lalu = timedelta(minutes=10) if keadaan == "offline" else timedelta(0)
		_pc_uji(DESK_KODE, "Aktif", now_datetime() - lalu)
	frappe.db.commit()
	return "ok"


def _uji_hapus() -> str:
	"""Bench only: removes what `_uji_akun` made (its users, its test PC, and UJBS only when it carries `DESK_NAMA`)."""
	if not str(frappe.local.site).endswith(".localhost"):
		frappe.throw("Hanya untuk situs pengembangan (*.localhost).")
	_uji_pc_desk("tidak-ada")
	for email in (DESK_SM, DESK_SPBE):
		if frappe.db.exists("User", email):
			frappe.delete_doc("User", email, ignore_permissions=True, force=True)
	if frappe.db.get_value("SPBE", DESK_KODE, "nama_spbe") == DESK_NAMA:
		frappe.delete_doc("SPBE", DESK_KODE, ignore_permissions=True, force=True)
	frappe.db.commit()
	return "ok"


def _check() -> str:
	"""`bench --site cloud2.localhost execute bpt.cctv._check`: roles allowed and refused, MOR scope, Setelan Akses
	off, other modes, token claims (path bound, expiry), the JWKS, no token in the log. Throwaway users and SPBE gate
	rows, rolled back (`frappe.db.commit` a no-op inside); config overrides in memory only (`replikasi.konfig_uji`)."""
	from bpt import perangkat

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	assert replikasi.konfig(KUNCI), f"no {KUNCI} in site config: run migrate (cctv.pastikan)"
	akses.lupa()
	try:
		# no on-prem copy connected (else the cloud refuses Pertamina's accounts), in memory only
		with perangkat._tanpa_commit(), replikasi.konfig_uji(bpt_replikasi_klien=None):
			_uji()
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		akses.lupa()
		frappe.local.message_log = []
	return "ok"


def _uji() -> None:
	frappe.set_user("Administrator")
	akses._tulis(akses.BAWAAN)  # Setelan Akses as the defaults, whatever the site stored
	a ="UJBS" if not frappe.db.exists("SPBE", "UJBS") else "CEK-CCTV-A"
	b = "CEK-CCTV-B"
	for kode, mor in ((a, "MOR 3"), (b, "MOR 1")):
		assert not frappe.db.exists("SPBE", kode), f"SPBE {kode} exists: delete the leftover test row"
		d = frappe.get_doc({"doctype": "SPBE", "kode": kode, "nama_spbe": f"SPBE Uji {kode}", "mor": mor})
		d.flags.tanpa_lokasi = True
		d.insert(ignore_permissions=True)

	def akun(nama, roles, mor=None):
		email = f"cek-cctv-{nama}@contoh.test"
		assert not frappe.db.exists("User", email), f"{email} exists: delete the leftover test user"
		u = frappe.get_doc({"doctype": "User", "email": email, "first_name": f"Cek {nama}", "send_welcome_email": 0})
		if mor:
			u.bpt_mor = mor
		for r in roles:
			u.append("roles", {"role": r})
		u.insert(ignore_permissions=True)
		return email

	pert = akun("pertamina", [peran.PERTAMINA])
	mor3 = akun("mor3", [peran.PERTAMINA_MOR], "MOR 3")
	mor1 = akun("mor1", [peran.PERTAMINA_MOR], "MOR 1")
	op_spbe = akun("operator-spbe", [peran.OPERATOR_SPBE])
	pemilik = akun("pemilik-bpt", [peran.PEMILIK])

	def sebagai(user, fn, *a, **k):
		frappe.set_user(user)
		akses.lupa()
		try:
			return fn(*a, **k)
		finally:
			frappe.set_user("Administrator")
			akses.lupa()

	def ditolak(user, *a, **k):
		hasil = sebagai(user, tiket, *a, **k)
		assert hasil == {"pesan": TOLAK}, f"{user}: tiket{a}{k} not refused: {hasil}"

	# a capture of the bpt.cctv log lines
	baris = []
	tangkap = logging.Handler()
	tangkap.emit = lambda r: baris.append(r.getMessage())
	_log().addHandler(tangkap)
	url = "https://live.contoh.test"
	kamera = {a: ["gate"], b: ["gate"], "TIDAK-ADA": ["gate"]}
	try:
		with replikasi.konfig_uji(bpt_mode="sumber", bpt_cctv_url=url, bpt_cctv_kamera=kamera, bpt_cctv_berlaku_uji=None):
			frappe.local.response = frappe._dict()
			assert jwks() is None
			kunci = frappe.local.response.get("keys")
			assert isinstance(kunci, list) and len(kunci) == 1, kunci
			jwk = kunci[0]
			assert "d" not in jwk and jwk.get("kty") == "EC" and jwk.get("crv") == "P-256", jwk
			assert len(jwk.get("kid", "")) == 16 and jwk.get("alg") == "ES256", jwk
			publik = ECAlgorithm.from_jwk(json.dumps(jwk))

			def baca(token):
				assert jwt.get_unverified_header(token)["kid"] == jwk["kid"]
				return jwt.decode(token, publik, algorithms=["ES256"], issuer="bpt")

			# Pertamina: every SPBE with a camera that has a gate row
			assert [r["kode"] for r in sebagai(pert, daftar)] == sorted([a, b]), sebagai(pert, daftar)
			assert sebagai(pert, daftar)[0]["kamera"] == ["gate"]
			_uji_pc(a, b, pert, mor3, sebagai)
			t = sebagai(pert, tiket, a)
			assert set(t) == {"token", "url", "berlaku"} and t["berlaku"] == BERLAKU, t
			assert t["url"] == f"{url}/spbe/{a}/gate/index.m3u8", t
			c = baca(t["token"])
			assert c["sub"] == pert and c["exp"] - c["iat"] == BERLAKU, c
			assert c["mediamtx_permissions"] == [{"action": "read", "path": f"spbe/{a}/gate"}], c
			# the log line: user, SPBE, kamera, exp; no part of the token
			assert len(baris) == 1, baris
			isi = json.loads(baris[-1])
			assert isi == {"user": pert, "spbe": a, "kamera": "gate", "exp": c["exp"]}, isi
			for bagian in t["token"].split("."):
				assert bagian not in baris[-1], "a token part reached the log"
			# a forged signature fails
			try:
				baca(t["token"][:-4] + ("AAAA" if not t["token"].endswith("AAAA") else "BBBB"))
				raise AssertionError("a tampered token verified")
			except jwt.InvalidTokenError:
				pass
			# Administrator too
			assert "token" in sebagai("Administrator", tiket, b)
			# MOR 3: its own MOR's SPBE only; MOR 1 the other
			assert [r["kode"] for r in sebagai(mor3, daftar)] == [a]
			assert baca(sebagai(mor3, tiket, a)["token"])["mediamtx_permissions"][0]["path"] == f"spbe/{a}/gate"
			ditolak(mor3, b)
			ditolak(mor1, a)
			assert "token" in sebagai(mor1, tiket, b)
			# refused roles and Guest: nothing listed, no token
			for u in (op_spbe, pemilik, "Guest"):
				assert sebagai(u, daftar) == [], u
				ditolak(u, a)
			# unknown SPBE, a configured code with no gate row, unknown camera, odd types: the same text
			for args in (("NOPE",), ("TIDAK-ADA",), (a, "belakang"), (a, ["gate"]), ({"x": 1},), ("",)):
				ditolak(pert, *args)
			n = len(baris)
			# Setelan Akses `cctv` off for Pertamina: refused; MOR keeps it
			frappe.set_user("Administrator")
			akses._tulis({**akses.BAWAAN, peran.PERTAMINA: akses.BAWAAN[peran.PERTAMINA] - {"cctv"}})
			ditolak(pert, a)
			assert sebagai(pert, daftar) == []
			assert "token" in sebagai(mor3, tiket, a)
			frappe.set_user("Administrator")
			akses._tulis(akses.BAWAAN)
			assert len(baris) == n + 1, "a refusal wrote a token line"
			# a BPT's owner: `cctv` forced on in the stored rows still counts for nothing (TANPA_CAKUPAN), and Setelan
			# Akses refuses switching it on; an SPBE User with the switch on but no SPBE of its own sees none
			frappe.set_user("Administrator")
			akses._tulis({**akses.BAWAAN, **{r: akses.BAWAAN[r] | {"cctv"} for r in (peran.OPERATOR_SPBE, peran.PEMILIK)}})
			akses.terapkan()
			assert sebagai(op_spbe, daftar) == [], "an SPBE User without a site"
			ditolak(op_spbe, a)
			for u in (pemilik,):
				assert not sebagai(u, akses.boleh, "cctv"), u
				assert sebagai(u, daftar) == [], u
				ditolak(u, a)
				bi = sebagai(u, peran._boot)
				items = [i.get("link_to") for s in bi.workspace_sidebar_item.values() for i in (s or {}).get("items") or []]
				assert "cctv-gate" not in bi.page_info and "cctv-gate" not in items, (u, "offered cctv-gate")
			akses._tulis(akses.BAWAAN)
			for r in (peran.OPERATOR, peran.PEMILIK):
				try:
					akses.simpan(json.dumps({r: sorted(akses.BAWAAN[r] | {"cctv"})}))
					raise AssertionError(f"akses.simpan switched cctv on for {r}")
				except frappe.ValidationError as e:
					assert "kamera gate hanya ada di SPBE" in str(e), e
			frappe.local.message_log = []
			# the SPBE's own roles, switched on: `a` alone (Abel 2026-12-31); a Pemantau SPBE by default
			pf = frappe.get_doc({"doctype": "Plant Floor", "floor_name": "Uji CCTV SPBE", "bpt_kode": "UCCTV", "bpt_jenis": "SPBE", "bpt_mor": "MOR 3",
				"company": frappe.get_all("Company", pluck="name", limit=1)[0]}).insert(ignore_permissions=True)
			frappe.db.set_value("SPBE", a, "plant_floor", pf.name)
			situs_a = [akun(f"situs-{i}", [r]) for i, r in enumerate(peran.PERAN_SPBE)]
			for u in situs_a:
				peran.atur(u, pf.company, pf.name)
			pantau = akun("pantau", [peran.PEMANTAU_SPBE])
			peran.atur_pantau(pantau, [pf.name])
			# a hand-made mix never borrows a switch: Pertamina's (every SPBE) off, the SPBE User's on
			campur = akun("campur", [peran.PERTAMINA, peran.OPERATOR_SPBE])
			peran.atur(campur, pf.company, pf.name)
			akses._tulis(akses.BAWAAN)
			akses.terapkan()
			for u in situs_a:
				assert sebagai(u, daftar) == [] and not sebagai(u, boleh_lihat, a), (u, "cctv is off by default")
				ditolak(u, a)
			nyala = {r: akses.BAWAAN[r] | {"cctv"} for r in peran.PERAN_SPBE}
			akses._tulis({**akses.BAWAAN, **nyala, peran.PERTAMINA: akses.BAWAAN[peran.PERTAMINA] - {"cctv"}})
			akses.terapkan()
			for u in (*situs_a, pantau, campur):
				assert [r["kode"] for r in sebagai(u, daftar)] == [a], (u, sebagai(u, daftar))
				assert "token" in sebagai(u, tiket, a), u
				ditolak(u, b)
				assert sebagai(u, boleh_lihat, a) and not sebagai(u, boleh_lihat, b), u
			assert "cctv-gate" in sebagai(situs_a[1], peran._boot).page_info, "cctv on: no CCTV Gate page for an SPBE User"
			frappe.db.set_value("SPBE", a, "plant_floor", None)
			akses._tulis(akses.BAWAAN)
			akses.terapkan()
			# the relay path's shape: a gate code with "/" and a camera "../x" are left out, silently
			miring = "CEK/CCTV"
			d = frappe.get_doc({"doctype": "SPBE", "kode": miring, "nama_spbe": "SPBE Uji Miring", "mor": "MOR 3"})
			d.flags.tanpa_lokasi = True
			d.insert(ignore_permissions=True)
			assert frappe.db.exists("SPBE", {"kode": miring}), "the slashed gate row was not stored: the test proves nothing"
			with replikasi.konfig_uji(bpt_cctv_kamera={**kamera, miring: ["gate"], a: ["gate", "../x", "Gate"]}):
				hasil = sebagai(pert, daftar)
				assert miring not in [r["kode"] for r in hasil], hasil
				assert next(r for r in hasil if r["kode"] == a)["kamera"] == ["gate"], hasil
				ditolak(pert, miring)
				ditolak(pert, a, "../x")
			# a camera list that is not a dict lists nothing
			with replikasi.konfig_uji(bpt_cctv_kamera="UJBS"):
				assert sebagai(pert, daftar) == []
			# other modes: the copy, a typo, and tunggal without a relay URL
			for m in ("salinan", "sumbr"):
				with replikasi.konfig_uji(bpt_mode=m):
					ditolak(pert, a)
					assert sebagai(pert, daftar) == []
			with replikasi.konfig_uji(bpt_mode="tunggal", bpt_cctv_url=None):
				ditolak(pert, a)
			with replikasi.konfig_uji(bpt_mode="sumber", bpt_cctv_url=None):
				ditolak(pert, a)
			with replikasi.konfig_uji(bpt_mode="tunggal"):  # dev: tunggal with a relay URL
				assert "token" in sebagai(pert, tiket, a)
			# the dev-only short lifetime: honoured on a *.localhost site within 30..600 s, never elsewhere
			situs = frappe.local.site
			assert str(situs).endswith(".localhost"), situs
			with replikasi.konfig_uji(bpt_cctv_berlaku_uji=75):
				t = sebagai(pert, tiket, a)
				assert t["berlaku"] == 75 and baca(t["token"])["exp"] - baca(t["token"])["iat"] == 75, t
				try:
					frappe.local.site = "bptauto.contoh.test"
					assert _berlaku() == BERLAKU, "bpt_cctv_berlaku_uji honoured outside *.localhost"
				finally:
					frappe.local.site = situs
			for salah in (29, 601, "75", 75.0, True, None):
				with replikasi.konfig_uji(bpt_cctv_berlaku_uji=salah):
					assert _berlaku() == BERLAKU, salah
			# the bench helper: same key and claims, its own lifetime
			c = baca(_tiket_uji(pert, a, berlaku=1))
			assert c["exp"] - c["iat"] == 1 and c["mediamtx_permissions"][0]["path"] == f"spbe/{a}/gate", c
			for line in baris:
				assert "eyJ" not in line, "a JWT reached the log"
			# a missing or broken key: jwks answers no keys, tiket refuses, one error line a minute without key material
			# (jwks is Guest's and unthrottled: 20 calls still write one line)
			for rusak in (None, "rusak-bukan-pem", "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n"):
				frappe.cache.delete(frappe.cache.make_key(GALAT))
				with replikasi.konfig_uji(bpt_cctv_kunci=rusak):
					n = len(baris)
					for _ in range(20):
						frappe.local.response = frappe._dict()
						assert jwks() is None and frappe.local.response.get("keys") == [], frappe.local.response
					assert len(baris) == n + 1 and "tidak terbaca" in baris[-1], baris[n:]
					assert 0 < frappe.cache.ttl(frappe.cache.make_key(GALAT)) <= 60, "the error line's window has no TTL"
					assert sebagai(pert, tiket, a) == {"pesan": TOLAK}, rusak
					assert len(baris) == n + 1, baris[n:]
					for line in baris[n:]:
						assert "rusak" not in line and "AAAA" not in line and "BEGIN" not in line, line
			frappe.cache.delete(frappe.cache.make_key(GALAT))
			# a relay URL that is not a string: nothing listed, refused, no exception
			for salah in (123, ["x"], {"u": 1}):
				with replikasi.konfig_uji(bpt_cctv_url=salah):
					assert not _terbuka() and sebagai(pert, daftar) == [], salah
					ditolak(pert, a)
			# a MOR user that also holds Pemilik SPBE: its MOR only; a MOR user without a valid MOR: nothing
			mor_pemilik = akun("mor-pemilik", [peran.PERTAMINA_MOR, peran.PEMILIK_SPBE], "MOR 1")
			assert [r["kode"] for r in sebagai(mor_pemilik, daftar)] == [b], sebagai(mor_pemilik, daftar)
			ditolak(mor_pemilik, a)
			for nama, mor in (("mor-kosong", None), ("mor-salah", "MOR 99")):
				u = akun(nama, [peran.PERTAMINA_MOR])
				if mor:
					frappe.db.set_value("User", u, "bpt_mor", mor, update_modified=False)
				assert sebagai(u, daftar) == [], (nama, sebagai(u, daftar))
				ditolak(u, a)
				ditolak(u, b)
			# tunggal serves the live view only on a dev `*.localhost` site: the demo droplet (tunggal) never
			try:
				frappe.local.site = "demo-bpt.contoh.test"
				with replikasi.konfig_uji(bpt_mode="tunggal"):
					assert not _terbuka(), "tunggal outside *.localhost serves the live view"
					assert sebagai(pert, daftar) == []
					ditolak(pert, a)
				assert _terbuka(), "sumber outside *.localhost refused"
			finally:
				frappe.local.site = situs
			# the per-user cap: call BATAS + 1 in the window is refused, another user is not
			frappe.cache.delete(frappe.cache.make_key(f"bpt_cctv_tiket:{mor3}"))
			k = frappe.cache.make_key(f"bpt_cctv_tiket:{pert}")
			frappe.cache.set(k, BATAS)
			frappe.cache.expire(k, 60)
			assert sebagai(pert, tiket, a) == {"pesan": SERING}
			assert "token" in sebagai(mor3, tiket, a)
			assert 0 < frappe.cache.ttl(k) <= 60, "the cap's key has no TTL"
	finally:
		_log().removeHandler(tangkap)
		for u in (pert, mor3, mor1, op_spbe, pemilik, "Guest", "Administrator"):
			frappe.cache.delete(frappe.cache.make_key(f"bpt_cctv_tiket:{u}"))


def _pc_uji(spbe: str, status: str = "Aktif", terakhir=None) -> str:
	"""A Perangkat Lokasi row of jenis SPBE for `spbe`, through the DocType's own flag (the checks and `_uji_akun`)."""
	from bpt import perangkat

	asal = frappe.flags.bpt_perangkat
	frappe.flags.bpt_perangkat = True
	try:
		doc = frappe.get_doc({"doctype": perangkat.DOCTYPE, "jenis": "SPBE", "spbe": spbe, "status": status})
		doc.insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_perangkat = asal
	if terakhir:  # not replicated: a plain write is the row's whole change
		frappe.db.set_value(perangkat.DOCTYPE, doc.name, "terakhir_lapor", terakhir, update_modified=False)
	return doc.name


def _uji_pc(a: str, b: str, pert: str, mor3: str, sebagai) -> None:
	"""`daftar`'s `pc`: none, online, offline past perangkat.MENIT_BASI, never reported, waiting, revoked; scoped."""
	from bpt import perangkat

	def pc(user, kode):
		return next(r for r in sebagai(user, daftar) if r["kode"] == kode)["pc"]

	kini = now_datetime().replace(microsecond=0)
	assert pc(pert, a) == {"status": "tidak-ada", "terakhir": None}, pc(pert, a)
	_pc_uji(b, perangkat.STATUS[2], kini)  # a revoked PC (Dicabut) is no PC, however fresh its report
	assert pc(pert, b) == {"status": "tidak-ada", "terakhir": None}, pc(pert, b)
	_pc_uji(b, perangkat.STATUS[0])  # waiting for activation: a PC, offline, never connected
	assert pc(pert, b) == {"status": "offline", "terakhir": None}, pc(pert, b)
	baru = _pc_uji(a, "Aktif", kini - timedelta(minutes=1))
	assert pc(pert, a) == {"status": "online", "terakhir": str(kini - timedelta(minutes=1))}, pc(pert, a)
	assert pc(mor3, a)["status"] == "online" and [r["kode"] for r in sebagai(mor3, daftar)] == [a], "MOR scope"
	# the Bengkel page's "Tidak lapor": silent for MENIT_BASI minutes
	lama = kini - timedelta(minutes=perangkat.MENIT_BASI, seconds=1)
	frappe.db.set_value(perangkat.DOCTYPE, baru, "terakhir_lapor", lama, update_modified=False)
	assert pc(pert, a) == {"status": "offline", "terakhir": str(lama)}, pc(pert, a)
	# a second PC still reporting makes the SPBE online, its report the newest
	_pc_uji(a, "Aktif", kini)
	assert pc(pert, a) == {"status": "online", "terakhir": str(kini)}, pc(pert, a)
	_pc_uji(b, "Aktif")  # activated, never reported ("Belum lapor")
	assert pc(pert, b) == {"status": "offline", "terakhir": None}, pc(pert, b)
	frappe.db.delete(perangkat.DOCTYPE, {"spbe": ("in", [a, b])})  # not replicated; the rest of _uji wants none


def _check_halaman() -> str:
	"""`bench --site cloud2.localhost execute bpt.cctv._check_halaman`: the page `cctv-gate` and its navigation. Setelan
	Akses `cctv` (page, methods), Pertamina's SPBE sidebar and boot (`peran.boot`), an SPBE operator never offered it,
	the page per mode (`blokir.HALAMAN_MODE`). Needs no seed: throwaway users, rolled back like `_check`."""
	from bpt import perangkat

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	assert frappe.db.exists("Page", "cctv-gate"), "no Page cctv-gate: run migrate"
	akses.lupa()
	try:
		with perangkat._tanpa_commit(), replikasi.konfig_uji(bpt_replikasi_klien=None, bpt_mode="sumber"):
			_uji_halaman()
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		akses.lupa()
		frappe.local.message_log = []
	return "ok"


def _uji_halaman() -> None:
	from bpt import blokir

	assert akses.HALAMAN_FITUR.get("cctv-gate") == {"cctv"}, akses.HALAMAN_FITUR.get("cctv-gate")
	assert peran.METODE_FITUR.get("bpt.cctv.") == "cctv", peran.METODE_FITUR.get("bpt.cctv.")
	assert blokir.HALAMAN_MODE.get("cctv-gate") == ("sumber", "tunggal"), blokir.HALAMAN_MODE.get("cctv-gate")
	frappe.set_user("Administrator")
	akses._tulis(akses.BAWAAN)
	akses.terapkan()

	def akun(nama, roles):
		email = f"cek-cctv-hal-{nama}@contoh.test"
		assert not frappe.db.exists("User", email), f"{email} exists: delete the leftover test user"
		u = frappe.get_doc({"doctype": "User", "email": email, "first_name": f"Cek {nama}", "send_welcome_email": 0})
		for r in roles:
			u.append("roles", {"role": r})
		u.insert(ignore_permissions=True)
		return email

	pert = akun("pertamina", [peran.PERTAMINA])
	op_spbe = akun("operator-spbe", [peran.OPERATOR_SPBE])

	def boot_dari(user):
		frappe.set_user(user)
		akses.lupa()
		try:
			bi = peran._boot()
			items = (bi.workspace_sidebar_item.get("spbe") or {}).get("items") or []
			boot_dari.terbuka = bi.get("bpt_cctv")
			return [i.get("link_to") for i in items if i.get("type") == "Link"], set(bi.page_info)
		finally:
			frappe.set_user("Administrator")
			akses.lupa()

	def metode_ditolak(user):
		frappe.set_user(user)
		akses.lupa()
		try:
			peran._fitur_metode("bpt.cctv.tiket", frappe._dict())
			return False
		except frappe.PermissionError:
			return True
		finally:
			frappe.set_user("Administrator")
			akses.lupa()

	links, pages = boot_dari(pert)
	harap = ["spbe-live", "cctv-gate", "data-kendaraan", "kejadian-gate", "laporan-spbe", "dokumen-spa-lo"] + ["master-spbe"] * 3 + ["SPBE"]
	assert links == harap, f"Pertamina's SPBE sidebar: {links}"
	assert "cctv-gate" in pages, "Pertamina's boot lacks the page"
	assert not metode_ditolak(pert), "Pertamina refused bpt.cctv.tiket with cctv on"
	links, pages = boot_dari(op_spbe)
	assert "cctv-gate" not in links and "cctv-gate" not in pages, f"an SPBE operator is offered the page: {links}"
	assert metode_ditolak(op_spbe), "an SPBE operator passes bpt.cctv.tiket's switch"
	assert "cctv-gate" in boot_dari("Administrator")[1]
	# `cctv` off for Pertamina: no link, no page, the methods refused
	akses._tulis({**akses.BAWAAN, peran.PERTAMINA: akses.BAWAAN[peran.PERTAMINA] - {"cctv"}})
	akses.terapkan()
	links, pages = boot_dari(pert)
	assert "cctv-gate" not in links and "cctv-gate" not in pages, f"cctv off, still offered: {links}"
	assert metode_ditolak(pert), "cctv off, bpt.cctv.tiket not refused"
	akses._tulis(akses.BAWAAN)
	akses.terapkan()
	# boot's `bpt_cctv`: the page's "only on the cloud" line, whether a relay URL is set (`_terbuka`)
	for url, buka in ((None, False), ("http://127.0.0.1:18888", True)):
		with replikasi.konfig_uji(bpt_cctv_url=url):
			boot_dari(pert)
			assert boot_dari.terbuka is buka, (url, boot_dari.terbuka)
	# per mode: open on the cloud and a dev tunggal site, blocked on the copy and a typo'd mode
	for m, buka in (("sumber", True), ("tunggal", True), ("salinan", False), ("sumbr", False)):
		with replikasi.konfig_uji(bpt_mode=m):
			assert ("cctv-gate" not in blokir.blokir()["page"]) == buka, (m, "cctv-gate")
			if not buka:
				assert "cctv-gate" not in boot_dari(pert)[1], (m, "the page in Pertamina's boot")
