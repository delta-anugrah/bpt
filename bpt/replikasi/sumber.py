"""The cloud's read-only replication endpoint (mode `sumber`; design §6.2). Pertamina's on-prem copy pulls the change
log through `tarik`; this module decides who may call it and builds the pages it serves (`halaman`).

Five layers must all pass, outside in. Each exists because of how Frappe and nginx behave:
1. Cloud firewall: the replication port (8443 on the droplet) is open to Pertamina's egress IPs only.
2. nginx, a server block of its own: TLS 1.3, a client certificate from our private CA (`ssl_verify_client on` + CRL),
   `allow` Pertamina's IPs, exact `location =` for the replication methods only, each with its one HTTP method
   (`limit_except`) and a 404 for a `cmd` or `sid` query field, `limit_req`, small bodies, a 120 s read timeout.
   Every other PATH is 404 there. nginx cannot see a body, and Frappe runs a `cmd` field and resumes a `sid` field
   from the body too, before it looks at the path: so an allowed path is not proof of what the app runs (layer 0).
3. nginx to the app: nginx OVERWRITES `X-BPT-Gerbang` (a shared secret), `X-BPT-Sertifikat`
   (`$ssl_client_escaped_cert`) and `X-BPT-IP` (`$remote_addr`) and clears `X-Forwarded-For`; the main vhost
   strips `X-BPT-*`. The app trusts these headers only because the gate secret proves nginx set them.
0. `saring_gerbang` (before_request, right after `tembolok.pasang`): a request that came through the gate (it carries
   `X-BPT-Gerbang`), uses one of the gate's paths, or runs a replication method by any spelling must be mode sumber,
   carry the gate secret (constant time), use exactly a gate path, run exactly the method that path names
   (`blokir.panggilan()`, so no `cmd` field in the query or the body), and carry no session (no `sid` field, no
   session cookie, Guest until the token is read). Runs before the user is known, so before layer 4: without it a
   Guest `cmd` (any allow_guest method, e.g. a password reset) or a Desk `sid` would ride an allowed gate path.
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
import stat
import time
from contextlib import contextmanager, suppress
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
	"bpt.replikasi.sumber.spk",
)
# the one path per method the nginx gate proxies to (deploy/nginx/bpt-replikasi.conf.in's fixed proxy_pass); layer 0
JALUR_GERBANG = {f"/api/method/{m}": m for m in METODE}
VERSI = 1  # wire format version
BATAS_PANGGIL = 120  # calls per JENDELA s per certificate; config bpt_replikasi_batas_panggil overrides
JENDELA = 60
BATAS_HALAMAN = 1000  # most log rows per tarik page
TANDA_MAKS = 64  # characters of a cursor fingerprint (log.tanda: "<name>:<creation to the microsecond>")
BATAS_DETIK = 30  # one request's time budget, and max_statement_time of every endpoint's queries
RENTANG_MAKS = 400  # most days one ringkasan covers
AMBIL_MAKS = 500  # most names one ambil returns
ALOKASI_BARIS = 1000  # most Alokasi rows one push carries (§6.6)
ALOKASI_BYTE = 400_000  # most bytes of its JSON, checked before parsing (a row is at most ~250)
ALOKASI_DEPAN = 300  # seconds a row's `diubah` may be ahead of the cloud's clock
ALOKASI_TIDAK_ADA = 50  # BPTs not found here sent back at most
_KUNCI_ALOKASI = frozenset(("plant_floor", "alokasi_harian", "annealing", "diubah"))
_POLA_DIUBAH = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(\.\d{1,6})?")
SPK_BARIS = 200  # most SPK rows one push carries
SPK_BYTE = 400_000  # most bytes of their JSON, checked before parsing (under werkzeug's 500 kB form-field cap)
SPK_HASIL = ("baru", "diubah", "lewat", "perlu_berkas", "tidak_ada", "tolak")  # the answer per row
_POLA_SPK = re.compile(r"SPK-\d{4}-\d{5,}")
_POLA_SIDIK = re.compile(r"[0-9a-f]{64}")
_POLA_TANGGAL = re.compile(r"\d{4}-\d{2}-\d{2}")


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
		replikasi.tolak_terbatas("mode", **info)

	gerbang = replikasi.konfig("bpt_replikasi_gerbang")
	kiriman = frappe.get_request_header("X-BPT-Gerbang") or ""
	if not isinstance(gerbang, str) or len(gerbang) < 32:
		replikasi.tolak_terbatas("gerbang-config", **info)
	if not hmac.compare_digest(gerbang.encode(), kiriman.encode("utf-8", "replace")):
		replikasi.tolak_terbatas("gerbang", **info)

	klien = replikasi.konfig("bpt_replikasi_klien")
	data = klien.get(user) if isinstance(klien, dict) else None
	if not isinstance(data, dict):
		replikasi.tolak_terbatas("klien", **info)
	daftar_sidik, daftar_ip = _daftar(data.get("sidik")), _daftar(data.get("ip"))
	if not daftar_sidik or not daftar_ip:
		replikasi.tolak_terbatas("klien-config", **info)

	s = sidik(frappe.get_request_header("X-BPT-Sertifikat"))
	info["sidik"] = s
	if not s or s not in {x.lower() for x in daftar_sidik}:
		replikasi.tolak_terbatas("sertifikat", **info)

	try:
		alamat = ipaddress.ip_address(ip)
		jaringan = [ipaddress.ip_network(x, strict=False) for x in daftar_ip]
	except ValueError:
		replikasi.tolak_terbatas("ip-rusak", **info)
	if not any(alamat in j for j in jaringan):
		replikasi.tolak_terbatas("ip", **info)

	# our own limit per certificate (frappe/rate_limiter.py's pattern): the IP-keyed one can be forged
	try:
		batas = int(replikasi.konfig("bpt_replikasi_batas_panggil", BATAS_PANGGIL))
	except TypeError, ValueError:
		replikasi.tolak_terbatas("batas-config", **info)
	kunci = _kunci_batas(s)
	# count first, then give the window: INCRBY creates a missing key without a TTL (a first call, or a key that
	# expired between two commands), and such a key would 429 this certificate forever. So whoever sees 1, or a key
	# with no TTL (-1), sets it; no read-then-write window is left in which a key can stay without a TTL.
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA)
	if n > batas:
		replikasi.tolak_terbatas("batas", frappe.RateLimitExceededError, **info)

	id = secrets.token_hex(8)
	# "lolos", not "ok": the endpoint writes the one "ok" line per call, with its counts
	replikasi.audit(hasil="lolos", id=id, path=replikasi.jalur(), **info)
	return frappe._dict(user=user, sidik=s, ip=ip, id=id)


def _dinilai_gerbang(req, kiriman: str) -> bool:
	"""Whether layer 0 judges this request: it came through the gate (`X-BPT-Gerbang` set: the main vhost empties
	it), its path is a gate path, or it runs a replication method by another spelling (`cmd`, /api/v2, a trailing
	slash). The last test resolves the call like `blokir.tolak` does on every request; if
	that resolution itself fails, `blokir.tolak` fails on it next, and layers 4b and 5 still guard the method."""
	if kiriman or req.path in JALUR_GERBANG:
		return True
	if not (req.path.startswith("/api/") or frappe.form_dict.get("cmd")):
		return False  # a page or an asset: no method runs
	from bpt import blokir

	try:
		kind, nama, _args = blokir.panggilan()
	except Exception:
		return False
	return kind == "method" and nama in METODE


def saring_gerbang() -> None:
	"""Layer 0 (before_request, second after `tembolok.pasang`; the module docstring has why). Frappe has resumed the
	session by now (HTTPRequest, a `sid` field popped from the form) but not read a token (validate_auth comes
	after), so a replication call is Guest here. Every refusal is `replikasi.tolak_terbatas` ("Ditolak. ID …", the
	reason `0:<alasan>` in the audit log only, throttled per user and reason); never a query, a body or the secret in
	the log. A broken gate config refuses (fails closed)."""
	req = getattr(frappe.local, "request", None)
	if not req:
		return
	kiriman = frappe.get_request_header("X-BPT-Gerbang") or ""
	if not _dinilai_gerbang(req, kiriman):
		return
	from bpt import blokir

	sesi = getattr(frappe.local, "session", None) or frappe._dict()
	user = sesi.get("user") or "Guest"
	info = {"user": user, "path": replikasi.jalur()}
	if replikasi.mode() != "sumber":
		replikasi.tolak_terbatas("0:mode", **info)
	gerbang = replikasi.konfig("bpt_replikasi_gerbang")
	if not isinstance(gerbang, str) or len(gerbang) < 32:
		replikasi.tolak_terbatas("0:gerbang-config", **info)
	if not hmac.compare_digest(gerbang.encode(), kiriman.encode("utf-8", "replace")):
		replikasi.tolak_terbatas("0:gerbang", **info)
	info["ip"] = (frappe.get_request_header("X-BPT-IP") or "")[:64]  # set by nginx: the secret matched
	nama = JALUR_GERBANG.get(req.path)
	if not nama:
		replikasi.tolak_terbatas("0:jalur", **info)
	# Frappe dispatches on `cmd` before the path: refused in any form (query, form body, JSON body: form_dict holds all)
	if "cmd" in frappe.form_dict or "cmd" in req.args or "cmd" in req.form:
		replikasi.tolak_terbatas("0:cmd", **info)
	# a `sid` field is popped from form_dict before this hook: judged on the raw query and form, and by the session
	kue = req.cookies.get("sid") or "Guest"
	if "sid" in req.args or "sid" in req.form or kue != "Guest":
		replikasi.tolak_terbatas("0:sid", **info)
	if user != "Guest" or (sesi.get("sid") or "Guest") != "Guest":
		replikasi.tolak_terbatas("0:sesi", **info)
	try:
		kind, dipanggil, _args = blokir.panggilan()
	except Exception:
		kind = dipanggil = None  # an unresolvable call is refused like a wrong one, never a raw 500
	if kind != "method" or dipanggil != nama:
		replikasi.tolak_terbatas("0:metode", **info)


_GANTI = ("ganti_nama", "gabung")


def _lipat(nama: str) -> str:
	"""A name as MariaDB's case-insensitive, space-padding collation compares it."""
	return nama.casefold().rstrip(" ")


LENGKAPI_PUTARAN = 5  # link depth a page is closed over; today's deepest chain is Retest -> Tabung -> Plant Floor


def _lengkapi(rekaman: dict) -> dict:
	"""The page's rows plus the current rows of the replicated records they link to that the page does not carry,
	in `REPLIKA` order (Abel 2026-11-30, two-site e2e). A page sends current rows, so an early log row can point at a
	record whose first log row comes later: a retest `log.isi_awal` logged while its cylinder was being made (both
	committed between isi_awal's Tabung LPG and Retest Tabung reads), or a Workstation moved to a newer BPT. The copy
	checks every link after the page (`salinan._cek_link`) and stopped there for good. The rows added are current
	state, come again with their own log rows, and a link to a record that no longer exists stays missing (the copy
	still refuses it). Each name is read once and a returned row joins only when its stored name is new: MariaDB also
	folds accents, which `_lipat` does not, so a link spelled "Café" for "Cafe" would otherwise add the row every round
	and `periksa` refuses the page (`nama-ganda`, leak hunt 2026-11-30)."""
	diminta: dict[str, set[str]] = {}
	for _ in range(LENGKAPI_PUTARAN):
		perlu: dict[str, set[str]] = {}
		for dt, daftar in rekaman.items():
			for fn, target in skema.tautan(dt):
				perlu.setdefault(target, set()).update(r[fn] for r in daftar if r.get(fn))
			for fieldname, dt_anak in skema.REPLIKA[dt].get("anak", {}).items():
				for fn, target in skema.tautan(dt_anak):
					perlu.setdefault(target, set()).update(
						a[fn] for r in daftar for a in r.get(fieldname) or [] if a.get(fn)
					)
		baru = False
		for target, nama in perlu.items():
			sudah = {r["name"] for r in rekaman.get(target, [])}
			minta = diminta.setdefault(target, set())
			punya = {_lipat(n) for n in sudah} | minta
			if kurang := sorted(n for n in nama if _lipat(n) not in punya):
				minta.update(map(_lipat, kurang))
				if ada := [r for r in skema.baca(target, kurang) if r["name"] not in sudah]:
					rekaman.setdefault(target, []).extend(ada)
					baru = True
		if not baru:
			break
	return {dt: rekaman[dt] for dt in skema.REPLIKA if dt in rekaman}


def _halaman(kursor: int, batas: int) -> tuple[dict, int]:
	"""`halaman` plus the number of log rows the page covered (for the audit line). `_lengkapi`'s rows come on top of
	the `batas` log rows, and the copy refuses a page of more than `BATAS_HALAMAN` records (`periksa`,
	`terlalu-banyak`; `muat_awal` asks 1000), so a page over it is built again from fewer log rows (in proportion to the overshoot, at least half), down to one."""
	while True:
		hasil, n = _halaman_satu(kursor, batas)
		total = sum(map(len, hasil["rekaman"].values()))
		if batas <= 1 or total <= BATAS_HALAMAN:
			return hasil, n
		# shrink in proportion to the overshoot (at least halve): one or two rebuilds, not ten
		batas = max(1, min(batas // 2, batas * BATAS_HALAMAN // total))


def _halaman_satu(kursor: int, batas: int) -> tuple[dict, int]:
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
	rekaman = _lengkapi(rekaman)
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
def tarik(versi: int | str, kursor: int | str, batas: int | str = 500, tanda: str | None = None) -> dict:
	"""One page of the change log after `kursor` for the on-prem copy (§6.2). `tanda` is the fingerprint of the log
	row at `kursor` (`log.tanda`) that the previous page sent; the answer carries the one of its `urutan_terakhir`.
	The parameters are typed loosely so Frappe's own type check (whose error names the argument) never answers
	before `_jaga`."""
	mulai = time.monotonic()
	jaga = _jaga()
	info = {"id": jaga.id, "user": jaga.user}
	try:
		versi, kursor, batas = int(versi), int(kursor), int(batas)
		if versi != VERSI or kursor < 0 or not 1 <= batas <= BATAS_HALAMAN:
			raise ValueError
		tanda = "" if tanda is None else tanda
		if not isinstance(tanda, str) or len(tanda) > TANDA_MAKS:
			raise ValueError
	except TypeError, ValueError:
		_tolak_parameter(jaga)

	with _batas_waktu(jaga, "tarik"):
		return _tarik(jaga, info, kursor, batas, mulai, tanda)


def _tarik(jaga: frappe._dict, info: dict, kursor: int, batas: int, mulai: float, tanda: str = "") -> dict:
	from bpt.replikasi import log

	if not log.urutkan():
		frappe.db.commit()  # the sequencer was busy: still read from a fresh snapshot (a GET writes nothing)
	# every read from here on shares one snapshot (REPEATABLE READ, taken at the first read)
	if kursor > log.urutan_terakhir():
		# the cloud was restored from an older backup: on-prem must alarm and resync in full (§6.5). Checked
		# before konfirmasi, so a cursor from the future never lets bersihkan purge rows
		replikasi.audit(hasil="kursor_di_depan", kursor=kursor, **info)
		frappe.throw(f"Kursor di depan sumber. ID {jaga.id}", frappe.ValidationError)
	terendah = log.urutan_terendah()
	if kursor < terendah - 1 or (kursor and kursor < terendah):
		# the rows after this cursor are purged already (a client added after a purge, or on-prem restored to an old
		# cursor): a page from here would silently miss them, and the row at the cursor can no longer be checked.
		# Set the copy to a newer cursor (runbook: log.tanda_kursor, isi_awal, salinan.setel_kursor)
		replikasi.audit(hasil="kursor_terlalu_lama", kursor=kursor, **info)
		frappe.throw(f"Kursor terlalu lama. ID {jaga.id}", frappe.ValidationError)
	sekarang = log.tanda(kursor)
	if kursor and (
		not sekarang or not hmac.compare_digest(sekarang.encode(), tanda.encode("utf-8", "replace"))
	):
		# the row at the copy's cursor is not the one the copy pulled: a cloud restored from a backup that has
		# numbered past the copy's cursor again (the check above misses it), or a copy whose cursor was set by hand
		# without its fingerprint. Same answer as a cursor ahead: stop and resync (§6.2)
		replikasi.audit(hasil="kursor_tanda", kursor=kursor, **info)
		frappe.throw(f"Kursor di depan sumber. ID {jaga.id}", frappe.ValidationError)
	log.konfirmasi(jaga.user, kursor)
	hasil, baris = _halaman(kursor, batas)
	hasil["tanda"] = sekarang if hasil["urutan_terakhir"] == kursor else log.tanda(hasil["urutan_terakhir"])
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
	"""Content hashes per partition (`cocok.ringkasan`) for reconciliation (§6.4): the date-partitioned DocTypes
	(`cocok.HARIAN`) for `dari`..`sampai` (YYYY-MM-DD, at most RENTANG_MAKS days) plus their NULL-date rows, the
	other DocTypes whole. Parameters typed loosely and optional, like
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


def nama_sah(nama) -> bool:
	"""A BPT (Plant Floor) name as the push carries it: a 1-140 character string without control characters that
	encodes as UTF-8 (a lone surrogate from JSON's `\\ud800` would fail in the query, a 500 that logs the form).
	Shared with the copy's pre-filter (`salinan.dorong_alokasi`), so the copy never sends what this side refuses."""
	if not isinstance(nama, str) or not 0 < len(nama) <= 140:
		return False
	if any(ord(c) < 32 or c == "\x7f" for c in nama):
		return False
	try:
		nama.encode("utf-8")
	except UnicodeEncodeError:
		return False
	return True


def diubah_sah(diubah, batas_depan: datetime) -> datetime | None:
	"""`diubah` as a datetime when it is `YYYY-MM-DD HH:MM:SS[.ffffff]` and not after `batas_depan`, else None."""
	if not isinstance(diubah, str) or not _POLA_DIUBAH.fullmatch(diubah):
		return None
	try:
		waktu = datetime.fromisoformat(diubah)
	except ValueError:
		return None
	return waktu if waktu <= batas_depan else None


def batas_depan() -> datetime:
	"""The newest `diubah` a push may carry: ALOKASI_DEPAN seconds past this server's clock."""
	return frappe.utils.now_datetime() + timedelta(seconds=ALOKASI_DEPAN)


def _baris_alokasi(baris) -> list[tuple[str, int, int, datetime]]:
	"""The pushed rows, whole or not at all (§6.6): a JSON list (at most ALOKASI_BYTE bytes as sent, before parsing)
	of at most ALOKASI_BARIS dicts with exactly `plant_floor` (the BPT's Plant Floor, `nama_sah`), `alokasi_harian`
	(an int 0..ALOKASI_MAKS, never a bool, float or string), `annealing` (0 or 1, the same) and `diubah`
	(`diubah_sah`: at most ALOKASI_DEPAN seconds ahead of this server's clock), each BPT once (as MariaDB compares
	names). Anything else: ValueError."""
	from bpt.alokasi import ALOKASI_MAKS

	if not isinstance(baris, str) or len(baris.encode("utf-8", "surrogatepass")) > ALOKASI_BYTE:
		raise ValueError
	daftar_baris = json.loads(baris)
	if not isinstance(daftar_baris, list) or len(daftar_baris) > ALOKASI_BARIS:
		raise ValueError
	depan = batas_depan()
	hasil, dilihat = [], set()
	for b in daftar_baris:
		if not isinstance(b, dict) or set(b) != _KUNCI_ALOKASI:
			raise ValueError
		pf, n, an = b["plant_floor"], b["alokasi_harian"], b["annealing"]
		if not nama_sah(pf):
			raise ValueError
		if type(n) is not int or not 0 <= n <= ALOKASI_MAKS or type(an) is not int or an not in (0, 1):
			raise ValueError
		waktu = diubah_sah(b["diubah"], depan)
		if waktu is None:
			raise ValueError
		lipat = _lipat(pf)
		if lipat in dilihat:
			raise ValueError
		dilihat.add(lipat)
		hasil.append((pf, n, an, waktu))
	return hasil


def _terapkan_alokasi(daftar_baris: list) -> tuple[int, int, list[str]]:
	"""Apply validated rows; returns (diterima, lewat, tidak_ada). A row is matched by its Plant Floor, the cloud
	row's `plant_floor` link (Plant Floor is replicated and a rename moves the link on both sides; the Alokasi row
	keeps the name it was created with, which may differ per side). Rows of registered BPTs without a Plant Floor
	are never matched (the copy does not send them)."""
	from bpt.alokasi import DT

	ada: dict[str, list] = {}
	pf = [b[0] for b in daftar_baris]
	for i in range(0, len(pf), 500):
		potong = pf[i : i + 500]
		for nama, plant_floor, d in frappe.db.sql(
			f"select `name`, `plant_floor`, `diubah_salinan` from `tab{DT}` "
			f"where `plant_floor` in ({', '.join(['%s'] * len(potong))}) order by `name` for update",
			potong,
		):
			ada.setdefault(_lipat(plant_floor), []).append((nama, d))
	diterima, lewat, tidak_ada = 0, 0, []
	lama_flag = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True
	try:
		for plant_floor, n, an, waktu in daftar_baris:
			baris = ada.get(_lipat(plant_floor))
			if not baris:
				tidak_ada.append(plant_floor)
				continue
			tulis = [nama for nama, d in baris if not d or waktu > frappe.utils.get_datetime(d)]
			for (
				nama
			) in tulis:  # normally one row per BPT; sinkron links at most one, a hand edit could add one
				frappe.db.set_value(
					DT,
					nama,
					{"alokasi_harian": n, "annealing": an, "diubah_salinan": waktu},
					update_modified=False,
				)
			if tulis:
				diterima += 1
			else:
				lewat += 1
	finally:
		frappe.flags.bpt_replikasi = lama_flag
	return diterima, lewat, tidak_ada


@frappe.whitelist(methods=["POST"])
def alokasi(versi: int | str | None = None, baris: Any = None) -> dict:
	"""The copy pushes its Alokasi Tabung figures (§6.6, T25): the one write path from the copy to the cloud. `baris`
	is validated whole first (`_baris_alokasi`; one bad row refuses the call, 417). Rows are matched by Plant Floor
	(`_terapkan_alokasi`) and read `for update`, so two pushes at once apply in order; a row is written only when
	its `diubah` (the copy's `modified`) is newer than the stored `diubah_salinan`, so a replay or a push that
	arrives late never overwrites newer figures (Review Focus 2). Plant Floors the cloud has no Alokasi row for are
	skipped and returned (at most ALOKASI_TIDAK_ADA). Written with `db.set_value(update_modified=False)` and
	`frappe.flags.bpt_replikasi` (past `alokasi.cek_tulis`); Alokasi Tabung is not in `REPLIKA`, so there is no
	change log row to write. Any unexpected error is rolled back and answered with the generic 417 "Gagal
	memproses" and an audit line with the class name only: a 500 would write the whole form to Frappe's log.
	`baris` is untyped so Frappe's own argument check (whose error names the argument) never answers before
	`_jaga`."""
	mulai = time.monotonic()
	jaga = _jaga()
	_versi(jaga, versi)
	try:
		daftar_baris = _baris_alokasi(baris)
	except Exception:  # TypeError, ValueError, RecursionError, or anything the parser throws: never a 500
		daftar_baris = None
	if daftar_baris is None:
		_tolak_parameter(jaga, metode="alokasi")

	galat = None
	try:
		with _batas_waktu(jaga, "alokasi"):
			diterima, lewat, tidak_ada = _terapkan_alokasi(daftar_baris)
	except frappe.ValidationError:
		raise  # _batas_waktu's 417 "Waktu habis", already audited
	except Exception as e:
		galat = type(e).__name__
	if galat:
		frappe.db.rollback()
		replikasi.audit(hasil="galat", id=jaga.id, user=jaga.user, metode="alokasi", sebab=galat)
		frappe.throw(f"Gagal memproses. ID {jaga.id}", frappe.ValidationError)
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


def _tanggal_spk(x) -> date | None:
	if not isinstance(x, str) or not _POLA_TANGGAL.fullmatch(x):
		return None
	try:
		return date.fromisoformat(x)
	except ValueError:
		return None


def baris_spk_sah(b, depan: datetime) -> dict | None:
	"""One pushed SPK row, normalised (`diubah` as a datetime, dates as `date`), or None. Exactly the keys `name`,
	`plant_floor`, `sidik`, `diubah` plus `spk.KIRIM`; `name` like `SPK-2026-00001`, `plant_floor` `nama_sah`,
	`sidik` 64 lowercase hex, `diubah` `diubah_sah`, ISO dates with `berlaku_dari <= berlaku_sampai`, `nomor`
	1-spk.NOMOR_MAKS characters on one line, `keterangan`/`alasan_batal` `spk.teks_sah` (TEKS_MAKS), `dibatalkan` an
	int 0/1 (never a bool) and `alasan_batal` set when it is 1. Shared with the copy's pre-filter
	(`salinan.dorong_spk`), so the copy never sends what this side refuses."""
	from bpt import spk

	if not isinstance(b, dict) or set(b) != {"name", "plant_floor", "sidik", "diubah", *spk.KIRIM}:
		return None
	nama, pf, s = b["name"], b["plant_floor"], b["sidik"]
	if not isinstance(nama, str) or not _POLA_SPK.fullmatch(nama) or len(nama) > 140:
		return None
	if not nama_sah(pf) or not isinstance(s, str) or not _POLA_SIDIK.fullmatch(s):
		return None
	waktu = diubah_sah(b["diubah"], depan)
	tgl, dari, sampai = (_tanggal_spk(b[k]) for k in ("tanggal", "berlaku_dari", "berlaku_sampai"))
	if waktu is None or tgl is None or dari is None or sampai is None or dari > sampai:
		return None
	nomor, ket, alasan, batal = b["nomor"], b["keterangan"], b["alasan_batal"], b["dibatalkan"]
	if not spk.teks_sah(nomor, spk.NOMOR_MAKS, satu_baris=True) or not nomor.strip():
		return None
	if not spk.teks_sah(ket, spk.TEKS_MAKS):
		return None
	if not spk.teks_sah(alasan, spk.TEKS_MAKS) or type(batal) is not int or batal not in (0, 1):
		return None
	if batal and not alasan.strip():
		return None
	return {
		**b,
		"diubah": waktu,
		"tanggal": tgl,
		"berlaku_dari": dari,
		"berlaku_sampai": sampai,
	}


def _baris_spk(baris) -> list[dict]:
	"""The pushed SPK rows, whole or not at all: a JSON list (at most SPK_BYTE bytes as sent, before parsing) of at
	most SPK_BARIS rows that each pass `baris_spk_sah`, each name once (as MariaDB compares names). Anything else:
	ValueError."""
	if not isinstance(baris, str) or len(baris.encode("utf-8", "surrogatepass")) > SPK_BYTE:
		raise ValueError
	daftar_baris = json.loads(baris)
	if not isinstance(daftar_baris, list) or len(daftar_baris) > SPK_BARIS:
		raise ValueError
	depan = batas_depan()
	hasil, dilihat = [], set()
	for b in daftar_baris:
		sah = baris_spk_sah(b, depan)
		if sah is None or _lipat(sah["name"]) in dilihat:
			raise ValueError
		dilihat.add(_lipat(sah["name"]))
		hasil.append(sah)
	return hasil


def _berkas_spk(berkas_untuk, daftar_baris: list[dict]) -> tuple[str, bytes] | None:
	"""The optional file part: (row name, PDF bytes) or None when there is none. `berkas_untuk` must name a row of
	this call and come with exactly one file part `berkas` (no other file part), whose content passes
	`spk.periksa_pdf` and hashes to that row's `sidik`. Read at most BERKAS_MAKS + 1 bytes (werkzeug spools a big
	part to a temporary file, so nothing larger is ever held in memory). Anything else: ValueError."""
	from bpt import spk

	req = getattr(frappe.local, "request", None)
	files = req.files if req is not None else {}
	if berkas_untuk is None and not files:
		return None
	if not isinstance(berkas_untuk, str) or set(files) != {"berkas"} or len(files.getlist("berkas")) != 1:
		raise ValueError
	baris = next((b for b in daftar_baris if b["name"] == berkas_untuk), None)
	if baris is None:
		raise ValueError
	isi = files["berkas"].stream.read(spk.BERKAS_MAKS + 1)
	if not hmac.compare_digest(spk.periksa_pdf(isi), baris["sidik"]):
		raise ValueError
	return berkas_untuk, isi


class _SidikBeda(Exception):
	"""The SPK just inserted did not come out under the copy's name or fingerprint: a fault, the call is refused. (An
	SPK already here with another file is answered `tolak` for that row instead.)"""


def _terapkan_spk(daftar_baris: list[dict], berkas: tuple[str, bytes] | None) -> dict[str, str]:
	"""Apply validated rows; returns name -> one of SPK_HASIL. SPK rows are read `for update`; a row's BPT is found
	by its Plant Floor (the cloud's Alokasi row linked to it, like `_terapkan_alokasi`). A new SPK is inserted
	through its controller under the copy's `name`, with `alokasi` set (so `mor` and `plant_floor` are fetched)
	and a private File owned by the caller that the controller checks, then attached; a known one gets its metadata
	when `diubah` is newer than `diubah_salinan`. Every write carries `frappe.flags.bpt_replikasi`."""
	from bpt import spk
	from bpt.alokasi import DT as DT_ALOKASI

	nama = [b["name"] for b in daftar_baris]
	ada = {}
	if nama:
		for n, s, d in frappe.db.sql(
			f"select `name`, `sidik`, `diubah_salinan` from `tab{spk.DT}` "
			f"where `name` in ({', '.join(['%s'] * len(nama))}) order by `name` for update",
			nama,
		):
			ada[_lipat(n)] = (n, s, d)
	pf = sorted({b["plant_floor"] for b in daftar_baris})
	al = {}
	if pf:
		for n, p in frappe.db.sql(
			f"select `name`, `plant_floor` from `tab{DT_ALOKASI}` "
			f"where `plant_floor` in ({', '.join(['%s'] * len(pf))}) order by `name`",
			pf,
		):
			al.setdefault(_lipat(p), n)
	hasil = {}
	lama_flag = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True
	try:
		for b in daftar_baris:
			n = b["name"]
			alokasi = al.get(_lipat(b["plant_floor"]))
			if not alokasi:
				hasil[n] = "tidak_ada"
				continue
			nilai = {k: b[k] for k in spk.KIRIM}
			lama = ada.get(_lipat(n))
			if lama:
				if lama[1] != b["sidik"]:
					# another file here: that row is refused, never the call (it would block every later push)
					hasil[n] = "tolak"
					continue
				if lama[2] and b["diubah"] <= frappe.utils.get_datetime(lama[2]):
					hasil[n] = "lewat"
					continue
				frappe.db.set_value(spk.DT, lama[0], {**nilai, "diubah_salinan": b["diubah"]})
				hasil[n] = "diubah"
				continue
			if not berkas or berkas[0] != n:
				hasil[n] = "perlu_berkas"
				continue
			# a random part: `/private/files/{name}.pdf` would be a guessable URL
			f = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"{n}-{frappe.generate_hash(length=12)}.pdf",
					"is_private": 1,
					"content": berkas[1],
				}
			)
			f.flags.skip_file_size_check = True  # capped by spk.BERKAS_MAKS already, whatever max_file_size says
			f.insert(ignore_permissions=True)
			doc = frappe.get_doc(
				{
					"doctype": spk.DT,
					"alokasi": alokasi,
					**nilai,
					"berkas": f.file_url,
					"diubah_salinan": b["diubah"],
				}
			)
			doc.insert(ignore_permissions=True, set_name=n)
			if doc.name != n or doc.sidik != b["sidik"]:
				raise _SidikBeda
			frappe.db.set_value(
				"File",
				f.name,
				{"attached_to_doctype": spk.DT, "attached_to_name": n, "attached_to_field": "berkas"},
				update_modified=False,
			)
			hasil[n] = "baru"
	finally:
		frappe.flags.bpt_replikasi = lama_flag
	return hasil


@frappe.whitelist(methods=["POST"])
def spk(versi: int | str | None = None, baris: Any = None, berkas_untuk: Any = None) -> dict:
	"""The copy pushes its Surat Perintah Kerja (spec 2026-11-15, Hybrid push): the second write path from the copy
	to the cloud, beside `alokasi`. A multipart form: `versi`, `baris` (JSON, validated whole by `_baris_spk`; one
	bad row refuses the call, 417) and optionally one file part `berkas` for the row `berkas_untuk` names
	(`_berkas_spk`: a PDF whose SHA-256 is that row's `sidik`, else 417). Each row is answered in `hasil`:
	`tidak_ada` (no Alokasi row of that Plant Floor here), `perlu_berkas` (new here and no file part for it),
	`baru` (inserted with its file), `diubah` (metadata newer than the last applied), `lewat` (a replay or a late
	push), `tolak` (an SPK already here with another `sidik`: that row only, so one row never blocks every later
	push; the copy counts it `tidak_sah` and audits it). Any unexpected error is rolled back and
	answered with the generic 417 "Gagal memproses" and an audit line with the class name only; never a 500, never
	the file or the form in a log. Parameters untyped so Frappe's own argument check never answers before
	`_jaga`."""
	mulai = time.monotonic()
	jaga = _jaga()
	_versi(jaga, versi)
	try:
		daftar_baris = _baris_spk(baris)
		berkas = _berkas_spk(berkas_untuk, daftar_baris)
	except Exception:  # TypeError, ValueError, RecursionError, a broken part: never a 500
		daftar_baris = None
	if daftar_baris is None:
		_tolak_parameter(jaga, metode="spk")

	galat = None
	with _batas_waktu(jaga, "spk"):  # its own 417 "Waktu habis" (audited) passes through
		try:
			hasil = _terapkan_spk(daftar_baris, berkas)
		except _SidikBeda:
			galat = "sidik"
		except Exception as e:
			if _waktu_kueri_habis(e):
				raise
			galat = type(e).__name__  # a controller's ValidationError too: its text never goes back
	if galat == "sidik":
		frappe.db.rollback()
		frappe.clear_messages()
		_tolak_parameter(jaga, metode="spk", sebab="sidik")
	if galat:
		frappe.db.rollback()
		frappe.clear_messages()
		replikasi.audit(hasil="galat", id=jaga.id, user=jaga.user, metode="spk", sebab=galat)
		frappe.throw(f"Gagal memproses. ID {jaga.id}", frappe.ValidationError)
	hitung = {k: sum(1 for v in hasil.values() if v == k) for k in SPK_HASIL}
	_ok(jaga, "spk", mulai, baris=len(daftar_baris), berkas=int(bool(berkas)), **hitung)
	return {"versi": VERSI, "id": jaga.id, "hasil": hasil}


def _buka_baru(keluar: str) -> int:
	"""Create `keluar` (new, never an existing file or a symlink) 0600 and judge the open fd itself: a regular
	file of ours, mode 0600. No check-then-open race on the path."""
	if not isinstance(keluar, str) or not keluar or "\x00" in keluar:
		frappe.throw("Jalur berkas kunci tidak valid.", frappe.ValidationError)
	try:
		fd = os.open(keluar, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
	except FileExistsError:
		frappe.throw(f"Berkas {keluar} sudah ada: tidak ditimpa. Pakai berkas baru.", frappe.ValidationError)
	except OSError:
		frappe.throw(f"Berkas {keluar} tidak bisa dibuat.", frappe.ValidationError)
	st = os.fstat(fd)
	if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
		os.close(fd)
		with suppress(OSError):
			os.remove(keluar)
		frappe.throw(
			f"Berkas {keluar} tidak aman (bukan berkas biasa milik Anda, mode 0600).", frappe.ValidationError
		)
	return fd


def buat_klien(email: str, keluar: str) -> str:
	"""Create or rotate the replication client (mode sumber only): a Website User whose only role is `PERAN`, no
	password, a fresh API key and secret (the old key stops working) written as `key:secret` to `keluar`. `keluar`
	must be a NEW path: it is created O_EXCL|O_NOFOLLOW 0600 and judged by fstat BEFORE any database write, so an
	existing file, a symlink or an unwritable folder refuses with nothing changed (rotating an existing client
	needs a new path, or remove the old file first). The secret is in the file before the commit; if the save or
	the commit fails the file is removed again and nothing is committed.
	`bench --site <site> execute bpt.replikasi.sumber.buat_klien --kwargs "{'email': ..., 'keluar': ...}"`"""
	if replikasi.mode() != "sumber":
		frappe.throw("buat_klien hanya untuk bpt_mode sumber.", frappe.ValidationError)
	if frappe.db.exists("User", email):
		lain = frappe.get_all(
			"Has Role",
			filters={"parent": email, "parenttype": "User", "role": ("!=", replikasi.PERAN)},
			pluck="role",
		)
		if lain:
			# rotating would strip these roles: never turn a real account into the replication client
			frappe.throw(f"{email} sudah dipakai akun lain, pilih email baru.", frappe.ValidationError)
	fd = _buka_baru(keluar)
	try:
		with os.fdopen(fd, "w") as f:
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
			f.write(f"{user.api_key}:{user.get_password('api_secret')}\n")
		frappe.db.commit()
	except BaseException:
		# nothing committed: the key in the file belongs to no account
		frappe.db.rollback()
		with suppress(OSError):
			os.remove(keluar)
		raise
	return (
		f"Kunci {email} ditulis ke {keluar}. Daftarkan di site config bpt_replikasi_klien: "
		f'{{"{email}": {{"sidik": ["<sha256 sertifikat>"], "ip": ["<IP/CIDR Pertamina>"]}}}}'
	)


AKUN_UJI = "cek-sumber@contoh.invalid"
AKUN_LAIN = "cek-sumber-lain@contoh.invalid"  # a real account buat_klien must not take over
AKUN_DESK = "cek-sumber-desk@contoh.invalid"  # a Desk user who is not a replication client
AKUN_TOKEN = "cek-sumber-token@contoh.invalid"  # a Desk user with its own API key
AKUN_PEMILIK = "cek-sumber-pemilik@contoh.invalid"  # a BPT owner with its own session
AL_NAMA_LAMA = "Cek Alokasi Nama Lama"  # a cloud Alokasi row under a BPT's old name
SPK_CEK = "SPK-2099-999"  # prefix of the SPK names the spk push check inserts (a year no series reaches)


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
			# the page carries what the retest links to, though no log row of this page names them (_lengkapi)
			tb, pf = rt[0]["tabung"], rt[0]["plant_floor"]
			assert tb in [d["name"] for d in h["rekaman"].get("Tabung LPG", [])], f"{r}'s cylinder {tb} not sent"
			assert pf in [d["name"] for d in h["rekaman"].get("Plant Floor", [])], f"{r}'s BPT {pf} not sent"
			lengkap = _lengkapi({"Retest Tabung": skema.baca("Retest Tabung", [r])})
			assert list(lengkap) == [dt for dt in skema.REPLIKA if dt in lengkap], "_lengkapi broke REPLIKA order"
			tb_pf = frappe.db.get_value("Tabung LPG", tb, "bpt_terakhir")
			assert {d["name"] for d in lengkap["Plant Floor"]} == {pf, tb_pf} - {None}, lengkap.get("Plant Floor")
			assert [d["name"] for d in lengkap["Tabung LPG"]] == [tb], "the cylinder sent more than once"
			yatim = dict(skema.baca("Retest Tabung", [r])[0], tabung="CEK-TIDAK-ADA")
			sisa = _lengkapi({"Retest Tabung": [yatim]}).get("Tabung LPG", [])
			assert not sisa, f"a link to a missing record must stay missing, got {sisa}"
			# a link spelled differently from the stored name but equal to MariaDB (an accent, here a case _lipat is
			# made blind to): the cylinder joins once, never once per round (periksa's nama-ganda)
			global _lipat
			lama_lipat, _lipat = _lipat, lambda s: s
			try:
				beda = dict(skema.baca("Retest Tabung", [r])[0], tabung=tb.lower())
				ejaan = _lengkapi({"Retest Tabung": [beda]}).get("Tabung LPG", [])
			finally:
				_lipat = lama_lipat
			assert [d["name"] for d in ejaan] == [tb], f"the cylinder must come once, got {[d['name'] for d in ejaan]}"
			# a page over BATAS_HALAMAN records after _lengkapi is rebuilt from fewer log rows (periksa's terlalu-banyak)
			global BATAS_HALAMAN
			lama_batas, BATAS_HALAMAN = BATAS_HALAMAN, 2
			try:
				kecil = halaman(k0, 1000)
			finally:
				BATAS_HALAMAN = lama_batas
			n_kecil = sum(map(len, kecil["rekaman"].values()))
			assert kecil["ada_lagi"] and kecil["urutan_terakhir"] < h["urutan_terakhir"], "the big page was not cut"
			assert n_kecil <= 2 or kecil["urutan_terakhir"] == k0 + 1, (n_kecil, kecil["urutan_terakhir"], k0)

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


AKUN_GERBANG_DESK = "cek-gerbang-desk@contoh.invalid"  # a Desk user whose session id rides a gate call
AKUN_GERBANG_KLIEN = "cek-gerbang-klien@contoh.invalid"  # a replication user (token) for the passing calls


def cek_gerbang_boleh(site: str, conf) -> None:
	"""`_check_gerbang`'s site guard: a dev test site (`*.localhost`, but not the developer's own bpt.localhost) or a
	site whose real config holds `bpt_cek_gerbang: 1` (set by hand, removed afterwards). Anything else, a server
	above all, is refused before any write."""
	uji = site.endswith(".localhost") and site != "bpt.localhost"
	assert uji or conf.get("bpt_cek_gerbang") == 1, (
		f"_check_gerbang commits users and audit lines: run it on a dev test site (*.localhost, not bpt.localhost), "
		f"or set bpt_cek_gerbang 1 in {site}'s config first"
	)


def _check_gerbang():
	"""Self-check of layer 0 (`saring_gerbang`): `bench --site cloud.localhost execute
	bpt.replikasi.sumber._check_gerbang` (a tunggal site works too; mode salinan is refused: its fence refuses the
	throwaway users). Only on a dev test site, `*.localhost` but not bpt.localhost, or a site whose real config
	holds `bpt_cek_gerbang: 1` (`cek_gerbang_boleh`). Real HTTP through Frappe's WSGI app in a faked mode sumber
	with a test gate secret, so it COMMITS: two throwaway users (a Desk user with a real session, a replication user with an API key) and the
	Replikasi BPT role if the site had none, all deleted in `finally`. No Log Replikasi row is written (neither
	User nor Sessions is replicated). Replays leak-hunt R1 of the P4 plan: a Guest `cmd` and a Desk `sid` riding
	an allowed gate path are refused before any method runs; a gate call with the path's own method still passes
	layer 0 and layer 5 decides."""
	# the real config, not a konfig_uji override: it commits a System User session and a keyed replication user and
	# writes refusal lines into the site's audit log, so only a dev test site, or one that opted in by hand
	site = frappe.local.site
	cek_gerbang_boleh(site, frappe.conf)

	import glob
	from urllib.parse import urlencode

	from frappe.app import application as app
	from frappe.sessions import Session
	from werkzeug.test import Client, EnvironBuilder
	from werkzeug.wrappers import Request

	for nama_uji, conf_uji in (
		("demo-bpt.smagri.id", {}),
		("bpt.localhost", {}),
		("cloud.localhost.example.com", {}),
		("demo-bpt.smagri.id", {"bpt_cek_gerbang": "1"}),
	):
		try:
			cek_gerbang_boleh(nama_uji, conf_uji)
		except AssertionError:
			continue
		raise AssertionError(f"the site guard let {nama_uji!r} {conf_uji} through")
	cek_gerbang_boleh("demo-bpt.smagri.id", {"bpt_cek_gerbang": 1})  # the explicit opt-in
	nyata = frappe.conf.get("bpt_mode") or "tunggal"
	assert nyata in ("tunggal", "sumber"), f"run on a tunggal or sumber site, not {nyata!r}"
	kait = frappe.get_hooks("before_request")
	assert "bpt.tembolok.pasang" in kait and kait[kait.index("bpt.tembolok.pasang") + 1 :][:1] == [
		"bpt.replikasi.sumber.saring_gerbang"
	], "the cached hooks lack layer 0 right after tembolok.pasang: restart bench start, then clear-cache"

	gerbang = secrets.token_hex(24)
	rahasia_badan = "badan-" + secrets.token_hex(8)  # a body value that must never reach the audit log
	pfx = "/api/method/bpt.replikasi.sumber."

	def call(path, method="GET", headers=None, client=None, form=None, json_body=None, tahan=False):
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
		assert got == f"tolak:{alasan}", f"{apa}: refused by {got!r}, want tolak:{alasan}"

	from bpt.utils import relax_snapshot_isolation

	def bersihkan_akun():
		"""The throwaway users and the Contact Frappe makes for each (a Contact left from an earlier run is updated
		by the next insert, and that update failed with 1020)."""
		# a fresh snapshot on a relaxed connection: the WSGI requests wrote these users' rows (last login, Contact)
		frappe.db.rollback()
		relax_snapshot_isolation()
		for u in (AKUN_GERBANG_DESK, AKUN_GERBANG_KLIEN):
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)
			for c in frappe.get_all("Contact", filters={"email_id": u}, pluck="name"):
				frappe.delete_doc("Contact", c, force=True, ignore_permissions=True)
		frappe.db.commit()

	relax_snapshot_isolation()  # bench execute skips before_request; match what a request sees
	peran_baru = not frappe.db.exists("Role", replikasi.PERAN)
	bersihkan_akun()
	if peran_baru:
		frappe.get_doc(doctype="Role", role_name=replikasi.PERAN, desk_access=0).insert(
			ignore_permissions=True
		)
	frappe.get_doc(
		doctype="User", email=AKUN_GERBANG_DESK, first_name="Cek Gerbang", send_welcome_email=0
	).insert(ignore_permissions=True)
	klien = frappe.get_doc(
		doctype="User",
		email=AKUN_GERBANG_KLIEN,
		first_name="Cek Gerbang Klien",
		user_type="Website User",
		roles=[{"role": replikasi.PERAN}],
		send_welcome_email=0,
	)
	klien.api_key, klien.api_secret = secrets.token_hex(16), secrets.token_hex(32)
	klien.flags.no_welcome_mail = True
	klien.insert(ignore_permissions=True)
	token = f"{klien.api_key}:{klien.get_password('api_secret')}"
	frappe.db.commit()
	# a real Desk session: what the stolen or own `sid` of exploit 2 names
	lama_req = getattr(frappe.local, "request", None)
	frappe.local.request = Request(EnvironBuilder(path="/").get_environ())
	frappe.local.request_ip = "127.0.0.1"
	try:
		sesi = Session(user=AKUN_GERBANG_DESK, resume=False, full_name="Cek Gerbang", user_type="System User")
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
		g = {"X-BPT-Gerbang": gerbang, "X-BPT-IP": "203.0.113.7"}
		klien_cfg = {AKUN_GERBANG_KLIEN: {"sidik": ["0" * 64], "ip": ["203.0.113.0/24"]}}
		with replikasi.konfig_uji(
			bpt_mode="sumber", bpt_replikasi_gerbang=gerbang, bpt_replikasi_klien=klien_cfg
		):
			# controls: the session is real, and a request layer 0 does not judge is untouched
			code, data, body = call("/api/method/frappe.auth.get_logged_user?" + urlencode({"sid": sid}))
			assert code == 200 and data.get("message") == AKUN_GERBANG_DESK, (
				f"control: the Desk sid outside the gate: {code} {body[:200]}"
			)
			code, data, body = call("/api/method/ping")
			assert code == 200 and data.get("message") == "pong", f"control: ping: {code} {body[:200]}"

			# exploit 1: a Guest `cmd` on the alokasi path (form body, JSON body, query), any allow_guest method
			for apa, kw in (
				("form cmd=ping", {"form": {"cmd": "ping", "usr": rahasia_badan}}),
				("form cmd=login", {"form": {"cmd": "login", "usr": rahasia_badan, "pwd": rahasia_badan}}),
				("JSON cmd=ping", {"json_body": {"cmd": "ping", "usr": rahasia_badan}}),
			):
				code, _, body = call(pfx + "alokasi", "POST", headers=g, **kw)
				ditolak("0:cmd", code, body, f"POST alokasi {apa}")
			# multipart: a plain `cmd` field beside a file, and the RFC 2231 spelling werkzeug decodes to `cmd`
			batas_mp = "bpt" + secrets.token_hex(8)
			for apa, nama_mp in (("multipart cmd", 'name="cmd"'), ("multipart name*", "name*=utf-8''%63md")):
				badan = (
					f'--{batas_mp}\r\nContent-Disposition: form-data; name="versi"\r\n\r\n1\r\n'
					f"--{batas_mp}\r\nContent-Disposition: form-data; {nama_mp}\r\n\r\nping\r\n"
					f'--{batas_mp}\r\nContent-Disposition: form-data; name="berkas"; filename="a.txt"\r\n'
					f"Content-Type: text/plain\r\n\r\n{rahasia_badan}\r\n--{batas_mp}--\r\n"
				).encode()
				mp = {**g, "Content-Type": f"multipart/form-data; boundary={batas_mp}"}
				code, _, body = call(pfx + "alokasi", "POST", headers=mp, form=badan)
				ditolak("0:cmd", code, body, f"POST alokasi {apa}")
			code, _, body = call(pfx + "alokasi", "POST", headers=g, json_body={"cmd": ""})
			ditolak("0:cmd", code, body, 'POST alokasi JSON {"cmd": ""}')
			# the same on spk, the multipart endpoint (a PDF part beside the cmd: the real push's shape)
			for apa, kw in (
				("form cmd=ping", {"form": {"cmd": "ping", "usr": rahasia_badan}}),
				("JSON cmd=ping", {"json_body": {"cmd": "ping", "usr": rahasia_badan}}),
			):
				code, _, body = call(pfx + "spk", "POST", headers=g, **kw)
				ditolak("0:cmd", code, body, f"POST spk {apa}")
			for apa, nama_mp in (("multipart cmd", 'name="cmd"'), ("multipart name*", "name*=utf-8''%63md")):
				badan = (
					f'--{batas_mp}\r\nContent-Disposition: form-data; name="versi"\r\n\r\n1\r\n'
					f'--{batas_mp}\r\nContent-Disposition: form-data; name="baris"\r\n\r\n[]\r\n'
					f"--{batas_mp}\r\nContent-Disposition: form-data; {nama_mp}\r\n\r\nping\r\n"
					f'--{batas_mp}\r\nContent-Disposition: form-data; name="berkas"; filename="a.pdf"\r\n'
					f"Content-Type: application/pdf\r\n\r\n%PDF-{rahasia_badan}\r\n--{batas_mp}--\r\n"
				).encode()
				mp = {**g, "Content-Type": f"multipart/form-data; boundary={batas_mp}"}
				code, _, body = call(pfx + "spk", "POST", headers=mp, form=badan)
				ditolak("0:cmd", code, body, f"POST spk {apa}")
			code, _, body = call(pfx + "tarik?cmd=ping", headers=g)
			ditolak("0:cmd", code, body, "GET tarik?cmd=ping")
			code, _, body = call(pfx + "tarik?versi=1&kursor=0&%63md=ping", headers=g)
			ditolak("0:cmd", code, body, "GET tarik?%63md=ping straight to WSGI")
			code, _, body = call(pfx + "tarik?" + urlencode({"cmd": "bpt.replikasi.sumber.tarik"}), headers=g)
			ditolak("0:cmd", code, body, "cmd naming the path's own method")
			# exploit 2: a Desk sid, by query, form body, JSON body (Frappe resumes it: the user is set) or cookie
			q = urlencode({"cmd": "frappe.auth.get_logged_user", "sid": sid})
			code, _, body = call(pfx + "tarik?" + q, headers=g)
			assert code == 403 and AKUN_GERBANG_DESK not in body, f"tarik?cmd&sid: {code} {body[:200]}"
			assert sebab(body) in ("tolak:0:cmd", "tolak:0:sid"), sebab(body)
			code, _, body = call(pfx + "tarik?" + urlencode({"versi": 1, "kursor": 0, "sid": sid}), headers=g)
			ditolak("0:sid", code, body, "tarik?sid")
			code, _, body = call(pfx + "alokasi", "POST", headers=g, form={"sid": sid, "versi": "1"})
			ditolak("0:sid", code, body, "POST alokasi form sid")
			code, _, body = call(pfx + "alokasi", "POST", headers=g, json_body={"sid": sid, "versi": 1})
			ditolak("0:sesi", code, body, "POST alokasi JSON sid")
			code, _, body = call(pfx + "spk", "POST", headers=g, form={"sid": sid, "versi": "1"})
			ditolak("0:sid", code, body, "POST spk form sid")
			badan = (
				f'--{batas_mp}\r\nContent-Disposition: form-data; name="sid"\r\n\r\n{sid}\r\n'
				f'--{batas_mp}\r\nContent-Disposition: form-data; name="berkas"; filename="a.pdf"\r\n'
				f"Content-Type: application/pdf\r\n\r\n%PDF-1\r\n--{batas_mp}--\r\n"
			).encode()
			mp = {**g, "Content-Type": f"multipart/form-data; boundary={batas_mp}"}
			code, _, body = call(pfx + "spk", "POST", headers=mp, form=badan)
			assert code == 403 and AKUN_GERBANG_DESK not in body, f"POST spk multipart sid: {code} {body[:200]}"
			assert sebab(body) in ("tolak:0:sid", "tolak:0:sesi"), sebab(body)
			c = Client(app)
			c.set_cookie("sid", sid, domain=site)
			code, _, body = call(pfx + "tarik?versi=1&kursor=0", headers=g, client=c)
			ditolak("0:sid", code, body, "tarik with a session cookie")

			# the path and the gate: another spelling of a method, a broken or missing secret, another mode
			code, _, body = call("/api/v2/method/bpt.replikasi.sumber.tarik?versi=1&kursor=0", headers=g)
			ditolak("0:jalur", code, body, "v2 path through the gate")
			code, _, body = call("/api/method/frappe.auth.get_logged_user", headers=g)
			ditolak("0:jalur", code, body, "another method through the gate")
			code, _, body = call(pfx + "tarik?versi=1&kursor=0")
			ditolak("0:gerbang", code, body, "a gate path without the secret")
			code, _, body = call(pfx + "tarik?versi=1&kursor=0", headers={**g, "X-BPT-Gerbang": "x" * 48})
			ditolak("0:gerbang", code, body, "a wrong secret")
			# the replication methods by other spellings, outside the gate (the main vhost empties X-BPT-Gerbang)
			for apa, path in (
				("cmd on /", "/?" + urlencode({"cmd": "bpt.replikasi.sumber.tarik"})),
				("v2", "/api/v2/method/bpt.replikasi.sumber.tarik"),
				("a trailing slash", "/api/method/bpt.replikasi.sumber.tarik/"),
			):
				# as Desk's own calls do: an ajax request gets the error as JSON, a page an HTML error page
				ajax = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
				code, _, body = call(path, headers=ajax)
				ditolak("0:gerbang", code, body, f"replication method by {apa}")
			for apa, nilai in (
				("unset", None),
				("short", "x" * 31),
				("not text", 12345678901234567890123456789012),
			):
				with replikasi.konfig_uji(bpt_replikasi_gerbang=nilai):
					kirim = {**g, "X-BPT-Gerbang": nilai if isinstance(nilai, str) else gerbang}
					code, _, body = call(pfx + "tarik?versi=1&kursor=0", headers=kirim)
				ditolak("0:gerbang-config", code, body, f"gate secret {apa}")
			for m in (None, "salinan", "sumbr"):
				with replikasi.konfig_uji(bpt_mode=m):
					code, _, body = call(pfx + "tarik?versi=1&kursor=0", headers=g)
				ditolak("0:mode", code, body, f"mode {m!r}")

			# a well-formed gate call passes layer 0 and 4b; layer 5 decides (no registered certificate here)
			auth_h = {**g, "Authorization": f"token {token}"}
			code, _, body = call(pfx + "tarik?versi=1&kursor=0", headers=auth_h)
			ditolak("sertifikat", code, body, "GET tarik, path = method")
			code, _, body = call(pfx + "alokasi", "POST", headers=auth_h, form={"versi": "1", "baris": "[]"})
			ditolak("sertifikat", code, body, "POST alokasi, path = method")
			badan = (
				f'--{batas_mp}\r\nContent-Disposition: form-data; name="versi"\r\n\r\n1\r\n'
				f'--{batas_mp}\r\nContent-Disposition: form-data; name="baris"\r\n\r\n[]\r\n--{batas_mp}--\r\n'
			).encode()
			mp = {**auth_h, "Content-Type": f"multipart/form-data; boundary={batas_mp}"}
			code, _, body = call(pfx + "spk", "POST", headers=mp, form=badan)
			ditolak("sertifikat", code, body, "POST spk multipart, path = method")
			# the puller's case: an empty or Guest `sid` cookie beside the token is no session (layer 5 decides)
			for kue in ("", "Guest"):
				c = Client(app)
				c.set_cookie("sid", kue, domain=site)
				code, _, body = call(pfx + "tarik?versi=1&kursor=0", headers=auth_h, client=c)
				ditolak("sertifikat", code, body, f"GET tarik, token and sid cookie {kue!r}")
			# a call the dispatcher cannot resolve is the generic refusal, never a raw 500
			from bpt import blokir

			asli_panggilan = blokir.panggilan

			def rusak():
				raise ValueError("cek")

			blokir.panggilan = rusak
			try:
				code, _, body = call(pfx + "tarik?versi=1&kursor=0", headers=auth_h)
			finally:
				blokir.panggilan = asli_panggilan
			ditolak("0:metode", code, body, "panggilan() raising")
			# the same token with a `cmd`: layer 0 refuses before 4b
			code, _, body = call(pfx + "tarik?versi=1&kursor=0&cmd=ping", headers=auth_h)
			ditolak("0:cmd", code, body, "the replication token with a cmd")

			# a loop of one refusal writes at most one line a minute, and no line holds the secret or a body
			replikasi.reset_tolak()
			lama = {b for b in log_isi().splitlines() if '"hasil":"tolak:0:cmd"' in b}
			for _ in range(5):
				code, _, _body = call(pfx + "alokasi", "POST", headers=g, form={"cmd": "ping"}, tahan=True)
				assert code == 403
			baru = {b for b in log_isi().splitlines() if '"hasil":"tolak:0:cmd"' in b} - lama
			assert len(baru) == 1, f"5 refused calls wrote {len(baru)} audit lines, want 1"
			isi = log_isi()
			assert gerbang not in isi and rahasia_badan not in isi and sid not in isi, (
				"the audit log holds the gate secret, a body value or a session id"
			)
	finally:
		frappe.set_user("Administrator")
		replikasi.reset_tolak()
		frappe.db.delete("Sessions", {"user": AKUN_GERBANG_DESK})
		frappe.cache.hdel("session", sid)
		bersihkan_akun()
		if peran_baru and frappe.db.exists("Role", replikasi.PERAN):
			frappe.delete_doc("Role", replikasi.PERAN, force=True, ignore_permissions=True)
		frappe.db.commit()
	return "ok"


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.replikasi.sumber._check`.

	Real HTTP through Frappe's WSGI app, like `auth._check`, so it COMMITS: it runs only on a standalone site
	(real config) with an empty Log Replikasi table, and deletes its throwaway user, key file and rate-limit
	key in `finally`. The cloud part runs with the cloud's real 2FA settings (`akun.dua_faktor_uji`, put back
	afterwards): the tokens must still pass (Review Focus 3 of the cloud-accounts plan), the sign-ins take the
	OTP step."""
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

	from bpt.replikasi import akun, auth, log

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
	os.unlink(keluar)  # only a fresh name: buat_klien refuses an existing file and creates it 0600 itself
	kunci_rl = _kunci_batas(sidik_a)
	tarik_pfx = "/api/method/bpt.replikasi.sumber.tarik?"
	tarik_url = tarik_pfx + "versi=1&kursor=0"

	def call(path, client=None, method="GET", headers=None, tahan=False, **form):
		if not tahan:
			replikasi.reset_tolak()  # refusals are logged once per user, reason and minute: each call here is audited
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

	def masuk_otp(client, email, pw):
		"""Both steps of the cloud's OTP sign-in; (status, data, body) of the second."""
		rahasia = akun.daftar_otp_uji(email)
		code, data, body = call("/api/method/login", client=client, method="POST", usr=email, pwd=pw)
		tmp = data.get("tmp_id")
		assert code == 200 and tmp, f"step 1 of {email}'s OTP sign-in: {code} {body[:200]}"
		return call(
			"/api/method/login", client=client, method="POST", otp=akun.kode_otp_uji(rahasia), tmp_id=tmp
		)

	try:
		with (
			akun.dua_faktor_uji("sumber"),
			replikasi.konfig_uji(bpt_mode="sumber", bpt_replikasi_gerbang=gerbang, bpt_replikasi_klien=klien),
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
			# through the gate layer 0 refuses another path; without the gate header (layer 0 then does not judge a
			# non-replication method) 4b refuses it on its own
			for path in (
				"/api/method/frappe.client.get_list?doctype=Retest%20Tabung",
				"/api/resource/Retest Tabung",
				"/api/method/frappe.auth.get_logged_user",
			):
				for h in (lengkap(token), lengkap(token, **{"X-BPT-Gerbang": None})):
					code, _, body = call(path, headers=h)
					assert code == 403 and id_dari(body), f"replication token on {path}: {code} {body[:200]}"
			# layer 0: through the gate only the fixed /api/method/ path (nginx proxies to nothing else)
			code, data, body = call(
				"/api/v2/method/bpt.replikasi.sumber.tarik?versi=1&kursor=0", headers=lengkap(token)
			)
			assert code == 403 and id_dari(body), f"v2 tarik through the gate: {code} {body[:200]}"

			# 5. a cookie session of the replication user is refused
			from frappe.utils.password import update_password

			pw = secrets.token_urlsafe(24) + "aA1!"
			update_password(AKUN_UJI, pw)
			frappe.db.commit()
			c = Client(app)
			frappe.cache.delete(
				replikasi.kunci_tolak("gerbang-4b", AKUN_UJI)
			)  # the gate's audit line is throttled per minute
			# the cloud asks for the OTP: a password alone makes no session (cek_login, Frappe's 2FA step)
			p = Client(app)
			code, data, body = call("/api/method/login", client=p, method="POST", usr=AKUN_UJI, pwd=pw)
			sid = p.get_cookie("sid", domain=site)
			assert code == 200 and data.get("tmp_id") and not (sid and sid.value not in ("", "Guest")), (
				f"password-only login of the replication user on the cloud: {code} {body[:200]}"
			)
			frappe.db.rollback()
			assert not frappe.db.count("Sessions", {"user": AKUN_UJI}), "a password alone made a session"
			# with the OTP: Frappe logs in inside init_request, before validate_auth, so the gate refuses the
			# login request itself: the user authenticated (its name is in the body) yet got a 403, and the
			# session cookie it was issued is refused too
			code, _, body = masuk_otp(c, AKUN_UJI, pw)
			assert code == 403 and "Replikasi BPT" in body and id_dari(body), (
				f"OTP login of the replication user: {code} {body[:200]}"
			)
			sid = c.get_cookie("sid", domain=site)
			assert sid and sid.value not in ("", "Guest"), (
				"login issued no session cookie, so 5 proves nothing"
			)
			frappe.cache.delete(
				replikasi.kunci_tolak("gerbang-4b", AKUN_UJI)
			)  # the gate's audit line is throttled per minute
			code, _, body = call("/api/method/frappe.auth.get_logged_user", client=c)
			assert code == 403, f"cookie session of the replication user: {code} {body[:200]}"
			id_sesi = id_dari(body)
			# 5b. the session cookie plus a token header that is not the user's own key: Frappe keeps the cookie's
			# user and ignores a token without ":", so only 4b's own-key test stops it. Through the gate layer 0
			# refuses the cookie first; 4b is proven on a path layer 0 does not judge (no gate header)
			code, _, body = call(tarik_url, client=c, headers=lengkap("x"))
			assert code == 403 and id_dari(body), f"cookie plus a token through the gate: {code} {body[:200]}"
			id_kunci_gerbang = id_dari(body)
			luar = "/api/method/frappe.auth.get_logged_user"
			h = lengkap("x", **{"X-BPT-Gerbang": None})
			frappe.cache.delete(
				replikasi.kunci_tolak("gerbang-4b", AKUN_UJI)
			)  # the gate's audit line is throttled per minute
			code, _, body = call(luar, client=c, headers=h)
			assert code == 403 and id_dari(body), f"cookie plus a foreign token header: {code} {body[:200]}"
			id_kunci = id_dari(body)
			# the cookie plus the user's OWN key with no secret, or with extra parts: Frappe's split(":") fails, it
			# swallows the error and keeps the cookie's user, so a key-only test would let both through
			kunci_sendiri = token.partition(":")[0]
			id_sesi_kunci = []
			for t in (kunci_sendiri, f"{kunci_sendiri}:x:y"):
				frappe.cache.delete(
					replikasi.kunci_tolak("gerbang-4b", AKUN_UJI)
				)  # the gate's audit line is throttled per minute
				code, _, body = call(luar, client=c, headers=lengkap(t, **{"X-BPT-Gerbang": None}))
				assert code == 403 and id_dari(body), f"cookie plus token {t[:6]}…: {code} {body[:200]}"
				id_sesi_kunci.append(id_dari(body))

			# 6b. layer 5's refusals are logged once per user and reason and minute, however often they loop (a wrong
			# gate secret, the rate limit), and the answer stays the same
			def baris_tolak(hasil, user=AKUN_UJI):
				isi = "".join(
					open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*"))
				)
				return {b for b in isi.splitlines() if f'"hasil":"{hasil}"' in b and f'"user":"{user}"' in b}

			# a wrong secret is layer 0's refusal now (before the token is read, so the caller is Guest there)
			replikasi.reset_tolak()
			lama = baris_tolak("tolak:0:gerbang", "Guest")
			for _ in range(10):
				code, _, body = call(
					tarik_url, headers=lengkap(token, **{"X-BPT-Gerbang": "salah"}), tahan=True
				)
				assert code == 403 and id_dari(body), f"a wrong gate secret: {code} {body[:200]}"
			assert len(baris_tolak("tolak:0:gerbang", "Guest") - lama) == 1, (
				"10 wrong gate secrets: want exactly one audit line"
			)
			frappe.cache.delete(kunci_rl)
			lama = baris_tolak("tolak:batas")
			with replikasi.konfig_uji(bpt_replikasi_batas_panggil=1):
				call(tarik_url, headers=lengkap(token), tahan=True)
				for _ in range(10):
					code, _, body = call(tarik_url, headers=lengkap(token), tahan=True)
					assert code == 429, f"over the limit: {code} {body[:200]}"
			assert len(baris_tolak("tolak:batas") - lama) == 1, (
				"10 calls over the limit: want exactly one audit line"
			)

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

			# 8. running buat_klien again rotates the key (into a new file: an existing one is refused)
			try:
				buat_klien(AKUN_UJI, keluar)
				raise AssertionError("buat_klien overwrote an existing key file")
			except frappe.ValidationError:
				frappe.clear_messages()
			assert open(keluar).read().strip() == token
			os.remove(keluar)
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
				doctype="User",
				email=AKUN_LAIN,
				first_name="Cek Lain",
				roles=[{"role": "BPT User"}],
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			frappe.db.commit()
			try:
				buat_klien(AKUN_LAIN, keluar + ".lain")
				raise AssertionError("buat_klien took over a user with another role")
			except frappe.ValidationError:
				frappe.clear_messages()
			assert not os.path.lexists(keluar + ".lain"), "a refused user got a key file"
			try:
				buat_klien(AKUN_UJI, keluar)  # the file exists
				raise AssertionError("buat_klien overwrote the key file")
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
			# the page carries the fingerprint of its last row; the next tarik must echo it (§6.2, restore check)
			tanda = m["tanda"]
			assert tanda and tanda == log.tanda(akhir), (tanda, log.tanda(akhir))
			code, data, body = call(
				f"{tarik_pfx}versi=1&kursor={akhir}&tanda={quote(tanda)}", headers=lengkap(baru)
			)
			m = data.get("message", {})
			assert code == 200 and m["rekaman"] == {} and m["urutan_terakhir"] == akhir, (
				f"{code} {body[:200]}"
			)
			assert m["tanda"] == tanda, "an empty page changed the fingerprint"
			# a cursor whose fingerprint is missing or another row's: the cloud was restored from a backup and
			# numbered past the copy's cursor again (or the cursor was set by hand): 417, never a page
			nama_log = frappe.db.get_value("Log Replikasi", {"urutan": akhir}, "name")
			for salah in ("", "1:2026-01-01 00:00:00.000000", tanda + "0", "x" * TANDA_MAKS):
				code, _, body = call(
					f"{tarik_pfx}versi=1&kursor={akhir}&tanda={quote(salah)}", headers=lengkap(baru)
				)
				assert code == 417 and "Kursor di depan sumber" in body and id_dari(body), (
					f"tanda {salah!r}: {code} {body[:200]}"
				)
			code, _, body = call(f"{tarik_pfx}versi=1&kursor={akhir}", headers=lengkap(baru))
			assert code == 417 and "Kursor di depan sumber" in body, f"no tanda: {code} {body[:200]}"
			code, _, body = call(
				f"{tarik_pfx}versi=1&kursor={akhir}&tanda={'x' * (TANDA_MAKS + 1)}", headers=lengkap(baru)
			)
			assert code == 417 and "Parameter tidak valid" in body, f"a long tanda: {code} {body[:200]}"
			# a restore: the same urutan and name, another creation (the restored cloud logged anew)
			asli_creation = frappe.db.get_value("Log Replikasi", nama_log, "creation")
			frappe.db.sql(
				"update `tabLog Replikasi` set `creation` = %s where `name` = %s",
				(asli_creation + timedelta(microseconds=1), nama_log),
			)
			frappe.db.commit()
			try:
				code, _, body = call(
					f"{tarik_pfx}versi=1&kursor={akhir}&tanda={quote(tanda)}", headers=lengkap(baru)
				)
				assert code == 417 and "Kursor di depan sumber" in body, (
					f"a restored row: {code} {body[:200]}"
				)
			finally:
				frappe.db.sql(
					"update `tabLog Replikasi` set `creation` = %s where `name` = %s",
					(asli_creation, nama_log),
				)
				frappe.db.commit()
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
			code, _, body = call(
				f"{tarik_pfx}versi=1&kursor={akhir}&tanda={quote(log.tanda(akhir))}", headers=lengkap(baru)
			)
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
			# the cursor just below the oldest row: its own row is purged, so it cannot be checked (bersihkan keeps
			# the row at every confirmed cursor; only a copy restored to an old cursor gets here)
			code, _, body = call(f"{tarik_pfx}versi=1&kursor={akhir - 1}", headers=lengkap(baru))
			assert code == 417 and "Kursor terlalu lama" in body, f"below the oldest row: {code} {body[:200]}"
			code, _, body = call(
				f"{tarik_pfx}versi=1&kursor={akhir}&tanda={quote(log.tanda(akhir))}", headers=lengkap(baru)
			)
			assert code == 200, f"the oldest row's own cursor: {code} {body[:200]}"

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
				doctype="User",
				email=AKUN_TOKEN,
				first_name="Cek Token",
				user_type="System User",
				send_welcome_email=0,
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
				doctype="User",
				email=AKUN_DESK,
				first_name="Cek Desk",
				user_type="System User",
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			pw_desk = secrets.token_urlsafe(24) + "aA1!"
			update_password(AKUN_DESK, pw_desk)
			frappe.db.commit()
			frappe.cache.delete(replikasi.kunci_tolak("bukan-klien", AKUN_DESK))
			d = Client(app)
			code, _, body = masuk_otp(d, AKUN_DESK, pw_desk)
			assert code == 200, f"login of the throwaway Desk user: {code} {body[:200]}"
			id_desk = []
			for _i in range(3):
				code, _, body = call(
					tarik_url, client=d, headers=lengkap("x", Authorization=None), tahan=True
				)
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

			# 13. alokasi (§6.6, T25, Review Focus 2): the copy's push, the one write path to the cloud. Rows are
			# matched by Plant Floor, never by the Alokasi row's name (a renamed BPT's row keeps its old name)
			from bpt import alokasi as al

			frappe.cache.delete(kunci_rl)
			url_al = f"{pfx}alokasi"
			dua = frappe.get_all(
				al.DT,
				filters={"plant_floor": ("is", "set")},
				fields=["name", "plant_floor"],
				order_by="name",
				limit=2,
			)
			assert len(dua) == 2, "want two Alokasi rows of seeded BPTs: run bpt.setup.seed_demo first"
			pf = [r.plant_floor for r in dua]
			dua = [r.name for r in dua]
			terdaftar_satu = frappe.db.get_value(al.DT, {"plant_floor": ("is", "not set")}, "name")
			assert terdaftar_satu, "want a registered BPT's Alokasi row (no Plant Floor)"
			for n in (*dua, terdaftar_satu):
				alokasi_asli[n] = frappe.db.get_value(
					al.DT, n, [*al.DIJAGA, "plant_floor", "modified"], as_dict=True
				)

			def baca_al():
				frappe.db.rollback()  # a fresh snapshot: the request committed on its own connection
				return {
					n: frappe.db.get_value(al.DT, n, [*al.DIJAGA, "plant_floor", "modified"], as_dict=True)
					for n in alokasi_asli
				}

			def dorong(isi, token=baru, metode="POST", client=None, **ganti):
				form = {"versi": "1", "baris": isi if isinstance(isi, str) else frappe.as_json(isi)}
				form.update(ganti)
				form = {k: v for k, v in form.items() if v is not None}
				if metode == "GET":
					return call(f"{url_al}?{urlencode(form)}", client=client, headers=lengkap(token))
				return call(url_al, client=client, method=metode, headers=lengkap(token), **form)

			sekarang = frappe.utils.now_datetime()
			t1 = str(sekarang - timedelta(minutes=1))
			baris_ok = [
				{"plant_floor": pf[0], "alokasi_harian": 1234, "annealing": 1, "diubah": t1},
				{"plant_floor": pf[1], "alokasi_harian": 0, "annealing": 0, "diubah": t1},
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
			# BPTs the cloud has no row for: a Plant Floor it lacks, HTML (only looked up), and a registered BPT's
			# row name (no Plant Floor link, so never matched: its figures are not the copy's to push)
			asing = ["BPT Tidak Ada Cek", "<img src=x onerror=alert(1)>", terdaftar_satu]
			code, data, body = dorong(
				[{**baris_ok[1], "plant_floor": x, "diubah": str(sekarang)} for x in asing]
			)
			m = data.get("message") or {}
			assert code == 200 and m.get("tidak_ada") == asing and m.get("diterima") == 0, (
				f"{code} {body[:300]}"
			)
			assert baca_al() == sesudah

			# one bad row refuses the whole call, before anything is written
			t2 = str(sekarang)
			baik = {"plant_floor": pf[1], "alokasi_harian": 77, "annealing": 1, "diubah": t2}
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
				"plant_floor kosong": {"plant_floor": ""},
				"plant_floor angka": {"plant_floor": 5},
				"plant_floor null": {"plant_floor": None},
				"plant_floor panjang": {"plant_floor": "x" * 141},
				"plant_floor kontrol": {"plant_floor": pf[0] + "\n"},
			}
			kasus_al = {n: [{**baris_ok[0], "diubah": t2, **g}, baik] for n, g in buruk.items()}
			kasus_al["kunci kurang"] = [{k: v for k, v in baik.items() if k != "diubah"}]
			kasus_al["kunci lebih"] = [{**baik, "mor": "MOR 1"}]
			kasus_al["kunci lama bpt"] = [
				{"bpt": dua[1], **{k: v for k, v in baik.items() if k != "plant_floor"}}
			]
			kasus_al["plant_floor ganda"] = [baik, {**baik, "plant_floor": pf[1].upper()}]
			kasus_al["1001 baris"] = [{**baik, "plant_floor": f"Cek {i}"} for i in range(ALOKASI_BARIS + 1)]
			kasus_al["bukan list"] = baik
			kasus_al["baris bukan dict"] = [[pf[1], 77, 1, t2]]
			kasus_al["bukan JSON"] = "bukan-json"
			kasus_al["terlalu besar"] = "[" + " " * ALOKASI_BYTE + "]"
			kasus_al["bersarang"] = "[" * 100_000 + "]" * 100_000
			# a lone surrogate (JSON's \ud800) passes a str check and would fail encoding in the query: a 500
			# that writes the form to Frappe's log (leak hunt Task 11)
			kasus_al["surrogate"] = (
				'[{"plant_floor": "\\ud800", "alokasi_harian": 1, "annealing": 0, "diubah": "' + t2 + '"}]'
			)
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

			# an unexpected error while writing: rolled back, generic 417 with an audit line, never a 500 (whose
			# log line and Error Log would hold the form)
			n_galat = frappe.db.count("Error Log")
			asli_terapkan = globals()["_terapkan_alokasi"]

			def terapkan_rusak(daftar):
				asli_terapkan(daftar)  # writes first, so the rollback is proven too
				raise RuntimeError("rusak")

			globals()["_terapkan_alokasi"] = terapkan_rusak  # the WSGI app runs in this process
			try:
				code, _, body = dorong([baik])
			finally:
				globals()["_terapkan_alokasi"] = asli_terapkan
			assert code == 417 and "Gagal memproses" in body and id_dari(body), f"{code} {body[:200]}"
			assert "rusak" not in body and "Traceback" not in body, body[:300]
			id_galat_al = id_dari(body)
			assert baca_al() == sesudah, "a failed push left a write behind"
			assert frappe.db.count("Error Log") == n_galat, "the failed push wrote an Error Log"

			# who may call it: GET, a Desk user's token, a Desk user's session, an owner's own session are refused
			code, _, body = dorong([baik], metode="GET")
			assert code in (403, 405), f"alokasi by GET: {code} {body[:200]}"
			code, _, body = dorong([baik], token=token_desk)
			assert code == 403, f"a Desk user's token on alokasi: {code} {body[:200]}"
			code, _, body = dorong([baik], client=d, token="x", Authorization=None)
			assert code == 403, f"a Desk session on alokasi: {code} {body[:200]}"
			company = frappe.db.get_value("Plant Floor", pf[1], "company")
			pemilik = frappe.get_doc(
				doctype="User",
				email=AKUN_PEMILIK,
				first_name="Cek Pemilik",
				user_type="System User",
				send_welcome_email=0,
				roles=[{"role": "Pemilik BPT"}],
			).insert(ignore_permissions=True)
			frappe.get_doc(
				doctype="User Permission", user=pemilik.name, allow="Company", for_value=company
			).insert(ignore_permissions=True)
			pw_pemilik = secrets.token_urlsafe(24) + "aA1!"
			update_password(AKUN_PEMILIK, pw_pemilik)
			frappe.db.commit()
			o = Client(app)
			code, _, body = masuk_otp(o, AKUN_PEMILIK, pw_pemilik)
			assert code == 200, f"login of the throwaway owner: {code} {body[:200]}"
			code, data, body = call(f"/api/method/frappe.client.get_list?doctype={quote(al.DT)}", client=o)
			assert code == 200 and data.get("message"), (
				f"the owner reads its own allocation: {code} {body[:200]}"
			)
			code, _, body = dorong([baik], client=o, token="x", Authorization=None)
			assert code == 403, f"an owner's own session on alokasi: {code} {body[:200]}"
			assert baca_al() == sesudah, "a refused caller wrote"
			# and the good row still goes through afterwards
			code, data, body = dorong([baik])
			assert code == 200 and data["message"]["diterima"] == 1, f"{code} {body[:200]}"
			assert baca_al()[dua[1]].alokasi_harian == 77

			# a BPT renamed on the cloud: its Alokasi row kept the old name, the copy's has the new one. Matched by
			# the Plant Floor link, the push lands on the cloud's row (Review Task 11: by name it was tidak_ada)
			frappe.db.set_value(al.DT, dua[1], "plant_floor", None, update_modified=False)
			frappe.get_doc(
				{
					"doctype": al.DT,
					"bpt": AL_NAMA_LAMA,
					"mor": alokasi_asli[dua[1]].get("mor"),
					"plant_floor": pf[1],
				}
			).insert(ignore_permissions=True)
			frappe.db.commit()
			code, data, body = dorong(
				[{**baik, "alokasi_harian": 88, "diubah": str(frappe.utils.now_datetime())}]
			)
			m = data.get("message") or {}
			assert code == 200 and m.get("diterima") == 1 and m.get("tidak_ada") == [], f"{code} {body[:300]}"
			frappe.db.rollback()
			assert frappe.db.get_value(al.DT, AL_NAMA_LAMA, "alokasi_harian") == 88, "the renamed row missed"
			assert frappe.db.get_value(al.DT, dua[1], "alokasi_harian") == 77, "the unlinked row was written"

			# 14. spk: the copy's SPK push with its PDF, the second write path to the cloud (spec 2026-11-15)
			frappe.cache.delete(kunci_rl)
			_cek_spk(
				call,
				lengkap,
				id_dari,
				token=baru,
				token_desk=token_desk,
				desk=d,
				pemilik=o,
				pf_milik=pf[1],
				pf_lain=pf[0],
				reset_batas=lambda: frappe.cache.delete(kunci_rl),
			)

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
		assert any(id_kunci_gerbang in b and '"tolak:0:sid"' in b for b in isi.splitlines()), (
			"a session cookie through the gate was not refused by layer 0"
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
		assert any(
			id_galat_al in b and '"hasil":"galat"' in b and '"sebab":"RuntimeError"' in b and "rusak" not in b
			for b in isi.splitlines()
		), "no galat audit line (class name only) for the failed alokasi push"
		assert gerbang not in isi and "BEGIN CERTIFICATE" not in isi, "the audit log holds a secret or a PEM"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.cache.delete(replikasi.kunci_tolak("bukan-klien", AKUN_DESK))
		frappe.db.delete("User Permission", {"user": AKUN_PEMILIK})
		for u in (AKUN_UJI, AKUN_LAIN, AKUN_DESK, AKUN_TOKEN, AKUN_PEMILIK):
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)
			frappe.db.delete("DefaultValue", {"parent": "__2fa", "defkey": ("like", f"{u}%")})  # OTP secrets
		frappe.db.sql("delete from `tabLog Replikasi`")  # empty before the check (asserted at the top)
		frappe.cache.delete_value(log._KURSOR + AKUN_UJI)
		if not peran_ada and frappe.db.exists("Role", replikasi.PERAN):
			frappe.delete_doc("Role", replikasi.PERAN, force=True, ignore_permissions=True)
		if os.path.exists(keluar):
			os.unlink(keluar)
		frappe.cache.delete(kunci_rl)
		frappe.db.commit()
		# the Alokasi rows the push changed, as they were (modified included), after the users, key and Role are
		# gone: a failure here must not leave a replication user with a live key behind
		from bpt.alokasi import DT as DT_ALOKASI

		_hapus_spk_cek()  # before AL_NAMA_LAMA goes: the check's SPKs link to it
		if frappe.db.exists(DT_ALOKASI, AL_NAMA_LAMA):
			frappe.delete_doc(DT_ALOKASI, AL_NAMA_LAMA, force=True, ignore_permissions=True)
		for n, v in alokasi_asli.items():
			frappe.db.set_value(DT_ALOKASI, n, dict(v), update_modified=False)
		frappe.db.commit()
	return "ok"


def _hapus_spk_cek() -> None:
	"""`_check`'s SPKs (names starting SPK_CEK) and their Files, files on disk included; commits."""
	from bpt import spk

	if not frappe.db.table_exists(spk.DT):
		return
	lama = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True  # past the cloud's and the SPK controller's refusals, whatever the mode
	try:
		for f in frappe.get_all(
			"File",
			or_filters={"file_name": ("like", f"{SPK_CEK}%"), "attached_to_name": ("like", f"{SPK_CEK}%")},
			pluck="name",
		):
			frappe.delete_doc("File", f, force=True, ignore_permissions=True)
		frappe.db.delete(spk.DT, {"name": ("like", f"{SPK_CEK}%")})
		frappe.db.delete("Version", {"ref_doctype": spk.DT, "docname": ("like", f"{SPK_CEK}%")})
		frappe.db.commit()
	finally:
		frappe.flags.bpt_replikasi = lama


def _cek_spk(call, lengkap, id_dari, token, token_desk, desk, pemilik, pf_milik, pf_lain, reset_batas):
	"""`_check` section 14 (inside its faked mode sumber, with its replication token and clients): the `spk`
	endpoint. Validation, every answer, replay, late push, sidik mismatch, the file part's rules and cap, the
	generic 417 on an unexpected error, who may call it, the owner's download decision and the audit log."""
	import glob
	import io

	import frappe.app
	from werkzeug.test import Client

	from bpt import spk as spk_mod

	DT = spk_mod.DT
	app, site = frappe.app.application, frappe.local.site
	url = "/api/method/bpt.replikasi.sumber.spk"
	A, B, C, X = (f"{SPK_CEK}{i:02d}" for i in (1, 2, 3, 4))
	for n in (A, B, C, X):
		assert not frappe.db.exists(DT, n), f"{n} exists: remove it first (sumber._hapus_spk_cek)"
	penanda = "penanda-pdf-" + secrets.token_hex(8)  # inside every test PDF: never in a log

	def pdf(tanda: str) -> bytes:  # a real PDF (Frappe parses an uploaded .pdf), ASCII so `call` reads it as text
		return spk_mod.pdf_contoh(f"{penanda} {tanda}")

	def sha(isi: bytes) -> str:
		return hashlib.sha256(isi).hexdigest()

	pdf_a, pdf_b, pdf_c = pdf("a"), pdf("b"), pdf("c")
	sekarang = frappe.utils.now_datetime()
	t1 = str(sekarang - timedelta(minutes=2))

	def baris(nama, pf, isi, **ganti):
		return {
			"name": nama,
			"plant_floor": pf,
			"sidik": sha(isi),
			"diubah": t1,
			"nomor": f"Nomor {nama}",
			"tanggal": "2026-11-01",
			"berlaku_dari": "2026-11-01",
			"berlaku_sampai": "2027-10-31",
			"keterangan": "Cek\nbaris dua",
			"dibatalkan": 0,
			"alasan_batal": "",
			**ganti,
		}

	ra, rb, rc = baris(A, pf_milik, pdf_a), baris(B, pf_lain, pdf_b), baris(C, pf_milik, pdf_c)

	def kirim(isi, berkas=None, untuk=None, tok=token, client=None, nama_berkas="berkas", **ekstra):
		"""A multipart POST like `salinan.Klien.spk` sends; (status, message dict, body)."""
		replikasi.reset_tolak()
		data = {"versi": "1", "baris": isi if isinstance(isi, str) else frappe.as_json(isi)}
		if untuk is not None:
			data["berkas_untuk"] = untuk
		if berkas is not None:
			data[nama_berkas] = (
				[(io.BytesIO(x), "spk.pdf", "application/pdf") for x in berkas]
				if isinstance(berkas, list)
				else (io.BytesIO(berkas), "spk.pdf", "application/pdf")
			)
		data.update(ekstra)
		data = {k: v for k, v in data.items() if v is not None}
		resp = (client or Client(app)).open(
			url,
			method="POST",
			headers=lengkap(tok) if tok else {},
			data=data,
			content_type="multipart/form-data",
			base_url=f"http://{site}/",
		)
		body = resp.get_data(as_text=True)
		frappe.set_user("Administrator")  # the WSGI call re-inits frappe.local
		try:
			m = frappe.parse_json(body).get("message")
		except Exception:
			m = None
		return resp.status_code, m if isinstance(m, dict) else {}, body

	def baca(n):
		frappe.db.rollback()  # a fresh snapshot: the request committed on its own connection
		return frappe.db.get_value(
			DT,
			n,
			[
				"alokasi",
				"plant_floor",
				"mor",
				"sidik",
				"berkas",
				"diubah_salinan",
				*spk_mod.KIRIM,
			],
			as_dict=True,
		)

	def ok(isi, harap, **kw):
		code, m, body = kirim(isi, **kw)
		assert code == 200 and m.get("hasil") == harap and m.get("versi") == VERSI and m.get("id"), (
			f"spk {harap}: {code} {body[:300]}"
		)
		return m

	def tolak(apa, isi, teks="Parameter tidak valid", **kw):
		code, _, body = kirim(isi, **kw)
		assert code == 417 and teks in body and id_dari(body), f"spk {apa}: {code} {body[:200]}"
		assert penanda not in body and "Traceback" not in body, f"spk {apa}: {body[:300]}"
		return id_dari(body)

	# 1. new rows without their file: perlu_berkas, nothing written
	ok([ra, rb], {A: "perlu_berkas", B: "perlu_berkas"})
	assert baca(A) is None and baca(B) is None, "a row without its file was inserted"

	# 2. with A's file: A inserted under the copy's name with a private File attached; B still waits
	id_ok = ok([ra, rb], {A: "baru", B: "perlu_berkas"}, berkas=pdf_a, untuk=A)["id"]
	a = baca(A)
	assert a and a.sidik == ra["sidik"] and a.plant_floor == pf_milik and a.nomor == ra["nomor"], a
	assert a.diubah_salinan == frappe.utils.get_datetime(t1) and a.keterangan == ra["keterangan"], a
	assert a.mor == frappe.db.get_value("Alokasi Tabung", a.alokasi, "mor"), "mor not fetched from its BPT"
	assert a.berkas and a.berkas.startswith("/private/files/"), a.berkas
	# never the guessable /private/files/<name>.pdf: a random part after the name
	assert re.fullmatch(rf"/private/files/{A}-[0-9a-z]{{12}}(?:[-_.]?\w+)?\.pdf", a.berkas), a.berkas
	f = frappe.get_all(
		"File",
		filters={"attached_to_doctype": DT, "attached_to_name": A},
		fields=["name", "file_url", "is_private", "attached_to_field"],
	)
	assert len(f) == 1 and f[0].file_url == a.berkas and f[0].is_private == 1, f
	assert f[0].attached_to_field == "berkas", f
	disimpan = frappe.get_doc("File", f[0].name).get_content()  # Frappe decodes what decodes as text
	assert (disimpan.encode() if isinstance(disimpan, str) else disimpan) == pdf_a, "the stored file differs"

	# 3. B's file: B inserted; A (same diubah) is a replay
	ok([ra, rb], {A: "lewat", B: "baru"}, berkas=pdf_b, untuk=B)
	assert baca(B).sidik == rb["sidik"]
	# a replay of the file call after a lost answer: skipped, no second File
	ok([rb], {B: "lewat"}, berkas=pdf_b, untuk=B)
	assert frappe.db.count("File", {"attached_to_doctype": DT, "attached_to_name": B}) == 1

	# 4. newer metadata (cancelled with a reason): diubah; a late push afterwards: lewat, nothing goes back
	t2 = str(sekarang - timedelta(minutes=1))
	baru_a = {**ra, "diubah": t2, "nomor": "Nomor Baru", "dibatalkan": 1, "alasan_batal": "Diganti SPK lain"}
	ok([baru_a], {A: "diubah"})
	a = baca(A)
	assert (a.nomor, a.dibatalkan, a.alasan_batal) == ("Nomor Baru", 1, "Diganti SPK lain"), a
	assert a.diubah_salinan == frappe.utils.get_datetime(t2), a.diubah_salinan
	ok([{**ra, "nomor": "Nomor Lama"}], {A: "lewat"})
	assert baca(A) == a, "a late push changed the SPK"

	# 5. a BPT the cloud has no Alokasi row for: tidak_ada, even with its file
	rx = baris(X, "BPT Tidak Ada Cek", pdf_c)
	ok([rx], {X: "tidak_ada"}, berkas=pdf_c, untuk=X)
	assert baca(X) is None

	# 6. an SPK already here with another file: that row answered tolak and left as it was, the call goes on
	# (a call-level 417 would block every later push of the copy)
	sidik_lain = [{**rc, "diubah": t2}, {**ra, "sidik": sha(pdf_b), "diubah": str(sekarang)}]
	ok(sidik_lain, {C: "perlu_berkas", A: "tolak"})
	assert baca(A) == a and baca(C) is None, "a refused row was written"

	# 7. the file part's rules: 417, nothing inserted
	besar = b"%PDF-" + b"0" * spk_mod.BERKAS_MAKS
	for apa, isi, kw in (
		("berkas lain", [rc], {"berkas": pdf_a, "untuk": C}),
		("bukan PDF", [{**rc, "sidik": sha(b"bukan pdf")}], {"berkas": b"bukan pdf", "untuk": C}),
		("kosong", [{**rc, "sidik": sha(b"")}], {"berkas": b"", "untuk": C}),
		("di atas batas", [{**rc, "sidik": sha(besar)}], {"berkas": besar, "untuk": C}),
		("untuk baris lain", [rc], {"berkas": pdf_c, "untuk": X}),
		("untuk tanpa berkas", [rc], {"untuk": C}),
		("berkas tanpa untuk", [rc], {"berkas": pdf_c}),
		("dua berkas", [rc], {"berkas": [pdf_c, pdf_c], "untuk": C}),
		("nama part lain", [rc], {"berkas": pdf_c, "untuk": C, "nama_berkas": "lampiran"}),
	):
		tolak(apa, isi, **kw)
	assert baca(C) is None, "a refused file was inserted"
	reset_batas()

	# 8. one bad row refuses the call
	buruk = {
		"name pola": {"name": "SPK-26-00001"},
		"name kecil": {"name": "spk-2099-99903"},
		"name lain": {"name": "RTB-0000001"},
		"plant_floor kosong": {"plant_floor": ""},
		"plant_floor kontrol": {"plant_floor": pf_milik + "\n"},
		"sidik besar": {"sidik": rc["sidik"].upper()},
		"sidik pendek": {"sidik": "ab"},
		"diubah satu jam di depan": {"diubah": str(sekarang + timedelta(hours=1))},
		"diubah bentuk lain": {"diubah": sekarang.isoformat()},
		"tanggal minggu ISO": {"tanggal": "2026-W46-1"},
		"tanggal salah": {"tanggal": "2026-13-01"},
		"tanggal angka": {"tanggal": 20261101},
		"periode terbalik": {"berlaku_dari": "2027-11-01"},
		"nomor kosong": {"nomor": " "},
		"nomor baris baru": {"nomor": "A\nB"},
		"nomor panjang": {"nomor": "x" * (spk_mod.NOMOR_MAKS + 1)},
		"nomor HTML": {"nomor": "<b>1</b>"},
		"keterangan HTML": {"keterangan": "<img src=x onerror=alert(1)>"},
		"keterangan panjang": {"keterangan": "x" * (spk_mod.TEKS_MAKS + 1)},
		"keterangan null": {"keterangan": None},
		"keterangan kontrol": {"keterangan": "a\x01"},
		"dibatalkan bool": {"dibatalkan": True},
		"dibatalkan string": {"dibatalkan": "1"},
		"dibatalkan 2": {"dibatalkan": 2},
		"batal tanpa alasan": {"dibatalkan": 1, "alasan_batal": " "},
	}
	kasus = {n: [{**rc, **g}] for n, g in buruk.items()}
	kasus["kunci lebih"] = [{**rc, "berkas": "/private/files/x.pdf"}]
	kasus["kunci kurang"] = [{k: v for k, v in rc.items() if k != "sidik"}]
	kasus["nama ganda"] = [rc, rc]
	kasus["terlalu banyak"] = [{**rc, "name": f"SPK-2099-{i:05d}"} for i in range(SPK_BARIS + 1)]
	kasus["bukan list"] = rc
	kasus["bukan JSON"] = "bukan-json"
	kasus["terlalu besar"] = "[" + " " * SPK_BYTE + "]"
	kasus["bersarang"] = "[" * 100_000 + "]" * 100_000
	kasus["surrogate"] = frappe.as_json([rc]).replace(pf_milik, "\\ud800", 1)
	for i, (apa, isi) in enumerate(kasus.items()):
		if i % 10 == 0:
			reset_batas()
		tolak(apa, isi)
	tolak("versi 2", [rc], versi="2")
	tolak("tanpa baris", None, baris=None)
	assert baca(C) is None
	reset_batas()

	# 9. an unexpected error while writing: rolled back (the insert too), generic 417, never a 500
	n_galat = frappe.db.count("Error Log")
	asli = globals()["_terapkan_spk"]

	def rusak(*a, **kw):
		asli(*a, **kw)  # writes first, so the rollback is proven too
		raise RuntimeError("rusak")

	globals()["_terapkan_spk"] = rusak
	try:
		id_galat = tolak("galat", [rc], teks="Gagal memproses", berkas=pdf_c, untuk=C)
	finally:
		globals()["_terapkan_spk"] = asli
	assert baca(C) is None, "a failed push left its insert behind"
	assert frappe.db.count("Error Log") == n_galat, "the failed push wrote an Error Log"

	# 10. who may call it: GET, a Desk user's token or session, an owner's own session
	code, _, body = call(f"{url}?versi=1&baris=%5B%5D", headers=lengkap(token))
	assert code in (403, 405), f"spk by GET: {code} {body[:200]}"
	for apa, kw in (
		("a Desk user's token", {"tok": token_desk}),
		("a Desk session", {"tok": None, "client": desk}),
		("an owner's own session", {"tok": None, "client": pemilik}),
	):
		code, _, body = kirim([rc], berkas=pdf_c, untuk=C, **kw)
		assert code == 403, f"{apa} on spk: {code} {body[:200]}"
	assert baca(C) is None, "a refused caller wrote"
	reset_batas()

	# 11. the file is private: the owner downloads its own BPT's SPK, not another BPT's; Guest nothing
	b = baca(B)
	code, _, body = call(baca(A).berkas, client=pemilik)
	assert code == 200 and f"{penanda} a" in body, f"the owner's own SPK file: {code} {body[:200]}"
	code, _, body = call(b.berkas, client=pemilik)
	assert code == 403 and penanda not in body, f"the owner read another BPT's SPK file: {code} {body[:200]}"
	code, _, body = call(b.berkas)
	assert code in (403, 404) and penanda not in body, f"Guest read an SPK file: {code} {body[:200]}"

	# 12. the audit log: the ok line with counts, the galat line with the class name only, never the PDF
	isi = "".join(open(p).read() for p in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")))
	assert any(
		id_ok in x and '"hasil":"ok"' in x and '"metode":"spk"' in x and '"baru":1' in x and '"berkas":1' in x
		for x in isi.splitlines()
	), "no ok audit line with counts for the spk push"
	assert any(
		id_galat in x and '"hasil":"galat"' in x and '"sebab":"RuntimeError"' in x for x in isi.splitlines()
	), "no galat audit line (class name only) for the failed spk push"
	assert penanda not in isi and "Nomor Baru" not in isi, "the audit log holds a PDF or a form value"
