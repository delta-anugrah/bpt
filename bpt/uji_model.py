"""Developer > Uji Model (Abel 2026-11-19): upload up to `MAKS_GAMBAR` panoramas, tick several AI models, see each
model's read of each photo's NRP and production date side by side, with its time and cost, and a per-model summary
(right, Lolos, time, cost). Picks the camera's second reader (`bpt_kamera_model` on Setelan Kamera) by evidence
instead of the uji-banding script.

Same reader as production (`baca_manual._claude` with the same prompt, keys and stacked strips), so a result here is
what that model would do on the line. Nothing is stored as a retest or a Baca Kamera row (its calls don't count toward
the daily cap): the images and the answers live in the cache for `UMUR` seconds. One background job per test runs the
calls `PARALEL` at a time in threads (network only: keys resolved first, no frappe.local in a thread) and stores each
answer as it comes; the page polls `hasil`. A web thread held for minutes would starve the demo's one worker, and one
RQ job per call would queue behind each other on it. System Manager only, modes tunggal and sumber (where the keys
live). No key or model answer text beyond the two fields ever goes to the page; a failure is a fixed text from its type
or HTTP status."""

import base64
import io
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import frappe
from frappe.rate_limiter import rate_limit

from bpt import baca_manual

UMUR = 1800  # s: the uploads and their answers in the cache (a 10 x 6 test runs a few minutes)
MAKS_GAMBAR = 10
MAKS_MB = 5  # each decoded upload; a panorama is ~100 KB
MAKS_PIKSEL = 40_000_000  # refuses a decompression bomb before PIL decodes it
MAKS_LEBAR, MAKS_TINGGI = 20_000, 4_000  # JPEG's 65535 px side; `tumpuk` makes a 4x taller image (leak hunt 2026-11-19)
MAKS_MODEL = 6
PARALEL = 6  # model calls at once inside the job
WAKTU_JOB = 1200  # s: 60 calls, 6 at a time, up to 60 s each, and a margin
PANGGILAN_PER_JAM = 300  # model calls per user an hour: rate_limit keys on an IP a proxy may let the client pick
KUNCI_CACHE = "bpt_uji_model:"
# USD per photo read, measured on demo-bpt 2026-11-19 (3 sample panoramas, stacked; opus from HARGA, 2x sonnet). A
# guide for the page's price tags and the estimate before Baca, not a bill: thinking length varies per photo.
PERKIRAAN = {
	"claude-sonnet-5-5": 0.006,
	"claude-opus-5-5": 0.012,
	"claude-haiku-5-5": 0.0005,
	"openai/gpt-5.5": 0.026,
	"google/gemini-3.1-pro-preview": 0.032,
	"qwen/qwen4-max": 0.0032,
}
MAHAL, SEDANG = 0.02, 0.005  # USD per photo: from these up a model is tagged Mahal (red) / Sedang (orange)


def tingkat(usd: float | None) -> str:
	"""The page's price tag: Mahal, Sedang, Murah, or "" for a model with no estimate yet."""
	if usd is None:
		return ""
	return "Mahal" if usd >= MAHAL else "Sedang" if usd >= SEDANG else "Murah"


def model_pilihan() -> list[str]:
	"""The models Setelan Kamera offers (its Select, minus the blank): one list for both screens."""
	opsi = frappe.get_meta("Setelan Kamera").get_field("model").options or ""
	return [m.strip() for m in opsi.split("\n") if m.strip()]


def _jaga() -> bool:
	return baca_manual._jaga_dev()  # PermissionError for anyone but a System Manager; False outside tunggal/sumber


@frappe.whitelist(methods=["GET"])
def daftar() -> dict:
	"""The page's model list: each with its provider and whether that provider's key is set; the line's current model."""
	if not _jaga():
		return {"ok": False, "pesan": "Tidak dipakai di mode server ini."}
	return {
		"ok": True,
		"dipakai": baca_manual._model(),
		"maks_gambar": MAKS_GAMBAR,
		"maks_mb": MAKS_MB,
		"model": [
			{
				"model": m,
				"penyedia": "OpenRouter" if baca_manual._lewat_or(m) else "Anthropic",
				"kunci": bool(baca_manual._kunci(m)),
				"perkiraan": PERKIRAAN.get(m),
				"tingkat": tingkat(PERKIRAAN.get(m)),
			}
			for m in model_pilihan()
		],
	}


def _gambar(isi: str, tumpuk: bool) -> bytes:
	"""One upload (base64, a data URI prefix allowed) checked and re-encoded as a plain JPEG, stacked like production
	unless `tumpuk` is off. Raises ValueError with the page's text."""
	from PIL import Image

	isi = (isi or "").split(",", 1)[-1] if isinstance(isi, str) else ""
	if not isi or len(isi) > MAKS_MB * 1024 * 1024 * 4 // 3 + 4:
		raise ValueError(f"kosong atau lebih dari {MAKS_MB} MB.")
	try:
		mentah = base64.b64decode(isi, validate=True)
		# JPEG and PNG only: Pillow would hand an EPS to Ghostscript (leak hunt 2026-11-19)
		img = Image.open(io.BytesIO(mentah), formats=["JPEG", "PNG"])
		if img.width * img.height > MAKS_PIKSEL or img.width > MAKS_LEBAR or img.height > MAKS_TINGGI:
			raise ValueError
		keluar = io.BytesIO()
		img.convert("RGB").save(keluar, "JPEG", quality=90)
		jpeg = keluar.getvalue()
		return baca_manual.tumpuk(jpeg) if tumpuk else jpeg
	except Exception:
		raise ValueError(
			f"bukan gambar JPEG atau PNG yang bisa dibuka (paling besar {MAKS_LEBAR} x {MAKS_TINGGI} piksel)."
		) from None


def _daftar(x) -> list:
	"""The upload argument as a list: a JSON list from the page, or one image."""
	if isinstance(x, str) and x.lstrip().startswith("["):
		try:
			x = frappe.parse_json(x)
		except Exception:
			return []
	if isinstance(x, str):
		return [x]
	return x if isinstance(x, list) else []


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=20, seconds=600)
def uji(gambar=None, model=None, tumpuk=1) -> dict:
	"""Start one test: {ok, id, gambar (what the models see, one data URI per photo), hasil (answered at once: no
	key)}; answers are keyed `<photo index>|<model>`."""
	if not _jaga():
		return {"ok": False, "pesan": "Tidak dipakai di mode server ini."}
	pilih = frappe.parse_json(model) if isinstance(model, str) else model
	sah = model_pilihan()
	if not isinstance(pilih, list) or not pilih or len(pilih) > MAKS_MODEL or any(m not in sah for m in pilih):
		return {"ok": False, "pesan": f"Pilih 1 sampai {MAKS_MODEL} model dari daftar."}
	pilih = list(dict.fromkeys(pilih))
	daftar_ = _daftar(gambar)
	if not daftar_ or len(daftar_) > MAKS_GAMBAR:
		return {"ok": False, "pesan": f"Pilih 1 sampai {MAKS_GAMBAR} gambar."}
	berkunci = [m for m in pilih if baca_manual._kunci(m)]
	panggilan = len(daftar_) * len(berkunci)
	hitung = frappe.cache.make_key(f"bpt_uji_model_jam:{frappe.session.user}")
	if int(frappe.cache.get(hitung) or 0) + panggilan > PANGGILAN_PER_JAM:
		return {"ok": False, "pesan": f"Batas {PANGGILAN_PER_JAM} panggilan model per jam tercapai, coba lagi nanti."}
	jpeg = []
	for i, isi in enumerate(daftar_):
		try:
			jpeg.append(_gambar(isi, str(tumpuk) not in ("0", "", "false", "False")))
		except ValueError as e:
			return {"ok": False, "pesan": f"Gambar {i + 1} {e}"}
	if panggilan and frappe.cache.incrby(hitung, panggilan) == panggilan:
		frappe.cache.expire(hitung, 3600)
	uid = frappe.generate_hash(length=16)
	akar = KUNCI_CACHE + uid
	frappe.cache.set_value(akar, {"user": frappe.session.user, "model": pilih, "n": len(jpeg)}, expires_in_sec=UMUR)
	for i, j in enumerate(jpeg):
		frappe.cache.set_value(f"{akar}:gambar:{i}", base64.b64encode(j).decode(), expires_in_sec=UMUR)
	langsung = {}
	for m in pilih:
		if m in berkunci:
			continue
		for i in range(len(jpeg)):
			langsung[f"{i}|{m}"] = _simpan(uid, i, m, {"ok": False, "pesan": "Kunci belum diisi (Developer > Kunci API)."})
	if berkunci:
		frappe.enqueue("bpt.uji_model._jalan", queue="long", timeout=WAKTU_JOB, job_id=f"uji_model:{uid}", uid=uid)
	return {
		"ok": True,
		"id": uid,
		"gambar": ["data:image/jpeg;base64," + base64.b64encode(j).decode() for j in jpeg],
		"hasil": langsung,
	}


def _simpan(uid: str, i: int, model: str, h: dict) -> dict:
	h = {"gambar": i, "model": model, **h}
	frappe.cache.set_value(f"{KUNCI_CACHE}{uid}:hasil:{i}|{model}", h, expires_in_sec=UMUR)
	return h


def _sebab(e: Exception) -> str:
	"""A fixed text from the failure's type or HTTP status only: an SDK error's text may echo request details."""
	nama = type(e).__name__
	kode = getattr(e, "status_code", None)
	if isinstance(e, RuntimeError) and str(e).startswith("openrouter: "):
		kode = str(e).split(": ", 1)[1]
	kode = str(kode or "")
	if kode in ("401", "403") or nama in ("AuthenticationError", "PermissionDeniedError"):
		return "Kunci ditolak."
	if kode == "402":
		return "Kredit OpenRouter habis."
	if kode == "404" or nama == "NotFoundError":
		return "Model tidak dikenal penyedianya."
	if kode == "429" or nama == "RateLimitError":
		return "Penyedia sibuk atau batas tercapai, coba lagi."
	if "Timeout" in nama or kode == "ReadTimeout":
		return "Waktu habis, model tidak menjawab."
	if nama in ("JSONDecodeError", "ValueError", "KeyError", "IndexError", "TypeError"):
		return "Jawaban model bukan JSON yang diminta."
	return f"Gagal ({kode or nama})."


def _satu(jpeg: bytes, model: str, kunci: str) -> tuple[dict | None, Exception | None, float]:
	"""One call in a worker thread: network only, never frappe."""
	mulai = time.monotonic()
	try:
		return baca_manual._claude(jpeg, model, kunci), None, round(time.monotonic() - mulai, 1)
	except Exception as e:
		return None, e, round(time.monotonic() - mulai, 1)


def _jalan(uid: str) -> None:
	"""Job: every keyed model reads every stored photo, `PARALEL` at a time; each answer (or a fixed failure text)
	goes to the cache as it comes. Never raises."""
	try:
		akar = KUNCI_CACHE + uid
		info = frappe.cache.get_value(akar)
		if not isinstance(info, dict):
			return
		kunci = {m: baca_manual._kunci(m) for m in info["model"]}
		kunci = {m: k for m, k in kunci.items() if k}
		gambar = {}
		for i in range(info["n"]):
			isi = frappe.cache.get_value(f"{akar}:gambar:{i}")
			if isi:
				gambar[i] = base64.b64decode(isi)
			else:
				for m in kunci:
					_simpan(uid, i, m, {"ok": False, "pesan": "Gambar sudah kedaluwarsa, unggah lagi."})
		with ThreadPoolExecutor(max_workers=PARALEL) as kolam:
			tugas = {kolam.submit(_satu, g, m, k): (i, m) for i, g in gambar.items() for m, k in kunci.items()}
			for f in as_completed(tugas):
				i, m = tugas[f]
				c, e, detik = f.result()
				if e is not None:
					frappe.log_error("BPT: uji model", type(e).__name__)
					_simpan(uid, i, m, {"ok": False, "pesan": _sebab(e), "detik": detik})
					continue
				_simpan(
					uid,
					i,
					m,
					{
						"ok": True,
						"no_seri": (c["no_seri"] or "")[:140],
						"produksi": (c["produksi"] or "")[:140],
						"nrp": baca_manual.normal_nrp(c["no_seri"]),  # None: not 3-3-6 or holds a ?
						"prod": baca_manual.normal_prod(c["produksi"]),
						"detik": detik,
						"biaya": c.get("biaya") or 0,
						"masuk": c["masuk"],
						"keluar": c["keluar"],
					},
				)
	except Exception as e:
		frappe.log_error("BPT: uji model jalan", type(e).__name__)


@frappe.whitelist(methods=["GET"])
def hasil(id=None) -> dict:
	"""The answers so far of the caller's own test `id`: {ok, hasil: {"<photo>|<model>": {...}}, selesai}."""
	if not _jaga():
		return {"ok": False, "pesan": "Tidak dipakai di mode server ini."}
	akar = KUNCI_CACHE + str(id or "")
	info = frappe.cache.get_value(akar) if id else None
	if not isinstance(info, dict) or info.get("user") != frappe.session.user:  # `<id>:gambar:0` is a string
		return {"ok": False, "pesan": "Uji ini sudah kedaluwarsa, unggah lagi."}
	h = {}
	for i in range(info["n"]):
		for m in info["model"]:
			x = frappe.cache.get_value(f"{akar}:hasil:{i}|{m}")
			if x:
				h[f"{i}|{m}"] = x
	semua = info["n"] * len(info["model"])
	if len(h) < semua and _job_mati(id):  # killed (out of memory, timeout): answer the rest, no 20-minute spinner
		for i in range(info["n"]):
			for m in info["model"]:
				h.setdefault(f"{i}|{m}", {"gambar": i, "model": m, "ok": False, "pesan": "Job berhenti sebelum model ini menjawab, coba lagi dengan lebih sedikit foto atau model."})
	return {"ok": True, "hasil": h, "selesai": len(h) == semua}


def _job_mati(uid: str) -> bool:
	from frappe.utils.background_jobs import get_job_status

	try:
		return get_job_status(f"uji_model:{uid}") in ("failed", "stopped", "canceled")  # rq's JobStatus is a str Enum
	except Exception:
		return False


# ---------------------------------------------------------------- self-check


def _check():
	"""bench --site <site> execute bpt.uji_model._check: roles, modes, the uploads' checks, a model with no key, a job's
	answers for several photos (in threads, the ticked model and its own key) and its failures (models faked: no
	network, no cost), the hourly cap, another user's test refused, nothing stored in the DB."""
	from PIL import Image

	from bpt import replikasi

	asli = dict(
		claude=baca_manual._claude, conf=baca_manual._conf, enqueue=frappe.enqueue, mode=replikasi.mode, log=frappe.log_error
	)
	antre = []
	kunci = {"bpt_kamera_kunci": "kunci-uji", "bpt_openrouter_kunci": None}
	frappe.enqueue = lambda *a, **k: antre.append(k)
	frappe.log_error = lambda *a, **k: None
	baca_manual._conf = lambda k, bawaan=None: kunci[k] if k in kunci else asli["conf"](k, bawaan)
	replikasi.mode = lambda: "tunggal"
	baris_awal = frappe.db.count("Baca Kamera"), frappe.db.count("Retest Tabung")
	pengguna = frappe.session.user
	jam = frappe.cache.make_key("bpt_uji_model_jam:Administrator")
	frappe.cache.delete(jam)  # this check's own tests must not eat into, nor hit, the hourly cap
	try:
		frappe.set_user("Administrator")
		pilihan = model_pilihan()
		assert "claude-sonnet-5-5" in pilihan and "" not in pilihan and all(
			"/" in m for m in pilihan if not m.startswith("claude-")
		), pilihan
		d = daftar()
		assert d["ok"] and {x["model"] for x in d["model"]} == set(pilihan) and d["maks_gambar"] == MAKS_GAMBAR
		kartu = {x["model"]: x for x in d["model"]}
		assert kartu["claude-sonnet-5-5"]["kunci"] and kartu["claude-sonnet-5-5"]["penyedia"] == "Anthropic"
		assert not kartu["openai/gpt-5.5"]["kunci"] and kartu["openai/gpt-5.5"]["penyedia"] == "OpenRouter"
		assert "kunci-uji" not in frappe.as_json(d), "a key reached the page"
		assert set(PERKIRAAN) == set(pilihan), ("every Setelan Kamera model needs its price in PERKIRAAN", pilihan)
		assert kartu["google/gemini-3.1-pro-preview"]["tingkat"] == "Mahal" and kartu["claude-haiku-5-5"]["tingkat"] == "Murah"
		assert kartu["claude-sonnet-5-5"]["tingkat"] == "Sedang" and tingkat(None) == ""

		def gb(ukuran=(4000, 100), fmt="PNG", warna=(120, 160, 40)):
			b = io.BytesIO()
			Image.new("RGB", ukuran, warna).save(b, fmt)
			return base64.b64encode(b.getvalue()).decode()

		png = gb()
		satu = '["claude-sonnet-5-5"]'
		# the uploads' checks
		for arg, pesan in (
			({"gambar": png, "model": "[]"}, "Pilih 1"),
			({"gambar": png, "model": '["bukan/model"]'}, "Pilih 1"),
			({"gambar": png, "model": frappe.as_json(pilihan + ["x"])}, "Pilih 1"),
			({"gambar": "", "model": satu}, "Gambar 1 kosong"),
			({"gambar": "[]", "model": satu}, "Pilih 1 sampai 10 gambar"),
			({"gambar": frappe.as_json([png] * (MAKS_GAMBAR + 1)), "model": satu}, "Pilih 1 sampai 10 gambar"),
			({"gambar": base64.b64encode(b"bukan gambar").decode(), "model": satu}, "bukan gambar"),
			({"gambar": frappe.as_json([png, gb(fmt="TIFF")]), "model": satu}, "Gambar 2 bukan gambar"),
		):
			h = uji.__wrapped__(**arg)  # past rate_limit (it keys on a request's IP)
			assert not h["ok"] and pesan in h["pesan"], (arg.get("model"), h)
		# leak hunt 2026-11-19: other formats (EPS goes to Ghostscript), shapes JPEG or `tumpuk` can't take, a bomb
		for bentuk, fmt in (((200, 100), "GIF"), ((30000, 10), "PNG"), ((600, 5000), "PNG"), ((9000, 5000), "JPEG")):
			h = uji.__wrapped__(gambar=gb(bentuk, fmt, (0, 0, 0)), model=satu)
			assert not h["ok"] and "bukan gambar" in h["pesan"], (fmt, bentuk, h)
		assert not antre and not frappe.cache.get(jam), "a refused test ran or counted calls"

		# two photos, two models: one job for the keyed model, the other has no key and answers at once
		h = uji.__wrapped__(
			gambar=frappe.as_json(["data:image/png;base64," + png, gb(warna=(10, 20, 30))]),
			model='["claude-sonnet-5-5", "openai/gpt-5.5"]',
		)
		assert h["ok"] and len(h["gambar"]) == 2 and h["gambar"][0].startswith("data:image/jpeg;base64,"), h.get("pesan")
		lihat = Image.open(io.BytesIO(base64.b64decode(h["gambar"][0].split(",", 1)[1])))
		assert lihat.size == (1090, 400), ("stacked like production", lihat.size)
		assert set(h["hasil"]) == {"0|openai/gpt-5.5", "1|openai/gpt-5.5"} and "Kunci API" in h["hasil"]["0|openai/gpt-5.5"]["pesan"]
		assert antre == [{"queue": "long", "timeout": WAKTU_JOB, "job_id": f"uji_model:{h['id']}", "uid": h["id"]}], antre
		assert int(frappe.cache.get(jam)) == 2, "only the keyed calls count toward the hourly cap"
		r = hasil(h["id"])
		assert r["ok"] and not r["selesai"] and set(r["hasil"]) == set(h["hasil"])
		assert hasil(h["id"] + ":gambar:0") == {"ok": False, "pesan": "Uji ini sudah kedaluwarsa, unggah lagi."}
		mati = globals()["_job_mati"]
		globals()["_job_mati"] = lambda uid: uid == h["id"]  # the worker killed the job (out of memory)
		try:
			r = hasil(h["id"])
			assert r["selesai"] and "Job berhenti" in r["hasil"]["1|claude-sonnet-5-5"]["pesan"], r
			assert "Kunci API" in r["hasil"]["0|openai/gpt-5.5"]["pesan"], "a stored answer stays"
		finally:
			globals()["_job_mati"] = mati
		assert not _job_mati(h["id"]), "a job never enqueued is not dead"

		dipanggil = []

		def palsu(gambar, model=None, kunci=None):
			dipanggil.append((model, kunci))
			if len(dipanggil) == 2:  # threads: which photo gets it varies, the asserts sort by `masuk`
				return {"no_seri": "10?-002-170315", "produksi": None, "masuk": 1, "keluar": 1, "biaya": 0}
			return {"no_seri": "106-002-170315", "produksi": "PROD 10-2017", "masuk": 900, "keluar": 300, "biaya": 0.0048}

		baca_manual._claude = palsu
		_jalan(h["id"])
		assert sorted(dipanggil) == [("claude-sonnet-5-5", "kunci-uji")] * 2, ("each photo, the model's own key", dipanggil)
		r = hasil(h["id"])
		assert r["selesai"] and len(r["hasil"]) == 4, r
		jawab = sorted((r["hasil"][f"{i}|claude-sonnet-5-5"] for i in (0, 1)), key=lambda x: x["masuk"])
		assert jawab[0]["no_seri"] == "10?-002-170315" and jawab[0]["nrp"] is None and jawab[0]["prod"] is None, jawab[0]
		assert jawab[1]["nrp"] == "106-002-170315" and jawab[1]["prod"] == "PROD 10-2017" and jawab[1]["biaya"] == 0.0048

		# a failure is a fixed text
		for galat, teks in (
			(RuntimeError("openrouter: 401"), "Kunci ditolak."),
			(RuntimeError("openrouter: 402"), "Kredit OpenRouter habis."),
			(ValueError("bukan objek"), "bukan JSON"),
			(TimeoutError(), "Waktu habis"),
		):

			def gagal(g, m=None, k=None, e=galat):
				raise e

			baca_manual._claude = gagal
			_jalan(h["id"])
			x = hasil(h["id"])["hasil"]["1|claude-sonnet-5-5"]
			assert not x["ok"] and teks in x["pesan"], (galat, x)
		frappe.cache.delete_value(KUNCI_CACHE + h["id"] + ":gambar:1")
		_jalan(h["id"])
		assert "kedaluwarsa" in hasil(h["id"])["hasil"]["1|claude-sonnet-5-5"]["pesan"]
		h2 = uji.__wrapped__(gambar=png, model=satu, tumpuk=0)
		assert Image.open(io.BytesIO(base64.b64decode(h2["gambar"][0].split(",", 1)[1]))).size == (4000, 100), "tumpuk off"
		frappe.cache.set(jam, PANGGILAN_PER_JAM - 1)
		h3 = uji.__wrapped__(gambar=frappe.as_json([png, png]), model=satu)
		assert not h3["ok"] and "Batas" in h3["pesan"], ("two calls past the hourly cap", h3)
		frappe.cache.delete(jam)

		# another System Manager can't read this test; non-System-Managers are refused; other modes answer a line
		pemilik = frappe.db.get_value("Has Role", {"role": "Pemilik BPT", "parenttype": "User"}, "parent")
		admin_lain = next(
			(
				u
				for u in frappe.get_all("Has Role", {"role": "System Manager", "parenttype": "User"}, pluck="parent")
				if u not in ("Administrator", "admin@example.com")
			),
			None,
		)
		if admin_lain:
			frappe.set_user(admin_lain)
			assert not hasil(h["id"])["ok"], "another user read this test"
		for siapa in filter(None, (pemilik, "Guest")):
			frappe.set_user(siapa)
			for f, kw in ((daftar, {}), (hasil, {"id": h["id"]}), (uji.__wrapped__, {"gambar": png, "model": "[]"})):
				try:
					f(**kw)
					raise AssertionError(f"{siapa} reached {f.__name__}")
				except frappe.PermissionError:
					pass
		frappe.set_user("Administrator")
		replikasi.mode = lambda: "salinan"
		assert daftar() == {"ok": False, "pesan": "Tidak dipakai di mode server ini."} and not uji.__wrapped__()["ok"]
		assert (frappe.db.count("Baca Kamera"), frappe.db.count("Retest Tabung")) == baris_awal, "a test wrote rows"
	finally:
		frappe.cache.delete(jam)
		baca_manual._claude, baca_manual._conf = asli["claude"], asli["conf"]
		frappe.enqueue, replikasi.mode, frappe.log_error = asli["enqueue"], asli["mode"], asli["log"]
		frappe.set_user(pengguna)
	print("uji_model._check: OK")
