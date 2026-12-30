# Failed face scans contract v1: `POST bpt.wajah_gagal.terima`

Status: **v1, 2026-12-30**. Producer: spbe-gate's failed-scan store; carrier: `agen-lokasi` on the PC SPBE; consumer: bpt
`bpt/wajah_gagal.py` in mode sumber. Transport and identity: `2026-11-14-kontrak-perangkat-v1.md`.
A change to anything below is a v2 (`versi: 2`), never an in-place edit; a new `alasan` or `petunjuk` code is not a change.

The photo may show anyone who stood at the gate, without their consent. So: no name, plate, crew id, visit id or
embedding is ever part of this contract, nobody logs a photo, its file name or a scan's id beside a person, and the cloud
deletes the row with its photo 30 days after `waktu`.

## 1. Request

`POST https://perangkat.<domain>/api/v1/spbe/face-failures` (`bpt.wajah_gagal.terima`), client certificate and
`Authorization: token <key>:<secret>` of a `Gate SPBE` account. Multipart, one scan per call:

| Part | Value |
|---|---|
| `id` | `[A-Za-z0-9_-]{8,100}`, the same on every resend, unique within the SPBE |
| `waktu` | ISO 8601 with a zone: when the scan failed |
| `scan` | `register`, `gate` or `test` |
| `alasan` | `[A-Z_]{1,30}`: why it failed |
| `petunjuk` | `[A-Z_]{1,30}`: the quality hint beside it; leave the part out when there is none |
| `sha256` | lower-case hex of the file's bytes |
| `berkas` | the file: WebP, at most 200 KB and 1920 px a side |

Known `alasan` and `petunjuk` codes: `NO_MATCH`, `NOT_LIVE`, `NO_FACE`, `TIMEOUT`, `TOO_SMALL`, `YAW`, `DARK`, `BRIGHT`,
`BLUR`, `MULTIPLE_FACES`, `NOT_SAME_FACE`, `FACE_TAKEN`. An unknown one is stored and shown as sent.

Its own call limit (30 a minute per account, site config `bpt_spbe_batas_wajah`) and daily budget (500 new rows per SPBE,
`bpt_spbe_wajah_harian`): nothing is shared with the other doors.

Errors of the whole call:

| Status | Meaning | The sender |
|---|---|---|
| 403 | refused (account, certificate, mode, configuration) | resends later |
| 404 | the door is missing (an older cloud or edge) | waits an hour |
| 413, 417 | this scan could not be taken | resends it later, the others go on |
| 429 | too many calls | resends later |
| any other status, any 5xx, or a body that is not section 2's answer | a proxy or a crash answered | resends later |

## 2. Answer

`{"versi": 1, "id": "<call id>", "hasil": "...", "alasan"?: "..."}`

| `hasil` | `alasan` | The sender |
|---|---|---|
| `ok` | stored | done |
| `sudah` | this `id` is already stored | done |
| `tolak` | permanent: `parameter`, `foto-besar`, `foto-sidik`, `foto-format`, `foto-piksel`, `kedaluwarsa` (older than 30 days) | stops sending it |
| `tunda` | temporary: `waktu-depan` (over 5 minutes ahead), `batas-harian`, `sibuk` | sends it again later |

## 3. The sender

- Sends in its own thread: a backlog of photos never holds up visits, events or the gate's other photos.
- Marks a scan as sent only after `ok`, `sudah` or `tolak` arrived. A lost answer means a resend, answered `sudah`.
- `batas-harian` ends the round; the rest waits.
- The gate keeps its own copies for 7 days whatever the cloud answered; a scan still unsent by then is lost.
