# TODO

Open work that is agreed but not scheduled. Newest first. Remove an item when its PR is merged.

## After v0.0.114 (mySAP look, My Home), Abel 2026-12-20

- SPBE Live's link `?plant_floor=PT%20Chunur&tata=ujb` stopped at MOR 3's map on the demo (v0.0.114) instead of
  opening the Ujung Berung twin. Check whether the twin opens from the pin and from the link (PR #214, `twin.md`).
- Desk home: the Sistem and Pengguna cards have no subtitle line (`brand.bundle.js` `KETERANGAN`).
- Local bench: `bpt-bench/apps/bpt` and `bpt.pth` point at the worktree `bpt-mysap` (branch `feat/spbe-mysap`,
  merged as PR #215; another session also works there). Point them back at `bpt` once `bpt` is on current main, then
  remove the worktree and the merged branch.
- PR #213 (site PC updates from the cloud) is held: placeholder `rilis.KUNCI_PUBLIK`, nginx, token and key setup,
  `bengkel._check` and `replikasi.auth._check` not run. Handled in its own session.

## SPBE Live: "Nonaktif" badge in the twin, Abel 2026-12-18

Since v0.0.109 a deactivated SPBE's pin on SPBE Live's map is greyed with a "Nonaktif" tag, like BPT Live's. BPT Live
also puts a grey "Nonaktif" badge on the twin of a deactivated BPT (`bpt_live.bundle.js` `tandaNonaktif`); SPBE Live's
twin has none yet. Add the same badge in `spbe_live.bundle.js` from `situs`'s `nonaktif`, removed on the way back to the
map, and note it in `twin.md` (SPBE Live).

## SPBE Ujung Berung in SPBE Live: open questions, Abel 2026-12-20

Its own site shipped in v0.0.113 (code `UJBS`, confirmed), its sample SPBE in v0.0.115 (`setup.SITUS`). Left:

- The driver's side on the way out (the gate keeper hands the papers on the cab's near, south side, as Abel asked);
  the backoffice yard south of it is still wide (it follows the building's fence).
- Not built: pipes and a pump house at the tanks; the trucks' companies are sample names (SIMULASI).
- `tools/spbe_live_desk.mjs` covers CNR's standard site only, and expects one `master-spbe` sidebar link where main has
  three (fails on main since the Master SPBE menu).

## One PT, a BPT and an SPBE: v0.0.106, Abel 2026-12-17

Shipped on `feat/pt-dua-lokasi`: one Company may run one BPT and one SPBE (`bengkel.tambah_lokasi`, "+ Tambah SPBE" /
"+ Tambah BPT" on the Bengkel page), one owner per PT, deactivation per site, owners scoped by their roles' site kind,
SPBE roles locked out of stock, DOs, customers and the gudang. Released as v0.0.106 (PR #203, tag and image
2026-12-18); the cloud is live on v0.0.106 since 2026-12-18 (the five cloud owners' roles matched their sites' kind
before the deploy); the demo still runs v0.0.100. Left:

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

## SPA/LO/DO from MySAP as a QR code (Abel 2026-12-17, idea)

If Pertamina gives us MySAP data, the cloud receives the SPA/LO/DO documents from MySAP (instead of people typing them
in Dokumen SPA/LO), makes a QR code per document, and the gate tablet only scans it (spbe-gate T-81). Needs from
Pertamina: MySAP API or export access, and whether a QR may be printed on the paper the driver carries. Open: sign the
QR's content, so a printed copy of another truck's QR is refused, and keep the typed number as the fallback.

## Driver face registration hosted centrally (Abel 2026-12-17, idea)

Register a driver's Face ID remotely, not only at the gate; the driver's data must land in our system and reach the PC
SPBE (spbe-gate T-82). First on the office PC AI, later a VM or a new service: size the server for registration only
(detection, embedding, liveness per photo; CPU or GPU, registrations per minute). Face data is specific personal data:
encryption, DPIA and storage in Indonesia before real drivers.

## Site PC updates: manual until the cloud path is built (Abel 2026-12-18)

Until "Site PC updates controlled from the cloud" (below) is built, a PC SPBE is updated by hand: `sudo spbe-gate update
<file.run>` over the LAN or the Headscale VPN, with a manual semver tag before each installer build (spbe-gate's
`setup-pc-spbe` skill). No public GitHub release: the installer bundles the private agen-lokasi code.

## Reason minimum 2 characters: v0.0.104, Abel 2026-12-17

Merged (PR #200): `spbe.kirim`'s reason fields (override `reason`, visit `substitute_reason`, dokumen
`edit_reason`, ketidaksesuaian `reason`) and Dokumen SPA/LO's edit reason take 2..500 characters, its cancel reason
2..300 (was 10, cancel 5); an edit's reason still refuses one repeated character. Left:

- Deploy v0.0.104 to the cloud before spbe-gate's 2-character rule goes to a PC: an older cloud refuses a short
  reason with the permanent `reason-rentang` and the item stays in the gate's queue.
- Run `bpt.spbe._check_kirim`, `bpt.dokumen_spbe._check` and `node tools/dokumen_desk.mjs` on a bench.

## Master SPBE and the SOP gate flow: v0.0.102 + menu v0.0.103, Abel 2026-12-17

- v0.0.105 (PR #201, merged): the 1 truck = 1 crew rule is dropped, a crew belongs to its PT and drives
  any of its trucks; the Awak dialog and list have no Truk; nothing to migrate (an old row's `vehicle_id`/`plate` are cleared on its next save).
  Gate side merged too (spbe-gate #99: a crew of the truck's PT passes, another PT's is held); next there: two roles
  only (Gate Keeper, Developer) with `manager_hold` off. Deploy: v0.0.106 carries it (cloud inventory bumped, the demo's still says v0.0.105; Abel runs the playbook).

Cloud side built on `feat/master-spbe-sop` (specs `2026-12-16-master-spbe-cloud-design.md`,
`2026-12-17-alur-gate-sop-design.md`, contract `2026-11-14-kontrak-spbe-v1.md` 4.1, 4.10-4.12). Left:

- Order: the cloud first, then spbe-gate's side. An older cloud refuses the new visit fields, `ketidaksesuaian`,
  `palang` and the four new doors.
- Deploy v0.0.106 (carries v0.0.103's Master SPBE menu, PR #198) to the cloud and the demo: the inventories
  are bumped, Abel runs the playbook. Patch `master_spbe_mor` runs on migrate (gate-made masters get their SPBE's
  MOR). Then check in Desk as a MOR user: the tile Master SPBE, its sidebar Dokumen SPA/LO, Perusahaan Angkutan,
  Kendaraan, Awak.
- End-to-end test with a real PC SPBE: `tarik_master`, a GR from a BAST and a GI from an agent truck leaving.
- Open points: the bon printer model, the opening stock balance per SPBE, the PDF's contradiction on who decides the
  exit.
- Not built yet: face templates and the photo upload.

## SPA/LO without a quantity: v0.0.100, Abel 2026-12-16

The cloud side is merged (an empty quantity stored as 0, `spbe.kirim` accepts a dokumen `qty` of 0). Left:

- Merge spbe-gate's companion branch `feat/dokumen-tanpa-jumlah` (the gate shows "Tanpa jumlah", no variance or
  quantity check for 0; its history and the LO checklist question too) only after this cloud version is live: an
  older cloud refuses a gate document with qty 0 (`qty-rentang`).
- Deploy (v0.0.106 carries it, item above), then test an LO without a quantity end to end (cloud → gate pull → gate
  in/out → status back to the cloud).

## Site PC updates controlled from the cloud (Abel 2026-12-16)

Each PC SPBE (and later PC BPT) checks for an update every night at 02:00 WIB and installs it only when no vehicle is
in a lane; our team controls it per PC from the Bengkel page. Spans bpt (cloud), agen-lokasi and spbe-gate.

- Bengkel page per PC: installed version (from `lapor`), target version (a release of `main`, never `dev`), auto
  update on/off, and the last update's result (done, rolled back, waiting for an empty lane).
- `perangkat.lapor`'s answer carries the target version, the bundle's address on the device host and its signature;
  the PC fetches it over its mTLS certificate (no GitHub token on any PC).
- Signed bundles (spbe-gate T-53's rest): the PC refuses a bundle whose signature does not verify; the signing key
  never sits on the cloud server.
- On the PC: keep the previous version, run `deploy/pc-spbe/cek.sh` after the install and roll back on a failure,
  report the result in the next `lapor`.
- Risks to settle first: a migration that cannot be rolled back (back up the edge DB before each update), a bad
  release reaching every PC at once (roll out to one PC, then the rest).

## Bengkel page: PC list per card and a PC's own name (Abel 2026-12-16)

- Each bengkel/SPBE card shows at most 3 PCs; the rest scroll inside the card, so a site with many PCs (UJT52 has 4,
  two of them Dicabut) does not stretch the row. Add a search box over the card's PCs (name, PL number, status).
- A PC gets a free name typed at Tambah PC (e.g. "PC SPBE Main", "PC SPBE Gate"); today only its record number
  (`PL-.#####`, Perangkat Lokasi `autoname`) shows, which tells the owner nothing. New Data field on Perangkat Lokasi
  (keep `PL-#####` as the record name: agen-lokasi, certificates and logs use it), required in the Tambah PC dialog,
  editable later from the card; plain text only, no HTML (`utils.nama_aman` rules, it is drawn on the page), unique per
  site. Show "PC SPBE Gate · PL-00008" on the card, in Perangkat Lokasi's list and the alarm texts.

## PC SPBE identity from the activation: v0.0.94, Abel 2026-12-14

Branch `feat/aktivasi-identitas-spbe`. A PC SPBE's activation answer carries `spbe: {kode, nama}`, which spbe-gate's
production installer (`deploy/pc-spbe/install.sh`, its T-51) builds the PC's Site from. Release order: this bpt
release to the cloud first, then agen-lokasi (`feat/identitas-spbe`) and spbe-gate (`feat/installer-produksi`). Then
Abel tries the installer on a real PC SPBE (spbe-gate T-52).

Done: v0.0.94 live on the cloud, agen-lokasi #16 and spbe-gate #27 merged; the installer activated VM PCs PL-00007
and PL-00008 for UJT52 (2026-12-14). What remains is spbe-gate's: the real PC SPBE at the Thursday 2026-12-17 trial
(its skill `setup-pc-spbe`).

## Asisten less strict: v0.0.93, Abel 2026-12-12

Branch `fix/asisten-longgar`. The Asisten refused "Bisa ngomong bahasa Cirebon?" as chit-chat, then answered in
Cirebonese one message later. `SYSTEM_UMUM` now also lets it explain its topics' work, LPG and Pertamina's role from
general knowledge, how to use PERTA PAS, and any request about how it answers (language, dialect, length); voice
changes point to the panel's Suara asisten. Release v0.0.93 and deploy (prompt only: no migrate change, no build).
Then ask the demo Asisten "Bisa ngomong bahasa Cirebon?" and "Apa bedanya R1 sampai R4?". Known limit: in a regional
language Haiku still mixes in Indonesian, and tables stay Indonesian. Decision to confirm (Abel): an SPBE-only user now
hears what a BPT retest is (and a BPT-only user what an SPBE does) as general knowledge, never data, site names or
screens; Haiku explained it even when the prompt said no, so keeping the 2026-12-09 "never meets the other side" for
concepts would need a code-side filter, not a prompt line.

## "Functional Test" on the demo: v0.0.88, Abel 2026-12-10

Branch `feat/functional-test`. The pressure test station is "Functional Test" on every layout (was "Functional Test /
Uji Tekan Tabung", SMD "Uji Hidrostatik", CMG "Fungsional Test", UJB "Hydrostatic Test"). Release v0.0.88 and deploy;
migrate's patch `functional_test` renames the stations (121 of 121 on the local Docker stack). Then check BPT Live
(SMD station 3, UJB's 3D panel) and the cloud on its next deploy. Not done: old retests' trails keep the old name
(millions of rows on the demo; rewriting them would hold migrate, as on 2026-12-10 morning); the default twin.js
fallback name stays old until someone with `MotionClone/bpt-live/index.html` re-ports it (records show the new name).

## Auto-deploy to the demo on a release tag (Abel 2026-12-09, later)

Today every demo release needs Abel to run the Ansible playbook by hand (sudo and vault passwords). Plan, not started:
after `image.yml` builds a `vX.Y.Z` image, a job in a GitHub Environment "demo" connects by SSH to the demo droplet
with a key locked to one forced command, `deploy-demo.sh <version>` (pull the image, swap the containers, migrate,
restart the backend, check /login shows the version, update the inventory's `bpt_image`). The `deploy` account may run
only that script with sudo. Ansible stays for new servers and server config. The bptauto cloud stays manual (or an
Environment approval). Risks: the repo is public, so the job runs only on our tags, never on a PR; a bad release
reaches the demo without a pause (roll back by releasing the previous version).

## Halo Perta on the demo: v0.0.77, Abel 2026-12-09

PR #170 (Halo Perta wake phrase, voices per account in Suara Halo). The demo on 2026-12-10 runs on demo-bpt: release
v0.0.77 and deploy (migrate adds Suara Halo; build; restart backend). Then on demo-bpt: check `gemini_api_key` in
Developer > Kunci API (Tes), sign in as the demo account the presenter uses, register their voice (5 takes, quiet room,
mic close) and say "Halo Perta" once before the meeting. Still open: a real-microphone test (only TTS and one WhatsApp
voice note so far), a leak-hunter run on `bpt/halo.py` (stopped on a usage limit; checked by hand), and the DPIA line for
voice features (`docs/deploy-prep.md`). Local bpt.localhost still has the Tampomas sample SPBE: `peran`, `suara` and
`asisten` `_check` fail there on plain main too until migrate and seed with PT Chunur.

## Demo data leftovers (v0.0.71-v0.0.78, live on the demo), Abel 2026-12-09

- The retests seeded before v0.0.78 stay about 2.7 % afkir; a reseed changes them but deletes data, so only when Abel says.
- Paket Max's DO form (v0.0.71) is untested with a customer that has an address (the sample customers have none).

## Bounding box on the camera card: after the demo, Abel 2026-12-09

Not for the demo: the panorama alone is clear enough, and a box drawn into the photo would also go to Claude and the
Telegram team, who must see the raw cylinder. The proper way, when the PC BPT's camera path is real:

- nexio sends the NRP and PROD text boxes (pixel coordinates on the panorama) beside the read; the PC BPT passes them
  through `retest.kirim`/`kamera.unggah` (a contract change, kontrak-retest-v1 bump).
- Stored as data on the retest (a new hidden JSON field, not replicated like `foto_kamera`), never burned into the photo.
- BPT Live's camera card and the Retest Tabung form draw it as an overlay that can be switched off.
- A box means "where the camera found the text", not who settled the value (Claude or the team may have changed it).

## Sample SPBE renamed to PT Chunur: v0.0.75, Abel 2026-12-09

PT Tampomas Elpiji (TPM, Kab. Sumedang) is now PT Chunur (CNR, Kab. Cianjur), after the proposal film "SPBE CHUNUR
COMPANY". Migrate runs patch `spbe_chunur` (renames the seeded Company, Plant Floor and stations, records kept, no
account touched). Its owner and operator are seeded only on a dev site with `bpt_demo_sandi`; on the demo our team makes
them by hand. Check SPBE Live, Laporan SPBE and Data Kendaraan on the demo, then remove this entry.

## User list columns and Plant Floor tabs: v0.0.74, Abel 2026-12-09

PR #165, live on the demo. Still open: the Plant Floor breadcrumb reads "Laporan SPBE / BPT" for Pertamina (the SPBE sidebar lists Plant
Floor too); cosmetic.

## Camera samples: one NRP format and the old photos gone: v0.0.73, Abel 2026-12-09

v0.0.73 and v0.0.86 (unreadable NG samples) are live on the demo; run `kamera.isi_contoh` after every refresh.

- **NRP format question:** `docs/questions.md` K5. The stamp reads `NPB 1-113-002-211031-6`; nexio and the PC AI's
  register keep the middle 12 digits. If Pertamina's NRP is the whole label, nexio and bpt's No. Seri change after the demo.
- **Production date:** PROD reads on about 1 in 10 PC AI panoramas: the camera often cuts the handguard's top row,
  which the PC AI team should frame in.

## Asisten PERTA PAS: after v0.0.68, Abel 2026-12-09

PR #152 (v0.0.67): the Asisten for SPBE owners and operators, one "Asisten PERTA PAS" per user, BPT and/or SPBE topics
locked in code and prompt. PR #153 (v0.0.68): the voice's vendored modules served as `.js` (nginx served `.mjs` as
`application/octet-stream`, so the voice never loaded). Live on the demo and the bptauto cloud since 2026-12-09
(Ansible).

- **Waiting on Abel:** `gemini_api_key` on the demo and the cloud (Developer > Kunci API, a paid-tier key), then talk
  once by hand (the wave button, a right ⌥ tap, "Halo Perta" after registering a voice in the header mic button's modal), also as CNR's operator on its SPBE topic.
- **Cloud:** patch `akses_asisten_spbe` turned `asisten` and `suara` on for the SPBE roles; switch them off in Setelan
  Akses if a real SPBE owner should not have it yet (its gate data then goes to Anthropic and Google).
- **No voice fallback:** without Gemini the voice button shows an error and typed chat still works. Claude has no
  audio API. If Gemini proves unreliable, the cheapest fallback is the browser's own speech (Chrome speech recognition
  in id-ID, Claude, an Indonesian browser voice), as before 2026-12-07.
- **Housekeeping:** the local backup branch `wip/asisten-spbe` (left from the 2026-12-09 mix-up with PR #151) can go once
  Abel agrees; check the demo and the cloud for leftover `elevenlabs_*` keys in site config.

## Dasbor Rekonsiliasi: after v0.0.66, Abel 2026-12-08

PR #148: Dasbor Proses section Rekonsiliasi (the PETRAS pilot proposal's pages 12-13): four cards (tabung masuk,
evakuasi machine cycles, gap evakuasi and uji tekan), a cumulative per-hour line and the gap per day per machine; the
card row is 5 columns (two rows of 5). Spec `docs/superpowers/specs/2026-12-08-rekonsiliasi-dasbor-design.md`.
Released in v0.0.66 (no v0.0.65 tag) and live on the demo since 2026-12-09 (both now on v0.0.68).

- **Real figures later:** the machine cycles are DATA CONTOH on sample BPTs only (`dasbor.selisih`); a real BPT shows no
  Rekonsiliasi. Real cycles need a machine counter from the PC BPT (the jalur retest's `asal` mesin rows, or B1's
  `sumber_mesin`), parked while the focus is the demo (Abel 2026-12-08).

## BPT and SPBE in one app: after v0.0.62, Abel 2026-12-07

PR #143 (merged, released v0.0.62): "+ SPBE Baru" on the Bengkel page, one owner account across a BPT and an SPBE
(`akun_lama`), Pemilik SPBE on the owner's Pengguna screen, Nonaktifkan stopping an SPBE's PC SPBEs.

- **Deployed** on the bptauto cloud 2026-12-08 (v0.0.62).
- **Tested on the cloud by Abel 2026-12-08/09** (UI only): "+ SPBE Baru" (PT UJI PC AI SPBE) through its owner and the
  PC SPBE code; that Pemilik SPBE signed in (incognito) and created an SPBE User on its Pengguna screen. Found: its home
  showed Stasiun and Persediaan under a "BPT" heading (fixed in v0.0.66, PR #149).
- **Tested on the cloud by Abel 2026-12-09 on v0.0.66:** the Koordinat box; the SPBE-only owner's home without
  headings; that owner attached to a new BPT (PT UJI DUA PT, UJIDP) with "Pakai akun pemilik yang sudah ada": its home
  grouped BPT / SPBE / Lainnya, Tambah Operator offers both sites. Test data left on the cloud: PT UJI PC AI SPBE,
  PT UJI DUA PT and their accounts (Nonaktifkan them before go-live).
- **Decision:** deactivation is per site (`aktifkan(plant_floor, aktif)`, 2026-12-17). An owner whose deactivated site
  is not its last active one of its roles' kind (the PT's second site when it holds both owner roles, or another PT's)
  keeps reading the deactivated site's data (its User Permissions stay); an owner with no active site of its kind loses
  everything. Kept as is for now (the owner's own data); closing it means `peran.atur` dropping a deactivated site's
  Plant Floor scope.
- **Low risk, not fixed:** `aktifkan(0)` of one site racing `buat_pemilik(akun_lama=1)` on another PT can leave the
  owner disabled (no data exposed; `aktifkan(1)` brings it back). The two take different Company locks, and
  `_pemilik_aktif(..., semua=True)` reads only the target PT's owners, so it does not close this. Fix: re-read `enabled`
  and the other sites' `bpt_nonaktif` `for update` in `_pemilik_lama` after `_kunci_user`.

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
       a retest without `berat_aktual` should be marked for review instead (`retest.periksa_retest`);
     - ~~agen-lokasi: activation from the CLI does not wake a running agent~~ fixed in agen-lokasi PR #14
       (2026-12-07, a waiting agent notices the identity on disk within half a second); after merge, update the PC AI.
  2. ~~The demo to v0.0.61~~ done 2026-12-04 (playbook, checked by Abel).
  3. ~~The maintenance page seen live on the cloud~~ done 2026-12-06.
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
    a one-time key; ACLs let only the developer group reach a PC and no PC reach another; SSH still needs each
    developer's own key. nexio's UI is then opened through an SSH tunnel (`ssh -L 8100:127.0.0.1:8100`). Chosen over
    building our own on-demand tunnel (weeks of security code) and over Tailscale's free plan (non-commercial only).
    The nexio team already reaches PC AI over ZeroTier (nexio `deploy/setup-host.sh`); one VPN for both is worth
    deciding then. Tell Pertamina in the system's security description (`docs/questions.md` C6).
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
- Asisten for SPBE: done in v0.0.67 (live, see "Asisten PERTA PAS" above); the scale recap only for sample SPBEs
  (option C). Open: when an SPBE sends real scale readings (S1), `ringkasan_spbe` must read them instead of
  `spbe_laporan.hari`, and Laporan SPBE too; until then a real SPBE answers "Belum ada data timbangan dari SPBE ini."
- Not planned for SPBE: Alokasi, Persediaan, Surat Jalan (Pertamina's own systems cover them).
- Laporan SPBE and the grouped Desk home are live on the demo (v0.0.52, now v0.0.53, 2026-12-01); Abel checked
  both in a browser as Pertamina and as an SPBE owner (2026-12-01). From that check, v0.0.54 (PR #103): a screen the
  user may not open goes back to the Desk home instead of "Mohon Maaf!", and Laporan SPBE's dates stay on one line.
  It is live on the demo (2026-12-01 12:55); still to check by hand there: `/desk/user` as Pertamina lands on the home.
- v0.0.55 (PR #105, Abel 2026-12-01): SPBE Live and BPT Live no longer hang on a blank page or a stuck mark when a read
  is refused (they say so and retry on the next show), and fast Kembali presses go up one level each (twin, MOR,
  Indonesia, Desk) instead of doing nothing; plus the three parked Setelan Akses items below. Live on the demo
  (2026-12-01 15:20); fast Kembali checked there in a browser as Pertamina on both twins (to Desk).
- v0.0.56 (PR #106, Abel 2026-12-01): SPBE Live still showed "belum bisa dimuat" until a refresh after v0.0.55: the real cause was
  a null `frappe.route_options` (a direct load or a sidebar click), now handled; a pin into an SPBE's twin and back go
  under the PERTA PAS mark. Live on the demo (2026-12-01 16:10); checked there in a browser as Pertamina (the tile with a
  null `route_options`, the pin under the mark).
- v0.0.57 (PR #107, Abel 2026-12-01): SPBE Live's stations are numbered pins like the BPT twins', the name on hover. Live on the
  demo (2026-12-01 17:15); checked there by Abel (2026-12-01).
- v0.0.63 (Abel 2026-12-07): SPBE Live's trucks enter and leave through a simulated SPBE Gate (spbe-gate's fokus gate
  flow, HOLDs, logbook), west of the storage tank (x -29, z -36...-26); the tank stands on 4 loadcells and shows its kg (a PERTA PAS
  proposal); pins G1/G2/G3/T, 7 KPIs, a Gate panel. All simulated (DATA CONTOH). Live on the demo since 2026-12-08.
  Revised the same night after Abel's review: real gate hardware (a roadside RFID pole, a low plate camera, the Face ID
  on the gate keeper's tablet), red/yellow/green lamps, IN/OUT, a 10 m road, the Pertamina logo on the tank, the driver
  walking to the post and back, the floor ending with the road.
- v0.0.64 (Abel 2026-12-08): one gate for in and out (design artifact C1trpo1dLEychMa4SNHxyF): one 8 m lane used in
  turns, two 4 m arms opening together, the post south on the barrier line with the Face ID tablet on its west wall,
  stop lines 2,5 m before the gate, a purple RFID pole on the driver side and a blue plate camera per direction, a small
  lamp per device, the gate green only after every device is green; pins G1/G2/T. Open with Samuel/Abel: the real
  side trucks enter from and the longest truck (the drawing's orientation kept), the plate camera's ~60° angle (test on
  site).
- v0.0.66 (PR #149, Abel 2026-12-09): Bengkel Baru and SPBE Baru take one Koordinat box ("lat, lon" pasted from Google
  Maps); Desk's home groups ignore Stasiun and Persediaan (an SPBE-only Max owner saw them under "BPT"). Live on the demo
  since 2026-12-09 (Ansible). Not tested in Desk yet; no Desk test of an SPBE-only Max owner's home (`tools/spbe_live_desk.mjs` checks Pertamina and MBD only).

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

**Fixed 2026-12-03, live on the cloud (2026-12-03, playbook `changed=15 failed=0`: timer enabled and active, the
maintenance page in `bpt.conf`, v0.0.60) and on the demo (2026-12-03, `changed=5 failed=0`; upgraded to v0.0.60 the same day, `changed=10 failed=0`):** after a host reboot the frontend container
could keep the backend's old address (Desk 502 until `docker compose restart frontend`; found on the Multipass VM).
Role `app` now installs `bpt-frontend-pulih` (timer, every minute): backend ping 200 but frontend 502/504/no answer
twice 10 s apart restarts the frontend and alerts through `bpt-pantau` (`deploy/ansible/README.md`, Frontend guard).
The root fix (the frontend's nginx resolving `backend` per request) needs a change in Frappe's image template; not done.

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
- Done 2026-12-01, VM test on 2 CPU / 4 GB (like the droplet):
  - The first run as `-e ansible_user=ubuntu` found a missing stamp folder (fixed).
  - Reruns give `changed=0`.
  - `periksa-dasar`, `periksa-app` and `periksa-cadangan` pass. The only miss is the version line: `bpt:local` is
    v0.0.57, the branch v0.0.55.
  - The upgrade to a second tag ran backup, maintenance, migrate and services back in that order.
  - The nginx rollback works.
- Done on bptauto-cloud 2026-12-02: Let's Encrypt (certbot needed nginx installed first), the GHCR pull,
  Cloudflare AOP, the first R2 backup and restore test, and the Telegram alert (the bot had to be re-added with
  join groups enabled). The Camera bot still has to join its group the same way.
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
