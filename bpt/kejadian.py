"""Gate events from a PC SPBE into the cloud: the door `bpt.kejadian.terima` (design 2026-12-29-gate-events 5.5;
contract `docs/superpowers/specs/2026-12-29-kontrak-kejadian-v1.md`).

The device checks are `spbe._jaga`'s; the call limit (`spbe.BATAS_PINTU["kejadian"]`), the named lock and the daily cap
are this door's own: a backlog after an outage must not eat the ones visits use. An item is judged alone; the newest
`revision` of an event wins. Items are committed `POTONG` at a time."""

import json
import re
import secrets
import time
from datetime import timedelta
from functools import partial

import frappe

from bpt import replikasi, retest, spbe, utils

DT = "Kejadian Gate SPBE"
VERSI = 1
BATAS_KEJADIAN = 200  # items per call
BATAS_HARIAN = 5000  # new rows per SPBE per day (site config `bpt_spbe_harian_kejadian`)
DATA_MAKS = 4096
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
PLAT = ("pola", r"[A-Z0-9 ]{1,15}")
# PASSAGE's enumerated columns: (values, required)
PILIHAN = {
	"direction": (("IN", "OUT"), False),
	"process": (("YES", "NO", "UNKNOWN"), True),
	"opened_by": (("PASS", "HAND", "EMERGENCY", "NOT_APP", "UNKNOWN"), True),
}
# the column of a `data` key whose name Frappe cannot use (`process` would hide Meta.process)
KOLOM = {"process": "process_state"}
# columns taken from `data`; None unless the code gives them, so a new revision clears what it no longer says
DARI_DATA = (*(KOLOM.get(k, k) for k in PILIHAN), "reason", "allowed", "plate", "tag_plate")


def pastikan() -> None:
	"""Called by `setup.ensure_setup`; idempotent."""
	frappe.db.add_index(DT, ["spbe", "at"], "bpt_spbe_at")
	frappe.db.add_index(DT, ["spbe", "code", "at"], "bpt_spbe_code_at")


def _data(code: str, data) -> tuple[dict, str]:
	"""(columns from `data`, the JSON to store). `<` and `>` are stored as JSON escapes: the same data when parsed,
	no HTML in the column and nothing for Frappe's sanitiser to rewrite."""
	if type(data) is not dict:
		raise spbe._Tolak("data-tipe")
	if code == "TAG" and data.get("tag") is not None and type(data["tag"]) is not str:
		raise spbe._Tolak("tag-tipe")
	if type(data.get("tag")) is str:
		data = {**data, "tag": data["tag"][-4:]}  # never a full EPC, whatever the code
	try:
		teks = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
	except ValueError, RecursionError:
		raise spbe._Tolak("data-tipe") from None
	if not retest._utf8(teks):
		raise spbe._Tolak("teks-tidak-aman")
	if len(teks.encode()) > DATA_MAKS:
		raise spbe._Tolak("data-rentang")
	kolom = dict.fromkeys(DARI_DATA)
	if code in DIKENAL:
		for k in ("plate", "tag_plate"):
			if data.get(k) is not None:
				kolom[k] = spbe._nilai(k, data[k], PLAT)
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
	doc.update({**d, **_truk(mor, d["plate"]), "spbe": jaga.spbe, "received_at": frappe.utils.now_datetime()})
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
				utils.publish_spbe(jaga.spbe)  # sent at the commit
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
	# a fresh snapshot, then the rows locked (by name: `unggah_foto` takes the same lock), so no photo lands unseen
	frappe.db.commit()
	frappe.db.sql(f"select name from `tab{DT}` where name in %s for update", (semua,))
	berkas = frappe.get_all("File", {"attached_to_doctype": DT, "attached_to_name": ("in", semua)}, ["*"])
	if berkas:
		frappe.db.delete("File", {"name": ("in", [f.name for f in berkas])})
		frappe.db.after_commit.add(partial(_buang_berkas, [frappe.get_doc({**f, "doctype": "File"}) for f in berkas]))
	if berfoto:
		frappe.db.set_value(DT, {"name": ("in", berfoto)}, {"foto_cctv": None, "foto_plat": None}, update_modified=False)
	if tua:
		frappe.db.delete(DT, {"name": ("in", tua)})
	frappe.db.commit()
	return {"foto": len(berkas), "baris": len(tua)}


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
				spbe.audit(aksi="kejadian-bersih-gagal", berkas=f.file_url, sebab=type(e).__name__)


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


# ---------- checks ----------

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
	from unittest.mock import ANY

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
	utils.publish_spbe = terbit.append
	try:
		assert hasil([satu]) == ["baru"] and hasil([satu]) == ["sudah"]
		assert terbit == ["CEK-KA"], f"one publish per batch that stored something: {terbit}"
	finally:
		utils.publish_spbe = asli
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
	j = proses(jb, [dua])[0]
	assert j == {"id": ID1, "hasil": "tolak", "alasan": "id-spbe-lain"}, j

	# a newer gate: an unknown code, its data kept as sent (a `<` too, stored escaped), no columns taken from it
	baru = {**satu, "id": ID2, "code": "KODE_BARU", "data": {"x": 1, "plate": "<b>", "process": "MAYBE"}}
	assert hasil([baru]) == ["baru"]
	assert data_isi(ID2) == baru["data"] and "<" not in frappe.db.get_value(DT, ID2, "data")
	assert not frappe.db.get_value(DT, ID2, "plate")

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

	contoh = _contoh_kontrak()
	if contoh is None:
		print(f"kejadian._check_terima: {KONTRAK} not found, contract examples skipped")
	else:
		assert {c["code"] for c in contoh} == DIKENAL, sorted(c["code"] for c in contoh)
		jawab = proses(ja, contoh)
		assert [h["hasil"] for h in jawab] == ["baru"] * len(contoh), jawab
		for c in contoh:
			assert data_isi(c["id"]) == c["data"], c["code"]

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
	_satu, utils.publish_spbe = pecah, terbit.append
	try:
		proses(ja, banyak)
	except RuntimeError:
		pass
	else:
		raise AssertionError("the second chunk did not raise")
	finally:
		_satu, utils.publish_spbe = asli_satu, asli_terbit
	assert terbit == ["CEK-KA"], terbit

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
		with perangkat._tanpa_commit(), patch.object(utils, "publish_spbe", lambda *a: None):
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
			assert frappe.db.get_value(DT, lama, ["foto_cctv", "foto_plat"]) == (None, None)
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
	finally:
		frappe.db.rollback()
		for j in jalur:
			if os.path.exists(j):
				os.remove(j)
	sesudah = {t: frappe.db.count(t) for t in sebelum}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return "ok"
