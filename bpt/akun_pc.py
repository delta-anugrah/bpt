"""Site PC accounts (PC BPT, PC SPBE): the Website User a PC's token belongs to, made by `perangkat.aktivasi`.

A leaf module (frappe and `replikasi` only at import), so `replikasi.akun` and others can import `PERAN` without an
import cycle through `perangkat`. A PC BPT's account has the single role `PERAN`, no Desk, no DocType permission and
no password; its BPT is `User.bpt_mesin_bpt` (a stored name, kept). Its token reaches only the methods of
`perangkat.METODE_PERAN` through `replikasi.auth._saring_pc`.
"""

import re
import secrets

import frappe

from bpt import replikasi

PERAN = "PC BPT"  # a bengkel PC's account role (Website User, no Desk, no DocType permission)
PERAN_SPBE = "Gate SPBE"  # a SPBE PC's (`perangkat.PERAN_SPBE`, the same text)
# e-mail prefix -> its domain: reserved (.invalid), never delivered
DOMAIN = {"pc": "pc-bpt.invalid", "spbe": "pc-spbe.invalid"}
PANJANG_SLUG = 32  # cap on each slug of the e-mail
EMAIL_MAKS = 75  # a whole PC e-mail (the old `<email>:<id 64>` key fit in Data 140; kept as the cap)
MODE_PC = ("tunggal", "sumber")  # where PC accounts exist and work; the copy refuses them


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: create the role PC BPT (no Desk). Idempotent; never grants a permission."""
	if not frappe.db.exists("Role", PERAN):
		frappe.get_doc({"doctype": "Role", "role_name": PERAN, "desk_access": 0}).insert(ignore_permissions=True)


def _slug(teks) -> str:
	"""Lowercase [a-z0-9-], runs of anything else as one "-", trimmed, cut to PANJANG_SLUG."""
	if not isinstance(teks, str):
		return ""
	return re.sub(r"[^a-z0-9]+", "-", teks.lower()).strip("-")[:PANJANG_SLUG].strip("-")


def _email(kode: str, nama: str, awalan: str = "pc") -> str:
	return f"{awalan}-{_slug(kode)}-{_slug(nama)}@{DOMAIN[awalan]}"


def _alamat(plant_floor: str, nama: str) -> tuple[str, str]:
	"""The mode, the BPT's code and the name checked; returns (kode, e-mail). The length is `_buat_akun`'s."""
	if replikasi.mode() not in MODE_PC:
		frappe.throw("Akun PC BPT hanya untuk bpt_mode tunggal atau sumber.", frappe.ValidationError)
	kode, jenis = (
		isinstance(plant_floor, str) and frappe.db.get_value("Plant Floor", plant_floor, ["bpt_kode", "bpt_jenis"])
	) or (None, None)
	if not kode or not _slug(kode):
		frappe.throw("Plant Floor tidak ada atau belum punya Kode BPT.", frappe.ValidationError)
	if jenis == "SPBE":  # a SPBE PC hangs on a SPBE record, never a Plant Floor (perangkat.siapkan_spbe)
		frappe.throw("PC BPT hanya untuk BPT, bukan SPBE.", frappe.ValidationError)
	if not _slug(nama):
		frappe.throw("Nama PC kosong: pakai huruf, angka atau tanda minus.", frappe.ValidationError)
	return kode, _email(kode, nama)


def siapkan_pc_bpt(plant_floor: str, nama: str, rotasi: bool) -> tuple[str, str, str]:
	"""Create (`rotasi` False) or rotate (`rotasi` True) a PC BPT's account and return (email, key, secret). No file
	and no commit: the caller owns both (`perangkat.aktivasi`). Never whitelisted. Create refuses an existing e-mail,
	so a name already used at that BPT never rotates by accident; rotate refuses a missing one, and an existing user
	whose roles are not exactly {PC BPT} or whose BPT differs (never take over a real account). A rotation deletes any
	password and ends every session, so the old key dies with the new one saved."""
	kode, email = _alamat(plant_floor, nama)
	return _buat_akun(email, f"PC BPT {kode} {_slug(nama)}", PERAN, rotasi, plant_floor)


def _buat_akun(
	email: str, nama_depan: str, peran: str, rotasi: bool, plant_floor: str | None
) -> tuple[str, str, str]:
	"""The user-making part shared by `siapkan_pc_bpt` and `perangkat.siapkan_spbe` (a PC SPBE has no Plant Floor:
	`plant_floor` None leaves `bpt_mesin_bpt` empty). Same rules as `siapkan_pc_bpt`'s docstring; no file, no commit."""
	from frappe.sessions import clear_sessions
	from frappe.utils.password import delete_all_passwords_for

	if len(email) > EMAIL_MAKS:
		frappe.throw(f"Email PC lebih dari {EMAIL_MAKS} karakter: pendekkan nama.", frappe.ValidationError)
	ada = frappe.db.exists("User", email)
	if ada and not rotasi:
		frappe.throw(f"{email} sudah ada. Pakai 'Ganti kunci'.", frappe.ValidationError)
	if not ada and rotasi:
		frappe.throw(f"{email} belum ada: buat PC-nya dulu.", frappe.ValidationError)
	if ada:
		from bpt.replikasi import akun

		# rotating would strip other roles or move a PC to another BPT: never take over a real account
		if (
			akun.peran_user(email) != {peran}
			or (frappe.db.get_value("User", email, "bpt_mesin_bpt") or None) != (plant_floor or None)
		):
			frappe.throw(f"{email} sudah dipakai akun lain, pilih nama PC lain.", frappe.ValidationError)
		user = frappe.get_doc("User", email)
	else:
		user = frappe.new_doc("User")
		user.update({"email": email, "first_name": nama_depan, "send_welcome_email": 0})
	user.user_type = "Website User"
	user.enabled = 1
	user.set("roles", [{"role": peran}])
	user.bpt_mesin_bpt = plant_floor
	user.api_key = secrets.token_hex(16)
	user.api_secret = secrets.token_hex(32)
	user.flags.no_welcome_mail = True
	if not user.is_new():
		delete_all_passwords_for("User", email)  # no password, ever (the new secret is saved below)
	user.save(ignore_permissions=True)
	key, secret = user.api_key, user.get_password("api_secret")
	clear_sessions(user=email, force=True)
	return email, key, secret


def _check():
	"""`bench --site <site> execute bpt.akun_pc._check`: siapkan_pc_bpt's rules (the old buat_mesin/_check_buat cases),
	rolled back. Needs seed_demo (SMD)."""
	from bpt.replikasi import akun, konfig_uji

	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, "name")
	assert pf, "no Plant Floor SMD: run bpt.setup.seed_demo"

	def ditolak(fn, teks=None) -> bool:
		try:
			fn()
		except frappe.ValidationError as e:
			frappe.clear_messages()
			return teks is None or teks in str(e)
		return False

	assert siapkan_pc_bpt not in frappe.whitelisted, "siapkan_pc_bpt must not be whitelisted"
	assert PERAN in akun.PERAN_CLOUD, "a PC account must be refused on the copy (akun.PERAN_CLOUD)"
	try:
		for m in ("salinan", "Salinan", "sumbr"):
			with konfig_uji(bpt_mode=m):
				assert ditolak(lambda: siapkan_pc_bpt(pf, "x", False)), f"siapkan_pc_bpt ran in mode {m!r}"
		assert ditolak(lambda: siapkan_pc_bpt("Tidak Ada BPT Ini", "x", False)), "unknown Plant Floor"
		for nama in ("", "   ", "!!!", "<>", None, 5):
			assert ditolak(lambda nama=nama: siapkan_pc_bpt(pf, nama, False)), f"name {nama!r} passed"
		assert _email("SMD", "PC Timbang #1") == "pc-smd-pc-timbang-1@pc-bpt.invalid"
		assert _email("SPBE-1", "PL-0001", "spbe") == "spbe-spbe-1-pl-0001@pc-spbe.invalid"
		assert len(_slug("a" * 80)) == 32 and _slug("A--B__c") == "a-b-c"
		baru = _email("SMD", "uji")
		assert not frappe.db.exists("User", baru), f"{baru} exists: delete the leftover test PC"
		assert ditolak(lambda: siapkan_pc_bpt(pf, "uji", rotasi=True), "belum ada"), "rotasi created a PC"
		email1, key1, secret1 = siapkan_pc_bpt(pf, "uji", rotasi=False)
		assert email1 == baru and key1 and secret1
		assert akun.peran_user(baru) == {PERAN} and frappe.db.get_value("User", baru, "bpt_mesin_bpt") == pf
		assert ditolak(lambda: siapkan_pc_bpt(pf, "uji", rotasi=False), "sudah ada"), "a second create passed"
		email2, key2, secret2 = siapkan_pc_bpt(pf, "uji", rotasi=True)
		assert email2 == baru and key2 != key1 and secret2 != secret1, "a rotation kept the old key"
		frappe.db.set_value("Plant Floor", pf, "bpt_kode", "K" * 40, update_modified=False)
		assert ditolak(lambda: siapkan_pc_bpt(pf, "n" * 40, False), "lebih dari"), "a long e-mail passed"
	finally:
		frappe.db.rollback()
	return "ok"
