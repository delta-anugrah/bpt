"""The on-prem copy's page applier (design: docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md, §6.3,
§15 item 3). Why this module exists:

A page pulled from the cloud's `tarik` endpoint must land whole or not at all, and the cursor must move in the same
transaction, so a crash or a refused page never leaves half a page or a cursor past rows that were not written.
`terapkan` validates the page (`periksa.halaman`), checks the archive brake before writing, then renames, archives,
upserts (`simpan`, raw SQL, never a controller) and moves `Status Replikasi.kursor`. It never commits: the puller
(Task 6) commits, or rolls back everything on any exception. `setelah_commit` then does what `simpan` skips on
purpose: clear document caches, re-derive the MOR scope and Alokasi rows (`peran.sinkron`, `alokasi.sinkron`; on the
cloud `peran.ubah` does both from doc_events) and tell BPT Live to refetch.
"""

import json
import re

import frappe
from frappe.model.rename_doc import rename_doc

from bpt.replikasi import arsip, mode, periksa, simpan, skema, sumber

PENGGUNA = "Administrator"  # `oleh` for simpan: the copy has no replication user of its own
STATUS = "Status Replikasi"
POTONGAN = 500  # names per IN (...) query
STRUKTUR = ("Plant Floor", "Workstation")  # a change here moves a MOR user's scope or an Alokasi row
# Status Replikasi.alasan holds a short code only (a HalamanDitolak.alasan or a fixed code), never exception text:
# Pertamina's badge may show it, and an exception can carry record content or a path
POLA_ALASAN = re.compile(r"^[a-z-]+(:[A-Za-z0-9 ._-]+)?$")
ALASAN_LAIN = "galat"  # stored instead of anything that is not a code
ALASAN_MAKS = 140


def alasan_aman(alasan) -> str:
	"""`alasan` when it is a short code, else `ALASAN_LAIN`."""
	if isinstance(alasan, str) and len(alasan) <= ALASAN_MAKS and POLA_ALASAN.fullmatch(alasan):
		return alasan
	return ALASAN_LAIN


def tulis_status(nilai: dict) -> None:
	"""Write fields of `Status Replikasi` in the caller's transaction (no controller save). Every writer goes
	through here so `alasan` is always a code."""
	nilai = dict(nilai)
	if nilai.get("alasan") not in (None, ""):  # empty clears it
		nilai["alasan"] = alasan_aman(nilai["alasan"])
	frappe.db.set_single_value(STATUS, nilai)


def _tolak(alasan: str):
	raise periksa.HalamanDitolak(alasan)


def _link(dt: str) -> list[tuple[str, str]]:
	"""(fieldname, target DocType) of the sent Link fields of `dt` that point at a replicated DocType. Company is
	not replicated, so a link to it is never checked."""
	meta = frappe.get_meta(dt)
	hasil = []
	for fn in skema.kolom(dt):
		f = meta.get_field(fn)
		if f and f.fieldtype == "Link" and f.options in skema.REPLIKA:
			hasil.append((fn, f.options))
	return hasil


def _ada(dt: str, nama: list[str]) -> list[str]:
	"""Stored names of the rows of `dt` that `nama` matches, decided by MariaDB's collation (case, accents)."""
	hasil = []
	for i in range(0, len(nama), POTONGAN):
		hasil += frappe.db.sql(
			f"select `name` from `tab{dt}` where `name` in %s", (nama[i : i + POTONGAN],), pluck=True
		)
	return hasil


def _hilang(dt: str, nilai: set[str]) -> bool:
	"""True when any value in `nilai` is not a row of `dt`. An exact match is enough; any other value is asked
	alone, so case- or accent-only differences are decided by SQL, never by a Python fold."""
	if not nilai:
		return False
	tepat = set(_ada(dt, sorted(nilai)))
	return any(not frappe.db.sql(f"select 1 from `tab{dt}` where `name` = %s", (v,)) for v in nilai - tepat)


def _cek_link(rekaman: dict) -> None:
	"""Every Link of a written row (parent or child) to a replicated DocType must point at a row that exists now:
	written by this page or already local. Run after the page's writes, so SQL decides both."""
	for dt, daftar in rekaman.items():
		for fn, target in _link(dt):
			if _hilang(target, {r[fn] for r in daftar if r.get(fn)}):
				_tolak(f"link:{dt}.{fn}")
		for fieldname, dt_anak in skema.REPLIKA[dt].get("anak", {}).items():
			for fn, target in _link(dt_anak):
				if _hilang(target, {a[fn] for r in daftar for a in r[fieldname] if a.get(fn)}):
					_tolak(f"link:{dt_anak}.{fn}")


def _plant_floor(dt: str, nama: list[str]) -> set[str]:
	"""The BPTs these rows belong to now (before they are renamed, archived or overwritten)."""
	if not nama:
		return set()
	if dt == "Plant Floor":
		return set(_ada(dt, nama))
	if dt not in ("Workstation", "Retest Tabung"):
		return set()
	hasil = set()
	for i in range(0, len(nama), POTONGAN):
		hasil |= set(
			frappe.db.sql(
				f"select `plant_floor` from `tab{dt}` where `name` in %s and ifnull(`plant_floor`, '') != ''",
				(nama[i : i + POTONGAN],),
				pluck=True,
			)
		)
	return hasil


def _ganti_nama(g: dict) -> str | None:
	"""One rename. Never a merge. Returns the stored old name, or None when skipped.

	An old name missing locally is always skipped (a no-op): `sumber` sends every rename, also of a record created,
	renamed (and maybe deleted, or renamed again in a later page) between two pulls, which this copy never had.
	The record, if it still exists, arrives in `rekaman` of this page or a later one. When the old name exists, the
	new one must not belong to another row (a case- or accent-only rename of the same row is fine; MariaDB's
	collation decides), else the page is refused."""
	dt, lama, baru = g["doctype"], g["lama"], g["baru"]
	baris_lama = frappe.db.sql(
		f"select `name` from `tab{dt}` where `name` = %s for update", (lama,), pluck=True
	)
	if not baris_lama:
		return None
	if lama == baru:
		_tolak("ganti-nama")
	baris_baru = frappe.db.sql(f"select `name` from `tab{dt}` where `name` = %s", (baru,), pluck=True)
	if baris_baru and baris_baru[0] != baris_lama[0]:
		_tolak("ganti-nama")
	sebelumnya = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True
	try:
		# rename_doc moves every local Link to the new name, as the cloud's rename did. The model's function (what
		# frappe.rename_doc calls) takes ignore_permissions: the puller is not a Desk user's request
		jadi = rename_doc(
			doctype=dt,
			old=baris_lama[0],
			new=baru,
			force=True,
			merge=False,
			ignore_permissions=True,
			show_alert=False,
			rebuild_search=False,
		)
	finally:
		frappe.flags.bpt_replikasi = sebelumnya
	if jadi != baru:
		_tolak("ganti-nama")  # a before_rename hook changed the name: the copy would drift from the cloud
	return baris_lama[0]


def _cek_anak(rekaman: dict) -> None:
	"""Child rows are plain INSERTs (`simpan`): an incoming child name held by a local parent that this page does
	not rewrite would fail at the database. Refuse the page with a reason instead."""
	for dt, daftar in rekaman.items():
		induk = [r["name"] for r in daftar]
		for fieldname, dt_anak in skema.REPLIKA[dt].get("anak", {}).items():
			nama = [a["name"] for r in daftar for a in r[fieldname]]
			for i in range(0, len(nama), POTONGAN):
				if frappe.db.sql(
					f"select 1 from `tab{dt_anak}` where `name` in %s and not (`parenttype` = %s "
					"and `parentfield` = %s and `parent` in %s) limit 1",
					(nama[i : i + POTONGAN], dt, fieldname, induk),
				):
					_tolak(f"anak-bentrok:{dt_anak}")


def terapkan(h: dict, kursor: int) -> frappe._dict:
	"""Apply one `tarik` page on the copy, in the caller's transaction; never commits. Raises
	`periksa.HalamanDitolak` (the caller rolls back everything, the cursor stays) for a page that fails validation,
	trips the archive brake, renames onto a taken name or from a missing one, links to a missing record, or
	carries a child name another local parent holds. `kursor` must be the copy's own stored cursor.

	Order: validate; the archive brake (before any write); renames (`urutan` order); archives (`hapus`); upserts in
	`REPLIKA` order; the link check; `peran.sinkron` and `alokasi.sinkron` when a Plant Floor or Workstation changed;
	then `Status Replikasi.kursor` and `data_per`. Archives go before the upserts
	(the spec lists them last): `hapus` and `rekaman` never share a name (periksa), so the result is the same, and a
	deleted parent's child names are free before a new record reuses them.

	Returns `rekaman` ({doctype: [names]}), `hapus` ([{doctype, nama}] archived), `ganti_nama` ([{doctype, lama,
	baru}]), `plant_floor` (the BPTs to publish) and `struktur` (a Plant Floor or Workstation changed)."""
	if mode() != "salinan":
		frappe.throw("Penerap halaman hanya jalan di mode salinan.", frappe.ValidationError)
	p = periksa.halaman(h, kursor, sumber.VERSI)
	if kursor != int(frappe.db.get_single_value(STATUS, "kursor") or 0):
		_tolak("kursor-lokal")  # the copy computes its cursor itself; a caller with another one is stale
	hapus: dict[str, list[str]] = {}
	for x in p["hapus"]:
		hapus.setdefault(x["doctype"], []).append(x["nama"])
	for dt, nama in hapus.items():
		# early, before any write: only names the copy holds count (a record created and deleted between two pulls
		# archives nothing). Renames can still move names into `hapus`, so the brake runs again right before
		# archiving, on what will really be archived
		if arsip.lewat_batas(dt, len(_ada(dt, nama))):
			_tolak(f"batas-arsip:{dt}")

	hasil = frappe._dict(rekaman={}, hapus=[], ganti_nama=[], plant_floor=set(), struktur=False)
	for g in p["ganti_nama"]:
		dt = g["doctype"]
		hasil.plant_floor |= _plant_floor(dt, [g["lama"]])
		lama = _ganti_nama(g)
		if lama is None:
			continue
		hasil.ganti_nama.append({"doctype": dt, "lama": lama, "baru": g["baru"]})
		hasil.plant_floor |= _plant_floor(dt, [g["baru"]])
		hasil.struktur |= dt in STRUKTUR

	for dt in reversed(skema.REPLIKA):  # records before what they link to (no FK, but a readable order)
		nama = _ada(dt, hapus.get(dt, []))
		if not nama:
			continue
		if arsip.lewat_batas(dt, len(nama)):
			_tolak(f"batas-arsip:{dt}")  # renamed A -> B, then hapus B: the early count saw no B
		hasil.plant_floor |= _plant_floor(dt, nama)
		arsip.arsipkan(dt, nama, p["urutan_terakhir"])
		hasil.hapus += [{"doctype": dt, "nama": n} for n in nama]
		hasil.struktur |= dt in STRUKTUR

	rekaman = p["rekaman"]
	_cek_anak(rekaman)
	for dt in skema.REPLIKA:
		daftar = rekaman.get(dt)
		if not daftar:
			continue
		nama = [r["name"] for r in daftar]
		hasil.plant_floor |= _plant_floor(dt, nama)  # a Workstation moving away: its old BPT changes too
		simpan.simpan(dt, daftar, PENGGUNA)
		hasil.plant_floor |= _plant_floor(dt, nama)
		hasil.rekaman[dt] = nama
		hasil.struktur |= dt in STRUKTUR
	_cek_link(rekaman)
	if hasil.struktur:
		# in the page's transaction: a crash between this commit and a later one must not leave an old MOR or
		# company User Permission open (fail closed). simpan skips peran.ubah, which does this on the cloud
		from bpt import alokasi, peran

		peran.sinkron()
		alokasi.sinkron()

	tulis_status({"kursor": p["urutan_terakhir"], "data_per": p["waktu_server"]})
	return hasil


def setelah_commit(hasil: frappe._dict) -> None:
	"""After the page's commit: drop cached documents and tell BPT Live to refetch once per BPT. Writes nothing;
	`utils.publish` is sent at the next commit (after_commit), so the caller's next commit or the job's end
	delivers it."""
	from bpt import utils

	for dt, nama in hasil.rekaman.items():
		for n in nama:
			frappe.clear_document_cache(dt, n)
	for x in hasil.hapus:
		frappe.clear_document_cache(x["doctype"], x["nama"])
	for g in hasil.ganti_nama:
		frappe.clear_document_cache(g["doctype"], g["lama"])
		frappe.clear_document_cache(g["doctype"], g["baru"])
	for pf in sorted(hasil.plant_floor):
		utils.publish(pf)


# --- self-check ---------------------------------------------------------------------------------------------------

_WT_A, _WT_B, _WT_C = "Cek Salinan A", "Cek Salinan B", "Cek Salinan C"
_WT_E, _WT_F = "Cek Salinan E", "Cek Salinan F"
_PF, _WS = "Cek Salinan PF", "Cek Salinan WS"
_X, _Y, _T, _Z, _W = "RTB-9900001", "RTB-9900002", "RTB-9900003", "RTB-9900004", "RTB-9900005"
_MOR3 = "mor3@contoh.test"
_DIHITUNG = (
	"Workstation Type",
	"Plant Floor",
	"Workstation",
	"Tabung LPG",
	"Retest Tabung",
	"Jejak Proses Tabung",
	"Arsip Replikasi",
	"User Permission",
	"Alokasi Tabung",
	"Comment",
	"Log Replikasi",
)


def _json(x):
	return json.loads(frappe.as_json(x))


def _hitung() -> tuple:
	singles = frappe.db.sql("select count(*) from `tabSingles` where `doctype` = %s", (STATUS,))[0][0]
	return (*(frappe.db.count(dt) for dt in _DIHITUNG), singles)


def _check_terapkan():
	"""`bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan` (needs seed_demo). Rolled back:
	nothing here commits (setelah_commit runs without a commit before it), and the end asserts every touched
	table's row count is what it was."""
	from bpt.replikasi import konfig_uji

	awal = _hitung()
	try:
		with konfig_uji(bpt_mode="salinan"):
			_cek_terapkan()
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.cache.hdel("user_permissions", _MOR3)
		for dt, n in (
			("Workstation Type", _WT_A),
			("Workstation Type", _WT_B),
			("Workstation Type", _WT_E),
			("Workstation Type", _WT_F),
			("Plant Floor", _PF),
			("Workstation", _WS),
			*(("Retest Tabung", r) for r in (_X, _Y, _T, _Z, _W)),
		):
			frappe.clear_document_cache(dt, n)
	akhir = _hitung()
	assert akhir == awal, f"the check left rows behind: {awal} -> {akhir}"
	print("ok")


def _cek_terapkan():
	from bpt import peran
	from bpt.replikasi import konfig_uji, log

	src = frappe.db.get_value("Retest Tabung", {"status": "Lulus"}, "name", order_by="name")
	ws_src = frappe.db.get_value("Workstation", {"plant_floor": ("is", "set")}, "name", order_by="name")
	assert src and ws_src, "run bpt.setup.seed_demo first"
	assert frappe.db.exists("User", _MOR3) and peran.PERTAMINA_MOR in frappe.get_roles(_MOR3), (
		f"demo user {_MOR3} (Pertamina MOR, MOR 3) missing: run seed_demo"
	)
	for dt, n in (
		("Workstation Type", _WT_A),
		("Workstation Type", _WT_B),
		("Workstation Type", _WT_E),
		("Workstation Type", _WT_F),
		("Plant Floor", _PF),
		("Workstation", _WS),
		*(("Retest Tabung", r) for r in (_X, _Y, _T, _Z, _W)),
	):
		assert not frappe.db.exists(dt, n), f"{dt} {n} exists; remove it first"

	contoh = _json(skema.baca("Retest Tabung", [src]))[0]
	tabung = contoh["tabung"]
	jumlah = frappe.db.get_value("Tabung LPG", tabung, "jumlah_retest")
	WAKTU = "2026-10-27 09:15:00.123456"

	# 0. a record created and renamed between two pulls: the real page builder sends the rename (E -> F) and the
	# record as F; a copy that never had E skips the rename and writes F
	# it numbers pending log rows, so it runs only where no other row waits for a number (a real source's rows
	# would get numbers inside this rolled-back transaction, harmless but not this check's business)
	assert not frappe.db.count("Log Replikasi", {"urutan": ("is", "not set")}), (
		"Log Replikasi has unnumbered rows: run this check on a copy or a standalone site"
	)
	with konfig_uji(bpt_mode="sumber"):
		k_log = log.urutan_terakhir()
		frappe.get_doc(
			{"doctype": "Workstation Type", "workstation_type": _WT_E, "description": "dibuat"}
		).insert(ignore_permissions=True)
		frappe.rename_doc(
			"Workstation Type", _WT_E, _WT_F, force=True, show_alert=False, rebuild_search=False
		)
		log._beri_urutan()
		h0 = _json({"versi": sumber.VERSI, "id": "cek", "waktu_server": WAKTU} | sumber.halaman(k_log, 1000))
	assert h0["ganti_nama"] == [
		{"doctype": "Workstation Type", "lama": _WT_E, "baru": _WT_F, "gabung": False}
	], h0["ganti_nama"]
	assert [r["name"] for r in h0["rekaman"]["Workstation Type"]] == [_WT_F]
	frappe.delete_doc(
		"Workstation Type", _WT_F, ignore_permissions=True, force=True
	)  # the copy never had E/F
	assert not frappe.db.exists("Workstation Type", _WT_E) and not frappe.db.exists("Workstation Type", _WT_F)
	tulis_status({"kursor": k_log})
	hasil = terapkan(h0, k_log)
	assert hasil.ganti_nama == [] and hasil.rekaman == {"Workstation Type": [_WT_F]}, hasil
	assert frappe.db.get_value("Workstation Type", _WT_F, "description") == "dibuat"
	assert not frappe.db.exists("Workstation Type", _WT_E)
	k0 = int(frappe.db.get_single_value(STATUS, "kursor"))
	assert k0 == h0["urutan_terakhir"]

	# the status keeps codes only and is readable by System Manager only
	for masuk, simpanan in (
		("link:Retest Tabung.tabung", "link:Retest Tabung.tabung"),
		("link:Retest Tabung.kode_stempel", "link:Retest Tabung.kode_stempel"),
		("ganti nama: <b>", ALASAN_LAIN),
		("Traceback (most recent call last): <b>x</b>", ALASAN_LAIN),
		("x" * 200, ALASAN_LAIN),
		(12, ALASAN_LAIN),
	):
		tulis_status({"alasan": masuk})
		assert frappe.db.get_single_value(STATUS, "alasan") == simpanan, f"alasan {masuk!r:.40} stored as is"
	from frappe.client import get_single_value as baca_tunggal

	for user in ("pertamina@contoh.test", _MOR3):
		assert not frappe.has_permission(STATUS, "read", user=user), f"{user} reads {STATUS}"
		frappe.set_user(user)
		try:
			baca_tunggal(STATUS, "kursor")
		except frappe.PermissionError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"{user} read {STATUS}.kursor through frappe.client")
		finally:
			frappe.set_user("Administrator")
	DIUBAH = "2026-01-02 03:04:05.123456"

	def halaman(kursor, rekaman=None, hapus=(), ganti=()):
		return _json(
			{
				"versi": sumber.VERSI,
				"id": "cek",
				"waktu_server": WAKTU,
				"rekaman": rekaman or {},
				"hapus": list(hapus),
				"ganti_nama": [{**g, "gabung": False} for g in ganti],
				"urutan_terakhir": kursor + 10,
				"ada_lagi": False,
			}
		)

	def retest(nama, stempel, anak_dari=None, **ubah):
		anak = anak_dari or nama
		r = {**contoh, "name": nama, "plant_floor": _PF, "kode_stempel": stempel, "modified": DIUBAH, **ubah}
		r["jejak_proses"] = [{**a, "name": f"{anak}-{a['idx']:02d}"} for a in contoh["jejak_proses"][:3]]
		return r

	def wt(nama, keterangan):
		return {"name": nama, "workstation_type": nama, "description": keterangan, "modified": DIUBAH}

	pf_src = _json(skema.baca("Plant Floor", [frappe.db.get_value("Workstation", ws_src, "plant_floor")]))[0]
	pf = {**pf_src, "name": _PF, "floor_name": _PF, "bpt_kode": "CSP", "bpt_mor": "MOR 1", "modified": DIUBAH}
	ws = {
		**_json(skema.baca("Workstation", [ws_src]))[0],
		"name": _WS,
		"workstation_name": _WS,
		"workstation_type": _WT_A,
		"plant_floor": _PF,
		"modified": DIUBAH,
	}

	def tolak(kasus, h, kursor, alasan, tanpa_tulis=False):
		"""`tanpa_tulis`: refused before any write, so the counts match even before the rollback."""
		frappe.db.savepoint("cek_salinan")
		sebelum = (_hitung(), frappe.db.get_single_value(STATUS, "kursor"))
		try:
			terapkan(h, kursor)
		except periksa.HalamanDitolak as e:
			assert e.alasan == alasan, f"{kasus}: alasan {e.alasan!r}, expected {alasan!r}"
			if tanpa_tulis:
				assert (_hitung(), frappe.db.get_single_value(STATUS, "kursor")) == sebelum, (
					f"{kasus}: wrote before refusing"
				)
		else:
			raise AssertionError(f"{kasus}: the page was applied")
		finally:
			frappe.db.rollback(save_point="cek_salinan")
			frappe.clear_messages()
		assert (_hitung(), frappe.db.get_single_value(STATUS, "kursor")) == sebelum, f"{kasus}: rows changed"

	# 1. new records: stored as sent, no controller ran, the cursor moved in the same transaction
	k = k0
	rekaman = {
		"Workstation Type": [wt(_WT_A, "lama")],
		"Plant Floor": [pf],
		"Workstation": [ws],
		"Retest Tabung": [retest(_X, "X"), retest(_Y, "Y"), retest(_Z, "Z")],
	}
	hasil = terapkan(halaman(k, rekaman), k)
	assert hasil.rekaman["Retest Tabung"] == [_X, _Y, _Z] and hasil.struktur and _PF in hasil.plant_floor
	for dt, daftar in rekaman.items():
		for r in daftar:
			ada = _json(skema.baca(dt, [r["name"]]))[0]
			assert {x: ada[x] for x in r} == r, f"{dt} {r['name']} differs from the page"
			assert frappe.db.get_value(dt, r["name"], "owner") == PENGGUNA, f"{dt}: owner must be {PENGGUNA}"
	assert frappe.db.get_value("Retest Tabung", _X, "modified").isoformat(" ") == DIUBAH
	assert frappe.db.get_value("Tabung LPG", tabung, "jumlah_retest") == jumlah, "after_insert ran"
	assert int(frappe.db.get_single_value(STATUS, "kursor")) == k + 10, "the cursor did not move"
	assert str(frappe.db.get_single_value(STATUS, "data_per")) == WAKTU, "data_per is not waktu_server"
	setelah_commit(hasil)
	assert not peran.boleh("Plant Floor", "read", doc=_PF, user=_MOR3), "a MOR 3 user reads a MOR 1 BPT"

	# 2. rename A -> B plus a new A in one page (Review Focus 3); two retests swap names through T; a deleted
	# retest's child name is reused by a new one
	k += 10
	h = halaman(
		k,
		{
			"Workstation Type": [wt(_WT_A, "baru"), wt(_WT_B, "lama")],
			"Retest Tabung": [
				retest(_X, "Y", anak_dari=_Y),
				retest(_Y, "X", anak_dari=_X),
				retest(_W, "W", jejak_proses=[]),
			],
		},
		hapus=[{"doctype": "Retest Tabung", "nama": _Z}],
		ganti=[
			{"doctype": "Workstation Type", "lama": _WT_A, "baru": _WT_B},
			{"doctype": "Retest Tabung", "lama": _X, "baru": _T},
			{"doctype": "Retest Tabung", "lama": _Y, "baru": _X},
			{"doctype": "Retest Tabung", "lama": _T, "baru": _Y},
		],
	)
	h["rekaman"]["Retest Tabung"][2]["jejak_proses"] = [
		{**contoh["jejak_proses"][0], "name": f"{_Z}-01"}
	]  # Z's child name, free once Z is archived
	hasil = terapkan(h, k)
	assert len(hasil.ganti_nama) == 4 and hasil.hapus == [{"doctype": "Retest Tabung", "nama": _Z}]
	assert not hasil.struktur, "no Plant Floor or Workstation changed"
	assert frappe.db.get_value("Workstation Type", _WT_A, "description") == "baru"
	assert frappe.db.get_value("Workstation Type", _WT_B, "description") == "lama", "B lost the old content"
	assert frappe.db.get_value("Workstation", _WS, "workstation_type") == _WT_B, (
		"the rename did not move links"
	)
	assert frappe.db.get_value("Retest Tabung", _X, "kode_stempel") == "Y"
	assert frappe.db.get_value("Retest Tabung", _Y, "kode_stempel") == "X"
	assert not frappe.db.exists("Retest Tabung", _T)
	anak = lambda p: sorted(frappe.get_all("Jejak Proses Tabung", {"parent": p}, pluck="name"))  # noqa: E731
	assert anak(_X) == [f"{_Y}-0{i}" for i in (1, 2, 3)] and anak(_Y) == [f"{_X}-0{i}" for i in (1, 2, 3)]
	assert not frappe.db.exists("Retest Tabung", _Z) and anak(_W) == [f"{_Z}-01"]
	assert frappe.db.exists("Arsip Replikasi", {"ref_doctype": "Retest Tabung", "nama": _Z}), "Z not archived"
	assert int(frappe.db.get_single_value(STATUS, "kursor")) == k + 10

	# 3. refused pages change nothing
	k += 10
	tolak(
		"rename onto a taken name",
		halaman(k, ganti=[{"doctype": "Workstation Type", "lama": _WT_A, "baru": _WT_B}]),
		k,
		"ganti-nama",
		tanpa_tulis=True,
	)
	# the brake counts what will really be archived: rename A -> G then hapus G in one page (Workstation Types are
	# few here, so one row is over BATAS_PERSEN)
	assert arsip.lewat_batas("Workstation Type", 1), "Workstation Type has too many rows for this case"
	tolak(
		"rename then delete",
		halaman(
			k,
			hapus=[{"doctype": "Workstation Type", "nama": "Cek Salinan G"}],
			ganti=[{"doctype": "Workstation Type", "lama": _WT_A, "baru": "Cek Salinan G"}],
		),
		k,
		"batas-arsip:Workstation Type",
	)
	assert frappe.db.exists("Workstation Type", _WT_A) and not frappe.db.exists(
		"Workstation Type", "Cek Salinan G"
	)
	# a rename of a record this copy never had is a no-op: (a) created, renamed and deleted between two pulls;
	# (b) the first link of a chain whose next rename is in a later page (no rekaman for the new name here)
	frappe.db.savepoint("cek_salinan")
	sebelum = _hitung()
	for kasus, h in (
		(
			"a",
			halaman(
				k,
				hapus=[{"doctype": "Workstation Type", "nama": "Cek Salinan D"}],
				ganti=[{"doctype": "Workstation Type", "lama": _WT_C, "baru": "Cek Salinan D"}],
			),
		),
		(
			"b",
			halaman(k + 10, ganti=[{"doctype": "Workstation Type", "lama": _WT_C, "baru": "Cek Salinan D"}]),
		),
	):
		hasil = terapkan(h, int(frappe.db.get_single_value(STATUS, "kursor")))
		assert hasil.ganti_nama == [] and hasil.hapus == [], f"({kasus}) {hasil}"
		assert not frappe.db.exists("Workstation Type", "Cek Salinan D"), f"({kasus})"
	assert _hitung() == sebelum, "a rename of an absent record wrote rows"
	assert int(frappe.db.get_single_value(STATUS, "kursor")) == k + 20
	frappe.db.rollback(save_point="cek_salinan")
	# 4. the archive brake
	seratus = frappe.get_all("Retest Tabung", pluck="name", order_by="name", limit=101)
	assert len(seratus) == 101, "run bpt.setup.seed_demo first (101 retests)"
	tolak(
		"101 deletes",
		halaman(k, hapus=[{"doctype": "Retest Tabung", "nama": n} for n in seratus]),
		k,
		"batas-arsip:Retest Tabung",
		tanpa_tulis=True,
	)
	# 5. a link to nothing
	tolak(
		"missing tabung",
		halaman(k, {"Retest Tabung": [retest(_T, "T", tabung="CEK-TIDAK-ADA")]}),
		k,
		"link:Retest Tabung.tabung",
	)
	lain = frappe.db.get_value("Jejak Proses Tabung", {"parent": src}, "name")
	h = halaman(k, {"Retest Tabung": [retest(_T, "T")]})
	h["rekaman"]["Retest Tabung"][0]["jejak_proses"][0]["name"] = lain
	tolak("a child name of another parent", h, k, "anak-bentrok:Jejak Proses Tabung")
	tolak("a stale cursor", halaman(k - 1), k - 1, "kursor-lokal", tanpa_tulis=True)
	with konfig_uji(bpt_mode="tunggal"):
		try:
			terapkan(halaman(k), k)
		except periksa.HalamanDitolak:
			raise AssertionError("outside mode salinan must not reach validation") from None
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError("terapkan ran outside mode salinan")

	# 6. a BPT moved to MOR 3 (§15 item 3). The scope sync is part of the page: when it fails the page fails
	pindah = halaman(k, {"Plant Floor": [{**pf, "bpt_mor": "MOR 3"}]})
	asli_sinkron = peran.sinkron

	def sinkron_rusak(*a, **kw):
		raise RuntimeError("sinkron rusak")

	frappe.db.savepoint("cek_salinan")
	sebelum = (_hitung(), frappe.db.get_single_value(STATUS, "kursor"))
	peran.sinkron = sinkron_rusak
	try:
		terapkan(pindah, k)
	except RuntimeError:
		pass
	else:
		raise AssertionError("terapkan ignored a failing peran.sinkron")
	finally:
		peran.sinkron = asli_sinkron
		frappe.db.rollback(save_point="cek_salinan")
	assert (_hitung(), frappe.db.get_single_value(STATUS, "kursor")) == sebelum, "a failed sync left rows"
	assert frappe.db.get_value("Plant Floor", _PF, "bpt_mor") == "MOR 1", "a failed sync left the page"
	assert not peran.boleh("Plant Floor", "read", doc=_PF, user=_MOR3)

	# ... and when it works, the scope is right before any commit
	hasil = terapkan(pindah, k)
	assert hasil.struktur and hasil.plant_floor == {_PF}
	assert peran.boleh("Plant Floor", "read", doc=_PF, user=_MOR3), (
		"terapkan did not give the MOR 3 user the moved BPT inside the page"
	)
	setelah_commit(hasil)
	assert frappe.db.get_value("Alokasi Tabung", {"plant_floor": _PF}, "mor") == "MOR 3", (
		"Alokasi did not follow"
	)
