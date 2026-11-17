"""BPT machine ingestion: a BPT's own machine posts retest results to the cloud (`bpt.mesin.kirim`).

This module holds the constants, the machine accounts (`buat_mesin`, bench only) and the endpoint; the token gate
that keeps a machine's key on this one method is `replikasi.auth._saring_mesin`. The machine is a Website User with
the single role `PERAN`, no Desk and no DocType permission; its BPT is `User.bpt_mesin_bpt`, never anything the
machine sends. `Retest Tabung.id_mesin` is the idempotency key, so a resent batch never enters twice.
"""

import hashlib
import ipaddress
import json
import logging
import math
import os
import re
import secrets
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

import frappe

from bpt import replikasi, utils

PERAN = "Mesin BPT"  # the machine account's only role (Website User, no Desk, no DocType permission)
METODE = ("bpt.mesin.kirim",)  # the only method a machine account may call
VERSI = 1  # wire version of a batch
BATAS_RETEST = 200  # retests per batch
BATAS_PANGGIL_MESIN = 60  # calls per 60 s per account (site config `bpt_mesin_batas_panggil`)
BATAS_HARIAN = (
	4000  # retests stored from machines per BPT and day (`bpt_mesin_batas_harian`); under cocok.DAFTAR_MAKS
)


def pengguna_mesin(user: str) -> bool:
	"""True for a machine account. Administrator has every role, so it is never one (same as replikasi)."""
	if not user or user in ("Administrator", "Guest"):
		return False
	return PERAN in frappe.get_roles(user)


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: create the role Mesin BPT (no Desk). Idempotent; never grants a permission."""
	if not frappe.db.exists("Role", PERAN):
		frappe.get_doc({"doctype": "Role", "role_name": PERAN, "desk_access": 0}).insert(
			ignore_permissions=True
		)
	# the daily caps count a BPT's machine retests by insertion day and by claimed day: composite indexes keep both
	# counts to that BPT's rows (without them one scans a day's rows or the whole table's tail), idempotent
	for kolom, nama in INDEKS.items():
		frappe.db.add_index("Retest Tabung", ["plant_floor", kolom], nama)


INDEKS = {
	"creation": "bpt_mesin_pf_creation",
	"tanggal": "bpt_mesin_pf_tanggal",
}  # column -> index on (plant_floor, column)
DOMAIN = "mesin.invalid"  # a machine's e-mail domain: reserved, never delivered
PANJANG_SLUG = 32  # cap on each slug of the e-mail
ID_MESIN_MAKS = 64  # a machine's own id per retest
# the idempotency key `<email>:<id_mesin>` lives in Retest Tabung.id_mesin (Data 140)
EMAIL_MAKS = 140 - 1 - ID_MESIN_MAKS
MODE_MESIN = ("tunggal", "sumber")  # where machine accounts exist and work; the copy refuses them
TEKS_CLOUD = "Di cloud pakai Tambah PC di halaman Bengkel."  # the bench's key-only `buat_mesin` is refused there


def _slug(teks) -> str:
	"""Lowercase [a-z0-9-], runs of anything else as one "-", trimmed, cut to PANJANG_SLUG."""
	if not isinstance(teks, str):
		return ""
	return re.sub(r"[^a-z0-9]+", "-", teks.lower()).strip("-")[:PANJANG_SLUG].strip("-")


def _email(kode: str, nama: str, awalan: str = "mesin") -> str:
	return f"{awalan}-{_slug(kode)}-{_slug(nama)}@{DOMAIN}"


def buat_mesin(plant_floor: str, nama: str, keluar: str, ip: str | None = None) -> str:
	"""Create or rotate a machine account (bench only, never whitelisted): a Website User whose only role is `PERAN`,
	no password, its BPT in `bpt_mesin_bpt`, a fresh API key and secret (the old key stops working, every session
	ends) written as `key:secret` to `keluar`, 0600 from the start. Pattern: `replikasi.sumber.buat_klien`.
	`bench --site <site> execute bpt.mesin.buat_mesin --kwargs "{'plant_floor': ..., 'nama': ..., 'keluar': ...}"`
	`ip` (CIDR, optional) is only checked and echoed: our team puts it in site config `bpt_mesin_ip`.
	The account itself is `siapkan_mesin`'s (shared with the Bengkel Baru screen); here only the choice create or
	rotate (by whether the e-mail exists), the key file and the commit.
	Not on the cloud: a PC there is added on the Bengkel page and activated with a one-time code (`perangkat.tambah`,
	Phase 2), never a key file (the refusal is here, not in `_alamat`, which `aktivasi` reaches through
	`siapkan_mesin`)."""
	if replikasi.mode() == "sumber":
		frappe.throw(TEKS_CLOUD, frappe.ValidationError)
	_, email = _alamat(plant_floor, nama)
	if ip is not None:
		try:
			ip = str(ipaddress.ip_network(str(ip).strip(), strict=False))
		except ValueError:
			frappe.throw("ip harus berupa alamat atau CIDR.", frappe.ValidationError)
	email, key, secret = siapkan_mesin(plant_floor, nama, rotasi=bool(frappe.db.exists("User", email)))
	# the key file before the commit: a bad path leaves the old account (and its key) untouched. 0600 from the
	# start, and never through a symlink someone left at that path
	try:
		fd = os.open(keluar, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
		with os.fdopen(fd, "w") as f:
			os.fchmod(f.fileno(), 0o600)
			f.write(f"{key}:{secret}\n")
	except Exception:
		frappe.db.rollback()
		raise
	frappe.db.commit()
	pesan = f"Kunci {email} ditulis ke {keluar}. Aktifkan endpoint dengan site config bpt_mesin = 1."
	if ip:
		pesan += f' Daftar IP: tambahkan ke site config bpt_mesin_ip: {{"{email}": ["{ip}"]}}'
	return pesan


def _alamat(plant_floor: str, nama: str, awalan: str = "mesin") -> tuple[str, str]:
	"""The mode, the BPT's code and the name checked; returns (kode, e-mail). The length is checked by the caller,
	after `ip` in `buat_mesin` (the order its refusals always had)."""
	if replikasi.mode() not in MODE_MESIN:
		frappe.throw("buat_mesin hanya untuk bpt_mode tunggal atau sumber.", frappe.ValidationError)
	kode, jenis = (
		isinstance(plant_floor, str) and frappe.db.get_value("Plant Floor", plant_floor, ["bpt_kode", "bpt_jenis"])
	) or (None, None)
	if not kode or not _slug(kode):
		frappe.throw("Plant Floor tidak ada atau belum punya Kode BPT.", frappe.ValidationError)
	if jenis == "SPBE":  # a machine posts retests: an SPBE has none (Jesse 2026-10-30)
		frappe.throw("Mesin hanya untuk BPT, bukan SPBE.", frappe.ValidationError)
	if not _slug(nama):
		frappe.throw("Nama mesin kosong: pakai huruf, angka atau tanda minus.", frappe.ValidationError)
	return kode, _email(kode, nama, awalan)


def siapkan_mesin(plant_floor: str, nama: str, rotasi: bool, peran: str = PERAN) -> tuple[str, str, str]:
	"""Create (`rotasi` False) or rotate (`rotasi` True) a machine account and return (email, key, secret). No file
	and no commit: the caller owns both (`buat_mesin` writes the key file; the Bengkel Baru screen shows the key
	once, Abel 2026-11-06). Never whitelisted. Create refuses an existing e-mail, so a name already used at that
	BPT never rotates by accident (the old key keeps working); rotate refuses a missing one, and an existing user
	whose roles are not exactly {Mesin BPT} or whose BPT differs (never take over a real account). A rotation
	deletes any password and ends every session, so the old key dies with the new one saved.
	`peran` is the account's one role: `PERAN` (e-mail `mesin-...`) or a PC SPBE's `perangkat.PERAN_SPBE` (`spbe-...`,
	integrasi-lokasi Phase 2); any other role is refused."""
	from bpt import perangkat

	awalan = {PERAN: "mesin", perangkat.PERAN_SPBE: "spbe"}.get(peran)
	if not awalan:
		frappe.throw("Peran akun mesin tidak dikenal.", frappe.ValidationError)
	kode, email = _alamat(plant_floor, nama, awalan)
	label = "Mesin" if peran == PERAN else "PC SPBE"
	return _buat_akun(email, f"{label} {kode} {_slug(nama)}", peran, rotasi, plant_floor)


def _buat_akun(
	email: str, nama_depan: str, peran: str, rotasi: bool, plant_floor: str | None
) -> tuple[str, str, str]:
	"""The user-making part shared by `siapkan_mesin` and `perangkat.siapkan_spbe` (a PC SPBE has no Plant Floor:
	`plant_floor` None leaves `bpt_mesin_bpt` empty). Same rules as `siapkan_mesin`'s docstring; no file, no commit."""
	from frappe.sessions import clear_sessions
	from frappe.utils.password import delete_all_passwords_for

	if len(email) > EMAIL_MAKS:
		frappe.throw(f"Email mesin lebih dari {EMAIL_MAKS} karakter: pendekkan nama.", frappe.ValidationError)
	ada = frappe.db.exists("User", email)
	if ada and not rotasi:
		frappe.throw(f"{email} sudah ada. Pakai 'Ganti kunci'.", frappe.ValidationError)
	if not ada and rotasi:
		frappe.throw(f"{email} belum ada: buat mesinnya dulu.", frappe.ValidationError)
	if ada:
		from bpt.replikasi import akun

		# rotating would strip other roles or move a machine to another BPT: never take over a real account
		if (
			akun.peran_user(email) != {peran}
			or (frappe.db.get_value("User", email, "bpt_mesin_bpt") or None) != (plant_floor or None)
		):
			frappe.throw(f"{email} sudah dipakai akun lain, pilih nama mesin lain.", frappe.ValidationError)
		user = frappe.get_doc("User", email)
	else:
		user = frappe.new_doc("User")
		user.update({"email": email, "first_name": nama_depan, "send_welcome_email": 0})
	user.user_type = "Website User"
	user.enabled = 1
	user.set("roles", [{"role": peran}])
	user.bpt_mesin_bpt = plant_floor
	user.api_key = secrets.token_hex(16)
	user.api_secret = secrets.token_hex(32)
	user.flags.no_welcome_mail = True
	if not user.is_new():
		delete_all_passwords_for("User", email)  # no password, ever (the new secret is saved below)
	user.save(ignore_permissions=True)
	key, secret = user.api_key, user.get_password("api_secret")
	clear_sessions(user=email, force=True)
	return email, key, secret


def _kunci_batas(user: str) -> str:
	return frappe.cache.make_key(f"bpt_mesin_batas:{user}")


def _jaga_mesin() -> frappe._dict:
	"""First in `kirim`: the caller is a machine account, under its rate limit, the mode is tunggal or sumber,
	`bpt_mesin = 1`, and its BPT exists and is not deactivated (`Plant Floor.bpt_nonaktif`); in mode sumber also the
	device check (`perangkat.jaga("Mesin")`, right after the mode). The token gate (`auth._saring_mesin`) has already checked the header, the
	method and the IP list. The reason goes to the audit log only, the caller sees `Ditolak. ID <id>`."""
	user = frappe.session.user
	info = {"user": user, "path": replikasi.jalur()}
	if not pengguna_mesin(user):
		# any signed-in user can loop this: one audit line per user per minute (sumber._tolak_bukan_klien)
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("bukan-mesin", user, hasil="tolak:mesin:bukan-mesin", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)
	# the per-account limit before anything else (sumber._jaga's pattern): count first, then give the window, so a
	# key never lives without a TTL; a refusal over the limit logs once a minute, not once per call
	# a positive int, or its digits as a string (`bench set-config` without --parse); a bool, a float or
	# anything else fails closed
	batas = replikasi.konfig("bpt_mesin_batas_panggil", BATAS_PANGGIL_MESIN)
	if type(batas) is str and batas.isascii() and batas.isdigit():
		batas = int(batas)
	if type(batas) is not int or batas < 1:
		replikasi.tolak_terbatas("mesin:batas-config", **info)
	kunci = _kunci_batas(user)
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA_BATAS)
	if n > batas:
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("mesin-batas", user, hasil="tolak:mesin:batas", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)
	if replikasi.mode() not in MODE_MESIN:
		replikasi.tolak_terbatas("mesin:mode", **info)
	if replikasi.mode() == "sumber":
		from bpt import perangkat

		# on the cloud a machine is a site PC (contract 1.4 step 3): its row, Aktif, kind Mesin, its certificate;
		# a key-only machine account has no row and is refused (Task 2.2c retired them there)
		perangkat.jaga("Mesin")
	if replikasi.konfig("bpt_mesin") not in (1, "1"):  # `bench set-config` stores "1" without --parse
		replikasi.tolak_terbatas("mesin:mati", **info)
	pf = frappe.db.get_value("User", user, "bpt_mesin_bpt")
	if not pf or not frappe.db.exists("Plant Floor", pf):
		replikasi.tolak_terbatas("mesin:bpt", **info)
	# a deactivated bengkel (Bengkel Baru, Abel 2026-11-06): its machines stop at once, a still-valid key included
	if frappe.db.get_value("Plant Floor", pf, "bpt_nonaktif"):
		replikasi.tolak_terbatas("mesin:nonaktif", **info)
	harian = batas_harian()
	if harian is None:
		replikasi.tolak_terbatas("mesin:harian-config", **info)
	return frappe._dict(user=user, plant_floor=pf, id=secrets.token_hex(8), harian=harian, tabung_baru=0)


def batas_harian() -> int | None:
	"""The daily cap per BPT (site config `bpt_mesin_batas_harian`, default BATAS_HARIAN): a positive int or its
	digits as a string, at most DAFTAR_MAKS minus 1000 of headroom (the copy's reconciliation refuses a BPT-day over
	DAFTAR_MAKS rows). None for anything else, which the callers refuse (fail closed). Shared with mesin_demo."""
	from bpt.replikasi import cocok

	harian = replikasi.konfig("bpt_mesin_batas_harian", BATAS_HARIAN)
	if type(harian) is str and harian.isascii() and harian.isdigit():
		harian = int(harian)
	if type(harian) is not int or not 1 <= harian <= cocok.DAFTAR_MAKS - 1000:
		return None
	return harian


# The batch (spec §6.7, versi 1). Every value is checked by type and range before anything is written; a retest
# that fails is answered `tolak` with a short code, never the value or an exception's text.
JENDELA_BATAS = 60  # seconds of the per-account limit's window
BODY_MAKS = 1_000_000  # bytes of one request (nginx's mesin block caps it too, P4)
# steps of the longest station layout (setup.TATA: CMG's 22, setup._check_seed asserts it); a retest's steps are
# checked against its own BPT's layout (`_tata`): a step's number is that layout's station (Jesse 2026-10-29)
JEJAK_MAKS = 22
TEKS_MAKS = 140
HARI_MUNDUR = 30  # waktu_baca at most this many days old (`waktu_baca-rentang`, permanent) ...
MENIT_MAJU = 5  # ... and at most this many minutes ahead of the cloud's clock (`waktu-depan`, temporary)
# The temporary per-item codes (contract 7.1): the retest is fine, a resend later may pass. The site PC's agent
# mirrors this tuple and keeps such a retest queued instead of quarantining it.
SEMENTARA = ("batas-harian", "bentrok", "waktu-depan")
KELAS = ("R1", "R2", "R3", "R4")
STATUS_JEJAK = ("Lulus", "Gagal")
POLA_ID = re.compile(r"[A-Za-z0-9._:-]{1,64}", re.ASCII)  # fullmatch
POLA_KODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)  # a cylinder's code is its record name
POLA_JAM = re.compile(r"([01]\d|2[0-3]):[0-5]\d:[0-5]\d", re.ASCII)
_KONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
DIABAIKAN = ("plant_floor", "bpt")  # the BPT is the account's, never the batch's (Global Constraints)
# derived by RetestTabung.validate (rbs.py) or by kirim itself: a machine sending one is told so
TURUNAN = (
	"status",
	"alasan_afkir",
	"jumlah_plat",
	"berat_akhir",
	"jalur_pas",
	"persen_pengembangan",
	"tanggal",
	"retest_ke",
	"source",
)
TURUNAN_JEJAK = ("stasiun", "sumber")  # from the BPT's Workstation and its layout's sources (setup._tata)
# measured values: (kind, low, high); None or a missing key leaves the field empty
UKUR = {
	"gas_dibuang": ("float", 0, 3),
	"bocor_awal": ("cek",),
	"valve_diganti": ("cek",),
	"p1": ("int", 1, 100),
	"p2": ("int", 0, 100),
	"tebal_plat": ("float", 0, 5),
	"berat_aktual": ("float", 3, 7),
	"tebal_cat": ("int", 0, 500),
	"torsi_valve": ("float", 0, 30),
	"kode_stempel": ("teks",),
	"stempel_terbaca": ("cek",),
}
TABUNG = {  # the cylinder's identity: used only when kirim creates it, never written over an existing one
	"kode": ("kode",),
	"kode_pabrikan": ("teks",),
	"no_seri": ("teks",),
	"tahun_pembuatan": ("int", 1970, None),  # None: this year
	"berat_tertulis": ("float", 4, 6),
}
TABUNG_WAJIB = ("kode", "kode_pabrikan", "no_seri")  # Tabung LPG's mandatory fields
KUNCI_RETEST = frozenset(("id_mesin", "waktu_baca", "kelas", "jejak", *TABUNG, *UKUR))  # flat, spec §6.7
KUNCI_JEJAK = frozenset(("langkah", "waktu", "hasil", "status", "bukti"))


class _Tolak(Exception):
	"""One retest refused with a short code (`<field>-tipe`, `<field>-rentang`, ...)."""

	def __init__(self, kode: str):
		super().__init__(kode)
		self.kode = kode


def _nilai(nama: str, x, spek: tuple):
	"""A checked value or None (empty); raises _Tolak. Exact JSON types only: a bool is not a number, a string is
	not a number, 35.0 is not an Int; NaN and infinities are refused."""
	jenis = spek[0]
	if x is None:
		return None
	if jenis in ("int", "float"):
		if type(x) is bool or type(x) not in ((int,) if jenis == "int" else (int, float)):
			raise _Tolak(f"{nama}-tipe")
		if type(x) is float and not math.isfinite(x):
			raise _Tolak(f"{nama}-tipe")
		lo, hi = spek[1], spek[2] if spek[2] is not None else frappe.utils.now_datetime().year
		if not lo <= x <= hi:
			raise _Tolak(f"{nama}-rentang")
		return x if jenis == "int" else float(x) + 0.0  # + 0.0 turns -0.0 into 0.0
	if jenis == "cek":
		if type(x) is bool:
			return int(x)
		if type(x) is not int:
			raise _Tolak(f"{nama}-tipe")
		if x not in (0, 1):
			raise _Tolak(f"{nama}-rentang")
		return x
	if type(x) is not str:
		raise _Tolak(f"{nama}-tipe")
	if jenis == "kode":
		if not POLA_KODE.fullmatch(x):
			raise _Tolak(f"{nama}-rentang")
		return x
	# text: at most 140, no HTML characters (Desk and BPT Live show it), no control characters, valid UTF-8
	if len(x) > TEKS_MAKS or any(c in x for c in utils.NAMA_HTML) or _KONTROL.search(x) or not _utf8(x):
		raise _Tolak(f"{nama}-rentang")
	return x or None


def _utf8(x: str) -> bool:
	try:
		x.encode("utf-8")
	except UnicodeEncodeError:  # a lone surrogate from a JSON "\ud800"
		return False
	return True


def _waktu_baca(x) -> datetime:
	"""ISO 8601 with a time zone, turned into the site's time zone (naive, like every Datetime in Frappe)."""
	from zoneinfo import ZoneInfo

	if x is None:
		raise _Tolak("waktu_baca-wajib")
	if type(x) is not str or len(x) > 40:
		raise _Tolak("waktu_baca-tipe")
	try:
		t = datetime.fromisoformat(x)
	except ValueError:
		raise _Tolak("waktu_baca-tipe") from None
	if t.tzinfo is None:
		raise _Tolak("waktu_baca-tipe")
	try:
		t = t.astimezone(ZoneInfo(frappe.utils.get_system_timezone())).replace(tzinfo=None)
	except OverflowError, ValueError:
		raise _Tolak("waktu_baca-rentang") from None
	sekarang = frappe.utils.now_datetime()
	if t < sekarang - timedelta(days=HARI_MUNDUR):
		raise _Tolak("waktu_baca-rentang")
	if t > sekarang + timedelta(minutes=MENIT_MAJU):
		raise _Tolak("waktu-depan")
	return t


def _tata(plant_floor: str) -> dict:
	"""The BPT's station layout (setup._tata by its code), once per request."""
	from bpt import setup

	simpan = frappe.local.cache.setdefault("bpt_tata", {})
	if plant_floor not in simpan:
		simpan[plant_floor] = setup._tata(frappe.db.get_value("Plant Floor", plant_floor, "bpt_kode"))
	return simpan[plant_floor]


def _jejak(x, maks: int = JEJAK_MAKS) -> list[dict]:
	"""The trail's steps, numbered 1..`maks` (its BPT's station count)."""
	from bpt.replikasi.periksa import POLA_BUKTI

	if x is None:
		return []
	if type(x) is not list:
		raise _Tolak("jejak-tipe")
	if len(x) > maks:
		raise _Tolak("jejak-rentang")
	baris, langkah = [], set()
	for j in x:
		if type(j) is not dict:
			raise _Tolak("jejak-tipe")
		if any(k in TURUNAN_JEJAK for k in j):
			raise _Tolak("field-turunan")
		if not KUNCI_JEJAK.issuperset(j):
			raise _Tolak("field-asing")
		k = _nilai("langkah", j.get("langkah"), ("int", 1, maks))
		if k is None or k in langkah:
			raise _Tolak("langkah-rentang")
		langkah.add(k)
		waktu = j.get("waktu")
		if waktu is not None and type(waktu) is not str:
			raise _Tolak("waktu-tipe")
		if waktu is not None and not POLA_JAM.fullmatch(waktu):
			raise _Tolak("waktu-rentang")
		status = j.get("status")
		if status is not None and status not in STATUS_JEJAK:
			raise _Tolak("status-rentang" if type(status) is str else "status-tipe")
		bukti = j.get("bukti")
		if bukti is not None and (type(bukti) is not str or not re.fullmatch(POLA_BUKTI, bukti, re.ASCII)):
			raise _Tolak("bukti-rentang" if type(bukti) is str else "bukti-tipe")
		baris.append(
			{
				"langkah": k,
				"waktu": waktu,
				"hasil": _nilai("hasil", j.get("hasil"), ("teks",)),
				"status": status or "",
				"bukti": bukti or "",
			}
		)
	return sorted(baris, key=lambda b: b["langkah"])


def _annealing(plant_floor: str) -> bool:
	return bool(frappe.db.get_value("Alokasi Tabung", {"plant_floor": plant_floor}, "annealing"))


def periksa_retest(r: dict, plant_floor: str) -> tuple[dict | None, str | None]:
	"""One retest of a batch: (data ready for `_tulis`, None) or (None, the refusal's code). Writes nothing."""
	try:
		return _periksa(r, plant_floor), None
	except _Tolak as e:
		return None, e.kode


def _periksa(r: dict, plant_floor: str) -> dict:
	if type(r) is not dict:
		raise _Tolak("retest-tipe")
	kunci = [k for k in r if k not in DIABAIKAN]
	if any(k in TURUNAN for k in kunci):
		raise _Tolak("field-turunan")
	# versi 1 knows these keys only; a later version may add some (a seal per retest, spec §6.7 open question)
	if not KUNCI_RETEST.issuperset(kunci):
		raise _Tolak("field-asing")
	id_mesin = r.get("id_mesin")
	if id_mesin is None:
		raise _Tolak("id_mesin-wajib")
	if type(id_mesin) is not str:
		raise _Tolak("id_mesin-tipe")
	if not POLA_ID.fullmatch(id_mesin):
		raise _Tolak("id_mesin-rentang")
	data = {"id_mesin": id_mesin, "waktu_baca": _waktu_baca(r.get("waktu_baca"))}

	kelas = r.get("kelas")
	if kelas is None:
		raise _Tolak("kelas-wajib")
	if type(kelas) is not str:
		raise _Tolak("kelas-tipe")
	if kelas not in KELAS:
		raise _Tolak("kelas-rentang")
	data["kelas"] = kelas

	data["tabung"] = {k: _nilai(k, r.get(k), spek) for k, spek in TABUNG.items()}
	for k in TABUNG_WAJIB:
		if not data["tabung"][k]:
			raise _Tolak(f"{k}-wajib")

	for k, spek in UKUR.items():
		data[k] = _nilai(k, r.get(k), spek)
	# uji tekan readings: both or neither, neither only for R2 (no uji tekan) or a leak (afkir before station 8)
	p1, p2 = data["p1"], data["p2"]
	if (p1 is None) != (p2 is None):
		raise _Tolak("p1-wajib" if p1 is None else "p2-wajib")
	if p1 is None and kelas != "R2" and not data["bocor_awal"]:
		raise _Tolak("p1-wajib")
	if p1 is not None and p2 > p1:
		raise _Tolak("p2-rentang")
	data["jejak"] = _jejak(r.get("jejak"), len(_tata(plant_floor)["stasiun"]))
	if kelas == "R4" and not _annealing(plant_floor):  # R4 needs an annealing zone (rbs.TANPA)
		raise _Tolak("kelas-annealing")
	return data


def _kiriman_sah(versi, retest) -> bool:
	if not ((type(versi) is int and versi == VERSI) or versi == str(VERSI)):
		return False
	if type(retest) is not list or not 1 <= len(retest) <= BATAS_RETEST:
		return False
	if any(type(r) is not dict for r in retest):
		return False
	req = getattr(frappe.local, "request", None)
	if req is not None and (
		(req.content_length or 0) > BODY_MAKS or len(req.get_data(cache=True) or b"") > BODY_MAKS
	):
		return False
	return True


def _cari_kunci(kunci: str, kunci_baca: bool = False) -> str | None:
	"""The retest stored under this idempotency key. `kunci_baca`: a locking read, which sees a row another
	transaction committed after ours began (a plain read in REPEATABLE READ would not). MariaDB compares the key
	case-insensitively; a stored key that differs only in case is another retest (`id_mesin-bentrok`)."""
	sql = "select name, id_mesin from `tabRetest Tabung` where id_mesin = %s"
	baris = frappe.db.sql(sql + (" lock in share mode" if kunci_baca else ""), kunci, as_dict=True)
	if not baris:
		return None
	if baris[0].id_mesin != kunci:
		raise _Tolak("id_mesin-bentrok")
	return baris[0].name


def _stasiun(plant_floor: str) -> dict[int, str]:
	"""Station number -> the name of this BPT's Workstation (the first by name when two share a number)."""
	hasil = {}
	for no, nama in frappe.get_all(
		"Workstation",
		filters={"plant_floor": plant_floor, "bpt_stasiun": ("between", [1, JEJAK_MAKS])},
		fields=["bpt_stasiun", "name"],
		order_by="name desc",
		as_list=True,
	):
		hasil[no] = nama
	return hasil


def _tulis(jaga: frappe._dict, data: dict, kunci: str, stasiun: dict[int, str]) -> tuple[str, bool]:
	"""Insert one retest (and its cylinder when new) through the controller. Runs inside a savepoint. Returns the
	retest's name and whether the cylinder was new. A step is named and sourced by its BPT's layout."""
	tata = _tata(jaga.plant_floor)
	t = data["tabung"]
	# the cylinder row locked first: two retests of one cylinder (two batches at once) take turns, and
	# retest_ke and jumlah_retest are read from the latest committed row
	ada = frappe.db.sql(
		"select name, status, bpt_terakhir, jumlah_retest, do_terakhir from `tabTabung LPG` where name = %s for update",
		t["kode"],
		as_dict=True,
	)
	if ada:
		b = ada[0]
		# fail closed: an existing cylinder is this machine's only when its last BPT is this one, or when it was
		# shipped back into circulation (Beredar: it may come to any BPT). Anything else, an empty bpt_terakhir
		# included, would let a machine take a cylinder out of another BPT's stock and DOs (pengiriman.isi)
		if b.bpt_terakhir != jaga.plant_floor and b.status != "Beredar":
			raise _Tolak("tabung-bpt-lain")
		if b.bpt_terakhir != jaga.plant_floor and b.do_terakhir:
			# the last DO is another company's: Tabung LPG.do_terakhir would make it readable here (Paket Max).
			# A document save, so the change log records it
			tabung = frappe.get_doc("Tabung LPG", b.name, for_update=True)
			tabung.do_terakhir = None
			tabung.save(ignore_permissions=True)
		nama_tabung, ke, baru = b.name, (b.jumlah_retest or 0) + 1, False
	else:
		frappe.get_doc(
			{
				"doctype": "Tabung LPG",
				"tabung_code": t["kode"],
				"kode_pabrikan": t["kode_pabrikan"],
				"no_seri": t["no_seri"],
				"tahun_pembuatan": t["tahun_pembuatan"],
				"berat_tertulis": t["berat_tertulis"],
				"status": "Dalam Retest",
				"bpt_terakhir": jaga.plant_floor,
			}
		).insert(ignore_permissions=True)
		nama_tabung, ke, baru = t["kode"], 1, True
	doc = frappe.get_doc(
		{
			"doctype": "Retest Tabung",
			"tabung": nama_tabung,
			"plant_floor": jaga.plant_floor,
			"waktu_baca": data["waktu_baca"],
			"kelas": data["kelas"],
			"source": "Mesin",
			"retest_ke": ke,
			"id_mesin": kunci,
			"berat_tertulis": t["berat_tertulis"],
			**{k: data[k] for k in UKUR},
			"jejak_proses": [
				{
					**j,
					"stasiun": stasiun.get(j["langkah"]) or tata["stasiun"][j["langkah"] - 1][1],
					"sumber": tata["sumber"][tata["kunci"][j["langkah"]]],
				}
				for j in data["jejak"]
			],
		}
	)
	doc.flags.bpt_mesin = True  # RetestTabung.validate drops an id_mesin that did not come through here
	doc.insert(ignore_permissions=True)
	return doc.name, baru


TRIES = 4  # attempts per retest after a unique clash or a deadlock
KUNCI_TUNGGU = 5  # seconds a batch waits for its BPT's lock before it answers `sibuk`


def nama_kunci(plant_floor: str, db_name: str | None = None) -> str:
	"""The BPT's GET_LOCK name. Lock names are server-wide: the database's name keeps two sites on one MariaDB (the
	dev bench's bpt.localhost and cloud.localhost seed the same Plant Floors) from blocking each other's batches, and a
	hash keeps two long Plant Floor names from merging under MariaDB's 64-character cap (like log._kunci())."""
	db = frappe.conf.db_name if db_name is None else db_name
	return "bpt_mesin:" + hashlib.sha1(f"{db}:{plant_floor}".encode()).hexdigest()[:40]


GALAT_INDEKS = 1176  # MariaDB ER_KEY_DOES_NOT_EXIST: FORCE INDEX on an index a migrate has not made yet


def _kode_galat(e: BaseException) -> str:
	"""The audit's `galat` of an unexpected error: "indeks" for a missing index (MariaDB 1176, between a deploy and
	its migrate), else the exception class name. Never the message."""
	x = e
	while x is not None:
		args = getattr(x, "args", ())
		if args and args[0] == GALAT_INDEKS:
			return "indeks"
		x = x.__cause__
	return type(e).__name__


def _ambil_kunci(nama: str) -> bool:
	"""MariaDB's named lock (GET_LOCK): True when this connection holds it. NULL (an error) counts as not held."""
	return frappe.db.sql("select get_lock(%s, %s)", (nama, KUNCI_TUNGGU))[0][0] == 1


def _lepas_kunci(nama: str) -> None:
	try:
		frappe.db.sql("select release_lock(%s)", nama)
	except Exception:
		pass  # the lock goes with the connection anyway


def _sql_hitung(per_tanggal: bool) -> str:
	"""The cap's count, one statement for `_hitung` and for the EXPLAIN in `_check_kirim` (it must use `INDEKS`)."""
	kolom = "tanggal = %s" if per_tanggal else "creation >= %s"
	return (
		"select count(*) from `tabRetest Tabung` force index ("
		+ INDEKS["tanggal" if per_tanggal else "creation"]
		+ ") where plant_floor = %s and "
		+ kolom
		+ " and ifnull(id_mesin, '') != ''"
	)


def _hitung(jaga: frappe._dict, hari: dict, kunci, tanggal=None) -> int:
	"""Retests from machines already stored for this BPT: inserted today (`tanggal` None: a machine cannot multiply
	the cap by back-dating, `waktu_baca` may be 30 days old) or, for a day it claims, with that `tanggal` (the copy's
	reconciliation partition). Every account of the BPT counts. A plain read: `kirim` committed before it took the
	BPT's named lock, so the snapshot starts after the last batch of this BPT committed. Read once per key per batch
	and kept up to date by `_simpan`."""
	if kunci not in hari:
		v = frappe.utils.today() if tanggal is None else tanggal
		hari[kunci] = frappe.db.sql(_sql_hitung(tanggal is not None), (jaga.plant_floor, v))[0][0]
	return hari[kunci]


def _simpan(jaga: frappe._dict, data: dict, stasiun: dict[int, str], hari: dict) -> dict:
	"""One retest: `sudah` when its key is stored, else insert it in a savepoint. A unique clash (the same batch
	committed by a parallel request between our lookup and our insert, or a new cylinder created at the same
	moment) rolls the savepoint back, then the key is looked up with a locking read: `sudah`, else one retry."""
	hasil = {"id_mesin": data["id_mesin"]}
	kunci = f"{jaga.user}:{data['id_mesin']}"
	if len(kunci) > 140:  # Retest Tabung.id_mesin is Data 140; buat_mesin keeps e-mails short enough (M6)
		return {**hasil, "hasil": "tolak", "alasan": "id_mesin-rentang"}
	try:
		nama = _cari_kunci(kunci)
		if nama:
			return {**hasil, "hasil": "sudah", "nama": nama}
		tanggal = data["waktu_baca"].date()
		# the cap before any write: a flood cannot push one BPT-day partition past the copy's reconciliation limit
		# (cocok.DAFTAR_MAKS) or squat cylinder codes without limit; a resend (`sudah`, above) never counts
		if (
			_hitung(jaga, hari, "masuk") >= jaga.harian
			or _hitung(jaga, hari, tanggal, tanggal) >= jaga.harian
		):
			raise _Tolak("batas-harian")
		for coba in range(1, TRIES + 1):
			sp = f"bpt_mesin_{secrets.token_hex(6)}"
			frappe.db.savepoint(sp)
			try:
				nama, tabung_baru = _tulis(jaga, data, kunci, stasiun)
			except frappe.UniqueValidationError, frappe.DuplicateEntryError:
				frappe.db.rollback(save_point=sp)
				frappe.clear_messages()
				nama = _cari_kunci(kunci, kunci_baca=True)
				if nama:
					return {**hasil, "hasil": "sudah", "nama": nama}
				if coba == TRIES:
					return {**hasil, "hasil": "tolak", "alasan": "bentrok"}
				continue
			except frappe.QueryDeadlockError:
				# InnoDB rolled the whole transaction back: it holds this retest only (everything before it was
				# committed), so the retest alone is tried again; two cylinders landing in one gap of the primary
				# key (a lookup that finds nothing locks the gap) are the usual cause
				frappe.db.rollback()
				frappe.clear_messages()
				if coba == TRIES:
					return {**hasil, "hasil": "tolak", "alasan": "bentrok"}
				time.sleep(0.05 * coba)
				continue
			except _Tolak:
				frappe.db.rollback(save_point=sp)
				raise
			except frappe.ValidationError:
				# Frappe's own checks (a link, a mandatory field): the code only, never its message
				frappe.db.rollback(save_point=sp)
				frappe.clear_messages()
				return {**hasil, "hasil": "tolak", "alasan": "validasi"}
			frappe.db.release_savepoint(sp)
			# Committed per retest: the naming series row (and the cylinder's) a retest locks would otherwise stay
			# locked for the whole batch, and any other Retest Tabung insert on the site (a Desk save of another
			# BPT) would wait for it. The BPT's named lock is not touched by a commit. A batch that dies half way
			# keeps what was stored; the resend answers `sudah` for it.
			frappe.db.commit()
			hari["masuk"] += 1
			hari[tanggal] += 1
			jaga.tabung_baru += tabung_baru
			return {**hasil, "hasil": "baru", "nama": nama}
	except _Tolak as e:
		return {**hasil, "hasil": "tolak", "alasan": e.kode}


def audit(**isi) -> None:
	"""One JSON line per batch in sites/<site>/logs/bpt.mesin.log: counts, user, BPT, ms; never a retest."""
	log = frappe.logger("bpt.mesin", max_size=10_000_000, file_count=10)
	log.setLevel(logging.INFO)
	log.info(json.dumps(isi, separators=(",", ":"), default=str))


@frappe.whitelist(methods=["POST"])
def kirim(versi=None, retest=None, **kwargs):
	"""A BPT machine posts a batch of retests (spec §6.7): `{"versi": 1, "retest": [...]}`, 1..200 retests. Each
	is checked, then stored oldest `waktu_baca` first (so `retest_ke` follows time) at the account's BPT, one
	savepoint each: a refused retest leaves nothing, the others go in. Answer: `{versi, id, hasil}` with one
	`{id_mesin, hasil: baru|sudah|tolak, nama|alasan}` per retest, in the batch's order. The parameters are untyped
	so Frappe's own type check (whose error names the argument) never answers before `_jaga_mesin`."""
	# First, before any query: the batch lives on in the bound arguments only. Frappe's deadlock and timeout paths
	# (database.sql) call log_error, which stores the request's form_dict in Error Log (a deferred insert our
	# rollback cannot undo) and sends it to Sentry when telemetry is on (setup turns it off)
	cmd = (getattr(frappe.local, "form_dict", None) or {}).get("cmd")
	frappe.local.form_dict = frappe._dict(cmd=cmd) if cmd else frappe._dict()
	mulai = time.monotonic()
	jaga = _jaga_mesin()
	if not _kiriman_sah(versi, retest):
		audit(hasil="tolak:parameter", id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor)
		frappe.throw(f"Parameter tidak valid. ID {jaga.id}", frappe.ValidationError)
	kunci, kunci_dipegang = nama_kunci(jaga.plant_floor), False
	hasil = [None] * len(retest)
	try:
		siap, dilihat = [], set()
		for i, r in enumerate(retest):
			data, alasan = periksa_retest(r, jaga.plant_floor)
			if alasan:
				idm = r.get("id_mesin")
				echo = idm if type(idm) is str and POLA_ID.fullmatch(idm) else None
				hasil[i] = {"id_mesin": echo, "hasil": "tolak", "alasan": alasan}
			elif (
				data["id_mesin"].casefold() in dilihat
			):  # the same key twice in one batch (MariaDB folds case)
				hasil[i] = {"id_mesin": data["id_mesin"], "hasil": "tolak", "alasan": "id_mesin-ganda"}
			else:
				dilihat.add(data["id_mesin"].casefold())
				siap.append((data["waktu_baca"], i, data))
		stasiun = _stasiun(jaga.plant_floor) if siap else {}
		hari = {}
		if siap:
			# One batch of a BPT at a time counts the cap and writes. A named lock, not a row lock: it blocks no
			# other writer (a Desk save of the Plant Floor, another BPT's batch, a migrate), and it dies with the
			# connection. Committed first (nothing is written yet), so the counts read what the last batch of this
			# BPT committed; the batch is committed again before the lock is released.
			frappe.db.commit()
			if not _ambil_kunci(kunci):
				kunci_dipegang = False
				replikasi.audit_terbatas(
					"mesin-sibuk",
					jaga.user,
					hasil="sibuk",
					id=jaga.id,
					user=jaga.user,
					plant_floor=jaga.plant_floor,
				)
				frappe.local.response.http_status_code = 503
				return {"versi": VERSI, "id": jaga.id, "kode": "sibuk", "hasil": []}
			kunci_dipegang = True
		for _, i, data in sorted(siap, key=lambda x: (x[0], x[1])):
			hasil[i] = _simpan(jaga, data, stasiun, hari)
		if kunci_dipegang:
			frappe.db.commit()  # before the lock is released: the next batch of this BPT counts these
	except Exception as e:
		# never Frappe's 500 (its error log keeps the request form). The retest in flight is rolled back; the ones
		# before it were committed one by one and stay (a resend answers `sudah` for them): `baru` counts them
		frappe.db.rollback()
		frappe.clear_messages()
		audit(
			hasil="galat",
			id=jaga.id,
			user=jaga.user,
			plant_floor=jaga.plant_floor,
			galat=_kode_galat(e),
			baru=sum(1 for h in hasil if h and h.get("hasil") == "baru"),
		)
		frappe.throw(f"Gagal memproses. ID {jaga.id}", frappe.ValidationError)
	finally:
		if kunci_dipegang:
			_lepas_kunci(kunci)  # also on an error: the named lock must never outlive the batch
	frappe.clear_messages()
	jumlah = {k: sum(h["hasil"] == k for h in hasil) for k in ("baru", "sudah", "tolak")}
	ms = round((time.monotonic() - mulai) * 1000)
	audit(
		hasil="ok",
		id=jaga.id,
		user=jaga.user,
		plant_floor=jaga.plant_floor,
		**jumlah,
		tabung_baru=jaga.tabung_baru,
		ms=ms,
	)
	return {"versi": VERSI, "id": jaga.id, "hasil": hasil}


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.mesin._check`. Part 1 reads only, part 2 rolls back,
	part 3 drives real HTTP through Frappe's WSGI app and commits throwaway machine accounts (tunggal site with an
	empty Log Replikasi only), cleaning them up in `finally`. Returns the row counts before and after."""
	_check_dasar()
	_check_buat()
	return _check_wsgi()


def _check_dasar():
	"""Part 1 (read only, no writes): the groundwork exists."""
	from bpt.replikasi import skema

	f = frappe.get_meta("Retest Tabung").get_field("id_mesin")
	assert f, "Retest Tabung.id_mesin is missing: run bench --site bpt.localhost migrate"
	assert (
		f.unique == 1 and f.read_only == 1 and f.no_copy == 1 and f.fieldtype == "Data" and f.length == 140
	), "id_mesin must be Data 140, unique, read only, no copy"
	assert "id_mesin" in skema.REPLIKA["Retest Tabung"]["tidak"], "id_mesin must not be replicated"
	assert "id_mesin" not in skema.kolom("Retest Tabung"), "id_mesin leaked into kolom()"
	assert frappe.db.exists("Role", PERAN), f"role {PERAN} is missing: run migrate"
	assert not frappe.db.get_value("Role", PERAN, "desk_access"), "the machine role must have no Desk access"
	u = frappe.get_meta("User").get_field("bpt_mesin_bpt")
	assert u and u.fieldtype == "Link" and u.options == "Plant Floor", (
		"User.bpt_mesin_bpt is missing: run migrate"
	)
	assert u.permlevel == 1 and u.read_only == 1, "User.bpt_mesin_bpt must be permlevel 1 and read only"
	# else Frappe fills it on any new User from its creator's Plant Floor permission (an owner's operators, e2e check 10)
	assert u.ignore_user_permissions, "User.bpt_mesin_bpt must ignore User Permissions: run migrate"
	for nama in ("", "Administrator", "Guest"):
		assert pengguna_mesin(nama) is False, f"{nama!r} must not count as a machine"
	assert (METODE, VERSI, BATAS_RETEST, BATAS_PANGGIL_MESIN) == (("bpt.mesin.kirim",), 1, 200, 60)


SITUS_UJI = "SMD"  # the seeded BPT the throwaway machines belong to
NAMA_UJI = "cek-gerbang"  # a throwaway machine (part 3)
NAMA_UJI_2 = "cek-gerbang-2"  # a second machine, for the other-key cases
NAMA_UJI_3 = "cek-gerbang-3"  # a machine of another BPT (parallel batches)
SESI_UJI = "cek-mesin-sesi@contoh.invalid"  # signs in as a plain Website User, then becomes a machine
DESK_UJI = "cek-mesin-desk@contoh.invalid"  # a Desk user with its own API key
GANDA_UJI = "cek-mesin-ganda@contoh.invalid"  # a replication user that also holds Mesin BPT
GERBANG_UJI = "cek-gerbang-mesin-" + "x" * 32  # a test secret for bpt_mesin_gerbang (>= 32 characters)
PEMILIK_DEMO = "pemilik@sumedang.test"
OPERATOR_2 = "operator@mebidangro.test"  # _check_kirim: its BPT is the second machine's, and api.find runs as it  # a real account buat_mesin must never take over


def _lantai_uji() -> str:
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": SITUS_UJI}, "name")
	assert pf, f"no Plant Floor with bpt_kode {SITUS_UJI}: run bpt.setup.seed_demo"
	return pf


def _ditolak_izin(fn) -> bool:
	"""True when fn is refused by the machine gate (PermissionError, the generic text)."""
	try:
		fn()
	except frappe.PermissionError:
		frappe.clear_messages()
		return True
	return False


def _ditolak(fn, teks: str | None = None) -> bool:
	try:
		fn()
	except frappe.ValidationError as e:
		frappe.clear_messages()
		return teks is None or teks in str(e)
	return False


def _check_buat():
	"""Part 2, rolled back: buat_mesin's refusals (every one throws before a write) and the whitelist shape."""
	import bpt.mesin as ini
	from bpt.replikasi import akun, konfig_uji

	pf = _lantai_uji()
	# bench only: never reachable over HTTP; kirim is POST only and never for Guest
	assert buat_mesin not in frappe.whitelisted, "buat_mesin must not be whitelisted"
	assert kirim in frappe.whitelisted and kirim not in frappe.guest_methods, (
		"kirim: whitelisted, not for Guest"
	)
	assert frappe.allowed_http_methods_for_whitelisted_func.get(kirim) == ["POST"], "kirim must be POST only"
	assert PERAN in akun.PERAN_CLOUD, "a machine account must be refused on the copy (akun.PERAN_CLOUD)"
	with konfig_uji(bpt_mode="salinan"):
		assert akun.terlarang([PERAN]) == {PERAN}
	with konfig_uji(bpt_mode="sumbr"):
		assert akun.terlarang([PERAN]) == {PERAN}
	asli = ini._email
	try:
		for m in ("salinan", "Salinan", "sumbr"):
			with konfig_uji(bpt_mode=m):
				assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null")), f"buat_mesin ran in mode {m!r}"
		# the cloud adds PCs with a one-time code on the Bengkel page (Task 2.2c): a key-only machine is refused there
		with konfig_uji(bpt_mode="sumber"):
			assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null"), TEKS_CLOUD), "buat_mesin ran in mode sumber"
		assert _ditolak(lambda: buat_mesin("Tidak Ada BPT Ini", "x", "/dev/null")), "unknown Plant Floor"
		for nama in ("", "   ", "!!!", "<>", None, 5):
			assert _ditolak(lambda nama=nama: buat_mesin(pf, nama, "/dev/null")), f"name {nama!r} passed"
		assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null", ip="bukan-ip")), "a bad CIDR passed"
		assert _email("SMD", "Mesin Timbang #1") == "mesin-smd-mesin-timbang-1@mesin.invalid"
		assert len(_slug("a" * 80)) == 32 and _slug("A--B__c") == "a-b-c"
		# the whole e-mail stays short enough for `<email>:<id_mesin 64>` in a Data 140 column
		assert EMAIL_MAKS == 75
		frappe.db.set_value("Plant Floor", pf, "bpt_kode", "K" * 40, update_modified=False)
		assert _ditolak(lambda: buat_mesin(pf, "n" * 40, "/dev/null"), "lebih dari"), "a long e-mail passed"
		frappe.db.rollback()
		assert len(_email(SITUS_UJI, "n" * 40)) <= EMAIL_MAKS
		# the file-less core (Bengkel Baru's screen): "create" never rotates an existing machine (its key keeps
		# working), "rotate" never creates one; a rotation kills the old key. Rolled back below
		assert siapkan_mesin not in frappe.whitelisted, "siapkan_mesin must not be whitelisted"
		baru = _email(SITUS_UJI, "uji")
		assert not frappe.db.exists("User", baru), f"{baru} exists: delete the leftover test machine"
		assert _ditolak(lambda: siapkan_mesin(pf, "uji", rotasi=True), "belum ada"), "rotasi created a machine"
		assert not frappe.db.exists("User", baru)
		email1, key1, secret1 = siapkan_mesin(pf, "uji", rotasi=False)
		assert email1 == baru and key1 and secret1, (email1, key1)
		assert akun.peran_user(baru) == {PERAN} and frappe.db.get_value("User", baru, "bpt_mesin_bpt") == pf
		assert _ditolak(lambda: siapkan_mesin(pf, "uji", rotasi=False), "sudah ada. Pakai 'Ganti kunci'."), (
			"a second create of the same machine name was not refused"
		)
		assert frappe.db.get_value("User", baru, "api_key") == key1, "a refused create rotated the key"
		email2, key2, secret2 = siapkan_mesin(pf, "uji", rotasi=True)
		assert email2 == baru and key2 != key1 and secret2 != secret1, "a rotation kept the old key"
		assert not frappe.db.get_value("User", {"api_key": key1}, "name"), "the old key still names a user"
		lain_pf = frappe.db.get_value("Plant Floor", {"bpt_kode": ("not in", [SITUS_UJI, ""]), "bpt_jenis": "BPT"}, "name")
		if lain_pf:
			# a rotation through another BPT's code names another e-mail: refused, never moved
			assert _ditolak(lambda: siapkan_mesin(lain_pf, "uji", rotasi=True)), "rotated into another BPT"
		frappe.db.rollback()
		# a real account (an owner) is never turned into a machine
		ini._email = lambda kode, nama, awalan="mesin": PEMILIK_DEMO
		assert frappe.db.exists("User", PEMILIK_DEMO), "run bpt.setup.seed_demo"
		assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null")), "buat_mesin took over an owner account"
		assert PERAN not in frappe.get_roles(PEMILIK_DEMO)
		# so is Administrator's (its email) and any Desk user
		ini._email = lambda kode, nama, awalan="mesin": "admin@example.com"
		if frappe.db.exists("User", "admin@example.com"):
			assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null"))
	finally:
		ini._email = asli
		frappe.db.rollback()


def _check_wsgi():
	"""Part 3: real HTTP through Frappe's WSGI app (like replikasi.auth._check), so the token gate runs where it
	runs in production (validate_auth, after the key set the user). Commits throwaway rows, deletes them in
	`finally`; refuses unless the site is tunggal with an empty Log Replikasi."""
	import os
	import shutil
	import tempfile

	import frappe.app
	from frappe.utils.password import update_password
	from werkzeug.test import Client

	import bpt.mesin as ini
	from bpt import perangkat_gerbang, replikasi
	from bpt.replikasi import konfig_uji

	assert replikasi.mode() == "tunggal" and not frappe.db.count("Log Replikasi"), (
		"part 3 commits: run it only on a tunggal site with an empty Log Replikasi"
	)
	sert = perangkat_gerbang._sertifikat_uji()  # what nginx's device block sends; layer 0 needs a PEM-shaped one
	tabel = ("User", "Has Role", "Retest Tabung")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	pf = _lantai_uji()
	app = frappe.app.application
	site = frappe.local.site
	m = "/api/method/"
	kirim_url = m + "bpt.mesin.kirim"
	terakhir = {"teks": ""}  # the last response body, raw

	def call(
		path,
		method="POST",
		auth=None,
		client=None,
		form=None,
		ip=None,
		gerbang=GERBANG_UJI,  # the secret nginx adds; None sends no header
		sumber_auth=None,
		kuki=None,
		gerbang_replikasi=None,  # the replication gate's secret (sumber.saring_gerbang, layer 0)
		sertifikat=sert,  # X-BPT-Sertifikat (perangkat_gerbang.saring, layer 0); None sends none
		**json_body,
	):
		env = {"HTTP_HOST": site, "HTTP_X_FORWARDED_FOR": "127.0.0.1"}
		if auth:
			env["HTTP_AUTHORIZATION"] = auth
		if sertifikat:
			env["HTTP_X_BPT_SERTIFIKAT"] = sertifikat
		if gerbang_replikasi:
			env["HTTP_X_BPT_GERBANG"] = gerbang_replikasi
		if ip:
			env["HTTP_X_BPT_IP"] = ip
		if gerbang:
			env["HTTP_X_BPT_GERBANG_MESIN"] = gerbang
		if sumber_auth:
			env["HTTP_FRAPPE_AUTHORIZATION_SOURCE"] = sumber_auth
		if kuki:
			env["HTTP_COOKIE"] = f"sid={kuki}"
		kw = {"method": method, "environ_overrides": env}
		if json_body:
			kw["json"] = json_body
		if form:
			kw["data"] = form
		alt = getattr(frappe.local, "db", None)
		resp = (client or Client(app)).open(path, **kw)
		# the request connected anew and, in-process, nothing runs its frappe.destroy; a refused token request's
		# traceback kept the previous connection alive, one per call, past MariaDB's 151 (2026-11-17, Python 3.14)
		if alt is not None and alt is not getattr(frappe.local, "db", None):
			alt.close()
		frappe.set_user("Administrator")
		terakhir["teks"] = resp.get_data(as_text=True)
		try:
			data = frappe.parse_json(terakhir["teks"])
		except Exception:
			data = {}
		return resp.status_code, data if isinstance(data, dict) else {}

	def baris_parameter(user):
		import glob

		isi = "".join(open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.mesin.log*")))
		return [b for b in isi.splitlines() if '"hasil":"tolak:parameter"' in b and f'"user":"{user}"' in b]

	def sampai(code) -> bool:
		"""kirim itself answered: the gate let the call through and the empty batch was refused as a parameter."""
		return code == 417 and "Parameter tidak valid. ID" in terakhir["teks"]

	def baca(path):
		k, s = open(path).read().strip().split(":")
		return k, s

	def baris_audit(user, hasil):
		"""This user's audit lines with this result (the gate's reason is only in the log)."""
		import glob

		isi = "".join(open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")))
		return [b for b in isi.splitlines() if f'"hasil":"{hasil}"' in b and f'"user":"{user}"' in b]

	def alasan(user, hasil, fn):
		"""Run fn; True when it wrote at least one new audit line `hasil` for user."""
		sebelum = set(baris_audit(user, hasil))
		replikasi.reset_tolak()  # the gate's audit lines are throttled per reason and minute
		fn()
		return bool(set(baris_audit(user, hasil)) - sebelum)

	folder = tempfile.mkdtemp(prefix="cek-mesin-")
	f1, f2, f3 = (os.path.join(folder, n) for n in ("satu", "dua", "tiga"))
	lain = frappe.db.get_value("Plant Floor", {"bpt_kode": ("not in", [SITUS_UJI, ""]), "bpt_jenis": "BPT"}, "name")
	assert lain, "a second BPT with a bpt_kode is needed: run bpt.setup.seed_demo"
	email3 = _email(frappe.db.get_value("Plant Floor", lain, "bpt_kode"), NAMA_UJI_3)
	akun_uji = [
		_email(SITUS_UJI, NAMA_UJI),
		_email(SITUS_UJI, NAMA_UJI_2),
		email3,
		SESI_UJI,
		DESK_UJI,
		GANDA_UJI,
	]
	berkas_uji = None
	peran_baru = []  # roles this check created, deleted in `finally`
	frappe.set_user("Administrator")
	try:
		for u in akun_uji:
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)
		frappe.db.commit()

		buat_mesin(pf, NAMA_UJI, f1)
		email = akun_uji[0]
		assert oct(os.stat(f1).st_mode & 0o777) == "0o600", "the key file must be 0600"
		u = frappe.get_doc("User", email)
		assert (
			u.user_type == "Website User" and u.bpt_mesin_bpt == pf and {r.role for r in u.roles} == {PERAN}
		)
		k, s = baca(f1)
		tok = f"token {k}:{s}"

		# off by default: the gate lets the machine reach kirim, kirim's own guard refuses without bpt_mesin
		code, data = call(kirim_url, auth=tok, versi=1, retest=[])
		assert code == 403 and "Ditolak. ID" in str(data), f"kirim with bpt_mesin off: {code} {data}"
		for nilai, boleh in (("1", 417), (0, 403), (2, 403), ("ya", 403)):
			with konfig_uji(bpt_mesin=nilai, bpt_mesin_gerbang=GERBANG_UJI):
				code, _ = call(kirim_url, auth=tok, versi=1, retest=[])
			assert code == boleh, f"bpt_mesin = {nilai!r}: {code}, want {boleh}"
		with konfig_uji(bpt_mesin=1, bpt_mesin_batas_panggil=100_000, bpt_mesin_gerbang=GERBANG_UJI):
			code, data = call(kirim_url, auth=tok, versi=1, retest=[])
			assert sampai(code), f"machine token to kirim: {code} {data}"
			# the JSON body reaches kirim as a list of dicts: a retest refused on its own is a 200 with its code
			code, data = call(kirim_url, auth=tok, versi=1, retest=[{"id_mesin": "cek-1", "status": "Lulus"}])
			hasil = (data.get("message") or {}).get("hasil")
			assert code == 200 and hasil == [
				{"id_mesin": "cek-1", "hasil": "tolak", "alasan": "field-turunan"}
			], f"a JSON batch over HTTP: {code} {terakhir['teks'][:200]}"
			# the per-account limit answers 429 over real HTTP
			frappe.cache.delete(_kunci_batas(email))
			with konfig_uji(bpt_mesin_batas_panggil=1):
				call(kirim_url, auth=tok, versi=1, retest=[])
				code, _ = call(kirim_url, auth=tok, versi=1, retest=[])
				assert code == 429, f"over the per-machine limit: {code}"
			frappe.cache.delete(_kunci_batas(email))
			# the cloud with its real 2FA settings on (role All flagged): a token never meets the OTP (Review
			# Focus 3 of the cloud-accounts plan)
			from bpt.replikasi import akun

			# The token gets past the OTP and the token gate to kirim's own guard, where the cloud's device check refuses
			# this key-only machine (no Perangkat Lokasi row; Task 2.3a): the reason proves which layer answered
			with akun.dua_faktor_uji("sumber"), konfig_uji(bpt_mode="sumber", bpt_mesin_gerbang=GERBANG_UJI):
				assert alasan(
					email,
					"tolak:perangkat:tidak-ada",
					lambda: call(kirim_url, auth=tok, versi=1, retest=[], gerbang=GERBANG_UJI),
				), f"control: kirim in mode sumber with 2FA on: not refused by the device check {terakhir['teks'][:200]}"
			# layer 0 answers these first in production (perangkat_gerbang._check); here the machine gate behind it is
			# tested alone
			with perangkat_gerbang._tanpa_saring():
				# the gate secret is required whenever machines are on, in tunggal and sumber alike and with no
				# opt-out: without it a token would work on any vhost that forwards Authorization
				for modus in ("tunggal", "sumber"):
					with konfig_uji(bpt_mode=modus, bpt_mesin_gerbang=None):
						assert alasan(
							email,
							"tolak:mesin:gerbang-config",
							lambda: call(kirim_url, auth=tok, versi=1, retest=[]),
						), f"mode {modus}, bpt_mesin 1, no bpt_mesin_gerbang: not refused as gerbang-config"
						code, _ = call(kirim_url, auth=tok, versi=1, retest=[])
						assert code == 403, f"mode {modus} without bpt_mesin_gerbang: {code}"
				# a looped refusal writes at most one audit line per user and reason and minute (the replication
				# audit log rotates at 10 MB x 10: a key holder must not flush it), and still refuses every time
				for hasil, kw in (
					("tolak:mesin:metode", {"form": {"cmd": "frappe.client.insert"}}),
					("tolak:mesin:ip-config", {"mode": "x"}),
				):
					replikasi.reset_tolak()
					lama = set(baris_audit(email, hasil))
					mode_uji = kw.pop("mode", None)  # truthy: a malformed bpt_mesin_ip
					for _ in range(5):
						with konfig_uji(**({"bpt_mesin_ip": "bukan-daftar"} if mode_uji else {})):
							code, _ = call(kirim_url, auth=tok, **kw)
						assert code in (401, 403), f"{hasil} loop: {code}"
					baru = set(baris_audit(email, hasil)) - lama
					assert len(baru) == 1, (
						f"{len(baru)} audit lines for 5 looped refusals {hasil}, want exactly 1"
					)
				# a decoy refusal does not hide a different reason of the same key holder in the same minute, and
				# what a window held back is counted in the next line of that reason (`ditahan`)
				replikasi.reset_tolak()
				l_metode, l_gerbang = (
					set(baris_audit(email, h)) for h in ("tolak:mesin:metode", "tolak:mesin:gerbang")
				)
				call(kirim_url, auth=tok, form={"cmd": "frappe.client.insert"})
				for _ in range(4):
					call(kirim_url, auth=tok, versi=1, retest=[], gerbang="salah")
				assert len(set(baris_audit(email, "tolak:mesin:metode")) - l_metode) == 1, (
					"the decoy was not logged"
				)
				assert len(set(baris_audit(email, "tolak:mesin:gerbang")) - l_gerbang) == 1, (
					"a wrong gate secret after a decoy refusal was not logged (or was logged more than once)"
				)
				frappe.cache.delete(replikasi.kunci_tolak("tolak:mesin:gerbang", email))  # the window ends
				call(kirim_url, auth=tok, versi=1, retest=[], gerbang="salah")
				ruas = [
					b
					for b in set(baris_audit(email, "tolak:mesin:gerbang")) - l_gerbang
					if '"ditahan":3' in b
				]
				assert len(ruas) == 1, "the next line did not carry the 3 held-back refusals"
			# the refusals kirim itself makes are throttled too (bpt_mesin off is the normal state of a cloud
			# without machines: an old leaked key must not write a line per call), and each answer stays a 403
			for hasil, config in (
				("tolak:mesin:mati", {"bpt_mesin": 0}),
				("tolak:mesin:batas-config", {"bpt_mesin_batas_panggil": "x"}),
				("tolak:mesin:harian-config", {"bpt_mesin_batas_harian": 99_999}),
			):
				replikasi.reset_tolak()
				lama = set(baris_audit(email, hasil))
				with konfig_uji(**{"bpt_mesin_batas_panggil": 100_000, **config}):
					for _ in range(70):
						code, _ = call(kirim_url, auth=tok, versi=1, retest=[])
						assert code == 403, f"{hasil}: {code}"
				baru = set(baris_audit(email, hasil)) - lama
				assert len(baru) == 1, f"{len(baru)} audit lines for 70 calls {hasil}, want exactly 1"
			frappe.cache.delete(_kunci_batas(email))
			replikasi.reset_tolak()
			# the daily cap holds under parallel batches (separate connections) and back-dating: 8 batches of 200 at a
			# cap of 300 above what is stored today store exactly 300, and 12 back-dated days in one go count as one
			import threading
			from datetime import UTC, datetime, timedelta

			acak = frappe.generate_hash(length=6).upper()
			awalan = f"{email}:cekp{acak.lower()}-"
			isi_hari = "select count(*) from `tabRetest Tabung` where plant_floor = %s and creation >= %s and ifnull(id_mesin, '') != ''"
			try:
				frappe.db.commit()  # a fresh snapshot for the count
				mulai_n = frappe.db.sql(isi_hari, (pf, frappe.utils.today()))[0][0]
				sekarang = datetime.now(UTC) - timedelta(minutes=5)
				jawab = []

				def kirim_paralel(no):
					batch = [
						_retest_uji(
							f"cekp{acak.lower()}-{no}-{i}", f"CEKP{acak}-{no}-{i}", sekarang.isoformat()
						)
						for i in range(200)
					]
					r = Client(app).open(
						kirim_url,
						method="POST",
						json={"versi": 1, "retest": batch},
						environ_overrides={
							"HTTP_HOST": site,
							"HTTP_X_FORWARDED_FOR": "127.0.0.1",
							"HTTP_AUTHORIZATION": tok,
							"HTTP_X_BPT_GERBANG_MESIN": GERBANG_UJI,
							"HTTP_X_BPT_SERTIFIKAT": sert,
						},
					)
					jawab.append((r.status_code, r.get_data(as_text=True)))

				ini.KUNCI_TUNGGU = (
					120  # let the 8 batches of one BPT queue for its lock instead of answering `sibuk`
				)
				with konfig_uji(bpt_mesin_batas_harian=mulai_n + 300):
					utas = [threading.Thread(target=kirim_paralel, args=(n,)) for n in range(8)]
					for u in utas:
						u.start()
					for u in utas:
						u.join()
				frappe.db.commit()
				assert len(jawab) == 8 and all(c == 200 for c, _ in jawab), [(c, t[:120]) for c, t in jawab]
				sesudah_n = frappe.db.sql(isi_hari, (pf, frappe.utils.today()))[0][0]
				assert sesudah_n - mulai_n == 300, (
					f"8 parallel batches at a cap of 300 stored {sesudah_n - mulai_n} (want exactly 300)"
				)
				# back-dating: the cap counts today's insertions whatever the claimed days
				mulai_n = sesudah_n
				kirim_url_lama = {
					"versi": 1,
					"retest": [
						_retest_uji(
							f"cekp{acak.lower()}-lama-{i}",
							f"CEKP{acak}-lama-{i}",
							(sekarang - timedelta(days=i)).isoformat(),
						)
						for i in range(29)
					],
				}
				with konfig_uji(bpt_mesin_batas_harian=mulai_n + 4):
					code, data = call(kirim_url, auth=tok, **kirim_url_lama)
				hasil = (data.get("message") or {}).get("hasil") or []
				assert code == 200 and [h["hasil"] for h in hasil].count("baru") == 4, (
					f"back-dated: {code} {terakhir['teks'][:300]}"
				)
			finally:
				ini.KUNCI_TUNGGU = 5
				frappe.db.rollback()
				_hapus_uji(awalan, f"CEKP{acak}-")
			# One BPT's batch blocks nobody else: two machines of different BPTs post 200 retests in parallel (both
			# 200, no deadlock), meanwhile a Desk-style insert of a retest and a save of the first BPT's Plant Floor
			# finish at once, and a second batch of the first BPT, which waits for its lock, answers `sibuk` (503,
			# nothing written; the resend is `sudah`/`baru`)
			f4 = os.path.join(folder, "empat")
			buat_mesin(lain, NAMA_UJI_3, f4)
			k3, s3 = baca(f4)
			tok3 = f"token {k3}:{s3}"
			acak = frappe.generate_hash(length=6).upper()
			awalan1, awalan3 = f"{email}:cekq{acak.lower()}-", f"{email3}:cekq{acak.lower()}-"
			hasil_utas, utas = {}, []
			try:
				sekarang = datetime.now(UTC) - timedelta(minutes=5)

				def kirim_utas(nama, token, no):
					batch = [
						_retest_uji(
							f"cekq{acak.lower()}-{no}-{i}", f"CEKQ{acak}-{no}-{i}", sekarang.isoformat()
						)
						for i in range(200)
					]
					r = Client(app).open(
						kirim_url,
						method="POST",
						json={"versi": 1, "retest": batch},
						environ_overrides={
							"HTTP_HOST": site,
							"HTTP_X_FORWARDED_FOR": "127.0.0.1",
							"HTTP_AUTHORIZATION": token,
							"HTTP_X_BPT_GERBANG_MESIN": GERBANG_UJI,
							"HTTP_X_BPT_SERTIFIKAT": sert,
						},
					)
					hasil_utas[nama] = (r.status_code, r.get_data(as_text=True))

				def kunci_dipakai(pf_):
					return frappe.db.sql("select is_used_lock(%s)", nama_kunci(pf_))[0][0] is not None

				frappe.db.commit()
				ini.KUNCI_TUNGGU = 1
				utas = [
					threading.Thread(target=kirim_utas, args=("A", tok, "a")),
					threading.Thread(target=kirim_utas, args=("B", tok3, "b")),
				]
				for u in utas:
					u.start()
				for _ in range(300):  # both batches are inside their lock
					if kunci_dipakai(pf) and kunci_dipakai(lain):
						break
					time.sleep(0.1)
				else:
					raise AssertionError("the batches never took their locks")
				# a Desk-style insert of a retest of the other BPT, and a save of the first BPT's Plant Floor
				t0 = time.monotonic()
				kd = f"CEKQ{acak}-desk"
				ketiga = frappe.db.get_value(
					"Plant Floor",
					{
						"bpt_kode": (
							"not in",
							[SITUS_UJI, "", frappe.db.get_value("Plant Floor", lain, "bpt_kode")],
						)
					},
					"name",
				)
				frappe.get_doc(
					{
						"doctype": "Tabung LPG",
						"tabung_code": kd,
						"kode_pabrikan": "DLC",
						"no_seri": "1",
						"status": "Dalam Retest",
					}
				).insert(ignore_permissions=True)
				frappe.get_doc(
					{
						"doctype": "Retest Tabung",
						"tabung": kd,
						"plant_floor": ketiga,
						"waktu_baca": frappe.utils.now_datetime(),
					}
				).insert(ignore_permissions=True)
				frappe.db.commit()
				dt_insert = time.monotonic() - t0
				t0 = time.monotonic()
				frappe.get_doc("Plant Floor", pf).save(ignore_permissions=True)
				frappe.db.commit()
				dt_simpan = time.monotonic() - t0
				assert dt_insert < 2, f"a Desk insert waited {dt_insert:.1f} s for a machine batch"
				assert dt_simpan < 2, f"a save of the batch's Plant Floor waited {dt_simpan:.1f} s"
				# a second batch of the first BPT while the first still runs: `sibuk`
				n_sebelum = frappe.db.count("Retest Tabung")
				code, data = call(
					kirim_url,
					auth=tok,
					versi=1,
					retest=[
						_retest_uji(f"cekq{acak.lower()}-sibuk", f"CEKQ{acak}-sibuk", sekarang.isoformat())
					],
				)
				assert code == 503 and (data.get("message") or {}).get("kode") == "sibuk", (
					f"a second batch while the BPT's batch runs: {code} {terakhir['teks'][:200]}"
				)
				for u in utas:
					u.join()
				frappe.db.commit()
				for nama in ("A", "B"):
					code_u, teks_u = hasil_utas[nama]
					assert code_u == 200, f"parallel batch {nama} (two BPTs): {code_u} {teks_u[:200]}"
					assert teks_u.count('"hasil":"baru"') + teks_u.count('"hasil": "baru"') == 200, teks_u[
						:200
					]
				assert not frappe.db.exists(
					"Retest Tabung", {"id_mesin": f"{email}:cekq{acak.lower()}-sibuk"}
				), "a `sibuk` batch left a retest"
				assert n_sebelum <= frappe.db.count("Retest Tabung")
				# the resend is accepted now
				code, data = call(
					kirim_url,
					auth=tok,
					versi=1,
					retest=[
						_retest_uji(f"cekq{acak.lower()}-sibuk", f"CEKQ{acak}-sibuk", sekarang.isoformat())
					],
				)
				assert code == 200 and (data["message"]["hasil"][0]["hasil"] == "baru"), terakhir["teks"][
					:200
				]
			finally:
				ini.KUNCI_TUNGGU = 5
				for u in utas:
					u.join()
				frappe.db.rollback()
				for nama in frappe.get_all(
					"Retest Tabung", filters={"tabung": f"CEKQ{acak}-desk"}, pluck="name"
				):
					frappe.delete_doc("Retest Tabung", nama, force=True, ignore_permissions=True)
				_hapus_uji(awalan1, f"CEKQ{acak}-")
				_hapus_uji(awalan3, f"CEKQ{acak}-")
			# the token reaches nothing else: REST, insert, the replication endpoint, a whoami, a GET of kirim
			for path, cara in (
				("/api/resource/Retest Tabung", "GET"),
				("/api/v2/document/Retest Tabung", "GET"),
				(m + "frappe.client.insert", "POST"),
				(m + "bpt.replikasi.sumber.tarik", "GET"),
				(m + "frappe.auth.get_logged_user", "GET"),
				("/api/v2/method/run_doc_method", "POST"),
				("/app", "GET"),
				(kirim_url, "GET"),
			):
				code, data = call(path, cara, auth=tok)
				assert code == 403, f"machine token on {cara} {path}: {code} {str(data)[:200]}"
			# `cmd` wins over the path in Frappe (app.py) and in blokir.panggilan alike: the gate judges what runs
			# (layer 0 refuses both first in production; here the machine gate behind it is tested alone)
			with perangkat_gerbang._tanpa_saring():
				code, data = call(m + "frappe.client.insert", auth=tok, form={"cmd": "bpt.mesin.kirim"})
				assert sampai(code), f"cmd=kirim ran something else: {data}"
				code, _ = call(kirim_url, auth=tok, form={"cmd": "frappe.client.insert"})
				assert code == 403, f"cmd=frappe.client.insert on the kirim path: {code}"
			# the header must be exactly key:secret; Basic with the same pair is refused too
			import base64

			basic = "Basic " + base64.b64encode(f"{k}:{s}".encode()).decode()
			for cara in (basic, f"token {k}:{s}:x"):
				code, _ = call(kirim_url, auth=cara)
				assert code in (401, 403), f"malformed or Basic header {cara[:12]}: {code}"
			# the copy (and an unknown mode) refuses the machine, whatever the header
			for mode_uji in ("salinan", "Salinan"):
				with konfig_uji(bpt_mode=mode_uji):
					code, _ = call(kirim_url, auth=tok)
				assert code == 403, f"machine token on the copy ({mode_uji!r}): {code}"
			# an IP list for this machine: X-BPT-IP is trusted only behind the gate secret nginx adds
			# (X-BPT-Gerbang-Mesin = bpt_mesin_gerbang); without the secret configured, the list fails closed
			daftar = {email: ["203.0.113.0/24"]}
			# layer 0 answers these two first in production; here the machine gate behind it is tested alone
			with perangkat_gerbang._tanpa_saring():
				with konfig_uji(bpt_mesin_ip=daftar, bpt_mesin_gerbang=None):
					assert alasan(
						email,
						"tolak:mesin:gerbang-config",
						lambda: call(kirim_url, auth=tok, ip="203.0.113.5", gerbang=GERBANG_UJI),
					), "an IP list without bpt_mesin_gerbang must fail closed"
				with konfig_uji(bpt_mesin_ip=daftar, bpt_mesin_gerbang=GERBANG_UJI):
					for gerbang in (None, "salah", GERBANG_UJI[:-1], GERBANG_UJI + "x"):
						assert alasan(
							email,
							"tolak:mesin:gerbang",
							lambda gerbang=gerbang: call(
								kirim_url, auth=tok, ip="203.0.113.5", gerbang=gerbang
							),
						), f"X-BPT-IP inside the list but gate secret {gerbang!r}: not refused by the gate"
			with konfig_uji(bpt_mesin_ip=daftar, bpt_mesin_gerbang=GERBANG_UJI):
				for ip in ("198.51.100.1", None, "bukan-ip", "203.0.113.5, 1.2.3.4"):
					code, _ = call(kirim_url, auth=tok, ip=ip, gerbang=GERBANG_UJI)
					assert code == 403, f"IP {ip!r} outside the list: {code}"
				code, _ = call(kirim_url, auth=tok, ip="203.0.113.5", gerbang=GERBANG_UJI)
				assert sampai(code), f"control: IP inside the list, right secret {code}"
			for rusak in ({email: "203.0.113.0/24"}, {email: []}, {email: ["x"]}, "203.0.113.0/24"):
				with konfig_uji(bpt_mesin_ip=rusak, bpt_mesin_gerbang=GERBANG_UJI):
					code, _ = call(kirim_url, auth=tok, ip="203.0.113.5", gerbang=GERBANG_UJI)
				assert code == 403, f"a malformed bpt_mesin_ip {rusak!r} must fail closed: {code}"
			# a malformed secret fails closed for every machine, list or not; a set secret binds every machine
			for rusak in ("pendek", "", 12345, ["x" * 40]):
				with konfig_uji(bpt_mesin_gerbang=rusak):
					code, _ = call(kirim_url, auth=tok, gerbang=str(rusak))
				assert code == 403, f"a malformed bpt_mesin_gerbang {rusak!r} must fail closed: {code}"
			with konfig_uji(bpt_mesin_gerbang=GERBANG_UJI):
				code, _ = call(kirim_url, auth=tok, gerbang=None)
				assert code == 403, f"bpt_mesin_gerbang set, no header: {code}"
				code, _ = call(kirim_url, auth=tok, gerbang=GERBANG_UJI)
				assert sampai(code), f"control: bpt_mesin_gerbang set, right header, no IP list {code}"
			with konfig_uji(bpt_mesin_ip={"lain@mesin.invalid": ["203.0.113.0/24"]}):
				code, _ = call(kirim_url, auth=tok)
				assert sampai(code), f"control: another machine's IP list does not bind this one {code}"
			# Frappe-Authorization-Source: the key is looked up in another DocType; never with a machine token
			for asal in ("Email Account", "Push Notification Settings", "user"):
				code, _ = call(kirim_url, auth=tok, sumber_auth=asal)
				assert code in (401, 403), f"Frappe-Authorization-Source {asal!r}: {code}"
			code, _ = call(kirim_url, auth=tok, sumber_auth="User")
			assert sampai(code), f"control: Frappe-Authorization-Source User {code}"
			# socket.io's user info (the realtime server asks it with the caller's credentials)
			code, _ = call(m + "frappe.realtime.get_user_info", "GET", auth=tok)
			assert code == 403, f"machine token on frappe.realtime.get_user_info: {code}"
			# cmd=kirim on a private file's path and on /app: kirim answers, the file or page is never served
			from frappe.utils.file_manager import save_file

			rahasia = "isi-rahasia-" + frappe.generate_hash(length=12)
			berkas_uji = save_file("cek-mesin.txt", rahasia.encode(), "", "", is_private=1)
			frappe.db.commit()
			# (layer 0 refuses these first in production; here the machine gate behind it is tested alone)
			with perangkat_gerbang._tanpa_saring():
				for path in (berkas_uji.file_url, "/app", "/app/retest-tabung"):
					sebelum_p = baris_parameter(email)
					code, data = call(path, auth=tok, form={"cmd": "bpt.mesin.kirim"})
					# a non-API path answers Frappe's HTML error page, without the text: kirim's own audit line
					# proves it ran
					assert code == 417 and len(baris_parameter(email)) == len(sebelum_p) + 1, (
						f"cmd=kirim on {path}: {code}"
					)
					code, data = call(path, "GET", auth=tok)
					assert code == 403, f"machine token GET {path}: {code}"
					assert rahasia not in terakhir["teks"], f"{path} served the private file"
					code, _ = call(path, auth=tok, form={"cmd": "bpt.mesin.kirim"})
					assert rahasia not in terakhir["teks"], f"cmd=kirim on {path} served the private file"

			# a machine with any other role is refused (a role written with SQL, cache cleared)
			from bpt import peran
			from bpt.replikasi import akun

			akun._peran_sql(email, peran.OPERATOR)
			frappe.clear_cache(user=email)
			frappe.db.commit()
			code, _ = call(kirim_url, auth=tok)
			frappe.db.sql(
				"delete from `tabHas Role` where parent = %s and role = %s", (email, peran.OPERATOR)
			)
			frappe.clear_cache(user=email)
			frappe.db.commit()
			assert code == 403, f"a machine holding another role passed the gate: {code}"

			# rotation: the old key stops working, the new one works
			buat_mesin(pf, NAMA_UJI, f3)
			code, _ = call(kirim_url, auth=tok)
			assert code in (401, 403), f"the rotated key still works: {code}"
			k, s = baca(f3)
			tok = f"token {k}:{s}"
			code, _ = call(kirim_url, auth=tok)
			assert sampai(code), f"the new key: {code}"
			# a rotation never moves a machine to another BPT
			lain = frappe.db.get_value("Plant Floor", {"bpt_kode": ("not in", [SITUS_UJI, ""]), "bpt_jenis": "BPT"}, "name")
			assert lain, "a second BPT with a bpt_kode is needed: run bpt.setup.seed_demo"
			asli = ini._email
			ini._email = lambda kode, nama, awalan="mesin": email
			try:
				assert _ditolak(lambda: buat_mesin(lain, NAMA_UJI, f3), "sudah dipakai"), (
					"a rotation moved the machine (or was refused for another reason)"
				)
			finally:
				ini._email = asli
				frappe.db.rollback()

			# a machine never signs in with a password, and a session it already had (role given later) is refused
			pw = frappe.generate_hash(length=24) + "aA1!"
			update_password(email, pw)
			frappe.db.commit()
			code, _ = call(m + "login", form={"usr": email, "pwd": pw})
			assert code == 401, f"a machine signed in with a password: {code}"
			frappe.get_doc(
				doctype="User",
				email=SESI_UJI,
				first_name="Cek Mesin",
				user_type="Website User",
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			update_password(SESI_UJI, pw)
			frappe.db.commit()
			c = Client(app)
			# a sign-in and a cookie session never pass the device host (layer 0: 0m:jalur, 0m:sid); here the
			# refusals behind it are tested alone
			with perangkat_gerbang._tanpa_saring():
				code, _ = call(m + "login", client=c, form={"usr": SESI_UJI, "pwd": pw})
				assert code == 200, f"control: login of the plain Website User {code}"
				# a signed-in non-machine looping kirim: refused every time, exactly one audit line a minute
				frappe.cache.delete(replikasi.kunci_tolak("bukan-mesin", SESI_UJI))
				sebelum_baris = set(baris_audit(SESI_UJI, "tolak:mesin:bukan-mesin"))
				for i in range(5):
					code, data = call(kirim_url, client=c, versi=1, retest=[])
					assert code == 403 and "Ditolak. ID" in str(data), (
						f"non-machine cookie on kirim, call {i + 1}: {code}"
					)
				baru = set(baris_audit(SESI_UJI, "tolak:mesin:bukan-mesin")) - sebelum_baris
				assert len(baru) == 1, f"5 refused kirim calls wrote {len(baru)} audit lines, want exactly 1"
			frappe.get_doc("User", SESI_UJI).add_roles(PERAN)
			frappe.db.set_value("User", SESI_UJI, "bpt_mesin_bpt", pf)
			frappe.db.commit()
			code, _ = call(kirim_url, client=c, versi=1, retest=[])
			assert code == 403, f"machine with a cookie session reached kirim: {code}"
			code, _ = call(m + "frappe.auth.get_logged_user", "GET", client=c)
			assert code == 403, f"machine with a cookie session reached another method: {code}"
			# cookie plus its own key, cookie plus another machine's key: refused (Frappe keeps the cookie's user)
			buat_mesin(pf, NAMA_UJI_2, f2)
			k2, s2 = baca(f2)
			frappe.db.set_value("User", SESI_UJI, {"api_key": frappe.generate_hash(length=15)})
			frappe.db.commit()
			for cara in (f"token {k2}:{s2}", tok):
				code, _ = call(kirim_url, client=c, auth=cara)
				assert code == 403, f"cookie plus a token header {cara[:10]}: {code}"
			# a Desk user's own key on kirim: refused by the token gate (and kirim refuses non-machines)
			kd, sd = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
			frappe.get_doc(
				doctype="User",
				email=DESK_UJI,
				first_name="Cek Desk",
				user_type="System User",
				roles=[{"role": peran.OPERATOR}],
				api_key=kd,
				api_secret=sd,
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			frappe.db.commit()
			code, _ = call(kirim_url, auth=f"token {kd}:{sd}")
			assert code == 403, f"a Desk user's token reached kirim: {code}"
			# a replication user that also holds Mesin BPT: the machine branch refuses it (one role only)
			from bpt import replikasi as rep

			if not frappe.db.exists("Role", rep.PERAN):  # made by sumber.buat_klien, absent on a tunggal site
				frappe.get_doc(doctype="Role", role_name=rep.PERAN, desk_access=0).insert(
					ignore_permissions=True
				)
				peran_baru.append(rep.PERAN)
			kg, sg = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
			frappe.get_doc(
				doctype="User",
				email=GANDA_UJI,
				first_name="Cek Ganda",
				user_type="Website User",
				roles=[{"role": rep.PERAN}, {"role": PERAN}],
				api_key=kg,
				api_secret=sg,
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			frappe.db.commit()
			# tarik as the replication gate sends it (its secret), so layer 0 lets it on to the token's auth_hook
			gerbang_rep = frappe.generate_hash(length=40)
			# the device layer 0 would refuse tarik as 0m:jalur first (the call carries X-BPT-Gerbang-Mesin): off here
			with perangkat_gerbang._tanpa_saring(), konfig_uji(bpt_mode="sumber", bpt_replikasi_gerbang=gerbang_rep):
				for path in (m + "bpt.replikasi.sumber.tarik", kirim_url):
					assert alasan(
						GANDA_UJI,
						"tolak:mesin:peran",
						lambda path=path: call(
							path,
							"GET",
							auth=f"token {kg}:{sg}",
							gerbang_replikasi=gerbang_rep if "replikasi" in path else None,
						),
					), f"a replication user holding Mesin BPT was not refused as a machine on {path}"
			# Guest
			code, _ = call(kirim_url)
			assert code in (401, 403), f"Guest reached kirim: {code}"
			# the second machine's own token works (control for the other-key case above)
			code, _ = call(kirim_url, auth=f"token {k2}:{s2}")
			assert sampai(code), f"control: the second machine {code}"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for u in akun_uji:
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)
			for jenis in ("token", "akun-login", "bukan-mesin", "mesin-batas"):
				frappe.cache.delete(replikasi.kunci_tolak(jenis, u))
			frappe.cache.delete(_kunci_batas(u))
		if berkas_uji and frappe.db.exists("File", berkas_uji.name):
			frappe.delete_doc("File", berkas_uji.name, force=True, ignore_permissions=True)
		for r in peran_baru:
			frappe.delete_doc("Role", r, force=True, ignore_permissions=True)
		frappe.db.delete("Activity Log", {"user": ("in", akun_uji)})
		frappe.db.delete("Activity Log", {"owner": ("in", akun_uji)})
		frappe.db.commit()
		shutil.rmtree(folder, ignore_errors=True)
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return {"ok": True, "sebelum": sebelum, "sesudah": sesudah}


def _hapus_uji(awalan_id: str, awalan_kode: str) -> None:
	"""Delete the retests (and their trail rows and cylinders) a check stored through `kirim`: those whose
	`id_mesin` starts with `awalan_id`, the cylinders named `awalan_kode`*. Tunggal site only (no change log)."""
	frappe.db.sql(
		"delete j from `tabJejak Proses Tabung` j join `tabRetest Tabung` r on j.parent = r.name "
		"where locate(%s, r.id_mesin) = 1",
		awalan_id,
	)
	frappe.db.sql("delete from `tabRetest Tabung` where locate(%s, id_mesin) = 1", awalan_id)
	frappe.db.sql("delete from `tabTabung LPG` where locate(%s, name) = 1", awalan_kode)
	frappe.db.commit()


def _retest_uji(id_mesin: str, kode: str, waktu_baca: str) -> dict:
	"""A valid sample retest (kelas R3) for the checks that need real batches over HTTP."""
	from bpt import setup

	return {
		"id_mesin": id_mesin,
		"waktu_baca": waktu_baca,
		"kelas": "R3",
		"kode": kode,
		"kode_pabrikan": "DLC",
		"no_seri": "1234567",
		"tahun_pembuatan": 2015,
		"berat_tertulis": 5.0,
		"gas_dibuang": 0.2,
		"bocor_awal": 0,
		"valve_diganti": False,
		"p1": 35,
		"p2": 2,
		"tebal_plat": 2.1,
		"berat_aktual": 4.88,
		"tebal_cat": 60,
		"torsi_valve": 11,
		"kode_stempel": "1031-SMD",
		"stempel_terbaca": 1,
		"jejak": [
			{"langkah": k, "waktu": f"08:{k:02d}:00", "hasil": "ok", "status": "Lulus"}
			# by the code, no query: the parallel-batch check builds these in threads, which have no frappe.local
			for k in range(1, len(setup._tata(SITUS_UJI)["stasiun"]) + 1)
		],
	}


@contextmanager
def _sumber_untuk_log():
	"""For `_check_kirim`'s change-log cases: mode sumber with the cloud's device check (`perangkat.jaga`, replayed by
	perangkat._check_umur) off inside, since these key-only test machines have no Perangkat Lokasi row."""
	from bpt import perangkat
	from bpt.replikasi import konfig_uji

	asli = perangkat.jaga
	perangkat.jaga = lambda jenis=None: None
	try:
		with konfig_uji(bpt_mode="sumber"):
			yield
	finally:
		perangkat.jaga = asli


def _check_kirim():
	"""`bench --site bpt.localhost execute bpt.mesin._check_kirim`: `kirim` called directly as throwaway machine
	accounts (a fake `frappe.local.request`, like blokir._check). Rolled back: it never commits (frappe.db.commit is
	a no-op inside it), and the row counts of every table it touches must be the same afterwards. Needs seed_demo."""
	from bpt.replikasi import log

	tabel = ("Retest Tabung", "Jejak Proses Tabung", "Tabung LPG", "User", "Has Role", "Log Replikasi")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	commit_asli = frappe.db.commit
	req_asli = getattr(frappe.local, "request", None)
	akun = []
	frappe.db.commit = lambda *a, **k: None  # nothing reached from here may commit
	try:
		_uji_kirim(akun)
	finally:
		frappe.db.commit = commit_asli
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		for u in akun:
			frappe.cache.delete(_kunci_batas(u))
			for jenis in ("bukan-mesin", "mesin-batas"):
				frappe.cache.delete(replikasi.kunci_tolak(jenis, u))
			frappe.clear_cache(user=u)
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	assert not log.tulis_tak_tercatat(), log.tulis_tak_tercatat()
	return {"ok": True, "sebelum": sebelum, "sesudah": sesudah}


def _uji_kirim(akun: list):
	import glob
	import json
	from datetime import UTC, datetime, timedelta, timezone

	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	import bpt.mesin as ini
	from bpt import rbs
	from bpt.replikasi import konfig_uji

	sumber_untuk_log = _sumber_untuk_log
	pf = _lantai_uji()
	tata = _tata(pf)  # SMD's own 18 stations (setup.TATA)
	# the second BPT is the demo operator's, so api.find can be asked as a reader of that BPT
	pf2 = frappe.db.get_value("User Permission", {"user": OPERATOR_2, "allow": "Plant Floor"}, "for_value")
	assert pf2 and pf2 != pf and frappe.db.get_value("Plant Floor", pf2, "bpt_kode"), (
		f"{OPERATOR_2} with one BPT that has a bpt_kode is needed: run bpt.setup.seed_demo"
	)

	def akun_uji(lantai):
		kode = frappe.db.get_value("Plant Floor", lantai, "bpt_kode")
		email = _email(kode, "cek-kirim")
		assert not frappe.db.exists("User", email), f"{email} exists: delete the leftover test machine"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Cek Kirim",
				"user_type": "Website User",
				"send_welcome_email": 0,
				"roles": [{"role": PERAN}],
				"bpt_mesin_bpt": lantai,
			}
		).insert(ignore_permissions=True)
		akun.append(email)
		return email

	m1, m2 = akun_uji(pf), akun_uji(pf2)

	def permintaan(data=b""):
		frappe.local.request = Request(
			EnvironBuilder(path="/api/method/bpt.mesin.kirim", method="POST", data=data).get_environ()
		)

	permintaan()
	acak = frappe.generate_hash(length=6).upper()
	n = iter(range(10_000))

	def kode():
		return f"CEK{acak}-{next(n):04d}"

	def idm():
		return f"cek-{acak}-{next(n)}"

	sekarang = datetime.now(UTC)

	def iso(menit_lalu=60, zona=timezone(timedelta(hours=7))):
		return (sekarang - timedelta(minutes=menit_lalu)).astimezone(zona).isoformat()

	def jejak(kelas="R3"):
		return [
			{
				"langkah": k,
				"waktu": f"08:{k:02d}:00",
				"hasil": "ok · 8 kg/cm²",
				"status": "Lulus",
				"bukti": f"IMG-SMD-{k:02d}-080000.jpg" if tata["kunci"][k] in ("hydro", "pas") else "",
			}
			for k in range(1, len(tata["stasiun"]) + 1)
			if tata["kunci"][k] not in rbs.TANPA[kelas]
		]

	def contoh(id_mesin=None, kode_tabung=None, **ubah):
		r = {
			"id_mesin": id_mesin or idm(),
			"waktu_baca": iso(),
			"kelas": "R3",
			"kode": kode_tabung or kode(),
			"kode_pabrikan": "DLC",
			"no_seri": "1234567",
			"tahun_pembuatan": 2015,
			"berat_tertulis": 5.0,
			"gas_dibuang": 0.2,
			"bocor_awal": 0,
			"valve_diganti": False,
			"p1": 35,
			"p2": 2,
			"tebal_plat": 2.1,
			"berat_aktual": 4.88,
			"tebal_cat": 60,
			"torsi_valve": 11,
			"kode_stempel": "1031-SMD",
			"stempel_terbaca": 1,
			"jejak": jejak(ubah["kelas"] if ubah.get("kelas") in KELAS else "R3"),
		}
		for k, v in ubah.items():
			if v is _HAPUS:
				r.pop(k, None)
			else:
				r[k] = v
		return r

	def kirim_oleh(user, retest, versi=1):
		frappe.set_user(user)
		try:
			return kirim(versi=versi, retest=retest)
		finally:
			frappe.set_user("Administrator")

	def ditolak_param(fn) -> bool:
		try:
			fn()
		except frappe.ValidationError as e:
			frappe.clear_messages()
			return "Parameter tidak valid. ID" in str(e)
		return False

	def retest_dari(user, id_mesin):
		return frappe.db.get_value("Retest Tabung", {"id_mesin": f"{user}:{id_mesin}"}, "*", as_dict=True)

	def satu(hasil, i=0):
		return hasil["hasil"][i]

	with konfig_uji(bpt_mesin=1, bpt_mesin_batas_panggil=100_000):
		# 1. one valid retest -> baru; the account's BPT, not the one sent; derived fields from rbs; the change log
		id1, k1 = idm(), kode()
		with sumber_untuk_log():
			log_sebelum = frappe.db.count("Log Replikasi")
			h = kirim_oleh(m1, [contoh(id1, k1, plant_floor=pf2, bpt=pf2)])
			assert h["versi"] == VERSI and h["id"] and len(h["hasil"]) == 1, h
			assert satu(h)["hasil"] == "baru" and satu(h)["id_mesin"] == id1, h
			r = retest_dari(m1, id1)
			assert r and r.name == satu(h)["nama"], "the retest was not stored under the idempotency key"
			assert r.plant_floor == pf, f"stored at {r.plant_floor}, not the account's BPT {pf}"
			assert (r.status, r.jalur_pas, r.jumlah_plat, r.source, r.retest_ke, r.kelas) == (
				"Lulus",
				"T2",
				2,
				"Mesin",
				1,
				"R3",
			), r
			assert abs(r.berat_akhir - 4.98) < 1e-9 and r.persen_pengembangan == round(200 / 35, 2)
			t = frappe.db.get_value("Tabung LPG", k1, "*", as_dict=True)
			assert t and (t.status, t.jumlah_retest, t.bpt_terakhir, t.kode_pabrikan) == (
				"Siap Kirim",
				1,
				pf,
				"DLC",
			), t
			jj = frappe.get_all(
				"Jejak Proses Tabung",
				filters={"parent": r.name},
				fields=["langkah", "stasiun", "sumber", "waktu", "idx"],
				order_by="idx",
			)
			assert [j.langkah for j in jj] == list(range(1, len(tata["stasiun"]) + 1)), [j.langkah for j in jj]
			ws1 = frappe.db.get_value("Workstation", {"plant_floor": pf, "bpt_stasiun": 1}, "name")
			assert jj[0].stasiun == (ws1 or tata["stasiun"][0][1]), jj[0]
			assert jj[0].sumber == tata["sumber"][tata["kunci"][1]], jj[0]
			for dt, nama in (("Retest Tabung", r.name), ("Tabung LPG", k1)):
				assert frappe.db.count("Log Replikasi", {"ref_doctype": dt, "nama": nama}), (
					f"no log row for {dt}"
				)
			assert frappe.db.count("Log Replikasi") > log_sebelum
		# the audit line: counts, user, BPT, ms; never a retest's content
		baris = []
		for f in glob.glob(frappe.get_site_path("logs", "bpt.mesin.log*")):
			baris += [b for b in open(f).read().splitlines() if h["id"] in b]
		assert len(baris) == 1, f"want one audit line for this call, got {len(baris)}"
		isi = json.loads(baris[0][baris[0].index("{") :])
		assert set(isi) == {
			"hasil",
			"id",
			"user",
			"plant_floor",
			"baru",
			"sudah",
			"tolak",
			"tabung_baru",
			"ms",
		}, isi
		assert isi["tabung_baru"] == 1, isi  # the sample retest brought a new cylinder
		assert id1 not in baris[0] and k1 not in baris[0]

		# 2. the same batch again (first answer lost) -> sudah, same name, nothing doubled (Review Focus 1)
		jumlah = frappe.db.count("Retest Tabung")
		h2 = kirim_oleh(m1, [contoh(id1, k1)])
		assert satu(h2) == {"id_mesin": id1, "hasil": "sudah", "nama": r.name}, h2
		assert frappe.db.count("Retest Tabung") == jumlah
		assert frappe.db.get_value("Tabung LPG", k1, "jumlah_retest") == 1

		# ... and when the first copy commits between our lookup and our insert (two identical batches at once):
		# the unique index refuses, the savepoint is rolled back, the answer is still sudah
		asli = ini._cari_kunci
		dilewati = []

		def cari_lewat(kunci, kunci_baca=False):
			if not kunci_baca and not dilewati:
				dilewati.append(kunci)
				return None
			return asli(kunci, kunci_baca)

		ini._cari_kunci = cari_lewat
		try:
			h2 = kirim_oleh(m1, [contoh(id1, k1)])
		finally:
			ini._cari_kunci = asli
		assert dilewati and satu(h2) == {"id_mesin": id1, "hasil": "sudah", "nama": r.name}, h2
		assert frappe.db.count("Retest Tabung") == jumlah
		assert frappe.db.get_value("Tabung LPG", k1, "jumlah_retest") == 1
		assert not frappe.local.message_log, "the unique error's message would reach the machine"

		# 3. one bad retest in the middle: the others go in, no half retest (Review Focus 2)
		jejak_sebelum = frappe.db.count("Jejak Proses Tabung")
		a, b, c = contoh(), contoh(p1="x"), contoh()
		h3 = kirim_oleh(m1, [a, b, c])
		assert [x["hasil"] for x in h3["hasil"]] == ["baru", "tolak", "baru"], h3
		assert h3["hasil"][1] == {"id_mesin": b["id_mesin"], "hasil": "tolak", "alasan": "p1-tipe"}, h3
		assert not retest_dari(m1, b["id_mesin"]) and not frappe.db.exists("Tabung LPG", b["kode"])
		assert frappe.db.count("Jejak Proses Tabung") == jejak_sebelum + 36

		# 4. a derived value sent by the machine -> field-turunan; an unknown key -> field-asing
		turunan = [
			contoh(**{k: v})
			for k, v in (
				("status", "Lulus"),
				("alasan_afkir", ""),
				("jumlah_plat", 0),
				("berat_akhir", 5.0),
				("jalur_pas", "OK"),
				("persen_pengembangan", 1.0),
				("tanggal", "2026-10-27"),
				("retest_ke", 1),
				("source", "Arsip Kertas"),
			)
		]
		h4 = kirim_oleh(m1, [*turunan, contoh(segel="abc"), contoh(name="RTB-0000001")])
		alasan = [x.get("alasan") for x in h4["hasil"]]
		assert alasan == ["field-turunan"] * 9 + ["field-asing", "field-asing"], alasan

		# 5. another BPT's machine with the same id_mesin -> baru (the key is per account, Review Focus 4)
		h5 = kirim_oleh(m2, [contoh(id1)])
		assert satu(h5)["hasil"] == "baru" and satu(h5)["nama"] != r.name, h5
		assert retest_dari(m2, id1).plant_floor == pf2

		# 6. one cylinder twice in a batch, newest first: retest_ke follows waktu_baca (Review Focus 5)
		k6, baru6, lama6 = kode(), contoh(waktu_baca=iso(10)), contoh(waktu_baca=iso(50))
		baru6["kode"] = lama6["kode"] = k6
		h6 = kirim_oleh(m1, [baru6, lama6])
		assert [x["hasil"] for x in h6["hasil"]] == ["baru", "baru"], h6
		assert retest_dari(m1, lama6["id_mesin"]).retest_ke == 1
		assert retest_dari(m1, baru6["id_mesin"]).retest_ke == 2
		assert frappe.db.get_value("Tabung LPG", k6, "jumlah_retest") == 2

		# 7. R4 without annealing, a leak, an old reading, a batch too big
		alokasi = frappe.db.get_value("Alokasi Tabung", {"plant_floor": pf}, "name")
		assert alokasi, "no Alokasi Tabung row for the test BPT: run migrate (alokasi.sinkron)"
		d = frappe.get_doc("Alokasi Tabung", alokasi)
		d.annealing = 0
		d.save(ignore_permissions=True)
		h7 = kirim_oleh(
			m1, [contoh(kelas="R4"), contoh(bocor_awal=1, p1=_HAPUS, p2=_HAPUS, berat_aktual=None)]
		)
		assert h7["hasil"][0]["alasan"] == "kelas-annealing", h7
		r7 = retest_dari(m1, h7["hasil"][1]["id_mesin"])
		assert (r7.status, r7.alasan_afkir) == ("Afkir", "Bocor"), r7
		assert frappe.db.get_value("Tabung LPG", r7.tabung, "status") == "Afkir"
		d = frappe.get_doc("Alokasi Tabung", alokasi)
		d.annealing = 1
		d.save(ignore_permissions=True)
		assert satu(kirim_oleh(m1, [contoh(kelas="R4")]))["hasil"] == "baru"
		h7 = kirim_oleh(m1, [contoh(waktu_baca=iso(31 * 24 * 60)), contoh(waktu_baca=iso(-10))])
		# older than 30 days is permanent; ahead of the clock is temporary (a PC with a fast clock must not
		# quarantine good retests forever, contract 7.1, master plan Review Focus 5)
		assert [x["alasan"] for x in h7["hasil"]] == ["waktu_baca-rentang", "waktu-depan"], h7
		h7 = kirim_oleh(m1, [contoh(waktu_baca=iso(-6)), contoh(waktu_baca="9999-12-31T00:00:00+07:00")])
		assert [x["alasan"] for x in h7["hasil"]] == ["waktu-depan"] * 2, h7
		assert satu(kirim_oleh(m1, [contoh(waktu_baca=iso(-4))]))["hasil"] == "baru"
		assert SEMENTARA == ("batas-harian", "bentrok", "waktu-depan")
		jumlah = frappe.db.count("Retest Tabung")
		assert ditolak_param(lambda: kirim_oleh(m1, [contoh() for _ in range(BATAS_RETEST + 1)]))
		assert frappe.db.count("Retest Tabung") == jumlah, "a refused batch wrote something"
		assert satu(kirim_oleh(m1, [contoh() for _ in range(1)]))["hasil"] == "baru"
		# the batch's shape: versi, a list of 1..200 dicts, the body at most 1 MB
		for versi, retest in (
			(2, [contoh()]),
			(True, [contoh()]),
			("1.0", [contoh()]),
			(None, [contoh()]),
			(1, []),
			(1, None),
			(1, "[]"),
			(1, {"a": 1}),
			(1, [contoh(), "x"]),
			(1, [contoh(), None]),
		):
			assert ditolak_param(lambda versi=versi, retest=retest: kirim_oleh(m1, retest, versi)), (
				f"versi {versi!r} retest {str(retest)[:40]} passed"
			)
		permintaan(b"x" * (BODY_MAKS + 1))
		assert ditolak_param(lambda: kirim_oleh(m1, [contoh()])), "a body over 1 MB passed"
		permintaan()
		assert frappe.db.count("Retest Tabung") == jumlah + 1

		# 8. bpt_mesin off -> "Ditolak. ID"
		with konfig_uji(bpt_mesin=None):
			try:
				kirim_oleh(m1, [contoh()])
				raise AssertionError("kirim ran with bpt_mesin off")
			except frappe.PermissionError as e:
				frappe.clear_messages()
				assert "Ditolak. ID" in str(e)

		# 9. a deactivated BPT (Bengkel Baru, Plant Floor.bpt_nonaktif): its machine is refused with its own reason,
		# right after mesin:bpt, even with a still-valid key. A document save, not db.set_value: the write scanner
		# (log.tulis_tak_tercatat) counts set_value on a replicated DocType; rolled back with the rest. A worker may
		# have saved this Plant Floor since the check's snapshot (MariaDB 11.6+ error 1020 otherwise)
		utils.relax_snapshot_isolation()
		lantai = frappe.get_doc("Plant Floor", pf)
		lantai.bpt_nonaktif = 1
		lantai.save(ignore_permissions=True)
		alasan_asli, alasan_tolak = replikasi.tolak_terbatas, []

		def tolak_catat(alasan, galat=frappe.PermissionError, **info):
			alasan_tolak.append(alasan)
			return alasan_asli(alasan, galat, **info)

		replikasi.tolak_terbatas = tolak_catat
		try:
			frappe.set_user(m1)
			try:
				ini._jaga_mesin()
				raise AssertionError("a machine of a deactivated BPT passed _jaga_mesin")
			except frappe.PermissionError as e:
				frappe.clear_messages()
				assert "Ditolak. ID" in str(e), str(e)
			finally:
				frappe.set_user("Administrator")
			assert alasan_tolak == ["mesin:nonaktif"], f"refused as {alasan_tolak}, want mesin:nonaktif"
			# the other BPT's machine is untouched
			frappe.set_user(m2)
			try:
				assert ini._jaga_mesin().plant_floor == pf2
			finally:
				frappe.set_user("Administrator")
		finally:
			replikasi.tolak_terbatas = alasan_asli
		lantai.reload()
		lantai.bpt_nonaktif = 0
		lantai.save(ignore_permissions=True)

		# security: type confusion, ranges, text, keys, trail, id_mesin
		def bersarang(kunci, nilai):
			return contoh(**{kunci: nilai})

		def jejak_ubah(fn):
			r = contoh()
			fn(r["jejak"])
			return r

		kasus = [
			(contoh(p1=True), "p1-tipe"),
			(contoh(p1=35.0), "p1-tipe"),
			(contoh(p1="35"), "p1-tipe"),
			(contoh(p1=101), "p1-rentang"),
			(contoh(p1=0), "p1-rentang"),
			(contoh(p2=36), "p2-rentang"),
			(contoh(p2=-1), "p2-rentang"),
			(contoh(p1=_HAPUS), "p1-wajib"),
			(contoh(p2=None), "p2-wajib"),
			(contoh(p1=None, p2=None), "p1-wajib"),
			(contoh(berat_aktual="4.88"), "berat_aktual-tipe"),
			(contoh(berat_aktual=float("nan")), "berat_aktual-tipe"),
			(contoh(berat_aktual=float("inf")), "berat_aktual-tipe"),
			(contoh(berat_aktual={"x": 1}), "berat_aktual-tipe"),
			(contoh(berat_aktual=[4.88]), "berat_aktual-tipe"),
			(contoh(berat_aktual=7.01), "berat_aktual-rentang"),
			(contoh(berat_aktual=10**400), "berat_aktual-rentang"),
			(contoh(gas_dibuang=3.01), "gas_dibuang-rentang"),
			(contoh(tebal_plat=5.1), "tebal_plat-rentang"),
			(contoh(tebal_cat=501), "tebal_cat-rentang"),
			(contoh(tebal_cat=60.5), "tebal_cat-tipe"),
			(contoh(torsi_valve=30.5), "torsi_valve-rentang"),
			(contoh(bocor_awal=2), "bocor_awal-rentang"),
			(contoh(bocor_awal="1"), "bocor_awal-tipe"),
			(contoh(stempel_terbaca=1.0), "stempel_terbaca-tipe"),
			(contoh(kelas="R5"), "kelas-rentang"),
			(contoh(kelas="r3"), "kelas-rentang"),
			(contoh(kelas=["R3"]), "kelas-tipe"),
			(contoh(kelas=_HAPUS), "kelas-wajib"),
			(contoh(kode_stempel="<b>x</b>"), "kode_stempel-rentang"),
			(contoh(kode_stempel="a`b"), "kode_stempel-rentang"),
			(contoh(kode_stempel="a" * 141), "kode_stempel-rentang"),
			(contoh(kode_stempel="a\x00b"), "kode_stempel-rentang"),
			(contoh(kode_stempel="a\u2028b"), "kode_stempel-rentang"),
			(contoh(kode_stempel="a\ud800b"), "kode_stempel-rentang"),
			(contoh(kode_stempel=5), "kode_stempel-tipe"),
			(contoh(waktu_baca=iso(60, None).replace("+00:00", "")[:19]), "waktu_baca-tipe"),
			(contoh(waktu_baca="kemarin"), "waktu_baca-tipe"),
			(contoh(waktu_baca=1730000000), "waktu_baca-tipe"),
			(contoh(waktu_baca="0001-01-01T00:00:00+14:00"), "waktu_baca-rentang"),
			(contoh(waktu_baca=_HAPUS), "waktu_baca-wajib"),
			(contoh(tabung="DLC-1"), "field-asing"),
			(contoh(kode=_HAPUS), "kode-wajib"),
			(contoh(kode_pabrikan=_HAPUS), "kode_pabrikan-wajib"),
			(bersarang("kode", "A/B"), "kode-rentang"),
			(bersarang("kode", "A B"), "kode-rentang"),
			(bersarang("kode", "a" * 65), "kode-rentang"),
			(bersarang("kode", 12345), "kode-tipe"),
			(bersarang("kode_pabrikan", ""), "kode_pabrikan-wajib"),
			(bersarang("no_seri", "<x>"), "no_seri-rentang"),
			(bersarang("tahun_pembuatan", 1969), "tahun_pembuatan-rentang"),
			(bersarang("tahun_pembuatan", datetime.now().year + 1), "tahun_pembuatan-rentang"),
			(bersarang("berat_tertulis", 6.5), "berat_tertulis-rentang"),
			(contoh(tabung={"kode": "X"}), "field-asing"),
			(contoh(jejak="x"), "jejak-tipe"),
			(contoh(jejak=[1]), "jejak-tipe"),
			(jejak_ubah(lambda j: j.__setitem__(1, dict(j[0]))), "langkah-rentang"),
			(jejak_ubah(lambda j: j[0].update(langkah=0)), "langkah-rentang"),
			(jejak_ubah(lambda j: j[0].update(langkah="1")), "langkah-tipe"),
			(jejak_ubah(lambda j: j[0].update(waktu="25:00:00")), "waktu-rentang"),
			(jejak_ubah(lambda j: j[0].update(waktu="8:00")), "waktu-rentang"),
			(jejak_ubah(lambda j: j[0].update(status="OK")), "status-rentang"),
			(jejak_ubah(lambda j: j[0].update(bukti="x.png")), "bukti-rentang"),
			(jejak_ubah(lambda j: j[0].update(hasil="<img src=x>")), "hasil-rentang"),
			(jejak_ubah(lambda j: j[0].update(stasiun="Lain")), "field-turunan"),
			(jejak_ubah(lambda j: j[0].update(sumber="Lain")), "field-turunan"),
			(jejak_ubah(lambda j: j[0].update(segel="x")), "field-asing"),
			(contoh(jejak=[dict(jejak()[0], langkah=k) for k in range(1, 20)]), "jejak-rentang"),
		]
		h8 = kirim_oleh(m1, [r for r, _ in kasus])
		for (r, harap), x in zip(kasus, h8["hasil"], strict=True):
			assert x == {"id_mesin": r["id_mesin"], "hasil": "tolak", "alasan": harap}, (harap, x)
		teks = json.dumps(h8)
		assert "<b>" not in teks and "<img" not in teks and "Traceback" not in teks
		assert not frappe.local.message_log, "a refusal left a message for the machine"

		# accepted edge values: -0.0, R2 without uji tekan, bools for checks, no trail, the ignored BPT keys
		ok = [
			contoh(gas_dibuang=-0.0),
			contoh(kelas="R2", p1=None, p2=None),
			contoh(bocor_awal=False, valve_diganti=True, stempel_terbaca=True),
			contoh(jejak=_HAPUS),
			contoh(jejak=[]),
			contoh(id_mesin="A.b_c:d-9" + "x" * 55),
			contoh(waktu_baca=iso(30, UTC).replace("+00:00", "Z")),
		]
		h9 = kirim_oleh(m1, ok)
		assert [x["hasil"] for x in h9["hasil"]] == ["baru"] * len(ok), h9
		assert retest_dari(m1, ok[0]["id_mesin"]).gas_dibuang == 0

		# id_mesin: shape refused without echo; twice in one batch (case folded like MariaDB) -> id_mesin-ganda
		for salah in ("a b", "", "x" * 65, 5, None, "é", "<x>"):
			r = contoh()
			r["id_mesin"] = salah
			x = satu(kirim_oleh(m1, [r]))
			assert x["hasil"] == "tolak" and x["id_mesin"] is None, (salah, x)
			assert x["alasan"] in ("id_mesin-tipe", "id_mesin-rentang", "id_mesin-wajib"), x
		dup = idm()
		h10 = kirim_oleh(m1, [contoh(dup), contoh(dup.upper()), contoh(dup)])
		assert [x.get("alasan") for x in h10["hasil"]] == [None, "id_mesin-ganda", "id_mesin-ganda"], h10
		# a case-only variant of a stored key is refused, never answered with the other retest
		x = satu(kirim_oleh(m1, [contoh(id1.upper())]))
		assert x == {"id_mesin": id1.upper(), "hasil": "tolak", "alasan": "id_mesin-bentrok"}, x

		# another BPT's cylinder: refused while it sits at that BPT (any case of its code), taken once shipped;
		# a machine never rewrites a cylinder's identity
		x = satu(kirim_oleh(m2, [contoh(kode_tabung=k1)]))
		assert x["alasan"] == "tabung-bpt-lain", x
		x = satu(kirim_oleh(m2, [contoh(kode_tabung=k1.lower())]))
		assert x["alasan"] == "tabung-bpt-lain", x
		t = frappe.get_doc("Tabung LPG", k1)
		assert (t.jumlah_retest, t.bpt_terakhir) == (1, pf)
		t.status = "Beredar"
		t.save(ignore_permissions=True)
		lain = contoh(kode_tabung=k1)
		lain.update(kode_pabrikan="XXX", no_seri="999", tahun_pembuatan=2001)
		x = satu(kirim_oleh(m2, [lain]))
		assert x["hasil"] == "baru", x
		t = frappe.db.get_value("Tabung LPG", k1, "*", as_dict=True)
		assert (t.jumlah_retest, t.bpt_terakhir, t.kode_pabrikan, t.no_seri, t.tahun_pembuatan) == (
			2,
			pf2,
			"DLC",
			"1234567",
			2015,
		), t
		assert retest_dari(m2, lain["id_mesin"]).retest_ke == 2
		# the account's own afkir cylinder may be retested again; k1 is now pf2's, refused for m1
		assert satu(kirim_oleh(m1, [contoh(kode_tabung=r7.tabung, bocor_awal=0)]))["hasil"] == "baru"
		assert satu(kirim_oleh(m1, [contoh(kode_tabung=k1)]))["alasan"] == "tabung-bpt-lain"

		# fail closed: a cylinder with no last BPT that is not Beredar (made in Desk, say) is nobody's to take
		kosong = kode()
		frappe.get_doc(
			{
				"doctype": "Tabung LPG",
				"tabung_code": kosong,
				"kode_pabrikan": "DLC",
				"no_seri": "1",
				"status": "Dalam Retest",
			}
		).insert(ignore_permissions=True)
		x = satu(kirim_oleh(m1, [contoh(kode_tabung=kosong)]))
		assert x["alasan"] == "tabung-bpt-lain", x

		# a Beredar cylinder that comes from another BPT loses that BPT's DO link (another company's DO must not
		# become readable here), through a logged save
		dn = frappe.db.get_value("Delivery Note", {"docstatus": 1}, "name")
		assert dn, "a submitted Delivery Note is needed: run bpt.setup.seed_demo"
		kb = kode()
		assert satu(kirim_oleh(m2, [contoh(kode_tabung=kb)]))["hasil"] == "baru"
		t = frappe.get_doc("Tabung LPG", kb)
		t.status, t.do_terakhir = "Beredar", dn
		t.save(ignore_permissions=True)
		with sumber_untuk_log():
			log_tabung = frappe.db.count("Log Replikasi", {"ref_doctype": "Tabung LPG", "nama": kb})
			assert satu(kirim_oleh(m1, [contoh(kode_tabung=kb)]))["hasil"] == "baru"
			t = frappe.db.get_value("Tabung LPG", kb, ["bpt_terakhir", "do_terakhir"], as_dict=True)
			assert (t.bpt_terakhir, t.do_terakhir) == (pf, None), t
			assert frappe.db.count("Log Replikasi", {"ref_doctype": "Tabung LPG", "nama": kb}) > log_tabung

		# api.find by serial: a machine creating a cylinder with another BPT's serial must not hide that one
		from bpt import api

		seri = "SERI" + acak
		k_asli = kode()
		r_asli = contoh(kode_tabung=k_asli, no_seri=seri, waktu_baca=iso(40))
		assert satu(kirim_oleh(m2, [r_asli]))["hasil"] == "baru"
		assert satu(kirim_oleh(m1, [contoh(no_seri=seri, waktu_baca=iso(20))]))["hasil"] == "baru"
		frappe.set_user(OPERATOR_2)
		try:
			ketemu = api.find(seri)
		finally:
			frappe.set_user("Administrator")
		assert ketemu == {"doctype": "Tabung LPG", "name": k_asli}, ketemu

		# a machine whose BPT is gone or empty is refused before anything is read
		frappe.db.set_value("User", m2, "bpt_mesin_bpt", None, update_modified=False)
		try:
			kirim_oleh(m2, [contoh()])
			raise AssertionError("a machine without bpt_mesin_bpt reached the batch")
		except frappe.PermissionError:
			frappe.clear_messages()
		frappe.db.set_value("User", m2, "bpt_mesin_bpt", pf2, update_modified=False)

		# per-account rate limit, first for a machine (leak-hunter RISK 3): 429 past the limit, nothing written,
		# one audit line a minute however often it is hit
		frappe.cache.delete(_kunci_batas(m1))
		frappe.cache.delete(replikasi.kunci_tolak("mesin-batas", m1))
		jumlah = frappe.db.count("Retest Tabung")

		def baris_batas():
			isi = "".join(
				open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*"))
			)
			return [
				b for b in isi.splitlines() if '"hasil":"tolak:mesin:batas"' in b and f'"user":"{m1}"' in b
			]

		lama = set(baris_batas())
		with konfig_uji(bpt_mesin_batas_panggil=2):
			for _ in range(2):
				assert ditolak_param(lambda: kirim_oleh(m1, [], 1))
			for _ in range(4):
				try:
					kirim_oleh(m1, [contoh()])
					raise AssertionError("over the limit, kirim still ran")
				except frappe.RateLimitExceededError as e:
					frappe.clear_messages()
					assert "Ditolak. ID" in str(e)
			assert frappe.db.count("Retest Tabung") == jumlah
			assert len(set(baris_batas()) - lama) == 1, "a refusal over the limit must log once a minute"
		assert frappe.cache.ttl(_kunci_batas(m1)) > 0, "the limit's counter must expire"
		for rusak in ("x", 0, -1, True, 1.5, "1.5", " 6", None, "60"):
			frappe.cache.delete(_kunci_batas(m1))
			with konfig_uji(bpt_mesin_batas_panggil=rusak):
				try:
					kirim_oleh(m1, [contoh()])
					ok_ = rusak in (None, "60")  # unset falls back to BATAS_PANGGIL_MESIN
				except frappe.PermissionError:
					frappe.clear_messages()
					ok_ = rusak not in (None, "60")
				assert ok_, f"bpt_mesin_batas_panggil {rusak!r}"

	# Task 1 carry-over: Desk-style retests store id_mesin NULL, never '', so the unique index never collides
	frappe.set_user("Administrator")
	kd = kode()
	frappe.get_doc(
		{
			"doctype": "Tabung LPG",
			"tabung_code": kd,
			"kode_pabrikan": "DLC",
			"no_seri": "1",
			"status": "Dalam Retest",
		}
	).insert(ignore_permissions=True)
	nama = []
	for _ in range(2):
		d = frappe.get_doc(
			{
				"doctype": "Retest Tabung",
				"tabung": kd,
				"plant_floor": pf,
				"waktu_baca": frappe.utils.now_datetime(),
			}
		).insert(ignore_permissions=True)
		nama.append(d.name)
	assert (
		frappe.db.sql(
			"select count(*) from `tabRetest Tabung` where name in %s and id_mesin is null", [nama]
		)[0][0]
		== 2
	), "a Desk retest stored id_mesin as '' instead of NULL"

	# RISK 5: id_mesin is the machine path's own key. A System Manager (or Data Import, or an API insert) cannot
	# pre-store a machine's key to make its real retest answer `sudah` and be dropped: validate clears it unless kirim
	# set the flag, and a save never changes a stored one
	with konfig_uji(bpt_mesin=1, bpt_mesin_batas_panggil=100_000):
		kunci_ras = idm()
		d = frappe.get_doc(
			{
				"doctype": "Retest Tabung",
				"tabung": kd,
				"plant_floor": pf,
				"waktu_baca": frappe.utils.now_datetime(),
				"id_mesin": f"{m1}:{kunci_ras}",
			}
		).insert(ignore_permissions=True)
		assert frappe.db.get_value("Retest Tabung", d.name, "id_mesin") is None, (
			"an id_mesin typed outside kirim was stored"
		)
		h = kirim_oleh(m1, [contoh(kunci_ras)])
		assert satu(h)["hasil"] == "baru", f"the machine's real retest was dropped by a pre-stored key: {h}"
		nama_m = satu(h)["nama"]
		doc_m = frappe.get_doc("Retest Tabung", nama_m)
		doc_m.id_mesin = f"{m1}:lain-{kunci_ras}"
		doc_m.save(ignore_permissions=True)
		assert frappe.db.get_value("Retest Tabung", nama_m, "id_mesin") == f"{m1}:{kunci_ras}", (
			"a save changed a stored id_mesin"
		)
		assert satu(kirim_oleh(m1, [contoh(kunci_ras)]))["hasil"] == "sudah"

		_uji_galat(m1, pf, contoh, kirim_oleh, retest_dari)

		# the cap's two counts read the composite indexes of INDEKS (a day's rows or the table's tail are never
		# scanned: a count over them must not make a Desk save of another BPT wait)
		for per_tanggal, kolom in ((False, "creation"), (True, "tanggal")):
			baris = frappe.db.sql(
				"explain " + _sql_hitung(per_tanggal),
				(pf, frappe.utils.today() if not per_tanggal else _waktu_baca(iso()).date()),
				as_dict=True,
			)
			assert baris and all(b["type"] != "ALL" and b["key"] == INDEKS[kolom] for b in baris), (
				f"the cap's count by {kolom} does not use {INDEKS[kolom]}: {baris}"
			)
		# RISK 2/3: the daily cap per BPT (every account of the BPT counts; a resend never does; refused before any
		# write, so a refused retest leaves no cylinder). The count is of what is already stored that day.
		sudah_ada = frappe.db.sql(
			"select count(*) from `tabRetest Tabung` where plant_floor = %s and creation >= %s and ifnull(id_mesin, '') != ''",
			(pf, frappe.utils.today()),
		)[0][0]
		tabung_sebelum = frappe.db.count("Tabung LPG")
		ids = [idm() for _ in range(4)]
		with konfig_uji(bpt_mesin_batas_harian=sudah_ada + 2):
			h = kirim_oleh(m1, [contoh(i) for i in ids])
			assert [x["hasil"] for x in h["hasil"]] == ["baru", "baru", "tolak", "tolak"], h
			assert [x.get("alasan") for x in h["hasil"][2:]] == ["batas-harian"] * 2, h
			assert frappe.db.count("Tabung LPG") == tabung_sebelum + 2, (
				"a retest over the cap left a cylinder"
			)
			assert not retest_dari(m1, ids[2]) and not retest_dari(m1, ids[3])
			again = kirim_oleh(m1, [contoh(ids[0]), contoh(ids[2])])
			assert [x["hasil"] for x in again["hasil"]] == ["sudah", "tolak"], f"a resend counted: {again}"
			# a second account of the same BPT shares the cap
			m1b = _email(frappe.db.get_value("Plant Floor", pf, "bpt_kode"), "cek-kirim-b")
			frappe.get_doc(
				{
					"doctype": "User",
					"email": m1b,
					"first_name": "Cek Kirim B",
					"user_type": "Website User",
					"send_welcome_email": 0,
					"roles": [{"role": PERAN}],
					"bpt_mesin_bpt": pf,
				}
			).insert(ignore_permissions=True)
			akun.append(m1b)
			h = kirim_oleh(m1b, [contoh(idm())])
			assert satu(h).get("alasan") == "batas-harian", f"the cap is per BPT, not per account: {h}"
		# a bad value fails closed, a string of digits is accepted
		for rusak in (0, -5, True, 1.5, "x", "", [4000]):
			with konfig_uji(bpt_mesin_batas_harian=rusak):
				try:
					kirim_oleh(m1, [contoh()])
				except frappe.PermissionError:
					frappe.clear_messages()
				else:
					raise AssertionError(f"bpt_mesin_batas_harian {rusak!r} did not fail closed")
		# above DAFTAR_MAKS minus 1000 of headroom is refused like a malformed value; the largest allowed one works
		from bpt.replikasi import cocok

		for rusak in (cocok.DAFTAR_MAKS - 999, cocok.DAFTAR_MAKS, 10**9):
			with konfig_uji(bpt_mesin_batas_harian=rusak):
				assert _ditolak_izin(lambda: kirim_oleh(m1, [contoh()])), f"batas_harian {rusak} was accepted"
		with konfig_uji(bpt_mesin_batas_harian=str(cocok.DAFTAR_MAKS - 1000)):
			assert satu(kirim_oleh(m1, [contoh()]))["hasil"] == "baru"
		# back-dating does not multiply the cap: it counts what was inserted today, whatever tanggal the retests claim
		sudah_ada = frappe.db.sql(
			"select count(*) from `tabRetest Tabung` where plant_floor = %s and creation >= %s and ifnull(id_mesin, '') != ''",
			(pf, frappe.utils.today()),
		)[0][0]
		with konfig_uji(bpt_mesin_batas_harian=sudah_ada + 5):
			h = kirim_oleh(m1, [contoh(waktu_baca=iso(60 * 24 * hari + 60)) for hari in range(12)])
			assert [x["hasil"] for x in h["hasil"]].count("baru") == 5, h
			assert [x.get("alasan") for x in h["hasil"] if x["hasil"] == "tolak"] == ["batas-harian"] * 7, h
		# and the day it claims is capped too (the copy's reconciliation partition): machine retests of one tanggal
		# inserted on earlier days count there, though they no longer count as today's
		d3 = _waktu_baca(iso(60 * 24 * 3)).date()
		antar = [satu(kirim_oleh(m1, [contoh(waktu_baca=iso(60 * 24 * 3))]))["nama"] for _ in range(3)]
		del antar
		frappe.db.sql(  # rolled back: pretend every machine retest of this BPT was inserted two days ago
			"update `tabRetest Tabung` set creation = %s where plant_floor = %s and creation >= %s and ifnull(id_mesin, '') != ''",
			(frappe.utils.add_days(frappe.utils.now(), -2), pf, frappe.utils.today()),
		)
		n_d3 = frappe.db.sql(
			"select count(*) from `tabRetest Tabung` where plant_floor = %s and tanggal = %s and ifnull(id_mesin, '') != ''",
			(pf, d3),
		)[0][0]
		with konfig_uji(bpt_mesin_batas_harian=n_d3 + 1):
			h = kirim_oleh(m1, [contoh(waktu_baca=iso(60 * 24 * 3)) for _ in range(3)])
			assert [x["hasil"] for x in h["hasil"]] == ["baru", "tolak", "tolak"], h
			assert satu(kirim_oleh(m1, [contoh(waktu_baca=iso(60 * 24 * 5))]))["hasil"] == "baru", (
				"another tanggal is not capped"
			)


def _uji_galat(m1, pf, contoh, kirim_oleh, retest_dari):
	"""Final review RISK H, I, J (inside `_uji_kirim`, rolled back with it). `kirim`'s own commits and rollbacks are
	turned into a savepoint here, as in production they end or undo the retest in flight only."""
	import pymysql
	from frappe.utils.error import get_error_metadata

	import bpt.mesin as ini
	from bpt.replikasi import konfig_uji, log

	sp = "cek_kirim_galat"
	asli = (
		frappe.db.commit,
		frappe.db.rollback,
		frappe.db.execute_query,
		frappe.log_error,
		ini.audit,
		ini._tulis,
	)
	asli_rb = asli[1]
	dicatat, diaudit, kesalahan = [], [], {}

	def log_palsu(title=None, *a, **kw):
		# what Frappe's log_error would store (and send to Sentry when telemetry is on), never inserted here: the
		# metadata (form_dict) and the traceback WITH the frames' variables, built as log_error builds it
		dicatat.append(
			(
				title,
				get_error_metadata(),
				json.dumps(dict(frappe.local.form_dict), default=str),
				frappe.get_traceback(with_context=True),
			)
		)

	def exec_palsu(query, values=None, *a, **kw):
		q = query.lstrip().lower()
		for (awal, tabel, ada), kode in list(kesalahan.items()):
			if q.startswith(awal) and f"`tab{tabel}`" in q and (not ada or ada in str(values)):
				del kesalahan[(awal, tabel, ada)]
				raise pymysql.err.OperationalError(kode, "uji")
		return asli[2](query, values, *a, **kw)

	def rollback(*, save_point=None, chain=False):
		asli_rb(save_point=save_point or sp)

	frappe.db.savepoint(sp)
	frappe.db.commit = lambda *a, **k: frappe.db.savepoint(sp)
	frappe.db.rollback = rollback
	frappe.db.execute_query = exec_palsu
	frappe.log_error = log_palsu
	ini.audit = lambda **isi: diaudit.append(isi)
	db2 = None
	try:
		# RISK I/K: a deadlock on a retest's insert. Frappe logs "Query deadlocked" with the request's form_dict and
		# the traceback with its frames' variables; kirim clears the form first, so neither holds the batch. Two
		# retests; the deadlock hits the second one's insert, after the first was stored
		r0, r = contoh(), contoh()
		kesalahan[("insert into", "retest tabung", r["kode"])] = 1213
		frappe.set_user(m1)  # before the form: set_user clears form_dict
		try:
			frappe.local.form_dict = frappe._dict(cmd="bpt.mesin.kirim", versi=1, retest=[r0, r])
			h = kirim(versi=1, retest=[r0, r])
			form_nanti = dict(frappe.local.form_dict)
		finally:
			frappe.set_user("Administrator")
		assert [x["hasil"] for x in h["hasil"]] == ["baru", "baru"], f"not stored once: {h}"
		assert retest_dari(m1, r["id_mesin"]) and retest_dari(m1, r0["id_mesin"])
		assert dicatat and dicatat[0][0] == "Query deadlocked", (
			"the forced deadlock did not reach Frappe's log"
		)
		for title, meta, form, jejak in dicatat:
			for rahasia in (r0["id_mesin"], r0["kode"], r["id_mesin"], r["kode"]):
				assert rahasia not in meta and rahasia not in form, (
					f"the batch reached Frappe's {title!r} log"
				)
			# the traceback's frame variables start at database.sql: the statement in flight (r's own insert values)
			# may be there, by Frappe's design (documented); another retest of the batch never is
			assert jejak and "OperationalError" in jejak, "the traceback was not captured"
			for rahasia in (r0["id_mesin"], r0["kode"]):
				assert rahasia not in jejak, f"another retest of the batch reached the {title!r} traceback"
		assert form_nanti == {"cmd": "bpt.mesin.kirim"}, (
			f"kirim left the batch in form_dict: {list(form_nanti)}"
		)
		assert not kesalahan

		# RISK J: the second retest fails with an unexpected error: the first stays (with its cylinder and its log
		# row), the answer is 417, the audit line counts what was stored, a resend answers sudah then baru
		with _sumber_untuk_log():
			r1, r2 = contoh(), contoh()  # the same waktu_baca: stored in the batch's order
			n_log = frappe.db.count("Log Replikasi")
			panggil = [0]

			def tulis_rusak(*a, **kw):
				panggil[0] += 1
				if panggil[0] == 2:
					raise RuntimeError("uji")
				return asli[5](*a, **kw)

			ini._tulis = tulis_rusak
			try:
				kirim_oleh(m1, [r1, r2])
				raise AssertionError("an unexpected error was answered as a success")
			except frappe.ValidationError as e:
				frappe.clear_messages()
				assert "Gagal memproses. ID" in str(e), str(e)
			finally:
				ini._tulis = asli[5]
			assert diaudit[-1]["hasil"] == "galat" and diaudit[-1]["baru"] == 1, diaudit[-1]
			assert diaudit[-1]["galat"] == "RuntimeError", diaudit[-1]
			d1 = retest_dari(m1, r1["id_mesin"])
			assert d1 and frappe.db.exists("Tabung LPG", r1["kode"]) and not retest_dari(m1, r2["id_mesin"])
			assert frappe.db.count("Log Replikasi") > n_log, "the stored retest has no log row"
			h = kirim_oleh(m1, [r1, r2])
			assert [x["hasil"] for x in h["hasil"]] == ["sudah", "baru"], h

		# a missing index (MariaDB 1176: FORCE INDEX between a deploy and its migrate): 417 with galat "indeks"
		kesalahan[("select count(*)", "retest tabung", "")] = GALAT_INDEKS
		try:
			kirim_oleh(m1, [contoh()])
			raise AssertionError("a missing index was answered as a success")
		except frappe.ValidationError as e:
			frappe.clear_messages()
			assert "Gagal memproses. ID" in str(e), str(e)
		assert diaudit[-1]["galat"] == "indeks" and diaudit[-1]["baru"] == 0, diaudit[-1]

		# RISK H: the lock name carries the database; a lock of the same BPT on another database blocks nothing
		assert nama_kunci(pf) != nama_kunci(pf, "db_lain") and len(nama_kunci("x" * 200)) <= 64
		assert nama_kunci("x" * 60 + "A") != nama_kunci("x" * 60 + "B"), "long names share a lock"
		db2 = log._koneksi_kedua()
		assert db2.sql("select get_lock(%s, 0)", nama_kunci(pf, "db_lain"))[0][0] == 1
		assert (
			db2.sql("select get_lock(%s, 0)", f"bpt_mesin:{pf}"[:64])[0][0] == 1
		)  # the old, server-wide name
		h = kirim_oleh(m1, [contoh()])
		assert h["hasil"][0]["hasil"] == "baru", f"another database's lock made kirim wait: {h}"
		# the same database's lock still serialises one BPT's batches
		assert db2.sql("select get_lock(%s, 0)", nama_kunci(pf))[0][0] == 1
		h = kirim_oleh(m1, [contoh()])
		assert h.get("kode") == "sibuk", h
	finally:
		frappe.db.commit, frappe.db.rollback, frappe.db.execute_query = asli[0], asli[1], asli[2]
		frappe.log_error, ini.audit, ini._tulis = asli[3], asli[4], asli[5]
		frappe.local.form_dict = frappe._dict()
		frappe.local.response.pop("http_status_code", None)
		frappe.cache.delete(replikasi.kunci_tolak("mesin-sibuk", m1))
		if db2:
			db2.sql("select release_all_locks()")
			db2.close()


_HAPUS = object()  # a test marker: drop this key from the sample retest
