"""The weighing station's camera (PERTA PAS, role `pas`: station 12 on the default layout): one panorama of the turning cylinder, read by nexio-pro-vision (NRP and
production date), stored on a Retest Tabung with its photo and shown in BPT Live (Abel 2026-11-15, demo 2026-11-16).

shortcut: demo path only. `terima` runs in mode tunggal for a System Manager (`isi_contoh` is the bench path that
calls it) and makes the retest itself from `tiruan.bangkit` (the other stations are simulated). Replaced after the
demo by the real path: the camera's reads matched to the cylinder and sent through the device gate, with photo
replication to the copy.

The real path's photo door is `unggah` (jalur retest C3, kontrak-retest-v1 section 6): a PC BPT posts each photo its
retest announced (`foto: [{stasiun, sha256}]` through `retest.kirim`), checked against that SHA-256 and stored as sent."""

import base64
import binascii
import contextlib
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import uuid
import zlib
from datetime import datetime

import frappe

from bpt import peran, replikasi, retest, tiruan, utils

PENGIRIM = "kamera-demo"  # the idempotency key's account part (`retest._simpan`); not a User
UJI = "uji-"  # id prefix of baca_manual's sample reads (uji_ragu, Simulasi salah baca): not real reads, never lent
STATUS = ("OK", "NG")
FOTO_MAKS = 6_000_000  # bytes of the decoded JPEG `terima` takes
LEBAR_MAKS = 4000  # px: a panorama is long and low; wider is scaled down before it is stored
PIKSEL_MAKS = 40_000_000  # nexio's panorama is ~17000 x 400 (7 Mpx); Pillow only refuses above ~179 Mpx
POLA_ID = re.compile(r"[A-Za-z0-9._-]{1,40}", re.ASCII)
COBA_BANGKIT = 30  # sample retests tried until one reaches the weighing (an early afkir never gets there)


def _teks(nama: str, x) -> str | None:
	try:
		return retest._nilai(nama, x, ("teks",))
	except retest._Tolak:
		frappe.throw(f"{nama} tidak valid.")


def _foto(b64: str) -> bytes:
	"""Decoded, checked and re-encoded as a plain JPEG: drops EXIF and anything that is not an image."""
	from PIL import Image

	try:
		mentah = base64.b64decode(b64 or "", validate=True)
	except binascii.Error, ValueError:
		frappe.throw("Foto tidak valid.")
	if not mentah or len(mentah) > FOTO_MAKS:
		frappe.throw("Foto tidak valid.")
	keluar = io.BytesIO()
	try:
		img = Image.open(io.BytesIO(mentah))
		# the size is known before decoding: a small file that decodes to a huge bitmap is refused first
		if img.format != "JPEG" or img.width * img.height > PIKSEL_MAKS:
			raise ValueError("ukuran")
		img.draft("RGB", (LEBAR_MAKS, img.height))
		img = img.convert("RGB")
		if img.width > LEBAR_MAKS:
			img = img.resize((LEBAR_MAKS, max(1, round(img.height * LEBAR_MAKS / img.width))))
		img.save(keluar, "JPEG", quality=85)
	except Exception:
		frappe.throw("Foto tidak valid.")
	return keluar.getvalue()


def kondisi_file(user: str | None = None, doctype: str | None = None) -> str:
	"""permission_query_conditions for File (hooks.py): a Retest Tabung attachment lists only when its retest is in
	the user's own Retest Tabung list (peran's scope through Frappe's User Permissions)."""
	user = user or frappe.session.user
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return ""
	tanpa = "(ifnull(`tabFile`.`attached_to_doctype`, '') != 'Retest Tabung')"
	# a user without Retest Tabung read (a PC account, Guest) would make get_list raise and break every File list
	if not frappe.permissions.has_permission("Retest Tabung", "read", user=user, print_logs=False):
		return tanpa
	try:
		boleh = frappe.get_list(
			"Retest Tabung", fields=["name"], order_by="", limit_page_length=0, user=user, run=0
		)
	except frappe.PermissionError:
		frappe.clear_messages()
		return tanpa
	return f"(ifnull(`tabFile`.`attached_to_doctype`, '') != 'Retest Tabung' or `tabFile`.`attached_to_name` in ({boleh}))"


def _retest(
	id_kamera: str, no_seri_asli: str | None, kode_bpt: str | None = None, tata: dict | None = None
) -> dict:
	"""A sample retest that passes the weighing (`pas`, station 12 on the default layout) on the BPT's own layout
	`tata` (setup._tata; Jesse 2026-10-29), its cylinder identified by the registered serial when given."""
	seed = zlib.crc32(id_kamera.encode()) % 10**6
	kunci = (tata or {}).get("kunci") or tiruan.KUNCI
	pas = next(k for k, v in kunci.items() if v == "pas")
	for nomor in range(1, COBA_BANGKIT + 1):
		r = tiruan.bangkit(seed, nomor, datetime.now(tiruan.ZONA), kunci, (tata or {}).get("menit"))
		if any(j["langkah"] == pas for j in r.get("jejak", [])):
			break
	r["id_mesin"] = f"kamera-{id_kamera}"
	if no_seri_asli:
		angka = "".join(c for c in no_seri_asli if c.isdigit())[:60]
		# per BPT: the same demo cylinder at another BPT would be `tabung-bpt-lain` (retest._tulis)
		r["kode"] = f"{kode_bpt or 'BPT'}-NRP-{angka}" if angka else r["kode"]
		r["no_seri"] = no_seri_asli
	return r


@frappe.whitelist(methods=["POST"])
def terima(
	plant_floor, id_kamera, status, no_seri=None, produksi=None, yakin=None, foto=None, no_seri_asli=None
):
	"""One camera inspection: a new retest at `plant_floor` with the camera's read and photo. Idempotent by
	`id_kamera` (nexio's inspection id): a resend answers `sudah` and changes nothing. A doubtful read is held for
	the second reader (`baca_manual`): photo stored, camera fields blank, `ditahan` 1."""
	return _terima(
		plant_floor, id_kamera, status, no_seri, produksi, yakin, foto, no_seri_asli, cadangan=True
	)


def _terima(
	plant_floor,
	id_kamera,
	status,
	no_seri=None,
	produksi=None,
	yakin=None,
	foto=None,
	no_seri_asli=None,
	cadangan=False,
):
	"""`terima`'s core. `cadangan`: a real camera read may go to the second reader; `isi_contoh`'s fixed sample
	reads never do (they are written as nexio gave them)."""
	from bpt import baca_manual

	frappe.only_for("System Manager")
	if replikasi.mode() != "tunggal":
		frappe.throw("Kamera demo hanya di mode tunggal.")
	if not isinstance(plant_floor, str) or not frappe.db.exists(
		"Plant Floor", peran.BPT | {"name": plant_floor}
	):
		frappe.throw("BPT tidak ada.")
	if not isinstance(id_kamera, str) or not POLA_ID.fullmatch(id_kamera):
		frappe.throw("id_kamera tidak valid.")
	if status not in STATUS:
		frappe.throw("status tidak valid.")
	no_seri, produksi, no_seri_asli = (
		_teks("no_seri", no_seri),
		_teks("produksi", produksi),
		_teks("no_seri_asli", no_seri_asli),
	)
	try:
		yakin = None if yakin in (None, "") else float(yakin)
	except TypeError, ValueError:
		frappe.throw("yakin tidak valid.")
	if yakin is not None and not 0 <= yakin <= 100:
		frappe.throw("yakin tidak valid.")
	jpeg = _foto(foto) if foto else None

	kode_bpt = frappe.db.get_value("Plant Floor", plant_floor, "bpt_kode")
	data, kode = retest.periksa_retest(
		_retest(id_kamera, no_seri_asli, kode_bpt, retest._tata(plant_floor)), plant_floor
	)
	if kode:
		frappe.throw(f"Retest ditolak: {kode}")
	jaga = frappe._dict(
		user=PENGIRIM,
		plant_floor=plant_floor,
		harian=retest.batas_harian() or retest.BATAS_HARIAN,
		tabung_baru=0,
	)
	h = retest._simpan(jaga, data, retest._stasiun(plant_floor), {})
	if h["hasil"] != "baru":
		return h
	berkas = {"content": jpeg} if jpeg else None
	if cadangan and jpeg and baca_manual.aktif() and baca_manual.ragu(status, no_seri, produksi, yakin):
		_pasang(h["nama"], None, None, None, yakin, berkas)
		baca_manual.masuk(h["nama"], plant_floor, status, no_seri, produksi, yakin)
		utils.publish(plant_floor)
		return {**h, "cocok": 0, "ditahan": 1}
	doc = _pasang(h["nama"], status, no_seri, produksi, yakin, berkas)
	utils.publish(plant_floor)
	return {**h, "cocok": doc.kamera_cocok}


def _pasang(nama: str, status, no_seri, produksi, yakin, berkas: dict | None, url: str | None = None):
	"""Write the camera's read on retest `nama`; `berkas` ({"content": jpeg}) becomes a private File attached to this
	retest so peran's scope covers it; `url` is a photo already attached to it (`pinjam_foto`)."""
	doc = frappe.get_doc("Retest Tabung", nama)
	# a PC BPT's retest (it announced photos) keeps its own kamera_cocok, the last camera's session match, while the
	# second reader holds and settles the read; RetestTabung.validate would re-derive it from the serial
	doc.flags.bpt_cocok_tetap = bool(doc.foto_sidik)
	doc.kamera_status, doc.kamera_no_seri, doc.kamera_produksi, doc.kamera_yakin = (
		status,
		no_seri,
		produksi,
		yakin,
	)
	if url:
		doc.foto_kamera = url
	if berkas:
		f = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"kamera-{doc.name}.jpg",
				"attached_to_doctype": "Retest Tabung",
				"attached_to_name": doc.name,
				"attached_to_field": "foto_kamera",
				"is_private": 1,  # Frappe serves it only to who may read the retest (peran's scope)
				**berkas,
			}
		).insert(ignore_permissions=True)
		doc.foto_kamera = f.file_url
	# no Version row: its diff would carry kamera_yakin (permlevel 1) to every reader of the retest through
	# getdoc's docinfo, and show when a held read was settled (leak hunt 2026-11-18)
	doc.save(ignore_permissions=True, ignore_version=True)  # save() overwrites flags.ignore_version
	return doc


# real camera reads (not `isi_contoh`'s samples, not Retest Demo's borrowed photos): baca_manual's spot checks and recap
ASLI = [
	["id_mesin", "like", f"{PENGIRIM}:kamera-%"],
	["id_mesin", "not like", f"{PENGIRIM}:kamera-contoh-%"],
	["id_mesin", "not like", f"{PENGIRIM}:kamera-{UJI}%"],  # uji_ragu's and Simulasi salah baca's sample reads
	["foto_kamera", "like", "/private/files/%"],
]
# a PC BPT's read: its first station's photo, named by `_unggah` (`foto-<RTB>-stNN-`), never a demo path's `kamera-`
ASLI_PC = [["foto_kamera", "like", "/private/files/foto-RTB-%"]]


def asli(*filters, limit: int | None = None) -> list:
	"""Names of the retests with a real camera read matching `filters`: the demo path's (`ASLI`) and a PC BPT's
	(`ASLI_PC`, Abel 2026-12-03). The two never overlap (another photo name), so nothing is counted twice."""
	nama = []
	for jenis in (ASLI, ASLI_PC):
		nama += frappe.get_all("Retest Tabung", filters=[*jenis, *filters], pluck="name", limit=limit)
	return nama


def contoh_foto() -> list:
	"""The bridge's latest camera reads with a photo; Retest Demo lends them to its retests (`pinjam_foto`). A read
	still held by the second reader (blank status) is skipped: Retest Demo never lends a blank read."""
	return frappe.get_all(
		"Retest Tabung",
		filters=[
			["id_mesin", "like", f"{PENGIRIM}:%"],
			["id_mesin", "not like", f"{PENGIRIM}:kamera-{UJI}%"],  # a simulation's read is no sample to lend
			["foto_kamera", "like", "/private/files/%"],
			["kamera_status", "in", ["OK", "NG"]],
		],
		fields=["foto_kamera", "kamera_status", "kamera_no_seri", "kamera_produksi", "kamera_yakin"],
		order_by="creation desc",
		limit=len(CONTOH),  # the newest only, so Retest Demo lends the twelve samples (7 OK : 5 NG), not older reads
	)


def pinjam_foto(nama: str, c) -> None:
	"""shortcut: a Retest Demo retest shows a real station 12 read and photo (another cylinder's, the same file on disk:
	only a File row is added), so every demo retest has one; replaced when the camera sends each cylinder's own.
	The photo may come from another sample BPT, so that BPT's operators can open it: accepted only because both run in
	mode tunggal on sample BPTs (`bpt_data_contoh`) with the demo video's photos; never on a real bengkel."""
	asal = frappe.db.get_value(
		"File", {"file_url": c.foto_kamera}, ["file_name", "file_size", "content_hash"], as_dict=True
	)
	if not asal:
		return
	# db_insert, not insert: File.before_insert re-reads and re-hashes the JPEG (EXIF strip) and wrote a new copy on disk
	frappe.get_doc(
		{
			"doctype": "File",
			"name": frappe.generate_hash(length=10),
			"file_url": c.foto_kamera,
			"is_private": 1,
			"attached_to_doctype": "Retest Tabung",
			"attached_to_name": nama,
			"attached_to_field": "foto_kamera",
			"folder": "Home/Attachments",
			**asal,
		}
	).db_insert()
	_pasang(nama, c.kamera_status, c.kamera_no_seri, c.kamera_produksi, c.kamera_yakin, None, c.foto_kamera)


# Twelve real panoramas of the PC AI's replay (run1127, the r14 model) in bpt/kamera_contoh/, 7 OK and 5 NG; the OK
# ones with their production date read (Abel 2026-12-09), every NG one reads nothing at all (Abel 2026-12-10: an NG
# sample is a stamp nobody can read, "tidak terbaca": worn, painted over or rusty; r14 read no NRP on any of the
# cylinder's panoramas, and no PROD by eye; the misread p03, p06 and p09 left): the demo droplet has no camera, so
# `isi_contoh` stores them as if a camera had sent them. NRP and PROD exactly as the station's ocr-nrp/ocr-prod tools read that panorama with r14 (2,490 panoramas
# scanned, these where PROD reads), misreads included, NRP written 3-3-6 as `baca_manual.normal_nrp` does and PROD
# `PROD MM-YYYY` as `normal_prod` does (r14 gave e.g. "104027161201", "PROD112019"; the card shows the text as stored,
# Abel 2026-12-09: one format on every card); `yakin` is r14's NRP confidence x 100. The last field is the
# cylinder's registered NRP (its label; an NPB label's middle 12 digits), so `kamera_cocok` is derived per cylinder.
# In this order the camera card's six newest hold 3 OK and 3 NG.
CONTOH = (
	("p01.jpg", "OK", "104-027-161201", "PROD 01-2019", 99.8, "104-027-161201"),
	("p02.jpg", "OK", "106-002-170727", "PROD 11-2019", 100.0, "106-002-170727"),
	("p13.jpg", "NG", "", "", 0.0, ""),  # cylinder f1127a-05, 2026-11-27 025350-547: worn, painted over
	("p04.jpg", "OK", "106-003-130588", "PROD 03-2014", 100.0, "106-003-130588"),
	("p05.jpg", "OK", "113-002-211031", "PROD 02-2021", 97.8, "113-002-211031"),
	("p14.jpg", "NG", "", "", 0.0, ""),  # cylinder 55-36, 2026-11-23 090239-048: faded and pitted
	("p07.jpg", "OK", "104-027-201579", "PROD 11-2021", 98.5, "104-027-201579"),
	("p08.jpg", "OK", "201-002-100685", "PROD 03-2014", 98.4, "201-002-100685"),
	("p15.jpg", "NG", "", "", 0.0, ""),  # cylinder f1127a-14, 2026-11-27 025907-737: rust over the stamp
	("p10.jpg", "OK", "207-027-100712", "PROD 11-2012", 99.7, "207-027-100712"),
	("p11.jpg", "NG", "", "", 0.0, ""),  # cylinder w1612-3, 2026-11-25 091349-265: stamp worn, nothing read
	("p12.jpg", "NG", "", "", 0.0, ""),  # cylinder w1612-5, 2026-11-25 091509-773: stamp worn, nothing read
)


def isi_contoh(plant_floor: str | None = None) -> list:
	"""shortcut: bench only, mode tunggal (`terima`'s guards). Stores the twelve sample camera reads at `plant_floor`
	(default PT BUDI GAS UTAMA, MOR 3's 18-station twin), so BPT Live's camera card and Retest Demo's borrowed photos
	work on a site without the camera. A rerun answers `sudah` (`id_kamera` fixed per photo). Replaced by the real
	camera path (plan kamera-stasiun-12).
	bench --site <site> execute bpt.kamera.isi_contoh"""
	pf = (
		plant_floor
		or frappe.db.get_value("Plant Floor", {"name": ["like", "%BUDI GAS%"], "bpt_data_contoh": 1}, "name")
		or frappe.db.get_value("Plant Floor", {"bpt_data_contoh": 1, "bpt_jenis": "BPT"}, "name")
	)
	if not pf:
		frappe.throw("Belum ada BPT contoh: jalankan bpt.setup.seed_demo dulu.")
	folder = os.path.join(os.path.dirname(__file__), "kamera_contoh")
	frappe.set_user("Administrator")
	hasil = []
	for berkas, status, no_seri, produksi, yakin, asli in CONTOH:
		with open(os.path.join(folder, berkas), "rb") as f:
			foto = base64.b64encode(f.read()).decode()
		# key by the file's stem: the five 2026-11-16 samples were contoh-1..5, so a site holding them stores these anew
		h = _terima(pf, f"contoh-{berkas[:-4]}", status, no_seri, produksi, yakin, foto, asli)
		if h["hasil"] == "sudah":
			# a site that stored an older text of this sample (v0.0.69's "104027161201") gets the current one
			lama = frappe.db.get_value(
				"Retest Tabung", h["nama"], ["kamera_status", "kamera_no_seri", "kamera_produksi"], as_dict=True
			)
			if lama and (lama.kamera_status, lama.kamera_no_seri or "", lama.kamera_produksi or "") != (status, no_seri, produksi):
				_pasang(h["nama"], status, no_seri, produksi, yakin, None)
				h = {**h, "hasil": "diperbarui"}
		hasil.append({"foto": berkas, **h})
	hasil.append(_buang_contoh_lama())
	frappe.db.commit()
	return hasil


BATCH_GANTI = 500  # retests moved per commit in `_buang_contoh_lama`


def _buang_contoh_lama() -> dict:
	"""Abel 2026-12-09: the older sample photos (the 2026-11-16 video panoramas, `contoh-1..5`; since v0.0.86 also the misread
	p03, p06 and p09, Abel 2026-12-10) are gone from the demo.
	Every retest showing one, the old sample row and each Retest Demo retest that borrowed it, borrows a current sample
	instead (`pinjam_foto`, round robin, committed every `BATCH_GANTI`), then the old JPEGs leave the disk after the
	last commit (a rollback keeps them)."""
	kini = [f"{PENGIRIM}:kamera-contoh-{b[:-4]}" for b, *_ in CONTOH]
	# the current twelve by id, not `contoh_foto`'s newest: an old sample stored later would count as a current one
	baru = frappe.get_all(
		"Retest Tabung",
		filters=[["id_mesin", "in", kini], ["foto_kamera", "like", "/private/files/%"], ["kamera_status", "in", ["OK", "NG"]]],
		fields=["foto_kamera", "kamera_status", "kamera_no_seri", "kamera_produksi", "kamera_yakin"],
		order_by="id_mesin",
	)
	url_baru = {c.foto_kamera for c in baru}
	url = set(
		frappe.get_all(
			"Retest Tabung",
			filters=[
				["id_mesin", "like", f"{PENGIRIM}:kamera-contoh-%"],
				["id_mesin", "not in", kini],
				["foto_kamera", "like", "/private/files/%"],
			],
			pluck="foto_kamera",
		)
	) - url_baru
	if not url or not baru:
		return {"foto_lama": 0, "retest_diganti": 0}
	# newest first: the old sample rows, which this run finds `url` by, move last, so a run cut midway leaves them for
	# the rerun to find the rest by
	nama = frappe.get_all("Retest Tabung", filters={"foto_kamera": ["in", list(url)]}, pluck="name", order_by="name desc")
	for i, n in enumerate(nama):
		frappe.db.delete("File", {"attached_to_doctype": "Retest Tabung", "attached_to_name": n, "file_url": ["in", list(url)]})
		pinjam_foto(n, baru[i % len(baru)])
		if (i + 1) % BATCH_GANTI == 0:
			# a save rewrites the trail's child rows too: the demo's thousands of retests passed Frappe's 200,000-writes
			# guard in one transaction (TooManyWritesError, 2026-12-10). Bench only; a rerun continues where it stopped
			frappe.db.commit()
	sisa = set(frappe.get_all("File", filters={"file_url": ["in", list(url)]}, pluck="file_url"))

	def hapus():
		for u in url - sisa:  # a photo some other File row still names stays on disk
			path = frappe.get_site_path("private", "files", os.path.basename(u))
			if os.path.isfile(path):
				os.remove(path)

	frappe.db.after_commit.add(hapus)
	return {"foto_lama": len(url), "retest_diganti": len(nama)}


# ---------- the photo door `bpt.kamera.unggah` (jalur retest C3, kontrak-retest-v1 section 6) ----------

UNGGAH_FOTO_MAKS = 10 * 1024 * 1024  # bytes of one photo (WebP lossless panoramas measured ~2.9 MB, spec 4.4)
UNGGAH_BADAN_MAKS = 12 * 1024 * 1024  # the whole multipart body; nginx's location says 12m too (render.py)
BATAS_UNGGAH = 120  # calls per 60 s per account (site config `bpt_kamera_batas_unggah`): a backlog of 3 days drains
# photos stored per BPT per day (site config `bpt_kamera_foto_harian`): two cameras x the retest cap; a stolen PC or a
# buggy agent fills at most this much disk a day (leak hunt 2026-12-02)
FOTO_HARIAN = 8000
# doubtful reads a BPT's PC may hold for the second reader a day (site config `bpt_kamera_tahan_harian`): the PC picks
# its own read, so a stolen or buggy one sending NG on every retest would spend the site-wide Claude cap and flood the
# team's Telegram group for every BPT (leak hunt 2026-12-03); past it the read is kept as sent. 10 % of the retest cap
TAHAN_HARIAN = 400
DETIK_HARIAN = 172800  # the daily counter's key outlives its day
POLA_STASIUN = re.compile(r"[0-9]{1,2}", re.ASCII)


def _jaga_unggah() -> frappe._dict:
	"""`retest._jaga`'s order for the photo door: a PC BPT account, its call limit, mode sumber, the device check
	(`perangkat.jaga("BPT")`: the BPT is the PC's). Every refusal "Ditolak. ID <id>", the reason in bpt.replikasi.log."""
	from bpt import akun_pc, perangkat
	from bpt.replikasi import akun

	user = frappe.session.user
	info = {"user": user, "path": replikasi.jalur()}
	if akun.peran_user(user) != {akun_pc.PERAN}:
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("kamera-bukan-pc", user, hasil="tolak:kamera:bukan-pc", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)
	batas = retest._angka_config("bpt_kamera_batas_unggah", BATAS_UNGGAH)
	if batas is None:
		replikasi.tolak_terbatas("kamera:batas-config", **info)
	kunci = frappe.cache.make_key(f"bpt_kamera_unggah:{user}")
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, retest.JENDELA)
	if n > batas:
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("kamera-batas", user, hasil="tolak:kamera:batas", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.RateLimitExceededError)
	if replikasi.mode() != "sumber":
		replikasi.tolak_terbatas("kamera:mode", **info)
	row = perangkat.jaga("BPT")
	if not row.plant_floor:
		replikasi.tolak_terbatas("kamera:bpt", **info)
	harian = retest._angka_config("bpt_kamera_foto_harian", FOTO_HARIAN)
	if harian is None:
		replikasi.tolak_terbatas("kamera:harian-config", **info)
	return frappe._dict(user=user, plant_floor=row.plant_floor, id=secrets.token_hex(8), harian=harian)


def _kunci_harian(plant_floor: str) -> str:
	return frappe.cache.make_key(f"bpt_kamera_foto_harian:{plant_floor}:{frappe.utils.today()}")


def _berkas_unggah() -> bytes | None:
	"""Exactly one file part `berkas` and no other, read up to UNGGAH_FOTO_MAKS + 1 bytes (werkzeug spools a big
	part to disk); None when the request is not that shape."""
	req = getattr(frappe.local, "request", None)
	if req is None or (req.content_length or 0) > UNGGAH_BADAN_MAKS:
		return None
	files = req.files
	if set(files) != {"berkas"} or len(files.getlist("berkas")) != 1:
		return None
	return files["berkas"].stream.read(UNGGAH_FOTO_MAKS + 1)


def _webp_sah(isi: bytes) -> bool:
	"""A lossless WebP (simple `VP8L` format) that decodes. Never re-encoded: the bytes are the evidence (spec 4.4)."""
	from PIL import Image

	if len(isi) < 25 or isi[:4] != b"RIFF" or isi[8:16] != b"WEBPVP8L" or isi[20] != 0x2F:
		return False
	# VP8L's 14-bit width and height, read before Pillow opens it: its WebP decoder reserves width x height x 4 bytes
	# twice in `open`, so a small file declaring 16383 x 16383 would ask for ~2 GB first (leak hunt 2026-12-02)
	ukuran = int.from_bytes(isi[21:25], "little")
	if ((ukuran & 0x3FFF) + 1) * (((ukuran >> 14) & 0x3FFF) + 1) > PIKSEL_MAKS:
		return False
	try:
		img = Image.open(io.BytesIO(isi))
		# the size is known before decoding: a small file that decodes to a huge bitmap is refused first
		if img.format != "WEBP" or img.width * img.height > PIKSEL_MAKS:
			return False
		img.load()
	except Exception:
		return False
	return True


# untyped parameters, as retest.kirim: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def unggah(id_mesin=None, stasiun=None, berkas=None, **kwargs):
	"""One photo of a retest the PC sent through `retest.kirim` (kontrak-retest-v1 section 6): multipart, form fields
	`id_mesin` and `stasiun`, the file part `berkas`. Answer `{versi, id, hasil, alasan?}`."""
	from bpt import perangkat

	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, _unggah, id_mesin, stasiun)


def _unggah(id_mesin, stasiun):
	jaga = _jaga_unggah()
	isi = _berkas_unggah()
	sah = (
		isinstance(id_mesin, str)
		and retest.POLA_UUID7.fullmatch(id_mesin)
		and isinstance(stasiun, str | int)
		and type(stasiun) is not bool
		and POLA_STASIUN.fullmatch(str(stasiun))
		and isi is not None
	)
	if not sah:
		retest.audit(hasil="tolak:parameter", metode="unggah", id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor)
		frappe.throw(f"Parameter tidak valid. ID {jaga.id}", frappe.ValidationError)
	no = int(stasiun)

	def jawab(hasil, alasan=None, **lain):
		retest.audit(
			hasil=f"unggah:{hasil}", alasan=alasan, id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor,
			stasiun=no, **lain,
		)
		return {"versi": retest.VERSI, "id": jaga.id, "hasil": hasil, **({"alasan": alasan} if alasan else {})}

	if len(isi) > UNGGAH_FOTO_MAKS:
		return jawab("tolak", "foto-besar")
	kunci = _kunci_harian(jaga.plant_floor)
	if int(frappe.cache.get(kunci) or 0) >= jaga.harian:
		return jawab("tolak", "batas-harian")  # temporary: tomorrow's budget takes it
	# a fresh snapshot: the device check read before the lock below, and a parallel upload of this station must be seen
	frappe.db.commit()
	# the retest by its key (`retest._simpan`'s `<sender>:<id_mesin>`) and the PC's own BPT, locked so two uploads of
	# one station take turns
	r = frappe.db.sql(
		"select name, plant_floor, foto_sidik from `tabRetest Tabung` where id_mesin = %s for update",
		f"{jaga.user}:{id_mesin}",
		as_dict=True,
	)
	if not r or r[0].plant_floor != jaga.plant_floor:
		return jawab("tolak", "retest-tidak-ada")  # temporary: the retest may still be in the PC's queue
	nama = r[0].name
	try:
		foto = {f["stasiun"]: f["sha256"] for f in json.loads(r[0].foto_sidik or "[]")}
	except ValueError, TypeError, KeyError:
		foto = {}
	if no not in foto:
		return jawab("tolak", "foto-tidak-ada")
	if not hmac.compare_digest(hashlib.sha256(isi).hexdigest(), foto[no]):
		return jawab("tolak", "foto-sidik")
	if not _webp_sah(isi):
		return jawab("tolak", "foto-format")
	awalan = f"foto-{nama}-st{no:02d}-"
	ada = frappe.db.get_value(
		"File",
		{"attached_to_doctype": "Retest Tabung", "attached_to_name": nama, "file_name": ["like", awalan + "%"]},
		"name",
	)
	if ada:
		return jawab("sudah", nama=nama)
	tata = retest.tata_pc(jaga.plant_floor)
	f = frappe.get_doc(
		{
			"doctype": "File",
			# a random tail: never a guessable URL (the SPK pattern)
			"file_name": f"{awalan}{secrets.token_hex(6)}.webp",
			"attached_to_doctype": "Retest Tabung",
			"attached_to_name": nama,
			# the first station's photo is the camera read's, `foto_kamera` (`_foto_baca`); named here, or Frappe's
			# attach handling adds a second File row for that field when the retest is saved
			"attached_to_field": "foto_kamera" if tata and no == tata[0]["stasiun"] else None,
			"is_private": 1,  # Frappe serves it only to who may read the retest (peran's scope, kondisi_file)
			"content": isi,
		}
	).insert(ignore_permissions=True)
	ditahan = _foto_baca(nama, f, jaga) if f.attached_to_field else None
	frappe.db.commit()
	frappe.cache.incrby(kunci, 1)
	frappe.cache.expire(kunci, DETIK_HARIAN)
	if ditahan is not None:
		utils.publish(jaga.plant_floor)
	return jawab("baru", nama=nama, **({"ditahan": 1} if ditahan else {}))


def _foto_baca(nama: str, f, jaga: frappe._dict) -> bool | None:
	"""The first station's photo carries the camera read (jalur retest spec 4.4): it becomes the retest's
	`foto_kamera` (BPT Live's camera card, the second reader's panorama), and a doubtful read is held for the second
	reader (`baca_manual.ragu`), as `terima` holds one: camera fields blank, a Baca Kamera row, job `baca` after the
	commit. The hold starts when the photo arrives, so its deadline counts from then. `f` is that photo's new File
	(`_unggah` calls this only for the first station's). True held, False not, None for a retest that already has a
	`foto_kamera`. A failure keeps the photo and the read as sent (audit line, class name only): refusing the upload
	would make the PC resend it forever."""
	from bpt import baca_manual

	url = f.file_url
	frappe.db.savepoint("bpt_foto_baca")
	try:
		d = frappe.db.get_value(
			"Retest Tabung",
			nama,
			["kamera_status", "kamera_no_seri", "kamera_produksi", "kamera_yakin", "foto_kamera"],
			as_dict=True,
		)
		if d.foto_kamera:
			return None
		baca = (d.kamera_status, d.kamera_no_seri, d.kamera_produksi, d.kamera_yakin)
		tahan = baca_manual.aktif() and baca_manual.ragu(*baca)
		if tahan and not _boleh_tahan(jaga.plant_floor):
			tahan = False
			retest.audit(hasil="unggah:tahan-batas", id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor)
		if tahan:
			_pasang(nama, None, None, None, d.kamera_yakin, None, url=url)
			baca_manual.masuk(nama, jaga.plant_floor, *baca)
		else:
			_pasang(nama, *baca, None, url=url)
		return tahan
	except Exception as e:
		frappe.db.rollback(save_point="bpt_foto_baca")
		frappe.clear_messages()  # a validate's throw text must not ride back to the PC in `_server_messages`
		retest.audit(
			hasil="unggah:galat-baca", sebab=type(e).__name__, id=jaga.id, user=jaga.user, plant_floor=jaga.plant_floor
		)
		return None


def _boleh_tahan(plant_floor: str) -> bool:
	"""Under the BPT's daily hold cap (`TAHAN_HARIAN`), counted from today's Baca Kamera rows so a restart can't reset
	it; a malformed cap holds nothing (fail closed: the read stays as sent)."""
	batas = retest._angka_config("bpt_kamera_tahan_harian", TAHAN_HARIAN)
	if batas is None:
		return False
	n = frappe.db.count(
		"Baca Kamera", {"jenis": "Ragu", "plant_floor": plant_floor, "creation": [">=", frappe.utils.today()]}
	)
	return n < batas


def _check():
	"""bench --site bpt.localhost execute bpt.kamera._check: one camera retest with a photo, a resend, refusals,
	the snapshot's `kamera` list; rolled back."""
	from PIL import Image

	from bpt import api

	frappe.set_user("Administrator")
	assert "bpt.kamera.kondisi_file" in frappe.get_hooks("permission_query_conditions").get("File", []), (
		"the cached hooks lack kamera.kondisi_file on File: restart bench start, then clear-cache"
	)
	pf = frappe.db.get_value(
		"Plant Floor", {"bpt_data_contoh": 1, "bpt_jenis": "BPT"}, "name"
	)  # an SPBE has no retests
	assert pf, "run bpt.setup.seed_demo first"
	buf = io.BytesIO()
	Image.new("RGB", (5000, 300), (90, 90, 90)).save(buf, "JPEG")
	foto = base64.b64encode(buf.getvalue()).decode()
	idk = f"cek-{frappe.generate_hash(length=8)}"
	commit = frappe.db.commit
	req_asli = getattr(frappe.local, "request", None)
	dibuat = []  # the photo door's file URLs, removed from disk after the rollback
	replikasi.reset_tolak()
	frappe.db.commit = lambda *a, **k: None  # retest._simpan commits each retest; keep this check rolled back
	try:
		ekor = str(zlib.crc32(idk.encode()) % 10**6).zfill(
			6
		)  # a fresh cylinder each run (its code follows the serial)
		h = terima(pf, idk, "OK", f"106-002-{ekor}", "PROD 10 2017", 91.5, foto, f"106 002 {ekor}")
		assert h["hasil"] == "baru" and h["cocok"] == 1, h
		d = frappe.get_doc("Retest Tabung", h["nama"])
		assert d.foto_kamera and d.foto_kamera.startswith("/private/files/"), d.foto_kamera
		pas = next(k for k, v in retest._tata(pf)["kunci"].items() if v == "pas")
		assert any(j.langkah == pas for j in d.jejak_proses), "the retest must reach the weighing (pas)"
		assert terima(pf, idk, "OK")["hasil"] == "sudah", "a resend must answer sudah"
		h2 = terima(pf, idk + "b", "NG", "106-002-000000", None, 40, None, f"106-002-{ekor}")
		assert h2["cocok"] == 0, h2
		# Retest Demo lends a camera photo: same file on disk, its own File row on the borrowing retest
		c = contoh_foto()[0]
		assert c.foto_kamera == d.foto_kamera, c
		pinjam_foto(h2["nama"], c)
		assert frappe.db.get_value("Retest Tabung", h2["nama"], "foto_kamera") == d.foto_kamera
		assert frappe.db.exists("File", {"attached_to_name": h2["nama"], "file_url": d.foto_kamera}), (
			"no File row"
		)
		# leak hunt 2026-11-15: another BPT's operator lists no camera File of this one; its own BPT's operator does
		lain = frappe.db.get_value(
			"User Permission",
			{"allow": "Plant Floor", "for_value": ["!=", pf], "user": ["like", "operator%"]},
			"user",
		)
		sendiri = frappe.db.get_value(
			"User Permission",
			{"allow": "Plant Floor", "for_value": pf, "user": ["like", "operator%"]},
			"user",
		)
		assert lain, "run bpt.setup.seed_demo first (demo operators)"
		filt = {"attached_to_doctype": "Retest Tabung", "attached_to_name": h["nama"]}
		frappe.set_user(lain)
		assert not frappe.get_list("File", filters=filt, pluck="name"), (
			f"{lain} must not list another BPT's photo"
		)
		if sendiri:
			frappe.set_user(sendiri)
			assert frappe.get_list("File", filters=filt, pluck="name"), (
				f"{sendiri} must list its own BPT's photo"
			)
		frappe.set_user("Guest")  # no Retest Tabung read: the condition must not raise
		assert "!= 'Retest Tabung'" in kondisi_file("Guest"), (
			"a user without Retest Tabung read lists no retest file"
		)
		frappe.set_user("Administrator")
		snap = api.twin_snapshot(pf)
		assert snap["kamera"] and snap["kamera"][0]["name"] in (h["nama"], h2["nama"]), snap.get("kamera")
		# the sample photos isi_contoh stores must pass terima's own photo check
		for berkas, *_ in CONTOH:
			with open(os.path.join(os.path.dirname(__file__), "kamera_contoh", berkas), "rb") as f:
				assert _foto(base64.b64encode(f.read()).decode()), berkas
		for salah in (dict(status="X"), dict(id_kamera="a b"), dict(no_seri="<b>"), dict(foto="bukan-foto")):
			arg = dict(plant_floor=pf, id_kamera=idk + "c", status="OK") | salah
			try:
				terima(**arg)
			except frappe.ValidationError:
				frappe.clear_messages()
			else:
				raise AssertionError(f"must refuse {salah}")
		_uji_unggah(pf, dibuat)
		print("kamera._check: OK")
	finally:
		frappe.set_user("Administrator")
		frappe.local.request = req_asli
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback()
		frappe.db.commit = commit
		frappe.cache.delete_keys("bpt_kamera_unggah:")
		frappe.cache.delete_keys("bpt_kamera_foto_harian:")
		replikasi.reset_tolak()
		# the File rows are rolled back, their bytes on disk are not
		for url in dibuat:
			jalur = frappe.get_site_path("private", "files", url.rsplit("/", 1)[-1])
			if url.startswith("/private/files/foto-") and os.path.exists(jalur):
				os.remove(jalur)


def _uji_unggah(pf: str, dibuat: list) -> None:
	"""The photo door (C3) on a faked cloud: a throwaway PC BPT sends a retest announcing two photos through
	`retest.proses`, then uploads them; every refusal; the stored bytes are the sent bytes. Inside `_check`'s rollback."""
	from PIL import Image
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import perangkat
	from bpt.replikasi import konfig_uji

	email, nama_pc, sidik = retest._pc_uji(pf, "cek-unggah")
	gerbang = secrets.token_hex(24)

	def webp(lossless=True) -> bytes:
		# noise: never the same bytes twice, so Frappe's content dedupe never points at an older run's file
		buf = io.BytesIO()
		Image.frombytes("RGB", (160, 40), os.urandom(160 * 40 * 3)).save(buf, "WEBP", lossless=lossless)
		return buf.getvalue()

	asli, lain, lossy = webp(), webp(), webp(lossless=False)
	# a small VP8L header declaring 16383 x 16383: refused before Pillow reserves its canvases
	raksasa = b"RIFF" + (30).to_bytes(4, "little") + b"WEBPVP8L" + (10).to_bytes(4, "little") + bytes([0x2F])
	raksasa += (16382 | 16382 << 14).to_bytes(4, "little") + b"\x00" * 9
	sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
	r = retest._retest_uji(
		pf, str(uuid.uuid7()), f"CEKU{secrets.token_hex(3).upper()}",
		datetime.now(tiruan.ZONA).isoformat(),
		foto=[
			{"stasiun": 1, "sha256": sha(asli)},
			{"stasiun": 2, "sha256": sha(lossy)},
			{"stasiun": 3, "sha256": sha(raksasa)},
		],
		# a doubtful first-camera read (low confidence, an 11-digit NRP) and the PC's own session match
		kamera_status="NG", kamera_no_seri="106-002-17031", kamera_produksi="PROD 10-2017", kamera_yakin=40.0,
		kamera_cocok=1,
	)
	for j in r["jejak"]:
		j["asal"] = "mesin"
	jaga = frappe._dict(user=email, plant_floor=pf, id="0" * 16, harian=retest.BATAS_HARIAN, tabung_baru=0)
	h = retest.proses(jaga, [r])[0]
	assert h["hasil"] == "baru", h
	nama = h["nama"]
	assert retest.tata_pc(pf)[0]["stasiun"] == 1, "the sample BPT's first station must be 1"

	def kirim(id_mesin, stasiun, berkas=None):
		"""One unggah as the PC: a multipart request carrying `berkas` parts (name -> bytes)."""
		data = {k: (io.BytesIO(v), "f.webp", "image/webp") for k, v in (berkas or {}).items()}
		frappe.local.request = Request(
			EnvironBuilder(
				path="/api/method/bpt.kamera.unggah",
				method="POST",
				headers={"X-BPT-Gerbang-Perangkat": gerbang, "X-BPT-IP": perangkat.IP_UJI},
				data=data,
			).get_environ()
		)
		frappe.set_user(email)
		try:
			return unggah(id_mesin=id_mesin, stasiun=stasiun)
		finally:
			frappe.set_user("Administrator")
			frappe.clear_messages()

	def kode(j):
		return j.get("alasan") or j["hasil"]

	def berkas_retest_dari(n):
		return frappe.get_all(
			"File", filters={"attached_to_doctype": "Retest Tabung", "attached_to_name": n}, pluck="file_url"
		)

	def berkas_retest():
		return berkas_retest_dari(nama)

	with (
		konfig_uji(bpt_mode="sumber", bpt_perangkat_gerbang=gerbang),
		perangkat._sidik_uji(sidik),
		_baca_kedua_uji(),
	):
		# baru: a private File on the retest whose bytes are the sent bytes (never re-encoded)
		j = kirim(r["id_mesin"], "1", {"berkas": asli})
		assert kode(j) == "baru" and j["versi"] == 1 and len(j["id"]) == 16, j
		urls = berkas_retest()
		dibuat.extend(urls)
		assert len(urls) == 1 and urls[0].startswith(f"/private/files/foto-{nama}-st01-"), urls
		with open(frappe.get_site_path("private", "files", urls[0].rsplit("/", 1)[-1]), "rb") as f:
			assert f.read() == asli, "the stored photo is not the sent bytes"
		assert frappe.db.get_value("File", {"file_url": urls[0]}, "is_private") == 1
		_uji_tahan(nama, urls[0], asli)
		# idempotent per (retest, station)
		assert kode(kirim(r["id_mesin"], "1", {"berkas": asli})) == "sudah"
		assert berkas_retest() == urls, "a resend added a File"
		for apa, args, harap in (
			("another photo for station 1", (r["id_mesin"], "1", {"berkas": lain}), "foto-sidik"),
			("a station not announced", (r["id_mesin"], "4", {"berkas": asli}), "foto-tidak-ada"),
			("a lossy WebP", (r["id_mesin"], "2", {"berkas": lossy}), "foto-format"),
			("a 16383 x 16383 header", (r["id_mesin"], "3", {"berkas": raksasa}), "foto-format"),
			("a retest not here yet", (str(uuid.uuid7()), "1", {"berkas": asli}), "retest-tidak-ada"),
		):
			assert kode(kirim(*args)) == harap, (apa, kirim(*args))
		assert berkas_retest() == urls, "a refused photo was stored"
		# the daily photo budget per BPT: at it, temporary `batas-harian`; malformed, every call refused
		hari_ini = int(frappe.cache.get(_kunci_harian(pf)) or 0)
		assert hari_ini >= 1, "the stored photo did not count against the BPT's daily budget"
		with konfig_uji(bpt_kamera_foto_harian=hari_ini):
			assert kode(kirim(r["id_mesin"], "1", {"berkas": asli})) == "batas-harian"
		with konfig_uji(bpt_kamera_foto_harian="x"):
			e = perangkat._harus(lambda: kirim(r["id_mesin"], "1", {"berkas": asli}), frappe.PermissionError, "Ditolak.")
			assert perangkat._sebab(e) == "tolak:kamera:harian-config", perangkat._sebab(e)
		lama = UNGGAH_FOTO_MAKS
		globals()["UNGGAH_FOTO_MAKS"] = 10
		try:
			assert kode(kirim(r["id_mesin"], "1", {"berkas": asli})) == "foto-besar"
		finally:
			globals()["UNGGAH_FOTO_MAKS"] = lama
		# the envelope: 417, nothing looked at
		for apa, args in (
			("no file part", (r["id_mesin"], "1", {})),
			("another part name", (r["id_mesin"], "1", {"foto": asli})),
			("two parts", (r["id_mesin"], "1", {"berkas": asli, "lain": asli})),
			("a bad station", (r["id_mesin"], "x", {"berkas": asli})),
			("a bad id_mesin", ("a b", "1", {"berkas": asli})),
			("no id_mesin", (None, "1", {"berkas": asli})),
		):
			perangkat._harus(lambda args=args: kirim(*args), frappe.ValidationError, "Parameter tidak valid. ID")
		# another PC of the same BPT never reaches this PC's retest (the key holds the account)
		email2, _, sidik2 = retest._pc_uji(pf, "cek-unggah-2")
		with perangkat._sidik_uji(sidik2):
			frappe.local.request = Request(
				EnvironBuilder(
					path="/api/method/bpt.kamera.unggah", method="POST",
					headers={"X-BPT-Gerbang-Perangkat": gerbang, "X-BPT-IP": perangkat.IP_UJI},
					data={"berkas": (io.BytesIO(lossy), "f.webp", "image/webp")},
				).get_environ()
			)
			frappe.set_user(email2)
			try:
				assert kode(unggah(id_mesin=r["id_mesin"], stasiun="2")) == "retest-tidak-ada"
			finally:
				frappe.set_user("Administrator")
		# not a PC BPT account, and no tunggal path
		replikasi.reset_tolak()
		frappe.local.request = Request(
			EnvironBuilder(
				path="/api/method/bpt.kamera.unggah", method="POST",
				headers={"X-BPT-Gerbang-Perangkat": gerbang, "X-BPT-IP": perangkat.IP_UJI},
			).get_environ()
		)
		e = perangkat._harus(lambda: unggah(id_mesin=r["id_mesin"], stasiun="1"), frappe.PermissionError, "Ditolak.")
		assert perangkat._sebab(e) == "tolak:kamera:bukan-pc", perangkat._sebab(e)
		with konfig_uji(bpt_mode="tunggal"):
			e = perangkat._harus(lambda: kirim(r["id_mesin"], "1", {"berkas": asli}), frappe.PermissionError, "Ditolak.")
		assert perangkat._sebab(e) == "tolak:kamera:mode", perangkat._sebab(e)
		# a confident read is not held: the first station's photo only becomes foto_kamera; another station's never does
		satu, dua = webp(), webp()
		r2 = retest._retest_uji(
			pf, str(uuid.uuid7()), f"CEKU{secrets.token_hex(3).upper()}",
			datetime.now(tiruan.ZONA).isoformat(),
			foto=[{"stasiun": 1, "sha256": sha(satu)}, {"stasiun": 2, "sha256": sha(dua)}],
			kamera_status="OK", kamera_no_seri="106-002-170315", kamera_produksi="PROD 10-2017", kamera_yakin=99.0,
			kamera_cocok=1,
		)
		for j in r2["jejak"]:
			j["asal"] = "mesin"
		nama2 = retest.proses(jaga, [r2])[0]["nama"]
		ambil = lambda: frappe.db.get_value(  # noqa: E731
			"Retest Tabung", nama2, ["kamera_status", "kamera_no_seri", "kamera_cocok", "foto_kamera"], as_dict=True
		)
		assert kode(kirim(r2["id_mesin"], "2", {"berkas": dua})) == "baru"
		assert not ambil().foto_kamera, "a photo of another station became foto_kamera"
		# another PC of the same BPT cannot attach or hold anything on this PC's retest (the key holds the account)
		with perangkat._sidik_uji(sidik2):
			frappe.local.request = Request(
				EnvironBuilder(
					path="/api/method/bpt.kamera.unggah", method="POST",
					headers={"X-BPT-Gerbang-Perangkat": gerbang, "X-BPT-IP": perangkat.IP_UJI},
					data={"berkas": (io.BytesIO(satu), "f.webp", "image/webp")},
				).get_environ()
			)
			frappe.set_user(email2)
			try:
				assert kode(unggah(id_mesin=r2["id_mesin"], stasiun="1")) == "retest-tidak-ada"
			finally:
				frappe.set_user("Administrator")
		assert not ambil().foto_kamera and not frappe.db.exists("Baca Kamera", {"retest": nama2}), "another PC reached it"
		assert kode(kirim(r2["id_mesin"], "1", {"berkas": satu})) == "baru"
		dibuat.extend(f for f in berkas_retest_dari(nama2) if f not in dibuat)
		d = ambil()
		assert d.foto_kamera and d.foto_kamera.startswith(f"/private/files/foto-{nama2}-st01-"), d
		assert (d.kamera_status, d.kamera_no_seri, d.kamera_cocok) == ("OK", "106-002-170315", 1), d
		assert not frappe.db.exists("Baca Kamera", {"retest": nama2}), "a confident read was held"
		# spot checks and the daily recap count a PC's read too (`asli`); the held one already has its Baca Kamera row
		from bpt import baca_manual
		from bpt.kamera import asli as nyata  # this function's `asli` is the first photo's bytes

		sejam = frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=-1)
		assert nama2 in nyata(["creation", ">=", sejam]) and nama in nyata(["creation", ">=", sejam]), "not asli"
		calon = baca_manual._kandidat_acak(sejam)
		assert nama2 in calon and nama not in calon, ("spot-check candidates", nama2, nama, calon[:5])
		# the BPT's daily hold cap: at it, a doubtful read is kept as sent (foto_kamera still set); malformed, none held
		ditahan = frappe.db.count(
			"Baca Kamera", {"jenis": "Ragu", "plant_floor": pf, "creation": [">=", frappe.utils.today()]}
		)
		assert ditahan >= 1, "the first retest's hold did not count"
		for batas in (ditahan, "x"):
			tiga = webp()
			r3 = retest._retest_uji(
				pf, str(uuid.uuid7()), f"CEKU{secrets.token_hex(3).upper()}",
				datetime.now(tiruan.ZONA).isoformat(),
				foto=[{"stasiun": 1, "sha256": sha(tiga)}],
				kamera_status="NG", kamera_no_seri="106-002-17031", kamera_produksi="PROD 10-2017", kamera_yakin=40.0,
			)
			for j in r3["jejak"]:
				j["asal"] = "mesin"
			nama3 = retest.proses(jaga, [r3])[0]["nama"]
			with konfig_uji(bpt_kamera_tahan_harian=batas):
				assert kode(kirim(r3["id_mesin"], "1", {"berkas": tiga})) == "baru"
			dibuat.extend(f for f in berkas_retest_dari(nama3) if f not in dibuat)
			d = frappe.db.get_value(
				"Retest Tabung", nama3, ["kamera_status", "kamera_no_seri", "foto_kamera"], as_dict=True
			)
			assert d.foto_kamera and (d.kamera_status, d.kamera_no_seri) == ("NG", "106-002-17031"), (batas, d)
			assert not frappe.db.exists("Baca Kamera", {"retest": nama3}), f"held past the cap {batas!r}"
	# the photo is scoped like the retest (kondisi_file): another BPT's operator lists none
	lain_op = frappe.db.get_value(
		"User Permission", {"allow": "Plant Floor", "for_value": ["!=", pf], "user": ["like", "operator%"]}, "user"
	)
	if lain_op:
		frappe.set_user(lain_op)
		try:
			assert not frappe.get_list("File", filters={"file_url": urls[0]}, pluck="name"), "another BPT lists the photo"
		finally:
			frappe.set_user("Administrator")


@contextlib.contextmanager
def _baca_kedua_uji():
	"""For checks: the second reader switched on (`aktif`, `terpasang`) without Telegram keys, put back after."""
	from bpt import baca_manual

	asli = baca_manual.aktif, baca_manual.terpasang
	baca_manual.aktif = baca_manual.terpasang = lambda: True
	try:
		yield
	finally:
		baca_manual.aktif, baca_manual.terpasang = asli


def _uji_tahan(nama: str, url: str, isi: bytes) -> None:
	"""For `_uji_unggah`: the PC's doubtful read on `nama`, held when its first station's photo `url` arrived; the
	panorama page shows the WebP; settling it writes the read and keeps the PC's kamera_cocok. Inside the rollback."""
	from PIL import Image

	from bpt import baca_manual

	ambil = lambda: frappe.db.get_value(  # noqa: E731
		"Retest Tabung", nama, ["kamera_status", "kamera_no_seri", "kamera_produksi", "kamera_cocok", "foto_kamera"],
		as_dict=True,
	)
	d = ambil()
	assert d.foto_kamera == url, ("the first station's photo is not foto_kamera", d.foto_kamera, url)
	assert not d.kamera_status and not d.kamera_no_seri and not d.kamera_produksi, ("a doubtful read was not held", d)
	assert d.kamera_cocok == 1, "holding the read re-derived the PC's kamera_cocok"
	# no Version row: its diff would carry kamera_yakin to every reader of the retest (leak hunt 2026-11-18)
	assert not frappe.db.exists("Version", {"ref_doctype": "Retest Tabung", "docname": nama}), "the hold wrote a Version"
	row = frappe.db.get_value(
		"Baca Kamera", {"retest": nama}, ["name", "status", "jenis", "ai_status", "ai_no_seri", "ai_yakin"], as_dict=True
	)
	assert row and (row.status, row.jenis, row.ai_status, row.ai_no_seri, row.ai_yakin) == (
		"Menunggu", "Ragu", "NG", "106-002-17031", 40.0
	), row
	assert baca_manual._foto(nama) == isi, "the second reader does not read the stored photo"
	assert Image.open(io.BytesIO(baca_manual.tumpuk(isi))).format == "JPEG"
	t = secrets.token_urlsafe(32)
	baca_manual._ubah(
		row.name,
		token_hash=baca_manual._hash(t),
		token_habis=frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=1),
	)
	kode, html = baca_manual.halaman(t)
	assert kode == 200 and "data:image/webp;base64," in html, "the panorama page must show the WebP as WebP"
	assert baca_manual.selesai(row.name, "Dibaca Tim", "OK", "106-002-170315", "PROD 10-2017")
	d = ambil()
	assert (d.kamera_status, d.kamera_no_seri, d.kamera_produksi, d.kamera_cocok) == (
		"OK", "106-002-170315", "PROD 10-2017", 1
	), ("settling must write the read and keep the PC's kamera_cocok", d)
