"""Site PC updates controlled from the cloud (design `docs/superpowers/specs/2026-12-16-pembaruan-pc-design.md`, wire
format `2026-12-16-kontrak-pembaruan-v1.md`). Our team pulls a signed release from GitHub (`tarik`), marks it Siap
(`status`), points one PC at it (`atur`, `sekarang`) or makes it the default for every PC of its kind (`bawaan`), and
can pause everything (`jeda`) or move the nightly window (`setelan`). Each PC learns its effective target in its
`lapor` answer (`jawaban`), downloads it through the device door `perangkat.unduh` and reports the result back
(`terima_lapor`).

Trust: the cloud never vouches for a release. A release is Abel's: CI attaches `manifest.json` unsigned, Abel signs it
offline with raw Ed25519 (`tools/tanda.py` in spbe-gate) and uploads `manifest.json.sig`. `verifikasi` checks that
signature against `KUNCI_PUBLIK` (pinned here and in agen-lokasi) before it parses a byte, and the PC checks it again.
A compromised cloud can only choose or hold back among signed, newer releases.

Who: every method is mode sumber only, Administrator or a System Manager by its own Has Role rows (`bengkel._jaga`;
on the cloud both sign in with an OTP and their tokens are refused), a per-user call counter, an audit line in
`logs/bpt.perangkat.log` and a Riwayat Pembaruan PC row. Rilis Perangkat, Setelan Rilis and Riwayat Pembaruan PC
refuse any write without this module's flag. None of them is replicated (not in `skema`)."""

import base64
import binascii
import hashlib
import json
import os
import re
import secrets
import uuid
from datetime import datetime

import frappe
from frappe.utils import now_datetime

from bpt import perangkat, replikasi
from bpt.replikasi import akun

CABANG_RILIS = "dev"  # spbe-gate tags its releases on dev (additions 2026-12-20 A); CI writes `cabang` only then
PRODUK = {"spbe-gate": "SPBE"}  # product -> the Perangkat Lokasi `jenis` it installs on (PC BPT later: "pc-bpt")
JENIS_PRODUK = {j: p for p, j in PRODUK.items()}
# The GitHub repo whose (published) releases carry the product, when site config `bpt_rilis_repo` names none.
# spbe-gate is public and its bundle holds the private agen-lokasi, so its CI makes only draft releases, which a
# read-only token cannot read: the signed set is published in the private release repo below (Abel 2026-12-20).
REPO = {"spbe-gate": "delta-anugrah/perta-pas-rilis"}
KONFIG_REPO = "bpt_rilis_repo"
POLA_REPO = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")
BAWAAN = {"spbe-gate": "bawaan_spbe_gate"}  # the Setelan Rilis field holding the product's default target
# Raw Ed25519 public keys (32 bytes, standard base64), contract 1.1. A signature is valid when ANY of them verifies it,
# so a key rotates by shipping the new one beside the old. Keep in step with agen-lokasi's pinned tuple.
KUNCI_PUBLIK = (
	"wBAolald7op5MMeHl5EmFwvyI3hB+XoEeN17OZ/y47I=",  # Abel's release key (2026-12-20)
)
TOKEN = "bpt_github_rilis_token"  # site config: a read-only GitHub token (Kunci API), only on the cloud
DOCTYPE = "Rilis Perangkat"
SETELAN = "Setelan Rilis"
RIWAYAT = "Riwayat Pembaruan PC"
STATUS = ("Uji", "Siap", "Ditarik")
PINDAH = {"Uji": ("Siap", "Ditarik"), "Siap": ("Ditarik",), "Ditarik": ()}  # Ditarik is final: fix forward
ASET_MANIFEST = "manifest.json"
ASET_TANDA = "manifest.json.sig"
FOLDER = "rilis"  # under the site's private folder; served by Frappe's /protected pattern (`kirim_berkas`)
# manifest (contract 1)
KUNCI_MANIFEST = frozenset(
	("agen", "berkas", "cabang", "commit", "db_head", "dibuat", "format", "jenis", "produk", "sha256", "ukuran", "versi")
)
UKURAN_MAKS = 1 << 30  # 1 GiB
MANIFEST_MAKS = 4096
TANDA_MAKS = 200
POLA_VERSI = re.compile(perangkat.POLA_VERSI)
POLA_TAG = re.compile("v" + perangkat.POLA_VERSI)
POLA_COMMIT = re.compile(r"[0-9a-f]{40}")
POLA_BERKAS = re.compile(r"[a-z0-9.-]{1,80}\.tar\.gz")
POLA_SHA = re.compile(r"[0-9a-f]{64}")
POLA_DB_HEAD = re.compile(r"[A-Za-z0-9_]{1,64}")
# lapor addendum (contract 2.1, additions C)
HASIL = ("berjalan", "selesai", "dikembalikan", "gagal", "menunggu-lajur", "ditolak")
LANGKAH = ("verifikasi", "unduh", "siapkan", "tunggu-lajur", "cadangan", "pasang", "periksa", "selesai", "kembalikan")
PEMICU = ("jadwal", "cloud", "tablet")
KUNCI_PEMBARUAN = frozenset(("id", "versi", "hasil", "langkah", "waktu", "kode"))
POLA_KODE = re.compile(r"[a-z0-9-]{0,40}")
ID_MAKS = 2_147_483_647
# window (additions B): HH:MM, WIB, at least 30 minutes, at most 23 h; selesai before mulai crosses midnight
JENDELA_BAWAAN = ("02:00", "04:45")
POLA_JAM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
JENDELA_MIN = 30
JENDELA_MAKS = 23 * 60
BATAS = (30, 60)  # rilis calls per user a minute
BATAS_TARIK = (10, 3600)  # tarik calls per user an hour (each reaches GitHub)
BATAS_TAG = (30, 3600)  # daftar_tag calls per user an hour (each reaches GitHub; one per "Ambil rilis" dialog)
TAG_MAKS = 30
WAKTU_GITHUB = (10, 30)  # connect, read seconds
POTONG = 1 << 20  # bytes per streamed chunk

TEKS = {
	"tanda-tangan": "Tanda tangan manifest tidak cocok dengan kunci yang disematkan.",
	"format": "Manifest tidak sesuai format kontrak.",
	"cabang": f"Rilis bukan dari cabang {CABANG_RILIS}.",
	"produk": "Produk atau jenis PC di manifest tidak cocok.",
	"tag": "Versi di manifest beda dengan tag.",
}


class RilisSalah(frappe.ValidationError):
	"""A refused release; `kode` is the contract's reason code (3.2) where one fits."""

	def __init__(self, kode: str):
		super().__init__(TEKS.get(kode, kode))
		self.kode = kode


# ---------- helpers ----------


def versi_tuple(v: str) -> tuple:
	return tuple(int(x) for x in v.split("."))


def _jaga(aksi: str, target: str = "") -> str:
	"""bengkel._jaga (mode sumber, Administrator or a System Manager by own Has Role rows), then the per-user
	counter. Returns the caller."""
	from bpt import bengkel

	oleh = bengkel._jaga(aksi, target)
	perangkat._batas(f"rilis:{oleh}", *BATAS, perangkat._info())
	return oleh


def catat(aksi: str, oleh: str, **isi) -> None:
	"""One Riwayat Pembaruan PC row (the only writer) and the same as an audit line in bpt.perangkat.log."""
	doc = frappe.new_doc(RIWAYAT)
	doc.update({"aksi": aksi, "oleh": oleh, "waktu": isi.pop("waktu", None) or now_datetime(), **isi})
	doc.flags.bpt_riwayat = True
	doc.insert(ignore_permissions=True, set_name=str(uuid.uuid7()))
	# the audit line's own `hasil` is the action; the row's outcome goes as `akhir`, its reason code as `alasan`
	# (`kode` is a forbidden audit key: the activation code)
	ganti = {"hasil": "akhir", "kode": "alasan"}
	isi = {ganti.get(k, k): v for k, v in isi.items() if v not in (None, "")}
	perangkat.audit(hasil=f"rilis:{aksi}", oleh=oleh, **isi)


def _setelan() -> frappe._dict:
	"""Setelan Rilis as stored, with the window's defaults where it holds none or a broken one."""
	s = frappe._dict(frappe.db.get_singles_dict(SETELAN, cast=True) or {})
	mulai, selesai = s.get("jendela_mulai"), s.get("jendela_selesai")
	if not (_jam(mulai) is not None and _jam(selesai) is not None and _panjang(mulai, selesai)):
		s.jendela_mulai, s.jendela_selesai = JENDELA_BAWAAN
	return s


def pastikan() -> None:
	"""On migrate (setup.ensure_setup): store the default window where none is stored, so the Setelan Rilis form shows
	it (a read-only field with no value is hidden). Never overwrites a stored one."""
	for field, nilai in zip(("jendela_mulai", "jendela_selesai"), JENDELA_BAWAAN):
		if not frappe.db.get_single_value(SETELAN, field):
			frappe.db.set_single_value(SETELAN, field, nilai)


def _jam(teks) -> int | None:
	return int(teks[:2]) * 60 + int(teks[3:]) if isinstance(teks, str) and POLA_JAM.fullmatch(teks) else None


def _panjang(mulai: str, selesai: str) -> bool:
	"""Whether the window mulai..selesai (crossing midnight when selesai is earlier) is 30 minutes to 23 hours long."""
	menit = (_jam(selesai) - _jam(mulai)) % 1440
	return JENDELA_MIN <= menit <= JENDELA_MAKS


def _tulis_setelan(**nilai) -> None:
	doc = frappe.get_single(SETELAN)
	doc.update(nilai)
	if not doc.jendela_mulai or not doc.jendela_selesai:
		doc.jendela_mulai, doc.jendela_selesai = JENDELA_BAWAAN
	asal = frappe.flags.bpt_rilis
	frappe.flags.bpt_rilis = True
	try:
		doc.save(ignore_permissions=True)
	finally:
		frappe.flags.bpt_rilis = asal


def _tulis_rilis(nama: str, nilai: dict) -> None:
	frappe.db.set_value(DOCTYPE, nama, nilai)


def jalur_berkas(sha: str) -> str:
	return frappe.get_site_path("private", FOLDER, f"{sha}.tar.gz")


# ---------- the manifest and its signature (contract 1) ----------


def _tanda(teks: bytes) -> bytes:
	"""The 64 signature bytes from a `.sig` file: 88 base64 characters plus one newline (a missing one is tolerated)."""
	t = teks[:-1] if teks.endswith(b"\n") else teks
	if len(t) != 88:
		raise RilisSalah("tanda-tangan")
	try:
		mentah = base64.b64decode(t, validate=True)
	except binascii.Error:
		raise RilisSalah("tanda-tangan") from None
	if len(mentah) != 64:
		raise RilisSalah("tanda-tangan")
	return mentah


def verifikasi(isi: bytes, tanda: bytes, kunci: tuple | None = None) -> dict:
	"""The manifest bytes as received, verified against a pinned key BEFORE they are parsed, then every field by its
	rule. Returns the manifest; raises `RilisSalah` with the contract's code."""
	from cryptography.exceptions import InvalidSignature
	from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

	if not isinstance(isi, bytes) or not 1 <= len(isi) <= MANIFEST_MAKS:
		raise RilisSalah("format")
	mentah = _tanda(tanda if isinstance(tanda, bytes) else b"")
	for k in kunci or KUNCI_PUBLIK:
		try:
			Ed25519PublicKey.from_public_bytes(base64.b64decode(k)).verify(mentah, isi)
			break
		except (InvalidSignature, ValueError):
			continue
	else:
		raise RilisSalah("tanda-tangan")
	try:
		m = json.loads(isi.decode("utf-8"))
	except (UnicodeDecodeError, ValueError):
		raise RilisSalah("format") from None
	cek_manifest(m)
	return m


def cek_manifest(m) -> None:
	"""Contract 1's table. An unknown or missing key is `format` (a v2 needs a new `format`)."""
	if not isinstance(m, dict) or set(m) != KUNCI_MANIFEST or type(m["format"]) is not int or m["format"] != 1:
		raise RilisSalah("format")
	teks = lambda k, pola: isinstance(m[k], str) and bool(pola.fullmatch(m[k]))  # noqa: E731
	if not (
		teks("versi", POLA_VERSI)
		and teks("agen", POLA_VERSI)
		and teks("commit", POLA_COMMIT)
		and teks("berkas", POLA_BERKAS)
		and teks("sha256", POLA_SHA)
		and type(m["ukuran"]) is int
		and 1 <= m["ukuran"] <= UKURAN_MAKS
		and (m["db_head"] is None or teks("db_head", POLA_DB_HEAD))
		and isinstance(m["dibuat"], str)
		and _iso(m["dibuat"])
		and isinstance(m["cabang"], str)
		and isinstance(m["produk"], str)
		and isinstance(m["jenis"], str)
	):
		raise RilisSalah("format")
	if m["cabang"] != CABANG_RILIS:
		raise RilisSalah("cabang")
	if PRODUK.get(m["produk"]) != m["jenis"]:
		raise RilisSalah("produk")


def _iso(teks: str) -> bool:
	try:
		return len(teks) <= 40 and datetime.fromisoformat(teks).tzinfo is not None
	except ValueError:
		return False


# ---------- GitHub ----------


def _github(path: str, token: str, aliran: bool = False, mentah: bool = False):
	"""One GitHub API call; a refusal is a fixed Indonesian text, never the token, the URL's answer or an exception's
	text. `mentah`: an asset's bytes (GitHub redirects to its storage; requests drops Authorization on that host)."""
	import requests

	kepala = {
		"Authorization": f"Bearer {token}",
		"Accept": "application/octet-stream" if mentah else "application/vnd.github+json",
		"X-GitHub-Api-Version": "2022-11-28",
		"User-Agent": "bpt-rilis",
	}
	try:
		r = requests.get(f"https://api.github.com{path}", headers=kepala, timeout=WAKTU_GITHUB, stream=aliran)
	except requests.RequestException:
		frappe.throw("GitHub tidak terjangkau dari server ini.")
	if r.status_code in (401, 403):
		frappe.throw("Token GitHub rilis ditolak. Ganti di Developer > Kunci API.")
	if r.status_code == 404:
		frappe.throw("Rilis atau berkasnya tidak ada di GitHub, atau token tidak bisa membacanya.")
	if r.status_code != 200:
		frappe.throw(f"GitHub menjawab {int(r.status_code)}.")
	return r


def _aset_kecil(repo: str, aset: dict, token: str, maks: int) -> bytes:
	"""A small asset (the manifest, its signature) read up to `maks` bytes; a bigger one is a format refusal."""
	if not isinstance(aset.get("id"), int) or not isinstance(aset.get("size"), int) or aset["size"] > maks:
		raise RilisSalah("format")
	r = _github(f"/repos/{repo}/releases/assets/{aset['id']}", token, aliran=True, mentah=True)
	isi = r.raw.read(maks + 1, decode_content=True)
	r.close()
	if len(isi) > maks:
		raise RilisSalah("format")
	return isi


def repo(produk: str) -> str:
	"""The release repo of `produk`: site config `bpt_rilis_repo` ({product: "owner/repo"}), else `REPO`. A set but
	malformed value fails closed (never falls back to the public repo, which would hide the mistake)."""
	conf = replikasi.konfig(KONFIG_REPO)
	if conf is None:
		return REPO[produk]
	nilai = conf.get(produk) if isinstance(conf, dict) else None
	if nilai is None and isinstance(conf, dict):
		return REPO[produk]
	if not isinstance(nilai, str) or not POLA_REPO.fullmatch(nilai) or ".." in nilai:
		frappe.throw("Setelan bpt_rilis_repo tidak sah: isi {\"spbe-gate\": \"pemilik/repo\"}.")
	return nilai


def _rilis_github(produk: str, tag: str, token: str) -> dict:
	"""{asset name: asset} of the GitHub release `tag`."""
	data = _github(f"/repos/{repo(produk)}/releases/tags/{tag}", token).json()
	aset = data.get("assets") if isinstance(data, dict) else None
	return {a["name"]: a for a in aset or [] if isinstance(a, dict) and isinstance(a.get("name"), str)}


def _tag_github(produk: str, token: str) -> list[str]:
	"""The tags of the product's published releases that carry both manifest assets, highest version first, at most
	`TAG_MAKS`. Drafts, pre-releases and malformed tags are left out."""
	data = _github(f"/repos/{repo(produk)}/releases?per_page={TAG_MAKS}", token).json()
	tag = []
	for r in data if isinstance(data, list) else []:
		if not isinstance(r, dict) or r.get("draft") is not False or r.get("prerelease") is not False:
			continue
		t = r.get("tag_name")
		nama = {a.get("name") for a in r.get("assets") or [] if isinstance(a, dict)}
		if isinstance(t, str) and POLA_TAG.fullmatch(t) and {ASET_MANIFEST, ASET_TANDA} <= nama:
			tag.append(t)
	return sorted(set(tag), key=lambda t: versi_tuple(t[1:]), reverse=True)[:TAG_MAKS]


def _token() -> str:
	token = replikasi.konfig(TOKEN)
	if not isinstance(token, str) or not token:
		frappe.throw("Token GitHub rilis belum diisi (Developer > Kunci API).")
	return token


# ---------- the methods (Bengkel page, Setelan Rilis) ----------


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""The releases (newest first, no manifest bytes) and Setelan Rilis, for the Bengkel page's Rilis panel."""
	_jaga("rilis:daftar")
	s = _setelan()
	return {
		"rilis": frappe.get_all(
			DOCTYPE,
			fields=["name as nama", "produk", "versi", "jenis", "status", "tag", "ukuran", "creation", "berkas"],
			order_by="creation desc",
		),
		"bawaan": {p: s.get(f) or "" for p, f in BAWAAN.items()},
		"jeda": int(bool(s.get("jeda"))),
		"jendela": {"mulai": s.jendela_mulai, "selesai": s.jendela_selesai},
		"token": bool(replikasi.konfig(TOKEN)),
	}


@frappe.whitelist(methods=["POST"])
@akun._tertutup("rilis:daftar_tag")  # the GitHub token is a local here, as in tarik
def daftar_tag(produk=None) -> list[dict]:
	"""The "Ambil rilis" dialog's choices: `[{tag, sudah}]`, the signed releases on GitHub (`_tag_github`) not yet
	pulled first, `sudah` when a Rilis Perangkat row of that version exists. Only tag names leave GitHub's answer."""
	oleh = _jaga("rilis:daftar_tag")
	perangkat._batas(f"rilis-tag:{oleh}", *BATAS_TAG, perangkat._info())
	if produk not in PRODUK:
		frappe.throw("Produk tidak dikenal.")
	tag = _tag_github(produk, _token())
	ada = set(frappe.get_all(DOCTYPE, filters={"produk": produk}, pluck="versi"))
	hasil = [{"tag": t, "sudah": int(t[1:] in ada)} for t in tag]
	return sorted(hasil, key=lambda h: h["sudah"])  # stable: highest version first within each group


@frappe.whitelist(methods=["POST"])
@akun._tertutup("rilis:tarik")  # the GitHub token is a local here: a 5xx would snapshot it into Error Log
def tarik(produk=None, tag=None) -> dict:
	"""Fetch `manifest.json` and `manifest.json.sig` of the GitHub Release `tag`, verify (signature first, then the
	contract's rules, the product, the tag, a version above every stored one of the product), store the row Uji and
	queue the bundle's download (`unduh_bundel`, long queue): a 1 GiB file never rides a web request."""
	oleh = _jaga("rilis:tarik", str(tag)[:20])
	perangkat._batas(f"rilis-tarik:{oleh}", *BATAS_TARIK, perangkat._info())
	if produk not in PRODUK:
		frappe.throw("Produk tidak dikenal.")
	if not isinstance(tag, str) or not POLA_TAG.fullmatch(tag):
		frappe.throw("Tag harus seperti v1.4.0.")
	token = _token()
	aset = _rilis_github(produk, tag, token)
	if ASET_MANIFEST not in aset or ASET_TANDA not in aset:
		frappe.throw("Rilis ini belum punya manifest.json dan manifest.json.sig.")
	nama_repo = repo(produk)
	isi = _aset_kecil(nama_repo, aset[ASET_MANIFEST], token, MANIFEST_MAKS)
	tanda = _aset_kecil(nama_repo, aset[ASET_TANDA], token, TANDA_MAKS)
	try:
		m = verifikasi(isi, tanda)
		if m["produk"] != produk:
			raise RilisSalah("produk")
		if m["versi"] != tag[1:]:
			raise RilisSalah("tag")
	except RilisSalah as e:
		# the refusal stays recorded although the request rolls back: nothing was written before it, so commit the line
		# alone, then raise
		catat("tarik", oleh, produk=produk, versi=tag[1:], hasil="ditolak", kode=e.kode)
		frappe.db.commit()
		raise
	bundel = aset.get(m["berkas"])
	if not bundel or bundel.get("size") != m["ukuran"]:
		frappe.throw("Berkas bundel di rilis GitHub tidak cocok dengan manifest.")
	nama = f"{produk}-{m['versi']}"
	b64 = base64.b64encode(isi).decode()
	ada = frappe.db.get_value(DOCTYPE, nama, ["manifest", "berkas", "sha256"], as_dict=True)
	if ada:
		if ada.manifest != b64:
			frappe.throw("Rilis versi ini sudah ada dengan isi lain.")
		if not (ada.berkas and os.path.exists(jalur_berkas(ada.sha256))):
			_antre(nama)
		return {"nama": nama, "versi": m["versi"], "sudah": 1}
	lain = frappe.get_all(DOCTYPE, filters={"produk": produk}, pluck="versi")
	tertinggi = max(lain, key=versi_tuple, default=None)
	if tertinggi and versi_tuple(m["versi"]) <= versi_tuple(tertinggi):
		frappe.throw(f"Versi harus lebih baru dari rilis terakhir ({tertinggi}).")
	doc = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"produk": produk,
			"versi": m["versi"],
			"jenis": m["jenis"],
			"status": "Uji",
			"tag": tag,
			"commit": m["commit"],
			"cabang": m["cabang"],
			"dibuat": m["dibuat"],
			"sha256": m["sha256"],
			"ukuran": m["ukuran"],
			"db_head": m["db_head"] or "",
			"agen": m["agen"],
			"manifest": b64,
			"tanda_tangan": base64.b64encode(_tanda(tanda)).decode(),
			"berkas": "",
		}
	)
	asal = frappe.flags.bpt_rilis
	frappe.flags.bpt_rilis = True
	try:
		doc.insert(ignore_permissions=True, set_name=nama)
	finally:
		frappe.flags.bpt_rilis = asal
	catat("tarik", oleh, produk=produk, versi=m["versi"], hasil="uji")
	_antre(nama)
	return {"nama": nama, "versi": m["versi"], "status": "Uji"}


def _antre(nama: str) -> None:
	frappe.enqueue(
		"bpt.rilis.unduh_bundel", queue="long", timeout=3600, job_id=f"rilis:{nama}", deduplicate=True,
		enqueue_after_commit=True, nama=nama,
	)


def unduh_bundel(nama: str) -> None:
	"""Job (long queue): stream the release's bundle from GitHub into `private/rilis/.<sha>.part`, check its size and
	SHA-256 against the signed manifest, then rename it to `<sha>.tar.gz` and fill `berkas`. A mismatch or a failure
	deletes the part file and is recorded; `tarik` again re-queues it."""
	r = frappe.db.get_value(DOCTYPE, nama, ["produk", "tag", "sha256", "ukuran", "berkas", "manifest"], as_dict=True)
	if not r or (r.berkas and os.path.exists(jalur_berkas(r.sha256))):
		return
	akhir = jalur_berkas(r.sha256)
	bagian = os.path.join(os.path.dirname(akhir), f".{r.sha256}.part")
	kode = None
	try:
		_alirkan(r, akhir, bagian)
	except Exception as e:
		kode = e.kode if isinstance(e, RilisSalah) else type(e).__name__[:40]
	# recorded outside the `except`: a failure here then chains no frame of `_alirkan`, whose locals hold the token
	if kode is not None:
		if os.path.exists(bagian):
			os.remove(bagian)
		catat("berkas", "Administrator", produk=r.produk, versi=nama.rsplit("-", 1)[1], hasil="gagal", kode=kode)
		frappe.db.commit()
		return
	_tulis_rilis(nama, {"berkas": f"{FOLDER}/{r.sha256}.tar.gz"})
	catat("berkas", "Administrator", produk=r.produk, versi=nama.rsplit("-", 1)[1], hasil="siap")
	frappe.db.commit()


def _alirkan(r: frappe._dict, akhir: str, bagian: str) -> None:
	"""unduh_bundel's GitHub part, the only frame holding the token: the bundle streamed into `bagian`, checked, then
	renamed to `akhir`."""
	os.makedirs(os.path.dirname(akhir), mode=0o750, exist_ok=True)
	token = _token()
	berkas = json.loads(base64.b64decode(r.manifest))["berkas"]
	aset = _rilis_github(r.produk, r.tag, token).get(berkas)
	if not aset or aset.get("size") != r.ukuran or not isinstance(aset.get("id"), int):
		raise RilisSalah("format")
	resp = _github(f"/repos/{repo(r.produk)}/releases/assets/{aset['id']}", token, aliran=True, mentah=True)
	h, n = hashlib.sha256(), 0
	fd = os.open(bagian, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
	with os.fdopen(fd, "wb") as f:
		for potong in resp.iter_content(POTONG):
			n += len(potong)
			if n > r.ukuran:
				raise RilisSalah("sha256")
			h.update(potong)
			f.write(potong)
		f.flush()
		os.fsync(f.fileno())
	resp.close()
	if n != r.ukuran or h.hexdigest() != r.sha256:
		raise RilisSalah("sha256")
	os.chmod(bagian, 0o640)
	os.replace(bagian, akhir)


def _rilis(nama, aksi: str) -> frappe._dict:
	r = (
		isinstance(nama, str)
		and len(nama) <= 140
		and frappe.db.get_value(
			DOCTYPE, nama, ["name", "produk", "versi", "jenis", "status", "berkas", "sha256"], as_dict=True, for_update=True
		)
	)
	if not r:
		frappe.throw("Rilis tidak ada.")
	return r


@frappe.whitelist(methods=["POST"])
def status(rilis=None, status=None) -> None:
	"""Uji -> Siap (only with its bundle stored) or Ditarik; Siap -> Ditarik. Ditarik is final: a PC is never offered
	it again (fix forward with a new release)."""
	oleh = _jaga("rilis:status", str(rilis)[:140])
	r = _rilis(rilis, "status")
	if status not in PINDAH.get(r.status, ()):
		frappe.throw(f"Status {r.status} tidak bisa jadi {status}.")
	if status == "Siap" and not (r.berkas and os.path.exists(jalur_berkas(r.sha256))):
		frappe.throw("Bundel rilis ini belum selesai diunduh ke server.")
	_tulis_rilis(r.name, {"status": status})
	catat("status", oleh, produk=r.produk, versi=r.versi, hasil=status.lower(), keterangan=f"{r.status} -> {status}")
	_kabar_semua(r.jenis)


def _pc(nama, aksi: str) -> frappe._dict:
	"""A PC row a target may be set on: one of a kind with releases, not Dicabut; row-locked."""
	pc = (
		isinstance(nama, str)
		and len(nama) <= 140
		and frappe.db.get_value(
			perangkat.DOCTYPE,
			nama,
			[
				*("name", "jenis", "status", "versi_app", "versi_tujuan", "update_otomatis", "pembaruan_id"),
				"pembaruan_sekarang",
			],
			as_dict=True,
			for_update=True,
		)
	)
	if not pc or pc.jenis not in JENIS_PRODUK or pc.status == "Dicabut":
		frappe.throw("PC tidak ada, sudah dicabut, atau jenisnya belum punya rilis.")
	return pc


def _id_baru(pc) -> int:
	return (pc.pembaruan_id or 0) % (ID_MAKS - 1) + 1


def _kabar_semua(jenis: str) -> None:
	"""The Bengkel page refreshes on any Perangkat Lokasi `list_update`: one for the kind is enough."""
	nama = frappe.db.get_value(perangkat.DOCTYPE, {"jenis": jenis}, "name")
	if nama:
		perangkat.kabar(nama)


def _bool(nilai) -> int:
	if nilai in (0, 1, "0", "1", True, False):
		return int(nilai in (1, "1", True))
	frappe.throw("Nilai harus 0 atau 1.")


@frappe.whitelist(methods=["POST"])
def atur(pc=None, versi=None, otomatis=None) -> dict:
	"""One PC's own target (`versi` empty: follow the default) and its auto switch. A Siap release of the PC's
	product only, never below its installed version (no remote downgrade). A change is a new order: `pembaruan_id`+1."""
	oleh = _jaga("rilis:atur", str(pc)[:140])
	row = _pc(pc, "atur")
	produk = JENIS_PRODUK[row.jenis]
	oto = _bool(otomatis)
	tujuan_baru = None
	if versi not in (None, ""):
		if not isinstance(versi, str) or not POLA_VERSI.fullmatch(versi):
			frappe.throw("Versi tidak sah.")
		tujuan_baru = f"{produk}-{versi}"
		if frappe.db.get_value(DOCTYPE, tujuan_baru, "status") != "Siap":
			frappe.throw("Versi ini belum Siap atau tidak ada.")
		if row.versi_app and POLA_VERSI.fullmatch(row.versi_app) and versi_tuple(versi) < versi_tuple(row.versi_app):
			frappe.throw("Versi tujuan lebih lama dari versi terpasang. Turun versi tidak bisa; buat rilis perbaikan.")
	if (tujuan_baru, oto) == (row.versi_tujuan or None, int(row.update_otomatis or 0)):
		return {"sama": 1}
	frappe.db.set_value(
		perangkat.DOCTYPE,
		row.name,
		{"versi_tujuan": tujuan_baru, "update_otomatis": oto, "pembaruan_id": _id_baru(row)},
		update_modified=False,
	)
	catat(
		"atur", oleh, perangkat=row.name, produk=produk, versi=versi or "",
		keterangan=f"tujuan {versi or 'bawaan'}, otomatis {'ya' if oto else 'tidak'}",
	)
	perangkat.kabar(row.name)
	return {"pembaruan_id": _id_baru(row)}


@frappe.whitelist(methods=["POST"])
def sekarang(pc=None) -> dict:
	""""Update sekarang": the PC installs its effective target at its next lapor, outside the window and with the auto
	switch off. The PC empties its lanes for it (agen-lokasi 1.6.0; a truck whose barrier is open still finishes, tried
	for up to 60 min); a new order (`pembaruan_id`+1)."""
	oleh = _jaga("rilis:sekarang", str(pc)[:140])
	row = _pc(pc, "sekarang")
	r = tujuan(row)
	if not r:
		frappe.throw("PC ini belum punya versi tujuan yang Siap.")
	if row.versi_app and POLA_VERSI.fullmatch(row.versi_app) and versi_tuple(row.versi_app) >= versi_tuple(r.versi):
		frappe.throw("PC sudah di versi tujuan.")
	baru = _id_baru(row)
	frappe.db.set_value(
		perangkat.DOCTYPE, row.name, {"pembaruan_sekarang": 1, "pembaruan_id": baru}, update_modified=False
	)
	catat("sekarang", oleh, perangkat=row.name, produk=r.produk, versi=r.versi)
	perangkat.kabar(row.name)
	return {"pembaruan_id": baru, "versi": r.versi}


@frappe.whitelist(methods=["POST"])
def jeda(aktif=None) -> None:
	"""The global pause: while on, every PC starts nothing (one already installing finishes or rolls back)."""
	oleh = _jaga("rilis:jeda")
	nilai = _bool(aktif)
	_tulis_setelan(jeda=nilai)
	catat("jeda", oleh, hasil="jeda" if nilai else "lanjut")
	for jenis in JENIS_PRODUK:
		_kabar_semua(jenis)


@frappe.whitelist(methods=["POST"])
def bawaan(produk=None, versi=None, semua=0) -> dict:
	"""The product's default target (`versi` empty: none). `semua` ("Terapkan ke semua") also moves every PC whose own
	target is below the new default onto the default (a new order each); a PC pinned above it (a pilot) stays."""
	oleh = _jaga("rilis:bawaan", str(versi)[:20])
	if produk not in PRODUK:
		frappe.throw("Produk tidak dikenal.")
	nama = None
	if versi not in (None, ""):
		if not isinstance(versi, str) or not POLA_VERSI.fullmatch(versi):
			frappe.throw("Versi tidak sah.")
		nama = f"{produk}-{versi}"
		if frappe.db.get_value(DOCTYPE, nama, "status") != "Siap":
			frappe.throw("Versi ini belum Siap atau tidak ada.")
	_tulis_setelan(**{BAWAAN[produk]: nama})
	pindah = []
	if nama and int(semua or 0):
		for p in frappe.get_all(
			perangkat.DOCTYPE,
			filters={"jenis": PRODUK[produk], "status": ("!=", "Dicabut"), "versi_tujuan": ("is", "set")},
			fields=["name", "versi_tujuan", "pembaruan_id"],
		):
			lama = frappe.db.get_value(DOCTYPE, p.versi_tujuan, "versi")
			if lama and versi_tuple(lama) < versi_tuple(versi):
				frappe.db.set_value(
					perangkat.DOCTYPE, p.name, {"versi_tujuan": None, "pembaruan_id": _id_baru(p)}, update_modified=False
				)
				pindah.append(p.name)
	catat("bawaan", oleh, produk=produk, versi=versi or "", keterangan=f"ikut bawaan: {', '.join(pindah)}" if pindah else "")
	_kabar_semua(PRODUK[produk])
	return {"pindah": pindah}


@frappe.whitelist(methods=["POST"])
def setelan(mulai=None, selesai=None) -> dict:
	"""The nightly window (WIB, HH:MM 24 h): at least 30 minutes, at most 23 h; selesai before mulai crosses
	midnight. Every PC gets it in its next `lapor` answer (`pembaruan.jendela`)."""
	oleh = _jaga("rilis:setelan")
	if _jam(mulai) is None or _jam(selesai) is None:
		frappe.throw("Jam ditulis HH:MM, 24 jam, contoh 02:00.")
	if not _panjang(mulai, selesai):
		frappe.throw("Jendela minimal 30 menit dan maksimal 23 jam.")
	_tulis_setelan(jendela_mulai=mulai, jendela_selesai=selesai)
	catat("setelan", oleh, keterangan=f"jendela {mulai}-{selesai}")
	for jenis in JENIS_PRODUK:
		_kabar_semua(jenis)
	return {"mulai": mulai, "selesai": selesai}


# ---------- what a PC sees (perangkat.lapor, perangkat.unduh) ----------


def tujuan(pc) -> frappe._dict | None:
	"""A PC's effective target: its own `versi_tujuan`, else the default of its product, when that release exists,
	is Siap (never Uji or Ditarik) and is of the PC's product and kind. None otherwise."""
	produk = JENIS_PRODUK.get(pc.get("jenis"))
	if not produk:
		return None
	nama = pc.get("versi_tujuan") or _setelan().get(BAWAAN[produk])
	if not nama:
		return None
	r = frappe.db.get_value(
		DOCTYPE,
		nama,
		["name", "produk", "versi", "jenis", "status", "sha256", "ukuran", "manifest", "tanda_tangan", "berkas"],
		as_dict=True,
	)
	if not r or r.status != "Siap" or r.produk != produk or r.jenis != pc.get("jenis"):
		return None
	return r


def periksa_lapor(versi_app, pembaruan) -> tuple | None:
	"""The addendum's request fields (contract 2.1, additions C): (versi_app, pembaruan) cleaned, or None when one
	breaks its rule (the caller answers 417). `pembaruan.waktu` comes back as a naive datetime in the site's zone."""
	if versi_app is not None and not (isinstance(versi_app, str) and POLA_VERSI.fullmatch(versi_app)):
		return None
	if pembaruan is None:
		return versi_app, None
	if not isinstance(pembaruan, dict):
		return None
	kunci = set(pembaruan)
	if not (KUNCI_PEMBARUAN <= kunci <= KUNCI_PEMBARUAN | {"pemicu"}):
		return None
	p = pembaruan
	waktu = perangkat._waktu_iso(p["waktu"])
	if not (
		type(p["id"]) is int
		and 1 <= p["id"] <= ID_MAKS
		and isinstance(p["versi"], str)
		and POLA_VERSI.fullmatch(p["versi"])
		and p["hasil"] in HASIL
		and p["langkah"] in LANGKAH
		and waktu
		and isinstance(p["kode"], str)
		and POLA_KODE.fullmatch(p["kode"])
		and ("pemicu" not in p or p["pemicu"] in PEMICU)
	):
		return None
	return versi_app, {**p, "waktu": waktu}


def terima_lapor(pc, lama, pembaruan: dict | None, nilai: dict) -> dict | None:
	"""Inside `lapor`, after the row lock: store a result whose `id` equals the row's (an older order's is ignored,
	not refused), with one Riwayat line when `hasil` or `langkah` changed; any hasil but `berjalan` ends a pending
	"Update sekarang". Fills `nilai` (the row's update) and returns the answer's `pembaruan` (None: no target)."""
	if pembaruan and pembaruan["id"] == (lama.pembaruan_id or 0):
		p = pembaruan
		pesan = p["langkah"] + (f" {p['kode']}" if p["kode"] else "")
		nilai.update(pembaruan_hasil=p["hasil"], pembaruan_waktu=p["waktu"], pembaruan_pesan=pesan)
		if p["hasil"] != "berjalan":
			nilai["pembaruan_sekarang"] = 0
		if (p["hasil"], pesan) != (lama.pembaruan_hasil, lama.pembaruan_pesan):
			catat(
				"hasil", pc.user, perangkat=pc.nama, produk=JENIS_PRODUK.get(pc.jenis, ""), versi=p["versi"],
				hasil=p["hasil"], langkah=p["langkah"], kode=p["kode"], pemicu=p.get("pemicu") or "", waktu=p["waktu"],
			)
	r = tujuan({"jenis": pc.jenis, "versi_tujuan": lama.versi_tujuan})
	if not r:
		return None
	id_ = lama.pembaruan_id or 0
	if not id_:
		id_ = nilai["pembaruan_id"] = 1  # the first order: ids start at 1 (contract 2.1)
	s = _setelan()
	return {
		"id": id_,
		"produk": r.produk,
		"versi": r.versi,
		"sha256": r.sha256,
		"ukuran": r.ukuran,
		"manifest": r.manifest,
		"tanda_tangan": r.tanda_tangan,
		"sekarang": bool(nilai.get("pembaruan_sekarang", lama.pembaruan_sekarang)),
		"otomatis": bool(lama.update_otomatis),
		"jeda": bool(s.get("jeda")),
		"jendela": {"mulai": s.jendela_mulai, "selesai": s.jendela_selesai},
	}


def kirim_berkas(r) -> "Response":
	"""The bundle as the answer of `perangkat.unduh`, Frappe's own private-file pattern (`send_private_file`): behind
	the frappe_docker frontend (which sets `X-Use-X-Accel-Redirect`) an empty answer with `X-Accel-Redirect:
	/protected/private/rilis/<sha256>.tar.gz`, which that nginx serves from the site's private folder with Range (206);
	anywhere else (a bench) werkzeug streams the file itself, Range included (the POST is judged as a GET for that)."""
	from urllib.parse import quote

	import werkzeug.utils
	from werkzeug.wrappers import Response

	req = frappe.local.request
	if req.headers.get("X-Use-X-Accel-Redirect"):
		resp = Response()
		resp.headers["X-Accel-Redirect"] = quote(f"/protected/private/{FOLDER}/{r.sha256}.tar.gz")
		resp.headers["Content-Type"] = "application/gzip"
		resp.headers["Accept-Ranges"] = "bytes"
		resp.headers["Cache-Control"] = "no-store"
		return resp
	resp = werkzeug.utils.send_file(
		jalur_berkas(r.sha256),
		environ={**req.environ, "REQUEST_METHOD": "GET"},
		mimetype="application/gzip",
		conditional=True,
		download_name=f"{r.produk}-{r.versi}.tar.gz",
		as_attachment=True,
	)
	resp.headers["Cache-Control"] = "no-store"
	return resp


# ---------- checks ----------

_BERKAS_UJI: list[str] = []  # bundle files a check wrote; a rollback does not remove files


def _kunci_uji():
	"""For checks: a throwaway Ed25519 key and its public half in KUNCI_PUBLIK's format."""
	from cryptography.hazmat.primitives import serialization
	from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

	k = Ed25519PrivateKey.generate()
	pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
	return k, base64.b64encode(pub).decode()


def _manifest_uji(kunci, versi: str, isi_bundel: bytes = b"bundel", **ubah) -> tuple[bytes, bytes]:
	"""For checks: (manifest bytes, .sig bytes) signed by `kunci`, as CI and tools/tanda.py make them."""
	m = {
		"format": 1, "produk": "spbe-gate", "jenis": "SPBE", "versi": versi, "commit": "a" * 40, "cabang": CABANG_RILIS,
		"dibuat": "2026-12-20T09:00:00+07:00", "berkas": f"spbe-gate-{versi}.tar.gz",
		"sha256": hashlib.sha256(isi_bundel).hexdigest(), "ukuran": len(isi_bundel), "db_head": "0023_kecepatan_suara",
		"agen": "1.0.0", **ubah,
	}
	isi = json.dumps(m, separators=(",", ":"), sort_keys=True).encode()
	return isi, base64.b64encode(kunci.sign(isi)) + b"\n"


def _rilis_uji(versi: str, status: str = "Siap", berkas: bool = True) -> str:
	"""For checks: a Rilis Perangkat row (and its bundle file when `berkas`) inserted directly; returns its name."""
	isi = f"bundel uji {versi} {secrets.token_hex(8)}".encode()
	sha = hashlib.sha256(isi).hexdigest()
	if berkas:
		jalur = jalur_berkas(sha)
		os.makedirs(os.path.dirname(jalur), exist_ok=True)
		with open(jalur, "wb") as f:
			f.write(isi)
		_BERKAS_UJI.append(jalur)
	nama = f"spbe-gate-{versi}"
	doc = frappe.get_doc({
		"doctype": DOCTYPE, "produk": "spbe-gate", "versi": versi, "jenis": "SPBE", "status": status, "tag": f"v{versi}",
		"commit": "b" * 40, "cabang": CABANG_RILIS, "dibuat": "2026-12-20T09:00:00+07:00", "sha256": sha,
		"ukuran": len(isi), "berkas": f"{FOLDER}/{sha}.tar.gz" if berkas else "", "agen": "1.0.0",
		"manifest": base64.b64encode(b"{}").decode(), "tanda_tangan": "A" * 88,
	})
	asal = frappe.flags.bpt_rilis
	frappe.flags.bpt_rilis = True
	try:
		doc.insert(ignore_permissions=True, set_name=nama)
	finally:
		frappe.flags.bpt_rilis = asal
	return nama


def _buang_berkas_uji() -> None:
	while _BERKAS_UJI:
		jalur = _BERKAS_UJI.pop()
		if os.path.exists(jalur):
			os.remove(jalur)


def _bersih_batas() -> None:
	frappe.cache.delete_keys("bpt_perangkat_batas:")
	replikasi.reset_tolak()


def _check() -> str:
	"""Releases on a faked cloud, rolled back (`frappe.db.commit` a no-op inside): the signature and the manifest's
	rules (test key; bad signature, unknown key, wrong cabang, product, format), tarik with GitHub faked (refusals
	recorded, non-ascending, same manifest again), daftar_tag's filter and order, the bundle job (size and SHA-256), status moves, the effective target
	(Uji and Ditarik never offered), atur (no downgrade), sekarang, bawaan's "Terapkan ke semua", jeda, the window
	(crossing midnight, under 30 min, over 23 h), the three DocTypes' fences, role and mode refusals, the audit log.
	Needs migrate; a real sumber site only if it opted in (`perangkat._boleh_cek`).
	Run: bench --site <site> execute bpt.rilis._check"""
	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	assert frappe.db.exists("DocType", SETELAN), "run bench migrate (Setelan Rilis)"
	_bersih_batas()
	try:
		with replikasi.konfig_uji(bpt_mode="sumber", **{TOKEN: "github_pat_uji"}), perangkat._tanpa_commit():
			_uji_rilis()
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_document_cache(SETELAN, SETELAN)
		_buang_berkas_uji()
		_bersih_batas()
	return "ok"


def _uji_rilis() -> None:
	global KUNCI_PUBLIK, _rilis_github, _aset_kecil, _antre, _github
	from bpt.perangkat import _harus, _sebab, _spbe_uji
	from bpt.replikasi import akun
	from bpt.setup import OPERATOR

	frappe.set_user("Administrator")
	jalur_log = frappe.get_site_path("logs", "bpt.perangkat.log")
	awal_log = os.path.getsize(jalur_log) if os.path.exists(jalur_log) else 0
	k, pub = _kunci_uji()
	k_lain, pub_lain = _kunci_uji()

	# --- verifikasi: signature first, then the contract's table
	isi, tanda = _manifest_uji(k, "900.0.1")
	assert verifikasi(isi, tanda, (pub,))["versi"] == "900.0.1"
	assert verifikasi(isi, tanda.rstrip(b"\n"), (pub,)), "a .sig without its newline"
	assert verifikasi(isi, tanda, (pub_lain, pub)), "any pinned key verifies (rotation)"
	rusak = bytearray(base64.b64decode(tanda.strip()))
	rusak[0] ^= 1
	for apa, args, kode in (
		("bad signature", (isi, base64.b64encode(bytes(rusak)) + b"\n", (pub,)), "tanda-tangan"),
		("another key", (isi, tanda, (pub_lain,)), "tanda-tangan"),
		("the placeholder key", (isi, tanda, None), "tanda-tangan"),
		("short .sig", (isi, tanda[:40], (pub,)), "tanda-tangan"),
		("edited manifest", (isi.replace(b"900.0.1", b"900.0.9"), tanda, (pub,)), "tanda-tangan"),
		("empty manifest", (b"", tanda, (pub,)), "format"),
		("cabang main", (*_manifest_uji(k, "900.0.1", cabang="main"), (pub,)), "cabang"),
		("jenis BPT", (*_manifest_uji(k, "900.0.1", jenis="BPT"), (pub,)), "produk"),
		("produk lain", (*_manifest_uji(k, "900.0.1", produk="agen-lokasi"), (pub,)), "produk"),
		("format 2", (*_manifest_uji(k, "900.0.1", format=2), (pub,)), "format"),
		("format True", (*_manifest_uji(k, "900.0.1", format=True), (pub,)), "format"),
		("extra key", (*_manifest_uji(k, "900.0.1", lain=1), (pub,)), "format"),
		("ukuran 0", (*_manifest_uji(k, "900.0.1", ukuran=0), (pub,)), "format"),
		("ukuran > 1 GiB", (*_manifest_uji(k, "900.0.1", ukuran=UKURAN_MAKS + 1), (pub,)), "format"),
		("versi 1.0", (*_manifest_uji(k, "1.0"), (pub,)), "format"),
		("dibuat naive", (*_manifest_uji(k, "900.0.1", dibuat="2026-12-20T09:00:00"), (pub,)), "format"),
		("berkas path", (*_manifest_uji(k, "900.0.1", berkas="../x.tar.gz"), (pub,)), "format"),
		("commit short", (*_manifest_uji(k, "900.0.1", commit="abc"), (pub,)), "format"),
	):
		try:
			verifikasi(*args)
		except RilisSalah as e:
			assert e.kode == kode, (apa, e.kode)
		else:
			raise AssertionError(f"verifikasi accepted {apa}")
	m_null = verifikasi(*_manifest_uji(k, "900.0.1", db_head=None), (pub,))
	assert m_null["db_head"] is None

	# --- the release repo: site config first, the default when unset, a malformed value fails closed
	assert repo("spbe-gate") == REPO["spbe-gate"]
	for conf, mau in (({"spbe-gate": "delta-anugrah/bpt-rilis"}, "delta-anugrah/bpt-rilis"), ({}, REPO["spbe-gate"])):
		with replikasi.konfig_uji(**{KONFIG_REPO: conf}):
			assert repo("spbe-gate") == mau, (conf, repo("spbe-gate"))
	for conf in ("delta-anugrah/x", {"spbe-gate": "a/b/c"}, {"spbe-gate": "../x"}, {"spbe-gate": "a/.."},
			{"spbe-gate": "a b/c"}, {"spbe-gate": 5}, {"spbe-gate": ""}):
		with replikasi.konfig_uji(**{KONFIG_REPO: conf}):
			_harus(lambda: repo("spbe-gate"), frappe.ValidationError, "bpt_rilis_repo tidak sah")

	# --- tarik, GitHub faked: two assets per tag, the bundle listed with its size
	asli = (KUNCI_PUBLIK, _rilis_github, _aset_kecil, _antre, _github)
	rilis_gh, diantre = {}, []
	KUNCI_PUBLIK = (pub,)
	_rilis_github = lambda produk, tag, token: rilis_gh[tag]  # noqa: E731
	_aset_kecil = lambda repo, aset, token, maks: aset["isi"]  # noqa: E731
	_antre = diantre.append

	def terbit(tag, isi, tanda, ukuran=None):
		m = json.loads(isi)
		rilis_gh[tag] = {
			ASET_MANIFEST: {"isi": isi}, ASET_TANDA: {"isi": tanda},
			m.get("berkas", "x"): {"id": 1, "size": m.get("ukuran") if ukuran is None else ukuran},
		}

	def riwayat(**f):
		return frappe.get_all(RIWAYAT, filters=f, fields=["aksi", "hasil", "kode", "versi", "oleh", "perangkat", "pemicu"])

	try:
		bundel = b"isi bundel uji 900.0.5"
		terbit("v900.0.5", *_manifest_uji(k, "900.0.5", bundel))
		# refusals first (each records a Riwayat line and commits it alone)
		terbit("v900.0.6", *_manifest_uji(k_lain, "900.0.6"))
		_harus(lambda: tarik("spbe-gate", "v900.0.6"), RilisSalah, TEKS["tanda-tangan"])
		assert riwayat(aksi="tarik", versi="900.0.6", hasil="ditolak", kode="tanda-tangan"), "a refused tarik left no line"
		terbit("v900.0.7", *_manifest_uji(k, "900.0.8"))
		_harus(lambda: tarik("spbe-gate", "v900.0.7"), RilisSalah, TEKS["tag"])
		terbit("v900.0.9", *_manifest_uji(k, "900.0.9", cabang="main"))
		_harus(lambda: tarik("spbe-gate", "v900.0.9"), RilisSalah, TEKS["cabang"])
		terbit("v900.0.10", *_manifest_uji(k, "900.0.10"), ukuran=999)
		_harus(lambda: tarik("spbe-gate", "v900.0.10"), frappe.ValidationError, "tidak cocok dengan manifest")
		for produk, tag, teks in (("agen", "v900.0.5", "Produk"), ("spbe-gate", "900.0.5", "Tag"), ("spbe-gate", None, "Tag")):
			_harus(lambda: tarik(produk, tag), frappe.ValidationError, teks)
		with replikasi.konfig_uji(**{TOKEN: None}):
			_harus(lambda: tarik("spbe-gate", "v900.0.5"), frappe.ValidationError, "Token GitHub rilis belum diisi")
		assert not frappe.db.exists(DOCTYPE, {"versi": ("in", ["900.0.6", "900.0.7", "900.0.8", "900.0.9", "900.0.10"])})
		# an unexpected failure (here a KeyError: no such release faked) is the generic 417, never a 5xx whose
		# snapshot would hold the token (akun._tertutup)
		_bersih_batas()
		_harus(lambda: tarik("spbe-gate", "v900.0.99"), frappe.ValidationError, "Gagal memproses")
		# accepted: a row Uji, queued for its bundle, one line (the refusals above used up BATAS_TARIK)
		_bersih_batas()
		h = tarik("spbe-gate", "v900.0.5")
		assert h == {"nama": "spbe-gate-900.0.5", "versi": "900.0.5", "status": "Uji"} and diantre == ["spbe-gate-900.0.5"], (h, diantre)
		r = frappe.get_doc(DOCTYPE, "spbe-gate-900.0.5")
		assert (r.status, r.berkas, r.ukuran, r.sha256) == ("Uji", "", len(bundel), hashlib.sha256(bundel).hexdigest()), r.as_dict()
		assert base64.b64decode(r.manifest) == rilis_gh["v900.0.5"][ASET_MANIFEST]["isi"], "the manifest is not stored byte for byte"
		assert riwayat(aksi="tarik", versi="900.0.5", hasil="uji")
		# again: the same manifest is `sudah` (re-queued while the bundle is missing); a lower version is refused
		assert tarik("spbe-gate", "v900.0.5")["sudah"] == 1 and diantre[-1] == "spbe-gate-900.0.5"
		terbit("v900.0.4", *_manifest_uji(k, "900.0.4"))
		_harus(lambda: tarik("spbe-gate", "v900.0.4"), frappe.ValidationError, "lebih baru")

		# daftar_tag, GitHub's release list faked: drafts, pre-releases, a release without its .sig and a bad tag left
		# out; not yet pulled first, highest version first; nothing but tag names and the flag in the answer
		def gh_rilis(tag, draft=False, pre=False, aset=(ASET_MANIFEST, ASET_TANDA)):
			return {"tag_name": tag, "draft": draft, "prerelease": pre, "assets": [{"name": a, "url": "x"} for a in aset],
				"body": "github_pat_uji"}

		class Jawab:
			def __init__(self, isi):
				self.isi = isi

			def json(self):
				return self.isi

		daftar_gh = [gh_rilis("v900.0.5"), gh_rilis("v900.0.30"), gh_rilis("v900.0.40", draft=True),
			gh_rilis("v900.0.41", pre=True), gh_rilis("v900.0.42", aset=(ASET_MANIFEST,)), gh_rilis("900.0.43"),
			gh_rilis("v900.0.31"), "x", {"draft": None, "tag_name": "v900.0.44"}]
		dipanggil = []
		_github = lambda path, token, **kw: dipanggil.append(path) or Jawab(daftar_gh)  # noqa: E731
		_bersih_batas()
		h = daftar_tag("spbe-gate")
		assert h == [{"tag": "v900.0.31", "sudah": 0}, {"tag": "v900.0.30", "sudah": 0}, {"tag": "v900.0.5", "sudah": 1}], h
		assert dipanggil == [f"/repos/{REPO['spbe-gate']}/releases?per_page={TAG_MAKS}"], dipanggil
		assert "github_pat_uji" not in json.dumps(h)
		_github = lambda path, token, **kw: Jawab({"message": "x"})  # noqa: E731
		assert daftar_tag("spbe-gate") == []
		_harus(lambda: daftar_tag("agen"), frappe.ValidationError, "Produk")
		with replikasi.konfig_uji(**{TOKEN: None}):
			_harus(lambda: daftar_tag("spbe-gate"), frappe.ValidationError, "Token GitHub rilis belum diisi")

		# the bundle job: a stream of the wrong bytes is refused and leaves no file, the right one lands
		class Aliran:
			def __init__(self, isi):
				self.isi = isi

			def iter_content(self, n):
				return iter([self.isi[i : i + 7] for i in range(0, len(self.isi), 7)])

			def close(self):
				pass

		rilis_gh["v900.0.5"]["spbe-gate-900.0.5.tar.gz"] = {"id": 5, "size": len(bundel)}
		akhir = jalur_berkas(r.sha256)
		_BERKAS_UJI.append(akhir)
		_github = lambda *a, **kw: Aliran(b"X" * len(bundel))  # noqa: E731
		unduh_bundel("spbe-gate-900.0.5")
		assert not os.path.exists(akhir) and not frappe.db.get_value(DOCTYPE, r.name, "berkas")
		assert riwayat(aksi="berkas", versi="900.0.5", hasil="gagal", kode="sha256")
		assert not [f for f in os.listdir(os.path.dirname(akhir)) if f.endswith(".part")], "a part file stayed"
		_github = lambda *a, **kw: Aliran(bundel)  # noqa: E731
		unduh_bundel("spbe-gate-900.0.5")
		assert open(akhir, "rb").read() == bundel and frappe.db.get_value(DOCTYPE, r.name, "berkas") == f"{FOLDER}/{r.sha256}.tar.gz"
		assert oct(os.stat(akhir).st_mode & 0o777) == "0o640", oct(os.stat(akhir).st_mode)
	finally:
		KUNCI_PUBLIK, _rilis_github, _aset_kecil, _antre, _github = asli

	# --- status: Uji -> Siap only with its bundle; Ditarik is final
	tanpa = _rilis_uji("900.0.20", "Uji", berkas=False)
	_harus(lambda: status(tanpa, "Siap"), frappe.ValidationError, "belum selesai diunduh")
	status("spbe-gate-900.0.5", "Siap")
	_harus(lambda: status("spbe-gate-900.0.5", "Uji"), frappe.ValidationError, "tidak bisa jadi")
	status(tanpa, "Ditarik")
	_harus(lambda: status(tanpa, "Siap"), frappe.ValidationError, "tidak bisa jadi")
	_harus(lambda: status("spbe-gate-0.0.0", "Siap"), frappe.ValidationError, "Rilis tidak ada")

	# --- the effective target: own, else the default; only Siap, of the PC's product and kind
	r1, r2 = _rilis_uji("900.1.0"), _rilis_uji("900.2.0")
	r_uji, r_tarik = _rilis_uji("900.3.0", "Uji"), _rilis_uji("900.4.0", "Ditarik")
	_tulis_setelan(bawaan_spbe_gate=None, jeda=0, jendela_mulai="02:00", jendela_selesai="04:45")
	pcs = [perangkat.tambah(_spbe_uji(), "SPBE")["nama"] for _ in range(3)]
	for p in pcs:
		frappe.db.set_value(perangkat.DOCTYPE, p, {"status": "Aktif", "versi_app": "900.0.1"}, update_modified=False)
	pc = lambda n: frappe.db.get_value(perangkat.DOCTYPE, n, "*", as_dict=True)  # noqa: E731
	assert tujuan(pc(pcs[0])) is None, "a target with no default"
	bawaan("spbe-gate", "900.1.0")
	assert tujuan(pc(pcs[0])).versi == "900.1.0"
	for lain in (r_uji, r_tarik):
		frappe.db.set_value(perangkat.DOCTYPE, pcs[0], "versi_tujuan", lain)
		assert tujuan(pc(pcs[0])) is None, f"{lain} offered"
	assert tujuan({"jenis": "BPT", "versi_tujuan": r1}) is None, "a release offered to another kind"
	frappe.db.set_value(perangkat.DOCTYPE, pcs[0], "versi_tujuan", None)
	_harus(lambda: bawaan("spbe-gate", "900.3.0"), frappe.ValidationError, "belum Siap")

	# --- atur: Siap only, never below the installed version; a change bumps the id, none answers `sama`
	id0 = pc(pcs[0]).pembaruan_id or 0
	assert atur(pcs[0], "900.2.0", 1)["pembaruan_id"] == id0 + 1 and pc(pcs[0]).versi_tujuan == r2
	assert atur(pcs[0], "900.2.0", 1) == {"sama": 1}
	atur(pcs[0], "", 0)
	assert (pc(pcs[0]).versi_tujuan, pc(pcs[0]).update_otomatis, pc(pcs[0]).pembaruan_id) == (None, 0, id0 + 2)
	_harus(lambda: atur(pcs[0], "900.3.0", 1), frappe.ValidationError, "belum Siap")
	_harus(lambda: atur(pcs[0], "1.0", 1), frappe.ValidationError, "Versi tidak sah")
	_harus(lambda: atur(pcs[0], "900.2.0", 2), frappe.ValidationError, "0 atau 1")
	frappe.db.set_value(perangkat.DOCTYPE, pcs[1], "versi_app", "900.2.0")
	_harus(lambda: atur(pcs[1], "900.1.0", 1), frappe.ValidationError, "Turun versi")
	_harus(lambda: atur("PL-99999", "900.2.0", 1), frappe.ValidationError, "PC tidak ada")
	bpt_pc = frappe.db.get_value(perangkat.DOCTYPE, {"jenis": "BPT"}, "name")
	if bpt_pc:
		_harus(lambda: atur(bpt_pc, "", 1), frappe.ValidationError, "belum punya rilis")

	# --- sekarang: needs a Siap target above the installed version
	h = sekarang(pcs[0])
	assert h["versi"] == "900.1.0" and pc(pcs[0]).pembaruan_sekarang == 1, h
	_harus(lambda: sekarang(pcs[1]), frappe.ValidationError, "sudah di versi tujuan")

	# --- bawaan semua ("Terapkan ke semua"): a PC pinned below moves onto the default, one pinned above (a pilot) stays
	frappe.db.set_value(perangkat.DOCTYPE, pcs[1], {"versi_tujuan": r1, "versi_app": "900.0.1"})
	frappe.db.set_value(perangkat.DOCTYPE, pcs[2], "versi_tujuan", r2)
	sebelum = pc(pcs[1]).pembaruan_id or 0
	r15 = _rilis_uji("900.1.5")
	h = bawaan("spbe-gate", "900.1.5", semua=1)
	assert h["pindah"] == [pcs[1]] and pc(pcs[1]).versi_tujuan is None and pc(pcs[1]).pembaruan_id == sebelum + 1, h
	assert pc(pcs[2]).versi_tujuan == r2 and _setelan().bawaan_spbe_gate == r15
	assert tujuan(pc(pcs[1])).versi == "900.1.5" and tujuan(pc(pcs[2])).versi == "900.2.0"

	# --- pastikan: the default window stored only where none is
	frappe.db.set_single_value(SETELAN, {"jendela_mulai": None, "jendela_selesai": "05:00"})
	pastikan()
	assert [frappe.db.get_single_value(SETELAN, f) for f in ("jendela_mulai", "jendela_selesai")] == ["02:00", "05:00"]

	# --- jeda and the window (a fresh BATAS: the section above made many calls)
	_bersih_batas()
	jeda(1)
	assert _setelan().jeda == 1
	jeda(0)
	for mulai, selesai in (("22:00", "01:00"), ("23:30", "00:00"), ("02:00", "02:30"), ("00:00", "23:00")):
		assert setelan(mulai, selesai) == {"mulai": mulai, "selesai": selesai}
		assert (_setelan().jendela_mulai, _setelan().jendela_selesai) == (mulai, selesai)
	for mulai, selesai, teks in (
		("02:00", "02:20", "minimal 30 menit"),
		("02:00", "02:00", "minimal 30 menit"),
		("02:00", "01:30", "minimal 30 menit"),  # 23 h 30 min
		("2:00", "04:45", "HH:MM"),
		("24:00", "04:45", "HH:MM"),
		("02:00", "04:60", "HH:MM"),
		(None, "04:45", "HH:MM"),
		("02:00 ", "04:45", "HH:MM"),
	):
		_harus(lambda: setelan(mulai, selesai), frappe.ValidationError, teks)
	assert (_setelan().jendela_mulai, _setelan().jendela_selesai) == ("00:00", "23:00"), "a refused window was stored"
	_bersih_batas()
	setelan("02:00", "04:45")
	assert riwayat(aksi="setelan") and riwayat(aksi="jeda", hasil="jeda") and riwayat(aksi="bawaan", versi="900.1.5")
	d = daftar()
	assert set(d) == {"rilis", "bawaan", "jeda", "jendela", "token"} and d["token"] is True
	assert d["jendela"] == {"mulai": "02:00", "selesai": "04:45"} and d["bawaan"] == {"spbe-gate": r15}
	assert not {"manifest", "tanda_tangan", "sha256"} & set(d["rilis"][0]), "daftar sends manifest bytes"

	# --- fences: no write without this module
	_harus(lambda: frappe.get_doc({"doctype": DOCTYPE, "produk": "spbe-gate", "versi": "1.0.0"}).insert(ignore_permissions=True, set_name="x-1"), frappe.PermissionError, "hanya diubah oleh sistem")
	_harus(lambda: frappe.delete_doc(DOCTYPE, r1, ignore_permissions=True), frappe.PermissionError, "hanya diubah oleh sistem")
	s = frappe.get_single(SETELAN)
	s.jeda = 1
	_harus(lambda: s.save(ignore_permissions=True), frappe.PermissionError, "lewat tombolnya")
	_harus(lambda: frappe.get_doc({"doctype": RIWAYAT, "aksi": "jeda"}).insert(ignore_permissions=True, set_name="x-2"), frappe.PermissionError)
	baris = frappe.get_all(RIWAYAT, pluck="name", limit=1)
	_harus(lambda: frappe.delete_doc(RIWAYAT, baris[0], ignore_permissions=True), frappe.PermissionError)

	# --- who: an operator and a Guest are refused by every method; outside sumber nobody
	panggilan = (
		lambda: daftar(), lambda: tarik("spbe-gate", "v900.9.9"), lambda: status(r1, "Ditarik"),
		lambda: atur(pcs[0], "", 1), lambda: sekarang(pcs[0]), lambda: jeda(1), lambda: bawaan("spbe-gate", ""),
		lambda: setelan("02:00", "04:45"), lambda: daftar_tag("spbe-gate"),
	)
	for siapa in (OPERATOR, "Guest"):
		if siapa != "Guest" and not frappe.db.exists("User", siapa):
			continue
		frappe.set_user(siapa)
		try:
			for f in panggilan:
				_bersih_batas()
				_harus(f, frappe.PermissionError, akun.TIDAK)
		finally:
			frappe.set_user("Administrator")
	for mode in ("tunggal", "salinan"):
		with replikasi.konfig_uji(bpt_mode=mode):
			for f in panggilan:
				_bersih_batas()
				_harus(f, frappe.PermissionError, akun.TIDAK)
	assert _setelan().bawaan_spbe_gate == r15 and frappe.db.get_value(DOCTYPE, r1, "status") == "Siap", "a refused call wrote"
	# the per-user counter
	_bersih_batas()
	for _ in range(BATAS[0]):
		daftar()
	e = _harus(daftar, frappe.RateLimitExceededError, "Ditolak. ID")
	assert _sebab(e) == "tolak:perangkat:batas"
	_bersih_batas()

	# --- the request addendum's rules (contract 2.1, additions C)
	waktu = "2026-12-20T03:00:00+07:00"
	baik = {"id": 1, "versi": "1.4.0", "hasil": "selesai", "langkah": "selesai", "waktu": waktu, "kode": ""}
	assert periksa_lapor(None, None) == (None, None)
	assert periksa_lapor("1.4.0", {**baik, "pemicu": "tablet"})[1]["pemicu"] == "tablet"
	for apa, v, p in (
		("versi_app 1.4", "1.4", None),
		("versi_app int", 140, None),
		("pemicu manual", None, {**baik, "pemicu": "manual"}),
		("pemicu None", None, {**baik, "pemicu": None}),
		("extra key", None, {**baik, "lain": 1}),
		("missing kode", None, {k: v for k, v in baik.items() if k != "kode"}),
		("id 0", None, {**baik, "id": 0}),
		("id True", None, {**baik, "id": True}),
		("id too big", None, {**baik, "id": ID_MAKS + 1}),
		("hasil x", None, {**baik, "hasil": "x"}),
		("langkah x", None, {**baik, "langkah": "x"}),
		("naive waktu", None, {**baik, "waktu": "2026-12-20T03:00:00"}),
		("kode upper", None, {**baik, "kode": "SALAH"}),
		("kode long", None, {**baik, "kode": "a" * 41}),
		("a list", None, [baik]),
	):
		assert periksa_lapor(v, p) is None, apa

	# --- audit: every action logged, nothing of the manifest's signature or the token
	isi_log = open(jalur_log).read()[awal_log:] if os.path.exists(jalur_log) else ""
	hasil = {frappe.parse_json(b[b.index("{") :]).get("hasil") for b in isi_log.splitlines() if "{" in b}
	assert {f"rilis:{a}" for a in ("tarik", "berkas", "status", "atur", "sekarang", "bawaan", "jeda", "setelan")} <= hasil, hasil
	assert "github_pat_uji" not in isi_log, "the token reached the audit log"


def _uji_lapor(m, s, sebagai, ditolak, lapor_m, row, bersih) -> None:
	"""Inside `perangkat._uji_umur` (a PC BPT `m`, a PC SPBE `s`, both active; its faked cloud and rollback): lapor's
	update addendum (contract 2) and the unduh door (contract 4)."""
	try:
		_uji_lapor_isi(m, s, sebagai, ditolak, lapor_m, row, bersih)
	finally:
		_buang_berkas_uji()


def _uji_lapor_isi(m, s, sebagai, ditolak, lapor_m, row, bersih) -> None:
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt.perangkat import TEKS_BERKAS_BELUM, TEKS_BUKAN_TUJUAN, TEKS_PARAM, BelumWaktunya, _harus, lapor, unduh

	_tulis_setelan(bawaan_spbe_gate=None, jeda=0, jendela_mulai="02:00", jendela_selesai="04:45")
	frappe.db.set_value(perangkat.DOCTYPE, s.nama, {"versi_tujuan": None, "pembaruan_id": 0, "versi_app": None})

	# the old body (no addendum): works, `pembaruan` null for a PC SPBE, none at all for a PC BPT
	j = sebagai(s.user, s.sidik, lapor_m())
	assert "pembaruan" in j and j["pembaruan"] is None, j
	assert "pembaruan" not in sebagai(m.user, m.sidik, lapor_m()), "a PC BPT got pembaruan"
	sebagai(s.user, s.sidik, lapor_m(versi_app="900.0.1"))
	assert row(s.nama).versi_app == "900.0.1"
	sebagai(s.user, s.sidik, lapor_m())
	assert row(s.nama).versi_app == "900.0.1", "an old body cleared versi_app"

	# a default: the first order is id 1, the answer carries the signed manifest and the window
	r1, r2 = _rilis_uji("900.1.0"), _rilis_uji("900.2.0")
	r_uji, r_tarik = _rilis_uji("900.3.0", "Uji"), _rilis_uji("900.4.0", "Ditarik")
	_tulis_setelan(bawaan_spbe_gate=r1)
	p = sebagai(s.user, s.sidik, lapor_m())["pembaruan"]
	kunci = {"id", "produk", "versi", "sha256", "ukuran", "manifest", "tanda_tangan", "sekarang", "otomatis", "jeda", "jendela"}
	assert set(p) == kunci and (p["id"], p["produk"], p["versi"]) == (1, "spbe-gate", "900.1.0"), p
	assert p["jendela"] == {"mulai": "02:00", "selesai": "04:45"} and p["otomatis"] is True and p["jeda"] is False, p
	assert row(s.nama).pembaruan_id == 1
	assert "pembaruan" not in sebagai(m.user, m.sidik, lapor_m()), "a PC BPT got pembaruan with a default set"
	# an Uji or Ditarik own target is never offered (no fallback to the default either)
	for lain in (r_uji, r_tarik):
		frappe.db.set_value(perangkat.DOCTYPE, s.nama, "versi_tujuan", lain)
		assert sebagai(s.user, s.sidik, lapor_m())["pembaruan"] is None, lain
	frappe.db.set_value(perangkat.DOCTYPE, s.nama, "versi_tujuan", None)
	# jeda and a window crossing midnight reach the answer
	_tulis_setelan(jeda=1, jendela_mulai="22:00", jendela_selesai="01:00")
	p = sebagai(s.user, s.sidik, lapor_m())["pembaruan"]
	assert p["jeda"] is True and p["jendela"] == {"mulai": "22:00", "selesai": "01:00"}, p
	_tulis_setelan(jeda=0, jendela_mulai="02:00", jendela_selesai="04:45")

	# a result whose id is the row's is stored, with one Riwayat line per change; another id is ignored
	def hasil(**kw):
		return {"id": 1, "versi": "900.1.0", "hasil": "gagal", "langkah": "periksa", "waktu": "2026-12-20T03:10:00+07:00", "kode": "health-timeout", "pemicu": "jadwal", **kw}

	def baris_riwayat():
		return frappe.get_all(RIWAYAT, filters={"perangkat": s.nama, "aksi": "hasil"}, fields=["hasil", "pemicu", "kode", "langkah", "oleh"])

	sebagai(s.user, s.sidik, lapor_m(versi_app="900.0.1", pembaruan=hasil()))
	r = row(s.nama)
	assert (r.pembaruan_hasil, r.pembaruan_pesan) == ("gagal", "periksa health-timeout"), r
	assert baris_riwayat() == [{"hasil": "gagal", "pemicu": "jadwal", "kode": "health-timeout", "langkah": "periksa", "oleh": s.user}]
	sebagai(s.user, s.sidik, lapor_m(pembaruan=hasil()))
	assert len(baris_riwayat()) == 1, "the same result twice wrote two lines"
	sebagai(s.user, s.sidik, lapor_m(pembaruan=hasil(id=7, hasil="selesai", langkah="selesai", kode="")))
	assert row(s.nama).pembaruan_hasil == "gagal" and len(baris_riwayat()) == 1, "an older order's result was stored"
	# "Update sekarang" stays pending while berjalan, ends with any other result
	frappe.db.set_value(perangkat.DOCTYPE, s.nama, "pembaruan_sekarang", 1)
	p = sebagai(s.user, s.sidik, lapor_m(pembaruan=hasil(hasil="berjalan", langkah="unduh", kode="", pemicu="cloud")))["pembaruan"]
	assert p["sekarang"] is True and row(s.nama).pembaruan_sekarang == 1, p
	p = sebagai(s.user, s.sidik, lapor_m(pembaruan=hasil(hasil="selesai", langkah="selesai", kode="", pemicu="tablet")))["pembaruan"]
	assert p["sekarang"] is False and row(s.nama).pembaruan_sekarang == 0, p
	assert {b["pemicu"] for b in baris_riwayat()} == {"jadwal", "cloud", "tablet"}
	# a broken addendum is a 417 and stores nothing
	for apa, kw in (
		("pemicu manual", {"pembaruan": hasil(pemicu="manual")}),
		("extra key", {"pembaruan": {**hasil(), "lain": 1}}),
		("id 0", {"pembaruan": hasil(id=0)}),
		("versi_app 1.0", {"versi_app": "1.0"}),
		("a list", {"pembaruan": [hasil()]}),
	):
		e = _harus(lambda: sebagai(s.user, s.sidik, lapor_m(**kw)), frappe.ValidationError)
		assert type(e) is frappe.ValidationError and TEKS_PARAM in str(e), f"{apa}: {type(e).__name__} {e}"
	assert row(s.nama).pembaruan_hasil == "selesai"

	# unduh: the target's bytes (200), a resume (206), the accel answer behind frappe_docker's frontend
	isi = open(jalur_berkas(frappe.db.get_value(DOCTYPE, r1, "sha256")), "rb").read()

	def dengan(fn, **kepala):
		def jalan():
			asal = frappe.local.request
			h = {k: v for k, v in asal.headers.items() if k.lower().startswith("x-")} | kepala
			frappe.local.request = Request(
				EnvironBuilder(path="/api/method/bpt.perangkat.unduh", method="POST", headers=h).get_environ()
			)
			try:
				return fn()
			finally:
				frappe.local.request = asal

		return jalan

	def badan(resp):
		try:
			return b"".join(resp.response)
		finally:
			resp.close()

	bersih()
	resp = sebagai(s.user, s.sidik, lambda: unduh(versi="900.1.0"))
	assert resp.status_code == 200 and badan(resp) == isi and resp.headers["Cache-Control"] == "no-store", resp
	bersih()
	resp = sebagai(s.user, s.sidik, dengan(lambda: unduh(versi="900.1.0"), Range="bytes=5-"))
	assert resp.status_code == 206 and badan(resp) == isi[5:], (resp.status_code, resp.headers)
	assert resp.headers["Content-Range"] == f"bytes 5-{len(isi) - 1}/{len(isi)}", resp.headers
	bersih()
	resp = sebagai(s.user, s.sidik, dengan(lambda: unduh(versi="900.1.0"), **{"X-Use-X-Accel-Redirect": "True"}))
	sha = frappe.db.get_value(DOCTYPE, r1, "sha256")
	assert resp.headers["X-Accel-Redirect"] == f"/protected/private/{FOLDER}/{sha}.tar.gz" and badan(resp) == b"", resp.headers
	# another PC's version (a Siap release that is not this PC's target), a bad versi, a PC BPT: refused
	bersih()
	e = _harus(lambda: sebagai(s.user, s.sidik, lambda: unduh(versi="900.2.0")), BelumWaktunya, TEKS_BUKAN_TUJUAN)
	assert e.http_status_code == 409
	_harus(lambda: sebagai(s.user, s.sidik, lambda: unduh(versi="1.0")), frappe.ValidationError, TEKS_PARAM)
	_harus(lambda: sebagai(m.user, m.sidik, lambda: unduh(versi="900.1.0")), BelumWaktunya, TEKS_BUKAN_TUJUAN)
	# the device check first: no or another certificate, no gate secret
	ditolak("perangkat:sidik", s.user, "0" * 64, lambda: unduh(versi="900.1.0"))
	ditolak("perangkat:gerbang", s.user, s.sidik, lambda: unduh(versi="900.1.0"), gerbang_kirim=None)
	# the file gone: a plain 503, no exception
	os.remove(jalur_berkas(sha))
	bersih()
	frappe.local.response.pop("http_status_code", None)
	assert sebagai(s.user, s.sidik, lambda: unduh(versi="900.1.0")) is None
	assert frappe.local.response.pop("http_status_code", None) == 503
	# 10 an hour per account
	bersih()
	for _ in range(perangkat.BATAS_UNDUH[0]):
		sebagai(s.user, s.sidik, lambda: unduh(versi="900.1.0"))
	_harus(lambda: sebagai(s.user, s.sidik, lambda: unduh(versi="900.1.0")), frappe.RateLimitExceededError, "Ditolak. ID")
	frappe.local.response.pop("http_status_code", None)
	frappe.clear_messages()
	assert TEKS_BERKAS_BELUM
	bersih()
