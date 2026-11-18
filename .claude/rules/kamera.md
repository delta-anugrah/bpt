---
paths:
  - "bpt/baca_manual.py"
  - "bpt/kamera.py"
  - "bpt/bpt/doctype/baca_kamera/**"
  - "tools/kamera_jembatan.py"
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
  skips a held read, blank status). Real reads for spot checks and the recap: `kamera.ASLI`.
- Job `baca`: Claude (`bpt_kamera_kunci`, a key separate from the Asisten's; model `bpt_kamera_model`, default
  `claude-sonnet-5-5`; 20 s timeout; `bpt_kamera_batas_harian` calls a day, default 2000, 0 = off, counted from the
  rows) reads the panorama cut into 4 overlapping strips (`tumpuk`). Both fields pass the format with no `?`: settled
  ("Dibaca Claude"). Anything else (no key, the cap, an error, bad JSON, a `?`): `kirim` to Telegram. Never raises.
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
  `_ingatkan`; the previous one deleted, its id in `pesan_ingat`, so phones ring every 10 s but the group holds one).
  Past it: nexio's read with NG ("Lewat Batas"), the caption keeps **Jawab (telat)**, and a late answer still fixes
  the record (`selesai(boleh=("Lewat Batas",))`, then "Dibaca Tim"). The cylinder stays on the line: the NRP is
  identity, not a pass/fail. `dengar` ticks `putaran` the same way on a laptop.
- Spot checks: until `bpt_kamera_awasi_sampai` (a date) every Claude-settled read is also sent with **Benar** /
  **Salah**; cron `acak` (hourly) sends about `bpt_kamera_acak_harian` (20) a day of nexio-settled reads. Salah, then
  a reply, corrects the retest ("Dikoreksi"): the one path that rewrites a written read. Cron `rekap` (07:00) posts
  yesterday's counts per reader.
- Known: Claude can be confidently wrong too (2026-11-18, sample photo 5: `170815` without a `?`, where the photo's
  digit looks like an 8). The watch period and spot checks are what catch it; never report an "AI accuracy".

## What Pertamina sees

Labels "No. Seri (Kamera)", "Tanggal Produksi (Kamera)"; no confidence anywhere (`kamera_yakin` hidden, permlevel 1,
`tidak` in `skema`, not in `twin_snapshot`); BPT Live's card shows "Membaca…" while a read is held. No bounding boxes
for any reader (Abel 2026-11-18). The copy gets the retest; the held state too, then the settled fields.

## Guards

- Off unless `bpt_telegram_token`, `bpt_telegram_grup` and `bpt_telegram_rahasia` are set; modes tunggal and sumber
  only (never salinan). The secret is made by `pasang_webhook`, `uji_grup` or `dengar`, never typed.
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

- Keys: `make api-key` (`bpt_kamera_kunci`, `bpt_telegram_token` from @BotFather, `bpt_telegram_grup`, the group's
  negative id); on the droplet `set-config` the same way as `anthropic_api_key` (deploy/droplet/README.md).
- A server with HTTPS: `bench --site <site> execute bpt.baca_manual.pasang_webhook` once. A laptop has no public
  URL: `bpt.baca_manual.dengar --kwargs "{'menit': 10}"` pulls the group's updates instead (and ticks `putaran`: reminders and the deadline).
- `uji_grup` sends one test message; `uji_ragu --kwargs "{'nomor': 2}"` sends sample photo 2 through the real path
  (tunggal, a sample BPT; commits a sample retest).
- `bpt.baca_manual._check`: Claude and Telegram faked, no network, rolled back (needs migrate and seed_demo; fakes
  mode tunggal, so a sumber site works too).
