# Baca Kamera (second reader) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a doubtful station 12 camera read is settled by Claude, else by the team in a Telegram group, else NG at
`BATAS`; spot checks and a daily recap measure the readers.

**Architecture:** one module `bpt/baca_manual.py` (doubt rule, Claude job, Telegram send/webhook, cron, panorama page,
spot checks, recap) plus an internal DocType Baca Kamera. `kamera.terima` hands a real read to `baca_manual.masuk`
instead of writing it when it is doubtful. Background jobs through `frappe.enqueue`; crons in `hooks.py`.

**Tech Stack:** Frappe (Python 3.14), Anthropic SDK (already used by `asisten.py`), `requests` to the Telegram Bot
API, Pillow.

**Spec:** `docs/superpowers/specs/2026-11-17-baca-manual-kamera-design.md`

## Global Constraints

- Modes tunggal and sumber only; never salinan. Off without `bpt_telegram_token` (reads behave as today).
- Config only in site config: `bpt_telegram_token`, `bpt_telegram_grup`, `bpt_telegram_rahasia`, `bpt_kamera_kunci`,
  `bpt_kamera_model` (default `claude-sonnet-5-5`), `bpt_kamera_batas_menit` (default 5; 1 since the 2026-11-18 revision, from the send, reminders every 10 s, late answers
  allowed: `.claude/rules/kamera.md`),
  `bpt_kamera_batas_harian` (default 2000), `bpt_kamera_acak_harian` (default 20), `bpt_kamera_awasi_sampai` (date).
- No secret in a log or an error message. Indonesian UI, no `__()`. No em dash in user-facing text.
- Formats: NRP `^\d{3}-\d{3}-\d{6}$`; production `PROD MM-YYYY`, month 01-12, year 1990 to this year.
- Baca Kamera is never replicated; System Manager read only.

## Review Focus

- A Telegram update for a row already closed (late answer, double tap from two people at once): first wins, the rest
  get "Sudah dijawab", nothing rewritten; since the 2026-11-18 revision a late answer after BATAS still fixes the
  record, and the second one gets "Sudah dijawab".
- Claude down, slow or answering non-JSON: the read goes to Telegram, never stuck, never raises out of the job.
- A forged webhook (no or wrong secret, another chat, a reply to a message that isn't ours): ignored, 200, no write.
- `isi_contoh`, `pinjam_foto` and `kamera._check` with the feature off: unchanged behaviour.
- The panorama token: wrong, expired, or brute-forced: 404, rate-limited.

---

### Task 1: Baca Kamera DocType, labels, `kamera_yakin` hidden

**Files:** Create `bpt/bpt/doctype/baca_kamera/{__init__.py,baca_kamera.json,baca_kamera.py}`; modify
`retest_tabung.json` (labels "No. Seri (Kamera)", "Tanggal Produksi (Kamera)"; `kamera_yakin` hidden, permlevel 1;
a System Manager permlevel 1 row), `replikasi/skema.py` (`kamera_yakin` to `tidak`), `api.py` (snapshot without
`kamera_yakin`), `bpt_live.bundle.js` (labels, no confidence, "Membaca…" while `kamera_status` is blank).

- [ ] `bench migrate` on the test site; `skema._check` passes.

### Task 2: `baca_manual` core: doubt rule, formats, hold, write

**Interfaces (produces):**
- `normal_nrp(s) -> str | None` (12 digits, any separators, to 3-3-6), `normal_prod(s) -> str | None`
  (`PROD MM-YYYY` or None), `ragu(status, no_seri, produksi, yakin) -> bool`, `aktif() -> bool`.
- `masuk(nama, plant_floor, status, no_seri, produksi, yakin) -> str | None`: the Baca Kamera row when held.
- `selesai(row, status, no_seri, produksi, hasil, penjawab=None, penjawab_id=None) -> bool` (locks, writes, publishes).
- `kamera.terima` calls `_terima(..., cadangan=True)`; `isi_contoh` calls it with `cadangan=False`.

- [ ] `_check` asserts the rule on the five sample reads (1 and 3 pass, 2, 4, 5 per the rule: 2 and 4 doubtful, 5
  passes format and confidence 90.1 so it is *not* doubtful, which is the spot check's job).

### Task 3: Claude job `baca`

- `_claude(jpeg) -> dict | None` (stacked image, JSON answer, tokens), `baca(row)` job: accept or hand to `kirim`.
- [ ] `_check` with `_claude` faked: accepted, `?` refused, bad JSON, exception, daily cap: each lands right.

### Task 4: Telegram: `kirim`, webhook `telegram`, `tutup` cron, `panorama`, `pasang_webhook`

- [ ] `_check` with `_tg` faked: send stores `pesan_id`; buttons; reply parsing incl. `-`; first answer wins; late
  answers; forged secret/chat; `putaran` (reminders, then `BATAS` from the send, then a late answer); panorama token valid/expired/wrong.
- Addendum 2026-11-18 (after the real-bot test): short caption, Pro Vision label, Jawab button with a `force_reply`
  prompt (`_minta`, `_baris_minta`, `_hapus`); `_check` replays a forged prompt reply.

### Task 5: spot checks, corrections, daily recap

- `acak()` cron (hourly, spreads the day's count), `rekap()` daily at 07:00; "Salah" asks for a reply; a correction
  rewrites the read and marks "Dikoreksi".
- [ ] `_check`: watch period sends a Claude-settled read; Salah + reply corrects; recap text counts.

### Task 6: wiring, docs, review

- `hooks.py` crons, `tools/lokal.sh` `KUNCI_API` rows, CLAUDE.md, `.claude/rules/`, run-checks list, version bump,
  `leak-hunter`, `docs-sync`, `kamera._check`, `skema._check`, `blokir._check`.
