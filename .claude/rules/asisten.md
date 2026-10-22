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
Alt+J (Option+J on a Mac, labelled "⌥+J" like Desk's shortcut list) asks by voice with the chat closed (a pill beside the button shows what's heard); the chat opens with the answer.
Voice input: Chrome, or Safari with Siri or Dictation on (Safari sends no "end" after an error, and may never mark a result
final; the panel handles both). Firefox has none yet.

- `bpt/asisten.py` holds the tools, the tool loop (`tanya`, POST, BPT User, Pemilik BPT, Pertamina or Pertamina MOR) and `_check`.
  The context message names the BPTs the asker may see; `ringkasan_bpt` without a plant summarises each of them,
  and `kendali_twin` takes an optional `bpt`, which makes BPT Live switch to that BPT. `public/js/asisten.bundle.js`
  holds the panel, loaded through `app_include_js`.
- It must never be able to write. Four locks keep it that way: it only has read tools, it reads as the asking user
  (`get_list`, `get_doc` + `check_permission`), a module allow-list (BPT, Manufacturing, Stock) also covers
  dotted fields, and each tool runs in `read_only()` (MariaDB `START TRANSACTION READ ONLY`). Keep all four.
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
  nothing; for a station it returns the Workstation's name, read as the asker, which the model must use (it used to
  name stations from memory). It hands up to 5 moves to the panel, which opens BPT Live if needed and calls
  `bpt.live.twin.perintah()` once per move.
