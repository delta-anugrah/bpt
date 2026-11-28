---
paths:
  - "bpt/asisten.py"
  - "bpt/laporan.py"
  - "bpt/suara.py"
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
tap counts (not a ⌥ combination, a click or a hold over 1 s). Not Fn: browsers never see it (macOS keeps it). The chat opens only for something to read: a report, a table or chart, or an error (Jesse 2026-10-22). A camera or map move, a screen opened and a plain answer keep it closed: the answer is spoken (in an ElevenLabs voice when the site has the key, else the browser's; Spoken answers, below) and the pill shows it for a few seconds.
"download excel / pdf / ppt" (Abel 2026-11-09), spoken or typed, downloads the report (`mintaUnduh` in the bundle: a
download word "download"/"unduh"/"donlot" plus Excel, PDF or PPT/PowerPoint, several at once). Said alone (only filler
words around it: `UNDUH_SISA`) it clicks the last report's own buttons in the chat, with no `tanya` call and nothing in
the history; no report in the chat (or after Percakapan baru) answers "Belum ada laporan di chat ini. …". Inside a
question ("buat laporan … terus download excel") the question goes to the server with `unduh` ("xlsx,pdf") and the file
follows once the report is shown. Spoken, the download waits until the voice has said so and finished (Abel
2026-11-09: the user should hear it first; `bicara` returns a promise that ends with the voice, a mute, a close or a new
question, at most `BICARA_MAKS` 90 s): alone, the panel gets a token for the fixed line "Mengunduh laporan sebagai …"
(`suara.ucapan_unduh`: formats from `suara.format_unduh`'s allow-list, text from `teks_unduh`, `izinkan`'s cap, roles
and the copy as `ucap`), fetched with `fetch` so a refusal stays silent; inside a report question the spoken summary's
closing is that line instead of `PENUTUP_LAPORAN`; the line is "Mengunduh laporan sebagai PDF. Rinciannya ada di layar dan di file PDF yang diunduh." (Abel 2026-11-09), the same in the chat. Typed, it downloads at once.
`asistentest.mjs` replays all of it.
Voice input: Chrome, or Safari with Siri or Dictation on (Safari sends no "end" after an error, and may never mark a result
final; the panel handles both). Firefox has none yet.
- `bpt/asisten.py` holds the tools, the tool loop (`tanya`, POST) and `_check`. `tanya` and `unduh` call `_penanya`:
  `PERAN` and a BPT role (`peran.PERAN_BPT`), so Pertamina, Pertamina MOR, or Paket Max beside Pemilik BPT or BPT User.
  An SPBE-only owner or operator on Max is refused, and the panel mounts for the same users (Jesse 2026-10-30).
  The context message names the BPTs the asker may see (name first, then the code: the model reused whatever came
  first in every filter; plus its gudang for whoever reads Warehouse) and the doctypes and reports with the names the
  BPT sidebar gives them (`_label_id`: DO, Stasiun, Buku Stok, minus the English in brackets; else the `id`
  translation), which the answers must use, and the latest day with retests (`dasbor.hari_akhir`, the unswitched read under the whitelisted `hari_terakhir`). `ringkasan_bpt`
  without a plant summarises each BPT, ranked by cylinders processed, pass rate to 2 decimals (rounded to 1, three BPTs
  looked tied); `kendali_twin` takes an optional `bpt`, which makes BPT Live switch to that BPT, and refuses an SPBE
  ("bukan BPT": Pertamina reads its Plant Floor, but it has no BPT Live). `asisten._check` replays that refusal, and the
  sample SPBE operator's refusal by `_penanya` and `unduh`.
  `public/js/asisten.bundle.js` holds the panel, loaded through `app_include_js`; the chat panel is at most 480 x 760
  px, narrower on a small screen (Samuel via Abel 2026-11-09).
- While an answer is on its way the panel lists the steps so far (Samuel via Abel 2026-11-09: people didn't know what it
  was doing): "Memahami pertanyaan…" first, then each tool's `_langkah` text sent over realtime (`bpt_asisten`, this
  `request_id` only), plus "Menulis ringkasan laporan…" after `buat_laporan` and, for a spoken answer with a voice token, the panel's own last step "Menyiapkan suara…" (`siapkanSuara`); done steps ticked, the current one
  pulsing with the seconds since the question (the clock runs even when realtime is down). The pill shows the current
  step when the chat is closed. Each answer's log line has `detik`, its time on the server.
- Filter values (`_sah`, shared by `cari_data`, `buat_laporan` and `buka_halaman`): a Link or `name` value must be a
  record the asker reads (`_nama_sah`: `get_list` as the asker plus `peran.boleh`, exact spelling back; a BPT also by
  its code), a Select value one of its options. Otherwise the query matched nothing, or Desk dropped the filter,
  without a word. `owner`/`modified_by` count as Links to User, so they are refused (operators are never named);
  `buka_dokumen` leaves out the same keys (and Links outside `allowed()`), in child rows too. A date alone as the end
  of a Datetime range (`<=`, `>`, a report's `to_*`) becomes 23:59:59 (`_sampai`): Frappe and ERPNext read it as
  midnight and left that day out. Time values must be HH:MM(:SS).
- Off on the on-prem copy (mode salinan): `asisten.aktif()`, `_wajib_aktif()` first in `tanya`, `unduh`, `suara.ucap` and `suara.ucapan_unduh`, and `asisten.bundle.js` mounts only when `frappe.boot.bpt_asisten` is truthy. No data reaches the Anthropic API or ElevenLabs from a copy (T17).
- It must never be able to write. Four locks keep it that way: it only has read tools, it reads as the asking user
  (`get_list`, `get_doc` + `check_permission`; two deliberate exceptions read through a BPT the asker may read:
  `ringkasan_bpt` via `api.snapshot`, and `kendali_twin`'s station count and name, never an SPBE's), a module allow-list (BPT,
  Manufacturing, Stock) also covers dotted fields, and each tool runs in `read_only()` (MariaDB `START TRANSACTION READ ONLY`). Keep all four.
- Setelan Akses (`bpt/akses.py`, Abel 2026-11-24): the Asisten needs the `asisten` feature (`_penanya`, `tanya`; boot `bpt_asisten`
  is false without it), its voice needs `suara` (`tanya` answers `suara: ""` with it off; `suara.ucap` and `ucapan_unduh` call
  `akses.wajib("suara")`), and `unduh` needs `asisten` and `unduh` (`peran.METODE_FITUR` holds the tuple, and `asisten.unduh` calls
  `akses.wajib("unduh")` itself: a download is a download from here too). `laporan_boleh` drops a report that sits in
  `akses.LAPORAN_FITUR` (Stock Ledger and Stock Projected Qty need `stok`, Downtime Analysis `stasiun`, Rekap Harian `rekap`, Status
  Stasiun `status_stasiun`) unless one of its features is on for the asker; reports not in the table are unchanged. `.claude/rules/peran.md`, Setelan Akses.
- Never pass model input to Frappe as a field expression or a function dict: the dict path injects SQL
  (`frappe/database/query.py`, EXTRACT). Aggregates come from an enum.
- The key lives in site config, set by the site's owner (never pasted into a chat): Developer > Kunci API (`bpt/kunci_api.py`), or as fallback `bench --site bpt.localhost set-config anthropic_api_key …` on the bench, `make api-key` on the local Docker stack. Questions
  and the rows it reads go to Anthropic. Calls are logged to the `bpt.asisten` log file. The model is Claude Haiku
  5.5 (`MODEL`), Jesse's choice. Users only ever see a generic error; the log holds the real cause.
- Spoken answers (`bpt/suara.py`, Samuel via Abel 2026-11-08: a male voice; the browser's Indonesian voice is female
  in Chrome and on macOS): ElevenLabs' premade voice Charlie (`SUARA`) on `MODEL` `eleven_v4` (`language_code` "id"
  only for the models in `BAHASA`). A free ElevenLabs account may use only premade voices through the API (a library
  voice answers 402 `paid_plan_required`, and the answer stays silent with "Suara tidak tersedia saat ini."); Flash v2.5 and Multilingual v2 sounded bad with
  Charlie (Abel 2026-11-08, for the demo). The Indonesian library voice Bian (`BIAN`) is far more natural: on a paid
  plan set `elevenlabs_voice_id` to it (Developer > Kunci API). The free plan is for personal use only. With site config `elevenlabs_api_key` set (Developer > Kunci API or `make api-key`; a key allowed Text to
  Speech only, with a credit limit), `tanya` returns `suara`, a one-time token from `suara.izinkan(ucapan)` (only when the panel sends `bicara` 1: a spoken question; a typed one gets no summary and no token, only the plain start of the answer, at most 300 characters, in `ucapan` for the pill), kept in
  Redis as plain JSON for that user 300 s (`UMUR`); at most `BATAS_JAM` (60) tokens per user per hour, then `suara`
  is "" (a prompt can make the spoken text nearly free-form). The panel POSTs it to `bpt.suara.ucap` (roles
  `PERAN`, off on the copy), which takes the token with one GETDEL (two racing requests make one call) and speaks the
  cached text, never text from the browser, and streams the MP3 (ElevenLabs' `/stream` endpoint, `stream=True`, a
  werkzeug Response with `X-Accel-Buffering: no` so nginx doesn't hold it; the body runs after Frappe closed the
  request, so it uses only its logger object and logs the bytes sent, or the error midway). The key's local is `api_key` and every exception
  around the call is caught, so no error snapshot prints it (leak hunt 2026-11-08). A second token source is
  `bpt.suara.ucapan_unduh(format)`, for a spoken "download excel" with no `tanya` call: fixed text only (`teks_unduh`,
  formats from `format_unduh`), same roles, copy refusal and `BATAS_JAM`; any other `format` is refused ("Format harus
  xlsx, pdf atau pptx."; past the cap it answers "" with a key, None without). Never the browser's female voice once
  the site has a key (Abel 2026-11-09): a token "" (the cap) or any failure (417, no credits, ElevenLabs down, nothing
  within `SIAP_MAKS`, autoplay refused) leaves the answer silent, with "Suara tidak tersedia saat ini." under it
  (`tanpaSuara`); only a site without the key (no `suara` at all) speaks with the browser's voice. The text and the voice
  come together (Abel 2026-11-09: the voice started ~5 s after the text): the panel loads the stream into a MediaSource
  (`siapkanSuara`) and shows the answer and starts the voice once `CADANGAN` (10 s, Abel 2026-11-09) is buffered, or
  once a shorter one is whole, while the rest keeps loading (ElevenLabs makes audio ~3x faster than it plays: a 410-character
  answer whose whole file took 12 s now starts after ~5 s, with 10.3 s buffered); a stall plays what came after
  `SIAP_MAKS` 20 s, nothing came: no voice. Without MediaSource for MP3 it waits for the whole file. The step
  "Menyiapkan suara…" shows meanwhile; mute meanwhile plays nothing. A typed question asking for a spoken answer (`MINTA_SUARA`: "pakai/pake/pakek/dengan/lewat/via suara", "bacakan", "suarakan") counts as spoken (`bicara` 1). Optional `elevenlabs_voice_id` (a plain
  id only: it goes into the URL) and `elevenlabs_model`. Errors go to the `bpt.asisten` log (status and 300 characters
  of the body, never the key). The spoken text (`ucapan`, at most 450 characters, about 20-30 s spoken, Abel 2026-11-09; `UCAPAN_MAKS` = `suara.MAKS_TEKS`) goes to ElevenLabs, a second third
  party. It covers the whole answer, kept short (Samuel via Abel 2026-11-09: ElevenLabs bills per character): `_ucapan` turns
  the answer into plain speech (paragraphs and bullets; no tables, code, link targets or markdown marks), and when that is
  longer than `UCAPAN_MAKS`, or the answer made a report, `_ringkas_ucapan` asks Claude (`MODEL`, no tools, thinking off:
  with report data it once thought through every token and wrote nothing; prompt `RINGKAS`: at most 5 sentences, the
  tables' and charts' key numbers, BPT names) for a summary of the answer plus each report section's first 10 rows (the
  tables and charts the answer doesn't repeat), cut after the last whole sentence that fits; a report's summary leaves room for `PENUTUP_LAPORAN` ("Laporan ini bisa diunduh sebagai Excel, PDF, dan PowerPoint. Rinciannya ada di layar.", added by the server, Abel 2026-11-09; `_ringkas_ucapan`'s `penutup` replaces it with "Mengunduh laporan sebagai <format>. Rinciannya ada di layar dan di file <format> yang diunduh." when `tanya` got `unduh`); a failed call falls back to the start
  of the plain text. Its tokens join the answer's `usage`; the `tanya` log line's `ucapan` is the characters sent to be
  spoken (0 for a typed question). Checks: `bpt.suara._check` (the voice token, `ucapan_unduh`'s fixed text, allow-list, role and copy refusals, and the ElevenLabs call (streamed: headers, the bytes, a stream cut midway, the empty token past the cap); fakes `requests.post`: no call, no credits) and `bpt.asisten._check` (`_ucapan` and `_ringkas_ucapan`, its `penutup` variant included, with a fake Claude client: no API call, an unexpected error falls back too).
- Reports: the `buat_laporan` tool, `isi()` and the `unduh` endpoint in `asisten.py`; the renderers are in
  `bpt/laporan.py` (Excel via openpyxl, PDF via WeasyPrint, PowerPoint via python-pptx, SVG charts for the chat and
  the PDF).
  - Claude only describes the sections; the server runs each query, so every number in a file comes from the
    database. Claude's answer becomes the summary.
  - Speed (Abel 2026-11-09): `SYSTEM` makes `buat_laporan` the first tool of a report, never `ringkasan_bpt` or
    `cari_data` to fetch the figures first; its result carries every section's figures for the summary, and the context
    message names the latest day with retests (`dasbor.hari_akhir`). Four real report questions, three runs: tool
    rounds 4/3/2/2 → mostly 1, about 9.4 s → 6.8 s, every section equal to SQL. A summary from `ringkasan_bpt` had
    given other afkir counts than the report.
  - Files are built in memory and downloaded; nothing is saved. `unduh` re-checks the spec, which comes back from
    the browser.
  - Template (Samuel via Abel 2026-11-09: clean, professional, every fact on the page): a cover with the facts
    (`laporan.info_sampul`: Cakupan, Periode, Dibuat, Oleh, Isi) and the list of sections; numbered sections, each with
    `keterangan` under its title ("Sumber: Retest Tabung · BPT: … · Tanggal: …", `asisten._keterangan`, from the
    validated filters through `_baca_daftar`'s wording, control characters stripped: one broke the xlsx/pptx write), also in the chat preview, the slide and the Excel "Isi
    laporan" table; the PDF has a running header and zebra tables. The cover's Cakupan is the one BPT every section
    filters by, else the BPTs the reader sees; Periode the one `tanggal` between every section shares, else none
    (`_sama`). Logos are scaled once to print size (`laporan._logo`): files went from ~250 KB to ~100 KB.
  - The chat preview (`laporan.pratinjau`) carries every section with all its rows (at most `MAX_ROWS`, 200; ~180 KB
    for 8x200). The panel shows a chart alone and a table's first 10 rows ("10 dari N baris · klik tabel untuk melihat
    semua"); a click or Enter on the chart or table opens the section large (`#lebar`, `perbesar`), chart plus its
    table with every row; Esc, the X or a click outside closes it (Abel 2026-11-09: "+N baris lagi" confused users).
  - The cover's facts (`laporan.info_sampul`) and DATA CONTOH are filled by the server, never by Claude. Excel strings are forced to `data_type "s"`, and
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
    report permission); their filters (`filter_laporan`) are read from the report script by regex (keep plain filter objects, `fieldname`
    first, as Rekap Harian and Status Stasiun do), minus Links to doctypes the
    asker can't read or that are blocked (blokir hides those); the context message lists both. Link and
    MultiSelectList values go through `_nama_sah` (another BPT's gudang made `peran._filter_laporan` answer 403 in a
    dialog), Select values must be options;
  - a record must come back from `frappe.get_list` as the asker (its exact name) and pass `peran.boleh`;
  - the result names the screen by its sidebar name (`layar`) and the filters it will show in words (`_baca_daftar`,
    `_baca_laporan`: "Tanggal 12–18 Okt 2026", "Status dokumen: Dikirim"; the raw values were read aloud as
    "2026-10-12 00:00:00" and "docstatus = 1"); with none it says the screen keeps its own (a report's defaults, a
    list's last-used filters), so the answer never claims "tanpa filter". Desk saves a list's filters in the user's
    list settings when it shows them, as for any Desk link with route options.
