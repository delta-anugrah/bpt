---
paths:
  - "tools/**"
---

# Tools (`tools/`)

Which of these to run for a change: the `/run-checks` skill. Run `npm ci` in `tools/` once (they use
`playwright-core`); their paths resolve from the script, so any working directory does.

All the browser tests use the Chromium build of the pinned playwright-core (1.58.2: `chromium-1208` in
`~/Library/Caches/ms-playwright`, installed by `npx playwright-core install chromium`), started with
`--use-angle=metal`, so macOS only. Env `BPT_CHROME` (a Chrome or Chromium executable) overrides it.

Paths and values fixed to the original Mac: the bench at `~/Desktop/bpt-bench` (`asisten_desk`, `desk_crawl`,
`peta_desk`, `masuk.sh`; `desk_crawl` also reads `logs/bench-start.log` there, which must exist; env `BPT_BENCH` and `CRAWL_SITE` change the bench and the site, `CRAWL_PORT` the web port, default 8001; `BPT_DOCKER=1` with `CRAWL_SITE=bpt-docker.localhost CRAWL_PORT=8090` crawls the local Docker stack, its Python in the backend container and only Error Log rows on the server's side, no bench log), the site `bpt.localhost` at
http://bpt.localhost:8001, the standalone demos under `~/Desktop/MotionClone` (`probe*`, `stills`, `rec`,
`spbe_*`) and `port_twin*.py` (see `twin.md`). On another machine, match them (symlinks, the same
ports) or fix the script.

Env `BPT_HOST_IP` (opt-in; `kendaraan_desk.mjs`, `desk_crawl.mjs` and the Playwright steps of `e2e_salinan.sh`, its
`crawl` included): Chromium gets `--host-resolver-rules=MAP *.localhost <ip>`, so `*.localhost:8001` reaches the bench
on that address while Host headers and cookies stay on the `.localhost` names. For when another dev stack holds
`127.0.0.1:8001` (spbe-gate's) and the bench listens on `*:8001`: `BPT_HOST_IP=<LAN IP>`, plus for `e2e_salinan.sh`
`WEB=http://<LAN IP>:8001` (`pc_tiruan.py` then accepts plain http to that address too). Unset, nothing changes. Known limit: socket.io's auth fetch (Frappe's
`realtime/middlewares/authenticate.js`) goes to the page's Origin, `http://bpt.localhost:8001`, which Node resolves to
127.0.0.1, i.e. the other stack: live updates stay dead meanwhile (`kendaraan_desk.mjs`'s two live steps fail), so run
those with the port free.

- `node probe.mjs [minutes]`: a headless sim run of the standalone on a fake clock. Reports errors, flow, queues, rejects and collisions.
- `node probe2.mjs`: checks hand-off jumps, counts along the line and truck loading.
- `node spbe_probe.mjs [minutes]`: the same kind of run for SPBE Live, plus picking. It checks spacing, conservation (every
  cylinder accounted for), the reject lanes, trucks against each other and the deck, and writes stills to `out/spbe_*.jpg`.
- `node stills.mjs [prefix]`: close-up stills into `tools/out/`.
- `node rec.mjs [t]`: the frames for the 43 s voiceover film, or one still at t seconds. The ffmpeg line that adds the voiceover is in its header.
- `node spbe_rec.mjs [t …]`: the same for SPBE Live's ~30 s film (`out/spbe_frames/`), or stills at the given seconds.
- `node twintest.mjs`: tests the built bundle outside Frappe (data mode, escaping, CSS isolation, pause/resume/dispose,
  `perintah` camera commands), plus station 16 (the seal tape pin, and in the plan view its spot inside the ruang
  ganti) and a `#peran` mode: records matched by `kunci`, not number (the sandblaster, the uji tekan, Sumedang's seal
  tape on station 16, a role the twin lacks ignored), with `perintah` still counting by record number. Prints
  `twintest ok` or `FAIL` and the failures, and sets the exit code. Run `bench build --app bpt` first.
- `node asisten_desk.mjs`: Asisten PERTA PAS end to end in real Desk; needs `bench start` and costs a few Haiku calls.
  - It logs in the way `bench browse` does, with a throwaway session it deletes at the end.
  - From a list page it asks "Sudah berapa tabung yang lewat stasiun 11 di PT Sumedang Indah hari ini?", then "masuk
    ke station nya", which must open BPT Live on station 11 (it expects "Sandblast", SMD's 18-station name; 10 before
    2026-10-29); a report's
    PDF must download through `unduh`; `buka_halaman` must land each jenis (a filtered list, a report with its dates,
    a form) with no dialog; and (2+ BPTs) "Tunjukkan MOR 3" must open the map.
  - It puts back the list and report settings (saved filters) Desk wrote for the user.
  - Set `USER_UJI=operator@sumedang.test` to run it as a plain BPT User.
- `node petatest.mjs`: tests the built BPT Live map/switcher outside Frappe with stubs (the registered list from
  `bpt/terdaftar.json` through the stubbed `bpt.api.peta`, Pertamina roles only; Indonesia → MOR → BPT → Peta →
  Indonesia, a MOR user kept in its MOR, Asisten moves with `bpt`, one BPT → no map, at most 2 WebGL canvases, the transition
  end open, the copy's "Data per" badge through a stubbed `frappe.call` of `bpt.api.status_salinan`: none outside a copy, `?salinan=HH:MM`, `&jeda=25` the warning;
  Bengkel Baru, Abel 2026-11-06: `?nyata=1` adds a real bengkel (`data_contoh` false) named like a registered BPT in other
  case and spacing, which must be one pin with no dot beside it, while map copies still read a sample BPT; `?nyata=hanya`
  (real bengkels only) must give no map copies; `?nonaktif=<kode>` deactivates that BPT: greyed pin and "Nonaktif" on its
  card, the badge on its twin only, gone on the map, never on a copy of it). A map copy's twin must show its own 19
  station names (`namaSendiri`); a MOR 3 copy reads MBD's snapshot as Pertamina, Sumedang's as a MOR 3 user. Sumedang's
  own twin must pin its 18 stations by role (7 Stamping, 11 Sandblast, 12 Tebal Plat, 13 Cek Bagian Dalam, 15 Pasang
  Katup, 18 Timbang Akhir). Four fast Kembali presses on a twin must go MOR, Indonesia, then Desk once; `?gagal=1`
  refuses `bpt.api.peta` (its stubbed `frappe.call` promise rejects, as after Frappe handled a 403): the mark lifts with
  "BPT Live belum bisa dimuat." and the next `tampil` asks again (Abel 2026-12-01). Run `bench build --app bpt` first.
- `node peta_desk.mjs`: the roles in real Desk (needs `bench start`, no API calls): Pertamina from Indonesia through MOR 1
  into PT Mebidangro Gas and back, stock/DOs refused; `mor3` only MOR 3 (every MOR 3 BPT of `setup.SITUS`, read with the bench's python), its search into PT KUWERA PANDU KARYA (a map copy until 2026-12-09, a sample BPT since; 19 stations,
  no station links; its retests may link) and into Ciayu's own twin (22 stations by its records, the furnace's `per_station` = that day's R4) and Ujung Berung's
own 14-station twin (BPT Petras Ujung Berung, pinned by its records' names: 7 Functional Test, 11 Stamping, 12
Paint Booth, 14 Leak Test Akhir; no map copy under its registered name PT PATRA TRADING UJUNG BERUNG); Pemilik MBD straight into its BPT; Operator SMD, whose twin must pin its 18 stations by number
  (7 Stamping, 11 Sandblast, 12 Tebal Plat, 15 Pasang Katup; twin14's built-in names equal SMD's records', so this passes
  before a reseed too); then every path the leak hunt found, replayed over HTTP as Pemilik SMD and Pertamina. Stills to
  `out/peta_desk_*.jpg`.
- `node spk_desk.mjs`: Surat Perintah Kerja in real Desk on bpt.localhost (mode tunggal; needs `bench start`, migrate,
  seed_demo; bench-made sessions like `bench browse`). A MOR 1 SPK (MBD) is made through bench first; then Pertamina
  fills a new SMD SPK and uploads its PDF through the Attach dialog (no public toggle; saved private with a 64-hex
  `sidik`, the PDF read only afterwards); `mor3` lists MOR 3's only; `pemilik.smd` lists and opens its own (read only),
  downloads its PDF (200), gets 403 on the MBD PDF, also after an `upload_file` with that bare `file_url` (refused),
  and its File list (`attached_to_doctype` SPK) shows its own SPK's file only; `operator.smd` has no SPK read in boot
  or sidebar item, its list API and its BPT's PDF answer 403, and `get_open_count` on the Alokasi row (with
  `items` naming SPK) returns no SPK count. Fails on any dialog, console error or 4xx/5xx of its pages. Deletes its SPKs (nomor
  `UJI-SPK-DESK…`), their files and sessions at the end. Stills to `out/spk_*.jpg`.
- `node panduantest.mjs`: Panduan's engine on stand-in pages that draw late (`panduantest.html`) and its missions' rules, at 1280
  and 390 px; no server, no build; jQuery and Bootstrap from `$BPT_BENCH/apps/frappe/node_modules`. About a minute.
- `node panduan_desk.mjs [user-part] [mission]`: every Panduan mission each account is offered (the demo users plus throwaway
  `@panduan.test` ones, deleted at the end; `CRAWL_SITE=<mode sumber site>` for the cloud's accounts), in real Desk at 1440 and
  390 px (`LEBAR=390` one width, `FOTO=1` a still per card, `GERAK=1` with animations): none ends in "Panduan terhenti", no card off
  the window or over the light, no saving request, no dialog or JS error. A mor3 run adds one RFID tag and removes it (the sample data has none). Needs `bench start`, a build and seed_demo.
- `node asistentest.mjs`: tests the built Asisten panel outside Frappe with stubs (gate: boot `bpt_asisten_topik`, `?topik=spbe` an SPBE-only user whose panel names no BPT,
  `?role=none` no topic and no button; `frappe.boot.bpt_asisten` off or missing = no button as on the copy, CSS and key isolation, history,
  errors, the answer's steps (first ticked, the current one pulsing, this request's only, cleared at the end), the round button (wave, arrow, cross), `tanya` sent with
  `messages`, `request_id`, `terbuka` and `layar` only, a report's preview (10 rows in the chat, every row in the click-to-enlarge modal), "download excel dan PDF-nya" downloading the last report with no `tanya` call, "buat laporan … terus download pdf" downloading once made, the typed report's PDF/Excel offer and a bare "iya" downloading both with no `tanya` call, "download pdf" after Percakapan baru refused, BPT Live placement, phone width, map moves to `perintah`, `buka` to
  `route_options` + `set_route` after the answer. The voice (Gemini Live, Jesse 2026-12-07): the test serves a fake `/assets/bpt/vendor/genai.js` and reads the bundled orb's `data-state`
  (the SDK hands its callbacks to `window.LIVE`, the test plays Google's side), Chromium's fake microphone, and stubs `bpt.suara.sesi`/`alat`/`pilihan`/`pilih`
  (`?sesi=error`, `?mic=tolak`, `?tunda=<ms>`): only a lone right-⌥ tap opens the panel talking, the token with the CSRF header and v1beta, 16 kHz PCM
  streamed, captions under the orb and in the thread (question, tool chip, answer), a tool relayed to `alat` and its record sent back, typed text going into
  the session, a second tap ending it, the spoken turn in the next typed history; a report bringing the thread back with the session on, `unduh_laporan`
  answered by the panel (the spoken answer as the report's `ringkasan`), camera moves and screens while talking, a cancelled call unanswered, an unknown tool's
  error, goAway's "Mulai lagi", the chat's last messages sent first into a new session, the end after 3 silent minutes (`DIAM`), the SPBE picked on
  a SPBE page's own select and sent back as `layar`, Tutup and Percakapan baru ending it, a typed "bacakan" asked by voice; no key, a denied microphone and plain http each say why in
  the chat. "Halo Perta": `?suara=1` (boot `bpt_asisten_suara`, `session.user`) shows the header's mic button, hidden without it; a
  second Chromium plays a `say` (Damayanti) "Halo Perta" on a loop through `--use-file-for-fake-audio-capture`: the 5 takes record
  themselves in the mic button's modal (a backdrop click keeps the recording), the optional name left empty and only the features go to
  `bpt.halo.simpan` (stubbed in the page, which names it "Suara 1"; a malformed server row is dropped, the first version's
  `bpt_halo:<user>` cleared), the list shows the Voice ID, Ganti nama renames it, Esc closes the modal, the next phrase calls
  `bpt.suara.sesi` once, the listener is off while talking, the modal's switch turns it off (starts nothing, stays off after a reload),
  Hapus asks first and deletes it (macOS only, `say`). The recording needs a running audio clock: on a Mac where headless Chromium's
  AudioContext stays at currentTime 0 the takes never arrive (main's version too, 2026-12-10). Voice picker (`suaraUji`, Abel
  2026-12-10): the modal's "Suara asisten" row (the site's voice first), the list with it ticked, ▶ playing a sample served from
  `bpt/public/audio/suara/` and stopping on a second press, a click picking it (`bpt.suara.pilih`, localStorage `uji_suara`),
  Kembali naming the new voice, Esc closing; no page error. Run `bench build --app bpt` first.
- `node halotest.mjs`: the Halo Perta engine (`public/js/asisten/halo.js`) in node, no browser, bench or build (macOS `say`,
  voice Damayanti): 5 takes as the enrollment, then 6 positives (alone, in a sentence, over noise) must each fire once and 12
  negatives, "Halo Pertamina" and "Halo Pertiwi" included, never.
- `node desk_crawl.mjs [user ...]` (default: Administrator, Pertamina, `mor3` and SMD's and MBD's owners and operators,
  no SPBE-only user; for an SPBE change pass `operator@chunur.test pemilik@sumedang.test`): every screen each role can reach in real Desk (needs `bench start`; read-only): every
  sidebar item, Saved Filters, the filter popover, the report view, the first record (every tab, its PDF), the new
  form where the user may create (never saved), every report and its PDF, Pencarian and Pemberitahuan. Fails on any
  API error, error dialog or alert, JS error, server traceback or new Error Log row; the list is in
  `out/desk_crawl.json`. Don't edit `.py` files while it runs: the dev server restarts and drops its requests.
  Users without a CRAWL_RAHASIA_FILE entry get a bench-made session (`login`, never /login), which sets
  `frappe.flags.bpt_sesi_bench`: the only way any user, Administrator included, skips its OTP on a copy or a cloud (`replikasi/akun.py`).
- `BPT_LT_SANDI=<password> node tools/uji_beban.mjs [users=10] [seconds=60]`: the main-screen load test, against the
  LOCAL Docker stack only (`make up`, http://bpt-docker.localhost:8090; it refuses any URL not `*.localhost`: the demo
  droplet shares its server with sawit production). Plain Node `fetch`, no `npm ci` or Chromium. Each virtual user signs
  in with its own session as one of `BPT_LT_AKUN` (comma-separated; default `lt-pertamina,lt-mor3,lt-pemilik,lt-operator`
  `@loadtest.invalid`, made by hand on the local site with one password, through the User form's "Peran & Akses" as
  System Manager: `lt-pertamina` Pertamina, `lt-mor3` Pertamina MOR with MOR 3, `lt-pemilik` Pemilik BPT of PT Sumedang
  Indah, `lt-operator` BPT User of PT Sumedang Indah's BPT), then loops a screen and 1-3 s of thinking: BPT
  Live (`api.peta` + `twin_snapshot`), Dasbor (`dasbor.data`), Rekap Harian (`query_report.run`), the Retest Tabung
  list (`reportview.get` + `get_count`), Data Kendaraan (`spbe.data`, Pertamina roles only); `BPT_LT_LAYAR` limits them
  (`bptLive,dasbor,rekap,retest,kendaraan`). Prints count, errors and p50/p95/max per call. Pair it with MariaDB's slow
  log to find the queries. The Retest Tabung list call sorts like Desk (the DocType's `waktu_baca desc`). 100 users at
  the compose's default sizes, 2026-11-19: v0.0.38 6.7 requests/s, median ~13 s (MariaDB's one core the limit); v0.0.39
  (`bpt/ingatan.py`, `peran.kondisi_situs`, `retest.INDEKS_DAFTAR`) 61 requests/s, medians 20-45 ms, p95 under 1 s. Run
  it twice after a restart (the first warms Frappe's and the screens' caches), with the laptop otherwise idle: an image
  build alongside cut the same code to 18 requests/s.
- `node demo_tes.mjs`: load test of the live demo at https://demo-bpt.smagri.id (not the local bench): logs in as
  Administrator and the three `@example.test` logins with the passwords in the demo droplet's `/opt/bpt/akun-demo.txt` (read over
  `ssh bptautodemo` as `deploy`, its owner, never printed; since 2026-12-02, before that `~/bpt` on `autoerpprod`), opens BPT Live (three tabs at once), the lists, a Retest Tabung form, a Surat Jalan PDF
  and two Asisten questions (a few Haiku calls), and fails on 4xx/5xx, a JS error, an error dialog or a screen slower than
  15 s. Stills to `out/demo_*.jpg`. Record the droplet's RAM meanwhile (`deploy/droplet/README.md`).
- `node kendaraan_desk.mjs`: Data Kendaraan in real Desk (needs `bench start` with socketio and seed_demo's users; Phase 4
  Task 3). bpt.localhost is tunggal, where `spbe.kirim` is refused, so it fills SPBE-UJI1 (MOR 1) and SPBE-UJI3 (MOR 3)
  with `bench execute bpt.spbe.isi_uji` (rows stay). Pertamina's SPBE
  sidebar carries Kunjungan Truk (`data-kendaraan`). Pertamina picks SPBE-UJI3: a visit stored meanwhile shows within
  5 s without a reload, then reads "Selesai" after `isi_uji(perbarui=1)`; the columns AMT (third, isi_uji's
  "Ujang Ma'ruf" as text), Status (fifth) and Durasi (eighth, in minutes); env `CRAWL_SITE` names another tunggal site
  (default bpt.localhost), `KENDARAAN_NAV_MS` raises the 30 s navigation timeout on a loaded machine; mor3 lists MOR 3 only and `spbe.data` for
  SPBE-UJI1 is empty; CNR's operator (`operator@chunur.test`, needs CNR seeded) has it in the SPBE menu and lists only the gate
  row linked to its SPBE site (it fills SPBE-UJI-CNR and links it to PT Chunur when no gate row is; committed,
  rows stay), and `spbe.data` for SPBE-UJI3 is empty; a gate photo on CNR's newest visit (`spbe_live._foto`, 2026-12-21):
  mor3 sees its Foto masuk thumbnail and the "Simulasi" pill, CNR's owner the pill and no image; the MBD owner (BPT only) has it in no menu and lands back on the Desk home; on
  cloud.localhost (migrated; env `CLOUD_SITE` names another sumber site) as Administrator the Bengkel
  page's toolbar "Tambah PC SPBE" shows the SPBE field (closed with Batal, nothing made) and "Daftar SPBE" its "SPBE (lokasi)" pick (closed, nothing made); a BPT's Tambah PC sits in its PT view, `bengkel_dua_desk.mjs`.
  Fails on a dialog, JS error or 4xx/5xx (but the owner's). Stills `out/kendaraan_*.jpg`; last line `kendaraan_desk: lulus`.
- `node kejadian_desk.mjs` (2026-12-29): page `kejadian-gate` in real Desk (`bench start` with socketio, seed_demo; env `CRAWL_SITE`, `BPT_PORT`, `BPT_BENCH`, `KEJADIAN_OUT`, `DESK_NAV_MS` the page load limit in ms, default 60000, also read by `pantau_desk` and `pemantau_desk`). Fills SPBE-UJI3 and PT Chunur's test SPBE with `kejadian.isi_uji` (deletes their events first; rows stay). Stills `kejadian-*.png` only with `KEJADIAN_OUT` set; last line `kejadian_desk: lulus`.
- `node pantau_desk.mjs` (2026-12-30): page `pantau-spbe` in real Desk (same needs and env as `kejadian_desk`, `PANTAU_OUT`). Fills SPBE-UJI3 with `kejadian.isi_uji` (deletes its events first) and `spbe.isi_uji`; rows stay. It clears its own call limit between parts (a script clicks faster than 120 a minute). Stills `pantau-*.png`; last line `pantau_desk: lulus`.
- `node pemantau_desk.mjs` (2026-12-30): the role Pemantau SPBE from start to end (same needs as `pantau_desk`, tunggal): made on the User form with one picked SPBE, its one tile, SPBE's whole menu with every item opened (no error, no button that writes), the same figures as ours without the flags and devices, an event and its photo, a download, a live event, every write, BPT and Developer screen and other SPBE refused, and nothing left once the SPBE is taken away. Commits a throwaway account and the site "SPBE Uji Pemantau" and removes them. About 3 minutes; stills `pemantau-*.png`; last line `pemantau_desk: lulus`.
- `node wajah_desk.mjs` (2026-12-30): page `wajah-gagal` in real Desk (`bench start`, seed_demo; env `CRAWL_SITE` a `*.localhost` tunggal or test cloud site, `BPT_PORT`, `BPT_BENCH`, `WAJAH_OUT`). Fills SPBE-UJI3 and SPBE-UJI1 with `wajah_gagal.isi_uji` (their old rows go first; the new ones stay), switches Setelan Akses `wajah_gagal` for Pertamina MOR on and puts it back. Last line `wajah_desk: lulus`.
- `node hapus_desk.mjs` (2026-12-24): deleting SPBE data in real Desk on a tunggal dev site with seed_demo's users
  (`CRAWL_SITE`, `HAPUS_PORT`): the checkboxes on Data Kendaraan, Master SPBE and Dokumen SPA/LO as Administrator, none as
  mor3 (its own call 403), a revoked PC deleted from the list while a living one is refused, a whole SPBE after its code is
  typed, a gate row and a whole site (ZZPL, with its stations and PT) from their lists (2026-12-27), two ticked refused, the list
  Filter button only for our team. Commits a throwaway SPBE ZZPWH and site "PT ZZPWH Lokasi" and removes them. Stills `out/hapus_*.jpg`; last line `hapus_desk: lulus`.
- `node dokumen_desk.mjs`: the page `dokumen-spa-lo` in real Desk (2026-12-15/16; needs `bench start`, seed_demo's users and a gate
  row linked to PT Chunur, made once with `bench execute bpt.spbe.isi_uji`, see its header). As pertamina, mor3 and pemilik.smd:
  the list, Buat an LO through the dialog (the toolbar's "Buat SPA/LO", `.buat`; a row is found by `.nomor[data-nomor]`,
  since `<wbr>` splits the number's text), Ubah with a reason (a too-short one stays open), the Riwayat dialog, Ubah of the
  vehicle, Batalkan with a reason; no raw code on the page or Desk's `dokumen-spbe` list and form; mor3 is offered no MOR 1
  SPBE. Then (2026-12-22) as mor3 Import Excel's Unduh template (2026-12-29), then the import of an xlsx it generates with the bench's openpyxl (one ready LO, one with an unknown company: preview counts and mapping, the result, the search box finding the draft, Lengkapi turning it Belum dipakai; both cancelled at the end). First (2026-12-17) as mor3 the three Master SPBE sidebar items: each opens `master-spbe?tab=`, titles the browser tab and is the one active item; the one SPBE tile (no Dokumen SPA LO tile) opens SPBE Live, whose sidebar leads to SPA/LO. Fails on a dialog, JS error or 4xx/5xx. Stills `out/dokumen_*.jpg`; last line `dokumen_desk: lulus`.
- `node cctv_desk.mjs`: the page `cctv-gate` in real Desk (2026-12-20) on a mode sumber dev site (`CRAWL_SITE`, default
  cloud2.localhost, served on `CRAWL_PORT`, default 8037, e.g. `bench serve --port 8037`; `BPT_BENCH` its bench), no seed:
  `bpt.cctv._uji_akun` commits a System Manager, an SPBE User on the site's SPBE Plant Floor and the gate row UJBS, `_uji_hapus`
  removes them at the end; bench sessions, no OTP. Needs site config `bpt_cctv_url` pointing where nothing listens (e.g.
  `http://127.0.0.1:18888`) and `bpt_cctv_kamera` `{"UJBS": ["gate"]}`. The test adds a second SPBE to the list (one alone opens by itself, `satu_desk.mjs`). The viewer sees UJBS and "Pilih SPBE dulu untuk melihat
  kameranya." with no black stage or toolbar (2026-12-25), both shown on a pick:
  "Menghubungkan..." and "Kamera tidak terjangkau" with "Coba lagi" (UJBS's test PC SPBE online, `cctv._uji_pc_desk`); with
  that PC offline "PC SPBE sedang tidak terhubung. Terakhir terhubung ..." with no connecting and no "Coba lagi", then online again
  the page's 30 s re-check connects by itself (up to 45 s waited); with no PC "PC SPBE belum terpasang di SPBE ini."; the
  SPBE User's `/desk/cctv-gate` goes back to `/desk`. Serve the bench with `--noreload` while other work edits `.py` files
  (the reloader dropped the test's first request, 2026-12-21).
  Ignores 4xx on `/assets/frappe|erpnext/dist/*.css` (a bench sharing another bench's frappe) and `bpt.halo.daftar` (no voice
  key). The Fiori look's extras (the Langsung status, the Memperbarui badge, Layar penuh) are not checked here; they were
  checked by hand against a local HLS stream (2026-12-21). Stills `out/cctv_*.jpg`; last line `cctv_desk: lulus`.
  `node cctv_desk.mjs --url-saja` (2026-12-21) only prints the page's address with a bench session of the System Manager `_uji_akun` made (for the real-camera test below; no browser, no cleanup). `node cctv_desk.mjs --lokal` (2026-12-21) runs against `cctv_lokal.sh naik`'s chain (`bpt_cctv_url` then names a live
  relay, the same `http://127.0.0.1:18888`) and first checks, by curl and ffprobe: the relay answers 401 to no token, a token
  for another camera or SPBE, an expired one (1 s, `cctv._tiket_uji`), a valid one in `?jwt=` or `?token=`, a valid Bearer
  on a media playlist without its HLS session, and a live session once its token's `exp` passed; a session secret on another path gets 401; the PC refuses a read without or with a wrong password and serves the relay user. Then in Chromium and
  Playwright's WebKit (`npx playwright-core install webkit` once) the video plays (currentTime grows) and the camera has no
  reader within `CCTV_LEPAS_S` (default 75: MediaMTX v1.22.1 keeps an HLS session 30-40 s after its last request, then the
  10 s close-afters; ~65 s measured). During playback the test sets site config `bpt_cctv_berlaku_uji` 75 (removed in a
  `finally`): for 105 s the shown video plays at least 3 s in every 5 s (its currentTime growth summed across the page's
  player swaps, at least two; each new HLS session restarts its own timeline), no "Kamera tidak terjangkau". In Chromium
  the first renewal's warm-up player is refused (a routed 401 on its playlist, and every playlist for 3 s after): the page
  must ask again 8-13 s later (its 10 s retry; without it the next try is the regular renewal, 15 s here). Last it stops the fake camera (`cctv_lokal.sh kamera-mati`) and the page shows
  "Kamera tidak terjangkau"; the base cases follow. Run `turun` and `naik` before running it again.
- `tools/cctv_lokal.sh naik|turun|kamera-mati|status` (2026-12-21, LOCAL TEST ONLY): the gate CCTV chain on this machine, in one
  `mktemp -d` folder (its path in `$TMPDIR/bpt-cctv-lokal.dir`): downloads MediaMTX v1.22.1 and checks its SHA-256, renders
  `deploy/live/pc.yml.j2` and `relay.yml.j2` (jinja2 with Ansible's `trim_blocks` and `to_json`, through `uv`; the relay's
  password as an argon2id hash, `argon2-cffi`), and starts a fake camera (ffmpeg `testsrc2` in HEVC published into a "camera"
  MediaMTX on 127.0.0.1:18554 with a user and password, its API on 127.0.0.1:19997 to count readers), the "PC" on
  127.0.0.1:8554 (transcode to H.264) and the "relay" (HLS on 127.0.0.1:18888, JWT against `CCTV_JWKS`, default
  `http://127.0.0.1:8037/api/method/bpt.cctv.jwks`; CORS for `CCTV_ORIGIN`, default `http://cloud2.localhost:8037`). MediaMTX
  sends no Host header, so serve the bench with its site pinned: `bench --site cloud2.localhost serve --port 8037`. `turun`
  stops exactly the recorded PIDs (checked to still be MediaMTX) and keeps the folder; `kamera-mati` stops only the camera.
  Needs ffmpeg (libx265, libx264), curl, uv, nc.
  `naik --kamera-asli` (2026-12-21, manual, never in `/run-checks`): the REAL gate camera instead of the fake one, for a first look at the
  whole chain from the Mac. No fake camera: the camera is reached through an SSH tunnel the person opens in another terminal
  (`ssh -o ExitOnForwardFailure=yes -N -L 18554:10.43.0.10:554 pc-spbe-01`; the script never runs ssh). `naik` checks that 127.0.0.1:18554 listens (else a
  message with that exact command), asks for the camera's admin code with a hidden prompt (bash `read -s`, from the terminal or
  stdin, never argv, env or a log), builds `kamera_url` = `rtsp://admin:<code, percent-encoded>@127.0.0.1:18554/Streaming/Channels/102`
  and renders it into the PC config (`pc.yml`, 0600 in the 0700 work folder); MediaMTX pulls the camera itself, its info log never
  prints the URL (also not on a 401, checked) and ffmpeg reads the PC's own path without it. After start it pulls the camera once
  through the PC (`ffprobe rtsp://127.0.0.1:8554/kamera`) and warns on no answer (tunnel, camera off), but a 401 (wrong code) ends the chain. `turun` stops the
  PC and the relay and deletes `pc.yml` (the only file holding the code). `kamera-mati` and `cctv_desk.mjs --lokal` are for the fake camera.
  A wrong code stops everything at the first 401 in the PC's log (the probe is killed, the chain taken down, `pc.yml` deleted, an
  Indonesian message says not to retry repeatedly: a camera may lock its account after a few wrong codes; MediaMTX itself would
  retry an on-demand source about every 5 s while a reader waits). A failure or Ctrl-C after `pc.yml` exists does the same (an EXIT
  trap in `naik`); closing the terminal window may leave `pc.yml` until `turun`. While the chain runs, any local process can read the
  raw camera at `rtsp://127.0.0.1:8554/kamera` with no password (the PC template's `any` user, from `listen_ip` 127.0.0.1): fine
  on a personal Mac for a short test, then `turun`. The first pull through VPN, tunnel and camera may exceed the PC's 10 s
  `sourceOnDemandStartTimeout`: "Kamera tidak terjangkau" once, then "Coba lagi".
  Copy-paste sequence for Abel's Mac (rewritten 2026-12-26 for `bpt-bench` after the old `bpt-bench-pembaruan` was deleted; not
  run since; the Mac must be on the Headscale VPN, `pc-spbe-01` is `100.64.0.1` in `~/.ssh/config`). `bpt-bench`'s `apps/bpt` is
  the `bpt` checkout, so put the branch to test there. One-time bench prep, with `make dev` not running and `cloud2.localhost` not
  used by another session (it already holds the CCTV keys, so the two `set-config` lines `naik` prints are a no-op):
  ```
  cd ~/Desktop/Projects/pertamina/bpt-bench
  redis-server config/redis_cache.conf --daemonize yes
  redis-server config/redis_queue.conf --daemonize yes
  bench --site cloud2.localhost migrate
  bench build --app bpt
  bench --site cloud2.localhost execute bpt.cctv._uji_akun # the System Manager cek-cctv-desk-sm@contoh.test and the gate row UJBS
  ```
  Then, each in its own terminal, in this order:
  ```
  ssh -o ExitOnForwardFailure=yes -N -L 18554:10.43.0.10:554 pc-spbe-01
  ```
  ```
  cd ~/Desktop/Projects/pertamina/bpt-bench && bench --site cloud2.localhost serve --port 8037
  ```
  ```
  cd ~/Desktop/Projects/pertamina/bpt && tools/cctv_lokal.sh naik --kamera-asli
  ```
  (a real terminal tab, not a `!` command: the prompt is hidden; type the code from the camera's sticker; wait for `kamera: OK`; on
  the 401 message check the code before running it again) and then, from the repo, the page's address signed in as that System
  Manager (a bench session, no OTP; the bench is named by `BPT_BENCH`):
  ```
  BPT_BENCH=~/Desktop/Projects/pertamina/bpt-bench node tools/cctv_desk.mjs --url-saja
  ```
  Open the printed `http://cloud2.localhost:8037/desk/cctv-gate?sid=...` in Chrome (it signs that browser in as the viewer), pick
  UJBS and wait up to about 25 s ("Menghubungkan..."); "Coba lagi" once if the camera was slow. When done:
  ```
  cd ~/Desktop/Projects/pertamina/bpt && tools/cctv_lokal.sh turun
  cd ~/Desktop/Projects/pertamina/bpt-bench && bench --site cloud2.localhost execute bpt.cctv._uji_hapus
  redis-cli -p 13001 shutdown nosave; redis-cli -p 11001 shutdown nosave
  ```
  then Ctrl-C the ssh tunnel and the `bench serve`. Not covered by any automatic check: the bench prep, the real camera, the tunnel.
- `node pelanggan_desk.mjs` (2026-12-27): Tambah Pelanggan in real Desk as SMD's operator: add, the same name refused, Ubah, deactivate, the name on a new
  Surat Jalan; MBD and Pertamina shut out, Desk's own save and title lookup refused, a phone. Needs migrate, seed_demo and a bench on this branch;
  env `BPT_BENCH`, `CRAWL_SITE`, `BPT_PORT`. Commits and removes "ZZ Uji …" customers.
- `node master_desk.mjs`: the page `master-spbe` in real Desk (2026-12-17; needs `bench start` and seed_demo's users). As mor3:
  each list opened by its sidebar item (one active `.active-sidebar` item); Tambah a company, a vehicle and two active crews of that company through the dialogs (no truck field), the truck's
  empty Riwayat tag; Tambah Data's wizard (an empty name refused inline, a new company, one truck, one AMT, the summary, one save, all three listed) and the search box (a plate typed without spaces finds only it, a made-up text the "Tidak ada ... yang cocok" line); as pertamina: MOR 3 listed with no Tambah, Tambah Data or Ubah. No raw code on the page; deletes its rows at
  the end. Every list has its Dibuat column; the MOR filter shows for pertamina, not for mor3. Fails on a dialog, JS error or 4xx/5xx. Stills `out/master_*.jpg`; last line `master_desk: lulus`.
- `node satu_desk.mjs`: no filter with one choice, in real Desk (Abel 2026-12-28; needs `bench start` and seed_demo's users; about a minute). As SMD's and CNR's operator, SMD's owner, mor3 and pertamina: each list, report and page with a BPT, SPBE, MOR, company or
  gudang filter shows it only when boot `bpt_satu` holds no single choice for it; Stock Ledger still has its company; a link's filter on a field left out is in the filter list; CCTV Gate (its list faked) opens the only SPBE by itself. Read-only. Last line `satu_desk: lulus`.
- `node unduh_desk.mjs`: the Unduh button and table scroll in real Desk (Abel 2026-12-23; `bench start`, a tunggal site with seed_demo's users and SPBE data). As mor3 and Administrator at 1280, 768 and 390 px: button on screen, page no wider than the window, a wide table scrolls in its own box with a sticky header, Excel and PDF download, no "driver"/"pengemudi" on screen; Data Kendaraan asks a period first; Rekap Harian and Status Stasiun download from their Unduh menu, and at 2400 px their columns fill the table's width. Env `WEB`, `CRAWL_SITE`, `BPT_BENCH`, `BPT_CHROME`, `UNDUH_USER`, `UNDUH_HALAMAN` (comma lists, to run parts side by side). Stills `out/unduh_*.png`; last line `unduh_desk: lulus`. Kejadian Gate's and Pantau SPBE's (tested as Administrator only) buttons need `kejadian.isi_uji` on SPBE-UJI3 first.
- `node ikon_desk.mjs` (needs `bench start`, the assets built and seed_demo's users; env `WEB`, `IKON_USER`, `IKON_HALAMAN` narrows the pages): every labelled Desk button has one icon that adds no text and cuts no label, at 1440 and
  390 px, dialogs of Dokumen SPA/LO and Master SPBE included (`brand.md`, Icons on buttons). Stills `out/ikon_*.png`; last line `ikon_desk: lulus`.
- `node tanggal_desk.mjs` (Abel 2026-12-27; `bench start`, seed_demo; reads only): the one date picker on Laporan SPBE, Dasbor
  Proses, Rekap Harian, Buat SPA/LO's Datetime and the SPK form, light, dark and at 390 px (`PUTARAN=1|2|3` one of them, about a
  minute each, all three may run at once): Monday first, Indonesian month, nothing cut, equal insets, opening it leaves the value alone, the chosen day marked and readable,
  the keys, Escape leaves the dialog open. Env `BPT_BENCH`, `BPT_PORT` (default 8001), `BPT_CHROME`; `OUT=<folder>` keeps pictures; last line `tanggal OK`.
- `node fiori_desk.mjs`: the SPBE, BPT and Developer screens in their Fiori look (Abel 2026-12-19, BPT's 2026-12-20, Developer's 2026-12-25; needs `bench
  start` and seed_demo's users; env `CRAWL_SITE`, `BPT_PORT`, `BPT_BENCH`, `LAYAR=<name,...>`, `LEBAR=<w,...>`, `TUNGGU_MS`).
  Thirty-one screens (master-spbe's three lists, dokumen-spa-lo as mor3 and as pertamina, data-kendaraan, kejadian-gate, wajah-gagal,
  laporan-spbe, spbe-live, SPBE's Plant Floor, Workstation and Downtime lists; BPT's dasbor-proses, Rekap Harian,
  Status Stasiun, Retest Tabung's list and a form, Alokasi's report grid, SPK, Workstation, Stock Entry and DO lists;
  Developer's Setelan Kamera, Baca Kamera, Uji Model, Retest Demo, Setelan Akses, Kunci API and Pantau SPBE;
  BPT Live and Desk home as the controls) at 1440, 1024, 768 and 390 px. `cctv-gate` is not among them (it needs a mode
  sumber site): `cctv_desk` covers it, with no layout check; `bengkel`, `bengkel-rilis` and `pengguna-bengkel` run only by name, `LAYAR=bengkel,bengkel-rilis,pengguna-bengkel CRAWL_SITE=<sumber site>`. Fails on
  `body.bpt-fiori` missing (or present on BPT Live or Desk home), a page wider than the window outside a `.fio-gulir` box,
  overlapping visible text, text cut off by its own box (both judged on the part of a box its overflow-clipping ancestors leave visible; Frappe's placeholder over an empty Select and list cells scrolling under Frappe's sticky right column don't count, nor Setelan Akses' switches under its sticky save bar), a control spilling out of its card (not that page's role strip, which scrolls sideways on a phone), a Frappe dialog, a JS
  error (a TypeError, ReferenceError or SyntaxError Frappe only logged counts too) or a 5xx. At 1440 also: each Master
  SPBE list marks only its own sidebar item and `bpt.master.kode_dari` suggests the expected codes; on dokumen-spa-lo the
  Status filter opens the `.fio-pilihan` list with its search box visible (5 options; every list has one since 2026-12-25), typing "belum dipakai" and Enter sets
  it and turns it blue, the toolbar's "Buat SPA/LO" opens a centred dialog with the generated placeholders ("Pilih
  SPBE", "Ketik nomor dokumen"), and Jenis opens its list inside the dialog, Escape closing the list only. Stills
  `out/fiori/<screen>-<width>.png` (plus `dokumen-filter-1440.png`, `dokumen-dropdown-1440.png`); last line `fiori_desk: lulus`.
- `node spbe_live_desk.mjs`: SPBE Live in real Desk (Abel 2026-11-30; needs `bench start` and seed_demo's users, CNR
  seeded; env `BPT_BENCH`, `CRAWL_SITE`, `BPT_PORT` (default 8001; `dokumen_desk`, `master_desk` and `kendaraan_desk` too)): Pertamina has the SPBE icon, its SPBE sidebar holds the SPBE pages and the Gate SPBE list (no Plant Floor or stations), the page opens on the map ("Pengawasan SPBE"), a show with `route_options` null keeps it, a MOR 3 pin dives into the twin under the PERTA PAS mark and the mark lifts, and
  `?plant_floor=` opens the twin with CNR's name, its pins G1, G2, 1-7, T with no name until a hover (station 3 shows Pengisian); 30 simulated
  minutes through the twin's `_langkah` must keep the loaded count growing every 5 minutes (no deadlock) and pass 600, with no unsealed cylinder on a load line (`_uji().tanpaSegel`) at most 1 % empties past filling (`stat.kosongLewat`, the held empty's release valve) and the fill operators turning under 20 rad per loaded cylinder (`stat.putarIsi`: no spinning; `SPBE_JEJAK=1` prints the state every 5 minutes);
  at least 5 trucks through the gate with in and out within 2; the 7 KPI cards (the last the tank in kg), the Gate panel and the scale panel show figures; three fast Kembali presses on the twin leave SPBE Live; Pertamina's Desk home is grouped BPT (BPT, Laporan, Alokasi) and SPBE
  (the one SPBE tile), the MBD owner's has no headings, each home greets ("Selamat …") and, where the user has one, the SPBE
  card shows its figure (stills `out/beranda_*.jpg`); CNR's operator gets SPBE Live first in SPBE, its own SPBE's twin at once with no map or picker, a Kembali that leaves SPBE Live, a home card that names no CCTV, a Plant Floor list with no Jenis filter or BPT wording, and Laporan SPBE on its one SPBE; the MBD owner (BPT only)
  no SPBE icon and lands back on the Desk home; `/desk/laporan-spbe` as Pertamina and CNR's operator (in the SPBE menu, DATA CONTOH, at least 7 rows, CNR's only for
  the operator, ditimbang = tolak + diisi and dimuat = diisi - bocor on every row, a chart), the MBD owner no SPBE sidebar, no Laporan SPBE page and a 403
  on `bpt.spbe_laporan.data`. Fails on a dialog, JS error or 4xx/5xx. Stills `out/spbe_live_*.jpg`, `out/laporan_spbe_*.jpg`; last line
  `spbe_live_desk: lulus`. Its UJBS steps (2026-12-21, real trucks, `twin.md`) as Administrator: "Simulasi truk" Truk
  bongkar, the truck drives in, parks and survives a reload, `spbe_live.tutup_simulasi(now+200 s)` and it drives out,
  then Truk muat, "Hapus data simulasi" with its confirm leaves 0 simulated visits; CNR's operator sees no Simulasi bar.
  SPBE Ujung Berung's `?tata=ujb` site look (`twin.md`) has no layout check yet.
- `node bengkel_dua_desk.mjs`: the Bengkel page's one-PT-two-sites screens (2026-12-17; needs `bench start` and `cloud.localhost`, mode sumber and
  migrated; env `CRAWL_SITE`, `BPT_PORT`, `BPT_BENCH`; Administrator by `bpt_sesi_bench`, no OTP). Makes a throwaway PT
  (PT Uji Dua Lokasi, UJ2, BPT UJ2B and its owner) through the bench; on `/desk/bengkel` (the PT list, Abel 2026-12-18) its row opens the PT view
  `?pt=<Company>`, whose BPT section has "Tambah SPBE";
  its dialog is prefilled (kode UJ2S, the BPT's coordinates, kota, wilayah, MOR 3 and Max read-only, a bad kode refused in the
  browser), Buat makes the SPBE, the owner dialog opens with `akun_lama` ticked and the PT owner's e-mail, the PC step is skipped,
  the PT view shows both sections and no Tambah button, the list row shows both sites, a Paket change
  asks first ("No" keeps Max), Nonaktifkan on the SPBE section names that site, only that section turns Nonaktif (the owner stays
  enabled, the BPT's `bpt_nonaktif` stays 0), Aktifkan lagi (text "Pemilik PT tetap aktif."); before Tambah SPBE the one-site
  Nonaktifkan text (owner stops too) is read and cancelled. `*.localhost` sites only. Deletes what it made (also before the run and on failure; its
  Log Replikasi rows stay, the count is printed); fails on a dialog, JS error or
  4xx/5xx. Stills `out/bengkel_dua_*.jpg`; last line `bengkel_dua_desk: lulus`.
- `node rilis_desk.mjs`: the Lokasi page's Rilis PC SPBE tab (`?tab=rilis`) with 42 releases (Abel 2026-12-23; needs `bench start` and
  a mode sumber `*.localhost` site; env `CRAWL_SITE`, `BPT_PORT`, `BPT_BENCH`, `BPT_CHROME`). The page's reads are answered
  by the test, so nothing is stored but Administrator's session (deleted at the end). Checks the folded list, the toggle, the
  status filter, the version search, each status's buttons, Tarik's confirm (No), the update window's dialog, the Atur and Ambil rilis dropdowns and that
  nothing is wider than the screen at 1440 and 390 px. Stills `out/rilis_*.jpg`; last line `rilis_desk: lulus`.
- `node profil_desk.mjs`: the short profile form (`user.js` `ringkas`, Abel 2026-12-20) as pertamina, mor3, SMD's owner
  and operator and CNR's operator (tabs, Pengaturan holding Change Password alone, no comments, timeline, side panel or
  Reset items), then 14 hidden screens (User list, another user, Comment, Version, User Permission, Workspace, ...) must
  land on the Desk home, two typed as a URL and the rest through Desk's router, and the search bar's option builders offer
  none (judged after the bar's own `deduplicate`, where `blokir.bundle.js` drops blocked screens); Administrator keeps
  the full form. Needs a tunggal site (`BPT_PORT`, default 8001), `bench start` and seed_demo's users (`pertamina@contoh.test`,
  `mor3@contoh.test`, `pemilik@sumedang.test`, `operator@sumedang.test`, `operator@chunur.test`); `BPT_CHROME` picks the
  browser. Env `CRAWL_SITE` (default bpt.localhost), `BPT_BENCH`, `PROFIL_MS` (every wait, default 90 s; 300000 on a busy dev server). Stills
  `out/profil_*.jpg`; last line `profil_desk: lulus`.
- `node developer_desk.mjs`: the Developer menu in real Desk (Abel 2026-11-19), on a site of any mode (its `HARAP`
  table): tunggal with seed_demo's users, `cloud.localhost` (sumber) or `onprem.localhost` (salinan); env `CRAWL_SITE`
  default bpt.localhost, `BPT_PORT` default 8001, `DEVELOPER_NAV_MS` raises the 60 s navigation timeout; sessions carry
  `bpt_sesi_bench`, so no OTP. As Administrator: the Developer icon and the mode's sidebar (Akun and Sistem in every mode; tunggal
  also Perusahaan (Paket), Pantau SPBE, Kamera, Demo; sumber Bengkel page, Perangkat, Perusahaan (Paket), Pantau SPBE, Kamera; salinan Replikasi), no Company in the BPT
  sidebar, no System or Users sidebar, no Bengkel in Pengguna; /desk/setelan-kamera is the sidebar's active item and shows the status box and its buttons (Simulasi salah baca in tunggal only, never clicked)
  (salinan: one "not in this mode" line, no button), Tes kirim ke grup answers an alert (never a dialog),
  clicked only where Telegram is not set up (a configured site would really post to the group); a value saved on the
  form is what `baca_manual._angka` reads (the site's own `batas_menit` put back after; not on the copy); /desk/kunci-api lists six keys as set or empty, never a whole key from site config, has Tes semua (not clicked: real
  provider calls; `kunci_api._check` fakes them), and typing in its
  dialog sends no request (Frappe's password strength check is off; nothing is saved); /desk/setelan-akses (tunggal and sumber)
  opens on Per peran (9 roles, SPBE User's switches, a click moves the count and the save bar and back), then Semua peran shows the matrix (28 feature rows x 13 columns of checkboxes, 7 Paket Max chips, the locked columns
  not editable, the "Kembalikan bawaan" and "Simpan" buttons; on sumber with a copy connected 2 rows are locked "diisi di server Pertamina",
  none elsewhere: cloud.localhost's own config holds `bpt_replikasi_klien`), nothing is saved; /desk/uji-model shows one price-tagged
  card per Setelan Kamera model, and Baca without an image answers "Pilih gambar dulu." with no model call (a real
  read costs: `uji_model._check` fakes the models); every
  Developer link opens with no dialog and its URL stays on its own path (a refused page lands on /desk since
  2026-12-01); the desktop tile opens the first link. A user without System Manager (the SMD
  owner, a cloud owner, a copy's Pertamina user without a temporary password): no icon or sidebar, `status` 403.
  Run it with `PYTHONPATH` set when the bench serves another checkout (its Python helper imports `bpt`). On the local
  Docker stack: `BPT_DOCKER=1 CRAWL_SITE=bpt-docker.localhost BPT_PORT=8090` (the helper runs in the backend
  container). Stills `out/developer_*.jpg`; last line `developer_desk: lulus`.
- `python3.14 tools/spbe_tiruan.py --url <site> --kunci <key file> [--host name] [--gerbang-file f] [--n 3] [--perbarui]
  [--ulang] [--basi] [--lama] [--seed 1] [--ca pem]`: a fake PC SPBE (standard library only, self-contained) posting
  to `bpt.spbe.kirim` on the cloud: per visit a `perusahaan` (name with `&` and a quote), a `kendaraan`, a `dokumen`
  and a `visit` IN_SITE with `driver_name` "Ujang Ma'ruf"; `--perbarui` adds the visit COMPLETED; `--lama` adds an `awak`
  (with a name, of the visit's company: stored since 2026-12-22, `baru`) and an old sender's `bongkar` per visit
  (answered `sudah`, nothing stored; contract section 11);
  `--ulang` resends the last run (`sudah`); `--basi`
  resends the last run's first visit IN_SITE with a higher `seq` (after a `--perbarui` run: `sudah`, Review Focus 1).
  `<key file>.sertifikat` goes as `X-BPT-Sertifikat`; state in `<key file>.keadaan.json`. Key and certificate from an
  activated PC (`pc_tiruan.py`) or `bench --site cloud.localhost execute bpt.spbe.siapkan_uji --kwargs "{'kode':
  'UJI-SPBE1', 'mor': 'MOR 3', 'keluar': '<new file>'}"` (mode sumber, `sumber.cek_gerbang_boleh`; after
  `perangkat._uji_siapkan` its row and SPBE are listed for `_uji_bersihkan`). Exit 1 on a `tolak` or HTTP other than
  200 or a malformed answer, 2 on bad arguments. `seq` is epoch seconds (rising across runs; the DocTypes' `seq`
  is a Long Int).
- `tools/ca_replikasi.sh init|server|klien|cabut|crl|uji|sidik|periksa` (P4): the PRIVATE CA behind the real nginx mTLS
  gate (unlike `ca_dev.sh`, with an `openssl ca` database, so it revokes and publishes a CRL). Folder (0700, keys 0600,
  never inside a git repo): `ca.{key,crt}` (CN `BPT Replikasi CA`, 825 days, pathlen 0), `server-<host>.{key,crt}`
  (serverAuth, SAN DNS only), `klien-<cn>.{key,crt}` (clientAuth; prints its `sidik`), `crl.pem` (365 days: `crl`
  re-issues it, `cabut` revokes then re-issues), all EC P-256 with both key identifiers, leaves 365 days (both were
  90/30 before Abel 2026-11-07: one renewal a year; the cloud's `sidik` list still revokes at once). `uji` makes the
  negative-test fixtures (`klien-kedaluwarsa`, `klien-dicabut`, `liar/` with another CA's `klien-liar`), needed by
  `uji_gerbang.sh`: on the production folder (`~/bpt-ca`, kept 0700) run it only for the droplet check
  (`deploy/droplet/README.md`, Gerbang replikasi step 6). It revokes `klien-dicabut` in that CA's `crl.pem`, so on the
  droplet the `dicabut` check fails until `nginx-bpt.sh ganti-crl` has published that CRL. `periksa <new scratch folder>` is the self-test (ends `periksa: lulus`). It refuses an
  existing `ca.key`, an existing leaf and a name outside `[a-z0-9.-]`. Keep `ca.key` off the server. It is now
  sourced by `ca_perangkat.sh` (its dispatcher runs only when executed; `siapkan_ca`/`buat_ca <cn> [pathlen]` and the
  `[sub_ca_ext]` section are for it): keep its function names stable.
- `tools/ca_perangkat.sh root|turunan|crl|uji|sidik` (integrasi lokasi, Fase 1): the device CA, OFFLINE (folder 0700,
  never in git). `<folder>/root/` (CN `PERTA PAS Perangkat Root CA`, pathlen 1, 3650 days) and `<folder>/turunan/` (CN
  `PERTA PAS Perangkat CA 1`, `CA:true, pathlen:0`, 730 days, signed by the root's `openssl ca`), each an
  `ca_replikasi.sh` CA folder; leaves 90 days, CRLs 365. Three files leave the folder: `bpt_ca_perangkat.pem` (0600:
  the intermediate's key as unencrypted PKCS#8, then its certificate, then the root's; the cloud's signer bundle, site
  config `bpt_ca_perangkat`), `perangkat-rantai.crt` and `perangkat-crl.pem` (root CRL + intermediate CRL) for nginx.
  The root key never leaves the offline folder. `crl` re-issues both CRLs; `uji` adds `turunan/klien-uji.*` and the
  negative fixtures (`klien-kedaluwarsa`, `klien-dicabut`, `liar/`); `root` and `turunan` refuse an existing key.
  Ceremony and deployment: `deploy/droplet/README.md`, CA perangkat.
- `tools/uji_ca_perangkat.sh <new scratch folder>`: the self-test of `ca_perangkat.sh` (chain, pathlen 0 enforced,
  nginx's view with CRLs on every level, bundle format and modes, CRL re-issue, `sidik`, refusals). Ends
  `uji_ca_perangkat: lulus`.
- `tools/nginx_lokal.sh naik <ca folder> [--gema] [--izin <cidr>] [--perangkat <device ca folder>]` / `turun` (P4, LOCAL TEST ONLY): the real nginx gate
  in Docker (container `bpt-nginx-uji`, `nginx:$NGINX_VERSI-alpine`, the version is one variable at the top), config from
  `deploy/nginx/render.py`. Replication on `127.0.0.1:${PORT:-8443}` (server name `localhost`), the main vhost on plain
  HTTP `127.0.0.1:${PORT_UTAMA:-8444}` (stands in for Cloudflare), upstream `http://host.docker.internal:8001` with Host
  `cloud.localhost` (env `HULU` and `SITUS` override both for another bench or site, e.g. `HULU=http://host.docker.internal:8023
  SITUS=cloud2.localhost`), or nginx's internal echo with `--gema` (no bench needed). A missing `server-localhost.*` is issued
  with `ca_replikasi.sh server`, a missing `gerbang` secret generated; include files (and `pemeliharaan.html`, copied from `deploy/nginx/`) go to `<ca folder>/nginx/`. The
  allowlist and `cloudflare.conf` default to the Docker gateway address the container sees (printed). Runs `nginx -t` in
  a throwaway container first. Needs Docker Desktop running. `uji-kosong <ca folder>` proves the gate fails closed:
  with an empty `replikasi-gerbang.conf` (it holds `set $bpt_gerbang "<48 hex>";`) `nginx -t` must refuse (scratch copy).
  `--perangkat <folder>` (a `ca_perangkat.sh` folder with `turunan` made; integrasi-lokasi Task 1.2c) adds the device host
  on `127.0.0.1:${PORT_PERANGKAT:-8445}` (server name `localhost`, the replication folder's `server-localhost.*` as
  `perangkat-server.*`, `perangkat-rantai.crt` and `perangkat-crl.pem` copied in, upstream the bench or, with `--gema`, the
  echo). Its secret is `<folder>/gerbang_perangkat` (48 hex, 0600, generated when missing), written into `perangkat-gerbang.conf`
  as `set $bpt_gerbang_perangkat "<48 hex>";`. `uji-kosong ... --perangkat` also proves an empty `perangkat-gerbang.conf` fails
  `nginx -t` (`unknown "bpt_gerbang_perangkat" variable`): two `ok     gerbang-kosong` lines. Running `ca_replikasi.sh uji` after
  `naik` revokes `klien-dicabut` in the CRL: run `naik` again so the container holds the new `crl.pem`. The same goes for
  `ca_perangkat.sh uji` or `crl` after `naik`: they rewrite `perangkat-crl.pem`, so `naik` again.
- `tools/uji_gerbang_perangkat.sh <base-url> <ca folder> <device ca folder> [--tanpa-batas]` (Task 1.2c; `uji_gerbang_mesin.sh`
  until 2026-11-17): the device host's
  nginx checks, echo upstream only in Phase 1 (`naik --gema --perangkat`; Phase 2 extends it for the real flow). Proves:
  `aktivasi` passes without a certificate (fixed upstream path, no certificate header, the secret in
  `X-BPT-Gerbang-Perangkat`); the other methods it tests (its list `BERSERTIFIKAT`: `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen`, `spbe.tarik_master`, `spbe.cari`, `spbe.daftar_tag`, `spbe.gi`, `spbe.unggah_foto`, `kejadian.terima`, `wajah_gagal.terima`, `lapor`, `perpanjang`, `unduh`; all sixteen,
  `retest.kirim` and `kamera.unggah` included, on their `/api/v1` path, read from `render.py` `JALUR_V1`, each reaching its own method) are 403 without one and pass with `klien-uji` (header set, `Authorization`
  forwarded); forged `X-BPT-Sertifikat`/`X-BPT-Gerbang-Perangkat`/`X-BPT-IP`/`X-BPT-Gerbang`/`X-Forwarded-For` are overwritten
  or emptied; a certificate of another CA (device CA's `liar` and the replication CA's), expired or revoked is 400 (on
  `aktivasi` and `lapor`); TLS 1.2 fails (curl 35); every other path (suffix, trailing slash, encoded or dotted, v2, a replication
  method, the removed `bpt.mesin.kirim`) is 404 and `%6capor` is matched but proxied as the fixed `lapor`; a `cmd`/`sid` query field is 404; GET/PUT
  on `lapor` 403; a 2 MB body 413; the rate limits give a 429 (`aktivasi` 12 parallel, `lapor` 60 parallel). Run it at
  most once a minute: `aktivasi` allows 6 requests a minute and the functional checks spend 5 of them. Ends
  `uji_gerbang_perangkat: semua lulus` (exit 1 on a failure, 2 on usage); never prints the secret. Fixtures: a
  `ca_replikasi.sh init` + `klien <f> onprem` folder, and `ca_perangkat.sh root`, `turunan`, `uji` on a device folder.
  Its header checks read nginx's echo, so it passes only behind `naik --gema`; behind the bench (`naik` without
  `--gema`) every non-echo check still passes and the 16 echo checks fail by design (Task 2.3c, 2026-11-14); the
  real flow behind the bench is `uji_perangkat.sh`. `deploy/ansible/uji/periksa-app.sh` reruns the non-echo checks
  (expired certificate, other paths, `cmd`/`sid`, GET/PUT, 2 MB, TLS 1.2 vs 1.3, 429), and that Desk's
  `bpt.perangkat.tambah` on the main vhost reaches the app (403, not 404), on the Ansible test VM, where the
  device host shares port 443 with Desk; the echo checks stay here. With a 7th argument (`uji/vm.sh`'s `klien-desk`,
  a test client CA standing in for Cloudflare's origin-pull CA) it sends that certificate to Desk and checks that a
  visit without it, or with a device certificate, gets 400; it runs `bpt-pantau` once and expects no certificate or
  CRL alert. Docker on the VM goes through sudo (deploy is not in the docker group). It needs a curl built on OpenSSL (`brew install
  curl`, `CURL` overrides it; exit 2 otherwise): that server is TLS 1.3 only, which macOS's curl cannot speak.
- `python3.14 tools/pc_tiruan.py aktivasi|lapor|perpanjang|siap|retest|unggah|unduh --url U [--ca PEM] [--gerbang-file G --host H] ...`
  (integrasi-lokasi Phase 2, Task 2.3c): a fake site PC, standard library plus the `openssl` binary (env `OPENSSL`,
  default `/opt/homebrew/bin/openssl`) for an EC P-256 key and its CSR (`-subj /CN=pc`; the key written by openssl into
  a 0600 file made first, never on argv). `aktivasi --jenis BPT|SPBE --kode-file F --dir D` posts contract 2.1
  (`versi_agen` 1.0.0) and writes into D (made 0700; a non-empty one refused, exit 2) six files, each 0600 and new
  (`O_CREAT|O_EXCL|O_NOFOLLOW`): `kunci.pem`, `sertifikat.pem`, `rantai.pem`, `klien.pem` (leaf + intermediate),
  `token` (`key:secret`), `nama`; prints `aktif <nama> <jenis>`; a refused call drops the key, so D can be reused.
  `lapor --dir D` prints `perpanjang <true|false> waktu_server <iso>`. `perpanjang --dir D` writes the new key, leaf,
  chain and klien.pem as `*.baru` and renames them over the old ones only after a 200; prints `diperpanjang <iso>`.
  `siap [--tunggu 90]` posts an empty aktivasi every 10 s until it answers 417 (past the gate and the CA: the bench
  caches site config up to 60 s). Two modes: through nginx (`--url https://localhost:8445 --ca <rep>/ca.crt`, the
  client certificate presented over TLS) or straight to the bench (`--url http://127.0.0.1:8001 --host
  cloud.localhost --gerbang-file G`: `X-BPT-Gerbang-Perangkat` from the file and the PC's own leaf as `X-BPT-Sertifikat`).
  An HTTP error prints `gagal <status> <first _server_messages text>`, exit 1. Never prints the token, a key, a CSR
  or the code; never follows a redirect. A PC BPT's data doors (jalur retest, 2026-12-03, e2e check 13): `retest --dir D
  --json F` posts the JSON list in F to `bpt.retest.kirim` and prints `<hasil> <id_mesin> <nama or alasan>` per item
  (exit 1 on a `tolak`); `unggah --dir D --id-mesin X --stasiun N --berkas F` posts one photo to `bpt.kamera.unggah`
  (multipart, part `berkas`) and prints `<hasil> [alasan]`. The release door (site PC updates, 2026-12-20): `unduh --dir D
  --versi X.Y.Z --keluar F [--lanjut]` POSTs `bpt.perangkat.unduh` into F (`--lanjut` sends `Range: bytes=<size of F>-`
  and appends a 206) and prints `unduh <status> <size> <sha256>` of the whole file. Run by hand 2026-12-20 through the
  nginx device host: 200 and 206 gave the bundle's SHA-256, another version 409, no client certificate 403.
- `tools/uji_perangkat.sh <rep folder> <per folder>` (Task 2.3c): the PC flow over real HTTP through the device host
  to the cloud bench. Fixtures, each its own call: `mktemp -d`, `ca_replikasi.sh init <S>/rep`, `server <S>/rep
  localhost`, `ca_perangkat.sh root <S>/per`, `turunan <S>/per`; Docker running; `nginx_lokal.sh naik <S>/rep
  --perangkat <S>/per` (bench upstream, not `--gema`); `bench start`. Steps: `siapkan` (`perangkat._uji_siapkan`:
  the cloud's `bpt_ca_perangkat`, `bpt_perangkat_gerbang` from `<per>/gerbang_perangkat`, the old values to
  `<per>/uji_perangkat_lama.json`; counters cleared), `siap`, `pc bpt` (`_uji_tambah SMD BPT`, aktivasi, the six
  files 0600), `replay` (the spent code: 403), `balapan` (one code, two aktivasi at once: one wins, one 403, one
  account; it found the deadlock fixed in `perangkat._aktivasi`), `lapor` (`perpanjang false`), `perpanjang` (409,
  no `*.baru` left), `perpanjang 200` (the PC BPT row's `sertifikat_sampai` moved 10 days ahead with
  `frappe.db.set_value`: `lapor` says `perpanjang true`, `pc_tiruan.py perpanjang` prints `diperpanjang`, no `*.baru`,
  a new `sertifikat.pem`, the six files 0600, the next `lapor` on the new leaf says `perpanjang false`), `spbe` (a SPBE PC on
  the test SPBE `UJI-SPBE`, which `_uji_tambah UJI-SPBE SPBE` makes when missing and lists in
  `<per>/uji_perangkat_spbe`: one `perusahaan` event through `spbe.kirim` is 200 `baru`, the resend `sudah`, an
  empty batch 417 "Parameter tidak valid."), `silang` (the PC BPT token with the
  SPBE certificate: 403, audit `perangkat:sidik`), `tanpa cert` (403 from nginx), `jenis lain` (a BPT code as
  SPBE: 403, then as BPT: ok), `cabut` (`bench execute bpt.perangkat.cabut`: Dicabut, `lapor` 401), `bersihkan` (`_uji_bersihkan`: the listed PC rows and their accounts, then the listed test SPBEs and the
  SPBE data stored for them, the test SPBEs' `bpt_spbe_*` counters (`bpt_spbe_batas:spbe-uji-*`,
  `bpt_spbe_harian:UJI-*` only: a shared cloud's real caps stay), the old config back; also on EXIT). Since jalur
  retest E1 `_uji_bersihkan` also deletes a test PC BPT's retests (key `<pc account>:...`), their Files and the
  `UJI-` cylinders no other retest references (`_uji_hapus_retest`, `UJI_TABUNG`). `perangkat._uji_retest(id_mesin)`
  (read only) answers a test PC's retest with its trail and each File's SHA-256 for agen-lokasi's
  `tests/integrasi/test_pc_bpt_lokal.py` (a PC BPT end to end through this device host: real run loop, fake nexio,
  dummy scale, `Perakit.lengkapi`; steps in agen-lokasi's README, Tes).
  nginx lets aktivasi through 6 a minute (burst 5), so the script spaces its activations 11 s
  apart (about 3 minutes in all); leave a minute between runs. Last line `uji_perangkat: semua lulus`, exit 1 on a
  failure, 2 on usage; never prints a secret. The bench helpers (`perangkat._uji_siapkan`, `_uji_tambah`,
  `_uji_massal` (N BPT + M SPBE PCs into a new 0700 folder for the load test, see replikasi.md Site PCs),
  `_uji_bersihkan`, `_uji_retest`, never whitelisted) refuse unless `sumber.cek_gerbang_boleh` passes and the real `bpt_mode` is
  sumber.
- `tools/uji_gerbang.sh <base-url> <ca folder> [--gema] [--utama <url>] [--host <name>] [--klien <cn>] [--tanpa-batas]
  [--ip <addr>] [--izin]` (P4): the gate's negative and header checks against any base URL (local or the droplet): no
  certificate, another CA, expired, revoked (400 each), TLS 1.2 (curl 35), other paths incl. encoded and dotted (404),
  a `cmd` or `sid` query field in any case or percent-encoding (404), PUT/DELETE/POST on `tarik` and GET on `alokasi`
  and `spk` (403), 3 MB body on `alokasi` (413), 13 MB on `spk` (413; its own limit is 12m), with `--gema` 3 MB on
  `spk` (200), 40 parallel requests (a 429; `--tanpa-batas` skips it), with `--gema` the headers the
  upstream sees and the copy's own GET/POST still passing with their query, and with `--utama` the main vhost
  (replication (`bpt.replikasi.sumber.*` only: Desk's own `replikasi.akun`/`akun_pemilik` must not answer 404, `utama-desk`, 2026-12-02) and device paths 404 (`bpt.perangkat.aktivasi`/`lapor`/`perpanjang`/`unduh`; the Bengkel page's `perangkat.tambah` and `cabut` must not, `utama-desk`, 2026-12-07), `/?cmd=bpt.replikasi.sumber…` in any spelling (`%73umber`, `sumbe%72`, an encoded dot; the regex lets `cmd=bpt.replikasi.akun…` and `akun_pemilik…` through, only their path form is probed)/`bpt.perangkat…`/`bpt.spbe…` 404, `Authorization` 403, with `--gema` every
  `X-BPT-*` empty and `X-Forwarded-For` = `CF-Connecting-IP`). `--izin` runs only the allowlist checks (403 on a gate
  path, an unknown path and a `cmd` query; after `nginx_lokal.sh naik ... --izin 192.0.2.1/32`). A base URL on 127.0.0.1 is sent as `localhost` (the local server
  certificate's name). One line per check, exit 1 on any failure. Local run:
  `tools/nginx_lokal.sh naik <f> --gema && tools/uji_gerbang.sh https://127.0.0.1:8443 <f> --gema --utama http://127.0.0.1:8444`.
- `tools/situs_dev.sh buat|hapus <name>.localhost` (Abel 2026-11-29, DEV ONLY, the developer runs it): `bench new-site`
  (erpnext, `--mariadb-user-host-login-scope='%'`) or `drop-site` (after typing the name again) on the bench's pinned
  MariaDB, the root password read from the bench's `chmod 600` `.env` (`MARIADB_ROOT_PASSWORD`) and passed as
  `--db-root-password` (visible in `ps` while it runs). Refuses a name not ending in `.localhost`, a `hapus` of
  bpt.localhost, an `.env` without the password or not 600/400, a site whose database is not 127.0.0.1:3307. For the
  e2e pair below (`/setup-bench` section 6).
- `tools/ca_dev.sh <folder>`, `python3.14 tools/gerbang_dev.py ...`, `tools/e2e_salinan.sh siapkan|uji <folder>`: the
  two-site replication test (P3 Task 13), DEV ONLY. `ca_dev.sh` makes a throwaway CA, a server certificate for
  `localhost` and a client certificate `onprem` (EC P-256, both key identifiers: Python 3.13+ refuses a certificate
  without an Authority Key Identifier), keys and the gate secret `gerbang` 0600, prints the client certificate's
  SHA-256 (`sidik`); it refuses a folder inside a git repo or an existing CA. `gerbang_dev.py` stands in for nginx
  (stdlib only): listens on 127.0.0.1 only, TLS with a client certificate from that CA required, forwards only
  `/api/method/bpt.replikasi.sumber.<tarik|ringkasan|daftar|ambil|alokasi|spk>` to `--ke` with `--host` (a body
  above `BODY_MAKS` 2 MB is 413, `BODY_MAKS_METODE` 12 MB for `spk`, like nginx), overwrites
  `X-BPT-Gerbang`, `X-BPT-Sertifikat` (escaped PEM) and `X-BPT-IP` (the peer) and drops `X-Forwarded-*`,
  `X-Real-IP`, `Cookie` (like nginx's `Cookie ""`) and every other `X-BPT-*`. `e2e_salinan.sh` needs two sites made by the developer (`bench new-site`
  needs the MariaDB root password; `--db-host 127.0.0.1 --db-port 3307`, how: `/setup-bench` section 6):
  `cloud.localhost` (bpt_mode sumber) and `onprem.localhost` (salinan), erpnext, the wizard WITHOUT a user
  (Administrator only: its user gets every role, and the cloud, which `siapkan` connects to the copy through `bpt_replikasi_klien`, refuses Pertamina's roles whatever their `login` switch says), then bpt (env `CLOUD`, `ONPREM`, `BPT_BENCH`, `WEB`, `PORT`). `siapkan` (once): disables both schedulers
  (only the script runs `putaran`), cloud `seed_demo(days=1)` when empty, `log.isi_awal`, `buat_klien` (token in the
  folder), the cloud's gate and client config, SMD's stock day closed (so a DO ships), the copy's `bpt_salinan_*`.
  `uji` starts its own gate and runs the twelve checks (1-7, 9-13; check 8, the machine path, was removed 2026-11-17
  and `MULAI=8` starts at 9), stopping at the first failure (exit 1): initial load with equal
  counts and a clean 35-day `cocokkan`; a Workstation status, a Workstation Type rename (and back) and a DO submit and
  cancel follow; a deleted retest is archived; an Alokasi edit reaches the cloud with its `modified` unchanged; gate
  down gives Gagal with a ~60 s backoff and recovery; an owner on the copy and a Pertamina user on the cloud (roles
  by SQL, with a no-role control sign-in first; deleted afterwards) are refused; BPT Live on the copy as an Admin
  Pertamina (temporary password, OTP from the stored secret, `ganti_sandi` 417 on a wrong old password) shows "Data
  per HH:MM" and no Asisten button, no JS error (Playwright; still `e2e_bpt_live.png` in the folder). Checks 10 and 11 set the cloud's
  device config with `perangkat._uji_siapkan` (`bpt_ca_perangkat`, `bpt_perangkat_gerbang`) from `<folder>/per` (made
  when missing with `ca_perangkat.sh root` + `turunan`, plus its 0600 gate secret `gerbang_perangkat`) and post to
  `$WEB` (the bench) directly, in `dev` and `nginx` mode alike (the device host is `uji_perangkat.sh`'s); the device
  config is set on the dev cloud only for them. Checks 9 and 10 switch Setelan Akses `otp` off for Pemilik BPT and BPT
  User first (`AKSES_OTP_MATI`, the default since 2026-12-20; the rows found go to `<folder>/akses_otp.json` and
  `AKSES_KEMBALI` puts them back, also on failure and before the next run). Check 9, the cloud's accounts (spec §7.2): an SMD owner
  (`peran.atur`, temporary password from `akun.beri_sandi_sementara` through a 0600 file) signs in by password alone
  (200, no `tmp_id`), changes the password in Desk's dialog, opens
  `/desk/pengguna-bengkel` with no dialog; through `akun_pemilik` it makes an SMD operator and its temporary password,
  the operator signs in the same way in its own browser context and `get_list` Retest Tabung holds SMD only;
  `simpan_user` with MBD's Plant Floor is a 403 and makes no user; the owner's changed password signs it in again;
  `/login`'s forgot-password (the operator, an unknown address)
  answers 200 with the Indonesian refusal in the button and no dialog. Then `otp` on for Pemilik BPT: the owner's open
  password session ends, its password alone passes step 1 (200, `tmp_id`) but shows no QR and makes no session, the
  operator still signs in by password. The three accounts go at the end (also on failure, and before the run).
  Check 10, Bengkel Baru (Abel 2026-11-06): a throwaway developer (System Manager, temporary password, its password and OTP
  key kept in a 0600 file `bengkel_e2e.json` in the folder) signs in by QR + OTP and on `/desk/bengkel` registers the
  first registered PT that is no bengkel yet (picked in the Autocomplete; a random `Q…` abbreviation typed, the code
  follows), types its owner's temporary password (the secret dialog shows it back and ignores Esc) and skips the
  wizard's PC step; the owner signs in by the typed password alone (`otp` off), changes it, gets no Bengkel page and a 403
  from `bengkel.daftar`, and makes an operator through `akun_pemilik`. Then (Task 2.3c; the device config from
  `_uji_siapkan`) "Tambah PC" on the bengkel's card, jenis BPT (the default), "Buat kode": the code is read from `.bpt-rahasia
  input` with `.bpt-rahasia img.qr` visible, written by the test process to `<folder>/kode10` (0600), and after Tutup
  it is gone from the DOM, `frappe.last_response` and `frappe.last_request`; `pc_tiruan.py aktivasi` (bench mode,
  `<folder>/pc10`): the card's PC reads Aktif and "Lapor terakhir belum pernah"; `pc_tiruan.py lapor`: the heartbeat shows
  ("Antrian 0"); "Cabut" confirmed: the PC reads Dicabut (still `e2e_bengkel_pc.png`) and its next
  `pc_tiruan.py lapor` is refused (no retest is posted since 2026-11-17). The cloud holds the Plant Floor
  (`bpt_data_contoh` 0), 19 Workstations and the linked Alokasi row, `putaran`, the copy holds them. A second, live PC
  (`_uji_tambah <abbr> BPT`, `<folder>/pc10b`) activates and reports (`lapor`) with its account enabled;
  the developer signs in again (password + OTP) and clicks Nonaktifkan: the card reads Nonaktif (chip), owner, operator and
  both PC accounts are disabled with no session (the live one marked `bpt_nonaktif_bengkel`), the live PC's next
  `lapor` is refused, `putaran`, the copy's Plant Floor is `bpt_nonaktif` and its BPT Live, as a
  throwaway Admin Pertamina, shows the "Nonaktif" badge on that BPT (still `e2e_bengkel_nonaktif.png`). Cleanup (also
  on failure, and before the run): the accounts, `_uji_bersihkan` (the PC row and its account, the device config
  back), then the bengkel on the copy (flag `bpt_replikasi`, deleted not archived: 19 Workstations would trip the
  archive brake) and on the cloud (the page's PC rows, retests, cylinders, Workstations, Plant Floor, Company and its gudang; the
  registered PT's Alokasi row put back unlinked), the files. About 3 minutes. Check 11 (SPBE data, Phase 4): `perangkat._uji_siapkan`, `spbe.siapkan_uji` (test SPBE `UJI-E2E11`, MOR 3, key `<folder>/spbe11.key` + `.sertifikat`), `spbe_tiruan.py` `--n 3 --perbarui --lama` (`baru 18, sudah 3`; 3 Awak SPBE on the cloud), `--ulang` (`sudah 21`), `--basi` (`sudah 1`, still COMPLETED), `putaran`, then on the copy 3 COMPLETED visits with the driver's name "Ujang Ma'ruf", 3 documents and no langkah rows, the `&` company name as sent, every `seq` 0 or empty (never replicated) and `cocokkan` of today 0; cleanup (also on failure, and before the run) deletes the SPBE on the copy (flag `bpt_replikasi`) and runs `_uji_bersihkan` on the cloud.
  Check 12, the SPK push (spec 2026-11-15): Administrator on the copy saves a Surat Perintah Kerja for SMD
  with a private PDF, `putaran` (the row answers `perlu_berkas`, then goes with its file), the copy's `spk_terkirim`
  passes the SPK's `modified` and alasan is not `spk-gagal`; the cloud holds the SPK under the same name and `sidik`
  with one private File whose content hashes to it; a throwaway SMD owner (`peran.atur`) signs in by password alone through
  the shared `login` helper (it does the OTP step only when step 1 offers one: Setelan Akses `otp` is off for Pemilik BPT
  by default since 2026-12-20) and downloads the file over HTTP (200, same SHA-256), Guest gets 403/404. The owner goes at the
  end (also on failure, and before the run); the SPK stays on both sites. `login` is defined outside check 6, so
  `MULAI=12` runs checks 12 and 13. `MULAI=6` starts at a later check (`MULAI=8` at 9).
  Check 13, the PC BPT's retest (jalur retest plan E1, Abel 2026-12-03): `_uji_tambah SMD BPT` and `pc_tiruan.py
  aktivasi` (`<folder>/pc13`), then a retest built on the cloud from `retest._retest_uji` on SMD's own layout (a `UJI-`
  cylinder, `asal` kamera at the first and last station, mesin elsewhere, a confident read, `kamera_cocok` 1, two WebP
  lossless photos announced) goes through `pc_tiruan.py retest` (`baru`, a resend `sudah`) and both photos through
  `pc_tiruan.py unggah` (`baru`, then `sudah`); the cloud holds it at SMD with the camera fields as sent, the trail's
  `asal`, two private Files with the sent SHA-256 and `foto_kamera` the first station's; after `putaran` the copy holds
  it with its camera fields and `asal`, but no photo, `foto_sidik`, `foto_kamera` or `id_mesin`, and `cocokkan` of today
  repairs 0. Cleanup (also on failure, and before the run): the retest and its cylinder on the copy (flag
  `bpt_replikasi`), then `_uji_bersihkan` on the cloud. `MULAI=13` runs it alone (about 1 minute).
  `GERBANG=nginx` (default `dev`) puts the real nginx of `nginx_lokal.sh` (Docker, container `bpt-nginx-uji`, removed on
  exit; check 5's gate down and up removes the container and creates it again, re-rendering the config and running
  `nginx -t` each time) in place of `gerbang_dev.py`, over a `ca_replikasi.sh` folder
  instead of a `ca_dev.sh` one: `ca_replikasi.sh init <f>`, `server <f> localhost`, `klien <f> onprem`, then
  `GERBANG=nginx tools/e2e_salinan.sh siapkan <f>` (makes the missing `gerbang` secret, and lists the Docker gateway
  address, not 127.0.0.1, as the client's ip: that is the peer nginx sees) and `GERBANG=nginx tools/e2e_salinan.sh uji <f>`.
  The upstream is the bench on `host.docker.internal:8001`, `nginx_lokal.sh`'s default (`HULU`): leave `WEB` at its default in
  nginx mode (it steers the script's own browser and API calls and the PC posts of checks 10 and 11, which go
  straight to the bench, never through nginx: the main vhost never serves the PC's device doors, and the `perangkat.<domain>` block
  is not part of this e2e: its config source exists (`deploy/nginx/bpt-perangkat.conf.in`) and `tools/nginx_lokal.sh ... --perangkat` with
  `tools/uji_gerbang_perangkat.sh` is its harness, `.claude/rules/replikasi.md` Device host layer 0), and `bench start` must run, with its Redis cache (13001): a
  dead cache makes `tarik` answer 500 (`sumber:500 http`, `muat_awal` gagal) and a dead web server a 502
  (`sumber:502 http`). A `ca_replikasi.sh cabut` run (the revocation timing in replikasi.md) revokes that folder's
  `klien-onprem`, so the next nginx run needs a fresh folder. Check 7 needs `npm ci` in this checkout's `tools/` (a new worktree has no `node_modules`).
  `tools/e2e_salinan.sh crawl <folder>` is the copy's Desk crawl: three accounts made through `akun` (a Pertamina
  user, a Pertamina MOR user of MOR 3, a throwaway Admin Pertamina that creates them) sign in for real (password, OTP,
  `ganti_sandi`), plus Administrator by session, and `desk_crawl.mjs` (env `CRAWL_SITE`, `CRAWL_RAHASIA_FILE`,
  `BPT_BENCH`) walks every sidebar item; then the cloud as an SMD owner, the operator it makes through `akun_pemilik`
  and a throwaway developer (System Manager: its Developer sidebar holds the Bengkel page) (all real sign-ins; first it runs the stock reposts check 2's DOs queued, since `siapkan` turned the scheduler off);
  accounts and the 0600 secret file are removed afterwards. About 5 minutes. `desk_crawl.mjs` skips the PDF of a
  cancelled record unless Print Settings allow it, as Desk hides Print there. It writes on both sites (DO, a deleted retest, an Admin Pertamina `admin.e2e@...` removed at the end of
  check 7, also on failure; its temporary password and OTP secret go through a 0600 file in the folder, never an env
  var): test sites only. It refuses any site that is not `*.localhost` or is `bpt.localhost`, checks both modes before
  `siapkan` writes anything, and writes the gate secret from its file (never on a `set-config` command line). About 4 minutes, a minute of it the backoff.
  Every OTP these tests send (checks 6, 7, the developer in check 10 and `desk_crawl.mjs`'s real
  sign-ins of the accounts that need the OTP) waits for a fresh 30 s window when
  less than 3 s are left (pyotp verifies the current window only; check 9 once failed on a window edge, 2026-11-04).
- `tools/pasang_server.sh cloud|onprem` (via `make setup-cloud` / `make setup-onprem`, `make help`): first-time setup of a real
  server from the bench, the plumbing around `bpt/pasang.py`; the variables are in the script's header. From a terminal
  (`KETIK`) a missing variable is asked (`tanya`/`wajib`/`ya_tidak`, then a summary and "Lanjut?"); one given is never
  asked; without a terminal a missing required one is refused. Steps, printed as
  `== n.`: input check (exit 2, nothing run), `pasang.awal` (mode guard), set `bpt_mode`, migrate, on-prem `SALINAN_*` config
  (`bpt_salinan_*`), scheduler (`JADWAL=0` leaves it), `pasang.cloud|onprem`, the self-checks, `pasang.periksa`, `pasang.sandi_akhir` (hidden prompts for Administrator's and the developer's passwords; left without one: prints BELUM, exit 3). It refuses `ADMIN_PASSWORD` in its environment or with a value in the compose `.env`, a `BENCH_CMD` naming the compose file any way but one `-f <yml>`, and
  `bpt.localhost` (case and a trailing dot normalised), `SITE=all`, anything that is not a plain site name and, with the
  default `BENCH_CMD`, a site missing from the bench. `BENCH_CMD` is `bench` or a Docker form
  (`docker compose -f <yml> exec backend bench`). Any other `BENCH_CMD` runs from your current folder and ignores `BPT_BENCH`, so run it from the folder a relative `-f` path is relative to (an Ansible-built server has no repo or make: the script is copied there and run with `-f /opt/bpt/docker-compose.yml` through `ssh -t` and `sudo env`, `deploy/ansible/README.md` step 6). `SANDI_KE` is a 0600 file appended to, one site+time header per block; the host's
  terminal (`[ -t 1 ]`) is passed as `layar`, so a pipe, `exec -T` or CI needs `SANDI_KE` (the typed passwords need stdin and stdout both a terminal, `KETIK`); a relative `SANDI_KE`/`TOKEN_KE` is made
  absolute and refused with another `BENCH_CMD`; both are refused under `sites/*/public` and `sites/assets`. Self-checks: `replikasi._check`,
  `replikasi.skema._check`, `utils._check` on both, plus `blokir._check` and `alokasi._check_mode` on the cloud; skema, blokir
  and alokasi run with `kosong=True`, so a new, empty server skips only what needs sample data (no Retest Tabung; no sample owner, so a real Pemilik BPT stands in when there is one, no sample operator; a registered BPT's Alokasi row stands in). On-prem drops
  `blokir._check`, which asserts tunggal's open screens, and `replikasi.kunci._check`, which needs demo users `seed_demo` never makes on
  a copy. `deploy/pemilik.contoh.csv` is the owners file example. Test on `cloud.localhost` / `onprem.localhost` with
  `bench --site <site> execute bpt.pasang._check` (rolled back; never bpt.localhost); `e2e_salinan.sh` covers `sumber.buat_klien`.
- `tools/lokal.sh setup|up|akun|api-key|api-keys|down|update|reseed|dev|sisa` (via `make setup`, `make up`, `make akun`, `make api-key`,
  `make api-keys`, `make down`, `make update`, `make reseed`, `make dev`; `sisa` has no make target; README.md, Make commands).
  `reseed` (2026-11-18) runs `deploy/droplet/reseed-layout.sh` against project `bpt-local` (`DAYS` default 7,
  `HAPUS_CONTOH=bpt-docker.localhost` confirms): the sample data wiped and reseeded on new station layouts
  (`deploy/droplet/README.md`, Move sample data to new layouts).
  `api-key` (Abel 2026-11-06) asks which key of `KUNCI_API` (`anthropic_api_key`, `gemini_api_key` (the Asisten's voice since 2026-12-07; `elevenlabs_api_key`
  2026-11-08 to 2026-12-07), and since 2026-11-18 the camera's second reader: `bpt_kamera_kunci`, `bpt_openrouter_kunci` (since 2026-11-19, the OpenRouter models), `bpt_telegram_token`, `bpt_telegram_grup`,
  and since 2026-12-20 `bpt_github_rilis_token` (site PC updates, `bpt/rilis.py`);
  its webhook secret `bpt_telegram_rahasia` is made by `baca_manual`, never typed, `.claude/rules/kamera.md`) (`pilih_satu`; `NAME=` skips the question) and writes it
  into the site's `site_config.json` from Python, read at a hidden prompt and passed as `-e BPT_KUNCI` (never on a
  command line); Frappe caches site config 60 s per process, so no restart. `api-keys` prints each as set (last 4
  characters) or empty. Both go through `py_situs`: `exec` in the running backend (about 1 s), else a plain `docker run`
  of `bpt:local` on the `bpt-local_sites` volume (about 10 s; `compose run tools` took 20 s).
  `setup` (Abel 2026-11-05, after erp-internal's first `make up`):
  needs a terminal; asks the wizard (otomatis or tangan), the company and abbreviation (`tanya_perusahaan`, filled in
  with PT Sumedang Indah / SMD like erp-internal, Abel 2026-11-06: PT Sumedang Indah must keep SMD and another name may
  not take a code of `setup.SITUS`, since ERPNext abbreviations are unique and seed_demo makes those companies; another
  name is an extra company without a BPT; also refused: a name with `` < > " ' & ` `` and an abbreviation over 10
  letters), all three kept in `.local/wizard` (printf %q, sourced on a rerun; a file with WIZARD only falls back to PT
  Sumedang Indah / SMD) and passed to the tools container as `-e COMPANY -e ABBR`, and the accounts (`tools/tanya.sh`:
  a checklist of Administrator, Pertamina Pusat, Pertamina MOR with its MOR, Pemilik BPT and Operator BPT of PT Sumedang
  Indah, all ticked; typed passwords, optionally one for every demo account) before anything long, then runs the
  first-time setup below. Right after new-site `tools/akun_lokal.py admin` gives Administrator its typed password
  and `ADMIN_PASSWORD` leaves `.local/.env`; the wizard by hand turns `id` on, starts the stack, prints the values,
  polls `frappe.is_setup_complete` in `backend` every 10 s, says to keep the browser closed until "Siap", then refuses unless the site language is `id` and the typed
  company exists (seed_demo needs the Indonesian roots), and stops the app containers before bpt is
  installed; after `seed_demo`, `tools/akun_lokal.py semua` makes the accounts (`peran.atur` / `atur_mor`) and
  `.local/akun-siap` is written. `tools/akun_lokal.py` is piped in with `BPT_AKUN` (JSON) passed as `-e BPT_AKUN`,
  never a value on a command line or a file. `up` and `update` refuse without `.local/siap` ("jalankan make setup
  dulu"); `akun` asks the accounts again on a set-up stack. The first-time setup: bpt the way the demo runs it, on this computer: the image `bpt:local` built from the repo with
  `deploy/Containerfile` (uncommitted changes included; `deploy/check_image.sh` runs on it) and
  `deploy/droplet/docker-compose.yml` unchanged plus `tools/compose.lokal.yml` (local only: service `origin-lokal`, a
  socat relay aliased `bpt-docker.localhost` on port 80 to `frontend:8080`; the frontend's nginx sets socket.io's
  Origin to `http://$host` without the port, and without the relay the websocket's auth fetch failed, so live updates
  needed a refresh, 2026-11-16), as compose project `bpt-local` with `--project-directory .local`
  (its `.env`: generated `MARIADB_ROOT_PASSWORD`, and `ADMIN_PASSWORD` until Administrator's typed password replaces it, 0600; `.local/` is in `.gitignore` and
  `.dockerignore`). The first run (no `.local/siap`) makes the site `bpt-docker.localhost` (new-site with erpnext
  through `frappe.installer._new_site` from Python, so the passwords come from the tools container's environment and
  never reach a command line, rolled back on failure; the Indonesian wizard for the typed company from Python,
  Administrator only; bpt, migrate, `host_name`, scheduler), runs `seed_demo` and the accounts, then waits for `ping`
  on `127.0.0.1:8090` with that Host. Each step skips what is done, so a stopped run continues; later `make up` runs
  `up -d` only. A stack set up before `make setup` keeps its old `.local/akun-demo.txt` (random logins of
  `deploy/droplet/akun_demo.py`, which still serves the droplet); nothing writes it any more. `update` rebuilds the image, stops the app containers (web, workers, scheduler,
  socketio), migrates and starts. `dev` starts the bench's MariaDB (when `$BPT_BENCH/docker-compose.yml` exists),
  stops what an earlier `bench start` of that bench left running: the Procfile's processes (honcho, Redis, `bench
  serve`, socketio, `bench watch`, `bench schedule`, the workers) whose working folder is inside the bench (their
  command lines don't name it), and esbuild only once orphaned; never a bench command running meanwhile (migrate,
  execute, console, build, a `_check`), another bench's processes or a shell (`tools/lokal.sh sisa` lists them, stops
  nothing). Then `bench start`, plus (Abel 2026-11-19) a background `segarkan`: when `git rev-parse HEAD` of
  `$BPT_BENCH/apps/bpt` differs from `logs/bpt-migrate-terakhir`, it waits up to 3 minutes for `ping`, migrates
  `bpt.localhost` (`logs/bpt-migrate.log`) and stores the commit only on success; `bench watch` rebuilds the assets. Its output also in `logs/bench-start.log`: emptied at each start, mode 600, without
  Werkzeug's debugger PIN (with it and network reach to :8001, the dev server's /console runs Python). The host
  is `bpt-docker.localhost` because cookies ignore ports (the bench's `bpt.localhost:8001` and erp-internal's
  `localhost:8080` keep their own sign-ins); Safari doesn't resolve `*.localhost`.
- `python3 tools/kamera_jembatan.py --bpt <site url> --kunci-file <key file> --plant-floor <BPT> --project <nexio
  project id> [--no-seri-asli <serial>] [--nexio http://127.0.0.1:8000] [--tool-nrp ocr-nrp] [--tool-prod ocr-prod]
  [--jeda-ok 8] [--jeda-ng 45]` (DEMO, Abel 2026-11-15; standard library, Python 3.9+): polls nexio-pro-vision's
  `/api/inspections`, from the newest at start (no backfill), and posts to `bpt.kamera.terima` an OK at most every
  `--jeda-ok` s and an NG only after `--jeda-ng` s without a send (nexio inspects about once a second), with the
  inspection's panorama from `/snapshot`. The key file is an Administrator or System Manager `api_key:api_secret`,
  mode 0600. `--no-seri-asli` is the demo cylinder's registered serial; the bridge sends it so `kamera_cocok` is derived and stored (the card no longer shows Cocok/Tidak cocok, `twin.md`). With the second reader configured
  (`kamera.md`) a doubtful read answers `ditahan` 1, `cocok` 0: the camera fields fill in once it is settled.
- `tools/masuk.sh <email>`: opens BPT Live in your browser as a demo user (`bench browse --user` needs developer_mode).
- `python3 tools/desktop_icons.py`: regenerates the desktop icon tiles (needs the network, see `brand.md`).
- `python3 port_twin.py`, `port_twin14.py`, `port_twin_cym.py`, `port_twin_ujb.py`: see `twin.md`; `spanduk.py` (the name banner, three of them) and `papan_truk.py` (the trucks' side board, CMG and UJB) are helpers they import, not run alone.
- `python3 peta_satelit.py`: rebuilds the map's two satellite textures (`twin.md`). Its downloads (~125 MB) are cached in
  `tools/out/peta_data`, and NOAA's server sometimes answers 503; the script retries.
