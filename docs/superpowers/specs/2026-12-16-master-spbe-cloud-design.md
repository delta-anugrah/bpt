# SPBE master data from the cloud: design

Status: cloud side implemented in bpt v0.0.102 (PR #197, merged; menu v0.0.103, crews of a company v0.0.105) (Abel, decisions of 2026-12-16). The SPA/LO writers (section 3) shipped in v0.0.101.
Repos: bpt (cloud), agen-lokasi (the PC's agent), spbe-gate (PC SPBE edge + tablet).

## 1. Decisions (Abel 2026-12-16)

1. Transport companies (Perusahaan), vehicles (Kendaraan), drivers and SPA/LO are created only on the BPT Auto cloud,
   by Pertamina MOR for its own MOR, and by System Manager and our developers (no limits). Pertamina (pusat), Admin
   Pertamina, Pemilik SPBE and SPBE User only view. Since 2026-12-22 an Admin SPBE also writes its own gate's rows
   (`2026-12-22-admin-spbe-design.md`).
2. A vehicle belongs to a MOR, not to one SPBE: every SPBE of that MOR knows it.
3. KIR is hidden for now (field kept, not shown, not checked).
4. The PC SPBE and the tablet only pull companies, vehicles and drivers. The tablet registers driver faces and has a
   menu to check whom an RFID tag belongs to (truck, company, tag history).
5. ~~1 truck = 1 driver~~. Changed 2026-12-17 (Abel): any active driver of the PT may drive any of its trucks; a crew holds no truck.
   (dropped 2026-12-17: a crew belongs to its PT, not a truck) A different driver is a substitute: the gate keeper takes the substitute's face photo and must write a reason; the
   approving gate keeper's code and name come from the tablet login (users need a name, e.g. GK-001 Marco Abel).
6. Pertamina gives us its vehicle list; our team registers the RFID tags, from spbe-gate with the developer role,
   while setting up the client's mini PC and tablet, before shipping. Every tag a truck ever had stays on record
   (broken or replaced included). A truck holds at most 2 ACTIVE tags (Abel 2026-12-22): the tablet adds the second
   without the MOR, either one read passes the gate, a third is refused (`tag-ada`). Each tag may carry its side,
   `SOPIR` or `KENEK` (named from the truck), one ACTIVE tag per side (`sisi-dipakai`).
7. RFID anti-clone with the hardware we have (GRIT UHF-115 reader, current stickers, nothing added or replaced):
   our own random key is written into the tag's EPC; at the gate the reader sends EPC + TID (the chip's factory ID,
   "Unique Tag ID Unalterable" in the reader manual) and both must match the record. The reader has no lock command,
   so the EPC can be overwritten: a vandalised tag then mismatches and is held, never passed.
   Interim (Abel 2026-12-19): the TID is optional until the gate's reader sends it. A tag may be registered with
   the EPC alone (`tid` null) and the gate matches the EPC alone, as safe as the PC's old local list. Adding TIDs
   later is its own job (a TID never upgrades an EPC-only tag silently: the MOR retires it and it is registered again).
8. Driver faces: enrolled once, used at every SPBE of the MOR. The cloud keeps each driver's face template (an
   embedding, never the photo), encrypted; each PC pulls the templates of its MOR's drivers.
9. A truck or driver of another MOR: when the PC is online it asks the cloud, shows a warning ("terdaftar di MOR 4")
   and requires a reason; the driver's template is fetched for that visit only. Offline: only the PC's own MOR is known.
10. Photos (substitute faces, plates) go to object storage on DigitalOcean (Spaces), encrypted by our app before upload.
    Kept until the driver stops working (deactivated by the MOR), then deleted on the cloud and the PCs. No time-based
    expiry for now, substitutes included.
11. Every access to sensitive data (faces, photos) is logged: who, what, when.
12. Existing gate-made rows (pc-spbe-01, MOR 3) are kept and marked with their MOR, never deleted.

Parked: extend the RFID read range beyond ~1.5 m (lower `min_rssi` from -65, reader power 30, antenna aim; test with
two trucks for cross-lane reads). Reminder for Abel: replace the PT NEXIO data with PT PERTASOL before a demo.

## 2. Before and after

| Area | Before | After |
| --- | --- | --- |
| Company, vehicle | Made on the tablet, pushed to the cloud (`spbe.kirim` upsert, newest wins) | Made by MOR on the cloud; PCs pull; gate `perusahaan`/`kendaraan` events answered `sudah`, stored nothing |
| Vehicle scope | `spbe` (one SPBE) | `mor` (every SPBE of the MOR) |
| KIR, status, capacity | Typed on the tablet | MOR on the cloud; KIR hidden |
| SPA/LO writers | Pertamina, MOR, Admin Pertamina, Pemilik SPBE | MOR (own MOR), System Manager |
| RFID | `rfid_tags` on the PC only; EPC only | Cloud master: EPC key, TID when known (optional since 2026-12-19), history per truck; PC keeps a copy |
| Drivers | Made on the tablet, stay on the PC; any driver of the PT | MOR registers the drivers of each PT (any active one drives any truck of its PT); tablet enrols the face; template on the cloud |
| Substitute (dropped 2026-12-17: a crew belongs to its PT, not a truck) | HOLD then override; visit has `crew_id` null, no photo | Visit records substitute flag, reason, photo, approving gate keeper's code and name |
| Other MOR | Unknown truck, `VEHICLE_UNKNOWN` | Online: warning + reason; offline: unknown |

## 3. Cloud (bpt), phase 1

- **Data model.** `Perusahaan SPBE`, `Kendaraan SPBE` get `mor` (Select MOR 1..8, `search_index`); new rows have no
  `spbe`. New DocTypes: `Driver SPBE` (built as `Awak SPBE`: name, company, status, consent date, `mor`; its `vehicle_id`/`plate` unused since 2026-12-17, cleared on a save), `Tag RFID SPBE` (truck, EPC,
  TID optional, status ACTIVE/LOST/REPLACED, registered at/by, retired at/reason; history rows are never deleted). Plate unique
  per MOR among live rows; EPC, and the TID when present, unique among ACTIVE tags, network-wide.
- **Scope.** `peran.kondisi_data_spbe`/`boleh_spbe`: these DocTypes by `mor` (MOR user: its own; SPBE owner and
  operator: the MOR of their SPBEs, read only; Pertamina: all, read only).
- **MOR screen.** A page in SPBE's sidebar to create, edit and deactivate companies, vehicles, drivers (KIR hidden),
  and to see each truck's tag history. Writes through whitelisted methods with `ignore_permissions` after the role
  and MOR checks, like `dokumen_spbe.buat`.
- **SPA/LO writers.** `akses.BAWAAN`: `dokumen_spbe_ubah`/`_edit` only for Pertamina MOR; locked off (never
  projected) for Pertamina, Admin Pertamina, Pemilik SPBE, SPBE User; a patch removes the stored rows; the methods
  also require Pertamina MOR or System Manager. `pilihan`/`buat`/`ubah` pick companies and vehicles by the SPBE's MOR.
- **Device doors** (Gate SPBE role, `perangkat.jaga("SPBE")`, device host layer 0, contract update):
  `spbe.tarik_master` (companies, vehicles, drivers, active tags, face templates of the PC's MOR, cursor like
  `tarik_dokumen`), `spbe.cari` (online lookup of an unknown tag (TID + EPC, or an EPC alone for a TID-less tag) or plate in another MOR: MOR and truck; no driver since
  2026-12-17, `awak: null`), `spbe.daftar_tag` (developer setup: bind the EPC, plus the TID when the reader gives one, to a cloud truck), face template upload at
  enrolment.
- **Visits.** New optional visit keys: `driver_pengganti`, `alasan_pengganti`, `penyetuju_kode`, `penyetuju_nama`,
  `mor_lain`; the substitute photo (dropped 2026-12-17: a crew belongs to its PT, not a truck) through an upload door like `kamera.unggah`, stored encrypted in Spaces.
- **Migration.** Existing company and vehicle rows get `mor` from their SPBE; ids kept (the PC already uses them).
- **Kept compatible.** A gate still sending `perusahaan`/`kendaraan` gets `sudah` (as `awak` from 2026-11-17 until 2026-12-22, when it was stored again: `2026-12-22-daftar-tablet-design.md`), so
  field PCs never park their queues. Cloud ships before the PCs: an older cloud answers `field-asing` to new keys.

## 4. agen-lokasi, phase 2

Pull thread for `tarik_master` (own cursor), the online lookup, the tag registration and photo upload relays.

## 5. spbe-gate, phase 3

- Company and vehicle screens read only; "Buat baru" shortcuts removed; inbox for pulled masters (under `dari_awan`).
- Tablet: face enrolment for a driver from the cloud list; RFID lookup by scan (truck, company, history).
- Developer page "Daftar RFID": reader to command mode, write the random key into the EPC, read the TID, send to the
  cloud (queued when offline), back to active mode.
- Gate reader in "Read Type 64" (EPC + TID); driver parses the new frame (not in the manual: test on the real reader
  first); check TID + EPC against the record. Deferred (Abel 2026-12-19: not on a working day); the EPC-only path is
  the interim. The reader manual is in hand (Set Basic Parameter 81H 31H, Read Type 0x40), the upload frame is not.
- (dropped 2026-12-17: any driver of the truck's PT) substitute flow (photo, reason, approver from the session); warning + reason for another MOR.
- Users get a name shown next to the code everywhere it is logged.

## 6. Risks and open points

- UU PDP: faces are biometric (specific personal data). Needs driver consent, a DPIA (Pertamina as controller, we help
  with the technical part), encryption, role-based access and access logs, breach notice within 3x24 hours, and a
  documented retention (until the driver stops working). DigitalOcean has no Indonesian region (nearest Singapore):
  a cross-border transfer, to be covered in the DPIA; move if Pertamina requires data in Indonesia. Legal review needed.
- The EPC+TID frame format is undocumented: phase 3 starts with a hardware test on pc-spbe-01.
- A truck deleted on the cloud while inside the SPBE must still be able to exit.
- An SPA/LO pulled before its truck: pull masters before documents, and re-link.
- Duplicate companies across SPBEs of one MOR (codes were unique per PC only): kept as they are in the first pass.
