"""SPBE master data on the cloud (page "Master SPBE", Abel 2026-12-16/17; spec 2026-12-16-master-spbe-cloud-design.md).

A Pertamina MOR user creates and edits its own MOR's transport companies, vehicles and crews (a crew
belongs to its company and drives any of its trucks); a System Manager any MOR's; an Admin SPBE (Abel 2026-12-22)
its own gate's rows only, stamped like a tablet's (`gerbang_admin`), never a tag. Pertamina, Admin Pertamina and an SPBE's owner and operator only view (their
scope: `peran.lingkup_spbe`, by MOR). Every SPBE of a MOR knows its masters: the PC SPBE pulls them through
`spbe.tarik_master` (`tarik`), looks up a tag or plate of another MOR through `spbe.cari` (`cari`) and our team
registers a truck's RFID tag through `spbe.daftar_tag` (`daftar_tag`). A tag is TID (the chip's factory id) + EPC
(our random key); its history is never deleted. KIR is hidden for now.

Writes are whitelisted methods with `ignore_permissions` after the role and MOR checks, like `dokumen_spbe.buat`;
refused on the read-only copy. Rows are named by a UUID (the PC keys its copy by it)."""

import re
import uuid
from contextlib import ExitStack
from datetime import timedelta

import frappe
from frappe.utils import add_days, getdate, now_datetime

from bpt import akses, peran, replikasi
from bpt import spbe as spbe_mod

TOLAK = "Tidak diizinkan."
MORS = tuple(f"MOR {n}" for n in sorted(peran.MOR))
JENIS_PT = ("TRANSPORTER", "AGENT")
JENIS_KENDARAAN = ("SKID_TANK", "AGENT_TRUCK", "OWNER")
PERAN_AWAK = ("AMT", "DRIVER")
STATUS_PT = ("ACTIVE", "INACTIVE")
STATUS_KENDARAAN = ("ACTIVE", "BLOCKED")
STATUS_TAG = ("ACTIVE", "LOST", "REPLACED")
MAKS_TAG = 2  # active tags per truck: either one read passes the gate, a third is `tag-ada` (Abel 2026-12-22)
SISI = ("SOPIR", "KENEK")  # the truck side a tag is stuck on, named from the truck itself (Abel 2026-12-22)
LABEL_SISI = {"SOPIR": "Sisi Sopir", "KENEK": "Sisi Kenek"}
POLA_HEX = re.compile(r"[0-9A-F]{8,64}", re.ASCII)  # TID and EPC as the reader sends them, upper-case hex
POLA_KODE = re.compile(r"[A-Za-z0-9._-]{1,20}", re.ASCII)
DT = {"perusahaan": "Perusahaan SPBE", "kendaraan": "Kendaraan SPBE", "awak": "Awak SPBE", "tag": "Tag RFID SPBE"}
# what the page and the PC see of each, in that order (no `spbe`, no `seq`: a master is the MOR's)
KOLOM = {
	"perusahaan": ("name", "mor", "code", "nama", "kind", "status", "modified"),
	"kendaraan": (
		*("name", "mor", "plate_display", "plate_key", "type", "company_id", "company_code", "company_name"),
		*("capacity_kg", "capacity_cylinders", "status", "modified"),
	),
	"awak": ("name", "mor", "nama", "role", "company_id", "company_name", "vehicle_id", "plate", "status", "consent_at", "modified"),
	"tag": (
		*("name", "mor", "vehicle_id", "plate", "tid", "epc", "sisi", "status", "didaftar_pada", "didaftar_oleh", "perangkat"),
		*("pensiun_pada", "alasan_pensiun", "modified"),
	),
}
TARIK_MAKS = 500
BATAS_PAKET = 50  # vehicles, and crews, per Tambah Data save (simpan_paket)
SETTLE = spbe_mod.SETTLE


# ---------- scope ----------


def _jaga_mode() -> None:
	if replikasi.mode() not in ("tunggal", "sumber"):
		frappe.throw("Data master SPBE hanya bisa diubah di BPT Auto.", frappe.PermissionError)


def mor_baca(user: str | None = None) -> list[str]:
	"""The MORs `user` reads (every MOR for Pertamina, System Manager, Administrator)."""
	lingkup = peran.lingkup_spbe(user or frappe.session.user)
	return list(MORS) if lingkup is None else peran.mor_lingkup(lingkup)


def penulis_mor(mor, user: str | None = None) -> bool:
	"""System Manager (and Administrator) any MOR; a Pertamina MOR user its own `bpt_mor` only, whatever other role it
	holds (a hand-made Pertamina + MOR mix reads every SPBE but writes its MOR alone, leak hunt 2026-12-16). These write
	every row of the MOR and own what they edit."""
	user = user or frappe.session.user
	if mor not in MORS:
		return False
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or "System Manager" in roles:
		return True
	return peran.PERTAMINA_MOR in roles and frappe.db.get_value("User", user, "bpt_mor") == mor


def gerbang_admin(mor, user: str | None = None) -> str | None:
	"""The gate row an Admin SPBE writes at in `mor` (Abel 2026-12-22), else None: its rows are stamped with it like a
	tablet's (`spbe`), and it edits only rows whose stored `spbe` is that gate."""
	for g in peran.gerbang_admin(user or frappe.session.user):
		if mor in MORS and frappe.db.get_value("SPBE", g, "mor") == mor:
			return g
	return None


def boleh_tulis(mor, user: str | None = None) -> bool:
	"""May `user` create in `mor`: a MOR writer (`penulis_mor`), or an Admin SPBE at a gate of that MOR."""
	return penulis_mor(mor, user) or bool(gerbang_admin(mor, user))


def _wajib_tulis(mor) -> None:
	akses.wajib("dokumen_spbe")
	_jaga_mode()
	if not boleh_tulis(mor):
		frappe.throw(TOLAK, frappe.PermissionError)


def _tersimpan(jenis: str, name) -> frappe._dict:
	"""The stored row (its MOR, and for an Admin SPBE its gate, decide the write, never what the client sends); a
	missing and a foreign row alike are "Tidak diizinkan.". A tag is a MOR writer's only."""
	if not isinstance(name, str) or not name:
		frappe.throw(TOLAK, frappe.PermissionError)
	kolom = ["name", "mor"] if jenis == "tag" else ["name", "mor", "spbe"]
	row = frappe.db.get_value(DT[jenis], name, kolom, as_dict=True, for_update=True)
	if not row or not (penulis_mor(row.mor) or (jenis != "tag" and row.spbe and row.spbe == gerbang_admin(row.mor))):
		frappe.throw(TOLAK, frappe.PermissionError)
	return row


# ---------- checks ----------


def _teks(nama: str, x, lo: int, hi: int) -> str:
	from bpt import dokumen_spbe

	return dokumen_spbe._teks(nama, x, lo, hi)


def _pilih(nama: str, x, sah) -> str:
	if x not in sah:
		frappe.throw(f"{nama} tidak dikenal.")
	return x


def kunci_plat(plat: str) -> str:
	"""The plate as compared: letters and digits, upper case (spbe-gate's plate_key, contract 4)."""
	return re.sub(r"[^A-Z0-9]", "", plat.upper())


def _angka(nama: str, x, bulat: bool, maks: float):
	if x in (None, ""):
		return None
	if isinstance(x, bool):
		frappe.throw(f"{nama} tidak valid.")
	try:
		n = float(x)
	except TypeError, ValueError:
		frappe.throw(f"{nama} tidak valid.")
	if not 0 < n <= maks or (bulat and n != int(n)):
		frappe.throw(f"{nama} harus lebih dari 0 dan paling besar {int(maks)}{' (bilangan bulat)' if bulat else ''}.")
	if round(n, 3) != n:  # the gate refuses more, and with it the whole page
		frappe.throw(f"{nama} paling banyak 3 angka di belakang koma.")
	return int(n) if bulat else n


def _pt(mor: str, company_id) -> frappe._dict:
	pt = frappe.db.get_value(
		"Perusahaan SPBE", {"name": company_id if isinstance(company_id, str) else "", "mor": mor, "deleted_at": ("is", "not set")},
		["name", "code", "nama", "status", "spbe", "dibagi_mor"], as_dict=True,
	)
	# an Admin SPBE picks only a company its gate's PC may read (`_boleh_baca`): another gate's unshared one stays its own
	if pt and not penulis_mor(mor) and not _boleh_baca(pt.spbe, frappe._dict(spbe=gerbang_admin(mor)), mor, pt.dibagi_mor):
		pt = None
	if not pt:
		frappe.throw("Perusahaan tidak ada di MOR ini.")
	return pt


def _kendaraan(mor: str, vehicle_id) -> frappe._dict:
	k = frappe.db.get_value(
		"Kendaraan SPBE", {"name": vehicle_id if isinstance(vehicle_id, str) else "", "mor": mor, "deleted_at": ("is", "not set")},
		["name", "plate_display", "company_id", "status"], as_dict=True,
	)
	if not k:
		frappe.throw("Kendaraan tidak ada di MOR ini.")
	return k


def _oleh() -> str:
	return frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user


def _simpan(jenis: str, name, isi: dict) -> str:
	"""Insert (name None: a new uuid7) or update one master row with `isi`; `updated_at` follows. An edit of a gate-made
	row by a MOR writer clears its `spbe`: the MOR owns it from then on, and the gate's later copy answers `sudah`
	(spbe._tulis). An Admin SPBE's row is its gate's, like a tablet's (Abel 2026-12-22): a new one is stamped with the
	gate, an edit keeps it, and while the gate's "Daftar dari tablet" is on it is shared for good (`tandai_dibagi`)."""
	kini = now_datetime()
	mor = isi.get("mor")
	if name:
		doc = frappe.get_doc(DT[jenis], name, for_update=True)
		doc.update(isi)
		if jenis != "tag" and penulis_mor(doc.mor) and not doc.deleted_at:
			doc.spbe = None  # not on a delete (bpt.hapus): without its gate an unshared crew's name would reach the whole MOR
		if jenis != "tag":
			tandai_dibagi(doc)
		doc.updated_at = kini
		doc.flags.bpt_master = True
		doc.save(ignore_permissions=True)
	else:
		doc = frappe.get_doc({"doctype": DT[jenis], **isi, "seq": 0, "created_at": kini, "updated_at": kini})
		if jenis != "tag" and not penulis_mor(mor):
			doc.spbe = gerbang_admin(mor)
			if not doc.spbe:  # a caller that skipped `_wajib_tulis`: never a row without a writer
				frappe.throw(TOLAK, frappe.PermissionError)
			tandai_dibagi(doc)
		doc.flags.bpt_master = True
		doc.insert(ignore_permissions=True, set_name=str(uuid.uuid7()))
	return doc.name


def _kunci(nama: str):
	return spbe_mod.kunci_dokumen(f"master:{nama}")  # the same named lock, another key space


# ---------- page methods ----------


def _status_wajah(wajah_di, lingkup) -> str | None:
	"""A crew's Face ID over the gates the user reads (an SPBE role: its own only): "ada" when one holds the face,
	"belum" when every report says none, None when no gate has reported yet (never shown as "belum")."""
	lapor = [v["ada"] for k, v in frappe.parse_json(wajah_di or "{}").items() if not isinstance(lingkup, list) or k in lingkup]
	return ("ada" if any(lapor) else "belum") if lapor else None


@frappe.whitelist(methods=["POST"])
def daftar(mor=None) -> dict:
	"""Companies, vehicles and crews of one MOR the user reads (default its first), and whether it may write there."""
	akses.wajib("dokumen_spbe")
	boleh = mor_baca()
	if mor in (None, ""):
		mor = boleh[0] if boleh else None
	if mor not in boleh:
		return {"mor": None, "mor_pilihan": boleh, "perusahaan": [], "kendaraan": [], "awak": [], "bisa_ubah": False}
	hasil = {"mor": mor, "mor_pilihan": boleh}
	lingkup = peran.lingkup_spbe(frappe.session.user)
	tulis = replikasi.mode() in ("tunggal", "sumber")
	penuh = tulis and penulis_mor(mor)
	gerbang = None if penuh or not tulis else gerbang_admin(mor)
	for jenis in ("perusahaan", "kendaraan", "awak"):
		# newest first; the page sorts them again by its Urutkan choice (`dibuat`, Abel 2026-12-22)
		hasil[jenis] = frappe.get_all(
			DT[jenis], filters={"mor": mor, "deleted_at": ("is", "not set")},
			fields=[*KOLOM[jenis][:-1], "spbe", "seq", "dibagi_mor", "creation as dibuat", *(["wajah_di"] if jenis == "awak" else [])], order_by="creation desc, name desc",
			limit_page_length=0,
		)
		if jenis == "awak" and isinstance(lingkup, list):  # an SPBE role: another gate's unshared crew stays its own
			hasil[jenis] = [x for x in hasil[jenis] if peran.awak_boleh(x.spbe, x.dibagi_mor, lingkup)]
		for x in hasil[jenis]:
			x.pop("dibagi_mor")
			if jenis == "awak":
				x["wajah"] = _status_wajah(x.pop("wajah_di"), lingkup)
			milik, seq = x.pop("spbe"), x.pop("seq")
			# gate-made ("Dari tablet" pill); the maker's code stays off the page. An Admin SPBE's row carries its gate too,
			# but a PC's seq starts at 1; the copy receives no seq and cannot tell them apart
			x["dari_tablet"] = bool(milik and (seq or replikasi.mode() == "salinan"))
			x["bisa_ubah"] = bool(penuh or (gerbang and milik == gerbang))  # an Admin SPBE edits its own gate's rows only
	aktif = {}
	tag = frappe.get_all(
		"Tag RFID SPBE", {"mor": mor, "status": "ACTIVE"}, ["vehicle_id", "tid", "sisi"], order_by="didaftar_pada asc, name asc"
	)
	for t in tag:  # up to MAKS_TAG per truck, oldest first; never the EPC on this page
		sisi = LABEL_SISI.get(t.sisi, "Sisi belum diisi")
		aktif.setdefault(t.vehicle_id, []).append(f"{sisi}: {t.tid or 'Tanpa TID'}")
	for k in hasil["kendaraan"]:
		k["tag_aktif"] = ", ".join(aktif[k.name]) if k.name in aktif else None
	hasil["bisa_ubah"] = bool(penuh or gerbang)
	from bpt import hapus

	hasil["bisa_hapus"] = hapus.boleh()
	hasil["bisa_tag"] = bool(penuh)  # Tandai hilang/diganti: a MOR writer's only
	return hasil


def _isi_perusahaan(mor: str, nama, code, kind, status) -> dict:
	"""A company's checked fields (no database read); shared by `simpan_perusahaan` and `simpan_paket`."""
	isi = {
		"mor": mor, "nama": _teks("Nama perusahaan", nama, 1, spbe_mod.NAMA_PT[2]), "kind": _pilih("Jenis", kind, JENIS_PT),
		"status": _pilih("Status", status, STATUS_PT),
	}
	if not isinstance(code, str) or not POLA_KODE.fullmatch(code.strip()):
		frappe.throw("Kode perusahaan 1-20 karakter: huruf, angka, titik, garis bawah, atau tanda minus.")
	isi["code"] = code.strip()
	return isi


def _kunci_pt(isi: dict) -> str:
	return f"pt:{isi['mor']}:{isi['code'].upper()}"


def _tulis_perusahaan(name, isi: dict) -> str:
	"""Store a checked company, under `_kunci(_kunci_pt(isi))` held through the caller's commit (no commit here)."""
	mor = isi["mor"]
	# Tablet-made companies may already share a code: only a changed code is checked, or none could be edited.
	lama = (frappe.db.get_value(DT["perusahaan"], name, "code") or "").upper() if name else None
	ada = lama != isi["code"].upper() and frappe.db.sql(
		"select name from `tabPerusahaan SPBE` where mor = %s and upper(code) = %s and deleted_at is null "
		"and name != %s limit 1 for update",
		(mor, isi["code"].upper(), name or ""),
	)
	if ada:
		frappe.throw(f"Kode {isi['code']} sudah dipakai perusahaan lain di {mor}.")
	hasil = _simpan("perusahaan", name, isi)
	if name:  # the label copies on its vehicles and crews follow
		for dt in ("Kendaraan SPBE", "Awak SPBE"):
			for n in frappe.get_all(dt, {"company_id": name}, pluck="name"):
				d = frappe.get_doc(dt, n, for_update=True)
				d.update({"company_name": isi["nama"], "company_code": isi["code"]})  # both carry the code
				d.updated_at = now_datetime()
				d.save(ignore_permissions=True)
	return hasil


def _isi_kendaraan(mor: str, pt, plate, type, status, capacity_kg, capacity_cylinders) -> dict:
	"""A vehicle's checked fields for company `pt` (a stored row's name, code and nama; no database read)."""
	plat = " ".join(_teks("Plat", plate, 1, spbe_mod.PLAT[2]).upper().split())
	kunci = kunci_plat(plat)
	if not 1 <= len(kunci) <= 15:
		frappe.throw("Plat harus berisi huruf atau angka (paling banyak 15).")
	return {
		"mor": mor, "plate_display": plat, "plate_key": kunci, "type": _pilih("Jenis kendaraan", type, JENIS_KENDARAAN),
		"company_id": pt.name, "company_code": pt.code, "company_name": pt.nama, "status": _pilih("Status", status, STATUS_KENDARAAN),
		"capacity_kg": _angka("Kapasitas (kg)", capacity_kg, False, 100000),
		"capacity_cylinders": _angka("Kapasitas (tabung)", capacity_cylinders, True, 100000),
	}


def _kunci_plat(isi: dict) -> str:
	return f"plat:{isi['mor']}:{isi['plate_key']}"


def _tulis_kendaraan(name, isi: dict) -> str:
	"""Store a checked vehicle, under `_kunci(_kunci_plat(isi))` held through the caller's commit (no commit here)."""
	# plate unique per MOR among live rows (a locking read: another tab's commit must be seen)
	ada = frappe.db.sql(
		"select name from `tabKendaraan SPBE` where mor = %s and plate_key = %s and deleted_at is null and name != %s "
		"limit 1 for update",
		(isi["mor"], isi["plate_key"], name or ""),
	)
	if ada:
		frappe.throw(f"Plat {isi['plate_display']} sudah terdaftar di {isi['mor']}.")
	hasil = _simpan("kendaraan", name, isi)
	if name:
		for n in frappe.get_all("Tag RFID SPBE", {"vehicle_id": name}, pluck="name"):
			d = frappe.get_doc("Tag RFID SPBE", n)
			d.plate, d.flags.bpt_master = isi["plate_display"], True
			d.save(ignore_permissions=True)
	return hasil


def _isi_awak(mor: str, pt, nama, role, status, consent_at) -> dict:
	"""A crew's checked fields for company `pt`; a stored `vehicle_id`/`plate` is cleared (see `simpan_awak`)."""
	isi = {
		"mor": mor, "nama": _teks("Nama", nama, 1, spbe_mod.NAMA_ORANG[2]), "role": _pilih("Peran", role, PERAN_AWAK),
		"company_id": pt.name, "company_code": pt.code, "company_name": pt.nama, "status": _pilih("Status", status, STATUS_PT),
		"vehicle_id": None, "plate": None, "consent_at": None,
	}
	if consent_at not in (None, ""):
		try:
			isi["consent_at"] = getdate(consent_at)
		except Exception:
			frappe.clear_messages()
			frappe.throw("Tanggal persetujuan tidak valid.")
		if not isi["consent_at"] or isi["consent_at"].year < 2000 or isi["consent_at"] > getdate():  # getdate("0001-01-01") is None; the gate refuses a year before 2000
			frappe.throw("Tanggal persetujuan harus antara tahun 2000 dan hari ini.")
	return isi


@frappe.whitelist(methods=["POST"])
def simpan_perusahaan(mor, nama, code, kind, status="ACTIVE", name=None) -> dict:
	if name:
		mor = _tersimpan("perusahaan", name).mor  # a company never moves to another MOR
	_wajib_tulis(mor)
	isi = _isi_perusahaan(mor, nama, code, kind, status)
	with _kunci(_kunci_pt(isi)):
		hasil = _tulis_perusahaan(name, isi)
		frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="master-perusahaan", user=frappe.session.user, mor=mor, id=hasil)
	return {"name": hasil}


@frappe.whitelist(methods=["POST"])
def simpan_kendaraan(mor, plate, type, company_id, status="ACTIVE", capacity_kg=None, capacity_cylinders=None, name=None) -> dict:
	if name:
		mor = _tersimpan("kendaraan", name).mor
	_wajib_tulis(mor)
	isi = _isi_kendaraan(mor, _pt(mor, company_id), plate, type, status, capacity_kg, capacity_cylinders)
	with _kunci(_kunci_plat(isi)):
		hasil = _tulis_kendaraan(name, isi)
		frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="master-kendaraan", user=frappe.session.user, mor=mor, id=hasil)
	return {"name": hasil}


@frappe.whitelist(methods=["POST"])
def simpan_awak(mor, nama, role, company_id, status="ACTIVE", consent_at=None, name=None) -> dict:
	"""A crew (AMT for a skid tank, DRIVER for an agent truck) of one company. A crew is not tied to a truck: any active
	crew of a company may drive any of its trucks (Abel 2026-12-17, replaces 1 truck = 1 crew). A stored `vehicle_id`
	and `plate` from before are cleared on the row's next save (a PC must not tie the crew to an old truck)."""
	if name:
		mor = _tersimpan("awak", name).mor
	_wajib_tulis(mor)
	hasil = _simpan("awak", name, _isi_awak(mor, _pt(mor, company_id), nama, role, status, consent_at))
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="master-awak", user=frappe.session.user, mor=mor, id=hasil)
	return {"name": hasil}


def _json(nama: str, x, jenis):
	"""A JSON argument of `simpan_paket` (a string from the form, or already parsed) of the given type."""
	if isinstance(x, str) and x.strip():
		try:
			x = frappe.parse_json(x)
		except ValueError:
			frappe.throw(f"Data {nama} tidak valid.")
	elif isinstance(x, str):
		x = None
	if x is None and jenis is list:
		x = []
	if not isinstance(x, jenis) or (jenis is list and not all(isinstance(b, dict) for b in x)):
		frappe.throw(f"Data {nama} tidak valid.")
	return x


def _baris(label: str, fn, *x):
	"""Run one row's check or write; a refusal names the row ("Kendaraan baris 2: ...")."""
	try:
		return fn(*x)
	except frappe.ValidationError as e:
		frappe.clear_messages()
		frappe.throw(f"{label}: {e}")


@frappe.whitelist(methods=["POST"])
def simpan_paket(mor, perusahaan, kendaraan=None, awak=None) -> dict:
	"""The Tambah Data wizard (design 2026-12-22-admin-spbe): one company, an existing one (`{"name": id}`) or a new one
	(`{"nama", "code", "kind"}`), plus up to `BATAS_PAKET` new vehicles (`{"plate", "type", "capacity_kg",
	"capacity_cylinders"}`) and crews (`{"nama", "role"}`) of it, all new and active, in one transaction with the
	single saves' own checks. All or nothing: any refusal rolls every row back and names the row and field."""
	_wajib_tulis(mor)
	p = _json("perusahaan", perusahaan, dict)
	ks = _json("kendaraan", kendaraan, list)
	ws = _json("AMT", awak, list)
	if len(ks) > BATAS_PAKET or len(ws) > BATAS_PAKET:
		frappe.throw(f"Paling banyak {BATAS_PAKET} kendaraan dan {BATAS_PAKET} AMT sekali simpan.")
	if p.get("name"):
		pt, isi_pt = _baris("Perusahaan", _pt, mor, p["name"]), None
		if not ks and not ws:
			frappe.throw("Tambahkan minimal satu kendaraan atau AMT.")
	else:
		isi_pt = _baris("Perusahaan", _isi_perusahaan, mor, p.get("nama"), p.get("code"), p.get("kind"), "ACTIVE")
		pt = frappe._dict(name=None, code=isi_pt["code"], nama=isi_pt["nama"])
	# every row checked before any lock or write; the company's id is filled in once it is stored
	isi_k = [
		_baris(f"Kendaraan baris {i}", _isi_kendaraan, mor, pt, b.get("plate"), b.get("type"), "ACTIVE", b.get("capacity_kg"), b.get("capacity_cylinders"))
		for i, b in enumerate(ks, 1)
	]
	isi_w = [_baris(f"AMT baris {i}", _isi_awak, mor, pt, b.get("nama"), b.get("role"), "ACTIVE", None) for i, b in enumerate(ws, 1)]
	plat = [x["plate_key"] for x in isi_k]
	for i, k in enumerate(plat, 1):
		if k in plat[: i - 1]:
			frappe.throw(f"Kendaraan baris {i}: plat {isi_k[i - 1]['plate_display']} sudah ada di baris {plat.index(k) + 1}.")
	kunci = sorted({*([_kunci_pt(isi_pt)] if isi_pt else []), *map(_kunci_plat, isi_k)})  # one order: no lock cycles
	sp = "bpt_master_paket"
	with ExitStack() as tumpuk:
		try:
			for k in kunci:
				tumpuk.enter_context(_kunci(k))
		except frappe.QueryDeadlockError:
			frappe.throw("Data yang sama sedang disimpan di tempat lain. Coba lagi sebentar.")
		frappe.db.savepoint(sp)
		try:
			if isi_pt:
				pt.name = _baris("Perusahaan", _tulis_perusahaan, None, isi_pt)
			nama_k = []
			for i, x in enumerate(isi_k, 1):
				x["company_id"] = pt.name
				nama_k.append(_baris(f"Kendaraan baris {i}", _tulis_kendaraan, None, x))
			nama_w = []
			for i, x in enumerate(isi_w, 1):
				x["company_id"] = pt.name
				nama_w.append(_baris(f"AMT baris {i}", _simpan, "awak", None, x))
		except Exception:
			frappe.db.rollback(save_point=sp)  # the company too (a `_check` runs with commit and rollback faked)
			raise
		frappe.db.commit()
	spbe_mod.audit(
		hasil="ok", aksi="master-paket", user=frappe.session.user, mor=mor, id=pt.name, baru=bool(isi_pt),
		kendaraan=len(nama_k), awak=len(nama_w),
	)
	return {"perusahaan": pt.name, "kendaraan": nama_k, "awak": nama_w}


@frappe.whitelist(methods=["POST"])
def riwayat_tag(vehicle_id) -> list:
	"""Every tag the truck ever had, newest first (a lost or replaced one included)."""
	akses.wajib("dokumen_spbe")
	mor = frappe.db.get_value("Kendaraan SPBE", vehicle_id if isinstance(vehicle_id, str) else "", "mor")
	if not mor or mor not in mor_baca():
		frappe.throw(TOLAK, frappe.PermissionError)
	# never the EPC: it is the tag's key (the gate checks TID + EPC), and the page has viewers who are not our team
	kolom = [k for k in KOLOM["tag"][:-1] if k != "epc"]
	return frappe.get_all(
		"Tag RFID SPBE", {"vehicle_id": vehicle_id}, kolom, order_by="didaftar_pada desc, name desc", limit_page_length=0
	)


@frappe.whitelist(methods=["POST"])
def lepas_tag(name, status, alasan) -> dict:
	"""Retire an active tag as LOST or REPLACED, with a reason. The row stays."""
	row = _tersimpan("tag", name)
	_wajib_tulis(row.mor)
	_pilih("Status", status, ("LOST", "REPLACED"))
	alasan = _teks("Alasan", alasan, 5, 300)
	doc = frappe.get_doc("Tag RFID SPBE", name, for_update=True)
	if doc.status != "ACTIVE":
		frappe.throw("Tag ini sudah tidak aktif.")
	doc.update({"status": status, "pensiun_pada": now_datetime(), "alasan_pensiun": alasan})
	doc.flags.bpt_master = True
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="master-lepas-tag", user=frappe.session.user, mor=row.mor, id=name)
	return {"name": name}


# ---------- the PC SPBE's doors (spbe.tarik_master, spbe.cari, spbe.daftar_tag call these after spbe._jaga) ----------


def _mor_pc(jaga) -> str:
	mor = frappe.db.get_value("SPBE", jaga.spbe, "mor")
	if mor not in MORS:
		replikasi.tolak_terbatas("spbe:mor", user=jaga.user)
	return mor


def _milik(a: str) -> str:
	"""SQL: the master row (table alias `a`, such as "m." or "k."; never bare, the subquery's `tabSPBE s` would capture
	an unqualified column) is one the PC may read (contract C4, design 2026-12-22): a
	MOR-made row, its own SPBE's, or another gate's of its MOR whose "Daftar dari tablet" is on now or that was shared
	once (`dibagi_mor`, never cleared: a later LOST, INACTIVE or delete must still reach the PCs that hold it, Abel
	2026-12-22). Params: the PC's SPBE, then its MOR. Never shared, a gate-made master stays its SPBE's (security review
	2026-12-17)."""
	return (
		f"(ifnull({a}spbe, '') = '' or {a}spbe = %s or {a}spbe in"
		f" (select s.name from `tabSPBE` s where s.mor = %s and (s.daftar_tablet = 1 or {a}dibagi_mor = 1)))"
	)


def _boleh_baca(spbe, jaga, mor: str, dibagi=0) -> bool:
	"""`_milik` for one stored row's `spbe` and `dibagi_mor`."""
	if spbe in (None, "", jaga.spbe):
		return True
	if dibagi:
		return bool(frappe.db.exists("SPBE", {"name": spbe, "mor": mor}))
	return bool(frappe.db.exists("SPBE", {"name": spbe, "mor": mor, "daftar_tablet": 1}))


def tandai_dibagi(doc) -> None:
	"""A gate-made master saved while its SPBE's switch is on is shared for good (`dibagi_mor`), before its save."""
	if doc.spbe and not doc.dibagi_mor and frappe.db.get_value("SPBE", doc.spbe, "daftar_tablet"):
		doc.dibagi_mor = 1


def setelan(spbe: str) -> dict:
	"""What the PC's gate follows from the cloud (contract C1): sent on every `tarik` page."""
	return {"daftar_tablet": bool(frappe.db.get_value("SPBE", spbe, "daftar_tablet"))}


def segarkan(spbe: str) -> None:
	"""`spbe`'s switch just went on: its gate-made masters are shared for good (`dibagi_mor`) and, with their trucks'
	tags, get a new `modified`, so the other PCs of its MOR, whose cursors are past them, pull them now
	(`bengkel.atur_daftar_tablet`). The change log records the replicated ones; Tag RFID SPBE is not replicated."""
	from bpt.replikasi import log

	kini = now_datetime()
	for jenis in ("perusahaan", "kendaraan", "awak"):
		nama = frappe.get_all(DT[jenis], {"spbe": spbe}, pluck="name")
		if nama:
			frappe.db.sql(f"update `tab{DT[jenis]}` set modified = %s, dibagi_mor = 1 where name in %s", (kini, nama))
			log.catat_banyak(DT[jenis], nama)
	frappe.db.sql(
		"update `tabTag RFID SPBE` t join `tabKendaraan SPBE` k on k.name = t.vehicle_id set t.modified = %s where k.spbe = %s",
		(kini, spbe),
	)


def serahkan(kode: str, yakin: str = "") -> dict:
	"""Hand the MOR-made masters of `kode`'s MOR to that SPBE, so its Admin SPBE may edit them (Abel 2026-12-28: UJBS's
	list, typed in by Administrator). Bench only, never whitelisted. Without `yakin` it writes nothing and lists the names;
	`yakin` must repeat `kode`. Every row is shared for good (`dibagi_mor`): the MOR's other SPBEs hold it already and must
	keep hearing of it. Tags follow their truck.

	    bench --site <site> execute bpt.master_spbe.serahkan --kwargs "{'kode': 'UJBS'}"
	    bench --site <site> execute bpt.master_spbe.serahkan --kwargs "{'kode': 'UJBS', 'yakin': 'UJBS'}"
	"""
	_jaga_mode()
	mor = frappe.db.get_value("SPBE", kode, "mor") if isinstance(kode, str) and kode else None
	if mor not in MORS:
		frappe.throw(f"SPBE {kode!r} tidak ditemukan atau belum punya MOR.")
	if yakin not in ("", kode):
		frappe.throw("Ketik ulang kode SPBE di 'yakin' untuk memastikan.")
	hasil = {"spbe": kode, "mor": mor, "ditulis": bool(yakin)}
	for jenis, label in (("perusahaan", "nama"), ("kendaraan", "plate_display"), ("awak", "nama")):
		baris = frappe.get_all(
			DT[jenis], {"mor": mor, "spbe": ("is", "not set"), "deleted_at": ("is", "not set")}, ["name", label], order_by=label
		)
		hasil[jenis] = [b[label] for b in baris]
		for b in baris if yakin else ():
			doc = frappe.get_doc(DT[jenis], b.name, for_update=True)
			doc.update({"spbe": kode, "dibagi_mor": 1, "updated_at": now_datetime()})
			doc.flags.bpt_master = True
			doc.save(ignore_permissions=True)
	if yakin:
		frappe.db.commit()
		jumlah = {j: len(hasil[j]) for j in ("perusahaan", "kendaraan", "awak")}
		spbe_mod.audit(hasil="ok", aksi="master-serahkan", user=frappe.session.user, spbe=kode, mor=mor, **jumlah)
	return hasil


def _iso(x):
	return spbe_mod._iso(x)


def _wire(jenis: str, d) -> dict:
	"""A master row as the PC gets it: snake-case keys, times with a zone, no `modified`."""
	out = {k: v for k, v in d.items() if k not in ("modified", "name")}
	out["id"] = d.name
	if jenis == "tag":
		out["sisi"] = out.get("sisi") or None  # a tag stored before 2026-12-22 has no side
	for k in ("didaftar_pada", "pensiun_pada", "deleted_at"):  # a gate-deleted master must reach the PCs as deleted
		if k in out:
			out[k] = _iso(out[k])
	if jenis == "awak" and out.get("consent_at"):
		out["consent_at"] = str(out["consent_at"])
	return out


def tarik(jaga, kursor=None, batas=TARIK_MAKS) -> dict:
	"""One page of the PC's MOR's masters changed after `kursor`, all four jenis on one (modified, jenis, name) cursor.
	Rows younger than SETTLE are sent but the cursor stops before them (`spbe.potong_settle`). Inactive rows are sent
	too: the PC must learn a deactivation."""
	if type(batas) is str and batas.isascii() and batas.isdigit() and len(batas) <= 4:
		batas = int(batas)
	if type(batas) is not int or not 1 <= batas <= TARIK_MAKS:
		spbe_mod._tolak_parameter(jaga, "tarik_master")
	mulai = ()
	if kursor not in (None, ""):
		# any stored name (rows a PC made before 2026-12-16 kept its ids), as spbe.POLA_KURSOR: a uuid-only cursor would
		# park the PC for good on the first other name
		pola = r"([0-9T:. -]{19,26})\|(perusahaan|kendaraan|awak|tag)\|([0-9A-Za-z_.-]{1,140})"
		m = re.fullmatch(pola, kursor) if type(kursor) is str and len(kursor) <= 200 else None
		try:
			mulai = (frappe.utils.get_datetime(m.group(1)), m.group(2), m.group(3)) if m else None
		except Exception:
			mulai = None
		if mulai is None:
			spbe_mod._tolak_parameter(jaga, "tarik_master")
	mor = _mor_pc(jaga)
	bagian, nilai = [], []
	for jenis in ("perusahaan", "kendaraan", "awak", "tag"):
		# a gate-made master stays its own SPBE's until the MOR edits it (security review 2026-12-17), unless its SPBE's
		# "Daftar dari tablet" is on now or the row was shared once (C4, `dibagi_mor`): one PC never adds trucks or
		# companies to every gate of the MOR otherwise
		milik = f" and {_milik('m.')}"
		if jenis == "tag":  # nor the tag of such a truck (leak hunt 2026-12-19); a MOR takeover re-saves its tags
			milik = f" and not exists (select 1 from `tabKendaraan SPBE` k where k.name = m.vehicle_id and not {_milik('k.')})"
		bagian.append(f"select m.modified, %s as jenis, m.name from `tab{DT[jenis]}` m where m.mor = %s{milik}")
		nilai += [jenis, mor, jaga.spbe, mor]
	sql = " union all ".join(bagian)
	syarat, akhir_nilai = "", []
	if mulai:
		syarat = " where (modified > %s or (modified = %s and (jenis > %s or (jenis = %s and name > %s))))"
		akhir_nilai = [mulai[0], mulai[0], mulai[1], mulai[1], mulai[2]]
	baris = frappe.db.sql(
		f"select modified, jenis, name from ({sql}) u{syarat} order by modified asc, jenis asc, name asc limit %s",
		(*nilai, *akhir_nilai, batas + 1), as_dict=True,
	)
	baris, ada_lagi, endap = spbe_mod.potong_settle(baris, batas, now_datetime() - timedelta(seconds=SETTLE))
	hasil = {j: [] for j in DT}
	for jenis in DT:
		nama = [b.name for b in baris if b.jenis == jenis]
		if nama:
			kolom = [*KOLOM[jenis], *(() if jenis == "tag" else ("deleted_at",))]
			# oldest change first: the gate gives a plate or code to the last row that holds it
			for d in frappe.get_all(DT[jenis], {"name": ("in", nama)}, kolom, order_by="modified asc, name asc", limit_page_length=0):
				hasil[jenis].append(_wire(jenis, d))
	akhir = f"{endap.modified.isoformat(sep='T')}|{endap.jenis}|{endap.name}" if endap else (kursor or "")
	spbe_mod.audit(hasil="ok", aksi="tarik_master", id=jaga.id, user=jaga.user, spbe=jaga.spbe, jumlah=len(baris), ada_lagi=ada_lagi)
	return {
		"versi": spbe_mod.VERSI, "mor": mor, **hasil, "kursor": akhir, "ada_lagi": ada_lagi, "waktu_server": _iso(now_datetime()),
		"setelan": setelan(jaga.spbe),
	}


def _hex(x):
	if x in (None, ""):
		return None
	if type(x) is not str:
		return False
	x = x.strip().upper()
	return x if POLA_HEX.fullmatch(x) else False


def cari(jaga, tid=None, epc=None, plate=None) -> dict:
	"""An unknown tag or plate at the gate: where is it registered (any MOR)? The truck, its company and its MOR, and
	whether that is the PC's own MOR; never a tag's EPC (the key) or a crew (no crew belongs to a truck since 2026-12-17). A tag
	answers only when TID and EPC both match the same active tag (an EPC alone could be a clone). An EPC sent alone (the
	gate's reader gives no TID yet, Abel 2026-12-19) finds only a tag registered without a TID: a tag with one still
	needs both."""
	tid, epc = _hex(tid), _hex(epc)
	if tid is False or epc is False or (plate is not None and type(plate) is not str) or (tid and not epc) or not (epc or plate):
		spbe_mod._tolak_parameter(jaga, "cari")
	kendaraan, tag = None, None
	if tid:
		tag = frappe.db.get_value("Tag RFID SPBE", {"tid": tid, "status": "ACTIVE"}, ["vehicle_id", "epc"], as_dict=True)
		if tag and tag.epc != epc:
			tag = None
			hasil = {"ada": False}  # the same answer as an unknown TID: a TID is readable by anyone, never an oracle
			spbe_mod.audit(hasil="ok", aksi="cari", id=jaga.id, user=jaga.user, spbe=jaga.spbe, ada=False, tidak_cocok=True)
			return hasil
		if tag:
			kendaraan = tag.vehicle_id
	elif epc:
		baris = frappe.db.sql(
			"select vehicle_id from `tabTag RFID SPBE` where epc = %s and status = 'ACTIVE' and ifnull(tid, '') = '' limit 1",
			(epc,),
		)
		kendaraan = baris[0][0] if baris else None
	elif plate:
		kunci = kunci_plat(plate)
		if not 1 <= len(kunci) <= 15:
			spbe_mod._tolak_parameter(jaga, "cari")
		# a MOR-made truck, or one the PC's own SPBE made; another PC's gate-made row only under C4 (security review
		# 2026-12-17, design 2026-12-22)
		baris = frappe.db.sql(
			f"""select m.name from `tabKendaraan SPBE` m where m.plate_key = %s and m.deleted_at is null
			and ifnull(m.mor, '') != '' and {_milik('m.')} order by m.modified desc limit 1""",
			(kunci, jaga.spbe, _mor_pc(jaga)),
		)
		kendaraan = baris[0][0] if baris else None
	hasil = {"ada": False}
	k = kendaraan and frappe.db.get_value(
		"Kendaraan SPBE", kendaraan, ["name", "mor", "plate_display", "type", "company_name", "status", "spbe", "dibagi_mor"], as_dict=True
	)
	lain = k and k.spbe not in (None, "", jaga.spbe)
	if k and (not _boleh_baca(k.spbe, jaga, _mor_pc(jaga), k.dibagi_mor) or (lain and k.mor != _mor_pc(jaga))):
		# another SPBE's gate-made truck stays unknown through its tag too, as through its plate; a shared one only
		# while it is still of the PC's MOR (its gate row's MOR may have moved since it was stored)
		k = None
	if k:  # a tag whose truck row is gone answers "not found", never a 417
		hasil = {
			"ada": True, "mor": k.mor, "mor_sendiri": k.mor == _mor_pc(jaga),
			"kendaraan": {"id": k.name, "plate_display": k.plate_display, "type": k.type, "company_name": k.company_name, "status": k.status},
			"awak": None,  # kontrak v1 keeps the key; no crew belongs to a truck since 2026-12-17
		}
	spbe_mod.audit(hasil="ok", aksi="cari", id=jaga.id, user=jaga.user, spbe=jaga.spbe, ada=hasil["ada"])
	return hasil


def daftar_tag(jaga, vehicle_id=None, tid=None, epc=None, oleh=None, sisi=None) -> dict:
	"""Bind TID + EPC to a truck of the PC's MOR (our team, from spbe-gate's developer page): a MOR-made truck or one
	of the PC's own SPBE. A truck holds at most `MAKS_TAG` (2) active tags, added without the MOR (Abel 2026-12-22);
	a third is `tag-ada` (the MOR retires one on Master SPBE first, security review 2026-12-17, so a stolen PC cannot
	pile tags on a truck); a TID or EPC active on another truck is refused (`tag-dipakai`). Sending the same pair
	again answers `sudah`.

	The TID is optional until the gate's reader sends it (Abel 2026-12-19): an EPC alone registers a tag without a
	TID, as safe as the PC's local list it replaces (an EPC can be copied). Sending the same EPC again answers `sudah`
	with or without a TID; a TID for a truck's tag that has none (or its TID or EPC in another pair) is `tag-ada`,
	whatever its count (no silent upgrade: a stolen PC knows
	its MOR's EPCs from `tarik`, so it could plant wrong TIDs). Adding TIDs later is its own job.

	`sisi` (Abel 2026-12-22, optional: an older PC sends none) is the truck side the tag is stuck on, SOPIR or KENEK;
	a new tag on a side another ACTIVE tag of the truck already holds is `sisi-dipakai`. A blank side never clashes,
	and `sudah` leaves the stored side as it is."""
	tid, epc = _hex(tid), _hex(epc)
	sisi = None if sisi in (None, "") else sisi
	if (
		tid is False or not epc or type(vehicle_id) is not str or not spbe_mod.POLA_ID.fullmatch(vehicle_id)
		or (sisi is not None and (type(sisi) is not str or sisi not in SISI))
	):
		spbe_mod._tolak_parameter(jaga, "daftar_tag")
	if oleh is not None:
		try:
			oleh = spbe_mod._teks("oleh", oleh, 1, 140)
		except spbe_mod._Tolak:
			spbe_mod._tolak_parameter(jaga, "daftar_tag")
	mor = _mor_pc(jaga)
	k = frappe.db.get_value(
		"Kendaraan SPBE", {"name": vehicle_id, "mor": mor, "deleted_at": ("is", "not set")}, ["name", "plate_display", "spbe", "dibagi_mor"], as_dict=True
	)
	if not k or not _boleh_baca(k.spbe, jaga, mor, k.dibagi_mor):
		spbe_mod.audit(hasil="tolak:kendaraan", aksi="daftar_tag", id=jaga.id, user=jaga.user, spbe=jaga.spbe)
		return {"hasil": "tolak", "alasan": "kendaraan-tidak-ada"}
	with _kunci("tag"):  # one lock for every tag write: TID and EPC are unique network-wide
		pakai = frappe.db.sql(
			"select name, vehicle_id, tid, epc from `tabTag RFID SPBE` where status = 'ACTIVE' and (epc = %s or tid = %s) for update",
			(epc, tid or ""), as_dict=True,
		)
		if any(p.vehicle_id == k.name and p.epc == epc and (not tid or p.tid == tid) for p in pakai):
			return {"hasil": "sudah"}
		if any(p.vehicle_id != k.name for p in pakai):
			spbe_mod.audit(hasil="tolak:tag-dipakai", aksi="daftar_tag", id=jaga.id, user=jaga.user, spbe=jaga.spbe)
			return {"hasil": "tolak", "alasan": "tag-dipakai"}
		if sisi and frappe.db.sql(
			"select 1 from `tabTag RFID SPBE` where vehicle_id = %s and status = 'ACTIVE' and sisi = %s limit 1 for update",
			(k.name, sisi),
		):
			spbe_mod.audit(hasil="tolak:sisi-dipakai", aksi="daftar_tag", id=jaga.id, user=jaga.user, spbe=jaga.spbe)
			return {"hasil": "tolak", "alasan": "sisi-dipakai"}
		# `pakai` left is this truck's own tag in another pair (no silent TID upgrade or swap); else at most MAKS_TAG active
		aktif = frappe.db.sql(
			"select count(*) from `tabTag RFID SPBE` where vehicle_id = %s and status = 'ACTIVE' for update", (k.name,)
		)[0][0]
		if pakai or aktif >= MAKS_TAG:
			spbe_mod.audit(hasil="tolak:tag-ada", aksi="daftar_tag", id=jaga.id, user=jaga.user, spbe=jaga.spbe)
			return {"hasil": "tolak", "alasan": "tag-ada"}
		kini = now_datetime()
		d = frappe.get_doc(
			{
				"doctype": "Tag RFID SPBE", "mor": mor, "vehicle_id": k.name, "plate": k.plate_display, "tid": tid, "epc": epc, "sisi": sisi,
				"status": "ACTIVE", "didaftar_pada": kini, "didaftar_oleh": oleh or "Developer", "perangkat": jaga.perangkat,
			}
		)
		d.flags.bpt_master = True
		d.insert(ignore_permissions=True, set_name=str(uuid.uuid7()))
		frappe.db.commit()
	spbe_mod.audit(hasil="ok", aksi="daftar_tag", id=jaga.id, user=jaga.user, spbe=jaga.spbe)
	return {"hasil": "baru", "id": d.name}


# ---------- check ----------


def _check() -> str:
	"""`bench --site bpt.localhost execute bpt.master_spbe._check`: the page methods per role (mor3, Pertamina, CNR's
	owner and operator, a hand-made Pertamina + MOR mix, System Manager), the copy and the feature switch, then the PC's
	helpers (`tarik`, `cari`, `daftar_tag`) with a faked `jaga`; needs seed_demo. Rolled back (`frappe.db.commit` a no-op
	inside), row counts unchanged."""
	from bpt import perangkat, setup

	perangkat._boleh_cek(frappe.local.site, frappe.conf)
	cnr = next(s for s in setup.SITUS if s["jenis"] == "SPBE")
	assert frappe.db.exists("Plant Floor", cnr["pf"]), f"{cnr['pf']} is not seeded: run bpt.setup.seed_demo first"
	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	for kode in ("CEK-M1", "CEK-M3B", "CEK-M3C"):
		assert not frappe.db.exists("SPBE", kode), f"SPBE {kode} exists: delete the leftover test row"
	sebelum = {t: frappe.db.count(t) for t in (*DT.values(), "SPBE", "Has Role")}
	akses.lupa()
	try:
		with perangkat._tanpa_commit():
			_uji(cnr, setup)
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		akses.lupa()
		frappe.clear_cache(user=setup.MOR_USER)
		frappe.local.message_log = []
	sesudah = {t: frappe.db.count(t) for t in sebelum}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return "ok"


def _uji(cnr, setup):
	m3, m1 = "MOR 3", "MOR 1"
	a = frappe.db.get_value("SPBE", {"plant_floor": cnr["pf"]})
	if not a:  # CNR's owner and operator read the MOR of a gate row linked to their Plant Floor
		a = "CEK-M3"
		frappe.get_doc({"doctype": "SPBE", "kode": a, "nama_spbe": "SPBE Uji M3", "mor": m3, "plant_floor": cnr["pf"]}).insert(
			ignore_permissions=True
		)
	assert frappe.db.get_value("SPBE", a, "mor") == m3, f"{a} is not in MOR 3"
	b = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-M1", "nama_spbe": "SPBE Uji M1", "mor": m1})
	b.flags.tanpa_lokasi = True
	b.insert(ignore_permissions=True)

	def sebagai(user, fn, *x, **k):
		frappe.set_user(user)
		try:
			return fn(*x, **k)
		finally:
			frappe.set_user("Administrator")

	def ditolak(user, fn, *x, jenis=frappe.ValidationError, **k):
		try:
			sebagai(user, fn, *x, **k)
		except jenis as e:
			frappe.clear_messages()
			return str(e)
		raise AssertionError(f"{user}: {fn.__name__} {x} {k} was not refused")

	adm, mor, pert, pemilik, operator = "Administrator", setup.MOR_USER, setup.PERTAMINA_USER, cnr["pemilik"], cnr["operator"]
	tolak = frappe.PermissionError
	# companies: mor3 creates, a code is unique per MOR whatever its case, bad input refused
	pt = sebagai(mor, simpan_perusahaan, m3, "PT Uji Master", "UJM-1", "TRANSPORTER")["name"]
	assert uuid.UUID(pt).version == 7 and frappe.db.get_value(DT["perusahaan"], pt, ["mor", "spbe"]) == (m3, None), pt
	assert "sudah dipakai" in ditolak(mor, simpan_perusahaan, m3, "PT Lain", " ujm-1 ", "AGENT")
	for salah in (dict(code="a b"), dict(code=""), dict(kind="X"), dict(nama="<b>"), dict(status="BLOCKED")):
		ditolak(mor, simpan_perusahaan, **{"mor": m3, "nama": "PT X", "code": "UJM-9", "kind": "AGENT", **salah})
	pt2 = sebagai(mor, simpan_perusahaan, m3, "PT Uji Dua", "UJM-2", "AGENT")["name"]
	# a code two tablet-made companies already share: the row still saves (deactivate) while its code stays
	d = frappe.get_doc(DT["perusahaan"], pt2)
	d.code = "UJM-1"
	d.save(ignore_permissions=True)
	sebagai(mor, simpan_perusahaan, m3, "PT Uji Dua", "UJM-1", "AGENT", status="INACTIVE", name=pt2)
	assert frappe.db.get_value(DT["perusahaan"], pt2, "status") == "INACTIVE"
	sebagai(mor, simpan_perusahaan, m3, "PT Uji Dua", "UJM-2", "AGENT", name=pt2)  # back, for what follows
	assert "sudah dipakai" in ditolak(mor, simpan_perusahaan, m3, "PT Uji Dua", "ujm-1", "AGENT", name=pt2)
	# vehicles: the plate normalised, unique per MOR (another MOR may hold it), only this MOR's company
	k = sebagai(mor, simpan_kendaraan, m3, "  zz  9101 uj ", "SKID_TANK", pt, capacity_kg="5000")["name"]
	row = frappe.db.get_value(DT["kendaraan"], k, ["plate_display", "plate_key", "company_code", "capacity_kg", "mor"], as_dict=True)
	assert (row.plate_display, row.plate_key, row.company_code, row.capacity_kg, row.mor) == ("ZZ 9101 UJ", "ZZ9101UJ", "UJM-1", 5000, m3), row
	assert "sudah terdaftar" in ditolak(mor, simpan_kendaraan, m3, "ZZ-9101-UJ", "AGENT_TRUCK", pt2)
	pt_m1 = sebagai(adm, simpan_perusahaan, m1, "PT Uji MOR 1", "UJM-1", "TRANSPORTER")["name"]  # codes are per MOR too
	k_m1 = sebagai(adm, simpan_kendaraan, m1, "ZZ 9101 UJ", "OWNER", pt_m1)["name"]
	k_m1b = sebagai(adm, simpan_kendaraan, m1, "ZZ 77 MSA", "SKID_TANK", pt_m1)["name"]
	assert "tidak ada di MOR ini" in ditolak(mor, simpan_kendaraan, m3, "ZZ 9 Z", "SKID_TANK", pt_m1)
	for salah in (dict(capacity_cylinders="1.5"), dict(capacity_kg=True), dict(capacity_kg="-1"), dict(capacity_kg="nan"), dict(capacity_kg="5000.1234"), dict(type="TRUK"), dict(plate="---")):
		ditolak(mor, simpan_kendaraan, **{"mor": m3, "plate": "ZZ 9 Z", "type": "SKID_TANK", "company_id": pt, **salah})
	k2 = sebagai(mor, simpan_kendaraan, m3, "ZZ 9102 UJ", "AGENT_TRUCK", pt2)["name"]
	# crews: of a company, never of a truck (two active crews of one company both fine), a valid consent date
	w = sebagai(mor, simpan_awak, m3, "Budi Uji", "AMT", pt, consent_at="2026-12-17")["name"]
	assert frappe.db.get_value(DT["awak"], w, ["plate", "company_code"]) == (None, "UJM-1")
	w2 = sebagai(mor, simpan_awak, m3, "Andi Uji", "AMT", pt)["name"]
	assert frappe.db.get_value(DT["awak"], w2, "status") == "ACTIVE"
	sebagai(mor, simpan_awak, m3, "Budi Uji", "AMT", pt, consent_at="2026-12-17", name=w)
	# an old crew row loses its stored truck on its next save
	frappe.db.set_value(DT["awak"], w2, {"vehicle_id": k, "plate": "ZZ 9101 UJ"}, update_modified=False)
	sebagai(mor, simpan_awak, m3, "Andi Uji", "AMT", pt, status="INACTIVE", name=w2)
	assert frappe.db.get_value(DT["awak"], w2, ["vehicle_id", "plate", "status"]) == (None, None, "INACTIVE")
	assert "tidak ada di MOR ini" in ditolak(mor, simpan_awak, m3, "Citra Uji", "DRIVER", pt_m1)
	# a date the gate refuses (a birth date, a typo) would stop every master pull of the MOR (audit 2027-01-02, A2-3)
	for tgl in ("bukan tanggal", "1985-03-02", "0001-01-01", str(add_days(getdate(), 2))):
		assert "Tanggal" in ditolak(mor, simpan_awak, m3, "Citra Uji", "DRIVER", pt2, consent_at=tgl), tgl
	ditolak(mor, simpan_awak, m3, "Citra Uji", "SOPIR", pt2)
	w3 = sebagai(mor, simpan_awak, m3, "Citra Uji", "DRIVER", pt2)["name"]
	# mor3 at MOR 1: refused, a new row or another MOR's stored one
	ditolak(mor, simpan_perusahaan, m1, "PT X", "UJM-9", "AGENT", jenis=tolak)
	ditolak(mor, simpan_kendaraan, m3, "ZZ 9101 UJ", "OWNER", pt, name=k_m1, jenis=tolak)
	ditolak(mor, simpan_perusahaan, m3, "PT X", "UJM-9", "AGENT", name=pt_m1, jenis=tolak)
	ditolak(mor, simpan_kendaraan, m3, "ZZ 1", "OWNER", pt, name=str(uuid.uuid4()), jenis=tolak)  # missing: the same answer
	# an edit keeps the stored MOR (the client's is ignored) and its labels follow on vehicles and crews
	sebagai(mor, simpan_perusahaan, m1, "PT Uji Master Baru", "UJM-1B", "TRANSPORTER", name=pt)
	assert frappe.db.get_value(DT["perusahaan"], pt, ["mor", "code"]) == (m3, "UJM-1B")
	assert frappe.db.get_value(DT["kendaraan"], k, ["company_name", "company_code"]) == ("PT Uji Master Baru", "UJM-1B")
	assert frappe.db.get_value(DT["awak"], w, ["company_name", "company_code"]) == ("PT Uji Master Baru", "UJM-1B")
	_uji_paket(m3, m1, mor, pert, pt, pt_m1, sebagai, ditolak)

	# the PC's helpers: daftar_tag, cari, tarik (spbe.* run these after spbe._jaga)
	jaga = frappe._dict(id="cek", user="cek", spbe=a, perangkat="cek")
	jaga_m1 = frappe._dict(id="cek", user="cek", spbe="CEK-M1", perangkat="cek")
	hx = lambda: uuid.uuid4().hex.upper()  # noqa: E731

	def tag_ditarik(j) -> dict:  # id -> sisi of every tag pulled
		kursor, hasil = "", {}
		while True:
			h = tarik(j, kursor)
			hasil |= {x["id"]: x["sisi"] for x in h["tag"]}
			if not h["ada_lagi"]:
				return hasil
			kursor = h["kursor"]

	tid1, epc1, tid2, epc2 = hx(), hx(), hx(), hx()
	t1 = daftar_tag(jaga, k, tid1, epc1, "Tim Uji", "SOPIR")
	assert t1["hasil"] == "baru" and frappe.db.get_value(DT["tag"], t1["id"], ["status", "mor", "didaftar_oleh", "plate", "sisi"]) == (
		"ACTIVE", m3, "Tim Uji", "ZZ 9101 UJ", "SOPIR"
	)
	assert daftar_tag(jaga, k, tid1.lower(), f" {epc1.lower()} ") == {"hasil": "sudah"}
	assert daftar_tag(jaga, k, tid1, epc1, sisi="KENEK") == {"hasil": "sudah"}, "the same pair with another side"
	assert frappe.db.get_value(DT["tag"], t1["id"], "sisi") == "SOPIR", "sudah changed the stored side"
	# a second tag straight from the PC (Abel 2026-12-22, MAKS_TAG), on a free side; a third waits for the MOR to retire one
	assert daftar_tag(jaga, k, tid2, epc2, sisi="SOPIR") == {"hasil": "tolak", "alasan": "sisi-dipakai"}
	assert daftar_tag(jaga, k2, tid1, hx(), sisi="KENEK") == {"hasil": "tolak", "alasan": "tag-dipakai"}, "tag-dipakai first"
	t2 = daftar_tag(jaga, k, tid2, epc2, sisi="KENEK")
	assert t2["hasil"] == "baru" and frappe.db.get_value(DT["tag"], t1["id"], "status") == "ACTIVE", t2
	assert frappe.db.get_value(DT["tag"], t2["id"], ["didaftar_oleh", "sisi"]) == ("Developer", "KENEK")
	assert daftar_tag(jaga, k, hx(), hx()) == {"hasil": "tolak", "alasan": "tag-ada"}, "a third active tag"
	assert daftar_tag(jaga, k, hx(), hx(), sisi="KENEK") == {"hasil": "tolak", "alasan": "sisi-dipakai"}, "sisi before tag-ada"
	assert daftar_tag(jaga, k, tid2, epc2) == {"hasil": "sudah"}, "the second pair again at the limit"
	assert daftar_tag(jaga, k, tid1, epc2) == {"hasil": "tolak", "alasan": "tag-ada"}, "its own TID and EPC swapped"
	for t, e in ((tid1, epc1), (tid2, epc2)):  # either active tag finds the truck
		assert cari(jaga, tid=t, epc=e)["kendaraan"]["id"] == k, t
	ditarik = tag_ditarik(jaga)
	assert (ditarik.get(t1["id"]), ditarik.get(t2["id"])) == ("SOPIR", "KENEK"), "both tags pulled with their side"
	sebagai(mor, lepas_tag, t1["id"], "REPLACED", "diganti tag baru")
	assert frappe.db.get_value(DT["tag"], t2["id"], "status") == "ACTIVE", "retiring one left the other"
	t5 = daftar_tag(jaga, k, hx(), hx())
	assert t5["hasil"] == "baru", "a new tag beside the one left, a blank side never clashes"
	assert t5["id"] in (d := tag_ditarik(jaga)) and d[t5["id"]] is None, "a blank side is pulled as null"
	assert daftar_tag(jaga, k, hx(), hx()) == {"hasil": "tolak", "alasan": "tag-ada"}
	assert daftar_tag(jaga, k2, tid2, hx()) == {"hasil": "tolak", "alasan": "tag-dipakai"}
	assert daftar_tag(jaga, k2, hx(), epc2) == {"hasil": "tolak", "alasan": "tag-dipakai"}
	assert daftar_tag(jaga, k_m1, hx(), hx()) == {"hasil": "tolak", "alasan": "kendaraan-tidak-ada"}
	assert daftar_tag(jaga, str(uuid.uuid4()), hx(), hx()) == {"hasil": "tolak", "alasan": "kendaraan-tidak-ada"}
	for salah in (dict(tid="XYZ"), dict(tid="ABC"), dict(epc=None), dict(epc=5), dict(vehicle_id=None), dict(vehicle_id="bukan-uuid"), dict(oleh="<b>"), dict(sisi="KIRI"), dict(sisi="sopir"), dict(sisi=1), dict(sisi=0), dict(sisi=False)):
		ditolak(adm, daftar_tag, **{"jaga": jaga, "vehicle_id": k, "tid": hx(), "epc": hx(), **salah})
	t_m1 = daftar_tag(jaga_m1, k_m1, hx(), hx())["id"]
	# no TID yet (the reader sends the EPC only, Abel 2026-12-19): an EPC alone registers and answers `sudah` again;
	# its EPC clashes like any other; a TID never upgrades it silently
	k3 = sebagai(mor, simpan_kendaraan, m3, "ZZ 9103 UJ", "OWNER", pt2)["name"]
	epc3 = hx()
	t4 = daftar_tag(jaga, k3, None, epc3, "Tim Uji")
	assert t4["hasil"] == "baru" and frappe.db.get_value(DT["tag"], t4["id"], ["tid", "epc"]) == (None, epc3), t4
	assert daftar_tag(jaga, k3, "", f" {epc3.lower()} ") == {"hasil": "sudah"}
	assert daftar_tag(jaga, k3, hx(), epc3) == {"hasil": "tolak", "alasan": "tag-ada"}
	epc6 = hx()
	t6 = daftar_tag(jaga, k3, None, epc6)
	assert t6["hasil"] == "baru", "a second EPC-only tag"
	assert cari(jaga, epc=epc6)["kendaraan"]["id"] == k3 and cari(jaga, epc=epc3)["kendaraan"]["id"] == k3
	assert daftar_tag(jaga, k3, None, hx()) == {"hasil": "tolak", "alasan": "tag-ada"}
	assert daftar_tag(jaga, k2, None, epc3) == {"hasil": "tolak", "alasan": "tag-dipakai"}
	assert daftar_tag(jaga, k2, None, epc2) == {"hasil": "tolak", "alasan": "tag-dipakai"}, "an EPC with a TID elsewhere"
	assert daftar_tag(jaga, k2, hx(), epc3) == {"hasil": "tolak", "alasan": "tag-dipakai"}
	assert daftar_tag(jaga, k, None, epc2) == {"hasil": "sudah"}, "an EPC-only call for a tag with a TID on its truck"
	# cari: a tag answers only for TID + EPC of one active tag, never its EPC; a plate in another MOR is not "own"
	c = cari(jaga, tid=tid2, epc=epc2)
	assert c["ada"] and c["mor"] == m3 and c["mor_sendiri"] and c["kendaraan"]["id"] == k and c["awak"] is None, c
	assert epc2 not in frappe.as_json(c) and tid2 not in frappe.as_json(c), c
	assert cari(jaga, tid=tid2, epc=epc1) == {"ada": False}
	assert cari(jaga, tid=tid1, epc=epc1) == {"ada": False}, "a replaced tag answered"
	# an EPC alone finds only a tag registered without a TID
	c = cari(jaga, epc=epc3.lower())
	assert c["ada"] and c["kendaraan"]["id"] == k3 and epc3 not in frappe.as_json(c), c
	assert cari(jaga, epc=epc2) == {"ada": False}, "a tag with a TID answered its EPC alone"
	assert cari(jaga, tid=hx(), epc=epc3) == {"ada": False}
	assert cari(jaga, tid=tid2, epc=epc3) == {"ada": False}, "another truck's TID with an EPC-only tag's EPC"
	assert cari(jaga, epc=hx()) == {"ada": False}
	c = cari(jaga, plate="zz-77-msa")
	assert c["ada"] and c["mor"] == m1 and c["mor_sendiri"] is False, c
	assert cari(jaga, plate="ZZ 0000 XX") == {"ada": False}
	# another SPBE's gate-made truck in this MOR: never found, never tagged, never pulled, until the MOR edits it
	asing = frappe.get_doc(
		{
			"doctype": DT["kendaraan"], "spbe": "CEK-M1", "mor": m3, "plate_display": "ZZ 4242 GT", "plate_key": "ZZ4242GT",
			"type": "SKID_TANK", "status": "ACTIVE", "company_id": pt, "seq": 1,
		}
	).insert(ignore_permissions=True, set_name=str(uuid.uuid4()))
	assert cari(jaga, plate="ZZ 4242 GT") == {"ada": False}
	assert daftar_tag(jaga, asing.name, hx(), hx()) == {"hasil": "tolak", "alasan": "kendaraan-tidak-ada"}
	assert asing.name not in {x["id"] for x in tarik(jaga, "", TARIK_MAKS)["kendaraan"]}
	# nor through its tag (leak hunt 2026-12-19): a TID-less tag on it, bound by that SPBE's own PC
	epc_asing = hx()
	t_asing = frappe.get_doc(
		{
			"doctype": DT["tag"], "mor": m3, "vehicle_id": asing.name, "plate": "ZZ 4242 GT", "epc": epc_asing, "status": "ACTIVE",
			"didaftar_pada": now_datetime(), "didaftar_oleh": "cek", "perangkat": "cek",
		}
	)
	t_asing.flags.bpt_master = True
	t_asing.insert(ignore_permissions=True, set_name=str(uuid.uuid7()))
	assert cari(jaga, epc=epc_asing) == {"ada": False}, "another SPBE's gate-made truck answered through its tag"
	assert t_asing.name not in tag_ditarik(jaga), "another SPBE's truck's tag was pulled"
	_uji_berbagi(jaga, m3, asing.name, epc_asing, hx, (pemilik, operator), mor)
	sebagai(mor, simpan_kendaraan, m3, "ZZ 4242 GT", "SKID_TANK", pt, name=asing.name)
	assert frappe.db.get_value(DT["kendaraan"], asing.name, "spbe") is None, "a MOR edit takes the row over"
	assert cari(jaga, plate="ZZ 4242 GT")["ada"] is True
	assert cari(jaga, epc=epc_asing)["ada"] is True, "the taken-over truck's tag answers"
	assert t_asing.name in tag_ditarik(jaga), "the taken-over truck's tag is pulled"
	for salah in (dict(tid=tid2), dict(), dict(plate="---"), dict(plate=5), dict(tid="XYZ", epc=epc2), dict(epc="XYZ")):
		ditolak(adm, cari, jaga, **salah)

	# lepas_tag: the MOR (or System Manager) retires an active tag with a reason; the row stays
	ditolak(mor, lepas_tag, t2["id"], "BROKEN", "hilang di jalan tol")
	ditolak(mor, lepas_tag, t2["id"], "LOST", "abc")
	ditolak(mor, lepas_tag, t_m1, "LOST", "hilang di jalan tol", jenis=tolak)
	ditolak(mor, lepas_tag, str(uuid.uuid4()), "LOST", "hilang di jalan tol", jenis=tolak)
	for u in (pert, pemilik, operator):
		ditolak(u, lepas_tag, t2["id"], "LOST", "hilang di jalan tol", jenis=tolak)
	sebagai(mor, lepas_tag, t2["id"], "LOST", "hilang di jalan tol")
	assert frappe.db.get_value(DT["tag"], t2["id"], ["status", "alasan_pensiun"]) == ("LOST", "hilang di jalan tol")
	assert frappe.db.get_value(DT["tag"], t2["id"], "pensiun_pada")
	assert "sudah tidak aktif" in ditolak(mor, lepas_tag, t2["id"], "REPLACED", "diganti tag baru")
	t3 = daftar_tag(jaga, k, hx(), hx(), sisi="KENEK")["id"]  # a new one after the loss, on the side it freed
	sebagai(adm, lepas_tag, t_m1, "REPLACED", "diganti tag baru")  # System Manager: any MOR
	# riwayat_tag: newest first, every tag, never the EPC; by the reader's MORs
	r = sebagai(mor, riwayat_tag, k)
	assert [x.name for x in r] == [t3, t5["id"], t2["id"], t1["id"]] and all("epc" not in x for x in r), r
	assert [x.sisi or None for x in r] == ["KENEK", None, "KENEK", "SOPIR"], r
	ditolak(mor, riwayat_tag, k_m1, jenis=tolak)
	ditolak(mor, riwayat_tag, str(uuid.uuid4()), jenis=tolak)
	assert len(sebagai(pert, riwayat_tag, k_m1)) == 1
	# a plate edit follows on its tags (crews hold no truck since 2026-12-17)
	sebagai(mor, simpan_kendaraan, m3, "ZZ 9111 UJ", "SKID_TANK", pt, status="BLOCKED", name=k)
	assert frappe.db.get_value(DT["tag"], t1["id"], "plate") == "ZZ 9111 UJ"
	assert frappe.db.get_value(DT["kendaraan"], k, "status") == "BLOCKED"

	# Face ID per crew (2026-12-31): the MOR and Pertamina over every gate, an SPBE role its own gate's word only
	cnr_kode = frappe.db.get_value("SPBE", {"plant_floor": cnr["pf"]})
	kini = str(now_datetime())
	for x, isi in ((w, {"LAIN": {"ada": True, "pada": kini}}), (w2, {cnr_kode: {"ada": False, "pada": kini}, "LAIN": {"ada": False, "pada": kini}})):
		frappe.db.set_value(DT["awak"], x, "wajah_di", frappe.as_json(isi), update_modified=False)
	for u, harap in ((mor, ["ada", "belum", None]), (pert, ["ada", "belum", None]), (operator, [None, "belum", None])):
		awak = {x.name: x for x in sebagai(u, daftar, m3)["awak"]}
		assert [awak[x]["wajah"] for x in (w, w2, w3)] == harap, (u, [awak[x]["wajah"] for x in (w, w2, w3)])
		assert all("wajah_di" not in x for x in awak.values()), "the gates' codes reached the page"

	# readers: Pertamina, CNR's owner and operator list MOR 3 but write nothing
	for u in (pert, pemilik, operator):
		d = sebagai(u, daftar, m3)
		assert d["mor"] == m3 and not d["bisa_ubah"] and pt in {x.name for x in d["perusahaan"]}, (u, d["mor"], d["bisa_ubah"])
		assert {x.name for x in d["kendaraan"]} >= {k, k2} and {x.name for x in d["awak"]} >= {w, w2, w3}, u
		tid5, tid3 = (frappe.db.get_value(DT["tag"], t, "tid") for t in (t5["id"], t3))
		dua = f"Sisi belum diisi: {tid5}, Sisi Kenek: {tid3}"  # oldest first
		assert next(x for x in d["kendaraan"] if x.name == k)["tag_aktif"] == dua, u
		assert next(x for x in d["kendaraan"] if x.name == k3)["tag_aktif"] == "Sisi belum diisi: Tanpa TID, Sisi belum diisi: Tanpa TID", u
		assert len(sebagai(u, riwayat_tag, k)) == 4, u
		ditolak(u, simpan_perusahaan, m3, "PT X", "UJM-9", "AGENT", jenis=tolak)
		ditolak(u, simpan_perusahaan, m3, "PT X", "UJM-9", "AGENT", name=pt, jenis=tolak)
		ditolak(u, simpan_kendaraan, m3, "ZZ 9 Z", "SKID_TANK", pt, jenis=tolak)
		ditolak(u, simpan_awak, m3, "Dodi Uji", "AMT", pt, jenis=tolak)
	for u in (pemilik, operator):  # an SPBE's owner and operator: their SPBEs' MORs only
		assert sebagai(u, daftar)["mor_pilihan"] == [m3] and sebagai(u, daftar, m1)["mor"] is None, u
		ditolak(u, riwayat_tag, k_m1, jenis=tolak)
	assert sebagai(pert, daftar, m1)["mor"] == m1 and sebagai(pert, daftar)["mor_pilihan"] == list(MORS)
	# mor3: its own MOR, writable; another MOR listed as nothing
	d = sebagai(mor, daftar)
	assert d["mor"] == m3 and d["bisa_ubah"] and d["mor_pilihan"] == [m3], d["mor_pilihan"]
	# "Dari tablet" (design 2026-12-22): a gate-made row is marked, a MOR-made one not, the maker's code never sent
	baris = [x for j in ("perusahaan", "kendaraan", "awak") for x in d[j]]
	assert all("spbe" not in x for x in baris), "the maker SPBE reached the page"
	assert next(x for x in d["kendaraan"] if x.name == k)["dari_tablet"] is False
	assert {j for j in ("perusahaan", "kendaraan", "awak") if any(x["dari_tablet"] for x in d[j])} == {"perusahaan", "kendaraan", "awak"}
	assert sebagai(mor, daftar, m1) == {"mor": None, "mor_pilihan": [m3], "perusahaan": [], "kendaraan": [], "awak": [], "bisa_ubah": False}
	assert sebagai(adm, daftar, m1)["bisa_ubah"], "System Manager writes any MOR"
	# a MOR user given Pertamina by hand reads every MOR but writes only its own (leak hunt 2026-12-16)
	frappe.get_doc({"doctype": "Has Role", "parent": mor, "parenttype": "User", "parentfield": "roles", "role": peran.PERTAMINA}).db_insert()
	frappe.clear_cache(user=mor)
	d = sebagai(mor, daftar, m1)
	assert d["mor"] == m1 and not d["bisa_ubah"] and d["mor_pilihan"] == list(MORS), d["mor_pilihan"]
	ditolak(mor, simpan_perusahaan, m1, "PT X", "UJM-9", "AGENT", jenis=tolak)
	ditolak(mor, simpan_kendaraan, m3, "ZZ 9101 UJ", "OWNER", pt_m1, name=k_m1, jenis=tolak)
	assert sebagai(mor, daftar, m3)["bisa_ubah"]
	pt3 = sebagai(mor, simpan_perusahaan, m3, "PT Uji Tiga", "UJM-3", "AGENT")["name"]
	frappe.db.delete("Has Role", {"parent": mor, "role": peran.PERTAMINA})
	frappe.clear_cache(user=mor)
	# the read-only copy refuses every write, and says so in `daftar`
	with replikasi.konfig_uji(bpt_mode="salinan"):
		assert not sebagai(mor, daftar)["bisa_ubah"]
		ditolak(mor, simpan_perusahaan, m3, "PT X", "UJM-9", "AGENT", jenis=tolak)
		ditolak(mor, simpan_kendaraan, m3, "ZZ 9 Z", "SKID_TANK", pt, jenis=tolak)
		ditolak(mor, simpan_awak, m3, "Dodi Uji", "AMT", pt, jenis=tolak)
		ditolak(mor, lepas_tag, t3, "LOST", "hilang di jalan tol", jenis=tolak)
		ditolak(adm, simpan_perusahaan, m1, "PT X", "UJM-9", "AGENT", jenis=tolak)
	# Setelan Akses `dokumen_spbe` off for Pertamina MOR: nothing, not even the list
	baris = akses.baris()
	akses._tulis({**baris, peran.PERTAMINA_MOR: baris[peran.PERTAMINA_MOR] - {"dokumen_spbe"}})
	try:
		ditolak(mor, daftar, jenis=tolak)
		ditolak(mor, riwayat_tag, k, jenis=tolak)
		ditolak(mor, simpan_perusahaan, m3, "PT X", "UJM-9", "AGENT", jenis=tolak)
		ditolak(mor, lepas_tag, t3, "LOST", "hilang di jalan tol", jenis=tolak)
	finally:
		akses.lupa()
	milik = {
		*(("perusahaan", n) for n in (pt, pt2, pt3)), *(("kendaraan", n) for n in (k, k2, k3)), *(("awak", n) for n in (w, w2, w3)),
		*(("tag", n) for n in (t1["id"], t2["id"], t3, t4["id"], t5["id"], t6["id"])),
	}
	lain = {("perusahaan", pt_m1), ("kendaraan", k_m1), ("kendaraan", k_m1b), ("tag", t_m1)}
	_uji_tarik(jaga, jaga_m1, milik, lain)
	# a plate corrected, then given to a new truck: the corrected truck is sent first, or the gate hands its tag to the
	# new one (audit 2027-01-02, A2-1)
	ka = sebagai(adm, simpan_kendaraan, m3, "ZZ 9120 UJ", "OWNER", pt)["name"]
	sebagai(adm, simpan_kendaraan, m3, "ZZ 9121 UJ", "OWNER", pt, name=ka)
	kc = sebagai(adm, simpan_kendaraan, m3, "ZZ 9120 UJ", "OWNER", pt)["name"]
	urut, kursor, lanjut = [], "", True
	while lanjut:
		h = tarik(jaga, kursor)
		urut += [x["id"] for x in h["kendaraan"]]
		kursor, lanjut = h["kursor"], h["ada_lagi"]
	assert urut.index(ka) < urut.index(kc), "trucks are sent newest first"
	_uji_admin(a, cnr, pt, k, t3, sebagai, ditolak)


ADMIN_UJI = "cek-admin-spbe@contoh.invalid"


def _uji_admin(a: str, cnr: dict, pt_mor: str, k_mor: str, tag: str, sebagai, ditolak) -> None:
	"""Admin SPBE (Abel 2026-12-22) at CNR's gate `a`: it creates rows stamped with its gate, edits only those, and is
	refused MOR-made rows, another gate's rows, another MOR and tags. Inside `_uji`'s rollback."""
	m3, tolak = "MOR 3", frappe.PermissionError
	assert not frappe.db.exists("User", ADMIN_UJI), f"{ADMIN_UJI} exists: delete the leftover test user"
	frappe.get_doc({
		"doctype": "User", "email": ADMIN_UJI, "first_name": "Cek Admin SPBE", "user_type": "System User",
		"send_welcome_email": 0, "roles": [{"role": peran.ADMIN_SPBE}],
	}).insert(ignore_permissions=True)  # fmt: skip
	peran.atur(ADMIN_UJI, frappe.db.get_value("Plant Floor", cnr["pf"], "company"), cnr["pf"])
	akses.lupa()
	adm = ADMIN_UJI
	assert peran.gerbang_admin(adm) == [a], f"Admin SPBE's gate: {peran.gerbang_admin(adm)}, want [{a}] (peran.atur)"
	assert peran.MAX not in frappe.get_roles(adm), "Admin SPBE got Paket Max (peran.PERAN_PAKET)"
	assert "cctv" not in akses.BAWAAN[peran.ADMIN_SPBE], "Admin SPBE's cctv is off by default (Abel 2026-12-31)"
	assert akses.boleh("dokumen_spbe", adm), "Admin SPBE has no dokumen_spbe: run bench migrate (patch akses_admin_spbe)"
	lain = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-M3C", "nama_spbe": "SPBE Uji M3 C", "mor": m3})
	lain.flags.tanpa_lokasi = True
	lain.insert(ignore_permissions=True)
	kini = now_datetime()
	asing = frappe.get_doc({
		"doctype": DT["perusahaan"], "mor": m3, "spbe": "CEK-M3C", "nama": "PT Gerbang Lain", "code": "UJA-9", "kind": "AGENT",
		"status": "ACTIVE", "seq": 0, "created_at": kini, "updated_at": kini,
	})  # fmt: skip
	asing.flags.bpt_master = True
	asing.insert(ignore_permissions=True, set_name=str(uuid.uuid7()))
	# creates: stamped with its gate and MOR; a MOR-made company may carry its vehicle, another gate's unshared one not
	frappe.db.set_value("SPBE", a, "daftar_tablet", 0)
	pt = sebagai(adm, simpan_perusahaan, m3, "PT Admin Uji", "UJA-1", "AGENT")["name"]
	assert frappe.db.get_value(DT["perusahaan"], pt, ["mor", "spbe", "dibagi_mor"]) == (m3, a, 0), "Admin SPBE's row not its gate's"
	kd = sebagai(adm, simpan_kendaraan, m3, "ZZ 7101 AD", "AGENT_TRUCK", pt)["name"]
	sebagai(adm, simpan_kendaraan, m3, "ZZ 7102 AD", "AGENT_TRUCK", pt_mor)
	assert "tidak ada di MOR ini" in ditolak(adm, simpan_kendaraan, m3, "ZZ 7103 AD", "AGENT_TRUCK", asing.name)
	w = sebagai(adm, simpan_awak, m3, "Dedi Uji", "DRIVER", pt)["name"]
	# edits: its own rows keep its gate; MOR-made, another gate's and missing rows the same refusal
	sebagai(adm, simpan_kendaraan, m3, "ZZ 7101 AD", "AGENT_TRUCK", pt, status="BLOCKED", name=kd)
	assert frappe.db.get_value(DT["kendaraan"], kd, ["spbe", "status"]) == (a, "BLOCKED"), "an Admin SPBE edit lost its gate"
	ditolak(adm, simpan_perusahaan, m3, "PT X", "UJA-8", "AGENT", name=pt_mor, jenis=tolak)
	ditolak(adm, simpan_kendaraan, m3, "ZZ 1", "OWNER", pt, name=k_mor, jenis=tolak)
	ditolak(adm, simpan_perusahaan, m3, "PT X", "UJA-8", "AGENT", name=asing.name, jenis=tolak)
	ditolak(adm, simpan_awak, m3, "X", "DRIVER", pt, name=str(uuid.uuid4()), jenis=tolak)
	ditolak(adm, simpan_perusahaan, "MOR 1", "PT X", "UJA-8", "AGENT", jenis=tolak)
	ditolak(adm, lepas_tag, tag, "LOST", "hilang di jalan tol", jenis=tolak)
	# with the gate's "Daftar dari tablet" on, a new row is shared for good, like a tablet's
	frappe.db.set_value("SPBE", a, "daftar_tablet", 1)
	w2 = sebagai(adm, simpan_awak, m3, "Eko Uji", "DRIVER", pt)["name"]
	assert frappe.db.get_value(DT["awak"], w2, "dibagi_mor") == 1, "an Admin SPBE row was not shared (tandai_dibagi)"
	frappe.db.set_value("SPBE", a, "daftar_tablet", 0)
	# the page: create yes, tags no, per row only its own
	d = sebagai(adm, daftar, m3)
	assert d["bisa_ubah"] and not d["bisa_tag"], (d["bisa_ubah"], d["bisa_tag"])
	ubah = {x.name: x["bisa_ubah"] for j in ("perusahaan", "kendaraan", "awak") for x in d[j]}
	assert ubah.get(pt) and ubah.get(kd) and ubah.get(w) and not ubah.get(pt_mor) and not ubah.get(k_mor), ubah
	assert asing.name not in ubah or not ubah[asing.name], "another gate's row editable for an Admin SPBE"
	tablet = {x.name: x["dari_tablet"] for j in ("perusahaan", "kendaraan", "awak") for x in d[j]}
	assert not (tablet[pt] or tablet[kd] or tablet[w]), "an Admin SPBE's own row says Dari tablet"
	# `serahkan`: a wrong `yakin` refused, a dry run writes nothing, then the MOR's rows are this gate's to edit and stay
	# shared; another gate's keep theirs
	frappe.set_user("Administrator")
	milik = lambda dt, n: frappe.db.get_value(DT[dt], n, ["spbe", "dibagi_mor"])  # noqa: E731
	for salah in (dict(kode=a, yakin="X"), dict(kode="TIDAK-ADA"), dict(kode=["in", [a]])):
		ditolak("Administrator", serahkan, **salah)
	rencana = serahkan(a)
	assert "PT Admin Uji" not in rencana["perusahaan"] and rencana["perusahaan"] and not rencana["ditulis"], rencana
	assert not milik("perusahaan", pt_mor)[0], "a dry run wrote"
	assert serahkan(a, a)["perusahaan"] == rencana["perusahaan"]
	assert milik("perusahaan", pt_mor) == milik("kendaraan", k_mor) == (a, 1), (milik("perusahaan", pt_mor), milik("kendaraan", k_mor))
	assert milik("perusahaan", asing.name) == ("CEK-M3C", 0), "another gate's row was handed over"
	assert not serahkan(a)["perusahaan"], "a rerun still finds rows"
	d = sebagai(adm, daftar, m3)
	assert next(x for x in d["perusahaan"] if x.name == pt_mor)["bisa_ubah"], "the Admin SPBE cannot edit a handed-over row"


def _uji_paket(m3, m1, mor, pert, pt, pt_m1, sebagai, ditolak):
	"""`simpan_paket` (the Tambah Data wizard, inside `_check`'s rollback): a full package saves with the single saves'
	labels, a bad row anywhere rolls the whole package back (its new company too) and names the row, a refused user
	and another MOR write nothing, the limits."""
	tolak = frappe.PermissionError

	def jumlah() -> dict:
		return {j: frappe.db.count(DT[j]) for j in ("perusahaan", "kendaraan", "awak")}

	baru = {"nama": "PT Paket Uji", "code": "UJP-1", "kind": "AGENT"}
	ks = [{"plate": " zz 9201 up", "type": "AGENT_TRUCK", "capacity_cylinders": "560"}, {"plate": "ZZ 9202 UP", "type": "SKID_TANK"}]
	ws = [{"nama": "Dedi Paket", "role": "DRIVER"}, {"nama": "Eko Paket", "role": "AMT"}]
	# a full package: one company, two trucks, two crews, as JSON strings like the page sends
	r = sebagai(mor, simpan_paket, m3, frappe.as_json(baru), frappe.as_json(ks), frappe.as_json(ws))
	p = frappe.db.get_value(DT["perusahaan"], r["perusahaan"], ["mor", "code", "kind", "status", "spbe"], as_dict=True)
	assert (p.mor, p.code, p.kind, p.status, p.spbe) == (m3, "UJP-1", "AGENT", "ACTIVE", None), p
	assert len(r["kendaraan"]) == 2 and len(r["awak"]) == 2, r
	k = frappe.db.get_value(DT["kendaraan"], r["kendaraan"][0], ["plate_display", "company_id", "company_code", "capacity_cylinders", "status"])
	assert k == ("ZZ 9201 UP", r["perusahaan"], "UJP-1", 560, "ACTIVE"), k
	assert frappe.db.get_value(DT["awak"], r["awak"][1], ["nama", "role", "company_id", "company_name"]) == (
		"Eko Paket", "AMT", r["perusahaan"], "PT Paket Uji"
	)
	# an existing company plus one truck, no crew
	r2 = sebagai(mor, simpan_paket, m3, {"name": pt}, [{"plate": "ZZ 9203 UP", "type": "OWNER"}])
	assert r2["perusahaan"] == pt and frappe.db.get_value(DT["kendaraan"], r2["kendaraan"][0], "company_id") == pt, r2
	assert r2["awak"] == []
	# all or nothing: a bad row after good ones leaves no row, the new company included, and names the row
	n = jumlah()
	salah = (
		(dict(kendaraan=[ks[0] | {"plate": "ZZ 9301 UP"}, {"plate": "ZZ 9201 UP", "type": "SKID_TANK"}]), "Kendaraan baris 2: Plat ZZ 9201 UP sudah terdaftar"),
		(dict(kendaraan=[{"plate": "ZZ 9302 UP", "type": "TRUK"}]), "Kendaraan baris 1: Jenis kendaraan tidak dikenal"),
		(dict(kendaraan=[{"plate": "ZZ 9303 UP", "type": "OWNER"}, {"plate": "zz-9303-up", "type": "OWNER"}]), "Kendaraan baris 2: plat ZZ-9303-UP sudah ada di baris 1"),
		(dict(kendaraan=[{"plate": "ZZ 9304 UP", "type": "OWNER", "capacity_kg": "-1"}]), "Kendaraan baris 1: Kapasitas (kg)"),
		(dict(awak=[ws[0], {"nama": "Fajar", "role": "SOPIR"}]), "AMT baris 2: Peran tidak dikenal"),
		(dict(awak=[{"nama": "<b>", "role": "AMT"}]), "AMT baris 1:"),
		(dict(perusahaan={"nama": "PT Lain", "code": "UJP-1", "kind": "AGENT"}), "Perusahaan: Kode UJP-1 sudah dipakai"),
		(dict(perusahaan={"nama": "PT Lain", "code": "a b", "kind": "AGENT"}), "Perusahaan: Kode perusahaan"),
		(dict(perusahaan={"name": pt_m1}), "Perusahaan: Perusahaan tidak ada di MOR ini"),
		(dict(perusahaan={"name": pt}, kendaraan=[], awak=[]), "minimal satu"),
		(dict(kendaraan="bukan daftar"), "Data kendaraan tidak valid"),
		(dict(kendaraan=[{"plate": f"ZZ {i} UP", "type": "OWNER"} for i in range(BATAS_PAKET + 1)]), f"Paling banyak {BATAS_PAKET}"),
		(dict(awak=[{"nama": f"Awak {i}", "role": "AMT"} for i in range(BATAS_PAKET + 1)]), f"Paling banyak {BATAS_PAKET}"),
	)
	for ubah, teks in salah:
		x = {"mor": m3, "perusahaan": {"nama": "PT Paket Gagal", "code": "UJP-9", "kind": "TRANSPORTER"}, "kendaraan": ks[:1], "awak": [], **ubah}
		if "kendaraan" not in ubah:
			x["kendaraan"] = [{"plate": "ZZ 9399 UP", "type": "OWNER"}]
		pesan = ditolak(mor, simpan_paket, **x)
		assert teks in pesan, (teks, pesan)
		assert jumlah() == n, f"{teks}: rows were written ({n} -> {jumlah()})"
		assert not frappe.db.exists(DT["perusahaan"], {"code": "UJP-9"}), f"{teks}: the new company stayed"
	# 50 of each is the limit, not a refusal
	r3 = sebagai(mor, simpan_paket, m3, {"name": pt}, [{"plate": f"ZZ {i} PK", "type": "OWNER"} for i in range(BATAS_PAKET)])
	assert len(r3["kendaraan"]) == BATAS_PAKET
	# who may not write: Pertamina, mor3 in another MOR; nothing written
	n = jumlah()
	ditolak(pert, simpan_paket, m3, baru | {"code": "UJP-8"}, ks[:1], jenis=tolak)
	ditolak(mor, simpan_paket, m1, baru | {"code": "UJP-8"}, [], jenis=tolak)
	ditolak(mor, simpan_paket, "MOR 99", baru | {"code": "UJP-8"}, [], jenis=tolak)
	with replikasi.konfig_uji(bpt_mode="salinan"):
		ditolak(mor, simpan_paket, m3, baru | {"code": "UJP-8"}, [{"plate": "ZZ 9398 UP", "type": "OWNER"}], jenis=tolak)
	assert jumlah() == n, "a refused package wrote rows"


def _uji_berbagi(jaga, m3, asing: str, epc_asing: str, hx, spbe_peran=(), mor_user=None):
	"""C1 and C4 (design 2026-12-22, inside `_check`'s rollback): `tarik`'s `setelan` is the caller's own switch;
	another gate's companies, trucks, tags and crews reach this PC (tarik, cari, daftar_tag) only while that gate's
	"Daftar dari tablet" is on or once shared (`dibagi_mor`: a later LOST tag or BLOCKED truck still reaches them after
	the switch goes off, Abel 2026-12-22), never a row made after it went off, and never from another MOR's gate;
	`segarkan` makes them pass an old cursor."""

	def semua(j) -> set:
		kursor, hasil = "", set()
		while True:
			h = tarik(j, kursor)
			hasil |= {(jenis, x["id"]) for jenis in DT for x in h[jenis]}
			if not h["ada_lagi"]:
				return hasil
			kursor = h["kursor"]

	def awak_terlihat(user, w) -> bool:
		"""Whether `user` sees crew `w` on Master SPBE's page, through the list condition and through has_permission."""
		frappe.set_user(user)
		try:
			halaman = w in {x.name for x in daftar(m3)["awak"]}
		finally:
			frappe.set_user("Administrator")
		syarat = peran.kondisi_data_spbe(user, "Awak SPBE") or "1=1"
		daftar_sql = w in set(frappe.db.sql_list(f"select name from `tabAwak SPBE` where {syarat}"))
		izin = peran.boleh_spbe(frappe.get_doc(DT["awak"], w), user=user)
		assert halaman == daftar_sql == izin, (user, w, halaman, daftar_sql, izin)
		return halaman

	def nyala(kode: str, aktif: int) -> None:
		d = frappe.get_doc("SPBE", kode)
		d.daftar_tablet = aktif
		d.save(ignore_permissions=True)

	assert tarik(jaga, "", 1)["setelan"] == {"daftar_tablet": False}
	# another MOR's gate switched on: its row (stamped MOR 3 here) still never reaches a MOR 3 PC
	nyala("CEK-M1", 1)
	assert tarik(frappe._dict(jaga, spbe="CEK-M1"), "", 1)["setelan"] == {"daftar_tablet": True}
	assert cari(jaga, plate="ZZ 4242 GT") == {"ada": False} and cari(jaga, epc=epc_asing) == {"ada": False}
	assert ("kendaraan", asing) not in semua(jaga), "another MOR's gate shared a truck"
	assert daftar_tag(jaga, asing, hx(), hx()) == {"hasil": "tolak", "alasan": "kendaraan-tidak-ada"}
	nyala("CEK-M1", 0)
	# a gate of the same MOR: its own rows, and its own tag through its own PC
	b = frappe.get_doc({"doctype": "SPBE", "kode": "CEK-M3B", "nama_spbe": "SPBE Uji M3B", "mor": m3})
	b.flags.tanpa_lokasi = True
	b.insert(ignore_permissions=True)
	jb = frappe._dict(id="cek", user="cek", spbe="CEK-M3B", perangkat="cek")
	umum = {"spbe": "CEK-M3B", "mor": m3, "seq": 1}
	pt_b = frappe.get_doc(
		{"doctype": DT["perusahaan"], **umum, "code": "UJB-9", "nama": "PT Gate Lain", "kind": "AGENT", "status": "ACTIVE"}
	).insert(ignore_permissions=True, set_name=str(uuid.uuid4())).name
	k_b = frappe.get_doc(
		{
			"doctype": DT["kendaraan"], **umum, "plate_display": "ZZ 5151 GB", "plate_key": "ZZ5151GB", "type": "AGENT_TRUCK",
			"status": "ACTIVE", "company_id": pt_b,
		}
	).insert(ignore_permissions=True, set_name=str(uuid.uuid4())).name
	w_b = frappe.get_doc(
		{"doctype": DT["awak"], **umum, "nama": "Awak Gate", "role": "DRIVER", "company_id": pt_b, "status": "ACTIVE"}
	).insert(ignore_permissions=True, set_name=str(uuid.uuid4())).name
	epc_b = hx()
	t_b = daftar_tag(jb, k_b, None, epc_b)
	assert t_b["hasil"] == "baru", t_b
	milik_b = {("perusahaan", pt_b), ("kendaraan", k_b), ("awak", w_b), ("tag", t_b["id"])}
	assert milik_b <= semua(jb), "a gate misses its own rows"
	# off (the default): unknown to this PC
	assert not milik_b & semua(jaga), "another gate's rows were pulled with its switch off"
	assert cari(jaga, plate="zz 5151 gb") == {"ada": False} and cari(jaga, epc=epc_b) == {"ada": False}
	assert daftar_tag(jaga, k_b, hx(), hx()) == {"hasil": "tolak", "alasan": "kendaraan-tidak-ada"}
	# the page too (leak hunt 2026-12-22): another gate's unshared crew name stays off its MOR's SPBE roles; the MOR sees it
	for u in spbe_peran:
		assert not awak_terlihat(u, w_b), f"{u} saw another gate's unshared crew"
	if mor_user:
		assert awak_terlihat(mor_user, w_b), "the MOR lost a gate-made crew"
	# on: pulled, found, its tagged truck takes a second tag and a third is tag-ada (it is known now); segarkan moves them past an old cursor
	sebelum = now_datetime()
	kursor = f"{sebelum.isoformat(sep='T')}|awak|00000000-0000-0000-0000-000000000000"
	nyala("CEK-M3B", 1)
	assert tarik(jb, "", 1)["setelan"] == {"daftar_tablet": True} and tarik(jaga, "", 1)["setelan"] == {"daftar_tablet": False}
	assert not milik_b & {(j, x["id"]) for h in [tarik(jaga, kursor)] for j in DT for x in h[j]}, "rows moved before segarkan"
	segarkan("CEK-M3B")
	h = tarik(jaga, kursor)
	assert milik_b <= {(j, x["id"]) for j in DT for x in h[j]}, "segarkan did not move the shared rows past the old cursor"
	assert milik_b <= semua(jaga), "a shared gate's rows were not pulled"
	c = cari(jaga, plate="ZZ 5151 GB")
	assert c["ada"] and c["kendaraan"]["id"] == k_b and c["mor_sendiri"], c
	assert cari(jaga, epc=epc_b)["ada"] is True
	assert daftar_tag(jaga, k_b, hx(), hx())["hasil"] == "baru", "a shared truck takes its second tag here"
	assert daftar_tag(jaga, k_b, hx(), hx()) == {"hasil": "tolak", "alasan": "tag-ada"}
	for u in spbe_peran:
		assert awak_terlihat(u, w_b), f"{u} misses a shared gate's crew"
	# a row the gate saves while on is marked shared before its save (spbe._tulis calls this)
	pt_on = frappe.get_doc({"doctype": DT["perusahaan"], **umum, "code": "UJB-8", "nama": "PT Saat Nyala", "kind": "AGENT", "status": "ACTIVE"})
	tandai_dibagi(pt_on)
	pt_on = pt_on.insert(ignore_permissions=True, set_name=str(uuid.uuid4())).name
	assert frappe.db.get_value(DT["perusahaan"], pt_on, "dibagi_mor") == 1
	# off again (Abel 2026-12-22): what was shared keeps reaching the MOR's PCs, so a later LOST tag or a blocked
	# truck reaches the gates that hold it; a row made after switching off stays the gate's own
	nyala("CEK-M3B", 0)
	assert milik_b | {("perusahaan", pt_on)} <= semua(jaga), "a once-shared row stopped reaching the MOR's PCs"
	kursor = f"{now_datetime().isoformat(sep='T')}|awak|00000000-0000-0000-0000-000000000000"
	frappe.db.set_value("Tag RFID SPBE", t_b["id"], {"status": "LOST", "modified": now_datetime() + timedelta(seconds=1)})
	kb = frappe.get_doc(DT["kendaraan"], k_b)
	kb.status = "BLOCKED"
	tandai_dibagi(kb)  # off: changes nothing, the mark stays
	kb.save(ignore_permissions=True)
	h = tarik(jaga, kursor)
	baru = {(j, x["id"]): x for j in DT for x in h[j]}
	assert baru[("tag", t_b["id"])]["status"] == "LOST" and baru[("kendaraan", k_b)]["status"] == "BLOCKED", sorted(baru)
	assert frappe.db.get_value(DT["kendaraan"], k_b, "dibagi_mor") == 1, "the mark was cleared"
	c = cari(jaga, plate="ZZ 5151 GB")
	assert c["ada"] and c["kendaraan"]["status"] == "BLOCKED", c
	k_baru = frappe.get_doc(
		{
			"doctype": DT["kendaraan"], **umum, "plate_display": "ZZ 6161 GB", "plate_key": "ZZ6161GB", "type": "AGENT_TRUCK",
			"status": "ACTIVE", "company_id": pt_b,
		}
	)
	tandai_dibagi(k_baru)
	k_baru = k_baru.insert(ignore_permissions=True, set_name=str(uuid.uuid4())).name
	assert ("kendaraan", k_baru) not in semua(jaga) and cari(jaga, plate="ZZ 6161 GB") == {"ada": False}
	assert daftar_tag(jaga, k_baru, hx(), hx()) == {"hasil": "tolak", "alasan": "kendaraan-tidak-ada"}
	assert ("kendaraan", k_baru) in semua(jb), "the gate lost its own new truck"
	# another MOR's PC never sees them, shared or not
	jm1 = frappe._dict(jaga, spbe="CEK-M1")
	assert not (milik_b | {("kendaraan", k_baru)}) & semua(jm1), "a shared row crossed into another MOR"
	assert cari(jm1, plate="ZZ 5151 GB") == {"ada": False}


def _uji_tarik(jaga, jaga_m1, milik: set, lain: set):
	"""`tarik` (inside `_check`'s rollback): fresh rows sent with the cursor stopped before them, one (modified, jenis, name) cursor over the four
	kinds with ties, the PC's MOR only, the wire shape, refused parameters. `milik`: the check's MOR 3 rows as (jenis,
	name), `lain` its MOR 1 rows."""
	from datetime import datetime

	def semua(j, kursor="", batas=TARIK_MAKS):
		hasil = []
		while True:
			h = tarik(j, kursor, batas)
			assert h["mor"] == frappe.db.get_value("SPBE", j.spbe, "mor"), h["mor"]
			hasil += [(jenis, x["id"]) for jenis in DT for x in h[jenis]]
			if not h["ada_lagi"]:
				return hasil
			assert h["kursor"] != kursor, "the cursor did not move"
			kursor = h["kursor"]

	def ids(h) -> set:
		return {(jenis, x["id"]) for jenis in DT for x in h[jenis]}

	# fresh rows are sent at once, on the last page (ada_lagi false), but the cursor stops before them
	h = {"ada_lagi": True, "kursor": ""}
	while h["ada_lagi"]:
		h = tarik(jaga, h["kursor"])
	assert milik <= ids(h), "a row younger than SETTLE was held back"
	# the same cursor sends the fresh tail again; a page of only fresh rows, even cut short, says no ada_lagi
	lagi = tarik(jaga, h["kursor"])
	assert lagi["kursor"] == h["kursor"] and lagi["ada_lagi"] is False and milik <= ids(lagi), lagi["kursor"]
	satu = tarik(jaga, h["kursor"], 1)
	assert len(ids(satu)) == 1 and satu["kursor"] == h["kursor"] and satu["ada_lagi"] is False, satu["kursor"]
	tetap = datetime(2020, 1, 1)
	# every check row to one modified time, long past SETTLE (ties on purpose); rolled back
	for jenis in DT:
		nama = tuple(n for j, n in milik | lain if j == jenis)
		frappe.db.sql(f"update `tab{DT[jenis]}` set modified = %s where name in %s", (tetap, nama))
	# from just before that time, one row a page: the check's rows first, in (jenis, name) order across the four kinds
	kursor = f"{datetime(2019, 12, 31, 23, 59, 59, 999999).isoformat(sep='T')}|awak|00000000-0000-0000-0000-000000000000"
	urut = []
	for i in range(len(milik)):
		h = tarik(jaga, kursor, "1")
		assert h["ada_lagi"] or i == len(milik) - 1, "pages ended early"
		urut += [(jenis, x["id"]) for jenis in DT for x in h[jenis]]
		kursor = h["kursor"]
	assert urut == sorted(milik), f"tie order: {urut} != {sorted(milik)}"
	# the whole MOR from the start: each row once, MOR 1's never
	dapat = semua(jaga, "", 7)
	assert len(dapat) == len(set(dapat)) and milik <= set(dapat), "a row lost or sent twice"
	assert not lain & set(dapat), "another MOR's row was sent"
	assert lain <= set(semua(jaga_m1)), "MOR 1's PC misses its rows"
	# the wire: an id, no name or modified, times with a zone, the tag's EPC for the PC's own MOR
	kursor = f"{datetime(2019, 12, 31, 23, 59, 59, 999999).isoformat(sep='T')}|awak|00000000-0000-0000-0000-000000000000"
	h = tarik(jaga, kursor, len(milik))
	assert {(j, x["id"]) for j in DT for x in h[j]} == milik, "one page of the check's rows"
	x = next(t for t in h["tag"] if t["id"] == sorted(n for j, n in milik if j == "tag")[0])
	assert x["epc"] and x["tid"] and "name" not in x and "modified" not in x and x["didaftar_pada"][-6] in "+-", x
	assert all(isinstance(w["consent_at"], str | None) for w in h["awak"]), h["awak"]
	assert set(h) >= {"versi", "mor", "kursor", "ada_lagi", "waktu_server", "setelan", *DT}, set(h)
	for salah in (dict(kursor="x"), dict(kursor="2026-12-17T00:00:00|lain|abc"), dict(kursor=5), dict(batas=0), dict(batas="600"), dict(batas=True), dict(batas="1a")):
		k = {"kursor": "", "batas": 1, **salah}
		try:
			tarik(jaga, k["kursor"], k["batas"])
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"tarik {salah} was not refused")

