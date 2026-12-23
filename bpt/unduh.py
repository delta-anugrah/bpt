"""Unduh Excel/PDF of a table a screen shows (Abel 2026-12-23): Laporan SPBE, Data Kendaraan, Dokumen SPA/LO, Master SPBE.

The browser sends the table as it is drawn (its header, its rows after the page's own filters and search), so the file
holds exactly what the user sees and nothing more: those rows came from the page's own scoped read. The server only
checks the shape and sizes and renders it with the Asisten's report builders (`bpt/laporan.py`), every value escaped,
no URL fetched. Behind Setelan Akses `unduh` (`peran.METODE_FITUR`) like every other export.
"""

import json
import re

import frappe
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.utils.xlsxutils import ILLEGAL_CHARACTERS_RE

from bpt import akses
from bpt import laporan as berkas

MAKS_KOLOM = 40
MAKS_BARIS = 5000
# WeasyPrint's time and memory follow the cells: 1,000 rows x 12 took 10 s and 400 MB over the baseline, past a small
# server's 450 MB container (leak hunt 2026-12-23), so a PDF is capped by cells and text, one at a time per site
MAKS_PDF_SEL = 3000
MAKS_PDF_HURUF = 200_000
KUNCI_PDF = "bpt_unduh_pdf"
BATAS = 30  # calls per user per 5 minutes (per user: an office shares one IP)
MAKS_SEL = 500  # characters per cell
MAKS_JSON = 3_000_000  # bytes of the rows' JSON
JENIS = {"spbe": "Laporan SPBE", "bpt": "Laporan BPT"}


def _teks(v, maks: int, nama: str) -> str:
	if not isinstance(v, str) or not _bersih(v) or len(v) > maks:
		raise ValueError(f"{nama} tidak sah.")
	return _bersih(v)


def _bersih(v: str) -> str:
	return ILLEGAL_CHARACTERS_RE.sub("", v).strip()  # openpyxl refuses control characters


def _sel(v):
	"""A cell: text, a number or empty; nothing else (a nested list or object is refused)."""
	if v is None or isinstance(v, int | float) and not isinstance(v, bool) and abs(v) < 1e15:  # NaN fails this too
		return v
	if isinstance(v, str):
		return _bersih(v)[:MAKS_SEL]
	raise ValueError("Isi tabel tidak sah.")


def susun(judul, kolom, angka, baris, keterangan=None, jenis="spbe", contoh=False) -> dict:
	"""The checked report spec (`laporan.pdf`/`xlsx`'s `lap`) of one table section."""
	judul = _teks(judul, 120, "Judul")
	if not isinstance(kolom, list) or not 0 < len(kolom) <= MAKS_KOLOM:
		raise ValueError("Kolom tidak sah.")
	kolom = [_teks(k, 80, "Kolom") for k in kolom]
	if not isinstance(angka, list) or len(angka) != len(kolom) or not all(isinstance(a, bool) for a in angka):
		raise ValueError("Kolom angka tidak sah.")
	if not isinstance(baris, list) or len(baris) > MAKS_BARIS:
		raise ValueError(f"Paling banyak {MAKS_BARIS} baris.")
	isi = []
	for r in baris:
		if not isinstance(r, list) or len(r) != len(kolom):
			raise ValueError("Baris tidak sah.")
		isi.append([_sel(v) if a or v is None else str(_sel(v)) for v, a in zip(r, angka, strict=True)])
	# one text cell ("–", "8.000 kg") makes the whole column text: Excel's number format would fail on it
	angka = [a and not any(isinstance(r[j], str) for r in isi) for j, a in enumerate(angka)]
	ket = _bersih(keterangan)[:300] if isinstance(keterangan, str) else ""
	return {
		"judul": judul,
		"jenis": JENIS.get(jenis, JENIS["spbe"]),
		"ringkasan": "",
		"bpt": "PERTA PAS",
		"cakupan": ket or judul,
		"waktu": frappe.utils.format_datetime(frappe.utils.now_datetime(), "dd-MM-yyyy HH:mm"),
		"oleh": frappe.utils.get_fullname(frappe.session.user),
		"data_contoh": bool(contoh),
		"mendatar": len(kolom) > 6,
		"max_baris": MAKS_BARIS,
		"bagian": [{
			"judul": judul, "keterangan": ket, "tampil": "tabel", "kolom": kolom, "angka": angka,
			"agregat": angka, "label": None, "nilai": [], "baris": isi, "jumlah": len(isi), "terpotong": False,
		}],
	}


def _batas(user: str) -> bool:
	k = frappe.cache.make_key(f"bpt_unduh:{user}")
	n = frappe.cache.incrby(k, 1)
	if n == 1 or frappe.cache.ttl(k) == -1:
		frappe.cache.expire(k, 300)
	return n <= BATAS


def _periksa_pdf(lap) -> None:
	b = lap["bagian"][0]
	huruf = sum(len(str(v)) for r in b["baris"] for v in r if v is not None)
	if len(b["baris"]) * len(b["kolom"]) > MAKS_PDF_SEL or huruf > MAKS_PDF_HURUF:
		raise ValueError(f"Tabel terlalu besar untuk PDF (paling banyak {MAKS_PDF_SEL // len(b['kolom'])} baris). Persempit filter atau unduh Excel.")


def _pdf(lap) -> bytes:
	"""One PDF at a time: two large ones together could pass the container's memory."""
	k = frappe.cache.make_key(KUNCI_PDF)
	tanda = frappe.generate_hash(length=16)
	if not frappe.cache.set(k, tanda, nx=True, ex=120):
		frappe.throw("PDF lain sedang dibuat. Coba lagi sebentar.")
	try:
		return berkas.pdf(lap)
	finally:
		if frappe.cache.get(k) == tanda.encode():  # not a lock another request took after ours expired
			frappe.cache.delete(k)


@frappe.whitelist(methods=["POST"])
def tabel(judul, kolom, angka, baris, format, keterangan=None, jenis="spbe", contoh=0):
	"""Download the table as xlsx or pdf; `kolom`, `angka`, `baris` arrive as JSON text."""
	akses.wajib("unduh")
	if not _batas(frappe.session.user):
		frappe.throw("Terlalu banyak unduhan. Coba lagi dalam 5 menit.")
	if format not in ("xlsx", "pdf"):
		frappe.throw("Format harus xlsx atau pdf.")
	try:
		if not isinstance(baris, str) or len(baris) > MAKS_JSON:
			raise ValueError("Tabel terlalu besar.")
		try:
			kolom, angka, baris = (json.loads(x) if isinstance(x, str) else x for x in (kolom, angka, baris))
		except (ValueError, RecursionError):  # deeply nested JSON
			raise ValueError("Tabel tidak sah.") from None
		lap = susun(judul, kolom, angka, baris, keterangan, jenis, frappe.utils.cint(contoh))
		if format == "pdf":
			_periksa_pdf(lap)
	except ValueError as e:
		frappe.throw(str(e))
	content = _pdf(lap) if format == "pdf" else berkas.xlsx(lap)
	make_access_log(file_type=format.upper(), method="Export", page=lap["judul"])
	nama = re.sub(r"[^A-Za-z0-9]+", "-", lap["judul"]).strip("-") or "Laporan"  # ASCII: Frappe escapes the name
	frappe.response.filename = f"{nama}-{frappe.utils.today()}.{format}"
	frappe.response.filecontent = content
	frappe.response.type = "download"


def _check():
	"""bench --site bpt.localhost execute bpt.unduh._check: shapes refused, a real xlsx and pdf built, HTML stays text,
	a formula stays text in Excel, the PDF caps and lock, the method sits behind `unduh`. Redis keys only."""
	import io

	from openpyxl import load_workbook

	ok = susun("Uji <b>tabel</b>", ["Nama", "Jumlah"], [False, True], [["=1+1", 1234.5], ["<script>x</script>", None]])
	for salah in (
		dict(judul="", kolom=["A"], angka=[False], baris=[]),
		dict(judul="T", kolom=[], angka=[], baris=[]),
		dict(judul="T", kolom=["A"], angka=[False, True], baris=[]),
		dict(judul="T", kolom=["A"], angka=[False], baris=[["a", "b"]]),
		dict(judul="T", kolom=["A"], angka=[False], baris=[[{"x": 1}]]),
		dict(judul="T", kolom=["A"], angka=[True], baris=[[float("nan")]]),
		dict(judul="T", kolom=["A"], angka=[True], baris=[[10**400]]),
		dict(judul="T", kolom=["A"], angka=[False], baris=[["a"]] * (MAKS_BARIS + 1)),
	):
		try:
			susun(**salah)
		except ValueError:
			continue
		raise AssertionError(f"accepted {salah}")
	assert ok["mendatar"] is False and ok["bagian"][0]["baris"][0] == ["=1+1", 1234.5]
	wb = load_workbook(io.BytesIO(berkas.xlsx(ok)))
	ws = wb.worksheets[1]
	assert ws["A2"].data_type == "s" and ws["A2"].value == "=1+1", "a formula ran in Excel"
	assert ws["B2"].value == 1234.5
	pdf = berkas.pdf(ok)
	assert pdf[:5] == b"%PDF-" and len(pdf) > 1000
	from bpt.laporan import html_bagian

	assert "<script>" not in html_bagian(ok["bagian"][0], 10) and "&lt;script&gt;" in html_bagian(ok["bagian"][0], 10)
	campur = susun("Campur", ["N"], [True], [[5], ["8.000 kg"], ["a\x07b"]])
	assert campur["bagian"][0]["angka"] == [False] and berkas.xlsx(campur) and berkas.pdf(campur)
	wide = susun("Lebar", [f"K{i}" for i in range(8)], [False] * 8, [["x"] * 8])
	assert wide["mendatar"] and berkas.pdf(wide)[:5] == b"%PDF-"
	kotor = susun("T\x07x", ["A\x07"], [False], [["a"]], "k\x07")
	assert berkas.xlsx(kotor) and kotor["judul"] == "Tx"
	_periksa_pdf(susun("T", ["A"] * 10, [False] * 10, [["a"] * 10] * 300))
	for besar in ([["a"] * 10] * 301, [["x" * 500] * 10] * 41):
		try:
			_periksa_pdf(susun("T", ["A"] * 10, [False] * 10, besar))
		except ValueError:
			continue
		raise AssertionError("a PDF past the caps was accepted")
	k = frappe.cache.make_key(KUNCI_PDF)
	assert _pdf(ok)[:5] == b"%PDF-" and not frappe.cache.get(k), "the PDF lock stays held"
	assert frappe.cache.set(k, "lain", nx=True, ex=30), "another PDF is being made now, run again"
	try:
		_pdf(ok)
		raise AssertionError("two PDFs at once")
	except frappe.ValidationError:
		assert frappe.cache.get(k) == b"lain", "released another request's lock"
	finally:
		frappe.cache.delete(k)
	frappe.clear_messages()
	try:
		tabel("T", "[" * 100000, "[]", "[]", "xlsx")
		raise AssertionError("nested JSON accepted")
	except frappe.ValidationError:
		frappe.clear_messages()
	from bpt import peran

	assert peran.METODE_FITUR.get("bpt.unduh.tabel") == "unduh", "the download skips Setelan Akses"
	print("unduh._check: ok")
