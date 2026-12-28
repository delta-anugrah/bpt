---
paths:
  - "bpt/cetak.py"
  - "bpt/templates/**"
  - "bpt/setup.py"
  - "bpt/unduh.py"
  - "bpt/laporan_layar.py"
  - "bpt/public/js/unduh.bundle.js"
  - "bpt/public/js/delivery_note.js"
---

# PDFs and the Surat Jalan (`bpt/cetak.py`, `setup._cetak`)

- Every PDF goes through WeasyPrint, `bpt/cetak.py` (overrides of `download_pdf`, `download_multi_pdf`, its
  `_async` "Background Print", `report_to_pdf` and `is_wkhtmltopdf_valid`). wkhtmltopdf isn't installed, and
  Frappe's Chrome generator shares one browser in the web process: a dead request left every later PDF an empty
  reply (sweep 2026-10-21), bulk print crashed on the merge, and each job left a Chrome running. It renders
  Frappe's own print HTML and reads only data: URIs and this site's /assets and public /files, from disk (a
  report's HTML comes from the browser). Background Print is built in the request and its link comes back in a
  dialog (the realtime notice needs socket.io). Self-check: `bench --site bpt.localhost execute bpt.cetak._check`.
- Downloads follow Setelan Akses `unduh` (`bpt/akses.py`, Abel 2026-11-24): `cetak.pdf`, `_banyak` and `laporan` start with
  `akses.wajib("unduh")`, and `peran.METODE_FITUR` refuses a report's and a list's Excel export (`query_report.export_query`,
  `reportview.export_query`) the same way. Every owner, operator, SPBE and Pertamina role has it by default (`akses.BAWAAN`). A screen's report (`unduh.buat`, `bpt/unduh.py`) does both; its PDF is WeasyPrint
  through `laporan.pdf` (at most 3,000 detail cells and 200,000 characters, one at a time per site: its memory follows the cells).
  More than 5,000 records or a period over 366 days is refused (visits, Rekap Harian).
- The screens' reports (`bpt/laporan_layar.py`, Abel 2026-12-24: the table alone was too thin to hand in): the server reads the rows, never the
  browser's table, behind the screen's own switch (`akses.wajib`) and scope. `lap`'s optional keys (`kop`, `kpi`, `poin`, `catatan`, `ttd`; per
  section `total`, `grafik_maks`, `grafik_saja`, `maks_pdf`, `desimal`) are in `laporan.py`'s docstring; the Asisten's reports set none of them and
  keep their cover. A summary sentence is computed from the rows, never written by hand or by a model.
- A DO prints as "Surat Jalan BPT" (`bpt/templates/surat_jalan.html`, installed by `setup._cetak`, the DO's
  default format): its cylinders 90 to a page in blocks (72 under the header), because WeasyPrint re-lays out a
  table it splits across pages (one 1,100-row table took a minute; now ~14 pages in seconds); every page's top
  margin reads "<DO> · Halaman n dari N". ERPNext's money columns are print_hide, report_hide and off the list
  (`setup.CETAK_SEMBUNYI`), its DN formats and sample letterheads (they print `doc.company`) disabled, no Report
  pre-fills a letterhead ("Gadgets International"), the print
  font Inter (Frappe's "Default" stack has a stray quote). Print Settings' repeat header/footer is off.
