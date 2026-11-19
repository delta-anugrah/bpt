"""Developer > Uji Model (Abel 2026-11-19): upload one panorama, tick several AI models, see each one's read of the NRP
and production date side by side, with its time and cost. Picks the camera's second reader (`bpt_kamera_model` on
Setelan Kamera) by evidence instead of the uji-banding script.

Same reader as production (`baca_manual._claude` with the same prompt, keys and stacked strips), so a result here is
what that model would do on the line. Nothing is stored as a retest or a Baca Kamera row (its calls don't count toward
the daily cap): the image and the answers live in the cache for `UMUR` seconds. Each model runs as a background job
and the page polls `hasil`: a web thread held 20-60 s per model would starve the demo's one worker (4 threads).
System Manager only, modes tunggal and sumber (where the keys live). No key or model answer text beyond the two
fields ever goes to the page; a failure is a fixed text from its type or HTTP status."""

import base64
import io
import time

import frappe
from frappe.rate_limiter import rate_limit

from bpt import baca_manual

UMUR = 900  # s: the upload and its answers in the cache
MAKS_MB = 12  # the decoded upload
MAKS_PIKSEL = 40_000_000  # a panorama is ~4000 x 400; refuses a decompression bomb before PIL decodes it
MAKS_LEBAR, MAKS_TINGGI = 20_000, 4_000  # JPEG's 65535 px side; `tumpuk` makes a 4x taller image (leak hunt 2026-11-19)
MAKS_MODEL = 6
UJI_PER_JAM = 30  # tests per user an hour: rate_limit keys on an IP a proxy may let the client pick
KUNCI_CACHE = "bpt_uji_model:"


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
		"model": [
			{
				"model": m,
				"penyedia": "OpenRouter" if baca_manual._lewat_or(m) else "Anthropic",
				"kunci": bool(baca_manual._kunci(m)),
			}
			for m in model_pilihan()
		],
	}


def _gambar(isi: str, tumpuk: bool) -> bytes:
	"""The upload (base64, a data URI prefix allowed) checked and re-encoded as a plain JPEG, stacked like production
	unless `tumpuk` is off. Raises ValueError with the page's text."""
	from PIL import Image

	isi = (isi or "").split(",", 1)[-1]
	if not isi or len(isi) > MAKS_MB * 1024 * 1024 * 4 // 3 + 4:
		raise ValueError(f"Pilih satu gambar, paling besar {MAKS_MB} MB.")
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
			f"Berkas bukan gambar JPEG atau PNG yang bisa dibuka (paling besar {MAKS_LEBAR} x {MAKS_TINGGI} piksel)."
		) from None


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=20, seconds=600)
def uji(gambar=None, model=None, tumpuk=1) -> dict:
	"""Start one test: {ok, id, gambar (what the models see, a data URI), hasil (models answered at once: no key)}."""
	if not _jaga():
		return {"ok": False, "pesan": "Tidak dipakai di mode server ini."}
	pilih = frappe.parse_json(model) if isinstance(model, str) else model
	sah = model_pilihan()
	if not isinstance(pilih, list) or not pilih or len(pilih) > MAKS_MODEL or any(m not in sah for m in pilih):
		return {"ok": False, "pesan": f"Pilih 1 sampai {MAKS_MODEL} model dari daftar."}
	pilih = list(dict.fromkeys(pilih))
	hitung = frappe.cache.make_key(f"bpt_uji_model_jam:{frappe.session.user}")
	if int(frappe.cache.get(hitung) or 0) >= UJI_PER_JAM:
		return {"ok": False, "pesan": f"Batas {UJI_PER_JAM} uji per jam tercapai, coba lagi nanti."}
	if frappe.cache.incrby(hitung, 1) == 1:
		frappe.cache.expire(hitung, 3600)
	try:
		jpeg = _gambar(gambar, str(tumpuk) not in ("0", "", "false", "False"))
	except ValueError as e:
		return {"ok": False, "pesan": str(e)}
	uid = frappe.generate_hash(length=16)
	akar = KUNCI_CACHE + uid
	frappe.cache.set_value(akar, {"user": frappe.session.user, "model": pilih}, expires_in_sec=UMUR)
	frappe.cache.set_value(akar + ":gambar", base64.b64encode(jpeg).decode(), expires_in_sec=UMUR)
	langsung = {}
	for m in pilih:
		if not baca_manual._kunci(m):
			langsung[m] = _simpan(uid, m, {"ok": False, "pesan": "Kunci belum diisi (Developer > Kunci API)."})
			continue
		frappe.enqueue("bpt.uji_model._jalan", queue="default", timeout=150, uid=uid, model=m)
	return {
		"ok": True,
		"id": uid,
		"gambar": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(),
		"hasil": langsung,
	}


def _simpan(uid: str, model: str, h: dict) -> dict:
	h = {"model": model, **h}
	frappe.cache.set_value(f"{KUNCI_CACHE}{uid}:hasil:{model}", h, expires_in_sec=UMUR)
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


def _jalan(uid: str, model: str) -> None:
	"""Job: one model reads the stored image. Never raises; the answer (or a fixed failure text) goes to the cache."""
	try:
		isi = frappe.cache.get_value(f"{KUNCI_CACHE}{uid}:gambar")
		if not isi:
			_simpan(uid, model, {"ok": False, "pesan": "Gambar sudah kedaluwarsa, unggah lagi."})
			return
		mulai = time.monotonic()
		try:
			c = baca_manual._claude(base64.b64decode(isi), model)
		except Exception as e:
			frappe.log_error("BPT: uji model", type(e).__name__)
			_simpan(uid, model, {"ok": False, "pesan": _sebab(e), "detik": round(time.monotonic() - mulai, 1)})
			return
		_simpan(
			uid,
			model,
			{
				"ok": True,
				"no_seri": (c["no_seri"] or "")[:140],
				"produksi": (c["produksi"] or "")[:140],
				"nrp": baca_manual.normal_nrp(c["no_seri"]),  # None: not 3-3-6 or holds a ?
				"prod": baca_manual.normal_prod(c["produksi"]),
				"detik": round(time.monotonic() - mulai, 1),
				"biaya": c.get("biaya") or 0,
				"masuk": c["masuk"],
				"keluar": c["keluar"],
			},
		)
	except Exception as e:
		frappe.log_error("BPT: uji model jalan", type(e).__name__)


@frappe.whitelist(methods=["GET"])
def hasil(id=None) -> dict:
	"""The answers so far of the caller's own test `id`: {ok, hasil: {model: {...}}, selesai}."""
	if not _jaga():
		return {"ok": False, "pesan": "Tidak dipakai di mode server ini."}
	akar = KUNCI_CACHE + str(id or "")
	info = frappe.cache.get_value(akar) if id else None
	if not isinstance(info, dict) or info.get("user") != frappe.session.user:  # `<id>:gambar` is a string
		return {"ok": False, "pesan": "Uji ini sudah kedaluwarsa, unggah lagi."}
	h = {}
	for m in info["model"]:
		x = frappe.cache.get_value(f"{akar}:hasil:{m}")
		if x:
			h[m] = x
	return {"ok": True, "hasil": h, "selesai": len(h) == len(info["model"])}


# ---------------------------------------------------------------- self-check


def _check():
	"""bench --site <site> execute bpt.uji_model._check: roles, modes, the upload's checks, a model with no key, a job's
	answer and a failure (models faked: no network, no cost), another user's test refused, nothing stored in the DB."""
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
		assert d["ok"] and {x["model"] for x in d["model"]} == set(pilihan)
		kartu = {x["model"]: x for x in d["model"]}
		assert kartu["claude-sonnet-5-5"]["kunci"] and kartu["claude-sonnet-5-5"]["penyedia"] == "Anthropic"
		assert not kartu["openai/gpt-5.5"]["kunci"] and kartu["openai/gpt-5.5"]["penyedia"] == "OpenRouter"
		assert "kunci-uji" not in frappe.as_json(d), "a key reached the page"

		buf = io.BytesIO()
		Image.new("RGB", (4000, 100), (120, 160, 40)).save(buf, "PNG")
		png = base64.b64encode(buf.getvalue()).decode()
		# the upload's checks
		for arg, pesan in (
			({"gambar": png, "model": "[]"}, "Pilih 1"),
			({"gambar": png, "model": '["bukan/model"]'}, "Pilih 1"),
			({"gambar": png, "model": frappe.as_json(pilihan + ["x"])}, "Pilih 1"),
			({"gambar": "", "model": '["claude-sonnet-5-5"]'}, "Pilih satu gambar"),
			({"gambar": base64.b64encode(b"bukan gambar").decode(), "model": '["claude-sonnet-5-5"]'}, "bukan gambar"),
		):
			h = uji.__wrapped__(**arg)  # past rate_limit (it keys on a request's IP)
			assert not h["ok"] and pesan in h["pesan"], (arg.get("model"), h)
		besar = Image.new("RGB", (9000, 5000))
		b2 = io.BytesIO()
		besar.save(b2, "JPEG", quality=10)
		h = uji.__wrapped__(gambar=base64.b64encode(b2.getvalue()).decode(), model='["claude-sonnet-5-5"]')
		assert not h["ok"] and "bukan gambar" in h["pesan"], "a 45 MP image passed MAKS_PIKSEL"
		# leak hunt 2026-11-19: other formats (EPS goes to Ghostscript), shapes JPEG or `tumpuk` can't take
		for bentuk, fmt in (((200, 100), "TIFF"), ((200, 100), "GIF"), ((30000, 10), "PNG"), ((600, 5000), "PNG")):
			b3 = io.BytesIO()
			Image.new("RGB", bentuk).save(b3, fmt)
			h = uji.__wrapped__(gambar=base64.b64encode(b3.getvalue()).decode(), model='["claude-sonnet-5-5"]')
			assert not h["ok"] and "bukan gambar" in h["pesan"], (fmt, bentuk, h)
		assert not antre

		# two models: one runs as a job, the other has no key and answers at once
		h = uji.__wrapped__(gambar="data:image/png;base64," + png, model='["claude-sonnet-5-5", "openai/gpt-5.5"]')
		assert h["ok"] and h["gambar"].startswith("data:image/jpeg;base64,"), h.get("pesan")
		lihat = Image.open(io.BytesIO(base64.b64decode(h["gambar"].split(",", 1)[1])))
		assert lihat.size == (1090, 400), ("stacked like production", lihat.size)
		assert not h["hasil"]["openai/gpt-5.5"]["ok"] and "Kunci API" in h["hasil"]["openai/gpt-5.5"]["pesan"]
		assert [k["model"] for k in antre] == ["claude-sonnet-5-5"] and antre[0]["uid"] == h["id"]
		r = hasil(h["id"])
		assert r["ok"] and not r["selesai"] and set(r["hasil"]) == {"openai/gpt-5.5"}
		assert hasil(h["id"] + ":gambar") == {"ok": False, "pesan": "Uji ini sudah kedaluwarsa, unggah lagi."}

		dipanggil = []

		def palsu(gambar, model=None):
			dipanggil.append(model)
			return {"no_seri": "106-002-170315", "produksi": "PROD 10-2017", "masuk": 900, "keluar": 300, "biaya": 0.0048}

		baca_manual._claude = palsu
		_jalan(h["id"], "claude-sonnet-5-5")
		assert dipanggil == ["claude-sonnet-5-5"], "the ticked model, not the line's"
		r = hasil(h["id"])
		assert r["selesai"] and r["hasil"]["claude-sonnet-5-5"]["nrp"] == "106-002-170315", r
		assert r["hasil"]["claude-sonnet-5-5"]["prod"] == "PROD 10-2017" and r["hasil"]["claude-sonnet-5-5"]["biaya"] == 0.0048

		# a ? stays visible but is not a valid NRP; a failure is a fixed text
		baca_manual._claude = lambda g, m=None: {"no_seri": "10?-002-170315", "produksi": None, "masuk": 1, "keluar": 1, "biaya": 0}
		_jalan(h["id"], "claude-sonnet-5-5")
		x = hasil(h["id"])["hasil"]["claude-sonnet-5-5"]
		assert x["no_seri"] == "10?-002-170315" and x["nrp"] is None and x["prod"] is None, x
		for galat, teks in (
			(RuntimeError("openrouter: 401"), "Kunci ditolak."),
			(RuntimeError("openrouter: 402"), "Kredit OpenRouter habis."),
			(ValueError("bukan objek"), "bukan JSON"),
			(TimeoutError(), "Waktu habis"),
		):

			def gagal(g, m=None, e=galat):
				raise e

			baca_manual._claude = gagal
			_jalan(h["id"], "claude-sonnet-5-5")
			x = hasil(h["id"])["hasil"]["claude-sonnet-5-5"]
			assert not x["ok"] and teks in x["pesan"], (galat, x)
		frappe.cache.delete_value(KUNCI_CACHE + h["id"] + ":gambar")
		_jalan(h["id"], "claude-sonnet-5-5")
		assert "kedaluwarsa" in hasil(h["id"])["hasil"]["claude-sonnet-5-5"]["pesan"]
		h2 = uji.__wrapped__(gambar=png, model='["claude-sonnet-5-5"]', tumpuk=0)
		assert Image.open(io.BytesIO(base64.b64decode(h2["gambar"].split(",", 1)[1]))).size == (4000, 100), "tumpuk off"
		frappe.cache.set(jam, UJI_PER_JAM)
		h3 = uji.__wrapped__(gambar=png, model='["claude-sonnet-5-5"]')
		assert not h3["ok"] and "Batas" in h3["pesan"], ("the hourly cap per user", h3)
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
