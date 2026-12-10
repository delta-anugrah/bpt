---
paths:
  - "bpt/baca_manual.py"
  - "bpt/kamera.py"
  - "bpt/bpt/doctype/baca_kamera/**"
  - "bpt/bpt/doctype/setelan_kamera/**"
  - "tools/kamera_jembatan.py"
  - "bpt/uji_model.py"
  - "bpt/bpt/page/uji_model/**"
---

# Station 12's camera and its second reader (`bpt/kamera.py`, `bpt/baca_manual.py`)

`kamera.py` stores nexio-pro-vision's read (NRP, production date) and panorama on a Retest Tabung (CLAUDE.md, App
map). `baca_manual.py` (Abel 2026-11-17/18, spec `docs/superpowers/specs/2026-11-17-baca-manual-kamera-design.md`)
settles the doubtful ones. Pertamina sees a camera result like any other; who read it is internal.

## Flow

- `kamera.terima` → `_terima(cadangan=True)`. A read is doubtful (`baca_manual.ragu`) when NG, no confidence,
  confidence below `bpt_kamera_yakin_min` (90), the NRP doesn't normalise to 3-3-6, or the production date isn't a
  month 01-12 and a year 1990 to this year (`normal_nrp`, `normal_prod`: stored as `PROD MM-YYYY`). A doubtful read is
  held: photo stored, `kamera_status`/`kamera_no_seri`/`kamera_produksi` blank, a Baca Kamera row (Menunggu), job
  `baca` after the commit; `terima` answers `{"ditahan": 1, "cocok": 0}`.
- Never held: `isi_contoh` (`_terima(cadangan=False)`), Retest Demo's borrowed photos (`pinjam_foto`; `contoh_foto`
  skips a held read, blank status). Real reads for spot checks and the recap: `kamera.asli()`, the demo path's
  (`kamera.ASLI`) and, since 2026-12-03, a PC BPT's (`ASLI_PC`: `foto_kamera` named `foto-RTB-…` by `kamera.unggah`).
- `isi_contoh` ends with `_buang_contoh_lama` (v0.0.73, Abel 2026-12-09): every retest showing an old sample's photo
  (`contoh-*` not in `CONTOH`, and its borrowed copies) borrows a current one, round robin; the old JPEGs are removed
  from disk in `frappe.db.after_commit`, so a rolled-back run keeps them. It commits every `BATCH_GANTI` (500)
  retests, newest first (the old sample rows last, so a cut run's rerun still finds every old photo): the demo's
  thousands of borrowers passed Frappe's 200,000-writes guard in one transaction (2026-12-10). Only `contoh-*` photos: a real bridge read
  (`ASLI`) or a Simulasi copy is never touched. v0.0.86 (Abel 2026-12-10) dropped the misread p03, p06 and p09 the
  same way: every NG sample now reads nothing (no NRP, no PROD; `baca_manual._check` asserts 5), so the demo has no
  "salah baca" sample.
- The real path (jalur retest, Abel 2026-12-01; contract `docs/superpowers/specs/2026-12-02-kontrak-retest-v1.md`): a
  PC BPT sends the first camera's read (`kamera_status`, `kamera_no_seri`, `kamera_produksi`, `kamera_yakin`) and the
  last camera's match (`kamera_cocok`, kept as sent) inside its retest through `retest.kirim`, announcing its photos
  (`foto: [{stasiun, sha256}]`, `Retest Tabung.foto_sidik`), then posts each photo to `kamera.unggah` (multipart, WebP
  lossless `VP8L`, at most 10 MB and 40 Mpx, SHA-256 equal to the announced one, stored as sent as a private File
  `foto-<RTB>-stNN-<hex>.webp`; a daily budget per BPT `bpt_kamera_foto_harian` 8000). Second reader on this path
  (Abel 2026-12-03, no wire change): the photo of the BPT's first station (`retest.tata_pc(...)[0]`, the camera that
  reads) is stored with `attached_to_field` `foto_kamera` (else Frappe's attach handling adds a second File row) and
  `kamera._foto_baca` makes it the retest's `foto_kamera` (BPT Live's camera card, the reader's panorama); a doubtful
  read (`ragu`, with `aktif`) is held then, as `terima` holds one: camera fields blank, a Baca Kamera row, job `baca`.
  The hold starts when that photo arrives, so the deadline counts from then; a retest whose first photo never comes
  keeps its read as sent. The PC picks its own read, so a BPT holds at most `bpt_kamera_tahan_harian` (`TAHAN_HARIAN`
  400) a day, counted from today's Baca Kamera rows; past it, or with a malformed value, the read stays as sent (audit
  `unggah:tahan-batas`; leak hunt 2026-12-03: one stolen PC would otherwise spend the site-wide Claude cap and flood
  the group for every BPT). In a savepoint: a failure keeps the photo and the read (audit `unggah:galat-baca`, class
  name only, Frappe's messages cleared so no throw text reaches the PC), never a refused upload. A PC retest (`foto_sidik` set) keeps its own `kamera_cocok` (the last camera's
  session match) while the read is held and settled (`_pasang` sets `flags.bpt_cocok_tetap`). The panorama page
  serves a WebP as `image/webp`; `tumpuk` sends Claude and Telegram a JPEG either way. Spot checks (`acak`) and the
  daily recap count PC reads too (`kamera.asli()`). Detail: `.claude/rules/replikasi.md`, PC accounts
  and the retest core.
- Job `baca`: the chosen model (`bpt_kamera_model`, default `claude-sonnet-5-5`; a bare Claude id goes through the
  Anthropic SDK with `bpt_kamera_kunci`, a key separate from the Asisten's, 20 s timeout; a `vendor/model` id through
  OpenRouter, `_openrouter`, key `bpt_openrouter_kunci`, 60 s `WAKTU_OR`, Abel 2026-11-19; `bpt_kamera_batas_harian`
  calls a day whichever model, default 2000, 0 = off, counted from the rows) reads the panorama cut into 4 overlapping
  strips (`tumpuk`). Each call's cost goes to Baca Kamera `biaya_usd` (Claude by `HARGA`: sonnet-5-5 2/10, opus-5-5
  4/20, haiku-5-5 0.10/0.50 USD per 1M in/out; OpenRouter by the answer's `usage.cost`). Both fields pass the format
  with no `?`: settled ("Dibaca Claude"). Anything else (no key for the chosen model's provider, the cap, an error, bad
  JSON, a `?`): `kirim` to Telegram. Never raises.
- `kirim`: the stacked image to the group with a short caption (Abel 2026-11-18: the BPT, `jawab sebelum HH:MM:SS`,
  the reads labelled **Pro Vision** and Claude, never "nexio", the answer's shape, a 24 h panorama link) and
  buttons: **Jawab** (`_minta`: a prompt naming the row with `force_reply` opens the reply box for whoever tapped;
  a reply to it counts only when the replied message is the bot's own, `_baris_minta`; one prompt per row: a second
  tap deletes the first, `pesan_minta`; `_umumkan` deletes the prompt and the reminder once the row settles), **Pro Vision benar** only when Pro Vision's read passes the format, **Tidak terbaca**. A plain message
  is invisible to the bot (privacy mode). The team taps, or replies
  `106-002-170315 10-2017` (`urai`; dashes, spaces and the labels `NRP`/`PROD` optional; `-` for an unreadable part: NG, keeping what was read; a reply that
  doesn't parse gets what is wrong, `_salah_format`: "NRP harus 12 angka, yang terketik N", a bad month or year, or
  the general format line). First answer wins
  (`selesai` locks the row `for_update`); the caption is edited after.
- Cron `tutup` (every minute) only enqueues job `jaga` (job id and cache lock `KUNCI_JAGA`: one at a time), which
  runs `putaran` every `INGAT_DETIK` (10 s) for `JAGA_DETIK` (55 s), leaving as soon as no read is held. Abel 2026-11-18: the deadline is
  `bpt_kamera_batas_menit` (default 1) after the photo reached the group (`waktu_kirim`; a row never sent: creation +
  BATAS + 2 min, `_tenggat`); until then each tick sends a reminder replying to the photo ("⏰ N detik lagi",
  `_ingatkan`; the previous one deleted, its id in `pesan_ingat`, so phones ring every 10 s but the group holds one;
  it reads the row again before and after sending, since an answer can land mid-send and `_umumkan` deletes only the
  reminder it saw: demo 2026-11-19 left "11 detik lagi" in the group 4 s after the answer).
  Past it: nexio's read with NG ("Lewat Batas"), the caption keeps **Jawab (telat)**, and a late answer still fixes
  the record (`selesai(boleh=("Lewat Batas",))`, then "Dibaca Tim"). The cylinder stays on the line: the NRP is
  identity, not a pass/fail. `dengar` ticks `putaran` the same way on a laptop.
- Spot checks: until `bpt_kamera_awasi_sampai` (a date) every Claude-settled read is also sent with **Benar** /
  **Salah**; cron `acak` (hourly) sends about `bpt_kamera_acak_harian` (20) a day of nexio-settled reads. Salah, then
  a reply, corrects the retest ("Dikoreksi"): the one path that rewrites a written read. Cron `rekap` (07:00) posts
  yesterday's counts per reader.
- Known: Claude can be confidently wrong too (2026-11-18, old sample photo 5, one of the five replaced 2026-12-09: `170815` without a `?`, where the photo's
  digit looks like an 8). The watch period and spot checks are what catch it; never report an "AI accuracy".

## What Pertamina sees

Labels "No. Seri (Kamera)", "Tanggal Produksi (Kamera)"; no confidence anywhere (`kamera_yakin` hidden, permlevel 1,
`tidak` in `skema`, not in `twin_snapshot`); BPT Live's card shows "Membaca…" while a read is held. No bounding boxes
for any reader (Abel 2026-11-18). The copy gets the retest; the held state too, then the settled fields.

## Guards

- Off unless `bpt_telegram_token`, `bpt_telegram_grup` (site config or the Setelan Kamera form) and
  `bpt_telegram_rahasia` are set; modes tunggal and sumber only (never salinan). Two levels (2026-11-19): `terpasang()`
  is that configuration in an allowed mode (the webhook, `tutup`/`putaran`'s reminders and deadline, the panorama link),
  `aktif()` adds the form's Aktif tick (new holds, sends, spot checks, `acak`, `rekap`), so reads already held when the
  switch goes off still settle. The secret is made by `pasang_webhook`, `uji_grup` or `dengar`, never typed.
- Setelan Kamera screen (Developer menu): `baca_manual.status` (GET), `tes_kirim`, `pasang` (POST, wrappers of
  `uji_grup` and `pasang_webhook`) are whitelisted, System Manager only (`_jaga_dev`; another role PermissionError), and
  answer `{ok, pesan}`, never a dialog, never a token: `_sebab` turns a Telegram failure into what to fix from `_tg`'s
  HTTP status only (400 group id or bot not in the group, 401/404 token, 403 bot removed, no status: unreachable, 429:
  busy, else `Gagal: <class>`). Outside tunggal and sumber `status` answers `{ok: False, mode: False}` and the buttons
  "Tidak dipakai di mode ini." (the form shows a line; final review 2026-11-19). `status` calls Telegram with a 5 s
  timeout (`_tg(..., detik=5)`). `status` says only whether each
  key is set, never its value. `pasang` registers `get_url()`, which follows the request's Host unless the site's
  `host_name` is set: keep `host_name` on the cloud. The form's bounds (leak hunt 2026-11-19: 1e300 minutes overflowed
  `add_to_date` and stranded held reads): Batas jawab 0.25-60 min, Yakin 0-100, Batas Claude 0-100000, Cek acak 0-500,
  the group id a minus sign and digits (a positive id is a person or the bot; "5535276163" is refused).
- Webhook `telegram` (Guest, POST): 403 without the secret header (`hmac.compare_digest`); acts only on the group's
  taps and replies to a message the bot sent for that row (`pesan_id`, and the row name in the button), or to the
  bot's own Jawab/Salah prompt or reminder (`_baris_minta`: the prompt's sender id is the bot's, the row named in its text);
  everything else 200 and ignored. Its writes run as Administrator inside `proses`, which restores the user.
- `panorama` (Guest, GET, 30 a minute per IP): one image as a data URI behind a 24 h token stored only as a SHA-256
  hash; no BPT, NRP or other data; CSP `default-src 'none'`, `no-store`; anything else 404.
- Baca Kamera: System Manager read only, no Desk create, saved only with `frappe.flags.bpt_baca_kamera`, not in
  `skema.REPLIKA`.
- Secrets: Telegram's URL holds the token (`token_url`, redacted by name), so `_tg` raises `RuntimeError` with the
  error type only; every handler logs the exception type only, never a traceback with locals (they hold the caption's
  panorama token or the webhook secret). `proses` never answers 500.
- No Version rows: `kamera._pasang` saves with `ignore_version=True`. A Version's diff reached every reader through
  getdoc's docinfo, permlevel ignored, so `kamera_yakin` leaked (leak hunt 2026-11-18); patch `versi_tanpa_yakin`
  cleaned the old rows. It also hides when a held read was settled.
- Deploy order: the cloud before the copy. A copy that drops `kamera_yakin` first would refuse the cloud's pages that
  still carry it, and its pull would stop (fails closed). Values already on the copy stay, hidden by permlevel 1.

## Setup and testing

- Settings: the **Setelan Kamera** form (Developer menu, System Manager, tunggal and sumber; Abel 2026-11-19; Single
  DocType, not replicated): Aktif, ID Grup Telegram (the group "BPT - PERTA PAS Kamera"; the id is the number at the end of its Telegram Web URL, minus sign included; the form refuses one without it, which is a person or the bot, not a group),
  Model pembaca (a Select: blank = claude-sonnet-5-5, claude-opus-5-5, claude-haiku-5-5, openai/gpt-5.5,
  google/gemini-3.1-pro-preview, qwen/qwen4-max), Batas jawab (menit), Yakin minimum, Batas Claude per
  hari (0 = Claude off), Cek acak per hari, Awasi Claude sampai. `baca_manual._conf` reads the form first (`SETELAN`:
  site config key to field), then site config, then the module default, so a server set up with `set-config` keeps
  working with an empty form. The numbers are Data fields checked as numbers (a blank must stay "default", not 0);
  their placeholders show the defaults (placeholders only, so site config still applies); the model Select's reads
  "claude-sonnet-5-5 (bawaan)". Frappe's ControlData skips a placeholder on a Single DocType, so the form's JS
  `refresh()` sets `df.placeholder` on the Data inputs itself (Abel 2026-11-19).
  Its status box shows the model and its provider (`model`, `penyedia`: Anthropic or OpenRouter), whether that
  provider's key is set (`kunci`), the bot, the webhook host and last error, today's calls and their cost (`biaya_usd`,
  the sum of today's Baca Kamera `biaya_usd`), reads waiting; buttons Tes kirim ke grup and Pasang webhook, and in mode tunggal Simulasi salah baca
  (`simulasi`, Abel 2026-12-09: a random sample NG read held through the real path, Claude then the group; POST, 10 an
  hour per user by its own counter, `SIMULASI_PER_JAM`, since rate_limit keys on an IP; refused unless the reader is
  on). Its reads and `uji_ragu`'s carry `kamera.UJI` ids: never counted as real reads (`kamera.ASLI`) nor lent by
  Retest Demo (`contoh_foto`).
- Keys (never on the form): Developer > Kunci API (`bpt/kunci_api.py`; the group id stays on the form) or `make api-key` (`bpt_kamera_kunci`, `bpt_openrouter_kunci` only for an OpenRouter model,
  `bpt_telegram_token` from @BotFather,
  `bpt_telegram_grup`, the group's negative id, or type that one on the form); on the droplet `set-config` the same
  way as `anthropic_api_key` (deploy/droplet/README.md).
- A server with HTTPS: the form's Pasang webhook, or `bench --site <site> execute bpt.baca_manual.pasang_webhook` once. A laptop has no public
  URL: `bpt.baca_manual.dengar --kwargs "{'menit': 10}"` pulls the group's updates instead (and ticks `putaran`: reminders and the deadline).
- Choosing the model: Developer > Kamera > **Uji Model** (`bpt/uji_model.py`, page `uji-model`, Abel 2026-11-19).
  Upload 1 to 10 panoramas (`MAKS_GAMBAR`), tick up to 6 of the Select's models (`uji_model.model_pilihan`; a model
  whose provider has no key is greyed out), optionally type each photo's right NRP and date ("Salin ke semua foto"
  copies the first); each photo gets a table of each model's read, format Lolos/Ragu (what the line would do), time and
  cost, and a summary per model counts right NRPs and dates, Lolos, average time and cost. Format, Waktu and Biaya sort
  low to high and back (a call still reading or failed, and a model with no successful answer, stays last). Each model card shows its price per photo and a
  tag (`uji_model.PERKIRAAN`, measured on demo-bpt 2026-11-19, a guide not a bill; `tingkat`: Mahal from US$ 0.02, red,
  Sedang from 0.005, orange, else Murah, green), and the line under the cards gives the calls and their estimated cost
  before Baca, naming any Mahal model ticked; a new model in Setelan Kamera's Select needs its row in `PERKIRAAN`
  (`_check`). While the job runs a progress line ("N dari M panggilan") shows the P mark and Baca is disabled until
  every call is in or the wait ends (the Baca action returns no promise: Frappe's `set_action` re-enables the button
  when one resolves). A job the worker killed (out of memory: it was at the queue container's old 140 MiB, now `BPT_MEM_QUEUE` 500m; job id
  `uji_model:<id>`) answers its missing calls "Job berhenti…" at the next poll (`_job_mati`). It calls `_claude(gambar, model, kunci)`, the line's
  prompt, keys and stacking. One background job per test on the `long` queue (`WAKTU_JOB` 20 min) runs the calls 6 at
  a time in threads (`PARALEL`; keys resolved first, threads touch no frappe.local), storing each answer as it comes;
  the page polls `hasil`. On the demo's single worker a big test holds it for minutes, delaying the camera's own jobs:
  a dev tool, use it off the line's busy hours. Images and answers only in the cache for 30 min (`UMUR`), readable by
  the test's own user; nothing stored, not in `bpt_kamera_batas_harian`. System Manager, tunggal and sumber. Each
  upload is JPEG or PNG only, at most 5 MB, 40 MP and 20000 x 4000 px; 300 model calls per user an hour
  (`PANGGILAN_PER_JAM`, photos × keyed models) and 20 tests per 10 min per IP (leak hunt 2026-11-19). "Potong jadi 4
  strip" (on by default, as on the line) can be turned off to send the plain panorama.
- `uji_grup` sends one test message; `uji_ragu --kwargs "{'nomor': 3}"` sends sample photo 3 (an NG of `kamera.CONTOH`) through the real path
  (tunggal, a sample BPT; commits a sample retest).
- `bpt.baca_manual._check`: Claude and Telegram faked, no network, rolled back (needs migrate and seed_demo; fakes
  mode tunggal, so a sumber site works too). It empties the Setelan Kamera form inside its transaction (site config
  decides), then replays form, then site config, then default; the bounds; an answer landing while a reminder is
  sent (no reminder stays); `aktif` vs `terpasang`; `status`,
  `tes_kirim`, `pasang` (no secret, no dialog) and the form refused to Guest, owners, operators, Pertamina, MOR, a PC
  account and the copy; it clears the document cache after the rollback.
