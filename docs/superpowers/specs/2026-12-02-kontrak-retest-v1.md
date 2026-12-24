# Retest data contract v1: `POST bpt.retest.kirim` and `POST bpt.kamera.unggah`

Status: **frozen v1, 2026-12-02** (task C1 of `docs/superpowers/plans/2026-12-01-jalur-retest.md`; design
`docs/superpowers/specs/2026-11-28-jalur-retest.md` revision 2, sections 4.3, 4.4, 6, 8, 9). Producer and carrier:
`agen-lokasi` on the PC BPT (kind BPT, role `PC BPT`); consumer: bpt `bpt/retest.py` (`kirim`) and `bpt/kamera.py`
(`unggah`) in mode sumber. Transport, identity, batch-level HTTP answers and the agent's behaviour:
`2026-11-14-kontrak-perangkat-v1.md` (sections 1, 7.2, 8). The batch pattern is `2026-11-14-kontrak-spbe-v1.md`'s.

A change to anything below is a v2 (`versi: 2`), never an in-place edit. Additive server-side behaviour that changes no
wire shape (for example the second reader for doubtful camera reads, below) stays v1.

---

## 1. Request: `bpt.retest.kirim`

`POST https://perangkat.<domain>/api/v1/bpt/retests` (`bpt.retest.kirim`), client cert + `Authorization: token <key>:<secret>` of
a `PC BPT` account whose Perangkat Lokasi row is `Aktif`, `jenis` `BPT` (device contract 1.4).

```json
{"versi": 1, "retest": [{"id_mesin": "0193a1b2-...", "waktu_baca": "2026-12-02T09:12:30+07:00", ...}]}
```

- `versi`: integer `1` or the string `"1"` (never a bool).
- `retest`: 1..200 items (`retest.BATAS_RETEST`); whole body at most 1 MB (`retest.BODY_MAKS`; nginx 413 above, the
  app 417).
- Otherwise: 417 `Parameter tidak valid. ID <id>`, nothing looked at.
- The BPT is the PC's (`perangkat.jaga("BPT")`'s Plant Floor), never the payload's: `plant_floor` and `bpt` in an item
  are ignored (`retest.DIABAIKAN`).

### 1.1 Item (one finished retest, flat)

R = required (present, not null), O = optional (absent or null).

| Key | Type | R/O | Rule |
|---|---|---|---|
| `id_mesin` | string | R | a **lowercase UUIDv7** the PC makes when it opens the cylinder's session: `^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$` (anything else `id_mesin-rentang`). Stored as `<account e-mail>:<id_mesin>` |
| `waktu_baca` | ISO | R | with a zone; older than 30 days `waktu_baca-rentang` (permanent); more than 5 minutes ahead of the cloud `waktu-depan` (temporary) |
| `kelas` | string | R | `R1`..`R4`; `R4` only when the BPT's Alokasi Tabung has `annealing` (`kelas-annealing`) |
| `kode` | string | R | the cylinder's code (its Tabung LPG name), `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` |
| `kode_pabrikan` | text | R | |
| `no_seri` | text | R | |
| `tahun_pembuatan` | int | O | 1970..this year |
| `berat_tertulis` | number | O | 4..6 kg |
| `gas_dibuang` | number | O | 0..3 kg |
| `bocor_awal` | 0/1 or bool | O | |
| `valve_diganti` | 0/1 or bool | O | |
| `p1` | int | O | 1..100; `p1`/`p2` both or neither, neither only for `R2` or `bocor_awal` 1 (`p1-wajib`, `p2-wajib`) |
| `p2` | int | O | 0..100, at most `p1` (`p2-rentang`) |
| `tebal_plat` | number | O | 0..5 mm |
| `berat_aktual` | number | O | 3..7 kg |
| `tebal_cat` | int | O | 0..500 µm |
| `torsi_valve` | number | O | 0..30 Nm |
| `kode_stempel` | text | O | |
| `stempel_terbaca` | 0/1 or bool | O | |
| `kamera_status` | string | O | `OK` or `NG`: the first station camera's verdict |
| `kamera_no_seri` | text | O | the NRP the first camera read (shown as "No. Seri (Kamera)"; never the identity) |
| `kamera_produksi` | text | O | the production date the first camera read |
| `kamera_yakin` | number | O | 0..100, nexio's confidence (internal: never shown, never replicated) |
| `kamera_cocok` | 0/1 or bool | O | the last camera matched this session (spec section 5); 0 marks the retest for review. Stored as sent; absent: the cloud derives it from `kamera_no_seri` against the cylinder's registered serial, as before |
| `jejak` | list | O | 0..N rows, N = the BPT's station count (its layout, section 5), see 1.2 |
| `foto` | list | O | 0..4 photos the PC will upload, see 1.3 |

"text" = a string of at most 140 characters, none of `` < > " ' & ` ``, no control characters (U+0000..U+001F,
U+007F..U+009F, U+2028, U+2029), valid UTF-8 (no lone surrogate): else `<field>-rentang`. Exact JSON types: a bool
is not a number (except where "0/1 or bool"), `"35"` and `35.0` are not an int, NaN and infinities are refused.

Derived by the cloud, never sent (`field-turunan`): `status`, `alasan_afkir`, `jumlah_plat`, `berat_akhir`,
`jalur_pas`, `persen_pengembangan`, `tanggal`, `retest_ke`, `source`. Any other key: `field-asing`.

### 1.2 `jejak[]`, one row per station the cylinder passed

| Key | Type | R/O | Rule |
|---|---|---|---|
| `langkah` | int | R | the station's number in the BPT's own layout, 1..N, unique per retest |
| `waktu` | string | O | `HH:MM:SS` |
| `hasil` | text | O | |
| `status` | string | O | `Lulus` or `Gagal` |
| `bukti` | string | O | `IMG-<1..80 of [A-Za-z0-9-]>.jpg` |
| `asal` | string | **R on this door** | who gave the station's values: `mesin`, `kamera` or `operator` (a value typed on the tablet). `asal-wajib`, `asal-tipe`, `asal-rentang` |
| `alasan_manual` | string | O | only with `asal` `operator`: `mesin-rusak`, `tanpa-keluaran` or `perawatan` (`retest.ALASAN_MANUAL`). **Required** when `asal` is `operator` on a station whose Workstation Type is `Otomatis` (`alasan_manual-wajib`, spec section 6 layer 3); sent with another `asal` or outside the list `alasan_manual-rentang` |

`stasiun` and `sumber` are derived from the BPT's Workstation and layout (`field-turunan`). Other keys `field-asing`.
Which stations are `Otomatis`: the BPT's Workstation Type per station (`lapor`'s `tata`, section 5), else the
layout's.

### 1.3 `foto[]`, the photos announced

Each `{"stasiun": <int>, "sha256": "<64 lowercase hex>"}`, exactly those two keys; `stasiun` 1..N, each at most once;
each `sha256` at most once (the same bytes for two stations is `foto-rentang`); at most 4 entries (`retest.FOTO_PER_RETEST`; two cameras today, first and last station). Anything else `foto-tipe`
(not a list, or an entry not an object) or `foto-rentang`. `sha256` is the SHA-256 of the exact WebP bytes the PC
will post to `bpt.kamera.unggah` (section 6). Stored on the retest (`Retest Tabung.foto_sidik`, not replicated).

---

## 2. Processing (bpt `retest.kirim`)

1. `perangkat._kosongkan_form()`, then everything inside `perangkat._tanpa_galat` (an unexpected error is a 417,
   never a 5xx).
2. `retest._jaga()`: the caller's own Has Role rows exactly `{PC BPT}` (else `retest:bukan-pc`); the per-account
   limit (`bpt_retest_batas_panggil`, section 4); mode exactly `sumber` (`retest:mode`: no tunggal path); the device
   check `perangkat.jaga("BPT")` (gate secret, Aktif row, certificate, the BPT not deactivated); a BPT Plant Floor on
   the row (`retest:bpt`); a sane daily cap (`retest:harian-config`). Each refusal is 403 `Ditolak. ID <id>` (429 for
   the call limit), the reason only in `bpt.replikasi.log`.
3. The envelope (section 1), else 417.
4. A commit, then the BPT's named lock (`retest.nama_kunci`, 5 s); busy: **503**
   `{"versi": 1, "id": ..., "kode": "sibuk", "hasil": []}`, nothing written.
5. Items **in request order**. Each through `retest.periksa_retest(item, BPT, pintu=True)` (writes nothing), then
   `retest._simpan` under the key `<user>:<id_mesin>`: stored key `sudah` (never an update: a retest is insert-only),
   else inserted through the Retest Tabung controller in its own savepoint and **committed per retest**. The first
   item answered with a **temporary** code makes every later item of the batch `tolak` `tunda`, not looked at. A
   permanent refusal does not stop the batch. The same `id_mesin` twice in one batch: the second `id_mesin-ganda`.
6. Daily cap per BPT (`retest.batas_harian()`, site config `bpt_retest_batas_harian`, default 4000): keyed retests
   inserted today and per claimed day; past it `batas-harian` (temporary) before any write. `sudah` never counts.
7. An existing cylinder is this BPT's only when its last BPT is this one or it is `Beredar` (else `tabung-bpt-lain`).
8. One audit line per batch in `logs/bpt.retest.log` (`hasil`, `id`, `user`, `plant_floor`, `baru`, `sudah`,
   `tolak`, `tabung_baru`, `ms`; never a payload).

v1 stores the camera fields as sent. The second reader for a doubtful read (`baca_manual.ragu`, `.claude/rules/kamera.md`)
needs the photo, which arrives later through `unggah`: since 2026-12-03 the first station's photo holds a doubtful read
when it arrives (camera fields blank until it is settled), server-side only, no wire change.

## 3. Answer (200)

```json
{"message": {"versi": 1, "id": "a1b2c3d4e5f60718", "hasil": [
  {"id_mesin": "0193a1b2-7c11-7a2b-9d1e-3f5a6b7c8d90", "hasil": "baru", "nama": "RTB-0001234"},
  {"id_mesin": "0193a1b2-7c12-7c4d-8e2f-4a6b7c8d9e01", "hasil": "sudah", "nama": "RTB-0001200"},
  {"id_mesin": "0193a1b2-7c13-7e6f-9f3a-5b7c8d9e0f12", "hasil": "tolak", "alasan": "alasan_manual-wajib"}
]}}
```

One entry per item in the request's order; `id_mesin` echoed only when it had the right shape, else null; `nama`
with `baru` and `sudah`; `alasan` only with `tolak`. `id` is 16 lowercase hex, the audit line's id.

## 4. Limits

| What | Limit | Over it |
|---|---|---|
| `retest.kirim` per account | 60 calls per 60 s (`bpt_retest_batas_panggil`) | 429 |
| `kamera.unggah` per account | 120 calls per 60 s (`bpt_kamera_batas_unggah`) | 429 |
| retests per BPT per day | 4000 (`bpt_retest_batas_harian`) | `batas-harian` |
| photos stored per BPT per day | 8000 (`bpt_kamera_foto_harian`) | `batas-harian` (unggah) |

A config value that is not a positive int (or its digits) refuses every call (403, `retest:batas-config`,
`retest:harian-config`, `kamera:batas-config`, `kamera:harian-config`).

## 5. The BPT's layout: `lapor`'s `tata` (plan A5)

`bpt.perangkat.lapor`'s answer to a PC BPT also carries `tata`, the BPT's stations as its Workstations say, ordered by
number (the first Workstation by name when two share one); a PC SPBE gets none:

```json
{"message": {"perpanjang": false, "waktu_server": "2026-12-02T09:00:01.250+07:00",
  "tata": [{"stasiun": 1, "nama": "SMD-01", "kunci": "evak", "jenis": "Otomatis"}, ...]}}
```

`kunci` is the station's role key (`Workstation.bpt_kunci`, the twin's and `rbs.TANPA`'s), `jenis` its Workstation
Type (`Otomatis`, `Manual`, or null). A trail's `langkah` is `stasiun`. Additive to device contract section 4: an
agent that ignores the key keeps working.

## 6. Request: `bpt.kamera.unggah` (one photo)

`POST https://perangkat.<domain>/api/v1/bpt/retest-photos` (`bpt.kamera.unggah`), same identity as section 1, `multipart/form-data`:
form fields `id_mesin` (the retest's, as sent in `kirim`) and `stasiun` (1-2 digits), and **exactly one** file part
named `berkas`, no other file part. Body at most 12 MB (nginx's location `client_max_body_size 12m`; the app checks
`kamera.UNGGAH_BADAN_MAKS`), the photo at most 10 MB (`kamera.UNGGAH_FOTO_MAKS`). Sent after the retest was answered
`baru` or `sudah`, one photo per request.

The photo: **WebP lossless in the simple format** (`RIFF....WEBPVP8L`, Pillow `save(..., "WEBP", lossless=True)` of an
image without EXIF or ICC), at most 40 Mpx (judged from the VP8L header before decoding). The cloud never re-encodes
it: the stored bytes are the sent bytes.

Guards as `kirim` (`_jaga_unggah`: `kamera:bukan-pc`, the call limit, `kamera:mode`, `perangkat.jaga("BPT")`,
`kamera:bpt`, `kamera:harian-config`). A wrong shape (no or another file part, two parts, a bad `id_mesin` or `stasiun`): 417 `Parameter tidak
valid. ID <id>`.

Answer (200): `{"message": {"versi": 1, "id": "<16 hex>", "hasil": "baru"|"sudah"|"tolak", "alasan": "..."}}`.

| `hasil` / `alasan` | Kind | When |
|---|---|---|
| `baru` | done | stored as a private File attached to the retest (`foto-<RTB>-stNN-<12 hex>.webp`) |
| `sudah` | done | that retest already holds a photo of that station (idempotent per retest and station) |
| `retest-tidak-ada` | **temporary** | no retest of this PC's account with that `id_mesin` at its BPT (not arrived yet) |
| `batas-harian` | **temporary** | the BPT's photo budget for today is spent (`bpt_kamera_foto_harian`) |
| `foto-tidak-ada` | permanent | the retest announced no photo for that station |
| `foto-sidik` | permanent | the file's SHA-256 is not the announced one |
| `foto-format` | permanent | not a decodable simple-format lossless WebP, or above 40 Mpx |
| `foto-besar` | permanent | above 10 MB |

The photo is read like its retest: Frappe serves it only to who reads the retest, and `kamera.kondisi_file` keeps it
out of other BPTs' File lists. Photos are not replicated to the on-prem copy (plan C4, `docs/questions.md` P).

## 7. Refusal codes (`alasan` of `kirim`)

**Temporary** (keep the item, retry with backoff; `retest.SEMENTARA_PINTU`): `batas-harian`, `bentrok`,
`waktu-depan` (also raises the agent's `jam-salah`), `tunda`.

**Permanent** (karantina + alarm):

- envelope per item: `retest-tipe` (not an object), `field-turunan`, `field-asing`, `id_mesin-ganda`
- `id_mesin-wajib`, `id_mesin-tipe`, `id_mesin-rentang` (not a lowercase UUIDv7, or `<user>:<id_mesin>` over 140),
  `id_mesin-bentrok` (a stored key differing only in case)
- `waktu_baca-wajib`, `waktu_baca-tipe`, `waktu_baca-rentang`
- `kelas-wajib`, `kelas-tipe`, `kelas-rentang`, `kelas-annealing`
- `<f>-wajib` for `kode`, `kode_pabrikan`, `no_seri`; `<f>-tipe`, `<f>-rentang` for every key of 1.1; `p1-wajib`,
  `p2-wajib`, `p2-rentang`
- `jejak-tipe`, `jejak-rentang`, `langkah-tipe`, `langkah-rentang` (also missing or repeated), `waktu-tipe`,
  `waktu-rentang`, `hasil-tipe`, `hasil-rentang`, `status-tipe`, `status-rentang`, `bukti-tipe`, `bukti-rentang`,
  `asal-wajib`, `asal-tipe`, `asal-rentang`, `alasan_manual-wajib`, `alasan_manual-tipe`, `alasan_manual-rentang`
- `foto-tipe`, `foto-rentang`
- `tabung-bpt-lain`, `validasi` (any other Frappe validation)

Batch-level HTTP answers and the agent's handling: device contract 7.2 (403/429 `Ditolak. ID`, 417 `Parameter tidak
valid. ID` or `Gagal memproses. ID`, 503 `sibuk`).

---

## 8. Replication

`Jejak Proses Tabung.asal` and `alasan_manual` are `field` in `replikasi/skema.py` (sent to the on-prem copy; the row
hash changes, so cloud and copy upgrade together, cloud first). `Retest Tabung.foto_sidik` is `tidak`. The camera
fields replicate as before (`kamera_yakin` and `foto_kamera` never).

## 9. JSON Schema (draft 2020-12)

The agent may validate before sending; the cloud is the authority (it also checks what a schema cannot: the BPT's
station count, which stations are Otomatis, `p1`/`p2` together, `waktu_baca`'s window, real lone surrogates,
uniqueness inside a batch).

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://perta-pas.invalid/schema/retest-kirim-v1.json",
  "title": "bpt.retest.kirim v1",
  "type": "object",
  "additionalProperties": false,
  "required": ["versi", "retest"],
  "properties": {
    "versi": {"anyOf": [{"const": 1}, {"const": "1"}]},
    "retest": {"type": "array", "minItems": 1, "maxItems": 200, "items": {"$ref": "#/$defs/retest"}}
  },
  "$defs": {
    "uuid7": {"type": "string", "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"},
    "waktu": {"type": "string", "maxLength": 40, "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?(Z|[+-][0-9]{2}:[0-9]{2})$"},
    "teks": {"type": "string", "maxLength": 140, "pattern": "^[^<>\"'&`\\u0000-\\u001f\\u007f-\\u009f\\u2028\\u2029]*$"},
    "teks_n": {"anyOf": [{"$ref": "#/$defs/teks"}, {"type": "null"}]},
    "cek_n": {"anyOf": [{"type": "boolean"}, {"enum": [0, 1]}, {"type": "null"}]},
    "angka_n": {"anyOf": [{"type": "number"}, {"type": "null"}]},
    "bulat_n": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
    "jejak": {
      "type": "object",
      "additionalProperties": false,
      "required": ["langkah", "asal"],
      "properties": {
        "langkah": {"type": "integer", "minimum": 1, "maximum": 22},
        "waktu": {"anyOf": [{"type": "string", "pattern": "^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$"}, {"type": "null"}]},
        "hasil": {"$ref": "#/$defs/teks_n"},
        "status": {"enum": ["Lulus", "Gagal", null]},
        "bukti": {"anyOf": [{"type": "string", "pattern": "^IMG-[A-Za-z0-9-]{1,80}\\.jpg$"}, {"type": "null"}]},
        "asal": {"enum": ["mesin", "kamera", "operator"]},
        "alasan_manual": {"enum": ["mesin-rusak", "tanpa-keluaran", "perawatan", null]}
      },
      "if": {"properties": {"asal": {"not": {"const": "operator"}}}},
      "then": {"properties": {"alasan_manual": {"const": null}}}
    },
    "foto": {
      "type": "object",
      "additionalProperties": false,
      "required": ["stasiun", "sha256"],
      "properties": {
        "stasiun": {"type": "integer", "minimum": 1, "maximum": 22},
        "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}
      }
    },
    "retest": {
      "type": "object",
      "additionalProperties": false,
      "required": ["id_mesin", "waktu_baca", "kelas", "kode", "kode_pabrikan", "no_seri"],
      "properties": {
        "id_mesin": {"$ref": "#/$defs/uuid7"},
        "waktu_baca": {"$ref": "#/$defs/waktu"},
        "kelas": {"enum": ["R1", "R2", "R3", "R4"]},
        "kode": {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"},
        "kode_pabrikan": {"allOf": [{"$ref": "#/$defs/teks"}, {"minLength": 1}]},
        "no_seri": {"allOf": [{"$ref": "#/$defs/teks"}, {"minLength": 1}]},
        "tahun_pembuatan": {"anyOf": [{"type": "integer", "minimum": 1970}, {"type": "null"}]},
        "berat_tertulis": {"anyOf": [{"type": "number", "minimum": 4, "maximum": 6}, {"type": "null"}]},
        "gas_dibuang": {"anyOf": [{"type": "number", "minimum": 0, "maximum": 3}, {"type": "null"}]},
        "bocor_awal": {"$ref": "#/$defs/cek_n"},
        "valve_diganti": {"$ref": "#/$defs/cek_n"},
        "p1": {"anyOf": [{"type": "integer", "minimum": 1, "maximum": 100}, {"type": "null"}]},
        "p2": {"anyOf": [{"type": "integer", "minimum": 0, "maximum": 100}, {"type": "null"}]},
        "tebal_plat": {"anyOf": [{"type": "number", "minimum": 0, "maximum": 5}, {"type": "null"}]},
        "berat_aktual": {"anyOf": [{"type": "number", "minimum": 3, "maximum": 7}, {"type": "null"}]},
        "tebal_cat": {"anyOf": [{"type": "integer", "minimum": 0, "maximum": 500}, {"type": "null"}]},
        "torsi_valve": {"anyOf": [{"type": "number", "minimum": 0, "maximum": 30}, {"type": "null"}]},
        "kode_stempel": {"$ref": "#/$defs/teks_n"},
        "stempel_terbaca": {"$ref": "#/$defs/cek_n"},
        "kamera_status": {"enum": ["OK", "NG", null]},
        "kamera_no_seri": {"$ref": "#/$defs/teks_n"},
        "kamera_produksi": {"$ref": "#/$defs/teks_n"},
        "kamera_yakin": {"anyOf": [{"type": "number", "minimum": 0, "maximum": 100}, {"type": "null"}]},
        "kamera_cocok": {"$ref": "#/$defs/cek_n"},
        "jejak": {"anyOf": [{"type": "array", "maxItems": 22, "items": {"$ref": "#/$defs/jejak"}}, {"type": "null"}]},
        "foto": {"anyOf": [{"type": "array", "maxItems": 4, "items": {"$ref": "#/$defs/foto"}}, {"type": "null"}]},
        "plant_floor": {},
        "bpt": {}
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
            "type": "object", "additionalProperties": false, "required": ["id_mesin", "hasil"],
            "properties": {
              "id_mesin": {"anyOf": [{"$ref": "#/$defs/uuid7"}, {"type": "null"}]},
              "hasil": {"enum": ["baru", "sudah", "tolak"]},
              "nama": {"type": "string"},
              "alasan": {"type": "string", "pattern": "^[a-z0-9_-]{1,40}$"}
            }
          }
        }
      }
    },
    "jawaban_unggah": {
      "type": "object",
      "additionalProperties": false,
      "required": ["versi", "id", "hasil"],
      "properties": {
        "versi": {"const": 1},
        "id": {"type": "string", "pattern": "^[0-9a-f]{16}$"},
        "hasil": {"enum": ["baru", "sudah", "tolak"]},
        "alasan": {"enum": ["retest-tidak-ada", "batas-harian", "foto-tidak-ada", "foto-sidik", "foto-format", "foto-besar"]}
      }
    }
  }
}
```

`langkah` and `stasiun` are capped at 22 (the longest layout, `retest.JEJAK_MAKS`); the cloud caps them at the BPT's
own station count. `jawaban` is `kirim`'s `message`, `jawaban_unggah` `unggah`'s.

## 10. Example batch

```json
{"versi": 1, "retest": [{
  "id_mesin": "0193a1b2-7c11-7a2b-9d1e-3f5a6b7c8d90", "waktu_baca": "2026-12-02T09:12:30+07:00", "kelas": "R3",
  "kode": "SMD-NRP-106002170315", "kode_pabrikan": "DLC", "no_seri": "106-002-170315", "tahun_pembuatan": 2017,
  "berat_tertulis": 5.0, "gas_dibuang": 0.2, "bocor_awal": 0, "valve_diganti": false, "p1": 35, "p2": 2,
  "tebal_plat": 2.1, "berat_aktual": 4.88, "tebal_cat": 60, "torsi_valve": 11, "kode_stempel": "1031-SMD",
  "stempel_terbaca": 1, "kamera_status": "OK", "kamera_no_seri": "106-002-170315",
  "kamera_produksi": "PROD 10-2017", "kamera_yakin": 97.9, "kamera_cocok": 1,
  "jejak": [
    {"langkah": 1, "waktu": "09:01:10", "hasil": "ok", "status": "Lulus", "asal": "mesin"},
    {"langkah": 2, "waktu": "09:02:40", "hasil": "ok", "status": "Lulus", "asal": "operator",
     "alasan_manual": "mesin-rusak"}
  ],
  "foto": [{"stasiun": 1, "sha256": "9f2c...64 hex"}, {"stasiun": 18, "sha256": "4b1a...64 hex"}]
}]}
```

Deploy order: the cloud first (an older cloud answers `field-asing` for `asal`, `foto` and the camera keys, and 404
for both paths), then the agent.
