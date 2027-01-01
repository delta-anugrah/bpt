"""Failed face scans from a PC SPBE, with their photo, kept 30 days (Abel 2026-12-30; contract
`docs/superpowers/specs/2026-12-30-kontrak-wajah-gagal-v1.md`).

A photo here may show anyone who stood at the gate, without their consent: no name, plate or embedding comes along, the
DocType has no DocPerm but System Manager's, and every other reader goes through `daftar` and `foto`, behind the Setelan
Akses switch `wajah_gagal` (off for every role but Pemantau SPBE until a System Manager turns it on). `terima` is the PC's door,
`bersihkan` the age limit. Never log a photo's name or a reason beside a person."""

import hashlib
import re
import secrets
import time
from datetime import timedelta
from pathlib import Path

import frappe
from frappe.utils import cint

from bpt import akses, cctv, kejadian, peran, replikasi, spbe
from bpt import spbe as data_spbe  # the reads' `spbe` parameter hides the module

DT = "Wajah Gagal SPBE"
VERSI = 1
SIMPAN_HARI = 30  # by `waktu`, the photo with its row
BATAS_HARIAN = 500  # new rows per SPBE per day (site config `bpt_spbe_wajah_harian`)
BATAS_DAFTAR = 120  # `daftar` calls per user per minute
BATAS_FOTO = 600  # `foto` calls per user per minute: a page shows up to 100
POLA_ID = re.compile(r"[A-Za-z0-9_-]{8,100}", re.ASCII)
BERKAS = "wajah-"  # every photo's file name starts so: `_sapu` and the backup (bpt-cadangan.j2) go by it
KODE = ("pola", r"[A-Z_]{1,30}")
TOLAK = "Tidak diizinkan."
SERING = "Terlalu sering memuat wajah gagal. Coba lagi sebentar lagi."
# the screen's words, sent to the page as `label`; a newer gate's unknown code is shown as sent
LABEL = {
	"scan": {"register": "Daftar wajah", "gate": "Gate", "test": "Cek Wajah"},
	"alasan": {
		"NO_MATCH": "Tidak cocok dengan AMT terdaftar",
		"NOT_LIVE": "Dikira foto atau layar",
		"NO_FACE": "Tidak ada wajah di kamera",
		"TIMEOUT": "Waktu habis",
		"TOO_SMALL": "Wajah terlalu jauh",
		"YAW": "Wajah menoleh",
		"DARK": "Terlalu gelap",
		"BRIGHT": "Terlalu silau",
		"BLUR": "Gambar goyang atau buram",
		"MULTIPLE_FACES": "Lebih dari satu wajah",
		"NOT_SAME_FACE": "Foto tidak cocok satu sama lain",
		"FACE_TAKEN": "Wajah sudah terdaftar",
	},
}
URUT = ("waktu", "spbe", "scan", "alasan")


def pastikan() -> None:
	"""Called by `setup.ensure_setup`; idempotent."""
	frappe.db.add_index(DT, ["waktu"], "bpt_waktu")
	frappe.db.add_index(DT, ["spbe", "waktu"], "bpt_spbe_waktu")


def _batas_umur():
	return frappe.utils.now_datetime() - timedelta(days=SIMPAN_HARI)


# ---------- the PC's door ----------


def _nama(kode: str, id_: str) -> str:
	"""A scan's row: the same for a resend, and without its id, which says when and why it failed (the photo's address
	is in the web server's log)."""
	return f"{kode}:{hashlib.sha256(id_.encode()).hexdigest()[:32]}"


def _kunci_harian(kode: str) -> str:
	return frappe.cache.make_key(f"bpt_spbe_wajah_harian:{kode}:{frappe.utils.today()}")


# untyped parameters, as spbe.kirim: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def terima(id=None, waktu=None, scan=None, alasan=None, petunjuk=None, sha256=None, **kwargs):
	"""One failed scan, multipart: the fields and the file part `berkas` (WebP). `{versi, id, hasil, alasan?}`."""
	from bpt import perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, _terima, id, waktu, scan, alasan, petunjuk, sha256)


def _terima(id_, waktu, scan, alasan, petunjuk, sha256) -> dict:
	jaga = spbe._jaga("wajah")

	def jawab(hasil, sebab=None):
		spbe.audit(aksi="wajah", hasil=f"wajah:{hasil}", alasan=sebab, id=jaga.id, user=jaga.user, spbe=jaga.spbe)
		return {"versi": VERSI, "id": jaga.id, "hasil": hasil, **({"alasan": sebab} if sebab else {})}

	harian = spbe._angka_config("bpt_spbe_wajah_harian", BATAS_HARIAN)
	if harian is None:
		replikasi.tolak_terbatas("spbe:wajah-harian-config", user=jaga.user, path=replikasi.jalur())
	isi = spbe._foto_berkas()
	try:
		if type(id_) is not str or not POLA_ID.fullmatch(id_):
			raise spbe._Tolak("parameter")
		d = {
			"waktu": spbe._nilai("waktu", waktu, ("waktu",)),
			"scan": spbe._nilai("scan", scan, ("enum", tuple(LABEL["scan"]))),
			"alasan": spbe._nilai("alasan", alasan, KODE),
			"petunjuk": spbe._nilai("petunjuk", petunjuk, KODE) if petunjuk else None,
		}
	except spbe._Tolak:
		return jawab("tolak", "parameter")
	if salah := spbe._foto_ditolak(isi, sha256):
		return jawab("tolak", salah)
	if d["waktu"] < _batas_umur():
		return jawab("tolak", "kedaluwarsa")  # what `bersihkan` removed must not come back
	if d["waktu"] > frappe.utils.now_datetime() + timedelta(minutes=spbe.MENIT_MAJU):
		return jawab("tunda", "waktu-depan")
	frappe.db.commit()  # a fresh snapshot
	nama = _nama(jaga.spbe, id_)
	if frappe.db.exists(DT, nama):
		return jawab("sudah")
	kunci = _kunci_harian(jaga.spbe)
	if cint(frappe.cache.get(kunci)) >= harian:
		return jawab("tunda", "batas-harian")
	try:
		_simpan(nama, {**d, "spbe": jaga.spbe}, isi)
	except frappe.DuplicateEntryError, frappe.UniqueValidationError:  # the same scan sent twice at once
		frappe.db.rollback()
		frappe.clear_messages()
		return jawab("sudah")
	except frappe.QueryDeadlockError, frappe.QueryTimeoutError:
		frappe.db.rollback()
		return jawab("tunda", "sibuk")
	frappe.db.commit()
	frappe.cache.incrby(kunci, 1)
	frappe.cache.expire(kunci, spbe.DETIK_HARIAN)
	return jawab("ok")


def _simpan(nama: str, d: dict, isi: bytes) -> None:
	doc = frappe.new_doc(DT)
	doc.update({**d, "diterima": frappe.utils.now_datetime()})
	doc.flags.bpt_wajah = True
	doc.insert(ignore_permissions=True, set_name=nama)
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{BERKAS}{secrets.token_hex(12)}.webp",  # says nothing about the scan
			"attached_to_doctype": DT,
			"attached_to_name": nama,
			"is_private": 1,
			"content": isi,
		}
	).insert(ignore_permissions=True)


# ---------- the age limit and deleting an SPBE ----------


def _buang(nama: list) -> None:
	"""These rows with their photos, committed; the files leave the disk after the commit. No Deleted Document."""
	kejadian._lepas_foto(nama, DT)
	frappe.db.delete(DT, {"name": ("in", nama)})
	frappe.db.commit()


def bersihkan() -> int:
	"""Daily (hooks, long queue): rows past `SIMPAN_HARI` go with their photos; how many."""
	if replikasi.mode() not in ("tunggal", "sumber"):
		return 0
	n, selesai = 0, time.monotonic() + kejadian.BATAS_DETIK
	while time.monotonic() < selesai and (
		nama := frappe.get_all(DT, {"waktu": ("<", _batas_umur())}, pluck="name", order_by="waktu", limit=kejadian.BATAS_BERSIH)
	):
		_buang(nama)
		n += len(nama)
	sisa = _sapu()
	if n or sisa:
		spbe.audit(aksi="wajah-bersih", baris=n, sisa=sisa)
	return n


def _sapu() -> int:
	"""Photos past the age limit that no File row names (a worker killed between the commit and the delete, a restored
	backup): off the disk; how many."""
	batas, n = time.time() - (SIMPAN_HARI + 1) * 86400, 0
	tua = [p for p in Path(frappe.get_site_path("private", "files")).glob(f"{BERKAS}*.webp") if p.stat().st_mtime < batas]
	for i in range(0, len(tua), kejadian.BATAS_BERSIH):
		url = {f"/private/files/{p.name}": p for p in tua[i : i + kejadian.BATAS_BERSIH]}
		for u in set(url) - set(frappe.get_all("File", {"file_url": ("in", list(url))}, pluck="file_url")):
			url[u].unlink(missing_ok=True)
			n += 1
	return n


def hapus_spbe(kode: str) -> int:
	"""Every row of one SPBE (`bersihkan_spbe`, `hapus`); how many. IT COMMITS, like `kejadian.hapus_spbe`."""
	n = 0
	while nama := frappe.get_all(DT, {"spbe": kode}, pluck="name", limit=kejadian.BATAS_BERSIH):
		_buang(nama)
		n += len(nama)
	return n


# ---------- the page's reads ----------


def _cakupan(user: str) -> dict | None:
	"""The `SPBE` filters of what `user` may see, None for nothing. Judged per role that holds the switch: a mixed
	account never gets one role's scope through another role's switch. The SPBE roles are locked (`TANPA_CAKUPAN`), so an
	account of the site that is also a Pemantau SPBE by hand gets nothing either (as `pantau_spbe`)."""
	if user == "Administrator":
		return {}
	roles = akses.tanpa_campur(akses._peran_user(user))
	if "System Manager" in roles or akses.boleh_peran("wajah_gagal", roles & {peran.PERTAMINA}):
		return {}
	if akses.boleh_peran("wajah_gagal", roles & {peran.PERTAMINA_MOR}):
		mor = frappe.db.get_value("User", user, "bpt_mor")
		return {"mor": mor} if mor in {f"MOR {n}" for n in peran.MOR} else None
	if akses.boleh_peran("wajah_gagal", roles & {peran.PEMANTAU_SPBE}):
		kode = peran.kode_situs(user)
		return {"name": ("in", kode)} if kode else None
	return None


def _pilih() -> dict:
	"""The SPBEs the session's user may see the failed scans of, {code: name}; refused without the switch."""
	kejadian.jaga_salinan()
	saring = _cakupan(frappe.session.user)
	if saring is None:
		frappe.throw(TOLAK, frappe.PermissionError)
	return {
		s.name: s.nama_spbe or s.name
		for s in frappe.get_all("SPBE", filters=saring, fields=["name", "nama_spbe"], order_by="nama_spbe, name")
	}


def _rem(jenis: str, maks: int) -> None:
	user = frappe.session.user
	if not cctv._batas(user, frappe.cache.make_key(f"bpt_wajah_{jenis}:{user}"), maks):
		frappe.throw(SERING, frappe.RateLimitExceededError)


# `turun`, `mulai` and `per` untyped: a bad one falls back instead of raising a dialog
@frappe.whitelist(methods=["GET"])
def daftar(
	spbe: str | None = None, dari: str | None = None, sampai: str | None = None, scan: str | None = None,
	alasan: str | None = None, cari: str | None = None, urut: str = "waktu", turun=1, mulai=0, per=25,
) -> dict:  # fmt: skip
	"""One page of failed scans, `jumlah` per reason (whatever reason is picked), the SPBEs and the words."""
	situs = _pilih()
	_rem("daftar", BATAS_DAFTAR)
	dari, sampai = kejadian._rentang(dari, sampai)
	hasil = {"baris": [], "total": 0, "jumlah": {}, "spbe": situs, "dari": str(dari), "sampai": str(sampai), "label": LABEL}
	pilih = [spbe] if spbe else list(situs)
	if not pilih or not set(pilih) <= set(situs):
		return hasil
	filters = [
		["spbe", "in", pilih],
		["waktu", ">=", max(frappe.utils.get_datetime(dari), _batas_umur())],
		["waktu", "<", frappe.utils.get_datetime(sampai) + timedelta(days=1)],
		*([["scan", "=", scan]] if scan else []),
	]
	atau = None
	if kata := str(cari or "").strip().casefold():
		cocok = lambda peta: [k for k, v in peta.items() if kata in v.casefold() or kata in k.casefold()] or ["-"]  # noqa: E731 ("" would also match an empty hint)
		sebab = cocok(LABEL["alasan"])
		atau = [["spbe", "in", cocok(situs)], ["alasan", "in", sebab], ["petunjuk", "in", sebab]]
	hitung = lambda f, **k: frappe.get_all(DT, filters=f, or_filters=atau, fields=[*k.pop("kolom", ()), {"COUNT": "name", "as": "n"}], **k)  # noqa: E731
	hasil["jumlah"] = {r.alasan: r.n for r in hitung(filters, kolom=["alasan"], group_by="alasan", order_by="alasan")}
	if alasan:
		filters.append(["alasan", "=", alasan])
	urut = urut if urut in URUT else "waktu"
	arah = "desc" if cint(turun) else "asc"
	hasil["baris"] = frappe.get_all(
		DT,
		filters=filters,
		or_filters=atau,
		fields=["name as id", "spbe", "waktu", "scan", "alasan", "petunjuk"],
		order_by=f"{urut} {arah}, waktu {arah}, name {arah}",
		limit_start=min(max(cint(mulai), 0), 10**9),
		limit_page_length=cint(per) if cint(per) in kejadian.PER else kejadian.PER[1],
	)
	hasil["total"] = hitung(filters)[0].n
	# who looked at whose gate: these are pictures of people
	data_spbe.audit(aksi="wajah-lihat", user=frappe.session.user, spbe=spbe or "semua", baris=len(hasil["baris"]))
	return hasil


@frappe.whitelist(methods=["GET"])
def foto(id: str) -> None:
	"""One photo's bytes, never its file URL. A row that is gone, too old or outside the scope: the same refusal."""
	situs = _pilih()
	_rem("foto", BATAS_FOTO)
	r = frappe.db.get_value(DT, {"name": id}, ["name", "spbe", "waktu"], as_dict=True)
	berkas = (
		r
		and r.spbe in situs
		and r.waktu >= _batas_umur()
		and frappe.db.get_value("File", {"attached_to_doctype": DT, "attached_to_name": r.name}, "name")
	)
	try:
		isi = berkas and frappe.get_doc("File", berkas).get_content(encodings=[])
	except OSError:  # its file is gone (a restored backup has none): an error would put the row into the Error Log
		isi = None
	if not isi:
		frappe.throw(TOLAK, frappe.PermissionError)
	# Frappe answers `no-store` unless told otherwise, so no copy stays in the browser's cache
	frappe.local.response.update(
		type="download",
		filename="wajah-gagal.webp",
		filecontent=isi,
		content_type="image/webp",
		display_content_as="inline",
	)


# ---------- checks ----------


def _webp_uji(warna: int | None = None) -> bytes:
	"""A small WebP: noise, never the same bytes twice (Frappe would share the file), or a plain grey one."""
	import io
	import os

	from PIL import Image

	buf = io.BytesIO()
	gambar = Image.frombytes("RGB", (160, 90), os.urandom(160 * 90 * 3)) if warna is None else Image.new("RGB", (640, 360), (warna,) * 3)
	gambar.save(buf, "WEBP", quality=40)
	return buf.getvalue()


def isi_uji(kode: str, mor: str = "MOR 3", n: int = 30) -> int:
	"""Sample rows of a test SPBE (`SPBE-UJI...`) for `tools/wajah_desk.mjs`, its old ones deleted first: grey pictures, no
	person. A dev site only, tunggal or a test cloud; committed. The newest is a minute old, then one every 20 hours, so the last ones are
	past 20 days.
	bench --site bpt.localhost execute bpt.wajah_gagal.isi_uji --kwargs "{'kode': 'SPBE-UJI3'}" """
	from bpt import perangkat

	assert str(kode).startswith("SPBE-UJI"), "it deletes the SPBE's rows: a test SPBE only"
	assert frappe.local.site.endswith(".localhost") and replikasi.mode() in ("tunggal", "sumber"), "a dev *.localhost site only"
	perangkat._spbe_uji(kode, mor)
	hapus_spbe(kode)
	kini, scan, sebab = frappe.utils.now_datetime(), list(LABEL["scan"]), list(LABEL["alasan"])
	for i in range(cint(n)):
		d = {
			"spbe": kode, "waktu": kini - timedelta(minutes=1, hours=20 * i), "scan": scan[i % 3], "alasan": sebab[i % len(sebab)],
			"petunjuk": "DARK" if i % 4 == 0 else None,
		}  # fmt: skip
		_simpan(f"{kode}:uji-{i:04d}-{secrets.token_hex(4)}", d, _webp_uji(40 + 5 * i))
	frappe.db.commit()
	return cint(n)


def _check() -> str:
	"""`bench --site bpt.localhost execute bpt.wajah_gagal._check`: the door on a faked cloud, who sees what (page reads,
	the photo's File by URL, list, form load), the 30 days and a deleted SPBE. Rolled back, its files and Redis keys
	removed. Needs migrate and seed_demo."""
	import os

	from bpt import perangkat
	from bpt.replikasi import konfig_uji, log

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	tabel = (DT, "File", "User", "Deleted Document", "Comment", perangkat.DOCTYPE)
	sebelum = {t: frappe.db.count(t) for t in tabel}
	req, akun, berkas = getattr(frappe.local, "request", None), [], []
	replikasi.reset_tolak()
	akses.lupa()
	try:
		# no copy connected: with one, the cloud refuses Pertamina's roles
		with perangkat._tanpa_commit(), konfig_uji(bpt_replikasi_klien=None):
			_uji(akun, berkas)
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req
		frappe.db.rollback()
		akses.lupa()
		frappe.local.form_dict, frappe.local.response = frappe._dict(), frappe._dict(docs=[])
		for j in berkas:
			if os.path.exists(j):
				os.remove(j)
		for s in ("CEK-WA", "CEK-WB"):
			frappe.cache.delete(_kunci_harian(s))
		for u in akun:
			for k in (spbe._kunci_batas(u, "wajah"), *(frappe.cache.make_key(f"bpt_wajah_{j}:{u}") for j in ("daftar", "foto"))):
				frappe.cache.delete(k)
			frappe.clear_cache(user=u)
		replikasi.reset_tolak()
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	assert not log.tulis_tak_tercatat(), log.tulis_tak_tercatat()
	return "ok"


def _uji(akun: list, berkas: list) -> None:
	import io
	import os
	from unittest.mock import patch

	from frappe.core.doctype.file.utils import find_file_by_url
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import akun_pc, bersihkan_spbe, perangkat
	from bpt.replikasi import konfig_uji

	for s, mor in (("CEK-WA", "MOR 3"), ("CEK-WB", "MOR 1")):
		assert not frappe.db.exists("SPBE", s), f"SPBE {s} exists: delete the leftover test row"
		perangkat._spbe_uji(s, mor)
		frappe.cache.delete(_kunci_harian(s))
	pc = perangkat.siapkan_spbe("CEK-WA", "cek-wajah")[0]
	pc_bpt = akun_pc._buat_akun("cek-wajah@pc-bpt.invalid", "cek", akun_pc.PERAN, False, None)[0]
	akun += [pc, pc_bpt]
	sidik = secrets.token_hex(32)
	frappe.flags.bpt_perangkat = True
	try:
		frappe.get_doc(
			{"doctype": perangkat.DOCTYPE, "jenis": "SPBE", "spbe": "CEK-WA", "status": "Aktif", "user": pc, "sidik": sidik}
		).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_perangkat = None
	g, kini = secrets.token_hex(24), frappe.utils.now_datetime()
	iso = lambda t: spbe._iso(t)  # noqa: E731

	def kirim(user=pc, bagian="berkas", isi=None, **ganti):
		isi = _webp_uji() if isi is None else isi
		frappe.local.request = Request(
			EnvironBuilder(
				path="/api/method/bpt.wajah_gagal.terima",
				method="POST",
				headers={"X-BPT-Gerbang-Perangkat": g, "X-BPT-IP": perangkat.IP_UJI},
				data={bagian: (io.BytesIO(isi), "f.webp", "image/webp")},
			).get_environ()
		)
		frappe.set_user(user)
		frappe.cache.delete(spbe._kunci_batas(user, "wajah"))
		d = {
			"id": f"{secrets.token_hex(7)}-gate-NO_FACE", "waktu": iso(kini - timedelta(hours=1)), "scan": "gate", "alasan": "NO_FACE",
			"petunjuk": None, "sha256": hashlib.sha256(isi).hexdigest(), **ganti,
		}  # fmt: skip
		try:
			h = terima(**d)
			return h["hasil"], h.get("alasan")
		finally:
			frappe.set_user("Administrator")

	def file_dari(nama):
		f = frappe.get_doc("File", {"attached_to_doctype": DT, "attached_to_name": nama})
		berkas.append(f.get_full_path())
		return f

	# ---- the door
	with konfig_uji(bpt_mode="tunggal", bpt_perangkat_gerbang=g), perangkat._sidik_uji(sidik):
		perangkat._harus(kirim, frappe.PermissionError, "Ditolak. ID")
	with konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=g), perangkat._sidik_uji(sidik):
		for siapa in ("Administrator", pc_bpt):
			e = perangkat._harus(lambda siapa=siapa: kirim(siapa), frappe.PermissionError, "Ditolak. ID")
			assert perangkat._sebab(e) == "tolak:spbe:bukan-spbe", perangkat._sebab(e)
		satu, isi = "1798600000000-gate-NO_FACE-DARK", _webp_uji()
		audit = []
		with patch.object(spbe, "audit", lambda **k: audit.append(k)):
			assert kirim(id=satu, petunjuk="DARK", isi=isi) == ("ok", None)
		assert "NO_FACE" not in str(audit) and "wajah-" not in str(audit), f"the log says too much: {audit}"
		nama = _nama("CEK-WA", satu)
		assert "NO_FACE" not in nama and "17986" not in nama, "the photo's address says when and why"
		f = file_dari(nama)
		assert f.is_private and f.get_content(encodings=[]) == isi and "NO_FACE" not in f.file_url
		assert frappe.db.get_value(DT, nama, ["spbe", "scan", "alasan", "petunjuk"]) == ("CEK-WA", "gate", "NO_FACE", "DARK")
		assert not frappe.db.exists("Comment", {"reference_doctype": DT}), "Frappe's Attachment comment carries the URL"
		assert kirim(id=satu) == ("sudah", None) and frappe.db.count(DT, {"spbe": "CEK-WA"}) == 1
		# two at once: the row landed after this one looked
		ada = frappe.db.exists
		with patch.object(frappe.db, "exists", lambda dt, *a, **k: None if dt == DT else ada(dt, *a, **k)), patch.object(frappe.db, "rollback", lambda *a, **k: None):
			assert kirim(id=satu) == ("sudah", None)
		assert frappe.db.count("File", {"attached_to_doctype": DT, "attached_to_name": nama}) == 1
		png = b"\x89PNG" + os.urandom(64)
		for ganti, harap in (
			({"id": "../x"}, "parameter"), ({"id": None}, "parameter"), ({"id": ["a"]}, "parameter"), ({"scan": "lain"}, "parameter"),
			({"alasan": "<b>"}, "parameter"), ({"alasan": None}, "parameter"), ({"petunjuk": "a b"}, "parameter"),
			({"waktu": "kemarin"}, "parameter"), ({"waktu": "2026-12-30 10:00:00"}, "parameter"), ({"sha256": "x"}, "parameter"),
			({"sha256": "0" * 64}, "foto-sidik"), ({"bagian": "lain"}, "parameter"), ({"isi": png}, "foto-format"),
			({"isi": os.urandom(spbe.FOTO_MAKS + 1)}, "foto-besar"),
			({"waktu": iso(kini - timedelta(days=SIMPAN_HARI, minutes=1))}, "kedaluwarsa"),
		):  # fmt: skip
			assert kirim(**ganti) == ("tolak", harap), (ganti.keys(), harap)
		assert kirim(waktu=iso(kini + timedelta(minutes=10))) == ("tunda", "waktu-depan")
		assert int(frappe.cache.get(_kunci_harian("CEK-WA"))) == 1, "only a stored one counts"
		with konfig_uji(bpt_spbe_wajah_harian=1):
			assert kirim() == ("tunda", "batas-harian") and kirim(id=satu) == ("sudah", None)
		with konfig_uji(bpt_spbe_wajah_harian="x"):
			perangkat._harus(kirim, frappe.PermissionError, "Ditolak. ID")
		assert kirim(alasan="KODE_BARU", scan="test") == ("ok", None), "a newer gate's code"
		for n in frappe.get_all(DT, {"spbe": "CEK-WA"}, pluck="name"):
			file_dari(n)
	assert frappe.allowed_http_methods_for_whitelisted_func[terima] == ["POST"] and terima not in frappe.guest_methods

	# ---- who sees it
	lain = "CEK-WB:1798600000001-gate-NOT_LIVE"
	_simpan(lain, {"spbe": "CEK-WB", "waktu": kini, "scan": "gate", "alasan": "NOT_LIVE"}, _webp_uji())
	file_dari(lain)
	tua = "CEK-WA:1798600000002-gate-BLUR"
	_simpan(tua, {"spbe": "CEK-WA", "waktu": kini - timedelta(days=31), "scan": "gate", "alasan": "BLUR"}, _webp_uji())
	f_tua = file_dari(tua)

	def buat(tag, roles, mor=None):
		u = frappe.get_doc({"doctype": "User", "email": f"cek-wajah-{tag}@contoh.test", "first_name": tag, "send_welcome_email": 0})
		u.bpt_mor = mor
		u.extend("roles", [{"role": r} for r in roles])
		u.flags.no_welcome_mail = True
		u.insert(ignore_permissions=True)
		akun.append(u.name)
		return u.name

	pusat, mor3 = buat("pusat", [peran.PERTAMINA]), buat("mor3", [peran.PERTAMINA_MOR], "MOR 3")
	campur = buat("campur", [peran.PERTAMINA, peran.PERTAMINA_MOR], "MOR 3")
	kelola = buat("kelola", ["System Manager"])
	situs = frappe.db.get_value("Plant Floor", {"bpt_jenis": "SPBE", "bpt_data_contoh": 1}, ["name", "company"], as_dict=True)
	assert situs, "no sample SPBE: run bpt.setup.seed_demo first"
	frappe.db.set_value("SPBE", {"plant_floor": situs.name}, "plant_floor", None)  # its own gate row, back at the rollback
	frappe.db.set_value("SPBE", "CEK-WA", "plant_floor", situs.name)
	pemilik, operator, admin = (buat(t, [r]) for t, r in (("pemilik", peran.PEMILIK_SPBE), ("operator", peran.OPERATOR_SPBE), ("admin", peran.ADMIN_SPBE)))
	peran.atur(pemilik, situs.company)
	peran.atur(operator, situs.company, situs.name)
	peran.atur(admin, situs.company, situs.name)
	pantau = buat("pantau", [peran.PEMANTAU_SPBE])
	peran.atur_pantau(pantau, [situs.name])

	def lihat(user):
		"""The test SPBEs whose rows and photos `user` gets, "-" when refused; every File side door must stay shut."""
		frappe.set_user(user)
		akses.lupa()
		try:
			dapat = set()
			for r, s in ((nama, "CEK-WA"), (lain, "CEK-WB")):
				try:
					frappe.local.response = frappe._dict(docs=[])
					foto(r)
					assert frappe.response.type == "download" and frappe.response.filecontent[:4] == b"RIFF"
					dapat.add(s)
				except frappe.PermissionError:
					pass
			try:
				d = daftar(per=100, dari=frappe.utils.add_days(frappe.utils.today(), -1))
				assert {b.spbe for b in d["baris"]} & {"CEK-WA", "CEK-WB"} == dapat, (user, dapat)
				assert tua not in {b.id for b in d["baris"]} and "file" not in str(d["baris"][:1])
				for s in {"CEK-WA", "CEK-WB"} - dapat:
					assert s not in d["spbe"] and not daftar(spbe=s)["total"], (user, s)
			except frappe.PermissionError:
				dapat = "-"
			if user not in ("Administrator", kelola):
				assert not frappe.has_permission(DT, "read"), user
				if user != pc:  # it owns the File it sent; `auth._saring_pc` keeps the account to its own doors
					assert find_file_by_url(f.file_url) is None, f"{user} downloads the photo by its URL"
					assert not frappe.get_list("File", filters={"name": f.name}), f"{user} lists the photo's File"
				for metode in ("getdoc", "get_docinfo"):
					over = frappe.get_attr(frappe.get_hooks("override_whitelisted_methods")[f"frappe.desk.form.load.{metode}"][-1])
					frappe.local.response = frappe._dict(docs=[])
					perangkat._harus(lambda over=over: over(doctype=DT, name=nama), frappe.PermissionError)
			return dapat
		finally:
			frappe.clear_messages()
			frappe.set_user("Administrator")
			akses.lupa()

	dua, semua = {"CEK-WA", "CEK-WB"}, (pusat, mor3, campur, pemilik, operator, admin, pc)
	akses._tulis(akses.BAWAAN)
	assert lihat(pantau) == {"CEK-WA"}, "a Pemantau SPBE sees the SPBEs picked for it, by default"
	assert lihat("Administrator") == lihat(kelola) == dua
	assert [lihat(u) for u in semua] == ["-"] * len(semua)
	nyala = lambda *r: akses._tulis({k: b | {"wajah_gagal"} if k in r else b for k, b in akses.BAWAAN.items()})  # noqa: E731
	nyala(*akses.ATUR)
	assert [lihat(u) for u in semua] == [dua, {"CEK-WA"}, dua, "-", "-", "-", "-"]
	akses._tulis({**akses.BAWAAN, peran.PEMANTAU_SPBE: akses.BAWAAN[peran.PEMANTAU_SPBE] - {"wajah_gagal"}})
	assert lihat(pantau) == "-", "a Pemantau SPBE with the switch off"
	nyala(peran.PERTAMINA_MOR)
	assert [lihat(u) for u in semua] == ["-", {"CEK-WA"}, {"CEK-WA"}, "-", "-", "-", "-"], "MOR's switch gave Pertamina's scope"
	frappe.db.set_value("User", mor3, "bpt_mor", None)
	assert lihat(mor3) == "-", "a MOR user without a MOR"
	for mode_ in ("salinan", "sumbr"):
		with konfig_uji(bpt_mode=mode_):
			for fn in (daftar, lambda: foto(nama)):
				perangkat._harus(fn, frappe.PermissionError)
	perangkat._harus(lambda: foto(tua), frappe.PermissionError, TOLAK)
	perangkat._harus(lambda: foto("tidak-ada"), frappe.PermissionError, TOLAK)
	with patch("frappe.core.doctype.file.file.File.get_content", side_effect=FileNotFoundError):
		perangkat._harus(lambda: foto(nama), frappe.PermissionError, TOLAK)

	# ---- the list
	kemarin = frappe.utils.add_days(frappe.utils.today(), -1)  # just past midnight, an hour ago is yesterday
	dua_hari = lambda spbe, **k: daftar(spbe=spbe, dari=kemarin, **k)  # noqa: E731
	d = dua_hari("CEK-WA")
	assert d["total"] == 2 and d["jumlah"] == {"NO_FACE": 1, "KODE_BARU": 1}, d
	d = dua_hari("CEK-WA", alasan="NO_FACE")
	assert [b.id for b in d["baris"]] == [nama] and d["jumlah"] == {"NO_FACE": 1, "KODE_BARU": 1}, d
	for cari, n in (("terlalu GELAP", 1), ("tidak ada wajah", 1), ("cek-wa", 2), ("kode_xx", 0), ("%", 0), ("'", 0)):
		assert dua_hari("CEK-WA", cari=cari)["total"] == n, cari
	assert dua_hari("CEK-WA", scan="test")["total"] == 1
	d = dua_hari("CEK-WA", urut="name; drop table x", turun="x", mulai="-1", per=7)
	assert d["total"] == 2 and d["baris"][0].waktu <= d["baris"][1].waktu
	assert daftar(spbe="CEK-WA", dari="2020-01-01", sampai=frappe.utils.today())["total"] == 2, "older than 30 days shown"

	# ---- only the door writes it
	doc = frappe.get_doc(DT, nama)
	for fn in (doc.save, doc.delete):
		perangkat._harus(lambda fn=fn: fn(ignore_permissions=True), frappe.PermissionError, "ditulis oleh sistem")
	assert frappe.get_doc("SPBE", "CEK-WB")._punya_data(), "an SPBE with only failed scans counts as empty"
	indeks = {r.Key_name for r in frappe.db.sql(f"show index from `tab{DT}`", as_dict=True)}
	assert {"bpt_waktu", "bpt_spbe_waktu"} <= indeks, f"run migrate: {indeks}"

	# ---- 30 days, then a whole SPBE
	uji = {nama, lain, tua, *frappe.get_all(DT, {"spbe": "CEK-WA"}, pluck="name")}

	def setelah_commit():
		for fn in list(frappe.db.after_commit._functions):  # this check's files only
			if getattr(fn, "args", None) and all(b.attached_to_name in uji for b in fn.args[0]):
				fn()
		frappe.db.after_commit.reset()

	frappe.db.after_commit.reset()
	with patch.object(replikasi, "mode", return_value="salinan"):
		assert bersihkan() == 0
	assert bersihkan() >= 1 and not frappe.db.exists(DT, tua) and not frappe.db.exists("File", f_tua.name)
	assert os.path.exists(f_tua.get_full_path()), "a file left the disk before the commit"
	setelah_commit()
	assert not os.path.exists(f_tua.get_full_path()) and os.path.exists(f.get_full_path()) and bersihkan() == 0
	assert not frappe.db.exists("Deleted Document", {"deleted_name": tua})
	folder, lama = Path(frappe.get_site_path("private", "files")), time.time() - 32 * 86400
	yatim, muda = folder / f"{BERKAS}cek-{sidik[:8]}.webp", folder / f"{BERKAS}cek-{sidik[8:16]}.webp"
	berkas += [str(yatim), str(muda)]
	for p in (yatim, muda):
		p.write_bytes(b"x")
	for p in (yatim, f.get_full_path()):
		os.utime(p, (lama, lama))
	assert _sapu() >= 1 and not yatim.exists() and muda.exists() and os.path.exists(f.get_full_path())
	assert "bpt.wajah_gagal.bersihkan" in frappe.get_hooks("scheduler_events")["daily_long"], "restart bench, clear-cache"
	assert bersihkan_spbe.rencana("CEK-WA")[DT] == 2 and hapus_spbe("CEK-WA") == 2
	setelah_commit()
	assert not os.path.exists(f.get_full_path()) and frappe.db.exists(DT, lain)
