"""SPBE Live with real trucks (spec 2026-12-21-spbe-foto-gate-twin, sections 4 and 5).

For the SPBEs in `DATA_ASLI` the twin draws a truck only from a gate visit: `kunjungan` is its feed (the visits changed
since a cursor, read through `frappe.get_list`, so scoped like Data Kendaraan). Until the gate runs every day, a
"Simulasi truk" button (`simulasi`, System Manager and the SPBE's own Pertamina MOR) writes one visit through the
gate's own writer (`spbe._tulis`), marked `simulasi` 1, with a sample CCTV photo; the minute cron `tutup_simulasi`
closes it about 3 minutes later, and `hapus_simulasi` deletes the simulated visits through the document API.
A simulated visit books no stock (no `bast_kg`) and consumes no document. Modes tunggal and sumber; never on the copy.
"""

import hashlib
import os
import random
import secrets
import uuid
from datetime import timedelta

import frappe
from frappe.utils import now_datetime

from bpt import akses, replikasi, retest, utils
from bpt import spbe as gerbang  # the methods take an `spbe` argument (the gate code, as the page sends it)

# the SPBEs whose twin shows only real visits (Abel 2026-12-21; one list, like dokumen_spbe.SIMULASI_SPBE)
DATA_ASLI = ("UJBS",)
INDUK = gerbang.INDUK
FLOW = ("RECEIVING", "DISPATCH")
TIPE = {"RECEIVING": "SKID_TANK", "DISPATCH": "AGENT_TRUCK"}  # the unload truck and the load truck
SEGAR_MENIT = 10  # a first read: the trucks inside plus what changed in the last 10 minutes
FEED_MAKS = 500
TERBUKA_MAKS = 5  # open simulated visits per SPBE
PER_JAM = 20  # presses per user per hour
DETIK_TUTUP = 180  # a simulated visit leaves about 3 minutes after it came in
TOLAK = "Tidak diizinkan."
CONTOH = ("gate-1.webp", "gate-2.webp", "gate-3.webp")  # bpt/spbe_contoh/: placeholder frames, "CONTOH CCTV"
# made up when the MOR's Master SPBE has no fitting row
CONTOH_PT = ("SIM-TRP", "PT Simulasi Angkut Gas")
CONTOH_PLAT = ("D 9101 SM", "D 9214 SM", "D 8305 SM", "D 8417 SM", "D 9528 SM")
CONTOH_SUPIR = ("Asep Simulasi", "Dedi Simulasi", "Ujang Simulasi", "Cecep Simulasi", "Wawan Simulasi")


def _mode_pusat() -> bool:
	return replikasi.mode() in ("tunggal", "sumber")


def bisa_simulasi(kode, user: str | None = None) -> bool:
	"""May `user` press Simulasi truk at gate row `kode`: an SPBE in `DATA_ASLI`, mode tunggal or sumber, Setelan Akses
	`spbe_live`, and System Manager (or Administrator) or a Pertamina MOR user of that SPBE's MOR. Never raises."""
	user = user or frappe.session.user
	try:
		if (
			kode not in DATA_ASLI
			or not _mode_pusat()
			or user == "Guest"
			or not akses._lolos("spbe_live", user)
		):
			return False
		mor = frappe.db.get_value("SPBE", kode, "mor")
		if not mor:
			return False
		roles = set(frappe.get_roles(user))
		if user == "Administrator" or "System Manager" in roles:
			return True
		from bpt import peran

		return peran.PERTAMINA_MOR in roles and frappe.db.get_value("User", user, "bpt_mor") == mor
	except Exception:
		return False


def _baca_asli(kode) -> bool:
	"""Does the session user's twin take real visits at `kode`: in `DATA_ASLI`, the gate row readable to it and Data
	Kendaraan's switch on (Kunjungan SPBE's own; with it off the twin keeps its simulated trucks, never an empty one)."""
	return bool(
		isinstance(kode, str)
		and kode in DATA_ASLI
		and akses._lolos("data_kendaraan")
		and frappe.get_list("SPBE", filters={"name": kode}, pluck="name", limit_page_length=1)
	)


@frappe.whitelist(methods=["GET"])
def kunjungan(spbe: str, sejak: str | None = None) -> dict:
	"""The twin's feed for gate row `spbe`: `{data_asli, bisa_simulasi, kursor, kunjungan}`. Without `sejak` the trucks
	inside plus what changed in the last SEGAR_MENIT; with it the visits after that `<modified>|<name>` cursor (a
	malformed one counts as none). The cursor stops at gerbang.SETTLE, so the newest rows come again until they settle (the
	twin merges by id). A visit deleted (hapus_simulasi) no longer appears: the twin reloads after its own delete."""
	akses.wajib("spbe_live")
	kosong = {"data_asli": False, "bisa_simulasi": False, "kursor": "", "kunjungan": []}
	if not _baca_asli(spbe):
		return kosong
	posisi = gerbang._kursor(sejak) or ()
	filters = {"spbe": spbe, **gerbang.HIDUP}
	or_filters = None
	if posisi:
		filters["modified"] = (">=", posisi[0])
	else:
		or_filters = [
			["state", "=", "IN_SITE"],
			["modified", ">=", now_datetime() - timedelta(minutes=SEGAR_MENIT)],
		]
	baris = frappe.get_list(
		INDUK,
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name",
			"modified",
			"flow",
			"state",
			"plate",
			"driver_name",
			"company_name",
			"gate_in_at",
			"gate_out_at",
			"simulasi",
		],
		order_by="modified asc, name asc",
		limit_page_length=FEED_MAKS + 1,
	)
	if posisi:
		baris = [b for b in baris if (b.modified, b.name) > posisi]
	baris, _ada_lagi, endap = gerbang.potong_settle(
		baris, FEED_MAKS, now_datetime() - timedelta(seconds=gerbang.SETTLE)
	)
	if endap:
		kursor = f"{endap.modified.isoformat()}|{endap.name}"
	else:
		kursor = sejak if posisi else ""
	return {
		"data_asli": True,
		"bisa_simulasi": bisa_simulasi(spbe),
		"kursor": kursor,
		"kunjungan": [
			{
				"id": b.name,
				"flow": b.flow,
				"state": b.state,
				"plate": b.plate,
				"driver_name": b.driver_name,
				"company_name": b.company_name,
				"gate_in_at": gerbang._iso(b.gate_in_at),
				"gate_out_at": gerbang._iso(b.gate_out_at),
				"simulasi": bool(b.simulasi),
			}
			for b in baris
		],
	}


def _jaga(kode) -> None:
	"""The writes' guard: the switch, the cloud, a test SPBE, then the role and MOR."""
	akses.wajib("spbe_live")
	if not _mode_pusat():
		frappe.throw("Simulasi hanya bisa di BPT Auto.", frappe.PermissionError)
	if not isinstance(kode, str) or kode not in DATA_ASLI:
		frappe.throw("Simulasi hanya untuk SPBE uji.")
	if not bisa_simulasi(kode):
		frappe.throw(TOLAK, frappe.PermissionError)


def _foto(nama: str, field: str, dt: str = INDUK) -> str:
	"""A sample CCTV photo in `field` of visit (or another `dt`'s record) `nama`: a File row of its own on a shared private file (kamera.pinjam_foto's
	way), so deleting the visit leaves the file, which its unattached master row keeps. Returns the file URL."""
	berkas = secrets.choice(CONTOH)
	with open(os.path.join(os.path.dirname(__file__), "spbe_contoh", berkas), "rb") as f:
		isi = f.read()
	md5 = hashlib.md5(isi, usedforsecurity=False).hexdigest()  # Frappe's own content_hash
	nama_induk = f"spbe-contoh-{berkas}"
	# matched by name AND content: an upload that only borrows the name is never lent
	induk = frappe.db.get_value(
		"File",
		{
			"file_name": nama_induk,
			"content_hash": md5,
			"is_private": 1,
			"attached_to_doctype": ("is", "not set"),
		},
		["file_url", "file_size"],
		as_dict=True,
	)
	if not induk:
		f = frappe.get_doc(
			{"doctype": "File", "file_name": nama_induk, "is_private": 1, "content": isi}
		).insert(ignore_permissions=True)
		frappe.db.set_value(
			"File", f.name, "owner", "Administrator", update_modified=False
		)  # not the presser's
		induk = frappe._dict(file_url=f.file_url, file_size=f.file_size)
	# db_insert: File.before_insert would re-read and rewrite the file
	frappe.get_doc(
		{
			"doctype": "File",
			"name": frappe.generate_hash(length=10),
			"file_name": nama_induk,
			"file_url": induk.file_url,
			"file_size": induk.file_size,
			"content_hash": md5,
			"is_private": 1,
			"attached_to_doctype": dt,
			"attached_to_name": nama,
			"attached_to_field": field,
			"folder": "Home/Attachments",
		}
	).db_insert()
	return induk.file_url


def _master(kode: str, flow: str) -> frappe._dict:
	"""A truck of the MOR's Master SPBE of the flow's type, not inside now, with its company and one of its crew; made up
	where the master has none."""
	acak = random.SystemRandom()
	mor = frappe.db.get_value("SPBE", kode, "mor")
	di_dalam = frappe.get_all(
		INDUK, filters={"spbe": kode, "state": "IN_SITE", **gerbang.HIDUP}, pluck="vehicle_id"
	)
	truk = frappe.get_all(
		"Kendaraan SPBE",
		filters={
			"mor": mor,
			"type": TIPE[flow],
			"status": "ACTIVE",
			"name": ("not in", di_dalam or [""]),
			**gerbang.HIDUP,
		},
		fields=["name", "plate_display", "company_id"],
	)
	k = acak.choice(truk) if truk else None
	pt = k and frappe.db.get_value(
		"Perusahaan SPBE", {"name": k.company_id, **gerbang.HIDUP}, ["name", "code", "nama"], as_dict=True
	)
	supir = pt and frappe.get_all(
		"Awak SPBE", filters={"company_id": pt.name, "status": "ACTIVE", **gerbang.HIDUP}, pluck="nama"
	)
	kode_pt = pt.code if pt and pt.code and gerbang.POLA_KODE.fullmatch(pt.code) else CONTOH_PT[0]
	return frappe._dict(
		vehicle_id=k.name if k else str(uuid.uuid4()),
		plate=k.plate_display if k else acak.choice(CONTOH_PLAT),
		company_code=kode_pt,
		company_name=(pt.nama if pt and pt.nama else CONTOH_PT[1])[:100],
		driver_name=(
			acak.choice([s for s in supir if s]) if supir and any(supir) else acak.choice(CONTOH_SUPIR)
		)[:100],
	)


@frappe.whitelist(methods=["POST"])
def simulasi(spbe: str, flow: str = "") -> dict:
	"""Simulasi truk: one visit IN_SITE at test SPBE `spbe`, as the gate would send it, marked `simulasi` 1, with a
	sample CCTV photo in `foto_masuk`. `flow` RECEIVING (unload truck), DISPATCH (load truck) or "" (the other one than
	the last simulated visit). Returns `{"id": visit id}`."""
	kode = spbe
	_jaga(kode)
	if flow not in ("", *FLOW):
		frappe.throw("Jenis truk tidak dikenal.")
	# the cap is counted and the visit written under the SPBE's gate lock (spbe.kirim's), so two presses at once
	# never both count four open; committed first, so the count sees what the last holder committed
	kunci = retest.nama_kunci("spbe:" + kode)
	frappe.db.commit()
	if not retest._ambil_kunci(kunci):
		frappe.throw("Simulasi sedang diproses, coba lagi sebentar.")
	try:
		return _simulasi(kode, flow)
	finally:
		retest._lepas_kunci(kunci)  # after _simulasi's commit: the next holder sees this visit


def _simulasi(kode: str, flow: str) -> dict:
	terbuka = frappe.db.count(INDUK, {"spbe": kode, "simulasi": 1, "state": "IN_SITE", **gerbang.HIDUP})
	if terbuka >= TERBUKA_MAKS:
		frappe.throw(f"Maksimal {TERBUKA_MAKS} truk simulasi di dalam.")
	# per user, after the checks (frappe's rate_limit keys by IP: one office's users would share it)
	hitung = frappe.cache.make_key(f"bpt_simulasi_truk:{frappe.session.user}")
	n = frappe.cache.incr(hitung)
	if n == 1:
		frappe.cache.expire(hitung, 3600)
	if n > PER_JAM:
		frappe.throw("Terlalu sering, coba lagi nanti.")
	if not flow:
		akhir = frappe.get_all(
			INDUK, filters={"spbe": kode, "simulasi": 1}, pluck="flow", order_by="creation desc", limit=1
		)
		flow = "DISPATCH" if akhir and akhir[0] == "RECEIVING" else "RECEIVING"
	m = _master(kode, flow)
	vid = str(uuid.uuid4())
	t = gerbang._iso(now_datetime())
	item = {
		"event_id": str(uuid.uuid4()),
		"seq": int(now_datetime().timestamp() * 1000),
		"jenis": "visit",
		"data": {
			"id": vid,
			"created_at": t,
			"updated_at": t,
			"flow": flow,
			"vehicle_id": m.vehicle_id,
			"in_attempt_id": str(uuid.uuid4()),
			"gate_in_at": t,
			"state": "IN_SITE",
			"flags": [],
			"plate": m.plate,
			"vehicle_type": TIPE[flow],
			"company_code": m.company_code,
			"company_name": m.company_name,
			"driver_name": m.driver_name,
		},
	}
	d, salah = gerbang.periksa_kejadian(item)
	if salah:
		gerbang.audit(hasil="tolak", alasan=salah, aksi="simulasi-truk", user=frappe.session.user, spbe=kode)
		frappe.throw("Simulasi gagal dibuat. Coba lagi.")
	# set at insert, through the gate's writer: the change log sends `simulasi` with the row; `foto_masuk` stays here
	d["nilai"].update(simulasi=1)
	jaga = frappe._dict(
		user=frappe.session.user,
		spbe=kode,
		perangkat="",
		id=secrets.token_hex(8),
		harian=gerbang.BATAS_HARIAN,
	)
	gerbang._tulis(jaga, d)
	url = _foto(vid, "foto_masuk")
	doc = frappe.get_doc(INDUK, vid)
	doc.foto_masuk = url
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	utils.publish_spbe(kode)
	gerbang.audit(hasil="ok", aksi="simulasi-truk", user=frappe.session.user, spbe=kode, visit=vid, flow=flow)
	return {"id": vid}


def tutup_simulasi(kini=None) -> int:
	"""Minute cron: an open simulated visit older than DETIK_TUTUP leaves (COMPLETED, `gate_out_at`, `foto_keluar`),
	one transaction each, then its SPBE's twin is told. A no-op when none is open, and off the cloud. Never raises."""
	if not _mode_pusat():
		return 0
	kini = kini or now_datetime()
	try:
		buka = frappe.get_all(
			INDUK,
			filters={
				"simulasi": 1,
				"state": "IN_SITE",
				"gate_in_at": ("<", kini - timedelta(seconds=DETIK_TUTUP)),
				**gerbang.HIDUP,
			},
			pluck="name",
		)
	except Exception:
		frappe.db.rollback()
		return 0
	n = 0
	for nama in buka:
		try:
			doc = frappe.get_doc(INDUK, nama)
			doc.state = "COMPLETED"
			doc.gate_out_at = doc.updated_at = kini
			doc.out_attempt_id = str(uuid.uuid4())
			doc.foto_keluar = _foto(nama, "foto_keluar")
			doc.save(ignore_permissions=True)
			frappe.db.commit()
			utils.publish_spbe(doc.spbe)
			n += 1
		except Exception as e:
			frappe.db.rollback()
			gerbang.audit(hasil="galat", aksi="tutup-simulasi", visit=nama, galat=type(e).__name__)
	if n:
		frappe.db.commit()  # publish_spbe goes out after a commit
	return n


@frappe.whitelist(methods=["POST"])
def hapus_simulasi(spbe: str) -> dict:
	"""Hapus data simulasi: every `simulasi` 1 visit of test SPBE `spbe`, through the document API (Deleted Document rows
	kept, the change log follows), with its File rows; the sample photo itself stays on disk."""
	kode = spbe
	_jaga(kode)
	nama = frappe.get_all(INDUK, filters={"spbe": kode, "simulasi": 1}, pluck="name")
	for n in nama:
		frappe.delete_doc(INDUK, n, ignore_permissions=True)
	frappe.db.commit()
	if nama:
		utils.publish_spbe(kode)
	gerbang.audit(hasil="ok", aksi="hapus-simulasi", user=frappe.session.user, spbe=kode, jumlah=len(nama))
	return {"dihapus": len(nama)}


def _check():
	"""Self-check, rolled back: `bench --site bpt.localhost execute bpt.spbe_live._check`. Needs migrate and seed_demo
	(the UJBS gate row, demo users `pertamina@contoh.test`, `mor3@contoh.test`). Commits are no-ops inside; sample
	master files a run created on disk are removed again."""
	from bpt import peran, perangkat, setup
	from bpt.replikasi import log

	assert peran.METODE_FITUR.get("bpt.spbe_live.") == "spbe_live", (
		"peran.METODE_FITUR lacks 'bpt.spbe_live.'"
	)
	cron = frappe.get_hooks("scheduler_events").get("cron", {}).get("* * * * *", [])
	assert "bpt.spbe_live.tutup_simulasi" in cron, "hooks.py cron lacks tutup_simulasi (restart bench start)"
	kode = DATA_ASLI[0]
	assert frappe.db.exists("SPBE", kode), f"no SPBE gate row {kode}: run bpt.setup.seed_demo first"
	mor = frappe.db.get_value("SPBE", kode, "mor")
	pertamina, mor_user = setup.PERTAMINA_USER, setup.MOR_USER
	for u in (pertamina, mor_user):
		assert frappe.db.exists("User", u), f"no demo user {u}: run bpt.setup.seed_demo first"
	assert frappe.db.get_value("User", mor_user, "bpt_mor") == mor, f"{mor_user} is not of {kode}'s MOR {mor}"
	lain = frappe.get_all("SPBE", filters={"name": ("!=", kode)}, pluck="name", limit=1)
	jumlah = frappe.db.count(INDUK)
	file_awal = set(
		frappe.get_all("File", filters={"file_name": ("like", "spbe-contoh-%")}, pluck="file_url")
	)
	asal = frappe.session.user
	kunci_cache = [
		frappe.cache.make_key(f"bpt_simulasi_truk:{u}") for u in ("Administrator", pertamina, mor_user)
	]
	try:
		with perangkat._tanpa_commit():
			frappe.set_user("Administrator")
			# who may press it
			assert bisa_simulasi(kode), "Administrator may simulate at the test SPBE"
			assert bisa_simulasi(kode, mor_user), "the SPBE's own MOR user may simulate"
			assert not bisa_simulasi(kode, pertamina), "Pertamina pusat may not simulate"
			assert not bisa_simulasi(kode, "Guest")
			if lain:
				assert not bisa_simulasi(lain[0]), "an SPBE outside DATA_ASLI is never simulated"
			with replikasi.konfig_uji(bpt_mode="salinan"):
				assert not bisa_simulasi(kode), "no simulation on the copy"
				try:
					simulasi(kode)
					raise AssertionError("simulasi on the copy must be refused")
				except frappe.PermissionError:
					pass
			# feed shape
			kosong = kunjungan(lain[0]) if lain else kunjungan("TIDAK-ADA")
			assert kosong == {"data_asli": False, "bisa_simulasi": False, "kursor": "", "kunjungan": []}, (
				kosong
			)
			awal = kunjungan(kode)
			assert awal["data_asli"] is True and awal["bisa_simulasi"] is True, awal
			assert kunjungan(kode, sejak="rusak|x")["data_asli"], "a malformed cursor is no error"
			# one simulated visit
			for u in kunci_cache:
				frappe.cache.delete(u)  # raw: the key is make_key()d already
			vid = simulasi(kode, "RECEIVING")["id"]
			v = frappe.get_doc(INDUK, vid)
			assert (v.simulasi, v.state, v.flow, v.spbe) == (1, "IN_SITE", "RECEIVING", kode), v.as_dict()
			assert v.foto_masuk and v.foto_masuk.startswith("/private/files/"), v.foto_masuk
			assert frappe.db.exists(
				"File", {"attached_to_doctype": INDUK, "attached_to_name": vid, "file_url": v.foto_masuk}
			)
			assert not v.bast_kg and not v.document_id, (
				"a simulated visit books no stock and holds no document"
			)
			baris = {k["id"]: k for k in kunjungan(kode)["kunjungan"]}
			assert vid in baris and baris[vid]["simulasi"] is True and baris[vid]["state"] == "IN_SITE", baris
			assert set(baris[vid]) == {
				"id",
				"flow",
				"state",
				"plate",
				"driver_name",
				"company_name",
				"gate_in_at",
				"gate_out_at",
				"simulasi",
			}, "the feed sends no photo, vehicle id or SOP field"
			# the cap is counted under the SPBE's gate lock (the one spbe.kirim takes): while another connection
			# holds it a press writes nothing and says so, so two presses at once never both count four open
			db2 = log._koneksi_kedua()
			try:
				assert db2.sql("select get_lock(%s, 0)", retest.nama_kunci("spbe:" + kode))[0][0] == 1
				n = frappe.db.count(INDUK, {"spbe": kode, "simulasi": 1})
				try:
					simulasi(kode)
					raise AssertionError("a press while the SPBE's lock is held must be refused")
				except frappe.ValidationError as e:
					assert "sedang diproses" in str(e), e
				assert frappe.db.count(INDUK, {"spbe": kode, "simulasi": 1}) == n, "a refused press wrote a visit"
			finally:
				db2.sql("select release_all_locks()")
				db2.close()
			# alternation, then the cap of TERBUKA_MAKS open ones
			assert frappe.db.get_value(INDUK, simulasi(kode)["id"], "flow") == "DISPATCH", (
				"'' takes the other flow"
			)
			while (
				frappe.db.count(INDUK, {"spbe": kode, "simulasi": 1, "state": "IN_SITE", **gerbang.HIDUP})
				< TERBUKA_MAKS
			):
				simulasi(kode)
			try:
				simulasi(kode)
				raise AssertionError("a sixth open simulated truck must be refused")
			except frappe.ValidationError as e:
				assert "Maksimal" in str(e), e
			try:
				simulasi(kode, "BONGKAR")
				raise AssertionError("an unknown flow must be refused")
			except frappe.ValidationError:
				pass
			# roles
			frappe.set_user(pertamina)
			assert kunjungan(kode)["bisa_simulasi"] is False, "Pertamina reads the feed, no button"
			for f in (simulasi, hapus_simulasi):
				try:
					f(kode)
					raise AssertionError(f"{f.__name__} must refuse Pertamina pusat")
				except frappe.PermissionError:
					pass
			frappe.set_user("Administrator")
			# the cron closes them after DETIK_TUTUP
			tutup_simulasi()  # may close an old one a dev site still has open
			assert frappe.db.get_value(INDUK, vid, "state") == "IN_SITE", "closed before DETIK_TUTUP"
			n = tutup_simulasi(now_datetime() + timedelta(seconds=DETIK_TUTUP + 5))
			assert n >= TERBUKA_MAKS, n
			v = frappe.get_doc(INDUK, vid)
			assert v.state == "COMPLETED" and v.gate_out_at and v.foto_keluar, v.as_dict()
			with replikasi.konfig_uji(bpt_mode="salinan"):
				assert tutup_simulasi(now_datetime() + timedelta(hours=1)) == 0, (
					"the cron does nothing on the copy"
				)
			# the hourly cap per user
			frappe.cache.set(kunci_cache[0], PER_JAM, ex=3600)  # raw: incr cannot add to set_value's pickle
			try:
				simulasi(kode)
				raise AssertionError("the 21st press in an hour must be refused")
			except frappe.ValidationError as e:
				assert "Terlalu sering" in str(e), e
			# cleanup button: every simulated visit goes, the shared sample files stay
			sim = frappe.db.count(INDUK, {"spbe": kode, "simulasi": 1})
			assert hapus_simulasi(kode) == {"dihapus": sim}
			assert not frappe.db.count(INDUK, {"spbe": kode, "simulasi": 1})
			assert not frappe.db.exists("File", {"attached_to_doctype": INDUK, "attached_to_name": vid})
			for url in frappe.get_all(
				"File",
				filters={"file_name": ("like", "spbe-contoh-%"), "attached_to_doctype": ("is", "not set")},
				pluck="file_url",
			):
				assert os.path.exists(frappe.get_site_path(url.lstrip("/"))), (
					f"master sample file lost: {url}"
				)
			assert frappe.db.exists("Deleted Document", {"deleted_doctype": INDUK, "deleted_name": vid})
	finally:
		frappe.db.rollback()
		frappe.set_user(asal)
		for u in kunci_cache:
			frappe.cache.delete(u)  # raw: the key is make_key()d already
		# a master sample made inside this run is gone with the rollback, its file on disk is not
		for berkas in CONTOH:
			url = f"/private/files/spbe-contoh-{berkas}"
			jalur = frappe.get_site_path("private", "files", f"spbe-contoh-{berkas}")
			if (
				url not in file_awal
				and os.path.exists(jalur)
				and not frappe.db.exists("File", {"file_url": url})
			):
				os.remove(jalur)
	assert frappe.db.count(INDUK) == jumlah, "the check left visits behind"
	print("spbe_live._check: ok")
