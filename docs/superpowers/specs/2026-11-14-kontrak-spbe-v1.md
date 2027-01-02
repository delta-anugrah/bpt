# SPBE data contract v1: `POST bpt.spbe.kirim`

Status: **frozen v1, 2026-11-14** (Task 1.3 of `docs/superpowers/plans/2026-11-14-integrasi-lokasi-cloud.md`;
Samuel's review of who reads Data Kendaraan: Pertamina and Pertamina MOR, decided). Producer: spbe-gate (branch
`dev`, edge schema `edge/spbe_edge/db/models.py`, migrations `0001`, `0002`); carrier: `agen-lokasi` on the PC SPBE;
consumer: bpt `bpt/spbe.py` in mode sumber. Transport, identity, batch-level HTTP answers and the agent's behaviour:
`2026-11-14-kontrak-perangkat-v1.md`. Mirror for the spbe-gate repo: `spbe-gate/docs/SPEC-SYNC-BPT.md` (this file is
the source; on any difference this file wins).

A change to anything below is a v2 (`versi: 2`), never an in-place edit.

Names updated 2026-11-17 (no wire change for `spbe.kirim`): the device host is `perangkat.<domain>` (was
`mesin.<domain>`), and the retest helpers this contract borrowed from `bpt/mesin.py` now live in `bpt/retest.py`;
`mesin.kirim` itself was removed.

**Changed 2026-11-17 (Abel, product decision; section 11):** the cloud keeps five jenis, `visit`, `kendaraan`,
`perusahaan`, `dokumen`, `override`, and a visit carries its driver's name (`driver_name`, 4.1). `transaksi`, `bongkar`,
`qc` and `awak` are retired: a sender no longer emits them, and the cloud answers an old sender's item `sudah` and stores
nothing. Their section 4 tables stay as the record of what an old sender may still send.

**Changed 2026-12-22 (Abel; design `2026-12-22-daftar-tablet-design.md`, section 11):** `awak` is stored again, with
the crew's name (4.9); `tarik_master` answers `setelan` and shares another gate's masters under the "Daftar dari
tablet" switch (4.12); `perusahaan-tidak-ada` is a new temporary code (7).

---

## 1. Request

`POST https://perangkat.<domain>/api/v1/spbe/events` (`bpt.spbe.kirim`), client cert + `Authorization: token <key>:<secret>` of a
`Gate SPBE` account whose Perangkat Lokasi row is `Aktif`, `jenis` `SPBE` (device contract 1.4).

```json
{"versi": 1, "kejadian": [{"event_id": "019a8f3e-...", "seq": 1041, "jenis": "visit", "data": {...}}]}
```

- `versi`: integer `1`.
- `kejadian`: 1..500 items; whole body at most 1 MB (nginx 413 above; the app 417).
- Otherwise: 417 `Parameter tidak valid. ID <id>`, nothing looked at.

### Item

| Key | Type | Rule |
|---|---|---|
| `event_id` | string | UUID, lowercase canonical (`$defs.uuid`); spbe-gate `outbox.event_id` (UUIDv7) |
| `seq` | int | 1..9007199254740991; spbe-gate `outbox.seq` (bigserial), strictly increasing per PC |
| `jenis` | string | one of `visit`, `transaksi`, `override`, `bongkar`, `qc`, `kendaraan`, `perusahaan`, `dokumen`, `awak`, `ketidaksesuaian`, `palang` (`transaksi`, `bongkar`, `qc` retired 2026-11-17: `sudah`, not stored, section 11; `awak` retired then too and stored again since 2026-12-22) |
| `data` | object | the row, per section 4 |

No other key. Within one batch `event_id` and `seq` are unique (`event_id-ganda`, `seq-ganda`).

---

## 2. Common value rules

| Kind | Wire form | Check |
|---|---|---|
| id | lowercase UUID text | `^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$` |
| decimal (spbe-gate `Numeric(14,3)`) | **JSON string** | `^-?[0-9]{1,11}(\.[0-9]{1,3})?$`; a JSON number is `<field>-tipe` |
| float (spbe-gate `Float`) | JSON number | finite; ranges per field |
| int | JSON integer | not a bool, not `35.0` |
| bool | JSON `true`/`false` | |
| timestamp | ISO 8601 with zone | `^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?(Z\|[+-][0-9]{2}:[0-9]{2})$`, year 2000..2099; naive refused |
| date | `YYYY-MM-DD` | a real calendar date |
| enum | exact uppercase string | as listed |
| text | string | length limit per field; **no `<` or `>`**, no control characters (U+0000..U+001F, U+007F..U+009F), no U+2028/U+2029, no lone surrogate: `teks-tidak-aman`. Ampersand, quotes and backtick pass the door (spbe-gate forms refuse them, Task 4.1; every bpt screen escapes text) |

Field codes as in the retest core (`retest.periksa_retest`, formerly `mesin.kirim`): `<field>-wajib` (missing or null where required), `<field>-tipe`, `<field>-rentang`.

- **Every `data`** has `id`, `created_at`, `updated_at` (required) and may have `deleted_at` (timestamp or null:
  spbe-gate's soft delete, stored, never a hard delete).
- **Ignored keys** (accepted, dropped, never stored): `site_id`. The SPBE is the account's (Perangkat Lokasi `spbe`),
  never the payload's (`retest.DIABAIKAN` rule).
- **Excluded keys** (UU PDP and files that never leave the PC): any key not listed for the jenis is `field-asing`,
  and in particular `face_templates`, `embedding_enc`, `frame_ref`, `photo_ref`, `photo_refs`, `signature_ref`,
  `license_no`, `agent_rep_name`, `pin_hash`, `payload`, `notes`. (`name` on `awak`, the crew's name, is allowed
  since 2026-12-22, 4.9.)
- **Display fields** (marked "display" below) are the related row's values at the moment spbe-gate wrote the
  outbox row, so a visit shows its plate, company, document and crew without waiting for those rows.

---

## 3. Processing (bpt `spbe.kirim`)

1. Device check and envelope (device contract 1.4, section 1 above).
2. Take the SPBE's named lock (`GET_LOCK`, 5 s, the `retest.nama_kunci` pattern on the SPBE name); busy: 503
   `{"versi": 1, "id": ..., "kode": "sibuk", "hasil": []}`, nothing written.
3. Items in ascending `seq`. For each: validate (writes nothing), then apply in its own savepoint and commit. The
   first item answered with a **temporary** code makes every later item of the batch `tolak` `tunda` without being
   looked at, so nothing is applied out of order. A permanent refusal does not stop the batch. An item with no usable
   `seq` sorts first and keeps its permanent code.
4. Apply = **upsert by `data.id`** (Frappe `name` = the id) in the jenis's DocType (section 6):
   - no row: insert -> `baru`;
   - a row the cloud deleted (no row but a Deleted Document, or a master, document or visit marked `deleted_at` while the
     item has none), or a `ketidaksesuaian` or `palang` of such a visit: nothing stored -> `sudah`;
   - a row of **another SPBE** with that name: `tolak` `id-spbe-lain` (permanent; a PC never writes another site's
     row; except an `awak` another gate of the same MOR has shared, 4.9);
   - a row of this SPBE: compare `(updated_at, seq)` of the item with the row's stored `(updated_at, seq)`. Item
     greater -> overwrite every field from the item -> `baru`; equal or smaller -> nothing written -> `sudah` (a
     resend, or an older state arriving after a newer one: Review Focus 4).
   - `bongkar` and `qc` are child rows of their visit: the Kunjungan SPBE `data.visit_id` of this SPBE must exist,
     else `tolak` `induk-tidak-ada` (permanent: in seq order the visit came first, so it was refused or never
     enqueued; alarm). The same compare applies per child row (`id_sumber`).
5. Daily cap per SPBE: items answered `baru` per SPBE per calendar day (cloud zone), site config
   `bpt_spbe_batas_harian`, default **20000**, a positive int or its digits; malformed refuses every call (403,
   `spbe:harian-config`). Past it: `batas-harian` (temporary) before any write. `sudah` never counts.
6. A unique clash or deadlock retries the item (4 tries in all), then `bentrok`; any other Frappe ValidationError
   is `validasi`; Frappe's messages are cleared.
7. `data.updated_at` or `data.created_at` more than 5 minutes ahead of the cloud's clock: `waktu-depan`
   (temporary, never a permanent code; the agent retries with backoff and raises its NTP alarm `jam-salah`, Review
   Focus 5). No lower bound on master rows (they can be years old). For `visit`, `transaksi` and `override` (the
   event rows the copy reconciles per SPBE and day of `created_at`, bpt `cocok.HARIAN`): `created_at` more than 5
   minutes after `updated_at`, or older than 10 years (`cocok.TAHUN_MAKS`), is `created_at-rentang` (permanent: a
   row dated outside the reconciliation windows would never be compared; a PC with a dead clock battery).
8. One audit line per batch in `logs/bpt.spbe.log` (`hasil`, `id`, `user`, `spbe`, `baru`, `sudah`, `tolak`, `ms`;
   never a payload). After the last commit, one realtime publish on the SPBE's doc room (Task 4.3).

Why `(updated_at, seq)`: `updated_at` survives a database restored from an older backup (where `seq` restarts
lower); `seq` breaks ties within one transaction. **spbe-gate must set `updated_at` with `clock_timestamp()`, not
`now()`** on every write that enqueues (section 8): `now()` is the transaction's start, so two transactions updating
one row can store a later write with an earlier `updated_at`, and the cloud would keep the stale state.

---

## 4. `data` per jenis

R = required (present, not null), O = optional (absent or null). Lengths are characters.

### 4.1 `visit` (spbe-gate `visits`)

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | id, timestamp, timestamp | R | |
| `deleted_at` | timestamp | O | |
| `site_id` | id | O | ignored |
| `flow` | enum | R | `RECEIVING`, `DISPATCH`, `OWNER` (a Truk BPT; a cloud before v0.0.168 refuses it as `flow-rentang`) |
| `vehicle_id` | id | R | |
| `crew_id` | id | O | |
| `document_id` | id | O | null only after an override |
| `in_attempt_id` | id | R | joins `override.attempt_id` |
| `out_attempt_id` | id | O | joins `override.attempt_id` |
| `gate_in_at` | timestamp | R | |
| `gate_out_at` | timestamp | O | |
| `state` | enum | R | `IN_SITE`, `COMPLETED`, `CANCELLED` |
| `flags` | array of strings | R | 0..20 items, each `^[A-Z0-9_]{1,40}$`, no repeats (`[]` when none) |
| `plate` | text 1..20 | R | display: `vehicles.plate_display` |
| `vehicle_type` | enum | R | display: `vehicles.type`, `SKID_TANK`, `AGENT_TRUCK`, `OWNER` (2026-12-17) |
| `company_code` | code | R | display: the vehicle's `companies.code`, `^[A-Za-z0-9._-]{1,20}$` |
| `company_name` | text 1..100 | R | display: `companies.name` |
| `document_type` | enum | O | display: `documents.type`, `SPA`, `LO`, `DO`, `SPP`, `BPPK` |
| `document_number` | text 1..50 | O | display: `documents.number` |
| `crew_code` | code | O | display: `crews.code` (e.g. `AMT-001`), `^[A-Za-z0-9._-]{1,20}$` |
| `driver_name` | text 1..100 | O | display: `crews.name` of `crew_id`, the driver's name and nothing else of the crew (no licence or id number); added 2026-11-17, section 11 |
| `bast_number` | text 1..64 | O | the skid tank's BAST number (SOP 6.3); added 2026-12-17, section 11 |
| `bast_at` | timestamp | O | when the BAST was signed |
| `bast_kg` | decimal | O | > 0 and <= 100000: the kg unloaded; books the SPBE's GR once per visit (section 11) |
| `bast_manual` | bool | O | true: the gate keeper typed the BAST by hand (the backup form) |
| `bast_by_name` | text 1..140 | O | who typed or scanned the BAST |
| `verified_by_name` | text 1..140 | O | the Kepala Regu who verified the visit (SOP 6.4) |
| `verified_at` | timestamp | O | |
| `cylinders_in` | int 0..100000 | O | cylinders counted at gate in |
| `cylinders_out` | int 0..100000 | O | cylinders counted at gate out |
| `gi_number` | text 1..64 | O | the GI number `bpt.spbe.gi` answered |
| `approver_code` | code | O | the Manager SPBE who approved by PIN (substitute crew, other MOR) |
| `approver_name` | text 1..140 | O | |
| `substitute` | bool | O | true: a substitute crew drove the truck (gate-side only since 2026-12-17: the cloud binds no crew to a truck; the gate judges a crew of another PT) |
| `substitute_reason` | text 2..500 | O | at least 2 since 2026-12-17 (was 10) |
| `other_mor` | enum | O | `MOR 1` .. `MOR 8`: the truck is registered in another MOR |
| `manual` | bool | O | true: the visit was recorded by hand (power or device down) |

### 4.2 `transaksi` (`transactions`), retired 2026-11-17: `sudah`, not stored

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `visit_id` | id | R | (no parent check: Transaksi SPBE is its own DocType) |
| `kind` | enum | R | `GR`, `GI` |
| `document_id` | id | O | |
| `qty` | decimal | R | > 0 |
| `uom` | enum | R | `KG`, `CYL` |
| `qty_document` | decimal | O | >= 0 |
| `variance` | decimal | O | may be negative |
| `posted_to_erp_at` | timestamp | O | |
| `erp_ref` | text 1..64 | O | |
| `plate` | text 1..20 | R | display |
| `document_number` | text 1..50 | O | display |

### 4.3 `override` (`overrides`)

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `attempt_id` | id | R | a visit's `in_attempt_id`/`out_attempt_id` when the override let it through; a `REJECT` has no visit |
| `user_id` | id | O | |
| `hold_code` | string | R | `^[A-Z0-9_]{1,40}$` (e.g. `FACE_MISMATCH`) |
| `action` | enum | R | `ALLOW`, `REJECT` |
| `reason` | text 2..500 | R | at least 2 since 2026-12-17 (was 10) |
| `lane_code` | code | R | display: `lanes.code` of the attempt (e.g. `IN-1`), `^[A-Za-z0-9._-]{1,20}$` |
| `plate` | text 1..20 | O | display: the attempt's vehicle; null for an unknown vehicle |
| `user_code` | code | O | display: `users.code` of `user_id`, `^[A-Za-z0-9._-]{1,20}$` |

Excluded: `photo_ref`.

### 4.4 `bongkar` (`unloading_params`), retired 2026-11-17: `sudah`, not stored

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `visit_id` | id | R | parent, must exist (section 3) |
| `phase` | enum | R | `START`, `END` |
| `level_pct` | float | R | 0..100 |
| `pressure_kgcm2` | float | R | 0..50 |
| `temp_c` | float | R | -20..80 |
| `source` | enum | R | `MANUAL`, `ATG` |
| `ts` | timestamp | R | |
| `user_id` | id | O | |
| `user_code` | code | O | display |

### 4.5 `qc` (`qc_samplings`), retired 2026-11-17: `sudah`, not stored

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `visit_id` | id | R | parent, must exist |
| `samples` | array | R | 1..100 objects `{"weight_kg": float > 0 and <= 100, "leak_ok": bool}`, no other key |
| `user_id` | id | O | |
| `user_code` | code | O | display |

Excluded: `agent_rep_name` (a third party's personal name; v1 sends none, decision 2026-11-14, revisit in v2 if
Pertamina needs it), `signature_ref`.

### 4.6 `kendaraan` (`vehicles`)

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `plate_display` | text 1..20 | R | |
| `plate_key` | string | R | `^[A-Z0-9]{1,15}$` |
| `type` | enum | R | `SKID_TANK`, `AGENT_TRUCK`, `OWNER` (2026-12-17) |
| `company_id` | id | R | |
| `capacity_kg` | decimal | O | > 0 and <= 100000 (skid tank) |
| `capacity_cylinders` | int | O | 1..100000 (agent truck) |
| `kir_valid_until` | date | O | |
| `status` | enum | R | `ACTIVE`, `BLOCKED` |
| `company_code` | code | R | display |
| `company_name` | text 1..100 | R | display |

### 4.7 `perusahaan` (`companies`)

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `code` | code | R | `^[A-Za-z0-9._-]{1,20}$` (e.g. `TRP-001`; unique per PC only, never across SPBEs) |
| `name` | text 1..100 | R | |
| `kind` | enum | R | `TRANSPORTER`, `AGENT` |

### 4.8 `dokumen` (`documents`)

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `site_id` | id | O | ignored |
| `type` | enum | R | `SPA`, `LO`, `DO`, `SPP`, `BPPK` |
| `number` | text 1..50 | R | |
| `company_id` | id | R | |
| `vehicle_id` | id | O | |
| `qty` | decimal | R | >= 0; `0` = no quantity given (since 2026-12-16: the gate shows "–" and checks no variance) |
| `uom` | enum | R | `KG`, `CYL` |
| `product` | enum | R | `LPG_BULK`, `LPG_3KG`, `LPG_5_5KG`, `LPG_12KG`, `LPG_50KG` |
| `valid_from` | timestamp | R | |
| `valid_to` | timestamp | R | after `valid_from`, else `valid_to-rentang` |
| `status` | enum | R | `OPEN`, `IN_USE`, `CONSUMED`, `CANCELLED`; never lowered (status rank, below) |
| `erp_ref` | text 1..64 | O | |
| `company_code` | code | R | display |
| `company_name` | text 1..100 | R | display |
| `plate` | text 1..20 | O | display: the document's vehicle |
| `source` | enum | O | `CLOUD`, `GATE`: where the document came from (absent: unknown); set when the cloud first stores the row and never changed by a later item; a new id with `CLOUD` is refused `source-cloud` (a cloud document already exists in the cloud), except an id the cloud has deleted: answered `sudah`, nothing stored (since 2026-12-24 for every jenis: a row deleted on the cloud is never brought back by a later item) |
| `created_by_name` | text 1..140 | O | who typed a `GATE` document |
| `reason` | text 1..500 | O | why a `GATE` document was typed |
| `cloud_checked` | bool | O | the gate asked the cloud for this number and got its answer |
| `edited_by_name` | text 1..140 | O | who fixed an OPEN document at the gate (kept in its history, not on the row) |
| `edit_reason` | text 2..500 | O | why it was fixed; at least 2 since 2026-12-17 (was 10) |
| `edited_at` | timestamp | O | when; a history row is added when this is newer than the document's last gate history row, even if the item loses the `(updated_at, seq)` compare |
| `edit_id` | uuid | O | the gate's own `document_edits` id of that edit; the history row is named by it (lowercase), so a resent payload adds no row and `tarik_dokumen` returns the same id; a uuid naming another document's history row is refused `edit_id-lain` and nothing is stored; absent: the cloud names the row itself (a uuid7) |

`number` is compared normalised (trimmed, runs of whitespace as one space, upper case) with `type` to find two live documents with the same number; the newer one is marked as clashing, nothing is rejected or deleted.

**Status rank (2026-12-16).** `OPEN` 0 < `CANCELLED` 1 < `IN_USE` 2 < `CONSUMED` 3, on the cloud and the gate alike,
whatever `updated_at` says. A write never lowers a stored document's status; an equal rank keeps it. An item whose status
ranks higher than the stored one wins the status even when it loses the `(updated_at, seq)` compare (answered `baru`,
only the status moves); every other field still follows newest-wins. So a use on site outranks a cloud cancel, and a
cancel is never undone by a stale `OPEN`. `reason` on a pulled item (4.8a): a `GATE` row stored without one sends
"Data sebelum SPA/LO cloud", the gate's own backfill text.

### 4.8a Pulling documents (cloud to PC, added 2026-12-16)

SPA and LO are issued in the cloud (`bpt/dokumen_spbe.py`). Two more device doors on `perangkat.<domain>`, same
transport, identity and order as `kirim`: layer 0, the token gate, the role check (the caller's own Has Role rows
exactly Gate SPBE), then the door's own call limit, before mode sumber and `perangkat.jaga("SPBE")` (the cheap Redis
count first, as `kirim`). Both are POST with form or JSON fields; both write
nothing. An agent that does not know them keeps working; an older cloud answers 403 or 404 (the agent backs off for an
hour), 429 is the call limit (the agent backs off).

**`bpt.spbe.tarik_dokumen(kursor, batas)`**: `kursor` is opaque text (empty for the start; pass back the last answer's
unchanged), `batas` 1..500 (default 500; digits accepted). A malformed cursor or `batas` is 417 "Parameter tidak
valid. ID <id>". Answers the SPA and LO of **the caller's own SPBE only** (the PC row's SPBE, never a parameter),
cancelled and soft-deleted rows included, ordered by the cloud's last change, strictly after the cursor. Drafts are
skipped (`belum_lengkap` = 1, 2026-12-22: Import Excel rows missing type, company, product or validity) until they are
completed in the cloud, whose save moves the row's last change so the next pull sends it; a row with `sumber` "Import
Excel" (like "Simulasi mySAP") is sent with `source` `CLOUD`:

| Key | Type | Rule |
|---|---|---|
| `versi` | int | 1 |
| `dokumen` | list | at most `batas` items |
| `kursor` | text | the last item's position; the sent one when the page is empty |
| `ada_lagi` | bool | another page follows |
| `waktu_server` | timestamp | the cloud's clock |

Each item has the section 4.8 keys as wire values, minus `site_id` and the three edit keys: `id`, `created_at`,
`updated_at`, `deleted_at` (null when live), `type`, `number`, `company_id`, `vehicle_id`, `qty` (`"0.000"` when the document has no quantity; decimal text with 3
places, `"1000.000"`), `uom`, `product`, `valid_from`, `valid_to`, `status`, `erp_ref`, `company_code`,
`company_name`, `plate`, `source` (`CLOUD` or `GATE`; a row stored without one is `GATE`: only a gate ever sent one
without it), `created_by_name`, `reason`, `cloud_checked` (bool), and two more:

| Key | Type | Rule |
|---|---|---|
| `conflict` | bool | another, older live document holds this number (the cloud's clash mark) |
| `riwayat` | list | the document's newest 20 history rows, newest first; `[]` when none |

A `riwayat` row is `{id, at, by_name, origin, reason, changes}`: `id` a UUID (stable, the gate upserts by it), `at` a
timestamp, `by_name` text up to 140, `origin` `CLOUD` or `GATE`, `reason` text up to 500, `changes` a list of
`{field, lama, baru}` with screen labels as text. Call limit per account: 30 per 60 s (site config
`bpt_spbe_batas_tarik`). Settle line (v0.0.111; before it a page held only settled rows): a page sends rows changed
in the last 60 s too (`spbe.SETTLE`, longer than any write transaction on the cloud, lock waits included), after the
settled ones and within `batas`, but `kursor` never passes one: it is the last row on the page older than 60 s, or the
`kursor` sent when there is none. So no write can still commit behind a cursor already sent, and the fresh rows come
again on every pull until they settle; the PC upserts by `id`, so a repeat is harmless. `ada_lagi` is true only when
more settled rows follow the page (fresh rows alone never make it true), and when it is true every row on the page is
settled, so the cursor moved. A change made in the cloud reaches the PC on its next pull ("Tarik sekarang" on the
tablet, else the agent's pull interval).

**`bpt.spbe.cek_dokumen(type, number)`**: `type` `SPA` or `LO`, `number` text 1..50 (the 2.x text rules), else 417.
Looks the number up, normalised as above, among the live documents (not `CANCELLED`, not deleted) of **every** SPBE; the
oldest live one answers:

| Key | Type | Rule |
|---|---|---|
| `ada` | bool | a live document holds the number |
| `di_spbe_ini` | bool | that document is the caller's SPBE's |
| `status` | enum or null | its status (`OPEN`, `IN_USE`, `CONSUMED`) |
| `spbe_nama` | text or null | its SPBE's display name, only when `ada` |
| `belum_lengkap` | bool | (2026-12-22, added; an older gate ignores it) that document is an Import Excel draft still missing its type, company, product or validity: `tarik_dokumen` does not send it until the SPBE's MOR or Admin SPBE completes it (Lengkapi on Dokumen SPA/LO), so the tablet should say "belum lengkap" instead of waiting for it |

No company, vehicle or maker is returned. Call limit per account: 30 per 60 s (site config `bpt_spbe_batas_cek`). The
audit line holds the type and the result, never the number.

### 4.9 `awak` (`crews`), stored again since 2026-12-22 (retired 2026-11-17 to 2026-12-22)

A crew the gate's tablet made or edited (design `2026-12-22-daftar-tablet-design.md`, C3). Stored in Awak SPBE by
`data.id` (newest `(updated_at, seq)` wins), `spbe` the caller's SPBE, `mor` its MOR, like a gate-made `perusahaan`.
An id naming a MOR-made crew (no `spbe`, Master SPBE) changes nothing but its face status (below). Accepted whatever the
SPBE's "Daftar dari tablet" switch (a crew made while it was on must still sync its edits).

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `code` | code | O | `^[A-Za-z0-9._-]{1,20}$` (e.g. `AMT-001`) |
| `name` | text 1..100 | R | the crew's name, the section 2 text rules |
| `role` | enum | R | `AMT`, `DRIVER` |
| `company_id` | id | R | a Perusahaan SPBE of the caller's MOR it may read: MOR-made, its own SPBE's, or another gate's shared under 4.12's rule; else `tolak` `perusahaan-tidak-ada` (temporary, section 7: the company may be later in the queue) |
| `status` | enum | R | `ACTIVE`, `INACTIVE` |
| `consent_at` | timestamp | O | when biometric consent was given; null = none or withdrawn |
| `license_valid_until` | date | O | |
| `company_code` | code | O | display, ignored: the stored company's code is kept |
| `company_name` | text 1..100 | O | display, ignored: the stored company's name is kept |
| `face_registered` | boolean | O | since 2026-12-31: whether this PC holds a registered face of the crew; a status, no face data |
| `face_at` | timestamp | O | when the PC said so; without both keys the status stays as it was (unknown for a new crew) |

The face status is kept per sending SPBE, because a face never leaves the PC that took it. The newest `face_at` wins,
apart from the crew's own `(updated_at, seq)`, so it also lands on a MOR-made crew and on another gate's shared crew of
the same MOR (the rest of such an item changes nothing); it then answers `baru`, else `sudah`. **Cloud first:** a cloud
before v0.0.166 refuses both keys as `field-asing`, which parks the crew on the PC.

Excluded (`field-asing`): `license_no` and every face key (`face_templates`, `embedding_enc`, ...): face templates
never leave the PC (UU PDP).

### 4.10 `ketidaksesuaian` (`nonconformities`), added 2026-12-17

A check of the SOP gate flow that failed (SOP-OPS-002: a document, the crew, the vehicle) and what was decided.
Stored in Ketidaksesuaian SPBE; replicated, scoped by MOR.

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `visit_id` | id | R | the visit it belongs to |
| `check_code` | string | R | `^[A-Z0-9_]{1,40}$` (e.g. `DOC_EXPIRED`) |
| `gate` | enum | R | `IN`, `OUT` |
| `reported_to` | text 1..140 | O | who was told (Kepala Regu, Manager) |
| `decision` | enum | O | `ALLOW`, `REJECT`; null while open |
| `decided_by_code` | code | O | |
| `decided_by_name` | text 1..140 | O | |
| `decided_at` | timestamp | O | |
| `reason` | text 2..500 | O | at least 2 since 2026-12-17 (was 10) |

### 4.11 `palang` (`barrier_events`), added 2026-12-17

Each time a barrier opened or closed. Stored in Event Palang SPBE; replicated, scoped by MOR.

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | | R | |
| `deleted_at` | timestamp | O | |
| `gate` | enum | R | `IN`, `OUT` |
| `action` | enum | R | `OPEN`, `CLOSE` |
| `basis` | enum | R | `AUTO` (all checks passed), `OVERRIDE` (a PIN approval), `MANUAL` (the button), `POWER` (power cut) |
| `at` | timestamp | R | |
| `visit_id` | id | O | |
| `user_code` | code | O | |
| `user_name` | text 1..140 | O | |

### 4.12 Master data and stock doors (PC to cloud, added 2026-12-17)

Four more device doors, same transport, identity, order and refusals as 4.8a (layer 0, the token gate, role exactly
Gate SPBE, the door's own call limit, mode sumber, `perangkat.jaga("SPBE")`). All POST, form or JSON fields. A malformed
parameter is 417 "Parameter tidak valid. ID <id>". An older cloud answers 403 or 404.

**`bpt.spbe.tarik_master(kursor, batas)`** (read only): the master data of **the caller's SPBE's MOR**, made by
Pertamina MOR on the Master SPBE page, page by page on one cursor. Each list is in `(modified, id)` order, oldest change first (v0.0.168): the gate gives a
plate or code to the last row that holds it. `batas` 1..500. Inactive and replaced rows are sent
too, so the PC learns a deactivation; rows deleted at the gate or on the cloud carry `deleted_at` (a tag has none; a deleted vehicle's active tags arrive
REPLACED), and only a PC that could read the row receives its delete. A company,
vehicle or crew another SPBE's gate made is not sent until the MOR edits it (then the MOR owns it), **unless that SPBE's
"Daftar dari tablet" switch is on** (2026-12-22, set by our team on the Bengkel page): then its gate-made rows, and the
tags of its gate-made trucks, are shared with every SPBE of the same MOR, never another MOR. A row shared once stays
shared for good (the cloud marks it): after the switch goes off its later changes (a truck BLOCKED, a crew INACTIVE,
a tag LOST or REPLACED, a delete) still reach every PC of the MOR, so a blocked truck or lost tag never stays valid at
another gate; only rows the gate makes after switching off stay its own. Switching it on re-stamps that SPBE's
gate-made rows, so PCs whose cursor is past them get them on the next pull. Rows changed in the last 60 seconds are sent at once but the cursor stops before them, so they come again until they settle (the same settle line as 4.8a, `spbe.potong_settle`).

| Key | Type | Rule |
|---|---|---|
| `versi` | int | 1 |
| `mor` | text | the caller's MOR |
| `perusahaan`, `kendaraan`, `awak`, `tag` | list | the rows of each jenis on this page |
| `kursor` | text | opaque; pass it back unchanged |
| `ada_lagi` | bool | another page follows |
| `waktu_server` | timestamp | |
| `setelan` | object | `{daftar_tablet: bool}`, the caller's SPBE's switch (2026-12-22): on, the tablet may create and edit companies, trucks and crews; off (default), masters come from the cloud only. Absent from an older cloud: treat as off |

A `tag` row carries `tid` and `epc`: the gate accepts a tap only when both match (an EPC alone can be cloned). `tid`
is null for a tag registered without one (2026-12-19: the gate's reader sends the EPC only for now); the gate then
matches the EPC alone. It also carries `sisi` (2026-12-22): `SOPIR` (the driver's side of the truck) or `KENEK`
(the co-driver's side), named from the truck itself, or null for a tag registered without one.

**`bpt.spbe.cari(tid, epc, plate)`** (read only): a tag or plate the PC does not know. Give `tid` and `epc` together
(hex, 8..64), `epc` alone (finds only a tag registered without a TID), or `plate` (a MOR-made truck or the caller's own SPBE's, or another gate's of the same MOR that is shared, as `tarik_master`). A `tid` without `epc` is refused. Answers `{ada: false}` (unknown, an EPC alone for a tag that has a TID, or a TID registered with another EPC: a likely clone, the
same answer so a TID is no oracle; the cloud's audit line tells them apart), or `{ada: true, mor, mor_sendiri,
kendaraan: {id, plate_display, type, company_name, status}, awak: null}`. Never an EPC. `awak` is always null since
2026-12-17: a crew belongs to its company, not a truck (kept for v1 readers). `mor_sendiri`
false means another MOR's truck: the gate asks the Manager SPBE's PIN (visit `other_mor`). Besides its per-minute
limit, a PC may call it 3000 times a day (`bpt_spbe_harian_cari`); past that, 429.

**`bpt.spbe.daftar_tag(vehicle_id, epc, tid?, oleh?, sisi?)`**: our team binds a truck's sticker from the gate's developer page.
The truck must be in the caller's MOR and made by the MOR, by the caller's own SPBE, or by another gate of the MOR and shared, as `tarik_master` (else `{hasil: "tolak", alasan:
"kendaraan-tidak-ada"}`); a TID or EPC active on another truck is `{hasil: "tolak", alasan: "tag-dipakai"}`; the same
pair again is `{hasil: "sudah"}`; a truck holds at most 2 active tags (Abel 2026-12-22: the second needs no MOR,
and either active tag read passes the gate), so a truck that already has 2 is `{hasil: "tolak", alasan: "tag-ada"}`,
as is the truck's own active TID or EPC sent in another pair (the MOR marks a tag lost or replaced on Master SPBE
first, so a stolen PC cannot pile tags on a truck); otherwise `{hasil: "baru", id}`. `tarik_master` sends each tag
as its own row, so a truck may come with two ACTIVE tag rows. `epc` and `tid` are hex, 8..64 (any case, trimmed); a bad one is refused (417).
`tid` is optional (2026-12-19; absent, null or empty): an `epc` alone registers a tag without a TID; the
same EPC again is `sudah` with or without a TID, and a TID for a truck whose active tag has none is `tag-ada` (no
silent upgrade). `sisi` is optional (2026-12-22; absent, null or empty: no side, an older PC): `SOPIR` or `KENEK`,
anything else is refused (417). A new tag on a side another ACTIVE tag of the same truck holds is `{hasil: "tolak",
alasan: "sisi-dipakai"}` (checked after `tag-dipakai`, before `tag-ada`); a blank side never clashes, and `sudah`
keeps the stored side whatever `sisi` the repeat sends. At most 50 calls a day per PC
(`bpt_spbe_harian_tag`); past that, 429.

**`bpt.spbe.gi(visit_id, product, qty, document_number, plate)`**: post an agent truck's Good Issue (SOP 6.9.4).
`product` one of `LPG_3KG`, `LPG_5_5KG`, `LPG_12KG`, `LPG_50KG`; `qty` cylinders 1..100000. The cloud books
`qty x size` kg out of the SPBE's stock book (Mutasi Stok SPBE). Answers `{versi, hasil: "baru" | "sudah", gi_number,
kg}`; a resend for the same visit answers the same number with `sudah`. The visit need not have reached the cloud yet;
if it has, it must be the caller's SPBE's. The balance may go negative: filling happens inside the SPBE and never
blocks a truck. A deleted visit (on the cloud, or by the gate's `deleted_at`) answers `sudah` with
`gi_number` `GI-DIHAPUS` and books nothing; a visit item with `deleted_at` also takes its booked GR and GI out.

---

## 5. Answer (200)

```json
{"message": {"versi": 1, "id": "a1b2c3d4e5f60718",
  "hasil": [
    {"event_id": "019a8f3e-7c11-7a2b-9d1e-3f5a6b7c8d90", "hasil": "baru"},
    {"event_id": "019a8f3e-7c12-7c4d-8e2f-4a6b7c8d9e01", "hasil": "sudah"},
    {"event_id": "019a8f3e-7c13-7e6f-9f3a-5b7c8d9e0f12", "hasil": "tolak", "alasan": "field-asing"}
  ]}}
```

One entry per item, in the request's order; `event_id` echoed only when it had the right shape, else null. `alasan`
only with `tolak`. `id` is 16 lowercase hex, the audit line's id.

---

## 6. Where each jenis lands (bpt DocTypes) and what replicates

Every row also gets `spbe` (Link SPBE, from Perangkat Lokasi `spbe`) and `seq` (Long Int, a bigint: the last applied
item's seq, so 2^53 - 1 is stored exactly).
Field names equal the wire keys, except: Frappe `name` = `data.id`; `flags` -> `penanda` (Small Text, comma-joined;
`flags` clashes with Frappe's `Document.flags`); company `name` -> `nama`; a child row's `id` -> `id_sumber`; `dokumen`: `source` -> `sumber`, `created_by_name` -> `dibuat_oleh`, `reason` -> `alasan`, `cloud_checked` -> `cek_cloud` (an override's `reason` keeps its name); `source` and `cloud_checked` are stored as screen labels (CLOUD/GATE as Cloud/Manual gate, false/true as Belum dicek cloud/Sudah dicek); on an update an absent one of these four keeps the stored value;
`samples` -> Long Text holding the compact JSON. Timestamps are Datetime(6) in the cloud's zone; decimals Float
with 3 decimals (they are display figures, not money).

| jenis | spbe-gate table | bpt DocType | Named by |
|---|---|---|---|
| `visit` | `visits` | Kunjungan SPBE | `data.id` |
| `bongkar` | `unloading_params` | Langkah Kunjungan (child of Kunjungan SPBE, table field `langkah`), `jenis` = `bongkar` | `id_sumber` = `data.id` |
| `qc` | `qc_samplings` | Langkah Kunjungan, `jenis` = `qc` | `id_sumber` = `data.id` |
| `transaksi` | `transactions` | Transaksi SPBE | `data.id` |
| `override` | `overrides` | **Override SPBE** (new: a `REJECT` has no visit, and an `ALLOW` arrives before its visit) | `data.id` |
| `kendaraan` | `vehicles` | Kendaraan SPBE | `data.id` |
| `perusahaan` | `companies` | Perusahaan SPBE | `data.id` |
| `dokumen` | `documents` | Dokumen SPBE | `data.id` |
| `awak` | `crews` | **Awak SPBE** (code, name since 2026-12-22, role, company, licence validity, consent; face status per SPBE in `wajah_di`; never a licence number or face data) | `data.id` |

Langkah Kunjungan fields: `jenis`, `id_sumber`, `created_at`, `updated_at`, `deleted_at`, `seq`, `user_id`,
`user_code`, and per jenis `phase`, `level_pct`, `pressure_kgcm2`, `temp_c`, `source`, `ts` (bongkar) or `samples`
(qc). Links between rows stay as id text (Data 36), not Link fields, so arrival order never matters except for the
child rows.

Since 2026-11-17 only `visit`, `override`, `kendaraan`, `perusahaan` and `dokumen` are written (`driver_name` into
Kunjungan SPBE's Data field `driver_name`, label Pengemudi). Transaksi SPBE and Langkah Kunjungan keep the
rows stored before (no destructive migration: they still replicate and are scoped as below), and nothing new lands in
them. Awak SPBE is written again since 2026-12-22 (4.9).

Not sent in v1: `attempts`, `gate_events`, `checklists`, `rfid_tags`, `crew_vehicle_links`, `site_company_links`,
`face_templates`, `users`, `lanes`, `sites`, `device_heartbeats`; since 2026-11-17 also `transactions`,
`unloading_params`, `qc_samplings` (and `crews` from 2026-11-17 to 2026-12-22; sent again since, 4.9).

**Replication to the on-prem copy** (`replikasi/skema.py` `REPLIKA`): all nine DocTypes and SPBE replicate; in each,
every field is `ya` except `seq` and `nomor_kunci` (`tidak`: sync bookkeeping and the clash key), Dokumen SPBE's
`belum_lengkap` and `baris_excel` (`tidak`: the Import Excel draft flag and the raw mySAP row, 2026-12-22) and SPBE's
`daftar_tablet` (`tidak`: our team's switch on the cloud, 4.12); the Dokumen SPBE fields `sumber`, `dibuat_oleh`, `alasan`, `cek_cloud`, `bentrok_dengan`, `alasan_batal`, `diubah_di_gate` replicate (`ya`). Langkah Kunjungan goes with its parent. No stored `<` or
`>` (refused at the door, section 2), so `skema.sudut_tersimpan` holds. Read scope (Task 4.2): Pertamina every row,
Pertamina MOR the rows whose `spbe` has its MOR, nobody else.

---

## 7. Refusal codes (`alasan`)

**Temporary:** `batas-harian`, `bentrok`, `waktu-depan`, `tunda`, `perusahaan-tidak-ada`.

`perusahaan-tidak-ada` (2026-12-22): an `awak` whose `company_id` the caller may not read (unknown, another MOR's, or
another gate's company while that gate's switch is off and the company was never shared, `dibagi_mor`, 4.12). An
edit that keeps the crew's stored company is not judged again. Temporary because the company may arrive later in the
queue; like every temporary code it makes the rest of the batch `tunda`.

**Permanent** (agent: karantina + alarm):

- envelope per item: `kejadian-tipe` (an item that is not an object), `field-asing` (an unknown key at item or `data`
  level, or an excluded key), `event_id-wajib`, `event_id-tipe`, `event_id-rentang`, `event_id-ganda`, `seq-wajib`,
  `seq-tipe`, `seq-rentang`, `seq-ganda`, `jenis-wajib`, `jenis-tipe`, `jenis-rentang`, `data-wajib`, `data-tipe`
- values: `<field>-wajib`, `<field>-tipe`, `<field>-rentang` for every key of section 4 (`id-wajib`, `updated_at-tipe`, `source-rentang`, `cloud_checked-tipe`, `edit_id-tipe`,
  `samples-rentang`, `flags-rentang`, ...); `teks-tidak-aman` (any text with `<`, `>`, a control character or a lone
  surrogate); `created_at-rentang` also for a `visit`, `transaksi` or `override` whose `created_at` is more than 5
  minutes after its `updated_at` or older than 10 years (section 3 step 7); the 10-year bound applies to an update
  of an existing row too, so such a row can no longer be changed (accepted: pilot data is new)
- apply: `id-spbe-lain`, `source-cloud` (a new `dokumen` id claiming `CLOUD`), `edit_id-lain` (an `edit_id` naming another document's history row), `induk-tidak-ada`, `langkah-penuh` (a new `bongkar`/`qc` row for a visit that already holds
  40; an update of an existing row is fine), `validasi`

Since 2026-11-17 `induk-tidak-ada` and `langkah-penuh` are no longer answered (a `bongkar` or `qc` item is `sudah`). An
item of a retired jenis still gets the envelope codes above; its `data` is not checked.

---

## 8. spbe-gate side (Task 4.1) and the hand-off to the agent

- Every write to `visits`, `transactions`, `overrides`, `unloading_params`, `qc_samplings`, `vehicles`, `companies`,
  `documents`, `crews` adds one `outbox` row **in the same SQL transaction**: `kind` = the table name, `payload` =
  that row's `data` exactly as section 4 (excluded keys left out, display fields added, decimals as strings, uuids
  lowercase, timestamps `isoformat()` with zone). `outbox.seq bigserial` (new migration).
- Since 2026-11-17 (section 11) only `visits`, `overrides`, `vehicles`, `companies` and `documents` enqueue; a visit's
  `driver_name` is its crew's `crews.name`, sent as a display field (cut to 100 characters, characters the cloud
  refuses removed, null when empty), never the crew row itself. Unsent rows of the four retired kinds are marked sent
  by that migration, so they never leave the PC.
- Since 2026-12-22 `crews` enqueue again (`awak`, 4.9, with `name`), for crews the tablet makes or edits.
- `updated_at` on those writes = `clock_timestamp()` (section 3).
- kind -> jenis: `visits` `visit`, `transactions` `transaksi`, `overrides` `override`, `unloading_params` `bongkar`,
  `qc_samplings` `qc`, `vehicles` `kendaraan`, `companies` `perusahaan`, `documents` `dokumen`, `crews` `awak`. The
  edge-only kinds (`attempts`, `gate_events`, `checklists`) are no longer enqueued (their consumer, the spbe-gate
  central, is gone); old unsent rows of them are marked sent by the migration.
- Hand-off (pre-freeze edit 2026-11-14, before any implementation): the agent never touches PostgreSQL. spbe-edge
  serves a loopback-only HTTP hand-off on `127.0.0.1:8471`, outside the web's `/api` proxy, with `Authorization:
  Bearer <64 hex>` read from a token file (0600, path configurable). `GET /v1/outbox/events?limit=1..500` returns
  `{"events": [{"event_id", "seq", "kind", "payload"}]}`: unsent rows (`sent_at IS NULL`) ordered by `seq`, `kind` =
  the contract `jenis`, `payload` = the contract `data`. The agent inserts them into its own queue (ignoring an
  `event_id` it holds), commits, then calls `POST /v1/outbox/acks {"event_ids": [...]}`, which sets `sent_at =
  now()` (meaning "handed to agen-lokasi"), idempotent. Errors 401, 422, 503. A crash between the two takes the rows
  again and the insert ignores them. Taking by `sent_at IS NULL` and marking by `event_id`, never by a seq cursor or
  range, is required: a bigserial value is taken at insert and committed later, so a cursor would skip it.
  `POST /v1/outbox/resends` enqueues every row again once per new PC identity. English names since 2026-12-01
  (spbe-gate PR #20, agen-lokasi PR #8); this loopback hand-off is not part of the cloud contract.
- First start (and after Task 4.1 ships on a PC with data): a one-off fill enqueues every existing row of the nine
  tables in this order: `companies`, `vehicles`, `crews`, `documents`, `visits`, `transactions`, `overrides`,
  `unloading_params`, `qc_samplings`.
- SPEC-EDGE §8's uplink (`POST {central}/sync/ingest`) is replaced by this hand-off.

---

## 9. JSON Schema (draft 2020-12)

The agent may validate before sending; the cloud is the authority (it also checks what a schema cannot: `valid_to`
after `valid_from`, decimals > 0, real dates, `teks-tidak-aman` on lone surrogates, uniqueness inside a batch).

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://perta-pas.invalid/schema/spbe-kirim-v1.json",
  "title": "bpt.spbe.kirim v1",
  "type": "object",
  "additionalProperties": false,
  "required": ["versi", "kejadian"],
  "properties": {
    "versi": {"const": 1},
    "kejadian": {"type": "array", "minItems": 1, "maxItems": 500, "items": {"$ref": "#/$defs/kejadian"}}
  },
  "$defs": {
    "uuid": {"type": "string", "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"},
    "uuid_n": {"anyOf": [{"$ref": "#/$defs/uuid"}, {"type": "null"}]},
    "waktu": {"type": "string", "maxLength": 40, "pattern": "^(20)[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$"},
    "waktu_n": {"anyOf": [{"$ref": "#/$defs/waktu"}, {"type": "null"}]},
    "tanggal_n": {"anyOf": [{"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"}, {"type": "null"}]},
    "desimal": {"type": "string", "pattern": "^-?[0-9]{1,11}(\\.[0-9]{1,3})?$"},
    "desimal_n": {"anyOf": [{"$ref": "#/$defs/desimal"}, {"type": "null"}]},
    "aman": {"type": "string", "pattern": "^[^<>\\u0000-\\u001f\\u007f-\\u009f\\u2028\\u2029]*$"},
    "kode": {"type": "string", "pattern": "^[A-Za-z0-9._-]{1,20}$"},
    "kode_n": {"anyOf": [{"$ref": "#/$defs/kode"}, {"type": "null"}]},
    "plat": {"allOf": [{"$ref": "#/$defs/aman"}, {"minLength": 1, "maxLength": 20}]},
    "plat_n": {"anyOf": [{"$ref": "#/$defs/plat"}, {"type": "null"}]},
    "nama_pt": {"allOf": [{"$ref": "#/$defs/aman"}, {"minLength": 1, "maxLength": 100}]},
    "no_dok": {"allOf": [{"$ref": "#/$defs/aman"}, {"minLength": 1, "maxLength": 50}]},
    "no_dok_n": {"anyOf": [{"$ref": "#/$defs/no_dok"}, {"type": "null"}]},
    "erp_n": {"anyOf": [{"allOf": [{"$ref": "#/$defs/aman"}, {"minLength": 1, "maxLength": 64}]}, {"type": "null"}]},
    "baris": {
      "type": "object",
      "required": ["id", "created_at", "updated_at"],
      "properties": {
        "id": {"$ref": "#/$defs/uuid"},
        "created_at": {"$ref": "#/$defs/waktu"},
        "updated_at": {"$ref": "#/$defs/waktu"},
        "deleted_at": {"$ref": "#/$defs/waktu_n"}
      }
    },
    "kejadian": {
      "type": "object",
      "additionalProperties": false,
      "required": ["event_id", "seq", "jenis", "data"],
      "properties": {
        "event_id": {"$ref": "#/$defs/uuid"},
        "seq": {"type": "integer", "minimum": 1, "maximum": 9007199254740991},
        "jenis": {"enum": ["visit", "transaksi", "override", "bongkar", "qc", "kendaraan", "perusahaan", "dokumen", "awak", "ketidaksesuaian", "palang"]},
        "data": {"type": "object"}
      },
      "allOf": [
        {"if": {"properties": {"jenis": {"const": "visit"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/visit"}}}},
        {"if": {"properties": {"jenis": {"const": "transaksi"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/transaksi"}}}},
        {"if": {"properties": {"jenis": {"const": "override"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/override"}}}},
        {"if": {"properties": {"jenis": {"const": "bongkar"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/bongkar"}}}},
        {"if": {"properties": {"jenis": {"const": "qc"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/qc"}}}},
        {"if": {"properties": {"jenis": {"const": "kendaraan"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/kendaraan"}}}},
        {"if": {"properties": {"jenis": {"const": "perusahaan"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/perusahaan"}}}},
        {"if": {"properties": {"jenis": {"const": "dokumen"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/dokumen"}}}},
        {"if": {"properties": {"jenis": {"const": "awak"}}}, "then": {"properties": {"data": {"$ref": "#/$defs/awak"}}}}
      ]
    },
    "visit": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["flow", "vehicle_id", "in_attempt_id", "gate_in_at", "state", "flags", "plate", "vehicle_type", "company_code", "company_name"],
      "properties": {
        "site_id": {"$ref": "#/$defs/uuid_n"},
        "flow": {"enum": ["RECEIVING", "DISPATCH", "OWNER"]},
        "vehicle_id": {"$ref": "#/$defs/uuid"},
        "crew_id": {"$ref": "#/$defs/uuid_n"},
        "document_id": {"$ref": "#/$defs/uuid_n"},
        "in_attempt_id": {"$ref": "#/$defs/uuid"},
        "out_attempt_id": {"$ref": "#/$defs/uuid_n"},
        "gate_in_at": {"$ref": "#/$defs/waktu"},
        "gate_out_at": {"$ref": "#/$defs/waktu_n"},
        "state": {"enum": ["IN_SITE", "COMPLETED", "CANCELLED"]},
        "flags": {"type": "array", "maxItems": 20, "uniqueItems": true, "items": {"type": "string", "pattern": "^[A-Z0-9_]{1,40}$"}},
        "plate": {"$ref": "#/$defs/plat"},
        "vehicle_type": {"enum": ["SKID_TANK", "AGENT_TRUCK", "OWNER"]},
        "company_code": {"$ref": "#/$defs/kode"},
        "company_name": {"$ref": "#/$defs/nama_pt"},
        "document_type": {"enum": ["SPA", "LO", "DO", "SPP", "BPPK", null]},
        "document_number": {"$ref": "#/$defs/no_dok_n"},
        "crew_code": {"$ref": "#/$defs/kode_n"},
        "driver_name": {"anyOf": [{"$ref": "#/$defs/nama_pt"}, {"type": "null"}]}
      }
    },
    "transaksi": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["visit_id", "kind", "qty", "uom", "plate"],
      "properties": {
        "visit_id": {"$ref": "#/$defs/uuid"},
        "kind": {"enum": ["GR", "GI"]},
        "document_id": {"$ref": "#/$defs/uuid_n"},
        "qty": {"$ref": "#/$defs/desimal"},
        "uom": {"enum": ["KG", "CYL"]},
        "qty_document": {"$ref": "#/$defs/desimal_n"},
        "variance": {"$ref": "#/$defs/desimal_n"},
        "posted_to_erp_at": {"$ref": "#/$defs/waktu_n"},
        "erp_ref": {"$ref": "#/$defs/erp_n"},
        "plate": {"$ref": "#/$defs/plat"},
        "document_number": {"$ref": "#/$defs/no_dok_n"}
      }
    },
    "override": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["attempt_id", "hold_code", "action", "reason", "lane_code"],
      "properties": {
        "attempt_id": {"$ref": "#/$defs/uuid"},
        "user_id": {"$ref": "#/$defs/uuid_n"},
        "hold_code": {"type": "string", "pattern": "^[A-Z0-9_]{1,40}$"},
        "action": {"enum": ["ALLOW", "REJECT"]},
        "reason": {"allOf": [{"$ref": "#/$defs/aman"}, {"minLength": 2, "maxLength": 500}]},
        "lane_code": {"$ref": "#/$defs/kode"},
        "plate": {"$ref": "#/$defs/plat_n"},
        "user_code": {"$ref": "#/$defs/kode_n"}
      }
    },
    "bongkar": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["visit_id", "phase", "level_pct", "pressure_kgcm2", "temp_c", "source", "ts"],
      "properties": {
        "visit_id": {"$ref": "#/$defs/uuid"},
        "phase": {"enum": ["START", "END"]},
        "level_pct": {"type": "number", "minimum": 0, "maximum": 100},
        "pressure_kgcm2": {"type": "number", "minimum": 0, "maximum": 50},
        "temp_c": {"type": "number", "minimum": -20, "maximum": 80},
        "source": {"enum": ["MANUAL", "ATG"]},
        "ts": {"$ref": "#/$defs/waktu"},
        "user_id": {"$ref": "#/$defs/uuid_n"},
        "user_code": {"$ref": "#/$defs/kode_n"}
      }
    },
    "qc": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["visit_id", "samples"],
      "properties": {
        "visit_id": {"$ref": "#/$defs/uuid"},
        "samples": {
          "type": "array", "minItems": 1, "maxItems": 100,
          "items": {
            "type": "object", "additionalProperties": false, "required": ["weight_kg", "leak_ok"],
            "properties": {"weight_kg": {"type": "number", "exclusiveMinimum": 0, "maximum": 100}, "leak_ok": {"type": "boolean"}}
          }
        },
        "user_id": {"$ref": "#/$defs/uuid_n"},
        "user_code": {"$ref": "#/$defs/kode_n"}
      }
    },
    "kendaraan": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["plate_display", "plate_key", "type", "company_id", "status", "company_code", "company_name"],
      "properties": {
        "plate_display": {"$ref": "#/$defs/plat"},
        "plate_key": {"type": "string", "pattern": "^[A-Z0-9]{1,15}$"},
        "type": {"enum": ["SKID_TANK", "AGENT_TRUCK"]},
        "company_id": {"$ref": "#/$defs/uuid"},
        "capacity_kg": {"$ref": "#/$defs/desimal_n"},
        "capacity_cylinders": {"anyOf": [{"type": "integer", "minimum": 1, "maximum": 100000}, {"type": "null"}]},
        "kir_valid_until": {"$ref": "#/$defs/tanggal_n"},
        "status": {"enum": ["ACTIVE", "BLOCKED"]},
        "company_code": {"$ref": "#/$defs/kode"},
        "company_name": {"$ref": "#/$defs/nama_pt"}
      }
    },
    "perusahaan": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["code", "name", "kind"],
      "properties": {
        "code": {"$ref": "#/$defs/kode"},
        "name": {"$ref": "#/$defs/nama_pt"},
        "kind": {"enum": ["TRANSPORTER", "AGENT"]}
      }
    },
    "dokumen": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["type", "number", "company_id", "qty", "uom", "product", "valid_from", "valid_to", "status", "company_code", "company_name"],
      "properties": {
        "site_id": {"$ref": "#/$defs/uuid_n"},
        "type": {"enum": ["SPA", "LO", "DO", "SPP", "BPPK"]},
        "number": {"$ref": "#/$defs/no_dok"},
        "company_id": {"$ref": "#/$defs/uuid"},
        "vehicle_id": {"$ref": "#/$defs/uuid_n"},
        "qty": {"$ref": "#/$defs/desimal"},
        "uom": {"enum": ["KG", "CYL"]},
        "product": {"enum": ["LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"]},
        "valid_from": {"$ref": "#/$defs/waktu"},
        "valid_to": {"$ref": "#/$defs/waktu"},
        "status": {"enum": ["OPEN", "IN_USE", "CONSUMED", "CANCELLED"]},
        "erp_ref": {"$ref": "#/$defs/erp_n"},
        "company_code": {"$ref": "#/$defs/kode"},
        "company_name": {"$ref": "#/$defs/nama_pt"},
        "plate": {"$ref": "#/$defs/plat_n"}
      }
    },
    "awak": {
      "$ref": "#/$defs/baris",
      "unevaluatedProperties": false,
      "required": ["name", "role", "company_id", "status"],
      "properties": {
        "code": {"$ref": "#/$defs/kode"},
        "name": {"$ref": "#/$defs/nama_pt"},
        "role": {"enum": ["AMT", "DRIVER"]},
        "company_id": {"$ref": "#/$defs/uuid"},
        "license_valid_until": {"$ref": "#/$defs/tanggal_n"},
        "status": {"enum": ["ACTIVE", "INACTIVE"]},
        "consent_at": {"$ref": "#/$defs/waktu_n"},
        "company_code": {"$ref": "#/$defs/kode"},
        "company_name": {"$ref": "#/$defs/nama_pt"},
        "face_registered": {"type": ["boolean", "null"]},
        "face_at": {"$ref": "#/$defs/waktu_n"}
      }
    },
    "jawaban": {
      "type": "object",
      "additionalProperties": false,
      "required": ["versi", "id", "hasil"],
      "properties": {
        "versi": {"const": 1},
        "id": {"type": "string", "pattern": "^[0-9a-f]{16}$"},
        "kode": {"const": "sibuk"},
        "hasil": {
          "type": "array",
          "items": {
            "type": "object", "additionalProperties": false, "required": ["event_id", "hasil"],
            "properties": {
              "event_id": {"$ref": "#/$defs/uuid_n"},
              "hasil": {"enum": ["baru", "sudah", "tolak"]},
              "alasan": {"type": "string", "pattern": "^[a-z0-9_-]{1,40}$"}
            }
          }
        }
      }
    }
  }
}
```

`unevaluatedProperties: false` with the `$ref` to `baris` makes `id`, `created_at`, `updated_at`, `deleted_at` the
only shared keys; anything else unlisted fails (the cloud answers `field-asing`). `jawaban` is `message`'s content.

---

## 10. Example batch

```json
{"versi": 1, "kejadian": [
  {"event_id": "019a8f3e-7c11-7a2b-9d1e-3f5a6b7c8d90", "seq": 1041, "jenis": "visit", "data": {
    "id": "019a8f3e-7b00-7a00-8a00-000000000001", "created_at": "2026-11-14T02:10:04.120345+00:00",
    "updated_at": "2026-11-14T02:10:04.120345+00:00", "deleted_at": null,
    "site_id": "019a0000-0000-7000-8000-000000000001", "flow": "RECEIVING",
    "vehicle_id": "019a0000-0000-7000-8000-0000000000a1", "crew_id": "019a0000-0000-7000-8000-0000000000c1",
    "document_id": "019a0000-0000-7000-8000-0000000000d1", "in_attempt_id": "019a8f3e-7a00-7a00-8a00-000000000001",
    "out_attempt_id": null, "gate_in_at": "2026-11-14T02:10:04.120345+00:00", "gate_out_at": null,
    "state": "IN_SITE", "flags": ["ANPR_MISS"], "plate": "B 9123 KXA", "vehicle_type": "SKID_TANK",
    "company_code": "TRP-001", "company_name": "PT Angkut Gas Nusantara", "document_type": "SPA",
    "document_number": "SPA-2026-000123", "crew_code": "AMT-001", "driver_name": "Budi Santoso"}},
  {"event_id": "019a8f40-0101-7b2b-9d1e-3f5a6b7c8d91", "seq": 1047, "jenis": "bongkar", "data": {
    "id": "019a8f40-0100-7a00-8a00-000000000002", "created_at": "2026-11-14T02:31:00.5+00:00",
    "updated_at": "2026-11-14T02:31:00.5+00:00", "deleted_at": null,
    "visit_id": "019a8f3e-7b00-7a00-8a00-000000000001", "phase": "START", "level_pct": 82.5,
    "pressure_kgcm2": 7.2, "temp_c": 31, "source": "MANUAL", "ts": "2026-11-14T02:31:00.5+00:00",
    "user_id": "019a0000-0000-7000-8000-0000000000e1", "user_code": "GK-01"}}
]}
```

The `bongkar` item is what a sender from before 2026-11-17 sends: answered `sudah`, nothing stored (section 11).

---

## 11. Changes after freeze

The wire is unchanged, so this stays v1. What was corrected to match the code (Phase 4):

- 3.3: an item with no usable `seq` sorts first and keeps its permanent code, so it never hides behind a later item.
- 7: `langkah-penuh` stays a permanent code. The agent (`agen-lokasi`) treats any non-temporary code as karantina (the
  item is parked and alarmed, not retried), so a visit that holds 40 child rows parks the 41st.
- 7: the child cap is 40 per visit, not 50: the on-prem copy's page check (`periksa.ANAK_MAKS` 40) refuses a parent
  with more child rows and would stop pulling everything; `spbe._check` asserts `LANGKAH_MAKS <= periksa.ANAK_MAKS`.
- 6: `seq` is a Long Int (bigint) on every SPBE DocType, not an Int, so the contract's largest seq is stored exactly.

**2026-11-17, five jenis and the driver's name (Abel, product decision; bpt v0.0.34, spbe-gate migration 0004).** Data
Kendaraan shows per visit the plate, company, driver, gate in, gate out, duration and the visit's state; nothing else of
the gate is kept.

- 4.1: `visit` gets the optional display field `driver_name` (text 1..100, the section 2 text rules, so `<`, `>` and
  control characters are `teks-tidak-aman`): `crews.name` of the visit's crew. It is the only crew field the cloud
  holds; licence and id numbers stay excluded (data minimisation, UU PDP).
- 4.2, 4.4, 4.5, 4.9: `transaksi`, `bongkar`, `qc`, `awak` are retired. The sender stops emitting them. The cloud
  still takes such an item through the item envelope (section 1, codes of section 7) and answers `sudah` without
  checking or storing its `data`. Why `sudah` and not a refusal: a PC in the field that still sends them never has a
  batch refused, and the agent does not park and alarm them (any permanent code is karantina) or retry them forever
  (a temporary code); `sudah` means "nothing more to do" to the agent and stores nothing we decided not to keep. The
  audit line counts them (`abaikan`). Rows of Transaksi SPBE, Awak SPBE and Langkah Kunjungan stored before stay
  (no destructive migration); they keep replicating and stay scoped by MOR.
- Why still v1: an old sender's batch works unchanged (the key is optional, the retired jenis answer `sudah`). The
  one order that matters: **the cloud first.** A sender with `driver_name` reaching a cloud older than v0.0.34 gets
  `field-asing` for every visit, so bpt v0.0.34 ships before spbe-gate's migration 0004 reaches a PC.

**2026-12-17, the SOP gate flow (Abel; SOP-OPS-002, design `2026-12-17-alur-gate-sop-design.md`).**

- 4.1: `visit` gets sixteen optional keys (BAST, Kepala Regu verification, cylinder counts, GI number, Manager
  approval, substitute crew, other MOR, manual entry); `vehicle_type` and 4.6 `type` add `OWNER`. A visit with
  `bast_kg` books one GR in the SPBE's stock book; a later `bast_kg` moves that GR, never books a second.
- 4.6, 4.7: masters now come from Pertamina MOR in the cloud (4.12 `tarik_master`). A gate-made `kendaraan` or
  `perusahaan` is still accepted and stamped with its SPBE's MOR; a row the cloud made (no SPBE) answers `sudah`, so
  the cloud's copy wins.
- 4.10, 4.11: two new jenis, `ketidaksesuaian` and `palang`.
- 4.12: four new doors, `tarik_master`, `cari`, `daftar_tag`, `gi`.
- Why still v1: every new key is optional and every new jenis or door is new. The order that matters is again
  **the cloud first**: a PC sending the new keys or jenis to an older cloud gets `field-asing` or `jenis-rentang` (permanent, so the agent parks them).

**2026-12-21, the gate photo (Abel; design `2026-12-21-spbe-foto-gate-twin-design.md`).** A new door, section 12:
one CCTV photo per visit and direction. Still v1: the door is new and `kirim` is unchanged. **The cloud first**: an
older cloud answers 404 at nginx for the path, which the agent treats as temporary.

**2026-12-22, registering from the tablet (Abel; design `2026-12-22-daftar-tablet-design.md`).** A per-SPBE switch,
SPBE `daftar_tablet` ("Daftar dari tablet", off by default, our team's on the Bengkel page; not replicated).

- 4.9: `awak` is stored again, now with the crew's `name` (required); `code`, `company_code` and `company_name`
  become optional (the display fields are ignored). `license_no` and face keys stay `field-asing`.
- 4.12: `tarik_master` answers `setelan`; a gate whose switch is on shares its gate-made companies, trucks, crews and
  tags with its MOR (`tarik_master`, `cari`, `daftar_tag`), never another MOR; a row shared once keeps reaching the
  MOR's PCs after the switch goes off (its later status changes must reach every gate that holds it).
- 7: new temporary code `perusahaan-tidak-ada`.
- Why still v1: `setelan` is a new answer key, `awak` was already a jenis. **The cloud first**: a crew with `name`
  reaching an older cloud is answered `sudah` and dropped (retired jenis), so bpt v0.0.131 ships before the PC sends
  crews; a PC must read a missing `setelan` as off.

**2026-12-22, the tag side (Abel).** 4.12: `daftar_tag` takes an optional `sisi` (`SOPIR`/`KENEK`) and may answer
`sisi-dipakai`; `tarik_master`'s tag rows carry `sisi`. Still v1: the parameter and the key are optional. **The cloud
first**: an older cloud ignores `sisi` (Frappe drops an unknown form field into `**kwargs`) and sends no `sisi` key,
which a PC reads as no side.

**2027-01-02 (v0.0.168).** 4.1: `flow` adds `OWNER` (a Truk BPT). 4.12: `tarik_master` sends each kind's rows oldest
change first. Still v1. **The cloud first**: an older cloud refuses `OWNER` as `flow-rentang`.

## 12. Gate photo door (`spbe.unggah_foto`)

`POST /api/v1/spbe/visit-photos` (`bpt.spbe.unggah_foto`) on the device host, `multipart/form-data`, the same token, gate secret and
certificate as `kirim`. Form fields:

| Field | Rule |
|---|---|
| `visit_id` | the visit's `data.id` (section 2 id rule), sent before through `kirim`. A gate event's photo sends `event_id` instead (never both): see `2026-12-29-kontrak-kejadian-v1.md` section 6 |
| `jenis` | `masuk` (gate in) or `keluar` (gate out) |
| `sha256` | 64 lowercase hex, the SHA-256 of the file's bytes |
| `berkas` | exactly one file part: a WebP (VP8, VP8L or VP8X), at most 200 KB, at most 1920 px on either side |

Limits: the whole body at most 216 KB; 60 calls per 60 s per account (site config `bpt_spbe_batas_foto`, over it
429); 2000 photos per SPBE per day (`bpt_spbe_foto_harian`). Guard order: role exactly Gate SPBE, the call limit,
mode sumber, `perangkat.jaga("SPBE")`, the SPBE row, the daily budget's config. A refusal there is a 403 "Ditolak.
ID <id>" (`spbe:bukan-spbe`, `spbe:mode`, `spbe:foto-harian-config`, ...).

Answer (200): `{"versi": 1, "id": "<16 hex>", "hasil": "ok" | "sudah" | "tunda" | "tolak", "alasan"?: str}`.

| `hasil` | `alasan` | Meaning, what the agent does |
|---|---|---|
| `ok` | | stored as a private File on the visit, field `foto_masuk` or `foto_keluar`, bytes as sent; done |
| `sudah` | | that field already holds a photo (a resend), or the visit was deleted on the cloud (2026-12-24); done |
| `tunda` | `visit-tidak-ada` | the visit is not stored yet (still in the outbox); retry later |
| `tunda` | `batas-harian` | the SPBE's daily budget is spent; retry tomorrow |
| `tunda` | `sibuk` | the visit's row is locked by another upload; retry |
| `tolak` | `parameter` | a field or the file part is missing or malformed; drop it |
| `tolak` | `foto-besar` | over 200 KB |
| `tolak` | `foto-sidik` | the bytes do not hash to `sha256` |
| `tolak` | `foto-format` | not a WebP, or it does not decode |
| `tolak` | `foto-piksel` | wider or taller than 1920 px (read from the header, never decoded) |
| `tolak` | `spbe-lain` | the visit belongs to another SPBE |

The photo never replicates (`foto_masuk`, `foto_keluar` are `tidak` in skema) and is shown only to who may watch that
SPBE's CCTV (`cctv.boleh_lihat`: System Manager, Pertamina, the SPBE's Pertamina MOR, with Setelan Akses `cctv`).
