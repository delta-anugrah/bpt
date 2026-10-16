# CLAUDE.md

BPT = Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop. This repo is the `bpt` Frappe app: the BPT records
plus **BPT Live**, a 3D digital twin of a BPT, built for the PERTA PAS pitch to Pertamina. Every figure is sample data (DATA CONTOH).
It runs on a clean AutoERP (our ERPNext fork, branch `main`) in its own bench and site.

## Where things are

| Path | What |
|---|---|
| `~/Desktop/bpt` | This repo, the app code. Commit here. |
| `~/Desktop/bpt-bench` | The bench that runs it (not a git repo). Frappe `develop` 2231252; `apps/erpnext` → `~/Desktop/autoerp-main`, `apps/bpt` → this repo. Site `bpt.localhost` at http://bpt.localhost:8001 (socketio 9001, redis 11001/13001). |
| `~/Desktop/autoerp-main` | Detached worktree of AutoERP `main`; shares its git database with `~/Desktop/autoerp`. Read it, never edit it. |
| `~/Desktop/MotionClone/bpt-live/` | The standalone demo `index.html` (one file, three@0.160.0 from the CDN) and the pitch videos. |
| MariaDB 12.2.2 | 127.0.0.1:3307 via `/tmp/mariadb.sock`. Port 3306 on this Mac is an unrelated Oracle MySQL. |

## Rules

- **Never mix BPT with Palm Mill (sawit).** Someone else owns sawit. Don't touch `~/Desktop/frappe-bench`, `~/Desktop/autoerp`
  (branch `feat/palm-mill-module`), the sites `pks.localhost` and `autoerp.localhost`, or the crontab.
- BPT code goes only in this repo. Extend ERPNext through hooks, `bpt_` custom fields (`bpt/setup.py`) and our own DocTypes.
- No `developer_mode` on bpt.localhost; it would export ERPNext JSON into the `autoerp-main` worktree. DocType and workspace
  JSON is therefore edited by hand: bump `modified` on every edit, or migrate skips it.
- Jesse runs anything that asks for the MariaDB root password (`bench new-site`, `drop-site`) himself, in his own terminal.
- Indonesian UI only, no `__()`. Keep the twin's process story; fix bugs and wrong numbers only.

## Commands

From `~/Desktop/bpt-bench`:

```bash
bench start                                               # long-running; Jesse keeps it in a terminal tab
bench --site bpt.localhost migrate
bench build --app bpt
bench --site bpt.localhost execute bpt.setup.seed_demo    # sample BPT "PT Sumedang Indah"; idempotent
bench --site bpt.localhost browse --user Administrator    # logged-in browser for testing
```

From this repo: `python3 -m bpt.rbs` self-checks the RBS rules.

## App map

- `bpt/hooks.py`:
  - `after_install` and `after_migrate` → `setup.ensure_setup`.
  - `before_request` and `before_job` → `utils.relax_snapshot_isolation`. MariaDB 11.6+ raises error 1020, which Frappe shows as "Deadlock Occurred".
  - Workstation and Plant Floor `doc_events` publish the realtime event `bpt_twin`.
- `bpt/setup.py`:
  - `ensure_setup` adds the custom fields, the Workstation Types Otomatis/Manual and the "BPT User" permissions.
  - `seed_demo` creates the Plant Floor, 14 Workstations and about 7 days of retests, bulk-inserted.
- `bpt/rbs.py`: RBS rules ported from `~/Desktop/gtm-os/lib/lpg/retest.py`. Target 5,000 g; 50 g plates, at most 4; pass at
  4,950–5,050 g; reject above 10% expansion; retest every 5 years.
- `bpt/api.py`: `default_plant_floor`, `twin_snapshot(plant_floor)`, `find(q)`.
- DocTypes in `bpt/bpt/doctype/`, ported from `~/Desktop/gtm-os` (`lpg_02_schema.py`, `rbs_01_build.py`, `rbs_03_jejak.py`):
  - **Tabung LPG**.
  - **Retest Tabung**, named `RTB-.#######`. The controller derives status, plates and lane; `after_insert` updates the Tabung and publishes.
  - **Jejak Proses Tabung**, a child table of steps 1–14.
- Plant Floor and Workstation:
  - A factory is a Plant Floor; a station is a Workstation (`bpt_stasiun` 1–14).
  - Never set a Workstation `disabled`: ERPNext's status broadcast crashes on it. Use the status Off, Problem or Maintenance instead.
- Page `bpt_live` (`/desk/bpt-live`) → `public/js/bpt_live.bundle.js` → `public/js/bpt_live/twin.js`. The page calls
  `doc_subscribe` twice, 1.1 s apart, because subscribes are throttled.
- Navigation:
  - `desktop_icon/bpt.json` and `workspace_sidebar/bpt.json`. BPT Live is first in the sidebar because the icon opens the first item.
  - Workspace `bpt` and 3 number cards.
  - Keep those folders JSON-only; migrate parses every file in them.
- Every Select gets a leading blank option; otherwise a new doc gets the first option server-side.

## The twin

`twin.js` is generated. `python3 tools/port_twin.py` ports the standalone demo into it, adding the Shadow DOM, data mode
(from `twin_snapshot`) and escaping. Right now it reproduces `twin.js` byte for byte. Make changes in the standalone and
re-port; a hand edit to `twin.js` is lost on the next port.

Jesse's layout rules:
- **Site and stations.** One site, PT Sumedang Indah (SMD). 14 stations in this order:
  1 Pengosongan, 2 Uji Kebocoran, 3 Hidrostatik, 4 Fisik, 5 Cek Berat (PERTA PAS), 6 Plat + Las, 7 Lepas Katup, 8 Uji Katup,
  9 Seal Tape Katup, 10 Sandblast, 11 Cat, 12 Uji Kebocoran Ulang, 13 Tebal Cat, 14 Timbang.
  Stations 2 and 12 share one leak tester.
- **Conveyors and rejects.** Straight conveyors with 90° corners, as short as possible, with the line centred in produksi.
  Rejects leave at stations 3 and 5, each on its own short lane into one afkir cage. The cage never sits on a conveyor.
- **Operators.** One troli operator does every carry on one loop: PAS lanes T1–T4/OK → gudang las → start of line 2 →
  blast pallet → paint staging. 10 operators in total, never identified.
- **Display.** Auto stations are green `#7ef09b`, manual stations yellow `#ffd23f`. Pin labels start collapsed.
  There is no tracked-cylinder card.
- **What is real.** The cylinders on the conveyors are simulated. Plant, stations, status and daily totals come from records.

## Tools (`tools/`)

All of these use the Playwright Chromium in `~/Library/Caches/ms-playwright/chromium-1228`.

- `node probe.mjs [minutes]`: a headless sim run of the standalone on a fake clock. Reports errors, flow, queues, rejects and collisions.
- `node probe2.mjs`: checks hand-off jumps, counts along the line and truck loading.
- `node stills.mjs [prefix]`: close-up stills into `tools/out/`.
- `node rec.mjs [t]`: the frames for the 43 s voiceover film, or one still at t seconds. The ffmpeg line that adds the voiceover is in its header.
- `node twintest.mjs`: tests the built bundle outside Frappe (data mode, escaping, CSS isolation, pause/resume/dispose). Run `bench build --app bpt` first.
- `python3 port_twin.py`: see "The twin" above.

## Status (2026-10-16; delete when done)

1. **Jesse:**
   - In `~/Desktop/bpt-bench`, run `bench start` in one tab, then `bench new-site bpt.localhost --install-app erpnext --install-app bpt` in another.
   - Then run the setup wizard at http://bpt.localhost:8001: Bahasa Indonesia, Indonesia, IDR, Asia/Jakarta, company PT Sumedang Indah.
2. **Then:**
   - Run `seed_demo`, and check that migrate and build are clean.
   - Playwright checks in Desk:
     - the BPT icon opens BPT Live;
     - renaming a Workstation, or setting it to Problem, updates the twin live;
     - the KPIs equal the Retest Tabung counts;
     - leaving and coming back 5 times keeps one WebGL context;
     - no CSS bleeds into Desk;
     - `git -C ~/Desktop/autoerp-main status` stays clean.
3. **Optional:**
   - Re-render both videos; they show the twin from before the audit fixes.
   - Replace the `autoerp-main` worktree with an independent clone of `main`.
   - Push this repo, only when asked.

History: the approved plan is `~/.claude/plans/https-www-youtube-com-watch-v-cv5rsflfps-unified-waterfall.md`.
