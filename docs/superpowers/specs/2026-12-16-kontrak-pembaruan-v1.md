# Site PC update contract v1: `lapor` addendum, `POST bpt.perangkat.unduh`, the release manifest

Status: **frozen v1, 2026-12-16** (PR 1 of `2026-12-16-pembaruan-pc-design.md`), **amended 2026-12-20 before any
implementation** (Abel: release branch `dev`, an adjustable update window in the `lapor` answer, the request's
`pembaruan.pemicu`, the download served by Frappe's `/protected` pattern; still v1, nobody spoke the old text). Additive to
`2026-11-14-kontrak-perangkat-v1.md` (transport, identity, envelope and the agent's batch rules stay there): old agents
send none of the new fields and read none of the new answer keys, so the device contract stays v1. Producers: spbe-gate
CI and Abel's offline signing (`tools/tanda.py`, manifest); bpt `bpt/perangkat.py` and `bpt/rilis.py` (cloud);
agen-lokasi `lapor.py` and `agen/perbarui.py` (PC). A change to anything below is a v2.

Conventions as in the device contract: field names and codes exact, ISO times with a zone, UTF-8 JSON.

---

## 1. Release manifest (`manifest.json`)

The exact bytes Abel signs. Producers write it once, compactly, keys sorted (`json.dumps(m, sort_keys=True,
separators=(",", ":"), ensure_ascii=False)` plus no trailing newline); consumers verify the signature over the bytes
**as received** and only then parse them. Nobody re-serialises a manifest.

```json
{"agen":"1.1.0","berkas":"setup-pc-spbe-1.4.0.tar.gz","cabang":"dev","commit":"4f0c…40 hex","db_head":"0013_dokumen_bentrok","dibuat":"2026-12-20T03:10:00Z","format":1,"jenis":"SPBE","produk":"spbe-gate","sha256":"…64 hex","ukuran":187654321,"versi":"1.4.0"}
```

| Field | Type | Rule |
|---|---|---|
| `format` | int | `1`. Anything else: refused `format`. |
| `produk` | string | `spbe-gate` (later `pc-bpt`). Must equal the target's `produk`. |
| `jenis` | string | the Perangkat Lokasi `jenis` it installs on: `SPBE` (later `BPT`). |
| `versi` | string | `X.Y.Z`, each part 0..999 (`perangkat.POLA_VERSI`); the git tag is `v` + `versi`. Compared as a tuple of ints. |
| `commit` | string | 40 lowercase hex, the tagged commit. |
| `cabang` | string | `dev` (`CABANG_RILIS` in bpt and agen-lokasi): spbe-gate tags its releases on `dev`; CI writes it only when the tag is an ancestor of `origin/dev`. Anything else: refused `cabang`. |
| `berkas` | string | the bundle's file name, `^[a-z0-9.-]{1,80}\.tar\.gz$`. |
| `sha256` | string | 64 lowercase hex of the bundle bytes. |
| `ukuran` | int | the bundle's size in bytes, 1..1,073,741,824 (1 GiB). |
| `db_head` | string or null | the alembic head of the release (`^[A-Za-z0-9_]{1,64}$`); the PC restores its dump on rollback only when it differs from the installed one. |
| `agen` | string | the agen-lokasi version inside the bundle, `X.Y.Z`. |
| `dibuat` | ISO | when CI built it. Informational. |

Unknown keys: refused `format` (a v2 needs a new `format`).

### 1.1 Signature (`manifest.json.sig`)

- Raw Ed25519 (RFC 8032, `cryptography`'s `Ed25519PrivateKey.sign`) over the manifest bytes: 64 bytes.
- The `.sig` file holds those 64 bytes in standard base64 (88 characters) plus one `\n`.
- Public keys are pinned in code, never fetched: a tuple of raw 32-byte keys in agen-lokasi and in `bpt/rilis.py`. A
  signature is valid when any pinned key verifies it, so a key rotates by shipping the new key in a release signed by
  the old one, then dropping the old one in a later release.
- The private key is Abel's, offline, on no server and not in CI.

### 1.2 Bundle

A gzip tar of one top folder `setup-pc-spbe-<versi>/`, the layout `deploy/pc-spbe/bundle.sh` makes today (spbe-gate
source, models, `agen-lokasi/`, `VERSI`, `SHA256SUMS`, `pasang.sh`). No absolute paths, no `..`, no links leaving the
folder, no devices: the PC extracts with `tarfile` `filter="data"` and refuses the bundle (`tar`) otherwise.

---

## 2. `POST bpt.perangkat.lapor`: additions

### 2.1 Request (both optional; old agents send neither)

```json
{"antrian": 0, "tertua": null, "versi_agen": "1.1.0", "karantina": 0,
 "versi_app": "1.3.0",
 "pembaruan": {"id": 7, "versi": "1.4.0", "hasil": "selesai", "langkah": "selesai", "waktu": "2026-12-21T02:41:09+07:00", "kode": "", "pemicu": "jadwal"}}
```

| Field | Type | Rule |
|---|---|---|
| `versi_app` | string or null | the installed release, `X.Y.Z`. Null when the PC runs a build that is not a release (installed before this contract: its `.versi` is a `git describe`). |
| `pembaruan` | object or null | the last update result the PC holds; null before its first. |
| `pembaruan.id` | int | 1..2,147,483,647: the order it answers (2.2). |
| `pembaruan.versi` | string | `X.Y.Z`, the release it was about. |
| `pembaruan.hasil` | string | `berjalan`, `selesai`, `dikembalikan`, `gagal`, `menunggu-lajur`, `ditolak` (2.3). |
| `pembaruan.langkah` | string | the step it reached: `verifikasi`, `unduh`, `siapkan`, `tunggu-lajur`, `cadangan`, `pasang`, `periksa`, `selesai`, `kembalikan`. |
| `pembaruan.waktu` | ISO | when the PC wrote that result. |
| `pembaruan.kode` | string | `^[a-z0-9-]{0,40}$`: the reason (3.2); empty for `selesai` and `berjalan`. |
| `pembaruan.pemicu` | string, optional | what started the run: `jadwal` (the window), `cloud` ("Update sekarang"), `tablet` (the DEVELOPER's "Cek pembaruan" on the spbe-gate tablet). Stored in the Riwayat Pembaruan PC line. |

The six keys `id`..`kode` are required inside `pembaruan`, `pemicu` is the only optional one. A present field that
breaks its rule (an unknown key inside `pembaruan` or an unknown `pemicu` included): 417 `Parameter tidak valid.`, as for
the other `lapor` fields, and nothing of that call is stored.

Stored: `versi_app` on the row every call that sends one (a call without it keeps the stored value). `pembaruan` only when its `id` equals the row's `pembaruan_id` (a result of
an older order is ignored, not refused): `pembaruan_hasil`, `_waktu`, `_pesan` (`langkah` and `kode`), and one
Riwayat Pembaruan PC line when `hasil` or `langkah` changed. Any `hasil` but `berjalan` ends a pending "Update
sekarang" (`pembaruan_sekarang` off).

### 2.2 Answer: `pembaruan`

```json
{"perpanjang": false, "waktu_server": "…",
 "pembaruan": {"id": 7, "produk": "spbe-gate", "versi": "1.4.0", "sha256": "…", "ukuran": 187654321,
               "manifest": "<base64 of the manifest bytes>", "tanda_tangan": "<base64 of the 64 bytes>",
               "sekarang": false, "otomatis": true, "jeda": false,
               "jendela": {"mulai": "02:00", "selesai": "04:45"}}}
```

- Present on every answer to a PC whose kind has releases (`SPBE` first; a PC BPT gets no `pembaruan` key at all).
  `null` when the PC has no effective target: its own `versi_tujuan`, else Setelan Rilis's default for its product,
  and that release exists, is `Siap` (an `Uji` release cannot be set as a target, a `Ditarik` one is never offered;
  a PC whose own target was withdrawn gets null, not the default) and is of the PC's product and `jenis`.
- `id`: the row's `pembaruan_id`, bumped on every order (a new target, "Update sekarang", the switch). The first order
  a PC sees is 1. The PC treats a
  new `id` as a new order: it lifts its own block on a rolled-back version (3.3) and, with `sekarang`, starts now.
- `sekarang`: "Update sekarang" is pending; the PC empties its lanes for it (agen-lokasi 1.6.0). `otomatis`: the row's `update_otomatis`. `jeda`: Setelan Rilis's global
  pause; while true the PC starts nothing (one already in PASANG or later finishes or rolls back).
- `jendela`: Setelan Rilis's update window, `HH:MM` 24 h in WIB (Asia/Jakarta), present whenever `pembaruan` is not
  null. At least 30 minutes, at most 23 h; `selesai` earlier than `mulai` crosses midnight (`23:00`-`03:00`). A
  scheduled run starts only inside it; "Update sekarang" and the tablet's "Cek pembaruan" ignore it. Missing or
  malformed (an older cloud): the PC uses `02:00`-`04:45`.
- `manifest` and `tanda_tangan` are the stored bytes, unchanged: the PC verifies them (3.1) and never trusts `versi`,
  `sha256` or `ukuran` outside the manifest (they are there for logs and the Bengkel page).
- A PC whose `versi_app` equals or exceeds the target gets the answer anyway and does nothing.

---

## 3. The PC's rules (agen-lokasi `agen/perbarui.py`)

### 3.1 Before downloading, and again before extracting

1. The signature verifies against a pinned key (1.1). Else `ditolak`, `tanda-tangan`.
2. The manifest parses and every field keeps its rule (1). Else `ditolak`, `format`; a `cabang` other than `dev`:
   `ditolak`, `cabang`.
3. `produk` is this PC's product and `jenis` its kind. Else `ditolak`, `produk`.
4. `versi` is greater than the installed one (a PC with `versi_app` null accepts any). Equal: nothing to do. Lower:
   `ditolak`, `turun` (no remote downgrade; only the PC's own rollback goes back).
5. Free disk on the install volume at least 3 × `ukuran` + the database size + 1 GiB. Else `ditolak`, `disk`.
6. After the download: the file's SHA-256 equals `sha256` and its size `ukuran`. Else the partial file is deleted and the
   run ends `ditolak`, `sha256` (the next run downloads again).

### 3.2 Result codes (`pembaruan.kode`)

| `hasil` | `kode` |
|---|---|
| `ditolak` | `tanda-tangan`, `format`, `cabang`, `produk`, `turun`, `disk`, `sha256`, `tar`, `unduh-<http>` (e.g. `unduh-409`), `unduh-putus` |
| `menunggu-lajur` | `lajur-sibuk` (no empty lane before the window's or "Update sekarang"'s end) |
| `dikembalikan` | `bangun` (the build stage failed: nothing was stopped), `migrasi`, `layanan`, `cek-<KODE>` (a `cek.sh --mesin` line OK before, failing after), `listrik` (rolled back after a power loss in PASANG or PERIKSA) |
| `gagal` | `kembali-<step>`: the rollback itself failed at that step; the lanes stay held until the hold's TTL |

### 3.3 Rolled-back versions

After `dikembalikan` the PC does not try that `versi` again under the same `id`; a new `id` (a new order from the cloud)
lifts the block.

---

## 4. `POST bpt.perangkat.unduh`

Device method on `perangkat.<domain>` (device contract 1.1; `perangkat_gerbang.METODE` holds fourteen with it (thirteen before 2026-12-21)). Client cert and token, roles `Gate SPBE` and
`PC BPT` (1.4 step 2), `perangkat.jaga()` first (1.4 step 3).

Request: `{"versi": "1.4.0"}` (1 MB body cap as every door). Optional header `Range: bytes=<start>-` to resume.

Checks, in order: `jaga()`; the rate limit, **10 calls per hour** per account (429); `versi` keeps `POLA_VERSI` (417
`Parameter tidak valid.`); it is this PC's effective target (2.2, so `Siap`), else 409 `Bukan versi tujuan.`;
the stored file exists, else 503 `Berkas rilis belum tersedia.`.

Answer: 200 with the whole bundle (`Content-Type: application/gzip`, `Content-Length`), or 206 with `Content-Range` for
a `Range` request. How (amended 2026-12-20; transparent to the PC): the cloud runs two nginx layers, the host's device
block and the frappe_docker frontend container, and only the frontend sees the site's files. So the app uses Frappe's
own private-file pattern (`send_private_file`): when the request carries `X-Use-X-Accel-Redirect` (the frontend sets it
on every proxied request) the answer is empty with `X-Accel-Redirect: /protected/private/rilis/<sha256>.tar.gz`, which
the frontend's existing `location ~ ^/protected/(.*) { internal; ... }` serves from the site folder, Range included;
without it (a bench) werkzeug streams the file itself, Range included. The host's device block forwards the answer
unbuffered (`proxy_buffering off` on this one location). There is no `/_rilis/` alias location. Frappe passes a
whitelisted method's werkzeug `Response` through unchanged (`frappe/handler.py`, `handle`).

The bundle is not secret (anyone with the source can build it); the door only stops a PC from fetching another
product's or kind's release and keeps every download behind layer 0, the certificate and `jaga()`.

The device host is DNS only (not proxied by Cloudflare, mTLS ends at our nginx), so no proxy size limit applies.

Errors as the device contract: 403 `Ditolak. ID <id>`, 409, 417, 429, 503. The agent maps any non-2xx to `ditolak`,
`unduh-<http>` and keeps its partial file for the next run, except after a 409 (the target moved: it deletes it).

---

## 5. Device contract tables this adds to

- 1.1 Paths: `/api/v1/devices/releases/download` (`bpt.perangkat.unduh`), client cert yes, token yes, PC SPBE and PC BPT; the answer can be up to
  1 GiB (the request body stays 1 MB).
- 1.4 step 2: both roles may also call `perangkat.unduh`.
- 1.6 Rate limits: `perangkat.unduh` per account, 10 calls per hour, 429.
