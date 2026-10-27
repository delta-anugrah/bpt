"""BPT machine ingestion: a BPT's own machine posts retest results to the cloud (`bpt.mesin.kirim`).

This module holds the constants, the machine accounts (`buat_mesin`, bench only) and the endpoint; the token gate
that keeps a machine's key on this one method is `replikasi.auth._saring_mesin`. The machine is a Website User with
the single role `PERAN`, no Desk and no DocType permission; its BPT is `User.bpt_mesin_bpt`, never anything the
machine sends. `Retest Tabung.id_mesin` is the idempotency key, so a resent batch never enters twice.
"""

import ipaddress
import os
import re
import secrets

import frappe

from bpt import replikasi

PERAN = "Mesin BPT"  # the machine account's only role (Website User, no Desk, no DocType permission)
METODE = ("bpt.mesin.kirim",)  # the only method a machine account may call (the endpoint comes with Task 3)
VERSI = 1  # wire version of a batch
BATAS_RETEST = 200  # retests per batch
BATAS_PANGGIL_MESIN = 60  # calls per 60 s per account (site config `bpt_mesin_batas_panggil`)


def pengguna_mesin(user: str) -> bool:
	"""True for a machine account. Administrator has every role, so it is never one (same as replikasi)."""
	if not user or user in ("Administrator", "Guest"):
		return False
	return PERAN in frappe.get_roles(user)


def pastikan() -> None:
	"""Called by `setup.ensure_setup`: create the role Mesin BPT (no Desk). Idempotent; never grants a permission."""
	if not frappe.db.exists("Role", PERAN):
		frappe.get_doc({"doctype": "Role", "role_name": PERAN, "desk_access": 0}).insert(
			ignore_permissions=True
		)


DOMAIN = "mesin.invalid"  # a machine's e-mail domain: reserved, never delivered
PANJANG_SLUG = 32  # cap on each slug of the e-mail
ID_MESIN_MAKS = 64  # a machine's own id per retest (Task 3)
# the idempotency key `<email>:<id_mesin>` lives in Retest Tabung.id_mesin (Data 140)
EMAIL_MAKS = 140 - 1 - ID_MESIN_MAKS
MODE_MESIN = ("tunggal", "sumber")  # where machine accounts exist and work; the copy refuses them


def _slug(teks) -> str:
	"""Lowercase [a-z0-9-], runs of anything else as one "-", trimmed, cut to PANJANG_SLUG."""
	if not isinstance(teks, str):
		return ""
	return re.sub(r"[^a-z0-9]+", "-", teks.lower()).strip("-")[:PANJANG_SLUG].strip("-")


def _email(kode: str, nama: str) -> str:
	return f"mesin-{_slug(kode)}-{_slug(nama)}@{DOMAIN}"


def buat_mesin(plant_floor: str, nama: str, keluar: str, ip: str | None = None) -> str:
	"""Create or rotate a machine account (bench only, never whitelisted): a Website User whose only role is `PERAN`,
	no password, its BPT in `bpt_mesin_bpt`, a fresh API key and secret (the old key stops working, every session
	ends) written as `key:secret` to `keluar`, 0600 from the start. Pattern: `replikasi.sumber.buat_klien`.
	`bench --site <site> execute bpt.mesin.buat_mesin --kwargs "{'plant_floor': ..., 'nama': ..., 'keluar': ...}"`
	`ip` (CIDR, optional) is only checked and echoed: our team puts it in site config `bpt_mesin_ip`."""
	from frappe.sessions import clear_sessions
	from frappe.utils.password import delete_all_passwords_for

	if replikasi.mode() not in MODE_MESIN:
		frappe.throw("buat_mesin hanya untuk bpt_mode tunggal atau sumber.", frappe.ValidationError)
	kode = isinstance(plant_floor, str) and frappe.db.get_value("Plant Floor", plant_floor, "bpt_kode")
	if not kode or not _slug(kode):
		frappe.throw("Plant Floor tidak ada atau belum punya Kode BPT.", frappe.ValidationError)
	if not _slug(nama):
		frappe.throw("Nama mesin kosong: pakai huruf, angka atau tanda minus.", frappe.ValidationError)
	if ip is not None:
		try:
			ip = str(ipaddress.ip_network(str(ip).strip(), strict=False))
		except ValueError:
			frappe.throw("ip harus berupa alamat atau CIDR.", frappe.ValidationError)
	email = _email(kode, nama)
	if len(email) > EMAIL_MAKS:
		frappe.throw(f"Email mesin lebih dari {EMAIL_MAKS} karakter: pendekkan nama.", frappe.ValidationError)
	if frappe.db.exists("User", email):
		from bpt.replikasi import akun

		# rotating would strip other roles or move a machine to another BPT: never take over a real account
		if (
			akun.peran_user(email) != {PERAN}
			or frappe.db.get_value("User", email, "bpt_mesin_bpt") != plant_floor
		):
			frappe.throw(f"{email} sudah dipakai akun lain, pilih nama mesin lain.", frappe.ValidationError)
		user = frappe.get_doc("User", email)
	else:
		user = frappe.new_doc("User")
		user.update({"email": email, "first_name": f"Mesin {kode} {_slug(nama)}", "send_welcome_email": 0})
	user.user_type = "Website User"
	user.enabled = 1
	user.set("roles", [{"role": PERAN}])
	user.bpt_mesin_bpt = plant_floor
	user.api_key = secrets.token_hex(16)
	user.api_secret = secrets.token_hex(32)
	user.flags.no_welcome_mail = True
	if not user.is_new():
		delete_all_passwords_for("User", email)  # no password, ever (the new secret is saved below)
	user.save(ignore_permissions=True)
	key, secret = user.api_key, user.get_password("api_secret")
	clear_sessions(user=email, force=True)
	# the key file before the commit: a bad path leaves the old account (and its key) untouched. 0600 from the
	# start, and never through a symlink someone left at that path
	try:
		fd = os.open(keluar, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
		with os.fdopen(fd, "w") as f:
			os.fchmod(f.fileno(), 0o600)
			f.write(f"{key}:{secret}\n")
	except Exception:
		frappe.db.rollback()
		raise
	frappe.db.commit()
	pesan = f"Kunci {email} ditulis ke {keluar}. Aktifkan endpoint dengan site config bpt_mesin = 1."
	if ip:
		pesan += f' Daftar IP: tambahkan ke site config bpt_mesin_ip: {{"{email}": ["{ip}"]}}'
	return pesan


def _jaga_mesin() -> frappe._dict:
	"""First in `kirim`: the caller is a machine account, the mode is tunggal or sumber, and `bpt_mesin = 1`. The
	token gate (`auth._saring_mesin`) has already checked the header, the method and the IP list. The reason goes
	to the audit log only, the caller sees `Ditolak. ID <id>`."""
	user = frappe.session.user
	info = {"user": user, "path": replikasi.jalur()}
	if not pengguna_mesin(user):
		# any signed-in user can loop this: one audit line per user per minute (sumber._tolak_bukan_klien)
		id = secrets.token_hex(8)
		replikasi.audit_terbatas("bukan-mesin", user, hasil="tolak:mesin:bukan-mesin", id=id, **info)
		frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)
	if replikasi.mode() not in MODE_MESIN:
		replikasi.tolak("mesin:mode", **info)
	if replikasi.konfig("bpt_mesin") not in (1, "1"):  # `bench set-config` stores "1" without --parse
		replikasi.tolak("mesin:mati", **info)
	return frappe._dict(user=user, plant_floor=frappe.db.get_value("User", user, "bpt_mesin_bpt"))


@frappe.whitelist(methods=["POST"])
def kirim(**kwargs):
	"""A machine posts a batch of retests (Task 3 fills this in). For now: the guard, then the wire version."""
	_jaga_mesin()
	return {"versi": VERSI}


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.mesin._check`. Part 1 reads only, part 2 rolls back,
	part 3 drives real HTTP through Frappe's WSGI app and commits throwaway machine accounts (tunggal site with an
	empty Log Replikasi only), cleaning them up in `finally`. Returns the row counts before and after."""
	_check_dasar()
	_check_buat()
	return _check_wsgi()


def _check_dasar():
	"""Part 1 (read only, no writes): the groundwork exists."""
	from bpt.replikasi import skema

	f = frappe.get_meta("Retest Tabung").get_field("id_mesin")
	assert f, "Retest Tabung.id_mesin is missing: run bench --site bpt.localhost migrate"
	assert (
		f.unique == 1 and f.read_only == 1 and f.no_copy == 1 and f.fieldtype == "Data" and f.length == 140
	), "id_mesin must be Data 140, unique, read only, no copy"
	assert "id_mesin" in skema.REPLIKA["Retest Tabung"]["tidak"], "id_mesin must not be replicated"
	assert "id_mesin" not in skema.kolom("Retest Tabung"), "id_mesin leaked into kolom()"
	assert frappe.db.exists("Role", PERAN), f"role {PERAN} is missing: run migrate"
	assert not frappe.db.get_value("Role", PERAN, "desk_access"), "the machine role must have no Desk access"
	u = frappe.get_meta("User").get_field("bpt_mesin_bpt")
	assert u and u.fieldtype == "Link" and u.options == "Plant Floor", (
		"User.bpt_mesin_bpt is missing: run migrate"
	)
	assert u.permlevel == 1 and u.read_only == 1, "User.bpt_mesin_bpt must be permlevel 1 and read only"
	for nama in ("", "Administrator", "Guest"):
		assert pengguna_mesin(nama) is False, f"{nama!r} must not count as a machine"
	assert (METODE, VERSI, BATAS_RETEST, BATAS_PANGGIL_MESIN) == (("bpt.mesin.kirim",), 1, 200, 60)


SITUS_UJI = "SMD"  # the seeded BPT the throwaway machines belong to
NAMA_UJI = "cek-gerbang"  # a throwaway machine (part 3)
NAMA_UJI_2 = "cek-gerbang-2"  # a second machine, for the other-key cases
SESI_UJI = "cek-mesin-sesi@contoh.invalid"  # signs in as a plain Website User, then becomes a machine
DESK_UJI = "cek-mesin-desk@contoh.invalid"  # a Desk user with its own API key
GANDA_UJI = "cek-mesin-ganda@contoh.invalid"  # a replication user that also holds Mesin BPT
GERBANG_UJI = "cek-gerbang-mesin-" + "x" * 32  # a test secret for bpt_mesin_gerbang (>= 32 characters)
PEMILIK_DEMO = "pemilik@sumedang.test"  # a real account buat_mesin must never take over


def _lantai_uji() -> str:
	pf = frappe.db.get_value("Plant Floor", {"bpt_kode": SITUS_UJI}, "name")
	assert pf, f"no Plant Floor with bpt_kode {SITUS_UJI}: run bpt.setup.seed_demo"
	return pf


def _ditolak(fn, teks: str | None = None) -> bool:
	try:
		fn()
	except frappe.ValidationError as e:
		frappe.clear_messages()
		return teks is None or teks in str(e)
	return False


def _check_buat():
	"""Part 2, rolled back: buat_mesin's refusals (every one throws before a write) and the whitelist shape."""
	import bpt.mesin as ini
	from bpt.replikasi import akun, konfig_uji

	pf = _lantai_uji()
	# bench only: never reachable over HTTP; kirim is POST only and never for Guest
	assert buat_mesin not in frappe.whitelisted, "buat_mesin must not be whitelisted"
	assert kirim in frappe.whitelisted and kirim not in frappe.guest_methods, (
		"kirim: whitelisted, not for Guest"
	)
	assert frappe.allowed_http_methods_for_whitelisted_func.get(kirim) == ["POST"], "kirim must be POST only"
	assert PERAN in akun.PERAN_CLOUD, "a machine account must be refused on the copy (akun.PERAN_CLOUD)"
	with konfig_uji(bpt_mode="salinan"):
		assert akun.terlarang([PERAN]) == {PERAN}
	with konfig_uji(bpt_mode="sumbr"):
		assert akun.terlarang([PERAN]) == {PERAN}
	asli = ini._email
	try:
		for m in ("salinan", "Salinan", "sumbr"):
			with konfig_uji(bpt_mode=m):
				assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null")), f"buat_mesin ran in mode {m!r}"
		assert _ditolak(lambda: buat_mesin("Tidak Ada BPT Ini", "x", "/dev/null")), "unknown Plant Floor"
		for nama in ("", "   ", "!!!", "<>", None, 5):
			assert _ditolak(lambda nama=nama: buat_mesin(pf, nama, "/dev/null")), f"name {nama!r} passed"
		assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null", ip="bukan-ip")), "a bad CIDR passed"
		assert _email("SMD", "Mesin Timbang #1") == "mesin-smd-mesin-timbang-1@mesin.invalid"
		assert len(_slug("a" * 80)) == 32 and _slug("A--B__c") == "a-b-c"
		# the whole e-mail stays short enough for `<email>:<id_mesin 64>` in a Data 140 column
		assert EMAIL_MAKS == 75
		frappe.db.set_value("Plant Floor", pf, "bpt_kode", "K" * 40, update_modified=False)
		assert _ditolak(lambda: buat_mesin(pf, "n" * 40, "/dev/null"), "lebih dari"), "a long e-mail passed"
		frappe.db.rollback()
		assert len(_email(SITUS_UJI, "n" * 40)) <= EMAIL_MAKS
		# a real account (an owner) is never turned into a machine
		ini._email = lambda kode, nama: PEMILIK_DEMO
		assert frappe.db.exists("User", PEMILIK_DEMO), "run bpt.setup.seed_demo"
		assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null")), "buat_mesin took over an owner account"
		assert PERAN not in frappe.get_roles(PEMILIK_DEMO)
		# so is Administrator's (its email) and any Desk user
		ini._email = lambda kode, nama: "admin@example.com"
		if frappe.db.exists("User", "admin@example.com"):
			assert _ditolak(lambda: buat_mesin(pf, "x", "/dev/null"))
	finally:
		ini._email = asli
		frappe.db.rollback()


def _check_wsgi():
	"""Part 3: real HTTP through Frappe's WSGI app (like replikasi.auth._check), so the token gate runs where it
	runs in production (validate_auth, after the key set the user). Commits throwaway rows, deletes them in
	`finally`; refuses unless the site is tunggal with an empty Log Replikasi."""
	import os
	import shutil
	import tempfile

	import frappe.app
	from frappe.utils.password import update_password
	from werkzeug.test import Client

	import bpt.mesin as ini
	from bpt import replikasi
	from bpt.replikasi import konfig_uji

	assert replikasi.mode() == "tunggal" and not frappe.db.count("Log Replikasi"), (
		"part 3 commits: run it only on a tunggal site with an empty Log Replikasi"
	)
	tabel = ("User", "Has Role", "Retest Tabung")
	sebelum = {t: frappe.db.count(t) for t in tabel}
	pf = _lantai_uji()
	app = frappe.app.application
	site = frappe.local.site
	m = "/api/method/"
	kirim_url = m + "bpt.mesin.kirim"
	terakhir = {"teks": ""}  # the last response body, raw

	def call(
		path,
		method="POST",
		auth=None,
		client=None,
		form=None,
		ip=None,
		gerbang=None,
		sumber_auth=None,
		**json_body,
	):
		env = {"HTTP_HOST": site, "HTTP_X_FORWARDED_FOR": "127.0.0.1"}
		if auth:
			env["HTTP_AUTHORIZATION"] = auth
		if ip:
			env["HTTP_X_BPT_IP"] = ip
		if gerbang:
			env["HTTP_X_BPT_GERBANG_MESIN"] = gerbang
		if sumber_auth:
			env["HTTP_FRAPPE_AUTHORIZATION_SOURCE"] = sumber_auth
		kw = {"method": method, "environ_overrides": env}
		if json_body:
			kw["json"] = json_body
		if form:
			kw["data"] = form
		resp = (client or Client(app)).open(path, **kw)
		frappe.set_user("Administrator")
		terakhir["teks"] = resp.get_data(as_text=True)
		try:
			data = frappe.parse_json(terakhir["teks"])
		except Exception:
			data = {}
		return resp.status_code, data if isinstance(data, dict) else {}

	def baca(path):
		k, s = open(path).read().strip().split(":")
		return k, s

	def baris_audit(user, hasil):
		"""This user's audit lines with this result (the gate's reason is only in the log)."""
		import glob

		isi = "".join(open(f).read() for f in glob.glob(frappe.get_site_path("logs", "bpt.replikasi.log*")))
		return [b for b in isi.splitlines() if f'"hasil":"{hasil}"' in b and f'"user":"{user}"' in b]

	def alasan(user, hasil, fn):
		"""Run fn; True when it wrote at least one new audit line `hasil` for user."""
		sebelum = set(baris_audit(user, hasil))
		fn()
		return bool(set(baris_audit(user, hasil)) - sebelum)

	folder = tempfile.mkdtemp(prefix="cek-mesin-")
	f1, f2, f3 = (os.path.join(folder, n) for n in ("satu", "dua", "tiga"))
	akun_uji = [_email(SITUS_UJI, NAMA_UJI), _email(SITUS_UJI, NAMA_UJI_2), SESI_UJI, DESK_UJI, GANDA_UJI]
	berkas_uji = None
	peran_baru = []  # roles this check created, deleted in `finally`
	frappe.set_user("Administrator")
	try:
		for u in akun_uji:
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)
		frappe.db.commit()

		buat_mesin(pf, NAMA_UJI, f1)
		email = akun_uji[0]
		assert oct(os.stat(f1).st_mode & 0o777) == "0o600", "the key file must be 0600"
		u = frappe.get_doc("User", email)
		assert (
			u.user_type == "Website User" and u.bpt_mesin_bpt == pf and {r.role for r in u.roles} == {PERAN}
		)
		k, s = baca(f1)
		tok = f"token {k}:{s}"

		# off by default: the gate lets the machine reach kirim, kirim's own guard refuses without bpt_mesin
		code, data = call(kirim_url, auth=tok, versi=1, retest=[])
		assert code == 403 and "Ditolak. ID" in str(data), f"kirim with bpt_mesin off: {code} {data}"
		for nilai, boleh in (("1", 200), (0, 403), (2, 403), ("ya", 403)):
			with konfig_uji(bpt_mesin=nilai):
				code, _ = call(kirim_url, auth=tok, versi=1, retest=[])
			assert code == boleh, f"bpt_mesin = {nilai!r}: {code}, want {boleh}"
		with konfig_uji(bpt_mesin=1):
			code, data = call(kirim_url, auth=tok, versi=1, retest=[])
			assert code == 200 and data.get("message") == {"versi": VERSI}, (
				f"machine token to kirim: {code} {data}"
			)
			with konfig_uji(bpt_mode="sumber"):
				code, _ = call(kirim_url, auth=tok, versi=1, retest=[])
				assert code == 200, f"control: kirim in mode sumber {code}"
			# the token reaches nothing else: REST, insert, the replication endpoint, a whoami, a GET of kirim
			for path, cara in (
				("/api/resource/Retest Tabung", "GET"),
				("/api/v2/document/Retest Tabung", "GET"),
				(m + "frappe.client.insert", "POST"),
				(m + "bpt.replikasi.sumber.tarik", "GET"),
				(m + "frappe.auth.get_logged_user", "GET"),
				("/api/v2/method/run_doc_method", "POST"),
				("/app", "GET"),
				(kirim_url, "GET"),
			):
				code, data = call(path, cara, auth=tok)
				assert code == 403, f"machine token on {cara} {path}: {code} {str(data)[:200]}"
			# `cmd` wins over the path in Frappe (app.py) and in blokir.panggilan alike: the gate judges what runs
			code, data = call(m + "frappe.client.insert", auth=tok, form={"cmd": "bpt.mesin.kirim"})
			assert code == 200 and data.get("message") == {"versi": VERSI}, (
				f"cmd=kirim ran something else: {data}"
			)
			code, _ = call(kirim_url, auth=tok, form={"cmd": "frappe.client.insert"})
			assert code == 403, f"cmd=frappe.client.insert on the kirim path: {code}"
			# the header must be exactly key:secret; Basic with the same pair is refused too
			import base64

			basic = "Basic " + base64.b64encode(f"{k}:{s}".encode()).decode()
			for cara in (basic, f"token {k}:{s}:x"):
				code, _ = call(kirim_url, auth=cara)
				assert code in (401, 403), f"malformed or Basic header {cara[:12]}: {code}"
			# the copy (and an unknown mode) refuses the machine, whatever the header
			for mode_uji in ("salinan", "Salinan"):
				with konfig_uji(bpt_mode=mode_uji):
					code, _ = call(kirim_url, auth=tok)
				assert code == 403, f"machine token on the copy ({mode_uji!r}): {code}"
			# an IP list for this machine: X-BPT-IP is trusted only behind the gate secret nginx adds
			# (X-BPT-Gerbang-Mesin = bpt_mesin_gerbang); without the secret configured, the list fails closed
			daftar = {email: ["203.0.113.0/24"]}
			with konfig_uji(bpt_mesin_ip=daftar):
				assert alasan(
					email,
					"tolak:mesin:gerbang-config",
					lambda: call(kirim_url, auth=tok, ip="203.0.113.5", gerbang=GERBANG_UJI),
				), "an IP list without bpt_mesin_gerbang must fail closed"
			with konfig_uji(bpt_mesin_ip=daftar, bpt_mesin_gerbang=GERBANG_UJI):
				for gerbang in (None, "salah", GERBANG_UJI[:-1], GERBANG_UJI + "x"):
					assert alasan(
						email,
						"tolak:mesin:gerbang",
						lambda gerbang=gerbang: call(kirim_url, auth=tok, ip="203.0.113.5", gerbang=gerbang),
					), f"X-BPT-IP inside the list but gate secret {gerbang!r}: not refused by the gate"
				for ip in ("198.51.100.1", None, "bukan-ip", "203.0.113.5, 1.2.3.4"):
					code, _ = call(kirim_url, auth=tok, ip=ip, gerbang=GERBANG_UJI)
					assert code == 403, f"IP {ip!r} outside the list: {code}"
				code, _ = call(kirim_url, auth=tok, ip="203.0.113.5", gerbang=GERBANG_UJI)
				assert code == 200, f"control: IP inside the list, right secret {code}"
			for rusak in ({email: "203.0.113.0/24"}, {email: []}, {email: ["x"]}, "203.0.113.0/24"):
				with konfig_uji(bpt_mesin_ip=rusak, bpt_mesin_gerbang=GERBANG_UJI):
					code, _ = call(kirim_url, auth=tok, ip="203.0.113.5", gerbang=GERBANG_UJI)
				assert code == 403, f"a malformed bpt_mesin_ip {rusak!r} must fail closed: {code}"
			# a malformed secret fails closed for every machine, list or not; a set secret binds every machine
			for rusak in ("pendek", "", 12345, ["x" * 40]):
				with konfig_uji(bpt_mesin_gerbang=rusak):
					code, _ = call(kirim_url, auth=tok, gerbang=str(rusak))
				assert code == 403, f"a malformed bpt_mesin_gerbang {rusak!r} must fail closed: {code}"
			with konfig_uji(bpt_mesin_gerbang=GERBANG_UJI):
				code, _ = call(kirim_url, auth=tok)
				assert code == 403, f"bpt_mesin_gerbang set, no header: {code}"
				code, _ = call(kirim_url, auth=tok, gerbang=GERBANG_UJI)
				assert code == 200, f"control: bpt_mesin_gerbang set, right header, no IP list {code}"
			with konfig_uji(bpt_mesin_ip={"lain@mesin.invalid": ["203.0.113.0/24"]}):
				code, _ = call(kirim_url, auth=tok)
				assert code == 200, f"control: another machine's IP list does not bind this one {code}"
			# Frappe-Authorization-Source: the key is looked up in another DocType; never with a machine token
			for asal in ("Email Account", "Push Notification Settings", "user"):
				code, _ = call(kirim_url, auth=tok, sumber_auth=asal)
				assert code in (401, 403), f"Frappe-Authorization-Source {asal!r}: {code}"
			code, _ = call(kirim_url, auth=tok, sumber_auth="User")
			assert code == 200, f"control: Frappe-Authorization-Source User {code}"
			# socket.io's user info (the realtime server asks it with the caller's credentials)
			code, _ = call(m + "frappe.realtime.get_user_info", "GET", auth=tok)
			assert code == 403, f"machine token on frappe.realtime.get_user_info: {code}"
			# cmd=kirim on a private file's path and on /app: kirim answers, the file or page is never served
			from frappe.utils.file_manager import save_file

			rahasia = "isi-rahasia-" + frappe.generate_hash(length=12)
			berkas_uji = save_file("cek-mesin.txt", rahasia.encode(), "", "", is_private=1)
			frappe.db.commit()
			for path in (berkas_uji.file_url, "/app", "/app/retest-tabung"):
				code, data = call(path, auth=tok, form={"cmd": "bpt.mesin.kirim"})
				assert code == 200 and data.get("message") == {"versi": VERSI}, f"cmd=kirim on {path}: {code}"
				code, data = call(path, "GET", auth=tok)
				assert code == 403, f"machine token GET {path}: {code}"
				assert rahasia not in terakhir["teks"], f"{path} served the private file"
				code, _ = call(path, auth=tok, form={"cmd": "bpt.mesin.kirim"})
				assert rahasia not in terakhir["teks"], f"cmd=kirim on {path} served the private file"

			# a machine with any other role is refused (a role written with SQL, cache cleared)
			from bpt import peran
			from bpt.replikasi import akun

			akun._peran_sql(email, peran.OPERATOR)
			frappe.clear_cache(user=email)
			frappe.db.commit()
			code, _ = call(kirim_url, auth=tok)
			frappe.db.sql(
				"delete from `tabHas Role` where parent = %s and role = %s", (email, peran.OPERATOR)
			)
			frappe.clear_cache(user=email)
			frappe.db.commit()
			assert code == 403, f"a machine holding another role passed the gate: {code}"

			# rotation: the old key stops working, the new one works
			buat_mesin(pf, NAMA_UJI, f3)
			code, _ = call(kirim_url, auth=tok)
			assert code in (401, 403), f"the rotated key still works: {code}"
			k, s = baca(f3)
			tok = f"token {k}:{s}"
			code, _ = call(kirim_url, auth=tok)
			assert code == 200, f"the new key: {code}"
			# a rotation never moves a machine to another BPT
			lain = frappe.db.get_value("Plant Floor", {"bpt_kode": ("not in", [SITUS_UJI, ""])}, "name")
			assert lain, "a second BPT with a bpt_kode is needed: run bpt.setup.seed_demo"
			asli = ini._email
			ini._email = lambda kode, nama: email
			try:
				assert _ditolak(lambda: buat_mesin(lain, NAMA_UJI, f3), "sudah dipakai"), (
					"a rotation moved the machine (or was refused for another reason)"
				)
			finally:
				ini._email = asli
				frappe.db.rollback()

			# a machine never signs in with a password, and a session it already had (role given later) is refused
			pw = frappe.generate_hash(length=24) + "aA1!"
			update_password(email, pw)
			frappe.db.commit()
			code, _ = call(m + "login", form={"usr": email, "pwd": pw})
			assert code == 401, f"a machine signed in with a password: {code}"
			frappe.get_doc(
				doctype="User",
				email=SESI_UJI,
				first_name="Cek Mesin",
				user_type="Website User",
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			update_password(SESI_UJI, pw)
			frappe.db.commit()
			c = Client(app)
			code, _ = call(m + "login", client=c, form={"usr": SESI_UJI, "pwd": pw})
			assert code == 200, f"control: login of the plain Website User {code}"
			# a signed-in non-machine looping kirim: refused every time, exactly one audit line a minute
			frappe.cache.delete(replikasi.kunci_tolak("bukan-mesin", SESI_UJI))
			sebelum_baris = set(baris_audit(SESI_UJI, "tolak:mesin:bukan-mesin"))
			for i in range(5):
				code, data = call(kirim_url, client=c, versi=1, retest=[])
				assert code == 403 and "Ditolak. ID" in str(data), (
					f"non-machine cookie on kirim, call {i + 1}: {code}"
				)
			baru = set(baris_audit(SESI_UJI, "tolak:mesin:bukan-mesin")) - sebelum_baris
			assert len(baru) == 1, f"5 refused kirim calls wrote {len(baru)} audit lines, want exactly 1"
			frappe.get_doc("User", SESI_UJI).add_roles(PERAN)
			frappe.db.set_value("User", SESI_UJI, "bpt_mesin_bpt", pf)
			frappe.db.commit()
			code, _ = call(kirim_url, client=c, versi=1, retest=[])
			assert code == 403, f"machine with a cookie session reached kirim: {code}"
			code, _ = call(m + "frappe.auth.get_logged_user", "GET", client=c)
			assert code == 403, f"machine with a cookie session reached another method: {code}"
			# cookie plus its own key, cookie plus another machine's key: refused (Frappe keeps the cookie's user)
			buat_mesin(pf, NAMA_UJI_2, f2)
			k2, s2 = baca(f2)
			frappe.db.set_value("User", SESI_UJI, {"api_key": frappe.generate_hash(length=15)})
			frappe.db.commit()
			for cara in (f"token {k2}:{s2}", tok):
				code, _ = call(kirim_url, client=c, auth=cara)
				assert code == 403, f"cookie plus a token header {cara[:10]}: {code}"
			# a Desk user's own key on kirim: refused by the token gate (and kirim refuses non-machines)
			kd, sd = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
			frappe.get_doc(
				doctype="User",
				email=DESK_UJI,
				first_name="Cek Desk",
				user_type="System User",
				roles=[{"role": peran.OPERATOR}],
				api_key=kd,
				api_secret=sd,
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			frappe.db.commit()
			code, _ = call(kirim_url, auth=f"token {kd}:{sd}")
			assert code == 403, f"a Desk user's token reached kirim: {code}"
			# a replication user that also holds Mesin BPT: the machine branch refuses it (one role only)
			from bpt import replikasi as rep

			if not frappe.db.exists("Role", rep.PERAN):  # made by sumber.buat_klien, absent on a tunggal site
				frappe.get_doc(doctype="Role", role_name=rep.PERAN, desk_access=0).insert(
					ignore_permissions=True
				)
				peran_baru.append(rep.PERAN)
			kg, sg = frappe.generate_hash(length=15), frappe.generate_hash(length=15)
			frappe.get_doc(
				doctype="User",
				email=GANDA_UJI,
				first_name="Cek Ganda",
				user_type="Website User",
				roles=[{"role": rep.PERAN}, {"role": PERAN}],
				api_key=kg,
				api_secret=sg,
				send_welcome_email=0,
			).insert(ignore_permissions=True)
			frappe.db.commit()
			with konfig_uji(bpt_mode="sumber"):
				for path in (m + "bpt.replikasi.sumber.tarik", kirim_url):
					assert alasan(
						GANDA_UJI,
						"tolak:mesin:peran",
						lambda path=path: call(path, "GET", auth=f"token {kg}:{sg}"),
					), f"a replication user holding Mesin BPT was not refused as a machine on {path}"
			# Guest
			code, _ = call(kirim_url)
			assert code in (401, 403), f"Guest reached kirim: {code}"
			# the second machine's own token works (control for the other-key case above)
			code, _ = call(kirim_url, auth=f"token {k2}:{s2}")
			assert code == 200, f"control: the second machine {code}"
	finally:
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for u in akun_uji:
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)
			for jenis in ("token", "akun-login", "bukan-mesin"):
				frappe.cache.delete(replikasi.kunci_tolak(jenis, u))
		if berkas_uji and frappe.db.exists("File", berkas_uji.name):
			frappe.delete_doc("File", berkas_uji.name, force=True, ignore_permissions=True)
		for r in peran_baru:
			frappe.delete_doc("Role", r, force=True, ignore_permissions=True)
		frappe.db.delete("Activity Log", {"user": ("in", akun_uji)})
		frappe.db.delete("Activity Log", {"owner": ("in", akun_uji)})
		frappe.db.commit()
		shutil.rmtree(folder, ignore_errors=True)
	sesudah = {t: frappe.db.count(t) for t in tabel}
	assert sesudah == sebelum, f"row counts changed: {sebelum} -> {sesudah}"
	return {"ok": True, "sebelum": sebelum, "sesudah": sesudah}
