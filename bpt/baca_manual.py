"""The second reader of station 12's camera (Abel 2026-11-17/18): when nexio-pro-vision's read of a cylinder's NRP
and production date is doubtful, Claude reads the same panorama; when Claude is unsure too, our team reads it in a
Telegram group. The retest's camera fields stay blank until one of them settles, or turn NG at `BATAS`. Pertamina
sees a camera result like any other; who read it lives only in Baca Kamera (internal, never replicated).

Spot checks (a fixed count a day, plus every Claude-settled read during the pilot's watch period) and a daily recap
measure how often each reader is wrong; a spot check marked wrong is corrected by a reply.

Design: docs/superpowers/specs/2026-11-17-baca-manual-kamera-design.md. Off unless `bpt_telegram_token`,
`bpt_telegram_grup` and `bpt_telegram_rahasia` are set (reads then behave as before); modes tunggal and sumber
only. No secret ever goes into a log or an error text: Telegram's URL carries the token, so a request error is logged
by its type only."""

import base64
import hashlib
import hmac
import html
import io
import json
import random
import re
import secrets
import time
from datetime import date, timedelta
from urllib.parse import urlparse

import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import add_to_date, get_datetime, getdate, now_datetime, today

from bpt import replikasi, utils

DT = "Baca Kamera"
MODEL = "claude-sonnet-5-5"  # site config bpt_kamera_model overrides (a comparison may pick another)
YAKIN_MIN = 90.0  # nexio's confidence below this is doubtful (tune from the spot checks)
TAHUN_MIN = 1990
BATAS_MENIT = 1  # answer time once the photo is in the group; bpt_kamera_batas_menit overrides (Abel 2026-11-18)
INGAT_DETIK = 10  # a reminder this often until answered or BATAS (Abel 2026-11-18: so the team notices)
JAGA_DETIK = 55  # one `jaga` job ticks this long, every INGAT_DETIK; the cron starts the next
KUNCI_JAGA = "bpt_baca_kamera_jaga"
BATAS_HARIAN = 2000  # Claude calls a day; bpt_kamera_batas_harian overrides; past it reads go to Telegram
ACAK_HARIAN = 20  # spot checks a day; bpt_kamera_acak_harian overrides
WAKTU_CLAUDE = 20  # s
TOKEN_JAM = 24  # the panorama link's life
SIMULASI_PER_JAM = 10  # Simulasi salah baca per user an hour: each spends a model call and posts to the group
POTONG, TINDIH = (
	4,
	120,
)  # the panorama cut into 4 overlapping strips, stacked (Telegram's ratio limit, Claude's size)
COBA_KIRIM = 3
CONTOH_BALAS = "106-002-170315 10-2017"

POLA_NRP = re.compile(r"\d{3}-\d{3}-\d{6}")
POLA_PROD = re.compile(r"\s*(?:PROD\s*)?(\d{1,2})\s*[-/. ]?\s*(\d{4})\s*", re.I)
POLA_BALAS = re.compile(r"\s*(?:NRP\s*)?(-|\d[\d\s./-]*?\d)\s+(-|(?:PROD\s*)?\d{1,2}\s*[-/. ]?\s*\d{4})\s*", re.I)

PROMPT = """Gambar ini panorama badan tabung LPG 3 kg, dipotong jadi beberapa strip yang ditumpuk dari atas ke \
bawah (strip berikutnya lanjutan ke kanan, sedikit tumpang tindih). Cari dua tulisan timbul/cetak:
1. NRP (nomor seri), 12 digit format 3-3-6, contoh 106-002-170315.
2. Tanggal produksi: "PROD" lalu bulan 2 digit dan tahun 4 digit, contoh PROD 10-2017.
Jawab HANYA JSON: {"no_seri": "...", "produksi": "..."}.
Kalau tidak terbaca, isi null. Jangan menebak digit yang tidak terlihat: tulis ? untuk digit yang ragu."""


class _Tunggu(Exception):
	"""Telegram's 429: wait `detik`."""

	def __init__(self, detik: int):
		self.detik = detik


# ---------------------------------------------------------------- config and formats


# What a System Manager may change on the Setelan Kamera form (Developer menu, Abel 2026-11-19): site config key ->
# form field. A blank field falls back to site config, then the module default, so a server set up by set-config keeps
# working with an empty form. Secrets (bot token, webhook secret, Claude key) are never on it: Developer > Kunci API (bpt/kunci_api.py) or make api-key.
SETELAN = {
	"bpt_telegram_grup": "grup",
	"bpt_kamera_batas_menit": "batas_menit",
	"bpt_kamera_yakin_min": "yakin_min",
	"bpt_kamera_batas_harian": "batas_harian",
	"bpt_kamera_acak_harian": "acak_harian",
	"bpt_kamera_awasi_sampai": "awasi_sampai",
	"bpt_kamera_model": "model",
}
# USD per million tokens in / out for the Claude models (uji-banding/pemakaian.py, 2026-11-18); an OpenRouter model's
# cost comes from its own answer (usage.cost)
HARGA = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0), "claude-haiku-5-5": (0.10, 0.50)}
URL_OR = "https://openrouter.ai/api/v1/chat/completions"
WAKTU_OR = 60  # s; OpenRouter's thinking models answer slower than Claude (uji-banding 2026-11-19)


def _setelan():
	try:
		return frappe.get_cached_doc("Setelan Kamera")
	except Exception:  # before the migrate that makes the DocType: site config alone, as before
		return None


def _conf(kunci: str, bawaan=None):
	if kunci in SETELAN and (s := _setelan()) is not None:
		nilai = s.get(SETELAN[kunci])
		if nilai not in (None, ""):
			return nilai
	return replikasi.konfig(kunci, bawaan)


def terpasang() -> bool:
	"""The Telegram path is configured, in a mode that may write retests (never the on-prem copy). The webhook, the
	deadline ticks and the panorama link follow this, so reads held before the form's switch went off still settle."""
	return replikasi.mode() in ("tunggal", "sumber") and all(
		_conf(k) for k in ("bpt_telegram_token", "bpt_telegram_grup", "bpt_telegram_rahasia")
	)


def aktif() -> bool:
	"""Configured and not switched off on the Setelan Kamera form: new holds, sends, spot checks and the recap."""
	s = _setelan()
	return terpasang() and not (s is not None and s.get("aktif") in (0, "0"))


def _angka(nama: str, bawaan: float) -> float:
	nilai = _conf(nama)
	if nilai in (None, ""):
		return bawaan
	try:
		return float(nilai)  # 0 is a real value (bpt_kamera_batas_harian 0: Claude off)
	except TypeError, ValueError:
		return bawaan


def normal_nrp(s) -> str | None:
	"""12 digits, any separators, as 3-3-6; anything else (a `?`, 11 digits) is None."""
	if not isinstance(s, str) or "?" in s:
		return None
	d = re.sub(r"[\s./-]", "", s)
	return f"{d[:3]}-{d[3:6]}-{d[6:]}" if re.fullmatch(r"\d{12}", d) else None


def normal_prod(s) -> str | None:
	"""`PROD MM-YYYY` for a month 01-12 and a year from TAHUN_MIN to this year, else None."""
	if not isinstance(s, str) or "?" in s:
		return None
	m = POLA_PROD.fullmatch(s)
	if not m:
		return None
	bulan, tahun = int(m[1]), int(m[2])
	if not 1 <= bulan <= 12 or not TAHUN_MIN <= tahun <= date.today().year:
		return None
	return f"PROD {bulan:02d}-{tahun}"


def ragu(status, no_seri, produksi, yakin) -> bool:
	"""nexio's read is doubtful: NG, no or low confidence, or a value that doesn't pass the format."""
	try:
		yakin = float(yakin)
	except TypeError, ValueError:
		return True
	return (
		status != "OK"
		or yakin < _angka("bpt_kamera_yakin_min", YAKIN_MIN)
		or not normal_nrp(no_seri)
		or not normal_prod(produksi)
	)


def urai(teks) -> tuple[str, str] | None:
	"""A team reply: (nrp or "-", production or "-"), normalised; None when it doesn't parse."""
	m = POLA_BALAS.fullmatch(teks or "")
	if not m:
		return None
	nrp = "-" if m[1] == "-" else normal_nrp(m[1])
	prod = "-" if m[2] == "-" else normal_prod(m[2])
	return (nrp, prod) if nrp and prod else None


# ---------------------------------------------------------------- the hold


def _ubah(nama: str, **nilai) -> None:
	frappe.flags.bpt_baca_kamera = True
	try:
		doc = frappe.get_doc(DT, nama)
		doc.update(nilai)
		doc.save(ignore_permissions=True)
	finally:
		frappe.flags.bpt_baca_kamera = False


def _baru(**nilai) -> str:
	frappe.flags.bpt_baca_kamera = True
	try:
		return frappe.get_doc({"doctype": DT, **nilai}).insert(ignore_permissions=True).name
	finally:
		frappe.flags.bpt_baca_kamera = False


def masuk(nama: str, plant_floor: str, status, no_seri, produksi, yakin) -> str:
	"""A doubtful read on retest `nama` (its photo attached, camera fields blank): the Baca Kamera row, and the
	Claude job after the commit. Returns the row's name."""
	row = _baru(
		retest=nama,
		plant_floor=plant_floor,
		jenis="Ragu",
		status="Menunggu",
		ai_status=status,
		ai_no_seri=no_seri,
		ai_produksi=produksi,
		ai_yakin=yakin,
	)
	frappe.enqueue("bpt.baca_manual.baca", row=row, queue="default", enqueue_after_commit=True)
	return row


def selesai(
	row: str, status: str, hasil: str, no_seri, produksi, penjawab=None, penjawab_id=None, boleh=("Menunggu",)
) -> bool:
	"""Settle a held read once: the row locked, its status in `boleh` (Menunggu; a late answer also Lewat Batas);
	the retest's camera fields written. False when someone (or the deadline) settled it first."""
	from bpt import kamera

	r = frappe.db.get_value(
		DT, row, ["status", "retest", "plant_floor", "ai_yakin"], as_dict=True, for_update=True
	)
	if not r or r.status not in boleh:
		return False
	kamera._pasang(r.retest, hasil, no_seri, produksi, r.ai_yakin, None)
	_ubah(
		row,
		status=status,
		hasil=hasil,
		no_seri=no_seri,
		produksi=produksi,
		penjawab=penjawab,
		penjawab_id=penjawab_id,
		waktu_jawab=now_datetime(),
	)
	utils.publish(r.plant_floor)
	return True


def _koreksi(row: str, nrp: str, prod: str, ai: dict, penjawab, penjawab_id) -> None:
	"""A spot check marked wrong, corrected by a reply: the one path that rewrites a written read."""
	from bpt import kamera

	r = frappe.db.get_value(DT, row, ["retest", "plant_floor", "ai_yakin"], as_dict=True)
	hasil = "NG" if "-" in (nrp, prod) else "OK"
	nrp = ai["no_seri"] if nrp == "-" else nrp
	prod = ai["produksi"] if prod == "-" else prod
	kamera._pasang(r.retest, hasil, nrp, prod, r.ai_yakin, None)
	_ubah(
		row,
		cek="Dikoreksi",
		hasil=hasil,
		no_seri=nrp,
		produksi=prod,
		penjawab=penjawab,
		penjawab_id=penjawab_id,
		waktu_jawab=now_datetime(),
	)
	utils.publish(r.plant_floor)


# ---------------------------------------------------------------- Claude


def tumpuk(jpeg: bytes) -> bytes:
	"""The panorama cut into POTONG strips with TINDIH px overlap, stacked top to bottom (about 1090 x 400)."""
	from PIL import Image

	img = Image.open(io.BytesIO(jpeg)).convert("RGB")
	w, h = img.size
	lebar = max(1, (w + TINDIH * (POTONG - 1)) // POTONG)
	hasil = Image.new("RGB", (lebar, h * POTONG), "white")
	for i in range(POTONG):
		x = max(0, min(i * (lebar - TINDIH), w - lebar))
		hasil.paste(img.crop((x, 0, x + lebar, h)), (0, i * h))
	keluar = io.BytesIO()
	hasil.save(keluar, "JPEG", quality=90)
	return keluar.getvalue()


def _model() -> str:
	return str(_conf("bpt_kamera_model") or MODEL)


def _lewat_or(model: str) -> bool:
	"""A model named `vendor/model` goes through OpenRouter; a bare Claude id through the Anthropic SDK."""
	return "/" in model


def _kunci(model: str | None = None):
	"""The API key of `model`'s provider, by default the chosen model's (both set on Developer > Kunci API or by make
	api-key, never on the form)."""
	return _conf("bpt_openrouter_kunci" if _lewat_or(model or _model()) else "bpt_kamera_kunci")


def _biaya(model: str, masuk: int, keluar: int) -> float:
	harga = HARGA.get(model)
	return round((masuk * harga[0] + keluar * harga[1]) / 1e6, 6) if harga else 0.0


def _jawaban(teks: str, masuk: int, keluar: int, biaya: float) -> dict:
	teks = re.sub(r"^```(?:json)?\s*|\s*```$", "", (teks or "").strip())
	data = json.loads(teks)
	if not isinstance(data, dict):
		raise ValueError("bukan objek")
	return {
		"no_seri": data.get("no_seri") if isinstance(data.get("no_seri"), str) else None,
		"produksi": data.get("produksi") if isinstance(data.get("produksi"), str) else None,
		"masuk": int(masuk or 0),
		"keluar": int(keluar or 0),
		"biaya": float(biaya or 0),
	}


def _openrouter(gambar: bytes, model: str, kunci: str | None = None) -> dict:
	"""One OpenRouter call (as uji-banding/banding.py's tanya_or). Raises RuntimeError with the status only: the
	request carries the key, so neither its URL details nor its body go into an error text."""
	import requests

	try:
		r = requests.post(
			URL_OR,
			headers={"Authorization": f"Bearer {kunci or _kunci(model)}", "X-Title": "PERTA PAS"},
			json={
				"model": model,
				"max_tokens": 4000,
				"usage": {"include": True},
				"messages": [
					{
						"role": "user",
						"content": [
							{
								"type": "image_url",
								"image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(gambar).decode()},
							},
							{"type": "text", "text": PROMPT},
						],
					}
				],
			},
			timeout=WAKTU_OR,
		)
	except requests.RequestException as e:
		raise RuntimeError(f"openrouter: {type(e).__name__}") from None
	if r.status_code != 200:
		raise RuntimeError(f"openrouter: {r.status_code}")
	d = r.json()
	u = d.get("usage") or {}
	return _jawaban(
		(d["choices"][0]["message"].get("content") or ""),
		u.get("prompt_tokens"),
		u.get("completion_tokens"),
		u.get("cost"),
	)


def _claude(gambar: bytes, model: str | None = None, kunci: str | None = None) -> dict:
	"""`model`'s read (by default the chosen one's) of the stacked image: {no_seri, produksi, masuk, keluar, biaya
	(USD)}; raises on any failure. Claude through the Anthropic SDK, a `vendor/model` through OpenRouter (Abel
	2026-11-19). Also Developer > Uji Model's reader (bpt/uji_model.py), which passes `model` and `kunci` so its
	threads never touch frappe.local."""
	model = model or _model()
	if _lewat_or(model):
		return _openrouter(gambar, model, kunci)
	import anthropic

	klien = anthropic.Anthropic(api_key=kunci or _kunci(model), timeout=WAKTU_CLAUDE, max_retries=1)
	r = klien.messages.create(
		model=model,
		max_tokens=4000,  # the model thinks before it answers (test 2026-11-18: 400 left the answer empty)
		messages=[
			{
				"role": "user",
				"content": [
					{
						"type": "image",
						"source": {
							"type": "base64",
							"media_type": "image/jpeg",
							"data": base64.b64encode(gambar).decode(),
						},
					},
					{"type": "text", "text": PROMPT},
				],
			}
		],
	)
	teks = "".join(b.text for b in r.content if b.type == "text")
	masuk, keluar = r.usage.input_tokens, r.usage.output_tokens
	return _jawaban(teks, masuk, keluar, _biaya(model, masuk, keluar))


def _sisa_claude() -> bool:
	"""Under today's cap of Claude calls (counted from the rows, so a restart can't reset it)."""
	dipakai = frappe.db.count(DT, {"creation": [">=", today()], "claude_token_masuk": [">", 0]})
	return dipakai < _angka("bpt_kamera_batas_harian", BATAS_HARIAN)


def _foto(retest: str) -> bytes:
	url = frappe.db.get_value("Retest Tabung", retest, "foto_kamera")
	return frappe.get_doc("File", {"file_url": url, "attached_to_name": retest}).get_content()


def baca(row: str) -> None:
	"""Job: Claude reads a held panorama; an answer that passes the format with no `?` settles it, anything else
	(no key, the cap, an error, a timeout, bad JSON, a `?`) goes to Telegram. Never raises."""
	try:
		r = frappe.db.get_value(DT, row, ["status", "retest"], as_dict=True)
		if not r or r.status != "Menunggu":
			return
		c = None
		if _kunci() and _sisa_claude():
			try:
				c = _claude(tumpuk(_foto(r.retest)))
			except Exception as e:
				# the type only: an SDK error's text may echo request details
				frappe.log_error("BPT: baca kamera Claude", type(e).__name__)
		if c:
			_ubah(
				row,
				claude_no_seri=(c["no_seri"] or "")[:140],
				claude_produksi=(c["produksi"] or "")[:140],
				claude_token_masuk=c["masuk"],
				claude_token_keluar=c["keluar"],
				biaya_usd=c.get("biaya") or 0,
			)
			nrp, prod = normal_nrp(c["no_seri"]), normal_prod(c["produksi"])
			if nrp and prod and selesai(row, "Dibaca Claude", "OK", nrp, prod):
				frappe.db.commit()
				if awasi():
					kirim(row, cek=True)
				return
		frappe.db.commit()
		kirim(row)
	except Exception as e:
		# the type only, never a traceback with locals: they hold the caption's panorama token
		frappe.db.rollback()
		frappe.log_error("BPT: baca kamera", type(e).__name__)
		try:
			kirim(row)
		except Exception as e2:
			frappe.log_error("BPT: baca kamera kirim", type(e2).__name__)


# ---------------------------------------------------------------- Telegram


def _tg(metode: str, berkas: dict | None = None, *, detik: int = 20, **data) -> dict:
	"""One Bot API call (`detik`: the request timeout). Raises _Tunggu on 429 and RuntimeError (no URL, so no token)
	on any other failure."""
	import requests

	# named *_token so Frappe redacts it if a traceback with locals is ever logged
	token_url = f"https://api.telegram.org/bot{_conf('bpt_telegram_token')}/{metode}"
	try:
		if berkas:
			isi = {k: json.dumps(v) if isinstance(v, dict | list) else v for k, v in data.items()}
			r = requests.post(token_url, data=isi, files=berkas, timeout=detik)
		else:
			# getUpdates long-polls for `timeout` seconds (dengar)
			r = requests.post(token_url, json=data, timeout=detik + int(data.get("timeout") or 0))
	except requests.RequestException as e:
		raise RuntimeError(f"telegram {metode}: {type(e).__name__}") from None
	try:
		j = r.json()
	except ValueError:
		j = {}
	if r.status_code == 429:
		raise _Tunggu(int((j.get("parameters") or {}).get("retry_after") or 5))
	if not j.get("ok"):
		raise RuntimeError(f"telegram {metode}: {r.status_code} {str(j.get('description'))[:120]}")
	return j.get("result") or {}


def _tg_ulang(metode: str, berkas: dict | None = None, **data) -> dict:
	for coba in range(COBA_KIRIM):
		try:
			return _tg(metode, berkas, **data)
		except _Tunggu as t:
			if coba == COBA_KIRIM - 1:
				raise RuntimeError(f"telegram {metode}: 429") from None
			time.sleep(min(t.detik, 60))
	return {}


def _url_panorama(token: str) -> str:
	return f"{frappe.utils.get_url()}/api/method/bpt.baca_manual.panorama?t={token}"


def _isi(x) -> str:
	return html.escape(str(x)) if x not in (None, "") else "-"


def _prod(x) -> str:
	"""`PROD 10-2017` shown as `10-2017`."""
	return _isi(re.sub(r"^\s*PROD\s*", "", str(x), flags=re.I) if x else x)


def _keterangan(r, cek: bool, token: str) -> str:
	"""Short on purpose (Abel 2026-11-18): who reads it should see at a glance what to answer and how."""
	panorama = f'🔍 <a href="{html.escape(_url_panorama(token))}">Panorama</a> · {_isi(r.name)}'
	if cek:
		return "\n".join(
			[
				f"📋 <b>Cek acak</b> · {_isi(r.plant_floor)}",
				f"Tercatat: <code>{_isi(r.no_seri)}</code> · <code>{_prod(r.produksi)}</code>",
				"",
				"Cocok dengan foto? ✅ <b>Benar</b>",
				"Salah? ✏️ <b>Salah</b>, lalu <b>Reply</b> foto ini dengan angka yang benar.",
				panorama,
			]
		)
	batas = add_to_date(now_datetime(), minutes=_angka("bpt_kamera_batas_menit", BATAS_MENIT))
	baris = [
		f"📷 <b>{_isi(r.plant_floor)}</b> · ⏰ jawab sebelum <b>{batas:%H:%M:%S}</b>",
		f"Pro Vision: <code>{_isi(r.ai_no_seri)}</code> · <code>{_prod(r.ai_produksi)}</code>",
	]
	if r.claude_no_seri or r.claude_produksi:
		baris.append(f"Claude: <code>{_isi(r.claude_no_seri)}</code> · <code>{_prod(r.claude_produksi)}</code>")
	baris += [
		"",
		f"✏️ Tekan <b>Jawab</b>, ketik: <code>{CONTOH_BALAS}</code>",
		"Angka tak terbaca tulis <code>-</code>",
		panorama,
	]
	return "\n".join(baris)


def _tombol(r, cek: bool) -> dict:
	if cek:
		baris = [
			[
				{"text": "✅ Benar", "callback_data": f"y:{r.name}"},
				{"text": "✏️ Salah", "callback_data": f"n:{r.name}"},
			]
		]
	else:
		baris = [
			[{"text": "✏️ Jawab", "callback_data": f"j:{r.name}"}],
			[{"text": "❌ Tidak terbaca", "callback_data": f"t:{r.name}"}],
		]
		if normal_nrp(r.ai_no_seri) and normal_prod(r.ai_produksi):
			baris[1].insert(0, {"text": "✅ Pro Vision benar", "callback_data": f"b:{r.name}"})
	return {"inline_keyboard": baris}


def kirim(row: str, cek: bool = False) -> None:
	"""Send a row's stacked panorama to the group, with its caption, buttons and a 24-hour panorama link. A held
	read (Menunggu) or a spot check (`cek`). Commits."""
	if not aktif():
		return
	r = frappe.get_doc(DT, row)
	if r.pesan_id or (not cek and r.status != "Menunggu"):
		return
	token = secrets.token_urlsafe(32)
	_ubah(
		row,
		token_hash=_hash(token),
		token_habis=add_to_date(now_datetime(), hours=TOKEN_JAM),
		**({"cek": "Menunggu"} if cek else {}),
	)
	frappe.db.commit()
	pesan = _tg_ulang(
		"sendPhoto",
		{"photo": ("panorama.jpg", tumpuk(_foto(r.retest)), "image/jpeg")},
		chat_id=_conf("bpt_telegram_grup"),
		caption=_keterangan(r, cek, token),
		parse_mode="HTML",
		reply_markup=_tombol(r, cek),
	)
	_ubah(row, pesan_id=str(pesan.get("message_id") or ""), waktu_kirim=now_datetime())
	frappe.db.commit()


def _umumkan(row: str, teks: str, tombol: list | None = None) -> None:
	"""The caption after a row is settled: who and what, buttons removed (or `tombol`), the reminder deleted. Never
	raises (the write is already in)."""
	pesan, ingat, minta = frappe.db.get_value(DT, row, ["pesan_id", "pesan_ingat", "pesan_minta"]) or (None,) * 3
	if ingat or minta:
		_ubah(row, pesan_ingat=None, pesan_minta=None)
		frappe.db.commit()
		for x in (ingat, minta):
			if x:
				_hapus(_conf("bpt_telegram_grup"), x)
	if not pesan:
		return
	try:
		_tg(
			"editMessageCaption",
			chat_id=_conf("bpt_telegram_grup"),
			message_id=int(pesan),
			caption=teks,
			parse_mode="HTML",
			reply_markup={"inline_keyboard": tombol or []},
		)
	except Exception as e:
		frappe.log_error("BPT: baca kamera umumkan", type(e).__name__)


def _jawab(teks: str, chat=None, balas=None, callback=None) -> None:
	try:
		if callback:
			_tg("answerCallbackQuery", callback_query_id=callback, text=teks)
		else:
			_tg("sendMessage", chat_id=chat, text=teks, reply_to_message_id=balas)
	except Exception as e:
		frappe.log_error("BPT: baca kamera jawab", type(e).__name__)


def _hash(token: str) -> str:
	return hashlib.sha256(token.encode()).hexdigest()


def _orang(u) -> tuple[str, str]:
	u = u if isinstance(u, dict) else {}
	nama = " ".join(x for x in (u.get("first_name"), u.get("last_name")) if isinstance(x, str)).strip()
	if isinstance(u.get("username"), str):
		nama = f"{nama} (@{u['username']})".strip()
	return (nama or "?")[:140], str(u.get("id") or "")[:40]


def _baris_pesan(pesan_id) -> dict | None:
	if not isinstance(pesan_id, int):
		return None
	return frappe.db.get_value(
		DT,
		{"pesan_id": str(pesan_id)},
		["name", "jenis", "status", "cek", "ai_status", "ai_no_seri", "ai_produksi"],
		as_dict=True,
	)


def _baris_minta(asal: dict) -> dict | None:
	"""A reply to the bot's own "ketik jawaban" prompt (`_minta`) or reminder (`_ingatkan`): its row is named in the
	message's text. Only the
	bot's own messages count (its id is the token's first part)."""
	dari = asal.get("from") if isinstance(asal.get("from"), dict) else {}
	teks = asal.get("text") if isinstance(asal.get("text"), str) else ""
	bot = str(_conf("bpt_telegram_token") or "").partition(":")[0]
	m = re.search(r"\bBK-\d{7}\b", teks)
	if not (m and bot and str(dari.get("id")) == bot):
		return None
	return frappe.db.get_value(
		DT, m[0], ["name", "jenis", "status", "cek", "ai_status", "ai_no_seri", "ai_produksi"], as_dict=True
	)


def _minta(row: str, dari: dict, grup: str) -> None:
	"""The Jawab button: a prompt that opens the reply box for whoever tapped (force_reply, selective to them),
	with the answer's shape as the box's placeholder. Never raises."""
	nama = html.escape(_orang(dari)[0])
	sebut = f'<a href="tg://user?id={int(dari["id"])}">{nama}</a>' if isinstance(dari.get("id"), int) else nama
	lama = frappe.db.get_value(DT, row, "pesan_minta")
	try:
		pesan = _tg(
			"sendMessage",
			chat_id=grup,
			text=f"✏️ {sebut}, ketik NRP dan PROD untuk {row}:\n<code>{CONTOH_BALAS}</code>",
			parse_mode="HTML",
			reply_markup={"force_reply": True, "selective": True, "input_field_placeholder": CONTOH_BALAS},
		)
	except Exception as e:
		frappe.log_error("BPT: baca kamera minta", type(e).__name__)
		return
	_ubah(row, pesan_minta=str((pesan or {}).get("message_id") or "") or None)
	frappe.db.commit()
	if lama:
		_hapus(grup, lama)  # one prompt per row: a second tap replaces the first


def _hapus(grup: str, pesan_id) -> None:
	"""Remove the bot's own prompt once answered (the group stays tidy). Never raises."""
	try:
		_tg("deleteMessage", chat_id=grup, message_id=int(pesan_id))
	except Exception as e:
		frappe.log_error("BPT: baca kamera hapus", type(e).__name__)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def telegram():
	"""Telegram's webhook. Refused (403) without the secret header; acts only on the team group's button taps and
	replies to the bot's own photos or Jawab/Salah prompts; anything else is 200 and ignored, so Telegram never retries it."""
	kode = proses(
		frappe.get_request_header("X-Telegram-Bot-Api-Secret-Token") or "",
		frappe.request.get_data(as_text=True) if frappe.request else "",
	)
	frappe.local.response.http_status_code = kode
	return {"ok": kode == 200}


def proses(secret_token: str, badan: str) -> int:
	"""The webhook's core (the self-check calls it without HTTP): the HTTP status to answer."""
	if not terpasang():
		return 200
	if not hmac.compare_digest(secret_token.encode(), str(_conf("bpt_telegram_rahasia")).encode()):
		return 403
	try:
		upd = json.loads(badan or "{}")
	except ValueError:
		return 200
	if not isinstance(upd, dict):
		return 200
	grup = str(_conf("bpt_telegram_grup"))
	pengguna = frappe.session.user
	# the writes below are the system's (ignore_permissions); the team is not a User
	frappe.set_user("Administrator")
	try:
		if isinstance(upd.get("callback_query"), dict):
			_tombol_ditekan(upd["callback_query"], grup)
		elif isinstance(upd.get("message"), dict):
			_balasan(upd["message"], grup)
	except Exception as e:
		# never a 500: Frappe would log the request with its locals (the secret); Telegram would retry
		frappe.db.rollback()
		frappe.log_error("BPT: baca kamera webhook", type(e).__name__)
	finally:
		frappe.set_user(pengguna)
	return 200


def _tombol_ditekan(q: dict, grup: str) -> None:
	pesan = q.get("message") or {}
	if str((pesan.get("chat") or {}).get("id")) != grup or not isinstance(q.get("data"), str):
		return
	aksi, _, nama = q["data"].partition(":")
	r = _baris_pesan(pesan.get("message_id"))
	if not r or r.name != nama or aksi not in ("b", "t", "y", "n", "j"):
		return
	orang, oid = _orang(q.get("from") or {})
	if aksi == "j":
		if r.jenis != "Ragu" or r.status not in ("Menunggu", "Lewat Batas"):
			return _jawab(_sudah(r.name), callback=q.get("id"))
		_jawab("Ketik jawabannya di kotak pesan.", callback=q.get("id"))
		return _minta(r.name, q.get("from") or {}, grup)
	if aksi in ("b", "t"):
		if aksi == "b" and not (normal_nrp(r.ai_no_seri) and normal_prod(r.ai_produksi)):
			return
		if aksi == "b":
			ok = selesai(
				r.name, "AI Benar", "OK", normal_nrp(r.ai_no_seri), normal_prod(r.ai_produksi), orang, oid
			)
		else:
			ok = selesai(r.name, "Tidak Terbaca", "NG", r.ai_no_seri, r.ai_produksi, orang, oid)
		frappe.db.commit()
		if not ok:
			return _jawab(_sudah(r.name), callback=q.get("id"))
		_jawab("Tercatat.", callback=q.get("id"))
		return _umumkan(r.name, _ringkas(r.name, orang))
	# a spot check
	if r.cek not in ("Menunggu", "Salah"):
		return _jawab("Sudah dicek.", callback=q.get("id"))
	if aksi == "y":
		_ubah(r.name, cek="Benar", penjawab=orang, penjawab_id=oid, waktu_jawab=now_datetime())
		frappe.db.commit()
		_jawab("Tercatat benar.", callback=q.get("id"))
		return _umumkan(r.name, _ringkas(r.name, orang))
	_ubah(r.name, cek="Salah", penjawab=orang, penjawab_id=oid)
	frappe.db.commit()
	_jawab("Ketik angka yang benar di kotak pesan.", callback=q.get("id"))
	_minta(r.name, q.get("from") or {}, grup)


def _balasan(m: dict, grup: str) -> None:
	if str((m.get("chat") or {}).get("id")) != grup or not isinstance(m.get("reply_to_message"), dict):
		return
	asal = m["reply_to_message"]
	r = _baris_pesan(asal.get("message_id"))
	r = r or _baris_minta(asal)
	if not r:
		return
	orang, oid = _orang(m.get("from") or {})
	balas = dict(chat=grup, balas=m.get("message_id"))
	koreksi = r.cek in ("Menunggu", "Salah")
	telat = r.status == "Lewat Batas"  # a late answer still fixes the record (Abel 2026-11-18)
	if not koreksi and (r.jenis != "Ragu" or r.status not in ("Menunggu", "Lewat Batas")):
		return _jawab(_sudah(r.name), **balas)
	teks = m.get("text") if isinstance(m.get("text"), str) else ""
	hasil = urai(teks)
	if not hasil:
		return _jawab(_salah_format(teks), **balas)
	nrp, prod = hasil
	ai = {"no_seri": r.ai_no_seri, "produksi": r.ai_produksi}
	if koreksi:
		_koreksi(r.name, nrp, prod, ai, orang, oid)
		frappe.db.commit()
		_jawab("Koreksi tercatat.", **balas)
		return _umumkan(r.name, _ringkas(r.name, orang))
	if "-" in (nrp, prod):
		ok = selesai(
			r.name,
			"Dibaca Tim",
			"NG",
			ai["no_seri"] if nrp == "-" else nrp,
			ai["produksi"] if prod == "-" else prod,
			orang,
			oid,
			boleh=("Lewat Batas",) if telat else ("Menunggu",),
		)
	else:
		ok = selesai(
			r.name, "Dibaca Tim", "OK", nrp, prod, orang, oid, boleh=("Lewat Batas",) if telat else ("Menunggu",)
		)
	frappe.db.commit()
	if not ok:
		return _jawab(_sudah(r.name), **balas)
	_jawab("Tercatat.", **balas)
	_umumkan(r.name, _ringkas(r.name, orang))  # also deletes the Jawab prompt and the reminder


def _salah_format(teks: str) -> str:
	"""What is wrong with a reply that doesn't parse, so the person fixes it at once (Abel 2026-11-18: an NRP one
	digit short read as a format error)."""
	contoh = f"Contoh: {CONTOH_BALAS} (yang tidak terbaca: -)"
	m = re.fullmatch(r"\s*(?:NRP\s*)?([\d\s./-]+?)\s+(?:PROD\s*)?(\d{1,2})\s*[-/. ]?\s*(\d{4})\s*", teks or "", re.I)
	if m and m[1].strip() != "-":
		angka = len(re.sub(r"\D", "", m[1]))
		if angka != 12:
			return f"NRP harus 12 angka, yang terketik {angka}. {contoh}"
		return f"Bulan atau tahun produksi tidak valid. {contoh}"
	return f"Format salah. Tulis NRP, bulan, tahun. {contoh}"


def _sudah(row: str) -> str:
	return (
		"Sudah lewat batas." if frappe.db.get_value(DT, row, "status") == "Lewat Batas" else "Sudah dijawab."
	)


def _ringkas(row: str, orang=None) -> str:
	r = frappe.db.get_value(DT, row, ["status", "cek", "hasil", "no_seri", "produksi"], as_dict=True)
	tanda = {"Lewat Batas": "⏰", "Tidak Terbaca": "❌"}.get(r.status, "✅")
	label = f"Cek {r.cek.lower()}" if r.cek and r.cek != "Menunggu" else r.status
	siapa = f" · {html.escape(orang)}" if orang else ""
	# HTML <code>: Telegram would otherwise turn the digits into phone-number links
	return (
		f"{tanda} <code>{_isi(r.no_seri)}</code> · <code>{_prod(r.produksi)}</code> · {_isi(r.hasil)}\n"
		f"{_isi(label)}{siapa} · {_isi(row)}"
	)


# ---------------------------------------------------------------- crons


def tutup() -> None:
	"""Cron every minute: hands the minute to `jaga` (reminders every INGAT_DETIK and the deadline need ticks finer
	than a cron's) and returns at once, as `retest_demo.jalan` does. Never raises."""
	try:
		if terpasang():
			frappe.enqueue("bpt.baca_manual.jaga", queue="default", job_id=KUNCI_JAGA, deduplicate=True)
	except Exception as e:
		frappe.log_error("BPT: baca kamera tutup", type(e).__name__)


def jaga() -> None:
	"""One minute of ticks: `putaran` every INGAT_DETIK for JAGA_DETIK. One at a time (a cache lock). Never raises."""
	try:
		kunci = frappe.cache.make_key(KUNCI_JAGA)
		if not frappe.cache.set(kunci, 1, nx=True, ex=JAGA_DETIK * 2):
			return
		try:
			akhir = time.time() + JAGA_DETIK
			while True:
				putaran()
				# shortcut: holds the one worker while reads are held; a stack with Retest Demo needs a second worker
				if not frappe.db.exists(DT, {"jenis": "Ragu", "status": "Menunggu"}):
					break
				if time.time() + INGAT_DETIK > akhir:
					break
				time.sleep(INGAT_DETIK)
		finally:
			frappe.cache.delete(kunci)
	except Exception as e:
		frappe.db.rollback()
		frappe.log_error("BPT: baca kamera jaga", type(e).__name__)


def _tenggat(r):
	"""When a held read closes: BATAS after its photo reached the group (Abel 2026-11-18: the team gets the whole
	minute, not what Claude left of it); a row not sent yet (Claude still reading, or a send failing) gets BATAS plus
	two minutes from its creation."""
	batas = _angka("bpt_kamera_batas_menit", BATAS_MENIT)
	if r.waktu_kirim:
		return add_to_date(get_datetime(r.waktu_kirim), minutes=batas)
	return add_to_date(get_datetime(r.creation), minutes=batas + 2)


def putaran() -> None:
	"""One tick: held reads past their deadline become Pro Vision's read with NG (the caption keeps Jawab: a late
	answer still fixes the record); the others still waiting in the group get a reminder. Commits per row."""
	if not terpasang():
		return
	sekarang = now_datetime()
	for r in frappe.get_all(
		DT,
		filters={"jenis": "Ragu", "status": "Menunggu"},
		fields=["name", "creation", "waktu_kirim", "pesan_id", "ai_no_seri", "ai_produksi"],
		order_by="creation asc",
		limit=200,
	):
		try:
			tenggat = _tenggat(r)
			if sekarang >= tenggat:
				ok = selesai(r.name, "Lewat Batas", "NG", r.ai_no_seri, r.ai_produksi)
				frappe.db.commit()
				if ok:
					_umumkan(
						r.name,
						_ringkas(r.name),
						tombol=[[{"text": "✏️ Jawab (telat)", "callback_data": f"j:{r.name}"}]],
					)
			elif r.pesan_id and (sekarang - get_datetime(r.waktu_kirim)).total_seconds() >= INGAT_DETIK - 2:
				_ingatkan(r.name, r.pesan_id, int((tenggat - sekarang).total_seconds()))
		except Exception as e:
			frappe.db.rollback()
			frappe.log_error("BPT: baca kamera putaran", type(e).__name__)


def _ingatkan(row: str, pesan_id: str, sisa: int) -> None:
	"""A reminder replying to the photo, so phones ring again; the previous one is deleted first, so the group holds
	one per read. An answer can land while it is sent (demo 2026-11-19: "11 detik lagi" 4 s after the answer, left in
	the group: `_umumkan` had already deleted what it saw), so the row is read again before and after."""
	grup = _conf("bpt_telegram_grup")
	if frappe.db.get_value(DT, row, "status") != "Menunggu":
		return
	lama = frappe.db.get_value(DT, row, "pesan_ingat")
	try:
		pesan = _tg(
			"sendMessage",
			chat_id=grup,
			text=f"⏰ {max(sisa, 0)} detik lagi · {row}\nTekan ✏️ Jawab di foto ini.",
			reply_to_message_id=int(pesan_id),
		)
	except Exception as e:
		frappe.log_error("BPT: baca kamera ingatkan", type(e).__name__)
		return
	baru = str((pesan or {}).get("message_id") or "") or None
	_ubah(row, pesan_ingat=baru)
	frappe.db.commit()
	if lama:
		_hapus(grup, lama)
	if baru and frappe.db.get_value(DT, row, "status") != "Menunggu":
		# settled meanwhile: `_umumkan` may have run before `baru` was stored
		_ubah(row, pesan_ingat=None)
		frappe.db.commit()
		_hapus(grup, baru)


def awasi() -> bool:
	"""The pilot's watch period: every Claude-settled read is also sent as a spot check."""
	sampai = _conf("bpt_kamera_awasi_sampai")
	try:
		return bool(sampai) and getdate(sampai) >= getdate(today())
	except Exception:
		return False


def _kandidat_acak(sejak) -> list:
	"""Real camera reads settled by nexio since `sejak` with no Baca Kamera row (sample reads excluded)."""
	from bpt import kamera

	sudah = frappe.get_all(DT, filters={"creation": [">=", add_to_date(sejak, days=-1)]}, pluck="retest")
	return [
		n
		for n in kamera.asli(["creation", ">=", sejak], ["kamera_status", "=", "OK"], limit=500)
		if n not in sudah
	]


def acak() -> None:
	"""Cron every hour: about ACAK_HARIAN / 24 random nexio-settled reads of the last hour as spot checks
	(Claude-settled ones are sent by `baca` during the watch period)."""
	if not aktif():
		return
	target = _angka("bpt_kamera_acak_harian", ACAK_HARIAN)
	jumlah = int(target // 24) + (1 if random.random() < (target % 24) / 24 else 0)
	calon = _kandidat_acak(add_to_date(now_datetime(), hours=-1))
	for nama in random.sample(calon, min(jumlah, len(calon))):
		try:
			d = frappe.db.get_value(
				"Retest Tabung",
				nama,
				["plant_floor", "kamera_status", "kamera_no_seri", "kamera_produksi", "kamera_yakin"],
				as_dict=True,
			)
			row = _baru(
				retest=nama,
				plant_floor=d.plant_floor,
				jenis="Cek Acak",
				status="Dibaca nexio",
				ai_status=d.kamera_status,
				ai_no_seri=d.kamera_no_seri,
				ai_produksi=d.kamera_produksi,
				ai_yakin=d.kamera_yakin,
				hasil=d.kamera_status,
				no_seri=d.kamera_no_seri,
				produksi=d.kamera_produksi,
			)
			frappe.db.commit()
			kirim(row, cek=True)
		except Exception as e:
			frappe.db.rollback()
			frappe.log_error("BPT: baca kamera acak", type(e).__name__)


def teks_rekap(hari: date) -> str:
	from bpt import kamera

	awal, akhir = f"{hari} 00:00:00", f"{hari} 23:59:59.999999"
	rows = frappe.get_all(
		DT,
		filters={"creation": ["between", [awal, akhir]]},
		fields=["jenis", "status", "cek", "claude_token_masuk", "claude_token_keluar"],
	)
	semua = len(kamera.asli(["creation", "between", [awal, akhir]]))
	ragu_ = [r for r in rows if r.jenis == "Ragu"]
	hitung = lambda s: sum(1 for r in ragu_ if r.status == s)  # noqa: E731
	tim = hitung("AI Benar") + hitung("Dibaca Tim") + hitung("Tidak Terbaca")
	cek = [r for r in rows if r.cek in ("Benar", "Dikoreksi")]
	salah = sum(1 for r in cek if r.cek == "Dikoreksi")
	masuk = sum(r.claude_token_masuk or 0 for r in rows)
	keluar = sum(r.claude_token_keluar or 0 for r in rows)
	return "\n".join(
		[
			f"Rekap kamera {hari.strftime('%d-%m-%Y')}",
			f"Foto kamera: {semua}",
			f"Dibaca Pro Vision langsung: {max(0, semua - len(ragu_))}",
			f"Ragu: {len(ragu_)} (Claude {hitung('Dibaca Claude')}, tim {tim}, lewat batas {hitung('Lewat Batas')}, "
			f"menunggu {hitung('Menunggu')})",
			f"Cek acak dijawab: {len(cek)} (salah {salah})",
			f"Token Claude: {masuk:,} masuk, {keluar:,} keluar".replace(",", "."),
		]
	)


def rekap() -> None:
	"""Cron 07:00: yesterday's recap to the group."""
	if not aktif():
		return
	try:
		_tg_ulang(
			"sendMessage",
			chat_id=_conf("bpt_telegram_grup"),
			text=teks_rekap(getdate(today()) - timedelta(days=1)),
		)
	except Exception as e:
		frappe.log_error("BPT: baca kamera rekap", type(e).__name__)


# ---------------------------------------------------------------- the panorama page


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=30, seconds=60)
def panorama(t=None):
	"""The full panorama behind a 24-hour token: the image alone, no BPT, NRP or other data."""
	from werkzeug.wrappers import Response

	kode, isi = halaman(t)
	if kode != 200:
		return Response("Tidak ditemukan.", status=404, mimetype="text/plain")
	return Response(
		isi,
		mimetype="text/html",
		headers={
			"Cache-Control": "no-store",
			"Referrer-Policy": "no-referrer",
			"X-Robots-Tag": "noindex",
			"Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'",
		},
	)


def halaman(t) -> tuple[int, str]:
	"""The panorama page's core: (200, html) for a valid, unexpired token, else (404, "")."""
	if not terpasang() or not isinstance(t, str) or not 20 <= len(t) <= 100:
		return 404, ""
	r = frappe.db.get_value(DT, {"token_hash": _hash(t)}, ["retest", "token_habis"], as_dict=True)
	if not r or not r.token_habis or get_datetime(r.token_habis) < now_datetime():
		return 404, ""
	try:
		isi = _foto(r.retest)
	except Exception:
		return 404, ""
	# a PC BPT's photo is WebP lossless (kamera.unggah), the demo path's a JPEG
	jenis = "image/webp" if isi[:4] == b"RIFF" and isi[8:12] == b"WEBP" else "image/jpeg"
	gambar = base64.b64encode(isi).decode()
	return 200, (
		'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
		"<title>Panorama</title><style>html,body{margin:0;height:100%;background:#111}"
		"div{height:100%;overflow-x:auto;display:flex;align-items:center}img{height:96vh;display:block}</style>"
		f'<div><img alt="Panorama tabung" src="data:{jenis};base64,{gambar}"></div>'
	)


# ---------------------------------------------------------------- bench helpers


def _siapkan_rahasia() -> None:
	"""The webhook's secret is ours to make, never typed by a person: made once, kept in site config."""
	if replikasi.mode() not in ("tunggal", "sumber"):
		frappe.throw("Hanya di mode tunggal atau cloud (sumber).")
	if not (_conf("bpt_telegram_token") and _conf("bpt_telegram_grup")):
		frappe.throw("Isi dulu token bot (Developer > Kunci API) dan ID grup (form Setelan Kamera).")
	if not _conf("bpt_telegram_rahasia"):
		from frappe.installer import update_site_config

		update_site_config("bpt_telegram_rahasia", secrets.token_urlsafe(32))
		frappe.local.conf.bpt_telegram_rahasia = frappe.get_site_config().get("bpt_telegram_rahasia")


def pasang_webhook() -> str:
	"""bench --site <site> execute bpt.baca_manual.pasang_webhook: registers this site's public URL with Telegram (on a
	server reachable over HTTPS). Makes the webhook secret if missing. Also the Setelan Kamera form's Pasang webhook
	button (`pasang`, System Manager). It registers `get_url()`, which follows the request's Host unless the site's
	`host_name` is set: keep `host_name` on the cloud so Telegram (and the secret it sends back) goes only there."""
	_siapkan_rahasia()
	_tg(
		"setWebhook",
		url=f"{frappe.utils.get_url()}/api/method/bpt.baca_manual.telegram",
		secret_token=_conf("bpt_telegram_rahasia"),
		allowed_updates=["message", "callback_query"],
		drop_pending_updates=True,
	)
	return f"Webhook terpasang: {frappe.utils.get_url()}"


def uji_grup() -> str:
	"""bench --site <site> execute bpt.baca_manual.uji_grup: one test message to the group (bot and group id work)."""
	_siapkan_rahasia()
	_tg("sendMessage", chat_id=_conf("bpt_telegram_grup"), text="Bot kamera BPT tersambung.")
	return "Terkirim. Cek grupnya."


# ---------------------------------------------------------------- Setelan Kamera screen (Developer menu)


def _jaga_dev() -> bool:
	"""The Setelan Kamera screen's methods: a System Manager (or Administrator), else PermissionError. False in a mode
	where the feature never runs (the copy, a typo): the caller answers a line, not a dialog (final review 2026-11-19)."""
	if "System Manager" not in frappe.get_roles():
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)
	return replikasi.mode() in ("tunggal", "sumber")


def _sebab(e: Exception) -> str:
	"""What a setup screen tells the team about a Telegram failure. `_tg`'s RuntimeError carries the HTTP status and
	Telegram's description, never the URL (so never the token); only the status is used here."""
	if isinstance(e, _Tunggu):
		return "Telegram sibuk, coba lagi sebentar."
	teks = str(e) if isinstance(e, RuntimeError) and str(e).startswith("telegram ") else ""
	kode = re.search(r": (\d{3})\b", teks)
	if kode:
		return {
			"400": "ID grup salah, atau bot belum masuk grup.",
			"401": "Token bot salah.",
			"403": "Bot dikeluarkan dari grup.",
			"404": "Token bot salah.",
		}.get(kode[1], f"Telegram menolak ({kode[1]}).")
	return "Telegram tidak terjangkau." if teks else f"Gagal: {type(e).__name__}"


@frappe.whitelist(methods=["GET"])
def status() -> dict:
	"""What the Setelan Kamera form shows: which keys are set (yes/no only, never a value), the bot and its webhook,
	today's Claude calls and their estimated cost, reads waiting. A Telegram failure is `_sebab`'s line, never a
	dialog; Telegram gets 5 s per call, so a form refresh never hangs on it."""
	if not _jaga_dev():
		return {"ok": False, "mode": False}
	hasil = {
		"ok": True,
		"aktif": aktif(),
		"terpasang": terpasang(),
		"token": bool(_conf("bpt_telegram_token")),
		"rahasia": bool(_conf("bpt_telegram_rahasia")),
		"model": _model(),
		"penyedia": "OpenRouter" if _lewat_or(_model()) else "Anthropic",
		"kunci": bool(_kunci()),  # the chosen model's provider's key
		"grup": bool(_conf("bpt_telegram_grup")),
		"bot": None,
		"webhook": None,
		"tg_galat": None,
	}
	if hasil["token"]:
		try:
			hasil["bot"] = _tg("getMe", detik=5).get("username")
			w = _tg("getWebhookInfo", detik=5)
			hasil["webhook"] = {
				"host": urlparse(w.get("url") or "").hostname,
				"galat": str(w.get("last_error_message") or "")[:120] or None,
				"tunggu": w.get("pending_update_count") or 0,
			}
		except Exception as e:
			hasil["bot"], hasil["webhook"], hasil["tg_galat"] = None, None, _sebab(e)
	baris = frappe.get_all(
		DT,
		filters={"creation": [">=", today()], "claude_token_masuk": [">", 0]},
		pluck="biaya_usd",
	)
	hasil["claude_hari_ini"] = len(baris)
	hasil["biaya_usd"] = round(sum(float(b or 0) for b in baris), 4)
	hasil["menunggu"] = frappe.db.count(DT, {"status": "Menunggu"})
	return hasil


def _coba(fungsi) -> dict:
	"""A button's action: {ok, pesan}, never a dialog (a kept screen shows none, Jesse 2026-10-21)."""
	if not _jaga_dev():
		return {"ok": False, "pesan": "Tidak dipakai di mode ini."}
	try:
		return {"ok": True, "pesan": fungsi()}
	except frappe.ValidationError as e:  # our own frappe.throw texts (what to fill in first): no secret in them
		frappe.clear_messages()
		return {"ok": False, "pesan": str(e)}
	except Exception as e:
		frappe.clear_messages()
		return {"ok": False, "pesan": _sebab(e)}


@frappe.whitelist(methods=["POST"])
def tes_kirim() -> dict:
	"""The form's Tes kirim ke grup button: `uji_grup`."""
	return _coba(uji_grup)


@frappe.whitelist(methods=["POST"])
def pasang() -> dict:
	"""The form's Pasang webhook button: `pasang_webhook` (a server with a public HTTPS address only)."""
	return _coba(pasang_webhook)


def dengar(menit: int = 10) -> str:
	"""bench --site <site> execute bpt.baca_manual.dengar --kwargs "{'menit': 10}": a laptop has no public HTTPS
	URL for the webhook, so this pulls the group's taps and replies (getUpdates) for `menit` minutes and handles them
	exactly as the webhook would. Removes a registered webhook first (Telegram allows one or the other). Dev only."""
	_siapkan_rahasia()
	_tg("deleteWebhook", drop_pending_updates=False)
	grup, akhir, offset, n = str(_conf("bpt_telegram_grup")), time.time() + 60 * int(menit), None, 0
	print(f"Mendengar grup {menit} menit (Ctrl+C untuk berhenti)...")
	while time.time() < akhir:
		try:
			upd = _tg("getUpdates", timeout=INGAT_DETIK, offset=offset, allowed_updates=["message", "callback_query"])
		except _Tunggu as t:
			time.sleep(t.detik)
			continue
		except RuntimeError as e:  # a network hiccup must not end the listener
			print(e)
			time.sleep(2)
			continue
		for u in upd if isinstance(upd, list) else []:
			offset = u["update_id"] + 1
			frappe.set_user("Administrator")
			if isinstance(u.get("callback_query"), dict):
				_tombol_ditekan(u["callback_query"], grup)
			elif isinstance(u.get("message"), dict):
				_balasan(u["message"], grup)
			frappe.db.commit()
			n += 1
		# what `jaga` does on a running bench: reminders and the deadline
		putaran()
		frappe.db.commit()
	return f"Selesai: {n} pesan diproses."


@frappe.whitelist(methods=["POST"])
# per IP, which a proxy may let the client pick: the per-user cap SIMULASI_PER_JAM is the real one
@rate_limit(limit=30, seconds=3600)
def simulasi() -> dict:
	"""The form's Simulasi salah baca button (Abel 2026-12-09): one of the sample NG reads (`kamera.CONTOH`) through
	the real path, as `uji_ragu`: held, Claude, then the team's group. Mode tunggal only (the demo path), with the
	second reader on; commits a sample retest at a sample BPT. 10 an hour per user: each spends a model call and posts
	to the group."""
	from bpt import kamera

	if not _jaga_dev() or replikasi.mode() != "tunggal":
		return {"ok": False, "pesan": "Simulasi hanya di mode tunggal (demo)."}
	if not aktif():
		return {"ok": False, "pesan": "Pembaca kedua belum aktif: isi kunci Telegram dan centang Aktif."}
	hitung = frappe.cache.make_key(f"bpt_simulasi_jam:{frappe.session.user}")
	n = frappe.cache.incr(hitung)
	if n == 1:
		frappe.cache.expire(hitung, 3600)
	if n > SIMULASI_PER_JAM:
		return {"ok": False, "pesan": f"Batas {SIMULASI_PER_JAM} simulasi per jam tercapai, coba lagi nanti."}
	ng = [i for i, c in enumerate(kamera.CONTOH, 1) if c[1] == "NG"]
	h = _coba(lambda: _ragu_contoh(random.choice(ng)))
	if not h["ok"]:
		return h
	r = h["pesan"]
	if r.get("ditahan"):
		return {"ok": True, "pesan": f"{r['nama']} ditahan: Claude membaca dulu, lalu grup Telegram bila ragu."}
	return {"ok": False, "pesan": f"{r.get('nama') or 'Retest'} tidak ditahan ({r.get('hasil')})."}


def uji_ragu(nomor: int = 3, plant_floor: str | None = None) -> dict:
	"""bench --site <site> execute bpt.baca_manual.uji_ragu --kwargs "{'nomor': 3}": one doubtful camera read from
	sample photo `nomor` (bpt/kamera_contoh/, the model's own read of it) at a sample BPT, through the real path: held,
	Claude, then the group. Mode tunggal (the demo path `kamera.terima`); commits a sample retest."""
	frappe.set_user("Administrator")
	return _ragu_contoh(nomor, plant_floor)


def _ragu_contoh(nomor: int, plant_floor: str | None = None) -> dict:
	"""`uji_ragu`'s core as the caller (a System Manager: `kamera._terima` checks it); never switches the user, so the
	form's button keeps its own session."""
	import os

	from bpt import kamera

	berkas, status, no_seri, produksi, yakin, asli = kamera.CONTOH[int(nomor) - 1]
	pf = plant_floor or frappe.db.get_value("Plant Floor", {"bpt_data_contoh": 1, "bpt_jenis": "BPT"}, "name")
	if not pf or not frappe.db.get_value("Plant Floor", pf, "bpt_data_contoh"):
		frappe.throw("Hanya untuk BPT contoh: jalankan bpt.setup.seed_demo dulu.")
	if not ragu(status, no_seri, produksi, yakin):
		status, yakin = (
			"NG",
			50,
		)  # a sample read well is made doubtful so the test reaches the group
	with open(os.path.join(os.path.dirname(kamera.__file__), "kamera_contoh", berkas), "rb") as f:
		foto = base64.b64encode(f.read()).decode()
	h = kamera._terima(
		pf,
		f"{kamera.UJI}{frappe.generate_hash(length=8)}",
		status,
		no_seri,
		produksi,
		yakin,
		foto,
		asli,
		cadangan=True,
	)
	frappe.db.commit()
	return h


# ---------------------------------------------------------------- self-check


def _check():
	"""bench --site <site> execute bpt.baca_manual._check: the doubt rule, formats, the hold, Claude accept/refuse
	(faked), the fallback to Telegram (faked: no network), the webhook's refusals, first answer wins, BATAS, the
	panorama token, spot checks with a correction, the recap, and that sample reads never enter; rolled back.
	Needs a sample BPT (bpt.setup.seed_demo). Runs on tunggal and sumber sites (mode faked to tunggal)."""
	import requests
	from PIL import Image

	from bpt import kamera
	from bpt.replikasi import skema

	frappe.set_user("Administrator")
	# formats (Abel 2026-11-18: NRP 3-3-6, production 2-digit month and 4-digit year)
	assert normal_nrp("106 002 170315") == "106-002-170315" and normal_nrp("106-002-17031?") is None
	assert normal_nrp("106002-17031") is None and normal_nrp("16942911") is None
	for teks in ("PROD 10-2017", "PROD10-2017", "PROD 10 -2017", "10 2017", "prod 3/2019"):
		assert normal_prod(teks), teks
	for teks in (
		"106002-17031",
		"16942911",
		"PROD 13-2017",
		"PROD 10-1989",
		f"PROD 01-{date.today().year + 1}",
	):
		assert normal_prod(teks) is None, teks
	assert urai("106-002-170315 10 2017") == ("106-002-170315", "PROD 10-2017")
	assert urai("106 002 170315 PROD 10-2017") == ("106-002-170315", "PROD 10-2017")
	assert urai("106-002-170315 -") == ("106-002-170315", "-") and urai("- 10 2017") == ("-", "PROD 10-2017")
	assert urai("halo") is None and urai("106-002-17031 10 2017") is None and urai("") is None
	# the twelve sample reads: 7 OK, 5 NG, every NG reads nothing at all (Abel 2026-12-10); every NG is doubtful, so
	# the Simulasi button reaches the group
	assert [c[1] for c in kamera.CONTOH].count("OK") == 7 and [c[1] for c in kamera.CONTOH].count("NG") == 5
	assert sum(not ns and not pr for _, _s, ns, pr, *_r in kamera.CONTOH) == 5, "every NG sample reads nothing"
	assert all(ragu(st, ns, pr, yk) for _, st, ns, pr, yk, _a in kamera.CONTOH if st == "NG")
	# one format on every card: an NRP read is 3-3-6 or none (a worn stamp), PROD as normal_prod writes it
	assert all(ns == "" or normal_nrp(ns) == ns for _, _s, ns, *_r in kamera.CONTOH), "a sample NRP is not 3-3-6"
	assert all(pr == "" or normal_prod(pr) == pr for _, _s, _n, pr, *_r in kamera.CONTOH), "a sample PROD is not PROD MM-YYYY"
	assert ragu("OK", "106-002-170315", "PROD 10-2017", None), "no confidence is doubtful"
	assert ragu("OK", "106-002-170315", "PROD 10-2017", 50), "low confidence is doubtful"
	# never replicated, never readable by anyone but a System Manager, never written outside this module
	assert DT not in skema.REPLIKA and "kamera_yakin" in skema.REPLIKA["Retest Tabung"]["tidak"]
	assert {p.role for p in frappe.get_meta(DT).permissions} == {"System Manager"}
	meta = frappe.get_meta("Retest Tabung")
	assert meta.get_field("kamera_no_seri").label == "No. Seri (Kamera)", "run bench migrate"
	assert meta.get_field("kamera_yakin").hidden and meta.get_field("kamera_yakin").permlevel == 1

	pf = frappe.db.get_value("Plant Floor", {"bpt_data_contoh": 1, "bpt_jenis": "BPT"}, "name")
	assert pf, "run bpt.setup.seed_demo first"
	buf = io.BytesIO()
	Image.new("RGB", (4000, 100), (120, 160, 40)).save(buf, "JPEG")
	assert Image.open(io.BytesIO(tumpuk(buf.getvalue()))).size == (1090, 400)

	kirim_tg, antre, claude_jawab = [], [], {}
	nomor = iter(range(5000, 6000))

	def tg_palsu(metode, berkas=None, **data):
		kirim_tg.append((metode, data))
		return {"message_id": next(nomor)} if metode in ("sendPhoto", "sendMessage") else {}

	def claude_palsu(gambar):
		if isinstance(claude_jawab.get("x"), Exception):
			raise claude_jawab["x"]
		return {**claude_jawab["x"], "masuk": 900, "keluar": 400, "biaya": 0.0058}

	asli = dict(
		tg=globals()["_tg"],
		claude=globals()["_claude"],
		enqueue=frappe.enqueue,
		commit=frappe.db.commit,
		log=frappe.log_error,
	)
	globals()["_tg"], globals()["_claude"] = tg_palsu, claude_palsu
	# the faked failures would leave Error Log rows (they commit on their own); kept for the assertion messages
	catatan = []
	frappe.log_error = lambda *a, **k: catatan.append((a, frappe.get_traceback()))
	frappe.enqueue = lambda *a, **k: antre.append(k.get("row"))
	frappe.db.commit = lambda *a, **k: None  # retest._simpan and the jobs commit; keep this check rolled back
	conf = dict(
		bpt_mode="tunggal",
		bpt_telegram_token="123:uji",
		bpt_telegram_grup="-1001",
		bpt_telegram_rahasia="rahasia-uji",
		bpt_kamera_kunci="kunci-uji",
		bpt_kamera_awasi_sampai=None,
	)
	urut = iter(range(1, 1000))

	def bacaan(status, no_seri, produksi, yakin, cadangan=True):
		idk = f"cekbaca-{frappe.generate_hash(length=8)}"
		# a different photo each time: Frappe gives identical files one URL
		b = io.BytesIO()
		Image.new("RGB", (4000, 100), tuple(random.randrange(256) for _ in range(3))).save(b, "JPEG")
		f = base64.b64encode(b.getvalue()).decode()
		return kamera._terima(pf, idk, status, no_seri, produksi, yakin, f, None, cadangan=cadangan)

	def baris(nama):
		return frappe.db.get_value(DT, {"retest": nama, "jenis": "Ragu"}, "*", as_dict=True)

	def kamera_(nama):
		return frappe.db.get_value(
			"Retest Tabung", nama, ["kamera_status", "kamera_no_seri", "kamera_produksi"], as_dict=True
		)

	def balas(pesan_id, teks, chat="-1001", rahasia="rahasia-uji", asal=None):
		u = {
			"message": {
				"message_id": 9000 + next(urut),
				"chat": {"id": int(chat)},
				"text": teks,
				"from": {"id": 77, "first_name": "Tim", "username": "tim1"},
				"reply_to_message": {"message_id": pesan_id, **(asal or {})},
			}
		}
		return proses(rahasia, json.dumps(u))

	def tekan(pesan_id, data, chat="-1001"):
		u = {
			"callback_query": {
				"id": "q1",
				"data": data,
				"from": {"id": 78, "first_name": "Ani"},
				"message": {"message_id": pesan_id, "chat": {"id": int(chat)}},
			}
		}
		return proses("rahasia-uji", json.dumps(u))

	assert frappe.db.exists("DocType", "Setelan Kamera"), "run bench migrate (Setelan Kamera)"
	setelan = frappe.get_single("Setelan Kamera")

	def setel(**nilai):
		setelan.update(nilai)
		setelan.save()

	try:
		# an empty form (the site's own settings would steer every case below): site config decides, as before
		setel(aktif=1, **{f: None for f in SETELAN.values()})
		# off (no Telegram config): a doubtful read is written as it is, as before
		with replikasi.konfig_uji(bpt_mode="tunggal", bpt_telegram_token=None):
			h = bacaan("NG", "106002-17031", "106002-17031", 90.7)
		assert "ditahan" not in h and kamera_(h["nama"]).kamera_status == "NG", h
		with replikasi.konfig_uji(**conf):
			assert aktif()
			# a sample read (isi_contoh's path) is never held
			h = bacaan("NG", "16942911", "16942911", 64.3, cadangan=False)
			assert "ditahan" not in h and not baris(h["nama"])
			# a confident well-formed read is written at once
			h = bacaan("OK", "106-002-170315", "PROD 10-2017", 97.9)
			assert "ditahan" not in h and kamera_(h["nama"]).kamera_status == "OK"
			# doubtful: photo stored, fields blank, a Menunggu row, the Claude job queued
			h = bacaan("NG", "106002-17031", "106002-17031", 90.7)
			r = baris(h["nama"])
			assert h.get("ditahan") == 1 and r.status == "Menunggu" and antre[-1] == r.name, (h, r)
			d = frappe.db.get_value(
				"Retest Tabung", h["nama"], ["kamera_status", "foto_kamera"], as_dict=True
			)
			assert not d.kamera_status and d.foto_kamera.startswith("/private/files/"), d
			assert not [c for c in kamera.contoh_foto() if c.foto_kamera == d.foto_kamera], (
				"a held read is lent"
			)
			# Claude settles it: format passes, no `?`; no Telegram outside the watch period
			claude_jawab["x"] = {"no_seri": "106 002 170315", "produksi": "PROD 10-2017"}
			n = len(kirim_tg)
			baca(r.name)
			r = baris(h["nama"])
			assert r.status == "Dibaca Claude" and r.claude_token_masuk == 900 and r.biaya_usd == 0.0058, r
			assert kamera_(h["nama"]) == {
				"kamera_status": "OK",
				"kamera_no_seri": "106-002-170315",
				"kamera_produksi": "PROD 10-2017",
			}, kamera_(h["nama"])
			assert len(kirim_tg) == n, "a Claude-settled read sends nothing outside the watch period"
			# Claude unsure (`?`), failing, keyless or over the cap: Telegram, never stuck
			for kasus, ubah in (
				("ragu", {"x": {"no_seri": "10?-002-170315", "produksi": "PROD 10-2017"}}),
				("json", {"x": ValueError("bukan json")}),
				("api", {"x": RuntimeError("putus")}),
			):
				claude_jawab.update(ubah)
				h = bacaan("NG", "106002-17031", "106002-17031", 90.7)
				r = baris(h["nama"])
				baca(r.name)
				r = baris(h["nama"])
				assert r.status == "Menunggu" and r.pesan_id and r.token_hash, (kasus, r)
				metode, data = kirim_tg[-1]
				assert metode == "sendPhoto" and data["chat_id"] == "-1001", kasus
				tombol = [b["text"] for baris_ in data["reply_markup"]["inline_keyboard"] for b in baris_]
				assert tombol == ["✏️ Jawab", "❌ Tidak terbaca"], (
					kasus,
					tombol,
				)  # nexio's read fails the format: no "nexio benar"
				assert "jawab sebelum" in data["caption"] and "Jawab" in data["caption"], data["caption"]
				assert urai("NRP 106-002-170315 PROD 10-2017") == ("106-002-170315", "PROD 10-2017")
				assert urai(CONTOH_BALAS) == ("106-002-170315", "PROD 10-2017")
			with replikasi.konfig_uji(bpt_kamera_kunci=None):
				h = bacaan("NG", "1", "2", 10)
				baca(baris(h["nama"]).name)
				assert baris(h["nama"]).pesan_id and not baris(h["nama"]).claude_token_masuk, (
					"no key: Telegram"
				)
			with replikasi.konfig_uji(bpt_kamera_batas_harian=0):
				claude_jawab["x"] = {"no_seri": "106-002-170315", "produksi": "PROD 10-2017"}
				h = bacaan("NG", "1", "2", 10)
				baca(baris(h["nama"]).name)
				assert baris(h["nama"]).status == "Menunggu" and baris(h["nama"]).pesan_id, (
					"over the cap: Telegram"
				)

			# the webhook: a held read answered by a reply; refusals first
			h = bacaan(
				"OK", "106-002-170315", "PROD 10-2017", 50
			)  # well-formed but unsure: "AI benar" offered
			claude_jawab["x"] = RuntimeError("putus")
			baca(baris(h["nama"]).name)
			r = baris(h["nama"])
			tombol = [b["text"] for baris_ in kirim_tg[-1][1]["reply_markup"]["inline_keyboard"] for b in baris_]
			assert tombol == ["✏️ Jawab", "✅ Pro Vision benar", "❌ Tidak terbaca"], tombol
			pid = int(r.pesan_id)
			assert balas(pid, "106-002-170315 10 2017", rahasia="salah") == 403, "a wrong secret is refused"
			assert balas(pid, "106-002-170315 10 2017", rahasia="") == 403
			assert (
				balas(pid, "106-002-170315 10 2017", chat="-1002") == 200
				and baris(h["nama"]).status == "Menunggu"
			)
			assert balas(4242, "106-002-170315 10 2017") == 200 and baris(h["nama"]).status == "Menunggu"
			assert tekan(pid, "b:BK-palsu") == 200 and baris(h["nama"]).status == "Menunggu", (
				"row name must match"
			)
			assert proses("rahasia-uji", "bukan json") == 200 and proses("rahasia-uji", "[1]") == 200
			n = len(kirim_tg)
			balas(pid, "halo")
			assert "Format salah" in kirim_tg[-1][1]["text"] and baris(h["nama"]).status == "Menunggu"
			balas(pid, "10600217031 10 2017")  # Abel 2026-11-18: one digit short
			assert kirim_tg[-1][1]["text"].startswith("NRP harus 12 angka, yang terketik 11"), kirim_tg[-1][1]
			balas(pid, "106-002-170315 13 2017")
			assert kirim_tg[-1][1]["text"].startswith("Bulan atau tahun"), kirim_tg[-1][1]
			balas(pid, "106 002 170316 PROD 11-2018")
			r = baris(h["nama"])
			assert r.status == "Dibaca Tim" and r.penjawab == "Tim (@tim1)" and r.penjawab_id == "77", r
			assert kamera_(h["nama"]) == {
				"kamera_status": "OK",
				"kamera_no_seri": "106-002-170316",
				"kamera_produksi": "PROD 11-2018",
			}
			assert any(m == "editMessageCaption" for m, _ in kirim_tg[n:]), "the caption is updated"
			# first answer wins: a later reply or tap changes nothing
			balas(pid, "999-999-999999 01 2000")
			assert (
				kirim_tg[-1][1]["text"] == "Sudah dijawab."
				and kamera_(h["nama"]).kamera_no_seri == "106-002-170316"
			)
			tekan(pid, f"t:{r.name}")
			assert kamera_(h["nama"]).kamera_status == "OK"

			# the Jawab button: a prompt with the reply box open; a reply to it settles the row, the prompt goes
			h = bacaan("NG", "106002-17031", "106002-17031", 90.7)
			claude_jawab["x"] = RuntimeError("putus")
			baca(baris(h["nama"]).name)
			r = baris(h["nama"])
			tekan(int(r.pesan_id), f"j:{r.name}")
			metode, data = kirim_tg[-1]
			assert metode == "sendMessage" and data["reply_markup"]["force_reply"] and r.name in data["text"], data
			minta1 = baris(h["nama"]).pesan_minta
			tekan(int(r.pesan_id), f"j:{r.name}")
			data = kirim_tg[-1][1] if kirim_tg[-1][0] == "sendMessage" else kirim_tg[-2][1]
			assert ("deleteMessage", {"chat_id": "-1001", "message_id": int(minta1)}) in kirim_tg, "one prompt per row"
			prompt = {"from": {"id": 123, "is_bot": True}, "text": data["text"]}
			palsu = {"from": {"id": 77}, "text": f"isi {r.name}"}
			balas(7777, "106-002-170315 10-2017", asal=palsu)
			assert baris(h["nama"]).status == "Menunggu", "a reply to someone else's message naming the row is ignored"
			balas(7778, "106-002-170315 10-2017", asal=prompt)
			assert baris(h["nama"]).status == "Dibaca Tim" and kamera_(h["nama"]).kamera_no_seri == "106-002-170315"
			assert any(m == "deleteMessage" for m, _ in kirim_tg[-3:]), "the prompt is removed"
			tekan(int(r.pesan_id), f"j:{r.name}")
			assert kirim_tg[-1][1].get("text") == "Sudah dijawab.", "no prompt for a settled row"

			# the buttons: AI benar, Tidak terbaca, and a half read with `-`
			for data_, st, hasil in (("b", "AI Benar", "OK"), ("t", "Tidak Terbaca", "NG")):
				h = bacaan("OK", "106 002 170315", "PROD10-2017", 50)
				baca(baris(h["nama"]).name)
				r = baris(h["nama"])
				assert tekan(int(r.pesan_id), f"{data_}:{r.name}") == 200
				r = baris(h["nama"])
				assert r.status == st and r.hasil == hasil and r.penjawab == "Ani", r
			assert kamera_(h["nama"]).kamera_no_seri == "106 002 170315", "Tidak terbaca keeps nexio's read"
			h = bacaan("NG", "16942911", "16942911", 64.3)
			baca(baris(h["nama"]).name)
			balas(int(baris(h["nama"]).pesan_id), "- 10 2017")
			assert kamera_(h["nama"]) == {
				"kamera_status": "NG",
				"kamera_no_seri": "16942911",
				"kamera_produksi": "PROD 10-2017",
			}, kamera_(h["nama"])
			assert tekan(int(baris(h["nama"]).pesan_id), f"b:{baris(h['nama']).name}") == 200

			# reminders every INGAT_DETIK (one at a time), then BATAS from the send: NG, Jawab kept; a late answer fixes it
			h = bacaan("NG", "106002-17031", "106002-17031", 90.7)
			baca(baris(h["nama"]).name)
			r = baris(h["nama"])
			n = len(kirim_tg)
			putaran()
			# only this photo's messages: a run past a minute lets earlier sections' held rows reach their deadline here
			ini = [d for _, d in kirim_tg[n:] if d.get("reply_to_message_id") == int(r.pesan_id) or r.name in str(d)]
			assert not ini, ("no reminder right after the photo", ini)
			frappe.db.set_value(
				DT, r.name, "waktu_kirim", add_to_date(now_datetime(), seconds=-20), update_modified=False
			)
			putaran()
			metode, data = kirim_tg[-1]
			assert metode == "sendMessage" and "detik lagi" in data["text"], data
			assert data["reply_to_message_id"] == int(r.pesan_id), "the reminder replies to the photo"
			ingat1 = baris(h["nama"]).pesan_ingat
			putaran()
			ingat2 = baris(h["nama"]).pesan_ingat
			assert ingat1 and ingat2 and ingat1 != ingat2, (ingat1, ingat2)
			assert ("deleteMessage", {"chat_id": "-1001", "message_id": int(ingat1)}) in kirim_tg, "old reminder removed"
			frappe.db.set_value(
				DT, r.name, "waktu_kirim", add_to_date(now_datetime(), minutes=-2), update_modified=False
			)
			putaran()
			assert baris(h["nama"]).status == "Lewat Batas" and kamera_(h["nama"]).kamera_status == "NG"
			assert kamera_(h["nama"]).kamera_no_seri == "106002-17031", "BATAS keeps nexio's read"
			assert not baris(h["nama"]).pesan_ingat, "the last reminder goes with the deadline"
			edit = [d for m, d in kirim_tg if m == "editMessageCaption"][-1]
			assert edit["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"j:{r.name}", "Jawab kept"
			tekan(int(r.pesan_id), f"j:{r.name}")
			assert kirim_tg[-1][0] == "sendMessage" and kirim_tg[-1][1]["reply_markup"]["force_reply"]
			balas(int(r.pesan_id), "106-002-170315 10-2017")
			assert baris(h["nama"]).status == "Dibaca Tim" and kamera_(h["nama"]) == {
				"kamera_status": "OK",
				"kamera_no_seri": "106-002-170315",
				"kamera_produksi": "PROD 10-2017",
			}, "a late answer still fixes the record"
			balas(int(r.pesan_id), "999-999-999999 01-2000")
			assert kirim_tg[-1][1]["text"] == "Sudah dijawab." and kamera_(h["nama"]).kamera_no_seri == "106-002-170315"
			# a row never sent (Claude stuck) closes BATAS + 2 minutes after it came in
			h2 = bacaan("NG", "106002-17031", "106002-17031", 90.7)
			r2 = baris(h2["nama"])
			putaran()
			assert baris(h2["nama"]).status == "Menunggu"
			frappe.db.set_value(DT, r2.name, "creation", add_to_date(now_datetime(), minutes=-4), update_modified=False)
			putaran()
			assert baris(h2["nama"]).status == "Lewat Batas"
			tutup()  # the cron only enqueues `jaga`
			# a reply to a reminder (the bot's own message naming the row) answers like a prompt reply
			h3 = bacaan("NG", "106002-17031", "106002-17031", 90.7)
			baca(baris(h3["nama"]).name)
			r3 = baris(h3["nama"])
			frappe.db.set_value(DT, r3.name, "waktu_kirim", add_to_date(now_datetime(), seconds=-20), update_modified=False)
			putaran()
			ingat = kirim_tg[-1][1]
			balas(int(baris(h3["nama"]).pesan_ingat), "106-002-170315 10-2017", asal={"from": {"id": 123}, "text": ingat["text"]})
			assert baris(h3["nama"]).status == "Dibaca Tim" and not baris(h3["nama"]).pesan_ingat
			# an answer landing while a reminder is sent (demo 2026-11-19): that reminder is deleted, none stays
			n = len(kirim_tg)
			_ingatkan(r3.name, r3.pesan_id, 30)
			assert len(kirim_tg) == n, ("no reminder for a settled row", kirim_tg[n:])
			h4 = bacaan("NG", "106002-17031", "106002-17031", 90.7)
			baca(baris(h4["nama"]).name)
			r4 = baris(h4["nama"])

			telat = []

			def tg_balapan(metode, berkas=None, **data):
				hasil = tg_palsu(metode, berkas, **data)
				if metode == "sendMessage" and "detik lagi" in data.get("text", ""):
					telat.append(hasil["message_id"])
					selesai(r4.name, "Dibaca Tim", "OK", "106-002-170315", "PROD 10-2017")
					_umumkan(r4.name, "jawaban")
				return hasil

			globals()["_tg"] = tg_balapan
			try:
				_ingatkan(r4.name, r4.pesan_id, 30)
			finally:
				globals()["_tg"] = tg_palsu
			assert telat and not baris(h4["nama"]).pesan_ingat, "the late reminder's id stays"
			assert ("deleteMessage", {"chat_id": "-1001", "message_id": telat[0]}) in kirim_tg, "late reminder left"

			# the panorama link: valid, wrong, expired
			token = "t" * 43
			frappe.db.set_value(
				DT, r.name, {"token_hash": _hash(token), "token_habis": add_to_date(now_datetime(), hours=1)}
			)
			kode, isi = halaman(token)
			assert kode == 200 and "data:image/jpeg;base64," in isi and pf not in isi, (
				"the page shows only the photo"
			)
			assert (
				halaman("x" * 43) == (404, "")
				and halaman(None) == (404, "")
				and halaman("pendek") == (404, "")
			)
			with replikasi.konfig_uji(bpt_telegram_token=None):
				assert halaman(token) == (404, ""), "the page is off with the feature (and on the copy)"
			frappe.db.set_value(DT, r.name, "token_habis", add_to_date(now_datetime(), hours=-1))
			assert halaman(token) == (404, ""), "an expired token"

			# leak hunt 2026-11-18: no Version diff carries kamera_yakin (getdoc's docinfo ignores permlevel)
			assert not frappe.get_all(
				"Version",
				filters={
					"ref_doctype": "Retest Tabung",
					"data": ["like", "%kamera_yakin%"],
					"docname": ["in", frappe.get_all(DT, pluck="retest")],
				},
				limit=1,
			), (
				"a camera write left a Version with kamera_yakin",
				frappe.get_all(
					"Version",
					filters={"ref_doctype": "Retest Tabung", "data": ["like", "%kamera_yakin%"],
						"docname": ["in", frappe.get_all(DT, pluck="retest")]},
					fields=["docname", "data", "creation"], limit=2,
				),
			)
			from bpt.patches import versi_tanpa_yakin

			lama = frappe.get_doc(
				{
					"doctype": "Version",
					"ref_doctype": "Retest Tabung",
					"docname": r.retest,
					"data": json.dumps({"changed": [["kamera_yakin", None, 90.7]]}),
				}
			).insert(ignore_permissions=True)
			sisa = frappe.get_doc(
				{
					"doctype": "Version",
					"ref_doctype": "Retest Tabung",
					"docname": r.retest,
					"data": json.dumps(
						{"changed": [["kamera_yakin", None, 50], ["kamera_status", None, "NG"]]}
					),
				}
			).insert(ignore_permissions=True)
			versi_tanpa_yakin.execute()
			assert not frappe.db.exists("Version", lama.name), "a yakin-only Version is deleted"
			assert "kamera_yakin" not in frappe.db.get_value("Version", sisa.name, "data"), "the rest is kept"
			# a malformed update from someone holding the secret is 200 and logged by type only, never a 500
			u = {
				"callback_query": {
					"id": "q",
					"data": "t:x",
					"from": [1],
					"message": {"message_id": 1, "chat": []},
				}
			}
			assert proses("rahasia-uji", json.dumps(u)) == 200
			assert (
				proses(
					"rahasia-uji", json.dumps({"message": {"chat": {"id": -1001}, "reply_to_message": []}})
				)
				== 200
			)

			# the watch period: a Claude-settled read goes out as a spot check; Salah, then a reply, corrects it
			with replikasi.konfig_uji(bpt_kamera_awasi_sampai=today()):
				claude_jawab["x"] = {"no_seri": "106-002-170815", "produksi": "PROD 10-2017"}
				h = bacaan("NG", "106002-17031", "106002-17031", 90.7)
				baca(baris(h["nama"]).name)
				r = baris(h["nama"])
				assert r.status == "Dibaca Claude" and r.cek == "Menunggu" and r.pesan_id, r
				assert [b["text"] for b in kirim_tg[-1][1]["reply_markup"]["inline_keyboard"][0]] == [
					"✅ Benar",
					"✏️ Salah",
				]
				tekan(int(r.pesan_id), f"n:{r.name}")
				assert baris(h["nama"]).cek == "Salah"
				balas(int(r.pesan_id), "106-002-170315 10 2017")
				r = baris(h["nama"])
				assert r.cek == "Dikoreksi" and kamera_(h["nama"]).kamera_no_seri == "106-002-170315", r
				balas(int(r.pesan_id), "999-999-999999 01 2000")
				assert kamera_(h["nama"]).kamera_no_seri == "106-002-170315", (
					"a corrected spot check is closed"
				)

			# hourly spot checks pick real nexio-settled reads only
			h_ok = bacaan("OK", "106-002-170315", "PROD 10-2017", 97.9)
			h_contoh = bacaan("OK", "106-002-170315", "PROD 10-2017", 97.9, cadangan=False)
			calon = _kandidat_acak(add_to_date(now_datetime(), hours=-1))
			assert h_ok["nama"] in calon, "a fresh nexio read is a spot-check candidate"
			frappe.db.set_value(
				"Retest Tabung", h_contoh["nama"], "id_mesin", f"{kamera.PENGIRIM}:kamera-contoh-9"
			)
			assert h_contoh["nama"] not in _kandidat_acak(add_to_date(now_datetime(), hours=-1)), (
				"a sample read"
			)
			# only this check's reads: the site's own recent reads would make the pick depend on its data
			h_ok2 = bacaan("OK", "106-002-170316", "PROD 11-2018", 95)
			calon = [h_ok["nama"], h_ok2["nama"]]
			asli_kandidat = globals()["_kandidat_acak"]
			globals()["_kandidat_acak"] = lambda sejak: list(calon)
			try:
				with replikasi.konfig_uji(bpt_kamera_acak_harian=48):
					acak()
			finally:
				globals()["_kandidat_acak"] = asli_kandidat
			cek = frappe.get_all(DT, filters={"jenis": "Cek Acak"}, fields=["retest", "cek", "status"])
			assert len([c for c in cek if c.retest in calon]) == 2 and all(
				c.cek == "Menunggu" for c in cek
			), (cek, catatan[-1:])
			tekan(
				int(frappe.db.get_value(DT, {"jenis": "Cek Acak"}, "pesan_id")),
				f"y:{frappe.db.get_value(DT, {'jenis': 'Cek Acak'}, 'name')}",
			)
			assert frappe.db.exists(DT, {"jenis": "Cek Acak", "cek": "Benar"})

			# the recap counts today's rows
			rekap_ = teks_rekap(getdate(today()))
			assert (
				"Ragu:" in rekap_
				and "Claude 2" in rekap_
				and "lewat batas 1" in rekap_
				and "salah 1" in rekap_
			), rekap_

			# a Telegram failure never leaks the token
			asli_post = requests.post
			requests.post = lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError(f"{a[0]} gagal"))
			try:
				asli["tg"]("sendMessage", chat_id="-1001", text="x")
			except RuntimeError as e:
				assert "123:uji" not in str(e) and "ConnectionError" in str(e), e
			else:
				raise AssertionError("a failed request must raise")
			finally:
				requests.post = asli_post
			# Baca Kamera is written by this module only
			try:
				frappe.get_doc(DT, r.name).save()
			except frappe.PermissionError:
				frappe.clear_messages()
			else:
				raise AssertionError("a direct save must be refused")
		with replikasi.konfig_uji(**{**conf, "bpt_mode": "salinan"}):
			assert not aktif(), "never on the on-prem copy"
		# Setelan Kamera (Developer menu, Abel 2026-11-19): the form, then site config, then the module default
		with replikasi.konfig_uji(bpt_kamera_model="dari-config", bpt_kamera_batas_harian=5):
			assert _conf("bpt_kamera_model") == "dari-config"
			assert _angka("bpt_kamera_batas_menit", BATAS_MENIT) == BATAS_MENIT
			assert _angka("bpt_kamera_batas_harian", BATAS_HARIAN) == 5
			setel(batas_harian="0", model="claude-opus-5-5")
			assert _angka("bpt_kamera_batas_harian", BATAS_HARIAN) == 0, "the form's 0 is real: Claude off"
			assert _conf("bpt_kamera_model") == "claude-opus-5-5"
			setel(batas_harian="7", batas_menit="2.5")
			assert _angka("bpt_kamera_batas_harian", BATAS_HARIAN) == 7
			assert _angka("bpt_kamera_batas_menit", BATAS_MENIT) == 2.5
		setel(model=None, batas_harian=None, batas_menit=None)
		# the model's provider (Abel 2026-11-19): a `vendor/model` through OpenRouter with its own key, its cost from
		# the answer; Claude's from HARGA
		assert _biaya("claude-sonnet-5-5", 1_000_000, 1_000_000) == 12.0 and _biaya("lain", 5, 5) == 0.0
		assert _biaya("claude-haiku-5-5", 1_000_000, 0) == 0.1 and _biaya("claude-opus-5-5", 0, 1_000_000) == 20.0
		pilihan = frappe.get_meta("Setelan Kamera").get_field("model").options.split("\n")
		assert pilihan[0] == "" and MODEL in pilihan and set(HARGA) <= set(pilihan), pilihan
		assert all(_lewat_or(m) for m in pilihan if m and m not in HARGA), "a non-Claude model without a vendor/"
		import requests

		post_asli, kirim_or = requests.post, {}

		class _Balas:
			status_code = 200

			def json(self):
				return {
					"choices": [{"message": {"content": '```json\n{"no_seri": "106-002-170315", "produksi": null}\n```'}}],
					"usage": {"prompt_tokens": 1500, "completion_tokens": 300, "cost": 0.0042},
				}

		def post_palsu(url, **k):
			kirim_or.update(url=url, **k)
			return _Balas()

		with replikasi.konfig_uji(bpt_openrouter_kunci="or-uji", bpt_kamera_kunci="kunci-uji"):
			setel(model="openai/gpt-5.5")
			assert _kunci() == "or-uji" and status()["penyedia"] == "OpenRouter"
			requests.post = post_palsu
			try:
				hasil = asli["claude"](b"x")  # the real one (claude_palsu stands in for it)
			finally:
				requests.post = post_asli
			assert hasil == {"no_seri": "106-002-170315", "produksi": None, "masuk": 1500, "keluar": 300, "biaya": 0.0042}
			assert kirim_or["url"] == URL_OR and kirim_or["json"]["model"] == "openai/gpt-5.5"
			assert kirim_or["headers"]["Authorization"] == "Bearer or-uji" and kirim_or["timeout"] == WAKTU_OR
			setel(model="claude-haiku-5-5")
			assert _kunci() == "kunci-uji"
			with replikasi.konfig_uji(bpt_kamera_kunci=None):
				assert not _kunci(), "OpenRouter's key never stands in for Claude's"
		setel(model=None)
		assert not {"bpt_telegram_token", "bpt_telegram_rahasia", "bpt_kamera_kunci", "bpt_openrouter_kunci"} & set(SETELAN), "a secret on the form"
		assert not {"token", "rahasia", "kunci"} & {d.fieldname for d in frappe.get_meta("Setelan Kamera").fields}
		# bounds (leak hunt 2026-11-19: 1e300 minutes overflowed add_to_date and stranded every held read)
		for salah in (
			{"batas_menit": "abc"}, {"batas_menit": "-1"}, {"batas_menit": "1e400"}, {"batas_menit": "1e300"},
			{"batas_menit": "100000"}, {"batas_menit": "0.1"}, {"yakin_min": "150"}, {"acak_harian": "1000"},
			{"batas_harian": "1000000"}, {"grup": "abc"}, {"grup": "-100 1"}, {"grup": "5535276163"},
		):
			try:
				setel(**salah)
			except frappe.ValidationError:
				frappe.clear_messages()
			else:
				raise AssertionError(f"{salah} was saved")
			setelan.reload()
		setel(grup=" -1001 ")
		assert setelan.grup == "-1001", "the group id is stored without spaces (the webhook compares it as text)"
		setel(grup=None)
		try:
			setel(batas_harian="2.5")  # a count is a whole number
		except frappe.ValidationError:
			frappe.clear_messages()
			setelan.reload()
		else:
			raise AssertionError("batas_harian 2.5 was saved")
		with replikasi.konfig_uji(**conf):
			setel(aktif=0)
			assert not aktif(), "the form's switch is off"
			# what was already sent still settles: the webhook judges answers, the deadline ticks run
			assert terpasang() and proses("salah", "{}") == 403 and proses("rahasia-uji", "{}") == 200
			setel(aktif=1)
			assert aktif()

			# a setup screen says what is wrong (final review 2026-11-19), never the token
			galat = {}

			def tg_rusak(metode, berkas=None, **data):
				galat["detik"] = data.get("detik")
				raise galat["x"]

			globals()["_tg"] = tg_rusak
			try:
				for x, harap in (
					(RuntimeError("telegram getMe: 401 bot 123:uji"), "Token bot salah."),
					(RuntimeError("telegram sendMessage: 400 Bad Request: chat not found 123:uji"),
						"ID grup salah, atau bot belum masuk grup."),
					(RuntimeError("telegram getMe: ConnectionError"), "Telegram tidak terjangkau."),
					(ValueError("123:uji"), "Gagal: ValueError"),
				):
					galat["x"] = x
					st = status()
					assert st["ok"] and st["aktif"] and st["bot"] is None and st["tg_galat"] == harap, (x, st)
					assert galat["detik"] == 5, "status waits at most 5 s for Telegram"
					assert st["token"] and st["rahasia"] and st["kunci"] and st["grup"], st
					assert not any(y in json.dumps(st, default=str) for y in ("123:uji", "rahasia-uji", "kunci-uji", "or-uji")), st
					for f in (tes_kirim, pasang):
						hasil = f()
						assert hasil == {"ok": False, "pesan": harap}, (x, hasil)
				assert not frappe.message_log, "a caught failure must not leave a dialog"
			finally:
				globals()["_tg"] = tg_palsu
			st = status()
			assert st["tg_galat"] is None and st["menunggu"] >= 0 and st["claude_hari_ini"] >= 1, st
			assert st["biaya_usd"] >= 0.0058 and st["penyedia"] == "Anthropic", st
		# every role but System Manager: no method, no read or write of the form (leak hunt 2026-11-19)
		from frappe import client as klien_frappe

		lain =["pemilik@sumedang.test", "operator@sumedang.test", "pertamina@contoh.test", "mor3@contoh.test"]
		lain += frappe.get_all("Has Role", {"role": "PC BPT", "parenttype": "User"}, pluck="parent", limit=1)
		for pengguna in ["Guest", *(u for u in lain if frappe.db.exists("User", u))]:
			frappe.set_user(pengguna)
			try:
				for f in (
					status, tes_kirim, pasang, simulasi,
					lambda: klien_frappe.get("Setelan Kamera", "Setelan Kamera"),
					lambda: klien_frappe.get_single_value("Setelan Kamera", "model"),
					lambda: klien_frappe.set_value("Setelan Kamera", "Setelan Kamera", "batas_harian", "0"),
				):
					try:
						f()
					except frappe.PermissionError:
						frappe.clear_messages()
					else:
						raise AssertionError(f"{pengguna} ran {getattr(f, '__name__', 'a form read or write')}")
			finally:
				frappe.set_user("Administrator")
		frappe.clear_document_cache("Setelan Kamera", "Setelan Kamera")
		assert not frappe.get_single("Setelan Kamera").batas_harian, "a refused set_value changed the form"
		# the Simulasi salah baca button (Abel 2026-12-09): a sample NG read held for the second reader, as the System
		# Manager (no user switch); refused outside tunggal and with the reader off, as a line, never a dialog
		setel(aktif=1)
		jam = frappe.cache.make_key("bpt_simulasi_jam:Administrator")
		frappe.cache.delete(jam)
		try:
			with replikasi.konfig_uji(**conf):
				h = simulasi()
				assert h["ok"] and "ditahan" in h["pesan"] and frappe.session.user == "Administrator", h
				nama = h["pesan"].split()[0]
				assert baris(nama).status == "Menunggu" and not kamera_(nama).kamera_status, nama
				# settled, it is still no real read (spot checks, recap) and no sample Retest Demo lends
				frappe.db.set_value("Retest Tabung", nama, "kamera_status", "NG")
				assert nama not in kamera.asli(), "a simulated read counted as a real camera read"
				lend = {c.foto_kamera for c in kamera.contoh_foto()}
				assert kamera_(nama).foto_kamera not in lend, "Retest Demo would lend a simulated read"
				# the per-user cap: rate_limit keys on an IP a proxy may let the client pick
				frappe.cache.set(jam, SIMULASI_PER_JAM)
				batas = f"Batas {SIMULASI_PER_JAM} simulasi per jam tercapai, coba lagi nanti."
				assert simulasi() == {"ok": False, "pesan": batas}
		finally:
			frappe.cache.delete(jam)
		with replikasi.konfig_uji(**{**conf, "bpt_telegram_token": None}):
			assert simulasi() == {"ok": False, "pesan": "Pembaca kedua belum aktif: isi kunci Telegram dan centang Aktif."}
		for m in ("sumber", "salinan", "Salinan"):
			with replikasi.konfig_uji(**{**conf, "bpt_mode": m}):
				assert simulasi() == {"ok": False, "pesan": "Simulasi hanya di mode tunggal (demo)."}, m
		assert not frappe.message_log, "a refused simulation must not leave a dialog"
		# on the copy (or a typo'd mode) a System Manager who types /desk/setelan-kamera gets a line, never a dialog
		for m in ("salinan", "Salinan"):
			with replikasi.konfig_uji(**{**conf, "bpt_mode": m}):
				assert status() == {"ok": False, "mode": False}, m
				for f in (tes_kirim, pasang):
					assert f() == {"ok": False, "pesan": "Tidak dipakai di mode ini."}, m
				assert not frappe.message_log, m
		# every log line of the faked failures: the type only, never a secret
		for a, _ in catatan:
			assert not any(x in str(a) for x in ("123:uji", "rahasia-uji", "kunci-uji")), a
		print("baca_manual._check: OK")
	finally:
		frappe.db.rollback()
		frappe.clear_document_cache("Setelan Kamera", "Setelan Kamera")  # the cache outlives the rollback
		globals()["_tg"], globals()["_claude"] = asli["tg"], asli["claude"]
		frappe.enqueue, frappe.db.commit, frappe.log_error = asli["enqueue"], asli["commit"], asli["log"]
