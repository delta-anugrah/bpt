"""The "Halo Perta" voices (Abel 2026-12-09): a user records the phrase five times in the Asisten's panel and the
browser keeps listening for it to start the voice conversation (public/js/asisten/halo.js). Each recorded voice is a
Suara Halo row with its own id (the Voice ID), owned by one account: it wakes the Asisten only for that account (Abel
2026-12-09, "akun sendiri"), since the Asisten answers with the signed-in account's access.

Stored are the phrase's features (12 MFCCs per 10 ms of each take) and the threshold, never audio. They are personal
data under the PDP law (a voice's features), so: only the owner reads or deletes its rows through here, System Manager
may delete them in Desk, nothing is replicated, and every method needs what the voice itself needs (`suara._jaga`:
the Asisten, Setelan Akses `suara` per side, not on the copy). The matching runs in the browser; the server only keeps
the rows (about 20 KB each), so it costs the server nothing per listening minute."""

import json
import math

import frappe

DT = "Suara Halo"
TAKE = 5  # takes per voice, as the panel records them
FRAME_MIN, FRAME_MAKS = 10, 250  # a take's frames (10 ms each): halo.potong keeps 25-250
CEP = 12
MAKS_PER_AKUN = 5
AMBANG_MAKS = 0.25  # halo.js AMBANG_MAKS: a looser threshold would let other sentences through


def _jaga() -> str:
	from bpt import suara

	suara._jaga()
	if frappe.session.user == "Guest":
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	return frappe.session.user


def _baris(user: str) -> list[dict]:
	return frappe.get_all(
		DT, filters={"user": user}, fields=["name", "nama_suara", "ambang", "templat", "creation"], order_by="creation asc"
	)


@frappe.whitelist(methods=["GET", "POST"])
def daftar() -> list[dict]:
	"""This account's voices with their features, for its own browser to match against."""
	user = _jaga()
	return [
		{"id": r.name, "nama": r.nama_suara, "ambang": r.ambang, "templat": json.loads(r.templat or "[]")}
		for r in _baris(user)
	]


def _templat(templat) -> list:
	"""Exactly TAKE takes of FRAME_MIN-FRAME_MAKS frames of CEP finite numbers, or a refusal."""
	if isinstance(templat, str):
		if len(templat) > 400_000:
			frappe.throw("Data suara tidak valid.")
		try:
			templat = json.loads(templat)
		except ValueError:
			frappe.throw("Data suara tidak valid.")
	sah = (
		isinstance(templat, list)
		and len(templat) == TAKE
		and all(
			isinstance(t, list)
			and FRAME_MIN <= len(t) <= FRAME_MAKS
			and all(
				isinstance(c, list)
				and len(c) == CEP
				# abs first: math.isfinite on a huge int raised OverflowError (a 500 and an Error Log row each, leak hunt
				# 2026-12-09); abs(nan) < 1000 and abs(inf) < 1000 are False
				and all(isinstance(x, int | float) and not isinstance(x, bool) and abs(x) < 1000 for x in c)
				for c in t
			)
			for t in templat
		)
	)
	if not sah:
		frappe.throw("Data suara tidak valid.")
	return [[[round(float(x), 3) for x in c] for c in t] for t in templat]


def _nama(nama, user: str, wajib: bool = False) -> str:
	"""A voice's name: 1-60 characters without `< > " ' &` and a backtick. Optional when saving (Abel 2026-12-10): empty
	becomes the first free "Suara N" of this account."""
	nama = nama.strip() if isinstance(nama, str) else ""
	if not nama and not wajib:
		ada = set(frappe.get_all(DT, filters={"user": user}, pluck="nama_suara"))
		# no default -> StopIteration, a 500 whose Error Log would hold `templat` (leak hunt 2026-12-10): fall to the refusal
		nama = next((f"Suara {i}" for i in range(1, MAKS_PER_AKUN + 2) if f"Suara {i}" not in ada), "")
	if not nama or len(nama) > 60 or any(ch in nama for ch in "<>\"'&`"):
		frappe.throw("Nama suara 1-60 huruf, tanpa tanda < > \" ' & `.")
	return nama


@frappe.whitelist(methods=["POST"])
def simpan(nama=None, templat=None, ambang=None) -> dict:
	"""A new voice for this account (never another's: the owner is the session's user)."""
	user = _jaga()
	nama = _nama(nama, user)
	try:
		ambang = float(ambang)
	except (TypeError, ValueError, OverflowError):
		frappe.throw("Data suara tidak valid.")
	if not (math.isfinite(ambang) and 0 < ambang <= AMBANG_MAKS):
		frappe.throw("Data suara tidak valid.")
	data = _templat(templat)
	from bpt import suara

	if not suara._batas("halo", 10):  # per user, not per IP (suara._batas)
		frappe.throw("Terlalu banyak pendaftaran suara. Coba lagi satu jam lagi.")
	if frappe.db.count(DT, {"user": user}) >= MAKS_PER_AKUN:
		frappe.throw(f"Satu akun paling banyak {MAKS_PER_AKUN} suara. Hapus satu dulu.")
	frappe.flags.bpt_suara_halo = True
	try:
		doc = frappe.get_doc(
			{"doctype": DT, "nama_suara": nama, "user": user, "ambang": ambang, "templat": json.dumps(data)}
		).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_suara_halo = False
	frappe.logger("bpt.asisten").info({"halo": "simpan", "user": user, "id": doc.name})
	return {"id": doc.name, "nama": nama}


@frappe.whitelist(methods=["POST"])
def ganti_nama(id=None, nama=None) -> dict:
	"""Rename one of this account's voices (the panel's Ganti nama); another account's or a missing one is refused alike."""
	user = _jaga()
	if not isinstance(id, str) or frappe.db.get_value(DT, id, "user") != user:
		frappe.throw("Suara tidak ditemukan.", frappe.PermissionError)
	nama = _nama(nama, user, wajib=True)
	from bpt import suara

	if not suara._batas("halo_nama", 30):
		frappe.throw("Terlalu sering mengganti nama. Coba lagi satu jam lagi.")
	frappe.flags.bpt_suara_halo = True
	try:
		doc = frappe.get_doc(DT, id)
		doc.nama_suara = nama
		doc.save(ignore_permissions=True)
	finally:
		frappe.flags.bpt_suara_halo = False
	frappe.logger("bpt.asisten").info({"halo": "ganti_nama", "user": user, "id": id})
	return {"id": id, "nama": nama}


@frappe.whitelist(methods=["POST"])
def hapus(id=None) -> dict:
	"""Delete one of this account's voices; another account's or a missing one gets the same refusal. Only a signed-in
	account is needed, not the voice's switches: a user whose `suara` was switched off can still erase its own voice
	(PDP erasure; leak hunt 2026-12-09), so `bpt.halo.hapus` is not in peran.METODE_FITUR."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	if not isinstance(id, str) or frappe.db.get_value(DT, id, "user") != user:
		frappe.throw("Suara tidak ditemukan.", frappe.PermissionError)
	frappe.delete_doc(DT, id, ignore_permissions=True, delete_permanently=True)  # no Deleted Document copy of the features
	frappe.logger("bpt.asisten").info({"halo": "hapus", "user": user, "id": id})
	return {"id": id}


def _check():
	"""bench --site bpt.localhost execute bpt.halo._check  (needs seed_demo's users; rolled back)"""
	from bpt import akses, peran

	frappe.flags.mute_messages = True
	operator, lain = "operator@sumedang.test", "operator@mebidangro.test"
	for u in (operator, lain):
		assert frappe.db.exists("User", u), f"{u} missing: run bpt.setup.seed_demo first"
	frappe.db.savepoint("halo_cek")
	try:
		take = [[[0.1 * ((i + j + n) % 7) for n in range(CEP)] for j in range(40)] for i in range(TAKE)]

		def sebagai(user, aktif):  # Setelan Akses rows, then the user with fresh roles (as akses._check does)
			frappe.set_user("Administrator")
			akses._tulis(aktif)
			frappe.clear_cache(user=user)
			akses.lupa()
			frappe.set_user(user)

		def ditolak(fn, apa):
			try:
				fn()
			except (frappe.ValidationError, frappe.PermissionError):
				return
			raise AssertionError(f"not refused: {apa}")

		sebagai(operator, akses.BAWAAN)
		for k in ("halo", "halo_nama"):  # raw keys, as suara._batas sets them
			frappe.cache.delete(frappe.cache.make_key(f"bpt_suara_{k}:{operator}"))
		hasil = simpan("Suara Uji", json.dumps(take), 0.2)
		assert hasil["id"].startswith("SH-"), hasil
		d = daftar()
		assert [r["id"] for r in d] == [hasil["id"]] and len(d[0]["templat"]) == TAKE, "the owner lists its voice"
		# shape refusals: wrong take count, wrong width, NaN, a bool, too loose a threshold, a bad name
		for apa, args in {
			"4 takes": ("x", json.dumps(take[:4]), 0.2),
			"11 numbers": ("x", json.dumps([[c[:11] for c in t] for t in take]), 0.2),
			"NaN": ("x", json.dumps(take).replace("0.0", "NaN", 1), 0.2),
			"bool": ("x", json.dumps([[[True] * CEP] * 40] * TAKE), 0.2),
			"loose threshold": ("x", json.dumps(take), 0.9),
			"html name": ("<b>x</b>", json.dumps(take), 0.2),
			"61-character name": ("x" * 61, json.dumps(take), 0.2),
		}.items():
			ditolak(lambda a=args: simpan(*a), apa)
		# a name is optional: an empty one becomes the first free "Suara N"
		tanpa = simpan("", json.dumps(take), 0.2)
		assert tanpa["nama"] == "Suara 1", tanpa
		# rename: own voice only, the same name rules, an empty name refused
		assert ganti_nama(tanpa["id"], " Pak Budi ")["nama"] == "Pak Budi"
		assert frappe.db.get_value(DT, tanpa["id"], "nama_suara") == "Pak Budi", "ganti_nama did not store the name"
		ditolak(lambda: ganti_nama(tanpa["id"], ""), "rename to an empty name")
		ditolak(lambda: ganti_nama(tanpa["id"], "<i>x</i>"), "rename to html")
		ditolak(lambda: ganti_nama({"id": tanpa["id"]}, "x"), "rename with a non-string id")
		assert not frappe.flags.bpt_suara_halo, "ganti_nama left the write flag on"
		frappe.set_user("Administrator")
		ditolak(lambda: frappe.client.set_value(DT, tanpa["id"], "nama_suara", "x"), "set_value past bpt.halo")
		frappe.set_user("Guest")
		ditolak(lambda: ganti_nama(tanpa["id"], "x"), "rename as Guest")
		frappe.set_user(operator)
		frappe.delete_doc(DT, tanpa["id"], ignore_permissions=True, delete_permanently=True)
		# another account sees nothing and deletes nothing
		frappe.set_user(lain)
		assert daftar() == [], "another account listed the operator's voice"
		ditolak(lambda: hapus(hasil["id"]), "another account deleted a voice")
		ditolak(lambda: ganti_nama(hasil["id"], "punyaku"), "another account renamed a voice")
		ditolak(lambda: hapus("SH-99999"), "a missing voice")
		# a Desk-style save past bpt.halo is refused
		frappe.set_user("Administrator")
		ditolak(lambda: frappe.get_doc(DT, hasil["id"]).save(), "a save outside bpt.halo")
		# the per-account cap
		frappe.set_user(operator)
		for i in range(MAKS_PER_AKUN - 1):
			simpan(f"Suara {i}", json.dumps(take), 0.2)
		ditolak(lambda: simpan("lebih", json.dumps(take), 0.2), "a sixth voice")
		# suara off for the operator's role: every method refused, at the gate (METODE_FITUR) too
		for m in ("daftar", "simpan", "ganti_nama"):
			assert peran.METODE_FITUR.get(f"bpt.halo.{m}") == ("asisten", "suara"), f"bpt.halo.{m} not gated in METODE_FITUR"
		assert not any(k.startswith("bpt.halo") and "hapus" in k or k == "bpt.halo." for k in peran.METODE_FITUR), (
			"bpt.halo.hapus gated: an owner with suara off could not erase its voice")
		sebagai(operator, {**akses.BAWAAN, peran.OPERATOR: akses.BAWAAN[peran.OPERATOR] - {"suara"}})
		ditolak(daftar, "daftar with suara off")
		ditolak(lambda: ganti_nama(hasil["id"], "x"), "ganti_nama with suara off")
		# the owner deletes its own
		sebagai(operator, akses.BAWAAN)
		# a huge integer is refused as invalid data, never a 500 (math.isfinite raised OverflowError)
		ditolak(lambda: simpan("x", "[[[" + "9" * 400 + "]]]", 0.2), "a 400-digit integer")
		besar = json.dumps(take).replace("0.0", "9" * 400, 1)
		ditolak(lambda: simpan("x", besar, 0.2), "a 400-digit integer in a valid shape")
		# another account cannot read the rows through Frappe's own doors either
		frappe.set_user(lain)
		ditolak(lambda: frappe.get_list(DT) and None or frappe.throw("empty", frappe.PermissionError), "get_list")
		ditolak(lambda: frappe.client.get(DT, hasil["id"]), "frappe.client.get by another account")
		# suara off: the owner still erases its own voice, without a Deleted Document copy
		sebagai(operator, {**akses.BAWAAN, peran.OPERATOR: akses.BAWAAN[peran.OPERATOR] - {"suara"}})
		hapus(hasil["id"])
		sebagai(operator, akses.BAWAAN)
		assert hasil["id"] not in [r["id"] for r in daftar()], "hapus left the voice"
		assert not frappe.db.exists("Deleted Document", {"deleted_doctype": DT, "deleted_name": hasil["id"]}), (
			"hapus left a Deleted Document copy of the features")
		# a System Manager's Desk delete keeps no features in its Deleted Document copy (SuaraHalo.on_trash)
		frappe.set_user("Administrator")
		kedua = frappe.get_all(DT, filters={"user": operator}, pluck="name")[0]
		frappe.delete_doc(DT, kedua)
		salinan = frappe.db.get_value("Deleted Document", {"deleted_doctype": DT, "deleted_name": kedua}, "data")
		assert salinan and not json.loads(salinan).get("templat"), "a Desk delete kept the features in Deleted Document"
		frappe.set_user(operator)
		frappe.set_user("Guest")
		ditolak(daftar, "Guest")
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="halo_cek")
		frappe.flags.mute_messages = False
		frappe.clear_cache()
	print("halo._check: ok")
