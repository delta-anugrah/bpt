"""Report files for the Asisten (Asisten PERTA PAS): Excel, PDF and PowerPoint built in memory from `asisten.isi()` output, plus the SVG
charts the chat preview and the PDF share. No database access here; the heavy imports stay inside each renderer.

`lap` (from `isi`): judul, ringkasan (markdown), bpt, waktu, oleh, data_contoh, and bagian: a list of
{judul, tampil (tabel|batang|garis|pai), kolom (labels), angka (numeric column?), label (index or None),
nilai (value column indexes), baris (rows as lists), jumlah, terpotong}.
"""

import base64
import functools
import html
import io
import math
import re
from pathlib import Path

import nh3
from babel.numbers import format_decimal
from frappe.utils import md_to_html

IMAGES = Path(__file__).parent / "public" / "images"
LOGOS = (IMAGES / "pertamina-logo.png", IMAGES / "perta-logo.png")
BIRU, MERAH, ABU = "#0068B4", "#E31E25", "#5F6B7A"  # Pertamina accents
WARNA = ("#0068B4", "#E31E25", "#7AB929", "#F6A800", "#5F6B7A", "#00A3E0", "#8E44AD", "#16A085")
HTML_TAGS = {
	"p", "br", "strong", "em", "b", "i", "code", "pre", "ul", "ol", "li", "h1", "h2", "h3", "h4",
	"table", "thead", "tbody", "tr", "th", "td", "blockquote", "hr", "del",
}  # no a/img/style: nothing in an answer or a report can make a browser or the PDF renderer load a URL
LINK = re.compile(r"(ftp|http)s?://|mailto:|(in|ex)ternal:|file://", re.I)
MAX_PDF_BARIS = 200
MAX_SLIDE_BARIS = 12


def html_aman(markdown: str) -> str:
	"""Markdown from Claude -> HTML with only text tags left (the chat answer and the PDF summary)."""
	# markdown2 only starts a list after a blank line; Claude often puts one right under a bold line
	markdown = re.sub(r"(?m)^(?!\s*(?:[-*+]|\d+\.)\s)(\S.*)\n(?=\s*(?:[-*+]|\d+\.)\s)", r"\1\n\n", markdown or "")
	return nh3.clean(
		str(md_to_html(markdown) or ""),
		tags=HTML_TAGS,
		attributes={"th": {"style"}, "td": {"style"}},
		filter_style_properties={"text-align"},
		url_schemes=set(),
		link_rel=None,
	)


def angka(v) -> str:
	if isinstance(v, int | float) and not isinstance(v, bool):
		return format_decimal(v, "#,##0.##", locale="id")  # weights need 2 decimals: RBS works in 50 g steps
	return "" if v is None else str(v)


def _e(v) -> str:
	return html.escape(angka(v))


def sel(b, j, v) -> str:
	"""A table cell as text: a plain int of a non-aggregate column (a year, a step) keeps no thousands dot."""
	if isinstance(v, int) and not isinstance(v, bool) and not b["agregat"][j]:
		return str(v)
	return angka(v)


def _polos(markdown: str) -> list[str]:
	"""Markdown -> plain lines for Excel and PowerPoint."""
	out = []
	for line in (markdown or "").splitlines():
		line = re.sub(r"^\s*(#+|[-*]|\d+\.)\s+", "", line)
		line = re.sub(r"[*_`]|^\s*\|?\s*-{3,}.*$", "", line).strip(" |")
		if line:
			out.append(re.sub(r"\s*\|\s*", "  ·  ", line))
	return out


def _seri(b) -> tuple[list[str], list[tuple[str, list[float]]]]:
	"""Chart labels and value series of a chart section (None counts as 0)."""
	labels = [sel(b, b["label"], r[b["label"]]) or "(kosong)" for r in b["baris"]]
	series = [(b["kolom"][j], [float(r[j] or 0) for r in b["baris"]]) for j in b["nilai"]]
	return labels, series


def _skala(maks: float) -> float:
	"""A round axis maximum: 1, 2, 2.5 or 5 times a power of ten."""
	if maks <= 0:
		return 1
	p = 10 ** math.floor(math.log10(maks))
	return next(m * p for m in (1, 2, 2.5, 5, 10) if m * p >= maks)


def svg_grafik(b) -> str:
	"""A small hand-made SVG chart (bar, line or pie) of one chart section; every label is escaped."""
	labels, series = _seri(b)
	w, h, kiri, atas, bawah = 640, 300, 56, 16, 64
	teks = 'font-family="Helvetica,Arial,sans-serif" font-size="11" fill="#333"'
	legenda = math.ceil(len(series) / 4) if len(series) > 1 and b["tampil"] != "pai" else 0
	out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h + 16 * legenda}" role="img">']
	if b["tampil"] == "pai":  # a narrower canvas, so the legend stays readable when the chat panel shrinks it
		out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 {h}" role="img">']
		teks = teks.replace('font-size="11"', 'font-size="15"')
		vals, total, a0, cx, cy, r = series[0][1], sum(series[0][1]), -math.pi / 2, 150, 150, 120
		for i, (lab, v) in enumerate(zip(labels, vals, strict=True)):
			a1 = a0 + 2 * math.pi * v / total
			x0, y0, x1, y1 = cx + r * math.cos(a0), cy + r * math.sin(a0), cx + r * math.cos(a1), cy + r * math.sin(a1)
			big = 1 if a1 - a0 > math.pi else 0
			path = (
				f'<circle cx="{cx}" cy="{cy}" r="{r}"' if a1 - a0 > 2 * math.pi - 1e-3
				else f'<path d="M{cx},{cy} L{x0:.1f},{y0:.1f} A{r},{r} 0 {big},1 {x1:.1f},{y1:.1f} Z"'
			)
			out.append(f'{path} fill="{WARNA[i % len(WARNA)]}" stroke="#fff" stroke-width="1.5"/>')
			y = 40 + i * 30
			out.append(f'<rect x="300" y="{y - 13}" width="16" height="16" fill="{WARNA[i % len(WARNA)]}"/>')
			lab = lab if len(lab) <= 14 else lab[:13] + "…"
			out.append(
				f'<text x="322" y="{y}" {teks}>{html.escape(lab)}: {_e(v)} ({angka(round(100 * v / total, 1))}%)</text>'
			)
			a0 = a1
		return "".join(out) + "</svg>"
	maks = _skala(max((v for _, vals in series for v in vals), default=0))
	lebar, tinggi, n = w - kiri - 16, h - atas - bawah, len(labels)
	y_ = lambda v: atas + tinggi - tinggi * max(v, 0) / maks  # noqa: E731
	for k in range(5):
		v = maks * k / 4
		out.append(f'<line x1="{kiri}" x2="{w - 16}" y1="{y_(v):.1f}" y2="{y_(v):.1f}" stroke="#e2e6e9"/>')
		out.append(f'<text x="{kiri - 6}" y="{y_(v) + 4:.1f}" text-anchor="end" {teks}>{_e(v)}</text>')
	langkah = max(1, math.ceil(n / 12))  # at most ~12 axis labels
	for i, lab in enumerate(labels):
		if i % langkah == 0:
			x = kiri + lebar * (i + 0.5) / n
			if n <= 4:  # room for a site's whole name, straight under its bar
				lab = lab if len(lab) <= 88 // n else lab[: 88 // n - 1] + "…"
				out.append(f'<text x="{x:.1f}" y="{atas + tinggi + 18}" text-anchor="middle" {teks}>{html.escape(lab)}</text>')
				continue
			lab = lab if len(lab) <= 14 else lab[:13] + "…"
			out.append(
				f'<text x="{x:.1f}" y="{atas + tinggi + 14}" text-anchor="end" transform="rotate(-35 {x:.1f} {atas + tinggi + 14})" '
				f"{teks}>{html.escape(lab)}</text>"
			)
	for s, (_, vals) in enumerate(series):
		warna = WARNA[s % len(WARNA)]
		if b["tampil"] == "garis":
			titik = " ".join(f"{kiri + lebar * (i + 0.5) / n:.1f},{y_(v):.1f}" for i, v in enumerate(vals))
			out.append(f'<polyline points="{titik}" fill="none" stroke="{warna}" stroke-width="2.5"/>')
			out += [f'<circle cx="{p.split(",")[0]}" cy="{p.split(",")[1]}" r="3" fill="{warna}"/>' for p in titik.split()]
		else:
			bw = lebar / n * 0.8 / len(series)
			for i, v in enumerate(vals):
				x = kiri + lebar * i / n + lebar / n * 0.1 + s * bw
				out.append(f'<rect x="{x:.1f}" y="{y_(v):.1f}" width="{bw:.1f}" height="{atas + tinggi - y_(v):.1f}" fill="{warna}"/>')
				if n * len(series) <= 16:
					out.append(f'<text x="{x + bw / 2:.1f}" y="{y_(v) - 4:.1f}" text-anchor="middle" {teks}>{_e(v)}</text>')
	for s, (nama, _) in enumerate(series if legenda else []):
		x, y = kiri + (s % 4) * 150, h + 2 + 16 * (s // 4)
		nama = nama if len(nama) <= 22 else nama[:21] + "…"
		out.append(f'<rect x="{x}" y="{y}" width="12" height="12" fill="{WARNA[s % len(WARNA)]}"/>')
		out.append(f'<text x="{x + 16}" y="{y + 10}" {teks}>{html.escape(nama)}</text>')
	return "".join(out) + "</svg>"


def html_bagian(b, max_rows: int, nomor: int | None = None) -> str:
	"""One section as HTML: heading, source and filters, chart and table, every value escaped (the PDF body and the chat
	preview)."""
	no = f"<span class='no'>{nomor}</span>" if nomor else ""
	out = [f"<section><h2>{no}{html.escape(b['judul'])}</h2>"]
	if b.get("keterangan"):
		out.append(f"<p class='ket'>{html.escape(b['keterangan'])}</p>")
	if b["tampil"] != "tabel":
		out.append(svg_grafik(b))
	kanan = ' style="text-align:right"'
	out.append("<table><thead><tr>")
	out += [f"<th{kanan if b['angka'][j] else ''}>{html.escape(k)}</th>" for j, k in enumerate(b["kolom"])]
	out.append("</tr></thead><tbody>")
	for r in b["baris"][:max_rows]:
		out.append(
			"<tr>" + "".join(f"<td{kanan if b['angka'][j] else ''}>{html.escape(sel(b, j, v))}</td>" for j, v in enumerate(r)) + "</tr>"
		)
	out.append("</tbody></table>")
	catatan = [f"+{angka(b['jumlah'] - max_rows)} baris lagi"] if b["jumlah"] > max_rows else []
	if b["terpotong"]:
		catatan.append(f"hanya {angka(b['jumlah'])} baris pertama")
	if catatan:
		out.append(f'<p class="catatan">{html.escape(" · ".join(catatan))}</p>')
	return "".join(out) + "</section>"


def pratinjau(lap) -> str:
	"""The report as it shows in the chat: every section with all its rows (at most MAX_ROWS, 200). The panel shows a
	chart alone and a table's first 10 rows, and opens a section large, every row, on a click (Abel 2026-11-09: "+N baris
	lagi" confused users)."""
	return f"<h3>{html.escape(lap['judul'])}</h3>" + "".join(html_bagian(b, len(b["baris"])) for b in lap["bagian"])


@functools.cache
def _logo(i: int) -> bytes:
	"""A logo at print size: perta-logo.png is 1546 px wide (188 KB), and every file carried all of it."""
	from PIL import Image

	img = Image.open(LOGOS[i])
	img.thumbnail((800, 180))
	out = io.BytesIO()
	img.save(out, "PNG", optimize=True)
	return out.getvalue()


def _data_uri(i: int) -> str:
	return "data:image/png;base64," + base64.b64encode(_logo(i)).decode()


def info_sampul(lap) -> list[tuple[str, str]]:
	"""The cover's facts, in every format: what it covers, when, who made it."""
	baris = [("Cakupan", lap.get("cakupan") or lap["bpt"])]
	if lap.get("periode"):
		baris.append(("Periode", lap["periode"]))
	return baris + [("Dibuat", lap["waktu"]), ("Oleh", lap["oleh"]), ("Isi", f"{len(lap['bagian'])} bagian")]


def _css(teks: str) -> str:
	"""Text for a CSS content string: anything but letters and plain punctuation escaped."""
	return "".join(c if c.isalnum() or c in " ·-.,()" else f"\\{ord(c):x} " for c in teks)


def pdf(lap) -> bytes:
	from weasyprint import HTML

	kaki = f"{lap['bpt']}{' · DATA CONTOH' if lap['data_contoh'] else ''}"
	huruf = "8pt Helvetica, Arial, sans-serif"
	css = f"""
@page {{ size: A4{" landscape" if lap.get("mendatar") else ""}; margin: 22mm 16mm 20mm;
  @top-left {{ content: "{_css(lap['judul'])}"; font: {huruf}; color: {ABU}; }}
  @top-right {{ content: "PERTA PAS"; font: bold {huruf}; color: {BIRU}; }}
  @bottom-left {{ content: "{_css(kaki)}"; font: {huruf}; color: {ABU}; }}
  @bottom-right {{ content: "Halaman " counter(page) " dari " counter(pages); font: {huruf}; color: {ABU}; }} }}
@page :first {{ @top-left {{ content: none; }} @top-right {{ content: none; }}
  @bottom-left {{ content: none; }} @bottom-right {{ content: none; }} }}
body {{ font: 10pt/1.5 Helvetica, Arial, sans-serif; color: #1f272e; }}
.sampul {{ page-break-after: always; padding-top: 12mm; }}
.sampul .logo img {{ height: 12mm; margin-right: 10mm; vertical-align: middle; }}
.sampul .jenis {{ margin-top: 40mm; color: {ABU}; font-size: 10pt; letter-spacing: 1.5pt; text-transform: uppercase; }}
.sampul h1 {{ font-size: 28pt; line-height: 1.15; color: {BIRU}; margin: 3mm 0 0; }}
.garis {{ height: 3pt; background: {MERAH}; width: 40mm; margin: 7mm 0 9mm; }}
.sampul table.info {{ width: auto; font-size: 10.5pt; margin: 0; }}
.sampul table.info td {{ border: 0; padding: 1.2mm 8mm 1.2mm 0; background: none; }}
.sampul table.info td:first-child {{ color: {ABU}; }}
.sampul table.info td:last-child {{ font-weight: bold; }}
.contoh {{ display: inline-block; margin-top: 9mm; padding: 2mm 5mm; border: 1.5pt solid {MERAH}; color: {MERAH}; font-weight: bold; letter-spacing: .5pt; }}
.daftar {{ margin-top: 22mm; border-top: .5pt solid #d5dbe0; padding-top: 5mm; }}
.daftar h3 {{ font-size: 9pt; color: {ABU}; letter-spacing: 1pt; text-transform: uppercase; margin: 0 0 2mm; }}
.daftar ol {{ margin: 0; padding-left: 5mm; }}
.daftar li {{ padding: .6mm 0; }}
.ringkasan {{ background: #F3F7FB; border-left: 3pt solid {BIRU}; padding: 3mm 5mm; margin: 2mm 0 4mm; }}
.ringkasan p:first-child {{ margin-top: 0; }} .ringkasan p:last-child, .ringkasan ul:last-child {{ margin-bottom: 0; }}
h2 {{ color: {BIRU}; font-size: 13pt; border-bottom: 1.5pt solid {MERAH}; padding-bottom: 1mm; margin: 9mm 0 1.5mm; }}
h2 .no {{ color: {MERAH}; margin-right: 2mm; }}
.ket {{ color: {ABU}; font-size: 8.5pt; margin: 0 0 3mm; }}
section {{ page-break-inside: avoid; }}
svg {{ width: 100%; height: auto; margin: 2mm 0; }}
table {{ width: 100%; border-collapse: collapse; font-size: 8.5pt; margin-top: 2mm; }}
thead {{ display: table-header-group; }}
th {{ background: {BIRU}; color: #fff; text-align: left; padding: 1.5mm 2mm; }}
td {{ border-bottom: .5pt solid #d5dbe0; padding: 1.2mm 2mm; }}
tbody tr:nth-child(even) td {{ background: #F5F7F9; }}
.catatan {{ color: {ABU}; font-size: 8pt; }}
"""
	logos = "".join(f'<img src="{_data_uri(i)}">' for i in range(len(LOGOS)))
	info = "".join(f"<tr><td>{html.escape(k)}</td><td>{html.escape(v)}</td></tr>" for k, v in info_sampul(lap))
	# one section needs no contents list; on a landscape cover it spilled onto an almost empty page
	daftar = "".join(f"<li>{html.escape(b['judul'])}</li>" for b in lap["bagian"]) if len(lap["bagian"]) > 1 else ""
	isi = [
		f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>",
		f"<div class='sampul'><div class='logo'>{logos}</div><div class='jenis'>{html.escape(lap.get('jenis', 'Laporan BPT'))}</div>",
		f"<h1>{html.escape(lap['judul'])}</h1><div class='garis'></div><table class='info'>{info}</table>",
		"<div class='contoh'>DATA CONTOH</div>" if lap["data_contoh"] else "",
		f"<div class='daftar'><h3>Isi laporan</h3><ol>{daftar}</ol></div>" if daftar else "",
		"</div>",
	]
	if lap["ringkasan"]:
		isi.append(f"<h2>Ringkasan</h2><div class='ringkasan'>{html_aman(lap['ringkasan'])}</div>")
	isi += [html_bagian(b, lap.get("max_baris", MAX_PDF_BARIS), nomor=i) for i, b in enumerate(lap["bagian"], 1)]
	isi.append("</body></html>")
	return HTML(string="".join(isi), url_fetcher=_fetcher()).write_pdf()


def _fetcher():
	"""Only data: URIs (the inlined logos). `allowed_protocols` can't say that: weasyprint/urls.py splits on "://"."""
	from weasyprint.urls import URLFetcher

	class HanyaData(URLFetcher):
		def fetch(self, url, headers=None):
			if not url.startswith("data:"):
				raise ValueError(f"URL diblokir: {url[:60]}")
			return super().fetch(url, headers)

	return HanyaData()


def xlsx(lap) -> bytes:
	from openpyxl import Workbook
	from openpyxl.chart import BarChart, LineChart, PieChart, Reference
	from openpyxl.drawing.image import Image
	from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
	from openpyxl.drawing.xdr import XDRPositiveSize2D
	from openpyxl.utils.units import pixels_to_EMU
	from openpyxl.styles import Alignment, Font, PatternFill
	from openpyxl.utils import get_column_letter
	from openpyxl.workbook.child import INVALID_TITLE_REGEX

	def tulis(ws, row, col, v, **style):
		c = ws.cell(row=row, column=col, value=v)
		if isinstance(v, str):
			c.data_type = "s"  # openpyxl would turn "=..." into a live formula
		for k, s in style.items():
			setattr(c, k, s)
		return c

	wb = Workbook()
	ws = wb.active
	ws.title = "Ringkasan"
	for i in range(len(LOGOS)):  # one per column (A, B), 34 px high: an offset past its column's width gets clamped
		img = Image(io.BytesIO(_logo(i)))
		img.width, img.height = img.width * 34 / img.height, 34
		img.anchor = OneCellAnchor(
			_from=AnchorMarker(col=i, row=0, colOff=0, rowOff=pixels_to_EMU(6)),
			ext=XDRPositiveSize2D(pixels_to_EMU(img.width), pixels_to_EMU(img.height)),
		)
		ws.add_image(img)
	ws.sheet_view.showGridLines = False
	ws.column_dimensions["A"].width = 24
	ws.column_dimensions["B"].width = 34
	ws.column_dimensions["C"].width = 90
	abu, biru, atas = Font(color=ABU[1:]), Font(bold=True, color=BIRU[1:]), Alignment(wrap_text=True, vertical="top")
	tulis(ws, 4, 1, lap.get("jenis", "Laporan BPT").upper(), font=abu)
	tulis(ws, 5, 1, lap["judul"], font=Font(size=18, bold=True, color=BIRU[1:]))
	baris = 6
	for k, v in info_sampul(lap):
		baris += 1
		tulis(ws, baris, 1, k, font=abu)
		tulis(ws, baris, 2, v, font=Font(bold=True))
	if lap["data_contoh"]:
		baris += 1
		tulis(ws, baris, 1, "DATA CONTOH", font=Font(bold=True, color=MERAH[1:]))
	if lap["ringkasan"]:
		baris += 2
		tulis(ws, baris, 1, "Ringkasan", font=biru)
		for line in _polos(lap["ringkasan"]):
			baris += 1
			ws.merge_cells(start_row=baris, start_column=1, end_row=baris, end_column=3)
			tulis(ws, baris, 1, line, alignment=atas)
			ws.row_dimensions[baris].height = 15 * max(1, math.ceil(len(line) / 130))
	baris += 2
	tulis(ws, baris, 1, "Isi laporan", font=biru)
	putih, isi_biru = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=BIRU[1:])
	baris += 1
	for j, k in enumerate(("No", "Bagian (sheet)", "Sumber dan filter"), 1):
		tulis(ws, baris, j, k, font=putih, fill=isi_biru)
	for i, b in enumerate(lap["bagian"], 1):
		baris += 1
		tulis(ws, baris, 1, str(i))
		tulis(ws, baris, 2, b["judul"], alignment=atas)
		tulis(ws, baris, 3, b.get("keterangan", ""), alignment=atas, font=abu)

	jenis = {"batang": BarChart, "garis": LineChart, "pai": PieChart}
	for i, b in enumerate(lap["bagian"], 1):
		t = f"{i} {INVALID_TITLE_REGEX.sub('', b['judul']).replace(chr(39), '')}".strip()
		if len(t) > 31:  # Excel's limit: whole words, without a parenthesis or a "dan"/"per" left open
			pendek = re.sub(r"\s*\([^)]*$", "", t[:32].rsplit(" ", 1)[0]).rstrip(" -–,:")
			pendek = re.sub(r"(\s+(dan|atau|per|di|ke|dari|untuk|yang|dengan))+$", "", pendek)
			t = pendek if pendek != str(i) else t[:31].rstrip()  # one long word: cut it rather than leave just the number
		ws = wb.create_sheet(t)
		for j, k in enumerate(b["kolom"], 1):
			tulis(ws, 1, j, k, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=BIRU[1:]))
		bulat = [
			b["angka"][j] and all(v is None or float(v).is_integer() for v in col)
			for j, col in enumerate(zip(*b["baris"], strict=True))
		]
		for r, row in enumerate(b["baris"], 2):
			for j, v in enumerate(row, 1):
				c = tulis(ws, r, j, v)
				if b["angka"][j - 1]:
					c.number_format = "#,##0" if bulat[j - 1] else "#,##0.00"
		for j, k in enumerate(b["kolom"], 1):
			panjang = max([len(k), *(len(angka(row[j - 1])) for row in b["baris"])])
			ws.column_dimensions[get_column_letter(j)].width = min(panjang + 3, 50)
		ws.freeze_panes = "A2"
		ws.auto_filter.ref = ws.dimensions
		bawah = len(b["baris"]) + 3  # below the table: the header row stays row 1 (freeze, filter, chart references)
		if b.get("keterangan"):
			tulis(ws, bawah, 1, b["keterangan"], font=Font(italic=True, color=ABU[1:]))
			bawah += 1
		if b["terpotong"]:
			tulis(ws, bawah, 1, f"Hanya {angka(b['jumlah'])} baris pertama.", font=Font(italic=True, color=ABU[1:]))
		if b["tampil"] in jenis:
			chart = jenis[b["tampil"]]()
			chart.title = b["judul"]
			n = len(b["baris"]) + 1
			for j in b["nilai"]:
				chart.add_data(Reference(ws, min_col=j + 1, min_row=1, max_row=n), titles_from_data=True)
			chart.set_categories(Reference(ws, min_col=b["label"] + 1, min_row=2, max_row=n))
			chart.width, chart.height = 20, 10
			ws.add_chart(chart, f"{get_column_letter(len(b['kolom']) + 2)}2")
	out = io.BytesIO()
	wb.save(out)
	return out.getvalue()


def pptx(lap) -> bytes:
	from pptx import Presentation
	from pptx.chart.data import CategoryChartData
	from pptx.dml.color import RGBColor
	from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
	from pptx.enum.text import PP_ALIGN
	from pptx.util import Inches, Pt

	rgb = lambda c: RGBColor.from_string(c[1:])  # noqa: E731
	prs = Presentation()
	prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
	kaki = f"{lap['bpt']}{' · DATA CONTOH' if lap['data_contoh'] else ''}"

	def teks(slide, x, y, w, h, text, size, bold=False, warna="#1F272E"):
		tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
		tf.word_wrap = True
		for i, line in enumerate(text if isinstance(text, list) else [text]):
			p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
			p.text = line
			p.font.name, p.font.size, p.font.bold, p.font.color.rgb = "Arial", Pt(size), bold, rgb(warna)
		return tf

	jumlah = 1 + bool(lap["ringkasan"]) + len(lap["bagian"])

	def kotak(s, x, y, w, h, warna):
		k = s.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
		k.fill.solid()
		k.fill.fore_color.rgb = rgb(warna)
		k.line.fill.background()
		return k

	def slide(judul, ket=""):
		s = prs.slides.add_slide(prs.slide_layouts[6])
		kotak(s, 0, 0, 0.18, 7.5, BIRU)  # the brand edge, as on the cover
		teks(s, 0.6, 0.3, 12.1, 0.7, judul, 26, True, BIRU)
		kotak(s, 0.6, 1.0, 1.6, 0.06, MERAH)
		if ket:
			teks(s, 0.6, 1.1, 12.1, 0.4, ket, 11, warna=ABU)
		teks(s, 0.6, 7.0, 9, 0.35, kaki, 10, warna=ABU)
		no = teks(s, 10.7, 7.0, 2.0, 0.35, f"{len(prs.slides)} / {jumlah}", 10, warna=ABU)
		no.paragraphs[0].alignment = PP_ALIGN.RIGHT
		return s

	s = prs.slides.add_slide(prs.slide_layouts[6])
	kotak(s, 0, 0, 0.18, 7.5, BIRU)
	s.shapes.add_picture(io.BytesIO(_logo(0)), Inches(0.8), Inches(0.7), height=Inches(0.6))
	s.shapes.add_picture(io.BytesIO(_logo(1)), Inches(3.6), Inches(0.7), height=Inches(0.6))
	teks(s, 0.8, 2.0, 11.7, 0.4, "LAPORAN BPT", 13, warna=ABU)
	teks(s, 0.8, 2.4, 11.7, 1.4, lap["judul"], 38, True, BIRU)
	kotak(s, 0.8, 3.95, 1.6, 0.06, MERAH)
	for i, (k, v) in enumerate(info_sampul(lap)):
		teks(s, 0.8, 4.25 + i * 0.4, 1.6, 0.4, k, 14, warna=ABU)
		teks(s, 2.4, 4.25 + i * 0.4, 10, 0.4, v, 14, True)
	if lap["data_contoh"]:
		teks(s, 9.6, 6.6, 3, 0.5, "DATA CONTOH", 16, True, MERAH).paragraphs[0].alignment = PP_ALIGN.RIGHT

	if lap["ringkasan"]:
		baris = _polos(lap["ringkasan"])
		teks(slide("Ringkasan"), 0.8, 1.6, 11.7, 5.2, baris[:12] + (["…"] if len(baris) > 12 else []), 16)

	jenis = {"batang": XL_CHART_TYPE.COLUMN_CLUSTERED, "garis": XL_CHART_TYPE.LINE_MARKERS, "pai": XL_CHART_TYPE.PIE}
	for i, b in enumerate(lap["bagian"], 1):
		s = slide(f"{i}. {b['judul']}", b.get("keterangan", ""))
		if b["tampil"] in jenis:
			labels, series = _seri(b)
			data = CategoryChartData()
			# python-pptx writes chart data with XlsxWriter: "=..." / "{..." become formulas, URLs become links
			data.categories = ["'" + x if x[:1] in "={" or LINK.match(x) else x for x in labels]
			for nama, vals in series:
				data.add_series(nama, vals)
			chart = s.shapes.add_chart(jenis[b["tampil"]], Inches(0.8), Inches(1.6), Inches(11.7), Inches(5.2), data).chart
			chart.font.name, chart.font.size = "Arial", Pt(12)
			chart.has_legend = b["tampil"] == "pai" or len(series) > 1
			if chart.has_legend:  # BOTTOM: an explicit RIGHT leaves the chart blank in macOS Quick Look and Keynote previews
				chart.legend.position = XL_LEGEND_POSITION.BOTTOM
			plot = chart.plots[0]
			for i, ser in enumerate(plot.series):  # brand colours, set explicitly: some viewers ignore the defaults
				if b["tampil"] == "garis":
					ser.format.line.color.rgb = rgb(WARNA[i % len(WARNA)])
					ser.marker.format.fill.solid()
					ser.marker.format.fill.fore_color.rgb = rgb(WARNA[i % len(WARNA)])
				elif b["tampil"] == "batang":
					ser.format.fill.solid()
					ser.format.fill.fore_color.rgb = rgb(WARNA[i % len(WARNA)])
			if b["tampil"] == "pai":
				plot.vary_by_categories = True
				for i, titik in enumerate(plot.series[0].points):
					titik.format.fill.solid()
					titik.format.fill.fore_color.rgb = rgb(WARNA[i % len(WARNA)])
				plot.has_data_labels = True
				plot.data_labels.show_percentage, plot.data_labels.number_format = True, "0%"
				plot.data_labels.number_format_is_linked = False
		else:
			rows = b["baris"][:MAX_SLIDE_BARIS]
			tabel = s.shapes.add_table(len(rows) + 1, len(b["kolom"]), Inches(0.6), Inches(1.6), Inches(12.1), Inches(0.4)).table
			for j, k in enumerate(b["kolom"]):
				tabel.cell(0, j).text = k
			for i, r in enumerate(rows, 1):
				for j, v in enumerate(r):
					tabel.cell(i, j).text = sel(b, j, v)
			for cell in (tabel.cell(i, j) for i in range(len(rows) + 1) for j in range(len(b["kolom"]))):
				for p in cell.text_frame.paragraphs:
					p.font.name, p.font.size = "Arial", Pt(11 if len(b["kolom"]) <= 6 else 10)
			if b["jumlah"] > MAX_SLIDE_BARIS:
				teks(s, 0.6, 6.6, 12, 0.4, f"{angka(b['jumlah'] - MAX_SLIDE_BARIS)} baris lagi: lihat Excel untuk semua baris.", 11, warna=ABU)
	out = io.BytesIO()
	prs.save(out)
	return out.getvalue()
