"""Site PCs (PC BPT, PC SPBE): a PC at a bengkel or a SPBE plant that reports to the cloud, integrasi-lokasi plan
Phase 2. A PC is one row of the DocType Perangkat Lokasi: its kind, its BPT, its PC account, its certificate
fingerprint and what it last reported. Identity is made in the cloud, never on the PC: our team adds a row on the
Bengkel page, the cloud makes the one-time activation code and, when the PC sends a key request (CSR), signs its
certificate (master plan, Architecture); the PC's private key never leaves it. Contract:
`docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`. The rows are not replicated (`skema` lists neither the
DocType nor a field of it): the on-prem copy never sees a PC, and a row changes only through this module, which sets
`frappe.flags.bpt_perangkat` (the DocType's controller refuses every other save or delete).

Phase 1 shipped the three entry points as stubs so the device host's method table (`perangkat_gerbang.METODE`,
nginx's `location =` list, `render.py periksa`) names real functions. Task 2.2a filled in `tambah` (Bengkel page) and
`aktivasi` (one-time code plus CSR for an account and a leaf signed by the device intermediate `bpt_ca_perangkat`);
Task 2.3a the device check `jaga` (first in `lapor`, `perpanjang` and `spbe.kirim`), the heartbeat `lapor`, the
renewal `perpanjang` and the revoke `cabut` (Bengkel page). Reached only through `perangkat.<domain>`: layer 0 (`perangkat_gerbang.saring`) refuses every other door, and `aktivasi` and `jaga` check the
gate secret again themselves (`_gerbang`)."""

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import stat
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import frappe
from frappe.utils import add_to_date, now_datetime

from bpt import perangkat_gerbang, replikasi
from bpt.replikasi import akun

BELUM = "Belum tersedia."
PERAN_SPBE = "Gate SPBE"  # the role of a SPBE PC's account (token only, no Desk), like PC BPT for a bengkel PC
JENIS = {"BPT": "PC BPT", "SPBE": "Gate SPBE"}  # PC kind -> the role of its account (akun_pc.PERAN, PERAN_SPBE)
STATUS = ("Menunggu aktivasi", "Aktif", "Dicabut")
# role -> the methods its token may call (the token gate, `auth._saring_pc`); `lapor` and `perpanjang` are shared
METODE_PERAN = {
	"PC BPT": (
		"bpt.retest.kirim", "bpt.kamera.unggah", "bpt.perangkat.lapor", "bpt.perangkat.perpanjang",
		"bpt.perangkat.unduh",
	),
	"Gate SPBE": (
		"bpt.spbe.kirim", "bpt.spbe.tarik_dokumen", "bpt.spbe.cek_dokumen", "bpt.spbe.tarik_master", "bpt.spbe.cari",
		"bpt.spbe.daftar_tag", "bpt.spbe.gi", "bpt.spbe.unggah_foto", "bpt.kejadian.terima", "bpt.wajah_gagal.terima",
		"bpt.perangkat.lapor", "bpt.perangkat.perpanjang", "bpt.perangkat.unduh",
	),
}
DOCTYPE = "Perangkat Lokasi"

# Activation (contract section 2). Texts are the contract's, verbatim: the agent logs them, decides on the status.
TEKS_KODE = "Kode aktivasi tidak sah atau sudah tidak berlaku."
TEKS_CSR = "CSR tidak sah."
TEKS_PARAM = "Parameter tidak valid."
TEKS_BATAS = "Terlalu banyak percobaan. Coba lagi nanti."
TEKS_BELUM = "Aktivasi belum tersedia."
TEKS_DINI = "Belum waktunya perpanjang."
TEKS_GAGAL = "Gagal memproses. Coba lagi."
ABJAD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford base32: no I, L, O, U (5 bits a character)
KODE_PANJANG = 12  # 60 bits
KODE_MENIT = 30  # a code's lifetime
KODE_MAKS = 40  # characters of a typed code before normalising
CSR_MAKS = 8192
POLA_KODE = r"[0-9A-HJKMNP-TV-Z]{12}"
POLA_VERSI = r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}"
HARI_SERTIFIKAT = 90
MENIT_MUNDUR = 5  # a leaf's notBefore is this far back (a PC clock slightly behind still accepts it)
RSA_BOLEH = (3072, 4096)
GAGAL_IP = (5, 600)  # failed codes per X-BPT-IP: (count, seconds)
GAGAL_SITUS = (100, 3600)  # failed codes site-wide; 20 let 4 IPs lock every PC out (60-bit codes: margin)
LARANGAN_AUDIT = ("kode", "csr", "api_secret", "kunci")  # never an audit key
# Device check, heartbeat and renewal (contract sections 1.4, 1.6, 3, 4)
HARI_PERPANJANG = 30  # renewal opens this many days before the leaf's notAfter
HARI_SIDIK_LAMA = 7  # the previous leaf stays valid this long after a renewal
BATAS_LAPOR = (5, 60)  # lapor calls per account: (count, seconds)
BATAS_PERPANJANG = (5, 3600)  # perpanjang calls per account
BATAS_UNDUH = (10, 3600)  # unduh calls per account (update contract 4)
TEKS_BUKAN_TUJUAN = "Bukan versi tujuan."
TEKS_BERKAS_BELUM = "Berkas rilis belum tersedia."
ANGKA_MAKS = 1_000_000_000  # antrian and karantina
WAKTU_MAKS = 40  # characters of an ISO `tertua`
_KETIK = str.maketrans("OIL", "011")  # what a code typed from paper may hold instead of 0 and 1
_BLOK_PEM = re.compile(r"-----BEGIN ([A-Z0-9 ]+)-----\r?\n.+?\r?\n-----END \1-----", re.S)


class CsrTidakSah(frappe.ValidationError):
	http_status_code = 400


class BelumTersedia(frappe.ValidationError):
	http_status_code = 503


class BelumWaktunya(frappe.ValidationError):
	http_status_code = 409

# fieldname -> (fieldtype, attributes the check asserts); layout fields (Section/Column Break) are not listed
_BIDANG = {
	"jenis": ("Select", {"options": "\nSPBE\nBPT", "reqd": 1}),
	# a PC BPT's BPT (enforced by the controller too); a SPBE PC has none, its SPBE is `spbe` (Phase 4 Task 1)
	"plant_floor": (
		"Link",
		{"options": "Plant Floor", "reqd": 0, "mandatory_depends_on": 'eval:doc.jenis == "BPT"'},
	),
	"spbe": ("Link", {"options": "SPBE", "read_only": 1}),
	"user": ("Link", {"options": "User", "read_only": 1}),
	"status": ("Select", {"options": "\nMenunggu aktivasi\nAktif\nDicabut"}),
	"kode_hash": ("Data", {"length": 64, "hidden": 1, "read_only": 1, "search_index": 1}),
	"kode_berlaku_sampai": ("Datetime", {"read_only": 1}),
	"sidik": ("Data", {"length": 64, "read_only": 1}),
	"sidik_lama": ("Data", {"length": 64, "read_only": 1}),
	"sidik_lama_sampai": ("Datetime", {"read_only": 1}),
	"sertifikat_sampai": ("Datetime", {"read_only": 1}),
	"terakhir_lapor": ("Datetime", {"read_only": 1}),
	"antrian": ("Int", {"read_only": 1}),
	"tertua": ("Datetime", {"read_only": 1}),
	"karantina": ("Int", {"read_only": 1}),
	"karantina_dialarm": ("Int", {"hidden": 1, "read_only": 1}),
	"versi_agen": ("Data", {"length": 20, "read_only": 1}),
	# site PC updates (bpt/rilis.py, contract 2026-12-16-kontrak-pembaruan-v1)
	"versi_app": ("Data", {"length": 20, "read_only": 1}),
	"versi_tujuan": ("Link", {"options": "Rilis Perangkat", "read_only": 1}),
	"update_otomatis": ("Check", {"default": "1", "read_only": 1}),
	"pembaruan_id": ("Int", {"read_only": 1}),
	"pembaruan_sekarang": ("Check", {"read_only": 1}),
	"pembaruan_hasil": ("Data", {"length": 20, "read_only": 1}),
	"pembaruan_waktu": ("Datetime", {"read_only": 1}),
	"pembaruan_pesan": ("Data", {"length": 80, "read_only": 1}),
}
_HAK = (
	*("create", "write", "delete", "submit", "cancel", "amend"),
	*("report", "export", "import", "share", "print", "email"),
)


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: create the role Gate SPBE (no Desk). Idempotent; never grants a permission."""
	if not frappe.db.exists("Role", PERAN_SPBE):
		frappe.get_doc({"doctype": "Role", "role_name": PERAN_SPBE, "desk_access": 0}).insert(
			ignore_permissions=True
		)


def pengguna_pc(user: str) -> bool:
	"""True for a site PC's account: it holds a PC role (the cached roles, since this runs
	on every request). Any of them, not only exactly one: a user with both (or one plus another role) must still meet
	the PC gate, which judges the exact set (`pc:peran`). Administrator has every role, so it is never one."""
	if not user or user in akun.BEBAS:
		return False
	return bool(set(frappe.get_roles(user)) & set(METODE_PERAN))


def audit(**isi) -> None:
	"""One JSON line in sites/<site>/logs/bpt.perangkat.log: outcome, ids, names, the
	address; never a code, a CSR, a key or a secret (refused here, so a later edit cannot slip one in)."""
	salah = [k for k in isi if k in LARANGAN_AUDIT]
	if salah:
		raise ValueError(f"perangkat.audit: forbidden key {salah}")
	log = frappe.logger("bpt.perangkat", max_size=10_000_000, file_count=10)
	log.setLevel(logging.INFO)
	log.info(json.dumps(isi, separators=(",", ":"), default=str))


def kabar(nama: str) -> None:
	"""Tell the Bengkel page and the PC Lokasi list that a PC changed, so they refresh without a reload (Abel
	2026-11-23, rehearsal snag 15). Frappe's own `list_update` on the DocType's room: only a user who reads Perangkat
	Lokasi joins it (its one DocPerm is System Manager read). After commit, so a rolled-back change tells nobody; the
	row's name only, nothing of its state."""
	frappe.publish_realtime("list_update", {"doctype": DOCTYPE, "name": nama}, doctype=DOCTYPE, after_commit=True)


def _header(nama: str) -> str:
	req = getattr(frappe.local, "request", None)
	return (req.headers.get(nama) if req else None) or ""


def _info() -> dict:
	"""The caller for a refusal's audit line: user, path (cut), and `X-BPT-IP` (nginx sets it; cut to 64)."""
	req = getattr(frappe.local, "request", None)
	jalur = (req.path or "")[: replikasi.PANJANG_JALUR] if req else ""
	return {"user": frappe.session.user, "path": jalur, "ip": _header("X-BPT-IP")[:64]}


def _gerbang(info: dict) -> None:
	"""The device host's gate secret again inside the method (leak-hunter L1 of Phase 1): mode sumber, and
	`X-BPT-Gerbang-Perangkat` equal to `bpt_perangkat_gerbang` in constant time, so a device method never depends on the
	before_request hook alone (a stale worker's cached hooks drop it). Shared by `aktivasi` and, from Task 2.3a,
	`jaga`. Refusals `perangkat:<alasan>` through `replikasi.tolak_terbatas`."""
	if replikasi.mode() != "sumber":
		replikasi.tolak_terbatas("perangkat:mode", **info)
	gerbang = replikasi.konfig("bpt_perangkat_gerbang")
	if not isinstance(gerbang, str) or len(gerbang) < 32:
		replikasi.tolak_terbatas("perangkat:gerbang-config", **info)
	if not hmac.compare_digest(gerbang.encode(), _header("X-BPT-Gerbang-Perangkat").encode("utf-8", "replace")):
		replikasi.tolak_terbatas("perangkat:gerbang", **info)


def normal_kode(teks) -> str | None:
	"""A typed code as stored (contract 2.1): upper case, spaces and `-` dropped, O -> 0, I and L -> 1; None unless
	it is then exactly 12 Crockford characters."""
	if not isinstance(teks, str) or len(teks) > KODE_MAKS:
		return None
	t = "".join(teks.split()).replace("-", "").upper().translate(_KETIK)
	return t if re.fullmatch(POLA_KODE, t) else None


def _hash_kode(normal: str) -> str:
	return hashlib.sha256(normal.encode()).hexdigest()


# ---------- the signer ----------


def _baca_ca():
	"""(intermediate key, intermediate certificate) from the bundle at `bpt_ca_perangkat`, or None: a non-string, a
	missing or non-regular file, one readable by group or others, no PKCS#8 key or fewer than two certificates, a key
	that is not the intermediate's. Read on every call: a replaced bundle takes effect at once."""
	from cryptography import x509
	from cryptography.hazmat.primitives import serialization

	jalur = replikasi.konfig("bpt_ca_perangkat")
	if not isinstance(jalur, str) or not jalur:
		return None
	try:
		with open(jalur, "rb") as f:
			st = os.fstat(f.fileno())
			if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077:
				return None
			isi = f.read(1_000_000).decode("ascii")
		blok = [(m.group(1), m.group(0).encode()) for m in _BLOK_PEM.finditer(isi)]
		kunci = [b for jenis, b in blok if jenis == "PRIVATE KEY"]
		sert = [b for jenis, b in blok if jenis == "CERTIFICATE"]
		if not kunci or len(sert) < 2:
			return None
		kunci = serialization.load_pem_private_key(kunci[0], None)
		turunan = x509.load_pem_x509_certificate(sert[0])
		spki = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
		if kunci.public_key().public_bytes(*spki) != turunan.public_key().public_bytes(*spki):
			return None
	except Exception:
		return None  # the reason is the operator's to find with the bundle in hand; the caller says 503
	return kunci, turunan


def _muat_ca():
	"""`_baca_ca` or BelumTersedia. Not for a device method once it holds a code or a CSR: a 503 exception makes Frappe
	snapshot every frame's locals into Error Log (app.handle_exception, status >= 500). Those load the CA first with
	`_baca_ca` and answer `_belum()`, then pass the CA on (`terbitkan(..., ca)`, `rantai(ca)`)."""
	ca = _baca_ca()
	if ca is None:
		frappe.throw(TEKS_BELUM, BelumTersedia)
	return ca


def ca_siap() -> bool:
	"""Whether activation can work here: mode sumber and a usable bundle (the Bengkel page warns otherwise)."""
	return replikasi.mode() == "sumber" and _baca_ca() is not None


def rantai(ca=None) -> str:
	"""The device intermediate's PEM: the `rantai` a PC presents after its leaf (never the root). `ca` as loaded by
	the caller (the same bundle that signed the leaf), else read now."""
	from cryptography.hazmat.primitives import serialization

	return (ca or _muat_ca())[1].public_bytes(serialization.Encoding.PEM).decode()


def cek_csr(pem):
	"""A PKCS#10 CSR whose signature verifies (proof of possession) on an EC P-256 or RSA 3072/4096 key; subject and
	extensions are ignored (the leaf gets its own). Too long or not a string: TEKS_PARAM; anything else: CsrTidakSah."""
	from cryptography import x509
	from cryptography.hazmat.primitives.asymmetric import ec, rsa

	if not isinstance(pem, str) or len(pem) > CSR_MAKS:
		frappe.throw(TEKS_PARAM, frappe.ValidationError)
	try:
		csr = x509.load_pem_x509_csr(pem.encode())
		kunci = csr.public_key()
		baik = csr.is_signature_valid and (
			(isinstance(kunci, ec.EllipticCurvePublicKey) and isinstance(kunci.curve, ec.SECP256R1))
			or (isinstance(kunci, rsa.RSAPublicKey) and kunci.key_size in RSA_BOLEH)
		)
	except Exception:
		baik = False
	if not baik:
		frappe.throw(TEKS_CSR, CsrTidakSah)
	return csr


def terbitkan(csr, nama: str, ca=None) -> tuple[str, datetime, str]:
	"""Sign the PC's leaf with the device intermediate (contract 1.2): CN = the row name, 90 days from now minus 5
	minutes, CA:FALSE and keyUsage digitalSignature (both critical), clientAuth, SKI and AKI (Python 3.13+ refuses a
	chain without AKI). Returns (leaf PEM, notAfter naive in the site's zone, sidik = SHA-256 hex of the DER)."""
	from zoneinfo import ZoneInfo

	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

	kunci_ca, turunan = ca or _muat_ca()
	kini = datetime.now(UTC).replace(microsecond=0)
	pk = csr.public_key()
	try:
		ski = turunan.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
		aki = x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski)
	except x509.ExtensionNotFound:
		aki = x509.AuthorityKeyIdentifier.from_issuer_public_key(turunan.public_key())
	leaf = (
		x509.CertificateBuilder()
		.subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nama)]))
		.issuer_name(turunan.subject)
		.public_key(pk)
		.serial_number(x509.random_serial_number())
		.not_valid_before(kini - timedelta(minutes=MENIT_MUNDUR))
		.not_valid_after(kini + timedelta(days=HARI_SERTIFIKAT))
		.add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
		.add_extension(
			x509.KeyUsage(
				digital_signature=True,
				content_commitment=False,
				key_encipherment=False,
				data_encipherment=False,
				key_agreement=False,
				key_cert_sign=False,
				crl_sign=False,
				encipher_only=False,
				decipher_only=False,
			),
			critical=True,
		)
		.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
		.add_extension(x509.SubjectKeyIdentifier.from_public_key(pk), critical=False)
		.add_extension(aki, critical=False)
		.sign(kunci_ca, hashes.SHA256())
	)
	sidik = hashlib.sha256(leaf.public_bytes(serialization.Encoding.DER)).hexdigest()
	zona = ZoneInfo(frappe.utils.get_system_timezone())
	sampai = leaf.not_valid_after_utc.astimezone(zona).replace(tzinfo=None)
	return leaf.public_bytes(serialization.Encoding.PEM).decode(), sampai, sidik


# ---------- Tambah PC and aktivasi ----------


def _lokasi_nonaktif(plant_floor: str | None, spbe: str | None) -> bool:
	"""Whether a PC's site is deactivated (`Plant Floor.bpt_nonaktif`): a PC BPT's own Plant Floor, a PC SPBE's through
	its gate row's `SPBE.plant_floor` (Abel 2026-12-07: Nonaktifkan on an SPBE stops its PCs too). A gate row with no
	site follows nothing (only Cabut stops its PC)."""
	if not plant_floor and spbe:
		plant_floor = frappe.db.get_value("SPBE", spbe, "plant_floor")
	return bool(plant_floor and frappe.db.get_value("Plant Floor", plant_floor, "bpt_nonaktif"))


@frappe.whitelist(methods=["POST"])
@akun._tertutup("perangkat:tambah")
def tambah(lokasi=None, jenis=None) -> dict:
	"""Our team adds a PC (cloud only, Administrator or a System Manager): a PC BPT on a bengkel (`lokasi` a Plant
	Floor), a PC SPBE on a SPBE (`lokasi` a SPBE name, stored in `spbe`, no Plant Floor; Phase 4 Task 1). A row Menunggu
	aktivasi with a fresh one-time code (12 Crockford characters from `secrets`, valid KODE_MENIT minutes, stored only
	as its SHA-256). The code is in this answer only, as `XXXX-XXXX-XXXX` and as a QR (base64 SVG) holding the same text."""
	from frappe.twofactor import get_qr_svg_code

	from bpt import bengkel

	aksi = "perangkat:tambah"
	oleh = bengkel._jaga(aksi)
	if not isinstance(jenis, str) or jenis not in JENIS:
		bengkel._salah_di("jenis", "Pilih jenis PC.")
	if jenis == "SPBE":
		if not (isinstance(lokasi, str) and len(lokasi) <= 140 and frappe.db.exists("SPBE", lokasi)):
			bengkel._salah_di("lokasi", "SPBE tidak ada.")
		lantai, spbe = None, frappe.db.get_value("SPBE", lokasi, "name")
		if _lokasi_nonaktif(None, spbe):  # a deactivated SPBE site gets no new PC, as a bengkel (`bengkel._lantai`)
			akun._tidak(aksi, spbe, "nonaktif")
	else:
		lantai, spbe = bengkel._lantai(lokasi, aksi).name, None
	normal = "".join(secrets.choice(ABJAD) for _ in range(KODE_PANJANG))
	sampai = now_datetime().replace(microsecond=0) + timedelta(minutes=KODE_MENIT)
	asal = frappe.flags.bpt_perangkat
	frappe.flags.bpt_perangkat = True
	try:
		doc = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"jenis": jenis,
				"plant_floor": lantai,
				"spbe": spbe,
				"status": STATUS[0],
				"kode_hash": _hash_kode(normal),
				"kode_berlaku_sampai": sampai,
			}
		).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_perangkat = asal
	kode = "-".join(normal[i : i + 4] for i in range(0, KODE_PANJANG, 4))
	audit(
		hasil="tambah",
		id=secrets.token_hex(8),
		ip=_header("X-BPT-IP")[:64],
		nama=doc.name,
		jenis=jenis,
		plant_floor=lantai,
		spbe=spbe,
		oleh=oleh,
	)
	kabar(doc.name)
	return {
		"nama": doc.name,
		"kode": kode,
		"qr": frappe.safe_decode(get_qr_svg_code(kode)),  # already base64 (frappe.twofactor)
		"berlaku_sampai": str(sampai),
	}


def _kunci_gagal(nama: str) -> str:
	return frappe.cache.make_key(f"bpt_perangkat_gagal:{nama}")


def _gagal(ip: str) -> None:
	"""Count a failed code for the address and the site: incrby first, then the window when the count is 1 or the key
	has no TTL, so a key never lives without one (an incrby-then-expire counter)."""
	for kunci, (_, detik) in ((_kunci_gagal("ip:" + ip), GAGAL_IP), (_kunci_gagal("situs"), GAGAL_SITUS)):
		if frappe.cache.incrby(kunci, 1) == 1 or frappe.cache.ttl(kunci) == -1:
			frappe.cache.expire(kunci, detik)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def aktivasi(kode=None, jenis=None, csr=None, versi_agen=None, **kwargs):
	"""An unactivated PC trades its one-time code and a CSR for its identity (contract 2): its account and API key,
	and a leaf signed by the device intermediate. Order: mode sumber (503), the gate header (403 `Ditolak`), the CA
	(503, so a broken bundle shows only behind the gate secret), a Guest session (403), the failure counters (429), the
	fields (417), the code (403 TEKS_KODE, counted), the CSR (400, not counted, the code kept), then one transaction
	and a commit. Untyped parameters, so Frappe's own type check never answers first.
	No answer here is 5xx by exception: Frappe snapshots every frame's locals (`kode`, `csr`) into Error Log for any
	status >= 500 (app.handle_exception). The 503 is a plain response (`_belum`), the CA is loaded once before the
	code is looked at and passed on, and any unexpected error is cut to a 417 (class name to the audit log only)."""
	_kosongkan_form()
	info = _info()
	baris = {
		"id": secrets.token_hex(8),
		"ip": info["ip"],
		"jenis": jenis if isinstance(jenis, str) and jenis in JENIS else None,
	}
	return _tanpa_galat(baris, _aktivasi, kode, jenis, csr, versi_agen, info, baris)


def _kosongkan_form() -> None:
	"""First in a device method, before any query: the code, the CSR or the readings live on in the bound arguments
	only. Frappe's deadlock and timeout paths store the request's form_dict in Error Log."""
	cmd = (getattr(frappe.local, "form_dict", None) or {}).get("cmd")
	frappe.local.form_dict = frappe._dict(cmd=cmd) if cmd else frappe._dict()


def _tanpa_galat(baris: dict, fungsi, *a):
	"""Run a device method's body; our refusals pass, any unexpected error is rolled back and cut to a 417 (its class
	name to the audit log only): a 500 would make Frappe snapshot the frames' locals (a code, a CSR) into Error Log.
	`baris` is the method's audit dict, which the body fills in (`nama`) once it knows the row."""
	try:
		return fungsi(*a)
	except frappe.ValidationError, frappe.PermissionError:
		raise
	except Exception as e:
		frappe.db.rollback()
		audit(hasil="galat", galat=type(e).__name__, **baris)
		frappe.throw(TEKS_GAGAL, frappe.ValidationError)


def _belum(baris: dict) -> None:
	"""503 TEKS_BELUM as a plain response, not an exception (no Error Log snapshot); nothing has been written. The
	audit line is throttled to one a minute (any caller behind the gate can loop it), in bpt.replikasi.log."""
	replikasi.audit_terbatas("perangkat-belum", "", hasil="tolak:belum", **baris)
	frappe.msgprint(TEKS_BELUM)
	frappe.local.response["http_status_code"] = 503


def _aktivasi(kode, jenis, csr, versi_agen, info: dict, baris: dict):
	ip = info["ip"]
	if replikasi.mode() != "sumber":
		return _belum(baris)
	_gerbang(info)
	ca = _baca_ca()
	if ca is None:
		return _belum(baris)
	if frappe.session.user != "Guest":
		# a token or a session riding the call (leak-hunter L2: an Administrator token plus a certificate)
		replikasi.tolak_terbatas("perangkat:sesi", **info)
	# a flood writes one line a minute, the held-back count in the next (bpt.replikasi.log); the site cap has its
	# own reason, so the moment it trips (every PC locked out) shows in the log
	if int(frappe.cache.get(_kunci_gagal("ip:" + ip)) or 0) >= GAGAL_IP[0]:
		replikasi.audit_terbatas("perangkat-batas", ip, hasil="tolak:batas", path=info["path"], **baris)
		frappe.throw(TEKS_BATAS, frappe.RateLimitExceededError)
	if int(frappe.cache.get(_kunci_gagal("situs")) or 0) >= GAGAL_SITUS[0]:
		replikasi.audit_terbatas("perangkat-batas-situs", "", hasil="tolak:batas-situs", path=info["path"], **baris)
		frappe.throw(TEKS_BATAS, frappe.RateLimitExceededError)
	if not (
		baris["jenis"]
		and isinstance(versi_agen, str)
		and re.fullmatch(POLA_VERSI, versi_agen)
		and isinstance(kode, str)
		and len(kode) <= KODE_MAKS
		and isinstance(csr, str)
		and len(csr) <= CSR_MAKS
	):
		# Guest-reachable: one line a minute site-wide, the IP in the line and the rest in `ditahan` (an
		# unthrottled line each, or one per address, let strangers from many IPs roll the audit log away,
		# leak-hunter 2.4a); not counted by `_gagal`, a parameter error guesses no code
		replikasi.audit_terbatas("perangkat-parameter", "", hasil="tolak:parameter", **baris)
		frappe.throw(TEKS_PARAM, frappe.ValidationError)

	normal = normal_kode(kode)
	hash_kode = normal and _hash_kode(normal)
	# found by the index, then locked by its primary key: a locking read on the kode_hash index takes next-key locks,
	# and two activations of one code deadlocked (the loser answered 417, not 403; tools/uji_perangkat.sh balapan).
	# This relies on `utils.relax_snapshot_isolation` (before_request): with innodb_snapshot_isolation on, the loser's
	# locking read of a row changed since its snapshot is error 1020, a 417, not the 403 below
	nama_pl = hash_kode and frappe.db.get_value(DOCTYPE, {"kode_hash": hash_kode}, "name")
	baris_pl = nama_pl and frappe.db.sql(
		"""select name, jenis, plant_floor, spbe, status, kode_hash, kode_berlaku_sampai from `tabPerangkat Lokasi`
		where name = %s for update""",
		nama_pl,
		as_dict=True,
	)
	pl = baris_pl[0] if baris_pl else None
	if (
		not pl
		or pl.kode_hash != hash_kode
		or pl.status != STATUS[0]
		or pl.jenis != jenis
		or not pl.kode_berlaku_sampai
		or pl.kode_berlaku_sampai <= now_datetime()
	):
		_gagal(ip)
		audit(hasil="tolak:kode", nama=pl.name if pl else None, **baris)
		frappe.throw(TEKS_KODE, frappe.PermissionError)
	if _lokasi_nonaktif(pl.plant_floor, pl.spbe):
		# a deactivated bengkel's or SPBE site's code (made before Nonaktifkan, leak-hunter 2.4a): the caller sees a bad code
		_gagal(ip)
		audit(hasil="tolak:nonaktif", nama=pl.name, **baris)
		frappe.throw(TEKS_KODE, frappe.PermissionError)
	baris["nama"] = pl.name  # from here every audit line, `galat` included, names the row
	try:
		permintaan = cek_csr(csr)
	except CsrTidakSah:
		audit(hasil="tolak:csr", **baris)
		raise
	jawab, email = _aktifkan(pl, jenis, permintaan, versi_agen, ca, baris)
	if jenis == "SPBE":
		from bpt.spbe import lupa_wajah

		lupa_wajah(pl.spbe)
	kabar(pl.name)
	frappe.db.commit()
	audit(hasil="ok", user=email, **baris)
	return jawab


def _aktifkan(pl, jenis: str, permintaan, versi_agen: str, ca, baris: dict) -> tuple[dict, str]:
	"""The identity part of `aktivasi`, after the code and the CSR passed: the account, the leaf, the row Aktif with
	its `sidik`, the code cleared; returns (the answer, the account's e-mail). No commit, no `ok` audit line (the
	caller's). Shared with the bench helper `_uji_massal`, so the bulk path cannot drift from the real one."""
	from zoneinfo import ZoneInfo

	from bpt import akun_pc

	frappe.db.savepoint("bpt_aktivasi_akun")
	try:
		if jenis == "SPBE":
			email, key, secret = siapkan_spbe(pl.spbe, pl.name)
		else:
			email, key, secret = akun_pc.siapkan_pc_bpt(pl.plant_floor, pl.name, rotasi=False)
	except frappe.ValidationError as e:
		# their texts name the BPT's state or an e-mail ("Plant Floor ... belum punya Kode BPT.", "<email> sudah
		# dipakai akun lain"): a Guest gets the generic 417, the reason only the audit line's class; the savepoint
		# keeps the code usable (the request's own rollback ends the rest)
		frappe.db.rollback(save_point="bpt_aktivasi_akun")
		frappe.local.message_log = []
		audit(hasil="galat", galat=type(e).__name__, sebab="akun", **baris)
		frappe.throw(TEKS_GAGAL, frappe.ValidationError)
	sertifikat, sampai, sidik = terbitkan(permintaan, pl.name, ca)
	# Perangkat Lokasi is not replicated (skema): a direct write needs no change log, and runs no controller
	frappe.db.set_value(
		DOCTYPE,
		pl.name,
		{
			"user": email,
			"sidik": sidik,
			"sertifikat_sampai": sampai,
			"versi_agen": versi_agen,
			"kode_hash": "",
			"kode_berlaku_sampai": None,
			"status": "Aktif",
		},
	)
	# the answer is built before the commit: nothing that can fail runs after it but the audit line
	zona = ZoneInfo(frappe.utils.get_system_timezone())
	jawab = {
		"api_key": key,
		"api_secret": secret,
		"sertifikat": sertifikat,
		"rantai": rantai(ca),
		"nama": pl.name,
		"jenis": jenis,
		"sertifikat_sampai": sampai.replace(tzinfo=zona).isoformat(timespec="seconds"),
	}
	if jenis == "SPBE":
		# the PC SPBE's installer builds its Site from this (Abel 2026-12-14): the technician types only the lanes
		kode, nama_spbe = frappe.db.get_value("SPBE", pl.spbe, ["kode", "nama_spbe"])
		jawab["spbe"] = {"kode": kode, "nama": nama_spbe or kode}
	return jawab, email


def siapkan_spbe(spbe: str, nama: str) -> tuple[str, str, str]:
	"""A PC SPBE's account (Phase 4 Task 1), made by `aktivasi`: a Website User `spbe-<SPBE kode>-<nama>@pc-spbe.invalid`
	(the slugs of `akun_pc._slug`, at most `akun_pc.EMAIL_MAKS`) with exactly the role PERAN_SPBE, no Plant Floor
	(`bpt_mesin_bpt` empty), no password; returns (email, key, secret). Create only: an existing e-mail is refused.
	No file, no commit (the caller owns the transaction), never whitelisted. The user-making part is
	`akun_pc._buat_akun`, shared with `akun_pc.siapkan_pc_bpt`."""
	from bpt import akun_pc

	if replikasi.mode() not in akun_pc.MODE_PC:
		frappe.throw("Akun PC SPBE hanya untuk bpt_mode tunggal atau sumber.", frappe.ValidationError)
	kode = isinstance(spbe, str) and frappe.db.get_value("SPBE", spbe, "kode")
	if not kode or not akun_pc._slug(kode):
		frappe.throw("SPBE tidak ada atau belum punya kode.", frappe.ValidationError)
	if not akun_pc._slug(nama):
		frappe.throw("Nama PC kosong: pakai huruf, angka atau tanda minus.", frappe.ValidationError)
	email = akun_pc._email(kode, nama, "spbe")
	return akun_pc._buat_akun(email, f"PC SPBE {kode} {akun_pc._slug(nama)}", PERAN_SPBE, False, None)


# ---------- the device check, lapor, perpanjang, cabut ----------


def jaga(jenis: str | None = None) -> frappe._dict:
	"""The device check (contract 1.4 step 3), first in every device method after the token gate: the gate secret
	again (`_gerbang`: mode sumber, `X-BPT-Gerbang-Perangkat`; leak-hunter L1, so no method leans on the cached hook),
	the caller's own row by its `user` (an Administrator token with a PC's certificate finds none: L2), status Aktif,
	the kind when given, the BPT not deactivated, then the certificate: the current `sidik`, or `sidik_lama` while
	`sidik_lama_sampai` is ahead (`lama`). The first call with the current sidik clears `sidik_lama`. Refusals
	`perangkat:<alasan>` through `replikasi.tolak_terbatas` ("Ditolak. ID")."""
	info = _info()
	_gerbang(info)
	pc = frappe.db.get_value(
		DOCTYPE,
		{"user": info["user"]},
		[
			*("name", "user", "jenis", "plant_floor", "spbe", "status"),
			*("sidik", "sidik_lama", "sidik_lama_sampai", "sertifikat_sampai"),
		],
		as_dict=True,
	)
	if not pc:
		replikasi.tolak_terbatas("perangkat:tidak-ada", **info)
	if pc.status != "Aktif":
		replikasi.tolak_terbatas("perangkat:status", **info)
	if jenis is not None and pc.jenis != jenis:
		replikasi.tolak_terbatas("perangkat:jenis", **info)
	# a SPBE PC has no Plant Floor (Phase 4 Task 1): its SPBE's site (`SPBE.plant_floor`) is the one deactivated
	if _lokasi_nonaktif(pc.plant_floor, pc.spbe):
		replikasi.tolak_terbatas("perangkat:nonaktif", **info)
	s = perangkat_gerbang.sidik()  # through the module: the checks swap it (`_sidik_uji`)
	sama = lambda a: bool(s and a) and hmac.compare_digest(s.encode(), a.encode())  # noqa: E731
	if sama(pc.sidik):
		lama = False
		# no row lock: only a caller holding both leaves (the PC itself, mid-renewal) could race this clear
		if pc.sidik_lama:
			frappe.db.set_value(
				DOCTYPE, pc.name, {"sidik_lama": "", "sidik_lama_sampai": None}, update_modified=False
			)
	elif sama(pc.sidik_lama) and pc.sidik_lama_sampai and pc.sidik_lama_sampai > now_datetime():
		lama = True
	else:
		replikasi.tolak_terbatas("perangkat:sidik", **info)
	return frappe._dict(
		nama=pc.name,
		user=pc.user,
		jenis=pc.jenis,
		plant_floor=pc.plant_floor,
		spbe=pc.spbe,
		lama=lama,
		sidik=pc.sidik,
		sertifikat_sampai=pc.sertifikat_sampai,
	)


def _batas(kunci: str, n: int, detik: int, info: dict) -> None:
	"""A per-account call counter (contract 1.6): incrby first, then the window when the count is 1 or the key has no
	TTL (an incrby-then-expire counter); over `n` a 429 "Ditolak. ID", its audit line throttled."""
	k = frappe.cache.make_key(f"bpt_perangkat_batas:{kunci}")
	jumlah = frappe.cache.incrby(k, 1)
	if jumlah == 1 or frappe.cache.ttl(k) == -1:
		frappe.cache.expire(k, detik)
	if jumlah > n:
		id = secrets.token_hex(8)
		replikasi.audit_terbatas(
			f"perangkat-batas:{kunci.split(':')[0]}", info["user"], hasil="tolak:perangkat:batas", id=id, **info
		)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)


def _perlu_perpanjang(pc) -> bool:
	return pc.lama or not pc.sertifikat_sampai or (
		now_datetime() >= pc.sertifikat_sampai - timedelta(days=HARI_PERPANJANG)
	)


def _waktu_iso(teks) -> datetime | None:
	"""An ISO time with a zone as a naive datetime in the site's zone; None for anything else."""
	from zoneinfo import ZoneInfo

	if not isinstance(teks, str) or len(teks) > WAKTU_MAKS:
		return None
	try:
		t = datetime.fromisoformat(teks)
	except ValueError:
		return None
	if t.tzinfo is None:
		return None
	return t.astimezone(ZoneInfo(frappe.utils.get_system_timezone())).replace(tzinfo=None)


@frappe.whitelist(methods=["POST"])
def lapor(antrian=None, tertua=None, versi_agen=None, karantina=None, versi_app=None, pembaruan=None, **kwargs):
	"""The PC's heartbeat, every 60 s (contract 4): what waits on it (`antrian`, the oldest item `tertua`, `karantina`)
	and its agent version, stored on its row. Answer `{perpanjang, waktu_server}`: whether to renew now, and the
	cloud's clock (ISO with milliseconds and the site's offset) for the agent's skew check. Untyped parameters.
	Update addendum (`2026-12-16-kontrak-pembaruan-v1.md` 2): optional `versi_app` and `pembaruan` (the last result,
	`pemicu` included); a PC of a kind with releases (`rilis.JENIS_PRODUK`) also gets `pembaruan` back (null: no
	target). Old agents send neither and read only their own keys."""
	_kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": _info()["ip"]}
	return _tanpa_galat(baris, _lapor, antrian, tertua, versi_agen, karantina, baris, versi_app, pembaruan)


def _lapor(antrian, tertua, versi_agen, karantina, baris: dict, versi_app=None, pembaruan=None) -> dict:
	from zoneinfo import ZoneInfo

	from bpt import rilis

	pc = jaga()
	baris.update(nama=pc.nama, jenis=pc.jenis)
	_batas(f"lapor:{pc.user}", *BATAS_LAPOR, _info())
	waktu = _waktu_iso(tertua)
	tambahan = rilis.periksa_lapor(versi_app, pembaruan)
	if not (
		all(type(x) is int and 0 <= x <= ANGKA_MAKS for x in (antrian, karantina))
		and (tertua is None or waktu)
		and isinstance(versi_agen, str)
		and re.fullmatch(POLA_VERSI, versi_agen)
		and tambahan
	):
		audit(hasil="tolak:parameter", **baris)
		frappe.throw(TEKS_PARAM, frappe.ValidationError)
	# `karantina_dialarm` is the high-water mark `alarm` writes: it follows a drain down (min), so the next
	# quarantine above the new count alarms again. The row lock orders this with `alarm`'s write, which is one
	# UPDATE taking least(current karantina, its snapshot), so neither side stores a stale high mark
	lama = frappe.db.get_value(
		DOCTYPE,
		pc.nama,
		[
			*("karantina_dialarm", "pembaruan_id", "pembaruan_hasil", "pembaruan_pesan", "pembaruan_sekarang"),
			*("versi_tujuan", "update_otomatis"),
		],
		as_dict=True,
		for_update=True,
	)
	nilai = {
		"terakhir_lapor": now_datetime(),
		"antrian": antrian,
		"tertua": waktu,
		"karantina": karantina,
		"karantina_dialarm": min(lama.karantina_dialarm or 0, karantina),
		"versi_agen": versi_agen,
	}
	if tambahan[0]:  # an agent without the addendum sends none: keep what was stored
		nilai["versi_app"] = tambahan[0]
	pembaruan_jawab = rilis.terima_lapor(pc, lama, tambahan[1], nilai)
	frappe.db.set_value(DOCTYPE, pc.nama, nilai, update_modified=False)
	kabar(pc.nama)
	zona = ZoneInfo(frappe.utils.get_system_timezone())
	jawab = {
		"perpanjang": _perlu_perpanjang(pc),
		"waktu_server": datetime.now(zona).isoformat(timespec="milliseconds"),
	}
	if pc.jenis in rilis.JENIS_PRODUK:
		jawab["pembaruan"] = pembaruan_jawab
	if pc.jenis == "BPT" and pc.plant_floor:
		from bpt import retest

		# the BPT's own station numbers, role keys and types (jalur retest plan A5): the PC numbers a trail by them
		jawab["tata"] = retest.tata_pc(pc.plant_floor)
	return jawab


@frappe.whitelist(methods=["POST"])
def perpanjang(csr=None, **kwargs):
	"""A new leaf for a new key (contract 3): in the last HARI_PERPANJANG days of the current leaf, or any time from
	the previous leaf while `sidik_lama` is valid (its answer was lost). The current sidik moves to `sidik_lama` for
	HARI_SIDIK_LAMA days; a renewal from `sidik_lama` keeps it and drops the leaf it replaced. Same no-5xx rule as
	`aktivasi`: the CA loaded once (after the device check), a plain 503 when it is not ready, the answer built
	before the commit."""
	_kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": _info()["ip"]}
	return _tanpa_galat(baris, _perpanjang, csr, baris)


def _perpanjang(csr, baris: dict):
	from zoneinfo import ZoneInfo

	pc = jaga()
	baris.update(nama=pc.nama, jenis=pc.jenis)
	ca = _baca_ca()
	if ca is None:
		return _belum(baris)
	_batas(f"perpanjang:{pc.user}", *BATAS_PERPANJANG, _info())
	if not _perlu_perpanjang(pc):
		audit(hasil="tolak:dini", **baris)
		frappe.throw(TEKS_DINI, BelumWaktunya)
	try:
		permintaan = cek_csr(csr)
	except CsrTidakSah:
		audit(hasil="tolak:csr", **baris)
		raise
	sertifikat, sampai, sidik = terbitkan(permintaan, pc.nama, ca)
	nilai = {"sidik": sidik, "sertifikat_sampai": sampai}
	# row-locked: a parallel renewal that already moved the sidik makes this one a renewal from sidik_lama
	sekarang = frappe.db.get_value(DOCTYPE, pc.nama, "sidik", for_update=True)
	if not pc.lama and sekarang == pc.sidik:
		nilai.update(sidik_lama=pc.sidik, sidik_lama_sampai=now_datetime() + timedelta(days=HARI_SIDIK_LAMA))
	frappe.db.set_value(DOCTYPE, pc.nama, nilai, update_modified=False)
	kabar(pc.nama)
	zona = ZoneInfo(frappe.utils.get_system_timezone())
	jawab = {
		"sertifikat": sertifikat,
		"rantai": rantai(ca),
		"sertifikat_sampai": sampai.replace(tzinfo=zona).isoformat(timespec="seconds"),
	}
	frappe.db.commit()
	audit(hasil="perpanjang", lama=pc.lama, **baris)
	return jawab


@frappe.whitelist(methods=["POST"])
def unduh(versi=None, **kwargs):
	"""The bundle of this PC's effective target (update contract 4): the device check, 10 calls an hour per account
	(429), `versi` by POLA_VERSI (417), it must be this PC's effective target (`rilis.tujuan`: its own or the default,
	Siap, its product and kind) else 409 TEKS_BUKAN_TUJUAN, the stored file else a plain 503 TEKS_BERKAS_BELUM. The
	answer is the file itself (`rilis.kirim_berkas`): 200, or 206 for a `Range: bytes=<start>-` request."""
	_kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": _info()["ip"]}
	return _tanpa_galat(baris, _unduh, versi, baris)


def _unduh(versi, baris: dict):
	from bpt import rilis

	pc = jaga()
	baris.update(nama=pc.nama, jenis=pc.jenis)
	_batas(f"unduh:{pc.user}", *BATAS_UNDUH, _info())
	if not (isinstance(versi, str) and re.fullmatch(POLA_VERSI, versi)):
		audit(hasil="tolak:parameter", **baris)
		frappe.throw(TEKS_PARAM, frappe.ValidationError)
	sendiri = frappe.db.get_value(DOCTYPE, pc.nama, "versi_tujuan")
	r = rilis.tujuan({"jenis": pc.jenis, "versi_tujuan": sendiri})
	if not r or r.versi != versi:
		audit(hasil="tolak:bukan-tujuan", versi=versi, **baris)
		frappe.throw(TEKS_BUKAN_TUJUAN, BelumWaktunya)  # 409
	if not (r.berkas and os.path.exists(rilis.jalur_berkas(r.sha256))):
		replikasi.audit_terbatas("perangkat-berkas-belum", pc.user, hasil="tolak:berkas-belum", **baris)
		frappe.local.response["http_status_code"] = 503
		frappe.msgprint(TEKS_BERKAS_BELUM)
		return None
	audit(hasil="unduh", versi=versi, rentang=_header("Range")[:40], **baris)
	return rilis.kirim_berkas(r)


@frappe.whitelist(methods=["POST"])
@akun._tertutup("perangkat:cabut")
def cabut(nama=None) -> None:
	"""Our team revokes a PC (cloud only, Administrator or a System Manager; the Bengkel page): the row Dicabut and its
	code cleared (a waiting row's code dies too), its account disabled with a new random key and secret (never
	returned) and its `bpt_nonaktif_bengkel` mark cleared (`bengkel.aktifkan(1)` must not turn it back on), its
	sessions ended. Every device method then refuses it (`jaga`: `perangkat:status`) even with a
	still-valid certificate. A row already Dicabut is left as it is. nginx's CRL is the permanent cut at TLS."""
	from frappe.sessions import clear_sessions

	from bpt import bengkel

	_kosongkan_form()
	aksi = "perangkat:cabut"
	target = nama if isinstance(nama, str) else ""
	oleh = bengkel._jaga(aksi, target)
	pc = (
		target
		and len(target) <= 140
		and frappe.db.get_value(DOCTYPE, target, ["name", "status", "user", "jenis"], as_dict=True, for_update=True)
	)
	if not pc:
		akun._tidak(aksi, target, "tidak-ada")
	if pc.status == "Dicabut":
		return None
	frappe.db.set_value(DOCTYPE, pc.name, {"status": "Dicabut", "kode_hash": "", "kode_berlaku_sampai": None})
	if pc.user and frappe.db.exists("User", pc.user):
		with bengkel._TanpaLogout():
			u = frappe.get_doc("User", pc.user)
			u.enabled = 0
			u.bpt_nonaktif_bengkel = 0  # a later aktifkan(1) brings back only marked accounts (leak-hunter 2.4a)
			u.api_key = secrets.token_hex(16)
			u.api_secret = secrets.token_hex(32)
			u.save(ignore_permissions=True)
		clear_sessions(user=pc.user, force=True)
	audit(
		hasil="cabut",
		id=secrets.token_hex(8),
		ip=_header("X-BPT-IP")[:64],
		nama=pc.name,
		user=pc.user,
		jenis=pc.jenis,
		oleh=oleh,
		status_lama=pc.status,
	)
	kabar(pc.name)
	return None


HARI_HIDUP = 1  # a PC that reported this recently is a working gate: Cabut it before deleting


def tolak_hidup(pc) -> None:
	"""Refuse deleting a PC (its row, name and state) that still works."""
	# locked: a report or an activation committed since the row was read counts; one that never reported counts from its
	# activation (`modified`)
	kini = frappe.db.get_value(DOCTYPE, pc.name, ["status", "terakhir_lapor", "modified"], as_dict=True, for_update=True) or pc
	if kini.status == "Aktif" and (kini.terakhir_lapor or kini.modified) > add_to_date(now_datetime(), days=-HARI_HIDUP):
		frappe.throw(f"{pc.name} masih aktif melapor. Cabut dulu di halaman Lokasi, baru hapus.")


def hapus_ikutan(pc) -> None:
	"""PerangkatLokasi.on_trash (Desk's Hapus, `hapus.spbe`): refuse a working PC, then delete its update history, whose
	links would block the delete. The account goes in after_delete (`hapus_akun`)."""
	tolak_hidup(pc)
	for n in frappe.get_all("Riwayat Pembaruan PC", {"perangkat": pc.name}, pluck="name"):
		frappe.delete_doc("Riwayat Pembaruan PC", n, ignore_permissions=True, flags={"bpt_riwayat": True})


def hapus_akun(pc) -> None:
	"""PerangkatLokasi.after_delete: the PC's account goes too, so its token dies, and a later PC that gets the same
	number (Frappe reuses the last one) can make its account again."""
	from bpt import bengkel

	peran = akun.peran_user(pc.user) if pc.user and frappe.db.exists("User", pc.user) else set()
	if peran and peran <= set(METODE_PERAN):
		akun._akhiri_sesi([pc.user])  # not frappe.sessions.clear_sessions: its delete_session commits mid-request
		with bengkel._TanpaLogout():
			frappe.delete_doc("User", pc.user, ignore_permissions=True, force=True, delete_permanently=True)
	baris = {"nama": pc.name, "user": pc.user, "jenis": pc.jenis, "oleh": frappe.session.user, "status_lama": pc.status}
	frappe.db.after_commit.add(lambda: audit(hasil="hapus", id=secrets.token_hex(8), **baris))  # a refusal may still follow
	kabar(pc.name)


# Alarm (Task 2.3b): every 5 minutes the cloud tells the System Managers about a PC that went quiet or piles up
MENIT_BASI = 5  # an Aktif PC silent this long (its last `lapor`, else its row's `modified`) is stale
ANTRIAN_MAKS = 1000  # a queue longer than this
HARI_TERTUA = 3  # an oldest queued item older than this
DETIK_ALARM = 3600  # one alarm per PC per hour (Redis `bpt_perangkat_alarm:<nama>`); karantina rises alarm once
# a mass outage (an ISP, a power cut) must not flood the bell: above ALARM_RINGKAS PCs alarming in one run, one
# summary log per admin (counts per reason, the first ALARM_NAMA names), the per-PC hour keys set as usual
ALARM_RINGKAS = 20
ALARM_NAMA = 10
# the summary has no single row: without a link the bell's get_item_link opens the log's own name as a Perangkat
# Lokasi form ("not found"); `link` comes first there
ALARM_LINK = "/desk/perangkat-lokasi?status=Aktif"
SQL_ALARM = """
	select p.name, p.jenis, p.karantina, f.bpt_kode, s.kode as kode_spbe,
		coalesce(p.terakhir_lapor, p.modified) < %(basi)s as basi,
		p.antrian > %(antrian)s as antrian,
		p.karantina > p.karantina_dialarm as karantina_naik,
		p.tertua < %(tua)s as tua,
		coalesce(p.pembaruan_hasil = 'gagal', 0) as pembaruan_gagal
	from `tabPerangkat Lokasi` p left join `tabPlant Floor` f on f.name = p.plant_floor
		left join `tabSPBE` s on s.name = p.spbe
	where p.status = 'Aktif' and (
		coalesce(p.terakhir_lapor, p.modified) < %(basi)s or p.antrian > %(antrian)s
		or p.karantina > p.karantina_dialarm or p.tertua < %(tua)s or p.pembaruan_hasil = 'gagal')
	order by p.name
"""
# the reason codes in the order a subject lists them, each the row key above that sets it; `pembaruan-gagal`: the
# PC's own rollback failed (update contract 3.2), the lanes stay held until the hold's TTL; it alarms every hour
# until a later result replaces it
ALASAN = (
	("lapor-basi", "basi"), ("antrian", "antrian"), ("karantina", "karantina_naik"), ("antrian-tua", "tua"),
	("pembaruan-gagal", "pembaruan_gagal"),
)


def alarm() -> int:
	"""Scheduler, every 5 minutes (cloud only, else 0): a Notification Log per System Manager for each Aktif PC that
	is stale, has a long or old queue, or has quarantined more items than were alarmed before. One alarm per PC and
	hour (a Redis key set with nx: only the winner of a race writes; a failed run deletes the keys it set);
	`karantina_dialarm` is raised to `karantina` here and lowered with it by `lapor`, so a quarantine alarms once per
	rise, also after a drain. More than ALARM_RINGKAS PCs alarming in one run get one summary log per admin instead
	(counts per reason, the first ALARM_NAMA names), their hour keys set all the same, so a mass outage is one bell
	entry an hour, not hundreds. Returns the logs written; never raises: an error is rolled back and audited
	`alarm:galat` with its class name. `blokir` keeps Notification Log on the bell; a System Manager without Desk
	access still sees the state on the Bengkel page."""
	if replikasi.mode() != "sumber":
		return 0
	dipasang = []  # the hour keys this run set: a rolled-back run must not leave its PCs silent for an hour
	try:
		n = now_datetime()
		baris = frappe.db.sql(
			SQL_ALARM,
			{"basi": n - timedelta(minutes=MENIT_BASI), "antrian": ANTRIAN_MAKS, "tua": n - timedelta(days=HARI_TERTUA)},
			as_dict=True,
		)
		if not baris:
			return 0
		# the System Managers' own Has Role rows (never the cached roles), and Administrator once
		tujuan = set(
			frappe.db.sql_list(
				"select u.name from tabUser u join `tabHas Role` h on h.parent = u.name and h.parenttype = 'User'"
				" where h.role = 'System Manager' and u.enabled = 1"
			)
		) | {"Administrator"}
		pemenang = []
		for p in baris:
			kunci = frappe.cache.make_key(f"bpt_perangkat_alarm:{p.name}")
			if not frappe.cache.set(kunci, 1, ex=DETIK_ALARM, nx=True):
				continue
			dipasang.append(kunci)
			pemenang.append(p)
		if len(pemenang) > ALARM_RINGKAS:
			# no document_name: the log opens no single row; the names are in the subject
			nama = [p.name for p in pemenang]
			jumlah = {kode: sum(1 for p in pemenang if p[kolom]) for kode, kolom in ALASAN}
			hitung = ", ".join(f"{kode} {j}" for kode, j in jumlah.items() if j)
			lain = f" (+{len(nama) - ALARM_NAMA} lainnya)" if len(nama) > ALARM_NAMA else ""
			judul = f"{len(nama)} PC bermasalah: {hitung}. {', '.join(nama[:ALARM_NAMA])}{lain}"
			pesan = [(None, judul, ALARM_LINK)]
		else:
			pesan = [
				(
					p.name,
					f"PC {p.name} ({p.jenis}, {p.bpt_kode or p.kode_spbe or '-'}): "
					+ ", ".join(kode for kode, kolom in ALASAN if p[kolom]),
					None,
				)
				for p in pemenang
			]
		ditulis = 0
		for nama_pc, judul, link in pesan:
			for user in sorted(tujuan):
				frappe.get_doc(
					{
						"doctype": "Notification Log",
						"for_user": user,
						"type": "Alert",
						"document_type": DOCTYPE,
						"document_name": nama_pc,
						"subject": judul,
						"link": link,
					}
				).insert(ignore_permissions=True)
				ditulis += 1
		for p in pemenang:
			if p.karantina_naik:
				# one locking statement against the row as it is now: a lapor drain after the snapshot above must
				# not be overwritten by the stale count (least: a rise since then still alarms next run)
				frappe.db.sql(
					"update `tabPerangkat Lokasi` set karantina_dialarm = least(karantina, %s) where name = %s",
					(p.karantina, p.name),
				)
		return ditulis
	except Exception as e:
		frappe.db.rollback()
		try:
			if dipasang:
				frappe.cache.delete(*dipasang)
		except Exception:
			pass  # Redis down too: the hour keys expire by themselves; alarm() never raises
		audit(hasil="alarm:galat", galat=type(e).__name__)
		return 0


def _check() -> str:
	"""The DocType, its role and its fence, as the code expects them. Read only, except the fence part, which
	inserts one row and rolls back. Run: bench --site bpt.localhost execute bpt.perangkat._check"""
	from frappe.utils import cint

	from bpt.replikasi import skema

	perbaiki = "run bench --site bpt.localhost migrate"
	assert (JENIS, STATUS, PERAN_SPBE) == (
		{"BPT": "PC BPT", "SPBE": "Gate SPBE"},
		("Menunggu aktivasi", "Aktif", "Dicabut"),
		"Gate SPBE",
	), "perangkat.JENIS, STATUS or PERAN_SPBE changed: the contract and the agent mirror them"

	# meta
	assert frappe.db.exists("DocType", DOCTYPE), f"no DocType {DOCTYPE}: {perbaiki}"
	meta = frappe.get_meta(DOCTYPE)
	assert meta.autoname == "PL-.#####", f"autoname {meta.autoname!r}: {perbaiki}"
	assert not cint(meta.issingle) and not cint(meta.istable), f"{DOCTYPE} is single or a table"
	assert cint(meta.in_create) == 1, f"{DOCTYPE} must be in_create (no New button): {perbaiki}"

	# fields: exactly these, in this order, every data field no_copy
	data = [f for f in meta.fields if f.fieldtype not in ("Section Break", "Column Break")]
	assert [f.fieldname for f in data] == list(_BIDANG), (
		f"fields {[f.fieldname for f in data]}: {perbaiki}"
	)
	for f in data:
		jenis, atribut = _BIDANG[f.fieldname]
		assert f.fieldtype == jenis, f"{f.fieldname} is {f.fieldtype}, want {jenis}: {perbaiki}"
		assert cint(f.no_copy) == 1, f"{f.fieldname} must be no_copy: {perbaiki}"
		for kunci, nilai in atribut.items():
			sekarang = cint(f.get(kunci)) if isinstance(nilai, int) else f.get(kunci)
			assert sekarang == nilai, f"{f.fieldname}.{kunci} is {sekarang!r}, want {nilai!r}: {perbaiki}"

	# permissions: one row, System Manager reads, nothing else
	izin = frappe.get_all("DocPerm", filters={"parent": DOCTYPE}, fields=["*"])
	assert len(izin) == 1 and izin[0].role == "System Manager" and cint(izin[0].read) == 1, (
		f"DocPerm rows {[(i.role, i.read) for i in izin]}: {perbaiki}"
	)
	assert cint(izin[0].get("delete")) == 1 and all(cint(izin[0].get(h)) == 0 for h in _HAK if h != "delete"), (
		f"System Manager has other rights than read and delete: {perbaiki}"
	)
	assert not frappe.get_all("Custom DocPerm", filters={"parent": DOCTYPE}), f"a Custom DocPerm on {DOCTYPE}"

	# not sent: skema is the only fence between a record and the wire
	assert DOCTYPE not in skema.REPLIKA and DOCTYPE not in skema.ANAK, f"{DOCTYPE} is in skema"
	try:
		skema.kolom(DOCTYPE)
	except frappe.ValidationError:
		pass
	else:
		raise AssertionError(f"skema.kolom({DOCTYPE!r}) must refuse an unlisted DocType")

	# the role
	peran = frappe.db.get_value("Role", PERAN_SPBE, ["desk_access", "two_factor_auth"], as_dict=True)
	assert peran, f"no Role {PERAN_SPBE}: {perbaiki}"
	assert cint(peran.desk_access) == 0 and cint(peran.two_factor_auth) == 0, f"Role {PERAN_SPBE}: {peran}"

	# the fence: nothing saves a row without the flag, Administrator included, and a working PC is never deleted
	pf = frappe.db.get_value("Plant Floor", {}, "name")
	assert pf, "no Plant Floor: run bpt.setup.seed_demo first"
	asal = frappe.flags.bpt_perangkat
	try:
		frappe.flags.bpt_perangkat = None
		doc = frappe.get_doc({"doctype": DOCTYPE, "jenis": "BPT", "plant_floor": pf})
		_harus_ditolak(lambda: doc.insert(ignore_permissions=True), "insert")
		frappe.flags.bpt_perangkat = True
		doc = frappe.get_doc({"doctype": DOCTYPE, "jenis": "BPT", "plant_floor": pf}).insert(
			ignore_permissions=True
		)
		frappe.flags.bpt_perangkat = None
		doc.status = "Aktif"
		_harus_ditolak(doc.save, "save")
		frappe.db.set_value(DOCTYPE, doc.name, {"status": "Aktif", "terakhir_lapor": now_datetime()})
		try:
			frappe.delete_doc(DOCTYPE, doc.name, ignore_permissions=True)
			raise AssertionError("a working PC was deleted")
		except frappe.ValidationError:
			frappe.clear_messages()
		assert frappe.db.exists(DOCTYPE, doc.name), "a refused delete removed the row"
	finally:
		frappe.flags.bpt_perangkat = asal
		frappe.db.rollback()
	return "ok"


IP_UJI = "203.0.113.9"  # the X-BPT-IP of the checks' fake requests (TEST-NET-3)


@contextmanager
def _gerbang_uji(nilai, ip: str = IP_UJI):
	"""For checks: a fake request carrying `X-BPT-Gerbang-Perangkat` = `nilai` (left out when None) and `X-BPT-IP`, as
	nginx's device block would send them; the request in place before comes back afterwards."""
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	kepala = {"X-BPT-IP": ip}
	if nilai is not None:
		kepala["X-BPT-Gerbang-Perangkat"] = nilai
	asli = getattr(frappe.local, "request", None)
	ip_asli = getattr(frappe.local, "request_ip", None)
	frappe.local.request = Request(
		EnvironBuilder(path="/api/method/bpt.perangkat.aktivasi", method="POST", headers=kepala).get_environ()
	)
	frappe.local.request_ip = ip
	try:
		yield
	finally:
		frappe.local.request = asli
		frappe.local.request_ip = ip_asli


@contextmanager
def _tanpa_commit():
	"""For checks: `frappe.db.commit` a no-op inside, so a rollback undoes all."""
	asli = frappe.db.commit
	frappe.db.commit = lambda *a, **k: None
	try:
		yield
	finally:
		frappe.db.commit = asli


def _ca_uji(folder: str) -> str:
	"""For checks: a throwaway root and device intermediate (EC P-256) in Phase 1's bundle format (PKCS#8
	intermediate key, intermediate certificate, root certificate; 0600) under `folder`; returns the bundle's path.
	Also writes `root.crt`."""
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import ec
	from cryptography.x509.oid import NameOID

	kini = datetime.now(UTC)
	ku = x509.KeyUsage(
		digital_signature=False,
		content_commitment=False,
		key_encipherment=False,
		data_encipherment=False,
		key_agreement=False,
		key_cert_sign=True,
		crl_sign=True,
		encipher_only=False,
		decipher_only=False,
	)

	def buat(cn, kunci, penerbit, kunci_penerbit, panjang):
		b = (
			x509.CertificateBuilder()
			.subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
			.issuer_name(penerbit.subject if penerbit else x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
			.public_key(kunci.public_key())
			.serial_number(x509.random_serial_number())
			.not_valid_before(kini - timedelta(hours=1))
			.not_valid_after(kini + timedelta(days=30))
			.add_extension(x509.BasicConstraints(ca=True, path_length=panjang), critical=True)
			.add_extension(ku, critical=True)
			.add_extension(x509.SubjectKeyIdentifier.from_public_key(kunci.public_key()), critical=False)
		)
		if penerbit:
			ski = penerbit.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
			b = b.add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski), critical=False)
		return b.sign(kunci_penerbit, hashes.SHA256())

	k_akar, k_turunan = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
	akar = buat("Uji Akar Perangkat", k_akar, None, k_akar, 1)
	turunan = buat("Uji Turunan Perangkat", k_turunan, akar, k_akar, 0)
	pem = serialization.Encoding.PEM
	isi = (
		k_turunan.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
		+ turunan.public_bytes(pem)
		+ akar.public_bytes(pem)
	)
	jalur = os.path.join(folder, "bpt_ca_perangkat.pem")
	fd = os.open(jalur, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
	with os.fdopen(fd, "wb") as f:
		f.write(isi)
	with open(os.path.join(folder, "root.crt"), "wb") as f:
		f.write(akar.public_bytes(pem))
	return jalur


def _csr_uji(jenis: str = "ec", rusak: bool = False) -> tuple:
	"""For checks: a fresh key and its CSR as PEM. `jenis` ec (P-256), rsa1024 or rsa3072; `rusak` flips a byte of the
	signature (the CSR still parses, its proof of possession fails)."""
	import textwrap

	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import ec, rsa
	from cryptography.x509.oid import NameOID

	if jenis == "ec":
		kunci = ec.generate_private_key(ec.SECP256R1())
	else:
		kunci = rsa.generate_private_key(public_exponent=65537, key_size={"rsa1024": 1024, "rsa3072": 3072}[jenis])
	csr = (
		x509.CertificateSigningRequestBuilder()
		.subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "uji-perangkat")]))
		.sign(kunci, hashes.SHA256())
	)
	der = bytearray(csr.public_bytes(serialization.Encoding.DER))
	if rusak:
		der[-1] ^= 0x01
	badan = "\n".join(textwrap.wrap(base64.b64encode(bytes(der)).decode(), 64))
	return kunci, f"-----BEGIN CERTIFICATE REQUEST-----\n{badan}\n-----END CERTIFICATE REQUEST-----\n"


def _harus(fungsi, kelas, teks: str | None = None):
	"""Run `fungsi`, which must raise `kelas` (with `teks` in its text); returns the exception. Frappe's message log
	is cleared either way."""
	try:
		fungsi()
	except kelas as e:
		assert teks is None or teks in str(e), f"refused with another text: {e}"
		return e
	finally:
		frappe.clear_messages()
	raise AssertionError(f"expected {kelas.__name__}{f' {teks!r}' if teks else ''}, got no refusal")


def _sebab(e) -> str:
	"""For checks: the audit reason of a generic refusal, by the id its text carries (bpt.replikasi.log)."""
	import glob

	m = re.search(r"Ditolak\. ID ([0-9a-f]{16})", str(e))
	assert m, f"not the generic refusal: {e}"
	for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")):
		for b in open(f).read().splitlines():
			if m.group(1) in b:
				return frappe.parse_json(b[b.index("{") :]).get("hasil")
	raise AssertionError(f"no audit line for refusal {m.group(1)}")


@contextmanager
def _sidik_uji(nilai: str):
	"""For checks: `perangkat_gerbang.sidik()` answers `nilai` inside (the certificate nginx would have verified)."""
	asli = perangkat_gerbang.sidik
	perangkat_gerbang.sidik = lambda: nilai
	try:
		yield
	finally:
		perangkat_gerbang.sidik = asli


def _sidik_pem(pem: str) -> str:
	"""For checks: the sidik of a leaf PEM (SHA-256 hex of its DER)."""
	from cryptography import x509
	from cryptography.hazmat.primitives import serialization

	return hashlib.sha256(
		x509.load_pem_x509_certificate(pem.encode()).public_bytes(serialization.Encoding.DER)
	).hexdigest()


def _spbe_uji(kode: str = "CEK-SPBE-3", mor: str = "MOR 3") -> str:
	"""For checks: a SPBE row `kode` (made inside the caller's rollback when missing); returns its name."""
	if not frappe.db.exists("SPBE", kode):
		doc = frappe.get_doc({"doctype": "SPBE", "kode": kode, "nama_spbe": f"SPBE Uji {kode}", "mor": mor})
		doc.flags.tanpa_lokasi = True  # a test SPBE has no SPBE site (SPBE.validate's cloud rule)
		doc.insert(ignore_permissions=True)
	return kode


def _check_umur() -> str:
	"""A PC's life after activation (Task 2.3a; contract sections 1.4, 3, 4; Review Focus 2, 3, 5 of the Phase 2
	plan): the device check `jaga` in every device method, `lapor`, `perpanjang` with its overlap window, `cabut`.
	Rolled back (`frappe.db.commit` a no-op inside), on a faked cloud with a throwaway CA, as `_check_aktivasi`.
	Needs seed_demo (SMD). Run: bench --site bpt.localhost execute bpt.perangkat._check_umur"""
	import shutil
	import tempfile

	_boleh_cek(frappe.local.site, frappe.conf)
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "name")
	assert pf, "no SMD Plant Floor: run bpt.setup.seed_demo first"
	folder = tempfile.mkdtemp()
	gerbang = secrets.token_hex(24)
	req_asli = getattr(frappe.local, "request", None)
	nonaktif = frappe.db.get_value("Plant Floor", pf, "bpt_nonaktif")

	def bersih():
		frappe.cache.delete_keys("bpt_perangkat_gagal:")
		frappe.cache.delete_keys("bpt_perangkat_batas:")
		replikasi.reset_tolak()

	bersih()
	try:
		bundel = _ca_uji(folder)
		with (
			replikasi.konfig_uji(
				bpt_mode="sumber", bpt_ca_perangkat=bundel, bpt_perangkat_gerbang=gerbang
			),
			_tanpa_commit(),
		):
			_uji_umur(pf, gerbang, bersih)
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		if frappe.db.get_value("Plant Floor", pf, "bpt_nonaktif") != nonaktif:
			frappe.db.set_value("Plant Floor", pf, "bpt_nonaktif", nonaktif)
			frappe.db.commit()
		bersih()
		shutil.rmtree(folder, ignore_errors=True)
	return "ok"


def _uji_umur(pf: str, gerbang: str, bersih) -> None:
	from datetime import timezone
	from zoneinfo import ZoneInfo

	from bpt import akun_pc, spbe
	from bpt.setup import OPERATOR as operator

	jalur_log = frappe.get_site_path("logs", "bpt.perangkat.log")
	awal_log = os.path.getsize(jalur_log) if os.path.exists(jalur_log) else 0
	rahasia, csr_dipakai = [], []
	zona = ZoneInfo(frappe.utils.get_system_timezone())
	ofset = datetime.now(zona).isoformat()[-6:]

	def csr_baru():
		csr = _csr_uji("ec")[1]
		csr_dipakai.append(csr)
		return csr

	def aktif(jenis):
		t = frappe._dict(tambah(pf if jenis == "BPT" else _spbe_uji(), jenis))
		frappe.set_user("Guest")
		try:
			with _gerbang_uji(gerbang):
				a = frappe._dict(aktivasi(kode=t.kode, jenis=jenis, csr=csr_baru(), versi_agen="1.0.0"))
		finally:
			frappe.set_user("Administrator")
			frappe.clear_messages()
		rahasia.append(a.api_secret)
		return frappe._dict(nama=t.nama, user=frappe.db.get_value(DOCTYPE, t.nama, "user"), sidik=_sidik_pem(a.sertifikat))

	def sebagai(user, sidik, fn, gerbang_kirim=gerbang):
		frappe.set_user(user)
		try:
			with _gerbang_uji(gerbang_kirim), _sidik_uji(sidik):
				return fn()
		finally:
			frappe.set_user("Administrator")
			frappe.clear_messages()

	def ditolak(alasan, user, sidik, fn, **kw):
		replikasi.reset_tolak()
		e = _harus(lambda: sebagai(user, sidik, fn, **kw), frappe.PermissionError, "Ditolak. ID")
		assert _sebab(e) == f"tolak:{alasan}", f"want tolak:{alasan}, refused by {_sebab(e)!r}"

	def row(nama):
		return frappe.db.get_value(DOCTYPE, nama, "*", as_dict=True)

	def lapor_ok(**kw):
		bersih()
		return {"antrian": 0, "tertua": None, "versi_agen": "1.0.0", "karantina": 0, **kw}

	def lapor_m(**kw):
		isi = lapor_ok(**kw)
		return lambda: lapor(**isi)

	def dekat(a, b, detik):
		return abs((a - b).total_seconds()) <= detik

	m, s = aktif("BPT"), aktif("SPBE")

	# jaga: a good heartbeat
	tertua = (datetime.now(timezone(timedelta(hours=7))) - timedelta(hours=2)).replace(microsecond=0)
	bersih()
	frappe.local._realtime_log = []
	j = sebagai(
		m.user,
		m.sidik,
		lambda: lapor(antrian=3, tertua=tertua.isoformat(), versi_agen="1.0.1", karantina=0),
	)
	assert set(j) == {"perpanjang", "waktu_server", "tata"} and j["perpanjang"] is False, j
	# plan A5: a PC BPT gets its BPT's layout, numbered like the BPT's Workstations
	harap = frappe.get_all("Workstation", filters={"plant_floor": pf, "bpt_stasiun": ["between", [1, 30]]}, pluck="bpt_stasiun")
	assert [s["stasiun"] for s in j["tata"]] == sorted(set(harap)) and all(
		set(s) == {"stasiun", "nama", "kunci", "jenis"} for s in j["tata"]
	), j["tata"]
	# snag 15: the Bengkel page hears of it after commit, on the DocType's room, by name only
	kabar_lapor = [k for k in frappe.local._realtime_log if k[0] == "list_update"]
	assert kabar_lapor == [["list_update", {"doctype": DOCTYPE, "name": m.nama}, f"doctype:{DOCTYPE}"]], kabar_lapor
	pola = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}" + re.escape(ofset)
	assert re.fullmatch(pola, j["waktu_server"]), j["waktu_server"]
	r = row(m.nama)
	assert (r.antrian, r.karantina, r.versi_agen) == (3, 0, "1.0.1"), r
	assert r.tertua == tertua.astimezone(zona).replace(tzinfo=None), (r.tertua, tertua)
	assert dekat(r.terakhir_lapor, now_datetime(), 5), r.terakhir_lapor

	# jaga refusals
	ditolak("perangkat:sidik", m.user, "0" * 64, lapor_m())
	ditolak("perangkat:sidik", m.user, "", lapor_m())
	# leak-hunter L1: the gate secret again inside the method, not only in the before_request hook
	ditolak("perangkat:gerbang", m.user, m.sidik, lapor_m(), gerbang_kirim=None)
	ditolak("perangkat:gerbang", m.user, m.sidik, lapor_m(), gerbang_kirim="x" * 48)
	# leak-hunter L2: an account without a row (Administrator) with a valid certificate
	ditolak("perangkat:tidak-ada", "Administrator", m.sidik, lapor_m())
	# spbe.kirim judges the role first too (Phase 4 Task 2): a PC BPT never reaches its device check
	ditolak("spbe:bukan-spbe", m.user, m.sidik, lambda: spbe.kirim(versi=1, kejadian=[]))
	# an account with the role but no row (made by hand) is refused by the device check
	kunci_saja = akun_pc.siapkan_pc_bpt(pf, "cek-umur-kunci", rotasi=False)[0]
	bersih()
	ditolak("perangkat:tidak-ada", kunci_saja, m.sidik, lapor_m())
	with replikasi.konfig_uji(bpt_mode="tunggal"):
		bersih()
		ditolak("perangkat:mode", m.user, m.sidik, lapor_m())
		ditolak("perangkat:mode", s.user, s.sidik, lambda: jaga("SPBE"))  # no tunggal path (contract 1.4)

	# a BPT row needs its BPT: plant_floor is mandatory for BPT only (a SPBE row has none, Phase 4 Task 1)
	asal = frappe.flags.bpt_perangkat
	frappe.flags.bpt_perangkat = True
	try:
		_harus(
			lambda: frappe.get_doc({"doctype": DOCTYPE, "jenis": "BPT"}).insert(ignore_permissions=True),
			frappe.MandatoryError,
		)
	finally:
		frappe.flags.bpt_perangkat = asal

	# lapor fields
	for apa, kw in (
		("antrian True", {"antrian": True}),
		("antrian -1", {"antrian": -1}),
		("antrian 10**9 + 1", {"antrian": ANGKA_MAKS + 1}),
		("antrian '3'", {"antrian": "3"}),
		("karantina None", {"karantina": None}),
		("tertua naive", {"tertua": "2026-11-14T09:00:00", "antrian": 1}),
		("tertua kemarin", {"tertua": "kemarin", "antrian": 1}),
		("versi_agen 1.0", {"versi_agen": "1.0"}),
	):
		e = _harus(lambda: sebagai(m.user, m.sidik, lapor_m(**kw)), frappe.ValidationError)
		assert type(e) is frappe.ValidationError and TEKS_PARAM in str(e), f"{apa}: {type(e).__name__} {e}"
	j = sebagai(m.user, m.sidik, lapor_m(antrian=0, tertua=None))
	assert j["perpanjang"] is False and row(m.nama).tertua is None, j

	# batas
	bersih()
	isi = {"antrian": 0, "versi_agen": "1.0.0", "karantina": 0}
	for _ in range(BATAS_LAPOR[0]):
		sebagai(m.user, m.sidik, lambda: lapor(**isi))
	_harus(lambda: sebagai(m.user, m.sidik, lambda: lapor(**isi)), frappe.RateLimitExceededError, "Ditolak. ID")
	bersih()
	csr = csr_baru()
	for _ in range(BATAS_PERPANJANG[0]):
		_harus(lambda: sebagai(m.user, m.sidik, lambda: perpanjang(csr=csr)), BelumWaktunya)
	_harus(lambda: sebagai(m.user, m.sidik, lambda: perpanjang(csr=csr)), frappe.RateLimitExceededError, "Ditolak. ID")

	# dini: 89+ days left
	bersih()
	e = _harus(lambda: sebagai(m.user, m.sidik, lambda: perpanjang(csr=csr_baru())), BelumWaktunya, TEKS_DINI)
	assert e.http_status_code == 409, e.http_status_code

	# belum: no CA, a plain 503 (no exception, no Error Log snapshot of the CSR)
	bersih()
	frappe.local.response.pop("http_status_code", None)
	with replikasi.konfig_uji(bpt_ca_perangkat=None):
		hasil = sebagai(m.user, m.sidik, lambda: perpanjang(csr=csr_baru()))
	assert hasil is None and frappe.local.response.pop("http_status_code", None) == 503, hasil
	assert row(m.nama).sidik == m.sidik, "a 503 renewal changed the row"

	def jendela(nama):
		frappe.db.set_value(DOCTYPE, nama, "sertifikat_sampai", now_datetime() + timedelta(days=HARI_PERPANJANG - 1))

	def perbarui(sidik):
		bersih()
		j = frappe._dict(sebagai(m.user, sidik, lambda: perpanjang(csr=csr_baru())))
		assert set(j) == {"sertifikat", "rantai", "sertifikat_sampai"}, set(j)
		assert j.sertifikat_sampai.endswith(ofset), j.sertifikat_sampai
		return _sidik_pem(j.sertifikat), j

	# jendela: inside the last 30 days lapor says perpanjang, the renewal moves the sidik
	jendela(m.nama)
	assert sebagai(m.user, m.sidik, lapor_m())["perpanjang"] is True, "lapor inside the window"
	sidik2, j2 = perbarui(m.sidik)
	r = row(m.nama)
	assert (r.sidik, r.sidik_lama) == (sidik2, m.sidik) and sidik2 != m.sidik, r
	assert dekat(r.sidik_lama_sampai, now_datetime() + timedelta(days=HARI_SIDIK_LAMA), 60), r.sidik_lama_sampai
	assert dekat(r.sertifikat_sampai, now_datetime() + timedelta(days=HARI_SERTIFIKAT), 120), r.sertifikat_sampai
	assert j2.rantai == rantai(_baca_ca()), "rantai is not the intermediate"

	# tumpang (Review Focus 3): the old leaf still works while sidik_lama is valid, and may renew again
	bersih()
	assert sebagai(m.user, m.sidik, lapor_m())["perpanjang"] is True, "lapor with the old sidik"
	sidik3, _ = perbarui(m.sidik)
	r = row(m.nama)
	assert (r.sidik, r.sidik_lama) == (sidik3, m.sidik) and sidik3 not in (sidik2, m.sidik), r
	sebagai(m.user, sidik3, lapor_m())
	assert not row(m.nama).sidik_lama, "the new sidik did not clear sidik_lama"
	ditolak("perangkat:sidik", m.user, m.sidik, lapor_m())
	ditolak("perangkat:sidik", m.user, sidik2, lapor_m())

	# lama habis: sidik_lama past its window
	jendela(m.nama)
	sidik4, _ = perbarui(sidik3)
	assert row(m.nama).sidik_lama == sidik3, row(m.nama).sidik_lama
	frappe.db.set_value(DOCTYPE, m.nama, "sidik_lama_sampai", now_datetime() - timedelta(seconds=1))
	ditolak("perangkat:sidik", m.user, sidik3, lapor_m())

	# site PC updates (contract 2026-12-16-kontrak-pembaruan-v1 2 and 4): lapor's addendum and the unduh door
	from bpt import rilis

	rilis._uji_lapor(frappe._dict(m, sidik=sidik4), s, sebagai, ditolak, lapor_m, row, bersih)

	# nonaktif (Review Focus 2)
	frappe.db.set_value("Plant Floor", pf, "bpt_nonaktif", 1)
	try:
		ditolak("perangkat:nonaktif", m.user, sidik4, lapor_m())
		ditolak("perangkat:nonaktif", m.user, sidik4, lambda: perpanjang(csr=csr_baru()))
		# a SPBE PC belongs to a SPBE, not this bengkel: its deactivation leaves the PC alone
		assert sebagai(s.user, s.sidik, lambda: jaga("SPBE")).spbe == _spbe_uji(), "a SPBE PC followed a bengkel"
		assert "tata" not in sebagai(s.user, s.sidik, lapor_m()), "a SPBE PC got a BPT layout"
	finally:
		frappe.db.set_value("Plant Floor", pf, "bpt_nonaktif", 0)

	# cabut: the row, the account, its key and sessions; then every method refuses the current leaf
	frappe.db.delete("Sessions", {"user": m.user})
	frappe.db.sql(
		"insert into `tabSessions` (user, sid, sessiondata, ipaddress, lastupdate, status) values (%s, %s, '{}', '', now(), 'Active')",
		(m.user, secrets.token_hex(16)),
	)
	kunci_lama = frappe.db.get_value("User", m.user, "api_key")
	assert cabut(m.nama) is None
	r = row(m.nama)
	assert (r.status, r.kode_hash, r.kode_berlaku_sampai) == ("Dicabut", "", None), r
	u = frappe.db.get_value("User", m.user, ["enabled", "api_key"], as_dict=True)
	assert u.enabled == 0 and u.api_key and u.api_key != kunci_lama, u
	assert frappe.db.count("Sessions", {"user": m.user}) == 0, "cabut left a session"
	ditolak("perangkat:status", m.user, sidik4, lapor_m())
	ditolak("perangkat:status", m.user, sidik4, lambda: perpanjang(csr=csr_baru()))
	cabut(s.nama)
	ditolak("perangkat:status", s.user, s.sidik, lambda: spbe.kirim(versi=1, kejadian=[]))

	# cabut-menunggu (Review Focus 5): a row still waiting loses its code
	t = frappe._dict(tambah(pf, "BPT"))
	cabut(t.nama)
	r = row(t.nama)
	assert (r.status, r.kode_hash, r.kode_berlaku_sampai) == ("Dicabut", "", None), r
	frappe.set_user("Guest")
	try:
		with _gerbang_uji(gerbang):
			_harus(
				lambda: aktivasi(kode=t.kode, jenis="BPT", csr=csr_baru(), versi_agen="1.0.0"),
				frappe.PermissionError,
				TEKS_KODE,
			)
	finally:
		frappe.set_user("Administrator")

	# cabut lagi: a revoked row is left as it is; a missing row or a non-admin caller is refused
	sebelum = (row(m.nama), frappe.db.get_value("User", m.user, "api_key"))
	assert cabut(m.nama) is None and (row(m.nama), frappe.db.get_value("User", m.user, "api_key")) == sebelum
	_harus(lambda: cabut("PL-99999"), frappe.PermissionError, akun.TIDAK)
	frappe.set_user(operator)
	try:
		_harus(lambda: cabut(t.nama), frappe.PermissionError, akun.TIDAK)
	finally:
		frappe.set_user("Administrator")

	# audit: no secret, no CSR, no PEM
	isi = open(jalur_log).read()[awal_log:] if os.path.exists(jalur_log) else ""
	hasil = {frappe.parse_json(b[b.index("{") :]).get("hasil") for b in isi.splitlines() if "{" in b}
	assert {"perpanjang", "cabut", "tolak:dini"} <= hasil, hasil
	larangan = ["BEGIN", *rahasia] + [x for c in csr_dipakai for x in c.splitlines() if len(x) == 64]
	assert not [x for x in larangan if x in isi], "bpt.perangkat.log holds a secret, a CSR or a PEM"

	# alarm (Task 2.3b): stale, backlog, quarantine, old queue; once an hour; quiet for the rest
	def hapus_alarm():
		frappe.cache.delete_keys("bpt_perangkat_alarm:")

	def pesan(nama):
		return frappe.get_all(
			"Notification Log",
			filters={"document_type": DOCTYPE, "document_name": nama},
			fields=["name", "for_user", "type", "document_type", "document_name", "subject"],
		)

	def atur(nama, **kw):
		frappe.db.set_value(
			DOCTYPE,
			nama,
			{
				"terakhir_lapor": now_datetime(), "antrian": 0, "tertua": None, "karantina": 0, "karantina_dialarm": 0,
				"pembaruan_hasil": None, **kw,
			},
			update_modified=False,
		)

	def jalankan(nama, hapus=True):
		"""alarm() after clearing the hour keys: (its total, the new logs of `nama`). The checks assert on the test
		PCs' logs only, so another stale Aktif PC on the site (n counts it too) never breaks them."""
		if hapus:
			hapus_alarm()
		ada = {x.name for x in pesan(nama)}
		n = alarm()
		return n, [x for x in pesan(nama) if x.name not in ada]

	manajer = set(
		frappe.get_all(
			"User",
			filters={"enabled": 1, "name": ("in", frappe.get_all("Has Role", {"role": "System Manager", "parenttype": "User"}, pluck="parent"))},
			pluck="name",
		)
	) | {"Administrator"}
	basi = now_datetime() - timedelta(minutes=MENIT_BASI + 1)
	a, w = aktif("BPT"), frappe._dict(tambah(pf, "BPT"))

	# diam: a revoked row, a waiting row (both stale and piled up), a fresh Aktif row with nothing; and not outside sumber
	for nama in (m.nama, w.nama):
		atur(nama, terakhir_lapor=basi, antrian=ANTRIAN_MAKS + 1, karantina=3)
	atur(a.nama)
	n, baru = jalankan(a.nama)
	assert baru == [] and not pesan(w.nama) and not pesan(m.nama), "alarm on a quiet or non-Aktif row"
	atur(a.nama, terakhir_lapor=basi)
	with replikasi.konfig_uji(bpt_mode="tunggal"):
		assert jalankan(a.nama) == (0, []), "alarm wrote outside mode sumber"

	# basi: one log per enabled System Manager (Administrator once), the PC's name and reason, no angle brackets
	n, baru = jalankan(a.nama)
	assert n >= len(baru) == len(manajer) and {x.for_user for x in baru} == manajer, (n, manajer, baru)
	for x in baru:
		assert (x.type, x.document_type, x.document_name) == ("Alert", DOCTYPE, a.nama), x
		assert a.nama in x.subject and "lapor-basi" in x.subject and "<" not in x.subject and ">" not in x.subject, x.subject
		assert x.subject.endswith(": lapor-basi") and "(BPT, SMD)" in x.subject, x.subject

	# sekali: the hour key holds the next run back; deleting it lets the alarm write again
	assert jalankan(a.nama, hapus=False)[1] == [], "a second alarm inside the hour"
	assert len(jalankan(a.nama)[1]) == len(manajer), "no alarm after the hour key went"

	# no Plant Floor code (a PC whose BPT has none): "-", never "None"
	kode_asli = frappe.db.get_value("Plant Floor", pf, "bpt_kode")
	frappe.db.set_value("Plant Floor", pf, "bpt_kode", None)
	try:
		baru = jalankan(a.nama)[1]
	finally:
		frappe.db.set_value("Plant Floor", pf, "bpt_kode", kode_asli)
	assert baru and all("(BPT, -)" in x.subject and "None" not in x.subject for x in baru), baru

	# a SPBE PC has no Plant Floor: its subject names the SPBE's kode, not "-"
	kode_spbe = frappe.db.get_value("SPBE", row(s.nama).spbe, "kode")
	assert kode_spbe, "the test SPBE has no kode"
	atur(s.nama, status="Aktif", terakhir_lapor=basi)
	baru = jalankan(s.nama)[1]
	assert baru and all(f"(SPBE, {kode_spbe})" in x.subject and "None" not in x.subject for x in baru), baru
	atur(s.nama)

	# alasan: each on a fresh row, the key cleared before each
	for apa, kw, alasan in (
		("antrian", {"antrian": ANTRIAN_MAKS + 1}, ["antrian"]),
		("antrian pas di batas", {"antrian": ANTRIAN_MAKS}, None),
		("karantina", {"karantina": 2}, ["karantina"]),
		("antrian-tua", {"tertua": now_datetime() - timedelta(days=HARI_TERTUA + 1)}, ["antrian-tua"]),
		("tertua pas di batas", {"tertua": now_datetime() - timedelta(days=HARI_TERTUA - 1)}, None),
		("pembaruan-gagal", {"pembaruan_hasil": "gagal"}, ["pembaruan-gagal"]),
		("pembaruan dikembalikan", {"pembaruan_hasil": "dikembalikan"}, None),
		("semua", {"terakhir_lapor": basi, "antrian": ANTRIAN_MAKS + 1, "karantina": 1, "tertua": now_datetime() - timedelta(days=HARI_TERTUA + 1)}, ["lapor-basi", "antrian", "karantina", "antrian-tua"]),
	):
		atur(a.nama, **kw)
		n, baru = jalankan(a.nama)
		if alasan is None:
			assert baru == [], f"{apa}: alarmed inside the limit"
			continue
		assert n >= len(baru) == len(manajer), (apa, n)
		for x in baru:
			assert x.subject.split(": ", 1)[1].split(", ") == alasan, (apa, x.subject)
	assert row(a.nama).karantina_dialarm == 1, "karantina_dialarm did not follow karantina"
	# the quarantine alarmed once: the same count again is quiet, a rise alarms again
	atur(a.nama, karantina=1, karantina_dialarm=1)
	assert jalankan(a.nama)[1] == [], "a quarantine alarmed twice"
	atur(a.nama, karantina=2, karantina_dialarm=1)
	assert len(jalankan(a.nama)[1]) == len(manajer) and row(a.nama).karantina_dialarm == 2

	# drain then quarantine again (the high-water mark follows `lapor` down): alarmed at 5, the agent drains to 0
	# (dialarm 0), a lower rise to 3 alarms again; a lapor above the mark leaves it where it was
	atur(a.nama, karantina=5, karantina_dialarm=5)
	sebagai(a.user, a.sidik, lapor_m(karantina=0))
	assert (row(a.nama).karantina, row(a.nama).karantina_dialarm) == (0, 0), "dialarm did not follow the drain"
	sebagai(a.user, a.sidik, lapor_m(karantina=3))
	assert (row(a.nama).karantina, row(a.nama).karantina_dialarm) == (3, 0), "a rise lifted the mark"
	baru = jalankan(a.nama)[1]
	assert len(baru) == len(manajer) and all(x.subject.endswith(": karantina") for x in baru), baru
	assert row(a.nama).karantina_dialarm == 3
	sebagai(a.user, a.sidik, lapor_m(karantina=4))
	assert row(a.nama).karantina_dialarm == 3, "a lapor above the mark moved it"
	assert len(jalankan(a.nama)[1]) == len(manajer), "a rise above the mark did not alarm"

	# a lapor drain between alarm's snapshot and its write (Task 2.4a item 7): the mark takes the drained count,
	# never the stale snapshot (which would keep the next, lower quarantine silent)
	atur(a.nama, karantina=5, karantina_dialarm=0)
	set_asli = frappe.cache.set

	def set_lalu_kuras(*arg, **kw):
		hasil = set_asli(*arg, **kw)
		frappe.db.set_value(DOCTYPE, a.nama, "karantina", 1, update_modified=False)  # lapor's drain, after the read
		return hasil

	frappe.cache.set = set_lalu_kuras
	try:
		assert len(jalankan(a.nama)[1]) == len(manajer), "no alarm for the quarantine"
	finally:
		frappe.cache.set = set_asli
	assert row(a.nama).karantina_dialarm == 1, f"alarm wrote a stale mark {row(a.nama).karantina_dialarm}, want 1"

	# ringkas (follow-ups Task 3): a mass outage. ALARM_RINGKAS PCs alarming in one run still get a log each; one more
	# and every admin gets one summary (counts per reason, at most ALARM_NAMA names), the hour keys set for all
	banyak = [a.nama] + [tambah(pf, "BPT")["nama"] for _ in range(ALARM_RINGKAS)]

	def ringkasan():
		return frappe.get_all(
			"Notification Log",
			filters={"document_type": DOCTYPE, "document_name": ("is", "not set")},
			fields=["name", "for_user", "subject", "link"],
		)

	def jalankan_banyak():
		"""alarm() with only `banyak` able to win: every other alarming row on the site gets its hour key first."""
		hapus_alarm()
		t = now_datetime()
		lain = frappe.db.sql(
			SQL_ALARM,
			{"basi": t - timedelta(minutes=MENIT_BASI), "antrian": ANTRIAN_MAKS, "tua": t - timedelta(days=HARI_TERTUA)},
			as_dict=True,
		)
		for p in lain:
			if p.name not in banyak:
				frappe.cache.set(frappe.cache.make_key(f"bpt_perangkat_alarm:{p.name}"), 1, ex=DETIK_ALARM)
		ada = {x.name for x in ringkasan()}
		n = alarm()
		return n, [x for x in ringkasan() if x.name not in ada]

	for nama in banyak[:-1]:
		atur(nama, status="Aktif", terakhir_lapor=basi)
	atur(banyak[-1], status="Aktif")
	n, ring = jalankan_banyak()
	assert ring == [] and n == ALARM_RINGKAS * len(manajer), f"at the limit: {n} logs, summaries {ring}"
	atur(banyak[-1], status="Aktif", terakhir_lapor=basi, antrian=ANTRIAN_MAKS + 1)
	per_pc = {x.name for nama in banyak for x in pesan(nama)}
	n, ring = jalankan_banyak()
	assert n == len(ring) == len(manajer) and {x.for_user for x in ring} == manajer, (n, manajer, ring)
	assert {x.name for nama in banyak for x in pesan(nama)} == per_pc, "a per-PC log beside the summary"
	jumlah = len(banyak)
	for x in ring:
		assert x.subject.startswith(f"{jumlah} PC bermasalah: lapor-basi {jumlah}, antrian 1. "), x.subject
		assert x.subject.endswith(f" (+{jumlah - ALARM_NAMA} lainnya)"), x.subject
		disebut = x.subject.split(". ", 1)[1].rsplit(" (+", 1)[0].split(", ")
		assert disebut == sorted(banyak)[:ALARM_NAMA], disebut
		assert "<" not in x.subject and ">" not in x.subject, x.subject
		assert x.link == ALARM_LINK, f"the summary opens {x.link!r}, not the active PC list"
	assert per_pc and not frappe.get_all("Notification Log", filters={"name": ("in", list(per_pc)), "link": ("is", "set")}), (
		"a per-PC log carries a link (it must open its own row)"
	)
	for nama in banyak:
		assert frappe.cache.get(frappe.cache.make_key(f"bpt_perangkat_alarm:{nama}")), f"{nama} has no hour key"
	assert alarm() == 0, "a second alarm inside the hour"
	for nama in banyak[1:]:
		atur(nama, status="Dicabut")

	# galat (last: it rolls back everything): the logs of a failed run are rolled back AND its hour keys deleted, so
	# the PCs alarm on the next run instead of staying silent for an hour; only the class name reaches the log
	atur(a.nama, terakhir_lapor=basi)
	hapus_alarm()
	get_doc_asli = frappe.get_doc

	def rusak(*arg, **kw):
		raise RuntimeError("alarm uji rusak: rahasia-alarm")

	# the key delete then fails too (Redis gone mid-run, Task 2.4a item 8): it deletes, then raises, and alarm()
	# must still return 0 and audit, never raise (the rollback took the test rows, so this is the only run)
	delete_asli = frappe.cache.delete

	def hapus_lalu_rusak(*arg, **kw):
		delete_asli(*arg, **kw)
		raise ConnectionError("redis uji")

	frappe.get_doc, frappe.cache.delete = rusak, hapus_lalu_rusak
	try:
		assert alarm() == 0
	finally:
		frappe.get_doc, frappe.cache.delete = get_doc_asli, delete_asli
	assert not frappe.cache.get_keys("bpt_perangkat_alarm:"), "a failed alarm left its hour keys"
	isi = open(jalur_log).read()[awal_log:]
	assert '"hasil":"alarm:galat"' in isi and '"galat":"RuntimeError"' in isi and "rahasia-alarm" not in isi, isi[-400:]


def _boleh_cek(site: str, conf) -> None:
	"""The site guard of `_check_aktivasi` and `_check_umur` (leak-hunter 2.4a): they delete the aktivasi failure
	counters and the throttle windows and write fake audit lines, so a site whose real `bpt_mode` is sumber runs them
	only when `sumber.cek_gerbang_boleh` passes (a dev `*.localhost` test site, or `bpt_cek_gerbang: 1` set by hand),
	like `_uji_boleh`. Tunggal and salinan sites (bpt.localhost) run them."""
	from bpt.replikasi import sumber

	if conf.get("bpt_mode") == "sumber":
		sumber.cek_gerbang_boleh(site, conf)


def _check_aktivasi() -> str:
	"""Tambah PC and aktivasi (contract sections 2 and 7, Review Focus 2 and 4 of the Phase 2 plan): guards, the
	one-time code, the CSR rules, the signed leaf, the failure counters, a missing CA, the gate header, the audit log.
	Rolled back (`frappe.db.commit` a no-op inside), on a faked cloud (`konfig_uji`) with a throwaway CA in a temp
	folder (removed in `finally`). Needs seed_demo (SMD).
	Run: bench --site bpt.localhost execute bpt.perangkat._check_aktivasi"""
	import shutil
	import tempfile

	_boleh_cek(frappe.local.site, frappe.conf)
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "name")
	assert pf, "no SMD Plant Floor: run bpt.setup.seed_demo first"
	assert frappe.db.exists("Role", PERAN_SPBE), f"no Role {PERAN_SPBE}: run bench --site bpt.localhost migrate"
	folder = tempfile.mkdtemp()
	gerbang = secrets.token_hex(24)
	req_asli = getattr(frappe.local, "request", None)
	frappe.cache.delete_keys("bpt_perangkat_gagal:")
	replikasi.reset_tolak()
	try:
		bundel = _ca_uji(folder)
		with (
			replikasi.konfig_uji(bpt_mode="sumber", bpt_ca_perangkat=bundel, bpt_perangkat_gerbang=gerbang),
			_tanpa_commit(),
		):
			_uji_aktivasi(pf, folder, bundel, gerbang)
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		frappe.cache.delete_keys("bpt_perangkat_gagal:")
		replikasi.reset_tolak()
		shutil.rmtree(folder, ignore_errors=True)
	return "ok"


def _uji_aktivasi(pf: str, folder: str, bundel: str, gerbang: str) -> None:
	import glob
	import hashlib
	import re
	from urllib.parse import quote
	from zoneinfo import ZoneInfo

	from cryptography import x509
	from cryptography.hazmat.primitives import serialization
	from cryptography.x509 import verification
	from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
	from frappe.utils import now_datetime
	from frappe.utils.password import get_decrypted_password

	from bpt import bengkel
	from bpt.replikasi import akun, sumber

	jalur_log = frappe.get_site_path("logs", "bpt.perangkat.log")
	jalur_replikasi = frappe.get_site_path("logs", "bpt.replikasi.log")
	awal_log = os.path.getsize(jalur_log) if os.path.exists(jalur_log) else 0
	kode_terbit, rahasia, csr_dipakai = [], [], []
	from bpt.setup import OPERATOR as operator

	def ukuran(jalur) -> int:
		return os.path.getsize(jalur) if os.path.exists(jalur) else 0

	def sejak(jalur, awal) -> str:
		"""What a log gained since offset `awal` (all of it when it rotated meanwhile)."""
		if not os.path.exists(jalur):
			return ""
		with open(jalur) as f:
			f.seek(awal if os.path.getsize(jalur) >= awal else 0)
			return f.read()

	assert frappe.db.exists("User", operator), f"no {operator}: run bpt.setup.seed_demo first"

	def reset():
		frappe.cache.delete_keys("bpt_perangkat_gagal:")

	def gagal_ip() -> int:
		return int(frappe.cache.get(_kunci_gagal("ip:" + IP_UJI)) or 0)

	def baru(jenis="BPT", lokasi=pf):
		t = frappe._dict(tambah(lokasi, jenis))
		kode_terbit.append(t.kode)
		return t

	def panggil(kode=None, jenis=None, csr=None, versi_agen="1.0.0", gerbang_kirim=gerbang, sesi="Guest"):
		frappe.set_user(sesi)
		if isinstance(csr, str):
			csr_dipakai.append(csr)
		try:
			with _gerbang_uji(gerbang_kirim):
				frappe.local.form_dict = frappe._dict(cmd="bpt.perangkat.aktivasi", kode=kode, csr=csr)
				a = frappe._dict(aktivasi(kode=kode, jenis=jenis, csr=csr, versi_agen=versi_agen))
				form = dict(frappe.local.form_dict)
		finally:
			frappe.set_user("Administrator")
		assert "kode" not in form and "csr" not in form, f"aktivasi left the code or the CSR in form_dict: {list(form)}"
		rahasia.append(a.api_secret)
		return a

	def status(nama):
		return frappe.db.get_value(DOCTYPE, nama, "status")

	sebab = _sebab

	# tambah guard
	with replikasi.konfig_uji(bpt_mode="tunggal"):
		_harus(lambda: tambah(pf, "BPT"), frappe.PermissionError, akun.TIDAK)
	frappe.set_user(operator)
	try:
		_harus(lambda: tambah(pf, "BPT"), frappe.PermissionError, akun.TIDAK)
	finally:
		frappe.set_user("Administrator")
	e = _harus(lambda: tambah(pf, "X"), bengkel.Salah)
	assert e.field == "jenis", f"jenis X refused on {e.field!r}"
	nonaktif = frappe.db.get_value("Plant Floor", pf, "bpt_nonaktif")
	frappe.db.set_value("Plant Floor", pf, "bpt_nonaktif", 1)
	try:
		_harus(lambda: tambah(pf, "BPT"), frappe.PermissionError, akun.TIDAK)
	finally:
		frappe.db.set_value("Plant Floor", pf, "bpt_nonaktif", nonaktif)

	# tambah
	t = baru()
	assert set(t) == {"nama", "kode", "qr", "berlaku_sampai"}, f"tambah answered {set(t)}"
	assert re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{4}(-[0-9A-HJKMNP-TV-Z]{4}){2}", t.kode), f"code {t.kode!r}"
	assert base64.b64decode(t.qr).startswith((b"<?xml", b"<svg")), "qr is not a base64 SVG"
	assert re.fullmatch(r"PL-[0-9]{5,9}", t.nama), f"row name {t.nama!r}"
	normal = t.kode.replace("-", "")
	row = frappe.db.get_value(DOCTYPE, t.nama, "*", as_dict=True)
	assert (row.status, row.jenis, row.plant_floor, row.user) == (STATUS[0], "BPT", pf, None), row
	assert row.kode_hash == hashlib.sha256(normal.encode()).hexdigest(), "kode_hash is not SHA-256 of the code"
	sisa = (row.kode_berlaku_sampai - now_datetime()).total_seconds()
	assert 29 * 60 <= sisa <= 31 * 60, f"the code is valid for {sisa} s"
	assert not any(normal in str(v) or t.kode in str(v) for v in row.values()), "the code is stored in the row"
	assert t.berlaku_sampai == str(row.kode_berlaku_sampai)[:19], f"berlaku_sampai {t.berlaku_sampai!r}"

	# ketik (Review Focus 4)
	assert normal_kode(" 7kq4-m2zd 9xht ") == "7KQ4M2ZD9XHT"  # the brief's "7KQ42MZD9XHT" swapped two characters
	assert normal_kode("OIL" + "0" * 9) == "011" + "0" * 9
	assert normal_kode("U" * 12) is None and normal_kode("x" * 41) is None and normal_kode(7) is None

	# aktivasi BPT
	_, csr_ec = _csr_uji("ec")
	a = panggil(kode=t.kode.lower().replace("-", " "), jenis="BPT", csr=csr_ec)
	kunci_jawab = {"api_key", "api_secret", "sertifikat", "rantai", "nama", "jenis", "sertifikat_sampai"}
	assert set(a) == kunci_jawab, f"aktivasi answered {set(a)}"  # a PC BPT gets no `spbe`
	assert re.fullmatch(r"[0-9a-f]{32}", a.api_key) and re.fullmatch(r"[0-9a-f]{64}", a.api_secret)
	assert (a.nama, a.jenis) == (t.nama, "BPT"), a.nama
	zona = datetime.now(ZoneInfo(frappe.utils.get_system_timezone())).isoformat()[-6:]
	assert a.sertifikat_sampai.endswith(zona), f"sertifikat_sampai {a.sertifikat_sampai!r}, zone {zona}"
	row = frappe.db.get_value(DOCTYPE, t.nama, "*", as_dict=True)
	assert row.status == "Aktif" and not row.kode_hash and not row.kode_berlaku_sampai, row
	assert row.versi_agen == "1.0.0", row.versi_agen
	leaf = x509.load_pem_x509_certificate(a.sertifikat.encode())
	sidik = hashlib.sha256(leaf.public_bytes(serialization.Encoding.DER)).hexdigest()
	assert row.sidik == sidik == sumber.sidik(quote(a.sertifikat, safe="")), "sidik"
	assert str(row.sertifikat_sampai)[:19] == a.sertifikat_sampai[:19].replace("T", " "), row.sertifikat_sampai
	u = frappe.db.get_value("User", row.user, ["user_type", "bpt_mesin_bpt", "enabled", "api_key"], as_dict=True)
	assert row.user == f"pc-smd-{t.nama.lower()}@pc-bpt.invalid", row.user
	assert akun.peran_user(row.user) == {"PC BPT"}, akun.peran_user(row.user)
	assert (u.user_type, u.bpt_mesin_bpt, u.enabled, u.api_key) == ("Website User", pf, 1, a.api_key), u
	assert get_decrypted_password("User", row.user, "api_secret") == a.api_secret, "api_secret"

	# leaf
	akar = x509.load_pem_x509_certificate(open(os.path.join(folder, "root.crt"), "rb").read())
	turunan = x509.load_pem_x509_certificates(open(bundel, "rb").read())[0]
	assert leaf.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == t.nama, leaf.subject
	umur = leaf.not_valid_after_utc - leaf.not_valid_before_utc
	assert umur == timedelta(days=HARI_SERTIFIKAT, minutes=MENIT_MUNDUR), umur
	bc = leaf.extensions.get_extension_for_class(x509.BasicConstraints)
	assert bc.critical and not bc.value.ca, bc
	assert list(leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value) == [
		ExtendedKeyUsageOID.CLIENT_AUTH
	]
	leaf.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier)
	assert leaf.issuer == turunan.subject, leaf.issuer
	# webpki's client profile requires a SAN; the contract's leaf has none (nginx and OpenSSL need none): optional here
	ee = verification.ExtensionPolicy.webpki_defaults_ee().may_be_present(
		x509.SubjectAlternativeName, verification.Criticality.AGNOSTIC, None
	)
	(
		verification.PolicyBuilder()
		.store(verification.Store([akar]))
		.extension_policies(ca_policy=verification.ExtensionPolicy.webpki_defaults_ca(), ee_policy=ee)
		.build_client_verifier()
		.verify(leaf, [turunan])
	)
	assert a.rantai == turunan.public_bytes(serialization.Encoding.PEM).decode(), "rantai is not the intermediate"

	# replay
	jumlah = (frappe.db.count("User"), frappe.db.count(DOCTYPE))
	_harus(lambda: panggil(kode=t.kode, jenis="BPT", csr=csr_ec), frappe.PermissionError, TEKS_KODE)
	assert (frappe.db.count("User"), frappe.db.count(DOCTYPE)) == jumlah, "a replayed code wrote something"

	# salah
	tak_ada = "".join(secrets.choice(ABJAD) for _ in range(KODE_PANJANG))
	_harus(lambda: panggil(kode=tak_ada, jenis="BPT", csr=csr_ec), frappe.PermissionError, TEKS_KODE)
	_harus(lambda: panggil(kode="pendek", jenis="BPT", csr=csr_ec), frappe.PermissionError, TEKS_KODE)

	# kedaluwarsa
	t2 = baru()
	frappe.db.set_value(DOCTYPE, t2.nama, "kode_berlaku_sampai", now_datetime() - timedelta(seconds=1))
	_harus(lambda: panggil(kode=t2.kode, jenis="BPT", csr=csr_ec), frappe.PermissionError, TEKS_KODE)
	reset()

	# jenis lain
	t3 = baru()
	_harus(lambda: panggil(kode=t3.kode, jenis="SPBE", csr=csr_ec), frappe.PermissionError, TEKS_KODE)
	assert status(t3.nama) == STATUS[0], status(t3.nama)

	# csr: refused, not counted, the code not spent
	reset()
	n_user = frappe.db.count("User")
	for apa, csr in (
		("not PEM", "bukan pem"),
		("RSA 1024", _csr_uji("rsa1024")[1]),
		("a broken signature", _csr_uji("ec", rusak=True)[1]),
	):
		e = _harus(lambda: panggil(kode=t3.kode, jenis="BPT", csr=csr), CsrTidakSah, TEKS_CSR)
		assert e.http_status_code == 400, f"{apa}: http {e.http_status_code}"
		assert status(t3.nama) == STATUS[0] and frappe.db.count("User") == n_user, f"{apa} wrote something"
	e = _harus(lambda: panggil(kode=t3.kode, jenis="BPT", csr="x" * (CSR_MAKS + 1)), frappe.ValidationError)
	assert type(e) is frappe.ValidationError and TEKS_PARAM in str(e), f"a long CSR: {type(e).__name__} {e}"
	assert status(t3.nama) == STATUS[0] and frappe.db.count("User") == n_user, "a long CSR wrote something"
	assert gagal_ip() == 0, "a CSR refusal counted as a failed code"

	# csr ok: the code survived the CSR failures
	a3 = panggil(kode=t3.kode, jenis="BPT", csr=_csr_uji("rsa3072")[1])
	assert status(t3.nama) == "Aktif" and a3.nama == t3.nama, status(t3.nama)

	# spbe (Phase 4 Task 1): a SPBE PC belongs to a SPBE, not a bengkel; its account needs no Plant Floor
	kode_spbe = _spbe_uji()
	for apa, lokasi in (("a Plant Floor", pf), ("a missing SPBE", "TIDAK-ADA"), ("a list", [kode_spbe])):
		e = _harus(lambda: tambah(lokasi, "SPBE"), bengkel.Salah)
		assert e.field == "lokasi", f"SPBE on {apa} refused on {e.field!r}"
	t4 = baru("SPBE", kode_spbe)
	row = frappe.db.get_value(DOCTYPE, t4.nama, "*", as_dict=True)
	assert (row.jenis, row.spbe, row.plant_floor) == ("SPBE", kode_spbe, None), row
	muka = frappe.get_doc({"doctype": "Awak SPBE", "name": "cek-awak-muka", "nama": "Uji", "wajah_di": json.dumps({kode_spbe: {"ada": True, "pada": "2026-12-31"}, "LAIN": {"ada": True, "pada": "2026-12-31"}})})
	muka.db_insert()
	a4 = panggil(kode=t4.kode, jenis="SPBE", csr=_csr_uji("ec")[1])
	# a new PC holds no face: the old one's word goes, another SPBE's stays
	assert list(json.loads(frappe.db.get_value("Awak SPBE", muka.name, "wajah_di"))) == ["LAIN"]
	pengguna = frappe.db.get_value(DOCTYPE, t4.nama, "user")
	# the PC SPBE's identity for its installer (Abel 2026-12-14)
	assert set(a4) == kunci_jawab | {"spbe"}, f"aktivasi SPBE answered {set(a4)}"
	assert a4.spbe == {"kode": kode_spbe, "nama": frappe.db.get_value("SPBE", kode_spbe, "nama_spbe")}, a4.spbe
	assert a4.jenis == "SPBE" and pengguna == f"spbe-cek-spbe-3-{t4.nama.lower()}@pc-spbe.invalid", pengguna
	assert akun.peran_user(pengguna) == {PERAN_SPBE}, akun.peran_user(pengguna)
	assert not frappe.db.get_value("User", pengguna, "bpt_mesin_bpt"), "a SPBE PC's account got a BPT"
	frappe.set_user(pengguna)
	try:
		with _gerbang_uji(gerbang), _sidik_uji(_sidik_pem(a4.sertifikat)):
			j = jaga("SPBE")
	finally:
		frappe.set_user("Administrator")
	assert (j.nama, j.spbe, j.jenis, j.user) == (t4.nama, kode_spbe, "SPBE", pengguna) and not j.plant_floor, j
	assert "name" not in j, f"jaga answers a `name` key: {list(j)}"
	# its e-mail already taken: the generic 417, not counted, the code still waiting
	reset()
	t9 = baru("SPBE", kode_spbe)
	frappe.get_doc(
		{"doctype": "User", "email": f"spbe-cek-spbe-3-{t9.nama.lower()}@pc-spbe.invalid", "first_name": "Uji",
		"user_type": "Website User", "send_welcome_email": 0}
	).insert(ignore_permissions=True)
	e = _harus(lambda: panggil(kode=t9.kode, jenis="SPBE", csr=_csr_uji("ec")[1]), frappe.ValidationError, TEKS_GAGAL)
	assert "@" not in str(e) and status(t9.nama) == STATUS[0] and gagal_ip() == 0, f"a taken SPBE e-mail: {e}"

	# no account for the PC (a BPT without a code; Phase 2 final review B): siapkan_pc_bpt's text names the BPT's
	# state or an e-mail, so a Guest gets the generic 417 instead, not counted, and the code stays usable
	reset()
	t8 = baru()
	kode_bpt = frappe.db.get_value("Plant Floor", pf, "bpt_kode")
	frappe.db.set_value("Plant Floor", pf, "bpt_kode", "")
	awal_p, n_user, pesan = ukuran(jalur_log), frappe.db.count("User"), None
	try:
		panggil(kode=t8.kode, jenis="BPT", csr=csr_ec)
	except frappe.ValidationError as e:
		pesan = f"{type(e).__name__} {e} {json.dumps(frappe.local.message_log, default=str)}"
	finally:
		frappe.clear_messages()
		frappe.db.set_value("Plant Floor", pf, "bpt_kode", kode_bpt)
	assert pesan and pesan.startswith(f"ValidationError {TEKS_GAGAL}"), f"no account: answered {pesan!r}"
	assert "@" not in pesan and "Kode BPT" not in pesan, f"no account: the answer leaked {pesan!r}"
	assert status(t8.nama) == STATUS[0] and frappe.db.count("User") == n_user, "no account: the code was spent"
	assert gagal_ip() == 0, "no account: counted as a failed code"
	tulis = sejak(jalur_log, awal_p)
	assert '"sebab":"akun"' in tulis and "@" not in tulis, f"no account: audit {tulis!r}"
	a8 = panggil(kode=t8.kode, jenis="BPT", csr=csr_ec)
	assert a8.nama == t8.nama and status(t8.nama) == "Aktif", "no account: the code did not survive"

	# a deactivated bengkel's waiting code (Task 2.4a item 3a): refused like a bad code, counted, no account made
	reset()
	t7 = baru()
	n_user = frappe.db.count("User")
	frappe.db.set_value("Plant Floor", pf, "bpt_nonaktif", 1)
	try:
		_harus(lambda: panggil(kode=t7.kode, jenis="BPT", csr=csr_ec), frappe.PermissionError, TEKS_KODE)
	finally:
		frappe.db.set_value("Plant Floor", pf, "bpt_nonaktif", nonaktif)
	assert status(t7.nama) == STATUS[0] and frappe.db.count("User") == n_user, "a deactivated bengkel's code worked"
	assert gagal_ip() == 1, f"a deactivated bengkel's code counted {gagal_ip()}, want 1"
	reset()

	# the site guard of these checks (Task 2.4a item 5): a real sumber site refuses unless it opted in
	_harus(lambda: _boleh_cek("demo.example.id", {"bpt_mode": "sumber"}), AssertionError)
	_boleh_cek("demo.example.id", {"bpt_mode": "sumber", "bpt_cek_gerbang": 1})
	_boleh_cek("demo.example.id", {"bpt_mode": "tunggal"})
	_boleh_cek("bpt.localhost", {})
	_boleh_cek("cloud.localhost", {"bpt_mode": "sumber"})

	# parameter: 417, never counted
	reset()
	for apa, kw in (
		("jenis None", {"jenis": None}),
		("jenis bpt", {"jenis": "bpt"}),
		("versi_agen 1.0", {"versi_agen": "1.0"}),
		("versi_agen 1", {"versi_agen": 1}),
		("csr 5", {"csr": 5}),
		("kode 7", {"kode": 7}),
	):
		semua = {"kode": tak_ada, "jenis": "BPT", "csr": csr_ec, **kw}
		e = _harus(lambda: panggil(**semua), frappe.ValidationError)
		assert type(e) is frappe.ValidationError and TEKS_PARAM in str(e), f"{apa}: {type(e).__name__} {e}"
	assert gagal_ip() == 0, "a parameter refusal counted as a failed code"
	# its audit line is throttled site-wide (leak-hunter 2.4a item 1, review): 3 bad-jenis calls from 3 addresses
	# write one line, in bpt.replikasi.log with the first IP, none in bpt.perangkat.log; the next line carries
	# `ditahan` 2 (a stranger looping it from many IPs must not roll the audit log away)
	replikasi.reset_tolak()
	awal_p, awal_r = ukuran(jalur_log), ukuran(jalur_replikasi)
	for i in range(3):
		with _gerbang_uji(gerbang, ip=f"203.0.113.{20 + i}"):
			frappe.set_user("Guest")
			try:
				_harus(
					lambda: aktivasi(kode=tak_ada, jenis="X", csr=csr_ec, versi_agen="1.0.0"),
					frappe.ValidationError,
					TEKS_PARAM,
				)
			finally:
				frappe.set_user("Administrator")
	baris_r = [b for b in sejak(jalur_replikasi, awal_r).splitlines() if '"hasil":"tolak:parameter"' in b]
	n_p = sejak(jalur_log, awal_p).count('"hasil":"tolak:parameter"')
	assert (n_p, len(baris_r)) == (0, 1), f"3 calls from 3 IPs wrote {n_p} perangkat, {len(baris_r)} replikasi lines"
	assert '"ip":"203.0.113.20"' in baris_r[0], f"the line lost the caller's IP: {baris_r[0]}"
	frappe.cache.delete(replikasi.kunci_tolak("perangkat-parameter", ""))  # the window ends: the next line writes
	awal_r = ukuran(jalur_replikasi)
	_harus(lambda: panggil(kode=tak_ada, jenis="X", csr=csr_ec), frappe.ValidationError, TEKS_PARAM)
	baris_r = [b for b in sejak(jalur_replikasi, awal_r).splitlines() if '"hasil":"tolak:parameter"' in b]
	assert len(baris_r) == 1 and '"ditahan":2' in baris_r[0], f"the held-back count is lost: {baris_r}"
	assert gagal_ip() == 0, "a parameter refusal counted as a failed code"
	for i in range(3):
		frappe.cache.delete(_kunci_gagal(f"ip:203.0.113.{20 + i}"))

	# the gate header and the session (leak-hunter L1, L2): refused, never counted, the code not spent
	t6 = baru()
	for apa, kw, alasan in (
		("no gate header", {"gerbang_kirim": None}, "perangkat:gerbang"),
		("a wrong gate header", {"gerbang_kirim": "x" * 48}, "perangkat:gerbang"),
		("a non-Guest session", {"sesi": "Administrator"}, "perangkat:sesi"),
	):
		replikasi.reset_tolak()
		e = _harus(lambda: panggil(kode=t6.kode, jenis="BPT", csr=csr_ec, **kw), frappe.PermissionError)
		assert sebab(e) == f"tolak:{alasan}", f"{apa}: refused by {sebab(e)!r}"
	with replikasi.konfig_uji(bpt_perangkat_gerbang="x" * 31):
		replikasi.reset_tolak()
		e = _harus(
			lambda: panggil(kode=t6.kode, jenis="BPT", csr=csr_ec, gerbang_kirim="x" * 31), frappe.PermissionError
		)
	assert sebab(e) == "tolak:perangkat:gerbang-config", sebab(e)
	assert gagal_ip() == 0 and status(t6.nama) == STATUS[0], "a gate refusal counted or spent the code"

	# batas: 5 failed codes from one address, then even a good code is 429; then the site-wide counter
	reset()
	for _ in range(GAGAL_IP[0]):
		_harus(lambda: panggil(kode=tak_ada, jenis="BPT", csr=csr_ec), frappe.PermissionError, TEKS_KODE)
	_harus(lambda: panggil(kode=t6.kode, jenis="BPT", csr=csr_ec), frappe.RateLimitExceededError, TEKS_BATAS)
	assert status(t6.nama) == STATUS[0], "a rate-limited call spent the code"
	reset()
	# the site cap (Task 2.4a item 2): 100 an hour, so 20 bad codes from 4 addresses no longer lock out every PC;
	# tripping it writes its own throttled audit line
	assert GAGAL_SITUS == (100, 3600), GAGAL_SITUS
	replikasi.reset_tolak()
	awal_r = ukuran(jalur_replikasi)
	frappe.cache.incrby(_kunci_gagal("situs"), GAGAL_SITUS[0])
	_harus(lambda: panggil(kode=t6.kode, jenis="BPT", csr=csr_ec), frappe.RateLimitExceededError, TEKS_BATAS)
	assert '"hasil":"tolak:batas-situs"' in sejak(jalur_replikasi, awal_r), "the site cap tripped with no audit line"
	reset()

	# belum: no CA, a missing file, a readable bundle, another mode: a plain 503 response (no exception, so no Error
	# Log snapshot of the code), nothing written, the code still usable
	def belum(apa):
		frappe.local.response.pop("http_status_code", None)
		frappe.set_user("Guest")
		try:
			with _gerbang_uji(gerbang):
				hasil = aktivasi(kode=t6.kode, jenis="BPT", csr=csr_ec, versi_agen="1.0.0")
			kode_http = frappe.local.response.pop("http_status_code", None)
			pesan = json.dumps(frappe.local.message_log, default=str)
		finally:
			frappe.set_user("Administrator")
			frappe.clear_messages()
		assert hasil is None and kode_http == 503 and TEKS_BELUM in pesan, f"{apa}: {hasil!r} {kode_http} {pesan}"

	def baris_belum() -> int:
		isi = "".join(open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")))
		return isi.count('"hasil":"tolak:belum"')

	jumlah = (frappe.db.count("User"), frappe.db.count(DOCTYPE))
	galat_awal = frappe.db.count("Error Log")
	replikasi.reset_tolak()
	belum_awal = baris_belum()
	os.chmod(bundel, 0o644)
	try:
		belum("a bundle readable by others")
	finally:
		os.chmod(bundel, 0o600)
	for apa, nilai in (
		("bpt_ca_perangkat unset", {"bpt_ca_perangkat": None}),
		("a missing file", {"bpt_ca_perangkat": os.path.join(folder, "tidak-ada.pem")}),
		("mode tunggal", {"bpt_mode": "tunggal"}),
	):
		with replikasi.konfig_uji(**nilai):
			belum(apa)
	# four 503s inside a minute: one throttled audit line (fold-in from the 2.2a review)
	assert baris_belum() - belum_awal == 1, f"4 belum wrote {baris_belum() - belum_awal} audit lines, want 1"
	assert frappe.db.count("Error Log") == galat_awal, "a 503 wrote an Error Log row"
	for k in (t6.kode, t6.kode.replace("-", "")):
		assert not frappe.db.sql("select name from `tabError Log` where error like %s limit 1", f"%{k}%"), (
			"an Error Log row holds an activation code"
		)
	assert ca_siap() is True, "ca_siap() with a good bundle in mode sumber"
	with replikasi.konfig_uji(bpt_ca_perangkat=None):
		assert ca_siap() is False, "ca_siap() without a CA"
	assert (frappe.db.count("User"), frappe.db.count(DOCTYPE)) == jumlah and status(t6.nama) == STATUS[0]
	panggil(kode=t6.kode, jenis="BPT", csr=csr_ec)
	assert status(t6.nama) == "Aktif", "the code did not survive the 503s"

	# audit
	_harus(lambda: audit(kode="x"), ValueError)
	isi = open(jalur_log).read()[awal_log:] if os.path.exists(jalur_log) else ""
	baris = [frappe.parse_json(b[b.index("{") :]) for b in isi.splitlines() if "{" in b]
	assert baris, "no audit line in bpt.perangkat.log"
	for b in baris:
		assert {"hasil", "id", "ip", "jenis"} <= set(b), f"audit line without hasil/id/ip/jenis: {b}"
		assert b["hasil"] in ("tambah", "ok") or b["hasil"].startswith("tolak:") or b.get("sebab") == "akun", b
	hasil = {b["hasil"] for b in baris}
	# tolak:parameter is in bpt.replikasi.log now, throttled (item 1 above)
	assert {"tambah", "ok", "tolak:kode", "tolak:csr", "tolak:nonaktif"} <= hasil, hasil
	assert "tolak:parameter" not in hasil, "aktivasi's parameter refusal is in bpt.perangkat.log again"
	larangan = ["BEGIN CERTIFICATE REQUEST", *rahasia]
	larangan += [k for k in kode_terbit] + [k.replace("-", "") for k in kode_terbit]
	larangan += [x for c in csr_dipakai for x in c.splitlines() if len(x) == 64]
	assert not [x for x in larangan if x in isi], "the audit log holds a code, a secret or a CSR"

	# galat (follow-ups Task 3; last: `_tanpa_galat` rolls back the whole transaction): an unexpected error inside
	# `_aktivasi`, after the account was made (`terbitkan` raising), is rolled back, answered 417 TEKS_GAGAL, audited
	# `galat` with the class name only (never its text), and writes no Error Log row
	reset()
	t = baru()
	pc_email = None
	galat_awal = frappe.db.count("Error Log")
	awal_p = ukuran(jalur_log)
	terbitkan_asli = globals()["terbitkan"]

	def rusak(*a, **k):
		nonlocal pc_email
		pc_email = frappe.db.get_value("User", {"email": ("like", f"%{t.nama.lower()}@pc-bpt.invalid")}, "name")
		raise RuntimeError("galat uji: rahasia-aktivasi")

	globals()["terbitkan"] = rusak
	try:
		e = _harus(lambda: panggil(kode=t.kode, jenis="BPT", csr=csr_ec), frappe.ValidationError, TEKS_GAGAL)
		pesan = json.dumps(frappe.local.message_log, default=str)
	finally:
		globals()["terbitkan"] = terbitkan_asli
		frappe.clear_messages()
	assert type(e) is frappe.ValidationError and "rahasia-aktivasi" not in str(e) + pesan, f"{type(e).__name__} {e}"
	assert pc_email, "the fault was not injected after the account step"
	surel = frappe.db.get_value("User", pc_email, "name")
	assert not surel and not frappe.db.exists(DOCTYPE, t.nama), "the failed activation was not rolled back"
	# app.py's handler (which logs a >= 500 with the frames' locals) is not reached in process: the real proof is
	# `type(e) is frappe.ValidationError` above, a 417, which Frappe never logs; the count is a second look
	assert frappe.db.count("Error Log") <= galat_awal, "an unexpected aktivasi error wrote an Error Log row"
	assert not frappe.db.sql("select name from `tabError Log` where error like %s limit 1", "%rahasia-aktivasi%")
	tulis = [frappe.parse_json(b[b.index("{") :]) for b in sejak(jalur_log, awal_p).splitlines() if "{" in b]
	galat = [b for b in tulis if b["hasil"] == "galat"]
	assert len(galat) == 1 and galat[0]["galat"] == "RuntimeError" and galat[0]["nama"] == t.nama, tulis
	assert "sebab" not in galat[0] and "rahasia-aktivasi" not in sejak(jalur_log, awal_p), galat[0]


# ---------- bench helpers of the HTTP tests (tools/uji_perangkat.sh, tools/e2e_salinan.sh checks 8 and 10) ----------
# Never whitelisted. They change the real site config and commit, so only on a dev test site in real mode sumber.

LAMA_UJI = "uji_perangkat_lama.json"  # the config before the run, in the device CA folder
BARIS_UJI = "uji_perangkat_baris"  # the rows the run made, one name a line
SPBE_UJI = "uji_perangkat_spbe"  # the test SPBEs the run made, one code a line
KONFIG_UJI = ("bpt_ca_perangkat", "bpt_perangkat_gerbang")


def _uji_boleh() -> None:
	from bpt.replikasi import sumber

	sumber.cek_gerbang_boleh(frappe.local.site, frappe.conf)
	assert frappe.conf.get("bpt_mode") == "sumber", f"{frappe.local.site}: the real bpt_mode must be sumber"


def _tulis_baru(jalur: str, isi: str) -> None:
	fd = os.open(jalur, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
	with os.fdopen(fd, "w") as f:
		f.write(isi)


def _uji_bersih_batas() -> None:
	frappe.cache.delete_keys("bpt_perangkat_gagal:")
	frappe.cache.delete_keys("bpt_perangkat_batas:")
	# spbe.kirim's counters of the test SPBEs (UJI-...) and their PC accounts (spbe-uji-...) only: a shared cloud's
	# real daily caps stay
	frappe.cache.delete_keys("bpt_spbe_batas:spbe-uji-")
	frappe.cache.delete_keys("bpt_spbe_harian:UJI-")
	replikasi.reset_tolak()


def _uji_siapkan(folder: str) -> str:
	"""The run's device config from a `tools/ca_perangkat.sh` folder: `bpt_ca_perangkat` = its bundle, the gate secret
	read from its `gerbang_perangkat` (never an argument); the values before go to `LAMA_UJI` (0600) for
	`_uji_bersihkan`. Clears the aktivasi failure counters and the throttle windows (a rerun within 10 minutes).
	bench --site cloud.localhost execute bpt.perangkat._uji_siapkan --args "['<folder>']" """
	from frappe.installer import update_site_config

	_uji_boleh()
	folder = os.path.realpath(folder)
	lama = os.path.join(folder, LAMA_UJI)
	assert not os.path.lexists(lama), f"{lama} exists: run _uji_bersihkan first"
	bundel = os.path.join(folder, "bpt_ca_perangkat.pem")
	assert os.path.isfile(bundel), f"no {bundel}: run tools/ca_perangkat.sh root and turunan"
	with open(os.path.join(folder, "gerbang_perangkat")) as f:
		gerbang = f.read().strip()
	assert len(gerbang) >= 32, "gerbang_perangkat must hold 32+ characters"
	_tulis_baru(lama, json.dumps({k: frappe.conf.get(k) for k in KONFIG_UJI}))
	update_site_config("bpt_ca_perangkat", bundel)
	update_site_config("bpt_perangkat_gerbang", gerbang)
	_uji_bersih_batas()
	return "siap"


def _uji_tambah(kode_bpt: str, jenis: str, keluar: str) -> str:
	"""A PC row Menunggu aktivasi on the BPT `kode_bpt` (`tambah` as Administrator); its dashed code is written to
	`keluar` (0600, a new file) and its name to `BARIS_UJI` beside the run's bundle. Returns the row's name.
	For jenis SPBE `kode_bpt` is a test SPBE's code (`UJI-` + letters, digits, `-`): made when missing (MOR 3) and
	listed in `SPBE_UJI` for `_uji_bersihkan`."""
	_uji_boleh()
	folder = os.path.dirname(frappe.conf.get("bpt_ca_perangkat") or "")
	assert folder and os.path.exists(os.path.join(folder, LAMA_UJI)), "run _uji_siapkan first"
	frappe.set_user("Administrator")
	if jenis == "SPBE":
		assert re.fullmatch(r"UJI-[A-Z0-9-]{1,16}", kode_bpt), f"a test SPBE's code is UJI-..., not {kode_bpt}"
		if not frappe.db.exists("SPBE", kode_bpt):
			_spbe_uji(kode_bpt)
			_tambah_baris(os.path.join(folder, SPBE_UJI), kode_bpt)
		pf = kode_bpt
	else:
		pf = frappe.db.get_value("Plant Floor", {"bpt_kode": kode_bpt}, "name")
		assert pf, f"no Plant Floor with bpt_kode {kode_bpt}"
	t = tambah(pf, jenis)
	_tulis_baru(keluar, t["kode"] + "\n")  # before the commit: a bad path leaves no row
	_tambah_baris(os.path.join(folder, BARIS_UJI), t["nama"])
	frappe.db.commit()
	return t["nama"]


def _tambah_baris(jalur: str, nama: str) -> None:
	fd = os.open(jalur, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
	with os.fdopen(fd, "a") as f:
		f.write(nama + "\n")


MASSAL_MAKS = 1200  # PCs of one kind per `_uji_massal` run (the load test goes up to 1200)
MASSAL_COMMIT = 50  # PCs per commit: a crash leaves a partial run that `_uji_bersihkan` removes
# a PC folder as `tools/pc_tiruan.py aktivasi` writes it: agen-lokasi's `uji_beban.muat_pc` reads the first four,
# pc_tiruan's `lapor`/`perpanjang` want all six
# the BPTs PC BPTs go to: sample ones only, so an opted-in real cloud never gets PC accounts at a tenant's BPT
MASSAL_LANTAI = {"bpt_kode": ["is", "set"], "bpt_jenis": "BPT", "bpt_nonaktif": 0, "bpt_data_contoh": 1}
BERKAS_MASSAL = ("token", "sertifikat.pem", "kunci.pem", "klien.pem", "rantai.pem", "nama")


def _uji_massal(jumlah_bpt: int, jumlah_spbe: int, keluar: str) -> dict:
	"""Many activated PCs at once for the load test (agen-lokasi `tools/uji_beban.py`), in process: per PC `tambah`
	then `aktivasi`'s own identity step (`_aktifkan`) with a fresh EC P-256 key and CSR; only the HTTP parts (gate
	header, failure counters) are skipped. PC BPTs round robin over the active sample BPTs (`bpt_data_contoh` 1;
	none and jumlah_bpt > 0 is refused), each SPBE PC on its own test SPBE `UJI-B0001`... `keluar` must be a new
	folder (0700) outside what the web server serves (`pasang._di_publik`): per PC `bpt-NNN`/`spbe-NNN` (0700) holding
	`BERKAS_MASSAL`, each 0600, as `tools/pc_tiruan.py aktivasi` writes them. Rows and SPBEs are listed beside the bundle for `_uji_bersihkan`. After `_uji_siapkan`.
	Commits every MASSAL_COMMIT PCs: a crash mid-run rolls back up to 49 PCs made since the last commit, but their
	credential folders stay under `keluar` (dead credentials: no row or account behind them); a rerun needs a new
	`keluar` anyway.
	bench --site cloud.localhost execute bpt.perangkat._uji_massal --args "[100, 100, '<new folder>']" """
	_uji_boleh()
	folder = os.path.dirname(frappe.conf.get("bpt_ca_perangkat") or "")
	assert folder and os.path.exists(os.path.join(folder, LAMA_UJI)), "run _uji_siapkan first"
	return _massal(jumlah_bpt, jumlah_spbe, keluar, folder)


def _massal(jumlah_bpt: int, jumlah_spbe: int, keluar: str, folder: str) -> dict:
	"""`_uji_massal` without its site guard (`_check_massal` runs it on a faked cloud); `folder` gets the lists."""
	for n in (jumlah_bpt, jumlah_spbe):
		assert type(n) is int and 0 <= n <= MASSAL_MAKS, f"jumlah must be an int 0..{MASSAL_MAKS}, not {n!r}"
	assert jumlah_bpt + jumlah_spbe >= 1, "nothing to make: jumlah_bpt + jumlah_spbe must be 1 or more"
	from bpt import pasang

	keluar = os.path.abspath(keluar)
	assert not os.path.lexists(keluar), f"{keluar} exists: give a new folder"
	# tokens and private keys: a folder nginx serves (sites/<site>/public, sites/assets) would publish them
	assert not pasang._di_publik(keluar), f"{keluar} is served by the web server: pick a folder outside sites/"
	lantai = frappe.get_all("Plant Floor", filters=MASSAL_LANTAI, order_by="name", pluck="name")
	assert lantai or not jumlah_bpt, (
		"no active sample BPT (bpt_data_contoh 1) with a bpt_kode: run seed_demo, or ask for jumlah_bpt 0"
	)
	ca = _muat_ca()
	rantai_pem = rantai(ca)
	os.mkdir(keluar, 0o700)
	os.chmod(keluar, 0o700)  # mkdir's mode is masked by the umask
	frappe.set_user("Administrator")
	tugas = [("BPT", i) for i in range(jumlah_bpt)] + [("SPBE", i) for i in range(jumlah_spbe)]
	# Frappe refuses a User insert ("Throttled") once more than `throttle_user_limit` (60) were made in the last hour;
	# raised for this process only (frappe.local.conf, never site_config), the real `aktivasi` keeps it
	batas_asli = frappe.local.conf.get("throttle_user_limit")
	frappe.local.conf["throttle_user_limit"] = frappe.db.get_creation_count("User", 60) + len(tugas) + 60
	try:
		_massal_buat(tugas, lantai, keluar, folder, ca, rantai_pem)
	finally:
		if batas_asli is None:
			frappe.local.conf.pop("throttle_user_limit", None)
		else:
			frappe.local.conf["throttle_user_limit"] = batas_asli
	return {"bpt": jumlah_bpt, "spbe": jumlah_spbe, "keluar": keluar}


def _massal_buat(tugas: list, lantai: list, keluar: str, folder: str, ca, rantai_pem: str) -> None:
	from cryptography.hazmat.primitives import serialization

	for urut, (jenis, i) in enumerate(tugas, 1):
		if jenis == "SPBE":
			lokasi = f"UJI-B{i + 1:04d}"
			if not frappe.db.exists("SPBE", lokasi):
				_spbe_uji(lokasi)
				_tambah_baris(os.path.join(folder, SPBE_UJI), lokasi)
		else:
			lokasi = lantai[i % len(lantai)]
		t = tambah(lokasi, jenis)
		_tambah_baris(os.path.join(folder, BARIS_UJI), t["nama"])
		pl = frappe.db.get_value(DOCTYPE, t["nama"], ["name", "jenis", "plant_floor", "spbe"], as_dict=True)
		kunci, csr = _csr_uji("ec")
		baris = {"id": secrets.token_hex(8), "ip": "", "jenis": jenis, "nama": pl.name}
		jawab, email = _aktifkan(pl, jenis, cek_csr(csr), "1.0.0", ca, baris)
		d = os.path.join(keluar, f"{jenis.lower()}-{i + 1:03d}")
		os.mkdir(d, 0o700)
		os.chmod(d, 0o700)
		pkcs8 = (serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
		_tulis_baru(os.path.join(d, "token"), f"{jawab['api_key']}:{jawab['api_secret']}\n")
		_tulis_baru(os.path.join(d, "sertifikat.pem"), jawab["sertifikat"])
		_tulis_baru(os.path.join(d, "kunci.pem"), kunci.private_bytes(*pkcs8).decode())
		_tulis_baru(os.path.join(d, "klien.pem"), jawab["sertifikat"] + rantai_pem)
		_tulis_baru(os.path.join(d, "rantai.pem"), rantai_pem)
		_tulis_baru(os.path.join(d, "nama"), pl.name + "\n")
		audit(hasil="ok", user=email, uji="massal", **baris)
		if urut % MASSAL_COMMIT == 0:
			frappe.db.commit()
	frappe.db.commit()


def _check_massal() -> str:
	"""`_uji_massal`'s core on a faked cloud with a throwaway CA (as `_check_aktivasi`): 2 BPT + 2 SPBE PCs into a
	temp folder, file modes, each leaf's SHA-256 equals its row's `sidik`, the token is the account's, `jaga` passes
	with the PC's certificate, the argument refusals. Rolled back, folder removed. Needs seed_demo.
	Run: bench --site bpt.localhost execute bpt.perangkat._check_massal"""
	import shutil
	import tempfile

	_boleh_cek(frappe.local.site, frappe.conf)
	assert frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "name"), "no SMD Plant Floor: run seed_demo first"
	folder = tempfile.mkdtemp()
	gerbang = secrets.token_hex(24)
	req_asli = getattr(frappe.local, "request", None)
	replikasi.reset_tolak()
	try:
		bundel = _ca_uji(folder)
		with (
			replikasi.konfig_uji(bpt_mode="sumber", bpt_ca_perangkat=bundel, bpt_perangkat_gerbang=gerbang),
			_tanpa_commit(),
		):
			_uji_massal_cek(folder, gerbang)
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		replikasi.reset_tolak()
		shutil.rmtree(folder, ignore_errors=True)
	return "ok"


def _uji_massal_cek(folder: str, gerbang: str) -> None:
	from cryptography import x509
	from cryptography.hazmat.primitives import serialization
	from frappe.utils.password import get_decrypted_password

	keluar = os.path.join(folder, "pc")
	if frappe.conf.get("bpt_mode") != "sumber":
		# the bench entry point's guard (`_uji_boleh`); on a real sumber test site it could run for real, so not there
		_harus(lambda: _uji_massal(1, 0, keluar), AssertionError)
	for salah in ((0, 0), (-1, 1), (1, MASSAL_MAKS + 1), (True, 0), ("1", 0)):
		_harus(lambda s=salah: _massal(*s, keluar, folder), AssertionError)
	_harus(lambda: _massal(1, 0, folder, folder), AssertionError, "exists")
	# a folder the web server serves (leak-hunter, follow-ups Task 3): tokens and keys would be public
	situs_dir = os.path.abspath(frappe.get_site_path(".."))
	for publik in (frappe.get_site_path("public", "files", "pc-uji"), os.path.join(situs_dir, "assets", "pc-uji")):
		_harus(lambda p=publik: _massal(0, 1, p, folder), AssertionError, "served by the web server")
		assert not os.path.lexists(publik), f"a refused run made {publik}"
	# PC BPTs go to sample BPTs only; none of them: refused before anything is made (SPBE-only still fine)
	assert MASSAL_LANTAI.get("bpt_data_contoh") == 1, MASSAL_LANTAI
	asli = dict(MASSAL_LANTAI)
	MASSAL_LANTAI["name"] = "Tidak Ada BPT Contoh"
	try:
		_harus(lambda: _massal(1, 0, keluar, folder), AssertionError, "no active sample BPT")
	finally:
		MASSAL_LANTAI.clear()
		MASSAL_LANTAI.update(asli)
	assert not os.path.lexists(keluar), "a refused run must make no folder"

	batas = frappe.local.conf.get("throttle_user_limit")
	hasil = _massal(2, 2, keluar, folder)
	assert hasil == {"bpt": 2, "spbe": 2, "keluar": keluar}, hasil
	assert frappe.local.conf.get("throttle_user_limit") == batas, "throttle_user_limit was not put back"
	assert stat.S_IMODE(os.stat(keluar).st_mode) == 0o700, "the output folder is not 0700"
	assert sorted(os.listdir(keluar)) == ["bpt-001", "bpt-002", "spbe-001", "spbe-002"], os.listdir(keluar)
	with open(os.path.join(folder, BARIS_UJI)) as f:
		nama = [b.strip() for b in f]
	assert len(nama) == 4, f"BARIS_UJI lists {nama}, want the 4 rows"
	rantai_pem = rantai()
	spki = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
	pc = {}
	for sub in sorted(os.listdir(keluar)):
		d = os.path.join(keluar, sub)
		assert stat.S_IMODE(os.stat(d).st_mode) == 0o700, d
		assert sorted(os.listdir(d)) == sorted(BERKAS_MASSAL), os.listdir(d)
		isi = {}
		for b in BERKAS_MASSAL:
			assert stat.S_IMODE(os.stat(os.path.join(d, b)).st_mode) == 0o600, (d, b)
			with open(os.path.join(d, b)) as f:
				isi[b] = f.read()
		sidik = _sidik_pem(isi["sertifikat.pem"])
		row = frappe.db.get_value(
			DOCTYPE, {"sidik": sidik}, ["name", "jenis", "status", "user", "plant_floor", "spbe"], as_dict=True
		)
		assert row and row.status == "Aktif" and row.name in nama, f"{sub}: no Aktif row with its leaf's sidik"
		assert row.jenis == ("BPT" if sub.startswith("bpt") else "SPBE"), (sub, row.jenis)
		key, secret = isi["token"].strip().split(":")
		assert frappe.db.get_value("User", row.user, "api_key") == key, f"{sub}: token key is not the account's"
		assert get_decrypted_password("User", row.user, "api_secret") == secret, f"{sub}: token secret differs"
		assert isi["klien.pem"] == isi["sertifikat.pem"] + rantai_pem, f"{sub}: klien.pem is not leaf + chain"
		assert isi["rantai.pem"] == rantai_pem and isi["nama"] == row.name + "\n", f"{sub}: rantai.pem or nama"
		assert isi["kunci.pem"].startswith("-----BEGIN PRIVATE KEY-----"), f"{sub}: kunci.pem is not PKCS#8"
		kunci = serialization.load_pem_private_key(isi["kunci.pem"].encode(), None)
		leaf = x509.load_pem_x509_certificate(isi["sertifikat.pem"].encode())
		assert kunci.public_key().public_bytes(*spki) == leaf.public_key().public_bytes(*spki), f"{sub}: key"
		pc[sub] = frappe._dict(row, sidik=sidik)
	assert pc["bpt-001"].plant_floor != pc["bpt-002"].plant_floor, "PC BPTs must spread over the BPTs"
	for sub in ("bpt-001", "bpt-002"):
		assert frappe.db.get_value("Plant Floor", pc[sub].plant_floor, "bpt_data_contoh") == 1, f"{sub}: a real BPT"
	assert (pc["spbe-001"].spbe, pc["spbe-002"].spbe) == ("UJI-B0001", "UJI-B0002"), "one test SPBE per PC"
	for sub in ("bpt-001", "spbe-001"):
		frappe.set_user(pc[sub].user)
		try:
			with _gerbang_uji(gerbang), _sidik_uji(pc[sub].sidik):
				j = jaga(pc[sub].jenis)
		finally:
			frappe.set_user("Administrator")
		assert j.nama == pc[sub].name and j.lama is False, f"{sub}: jaga answered {j}"


def _uji_bersihkan(folder: str) -> str:
	"""Undo a run: the rows named in `BARIS_UJI` (flag set) and their PC accounts. Then the config from `LAMA_UJI`. Tolerates a run that never
	started: no files, nothing changed."""
	from frappe.installer import update_site_config
	from frappe.sessions import clear_sessions

	_uji_boleh()
	folder = os.path.realpath(folder)
	jalur_baris, jalur_lama = os.path.join(folder, BARIS_UJI), os.path.join(folder, LAMA_UJI)
	nama = []
	if os.path.isfile(jalur_baris):
		with open(jalur_baris) as f:
			nama = [b.strip() for b in f if re.fullmatch(r"PL-[0-9]{5,9}", b.strip())]
	retest = 0
	for n in nama:
		user = frappe.db.get_value(DOCTYPE, n, "user")
		if user and user.endswith("@pc-bpt.invalid"):
			retest += _uji_hapus_retest(user)
		if frappe.db.exists(DOCTYPE, n):
			asal = frappe.flags.bpt_perangkat
			frappe.flags.bpt_perangkat = True
			try:
				# a PC that just reported counts as working and is not deleted (`hapus_ikutan`)
				frappe.db.set_value(DOCTYPE, n, "status", "Dicabut")
				frappe.delete_doc(DOCTYPE, n, ignore_permissions=True, force=True)
			finally:
				frappe.flags.bpt_perangkat = asal
		if user and user.endswith(("@pc-bpt.invalid", "@pc-spbe.invalid")) and frappe.db.exists("User", user):
			clear_sessions(user, force=True)
			frappe.delete_doc("User", user, ignore_permissions=True, force=True)
	# the test SPBEs (after their PC rows, which link them) and what spbe.kirim stored for them
	from bpt.peran import SPBE_DATA

	jalur_spbe = os.path.join(folder, SPBE_UJI)
	spbe = []
	if os.path.isfile(jalur_spbe):
		with open(jalur_spbe) as f:
			spbe = [b.strip() for b in f if re.fullmatch(r"UJI-[A-Z0-9-]{1,16}", b.strip())]
	for s in spbe:
		for dt in SPBE_DATA:  # all seven: rows of the retired jenis stored before 2026-11-17 too
			for n in frappe.get_all(dt, filters={"spbe": s}, pluck="name"):
				frappe.delete_doc(dt, n, ignore_permissions=True, force=True)
		if frappe.db.exists("SPBE", s):
			frappe.delete_doc("SPBE", s, ignore_permissions=True, force=True)
	frappe.db.commit()
	if os.path.lexists(jalur_spbe):
		os.remove(jalur_spbe)
	pulih = os.path.isfile(jalur_lama)
	if pulih:
		with open(jalur_lama) as f:
			lama = json.load(f)
		for k in KONFIG_UJI:
			update_site_config(k, "None" if lama.get(k) is None else lama[k])  # "None" removes the key
		os.remove(jalur_lama)
	if os.path.lexists(jalur_baris):
		os.remove(jalur_baris)
	_uji_bersih_batas()
	return (
		f"bersih: {len(nama)} PC dihapus, {retest} retest dihapus, {len(spbe)} SPBE dihapus, "
		f"konfig {'dipulihkan' if pulih else 'tidak diubah'}"
	)


UJI_TABUNG = "UJI-"  # a test PC's cylinder codes (agen-lokasi's integration test): only these are ever deleted


def _uji_hapus_retest(user: str) -> int:
	"""The retests a test PC posted through `retest.kirim` (key `<user>:<id_mesin>`), their Files (the photos of
	`kamera.unggah`) and the `UJI-` cylinders they made that no other retest references. Returns the retests deleted."""
	awalan = user + ":"
	baris = frappe.db.sql(
		"select name, tabung from `tabRetest Tabung` where left(id_mesin, %s) = %s",
		(len(awalan), awalan),
		as_dict=True,
	)
	for b in baris:
		for f in frappe.get_all(
			"File", filters={"attached_to_doctype": "Retest Tabung", "attached_to_name": b.name}, pluck="name"
		):
			frappe.delete_doc("File", f, ignore_permissions=True, force=True)
		frappe.delete_doc("Retest Tabung", b.name, ignore_permissions=True, force=True)
	for t in {b.tabung for b in baris}:
		if t and t.startswith(UJI_TABUNG) and not frappe.db.exists("Retest Tabung", {"tabung": t}):
			frappe.delete_doc("Tabung LPG", t, ignore_permissions=True, force=True)
	return len(baris)


def _uji_retest(id_mesin: str) -> dict | None:
	"""A test PC's retest as agen-lokasi's integration test checks it (read only): the retest whose key ends in
	`:<id_mesin>` and belongs to a PC row of this run (`BARIS_UJI`), with its trail and the SHA-256 of each File on it.
	bench --site cloud.localhost execute bpt.perangkat._uji_retest --args "['<id_mesin>']" """
	from bpt.retest import POLA_UUID7

	_uji_boleh()
	folder = os.path.dirname(frappe.conf.get("bpt_ca_perangkat") or "")
	jalur = os.path.join(folder, BARIS_UJI)
	assert folder and os.path.isfile(jalur), "no test PC listed: run _uji_siapkan and _uji_tambah first"
	assert isinstance(id_mesin, str) and POLA_UUID7.fullmatch(id_mesin), "id_mesin must be a UUIDv7"
	with open(jalur) as f:
		nama = [b.strip() for b in f if re.fullmatch(r"PL-[0-9]{5,9}", b.strip())]
	user = frappe.get_all(DOCTYPE, filters={"name": ["in", nama or [""]]}, pluck="user")
	kunci = [f"{u}:{id_mesin}" for u in user if u]
	if not kunci:
		return None
	r = frappe.get_all(
		"Retest Tabung",
		filters={"id_mesin": ["in", kunci]},
		fields=[
			"name",
			"plant_floor",
			"tabung",
			"kelas",
			"berat_aktual",
			"kamera_status",
			"kamera_no_seri",
			"kamera_produksi",
			"kamera_cocok",
			"foto_sidik",
		],
	)
	if not r:
		return None
	r = r[0]
	berkas = []
	for f in frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Retest Tabung", "attached_to_name": r.name},
		fields=["name", "file_name", "is_private"],
		order_by="file_name",
	):
		isi = frappe.get_doc("File", f.name).get_content()
		berkas.append(
			{"file_name": f.file_name, "is_private": f.is_private, "sha256": hashlib.sha256(isi).hexdigest()}
		)
	jejak = frappe.get_all(
		"Jejak Proses Tabung",
		filters={"parent": r.name, "parenttype": "Retest Tabung"},
		fields=["langkah", "asal", "hasil"],
		order_by="langkah",
	)
	return {
		**{k: r[k] for k in r if k != "foto_sidik"},
		"bpt_kode": frappe.db.get_value("Plant Floor", r.plant_floor, "bpt_kode"),
		"foto": json.loads(r.foto_sidik or "[]"),
		"jejak": [dict(j) for j in jejak],
		"berkas": berkas,
	}


def _harus_ditolak(fungsi, apa: str) -> None:
	try:
		fungsi()
	except frappe.PermissionError as e:
		assert "hanya diubah oleh sistem" in str(e), f"{apa}: another refusal text: {e}"
	else:
		raise AssertionError(f"{apa} of a Perangkat Lokasi without the flag must be refused: run migrate")
