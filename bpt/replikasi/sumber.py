"""The cloud's read-only replication endpoint (mode `sumber`; design §6.2). Pertamina's on-prem copy pulls the change
log through `tarik`; this module decides who may call it and builds the pages it serves (`halaman`).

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
   judged by `blokir.panggilan()` (every spelling of a path), never with a session, and only as exactly key:secret.
5. `_jaga()`, first in every endpoint: the caller is a replication user (any other logged-in user is refused first,
   its audit line throttled to one per user per minute so a loop cannot flush the log); mode sumber; the gate
   compared in constant time; the user is a registered client; the SHA-256 of its client certificate (PEM
   unescaped, DER hashed) is registered FOR THAT USER, so a leaked API key is useless without its certificate;
   `X-BPT-IP` in that client's networks (Frappe takes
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
import json
import os
import re
import secrets
import ssl
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, NoReturn
from urllib.parse import unquote

import frappe

from bpt import replikasi
from bpt.replikasi import skema

# what the replication user may call (layer 4b); nginx's `location =` list must match (P4)
METODE = (
	"bpt.replikasi.sumber.tarik",
	"bpt.replikasi.sumber.ringkasan",
	"bpt.replikasi.sumber.daftar",
	"bpt.replikasi.sumber.ambil",
	"bpt.replikasi.sumber.alokasi",
)
VERSI = 1  # wire format version
BATAS_PANGGIL = 120  # calls per JENDELA s per certificate; config bpt_replikasi_batas_panggil overrides
JENDELA = 60
BATAS_HALAMAN = 1000  # most log rows per tarik page
BATAS_DETIK = 30  # one request's time budget, and max_statement_time of every endpoint's queries
RENTANG_MAKS = 400  # most days one ringkasan covers
AMBIL_MAKS = 500  # most names one ambil returns
ALOKASI_BARIS = 1000  # most Alokasi rows one push carries (§6.6)
ALOKASI_BYTE = 400_000  # most bytes of its JSON, checked before parsing (a row is at most ~250)
ALOKASI_DEPAN = 300  # seconds a row's `diubah` may be ahead of the cloud's clock
ALOKASI_TIDAK_ADA = 50  # names not found here sent back at most
_KUNCI_ALOKASI = frozenset(("bpt", "alokasi_harian", "annealing", "diubah"))
_POLA_DIUBAH = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(\.\d{1,6})?")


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


def _tolak_bukan_klien(info: dict) -> NoReturn:
	"""Refuse a caller who is not a replication user (any logged-in Desk user can reach `tarik`), with the same text
	as every refusal, but log at most one line per user per minute (`replikasi.audit_terbatas`): a loop of calls
	would otherwise flush the rotated audit log before any rate limit."""
	id = secrets.token_hex(8)
	replikasi.audit_terbatas("bukan-klien", info["user"], hasil="tolak:bukan-klien", id=id, **info)
	frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)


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
	if not replikasi.pengguna_replikasi(user):
		_tolak_bukan_klien(info)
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
	if not isinstance(data, dict):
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
	try:
		batas = int(replikasi.konfig("bpt_replikasi_batas_panggil", BATAS_PANGGIL))
	except TypeError, ValueError:
		replikasi.tolak("batas-config", **info)
	kunci = _kunci_batas(s)
	# count first, then give the window: INCRBY creates a missing key without a TTL (a first call, or a key that
	# expired between two commands), and such a key would 429 this certificate forever. So whoever sees 1, or a key
	# with no TTL (-1), sets it; no read-then-write window is left in which a key can stay without a TTL.
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA)
	if n > batas:
		id = secrets.token_hex(8)
		replikasi.audit(hasil="tolak:batas", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)

	id = secrets.token_hex(8)
	# "lolos", not "ok": the endpoint writes the one "ok" line per call, with its counts
	replikasi.audit(hasil="lolos", id=id, path=replikasi.jalur(), **info)
	return frappe._dict(user=user, sidik=s, ip=ip, id=id)


_GANTI = ("ganti_nama", "gabung")


def _lipat(nama: str) -> str:
	"""A name as MariaDB's case-insensitive, space-padding collation compares it."""
	return nama.casefold().rstrip(" ")


def _halaman(kursor: int, batas: int) -> tuple[dict, int]:
	"""`halaman` plus the number of log rows the page covered (for the audit line)."""
	baris = frappe.db.sql(
		"select `ref_doctype`, `nama`, `jenis`, `nama_lama`, `urutan` from `tabLog Replikasi` "
		"where `urutan` > %s order by `urutan` limit %s",
		(kursor, batas + 1),
		as_dict=True,
	)
	ada_lagi = len(baris) > batas
	baris = baris[:batas]
	urutan_akhir = baris[-1]["urutan"] if baris else kursor

	# doctype -> folded name -> (spelling as logged, last urutan in this page). Names are compared folded: MariaDB's
	# collation is case-insensitive (and pads trailing spaces), and Frappe logs a rename's `old` as the caller spelled
	# it, so an exact-match dict would miss (KeyError: the page 500s forever) or delete a record that exists
	sentuh: dict[str, dict[str, tuple[str, int]]] = {}
	ganti = []
	for b in baris:
		dt = b["ref_doctype"]
		if dt not in skema.REPLIKA:
			continue  # the allowlist holds on the way out too
		sentuh.setdefault(dt, {})[_lipat(b["nama"])] = (b["nama"], b["urutan"])
		if b["jenis"] in _GANTI:
			ganti.append(
				{"doctype": dt, "lama": b["nama_lama"], "baru": b["nama"], "gabung": b["jenis"] == "gabung"}
			)

	rekaman, hapus = {}, []
	for dt in skema.REPLIKA:  # dependency order: on-prem writes links before the records that use them
		nama = sentuh.get(dt)
		if not nama:
			continue
		ada = skema.baca(dt, [n for n, _ in nama.values()])
		if ada:
			rekaman[dt] = ada
		hilang = set(nama) - {_lipat(d["name"]) for d in ada}
		if not hilang:
			continue
		# a name renamed away after its last touch here is not deleted: the page holding that rename carries the
		# new state (a rename not numbered yet counts too)
		pindah = frappe.db.sql(
			"select `nama_lama`, `urutan` from `tabLog Replikasi` where `ref_doctype` = %s and `jenis` in %s "
			"and `nama_lama` in %s",
			(dt, _GANTI, [nama[k][0] for k in hilang]),
			as_dict=True,
		)
		lewat = set()
		for p in pindah:
			k = _lipat(p["nama_lama"] or "")
			if k in hilang and (p["urutan"] is None or p["urutan"] > nama[k][1]):
				lewat.add(k)
		hapus += [
			{"doctype": dt, "nama": nama[k][0]} for k in sorted(hilang - lewat, key=lambda k: nama[k][1])
		]
	hasil = {
		"rekaman": rekaman,
		"hapus": hapus,
		"ganti_nama": ganti,
		"urutan_terakhir": urutan_akhir,
		"ada_lagi": ada_lagi,
	}
	return hasil, len(baris)


def halaman(kursor: int, batas: int) -> dict:
	"""One page of the change log after `kursor`: read only, no auth (`tarik` guards it), one snapshot.

	`ganti_nama` (in `urutan` order) is applied first on-prem, then `rekaman` (current rows, children nested) in
	`REPLIKA` order, then `hapus`. A name the page touched is sent as its current row if it exists; if it is gone
	because it was renamed after its last touch here, it is skipped (the rename's page carries the new name);
	otherwise it is a `hapus`. Log rows of a DocType outside `REPLIKA` are skipped but still move the cursor."""
	return _halaman(kursor, batas)[0]


def _waktu_kueri_habis(e: Exception) -> bool:
	"""A statement killed by max_statement_time (MariaDB 1969): Frappe passes it on as the driver's raw
	OperationalError (its QueryTimeoutError is a lock wait timeout, 1205), so both are recognised here."""
	if isinstance(e, frappe.QueryTimeoutError):
		return True
	cek = getattr(frappe.db, "is_statement_timeout", None)
	try:
		return bool(cek and cek(e))
	except Exception:
		return False


@contextmanager
def _batas_waktu(jaga: frappe._dict, metode: str):
	"""Time limits of one endpoint call. Yields the deadline (`time.monotonic()` + BATAS_DETIK) that `cocok` spends
	query by query (`cocok._jatah`); every statement runs under `max_statement_time` (BATAS_DETIK, at least 1 s:
	0 would mean no limit). A statement that times out (`_waktu_kueri_habis`; else a bare 500 with no id and
	no closing audit line) or a spent budget is 417 "Waktu habis. ID" with a `tolak:waktu` audit line. The
	connection gets its own max_statement_time back, so one that outlives the request keeps its limit."""
	from bpt.replikasi import cocok

	tenggat = time.monotonic() + BATAS_DETIK
	lama = frappe.db.sql("select @@session.max_statement_time")[0][0]
	frappe.db.sql("set session max_statement_time = %s", (max(1, BATAS_DETIK),))
	try:
		yield tenggat
	except Exception as e:
		if isinstance(e, cocok.WaktuHabis):
			sebab = "anggaran"
		elif _waktu_kueri_habis(e):
			sebab = "kueri"
		else:
			raise
		replikasi.audit(hasil="tolak:waktu", id=jaga.id, user=jaga.user, metode=metode, sebab=sebab)
		frappe.throw(f"Waktu habis. ID {jaga.id}", frappe.ValidationError)
	finally:
		try:
			frappe.db.sql("set session max_statement_time = %s", (lama,))
		except Exception:
			pass  # a dead connection is not reused; never hide the endpoint's own error behind this one


def _tolak_parameter(jaga: frappe._dict, **isi) -> NoReturn:
	"""417 for a broken parameter, generic text plus the request id; what was wrong is not echoed back."""
	replikasi.audit(hasil="tolak:parameter", id=jaga.id, user=jaga.user, **isi)
	frappe.throw(f"Parameter tidak valid. ID {jaga.id}", frappe.ValidationError)


def _versi(jaga: frappe._dict, versi) -> None:
	try:
		if int(versi) != VERSI:
			raise ValueError
	except TypeError, ValueError:
		_tolak_parameter(jaga)


def _ok(jaga: frappe._dict, metode: str, mulai: float, **isi) -> None:
	replikasi.audit(
		hasil="ok",
		metode=metode,
		ms=round((time.monotonic() - mulai) * 1000),
		id=jaga.id,
		user=jaga.user,
		**isi,
	)


def _tanggal(x) -> date:
	if not isinstance(x, str) or len(x) != 10:
		raise ValueError
	return date.fromisoformat(x)


@frappe.whitelist(methods=["GET"])
def tarik(versi: int | str, kursor: int | str, batas: int | str = 500) -> dict:
	"""One page of the change log after `kursor` for the on-prem copy (§6.2). The parameters are typed loosely so
	Frappe's own type check (whose error names the argument) never answers before `_jaga`."""
	mulai = time.monotonic()
	jaga = _jaga()
	info = {"id": jaga.id, "user": jaga.user}
	try:
		versi, kursor, batas = int(versi), int(kursor), int(batas)
		if versi != VERSI or kursor < 0 or not 1 <= batas <= BATAS_HALAMAN:
			raise ValueError
	except TypeError, ValueError:
		_tolak_parameter(jaga)

	with _batas_waktu(jaga, "tarik"):
		return _tarik(jaga, info, kursor, batas, mulai)


def _tarik(jaga: frappe._dict, info: dict, kursor: int, batas: int, mulai: float) -> dict:
	from bpt.replikasi import log

	if not log.urutkan():
		frappe.db.commit()  # the sequencer was busy: still read from a fresh snapshot (a GET writes nothing)
	# every read from here on shares one snapshot (REPEATABLE READ, taken at the first read)
	if kursor > log.urutan_terakhir():
		# the cloud was restored from an older backup: on-prem must alarm and resync in full (§6.5). Checked
		# before konfirmasi, so a cursor from the future never lets bersihkan purge rows
		replikasi.audit(hasil="kursor_di_depan", kursor=kursor, **info)
		frappe.throw(f"Kursor di depan sumber. ID {jaga.id}", frappe.ValidationError)
	if kursor < log.urutan_terendah() - 1:
		# the rows after this cursor are purged already (a client added after a purge, or on-prem restored to an old
		# cursor): a page from here would silently miss them. Re-run isi_awal and start from a newer cursor
		replikasi.audit(hasil="kursor_terlalu_lama", kursor=kursor, **info)
		frappe.throw(f"Kursor terlalu lama. ID {jaga.id}", frappe.ValidationError)
	log.konfirmasi(jaga.user, kursor)
	hasil, baris = _halaman(kursor, batas)
	replikasi.audit(
		hasil="ok",
		kursor=kursor,
		batas=batas,
		baris=baris,
		rekaman=sum(len(v) for v in hasil["rekaman"].values()),
		hapus=len(hasil["hapus"]),
		ganti_nama=len(hasil["ganti_nama"]),
		ms=round((time.monotonic() - mulai) * 1000),
		**info,
	)
	return {"versi": VERSI, "id": jaga.id, "waktu_server": frappe.utils.now(), **hasil}


@frappe.whitelist(methods=["GET"])
def ringkasan(versi: int | str | None = None, dari: str | None = None, sampai: str | None = None) -> dict:
	"""Content hashes per partition (`cocok.ringkasan`) for reconciliation (§6.4): Retest Tabung for `dari`..`sampai`
	(YYYY-MM-DD, at most RENTANG_MAKS days), the other DocTypes whole. Parameters typed loosely and optional, like
	`tarik`, so Frappe's own argument check never answers before `_jaga`."""
	from bpt.replikasi import cocok

	mulai = time.monotonic()
	jaga = _jaga()
	_versi(jaga, versi)
	try:
		d, s = _tanggal(dari), _tanggal(sampai)
		if not 0 <= (s - d).days < RENTANG_MAKS:
			raise ValueError
	except TypeError, ValueError:
		_tolak_parameter(jaga)
	with _batas_waktu(jaga, "ringkasan") as tenggat:
		hasil = cocok.ringkasan(d, s, tenggat)
	_ok(
		jaga,
		"ringkasan",
		mulai,
		dari=d,
		sampai=s,
		partisi=sum(len(v) for v in hasil.values()),
		baris=sum(n for v in hasil.values() for n, _ in v.values()),
	)
	return {"versi": VERSI, "id": jaga.id, "waktu_server": frappe.utils.now(), "ringkasan": hasil}


@frappe.whitelist(methods=["GET"])
def daftar(versi: int | str | None = None, doctype: str | None = None, partisi: str | None = None) -> dict:
	"""Name -> row hash of one partition (`cocok.daftar`). A partition over `cocok.DAFTAR_MAKS` rows is 417
	"Partisi terlalu besar": the copy then knows to fetch it another way, not that its parameters are wrong."""
	from bpt.replikasi import cocok

	mulai = time.monotonic()
	jaga = _jaga()
	_versi(jaga, versi)
	try:
		cocok.urai(doctype, partisi)
	except ValueError:
		_tolak_parameter(jaga)
	with _batas_waktu(jaga, "daftar") as tenggat:
		try:
			hasil = cocok.daftar(doctype, partisi, tenggat)
		except cocok.PartisiBesar:
			frappe.clear_messages()
			replikasi.audit(hasil="tolak:partisi-besar", id=jaga.id, user=jaga.user, doctype=doctype)
			frappe.throw(f"Partisi terlalu besar. ID {jaga.id}", frappe.ValidationError)
	_ok(jaga, "daftar", mulai, doctype=doctype, baris=len(hasil))
	return {"versi": VERSI, "id": jaga.id, "waktu_server": frappe.utils.now(), "daftar": hasil}


@frappe.whitelist(methods=["GET"])
def ambil(versi: int | str | None = None, doctype: str | None = None, nama: str | None = None) -> dict:
	"""Current rows (`skema.baca`, children nested) of the named records, `nama` a JSON list of at most AMBIL_MAKS
	names. Names that do not exist are left out: the copy compares what it asked with what came."""
	mulai = time.monotonic()
	jaga = _jaga()
	_versi(jaga, versi)
	try:
		if not isinstance(doctype, str) or doctype not in skema.REPLIKA or not isinstance(nama, str):
			raise ValueError
		daftar_nama = frappe.parse_json(nama)
		if not isinstance(daftar_nama, list) or len(daftar_nama) > AMBIL_MAKS:
			raise ValueError
		if not all(isinstance(n, str) and 0 < len(n) <= 140 for n in daftar_nama):
			raise ValueError
	except TypeError, ValueError:
		_tolak_parameter(jaga)
	with _batas_waktu(jaga, "ambil"):
		hasil = skema.baca(doctype, daftar_nama)
	_ok(jaga, "ambil", mulai, doctype=doctype, diminta=len(daftar_nama), baris=len(hasil))
	return {"versi": VERSI, "id": jaga.id, "waktu_server": frappe.utils.now(), "rekaman": hasil}


def _baris_alokasi(baris) -> list[tuple[str, int, int, datetime]]:
	"""The pushed rows, whole or not at all (§6.6): a JSON list of at most ALOKASI_BARIS dicts with exactly `bpt`
	(1-140 characters, no control character), `alokasi_harian` (an int 0..ALOKASI_MAKS, never a bool, float or
	string), `annealing` (0 or 1, the same) and `diubah` (`YYYY-MM-DD HH:MM:SS[.ffffff]`, at most ALOKASI_DEPAN
	seconds ahead of this server's clock), each BPT once (as MariaDB compares names). Anything else: ValueError."""
	from bpt.alokasi import ALOKASI_MAKS

	if not isinstance(baris, str) or len(baris.encode()) > ALOKASI_BYTE:
		raise ValueError
	daftar_baris = json.loads(baris)
	if not isinstance(daftar_baris, list) or len(daftar_baris) > ALOKASI_BARIS:
		raise ValueError
	batas_depan = frappe.utils.now_datetime() + timedelta(seconds=ALOKASI_DEPAN)
	hasil, dilihat = [], set()
	for b in daftar_baris:
		if not isinstance(b, dict) or set(b) != _KUNCI_ALOKASI:
			raise ValueError
		bpt, n, an, diubah = b["bpt"], b["alokasi_harian"], b["annealing"], b["diubah"]
		if (
			not isinstance(bpt, str)
			or not 0 < len(bpt) <= 140
			or any(ord(c) < 32 or c == "\x7f" for c in bpt)
		):
			raise ValueError
		if type(n) is not int or not 0 <= n <= ALOKASI_MAKS or type(an) is not int or an not in (0, 1):
			raise ValueError
		if not isinstance(diubah, str) or not _POLA_DIUBAH.fullmatch(diubah):
			raise ValueError
		waktu = datetime.fromisoformat(diubah)
		if waktu > batas_depan:
			raise ValueError
		lipat = _lipat(bpt)
		if lipat in dilihat:
			raise ValueError
		dilihat.add(lipat)
		hasil.append((bpt, n, an, waktu))
	return hasil


@frappe.whitelist(methods=["POST"])
def alokasi(versi: int | str | None = None, baris: Any = None) -> dict:
	"""The copy pushes its Alokasi Tabung figures (§6.6, T25): the one write path from the copy to the cloud. `baris`
	is validated whole first (`_baris_alokasi`; one bad row refuses the call, 417). A row is applied only when its
	`diubah` (the copy's `modified`) is newer than the stored `diubah_salinan`, so a replay or a push that arrives
	late never overwrites newer figures (Review Focus 2); the rows are read `for update`, so two pushes at once
	apply in order. Names the cloud does not have are skipped and returned (at most ALOKASI_TIDAK_ADA). Written
	with `db.set_value(update_modified=False)` and `frappe.flags.bpt_replikasi` (past `alokasi.cek_tulis`); Alokasi
	Tabung is not in `REPLIKA`, so there is no change log row to write. `baris` is untyped so Frappe's own argument
	check (whose error names the argument) never answers before `_jaga`."""
	from bpt.alokasi import DT

	mulai = time.monotonic()
	jaga = _jaga()
	_versi(jaga, versi)
	try:
		daftar_baris = _baris_alokasi(baris)
	except TypeError, ValueError, RecursionError:
		_tolak_parameter(jaga, metode="alokasi")

	diterima, lewat, tidak_ada = 0, 0, []
	with _batas_waktu(jaga, "alokasi"):
		ada = {}
		nama = [b[0] for b in daftar_baris]
		for i in range(0, len(nama), 500):
			potong = nama[i : i + 500]
			for n, d in frappe.db.sql(
				f"select `name`, `diubah_salinan` from `tab{DT}` where `name` in ({', '.join(['%s'] * len(potong))}) "
				"for update",
				potong,
			):
				ada[_lipat(n)] = (n, d)
		lama_flag = frappe.flags.bpt_replikasi
		frappe.flags.bpt_replikasi = True
		try:
			for bpt, n, an, waktu in daftar_baris:
				simpan = ada.get(_lipat(bpt))
				if simpan is None:
					tidak_ada.append(bpt)
				elif simpan[1] and waktu <= frappe.utils.get_datetime(simpan[1]):
					lewat += 1
				else:
					frappe.db.set_value(
						DT,
						simpan[0],
						{"alokasi_harian": n, "annealing": an, "diubah_salinan": waktu},
						update_modified=False,
					)
					diterima += 1
		finally:
			frappe.flags.bpt_replikasi = lama_flag
	_ok(
		jaga,
		"alokasi",
		mulai,
		baris=len(daftar_baris),
		diterima=diterima,
		lewat=lewat,
		tidak_ada=len(tidak_ada),
	)
	return {
		"versi": VERSI,
		"id": jaga.id,
		"diterima": diterima,
		"lewat": lewat,
		"tidak_ada": tidak_ada[:ALOKASI_TIDAK_ADA],
	}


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
		lain = frappe.get_all(
			"Has Role",
			filters={"parent": email, "parenttype": "User", "role": ("!=", replikasi.PERAN)},
			pluck="role",
		)
		if lain:
			# rotating would strip these roles: never turn a real account into the replication client
			frappe.throw(f"{email} sudah dipakai akun lain, pilih email baru.", frappe.ValidationError)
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
AKUN_LAIN = "cek-sumber-lain@contoh.invalid"  # a real account buat_klien must not take over
AKUN_DESK = "cek-sumber-desk@contoh.invalid"  # a Desk user who is not a replication client
AKUN_TOKEN = "cek-sumber-token@contoh.invalid"  # a Desk user with its own API key


def _check_halaman():
	"""Part 1 of `_check`, rolled back: the page builder, called directly."""
	from bpt.replikasi import log
	from bpt.replikasi.skema import TERLARANG, kolom

	r = frappe.db.get_value("Retest Tabung", {}, "name", order_by="name")
	assert r, "run bpt.setup.seed_demo first"

	def kunci_terlarang(x):
		if isinstance(x, dict):
			return set(x) & set(TERLARANG) | {k for v in x.values() for k in kunci_terlarang(v)}
		if isinstance(x, list):
			return {k for v in x for k in kunci_terlarang(v)}
		return set()

	try:
		with replikasi.konfig_uji(bpt_mode="sumber"):
			k0 = log.urutan_terakhir()
			for n in ("Cek Halaman A", "Cek Halaman C"):
				frappe.get_doc({"doctype": "Workstation Type", "workstation_type": n}).insert(
					ignore_permissions=True
				)
			frappe.rename_doc("Workstation Type", "Cek Halaman A", "Cek Halaman B", force=True)
			frappe.delete_doc("Workstation Type", "Cek Halaman C", ignore_permissions=True)
			log.catat("Retest Tabung", r)
			log._beri_urutan()

			h = halaman(k0, 1)  # only "simpan A": A is gone, renamed on a later page
			assert h["ganti_nama"] == [] and h["hapus"] == [] and h["rekaman"] == {}, h
			assert h["ada_lagi"] and h["urutan_terakhir"] == k0 + 1, h
			h = halaman(k0, 1000)
			assert h["ganti_nama"] == [
				{
					"doctype": "Workstation Type",
					"lama": "Cek Halaman A",
					"baru": "Cek Halaman B",
					"gabung": False,
				}
			], h["ganti_nama"]
			assert [d["name"] for d in h["rekaman"]["Workstation Type"]] == ["Cek Halaman B"], h["rekaman"]
			assert h["hapus"] == [{"doctype": "Workstation Type", "nama": "Cek Halaman C"}], h["hapus"]
			assert not h["ada_lagi"] and h["urutan_terakhir"] == log.urutan_terakhir()
			assert list(h["rekaman"]) == [dt for dt in skema.REPLIKA if dt in h["rekaman"]], (
				"not in REPLIKA order"
			)
			rt = [d for d in h["rekaman"]["Retest Tabung"] if d["name"] == r]
			assert rt and rt[0]["jejak_proses"], f"{r} came without its Jejak Proses"
			assert all(set(b) == set(kolom("Jejak Proses Tabung")) for b in rt[0]["jejak_proses"])
			assert not kunci_terlarang(h), f"a forbidden key on the wire: {kunci_terlarang(h)}"

			k = log.urutan_terakhir()
			h = halaman(k, 10)
			assert h == {
				"rekaman": {},
				"hapus": [],
				"ganti_nama": [],
				"urutan_terakhir": k,
				"ada_lagi": False,
			}, h

			# names differ only in case from what the log holds (MariaDB compares case-insensitively; Frappe logs a
			# rename's `old` as the caller typed it): no KeyError, no hapus for a record that exists
			log.catat("Workstation Type", "cek halaman b")  # exists as "Cek Halaman B"
			log.catat("Workstation Type", "Cek Halaman Z")  # gone, renamed away below under another casing
			log.catat("Workstation Type", "Cek Halaman Y", "ganti_nama", "cek halaman z")
			log._beri_urutan()
			h = halaman(k, 100)
			assert [d["name"] for d in h["rekaman"]["Workstation Type"]] == ["Cek Halaman B"], h["rekaman"]
			assert h["hapus"] == [{"doctype": "Workstation Type", "nama": "Cek Halaman Y"}], h["hapus"]
	finally:
		frappe.db.rollback()


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.sumber._check`.

	Real HTTP through Frappe's WSGI app, like `auth._check`, so it COMMITS: it runs only on a standalone site (real
	config) with an empty Log Replikasi table, and deletes its throwaway user, key file and rate-limit key in
	`finally`."""
	import glob
	import os
	import re
	import secrets
	import tempfile
	from datetime import UTC, datetime, timedelta
	from urllib.parse import quote, urlencode

	import frappe.app
	from cryptography import x509
	from cryptography.hazmat.primitives import hashes, serialization
	from cryptography.hazmat.primitives.asymmetric import ec
	from cryptography.x509.oid import NameOID
	from werkzeug.test import Client, EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt.replikasi import auth, log

	# the real config, not a konfig_uji override: a committing check must never touch a real log
	tunggal = (frappe.conf.get("bpt_mode") or "tunggal") == "tunggal"
	assert tunggal and not frappe.db.count("Log Replikasi"), (
		"Log Replikasi has rows or the site is not tunggal: look before running the check"
	)
	_check_halaman()

	# the statement limit is this request's only: the connection gets its old value back, even on an error
	from bpt.replikasi import cocok

	lama_batas = frappe.db.sql("select @@session.max_statement_time")[0][0]
	jaga_uji = frappe._dict(id=secrets.token_hex(8), user="cek")
	try:
		with _batas_waktu(jaga_uji, "cek"):
			assert float(frappe.db.sql("select @@session.max_statement_time")[0][0]) == BATAS_DETIK
			raise KeyError
	except KeyError:
		pass
	assert frappe.db.sql("select @@session.max_statement_time")[0][0] == lama_batas, (
		"max_statement_time left set"
	)
	# a statement that times out, and a spent budget: 417 "Waktu habis", the connection's value back
	hari_uji = frappe.db.sql("select max(`tanggal`) from `tabRetest Tabung`")[0][0]
	lama_jatah = cocok.JATAH_MAKS
	for sebab in ("kueri", "anggaran"):
		try:
			with _batas_waktu(jaga_uji, "cek") as tenggat:
				if sebab == "kueri":
					cocok.JATAH_MAKS = 0.000001
					cocok.ringkasan(hari_uji, hari_uji, tenggat)
				else:
					cocok.ringkasan(hari_uji, hari_uji, time.monotonic() - 1)
			raise AssertionError(f"{sebab}: no timeout")
		except frappe.ValidationError as e:
			assert "Waktu habis" in str(e) and jaga_uji.id in str(e), f"{sebab}: {e}"
			frappe.clear_messages()
		finally:
			cocok.JATAH_MAKS = lama_jatah
		assert frappe.db.sql("select @@session.max_statement_time")[0][0] == lama_batas, (
			f"{sebab}: max_statement_time left set"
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
	tarik_pfx = "/api/method/bpt.replikasi.sumber.tarik?"
	tarik_url = tarik_pfx + "versi=1&kursor=0"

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
	alokasi_asli = {}  # Alokasi Tabung rows the push changes, restored in finally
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
			# 5b. the session cookie plus a token header that is not the user's own key: Frappe keeps the cookie's
			# user and ignores a token without ":", so only 4b's own-key test stops it
			h = lengkap("x")
			code, _, body = call(tarik_url, client=c, headers=h)
			assert code == 403 and id_dari(body), f"cookie plus a foreign token header: {code} {body[:200]}"
			id_kunci = id_dari(body)
			# the cookie plus the user's OWN key with no secret, or with extra parts: Frappe's split(":") fails, it
			# swallows the error and keeps the cookie's user, so a key-only test would let both through
			kunci_sendiri = token.partition(":")[0]
			id_sesi_kunci = []
			for t in (kunci_sendiri, f"{kunci_sendiri}:x:y"):
				code, _, body = call(tarik_url, client=c, headers=lengkap(t))
				assert code == 403 and id_dari(body), f"cookie plus token {t[:6]}…: {code} {body[:200]}"
				id_sesi_kunci.append(id_dari(body))

			# 7. rate limit per fingerprint
			frappe.cache.delete(kunci_rl)
			with replikasi.konfig_uji(bpt_replikasi_batas_panggil=6):
				for i in range(6):
					code, _, body = call(tarik_url, headers=lengkap(token))
					assert code == 200, f"call {i + 1} of 6: {code} {body[:200]}"
				code, _, body = call(tarik_url, headers=lengkap(token))
				assert code == 429, f"call 7 of 6: {code} {body[:200]}"
			frappe.cache.delete(kunci_rl)
			# a counter left without a TTL (expired between two commands) gets one on the next call
			frappe.cache.set(kunci_rl, 0)
			code, _, body = call(tarik_url, headers=lengkap(token))
			assert code == 200 and 0 < frappe.cache.ttl(kunci_rl) <= JENDELA, (
				f"rate-limit key without a TTL: {code} ttl {frappe.cache.ttl(kunci_rl)}"
			)
			frappe.cache.delete(kunci_rl)
			with replikasi.konfig_uji(bpt_replikasi_batas_panggil="banyak"):
				code, _, body = call(tarik_url, headers=lengkap(token))
				assert code == 403 and id_dari(body), f"a non-integer rate limit: {code} {body[:200]}"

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

			# 10. buat_klien never takes over an account that has another role
			frappe.get_doc(
				doctype="User", email=AKUN_LAIN, first_name="Cek Lain", roles=[{"role": "BPT User"}]
			).insert(ignore_permissions=True)
			frappe.db.commit()
			try:
				buat_klien(AKUN_LAIN, keluar)
				raise AssertionError("buat_klien took over a user with another role")
			except frappe.ValidationError:
				frappe.clear_messages()
			peran = frappe.get_all(
				"Has Role", filters={"parent": AKUN_LAIN, "parenttype": "User"}, pluck="role"
			)
			assert peran == ["BPT User"], f"buat_klien changed a real account's roles: {peran}"
			assert open(keluar).read().strip() == baru, "buat_klien rewrote the key file for a refused user"

			# 11. tarik: pages of current records, numbered and committed by the request itself
			for dt in ("Workstation Type", "Plant Floor"):
				log.catat(dt, frappe.db.get_value(dt, {}, "name", order_by="name"))
			frappe.db.commit()
			k0 = 0
			code, data, body = call(f"{tarik_pfx}versi=1&kursor={k0}", headers=lengkap(baru))
			assert code == 200, f"tarik: {code} {body[:200]}"
			m = data["message"]
			assert {"Workstation Type", "Plant Floor"} <= set(m["rekaman"]), m["rekaman"].keys()
			assert m["waktu_server"] and m["id"] and m["versi"] == 1
			frappe.db.rollback()  # a fresh snapshot: the numbers must have been committed by the request
			akhir = log.urutan_terakhir()
			assert akhir and m["urutan_terakhir"] == akhir, f"{m['urutan_terakhir']} != {akhir}"
			code, data, body = call(f"{tarik_pfx}versi=1&kursor={akhir}", headers=lengkap(baru))
			m = data.get("message", {})
			assert code == 200 and m["rekaman"] == {} and m["urutan_terakhir"] == akhir, (
				f"{code} {body[:200]}"
			)
			code, _, body = call(f"{tarik_pfx}versi=1&kursor={akhir + 1000}", headers=lengkap(baru))
			assert code == 417 and "Kursor di depan sumber" in body and id_dari(body), f"{code} {body[:200]}"
			for q in (
				"versi=2&kursor=0",
				"versi=1&kursor=0&batas=5000",
				"versi=1&kursor=-1",
				"versi=x&kursor=0",
			):
				code, _, body = call(tarik_pfx + q, headers=lengkap(baru))
				assert code == 417 and "Parameter tidak valid" in body and id_dari(body), (
					f"{q}: {code} {body[:200]}"
				)
			frappe.local.cache = {}
			assert frappe.cache.get_value(log._KURSOR + AKUN_UJI) == akhir, (
				f"confirmed cursor: {frappe.cache.get_value(log._KURSOR + AKUN_UJI)} != {akhir}"
			)

			# 11b. a cursor below the purge line (a client added after a purge, or on-prem restored to an old
			# cursor) would silently miss the purged rows: 417, never a page
			log.catat(
				"Workstation Type", frappe.db.get_value("Workstation Type", {}, "name", order_by="name")
			)
			frappe.db.commit()
			code, _, body = call(f"{tarik_pfx}versi=1&kursor={akhir}", headers=lengkap(baru))
			assert code == 200, f"tarik numbering a third row: {code} {body[:200]}"
			frappe.db.rollback()
			akhir = log.urutan_terakhir()
			assert akhir >= 3, f"want 3 numbered rows, have {akhir}"
			frappe.db.sql("delete from `tabLog Replikasi` where `urutan` < %s", akhir)  # a purge
			frappe.db.commit()
			code, _, body = call(f"{tarik_pfx}versi=1&kursor=0", headers=lengkap(baru))
			assert code == 417 and "Kursor terlalu lama" in body and id_dari(body), (
				f"a cursor below the purge line: {code} {body[:200]}"
			)
			id_lama = id_dari(body)
			code, _, body = call(f"{tarik_pfx}versi=1&kursor={akhir - 1}", headers=lengkap(baru))
			assert code == 200, f"the cursor just below the oldest row: {code} {body[:200]}"

			# 11c. the reconciliation endpoints (§6.4): through the same guard, parameters checked, counts audited
			from bpt.replikasi import cocok

			pfx = "/api/method/bpt.replikasi.sumber."
			hari = frappe.db.sql("select max(`tanggal`) from `tabRetest Tabung`")[0][0].isoformat()
			code, data, body = call(
				f"{pfx}ringkasan?versi=1&dari={hari}&sampai={hari}", headers=lengkap(baru)
			)
			assert code == 200, f"ringkasan: {code} {body[:200]}"
			rk = data["message"]["ringkasan"]
			assert set(rk) == set(skema.REPLIKA) and rk["Retest Tabung"], rk.keys()
			id_cocok = [data["message"]["id"]]
			kunci_rt, (n_rt, _h) = next(iter(rk["Retest Tabung"].items()))
			q = f"versi=1&doctype=Retest%20Tabung&partisi={quote(kunci_rt)}"
			code, data, body = call(f"{pfx}daftar?{q}", headers=lengkap(baru))
			assert code == 200 and len(data["message"]["daftar"]) == n_rt, f"daftar: {code} {body[:200]}"
			id_cocok.append(data["message"]["id"])
			nama_rt = sorted(data["message"]["daftar"])[:2]
			code, data, body = call(
				f"{pfx}ambil?versi=1&doctype=Retest%20Tabung&nama="
				+ quote(frappe.as_json([*nama_rt, "RTB-TIDAK-ADA"])),
				headers=lengkap(baru),
			)
			rek = data.get("message", {}).get("rekaman") or []
			assert code == 200 and [d["name"] for d in rek] == nama_rt, f"ambil: {code} {body[:200]}"
			assert all(d["jejak_proses"] for d in rek), "ambil sent a retest without its Jejak Proses"
			assert (
				not set().union(*(set(d) for d in rek)) - set(skema.kolom("Retest Tabung")) - {"jejak_proses"}
			)
			id_cocok.append(data["message"]["id"])

			lama_maks = cocok.DAFTAR_MAKS
			cocok.DAFTAR_MAKS = 1  # the WSGI app runs in this process
			try:
				code, _, body = call(f"{pfx}daftar?{q}", headers=lengkap(baru))
			finally:
				cocok.DAFTAR_MAKS = lama_maks
			assert code == 417 and "Partisi terlalu besar" in body and id_dari(body), f"{code} {body[:200]}"

			# a statement past its limit, and a spent budget: 417 "Waktu habis" with an id and a tolak:waktu line
			id_waktu = {}
			lama_detik, lama_jatah = BATAS_DETIK, cocok.JATAH_MAKS
			for sebab in ("kueri", "anggaran"):
				if sebab == "kueri":
					cocok.JATAH_MAKS = 0.000001
				else:
					globals()["BATAS_DETIK"] = 0  # the WSGI app runs in this process
				try:
					code, _, body = call(
						f"{pfx}ringkasan?versi=1&dari={hari}&sampai={hari}", headers=lengkap(baru)
					)
				finally:
					globals()["BATAS_DETIK"], cocok.JATAH_MAKS = lama_detik, lama_jatah
				assert code == 417 and "Waktu habis" in body and id_dari(body), (
					f"{sebab}: {code} {body[:200]}"
				)
				id_waktu[sebab] = id_dari(body)

			besar = quote(frappe.as_json([f"RTB-{i}" for i in range(AMBIL_MAKS + 1)]))
			for q in (
				f"ringkasan?versi=2&dari={hari}&sampai={hari}",
				f"ringkasan?versi=1&dari={hari}",
				"ringkasan?versi=1&dari=2025-01-01&sampai=2026-02-05",  # 401 days
				f"ringkasan?versi=1&dari={hari}&sampai=2020-01-01",
				f"ringkasan?versi=1&dari=20261022&sampai={hari}",
				"daftar?versi=1&doctype=User&partisi=",
				"daftar?versi=1&doctype=Jejak%20Proses%20Tabung&partisi=",
				"daftar?versi=1&doctype=Tabung%20LPG&partisi=64",
				f"daftar?versi=1&doctype=Retest%20Tabung&partisi={quote(kunci_rt + chr(39) + ' or 1=1')}",
				"daftar?versi=1&doctype=Plant%20Floor",
				f"ambil?versi=1&doctype=Retest%20Tabung&nama={besar}",
				"ambil?versi=1&doctype=User&nama=%5B%22Administrator%22%5D",
				"ambil?versi=1&doctype=Retest%20Tabung&nama=bukan-json",
				"ambil?versi=1&doctype=Retest%20Tabung&nama=%7B%22a%22%3A1%7D",
				"ambil?versi=1&doctype=Retest%20Tabung&nama=%5B1%5D",
			):
				code, _, body = call(pfx + q, headers=lengkap(baru))
				assert code == 417 and "Parameter tidak valid" in body and id_dari(body), (
					f"{q[:80]}: {code} {body[:200]}"
				)
			code, _, body = call(
				f"{pfx}ringkasan?versi=1&dari=2025-01-01&sampai=2026-02-04", headers=lengkap(baru)
			)
			assert code == 200, f"a 400-day ringkasan: {code} {body[:200]}"

			# an ordinary Desk user's own API key, every X-BPT-* header right: the token gate refuses it
			u = frappe.get_doc(
				doctype="User", email=AKUN_TOKEN, first_name="Cek Token", user_type="System User"
			)
			u.api_key, u.api_secret = secrets.token_hex(8), secrets.token_hex(16)
			u.insert(ignore_permissions=True)
			frappe.db.commit()
			token_desk = f"{u.api_key}:{u.get_password('api_secret')}"
			for q in (
				f"ringkasan?versi=1&dari={hari}&sampai={hari}",
				"daftar?versi=1&doctype=Plant%20Floor&partisi=",
				"ambil?versi=1&doctype=Plant%20Floor&nama=%5B%5D",
			):
				code, _, body = call(pfx + q, headers=lengkap(token_desk))
				assert code == 403, f"a Desk user's token on {q[:20]}: {code} {body[:200]}"

			# 12. a Desk user (cookie session, every X-BPT-* header right) is refused before anything else, and a
			# loop of calls writes at most one audit line per minute (it must not flush the rotated audit log)
			frappe.get_doc(
				doctype="User", email=AKUN_DESK, first_name="Cek Desk", user_type="System User"
			).insert(ignore_permissions=True)
			pw_desk = secrets.token_urlsafe(24) + "aA1!"
			update_password(AKUN_DESK, pw_desk)
			frappe.db.commit()
			frappe.cache.delete(replikasi.kunci_tolak("bukan-klien", AKUN_DESK))
			d = Client(app)
			code, _, body = call("/api/method/login", client=d, method="POST", usr=AKUN_DESK, pwd=pw_desk)
			assert code == 200, f"login of the throwaway Desk user: {code} {body[:200]}"
			id_desk = []
			for _i in range(3):
				code, _, body = call(tarik_url, client=d, headers=lengkap("x", Authorization=None))
				assert code == 403 and id_dari(body), f"Desk user on tarik: {code} {body[:200]}"
				id_desk.append(id_dari(body))
				badan[f"desk {_i}"] = body
			bersih = {n: re.sub(r"[0-9a-f]{16}|[0-9a-f]{8}", "", b) for n, b in badan.items()}
			assert len(set(bersih.values())) == 1, f"the Desk user's refusal differs: {bersih}"
			for path in (
				"/api/method/frappe.client.get_list?doctype=Log%20Replikasi",
				"/api/method/frappe.desk.reportview.get?doctype=Log%20Replikasi&fields=%5B%22name%22%5D",
			):
				code, data, body = call(path, client=d)
				m = data.get("message") or {}
				rows = m.get("values") if isinstance(m, dict) else m
				assert code == 403 or (code == 200 and not rows), (
					f"Desk user read Log Replikasi via {path}: {code} {body[:200]}"
				)

			# 13. alokasi (§6.6, T25, Review Focus 2): the copy's push, the one write path to the cloud
			from bpt import alokasi as al

			frappe.cache.delete(kunci_rl)
			url_al = f"{pfx}alokasi"
			dua = frappe.get_all(
				al.DT, filters={"plant_floor": ("is", "set")}, pluck="name", order_by="name", limit=2
			)
			assert len(dua) == 2, "want two Alokasi rows of seeded BPTs: run bpt.setup.seed_demo first"
			for n in dua:
				alokasi_asli[n] = frappe.db.get_value(al.DT, n, [*al.DIJAGA, "modified"], as_dict=True)

			def baca_al():
				frappe.db.rollback()  # a fresh snapshot: the request committed on its own connection
				return {n: frappe.db.get_value(al.DT, n, [*al.DIJAGA, "modified"], as_dict=True) for n in dua}

			def dorong(isi, token=baru, metode="POST", **ganti):
				form = {"versi": "1", "baris": isi if isinstance(isi, str) else frappe.as_json(isi)}
				form.update(ganti)
				form = {k: v for k, v in form.items() if v is not None}
				if metode == "GET":
					return call(f"{url_al}?{urlencode(form)}", headers=lengkap(token))
				return call(url_al, method=metode, headers=lengkap(token), **form)

			sekarang = frappe.utils.now_datetime()
			t1 = str(sekarang - timedelta(minutes=1))
			baris_ok = [
				{"bpt": dua[0], "alokasi_harian": 1234, "annealing": 1, "diubah": t1},
				{"bpt": dua[1], "alokasi_harian": 0, "annealing": 0, "diubah": t1},
			]
			code, data, body = dorong(baris_ok)
			m = data.get("message") or {}
			assert code == 200 and m.get("diterima") == 2 and m.get("lewat") == 0, (
				f"alokasi: {code} {body[:300]}"
			)
			assert m["tidak_ada"] == [] and m["versi"] == VERSI and m["id"], m
			id_al = m["id"]
			sesudah = baca_al()
			for n, b in zip(dua, baris_ok, strict=True):
				assert (sesudah[n].alokasi_harian, sesudah[n].annealing) == (
					b["alokasi_harian"],
					b["annealing"],
				)
				assert sesudah[n].modified == alokasi_asli[n].modified, "the push moved modified"
				assert sesudah[n].diubah_salinan == frappe.utils.get_datetime(t1), sesudah[n].diubah_salinan
			# a replay: skipped
			code, data, body = dorong(baris_ok)
			m = data.get("message") or {}
			assert code == 200 and (m.get("diterima"), m.get("lewat")) == (0, 2), (
				f"replay: {code} {body[:300]}"
			)
			# a push that arrives late (or a copy restored from an old backup): skipped, the figures never go back
			lama_baris = [
				{
					**baris_ok[0],
					"alokasi_harian": 9,
					"annealing": 0,
					"diubah": str(sekarang - timedelta(hours=1)),
				}
			]
			code, data, body = dorong(lama_baris)
			m = data.get("message") or {}
			assert code == 200 and (m.get("diterima"), m.get("lewat")) == (0, 1), (
				f"late push: {code} {body[:300]}"
			)
			assert baca_al() == sesudah, "a late push changed the figures"
			# names the cloud does not have (HTML included: only looked up): reported, nothing written
			asing = ["BPT Tidak Ada Cek", "<img src=x onerror=alert(1)>"]
			code, data, body = dorong([{**baris_ok[1], "bpt": x, "diubah": str(sekarang)} for x in asing])
			m = data.get("message") or {}
			assert code == 200 and m.get("tidak_ada") == asing and m.get("diterima") == 0, (
				f"{code} {body[:300]}"
			)
			assert baca_al() == sesudah

			# one bad row refuses the whole call, before anything is written
			t2 = str(sekarang)
			baik = {"bpt": dua[1], "alokasi_harian": 77, "annealing": 1, "diubah": t2}
			buruk = {
				"negatif": {"alokasi_harian": -1},
				"di atas batas": {"alokasi_harian": al.ALOKASI_MAKS + 1},
				"annealing 2": {"annealing": 2},
				"annealing bool": {"annealing": True},
				"alokasi bool": {"alokasi_harian": True},
				"alokasi string": {"alokasi_harian": "5"},
				"alokasi float": {"alokasi_harian": 5.0},
				"alokasi null": {"alokasi_harian": None},
				"diubah satu jam di depan": {"diubah": str(sekarang + timedelta(hours=1))},
				"diubah bentuk lain": {"diubah": sekarang.isoformat()},
				"diubah bukan tanggal": {"diubah": "2026-13-45 99:99:99"},
				"diubah angka": {"diubah": 1730000000},
				"bpt kosong": {"bpt": ""},
				"bpt angka": {"bpt": 5},
				"bpt panjang": {"bpt": "x" * 141},
				"bpt kontrol": {"bpt": dua[0] + "\n"},
			}
			kasus_al = {n: [{**baris_ok[0], "diubah": t2, **g}, baik] for n, g in buruk.items()}
			kasus_al["kunci kurang"] = [{k: v for k, v in baik.items() if k != "diubah"}]
			kasus_al["kunci lebih"] = [{**baik, "mor": "MOR 1"}]
			kasus_al["bpt ganda"] = [baik, {**baik, "bpt": dua[1].upper()}]
			kasus_al["1001 baris"] = [{**baik, "bpt": f"Cek {i}"} for i in range(ALOKASI_BARIS + 1)]
			kasus_al["bukan list"] = baik
			kasus_al["baris bukan dict"] = [[dua[1], 77, 1, t2]]
			kasus_al["bukan JSON"] = "bukan-json"
			kasus_al["terlalu besar"] = "[" + " " * ALOKASI_BYTE + "]"
			kasus_al["bersarang"] = "[" * 100_000 + "]" * 100_000
			for nama, isi in kasus_al.items():
				code, _, body = dorong(isi)
				assert code == 417 and "Parameter tidak valid" in body and id_dari(body), (
					f"alokasi {nama}: {code} {body[:200]}"
				)
			for nama, ganti in (("versi 2", {"versi": "2"}), ("tanpa baris", {"baris": None})):
				code, _, body = dorong([baik], **ganti)
				assert code == 417 and "Parameter tidak valid" in body, f"alokasi {nama}: {code} {body[:200]}"
			assert baca_al() == sesudah, "a refused push wrote"
			frappe.cache.delete(kunci_rl)

			# who may call it: GET, a Desk user's token, a Desk user's session are refused, nothing written
			code, _, body = dorong([baik], metode="GET")
			assert code in (403, 405), f"alokasi by GET: {code} {body[:200]}"
			code, _, body = dorong([baik], token=token_desk)
			assert code == 403, f"a Desk user's token on alokasi: {code} {body[:200]}"
			code, _, body = call(
				url_al,
				client=d,
				method="POST",
				headers=lengkap("x", Authorization=None),
				versi="1",
				baris=frappe.as_json([baik]),
			)
			assert code == 403, f"a Desk session on alokasi: {code} {body[:200]}"
			assert baca_al() == sesudah, "a refused caller wrote"
			# and the good row still goes through afterwards
			code, data, body = dorong([baik])
			assert code == 200 and data["message"]["diterima"] == 1, f"{code} {body[:200]}"
			assert baca_al()[dua[1]].alokasi_harian == 77

		# 9. the audit log: a success and a refusal, each with "hasil"; never the gate or a PEM
		# rotated files too (bpt.replikasi.log.1, ...): the id may sit in any of them
		isi = "".join(open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")))
		for i in (id_ok, id_tolak):
			baris = [b for b in isi.splitlines() if i in b]
			assert baris and all('"hasil"' in b for b in baris), f"audit line for {i}: {baris}"
		assert any(id_sesi in b and AKUN_UJI in b and "bukan-token" in b for b in isi.splitlines()), (
			"the cookie-session refusal was not the replication user's gate"
		)
		assert any(id_kunci in b and '"tolak:4b:' in b for b in isi.splitlines()), (
			"cookie plus a foreign token was not refused by 4b"
		)
		baris_desk = [b for b in isi.splitlines() if any(i in b for i in id_desk)]
		assert len(baris_desk) == 1 and AKUN_DESK in baris_desk[0] and '"tolak:' in baris_desk[0], (
			f"3 refused calls of a Desk user wrote {len(baris_desk)} audit lines, want 1: {baris_desk}"
		)
		assert any(id_lama in b and '"kursor_terlalu_lama"' in b for b in isi.splitlines()), (
			"the cursor below the purge line has no audit line"
		)
		for i in id_sesi_kunci:
			assert any(i in b and '"tolak:4b:' in b for b in isi.splitlines()), (
				f"cookie plus the own key ({i}) was not refused by 4b"
			)
		for sebab, i in id_waktu.items():
			assert any(
				i in b
				and '"hasil":"tolak:waktu"' in b
				and f'"sebab":"{sebab}"' in b
				and '"metode":"ringkasan"' in b
				for b in isi.splitlines()
			), f"no tolak:waktu audit line ({sebab}) for {i}"
		for i in id_cocok:
			assert any(i in b and '"hasil":"ok"' in b and '"metode"' in b for b in isi.splitlines()), (
				f"no ok audit line for reconciliation call {i}"
			)
		assert any(
			id_al in b and '"hasil":"ok"' in b and '"metode":"alokasi"' in b and '"diterima":2' in b
			for b in isi.splitlines()
		), "no ok audit line with counts for the alokasi push"
		assert gerbang not in isi and "BEGIN CERTIFICATE" not in isi, "the audit log holds a secret or a PEM"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		from bpt.alokasi import DT as DT_ALOKASI

		for (
			n,
			v,
		) in alokasi_asli.items():  # the rows the alokasi push changed, as they were (modified included)
			frappe.db.set_value(DT_ALOKASI, n, dict(v), update_modified=False)
		frappe.cache.delete(replikasi.kunci_tolak("bukan-klien", AKUN_DESK))
		for u in (AKUN_UJI, AKUN_LAIN, AKUN_DESK, AKUN_TOKEN):
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)
		frappe.db.sql("delete from `tabLog Replikasi`")  # empty before the check (asserted at the top)
		frappe.cache.delete_value(log._KURSOR + AKUN_UJI)
		if not peran_ada and frappe.db.exists("Role", replikasi.PERAN):
			frappe.delete_doc("Role", replikasi.PERAN, force=True, ignore_permissions=True)
		if os.path.exists(keluar):
			os.unlink(keluar)
		frappe.cache.delete(kunci_rl)
		frappe.db.commit()
	return "ok"
