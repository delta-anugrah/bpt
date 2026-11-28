"""Every PDF Desk makes, through WeasyPrint (the sweep of 2026-10-21).

wkhtmltopdf isn't installed. Frappe's Chrome generator shares one browser between the web process's requests: a
request that dies leaves request interception switched on for the whole browser, and from then on every PDF is an
empty reply. Its bulk merge breaks too (it hands back bytes where a PdfWriter is expected), and each background job
left a Chrome running. So the form PDF, the print page's PDF button, bulk print and a report's PDF all come here.

What goes in is Frappe's own print HTML (`frappe.get_print`, print permission checked as Frappe does). The fetcher
reads only data: URIs and this site's /assets and public /files, from disk: nothing goes over the network, and a
report's HTML comes from the browser.
"""

import functools
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

import frappe
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.translate import print_language
from frappe.www.printview import validate_print_permission

from bpt import akses


def _fetcher():
	from weasyprint.urls import URLFetcher

	host = urlparse(frappe.utils.get_url()).hostname
	akar = {
		"/assets/": os.path.abspath(os.path.join(frappe.local.sites_path, "assets")),
		"/files/": os.path.abspath(frappe.get_site_path("public", "files")),
	}

	class Lokal(URLFetcher):
		def fetch(self, url, headers=None):
			if url.startswith("data:"):
				return super().fetch(url, headers)
			u = urlparse(url)
			if u.scheme in ("http", "https") and u.hostname == host:  # Frappe links its CSS without the port
				for awal, root in akar.items():
					if u.path.startswith(awal):
						# lexical, not realpath: sites/assets/<app> are symlinks into the apps
						p = os.path.normpath(os.path.join(root, unquote(u.path[len(awal):])))
						if p.startswith(root + os.sep) and os.path.isfile(p):
							return super().fetch(Path(p).as_uri(), headers)
			raise ValueError(f"URL diblokir: {url[:60]}")

	return Lokal()


@functools.cache
def _fc_reference():
	from weasyprint.text.ffi import ffi, fontconfig

	ffi.cdef("FcConfig *FcConfigReference (FcConfig *config);", override=True)
	return fontconfig.FcConfigReference


def _pdf(html: str, css: str = "") -> bytes:
	from weasyprint import CSS, HTML
	from weasyprint.text.fonts import FontConfiguration

	# WeasyPrint 68 releases its Fontconfig config twice (FcConfigDestroy after handing it to Pango's font map, and
	# again through ffi.gc), so the font map kept a freed config and a later garbage collection segfaulted in
	# pango_fc_font_map_finalize (`bench execute bpt.cetak._check` exited 139 about one run in four). Memory stays flat
	# over 60 renders with the reference put back, so nothing leaks.
	# ponytail: tied to FontConfiguration._config; drop it when WeasyPrint stops releasing the config twice
	fonts = FontConfiguration()
	_fc_reference()(fonts._config)
	# Bootstrap's 20px under a table: a float column ending near the foot of a page pushed its section's clearfix onto
	# a blank last page (every 12-step Retest Tabung). A user stylesheet, so only !important beats the document's CSS
	return HTML(string=html, base_url=frappe.utils.get_url(), url_fetcher=_fetcher()).write_pdf(
		stylesheets=[CSS(string=".print-format .table { margin-bottom: 0 !important }" + css)], font_config=fonts
	)


def _html(doctype, name, format=None, doc=None, no_letterhead=0, letterhead=None) -> str:
	# the HTML Frappe makes for a single-pass renderer; Chrome's variant scripts its header and footer
	frappe.local.form_dict.pdf_generator = "wkhtmltopdf"
	return frappe.get_print(doctype, name, format, doc=doc, no_letterhead=no_letterhead, letterhead=letterhead)


def _bukan_anak(doctype) -> None:
	# second layer behind peran.saring: a child row's print permission is its parent DocType's alone, so any reader
	# of Delivery Note printed another company's Delivery Note Item (leak hunt 2026-11-14)
	if frappe.is_table(str(doctype)):
		frappe.throw("Tidak diizinkan.", frappe.PermissionError)


@frappe.whitelist(allow_guest=True)
def pdf(doctype, name, format=None, doc=None, no_letterhead=0, language=None, letterhead=None, pdf_generator=None):
	"""print_format.download_pdf: a form's PDF and the print page's PDF button."""
	_bukan_anak(doctype)
	akses.wajib("unduh")  # Setelan Akses
	doc = doc or frappe.get_doc(doctype, name)
	validate_print_permission(doc)
	with print_language(language):
		html = _html(doctype, name, format, doc, no_letterhead, letterhead)
	frappe.local.response.filename = "{}.pdf".format(name.replace(" ", "-").replace("/", "-"))
	frappe.local.response.filecontent = _pdf(html)
	frappe.local.response.type = "pdf"


def _ukuran(opsi: dict) -> str:
	"""The bulk-print dialog's page size, safe for CSS: {"page-size": "A4"}, or page-width and page-height in mm."""
	if opsi.get("page-width") and opsi.get("page-height"):
		return f"{float(opsi['page-width']):g}mm {float(opsi['page-height']):g}mm"
	return re.sub(r"[^A-Za-z0-9]", "", str(opsi.get("page-size") or "")) or "A4"


def _banyak(doctype, name, format=None, no_letterhead=False, letterhead=None, options=None) -> bytes:
	from pypdf import PdfWriter

	akses.wajib("unduh")  # Setelan Akses
	opsi = json.loads(options) if isinstance(options, str) else (options or {})
	if isinstance(doctype, str) and doctype.lstrip().startswith("{"):
		doctype = json.loads(doctype)
	if isinstance(doctype, dict):  # {doctype: [names]}
		docs = [(dt, n) for dt, names in doctype.items() for n in names]
	else:
		docs = [(doctype, n) for n in (json.loads(name) if isinstance(name, str) else name)]
	css = f"@page {{ size: {_ukuran(opsi)} }}"
	out = PdfWriter()
	for dt, n in docs:
		_bukan_anak(dt)
		validate_print_permission(frappe.get_doc(dt, n))
		out.append(io.BytesIO(_pdf(_html(dt, n, format, no_letterhead=no_letterhead, letterhead=letterhead), css)))
	buf = io.BytesIO()
	out.write(buf)
	return buf.getvalue()


def _nama_berkas(doctype, name) -> str:
	gaya_dict = isinstance(doctype, dict) or str(doctype).lstrip().startswith("{")  # then `name` is the file name
	return str(name if gaya_dict else doctype).replace(" ", "-").replace("/", "-")


@frappe.whitelist()
def pdf_banyak(doctype, name, format=None, no_letterhead=False, letterhead=None, options=None):
	"""print_format.download_multi_pdf: a list's Actions › Print."""
	frappe.local.response.filecontent = _banyak(doctype, name, format, no_letterhead, letterhead, options)
	frappe.local.response.filename = _nama_berkas(doctype, name) + ".pdf"
	frappe.local.response.type = "pdf"


@frappe.whitelist()
def pdf_banyak_latar(doctype, name, format=None, no_letterhead=False, letterhead=None, options=None):
	"""print_format.download_multi_pdf_async (Background Print, forced above 25 records): built right away, and the
	link comes back in a dialog. Frappe's job announces its file over realtime, which never arrives while socket.io
	can't authenticate (bpt.localhost isn't in /etc/hosts)."""
	isi = _banyak(doctype, name, format, no_letterhead, letterhead, options)
	berkas = frappe.get_doc({
		"doctype": "File", "is_private": 1, "content": isi,
		"file_name": f"{_nama_berkas(doctype, name)}-{frappe.generate_hash(length=8)}.pdf",
	}).insert()
	frappe.msgprint(f'<a href="{berkas.unique_url}" target="_blank" rel="noopener">Unduh PDF</a>', title="PDF siap")
	return {"task_id": frappe.generate_hash()}


@frappe.whitelist()
def pdf_siap():
	"""pdf.is_wkhtmltopdf_valid: the print page asks before every PDF and shows "Invalid wkhtmltopdf version" when
	wkhtmltopdf is missing, though no PDF here needs it."""
	return True


@frappe.whitelist()
def laporan(html, orientation="Landscape"):
	"""print_format.report_to_pdf: a report's PDF (menu › PDF). The HTML links Frappe's print stylesheet."""
	akses.wajib("unduh")  # Setelan Akses
	make_access_log(file_type="PDF", method="PDF", page=html)
	arah = "landscape" if orientation == "Landscape" else "portrait"
	# Frappe shrinks the font only above 20 columns (print_template.html), so Stok Gudang's 20 ran off the page. In the
	# document, not the user stylesheet: Frappe's inline 4pt for a wider report still wins
	html = html.replace("</head>", "<style>.print-format.landscape { font-size: 7.5pt } .print-format.landscape td, "
		".print-format.landscape th { padding: 3px !important }</style></head>", 1)
	frappe.local.response.filename = "report.pdf"
	frappe.local.response.filecontent = _pdf(html, f"@page {{ size: A4 {arah}; margin: 10mm }}")
	frappe.local.response.type = "pdf"


def _check():
	"""bench --site bpt.localhost execute bpt.cetak._check: the fetcher refuses everything but this site's assets and
	public files; a form (no blank last page), a two-record bulk print, a report and a Surat Jalan come out as real
	PDFs. Writes nothing."""
	from frappe.utils.jinja_globals import bundled_asset
	from pypdf import PdfReader

	f, base = _fetcher(), frappe.utils.get_url()
	for url in (
		"http://169.254.169.254/latest/meta-data", "file:///etc/passwd", "https://example.com/assets/x.css",
		base + "/assets/../../sites/bpt.localhost/site_config.json", base + "/assets/%2e%2e/%2e%2e/site_config.json",
		base + "/private/files/x.pdf", base + "/api/method/frappe.auth.get_logged_user",
	):
		try:
			f.fetch(url)
			raise AssertionError(f"fetched {url}")
		except ValueError:
			pass
	f.fetch("http://" + urlparse(base).hostname + bundled_asset("print.bundle.css"))  # as Frappe links it

	frappe.set_user("Administrator")
	halaman = lambda b: len(PdfReader(io.BytesIO(b)).pages)  # noqa: E731
	teks = lambda b: [p.extract_text() for p in PdfReader(io.BytesIO(b)).pages]  # noqa: E731
	rt = frappe.get_all("Retest Tabung", order_by="creation desc", limit=2, pluck="name")
	# no blank last page: a 12-step trail's table margin pushed one
	j12 = frappe.db.sql("select parent from `tabJejak Proses Tabung` where parenttype = 'Retest Tabung' group by parent having count(*) = 12 limit 1", pluck=True)
	assert all(t.strip() for t in teks(_pdf(_html("Retest Tabung", (j12 or rt)[0]))))
	assert halaman(_banyak("Retest Tabung", json.dumps(rt), options='{"page-size": "A4"}')) >= 2
	assert halaman(_banyak({"Retest Tabung": rt[:1]}, "x", options='{"page-width": 100, "page-height": 150}')) >= 1
	assert _ukuran({"page-size": "A4; } body { display: none"}) == "A4bodydisplaynone"  # no CSS from the dialog
	frappe.local.response.clear()
	laporan(f'<link rel="stylesheet" href="{base}{bundled_asset("print.bundle.css")}"><h1>Uji</h1><table><tr><td>1</td></tr></table>')
	assert frappe.local.response.filecontent.startswith(b"%PDF-")
	dn = frappe.get_all("Delivery Note", limit=1, pluck="name")
	if dn:  # Surat Jalan, 100 cylinders in memory: the first are on page 1, every page names the DO and the page
		do = frappe.get_doc("Delivery Note", dn[0])
		do.bpt_tabung = do.bpt_tabung[:100]
		t = teks(_pdf(_html("Delivery Note", do.name, "Surat Jalan BPT", doc=do)))
		assert do.bpt_tabung[0].tabung in t[0] and all(f"{do.name} · Halaman {i} dari {len(t)}" in x for i, x in enumerate(t, 1))
	frappe.set_user("pertamina@contoh.test")  # no Delivery Note: no DO print
	if dn:
		try:
			_banyak("Delivery Note", json.dumps(dn))
			raise AssertionError("Pertamina printed a DO")
		except frappe.PermissionError:
			frappe.clear_messages()
	frappe.set_user("Administrator")
	print("cetak ok")
