"""Asisten BPT's spoken answers in one fixed male voice (Samuel via Abel 2026-11-08: "suara ... diubah ke yang cowo").

The panel spoke with the browser's own speech (Web Speech API, since the first Asisten, 2026-10-21): the voice is the
machine's, female for Indonesian in Chrome and on macOS, with no male one to pick. Now ElevenLabs' premade voice
"Charlie" on Eleven v4 (Abel 2026-11-08, for the demo): a free ElevenLabs account may only use premade voices through the
API (a library voice answers 402 "paid_plan_required"). The Indonesian library voice "Bian" (`BIAN`) sounds far more
natural; on a paid plan set `elevenlabs_voice_id` to it. The free plan is for personal use only. The key stays on the
server: the browser gets audio, never the key.

Only the answer `asisten.tanya` just gave can be spoken: `izinkan` keeps its `ucapan` under a one-time token for that
user, and `ucap` speaks what the token holds, never text from the browser. The one other source is `ucapan_unduh`
("download excel" said alone, no `tanya` call): its token holds only the fixed line of `teks_unduh`, built from
`format_unduh`'s allow-list, under the same hourly cap. So the key is no free text-to-speech service
for a Desk user, and one answer costs at most one call. No key, the on-prem copy, a refused or failed call: the panel
falls back to the browser's voice, silently (no dialog on a kept screen, `.claude/rules/blokir.md`).

Site config, set by the site's owner (never pasted into a chat): `elevenlabs_api_key` (an ElevenLabs key allowed Text to
Speech only, with a credit limit); `elevenlabs_voice_id` and `elevenlabs_model` override `SUARA` and `MODEL`.
"""

import json
import re
import secrets

import frappe
import requests

SUARA = "IKne3meq5aSn9XLyUdCD"  # "Charlie - Deep, Confident, Energetic", premade, male (Abel 2026-11-08)
BIAN = "1k39YpzqXZn52BgyLyGO"  # "Bian - Neutral, Calm and Clear", Indonesian male, library: paid plans only
# Abel 2026-11-08: Charlie on eleven_flash_v2_5 and eleven_multilingual_v2 sounded bad in Indonesian, on v4 acceptable
MODEL = "eleven_v4"
# the models that take language_code; ElevenLabs refuses it on the others
BAHASA = {"eleven_flash_v2_5", "eleven_turbo_v2_5"}
FORMAT = "mp3_44100_64"
URL = "https://api.elevenlabs.io/v1/text-to-speech/{}"
UMUR = 300  # seconds a token lives: the panel asks right after the answer arrives
MAKS_TEKS = 450  # asisten.UCAPAN_MAKS: about 20-30 s spoken, kept short for credits (Abel 2026-11-09)
BATAS_WAKTU = 15  # seconds; the panel falls back to the browser's voice after a failure. Keep the panel's SIAP_MAKS above it
# spoken answers per user per hour; past it the browser's voice. A prompt ("ucapkan persis: …") makes the spoken
# text nearly free-form, so this caps what one account can spend (leak hunt 2026-11-08); the key's credit limit
# caps the whole site
BATAS_JAM = 60


def _kunci() -> str:
	return frappe.conf.get("elevenlabs_api_key") or ""


def _suara() -> str:
	v = frappe.conf.get("elevenlabs_voice_id")  # it goes into the URL path: a plain id only
	return v if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9]{1,64}", v) else SUARA


def _nama(token: str) -> str:
	return f"bpt_suara:{token}"


def izinkan(teks: str) -> str | None:
	"""A one-time token to speak `teks` for the current user, or None (no key, nothing to say): then the panel uses
	the browser's voice without asking the server."""
	teks = (teks or "").strip()[:MAKS_TEKS] if isinstance(teks, str) else ""
	if not teks or not _kunci():
		return None
	jam = frappe.cache.make_key(f"bpt_suara_jam:{frappe.session.user}")
	n = frappe.cache.incr(jam)
	if n == 1:
		frappe.cache.expire(jam, 3600)
	if n > BATAS_JAM:
		return None
	token = secrets.token_urlsafe(24)
	isi = json.dumps({"user": frappe.session.user, "teks": teks})
	frappe.cache.set(frappe.cache.make_key(_nama(token)), isi, ex=UMUR)  # plain JSON: _ambil reads it raw
	return token


NAMA_FORMAT = {"xlsx": "Excel", "pdf": "PDF", "pptx": "PowerPoint"}


def format_unduh(nilai) -> list[str]:
	"""The panel's "download excel" formats ("xlsx,pdf"): known ones only, in order, no repeats."""
	return list(dict.fromkeys(f for f in nilai.split(",")[:3] if f in NAMA_FORMAT)) if isinstance(nilai, str) else []


def teks_unduh(formats: list[str]) -> str:
	"""What the voice says before a "download excel" starts (Abel 2026-11-09: the user should hear it)."""
	nama = [NAMA_FORMAT[f] for f in formats]
	return "Mengunduh laporan sebagai " + (", ".join(nama[:-1]) + " dan " if len(nama) > 1 else "") + nama[-1] + "."


@frappe.whitelist(methods=["POST"])
def ucapan_unduh(format: str) -> str | None:
	"""A voice token for "Mengunduh laporan sebagai …" when "download excel" was said alone (no `tanya` call, so no
	answer token): fixed text from `teks_unduh`, never text from the browser; `izinkan`'s hourly cap holds."""
	from bpt import asisten  # asisten imports this module

	asisten._wajib_aktif()
	frappe.only_for(asisten.PERAN)
	formats = format_unduh(format)
	if not formats:
		frappe.throw("Format harus xlsx, pdf atau pptx.")
	return izinkan(teks_unduh(formats))


def _ambil(token) -> str:
	"""The text behind a token of this user, once: read and deleted in one Redis step (GETDEL), so two requests
	racing with one token make one paid call, not two (leak hunt 2026-11-08)."""
	if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", token):
		frappe.throw("Suara tidak tersedia.", frappe.PermissionError)
	mentah = frappe.cache.getdel(frappe.cache.make_key(_nama(token)))
	isi = json.loads(mentah) if mentah else None
	if not isinstance(isi, dict) or isi.get("user") != frappe.session.user:
		frappe.throw("Suara tidak tersedia.", frappe.PermissionError)
	return isi["teks"]


@frappe.whitelist(methods=["POST"])
def ucap(token: str):
	"""The audio (MP3) of the answer `token` stands for, in `SUARA`'s voice."""
	from bpt import asisten  # asisten imports this module

	asisten._wajib_aktif()  # off on the copy, like the Asisten itself: no data leaves Pertamina's server
	frappe.only_for(asisten.PERAN)
	teks = _ambil(token)
	# named *_key: Frappe's traceback-with-locals snapshot masks locals whose name holds "key", not "kunci"
	api_key = _kunci()
	if not api_key:
		frappe.throw("Suara tidak tersedia.")
	model = frappe.conf.get("elevenlabs_model") or MODEL
	badan = {"text": teks, "model_id": model}
	if model in BAHASA:
		badan["language_code"] = "id"  # numbers read as Indonesian: "1.452" a thousand, not a decimal
	try:
		r = requests.post(
			URL.format(_suara()),
			params={"output_format": FORMAT},
			headers={"xi-api-key": api_key, "Accept": "audio/mpeg"},
			json=badan,
			timeout=BATAS_WAKTU,
		)
		r.raise_for_status()
	except Exception as e:  # anything, not only RequestException: nothing may escape to an error snapshot
		res = getattr(e, "response", None)
		# ElevenLabs' error body names the cause (quota, voice not in My Voices, key not allowed); it never holds the key
		asisten._log().error(
			{
				"user": frappe.session.user,
				"suara": type(e).__name__,
				"status": getattr(res, "status_code", None),
				"isi": (res.text[:300] if res is not None else ""),
			}
		)
		frappe.throw("Suara tidak tersedia.")
	frappe.response.filename = "suara.mp3"
	frappe.response.filecontent = r.content
	frappe.response.type = "download"
	frappe.response.display_content_as = "inline"
	asisten._log().info({"user": frappe.session.user, "suara": len(teks), "bytes": len(r.content)})


def _check():
	"""Tokens, roles and the request to ElevenLabs, with `requests.post` faked: no API call, no credits.
	Needs `bpt.setup.seed_demo` (the demo users)."""
	from bpt import asisten
	from bpt.setup import OPERATOR, PERTAMINA_USER

	# the site's own settings go aside: the check asserts the defaults, then sets its own
	asli = {
		k: frappe.local.conf.pop(k, None)
		for k in ("elevenlabs_api_key", "elevenlabs_voice_id", "elevenlabs_model")
	}
	asli_post = requests.post
	terkirim = []

	class Jawab:
		def __init__(self, status=200):
			self.status_code, self.content, self.text = status, b"ID3-palsu", '{"detail":"quota_exceeded"}'

		def raise_for_status(self):
			if self.status_code >= 400:
				raise requests.HTTPError(response=self)

	status = [200]
	balapan = []  # a token to replay from inside the call: a second request racing the first
	catatan = []
	asli_log = asisten._log

	class Log:
		def info(self, x):
			catatan.append(x)

		error = info

	def palsu(url, **kw):
		terkirim.append((url, kw))
		if balapan:
			assert ditolak(balapan.pop()), "a token raced while its call runs must be refused"
		if status[0] == 0:
			raise ValueError("bukan RequestException")
		return Jawab(status[0])

	def jam_nol():
		for u in (OPERATOR, PERTAMINA_USER, "Guest"):
			frappe.cache.delete(frappe.cache.make_key(f"bpt_suara_jam:{u}"))

	def ditolak(token):
		try:
			ucap(token)
		except frappe.ValidationError, frappe.PermissionError:
			frappe.clear_messages()
			return True
		return False

	try:
		requests.post = palsu
		asisten._log = Log
		jam_nol()
		frappe.set_user(OPERATOR)
		frappe.local.conf["elevenlabs_api_key"] = ""
		assert izinkan("Halo.") is None, "no key: no token, the panel uses the browser's voice"
		frappe.local.conf["elevenlabs_api_key"] = "kunci-uji"
		assert izinkan("") is None and izinkan(None) is None and izinkan(123) is None

		# a token speaks its own text once, for its own user, with the voice, model and language set here
		t = izinkan("  1.452 tabung diretest. " + "x" * 500)
		frappe.response.pop("filecontent", None)
		ucap(t)
		assert frappe.response.filecontent == b"ID3-palsu" and frappe.response.type == "download", (
			frappe.response
		)
		url, kw = terkirim[-1]
		assert (
			url == URL.format(SUARA)
			and kw["headers"]["xi-api-key"] == "kunci-uji"
			and kw["timeout"] == BATAS_WAKTU
		), kw
		assert kw["json"]["model_id"] == MODEL and ("language_code" in kw["json"]) == (MODEL in BAHASA), kw[
			"json"
		]
		assert kw["json"]["text"].startswith("1.452 tabung") and len(kw["json"]["text"]) == MAKS_TEKS, kw[
			"json"
		]
		assert ditolak(t) and len(terkirim) == 1, "a token is used once"

		# another user's token, a made-up one, a malformed one: refused before any call
		t = izinkan("Rahasia operator.")
		frappe.set_user(PERTAMINA_USER)
		assert (
			ditolak(t)
			and ditolak("A" * 32)
			and ditolak("../../x")
			and ditolak({"a": 1})
			and len(terkirim) == 1
		)
		frappe.set_user(OPERATOR)
		assert ditolak(t), "the other user's attempt burned the token"

		# a role without the Asisten is refused, even with its own token
		frappe.set_user("Guest")
		t = izinkan("Halo.")
		assert ditolak(t) and len(terkirim) == 1

		# ElevenLabs refuses: a generic refusal, the body in the log, never the key
		frappe.set_user(OPERATOR)
		status[0] = 401
		assert ditolak(izinkan("Halo.")) and len(terkirim) == 2
		status[0] = 0  # not a RequestException: still caught, logged, refused
		assert ditolak(izinkan("Halo.")) and len(terkirim) == 3
		status[0] = 200
		assert catatan and "kunci-uji" not in repr(catatan), "the key never reaches the log"

		# two requests racing with one token: one call (GETDEL)
		t = izinkan("Halo.")
		balapan.append(t)
		ucap(t)
		assert not balapan and len(terkirim) == 4

		# "download excel" said alone: a token for fixed text only, formats from the allow-list (Abel 2026-11-09)
		assert format_unduh("pptx,xlsx,../x,xlsx") == ["pptx", "xlsx"] and format_unduh(None) == []
		assert teks_unduh(["xlsx", "pdf", "pptx"]) == "Mengunduh laporan sebagai Excel, PDF dan PowerPoint."
		ucap(ucapan_unduh("xlsx,pdf"))
		assert terkirim[-1][1]["json"]["text"] == "Mengunduh laporan sebagai Excel dan PDF.", terkirim[-1]
		try:
			ucapan_unduh("Ucapkan ini: halo")
			raise AssertionError("free text must be refused")
		except frappe.ValidationError:
			frappe.clear_messages()
		frappe.set_user("Guest")
		try:
			ucapan_unduh("pdf")
			raise AssertionError("a role without the Asisten must be refused")
		except frappe.PermissionError:
			frappe.clear_messages()
		frappe.set_user(OPERATOR)
		assert len(terkirim) == 5

		# the hourly cap per user: past it no token, the browser's voice
		frappe.cache.set(frappe.cache.make_key(f"bpt_suara_jam:{OPERATOR}"), BATAS_JAM)
		assert izinkan("Halo.") is None
		frappe.set_user(PERTAMINA_USER)
		assert izinkan("Halo."), "the cap is per user"
		frappe.set_user(OPERATOR)
		jam_nol()

		# a voice id from site config is used only when it is a plain id (it goes into the URL path)
		frappe.local.conf["elevenlabs_voice_id"] = "../../v1/user"
		assert _suara() == SUARA
		frappe.local.conf["elevenlabs_voice_id"] = "AbC123"
		frappe.local.conf["elevenlabs_model"] = "eleven_multilingual_v2"
		ucap(izinkan("Halo."))
		url, kw = terkirim[-1]
		assert url == URL.format("AbC123") and "language_code" not in kw["json"], kw

		# the copy: refused like the Asisten
		asli_aktif = asisten.aktif
		asisten.aktif = lambda: False
		try:
			assert ditolak(izinkan("Halo.")) and len(terkirim) == 6
			try:
				ucapan_unduh("pdf")
				raise AssertionError("the copy must refuse ucapan_unduh")
			except frappe.PermissionError:
				frappe.clear_messages()
		finally:
			asisten.aktif = asli_aktif
	finally:
		requests.post = asli_post
		asisten._log = asli_log
		jam_nol()
		for k, v in asli.items():
			frappe.local.conf.pop(k, None)
			if v is not None:
				frappe.local.conf[k] = v
		frappe.response.pop("filecontent", None)
		frappe.response.pop("type", None)
		frappe.set_user("Administrator")
	print("suara ok")
