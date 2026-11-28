# Menu Developer (Abel 2026-11-19)

## Why

Our team's tools are scattered: the camera's second reader (`bpt/baca_manual.py`) is tuned only by `bench set-config`,
the demo switches sit in Frappe's System sidebar, Bengkel in Pengguna, the package in the BPT sidebar, the replication
screens nowhere. Abel wants everything after `make setup-*` done from the UI (memory: semua-dari-ui-setelah-setup).
One desktop icon, **Developer** (Abel's label, though the rest of the UI is Indonesian), System Manager only.

## Goals

1. Desktop icon and sidebar **Developer** (`desktop_icon/developer.json`, `workspace_sidebar/developer.json`, idx 10,
   after Data Kendaraan; role System Manager; in `blokir.SIDEBAR_TETAP`).
2. Items, each kept only in its mode(s), by one table (`blokir.DEVELOPER_MODE`, link -> modes), pruned in `blokir._pangkas` (built: `peran.boot` keeps a second layer)
   like `SIDEBAR_DEMO` today:

   | Section | Item | Modes |
   | --- | --- | --- |
   | Kamera | Setelan Kamera (new Single DocType) | tunggal, sumber |
   | Kamera | Baca Kamera (list) | tunggal, sumber |
   | Demo | Retest Demo, SPBE Demo | tunggal |
   | Bengkel | Bengkel (page) | sumber |
   | Bengkel | Perusahaan (Paket) (Company list) | tunggal |
   | Perangkat | Perangkat Lokasi | tunggal, sumber |
   | Replikasi | Status Replikasi, Arsip Replikasi | salinan |

   A Section Break left empty is dropped. An unknown mode keeps nothing (fail closed).
3. Moves: Retest Demo and SPBE Demo leave Frappe's System sidebar (`setup._sidebar_sistem` and `SISTEM_DEMO` become a
   one-time removal of what they appended; `SIDEBAR_DEMO` and `SIDEBAR_ADMIN` are removed); Bengkel leaves the Pengguna
   sidebar (its page, `HALAMAN_MODE`/`HALAMAN_PERAN` and `bengkel._jaga` stay as they are); "Perusahaan (Paket)"
   leaves the BPT sidebar (`SIDEBAR_ADMIN` goes; the Company list keeps `bpt_paket` as a column).
4. **Setelan Kamera**: Single DocType, System Manager read/write, not replicated, module BPT. Fields: `aktif` (Check,
   default 1), `grup` (Data, the group's negative id), `batas_menit`, `yakin_min`, `batas_harian`, `acak_harian`
   (Data checked as numbers: Frappe stores a blank Int as 0, and `batas_harian` 0 means Claude off; blank = default), `awasi_sampai` (Date), `model` (Data). `baca_manual._conf`/`_angka` read the DocType
   first, then site config (`replikasi.konfig`), then the module default, so the demo droplet's current config keeps
   working with an empty form. `aktif()` also needs `aktif` = 1. Edits are tracked (Version) like any form.
   - Status box (form HTML field, filled by a whitelisted GET `baca_manual.status`, System Manager, never a secret):
     token/key/secret set yes/no, the bot's username (`getMe`), webhook URL host and last error (`getWebhookInfo`),
     today's Claude calls and estimated cost (from `claude_token_*` of today's Baca Kamera rows), rows Menunggu.
     A Telegram failure shows as text in the box, never a dialog.
   - Buttons **Tes kirim ke grup** (`uji_grup`) and **Pasang webhook** (`pasang_webhook`): whitelisted POST wrappers,
     System Manager, mode tunggal/sumber, result as an alert.
   - The bot token, the webhook secret and the Claude key stay out of the DocType and the screen: `make api-key` /
     `set-config` only. (Superseded 2026-11-19: the keys are replaced on Developer > Kunci API, `bpt/kunci_api.py`.)
5. Bump `__version__`; docs: CLAUDE.md (Navigation, App map), `.claude/rules/kamera.md`, `blokir.md`, `peran.md`.

## Non-goals

- No secret on any screen or in the DB.
- No change to who may open each page or call each method (server guards stay; the menu is navigation only).
- Pengguna Pertamina / Pengguna Bengkel stay under Pengguna.

## Approaches (Abel picked A)

- **A. Single DocType in the DB** (picked): a normal form, change history, no file write from a web request, works the
  same in Docker; site config stays the fallback.
- B. A page that writes `site_config.json`: no history, a web request writing a server file, cache delay up to 60 s.

## Checks

`peran._check` (Developer items per mode and role; demo gone from System; Paket gone from BPT), `blokir._check`,
`baca_manual._check` (DocType overrides config, `aktif` 0 turns it off, `status` has no secret), a Desk crawl as
Administrator in tunggal, and `leak-hunter` on the diff (new whitelisted methods). Bench bpt.localhost is shared with
the bpt-satu session: run checks when it is free.
