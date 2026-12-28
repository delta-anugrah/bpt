# TODO

Open work that is agreed but not scheduled. Newest first. Remove an item when its PR is merged.

## Bengkel page: tidy the "Daftar dari tablet" switch (Abel 2026-12-22, later)

The switch works on the cloud (v0.0.131, turned on for UJBS), but its row looks rough: the chip and the button sit
loose beside the label and the explanation runs as a long grey line under them. Make it look like the rest of the
PT view (the package selector or the PC facts): one tidy row, a proper toggle or a labelled button, and a short
explanation. Only `bpt/public/js/bengkel.bundle.js` (the `tablet` block in the site section) and its CSS; check it
by hand on a dev site in mode sumber.

## GATE_KEEPER may edit SPA/LO on the tablet: temporary, review later (Abel 2026-12-22)

Cloud-imported SPA/LO that lack only the vehicle or qty reach the tablet and are completed there
(`docs/superpowers/specs/2026-12-22-admin-spbe-design.md`). spbe-gate gave the document `ubah` action to
SITE_SUPERVISOR only, so the gate keeper could not complete them. For now GATE_KEEPER gets `ubah` too (spbe-gate
PR #154, migration 0030, its TODO T-97; Abel 2026-12-22: "buat saat ini").

1. Decide with Samuel whether the gate keeper keeps editing SPA/LO for good, or only a supervisor (who signs off a
   changed document at the gate).
2. If not for good: take `ubah` from GATE_KEEPER again once the Admin SPBE fills every field in the cloud.

## Make `bengkel._check` fast, then run it again (Abel 2026-12-22)

`bpt.bengkel._check` is skipped in `/run-checks` for now (`.claude/skills/run-checks/SKILL.md`): it took about 25
minutes on bpt.localhost (2026-12-22, PR #243), and a run with a 15-minute limit was cut off. The time goes to ERPNext's
Department tree query (`lft`/`rgt` nested-set count), run for every throwaway PT the check makes: bpt.localhost holds
about 1,600 Departments, probably leftovers of earlier test runs (not yet confirmed). Until it is back, a change to `bpt/bengkel.py` or
the Lokasi page is covered only by the other checks of its row and by hand.

1. Find why Departments pile up (a check that commits companies, or a Company insert that a rollback does not undo) and
   stop it.
2. Delete the leftover Departments of throwaway test companies on bpt.localhost (the developer runs it; bulk delete).
3. Make the check itself lighter: reuse one throwaway company per run instead of one per case, or skip ERPNext's default
   Department setup for test companies.
4. Run it again (target under 5 minutes) and remove the "Skipped for now" note from the run-checks skill.

## SPBE Ujung Berung accounts: what is left (Abel 2026-12-21)

Made on the cloud 2026-12-21 (v0.0.120) and each signed in once: Pertamina MOR `mor3@pertamina.com` (MOR 3; the old
`mor3@example.test` stays for our team), the PT's new Pemilik SPBE (SPBE only) and an SPBE User on UJBS. Its old owner
`pemilik.ujungberung@example.test` (Pemilik BPT + SPBE) is disabled by hand. One owner per PT, so the BPT UJB site was
switched off (Nonaktifkan) first to make the new owner Pemilik SPBE only. System Settings' time zone set to Asia/Jakarta
(it was Asia/Kolkata; new users took it). Left:

1. Restore the replication user "Replikasi BPT", deleted by mistake with a bulk delete on 2026-12-21: Deleted Document
   → Restore, or `make setup-cloud` makes it again; needed before the on-prem copy connects.
2. Clean the test SPBEs MOR 3 sees on its map (PT Nexio Testing, PT Perta PAS SPBE, PT UJI PC AI SPBE, SPBE Uji T52)
   and their test documents and visits (`/bersihkan-spbe <KODE>`, cloud and its PC; first UJBS after its trial,
   tested on a VM PC SPBE before), before the MOR account goes to Pertamina; Cabut the test PCs PL-00007,
   PL-00008, PL-00014 (never PL-00012, pc-spbe-01).
3. BPT UJB shows grey (Nonaktif) on MOR 3's map: Aktifkan lagi when the BPT is used, then add the same owner with
   "Pakai akun pemilik yang sudah ada".
4. Whether `mor3@pertamina.com` is a real Pertamina mailbox; if not, swap in the real staff e-mail when Pertamina gives it.

## Docs sync for v0.0.120 (Abel 2026-12-21, later)

Run the `docs-sync` agent once over what PRs #220-#223 changed (OTP per role, short profile, `bengkel.py`, `akses.py`,
`dokumen_spbe.py`, patch `bentrok_lepas`, the bengkel, pengguna, setelan_akses and blokir bundles, `user.js`,
`replikasi/akun.py`, `akun_pemilik.py`) and fix what it reports in CLAUDE.md and `.claude/rules/`.

## Gate CCTV (EZVIZ CS-C8C) snapshots for SPBE Live, triggered by RFID (Abel 2026-12-18)

Goal (revised by Abel the same day): SPBE Live's truck animation, with the right plate, is driven by the gate's
sensors (RFID + ANPR visit data that spbe-gate already sends), not by the camera. The CCTV records all the time to its
own SD card as the backup. On each RFID in/out event spbe-gate takes one ONVIF snapshot, stored with the visit and
sent to the cloud, as quick evidence and a time marker for finding the SD card footage. No clips sent (the SD card
has the full recording). Needs: the camera's clock synced from the PC (NTP; it has no internet on 10.43.0.x), an SD
card sized for the agreed retention (it overwrites the oldest). SPBE Live driven by real visits is a separate job
(it is simulated today).

1. Network: the camera on the switch behind pc-spbe-01, on the same LAN as the sensors, its IP from the PC's DHCP (no
   second DHCP server: the internet router goes into another PC port, not into that switch; check pc-spbe-01's ports
   and where its internet comes from). Never port-forward the camera to the internet; remote viewing goes through
   the Headscale VPN only.
2. Camera setup (EZVIZ phone app, needs internet): Video Encryption off, Client Compatibility Mode on (there is no
   RTSP switch on this firmware), auto firmware update off. Steps and scripts: the global skill `kamera-onvif`. On
   10.43.0.x the camera has no internet, so the app shows it offline; a temporary ufw route + NAT opened it
   2026-12-20 for aiming after the bracket fix (Monday 2026-12-21), then close it (command in the skill and in
   memory). Still open on 2026-12-21 by Abel's choice, to be closed after the live view work (below).
   **Close the camera's internet (Abel 2026-12-21, do after the CCTV rollout):** today the PC forwards and NATs
   10.43.0.10 to the internet (nft table `kamera_sementara` + a ufw route on pc-spbe-01), so the camera talks to EZVIZ's
   cloud (video may leave the site, and auto firmware updates can change its RTSP/ONVIF settings). Plan:
   - Remove the forward + NAT (command in the `kamera-onvif` skill and memory `pc-spbe-01-operasi`; sudo, Abel),
     then check from the PC that 10.43.0.10 reaches nothing outside 10.43.0.0/24 and the CCTV Gate page still plays.
   - Serve time from the PC: chrony on pc-spbe-01 answering 10.43.0.0/24, the camera's NTP pointed at 10.43.0.1
     (ONVIF `SetNTP`), so its clock (on the picture and the SD-card recording) stays right without internet.
   - Aiming and checks from now on through the CCTV Gate page in the cloud, not the EZVIZ app. If the app is ever needed
     again: open the route for that visit only, then close it.
   - Firmware: auto update off (app), updates only by hand with a re-test of RTSP/ONVIF.
   - Later: the camera's own 2.4 GHz Wi-Fi off; the camera's admin code changed from the sticker's and kept in the
     password manager (then the relay and PC need nothing: the code lives only on the PC).
   - When the installer puts the camera on its own VLAN or port, ufw `deny` forward from 10.43.0.0/24 to the internet
     as a standing rule, so a future temporary route cannot be forgotten open.
3. spbe-gate: on an RFID in/out event, take one ONVIF snapshot, store it with the visit id and queue it for the cloud
   (agen-lokasi). A camera that is off or unreachable never blocks the gate.
4. Done in bpt v0.0.130 (`spbe.unggah_foto`, `bpt/spbe_live.py`): a door for the picture per visit (like `kamera.unggah`: size cap, daily budget, private File); SPBE Live's
   truck animation from real visits (plate from the visit), the snapshot as an extra.
5. Live view: built (bpt PR #224 merged, v0.0.123; spbe-gate PR #121, agen-lokasi PR #26, VPN rule in PR #227). The
   real camera played in the CCTV Gate page on 2026-12-21 through the local chain from the Mac (picture rotated 90°:
   the camera is to be remounted). Cloud only: Pertamina, Pertamina MOR, System Manager / our team (Abel 2026-12-21;
   never the spbe-gate tablet, never the SPBE's owner or operator). Left: the >10 min token renewal with the real
   camera, then the deploy (plan `docs/superpowers/plans/2026-12-20-gate-cctv-live.md` Task 8). The original idea:
   Live view in BPT Auto cloud for SPBE Ujung Berung (Abel 2026-12-20): on demand only, while someone watches, the
   sub stream (`/102`, about 0.5-1 Mbps; the site's upload is about 9 Mbps) pulled over the Headscale VPN or pushed
   by the PC, played in the browser through a relay (e.g. HLS/WebRTC). Readers: the PT's owner, MOR 3, Pertamina
   (Setelan Akses switch); leak-hunter review. Path proven 2026-12-20: Mac over Headscale, `ssh -L 8554:10.43.0.10:554
   pc-spbe-01`, ffplay over RTSP/TCP played the sub stream (HEVC 768x432 10 fps + AAC). HEVC does not play in most
   browsers: switch the camera to H.264 or transcode on the relay.
6. SD-card playback from the cloud: proven 2026-12-20 at the protocol level (ONVIF GetRecordingSummary: one recording
   04:58-07:53 UTC; GetReplayUri `rtsp://<ip>:554/Streaming/Tracks/101`; DESCRIBE with `?starttime=20261220T053000Z`
   answered 200). Not yet played to the end in a player (no ffmpeg on the PC). Same relay and readers as 5, opened
   from a visit's time.
7. Field test of 3 and 4 (Abel 2026-12-21): pc-spbe-01 runs spbe-gate v0.1.16 (agen-lokasi 1.3.0, database 0026)
   since 2026-12-21 17:02 WIB, its photo outbox polled without error, no truck through yet. Drive one truck in and out
   at UJBS: each gate pass shows its photo in Data Kendaraan on the cloud (as Pertamina MOR 3), and the truck drives
   in and out in SPBE Live. A camera that is off must still let the truck through, with no photo.
8. Daily backup of the CCTV recording (Abel 2026-12-21, not started). Today the only copy is the camera's SD card,
   which overwrites the oldest and is lost with the camera. Proposal: pc-spbe-01 records the RTSP stream itself
   (ffmpeg `-c copy`, one file per hour, no re-encode), keeps N days on its own disk, and uploads each finished day
   to R2 at night (restic or rclone, its own bucket and key, not the cloud server's). Pulling the day back from the
   SD card (item 6's replay) is the fallback, but it only plays in real time, so a day takes a day.
   Rough sizes, to be measured on the real camera: sub stream `/102` about 0.5-1 Mbps = 5-11 GB a day; main stream
   `/101` unknown (2K HEVC, maybe 2-4 Mbps = 20-45 GB a day). The site's upload is about 9 Mbps, so the main stream's
   day takes hours to upload and must not slow the gate's own sync or the live view (bandwidth limit, night window).
   Open (Abel): main or sub stream; days kept on the PC and on R2; who may open a recording; the PC's free disk;
   UU PDP (retention policy, signage at the gate, DPIA). Never in a bundle or a public bucket.

Found 2026-12-18 on pc-spbe-01: the C8C (firmware V5.3.8 build 250612) sits on the cable at 192.168.1.64, a fixed
address that clashes with the plate camera ANPR-001's, so it was moved by ONVIF `SetNetworkInterfaces` to a fixed
10.43.0.10/24, gateway 10.43.0.1 (the PC's device network; no reboot needed). Works through ONVIF
(user `admin`, the sticker's verification code, WS-Security digest), after Video Encryption off and Client
Compatibility Mode on in the EZVIZ app: snapshot `http://<ip>/onvif/snapshot?Profile_1` (HTTP digest, a 768x432
JPEG of about 43 KB) and RTSP `rtsp://<ip>:554/Streaming/Channels/101` (102 the sub stream); port 554 opened only
after the first authenticated ONVIF calls. No ISAPI. Turn off the camera's auto firmware update.

Open: clip or still frames, length, retention and who sees it (vehicle footage, UU PDP signage at the gate), and
whether the 2.4 GHz Wi-Fi of the camera is switched off.

## spbe-gate: the plate read's duration from the Developer menu (Abel 2026-12-22, later)

`timeouts.identify_s` (how long a pass may take to read the plate) lives only in `/etc/spbe-gate/config.yaml`; changing
it means SSH, a hand edit and a `spbe-edge` restart (pc-spbe-01 went from 6 to 10 that way on 2026-12-22, backup
`config.yaml.bak-20261222`). Wanted: set it from spbe-gate's Developer > Setelan Gate, stored in the DB (migration),
used by the edge over config.yaml without a restart (as `barrier_relays` already are), config.yaml the fallback when
the DB is down, with a warning. Server-side bounds (say 3-30 s, refused outside), and an audit line of who changed it.
Consider `anpr.claude.max_tries` and `retry_gap_s` in the same panel. Code and docs belong in spbe-gate.

## After v0.0.114 (mySAP look, My Home), Abel 2026-12-20

- SPBE Live's link `?plant_floor=PT%20Chunur&tata=ujb` stopped at MOR 3's map on the demo (v0.0.114) instead of
  opening the Ujung Berung twin. Check whether the twin opens from the pin and from the link (PR #214, `twin.md`).
- Desk home: the Sistem and Pengguna cards have no subtitle line (`brand.bundle.js` `KETERANGAN`).
- Local bench: `bpt-bench/apps/bpt` and `bpt.pth` point at the worktree `bpt-mysap` (branch `feat/spbe-mysap`,
  merged as PR #215; another session also works there). Point them back at `bpt` once `bpt` is on current main, then
  remove the worktree and the merged branch.

## SPBE Ujung Berung in SPBE Live: open questions, Abel 2026-12-20

Its own site shipped in v0.0.113 (code `UJBS`, confirmed), its sample SPBE in v0.0.115 (`setup.SITUS`). Left:

- The driver's side on the way out (the gate keeper hands the papers on the cab's near, south side, as Abel asked);
  the office (Kantor) yard south of it is still wide (it follows the building's fence).
- Not built: pipes and a pump house at the tanks; the trucks' companies are sample names (SIMULASI).
- `tools/spbe_live_desk.mjs` covers CNR's standard site only, and expects one `master-spbe` sidebar link where main has
  three (fails on main since the Master SPBE menu).

## PT Nexio Testing on the cloud (Abel 2026-12-20)

Deactivate or delete the test PT (pc-spbe-01 moved to SPBE Ujung Berung, PL-00012, on 2026-12-18), and use PT
PERTASOL for demos instead; only with Abel's OK.

## Leftovers from released features (Abel 2026-12-20)

Live on the cloud (v0.0.116) and the demo (v0.0.115), checked on /login 2026-12-20; only these small points are open.

- RFID tags on the cloud (v0.0.112): the offline fallback stays on hold (Abel 2026-12-18); test a reader TID read
  only outside a trial day.
- Reason minimum 2 characters (v0.0.104): run `bpt.spbe._check_kirim`, `bpt.dokumen_spbe._check` and
  `node tools/dokumen_desk.mjs` on a bench.
- SPA/LO without a quantity (v0.0.100): merge spbe-gate's `feat/dokumen-tanpa-jumlah` (the cloud is live now), then
  test an LO without a quantity end to end (cloud, gate pull, gate in/out, status back to the cloud).
- Master SPBE and the SOP gate flow (v0.0.102-v0.0.105): end-to-end GR from a BAST and GI from an agent truck leaving
  on a real PC SPBE; open: the bon printer model, the opening stock balance per SPBE, the PDF's contradiction on who
  decides the exit; not built: face templates and the photo upload.
- Asisten (v0.0.93): confirm with Abel that an SPBE-only user may hear what a BPT retest is (general knowledge only,
  never data); blocking it needs a code-side filter, not a prompt line. In a regional language Haiku still mixes in
  Indonesian.
- Asisten for SPBE roles: patch `akses_asisten_spbe` turned `asisten` and `suara` on; switch them off in Setelan Akses
  before a real SPBE owner should not have it (its gate data then goes to Anthropic and Google). Check
  `gemini_api_key` on the cloud (Developer > Kunci API, Tes). Without Gemini the voice errors, typed chat still works;
  the cheapest fallback is the browser's own speech, as before 2026-12-07.
- Halo Perta: a leak-hunter run on `bpt/halo.py` (stopped on a usage limit) and the DPIA line for voice features
  (`docs/deploy-prep.md`).
- Housekeeping: delete the local branch `wip/asisten-spbe` once Abel agrees; check the demo and the cloud for leftover
  `elevenlabs_*` site config keys.
- Demo data: retests seeded before v0.0.78 stay about 2.7 % afkir; a reseed deletes data, so only when Abel says.
  Paket Max's DO form (v0.0.71) is untested with a customer that has an address.
- "Functional Test" (v0.0.88): old retests' trails keep the old station name; the default `twin.js` fallback name stays
  old until someone with `MotionClone/bpt-live/index.html` re-ports it.
- The Plant Floor breadcrumb reads "Laporan SPBE / BPT" for Pertamina (cosmetic).
- Camera samples: run `kamera.isi_contoh` after every demo refresh. PROD reads on about 1 in 10 PC AI panoramas
  because the camera cuts the handguard's top row; the PC AI team should frame it in. NRP format: `docs/questions.md`
  K5.
- Dasbor Rekonsiliasi: the machine cycles are DATA CONTOH on sample BPTs; real ones need a machine counter from the PC
  BPT (the jalur retest's `asal` mesin rows, or B1's `sumber_mesin`).
- BPT and SPBE in one app: Nonaktifkan the cloud's test data (PT UJI PC AI SPBE, PT UJI DUA PT and their accounts)
  before go-live. Kept as is: an owner whose deactivated site is not its last active one of its kind keeps reading that
  site's data (closing it means `peran.atur` dropping a deactivated site's Plant Floor scope). Low risk, not fixed:
  `aktifkan(0)` racing `buat_pemilik(akun_lama=1)` on another PT can leave the owner disabled (fix: re-read `enabled`
  and the other sites' `bpt_nonaktif` `for update` in `_pemilik_lama` after `_kunci_user`).
- SPBE Live: open with Samuel, the real side trucks enter from, the longest truck and the plate camera's ~60° angle
  (test on site). No Desk test yet of an SPBE-only Max owner's home (`tools/spbe_live_desk.mjs` checks Pertamina and
  MBD only). Still to check by hand on the demo: `/desk/user` as Pertamina lands on the home.

## SPBE Live: "Nonaktif" badge in the twin, Abel 2026-12-18

Since v0.0.109 a deactivated SPBE's pin on SPBE Live's map is greyed with a "Nonaktif" tag, like BPT Live's. BPT Live
also puts a grey "Nonaktif" badge on the twin of a deactivated BPT (`bpt_live.bundle.js` `tandaNonaktif`); SPBE Live's
twin has none yet. Add the same badge in `spbe_live.bundle.js` from `situs`'s `nonaktif`, removed on the way back to the
map, and note it in `twin.md` (SPBE Live).

## One PT, a BPT and an SPBE: v0.0.106, Abel 2026-12-17

One Company may run one BPT and one SPBE (`bengkel.tambah_lokasi`, "+ Tambah SPBE" / "+ Tambah BPT" on the Bengkel
page; PR #203, live on the cloud and the demo). Left:

- Bengkel page UI, seen on the cloud after UJB's SPBE was added (Abel 2026-12-18):
  - A card's footer buttons (+ Tambah PC, Reset OTP Pemilik, + Tambah SPBE/BPT, Nonaktifkan) overflow the card;
    Nonaktifkan is cut off at the right edge. They should wrap.
  - The "+ Tambah SPBE" dialog prefilled Kode with the existing site's code (UJB, "Kode ini sudah dipakai.") instead
    of `saran_kode` (UJBS).
  - An SPBE card's sub line is cluttered ("<PT> - SPBE · UJB · kode UJBS · Kota Bandung · MOR 3").
  - The page name "Bengkel" reads as BPT only while it onboards SPBEs too (its tabs: Bengkel = BPT, SPBE).
- Existing cloud and demo cases of one person with two PTs that are really one PT may be merged by hand.
- The Stock Ledger report through `query_report.run` in process has only the `saring` feature gate (no second layer).
- `node tools/bengkel_dua_desk.mjs` leaves about 22 Log Replikasi rows per run on cloud.localhost.

## Blue-green deploy on the same server (Abel 2026-12-18, wanted)

Abel wants deploys without downtime, on the one cloud server. Today `roles/app` backs up, sets maintenance mode
(503), stops queue and scheduler, migrates in `tools`, then reopens. Plan:

- Start the new image's containers ("green") beside the old ("blue"), migrate while blue serves, health-check
  green (login, desk, one API call), switch nginx to green (reload), move workers and the one scheduler, stop blue;
  roll back by pointing nginx at blue again.
- Only for releases whose migrate is safe for the old code (add, never rename or drop; no data-rewriting patch): a
  per-release switch (e.g. `aman_tanpa_tutup`); other releases keep today's maintenance path.
- Check RAM (two stacks plus migrate on the 4 GB droplet), one scheduler at a time, clear the Redis cache on switch.
- Rolling back the code does not roll back the database: a bad migrate still means a restore.
- Test in the local Multipass VM first.
- Also: the migrate runs in the operator's SSH session, so a dropped connection kills it and leaves the site in
  maintenance mode (2026-12-18, v0.0.107). Run it detached (or under `async`/`poll`) so it survives.

## DO / LO / SPA numbers from Pertamina's mySAP (Abel 2026-12-18)

The plan is to take DO, LO and SPA numbers straight from Pertamina's mySAP, so neither the cloud nor the gate
operator types them. Blocked: Pertamina has not given us the data or an API yet. Until then Abel does not want the
gate operator to type document numbers by hand; the interim idea is a photo of the one-page document on the
spbe-gate tablet, read by OCR (under discussion, not agreed; no barcode on today's documents, real sample not yet
in hand, read every field). Later plan: the cloud turns each mySAP document into a QR the gate scans; the QR should
carry only the document's id (or be signed), with the data from the PC's synced list, so a printed QR cannot be
forged. When mySAP arrives: who calls whom (pull or push),
the number formats, and whether the cloud-made SPA/LO (`bpt/dokumen_spbe.py`) stays as a fallback.

Interim OCR, free (Abel 2026-12-18: no paid AI reader): PaddleOCR (Apache-2.0) on the PC SPBE, offline, no cost
per scan, the photo never leaves the site. It returns raw text only, so:

- Fill by pattern what has a clear shape: the plate (checked against the truck's RFID/ANPR plate), dates, the
  cylinder count.
- The rest (e.g. the LO number, until the real format is known) the operator picks by tapping the text on the photo,
  never typing; the operator confirms every field before the gate decides.
- Keep the photo as evidence; once a real document is in hand, add per-format rules so most fields fill themselves.

Risks: more misreads than an AI reader (crumpled paper, stamps, a tilted shot), so the confirm step stays; about
0.5-1 GB RAM and an estimated 1-3 s per page on the mini PC (not measured). A forged paper still passes until
mySAP data can be matched. Next step: try PaddleOCR on Abel's Tab A11 test photo on the Mac to measure accuracy and
speed, then write the spbe-gate spec.

Simulated mySAP button (Abel 2026-12-21, built, v0.0.123): Dokumen SPA/LO has a "Simulasi mySAP" button
(`dokumen_spbe.simulasi`) that makes up to 10 SPA and 10 LO per press as if mySAP sent them (stored `sumber`
"Simulasi mySAP"; the gate gets them as CLOUD with `created_by_name` "Simulasi mySAP (<user>)", so spbe-gate needs no
change). Only the SPBEs in `dokumen_spbe.SIMULASI_SPBE` (UJBS) take them, because a simulated document is a real pass
at the gate. Left: empty `SIMULASI_SPBE` before go-live and cancel the simulated rows on the real cloud
(`docs/deploy-prep.md`); remove the button, `simulasi`, the Select option, `spbe.SUMBER_KODE`'s entry and
`_uji_simulasi` once mySAP is connected; a distinct origin badge on the gate would need a gate migration (its source
CHECK takes CLOUD and GATE only).

## Face ID enrolment online, from any device, through a queue (Abel 2026-12-18)

A driver registers their face from a web page on any phone or laptop, not only the spbe-gate tablet. The cloud
only enrols; the gate's 1:few check stays on the PC SPBE (under a second, works offline).

1. An admin of the PT or MOR makes a one-time invite link per driver (expires in about 24 h) and sends it, e.g. by WA.
2. The driver opens it, gives consent (UU PDP), the browser camera runs a liveness challenge (turn the head, blink) and
   sends 3-5 frames. A quick quality check runs in the browser first (face found, not blurred; spbe-gate's
   `quality.py` rules), so few enrolments fail after the driver has left.
3. The server answers "diterima" at once and `frappe.enqueue` makes the embedding (YuNet + SFace, as on the PC); the
   status becomes "Aktif", "Perlu dicek admin", or "Gagal, daftar ulang".
4. No approval for every enrolment (the invite is already the admin's act, and the gate confirms below). An admin
   reviews only the flagged ones: a borderline liveness score, or a face already enrolled under another driver (a 1:N
   duplicate check against every template of that MOR). An active template goes to the driver's PC SPBEs.
5. The first gate pass confirms it (phone and gate photos differ), by the match score:
   - high: the barrier opens and the gate-camera frame is stored as an extra template;
   - borderline: no automatic opening; the gate keeper checks the driver against the SIM/KTP and decides with a
     reason (the existing override and audit log); if accepted, the gate frame is stored;
   - low: refused, the driver enrols again.
   A gate frame is stored only after a strong match or a person's check, so nobody can teach the system a different
   face.

Liveness: phase 1 is the head-turn/blink challenge plus MiniFASNet (already in spbe-gate). Phase 2: a colour flash
challenge (the screen flashes a random sequence such as white, red, blue, yellow, green, and the reflection on the face
is checked against it; it beats replayed videos). Its limits: weak in bright light or sunlight, a seizure risk (show a
warning, at most 3 flashes a second), and the analysis must be built or bought from an eKYC SDK vendor.

Guards: HTTPS (the browser camera needs it), a cap per link and on photo size, frames encrypted and deleted after
processing (except an archive photo kept on purpose), the consent stored. Risks: a phone camera has no IR, so liveness
is weaker than the kiosk's; a new driver cannot pass a gate until the template reaches its PC (a manual path is
needed while the SPBE is offline); face data must stay in Indonesia under PP 33/2026, and DigitalOcean has no
Indonesian region (fine for the pilot, not for production). Sizing estimate (not benchmarked): about 0.5 KB per
template plus about 150 KB per photo; a Basic 2 vCPU / 4 GB droplet ($24 a month) carries the queue for 600 SPBEs.
Decide with Mas Samuel: who issues invites and reviews flagged enrolments (PT owner or MOR), the photo retention, the
three match score bands, and whether phase 2's colour flash is built or bought.

## Site PC updates from the cloud: the first signed release (Abel 2026-12-20)

Built and merged (bpt #213, #218, #221 and #228; agen-lokasi; spbe-gate #116 to #119 on `dev`). PCs now update from
the cloud (Done lines below). Left:

- Fallback when the cloud path cannot be used: `sudo spbe-gate update <file.run>` over the LAN or the Headscale VPN,
  with a manual semver tag before each installer build (spbe-gate's `setup-pc-spbe` skill). No public GitHub release:
  the installer bundles the private agen-lokasi code. Never target v0.1.8 (its `spbe-tls` exits after the swap) or
  the withdrawn v0.1.11.
- Risks to watch: a migration that cannot be rolled back (back up the edge DB before each update), a bad release
  reaching every PC at once (roll out to one PC, then the rest).
- Done 2026-12-21: v0.1.8, v0.1.9 and v0.1.10 signed and published; the VM (PL-00014) and pc-spbe-01 (PL-00012,
  07:12 WIB, 0.1.9 -> 0.1.10) updated from the cloud. Rollback tested 2026-12-21 07:48-07:53 WIB: a deliberately
  broken signed v0.1.11 (v0.1.10 with spbe-edge exiting at start) on the VM PL-00014 swapped in at 07:50:56, failed
  the health check and came back to 0.1.9 by itself ("dikembalikan", kode `layanan`); the gate was down about 2.5
  minutes. v0.1.11 is withdrawn (Ditarik); the next real release is v0.1.12.
- Done 2026-12-21: the Bengkel page's new PC update facts and buttons (PR #228) are live on the cloud as v0.0.122
  (08:50 WIB, playbook `failed=0`, checked in Desk by Abel). PL-00014 follows the default again after the test.
- Done 2026-12-21: the Bengkel page's PC update line tidied (labelled facts, real buttons, "terbaru" chip,
  "memeriksa gate", Ambil rilis field "Versi"; Frappe had translated the label "Tag" to "Menandai").
- **Show an update's progress on the Bengkel page (Abel 2026-12-21).** After "Update sekarang" the PC row only
  shows the chip "menunggu update" and the button disappears, so nobody can tell whether the PC has picked up the
  order, is waiting for an empty lane, is downloading, installing or checking health, or is stuck (pc-spbe-01,
  0.1.10 -> 0.1.12, 11:20 WIB). Wanted: one line per stage with its time (ordered, received at lapor, waiting for an
  empty lane and why, e.g. an open visit, downloading with size, installing, health check, done / rolled back with
  its kode), and a hint when a stage takes longer than expected. Needs the PC to report its stage in `lapor`
  (kontrak-pembaruan-v1 addendum, agen-lokasi `perbarui.py`) and the cloud to keep it on Perangkat Lokasi; the
  page already refreshes live from `perangkat.kabar`. Also: say why "Update sekarang" is gone ("sudah dijadwalkan")
  and offer a way to cancel the order.
- **spbe-gate: a cloud update installs no new system packages (Abel 2026-12-21).** `install.sh` runs its apt step
  only on a full install; `--perbarui-bangun`/`--perbarui-pasang` skip it, so pc-spbe-01 updated to v0.1.12 lacked
  `python3-argon2` and `cctv.sh` failed. Fix in spbe-gate: install the package list in the build stage too (the
  gate keeps running), and fail the build, not the swap, when apt fails. Until then: `deploy/ansible/README.md`,
  CCTV relay, Order.

## Bengkel page: PC list per card and a PC's own name (Abel 2026-12-16)

- Each bengkel/SPBE card shows at most 3 PCs; the rest scroll inside the card, so a site with many PCs (UJT52 has 4,
  two of them Dicabut) does not stretch the row. Add a search box over the card's PCs (name, PL number, status).
- A PC gets a free name typed at Tambah PC (e.g. "PC SPBE Main", "PC SPBE Gate"); today only its record number
  (`PL-.#####`, Perangkat Lokasi `autoname`) shows, which tells the owner nothing. New Data field on Perangkat Lokasi
  (keep `PL-#####` as the record name: agen-lokasi, certificates and logs use it), required in the Tambah PC dialog,
  editable later from the card; plain text only, no HTML (`utils.nama_aman` rules, it is drawn on the page), unique per
  site. Show "PC SPBE Gate · PL-00008" on the card, in Perangkat Lokasi's list and the alarm texts.

## Auto-deploy to the demo on a release tag (Abel 2026-12-09, later)

Today every demo release needs Abel to run the Ansible playbook by hand (sudo and vault passwords). Plan, not started:
after `image.yml` builds a `vX.Y.Z` image, a job in a GitHub Environment "demo" connects by SSH to the demo droplet
with a key locked to one forced command, `deploy-demo.sh <version>` (pull the image, swap the containers, migrate,
restart the backend, check /login shows the version, update the inventory's `bpt_image`). The `deploy` account may run
only that script with sudo. Ansible stays for new servers and server config. The bptauto cloud stays manual (or an
Environment approval). Risks: the repo is public, so the job runs only on our tags, never on a PR; a bad release
reaches the demo without a pause (roll back by releasing the previous version).

## Bounding box on the camera card: after the demo, Abel 2026-12-09

Not for the demo: the panorama alone is clear enough, and a box drawn into the photo would also go to Claude and the
Telegram team, who must see the raw cylinder. The proper way, when the PC BPT's camera path is real:

- nexio sends the NRP and PROD text boxes (pixel coordinates on the panorama) beside the read; the PC BPT passes them
  through `retest.kirim`/`kamera.unggah` (a contract change, kontrak-retest-v1 bump).
- Stored as data on the retest (a new hidden JSON field, not replicated like `foto_kamera`), never burned into the photo.
- BPT Live's camera card and the Retest Tabung form draw it as an overlay that can be switched off.
- A box means "where the camera found the text", not who settled the value (Claude or the team may have changed it).

## PC BPT: camera at the first and the last station, Abel 2026-12-01

Replaces the cancelled machine path (2026-11-17) and the demo shortcut `kamera.terima` (a System Manager key on the PC).

- **Design:** `docs/superpowers/specs/2026-11-28-jalur-retest.md` (revision 2, 2026-12-01); **plan:**
  `docs/superpowers/plans/2026-12-01-jalur-retest.md` (approved and built, 2026-12-02). The PC BPT assembles one retest
  per cylinder and sends it whole to a new `bpt.retest.kirim`; photos in their own queue to `bpt.kamera.unggah`.
  agen-lokasi polls nexio-pro-vision (OCR) for the cameras and reads the scale itself (`agen/timbangan/`, drivers
  dummy, serial, Modbus).
- **For now** (Abel): a camera at station 1 (reads the NRP and production date: the cylinder's id, opens its retest) and
  one at the last station (reads it again: the retest is done). A doubtful read goes to the second reader (`baca_manual`).
- **Photos:** every photo is sent (evidence), compressed only without loss the OCR can see. Measured on Vicki's
  panoramas: WebP lossless 2.9 MB (PNG 7.6 MB) changes no read; lossy formats change 1-7 of 116
  (`docs/questions.md`, section P).
- **Open:** `docs/questions.md` K, B and P (the stations in between, the scale's output, photo retention).
- **Merged 2026-12-02:** bpt #112 (contract `kontrak-retest-v1`, `bpt.retest.kirim`, `bpt.kamera.unggah`, `lapor`
  sends the layout, v0.0.58); agen-lokasi #9 (runs as a PC BPT, the scale module), #10 (two cameras from nexio, WebP
  lossless), #11 (sessions, sending, photos). End to end through the real nginx on cloud.localhost passed (one
  cylinder, its retest and both photos; E1). Released as v0.0.58 and live on the bptauto cloud (2026-12-02,
  `bptauto.smagri.id`, device host `device-bptauto.smagri.id`), so a real PC BPT can now be tested against it; the
  demo ran v0.0.60 from 2026-12-03, v0.0.66 since 2026-12-09 (the demo shortcut `kamera.terima` stays there until B4).
- **Blocked:** a camera+scale-only retest is held on the PC (`docs/questions.md` B4: who supplies `kelas`, `kode`,
  `kode_pabrikan`, `no_seri`, `p1`/`p2`). Abel sends Samuel the ready message at the top of `docs/questions.md`
  (not sent yet, 2026-12-07). Meanwhile a test PC can set `kamera.json` `"sesi": {"uji": true}`
  (agen-lokasi #13, 2026-12-07): the missing keys get `UJI` sample values so retests and photos reach the cloud.
- **Lossless photos (P6, task N1):** done in nexio-pro-vision PR #17, released as nexio v0.2.0 and installed on the
  PC AI (2026-12-06, GPU e2e passed); the camera project must save PNG. nexio's own
  `TODO.md` and `QUESTIONS.md` track its side (Q1: no token for now).
- **Done 2026-12-03 (PR #126, released as v0.0.60 and live on the bptauto cloud and the demo the same day):** e2e check 13 (a fake PC BPT's
  retest and photos reach the copy; checks 1-13 passed on cloud2/onprem2) and the second reader on this door (the
  first station's photo holds a doubtful read, at most `bpt_kamera_tahan_harian` 400 a day per BPT).
- **Not yet:** removing the demo shortcut (`kamera.terima`, `kamera_jembatan.py`, `pinjam_foto`: the demo still needs
  them until B4 is answered). Spot checks and the daily recap count PC reads since v0.0.60 (PR #128, `kamera.asli()`).
- **Next (Abel 2026-12-03, suggested order):**
  1. A real PC BPT against the bptauto cloud. Done 2026-12-07 on the PC AI (bengkel PT UJI PC AI, `PL-00001`):
     activation, `lapor` with `tata`, both cameras (`nexio_tiruan.py`), sessions held as expected (B4); it found the
     main vhost 404ing the Bengkel page's `bpt.perangkat.*` (fixed, PR #138, live). With agen-lokasi test mode on
     (#13) retests RTB-0000001.. reached the cloud (kelas R2, `UJI-` codes, sender the PC account), the photo attached
     and on BPT Live's camera card (one photo each: the fake camera sends one image to both stations). Left:
     - a doubtful read reaching the second reader (needs the cloud's Telegram keys);
     - the cloud passes a retest with no weight (no scale on the PC AI: Berat Aktual 0, status Lulus); decide whether
       a retest without `berat_aktual` should be marked for review instead (`retest.periksa_retest`).
- **Tablet page (plan A6), on hold** (Abel 2026-12-02): not Samuel's request, it came from the design (D3). Build it
  only after Samuel answers K2 (does the stamp hold `kode_pabrikan` and `no_seri`) and B1 (which machines have an
  output). If both are yes, only `kelas` is left to type: one tablet at Seleksi, not one per station.
- **Later, before the pilot PC is installed at a BPT** (Abel 2026-12-02: after the plan's phases):
  - A technician PIN for the PC's local pages (status, activation, tablet pairing), set and rotated by a developer on
    the Bengkel page; the cloud keeps only its hash and sends it in `lapor`'s answer (bpt and agen-lokasi). Tablets
    pair with it.
  - `install.sh` turns off console autologin.
  - An install checklist in agen-lokasi's runbook: BIOS password, no USB boot, locked box, an OS password per PC in the
    team's password manager (never set from the cloud: the agent would need root, and a breached cloud would own every
    PC).
  - Disk encryption: Abel thinks it is not needed; open as `docs/questions.md` C5 (suggested: TPM auto-unlock).
  - Remote access for developers (Abel 2026-12-04, on hold until a PC is installed at a real BPT): Headscale (the
    open-source Tailscale control server) on its own small droplet, never the app's (the app faces the internet; the
    VPN server is a key to every PC), set up by Ansible (role `dasar` plus a new role). `install.sh` joins the PC with
    a one-time key; ACLs let the developer group reach a PC (`headscale_teknisi` users: its SSH only) and no PC reach another; SSH still needs each
    developer's own key. nexio's UI is then opened through an SSH tunnel (`ssh -L 8100:127.0.0.1:8100`). Chosen over
    building our own on-demand tunnel (weeks of security code) and over Tailscale's free plan (non-commercial only).
    The nexio team already reaches PC AI over ZeroTier (nexio `deploy/setup-host.sh`); one VPN for both is worth
    deciding then. Tell Pertamina in the system's security description (`docs/questions.md` C6).
    Update: `vpn.smagri.id` is live since 2026-12-16 (droplet `bptauto-vpn`, playbook `deploy/vpn/README.md` on branch
    `feat/vpn-headscale`, PR #227); pc-spbe-01 and Abel's Mac are joined. Not done yet: joining the PCs from
    `install.sh`, the Bengkel page's PC info and SSH-command copy button (option A, agreed 2026-12-16), and RustDesk on
    the tablet (try adb appops on the Tab A11 first, Knox if the permission does not survive a reboot).
  - nexio-pro-vision on many PC BPTs (it is a shared product, not only BPT Auto; agree with nexio's owner): keep it
    generic, BPT logic stays in agen-lokasi. Open: (1) updates without a GitHub self-hosted runner on each PC (nexio
    ADR 0017; 300 runners don't scale and a stolen PC carries repo access), e.g. pulling a pinned image; (2)
    `NEXIO_API_HOST=127.0.0.1` on a PC BPT, a second layer behind the firewall; (3) a contract test in nexio's CI for
    the API agen-lokasi uses (`/api/projects/{id}`, `/api/inspections`, `snapshot?lossless=true`); (4) one VPN,
    ZeroTier or Headscale (above).
  - Done (agen-lokasi PR #12, merged 2026-12-07): `install.sh --bpt` closes incoming but SSH (`ufw`), so nexio-pro-vision is
    reached from the PC only; the agent alarms on a nexio project not keeping every image as PNG and on a JPEG photo.

## SPBE: real scale data, then an Asisten for SPBE, Abel 2026-11-30

Laporan SPBE (PR #95) and SPBE Live show made-up figures (DATA CONTOH; the gate's plates, drivers and the tank's kg too): no SPBE sends PERTA PAS scale readings yet.

- **Open:** `docs/questions.md` S1 (the scales: how many, where, what output). Suggestion there: a source of its own
  beside spbe-gate, through a local reader with an outbox that agen-lokasi pulls.
- Asisten for SPBE: done in v0.0.67 (live); the scale recap only for sample SPBEs
  (option C). Open: when an SPBE sends real scale readings (S1), `ringkasan_spbe` must read them instead of
  `spbe_laporan.hari`, and Laporan SPBE too; until then a real SPBE answers "Belum ada data timbangan dari SPBE ini."
- Not planned for SPBE: Alokasi, Persediaan, Surat Jalan (Pertamina's own systems cover them).

## Housekeeping after v0.0.50, Abel 2026-11-30

- Make the repository private again once GitHub billing is fixed. It was made public on 2026-11-29 only so the
  v0.0.48 image could build (Actions refused the job: failed payment or spending limit). The likely cause was GHCR
  storage (37 private image versions); cleaned to 5 on 2026-11-30.
- Dev sites on the bench: `onprem.localhost` is deleted (2026-11-30). `cloud.localhost`'s change log is dirty from
  2026-10-27; keep it for the gladi and the checks that name it, or move those to `cloud2.localhost` and delete it.
- Optional: let `e2e_salinan.sh siapkan` move a fresh copy's `SPK-<YYYY>-` counter past the cloud's SPKs
  (`docs/deploy-prep.md`, hand-over step 1). On 2026-12-01 a fresh `onprem2.localhost` passed checks 1-11 but check 12
  failed on `tolak` until `tabSeries` was set by hand; then all 12 passed (main 5a2137e).
- Optional: add `"Bash(tools/situs_dev.sh *)"` to `.claude/settings.json` `deny` (the developer's call; Claude does
  not edit its own permissions).
- Optional: rotate the bench's MariaDB root password (it was pasted in a chat on 2026-11-29; local only, 127.0.0.1).

## Renaming a sample site needs a hand step, Abel 2026-11-30

v0.0.49 renamed PT Patra Trading Ujung Berung to BPT Petras Ujung Berung. No patch renames an existing site, and
`reseed-layout.sh` keeps Plant Floors, so a plain reseed would have added a second site beside the old one. It was done
by hand on bpt.localhost, the local Docker stack and the demo (2026-11-30): rename the Company and Plant Floor
(`frappe.rename_doc`), wipe that site's sample records and stations, then `TANPA_HAPUS=1 reseed-layout.sh`.

- If a sample site is renamed again, add a rename step to `reseed-layout.sh` (or a patch) instead of a one-off script.
  (The demo droplet's one-off script, old `.bak` files, logs, `cadangan-nol`, `dasar-lama` and the 20261130_103029
  DB backup were removed on 2026-12-01; `.env.bak-v0.0.49` and the newest DB backup stay.)

## bptauto cloud: what is left before real data, Abel 2026-11-24

Context: everyone signs in on the cloud for now. On-prem is pending, not cancelled (Samuel 2026-11-24: "kedepannya pasti
jadi"), so keep every salinan code path working. Setelan Akses (PR #77) covers Pertamina on the cloud.

**Waiting on Abel or Samuel (blocks the items below):**

- Final bptauto domain (for example `bptauto.id` or `bptauto.com`), and whether the Desk is `app.` or `cloud.`. Frappe ties the domain to the site name and to every site PC's device host. Until it is chosen: no real bengkel, PC or Pertamina account, only test data on a temporary subdomain.
- Pertamina's answer on data location (Indonesia only, or Singapore allowed). This decides the provider (DigitalOcean has no Indonesian region; AWS, GCP or Biznet Jakarta do) and whether R2 backups are allowed.
- Questions for Samuel and Pertamina: `docs/questions.md` C1-C3.

**Production infra (built in PR #81, not yet run on a real server):**

- The playbook is `deploy/ansible/` (roles `dasar` and `app`, restic backups to R2, monthly restore test), tested in a
  local Multipass VM; runbook `deploy/ansible/README.md`.
- Still open: the first run on the final domain (the temporary smagri names below first; its inputs are ready); the R2 lock model
  (bucket locks, not S3 Object Lock; PR #81's notes).
- `~/Desktop/Projects/pertamina/testing/RENCANA-PINTU-DEVICE.md` is covered by the `app` role (checked 2026-12-01:
  device host on 443 by SNI, TLS 1.3 only on both names since `render.py utama --tls13`, inputs, rollback, and the
  `uji_gerbang_perangkat.sh` checks rerun by `periksa-app.sh` on the VM). Left: its `replikasi` block, when on-prem returns.
- Later: a staging server before many bengkels; two app servers and a database replica only when an SLA demands it.

**Servers (Abel 2026-12-01):** two new droplets in project "BPT Auto", no sharing with sawit; smagri
(`autoerp-prod`) is not touched.

- **Cloud:** droplet `bptauto-cloud-2`, 139.59.96.163, 2 vCPU / 4 GB (about $24 a month).
  - Temporary names: `bptauto.smagri.id` (Proxied) and `device-bptauto.smagri.id` (DNS only); test data only.
  - When the final domain comes, rebuild it, because the site name and the PCs' device host follow the domain.
  - Role `dasar` ran on 2026-12-02: a rerun gives `changed=0`, and `periksa-dasar` passes.
  - Made 2026-12-02 (secrets in Bitwarden, collection "Server & Backups", and in the vault): a Cloudflare account token (DNS Edit on
    `smagri.id` only, client IP 139.59.96.163), R2 bucket `bptauto-cloud-backup` (Standard, no bucket lock) and an
    Object Read & Write token limited to it and that IP; `cadangan_repo` is set in the inventory.
  - Telegram (2026-12-02, tokens in Bitwarden, joining other groups disabled): bot "BPT Auto Cloud Monitor" in group
    "BPT Auto Cloud - System Alerts" (`-1006006156198`, set as `pantau_telegram_chat`); bot "BPT Auto Cloud Camera"
    in group "BPT Auto Cloud - Camera" (`-1005910156740`): its token goes in Kunci API and the group id in Setelan
    Kamera after `make setup-cloud`, not in Ansible.
  - Device CA made 2026-12-02 on an encrypted USB (root and intermediate keys stay there; the three files the
    playbook reads are in `~/bpt-ca-perangkat` on Abel's Mac). `app_le_email` is set, Cloudflare is
    Full (strict) with Global Authenticated Origin Pulls on (2026-12-02). Role `app` ran 2026-12-02 (image v0.0.57,
    `failed=0` after the certbot fix): Desk answers 200 through Cloudflare and 400 straight to the IP, the device host
    has a valid Let's Encrypt certificate. The rerun gave `changed=0`; the first backup and restore test passed.
    setup-cloud (`pasang_server.sh cloud` on the server, `deploy/ansible/README.md` step 6) ran 2026-12-02 through the
    accounts, then stopped in `bpt.utils._check` (SPBE.validate refuses a new SPBE without a site in mode sumber; the
    check sets `flags.tanpa_lokasi` since v0.0.58). The rerun without that check (the server's copy of the script,
    edited by hand; copy the repo's again for the next setup) passed; Administrator and the developer sign in with OTP, both OTPs reset
    after a chat paste, and the camera bot sends to its group (its own bot, webhook on bptauto). The main vhost's nginx fix (`ganti_sandi` reachable) is live.
    Upgraded to v0.0.58 on 2026-12-02 (`bpt_image` bumped, playbook `changed=10 failed=0`): `/login` shows v0.0.58,
    Desk `ping` 200, the device host refuses `retest.kirim` without a certificate (403) and passes `aktivasi` to the app.
    v0.0.60 tagged and its image built on 2026-12-03 (PR #126 and #128 plus the maintenance page #123 and the frontend
    guard #127, both applied by role `app`). Upgraded on 2026-12-03 (playbook `changed=15 failed=0`): `/login` shows
    v0.0.60, `ping` 200, `retest.kirim` and `kamera.unggah` 403 without a certificate, every bundle /login links
    answers 200, `bpt-frontend-pulih.timer` enabled and its last run a success, Desk's vhost has the maintenance page.
  - Inventory: `deploy/ansible/inventories/bptauto-cloud`, kept out of git for now; its vault was filled with
    `isi-vault.sh` and encrypted on 2026-12-02 (vault password, deploy's sudo password, restic password and the
    device gate secret in Bitwarden; the restic password also has an offline copy; the sudo password file on the
    laptop is gone).
- **Moratel:** the office ISP, CepatNet/Moratelindo, cannot reach some DigitalOcean SGP1 blocks: `174.138.16.0/20`
  (the first droplet) and `163.47.8.0/22` (reserved IPs). Telkomsel and DigitalOcean itself can.
  - The cloud now sits on 139.59.x, which Moratel reaches. Do not use reserved IPs from that pool.
  - Before the first real PC connects, test `device-bptauto` from the main Indonesian ISPs (RIPE Atlas), and report
    the route to CepatNet.
- **Demo:** 1 vCPU / 2 GB (about $12) passed the VM test on 2026-12-02 (`deploy/droplet/README.md`, Demo on 2 GB):
  `PER_HARI=500`, `BPT_MEM_MARIADB=400m`, `BPT_MEM_QUEUE=300m`, `BPT_MEM_BACKEND=450m`, swap. Retest Demo on all 34 BPTs works too (about 175 a minute, not 204), and the first screens after a
  reboot take at most 3 s. BPT Live stays smooth with Retest Demo on all BPTs, and a hard power-off brings every
  container back. PR #115: Ansible keeps `configurator`, so `docker compose start` works, and restarts frontend last.
  - Bought 2026-12-02 (`bptauto-demo`, SGP1, reached from Moratel). Inventory `deploy/ansible/inventories/bptauto-demo`
    (out of git; local restic repo, own device CA `~/bpt-ca-perangkat-demo`, device host `device-demo-bpt.smagri.id`).
    The old smagri stack's nginx block in `smagri.conf` stays (sawit's file).
  - Live since 2026-12-02 16:00 on its own droplet `bptauto-demo` (Ansible, 30-day seed at `PER_HARI=500`, logins by
    `atur-sandi.sh`); the old bpt stack on smagri is removed. Its recovery plan is a rebuild, about 1.5 hours
    (`deploy/droplet/README.md`, Rebuild the demo); the first backup passed.
  - `cadangan_uji_pulih: false` applied 2026-12-02 (PR #118; the run changed only that timer): daily backups on, the
    monthly restore test off, since it refuses under 700 MB free.
- **Cloud restore test, production-grade target:** run `bpt-uji-pulih` on another machine (a throwaway VM or droplet
  that pulls from R2), not beside the live site, before real data goes in. Today it runs on the cloud itself.

**Playbook review (2026-12-01, before the first real run).** No critical findings. The 7 important ones and most of
the minor ones are fixed on branch `fix/ansible-production`:

- The lock-out check is now a real `ssh` from the laptop as deploy.
- Backups get a 3 h timeout, an `OnFailure` alert, and an alert when the success stamp is over 26 h old.
- An upgrade goes backup, maintenance mode on, queue and scheduler stopped, new image, migrate in `tools`, maintenance
  mode off.
- The restore test uses `docker rm -fv` and refuses a snapshot older than 2 days.
- deploy is out of the `docker` group.
- `bpt-pantau` checks certificate and CRL expiry.
- Desk requires Cloudflare's origin-pull certificate (Authenticated Origin Pulls).
- Smaller items: honest `--check`, old SSH rules removed, swap, image pruning, a reboot alert, alerts to Telegram (Abel 2026-12-01, not
  Discord) with the bot token kept out of argv, and an apt lock timeout.

Still to do:

- The Camera bot joins its group with join groups enabled, as the Monitor bot did.
- The R2 delete or lock model (the bucket has no lock today; decide before real data goes in).
- The root password on `bench new-site`'s command line (first run only, inside the container).

**When on-prem returns:**

- Before the copy's first push, move Alokasi and SPK (with the SPK name counter) from the cloud to the copy once (`docs/deploy-prep.md`).
- Pertamina's cloud sign-in stops by itself once `bpt_replikasi_klien` is set.

**API for IT Pertamina:**

- Do not build it until Pertamina says which data, how often, and how they authenticate.
- Plan: a read-only `/api/v1/...` with documented, aggregated data (not raw tables), one integration account per client, changes-since cursors from the change log, rate limits and an audit log. Our nginx acts as the gateway (certificate plus IP allowlist, like the device host); a separate gateway such as Kong comes only with many consumers.

## English code names (stage 2), Abel 2026-11-19

The repo text is English (CLAUDE.md, "The repo is English"), but most of our own code names are Indonesian: about
1,600 function, variable and constant names in 114 files, and 143 file names (`peran.py`, `blokir.py`,
`kunci_api.simpan`, `KUNCI`, ...).

- Rename internal names to English one module per PR, each PR running that module's `_check`s and the Desk tests.
- Keep the names that live in databases or are called from outside: DocType and field names, whitelisted method
  paths called by site PCs (`perangkat.*`, `spbe.kirim`), site config keys and values (`bpt_mode` = tunggal / sumber
  / salinan), role names. Renaming those needs data migrations on the cloud and every on-prem copy, plus changes in
  agen-lokasi and spbe-gate.
- Update CLAUDE.md, `.claude/rules/` and the skills in the same PR as each rename.
