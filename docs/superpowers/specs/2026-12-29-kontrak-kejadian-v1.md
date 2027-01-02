# Gate events contract v1: `POST bpt.kejadian.terima`

Status: **v1, 2026-12-29** (design `2026-12-29-gate-events-design.md` 5.5 and 5.6). Producer: spbe-gate's recorder;
carrier: `agen-lokasi` on the PC SPBE; consumer: bpt `bpt/kejadian.py` in mode sumber. Transport and identity:
`2026-11-14-kontrak-perangkat-v1.md`. A change to anything below is a v2 (`versi: 2`), never an in-place edit; a new
`code` is not a change.

## 1. Request

`POST https://perangkat.<domain>/api/v1/spbe/site-events` (`bpt.kejadian.terima`), client certificate and
`Authorization: token <key>:<secret>` of a `Gate SPBE` account.

```json
{"versi": 1, "kejadian": [ ...1 to 200 items... ]}
```

The whole body is at most 1,000,000 bytes, also when it holds fewer than 200 items. Its own call limit (20 a minute per
account), lock and daily cap (5,000 new rows per SPBE): nothing is shared with `spbe.kirim`.

Errors of the whole call:

| Status | Meaning | The sender |
|---|---|---|
| 403 | refused (account, certificate, mode, configuration) | resends later |
| 404 | the door is missing (an older cloud or edge) | waits an hour |
| 417 | `Gagal memproses. Coba lagi.` (the cloud failed) | resends later |
| 413 | nginx: the body is too large | sends a smaller batch, never drops an item |
| 417 | `Parameter tidak valid. ID <id>` (the envelope is wrong, or the body is over 1,000,000 bytes) | never resends it unchanged: over the limit a smaller batch, never dropping an item |
| 429 | too many calls | resends later |
| 503 | `{"kode": "sibuk"}`: another batch of this SPBE is being applied | resends later |
| any other status, any 5xx, or a body that is not the JSON envelope of section 3 | a proxy or a crash answered | resends later |

The two 417s differ only in the message. The body is
`{"exc_type": "ValidationError", "_server_messages": "<JSON string>"}`; parse `_server_messages` (a JSON array of JSON
strings) and read `message` of each. Only a `message` starting `Parameter tidak valid.` means never resend unchanged;
any other 417, or a body that does not parse, means resend later.

## 2. Item

| Key | Value |
|---|---|
| `id` | the event's uuid7 (lower case), the same on every resend |
| `revision` | integer 1 to 2147483647 |
| `code` | `[A-Z_]{1,30}` |
| `at` | ISO 8601 with a zone |
| `until` | ISO 8601 with a zone, or null |
| `lane` | `[A-Za-z0-9._-]{1,20}`, or null |
| `visit_id` | a visit's id (uuid), or null |
| `data` | an object, at most 4 KB as compact JSON |

No other key. `data` nests at most 5 deep (`data` itself is the first) and holds no integer past 64 bits, else `tolak`
with `data-tipe`. A `plate`, `tag_plate` or `camera_plate` inside the `data` of a code below is `[A-Z0-9 ]{1,15}` or null.

## 3. Answer

`{"versi": 1, "id": "<call id>", "hasil": [{"id", "hasil", "alasan"?}]}`, one per item in the request's order; `id` is
null when the item is not an object or has no usable id.

| `hasil` | Meaning | The sender |
|---|---|---|
| `baru` | stored | done |
| `diperbarui` | a higher `revision` replaced the stored content | done |
| `sudah` | an equal or lower `revision`: nothing changed | done |
| `tolak` | permanent: `alasan` says why (`<key>-tipe`, `<key>-rentang`, `<key>-wajib`, `field-asing`, `teks-tidak-aman`, `id-spbe-lain`, `validasi`) | stops sending it |
| `tunda` | temporary: `waktu-depan` (`at` or `until` over 5 minutes ahead), `batas-harian` (new rows only; a newer revision of a stored event still passes), `bentrok` | sends it again later |

Each item is judged alone: one refused item never fails the others.

## 4. `data` per code

| Code | `data` |
|---|---|
| `TAG` | `tag`, `plate`, `strength` (integer 0 to 100, or null), `lanes`, `started_pass` |
| `PLATE` | `plate`, `by` (`local`, `claude`, `tag`) |
| `FACE` | `result` (`MATCH`, `NO_MATCH`, `NOT_LIVE`, `NO_FACE`, `TIMEOUT`, `NO_CANDIDATES`) |
| `LOOP` | `lanes`, `unsure` |
| `BARRIER` | `action` (`open`, `close`), `which` (`left`, `right`, `both`, null), `why` (`PASS`, `OVERRIDE`, `HAND`, `EMERGENCY`, `REVERSE`), `result` (`ok`, `unconfirmed`, `refused`), `refusal` (`LOOP_OCCUPIED`, `LOOP_UNREADABLE`, `PORTAL_BUSY`, or null; stored, not shown) |
| `HOLD` | `hold` |
| `TAILGATE` | `plate` |
| `DEVICE` | `device`, the gate's own id `<kind>:<code>`, kinds `io` (relay and loop board, the ESP32), `anpr` (plate camera), `rfid` (tag reader), `cameras` (face camera); `until` null while it is still down |
| `PASSAGE` | `direction` (`IN`, `OUT`, null), `seen_by` (of `loop`, `camera`, `tag`), `process` (`YES`, `NO`, `UNKNOWN`), `opened_by` (`PASS`, `HAND`, `EMERGENCY`, `NOT_APP`, `UNKNOWN`), `reason` (1 to 40 characters, or null), `allowed` (boolean), `plate`, `plate_by` (`camera`, `claude`, `tag`, null), `tag_plate`, `camera_plate` (what the plate camera alone read, or null) and `camera_by` (`local`, `claude`, null), both optional, `photo_note` (`WAITING`, `OK`, `NO_PLATE`, `NO_RECORDING`) |
| `SYSTEM` | `what` (`EDGE_GAP` with `at` to `until`, `EVENTS_DROPPED`, `RECORDING_MISSING`), `count` |
| `SIGN_IN` | `result` (`ok`, `wrong`), `who` (staff code), `name`, `role` (its name on the gate) |
| `SIGN_OUT` | `who`, `name`, `role` |
| `STAFF_ACTION` | `what` (`COMPANY`, `VEHICLE`, `CREW`, `TAG`, `DOCUMENT`, `SCAN`, `RESET`, `SKIP_REST`), `act` (`ADD`, `CHANGE`, `REMOVE`; left out for `SCAN`, `RESET` and `SKIP_REST`, whose `lane` is set), `who`, `name`, `role` |

The last three (2026-12-30, Pantau SPBE phase 3) are written by the gate's web server under the same switch. A `wrong`
sign-in names a staff only when the code typed is one, at most one row a minute each; a code of nobody comes without
`who`, and what was typed is never sent. A session that ends by itself after 8 hours sends nothing. The cloud shows
these rows only to who may open Pantau SPBE, by the prefixes `SIGN_` and `STAFF_`: a new code about a staff member must
start with one of them.
Likewise a new code about a device or the PC must start with `DEVICE` or `SYSTEM`: a Pemantau SPBE is not shown those.

The gate's `FAULT` (a relay fault) of a `BARRIER` is sent as `result` `unconfirmed` with `refusal` null.

A `tag` string is cut to its last 4 characters for every code, unknown codes included; the cloud keeps no more.

A `claude` in `plate_by`, `by` or `camera_by` is for our developers only (2027-01-03): the cloud stores `camera`, `local`
and `local` in its place, and the truth in its own column `plate_reader`. A gate may send `camera_by` only to a cloud of
v0.0.169 or newer: an older one stores the word in `data`, which Pertamina and a MOR can read.

`photo_note` is stored apart from `data`, readable only with the photos themselves (the CCTV right); the cloud keeps it
when it is `[A-Z_]{1,30}`.

The gate never sends `photo_note` `EXPIRED`: the cloud sets it when it deletes an event's photos, 90 days after `at`.

Reasons the cloud reads (2026-12-31), all with `process` `UNKNOWN`, sent once the gate has compared the passing with its
recording: `NO_VEHICLE` (nobody, or only people, at the post) and `MOTORCYCLE` stay in the lists under their own names and
are in no figure, unless the row has a `plate`, `tag_plate` or `visit_id` (then the cloud drops the reason); `NOT_SEEN` (the recording neither shows nor excludes a vehicle) counts as "Belum pasti". A `NO` whose
`photo_note` is `WAITING`, or whose `data` holds `checking: true` (only the loop saw it, and the gate has not compared it
with its recording yet; the key is left out afterwards), shows as "Sedang dicek" and is in no figure until the next
revision, at most 2 hours from `at`: after that it counts as "Tanpa proses". A cloud older than this shows the three as "Belum pasti" with the raw reason.

An empty string is not a `reason`: it is refused (`reason-rentang`). Send null, or leave the key out.

The gate's setting `event_log` switched off and on again needs a `SYSTEM` `EDGE_GAP` from off to on, as for an edge that
was down; without it the report shows those hours as empty of vehicles, not as without data.

The cloud checks `direction`, `process`, `opened_by`, `reason` and `allowed` of a `PASSAGE` only; `process` and
`opened_by` are required. The report's "Data tidak lengkap" counts the `DEVICE` rows of kinds `io` and `anpr`
and the `SYSTEM` rows `EDGE_GAP`; any other kind is stored and listed only. An unknown `code` is stored with its `data` as sent (size limit only) and shown by its name.

## 5. Examples

One item per code; other repos copy this array as a test fixture. bpt's `kejadian._check_terima` runs it.

```json
[
 {"id": "019b6a10-0000-7000-8000-000000000001", "revision": 1, "code": "TAG", "at": "2026-12-29T02:00:00Z", "until": "2026-12-29T02:00:40Z", "lane": "IN-1", "visit_id": null, "data": {"tag": "9F3A", "plate": "D 8129 ZV", "strength": 78, "lanes": ["IN-1"], "started_pass": true}},
 {"id": "019b6a10-0000-7000-8000-000000000002", "revision": 1, "code": "PLATE", "at": "2026-12-29T02:00:00Z", "until": null, "lane": "IN-1", "visit_id": null, "data": {"plate": "D 8129 ZV", "by": "local"}},
 {"id": "019b6a10-0000-7000-8000-000000000003", "revision": 1, "code": "FACE", "at": "2026-12-29T02:00:00Z", "until": null, "lane": "IN-1", "visit_id": null, "data": {"result": "NO_CANDIDATES"}},
 {"id": "019b6a10-0000-7000-8000-000000000004", "revision": 1, "code": "LOOP", "at": "2026-12-29T02:00:00Z", "until": "2026-12-29T02:00:12Z", "lane": null, "visit_id": null, "data": {"lanes": ["IN-1", "OUT-1"], "unsure": false}},
 {"id": "019b6a10-0000-7000-8000-000000000005", "revision": 1, "code": "BARRIER", "at": "2026-12-29T02:00:00Z", "until": null, "lane": "IN-1", "visit_id": null, "data": {"action": "open", "which": "left", "why": "HAND", "result": "ok", "refusal": null}},
 {"id": "019b6a10-0000-7000-8000-000000000006", "revision": 1, "code": "HOLD", "at": "2026-12-29T02:00:00Z", "until": null, "lane": "IN-1", "visit_id": "019b6a10-0000-7000-8000-0000000000aa", "data": {"hold": "FACE_MISMATCH"}},
 {"id": "019b6a10-0000-7000-8000-000000000007", "revision": 1, "code": "TAILGATE", "at": "2026-12-29T02:00:00Z", "until": null, "lane": "IN-1", "visit_id": null, "data": {"plate": "D 8130 ZV"}},
 {"id": "019b6a10-0000-7000-8000-000000000008", "revision": 1, "code": "DEVICE", "at": "2026-12-29T02:00:00Z", "until": null, "lane": null, "visit_id": null, "data": {"device": "anpr:IN-1"}},
 {"id": "019b6a10-0000-7000-8000-000000000009", "revision": 2, "code": "PASSAGE", "at": "2026-12-29T02:00:00Z", "until": "2026-12-29T02:00:15Z", "lane": "IN-1", "visit_id": null, "data": {"direction": "IN", "seen_by": ["loop", "camera"], "process": "NO", "opened_by": "NOT_APP", "reason": null, "allowed": false, "plate": "D 8129 ZV", "plate_by": "camera", "tag_plate": null, "photo_note": "OK", "camera_plate": "D 8129 ZV", "camera_by": "local"}},
 {"id": "019b6a10-0000-7000-8000-000000000010", "revision": 1, "code": "SYSTEM", "at": "2026-12-29T02:00:00Z", "until": "2026-12-29T02:05:00Z", "lane": null, "visit_id": null, "data": {"what": "EDGE_GAP", "count": 1}},
 {"id": "019b6a10-0000-7000-8000-000000000011", "revision": 1, "code": "SIGN_IN", "at": "2026-12-29T02:00:00Z", "until": null, "lane": null, "visit_id": null, "data": {"result": "ok", "who": "SPV-001", "name": "Gate Keeper", "role": "Petugas Gate"}},
 {"id": "019b6a10-0000-7000-8000-000000000012", "revision": 1, "code": "SIGN_OUT", "at": "2026-12-29T02:00:00Z", "until": null, "lane": null, "visit_id": null, "data": {"who": "SPV-001", "name": "Gate Keeper", "role": "Petugas Gate"}},
 {"id": "019b6a10-0000-7000-8000-000000000013", "revision": 1, "code": "STAFF_ACTION", "at": "2026-12-29T02:00:00Z", "until": null, "lane": "IN-1", "visit_id": null, "data": {"what": "SCAN", "who": "SPV-001", "name": "Gate Keeper", "role": "Petugas Gate"}}
]
```

## 6. Photos

After the event is `baru`, `diperbarui` or `sudah`, its photos go one by one to the gate photo door
`POST https://perangkat.<domain>/api/v1/spbe/visit-photos` (`bpt.spbe.unggah_foto`, kontrak-spbe-v1 section 12, same account and
certificate): multipart, form fields `event_id` (the item's `id`, instead of `visit_id`; never both), `jenis` (`cctv`
or `plat`), `sha256` (lower-case hex of the file), and one file part `berkas`: WebP, at most 200 KB and 1920 px a side.

The answer is `{"versi": 1, "id", "hasil", "alasan"?}`:

| `hasil` | `alasan` | The sender |
|---|---|---|
| `ok` | | done |
| `sudah` | (that event already holds this `jenis`, or was deleted on the cloud) | done |
| `tunda` | `kejadian-tidak-ada` (send the event first), `batas-harian`, `sibuk` | sends it again later |
| `tolak` | `parameter`, `foto-besar`, `foto-sidik`, `foto-format`, `foto-piksel`, `spbe-lain` | stops sending it |

Event photos have their own daily budget (500 per SPBE, site config `bpt_spbe_foto_kejadian_harian`), apart from the
visit photos', and their own call limit (60 a minute per account, site config `bpt_spbe_batas_foto_kejadian`), beside the
visit photos' 60: over it 429, resend later. A backlog of one kind never holds up the other.

