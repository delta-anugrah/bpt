"""Validation of a `tarik` page on the on-prem copy, before anything is written (design: docs/superpowers/specs/
2026-10-23-bpt-onprem-cloud-design.md, §6.3). The cloud is not trusted: a compromised or buggy one must not slip bad
data into the copy. Every value is checked against the LOCAL meta (type, length, Select options) and the allowlist
`skema.kolom()`; a field outside it is dropped and counted, anything else wrong rejects the whole page
(`HalamanDitolak`), so a page is applied in full or not at all.

Malformed input of any shape (wrong type, missing key, non-str key) raises `HalamanDitolak`, never KeyError/TypeError.
`HalamanDitolak.alasan` is a short code ("pola-nama:Retest Tabung"); it never holds record content: only field and
DocType names that exist in the local allowlist. No database writes; only meta is read.
"""

import copy
import json
import math
import re
from datetime import datetime

import frappe

from bpt import utils
from bpt.peran import SPBE_DATA
from bpt.replikasi import skema, sumber

_UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"  # SPBE data: the PC's own ids
# autoname RTB-.####### pads to 7 digits and grows past them after RTB-9999999 (Task 13 leak hunt: a 7-digit-only
# pattern would stop the copy for every BPT the day the series reaches RTB-10000000)
POLA_NAMA = {
	"Retest Tabung": r"^RTB-\d{7,12}$",
	"Jejak Proses Tabung": r"^RTB-\d{7,12}-\d{2}$",
	**dict.fromkeys(SPBE_DATA, _UUID),
}
POLA_NAMA_HASH = r"^[a-z0-9]{10}$"  # Frappe's own name for a child row inserted through a controller
POLA_BUKTI = r"^(IMG-[A-Za-z0-9-]{1,80}\.jpg)?$"

ANAK_MAKS = 40  # child rows per parent
NAMA_MAKS = 140
TEKS_MAKS = 10_000  # Small Text / Text
INT_MAKS = 2**31 - 1
LONG_MAKS = 2**63 - 1
KUNCI_WAJIB = ("rekaman", "hapus", "ganti_nama", "urutan_terakhir", "ada_lagi")

_KONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_KONTROL_NILAI = re.compile("[\x00-\x08\x0a-\x1f\x7f-\x9f\u2028\u2029]")  # a tab is fine in a value
_SUDUT = re.compile("[<>]")  # never in any value: simpan writes raw SQL, so Frappe's sanitizing does not run
_HASH = re.compile(POLA_NAMA_HASH, re.ASCII)
_BERBAHAYA = re.compile(r"[<>\"'&]")
_TANGGAL = re.compile(r"\d{4}-\d{2}-\d{2}")
_WAKTU_TGL = re.compile(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})(\.\d{1,6})?")
# a cursor fingerprint (log.tanda): the log row's autoincrement name and its creation to the microsecond
_TANDA = re.compile(r"[1-9]\d{0,19}:\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{6}", re.ASCII)
# Frappe writes a time without a leading zero on the hour ("6:37:33")
_WAKTU = re.compile(r"(\d{1,2}:\d{2}:\d{2})(\.\d{1,6})?")
_POLA = {dt: re.compile(p, re.ASCII) for dt, p in POLA_NAMA.items()}
_BUKTI = re.compile(POLA_BUKTI, re.ASCII)
_TEKS = ("Small Text", "Text", "Long Text", "Text Editor", "Markdown Editor", "HTML Editor", "Code")
_ANGKA = ("Float", "Currency", "Percent")
_INT = ("Int", "Long Int")
_STANDAR_TIPE = {"creation": "Datetime", "modified": "Datetime", "docstatus": "Int", "idx": "Int"}


class HalamanDitolak(frappe.ValidationError):
	"""The page failed validation; `alasan` is a short code without any record content."""

	def __init__(self, alasan: str):
		super().__init__("Halaman dari sumber ditolak.")
		self.alasan = alasan


def _tolak(alasan: str):
	raise HalamanDitolak(alasan)


def _lipat(nama: str) -> str:
	return nama.casefold().rstrip(" ")


def _nama(dt: str, nilai, kode: str) -> str:
	"""A record name: a str that fits the DocType's pattern (or the generic rule)."""
	if not isinstance(nilai, str):
		_tolak(f"{kode}:{dt}")
	pola = _POLA.get(dt)
	if pola:
		if not pola.fullmatch(nilai) and not (dt == "Jejak Proses Tabung" and _HASH.fullmatch(nilai)):
			_tolak(f"{kode}:{dt}")
	elif not (1 <= len(nilai) <= NAMA_MAKS) or _KONTROL.search(nilai) or _BERBAHAYA.search(nilai):
		_tolak(f"{kode}:{dt}")
	if dt in utils.NAMA_FIELD and any(c in nilai for c in utils.NAMA_HTML):
		_tolak(f"{kode}:{dt}")  # BPT Live draws these names as HTML
	return nilai


def _angka(x) -> bool:
	return isinstance(x, (int, float)) and not isinstance(x, bool)


def _nilai(dt: str, fn: str, tipe: str, f, x):
	"""Check one value against the local field; return it. None passes (the writer stores 0 or empty)."""
	kode = f"{dt}.{fn}"
	if x is None:
		return x
	if dt == "Jejak Proses Tabung" and fn == "bukti":
		if not isinstance(x, str) or not _BUKTI.fullmatch(x):
			_tolak(f"bukti:{kode}")
		return x
	if tipe in _INT:
		if (
			not isinstance(x, int)
			or isinstance(x, bool)
			or abs(x) > (INT_MAKS if tipe == "Int" else LONG_MAKS)
		):
			_tolak(f"tipe:{kode}")
	elif tipe in _ANGKA:
		if not _angka(x) or (isinstance(x, float) and not math.isfinite(x)) or abs(x) > 1e15:
			_tolak(f"tipe:{kode}")
	elif tipe == "Check":
		if not isinstance(x, int) or isinstance(x, bool) or x not in (0, 1):
			_tolak(f"tipe:{kode}")
	elif tipe == "Date":
		if not isinstance(x, str) or not _TANGGAL.fullmatch(x) or not _sah("%Y-%m-%d", x):
			_tolak(f"tanggal:{kode}")
	elif tipe == "Datetime":
		m = _WAKTU_TGL.fullmatch(x) if isinstance(x, str) else None
		if not m or not _sah("%Y-%m-%d %H:%M:%S", f"{m[1]} {m[2]}"):
			_tolak(f"tanggal:{kode}")
	elif tipe == "Time":
		m = _WAKTU.fullmatch(x) if isinstance(x, str) else None
		if not m or not _sah("%H:%M:%S", m[1]):
			_tolak(f"tanggal:{kode}")
	elif tipe in ("Data", "Link", "Select"):
		if not isinstance(x, str) or len(x) > (int(f.length or 0) or NAMA_MAKS) or _KONTROL_NILAI.search(x):
			_tolak(f"tipe:{kode}")
		if tipe == "Select" and x and x not in [o for o in (f.options or "").split("\n") if o]:
			_tolak(f"pilihan:{kode}")
		if tipe == "Link" and len(x) > NAMA_MAKS:
			_tolak(f"tipe:{kode}")
		if _SUDUT.search(x):
			_tolak(f"html:{kode}")
		if fn == utils.NAMA_FIELD.get(dt) and any(c in x for c in utils.NAMA_HTML):
			_tolak(f"html:{kode}")  # shown in BPT Live as HTML
	elif tipe in _TEKS:
		if not isinstance(x, str) or len(x) > TEKS_MAKS or "\x00" in x:
			_tolak(f"tipe:{kode}")
		if _SUDUT.search(x):
			_tolak(f"html:{kode}")
	else:
		_tolak(f"tipe-tak-dikenal:{kode}")
	return x


def _sah(format_: str, teks: str) -> bool:
	try:
		datetime.strptime(teks, format_)
	except ValueError:
		return False
	return True


def _baris(dt: str, d, induk: tuple[str, str, str] | None, dibuang: list[int], anak_ada: set) -> dict:
	"""One parent or child row, cleaned. `induk` = (parent name, parenttype, parentfield) for a child."""
	if not isinstance(d, dict) or not all(isinstance(k, str) for k in d):
		_tolak(f"bentuk:{dt}")
	spek = skema.REPLIKA.get(dt) or skema.ANAK[dt]
	meta = frappe.get_meta(dt)
	anak = spek.get("anak", {})
	if "name" not in d:
		_tolak(f"kunci-hilang:{dt}.name")
	bersih = {"name": _nama(dt, d["name"], "pola-nama")}
	if induk:
		# any parent link a child carries must be the parent it sits in
		for k, v in zip(("parent", "parenttype", "parentfield"), induk, strict=True):
			if k in d and d[k] != v:
				_tolak(f"induk:{dt}")
	boleh = set(skema.kolom(dt))
	for k, x in d.items():
		if k == "name" or (induk and k in ("parent", "parenttype", "parentfield")) or k in anak:
			continue
		if k not in boleh:
			dibuang[0] += 1
			continue
		if k in _STANDAR_TIPE:
			bersih[k] = _nilai(dt, k, _STANDAR_TIPE[k], None, x)
			if k == "docstatus" and x not in (0, None):
				_tolak(f"tipe:{dt}.{k}")
			if k == "idx" and x is not None and x < 0:
				_tolak(f"tipe:{dt}.{k}")
			continue
		f = meta.get_field(k)
		if not f:
			_tolak(f"meta:{dt}.{k}")
		bersih[k] = _nilai(dt, k, f.fieldtype, f, x)
	au = meta.autoname or ""
	if au.startswith("field:") and bersih.get(au[6:]) != bersih["name"]:
		_tolak(f"nama-field:{dt}")  # simpan would store the name from this field
	for fn, dt_anak in anak.items():
		if fn not in d:
			_tolak(f"kunci-hilang:{dt}.{fn}")
		baris = d[fn]
		if not isinstance(baris, list):
			_tolak(f"bentuk:{dt}.{fn}")
		if len(baris) > ANAK_MAKS:
			_tolak(f"anak-terlalu-banyak:{dt_anak}")
		bersih[fn] = []
		for b in baris:
			c = _baris(dt_anak, b, (bersih["name"], dt, fn), dibuang, anak_ada)
			if (dt_anak, _lipat(c["name"])) in anak_ada:
				_tolak(f"nama-ganda:{dt_anak}")
			anak_ada.add((dt_anak, _lipat(c["name"])))  # unique across the whole page
			bersih[fn].append(c)
	return bersih


def halaman(h: dict, kursor: int, versi: int) -> dict:
	"""Validate and clean one page from `sumber.halaman`/`tarik`, or raise `HalamanDitolak`. The result has the five
	page keys plus `_dibuang`, the number of fields outside `skema.kolom()` that were dropped. One violation anywhere
	rejects the whole page."""
	if not isinstance(h, dict) or not all(isinstance(k, str) for k in h):
		_tolak("bentuk")
	if isinstance(versi, bool) or versi != sumber.VERSI:
		_tolak("versi")
	pv = h.get("versi")
	if isinstance(pv, bool) or not isinstance(pv, int) or pv != sumber.VERSI:
		_tolak("versi")
	if not isinstance(kursor, int) or isinstance(kursor, bool):
		_tolak("kursor")
	for k in KUNCI_WAJIB:
		if k not in h:
			_tolak(f"kunci-hilang:{k}")
	ws = h.get("waktu_server")
	if (
		not isinstance(ws, str)
		or not (m := _WAKTU_TGL.fullmatch(ws))
		or not _sah("%Y-%m-%d %H:%M:%S", f"{m[1]} {m[2]}")
	):
		_tolak("waktu-server")
	id_ = h.get("id")
	if id_ is not None and (
		not isinstance(id_, str) or len(id_) > 60 or _KONTROL.search(id_) or _SUDUT.search(id_)
	):
		_tolak("id")
	tanda = h.get("tanda")
	if tanda is not None and (not isinstance(tanda, str) or (tanda and not _TANDA.fullmatch(tanda))):
		_tolak("tanda")
	akhir = h["urutan_terakhir"]
	if not isinstance(akhir, int) or isinstance(akhir, bool):
		_tolak("urutan-tipe")
	if akhir < kursor:
		_tolak("urutan-mundur")
	if not isinstance(h["ada_lagi"], bool):
		_tolak("ada-lagi-tipe")
	if h["ada_lagi"] and akhir == kursor:
		_tolak("tanpa-maju")
	rekaman, hapus, ganti = h["rekaman"], h["hapus"], h["ganti_nama"]
	if not isinstance(rekaman, dict) or not all(isinstance(k, str) for k in rekaman):
		_tolak("bentuk:rekaman")
	if not isinstance(hapus, list) or not isinstance(ganti, list):
		_tolak("bentuk:daftar")
	if len(hapus) > sumber.BATAS_HALAMAN or len(ganti) > sumber.BATAS_HALAMAN:
		_tolak("terlalu-banyak")

	dibuang = [0]
	anak_ada: set = set()
	hasil_rekaman, ada = {}, set()
	total = 0
	for dt, daftar in rekaman.items():
		if dt not in skema.REPLIKA:
			_tolak("doctype-asing")
		if not isinstance(daftar, list):
			_tolak(f"bentuk:{dt}")
		total += len(daftar)
		if total > sumber.BATAS_HALAMAN:
			_tolak("terlalu-banyak")
		hasil_rekaman[dt] = []
		for d in daftar:
			c = _baris(dt, d, None, dibuang, anak_ada)
			if (dt, _lipat(c["name"])) in ada:
				_tolak(f"nama-ganda:{dt}")
			ada.add((dt, _lipat(c["name"])))
			hasil_rekaman[dt].append(c)

	hasil_hapus = []
	for x in hapus:
		if (
			not isinstance(x, dict)
			or set(x) != {"doctype", "nama"}
			or not isinstance(x["doctype"], str)
			or x["doctype"] not in skema.REPLIKA
		):
			_tolak("bentuk:hapus")
		nama = _nama(x["doctype"], x["nama"], "pola-nama")
		if (x["doctype"], _lipat(nama)) in ada:
			_tolak(f"hapus-dan-rekaman:{x['doctype']}")
		hasil_hapus.append({"doctype": x["doctype"], "nama": nama})

	hasil_ganti = []
	for x in ganti:
		if not isinstance(x, dict) or set(x) != {"doctype", "lama", "baru", "gabung"}:
			_tolak("bentuk:ganti-nama")
		if not isinstance(x["doctype"], str) or x["doctype"] not in skema.REPLIKA:
			_tolak("doctype-asing")
		if x["gabung"] is not False:
			_tolak("gabung")  # the copy never merges
		hasil_ganti.append(
			{
				"doctype": x["doctype"],
				"lama": _nama(x["doctype"], x["lama"], "pola-nama"),
				"baru": _nama(x["doctype"], x["baru"], "pola-nama"),
				"gabung": False,
			}
		)
	ekstra = {"waktu_server": ws}
	if id_ is not None:
		ekstra["id"] = id_
	if tanda is not None:
		ekstra["tanda"] = tanda
	return {
		**ekstra,
		"rekaman": hasil_rekaman,
		"hapus": hasil_hapus,
		"ganti_nama": hasil_ganti,
		"urutan_terakhir": akhir,
		"ada_lagi": h["ada_lagi"],
		"_dibuang": dibuang[0],
	}


def _kemas(rekaman: list[dict], kursor: int) -> dict:
	"""A page around one Retest Tabung, as `tarik` would send it (for `_check`)."""
	return {
		"versi": sumber.VERSI,
		"waktu_server": frappe.utils.now(),
		"rekaman": {"Retest Tabung": rekaman},
		"hapus": [],
		"ganti_nama": [],
		"urutan_terakhir": kursor + 1,
		"ada_lagi": False,
	}


def _check():
	"""Self-check, no writes (rolled back): `bench --site bpt.localhost execute bpt.replikasi.periksa._check`."""
	from bpt import replikasi
	from bpt.replikasi import log

	# a record whose trail has a morning time: Frappe writes it as "6:37:33" on the wire
	r = frappe.db.get_value(
		"Jejak Proses Tabung",
		{"waktu": ("<", "10:00:00"), "parenttype": "Retest Tabung"},
		"parent",
		order_by="parent",
	) or frappe.db.get_value("Retest Tabung", {}, "name", order_by="name")
	assert r, "run bpt.setup.seed_demo first"
	tbg, pf = frappe.db.get_value("Retest Tabung", r, ["tabung", "plant_floor"])
	ws = frappe.db.get_value("Workstation", {"plant_floor": pf}, "name")
	wt = frappe.db.get_value("Workstation", ws, "workstation_type")

	try:
		with replikasi.konfig_uji(bpt_mode="sumber"):
			k0 = log.urutan_terakhir()
			for dt, n in (
				("Retest Tabung", r),
				("Tabung LPG", tbg),
				("Plant Floor", pf),
				("Workstation", ws),
				("Workstation Type", wt),
			):
				log.catat(dt, n)
			# one SPBE and one row of each SPBE data DocType (UUID names; a visit with a langkah row), so the page
			# carries every REPLIKA DocType (Phase 4 Task 1)
			spbe = frappe.get_doc(
				{"doctype": "SPBE", "kode": "CEK-PERIKSA", "nama_spbe": "SPBE Cek Periksa", "mor": "MOR 3"}
			)
			spbe.flags.tanpa_lokasi = True  # a test SPBE has no SPBE site (SPBE.validate's cloud rule, Task 7)
			spbe.insert(ignore_permissions=True)
			log.catat("SPBE", "CEK-PERIKSA")
			for i, dt in enumerate(POLA_NAMA):
				if POLA_NAMA[dt] != _UUID:
					continue
				nama = f"00000000-0000-4000-8000-{i:012d}"
				isi = {"doctype": dt, "name": nama, "spbe": "CEK-PERIKSA", "created_at": frappe.utils.now()}
				if dt == "Kunjungan SPBE":
					isi["langkah"] = [{"jenis": "qc", "phase": "START", "samples": "[]"}]
				frappe.get_doc(isi).insert(ignore_permissions=True)
				log.catat(dt, nama)
			baru = frappe.copy_doc(frappe.get_doc("Retest Tabung", r))
			baru.jejak_proses = baru.jejak_proses[:2]
			baru.insert(ignore_permissions=True)  # its child rows get Frappe's hash names
			assert all(len(b.name) == 10 for b in baru.jejak_proses), "child names are not hashes"
			hash_page = json.loads(frappe.as_json(_kemas(skema.baca("Retest Tabung", [baru.name]), k0)))
			log.catat("Workstation Type", "Cek Periksa Lama")
			log.catat("Workstation Type", "Cek Periksa Baru", "ganti_nama", "Cek Periksa Lama")
			log._beri_urutan()
			# the wire is JSON: round-trip so values are what the on-prem side receives
			asli = json.loads(
				frappe.as_json(
					{"versi": sumber.VERSI, "id": "cek", "waktu_server": frappe.utils.now()}
					| sumber.halaman(k0, 1000)
				)
			)
	finally:
		frappe.db.rollback()
	assert set(asli["rekaman"]) == set(skema.REPLIKA), asli["rekaman"].keys()
	assert asli["rekaman"]["Retest Tabung"][0]["jejak_proses"], "no child rows to check"
	assert any(len(b["waktu"]) < 8 for d in asli["rekaman"]["Retest Tabung"] for b in d["jejak_proses"]), (
		"no morning time on the real page"
	)
	k = k0

	def ubah(fn):
		h = copy.deepcopy(asli)
		fn(h)
		return h

	def rt(h):
		return h["rekaman"]["Retest Tabung"][0]

	# a valid page passes and comes back equal, nothing dropped
	bersih = halaman(copy.deepcopy(asli), k, sumber.VERSI)
	assert bersih.pop("_dibuang") == 0
	assert bersih == {x: asli[x] for x in (*KUNCI_WAJIB, "waktu_server", "id")}, "a valid page changed"
	bersih = halaman(copy.deepcopy(hash_page), k, sumber.VERSI)  # hash-named child rows
	assert (
		bersih["rekaman"]["Retest Tabung"][0]["jejak_proses"][1]["name"]
		== (hash_page["rekaman"]["Retest Tabung"][0]["jejak_proses"][1]["name"])
	)
	assert asli["rekaman"]["Retest Tabung"][0]["tabung"] == tbg

	def tolak(kasus, h, alasan, kursor=k, versi=sumber.VERSI):
		try:
			halaman(h, kursor, versi)
		except HalamanDitolak as e:
			assert e.alasan == alasan, f"{kasus}: alasan {e.alasan!r}, expected {alasan!r}"
			return
		raise AssertionError(f"{kasus}: the page was accepted")

	def pola(h):
		rt(h)["name"] = "RTB-1<script>"

	# the series past 7 digits: RTB-10000000 and its trail rows RTB-10000000-NN pass; 13 digits do not
	def delapan(h, nama="RTB-10000000"):
		rt(h)["name"] = nama
		for i, b in enumerate(rt(h)["jejak_proses"], 1):
			b.update(name=f"{nama}-{i:02d}", parent=nama)
		return h

	panjang = halaman(delapan(copy.deepcopy(asli)), k, sumber.VERSI)
	assert panjang["rekaman"]["Retest Tabung"][0]["name"] == "RTB-10000000"
	assert panjang["rekaman"]["Retest Tabung"][0]["jejak_proses"][0]["name"] == "RTB-10000000-01"
	tolak("nama 13 digit", delapan(copy.deepcopy(asli), "RTB-1000000000000"), "pola-nama:Retest Tabung")

	tolak("nama", ubah(pola), "pola-nama:Retest Tabung")
	tolak("nama int", ubah(lambda h: rt(h).update(name=1)), "pola-nama:Retest Tabung")
	tolak(
		"nama anak",
		ubah(lambda h: rt(h)["jejak_proses"][0].update(name="RTB-1-01")),
		"pola-nama:Jejak Proses Tabung",
	)
	tolak(
		"nama anak hash",
		ubah(lambda h: rt(h)["jejak_proses"][0].update(name="ABCDEFGHIJ")),
		"pola-nama:Jejak Proses Tabung",
	)
	tolak(
		"waktu jam",
		ubah(lambda h: rt(h)["jejak_proses"][0].update(waktu="6:37:3")),
		"tanggal:Jejak Proses Tabung.waktu",
	)
	assert halaman(ubah(lambda h: rt(h)["jejak_proses"][0].update(waktu="6:37:33")), k, sumber.VERSI)
	tolak(
		"hapus doctype list", ubah(lambda h: h["hapus"].append({"doctype": [], "nama": "a"})), "bentuk:hapus"
	)
	tolak("ganti doctype dict", ubah(lambda h: h["ganti_nama"][0].update(doctype={})), "doctype-asing")
	tolak(
		"floor backtick",
		ubah(lambda h: h["rekaman"]["Plant Floor"][0].update(floor_name="a`b")),
		"html:Plant Floor.floor_name",
	)
	tolak(
		"wt backtick",
		ubah(lambda h: h["rekaman"]["Workstation Type"][0].update(name="a`b")),
		"pola-nama:Workstation Type",
	)
	assert halaman(ubah(lambda h: h["rekaman"]["Plant Floor"][0].update(company="PT A & B")), k, sumber.VERSI)
	tolak(
		"html teks",
		ubah(lambda h: rt(h).update(kode_stempel="<img src=x>")),
		"html:Retest Tabung.kode_stempel",
	)
	tolak(
		"html hasil",
		ubah(lambda h: rt(h)["jejak_proses"][0].update(hasil="a<b")),
		"html:Jejak Proses Tabung.hasil",
	)
	tolak("html link", ubah(lambda h: rt(h).update(tabung="a>b")), "html:Retest Tabung.tabung")
	assert halaman(ubah(lambda h: rt(h).update(kode_stempel="a\tb")), k, sumber.VERSI)
	tolak("tanpa versi", ubah(lambda h: h.pop("versi")), "versi")
	tolak("versi str", ubah(lambda h: h.update(versi="1")), "versi")
	tolak("tanpa waktu_server", ubah(lambda h: h.pop("waktu_server")), "waktu-server")
	tolak("waktu_server", ubah(lambda h: h.update(waktu_server="kemarin")), "waktu-server")
	tolak("id", ubah(lambda h: h.update(id="x" * 61)), "id")
	tolak("tanpa jejak", ubah(lambda h: rt(h).pop("jejak_proses")), "kunci-hilang:Retest Tabung.jejak_proses")
	tolak(
		"nama-field",
		ubah(lambda h: h["rekaman"]["Tabung LPG"][0].update(tabung_code="LAIN-1")),
		"nama-field:Tabung LPG",
	)
	tolak(
		"bukti",
		ubah(lambda h: rt(h)["jejak_proses"][0].update(bukti="../../etc/passwd")),
		"bukti:Jejak Proses Tabung.bukti",
	)
	h = ubah(lambda h: rt(h)["jejak_proses"][0].update(bukti="IMG-ab-12.jpg"))
	assert halaman(h, k, sumber.VERSI)["rekaman"]["Retest Tabung"][0]["jejak_proses"][0]["bukti"]
	tolak("select", ubah(lambda h: rt(h).update(status="Hilang")), "pilihan:Retest Tabung.status")
	tolak("select tipe", ubah(lambda h: rt(h).update(status=["Lulus"])), "tipe:Retest Tabung.status")
	tolak("int str", ubah(lambda h: rt(h).update(p1="35")), "tipe:Retest Tabung.p1")
	tolak("int bool", ubah(lambda h: rt(h).update(p1=True)), "tipe:Retest Tabung.p1")
	tolak("int float", ubah(lambda h: rt(h).update(p1=3.5)), "tipe:Retest Tabung.p1")
	tolak("float nan", ubah(lambda h: rt(h).update(p2=float("nan"))), "tipe:Retest Tabung.p2")
	tolak("float str", ubah(lambda h: rt(h).update(berat_aktual="4.8")), "tipe:Retest Tabung.berat_aktual")
	tolak("check 2", ubah(lambda h: rt(h).update(bocor_awal=2)), "tipe:Retest Tabung.bocor_awal")
	tolak("check bool", ubah(lambda h: rt(h).update(bocor_awal=True)), "tipe:Retest Tabung.bocor_awal")
	tolak("tanggal", ubah(lambda h: rt(h).update(tanggal="2026-13-01")), "tanggal:Retest Tabung.tanggal")
	tolak("tanggal tipe", ubah(lambda h: rt(h).update(tanggal=20261001)), "tanggal:Retest Tabung.tanggal")
	tolak(
		"datetime", ubah(lambda h: rt(h).update(waktu_baca="2026-10-22")), "tanggal:Retest Tabung.waktu_baca"
	)
	tolak(
		"waktu",
		ubah(lambda h: rt(h)["jejak_proses"][0].update(waktu="25:00:00")),
		"tanggal:Jejak Proses Tabung.waktu",
	)
	tolak(
		"data panjang",
		ubah(lambda h: rt(h).update(kode_stempel="x" * 500)),
		"tipe:Retest Tabung.kode_stempel",
	)
	tolak("kontrol", ubah(lambda h: rt(h).update(kode_stempel="a\nb")), "tipe:Retest Tabung.kode_stempel")
	tolak("link", ubah(lambda h: rt(h).update(tabung="<b>x")), "html:Retest Tabung.tabung")
	tolak(
		"nama pf html",
		ubah(lambda h: h["rekaman"]["Plant Floor"][0].update(floor_name="<img src=x>")),
		"html:Plant Floor.floor_name",
	)
	tolak("modified", ubah(lambda h: rt(h).update(modified="kemarin")), "tanggal:Retest Tabung.modified")
	tolak("docstatus", ubah(lambda h: rt(h).update(docstatus=1)), "tipe:Retest Tabung.docstatus")
	tolak("tanpa name", ubah(lambda h: rt(h).pop("name")), "kunci-hilang:Retest Tabung.name")

	def anak41(h):
		jp = rt(h)["jejak_proses"]
		jp += [dict(jp[0], name=f"{rt(h)['name']}-{i:02d}") for i in range(20, 20 + 41 - len(jp))]

	tolak("41 anak", ubah(anak41), "anak-terlalu-banyak:Jejak Proses Tabung")

	def dua_induk(h):
		kedua = dict(copy.deepcopy(rt(h)), name="RTB-9999999")  # same child names under another parent
		h["rekaman"]["Retest Tabung"].append(kedua)

	tolak("anak ganda antar induk", ubah(dua_induk), "nama-ganda:Jejak Proses Tabung")
	tolak(
		"anak ganda",
		ubah(lambda h: rt(h)["jejak_proses"].append(dict(rt(h)["jejak_proses"][0]))),
		"nama-ganda:Jejak Proses Tabung",
	)
	tolak(
		"induk salah",
		ubah(lambda h: rt(h)["jejak_proses"][0].update(parent="RTB-0000001")),
		"induk:Jejak Proses Tabung",
	)
	tolak(
		"anak bukan list", ubah(lambda h: rt(h).update(jejak_proses={})), "bentuk:Retest Tabung.jejak_proses"
	)
	tolak("anak bukan dict", ubah(lambda h: rt(h).update(jejak_proses=[1])), "bentuk:Jejak Proses Tabung")
	tolak(
		"rekaman ganda",
		ubah(lambda h: h["rekaman"]["Retest Tabung"].append(dict(rt(h), jejak_proses=[]))),
		"nama-ganda:Retest Tabung",
	)
	tolak("doctype asing", ubah(lambda h: h["rekaman"].update(User=[{"name": "x"}])), "doctype-asing")
	tolak("doctype anak", ubah(lambda h: h["rekaman"].update({"Jejak Proses Tabung": []})), "doctype-asing")
	tolak(
		"hapus doctype", ubah(lambda h: h["hapus"].append({"doctype": "User", "nama": "a"})), "bentuk:hapus"
	)
	tolak(
		"hapus nama",
		ubah(lambda h: h["hapus"].append({"doctype": "Retest Tabung", "nama": "RTB-1; drop"})),
		"pola-nama:Retest Tabung",
	)
	tolak(
		"hapus ekstra",
		ubah(lambda h: h["hapus"].append({"doctype": "Plant Floor", "nama": "a", "x": 1})),
		"bentuk:hapus",
	)
	tolak(
		"hapus dan rekaman",
		ubah(
			lambda h: h["hapus"].append(
				{"doctype": "Workstation Type", "nama": h["rekaman"]["Workstation Type"][0]["name"].upper()}
			)
		),
		"hapus-dan-rekaman:Workstation Type",
	)
	assert asli["ganti_nama"], "the sample page has no rename"
	tolak("gabung", ubah(lambda h: h["ganti_nama"][0].update(gabung=True)), "gabung")
	tolak("gabung 1", ubah(lambda h: h["ganti_nama"][0].update(gabung=1)), "gabung")
	tolak(
		"ganti baru",
		ubah(lambda h: h["ganti_nama"][0].update(baru="a\x00b")),
		"pola-nama:Workstation Type",
	)
	tolak("ganti lama", ubah(lambda h: h["ganti_nama"][0].update(lama=None)), "pola-nama:Workstation Type")
	tolak("ganti doctype", ubah(lambda h: h["ganti_nama"][0].update(doctype="User")), "doctype-asing")
	tolak("ganti kunci", ubah(lambda h: h["ganti_nama"][0].pop("gabung")), "bentuk:ganti-nama")
	# the cursor fingerprint (optional; the cloud refuses a missing one at the next tarik): only log.tanda's shape
	assert halaman(ubah(lambda h: h.update(tanda="12:2026-10-27 09:15:00.123456")), k, sumber.VERSI)["tanda"]
	assert halaman(ubah(lambda h: h.update(tanda="")), k, sumber.VERSI)["tanda"] == ""
	for salah in (1, ["x"], "12:2026-10-27 09:15:00", "0:2026-10-27 09:15:00.123456", "12:<b>", "x" * 40):
		tolak(f"tanda {salah!r}", ubah(lambda h, salah=salah: h.update(tanda=salah)), "tanda")
	tolak("urutan mundur", ubah(lambda h: h.update(urutan_terakhir=k - 1)), "urutan-mundur")
	tolak("urutan bool", ubah(lambda h: h.update(urutan_terakhir=True)), "urutan-tipe")
	tolak("urutan str", ubah(lambda h: h.update(urutan_terakhir=str(k + 5))), "urutan-tipe")
	tolak("ada_lagi", ubah(lambda h: h.update(ada_lagi=1)), "ada-lagi-tipe")
	tolak("tanpa maju", ubah(lambda h: h.update(urutan_terakhir=k, ada_lagi=True)), "tanpa-maju")
	tolak("versi arg", copy.deepcopy(asli), "versi", versi=2)
	tolak("versi arg bool", copy.deepcopy(asli), "versi", versi=True)
	tolak("versi halaman", ubah(lambda h: h.update(versi=2)), "versi")
	tolak("kursor", copy.deepcopy(asli), "kursor", kursor="1")
	for kunci in KUNCI_WAJIB:
		tolak(f"tanpa {kunci}", ubah(lambda h, kunci=kunci: h.pop(kunci)), f"kunci-hilang:{kunci}")
	for salah in (None, [], "x", 1):
		tolak(f"halaman {salah!r}", salah, "bentuk")
	tolak("kunci bukan str", ubah(lambda h: h.update({1: 2})), "bentuk")
	tolak("rekaman bukan dict", ubah(lambda h: h.update(rekaman=[])), "bentuk:rekaman")
	tolak("hapus bukan list", ubah(lambda h: h.update(hapus={})), "bentuk:daftar")
	tolak(
		"daftar bukan list",
		ubah(lambda h: h["rekaman"].update({"Retest Tabung": {}})),
		"bentuk:Retest Tabung",
	)
	tolak(
		"baris bukan dict",
		ubah(lambda h: h["rekaman"].update({"Retest Tabung": [1]})),
		"bentuk:Retest Tabung",
	)
	tolak("kunci baris", ubah(lambda h: rt(h).update({1: 2})), "bentuk:Retest Tabung")

	def kebanyakan(h):
		h["rekaman"] = {"Workstation Type": [{"name": f"Cek {i}"} for i in range(sumber.BATAS_HALAMAN + 1)]}

	tolak("terlalu banyak", ubah(kebanyakan), "terlalu-banyak")

	# fields outside kolom() are dropped and counted, not rejected
	def asing(h):
		rt(h)["owner"] = "x@y"
		rt(h)["jejak_proses"][0]["modified_by"] = "x@y"

	bersih = halaman(ubah(asing), k, sumber.VERSI)
	assert bersih.pop("_dibuang") == 2
	assert "owner" not in bersih["rekaman"]["Retest Tabung"][0]
	assert "modified_by" not in bersih["rekaman"]["Retest Tabung"][0]["jejak_proses"][0]
	# a page that did not move on but has nothing more is fine, and None passes for empty values
	assert halaman(
		{
			**{x: asli[x] for x in ("versi", "waktu_server")},
			"rekaman": {},
			"hapus": [],
			"ganti_nama": [],
			"urutan_terakhir": k,
			"ada_lagi": False,
		},
		k,
		sumber.VERSI,
	)
	h = ubah(lambda h: rt(h).update(p1=None))
	assert halaman(h, k, sumber.VERSI)
	print("ok")
