"""The retest core: check one retest by type and range (`periksa_retest`) and store it through the Retest Tabung
controller (`_simpan`), with its idempotency key, the daily cap per BPT and the BPT's station layout.

Used by the Retest Demo switch (`bpt/retest_demo.py`), the station 12 camera demo (`bpt/kamera.py`) and, since the
jalur retest (Abel 2026-12-01, spec `docs/superpowers/specs/2026-11-28-jalur-retest.md`), the device door `kirim`: a
PC BPT assembles one retest per cylinder from its cameras, scale, machines and the operators' tablet and posts the
finished retests here (contract `docs/superpowers/specs/2026-12-02-kontrak-retest-v1.md`, `spbe.kirim`'s envelope).
The field names `Retest Tabung.id_mesin` (the idempotency key `<sender>:<id>`), `source` "Mesin" and
`flags.bpt_mesin` are stored names and stay. `spbe.py` shares the named lock and the retry helpers (`nama_kunci`,
`_ambil_kunci`, `TRIES`, ...).
"""

import hashlib
import json
import logging
import math
import re
import secrets
import time
from datetime import datetime, timedelta

import frappe

from bpt import replikasi, utils

BATAS_HARIAN = 4000  # retests stored per BPT and day (`bpt_retest_batas_harian`); under cocok.DAFTAR_MAKS


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: the daily caps count a BPT's retests by insertion day and by claimed day;
	composite indexes keep both counts to that BPT's rows (without them one scans a day's rows or the whole table's
	tail). Also the lists' indexes, INDEKS_DAFTAR. Idempotent."""
	for kolom, nama in INDEKS.items():
		frappe.db.add_index("Retest Tabung", ["plant_floor", kolom], nama)
	for nama, (dt, kolom) in INDEKS_DAFTAR.items():
		frappe.db.add_index(dt, kolom, nama)


# column -> index on (plant_floor, column). Stored index names, kept from the machine path (renaming would leave
# the old ones behind on every site)
INDEKS = {
	"creation": "bpt_mesin_pf_creation",
	"tanggal": "bpt_mesin_pf_tanggal",
}

# The Retest Tabung and Tabung LPG lists' default order (each DocType's sort_field): for Pertamina over the whole table,
# for a scoped user per BPT behind peran.kondisi_situs (load test 2026-11-19: an owner's Retest Tabung list 0.96 s,
# its count 0.49 s, Tabung LPG 0.59 s; with these and kondisi_situs 5-8 ms). Index name -> (DocType, columns).
INDEKS_DAFTAR = {
	"bpt_waktu_baca": ("Retest Tabung", ["waktu_baca"]),
	"bpt_pf_waktu_baca": ("Retest Tabung", ["plant_floor", "waktu_baca"]),
	"bpt_retest_terakhir": ("Tabung LPG", ["retest_terakhir"]),
	"bpt_pf_retest_terakhir": ("Tabung LPG", ["bpt_terakhir", "retest_terakhir"]),
}


def batas_harian() -> int | None:
	"""The daily cap per BPT (site config `bpt_retest_batas_harian`, default BATAS_HARIAN): a positive int or its
	digits as a string, at most DAFTAR_MAKS minus 1000 of headroom (the copy's reconciliation refuses a BPT-day over
	DAFTAR_MAKS rows). None for anything else, which the callers refuse (fail closed). Shared by retest_demo and kamera."""
	from bpt.replikasi import cocok

	harian = replikasi.konfig("bpt_retest_batas_harian", BATAS_HARIAN)
	if type(harian) is str and harian.isascii() and harian.isdigit():
		harian = int(harian)
	if type(harian) is not int or not 1 <= harian <= cocok.DAFTAR_MAKS - 1000:
		return None
	return harian


# One retest (spec §6.7's shape). Every value is checked by type and range before anything is written; a retest
# that fails is answered `tolak` with a short code, never the value or an exception's text.
BODY_MAKS = 1_000_000  # bytes of one device request (spbe.kirim; nginx's device block caps it too)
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
# the device door's id_mesin: a lowercase UUIDv7 the PC makes when it opens the cylinder's session (spec 8)
POLA_UUID7 = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", re.ASCII)
POLA_KODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)  # a cylinder's code is its record name
POLA_JAM = re.compile(r"([01]\d|2[0-3]):[0-5]\d:[0-5]\d", re.ASCII)
_KONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
DIABAIKAN = ("plant_floor", "bpt")  # the BPT is the account's, never the batch's (Global Constraints)
# derived by RetestTabung.validate (rbs.py) or by `_tulis` itself: a sender sending one is told so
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
TABUNG = {  # the cylinder's identity: used only when `_tulis` creates it, never written over an existing one
	"kode": ("kode",),
	"kode_pabrikan": ("teks",),
	"no_seri": ("teks",),
	"tahun_pembuatan": ("int", 1970, None),  # None: this year
	"berat_tertulis": ("float", 4, 6),
}
TABUNG_WAJIB = ("kode", "kode_pabrikan", "no_seri")  # Tabung LPG's mandatory fields
# the camera's read (jalur retest spec 4.4): the first station's camera reads, the last one's match fills kamera_cocok
KAMERA = {
	"kamera_status": ("pilih", ("OK", "NG")),
	"kamera_no_seri": ("teks",),
	"kamera_produksi": ("teks",),
	"kamera_yakin": ("float", 0, 100),
	"kamera_cocok": ("cek",),
}
# flat, spec §6.7; `foto` and KAMERA added by the device door's contract (kontrak-retest-v1)
KUNCI_RETEST = frozenset(("id_mesin", "waktu_baca", "kelas", "jejak", "foto", *TABUNG, *UKUR, *KAMERA))
KUNCI_JEJAK = frozenset(("langkah", "waktu", "hasil", "status", "bukti", "asal", "alasan_manual"))
# who gave a trail row's values (jalur retest spec 6): required on the device door, optional for Retest Demo
ASAL = ("mesin", "kamera", "operator")
# why an operator typed a value at an Otomatis station (spec 6 layer 3); a fixed list, never free text
ALASAN_MANUAL = ("mesin-rusak", "tanpa-keluaran", "perawatan")
OTOMATIS = "Otomatis"  # the Workstation Type of a station a machine or camera reads (setup.STATIONS*)
FOTO_PER_RETEST = 4  # photos one retest may announce (two cameras today, spec 4.4)
POLA_SHA256 = re.compile(r"[0-9a-f]{64}", re.ASCII)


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
	if jenis == "pilih":
		if x not in spek[1]:
			raise _Tolak(f"{nama}-rentang")
		return x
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
		asal = _nilai("asal", j.get("asal"), ("pilih", ASAL))
		alasan = _nilai("alasan_manual", j.get("alasan_manual"), ("pilih", ALASAN_MANUAL))
		if alasan and asal != "operator":
			raise _Tolak("alasan_manual-rentang")  # a reason explains a typed value only
		baris.append(
			{
				"langkah": k,
				"waktu": waktu,
				"hasil": _nilai("hasil", j.get("hasil"), ("teks",)),
				"status": status or "",
				"bukti": bukti or "",
				"asal": asal or "",
				"alasan_manual": alasan or "",
			}
		)
	return sorted(baris, key=lambda b: b["langkah"])


def _annealing(plant_floor: str) -> bool:
	return bool(frappe.db.get_value("Alokasi Tabung", {"plant_floor": plant_floor}, "annealing"))


def tata_pc(plant_floor: str) -> list[dict]:
	"""The BPT's stations as its Workstations say (number, name, role key, Workstation Type), once per request: what
	`perangkat.lapor` sends a PC BPT (plan A5) and what the door's `alasan_manual` rule reads. The first Workstation by
	name when two share a number, as `_stasiun`."""
	simpan = frappe.local.cache.setdefault("bpt_tata_pc", {})
	if plant_floor not in simpan:
		baris = {}
		for no, nama, kunci, jenis in frappe.get_all(
			"Workstation",
			filters={"plant_floor": plant_floor, "bpt_stasiun": ("between", [1, JEJAK_MAKS])},
			fields=["bpt_stasiun", "name", "bpt_kunci", "workstation_type"],
			order_by="name asc",
			as_list=True,
		):
			baris.setdefault(no, {"stasiun": no, "nama": nama, "kunci": kunci or None, "jenis": jenis or None})
		simpan[plant_floor] = [baris[no] for no in sorted(baris)]
	return simpan[plant_floor]


def _otomatis(plant_floor: str) -> set[int]:
	"""Station numbers of the BPT that are Otomatis: its Workstation's type, else its layout's (setup.STATIONS*)."""
	jenis = {s[0]: s[2] for s in _tata(plant_floor)["stasiun"]}
	jenis.update({s["stasiun"]: s["jenis"] for s in tata_pc(plant_floor) if s["jenis"]})
	return {no for no, j in jenis.items() if j == OTOMATIS}


def _foto(x, maks: int) -> list[dict]:
	"""The retest's announced photos `[{stasiun, sha256}]`: each station of the layout at most once (the photo door
	`kamera.unggah` checks a file's SHA-256 against its entry)."""
	if x is None:
		return []
	if type(x) is not list:
		raise _Tolak("foto-tipe")
	if len(x) > FOTO_PER_RETEST:
		raise _Tolak("foto-rentang")
	hasil, stasiun = [], set()
	for f in x:
		if type(f) is not dict:
			raise _Tolak("foto-tipe")
		if set(f) != {"stasiun", "sha256"}:
			raise _Tolak("foto-rentang")
		no, sidik = f["stasiun"], f["sha256"]
		if type(no) is not int or not 1 <= no <= maks or no in stasiun:
			raise _Tolak("foto-rentang")
		# one photo's bytes twice in one retest: Frappe refuses a second File of the same content on one document
		if type(sidik) is not str or not POLA_SHA256.fullmatch(sidik) or sidik in (h["sha256"] for h in hasil):
			raise _Tolak("foto-rentang")
		stasiun.add(no)
		hasil.append({"stasiun": no, "sha256": sidik})
	return sorted(hasil, key=lambda f: f["stasiun"])


def periksa_retest(r: dict, plant_floor: str, pintu: bool = False) -> tuple[dict | None, str | None]:
	"""One retest of a batch: (data ready for `_tulis`, None) or (None, the refusal's code). Writes nothing.
	`pintu`: the device door's own rules (kontrak-retest-v1): `id_mesin` a lowercase UUIDv7, every trail row's `asal`,
	an `alasan_manual` for a typed value at an Otomatis station."""
	try:
		return _periksa(r, plant_floor, pintu), None
	except _Tolak as e:
		return None, e.kode


def _periksa(r: dict, plant_floor: str, pintu: bool = False) -> dict:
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
	if not (POLA_UUID7 if pintu else POLA_ID).fullmatch(id_mesin):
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
	for k, spek in KAMERA.items():
		data[k] = _nilai(k, r.get(k), spek)
	maks = len(_tata(plant_floor)["stasiun"])
	data["jejak"] = _jejak(r.get("jejak"), maks)
	data["foto"] = _foto(r.get("foto"), maks)
	if pintu:
		otomatis = None
		for j in data["jejak"]:
			if not j["asal"]:
				raise _Tolak("asal-wajib")
			if j["asal"] == "operator" and not j["alasan_manual"]:
				otomatis = _otomatis(plant_floor) if otomatis is None else otomatis
				if j["langkah"] in otomatis:
					raise _Tolak("alasan_manual-wajib")  # spec 6 layer 3: a typed machine value is never silent
	if kelas == "R4" and not _annealing(plant_floor):  # R4 needs an annealing zone (rbs.TANPA)
		raise _Tolak("kelas-annealing")
	return data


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
		# fail closed: an existing cylinder is this sender's only when its last BPT is this one, or when it was
		# shipped back into circulation (Beredar: it may come to any BPT). Anything else, an empty bpt_terakhir
		# included, would let a sender take a cylinder out of another BPT's stock and DOs (pengiriman.isi)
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
			**{k: data.get(k) for k in KAMERA if data.get(k) is not None},
			"foto_sidik": json.dumps(data["foto"], separators=(",", ":")) if data.get("foto") else None,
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
	# the PC's last camera matched the session (spec 5): kept as sent, not derived from the registered serial
	doc.flags.bpt_kamera_cocok = data.get("kamera_cocok") is not None
	doc.insert(ignore_permissions=True)
	return doc.name, baru


TRIES = 4  # attempts per retest after a unique clash or a deadlock
KUNCI_TUNGGU = 5  # seconds a batch waits for its BPT's lock before it answers `sibuk`


def nama_kunci(plant_floor: str, db_name: str | None = None) -> str:
	"""The BPT's GET_LOCK name. Lock names are server-wide: the database's name keeps two sites on one MariaDB (the
	dev bench's bpt.localhost and cloud.localhost seed the same Plant Floors) from blocking each other's batches, and a
	hash keeps two long Plant Floor names from merging under MariaDB's 64-character cap (like log._kunci())."""
	db = frappe.conf.db_name if db_name is None else db_name
	return "bpt_kunci:" + hashlib.sha1(f"{db}:{plant_floor}".encode()).hexdigest()[:40]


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
	"""The cap's count, one statement for `_hitung` and for the EXPLAIN in `_check` (it must use `INDEKS`)."""
	kolom = "tanggal = %s" if per_tanggal else "creation >= %s"
	return (
		"select count(*) from `tabRetest Tabung` force index ("
		+ INDEKS["tanggal" if per_tanggal else "creation"]
		+ ") where plant_floor = %s and "
		+ kolom
		+ " and ifnull(id_mesin, '') != ''"
	)


def _hitung(jaga: frappe._dict, hari: dict, kunci, tanggal=None) -> int:
	"""Retests with an idempotency key already stored for this BPT: inserted today (`tanggal` None: a sender cannot
	multiply the cap by back-dating, `waktu_baca` may be 30 days old) or, for a day it claims, with that `tanggal` (the
	copy's reconciliation partition). Every sender of the BPT counts. Read once per key per run and kept up to date
	by `_simpan`."""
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
	if len(kunci) > 140:  # Retest Tabung.id_mesin is Data 140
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
			sp = f"bpt_retest_{secrets.token_hex(6)}"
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
	"""One JSON line per run in sites/<site>/logs/bpt.retest.log: counts, sender, BPT; never a retest's content."""
	log = frappe.logger("bpt.retest", max_size=10_000_000, file_count=10)
	log.setLevel(logging.INFO)
	log.info(json.dumps(isi, separators=(",", ":"), default=str))


# ---------- the device door `bpt.retest.kirim` (jalur retest, kontrak-retest-v1) ----------

VERSI = 1
BATAS_RETEST = 200  # retests per batch
BATAS_PANGGIL = 60  # calls per JENDELA s per account (site config `bpt_retest_batas_panggil`)
JENDELA = 60
# the door's temporary codes: the core's, plus `tunda` (an earlier item of the batch got a temporary code)
SEMENTARA_PINTU = (*SEMENTARA, "tunda")


def _kunci_batas(user: str) -> str:
	return frappe.cache.make_key(f"bpt_retest_batas:{user}")


def _angka_config(kunci: str, bawaan: int) -> int | None:
	"""A positive int or its digits as a string (`bench set-config` without --parse); None for anything else."""
	n = replikasi.konfig(kunci, bawaan)
	if type(n) is str and n.isascii() and n.isdigit():
		n = int(n)
	return n if type(n) is int and n >= 1 else None


def _jaga() -> frappe._dict:
	"""First in `kirim`, `spbe._jaga`'s order: a PC BPT account (its own Has Role rows exactly that role), under its
	call limit, mode sumber, the device check (`perangkat.jaga("BPT")`, which gives the BPT: never the payload's), a
	BPT Plant Floor on its row, a sane daily cap. Every refusal is "Ditolak. ID <id>", the reason in
	bpt.replikasi.log only."""
	from bpt import akun_pc, perangkat
	from bpt.replikasi import akun

	user = frappe.session.user
	info = {"user": user, "path": replikasi.jalur()}
	if akun.peran_user(user) != {akun_pc.PERAN}:
		# any signed-in user can loop this: one audit line per user per minute
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("retest-bukan-pc", user, hasil="tolak:retest:bukan-pc", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)
	batas = _angka_config("bpt_retest_batas_panggil", BATAS_PANGGIL)
	if batas is None:
		replikasi.tolak_terbatas("retest:batas-config", **info)
	kunci = _kunci_batas(user)
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA)
	if n > batas:
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("retest-batas", user, hasil="tolak:retest:batas", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)
	if replikasi.mode() != "sumber":  # the device check has no tunggal path (device contract 1.4)
		replikasi.tolak_terbatas("retest:mode", **info)
	row = perangkat.jaga("BPT")
	if not row.plant_floor or not frappe.db.exists("Plant Floor", {"name": row.plant_floor, "bpt_jenis": "BPT"}):
		replikasi.tolak_terbatas("retest:bpt", **info)
	harian = batas_harian()
	if harian is None:
		replikasi.tolak_terbatas("retest:harian-config", **info)
	return frappe._dict(
		user=user, plant_floor=row.plant_floor, perangkat=row.nama, id=secrets.token_hex(8), harian=harian, tabung_baru=0
	)


def proses(jaga: frappe._dict, daftar: list) -> list[dict]:
	"""The batch after the envelope, under the BPT's lock: each retest in order through `periksa_retest` (the door's
	rules) then `_simpan` (committed per retest). After the first temporary code every later item is `tunda`, not
	looked at. One `{id_mesin, hasil, nama?, alasan?}` per item in the request's order (`id_mesin` only when
	well-shaped). One audit line."""
	mulai = time.monotonic()
	hasil, dilihat, hari = [], set(), {}
	stasiun = _stasiun(jaga.plant_floor)
	sementara = False
	for r in daftar:
		gema = r.get("id_mesin") if type(r) is dict else None
		gema = gema if type(gema) is str and POLA_UUID7.fullmatch(gema) else None
		if sementara:
			h = {"hasil": "tolak", "alasan": "tunda"}
		else:
			data, kode = periksa_retest(r, jaga.plant_floor, pintu=True)
			if kode:
				h = {"hasil": "tolak", "alasan": kode}
			elif data["id_mesin"] in dilihat:
				h = {"hasil": "tolak", "alasan": "id_mesin-ganda"}
			else:
				dilihat.add(data["id_mesin"])
				h = _simpan(jaga, data, stasiun, hari)
			sementara = h.get("alasan") in SEMENTARA_PINTU
		hasil.append({**h, "id_mesin": gema})
	frappe.clear_messages()
	jumlah = {x: sum(h["hasil"] == x for h in hasil) for x in ("baru", "sudah", "tolak")}
	audit(
		hasil="ok", id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor, **jumlah,
		tabung_baru=jaga.tabung_baru, ms=round((time.monotonic() - mulai) * 1000),
	)
	return hasil


def _kiriman_sah(versi, daftar) -> bool:
	if not ((type(versi) is int and versi == VERSI) or versi == str(VERSI)):
		return False
	if type(daftar) is not list or not 1 <= len(daftar) <= BATAS_RETEST:
		return False
	req = getattr(frappe.local, "request", None)
	if req is not None and (
		(req.content_length or 0) > BODY_MAKS or len(req.get_data(cache=True) or b"") > BODY_MAKS
	):
		return False
	return True


# untyped parameters, as perangkat.aktivasi: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def kirim(versi=None, retest=None, **kwargs):
	"""A PC BPT's finished retests (kontrak-retest-v1): `{"versi": 1, "retest": [1..200 flat retests]}`."""
	from bpt import perangkat

	# the batch lives on in the bound arguments only, and a stray error is a 417, never a 5xx with them in its frames
	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, _kirim, versi, retest)


def _kirim(versi, daftar):
	"""Inside `perangkat._tanpa_galat`: our refusals pass, anything else escaping here is cut to a 417."""
	jaga = _jaga()
	if not _kiriman_sah(versi, daftar):
		audit(hasil="tolak:parameter", id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor)
		frappe.throw(f"Parameter tidak valid. ID {jaga.id}", frappe.ValidationError)
	kunci, dipegang = nama_kunci(jaga.plant_floor), False
	try:
		# nothing written yet: committed first, so the lock's holder sees what the last batch of this BPT committed
		frappe.db.commit()
		if not _ambil_kunci(kunci):
			replikasi.audit_terbatas(
				"retest-sibuk", jaga.user, hasil="sibuk", id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor
			)
			frappe.local.response.http_status_code = 503
			return {"versi": VERSI, "id": jaga.id, "kode": "sibuk", "hasil": []}
		dipegang = True
		hasil = proses(jaga, daftar)
		frappe.db.commit()
	except Exception as e:
		# never Frappe's 500 (its error log keeps the frames' locals); every earlier `baru` was committed and stays
		frappe.db.rollback()
		frappe.clear_messages()
		audit(hasil="galat", id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor, galat=_kode_galat(e))
		frappe.throw(f"Gagal memproses. ID {jaga.id}", frappe.ValidationError)
	finally:
		if dipegang:
			_lepas_kunci(kunci)  # the named lock never outlives the batch
	return {"versi": VERSI, "id": jaga.id, "hasil": hasil}


def _retest_uji(pf: str, id_mesin: str, kode: str, waktu_baca: str, /, **ubah) -> dict:
	"""For checks: a valid R3 retest at `pf` that passes, its trail on the BPT's own layout; `ubah` replaces keys."""
	from bpt import rbs

	tata = _tata(pf)
	r = {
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
			for k in range(1, len(tata["stasiun"]) + 1)
			if tata["kunci"][k] not in rbs.TANPA["R3"]
		],
	}
	r.update(ubah)
	return r


def _check():
	"""`bench --site <site> execute bpt.retest._check`: the core called directly (periksa_retest, _simpan, the daily
	cap, the EXPLAIN of the cap's counts). Rolled back: `frappe.db.commit` is a no-op inside and the row counts must
	match afterwards. Needs seed_demo (SMD)."""
	from datetime import UTC
	from datetime import timezone as tz

	from bpt.replikasi import cocok, konfig_uji

	tabel = ("Retest Tabung", "Jejak Proses Tabung", "Tabung LPG")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "name")
	assert pf, "no Plant Floor SMD: run bpt.setup.seed_demo"
	tata = _tata(pf)
	acak = frappe.generate_hash(length=6).upper()
	n = iter(range(10_000))
	sekarang = datetime.now(UTC)

	def iso(menit_lalu=60):
		return (sekarang - timedelta(minutes=menit_lalu)).astimezone(tz(timedelta(hours=7))).isoformat()

	def contoh(**ubah):
		return _retest_uji(pf, f"cek-{acak}-{next(n)}", f"CEK{acak}-{next(n):04d}", iso(), **ubah)

	def jaga(harian=BATAS_HARIAN):
		return frappe._dict(user="cek-retest", plant_floor=pf, harian=harian, tabung_baru=0)

	def simpan(r, j=None):
		data, kode = periksa_retest(r, pf)
		assert not kode, kode
		return _simpan(j or jaga(), data, _stasiun(pf), {})

	commit_asli = frappe.db.commit
	frappe.db.commit = lambda *a, **k: None  # _simpan commits each retest; keep this check rolled back
	try:
		# periksa_retest: exact types and ranges, derived and unknown keys, the trail against the BPT's layout
		for ubah, kode in (
			({"p1": "x"}, "p1-tipe"),
			({"p1": True}, "p1-tipe"),
			({"p2": 99}, "p2-rentang"),
			({"kelas": "R9"}, "kelas-rentang"),
			({"status": "Lulus"}, "field-turunan"),
			({"segel": "abc"}, "field-asing"),
			({"id_mesin": "a b"}, "id_mesin-rentang"),
			({"waktu_baca": iso(31 * 24 * 60)}, "waktu_baca-rentang"),
			({"waktu_baca": iso(-10)}, "waktu-depan"),
			({"kode_pabrikan": "<b>"}, "kode_pabrikan-rentang"),
			({"jejak": "x"}, "jejak-tipe"),
			({"jejak": [{"langkah": len(tata["stasiun"]) + 1}]}, "langkah-rentang"),
		):
			assert periksa_retest(contoh(**ubah), pf) == (None, kode), (ubah, periksa_retest(contoh(**ubah), pf))
		assert periksa_retest(contoh(plant_floor="lain"), pf)[1] is None, "plant_floor must be ignored"
		assert SEMENTARA == ("batas-harian", "bentrok", "waktu-depan")

		# _simpan: baru through the controller (derived fields, the cylinder), then sudah for the same key
		r = contoh()
		h = simpan(r)
		assert h["hasil"] == "baru", h
		d = frappe.db.get_value("Retest Tabung", h["nama"], "*", as_dict=True)
		assert (d.plant_floor, d.source, d.status, d.retest_ke, d.id_mesin) == (
			pf, "Mesin", "Lulus", 1, f"cek-retest:{r['id_mesin']}"
		), d
		assert frappe.db.get_value("Tabung LPG", r["kode"], "status") == "Siap Kirim"
		assert simpan(r) == {"id_mesin": r["id_mesin"], "hasil": "sudah", "nama": h["nama"]}

		# the daily cap per BPT: refused before any write (no cylinder left), a resend never counts
		sudah_ada = frappe.db.sql(_sql_hitung(False), (pf, frappe.utils.today()))[0][0]
		j, hari, stasiun = jaga(sudah_ada + 1), {}, _stasiun(pf)
		a, b = contoh(), contoh()
		assert _simpan(j, periksa_retest(a, pf)[0], stasiun, hari)["hasil"] == "baru"
		assert _simpan(j, periksa_retest(b, pf)[0], stasiun, hari).get("alasan") == "batas-harian"
		assert not frappe.db.exists("Tabung LPG", b["kode"]), "a retest over the cap left a cylinder"
		assert _simpan(j, periksa_retest(a, pf)[0], stasiun, hari)["hasil"] == "sudah"
		for rusak in (0, -5, True, 1.5, "x", "", [4000], cocok.DAFTAR_MAKS - 999):
			with konfig_uji(bpt_retest_batas_harian=rusak):
				assert batas_harian() is None, f"bpt_retest_batas_harian {rusak!r} did not fail closed"
		with konfig_uji(bpt_retest_batas_harian=str(cocok.DAFTAR_MAKS - 1000)):
			assert batas_harian() == cocok.DAFTAR_MAKS - 1000

		# the cap's two counts read the composite indexes of INDEKS (never a scan of a day's rows or the table's tail)
		for per_tanggal, kolom in ((False, "creation"), (True, "tanggal")):
			baris = frappe.db.sql("explain " + _sql_hitung(per_tanggal), (pf, frappe.utils.today()), as_dict=True)
			assert baris and all(x["type"] != "ALL" and x["key"] == INDEKS[kolom] for x in baris), (
				f"the cap's count by {kolom} does not use {INDEKS[kolom]}: {baris}"
			)
		assert nama_kunci(pf) != nama_kunci(pf, "db_lain") and len(nama_kunci("x" * 200)) <= 64
	finally:
		frappe.db.commit = commit_asli
		frappe.db.rollback()
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return "ok"


TABEL_KIRIM = ("Retest Tabung", "Jejak Proses Tabung", "Tabung LPG", "File", "User", "Perangkat Lokasi")


def _pc_uji(pf: str, nama: str) -> tuple[str, str, str]:
	"""For checks: a PC BPT account at `pf` and its Aktif Perangkat Lokasi row with a random sidik, made inside the
	caller's rollback (the flag set as `perangkat` does). Returns (email, row name, sidik)."""
	from bpt import akun_pc, perangkat

	email = akun_pc.siapkan_pc_bpt(pf, nama, rotasi=False)[0]
	sidik = secrets.token_hex(32)
	asal = frappe.flags.bpt_perangkat
	frappe.flags.bpt_perangkat = True
	try:
		row = frappe.get_doc(
			{"doctype": perangkat.DOCTYPE, "jenis": "BPT", "plant_floor": pf, "status": "Aktif", "user": email, "sidik": sidik}
		).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_perangkat = asal
	return email, row.name, sidik


def _check_kirim():
	"""`bench --site bpt.localhost execute bpt.retest._check_kirim`: the device door (kontrak-retest-v1). `proses` with
	a hand-made `jaga` (a throwaway PC BPT at SMD), then `kirim` in tunggal (refused) and on a faked sumber (gate header
	and sidik faked). Rolled back: `frappe.db.commit` a no-op inside, the touched tables' row counts compared, the
	Redis keys it made deleted. Needs seed_demo (SMD)."""
	from bpt import perangkat
	from bpt.replikasi import log

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "name")
	assert pf, "no Plant Floor SMD: run bpt.setup.seed_demo"
	sebelum = {t: frappe.db.count(t) for t in TABEL_KIRIM}
	req_asli = getattr(frappe.local, "request", None)
	akun = []
	replikasi.reset_tolak()
	try:
		with perangkat._tanpa_commit():
			_uji_kirim(pf, akun)
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		frappe.local.form_dict = frappe._dict()
		frappe.local.response.pop("http_status_code", None)
		for u in akun:
			frappe.cache.delete(_kunci_batas(u))
			frappe.clear_cache(user=u)
		replikasi.reset_tolak()
	sesudah = {t: frappe.db.count(t) for t in TABEL_KIRIM}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	assert not log.tulis_tak_tercatat(), log.tulis_tak_tercatat()
	return "ok"


def _uji_kirim(pf: str, akun: list):
	import uuid
	from datetime import UTC
	from itertools import count

	from bpt import perangkat
	from bpt.replikasi import konfig_uji

	email, nama_pc, sidik = _pc_uji(pf, "cek-kirim")
	akun.append(email)
	acak = frappe.generate_hash(length=6).upper()
	nomor = count(1)

	def iso(menit_lalu=60):
		return (datetime.now(UTC) - timedelta(minutes=menit_lalu)).isoformat()

	def contoh(asal="mesin", **ubah):
		"""A valid retest for the door: a UUIDv7 key, every trail row with its `asal`."""
		r = _retest_uji(pf, str(uuid.uuid7()), f"CEKK{acak}-{next(nomor):04d}", iso())
		for j in r["jejak"]:
			j["asal"] = asal
		r.update(ubah)
		return r

	def jaga(harian=BATAS_HARIAN):
		return frappe._dict(
			user=email, plant_floor=pf, perangkat=nama_pc, id=secrets.token_hex(8), harian=harian, tabung_baru=0
		)

	def kode(jawab) -> list:
		return [j.get("alasan") or j["hasil"] for j in jawab]

	def jumlah() -> dict:
		return {t: frappe.db.count(t) for t in TABEL_KIRIM}

	# baru: the trail's asal, the photos announced, the camera's read with the PC's own match kept as sent
	foto = [{"stasiun": 1, "sha256": "a" * 64}, {"stasiun": 2, "sha256": "b" * 64}]
	kamera = {
		"kamera_status": "OK", "kamera_no_seri": "1234567", "kamera_produksi": "PROD 10-2017", "kamera_yakin": 97.5,
		"kamera_cocok": 0,
	}
	r = contoh(foto=foto, plant_floor="lain", **kamera)
	jawab = proses(jaga(), [r])
	assert kode(jawab) == ["baru"] and jawab[0]["id_mesin"] == r["id_mesin"], jawab
	d = frappe.get_doc("Retest Tabung", jawab[0]["nama"])
	assert (d.plant_floor, d.id_mesin) == (pf, f"{email}:{r['id_mesin']}"), (d.plant_floor, d.id_mesin)
	assert {j.asal for j in d.jejak_proses} == {"mesin"}, [j.asal for j in d.jejak_proses]
	assert json.loads(d.foto_sidik) == foto, d.foto_sidik
	assert (d.kamera_status, d.kamera_no_seri, d.kamera_yakin) == ("OK", "1234567", 97.5), d.kamera_status
	# the registered serial equals the read, so a derived match would be 1: the PC's own 0 must stay
	assert d.kamera_cocok == 0, "kamera_cocok was derived over the PC's own match"
	d.save(ignore_permissions=True)  # a later save that leaves the read alone keeps it too
	assert frappe.db.get_value("Retest Tabung", d.name, "kamera_cocok") == 0, "a later save re-derived kamera_cocok"

	# sudah: the same key again, nothing written
	n = jumlah()
	assert proses(jaga(), [r]) == [{"id_mesin": r["id_mesin"], "hasil": "sudah", "nama": d.name}]
	# insert-only (spec 6 layer 5): a resend with other values is `sudah` and changes nothing
	assert kode(proses(jaga(), [{**r, "p1": 40, "kamera_status": "NG"}])) == ["sudah"]
	assert frappe.db.get_value("Retest Tabung", d.name, ["p1", "kamera_status"]) == (35, "OK"), "a resend changed a retest"
	assert jumlah() == n, "a resend wrote rows"
	# another BPT's cylinder that is not back in circulation is never taken (the BPT is the PC's)
	asing = frappe.db.get_value("Tabung LPG", {"bpt_terakhir": ["not in", [pf, ""]], "status": ["!=", "Beredar"]}, "name")
	if asing:
		assert kode(proses(jaga(), [contoh(kode=asing)])) == ["tabung-bpt-lain"]

	# asal and alasan_manual (spec 6): every row's asal; a typed value at an Otomatis station needs a reason
	oto = _otomatis(pf)
	langkah = [j["langkah"] for j in contoh()["jejak"]]
	k_oto = next(k for k in langkah if k in oto)
	k_man = next(k for k in langkah if k not in oto)

	def satu_baris(k, **isi):
		r = contoh()
		for j in r["jejak"]:
			if j["langkah"] == k:
				j.update(isi)
				for x, v in list(j.items()):
					if v is None:
						j.pop(x)
		return r

	for r_uji, harap in (
		(satu_baris(k_man, asal=None), "asal-wajib"),
		(satu_baris(k_oto, asal="operator"), "alasan_manual-wajib"),
		(satu_baris(k_oto, asal="operator", alasan_manual="mesin-rusak"), "baru"),
		(satu_baris(k_man, asal="operator"), "baru"),
		(satu_baris(k_man, asal="mesin", alasan_manual="perawatan"), "alasan_manual-rentang"),
		(satu_baris(k_oto, asal="operator", alasan_manual="malas"), "alasan_manual-rentang"),
		(satu_baris(k_man, asal="robot"), "asal-rentang"),
		(satu_baris(k_man, asal=1), "asal-tipe"),
		(contoh(asal="kamera"), "baru"),
		# the door's key: a lowercase UUIDv7, never the core's free-form id
		(contoh(id_mesin="cek-1"), "id_mesin-rentang"),
		(contoh(id_mesin=str(uuid.uuid4())), "id_mesin-rentang"),
		(contoh(id_mesin=str(uuid.uuid7()).upper()), "id_mesin-rentang"),
		# foto's shape
		(contoh(foto="x"), "foto-tipe"),
		(contoh(foto=["x"]), "foto-tipe"),
		(contoh(foto=[{"stasiun": 1}]), "foto-rentang"),
		(contoh(foto=[{"stasiun": 1, "sha256": "A" * 64}]), "foto-rentang"),
		(contoh(foto=[{"stasiun": 99, "sha256": "a" * 64}]), "foto-rentang"),
		(contoh(foto=[{"stasiun": True, "sha256": "a" * 64}]), "foto-rentang"),
		(contoh(foto=[{"stasiun": 1, "sha256": "a" * 64}] * 2), "foto-rentang"),
		(contoh(foto=[{"stasiun": 1, "sha256": "a" * 64}, {"stasiun": 2, "sha256": "a" * 64}]), "foto-rentang"),
		(contoh(foto=[{"stasiun": k, "sha256": f"{k:064x}"} for k in range(1, FOTO_PER_RETEST + 2)]), "foto-rentang"),
		(contoh(foto=[{"stasiun": 1, "sha256": "a" * 64, "x": 1}]), "foto-rentang"),
		(contoh(foto=[]), "baru"),
		# the camera's read: types and ranges like UKUR
		(contoh(kamera_status="BAGUS"), "kamera_status-rentang"),
		(contoh(kamera_yakin=101), "kamera_yakin-rentang"),
		(contoh(kamera_cocok=2), "kamera_cocok-rentang"),
		(contoh(kamera_no_seri="<b>"), "kamera_no_seri-rentang"),
		(contoh(status="Lulus"), "field-turunan"),
		(contoh(segel=1), "field-asing"),
	):
		assert kode(proses(jaga(), [r_uji])) == [harap], (harap, proses(jaga(), [r_uji]))
	j = satu_baris(k_oto, asal="operator", alasan_manual="tanpa-keluaran")
	nama = proses(jaga(), [j])[0]["nama"]
	baris = frappe.db.get_value("Jejak Proses Tabung", {"parent": nama, "langkah": k_oto}, ["asal", "alasan_manual"])
	assert baris == ("operator", "tanpa-keluaran"), baris

	# ganda and tunda: one key twice; after the first temporary code nothing more is looked at or stored
	g = contoh()
	assert kode(proses(jaga(), [g, dict(g)])) == ["baru", "id_mesin-ganda"]
	n = jumlah()
	depan = contoh(waktu_baca=(datetime.now(UTC) + timedelta(minutes=30)).isoformat())
	lain, rusak = contoh(), contoh(p1="x")
	assert kode(proses(jaga(), [rusak, depan, lain, contoh(p1="x")])) == ["p1-tipe", "waktu-depan", "tunda", "tunda"]
	assert jumlah() == n and not frappe.db.exists("Tabung LPG", lain["kode"]), "a batch after waktu-depan wrote rows"
	# the daily cap: batas-harian, then tunda; nothing stored
	ada = frappe.db.sql(_sql_hitung(False), (pf, frappe.utils.today()))[0][0]
	assert kode(proses(jaga(harian=ada), [contoh(), contoh()])) == ["batas-harian", "tunda"]
	assert jumlah() == n, "a batch over the cap wrote rows"
	assert SEMENTARA_PINTU == ("batas-harian", "bentrok", "waktu-depan", "tunda")

	# kirim in tunggal: the device check has no tunggal path
	frappe.set_user(email)
	with konfig_uji(bpt_mode="tunggal"), perangkat._gerbang_uji(None):
		e = perangkat._harus(lambda: kirim(versi=1, retest=[contoh()]), frappe.PermissionError, "Ditolak. ID")
	assert perangkat._sebab(e) == "tolak:retest:mode", perangkat._sebab(e)
	assert jumlah() == n, "kirim in tunggal wrote rows"

	# on a faked sumber, behind the gate and the device check
	gerbang = secrets.token_hex(24)
	with (
		konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=gerbang),
		perangkat._gerbang_uji(gerbang),
		perangkat._sidik_uji(sidik),
	):
		frappe.local.form_dict = frappe._dict(cmd="bpt.retest.kirim", retest="[...]", versi=1)
		baik = kirim(versi=1, retest=[contoh()])
		assert set(frappe.local.form_dict) == {"cmd"}, frappe.local.form_dict
		assert baik["versi"] == 1 and len(baik["id"]) == 16 and kode(baik["hasil"]) == ["baru"], baik
		assert kode(kirim(versi="1", retest=[r])["hasil"]) == ["sudah"]
		for versi, isi in ((True, [r]), (2, [r]), (1, []), (1, [r] * (BATAS_RETEST + 1)), (1, r), (1, "[]")):
			perangkat._harus(
				lambda versi=versi, isi=isi: kirim(versi=versi, retest=isi), frappe.ValidationError, "Parameter tidak valid. ID"
			)
		# a held lock: 503 sibuk, nothing written
		from bpt.replikasi import log

		db2 = log._koneksi_kedua()
		try:
			assert db2.sql("select get_lock(%s, 0)", nama_kunci(pf))[0][0] == 1
			n = jumlah()
			h = kirim(versi=1, retest=[contoh()])
			assert h == {"versi": 1, "id": h["id"], "kode": "sibuk", "hasil": []}, h
			assert frappe.local.response.get("http_status_code") == 503
			frappe.local.response.pop("http_status_code", None)
			assert jumlah() == n, "a sibuk batch wrote rows"
		finally:
			db2.sql("select release_all_locks()")
			db2.close()
		# config that does not parse fails closed
		with konfig_uji(bpt_retest_batas_harian=True):
			e = perangkat._harus(lambda: kirim(versi=1, retest=[r]), frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) == "tolak:retest:harian-config", perangkat._sebab(e)
		with konfig_uji(bpt_retest_batas_panggil="x"):
			e = perangkat._harus(lambda: kirim(versi=1, retest=[r]), frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) == "tolak:retest:batas-config", perangkat._sebab(e)
		# the per-account limit: 429 over it
		with konfig_uji(bpt_retest_batas_panggil=1):
			perangkat._harus(lambda: kirim(versi=1, retest=[r]), frappe.RateLimitExceededError, "Ditolak. ID")
		frappe.cache.delete(_kunci_batas(email))
		# the wrong certificate: the device check refuses
		with perangkat._sidik_uji("0" * 64):
			e = perangkat._harus(lambda: kirim(versi=1, retest=[r]), frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) == "tolak:perangkat:sidik", perangkat._sebab(e)
		# a user that is not a PC BPT account
		frappe.set_user("Administrator")
		e = perangkat._harus(lambda: kirim(versi=1, retest=[r]), frappe.PermissionError, "Ditolak. ID")
		assert perangkat._sebab(e) == "tolak:retest:bukan-pc", perangkat._sebab(e)

