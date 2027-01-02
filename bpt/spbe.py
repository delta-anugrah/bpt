"""SPBE Gate data from a PC SPBE into the cloud: the door `bpt.spbe.kirim` (integrasi-lokasi Phase 4 Task 2, Abel
2026-11-14). Contract: `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` (sections 1-7; transport and identity
in `2026-11-14-kontrak-perangkat-v1.md`).

Why: the SPBE gate (spbe-gate) runs on a PC at the plant; Pertamina reads its visits, transactions, overrides and
masters in the cloud (Data Kendaraan). The PC's agent sends its outbox here in batches of up to 500 events.

How, in the order the contract pins: the device check first (`perangkat.jaga("SPBE")`: mode sumber only, the PC's
row Aktif, its certificate; the SPBE is the row's `spbe`, never the payload's), the envelope, the SPBE's named lock,
then every item checked by exact type and range (`periksa_kejadian`, writes nothing), then applied in ascending
`seq`, each in its own savepoint and committed. Apply is an upsert by `data.id` where the newest state wins:
`(updated_at, seq)` greater than the stored pair overwrites every field, equal or smaller answers `sudah`, so an
older state arriving after a newer one never rolls it back. The first temporary refusal makes the rest of the batch
`tunda`, so nothing is applied out of order. No text holding `<` or `>` is stored (the on-prem copy refuses it);
`&`, quotes and backtick are, and every screen escapes them. Reached only through `perangkat.<domain>`: layer 0
(`perangkat_gerbang.saring`) refuses every other door, and the token gate admits only a Gate SPBE account.

Since 2026-11-17 (Abel; contract section 11) the cloud keeps five jenis: visit (with the driver's name only), kendaraan,
perusahaan, dokumen, override (seven with 2026-12-17's `ketidaksesuaian` and `palang`, eight with `awak` again,
below). An old sender's `transaksi`, `bongkar` or `qc` passes the item envelope and
is answered `sudah` with its `data` neither checked nor stored: a PC in the field never has a batch refused or an
item parked for it, and nothing we decided not to keep lands (data minimisation). Rows stored before stay.

Since 2026-12-22 (design 2026-12-22-daftar-tablet, contract 4.9) `awak` is stored again: a crew the gate's tablet
made, with its name and nothing else personal (no licence number, no face data), in Awak SPBE under its MOR."""

import hashlib
import hmac
import io
import json
import logging
import math
import re
import secrets
import time
import uuid
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal

import frappe

from bpt import peran, replikasi, retest, utils

VERSI = 1
BATAS_KEJADIAN = 500  # items per batch
BATAS_PANGGIL = 60  # calls per JENDELA s per account (site config `bpt_spbe_batas_panggil`)
BATAS_HARIAN = 20000  # `baru` per SPBE per day (site config `bpt_spbe_batas_harian`)
# door -> (site config, default calls per JENDELA s per account); each door counts on its own key
BATAS_PINTU = {
	"kirim": ("bpt_spbe_batas_panggil", BATAS_PANGGIL),
	"tarik": ("bpt_spbe_batas_tarik", 30),
	"cek": ("bpt_spbe_batas_cek", 30),
	# master data (bpt.master_spbe): the pull, the online lookup of an unknown tag or plate, a tag registration
	"master": ("bpt_spbe_batas_master", 30),
	"cari": ("bpt_spbe_batas_cari", 60),
	"tag": ("bpt_spbe_batas_tag", 30),
	"gi": ("bpt_spbe_batas_gi", 60),
	# the gate CCTV photo (unggah_foto): two per visit, a backlog drains at this pace
	"foto": ("bpt_spbe_batas_foto", 60),
	# the same door with a gate event's photo: a passage's backlog must not hold up the visits'
	"foto_kejadian": ("bpt_spbe_batas_foto_kejadian", 60),
	# gate events (bpt.kejadian.terima)
	"kejadian": ("bpt_spbe_batas_kejadian", 20),
	# failed face scans (bpt.wajah_gagal.terima)
	"wajah": ("bpt_spbe_batas_wajah", 30),
}
TARIK_MAKS = 500  # documents per `tarik_dokumen` page
SETTLE = 60  # seconds before the pull cursors pass a row (`potong_settle`): longer than any write transaction, lock waits included
RIWAYAT_MAKS = 20  # newest history rows per pulled document
JENIS_TARIK = ("SPA", "LO")  # the documents the cloud issues (dokumen_spbe.JENIS); the gate keeps no other pulled type
MENIT_MAJU = 5  # `updated_at` or `created_at` further ahead of the cloud's clock is `waktu-depan`
JENDELA = 60
DETIK_HARIAN = 172800  # the daily counter's key outlives its day
SEQ_MAKS = 9007199254740991
# temporary codes (contract 7): the agent keeps the item queued; everything else is permanent (karantina)
# perusahaan-tidak-ada (2026-12-22): a crew whose company has not reached the cloud yet (C3)
SEMENTARA = ("batas-harian", "bentrok", "waktu-depan", "tunda", "perusahaan-tidak-ada")
JENIS = {
	"visit": "Kunjungan SPBE",
	"override": "Override SPBE",
	"kendaraan": "Kendaraan SPBE",
	"perusahaan": "Perusahaan SPBE",
	"dokumen": "Dokumen SPBE",
	"awak": "Awak SPBE",  # stored again since 2026-12-22 (contract 4.9): a crew the gate's tablet made
	# the SOP gate flow (2026-12-17 design): one row per hold (Formulir IX.11) and per barrier open/close (VIII.7)
	"ketidaksesuaian": "Ketidaksesuaian SPBE",
	"palang": "Event Palang SPBE",
}
# retired 2026-11-17 (contract 11): accepted from old senders, answered `sudah`, never checked past the envelope or stored
DIHENTIKAN = frozenset(("transaksi", "bongkar", "qc"))
INDUK = "Kunjungan SPBE"
MASTER = ("Perusahaan SPBE", "Kendaraan SPBE", "Awak SPBE")  # gate-made masters still arrive; a MOR-made one is the cloud's
KUNCI_KEJADIAN = frozenset(("event_id", "seq", "jenis", "data"))

# (spec, required) per wire key; contract sections 2 and 4
UMUM = {
	"id": (("id",), True),
	"created_at": (("waktu",), True),
	"updated_at": (("waktu",), True),
	"deleted_at": (("waktu",), False),
}
DIABAIKAN = ("site_id",)  # accepted, never stored: the SPBE is the account's
PLAT, NAMA_PT, NO_DOK, ERP = ("teks", 1, 20), ("teks", 1, 100), ("teks", 1, 50), ("teks", 1, 64)
NAMA_ORANG = ("teks", 1, 100)
NAMA_PEMBUAT = ("teks", 1, 140)
MOR_SAH = tuple(f"MOR {n}" for n in range(1, 9))
DOK = ("enum", ("SPA", "LO", "DO", "SPP", "BPPK"))
SPEK = {
	"visit": {
		"flow": (("enum", ("RECEIVING", "DISPATCH", "OWNER")), True),
		"vehicle_id": (("id",), True),
		"crew_id": (("id",), False),
		"document_id": (("id",), False),
		"in_attempt_id": (("id",), True),
		"out_attempt_id": (("id",), False),
		"gate_in_at": (("waktu",), True),
		"gate_out_at": (("waktu",), False),
		"state": (("enum", ("IN_SITE", "COMPLETED", "CANCELLED")), True),
		"flags": (("penanda",), True),
		"plate": (PLAT, True),
		"vehicle_type": (("enum", ("SKID_TANK", "AGENT_TRUCK", "OWNER")), True),
		"company_code": (("kode",), True),
		"company_name": (NAMA_PT, True),
		"document_type": (DOK, False),
		"document_number": (NO_DOK, False),
		"crew_code": (("kode",), False),
		# the visit crew's name and nothing else of the crew (no licence, no id number): Data Kendaraan's Pengemudi
		"driver_name": (NAMA_ORANG, False),
		# the SOP gate flow (2026-12-17 design, all optional): BAST (skid tank), Kepala Regu, counts, GI, the Manager
		"bast_number": (("teks", 1, 64), False),
		"bast_at": (("waktu",), False),
		"bast_kg": (("desimal", 0, 100000, True), False),
		"bast_manual": (("bool", (0, 1)), False),
		"bast_by_name": (NAMA_PEMBUAT, False),
		"verified_by_name": (NAMA_PEMBUAT, False),
		"verified_at": (("waktu",), False),
		"cylinders_in": (("int", 0, 100000), False),
		"cylinders_out": (("int", 0, 100000), False),
		"gi_number": (("teks", 1, 64), False),
		"approver_code": (("kode",), False),
		"approver_name": (NAMA_PEMBUAT, False),
		"substitute": (("bool", (0, 1)), False),
		"substitute_reason": (("teks", 2, 500), False),
		"other_mor": (("enum", MOR_SAH), False),
		"manual": (("bool", (0, 1)), False),
	},
	"override": {
		"attempt_id": (("id",), True),
		"user_id": (("id",), False),
		"hold_code": (("pola", r"[A-Z0-9_]{1,40}"), True),
		"action": (("enum", ("ALLOW", "REJECT")), True),
		"reason": (("teks", 2, 500), True),
		"lane_code": (("kode",), True),
		"plate": (PLAT, False),
		"user_code": (("kode",), False),
	},
	"kendaraan": {
		"plate_display": (PLAT, True),
		"plate_key": (("pola", r"[A-Z0-9]{1,15}"), True),
		"type": (("enum", ("SKID_TANK", "AGENT_TRUCK", "OWNER")), True),
		"company_id": (("id",), True),
		"capacity_kg": (("desimal", 0, 100000, True), False),
		"capacity_cylinders": (("int", 1, 100000), False),
		"kir_valid_until": (("tanggal",), False),
		"status": (("enum", ("ACTIVE", "BLOCKED")), True),
		"company_code": (("kode",), True),
		"company_name": (NAMA_PT, True),
	},
	"perusahaan": {
		"code": (("kode",), True),
		"name": (NAMA_PT, True),
		"kind": (("enum", ("TRANSPORTER", "AGENT")), True),
	},
	# contract 4.9 (2026-12-22): the crew's name and nothing else personal (`license_no` and face keys are field-asing)
	"awak": {
		"code": (("kode",), False),
		"name": (NAMA_ORANG, True),
		"role": (("enum", ("AMT", "DRIVER")), True),
		"company_id": (("id",), True),
		"status": (("enum", ("ACTIVE", "INACTIVE")), True),
		"consent_at": (("waktu",), False),
		"license_valid_until": (("tanggal",), False),
		# display, replaced by the stored company's (`_pt_awak`)
		"company_code": (("kode",), False),
		"company_name": (NAMA_PT, False),
		# whether this PC holds a registered face, and when it said so (`_wajah`): a status, never face data
		"face_registered": (("bool", (0, 1)), False),
		"face_at": (("waktu",), False),
	},
	"dokumen": {
		"type": (DOK, True),
		"number": (NO_DOK, True),
		"company_id": (("id",), True),
		"vehicle_id": (("id",), False),
		# 0 = no quantity given (Abel 2026-12-16: an SPA/LO may be issued without one; the gate shows "–", no variance)
		"qty": (("desimal", 0, None, False), True),
		"uom": (("enum", ("KG", "CYL")), True),
		"product": (("enum", ("LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG")), True),
		"valid_from": (("waktu",), True),
		"valid_to": (("waktu",), True),
		"status": (("enum", ("OPEN", "IN_USE", "CONSUMED", "CANCELLED")), True),
		"erp_ref": (ERP, False),
		"company_code": (("kode",), True),
		"company_name": (NAMA_PT, True),
		"plate": (PLAT, False),
		# where the document came from and why a gate keeper typed it (contract 4.8)
		"source": (("peta", {"CLOUD": "Cloud", "GATE": "Manual gate"}), False),
		"created_by_name": (("teks", 1, 140), False),
		"reason": (("teks", 1, 500), False),
		"cloud_checked": (("bool", ("Belum dicek cloud", "Sudah dicek")), False),
		# a gate keeper's fix of an OPEN document (contract 4.8): never stored on the row, only in its history
		"edited_by_name": (("teks", 1, 140), False),
		"edit_reason": (("teks", 2, 500), False),
		"edited_at": (("waktu",), False),
		# the gate's own document_edits id of that edit: names its history row, so a resent payload adds none and the
		# pull sends the gate its own id back (E2E B1 2026-12-16: a fresh uuid7 showed every gate edit twice)
		"edit_id": (("id",), False),
	},
	"ketidaksesuaian": {
		"visit_id": (("id",), True),
		"check_code": (("pola", r"[A-Z0-9_]{1,40}"), True),
		"gate": (("enum", ("IN", "OUT")), True),
		"reported_to": (NAMA_PEMBUAT, False),
		"decision": (("enum", ("ALLOW", "REJECT")), False),
		"decided_by_code": (("kode",), False),
		"decided_by_name": (NAMA_PEMBUAT, False),
		"decided_at": (("waktu",), False),
		"reason": (("teks", 2, 500), False),
	},
	"palang": {
		"gate": (("enum", ("IN", "OUT")), True),
		"action": (("enum", ("OPEN", "CLOSE")), True),
		"basis": (("enum", ("AUTO", "OVERRIDE", "MANUAL", "POWER")), True),
		"at": (("waktu",), True),
		"visit_id": (("id",), False),
		"user_code": (("kode",), False),
		"user_name": (NAMA_PEMBUAT, False),
	},
}
EDIT = ("edited_by_name", "edit_reason", "edited_at", "edit_id")
WAJAH = ("face_registered", "face_at")  # kept per SPBE in Awak SPBE's `wajah_di`, not in fields of their own
# a document's status never goes down, whatever the clocks say (final review 2026-12-16): a use on site is physical truth
# and outranks a cloud cancel; a cancel is never undone by a stale OPEN. The gate keeps the same rank.
RANG_STATUS = {"OPEN": 0, "CANCELLED": 1, "IN_USE": 2, "CONSUMED": 3}
# the reason a gate row stored before the field existed sends (the gate's own backfill text, migration 0013 OLD_REASON)
ALASAN_LAMA = "Data sebelum SPA/LO cloud"
GANTI_NAMA = {"flags": "penanda", "name": "nama"}  # wire key -> field (Document.flags, Frappe's name)
# per jenis, on top of GANTI_NAMA: `reason` is an override's own field, a document's is `alasan`
NAMA_JENIS = {
	"dokumen": {"source": "sumber", "created_by_name": "dibuat_oleh", "reason": "alasan", "cloud_checked": "cek_cloud"},
}

POLA_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII)
POLA_WAKTU = re.compile(
	r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})", re.ASCII
)
POLA_TANGGAL = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
POLA_DESIMAL = re.compile(r"-?[0-9]{1,11}(\.[0-9]{1,3})?", re.ASCII)
# the gate's qty column is numeric(14,3) and it skips an item outside it, so the cloud never stores more (POLA_DESIMAL
# caps a PC's value the same way)
QTY_MAKS = Decimal("99999999999.999")
POLA_KODE = re.compile(r"[A-Za-z0-9._-]{1,20}", re.ASCII)
POLA_PENANDA = re.compile(r"[A-Z0-9_]{1,40}", re.ASCII)
PENANDA_MAKS = 20


class _Tolak(Exception):
	"""One item refused with a short code (contract section 7)."""

	def __init__(self, kode: str):
		super().__init__(kode)
		self.kode = kode


def _waktu(nama: str, x) -> datetime:
	"""ISO 8601 with a zone, year 2000-2099, into the site's zone (naive, like every Frappe Datetime)."""
	from zoneinfo import ZoneInfo

	if type(x) is not str or len(x) > 40 or not POLA_WAKTU.fullmatch(x):
		raise _Tolak(f"{nama}-tipe")
	if not 2000 <= int(x[:4]) <= 2099:
		raise _Tolak(f"{nama}-rentang")
	try:
		t = datetime.fromisoformat(x.replace("Z", "+00:00"))
		return t.astimezone(ZoneInfo(frappe.utils.get_system_timezone())).replace(tzinfo=None)
	except ValueError, OverflowError:
		raise _Tolak(f"{nama}-rentang") from None


def _teks(nama: str, x, lo: int, hi: int) -> str:
	if type(x) is not str:
		raise _Tolak(f"{nama}-tipe")
	if "<" in x or ">" in x or retest._KONTROL.search(x) or not retest._utf8(x):
		raise _Tolak("teks-tidak-aman")
	if not lo <= len(x) <= hi:
		raise _Tolak(f"{nama}-rentang")
	return x


def _angka(nama: str, x, jenis: str, lo, hi):
	"""An exact JSON number (a bool is none, 35.0 is no int, NaN and infinities refused) within [lo, hi]."""
	if type(x) is bool or type(x) not in ((int,) if jenis == "int" else (int, float)):
		raise _Tolak(f"{nama}-tipe")
	if type(x) is float and not math.isfinite(x):
		raise _Tolak(f"{nama}-tipe")
	if not lo <= x <= hi:
		raise _Tolak(f"{nama}-rentang")
	return x if jenis == "int" else float(x) + 0.0  # + 0.0 turns -0.0 into 0.0


def _nilai(nama: str, x, spek: tuple):
	"""One present, non-null value checked against its spec; the stored form, or _Tolak."""
	jenis = spek[0]
	if jenis == "id":
		if type(x) is not str or not POLA_ID.fullmatch(x):
			raise _Tolak(f"{nama}-tipe")
		return x
	if jenis == "waktu":
		return _waktu(nama, x)
	if jenis == "tanggal":
		if type(x) is not str or not POLA_TANGGAL.fullmatch(x):
			raise _Tolak(f"{nama}-tipe")
		try:
			return date.fromisoformat(x)
		except ValueError:
			raise _Tolak(f"{nama}-rentang") from None
	if jenis == "desimal":
		# a JSON string (spbe-gate's Numeric(14,3)); a JSON number is -tipe. Bounds judged exactly, stored as Float
		if type(x) is not str or not POLA_DESIMAL.fullmatch(x):
			raise _Tolak(f"{nama}-tipe")
		d, (lo, hi, lo_terbuka) = Decimal(x), spek[1:]
		if (lo is not None and (d <= lo if lo_terbuka else d < lo)) or (hi is not None and d > hi):
			raise _Tolak(f"{nama}-rentang")
		return float(d) + 0.0
	if jenis == "int":
		return _angka(nama, x, jenis, spek[1], spek[2])
	if jenis in ("enum", "pola", "kode"):
		if type(x) is not str:
			raise _Tolak(f"{nama}-tipe")
		baik = x in spek[1] if jenis == "enum" else re.fullmatch(spek[1] if jenis == "pola" else POLA_KODE, x)
		if not baik:
			raise _Tolak(f"{nama}-rentang")
		return x
	if jenis == "teks":
		return _teks(nama, x, spek[1], spek[2])
	if jenis == "peta":  # a wire code stored as its screen label
		if type(x) is not str:
			raise _Tolak(f"{nama}-tipe")
		if x not in spek[1]:
			raise _Tolak(f"{nama}-rentang")
		return spek[1][x]
	if jenis == "bool":  # (label for false, label for true)
		if type(x) is not bool:
			raise _Tolak(f"{nama}-tipe")
		return spek[1][x]
	if jenis == "penanda":
		if type(x) is not list or any(type(p) is not str for p in x):
			raise _Tolak(f"{nama}-tipe")
		if len(x) > PENANDA_MAKS or len(set(x)) != len(x) or not all(POLA_PENANDA.fullmatch(p) for p in x):
			raise _Tolak(f"{nama}-rentang")
		return ",".join(x)
	raise ValueError(f"spbe: unknown spec {jenis}")  # a table typo, never the caller's fault


def periksa_kejadian(k) -> tuple[dict | None, str | None]:
	"""One item: ({event_id, seq, jenis, id, updated_at, nilai}, None) with `nilai` the DocType fields (every key of
	the jenis, None when absent or null), ({event_id, seq, jenis, abaikan}, None) for a retired jenis, or (None, the
	refusal's code). Writes nothing."""
	try:
		return _periksa(k), None
	except _Tolak as e:
		return None, e.kode


def _periksa(k) -> dict:
	if type(k) is not dict:
		raise _Tolak("kejadian-tipe")
	if not KUNCI_KEJADIAN.issuperset(k):
		raise _Tolak("field-asing")
	ev = k.get("event_id")
	if ev is None:
		raise _Tolak("event_id-wajib")
	if type(ev) is not str:
		raise _Tolak("event_id-tipe")
	if not POLA_ID.fullmatch(ev):
		raise _Tolak("event_id-rentang")
	seq = k.get("seq")
	if seq is None:
		raise _Tolak("seq-wajib")
	_angka("seq", seq, "int", 1, SEQ_MAKS)
	jenis = k.get("jenis")
	if jenis is None:
		raise _Tolak("jenis-wajib")
	if type(jenis) is not str:
		raise _Tolak("jenis-tipe")
	if jenis not in JENIS and jenis not in DIHENTIKAN:
		raise _Tolak("jenis-rentang")
	data = k.get("data")
	if data is None:
		raise _Tolak("data-wajib")
	if type(data) is not dict:
		raise _Tolak("data-tipe")
	if jenis in DIHENTIKAN:
		return {"event_id": ev, "seq": seq, "jenis": jenis, "abaikan": True}
	spek = {**UMUM, **SPEK[jenis]}
	if any(kunci not in spek and kunci not in DIABAIKAN for kunci in data):
		raise _Tolak("field-asing")
	nilai = {}
	nama = {**GANTI_NAMA, **NAMA_JENIS.get(jenis, {})}
	for kunci, (s, wajib) in spek.items():
		x = data.get(kunci)
		if x is None:
			if wajib:
				raise _Tolak(f"{kunci}-wajib")
			nilai[nama.get(kunci, kunci)] = None
		else:
			nilai[nama.get(kunci, kunci)] = _nilai(kunci, x, s)
	if jenis == "dokumen" and nilai["valid_to"] <= nilai["valid_from"]:
		raise _Tolak("valid_to-rentang")
	from bpt.replikasi import cocok

	if JENIS[jenis] in cocok.HARIAN:
		# the copy reconciles these per day of created_at, only within its windows (today back, TAHUN_MAKS years):
		# a row dated outside them would never be compared (a dead clock battery); ahead of now is waktu-depan
		c = nilai["created_at"]
		lama = frappe.utils.add_years(frappe.utils.now_datetime(), -cocok.TAHUN_MAKS)
		if c > nilai["updated_at"] + timedelta(minutes=MENIT_MAJU) or c < lama:
			raise _Tolak("created_at-rentang")
	return {
		"event_id": ev,
		"seq": seq,
		"jenis": jenis,
		"id": nilai.pop("id"),
		"updated_at": nilai["updated_at"],
		"nilai": nilai,
	}


def _kunci_batas(user: str, pintu: str = "kirim") -> str:
	# `kirim` keeps its old key name; each door counts on its own
	return frappe.cache.make_key(f"bpt_spbe_batas:{user}" if pintu == "kirim" else f"bpt_spbe_batas_{pintu}:{user}")


def _kunci_harian(spbe: str) -> str:
	return frappe.cache.make_key(f"bpt_spbe_harian:{spbe}:{frappe.utils.today()}")


def _angka_config(kunci: str, bawaan: int) -> int | None:
	"""A positive int or its digits as a string (`bench set-config` without --parse); None for anything else."""
	n = replikasi.konfig(kunci, bawaan)
	if type(n) is str and n.isascii() and n.isdigit():
		n = int(n)
	return n if type(n) is int and n >= 1 else None


# a daily cap per PC on top of the per-minute one (leak hunt 2026-12-17): a stolen PC must not walk the plate space
# (`cari` answers a truck's company and MOR) or rebind a MOR's tags at the per-minute rate all day
HARIAN_PINTU = {"cari": ("bpt_spbe_harian_cari", 3000), "tag": ("bpt_spbe_harian_tag", 50)}


def _hitung_harian(user: str, pintu: str, info: dict) -> None:
	maks = _angka_config(*HARIAN_PINTU[pintu])
	if maks is None:
		replikasi.tolak_terbatas(f"spbe:harian-{pintu}-config", **info)
	kunci = frappe.cache.make_key(f"bpt_spbe_harian_{pintu}:{user}:{frappe.utils.today()}")
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, 2 * 24 * 3600)
	if n > maks:
		id = secrets.token_hex(8)
		replikasi.audit_terbatas(f"spbe-harian-{pintu}", user, hasil=f"tolak:spbe:harian-{pintu}", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)


def _jaga(pintu: str = "kirim") -> frappe._dict:
	"""First in every SPBE device door (`kirim`, `tarik_dokumen`, `cek_dokumen`, `tarik_master`, `cari`, `daftar_tag`): a Gate SPBE account (its own Has
	Role rows exactly that role), under the door's own call limit (`BATAS_PINTU`), mode sumber, the device check
	(`perangkat.jaga("SPBE")`), a SPBE that exists on its row, a sane daily cap. Every refusal is "Ditolak. ID <id>",
	the reason in bpt.replikasi.log only."""
	from bpt import perangkat
	from bpt.replikasi import akun

	user = frappe.session.user
	info = {"user": user, "path": replikasi.jalur()}
	if akun.peran_user(user) != {perangkat.PERAN_SPBE}:
		# any signed-in user can loop this: one audit line per user per minute
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("bukan-spbe", user, hasil="tolak:spbe:bukan-spbe", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)
	batas = _angka_config(*BATAS_PINTU[pintu])
	if batas is None:
		replikasi.tolak_terbatas("spbe:batas-config", **info)
	kunci = _kunci_batas(user, pintu)
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA)
	if n > batas:
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("spbe-batas", user, hasil="tolak:spbe:batas", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)
	if replikasi.mode() != "sumber":  # the device check has no tunggal path (device contract 1.4)
		replikasi.tolak_terbatas("spbe:mode", **info)
	row = perangkat.jaga("SPBE")
	# a row made before Phase 4, or whose SPBE was deleted
	if not row.spbe or not frappe.db.exists("SPBE", row.spbe):
		replikasi.tolak_terbatas("spbe:spbe", **info)
	harian = _angka_config("bpt_spbe_batas_harian", BATAS_HARIAN)
	if harian is None:
		replikasi.tolak_terbatas("spbe:harian-config", **info)
	if pintu in HARIAN_PINTU:
		_hitung_harian(user, pintu, info)
	return frappe._dict(user=user, spbe=row.spbe, perangkat=row.nama, id=secrets.token_hex(8), harian=harian)


def normalise_number(x: str) -> str:
	"""A document number as compared for clashes: trimmed, runs of whitespace as one space, upper case. The same rule
	is mirrored by the gate (the cloud-issued numbers) and by the cloud's own issuing."""
	return re.sub(r"\s+", " ", x.strip()).upper()


def nomor_kunci(type: str, number: str) -> str:
	return f"{type}:{normalise_number(number)}"


@contextmanager
def kunci_dokumen(kunci: str):
	"""One named lock per document number (create, kirim and clash marking serialise on it). Held until the caller
	has committed, else another connection would not see the row it must clash with. Not taken: the retryable error
	`_terapkan` already retries (`retest.TRIES`, then `bentrok`)."""
	nama = retest.nama_kunci(f"{frappe.local.site}:dok:{kunci}")
	if not retest._ambil_kunci(nama):
		raise frappe.QueryDeadlockError
	try:
		yield
	finally:
		retest._lepas_kunci(nama)


def tandai_bentrok(doc_name: str) -> str | None:
	"""Recompute `bentrok_dengan` for every Dokumen SPBE sharing this row's `nomor_kunci`, and for the rows that
	pointed at it: each live row (not deleted, not CANCELLED) but the oldest points at the oldest live one; the
	oldest, a cancelled or deleted row and a number no other live row holds point at nothing, so a mark goes away
	once its other row is cancelled or deleted (Abel 2026-12-20: it stayed for good). Answers the oldest other live
	row with the same number, None when there is none or this row is not live. Never deletes."""
	nk, status, hapus = frappe.db.get_value("Dokumen SPBE", doc_name, ["nomor_kunci", "status", "deleted_at"]) or (
		None, None, None,
	)
	# locking reads (latest committed rows): the request's REPEATABLE READ snapshot predates a clashing row another
	# connection committed while this one waited for the number's lock, and a plain SELECT would miss it
	kunci = {nk} if nk else set()
	kunci |= set(frappe.db.sql_list(
		"select nomor_kunci from `tabDokumen SPBE` where bentrok_dengan = %s and nomor_kunci is not null for update",
		doc_name,
	))
	jawab = None
	for k in sorted(kunci):
		baris = frappe.db.sql(
			"select name, status, deleted_at, bentrok_dengan from `tabDokumen SPBE` where nomor_kunci = %s "
			"order by creation asc, name asc for update",
			k,
			as_dict=True,
		)
		hidup = [b.name for b in baris if b.status != "CANCELLED" and not b.deleted_at]
		for b in baris:
			tujuan = hidup[0] if b.name in hidup[1:] else None
			if (b.bentrok_dengan or None) != tujuan:
				doc = frappe.get_doc("Dokumen SPBE", b.name, for_update=True)
				doc.bentrok_dengan = tujuan
				doc.flags.ignore_links = True  # the rows were just read under lock; a plain link read may not see them
				doc.save(ignore_permissions=True)  # a document save, so the change log and `modified` follow
		if k == nk and doc_name in hidup:
			jawab = next((n for n in hidup if n != doc_name), None)
	return jawab


# what the history shows of a document, in screen order: field -> label (Indonesian, like the page's columns)
RIWAYAT_FIELD = {
	"number": "Nomor", "type": "Jenis", "company_name": "Perusahaan", "plate": "Plat", "product": "Produk",
	"qty": "Jumlah",
	"valid_from": "Berlaku mulai", "valid_to": "Berlaku sampai", "status": "Status",
}


def label(kode: str) -> str:
	from bpt import setup

	return setup.TERJEMAHAN.get(kode, kode)


def _tampil(field: str, x) -> str:
	"""A stored or sent value as the screens show it: labels, never a code; empty as a dash."""
	if x is None or x == "":
		return "-"
	if field == "qty":
		# 0 is "no quantity given" (Abel 2026-12-16)
		return format(Decimal(str(x)).normalize(), "f") if Decimal(str(x)) else "-"
	if field in ("valid_from", "valid_to"):
		return frappe.utils.get_datetime(x).strftime("%d-%m-%Y %H:%M")
	return label(x) if field in ("product", "status") else str(x)


def selisih(lama: dict, baru: dict) -> list[dict]:
	"""`[{field, lama, baru}]` (labels) for each shown field that `baru` holds (not None) and that differs from `lama`."""
	hasil = []
	for f, nama in RIWAYAT_FIELD.items():
		if baru.get(f) is None:
			continue
		a, b = _tampil(f, lama.get(f)), _tampil(f, baru[f])
		if f == "company_name" and baru.get("company_id") not in (None, lama.get("company_id")) and a == b:
			# another company of the same name: shown with its code, so the entry says what changed
			a, b = f"{a} ({lama.get('company_code') or '-'})", f"{b} ({baru.get('company_code') or '-'})"
		if a != b:
			hasil.append({"field": nama, "lama": a, "baru": b})
	return hasil


def catat_riwayat(dokumen: str, asal: str, oleh: str, alasan: str, perubahan: list, waktu, nama: str | None = None) -> None:
	"""One Riwayat Dokumen SPBE row (the only writer besides `dokumen_spbe.ubah`); `perubahan` is labels only."""
	doc = frappe.new_doc("Riwayat Dokumen SPBE")
	doc.update(
		{"dokumen": dokumen, "asal": asal, "oleh": oleh, "alasan": alasan, "waktu": waktu, "perubahan": json.dumps(perubahan)}
	)
	doc.flags.bpt_riwayat = True
	doc.insert(ignore_permissions=True, set_name=nama or str(uuid.uuid7()))  # a UUID: the gate keys its copy by it


def _riwayat_gate(d: dict, lama: dict | None) -> bool:
	"""A dokumen item with `edited_at` newer than the last Gate history row of its document adds one (also when the
	item loses the `(updated_at, seq)` race: a losing edit stays recorded). True when it added a row. The last row is
	a locking read: a plain one sees this request's older snapshot."""
	n = d["nilai"]
	eid = n.get("edit_id")
	if eid:
		pemilik = frappe.db.get_value("Riwayat Dokumen SPBE", eid, "dokumen", for_update=True)
		if pemilik and pemilik != d["id"]:
			raise _Tolak("edit_id-lain")  # another document's history row: never written, never moved
		if pemilik:
			return False  # this edit is recorded already: a resent payload adds nothing
	if not n.get("edited_at") or (lama and lama.get("status") != "OPEN"):
		return False  # an edit of a row that is no longer OPEN (cancelled, consumed) is not a fix: nothing to record
	ult = frappe.db.sql(
		"select waktu from `tabRiwayat Dokumen SPBE` where dokumen = %s and asal = 'Gate' order by waktu desc limit 1 for update",
		d["id"],
	)
	if ult and ult[0][0] and ult[0][0] >= n["edited_at"]:
		return False
	catat_riwayat(
		d["id"], "Gate", n.get("edited_by_name") or "Gate", n.get("edit_reason") or "", selisih(lama or {}, n) if lama else [],
		n["edited_at"], eid,
	)
	return True


def _lebih_baru(d: dict, ada) -> bool:
	"""The contract's compare: the item's `(updated_at, seq)` above the stored pair."""
	return (d["updated_at"], d["seq"]) > (frappe.utils.get_datetime(ada.updated_at), ada.seq or 0)


def _pt_awak(jaga: frappe._dict, company_id: str) -> dict:
	"""A crew's company (contract 4.9): a Perusahaan SPBE of the caller's MOR it may read (MOR-made, its own SPBE's,
	or another gate's shared under C4, `master_spbe._boleh_baca`), else `perusahaan-tidak-ada` (temporary: the company
	may be later in the queue). Its stored code and name replace the sent display copies."""
	from bpt import master_spbe

	mor = frappe.db.get_value("SPBE", jaga.spbe, "mor")
	pt = mor and frappe.db.get_value("Perusahaan SPBE", {"name": company_id, "mor": mor}, ["spbe", "code", "nama", "dibagi_mor"], as_dict=True)
	if not pt or not master_spbe._boleh_baca(pt.spbe, jaga, mor, pt.dibagi_mor):
		raise _Tolak("perusahaan-tidak-ada")
	return {"company_code": pt.code, "company_name": pt.nama}


def _wajah(jaga: frappe._dict, d: dict, ada) -> bool:
	"""Whether the sending SPBE's PC has the crew's face, in `wajah_di` {spbe: {ada, pada}}: faces stay on each PC, so
	each gate of the MOR has its own answer. The newest report wins, apart from the crew's own `(updated_at, seq)`: a
	face changes without the crew changing, and a MOR-made or shared crew is not the PC's to write. True: changed."""
	punya, pada = (d["nilai"].get(k) for k in WAJAH)
	if punya is None or pada is None or ada.deleted_at:
		return False
	pada = str(min(pada, frappe.utils.now_datetime()))  # a clock ahead must not outrank every later report
	semua = frappe.parse_json(ada.wajah_di or "{}")
	lama = semua.get(jaga.spbe)
	if lama and lama["pada"] >= pada:
		return False
	semua[jaga.spbe] = {"ada": punya, "pada": pada}
	# not a change of the crew: `modified` stays, so no PC pulls it again
	frappe.db.set_value("Awak SPBE", d["id"], "wajah_di", json.dumps(semua), update_modified=False)
	return True


def lupa_wajah(kode: str) -> None:
	"""An SPBE's word on every crew's face goes when its PC does: the SPBE deleted (its code may be used again), or
	another PC activated, which may hold no face at all. Unknown until the PC reports again."""
	for n in frappe.get_all("Awak SPBE", {"wajah_di": ("like", f'%"{kode}"%')}, pluck="name"):
		semua = frappe.parse_json(frappe.db.get_value("Awak SPBE", n, "wajah_di", for_update=True) or "{}")
		semua.pop(kode, None)
		frappe.db.set_value("Awak SPBE", n, "wajah_di", json.dumps(semua), update_modified=False)


def _terhapus(dt: str, name) -> bool:
	"""Deleted on the cloud (bpt.hapus, bpt.bersihkan_spbe)? A locking read: a delete committed after this request's
	snapshot opened must be seen."""
	return bool(name and frappe.db.get_value("Deleted Document", {"deleted_doctype": dt, "deleted_name": name}, "name", for_update=True))


def _tulis(jaga: frappe._dict, d: dict) -> str:
	"""Apply one checked item (inside the caller's savepoint): `baru` or `sudah`, or _Tolak."""
	from bpt import master_spbe

	dt = JENIS[d["jenis"]]
	dok = dt == "Dokumen SPBE"
	awak = dt == "Awak SPBE"
	nilai = {k: v for k, v in d["nilai"].items() if k not in (*EDIT, *WAJAH)}  # the history's and `_wajah`'s
	kolom = ["spbe", "updated_at", "seq", *(["status"] if dok else []), *(["deleted_at"] if dok or dt == INDUK or dt in MASTER else [])]
	kolom += ["mor", "dibagi_mor", "wajah_di"] if awak else []
	ada = frappe.db.get_value(dt, d["id"], kolom, as_dict=True, for_update=True)
	if not ada:
		if _terhapus(dt, d["id"]) or (dt in ("Ketidaksesuaian SPBE", "Event Palang SPBE") and _terhapus(INDUK, nilai.get("visit_id"))):
			# it, or the visit it belongs to: the gate's later news must not bring it back, and a permanent refusal
			# would park the PC's queue
			return "sudah"
		if dok and nilai.get("sumber") == "Cloud":
			# a cloud-issued row the PC learned already exists here; a new one claiming that origin is a gate-typed
			# number dressed up as cloud-checked
			raise _Tolak("source-cloud")
		if dt == "Awak SPBE":
			nilai.update(_pt_awak(jaga, nilai["company_id"]))
		doc = frappe.new_doc(dt)
		doc.update(nilai)
		doc.spbe, doc.seq = jaga.spbe, d["seq"]
		if dt in MASTER:
			doc.mor = frappe.db.get_value("SPBE", jaga.spbe, "mor")  # a gate-made master belongs to its SPBE's MOR
			if dt == "Perusahaan SPBE":
				doc.status = "ACTIVE"
			master_spbe.tandai_dibagi(doc)
		if dok and d["nilai"].get("edited_at"):
			doc.diubah_di_gate = 1
		doc.insert(ignore_permissions=True, set_name=d["id"])
		if dok:
			_riwayat_gate(d, None)
			tandai_bentrok(d["id"])
		if dt == INDUK:
			catat_gr(jaga, doc)
		if awak:
			_wajah(jaga, d, frappe._dict())
		return "baru"
	wajah = False
	if awak and ada.mor and ada.mor == frappe.db.get_value("SPBE", jaga.spbe, "mor") and master_spbe._boleh_baca(ada.spbe, jaga, ada.mor, ada.dibagi_mor):
		wajah = _wajah(jaga, d, ada)
		if ada.spbe and ada.spbe != jaga.spbe:
			return "baru" if wajah else "sudah"  # another gate's shared crew: its face here, its data stays that gate's
	if not ada.spbe and dt in MASTER:
		# a MOR-made master (bpt.master_spbe): the cloud's row wins, a PC's older copy changes nothing but its face status
		return "baru" if wajah else "sudah"
	if ada.spbe != jaga.spbe:
		raise _Tolak("id-spbe-lain")  # a PC never writes another site's row
	if ada.get("deleted_at") and not nilai.get("deleted_at"):
		# a document or master deleted on the cloud (bpt.hapus), or a visit deleted at the gate (its stock rows are gone):
		# a later copy does not revive it
		return "sudah"
	# a crew locked too: another gate's `_wajah` moves no `modified`, a save of the older read would undo it
	doc = frappe.get_doc(dt, d["id"], for_update=dok or awak)
	if awak and not ada.seq and all((v is None and k != "consent_at") or v == doc.get(k) for k, v in nilai.items() if k not in ("code", "company_code", "company_name", "created_at", "updated_at")):
		# a crew the cloud made for this gate (an Admin SPBE's, or handed over), resent for its face alone: the PC stamps
		# its own pull time and code, and a save would turn the row into a tablet's
		# (null is "not known here", but a null consent_at is a withdrawal: the PC got the stored one by `tarik`)
		return "baru" if wajah else "sudah"
	# before the race: a losing edit stays recorded
	catat = dok and _riwayat_gate(d, {f: doc.get(f) for f in (*RIWAYAT_FIELD, "company_id", "company_code")})
	naik = dok and RANG_STATUS[nilai["status"]] > RANG_STATUS.get(ada.status, 0)
	if not _lebih_baru(d, ada):
		if not naik:
			return "baru" if wajah else "sudah"
		# the race is lost, the status rank wins: only the status moves, every other field stays the stored one
		doc.status = nilai["status"]
		doc.save(ignore_permissions=True)
		tandai_bentrok(d["id"])
		return "baru"
	if dok:
		# an older sender, or a status change without them, must not wipe what a cloud-made or gate-made row holds
		nilai = {k: v for k, v in nilai.items() if v is not None or k not in NAMA_JENIS["dokumen"].values()}
		nilai.pop("sumber", None)  # the origin is set at insert, never changed by a PC
		if not naik:
			nilai["status"] = ada.status  # never lowered
		if catat:
			doc.diubah_di_gate = 1
	if dt == "Awak SPBE":
		if nilai["company_id"] == doc.company_id:
			# the company was readable at insert; re-judging it after its gate switched off would stall the PC's queue
			# behind a temporary code forever
			nilai.update(company_code=doc.company_code, company_name=doc.company_name)
		else:
			nilai.update(_pt_awak(jaga, nilai["company_id"]))
	doc.update(nilai)
	doc.seq = d["seq"]
	if dt in MASTER:
		master_spbe.tandai_dibagi(doc)
	doc.save(ignore_permissions=True)
	if dok:
		tandai_bentrok(d["id"])
	if dt == INDUK:
		catat_gr(jaga, doc)
	return "baru"


def _terapkan(jaga: frappe._dict, d: dict) -> tuple[str, str | None]:
	"""One item in its own savepoint with `retest._simpan`'s retry: a unique clash (a parallel batch inserted the id)
	or a deadlock is tried again, `retest.TRIES` in all, then `bentrok`; another Frappe ValidationError is
	`validasi`, its message cleared. A `baru` is committed at once (the next item's savepoint starts clean)."""
	for coba in range(1, retest.TRIES + 1):
		sp = f"bpt_spbe_{secrets.token_hex(6)}"
		frappe.db.savepoint(sp)
		try:
			with ExitStack() as pegang:
				if d["jenis"] == "dokumen":
					# held through the commit: another SPBE's item for the same number must see this row
					pegang.enter_context(kunci_dokumen(nomor_kunci(d["nilai"]["type"], d["nilai"]["number"])))
				hasil = _tulis(jaga, d)
				frappe.db.release_savepoint(sp)
				if hasil == "baru":
					frappe.db.commit()
		except frappe.UniqueValidationError, frappe.DuplicateEntryError:
			frappe.db.rollback(save_point=sp)
			frappe.clear_messages()
			if coba == retest.TRIES:
				return "tolak", "bentrok"
			continue
		except frappe.QueryDeadlockError:
			# InnoDB rolled the transaction back: it held this item and the row locks of earlier `sudah` items (every
			# earlier `baru` was committed); releasing those is harmless, a `sudah` wrote nothing
			frappe.db.rollback()
			frappe.clear_messages()
			if coba == retest.TRIES:
				return "tolak", "bentrok"
			time.sleep(0.05 * coba)
			continue
		except _Tolak as e:
			frappe.db.rollback(save_point=sp)
			return "tolak", e.kode
		except frappe.ValidationError:
			frappe.db.rollback(save_point=sp)
			frappe.clear_messages()
			return "tolak", "validasi"
		return hasil, None


def proses(jaga: frappe._dict, kejadian: list) -> list[dict]:
	"""The batch after the envelope, under the SPBE's lock: check every item, then apply the valid ones in ascending
	`seq`. Answers one `{event_id, hasil, alasan?}` per item in the request's order (`event_id` only when
	well-shaped). One realtime publish when anything was `baru`, one audit line."""
	mulai = time.monotonic()
	hasil: list[dict | None] = [None] * len(kejadian)
	siap, ev, sq = [], set(), set()
	for i, k in enumerate(kejadian):
		d, alasan = periksa_kejadian(k)
		gema = k.get("event_id") if type(k) is dict else None
		gema = gema if type(gema) is str and POLA_ID.fullmatch(gema) else None
		if not alasan and d["event_id"] in ev:
			alasan = "event_id-ganda"
		elif not alasan and d["seq"] in sq:
			alasan = "seq-ganda"
		if alasan:
			# kept in seq order (contract 3.3): after the first temporary code it is `tunda`, never looked at; an
			# item without a usable seq sorts first and keeps its permanent code
			seq = k.get("seq") if type(k) is dict else None
			seq = seq if type(seq) is int and 1 <= seq <= SEQ_MAKS else 0
			siap.append((seq, i, {"event_id": gema, "tolak": alasan}))
			continue
		ev.add(d["event_id"])
		sq.add(d["seq"])
		siap.append((d["seq"], i, d))
	kunci = _kunci_harian(jaga.spbe)
	harian = int(frappe.cache.get(kunci) or 0)
	depan = frappe.utils.now_datetime() + timedelta(minutes=MENIT_MAJU)
	sementara, abaikan = False, 0
	for _, i, d in sorted(siap, key=lambda x: x[:2]):
		if sementara:
			jadi, alasan = "tolak", "tunda"
		elif "tolak" in d:
			jadi, alasan = "tolak", d["tolak"]
		elif "abaikan" in d:
			jadi, alasan = "sudah", None  # a retired jenis: the sender may forget it, nothing is stored
			abaikan += 1
		elif max(d["updated_at"], d["nilai"]["created_at"]) > depan:
			jadi, alasan = "tolak", "waktu-depan"
		elif harian >= jaga.harian:
			jadi, alasan = "tolak", "batas-harian"
		else:
			jadi, alasan = _terapkan(jaga, d)
		if jadi == "baru":
			harian += 1
			frappe.cache.incrby(kunci, 1)
			frappe.cache.expire(kunci, DETIK_HARIAN)
		sementara = sementara or alasan in SEMENTARA
		hasil[i] = {"event_id": d["event_id"], "hasil": jadi, **({"alasan": alasan} if alasan else {})}
	frappe.clear_messages()
	jumlah = {h: sum(x["hasil"] == h for x in hasil) for h in ("baru", "sudah", "tolak")}
	if jumlah["baru"]:
		utils.publish_spbe(jaga.spbe)  # sent at the final commit
	audit(
		hasil="ok", id=jaga.id, user=jaga.user, spbe=jaga.spbe, **jumlah, abaikan=abaikan,
		ms=round((time.monotonic() - mulai) * 1000),
	)
	return hasil


def audit(**isi) -> None:
	"""One JSON line per batch in sites/<site>/logs/bpt.spbe.log: counts, user, SPBE, ms; never a payload."""
	log = frappe.logger("bpt.spbe", max_size=10_000_000, file_count=10)
	log.setLevel(logging.INFO)
	log.info(json.dumps(isi, separators=(",", ":"), default=str))


def _kiriman_sah(versi, kejadian) -> bool:
	if not ((type(versi) is int and versi == VERSI) or versi == str(VERSI)):
		return False
	if type(kejadian) is not list or not 1 <= len(kejadian) <= BATAS_KEJADIAN:
		return False
	req = getattr(frappe.local, "request", None)
	if req is not None and (
		(req.content_length or 0) > retest.BODY_MAKS or len(req.get_data(cache=True) or b"") > retest.BODY_MAKS
	):
		return False
	return True


# untyped parameters, as perangkat.aktivasi: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def kirim(versi=None, kejadian=None, **kwargs):
	from bpt import perangkat

	# the batch lives on in the bound arguments only, and a stray error is a 417, never a 5xx with them in its frames
	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, _kirim, versi, kejadian)


def _kirim(versi, kejadian):
	"""Inside `perangkat._tanpa_galat`: our refusals pass, anything else escaping here is cut to a 417."""
	jaga = _jaga()
	if not _kiriman_sah(versi, kejadian):
		audit(hasil="tolak:parameter", id=jaga.id, user=jaga.user, spbe=jaga.spbe)
		frappe.throw(f"Parameter tidak valid. ID {jaga.id}", frappe.ValidationError)
	kunci, dipegang = retest.nama_kunci("spbe:" + jaga.spbe), False
	try:
		# nothing written yet: committed first, so the lock's holder sees what the last batch of this SPBE committed
		frappe.db.commit()
		if not retest._ambil_kunci(kunci):
			replikasi.audit_terbatas("spbe-sibuk", jaga.user, hasil="sibuk", id=jaga.id, user=jaga.user, spbe=jaga.spbe)
			frappe.local.response.http_status_code = 503
			return {"versi": VERSI, "id": jaga.id, "kode": "sibuk", "hasil": []}
		dipegang = True
		hasil = proses(jaga, kejadian)
		frappe.db.commit()
	except Exception as e:
		# never Frappe's 500 (its error log keeps the frames' locals); every earlier `baru` was committed and stays
		frappe.db.rollback()
		frappe.clear_messages()
		audit(hasil="galat", id=jaga.id, user=jaga.user, spbe=jaga.spbe, galat=retest._kode_galat(e))
		frappe.throw(f"Gagal memproses. ID {jaga.id}", frappe.ValidationError)
	finally:
		if dipegang:
			retest._lepas_kunci(kunci)  # the named lock never outlives the batch
	return {"versi": VERSI, "id": jaga.id, "hasil": hasil}


# ---------- SPA/LO to the PC SPBE (contract 4.8a): `tarik_dokumen`, `cek_dokumen` ----------

# a pulled item: the section 4.8 keys (no `site_id`, no edit fields) plus `conflict` and `riwayat`
KUNCI_ITEM = (
	*("id", "created_at", "updated_at", "deleted_at", "type", "number", "company_id", "vehicle_id", "qty", "uom"),
	*("product", "valid_from", "valid_to", "status", "erp_ref", "company_code", "company_name", "plate", "source"),
	*("created_by_name", "reason", "cloud_checked", "conflict", "riwayat"),
)
KOLOM_TARIK = (
	*("name", "modified", "created_at", "updated_at", "deleted_at", "type", "number", "company_id", "vehicle_id"),
	*("qty", "uom", "product", "valid_from", "valid_to", "status", "erp_ref", "company_code", "company_name", "plate"),
	*("sumber", "dibuat_oleh", "alasan", "cek_cloud", "bentrok_dengan"),
)
# opaque to the PC: "<modified, ISO without zone>|<name>"
POLA_KURSOR = re.compile(
	r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?)\|([0-9A-Za-z-]{1,140})", re.ASCII
)
ASAL_KODE = {"Cloud": "CLOUD", "Gate": "GATE"}  # Riwayat Dokumen SPBE.asal -> wire
SUMBER_KODE = {v: k for k, v in SPEK["dokumen"]["source"][0][1].items()}  # stored label -> wire
# a simulated mySAP document is a cloud one to the gate (its source CHECK takes CLOUD and GATE only); the gate tells it
# apart by `created_by_name` "Simulasi mySAP (...)" (dokumen_spbe.simulasi)
SUMBER_KODE["Simulasi mySAP"] = "CLOUD"
SUMBER_KODE["Import Excel"] = "CLOUD"  # imported from a mySAP export; drafts are never pulled (belum_lengkap)


def _tolak_parameter(jaga: frappe._dict, aksi: str) -> None:
	audit(hasil="tolak:parameter", aksi=aksi, id=jaga.id, user=jaga.user, spbe=jaga.spbe)
	frappe.throw(f"Parameter tidak valid. ID {jaga.id}", frappe.ValidationError)


def _batas_tarik(batas):
	"""1..TARIK_MAKS as an int or its digits (a form post); None for anything else."""
	if type(batas) is str and batas.isascii() and batas.isdigit() and len(batas) <= 4:
		batas = int(batas)
	return batas if type(batas) is int and 1 <= batas <= TARIK_MAKS else None


def _kursor(kursor) -> tuple | None:
	"""() for the start, (modified, name) for a well-formed cursor, None for anything else."""
	if kursor in (None, ""):
		return ()
	m = POLA_KURSOR.fullmatch(kursor) if type(kursor) is str and len(kursor) <= 200 else None
	if not m:
		return None
	try:
		return datetime.fromisoformat(m.group(1)), m.group(3)
	except ValueError:
		return None


def _riwayat_halaman(nama: list) -> dict:
	"""{document: its newest RIWAYAT_MAKS history rows as wire dicts, newest first}, one query for the whole page."""
	if not nama:
		return {}
	baris = frappe.db.sql(
		"select name, dokumen, waktu, oleh, asal, alasan, perubahan from ("
		"select name, dokumen, waktu, oleh, asal, alasan, perubahan, row_number() over "
		"(partition by dokumen order by waktu desc, name desc) as urut from `tabRiwayat Dokumen SPBE` where dokumen in %s"
		") r where urut <= %s order by dokumen, waktu desc, name desc",
		(tuple(nama), RIWAYAT_MAKS),
		as_dict=True,
	)
	hasil: dict[str, list] = {}
	for r in baris:
		try:
			ubah = json.loads(r.perubahan or "[]")
		except ValueError:
			ubah = []
		hasil.setdefault(r.dokumen, []).append(
			{
				"id": r.name, "at": _iso(r.waktu), "by_name": r.oleh or "", "origin": ASAL_KODE.get(r.asal, "GATE"),
				"reason": r.alasan or "", "changes": ubah if type(ubah) is list else [],
			}
		)
	return hasil


def _item(d, riwayat: dict) -> dict:
	"""One stored Dokumen SPBE as the section 4.8 item (codes, decimal text, zoned times) plus `conflict`, `riwayat`.
	A row with no origin was typed at a gate before the field existed: GATE."""
	sumber = SUMBER_KODE.get(d.sumber, "GATE")
	return {
		"id": d.name, "created_at": _iso(d.created_at), "updated_at": _iso(d.updated_at), "deleted_at": _iso(d.deleted_at),
		"type": d.type, "number": d.number, "company_id": d.company_id, "vehicle_id": d.vehicle_id or None,
		"qty": format(Decimal(str(d.qty or 0)).quantize(Decimal("0.001")), "f"), "uom": d.uom, "product": d.product,
		"valid_from": _iso(d.valid_from), "valid_to": _iso(d.valid_to), "status": d.status, "erp_ref": d.erp_ref or None,
		"company_code": d.company_code, "company_name": d.company_name, "plate": d.plate or None,
		"source": sumber, "created_by_name": d.dibuat_oleh or None,
		"reason": d.alasan or (ALASAN_LAMA if sumber == "GATE" else None),
		"cloud_checked": d.cek_cloud == "Sudah dicek", "conflict": bool(d.bentrok_dengan),
		"riwayat": riwayat.get(d.name, []),
	}


def potong_settle(baris: list, batas: int, garis) -> tuple[list, bool, object]:
	"""Split a page read as `batas + 1` rows in `modified` order at the settle line `garis` (now - SETTLE): (the page,
	`ada_lagi`, the last settled row or None). Rows younger than SETTLE are sent at once, but the cursor never passes
	one: a transaction still open (lock waits included) may commit a row with an earlier `modified` than one already
	sent, which a strict cursor past it would skip for good. So the fresh tail comes again on every pull until it
	settles (the PC upserts by id), at most `batas` rows of it, and only settled rows beyond the page make `ada_lagi`,
	or agen-lokasi would pull every 2 s for up to SETTLE."""
	ada_lagi = len(baris) > batas and baris[batas].modified < garis
	baris = baris[:batas]
	endap = [b for b in baris if b.modified < garis]
	return baris, ada_lagi, (endap[-1] if endap else None)


def _tarik(jaga: frappe._dict, kursor, batas) -> dict:
	"""The page after `kursor` of the caller's own SPBE's SPA/LO (deleted and cancelled included), by (modified,
	name). Reads `batas + 1` rows for `ada_lagi`; the cursor stops at the settle line (`potong_settle`). Writes
	nothing."""
	batas, posisi = _batas_tarik(batas), _kursor(kursor)
	if batas is None or posisi is None:
		_tolak_parameter(jaga, "tarik")
	syarat, nilai = "", [jaga.spbe, JENIS_TARIK]
	if posisi:
		syarat += " and (modified > %s or (modified = %s and name > %s))"
		nilai += [posisi[0], posisi[0], posisi[1]]
	baris = frappe.db.sql(
		# an Excel draft (belum_lengkap) stays on the cloud: the gate skips a row without company, product or validity;
		# completing it moves `modified`, so the next pull sends it
		f"select {', '.join(f'`{k}`' for k in KOLOM_TARIK)} from `tabDokumen SPBE` "
		f"where spbe = %s and type in %s and belum_lengkap = 0{syarat} order by modified asc, name asc limit %s",
		(*nilai, batas + 1),
		as_dict=True,
	)
	baris, ada_lagi, endap = potong_settle(baris, batas, frappe.utils.now_datetime() - timedelta(seconds=SETTLE))
	riwayat = _riwayat_halaman([d.name for d in baris])
	akhir = f"{endap.modified.isoformat()}|{endap.name}" if endap else (kursor or "")
	audit(hasil="ok", aksi="tarik", id=jaga.id, user=jaga.user, spbe=jaga.spbe, jumlah=len(baris), ada_lagi=ada_lagi)
	return {
		"versi": VERSI, "dokumen": [_item(d, riwayat) for d in baris], "kursor": akhir, "ada_lagi": ada_lagi,
		"waktu_server": _iso(frappe.utils.now_datetime()),
	}


def _cek(jaga: frappe._dict, type, number) -> dict:
	"""Is this SPA/LO number live at any SPBE? Live and keyed as `dokumen_spbe.buat`'s duplicate check (not
	CANCELLED, not deleted, `nomor_kunci`). The oldest live row answers: a newer one with the number is the clash
	(`tandai_bentrok`). Only the SPBE's name, never the company, vehicle or maker. The log gets the type and the result,
	never the number. `belum_lengkap`: the oldest live row is an Import Excel draft the gate never pulls (Abel
	2026-12-22), so the tablet says so instead of waiting for it."""
	if type not in JENIS_TARIK:
		_tolak_parameter(jaga, "cek")
	try:
		_teks("number", number, 1, NO_DOK[2])
	except _Tolak:
		_tolak_parameter(jaga, "cek")
	ada = frappe.db.sql(
		"select spbe, status, belum_lengkap from `tabDokumen SPBE` where nomor_kunci = %s and status != 'CANCELLED' "
		"and deleted_at is null order by creation asc, name asc limit 1",
		nomor_kunci(type, number),
		as_dict=True,
	)
	hasil = {"ada": bool(ada), "di_spbe_ini": False, "status": None, "spbe_nama": None, "belum_lengkap": False}
	if ada:
		hasil.update(
			di_spbe_ini=ada[0].spbe == jaga.spbe, status=ada[0].status, belum_lengkap=bool(ada[0].belum_lengkap),
			spbe_nama=frappe.db.get_value("SPBE", ada[0].spbe, "nama_spbe") or ada[0].spbe,
		)
	audit(hasil="ok", aksi="cek", id=jaga.id, user=jaga.user, spbe=jaga.spbe, jenis=type, ada=hasil["ada"])
	return hasil


# untyped parameters, as kirim: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def tarik_dokumen(kursor=None, batas=TARIK_MAKS, **kwargs):
	"""Contract 4.8a: the PC SPBE pulls its own SPBE's SPA/LO page by page."""
	from bpt import perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, lambda: _tarik(_jaga("tarik"), kursor, batas))


@frappe.whitelist(methods=["POST"])
def cek_dokumen(type=None, number=None, **kwargs):
	"""Contract 4.8a: is a number the gate does not know live anywhere in the cloud?"""
	from bpt import perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, lambda: _cek(_jaga("cek"), type, number))


# ---------- the SPBE's stock book (Mutasi Stok SPBE, kg): GR from a BAST, GI from the door `gi` ----------

KG_PRODUK = {"LPG_3KG": Decimal("3"), "LPG_5_5KG": Decimal("5.5"), "LPG_12KG": Decimal("12"), "LPG_50KG": Decimal("50")}
STOK = "Mutasi Stok SPBE"


def _mutasi(spbe: str, jenis: str, visit_id: str):
	"""The stored GR or GI of one visit at one SPBE (a locking read: the visit's named lock is held)."""
	return frappe.db.get_value(STOK, {"spbe": spbe, "jenis": jenis, "visit_id": visit_id}, ["name", "kg"], as_dict=True, for_update=True)


def _tulis_mutasi(spbe: str, jenis: str, visit_id: str, **isi) -> str:
	doc = frappe.get_doc(
		{"doctype": STOK, "spbe": spbe, "mor": frappe.db.get_value("SPBE", spbe, "mor"), "jenis": jenis, "visit_id": visit_id, **isi}
	)
	doc.flags.bpt_stok = True
	doc.insert(ignore_permissions=True)
	return doc.name


def catat_gr(jaga: frappe._dict, visit) -> None:
	"""A visit carrying a BAST's kg (skid tank unloaded, the SOP's 6.3) books one GR for it, once. A later BAST with
	another kg (a typo fixed) moves the same GR, never books a second. Runs inside `_tulis`'s savepoint."""
	if visit.get("deleted_at"):  # deleted at the gate (a Developer, 2026-12-24): its GR and GI leave the book too
		for m in frappe.get_all(STOK, {"spbe": jaga.spbe, "visit_id": visit.name}, ["name", "jenis", "kg"]):
			frappe.delete_doc(STOK, m.name, ignore_permissions=True, flags={"bpt_stok": True})  # Deleted Document keeps it
			audit(hasil="ok", aksi="stok-hapus", id=jaga.id, user=jaga.user, spbe=jaga.spbe, visit=visit.name, mutasi=m.name, jenis=m.jenis, kg=str(m.kg))
		return
	if not visit.get("bast_kg"):
		return
	with kunci_dokumen(f"stok:{visit.name}"):
		ada = _mutasi(jaga.spbe, "GR", visit.name)
		kg = float(visit.bast_kg)
		if ada:
			if float(ada.kg or 0) != kg:
				d = frappe.get_doc(STOK, ada.name)
				d.kg, d.document_number, d.flags.bpt_stok = kg, visit.bast_number, True
				d.save(ignore_permissions=True)
			return
		_tulis_mutasi(
			jaga.spbe, "GR", visit.name, waktu=visit.bast_at or frappe.utils.now_datetime(), product="LPG_BULK", kg=kg,
			document_number=visit.bast_number, plate=visit.plate, sumber="BAST manual" if visit.get("bast_manual") else "BAST",
		)


GI_DIHAPUS = "GI-DIHAPUS"  # the GI number answered for a deleted visit


def _gi(jaga: frappe._dict, visit_id, product, qty, document_number=None, plate=None) -> dict:
	"""Post the Good Issue of an agent truck leaving (SOP 6.9.4): cylinders x their size, in kg, out of the SPBE's
	stock book. Idempotent per visit: a resend answers the same GI number with `sudah`. The visit need not have reached
	the cloud yet (the PC's outbox may lag); if it has, it must be this SPBE's. A negative balance is allowed: filling
	happens inside the SPBE and never passes the gate, so the book never blocks a truck."""
	if type(visit_id) is not str or not POLA_ID.fullmatch(visit_id) or product not in KG_PRODUK:
		_tolak_parameter(jaga, "gi")
	if type(qty) is str and qty.isascii() and qty.isdigit() and len(qty) <= 6:
		qty = int(qty)
	if type(qty) is not int or not 1 <= qty <= 100000:
		_tolak_parameter(jaga, "gi")
	try:
		nomor = _teks("document_number", document_number, 1, NO_DOK[2]) if document_number not in (None, "") else None
		plat = _teks("plate", plate, 1, PLAT[2]) if plate not in (None, "") else None
	except _Tolak:
		_tolak_parameter(jaga, "gi")
	milik = frappe.db.get_value(INDUK, visit_id, "spbe")
	if milik and milik != jaga.spbe:
		_tolak_parameter(jaga, "gi")
	kg = KG_PRODUK[product] * qty
	if frappe.db.get_value(INDUK, visit_id, "deleted_at") if milik else _terhapus(INDUK, visit_id):
		# nothing to book for a deleted visit, but the truck still has to leave: an answer, not a refusal
		audit(hasil="ok", aksi="gi", id=jaga.id, user=jaga.user, spbe=jaga.spbe, gi=GI_DIHAPUS, jadi="sudah")
		return {"versi": VERSI, "hasil": "sudah", "gi_number": GI_DIHAPUS, "kg": format(Decimal(kg).quantize(Decimal("0.001")), "f")}
	with kunci_dokumen(f"stok:{visit_id}"):
		lain = frappe.db.get_value(STOK, {"jenis": "GI", "visit_id": visit_id, "spbe": ("!=", jaga.spbe)}, "name")
		if lain:
			_tolak_parameter(jaga, "gi")
		ada = _mutasi(jaga.spbe, "GI", visit_id)
		if ada:
			hasil = "sudah"
			nama = ada.name
			kg = Decimal(str(ada.kg))
		else:
			nama = _tulis_mutasi(
				jaga.spbe, "GI", visit_id, waktu=frappe.utils.now_datetime(), product=product, cylinders=qty, kg=float(kg),
				document_number=nomor, plate=plat, sumber="Gate",
			)
			frappe.db.commit()
			hasil = "baru"
	audit(hasil="ok", aksi="gi", id=jaga.id, user=jaga.user, spbe=jaga.spbe, gi=nama, jadi=hasil)
	return {"versi": VERSI, "hasil": hasil, "gi_number": nama, "kg": format(Decimal(kg).quantize(Decimal("0.001")), "f")}


@frappe.whitelist(methods=["POST"])
def gi(visit_id=None, product=None, qty=None, document_number=None, plate=None, **kwargs):
	"""SOP 6.9.4: the gate asks the cloud ("PAS ERP", Abel 2026-12-17) to post an agent truck's Good Issue."""
	from bpt import perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, lambda: _gi(_jaga("gi"), visit_id, product, qty, document_number, plate))


# master data (bpt.master_spbe; master-spbe design section 3): untyped parameters, as kirim
@frappe.whitelist(methods=["POST"])
def tarik_master(kursor=None, batas=TARIK_MAKS, **kwargs):
	"""The PC SPBE pulls its MOR's companies, vehicles, crews and active tags page by page."""
	from bpt import master_spbe, perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, lambda: master_spbe.tarik(_jaga("master"), kursor, batas))


@frappe.whitelist(methods=["POST"])
def cari(tid=None, epc=None, plate=None, **kwargs):
	"""An unknown tag (TID + EPC, or an EPC alone for a TID-less tag) or plate at the gate: registered in which MOR, which truck and crew."""
	from bpt import master_spbe, perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, lambda: master_spbe.cari(_jaga("cari"), tid, epc, plate))


@frappe.whitelist(methods=["POST"])
def daftar_tag(vehicle_id=None, tid=None, epc=None, oleh=None, sisi=None, **kwargs):
	"""Our team binds a truck's RFID tag (EPC key, TID optional, side SOPIR/KENEK optional) from the gate's developer page."""
	from bpt import master_spbe, perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, lambda: master_spbe.daftar_tag(_jaga("tag"), vehicle_id, tid, epc, oleh, sisi))


# ---------- the gate CCTV photo door `bpt.spbe.unggah_foto` (spec 2026-12-21-spbe-foto-gate-twin, section 2) ----------

FOTO_MAKS = 200 * 1024  # bytes of one photo: the gate sends a 960 px WebP of about 50 KB
FOTO_BADAN_MAKS = FOTO_MAKS + 16 * 1024  # the whole multipart body
FOTO_SISI = 1920  # pixels at most on either side, read from the WebP header before Pillow opens it
FOTO_HARIAN = 2000  # photos stored per SPBE per day (site config `bpt_spbe_foto_harian`): two per visit, a busy SPBE
FOTO_JENIS = {"masuk": "foto_masuk", "keluar": "foto_keluar"}
# a gate event's photos (`event_id`), under their own daily budget so they never use up the visits'
FOTO_KEJADIAN = {"cctv": "foto_cctv", "plat": "foto_plat"}
FOTO_KEJADIAN_HARIAN = 500  # per SPBE per day (site config `bpt_spbe_foto_kejadian_harian`)
POLA_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _kunci_foto(spbe: str) -> str:
	return frappe.cache.make_key(f"bpt_spbe_foto_harian:{spbe}:{frappe.utils.today()}")


def _kunci_foto_kejadian(spbe: str) -> str:
	return frappe.cache.make_key(f"bpt_spbe_foto_kejadian_harian:{spbe}:{frappe.utils.today()}")


def _foto_berkas() -> bytes | None:
	"""Exactly one file part `berkas`, read up to FOTO_MAKS + 1 bytes; None when the request is not that shape."""
	req = getattr(frappe.local, "request", None)
	if req is None or (req.content_length or 0) > FOTO_BADAN_MAKS:
		return None
	files = req.files
	if set(files) != {"berkas"} or len(files.getlist("berkas")) != 1:
		return None
	return files["berkas"].stream.read(FOTO_MAKS + 1)


def _ukuran_webp(isi: bytes) -> tuple[int, int] | None:
	"""Width and height from a WebP's first chunk (VP8, VP8L or VP8X), None when it is not one of them. Read before
	Pillow opens the file: its decoder reserves the canvas in `open`, so a small file declaring a huge one must never
	reach it (the `kamera._webp_sah` lesson, leak hunt 2026-12-02)."""
	if len(isi) < 30 or isi[:4] != b"RIFF" or isi[8:12] != b"WEBP":
		return None
	jenis = isi[12:16]
	if jenis == b"VP8 " and isi[23:26] == b"\x9d\x01\x2a":
		return int.from_bytes(isi[26:28], "little") & 0x3FFF, int.from_bytes(isi[28:30], "little") & 0x3FFF
	if jenis == b"VP8L" and isi[20] == 0x2F:
		u = int.from_bytes(isi[21:25], "little")
		return (u & 0x3FFF) + 1, ((u >> 14) & 0x3FFF) + 1
	if jenis == b"VP8X":
		return int.from_bytes(isi[24:27], "little") + 1, int.from_bytes(isi[27:30], "little") + 1
	return None


def _foto_sah(isi: bytes) -> str | None:
	"""None for a WebP within FOTO_SISI on both sides that decodes, else the refusal code."""
	from PIL import Image

	ukuran = _ukuran_webp(isi)
	if ukuran is None:
		return "foto-format"
	if max(ukuran) > FOTO_SISI or min(ukuran) < 1:
		return "foto-piksel"
	try:
		img = Image.open(io.BytesIO(isi))
		if img.format != "WEBP" or (img.width, img.height) != ukuran:
			return "foto-format"
		img.load()
	except Exception:
		return "foto-format"
	return None


# Frappe's form load lists a record's attachments with get_all (no File hook): an SPBE's owner and operator, who read
# the visit, got the gate photo's File name and URL (leak hunt 2026-12-21). hooks.py override_whitelisted_methods.
@frappe.whitelist()
def form_muat(doctype, name):
	"""`frappe.desk.form.load.getdoc`, then the gate photos out of its docinfo for who may not see them."""
	from frappe.desk.form import load

	load.getdoc(doctype, name)
	_saring_docinfo()


@frappe.whitelist()
def form_info(doc=None, doctype=None, name=None):
	"""`frappe.desk.form.load.get_docinfo`, with `form_muat`'s cut."""
	from frappe.desk.form import load

	load.get_docinfo(doc, doctype, name)
	_saring_docinfo()


def _saring_docinfo() -> None:
	from bpt import cctv

	info = frappe.response.get("docinfo")
	# folded: MariaDB matches "kunjungan spbe" as typed (leak hunt 2026-12-21)
	diminta = str((info or {}).get("doctype") or "").casefold()
	dt = next((d for d in cctv.FOTO_DT if d.casefold() == diminta), None)
	if dt and not cctv.boleh_lihat(frappe.db.get_value(dt, info.get("name"), "spbe")):
		# a visit's or a gate event's only attachments are its photos (unggah_foto, spbe_live)
		info["attachments"] = []
		info["attachment_logs"] = []


def _foto_ditolak(isi: bytes | None, sha256) -> str | None:
	"""None for a photo this door may store, else the refusal code: its shape, size, SHA-256, then the WebP itself."""
	if isi is None or type(sha256) is not str or not POLA_SHA.fullmatch(sha256):
		return "parameter"
	if len(isi) > FOTO_MAKS:
		return "foto-besar"
	if not hmac.compare_digest(hashlib.sha256(isi).hexdigest(), sha256):
		return "foto-sidik"
	return _foto_sah(isi)


def _unggah_foto(visit_id, jenis, sha256, event_id) -> dict:
	from bpt import kejadian

	jaga = _jaga("foto" if event_id is None else "foto_kejadian")
	# which record the photo belongs to; both ids or none is refused below
	if event_id is None:
		dt, induk, fields, kunci_harian = INDUK, visit_id, FOTO_JENIS, _kunci_foto
		config, bawaan, belum, terhapus = "bpt_spbe_foto_harian", FOTO_HARIAN, "visit-tidak-ada", "deleted_at"
	else:
		dt, induk, fields, kunci_harian = kejadian.DT, event_id, FOTO_KEJADIAN, _kunci_foto_kejadian
		config, bawaan = "bpt_spbe_foto_kejadian_harian", FOTO_KEJADIAN_HARIAN
		belum, terhapus = "kejadian-tidak-ada", "null"  # an event has no soft delete

	def jawab(hasil, alasan=None, **lain):
		audit(hasil=f"foto:{hasil}", alasan=alasan, aksi="foto", id=jaga.id, user=jaga.user, spbe=jaga.spbe, **lain)
		return {"versi": VERSI, "id": jaga.id, "hasil": hasil, **({"alasan": alasan} if alasan else {})}

	harian = _angka_config(config, bawaan)
	if harian is None:
		replikasi.tolak_terbatas("spbe:foto-harian-config", user=jaga.user, path=replikasi.jalur())
	isi = _foto_berkas()
	if (
		(visit_id is None) == (event_id is None)
		or type(induk) is not str
		or not POLA_ID.fullmatch(induk)
		or type(jenis) is not str
		or jenis not in fields
	):
		# a permanent answer, not a 417: the agent acks it and logs it, never retries a broken item forever
		return jawab("tolak", "parameter")
	if salah := _foto_ditolak(isi, sha256):
		return jawab("tolak", salah)
	kunci = kunci_harian(jaga.spbe)
	if int(frappe.cache.get(kunci) or 0) >= harian:
		return jawab("tunda", "batas-harian")  # temporary: tomorrow's budget takes it
	field = fields[jenis]
	siapa = {"visit" if dt == INDUK else "kejadian": induk}  # for the audit line
	# a fresh snapshot, then the record locked so two uploads of one photo take turns
	frappe.db.commit()
	try:
		v = frappe.db.sql(
			f"select name, spbe, {terhapus} as dihapus, `{field}` as foto from `tab{dt}` where name = %s for update",
			induk,
			as_dict=True,
		)
	except frappe.QueryTimeoutError, frappe.QueryDeadlockError:
		frappe.db.rollback()
		return jawab("tunda", "sibuk")
	if not v and _terhapus(dt, induk):
		return jawab("sudah", **siapa)  # deleted on the cloud (bpt.hapus): the PC may forget its photo
	if not v or v[0].dihapus:  # not here yet (still in the PC's outbox), or deleted: no live data (HIDUP)
		return jawab("tunda", belum)
	if v[0].spbe != jaga.spbe:
		return jawab("tolak", "spbe-lain")
	if v[0].foto:
		return jawab("sudah", **siapa)
	f = frappe.get_doc(
		{
			"doctype": "File",
			# a random tail: never a guessable URL (the SPK pattern)
			"file_name": f"gate-{jenis}-{induk}-{secrets.token_hex(6)}.webp",
			"attached_to_doctype": dt,
			"attached_to_name": induk,
			"attached_to_field": field,
			"is_private": 1,  # served only to who passes cctv.boleh_foto (BerkasKunci.is_downloadable)
			"content": isi,
		}
	).insert(ignore_permissions=True)
	# `foto_*` never goes to the copy (`tidak` in skema, events not replicated) and `modified` must not move: no change log
	frappe.db.set_value(dt, induk, field, f.file_url, update_modified=False)
	frappe.db.commit()
	frappe.cache.incrby(kunci, 1)
	frappe.cache.expire(kunci, DETIK_HARIAN)
	utils.publish_spbe(jaga.spbe, kejadian=dt == kejadian.DT)
	return jawab("ok", jenis=jenis, **siapa)


# untyped parameters, as kirim: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def unggah_foto(visit_id=None, jenis=None, sha256=None, event_id=None, **kwargs):
	"""One gate photo, multipart: form fields `visit_id` with `jenis` (masuk, keluar), a visit the PC sent through
	`kirim` (kontrak-spbe-v1 section 12), or `event_id` with `jenis` (cctv, plat), an event sent through
	`kejadian.terima` (kontrak-kejadian-v1 section 6); `sha256`, the file part `berkas`. Answer
	`{versi, id, hasil, alasan?}`."""
	from bpt import perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, _unggah_foto, visit_id, jenis, sha256, event_id)


# ---------- Data Kendaraan (the page `data-kendaraan`) ----------

# the page's roles; a Pemantau SPBE reads the SPBEs picked for it (2026-12-31), every SPBE-site role (owner, operator, Admin SPBE) reads its own SPBE's (Task 7, 2026-11-24). Taken
# from `peran.PERAN_SPBE`: a list typed here left Admin SPBE out until v0.0.155
PERAN_DATA = ("System Manager", peran.PERTAMINA, peran.PERTAMINA_MOR, *peran.PERAN_SPBE, peran.PEMANTAU_SPBE)
KUNJUNGAN_MAKS = 200  # newest visits by gate_in_at
KENDARAAN_MAKS = 500
HIDUP = {"deleted_at": ("is", "not set")}  # a row the PC deleted (contract 4) is no live data
KOLOM_KUNJUNGAN = (
	*("name", "plate", "company_name", "driver_name", "vehicle_type", "state", "gate_in_at", "gate_out_at"),
	*("document_type", "document_number", "penanda", "in_attempt_id", "out_attempt_id", "document_id"),
	# the gate CCTV photos, blanked for anyone outside the CCTV Gate rule (`cctv.boleh_lihat`), and SPBE Live's pill
	*("foto_masuk", "foto_keluar", "simulasi"),
)
FOTO = ("foto_masuk", "foto_keluar")
# a visit's document, shown when its Dokumen cell is clicked (Abel 2026-11-16). Gate data only: no product, quantity
# or GR/GI. Cylinder figures belong to the SPBE's own system, BPT's to BPT (Samuel 2026-11-16)
KOLOM_DOKUMEN = ("name", "type", "number", "status", "valid_from", "valid_to", "company_name", "plate")


@frappe.whitelist(methods=["GET"])
def data(spbe: str | None = None) -> dict:
	"""One SPBE's visits (with their overrides) and vehicles for the Data Kendaraan page. Every read is
	`frappe.get_list`, so `peran.kondisi_spbe`/`kondisi_data_spbe` scope it (Pertamina every SPBE, a MOR user its
	MOR's, an SPBE's owner, operator and Admin SPBE the gate rows linked to their own SPBE site). A `spbe` the user cannot read answers the same shape with empty lists, never an error. Values come back
	as stored (`&`, quotes): the page escapes them."""
	if not set(frappe.get_roles()) & set(PERAN_DATA):
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	daftar = frappe.get_list("SPBE", fields=["name", "nama_spbe", "mor"], order_by="name asc", limit_page_length=0)
	nama = {s.name for s in daftar}
	if spbe in (None, ""):
		pilih = daftar[0].name if daftar else None
	else:
		pilih = spbe if isinstance(spbe, str) and spbe in nama else None
	from bpt import hapus

	hasil = {"spbe": daftar, "pilih": pilih, "kunjungan": [], "kendaraan": [], "bisa_hapus": hapus.boleh()}
	if not pilih:
		return hasil
	kunjungan = frappe.get_list(
		"Kunjungan SPBE",
		filters={"spbe": pilih, **HIDUP},
		fields=list(KOLOM_KUNJUNGAN),
		order_by="gate_in_at desc",
		limit_page_length=KUNJUNGAN_MAKS,
	)
	upaya = {a for k in kunjungan for a in (k.in_attempt_id, k.out_attempt_id) if a}
	per_upaya: dict[str, list] = {}
	if upaya:
		for o in frappe.get_list(
			"Override SPBE",
			filters={"spbe": pilih, "attempt_id": ("in", list(upaya)), **HIDUP},
			fields=["attempt_id", "hold_code", "action"],
			order_by="creation asc",
			limit_page_length=0,
		):
			per_upaya.setdefault(o.attempt_id, []).append({"hold_code": o.hold_code, "action": o.action})
	dok_id = list({k.document_id for k in kunjungan if k.document_id})
	dokumen = {
		d.name: d
		for d in (
			frappe.get_list(
				"Dokumen SPBE", filters={"spbe": pilih, "name": ("in", dok_id), **HIDUP}, fields=list(KOLOM_DOKUMEN),
				limit_page_length=0,
			)
			if dok_id
			else []
		)
	}
	from bpt import cctv

	lihat = cctv.boleh_lihat(pilih)
	for k in kunjungan:
		if not lihat:
			k.update(dict.fromkeys(FOTO, None))
		k["override"] = per_upaya.get(k.pop("in_attempt_id"), []) + per_upaya.get(k.pop("out_attempt_id"), [])
		d = dokumen.get(k.pop("document_id"))
		k["dokumen"] = {x: v for x, v in d.items() if x != "name"} if d else None
	hasil["kunjungan"] = kunjungan
	# the SPBE's MOR's vehicles: a vehicle belongs to a MOR (Abel 2026-12-16); KIR is hidden for now
	mor = next((x.mor for x in daftar if x.name == pilih), None)
	hasil["kendaraan"] = frappe.get_list(
		"Kendaraan SPBE",
		filters={"mor": mor or "", **HIDUP},
		fields=["plate_display", "company_name", "type", "status", "creation as dibuat"],
		order_by="creation desc",  # newest first (Abel 2026-12-22); the page re-sorts by its Urutkan choice
		limit_page_length=KENDARAAN_MAKS,
	)
	return hasil


# ---------- dev helpers (bench only, never whitelisted) ----------


def siapkan_uji(kode: str, mor: str, keluar: str) -> dict:
	"""A test SPBE PC on the cloud without an activation (e2e check 11): the SPBE row if missing, its Perangkat Lokasi
	row (jenis SPBE, Aktif), its Gate SPBE account, the row's `sidik` from a fresh test certificate. Writes `keluar`
	(`key:secret`, 0600, a new file) and `keluar + ".sertifikat"` (the escaped PEM), commits; returns {spbe, perangkat,
	user}, never the secret. Mode sumber only (`kirim` works nowhere else), site guard `perangkat._uji_boleh()`.
	bench --site cloud.localhost execute bpt.spbe.siapkan_uji --kwargs "{'kode': 'UJI-SPBE1', 'mor': 'MOR 3', 'keluar': '<f>'}" """
	import os

	from bpt import perangkat, perangkat_gerbang

	perangkat._uji_boleh()
	assert replikasi.mode() == "sumber", "siapkan_uji runs in mode sumber only"
	assert re.fullmatch(r"UJI-[A-Z0-9-]{1,16}", kode or ""), f"a test SPBE's code is UJI-..., not {kode!r}"
	for jalur in (keluar, keluar + ".sertifikat"):
		assert not os.path.lexists(jalur), f"{jalur} exists: name a new file"
	frappe.set_user("Administrator")
	perangkat._spbe_uji(kode, mor)
	sertifikat = perangkat_gerbang._sertifikat_uji()
	asal = frappe.flags.bpt_perangkat
	frappe.flags.bpt_perangkat = True
	try:
		row = frappe.get_doc(
			{"doctype": perangkat.DOCTYPE, "jenis": "SPBE", "spbe": kode, "plant_floor": None, "status": "Menunggu aktivasi"}
		).insert(ignore_permissions=True)
		email, key, secret = perangkat.siapkan_spbe(kode, row.name)
		row.status, row.user = "Aktif", email
		row.sidik = _sidik_dari(sertifikat)
		row.save(ignore_permissions=True)
	finally:
		frappe.flags.bpt_perangkat = asal
	# before the commit: a bad path leaves nothing
	perangkat._tulis_baru(keluar, f"{key}:{secret}\n")
	perangkat._tulis_baru(keluar + ".sertifikat", sertifikat)
	# after `perangkat._uji_siapkan`, listed for `_uji_bersihkan` like `_uji_tambah`'s rows and SPBEs
	folder = os.path.dirname(frappe.conf.get("bpt_ca_perangkat") or "")
	if folder and os.path.exists(os.path.join(folder, perangkat.LAMA_UJI)):
		perangkat._tambah_baris(os.path.join(folder, perangkat.BARIS_UJI), row.name)
		perangkat._tambah_baris(os.path.join(folder, perangkat.SPBE_UJI), kode)
	frappe.db.commit()
	return {"spbe": kode, "perangkat": row.name, "user": email}


def _sidik_dari(sertifikat: str) -> str:
	"""`perangkat_gerbang.sidik()` of a request carrying this escaped PEM as X-BPT-Sertifikat."""
	from bpt.replikasi import sumber

	return sumber.sidik(sertifikat)


ISI_PENGEMUDI = "Ujang Ma'ruf"  # isi_uji's driver; kendaraan_desk.mjs reads it back as text


def isi_uji(kode: str, mor: str, n: int = 1, perbarui: int = 0) -> dict:
	"""Sample SPBE data in mode tunggal for the Desk test (`tools/kendaraan_desk.mjs`): the SPBE row if missing, then
	`n` visits (a company named with `&`, its vehicle, the visit IN_SITE with a driver named with a quote,
	`ISI_PENGEMUDI`) through `proses` with a hand-made
	`jaga` (no HTTP: `kirim` has no tunggal path); with `perbarui` the newest visit of the SPBE turns COMPLETED (newer
	`updated_at`, higher seq). Committed, `publish_spbe` sent. Returns the counts and the plates.
	bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI1', 'mor': 'MOR 1'}" """
	import uuid
	from datetime import UTC
	from datetime import datetime as dt

	jaga = _jaga_uji(kode, mor)
	kini = dt.now(UTC)
	t = kini.isoformat()
	# rising across runs, like an outbox: epoch seconds (one run a second at most; `seq` is a Long Int)
	seq = int(kini.timestamp())
	uid = lambda: str(uuid.uuid4())  # noqa: E731
	kejadian, pelat = [], []
	if int(perbarui):
		v = frappe.get_all(
			INDUK, filters={"spbe": kode}, fields=["*"], order_by="gate_in_at desc", limit=1
		)
		assert v, f"no visit of {kode} to complete: run isi_uji without perbarui first"
		v = v[0]
		data = {k: v.get(GANTI_NAMA.get(k, k)) for k in (*UMUM, *SPEK["visit"])}
		data.update(
			id=v.name, state="COMPLETED", out_attempt_id=uid(), gate_out_at=t, updated_at=t,
			created_at=_iso(v.created_at), gate_in_at=_iso(v.gate_in_at), deleted_at=None,
			flags=[p for p in (v.penanda or "").split(",") if p],
		)
		data = {k: x for k, x in data.items() if x not in (None, "")}  # Frappe stores an empty Select as ""
		for k, (jenis_nilai, wajib) in SPEK["visit"].items():
			# the stored row holds 0 for an unset optional number and a float for a decimal the contract sends as text
			if k in data and not wajib and not data[k]:
				del data[k]
			elif k in data and jenis_nilai[0] == "desimal":
				data[k] = f"{data[k]:.3f}"
		kejadian.append({"event_id": uid(), "seq": seq, "jenis": "visit", "data": data})
		pelat.append(v.plate)
	for i in range(int(n) if not int(perbarui) else 0):
		p = uid()
		k = uid()
		v = uid()
		plat = f"B {secrets.randbelow(9000) + 1000} UJ{chr(65 + i % 26)}"
		pelat.append(plat)
		pt = {"company_code": "TRP-UJI", "company_name": "PT Uji & Angkut 'Gas'"}
		umum = {"created_at": t, "updated_at": t}
		kejadian += [
			{"jenis": "perusahaan", "data": {"id": p, **umum, "code": "TRP-UJI", "name": pt["company_name"], "kind": "TRANSPORTER"}},
			{"jenis": "kendaraan", "data": {
				"id": k, **umum, "plate_display": plat, "plate_key": plat.replace(" ", ""), "type": "SKID_TANK",
				"company_id": p, "status": "ACTIVE", "kir_valid_until": "2027-06-30", **pt,
			}},
			{"jenis": "visit", "data": {
				"id": v, **umum, "flow": "RECEIVING", "vehicle_id": k, "in_attempt_id": uid(), "gate_in_at": t,
				"state": "IN_SITE", "flags": [], "plate": plat, "vehicle_type": "SKID_TANK", **pt,
				"driver_name": ISI_PENGEMUDI,
			}},
		]
	for j, kej in enumerate(kejadian):
		kej.setdefault("event_id", uid())
		kej.setdefault("seq", seq + j)
	jawab = proses(jaga, kejadian)
	frappe.db.commit()  # proses's publish_spbe goes out here
	jumlah = {h: sum(x["hasil"] == h for x in jawab) for h in ("baru", "sudah", "tolak")}
	assert not jumlah["tolak"], f"isi_uji refused: {jawab}"
	return {**jumlah, "pelat": pelat}


def _jaga_uji(kode: str, mor: str) -> frappe._dict:
	"""The guards and the hand-made `jaga` of the bench dev helpers (`isi_uji`, `isi_demo`); makes the SPBE row."""
	# a dev site only: the demo droplet is tunggal too, and a bench helper must never land fake visits on it (the
	# SPBE Demo switch, `bpt/spbe_demo.py`, is the Administrator's deliberate way there)
	situs = frappe.local.site
	assert situs.endswith(".localhost") or frappe.conf.get("bpt_cek_gerbang") == 1, (
		f"this writes fake SPBE data: run it on a dev *.localhost site, or set bpt_cek_gerbang 1 in {situs}'s config"
	)
	return _jaga_tunggal(kode, mor)


def _jaga_tunggal(kode: str, mor: str) -> frappe._dict:
	"""Mode tunggal, a plain SPBE code, the SPBE row made when missing, and a hand-made `jaga` for `proses`."""
	from bpt import perangkat

	assert replikasi.mode() == "tunggal", "mode tunggal only (on the cloud a PC sends: spbe_tiruan.py)"
	assert re.fullmatch(r"[A-Z0-9-]{1,20}", kode or ""), f"a test SPBE's code is letters, digits and -, not {kode!r}"
	frappe.set_user("Administrator")
	perangkat._spbe_uji(kode, mor)
	frappe.db.commit()
	return frappe._dict(user="Administrator", spbe=kode, perangkat="", id=secrets.token_hex(8), harian=BATAS_HARIAN)


# DEMO data (Abel 2026-11-16): invented companies, plates and drivers; the five jenis the cloud keeps (2026-11-17)
DEMO_PT = (
	("TRP-SAG", "PT Sinar Angkut Gas", "TRANSPORTER"),
	("TRP-MTN", "PT Mitra Tangki Nusantara", "TRANSPORTER"),
	("AGN-PRG", "PT Agen Gas Priangan & Co", "AGENT"),
	("TRP-LGJ", "PT Lintas Gas Jabar", "TRANSPORTER"),
	("TRP-CBN", "PT Cibatu Angkutan Energi", "TRANSPORTER"),
	("AGN-CJR", "PT Agen Gas Cianjur Mandiri", "AGENT"),
	("AGN-SKB", "CV Sukabumi Gas Sejahtera", "AGENT"),
)
# (plate, type, company index, status, driver code, driver name)
DEMO_KENDARAAN = (
	("D 9012 AG", "SKID_TANK", 0, "ACTIVE", "AMT-0112", "Asep Sunandar"),
	("D 9467 KT", "SKID_TANK", 0, "ACTIVE", "AMT-0187", "Dedi Kurniawan"),
	("B 9134 TN", "SKID_TANK", 1, "ACTIVE", "AMT-0241", "Rahmat Hidayat"),
	("D 9821 MN", "SKID_TANK", 1, "BLOCKED", "AMT-0266", "Yayan Ruhiyat"),
	("D 8155 PR", "AGENT_TRUCK", 2, "ACTIVE", "DRV-0310", "Ujang Ma'ruf"),
	("D 8402 GA", "AGENT_TRUCK", 2, "ACTIVE", "DRV-0335", "Cecep Supriatna"),
	# Abel 2026-12-09: a demo with six trucks repeated; the first six keep their order (a rerun keeps their ids)
	("T 9210 KS", "SKID_TANK", 3, "ACTIVE", "AMT-0318", "Wawan Setiawan"),
	("E 9338 BD", "SKID_TANK", 3, "ACTIVE", "AMT-0342", "Iwan Gunawan"),
	("F 9406 CJ", "SKID_TANK", 4, "ACTIVE", "AMT-0377", "Dadang Suhendar"),
	("Z 9115 SM", "SKID_TANK", 4, "BLOCKED", "AMT-0391", "Nanang Kosasih"),
	("F 8231 CJ", "AGENT_TRUCK", 5, "ACTIVE", "DRV-0412", "Agus Salim"),
	("Z 8344 GR", "AGENT_TRUCK", 5, "ACTIVE", "DRV-0436", "Tono Hartono"),
	("F 8590 SB", "AGENT_TRUCK", 6, "ACTIVE", "DRV-0451", "Hendra Wijaya"),
	("D 8617 BN", "AGENT_TRUCK", 6, "ACTIVE", "DRV-0478", "Budi Santoso"),
)
DEMO_AKTIF = [j for j, k in enumerate(DEMO_KENDARAAN) if k[3] == "ACTIVE"]  # the trucks a visit may use, in order
DEMO_HOLD = (
	("QTY_MISMATCH", "Selisih timbang 0,4 persen dari SPA, masih dalam toleransi, disetujui supervisor."),
	("LICENSE_EXPIRED", "SIM AMT habis minggu ini, surat perpanjangan sudah ditunjukkan, diizinkan sekali."),
	("DOCUMENT_NOT_FOUND", "Nomor SPA belum masuk sistem, dicek manual ke SAP, dokumen asli sesuai."),
)


def isi_demo(kode: str, mor: str, aksi: str = "riwayat", n: int = 14) -> dict:
	"""Full sample SPBE Gate data in mode tunggal, through `proses` like `isi_uji`, for a demo of Data Kendaraan.
	`riwayat`: the companies, vehicles (one BLOCKED) and `n` visits over the last 10 hours, each with its driver's name:
	COMPLETED ones with their document and now and then an override, one CANCELLED (the blocked vehicle, REJECT), the
	last two IN_SITE. `masuk`: one more truck IN_SITE. `keluar`: the oldest IN_SITE visit completes.
	Ids are uuid5 of the SPBE and the visit, so a visit rebuilt by `keluar` keeps its document.
	bench --site bpt-docker.localhost execute bpt.spbe.isi_demo --kwargs "{'kode': 'SPBE-BDG1', 'mor': 'MOR 3'}" """
	assert aksi in ("riwayat", "masuk", "keluar"), f"aksi is riwayat, masuk or keluar, not {aksi!r}"
	return _isi_demo(_jaga_uji(kode, mor), kode, aksi, n)


def demo_langkah(kode: str, mor: str) -> dict:
	"""One minute of the SPBE Demo switch (`bpt/spbe_demo.py`): the history first when the SPBE has none, then one truck
	out and one in (Abel 2026-11-16: one a minute looked too slow), keeping 2 to 3 demo trucks inside. Mode tunggal
	only, no site guard."""
	jaga = _jaga_tunggal(kode, mor)
	ada = frappe.db.exists("Kendaraan SPBE", str(_uuid_demo(kode, "k0")))
	hasil = _isi_demo(jaga, kode, "otomatis")
	if ada:  # a history minute is enough on its own
		kedua = _isi_demo(jaga, kode, "otomatis")
		hasil = {**kedua, "baru": hasil["baru"] + kedua["baru"], "pelat": hasil["pelat"] + kedua["pelat"]}
	return hasil


def _uuid_demo(kode: str, nama: str):
	import uuid

	return uuid.uuid5(uuid.uuid5(uuid.NAMESPACE_URL, f"bpt-demo:{kode}"), nama)


def _isi_demo(jaga: frappe._dict, kode: str, aksi: str, n: int = 14) -> dict:
	"""`isi_demo`'s body (aksi riwayat, masuk, keluar, or `otomatis` for `demo_langkah`)."""
	import uuid
	from datetime import UTC, timedelta
	from datetime import datetime as dt

	kini = dt.now(UTC).replace(microsecond=0)
	ruang = uuid.uuid5(uuid.NAMESPACE_URL, f"bpt-demo:{kode}")
	idk = lambda nama: str(uuid.uuid5(ruang, nama))  # noqa: E731
	kejadian, pelat = [], []
	if aksi == "otomatis" and not frappe.db.exists("Kendaraan SPBE", idk("k0")):
		aksi = "riwayat"
	if aksi == "riwayat":
		kejadian += _demo_master(idk, kini)
		n = max(int(n), 4)
		for i in range(n):
			masuk = kini - timedelta(minutes=600 * (n - i) // n)
			if i == n // 2:
				kend, state = 3, "CANCELLED"
			else:
				kend, state = DEMO_AKTIF[i % len(DEMO_AKTIF)], "IN_SITE" if i >= n - 2 else "COMPLETED"
			kejadian += _demo_kunjungan(idk, idk(f"v{i}"), kend, masuk, state, kini, override=i % 4 == 1)
			pelat.append(DEMO_KENDARAAN[kend][0])
	else:
		assert frappe.db.exists("Kendaraan SPBE", idk("k0")), f"run isi_demo for {kode} with aksi riwayat first"
		di_dalam = frappe.get_all(
			INDUK, filters={"spbe": kode, "state": "IN_SITE", **HIDUP}, fields=["name", "vehicle_id", "gate_in_at"],
			order_by="gate_in_at asc",
		)
		indeks = {idk(f"k{j}"): j for j in range(len(DEMO_KENDARAAN))}
		if aksi == "otomatis":
			n_dalam = sum(v.vehicle_id in indeks for v in di_dalam)
			aksi = "masuk" if n_dalam < 2 else "keluar" if n_dalam > 2 else ("masuk" if kini.minute % 2 else "keluar")
		if aksi == "masuk":
			sibuk = {indeks.get(v.vehicle_id) for v in di_dalam}
			bebas = [j for j, k in enumerate(DEMO_KENDARAAN) if k[3] == "ACTIVE" and j not in sibuk]
			assert bebas, "every active demo vehicle is inside: run aksi keluar first"
			kend = secrets.choice(bebas)
			kejadian += _demo_kunjungan(idk, str(uuid.uuid4()), kend, kini - timedelta(minutes=1), "IN_SITE", kini)
		else:
			v = next((v for v in di_dalam if v.vehicle_id in indeks), None)
			assert v, f"no demo visit of {kode} inside: run aksi masuk first"
			kend = indeks[v.vehicle_id]
			masuk = dt.fromisoformat(_iso(v.gate_in_at)).astimezone(UTC)
			kejadian += _demo_kunjungan(
				idk, v.name, kend, masuk, "COMPLETED", kini, keluar=kini, override=secrets.randbelow(3) == 0
			)
		pelat.append(DEMO_KENDARAAN[kend][0])
	seq = int(kini.timestamp() * 1000)  # rising across runs; children after their visit
	for j, kej in enumerate(kejadian):
		kej.update(event_id=str(uuid.uuid4()), seq=seq + j)
	jawab = proses(jaga, kejadian)
	frappe.db.commit()  # proses's publish_spbe goes out here
	jumlah = {h: sum(x["hasil"] == h for x in jawab) for h in ("baru", "sudah", "tolak")}
	assert not jumlah["tolak"], f"isi_demo refused: {[x for x in jawab if x['hasil'] == 'tolak']}"
	return {**jumlah, "pelat": pelat}


def _demo_master(idk, kini) -> list[dict]:
	"""The demo's companies and vehicles (`isi_demo`)."""
	t = kini.isoformat()
	umum = {"created_at": t, "updated_at": t}
	hasil = [
		{"jenis": "perusahaan", "data": {"id": idk(f"p{i}"), **umum, "code": c, "name": nama, "kind": jenis}}
		for i, (c, nama, jenis) in enumerate(DEMO_PT)
	]
	for j, (plat, tipe, p, status, *_) in enumerate(DEMO_KENDARAAN):
		pt = {"company_id": idk(f"p{p}"), "company_code": DEMO_PT[p][0], "company_name": DEMO_PT[p][1]}
		muat = {"capacity_kg": "15000.000"} if tipe == "SKID_TANK" else {"capacity_cylinders": 560}
		hasil.append({"jenis": "kendaraan", "data": {
			"id": idk(f"k{j}"), **umum, "plate_display": plat, "plate_key": plat.replace(" ", ""), "type": tipe,
			"status": status, "kir_valid_until": f"2027-0{j % 9 + 1}-28", **muat, **pt,
		}})
	return hasil


def _demo_kunjungan(idk, vid, kend, masuk, state, kini, keluar=None, override=False) -> list[dict]:
	"""One demo visit, its document and override (`isi_demo`). Values are drawn from `random.Random(vid)`, so `keluar`
	rebuilding an IN_SITE visit sends the same document."""
	import random
	from datetime import timedelta

	r = random.Random(vid)
	plat, tipe, p, _status, awak, pengemudi = DEMO_KENDARAAN[kend]
	terima = tipe == "SKID_TANK"
	iso = lambda x: x.isoformat()  # noqa: E731
	if state == "COMPLETED" and keluar is None:
		keluar = min(masuk + timedelta(minutes=r.randint(45, 95)), kini - timedelta(minutes=2))
	ubah = keluar or min(masuk + timedelta(minutes=3), kini)
	umum = {"created_at": iso(masuk), "updated_at": iso(ubah)}
	pt = {"company_code": DEMO_PT[p][0], "company_name": DEMO_PT[p][1]}
	jenis_dok = "SPA" if terima else "LO"
	nomor = f"{jenis_dok}/{masuk:%y%m}/{r.randint(10000, 99999)}"
	qty_dok = r.choice((15000, 18000, 20000)) if terima else r.choice((280, 560))
	in_upaya, out_upaya = idk(f"{vid}:in"), idk(f"{vid}:out")
	dok = idk(f"{vid}:dok")
	status_dok = {"COMPLETED": "CONSUMED", "IN_SITE": "IN_USE", "CANCELLED": "OPEN"}[state]
	hasil = [{"jenis": "dokumen", "data": {
		"id": dok, **umum, "type": jenis_dok, "number": nomor, "company_id": idk(f"p{p}"), "vehicle_id": idk(f"k{kend}"),
		"qty": f"{qty_dok}.000", "uom": "KG" if terima else "CYL", "product": "LPG_BULK" if terima else "LPG_3KG",
		"valid_from": iso(masuk - timedelta(days=1)), "valid_to": iso(masuk + timedelta(days=2)),
		"status": status_dok, "erp_ref": f"SAP-{r.randint(4500000000, 4599999999)}", "plate": plat, **pt,
	}}]
	visit = {
		"id": vid, **umum, "flow": "RECEIVING" if terima else "DISPATCH", "vehicle_id": idk(f"k{kend}"),
		"crew_id": idk(f"a{kend}"), "document_id": dok, "in_attempt_id": in_upaya, "gate_in_at": iso(masuk),
		"state": state, "flags": ["MANUAL_OVERRIDE"] if override or state == "CANCELLED" else [], "plate": plat,
		"vehicle_type": tipe, "document_type": jenis_dok, "document_number": nomor, "crew_code": awak,
		"driver_name": pengemudi, **pt,
	}
	if keluar:
		visit.update(out_attempt_id=out_upaya, gate_out_at=iso(keluar))
	hasil.append({"jenis": "visit", "data": visit})
	if state == "CANCELLED":
		hasil.append({"jenis": "override", "data": {
			"id": idk(f"{vid}:ovr"), **umum, "attempt_id": in_upaya, "hold_code": "VEHICLE_BLOCKED", "action": "REJECT",
			"reason": "Kendaraan diblokir karena KIR tangki belum diperpanjang, truk diminta keluar.",
			"lane_code": "IN-1", "plate": plat, "user_code": "SPV-01",
		}})
		return hasil
	if override:
		hold, alasan = DEMO_HOLD[r.randrange(len(DEMO_HOLD))]
		hasil.append({"jenis": "override", "data": {
			"id": idk(f"{vid}:ovr"), **umum, "attempt_id": in_upaya, "hold_code": hold, "action": "ALLOW",
			"reason": alasan, "lane_code": "IN-1", "plate": plat, "user_code": "SPV-01",
		}})
	return hasil


def _iso(x) -> str | None:
	"""A stored naive Datetime (site zone) as ISO 8601 with the zone, as a PC would send it."""
	from zoneinfo import ZoneInfo

	if not x:
		return None
	t = frappe.utils.get_datetime(x).replace(tzinfo=ZoneInfo(frappe.utils.get_system_timezone()))
	return t.isoformat()


# ---------- checks ----------

KONTRAK = "docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md"
TABEL_UJI = (
	*("SPBE", "Perusahaan SPBE", "Kendaraan SPBE", "Awak SPBE", "Dokumen SPBE", "Kunjungan SPBE"),
	*("Langkah Kunjungan", "Transaksi SPBE", "Override SPBE", "Perangkat Lokasi", "User", "Has Role"),
	*("Ketidaksesuaian SPBE", "Event Palang SPBE", "Mutasi Stok SPBE", "Tag RFID SPBE"),
	"Log Replikasi",
)
_HAPUS = object()  # a test marker: drop this key from the sample item


def _kontrak() -> tuple[dict, tuple] | None:
	"""The contract's section 4 tables ({jenis: {key: wajib}}) and its temporary codes, parsed from the markdown in
	the repo; None when the docs are not beside the app (an image without them)."""
	import os
	import re

	jalur = os.path.join(os.path.dirname(frappe.get_app_path("bpt")), KONTRAK)
	if not os.path.isfile(jalur):
		return None
	tabel, jenis, sementara = {}, None, ()
	for baris in open(jalur).read().splitlines():
		m = re.match(r"### 4\.\d+ `(\w+)`", baris)
		if m:
			jenis = m.group(1)
			tabel[jenis] = {}
			continue
		if baris.startswith(("## ", "### ")):
			jenis = None  # another section (4.8a's tables are not a jenis)
		if baris.startswith("**Temporary:**"):
			sementara = tuple(re.findall(r"`([a-z-]+)`", baris))
		if jenis and baris.startswith("| `"):
			kolom = [k.strip() for k in baris.strip("|").split("|")]
			for kunci in re.findall(r"`(\w+)`", kolom[0]):
				tabel[jenis][kunci] = kolom[2] == "R"
	return tabel, sementara


def _check() -> str:
	"""Read only: `bench --site bpt.localhost execute bpt.spbe._check`. The tables against the contract and the
	DocTypes, the whitelist shape, the temporary codes."""
	kontrak = _kontrak()
	sembilan = {"visit", "transaksi", "override", "bongkar", "qc", "kendaraan", "perusahaan", "dokumen", "awak"}
	sembilan |= {"ketidaksesuaian", "palang"}  # the SOP gate flow, 2026-12-17
	kini = {"visit", "override", "kendaraan", "perusahaan", "dokumen", "ketidaksesuaian", "palang", "awak"}
	assert set(JENIS) == set(SPEK) == kini, sorted(JENIS)
	assert set(JENIS) | DIHENTIKAN == sembilan and not set(JENIS) & DIHENTIKAN, sorted(DIHENTIKAN)
	# data minimisation (2026-11-17): the driver's name is the only personal field of a visit
	assert "driver_name" in SPEK["visit"] and not {"license_no", "name"} & set(SPEK["visit"]), sorted(SPEK["visit"])
	# a crew (2026-12-22, contract 4.9): its name, never a licence number or face data (UU PDP)
	wajah = {"license_no", "face_templates", "embedding_enc", "face", "template", "photo_ref", "frame_ref"}
	assert "name" in SPEK["awak"] and not wajah & set(SPEK["awak"]), sorted(SPEK["awak"])
	assert MASTER == ("Perusahaan SPBE", "Kendaraan SPBE", "Awak SPBE") and JENIS["awak"] in MASTER, MASTER
	if kontrak:
		tabel, sementara = kontrak
		# the retired jenis keep their section 4 tables (what an old sender may still send)
		assert set(tabel) == sembilan, f"contract sections: {sorted(tabel)}"
		for j, kunci in tabel.items():
			if j in DIHENTIKAN:
				continue
			kita = {k: w for k, (_, w) in {**UMUM, **SPEK[j]}.items()}
			lain = {k: w for k, w in kunci.items() if k not in DIABAIKAN}
			assert kita == lain, f"{j}: SPEK {sorted(kita.items())} != contract {sorted(lain.items())}"
		assert SEMENTARA == sementara, f"SEMENTARA {SEMENTARA} != contract {sementara}"
	else:
		print(f"spbe._check: {KONTRAK} not found, contract comparison skipped")
	assert SEMENTARA == ("batas-harian", "bentrok", "waktu-depan", "tunda", "perusahaan-tidak-ada"), SEMENTARA
	for j, dt in JENIS.items():
		meta = frappe.get_meta(dt)
		for k in (*UMUM, *SPEK[j]):
			if k == "id" or k in EDIT or k in WAJAH:
				continue  # EDIT: kept in the history, not on the row; WAJAH: in `wajah_di`
			f = {**GANTI_NAMA, **NAMA_JENIS.get(j, {})}.get(k, k)
			assert meta.has_field(f), f"{dt} has no field {f} (wire key {k} of {j}): run migrate"
		assert meta.has_field("spbe") and meta.has_field("seq"), dt
		# the contract's seq reaches 2^53; the MOR scope's subqueries filter on `spbe`
		assert meta.get_field("seq").fieldtype == "Long Int", f"{dt}.seq must be a Long Int: run migrate"
		assert meta.get_field("spbe").search_index, f"{dt}.spbe needs search_index: run migrate"
	# the copy's page check takes a text field up to its column length: the door's limit must fit in it
	from bpt.replikasi import periksa

	panjang = frappe.get_meta(INDUK).get_field("driver_name").length or periksa.NAMA_MAKS
	assert NAMA_ORANG[2] <= panjang, f"driver_name holds {panjang}, the door allows {NAMA_ORANG[2]}"
	assert frappe.allowed_http_methods_for_whitelisted_func[kirim] == ["POST"], "kirim must be POST only"
	assert kirim in frappe.whitelisted and kirim not in frappe.guest_methods, "kirim must be whitelisted, not Guest"
	return "ok"


def _check_kirim():
	"""`bench --site bpt.localhost execute bpt.spbe._check_kirim`: `proses` with hand-made `jaga` dicts (two test SPBEs,
	two Gate SPBE accounts and their PC rows), then `kirim` itself in tunggal (refused) and on a faked sumber (gate
	header and sidik faked). Rolled back: `frappe.db.commit` a no-op inside, the touched tables' row counts compared,
	the Redis keys it made deleted."""
	from bpt import perangkat
	from bpt.replikasi import log

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	sebelum = {t: frappe.db.count(t) for t in TABEL_UJI}
	req_asli = getattr(frappe.local, "request", None)
	akun = []
	replikasi.reset_tolak()
	try:
		with perangkat._tanpa_commit():
			_uji_kirim(akun)
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		frappe.local.form_dict = frappe._dict()
		frappe.local.response.pop("http_status_code", None)
		for s in ("CEK-A", "CEK-B", "CEK-C"):
			frappe.cache.delete(_kunci_harian(s))
		for u in akun:
			for pintu in BATAS_PINTU:
				frappe.cache.delete(_kunci_batas(u, pintu))
			frappe.clear_cache(user=u)
		replikasi.reset_tolak()
	sesudah = {t: frappe.db.count(t) for t in TABEL_UJI}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	assert not log.tulis_tak_tercatat(), log.tulis_tak_tercatat()
	return "ok"


def _uji_kirim(akun: list):
	import copy
	import uuid
	from datetime import UTC, datetime, timedelta
	from itertools import count

	from bpt import perangkat
	from bpt.replikasi import konfig_uji, log, skema

	for s in ("CEK-A", "CEK-B", "CEK-C"):
		assert not frappe.db.exists("SPBE", s), f"SPBE {s} exists: delete the leftover test row"
	perangkat._spbe_uji("CEK-A", "MOR 3")
	perangkat._spbe_uji("CEK-B", "MOR 1")
	sidik = {}

	def pc(spbe: str) -> tuple[str, str]:
		email = perangkat.siapkan_spbe(spbe, "cek-kirim")[0]
		akun.append(email)
		sidik[spbe] = secrets.token_hex(32)
		asal = frappe.flags.bpt_perangkat
		frappe.flags.bpt_perangkat = True
		try:
			row = frappe.get_doc(
				{
					"doctype": perangkat.DOCTYPE,
					"jenis": "SPBE",
					"spbe": spbe,
					"plant_floor": None,
					"status": "Aktif",
					"user": email,
					"sidik": sidik[spbe],
				}
			).insert(ignore_permissions=True)
		finally:
			frappe.flags.bpt_perangkat = asal
		return email, row.name

	def ubah_pc(nama: str, spbe: str | None) -> None:
		"""Through the document (flag set, as `perangkat` does): no raw write for the change-log scanner."""
		asal = frappe.flags.bpt_perangkat
		frappe.flags.bpt_perangkat = True
		try:
			doc = frappe.get_doc(perangkat.DOCTYPE, nama)
			doc.spbe = spbe
			doc.save(ignore_permissions=True)
		finally:
			frappe.flags.bpt_perangkat = asal

	(user_a, pl_a), (user_b, pl_b) = pc("CEK-A"), pc("CEK-B")
	assert akun_peran(user_a) == {perangkat.PERAN_SPBE}, akun_peran(user_a)
	ja = frappe._dict(user=user_a, spbe="CEK-A", perangkat=pl_a, id=secrets.token_hex(8), harian=BATAS_HARIAN)
	jb = frappe._dict(user=user_b, spbe="CEK-B", perangkat=pl_b, id=secrets.token_hex(8), harian=BATAS_HARIAN)
	nomor = count(1000)
	kini = datetime.now(UTC)

	def iso(dt) -> str:
		return dt.astimezone(UTC).isoformat()

	def uid() -> str:
		return str(uuid.uuid4())

	def contoh(jenis: str, seq=None, event_id=None, **ubah) -> dict:
		"""A valid item (contract section 10 values), fresh ids, `updated_at` a minute ago."""
		t = iso(kini - timedelta(minutes=1))
		pt = {"company_code": "TRP-001", "company_name": "PT Angkut Gas Nusantara"}
		data = {
			"visit": {
				"flow": "RECEIVING", "vehicle_id": uid(), "crew_id": uid(), "document_id": uid(),
				"in_attempt_id": uid(), "out_attempt_id": None, "gate_in_at": t, "gate_out_at": None,
				"state": "IN_SITE", "flags": ["ANPR_MISS"], "plate": "B 9123 KXA", "vehicle_type": "SKID_TANK",
				**pt, "document_type": "SPA", "document_number": "SPA-2026-000123", "crew_code": "AMT-001",
				"driver_name": "Budi Santoso",
			},
			"transaksi": {
				"visit_id": uid(), "kind": "GR", "document_id": None, "qty": "24000.5", "uom": "KG",
				"qty_document": "24000", "variance": "-0.5", "posted_to_erp_at": None, "erp_ref": None,
				"plate": "B 9123 KXA", "document_number": None,
			},
			"override": {
				"attempt_id": uid(), "user_id": uid(), "hold_code": "FACE_MISMATCH", "action": "ALLOW",
				"reason": "Wajah tidak cocok, dicek manual", "lane_code": "IN-1", "plate": "B 9123 KXA",
				"user_code": "GK-01",
			},
			"bongkar": {
				"visit_id": uid(), "phase": "START", "level_pct": 82.5, "pressure_kgcm2": 7.2, "temp_c": 31,
				"source": "MANUAL", "ts": t, "user_id": uid(), "user_code": "GK-01",
			},
			"qc": {"visit_id": uid(), "samples": [{"weight_kg": 3.02, "leak_ok": True}], "user_id": None, "user_code": None},
			"kendaraan": {
				"plate_display": "B 9123 KXA", "plate_key": "B9123KXA", "type": "SKID_TANK", "company_id": uid(),
				"capacity_kg": "24000.000", "capacity_cylinders": None, "kir_valid_until": "2027-06-30",
				"status": "ACTIVE", **pt,
			},
			"perusahaan": {"code": "TRP-001", "name": "PT Angkut Gas Nusantara", "kind": "TRANSPORTER"},
			"dokumen": {
				"type": "SPA", "number": "SPA-2026-000123", "company_id": uid(), "vehicle_id": None, "qty": "1000",
				"uom": "KG", "product": "LPG_BULK", "valid_from": iso(kini - timedelta(days=1)),
				"valid_to": iso(kini + timedelta(days=1)), "status": "OPEN", "erp_ref": None, **pt, "plate": None,
			},
			"awak": {
				"code": "AMT-001", "name": "Budi Santoso", "role": "AMT", "company_id": uid(), "license_valid_until": None,
				"status": "ACTIVE", "consent_at": None, **pt,
			},
			"ketidaksesuaian": {
				"visit_id": uid(), "check_code": "DOC_EXPIRED", "gate": "IN", "reported_to": "Kepala Regu",
				"decision": "ALLOW", "decided_by_code": "MGR-01", "decided_by_name": "Pak Manager", "decided_at": t,
				"reason": "SPA diperpanjang, dicek manual",
			},
			"palang": {
				"gate": "IN", "action": "OPEN", "basis": "OVERRIDE", "at": t, "visit_id": uid(), "user_code": "GK-01",
				"user_name": "Gate Keeper",
			},
		}[jenis]
		data = {"id": uid(), "created_at": t, "updated_at": t, "deleted_at": None, **data}
		for k, v in ubah.items():
			if v is _HAPUS:
				data.pop(k, None)
			else:
				data[k] = v
		return {"event_id": event_id or uid(), "seq": seq or next(nomor), "jenis": jenis, "data": data}

	def lagi(item: dict, **ubah) -> dict:
		"""The same row again as a new event: a fresh event_id and a higher seq, `ubah` applied to its data."""
		baru = copy.deepcopy(item)
		baru["event_id"], baru["seq"] = uid(), next(nomor)
		baru["data"].update(ubah)
		return baru

	def satu(jaga, item) -> dict:
		return proses(jaga, [item])[0]

	def kode(jawab) -> list:
		return [j.get("alasan") or j["hasil"] for j in jawab]

	def jumlah() -> dict:
		return {t: frappe.db.count(t) for t in TABEL_UJI}

	# baru: a company, its vehicle, a visit
	p, k = contoh("perusahaan"), None
	k = contoh("kendaraan", company_id=p["data"]["id"])
	v = contoh("visit", vehicle_id=k["data"]["id"])
	jawab = proses(ja, [p, k, v])
	assert kode(jawab) == ["baru"] * 3, jawab
	assert [j["event_id"] for j in jawab] == [p["event_id"], k["event_id"], v["event_id"]], jawab
	vid = v["data"]["id"]
	row = frappe.db.get_value("Kunjungan SPBE", vid, ["spbe", "penanda", "state", "seq"], as_dict=True)
	assert row and row.spbe == "CEK-A" and row.penanda == "ANPR_MISS" and row.seq == v["seq"], row
	assert frappe.db.get_value("Perusahaan SPBE", p["data"]["id"], "nama") == "PT Angkut Gas Nusantara"

	# ulang: the same three again
	n = jumlah()
	assert kode(proses(ja, [p, k, v])) == ["sudah"] * 3
	assert jumlah() == n, "a resend wrote rows"

	# lama-setelah-baru (Review Focus 1): gate out (+10 s), then the older IN_SITE state with a higher seq
	t10 = iso(kini - timedelta(minutes=1) + timedelta(seconds=10))
	v2 = lagi(v, state="COMPLETED", updated_at=t10, gate_out_at=t10, out_attempt_id=uid())
	v3 = lagi(v)
	assert kode(proses(ja, [v2, v3])) == ["baru", "sudah"]
	assert frappe.db.get_value("Kunjungan SPBE", vid, "state") == "COMPLETED", "an older state overwrote a newer"

	# seq-pemecah: the same updated_at, a higher seq
	v4 = lagi(v2, crew_code="AMT-002")
	assert satu(ja, v4)["hasil"] == "baru"
	assert frappe.db.get_value("Kunjungan SPBE", vid, ["crew_code", "seq"]) == ("AMT-002", v4["seq"])

	# retired jenis (contract 11, 2026-11-17): an old sender's batch loses nothing, and none of them is stored
	n = jumlah()
	lama = [
		contoh("perusahaan"), contoh("transaksi", visit_id=vid), contoh("bongkar", visit_id=vid),
		contoh("qc", visit_id=vid), contoh("visit"),
	]
	assert kode(proses(ja, lama)) == ["baru", "sudah", "sudah", "sudah", "baru"]
	sesudah = jumlah()
	for dt in ("Transaksi SPBE", "Langkah Kunjungan"):
		assert sesudah[dt] == n[dt], f"a retired jenis stored a {dt} row"
	assert kode(proses(ja, lama[1:4])) == ["sudah"] * 3, "a resent retired item"
	# their data is never looked at (a licence number, a bad value); the item envelope still is
	aneh = [
		contoh("transaksi", license_no="3201"), contoh("qc", samples="x"),
		{**contoh("bongkar"), "event_id": "x"}, {**contoh("transaksi"), "data": []}, {**contoh("qc"), "x": 1},
	]
	assert kode(proses(ja, aneh)) == ["sudah", "sudah", "event_id-rentang", "data-tipe", "field-asing"]
	assert jumlah() == sesudah, "a retired item with odd data wrote rows"

	# driver_name (2026-11-17): the visit's one personal field, the text rules of a company name
	d = contoh("visit", driver_name="Ujang Ma'ruf & Co")
	assert satu(ja, d)["hasil"] == "baru"
	assert frappe.db.get_value(INDUK, d["data"]["id"], "driver_name") == "Ujang Ma'ruf & Co"
	salah_nama = (
		("Budi <b>", "teks-tidak-aman"), ("Budi\x00", "teks-tidak-aman"), ("A" * 101, "driver_name-rentang"),
		("", "driver_name-rentang"), (7, "driver_name-tipe"), (["Budi"], "driver_name-tipe"),
	)
	for nama, harap in salah_nama:
		c = contoh("visit", driver_name=nama)
		assert kode([satu(ja, c)]) == [harap], (nama, harap)
		assert not frappe.db.exists(INDUK, c["data"]["id"]), f"a refused driver name {nama!r} stored a visit"
	assert satu(ja, contoh("visit", driver_name="A" * 100))["hasil"] == "baru"
	# an old sender's visit has none (stored empty); the next state carrying it fills it in
	tanpa = contoh("visit", driver_name=_HAPUS)
	assert satu(ja, tanpa)["hasil"] == "baru"
	assert frappe.db.get_value(INDUK, tanpa["data"]["id"], "driver_name") in (None, "")
	assert satu(ja, lagi(tanpa, driver_name="Dedi", updated_at=iso(kini)))["hasil"] == "baru"
	assert frappe.db.get_value(INDUK, tanpa["data"]["id"], "driver_name") == "Dedi"

	# spbe-lain: CEK-B sends CEK-A's visit id
	asing = contoh("visit", id=vid, state="CANCELLED", updated_at=iso(kini))
	assert kode([satu(jb, asing)]) == ["id-spbe-lain"]
	assert frappe.db.get_value("Kunjungan SPBE", vid, ["spbe", "state"]) == ("CEK-A", "COMPLETED")

	# site_id: accepted, ignored
	assert satu(ja, contoh("visit", site_id="apa saja"))["hasil"] == "baru"

	# field-asing: an excluded key, a licence number or a crew name on a visit, an unknown item key
	x = contoh("perusahaan")
	x["x"] = 1
	salah = [contoh("visit", photo_ref="f.jpg"), contoh("visit", license_no="3201"), contoh("visit", crew_name="Budi"), x]
	assert kode(proses(ja, salah)) == ["field-asing"] * 4

	# teks-tidak-aman: <, a control character, U+2028, a lone surrogate; nothing stored
	for teks in ("PT <b>", "PT A\x07", "PT A" + chr(0x2028) + "B", "PT \ud800"):
		c = contoh("perusahaan", name=teks)
		assert kode([satu(ja, c)]) == ["teks-tidak-aman"], teks
		assert not frappe.db.exists("Perusahaan SPBE", c["data"]["id"])

	# ampersand (Review Focus 4): stored as sent, no stored < or >
	c = contoh("perusahaan", name="PT A & B 'Jaya'")
	assert satu(ja, c)["hasil"] == "baru"
	assert frappe.db.get_value("Perusahaan SPBE", c["data"]["id"], "nama") == "PT A & B 'Jaya'"
	assert not skema.sudut_tersimpan(), skema.sudut_tersimpan()

	# the value rules
	kasus = [
		(contoh("dokumen", qty=5), "qty-tipe"),  # a decimal is a JSON string
		(contoh("dokumen", qty="-1"), "qty-rentang"),  # "0" is accepted: no quantity given
		(contoh("dokumen", qty="1.2345"), "qty-tipe"),
		(contoh("kendaraan", capacity_kg="-3.5"), "capacity_kg-rentang"),
		(contoh("dokumen", valid_to=iso(kini - timedelta(days=1))), "valid_to-rentang"),
		(contoh("visit", updated_at="2026-11-14T02:10:04"), "updated_at-tipe"),
		(contoh("visit", updated_at="1999-11-14T02:10:04Z"), "updated_at-rentang"),
		(contoh("visit", gate_in_at="2026-02-30T02:10:04Z"), "gate_in_at-rentang"),
		(contoh("kendaraan", kir_valid_until="2027-02-30"), "kir_valid_until-rentang"),
		(contoh("kendaraan", capacity_cylinders=35.0), "capacity_cylinders-tipe"),
		(contoh("kendaraan", capacity_cylinders=True), "capacity_cylinders-tipe"),
		(contoh("kendaraan", capacity_cylinders=float("nan")), "capacity_cylinders-tipe"),
		(contoh("visit", state="DONE"), "state-rentang"),
		(contoh("visit", flags=["a"]), "flags-rentang"),
		(contoh("visit", flags=["A", "A"]), "flags-rentang"),
		(contoh("visit", flags=[]), "baru"),
		(contoh("visit", plate=None), "plate-wajib"),
		(contoh("visit", plate=_HAPUS), "plate-wajib"),
		(contoh("visit", plate="B" * 21), "plate-rentang"),
		(contoh("visit", id="019A8F3E-7B00-7A00-8A00-000000000001"), "id-tipe"),
		(contoh("visit", company_code="TRP 001"), "company_code-rentang"),
		(contoh("override", reason="x"), "reason-rentang"),  # a reason needs 2 characters, as on the gate
		(contoh("override", reason="ok"), "baru"),
		(contoh("override", hold_code="face"), "hold_code-rentang"),
		# created_at of an event row (cocok.HARIAN): within the copy's reconciliation windows, not after updated_at
		(contoh("visit", created_at=iso(kini - timedelta(days=3662))), "created_at-rentang"),
		(contoh("override", created_at=iso(kini - timedelta(days=3662))), "created_at-rentang"),
		(contoh("perusahaan", created_at=iso(kini - timedelta(days=3662))), "baru"),  # a master: no bound
		(contoh("visit", created_at=iso(kini + timedelta(minutes=5))), "created_at-rentang"),  # updated_at -1 min
		(contoh("visit", created_at=iso(kini + timedelta(minutes=3))), "baru"),  # within MENIT_MAJU of updated_at
	]
	for item, harap in kasus:
		assert kode([satu(ja, item)]) == [harap], (item["jenis"], harap, satu(ja, lagi(item)))
	# the envelope per item
	rusak = [
		"bukan objek",
		{**contoh("perusahaan"), "event_id": "x"},
		{**contoh("perusahaan"), "seq": "5"},
		{**contoh("perusahaan"), "seq": 0},
		{**contoh("perusahaan"), "jenis": "gerbang"},
		{**contoh("perusahaan"), "data": []},
		{k2: v2 for k2, v2 in contoh("perusahaan").items() if k2 != "data"},
	]
	jawab = proses(ja, rusak)
	assert kode(jawab) == [
		"kejadian-tipe", "event_id-rentang", "seq-tipe", "seq-rentang", "jenis-rentang", "data-tipe", "data-wajib"
	], jawab
	assert jawab[0]["event_id"] is None and jawab[1]["event_id"] is None and jawab[2]["event_id"], jawab

	# waktu-depan (Review Focus 2): ahead of the real clock, not of `kini` (this check can run for minutes), then two
	# more: nothing stored
	maju = iso(datetime.now(UTC) + timedelta(minutes=30))
	depan = [contoh("perusahaan", updated_at=maju), contoh("perusahaan"), contoh("qc")]
	n = jumlah()
	jawab = kode(proses(ja, depan))
	assert jawab == ["waktu-depan", "tunda", "tunda"], (jawab, datetime.now(UTC) - kini)
	assert jumlah() == n, "a batch after waktu-depan wrote rows"
	assert satu(ja, contoh("perusahaan", updated_at=iso(kini + timedelta(minutes=4))))["hasil"] == "baru"
	# created_at ahead of the clock is waktu-depan too (a PC clock ahead), for an event row and a master alike
	t6 = iso(datetime.now(UTC) + timedelta(minutes=30))
	ahead = [contoh("visit", created_at=t6, updated_at=t6), contoh("perusahaan", created_at=t6), contoh("qc")]
	n = jumlah()
	assert kode(proses(ja, ahead)) == ["waktu-depan", "tunda", "tunda"]
	assert kode(proses(ja, ahead[1:2])) == ["waktu-depan"]
	assert jumlah() == n, "a created_at ahead of the clock wrote rows"
	# tunda wins over a permanent code after the first temporary one (contract 3.3); before it the code stays
	f1 = contoh("perusahaan", photo_ref="x")
	dep = contoh("perusahaan", updated_at=iso(datetime.now(UTC) + timedelta(minutes=30)))
	f2 = contoh("perusahaan", photo_ref="x")
	tanpa_seq = {**contoh("perusahaan"), "seq": "9"}
	assert kode(proses(ja, [f2, dep, tanpa_seq, f1])) == ["tunda", "waktu-depan", "seq-tipe", "field-asing"]

	# ganda: one event_id twice, one seq twice
	e1 = contoh("perusahaan")
	e2 = contoh("perusahaan", event_id=e1["event_id"])
	s1 = contoh("perusahaan")
	s2 = contoh("perusahaan", seq=s1["seq"])
	assert kode(proses(ja, [e1, e2, s1, s2])) == ["baru", "event_id-ganda", "baru", "seq-ganda"]

	# harian: the cap is the Redis count: the next item is batas-harian, the later ones tunda
	sudah_hari = int(frappe.cache.get(_kunci_harian("CEK-A")) or 0)
	assert sudah_hari > 10, f"the day's Redis count is {sudah_hari}"
	penuh = frappe._dict({**ja, "harian": sudah_hari})
	assert kode(proses(penuh, [contoh("perusahaan"), contoh("qc")])) == ["batas-harian", "tunda"]

	# urutan: sent in seq order 3, 1, 2 of one row: answers in request order, applied 1, 2, 3
	u1 = contoh("perusahaan")
	u2, u3 = lagi(u1, code="TRP-002"), None
	u3 = lagi(u2, code="TRP-003")
	assert kode(proses(ja, [u3, u1, u2])) == ["baru"] * 3
	assert frappe.db.get_value("Perusahaan SPBE", u1["data"]["id"], ["code", "seq"]) == ("TRP-003", u3["seq"])

	# seq-maks: the contract's largest seq (2^53 - 1) is stored exactly (`seq` is a Long Int, bigint)
	besar = contoh("perusahaan", seq=SEQ_MAKS)
	assert kode([satu(ja, besar)]) == ["baru"], "seq 2^53 - 1 was refused: is every SPBE seq a Long Int? (migrate)"
	assert frappe.db.get_value("Perusahaan SPBE", besar["data"]["id"], "seq") == SEQ_MAKS

	# the publish: once per batch with a `baru`, on the SPBE's doc room
	terbit, asli = [], utils.publish_spbe
	utils.publish_spbe = terbit.append
	try:
		proses(ja, [contoh("perusahaan"), contoh("qc")])
		proses(ja, [p])
	finally:
		utils.publish_spbe = asli
	assert terbit == ["CEK-A"], terbit

	# kirim in tunggal: the device check has no tunggal path
	frappe.set_user(user_a)
	n = jumlah()
	with konfig_uji(bpt_mode="tunggal"), perangkat._gerbang_uji(None):
		e = perangkat._harus(lambda: kirim(versi=1, kejadian=[contoh("perusahaan")]), frappe.PermissionError, "Ditolak. ID")
	assert perangkat._sebab(e) in ("tolak:spbe:mode", "tolak:perangkat:mode"), perangkat._sebab(e)
	assert jumlah() == n, "kirim in tunggal wrote rows"

	# jaga on a faked sumber: the row's name under `nama`, the SPBE, never `name`
	g = secrets.token_hex(24)
	with (
		konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=g),
		perangkat._gerbang_uji(g),
		perangkat._sidik_uji(sidik["CEK-A"]),
	):
		r = perangkat.jaga("SPBE")
		assert r.nama == pl_a and r.spbe == "CEK-A" and "name" not in r, r

		# kirim itself, behind the gate and the device check
		frappe.local.form_dict = frappe._dict(cmd="bpt.spbe.kirim", kejadian="[...]", versi=1)
		baik = kirim(versi=1, kejadian=[contoh("perusahaan")])
		assert set(frappe.local.form_dict) == {"cmd"}, frappe.local.form_dict
		assert baik["versi"] == 1 and len(baik["id"]) == 16 and kode(baik["hasil"]) == ["baru"], baik
		baik = kirim(versi="1", kejadian=[p])
		assert kode(baik["hasil"]) == ["sudah"], baik
		for versi, isi in ((True, [p]), (2, [p]), (1, []), (1, [p] * 501), (1, p)):
			perangkat._harus(lambda versi=versi, isi=isi: kirim(versi=versi, kejadian=isi), frappe.ValidationError, "Parameter tidak valid. ID")
		# a held lock: 503 sibuk, nothing written
		db2 = log._koneksi_kedua()
		try:
			assert db2.sql("select get_lock(%s, 0)", retest.nama_kunci("spbe:CEK-A"))[0][0] == 1
			n = jumlah()
			h = kirim(versi=1, kejadian=[contoh("perusahaan")])
			assert h == {"versi": 1, "id": h["id"], "kode": "sibuk", "hasil": []}, h
			assert frappe.local.response.get("http_status_code") == 503
			frappe.local.response.pop("http_status_code", None)
			assert jumlah() == n, "a sibuk batch wrote rows"
		finally:
			db2.sql("select release_all_locks()")
			db2.close()
		# a SPBE row deleted under the PC: spbe:spbe
		ubah_pc(pl_a, None)
		e = perangkat._harus(lambda: kirim(versi=1, kejadian=[p]), frappe.PermissionError, "Ditolak. ID")
		assert perangkat._sebab(e) == "tolak:spbe:spbe", perangkat._sebab(e)
		ubah_pc(pl_a, "CEK-A")
		# the daily cap's config
		with konfig_uji(bpt_spbe_batas_harian=True):
			e = perangkat._harus(lambda: kirim(versi=1, kejadian=[p]), frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) == "tolak:spbe:harian-config", perangkat._sebab(e)
		with konfig_uji(bpt_spbe_batas_panggil="x"):
			e = perangkat._harus(lambda: kirim(versi=1, kejadian=[p]), frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) == "tolak:spbe:batas-config", perangkat._sebab(e)
		# the per-account limit: 429 over it
		with konfig_uji(bpt_spbe_batas_panggil=1):
			perangkat._harus(lambda: kirim(versi=1, kejadian=[p]), frappe.RateLimitExceededError, "Ditolak. ID")
		frappe.cache.delete(_kunci_batas(user_a))
		# a user that is not a Gate SPBE account
		frappe.set_user("Administrator")
		perangkat._harus(lambda: kirim(versi=1, kejadian=[p]), frappe.PermissionError, "Ditolak. ID")
	assert not frappe.db.exists("Perusahaan SPBE", {"spbe": "CEK-B"}), "CEK-B holds rows it never sent"
	_uji_dokumen_bentrok(ja, jb, contoh)
	_uji_dokumen_status(ja, contoh)

	def palsu(spbe: str) -> ExitStack:
		"""The faked cloud a PC of `spbe` calls through: mode sumber, the gate secret, its certificate."""
		s = ExitStack()
		s.enter_context(konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=g))
		s.enter_context(perangkat._gerbang_uji(g))
		s.enter_context(perangkat._sidik_uji(sidik[spbe]))
		return s

	_uji_tarik(ja, jb, contoh)
	_uji_cek(ja, jb)
	_uji_pintu_dokumen(palsu, user_a)
	_uji_sop(ja, jb, contoh, lagi)
	_uji_awak(ja, jb, contoh, lagi, p["data"]["id"])


def _uji_awak(ja, jb, contoh, lagi, pt_a: str):
	"""Contract 4.9 revived (2026-12-22, inside `_check_kirim`'s rollback): a crew stored with its name under its SPBE
	and MOR, its company's display copies from the stored row, a MOR-made crew `sudah`, licence and face keys refused,
	a company the PC may not read `perusahaan-tidak-ada` (temporary) until another gate of its MOR shares it (C4)."""
	from datetime import UTC

	from bpt import master_spbe, perangkat

	def kode(jawab) -> list:
		return [j.get("alasan") or j["hasil"] for j in jawab]

	a = contoh("awak", company_id=pt_a, company_name="Nama Lain", name="Ujang Ma'ruf & Co")
	assert kode(proses(ja, [a])) == ["baru"]
	row = frappe.db.get_value("Awak SPBE", a["data"]["id"], ["spbe", "mor", "nama", "company_name", "role", "seq"], as_dict=True)
	nama_pt = frappe.db.get_value("Perusahaan SPBE", pt_a, "nama")
	assert (row.spbe, row.mor, row.nama, row.company_name, row.seq) == ("CEK-A", "MOR 3", "Ujang Ma'ruf & Co", nama_pt, a["seq"]), row
	assert kode(proses(ja, [a])) == ["sudah"], "a resent crew"
	t = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
	assert kode(proses(ja, [lagi(a, status="INACTIVE", updated_at=t)])) == ["baru"]
	assert frappe.db.get_value("Awak SPBE", a["data"]["id"], "status") == "INACTIVE"
	# no licence number, no face data, a name with the text rules
	for kunci in ("license_no", "face_templates", "embedding_enc", "photo_ref"):
		assert kode(proses(ja, [contoh("awak", company_id=pt_a, **{kunci: "x"})])) == ["field-asing"], kunci
	salah = (
		(dict(name=_HAPUS), "name-wajib"), (dict(name="Budi <b>"), "teks-tidak-aman"), (dict(name="A" * 101), "name-rentang"),
		(dict(role="SOPIR"), "role-rentang"), (dict(status="BLOCKED"), "status-rentang"), (dict(code="a b"), "code-rentang"),
	)
	for ubah, harap in salah:
		assert kode(proses(ja, [contoh("awak", company_id=pt_a, **ubah)])) == [harap], harap
	# a company that is not there yet: temporary, the rest of the batch waits; nothing stored
	n = frappe.db.count("Awak SPBE")
	jawab = kode(proses(ja, [contoh("awak"), contoh("perusahaan")]))
	assert jawab == ["perusahaan-tidak-ada", "tunda"] and frappe.db.count("Awak SPBE") == n, jawab
	# another MOR's company (CEK-B is MOR 1)
	pt_b = contoh("perusahaan")
	assert kode(proses(jb, [pt_b])) == ["baru"]
	assert kode(proses(ja, [contoh("awak", company_id=pt_b["data"]["id"])])) == ["perusahaan-tidak-ada"]
	# another gate of the same MOR: only while its "Daftar dari tablet" is on (C4)
	perangkat._spbe_uji("CEK-C", "MOR 3")
	jc = frappe._dict({**ja, "spbe": "CEK-C"})
	pt_c = contoh("perusahaan")
	assert kode(proses(jc, [pt_c])) == ["baru"]
	w = contoh("awak", company_id=pt_c["data"]["id"])
	assert kode(proses(ja, [w])) == ["perusahaan-tidak-ada"], "another gate's company, its switch off"
	c = frappe.get_doc("SPBE", "CEK-C")
	c.daftar_tablet = 1
	c.save(ignore_permissions=True)
	assert kode(proses(ja, [w])) == ["baru"] and frappe.db.get_value("Awak SPBE", w["data"]["id"], "spbe") == "CEK-A"
	# CEK-C switched off again: an edit of that crew keeping its company still lands (never a stuck temporary code),
	# moving it to that company does not
	# CEK-C resends its company while on: marked shared for good (`dibagi_mor`), so crews may still name it after off
	t1 = (datetime.now(UTC) - timedelta(seconds=4)).isoformat()
	assert kode(proses(jc, [lagi(pt_c, updated_at=t1)])) == ["baru"]
	assert frappe.db.get_value("Perusahaan SPBE", pt_c["data"]["id"], "dibagi_mor") == 1
	c.daftar_tablet = 0
	c.save(ignore_permissions=True)
	t2 = (datetime.now(UTC) - timedelta(seconds=3)).isoformat()
	assert kode(proses(ja, [lagi(w, status="INACTIVE", updated_at=t2)])) == ["baru"], "an edit with its company unchanged"
	pt_c2 = contoh("perusahaan")  # made after switching off: CEK-C's own
	assert kode(proses(jc, [pt_c2])) == ["baru"]
	assert not frappe.db.get_value("Perusahaan SPBE", pt_c2["data"]["id"], "dibagi_mor")
	assert kode(proses(ja, [lagi(a, company_id=pt_c2["data"]["id"], updated_at=t2)])) == ["perusahaan-tidak-ada"]
	assert kode(proses(ja, [lagi(a, company_id=pt_c["data"]["id"], updated_at=t2)])) == ["baru"], "a once-shared company"
	# a MOR-made crew (no spbe): the cloud's row wins, a PC's copy changes nothing
	mor_pt = master_spbe._simpan("perusahaan", None, {"mor": "MOR 3", "nama": "PT MOR Uji", "code": "MOR-UJ", "kind": "AGENT", "status": "ACTIVE"})
	mor_w = master_spbe._simpan(
		"awak", None, {"mor": "MOR 3", "nama": "Awak MOR", "role": "DRIVER", "company_id": mor_pt, "status": "ACTIVE"}
	)
	x = contoh("awak", id=mor_w, company_id=mor_pt, name="Diganti PC", updated_at=t)
	assert kode(proses(ja, [x])) == ["sudah"] and frappe.db.get_value("Awak SPBE", mor_w, "nama") == "Awak MOR"
	# Face ID status (2026-12-31): per SPBE, also for a MOR-made or shared crew; the newest report wins, nothing else moves
	di = lambda n: {k: v["ada"] for k, v in json.loads(frappe.db.get_value("Awak SPBE", n, "wajah_di") or "{}").items()}  # noqa: E731
	jam = lambda detik: (datetime.now(UTC) - timedelta(seconds=detik)).isoformat()  # noqa: E731
	assert di(mor_w) == {}, "an older PC sends no face status: unknown, not none"
	modified = frappe.db.get_value("Awak SPBE", mor_w, "modified")
	punya = lagi(x, face_registered=True, face_at=jam(60))
	assert kode(proses(ja, [punya])) == ["baru"] and di(mor_w) == {"CEK-A": 1}
	assert kode(proses(ja, [punya])) == ["sudah"], "a resent status"
	assert kode(proses(ja, [lagi(x, face_registered=False, face_at=jam(90))])) == ["sudah"] and di(mor_w) == {"CEK-A": 1}, "older"
	assert kode(proses(jc, [lagi(x, face_registered=False, face_at=jam(50))])) == ["baru"] and di(mor_w) == {"CEK-A": 1, "CEK-C": 0}
	assert kode(proses(ja, [lagi(x, face_registered=False, face_at=jam(40))])) == ["baru"] and di(mor_w) == {"CEK-A": 0, "CEK-C": 0}
	assert frappe.db.get_value("Awak SPBE", mor_w, ["nama", "modified"]) == ("Awak MOR", modified), "a face status moved the crew"
	assert kode(proses(jb, [lagi(x, face_registered=True, face_at=jam(30))])) == ["sudah"] and "CEK-B" not in di(mor_w), "another MOR's PC"
	sendiri = contoh("awak", company_id=mor_pt, face_registered=False, face_at=jam(60))
	assert kode(proses(ja, [sendiri])) == ["baru"] and di(sendiri["data"]["id"]) == {"CEK-A": 0}
	assert kode(proses(ja, [lagi(sendiri, face_registered=True, face_at=jam(20))])) == ["baru"] and di(sendiri["data"]["id"]) == {"CEK-A": 1}
	titip = lagi(sendiri, name="Bukan Milik C", face_registered=True, face_at=jam(10))
	assert kode(proses(jc, [titip])) == ["id-spbe-lain"], "another gate's unshared crew"
	frappe.db.set_value("Awak SPBE", sendiri["data"]["id"], "dibagi_mor", 1)
	assert kode(proses(jc, [titip])) == ["baru"] and di(sendiri["data"]["id"]) == {"CEK-A": 1, "CEK-C": 1}
	assert frappe.db.get_value("Awak SPBE", sendiri["data"]["id"], "nama") == sendiri["data"]["name"]
	assert kode(proses(ja, [contoh("awak", company_id=mor_pt, face_registered="ya")])) == ["face_registered-tipe"]
	# a cloud-made crew of this gate (seq 0): its face alone leaves the row the cloud's, a real edit makes it the gate's
	frappe.db.set_value("Awak SPBE", mor_w, {"spbe": "CEK-A", "code": None})
	muka = contoh("awak", id=mor_w, company_id=mor_pt, name="Awak MOR", role="DRIVER", status="ACTIVE", consent_at=None, license_valid_until=None, updated_at=jam(0), face_registered=True, face_at=jam(0))
	assert kode(proses(ja, [muka])) == ["baru"] and di(mor_w)["CEK-A"] == 1
	assert not any(frappe.db.get_value("Awak SPBE", mor_w, ["seq", "code"])), "a face made the cloud's crew a tablet's"
	assert kode(proses(ja, [lagi(muka, name="Awak MOR Dua", updated_at=jam(0))])) == ["baru"]
	assert frappe.db.get_value("Awak SPBE", mor_w, "nama") == "Awak MOR Dua"
	# consent withdrawn at the gate (null, contract 4.9) is a real edit too, never taken for a face-only resend
	frappe.db.set_value("Awak SPBE", mor_w, {"seq": 0, "consent_at": "2026-12-17 00:00:00"})
	cabut = lagi(muka, name="Awak MOR Dua", updated_at=jam(0), face_registered=False, face_at=jam(0))
	assert kode(proses(ja, [cabut])) == ["baru"] and di(mor_w)["CEK-A"] == 0
	assert frappe.db.get_value("Awak SPBE", mor_w, "consent_at") is None, "a withdrawn consent stayed on the cloud"
	# a crew of a MOR-made company is fine; another SPBE's crew id is id-spbe-lain
	assert kode(proses(ja, [contoh("awak", company_id=mor_pt)])) == ["baru"]
	assert kode(proses(jb, [lagi(a, updated_at=datetime.now(UTC).isoformat())])) == ["id-spbe-lain"]


def _uji_sop(ja, jb, contoh, lagi):
	"""The SOP gate flow (2026-12-17, inside `_check_kirim`'s rollback): the visit's new keys and OWNER, the GR a BAST
	books once, `ketidaksesuaian` and `palang`, the GI door's core, a MOR-made master the gate cannot overwrite."""
	import uuid

	def kode(jawab) -> list:
		return [j.get("alasan") or j["hasil"] for j in jawab]

	def gr(visit: str) -> list:
		return frappe.get_all(STOK, {"jenis": "GR", "visit_id": visit}, ["spbe", "kg", "document_number", "sumber"])

	sop = {
		"bast_number": "BAST/12/001", "bast_at": contoh("visit")["data"]["gate_in_at"], "bast_kg": "18000.5",
		"bast_manual": True, "bast_by_name": "Andi", "verified_by_name": "Kepala Regu Budi",
		"verified_at": contoh("visit")["data"]["gate_in_at"], "cylinders_in": 0, "cylinders_out": 0,
		"approver_code": "MGR-01", "approver_name": "Pak Manager", "substitute": True,
		"substitute_reason": "Supir utama sakit hari ini", "other_mor": "MOR 1", "manual": False,
	}
	v = contoh("visit", **sop)
	assert kode(proses(ja, [v])) == ["baru"], proses(ja, [lagi(v)])
	vid = v["data"]["id"]
	row = frappe.db.get_value(INDUK, vid, ["bast_kg", "bast_manual", "substitute", "other_mor", "manual"], as_dict=True)
	assert float(row.bast_kg) == 18000.5 and row.bast_manual == 1 and row.substitute == 1 and row.manual == 0, row
	assert row.other_mor == "MOR 1", row
	assert [(g.spbe, float(g.kg), g.sumber) for g in gr(vid)] == [("CEK-A", 18000.5, "BAST manual")], gr(vid)
	# a fixed BAST moves the same GR, a resend books nothing more
	assert kode(proses(ja, [lagi(v, bast_kg="18100")])) == ["baru"]
	assert kode(proses(ja, [lagi(v, bast_kg="18100")])) == ["baru"]
	assert [float(g.kg) for g in gr(vid)] == [18100.0], gr(vid)
	# no BAST, no GR; a Truk BPT's visit carries OWNER in both, as the gate writes it (audit 2027-01-02, A1-F1)
	o = contoh("visit", vehicle_type="OWNER", flow="OWNER")
	assert kode(proses(ja, [o])) == ["baru"] and gr(o["data"]["id"]) == []
	for salah in ({"other_mor": "MOR 9"}, {"bast_kg": "0"}, {"substitute": 1}, {"substitute_reason": "x"}):
		assert kode(proses(ja, [contoh("visit", **salah)]))[0].startswith(tuple(salah)), salah

	# ketidaksesuaian and palang land at the sender's SPBE
	t = contoh("ketidaksesuaian")
	p = contoh("palang")
	assert kode(proses(ja, [t, p])) == ["baru", "baru"]
	assert frappe.db.get_value("Ketidaksesuaian SPBE", t["data"]["id"], "spbe") == "CEK-A"
	assert frappe.db.get_value("Event Palang SPBE", p["data"]["id"], ["spbe", "basis"]) == ("CEK-A", "OVERRIDE")
	assert kode(proses(ja, [contoh("palang", basis="LAINNYA")])) == ["basis-rentang"]

	# GI: kg = cylinders x size, once per visit, a visit of another SPBE refused, bad input 417
	gv = str(uuid.uuid4())
	h = _gi(ja, gv, "LPG_3KG", "10", "LO/1/1", "B 1 AA")
	assert h["hasil"] == "baru" and h["kg"] == "30.000" and h["gi_number"].startswith("GI-"), h
	assert _gi(ja, gv, "LPG_3KG", 10) == {**h, "hasil": "sudah"}
	assert frappe.db.count(STOK, {"jenis": "GI", "visit_id": gv}) == 1
	m = frappe.db.get_value(STOK, h["gi_number"], ["spbe", "mor", "cylinders", "product"], as_dict=True)
	assert (m.spbe, m.mor, m.cylinders, m.product) == ("CEK-A", "MOR 3", 10, "LPG_3KG"), m
	for args in (
		(vid, "LPG_3KG", 1), (gv, "LPG_3KG", 1), (str(uuid.uuid4()), "LPG_BULK", 1), (str(uuid.uuid4()), "LPG_3KG", 0),
		(str(uuid.uuid4()), "LPG_3KG", True), ("x", "LPG_3KG", 1), (str(uuid.uuid4()), "LPG_3KG", 1, "a<b"),
	):
		# vid is CEK-A's visit and gv CEK-A's GI: CEK-B may post neither
		_harus_417(lambda a=args: _gi(jb, *a), "Parameter tidak valid. ID")

	# a master Pertamina MOR made (no spbe): the gate's copy with the same id changes nothing
	pt = contoh("perusahaan")
	frappe.get_doc(
		{"doctype": "Perusahaan SPBE", "mor": "MOR 3", "code": "MOR-PT", "nama": "PT Dari MOR", "kind": "AGENT", "status": "ACTIVE"}
	).insert(ignore_permissions=True, set_name=pt["data"]["id"])
	assert kode(proses(ja, [pt])) == ["sudah"]
	assert frappe.db.get_value("Perusahaan SPBE", pt["data"]["id"], ["nama", "spbe"]) == ("PT Dari MOR", None)
	# a gate-made master gets its SPBE's MOR
	baru = contoh("perusahaan")
	assert kode(proses(ja, [baru])) == ["baru"]
	assert frappe.db.get_value("Perusahaan SPBE", baru["data"]["id"], ["mor", "status"]) == ("MOR 3", "ACTIVE")


def _uji_tarik(ja, jb, contoh):
	"""`tarik_dokumen`'s core (inside `_check_kirim`'s rollback): paging, scope, deletes, the item shape, history."""
	from datetime import timedelta

	def kode(jawab) -> list:
		return [j.get("alasan") or j["hasil"] for j in jawab]

	def semua(jaga, kursor=""):
		"""Every page from `kursor`: (items, the last cursor)."""
		hasil = []
		while True:
			h = _tarik(jaga, kursor, TARIK_MAKS)
			hasil += h["dokumen"]
			kursor = h["kursor"]
			if not h["ada_lagi"]:
				return hasil, kursor

	def tua(detik: int, nama=None):
		"""Move the test SPBEs' rows (or `nama`) back in time, past the SETTLE window, order kept."""
		syarat, nilai = ("name in %s", [tuple(nama)]) if nama else ("spbe in %s", [("CEK-A", "CEK-B")])
		frappe.db.sql(
			f"update `tabDokumen SPBE` set modified = modified - interval %s second where {syarat}", [detik, *nilai]
		)  # inside _check_kirim's rollback; nothing to replicate

	# fresh rows are sent at once, but the cursor stops before them (the check's own SPBEs hold only fresh rows)
	harap_a = set(frappe.get_all("Dokumen SPBE", {"spbe": "CEK-A", "type": ("in", JENIS_TARIK)}, pluck="name"))
	segar, k = semua(ja)
	assert harap_a and {d["id"] for d in segar} == harap_a and k == "", "a row younger than SETTLE was held back"
	tua(7200)
	_, awal_a = semua(ja)
	assert awal_a != "", "settled rows move the cursor"
	# three rows at CEK-A (the last one soft-deleted), one DO (a type the cloud never issues), one row at CEK-B
	tiga = [contoh("dokumen", number=f"TRK/{i}") for i in range(3)]
	tiga[2]["data"]["deleted_at"] = tiga[2]["data"]["created_at"]
	do = contoh("dokumen", type="DO", number="TRK/DO")
	assert kode(proses(ja, [*tiga, do])) == ["baru"] * 4
	lain = contoh("dokumen", number="TRK/B")
	assert kode(proses(jb, [lain])) == ["baru"]
	id3 = [t["data"]["id"] for t in tiga]
	# a fresh tail is cut to the page and makes no ada_lagi; the same cursor sends it again
	for _ in range(2):
		h = _tarik(ja, awal_a, 2)
		assert [d["id"] for d in h["dokumen"]] == id3[:2] and h["ada_lagi"] is False and h["kursor"] == awal_a, h
	# the first one settles: the cursor passes it and stops before the second, which comes again
	tua(3600, id3[:1])
	h = _tarik(ja, awal_a, 2)
	assert [d["id"] for d in h["dokumen"]] == id3[:2] and h["ada_lagi"] is False and h["kursor"] != awal_a, h
	h = _tarik(ja, h["kursor"], 2)
	assert [d["id"] for d in h["dokumen"]] == id3[1:] and h["ada_lagi"] is False, h
	tua(3600, [*id3[1:], do["data"]["id"], lain["data"]["id"]])

	# paging: 2, then the third, then nothing; the cursor of an empty page is the one sent
	h1 = _tarik(ja, awal_a, 2)
	assert [d["id"] for d in h1["dokumen"]] == id3[:2] and h1["ada_lagi"] is True, h1
	h2 = _tarik(ja, h1["kursor"], 2)
	assert [d["id"] for d in h2["dokumen"]] == id3[2:] and h2["ada_lagi"] is False, h2
	h3 = _tarik(ja, h2["kursor"], 2)
	assert h3["dokumen"] == [] and h3["ada_lagi"] is False and h3["kursor"] == h2["kursor"], h3
	assert h1["versi"] == 1 and h1["waktu_server"][10] == "T" and h1["waktu_server"][-6] in "+-", h1["waktu_server"]
	# deletes: returned, with deleted_at
	assert h2["dokumen"][0]["deleted_at"], h2["dokumen"][0]

	# scope: never another SPBE's row, never a DO; every CEK-A SPA/LO, cancelled and deleted included
	semua_a, _ = semua(ja)
	ids = [d["id"] for d in semua_a]
	harap = set(frappe.get_all("Dokumen SPBE", {"spbe": "CEK-A", "type": ("in", JENIS_TARIK)}, pluck="name"))
	assert set(ids) == harap and len(ids) == len(harap), (len(ids), len(harap))
	assert lain["data"]["id"] not in ids and do["data"]["id"] not in ids
	assert {d["status"] for d in semua_a} >= {"OPEN"}, "CEK-A's documents"

	# the item: exactly the section 4.8 keys plus conflict and riwayat, wire values (codes, decimal text, zoned times)
	item = h1["dokumen"][0]
	assert set(item) == set(KUNCI_ITEM), sorted(set(item) ^ set(KUNCI_ITEM))
	assert item["qty"] == "1000.000" and item["type"] == "SPA" and item["uom"] == "KG", item
	assert item["created_at"][-6] in "+-" and item["valid_to"][-6] in "+-", item
	assert item["source"] == "GATE" and item["cloud_checked"] is False and item["conflict"] is False, item
	assert item["riwayat"] == [] and item["deleted_at"] is None, item
	# a gate row stored without a reason sends the gate's backfill text, or the gate would skip it
	assert item["reason"] == ALASAN_LAMA, item
	# a clash: CEK-B's newer LO/9/1 (`_uji_dokumen_bentrok`) carries conflict, CEK-A's older one not
	b_lo = frappe.db.get_value("Dokumen SPBE", {"spbe": "CEK-B", "nomor_kunci": "LO:LO/9/1"}, "name")
	semua_b, _ = semua(jb)
	assert [d["conflict"] for d in semua_b if d["id"] == b_lo] == [True], b_lo
	assert all(d["conflict"] is False for d in semua_a if d["number"] == "LO/9/1")
	# origin: a cloud row says CLOUD and checked
	c = [d for d in semua_a if d["number"] == "LO/9/3"]
	assert c and c[0]["source"] == "CLOUD" and c[0]["cloud_checked"] is True, c
	assert c[0]["reason"] is None, "a cloud row without a reason got the gate's backfill text"

	# history: newest first, at most RIWAYAT_MAKS, one query for the page
	kini = frappe.utils.now_datetime()
	for i in range(RIWAYAT_MAKS + 2):
		perubahan = [{"field": "Jumlah", "lama": "1", "baru": str(i)}]
		catat_riwayat(id3[0], "Gate" if i % 2 else "Cloud", f"Orang {i}", f"Alasan ke {i}", perubahan, kini + timedelta(seconds=i))
	catat_riwayat(id3[1], "Cloud", "Budi", "Salah ketik jumlah", [], kini)
	h = _tarik(ja, awal_a, 2)
	r0, r1 = h["dokumen"][0]["riwayat"], h["dokumen"][1]["riwayat"]
	assert len(r0) == RIWAYAT_MAKS and r0[0]["by_name"] == f"Orang {RIWAYAT_MAKS + 1}", r0[:2]
	assert [x["by_name"] for x in r0] == [f"Orang {i}" for i in range(RIWAYAT_MAKS + 1, 1, -1)], r0
	assert r0[0]["origin"] == "GATE" and r0[1]["origin"] == "CLOUD", r0[:2]
	assert r0[0]["changes"] == [{"field": "Jumlah", "lama": "1", "baru": str(RIWAYAT_MAKS + 1)}], r0[0]
	assert set(r0[0]) == {"id", "at", "by_name", "origin", "reason", "changes"} and r0[0]["at"][-6] in "+-", r0[0]
	assert r1 == [{**r1[0], "by_name": "Budi", "origin": "CLOUD", "reason": "Salah ketik jumlah", "changes": []}], r1
	n = []
	asli = frappe.db.sql

	def hitung(q, *a, **k):
		if "Riwayat Dokumen SPBE" in str(q):
			n.append(1)
		return asli(q, *a, **k)

	frappe.db.sql = hitung
	try:
		_tarik(ja, "", TARIK_MAKS)
	finally:
		frappe.db.sql = asli
	assert len(n) == 1, f"the history was read in {len(n)} queries: one per page"

	# bad input: 417, nothing answered
	for kursor, batas in (
		(awal_a, 0), (awal_a, 501), (awal_a, True), (awal_a, "x"), ("x", 2), ("2026-13-01T00:00:00|abc", 2),
		(f"{awal_a}|x", 2), (5, 2), ("2026-12-01T00:00:00|" + "a" * 141, 2),
	):
		_harus_417(lambda k=kursor, b=batas: _tarik(ja, k, b), "Parameter tidak valid. ID")
	assert len(_tarik(ja, "", "2")["dokumen"]) == 2, "batas as digits (a form post)"

	# an Excel draft (no company) is never pulled; once completed its `modified` moves and the next pull sends it
	tua(3600)
	_, k0 = semua(ja)
	kini = frappe.utils.now_datetime()
	draf = frappe.get_doc({
		"doctype": "Dokumen SPBE", "spbe": "CEK-A", "type": "LO", "number": "IMP/TRK/1", "product": "LPG_3KG",
		"qty": 0, "uom": "CYL", "status": "OPEN", "sumber": "Import Excel", "valid_from": kini,
		"valid_to": kini + timedelta(days=3), "created_at": kini, "updated_at": kini, "seq": 0,
	}).insert(ignore_permissions=True, set_name=str(uuid.uuid7()))
	assert draf.belum_lengkap == 1, "a draft without a company is marked belum_lengkap"
	assert draf.name not in {d["id"] for d in semua(ja, k0)[0]}, "a fresh draft was pulled"
	tua(3600, [draf.name])
	assert draf.name not in {d["id"] for d in semua(ja, k0)[0]}, "a settled draft was pulled"
	draf.reload()
	draf.company_id, draf.company_name = "PT-UJI-TRK", "PT Uji Tarik"
	draf.save(ignore_permissions=True)
	assert draf.belum_lengkap == 0, "a completed draft keeps its mark"
	assert draf.name in {d["id"] for d in semua(ja, k0)[0]}, "a completed draft is not pulled"


def _harus_417(fungsi, teks: str):
	from bpt import perangkat

	return perangkat._harus(fungsi, frappe.ValidationError, teks)


def _uji_cek(ja, jb):
	"""`cek_dokumen`'s core (inside `_check_kirim`'s rollback)."""
	nama_a = frappe.db.get_value("SPBE", "CEK-A", "nama_spbe")
	# CEK-A holds the older live LO/9/1, CEK-B the newer, clashing one (`_uji_dokumen_bentrok`)
	b = {"ada": True, "status": "OPEN", "spbe_nama": nama_a, "belum_lengkap": False}
	assert _cek(jb, "LO", " lo/9/1") == {**b, "di_spbe_ini": False}
	assert _cek(ja, "LO", "LO/9/1") == {**b, "di_spbe_ini": True}
	# an Import Excel draft is live (its number is taken) but says it is not at the gate yet
	nama = frappe.db.get_value("Dokumen SPBE", {"nomor_kunci": nomor_kunci("LO", "LO/9/1"), "spbe": "CEK-A"})
	frappe.db.set_value("Dokumen SPBE", nama, "belum_lengkap", 1, update_modified=False)
	assert _cek(ja, "LO", "LO/9/1") == {**b, "di_spbe_ini": True, "belum_lengkap": True}
	frappe.db.set_value("Dokumen SPBE", nama, "belum_lengkap", 0, update_modified=False)
	kosong = {"ada": False, "di_spbe_ini": False, "status": None, "spbe_nama": None, "belum_lengkap": False}
	assert _cek(ja, "SPA", "TIDAK/ADA/1") == kosong
	assert _cek(ja, "LO", "LO/9/3") == kosong, "another type is another number (LO/9/3 is an SPA)"
	# a soft-deleted number (TRK/2, `_uji_tarik`) is no live document
	assert _cek(ja, "SPA", "trk/2") == kosong
	for jenis, nomor in (("DO", "LO/9/1"), (None, "x"), ("LO", ""), ("LO", "A" * 51), ("LO", 7), ("LO", "a<b")):
		_harus_417(lambda j=jenis, n=nomor: _cek(ja, j, n), "Parameter tidak valid. ID")


def _uji_pintu_dokumen(palsu, user_a):
	"""The two doors themselves on a faked cloud: the answer, the form emptied, the call limits (429), a non-PC."""
	from bpt import perangkat

	frappe.set_user(user_a)
	with palsu("CEK-A"):
		frappe.local.form_dict = frappe._dict(cmd="bpt.spbe.tarik_dokumen", kursor="", batas=1)
		h = tarik_dokumen(kursor="", batas=1)
		assert set(frappe.local.form_dict) == {"cmd"} and len(h["dokumen"]) == 1 and h["ada_lagi"] is True, h
		c = cek_dokumen(type="LO", number="lo/9/1")
		assert c["ada"] is True and c["di_spbe_ini"] is True, c
		perangkat._harus(lambda: tarik_dokumen(kursor="x"), frappe.ValidationError, "Parameter tidak valid. ID")
		# the 31st call within the window: 429 (30 per 60 s by default, each door its own count)
		for pintu, fn in (("tarik", lambda: tarik_dokumen(batas=1)), ("cek", lambda: cek_dokumen(type="SPA", number="X"))):
			frappe.cache.delete(_kunci_batas(user_a, pintu))
			for _ in range(BATAS_PINTU[pintu][1]):
				fn()
			perangkat._harus(fn, frappe.RateLimitExceededError, "Ditolak. ID")
			frappe.cache.delete(_kunci_batas(user_a, pintu))
		# the daily caps of `cari` and `daftar_tag` (leak hunt 2026-12-17): the next call past the cap is 429
		for pintu, fn in (("cari", lambda: cari(plate="ZZ 0000 XX")), ("tag", lambda: daftar_tag(vehicle_id="x"))):
			harian = frappe.cache.make_key(f"bpt_spbe_harian_{pintu}:{user_a}:{frappe.utils.today()}")
			frappe.cache.set(harian, HARIAN_PINTU[pintu][1])
			try:
				perangkat._harus(fn, frappe.RateLimitExceededError, "Ditolak. ID")
			finally:
				frappe.cache.delete(harian)
				frappe.cache.delete(_kunci_batas(user_a, pintu))
		assert cari(plate="ZZ 0000 XX") == {"ada": False}, "cari under its cap"
		frappe.cache.delete(frappe.cache.make_key(f"bpt_spbe_harian_cari:{user_a}:{frappe.utils.today()}"))
		frappe.cache.delete(_kunci_batas(user_a, "cari"))
		frappe.set_user("Administrator")
		for fn in (lambda: tarik_dokumen(), lambda: cek_dokumen(type="SPA", number="X")):
			replikasi.reset_tolak()  # one audit line per user a minute: each refusal read by its own
			e = perangkat._harus(fn, frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) == "tolak:spbe:bukan-spbe", perangkat._sebab(e)
	frappe.set_user(user_a)
	with replikasi.konfig_uji(bpt_mode="tunggal"), perangkat._gerbang_uji(None):
		replikasi.reset_tolak()
		e = perangkat._harus(lambda: tarik_dokumen(), frappe.PermissionError, "Ditolak. ID")
		assert perangkat._sebab(e) in ("tolak:spbe:mode", "tolak:perangkat:mode"), perangkat._sebab(e)
	frappe.set_user("Administrator")


def _uji_dokumen_bentrok(ja, jb, contoh):
	"""Dokumen SPBE's origin, maker, reason and number clashes (inside `_check_kirim`'s rollback)."""
	import copy
	import uuid

	def kode(jawab) -> list:
		return [j.get("alasan") or j["hasil"] for j in jawab]

	assert normalise_number("  lo/2612/ 00012 ") == "LO/2612/ 00012"
	assert normalise_number("lo/2612/00012") == "LO/2612/00012"
	assert nomor_kunci("LO", " lo/9/1") == "LO:LO/9/1"
	# the same number from two SPBEs: the newer row points at the older, the older at nothing
	d1, d2 = contoh("dokumen", type="LO", number="LO/9/1"), contoh("dokumen", type="LO", number=" lo/9/1")
	assert kode(proses(ja, [d1])) == ["baru"] and kode(proses(jb, [d2])) == ["baru"]
	i1, i2 = d1["data"]["id"], d2["data"]["id"]
	assert frappe.db.get_value("Dokumen SPBE", i2, "bentrok_dengan") == i1, "the newer row must point at the older"
	assert not frappe.db.get_value("Dokumen SPBE", i1, "bentrok_dengan"), "the older row is marked"
	assert tandai_bentrok(i2) == i1 and tandai_bentrok(i1) == i2
	# a mark follows the live rows (Abel 2026-12-20: it stayed after its other row was cancelled): a third row points
	# at the oldest, cancelling the oldest moves the newer marks onto the next one, and a lone live row has none
	def tanda(i):
		return frappe.db.get_value("Dokumen SPBE", i, "bentrok_dengan") or None

	def batalkan(d, j):
		x = copy.deepcopy(d)
		x["event_id"], x["seq"] = str(uuid.uuid4()), d["seq"] + 100000
		x["data"]["status"] = "CANCELLED"
		assert kode(proses(j, [x])) == ["baru"]

	e = [contoh("dokumen", type="LO", number="LO/9/8") for _ in range(3)]
	for d, j in zip(e, (ja, jb, jb)):
		assert kode(proses(j, [d])) == ["baru"]
	e1, e2, e3 = (d["data"]["id"] for d in e)
	assert (tanda(e1), tanda(e2), tanda(e3)) == (None, e1, e1)
	batalkan(e[0], ja)
	assert (tanda(e1), tanda(e2), tanda(e3)) == (None, None, e2)
	assert tandai_bentrok(e1) is None and tandai_bentrok(e2) == e3
	batalkan(e[1], jb)
	assert (tanda(e2), tanda(e3)) == (None, None) and tandai_bentrok(e3) is None
	# another type, or a cancelled one, never clashes
	d3 = contoh("dokumen", type="SPA", number="LO/9/1")
	assert kode(proses(ja, [d3])) == ["baru"] and not frappe.db.get_value("Dokumen SPBE", d3["data"]["id"], "bentrok_dengan")
	# a manual gate document: origin, maker and reason stored under the screen's labels
	g = contoh(
		"dokumen", number="LO/9/2", source="GATE", reason="Truk datang tanpa LO", created_by_name="Budi", cloud_checked=False
	)
	assert kode(proses(ja, [g])) == ["baru"]
	row = frappe.db.get_value(
		"Dokumen SPBE", g["data"]["id"], ["sumber", "alasan", "dibuat_oleh", "cek_cloud", "nomor_kunci"], as_dict=True
	)
	assert row == {
		"sumber": "Manual gate", "alasan": "Truk datang tanpa LO", "dibuat_oleh": "Budi",
		"cek_cloud": "Belum dicek cloud", "nomor_kunci": "SPA:LO/9/2",
	}, row
	# a PC cannot make a new row look cloud-issued: CLOUD on insert is refused, nothing stored
	c = contoh("dokumen", number="LO/9/3", source="CLOUD", cloud_checked=True)
	assert kode(proses(ja, [c])) == ["source-cloud"]
	assert not frappe.db.exists("Dokumen SPBE", c["data"]["id"])
	# a cloud-issued row (as `dokumen_spbe.buat` stores it), then the gate's echo of it (IN_USE): applied, still Cloud
	c["data"]["source"] = "GATE"
	assert kode(proses(ja, [c])) == ["baru"]
	awan = frappe.get_doc("Dokumen SPBE", c["data"]["id"])
	awan.sumber, awan.cek_cloud = "Cloud", "Sudah dicek"
	awan.save(ignore_permissions=True)
	c2 = copy.deepcopy(c)
	c2["event_id"], c2["seq"] = str(uuid.uuid4()), c["seq"] + 100000
	c2["data"].update(source="CLOUD", status="IN_USE")
	assert kode(proses(ja, [c2])) == ["baru"]
	assert frappe.db.get_value("Dokumen SPBE", c["data"]["id"], ["sumber", "cek_cloud", "status"]) == (
		"Cloud", "Sudah dicek", "IN_USE",
	)
	# refused values
	for ubah, harap in (
		({"source": "X"}, "source-rentang"), ({"source": 1}, "source-tipe"), ({"reason": "<b>x</b>"}, "teks-tidak-aman"),
		({"reason": ""}, "reason-rentang"), ({"created_by_name": "A" * 141}, "created_by_name-rentang"),
		({"cloud_checked": "ya"}, "cloud_checked-tipe"), ({"edit_reason": "x"}, "edit_reason-rentang"),
	):
		x = contoh("dokumen", number="LO/9/4", **ubah)
		assert kode(proses(ja, [x])) == [harap], (ubah, harap)
		assert not frappe.db.exists("Dokumen SPBE", x["data"]["id"])
	# a cancelled or soft-deleted newer row never gets `bentrok_dengan`
	live = contoh("dokumen", type="LO", number="LO/9/6")
	assert kode(proses(ja, [live])) == ["baru"]
	for ubah in ({"status": "CANCELLED"}, {"deleted_at": live["data"]["created_at"]}):
		x = contoh("dokumen", type="LO", number="lo/9/6", **ubah)
		assert kode(proses(jb, [x])) == ["baru"]
		assert not frappe.db.get_value("Dokumen SPBE", x["data"]["id"], "bentrok_dengan"), ubah
		assert tandai_bentrok(x["data"]["id"]) is None
	# an update without the four optional fields keeps them
	k = contoh("dokumen", number="LO/9/7", source="GATE", reason="Truk datang tanpa LO", created_by_name="Budi")
	assert kode(proses(ja, [k])) == ["baru"]
	k2 = copy.deepcopy(k)
	k2["event_id"], k2["seq"] = str(uuid.uuid4()), k["seq"] + 100000
	for f in ("source", "reason", "created_by_name", "cloud_checked"):
		k2["data"].pop(f, None)
	k2["data"]["status"] = "IN_USE"
	assert kode(proses(ja, [k2])) == ["baru"]
	r = frappe.db.get_value("Dokumen SPBE", k["data"]["id"], ["status", "sumber", "alasan", "dibuat_oleh"], as_dict=True)
	assert r == {"status": "IN_USE", "sumber": "Manual gate", "alasan": "Truk datang tanpa LO", "dibuat_oleh": "Budi"}, r
	# a later item claiming CLOUD for that gate-typed row: applied, the origin stays the gate's
	k3 = copy.deepcopy(k2)
	k3["event_id"], k3["seq"] = str(uuid.uuid4()), k2["seq"] + 1
	k3["data"]["source"] = "CLOUD"
	assert kode(proses(ja, [k3])) == ["baru"]
	assert frappe.db.get_value("Dokumen SPBE", k["data"]["id"], "sumber") == "Manual gate"
	# an old sender without the four fields still gets `baru`, and the override's `reason` is still its own
	assert kode(proses(ja, [contoh("dokumen", number="LO/9/5")])) == ["baru"]
	o = contoh("override")
	assert kode(proses(ja, [o])) == ["baru"]
	assert frappe.db.get_value("Override SPBE", o["data"]["id"], "reason") == o["data"]["reason"]


def _uji_dokumen_status(ja, contoh):
	"""The status rank (final review, 2026-12-16): a write never lowers a document's status, a higher one wins even when
	its item loses the (updated_at, seq) race; a hard-deleted cloud document's news answers `sudah` (inside
	`_check_kirim`'s rollback)."""
	import copy
	import uuid
	from datetime import UTC, datetime, timedelta

	kini = datetime.now(UTC)

	def t(menit: int) -> str:
		return (kini - timedelta(minutes=menit)).isoformat()

	def kode(jawab) -> list:
		return [j.get("alasan") or j["hasil"] for j in jawab]

	def lagi(item: dict, menit: int, **ubah) -> dict:
		b = copy.deepcopy(item)
		b["event_id"], b["seq"] = str(uuid.uuid4()), item["seq"] + 1
		b["data"].update(updated_at=t(menit), **ubah)
		return b

	def awan(nama: str, menit: int, **ubah):
		"""The cloud's own write (`dokumen_spbe.batal`/`ubah`): fields and updated_at, seq untouched."""
		doc = frappe.get_doc("Dokumen SPBE", nama)
		doc.update(ubah)
		doc.updated_at = frappe.utils.now_datetime() - timedelta(minutes=menit)
		doc.save(ignore_permissions=True)

	def baris(nama: str):
		return frappe.db.get_value("Dokumen SPBE", nama, ["status", "qty"])

	assert [RANG_STATUS[s] for s in ("OPEN", "CANCELLED", "IN_USE", "CONSUMED")] == [0, 1, 2, 3]
	# a cloud cancel, then the gate's NEWER edit still saying OPEN: its fields apply, the status stays CANCELLED
	a = contoh("dokumen", number="RANG/1", created_at=t(30), updated_at=t(30))
	assert kode(proses(ja, [a])) == ["baru"]
	awan(a["data"]["id"], 20, status="CANCELLED")
	assert kode(proses(ja, [lagi(a, 10, qty="7")])) == ["baru"]
	assert baris(a["data"]["id"]) == ("CANCELLED", 7), baris(a["data"]["id"])
	# an older OPEN never reopens it either
	assert kode(proses(ja, [lagi(a, 25)])) == ["sudah"] and baris(a["data"]["id"])[0] == "CANCELLED"
	# CONSUMED after CANCELLED (an older item): CONSUMED, the other fields stay the stored ones
	assert kode(proses(ja, [lagi(a, 28, status="CONSUMED", qty="9")])) == ["baru"]
	assert baris(a["data"]["id"]) == ("CONSUMED", 7), baris(a["data"]["id"])
	# a gate IN_USE older than a cloud edit: IN_USE, the cloud's quantity stays
	b = contoh("dokumen", number="RANG/2", created_at=t(30), updated_at=t(30))
	assert kode(proses(ja, [b])) == ["baru"]
	awan(b["data"]["id"], 10, qty=55)
	assert kode(proses(ja, [lagi(b, 20, status="IN_USE", qty="3")])) == ["baru"]
	assert baris(b["data"]["id"]) == ("IN_USE", 55), baris(b["data"]["id"])
	# a newer OPEN after IN_USE: fields apply, IN_USE stays; the same rank again is `sudah` when older
	assert kode(proses(ja, [lagi(b, 5, qty="4")])) == ["baru"] and baris(b["data"]["id"]) == ("IN_USE", 4)
	assert kode(proses(ja, [lagi(b, 25, status="IN_USE")])) == ["sudah"]
	# a cloud document hard-deleted in the cloud: the gate's later status update answers `sudah`, nothing stored
	c = contoh("dokumen", number="RANG/3")
	assert kode(proses(ja, [c])) == ["baru"]
	awan(c["data"]["id"], 1, sumber="Cloud", cek_cloud="Sudah dicek")
	frappe.delete_doc("Dokumen SPBE", c["data"]["id"], ignore_permissions=True)
	assert kode(proses(ja, [lagi(c, 0, source="CLOUD", status="IN_USE")])) == ["sudah"]
	assert not frappe.db.exists("Dokumen SPBE", c["data"]["id"])
	# a new id claiming CLOUD is still refused
	assert kode(proses(ja, [contoh("dokumen", number="RANG/4", source="CLOUD")])) == ["source-cloud"]


def _check_data() -> str:
	"""`bench --site bpt.localhost execute bpt.spbe._check_data`: `data()` per role over `peran._cek_spbe`'s two test
	SPBEs (CEK-SPBE-1 in MOR 1, CEK-SPBE-3 in MOR 3): Pertamina lists both, mor3 only its MOR's and an empty answer
	for the other; CNR's operator, owner and a throwaway Admin SPBE only the gate row linked to CNR (`_cek_data_spbe`),
	a BPT-only owner is refused; a company name with `&` and a quote comes back as stored. Rolled back."""
	import uuid

	from bpt import setup

	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	assert frappe.db.exists("DocType", "SPBE"), "no DocType SPBE: run bench --site bpt.localhost migrate"
	pemilik = next(s["pemilik"] for s in setup.SITUS if s["kode"] == "SMD")
	frappe.set_user("Administrator")
	try:
		for kode, mor, nama in peran.SPBE_UJI:
			assert not frappe.db.exists("SPBE", kode), f"SPBE {kode} exists: delete the leftover test row"
			frappe.get_doc({"doctype": "SPBE", "kode": kode, "nama_spbe": f"SPBE Uji {kode}", "mor": mor}).insert(
				ignore_permissions=True
			)
			masuk = str(uuid.uuid4())
			frappe.get_doc(
				{
					"doctype": INDUK, "name": nama, "spbe": kode, "flow": "RECEIVING", "state": "IN_SITE",
					"plate": f"B 1 {kode[-1]}", "company_name": "PT A & B 'Jaya'", "vehicle_type": "SKID_TANK",
					"driver_name": f"Ujang Ma'ruf {kode[-1]}",
					"gate_in_at": frappe.utils.now_datetime(), "in_attempt_id": masuk,
				}
			).insert(ignore_permissions=True)
			frappe.get_doc(
				{
					"doctype": "Override SPBE", "name": str(uuid.uuid4()), "spbe": kode, "attempt_id": masuk,
					"hold_code": "FACE_MISMATCH", "action": "ALLOW", "reason": "Dicek manual oleh petugas",
					"lane_code": "IN-1",
				}
			).insert(ignore_permissions=True)
			frappe.get_doc(
				{
					"doctype": "Kendaraan SPBE", "name": str(uuid.uuid4()), "spbe": kode, "mor": mor, "plate_display": f"B 1 {kode[-1]}",
					"company_name": "PT A & B 'Jaya'", "type": "SKID_TANK", "status": "ACTIVE",
				}
			).insert(ignore_permissions=True)
			# a row the PC deleted (`deleted_at` set) is no live data: not listed
			hapus = frappe.utils.now_datetime()
			frappe.get_doc(
				{
					"doctype": INDUK, "name": str(uuid.uuid4()), "spbe": kode, "flow": "RECEIVING", "state": "IN_SITE",
					"plate": "B 9 DEL", "company_name": "PT Hapus", "vehicle_type": "SKID_TANK", "deleted_at": hapus,
					"gate_in_at": frappe.utils.now_datetime(), "in_attempt_id": str(uuid.uuid4()),
				}
			).insert(ignore_permissions=True)
			frappe.get_doc(
				{
					"doctype": "Override SPBE", "name": str(uuid.uuid4()), "spbe": kode, "attempt_id": masuk,
					"hold_code": "PLATE_MISMATCH", "action": "REJECT", "reason": "Dihapus oleh PC SPBE", "lane_code": "IN-1",
					"deleted_at": hapus,
				}
			).insert(ignore_permissions=True)
			frappe.get_doc(
				{
					"doctype": "Kendaraan SPBE", "name": str(uuid.uuid4()), "spbe": kode, "mor": mor, "plate_display": "B 9 DEL",
					"company_name": "PT Hapus", "type": "SKID_TANK", "status": "ACTIVE", "deleted_at": hapus,
				}
			).insert(ignore_permissions=True)

		def sebagai(user, spbe=None):
			frappe.set_user(user)
			try:
				return data(spbe)
			finally:
				frappe.set_user("Administrator")

		kunci = {"spbe", "pilih", "kunjungan", "kendaraan", "bisa_hapus"}
		p = sebagai(setup.PERTAMINA_USER)
		assert set(p) == kunci, p.keys()
		assert {"CEK-SPBE-1", "CEK-SPBE-3"} <= {s.name for s in p["spbe"]}, "Pertamina must list every SPBE"
		m = sebagai(setup.MOR_USER)
		assert "CEK-SPBE-3" in {s.name for s in m["spbe"]} and {s.mor for s in m["spbe"]} == {"MOR 3"}, (
			f"mor3 lists another MOR's SPBE: {m['spbe']} (restart bench start after a hooks.py edit?)"
		)
		m3 = sebagai(setup.MOR_USER, "CEK-SPBE-3")
		assert m3["pilih"] == "CEK-SPBE-3" and len(m3["kunjungan"]) == 1, f"a deleted visit or another SPBE's is listed: {m3}"
		# vehicles are the SPBE's MOR's (master data, 2026-12-17): its own live one, never a deleted one or MOR 1's
		plat = {x["plate_display"] for x in m3["kendaraan"]}
		assert "B 1 3" in plat and not {"B 9 DEL", "B 1 1"} & plat, sorted(plat)
		k = m3["kunjungan"][0]
		assert k.company_name == "PT A & B 'Jaya'", f"the company name came back changed: {k.company_name!r}"
		assert k.driver_name == "Ujang Ma'ruf 3", f"the driver's name came back changed: {k.driver_name!r}"
		# the driver's name reaches a reader of its SPBE only: mor3's answer for MOR 1 holds no visit (checked below)
		assert k["override"] == [{"hold_code": "FACE_MISMATCH", "action": "ALLOW"}], k["override"]
		assert "in_attempt_id" not in k and k.state == "IN_SITE", k
		m1 = sebagai(setup.MOR_USER, "CEK-SPBE-1")
		assert set(m1) == kunci and m1["kunjungan"] == [] and m1["kendaraan"] == [] and m1["pilih"] is None, m1
		p1 = sebagai(setup.PERTAMINA_USER, "CEK-SPBE-1")["kunjungan"]
		assert [x.driver_name for x in p1] == ["Ujang Ma'ruf 1"], f"Pertamina must read MOR 1's visits: {p1}"
		_cek_data_spbe(sebagai, kunci, pemilik)
		# a BPT-only owner reads no SPBE gate data (no SPBE role: spbe.data refuses it)
		mbd = next(s["pemilik"] for s in setup.SITUS if s["kode"] == "MBD")
		frappe.set_user(mbd)
		try:
			data()
		except frappe.PermissionError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"{mbd} read spbe.data")
		finally:
			frappe.set_user("Administrator")
		assert peran.lingkup_spbe(mbd) == "" and peran.kondisi_data_spbe(mbd, INDUK) == "1=0", "a BPT owner's SPBE scope"
		assert frappe.allowed_http_methods_for_whitelisted_func[data] == ["GET"], "data must be GET only"
		assert siapkan_uji not in frappe.whitelisted and isi_uji not in frappe.whitelisted, "dev helpers whitelisted"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
	return "ok"


def _cek_data_spbe(sebagai, kunci: set, pemilik: str):
	"""Task 7 (Setelan Akses, 2026-11-24): an SPBE's owner, operator and Admin SPBE read the gate rows linked to
	their own SPBE Plant Floor (`SPBE.plant_floor`), nothing else; a gate row without one (CEK-SPBE-1/3) is Pertamina's, MOR's and
	System Manager's only. On the seeded CNR, inside _check_data's rollback."""
	import uuid

	from bpt import setup

	tpm = next(s for s in setup.SITUS if s["jenis"] == "SPBE")
	assert frappe.db.exists("Plant Floor", tpm["pf"]), f"{tpm['pf']} is not seeded: run bpt.setup.seed_demo first"
	assert frappe.db.exists("User", tpm["operator"]), f"no {tpm['operator']}: run bpt.setup.seed_demo first"
	assert pemilik == tpm["pemilik"], "SMD's owner is CNR's (setup.SITUS)"
	kode = frappe.db.get_value("SPBE", {"plant_floor": tpm["pf"]}) or "CEK-SPBE-T"
	if kode == "CEK-SPBE-T":
		frappe.get_doc(
			{"doctype": "SPBE", "kode": kode, "nama_spbe": "SPBE Uji CNR", "mor": "MOR 3", "plant_floor": tpm["pf"]}
		).insert(ignore_permissions=True)
	nama = str(uuid.uuid4())
	frappe.get_doc(
		{
			"doctype": INDUK, "name": nama, "spbe": kode, "flow": "RECEIVING", "state": "IN_SITE", "plate": "D 1 CNR",
			"company_name": "PT Uji CNR", "vehicle_type": "SKID_TANK", "driver_name": "Ujang CNR",
			"gate_in_at": frappe.utils.now_datetime(), "in_attempt_id": str(uuid.uuid4()),
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{"doctype": "Kendaraan SPBE", "name": str(uuid.uuid4()), "spbe": kode, "mor": "MOR 3", "plate_display": "D 1 CNR",
		"company_name": "PT Uji CNR", "type": "SKID_TANK", "status": "ACTIVE"}
	).insert(ignore_permissions=True)

	def baca_sendiri(user):
		assert peran.lingkup_spbe(user) == [kode], f"{user}'s SPBE scope: {peran.lingkup_spbe(user)}"
		d = sebagai(user)
		assert set(d) == kunci and [s.name for s in d["spbe"]] == [kode], f"{user} lists other SPBEs: {d['spbe']}"
		assert d["pilih"] == kode and nama in {k.name for k in d["kunjungan"]}, f"{user} doesn't read its visits: {d}"
		assert len(d["kendaraan"]) >= 1, f"{user} doesn't read its vehicles"
		for lain in ("CEK-SPBE-1", "CEK-SPBE-3"):  # gate rows with no plant_floor
			x = sebagai(user, lain)
			assert x["pilih"] is None and x["kunjungan"] == [] and x["kendaraan"] == [], f"{user} reads {lain}: {x}"
		frappe.set_user(user)
		try:
			assert not frappe.get_list("Kunjungan SPBE", filters={"spbe": ("in", ["CEK-SPBE-1", "CEK-SPBE-3"])}), user
			assert not frappe.has_permission("SPBE", doc=frappe.get_doc("SPBE", "CEK-SPBE-3")), f"{user} opens CEK-SPBE-3"
			frappe.clear_messages()
			assert frappe.has_permission(INDUK, doc=frappe.get_doc(INDUK, nama)), f"{user} can't open its visit"
		finally:
			frappe.set_user("Administrator")

	for user in (tpm["operator"], pemilik):
		baca_sendiri(user)
	# an Admin SPBE too once its switch is on (off by default): the page and its download (403 on both until v0.0.155)
	from bpt import akses, laporan_layar

	admin = "cek-admin-spbe-data@contoh.invalid"
	assert not frappe.db.exists("User", admin), f"{admin} exists: delete the leftover test user"
	frappe.get_doc({
		"doctype": "User", "email": admin, "first_name": "Cek Admin SPBE", "user_type": "System User",
		"send_welcome_email": 0, "roles": [{"role": peran.ADMIN_SPBE}],
	}).insert(ignore_permissions=True)  # fmt: skip
	peran.atur(admin, tpm["company"], tpm["pf"])
	semula = akses.baris()

	def saklar(nyala):
		isi = set(semula[peran.ADMIN_SPBE]) - {"data_kendaraan"} | ({"data_kendaraan"} if nyala else set())
		akses._tulis({**semula, peran.ADMIN_SPBE: isi})
		akses.terapkan()
		akses.lupa()

	def unduh(spbe):
		frappe.set_user(admin)
		try:
			return laporan_layar.susun("kunjungan", {"spbe": spbe})
		finally:
			frappe.set_user("Administrator")

	try:
		saklar(True)
		baca_sendiri(admin)
		assert "D 1 CNR" in str(unduh(kode)["bagian"]), "an Admin SPBE's download misses its visit"
		for nyala, lain in ((True, "CEK-SPBE-3"), (False, kode)):  # another SPBE's, then its own with the switch off
			saklar(nyala)
			try:
				unduh(lain)
			except (ValueError, frappe.PermissionError):
				frappe.clear_messages()
			else:
				raise AssertionError(f"an Admin SPBE downloads {lain} with data_kendaraan {'on' if nyala else 'off'}")
	finally:
		akses._tulis(semula)
		akses.terapkan()
		akses.lupa()
	# the dual owner still reads its BPT's retests, and only SMD's
	frappe.set_user(pemilik)
	try:
		smd = next(s["pf"] for s in setup.SITUS if s["kode"] == "SMD")
		assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == {smd}, "pemilik.smd's retests"
	finally:
		frappe.set_user("Administrator")
	# Pertamina, MOR 3 and System Manager read the linked row too
	assert kode in {s.name for s in sebagai(setup.PERTAMINA_USER)["spbe"]}, "Pertamina lost a linked SPBE"
	assert kode in {s.name for s in sebagai(setup.MOR_USER)["spbe"]}, "mor3 lost MOR 3's linked SPBE"
	# the data boundary is no switch (fix round 1): with `data_kendaraan` switched on for Pemilik BPT and BPT User, a
	# BPT-only owner still reads no gate row (spbe.data refused, the lists empty)
	mbd = next(s["pemilik"] for s in setup.SITUS if s["kode"] == "MBD")
	akses._tulis({r: set(f) | ({"data_kendaraan"} if r in (peran.PEMILIK, peran.OPERATOR) else set()) for r, f in semula.items()})
	akses.terapkan()
	akses.lupa()
	try:
		assert akses.boleh("data_kendaraan", mbd), "the switch did not reach the BPT owner: the case proves nothing"
		frappe.set_user(mbd)
		try:
			data()
		except frappe.PermissionError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"{mbd} read spbe.data with data_kendaraan on")
		for dt in ("SPBE", INDUK, "Kendaraan SPBE"):
			try:
				baris = frappe.get_list(dt, pluck="name", limit_page_length=0)
			except frappe.PermissionError:
				frappe.clear_messages()
				baris = []
			assert not baris, f"{mbd} lists {dt} with data_kendaraan on: {baris[:3]}"
	finally:
		frappe.set_user("Administrator")
		akses._tulis(semula)
		akses.terapkan()
		akses.lupa()
	# an empty scope and a code with a quote are escaped SQL that matches nothing / exactly
	assert peran._spbe_di("x", []) == "1=0" and peran._spbe_di("x", ["A'B"]) == "x in ('A\\'B')", peran._spbe_di("x", ["A'B"])


def _check_foto_lihat() -> str:
	"""`bench --site bpt.localhost execute bpt.spbe._check_foto_lihat`: who sees a gate CCTV photo (spec
	2026-12-21-spbe-foto-gate-twin, section 3). A throwaway private File in a UJBS visit's `foto_masuk`: Administrator,
	Pertamina and mor3 get it in `data`, the File list and the download path (`find_file_by_url`); CNR's operator,
	SMD's owner, a throwaway UJBS SPBE User and Pemilik SPBE (who read the visit), a MOR 1 user and mor3 with Setelan
	Akses `cctv` off get an empty `foto_masuk`, no File row and no download. The same for a photo on a UJBS gate event
	(`foto_cctv` of Kejadian Gate SPBE), which a System Manager also sees. Rolled back; the files removed from disk."""
	import os
	import uuid

	from frappe.core.doctype.file.utils import find_file_by_url

	from bpt import akses, cctv, kejadian, setup

	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	ujb = frappe.db.get_value("SPBE", "UJBS", ["plant_floor", "mor"], as_dict=True)
	assert ujb and ujb.plant_floor and ujb.mor == "MOR 3", "no UJBS gate row linked to its site: run bpt.setup.seed_demo"
	assert "bpt.cctv.kondisi_foto" in frappe.get_hooks("permission_query_conditions").get("File", []), (
		"the cached hooks lack cctv.kondisi_foto: restart bench start, then clear-cache"
	)
	cnr = next(s for s in setup.SITUS if s["kode"] == "CNR")
	smd = next(s["pemilik"] for s in setup.SITUS if s["kode"] == "SMD")
	perusahaan = frappe.db.get_value("Plant Floor", ujb.plant_floor, "company")
	jalur = []
	frappe.set_user("Administrator")
	akses.lupa()
	try:
		akses._tulis(akses.BAWAAN)
		nama = str(uuid.uuid4())
		frappe.get_doc(
			{
				"doctype": INDUK, "name": nama, "spbe": "UJBS", "flow": "RECEIVING", "state": "IN_SITE", "plate": "D 9 FOTO",
				"vehicle_type": "SKID_TANK", "gate_in_at": frappe.utils.now_datetime(), "in_attempt_id": str(uuid.uuid4()),
			}
		).insert(ignore_permissions=True)
		f = frappe.get_doc(
			{
				"doctype": "File", "file_name": f"cek-foto-{secrets.token_hex(6)}.webp", "is_private": 1,
				"attached_to_doctype": INDUK, "attached_to_name": nama, "attached_to_field": "foto_masuk",
				"content": os.urandom(64),
			}
		).insert(ignore_permissions=True)
		jalur.append(frappe.get_site_path("private", "files", f.file_url.rsplit("/", 1)[-1]))
		frappe.db.set_value(INDUK, nama, "foto_masuk", f.file_url, update_modified=False)
		# no "Attachment" comment: it carries the URL to the visit's doc room (kunci.BerkasKunci)
		assert not frappe.db.exists("Comment", {"reference_doctype": INDUK, "reference_name": nama}), "comment"

		kid = str(uuid.uuid4())
		e = frappe.new_doc(kejadian.DT)
		e.update({"spbe": "UJBS", "code": "PASSAGE", "at": frappe.utils.now_datetime(), "revision": 1})
		e.flags.bpt_kejadian = True
		e.insert(ignore_permissions=True, set_name=kid)
		fk = frappe.get_doc(
			{
				"doctype": "File", "file_name": f"cek-foto-{secrets.token_hex(6)}.webp", "is_private": 1,
				"attached_to_doctype": kejadian.DT, "attached_to_name": kid, "attached_to_field": "foto_cctv",
				"content": os.urandom(64),
			}
		).insert(ignore_permissions=True)
		jalur.append(frappe.get_site_path("private", "files", fk.file_url.rsplit("/", 1)[-1]))
		frappe.db.set_value(kejadian.DT, kid, "foto_cctv", fk.file_url, update_modified=False)
		assert not frappe.db.exists("Comment", {"reference_doctype": kejadian.DT, "reference_name": kid}), "comment"
		VISIT, EVENT = (INDUK, nama, "foto_masuk", f), (kejadian.DT, kid, "foto_cctv", fk)

		def akun(tag, roles, mor=None):
			email = f"cek-foto-{tag}@contoh.test"
			assert not frappe.db.exists("User", email), f"{email} exists: delete the leftover test user"
			u = frappe.get_doc({"doctype": "User", "email": email, "first_name": f"Cek {tag}", "send_welcome_email": 0})
			if mor:
				u.bpt_mor = mor
			for r in roles:
				u.append("roles", {"role": r})
			u.insert(ignore_permissions=True)
			return email

		op_ujb = akun("operator", [peran.OPERATOR_SPBE])
		peran.atur(op_ujb, perusahaan, ujb.plant_floor)
		pemilik_ujb = akun("pemilik", [peran.PEMILIK_SPBE])
		peran.atur(pemilik_ujb, perusahaan)
		mor1 = akun("mor1", [peran.PERTAMINA_MOR], "MOR 1")
		# a Pemantau SPBE sees the photos of the SPBEs picked for it only (Abel 2026-12-30)
		pantau_ujb, pantau_lain = akun("pantau", [peran.PEMANTAU_SPBE]), akun("pantau-lain", [peran.PEMANTAU_SPBE])
		peran.atur_pantau(pantau_ujb, [ujb.plant_floor])
		peran.atur_pantau(pantau_lain, [frappe.db.get_value("Plant Floor", {"bpt_kode": "CNR"})])

		def lihat(user, objek=VISIT):
			"""(row read, its photo field, File listed, downloadable, has_permission) as `user`: the visit through
			`data`, the event through the list."""
			dt, induk, field, f = objek
			frappe.set_user(user)
			akses.lupa()
			try:
				if dt == INDUK:
					k = next((x for x in data("UJBS")["kunjungan"] if x.name == induk), None)
				else:
					k = next(iter(frappe.get_list(dt, filters={"name": induk}, fields=["name", field])), None)
				dibaca = k is not None
				foto = k.get(field) if k else None
				daftar = bool(frappe.get_list("File", filters={"name": f.name}, pluck="name"))
				unduh = find_file_by_url(f.file_url) is not None
				boleh = bool(frappe.has_permission("File", "read", doc=frappe.get_doc("File", f.name), user=user))
				frappe.clear_messages()
				return dibaca, foto, daftar, unduh, boleh
			finally:
				frappe.set_user("Administrator")
				akses.lupa()

		def jalur_lain(user, objek=VISIT):
			"""The side doors of the 2026-12-21 leak hunt, as `user`: (zip_files and email.make refused by blokir,
			the File names in the form's docinfo, the photo field in getdoc's doc and in frappe.client.get_value)."""
			from frappe.client import get_value
			from werkzeug.test import EnvironBuilder
			from werkzeug.wrappers import Request

			from bpt import blokir

			dt, induk, field, f = objek

			def ditolak(metode, **form):
				frappe.local.request = Request(EnvironBuilder(path="/api/method/" + metode, method="POST").get_environ())
				frappe.local.form_dict = frappe._dict(form)
				try:
					blokir.tolak()
					return False
				except frappe.PermissionError:
					frappe.clear_messages()
					return True
				finally:
					frappe.local.request = None
					frappe.local.form_dict = frappe._dict()

			frappe.set_user(user)
			akses.lupa()
			try:
				tolak = (
					ditolak("frappe.core.api.file.zip_files", files=frappe.as_json([f.name])),
					ditolak("frappe.core.doctype.communication.email.make", doctype=dt, name=induk, attachments=f.name),
				)
				# the overrides hooks.py names, as Frappe would call them for these two paths
				over = frappe.get_hooks("override_whitelisted_methods")
				frappe.local.response = frappe._dict(docs=[])
				frappe.get_attr(over["frappe.desk.form.load.getdoc"][-1])(dt, induk)
				lampiran = {a.name for a in frappe.response.docinfo.attachments}
				dok = frappe.response.docs[0].get(field)
				frappe.local.response = frappe._dict(docs=[])
				frappe.get_attr(over["frappe.desk.form.load.get_docinfo"][-1])(doctype=dt, name=induk)
				lampiran |= {a.name for a in frappe.response.docinfo.attachments}
				nilai = (get_value(dt, field, {"name": induk}) or {}).get(field)
				frappe.clear_messages()
				return tolak, f.name in lampiran, dok, nilai
			finally:
				frappe.local.response = frappe._dict(docs=[])
				frappe.set_user("Administrator")
				akses.lupa()

		def form_ditolak(user, objek):
			"""(getdoc, get_docinfo, zip_files, email.make) as `user`: each refused?"""
			from werkzeug.test import EnvironBuilder
			from werkzeug.wrappers import Request

			from bpt import blokir

			dt, induk, _field, f = objek
			over = frappe.get_hooks("override_whitelisted_methods")
			frappe.set_user(user)
			akses.lupa()
			hasil = []
			try:
				for panggil in (
					lambda: frappe.get_attr(over["frappe.desk.form.load.getdoc"][-1])(dt, induk),
					lambda: frappe.get_attr(over["frappe.desk.form.load.get_docinfo"][-1])(doctype=dt, name=induk),
				):
					frappe.local.response = frappe._dict(docs=[])
					try:
						panggil()
						hasil.append(False)
					except frappe.PermissionError:
						hasil.append(True)
				for metode, form in (
					("frappe.core.api.file.zip_files", {"files": frappe.as_json([f.name])}),
					("frappe.core.doctype.communication.email.make", {"doctype": dt, "name": induk, "attachments": f.name}),
				):
					frappe.local.request = Request(EnvironBuilder(path="/api/method/" + metode, method="POST").get_environ())
					frappe.local.form_dict = frappe._dict(form)
					try:
						blokir.tolak()
						hasil.append(False)
					except frappe.PermissionError:
						hasil.append(True)
				return tuple(hasil)
			finally:
				frappe.local.request = None
				frappe.local.form_dict = frappe._dict()
				frappe.local.response = frappe._dict(docs=[])
				frappe.clear_messages()
				frappe.set_user("Administrator")
				akses.lupa()

		for user in ("Administrator", setup.PERTAMINA_USER, setup.MOR_USER):
			assert lihat(user) == (True, f.file_url, True, True, True), (user, lihat(user))
			assert cctv.boleh_lihat("UJBS", user), user
			assert jalur_lain(user) == ((True, True), True, f.file_url, f.file_url), (user, jalur_lain(user))
		# an SPBE's owner and operator read the visit, never its photo
		for user in (op_ujb, pemilik_ujb):
			assert lihat(user) == (True, None, False, False, False), (user, lihat(user))
			assert not cctv.boleh_lihat("UJBS", user), user
			assert jalur_lain(user) == ((True, True), False, None, None), (user, jalur_lain(user))
		# the SPBE roles with `cctv` switched on: their own SPBE's photos, nobody else's (Abel 2026-12-31)
		akses._tulis({**akses.BAWAAN, **{r: akses.BAWAAN[r] | {"cctv"} for r in peran.PERAN_SPBE}})
		akses.terapkan()
		for user in (op_ujb, pemilik_ujb):
			assert lihat(user) == (True, f.file_url, True, True, True), (user, lihat(user))
			# its own File row on that URL would outlive the switch and the age limit (leak hunt 2027-01-01)
			for tempel in ({}, {"attached_to_doctype": INDUK, "attached_to_name": VISIT[1]}):
				frappe.set_user(user)
				try:
					frappe.get_doc({"doctype": "File", "file_url": f.file_url, "is_private": 1, **tempel}).insert()
					raise AssertionError(f"{user} planted a File row on a gate photo {tempel}")
				except frappe.PermissionError:
					frappe.clear_messages()
				finally:
					frappe.set_user("Administrator")
		assert lihat(cnr["operator"])[1:] == (None, False, False, False), "another SPBE's operator with cctv on"
		akses._tulis(akses.BAWAAN)
		akses.terapkan()
		# the Asisten never reads the photo fields: they would go to Anthropic or Google
		from bpt import asisten

		for kolom in FOTO:
			try:
				asisten._pribadi(INDUK, kolom)
				raise AssertionError(f"asisten reads {kolom}")
			except ValueError:
				pass
		# others read neither (CNR's operator, SMD's owner, another MOR)
		for user in (cnr["operator"], smd, mor1):
			if frappe.db.exists("User", user):
				assert lihat(user)[1:] == (None, False, False, False), (user, lihat(user))
		# mor3 with `cctv` off: the visit, no photo
		akses._tulis({**akses.BAWAAN, peran.PERTAMINA_MOR: akses.BAWAAN[peran.PERTAMINA_MOR] - {"cctv"}})
		assert lihat(setup.MOR_USER) == (True, None, False, False, False), lihat(setup.MOR_USER)
		akses._tulis(akses.BAWAAN)
		# a gate event's photo, the same rule
		sysman = akun("sysman", ["System Manager"])
		for user in ("Administrator", sysman, setup.PERTAMINA_USER, setup.MOR_USER):
			assert lihat(user, EVENT) == (True, fk.file_url, True, True, True), (user, lihat(user, EVENT))
			assert jalur_lain(user, EVENT) == ((True, True), True, fk.file_url, fk.file_url), (user, jalur_lain(user, EVENT))
		for user in (op_ujb, pemilik_ujb):
			assert lihat(user, EVENT) == (True, None, False, False, False), (user, lihat(user, EVENT))
			assert jalur_lain(user, EVENT) == ((True, True), False, None, None), (user, jalur_lain(user, EVENT))
		for user in (cnr["operator"], smd, mor1):
			if frappe.db.exists("User", user):
				assert lihat(user, EVENT)[1:] == (None, False, False, False), (user, lihat(user, EVENT))
		# another MOR, another SPBE's monitor: the event's form and both side doors are refused outright
		for user in (mor1, pantau_lain):
			assert form_ditolak(user, EVENT) == (True, True, True, True), user
			assert lihat(user, EVENT) == (False, None, False, False, False), (user, lihat(user, EVENT))
		assert lihat(pantau_ujb, EVENT) == (True, fk.file_url, True, True, True), lihat(pantau_ujb, EVENT)
		assert jalur_lain(pantau_ujb, EVENT) == ((True, True), True, fk.file_url, fk.file_url), jalur_lain(pantau_ujb, EVENT)
		# mor3 with `cctv` off: the event, no photo (`terapkan` takes the level 1 read away, as saving the switch does)
		akses._tulis({**akses.BAWAAN, peran.PERTAMINA_MOR: akses.BAWAAN[peran.PERTAMINA_MOR] - {"cctv"}})
		akses.terapkan()
		assert lihat(setup.MOR_USER, EVENT) == (True, None, False, False, False), lihat(setup.MOR_USER, EVENT)
		assert jalur_lain(setup.MOR_USER, EVENT) == ((True, True), False, None, None), jalur_lain(setup.MOR_USER, EVENT)
		akses._tulis(akses.BAWAAN)
		akses.terapkan()
		# never raises: no SPBE, Guest or an unknown SPBE for a MOR user is no
		assert not cctv.boleh_lihat("TIDAK-ADA", setup.MOR_USER)
		assert not cctv.boleh_lihat(None, setup.PERTAMINA_USER) and not cctv.boleh_lihat("UJBS", "Guest")
		assert cctv.kondisi_foto("Guest").startswith("(ifnull("), cctv.kondisi_foto("Guest")
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		akses.lupa()
		frappe.local.message_log = []
		akses._bersih_cache(akses._DOCTYPE_DIATUR)  # `terapkan` above cached the DocPerms the rollback undid
		frappe.clear_cache()  # and the roles read while its rows existed, as akses._check does
		for j in jalur:
			if os.path.exists(j):
				os.remove(j)
	return "ok"


def _check_foto() -> str:
	"""`bench --site bpt.localhost execute bpt.spbe._check_foto`: the photo door `unggah_foto` on a faked cloud (two
	throwaway SPBEs, a Gate SPBE account and its PC row, the gate header and sidik faked). ok then `sudah`, the stored
	bytes the sent bytes; every refusal code; the daily budget; a PC BPT, Administrator and tunggal refused. Rolled
	back (`frappe.db.commit` a no-op inside), row counts compared, its files removed from disk, its Redis keys deleted."""
	import os
	import uuid

	from PIL import Image
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import kejadian, perangkat
	from bpt.replikasi import konfig_uji

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	pf = frappe.db.get_value("Plant Floor", {"bpt_jenis": "BPT", "bpt_data_contoh": 1, "bpt_kode": ("is", "set")}, "name")
	assert pf, "no sample BPT: run bpt.setup.seed_demo first"
	for s in ("CEK-FA", "CEK-FB"):
		assert not frappe.db.exists("SPBE", s), f"SPBE {s} exists: delete the leftover test row"
	tabel = (INDUK, kejadian.DT, "File", "User", perangkat.DOCTYPE)
	sebelum = {t: frappe.db.count(t) for t in tabel}
	req_asli = getattr(frappe.local, "request", None)
	akun, berkas = [], []
	publish_asli = utils.publish_spbe
	terbit = []
	replikasi.reset_tolak()
	try:
		with perangkat._tanpa_commit():
			perangkat._spbe_uji("CEK-FA", "MOR 3")
			perangkat._spbe_uji("CEK-FB", "MOR 1")
			email = perangkat.siapkan_spbe("CEK-FA", "cek-foto")[0]
			akun.append(email)
			sidik = secrets.token_hex(32)
			frappe.flags.bpt_perangkat = True
			try:
				frappe.get_doc(
					{
						"doctype": perangkat.DOCTYPE, "jenis": "SPBE", "spbe": "CEK-FA", "plant_floor": None,
						"status": "Aktif", "user": email, "sidik": sidik,
					}
				).insert(ignore_permissions=True)
			finally:
				frappe.flags.bpt_perangkat = None
			pc_bpt, _, sidik_bpt = retest._pc_uji(pf, "cek-foto")
			akun.append(pc_bpt)

			def kunjungan(spbe):
				nama = str(uuid.uuid4())
				frappe.get_doc(
					{
						"doctype": INDUK, "name": nama, "spbe": spbe, "flow": "RECEIVING", "state": "IN_SITE",
						"plate": "D 9 FOTO", "vehicle_type": "SKID_TANK", "gate_in_at": frappe.utils.now_datetime(),
						"in_attempt_id": str(uuid.uuid4()),
					}
				).insert(ignore_permissions=True)
				return nama

			va, vb = kunjungan("CEK-FA"), kunjungan("CEK-FB")

			def webp(w=160, h=90, lossless=False) -> bytes:
				# noise: never the same bytes twice, so Frappe's content dedupe never points at an older run's file
				buf = io.BytesIO()
				Image.frombytes("RGB", (w, h), os.urandom(w * h * 3)).save(buf, "WEBP", lossless=lossless, quality=40)
				return buf.getvalue()

			def png() -> bytes:
				buf = io.BytesIO()
				Image.new("RGB", (16, 16)).save(buf, "PNG")
				return buf.getvalue()

			asli = webp()
			assert _ukuran_webp(asli) == (160, 90), _ukuran_webp(asli)
			assert _ukuran_webp(webp(lossless=True)) == (160, 90)
			# headers declaring 1921 px wide, VP8 and VP8L: refused before Pillow opens them
			lebar = bytearray(webp())
			lebar[26:28] = (1921).to_bytes(2, "little")
			lebar_l = bytearray(webp(lossless=True))
			lebar_l[21:25] = (1920 | 89 << 14).to_bytes(4, "little")
			besar = b"RIFF" + os.urandom(FOTO_MAKS + 1)
			sha = lambda b: hashlib.sha256(bytes(b)).hexdigest()  # noqa: E731
			g = secrets.token_hex(24)

			def kirim(visit, jenis, isi, sha256=None, user=None, bagian="berkas", event=None):
				data = {bagian: (io.BytesIO(bytes(isi)), "f.webp", "image/webp")} if isi is not None else {}
				frappe.local.request = Request(
					EnvironBuilder(
						path="/api/method/bpt.spbe.unggah_foto",
						method="POST",
						headers={"X-BPT-Gerbang-Perangkat": g, "X-BPT-IP": perangkat.IP_UJI},
						data=data,
					).get_environ()
				)
				frappe.set_user(user or email)
				try:
					return unggah_foto(
						visit_id=visit, jenis=jenis, sha256=sha(isi or b"") if sha256 is None else sha256, event_id=event
					)
				finally:
					frappe.set_user("Administrator")
					frappe.clear_messages()

			def kode(j):
				return (j["hasil"], j.get("alasan"))

			def berkas_dari(visit):
				return frappe.get_all(
					"File", filters={"attached_to_doctype": INDUK, "attached_to_name": visit}, pluck="file_url"
				)

			utils.publish_spbe = lambda s, kejadian=False: terbit.append("kejadian" if kejadian else s)
			with (
				konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=g),
				perangkat._gerbang_uji(g),
				perangkat._sidik_uji(sidik),
			):
				j = kirim(va, "masuk", asli)
				assert kode(j) == ("ok", None) and j["versi"] == 1 and len(j["id"]) == 16, j
				urls = berkas_dari(va)
				berkas.extend(urls)
				assert len(urls) == 1 and urls[0].startswith(f"/private/files/gate-masuk-{va}-"), urls
				with open(frappe.get_site_path("private", "files", urls[0].rsplit("/", 1)[-1]), "rb") as f:
					assert f.read() == asli, "the stored photo is not the sent bytes"
				fr = frappe.db.get_value("File", {"file_url": urls[0]}, ["is_private", "attached_to_field"], as_dict=True)
				assert fr.is_private == 1 and fr.attached_to_field == "foto_masuk", fr
				assert frappe.db.get_value(INDUK, va, "foto_masuk") == urls[0]
				assert terbit == ["CEK-FA"], terbit
				# idempotent per (visit, jenis): `sudah`, no second File, also for other bytes
				assert kode(kirim(va, "masuk", asli)) == ("sudah", None)
				assert kode(kirim(va, "masuk", webp())) == ("sudah", None)
				assert berkas_dari(va) == urls, "a resend added a File"
				for apa, args, harap in (
					("a visit not here yet", (str(uuid.uuid4()), "keluar", asli), ("tunda", "visit-tidak-ada")),
					("another SPBE's visit", (vb, "masuk", asli), ("tolak", "spbe-lain")),
					("over 200 KB", (va, "keluar", besar), ("tolak", "foto-besar")),
					("a VP8 header 1921 px wide", (va, "keluar", lebar), ("tolak", "foto-piksel")),
					("a VP8L header 1921 px wide", (va, "keluar", lebar_l), ("tolak", "foto-piksel")),
					("a PNG", (va, "keluar", png()), ("tolak", "foto-format")),
					("a wrong sha256", (va, "keluar", asli, "0" * 64), ("tolak", "foto-sidik")),
					("an upper-case sha256", (va, "keluar", asli, sha(asli).upper()), ("tolak", "parameter")),
					("a bad jenis", (va, "samping", asli), ("tolak", "parameter")),
					("a bad visit id", ("a b", "keluar", asli), ("tolak", "parameter")),
					("no file part", (va, "keluar", None, "0" * 64), ("tolak", "parameter")),
				):
					assert kode(kirim(*args)) == harap, (apa, kirim(*args))
				# a visit the PC deleted is no live data: no photo lands on it (leak hunt 2026-12-21)
				frappe.db.set_value(INDUK, va, "deleted_at", frappe.utils.now_datetime(), update_modified=False)
				assert kode(kirim(va, "keluar", asli)) == ("tunda", "visit-tidak-ada")
				assert not frappe.db.get_value(INDUK, va, "foto_keluar")
				frappe.db.set_value(INDUK, va, "deleted_at", None, update_modified=False)
				assert kode(kirim(va, "keluar", asli, bagian="foto")) == ("tolak", "parameter"), "another part name"
				assert berkas_dari(va) == urls and not berkas_dari(vb), "a refused photo was stored"
				assert not frappe.db.get_value(INDUK, va, "foto_keluar"), "a refused photo set foto_keluar"
				# the daily budget per SPBE: at it, temporary `batas-harian`; malformed, every call refused
				hari_ini = int(frappe.cache.get(_kunci_foto("CEK-FA")) or 0)
				assert hari_ini >= 1, "the stored photo did not count against the SPBE's daily budget"
				with konfig_uji(bpt_spbe_foto_harian=hari_ini):
					assert kode(kirim(va, "keluar", webp())) == ("tunda", "batas-harian")
				with konfig_uji(bpt_spbe_foto_harian="x"):
					e = perangkat._harus(lambda: kirim(va, "keluar", webp()), frappe.PermissionError, "Ditolak.")
					assert perangkat._sebab(e) == "tolak:spbe:foto-harian-config", perangkat._sebab(e)
				# the exit photo of the same visit is its own
				assert kode(kirim(va, "keluar", webp(lossless=True))) == ("ok", None)
				berkas.extend(u for u in berkas_dari(va) if u not in berkas)
				assert frappe.db.get_value(INDUK, va, "foto_keluar").startswith(f"/private/files/gate-keluar-{va}-")
				# the door's own call limit: 429 over it
				with konfig_uji(bpt_spbe_batas_foto=1):
					perangkat._harus(lambda: kirim(va, "keluar", asli), frappe.RateLimitExceededError, "Ditolak.")
				frappe.cache.delete(_kunci_batas(email, "foto"))
				# not a Gate SPBE account: a PC BPT (its own certificate) and Administrator
				replikasi.reset_tolak()
				with perangkat._sidik_uji(sidik_bpt):
					e = perangkat._harus(lambda: kirim(va, "keluar", asli, user=pc_bpt), frappe.PermissionError, "Ditolak.")
				assert perangkat._sebab(e) == "tolak:spbe:bukan-spbe", perangkat._sebab(e)
				replikasi.reset_tolak()
				e = perangkat._harus(
					lambda: kirim(va, "keluar", asli, user="Administrator"), frappe.PermissionError, "Ditolak."
				)
				assert perangkat._sebab(e) == "tolak:spbe:bukan-spbe", perangkat._sebab(e)
				# no tunggal path
				with konfig_uji(bpt_mode="tunggal"):
					e = perangkat._harus(lambda: kirim(va, "keluar", asli), frappe.PermissionError, "Ditolak.")
				assert perangkat._sebab(e) == "tolak:spbe:mode", perangkat._sebab(e)
			assert terbit == ["CEK-FA", "CEK-FA"], terbit

			# ---- photos of gate events (`event_id`), their own daily budget ----
			def peristiwa(spbe):
				d = frappe.new_doc(kejadian.DT)
				d.update({"spbe": spbe, "code": "PASSAGE", "at": frappe.utils.now_datetime(), "revision": 1})
				d.flags.bpt_kejadian = True
				d.insert(ignore_permissions=True, set_name=str(uuid.uuid4()))
				return d.name

			ea, eb, vc = peristiwa("CEK-FA"), peristiwa("CEK-FB"), kunjungan("CEK-FA")

			def berkas_kejadian():
				return frappe.get_all(
					"File", filters={"attached_to_doctype": kejadian.DT, "attached_to_name": ("in", [ea, eb])},
					fields=["file_url", "attached_to_field", "is_private"], order_by="attached_to_field",
				)

			with (
				konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=g),
				perangkat._gerbang_uji(g),
				perangkat._sidik_uji(sidik),
			):
				frappe.cache.delete(_kunci_batas(email, "foto"))
				cctv_isi, plat_isi = webp(), webp()
				assert kode(kirim(None, "cctv", cctv_isi, event=ea)) == ("ok", None)
				assert terbit.pop() == "kejadian", terbit
				# each kind has its own call limit
				with konfig_uji(bpt_spbe_batas_foto=1, bpt_spbe_batas_foto_kejadian=1):
					perangkat._harus(lambda: kirim(None, "cctv", asli, event=ea), frappe.RateLimitExceededError, "Ditolak.")
					assert kode(kirim(va, "masuk", asli)) == ("sudah", None), "event photos ate the visits' calls"
				assert kode(kirim(None, "cctv", webp(), event=ea)) == ("sudah", None)
				assert kode(kirim(None, "plat", plat_isi, event=ea)) == ("ok", None)
				ada = berkas_kejadian()
				berkas.extend(x.file_url for x in ada)
				assert [(x.attached_to_field, x.is_private) for x in ada] == [("foto_cctv", 1), ("foto_plat", 1)], ada
				assert frappe.db.get_value(kejadian.DT, ea, ["foto_cctv", "foto_plat"]) == (ada[0].file_url, ada[1].file_url)
				with open(frappe.get_site_path("private", "files", ada[0].file_url.rsplit("/", 1)[-1]), "rb") as fh:
					assert fh.read() == cctv_isi, "the stored photo is not the sent bytes"
				# a newer revision of the event keeps its photos
				frappe.set_user("Administrator")
				d = {
					"id": ea, "revision": 2, "code": "SYSTEM", "at": frappe.utils.now_datetime(), "plate": None,
					**dict.fromkeys(kejadian.DARI_DATA), "data": "{}",
				}
				pc = frappe._dict(spbe="CEK-FA")
				assert kejadian._simpan(pc, d, "MOR 3", False) == ("diperbarui", None)
				assert frappe.db.get_value(kejadian.DT, ea, ["foto_cctv", "foto_plat"]) == (ada[0].file_url, ada[1].file_url)
				for apa, args, kw, harap in (
					("both ids", (va, "cctv", asli), {"event": ea}, ("tolak", "parameter")),
					("no id", (None, "cctv", asli), {}, ("tolak", "parameter")),
					("a visit's jenis on an event", (None, "masuk", asli), {"event": ea}, ("tolak", "parameter")),
					("an event's jenis on a visit", (vc, "cctv", asli), {}, ("tolak", "parameter")),
					("a bad event id", (None, "cctv", asli), {"event": "a b"}, ("tolak", "parameter")),
					("an event not here yet", (None, "cctv", asli), {"event": str(uuid.uuid4())}, ("tunda", "kejadian-tidak-ada")),
					("a visit's id as an event", (None, "cctv", asli), {"event": va}, ("tunda", "kejadian-tidak-ada")),
					("another SPBE's event", (None, "cctv", asli), {"event": eb}, ("tolak", "spbe-lain")),
					("a wrong sha256", (None, "cctv", asli, "0" * 64), {"event": ea}, ("tolak", "foto-sidik")),
					("a PNG", (None, "cctv", png()), {"event": ea}, ("tolak", "foto-format")),
				):
					j = kirim(*args, **kw)
					assert kode(j) == harap, (apa, j)
				assert len(berkas_kejadian()) == 2 and not frappe.db.get_value(kejadian.DT, eb, "foto_cctv")
				# 500 event photos a day, counted apart: visit photos go on
				dipakai = int(frappe.cache.get(_kunci_foto_kejadian("CEK-FA")) or 0)
				assert dipakai == 2, dipakai
				frappe.cache.incrby(_kunci_foto_kejadian("CEK-FA"), 500 - dipakai)
				e2 = peristiwa("CEK-FA")
				assert kode(kirim(None, "cctv", webp(), event=e2)) == ("tunda", "batas-harian")
				assert kode(kirim(vc, "masuk", webp())) == ("ok", None)
				berkas.extend(u for u in berkas_dari(vc))
				frappe.cache.delete(_kunci_foto_kejadian("CEK-FA"))
				# a broken event budget refuses event photos only
				with konfig_uji(bpt_spbe_foto_kejadian_harian="x"):
					e = perangkat._harus(
						lambda: kirim(None, "cctv", webp(), event=e2), frappe.PermissionError, "Ditolak."
					)
					assert perangkat._sebab(e) == "tolak:spbe:foto-harian-config", perangkat._sebab(e)
					assert kode(kirim(vc, "keluar", webp())) == ("ok", None)
					berkas.extend(u for u in berkas_dari(vc) if u not in berkas)
	finally:
		utils.publish_spbe = publish_asli
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		frappe.local.form_dict = frappe._dict()
		frappe.local.response.pop("http_status_code", None)
		for s in ("CEK-FA", "CEK-FB"):
			frappe.cache.delete(_kunci_foto(s))
			frappe.cache.delete(_kunci_foto_kejadian(s))
		for u in akun:
			for pintu in BATAS_PINTU:
				frappe.cache.delete(_kunci_batas(u, pintu))
			frappe.clear_cache(user=u)
		replikasi.reset_tolak()
		for u in berkas:
			jalur = frappe.get_site_path("private", "files", u.rsplit("/", 1)[-1])
			if os.path.exists(jalur):
				os.remove(jalur)
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return "ok"


def akun_peran(user: str) -> set:
	from bpt.replikasi import akun

	return akun.peran_user(user)
