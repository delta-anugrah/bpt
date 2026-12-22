---
name: blokir-access
description: Makes a Desk screen, report, page or server method reachable, or blocked, for the BPT roles through the allow-lists in bpt/blokir.py, bpt/peran.py and bpt/setup.py, then verifies with the self-checks and a Desk crawl. Use when a kept screen shows "Modul ini tidak dipakai di BPT.", "not found", a 403 or an error dialog, or when a new screen or ERPNext method must be exposed or hidden.
argument-hint: "[screen, report, method or error message]"
---

# Change what a role can reach

Background: `.claude/rules/blokir.md` and `.claude/rules/peran.md`. They answer two different questions:

- **blokir**: is this module part of BPT at all? It applies to everyone, Administrator too.
- **peran**: which BPT's records may this user see?

Never widen a user's scope to fix a blokir problem, and never unblock a module to fix a scope problem.

## 1. Find the refused request

Reproduce it as the role: `tools/masuk.sh <email>` (demo users in CLAUDE.md), open the screen and read the failing
request in the browser's network tab, or run `node tools/desk_crawl.mjs <email>` and read `tools/out/desk_crawl.json`.
Note the method or route and the message:

| Message | From |
|---|---|
| "Modul ini tidak dipakai di BPT." | `blokir.tolak` |
| "Tidak diizinkan untuk BPT Anda." | `peran.saring` |
| "Akun Anda belum diberi BPT. Hubungi admin." | `peran.saring`: the user has a scoped role but no scope |
| "API token tidak diizinkan di BPT." | `replikasi.auth.saring_token`: an API key, OAuth bearer or Basic header from anyone but Administrator / System Manager (in tunggal only: on the cloud and the copy theirs are refused too). Nothing to allow-list; use a cookie session. Two exceptions: the replication user (role `Replikasi BPT`) may call `replikasi.sumber.METODE` by token in mode sumber, and a PC account (role `PC BPT` or `Gate SPBE`) its role's `perangkat.METODE_PERAN` methods by its own token in tunggal or sumber (on the cloud only with the device gate secret); nothing else (`.claude/rules/replikasi.md`). A `Frappe-Authorization-Source` header other than `User` gets "Modul ini tidak dipakai di BPT." from `blokir.tolak` |
| a route lands back on the Desk home ("not found", since 2026-12-01) | `blokir.bundle.js`, a Page the role doesn't have, or a List/Tree of a DocType outside `boot.user.can_read` (`dtAsing`; with a Setelan Akses feature off `akses.pangkas` trims `can_*`) |

## 2. Pick the list

| To reach | File | List |
|---|---|---|
| a doctype | `bpt/blokir.py` | `BOLEH` |
| a report | `bpt/blokir.py` | `LAPORAN_BOLEH` |
| a page | `bpt/blokir.py` | `HALAMAN_BOLEH` |
| a method under a blocked doctype, page or report that a kept screen calls | `bpt/blokir.py` | `METODE_BOLEH` |
| an `erpnext.*` method a BPT screen calls, for the scoped roles | `bpt/peran.py` | `ERPNEXT_BOLEH` |
| an `erpnext.*` call of the Delivery Note form (Paket Max) | `bpt/peran.py` | `ERPNEXT_DO` (method -> allowed arguments, fixed values, company argument name) or `DOK_DO` ((doctype, method) -> its own arguments); `_cek_do` refuses any other argument, scopes every company, warehouse, customer and address, and checks doctypes, dates and `transaction_type` |
| a whole sidebar (workspace) | `bpt/blokir.py` | `SIDEBAR_TETAP` |
| a role that must stay visible in Permission Manager and the User form, or a new bpt role | `bpt/blokir.py` | `PERAN_TETAP` (every other role nobody holds besides Administrator and System Managers gets the inactive Domain on migrate; `_check` asserts bpt's role constants are in it) |
| write on a doctype for Paket Max | `bpt/setup.py` | `TULIS` (ptypes per doctype), `STASIUN_UBAH` (the Workstation fields left at permlevel 0) and `PILIH` (Customer Group and Territory: select only, the DO form's link check), applied by `_tulis_max`/`_kunci_stasiun` on every migrate (`_kunci_stasiun` also gives System Manager and Manufacturing User write at Workstation permlevel 1); the eight `akses.ATUR` roles never get a write from `akses.terapkan` |
| read on a doctype or report for a role | `bpt/setup.py`, `bpt/akses.py` | `BACA` and `LAPORAN` (Paket Max) in setup.py; for the eight `akses.ATUR` roles `akses.DASAR` and the feature tables (`DOCTYPE_FITUR`, `HALAMAN_FITUR`, `LAPORAN_FITUR`, `IKON_FITUR`), which `akses.terapkan` writes over the JSON roles on every migrate |

The two gates are separate: an `erpnext.*` method that lives under a blocked module (say
`…pricing_rule.apply_pricing_rule`) needs `METODE_BOLEH` for everyone and also `ERPNEXT_BOLEH` for the scoped roles
(Pemilik BPT, BPT User, Paket Max, Pertamina, Pertamina MOR).

| To block | File | List |
|---|---|---|
| a module, doctype or Frappe admin tool | `bpt/blokir.py` | `MODUL`, `ADMIN` (the blocked set is computed from them on migrate) |
| a kind of write (number cards, saved reports, …) | `bpt/blokir.py` | `TULIS_TOLAK` |
| a website or portal page | `bpt/blokir.py` | `WEB_TOLAK` |
| a view, Tree view or create-menu item in Desk | `bpt/public/js/blokir.bundle.js` | `VIEW_TOLAK`, `POHON_TOLAK`, `MENU_TOLAK` |

Before adding to `ERPNEXT_BOLEH`, read the method: many ERPNext stock helpers check no permission. If it doesn't,
override it in `hooks.py` with a wrapper that checks the record first, like `peran.stok_bin`. A call only the DO form makes goes into `ERPNEXT_DO`/`DOK_DO` instead, and `_cek_tulis_max` must replay an own and a foreign value.

## 3. Easy to break

- Requests are judged by `blokir.panggilan` and `blokir.kanonik`; never match a path or method name by hand.
- A permission check that may say no goes through `peran.boleh`, so no dialog appears.
- No error dialog on a kept screen: what a role can't read is hidden (filter, link, menu item), not refused.
- No `ignore_permissions` on a path a user reaches.
- `bpt_buka_semua` is a maintenance escape hatch; never leave it set. It only works in mode tunggal; in sumber/salinan it is ignored and `blokir._check` fails if the key exists.

## 4. Apply and verify

1. `bench --site bpt.localhost migrate` (the blocked set is computed on migrate). If `hooks.py` changed, the
   developer restarts `bench start` first; then `bench clear-cache`.
2. `/run-checks` with `blokir` and `peran`.
3. `node tools/desk_crawl.mjs <affected users>`: no dialog, no 4xx/5xx.
4. If access got wider, run the `leak-hunter` agent on the diff.
5. If a rule changed (not just a list entry), update `.claude/rules/blokir.md` or `peran.md`.
