# CLAUDE.md

BPT = Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop. This repo is the `bpt` Frappe app: the BPT records
plus **BPT Live**, a 3D digital twin of a BPT, built for the PERTA PAS pitch to Pertamina. Every figure is sample data (DATA CONTOH).
It runs on a clean AutoERP (our ERPNext fork, branch `main`) in its own bench and site.

This file is the brief. Each area's detail is a rule in `.claude/rules/`, which loads when you open a file it covers;
read it before changing that area. Workflows: `/run-checks` (before calling a change done), `/port-twin`,
`/blokir-access`, `/setup-bench`. Reviewers: the `docs-sync` agent after any change, `leak-hunter` after touching
permissions, APIs, Asisten or reports. How the team uses all this: `.claude/README.md`. Going to a server: `docs/deploy-prep.md`;
the image and the temporary demo stack: `deploy/droplet/README.md`.

## Where things are

The paths are those of the original dev Mac (Jesse's). On another machine, set yours in `.claude/settings.local.json`
(`BPT_BENCH`, `BPT_MOTIONCLONE`; see `.claude/README.md`).

| Path | What |
|---|---|
| `~/Desktop/bpt` | This repo, the app code. Commit here. |
| `~/Desktop/bpt-bench` | The bench that runs it (not a git repo). Frappe `develop` 2231252; `apps/erpnext` → `~/Desktop/autoerp-main`, `apps/bpt` → this repo. Site `bpt.localhost` at http://bpt.localhost:8001 (socketio 9001, redis 11001/13001). |
| `~/Desktop/autoerp-main` | Detached worktree of AutoERP `main`; shares its git database with `~/Desktop/autoerp`. Read it, never edit it. |
| `~/Desktop/MotionClone/bpt-live/` | The standalone demo `index.html` (one file, three@0.160.0 from the CDN) and the pitch videos. |
| `~/Desktop/MotionClone/spbe-live/` | SPBE Live, a second standalone twin: the LPG filling plant, built on BPT Live's framework (copied, not shared). Standalone only; not in Desk. |
| `~/Desktop/MotionClone/pertamina-live/` | Pertamina's view: a map of Jawa Barat with two BPTs (PT Sumedang Indah, PT Ciayumajakuning Gas, both DATA CONTOH) and a CoC-style cloud zoom between them. It never edits `bpt-live/index.html`: each BPT is a srcdoc copy with text replacements on `<head>`, `const PLANT = {…};`, `<title>`, `let seed = N;` and `renderer.setAnimationLoop(() => {`, plus a hook that needs `camera`, `controls`, `flyTo`, `fly`, `CENTER`, `SITE_OFF`, `resize`, `bpt.done/afkir` and `.tools`. Needs http: `python3 -m http.server 8766` in `MotionClone`, then `/pertamina-live/`. Outlines © OpenStreetMap contributors (ODbL) via geoBoundaries. Standalone only. |
| MariaDB 12.2.2 | 127.0.0.1:3307 via `/tmp/mariadb.sock`. Port 3306 on this Mac is an unrelated Oracle MySQL. Not 12.3+: `TO_DATE` is reserved there, and ERPNext's `tax_rule` query (column `to_date`) fails with error 1064. Other machines: a pinned 11.8 container on 3307 (`/setup-bench`). |

## Rules

- **Pertamina's Panduan BPT 2025 is the standard** (Jesse 2026-10-20) for process order, station names, numbers, PPE
  and signage. Reference: `~/Desktop/MotionClone/_library/pertamina/STANDARD.md` (citations `§x.y p.N`, N = PDF page;
  the scanned PDF and page renders sit beside it). The 18-station layout on the twin's building is
  `~/Desktop/MotionClone/bpt-overhaul/research/standard_relayout.md`. When a fact isn't in either, open the page
  render; don't guess.

- **Never mix BPT with Palm Mill (sawit).** Someone else owns sawit. Don't touch `~/Desktop/frappe-bench`, `~/Desktop/autoerp`
  (branch `feat/palm-mill-module`), the sites `pks.localhost` and `autoerp.localhost`, or the crontab.
- BPT code goes only in this repo. Extend ERPNext through hooks, `bpt_` custom fields (`bpt/setup.py`) and our own DocTypes.
- No `developer_mode` on bpt.localhost; it would export ERPNext JSON into the `autoerp-main` worktree. DocType and workspace
  JSON is therefore edited by hand: bump `modified` on every edit, or migrate skips it.
- The developer runs anything that asks for the MariaDB root password (`bench new-site`, `drop-site`) in their own
  terminal; Claude never does (`.claude/settings.json` denies both).
- Indonesian UI only, no `__()`. Keep the twin's process story; fix bugs and wrong numbers only.
- **No error dialog on a kept screen, ever** (Jesse 2026-10-21), and `boot` must never fail: an error there takes Desk
  down for everyone (`.claude/rules/blokir.md`).
- `twin.js` and `twin14.js` are generated: change their source and re-port (`/port-twin`). A hook refuses hand edits.

## Commands

From the bench (`$BPT_BENCH`; `~/Desktop/bpt-bench` on the original Mac):

```bash
bench start                                               # long-running; keep it in its own terminal tab. Restart it after
                                                          # editing hooks.py: its workers keep the old hooks in memory and
                                                          # can write them back into the cache, which silently drops
                                                          # peran.saring, auth_hooks (the token gate) and the overrides. Then clear-cache.
                                                          # Never delete a hooked function before that: the cached hooks
                                                          # still call it and every request answers 500
bench --site bpt.localhost migrate
bench build --app bpt                                     # utils.assets_segar (before_request) re-reads the bundle
                                                          # list when assets.json changes; before it, Desk linked
                                                          # deleted CSS for up to 10 minutes after every build
bench --site bpt.localhost execute bpt.setup.seed_demo    # sample BPTs (setup.SITUS); seeds only a BPT with no records
bench --site bpt.localhost browse --user Administrator    # logged-in browser (other users need developer_mode: tools/masuk.sh)
bench --site bpt.localhost execute bpt.peran._check       # each role sees only its BPTs (lists, reports, APIs); rolled back
bench --site bpt.localhost execute bpt.asisten._check     # Asisten BPT's read-only locks; no API call
bench --site bpt.localhost execute bpt.pengiriman._check  # DO per tabung, downtime log, stock closing; rolled back
bench --site bpt.localhost execute bpt.blokir._check      # unused modules unreachable; bpt_buka_semua refused outside mode tunggal; no writes
bench --site bpt.localhost execute bpt.cetak._check       # PDFs: the fetcher's limits, form, bulk and report PDFs
bench --site bpt.localhost execute bpt.setup._check_seed  # §7 sample trails; no writes
bench --site bpt.localhost execute bpt.replikasi._check        # bpt_mode switch fails closed; no writes
bench --site bpt.localhost execute bpt.replikasi.skema._check  # every field of a replicated DocType is classified; no writes
bench --site bpt.localhost execute bpt.replikasi.simpan._check # on-prem writer: round trip, no controller side effects; rolled back
bench --site bpt.localhost execute bpt.replikasi.log._check   # change log, write scanner, sequencer (part 2 commits, cleans up; refuses unless the site is tunggal with an empty Log Replikasi)
bench --site bpt.localhost execute bpt.replikasi.auth._check  # token auth refused except admins; OAuth provider off (real HTTP; commits a throwaway user, cleans up)
bench --site bpt.localhost execute bpt.replikasi.sumber._check  # replication endpoint guard, layers 4b/5 + audit log (WSGI; commits a throwaway client, cleans up; refuses unless the site is tunggal with an empty Log Replikasi)
bench --site bpt.localhost execute bpt.utils._check        # no HTML in station/BPT names, including stored ones (nama_tidak_aman); rolled back
```

From this repo: `python3 -m bpt.rbs` self-checks the RBS rules (it needs Python 3.10+; macOS's own `python3` is 3.9,
so use `python3.14`).

## App map

- `bpt/hooks.py`:
  - `after_install` and `after_migrate` → `setup.ensure_setup`.
  - `before_request` and `before_job` → `utils.relax_snapshot_isolation`. MariaDB 11.6+ raises error 1020, which Frappe shows as "Deadlock Occurred".
  - Workstation, Plant Floor and Workstation Type `validate`/`before_rename` → `utils.nama_aman` (no HTML in
    station/BPT names: BPT Live draws them into innerHTML). Workstation and Plant Floor `doc_events` also publish `bpt_twin`.
  - `auth_hooks` → `replikasi.auth.saring_token`: refuses API-token/OAuth-bearer requests except for admins and the
    replication user (role `Replikasi BPT`, only for `sumber.METODE`), because `before_request` (where `peran.saring`
    runs) is before the token sets the user (`.claude/rules/peran.md`).
  - `doc_events` `"*"` → `replikasi.log.catat_doc` (`on_change`, `after_delete`, `after_rename`): the change log of
    the hybrid split; writes only for `REPLIKA` DocTypes and only in mode sumber. Daily `replikasi.log.bersihkan`.
  - Delivery Note `doc_events` → `pengiriman`; `doctype_js` adds the DO button; daily `stok.tutup_kemarin`.
- `bpt/setup.py`:
  - `ensure_setup` adds the custom fields, the Workstation Types Otomatis/Manual and the role permissions: BPT User and
    Pemilik BPT read (plus report on the stock views), Pertamina reads operations only (`BACA_PERTAMINA`). It sets up
    every BPT company's gudang and turns its accounting off, then runs `peran.sinkron`. Via `_ensure_brand` it also
    turns off two Frappe defaults: `allow_error_traceback` and OAuth dynamic client registration (`.claude/rules/brand.md`).
  - **Only BPT is used.** No buying, selling, accounting, taxes or HR. ERPNext stays installed (a DO still needs
    Customer, Company, Price List) but out of reach, for everyone including Administrator. How (desktop icons,
    sidebars, `bpt/blokir.py`'s three layers, the allow-lists, the escape hatch): `.claude/rules/blokir.md`. Every
    PDF and the Surat Jalan: `.claude/rules/cetak.md`.
    - Perpetual inventory is off, so stock posts no GL.
    - Everything BPT uses sits in the BPT sidebar (Produksi, Mesin, Persediaan, Pengiriman). Frappe keeps that
      sidebar while the target is in it; a direct URL to a stock doctype shows ERPNext's Stock sidebar.
      Manufacturing and Stock use the BPT sidebar's names and icons (`LABEL`, `IKON_MENU`; keep them in step with
      `workspace_sidebar/bpt.json`). Frappe's `set_sidebar_for_page` jumped to the first sidebar for Tree views
      (Gudang), so `brand.bundle.js` keeps the current one when it lists the route.
    - Downtime Entry `operator` (Employee) is optional and hidden. Operators are only counted
      (`bpt_jumlah_operator`, `bpt_operator_keliling`), never named.
  - `seed_demo` creates every BPT in `SITUS` (company, Plant Floor with MOR and map coordinates, 18 Workstations,
    about 7 days of retests, bulk-inserted, each BPT a share `bagian` of the daily volume, stock and DOs) and the demo
    users.
- `bpt/peran.py`: who sees which BPT (Jesse 2026-10-20). Roles:
  - **Pertamina** reads every BPT, operations only (retests, cylinders, stations, downtime, BPT Live, Asisten); no stock,
    DOs or customers.
  - **Pertamina MOR** reads the same for one of Pertamina's 8 regions (`MOR`): `User.bpt_mor` names the region,
    `Plant Floor.bpt_mor` each BPT's; `atur_mor` writes Plant Floor and Workstation permissions for that MOR's BPTs.
  - **Pemilik BPT** (owner) reads all of its company's BPTs, like BPT User.
  - **BPT User** (operator) reads one BPT.
  - How the scope works (User Permissions, `sinkron`, fail closed) and every hardening from the leak hunts:
    `.claude/rules/peran.md`. Read it before changing a whitelisted method, an override, a report, a print or a
    permission.
  - Demo users (no passwords; open BPT Live as one with `tools/masuk.sh <email>`, since `bench browse --user` needs
    developer_mode): `pertamina@contoh.test`,
    `mor3@contoh.test` (MOR 3), `pemilik@sumedang.test`, `operator@sumedang.test`, `pemilik@mebidangro.test`,
    `operator@mebidangro.test`.
  - One BPT per company: `stok.tutup_hari`'s closed-day check and the gudang are per company.
- `bpt/rbs.py`: weight rules ported from `~/Desktop/gtm-os/lib/lpg/retest.py` (target 5,000 g; 50 g plates, at most 4;
  pass at 4,950–5,050 g, though the code checks only the lower bound), everything else from the standard: leak 8 kg/cm², valve 12, uji tekan 18,6 kg/cm² for 30 s
  with ≤ 10 % expansion, plate ≥ 1,905 mm, paint ≥ 40 µm, torque 11 Nm, stamp +5 years. Afkir at the first failed
  check in §7 order: Bocor (4), Pengembangan (8), Tebal Plat (10), Berat (12). Job class R1–R4 (`TANPA`: R1 isn't
  blasted, R2 skips uji tekan and stamping; no R4 without an annealing zone).
- `bpt/api.py`: `default_plant_floor`, `bpt_terlihat`, `peta` (the BPTs the user may read, for the map),
  `twin_snapshot(plant_floor)`, `find(q)`.
- `bpt/replikasi/`: the hybrid cloud/on-prem split (design `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md`;
  P1 and P2 are built: the foundation, the change log, the initial fill, the purge and the source endpoint `tarik`; the on-prem puller, `ringkasan`/`daftar` and copy mode (P3) are not). Detail: `.claude/rules/replikasi.md`.
  - `__init__.py`: site config `bpt_mode` (`tunggal` = unset, `sumber`, `salinan`), `mode()`, `pastikan_mode()` (first in
    `setup.ensure_setup`; an unknown value refuses migrate), `konfig()`/`konfig_uji()` (test overrides).
  - `skema.py`: `REPLIKA`/`ANAK` allowlist, the only fence between a record and the wire. `simpan.py`: the on-prem writer,
    SQL upsert, no controllers. `auth.py`: the `auth_hooks` token gate `saring_token` and its `_check`. `sumber.py`: the
    cloud endpoint `tarik`, its guard `_jaga` and the client provisioning `buat_klien`.
  - `log.py`: DocType **Log Replikasi** (`bpt/bpt/doctype/log_replikasi/`), the recorder `catat_doc`/`catat`, the
    sequencer `urutkan`, `isi_awal` and the daily `bersihkan`.

- `bpt/stok.py`: stock at zero value (`allow_zero_valuation_rate`). Item `TBG-3KG`, consumables, spare parts.
  - **One BPT, one gudang** ("Gudang BPT - SMD", Jesse 2026-10-20). `ensure_masters` deletes every other warehouse
    without stock ledger (ERPNext's defaults), after clearing Stock Settings' default (the wizard's "Stores", whose
    Link blocked the delete on a fresh install). Stock Settings has no site-wide default gudang: it pointed every company at
    one BPT's, and other companies' users couldn't read Stock Settings (a Link outside their User Permissions). Stock only says how many cylinders are on site; passed, afkir or
    shipped is the Tabung LPG status. Stock Entry offers only Receipt and Issue. Gudang opens as a list
    (`default_view` Property Setter, `public/js/warehouse_list.js` hides the root folder).
  - `tutup_hari(plant_floor, tanggal)` posts one day once (`Stock Entry.bpt_tanggal`) from its Retest Tabung records:
    the day's cylinders received, consumables issued (`PEMAKAIAN`, sample rates). The scheduler closes every open day
    before today, oldest first; today stays open.
  - A spare-part Material Issue names its machine in `Stock Entry.bpt_workstation`.
- `bpt/pengiriman.py`: DO per tabung.
  - Delivery Note `bpt_tabung` (child **Tabung Dikirim**) must match the TBG-3KG qty, ship from the gudang, and every
    cylinder must be Siap Kirim.
  - Submit → Tabung `Beredar` + `do_terakhir`, DO Completed (nothing to bill). Cancel → back to Siap Kirim.
  - Tabung status: Siap Kirim (passed, `RetestTabung.after_insert`) → Beredar (shipped); Afkir.
- Downtime (`utils.catat_downtime`): a Workstation going into Problem or Maintenance stamps `bpt_mati_sejak`. Leaving it
  files a Downtime Entry. The twin shows the same status as down.
- **Whitelabel "PERTA PAS"** (PT Perta Solusi Energi), no Frappe/ERPNext/AutoERP names or logos in the UI. Settings,
  translations, icons, logos and the theme: `.claude/rules/brand.md`.
- **Asisten BPT**: a read-only Claude assistant (chat + voice, Indonesian), behind a floating button on every Desk page.
  It must never be able to write; four locks keep it that way. Tools, locks, reports and the twin camera:
  `.claude/rules/asisten.md`.
- DocTypes in `bpt/bpt/doctype/`, ported from `~/Desktop/gtm-os` (`lpg_02_schema.py`, `rbs_01_build.py`, `rbs_03_jejak.py`):
  - **Tabung LPG**.
  - **Retest Tabung**, named `RTB-.#######`. The controller derives status, plates and lane; `after_insert` updates the Tabung and publishes.
  - **Jejak Proses Tabung**, a child table of steps 1–18 (§7; a job class skips some, `rbs.TANPA`).
  - **Tabung Dikirim**, the Delivery Note's child table of shipped cylinders (`bpt/pengiriman.py`).
- Plant Floor and Workstation:
  - A factory is a Plant Floor; a station is a Workstation (`bpt_stasiun` 1–18).
  - Never set a Workstation `disabled`: ERPNext's status broadcast crashes on it. Use the status Off, Problem or Maintenance instead.
- Page `bpt_live` (`/desk/bpt-live`) → `public/js/bpt_live.bundle.js` → `public/js/bpt_live/twin.js` (`twin14.js` for
  SMD) and the map in `bpt_live/peta.js`. The bundle calls `doc_subscribe` on each visible BPT twice, 1.1 s apart,
  because subscribes are throttled.
- Navigation:
  - `desktop_icon/bpt.json` and `workspace_sidebar/bpt.json`. BPT Live is first in the sidebar because the icon opens the first item.
  - Workspace `bpt` and 3 number cards.
  - Keep those folders JSON-only; migrate parses every file in them. Editing that JSON by hand:
    `.claude/rules/frappe-json.md`.
- Every Select gets a leading blank option; otherwise a new doc gets the first option server-side.

## The twin

`twin.js` is generated from the standalone demo (`MotionClone/bpt-live/index.html`, not in this repo) by
`tools/port_twin.py`. **PT Sumedang Indah keeps the 14-station twin (Jesse 2026-10-21)**, `twin14.js`, generated
from `tools/bpt_live_14.html`. With 2 or more BPTs the page opens on a map of Indonesia, then a MOR, then a BPT.
Mount API, the map, the Desk layout, caching and the conveyor, operator and display rules: `.claude/rules/twin.md`.

Jesse's layout rules:
- **Sites and stations.** Eight sample BPTs, one per Pertamina MOR and one company each (`setup.SITUS`): MOR 1 PT
  Mebidangro Gas (MBD), 2 PT Patungraya Gas (PTR), 3 PT Sumedang Indah (SMD, the original), 4 PT Kedungsepur Gas (KDS),
  5 PT Gerbangkertosusila Gas (GKS), 6 PT Mahakam Gas (MHK), 7 PT Mamminasata Gas (MMS), 8 PT Ambon Manise Gas (AMB).
  The 18 stations of Panduan BPT 2025 §7 (`setup.STATIONS`) on the twin's existing building (`standard_relayout.md`):
  1 Membongkar dan Memuat Tabung, 2 Seleksi, 3 Evakuasi Gas, 4 Leakage Test, 5 Pelepasan Valve, 6 Test Valve Awal
  (bench, off the line), 7 Perbaikan Handguard dan Footring, 8 Uji Tekan (CAM 1), 9 Sandblasting, 10 Tebal Plat,
  11 Bagian Dalam, 12 Penimbangan (PERTA PAS, CAM 2), 13 Plat Balancer (gudang las), 14 Stamping, 15 Pengecatan dan
  Penyablonan, 16 Pasangan Valve, 17 Leakage Test Akhir, 18 Penimbangan Akhir · Uji Kualitas Cat.
- **What is real.** The cylinders on the conveyors are simulated. Plant, stations, status and daily totals come from records.

## Tools (`tools/`)

Playwright and sim scripts; what each one checks and needs (the Chromium build, the bench path, `bench start`):
`.claude/rules/tools.md`. `/run-checks` picks the ones a change needs.

## Status (2026-10-16; delete when done)

0. **Switch to Panduan BPT 2025 (Jesse approved the twin 2026-10-20).** Code, port (`twintest` passes), CLAUDE.md
   and the removal of `kembar_*`/`hapus_bpt` are done; backup `20261020_220215-bpt_localhost-database.sql.gz`.
   Left: the site still holds the 14-station records. Wipe them with `/private/tmp/claude-501/-Users-jesse-Desktop-bpt/1f940983-8da0-40d6-80f4-6118b83ed01a/scratchpad/wipe18.py` (a scratchpad file on Jesse's Mac only, not in the repo; every BPT's
   DATA CONTOH retests, cylinders, trails, stock, DOs, downtime and the 112 old Workstations; sets
   `bpt_operator_keliling` 0), then `migrate`, `seed_demo`, every `_check` (incl. `peran._check`),
   `node tools/peta_desk.mjs`, `node tools/asisten_desk.mjs` (its station question was written for 14 stations) and
   a look at BPT Live, a Retest Tabung and the Jejak Proses. After the reseed, SMD's 14-station twin shows
   18-station names (known gap in `.claude/rules/twin.md`).

1. **Jesse:**
   - Done 2026-10-16: site created, setup wizard completed, `seed_demo` run, migrate and build clean.
   - Add `127.0.0.1 bpt.localhost` to `/etc/hosts` (sudo). Node can't resolve `*.localhost` on macOS, so socket.io's
     auth fetch fails ("Unauthorized: TypeError: fetch failed") and the twin gets no live updates.
   - Done 2026-10-16: the Asisten BPT key, a workspace-scoped key, is in site config. Set a spend limit on that
     workspace in the Anthropic Console if you haven't.
2. **Then:**
   - Playwright checks in Desk:
     - the BPT icon opens BPT Live;
     - renaming a Workstation, or setting it to Problem, updates the twin live;
     - the KPIs equal the Retest Tabung counts;
     - leaving and coming back 5 times keeps one WebGL context;
     - no CSS bleeds into Desk;
     - `git -C ~/Desktop/autoerp-main status` stays clean.
   - Asisten BPT:
     - Done 2026-10-16: `_check`, including the reports, passes; real questions and a real report work on Haiku 5.5,
       with the prompt cache reading.
     - Jesse opens a downloaded `.pptx` in PowerPoint or Keynote to confirm the pie colours. macOS Quick Look draws pies
       in one colour.
     - Done 2026-10-16: `tools/asisten_desk.mjs` passes as Administrator and as `operator@sumedang.test`.
     - Jesse tests voice by hand in Chrome.
3. **Optional:**
   - Re-render both videos; they show the twin from before the audit fixes.
   - Replace the `autoerp-main` worktree with an independent clone of `main`.
   - Push this repo, only when asked.

History: the approved plan is `~/.claude/plans/https-www-youtube-com-watch-v-cv5rsflfps-unified-waterfall.md`.
