"""Gate events from a PC SPBE into the cloud: the door `bpt.kejadian.terima` (design 2026-12-29-gate-events 5.5;
contract `docs/superpowers/specs/2026-12-29-kontrak-kejadian-v1.md`).

The device checks are `spbe._jaga`'s; the call limit (`spbe.BATAS_PINTU["kejadian"]`), the named lock and the daily cap
are this door's own: a backlog after an outage must not eat the ones visits use. An item is judged alone; the newest
`revision` of an event wins. Items are committed `POTONG` at a time.

Below the door: `bersihkan` (the age limits) and the page's reads `lewat`, `semua`, `rinci` and `laporan`."""

import json
import re
import secrets
import time
from datetime import timedelta
from functools import partial
from itertools import accumulate, pairwise

import frappe
from frappe.utils import cint, getdate

from bpt import akses, cctv, ingatan, replikasi, retest, spbe, utils
from bpt import spbe as data_spbe  # the reads' `spbe` parameter hides the module

DT = "Kejadian Gate SPBE"
VERSI = 1
BATAS_KEJADIAN = 200  # items per call
BATAS_HARIAN = 5000  # new rows per SPBE per day (site config `bpt_spbe_harian_kejadian`)
DATA_MAKS = 4096
DALAM_MAKS = 5  # objects and lists one in the other, `data` itself the first
REVISI_MAKS = 2147483647  # the Int column
POTONG = 50  # items per commit
SIMPAN_HARI = 365  # an event's age limit, by its `at`
FOTO_HARI = 90  # its photos'
BATAS_BERSIH = 200  # rows a round of `bersihkan`
BATAS_DETIK = 20 * 60  # `bersihkan` starts no round after this; the next night continues
KUNCI_ITEM = frozenset(("id", "revision", "code", "at", "until", "lane", "visit_id", "data"))
DIKENAL = frozenset(
	("TAG", "PLATE", "FACE", "LOOP", "BARRIER", "HOLD", "TAILGATE", "DEVICE", "PASSAGE", "SYSTEM")
)
# who used the gate's tablet (`data`: who, name, role, ...): only Pantau SPBE's readers may read these rows
# (`akses.kondisi`/`boleh_doc`); the officers' names are not Kejadian Gate's to tell
PETUGAS = ("SIGN_IN", "SIGN_OUT", "STAFF_ACTION")
# hidden by prefix, so a staff code of a newer gate is not shown before this list knows it (leak hunt 2026-12-31)
AWALAN_PETUGAS = ("SIGN_", "STAFF_")
# the devices' own rows: Kejadian Gate's to show, so only with `data_kendaraan` (Pantau SPBE alone never shows them)
AWALAN_ALAT = ("DEVICE", "SYSTEM")
PLAT = ("pola", r"[A-Z0-9 ]{1,15}")
# who read the plate off the picture: "claude" is for our developers only (Abel 2027-01-03), so the stored `data`, which
# Pertamina and a MOR read raw too, says the neutral word and column `plate_reader` (permlevel 2, nobody's) keeps the truth
NETRAL = {"plate_by": "camera", "by": "local", "camera_by": "local"}
# PASSAGE's enumerated columns: (values, required)
PILIHAN = {
	"direction": (("IN", "OUT"), False),
	"process": (("YES", "NO", "UNKNOWN"), True),
	"opened_by": (("PASS", "HAND", "EMERGENCY", "NOT_APP", "UNKNOWN"), True),
}
# the column of a `data` key whose name Frappe cannot use (`process` would hide Meta.process)
KOLOM = {"process": "process_state"}
# columns taken from `data`; None unless the code gives them, so a new revision clears what it no longer says
DARI_DATA = (*(KOLOM.get(k, k) for k in PILIHAN), "reason", "allowed", "plate", "tag_plate", "photo_note", "plate_reader")
HARI_MAKS = 92  # days of a list or a report
PER = (10, 25, 50, 100)  # rows a page
BATAS_DAFTAR = 120  # `lewat` and `semua` calls together, per user per minute (a search reads the whole range)
SERING = "Terlalu sering memuat daftar kejadian. Coba lagi sebentar lagi."
BISA_KOSONG = ("plate", "company_name", "direction", "opened_by")  # sort keys whose empty values go last
SEKITAR_MAKS = 100  # events around one, per stretch of time
CARI_MIN = 2  # characters of a search, spaces aside
FOTO = ("foto_cctv", "foto_plat")
RAHASIA = (*FOTO, "photo_note")  # permlevel 1: that photos exist is the CCTV rule's to tell too
KOLOM_BARIS = (
	*(
		"name as id",
		"code",
		"at",
		"until",
		"lane",
		"visit_id",
		"direction",
		"process_state as process",
		"opened_by",
	),
	*("reason", "allowed", "plate", "tag_plate", "vehicle_id", "company_name", "data", *RAHASIA),
)
# what being away leaves a passing unseen: the edge itself (EDGE_GAP), then DEVICE kinds (`data.device` "<kind>:<code>")
ALAT = {"edge": "Aplikasi gate", "io": "Alat palang dan loop", "anpr": "Kamera plat"}
# the screen's words, sent to the page as `label` and used by the Excel/PDF: the only copy
SEBAB = {
	"EDGE_GAP": "catatan gate sempat terputus",  # the edge was away, or the loop could not be read
	"TURNED_BACK": "mungkin putar balik",
	"CLOSE_BEHIND": "terlalu dekat dengan truk sebelumnya",
	"PLATE_DIFFERS": "plat beda dengan data proses",
	"CAMERA_ONLY": "baru terlihat kamera saja",
	"RAISE_UNCONFIRMED": "palang tidak menjawab",
	"ARM_MAY_BE_UP": "palang mungkin masih terbuka dari sebelumnya",
	"NOT_SEEN": "tidak bisa dipastikan dari rekaman",  # the loop alone, and the recording neither shows nor excludes a vehicle
}
# reasons of an UNKNOWN: the gate looked at its recording and no truck or car set the loop off. No vehicle: in no figure
BUKAN = ("NO_VEHICLE", "MOTORCYCLE")
DICEK = "CHECKING"  # a NO that the gate's PC still compares with its recording: in no figure yet
DICEK_JAM = 2  # from `at`; after that it counts as it is: a PC that never finishes must not hide a truck
LABEL = {
	"process": {"YES": "Lewat proses", "NO": "Tanpa proses", "UNKNOWN": "Belum pasti", DICEK: "Sedang dicek", "NO_VEHICLE": "Tidak ada kendaraan", "MOTORCYCLE": "Motor"},
	"opened_by": {
		"PASS": "Otomatis dari proses",
		"HAND": "Tombol di tablet",
		"EMERGENCY": "Palang Darurat",
		"NOT_APP": "Bukan dari aplikasi",
		"UNKNOWN": "Tidak pasti",
	},
	"direction": {"IN": "Masuk", "OUT": "Keluar", "": "Arah tidak diketahui"},
	"reason": SEBAB,
	"code": {
		"PASSAGE": "Kendaraan lewat",
		"TAG": "Tag RFID terbaca",
		"PLATE": "Plat terbaca",
		"FACE": "Cek wajah",
		"LOOP": "Kendaraan di depan palang",
		"BARRIER": "Palang digerakkan",
		"HOLD": "Kendaraan ditahan",
		"TAILGATE": "Kendaraan menempel di belakang",
		"DEVICE": "Alat putus",
		"SYSTEM": "Catatan sistem",
		"SIGN_IN": "Login di tablet",
		"SIGN_OUT": "Keluar dari tablet",
		"STAFF_ACTION": "Kegiatan petugas",
	},
	"device": {**ALAT, "rfid": "Pembaca RFID", "cameras": "Kamera wajah"},
	"by": {"local": "dibaca kamera", "tag": "dari tag"},
	"action": {"open": "dibuka", "close": "ditutup"},
	"which": {"left": "palang 1", "right": "palang 2", "both": "kedua palang"},
	"face": {
		"MATCH": "wajah cocok",
		"NO_MATCH": "wajah tidak cocok",
		"NOT_LIVE": "wajah dikira foto atau layar",
		"NO_FACE": "tidak ada wajah di kamera",
		"TIMEOUT": "waktu habis",
		"NO_CANDIDATES": "belum ada AMT dengan wajah terdaftar",
	},
	"result": {"ok": "", "unconfirmed": "palang tidak menjawab", "refused": "ditolak alat"},
	"what": {
		"EDGE_GAP": "pencatatan gate berhenti",
		"EVENTS_DROPPED": "catatan lama terbuang",
		"RECORDING_MISSING": "rekaman kamera hilang",
	},
	"photo_note": {
		"WAITING": "Foto masih disiapkan PC gate.",
		"OK": "",
		"NO_PLATE": "Plat tidak kelihatan di rekaman.",
		"NO_RECORDING": "Rekaman kamera saat itu tidak ada.",
		"EXPIRED": "Foto sudah dihapus (lebih dari 90 hari).",  # `bersihkan` writes it, no PC sends it
	},
}
# why the barrier moved: who opened it, and what a vehicle passing is never opened by
LABEL["why"] = {**LABEL["opened_by"], "OVERRIDE": "izin petugas", "REVERSE": "truk mundur"}


def pastikan() -> None:
	"""Called by `setup.ensure_setup`; idempotent."""
	frappe.db.add_index(DT, ["spbe", "at"], "bpt_spbe_at")
	frappe.db.add_index(DT, ["spbe", "code", "at"], "bpt_spbe_code_at")


def _terkirim(x, sisa: int = DALAM_MAKS) -> bool:
	"""Frappe's answer (orjson) can carry `x`: nested at most `sisa` deep, no integer past 64 bits. One stored value it
	cannot carry would fail the list of every reader."""
	if type(x) is int:
		return -(2**63) <= x < 2**63
	if not isinstance(x, dict | list):
		return True
	return sisa > 0 and all(_terkirim(v, sisa - 1) for v in (x.values() if isinstance(x, dict) else x))


def _data(code: str, data) -> tuple[dict, str]:
	"""(columns from `data`, the JSON to store). `<` and `>` are stored as JSON escapes: the same data when parsed,
	no HTML in the column and nothing for Frappe's sanitiser to rewrite."""
	if type(data) is not dict or not _terkirim(data):
		raise spbe._Tolak("data-tipe")
	if code == "TAG" and data.get("tag") is not None and type(data["tag"]) is not str:
		raise spbe._Tolak("tag-tipe")
	if type(data.get("tag")) is str:
		data = {**data, "tag": data["tag"][-4:]}  # never a full EPC, whatever the code
	catatan, data = data.get("photo_note"), {k: v for k, v in data.items() if k != "photo_note"}
	claude = {k: v for k, v in NETRAL.items() if data.get(k) == "claude"}
	data |= claude
	try:
		teks = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
	except ValueError, RecursionError:
		raise spbe._Tolak("data-tipe") from None
	if not retest._utf8(teks):
		raise spbe._Tolak("teks-tidak-aman")
	if len(teks.encode()) > DATA_MAKS:
		raise spbe._Tolak("data-rentang")
	kolom = dict.fromkeys(DARI_DATA)
	if claude:
		kolom["plate_reader"] = "claude"
	if type(catatan) is str and re.fullmatch(r"[A-Z_]{1,30}", catatan):
		kolom["photo_note"] = catatan
	if code in DIKENAL:
		for k in ("plate", "tag_plate"):
			if data.get(k) is not None:
				kolom[k] = spbe._nilai(k, data[k], PLAT)
		if data.get("camera_plate") is not None:
			spbe._nilai("camera_plate", data["camera_plate"], PLAT)
	if code == "PASSAGE":
		for k, (nilai, wajib) in PILIHAN.items():
			if data.get(k) is not None:
				kolom[KOLOM.get(k, k)] = spbe._nilai(k, data[k], ("enum", nilai))
			elif wajib:
				raise spbe._Tolak(f"{k}-wajib")
		if data.get("reason") is not None:
			kolom["reason"] = spbe._teks("reason", data["reason"], 1, 40)
		if data.get("allowed") is not None:
			kolom["allowed"] = spbe._nilai("allowed", data["allowed"], ("bool", (0, 1)))
	return kolom, teks.replace("<", "\\u003c").replace(">", "\\u003e")


def periksa(k) -> dict:
	"""One item as the DocType's fields plus `id`, or `spbe._Tolak`. Writes nothing."""
	if type(k) is not dict:
		raise spbe._Tolak("kejadian-tipe")
	if not KUNCI_ITEM.issuperset(k):
		raise spbe._Tolak("field-asing")
	for kunci in ("id", "revision", "code", "at", "data"):
		if k.get(kunci) is None:
			raise spbe._Tolak(f"{kunci}-wajib")
	ambil = lambda kunci, spek: None if k.get(kunci) is None else spbe._nilai(kunci, k[kunci], spek)  # noqa: E731
	d = {
		"id": ambil("id", ("id",)),
		"revision": ambil("revision", ("int", 1, REVISI_MAKS)),
		"code": ambil("code", ("pola", r"[A-Z_]{1,30}")),
		"at": ambil("at", ("waktu",)),
		"until": ambil("until", ("waktu",)),
		"lane": ambil("lane", ("kode",)),
		"visit_id": ambil("visit_id", ("id",)),
	}
	kolom, d["data"] = _data(d["code"], k["data"])
	if kolom["reason"] in BUKAN and (kolom["plate"] or kolom["tag_plate"] or d["visit_id"]):
		kolom["reason"] = None  # a truck was read: it stays in the figures, as "Belum pasti"
	return {**d, **kolom}


def _truk(mor: str, plat: str | None) -> dict:
	"""The registered truck with this plate in the SPBE's MOR (Master SPBE), else nothing."""
	ada = plat and frappe.db.get_value(
		"Kendaraan SPBE",
		{"mor": mor, "plate_key": plat.replace(" ", ""), "deleted_at": ("is", "not set")},
		["name", "company_name"],
		as_dict=True,
		order_by="updated_at desc",
	)
	return (
		{"vehicle_id": ada.name, "company_name": ada.company_name}
		if ada
		else {"vehicle_id": None, "company_name": None}
	)


def _simpan(jaga: frappe._dict, d: dict, mor: str, penuh: bool) -> tuple[str, str | None]:
	d = dict(d)
	nama = d.pop("id")
	# a locking read of a missing id takes a gap lock, which deadlocks two SPBEs' inserts: lock existing rows only
	ada = frappe.db.exists(DT, nama) and frappe.db.get_value(
		DT, nama, ["spbe", "revision"], as_dict=True, for_update=True
	)
	if ada:
		if ada.spbe != jaga.spbe:
			return "tolak", "id-spbe-lain"  # a PC never writes another site's row
		if d["revision"] <= ada.revision:
			return "sudah", None
		# a locking read too: the snapshot's copy may predate a photo `unggah_foto` committed, and save() would blank it
		doc = frappe.get_doc(DT, nama, for_update=True)
	elif spbe._terhapus(DT, nama):
		return "sudah", None  # deleted on the cloud (bpt.hapus, bersihkan_spbe): the PC's copy must not bring it back
	elif penuh:
		return "tunda", "batas-harian"
	else:
		doc = frappe.new_doc(DT)
	if d.get("visit_id") and spbe._terhapus("Kunjungan SPBE", d["visit_id"]):
		d["visit_id"] = None  # `hapus` unlinked it; a later revision must not link a visit that is gone
	doc.update({**d, **_truk(mor, d["plate"] or d["tag_plate"]), "spbe": jaga.spbe, "received_at": frappe.utils.now_datetime()})
	doc.flags.bpt_kejadian = True
	if ada:
		doc.save(ignore_permissions=True)
		return "diperbarui", None
	doc.insert(ignore_permissions=True, set_name=nama)
	return "baru", None


def _gema(k) -> str | None:
	"""The item's id, echoed only when well-shaped."""
	x = k.get("id") if type(k) is dict else None
	return x if type(x) is str and spbe.POLA_ID.fullmatch(x) else None


def _satu(jaga: frappe._dict, k, mor: str, depan, penuh: bool) -> dict:
	"""One item in its own savepoint: {id, hasil, alasan?}. A deadlock passes up: it undid the whole chunk."""
	gema = _gema(k)
	try:
		d = periksa(k)
		if max(d["at"], d["until"] or d["at"]) > depan:
			return {"id": gema, "hasil": "tunda", "alasan": "waktu-depan"}
		sp = f"bpt_kejadian_{secrets.token_hex(6)}"
		frappe.db.savepoint(sp)
		try:
			hasil, alasan = _simpan(jaga, d, mor, penuh)
			frappe.db.release_savepoint(sp)
		except frappe.UniqueValidationError, frappe.DuplicateEntryError:
			frappe.db.rollback(save_point=sp)
			hasil, alasan = "tunda", "bentrok"
		except frappe.QueryDeadlockError:
			raise
		except frappe.ValidationError:
			frappe.db.rollback(save_point=sp)
			hasil, alasan = "tolak", "validasi"
	except spbe._Tolak as e:
		hasil, alasan = "tolak", e.kode
	return {"id": gema, "hasil": hasil, **({"alasan": alasan} if alasan else {})}


def _kunci_harian(kode: str) -> str:
	return frappe.cache.make_key(f"bpt_kejadian_harian:{kode}:{frappe.utils.today()}")


def _versi(kode: str) -> str:
	"""The report's cache version of an SPBE (`ingatan.versi`)."""
	return f"kejadian:{kode}"


def _potong(jaga: frappe._dict, items: list, mor: str, maks: int) -> list[dict]:
	"""`POTONG` items and one commit, tried again whole after a deadlock (it rolled every one of them back)."""
	kunci = _kunci_harian(jaga.spbe)
	depan = frappe.utils.now_datetime() + timedelta(minutes=spbe.MENIT_MAJU)
	for coba in range(1, retest.TRIES + 1):
		try:
			harian, baru, hasil = int(frappe.cache.get(kunci) or 0), 0, []
			for k in items:
				hasil.append(_satu(jaga, k, mor, depan, harian + baru >= maks))
				baru += hasil[-1]["hasil"] == "baru"
			# per chunk, so a later chunk that raises cannot silence rows already committed
			if any(h["hasil"] in ("baru", "diperbarui") for h in hasil):
				# at the commit too, and first: the refetch it asks for reads the new figures
				frappe.db.after_commit.add(lambda: ingatan.naikkan(_versi(jaga.spbe)))
				utils.publish_spbe(jaga.spbe, kejadian=True)  # sent at the commit
			frappe.db.commit()
		except frappe.QueryDeadlockError:
			frappe.db.rollback()
			time.sleep(0.05 * coba)
			continue
		if baru:
			frappe.cache.incrby(kunci, baru)
			frappe.cache.expire(kunci, spbe.DETIK_HARIAN)
		return hasil
	return [{"id": _gema(k), "hasil": "tunda", "alasan": "bentrok"} for k in items]


def proses(jaga: frappe._dict, items: list) -> list[dict]:
	"""The batch after the envelope, under the SPBE's lock: one `{id, hasil, alasan?}` per item, in order."""
	mulai = time.monotonic()
	maks = spbe._angka_config("bpt_spbe_harian_kejadian", BATAS_HARIAN)
	if maks is None:
		replikasi.tolak_terbatas("kejadian:harian-config", user=jaga.user)
	mor = frappe.db.get_value("SPBE", jaga.spbe, "mor")
	hasil = []
	for awal in range(0, len(items), POTONG):
		hasil += _potong(jaga, items[awal : awal + POTONG], mor, maks)
	frappe.clear_messages()
	jumlah = {
		h: sum(x["hasil"] == h for x in hasil) for h in ("baru", "diperbarui", "sudah", "tolak", "tunda")
	}
	spbe.audit(
		aksi="kejadian",
		id=jaga.id,
		user=jaga.user,
		spbe=jaga.spbe,
		**jumlah,
		ms=round((time.monotonic() - mulai) * 1000),
	)
	return hasil


def bersihkan() -> dict:
	"""Daily (hooks, long queue): an event older than a year goes with its photos, photos older than 90 days go alone,
	both by the event's `at`. In bulk and without Deleted Document: the PC keeps 90 days, so none of it comes back.
	A round of `BATAS_BERSIH` rows is committed with its files before the next, so an interrupted run strands at most
	one round's. Answers {"foto": files, "baris": events}."""
	hasil = {"foto": 0, "baris": 0}
	if replikasi.mode() not in ("tunggal", "sumber"):
		return hasil
	kini = frappe.utils.now_datetime()
	batas, batas_foto = kini - timedelta(days=SIMPAN_HARI), kini - timedelta(days=FOTO_HARI)
	selesai = time.monotonic() + BATAS_DETIK
	while time.monotonic() < selesai and (putaran := _putaran(batas, batas_foto)):
		hasil = {k: hasil[k] + putaran[k] for k in hasil}
	if any(hasil.values()):
		spbe.audit(aksi="kejadian-bersih", **hasil)
	return hasil


def _putaran(batas, batas_foto) -> dict | None:
	"""One committed round of `bersihkan`; None when nothing is left."""
	tua = frappe.get_all(DT, {"at": ("<", batas)}, pluck="name", order_by="at", limit=BATAS_BERSIH)
	berfoto = []
	if sisa := BATAS_BERSIH - len(tua):  # limit 0 would mean no limit
		berfoto = frappe.get_all(
			DT,
			filters=[["at", "<", batas_foto], ["at", ">=", batas]],
			or_filters={"foto_cctv": ("is", "set"), "foto_plat": ("is", "set")},
			pluck="name",
			order_by="at",
			limit=sisa,
		)
	semua = tua + berfoto
	if not semua:
		return None
	foto = _lepas_foto(semua)
	if berfoto:
		kosong = {"foto_cctv": None, "foto_plat": None, "photo_note": "EXPIRED"}
		frappe.db.set_value(DT, {"name": ("in", berfoto)}, kosong, update_modified=False)
	if tua:
		frappe.db.delete(DT, {"name": ("in", tua)})
	frappe.db.commit()
	return {"foto": foto, "baris": len(tua)}


def _lepas_foto(nama: list, dt: str = DT) -> int:
	"""Commit, lock these events (or `dt`'s rows, bpt.wajah_gagal), and delete their photos' File rows (the files after
	the next commit); how many."""
	# a fresh snapshot, then the rows locked (by name: `unggah_foto` takes the same lock), so no photo lands unseen
	frappe.db.commit()
	frappe.db.sql(f"select name from `tab{dt}` where name in %s for update", (nama,))
	berkas = frappe.get_all("File", {"attached_to_doctype": dt, "attached_to_name": ("in", nama)}, ["*"])
	if berkas:
		frappe.db.delete("File", {"name": ("in", [f.name for f in berkas])})
		frappe.db.after_commit.add(partial(_buang_berkas, [frappe.get_doc({**f, "doctype": "File"}) for f in berkas]))
	return len(berkas)


def hapus_spbe(kode: str) -> int:
	"""Every event of one SPBE with its photos (`bersihkan_spbe`, `hapus`); how many. A round of `BATAS_BERSIH` rows is
	committed before the next: by document, tens of thousands of them outlast a request. IT COMMITS, so call it before
	the caller's own transaction; an interrupted run has lost whole rounds only and a rerun takes the rest. Each row
	leaves a Deleted Document without its content (nothing to restore): a PC's late resend still answers `sudah`."""
	n = 0
	while nama := frappe.get_all(DT, {"spbe": kode}, pluck="name", order_by="at", limit=BATAS_BERSIH):
		_lepas_foto(nama)
		kini, oleh = frappe.utils.now_datetime(), frappe.session.user
		frappe.db.bulk_insert(
			"Deleted Document",
			["name", "creation", "modified", "owner", "modified_by", "deleted_doctype", "deleted_name"],
			[(frappe.generate_hash(length=20), kini, kini, oleh, oleh, DT, x) for x in nama],
		)
		frappe.db.delete(DT, {"name": ("in", nama)})
		frappe.db.after_commit.add(lambda: ingatan.naikkan(_versi(kode)))
		frappe.db.commit()
		n += len(nama)
	return n


def _buang_berkas(berkas: list) -> None:
	"""The removed File rows' files off the disk, but not one whose content another File row still holds (a visit's,
	another SPBE's): one query for the round, not Frappe's scan per file (`content_hash` has no index)."""
	hash_ = [f.content_hash for f in berkas if f.content_hash]
	dipakai = set(frappe.get_all("File", {"content_hash": ("in", hash_)}, pluck="content_hash"))
	for f in berkas:
		if f.content_hash and f.content_hash not in dipakai:
			try:
				f.delete_file_data_content()
			except OSError as e:
				spbe.audit(aksi="kejadian-bersih-gagal", berkas=f.file_url if f.attached_to_doctype == DT else None, sebab=type(e).__name__)


# untyped parameters, as spbe.kirim: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def terima(versi=None, kejadian=None, **kwargs):
	from bpt import perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, _terima, versi, kejadian)


def _terima(versi, kejadian):
	"""Inside `perangkat._tanpa_galat`: our refusals pass, anything else is cut to a 417."""
	jaga = spbe._jaga("kejadian")
	if not spbe._kiriman_sah(versi, kejadian) or len(kejadian) > BATAS_KEJADIAN:
		spbe._tolak_parameter(jaga, "kejadian")
	kunci, dipegang = retest.nama_kunci("kejadian:" + jaga.spbe), False
	try:
		# committed first, so the lock's holder sees what this SPBE's last batch committed
		frappe.db.commit()
		if not retest._ambil_kunci(kunci):
			replikasi.audit_terbatas(
				"kejadian-sibuk", jaga.user, hasil="sibuk", id=jaga.id, user=jaga.user, spbe=jaga.spbe
			)
			frappe.local.response.http_status_code = 503
			return {"versi": VERSI, "id": jaga.id, "kode": "sibuk", "hasil": []}
		dipegang = True
		hasil = proses(jaga, kejadian)
		frappe.db.commit()
	finally:
		if dipegang:
			retest._lepas_kunci(kunci)
	return {"versi": VERSI, "id": jaga.id, "hasil": hasil}


# ---------- the page's reads and the report's figures (design 5.5, 5.7) ----------


def jaga_salinan() -> None:
	"""The events stay on the cloud: a copy would answer "no vehicles" (the page is shut there too, `blokir.HALAMAN_MODE`)."""
	if replikasi.salinan_atau_asing():
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)


def _pilih(spbe) -> tuple[list, str | None]:
	"""(the SPBEs the user reads, the asked one among them; the first without a choice, None for a foreign one)."""
	jaga_salinan()
	akses.wajib("data_kendaraan")
	if not set(frappe.get_roles()) & set(data_spbe.PERAN_DATA):
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	daftar = frappe.get_list(
		"SPBE", fields=["name", "nama_spbe", "mor"], order_by="name asc", limit_page_length=0
	)
	if spbe in (None, ""):
		return daftar, daftar[0].name if daftar else None
	return daftar, spbe if isinstance(spbe, str) and spbe in {s.name for s in daftar} else None


def _rentang(dari, sampai) -> tuple:
	"""(first, last day): today by default, a reversed range swapped, a long one cut to its last `HARI_MAKS` days."""
	try:
		sampai = getdate(sampai or frappe.utils.today())
		dari = getdate(dari or sampai)
		sah = all(2000 <= d.year < 2100 for d in (dari, sampai))
	except Exception:
		sah = False
	if not sah:
		frappe.clear_messages()
		frappe.throw("Tanggal tidak sah.")
	dari, sampai = min(dari, sampai), max(dari, sampai)
	return max(dari, sampai - timedelta(days=HARI_MAKS - 1)), sampai


def _kunci_batas(user: str) -> str:
	return frappe.cache.make_key(f"bpt_kejadian_daftar:{user}")


def _dicek(spbe: str | None) -> list:
	"""The passings of one SPBE that are `DICEK` now. The gate's CCTV photo ends WAITING before the recording is
	compared, so its `checking` counts too; `_data` stores the JSON without spaces."""
	kini = frappe.utils.now_datetime()
	return frappe.db.sql_list(
		f"select name from `tab{DT}` where spbe = %s and code = 'PASSAGE' and `at` >= %s and process_state = 'NO'"
		" and (photo_note = 'WAITING' or data like %s)",
		(spbe, kini - timedelta(hours=DICEK_JAM), '%"checking":true%'),
	)


def _keadaan(r: dict, dicek) -> dict:
	"""A row with the state the screens show as its `process`: the gate's own, or `DICEK`, or one of `BUKAN` (nothing
	passed, so nothing about the barrier)."""
	if r.process == "UNKNOWN" and r.reason in BUKAN:
		r.update(process=r.reason, reason=None, opened_by=None)
	elif r.process == "NO" and r.id in dicek:
		r.process = DICEK
	return r


def _saring_keadaan(process, dicek: list) -> list:
	"""The filters of one of `_keadaan`'s states."""
	if process in BUKAN:
		return [["process_state", "=", "UNKNOWN"], ["reason", "=", process]]
	if process == DICEK:
		return [["name", "in", dicek or [""]]]
	return [
		["process_state", "=", process],
		*([["name", "not in", dicek]] if process == "NO" and dicek else []),
		*([["reason", "not in", BUKAN]] if process == "UNKNOWN" else []),
	]


def _daftar(spbe, dari, sampai, saring: dict, cari, urut, turun, mulai, per, kolom: tuple) -> dict:
	"""One page of the events in the range. `saring` {column: value}, empty values left out; `kolom` the columns only
	this list has, which are also its extra sort keys."""
	daftar, pilih = _pilih(spbe)
	if not cctv._batas(frappe.session.user, _kunci_batas(frappe.session.user), BATAS_DAFTAR):
		frappe.throw(SERING)
	dari, sampai = _rentang(dari, sampai)
	hasil = {
		"baris": [],
		"total": 0,
		"spbe": daftar,
		"dari": str(dari),
		"sampai": str(sampai),
		"boleh_foto": False,
		"label": LABEL,
	}
	if not pilih:
		return hasil
	hasil["boleh_foto"] = lihat = cctv.boleh_lihat(pilih)
	if not akses.boleh("pantau_spbe"):  # no choice for rows this user never gets
		hasil["label"] = {**LABEL, "code": {k: v for k, v in LABEL["code"].items() if k not in PETUGAS}}
	dicek, proses_ = _dicek(pilih), saring.pop("process_state", None)
	filters = [
		["spbe", "=", pilih],
		["at", ">=", f"{dari} 00:00:00"],
		["at", "<", f"{sampai + timedelta(days=1)} 00:00:00"],
		*([k, "=", v] for k, v in saring.items() if v),
		*(_saring_keadaan(proses_, dicek) if proses_ else []),
		*([["reason", "not in", BUKAN]] if saring.get("opened_by") else []),  # their barrier is not shown
	]
	atau = None
	if len(kunci := _rapat(cari)) >= CARI_MIN:
		atau = []
		for k in ("plate", "tag_plate", "company_name"):
			ada = frappe.get_list(
				DT, filters=filters, pluck=k, distinct=True, order_by=k, limit_page_length=0
			)
			if cocok := [x for x in ada if kunci in _rapat(x)]:
				atau.append([k, "in", cocok])
		if not atau:
			return hasil
	urutan = {k: KOLOM.get(k, k) for k in ("at", "plate", "company_name", *kolom)}
	arah = "desc" if cint(turun) else "asc"
	per = cint(per)
	kolom_urut, urutan = urutan.get(urut, "at"), f"{urutan.get(urut, 'at')} {arah}, at {arah}, name {arah}"
	isi = []
	if kolom_urut in BISA_KOSONG:  # 1 with a value, else 0; not on the default sort, which the index already gives
		isi = [{"IFNULL": [{"LOCATE": ["''", {"NULLIF": [kolom_urut, "''"]}]}, 0], "as": "ada_isi"}]
		urutan = f"ada_isi desc, {urutan}"
	baris = frappe.get_list(
		DT,
		filters=filters,
		or_filters=atau,
		fields=[*KOLOM_BARIS, *isi],
		order_by=urutan,
		limit_start=min(max(cint(mulai), 0), 10**9),
		limit_page_length=per if per in PER else PER[1],
	)
	total = frappe.get_list(DT, filters=filters, or_filters=atau, fields=[{"COUNT": "name", "as": "n"}])[0].n
	return {**hasil, "baris": [_baris(_keadaan(r, dicek), lihat) for r in baris], "total": total}


def _rapat(teks) -> str:
	"""For the search: a plate matches with or without its spaces."""
	return re.sub(r"\s+", "", teks).upper() if isinstance(teks, str) else ""


def _baris(r: dict, lihat: bool) -> dict:
	"""A row as the page gets it: `data` parsed, the photos and their note blank without the CCTV right."""
	r.pop("ada_isi", None)
	return {**r, "data": json.loads(r.data or "{}"), **({} if lihat else dict.fromkeys(RAHASIA))}


# `per`, `turun` and `mulai` untyped: a bad one falls back instead of raising a dialog
@frappe.whitelist(methods=["GET"])
def lewat(
	spbe: str | None = None, dari: str | None = None, sampai: str | None = None, process: str | None = None,
	opened_by: str | None = None, cari: str | None = None, urut: str = "at", turun=1, mulai=0, per=25,
) -> dict:  # fmt: skip
	"""The vehicles that went through (`PASSAGE`) at one SPBE."""
	saring = {"code": "PASSAGE", "process_state": process, "opened_by": opened_by}
	return _daftar(spbe, dari, sampai, saring, cari, urut, turun, mulai, per, ("process", "direction", "opened_by"))


@frappe.whitelist(methods=["GET"])
def semua(
	spbe: str | None = None, dari: str | None = None, sampai: str | None = None, code: str | None = None,
	cari: str | None = None, urut: str = "at", turun=1, mulai=0, per=25,
) -> dict:  # fmt: skip
	"""Every event at one SPBE."""
	return _daftar(spbe, dari, sampai, {"code": code}, cari, urut, turun, mulai, per, ("code",))


@frappe.whitelist(methods=["GET"])
def rinci(id: str) -> dict:
	"""One event, its photos and its visit's (`foto` empty without the CCTV right), and the SPBE's events around it: from
	2 minutes before to 2 after, of a long event (over 4 minutes) its two ends only. `terpotong`: some were left out."""
	jaga_salinan()
	if not any(akses._lolos(f) for f in ("data_kendaraan", "pantau_spbe")):
		frappe.throw(akses.TOLAK, frappe.PermissionError)
	kolom = [k for k in KOLOM_BARIS if k not in RAHASIA]
	ada = isinstance(id, str) and frappe.get_list(
		DT, filters=[["name", "=", id]], fields=[*kolom, "spbe", *RAHASIA], limit_page_length=1
	)
	if not ada:
		return {"kejadian": None, "foto": {}, "sekitar": [], "terpotong": False, "label": LABEL}
	r = ada[0]
	gambar, foto = {k: r.pop(k, None) for k in RAHASIA}, {}
	if cctv.boleh_lihat(r.spbe):
		kunjungan = r.visit_id and frappe.get_list(
			"Kunjungan SPBE",
			filters={"name": r.visit_id, "spbe": r.spbe, **data_spbe.HIDUP},
			fields=list(data_spbe.FOTO),
			limit_page_length=1,
		)
		k = kunjungan[0] if kunjungan else {}
		foto = {
			"cctv": gambar["foto_cctv"],
			"plat": gambar["foto_plat"],
			"kunjungan_masuk": k.get("foto_masuk"),
			"kunjungan_keluar": k.get("foto_keluar"),
		}
		r.photo_note = gambar["photo_note"]
	jeda, akhir = timedelta(minutes=2), max(r.until or r.at, r.at)
	panjang = akhir - r.at > 2 * jeda

	def di(*waktu, maks):
		return frappe.get_list(
			DT,
			filters=[["spbe", "=", r.spbe], ["name", "!=", r.id], *(["at", *w] for w in waktu)],
			fields=kolom,
			order_by="at asc, name asc",
			limit_page_length=maks,
		)

	ujung = ((r.at - jeda, r.at), (akhir, akhir + jeda)) if panjang else ((r.at - jeda, akhir + jeda),)
	sekitar, terpotong = [], bool(panjang and di((">", r.at), ("<", akhir), maks=1))
	for a, b in ujung:
		ada = di((">=", a), ("<=", b), maks=SEKITAR_MAKS + 1)
		terpotong |= len(ada) > SEKITAR_MAKS
		sekitar += ada[:SEKITAR_MAKS]
	dicek = _dicek(r.spbe)
	urai = lambda x: {**_keadaan(x, dicek), "data": json.loads(x.data or "{}")}  # noqa: E731
	if pembaca := _pembaca(r):
		r.pembaca = pembaca
	return {
		"kejadian": urai(r),
		"foto": foto,
		"sekitar": [urai(x) for x in sekitar],
		"terpotong": terpotong,
		"label": LABEL,
	}


def _pembaca(r: dict) -> str | None:
	"""Which model read the plate off the picture, in words, for our developers only (`NETRAL`)."""
	d = json.loads(r.data or "{}")
	if "System Manager" not in frappe.get_roles() or not (
		d.get("camera_by") or d.get("plate_by") == "camera" or (r.code == "PLATE" and d.get("by") == "local")
	):
		return None
	return "Claude" if frappe.db.get_value(DT, r.id, "plate_reader") == "claude" else "Model lokal"


@frappe.whitelist(methods=["GET"])
def laporan(spbe: str | None = None, dari: str | None = None, sampai: str | None = None) -> dict:
	"""The report's figures for one SPBE, cached per SPBE and dates (bpt/ingatan.py) once the scope is judged: they hold
	no photo, so every reader of the SPBE shares one answer, until an event is stored (`_versi`) or for a minute. What
	depends on the clock and on the PC's last report is worked out on every call (`_lengkapi`)."""
	pilih = _pilih(spbe)[1]
	dari, sampai = _rentang(dari, sampai)
	if not pilih:
		return _hitung(None, dari, sampai)  # `spbe = NULL` matches nothing: the same shape, all zero
	bagian = [pilih, ingatan.versi(_versi(pilih)), dari, sampai]
	return _lengkapi(ingatan.ingat("kejadian", bagian, lambda: _angka(pilih, dari, sampai)), dari, sampai)


def _hitung(spbe: str | None, dari, sampai) -> dict:
	"""`laporan`'s answer without the cache; the caller has judged the scope."""
	return _lengkapi(_angka(spbe, dari, sampai), dari, sampai)


def _angka(spbe: str | None, dari, sampai) -> dict:
	"""The figures the events alone decide (without `BUKAN` and `DICEK`), and the outages (`putus`) for `_lengkapi`. The SQL holds only `spbe`."""
	awal = frappe.utils.get_datetime(f"{dari} 00:00:00")
	lama = timedelta(days=(sampai - dari).days + 1)
	v = {"spbe": spbe, "awal": awal, "akhir": awal + lama, "bukan": BUKAN, "dicek": _dicek(spbe) or [""]}
	TANPA = "process_state = 'NO'"
	PROSES = "sum(process_state = 'YES') proses, sum(process_state = 'NO') tanpa, sum(process_state = 'UNKNOWN') belum"

	def baca(kolom, syarat="1=1", ekor="", v=v):
		return frappe.db.sql(
			f"select {kolom} from `tab{DT}` where spbe = %(spbe)s and code = 'PASSAGE' and `at` >= %(awal)s"
			f" and `at` < %(akhir)s and not (process_state = 'UNKNOWN' and ifnull(reason, '') in %(bukan)s)"
			f" and name not in %(dicek)s and {syarat} {ekor}",
			v,
			as_dict=True,
		)

	def kartu(v):
		r = baca(
			f"count(*) total, {PROSES}, sum({TANPA} and ifnull(vehicle_id, '') != '') tanpa_terdaftar", v=v
		)[0]
		return {k: cint(n) for k, n in r.items()}

	tiga = lambda r: {k: cint(r.get(k)) for k in ("proses", "tanpa", "belum")}  # noqa: E731
	per_jam = dari == sampai
	n = 24 if per_jam else lama.days
	ember = {
		cint(r.i): r
		for r in baca(
			f"{'hour(`at`)' if per_jam else 'datediff(`at`, %(awal)s)'} i, {PROSES}", ekor="group by i"
		)
	}
	cara = {r.k: r.n for r in baca("opened_by k, count(*) n", TANPA, "group by opened_by")}
	jam = {r.k: r.n for r in baca("hour(`at`) k, count(*) n", TANPA, "group by k")}
	arah = {r.k: r for r in baca(f"ifnull(direction, '') k, {PROSES}", ekor="group by k")}
	hasil_kartu = kartu(v)
	teratas = baca(
		# the company of the plate's newest row that has one: a datetime(6) prints as 26 characters
		"plate, substr(max(concat(`at`, nullif(company_name, ''))), 27) company_name, max(ifnull(vehicle_id, '') != '') terdaftar,"
		" count(*) n, max(`at`) terakhir",
		f"{TANPA} and plate != ''",
		"group by plate order by n desc, terakhir desc, plate limit 20",
	)
	return {
		"spbe": spbe,
		"dari": str(dari),
		"sampai": str(sampai),
		"per": "jam" if per_jam else "hari",
		"kartu": hasil_kartu,
		"banding": kartu({**v, "awal": awal - lama, "akhir": awal}),
		"deret": [
			{
				"label": f"{i:02d}.00" if per_jam else str(dari + timedelta(days=i)),
				**tiga(ember.get(i, {})),
			}
			for i in range(n)
		],
		"cara": {k: cara.get(k, 0) for k in ("HAND", "EMERGENCY", "NOT_APP", "UNKNOWN")},
		"jam": [jam.get(j, 0) for j in range(24)],
		"arah": {k: tiga(arah.get(k, {})) for k in ("IN", "OUT", "")},
		"sebab": baca(
			"ifnull(reason, '') reason, count(*) n",
			"process_state = 'UNKNOWN'",
			"group by 1 order by n desc, 1",
		),
		"teratas": [{**t, "terdaftar": bool(t.terdaftar)} for t in teratas],
		"tanpa_plat": baca("count(*) n", f"{TANPA} and ifnull(plate, '') = ''")[0].n,
		"putus": _putus(v),
	}


def _rentang_putus(v: dict) -> list:
	"""The outages that touch the range, not clipped: {at, until, alat (kind), kode (the device's own code)}. One may have
	begun before the range; `until` is the device's next row when its end was lost, None while it is still down.
	shortcut: reads all of an SPBE's DEVICE and SYSTEM rows up to the range's end (a year kept), an index on `until`
	when an unsteady device makes that slow."""
	return frappe.db.sql(
		f"""select * from (
			select `at`, if(code = 'DEVICE', ifnull(`until`, lead(`at`) over (
					partition by code, json_value(data, '$.device') order by `at`)), `until`) `until`,
				if(code = 'SYSTEM', if(json_value(data, '$.what') = 'EDGE_GAP', 'edge', ''),
					substring_index(json_value(data, '$.device'), ':', 1)) alat,
				if(code = 'DEVICE' and locate(':', json_value(data, '$.device')) > 0,
					substr(json_value(data, '$.device'), locate(':', json_value(data, '$.device')) + 1), '') kode
			from `tab{DT}` where spbe = %(spbe)s and code in ('DEVICE', 'SYSTEM') and `at` < %(akhir)s
		) p where `until` is null or `until` > %(awal)s""",
		v,
		as_dict=True,
	)


def _putus(v: dict) -> dict:
	"""{kind in `ALAT`: its outages in the range, merged}. An open one runs to the range's end here, to now in
	`_lengkapi`."""
	per_alat = {}
	for r in _rentang_putus(v):
		a, b = max(r.at, v["awal"]), min(r.until or v["akhir"], v["akhir"])
		if r.alat in ALAT and a < b:
			per_alat.setdefault(r.alat, []).append((a, b))
	return {k: _gabung(x) for k, x in per_alat.items()}


def _pc(spbe: str | None) -> dict | None:
	"""The SPBE's PC SPBE by CCTV Gate's rule (`perangkat.MENIT_BASI`): its last report, and whether it went quiet."""
	p = spbe and cctv._pc([spbe]).get(spbe)
	return {"lapor": p["terakhir"], "basi": p["status"] != "online"} if p else None


def _lengkapi(d: dict, dari, sampai) -> dict:
	"""`_angka` with what is true only now: since when the gate records (`sejak`, None: never; `utuh`: since before the
	comparison period, else that comparison is a part), the PC's state, and the minutes in which nobody was looking (the union of the
	outages, clipped to now), in all, per bucket and per kind. A PC gone quiet has not sent its own EDGE_GAP yet, so the
	time since its last report counts as the gate application being away, in every range that overlaps it."""
	kini = frappe.utils.now_datetime()
	awal = frappe.utils.get_datetime(f"{dari} 00:00:00")
	batas = min(awal + timedelta(days=(sampai - dari).days + 1), kini)
	pc, putus = _pc(d["spbe"]), dict(d["putus"])
	sejak = d["spbe"] and frappe.db.sql(f"select min(`at`) from `tab{DT}` where spbe = %s", d["spbe"])[0][0]
	if pc and pc["basi"] and pc["lapor"] and (diam := max(frappe.utils.get_datetime(pc["lapor"]), awal)) < batas:
		putus["edge"] = _gabung([*putus.get("edge", []), (diam, batas)])
	putus = {k: [(a, min(b, batas)) for a, b in x if a < batas] for k, x in putus.items()}
	lebar = timedelta(hours=1) if d["per"] == "jam" else timedelta(days=1)
	ember = [timedelta()] * len(d["deret"])
	for a, b in _gabung(x for rentang in putus.values() for x in rentang):
		while a < b:
			i = (a - awal) // lebar
			ujung = min(b, awal + (i + 1) * lebar)
			ember[i] += ujung - a
			a = ujung
	menit = lambda t: round(t.total_seconds() / 60)  # noqa: E731
	jumlah = lambda x: sum(x, timedelta())  # noqa: E731
	# the running total is what is rounded, so the buckets add up to `buta_menit`
	sampai_ember = [0, *(menit(t) for t in accumulate(ember))]
	alat = [{"alat": nama, "menit": menit(jumlah(b - a for a, b in putus.get(k, [])))} for k, nama in ALAT.items()]
	return {
		**{k: v for k, v in d.items() if k != "putus"},
		"deret": [{**r, "buta": b - a} for r, (a, b) in zip(d["deret"], pairwise(sampai_ember), strict=True)],
		"buta_menit": sampai_ember[-1],
		"buta": [x for x in alat if x["menit"]],
		"pc": pc,
		"sejak": sejak,
		"utuh": bool(sejak and sejak <= awal - timedelta(days=(sampai - dari).days + 1)),
		"label": LABEL,
	}


def _gabung(rentang) -> list:
	"""Overlapping (start, end) pairs merged."""
	hasil = []
	for a, b in sorted(rentang):
		if hasil and a <= hasil[-1][1]:
			hasil[-1] = (hasil[-1][0], max(hasil[-1][1], b))
		else:
			hasil.append((a, b))
	return hasil


# ---------- checks ----------


def isi_uji(kode: str, mor: str = "MOR 3", baru: int = 0) -> dict:
	"""Sample gate events of a test SPBE (`SPBE-UJI...`) for `tools/kejadian_desk.mjs`, through `proses` with a hand-made
	`jaga`; the guards are `spbe.isi_uji`'s (mode tunggal, a dev site). Its old events go first; then 40 days of passings,
	yesterday the busiest with two outages and one passing with photos, today none. A company name and an unknown code's
	`data` hold HTML, four events hold values of an odd type. With `baru` nothing goes and one passing of now is stored, as a PC sends one. Committed.
	bench --site bpt.localhost execute bpt.kejadian.isi_uji --kwargs "{'kode': 'SPBE-UJI3'}" """
	import uuid

	from bpt.spbe_live import _foto

	assert str(kode).startswith("SPBE-UJI"), "it deletes the SPBE's events: a test SPBE only"
	jaga = data_spbe._jaga_uji(kode, mor)
	kini = frappe.utils.now_datetime().replace(microsecond=0)
	kejadian = []

	def catat(code, at, until=None, lane="IN-1", **data):
		kejadian.append(
			{
				"id": str(uuid.uuid4()), "revision": 1, "code": code, "at": data_spbe._iso(at), "until": until and data_spbe._iso(until),
				"lane": lane, "data": data,
			}
		)  # fmt: skip
		return kejadian[-1]["id"]

	def lewat_(at, i, plate, **data):
		proses_, buka, sebab = (
			("NO", "HAND", None), ("YES", "PASS", None), ("NO", "NOT_APP", None), ("NO", "EMERGENCY", None),
			("UNKNOWN", "UNKNOWN", "CLOSE_BEHIND"), ("NO", "UNKNOWN", None), ("YES", "PASS", None),
		)[i % 7]  # fmt: skip
		return catat("PASSAGE", at, at + timedelta(seconds=15), direction=("IN", "OUT", "IN", "OUT", None)[i % 5],
			process=proses_, opened_by=buka, reason=sebab, plate=plate,
			**({"seen_by": ["loop", "camera", "tag"], "plate_by": "camera"} if proses_ == "UNKNOWN" else {}), **data)  # fmt: skip

	def simpan():
		tolak = [h for h in proses(jaga, kejadian) if h["hasil"] != "baru"]
		assert not tolak, f"isi_uji refused: {tolak[:3]}"

	if cint(baru):
		plat = f"B {secrets.randbelow(9000) + 1000} KJG"
		nama = lewat_(kini, 0, plat)
		simpan()
		return {"id": nama, "plat": plat}
	truk = {"mor": mor, "deleted_at": ("is", "not set"), "company_name": ("is", "set")}
	if not frappe.db.exists("Kendaraan SPBE", truk):
		data_spbe.isi_uji(kode, mor)
	terdaftar = frappe.get_all("Kendaraan SPBE", truk, pluck="plate_display", order_by="name", limit=4)
	plat = [*terdaftar, "Z 1 TAMU", "D 4411 ABC", None]
	berkas = frappe.get_all("File", {"attached_to_doctype": DT, "attached_to_name": ("in", frappe.get_all(DT, {"spbe": kode}, pluck="name"))}, pluck="name")
	if berkas:
		frappe.db.delete("File", {"name": ("in", berkas)})  # the shared sample files stay on disk (`_foto`)
	frappe.db.delete(DT, {"spbe": kode})
	frappe.cache.delete(_kunci_harian(kode))
	awal = frappe.utils.get_datetime(kini.date()) - timedelta(days=1)
	for h in range(1, 40):
		for i in range(3):
			lewat_(awal - timedelta(days=h) + timedelta(hours=7 + 3 * i, minutes=h), h + i, plat[(h + i) % len(plat)])
	kemarin = [
		lewat_(awal + timedelta(hours=6 + i // 3, minutes=17 * (i % 3), seconds=i), i, plat[i % len(plat)], photo_note="OK")
		for i in range(36)
	]
	dekat = awal + timedelta(hours=6)
	catat("TAG", dekat - timedelta(seconds=40), tag="E28011700000020F9F3A", plate=plat[0])
	catat("PLATE", dekat - timedelta(seconds=20), plate=plat[0], by="local")
	catat("LOOP", dekat - timedelta(seconds=15), dekat + timedelta(seconds=15), None, lanes=["IN-1"], unsure=False)
	catat("BARRIER", dekat - timedelta(seconds=5), action="open", which="left", why="HAND", result="ok")
	catat("HOLD", dekat + timedelta(seconds=30), hold="FACE_MISMATCH")
	petugas = {"who": "SPV-001", "name": "Petugas Uji", "role": "Petugas Gate"}
	catat("SIGN_IN", awal + timedelta(hours=5, minutes=50), None, None, result="wrong", **petugas)
	catat("SIGN_IN", awal + timedelta(hours=5, minutes=51), None, None, result="ok", **petugas)
	catat("STAFF_ACTION", awal + timedelta(hours=6, minutes=2), what="SCAN", **petugas)
	catat("STAFF_ACTION", awal + timedelta(hours=8), None, None, what="VEHICLE", act="ADD", **petugas)
	catat("SIGN_OUT", awal + timedelta(hours=13, minutes=51), None, None, **petugas)
	catat("DEVICE", awal + timedelta(hours=10), awal + timedelta(hours=12), None, device="io:RELAY-1")
	catat("DEVICE", awal + timedelta(hours=13), awal + timedelta(hours=13, minutes=10), None, device="anpr:IN-1")
	jahat = "<img src=x onerror=window.kena=1>"
	catat("KODE_BARU", dekat + timedelta(seconds=45), catatan=jahat)
	# values of a type the contract never names: shown as they came
	catat("KODE_ANEH", dekat + timedelta(seconds=50), lanes="IN-1")
	catat("LOOP", dekat + timedelta(seconds=55), lanes="JALUR-X")
	catat("HOLD", dekat + timedelta(seconds=57), hold={"toString": 1, "valueOf": 1})
	catat("BARRIER", dekat + timedelta(seconds=60), action={"x": 1}, which=["IN"], why="constructor", result=5)
	simpan()
	foto = {k: _foto(kemarin[0], k, DT) for k in FOTO}
	frappe.db.set_value(DT, kemarin[0], foto, update_modified=False)
	frappe.db.set_value(DT, kemarin[2], {"company_name": f"PT {jahat} & Rekan"}, update_modified=False)
	frappe.db.after_commit.add(lambda: ingatan.naikkan(_versi(kode)))
	frappe.db.commit()
	return {"baris": len(kejadian), "kemarin": str(awal.date()), "foto": kemarin[0], "jahat": kemarin[2]}


KONTRAK = "docs/superpowers/specs/2026-12-29-kontrak-kejadian-v1.md"


def _contoh_kontrak() -> list | None:
	"""The contract's example items; None when the docs are not beside the app."""
	import os

	jalur = os.path.join(os.path.dirname(frappe.get_app_path("bpt")), KONTRAK)
	if not os.path.isfile(jalur):
		return None
	return json.loads(re.search(r"```json\n(\[\n.*?\n\])\n```", open(jalur).read(), re.DOTALL)[1])


TABEL_UJI = (*spbe.TABEL_UJI, DT)


def _check_terima():
	"""`bench --site bpt.localhost execute bpt.kejadian._check_terima`: `proses` with hand-made `jaga` dicts (two test
	SPBEs), then the door itself in tunggal (refused) and on a faked sumber. Rolled back (`frappe.db.commit` a no-op
	inside), row counts compared, the Redis keys it made deleted."""
	from bpt import perangkat
	from bpt.replikasi import log

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	sebelum = {t: frappe.db.count(t) for t in TABEL_UJI}
	req_asli = getattr(frappe.local, "request", None)
	akun = []
	replikasi.reset_tolak()
	try:
		with perangkat._tanpa_commit():
			_uji_terima(akun)
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.db.rollback()
		frappe.local.form_dict = frappe._dict()
		frappe.local.response.pop("http_status_code", None)
		for s in ("CEK-KA", "CEK-KB"):
			frappe.cache.delete(_kunci_harian(s))
			frappe.cache.delete(spbe._kunci_harian(s))
		for u in akun:
			for pintu in ("kirim", "kejadian"):
				frappe.cache.delete(spbe._kunci_batas(u, pintu))
			frappe.clear_cache(user=u)
		replikasi.reset_tolak()
	sesudah = {t: frappe.db.count(t) for t in TABEL_UJI}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	assert not log.tulis_tak_tercatat(), log.tulis_tak_tercatat()
	return "ok"


def _uji_terima(akun: list):
	import uuid
	from datetime import UTC, datetime
	from unittest.mock import ANY, patch

	from bpt import akun_pc, perangkat
	from bpt.replikasi import konfig_uji

	for s, mor in (("CEK-KA", "MOR 3"), ("CEK-KB", "MOR 1")):
		assert not frappe.db.exists("SPBE", s), f"SPBE {s} exists: delete the leftover test row"
		perangkat._spbe_uji(s, mor)
	email = perangkat.siapkan_spbe("CEK-KA", "cek-kejadian")[0]
	akun.append(email)
	sidik = secrets.token_hex(32)
	frappe.flags.bpt_perangkat = True
	try:
		pc = frappe.get_doc(
			{
				"doctype": perangkat.DOCTYPE,
				"jenis": "SPBE",
				"spbe": "CEK-KA",
				"status": "Aktif",
				"user": email,
				"sidik": sidik,
			}
		).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_perangkat = False
	ja = frappe._dict(user=email, spbe="CEK-KA", perangkat=pc.name, id=secrets.token_hex(8))
	jb = frappe._dict(ja, spbe="CEK-KB")
	truk = frappe.get_doc(
		{
			"doctype": "Kendaraan SPBE",
			"name": str(uuid.uuid4()),
			"spbe": "CEK-KA",
			"mor": "MOR 3",
			"plate_key": "D8129ZV",
			"plate_display": "D 8129 ZV",
			"company_name": "PT Uji",
			"updated_at": frappe.utils.now_datetime(),
		}
	).insert(ignore_permissions=True, set_name=str(uuid.uuid4()))

	uid = lambda: str(uuid.uuid4())  # noqa: E731
	ID1, ID2, ID3, ID4, ID5 = (uid() for _ in range(5))
	besok = frappe.utils.add_days(datetime.now(UTC), 1).isoformat()
	satu = {
		"id": ID1,
		"revision": 1,
		"code": "PASSAGE",
		"at": "2026-12-29T02:00:00Z",
		"until": None,
		"lane": "IN-1",
		"visit_id": None,
		"data": {
			"direction": "IN",
			"seen_by": ["loop"],
			"process": "NO",
			"opened_by": "NOT_APP",
			"reason": None,
			"allowed": False,
			"plate": None,
			"plate_by": None,
			"tag_plate": None,
			"photo_note": "WAITING",
		},
	}

	def hasil(items, j=ja):
		return [h["hasil"] for h in proses(j, items)]

	def data_isi(nama):
		return json.loads(frappe.db.get_value(DT, nama, "data"))

	terbit, asli = [], utils.publish_spbe
	utils.publish_spbe = lambda s, kejadian=False: terbit.append((s, kejadian))
	try:
		assert hasil([satu]) == ["baru"] and hasil([satu]) == ["sudah"]
		assert terbit == [("CEK-KA", True)], f"one publish per batch that stored something: {terbit}"
	finally:
		utils.publish_spbe = asli
	# the report's cache version: raised once the commit is through, only when something was stored
	naik = []
	with patch.object(ingatan, "naikkan", naik.append), patch.object(utils, "publish_spbe", lambda *a, **k: None):
		frappe.db.after_commit.reset()
		assert hasil([satu]) == ["sudah"] and hasil([{**satu, "id": uid()}]) == ["baru"] and not naik
		frappe.db.after_commit.run()
	assert naik == [_versi("CEK-KA")], naik
	dua = {**satu, "revision": 2, "data": {**satu["data"], "plate": "D 8129 ZV", "plate_by": "camera"}}
	assert hasil([dua]) == ["diperbarui"] and hasil([satu]) == ["sudah"]
	assert frappe.db.get_value(DT, ID1, ["plate", "company_name", "vehicle_id"]) == (
		"D 8129 ZV",
		"PT Uji",
		truk.name,
	)
	row = frappe.db.get_value(
		DT, ID1, ["spbe", "revision", "process_state", "opened_by", "direction", "allowed"]
	)
	assert row == ("CEK-KA", 2, "NO", "NOT_APP", "IN", 0), row
	# `photo_note` lands in its own column, whatever the code or the type, and never in `data`
	assert frappe.db.get_value(DT, ID1, "photo_note") == "WAITING" and "photo_note" not in data_isi(ID1)
	for catatan, harap in (("NO_PLATE", "NO_PLATE"), (None, None), ({"x": 1}, None), ("<b>", None)):
		k = {**satu, "id": uid(), "code": "KODE_BARU", "data": {"photo_note": catatan, "x": 1}}
		assert hasil([k]) == ["baru"] and data_isi(k["id"]) == {"x": 1}, catatan
		assert frappe.db.get_value(DT, k["id"], "photo_note") == harap, catatan
	j = proses(jb, [dua])[0]
	assert j == {"id": ID1, "hasil": "tolak", "alasan": "id-spbe-lain"}, j

	# a newer gate: an unknown code, its data kept as sent (a `<` too, stored escaped), no columns taken from it
	baru = {**satu, "id": ID2, "code": "KODE_BARU", "data": {"x": 1, "plate": "<b>", "process": "MAYBE"}}
	assert hasil([baru]) == ["baru"]
	assert data_isi(ID2) == baru["data"] and "<" not in frappe.db.get_value(DT, ID2, "data")
	assert not frappe.db.get_value(DT, ID2, "plate")

	def dalam(n):
		"""`n` objects and lists, one in the other."""
		x = {}
		for i in range(n - 1):
			x = {"a": x} if i % 2 or i == n - 2 else [x]
		return x

	# what Frappe's answer could not carry would fail every reader's list
	for isi in (dalam(6), dalam(300), {"a": 2**64}, {"a": [-(2**63) - 1]}):
		k = {**satu, "id": ID4, "code": "KODE_BARU", "data": isi}
		assert proses(ja, [k]) == [{"id": ID4, "hasil": "tolak", "alasan": "data-tipe"}], str(isi)[:60]
	lima = {**satu, "id": uid(), "code": "KODE_BARU", "data": dalam(5)}
	assert hasil([lima]) == ["baru"] and data_isi(lima["id"]) == dalam(5)

	assert proses(ja, [{**satu, "id": ID3, "at": besok}]) == [
		{"id": ID3, "hasil": "tunda", "alasan": "waktu-depan"}
	]
	assert hasil([{**satu, "id": ID3, "until": besok}]) == ["tunda"]
	for rusak in (
		{**satu, "id": "x"},
		{**satu, "id": ID4, "revision": True},
		{**satu, "id": ID4, "data": {"a": "x" * 4097}},
		{**satu, "id": ID4, "code": "a b"},
		{**satu, "id": ID4, "data": {**satu["data"], "process": "MAYBE"}},
		{**satu, "id": ID4, "data": {**satu["data"], "opened_by": None}},
		{**satu, "id": ID4, "lane": "a b"},
		{**satu, "id": ID4, "asing": 1},
		{**satu, "id": ID4, "data": {"a": float("nan")}},
		[],
		None,
	):
		assert hasil([rusak]) == ["tolak"], rusak
	assert proses(ja, [None]) == [{"id": None, "hasil": "tolak", "alasan": "kejadian-tipe"}]
	for kolom in ("plate", "tag_plate"):
		assert hasil(
			[{**satu, "id": ID5, "data": {**satu["data"], kolom: "<img src=x onerror=window.kena=1>"}}]
		) == ["tolak"]
	# one bad item never fails its neighbours
	assert hasil([None, {**satu, "id": ID5}, {**satu, "id": "x"}]) == ["tolak", "baru", "tolak"]

	# a full EPC never lands: only the last 4 characters
	tag = {**satu, "id": uid(), "code": "TAG", "data": {"tag": "E2000017221101441890ABCD"}}
	assert hasil([tag]) == ["baru"] and data_isi(tag["id"]) == {"tag": "ABCD"}
	# the cut holds for every code, an unknown one included
	for kode in ("KODE_BARU", "PLATE"):
		lain = {**tag, "id": uid(), "code": kode}
		assert hasil([lain]) == ["baru"] and data_isi(lain["id"]) == {"tag": "ABCD"}, kode

	# Claude's reads: the truth in `plate_reader` alone, and a newer revision without one clears it
	for kode, kunci, netral in (("PASSAGE", "plate_by", "camera"), ("PASSAGE", "camera_by", "local"), ("PLATE", "by", "local")):
		k = {**satu, "id": uid(), "code": kode, "data": {**satu["data"], "camera_plate": "D 8129 ZV", kunci: "claude"}}
		assert hasil([k]) == ["baru"] and data_isi(k["id"])[kunci] == netral, kunci
		assert frappe.db.get_value(DT, k["id"], "plate_reader") == "claude" and "claude" not in frappe.db.get_value(DT, k["id"], "data")
		assert hasil([{**k, "revision": 2, "data": {**k["data"], kunci: netral}}]) == ["diperbarui"]
		assert not frappe.db.get_value(DT, k["id"], "plate_reader")
	# nothing read by the camera: the tag's truck gives the company
	k = {**satu, "id": uid(), "data": {**satu["data"], "tag_plate": "D 8129 ZV"}}
	assert hasil([k]) == ["baru"] and frappe.db.get_value(DT, k["id"], ["plate", "company_name"]) == (None, "PT Uji")
	assert hasil([{**satu, "id": uid(), "data": {**satu["data"], "camera_plate": "<b>"}}]) == ["tolak"]

	contoh = _contoh_kontrak()
	if contoh is None:
		print(f"kejadian._check_terima: {KONTRAK} not found, contract examples skipped")
	else:
		assert {c["code"] for c in contoh} == {*DIKENAL, *PETUGAS}, sorted(c["code"] for c in contoh)
		jawab = proses(ja, contoh)
		assert [h["hasil"] for h in jawab] == ["baru"] * len(contoh), jawab
		for c in contoh:
			c["data"] |= {k: v for k, v in NETRAL.items() if c["data"].get(k) == "claude"}
			catatan = {"photo_note": n} if (n := frappe.db.get_value(DT, c["id"], "photo_note")) else {}
			assert data_isi(c["id"]) | catatan == c["data"] and "photo_note" not in data_isi(c["id"]), c["code"]

	# the cap: new rows only; past it temporary, an update of a known row still passes
	sisa = int(frappe.cache.get(_kunci_harian("CEK-KA")) or 0)
	assert sisa >= 4, "new rows are counted"
	frappe.cache.incrby(_kunci_harian("CEK-KA"), BATAS_HARIAN - sisa)
	assert proses(ja, [{**satu, "id": uid()}]) == [{"id": ANY, "hasil": "tunda", "alasan": "batas-harian"}]
	assert hasil([{**dua, "revision": 3}]) == ["diperbarui"]
	frappe.cache.delete(_kunci_harian("CEK-KA"))
	with konfig_uji(bpt_spbe_harian_kejadian="x"):
		perangkat._harus(lambda: proses(ja, [satu]), frappe.PermissionError, "Ditolak. ID")

	# more than one chunk
	banyak = [{**satu, "id": uid()} for _ in range(POTONG + 1)]
	assert hasil(banyak) == ["baru"] * (POTONG + 1)

	# the door: tunggal refused, a PC BPT and Administrator refused
	def panggil(items=None, versi=1):
		return terima(versi=versi, kejadian=[satu] if items is None else items)

	bpt = akun_pc._buat_akun("cek-kejadian@pc-bpt.invalid", "cek", akun_pc.PERAN, False, None)[0]
	akun.append(bpt)
	with konfig_uji(bpt_mode="tunggal"), perangkat._gerbang_uji(None):
		for siapa, sebab in (
			("Administrator", ("tolak:spbe:bukan-spbe",)),
			(bpt, ("tolak:spbe:bukan-spbe",)),
			(email, ("tolak:spbe:mode", "tolak:perangkat:mode")),
		):
			frappe.set_user(siapa)
			e = perangkat._harus(panggil, frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) in sebab, f"{siapa}: {perangkat._sebab(e)}"

	g = secrets.token_hex(24)
	with (
		konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=g),
		perangkat._gerbang_uji(g),
		perangkat._sidik_uji(sidik),
	):
		frappe.cache.delete(spbe._kunci_batas(email, "kejadian"))
		kirim_dulu = (
			frappe.cache.get(spbe._kunci_batas(email)),
			frappe.cache.get(spbe._kunci_harian("CEK-KA")),
		)
		frappe.local.form_dict = frappe._dict(cmd="bpt.kejadian.terima", kejadian="[...]", versi=1)
		baik = panggil()
		assert set(frappe.local.form_dict) == {"cmd"}, frappe.local.form_dict
		assert (
			baik["versi"] == 1 and len(baik["id"]) == 16 and [h["hasil"] for h in baik["hasil"]] == ["sudah"]
		), baik
		for salah in (lambda: panggil([satu] * 201), lambda: panggil([]), lambda: panggil(versi=2)):
			perangkat._harus(salah, frappe.ValidationError, "Parameter tidak valid. ID")
		for _ in range(16):
			panggil()
		assert (
			frappe.cache.get(spbe._kunci_batas(email)),
			frappe.cache.get(spbe._kunci_harian("CEK-KA")),
		) == kirim_dulu
		e = perangkat._harus(panggil, frappe.RateLimitExceededError, "Ditolak. ID")
		assert e.http_status_code == 429
	assert frappe.allowed_http_methods_for_whitelisted_func[terima] == ["POST"], "terima must be POST only"
	assert terima in frappe.whitelisted and terima not in frappe.guest_methods

	# read like the other SPBE gate data: scoped by its own `spbe`, behind Setelan Akses
	for kait, fungsi in (
		("permission_query_conditions", "bpt.peran.kondisi_data_spbe"),
		("has_permission", "bpt.peran.boleh_spbe"),
	):
		assert fungsi in frappe.get_hooks(kait)[DT], f"{DT}: {kait} lacks {fungsi}"

	# only the door writes it
	doc = frappe.get_doc(DT, ID1)
	perangkat._harus(lambda: doc.save(ignore_permissions=True), frappe.PermissionError, "ditulis oleh sistem")
	perangkat._harus(
		lambda: doc.delete(ignore_permissions=True), frappe.PermissionError, "ditulis oleh sistem"
	)
	indeks = {r.Key_name for r in frappe.db.sql(f"show index from `tab{DT}`", as_dict=True)}
	assert {"bpt_spbe_at", "bpt_spbe_code_at"} <= indeks, f"run migrate: {indeks}"

	global _satu
	asli_satu, asli_simpan = _satu, _simpan
	# one deadlock, then success: the chunk is tried again, each row stored once, `baru` once, counted once. The
	# savepoint stands for the chunk's start, which a real deadlock rolls back to
	items = [{**satu, "id": uid()} for _ in range(3)]
	dipanggil, asli_rollback = [], frappe.db.rollback

	def sekali(*a):
		dipanggil.append(1)
		if len(dipanggil) == 2:
			raise frappe.QueryDeadlockError
		return asli_satu(*a)

	sebelum = int(frappe.cache.get(_kunci_harian("CEK-KA")) or 0)
	frappe.db.savepoint("uji_macet")
	frappe.db.rollback = lambda save_point=None, **kw: asli_rollback(save_point=save_point or "uji_macet")
	_satu = sekali
	try:
		assert hasil(items) == ["baru"] * 3
	finally:
		_satu, frappe.db.rollback = asli_satu, asli_rollback
	assert len(dipanggil) == 5, dipanggil
	assert frappe.db.count(DT, {"name": ("in", [i["id"] for i in items])}) == 3
	assert int(frappe.cache.get(_kunci_harian("CEK-KA")) or 0) == sebelum + 3

	# an item Frappe refuses is answered alone, its neighbours kept
	items = [{**satu, "id": uid()} for _ in range(3)]

	def ditolak_tengah(jaga, d, *a):
		if d["id"] == items[1]["id"]:
			asli_simpan(jaga, d, *a)  # written, so the savepoint has something to undo
			raise frappe.ValidationError
		return asli_simpan(jaga, d, *a)

	globals()["_simpan"] = ditolak_tengah
	try:
		jawab = proses(ja, items)
	finally:
		globals()["_simpan"] = asli_simpan
	assert jawab == [
		{"id": items[0]["id"], "hasil": "baru"},
		{"id": items[1]["id"], "hasil": "tolak", "alasan": "validasi"},
		{"id": items[2]["id"], "hasil": "baru"},
	], jawab
	assert [bool(frappe.db.exists(DT, i["id"])) for i in items] == [True, False, True]

	# a later chunk that raises still publishes what the earlier ones committed
	banyak = [{**satu, "id": uid()} for _ in range(POTONG + 1)]

	def pecah(jaga, k, *a):
		if k["id"] == banyak[-1]["id"]:
			raise RuntimeError("uji")
		return asli_satu(jaga, k, *a)

	terbit, asli_terbit = [], utils.publish_spbe
	_satu, utils.publish_spbe = pecah, lambda s, kejadian=False: terbit.append((s, kejadian))
	try:
		proses(ja, banyak)
	except RuntimeError:
		pass
	else:
		raise AssertionError("the second chunk did not raise")
	finally:
		_satu, utils.publish_spbe = asli_satu, asli_terbit
	assert terbit == [("CEK-KA", True)], terbit

	# last, because its rollback undoes the fixtures: deadlocks on every try answer `tunda` under each item's id
	asli = _satu

	def macet(*a):
		raise frappe.QueryDeadlockError

	_satu = macet
	try:
		assert proses(ja, [satu]) == [{"id": ID1, "hasil": "tunda", "alasan": "bentrok"}]
	finally:
		_satu = asli


def _check_umur():
	"""`bench --site bpt.localhost execute bpt.kejadian._check_umur`: the age limits, and that a deleted event or visit
	does not come back with the PC's next send. Rolled back; the files removed from disk."""
	import os
	import uuid
	from unittest.mock import patch

	from bpt import hapus, perangkat
	from bpt.replikasi.kunci import BerkasKunci

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	sebelum = {t: frappe.db.count(t) for t in (*TABEL_UJI, "File", "Deleted Document")}
	jalur, uji = [], []
	try:
		with perangkat._tanpa_commit(), patch.object(utils, "publish_spbe", lambda *a, **k: None):
			assert bersihkan() is not None  # whatever this bench already holds goes first (rolled back with the rest)
			frappe.db.after_commit.reset()
			frappe.get_doc({"doctype": "SPBE", "kode": "CEK-KU", "nama": "CEK-KU", "mor": "MOR 3"}).db_insert()
			kunjungan = frappe.get_doc(
				{"doctype": "Kunjungan SPBE", "name": str(uuid.uuid4()), "spbe": "CEK-KU", "state": "COMPLETED"}
			)
			kunjungan.db_insert()

			def berkas(dt, nama, field, isi):
				f = frappe.get_doc(
					{
						"doctype": "File",
						"file_name": f"cek-umur-{secrets.token_hex(6)}.webp",
						"is_private": 1,
						"attached_to_doctype": dt,
						"attached_to_name": nama,
						"attached_to_field": field,
						"content": isi,
					}
				).insert(ignore_permissions=True)
				jalur.append(f.get_full_path())
				return f

			def kejadian(hari, foto=("cctv", "plat")):
				doc = frappe.new_doc(DT)
				at = frappe.utils.add_days(frappe.utils.now_datetime(), -hari)
				doc.update({"spbe": "CEK-KU", "code": "PASSAGE", "at": at, "revision": 1})
				doc.flags.bpt_kejadian = True
				doc.insert(ignore_permissions=True, set_name=str(uuid.uuid4()))
				uji.append(doc.name)
				berkasnya = []
				for k in foto:
					f = berkas(DT, doc.name, f"foto_{k}", os.urandom(64))
					doc.db_set(f"foto_{k}", f.file_url, update_modified=False)
					berkasnya.append(f)
				return doc.name, berkasnya

			def setelah_commit():
				# only this check's files: the rest of the bench's come back with the rollback
				for f in list(frappe.db.after_commit._functions):
					if getattr(f, "args", None) and all(b.attached_to_name in uji for b in f.args[0]):
						f()
				frappe.db.after_commit.reset()

			tahun, f_tahun = kejadian(366)
			lama, f_lama = kejadian(91)
			baru, f_baru = kejadian(89)
			# the same picture on a visit: Frappe keeps one file on disk for both rows, and the visit's must stay
			isi = os.urandom(64)
			bagi, _ = kejadian(92, foto=())
			f_bagi = berkas(DT, bagi, "foto_cctv", isi)
			frappe.get_doc(DT, bagi).db_set("foto_cctv", f_bagi.file_url, update_modified=False)
			f_visit = berkas("Kunjungan SPBE", kunjungan.name, "foto_masuk", isi)

			with patch.object(replikasi, "mode", return_value="salinan"):
				assert bersihkan() == {"foto": 0, "baris": 0}
			assert bersihkan() == {"foto": 5, "baris": 1}
			assert all(os.path.exists(j) for j in jalur), "a file left the disk before the commit"
			setelah_commit()

			assert not frappe.db.exists(DT, tahun)
			assert not frappe.db.exists("Deleted Document", {"deleted_name": tahun})
			assert frappe.db.get_value(DT, lama, ["foto_cctv", "foto_plat", "photo_note"]) == (None, None, "EXPIRED")
			assert not frappe.db.get_value(DT, baru, "photo_note") and "90 hari" in LABEL["photo_note"]["EXPIRED"]
			for f in (*f_tahun, *f_lama, f_bagi):
				assert not frappe.db.exists("File", f.name), f.name
			for f in (*f_tahun, *f_lama):
				assert not os.path.exists(f.get_full_path()), f.name
			assert frappe.db.exists("File", f_visit.name) and os.path.exists(f_visit.get_full_path())
			assert all(frappe.db.get_value(DT, baru, ["foto_cctv", "foto_plat"]))
			assert all(os.path.exists(f.get_full_path()) and frappe.db.exists("File", f.name) for f in f_baru)
			assert bersihkan() == {"foto": 0, "baris": 0}

			# more rows than one round: one run takes them all, a round at a time
			for _ in range(3):
				kejadian(400, foto=())
			kejadian(100, foto=("cctv",))
			with patch(f"{__name__}.BATAS_DETIK", 0):
				assert bersihkan() == {"foto": 0, "baris": 0}, "no round starts past the time bound"
			audit = []
			with patch(f"{__name__}.BATAS_BERSIH", 2), patch.object(spbe, "audit", lambda **k: audit.append(k)):
				assert bersihkan() == {"foto": 1, "baris": 3}
				assert audit == [{"aksi": "kejadian-bersih", "foto": 1, "baris": 3}], audit
				audit.clear()
				assert bersihkan() == {"foto": 0, "baris": 0} and not audit, audit
			setelah_commit()

			# one file that cannot be removed is logged, the rest still go
			_, (keras, lunak) = kejadian(95)
			asli = BerkasKunci.delete_file_data_content

			def hapus_isi(f, *a, **k):
				if f.name == keras.name:
					raise OSError("uji")
				asli(f, *a, **k)

			with patch.object(spbe, "audit", lambda **k: audit.append(k)):
				assert bersihkan() == {"foto": 2, "baris": 0}
				audit.clear()
				with patch.object(BerkasKunci, "delete_file_data_content", hapus_isi):
					setelah_commit()
			assert os.path.exists(keras.get_full_path()) and not os.path.exists(lunak.get_full_path())
			assert audit == [{"aksi": "kejadian-bersih-gagal", "berkas": keras.file_url, "sebab": "OSError"}], audit

			# deleting a visit keeps its events (a vehicle passed), without the visit; a later revision stays unlinked
			jaga = frappe._dict(spbe="CEK-KU")
			item = {
				"id": str(uuid.uuid4()),
				"revision": 1,
				"code": "TAILGATE",
				"at": frappe.utils.now_datetime().astimezone().isoformat(),
				"visit_id": kunjungan.name,
				"data": {},
			}
			assert _simpan(jaga, periksa(item), "MOR 3", False) == ("baru", None)
			hapus._kunjungan(kunjungan.name)
			assert frappe.db.get_value(DT, item["id"], ["spbe", "visit_id"]) == ("CEK-KU", None)
			assert _simpan(jaga, periksa({**item, "revision": 2}), "MOR 3", False) == ("diperbarui", None)
			assert not frappe.db.get_value(DT, item["id"], "visit_id"), "a deleted visit came back on its event"

			# an event deleted through the document API does not come back with the PC's next send
			doc = frappe.get_doc(DT, item["id"])
			doc.flags.bpt_kejadian = True
			doc.delete(ignore_permissions=True)
			assert _simpan(jaga, periksa({**item, "revision": 3}), "MOR 3", False) == ("sudah", None)
			assert not frappe.db.exists(DT, item["id"])

			# a whole SPBE's events, in rounds: the photos too, another SPBE's stay, a late resend still answers `sudah`
			setelah_commit()
			frappe.get_doc({"doctype": "SPBE", "kode": "CEK-KV", "nama": "CEK-KV", "mor": "MOR 3"}).db_insert()
			assert _simpan(frappe._dict(spbe="CEK-KV"), periksa({**item, "id": str(uuid.uuid4()), "visit_id": None}), "MOR 3", False) == ("baru", None)
			terakhir, f_akhir = kejadian(1)
			ada = frappe.db.count(DT, {"spbe": "CEK-KU"})
			with patch(f"{__name__}.BATAS_BERSIH", 2):
				assert ada > 4 and hapus_spbe("CEK-KU") == ada and hapus_spbe("CEK-KU") == 0
			assert all(os.path.exists(f.get_full_path()) for f in f_akhir), "a file left the disk before the commit"
			setelah_commit()
			assert not any(os.path.exists(f.get_full_path()) or frappe.db.exists("File", f.name) for f in f_akhir)
			assert frappe.db.count(DT, {"spbe": "CEK-KU"}) == 0 and frappe.db.count(DT, {"spbe": "CEK-KV"}) == 1
			assert _simpan(jaga, periksa({**item, "id": terakhir}), "MOR 3", False) == ("sudah", None)
	finally:
		frappe.db.rollback()
		for j in jalur:
			if os.path.exists(j):
				os.remove(j)
	sesudah = {t: frappe.db.count(t) for t in sebelum}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return "ok"


def _check_laporan():
	"""`bench --site bpt.localhost execute bpt.kejadian._check_laporan`: the page's reads and the report's figures on
	seeded events (blind minutes, a range swapped and cut, the period before, the index used), who reads which SPBE and
	who its photos, and the Excel/PDF report holding the same figures. Rolled back; needs seed_demo."""
	from bpt import akses, setup

	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	frappe.set_user("Administrator")
	akses.lupa()
	try:
		akses._tulis(akses.BAWAAN)
		frappe.cache.delete(_kunci_batas("Administrator"))
		_uji_laporan()
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		akses.lupa()
	return "ok"


def _uji_laporan():
	import uuid
	from unittest.mock import patch

	from bpt import ingatan, laporan_layar, peran, setup

	A, B, C, U = "CEK-LA", "CEK-LB", "CEK-LC", "UJBS"
	for s, mor in ((A, "MOR 3"), (B, "MOR 1"), (C, "MOR 1")):
		assert not frappe.db.exists("SPBE", s), f"SPBE {s} exists: delete the leftover test row"
		frappe.get_doc({"doctype": "SPBE", "kode": s, "nama_spbe": s, "mor": mor}).insert(
			ignore_permissions=True
		)

	def baris(at, code="PASSAGE", spbe=A, data=None, **k):
		doc = frappe.new_doc(DT)
		doc.update({"spbe": spbe, "code": code, "at": at, "revision": 1, "data": data if isinstance(data, str) else json.dumps(data or {}), **k})
		doc.name = str(uuid.uuid4())
		doc.db_insert()
		return doc.name

	def lewat_(at, proses, buka, **k):
		return baris(at, process_state=proses, opened_by=buka, **k)

	kini = lambda t: (  # noqa: E731
		patch("frappe.utils.now_datetime", lambda: frappe.utils.get_datetime(t)),
		patch.object(cctv, "now_datetime", lambda: frappe.utils.get_datetime(t)),
	)

	kunjungan = str(uuid.uuid4())
	frappe.get_doc(
		{
			"doctype": "Kunjungan SPBE",
			"name": kunjungan,
			"spbe": A,
			"state": "COMPLETED",
			"foto_masuk": "/private/files/m.webp",
		}
	).db_insert()
	H = "2026-12-28"
	satu = lewat_(f"{H} 08:00:00", "YES", "PASS", direction="IN", plate="D 8129 ZV", visit_id=kunjungan)
	lewat_(f"{H} 09:15:00", "YES", "PASS", direction="OUT", plate="B 9 ZZ")
	tanpa = lewat_(
		f"{H} 08:01:00", "NO", "HAND", direction="IN", plate="D 8129 ZV", vehicle_id="v1", company_name="=PT Uji",
		foto_cctv="/private/files/rahasia-c.webp", foto_plat="/private/files/rahasia-p.webp", photo_note="OK",
	)  # fmt: skip
	lewat_(f"{H} 23:59:59.500000", "NO", "NOT_APP", direction="OUT", plate="D 8129 ZV")
	lewat_(f"{H} 13:00:00", "NO", "NOT_APP")
	panjang = lewat_(
		"2026-12-10 08:00:00", "YES", "PASS", until="2026-12-10 08:30:00", plate="D 5 LAMA", company_name="PT Lama"
	)
	dekat = [baris(f"2026-12-10 {j}", "LOOP") for j in ("07:57:59", "07:58:00", "08:31:59", "08:32:01")]
	lewat_(f"{H} 14:00:00", "UNKNOWN", "UNKNOWN", reason="CLOSE_BEHIND")
	lewat_("2026-12-27 10:00:00", "YES", "PASS", direction="IN", plate="D 1 A")  # the day before
	lewat_(f"{H} 08:00:00", "NO", "HAND", spbe=B, plate="B 1 MOR", foto_cctv="/private/files/rahasia-b.webp")
	baris(f"{H} 10:00:00", "DEVICE", until=f"{H} 10:20:00", data={"device": "io:RELAY-1"})
	baris(f"{H} 10:10:00", "SYSTEM", until=f"{H} 10:30:00", data={"what": "EDGE_GAP", "count": 1})
	for asing in ("rfid:RFID-1", "cameras:FACE-1", "plate-camera", "xyz"):
		baris(f"{H} 11:00:00", "DEVICE", data={"device": asing})  # open, but not what notices a truck
	baris(f"{H} 11:00:00", "SYSTEM", data={"what": "EVENTS_DROPPED", "count": 3})
	baris(f"{H} 11:00:00", "KODE_BARU", data={"x": "<b>"})

	# a site as it is: two days, passings and outages few among the tags; else the optimizer has nothing to choose by
	for i in range(400):
		baris(
			f"2026-12-{27 + i % 2} {i % 24:02d}:{i % 60:02d}:00",
			"TAG" if i % 20 else ("PASSAGE", "DEVICE")[i % 40 == 0],
			spbe=C,
		)
	dijalankan, sql = [], frappe.db.sql

	def catat(q, *a, **k):
		dijalankan.append((q, a[0] if a else k.get("values")))
		return sql(q, *a, **k)

	with patch.object(frappe.db, "sql", catat):
		_angka(C, *_rentang(H, H))
	pilihan = [(q, v) for q, v in dijalankan if isinstance(q, str) and q.lstrip().startswith("select")]
	assert len(pilihan) >= 7, dijalankan
	for q, v in pilihan:
		for r in frappe.db.sql(f"explain {q}", v, as_dict=True):
			hari_ini = q.startswith("select name") and r.key == "bpt_spbe_at"  # `_dicek`: a day of either index
			assert r.key == "bpt_spbe_code_at" or hari_ini or r.table.startswith("<derived"), (r, q)

	d = laporan(A, H, H)
	assert (d["spbe"], d["dari"], d["sampai"]) == (A, H, H)
	assert d["per"] == "jam" and len(d["deret"]) == 24 and d["deret"][8]["label"] == "08.00"
	assert d["kartu"] == {"total": 6, "proses": 2, "tanpa": 3, "belum": 1, "tanpa_terdaftar": 1}, d["kartu"]
	assert d["banding"] == {"total": 1, "proses": 1, "tanpa": 0, "belum": 0, "tanpa_terdaftar": 0}, d[
		"banding"
	]
	assert d["cara"] == {"HAND": 1, "EMERGENCY": 0, "NOT_APP": 2, "UNKNOWN": 0}, d["cara"]
	assert sum(d["jam"]) == 3 and [d["jam"][j] for j in (8, 13, 23)] == [1, 1, 1], d["jam"]
	assert d["arah"] == {
		"IN": {"proses": 1, "tanpa": 1, "belum": 0},
		"OUT": {"proses": 1, "tanpa": 1, "belum": 0},
		"": {"proses": 0, "tanpa": 1, "belum": 1},
	}, d["arah"]
	assert d["sebab"] == [{"reason": "CLOSE_BEHIND", "n": 1}], d["sebab"]
	assert d["tanpa_plat"] == 1 and sum(t["n"] for t in d["teratas"]) == 2
	# one plate, its company from the last row that has one, registered on any of them
	t = d["teratas"][0]
	assert (t["plate"], t["company_name"], t["terdaftar"], t["n"]) == ("D 8129 ZV", "=PT Uji", True, 2), t
	assert str(t["terakhir"]).startswith(f"{H} 23:59:59"), t
	assert all(sum(x[k] for x in d["deret"]) == d["kartu"][k] for k in ("proses", "tanpa", "belum"))
	assert d["buta_menit"] == 30 and d["deret"][10]["buta"] == 30 == sum(x["buta"] for x in d["deret"]), d[
		"buta_menit"
	]
	assert d["buta"] == [
		{"alat": "Aplikasi gate", "menit": 20},
		{"alat": "Alat palang dan loop", "menit": 20},
	], d["buta"]

	assert d["pc"] is None, "no PC row"
	assert d["label"] == LABEL and set(LABEL["reason"]) >= {"CLOSE_BEHIND"} and LABEL["opened_by"]["HAND"] == "Tombol di tablet"

	_uji_kata()

	w = laporan(A, H, "2026-12-21")  # reversed
	assert (w["dari"], w["sampai"], w["per"], len(w["deret"])) == ("2026-12-21", H, "hari", 8)
	assert [x["label"] for x in w["deret"]][-2:] == ["2026-12-27", H] and w["deret"][-1]["tanpa"] == 3
	assert w["kartu"]["total"] == 7 and w["buta_menit"] == 30 and w["deret"][-1]["buta"] == 30
	p = laporan(A, "2025-01-01", H)
	assert p["dari"] == "2026-09-28" and len(p["deret"]) == HARI_MAKS  # cut
	kosong = laporan(A, "2026-12-01", "2026-12-01")
	assert kosong["kartu"]["total"] == 0 and len(kosong["deret"]) == 24 and not kosong["buta"]
	hari_ini = frappe.utils.today()
	assert (laporan(A)["dari"], laporan(A)["sampai"]) == (hari_ini, hari_ini)
	for salah in ("kemarin", "0001-01-01", "9999-12-31"):
		try:
			laporan(A, salah, salah)
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"accepted the date {salah}")

	# an open outage that began before the range ends now: nothing after it, nothing in a day still to come
	baris("2026-12-26 23:00:00", "DEVICE", spbe=B, data={"device": "anpr:IN-1"})
	baris("2026-12-27 01:00:00", "DEVICE", spbe=B, until="2026-12-27 02:00:00", data={"device": "anpr:OUT-1"})
	with patch("frappe.utils.now_datetime", lambda: frappe.utils.get_datetime(f"{H} 15:20:00")):
		b = laporan(B, "2026-12-27", "2026-12-29")
	assert [x["buta"] for x in b["deret"]] == [1440, 920, 0] and b["buta_menit"] == 2360, b["deret"]
	assert b["buta"] == [{"alat": "Kamera plat", "menit": 2360}], b["buta"]

	# an outage whose end was lost ends at the same device's next row, even one before the range
	baris("2026-12-20 01:00:00", "DEVICE", spbe=B, data={"device": "io:RELAY-1"})
	baris("2026-12-20 01:20:00", "DEVICE", spbe=B, until="2026-12-20 01:30:00", data={"device": "io:RELAY-1"})
	baris("2026-12-20 02:00:00", "DEVICE", spbe=B, until="2026-12-20 02:10:00", data={"device": "io:RELAY-2"})
	assert laporan(B, "2026-12-20", "2026-12-20")["buta"] == [{"alat": "Alat palang dan loop", "menit": 40}]
	assert laporan(B, "2026-12-21", "2026-12-21")["buta_menit"] == 0

	_uji_sejak(A, baris)

	# short outages: the buckets add up to the total, a kind of 0 minutes is left out; an empty company is no company
	for j in range(3):
		baris(f"2026-12-05 {j:02d}:30:00", "DEVICE", until=f"2026-12-05 {j:02d}:30:24", data={"device": "io:RELAY-1"})
	baris("2026-12-05 09:00:00", "DEVICE", until="2026-12-05 09:00:20", data={"device": "anpr:IN-1"})
	lewat_("2026-12-05 08:00:00", "NO", "HAND", plate="D 6 PT", company_name="PT Ada")
	lewat_("2026-12-05 09:00:00", "NO", "HAND", plate="D 6 PT", company_name="")
	r = laporan(A, "2026-12-05", "2026-12-05")
	assert r["buta_menit"] == 2 == sum(x["buta"] for x in r["deret"]), r["deret"]
	assert r["buta"] == [{"alat": "Alat palang dan loop", "menit": 1}], r["buta"]
	assert r["teratas"][0]["company_name"] == "PT Ada", r["teratas"]

	_uji_pc_basi(A, C, H, kini)

	# the lists: every row of the filter counted, one page answered
	l = lewat(A, H, H, per=10)
	assert l["total"] == 6 == len(l["baris"]) and {"name": A, "nama_spbe": A, "mor": "MOR 3"} in l["spbe"]
	assert [str(r["at"])[11:13] for r in l["baris"]] == ["23", "14", "13", "09", "08", "08"], "newest first"
	assert l["baris"][-2]["process"] == "NO" and l["baris"][-2]["photo_note"] == "OK", l["baris"][
		-2
	]
	assert (
		l["baris"][-2]["foto_cctv"] == "/private/files/rahasia-c.webp"
		and "process_state" not in l["baris"][0]
	)
	assert [r["id"] for r in lewat(A, H, H, urut="nama; drop", per=7)["baris"]] == [
		r["id"] for r in l["baris"]
	]
	# empty values last both ways, on every sort key that can be empty
	lewat_("2026-12-08 08:00:00", "NO", "HAND", direction="IN", plate="D 1 A", company_name="PT A")
	lewat_("2026-12-08 09:00:00", "NO", "NOT_APP", direction="OUT", plate="D 2 B", company_name="PT B")
	lewat_("2026-12-08 10:00:00", "NO", None, plate="", company_name="")
	lewat_("2026-12-08 11:00:00", "NO", None)
	for f, kolom in ((lewat, ("plate", "company_name", "direction", "opened_by")), (semua, ("plate", "company_name"))):
		for k in kolom:
			for turun in (0, 1):
				nilai = [r[k] or "" for r in f(A, "2026-12-08", "2026-12-08", urut=k, turun=turun)["baris"]]
				assert nilai == [*sorted(filter(None, nilai), reverse=bool(turun)), "", ""], (f.__name__, k, turun, nilai)
	# the default sort is still the index's, without the extra key
	dijalankan.clear()
	with patch.object(frappe.db, "sql", catat):
		lewat(C, H, H)
	halaman = [(q, v) for q, v in dijalankan if "limit" in str(q).lower() and f"tab{DT}" in str(q)]
	assert len(halaman) == 1 and "locate" not in halaman[0][0].lower(), dijalankan
	for r in frappe.db.sql(f"explain {halaman[0][0]}", halaman[0][1], as_dict=True):
		assert str(r.key).startswith("bpt_spbe"), r
	assert (
		lewat(A, H, H, process="NO")["total"] == 3
		and lewat(A, H, H, process="NO", opened_by="HAND")["total"] == 1
	)
	assert lewat(A, H, H, process="MAYBE")["total"] == 0
	_uji_bukan(A, lewat_)
	for cari, n in (("d8129zv", 3), ("D 8129", 3), ("pt uji", 1), ("%%", 0), ("xx", 0), ("  ", 6), ("d", 6), (" D ", 6)):
		assert lewat(A, H, H, cari=cari)["total"] == n, (cari, lewat(A, H, H, cari=cari)["total"])
	lewat_("2026-12-15 08:00:00", "YES", "PASS")
	with patch.object(ingatan, "ingat", side_effect=AssertionError("the lists are not cached")):
		for _ in range(11):
			lewat_("2026-12-20 08:00:00", "YES", "PASS")  # one instant: the name breaks the tie
		h1, h2 = (lewat(A, "2026-12-20", "2026-12-20", per="10", mulai=m) for m in (0, "10"))
	assert h1["total"] == h2["total"] == 11 and len(h1["baris"]) == 10 and len(h2["baris"]) == 1
	assert len({r["id"] for r in h1["baris"] + h2["baris"]}) == 11, "a row on two pages"
	for urut in ("at", "plate"):  # `plate` is empty on all of them, so only the name can order them
		for turun in (1, 0):
			urutan = [r["id"] for r in lewat(A, "2026-12-20", "2026-12-20", urut=urut, turun=turun)["baris"]]
			assert urutan == sorted(urutan, reverse=bool(turun)), (urut, turun)
	s = semua(A, H, H, per=50)
	assert s["total"] == 14 and {"KODE_BARU", "DEVICE", "PASSAGE"} <= {r["code"] for r in s["baris"]}, s[
		"total"
	]
	assert semua(A, H, H, code="KODE_BARU")["baris"][0]["data"] == {"x": "<b>"}
	assert semua(A, H, H, code="PASSAGE")["total"] == 6

	r = rinci(tanpa)
	assert r["kejadian"]["id"] == tanpa and r["kejadian"]["spbe"] == A and "foto_cctv" not in r["kejadian"]
	assert r["foto"] == {
		"cctv": "/private/files/rahasia-c.webp", "plat": "/private/files/rahasia-p.webp", "kunjungan_masuk": None, "kunjungan_keluar": None,
	}, r["foto"]  # fmt: skip
	assert [x["id"] for x in r["sekitar"]] == [satu], "2 minutes around it, its own SPBE's, not itself"
	assert r["label"] == LABEL and r["terpotong"] is False
	assert rinci(satu)["foto"]["kunjungan_masuk"] == "/private/files/m.webp"
	frappe.db.savepoint("uji_dekat")
	# a long event: its two ends, and the flag once something in between is left out
	r = rinci(panjang)
	assert [x["id"] for x in r["sekitar"]] == dekat[1:3] and not r["terpotong"], r["sekitar"]
	baris("2026-12-10 08:15:00", "LOOP")
	r = rinci(panjang)
	assert [x["id"] for x in r["sekitar"]] == dekat[1:3] and r["terpotong"]
	with patch(f"{__name__}.SEKITAR_MAKS", 1):
		baris(f"{H} 08:00:30", "LOOP", spbe=A)
		r = rinci(tanpa)
		assert len(r["sekitar"]) == 1 and r["terpotong"]
	frappe.db.rollback(save_point="uji_dekat")
	# the CCTV rule by itself, for a reader whose permlevel would let the fields through
	with patch.object(cctv, "boleh_lihat", return_value=False):
		assert rinci(tanpa)["foto"] == {} and "rahasia" not in frappe.as_json(
			[rinci(tanpa), lewat(A, H, H), semua(A, H, H)]
		)
		assert not rinci(tanpa)["kejadian"].get("photo_note")
		assert not any(r["photo_note"] for f in (lewat, semua) for r in f(A, H, H)["baris"])
	kosong_rinci = {"kejadian": None, "foto": {}, "sekitar": [], "terpotong": False, "label": LABEL}
	assert rinci("tidak-ada") == kosong_rinci

	# the cache: keyed by the SPBE and the dates, after the scope check; nothing of a foreign SPBE reaches it
	kunci = []
	with patch.object(ingatan, "ingat", lambda nama, bagian, hitung: kunci.append(bagian) or hitung()):
		laporan(A, H, H)
		assert len(kunci) == 1 and kunci[0][0] == A and H in map(str, kunci[0]), kunci
		try:
			ingatan.naikkan(_versi(A))
			laporan(A, H, H)
			assert kunci[0] != kunci[1], "a stored event leaves the old answer in the cache"
		finally:
			frappe.cache.delete(frappe.cache.make_key(f"bpt:versi:{_versi(A)}"))

		# who reads what
		ujb = frappe.db.get_value("SPBE", U, ["plant_floor", "mor"], as_dict=True)
		assert ujb and ujb.plant_floor and ujb.mor == "MOR 3", (
			"no UJBS gate row linked to its site: run bpt.setup.seed_demo"
		)
		perusahaan = frappe.db.get_value("Plant Floor", ujb.plant_floor, "company")
		milik_u = lewat_(
			f"{H} 08:00:30", "NO", "HAND", spbe=U, plate="D 7 UJB", foto_cctv="/private/files/rahasia-u.webp", photo_note="NO_PLATE",
		)

		def akun(tag, role, *situs):
			email = f"cek-kejadian-{tag}@contoh.test"
			u = frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": f"Cek {tag}", "send_welcome_email": 0}
			)
			u.append("roles", {"role": role})
			u.insert(ignore_permissions=True)
			peran.atur(email, perusahaan, *situs)
			return email

		def semua_jawab(spbe, id_):
			return laporan(spbe, H, H), lewat(spbe, H, H), semua(spbe, H, H), rinci(id_)

		def asing(user, spbe, id_):
			"""Nothing of `spbe` for `user`: the same shapes, empty, and no cache key made."""
			kunci.clear()
			d, l, s, r = semua_jawab(spbe, id_)
			assert (
				d["spbe"] is None
				and not any(d["kartu"].values())
				and not d["teratas"]
				and len(d["deret"]) == 24
			), (user, d)
			assert not any(d["banding"].values()) and d["buta_menit"] == 0 and not kunci, (user, kunci)
			for x in (l, s):
				assert x["baris"] == [] and x["total"] == 0 and spbe not in {g["name"] for g in x["spbe"]}, (
					user,
					x,
				)
			assert r == kosong_rinci, (user, r)

		for user in (
			akun("operator", peran.OPERATOR_SPBE, ujb.plant_floor),
			akun("pemilik", peran.PEMILIK_SPBE),
		):
			frappe.set_user(user)
			d, l, s, r = semua_jawab(U, milik_u)
			assert d["kartu"]["tanpa"] >= 1 and [g["name"] for g in l["spbe"]] == [U] == [
				g["name"] for g in s["spbe"]
			], user
			assert milik_u in {x["id"] for x in l["baris"]} and r["kejadian"]["plate"] == "D 7 UJB", user
			assert r["foto"] == {} and "rahasia" not in frappe.as_json([d, l, s, r]), f"{user} got a photo"
			mentah = frappe.get_list(DT, filters={"name": milik_u}, fields=["name", "photo_note", "foto_cctv", "data"])
			assert mentah and not mentah[0].get("photo_note"), (user, mentah)
			for saring in ({"photo_note": "NO_PLATE"}, {"foto_cctv": ("is", "set")}):  # nor by asking for it
				try:
					ketemu = frappe.get_list(DT, filters={"name": milik_u, **saring}, pluck="name")
				except frappe.PermissionError:
					frappe.clear_messages()
				else:
					assert not ketemu, (user, saring)
			terbuka = frappe.get_doc(DT, milik_u)
			terbuka.apply_fieldlevel_read_permissions()
			assert not terbuka.get("photo_note"), f"{user}'s form"
			catatan = [x.get("photo_note") for x in (*l["baris"], *s["baris"], r["kejadian"], *r["sekitar"])]
			assert not any(catatan) and "NO_PLATE" not in frappe.as_json([d["kartu"], l["baris"], s["baris"], r["kejadian"], r["sekitar"], mentah]), user
			assert laporan(None, H, H)["spbe"] == U, "its own SPBE by default"
			asing(user, A, tanpa)
		# who read the plate (Claude or the model) is a System Manager's alone, whichever door is asked
		frappe.set_user("Administrator")
		asli = frappe.db.get_value(DT, tanpa, ["data", "plate_reader"])
		isi = _data("PASSAGE", {"process": "NO", "opened_by": "NOT_APP", "plate": "D 1", "plate_by": "claude"})
		frappe.db.set_value(DT, tanpa, {"data": isi[1], "plate_reader": isi[0]["plate_reader"]}, update_modified=False)
		assert rinci(tanpa)["kejadian"]["pembaca"] == "Claude"
		for user in (setup.MOR_USER, setup.PERTAMINA_USER):
			frappe.set_user(user)
			form = frappe.get_doc(DT, tanpa)
			form.apply_fieldlevel_read_permissions()
			mentah = frappe.get_list(DT, filters={"name": tanpa}, fields=["*"])
			tahu = frappe.as_json([rinci(tanpa), lewat(A, H, H), semua(A, H, H), mentah, form.as_dict()]).lower()
			assert mentah and "claude" not in tahu and '"pembaca":' not in tahu, user
			try:
				ketemu = frappe.get_list(DT, filters={"name": tanpa, "plate_reader": "claude"}, pluck="name")
			except frappe.PermissionError:
				frappe.clear_messages()
			else:
				assert not ketemu, f"{user} found it by asking"
		frappe.set_user("Administrator")
		frappe.db.set_value(DT, tanpa, {"data": asli[0], "plate_reader": None}, update_modified=False)
		assert "pembaca" not in rinci(tanpa)["kejadian"]
		frappe.set_user(setup.MOR_USER)
		d, l, _, r = semua_jawab(A, tanpa)
		assert d["kartu"]["total"] == 6 and r["foto"]["cctv"] and l["baris"][-2]["foto_cctv"], (
			"mor3 reads its MOR, photos too"
		)
		assert l["baris"][-2]["photo_note"] == "OK" == r["kejadian"]["photo_note"], "mor3 reads what became of the photos"
		asing(setup.MOR_USER, B, frappe.db.get_value(DT, {"spbe": B, "code": "PASSAGE"}))
		frappe.set_user(setup.PERTAMINA_USER)
		assert laporan(B, H, H)["kartu"]["total"] == 1
		frappe.set_user(next(s["pemilik"] for s in setup.SITUS if s["kode"] == "MBD"))  # a BPT-only owner
		for f in (laporan, lewat, semua, lambda: rinci(tanpa)):
			peran.ditolak(f, "a BPT-only owner")
		frappe.set_user("Administrator")

	# the two lists share one call limit per user
	frappe.cache.delete(_kunci_batas("Administrator"), _kunci_batas(setup.MOR_USER))
	with patch(f"{__name__}.BATAS_DAFTAR", 3):
		lewat(A, H, H), semua(A, H, H), lewat(A, H, H)
		for f in (lewat, semua):
			try:
				f(A, H, H)
			except frappe.ValidationError as e:
				assert str(e) == SERING, e
				frappe.clear_messages()
			else:
				raise AssertionError(f"{f.__name__} has no call limit")
		laporan(A, H, H), rinci(tanpa)
		frappe.set_user(setup.MOR_USER)
		lewat(A, H, H)
		frappe.set_user("Administrator")
	assert 0 < frappe.cache.ttl(_kunci_batas("Administrator")) <= 60
	frappe.cache.delete(_kunci_batas("Administrator"), _kunci_batas(setup.MOR_USER))

	# the copy holds no gate events: refused, not "no vehicles"
	for mode in ("salinan", "sumbr"):
		with replikasi.konfig_uji(bpt_mode=mode):
			for f in (
				laporan, lewat, semua, lambda: rinci(tanpa),
				lambda: laporan_layar.susun("kejadian_gate", {"spbe": A, "dari": H, "sampai": H}),
			):  # fmt: skip
				peran.ditolak(f, mode)

	for f in (lewat, semua, rinci, laporan):
		assert (
			frappe.allowed_http_methods_for_whitelisted_func[f] == ["GET"] and f not in frappe.guest_methods
		)
		fitur = {"data_kendaraan", "pantau_spbe"} if f is rinci else "data_kendaraan"  # Pantau SPBE opens an event too
		assert peran.METODE_FITUR.get(f"bpt.kejadian.{f.__name__}") == fitur, f.__name__

	# the file: laporan()'s figures, every passing without the process, no photo, a formula kept as text
	lap = laporan_layar.susun("kejadian_gate", {"spbe": A, "dari": H, "sampai": H})
	kpi = {k["judul"]: k["nilai"] for k in lap["kpi"]}
	d = laporan(A, H, H)
	for judul, k in (
		("Kendaraan lewat", "total"),
		("Lewat proses", "proses"),
		("Tanpa proses", "tanpa"),
		("Belum pasti", "belum"),
	):
		assert kpi[judul] == d["kartu"][k], (judul, kpi)
	bagian = {b["judul"]: b for b in lap["bagian"]}
	daftar = bagian["Daftar kendaraan tanpa proses"]
	assert daftar["jumlah"] == 3 and any("=PT Uji" in r for r in daftar["baris"]), daftar["baris"]
	assert bagian["Kendaraan lewat per jam"]["total"][1:] == [2, 3, 1, 30], bagian["Kendaraan lewat per jam"][
		"total"
	]
	assert "files/" not in frappe.as_json(lap) and "NOT_APP" not in frappe.as_json(lap), (
		"a photo or a raw code in the file"
	)
	assert bagian["Alasan belum pasti"]["baris"] == [["terlalu dekat dengan truk sebelumnya", 1]], bagian["Alasan belum pasti"]
	_uji_berkas(lap)
	for saring in (
		{"spbe": A, "dari": "2026-12-01", "sampai": "2026-12-01"},
		{"dari": H},
		{"spbe": A, "dari": "x"},
	):
		try:
			laporan_layar.susun("kejadian_gate", saring)
		except ValueError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"accepted {saring}")
	frappe.set_user(setup.MOR_USER)
	try:
		laporan_layar.susun("kejadian_gate", {"spbe": B, "dari": H, "sampai": H})
	except ValueError:
		frappe.clear_messages()
	else:
		raise AssertionError("mor3 downloaded another MOR's report")


def _uji_bukan(A: str, lewat_):
	"""A person or a motorcycle on the loop, and a passing the gate's PC still looks at, are listed and in no figure."""
	import uuid
	from unittest.mock import patch

	from bpt import laporan_layar

	H = "2026-12-03"
	lewat_(f"{H} 08:00:00", "UNKNOWN", "NOT_APP", reason="NO_VEHICLE")
	lewat_(f"{H} 08:10:00", "UNKNOWN", "NOT_APP", reason="MOTORCYCLE")
	lewat_(f"{H} 08:20:00", "UNKNOWN", "NOT_APP", reason="NOT_SEEN")
	lewat_(f"{H} 08:30:00", "UNKNOWN", "NOT_APP")  # no reason given: still one that is not certain
	lewat_(f"{H} 08:40:00", "NO", "NOT_APP", photo_note="NO_PLATE")
	for data, sebab in (({}, "NO_VEHICLE"), ({"plate": "D 8129 ZV"}, None), ({"tag_plate": "D 8129 ZV"}, None)):
		d = periksa({"id": str(uuid.uuid4()), "revision": 2, "code": "PASSAGE", "at": f"{H}T08:00:00+07:00",
			"data": {"process": "UNKNOWN", "opened_by": "HAND", "reason": "NO_VEHICLE", **data}})  # fmt: skip
		assert d["reason"] == sebab, (data, d["reason"])
	dicek = lewat_(f"{H} 09:00:00", "NO", "NOT_APP", until=f"{H} 09:05:00", photo_note="WAITING")
	data = _data("PASSAGE", {"direction": None, "process": "NO", "opened_by": "NOT_APP", "photo_note": "OK", "checking": True})[1]
	foto_ada = lewat_(f"{H} 07:59:00", "NO", "NOT_APP", until=f"{H} 09:05:00", photo_note="OK", data=data)
	keadaan = lambda **k: [r["process"] for r in lewat(A, H, H, turun=0, **k)["baris"]]  # noqa: E731

	def pada(jam):
		return patch("frappe.utils.now_datetime", lambda: frappe.utils.get_datetime(f"{H} {jam}"))

	with pada("09:10:00"):
		assert keadaan() == [DICEK, "NO_VEHICLE", "MOTORCYCLE", "UNKNOWN", "UNKNOWN", "NO", DICEK], keadaan()
		for p, n in (("NO_VEHICLE", 1), ("MOTORCYCLE", 1), ("UNKNOWN", 2), ("NO", 1), (DICEK, 2), ("YES", 0)):
			assert keadaan(process=p) == [p] * n, (p, keadaan(process=p))
		assert keadaan(opened_by="NOT_APP") == [DICEK, "UNKNOWN", "UNKNOWN", "NO", DICEK], "a barrier no column shows"
		assert [r["opened_by"] for r in lewat(A, H, H, turun=0)["baris"]][:4] == ["NOT_APP", None, None, "NOT_APP"]
		assert rinci(dicek)["kejadian"]["process"] == rinci(foto_ada)["kejadian"]["process"] == DICEK
		d = _hitung(A, H_ := getdate(H), H_)
		assert d["kartu"] == {"total": 3, "proses": 0, "tanpa": 1, "belum": 2, "tanpa_terdaftar": 0}, d["kartu"]
		assert sum(d["jam"]) == d["cara"]["NOT_APP"] == d["tanpa_plat"] == 1 and d["arah"][""]["belum"] == 2
		assert {x["reason"]: x["n"] for x in d["sebab"]} == {"": 1, "NOT_SEEN": 1}, d["sebab"]
		isi = laporan_layar.kejadian_gate({"spbe": A, "dari": H, "sampai": H})
		tanpa = next(b for b in isi["bagian"] if b and b["judul"] == "Daftar kendaraan tanpa proses")
		assert len(tanpa["baris"]) == 1, tanpa
	with pada("09:58:00"):
		assert keadaan(process=DICEK) == [DICEK, DICEK]
	with pada("11:01:00"):  # the PC never came back to it: it is told as it is
		assert keadaan(process="NO") == ["NO"] * 3 and _hitung(A, H_, H_)["kartu"]["tanpa"] == 3


def _uji_kata():
	"""Every value the contract's section 4 lists has a word in `LABEL`; `seen_by`, `plate_by` and `camera_by` are not shown,
	and "claude" never leaves `_data` (`NETRAL`)."""
	import os

	assert {"io", "anpr", "rfid", "cameras"} <= LABEL["device"].keys()
	jalur = os.path.join(os.path.dirname(frappe.get_app_path("bpt")), KONTRAK)
	if not os.path.isfile(jalur):
		return
	bagian = re.search(r"\n## 4\. .*?\n## 5\. ", open(jalur).read(), re.DOTALL)[0]
	assert set(re.findall(r"^\| `([A-Z_]+)` \|", bagian, re.MULTILINE)) == {*DIKENAL, *PETUGAS} == LABEL["code"].keys()
	ada = {}
	for kode, isi in re.findall(r"^\| `([A-Z]+)` \| (.*) \|$", bagian, re.MULTILINE):
		for k, nilai in re.findall(r"`(\w+)` \(((?:of )?`[^)]*)\)", isi):
			k = "face" if (kode, k) == ("FACE", "result") else k  # BARRIER has a `result` too
			ada.setdefault(k, set()).update(set(re.findall(r"`(\w+)`", nilai)) - {"at", "until"})
	wajib = {"by", "face", "action", "which", "why", "result", "direction", "process", "opened_by", "photo_note", "what"}
	assert ada.keys() >= wajib and "MATCH" in ada["face"], ada
	for k in ada.keys() - {"seen_by", "plate_by", "camera_by", "refusal"}:
		assert ada[k] - {"claude"} <= LABEL.get(k, {}).keys(), (k, ada[k])


def _uji_sejak(A: str, baris):
	"""Since when the gate records: never, in the range or the period before it (no comparison then), long before."""
	from bpt import laporan_layar

	D = "CEK-LD"
	frappe.get_doc({"doctype": "SPBE", "kode": D, "nama_spbe": D, "mor": "MOR 3"}).insert(ignore_permissions=True)
	isi = lambda dari, sampai: laporan_layar.kejadian_gate({"spbe": D, "dari": dari, "sampai": sampai})  # noqa: E731

	def tolak(dari, sampai):
		try:
			isi(dari, sampai)
		except ValueError as e:
			return str(e)
		raise AssertionError(f"a report of {dari} to {sampai}")

	d = laporan(D, "2026-12-10", "2026-12-12")
	assert d["sejak"] is None and not d["utuh"], d["sejak"]
	assert tolak("2026-12-10", "2026-12-12") == "Gate ini belum mengirim kejadian."
	baris("2026-12-11 09:00:00", spbe=D, process_state="YES", opened_by="PASS")
	MULAI = "Catatan yang tersimpan mulai 11 Desember 2026."
	# inside the range, inside the three days before it, long before; a range that ended before it
	for dari, sampai, utuh in (("2026-12-10", "2026-12-12", False), ("2026-12-12", "2026-12-14", False), ("2026-12-15", "2026-12-17", True)):
		baris(f"{sampai} 10:00:00", spbe=D, process_state="YES", opened_by="PASS")
		d, x = laporan(D, dari, sampai), isi(dari, sampai)
		assert str(d["sejak"]).startswith("2026-12-11 09:00") and d["utuh"] is utuh, (dari, d["sejak"], d["utuh"])
		assert (MULAI in x["ringkas"]) is not utuh and any("periode sebelumnya" in k["ket"] for k in x["kpi"]) is utuh, (dari, x)
	assert tolak("2026-12-08", "2026-12-08") == f"Tidak ada kendaraan lewat pada 8 Desember 2026. {MULAI}"
	assert laporan(A, "2026-12-28", "2026-12-28")["utuh"]


def _uji_pc_basi(A: str, C: str, H: str, kini):
	"""A PC SPBE gone quiet: blind since its last report in every range that overlaps it, never read from the cache."""
	def lap(spbe, dari=H, sampai=H, t=f"{H} 15:20:00"):
		a, b = kini(t)
		with a, b:
			return laporan(spbe, dari, sampai)

	assert lap(C)["pc"] is None and lap(C)["buta_menit"] == 0
	frappe.db.savepoint("uji_pc")
	cctv._pc_uji(C, "Aktif", f"{H} 15:16:00")
	d = lap(C)
	assert d["pc"] == {"lapor": f"{H} 15:16:00", "basi": False} and d["buta_menit"] == 0, d["pc"]
	# the figures from the cache, the PC's silence as of now
	simpan = {}
	asli, ingatan.ingat = ingatan.ingat, lambda nama, bagian, hitung: simpan.setdefault(str(bagian), hitung())
	try:
		assert lap(C)["buta_menit"] == 0
		d = lap(C, t=f"{H} 16:00:00")
		assert d["pc"]["basi"] and d["buta_menit"] == 44 and len(simpan) == 1, (d["pc"], d["buta_menit"])
	finally:
		ingatan.ingat = asli
	assert d["buta"] == [{"alat": "Aplikasi gate", "menit": 44}] and d["deret"][15]["buta"] == 44, d["buta"]
	assert lap(C, "2026-12-27", "2026-12-27", f"{H} 16:00:00")["buta_menit"] == 0, "a range before the last report"
	# quiet since the day before: a range that ended then counts its evening, one that holds today counts both days
	frappe.db.rollback(save_point="uji_pc")
	cctv._pc_uji(C, "Aktif", "2026-12-27 22:00:00")
	d = lap(C, "2026-12-27", "2026-12-27")
	assert d["buta_menit"] == 120 and d["deret"][21]["buta"] == 0 and d["deret"][23]["buta"] == 60, d["buta_menit"]
	assert lap(C, "2026-12-29", "2026-12-30")["buta_menit"] == 0, "a range still to come"
	assert [x["buta"] for x in lap(C, "2026-12-27", "2026-12-29")["deret"]] == [120, 920, 0]
	frappe.db.rollback(save_point="uji_pc")
	cctv._pc_uji(C, "Aktif")
	d = lap(C)
	assert d["pc"] == {"lapor": None, "basi": True} and d["buta_menit"] == 0, "never reported: no time to count from"
	# with an EDGE_GAP and a silent PC at once: the union
	cctv._pc_uji(A, "Aktif", f"{H} 10:15:00")
	d = lap(A)
	assert d["buta_menit"] == 320 and d["buta"][0] == {"alat": "Aplikasi gate", "menit": 310}, d["buta"]
	frappe.db.rollback(save_point="uji_pc")


def _uji_berkas(lap: dict):
	import io

	from openpyxl import load_workbook

	from bpt import laporan as berkas

	assert berkas.pdf(lap)[:5] == b"%PDF-"
	sel = [
		c
		for ws in load_workbook(io.BytesIO(berkas.xlsx(lap)))
		for r in ws.iter_rows()
		for c in r
		if c.value == "=PT Uji"
	]
	assert sel and all(c.data_type == "s" for c in sel), "a formula ran in Excel"
