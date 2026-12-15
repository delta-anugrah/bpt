"""SPA/LO issued in the cloud (page "Dokumen SPA/LO", Abel 2026-12-15; plan 2026-12-15-spa-lo-dari-cloud).

Pertamina, a MOR user or an SPBE's owner lists, creates and cancels the Dokumen SPBE rows the SPBE gate checks a
truck against. These are Desk methods for a person; the PC's own door is `bpt.spbe.kirim` (kept apart: that is a
device contract). A write here is judged twice: the feature switch (`akses.wajib`, Setelan Akses) and the SPBE's scope
(`peran.lingkup_spbe`), on the STORED row for a cancel (the `peran.tersimpan` lesson: never on what the client sends).
Creating and cancelling are refused on the read-only copy (mode salinan); the rows are replicated like any other
(a document save, so the change log follows). A number clash across SPBEs is refused here and only flagged, never
refused, when it comes from a gate (`spbe.tandai_bentrok`, decision 6)."""

import uuid

import frappe
from frappe.utils import add_days, get_datetime, getdate, now_datetime

from bpt import akses, peran, replikasi
from bpt import spbe as spbe_mod

DT = "Dokumen SPBE"
HALAMAN = 100
JENIS = ("SPA", "LO")
STATUS = ("OPEN", "IN_USE", "CONSUMED", "CANCELLED")
SUMBER = ("Cloud", "Manual gate")
PRODUK = ("LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG")
HIDUP = {"deleted_at": ("is", "not set")}
KOLOM = (
	"name", "type", "number", "spbe", "company_name", "plate", "product", "qty", "uom", "status", "sumber", "dibuat_oleh",
	"alasan", "cek_cloud", "bentrok_dengan", "valid_from", "valid_to", "alasan_batal",
)  # label fields only: never `company_id` or `vehicle_id`
TOLAK = "Tidak diizinkan."


def _jaga_mode() -> None:
	if replikasi.mode() not in ("tunggal", "sumber"):
		frappe.throw("Dokumen SPA/LO hanya bisa diubah di server pusat.", frappe.PermissionError)


def _spbe_boleh(kode) -> bool:
	"""Is gate row `kode` inside the session user's scope (`peran.lingkup_spbe`)? Missing and foreign alike: no."""
	if not isinstance(kode, str) or not kode or not frappe.db.exists("SPBE", kode):
		return False
	lingkup = peran.lingkup_spbe(frappe.session.user)
	if lingkup is None:
		return True
	if isinstance(lingkup, list):
		return kode in lingkup
	return bool(lingkup) and frappe.db.get_value("SPBE", kode, "mor") == lingkup


def _wajib_spbe(kode) -> None:
	if not _spbe_boleh(kode):
		frappe.throw(TOLAK, frappe.PermissionError)  # one answer for missing and foreign: no oracle


def _teks(nama: str, x, lo: int, hi: int) -> str:
	if not isinstance(x, str) or not (lo <= len(x.strip()) <= hi):
		frappe.throw(f"{nama} harus {lo}-{hi} karakter.")
	if "<" in x or ">" in x:
		frappe.throw(f"{nama} tidak boleh memuat tanda < atau >.")
	return " ".join(x.split())


def _waktu(x):
	"""A sent date or datetime as a datetime; anything else (missing, malformed, not a string) is a plain refusal.
	`get_datetime` answers "now" for an empty value, so empty is refused first."""
	if not isinstance(x, str) or not x.strip():
		frappe.throw("Tanggal tidak valid.")
	try:
		return get_datetime(x)
	except Exception:
		frappe.throw("Tanggal tidak valid.")


def _label(kode: str) -> str:
	from bpt import setup

	return setup.TERJEMAHAN.get(kode, kode)


@frappe.whitelist(methods=["POST"])
def pilihan(spbe: str) -> dict:
	"""The companies and vehicles of one in-scope SPBE, for the Buat dialog's dependent selects."""
	akses.wajib("dokumen_spbe")
	_wajib_spbe(spbe)
	perusahaan = frappe.get_list(
		"Perusahaan SPBE", filters={"spbe": spbe, **HIDUP}, fields=["name", "nama", "code"], order_by="nama asc",
		limit_page_length=0,
	)
	kendaraan = frappe.get_list(
		"Kendaraan SPBE", filters={"spbe": spbe, **HIDUP}, fields=["name", "plate_display", "company_id"],
		order_by="plate_display asc", limit_page_length=0,
	)
	return {"perusahaan": perusahaan, "kendaraan": kendaraan}


@frappe.whitelist(methods=["POST"])
def daftar(spbe=None, jenis=None, status=None, sumber=None, bentrok=0, dari=None, sampai=None, mulai=0) -> dict:
	"""SPA/LO rows, newest first, 100 a page. Scope is `frappe.get_list` (`peran.kondisi_data_spbe`)."""
	akses.wajib("dokumen_spbe")
	filter_ = [[DT, "type", "in", JENIS], [DT, "deleted_at", "is", "not set"]]
	for kolom, nilai, sah in (("type", jenis, JENIS), ("status", status, STATUS), ("sumber", sumber, SUMBER)):
		if nilai not in (None, ""):
			if nilai not in sah:
				frappe.throw("Filter tidak dikenal.")
			filter_.append([DT, kolom, "=", nilai])
	if spbe not in (None, ""):
		if not isinstance(spbe, str):
			frappe.throw("Filter tidak dikenal.")
		filter_.append([DT, "spbe", "=", spbe])
	if str(bentrok) in ("1", "true", "True"):
		filter_.append([DT, "bentrok_dengan", "is", "set"])
	try:  # the created day, whole days: `sampai` through its last second
		if dari not in (None, ""):
			filter_.append([DT, "creation", ">=", str(getdate(dari))])
		if sampai not in (None, ""):
			filter_.append([DT, "creation", "<", str(add_days(getdate(sampai), 1))])
		mulai = max(0, int(mulai or 0))
	except Exception:  # getdate raises a Frappe ValidationError or a ValueError; either is a bad filter, never a 500
		frappe.clear_messages()
		frappe.throw("Tanggal tidak valid.")
	baris = frappe.get_list(
		DT, filters=filter_, fields=list(KOLOM), order_by="creation desc, name desc",
		limit_start=mulai, limit_page_length=HALAMAN + 1,
	)
	ada_lagi = len(baris) > HALAMAN
	baris = baris[:HALAMAN]
	nama = {s.name: s.nama_spbe for s in frappe.get_list("SPBE", fields=["name", "nama_spbe"], limit_page_length=0)}
	for b in baris:
		b["spbe_nama"] = nama.get(b.spbe, b.spbe)
	# whether the page offers Buat and Batalkan (the server refuses them anyway): the switch on and not the read-only copy
	bisa_ubah = replikasi.mode() in ("tunggal", "sumber") and akses._lolos("dokumen_spbe_ubah")
	return {"baris": baris, "ada_lagi": ada_lagi, "bisa_ubah": bool(bisa_ubah)}


@frappe.whitelist(methods=["POST"])
def buat(spbe, type, number, company_id, product, qty, valid_from, valid_to, vehicle_id=None) -> dict:
	"""Issue one SPA or LO at an in-scope SPBE. `uom` follows the type; a number already live anywhere is refused."""
	akses.wajib("dokumen_spbe_ubah")
	_jaga_mode()
	_wajib_spbe(spbe)
	if type not in JENIS:
		frappe.throw("Jenis dokumen harus SPA atau LO.")
	number = _teks("Nomor dokumen", number, 1, 60)
	if product not in PRODUK:
		frappe.throw("Produk tidak dikenal.")
	try:
		qty = float(qty)
	except (ValueError, TypeError):
		frappe.throw("Jumlah tidak valid.")
	dari, sampai = _waktu(valid_from), _waktu(valid_to)
	if not 0 < qty < 1e12:
		frappe.throw("Jumlah harus lebih dari 0.")
	if not sampai > dari:
		frappe.throw("Berlaku sampai harus setelah berlaku mulai.")
	if type == "SPA":
		if product != "LPG_BULK":
			frappe.throw("SPA hanya untuk produk LPG curah.")
		if not vehicle_id:
			frappe.throw("SPA harus menyebut kendaraan.")
		uom = "KG"
	else:
		if product == "LPG_BULK":
			frappe.throw("LO tidak boleh berisi LPG curah.")
		if qty != int(qty):
			frappe.throw("Jumlah tabung harus bilangan bulat.")
		uom = "CYL"
	pt = frappe.db.get_value(
		"Perusahaan SPBE", {"name": company_id if isinstance(company_id, str) else "", "spbe": spbe, **HIDUP}, ["nama", "code"],
		as_dict=True,
	)
	if not pt:
		frappe.throw("Perusahaan tidak ada di SPBE ini.")
	plat = None
	if vehicle_id:
		kend = frappe.db.get_value(
			"Kendaraan SPBE",
			{"name": vehicle_id if isinstance(vehicle_id, str) else "", "spbe": spbe, "company_id": company_id, **HIDUP},
			"plate_display",
		)
		if not kend:
			frappe.throw("Kendaraan tidak ada di SPBE dan perusahaan ini.")
		plat = kend
	kunci = spbe_mod.nomor_kunci(type, number)
	kini = now_datetime()
	nama_dok = str(uuid.uuid7())
	try:
		with spbe_mod.kunci_dokumen(kunci):  # held through the commit: another creator must see this row
			# a locking read: it sees the latest committed rows, while a plain SELECT sees this request's older snapshot
			# (REPEATABLE READ) and would miss a row another user committed while we waited for the lock
			ada = frappe.db.sql(
				"select spbe, status from `tabDokumen SPBE` where nomor_kunci = %s and status != 'CANCELLED' "
				"and deleted_at is null limit 1 for update",
				kunci, as_dict=True,
			)
			if ada:
				di = frappe.db.get_value("SPBE", ada[0].spbe, "nama_spbe") or ada[0].spbe
				frappe.throw(f"Nomor {type} {number} sudah ada di {di} (status {_label(ada[0].status)}). Dokumen tidak dibuat.")
			frappe.get_doc(
				{
					"doctype": DT, "spbe": spbe, "seq": 0, "created_at": kini, "updated_at": kini, "type": type,
					"number": number, "company_id": company_id, "company_code": pt.code, "company_name": pt.nama,
					"vehicle_id": vehicle_id or None, "plate": plat, "product": product, "qty": qty, "uom": uom,
					"valid_from": dari, "valid_to": sampai, "status": "OPEN", "sumber": "Cloud",
					"cek_cloud": "Sudah dicek", "dibuat_oleh": frappe.db.get_value("User", frappe.session.user, "full_name")
					or frappe.session.user,
				}
			).insert(ignore_permissions=True, set_name=nama_dok)
			frappe.db.commit()
	except frappe.QueryDeadlockError:
		frappe.clear_messages()
		frappe.throw("Nomor ini sedang dibuat oleh pengguna lain. Coba lagi sebentar.")
	spbe_mod.audit(hasil="ok", aksi="buat-cloud", user=frappe.session.user, spbe=spbe, jenis=type, dokumen=nama_dok)
	return {"name": nama_dok}


@frappe.whitelist(methods=["POST"])
def batal(name, alasan) -> dict:
	"""Cancel an OPEN cloud-made SPA/LO. Judged on the stored row's SPBE, not on anything the client sends."""
	akses.wajib("dokumen_spbe_ubah")
	_jaga_mode()
	if not isinstance(name, str) or not name:
		frappe.throw(TOLAK, frappe.PermissionError)
	ada = frappe.db.get_value(DT, name, ["spbe", "sumber", "status", "type"], as_dict=True, for_update=True)
	if not ada:
		frappe.throw(TOLAK, frappe.PermissionError)
	_wajib_spbe(ada.spbe)
	if ada.sumber != "Cloud" or ada.status != "OPEN" or ada.type not in JENIS:
		frappe.throw("Hanya dokumen buatan cloud yang masih Terbuka yang bisa dibatalkan.")
	alasan = _teks("Alasan pembatalan", alasan, 5, 300)
	doc = frappe.get_doc(DT, name)
	doc.status, doc.alasan_batal, doc.updated_at = "CANCELLED", alasan, now_datetime()
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="batal-cloud", user=frappe.session.user, spbe=ada.spbe, jenis=ada.type, dokumen=name)
	return {"name": name}


# ---------- check ----------

def _check() -> str:
	"""`bench --site bpt.localhost execute bpt.dokumen_spbe._check`: create and cancel as Pertamina, mor3, CNR's owner
	and operator over two test SPBEs (CEK-A linked to CNR's Plant Floor in MOR 3, CEK-B in MOR 1); needs seed_demo.
	Rolled back (`frappe.db.commit` a no-op inside)."""
	from bpt import perangkat, setup

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	tpm = next(s for s in setup.SITUS if s["jenis"] == "SPBE")
	assert frappe.db.exists("Plant Floor", tpm["pf"]), f"{tpm['pf']} is not seeded: run bpt.setup.seed_demo first"
	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	assert not frappe.db.exists("SPBE", "CEK-B"), "SPBE CEK-B exists: delete the leftover test row"
	sebelum = {t: frappe.db.count(t) for t in (DT, "Perusahaan SPBE", "Kendaraan SPBE", "SPBE")}
	akses.lupa()
	try:
		with perangkat._tanpa_commit():
			_uji(tpm, setup)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		akses.lupa()
		frappe.local.message_log = []
	sesudah = {t: frappe.db.count(t) for t in sebelum}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return "ok"


def _uji(tpm, setup):
	import contextlib

	a = frappe.db.get_value("SPBE", {"plant_floor": tpm["pf"]})
	if not a:
		a = "CEK-A"
		frappe.get_doc(
			{"doctype": "SPBE", "kode": a, "nama_spbe": "SPBE Uji CEK-A", "mor": "MOR 3", "plant_floor": tpm["pf"]}
		).insert(ignore_permissions=True)
	b_doc = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-B", "nama_spbe": "SPBE Uji CEK-B", "mor": "MOR 1"})
	b_doc.flags.tanpa_lokasi = True
	b_doc.insert(ignore_permissions=True)
	b = "CEK-B"
	master = {}
	for s in (a, b):
		pt = frappe.get_doc({"doctype": "Perusahaan SPBE", "name": str(uuid.uuid4()), "spbe": s, "code": f"P-{s}", "nama": f"PT Uji {s}", "kind": "TRANSPORTER"}).insert(ignore_permissions=True)
		kd = frappe.get_doc(
			{"doctype": "Kendaraan SPBE", "name": str(uuid.uuid4()), "spbe": s, "plate_display": f"B 1 {s[-1]}", "company_id": pt.name,
			"company_name": pt.nama, "type": "SKID_TANK", "status": "ACTIVE"}
		).insert(ignore_permissions=True)
		master[s] = (pt.name, kd.name)
	kini = now_datetime()
	dari, sampai = str(kini), str(add_days(kini, 3))

	def isi(s, **ubah):
		x = dict(spbe=s, type="LO", number="LO/CEK/1", company_id=master[s][0], product="LPG_3KG", qty=100, valid_from=dari, valid_to=sampai)
		x.update(ubah)
		return x

	def sebagai(user, fn, *a, **k):
		frappe.set_user(user)
		try:
			return fn(*a, **k)
		finally:
			frappe.set_user("Administrator")

	def ditolak(user, fn, *a, jenis=frappe.ValidationError, **k):
		try:
			sebagai(user, fn, *a, **k)
		except jenis as e:
			frappe.clear_messages()
			return str(e)
		raise AssertionError(f"{user}: {fn.__name__} {k} was not refused")

	pert, mor, pemilik, operator = setup.PERTAMINA_USER, setup.MOR_USER, tpm["pemilik"], tpm["operator"]
	# Pertamina creates at CEK-A
	r = sebagai(pert, buat, **isi(a))
	row = frappe.db.get_value(DT, r["name"], ["sumber", "status", "cek_cloud", "uom", "nomor_kunci", "dibuat_oleh", "plate"], as_dict=True)
	assert uuid.UUID(r["name"]).version == 7 and row.sumber == "Cloud" and row.status == "OPEN", row
	assert row.cek_cloud == "Sudah dicek" and row.uom == "CYL" and row.nomor_kunci == "LO:LO/CEK/1" and row.dibuat_oleh, row
	# the same number, another case and spaces, at another SPBE: refused, naming the first SPBE
	m = ditolak(pert, buat, **isi(b, number="  lo/cek/1 "))
	assert frappe.db.get_value("SPBE", a, "nama_spbe") in m and "Terbuka" in m and "Dokumen tidak dibuat" in m, m
	# scope: MOR 3 at a MOR 1 SPBE, CEK-A's owner at CEK-B
	ditolak(mor, buat, **isi(b, number="LO/CEK/2"), jenis=frappe.PermissionError)
	ditolak(pemilik, buat, **isi(b, number="LO/CEK/2"), jenis=frappe.PermissionError)
	assert sebagai(pemilik, buat, **isi(a, number="LO/CEK/2"))["name"], "the owner creates at its own SPBE"
	# validation
	ditolak(pert, buat, **isi(a, number="SPA/CEK/1", type="SPA", product="LPG_BULK"))  # SPA without a vehicle
	ditolak(pert, buat, **isi(a, number="LO/CEK/3", valid_to=dari))
	ditolak(pert, buat, **isi(a, number="LO/CEK/3", product="LPG_BULK"))
	ditolak(pert, buat, **isi(a, number="LO/CEK/3", qty=0))
	ditolak(pert, buat, **isi(a, number="LO/<b>"))
	ditolak(pert, buat, **isi(a, number="LO/CEK/3", qty=10.5))  # tabung come whole
	for salah in ("", None, "bukan tanggal", "2026-13-45", 5):
		assert "Tanggal tidak valid" in ditolak(pert, buat, **isi(a, number="LO/CEK/3", valid_from=salah)), salah
		assert "Tanggal tidak valid" in ditolak(pert, buat, **isi(a, number="LO/CEK/3", valid_to=salah)), salah
	for salah in ("bukan tanggal", "2026-13-45"):
		assert "Tanggal tidak valid" in ditolak(pert, daftar, dari=salah)
		assert "Tanggal tidak valid" in ditolak(pert, daftar, sampai=salah)
	ditolak(pert, buat, **isi(a, number="LO/CEK/3", company_id=master[b][0]))  # another SPBE's company
	ditolak(pert, buat, **isi(a, number="LO/CEK/3", vehicle_id=master[b][1]))
	spa = sebagai(pert, buat, **isi(a, number="SPA/CEK/1", type="SPA", product="LPG_BULK", vehicle_id=master[a][1], qty=5000))
	assert frappe.db.get_value(DT, spa["name"], ["uom", "plate"]) == ("KG", f"B 1 {a[-1]}"), "SPA is kg, with its plate"
	# a gate-made row can't be cancelled; a cloud one can, once
	g = frappe.get_doc(
		{"doctype": DT, "name": str(uuid.uuid4()), "spbe": a, "type": "LO", "number": "LO/CEK/G", "status": "OPEN", "sumber": "Manual gate"}
	).insert(ignore_permissions=True)
	ditolak(pert, batal, g.name, "alasan cukup panjang")
	ditolak(pert, batal, r["name"], "abc")
	ditolak(pert, batal, r["name"], "alasan <b> panjang")
	ditolak(mor, batal, str(uuid.uuid4()), "alasan cukup panjang", jenis=frappe.PermissionError)
	sebagai(pert, batal, r["name"], "salah ketik nomor")
	assert frappe.db.get_value(DT, r["name"], ["status", "alasan_batal"]) == ("CANCELLED", "salah ketik nomor")
	ditolak(pert, batal, r["name"], "salah ketik nomor")
	# a cancelled number is free again; a cancel is judged on the stored row's SPBE
	sebagai(pert, buat, **isi(b))
	k = sebagai(pert, buat, **isi(b, number="LO/CEK/9"))["name"]
	ditolak(pemilik, batal, k, "alasan cukup panjang", jenis=frappe.PermissionError)
	# SPBE User: reads, never writes (feature off)
	d = sebagai(operator, daftar, spbe=a)
	assert d["baris"] and not d["ada_lagi"], d
	ditolak(operator, buat, **isi(a, number="LO/CEK/4"), jenis=frappe.PermissionError)
	ditolak(operator, batal, spa["name"], "alasan cukup panjang", jenis=frappe.PermissionError)
	assert b not in {x.spbe for x in d["baris"]}
	# no raw ids, scope and filters
	assert sebagai(pert, daftar)["bisa_ubah"] and sebagai(pemilik, daftar)["bisa_ubah"], "owner and Pertamina may change"
	assert not sebagai(operator, daftar)["bisa_ubah"], "the SPBE User is offered Buat"
	for x in sebagai(pert, daftar, spbe=a, jenis="LO", status="OPEN", sumber="Cloud")["baris"]:
		assert "company_id" not in x and "vehicle_id" not in x and x.spbe == a and x.type == "LO", x
	assert {x.spbe for x in sebagai(mor, daftar)["baris"]} <= {s for s in frappe.get_all("SPBE", {"mor": "MOR 3"}, pluck="name")}
	assert not sebagai(mor, daftar, spbe=b)["baris"], "mor3 lists MOR 1's documents"
	assert all(x.bentrok_dengan for x in sebagai(pert, daftar, bentrok=1)["baris"])
	ditolak(pert, daftar, status="X")
	assert set(sebagai(pert, pilihan, a)) == {"perusahaan", "kendaraan"}
	ditolak(mor, pilihan, b, jenis=frappe.PermissionError)
	# Setelan Akses: Pertamina's creating switched off
	baris = akses.baris()
	akses._tulis({**baris, peran.PERTAMINA: baris[peran.PERTAMINA] - {"dokumen_spbe_ubah"}})
	try:
		ditolak(pert, buat, **isi(a, number="LO/CEK/5"), jenis=frappe.PermissionError)
		assert sebagai(pert, daftar, spbe=a)["baris"], "Pertamina still lists"
	finally:
		akses.lupa()
	with contextlib.suppress(Exception):
		frappe.clear_messages()


def _check_paralel() -> str:
	"""`bench --site bpt.localhost execute bpt.dokumen_spbe._check_paralel`: the stale-snapshot race. MariaDB reads at
	REPEATABLE READ, so a request whose snapshot opened before another user's commit cannot see that commit with a plain
	SELECT, even after it holds the number's lock. The "first tab" is a second connection that commits a live row with
	number N after this connection's snapshot is open: `buat` with N must refuse, and `spbe.tandai_bentrok` must still see
	the row and flag the clash. Commits through the second connection only (two throwaway rows, deleted in `finally`),
	so it runs on a standalone (tunggal) site with an empty Log Replikasi, like `bengkel._check_paralel`."""
	from bpt import perangkat, utils
	from bpt.replikasi import log

	assert (frappe.conf.get("bpt_mode") or "tunggal") == "tunggal" and not frappe.db.count("Log Replikasi"), (
		"Log Replikasi has rows or the site is not tunggal: look before running the check"
	)
	assert not frappe.db.exists("SPBE", "CEK-P"), "SPBE CEK-P exists: delete the leftover test row"
	utils.relax_snapshot_isolation()  # as every real request does
	lain = [str(uuid.uuid4()), str(uuid.uuid4())]
	db2 = log._koneksi_kedua()
	db2.sql("set session innodb_snapshot_isolation = OFF")
	try:
		with perangkat._tanpa_commit():
			frappe.set_user("Administrator")
			b_doc = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-P", "nama_spbe": "SPBE Uji CEK-P", "mor": "MOR 3"})
			b_doc.flags.tanpa_lokasi = True
			b_doc.insert(ignore_permissions=True)
			pt = frappe.get_doc(
				{"doctype": "Perusahaan SPBE", "name": str(uuid.uuid4()), "spbe": "CEK-P", "code": "P-P", "nama": "PT Uji P", "kind": "TRANSPORTER"}
			).insert(ignore_permissions=True)
			frappe.db.count(DT)  # this transaction's read view opens here
			for nama, nomor in zip(lain, ("LO/PAR/1", "LO/PAR/2")):
				db2.sql(
					"insert into `tabDokumen SPBE` (name, creation, modified, modified_by, owner, docstatus, idx, spbe, type, "
					"number, nomor_kunci, status, sumber) values (%s, now(6), now(6), 'Administrator', 'Administrator', 0, 0, "
					"'CEK-Q', 'LO', %s, %s, 'OPEN', 'Manual gate')",
					(nama, nomor, f"LO:{nomor}"),
				)
			db2.commit()
			kini = now_datetime()
			isi = dict(
				spbe="CEK-P", type="LO", number="lo/par/1", company_id=pt.name, product="LPG_3KG", qty=10,
				valid_from=str(kini), valid_to=str(add_days(kini, 1)),
			)
			try:
				buat(**isi)
			except frappe.ValidationError as e:
				frappe.clear_messages()
				assert "sudah ada" in str(e), e
			else:
				raise AssertionError("buat made a second row with a number another connection had committed")
			assert not frappe.db.exists(DT, {"spbe": "CEK-P"}), "a refused buat left a row"
			# the same race through the gate's path: the clash is found, not missed
			baru = str(uuid.uuid4())
			frappe.get_doc(
				{"doctype": DT, "name": baru, "spbe": "CEK-P", "type": "LO", "number": "LO/PAR/2", "status": "OPEN", "sumber": "Manual gate"}
			).insert(ignore_permissions=True)
			assert spbe_mod.tandai_bentrok(baru) == lain[1], "tandai_bentrok missed a row committed after its snapshot"
			assert frappe.db.get_value(DT, baru, "bentrok_dengan") == lain[1], "the newer row was not marked"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for nama in lain:
			db2.sql("delete from `tabDokumen SPBE` where name = %s", nama)
		db2.commit()
		db2.close()
		frappe.local.message_log = []
	return "ok"
