# Plan: jalur retest (PC BPT to the cloud)

Status: approved and built, 2026-12-02 (bpt v0.0.58, agen-lokasi #9-#11; a camera+scale-only retest waits on B4). Design: `docs/superpowers/specs/2026-11-28-jalur-retest.md` (revision 2).
Open questions: `docs/questions.md` (K, B, P). Every test and demo runs on dummies: a fake nexio, the dummy scale
driver, a fake tablet; no hardware.

Three repos: **bpt** (the cloud), **agen-lokasi** (the PC BPT), **nexio-pro-vision** (the camera OCR; another team's
repo, Vicki's: ask before changing it). Order inside a phase is the order below; a phase starts when the one before
is merged and tested. Deploy order as always: the cloud first.

## What can start now, and what waits

| Waits on | Tasks |
| --- | --- |
| Nothing | Phase 1 and 2 (A1, A2, C1, C2, C3, N1, A3, A4, A5, E1) |
| B1: which stations in between have a machine | A6's per-station forms, A7 machine adapters |
| B2: the scale's station and output | The real `serial`/`modbus` settings (the drivers are built in A2) |
| B3: station name instead of a person | A6's "typed by" field |
| P1, P2: photo retention and storage | C4 object storage and the lifecycle rule |

## Phase 1: foundations

- **A1 (agen-lokasi). Run as a PC BPT** (rehearsal snag 1). `jalan.py`: drop `BUKAN_SPBE`, add `SUMBER["BPT"]`; `lapor`
  and `perpanjang` unchanged. Test: a PC BPT activated against the fake cloud reports and renews.
- **A2 (agen-lokasi). Scale module `agen/timbangan/`.** Interface `Timbangan.baca() -> Bacaan(kg, stabil, waktu)`;
  drivers `dummy` (a scripted list of weights), `serial` (pyserial, BSD licence: an ASCII line, the pattern and units
  in config), `modbus` (pymodbus, BSD: RTU or TCP, register, scale factor). Chosen in the PC's config; its own thread;
  local alarm `timbangan` when it reads nothing for a minute. Tests: the dummy, a pseudo-terminal for `serial`, a local
  Modbus TCP server for `modbus`.
- **C1 (bpt). Freeze the contract** `docs/superpowers/specs/<date>-kontrak-retest-v1.md` with its JSON Schema (spec
  section 4.3 plus `foto: [{stasiun, sha256}]` and `jejak[].asal`, `alasan_manual`), before agen-lokasi builds against
  it.
- **C2 (bpt). The door `bpt.retest.kirim`.** As spec 4.3: guards, `retest.periksa_retest`/`_simpan`, Jejak Proses
  Tabung fields `asal` and `alasan_manual` (classified in `skema`), the device host's method tables
  (`perangkat_gerbang.METODE`, nginx `render.py`, `gerbang_dev.py`, `METODE_PERAN["PC BPT"]`), audit
  `logs/bpt.retest.log`. Check: `bpt.retest._check_kirim` (rolled back), `perangkat_gerbang._check`, `auth._check`;
  `leak-hunter` on the diff.
- **C3 (bpt). The photo door `bpt.kamera.unggah(id_mesin, stasiun, berkas)`.** SHA-256 against the retest's `foto`
  entry, decodes as WebP, never re-encoded, a private File on the retest, idempotent per (retest, station); scoped by
  `kamera.kondisi_file`. Check in `kamera._check`.

## Phase 2: the camera path end to end

- **N1 (nexio-pro-vision, shared repo: we change it ourselves, Abel 2026-12-02). Local API for the agent.** A bearer token on `GET /api/inspections` and
  `/snapshot` (read from a 0600 file, like spbe-gate's outbox token), and an image retention setting (days) so images
  stay until the agent has them. Nothing else changes in nexio.
  Built 2026-12-02 as nexio-pro-vision PR #17: `snapshot?lossless=true` answers the kept PNG byte for byte. No token
  (nexio's reads are open to its own UI; nexio `QUESTIONS.md` Q1), and no new retention: `outputs.images.keep` already
  keeps the newest N (Q2).
- **A3 (agen-lokasi). `sumber_kamera`** for two cameras (first and last station): polls from the last inspection id,
  takes status, NRP, production date, confidence and the panorama, re-encodes it to WebP lossless (Pillow) with its
  SHA-256 into the agent's photo folder (0600), then moves its cursor. Test against `tools/nexio_tiruan.py`, a fake
  nexio API serving Vicki's sample panoramas.
- **A4 (agen-lokasi). Sessions and sending.** Open at the first camera, attach the scale's reading and later stations,
  close at the last camera or an afkir (spec section 5's matching rule, `kamera_cocok`), build the flat retest, queue
  it in one SQLite transaction; send to `bpt.retest.kirim` with the existing sender; after `baru`/`sudah`, queue the
  photos and send them to `bpt.kamera.unggah`. `lapor` adds the photo queue length.
- **A5 (agen-lokasi). The BPT's layout** (stations, numbers, role keys, Workstation Types) carried in `lapor`'s answer,
  so the trail uses the BPT's own numbers (`retest._tata`). Needs a small C2-side addition in `perangkat.lapor`.
- **E1 (bpt tools). End-to-end check 13** in `tools/e2e_salinan.sh` on `cloud.localhost`: a PC BPT (fake nexio, dummy
  scale) activates, one cylinder passes the first and last camera, the retest arrives with its two photos (same
  SHA-256), the copy holds the retest after `putaran`. Then remove the demo shortcut (`kamera.terima`,
  `tools/kamera_jembatan.py`, `pinjam_foto`); Retest Demo keeps working without borrowed photos.
  Status 2026-12-02: the cloud half passes as agen-lokasi's `tests/integrasi/test_pc_bpt_lokal.py` (real run loop
  through the nginx device host to cloud.localhost, SMD; read back by `perangkat._uji_retest`, cleaned by
  `_uji_bersihkan`). Status 2026-12-03: check 13 built and passing (`pc_tiruan.py retest`/`unggah` instead of agen-lokasi:
  the retest and both photos reach the cloud, the copy holds the retest after `putaran`, `cocokkan` repairs 0; checks
  1-13 passed on cloud2/onprem2), and the second reader holds a doubtful read when the first station's photo arrives
  (`kamera._foto_baca`, a daily hold cap per BPT). Still open: removing the demo shortcut (waits for B4).

## Phase 3: stations in between (after B1, B3)

- **A6 (agen-lokasi). The tablet page** (`loket`, LAN only, `/v1/...` English routes, Indonesian screens): pairing a
  tablet to a station, the station's fields, one tap for a pass or fail station, machine values read only, the manual
  fallback reason (spec section 6).
- **A7 (agen-lokasi). Machine adapters**, one per machine model with an output (from the pilot BPT's survey).

## Phase 4: storage and the pilot

- **C4 (bpt). Object storage for photos** (R2 or S3, P2) with the retention rule (P1); Files keep working through
  Frappe.
- **Pilot:** one BPT in shadow mode for 2-4 weeks (records kept out of Pertamina's reports until they match the BPT's
  paper log); measure the typing time per station and the camera match rate; load test with `_uji_massal` PCs.

## Docs per task

CLAUDE.md (Commands for each new `_check`), `.claude/rules/replikasi.md` (the door, the photo door), `kamera.md`,
`tools.md` (check 13, `nexio_tiruan.py`), agen-lokasi README and runbook (the scale's config, the two cameras, the
alarms), `docs/questions.md` (move answered questions), `docs/TODO.md`. `docs-sync` after each bpt PR.
