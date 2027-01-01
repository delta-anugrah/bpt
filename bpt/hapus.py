"""Deleting SPBE data from Desk (Abel 2026-12-24: test data had to be cleaned from a terminal).

System Manager and Administrator only, by their own Has Role rows; modes tunggal and sumber, never the read-only copy.
Four ways, by what the site PC still holds:

- a master (company, vehicle, crew) or an SPA/LO is marked `deleted_at`: every page and the Asisten leave it out, and
  the PCs that pulled it take it off the tablet at their next pull. A hard delete would leave it valid at the gate.
  A company takes its vehicles and crews of the same MOR along; a vehicle's active tags are retired, so a sticker can be registered again.
- a visit is really deleted (Deleted Document keeps a copy) with its stock, override, nonconformity and barrier rows;
  `spbe._tulis` answers a PC's later copy `sudah`, so it never comes back. Its gate events (Kejadian Gate) stay,
  without the visit: they prove a vehicle passed.
- a whole SPBE (`spbe`): its PCs, gate data (gate events and their photos included) and row, after typing its code; refused while one of its PCs is alive. The
  gate events go first, in committed rounds (`_kejadian`), then everything else or nothing. The masters its gate made go for good, except what other gates of the MOR hold or use: those become the MOR's.
- an SPBE's site (`lokasi`, Abel 2026-12-27): its Plant Floor and stations, with the whole SPBE above. Its accounts are
  switched off, never deleted. A PT with no other site goes too, so its name can be registered again.

A PC on its own is deleted from the Perangkat Lokasi list (PerangkatLokasi.on_trash, `perangkat.hapus_ikutan`)."""

import json

import frappe
from frappe.utils import now_datetime

from bpt import bengkel, bersihkan_spbe, kejadian, master_spbe, peran, perangkat, replikasi, utils, wajah_gagal
from bpt import spbe as spbe_mod
from bpt.replikasi import akun

MAKS = 500  # rows per call: the pages show at most a few hundred
TOLAK = "Tidak diizinkan."
MASTER = ("perusahaan", "kendaraan", "awak")
JENIS = (*MASTER, "dokumen", "kunjungan")


def boleh(user: str | None = None) -> bool:
	"""May `user` delete here? The pages show the delete tools on this; every method checks it again."""
	user = user or frappe.session.user
	return replikasi.mode() in ("tunggal", "sumber") and (user == "Administrator" or akun.SYSMAN in akun.peran_user(user))


def _jaga() -> None:
	if not boleh():
		frappe.throw(TOLAK, frappe.PermissionError)


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: `spbe._tulis` looks every unknown id up in Deleted Document, which has no index."""
	frappe.db.add_index("Deleted Document", ["deleted_name"])


def _daftar(nama) -> list[str]:
	if isinstance(nama, str):
		try:
			nama = json.loads(nama)
		except ValueError:
			nama = None
	if type(nama) is not list or not 1 <= len(nama) <= MAKS or not all(isinstance(n, str) and n for n in nama):
		frappe.throw(f"Pilih 1 sampai {MAKS} data.")
	return list(dict.fromkeys(nama))


def _master(jenis: str, name: str) -> dict:
	"""Mark one master deleted, with what hangs on it; counts per kind. Already gone: nothing."""
	if frappe.db.get_value(master_spbe.DT[jenis], name, "deleted_at", for_update=True) or not frappe.db.exists(master_spbe.DT[jenis], name):
		return {}
	hasil = {jenis: 1}
	if jenis == "perusahaan":
		mor = frappe.db.get_value(master_spbe.DT[jenis], name, "mor")
		for anak in ("kendaraan", "awak"):
			for n in frappe.get_all(master_spbe.DT[anak], {"company_id": name, "mor": mor, **spbe_mod.HIDUP}, pluck="name"):
				_tambah(hasil, _master(anak, n))
	if jenis == "kendaraan":
		for n in frappe.get_all("Tag RFID SPBE", {"vehicle_id": name, "status": "ACTIVE"}, pluck="name"):
			master_spbe._simpan("tag", n, {"status": "REPLACED", "pensiun_pada": now_datetime(), "alasan_pensiun": "Kendaraan dihapus"})
	# a gate-made row keeps its `spbe`, so an unshared one stays hidden from other gates; `spbe._tulis` answers its
	# gate's later copy `sudah`
	master_spbe._simpan(jenis, name, {"deleted_at": now_datetime()})
	return hasil


def _dokumen(name: str) -> dict:
	doc = frappe.db.exists("Dokumen SPBE", name) and frappe.get_doc("Dokumen SPBE", name, for_update=True)
	if not doc or doc.deleted_at:
		return {}
	doc.deleted_at = doc.updated_at = now_datetime()
	doc.save(ignore_permissions=True)
	spbe_mod.tandai_bentrok(name)
	return {"dokumen": 1}


def _kunjungan(name: str) -> dict:
	k = frappe.db.get_value("Kunjungan SPBE", name, ["spbe", "in_attempt_id", "out_attempt_id"], as_dict=True, for_update=True)
	if not k:
		return {}
	upaya = [a for a in (k.in_attempt_id, k.out_attempt_id) if a]
	ikut = [(dt, {"visit_id": name}) for dt in ("Mutasi Stok SPBE", "Ketidaksesuaian SPBE", "Event Palang SPBE", "Transaksi SPBE")]
	if upaya:
		ikut.append(("Override SPBE", {"attempt_id": ("in", upaya)}))
	for dt, saring in ikut:
		for n in frappe.get_all(dt, {"spbe": k.spbe, **saring}, pluck="name"):
			frappe.delete_doc(dt, n, ignore_permissions=True, flags={"bpt_stok": True})
	frappe.delete_doc("Kunjungan SPBE", name, ignore_permissions=True)
	frappe.db.set_value(kejadian.DT, {"spbe": k.spbe, "visit_id": name}, "visit_id", None)
	utils.publish_spbe(k.spbe)
	return {"kunjungan": 1}


def _tambah(a: dict, b: dict) -> None:
	for k, v in b.items():
		a[k] = a.get(k, 0) + v


@frappe.whitelist(methods=["POST"])
def hapus(jenis, nama) -> dict:
	"""Delete the picked rows of one kind, all or nothing; how many of each kind went."""
	_jaga()
	if not isinstance(jenis, str) or jenis not in JENIS:
		frappe.throw("Jenis data tidak dikenal.")
	hasil = {}
	for n in _daftar(nama):
		_tambah(hasil, _master(jenis, n) if jenis in MASTER else _dokumen(n) if jenis == "dokumen" else _kunjungan(n))
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="hapus", user=frappe.session.user, jenis=jenis, **{f"n_{k}": v for k, v in hasil.items()})
	return hasil


def _isi_spbe(kode) -> dict:
	"""The names `spbe` deletes besides the gate data: the PCs, and the masters its gate made."""
	if not isinstance(kode, str) or not kode or not frappe.db.exists("SPBE", kode):
		frappe.throw("SPBE tidak ditemukan.")
	pc = frappe.get_all(perangkat.DOCTYPE, {"spbe": kode}, pluck="name", order_by="name")
	return {"pc": pc, **{j: frappe.get_all(master_spbe.DT[j], {"spbe": kode}, pluck="name") for j in MASTER}}


def _dipakai_lain(jenis: str, name: str, kode: str) -> bool:
	"""Is this master of SPBE `kode`'s gate held by other gates (shared once), or a company another's truck or crew uses?"""
	if frappe.db.get_value(master_spbe.DT[jenis], name, "dibagi_mor"):
		return True
	return jenis == "perusahaan" and any(
		frappe.db.sql(
			f"select 1 from `tab{master_spbe.DT[anak]}` where company_id = %s and deleted_at is null"
			" and (ifnull(spbe, '') != %s or dibagi_mor = 1) limit 1",
			(name, kode),
		)
		for anak in ("kendaraan", "awak")
	)


@frappe.whitelist(methods=["POST"])
def rencana_spbe(kode) -> dict:
	"""What `spbe` would delete, as counts; writes nothing."""
	_jaga()
	isi = _isi_spbe(kode)
	tetap = {j: sum(_dipakai_lain(j, n, kode) for n in isi[j]) for j in MASTER}
	return {
		"pc": len(isi["pc"]), **{j: len(isi[j]) - tetap[j] for j in MASTER}, "tetap": sum(tetap.values()),
		**bersihkan_spbe.rencana(kode),
	}


@frappe.whitelist(methods=["POST"])
def spbe(kode, yakin=None) -> dict:
	"""Delete one SPBE's gate row with its PCs and gate data. Its Plant Floor, company and accounts stay (Lokasi page)."""
	_jaga()
	_isi_spbe(kode)  # refuses an unknown code
	if yakin != kode:
		frappe.throw("Ketik ulang kode SPBE untuk memastikan.")
	n = _kejadian([kode])
	hasil = {**_spbe(kode, _isi_spbe(kode)), **n}
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="hapus-spbe", user=frappe.session.user, spbe=kode, isi=hasil)
	return hasil


def _kejadian(gerbang: list) -> dict:
	"""These SPBEs' gate events and failed face scans, in committed rounds, so before the caller's transaction and after its refusals: a live PC
	is refused here too. A refusal or a timeout later has lost events only; deleting again goes on from there."""
	for pc in frappe.get_all(perangkat.DOCTYPE, {"spbe": ("in", gerbang)}, ["name", "status"]) if gerbang else []:
		perangkat.tolak_hidup(pc)
	return {dt: sum(hapus(k) for k in gerbang) for dt, hapus in bersihkan_spbe.PUTARAN.items()}


# shortcut: row by row in one web request; an SPBE with thousands of visits may time out (rolled back whole, its gate
# events apart), then run /bersihkan-spbe on the server first
def _spbe(kode: str, isi: dict) -> dict:
	for n in isi["pc"]:  # first: a live PC refuses here, before anything else is touched
		frappe.delete_doc(perangkat.DOCTYPE, n, ignore_permissions=True)
	hasil = {"pc": len(isi["pc"]), "tetap": 0, **bersihkan_spbe._hapus(kode)}
	for j in reversed(MASTER):  # a company after its trucks and crews
		for n in isi[j]:
			if _dipakai_lain(j, n, kode):
				master_spbe._simpan(j, n, {"spbe": None})
				_tambah(hasil, {"tetap": 1})
				continue
			if j == "kendaraan":
				for t in frappe.get_all("Tag RFID SPBE", {"vehicle_id": n}, pluck="name"):
					frappe.delete_doc("Tag RFID SPBE", t, ignore_permissions=True, flags={"bpt_master": True})
			frappe.delete_doc(master_spbe.DT[j], n, ignore_permissions=True)
			_tambah(hasil, {j: 1})
	spbe_mod.lupa_wajah(kode)
	frappe.delete_doc("SPBE", kode, ignore_permissions=True)
	return hasil


def _isi_lokasi(plant_floor) -> dict:
	"""An SPBE site (never a BPT): its row, gate rows, stations, downtime and whether its PT has another site."""
	pf = isinstance(plant_floor, str) and plant_floor and frappe.db.get_value(
		"Plant Floor", plant_floor, ["name", "company", "bpt_kode", "bpt_jenis"], as_dict=True
	)
	if not pf or pf.bpt_jenis != "SPBE" or not pf.bpt_kode:
		frappe.throw("Lokasi SPBE tidak ditemukan.")
	pf.gerbang = frappe.get_all("SPBE", {"plant_floor": pf.name}, pluck="name")
	pf.stasiun = frappe.get_all("Workstation", {"plant_floor": pf.name}, pluck="name")
	pf.downtime = frappe.get_all("Downtime Entry", {"workstation": ("in", pf.stasiun)}, pluck="name") if pf.stasiun else []
	pf.sendiri = (
		bool(pf.company)
		and not frappe.db.exists("Plant Floor", {"company": pf.company, "name": ("!=", pf.name)})
		and frappe.db.get_single_value("Global Defaults", "default_company") != pf.company
		# ERPNext's Company.on_trash deletes some rows by SQL without looking
		and not any(frappe.db.exists(dt, {"company": pf.company}) for dt in ("GL Entry", "Stock Ledger Entry", "Employee"))
	)
	return pf


def _dibatasi_tangan(pf) -> list[str]:
	"""Accounts limited by hand to this site, a station of it or its PT (when that goes too), with no role
	`peran.sinkron` scopes (a Pertamina user): without the row they would read every site."""
	aman = {*peran.TERCAKUP, peran.MAX, peran.PERTAMINA_MOR, peran.PEMANTAU_SPBE, *akun.PERAN_PC, akun.SYSMAN}
	izin = set()
	for allow, nilai in (("Plant Floor", [pf.name]), ("Workstation", pf.stasiun), ("Company", [pf.company] if pf.sendiri else [])):
		if nilai:
			izin |= set(frappe.get_all("User Permission", {"allow": allow, "for_value": ("in", nilai)}, pluck="user"))
	return sorted(u for u in izin if u not in akun.BEBAS and not aman & akun.peran_user(u))


def _tolak_tangan(pf) -> None:
	if tangan := _dibatasi_tangan(pf):
		frappe.throw(f"Akun ini dibatasi ke lokasi ini lewat Izin Pengguna: {', '.join(tangan)}. Hapus batasannya dulu.")


def _matikan(pengguna: list) -> None:
	"""Switch accounts off and end their sessions; call inside `bengkel._TanpaLogout`."""
	if pengguna:
		akun._akhiri_sesi(pengguna)
	for u in pengguna:
		d = frappe.get_doc("User", u, for_update=True)
		if d.enabled:
			d.enabled = 0
			d.set(bengkel.FIELD_NONAKTIF, 1)  # an owner comes back when another site of its PT is switched on
			d.flags.ignore_permissions = True
			d.save()


@frappe.whitelist(methods=["POST"])
def rencana_lokasi(plant_floor) -> dict:
	"""What `lokasi` would delete, as counts; writes nothing."""
	_jaga()
	pf = _isi_lokasi(plant_floor)
	hasil = {"kode": pf.bpt_kode, "pt": pf.company if pf.sendiri else None, "stasiun": len(pf.stasiun), "tetap": 0}
	for k in pf.gerbang:
		_tambah(hasil, rencana_spbe(k))
	pc = set(frappe.get_all(perangkat.DOCTYPE, {"spbe": ("in", pf.gerbang)}, pluck="user")) if pf.gerbang else set()
	hasil["akun"] = len(set(bengkel._akun_bengkel(pf.company, pf.name)) - pc)
	return hasil


@frappe.whitelist(methods=["POST"])
def lokasi(plant_floor, yakin=None) -> dict:
	"""Delete one SPBE site after its code is typed: its gate rows (`_spbe`), stations and Plant Floor, and its PT when
	nothing else uses it. All or nothing but the gate events, which go first (`_kejadian`); a record that still points
	at it makes Frappe refuse."""
	_jaga()
	pf = _isi_lokasi(plant_floor)
	if yakin != pf.bpt_kode:
		frappe.throw("Ketik ulang kode SPBE untuk memastikan.")
	_tolak_tangan(pf)
	if frappe.db.get_single_value("SPBE Demo", "lokasi") == pf.name:  # Frappe's link check would refuse after the events are gone
		frappe.throw("Kosongkan Lokasi SPBE di SPBE Demo dulu.")
	n = _kejadian(pf.gerbang)
	# a new transaction that starts with the lock `bengkel` and the owner's screen take: a site or account another tab
	# committed while this one waited is seen by every read below (leak hunt 2026-12-27; `_check_paralel`)
	frappe.db.rollback()
	frappe.db.sql("select name from tabCompany where name = %s for update", pf.company)
	pf = _isi_lokasi(plant_floor)
	_tolak_tangan(pf)
	hasil = {"tetap": 0, **n}
	sasaran = bengkel._akun_bengkel(pf.company, pf.name)
	for k in pf.gerbang:
		_tambah(hasil, _spbe(k, _isi_spbe(k)))
	with bengkel._TanpaLogout():  # Frappe's own logout of a disabled user commits mid-request
		sasaran = [u for u in sasaran if frappe.db.exists("User", u)]  # the PCs' accounts went with their PCs
		_matikan(sasaran)
		frappe.db.set_value("User", {"bpt_bpt": pf.name}, "bpt_bpt", None)
		frappe.db.delete("SPBE Dipantau", {"lokasi": pf.name})
		terkait = _cabut_izin([("Plant Floor", [pf.name]), ("Workstation", pf.stasiun)])
		for dt, nama in (("Downtime Entry", pf.downtime), ("Workstation", pf.stasiun), ("Plant Floor", [pf.name])):
			for n in nama:
				frappe.delete_doc(dt, n, ignore_permissions=True)
		if pf.sendiri:
			terkait |= _pt(pf.company)
			hasil["pt"] = int(not frappe.db.exists("Company", pf.company))
		for u in sorted(terkait):
			if frappe.db.exists("User Permission", {"user": u, "allow": "Company"}) or frappe.db.get_value("User", u, "bpt_mor"):
				peran.sinkron(u)
			elif set(frappe.get_roles(u)) & {*peran.TERCAKUP, peran.MAX}:  # its last PT went: no scope left, fail closed
				peran._tulis(u, [])
				peran._paket(u, False)
	hasil.update(stasiun=len(pf.stasiun), akun=len(sasaran))
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="hapus-lokasi", user=frappe.session.user, spbe=pf.bpt_kode, lokasi=pf.name, isi=hasil)
	return hasil


def _cabut_izin(daftar: list) -> set[str]:
	"""Delete every User Permission on these records; the users that held one, for a new sync afterwards."""
	kena = set()
	frappe.flags.bpt_peran = True  # `peran.ubah` would give an owner the row back while the site still exists
	try:
		for allow, nilai in daftar:
			for up in frappe.get_all("User Permission", {"allow": allow, "for_value": ("in", nilai)}, ["name", "user"]) if nilai else []:
				frappe.delete_doc("User Permission", up.name, ignore_permissions=True)
				kena.add(up.user)
	finally:
		frappe.flags.bpt_peran = False
	return kena


def _pt(company: str) -> set[str]:
	"""Delete a PT that has no site left (`_isi_lokasi`'s `sendiri`); it stays when a record still links to it."""
	frappe.db.savepoint("hapus_pt")
	try:
		kena = _cabut_izin([("Company", [company])])
		# an account this PT's owner made, even one with no scope left, never stays on without that mark
		_matikan(frappe.get_all("User", {"bpt_dibuat_pemilik": company, "enabled": 1}, pluck="name"))
		# the mark kept them operators for good (leak hunt H1); without it the owner's password and phone must not
		# open the account should our team ever give it another role, so every marked account loses both
		for u in frappe.get_all("User", {"bpt_dibuat_pemilik": company}, pluck="name"):
			akun.lupakan_otp(u)
			frappe.db.delete("__Auth", {"doctype": "User", "name": u, "fieldname": "password"})
			frappe.db.set_value("User", u, {"reset_password_key": None, "api_key": None}, update_modified=False)
		for field in ("bpt_perusahaan", "bpt_dibuat_pemilik"):
			frappe.db.set_value("User", {field: company}, field, None)
		frappe.delete_doc("Company", company, ignore_permissions=True)
		return kena
	except frappe.LinkExistsError:
		frappe.db.rollback(save_point="hapus_pt")
		frappe.clear_messages()
		return set()


def _check() -> str:
	"""Rolled back: `bench --site <site> execute bpt.hapus._check` (tunggal or sumber; needs migrate). Two throwaway
	SPBEs with PCs, masters, documents and visits: who may delete, what goes, what stays, and that a PC's later copy
	brings nothing back."""
	import os
	import uuid
	from unittest.mock import patch

	kode, lain = "ZZHPA", "ZZHPB"
	kini = now_datetime()

	def baru(dt, **isi):
		name = isi.pop("name", None) or str(uuid.uuid4())
		d = frappe.get_doc({"doctype": dt, "name": name, **isi})
		d.db_insert()
		return name

	def ditolak(fn, kelas=frappe.ValidationError):
		try:
			fn()
		except kelas:
			frappe.clear_messages()
			return
		raise AssertionError("not refused")

	asal = frappe.session.user
	try:
		# `lokasi` starts a new transaction: only a rollback to a savepoint is real here
		batal = frappe.db.rollback
		sebagian = lambda *a, save_point=None, **k: batal(save_point=save_point) if save_point else None  # noqa: E731
		with patch.object(frappe.db, "commit", lambda *a, **k: None), patch.object(frappe.db, "rollback", sebagian), patch.object(utils, "publish_spbe", lambda *a: None):
			for k in (kode, lain):
				baru("SPBE", name=k, kode=k, nama_spbe=k, mor="MOR 3")

			# who: a System Manager by its own role, never on the copy, never an SPBE's or Pertamina's account
			for user, mode, harap in (("Administrator", "sumber", 1), ("Administrator", "salinan", 0), ("Guest", "sumber", 0)):
				with patch.object(replikasi, "mode", return_value=mode):
					assert boleh(user) == bool(harap), (user, mode)
			with patch.object(akun, "peran_user", return_value={"Pertamina MOR", "Admin SPBE", "Paket Max"}):
				assert not boleh("x@contoh.test")
			with patch.object(akun, "peran_user", return_value={akun.SYSMAN}):
				assert boleh("x@contoh.test")
			frappe.set_user("Guest")
			for fn in (lambda: hapus("dokumen", ["x"]), lambda: rencana_spbe(kode), lambda: spbe(kode, kode)):
				ditolak(fn, frappe.PermissionError)
			frappe.set_user("Administrator")
			for jenis, nama in (("tag", ["x"]), (["dokumen"], ["x"]), ("dokumen", []), ("dokumen", "x"), ("dokumen", [["like", "%"]]), ("dokumen", ["x"] * (MAKS + 1))):
				ditolak(lambda j=jenis, n=nama: hapus(j, n))
			assert hapus("kunjungan", ["tidak-ada"]) == hapus("dokumen", '["tidak-ada"]') == hapus("awak", ["tidak-ada"]) == {}

			# a gate-made company with two trucks (one tagged) and a crew: marked, still its gate's, the tag retired
			pt = baru("Perusahaan SPBE", spbe=kode, mor="MOR 3", code="ZZHP", nama="PT ZZHP", kind="AGENT", status="ACTIVE", created_at=kini, updated_at=kini)
			truk = [baru("Kendaraan SPBE", spbe=kode, mor="MOR 3", plate_display=f"ZZ {i} HP", plate_key=f"ZZ{i}HP", type="AGENT_TRUCK", company_id=pt, status="ACTIVE", created_at=kini, updated_at=kini) for i in (1, 2)]
			awak = baru("Awak SPBE", spbe=kode, mor="MOR 3", nama="Uji", role="DRIVER", company_id=pt, status="ACTIVE", created_at=kini, updated_at=kini)
			tag = baru("Tag RFID SPBE", mor="MOR 3", vehicle_id=truk[0], epc="AB12CD34EF56", status="ACTIVE", didaftar_pada=kini)
			asing = baru("Kendaraan SPBE", mor="MOR 3", plate_display="ZZ 9 HP", plate_key="ZZ9HP", type="AGENT_TRUCK", company_id="lain", status="ACTIVE", created_at=kini, updated_at=kini)
			assert hapus("perusahaan", [pt]) == {"perusahaan": 1, "kendaraan": 2, "awak": 1}
			for j, n in (("perusahaan", pt), ("kendaraan", truk[0]), ("kendaraan", truk[1]), ("awak", awak)):
				r = frappe.db.get_value(master_spbe.DT[j], n, ["deleted_at", "spbe"], as_dict=True)
				assert r.deleted_at and r.spbe == kode, (j, r)
			assert frappe.db.get_value("Tag RFID SPBE", tag, "status") == "REPLACED"
			assert not frappe.db.get_value("Kendaraan SPBE", asing, "deleted_at"), "another company's truck went"
			assert hapus("perusahaan", [pt]) == {}, "deleted twice"
			# the deleted driver's name stays this gate's: no other PC of the MOR pulls it, no other SPBE's owner lists it
			def ditarik(k):
				syarat = f"select name from `tabAwak SPBE` m where m.name = %s and {master_spbe._milik('m.')}"
				return bool(frappe.db.sql(syarat, (awak, k, "MOR 3")))

			assert ditarik(kode) and not ditarik(lain), "an unshared crew reached another gate by its delete"
			assert not peran.awak_boleh(frappe.db.get_value("Awak SPBE", awak, "spbe"), 0, [lain])

			# documents: marked, so the PC hears it; its later status does not revive the row
			dok = [baru("Dokumen SPBE", spbe=k, type="LO", number="ZZHP/1", nomor_kunci="LO:ZZHP/1", status="OPEN", sumber="Manual gate", created_at=kini, updated_at=kini) for k in (kode, lain)]
			spbe_mod.tandai_bentrok(dok[0])
			assert frappe.db.get_value("Dokumen SPBE", dok[1], "bentrok_dengan") == dok[0]
			assert hapus("dokumen", [dok[0]]) == {"dokumen": 1}
			assert frappe.db.get_value("Dokumen SPBE", dok[0], "deleted_at") and not frappe.db.get_value("Dokumen SPBE", dok[1], "bentrok_dengan")
			jaga = frappe._dict(spbe=kode, user="Administrator", id="uji")
			nanti = frappe.utils.add_to_date(kini, minutes=5)
			d = {"jenis": "dokumen", "id": dok[0], "seq": 9, "updated_at": nanti, "nilai": {"type": "LO", "number": "ZZHP/1", "status": "CONSUMED", "updated_at": nanti}}
			assert spbe_mod._tulis(jaga, d) == "sudah" and frappe.db.get_value("Dokumen SPBE", dok[0], "status") == "OPEN"
			d = {"jenis": "kendaraan", "id": truk[0], "seq": 9, "updated_at": nanti, "nilai": {"plate_display": "ZZ 1 HP", "updated_at": nanti}}
			assert spbe_mod._tulis(jaga, d) == "sudah" and frappe.db.get_value("Kendaraan SPBE", truk[0], "deleted_at")

			# a visit with everything of its own; another visit's rows stay
			kj = []
			for i in (1, 2):
				n = baru("Kunjungan SPBE", spbe=kode, state="COMPLETED", in_attempt_id=f"zzhp-in-{i}", vehicle_id=truk[0], created_at=kini, updated_at=kini)
				kj.append((n, [
					("Mutasi Stok SPBE", baru("Mutasi Stok SPBE", spbe=kode, mor="MOR 3", jenis="GR", visit_id=n, kg=1)),
					("Override SPBE", baru("Override SPBE", spbe=kode, attempt_id=f"zzhp-in-{i}")),
					("Event Palang SPBE", baru("Event Palang SPBE", spbe=kode, visit_id=n)),
				]))
			assert hapus("kunjungan", [kj[0][0]]) == {"kunjungan": 1}
			assert not frappe.db.exists("Kunjungan SPBE", kj[0][0]) and not any(frappe.db.exists(*x) for x in kj[0][1])
			assert frappe.db.exists("Kunjungan SPBE", kj[1][0]) and all(frappe.db.exists(*x) for x in kj[1][1])
			d = {"jenis": "visit", "id": kj[0][0], "seq": 9, "updated_at": nanti, "nilai": {"state": "COMPLETED"}}
			assert spbe_mod.JENIS["visit"] == "Kunjungan SPBE" and spbe_mod._tulis(jaga, d) == "sudah"
			assert not frappe.db.exists("Kunjungan SPBE", kj[0][0]), "the PC brought a deleted visit back"
			d = {"jenis": "palang", "id": "zzhp-palang", "seq": 10, "updated_at": nanti, "nilai": {"visit_id": kj[0][0]}}
			assert spbe_mod._tulis(jaga, d) == "sudah" and not frappe.db.exists("Event Palang SPBE", "zzhp-palang")
			gi = spbe_mod._gi(jaga, kj[0][0], next(iter(spbe_mod.KG_PRODUK)), 1)
			assert gi["gi_number"] == spbe_mod.GI_DIHAPUS and not frappe.db.exists("Mutasi Stok SPBE", {"visit_id": kj[0][0]})

			# a visit the gate's Developer deleted: its stock rows go, a late GI books nothing
			gd = baru("Kunjungan SPBE", spbe=kode, state="COMPLETED", deleted_at=kini, created_at=kini, updated_at=kini)
			for x in ("GR", "GI"):
				baru("Mutasi Stok SPBE", spbe=kode, mor="MOR 3", jenis=x, visit_id=gd, kg=1)
			spbe_mod.catat_gr(jaga, frappe.get_doc("Kunjungan SPBE", gd))
			assert spbe_mod._gi(jaga, gd, next(iter(spbe_mod.KG_PRODUK)), 1)["gi_number"] == spbe_mod.GI_DIHAPUS
			assert not frappe.db.exists("Mutasi Stok SPBE", {"visit_id": gd}), "a gate-deleted visit left stock behind"
			d = {"jenis": "visit", "id": gd, "seq": 9, "updated_at": nanti, "nilai": {"state": "COMPLETED", "bast_kg": 5}}
			assert spbe_mod._tulis(jaga, d) == "sudah" and frappe.db.get_value("Kunjungan SPBE", gd, "deleted_at"), "a gate-deleted visit came back"
			frappe.delete_doc("Kunjungan SPBE", gd)

			# a visit's photo leaves the disk only after the commit
			foto = frappe.get_doc({
				"doctype": "File", "file_name": f"zzhp-{frappe.generate_hash(length=8)}.txt", "is_private": 1, "content": frappe.generate_hash(),
				"attached_to_doctype": "Kunjungan SPBE", "attached_to_name": kj[1][0],
			}).insert(ignore_permissions=True)
			frappe.db.savepoint("zzhpf")
			frappe.delete_doc("File", foto.name, ignore_permissions=True)
			assert os.path.exists(foto.get_full_path()), "the photo went before the commit"
			nanti_hapus = [f for f in frappe.db.after_commit._functions if getattr(f, "__name__", "") == "_delete_file_on_disk"]
			assert len(nanti_hapus) == 1, nanti_hapus
			nanti_hapus[0]()
			assert not os.path.exists(foto.get_full_path()), "the photo stayed after the commit"
			frappe.db.rollback(save_point="zzhpf")

			# a PC: refused while it reports, else gone with its history and account; no other account is touched
			email = "spbe-zzhpa-uji@pc-spbe.invalid"
			u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "uji", "user_type": "Website User", "send_welcome_email": 0, "roles": [{"role": perangkat.PERAN_SPBE}]})
			u.flags.no_welcome_mail = True
			u.insert(ignore_permissions=True)
			pc = baru(perangkat.DOCTYPE, name="PL-ZZHP1", jenis="SPBE", spbe=kode, status="Aktif", user=email, terakhir_lapor=now_datetime())
			riw = baru("Riwayat Pembaruan PC", perangkat=pc)
			for k in (kode, lain):
				baru(kejadian.DT, spbe=k, code="LOOP", at=kini)
				baru(wajah_gagal.DT, spbe=k, scan="gate", waktu=kini)

			def utuh():
				assert frappe.db.count(kejadian.DT, {"spbe": kode}) == 1, "a refusal deleted gate events"
				assert frappe.db.count(wajah_gagal.DT, {"spbe": kode}) == 1, "a refusal deleted failed face scans"

			ditolak(lambda: frappe.delete_doc(perangkat.DOCTYPE, pc))
			utuh()
			ditolak(lambda: spbe(kode, kode))
			utuh()
			assert frappe.db.exists("Kunjungan SPBE", kj[1][0]) and frappe.db.exists("User", email), "a refusal deleted something"
			frappe.db.set_value(perangkat.DOCTYPE, pc, "terakhir_lapor", None)  # activated a moment ago, no report yet
			ditolak(lambda: frappe.delete_doc(perangkat.DOCTYPE, pc))
			utuh()
			frappe.db.set_value(perangkat.DOCTYPE, pc, "status", "Dicabut")
			frappe.db.savepoint("zzhp")
			frappe.delete_doc(perangkat.DOCTYPE, pc)
			assert not frappe.db.exists("User", email) and not frappe.db.exists("Riwayat Pembaruan PC", riw)
			frappe.db.rollback(save_point="zzhp")
			with patch.object(akun, "peran_user", return_value={perangkat.PERAN_SPBE, akun.SYSMAN}):
				perangkat.hapus_akun(frappe.get_doc(perangkat.DOCTYPE, pc))
			assert frappe.db.exists("User", email), "a person's account was deleted with a PC"

			# the whole SPBE, only with its code typed; the other SPBE keeps everything
			ditolak(lambda: spbe(kode, "zzhpa"))
			utuh()
			ditolak(lambda: spbe(["like", "%"], ["like", "%"]))
			utuh()
			sisa = baru("Kendaraan SPBE", spbe=kode, mor="MOR 3", plate_display="ZZ 3 HP", plate_key="ZZ3HP", type="AGENT_TRUCK", company_id="lain", status="ACTIVE", deleted_at=kini, created_at=kini, updated_at=kini)
			# a company of this gate that another gate's truck uses, and a shared truck: both stay, the MOR's
			pt2 = baru("Perusahaan SPBE", spbe=kode, mor="MOR 3", code="ZZH2", nama="PT ZZH2", kind="AGENT", status="ACTIVE", created_at=kini, updated_at=kini)
			truk_lain = baru("Kendaraan SPBE", spbe=lain, mor="MOR 3", plate_display="ZZ 4 HP", plate_key="ZZ4HP", type="AGENT_TRUCK", company_id=pt2, status="ACTIVE", created_at=kini, updated_at=kini)
			tag_lain = baru("Tag RFID SPBE", mor="MOR 3", vehicle_id=truk_lain, epc="AB12CD34EF57", status="ACTIVE", didaftar_pada=kini)
			bagi = baru("Kendaraan SPBE", spbe=kode, dibagi_mor=1, mor="MOR 3", plate_display="ZZ 5 HP", plate_key="ZZ5HP", type="AGENT_TRUCK", company_id="lain", status="ACTIVE", created_at=kini, updated_at=kini)
			awak_mor = baru("Awak SPBE", mor="MOR 3", nama="Awak ZZ", role="DRIVER", company_id="lain", status="ACTIVE", wajah_di=json.dumps({kode: {"ada": True, "pada": "x"}, lain: {"ada": False, "pada": "x"}}), created_at=kini, updated_at=kini)
			r = rencana_spbe(kode)
			# trucks: the two deleted above and `sisa`
			assert (r["pc"], r["perusahaan"], r["kendaraan"], r["awak"], r["tetap"], r["Kunjungan SPBE"]) == (1, 1, 3, 1, 2, 1), r
			h = spbe(kode, kode)
			assert {k: h[k] for k in ("pc", "perusahaan", "kendaraan", "awak", "tetap")} == {k: r[k] for k in ("pc", "perusahaan", "kendaraan", "awak", "tetap")}, (h, r)
			assert h[wajah_gagal.DT] == r[wajah_gagal.DT] == 1 and frappe.db.count(wajah_gagal.DT, {"spbe": lain}) == 1, (h, r)
			assert h[kejadian.DT] == r[kejadian.DT] == 1 and frappe.db.count(kejadian.DT, {"spbe": lain}) == 1, (h, r)
			assert not frappe.db.exists("SPBE", kode) and not frappe.db.exists(perangkat.DOCTYPE, pc) and not frappe.db.exists("User", email)
			assert not any(frappe.db.exists("Kendaraan SPBE", x) for x in (sisa, *truk)) and not frappe.db.exists("Tag RFID SPBE", tag)
			for j, n in (("perusahaan", pt2), ("kendaraan", bagi)):
				assert frappe.db.get_value(master_spbe.DT[j], n, ["spbe", "deleted_at"]) == (None, None), (j, n)
			assert frappe.db.get_value("Kendaraan SPBE", truk_lain, ["spbe", "deleted_at"]) == (lain, None), "another gate's truck went"
			assert frappe.db.get_value("Tag RFID SPBE", tag_lain, "status") == "ACTIVE"
			assert set(json.loads(frappe.db.get_value("Awak SPBE", awak_mor, "wajah_di"))) == {lain}, "the deleted SPBE's face status stayed"
			assert frappe.db.exists("SPBE", lain) and frappe.db.exists("Dokumen SPBE", dok[1]), "another SPBE lost data"
			_check_lokasi(baru, ditolak)
		assert frappe.db.has_index("tabDeleted Document", "deleted_name_index"), "run bench migrate (hapus.pastikan)"
	finally:
		frappe.set_user(asal)
		frappe.db.rollback()
	return "ok"


def _check_lokasi(baru, ditolak) -> None:
	"""`lokasi`, inside `_check`'s transaction: an SPBE-only PT goes whole and its name is free again; a PT that also runs
	a BPT keeps it, with its owner."""
	from unittest.mock import patch

	from frappe.model.base_document import get_controller
	from frappe.twofactor import get_default, set_default
	from frappe.utils.password import update_password

	pt, dua = "PT ZZHL Satu", "PT ZZHL Dua"

	def situs(nama, singkatan, kode, jenis, lantai=None):
		# every new station re-scopes every account, a PT gets accounts and departments: minutes, and none is tested here
		with (
			patch.object(peran, "sinkron"), patch.dict(frappe.local.flags, {"ignore_chart_of_accounts": True}),
			patch.object(get_controller("Company"), "create_default_departments", lambda self: None),
		):
			return bengkel._pasang("uji", {
				"nama_pt": nama, "singkatan": singkatan, "kode": kode, "mor": 3, "lintang": -6.9, "bujur": 107.6,
				"kota": "", "wilayah": "", "paket": None if lantai else "Max",
			}, jenis, lantai)

	def orang(nama, *roles):
		u = frappe.get_doc({"doctype": "User", "email": f"{nama}@contoh.test", "first_name": nama, "send_welcome_email": 0,
			"roles": [{"role": r} for r in roles]})
		u.flags.no_welcome_mail = True
		return u.insert(ignore_permissions=True).name

	def izin(u):
		return set(frappe.get_all("User Permission", {"user": u}, pluck="for_value"))

	satu = situs(pt, "ZZHL1", "ZZHL1", "SPBE")
	bpt = situs(dua, "ZZHL2", "ZZHL2", "BPT")
	spbe2 = situs(dua, "ZZHL2", "ZZHL3", "SPBE", f"{dua} - SPBE")
	pemilik, op = orang("zzhl-pemilik", peran.PEMILIK_SPBE), orang("zzhl-op", peran.OPERATOR_SPBE)
	keduanya = orang("zzhl-dua", peran.PEMILIK, peran.PEMILIK_SPBE)
	peran.atur(pemilik, pt)
	peran.atur(op, pt, satu)
	peran.atur(keduanya, dua)
	frappe.db.set_value("User", op, {"bpt_bpt": satu, "bpt_perusahaan": pt, "bpt_dibuat_pemilik": pt})
	ws = frappe.get_all("Workstation", {"plant_floor": satu}, pluck="name")
	baru("Downtime Entry", name="ZZHL-DT", workstation=ws[0], bpt_plant_floor=satu)
	assert izin(op) >= {pt, satu, *ws} and spbe2 in izin(keduanya) and bpt in izin(keduanya)
	baru(kejadian.DT, spbe="ZZHL1", code="LOOP", at=now_datetime())

	def utuh():
		assert frappe.db.count(kejadian.DT, {"spbe": "ZZHL1"}) == 1, "a refusal deleted gate events"

	frappe.set_user("Guest")
	for fn in (lambda: rencana_lokasi(satu), lambda: lokasi(satu, "ZZHL1")):
		ditolak(fn, frappe.PermissionError)
	frappe.set_user("Administrator")
	for salah in (bpt, "tidak ada", None, ["like", "%"], {"name": satu}):  # a BPT is never deleted here
		ditolak(lambda x=salah: rencana_lokasi(x))
		ditolak(lambda x=salah: lokasi(x, "ZZHL2"))
	ditolak(lambda: lokasi(satu, "zzhl1"))
	utuh()
	lama = frappe.db.get_single_value("SPBE Demo", "lokasi")
	frappe.db.set_single_value("SPBE Demo", "lokasi", satu)
	ditolak(lambda: lokasi(satu, "ZZHL1"))
	utuh()
	frappe.db.set_single_value("SPBE Demo", "lokasi", lama)
	r = rencana_lokasi(satu)
	assert (r["kode"], r["pt"], r["stasiun"], r["akun"], r["pc"]) == ("ZZHL1", pt, len(ws), 2, 0), r
	assert rencana_lokasi(spbe2)["pt"] is None and rencana_lokasi(spbe2)["akun"] == 0

	# an account the owner made that lost its scope, and a Pertamina account limited by hand to the site, a station or the PT
	lepas, tangan = orang("zzhl-lepas", peran.OPERATOR_SPBE), orang("zzhl-tangan", peran.PERTAMINA)
	frappe.db.set_value("User", lepas, "bpt_dibuat_pemilik", pt)
	for u in (lepas, op):
		update_password(u, frappe.generate_hash(length=20))
		set_default(f"{u}_otplogin", 1)
	for allow, nilai in (("Plant Floor", satu), ("Workstation", ws[-1]), ("Company", pt)):
		up = frappe.get_doc({"doctype": "User Permission", "user": tangan, "allow": allow, "for_value": nilai, "apply_to_all_doctypes": 1})
		up.insert(ignore_permissions=True)
		ditolak(lambda: lokasi(satu, "ZZHL1"))
		utuh()
		assert frappe.db.exists("SPBE", "ZZHL1") and _dibatasi_tangan(_isi_lokasi(satu)) == [tangan], allow
		up.delete(ignore_permissions=True)

	# a living PC refuses before anything is touched
	pc = baru(perangkat.DOCTYPE, name="PL-ZZHL1", jenis="SPBE", spbe="ZZHL1", status="Aktif", terakhir_lapor=now_datetime())
	ditolak(lambda: lokasi(satu, "ZZHL1"))
	utuh()
	assert frappe.db.exists("Plant Floor", satu) and frappe.db.get_value("User", op, "enabled")
	frappe.db.set_value(perangkat.DOCTYPE, pc, "status", "Dicabut")

	h = lokasi(satu, "ZZHL1")
	assert (h["pt"], h["stasiun"], h["akun"], h["pc"]) == (1, len(ws), 2, 1), h
	sisa = [x for x in (("Plant Floor", satu), ("SPBE", "ZZHL1"), ("Company", pt), ("Downtime Entry", "ZZHL-DT"), *(("Workstation", w) for w in ws)) if frappe.db.exists(*x)]
	assert not sisa, sisa
	assert not frappe.db.get_value("User", lepas, "enabled") and not frappe.db.get_value("User", lepas, "bpt_dibuat_pemilik")
	# the owner's password and phone no longer open an account that lost its owner-made mark (`op` was off already by then)
	for u in (lepas, op):
		assert not frappe.db.get_value("User", u, "bpt_dibuat_pemilik") and not frappe.db.exists("__Auth", {"doctype": "User", "name": u, "fieldname": "password"}), u
		assert not get_default(f"{u}_otplogin"), u
	assert bengkel._status_situs(satu) is None and bengkel._status_situs(bpt) == 0  # no account is made on a deleted site
	for u in (pemilik, op):
		assert not frappe.db.get_value("User", u, "enabled") and not izin(u) and peran.MAX not in frappe.get_roles(u), (u, izin(u))
		frappe.get_doc("User", u).save()  # no dead link left on the account
	assert bengkel._cek_nama_pt(pt, {"dari_daftar": False}) == pt and bengkel._cek_kode("ZZHL1", {}) == "ZZHL1"
	assert situs(pt, "ZZHL1", "ZZHL1", "SPBE") == pt, "the PT cannot be registered again"

	h = lokasi(spbe2, "ZZHL3")
	assert h["akun"] == 0 and "pt" not in h and not frappe.db.exists("Plant Floor", spbe2), h
	assert frappe.db.exists("Plant Floor", bpt) and frappe.db.get_value("User", keduanya, "enabled")
	assert spbe2 not in izin(keduanya) and {dua, bpt} <= izin(keduanya), izin(keduanya)


def _check_paralel() -> str:
	"""`bench --site bpt.localhost execute bpt.hapus._check_paralel` (tunggal dev site, empty Log Replikasi, seed_demo): a
	second connection commits a BPT into the SPBE's PT after this one's snapshot opened; `lokasi` must see it and keep the
	PT. Stops before its first delete; the throwaway row is deleted again."""
	from unittest.mock import patch

	from bpt.replikasi import log

	assert replikasi.mode() == "tunggal" and not frappe.db.count("Log Replikasi"), "tunggal site with an empty Log Replikasi only"
	pf, nama = frappe.db.get_value("Plant Floor", {"bpt_kode": "CNR"}, ["name", "company", "bpt_kode"], as_dict=True), "ZZHP Tab Lain"
	utils.relax_snapshot_isolation()
	lihat = []

	class Cukup(Exception):
		pass

	def henti(*a):
		raise Cukup

	def catat(x, asli=_isi_lokasi):
		lihat.append(asli(x).sendiri)
		return asli(x)

	asal, db2 = frappe.session.user, log._koneksi_kedua()
	try:
		frappe.set_user("Administrator")
		assert not frappe.db.exists("Plant Floor", nama)
		db2.sql(
			"insert into `tabPlant Floor` (name, company, bpt_jenis, bpt_kode, creation, modified, owner, modified_by)"
			" values (%s, %s, 'BPT', 'ZZHP', now(), now(), 'Administrator', 'Administrator')",
			(nama, pf.company),
		)
		db2.commit()
		with (
			patch(f"{__name__}._isi_lokasi", catat), patch.object(bengkel, "_akun_bengkel", henti),
			patch.dict(bersihkan_spbe.PUTARAN, dict.fromkeys(bersihkan_spbe.PUTARAN, lambda k: 0)),  # they commit, and this is a real SPBE
		):
			try:
				lokasi(pf.name, pf.bpt_kode)
			except Cukup:
				pass
		assert lihat == [True, False], f"the other tab's site was not seen: {lihat}"
	finally:
		frappe.set_user(asal)
		frappe.db.rollback()
		db2.sql("delete from `tabPlant Floor` where name = %s", nama)
		db2.commit()
		db2.close()
	return "ok"
