# Device API contract v1: site PCs to the bpt cloud (`perangkat.<domain>`)

Status: **frozen v1, 2026-11-14.** Three tracks code against it in parallel: bpt cloud (Frappe), `agen-lokasi`
(Python), spbe-gate. A change to anything below is a v2: new `versi`, both sides updated, never an in-place edit.
Plan: `docs/superpowers/plans/2026-11-14-integrasi-lokasi-cloud.md` (Global Constraints, Tasks 1.2, 2.2, 2.3, 3.2,
5.1). SPBE payloads: `2026-11-14-kontrak-spbe-v1.md` (same folder). Rules: `.claude/rules/replikasi.md` (Site PCs;
PC accounts and the retest core).

**Changed 2026-11-17 (product decision: BPT takes no retest data from bengkel machines).** `jenis` "Mesin" became
"BPT" (the PC BPT: the station camera software, nexio-pro-vision, plus agen-lokasi), role `Mesin BPT` became `PC BPT`,
and the retest door `bpt.mesin.kirim` was removed: sections 5 and 9 are history. The host is `perangkat.<domain>`
(was `mesin.<domain>`), the header `X-BPT-Gerbang-Perangkat` (was `X-BPT-Gerbang-Mesin`), site config
`bpt_perangkat_gerbang` (was `bpt_mesin_gerbang`), the token gate `auth._saring_pc`; on the cloud the gate secret is
always required for a PC token.

**Added 2026-12-02 (jalur retest, Abel 2026-12-01; additive, still v1).** Two device methods for a PC BPT:
`bpt.retest.kirim` (finished retests) and `bpt.kamera.unggah` (one photo, multipart, body up to 12 MB), contract
`2026-12-02-kontrak-retest-v1.md`; role `PC BPT` may call them (1.4 step 2); `lapor`'s answer to a PC BPT also
carries `tata`, its BPT's stations (that contract's section 5).

**Added 2026-12-16 (site PC updates from the cloud; additive, still v1).** `lapor` takes two optional fields
(`versi_app`, `pembaruan`) and answers a `pembaruan` key; a ninth device method `bpt.perangkat.unduh` serves the PC's
target release bundle. Contract `2026-12-16-kontrak-pembaruan-v1.md` (with the signed manifest's format); both roles may
call `unduh` (1.4 step 2).

Binding decisions: one PC SPBE and one PC BPT per site, each straight to the cloud (mode sumber), no spbe-gate
central. PCs are activated at our office. (Until 2026-11-17: cylinder identity by QR sticker and station machines
posting to the PC over the LAN, section 9.)

Conventions: field names and codes are exact; UI and error messages are Indonesian, verbatim. "ISO" means ISO 8601
with a zone (`2026-11-14T09:12:30+07:00` or `...Z`); a naive time is refused. All bodies are UTF-8 JSON.

---

## 1. Host, transport, identity

### 1.1 Paths

Host `perangkat.<domain>`, HTTPS only (server certificate from a public CA), POST only (reads too: the methods take a JSON body), `Content-Type:
application/json`, body at most **1 MB** (nginx answers 413 above it; the app checks again).

| Path | Method | Client cert | Token | Who |
|---|---|---|---|---|
| `/api/v1/devices/activations` | `bpt.perangkat.aktivasi` | no | no (Guest) | an unactivated PC |
| `/api/v1/devices/certificates` | `bpt.perangkat.perpanjang` | yes | yes | PC SPBE, PC BPT |
| `/api/v1/devices/heartbeats` | `bpt.perangkat.lapor` | yes | yes | PC SPBE, PC BPT (role `PC BPT`) |
| `/api/v1/spbe/events` | `bpt.spbe.kirim` | yes | yes | PC SPBE (role `Gate SPBE`) |
| `/api/v1/spbe/documents/sync` | `bpt.spbe.tarik_dokumen` | yes | yes | PC SPBE (2026-12-16; `kontrak-spbe-v1.md` 4.8a) |
| `/api/v1/spbe/documents/lookup` | `bpt.spbe.cek_dokumen` | yes | yes | PC SPBE (2026-12-16; `kontrak-spbe-v1.md` 4.8a) |
| `/api/v1/spbe/master-data/sync` | `bpt.spbe.tarik_master` | yes | yes | PC SPBE (v0.0.102; `kontrak-spbe-v1.md`) |
| `/api/v1/spbe/master-data/lookup` | `bpt.spbe.cari` | yes | yes | PC SPBE (v0.0.102; `kontrak-spbe-v1.md`) |
| `/api/v1/spbe/rfid-tags` | `bpt.spbe.daftar_tag` | yes | yes | PC SPBE (v0.0.102; `kontrak-spbe-v1.md`) |
| `/api/v1/spbe/goods-issues` | `bpt.spbe.gi` | yes | yes | PC SPBE (v0.0.102; `kontrak-spbe-v1.md`) |
| `/api/v1/spbe/visit-photos` | `bpt.spbe.unggah_foto` | yes | yes | PC SPBE (2026-12-21; multipart, one gate CCTV WebP of at most 200 KB; `kontrak-spbe-v1.md` 12) |
| `/api/v1/bpt/retests` | `bpt.retest.kirim` | yes | yes | PC BPT (2026-12-02) |
| `/api/v1/bpt/retest-photos` | `bpt.kamera.unggah` | yes | yes | PC BPT (2026-12-02; multipart, 12 MB) |
| `/api/v1/devices/releases/download` | `bpt.perangkat.unduh` | yes | yes | PC SPBE (v0.0.116; a release bundle up to 1 GiB with Range, `kontrak-pembaruan-v1.md`; a PC BPT is allowed by role but answered 409: no PC BPT product yet) |

The paths are the public names since 2026-12-24 (v0.0.138), pinned in `deploy/nginx/render.py` `JALUR_V1`. The old
`/api/method/<method>` of each still answers, for a PC whose agen-lokasi is older than 1.6.0, and nginx proxies both to that
same fixed upstream path, so the app and its layer 0 only ever see `/api/method/<method>`. agen-lokasi asks the new path first
and the old one on a 404 that is not JSON (a cloud not updated yet). Remove the old ones once every PC runs 1.6.0.

Any other path or method on this host (the removed `bpt.mesin.kirim` included): nginx 404. No `cmd` or `sid` (query,
form, JSON or cookie) on any of the fourteen (`perangkat_gerbang.METODE`; thirteen before 2026-12-21, twelve before v0.0.116, nine before v0.0.102, six before 2026-12-16,
four before 2026-12-02);
layer 0 (`perangkat_gerbang.saring`) refuses it.

### 1.2 Client certificate (mTLS)

- nginx: `ssl_verify_client optional`, `ssl_client_certificate` = the offline **root** only, `ssl_verify_depth 2`.
  For every path but aktivasi nginx answers 403 unless `$ssl_client_verify = SUCCESS`.
- The PC presents leaf + intermediate (the `sertifikat` and `rantai` it received, concatenated in that order).
- Leaf: 90 days, CN = the Perangkat Lokasi row name (`nama`), `extendedKeyUsage clientAuth`, `keyUsage
  digitalSignature` (critical), `basicConstraints CA:FALSE` (critical), SKI and AKI (Python 3.13+ refuses a chain
  without AKI), `notBefore` = issue time minus 5 minutes. Key: EC P-256 (agent default) or RSA 3072/4096.
- **Sidik** = lowercase hex SHA-256 of the leaf's DER (64 characters), computed by the app with
  `bpt.perangkat_gerbang.sidik()` from `X-BPT-Sertifikat` (1.3).
- CA: offline root, 10 years, `pathlen:1`; device intermediate (`bpt_ca_perangkat`, the only CA key on the cloud),
  2 years, `pathlen:0`, signs every leaf.
- Revoking one PC is by its sidik in the app (`perangkat.cabut`: status `Dicabut`, so step 3 of 1.4 refuses its
  still-valid leaf at once). There is no per-PC CRL; a CRL only revokes a whole intermediate.

### 1.3 Headers nginx sets (always overwritten, never taken from the client)

| Header | Value | On |
|---|---|---|
| `X-BPT-Gerbang-Perangkat` | the gate secret (site config `bpt_perangkat_gerbang`, 32+ characters) | all fourteen |
| `X-BPT-Sertifikat` | `$ssl_client_escaped_cert` (URL-escaped PEM of the leaf; empty when there is no cert) | all fourteen (empty on aktivasi) |
| `X-BPT-IP` | `$remote_addr` | all fourteen |

**There is no `X-BPT-Sidik` header** (binding, Phase 1 plan): nginx's `$ssl_client_fingerprint` is SHA-1, so nginx
forwards the PEM and the app computes the SHA-256 sidik itself (`bpt.perangkat_gerbang.sidik()`), as the P4
replication gate does (`deploy/nginx/render.py`).

### 1.4 App rule per request (every path but aktivasi)

In order; any failure answers **403 `Ditolak. ID <16 hex>`** (`frappe.PermissionError`), the reason only in the audit
log, throttled like `replikasi.tolak_terbatas`:

1. Layer 0 (`perangkat_gerbang.saring`, `before_request`): exactly one of the fourteen paths, with its method (POST), `X-BPT-Gerbang-Perangkat`
   equal to site config `bpt_perangkat_gerbang` (`hmac.compare_digest`), no `cmd`/`sid`, no session,
   `blokir.panggilan()` equal to the path's method, and a non-empty `X-BPT-Sertifikat` on every path but aktivasi. Audit
   codes `tolak:0m:<alasan>`.
2. Token gate (`auth.saring_token`, `_saring_pc`): `Authorization: token <api_key>:<api_secret>` of the
   caller itself; role `PC BPT` may call `retest.kirim`, `kamera.unggah`, `perangkat.lapor`, `perangkat.perpanjang`, `perangkat.unduh`; role
   `Gate SPBE` may call `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen` (2026-12-16), `spbe.tarik_master`,
   `spbe.cari`, `spbe.daftar_tag`, `spbe.gi` (v0.0.102), `perangkat.lapor`, `perangkat.perpanjang`, `perangkat.unduh`
   (v0.0.116) (`perangkat.METODE_PERAN`). Nothing else. In mode sumber the gate secret is
   always required here too (`pc:gerbang-config`, `pc:gerbang`).
3. Device check (`perangkat.jaga`, first in each method): the gate secret again (mode `sumber`,
   `X-BPT-Gerbang-Perangkat` equal to `bpt_perangkat_gerbang`, so no method leans on the cached hook alone), the caller's
   Perangkat Lokasi row (by `user`) exists, `status` = `Aktif`, its `jenis` fits the method (`SPBE` for
   `spbe.kirim`), the BPT is not deactivated (a PC BPT only: a SPBE PC has none), and `perangkat_gerbang.sidik(X-BPT-Sertifikat)` equals the
   row's `sidik`, or its `sidik_lama` while `sidik_lama_sampai` is in the future (section 3). Audit reasons, logged as
   `tolak:perangkat:<x>`: `perangkat:mode`, `gerbang-config`, `gerbang`, `tidak-ada`, `status`, `jenis`, `nonaktif`,
   `sidik`.

Applies in mode `sumber`. In mode `tunggal` (dev, demo) `lapor`, `perpanjang`, `unduh`, `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen`, `spbe.tarik_master`,
`spbe.cari`, `spbe.daftar_tag` and `spbe.gi` are refused
`perangkat:mode` and `aktivasi` answers 503 (until 2026-11-17 only `mesin.kirim` worked there). Mode `salinan` refuses everything (as today).

### 1.5 Frappe envelope

- Success: HTTP 200, body `{"message": <the method's answer>}`. Every answer below is the content of `message`.
- Error: the HTTP status carries the meaning; the body is Frappe's error JSON (no traceback: `allow_error_traceback`
  is off). The human text is the first entry of `_server_messages` (a JSON string of a list of JSON strings, each
  with `message`). The agent decides on the **status only** and logs the text.

### 1.6 Rate limits

| What | Limit | Over it |
|---|---|---|
| aktivasi, failed codes per `X-BPT-IP` | 5 per 10 min | 429 |
| aktivasi, failed codes site-wide | 100 per hour (20 let 4 addresses lock every PC out; 60-bit codes leave margin) | 429 |
| `spbe.kirim` per account | 60 calls per 60 s (`bpt_spbe_batas_panggil`) | 429 |
| `spbe.tarik_dokumen` per account | 30 calls per 60 s (`bpt_spbe_batas_tarik`) | 429 |
| `spbe.cek_dokumen` per account | 30 calls per 60 s (`bpt_spbe_batas_cek`) | 429 |
| `spbe.tarik_master` per account (v0.0.102) | 30 calls per 60 s (`bpt_spbe_batas_master`) | 429 |
| `spbe.cari` per account (v0.0.102) | 60 calls per 60 s (`bpt_spbe_batas_cari`), 3000 per day (`bpt_spbe_harian_cari`) | 429 |
| `spbe.daftar_tag` per account (v0.0.102) | 30 calls per 60 s (`bpt_spbe_batas_tag`), 50 per day (`bpt_spbe_harian_tag`) | 429 |
| `spbe.gi` per account (v0.0.102) | 60 calls per 60 s (`bpt_spbe_batas_gi`) | 429 |
| `perangkat.lapor` per account | 5 calls per 60 s | 429 |
| `perangkat.perpanjang` per account | 5 calls per hour | 429 |
| `perangkat.unduh` per account (v0.0.116, `BATAS_UNDUH`) | 10 calls per hour | 429 |

Redis counters, `incrby` then `expire` when the count is 1 or the key has no TTL (the `sumber._jaga` pattern).
nginx `limit_req` on top (Task 1.2 picks the zone).

---

## 2. `POST bpt.perangkat.aktivasi`

`@frappe.whitelist(allow_guest=True, methods=["POST"])`, only through `perangkat.<domain>` (layer 0 requires the gate
secret), no client cert, no token.

### 2.1 Request

```json
{"kode": "7KQ4-M2ZD-9XHT", "jenis": "BPT", "csr": "-----BEGIN CERTIFICATE REQUEST-----\n...\n-----END CERTIFICATE REQUEST-----\n", "versi_agen": "1.0.0"}
```

| Field | Type | Rule |
|---|---|---|
| `kode` | string, at most 40 characters | normalised: uppercase, remove spaces and `-`, `O`->`0`, `I`->`1`, `L`->`1`; then must match `^[0-9A-HJKMNP-TV-Z]{12}$` (Crockford base32, 60 bits) |
| `jenis` | `"SPBE"` or `"BPT"` (`"Mesin"` until 2026-11-17) | the agent's installed role; must equal the row's `jenis` |
| `csr` | PEM string, at most 8192 characters | PKCS#10, signature valid (proof of possession), key EC P-256 or RSA 3072/4096; subject and extensions ignored |
| `versi_agen` | string | `^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$` |

**Added to the brief:** `jenis` is required, so a `BPT` code used by an SPBE install is refused (Review Focus 2).

The code is shown once on the Bengkel page (`perangkat.tambah`) as text `XXXX-XXXX-XXXX` and as a QR holding the same
14 characters. Stored as `kode_hash` = lowercase hex SHA-256 of the normalised 12 characters; valid 30 minutes
(`kode_berlaku_sampai`); single use.

### 2.2 Checks, in order

0. Before the checks below, in this order: mode not `sumber` -> 503 (a plain response, see 2.4); the gate secret
   (`X-BPT-Gerbang-Perangkat`) -> 403 `Ditolak. ID <id>` (`perangkat:mode`, `perangkat:gerbang-config`,
   `perangkat:gerbang`); the CA bundle unusable -> 503; a non-Guest session (a token riding the call) -> 403
   (`perangkat:sesi`).
1. Rate limit (section 1.6): over it -> 429, nothing else looked at.
2. Fields present and well-formed (`kode` normalisable to the pattern counts as step 3, not here): else 417. Not
   counted as a failed code.
3. Code: a row with that `kode_hash` (row-locked), `status` = `Menunggu aktivasi`, `kode_berlaku_sampai` > now,
   `jenis` equal. Any failure -> 403 with ONE generic text, failure counted for the rate limit, nothing written, the
   code (if real) stays usable for the right flow until it expires. A code of a deactivated bengkel gets the same 403
   (audit `tolak:nonaktif`, counted).
4. CSR: else 400. Not counted as a failed code; the code is not consumed.
5. One transaction: the user (`akun_pc.siapkan_pc_bpt` for `BPT`; `perangkat.siapkan_spbe` for `SPBE`), a fresh API key
   and secret, a leaf signed by the device intermediate (`bpt_ca_perangkat`), row `sidik`, `sertifikat_sampai`,
   `versi_agen`, `kode_hash` cleared, `status` = `Aktif`. Commit, then answer.

Audit, two files. `logs/bpt.perangkat.log` (`hasil`, `id`, `ip`, `nama` when known, `jenis`): `ok`, `tolak:kode`,
`tolak:nonaktif`, `tolak:csr`, `galat`. The refusals any stranger behind the gate can loop (gate, session,
rate-limit, 503 `tolak:belum`, `tolak:batas`, `tolak:batas-situs`, `tolak:parameter`) go to `bpt.replikasi.log`
through `tolak_terbatas`/`audit_terbatas`: one line a minute per reason (per address for `tolak:batas`, site-wide
for `tolak:batas-situs` and `tolak:parameter`) with `ditahan` (the calls held back);
`tolak:parameter` is one line a minute for the whole site (the line records the IP). Never the code, the CSR, the key
or the secret.

### 2.3 Answer (200)

```json
{"message": {
  "api_key": "3f9a0c1d2e3b4a5968778695a4b3c2d1",
  "api_secret": "<64 lowercase hex>",
  "sertifikat": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n",
  "rantai": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n",
  "nama": "PL-00012",
  "jenis": "BPT",
  "sertifikat_sampai": "2027-02-12T21:05:00+07:00"
}}
```

| Field | Format |
|---|---|
| `api_key` | `^[0-9a-f]{32}$` |
| `api_secret` | `^[0-9a-f]{64}$` |
| `sertifikat` | PEM, the leaf |
| `rantai` | PEM, the device intermediate only (not the root) |
| `nama` | the Perangkat Lokasi row name, naming series `PL-.#####` (`^PL-[0-9]{5,9}$`); also the leaf's CN |
| `jenis` | `SPBE` or `BPT` |
| `sertifikat_sampai` | ISO, the leaf's `notAfter` in the cloud's zone |
| `spbe` | `jenis` SPBE only (2026-12-14): `{"kode": "<SPBE kode>", "nama": "<nama_spbe, else the kode>"}`, the SPBE the PC belongs to. The PC SPBE's installer builds its Site from it, so the technician types only the lanes. A PC BPT's answer has no `spbe` key |

The agent writes `/etc/perta-pas/{kunci.pem, sertifikat.pem, rantai.pem, token}` (0600, owner `pertapas`), `token` =
`<api_key>:<api_secret>`. If the answer is lost after the commit, the code is spent: our office revokes that row
(`perangkat.cabut`) and makes a new one.

### 2.4 Errors

| HTTP | Message (`_server_messages`) | When | Agent |
|---|---|---|---|
| 400 | `CSR tidak sah.` | step 4 | fix the agent; same code may be retried |
| 403 | `Kode aktivasi tidak sah atau sudah tidak berlaku.` | step 3 (wrong, expired, used, other `jenis`) | ask for a new code |
| 403 | `Ditolak. ID <id>` | step 0: gate secret wrong, or a session riding the call | config error |
| 417 | `Parameter tidak valid.` | step 2 | bug: report |
| 417 | `Gagal memproses. Coba lagi.` | an unexpected error (rolled back, class audited as `galat`) | retry later |
| 429 | `Terlalu banyak percobaan. Coba lagi nanti.` | step 1 | wait 10 minutes |
| 503 | `Aktivasi belum tersedia.` | `bpt_ca_perangkat` missing or unreadable, mode not `sumber` | retry later |

Only 400 (`CsrTidakSah`) and 409 (`BelumWaktunya`, section 3) are exception classes with their own
`http_status_code` (subclasses of `frappe.ValidationError`). The 503 is a plain response (`msgprint` plus
`http_status_code` 503, the text in `_server_messages`), not an exception: Frappe snapshots every frame's locals (the
code, the CSR) into Error Log for any status >= 500. The wire is the same.

---

## 3. `POST bpt.perangkat.perpanjang`

Request `{"csr": "<PEM>"}` (same CSR rules as aktivasi; the agent makes a **new** key pair). Answer:

```json
{"message": {"sertifikat": "<PEM leaf>", "rantai": "<PEM intermediate>", "sertifikat_sampai": "2027-05-13T21:05:00+07:00"}}
```

Rules:

- Allowed when now >= `sertifikat_sampai` - 30 days (caller presenting the current `sidik`), else 409
  `Belum waktunya perpanjang.`
- On success: the old sidik moves to `sidik_lama` with `sidik_lama_sampai` = now + 7 days, the new one to `sidik`,
  new `sertifikat_sampai`. The first request presenting the new sidik clears `sidik_lama`.
- A caller presenting `sidik_lama` (it never stored the answer: crash, cut line) may call `perpanjang` again at any
  time while `sidik_lama` is valid; it gets a fresh leaf and the previous new one is dropped. Without this a lost
  answer would lock the PC out.
- After expiry nginx refuses the old leaf at TLS: the PC must be re-activated at the office.
- Order: the device check (`jaga`), the CA (503), the rate limit (5 per hour), the 409 check, then the CSR.
- Errors: 400 `CSR tidak sah.`, 403 `Ditolak. ID <id>` (section 1.4, revoked included), 409, 417 `Parameter tidak
  valid.` (a CSR that is not a string or is too long) and 417 `Gagal memproses. Coba lagi.` (unexpected error), 429,
  503 `Aktivasi belum tersedia.` (the CA bundle is not usable; a plain response as in 2.4).

Required addition to Task 2.1, done: fields `sidik_lama` (Data 64), `sidik_lama_sampai` (Datetime).

---

## 4. `POST bpt.perangkat.lapor`

Every 60 s. Request:

```json
{"antrian": 12, "tertua": "2026-11-14T08:59:02+07:00", "versi_agen": "1.0.0", "karantina": 0}
```

| Field | Type | Rule |
|---|---|---|
| `antrian` | int | 0..1,000,000,000: items waiting to be sent (karantina excluded) |
| `tertua` | ISO or null | the oldest waiting item's enqueue time on the PC; null when `antrian` is 0 |
| `versi_agen` | string | as in aktivasi |
| `karantina` | int | 0..1,000,000,000: items held as permanently refused |

Answer:

```json
{"message": {"perpanjang": false, "waktu_server": "2026-11-14T09:00:01.250+07:00"}}
```

- `perpanjang`: true when now >= `sertifikat_sampai` - 30 days, or the caller presented `sidik_lama`.
- `waktu_server`: the cloud's now, ISO with milliseconds and the cloud's offset (Asia/Jakarta, `+07:00`). The agent
  measures skew as `waktu_server - (t_sent + t_received) / 2`; above 5 minutes either way it raises `jam-salah`. The
  offset was also the zone of jejak `waktu` in the removed section 9.4.
- Stores `terakhir_lapor`, `antrian`, `tertua`, `karantina`, `versi_agen`. Required addition to Task 2.1, done:
  fields `tertua` (Datetime), `karantina` (Int). The cloud alarm (`perangkat.alarm`, every 5 minutes, Task 2.3b)
  fires on no `lapor` for 5 minutes (`lapor-basi`), `antrian` above 1000, `karantina` above what was last alarmed
  (new since the last alarm) and `tertua` older than 3 days: one Notification Log per System Manager (plus
  Administrator) per PC per hour.
- Errors: 403, 417 (bad field, or `Gagal memproses. Coba lagi.`), 429.

---

## 5. `POST bpt.mesin.kirim` (REMOVED 2026-11-17; history)

The door is gone: BPT takes no retest data from bengkel machines. The check of one retest lives on, without HTTP, in
`bpt/retest.py` (`periksa_retest`, `_simpan`), used by Retest Demo and the camera demo. The rest of this section is
the v1 text as frozen.

Request `{"versi": 1, "retest": [ ...1..200 retests... ]}` (`versi` int 1 or `"1"`, never a bool). Each retest is
flat:

| Key | Type | Rule |
|---|---|---|
| `id_mesin` | string | required, `^[A-Za-z0-9._:-]{1,64}$`; the PC Mesin sends `<pc>:<qr>:<n>` (section 9.5) |
| `waktu_baca` | ISO | required; older than 30 days (`HARI_MUNDUR`): `waktu_baca-rentang` (permanent); more than 5 minutes ahead (`MENIT_MAJU`): `waktu-depan` (temporary, required change 1 below) |
| `kelas` | string | required, `R1`..`R4`; `R4` only when the BPT's Alokasi Tabung has `annealing` |
| `kode` | string | required, `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$` (the Tabung LPG code = the QR) |
| `kode_pabrikan` | text | required |
| `no_seri` | text | required |
| `tahun_pembuatan` | int | 1970..this year, optional |
| `berat_tertulis` | number | 4..6 kg, optional |
| `gas_dibuang` | number | 0..3 kg |
| `bocor_awal` | 0/1 or bool | |
| `valve_diganti` | 0/1 or bool | |
| `p1` | int | 1..100 |
| `p2` | int | 0..100, at most `p1`; `p1`/`p2` both or neither, neither only for `R2` or `bocor_awal` 1 |
| `tebal_plat` | number | 0..5 mm |
| `berat_aktual` | number | 3..7 kg |
| `tebal_cat` | int | 0..500 µm |
| `torsi_valve` | number | 0..30 Nm |
| `kode_stempel` | text | |
| `stempel_terbaca` | 0/1 or bool | |
| `jejak` | list | 0..18 rows `{langkah: 1..18 unique, waktu: "HH:MM:SS" or null, hasil: text or null, status: "Lulus"/"Gagal" or null, bukti: "IMG-<1..80 [A-Za-z0-9-]>.jpg" or null}` |

"text" = string of at most 140, none of `` < > " ' & ` ``, no control characters. Exact JSON types: a bool is not a
number, `"35"` and `35.0` are not an int, NaN/inf refused. Ignored keys: `plant_floor`, `bpt` (`DIABAIKAN`: the BPT
is the account's).

Answer (200): `{"versi": 1, "id": "<16 hex>", "hasil": [{"id_mesin": "...", "hasil": "baru", "nama": "RTB-0001234"},
{"id_mesin": "...", "hasil": "sudah", "nama": "RTB-0001200"}, {"id_mesin": "...", "hasil": "tolak", "alasan":
"p1-wajib"}]}`, one entry per retest in the batch's order (`id_mesin` null when it had the wrong shape).

Batch-level answers: 403 `Ditolak. ID <id>` (gate, device check, `mesin:bpt`, `mesin:nonaktif`, `mesin:mati`,
`mesin:mode`, `mesin:batas-config`, `mesin:harian-config`), 429 `Ditolak. ID <id>` (call limit), 417 `Parameter tidak
valid. ID <id>` (envelope), 417 `Gagal memproses. ID <id>` (unexpected error; the retests before it were committed and
a resend answers `sudah`), 503 with body `{"message": {"versi": 1, "id": "...", "kode": "sibuk", "hasil": []}}` (the
BPT's lock was busy 5 s; nothing written).

**Required changes to `mesin.kirim` (bpt track):**

1. `mesin._waktu_baca`: a `waktu_baca` more than `MENIT_MAJU` ahead answers **`waktu-depan`** (temporary). Today it
   answers `waktu_baca-rentang`, the same code as "older than 30 days", which the agent must quarantine; a PC with a
   fast clock would quarantine good retests forever (Review Focus 5). Older than 30 days stays `waktu_baca-rentang`.
2. The device check of section 1.4 step 3 in mode `sumber` (`_jaga_mesin`, after the role check).

---

## 6. `POST bpt.spbe.kirim`

Request `{"versi": 1, "kejadian": [ ...1..500 items... ]}`, 1 MB. Payloads, processing, codes and the JSON Schema:
`2026-11-14-kontrak-spbe-v1.md`. Same envelope rules, batch-level answers and HTTP statuses as the removed `mesin.kirim`
(section 5, history), with `kejadian` for `retest` and `event_id` for `id_mesin` in the answer.

---

## 7. Refusal codes

### 7.1 Per item (`hasil: "tolak"`, `alasan`)

**Temporary** (keep the item, retry with backoff):

| Code | Endpoint | Meaning |
|---|---|---|
| `batas-harian` | both | the BPT's (mesin) or SPBE's (spbe) daily cap is reached |
| `bentrok` | both | unique clash or deadlock after 4 tries |
| `waktu-depan` | both | event time more than 5 minutes ahead of the cloud (mesin: `waktu_baca`; spbe: `data.updated_at`); also raises `jam-salah` |
| `tunda` | spbe | an earlier item of this batch (lower `seq`) got a temporary code; this one was not looked at |

**Permanent** (move to `karantina`, raise `karantina`), `mesin.kirim` (removed 2026-11-17; the codes now come from
`retest.periksa_retest`, no HTTP door), as `bpt/mesin.py` emitted them:

- `retest-tipe`, `field-turunan`, `field-asing`
- `id_mesin-wajib`, `id_mesin-tipe`, `id_mesin-rentang` (also: `<user>:<id_mesin>` over 140), `id_mesin-ganda`,
  `id_mesin-bentrok` (a stored key differing only in case)
- `waktu_baca-wajib`, `waktu_baca-tipe`, `waktu_baca-rentang`
- `kelas-wajib`, `kelas-tipe`, `kelas-rentang`, `kelas-annealing`
- `kode-wajib`, `kode-tipe`, `kode-rentang`, `kode_pabrikan-wajib`, `kode_pabrikan-tipe`, `kode_pabrikan-rentang`,
  `no_seri-wajib`, `no_seri-tipe`, `no_seri-rentang`, `tahun_pembuatan-tipe`, `tahun_pembuatan-rentang`,
  `berat_tertulis-tipe`, `berat_tertulis-rentang`
- `<f>-tipe`, `<f>-rentang` for `gas_dibuang`, `bocor_awal`, `valve_diganti`, `p1`, `p2`, `tebal_plat`,
  `berat_aktual`, `tebal_cat`, `torsi_valve`, `kode_stempel`, `stempel_terbaca`; `p1-wajib`, `p2-wajib`
  (`p2-rentang` also when `p2 > p1`)
- `jejak-tipe`, `jejak-rentang`, `langkah-tipe`, `langkah-rentang` (also a missing or repeated `langkah`),
  `waktu-tipe`, `waktu-rentang`, `hasil-tipe`, `hasil-rentang`, `status-tipe`, `status-rentang`, `bukti-tipe`,
  `bukti-rentang`
- `tabung-bpt-lain` (the cylinder's last BPT is another and it is not `Beredar`)
- `validasi` (any other Frappe validation)

`spbe.kirim`'s permanent codes: `kontrak-spbe-v1.md` section 7.

### 7.2 Per batch (HTTP)

| HTTP | Class | Agent |
|---|---|---|
| 200 | per item | as 7.1 |
| 429, 500, 502, 503 (incl. `sibuk`), 504; timeout; connection or DNS error | temporary | keep all, backoff |
| 401, 403, 404, 495, 496 (nginx: bad or missing client cert) | stop | keep all, raise `identitas`, retry every 5 min, **never quarantine** |
| 413 | size | bisect the batch; a single item still 413: karantina `terlalu-besar` |
| 417 | envelope or unexpected | bisect the batch; a single item answered 417 twice (the second after one backoff): karantina `galat-417` |
| anything else | temporary | as 429 |

---

## 8. Agent behaviour (`agen-lokasi`, Task 3.2)

- **Queue:** SQLite (WAL) under `/var/lib/perta-pas/`. One queue per PC. Order: enqueue order (PC SPBE: spbe-gate's outbox
  `seq`; the PC Mesin's collector order is history since 2026-11-17).
- **Batch:** the oldest waiting items, at most **500** (`spbe.kirim`; 200 for the removed `mesin.kirim`), and at most 1 MB
  serialised (cut the batch before it passes).
- **Loop:** send a batch every 1 s while items wait, poll every 5 s when idle. One request in flight at a time.
  HTTP timeouts: connect 10 s, whole request 60 s.
- **After an answer:** `baru`/`sudah` -> sent; permanent -> table `karantina` (item, code, time), alarm `karantina`;
  temporary -> stays. If anything in the answer was temporary (or the batch was), wait the backoff, then the next
  batch starts again from the oldest waiting item, so order holds.
- **Backoff:** after the k-th consecutive temporary outcome wait `min(300, 2^(k-1))` s times a uniform random factor
  in [0.5, 1.0]; reset k on a batch with no temporary outcome. Range 1 s to 5 min.
- **Heartbeat:** `lapor` every 60 s (plus 0..5 s random), independent of sending; a failed `lapor` never blocks
  sending.
- **Renewal:** when `lapor` answers `perpanjang: true` or the local leaf has 30 days or less left: new key pair, CSR,
  `perpanjang`; write the new files as `*.baru`, fsync, rename over the old ones only after a 200; on failure retry
  hourly. Alarm `sertifikat` at 7 days or less.
- **Alarms** (systemd journal line `ALARM <kode> <detail>` and `/var/lib/perta-pas/status.json`, and the cloud sees
  `lapor`):

| Kode | When |
|---|---|
| `antrian-tua` | the oldest waiting item is older than **3 days** (Review Focus 1) |
| `jam-salah` | skew above 5 minutes (section 4), or any `waktu-depan` (Review Focus 5) |
| `karantina` | a new permanent refusal |
| `identitas` | 401, 403, 404, 495 or 496 on a batch, `lapor` or `perpanjang` |
| `sertifikat` | leaf has 7 days or less and renewal keeps failing |

- The agent never logs the token, a key, a CSR or a payload; it logs counts, codes and ids.

---

## 9. LAN format v1: station machine -> PC Mesin (REMOVED 2026-11-17; history)

No longer used: the PC at a BPT (PC BPT) assembles no retests and the cloud has no retest door. Kept as the v1 text.

### 9.1 Transport

`POST http://<pc-mesin>:8470/stasiun/v1/bacaan`, plain HTTP on the machine VLAN only (the collector binds that
interface; the VLAN reaches nothing else). Headers `Content-Type: application/json`, `Authorization: Bearer <token>`
(one token per machine, at least 32 characters, set at the office in the collector's config with that machine's
`mesin_id` and its allowed stations). Body at most 16 KB. The PC Mesin is the VLAN's NTP server (chrony); machines
sync to it.

### 9.2 Body

```json
{"versi": 1, "stasiun": 8, "mesin_id": "uji-tekan-1", "qr": "DLC-1234567",
 "waktu_baca": "2026-11-14T09:12:30+07:00",
 "hasil": {"p1": 35, "p2": 2, "status": "Lulus"}}
```

| Field | Rule |
|---|---|
| `versi` | int 1 |
| `stasiun` | int 1..18 (Panduan BPT 2025 §7, `setup.STATIONS`) |
| `mesin_id` | `^[a-z0-9-]{1,32}$`, must be the token's machine, `stasiun` in its allowed list |
| `qr` | `^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$`: the Tabung LPG code on the sticker (40, not 64: see 9.5) |
| `waktu_baca` | ISO with zone, at most 30 days old and at most 5 minutes ahead of the PC's clock |
| `hasil` | object, the station's keys below; every key optional unless marked; same types and ranges as `mesin.kirim` |

Common optional keys at every station: `status` (`"Lulus"`/`"Gagal"`, goes to the jejak row's `status`),
`keterangan` (text, at most 140, goes to the jejak row's `hasil`).

### 9.3 Per station

| # | Station | `hasil` keys (-> `mesin.kirim` field) | Afkir here (closes the retest) |
|---|---|---|---|
| 1 | Membongkar dan Memuat Tabung | none | |
| 2 | Seleksi Tabung | `kelas` (required), `kode_pabrikan` (required), `no_seri` (required), `tahun_pembuatan`, `berat_tertulis` | |
| 3 | Evakuasi Gas | `gas_dibuang` | |
| 4 | Leakage Test | `bocor_awal` (required) | `bocor_awal` = 1 (Bocor) |
| 5 | Pelepasan Valve | none | |
| 6 | Test Valve Awal | `valve_diganti` | |
| 7 | Perbaikan Handguard dan Footring | none | |
| 8 | Functional Test (until 2026-12-10 "Functional Test / Uji Tekan Tabung"; key `hydro` and number unchanged) | `p1` (required), `p2` (required) | `round(100 * p2 / p1, 2) > 10.0` (Pengembangan) |
| 9 | Sandblasting Tabung | none | |
| 10 | Pemeriksaan Ketebalan Plat Body Tabung | `tebal_plat` (required) | `tebal_plat < 1.905` (Tebal Plat) |
| 11 | Pemeriksaan Bagian Dalam Tabung | none | |
| 12 | Penimbangan Tabung | `berat_aktual` (required) | `round(berat_aktual * 1000) <= 4750`, i.e. more than 4 plates (Berat) |
| 13 | Penambahan Plat Balancer | none | |
| 14 | Stamping / Pemarkaan | `kode_stempel`, `stempel_terbaca` | |
| 15 | Pengecatan dan Penyablonan Tabung | none | |
| 16 | Pasangan Valve | `torsi_valve` | |
| 17 | Leakage Test Akhir | none (`status` only) | |
| 18 | Penimbangan Akhir · Uji Kualitas Cat | `tebal_cat` | always closes |

On the LAN `tebal_plat` must be above 0: a reading of 0 or less is refused `tebal_plat-rentang` (the cloud's own range
stays 0..5).

The afkir rules are `rbs.alasan_afkir` / `rbs.LANGKAH_AFKIR` (constants `BATAS_PENGEMBANGAN` 10.0, `TEBAL_MIN` 1.905,
`PLAT_MAKS` 4, `TOL_MIN` 4950, `PLAT` 50, `BERAT_TERTULIS` 5000); the collector ports them (agen-lokasi does not
import bpt). The cloud derives status, plates and lane itself; the collector only decides when to close. A paint below
40 µm or a failed station 17 is not an afkir.

### 9.4 Assembly (collector, table `tabung_berjalan`)

- **Open:** a reading at station 1 or 2 for a `qr` with no open retest opens one. A reading at 3..18 for a `qr` with
  no open retest is refused `belum-dibuka`.
- **Re-read:** a second reading of the same station in an open retest replaces the first (latest `waktu_baca` wins;
  equal times: the later arrival).
- **Close:** at a station 18 reading, or at a reading that is an afkir by 9.3. Then one retest goes to the queue:
  - `id_mesin` = `<pc>:<qr>:<n>` (9.5), `waktu_baca` = the closing reading's, `kode` = `qr`;
  - `kelas`, `kode_pabrikan`, `no_seri`, `tahun_pembuatan`, `berat_tertulis` from station 2; every measured field from
    its station's latest reading; absent stations leave their fields out;
  - `jejak`: one row per station read, sorted by `langkah`: `{"langkah": <stasiun>, "waktu": "HH:MM:SS" of that
    reading's `waktu_baca` in the cloud's zone (the offset of `lapor.waktu_server`, +07:00), "hasil": <keterangan or
    null>, "status": <status or null>}`; no `bukti` in v1.
- **Incomplete:** a retest closing without station 2 is not sent: kept locally as `tidak-lengkap`, alarm
  `karantina`. One open with no reading for 24 hours: alarm `antrian-tua` with detail `tabung-macet <qr>`, left open.
- A retest the cloud refuses permanently (e.g. `p1-wajib`: a non-R2 cylinder closed at 18 without station 8) goes to
  `karantina` like any item.

### 9.5 `id_mesin`

`<pc>:<qr>:<n>`: `<pc>` = the PC's `nama` (`PL-` + 5..9 digits, at most 12), `<qr>` as received (at most 40), `<n>` =
the collector's retest counter for the PC, decimal without leading zeros, 1..999999999 (9 digits). Worst case
12 + 1 + 40 + 1 + 9 = 63, within `mesin.POLA_ID`'s 64. The cloud key `<user>:<id_mesin>` stays within 140 (user
e-mail at most 75).

### 9.6 Answer

| HTTP | Body | Machine |
|---|---|---|
| 200 | `{"hasil": "diterima"}` | done |
| 401 | `{"hasil": "tolak", "alasan": "token"}` | config error, show it |
| 403 | `{"hasil": "tolak", "alasan": "stasiun-lain"}` (station not allowed for this `mesin_id`, or `mesin_id` not the token's) | config error |
| 409 | `{"hasil": "tolak", "alasan": "belum-dibuka"}` | show it; the operator re-scans at station 2 |
| 413 | `{"hasil": "tolak", "alasan": "terlalu-besar"}` | bug |
| 404 | `{"hasil": "tolak", "alasan": "jalur"}` (any path other than `/stasiun/v1/bacaan`) | config error |
| 501 | `{"hasil": "tolak", "alasan": "metode"}` (a method other than POST) | config error |
| 422 | `{"hasil": "tolak", "alasan": "<code>"}` with `json-tipe` (body not a JSON object), `hasil-tipe` (`hasil` not an object), `versi-rentang`, `stasiun-rentang`, `mesin_id-rentang`, `qr-rentang`, `waktu_baca-wajib`, `waktu_baca-tipe`, `waktu_baca-rentang`, `waktu-depan`, `field-asing` (a key not listed for that station), `<field>-wajib`, `<field>-tipe`, `<field>-rentang` | show it; do not resend |
| 503 | `{"hasil": "tolak", "alasan": "sibuk"}` | resend, backoff up to 1 min |

A resend of the same reading is harmless (9.4 re-read rule). The collector answers within 1 s; it commits the reading
before answering 200.

---

## 10. Changes this contract requires outside the brief (summary)

1. No `X-BPT-Sidik` header: nginx forwards `X-BPT-Sertifikat` (escaped PEM) and `perangkat_gerbang.sidik()` hashes
   the DER (1.3; binding per the Phase 1 plan).
2. `aktivasi` takes `jenis` (2.1).
3. Perangkat Lokasi gains `sidik_lama`, `sidik_lama_sampai`, `tertua`, `karantina` (and `spbe`, Phase 4); rows named `PL-.#####` (2.3, 3, 4).
   Done (Task 2.1).
4. `mesin.kirim` answers `waktu-depan` for a future `waktu_baca` and runs the device check in mode sumber (5; the door
   was removed 2026-11-17).
5. `lapor` answers `waktu_server` (4).

---

## 11. Changes after freeze

The wire is unchanged, so this stays v1. What was corrected to match the code (Phase 2, v0.0.30):

- 1.2: the leaf also carries `keyUsage digitalSignature` (critical), SKI and AKI.
- 1.4: step 3 re-checks the gate secret and the BPT's deactivation; the reasons now include `mode`, `gerbang-config`,
  `gerbang` and `nonaktif`; in mode tunggal only `mesin.kirim` worked (removed 2026-11-17).
- 1.6: the site-wide failed-code limit is 100 per hour, not 20 (four addresses could lock every PC out).
- 2.2 and 2.4: the order of `aktivasi` (mode, gate secret, CA, session, then the counters); a plain 503 response, not an
  exception (Error Log would hold the code and the CSR); 403 for the gate secret and for a session riding the call;
  417 `Gagal memproses. Coba lagi.` for an unexpected error; the audit split into `bpt.perangkat.log` and
  `bpt.replikasi.log` (throttled). A refusal of step 5's account (no BPT code, an e-mail taken) is that same 417, not
  its own text (which named an e-mail); rolled back, audit `galat` with `sebab: akun`, not counted, the code stays usable.
- 3: the order of `perpanjang` and its 417 and 503 answers. 4: the alarm also fires on `lapor-basi` and on `antrian`
  above 1000.
- Phase 4 (SPBE PCs): a PC SPBE belongs to a SPBE, not a bengkel. `Perangkat Lokasi.spbe` (Link SPBE) is set for jenis
  SPBE and `plant_floor` only for jenis Mesin, so 1.4's "BPT is not deactivated" applies to Mesin PCs only, and
  `bengkel.aktifkan(0)` does not touch a SPBE PC (only Cabut stops it). 2.1: `tambah` takes a Plant Floor (Mesin) or a
  SPBE (SPBE); the account of a SPBE PC is `spbe-<SPBE kode>-<nama>@mesin.invalid` with no BPT.
- 9.3 and 9.6 (LAN side of `agen-lokasi`): `tebal_plat` of 0 or less is refused `tebal_plat-rentang`; further codes
  422 `json-tipe` and `hasil-tipe`, 404 `jalur` (another path) and 501 (a method other than POST).
- 2026-11-17 (v0.0.33, product decision): jenis `Mesin` became `BPT` and role `Mesin BPT` became `PC BPT`
  (migrate patches `jenis_pc_bpt`, `peran_pc_bpt`); `bpt.mesin.kirim` was removed (sections 5 and 9 are history, a
  PC BPT calls only `lapor` and `perpanjang`); host `perangkat.<domain>`, header `X-BPT-Gerbang-Perangkat`, config
  `bpt_perangkat_gerbang`, required on the cloud for every PC token. New accounts are `pc-<kode>-<nama>@pc-bpt.invalid`
  and `spbe-<SPBE kode>-<nama>@pc-spbe.invalid`; older ones keep `@mesin.invalid`. Wire change for agen-lokasi:
  `aktivasi` takes `"jenis": "BPT"`.
