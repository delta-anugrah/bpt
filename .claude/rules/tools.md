---
paths:
  - "tools/**"
---

# Tools (`tools/`)

Which of these to run for a change: the `/run-checks` skill. Run `npm ci` in `tools/` once (they use
`playwright-core`); their paths resolve from the script, so any working directory does.

All of these use the Playwright Chromium in `~/Library/Caches/ms-playwright/chromium-1228` (the Apple Silicon build,
started with `--use-angle=metal`, so macOS only). The path is hard-coded: `npx playwright-core install chromium`
installs the build of the pinned playwright-core (1.58.2), which may carry another number, so check the folder
name and symlink `chromium-1228` to it or fix the scripts.

Paths and values fixed to the original Mac: the bench at `~/Desktop/bpt-bench` (`asisten_desk`, `desk_crawl`,
`peta_desk`, `masuk.sh`; `desk_crawl` also reads `logs/bench-start.log` there, which must exist), the site `bpt.localhost` at
http://bpt.localhost:8001, the standalone demos under `~/Desktop/MotionClone` (`probe*`, `stills`, `rec`,
`spbe_*`) and `port_twin*.py` (see `twin.md`). On another machine, match them (symlinks, the same
ports) or fix the script.

- `node probe.mjs [minutes]`: a headless sim run of the standalone on a fake clock. Reports errors, flow, queues, rejects and collisions.
- `node probe2.mjs`: checks hand-off jumps, counts along the line and truck loading.
- `node spbe_probe.mjs [minutes]`: the same kind of run for SPBE Live, plus picking. It checks spacing, conservation (every
  cylinder accounted for), the reject lanes, trucks against each other and the deck, and writes stills to `out/spbe_*.jpg`.
- `node stills.mjs [prefix]`: close-up stills into `tools/out/`.
- `node rec.mjs [t]`: the frames for the 43 s voiceover film, or one still at t seconds. The ffmpeg line that adds the voiceover is in its header.
- `node spbe_rec.mjs [t …]`: the same for SPBE Live's ~30 s film (`out/spbe_frames/`), or stills at the given seconds.
- `node twintest.mjs`: tests the built bundle outside Frappe (data mode, escaping, CSS isolation, pause/resume/dispose,
  `perintah` camera commands). Run `bench build --app bpt` first.
- `node asisten_desk.mjs`: Asisten BPT end to end in real Desk; needs `bench start` and costs a few Haiku calls.
  - It logs in the way `bench browse` does, with a throwaway session it deletes at the end.
  - From a list page it asks "Sudah berapa tabung yang lewat stasiun 10 di PT Sumedang Indah hari ini?", then "masuk
    ke station nya", which must open BPT Live on station 10 (it expects "Sandblast", a 14-station name); a report's
    PDF must download through `unduh`; `buka_halaman` must land each jenis (a filtered list, a report with its dates,
    a form) with no dialog; and (2+ BPTs) "Tunjukkan MOR 3" must open the map.
  - It puts back the list and report settings (saved filters) Desk wrote for the user.
  - Set `USER_UJI=operator@sumedang.test` to run it as a plain BPT User.
- `node petatest.mjs`: tests the built BPT Live map/switcher outside Frappe with stubs (the registered list from
  `bpt/terdaftar.json` through the stubbed `bpt.api.peta`, Pertamina roles only; Indonesia → MOR → BPT → Peta →
  Indonesia, a MOR user kept in its MOR, Asisten moves with `bpt`, one BPT → no map, at most 2 WebGL canvases, the transition
  end open). Run `bench build --app bpt` first.
- `node peta_desk.mjs`: the roles in real Desk (needs `bench start`, no API calls): Pertamina from Indonesia through MOR 1
  into PT Mebidangro Gas and back, stock/DOs refused; `mor3` only MOR 3; Pemilik MBD straight into its BPT; Operator
  SMD; then every path the leak hunt found, replayed over HTTP as Pemilik SMD and Pertamina. Stills to
  `out/peta_desk_*.jpg`.
- `node asistentest.mjs`: tests the built Asisten panel outside Frappe with stubs (role gate, CSS and key isolation, history,
  errors, faked voice in and out, mute, BPT Live placement, phone width, map moves to `perintah`, `buka` to
  `route_options` + `set_route` after the answer). Run `bench build --app bpt` first.
- `node desk_crawl.mjs [user ...]`: every screen each role can reach in real Desk (needs `bench start`; read-only): every
  sidebar item, Saved Filters, the filter popover, the report view, the first record (every tab, its PDF), the new
  form where the user may create (never saved), every report and its PDF, Pencarian and Pemberitahuan. Fails on any
  API error, error dialog or alert, JS error, server traceback or new Error Log row; the list is in
  `out/desk_crawl.json`. Don't edit `.py` files while it runs: the dev server restarts and drops its requests.
- `node demo_tes.mjs`: load test of the live demo at https://demo-bpt.smagri.id (not the local bench): logs in as
  Administrator and the three `@example.test` logins with the passwords in the droplet's `~/bpt/akun-demo.txt` (read over
  `ssh autoerpprod`, never printed), opens BPT Live (three tabs at once), the lists, a Retest Tabung form, a Surat Jalan PDF
  and two Asisten questions (a few Haiku calls), and fails on 4xx/5xx, a JS error, an error dialog or a screen slower than
  15 s. Stills to `out/demo_*.jpg`. Record the droplet's RAM meanwhile (`deploy/droplet/README.md`).
- `python3.14 tools/mesin_tiruan.py --url <site> --kunci <key file> [--n 20] [--ulang 0.2] [--seed 1] [--terus --jeda 30] [--ca file] [--host name]`:
  a fake BPT machine (standard library only, no `bpt` import) that posts sample retests to `bpt.mesin.kirim`. The key
  file is what `bench --site <site> execute bpt.mesin.buat_mesin` wrote; the site needs `set-config bpt_mesin 1` while it
  runs (set it back to 0). `id_mesin` is `TIRUAN-<seed>-<nomor>`; a state file `<key file>.keadaan.json` carries the next
  number, so each run continues, and `--ulang 0.5` resends that fraction of the last run's new retests (answered
  `sudah`). Prints `baru/sudah/tolak` per kiriman; exit 1 on any `tolak` or HTTP other than 200, 2 on bad arguments or
  key file. It commits real rows: the docstring has the cleanup commands (only `TIRUAN` rows). On this Mac:
  `--url http://127.0.0.1:8001 --host bpt.localhost`. TLS is always verified.
- `tools/masuk.sh <email>`: opens BPT Live in your browser as a demo user (`bench browse --user` needs developer_mode).
- `python3 tools/desktop_icons.py`: regenerates the desktop icon tiles (needs the network, see `brand.md`).
- `python3 port_twin.py`: see `twin.md`.
- `python3 peta_satelit.py`: rebuilds the map's two satellite textures (`twin.md`). Its downloads (~125 MB) are cached in
  `tools/out/peta_data`, and NOAA's server sometimes answers 503; the script retries.
