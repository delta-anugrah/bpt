# Registration from the SPBE Gate tablet, behind a cloud switch (design)

Abel 2026-12-22. Three repos: bpt (cloud), agen-lokasi (PC agent), spbe-gate (PC edge + tablet web).

## Intent

Master data (agent companies, vehicles, drivers) and SPA/LO are made on the BPT Auto cloud by Pertamina MOR
(decision 2026-12-16), and that stays the default. Until MOR's data exists, our team (and later the gate keeper)
must be able to register everything on site from the tablet: company, vehicle + RFID tag, driver + Face ID, SPA/LO,
in one easy flow, with no "reason" fields. A Developer switch on the cloud, per SPBE, opens it; off means the old rule.

Second part: when the RFID tag is read but the plate camera fails, the lane already goes on with the tag's vehicle
(`lane_in.py` `_identify`, tag-only branch, `ANPR_MISS`). A gate switch hides that failure on screen and in the voice.

## Goals

1. Cloud switch "Daftar dari tablet" per SPBE (default off), set by our team on the Lokasi (Bengkel) page.
2. The PC learns it through the master pull it already runs; an old agent or old cloud means off.
3. Tablet page "Daftar Baru": one guided flow Agen (PT) -> Kendaraan + tag RFID -> Driver + Face ID -> Dokumen
   (optional). Each step can search and pick an existing row instead of making one. Shown only while the switch is on.
   No reason fields anywhere in it (also the manual SPA/LO reason is optional while the switch is on).
4. Drivers made on the tablet go to the cloud (jenis `awak` comes back, without face data) under the same id, so the
   cloud and the tablet hold one row. A tablet warns when a driver of the same name already exists in that company.
5. While an SPBE's switch is on, the companies, vehicles, their tags and drivers its gate made are shared with every
   SPBE of the same MOR (tarik_master, cari and daftar_tag), not only the maker's. A row shared once stays shared after
   the switch goes off, so its later changes (a tag LOST, a truck BLOCKED) still reach every gate that holds it (Abel
   2026-12-22); rows made after switching off stay the maker's.
6. Master SPBE (cloud page) marks gate-made rows "Dari tablet" so MOR sees where they came from.
7. Gate switch "Plat dari RFID (sembunyikan gagal baca)" (local, Setelan Gate, default off): when on and the lane is
   identified by the tag alone, the screen shows the tag vehicle's plate as normal (small note "dari RFID"), not red,
   no "plat tidak terbaca" voice, not counted as an override row. `ANPR_MISS` is still stored in the visit's flags
   and the event log for audit. The gate CCTV photo (`foto_masuk`, already taken per visit) is the evidence; no extra
   capture.

## Non-goals

- Face templates never leave the PC (UU PDP). No licence number to the cloud.
- No change when the switch is off: gate-made rows never shared stay private to their SPBE (security review
  2026-12-17/19) and the tablet shows the old pages with their old permissions.
- No offline RFID registration (a tag still needs the cloud online: `TAG_CLOUD_OFFLINE`).

## Risk (accepted by Abel 2026-12-22)

While the switch is on, a stolen or broken PC of that SPBE can push companies, trucks and tags that every SPBE of its
MOR will trust. Keep it on only where needed; off returns to the old rule for rows made after it, while rows shared
before keep reaching the MOR's PCs with their later changes (a LOST tag or BLOCKED truck must not stay valid at
another gate).

From the leak hunt (2026-12-22):

- Crew names are personal data: on Master SPBE's page and the Awak SPBE list, an SPBE's owner and operator see another
  gate's crew only once it is shared (the same rule as the PCs, `peran.awak_terbagi`); Pertamina and the MOR see all.
- Accepted: any PC of the MOR may bind its tag to an untagged truck that another gate shared, as it may for a
  MOR-made truck.

## Approaches considered

- A: switch in the master pull answer (chosen): no new door, the agent already polls it every few seconds, an old agent
  just drops the key (off).
- B: switch in the `lapor` answer: once a minute only, and lapor is agen-lokasi's own loop, not relayed to the gate.
- C: a local gate switch only: no control from the cloud, which Abel asked for.

## Wire contract (all three repos build to this)

### C1. Cloud -> PC: `bpt.spbe.tarik_master` answer gains `setelan`

Every page carries `"setelan": {"daftar_tablet": <bool>}` (the caller's SPBE row's switch, read at call time). An older
cloud has no key: the agent and the gate treat a missing key as false.

### C2. Agent -> gate: `POST /v1/inbox/master` envelope gains optional `setelan`

agen-lokasi copies `setelan` from the cloud page into the envelope it posts to the gate, unchanged, on every page
(also an empty page: the switch can change while no data changes). The gate stores `daftar_tablet` in
`gate_settings` (key `tablet_register`, cloud-owned: the Developer > Setelan Gate screen shows it read-only). A missing
`setelan` leaves the stored value as is; a malformed one is ignored (logged), never fails the page.

The agent must keep pulling even when nothing changes, so a switch flip reaches the gate within its pull interval
(today's settle/poll loop already does; check it).

### C3. PC -> cloud: `bpt.spbe.kirim` jenis `awak` stored again (contract kontrak-spbe-v1 section 4.9, revived)

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | uuid, timestamps as today |
| `deleted_at` | timestamp | O | |
| `code` | code | O | `^[A-Za-z0-9._-]{1,20}$` |
| `name` | text 1..100 | R | the `teks` rules (no `<`, `>`, control characters) |
| `role` | enum | R | `AMT`, `DRIVER` |
| `company_id` | id | R | a Perusahaan SPBE of the caller's MOR (MOR-made, or gate-made by an SPBE it may read), else `perusahaan-tidak-ada` (temporary: `tunda`, the company may be later in the queue) |
| `status` | enum | R | `ACTIVE`, `INACTIVE` |
| `consent_at` | timestamp | O | |
| `license_valid_until` | date | O | |
| `company_code`, `company_name` | | O | display, ignored |

Stored in Awak SPBE by `data.id` (newest `(updated_at, seq)` wins), `spbe` = caller's SPBE, `mor` = its MOR, like a
gate-made perusahaan. An id that names a MOR-made crew (no `spbe`) is `sudah` and changes nothing (as perusahaan and
kendaraan today). Still refused as `field-asing`: `license_no`, any face key. `awak` leaves `DIHENTIKAN`; `transaksi`,
`bongkar`, `qc` stay retired. Accepted whatever the switch (the gate only makes crews while it is on; a crew made
before and edited later must still sync).

The gate sends crews again: un-retire `crews` in its outbox (spbe-gate migration 0004 put it in `BERHENTI`) and
emit an item on create, edit and deactivate. A crew row pulled from the cloud and then edited on the tablet syncs back
the same way only if the switch is on (MOR owns MOR-made rows; the cloud would answer `sudah` anyway).

### C4. Cloud sharing rule

`tarik_master`, `cari` (plate) and `daftar_tag` treat a gate-made company, vehicle, crew and tag as the MOR's when
its SPBE's `daftar_tablet` is on now or the row was shared once (`dibagi_mor`), else as before (the maker's SPBE
only). Same MOR only; `cari` also wants the truck's own `mor` to be the PC's. `dibagi_mor` is set by `segarkan` on
the gate's existing gate-made masters when the switch goes on, and by `tandai_dibagi` when `spbe._tulis` saves a
gate-made master while it is on; it is never cleared (Abel 2026-12-22: rows shared once keep updating after
switch-off). A tag follows its truck's mark. Rows made after switch-off stay private. Implemented in the queries
that today exclude "another SPBE's gate-made row" (`master_spbe._milik`, `_boleh_baca`).

## Cloud (bpt) parts

- `SPBE.daftar_tablet` (Check, default 0, label "Daftar dari tablet"); classify it `tidak` in `skema` (no row-hash
  change, the copy need not upgrade with it). A hidden Check `dibagi_mor` (permlevel 1, skema `tidak`) on
  Perusahaan, Kendaraan and Awak SPBE marks a row shared once (C4).
- Set only by `bengkel` (new method, e.g. `atur_daftar_tablet(spbe, aktif)`, `_jaga`, mode sumber, audit line; like
  its siblings no rate limit, since only a System Manager reaches it); the Lokasi page's SPBE section gets a toggle with a one-line warning of the risk above.
- `master_spbe.tarik` adds `setelan`; sharing rule C4; `spbe.kirim` stores `awak` (C3).
- Master SPBE page: a "Dari tablet" pill on rows with `spbe` set (gate-made), and the drivers list shows them.
- `_check`s: `spbe._check_kirim` (awak stored, MOR-made `sudah`, bad company, refused keys), `master_spbe._check`
  (setelan true/false, sharing on/off for another SPBE of the same MOR and never another MOR), `bengkel._check` (the
  toggle's guard), `skema._check`. Bump `__version__`. Docs: CLAUDE.md, `.claude/rules/replikasi.md` (SPBE data),
  `peran.md` (Master SPBE), `bengkel.md`, contract kontrak-spbe-v1 (4.9, 4.12, section 11).

## agen-lokasi parts

- Read `setelan` from each `tarik_master` page and pass it into the gate envelope (C2); old cloud: omit.
- Forward `awak` outbox items to `spbe.kirim` like the other jenis (check nothing filters it out); map
  `perusahaan-tidak-ada` as temporary (park and retry like `tunda`).
- Tests for both; bump version; docs.

## spbe-gate parts

- Inbox: accept and store `setelan.daftar_tablet` (C2).
- Outbox: crews again (C3), migration to remove `crews` from `BERHENTI`, the item shape of C3.
- Web: `tablet_register` read in `server/gate-settings.ts`; while on, the gate keeper (GATE_KEEPER) may use company,
  vehicle, tag, face-registration and manual-document actions through the new page only (features/permissions gated
  by it, server-side in the API routes too, not just hidden). Manual SPA/LO reason optional while on.
- New page "Daftar Baru" (nav entry visible only while on): stepper Agen -> Kendaraan (+ tag tap) -> Driver (+ face,
  consent) -> Dokumen (skip allowed), each step with a search box over existing rows (pick or create), a summary at the
  end, large touch targets, Indonesian text, no reason fields. Reuse the existing forms/APIs (`server/companies.ts`,
  `server/vehicles.ts` + `setTag`, edge `/crews` + face, `server/documents.ts`). Same-name driver warning in the
  company.
- Lane: switch `plate_from_rfid` (gate_settings, migration, default off, Setelan Gate editable) -> goal 7: snapshot
  `plate` = vehicle plate with `plate_source: "RFID"`, `lane-panel.tsx` / `details.tsx` show it normally with a small
  "dari RFID" note, checklist not marked override, voice skips `plat_tidak_terbaca`. Flag still stored.
- Tests (`make test-edge`, web vitest/lint), docs (`docs/SPEC-EDGE.md`, `docs/SPEC-SYNC-BPT.md`, `docs/DEVELOPMENT.md`
  for `apps/web/**`), bump version per repo convention.

## Rollout

Cloud release first (accepts `awak`, sends `setelan`), then agen-lokasi, then the spbe-gate installer. A new gate on
an old cloud: no `setelan` (switch off), crews answered `sudah` and dropped (old cloud): acceptable, the cloud must go
first. Nothing is pushed, merged or deployed without Abel's OK.
