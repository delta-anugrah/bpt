# Design: second reader for the station 12 camera (Claude, then the team on Telegram)

Status: draft rev 2, 2026-11-18 (Abel). `BATAS` decided 1 minute (Abel 2026-11-18); Samuel's answer may still change it.

## Intent

nexio-pro-vision reads each cylinder's NRP and production date at station 12. When it fails or isn't sure, Claude
reads the same photo; when Claude isn't sure either, our internal team reads it in a Telegram group. The result
reaches Pertamina (Retest Tabung, BPT Live, the on-prem copy) like any camera read. Pertamina's screens show a camera
result; who read it is internal (Abel 2026-11-17). Claude cuts the team's load and waiting time (Abel 2026-11-18).

## Goals

- Every cylinder ends with an NRP and production date, or an honest NG, within the hold time.
- Claude settles most doubtful reads in seconds; the team sees only what Claude can't settle.
- The team answers inside Telegram with one tap or one reply, no login.
- We learn how often each reader is wrong (spot checks), and tune the doubt rule from data.
- An internal record of who read what, and when.

## Non-goals

- Claude reading every cylinder (Abel 2026-11-18: cost). nexio's confident-but-wrong reads are measured by spot checks
  instead, and `YAKIN_MIN` is raised if they turn out frequent.
- Bounding boxes (Abel 2026-11-18). nexio sends none today, Claude's would be imprecise, a manual read has none, and
  boxes on nexio's reads only would show which reads a person made. Every result shows the same: panorama and text.
- A web review screen. Telegram is the screen; the link only shows the full panorama.
- Retraining nexio, or any change on the PC BPT side (agen-lokasi, nexio).

## Anti-goals

- A human- or Claude-typed value under a label that says "AI", or a confidence number next to it.
- Reporting an "AI accuracy" that includes Claude's or the team's reads.
- An NG that later turns into OK through the normal flow (the hold exists for this). Exception: a spot check that
  finds a wrong value corrects it (a wrong identity is worse than a visible correction).
- Anyone outside the team group able to write a cylinder's identity.
- Retest Demo's borrowed photos (`kamera.pinjam_foto`) and `kamera.isi_contoh`'s sample reads reaching Claude or Telegram.
- A cylinder stuck because Claude or Telegram is down.

## Constraints (facts found 2026-11-17/18, on `main` v0.0.35)

- The camera fields on Retest Tabung (`kamera_status`, `kamera_no_seri`, `kamera_produksi`, `kamera_yakin`,
  `kamera_cocok`) were in `skema.REPLIKA` before this change (`kamera_yakin` moves to `tidak`, below); `foto_kamera` is `tidak` (the photo stays on the cloud until photo
  replication). A DocType not in `REPLIKA` is not replicated.
- A read lands through `kamera.terima` (demo path) and is written by `kamera._pasang`, which `pinjam_foto` also calls;
  `isi_contoh` stores five fixed sample reads through `terima`, two of them NG. The new step hooks where a real camera
  read arrives, not inside `_pasang` or `terima`'s shared core.
- The stored panorama is at most 4000 px wide (`kamera.LEBAR_MAKS`), about 4000 x 100. Too long for Telegram's
  `sendPhoto` (ratio at most 20, width + height at most 10000) and for Claude (downscaled to unreadable). Both get it cut
  into 4 strips stacked (about 1090 x 400, 120 px overlap so a code on a cut line shows whole in one strip).
- Telegram Bot API: about 20 messages a minute to one group (429 `retry_after` beyond); `setWebhook` takes a
  `secret_token` echoed in `X-Telegram-Bot-Api-Secret-Token`; with privacy mode on, a group bot still gets replies to
  its own messages and button callbacks.
- The cloud's nginx passes other `/api/method/` calls to Frappe and `blokir` does not block bpt's own methods.
- The Asisten already uses the Anthropic SDK (`bpt/asisten.py`); its key is `anthropic_api_key` in site config.
- Formats (Abel 2026-11-18): NRP is 3-3-6 digits (`106-002-170315`); production date is a 2-digit month and a 4-digit
  year (`PROD 10-2017`).
- The photo shows only the cylinder (Abel), so sending it to Telegram and to Anthropic is acceptable.
- nexio's own confidence is not trustworthy alone: in the test below it reported 90.1 on a wrong read.

### Test 2026-11-18 (5 sample panoramas, all the same cylinder `106-002-170315` / PROD 10-2017)

| Photo | nexio | Haiku 5.5 | Sonnet 5.5 |
| --- | --- | --- | --- |
| 1 | right | right | right |
| 2 | NG | unsure (`?`) | unsure (`?`) |
| 3 | right | wrong, not flagged | right |
| 4 | NG (garbage) | right | right |
| 5 | wrong, said OK | right | unsure (`?`) |

Sonnet was never wrong and flagged its doubt with `?`; Haiku was once confidently wrong. 3 to 7 s a photo. Tokens per
photo: 860-1,450 in, 330-570 out (Sonnet, thinking included), about Rp110 at $2/$10 per 1M. Five photos of one
cylinder is a tiny sample; a comparison on 30-50 photos of different cylinders (Gemini 3.1 Pro as the peer) is planned
once the photos and keys exist, which is why the model is a config value. Page:
<https://claude.ai/artifact/8qFjAvYZ74ocfc2Y7Lr2nf>

## Approaches

1. **nexio, then Claude, then the team on Telegram (picked, Abel 2026-11-18).** Claude only on doubtful reads; the
   team only when Claude is unsure. Spot checks measure what slips through.
2. Claude reads every cylinder, both readers must agree. Catches nexio's confident-but-wrong reads (photo 5), about
   Rp3.3 million a month per BPT. Dropped for cost; spot checks show whether it is needed.
3. Team only (rev 1 of this design). Slower, every doubtful read waits for a person. Kept as the last step.
4. Record NG at once and correct later. Dropped: Pertamina would see NG turn into OK.

Hold, don't record: the camera fields stay blank until a reader settles or `BATAS` runs out, then NG. Abel
2026-11-18: an NG cylinder is not pulled off the line (the NRP is identity, not a pass/fail), and a late answer
still fixes the record.

## Design

### Flow

```text
read arrives (kamera.terima today, the future upload path later)
  ragu? = NG, or yakin < YAKIN_MIN, or format fails
  no  -> _pasang as today
  yes -> photo attached, camera fields blank, Baca Kamera row (Menunggu), job `baca`
         Claude reads -> both fields pass the format, no "?"  -> write, row "Dibaca Claude"
                      -> otherwise, error, timeout or daily cap -> job `kirim` to Telegram
         team answers  -> write ("AI Benar", "Dibaca Tim", "Tidak Terbaca")
         BATAS passes  -> write the nexio read as NG ("Lewat Batas"; 1 min from the send, reminders every 10 s, a late answer still fixes it)
```

1. `baca_manual.ragu(read)`: NG, confidence below `YAKIN_MIN` (module table, start 90), the NRP not matching
   `^\d{3}-\d{3}-\d{6}$` after normalising separators, or the production date not a month 01-12 and a year from 1990 to
   this year. Later, when a cylinder is identified before station 12 (`docs/questions.md` K1): the registered serial
   doesn't match.
2. Only a real camera read can enter: `pinjam_foto` and `isi_contoh` write their reads as they are. `contoh_foto` skips
   a held retest (blank `kamera_status`), so Retest Demo never lends a blank read.
3. Job `baca` (background, never in the request): stacks the panorama, calls Claude (model `bpt_kamera_model`, default
   `claude-sonnet-5-5`; key `bpt_kamera_kunci`, separate from the Asisten's so it has its own spend limit; timeout 20 s;
   one retry on a 5xx or 429). Prompt: find the NRP and the production date, answer only JSON, write `?` for a digit it
   can't see. Claude never sees nexio's read (an independent second reader). Accepted only if both fields pass the
   format and hold no `?`. A daily cap on Claude calls (`bpt_kamera_batas_harian`, count) sends the rest to Telegram.
   Tokens used are stored on the row (internal cost report).
4. Job `kirim`: the stacked image to the group with `sendPhoto`, a short caption (Abel 2026-11-18: the BPT,
   "jawab sebelum HH:MM:SS", the Pro Vision read and Claude's when it gave one, "Tekan Jawab, ketik: 106-002-170315
   10-2017", the `-` hint, the panorama link and the row name) and buttons **Jawab**, **Pro Vision benar** (shown only
   when nexio's read passes the format) and **Tidak terbaca**. On 429 it waits `retry_after`. The group sees nexio as
   "Pro Vision".
5. The team answers:
   - **Jawab**: a `force_reply` prompt (selective, mentioning who tapped) that names the row and opens the reply box.
     A reply to it counts only when the replied message is the bot's own (`_baris_minta`: sender id equals the token's
     prefix, row name read from the prompt text); one prompt per row (a second tap deletes the first); the prompt and the reminder are deleted once the row settles.
   - **Pro Vision benar**: nexio's read, OK. **Tidak terbaca**: nexio's read, NG.
   - A reply (to the photo or the prompt): parsed as NRP (12 digits, any separators, stored 3-3-6) plus month and
     year; the labels `NRP` and `PROD` are optional. Parsed: OK. Not parsed: the bot says what is wrong and keeps waiting:
     "NRP harus 12 angka, yang terketik N. Contoh: …", "Bulan atau tahun produksi tidak valid. Contoh: …", or
     "Format salah. Tulis NRP, bulan, tahun. Contoh: 106-002-170315 10-2017 (yang tidak terbaca: -)".
   - `-` for an unreadable part (`106-002-170315 -`, `- 10 2017`): NG, keeping what the person read.
   - First answer wins (row locked with `for_update`); the caption becomes two lines in HTML (`parse_mode`, digits in
     `<code>` so Telegram doesn't link them): `✅ NRP · MM-YYYY · OK` over `<status> · <person> · <row>`, buttons
     removed; a later answer gets "Sudah dijawab".
6. The result is written with `_pasang` (no `kamera_yakin`), then `utils.publish`; replication carries it.
7. Revised 2026-11-18 (Abel): `BATAS` is 1 minute (config) counted from the photo reaching the group. A reminder
   replying to the photo every 10 seconds ("⏰ N detik lagi", the previous one deleted) until then, from job `jaga`
   (enqueued by the minute cron, ticking every 10 s). Past it: nexio's read as NG, caption `⏰ nrp · prod · NG` over
   `Lewat Batas · <row>` with a **Jawab (telat)** button; a late answer still fixes the record ("Dibaca Tim"). The
   cylinder is not pulled off the line: the NRP is identity, not a pass/fail.

Stored form of the production date for Claude's and the team's reads: `PROD MM-YYYY` (nexio's own form varies, e.g.
"PROD 10 -2017"; normalising nexio's is left for later).

### Telegram notices beyond the doubtful reads

- **Watch period**: until `bpt_kamera_awasi_sampai` (a date, set to about 2 weeks into the pilot), every read Claude
  settled is also sent with **Benar** / **Salah**. These do not hold the retest (already written).
- **Spot checks** after that: `bpt_kamera_acak_harian` (default 20) random reads a day, from nexio-OK and Claude-OK,
  with the same buttons. A fixed count, not a share, so the team's load doesn't grow with the network.
- Their caption: "Cek acak", the BPT, the recorded read ("Tercatat"), "Cocok dengan foto? Benar / Salah".
- **Salah**: the bot sends the same `force_reply` prompt as Jawab (`_minta`; same parsing, `-` for NG). The
  correction is written with `_pasang` and the row marked "Dikoreksi". This is the one path that changes a written read.
- **Daily recap** at 07:00 WIB: yesterday's reads by reader ("Dibaca Pro Vision langsung", Claude, team, past
  `BATAS`), spot checks answered and wrong (one line, not split by reader), Claude calls and tokens.
- Spot-check figures are internal: never shown as an accuracy figure to Pertamina.

### Telegram webhook

- `bpt.baca_manual.telegram` (`allow_guest`, POST). Refuses unless `X-Telegram-Bot-Api-Secret-Token` equals the
  config (constant-time compare). Acts only on updates from chat `bpt_telegram_grup` that answer a message it sent for
  a Baca Kamera row (the photo, or its own Jawab/Salah prompt or reminder). Everything else is ignored with 200.
- Anyone in the group may answer (Abel 2026-11-17): the group is private, only admins add members, the invite link is
  off; removing someone ends their access.
- Registered by a bench command `baca_manual.pasang_webhook` after the keys are set.
- Config in site config only, never in code or a log: `bpt_telegram_token`, `bpt_telegram_grup`,
  `bpt_telegram_rahasia`, `bpt_kamera_kunci`, set through `make api-key`. Without the Telegram token the feature is off;
  without the Claude key doubtful reads go straight to Telegram.
- Modes: tunggal (demo) and sumber. Never salinan. One group for now; split per MOR when the send queue runs past
  `BATAS`.

### Panorama link

- In the caption: `https://<host>/api/method/bpt.baca_manual.panorama?t=<token>` (`allow_guest`, GET): a minimal HTML
  page with only the panorama at screen height, scrolled sideways, pinch to zoom. No BPT name, NRP or other data.
- Token: 32 random bytes, stored hashed, expires 24 hours after sending. Wrong or expired: a plain 404. Rate-limited
  per IP.

### DocType Baca Kamera (internal)

Not in `skema.REPLIKA`, read by System Manager only, no Desk create, written only by `baca_manual`. Fields: `retest`,
`plant_floor`, `jenis` (Ragu, Cek Acak), `ai_status`, `ai_no_seri`, `ai_produksi`, `ai_yakin`, `claude_no_seri`,
`claude_produksi`, `claude_token_masuk`, `claude_token_keluar`, `status` (Menunggu, Dibaca Claude, AI Benar, Dibaca
Tim, Tidak Terbaca, Lewat Batas, Dibaca nexio for a spot check), `cek` (Menunggu, Benar, Salah, Dikoreksi), `no_seri`, `produksi`, `penjawab`, `penjawab_id` (Telegram),
`waktu_kirim`, `waktu_jawab`, `pesan_id`, `pesan_ingat` and `pesan_minta` (the reminder's and the Jawab prompt's message ids, hidden), `token_hash`, `token_habis`. Its list view is the internal report.

### What Pertamina sees

- `kamera_no_seri` labelled "No. Seri (Kamera)", `kamera_produksi` "Tanggal Produksi (Kamera)"; the BPT Live card
  drops "AI" the same way.
- `kamera_yakin` no longer shown: hidden in the form, dropped from `api.twin_snapshot` and the card, moved to `tidak`
  in `skema`. Confidence lives in Baca Kamera and in nexio.
- While a read is held: the photo and blank camera fields; the card shows "Membaca…".
- No bounding boxes for any reader.

## Build order

1. Telegram path: Baca Kamera, `ragu` (NG only at first), `kirim`, webhook, `BATAS` cron, panorama link, labels.
2. Claude: the full `ragu` rule, job `baca`, cap, timeout, fallback to Telegram.
3. Watch period, spot checks, corrections, daily recap.

Each step is usable on its own and ships as its own PR from `main`.

## Left to the builder

- Caption wording, button text, the Claude prompt's exact words, the strip cut.
- Rate-limit numbers, retries.
- `baca_manual._check` (doubt rule, formats, Claude accept/reject with Claude faked, fallback on error and cap,
  parsing, first answer wins, timeout, secret and chat refusals, token expiry, spot-check correction, `pinjam_foto`
  and `isi_contoh` never send; no network), docs (CLAUDE.md, `.claude/rules/`), and a `leak-hunter` run: Baca Kamera
  unreadable by Pertamina, owners, operators and the Asisten; the two Guest methods.

## Open

- `BATAS`: 1 minute for now (Abel 2026-11-18); confirm with Samuel.
- Model comparison (Gemini 3.1 Pro and others) on 30-50 photos of different cylinders, before the pilot.
