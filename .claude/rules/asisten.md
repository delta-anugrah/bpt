---
paths:
  - "bpt/asisten.py"
  - "bpt/laporan.py"
  - "bpt/public/js/asisten.bundle.js"
  - "tools/asisten_desk.mjs"
  - "tools/asistentest.*"
---

# Asisten BPT (`bpt/asisten.py`, `bpt/laporan.py`, `public/js/asisten.bundle.js`)

A read-only Claude assistant (chat + voice, Indonesian), behind a floating button on every Desk page.
It answers only about BPT (records, process, retesting, the Panduan) and declines anything else in one sentence
(`SYSTEM`, Jesse 2026-10-22).
A tap of the right Option key (right Alt elsewhere; "ketuk ⌥ kanan") asks by voice with the chat closed (a pill beside the
button shows what's heard); a second tap, or about 2 s of silence (`HENING`), sends it (Jesse 2026-10-22). Only a lone
tap counts (not a ⌥ combination, a click or a hold over 1 s). Not Fn: browsers never see it (macOS keeps it). The chat opens only for something to read: a report, a table or chart, or an error (Jesse 2026-10-22). A camera or map move, a screen opened and a plain answer keep it closed: the answer is spoken and the pill shows it for a few seconds.
Voice input: Chrome, or Safari with Siri or Dictation on (Safari sends no "end" after an error, and may never mark a result
final; the panel handles both). Firefox has none yet.
- `bpt/asisten.py` holds the tools, the tool loop (`tanya`, POST) and `_check`. `tanya` and `unduh` call `_penanya`:
  `PERAN` and a BPT role (`peran.PERAN_BPT`), so Pertamina, Pertamina MOR, or Paket Max beside Pemilik BPT or BPT User.
  An SPBE-only owner or operator on Max is refused, and the panel mounts for the same users (Jesse 2026-10-30).
  The context message names the BPTs the asker may see (name first, then the code: the model reused whatever came
  first in every filter; plus its gudang for whoever reads Warehouse) and the doctypes and reports with the names the
  BPT sidebar gives them (`_label_id`: DO, Stasiun, Buku Stok, minus the English in brackets; else the `id`
  translation), which the answers must use. `ringkasan_bpt` without a plant summarises each BPT, ranked by cylinders processed, pass rate to
  2 decimals (rounded to 1, three BPTs looked tied); `kendali_twin` takes an optional `bpt`, which makes BPT Live
  switch to that BPT, and refuses an SPBE ("bukan BPT": Pertamina reads its Plant Floor, but it has no BPT Live).
  `asisten._check` replays that refusal, and the sample SPBE operator's refusal by `_penanya` and `unduh`. `public/js/asisten.bundle.js` holds the panel, loaded through `app_include_js`.
- Filter values (`_sah`, shared by `cari_data`, `buat_laporan` and `buka_halaman`): a Link or `name` value must be a
  record the asker reads (`_nama_sah`: `get_list` as the asker plus `peran.boleh`, exact spelling back; a BPT also by
  its code), a Select value one of its options. Otherwise the query matched nothing, or Desk dropped the filter,
  without a word. `owner`/`modified_by` count as Links to User, so they are refused (operators are never named);
  `buka_dokumen` leaves out the same keys (and Links outside `allowed()`), in child rows too. A date alone as the end
  of a Datetime range (`<=`, `>`, a report's `to_*`) becomes 23:59:59 (`_sampai`): Frappe and ERPNext read it as
  midnight and left that day out. Time values must be HH:MM(:SS).
- It must never be able to write. Four locks keep it that way: it only has read tools, it reads as the asking user
  (`get_list`, `get_doc` + `check_permission`; two deliberate exceptions read through a BPT the asker may read:
  `ringkasan_bpt` via `api.twin_snapshot`, and `kendali_twin`'s station count and name, never an SPBE's), a module allow-list (BPT,
  Manufacturing, Stock) also covers dotted fields, and each tool runs in `read_only()` (MariaDB `START TRANSACTION READ ONLY`). Keep all four.
- Never pass model input to Frappe as a field expression or a function dict: the dict path injects SQL
  (`frappe/database/query.py`, EXTRACT). Aggregates come from an enum.
- The key lives in site config, set by the site's owner (never pasted into a chat): `bench --site bpt.localhost set-config anthropic_api_key …`. Questions
  and the rows it reads go to Anthropic. Calls are logged to the `bpt.asisten` log file. The model is Claude Haiku
  5.5 (`MODEL`), Jesse's choice. Users only ever see a generic error; the log holds the real cause.
- Reports: the `buat_laporan` tool, `isi()` and the `unduh` endpoint in `asisten.py`; the renderers are in
  `bpt/laporan.py` (Excel via openpyxl, PDF via WeasyPrint, PowerPoint via python-pptx, SVG charts for the chat and
  the PDF).
  - Claude only describes the sections; the server runs each query, so every number in a file comes from the
    database. Claude's answer becomes the summary.
  - Files are built in memory and downloaded; nothing is saved. `unduh` re-checks the spec, which comes back from
    the browser.
  - The cover (who, when, DATA CONTOH) is filled by the server. Excel strings are forced to `data_type "s"`, and
    PowerPoint chart categories starting with `=` or `{` get a `'`, so no formula runs. WeasyPrint only fetches
    `data:` URLs.
- Camera: the `kendali_twin` tool (station 1–N, N = the BPT's Workstations; zoom in or out, home, top view) writes
  nothing; for a station it returns the Workstation's name, read through its BPT (Pertamina reads no Workstation), which
  the model must use (it used to name stations from memory). Without `bpt` that is the BPT open in BPT Live, where the
  move runs: the panel sends it with the question (`tanya`'s `terbuka`, `bpt.live.twin.terbuka()`, kept only when it is
  one of the asker's BPTs), else the asker's first. It hands up to 5 moves to the panel, which opens BPT Live if needed and calls
  `bpt.live.twin.perintah()` once per move. Map moves, only for someone who sees 2+ BPTs (one BPT: a refusal that
  says there is no map): `peta` (the map's home level) and `mor` with `mor` n, a MOR with a BPT the asker may read.
- Screens: `buka_halaman` opens one Desk screen after the answer, `jenis` `daftar` (a list with cari_data-style
  filters), `laporan` (a query/script report with filter values) or `dokumen` (one record's form). It writes nothing:
  `tanya` returns `buka` = `{route, route_options}` and the panel sets `frappe.route_options`, then `frappe.set_route`.
  One destination per answer: it and `kendali_twin` refuse each other. Every check runs as the asker and fails closed:
  - a doctype must be in `allowed()`, readable (`peran.boleh`), not on an inactive domain and not a route
    blokir.bundle.js would show "not found" for (`_diblok`, from blokir's own lists: `blokir._sasaran`, `_kecil`);
  - list filters go through `_filter`/`_cek` (no Link hops, no field expressions), the field's permlevel, and the
    conditions Desk's list filter allows per fieldtype (`OP_TOLAK`, copied from Frappe's `invalid_condition_map`);
    no standard field on a child table and `docstatus` only on a submittable doctype, and only 0, 1 or 2 (Desk's filter
    offers neither); a `like` value is text (a number on a Link field crashed the words);
    no text starting with `[` (Desk JSON-parses it: a report crashed and left `frappe.route_options` for the next list);
  - Desk's list filter stringifies a number and reads it in the site's format (`#.###,##`: 4.95 became 495), so
    decimals go as text in that format (`_desimal`); dates as YYYY-MM-DD; a Datetime report filter gets a full
    `YYYY-MM-DD HH:MM:SS` (a date alone sent Desk's Datetime control into a stack overflow);
  - reports: `laporan_boleh()` (module allow-list, not disabled or blocked, `is_permitted`, doctype readable with
    report permission); their filters (`filter_laporan`) are read from the report script, minus Links to doctypes the
    asker can't read or that are blocked (blokir hides those); the context message lists both. Link and
    MultiSelectList values go through `_nama_sah` (another BPT's gudang made `peran._filter_laporan` answer 403 in a
    dialog), Select values must be options;
  - a record must come back from `frappe.get_list` as the asker (its exact name) and pass `peran.boleh`;
  - the result names the screen by its sidebar name (`layar`) and the filters it will show in words (`_baca_daftar`,
    `_baca_laporan`: "Tanggal 12–18 Okt 2026", "Status dokumen: Dikirim"; the raw values were read aloud as
    "2026-10-12 00:00:00" and "docstatus = 1"); with none it says the screen keeps its own (a report's defaults, a
    list's last-used filters), so the answer never claims "tanpa filter". Desk saves a list's filters in the user's
    list settings when it shows them, as for any Desk link with route options.
