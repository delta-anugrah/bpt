"""The weighing station's camera (PERTA PAS, role `pas`: station 12 on the default layout): one panorama of the turning cylinder, read by nexio-pro-vision (NRP and
production date), stored on a Retest Tabung with its photo and shown in BPT Live (Abel 2026-11-15, demo 2026-11-16).

shortcut: demo path only. `terima` runs in mode tunggal for a System Manager (`isi_contoh` is the bench path that
calls it) and makes the retest itself from `tiruan.bangkit` (the other stations are simulated). Replaced after the
demo by the real path: the camera's reads matched to the cylinder and sent through the device gate, with photo
replication to the copy."""

import base64
import binascii
import io
import re
import zlib
from datetime import datetime

import frappe

from bpt import peran, replikasi, retest, tiruan, utils

PENGIRIM = "kamera-demo"  # the idempotency key's account part (`retest._simpan`); not a User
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
	["foto_kamera", "like", "/private/files/%"],
]


def contoh_foto() -> list:
	"""The bridge's latest camera reads with a photo; Retest Demo lends them to its retests (`pinjam_foto`). A read
	still held by the second reader (blank status) is skipped: Retest Demo never lends a blank read."""
	return frappe.get_all(
		"Retest Tabung",
		filters={
			"id_mesin": ["like", f"{PENGIRIM}:%"],
			"foto_kamera": ["like", "/private/files/%"],
			"kamera_status": ["in", ["OK", "NG"]],
		},
		fields=["foto_kamera", "kamera_status", "kamera_no_seri", "kamera_produksi", "kamera_yakin"],
		order_by="creation desc",
		limit=6,  # the newest only: reads before 2026-11-16 03:40 used nexio's 3-turn setting (three strips per photo)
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


# Five real nexio-pro-vision reads of the demo video (Vicki's Demo 20, 2026-11-16) and their panoramas in
# bpt/kamera_contoh/: the demo droplet has no camera, so `isi_contoh` stores them as if a camera had sent them
# (Abel 2026-11-16). Read values exactly as nexio gave them, misreads included.
CONTOH = (
	("1.jpg", "OK", "106-002-170315", "PROD 10-2017", 97.9),
	("2.jpg", "NG", "106002-17031", "106002-17031", 90.7),
	("3.jpg", "OK", "106-002-170315", "PROD10-2017", 91.0),
	("4.jpg", "NG", "16942911", "16942911", 64.3),
	("5.jpg", "OK", "106-002-170815", "PROD 10 -2017", 90.1),
)
NRP_CONTOH = "106-002-170315"  # the demo cylinder's printed NRP: registered serial of the sample cylinder


def isi_contoh(plant_floor: str | None = None) -> list:
	"""shortcut: bench only, mode tunggal (`terima`'s guards). Stores the five sample camera reads at `plant_floor`
	(default PT BUDI GAS UTAMA, MOR 3's 18-station twin), so BPT Live's camera card and Retest Demo's borrowed photos
	work on a site without the camera. A rerun answers `sudah` (`id_kamera` fixed per photo). Replaced by the real
	camera path (plan kamera-stasiun-12).
	bench --site <site> execute bpt.kamera.isi_contoh"""
	import os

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
	for berkas, status, no_seri, produksi, yakin in CONTOH:
		with open(os.path.join(folder, berkas), "rb") as f:
			foto = base64.b64encode(f.read()).decode()
		h = _terima(pf, f"contoh-{berkas[0]}", status, no_seri, produksi, yakin, foto, NRP_CONTOH)
		hasil.append({"foto": berkas, **h})
	frappe.db.commit()
	return hasil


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
		import os  # the sample photos isi_contoh stores must pass terima's own photo check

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
		print("kamera._check: OK")
	finally:
		frappe.db.rollback()
		frappe.db.commit = commit
