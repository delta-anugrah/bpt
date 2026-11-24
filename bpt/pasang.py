"""First-time setup of a server, from the bench only (the brain of `make setup-cloud` / `make setup-onprem`).

Nothing here is whitelisted: it runs as `bench --site <site> execute bpt.pasang.<fn> --kwargs "{...}"`. Rules:
- Every step reads state first. An existing correct account is "sudah" and left alone (no new password, OTP key or
  API key); an existing account that is not what the step would make is refused, never promoted or taken over.
- Everything is validated and planned before the first write (`_normal`, `_rencana`), so a bad row never leaves
  half a setup behind.
- Administrator's and the developer's passwords are typed by a person at the very end (`sandi_akhir`, Abel
  2026-10-31): a hidden prompt on the terminal, never argv, env, .env, a file or a log. Owners and the first Admin
  Pertamina keep temporary passwords, so our team never knows them.
- A secret (a temporary password, an OTP key) is shown once, by `Keluaran`: to a 0600 file when
  `sandi_ke` is given, else to the terminal when stdout is one, else the run is refused before any write. No
  return value, exception text or log line holds a secret.
- The mode is switched only from unset/`tunggal` (or when it already is the target); anything else, a typo
  included, is refused (`awal`).
"""

import getpass
import hashlib
import os
import stat
import sys
from contextlib import suppress

import frappe

from bpt import peran
from bpt import peran as modul_peran  # `peran` is also a parameter name in awal and periksa
from bpt.replikasi import akun, konfig, log, mode, skema, sumber
from bpt import replikasi

CLOUD, ONPREM = "cloud", "onprem"
TARGET = {CLOUD: "sumber", ONPREM: "salinan"}
KUNCI_ISI = "bpt_isi_awal"  # default set once the change log holds a row for every existing record
KOP_RAHASIA = "SIMPAN SEKARANG, tidak ditampilkan lagi"
KUNCI_DIKETIK = "bpt_sandi_diketik:"  # + a hash of the account: default set once its password was typed
INDUK_DIKETIK = "__bpt_akun"  # not `__default`: Frappe's boot sends all of those to every Desk user
PERCOBAAN_SANDI = 3
LANGKAH_RAHASIA = ("otp_administrator", "pemilik", "admin_pertamina")  # steps that yield a secret when "dibuat"


def _tolak(teks: str):
	frappe.throw(teks, frappe.ValidationError)


def _di_publik(jalur: str) -> bool:
	"""True when the real path of `jalur` (of its nearest existing parent when it is not made yet) is inside a
	folder nginx serves: `sites/<site>/public/` (as /files/...) or `sites/assets`. A secret file there is
	world-readable whatever its mode (leak hunt 2026-10-29)."""
	jalur = os.path.abspath(jalur)
	while not os.path.lexists(jalur) and os.path.dirname(jalur) != jalur:
		jalur = os.path.dirname(jalur)
	bagian = os.path.realpath(jalur).split(os.sep)
	for i, b in enumerate(bagian):
		if b == "sites" and i + 1 < len(bagian) and (
			bagian[i + 1] == "assets" or (i + 2 < len(bagian) and bagian[i + 2] == "public")
		):
			return True
	return False


def _cek_tidak_publik(jalur: str, apa: str) -> None:
	if _di_publik(jalur):
		_tolak(f"{apa} tidak boleh di folder yang dilayani web (sites/<site>/public atau sites/assets).")


# --- mode switch ---------------------------------------------------------------------------------------------


BAWAAN_SETUP = ("Workstation Type",)  # `setup.ensure_setup` seeds these on every install: not "data"


def _ada_replika() -> list[str]:
	"""The replicated DocTypes that already hold a row (a copy starts empty and fills from the cloud), except
	what a fresh install seeds itself (`BAWAAN_SETUP`)."""
	return [dt for dt in skema.REPLIKA if dt not in BAWAAN_SETUP and frappe.get_all(dt, limit=1, pluck="name")]


def awal(peran: str) -> dict:
	"""Guard before the mode is set. `peran` is "cloud" or "onprem". Refuses (ValidationError) a site whose
	`bpt_mode` is neither unset/`tunggal` nor already the target (another mode, a typo like "Salinan "), and
	an on-prem switch of a site that already holds replicated rows. Returns `{"mode", "target", "ubah"}`."""
	if peran not in TARGET:
		_tolak(f"Peran {peran!r} tidak dikenal: pilih cloud atau onprem.")
	target = TARGET[peran]
	sekarang = konfig("bpt_mode")
	sekarang = "" if sekarang is None else sekarang
	if not isinstance(sekarang, str) or sekarang not in ("", "tunggal", target):
		_tolak(
			f"Site ini sudah punya bpt_mode {sekarang!r}. Ubah ke {target} hanya dari kosong atau tunggal; "
			"periksa site_config.json dulu."
		)
	ubah = sekarang != target
	if peran == ONPREM and ubah:
		ada = _ada_replika()
		if ada:
			_tolak(
				"Site ini sudah berisi data BPT (" + ", ".join(ada[:3]) + "). Salinan harus mulai dari site kosong: "
				"buat site baru."
			)
	return {"mode": sekarang, "target": target, "ubah": ubah}


# --- secrets ---------------------------------------------------------------------------------------------------


class Keluaran:
	"""Where the secrets of one run go. The target is decided up front (`sandi_ke` file, else the terminal if
	stdout is one, else none) and `perlu()` refuses a run that would make a secret with no target. `tambah`
	only collects; `tulis()` shows everything once, at the end."""

	def __init__(self, sandi_ke: str | None = None, layar: int | None = None):
		self.nilai: list[tuple[str, str]] = []
		self.berkas = None
		self.layar = False
		self.dibuat = False  # the probe created the file: remove it if nothing ends up in it
		if sandi_ke:
			self.berkas = self._jalur(sandi_ke)
			self.dibuat = not os.path.lexists(self.berkas)
			os.close(self._buka())  # probe: an unwritable or foreign target fails before any write
		else:
			# `layar` is the HOST's `[ -t 1 ]` (the script passes it): in Docker `exec` makes its own pty, so the
			# container's isatty() is true even for a piped run. 0 = not a terminal there; None = judge here.
			self.layar = bool(sys.stdout.isatty()) and layar != 0

	@staticmethod
	def _jalur(jalur) -> str:
		if not isinstance(jalur, str) or not jalur or "\x00" in jalur:
			_tolak("Jalur berkas rahasia tidak valid.")
		jalur = os.path.abspath(jalur)
		_cek_tidak_publik(jalur, "Berkas rahasia")
		if os.path.islink(jalur):
			_tolak("Berkas rahasia tidak boleh berupa symlink.")
		if not os.path.isdir(os.path.dirname(jalur)):
			_tolak("Folder berkas rahasia tidak ada.")
		return jalur

	def _buka(self) -> int:
		"""Open the target (append, no symlink, 0600 when created) and judge the open fd itself: a regular file
		of ours with mode 0600, whatever its size. No check-then-open race on the path, no chmod of anyone's file."""
		try:
			fd = os.open(self.berkas, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
		except OSError:
			_tolak("Berkas rahasia tidak bisa ditulis.")
		st = os.fstat(fd)
		if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o600:
			os.close(fd)
			_tolak("Berkas rahasia harus berkas biasa milik Anda dengan mode 0600: pakai berkas lain.")
		return fd

	def bersih(self) -> None:
		"""Remove the probe's empty file when this run created it and wrote nothing to it."""
		if self.berkas and self.dibuat and os.path.lexists(self.berkas):
			with suppress(OSError):
				if os.lstat(self.berkas).st_size == 0:
					os.remove(self.berkas)

	def ada_target(self) -> bool:
		return bool(self.berkas or self.layar)

	def perlu(self, ada_rahasia: bool) -> None:
		"""Refuse, before any write, a run that would make a secret with nowhere safe to show it."""
		if ada_rahasia and not self.ada_target():
			_tolak(
				"Sandi dan kunci baru harus ditampilkan di terminal atau ditulis ke berkas: jalankan dari terminal, "
				"atau beri SANDI_KE=<berkas>. Tidak ada yang dibuat."
			)

	def tambah(self, label: str, nilai: str) -> None:
		self.nilai.append((label, nilai))

	def tulis(self) -> None:
		if not self.nilai:
			return
		baris = [f"{label}: {nilai}" for label, nilai in self.nilai]
		if self.berkas:
			# appended, never truncated: a file left by an earlier run keeps its secrets. 0600 from the start.
			kop = f"# {KOP_RAHASIA} | {frappe.local.site} | {frappe.utils.now()}"
			with os.fdopen(self._buka(), "a") as f:
				f.write(kop + "\n" + "\n".join(baris) + "\n")
			self.dibuat = False
			print(f"Rahasia baru ditulis ke {self.berkas} (0600). Simpan lalu hapus berkasnya.")
		else:
			print(f"\n===== {KOP_RAHASIA} =====")
			print("\n".join(baris))
			# an OTP key typed by hand was slow (Abel 2026-10-31): its QR goes beside it, on the terminal only
			for label, nilai in self.nilai:
				if label.endswith(" OTP (uri)"):
					print(f"\nScan dengan aplikasi OTP: {label.removesuffix(' (uri)')}")
					print(_qr_teks(nilai))
			print("=" * (12 + len(KOP_RAHASIA)))
		self.nilai = []


def _qr_teks(uri: str) -> str:
	"""A QR code for a terminal: two modules per character cell (upper half block), black on white set by ANSI
	colours, so it scans on a dark or a light terminal. pyqrcode is Frappe's own dependency (its 2FA QR)."""
	import pyqrcode

	baris = pyqrcode.create(uri, error="M").text(quiet_zone=2).splitlines()
	if len(baris) % 2:
		baris.append("0" * len(baris[0]))
	warna = {"1": 16, "0": 231}  # dark module, light module (256-colour black and white)
	keluar = []
	for atas, bawah in zip(baris[::2], baris[1::2], strict=True):
		sel = (f"\x1b[38;5;{warna[a]}m\x1b[48;5;{warna[b]}m▀" for a, b in zip(atas, bawah, strict=True))
		keluar.append("".join(sel) + "\x1b[0m")
	return "\n".join(keluar)


def _rahasia(sandi_ke: str | None = None, layar: int | None = None) -> Keluaran:
	return Keluaran(sandi_ke, layar)


# --- input -----------------------------------------------------------------------------------------------------


def _surel(nilai, aksi: str) -> str:
	"""A normalised address; Administrator and Guest are a ValidationError here (bench only, so no audit)."""
	if isinstance(nilai, str) and nilai.strip().lower() in ("administrator", "guest"):
		_tolak("Email tidak boleh akun bawaan (Administrator atau Guest).")
	return akun._email(nilai, aksi)


def _cek_developer(dev: str) -> None:
	"""An existing developer account must already be an enabled System Manager (same rule on both servers)."""
	if frappe.db.exists("User", dev):
		roles = akun.peran_user(dev)
		if akun.SYSMAN not in roles or frappe.db.get_value("User", dev, ["enabled", "user_type"]) != (1, "System User"):
			_tolak(f"{dev} sudah ada tapi bukan akun System Manager aktif. Pakai email lain.")


def _cek_admin(adm: str) -> bool:
	"""An existing Admin Pertamina account must already be an enabled one (never promoted or taken over); returns
	whether it exists. Same rule on both servers."""
	if not frappe.db.exists("User", adm):
		return False
	aktif = frappe.db.get_value("User", adm, ["enabled", "user_type"]) == (1, "System User")
	if akun.ADMIN not in akun.peran_user(adm) or not aktif:
		_tolak(f"{adm} sudah ada tapi bukan Admin Pertamina aktif. Pakai email lain.")
	return True


def _normal(developer, pemilik, replikasi_email, token_ke, admin=None) -> dict:
	"""Validate every input and every existing account it names; read only. Raises ValidationError."""
	if mode() != "sumber":
		_tolak("bpt.pasang.cloud hanya untuk site dengan bpt_mode sumber.")
	dev = _surel(developer, "pasang")
	adm = None
	if admin:
		adm = _surel(admin, "pasang")
		if adm == dev:
			_tolak("Email developer dan Admin Pertamina harus berbeda.")
	baris, dipakai, perusahaan = [], {dev, *([adm] if adm else [])}, set()
	if pemilik is not None and not isinstance(pemilik, (list, tuple)):
		_tolak("Daftar pemilik harus berupa list.")
	for r in pemilik or []:
		if not isinstance(r, dict):
			_tolak("Setiap baris pemilik harus berisi company, bpt, email.")
		company, bpt, email = r.get("company"), r.get("bpt"), _surel(r.get("email"), "pasang")
		nama = akun._nama(r["nama"]) if r.get("nama") else None
		if not isinstance(company, str) or not frappe.db.exists("Company", company):
			_tolak(f"Perusahaan {company!r} tidak ada.")
		if not isinstance(bpt, str) or frappe.db.get_value("Plant Floor", bpt, "company") != company:
			_tolak(f"BPT {bpt!r} bukan milik {company}.")
		if company in perusahaan:
			_tolak(f"Perusahaan {company} muncul lebih dari sekali.")
		if email in dipakai:
			_tolak(f"Email {email} dipakai dua kali.")
		perusahaan.add(company)
		dipakai.add(email)
		baris.append({"company": company, "bpt": bpt, "email": email, "nama": nama})
	# an existing account must already be what the step would make
	_cek_developer(dev)
	for r in baris:
		r["ada"] = False
		if frappe.db.exists("User", r["email"]):
			roles = akun.peran_user(r["email"])
			if peran.PEMILIK not in roles or roles - {peran.PEMILIK, peran.MAX} or akun.dibuat_pemilik(r["email"]):
				_tolak(f"{r['email']} sudah ada tapi bukan pemilik BPT. Pakai email lain.")
			if frappe.db.get_value("User", r["email"], ["enabled", "user_type"]) != (1, "System User"):
				_tolak(f"{r['email']} sudah ada tapi tidak aktif.")
			izin = frappe.get_all(
				"User Permission", filters={"user": r["email"], "allow": "Company"}, pluck="for_value"
			)
			if set(izin) - {r["company"]}:
				_tolak(f"{r['email']} sudah menjadi pemilik perusahaan lain.")
			r["ada"], r["izin"] = True, r["company"] in izin
	site = frappe.local.site
	repl = {"ada": bool(frappe.get_all("Has Role", {"role": replikasi.PERAN, "parenttype": "User"}, limit=1))}
	if not repl["ada"]:
		repl["email"] = akun._email(replikasi_email or f"replikasi@{site}", "pasang")
		repl["token"] = os.path.abspath(token_ke or frappe.get_site_path("private", "bpt_replikasi.token"))
		_cek_tidak_publik(repl["token"], "Berkas token")
		if repl["email"] in dipakai or frappe.db.exists("User", repl["email"]):
			_tolak(f"{repl['email']} sudah ada. Pakai REPLIKASI_EMAIL lain.")
		if os.path.lexists(repl["token"]):
			_tolak(f"Berkas token {repl['token']} sudah ada: tidak ditimpa. Pakai TOKEN_KE lain.")
		if not os.access(os.path.dirname(repl["token"]), os.W_OK | os.X_OK):
			_tolak("Folder berkas token tidak ada atau tidak bisa ditulis.")
	return {"dev": dev, "pemilik": baris, "repl": repl, "admin": adm, "admin_ada": bool(adm) and _cek_admin(adm)}


def _enrol(user: str) -> bool:
	from frappe.twofactor import get_default

	return bool(get_default(f"{user}_otplogin"))


def _enrol_admin() -> bool:
	return _enrol("Administrator")


def _sudah_isi() -> bool:
	# read from the table, not the defaults cache: a rolled-back `_check` must not see a stale hit
	return bool(frappe.db.get_value("DefaultValue", {"parent": "__default", "defkey": KUNCI_ISI}, "defvalue"))


def _rencana(norm: dict, lewati=()) -> list[dict]:
	"""The steps a run would take, from state alone (no writes). `lewati` names steps a `_check` must not run
	(they commit): a step that would be made then reads "dilewati"."""

	def baris(langkah, target, hasil, catatan=""):
		if hasil == "dibuat" and langkah in lewati:
			hasil, catatan = "dilewati", "dilewati (uji)"
		return {"langkah": langkah, "target": target, "hasil": hasil, "catatan": catatan}

	terisi = _sudah_isi()
	rencana = [
		baris(
			"isi_log",
			"Log Replikasi",
			"sudah" if terisi else "dibuat",
			"" if terisi else "catatan awal untuk data yang sudah ada",
		),
		baris("otp_administrator", "Administrator", "sudah" if _enrol_admin() else "dibuat"),
		baris("developer", norm["dev"], "sudah" if frappe.db.exists("User", norm["dev"]) else "dibuat"),
	]
	if not norm["pemilik"]:
		rencana.append(
			baris("pemilik", "-", "dilewati", "tidak ada daftar pemilik (belum ada BPT? isi PEMILIK lalu ulangi)")
		)
	for r in norm["pemilik"]:
		if not r["ada"]:
			rencana.append(baris("pemilik", r["email"], "dibuat", r["company"]))
		elif not r["izin"]:
			rencana.append(baris("izin_pemilik", r["email"], "dibuat", "izin perusahaan dipasang; sandi tidak diberi ulang"))
		else:
			rencana.append(baris("pemilik", r["email"], "sudah", r["company"]))
	if norm["admin"]:
		if not norm["admin_ada"]:
			_login_admin()  # refused before anything is written
		rencana.append(
			baris("admin_pertamina", norm["admin"], "sudah", "")
			if norm["admin_ada"]
			else baris("admin_pertamina", norm["admin"], "dibuat", "Setelan Akses: login cloud Admin Pertamina menyala")
		)
	repl = norm["repl"]
	rencana.append(
		baris("replikasi", "-", "sudah") if repl["ada"] else baris("replikasi", repl["email"], "dibuat")
	)
	return rencana


def _rencana_cloud(
	developer, pemilik=None, replikasi_email=None, token_ke=None, lewati=(), admin=None
) -> list[dict]:
	"""Read-only planner of `cloud`: validates, then lists the steps with what each would do."""
	return _rencana(_normal(developer, pemilik, replikasi_email, token_ke, admin), lewati)


def _login_admin() -> None:
	"""Setelan Akses: Admin Pertamina signs in on the cloud by its `login` switch, on by default while on-prem is
	pending (`akses.bawaan()`, Abel 2026-11-24; off on a cloud with a copy connected). Nothing is switched here: a
	`login` that is off (a System Manager's choice, or a copy connected) stops the run in the planner, before any
	write, instead of being turned back on. Read only."""
	from bpt import akses  # akses imports akun, which pasang imports

	akses.lupa()
	if akses.ada_salinan():  # the cloud refuses Pertamina's roles whatever is stored (akun._tanpa_login, RISK 1)
		frappe.throw("Cloud ini sudah tersambung ke on-prem: Admin Pertamina dibuat di on-prem (make setup-onprem).")
	if not akses.peran_boleh(akun.ADMIN, "login"):
		frappe.throw(
			"Login cloud Admin Pertamina dimatikan di Setelan Akses. Nyalakan dulu di Developer > Setelan Akses, "
			"lalu jalankan ulang."
		)


# --- cloud -----------------------------------------------------------------------------------------------------


def _isi_log() -> str:
	"""Give every existing record of a replicated DocType a Log Replikasi row it lacks (the change log starts
	empty on a site that had data before it became the cloud), then remember it was done."""
	jumlah = 0
	for dt in skema.REPLIKA:
		ada = set(frappe.get_all("Log Replikasi", {"ref_doctype": dt}, pluck="nama"))
		kurang = sorted(set(frappe.get_all(dt, pluck="name")) - ada)
		log.catat_banyak(dt, kurang)
		jumlah += len(kurang)
	frappe.db.set_default(KUNCI_ISI, "1")
	return f"{jumlah} catatan"


def _buat_user(email: str, nama: str | None, roles: list[str]) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": nama or email.split("@")[0],
			"user_type": "System User",
			"send_welcome_email": 0,
			"roles": [{"role": r} for r in roles],
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def cloud(
	developer: str,
	pemilik: list | None = None,
	replikasi_email: str | None = None,
	token_ke: str | None = None,
	sandi_ke: str | None = None,
	layar: int | None = None,
	_lewati: tuple = (),
	admin: str | None = None,
) -> dict:
	"""Bench only: first-time accounts of the cloud (mode sumber). Order: validate, plan, check the secrets'
	target, fill the change log, Administrator's OTP, the developer, the owners, the first Admin Pertamina (optional
	`admin`, ADMIN_EMAIL, like `onprem`; Abel 2026-11-24: only while its Setelan Akses `login` is on, the default
	while on-prem is pending; `_login_admin` refuses the run in the planner otherwise), the replication user. Returns `{"langkah": [{"langkah", "target", "hasil", "catatan"}]}`;
	secrets go to `Keluaran` only. `_lewati` is for `_check` (steps that commit)."""
	norm = _normal(developer, pemilik, replikasi_email, token_ke, admin)
	rencana = _rencana(norm, _lewati)
	out = _rahasia(sandi_ke, layar)
	hasil = {(s["langkah"], s["target"]): s for s in rencana}
	try:
		out.perlu(any(s["langkah"] in LANGKAH_RAHASIA and s["hasil"] == "dibuat" for s in rencana))
		s = hasil[("isi_log", "Log Replikasi")]
		if s["hasil"] == "dibuat":
			s["catatan"] = _isi_log()
		s = hasil[("otp_administrator", "Administrator")]
		if s["hasil"] == "dibuat":
			otp = akun.reset_otp("Administrator")
			out.tambah("Administrator OTP (uri)", otp["uri"])
			out.tambah("Administrator OTP (kunci)", otp["kunci"])
		s = hasil[("developer", norm["dev"])]
		if s["hasil"] == "dibuat":
			_buat_user(norm["dev"], None, [akun.SYSMAN])  # no password until `sandi_akhir`: it cannot sign in before
		for r in norm["pemilik"]:
			s = hasil.get(("pemilik", r["email"])) or hasil[("izin_pemilik", r["email"])]
			if s["hasil"] != "dibuat":
				continue
			nama = r["email"] if r["ada"] else _buat_user(r["email"], r["nama"], [peran.PEMILIK])
			peran.atur(nama, r["company"])
			if not r["ada"]:
				out.tambah(f"Sandi sementara {nama}", akun.beri_sandi_sementara(nama))
		if norm["admin"] and hasil[("admin_pertamina", norm["admin"])]["hasil"] == "dibuat":
			_login_admin()
			out.tambah(f"Sandi sementara {norm['admin']}", akun.buat_admin(norm["admin"]))
		repl = norm["repl"]
		s = hasil[("replikasi", "-" if repl["ada"] else repl["email"])]
		if s["hasil"] == "dibuat":
			# buat_klien commits, and its token goes to its own file. Commit first and show our secrets now: they
			# belong to accounts that exist for good, and a failure inside buat_klien must not lose them. A
			# failure before this point shows nothing: bench rolls those accounts back.
			frappe.db.commit()
			out.tulis()
			sumber.buat_klien(repl["email"], repl["token"])
			s["catatan"] = f"token ditulis ke {repl['token']} (0600)"
		out.tulis()
	finally:
		out.bersih()
	return {"langkah": rencana}


# --- on-prem ---------------------------------------------------------------------------------------------------


def _klien_ok() -> bool:
	"""True when the replication client config constructs. Only a broken config (`ConfigSalinan`) is "no"."""
	from bpt.replikasi import salinan

	try:
		salinan.Klien()
	except salinan.ConfigSalinan:
		return False
	return True


def _normal_onprem(developer, admin, salinan_nanti) -> dict:
	"""Validate every input and every existing account it names; read only. Raises ValidationError."""
	if mode() != "salinan":
		_tolak("bpt.pasang.onprem hanya untuk site dengan bpt_mode salinan.")
	dev, adm = _surel(developer, "pasang"), _surel(admin, "pasang")
	if dev == adm:
		_tolak("Email developer dan Admin Pertamina harus berbeda.")
	_cek_developer(dev)
	adm_ada = _cek_admin(adm)
	klien = _klien_ok()
	if not klien and not salinan_nanti:
		_tolak(
			"Konfigurasi klien replikasi (bpt_salinan_*) belum lengkap atau salah. Isi dulu, "
			"atau jalankan dengan SALINAN_NANTI=1 bila tahap berikutnya (P4) belum siap."
		)
	return {"dev": dev, "admin": adm, "admin_ada": adm_ada, "klien": klien}


def _rencana_onprem(norm: dict) -> list[dict]:
	def baris(langkah, target, hasil, catatan=""):
		return {"langkah": langkah, "target": target, "hasil": hasil, "catatan": catatan}

	klien = baris("klien", "-", "ok")
	if not norm["klien"]:
		klien = baris("klien", "-", "dilewati", "konfigurasi klien (bpt_salinan_*) menunggu tahap P4")
	return [
		baris("developer", norm["dev"], "sudah" if frappe.db.exists("User", norm["dev"]) else "dibuat"),
		baris("admin_pertamina", norm["admin"], "sudah" if norm["admin_ada"] else "dibuat"),
		klien,
	]


def onprem(
	developer: str, admin: str, sandi_ke: str | None = None, salinan_nanti: int = 0, layar: int | None = None
) -> dict:
	"""Bench only: first-time accounts of the on-prem copy (mode salinan). Order: validate (the client config
	included), plan, check the secrets' target, the developer, the first Admin Pertamina. Returns
	`{"langkah": [...]}`; secrets go to `Keluaran` only. The copy's data arrives from the cloud, so nothing is
	seeded here; the replication gate, certificates and `bpt_replikasi_klien` stay P4. Nothing commits: bench does."""
	norm = _normal_onprem(developer, admin, salinan_nanti)
	rencana = _rencana_onprem(norm)
	out = _rahasia(sandi_ke, layar)
	try:
		out.perlu(any(s["langkah"] in LANGKAH_RAHASIA and s["hasil"] == "dibuat" for s in rencana))
		for s in rencana:
			if s["hasil"] != "dibuat":
				continue
			if s["langkah"] == "developer":
				_buat_user(norm["dev"], None, [akun.SYSMAN])  # no password until `sandi_akhir`
			elif s["langkah"] == "admin_pertamina":
				out.tambah(f"Sandi sementara {norm['admin']}", akun.buat_admin(norm["admin"]))
		out.tulis()
	finally:
		out.bersih()
	return {"langkah": rencana}


# --- typed passwords ---------------------------------------------------------------------------------------------


def _kunci_diketik(user: str) -> str:
	# a hash: DefaultValue.defkey is 140 characters, like the e-mail alone
	return KUNCI_DIKETIK + hashlib.sha1(user.encode()).hexdigest()[:32]


def _sudah_diketik(user: str) -> bool:
	# from the table, like `_sudah_isi`: a rolled-back `_check` must not see a stale hit
	# and only with a stored password: a developer deleted and made again under the same e-mail is asked again
	ada = frappe.db.get_value("DefaultValue", {"parent": INDUK_DIKETIK, "defkey": _kunci_diketik(user)}, "defvalue")
	return bool(ada) and bool(
		frappe.db.sql("select 1 from `__Auth` where doctype='User' and name=%s and fieldname='password'", user)
	)


def _tanya(label: str) -> str:
	return getpass.getpass(label)


def _ketik_sandi(user: str) -> str | None:
	"""The password typed for `user`, or None when skipped (empty, Ctrl-D) or wrong `PERCOBAAN_SANDI` times."""
	for _ in range(PERCOBAAN_SANDI):
		try:
			pwd = _tanya(f"Sandi baru {user} (kosong = lewati): ")
			if not pwd:
				return None
			if pwd != _tanya("Ulangi sandi: "):
				print("Tidak sama, ulangi.")
				continue
		except EOFError:
			return None
		lemah = akun.sandi_lemah(user, pwd)
		if not lemah:
			return pwd
		print(lemah)
	return None


def sandi_akhir(developer: str, sandi_ke: str | None = None, layar: int = 0) -> dict:
	"""Bench only, the last step of a setup: asks a person for Administrator's and the developer's passwords with
	a hidden prompt on the terminal itself, nothing on a command line, in an environment variable or in a log. An
	account whose password was typed before is not asked again. Each one commits on its own, so Ctrl-C keeps what
	was typed. No terminal (`layar` 0, the host's `[ -t 0 ] && [ -t 1 ]`; or no TTY here: Docker's `exec -T`): nothing
	is asked, the accounts stay "belum" and a rerun from a terminal finishes them, because getpass would otherwise
	fall back to reading stdin with the echo on. Until then the developer has no password, so it cannot sign in.
	The developer gets its OTP here, once it has a password (`akun.daftar_otp_bench`). Returns `{"sudah": [...], "diketik": [...], "belum": [...]}`."""
	if mode() not in TARGET.values():
		_tolak("bpt.pasang.sandi_akhir hanya untuk site dengan bpt_mode sumber atau salinan.")
	dev = _surel(developer, "pasang")
	_cek_developer(dev)
	if not frappe.db.exists("User", dev):
		_tolak(f"Akun {dev} belum ada: jalankan make setup dulu.")
	hasil = {"sudah": [], "diketik": [], "belum": []}
	akun_ini = ("Administrator", dev)
	boleh = bool(layar) and sys.stdin.isatty() and sys.stdout.isatty()
	out = _rahasia(sandi_ke, 1 if boleh else 0) if boleh else None
	try:
		for user in akun_ini:
			if _sudah_diketik(user):
				hasil["sudah"].append(user)
				continue
			try:
				pwd = _ketik_sandi(user) if boleh else None
			except KeyboardInterrupt:
				print("\nDibatalkan: yang sudah diketik tersimpan.")
				pwd, boleh = None, False
			if not pwd:
				hasil["belum"].append(user)
				continue
			akun.setel_sandi_bench(user, pwd)
			frappe.db.set_default(_kunci_diketik(user), "1", INDUK_DIKETIK)
			if user != "Administrator" and not _enrol(user):
				otp = akun.daftar_otp_bench(user)
				akun.audit("otp_bench", user, kunci_baru=True)
				out.tambah(f"{user} OTP (uri)", otp["uri"])
				out.tambah(f"{user} OTP (kunci)", otp["kunci"])
			# shown before the commit: a failed write rolls this account back and a rerun asks again
			out.tulis()
			frappe.db.commit()
			hasil["diketik"].append(user)
	finally:
		if out:
			out.bersih()
	return hasil


def sandi_belum(developer: str) -> list[str]:
	"""The accounts whose password was not typed yet: what the script turns into BELUM and exit 3."""
	return [u for u in ("Administrator", _surel(developer, "pasang")) if not _sudah_diketik(u)]


# --- verification ----------------------------------------------------------------------------------------------


def _konfig_site() -> dict:
	"""The site's own site_config.json, read from the file (not common_site_config.json, not the merged
	`frappe.conf`), with `konfig_uji` overrides on top (None = unset)."""
	import json

	try:
		with open(frappe.get_site_path("site_config.json")) as f:
			dasar = json.load(f)
	except (OSError, ValueError):
		dasar = {}
	dasar.update({k: v for k, v in replikasi._UJI.items() if v is not None})
	return dasar


def periksa(peran: str, salinan_nanti: int = 0) -> dict:
	"""State assertions after a setup: raises ValidationError listing every failure, else returns
	`{"ok": [...], "belum": [...]}` (`belum` = what the next phase still has to set)."""
	if peran not in TARGET:
		_tolak(f"Peran {peran!r} tidak dikenal: pilih cloud atau onprem.")
	target = TARGET[peran]
	ok, gagal, belum = [], [], []

	def cek(benar: bool, teks: str):
		(ok if benar else gagal).append(teks)

	cek(konfig("bpt_mode") == target, f"bpt_mode tepat {target}")
	salah = [
		k for k, v in akun.setelan_2fa(target).items() if frappe.db.get_single_value("System Settings", k) != v
	]
	cek(not salah, "setelan 2FA terpasang" + (f" (belum: {', '.join(salah)})" if salah else ""))
	# a converted tunggal site may still hold accounts of the other side and the demo password. On the cloud
	# "forbidden" follows Setelan Akses `login` (akun.terlarang): a Pertamina account whose switch is on is the
	# cloud's own (ADMIN_EMAIL's first Admin Pertamina), one whose switch is off still fails here
	terlarang = sorted(
		u for u in frappe.get_all("User", {"enabled": 1}, pluck="name") if akun.user_terlarang(u)
	)
	cek(not terlarang, "tidak ada akun aktif dengan peran terlarang untuk mode ini" + (f" ({', '.join(terlarang[:5])})" if terlarang else ""))
	cek("bpt_demo_sandi" not in _konfig_site(), "bpt_demo_sandi tidak ada di site_config.json site ini")
	cek("ADMIN_PASSWORD" not in os.environ, "ADMIN_PASSWORD tidak ada di environment proses bench")
	pengelola = frappe.get_all(
		"Has Role", {"role": akun.SYSMAN, "parenttype": "User", "parent": ("not in", ("Administrator", "Guest"))},
		pluck="parent",
	)
	if peran == CLOUD:
		pengelola = [u for u in pengelola if frappe.db.get_value("User", u, "enabled") and replikasi.PERAN not in akun.peran_user(u)]
		cek(bool(pengelola), "ada akun developer (System Manager) selain Administrator")
		cek(_enrol_admin(), "OTP Administrator terdaftar")
		cek(
			bool(frappe.get_all("Has Role", {"role": replikasi.PERAN, "parenttype": "User"}, limit=1)),
			"akun replikasi ada",
		)
		for u in frappe.get_all("Has Role", {"role": modul_peran.PEMILIK, "parenttype": "User"}, pluck="parent"):
			izin = sorted(frappe.get_all("User Permission", {"user": u, "allow": "Company"}, pluck="for_value"))
			cek(len(izin) == 1, f"pemilik {u} punya tepat satu izin perusahaan")
			if len(izin) == 1:
				lain = [
					pf
					for pf in frappe.get_all("User Permission", {"user": u, "allow": "Plant Floor"}, pluck="for_value")
					if frappe.db.get_value("Plant Floor", pf, "company") != izin[0]
				]
				cek(not lain, f"izin BPT pemilik {u} hanya dari perusahaannya")
		for kunci in ("bpt_replikasi_gerbang", "bpt_replikasi_klien"):
			if not frappe.conf.get(kunci):
				belum.append(f"{kunci} (tahap berikutnya)")
	else:
		cek(
			any(frappe.db.get_value("User", u, "enabled") for u in pengelola),
			"ada akun developer (System Manager) selain Administrator",
		)
		admin = frappe.get_all("Has Role", {"role": akun.ADMIN, "parenttype": "User"}, pluck="parent")
		cek(any(frappe.db.get_value("User", u, "enabled") for u in admin), "ada Admin Pertamina aktif")
		if _klien_ok():
			ok.append("konfigurasi klien replikasi terbaca")
		elif salinan_nanti:
			belum.append("konfigurasi klien replikasi (bpt_salinan_*) belum lengkap")
		else:
			gagal.append("konfigurasi klien replikasi (bpt_salinan_*) belum lengkap atau salah")
	if gagal:
		_tolak("Pemeriksaan gagal:\n- " + "\n- ".join(gagal))
	return {"ok": ok, "belum": belum}


# --- self-check ------------------------------------------------------------------------------------------------


def _check():
	"""Self-check, rolled back and never committing: `bench --site cloud.localhost execute bpt.pasang._check`.
	`awal` runs on any site; the account part by the site's real mode (a mode without a part is refused, so a
	new mode cannot pass unchecked)."""
	_check_awal()
	asli = frappe.conf.get("bpt_mode")
	bagian = {"sumber": _check_cloud, "salinan": _check_onprem}.get(asli)
	assert bagian, f"pasang._check has no part for bpt_mode {asli!r}"
	bagian()
	print("pasang._check: ok")


def _ditolak(fn, jenis=frappe.ValidationError) -> str:
	try:
		fn()
	except jenis as e:
		return str(e)
	raise AssertionError("expected a refusal")


def _check_awal():
	for peran_ in (CLOUD, ONPREM):
		for ganjil in ("salinan", "Salinan ", "sumber", "typo", "Sumber"):
			if ganjil == TARGET[peran_]:
				continue
			with replikasi.konfig_uji(bpt_mode=ganjil):
				_ditolak(lambda p=peran_: awal(p))
	with replikasi.konfig_uji(bpt_mode="tunggal"):
		assert awal(CLOUD) == {"mode": "tunggal", "target": "sumber", "ubah": True}
	with replikasi.konfig_uji(bpt_mode=None):
		assert awal(CLOUD)["ubah"] is True and awal(CLOUD)["mode"] == ""
	with replikasi.konfig_uji(bpt_mode="sumber"):
		assert awal(CLOUD) == {"mode": "sumber", "target": "sumber", "ubah": False}
	with replikasi.konfig_uji(bpt_mode="salinan"):
		assert awal(ONPREM)["ubah"] is False  # already the target: no empty-site rule
	# a fresh install holds the Workstation Types setup seeds: not data. A Plant Floor is.
	assert "Workstation Type" not in _ada_replika()
	if frappe.get_all("Plant Floor", limit=1):
		assert "Plant Floor" in _ada_replika()
		with replikasi.konfig_uji(bpt_mode="tunggal"):
			_ditolak(lambda: awal(ONPREM))
	asli_replika = skema.REPLIKA
	skema.REPLIKA = {"Workstation Type": asli_replika["Workstation Type"]}  # the empty-copy case, no rows deleted
	try:
		with replikasi.konfig_uji(bpt_mode="tunggal"):
			assert awal(ONPREM) == {"mode": "tunggal", "target": "salinan", "ubah": True}
	finally:
		skema.REPLIKA = asli_replika
	_ditolak(lambda: awal("lain"))
	assert not [
		f for f in getattr(frappe, "whitelisted", []) if getattr(f, "__module__", "") == "bpt.pasang"
	], "bpt.pasang must not be whitelisted"


def _tambah_peran_sql(user: str, role: str) -> None:
	"""Give `user` a Has Role row without any hook (like e2e check 6): the way a converted site keeps a role."""
	frappe.get_doc(
		{"doctype": "Has Role", "name": frappe.generate_hash(length=10), "parent": user, "parenttype": "User",
		 "parentfield": "roles", "role": role}
	).db_insert()


def _check_aman(tmp: str) -> None:
	"""Shared by both parts: the secret files may not sit where nginx serves them, and `periksa`'s two
	converted-site rules (a role the mode forbids, `bpt_demo_sandi`)."""
	pub = os.path.join(tmp, "bench", "sites", "x.localhost", "public")
	os.makedirs(pub)
	os.makedirs(os.path.join(tmp, "bench", "sites", "assets"))
	os.makedirs(os.path.join(tmp, "bench", "sites", "x.localhost", "private"))
	assert _di_publik(os.path.join(pub, "s.txt")) and _di_publik(os.path.join(pub, "baru", "dalam", "s.txt"))
	assert _di_publik(os.path.join(tmp, "bench", "sites", "assets", "s.txt"))
	assert not _di_publik(os.path.join(tmp, "bench", "sites", "x.localhost", "private", "s.txt"))
	assert not _di_publik(os.path.join(tmp, "s.txt"))
	_ditolak(lambda: Keluaran(os.path.join(pub, "s.txt")))
	assert not os.path.lexists(os.path.join(pub, "s.txt"))
	os.symlink(pub, os.path.join(tmp, "ke-publik"))  # a link into public/ is judged by its real path
	_ditolak(lambda: Keluaran(os.path.join(tmp, "ke-publik", "s.txt")))
	assert _di_publik(frappe.get_site_path("public", "s.txt"))
	# periksa: a user with a role of the other side, and the demo password in the site's own config
	u = "terlarang.cek@contoh.invalid"
	frappe.get_doc(
		{"doctype": "User", "email": u, "first_name": "T", "send_welcome_email": 0, "roles": [{"role": akun.SYSMAN}]}
	).insert(ignore_permissions=True)
	frappe.db.savepoint("pasang_terlarang")
	if mode() == "sumber":
		from bpt import akses

		akses._tulis(akses.BAWAAN_ONPREM)  # once on-prem is installed the cloud refuses Pertamina's roles
	_tambah_peran_sql(u, "Pertamina" if mode() == "sumber" else modul_peran.PEMILIK)
	assert akun.user_terlarang(u)
	teks = _ditolak(lambda: periksa("cloud" if mode() == "sumber" else "onprem", salinan_nanti=1))
	assert "peran terlarang" in teks, teks  # periksa lists only the first 5 names
	if mode() == "sumber":
		# at the defaults (Pertamina's `login` on, on-prem pending) a Pertamina account is the cloud's own (Abel
		# 2026-11-24)
		akses._tulis(akses.BAWAAN)
		# with a copy connected (cloud.localhost's two-site setup has one) Pertamina stays refused whatever is stored
		# (leak hunt RISK 1); without one it is the cloud's own
		with replikasi.konfig_uji(bpt_replikasi_klien={"klien@contoh.invalid": {}}):
			assert akun.user_terlarang(u), "a connected copy left a Pertamina account on the cloud"
		with replikasi.konfig_uji(bpt_replikasi_klien=None):
			assert not akun.user_terlarang(u)
			try:
				periksa("cloud", salinan_nanti=1)
			except frappe.ValidationError as e:
				assert "peran terlarang" not in str(e), str(e)
	frappe.db.rollback(save_point="pasang_terlarang")
	if mode() == "sumber":
		from bpt import akses

		akses.lupa()
	with replikasi.konfig_uji(bpt_demo_sandi="x"):
		teks = _ditolak(lambda: periksa("cloud" if mode() == "sumber" else "onprem", salinan_nanti=1))
		assert "bpt_demo_sandi" in teks, teks
	os.environ["ADMIN_PASSWORD"] = "x"
	try:
		teks = _ditolak(lambda: periksa("cloud" if mode() == "sumber" else "onprem", salinan_nanti=1))
		assert "ADMIN_PASSWORD" in teks, teks
	finally:
		del os.environ["ADMIN_PASSWORD"]


def _check_sandi(dev: str) -> None:
	"""`sandi_akhir` with a faked terminal and faked prompts: `dev` exists, with no password. Rolled back by the
	caller; commits are faked, Administrator's real password is only ever written inside this transaction."""
	import io

	class _Tty(io.StringIO):
		def isatty(self):
			return True

	bagus = "Kuda-Merah-Lompat-92"
	asli_in, asli_out, asli_tanya, asli_komit = sys.stdin, sys.stdout, globals()["_tanya"], frappe.db.commit
	jawaban, ditanya = [], []

	def tanya(label):
		ditanya.append(label)
		j = jawaban.pop(0)
		if isinstance(j, BaseException):
			raise j
		return j

	def sandi_ok(u, pwd):
		from frappe.utils.password import check_password

		try:
			check_password(u, pwd)
			return True
		except frappe.AuthenticationError:
			return False

	globals()["_tanya"] = tanya
	frappe.db.commit = lambda *a, **k: None
	sys.stdin = _Tty()
	sys.stdout = layar = _Tty()
	try:
		frappe.db.delete("DefaultValue", {"parent": INDUK_DIKETIK, "defkey": ("like", KUNCI_DIKETIK + "%")})
		# no terminal: nothing asked, nothing set, both "belum"
		h = sandi_akhir(dev, layar=0)
		assert h == {"sudah": [], "diketik": [], "belum": ["Administrator", dev]} and not ditanya, h
		sys.stdin = io.StringIO()  # the host says terminal, stdin is none (`exec -T`): getpass would echo
		h = sandi_akhir(dev, layar=1)
		assert h["belum"] == ["Administrator", dev] and not ditanya, h
		sys.stdin = _Tty()
		# skip Administrator; the developer: not the same, weak, then good
		jawaban[:] = ["", "A-Beda-Satu-11", "A-Beda-Dua-22", "pendek", "pendek", bagus, bagus]
		h = sandi_akhir(dev, layar=1)
		assert h == {"sudah": [], "diketik": [dev], "belum": ["Administrator"]}, h
		assert sandi_ok(dev, bagus) and not jawaban
		assert not frappe.db.get_value("User", dev, akun.FIELD_SANDI)
		keluar = layar.getvalue()
		assert bagus not in keluar and bagus not in str(h), "a typed password reached the output"
		assert _enrol(dev) and keluar.count(f"{dev} OTP (kunci)") == 1, keluar
		assert keluar.count(f"Scan dengan aplikasi OTP: {dev} OTP") == 1 and "▀" in keluar, "no QR beside the key"
		assert _kunci_diketik(dev) not in frappe.defaults.get_defaults(), "the marker would reach every boot"
		assert sandi_belum(dev) == ["Administrator"]
		# a rerun does not ask the developer again and issues no second OTP; Ctrl-C keeps what was typed
		layar.truncate(0)
		layar.seek(0)
		jawaban[:] = [KeyboardInterrupt()]
		h = sandi_akhir(dev, layar=1)
		assert h == {"sudah": [dev], "diketik": [], "belum": ["Administrator"]}, h
		assert "OTP" not in layar.getvalue()
		# Administrator: three wrong tries end as "belum", Ctrl-D too, then typed; then nothing is asked
		jawaban[:] = ["a", "b", "a", "b", "a", "b"]
		assert sandi_akhir(dev, layar=1)["belum"] == ["Administrator"] and not jawaban
		jawaban[:] = [EOFError()]
		assert sandi_akhir(dev, layar=1)["belum"] == ["Administrator"] and not jawaban
		jawaban[:] = [bagus, bagus]
		assert sandi_akhir(dev, layar=1)["diketik"] == ["Administrator"] and sandi_ok("Administrator", bagus)
		del ditanya[:]
		assert sandi_akhir(dev, layar=1) == {"sudah": ["Administrator", dev], "diketik": [], "belum": []}
		assert not ditanya and sandi_belum(dev) == []
		# the marker without a stored password (a developer made again under the same e-mail): asked again
		frappe.db.sql("delete from `__Auth` where doctype='User' and name=%s and fieldname='password'", dev)
		assert sandi_belum(dev) == [dev]
		jawaban[:] = [bagus, bagus]
		assert sandi_akhir(dev, layar=1)["diketik"] == [dev] and not jawaban
		# a key that cannot be shown: nothing is committed, the run stops (the rollback is bench's)
		sem2 = "sandi2.cek@contoh.invalid"
		_buat_user(sem2, None, [akun.SYSMAN])
		komit = []
		frappe.db.commit = lambda *a, **k: komit.append(1)
		asli_tulis = Keluaran.tulis

		def _tulis_gagal(self):
			raise OSError("disk penuh")

		Keluaran.tulis = _tulis_gagal
		jawaban[:] = [bagus, bagus]
		try:
			sandi_akhir(sem2, layar=1)
			raise AssertionError("expected OSError")
		except OSError:
			pass
		finally:
			Keluaran.tulis = asli_tulis
			frappe.db.commit = lambda *a, **k: None
		assert not komit
		# a temporary password's marker goes when a password is typed over it
		sem = "sandi.cek@contoh.invalid"
		_buat_user(sem, None, [akun.SYSMAN])
		akun.beri_sandi_sementara(sem)
		jawaban[:] = [bagus, bagus]
		sandi_akhir(sem, layar=1)
		assert not frappe.db.get_value("User", sem, akun.FIELD_SANDI) and not akun._sandi_terikat(sem)
		# refusals: a non-System-Manager, an account that does not exist, Administrator as "developer"
		_ditolak(lambda: sandi_akhir("tidak.ada@contoh.invalid", layar=1))
		_ditolak(lambda: sandi_akhir("Administrator", layar=1))
		nama = {getattr(f, "__name__", "") for f in getattr(frappe, "whitelisted", [])}
		assert not nama & {"setel_sandi_bench", "daftar_otp_bench", "sandi_lemah", "sandi_akhir", "sandi_belum"}
	finally:
		sys.stdin, sys.stdout = asli_in, asli_out
		globals()["_tanya"], frappe.db.commit = asli_tanya, asli_komit


def _check_onprem():
	import io
	import shutil
	import tempfile

	tmp = tempfile.mkdtemp(prefix="pasang-cek-")
	rahasia = os.path.join(tmp, "rahasia.txt")
	asli_out = sys.stdout
	dev, adm = "dev.cek@contoh.invalid", "admin.cek@contoh.invalid"
	lain = ("dev.cek2@contoh.invalid", "adm.cek2@contoh.invalid")

	def ada(*emails):
		return [e for e in emails if frappe.db.exists("User", e)]

	class _Layar(io.StringIO):
		tty = False

		def isatty(self):
			return self.tty

	try:
		with replikasi.konfig_uji(bpt_mode="salinan"):
			assert _klien_ok(), "onprem.localhost needs bpt_salinan_* (tools/e2e_salinan.sh setup) for this check"
			assert not ada(dev, adm)
			_check_aman(tmp)
			h1 = onprem(dev, adm, sandi_ke=rahasia)
			s1 = {(s["langkah"], s["target"]): s["hasil"] for s in h1["langkah"]}
			assert s1[("developer", dev)] == s1[("admin_pertamina", adm)] == "dibuat", s1
			assert s1[("klien", "-")] == "ok", s1
			assert stat.S_IMODE(os.stat(rahasia).st_mode) == 0o600
			isi = open(rahasia).read()
			assert isi.count("Sandi sementara") == 1 and KOP_RAHASIA in isi, "the developer's password is typed"
			for u in (adm,):
				pw = isi.split(f"Sandi sementara {u}: ")[1].split("\n")[0]
				assert len(pw) >= 12 and pw not in str(h1), "a secret leaked into the return value"
			assert akun.SYSMAN in akun.peran_user(dev) and akun.ADMIN not in akun.peran_user(dev)
			assert {akun.ADMIN, "Pertamina"} <= akun.peran_user(adm)

			# second run: all "sudah", no new password, the file untouched, no secret target needed
			waktu = os.stat(rahasia).st_mtime_ns
			h2 = onprem(dev, adm, sandi_ke=rahasia)
			s2 = {(s["langkah"], s["target"]): s["hasil"] for s in h2["langkah"]}
			assert s2[("developer", dev)] == s2[("admin_pertamina", adm)] == "sudah", s2
			assert os.stat(rahasia).st_mtime_ns == waktu and open(rahasia).read() == isi
			sys.stdout = _Layar()
			try:
				onprem(dev, adm)
			finally:
				sys.stdout = asli_out
			assert "ada Admin Pertamina aktif" in periksa("onprem")["ok"]

			# refusals, each before any write, accounts untouched
			frappe.get_doc(
				{"doctype": "User", "email": "sm.cek@contoh.invalid", "first_name": "Sm", "send_welcome_email": 0,
				 "roles": [{"role": akun.SYSMAN}]}
			).insert(ignore_permissions=True)
			sebelum = akun.peran_user("sm.cek@contoh.invalid")
			for email in ("sm.cek@contoh.invalid", "Administrator", "guest", "bukan-email"):
				_ditolak(lambda e=email: onprem(lain[0], e, sandi_ke=rahasia))
			_ditolak(lambda: onprem(dev, dev, sandi_ke=rahasia))
			_ditolak(lambda: onprem("Administrator", lain[1], sandi_ke=rahasia))
			_ditolak(lambda: onprem(adm, lain[1], sandi_ke=rahasia))  # the admin is no System Manager
			assert akun.peran_user("sm.cek@contoh.invalid") == sebelum and not ada(*lain)
			assert open(rahasia).read() == isi
			with replikasi.konfig_uji(bpt_mode="sumber"):
				_ditolak(lambda: onprem(lain[0], lain[1], sandi_ke=rahasia))
			assert not ada(*lain)

			# piped stdout with no file: refused before any write
			sys.stdout = layar = _Layar()
			try:
				teks = _ditolak(lambda: onprem("dev.cek3@contoh.invalid", "adm.cek3@contoh.invalid"))
			finally:
				sys.stdout = asli_out
			assert not ada("dev.cek3@contoh.invalid", "adm.cek3@contoh.invalid") and layar.getvalue() == ""
			assert "sementara" not in teks

			# a TTY inside (Docker's exec pty) but a host that is no terminal (layar=0): refused too
			layar.tty = True
			sys.stdout = layar
			try:
				_ditolak(lambda: onprem("dev.cek3@contoh.invalid", "adm.cek3@contoh.invalid", layar=0))
			finally:
				sys.stdout = asli_out
			assert not ada("dev.cek3@contoh.invalid", "adm.cek3@contoh.invalid") and layar.getvalue() == ""
			# a broken client config: refused before any write, unless salinan_nanti (then "dilewati")
			with replikasi.konfig_uji(bpt_salinan_url=None):
				assert not _klien_ok()
				_ditolak(lambda: onprem(lain[0], lain[1], sandi_ke=rahasia))
				assert not ada(*lain)
				h4 = onprem(lain[0], lain[1], sandi_ke=rahasia, salinan_nanti=1)
				k4 = next(x for x in h4["langkah"] if x["langkah"] == "klien")
				assert k4["hasil"] == "dilewati" and "P4" in k4["catatan"], k4
				assert len(ada(*lain)) == 2
				_ditolak(lambda: periksa("onprem"))
				assert any("klien" in b for b in periksa("onprem", salinan_nanti=1)["belum"])
			_check_sandi(dev)
	finally:
		sys.stdout = asli_out
		frappe.db.rollback()
		shutil.rmtree(tmp, ignore_errors=True)


def _check_cloud():
	import io
	import shutil
	import tempfile

	smd = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
	mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, ["name", "company"], as_dict=True)
	assert smd and mbd, "run bpt.setup.seed_demo first"
	tmp = tempfile.mkdtemp(prefix="pasang-cek-")
	rahasia = os.path.join(tmp, "rahasia.txt")
	asli_out = sys.stdout
	lewati = ("otp_administrator", "replikasi")  # these commit; the planner is asserted instead
	dev, own = "dev.cek@contoh.invalid", "pemilik.cek@contoh.invalid"
	baris_own = [{"company": smd.company, "bpt": smd.name, "email": own}]

	def ada(*emails):
		return [e for e in emails if frappe.db.exists("User", e)]

	def sandi(u):
		return frappe.db.sql("select password from `__Auth` where doctype='User' and name=%s and fieldname='password'", u)

	try:
		with replikasi.konfig_uji(bpt_mode="sumber"):
			# the planner alone: Administrator's step follows the real state, the replication user exists
			plan = _rencana_cloud(dev, baris_own)
			p = {s["langkah"]: s["hasil"] for s in plan}
			assert p["otp_administrator"] == ("sudah" if _enrol_admin() else "dibuat")
			assert p["replikasi"] in ("sudah", "dibuat") and p["developer"] == "dibuat"
			assert not ada(dev, own)
			_check_aman(tmp)

			# first run: developer and owner made, the file holds two passwords, mode 0600
			h1 = cloud(dev, baris_own, sandi_ke=rahasia, _lewati=lewati)
			s1 = {(s["langkah"], s["target"]): s["hasil"] for s in h1["langkah"]}
			assert s1[("developer", dev)] == "dibuat" and s1[("pemilik", own)] == "dibuat", s1
			assert s1[("isi_log", "Log Replikasi")] in ("dibuat", "sudah")
			assert stat.S_IMODE(os.stat(rahasia).st_mode) == 0o600
			isi = open(rahasia).read()
			assert isi.count("Sandi sementara") == 1 and KOP_RAHASIA in isi, "the developer's password is typed"
			for u in (own,):
				pw = isi.split(f"Sandi sementara {u}: ")[1].split("\n")[0]
				assert len(pw) >= 12 and pw not in str(h1), "a secret leaked into the return value"
			assert akun.SYSMAN in akun.peran_user(dev) and akun.peran_user(own) >= {peran.PEMILIK}
			izin = frappe.get_all("User Permission", {"user": own, "allow": "Company"}, pluck="for_value")
			assert izin == [smd.company], izin
			assert frappe.get_all("User Permission", {"user": dev, "allow": "Company"}) == []

			# second run: everything made is "sudah", nothing rewritten, no new password
			waktu, hash_lama = os.stat(rahasia).st_mtime_ns, {u: sandi(u) for u in (dev, own)}
			h2 = cloud(dev, baris_own, sandi_ke=rahasia, _lewati=lewati)
			s2 = {(s["langkah"], s["target"]): s["hasil"] for s in h2["langkah"]}
			assert s2[("developer", dev)] == s2[("pemilik", own)] == s2[("isi_log", "Log Replikasi")] == "sudah", s2
			assert os.stat(rahasia).st_mtime_ns == waktu and open(rahasia).read() == isi
			assert {u: sandi(u) for u in (dev, own)} == hash_lama
			# a rerun with nothing to make needs no secret target (non-TTY, no file)
			sys.stdout = io.StringIO()
			try:
				cloud(dev, baris_own, _lewati=lewati)
			finally:
				sys.stdout = asli_out

			# ADMIN_EMAIL (optional, Abel 2026-11-24): the first Admin Pertamina of the cloud. Its Setelan Akses `login`
			# is on by default (on-prem pending); one a System Manager switched off stays off and the run stops
			from bpt import akses

			adm, rahasia_adm = "admin.cek@contoh.invalid", os.path.join(tmp, "rahasia-admin.txt")
			_ditolak(lambda: cloud(dev, baris_own, admin=dev, sandi_ke=rahasia_adm, _lewati=lewati))
			_ditolak(lambda: cloud(dev, baris_own, admin=own, sandi_ke=rahasia_adm, _lewati=lewati))
			# a cloud with a copy connected (cloud.localhost's real config has one) makes no Admin Pertamina: it signs in
			# on the copy (leak hunt RISK 1)
			with replikasi.konfig_uji(bpt_replikasi_klien={"klien@contoh.invalid": {}}):
				teks = _ditolak(lambda: cloud(dev, baris_own, admin=adm, sandi_ke=rahasia_adm, _lewati=lewati))
				assert "on-prem" in teks and not ada(adm), teks
			with replikasi.konfig_uji(bpt_replikasi_klien=None):
				akses._tulis(akses.BAWAAN_ONPREM)
				teks = _ditolak(lambda: cloud(dev, baris_own, admin=adm, sandi_ke=rahasia_adm, _lewati=lewati))
				assert "Setelan Akses" in teks, teks
				assert not akses.peran_boleh(akun.ADMIN, "login") and not ada(adm), "a switched-off login was turned on"
				akses._tulis(akses.BAWAAN)
				h3 = cloud(dev, baris_own, admin=adm, sandi_ke=rahasia_adm, _lewati=lewati)
				s3 = {(s["langkah"], s["target"]): s["hasil"] for s in h3["langkah"]}
				assert s3[("admin_pertamina", adm)] == "dibuat" and s3[("developer", dev)] == "sudah", s3
				assert {akun.ADMIN, "Pertamina"} <= akun.peran_user(adm) and not akun.user_terlarang(adm)
				assert akses.baris() == akses.BAWAAN, "pasang changed the switches"
				isi3 = open(rahasia_adm).read()
				pw = isi3.split(f"Sandi sementara {adm}: ")[1].split("\n")[0]
				assert len(pw) >= 12 and pw not in str(h3), "a secret leaked into the return value"
				h4 = cloud(dev, baris_own, admin=adm, sandi_ke=rahasia_adm, _lewati=lewati)
				assert {(s["langkah"], s["target"]): s["hasil"] for s in h4["langkah"]}[("admin_pertamina", adm)] == "sudah"
				assert open(rahasia_adm).read() == isi3, "a rerun issued the admin a new password"
				try:
					periksa("cloud")
				except frappe.ValidationError as e:
					assert "peran terlarang" not in str(e), str(e)
				frappe.delete_doc("User", adm, force=True, ignore_permissions=True)
			akses._tulis(akses.BAWAAN)

			_check_sandi(dev)

			# a state check after the run: nothing about the made accounts fails
			# only Administrator's OTP (not enrolled on a bench that never ran reset_otp) may still be missing
			try:
				hasil_periksa = periksa("cloud")
				assert _enrol_admin() and "OTP Administrator terdaftar" in hasil_periksa["ok"]
			except frappe.ValidationError as e:
				gagal = str(e).split("\n- ")[1:]
				assert gagal == ["OTP Administrator terdaftar"] and not _enrol_admin(), str(e)
			# an owner with a permission for another company fails the check
			frappe.db.savepoint("pasang_izin")
			frappe.flags.bpt_peran = True  # peran's own hooks would re-derive the scope and undo the tamper
			try:
				frappe.get_doc(
					{"doctype": "User Permission", "user": own, "allow": "Company", "for_value": mbd.company}
				).insert(ignore_permissions=True)
			finally:
				frappe.flags.bpt_peran = False
			teks = _ditolak(lambda: periksa("cloud"))
			assert f"pemilik {own} punya tepat satu izin perusahaan" in teks, teks
			frappe.db.rollback(save_point="pasang_izin")

			# refusals: an operator, Administrator, another company's BPT, a company twice, a bad email
			frappe.get_doc(
				{"doctype": "User", "email": "op.cek@contoh.invalid", "first_name": "Op", "send_welcome_email": 0,
				 "roles": [{"role": peran.OPERATOR}]}
			).insert(ignore_permissions=True)
			sebelum = akun.peran_user("op.cek@contoh.invalid")
			for email in ("op.cek@contoh.invalid", "Administrator", "administrator"):
				_ditolak(lambda e=email: cloud("dev.cek2@contoh.invalid", [{**baris_own[0], "email": e}], sandi_ke=rahasia, _lewati=lewati))
			_ditolak(lambda: cloud("op.cek@contoh.invalid", sandi_ke=rahasia, _lewati=lewati))
			_ditolak(lambda: cloud("Administrator", sandi_ke=rahasia, _lewati=lewati))
			assert akun.peran_user("op.cek@contoh.invalid") == sebelum and not ada("dev.cek2@contoh.invalid")
			buruk = [
				[{"company": smd.company, "bpt": mbd.name, "email": "a.cek@contoh.invalid"}],
				[{"company": smd.company, "bpt": smd.name, "email": "a.cek@contoh.invalid"},
				 {"company": smd.company, "bpt": smd.name, "email": "b.cek@contoh.invalid"}],
				[{"company": mbd.company, "bpt": mbd.name, "email": "bukan-email"}],
				[{"company": "PT Tidak Ada", "bpt": smd.name, "email": "c.cek@contoh.invalid"}],
				[{"company": mbd.company, "bpt": mbd.name, "email": "b.cek@contoh.invalid"},
				 {"company": mbd.company, "bpt": mbd.name, "email": "d.cek@contoh.invalid"}],
			]
			for daftar in buruk:
				_ditolak(lambda d=daftar: cloud("dev.cek3@contoh.invalid", d, sandi_ke=rahasia, _lewati=lewati))
			assert not ada(
				"dev.cek3@contoh.invalid", "a.cek@contoh.invalid", "b.cek@contoh.invalid", "c.cek@contoh.invalid", "d.cek@contoh.invalid"
			)
			assert open(rahasia).read() == isi

			# a piped stdout with no file: refused before any write
			class _Layar(io.StringIO):
				tty = False

				def isatty(self):
					return self.tty

			own4 = [{"company": mbd.company, "bpt": mbd.name, "email": "own.cek4@contoh.invalid"}]
			sys.stdout = layar = _Layar()
			try:
				teks = _ditolak(lambda: cloud("dev.cek4@contoh.invalid", own4, _lewati=lewati))
			finally:
				sys.stdout = asli_out
			assert not ada("dev.cek4@contoh.invalid") and layar.getvalue() == "" and "sementara" not in teks
			# a TTY inside but a host that is no terminal (layar=0, Docker's exec pty): refused too
			layar.tty = True
			sys.stdout = layar
			try:
				teks = _ditolak(lambda: cloud("dev.cek4@contoh.invalid", own4, layar=0, _lewati=lewati))
			finally:
				sys.stdout = asli_out
			assert not ada("dev.cek4@contoh.invalid") and layar.getvalue() == "" and "sementara" not in teks
			# a terminal gets the block once, at the end, and the return value stays clean
			layar.tty = True
			sys.stdout = layar
			try:
				h4 = cloud("dev.cek4@contoh.invalid", own4, _lewati=lewati)
			finally:
				sys.stdout = asli_out
			keluar = layar.getvalue()
			assert keluar.count(KOP_RAHASIA) == 1 and "Sandi sementara own.cek4@contoh.invalid: " in keluar
			assert keluar.split("Sandi sementara own.cek4@contoh.invalid: ")[1].split("\n")[0] not in str(h4)
			assert "dev.cek4" not in keluar, "the developer gets no temporary password"

			# the file target: someone else's non-empty file (0644) is refused, our own 0600 one is accepted
			asing = os.path.join(tmp, "asing.txt")
			with open(asing, "w") as f:
				f.write("isi lain\n")
			os.chmod(asing, 0o644)
			_ditolak(lambda: Keluaran(asing))
			assert stat.S_IMODE(os.stat(asing).st_mode) == 0o644 and open(asing).read() == "isi lain\n"
			os.chmod(asing, 0o600)
			assert Keluaran(asing).berkas == asing
			assert open(asing).read() == "isi lain\n"  # the probe wrote nothing
			# a target that cannot be written fails at once, before any write
			os.chmod(tmp, 0o500)
			try:
				if os.getuid() != 0:
					_ditolak(lambda: Keluaran(os.path.join(tmp, "baru.txt")))
			finally:
				os.chmod(tmp, 0o700)

			# an empty foreign or non-0600 file is refused too, whatever its size
			kosong = os.path.join(tmp, "kosong.txt")
			open(kosong, "w").close()
			os.chmod(kosong, 0o644)
			_ditolak(lambda: Keluaran(kosong))
			# the probe's file is removed when the run made nothing (all "sudah") or was refused
			baru = os.path.join(tmp, "baru2.txt")
			cloud(dev, baris_own, sandi_ke=baru, _lewati=lewati)
			assert not os.path.lexists(baru), "the probe left an empty file behind"

			# the replication step: commit, show our secrets, then buat_klien. `commit` is faked: no real commit.
			frappe.db.delete("Has Role", {"role": replikasi.PERAN, "parenttype": "User"})
			token = os.path.join(tmp, "token.txt")
			# a token file inside public/ or assets (served by nginx) is refused before any write
			publik = os.path.join(frappe.get_site_path("public"), "bpt_replikasi.token")
			_ditolak(lambda: _normal("dev.cek5@contoh.invalid", None, None, publik))
			_ditolak(lambda: cloud("dev.cek5@contoh.invalid", token_ke=publik, sandi_ke=rahasia, _lewati=("otp_administrator",)))
			assert not ada("dev.cek5@contoh.invalid") and not os.path.lexists(publik)
			asli_klien, asli_komit, asli_atur = sumber.buat_klien, frappe.db.commit, peran.atur
			urutan = []
			frappe.db.commit = lambda *a, **k: urutan.append("commit")

			def _klien(gagal):
				def f(email, keluar):
					urutan.append("klien")
					if gagal:
						raise RuntimeError("setelah commit")
					return "ok"

				return f

			try:
				# a failure before the commit (here in the owner step) shows nothing, and leaves no file
				frappe.db.savepoint("pasang_klien")
				sebelum_gagal = os.path.join(tmp, "sebelum.txt")

				def _atur_gagal(*a, **k):
					raise RuntimeError("sebelum commit")

				peran.atur = _atur_gagal
				try:
					cloud("dev.cek5@contoh.invalid", [{**baris_own[0], "email": "own.cek5@contoh.invalid"}],
						token_ke=token, sandi_ke=sebelum_gagal, _lewati=("otp_administrator",))
					raise AssertionError("expected RuntimeError")
				except RuntimeError:
					pass
				finally:
					peran.atur = asli_atur
				assert not os.path.lexists(sebelum_gagal) and urutan == [], (urutan, "secrets of rolled-back accounts")
				frappe.db.rollback(save_point="pasang_klien")  # what bench does with the failed run

				# buat_klien failing after the commit: the committed accounts' secrets are already written
				sumber.buat_klien = _klien(True)
				gagal_file = os.path.join(tmp, "gagal.txt")
				own5 = [{"company": mbd.company, "bpt": mbd.name, "email": "own.cek5@contoh.invalid"}]
				try:
					cloud("dev.cek5@contoh.invalid", own5, token_ke=token, sandi_ke=gagal_file, _lewati=("otp_administrator",))
					raise AssertionError("expected RuntimeError")
				except RuntimeError:
					pass
				assert urutan == ["commit", "klien"], urutan
				assert "Sandi sementara own.cek5@contoh.invalid" in open(gagal_file).read()
				frappe.db.rollback(save_point="pasang_klien")

				# success: commit, secrets, buat_klien, token path in the note
				urutan.clear()
				sumber.buat_klien = _klien(False)
				ok_file = os.path.join(tmp, "ok.txt")
				h5 = cloud("dev.cek5@contoh.invalid", own5, token_ke=token, sandi_ke=ok_file, _lewati=("otp_administrator",))
				assert urutan == ["commit", "klien"] and "Sandi sementara own.cek5" in open(ok_file).read()
				rep5 = next(x for x in h5["langkah"] if x["langkah"] == "replikasi")
				assert rep5["hasil"] == "dibuat" and token in rep5["catatan"]
			finally:
				sumber.buat_klien, frappe.db.commit, peran.atur = asli_klien, asli_komit, asli_atur

			# the file target refuses a symlink and a directory
			os.symlink(rahasia, os.path.join(tmp, "taut"))
			_ditolak(lambda: Keluaran(os.path.join(tmp, "taut")))
			_ditolak(lambda: Keluaran(tmp))

			# buat_klien itself (real one, commit faked): refuses an existing file and a symlink BEFORE any
			# database write; a new path gets key:secret 0600; a failed commit removes the file again
			klien = "klien.cek@contoh.invalid"
			ada_berkas = os.path.join(tmp, "ada.token")
			with open(ada_berkas, "w") as f:
				f.write("lama\n")
			taut = os.path.join(tmp, "taut.token")
			os.symlink(os.path.join(tmp, "target.token"), taut)
			frappe.db.commit = lambda *a, **k: urutan.append("commit")
			try:
				for jalur in (ada_berkas, taut, os.path.join(tmp, "tidak-ada", "t.token")):
					urutan.clear()
					_ditolak(lambda j=jalur: sumber.buat_klien(klien, j))
					assert not frappe.db.exists("User", klien) and urutan == [], "buat_klien wrote before refusing"
				assert open(ada_berkas).read() == "lama\n" and not os.path.lexists(os.path.join(tmp, "target.token"))
				baru_token = os.path.join(tmp, "baru.token")
				sumber.buat_klien(klien, baru_token)
				assert stat.S_IMODE(os.stat(baru_token).st_mode) == 0o600 and urutan == ["commit"]
				assert open(baru_token).read().strip().count(":") == 1
				# a failing commit: the file goes, nothing is committed (the rollback ends this check's writes)
				gagal_token = os.path.join(tmp, "gagal.token")

				def _komit_gagal(*a, **k):
					raise RuntimeError("komit gagal")

				frappe.db.commit = _komit_gagal
				try:
					sumber.buat_klien("klien2.cek@contoh.invalid", gagal_token)
					raise AssertionError("expected RuntimeError")
				except RuntimeError:
					pass
				assert not os.path.lexists(gagal_token), "a failed buat_klien left its key file"
			finally:
				frappe.db.commit = asli_komit
	finally:
		sys.stdout = asli_out
		frappe.db.rollback()
		shutil.rmtree(tmp, ignore_errors=True)
		with suppress(Exception):
			frappe.db.rollback()
