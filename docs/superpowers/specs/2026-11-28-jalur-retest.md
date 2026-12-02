# How retest data reaches the cloud (jalur retest)

Status: **revision 2, 2026-12-01** (Abel's decisions of that day, below; first draft 2026-11-28). Built in v0.0.58
(contract `docs/superpowers/specs/2026-12-02-kontrak-retest-v1.md`); the plan is `docs/superpowers/plans/2026-12-01-jalur-retest.md`. Scope: real retest records from a BPT's line to
the bptauto cloud (mode sumber), and from there to the on-prem copy as today. Out of scope: station status and
downtime, stock, DOs, the twin's simulated cylinders.

Read with: `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md` (transport, identity, agent behaviour),
`docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` (the batch pattern this copies),
`docs/superpowers/plans/2026-11-15-kamera-stasiun-12.md` (station 12's camera), `.claude/rules/kamera.md`,
`.claude/rules/replikasi.md` (Site PCs, SPBE data, PC accounts and the retest core), `docs/questions.md` (what is still
open: K, B, P).

**Decided 2026-12-01 (Abel):**

- D1-D3 as recommended below: data from the PC BPT, the PC BPT assembles the retest, operators type on a local tablet
  page.
- D4 for now: a camera at the **first** station reads the NRP and production date (opens the cylinder's session) and
  one at the **last** station reads it again (closes it). The stations in between wait on `docs/questions.md` B1.
- Photos: every photo is sent, as **WebP lossless** (measured 2026-12-01 on Vicki's panoramas: 2.9 MB against 7.6 MB
  PNG, every OCR read unchanged; lossy WebP and JPEG changed 1-7 of 116 reads; `docs/questions.md` section P).
- The scale is read by a module of agen-lokasi with swappable drivers (dummy, serial ASCII, Modbus), not by
  nexio-pro-vision (another job), and not a separate repo (it would need its own outbox, installer and updates). Same
  module on the PC SPBE later (`docs/questions.md` S1).
- Local HTTP APIs are English and version first (`/v1/...`), like spbe-gate's `/v1/outbox` and agen-lokasi's
  `/v1/agent` (2026-12-01). Cloud methods keep the house names (`bpt.retest.kirim`, beside `bpt.spbe.kirim`).
- Tests and demos run on dummies (fake nexio, the dummy scale driver, a fake tablet), no hardware.

## 0. Decisions this document asks for

| # | Decision | Recommendation |
|---|---|---|
| D1 | Reopen "no data from BPT machines" (Abel 2026-11-17, `mesin.kirim` removed) for stations that have a machine or camera | Yes, through the PC BPT only (no separate PC Mesin, no machine VLAN). Without it every figure is typed by hand, and a typed figure is exactly what Pertamina cannot trust |
| D2 | Who assembles one retest from many stations | The PC BPT (section 3, option B) |
| D3 | Where the operator types | A tablet page served by agen-lokasi on the PC BPT, on the BPT's LAN (not a cloud Desk page) |
| D4 | How a cylinder is identified across stations | Decided for now (above): the camera at the first and the last station (section 5). The stations in between: `docs/questions.md` B1 |
| D5 | Who typed a value | The tablet's station, never a person's name (CLAUDE.md: operators are counted, never named). Open: `docs/questions.md` B3 |

## 1. Where we are

- **The retest core exists and is the right shape.** `retest.periksa_retest(r, plant_floor)` checks one flat retest by
  exact type and range and writes nothing; `retest._simpan` stores it through the Retest Tabung controller under the
  idempotency key `<sender>:<id_mesin>` (`sudah` on a resend), with the BPT's named lock, the daily cap
  (`bpt_retest_batas_harian`, 4000), the `tabung-bpt-lain` guard and per-retest commits. Its only callers today are
  Retest Demo and the camera demo; the HTTP door that used it (`mesin.kirim`) was removed on 2026-11-17.
- **The device path exists for SPBE.** `perangkat.<domain>` behind nginx mTLS, layer 0 (`perangkat_gerbang.saring`),
  the token gate (`auth._saring_pc`, `perangkat.METODE_PERAN`), `perangkat.jaga(jenis)` first in every method, and
  `spbe.kirim` as a frozen batch contract with per-item `baru`/`sudah`/`tolak` and temporary vs permanent codes.
  A PC BPT can activate today, but `METODE_PERAN["PC BPT"]` holds only `lapor` and `perpanjang`.
- **agen-lokasi is SPBE-only** (rehearsal snag 1, `testing/PANDUAN.md`): `agen/jalan.py` refuses any kind but SPBE
  (`BUKAN_SPBE`), so a PC BPT in the field cannot even send its heartbeat or renew its certificate. Its queue
  (`agen/antrian.py`: SQLite WAL, strict order, a known id never queued twice, karantina for permanent codes), sender,
  `lapor`, `perpanjang` and the local `loket` page are kind-agnostic and reusable.
- **Station 12's camera is a demo shortcut** (`bpt/kamera.py` `terima`, `tools/kamera_jembatan.py`, `pinjam_foto`):
  System Manager key, mode tunggal, every photo makes a new sample retest whose other stations are invented. To be
  replaced, not extended (memory "kamera-stasiun-12-demo-shortcut").
- **What tells us which stations are automatic:** Workstation Type Otomatis or Manual per station (`setup.STATIONS*`,
  e.g. default layout: 3 Evakuasi Gas, 4 Leakage Test, 5 Pelepasan Valve, 12 Penimbangan are Otomatis), and the
  BPT-wide `Alokasi Tabung.otomasi` (Manual / Semi Otomatis / Otomatis Penuh, our team's label for the map pin).

## 2. The direction in one paragraph

Hybrid by station type. A station whose Workstation Type is **Otomatis** (a machine with an output, or the station 12
camera) is read by the PC BPT automatically. A **Manual** station is typed by the operator on a tablet page that the
PC BPT serves on the LAN. The PC BPT joins both into one retest per cylinder, keeps it in its queue while the
internet is down, and sends it when the cylinder leaves the line (last station or an afkir) to a new device method
`bpt.retest.kirim`, which is `spbe.kirim`'s envelope around the existing retest core. One retest may mix both
sources; each trail row says which one it came from.

## 3. Who assembles the retest

| | A. Cloud assembles | B. PC BPT assembles (recommended) |
|---|---|---|
| What is sent | One reading per station as it happens | One whole retest when the cylinder leaves the line |
| Cloud change | New "open retest" state; the controller re-derives status, lane and afkir on every update; replication and reconciliation see a row change up to 19 times | `periksa_retest`/`_simpan` almost as they are; a retest is written once |
| Internet down | Tablet (if it talks to the cloud) stops; machine readings queue | Line keeps working; everything queues on the PC |
| Tablet | Desk page, each operator signs in with OTP | Local page, paired once per tablet |
| Anti-cheat point | Cloud, per field, per writer | PC (separate stores, machine wins) plus cloud (immutable, `asal` checks, counters) |
| Risk | Partial retests visible to Pertamina; much more write load at 600 BPTs | The PC is in the BPT's building: a tampered PC can lie (section 6, residual risk) |

Why B: it reuses the core that is already checked, keeps the BPT working offline (like SPBE Gate's edge-first rule),
and keeps one writer per retest. The live twin does not need per-station events: its moving cylinders are simulated,
its daily totals come from records.

## 4. Data flow

```
camera st.1  --\                                       agen-lokasi on the PC BPT
camera last  ---> nexio-pro-vision (OCR) --(token)---> sumber_kamera --\
scale (USB/RS232/Modbus) ---------------------------> timbangan/   ----+--> session per cylinder
machine output (later, B1) ------------------------> sumber_mesin  ----+      (opened st.1, closed at the last
tablet page (LAN, /v1/...) ------------------------> loket         ----/       station or an afkir)
                                                                                 |
                                       queue (SQLite) <--------------------------+  one flat retest
                                            |
            perangkat.<domain> (mTLS + PC BPT token) --> bpt.retest.kirim --> retest core --> Retest Tabung
            photos, own queue, WebP lossless ---------> bpt.kamera.unggah --> private File (object storage, P2)
```

### 4.1 On the PC BPT (agen-lokasi, kind BPT)

- **Sources**, one module each, each writing to its own local table, never to another's:
  - `sumber_kamera`: polls nexio-pro-vision's local API for its two cameras (first and last station), from the last
    inspection id it holds (no double read after a restart), with a bearer token (nexio's reads are open today: a
    change in nexio, plan task N1). For each inspection it keeps status, NRP, production date, confidence and the
    photo, re-encoded to WebP lossless with its SHA-256, before it moves its cursor; so nexio only has to keep its
    images for as long as the agent may be down (nexio's retention setting, alarmed when the agent falls behind).
  - `timbangan/` (the scale): one interface (`baca()` -> weight in kg, stable flag, time) and drivers chosen in
    config: `dummy` (tests and demos), `serial` (an ASCII line over RS232 or USB-serial, with a configurable pattern:
    most industrial weight indicators), `modbus` (RTU or TCP holding registers). Its own thread; a dead scale raises
    the local alarm `timbangan` and never stops sending. A reading is taken when the weight is stable and attached to
    the cylinder at the scale's station (section 5).
  - `sumber_mesin`: one adapter per machine model that has an output (Modbus TCP, serial, a file drop). Which
    machines have one is a survey item per BPT; a machine without an output is a Manual station, whatever its
    Workstation Type says, until it has one.
  - `loket` (the tablet page): the operator's values for Manual stations.
- **Session per cylinder**: opened at the first station by the cylinder key (section 5), holds one row per station,
  closed at the layout's last station or at the first afkir (`rbs.LANGKAH_AFKIR`). Closing builds the flat retest
  (`retest.KUNCI_RETEST` shape) and queues it in the same SQLite transaction (the `Antrian.transaksi` pattern).
- **Layout**: the PC fetches its BPT's stations, their numbers, role keys and Workstation Types from the cloud (a new
  read-only device method, or carried in `lapor`'s answer), so a step's number is the BPT's own (`retest._tata`).

### 4.2 The tablet page

- Served by agen-lokasi on the BPT LAN only (bound to the tablet VLAN or interface, never the WAN side), HTTPS with
  the PC's local certificate.
- Pairing: a technician pairs each tablet once with a short code shown on the PC's `loket` page (the activation
  pattern, behind the technician password). A paired tablet is tied to a station or station group, which is what the
  record says typed the value (D5). The cloud token never reaches the tablet.
- Screen per station: scan or pick the cylinder, the station's fields only, Lulus/Gagal, Simpan. Fields a machine or
  the camera fills are shown read only with their value (section 6). Indonesian UI, big buttons, works on a cheap
  Android tablet browser.
- Operator load is the main risk of this design: about 1,000 cylinders a day through up to 13 Manual stations. The
  pilot measures seconds per entry; stations that only pass or fail get one tap, not a form.

### 4.3 The cloud door: `bpt.retest.kirim` v1

Same envelope, answers and processing as `spbe.kirim` (contract sections 1, 3, 5, 7), so agen-lokasi's sender and
karantina logic need no new behaviour.

- `POST https://perangkat.<domain>/api/method/bpt.retest.kirim`, client certificate plus a **PC BPT** token, body at
  most `retest.BODY_MAKS` 1 MB, `{"versi": 1, "retest": [ ... 1..200 items ... ]}`.
- Guards in order: `perangkat._kosongkan_form`, own Has Role rows exactly `{PC BPT}`, per-account rate limit, mode
  exactly sumber, `perangkat.jaga("BPT")` (returns the BPT; a deactivated bengkel is refused there), the daily cap,
  the BPT's named lock (`retest.nama_kunci`, 5 s, else 503 `sibuk`). Everything inside `perangkat._tanpa_galat`.
- Each item through `retest.periksa_retest(r, plant_floor)` then `retest._simpan`. Items in order; after the first
  temporary code (`retest.SEMENTARA`) the rest are `tunda`.
- Additions to the item, additive inside v1 of the retest shape:
  - `jejak[].asal`: `mesin`, `kamera` or `operator` (required on this door, optional for Retest Demo). Stored in a
    new Jejak Proses Tabung field `asal` (not the existing `sumber`, which is the layout's device label).
  - `jejak[].alasan_manual`: required when `asal` is `operator` on a station whose Workstation is Otomatis
    (section 6).
  - `kamera_status`, `kamera_no_seri`, `kamera_produksi`, `kamera_yakin`: today set only by `kamera.py`; checked like
    `UKUR`, then the same doubt rule (`baca_manual.ragu`) holds a doubtful read for the second reader.
- Add `bpt.retest.kirim` to `perangkat_gerbang.METODE`/`JALUR`, nginx `render.py` (location, 1m), `gerbang_dev.py` and
  `METODE_PERAN["PC BPT"]`; one audit line per batch in `logs/bpt.retest.log` (counts, never a payload).
- The contract is frozen as `docs/superpowers/specs/<date>-kontrak-retest-v1.md` before agen-lokasi builds against
  it, with a JSON Schema like the SPBE one.

### 4.4 The photo

Revision 2: two photos per cylinder (first and last station), each WebP lossless made on the PC. The retest item
carries `foto: [{stasiun, sha256}]`; the first camera's read fills `kamera_status`, `kamera_no_seri`,
`kamera_produksi`, `kamera_yakin`, the last camera's match fills `kamera_cocok`. After the retest is answered `baru` or
`sudah`, the PC queues each photo and posts it to `bpt.kamera.unggah(id_mesin, stasiun, berkas)` (multipart, one photo
per request). The cloud checks the SHA-256 against the retest's `foto` entry (a mismatch is a permanent
`foto-sidik`), checks it decodes as an image, never re-encodes it (a lossy re-encode would undo the evidence), and
stores it as a private File on that retest, idempotent per (retest, station). A photo whose retest has not arrived gets the temporary
`retest-tidak-ada`. Photo size and retention wait for `docs/questions.md` P1-P5. Then remove `kamera.terima`,
`tools/kamera_jembatan.py` and `pinjam_foto` (Retest Demo keeps working without borrowed photos).

## 5. Cylinder identity (D4)

**Decided for now (Abel 2026-12-01):** the first station's camera reads the NRP and production date and opens a
session (key: a UUIDv7 the PC makes, `id_mesin`; the NRP is an attribute, since a read can be doubtful). The last
station's camera reads it again and closes the session whose NRP matches (after folding spaces and dashes). A read that
matches no open session, or a doubtful one, closes the oldest open session within a time window and marks the retest
for review (`kamera_cocok` 0), never silently; a session never closed within the shift is sent as incomplete (an
alarm, not a retest). A doubtful NRP is still sent: the cloud's second reader settles it (`baca_manual`), as today.

The stations in between (`docs/questions.md` B1) and the scale (B2) attach by line order (option 3 below) unless they
have a camera or a scan. That is acceptable for the pilot in shadow mode only; a scale at the last station pairs with
the last camera by time, which is reliable.

The original options, in order of preference:

1. A QR or label already on the cylinder, scanned at the first station and at every station that types (tablet
   camera or a cheap USB scanner).
2. A camera at station 2 (Seleksi) reading the NRP, as station 12 does; Manual stations then pick from "cylinders at
   my station now", in line order.
3. Line order alone (first in, first out per station). Cheapest, and wrong as soon as one cylinder leaves the line
   and comes back. Acceptable for a pilot in shadow mode only.

The station 12 camera result is matched to the open session whose weighing is nearest in time, within a window
(plan B2); an unmatched read is kept and alarmed (`kamera-yatim`), never attached by guess.

## 6. Anti-cheat: an operator must not overwrite machine values

Layers, so one bypass does not open it:

1. **Ownership by station type.** Each `UKUR` field belongs to one station by role key (new table `UKUR_STASIUN`:
   `gas_dibuang` evak, `bocor_awal` leak, `p1`/`p2` uji tekan, `tebal_plat`, `berat_aktual` pas, `tebal_cat`,
   `torsi_valve`, `kode_stempel`/`stempel_terbaca` stamping). The field's origin is its station's trail row `asal`.
2. **On the PC: separate stores, machine wins.** Machine and camera readings live in their own tables; the tablet API
   refuses a value for a field whose station has a machine or camera reading for that cylinder, and the page shows it
   read only. There is no "edit" of a machine value on the PC.
3. **Manual fallback is visible, not silent.** When the machine of an Otomatis station is down, the operator may type
   the value only with a reason from a fixed list (machine broken, no output, maintenance); it is sent as
   `asal: operator` plus `alasan_manual`. The cloud refuses `asal: operator` on an Otomatis station without a reason
   (`alasan_manual-wajib`, permanent).
4. **Counted and reported.** Rekap Harian and one Dasbor Proses chart show per BPT and day the share of values typed
   at Otomatis stations, and NG or mismatched camera reads (plan C5). A BPT that types most of its "automatic" values
   stands out without anyone reading rows.
5. **Immutable after arrival.** Retest Tabung is insert-only through this door: a resend with the same key is
   `sudah`, never an update. Owners, operators and Pertamina have no write on Retest Tabung in Desk today (only System
   Manager); keep it so. A correction, if Pertamina wants one, is a separate record with a reason and an audit line,
   never an overwrite (out of scope here).
6. **Identity of the sender.** The BPT comes from the PC's account and certificate (`perangkat.jaga`), never from the
   payload (`retest.DIABAIKAN`), so one BPT's PC cannot post for another.

Residual risk, stated plainly: the cloud trusts what the PC says about `asal`. Someone with root on the PC BPT could
fake machine readings. Mitigations: the PC in a locked box (as the PC SPBE), full-disk encryption, Cabut plus CRL
when a PC is suspect, and the camera as an independent check on the cylinder's identity. Signing readings inside the
machine itself is not possible with today's machines.

## 7. Offline buffering

- Everything (retests, photos) is queued on the PC in SQLite (`synchronous=FULL`) before the line moves on; the
  queue survives a power cut (UPS still recommended).
- How long it may hold: the cloud refuses a `waktu_baca` older than `retest.HARI_MUNDUR` 30 days (permanent,
  `waktu_baca-rentang`). The agent alarms on the cloud side through `lapor` (`antrian`, `tertua`; the existing
  `perangkat.alarm` fires at 3 days old) and locally on the tablet page from 7 days, well before 30.
- Disk: retests are small; photos are not: WebP lossless about 2.9 MB each, 2 cameras, so about 6 GB a day and 40 GB
  a week per BPT at 1,000 cylinders a day. Photo retention on the PC follows `docs/questions.md` P4 (suggested 7 days
  after acceptance); size the PC's disk for it.
- The PC's clock must be right: `waktu-depan` (more than 5 minutes ahead) is temporary and raises the agent's NTP
  alarm, as on SPBE.

## 8. Idempotency

- Item key: `id_mesin`, a UUIDv7 the PC makes when it opens the session; stored as `<user>:<id_mesin>` (existing
  `_simpan`). A resend, a crash between send and mark, or two sends at once answer `sudah`.
- The agent's queue never queues a known id twice (`agen/antrian.py`); a session closed twice by a bug produces the
  same id, so the cloud keeps one retest.
- Photo: keyed by the retest's key; a resend replaces the same File (plan C3).
- A replaced PC (Cabut, new activation) gets a new account, so its keys cannot collide with the old one's. Sessions
  open on the old PC are lost unless the disk is moved; the pilot runbook says so.

## 9. Scope per BPT

- Write: the BPT is `perangkat.jaga("BPT")`'s `plant_floor`; a cylinder last retested at another BPT and not Beredar
  is refused (`tabung-bpt-lain`, existing).
- Read: unchanged. Retest Tabung is scoped by `plant_floor` (`peran.kondisi_situs`), photos by `kamera.kondisi_file`.
  New fields (`asal`, `alasan_manual`) are classified in `skema` as `field` (sent to the copy); run `leak-hunter` on
  the new door and the photo upload.
- The daily cap per BPT stays (`bpt_retest_batas_harian`); a PC flooding the cloud stops at its own BPT's cap.

## 10. What agen-lokasi needs for a PC BPT (rehearsal snag 1)

Revision 2: the plan `docs/superpowers/plans/2026-12-01-jalur-retest.md` orders this per repo; the scale module is item
3b, the camera source reads two cameras.

In order; the first item alone closes snag 1 and should ship before any PC BPT is installed:

1. Run for kind BPT: drop `BUKAN_SPBE`, add `SUMBER["BPT"]`, keep `lapor` and `perpanjang` as they are (they are
   kind-agnostic). Activation with a BPT code already works on the cloud.
2. Fetch the BPT's layout (section 4.1).
3. `sumber_kamera` (nexio poller, photo store) and the photo queue and sender to `bpt.kamera.unggah`.
4. Sessions per cylinder, close rule, flat retest builder, sender to `bpt.retest.kirim` (the existing sender with a
   second endpoint).
5. `loket` tablet page: pairing, per-station forms, the read-only machine fields, the manual-fallback reason.
6. `sumber_mesin` adapters, one per machine model found in the survey.
7. Tests: a fake nexio (plan B5 `tools/kamera_tiruan.py`), a fake machine adapter, and an e2e check on
   cloud.localhost like check 11.

## 11. Rollout

- **Phase 0:** D1-D5 answered; survey of the pilot BPT (which machines have an output, how cylinders are marked,
  tablet count, LAN).
- **Phase 1:** agen-lokasi item 1 (snag 1); cloud `retest.kirim` and the contract frozen; `asal` field.
- **Phase 2:** camera and photo path (section 4.4), then the demo shortcut removed.
- **Phase 3:** tablet page and sessions; pilot BPT in shadow mode for 2-4 weeks (records marked so they stay out of
  Pertamina's reports until the figures match the BPT's own paper log).
- **Phase 4:** machine adapters per model; roll out per batch.

Deploy order as always: the cloud before agents that send a new key (an older cloud answers `field-asing`).

## 12. Risks and edge cases

- Cylinder identity (D4): the first and last cameras settle the start and the end; the stations in between attach by
  line order until B1 is answered, so their values can land on the wrong cylinder when one leaves the line. Shadow
  mode until then.
- Photo volume: WebP lossless is about 3.5 TB a day at 600 BPTs x 1,000 cylinders x 2 cameras. Retention
  (`docs/questions.md` P1) decides the cost; object storage, never the server's disk.
- Operator typing load at Manual stations: if it is too slow, operators will batch-type at the end of the shift,
  which makes `waktu` meaningless. The pilot measures it.
- A Workstation Type that does not match the floor (marked Otomatis, machine has no output): the manual-fallback
  counter will show 100 %; fix the station's type, not the counter.
- `Alokasi.otomasi` is a label our team sets; it is not used to decide anything here. The Bengkel page could warn
  when it disagrees with the stations' types (later).
- Afkir mid-line: the session closes at the afkir station; the trail stops there (`rbs.LANGKAH_AFKIR`), as the core
  already expects.
- The on-prem copy: new fields reach it after the cloud is upgraded first; photos still do not replicate (plan D).
- Load: 600 BPTs x 1,000 retests a day is about 7 retests a second at peak hours, batched; `retest._simpan` commits
  per retest. Measure with `_uji_massal` PCs before rollout.
