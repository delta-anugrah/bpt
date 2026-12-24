"""The Asisten's voice (Asisten PERTA PAS): a live conversation over Gemini Live (Jesse 2026-12-07, after the cow ERP's assistant).

Until 2026-12-07 the panel took turns: the browser's speech recognition heard the question, Claude answered (`tanya`)
and ElevenLabs read a summary aloud. Now the browser talks to Gemini Live itself, over a WebSocket, with the microphone
open from the tap and the answer interruptible; typed questions stay Claude's (`asisten.tanya`).

The key never leaves this server. `sesi` mints a single-use ephemeral token (`v1beta/auth_tokens`) with the whole
session locked into it: model, voice, the persona (`asisten.sistem()`, per the asker's topics, plus the asker's context) and the tools, so a
browser can neither read the key nor change what the model is or may call ("the setup message from the Live API
connection is ignored", Google's reference). Every tool the model calls comes back through the browser to `alat`,
which runs it as the signed-in user with the Asisten's four locks (`asisten.run_tool`: read tools only, the asker's
permissions, the module allow-list, a read-only transaction), so the voice reads exactly what typed chat reads.

The conversation's audio and transcript go to Google, a third party: use a paid-tier key (the free tier may use
conversations to improve Google's products). Off on the on-prem copy, like the Asisten (`asisten.aktif`). Never a
dialog: every refusal the panel can meet is an error text it shows in the chat.

Site config, set from Developer > Kunci API: `gemini_api_key`; optional `bpt_gemini_model`, `bpt_gemini_suara`.
Written from Google's Live API pages as read on 2026-12-03 (the farm's `erpnext/dairy/asisten/llm.py`):
aistudio.google.com/docs/live-api/ephemeral-tokens, /api-reference/live#ephemeral-auth-tokens,
/docs/live-api/tools#async-function-calling.
"""

import os
from datetime import UTC, datetime, timedelta

import frappe
import requests

API = "https://generativelanguage.googleapis.com/v1beta"
MODEL = "gemini-4-live"  # released 2026-12-02; "gemini-3.8-live" is the stable fallback (site config bpt_gemini_model)
# male: Samuel via Abel 2026-11-08 wanted a male voice for the Asisten; the farm's Kore is female
SUARA = "Charon"
# The voices a user may pick for itself (men first, then women; names and words Abel chose 2026-12-10), the seven Abel kept after listening (2026-12-10): Gemini's own and Google's
# Indonesian voices (`GET v1beta/voices?language_code=id-ID`; Live takes both as a prebuilt voiceName and refuses an
# unknown name). A sample of each is public/audio/suara/<id>.mp3, one neutral sentence (no BPT or SPBE word), played in
# the browser: a preview costs no Gemini call.
PILIHAN = {
	"Charon": "Raka · Tenang, enak untuk didengar",
	"id-id-podcaster-1": "Rizky · Jelas, seperti penyiar radio",
	"Puck": "Bayu · Ceria, semangat terus",
	"id-id-tutor-1": "Dewi · Lembut, hangat dan ramah",
	"id-id-storyteller-1": "Tasya · Santai, gaul",
	"Kore": "Maya · Tegas, to the point",
	"Aoede": "Tika · Renyah, enak untuk didengar",
}
DIPILIH = "bpt_suara_asisten"  # the user's choice, a Frappe user default (tabDefaultValue, parent = the user)
# Native-audio Live models pick the reply language themselves and ignore an explicit code (Google's "Change voice and
# language"), so BAHASA here is a hint and the instruction (`AWAL`) decides (Jesse 2026-12-08: the first "Halo" or "OK"
# was taken for English).
BAHASA = "id-ID"
# hints for writing down what was heard, Indonesian first: Javanese and Sundanese are spoken at BPTs; English so a
# whole English sentence is still written down well
TERDENGAR = ["jv-ID", "su-ID", "en-US"]
# how long one token lives, so one conversation: Gemini 4 Live keeps a connection about 60 minutes (Google's session
# management page, read 2026-12-24); 15 cut people off mid-talk. The panel ends a silent one itself (DIAM).
SESI_MENIT = 60
BATAS_SESI = 30  # voice sessions per user per hour
BATAS_ALAT = 600  # relayed tool calls per user per hour
BATAS_WAKTU = 20
# First in the voice session's instruction, before the English persona: the asker's language from its first sentence
# (Abel 2026-12-24: a Javanese question was answered in Indonesian until told otherwise), Indonesian for a greeting or a
# word or two (Jesse 2026-12-08)
AWAL = """BAHASA: Jawab dalam bahasa yang dipakai penanya, sejak kalimat pertamanya, tanpa menunggu diminta: pertanyaan bahasa
Jawa dijawab bahasa Jawa, Sunda dijawab Sunda, Inggris dijawab Inggris, begitu juga bahasa daerah lain. Seluruh jawaban
memakai bahasa itu, termasuk pertanyaan balik dan tawaran di akhir; contoh kalimat di petunjuk ini berbahasa Indonesia,
terjemahkan. Untuk bahasa daerah pakai ragam yang sopan dan mudah dimengerti. Ikuti bila penanya berganti bahasa. Jangan
pernah berkata kamu hanya bisa berbahasa Indonesia, dan jangan mengomentari bahasa yang dipakai.
Pakai bahasa Indonesia bila penanya berbahasa Indonesia, bila bahasanya belum jelas, dan untuk sapaan atau ucapan pendek
("halo", "oke", "tes"). Kata serapan, istilah teknis bahasa Inggris (download, report, leak test, sandblast), logat, atau
satu dua kata daerah di tengah kalimat Indonesia tetap berarti penanya berbahasa Indonesia.

"""
# Live only: the spoken answer is all the user gets, and a report or a table is already on the screen
SUARA_TAMBAHAN = """

Kamu sedang BERBICARA dengan penanya lewat suara (Gemini Live), bukan mengetik. Jawab singkat dalam bahasa lisan:
paling banyak 3-4 kalimat, tanpa markdown, tanpa tabel, tanpa daftar panjang. Sebut angka terpenting saja dan bulatkan
kalau wajar. Laporan dari buat_laporan, layar dari buka_halaman dan gerakan kamera langsung tampil di
layar penanya: cukup sebut apa yang tampil, jangan bacakan isinya baris demi baris. Hasil alat lain (ringkasan,
cari_data) TIDAK tampil di layar: jangan bilang "berikut rinciannya", "di layar" atau "di bawah ini";
sebut sendiri angka terpentingnya. Setelah menjawab dari alat itu, akhiri dengan menawarkan laporan
lengkapnya sebagai PDF atau Excel, dalam bahasa penanya (Indonesia: "Mau saya buatkan laporan lengkapnya dalam PDF atau
Excel?"; Jawa: "Punapa badhe kula damelaken laporan jangkepipun, PDF utawi Excel?"). Kalau penanya mengiyakan, panggil buat_laporan dari data yang sama, lalu
unduh_laporan: format yang dia sebut, atau PDF dan Excel bila dia hanya bilang iya. Kalau penanya minta laporan
diunduh (Excel, PDF, PowerPoint), panggil unduh_laporan dengan formatnya. Kalau penanya memotong, berhenti dan dengarkan.
Jangan mengumumkan apa yang akan kamu lakukan ("Membuat laporan...", "Saya akan mencari..."): langsung panggil alatnya,
dan baru bicara setelah hasilnya ada. Setelah buat_laporan, akhiri jawabanmu dengan menawarkan unduhannya sebagai PDF atau
Excel, dalam bahasa penanya (Indonesia: "Mau laporan ini diunduh sebagai PDF atau Excel?"). Kalau penanya mengiyakan, langsung panggil unduh_laporan: format yang dia sebut, atau PDF dan
Excel bila dia hanya bilang iya.
LANGSUNG BERTINDAK: pahami permintaan dari artinya, bukan dari nama persisnya (istilah lain, bahasa Inggris, singkatan,
salah sebut). Jangan pernah menjawab "tidak tersedia", "tidak ada" atau "jika Anda mau" selama datanya ada: kalau laporan
yang diminta tidak ada, langsung panggil buat_laporan dari datanya (semua lokasi yang boleh dilihat penanya, 7 hari terakhir
yang ada datanya), lalu sebut singkat apa yang kamu susun. Kalau dua hal yang sangat berbeda sama cocoknya, tanyakan dulu yang mana dalam satu
kalimat, sebelum memanggil alat apa pun; jangan memilih sendiri.
ANGKA HANYA DARI ALAT: pertanyaan data yang baru (lokasi, sisi, tanggal atau hal lain dari yang terakhir dibaca) selalu
panggil alatnya dulu, juga bila penanya hanya menjawab satu kata. Jangan pernah menyebut angka tanpa
hasil alat untuk hal itu, atau bilang laporan sudah dibuat sebelum buat_laporan berhasil. Diminta laporan berarti panggil
buat_laporan, bukan ringkasan; diminta mengunduh laporan yang belum ada: panggil buat_laporan, lalu unduh_laporan.
Ingat aturan BAHASA di awal: jawab dalam bahasa penanya."""
# answered by the panel itself, never by `alat`: it clicks the last report's own download buttons
UNDUH_LAPORAN = {
	"name": "unduh_laporan",
	"description": (
		"Unduh laporan terakhir yang tampil di chat (dari buat_laporan) sebagai Excel, PDF dan/atau PowerPoint. "
		"Panggil setelah laporannya dibuat."
	),
	"parametersJsonSchema": {
		"type": "object",
		"properties": {
			"format": {"type": "array", "items": {"type": "string", "enum": ["xlsx", "pdf", "pptx"]}},
		},
		"required": ["format"],
	},
}


def _jaga():
	"""Who may talk: the Asisten's askers (`_penanya`: roles, a BPT role, Setelan Akses `asisten`) with `suara` on, not
	on the copy. peran.METODE_FITUR gates both methods at the door too."""
	from bpt import akses, asisten

	asisten._wajib_aktif()
	asisten._penanya()
	akses.wajib("suara")
	if not asisten.sempitkan("suara"):  # per side: the voice covers only the topics whose side has `suara` on
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)


def _batas(apa: str, per_jam: int) -> bool:
	"""At most `per_jam` of `apa` for this user in one hour (Frappe's limiter keys by IP, which a client picks)."""
	kunci = frappe.cache.make_key(f"bpt_suara_{apa}:{frappe.session.user}")
	# the hour starts with the key (SET NX EX): an INCR then EXPIRE left a key with no expiry when a worker died between
	# them, and that user had no voice for good (leak hunt 2026-12-08)
	frappe.cache.set(kunci, 0, ex=3600, nx=True)
	return frappe.cache.incr(kunci) <= per_jam


def _bawaan() -> str:
	return frappe.conf.get("bpt_gemini_suara") or SUARA


def suara_akun() -> str:
	"""The signed-in user's own voice, or "" for the site's. Checked against PILIHAN on every read: another DefaultValue
	writer (Session Default Settings, a later Frappe) could store anything, so a stored value is never trusted."""
	v = frappe.defaults.get_user_default(DIPILIH)
	return v if v in PILIHAN else ""


@frappe.whitelist(methods=["GET", "POST"])  # the panel's panggil always POSTs
def pilihan() -> dict:
	"""The voices the panel offers and the one this user hears: its own pick, else the site's when it is on the list
	("" when the site's voice is not one of them)."""
	_jaga()
	dasar = _bawaan()
	return {
		"dipilih": suara_akun() or (dasar if dasar in PILIHAN else ""),
		"pilihan": [{"id": k, "label": v, "contoh": f"/assets/bpt/audio/suara/{k}.mp3"} for k, v in PILIHAN.items()],
	}


@frappe.whitelist(methods=["POST"])
def pilih(suara: str | None = None) -> dict:
	"""Pick this user's voice for its next conversations; "" goes back to the site's. Only PILIHAN's names."""
	_jaga()
	if frappe.session.user == "Guest":
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	if suara not in ("", *PILIHAN):
		frappe.throw("Suara tidak dikenal.")
	if not _batas("pilih", 30):
		frappe.throw("Terlalu sering mengganti suara. Coba lagi satu jam lagi.")
	if suara:
		frappe.defaults.set_user_default(DIPILIH, suara)
	else:
		frappe.defaults.clear_user_default(DIPILIH)
	return {"dipilih": suara}


def _waktu(menit: int) -> str:
	return (datetime.now(UTC) + timedelta(minutes=menit)).isoformat().replace("+00:00", "Z")


def deklarasi() -> list[dict]:
	"""The Asisten's tools for Gemini: the same JSON Schemas Claude gets (`parametersJsonSchema` takes JSON Schema as it
	is), BLOCKING so the model waits for the record before it speaks, plus the panel's own `unduh_laporan`."""
	from bpt import asisten

	fns = [
		{"name": t["name"], "description": t["description"], "parametersJsonSchema": t["input_schema"]} for t in asisten.alat_model()
	]
	return [{**f, "behavior": "BLOCKING"} for f in [*fns, UNDUH_LAPORAN]]


def setelan(terbuka=None, layar=None) -> dict:
	"""One voice session, in the shape the browser SDK's live.connect takes: voice, language, persona, tools."""
	from bpt import asisten

	return {
		"responseModalities": ["AUDIO"],
		"speechConfig": {
			"languageCode": BAHASA,
			"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": suara_akun() or _bawaan()}},
		},
		"systemInstruction": {
			"parts": [{"text": AWAL + asisten.sistem() + SUARA_TAMBAHAN + "\n\n" + asisten._konteks(asisten._mulai(terbuka, layar))}]
		},
		"tools": [{"functionDeclarations": deklarasi()}],
		# hints for the transcript (else "Halo" is written "Alô"); the model itself follows any language
		"inputAudioTranscription": {"languageCodes": [BAHASA, *TERDENGAR]},
		"outputAudioTranscription": {},
		"contextWindowCompression": {"slidingWindow": {}},
	}


@frappe.whitelist(methods=["POST"])
def sesi(terbuka: str | None = None, layar: str | None = None) -> dict:
	"""A single-use token for one voice conversation: {token, model, config} (config only the audio mode, never the
	locked setup), or {error} the panel shows. The browser
	talks to Gemini Live with it; the key stays here. `riwayat`: whether the panel may send the typed chat along, only
	when the voice covers every topic of that chat (leak hunt 2026-12-24: `suara` off on the BPT side, and the BPT figures
	typed before still went to Google)."""
	from bpt import asisten

	penuh = asisten.topik()
	_jaga()
	riwayat = asisten.topik() == penuh
	# named *_key: Frappe's traceback-with-locals snapshot masks locals whose name holds "key", not "kunci"
	api_key = frappe.conf.get("gemini_api_key")
	if not api_key:
		asisten._log().error({"user": frappe.session.user, "suara": "gemini_api_key missing in site config"})
		return {"error": asisten.TIDAK_TERSEDIA}
	if not _batas("sesi", BATAS_SESI):
		return {"error": "Terlalu banyak sesi suara dalam satu jam. Coba lagi nanti, atau ketik pertanyaannya."}
	model = frappe.conf.get("bpt_gemini_model") or MODEL
	config = setelan(terbuka, layar)
	generation = {k: config[k] for k in ("responseModalities", "speechConfig")}
	terkunci = {"model": f"models/{model}", "generationConfig": generation}
	terkunci.update({k: v for k, v in config.items() if k not in generation})
	try:
		r = requests.post(
			f"{API}/auth_tokens",
			headers={"x-goog-api-key": api_key},
			json={
				"uses": 1,
				"expireTime": _waktu(SESI_MENIT),
				"newSessionExpireTime": _waktu(2),
				"bidiGenerateContentSetup": terkunci,
			},
			timeout=BATAS_WAKTU,
		)
		r.raise_for_status()
		token = r.json()["name"]
	except Exception as e:  # anything: nothing may escape to an error snapshot, and the key is never logged
		res = getattr(e, "response", None)
		try:  # Google's error status and the start of its message name the cause; never the body, which can quote the setup
			galat = res.json().get("error") or {}
			isi = f"{galat.get('status')}: {str(galat.get('message'))[:120]}"
		except Exception:
			isi = ""
		asisten._log().error(
			{"user": frappe.session.user, "suara": type(e).__name__, "status": getattr(res, "status_code", None), "isi": isi}
		)
		return {"error": asisten.TIDAK_TERSEDIA}
	asisten._log().info({"user": frappe.session.user, "suara": "sesi", "model": model})
	# never the setup itself: Google ignores the browser's copy for a locked token, and the persona's examples name a
	# sample company (leak hunt 2026-12-08)
	return {"token": token, "model": model, "config": {"responseModalities": config["responseModalities"]}, "riwayat": riwayat}


@frappe.whitelist(methods=["POST"])
def alat(name: str, args=None, terbuka: str | None = None, layar: str | None = None) -> dict:
	"""A tool call the voice model made, relayed by the panel: run as the signed-in user, read-only (`asisten.jalankan`).
	{hasil, salah} plus what the panel acts on (`twin`, `buka`, `laporan` + `html`)."""
	from bpt import asisten

	_jaga()
	if not _batas("alat", BATAS_ALAT):
		return {"hasil": "Terlalu banyak permintaan suara dalam satu jam.", "salah": True}
	if isinstance(args, str):
		try:
			args = frappe.parse_json(args)
		except ValueError:
			args = None
	return asisten.jalankan(name, args if isinstance(args, dict) else {}, terbuka, layar)


def _check():
	"""The token request, the relayed tools and the refusals, with `requests.post` faked: no API call. Needs
	`bpt.setup.seed_demo` (the demo users); rolled back."""
	from bpt import akses, asisten, peran, setup
	from bpt.setup import OPERATOR, PERTAMINA_USER

	spbe_op = next(x for x in setup.SITUS if x["jenis"] == "SPBE")["operator"]
	assert frappe.db.exists("User", OPERATOR), "run bpt.setup.seed_demo first"
	asli = {k: frappe.local.conf.pop(k, None) for k in ("gemini_api_key", "bpt_gemini_model", "bpt_gemini_suara")}
	asli_post, asli_log, asli_aktif = requests.post, asisten._log, asisten.aktif
	terkirim, catatan, status = [], [], [200]

	class Jawab:
		def __init__(self, s):
			self.status_code, self.text = s, '{"error":{"message":"API key not valid"}}'

		def raise_for_status(self):
			if self.status_code >= 400:
				raise requests.HTTPError(response=self)

		def json(self):
			return {"name": "auth_tokens/palsu"}

	def palsu(url, **kw):
		terkirim.append((url, kw))
		if status[0] == 0:
			raise ValueError("bukan RequestException")
		return Jawab(status[0])

	class Log:
		def info(self, x):
			catatan.append(x)

		error = info

	def nol():
		for u in (OPERATOR, PERTAMINA_USER, spbe_op, "operator@mebidangro.test"):
			for apa in ("sesi", "alat", "pilih"):
				frappe.cache.delete(frappe.cache.make_key(f"bpt_suara_{apa}:{u}"))

	def ditolak(fn):
		try:
			fn()
		except frappe.PermissionError:
			frappe.clear_messages()
			return True
		return False

	try:
		requests.post, asisten._log = palsu, lambda: Log()
		nol()
		frappe.set_user(OPERATOR)
		assert sesi() == {"error": asisten.TIDAK_TERSEDIA} and not terkirim, "no key: an error text, no call"
		frappe.local.conf["gemini_api_key"] = "kunci-uji-gemini"

		# the token: single use, short-lived, the whole setup locked in it
		pf = frappe.get_list("Plant Floor", filters=peran.BPT, pluck="name", limit=1)[0]
		out = sesi(terbuka=pf)
		assert out["token"] == "auth_tokens/palsu" and out["model"] == MODEL, out
		url, kw = terkirim[-1]
		badan, kunci = kw["json"], kw["headers"]["x-goog-api-key"]
		assert url == f"{API}/auth_tokens" and kunci == "kunci-uji-gemini" and kw["timeout"] == BATAS_WAKTU, kw
		assert badan["uses"] == 1 and badan["expireTime"].endswith("Z") and badan["newSessionExpireTime"].endswith("Z")
		setup_ = badan["bidiGenerateContentSetup"]
		assert setup_["model"] == f"models/{MODEL}" and "speechConfig" not in setup_, setup_
		gen = setup_["generationConfig"]
		assert gen["responseModalities"] == ["AUDIO"] and gen["speechConfig"]["languageCode"] == BAHASA
		assert gen["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == SUARA
		teks = setup_["systemInstruction"]["parts"][0]["text"]
		assert teks.startswith(AWAL + asisten.sistem()) and "ringkasan_spbe" not in teks and SUARA_TAMBAHAN in teks and pf in teks, "persona + the asker's context"
		# the asker's own language from the first sentence (Abel 2026-12-24), Indonesian for a greeting (Jesse 2026-12-08)
		assert AWAL.startswith("BAHASA: Jawab dalam bahasa yang dipakai penanya") and "Selalu mulai" not in AWAL
		assert "kecuali penanya jelas" not in SUARA_TAMBAHAN, "the closing reminder pulls answers back to Indonesian"
		assert setup_["inputAudioTranscription"]["languageCodes"] == [BAHASA, "jv-ID", "su-ID", "en-US"]
		fns = setup_["tools"][0]["functionDeclarations"]
		assert {f["name"] for f in fns} == {t["name"] for t in asisten.alat_model()} | {"unduh_laporan"} and "ringkasan_spbe" not in str(fns), fns
		assert all(f["behavior"] == "BLOCKING" and f["parametersJsonSchema"]["type"] == "object" for f in fns)
		assert "parameters" not in fns[0], "JSON Schema only: the two fields are mutually exclusive"
		# the browser gets the token, never the setup (persona, context, tools)
		assert out["config"] == {"responseModalities": ["AUDIO"]} and set(out) == {"token", "model", "config", "riwayat"}, out
		# the typed chat goes along only while the voice covers every topic of it (leak hunt 2026-12-24)
		assert out["riwayat"] is True, out
		siapa, tabel, asli_baris = frappe.session.user, akses.baris(), akses.baris
		try:
			frappe.set_user(next(x for x in setup.SITUS if x["jenis"] == "SPBE")["pemilik"])  # owns a BPT and an SPBE
			for mati, boleh_kirim in ((set(), True), ({"suara"}, False)):
				akses.baris = lambda mati=mati: {**tabel, peran.PEMILIK: set(tabel[peran.PEMILIK]) - mati}
				frappe.local.cache.clear()
				assert sesi()["riwayat"] is boleh_kirim, f"BPT side without {mati}: the typed chat reaches Google"
		finally:
			akses.baris = asli_baris
			frappe.set_user(siapa)
			frappe.local.cache.clear()
		# model and voice from site config
		frappe.local.conf.update({"bpt_gemini_model": "gemini-3.8-live", "bpt_gemini_suara": "Puck"})
		sesi()
		setup_ = terkirim[-1][1]["json"]["bidiGenerateContentSetup"]
		assert setup_["model"] == "models/gemini-3.8-live"
		assert setup_["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Puck"

		# the user's own voice (Abel 2026-12-10): one of PILIHAN, over the site's; anything else is the site's
		def suara_sesi():
			sesi()
			return terkirim[-1][1]["json"]["bidiGenerateContentSetup"]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"]

		p = pilihan()
		assert p["dipilih"] == "Puck" and [x["id"] for x in p["pilihan"]] == list(PILIHAN), "no pick: the site's voice"
		assert SUARA in PILIHAN
		for s in PILIHAN:
			assert os.path.isfile(frappe.get_app_path("bpt", "public", "audio", "suara", f"{s}.mp3")), f"sample {s}"
		assert pilih("id-id-tutor-1") == {"dipilih": "id-id-tutor-1"} and pilihan()["dipilih"] == "id-id-tutor-1"
		assert suara_sesi() == "id-id-tutor-1", "the user's voice wins over the site's"
		frappe.set_user(PERTAMINA_USER)
		assert suara_akun() == "", "one user's pick is not another's"
		frappe.set_user(OPERATOR)
		for salah in ("Zephyr", "ngawur", None, ["id-id-tutor-1"], "<b>"):
			try:
				pilih(salah)
				raise AssertionError(f"pilih({salah!r}) not refused")
			except frappe.ValidationError:
				frappe.clear_messages()
		assert pilihan()["dipilih"] == "id-id-tutor-1", "a refused pick keeps the old one"
		frappe.defaults.set_user_default(DIPILIH, "<img src=x>")  # another DefaultValue writer
		assert suara_akun() == "" and suara_sesi() == "Puck", "a stored value outside PILIHAN is ignored"
		assert pilih("") == {"dipilih": ""} and suara_sesi() == "Puck" and frappe.defaults.get_user_default(DIPILIH) is None
		frappe.cache.set(frappe.cache.make_key(f"bpt_suara_pilih:{OPERATOR}"), 30)
		try:
			pilih("id-id-tutor-1")
			raise AssertionError("past the pick cap")
		except frappe.ValidationError:
			frappe.clear_messages()
		frappe.local.conf.pop("bpt_gemini_suara")
		assert pilihan()["dipilih"] == SUARA, "no pick, no site voice: Charon"
		frappe.local.conf["bpt_gemini_suara"] = "Zephyr"
		assert pilihan()["dipilih"] == "", "a site voice off the list ticks none"
		frappe.local.conf["bpt_gemini_suara"] = "Puck"
		frappe.db.rollback()  # the picks wrote DefaultValue rows; `alat` below opens a read-only transaction

		# Google refuses, or anything else breaks: the generic text, the cause logged, never the key
		for s in (401, 0):
			status[0] = s
			assert sesi() == {"error": asisten.TIDAK_TERSEDIA}
		status[0] = 200
		assert catatan and "kunci-uji-gemini" not in repr(catatan), "the key never reaches the log"

		# the cap per user and hour
		frappe.cache.set(frappe.cache.make_key(f"bpt_suara_sesi:{OPERATOR}"), BATAS_SESI)
		n = len(terkirim)
		assert "Terlalu banyak" in sesi().get("error", "") and len(terkirim) == n, "past the cap: no call"

		# a relayed tool: read-only, as the asker, with what the panel acts on
		r = alat("ringkasan_bpt", {})
		assert not r["salah"] and pf in r["hasil"], r
		r = alat("kendali_twin", '{"aksi": "awal", "bpt": "%s"}' % pf)
		assert not r["salah"] and r.get("twin"), r
		r = alat("tidak_ada", {})
		assert r["salah"] and "tidak ada" in r["hasil"], r
		r = alat("cari_data", {"doctype": "User"})
		assert r["salah"], "a doctype outside the module allow-list"
		assert alat("buat_laporan", "bukan json")["salah"], "args that are no object"

		# refusals: Guest, Setelan Akses `suara` off, the copy
		frappe.set_user("Guest")
		assert ditolak(sesi) and ditolak(lambda: alat("ringkasan_bpt", {})), "Guest"
		assert ditolak(pilihan) and ditolak(lambda: pilih("id-id-tutor-1")), "Guest picks nothing"
		# an SPBE-only operator talks since 2026-12-09, on its own topic: a BPT tool is as unknown as a made-up one
		frappe.set_user(spbe_op)
		frappe.local.cache.pop("bpt_asisten_topik", None)
		assert sesi().get("token"), "an SPBE-only operator talks"
		teks = terkirim[-1][1]["json"]["bidiGenerateContentSetup"]["systemInstruction"]["parts"][0]["text"]
		assert "ringkasan_spbe" in teks and "ringkasan_bpt" not in teks, "the SPBE operator's persona"
		r = alat("ringkasan_bpt", {})
		assert r["salah"] and "tidak ada" in r["hasil"], r
		assert not alat("ringkasan_spbe", {})["salah"], "its own SPBE summary"
		frappe.set_user(OPERATOR)
		asli_lolos = akses._lolos
		akses._lolos = lambda f, user=None: f != "suara" and asli_lolos(f, user)
		try:
			assert ditolak(sesi) and ditolak(lambda: alat("ringkasan_bpt", {})), "suara off"
		finally:
			akses._lolos = asli_lolos
		asisten.aktif = lambda: False
		assert ditolak(sesi) and ditolak(lambda: alat("ringkasan_bpt", {})), "the copy"
		assert ditolak(lambda: pilih("id-id-tutor-1")) and frappe.defaults.get_user_default(DIPILIH) is None, "no pick on the copy"
		asisten.aktif = asli_aktif
		frappe.set_user(PERTAMINA_USER)
		assert sesi().get("token"), "Pertamina talks too"

		# another company's BPT: never in an asker's response, never the BPT a station move reads (leak hunt 2026-12-08)
		mbd = "operator@mebidangro.test"
		frappe.set_user(mbd)
		punya = set(asisten.bpt_terlihat())
		lain = frappe.get_all("Plant Floor", filters={**peran.BPT, "name": ("not in", list(punya))}, pluck="name", limit=1)
		assert punya and lain, "run bpt.setup.seed_demo first (MBD's operator and another BPT)"
		assert lain[0] not in frappe.as_json(sesi(terbuka=lain[0])), "another BPT's name reached the browser"
		r = alat("kendali_twin", {"aksi": "stasiun", "stasiun": 1}, terbuka=lain[0])
		stasiun = frappe.parse_json(r["hasil"]).get("stasiun")
		assert not r["salah"] and frappe.db.get_value("Workstation", stasiun, "plant_floor") in punya, r
		# the door: bpt.suara.* needs both asisten and suara (peran.METODE_FITUR), whatever route reaches it
		for mati in ("asisten", "suara"):
			akses._lolos = lambda f, user=None, mati=mati: f != mati and asli_lolos(f, user)
			try:
				for m in ("bpt.suara.sesi", "bpt.suara.alat", "bpt.suara.pilihan", "bpt.suara.pilih"):
					assert ditolak(lambda m=m: peran._fitur_metode(m, frappe._dict())), f"{m} with {mati} off"
			finally:
				akses._lolos = asli_lolos
	finally:
		requests.post, asisten._log, asisten.aktif = asli_post, asli_log, asli_aktif
		nol()
		for k, v in asli.items():
			frappe.local.conf.pop(k, None)
			if v is not None:
				frappe.local.conf[k] = v
		frappe.set_user("Administrator")
		frappe.db.rollback()
	print("suara ok")
