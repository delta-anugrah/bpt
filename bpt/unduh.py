"""Unduh Excel/PDF of a screen's report (Abel 2026-12-23): Laporan SPBE, Data Kendaraan, Kejadian Gate, Dokumen SPA/LO,
Master SPBE, Rekap Harian, Status Stasiun.

The browser sends the report's name and the screen's filters; the server reads the rows itself as the asking user and
lays the report out (`bpt/laporan_layar.py`), and the Asisten's builders (`bpt/laporan.py`) render it, every value
escaped, no URL fetched. Behind Setelan Akses `unduh` (`peran.METODE_FITUR`) like every other export, and behind each
screen's own switch.
"""

import json
import re

import frappe
from frappe.core.doctype.access_log.access_log import make_access_log

from bpt import akses, laporan_layar
from bpt import laporan as berkas

KUNCI_PDF = "bpt_unduh_pdf"
BATAS = 30  # calls per user per 5 minutes (per user: an office shares one IP)
MAKS_JSON = 5000  # characters of the filters


def _batas(user: str) -> bool:
	k = frappe.cache.make_key(f"bpt_unduh:{user}")
	n = frappe.cache.incrby(k, 1)
	if n == 1 or frappe.cache.ttl(k) == -1:
		frappe.cache.expire(k, 300)
	return n <= BATAS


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
def buat(laporan, format, saringan=None):
	"""Download the report `laporan` (`laporan_layar.LAPORAN`) as xlsx or pdf; `saringan` is a JSON object of filters."""
	akses.wajib("unduh")
	if not _batas(frappe.session.user):
		frappe.throw("Terlalu banyak unduhan. Coba lagi dalam 5 menit.")
	if format not in ("xlsx", "pdf"):
		frappe.throw("Format harus xlsx atau pdf.")
	try:
		if saringan is not None and (not isinstance(saringan, str) or len(saringan) > MAKS_JSON):
			raise ValueError("Filter tidak sah.")
		try:
			saringan = json.loads(saringan or "{}")
		except (ValueError, RecursionError):  # deeply nested JSON
			raise ValueError("Filter tidak sah.") from None
		lap = laporan_layar.susun(laporan, saringan)
	except ValueError as e:
		frappe.throw(str(e))
	content = _pdf(lap) if format == "pdf" else berkas.xlsx(lap)
	make_access_log(file_type=format.upper(), method="Export", page=lap["judul"])
	nama = re.sub(r"[^A-Za-z0-9]+", "-", lap["judul"]).strip("-") or "Laporan"  # ASCII: Frappe escapes the name
	frappe.response.filename = f"{nama}-{frappe.utils.today()}.{format}"
	frappe.response.filecontent = content
	frappe.response.type = "download"


def _check():
	"""bench --site bpt.localhost execute bpt.unduh._check: the door (format, filters' shape, the switch), and one PDF at a
	time. The reports themselves: `laporan_layar._check`. Redis keys only."""
	from bpt import peran

	assert peran.METODE_FITUR.get("bpt.unduh.buat") == "unduh", "the download skips Setelan Akses"
	for salah in (("timbangan", "docx", "{}"), ("timbangan", "xlsx", "[" * 4000), ("timbangan", "xlsx", "[]"), ("timbangan", "xlsx", "x" * 6000), ("tabel", "pdf", "{}")):
		try:
			buat(*salah)
		except frappe.ValidationError:
			frappe.clear_messages()
			continue
		raise AssertionError(f"accepted {salah[:2]}")
	lap = laporan_layar.susun("timbangan", {})
	k = frappe.cache.make_key(KUNCI_PDF)
	assert _pdf(lap)[:5] == b"%PDF-" and not frappe.cache.get(k), "the PDF lock stays held"
	assert frappe.cache.set(k, "lain", nx=True, ex=30), "another PDF is being made now, run again"
	try:
		_pdf(lap)
		raise AssertionError("two PDFs at once")
	except frappe.ValidationError:
		assert frappe.cache.get(k) == b"lain", "released another request's lock"
	finally:
		frappe.cache.delete(k)
	frappe.clear_messages()
	print("unduh._check: ok")
