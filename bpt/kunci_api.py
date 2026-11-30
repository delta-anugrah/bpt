"""Kunci API (Developer menu, Abel 2026-11-19): our team replaces the third-party API keys from Desk instead of
`make api-key` / `bench set-config` in a terminal.

The keys stay where the code already reads them, the site's `site_config.json` (`frappe.conf`), never the database:
no DocType, no Version row, no backup copy. The screen is write-only: `daftar` answers set or empty and the last 4
characters, never a value. `simpan` needs the caller's own password again (a hijacked session cannot swap the
Telegram bot or the Claude key for one the attacker reads), is rate limited, writes only the keys in `KUNCI` (never
`bpt_mode`, the database password or any other config), and logs who changed which key in `bpt.akun.log`, never the
value. The file is replaced atomically under Frappe's own `site_config` lock: a crash mid-write cannot leave a
half-written config that takes the site down. Other workers read the new value within a minute (Frappe's config
cache), no restart. Modes tunggal and sumber; the copy runs none of these features.
"""

import json
import os
import re

import frappe
import requests
from frappe.rate_limiter import rate_limit
from frappe.utils import cint

from bpt import replikasi
from bpt.replikasi import akun

# a pasted key: no space, quote or HTML; long enough that a stray click cannot store a one-letter key
RAHASIA = re.compile(r"[A-Za-z0-9_\-:.]{8,512}")
# name: (section, label, what it is for in plain words, pattern). Keep in step with tools/lokal.sh's KUNCI_API.
KUNCI = {
	"anthropic_api_key": (
		"Asisten BPT",
		"Kunci Claude",
		"Otak Asisten BPT. Kunci API dari platform.claude.com (diawali sk-ant-), pakai workspace dengan batas belanja.",
		RAHASIA,
	),
	"elevenlabs_api_key": (
		"Asisten BPT",
		"Kunci ElevenLabs",
		"Suara Asisten saat menjawab. Kunci dari elevenlabs.io > Developers > API Keys, izin Text to Speech saja. Kosong = suara browser.",
		RAHASIA,
	),
	"elevenlabs_voice_id": (
		"Asisten BPT",
		"ID suara",
		"Suara yang dipakai. Kosong = Charlie (gratis). Bian, bahasa Indonesia (paket berbayar): 1k39YpzqXZn52BgyLyGO.",
		re.compile(r"[A-Za-z0-9]{1,64}"),  # suara._suara's rule: it goes into the URL path
	),
	"bpt_kamera_kunci": (
		"Kamera penimbangan",
		"Kunci Claude kamera",
		"Membaca ulang foto tabung yang diragukan kamera, kalau model di Setelan Kamera adalah Claude. Kunci API Claude terpisah dari Asisten (diawali sk-ant-).",
		RAHASIA,
	),
	"bpt_openrouter_kunci": (
		"Kamera penimbangan",
		"Kunci OpenRouter",
		"Sama seperti di atas, tapi untuk model selain Claude (berawalan vendor/ di Setelan Kamera). Kunci dari openrouter.ai (diawali sk-or-).",
		RAHASIA,
	),
	"bpt_telegram_token": (
		"Kamera penimbangan",
		"Token bot Telegram",
		"Bot yang mengirim foto ragu ke grup tim. Token dari @BotFather, bentuknya 123456789:ABC... Setelah ganti, tekan Pasang webhook di Setelan Kamera.",
		RAHASIA,
	),
}
MODE = ("tunggal", "sumber")
SANDI_SALAH = "Kata sandi salah."
# wrong passwords per user before simpan refuses for the rest of the hour, even the right one: rate_limit keys on the
# request's IP, which a proxy that appends X-Forwarded-For lets a client choose (leak hunt 2026-11-19)
SALAH_MAKS = 5
SALAH_DETIK = 3600
TERKUNCI = "Terlalu banyak kata sandi salah. Coba lagi 1 jam lagi."


def _jaga(aksi: str, target: str = "") -> str:
	"""First line of both methods: modes tunggal/sumber, Administrator or a System Manager by its own Has Role rows."""
	user = frappe.session.user
	if replikasi.mode() not in MODE:
		akun._tidak(aksi, target, "mode")
	if not user or user == "Guest":
		akun._tidak(aksi, target, "tamu")
	if user != "Administrator" and akun.SYSMAN not in akun.peran_user(user):
		akun._tidak(aksi, target, "bukan-admin")
	return user


def _daftar() -> list[dict]:
	conf = frappe.get_site_config()  # the file, not this request's frappe.conf (a test override never shows here)
	hasil = []
	for nama, (bagian, label, ket, _pola) in KUNCI.items():
		nilai = conf.get(nama)
		nilai = nilai if isinstance(nilai, str) else ""
		hasil.append({
			"nama": nama, "bagian": bagian, "label": label, "ket": ket, "terisi": bool(nilai),
			"akhir": nilai[-4:] if nilai else "",
		})
	return hasil


@frappe.whitelist(methods=["GET"])
def daftar() -> list[dict]:
	"""Each key: set or not and its last 4 characters (enough to match it in the provider's console), never more."""
	_jaga("kunci-daftar")
	return _daftar()


@frappe.whitelist(methods=["POST"])
@akun._tertutup("kunci_api")  # outside rate_limit: a Redis error there must not leak the typed key either
@rate_limit(limit=10, seconds=300)
def simpan(nama=None, pwd_kunci=None, pwd_sandi=None, hapus=0) -> list[dict]:
	"""Replace (or with `hapus` remove) one key of `KUNCI` after the caller's password. Argument names start with
	`pwd_`: Frappe masks those wherever it logs a form; `_tertutup` keeps tracebacks and locals out of Error Log."""
	frappe.form_dict.pop("pwd_kunci", None)
	frappe.form_dict.pop("pwd_sandi", None)
	user = _jaga("kunci-simpan", str(nama)[:64])
	if not isinstance(nama, str) or nama not in KUNCI:
		frappe.throw("Kunci tidak dikenal.")
	if not isinstance(pwd_sandi, str) or not pwd_sandi:
		frappe.throw("Ketik kata sandi Anda untuk menyimpan.")
	from frappe.utils.password import check_password

	salah = frappe.cache.make_key(f"bpt_kunci_api_salah:{user}")
	if int(frappe.cache.get(salah) or 0) >= SALAH_MAKS:
		if akun._terbatas("kunci-api-terkunci", user):
			akun.audit("kunci-api", nama, hasil="tolak:terkunci")
		frappe.throw(TERKUNCI, frappe.PermissionError)
	try:
		check_password(user, pwd_sandi, delete_tracker_cache=False)
	except frappe.AuthenticationError:
		if frappe.cache.incrby(salah, 1) == 1:
			frappe.cache.expire(salah, SALAH_DETIK)
		akun.audit("kunci-api", nama, hasil="tolak:sandi")  # at most SALAH_MAKS lines an hour per user
		frappe.throw(SANDI_SALAH, frappe.PermissionError)
	finally:
		pwd_sandi = None
	if cint(hapus):
		nilai = None
	else:
		nilai = pwd_kunci.strip() if isinstance(pwd_kunci, str) else ""
		if not KUNCI[nama][3].fullmatch(nilai):
			frappe.throw(f"{KUNCI[nama][1]}: isinya tidak sesuai. Salin ulang dari sumbernya, tanpa spasi.")
	pwd_kunci = None
	_tulis(nama, nilai)
	akun.audit("kunci-api", nama, hasil="hapus" if nilai is None else "ganti", akhir=(nilai or "")[-4:])
	nilai = None
	return _daftar()


# ---------- the test button: does the stored key work? ----------
# One cheap call per key, read from site_config.json (what the app will use within a minute), never shown back: the
# answer is a fixed text per HTTP status, never the provider's body (it may echo the key) nor an exception's text
# (requests puts the URL, the Telegram token included, in it).
TES_DETIK = 10
TES_TEKS = "Tes."  # the ElevenLabs test speaks this: 4 characters of credit
DITOLAK = "Kunci ditolak: salah, dicabut, atau izinnya kurang."


def _panggil(metode: str, url: str, **kw):
	"""The one door to the providers (a `_check` replaces it)."""
	return requests.request(metode, url, timeout=TES_DETIK, **kw)


def _status(r, khusus: dict | None = None) -> dict:
	kode = r.status_code
	if kode == 200:
		return {"ok": True, "pesan": "Berfungsi."}
	pesan = (khusus or {}).get(kode) or {
		401: DITOLAK,
		403: DITOLAK,
		429: "Batas pemakaian tercapai. Coba lagi nanti.",
	}.get(kode) or f"Gagal (kode {kode})."
	return {"ok": False, "pesan": pesan}


def _tes_anthropic(nilai: str, _conf: dict) -> dict:
	# listing models costs nothing and needs only a valid key
	r = _panggil("GET", "https://api.anthropic.com/v1/models", params={"limit": 1},
		headers={"x-api-key": nilai, "anthropic-version": "2023-06-01"})
	return _status(r)


def _tes_openrouter(nilai: str, _conf: dict) -> dict:
	r = _panggil("GET", "https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {nilai}"})
	hasil = _status(r, {402: "Kredit OpenRouter habis."})
	if hasil["ok"]:
		try:
			sisa = (r.json().get("data") or {}).get("limit_remaining")
		except ValueError:
			sisa = None
		if isinstance(sisa, (int, float)) and sisa <= 0:
			return {"ok": False, "pesan": "Kunci benar, tapi kreditnya habis."}
	return hasil


ELEVENLABS = {
	"invalid_api_key": DITOLAK,
	"missing_permissions": "Kunci benar, tapi tidak punya izin Text to Speech.",
	"quota_exceeded": "Kredit ElevenLabs habis.",
	"voice_not_found": "ID suara tidak ditemukan di akun ElevenLabs ini.",
	"paid_plan_required": "Suara ini butuh paket ElevenLabs berbayar. Pilih Charlie atau upgrade paket.",
}


def _tes_elevenlabs(_nilai: str, conf: dict) -> dict:
	"""Speaks TES_TEKS with the stored key, voice and model, exactly as `suara.ucap` will: a key allowed Text to
	Speech only cannot read /v1/user, and a library voice on a free plan fails only here (402)."""
	from bpt import suara

	api_key = conf.get("elevenlabs_api_key")
	if not isinstance(api_key, str) or not api_key:
		return {"ok": False, "pesan": "Kunci ElevenLabs belum diisi."}
	v = conf.get("elevenlabs_voice_id")
	v = v if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9]{1,64}", v) else suara.SUARA
	r = _panggil("POST", suara.URL.format(v), params={"output_format": suara.FORMAT}, stream=True,
		headers={"xi-api-key": api_key, "Accept": "audio/mpeg"},
		json={"text": TES_TEKS, "model_id": conf.get("elevenlabs_model") or suara.MODEL})
	try:
		hasil = _status(r, {
			402: "Suara ini butuh paket ElevenLabs berbayar. Pilih Charlie atau upgrade paket.",
			404: "ID suara tidak ditemukan di akun ElevenLabs ini.",
		})
		if not hasil["ok"] and r.status_code in (400, 401, 403, 422):
			# ElevenLabs answers a wrong key with 400 and names the cause in detail.code (only the code is read)
			try:
				kode = str(((r.json() or {}).get("detail") or {}).get("code") or "")
			except (ValueError, AttributeError):
				kode = ""
			hasil["pesan"] = ELEVENLABS.get(kode, hasil["pesan"])
		return hasil
	finally:
		r.close()


def _tes_telegram(nilai: str, _conf: dict) -> dict:
	r = _panggil("GET", f"https://api.telegram.org/bot{nilai}/getMe")
	hasil = _status(r, {404: "Token bot salah."})
	if hasil["ok"]:
		try:
			nama = (r.json().get("result") or {}).get("username")
		except ValueError:
			nama = None
		if isinstance(nama, str) and re.fullmatch(r"\w{1,64}", nama):
			hasil["pesan"] = f"Berfungsi: @{nama}."
	return hasil


TES = {
	"anthropic_api_key": _tes_anthropic,
	"bpt_kamera_kunci": _tes_anthropic,
	"bpt_openrouter_kunci": _tes_openrouter,
	"elevenlabs_api_key": _tes_elevenlabs,
	"elevenlabs_voice_id": _tes_elevenlabs,  # the voice is tested by speaking with it
	"bpt_telegram_token": _tes_telegram,
}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60)
def tes(nama=None) -> dict:
	"""Whether the stored key `nama` works: `{ok, pesan}`, ok None when there is nothing to test. Changes nothing,
	shows nothing of the key, so no password; System Manager, tunggal/sumber, rate limited (each call reaches a
	provider)."""
	_jaga("kunci-tes", str(nama)[:64])
	if not isinstance(nama, str) or nama not in KUNCI:
		frappe.throw("Kunci tidak dikenal.")
	conf = frappe.get_site_config()
	nilai = conf.get(nama)
	if nama == "elevenlabs_voice_id":
		nilai = nilai or "bawaan"  # Charlie needs no stored id: still worth a test
	if not isinstance(nilai, str) or not nilai:
		return {"ok": None, "pesan": "Belum diisi."}
	try:
		return TES[nama](nilai, conf)
	except requests.RequestException:
		return {"ok": False, "pesan": "Layanan tidak terjangkau dari server ini (jaringan atau firewall)."}
	except Exception as e:  # never the exception's text: it may hold the URL and so a Telegram token
		akun.audit("kunci-api", nama, hasil="tes-galat", jenis=type(e).__name__)
		return {"ok": False, "pesan": "Tes gagal dijalankan."}
	finally:
		nilai = None


def _tulis(nama: str, nilai: str | None) -> None:
	"""Set (None: remove) one key in site_config.json: read, change, write a temp file beside it, fsync, rename, all
	under Frappe's `site_config` lock (`update_site_config` writes in place: a crash mid-write left a cut file)."""
	from frappe.config import clear_site_config_cache
	from frappe.installer import get_site_config_path
	from frappe.utils.synchronization import filelock

	jalur = get_site_config_path()
	sementara = f"{jalur}.kunci-api.tmp"
	with filelock("site_config"):
		with open(jalur) as f:
			conf = json.load(f)
		if nilai is None:
			conf.pop(nama, None)
		else:
			conf[nama] = nilai
		try:
			fd = os.open(sementara, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, os.stat(jalur).st_mode & 0o777)
			with os.fdopen(fd, "w") as f:
				f.write(json.dumps(conf, indent=1, sort_keys=True))
				f.flush()
				os.fsync(f.fileno())
			os.replace(sementara, jalur)
		finally:
			if os.path.exists(sementara):
				os.remove(sementara)
		clear_site_config_cache()
	if hasattr(frappe.local, "conf"):
		if nilai is None:
			frappe.local.conf.pop(nama, None)
		else:
			frappe.local.conf[nama] = nilai


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.kunci_api._check`. Writes a throwaway key to the real
	site_config.json through `_tulis` and removes it; every other key is compared before and after. No API call."""
	from frappe.installer import get_site_config_path

	# split: deploy/check_image.sh refuses an image holding sk-ant- followed by a letter (a real key's shape)
	CONTOH = "sk-" + "ant-"
	jalur = get_site_config_path()
	with open(jalur) as f:
		awal = json.load(f)
	uji = "bpt_kunci_api_uji"
	assert uji not in awal and uji not in KUNCI
	try:
		_tulis(uji, "nilai-uji-1234")
		with open(jalur) as f:
			assert json.load(f) == {**awal, uji: "nilai-uji-1234"}, "_tulis changed another key"
		assert frappe.conf.get(uji) == "nilai-uji-1234"
		assert frappe.get_site_config().get(uji) == "nilai-uji-1234", "config cache not cleared"
		_tulis(uji, None)
		with open(jalur) as f:
			assert json.load(f) == awal, "_tulis left the file changed"
		assert uji not in frappe.conf
		assert not os.path.exists(f"{jalur}.kunci-api.tmp"), "temp file left"
	finally:
		with open(jalur) as f:
			if uji in json.load(f):
				_tulis(uji, None)

	# lokal.sh's list and this one: every secret make api-key offers is here (the group id lives in Setelan Kamera)
	lokal = frappe.get_app_path("bpt", "..", "tools", "lokal.sh")
	if os.path.exists(lokal):  # a repo checkout; the image has no tools/
		with open(lokal) as f:
			baris = next(b for b in f if b.startswith("KUNCI_API=("))
		assert set(baris[len("KUNCI_API=("):].split(")")[0].split()) - {"bpt_telegram_grup"} <= set(KUNCI), baris

	# patterns: a pasted key passes, spaces, quotes, HTML and one-letter keys do not; a voice id is a plain id
	assert RAHASIA.fullmatch(CONTOH + "api03-AbC_d-1234") and RAHASIA.fullmatch("123456:ABC-def_ghi")
	for salah in ("", "pendek", "sk ant 12345678", 'sk"12345678', "<script>alert(1)</script>", "a" * 513):
		assert not RAHASIA.fullmatch(salah), salah
	assert KUNCI["elevenlabs_voice_id"][3].fullmatch("1k39YpzqXZn52BgyLyGO")
	assert not KUNCI["elevenlabs_voice_id"][3].fullmatch("../../v1/user")

	# daftar never carries more than the last 4 characters
	with replikasi.konfig_uji(bpt_mode="tunggal"):
		frappe.set_user("Administrator")
		for k in daftar():
			assert set(k) == {"nama", "bagian", "label", "ket", "terisi", "akhir"} and len(k["akhir"]) <= 4, k

	# refusals: another mode, a non-admin, an unknown key, a wrong password, a bad value; none writes the file
	with open(jalur) as f:
		awal = json.load(f)
	operator = frappe.db.get_value("Has Role", {"role": "BPT User", "parenttype": "User"}, "parent")
	kasus = [("salinan", "Administrator", {"nama": "anthropic_api_key"}, frappe.PermissionError)]
	if operator:
		kasus.append(("tunggal", operator, {"nama": "anthropic_api_key"}, frappe.PermissionError))
	kasus += [
		("tunggal", "Administrator", {"nama": "bpt_mode", "pwd_kunci": "sumber12", "pwd_sandi": "x"}, frappe.ValidationError),
		("tunggal", "Administrator", {"nama": "anthropic_api_key", "pwd_kunci": CONTOH + "uji-12345678"}, frappe.ValidationError),
		("tunggal", "Administrator", {"nama": "anthropic_api_key", "pwd_kunci": CONTOH + "uji-12345678",
			"pwd_sandi": "bukan-sandi-admin-xyz"}, frappe.PermissionError),
	]
	salah = frappe.cache.make_key("bpt_kunci_api_salah:Administrator")
	frappe.cache.delete(salah)
	try:
		for mode_uji, siapa, arg, galat in kasus:
			with replikasi.konfig_uji(bpt_mode=mode_uji):
				frappe.set_user(siapa)
				try:
					simpan(**arg)  # through _tertutup; rate_limit lets a call with no request through
				except galat:
					pass
				else:
					raise AssertionError(f"simpan accepted {mode_uji} {siapa} {arg.get('nama')}")
		# the wrong-password case above counted one; past SALAH_MAKS even a check never reaches the password
		frappe.cache.set(salah, SALAH_MAKS)
		with replikasi.konfig_uji(bpt_mode="tunggal"):
			try:
				simpan(nama="anthropic_api_key", pwd_kunci=CONTOH + "uji-12345678", pwd_sandi="apa-saja")
			except frappe.PermissionError as e:
				assert TERKUNCI in str(e), e
			else:
				raise AssertionError("simpan accepted a locked-out user")
	finally:
		frappe.cache.delete(salah)
		frappe.set_user("Administrator")
	with open(jalur) as f:
		assert json.load(f) == awal, "a refused simpan changed site_config.json"
	_check_tertutup()
	with open(jalur) as f:
		assert json.load(f) == awal, "a failing simpan changed site_config.json"
	_check_tes()
	print("kunci_api._check: OK")


def _check_tertutup():
	"""`simpan` failing below `akun._tertutup` (leak hunt 2026-11-19): Redis down in `rate_limit`, the savepoint failing,
	then the rollback too, the write failing after the key sits in a local, and a 5xx refusal (QueueOverloaded). Each
	answers the generic text, with no typed value in `form_dict` (asserted before any cleanup), in the error's cause or
	context, or in any frame from `_tertutup` inward (the callers above it, frappe.call and the whitelist's type check,
	hold the arguments by design; Frappe snapshots only a 5xx). Then rate_limit's own refusal still passes through.
	Faked request and failures; Redis's rate-limit key is removed after."""
	import traceback

	import frappe.utils.password as sandi_frappe

	global _tulis
	kunci, sandi = "sk-rahasia-tertutup-1234567", "sandi-rahasia-tertutup"

	def mati(*a, **k):
		raise RuntimeError("mati")

	def penuh(*a, **k):
		raise frappe.QueueOverloaded("antrian penuh")

	class Permintaan:
		method = "POST"

	tulis_asli, cek_asli = _tulis, sandi_frappe.check_password
	kasus = {
		"redis": ("cache_get",),
		"savepoint": ("savepoint",),
		"savepoint dan rollback": ("savepoint", "rollback"),
		"tulis": ("tulis",),
		"5xx": ("penuh",),
	}
	for judul, rusak in kasus.items():
		frappe.set_user("Administrator")  # before form_dict: set_user starts a new one
		frappe.form_dict.update(cmd="bpt.kunci_api.simpan", pwd_kunci=kunci, pwd_sandi=sandi)
		frappe.local.request, frappe.local.request_ip = Permintaan(), "127.0.0.1"
		if "cache_get" in rusak:
			frappe.cache.get = mati
		for nama in ("savepoint", "rollback"):
			if nama in rusak:
				setattr(frappe.db, nama, mati)
		if "tulis" in rusak or "penuh" in rusak:
			sandi_frappe.check_password = lambda *a, **k: None  # past the password, to the write
			_tulis = mati if "tulis" in rusak else penuh
		galat, sisa = None, None
		try:
			with replikasi.konfig_uji(bpt_mode="tunggal"):
				simpan(nama="anthropic_api_key", pwd_kunci=kunci, pwd_sandi=sandi)
		except frappe.ValidationError as e:
			galat = e
			sisa = [n for n in frappe.form_dict if str(n).startswith("pwd_")]
		finally:
			frappe.cache.__dict__.pop("get", None)
			for nama in ("savepoint", "rollback"):
				frappe.db.__dict__.pop(nama, None)
			_tulis, sandi_frappe.check_password = tulis_asli, cek_asli
			frappe.local.request = None
			frappe.form_dict.pop("pwd_kunci", None)
			frappe.form_dict.pop("pwd_sandi", None)
		assert galat and "Gagal memproses" in str(galat), (judul, galat)
		assert sisa == [], f"{judul}: form_dict kept {sisa}"
		assert galat.__context__ is None and galat.__cause__ is None, (judul, repr(galat.__context__))
		bingkai = [f for f, _ in traceback.walk_tb(galat.__traceback__)]
		bingkai = bingkai[[f.f_code.co_name for f in bingkai].index("bungkus") :]  # _tertutup inward
		for f in bingkai:
			isi = repr(f.f_locals)
			assert kunci not in isi and sandi not in isi, (
				f"{judul}: {f.f_code.co_name} ({f.f_code.co_filename}:{f.f_lineno}) holds a typed secret"
			)
		galat = None

	# rate_limit's own refusal (a 417) still reaches the caller through _tertutup, not the generic text
	frappe.set_user("Administrator")
	frappe.form_dict.update(cmd="bpt.kunci_api.simpan")
	frappe.local.request, frappe.local.request_ip = Permintaan(), "127.0.0.1"
	frappe.cache.delete_keys("rl:bpt.kunci_api.simpan:")  # the cases above that reached rate_limit counted
	try:
		with replikasi.konfig_uji(bpt_mode="tunggal"):
			for _ in range(10):
				try:
					simpan(nama="anthropic_api_key")  # no password: refused inside, still counted
				except frappe.ValidationError as e:
					assert "kata sandi" in str(e), e
			try:
				simpan(nama="anthropic_api_key")
			except frappe.RateLimitExceededError:
				pass
			else:
				raise AssertionError("the 11th simpan in 5 minutes was not rate limited")
	finally:
		frappe.cache.delete_keys("rl:bpt.kunci_api.simpan:")
		frappe.local.request = None


def _check_tes():
	"""`tes` with the providers faked: each status maps to its text, the key never comes back, a broken network is
	a plain line. No network, no credits."""
	global _panggil
	asli = _panggil
	rahasia = "sk-rahasia-uji-123456789"

	class Jawab:
		def __init__(self, kode, isi=None):
			self.status_code, self._isi = kode, isi or {}
			self.text = "isi penyedia yang menyebut " + rahasia

		def json(self):
			return self._isi

		def close(self):
			pass

	kasus = [
		("anthropic_api_key", Jawab(200), True, "Berfungsi."),
		("anthropic_api_key", Jawab(401), False, DITOLAK),
		("bpt_kamera_kunci", Jawab(429), False, "Batas pemakaian"),
		("bpt_openrouter_kunci", Jawab(200, {"data": {"limit_remaining": 0}}), False, "kreditnya habis"),
		("bpt_openrouter_kunci", Jawab(200, {"data": {"limit_remaining": None}}), True, "Berfungsi."),
		("elevenlabs_api_key", Jawab(402), False, "paket ElevenLabs berbayar"),
		("elevenlabs_voice_id", Jawab(404), False, "tidak ditemukan"),
		("elevenlabs_api_key", Jawab(400, {"detail": {"code": "invalid_api_key"}}), False, DITOLAK),
		("elevenlabs_api_key", Jawab(401, {"detail": {"code": "quota_exceeded"}}), False, "Kredit ElevenLabs habis"),
		("elevenlabs_api_key", Jawab(400, {"detail": "teks"}), False, "kode 400"),
		("bpt_telegram_token", Jawab(200, {"result": {"username": "bpt_uji_bot"}}), True, "@bpt_uji_bot"),
		("bpt_telegram_token", Jawab(200, {"result": {"username": "<b>x</b>"}}), True, "Berfungsi."),
		("bpt_telegram_token", Jawab(404), False, "Token bot salah"),
		("anthropic_api_key", Jawab(500), False, "kode 500"),
	]
	conf_asli = frappe.get_site_config
	try:
		frappe.get_site_config = lambda *a, **k: {n: rahasia for n in KUNCI}
		with replikasi.konfig_uji(bpt_mode="tunggal"):
			frappe.set_user("Administrator")
			for nama, jawab, ok, teks in kasus:
				dipanggil = []
				_panggil = lambda m, u, **kw: dipanggil.append(u) or jawab  # noqa: E731
				h = tes.__wrapped__(nama)
				assert h["ok"] is ok and teks in h["pesan"], (nama, jawab.status_code, h)
				assert rahasia not in json.dumps(h), (nama, h)
				assert dipanggil and all(u.startswith("https://") for u in dipanggil), dipanggil

			def putus(m, u, **kw):
				raise requests.ConnectionError(f"gagal ke {u}")  # the URL holds the Telegram token

			_panggil = putus
			h = tes.__wrapped__("bpt_telegram_token")
			assert h["ok"] is False and "tidak terjangkau" in h["pesan"] and rahasia not in json.dumps(h), h
			frappe.get_site_config = lambda *a, **k: {}
			assert tes.__wrapped__("anthropic_api_key")["ok"] is None
			for salah in ("bpt_mode", None, 5):
				try:
					tes.__wrapped__(salah)
				except frappe.ValidationError:
					pass
				else:
					raise AssertionError(f"tes accepted {salah!r}")
		with replikasi.konfig_uji(bpt_mode="salinan"):
			try:
				tes.__wrapped__("anthropic_api_key")
			except frappe.PermissionError:
				pass
			else:
				raise AssertionError("tes ran on the copy")
	finally:
		_panggil = asli
		frappe.get_site_config = conf_asli
