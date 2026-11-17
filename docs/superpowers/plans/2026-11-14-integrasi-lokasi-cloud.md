# Site PCs to the cloud ERP: SPBE Gate and BPT machines (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every SPBE PC and every BPT machine PC registers itself with the cloud ERP (bpt, mode sumber) through a one-time
activation code and then sends its data in realtime, offline-safe, with its own certificate and token.

**Architecture:** One PC per system per site (PC SPBE runs spbe-gate; PC Mesin collects the BPT machines). Each PC
pushes outbound only, over HTTPS with mTLS, to one host `mesin.<domain>`, through a shared sender program ("agen
lokasi") that holds the activation, the queue, the sends, the renewals and the heartbeat. The cloud stores and shows
the data and replicates it to Pertamina's on-prem copy as today. Device identity is created in the cloud (Bengkel page,
"Tambah PC"), never copied by hand.

**Tech Stack:** bpt (Frappe, Python 3.14, MariaDB), spbe-gate (FastAPI + Next.js, PostgreSQL), agen lokasi (Python
3.11+, standard library plus `cryptography`, SQLite), nginx (mTLS), the P4 CA tooling (`tools/ca_replikasi.sh`).

**Spec:** `/Users/nexiomacbookpro/Desktop/Arsitektur-PERTA-PAS.pdf` (versi 2, 2026-11-14; source
`scratchpad/arsitektur-pdf.html`), the hybrid design `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md`
§6.7 (machine path), and spbe-gate `docs/SPEC-EDGE.md` §8 and `docs/SPEC-DATA.md`.

**Scope note:** five subsystems in three repos. This plan fixes the decisions, the order, the interfaces and the tests
per task. Before each phase starts, its tasks get a detailed TDD plan of their own (one file per phase in the repo the
phase touches), written from this one.

## Global Constraints

- Outbound only from sites: no open port, no VPN. Router dual WAN (fiber + 4G); gate and machines on separate VLANs.
- One identity per PC: one Frappe user, one API key, one client certificate. The site comes from the account, never from
  the payload (`mesin.DIABAIKAN` rule).
- Activation code: single use, valid 30 minutes, bound to one site and one PC type (`SPBE` or `Mesin`), stored hashed
  (SHA-256), at least 60 bits of randomness, shown once as QR and short text.
- Client certificates: 90 days, renewed by the PC from 30 days before expiry with its current identity. Root CA offline;
  the cloud holds only a device intermediate CA (`bpt_ca_perangkat`, a private site file, never in the image).
- The PC keeps its key pair where it was made; only the CSR leaves it. Secrets live in `/etc/perta-pas/` (0600, owner
  the service user), never in a repo, an image, argv, env files in the app folder, or a log. Disks are encrypted.
- PCs are activated at our office before shipping; the site technician handles no secret.
- No face template, embedding, face photo, plate photo or signature leaves the SPBE PC (UU PDP). Crews go up by code.
- No stored `<` or `>` in any text field that replicates to the copy (`skema.sudut_tersimpan`): refuse at the edge form
  and at the cloud door.
- Each data item has a stable unique id (spbe-gate `event_id`/row `id` UUIDv7; machines `id_mesin`); resends answer
  `sudah`. Per-item answers `baru` / `sudah` / `tolak` with a short code, as `mesin.kirim`.
- `tolak` codes are split into permanent (quarantine on the PC, alarm) and temporary (`batas-harian`, `bentrok`, HTTP 429
  and 503: retry with backoff). The PC never drops an item silently.
- Realtime target: cloud screen updated within 5 s of the event when online.
- UI text Indonesian; bpt code follows `.claude/rules/code-style.md`; every guarding module gets a `_check()`.

## Review Focus

1. A PC offline for days: its backlog drains in order, within `mesin.HARI_MUNDUR` (30 days) and the daily caps; the
   agent alarms when its oldest item is older than 3 days. Test in Task 3.2.
2. An activation code replayed, expired, guessed or used for the other PC type: refused, nothing created, audit line.
   Test in Task 2.2.
3. A revoked PC keeps its still-valid certificate: nginx lets it through the TLS layer, the app refuses it by its
   revoked fingerprint at once. Test in Task 2.3.
4. The same visit updated twice (gate-in, gate-out) arriving out of order after a retry: the newer state wins (row
   `updated_at` plus outbox `seq`). Test in Task 4.3.
5. Clock skew on a site PC: `waktu_baca` / event time more than 5 minutes ahead is refused as temporary and alarms
   (NTP broken), not quarantined forever. Test in Task 3.2.

---

## Phase 1: Cloud foundation (repo bpt)

### Task 1.1: Device CA split

**Files:** Modify `tools/ca_replikasi.sh` (or create `tools/ca_perangkat.sh` sharing its helpers); docs
`.claude/rules/tools.md`, `deploy/droplet/README.md`.

**Interfaces:** Produces `ca_perangkat.sh root` (offline, makes `root.key` + `root.crt`), `ca_perangkat.sh turunan`
(makes the device intermediate, signed by root, path length 0, 2 years) and `ca_perangkat.sh crl`. The intermediate's
key and chain are installed as site config `bpt_ca_perangkat` = path of a 0600 private file.

- [ ] Test: `tools/uji_ca_perangkat.sh` asserts the chain verifies (`openssl verify -CAfile root.crt -untrusted
  turunan.crt leaf.crt`), the intermediate has `pathlen:0`, and a leaf from another CA fails.
- [ ] Implement, run, commit `feat(ca): device intermediate CA under an offline root`.

### Task 1.2: Host `mesin.<domain>` and its layer 0

**Files:** Create `deploy/nginx/bpt-mesin.conf.in`; modify `deploy/nginx/render.py`, `bpt/hooks.py` (`before_request`),
create `bpt/perangkat_gerbang.py` (layer 0 for the device host).

**Interfaces:** nginx forwards exactly `POST /api/method/bpt.mesin.kirim`, `bpt.spbe.kirim`, `bpt.perangkat.lapor`,
`bpt.perangkat.perpanjang` (client cert required) and `bpt.perangkat.aktivasi` (no client cert), body max 1 MB,
`limit_req`, overwrites `X-BPT-Gerbang-Mesin` and `X-BPT-Sidik` (SHA-256 fingerprint of the verified client cert, empty
for aktivasi). Layer 0 `perangkat_gerbang.saring()`: a request carrying `X-BPT-Gerbang-Mesin` or naming one of those
methods must be exactly one of those paths, with the gate secret, no `cmd`/`sid`, no session, and
`blokir.panggilan()` equal to the path's method (the `sumber.saring_gerbang` pattern).

- [ ] Test `perangkat_gerbang._check`: every refusal class replayed from `sumber._check_gerbang` (query/form/JSON `cmd`,
  cookie `sid`, wrong path, wrong method, missing or wrong secret), plus aktivasi passing without a fingerprint and the
  other four refused without one.
- [ ] `render.py periksa` asserts the location list equals the five methods and each `limit_except` matches its
  `@frappe.whitelist(methods=...)`.
- [ ] Implement, run `/run-checks` (blokir, replikasi.auth, mesin), commit.

### Task 1.3: SPBE data contract v1

**Files:** Create `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` (bpt) and mirror its JSON Schema in spbe-gate
`docs/SPEC-SYNC-BPT.md`.

**Interfaces:** `POST bpt.spbe.kirim` body `{"versi": 1, "kejadian": [...]}`, 1..500 items, 1 MB. Item:
`{event_id (uuid), seq (int, per PC, increasing), jenis, data}` with `jenis` one of `visit`, `transaksi`, `override`,
`bongkar`, `qc`, `kendaraan`, `perusahaan`, `dokumen`, `awak`. `data` is the row with its `id` and `updated_at`, ids as
text, Decimal as text, times ISO 8601 with zone, plus display fields (plate, company code and name, document number,
crew code). Excluded: `face_templates`, any `frame_ref`, `photo_ref(s)`, `signature_ref`, crew name and licence number.
Answer `{versi, id, hasil: [{event_id, hasil: baru|sudah|tolak, alasan?}]}`.

- [ ] Review with Samuel (decision 4 in the PDF: who reads Data Kendaraan), then freeze.

## Phase 2: PC activation (repo bpt)

### Task 2.1: DocType Perangkat Lokasi

**Files:** Create `bpt/bpt/doctype/perangkat_lokasi/` (json, py, `__init__`); modify `bpt/replikasi/skema.py` (not
replicated: every field `tidak`), `bpt/setup.py` (role `Gate SPBE`, like `mesin.pastikan`).

**Interfaces:** fields `jenis` (Select: `\nSPBE\nMesin`), `plant_floor` (Link, for Mesin), `spbe` (Link SPBE, Task 4.2;
optional until then), `user` (Link User, read only), `status` (Select `\nMenunggu aktivasi\nAktif\nDicabut`),
`kode_hash`, `kode_berlaku_sampai`, `sidik` (cert SHA-256), `sertifikat_sampai`, `terakhir_lapor`, `antrian` (Int),
`versi_agen`. System Manager only; no Desk create (made by `perangkat.tambah`).

- [ ] Test `perangkat._check` part 1: field meta, permissions, not in `REPLIKA`.

### Task 2.2: Tambah PC and activation

**Files:** Create `bpt/perangkat.py`; modify `bpt/bengkel.py` + `public/js/bengkel.bundle.js` (button "Tambah PC",
list per site), `bpt/replikasi/auth.py` (token gate admits role `Gate SPBE` only for `bpt.spbe.kirim` and both roles for
`perangkat.lapor`/`perpanjang`, extending `_saring_mesin`).

**Interfaces:**

- `perangkat.tambah(lokasi: str, jenis: str) -> dict` (whitelisted POST, System Manager, mode sumber): makes the row
  `Menunggu aktivasi`, returns `{nama, kode, berlaku_sampai}` once (kode: 12 characters Crockford base32).
- `perangkat.aktivasi(kode: str, csr: str, versi_agen: str) -> dict` (allow_guest POST, only via `mesin.<domain>`):
  checks the code (hash match, not expired, status `Menunggu aktivasi`), the CSR (EC P-256 or RSA 3072+, subject ignored),
  then in one transaction: the user via `mesin.siapkan_mesin` for `Mesin` or the new `Gate SPBE` twin for `SPBE`, signs a
  90-day cert with CN = the row name, stores `sidik` and `sertifikat_sampai`, clears `kode_hash`, status `Aktif`. Returns
  `{api_key, api_secret, sertifikat, rantai}`.
- Rate limit: 5 failed codes per IP per 10 min and 100 per hour site-wide (Redis; was 20 in the first draft), `incrby` then `expire`); audit one line
  per call in `logs/bpt.perangkat.log`, never the code, the secret or the CSR.

- [ ] Tests `perangkat._check_aktivasi` (rolled back): a good code activates once; the same code again, an expired code,
  a wrong code, a `Mesin` code with the SPBE flow, a malformed CSR, a 1024-bit RSA CSR: all refused with nothing written;
  the rate limit refuses the 6th failure; the audit line holds no secret.
- [ ] `leak-hunter` on `perangkat.py`, `auth.py`, `bengkel.py`.

### Task 2.3: Renewal, revoke, status and alarm

**Files:** Modify `bpt/perangkat.py`, `bpt/hooks.py` (scheduler), `bengkel.bundle.js`.

**Interfaces:**

- `perangkat.perpanjang(csr: str) -> dict` (POST, PC's own token + cert): allowed from 30 days before `sertifikat_sampai`,
  new 90-day cert, new `sidik`.
- `perangkat.lapor(antrian: int, tertua: str | None, versi_agen: str) -> dict` (POST, every 60 s): updates
  `terakhir_lapor`, `antrian`; answers `{perpanjang: bool}`.
- `perangkat.cabut(nama: str)` (System Manager): status `Dicabut`, user disabled, key rotated away, sessions cleared.
- Every device request (`kirim`, `spbe.kirim`, `lapor`, `perpanjang`) also requires `X-BPT-Sidik` equal to the row's
  `sidik` and status `Aktif`.
- Scheduler every 5 min: rows `Aktif` with `terakhir_lapor` older than 5 min or `antrian` over 1000 raise a Notification
  Log to System Managers (one per row per hour).

- [ ] Tests `perangkat._check_umur` (rolled back): renewal refused before the window and after revoke; a revoked PC
  with a still-valid cert refused on all four methods (Review Focus 3); the stale alarm fires once per hour.

## Phase 3: Agen lokasi (new repo `delta-anugrah/agen-lokasi`)

### Task 3.1: Activation and secret storage

**Files:** Create `agen/aktivasi.py`, `agen/rahasia.py`, `packaging/agen-lokasi.service`, `install.sh`.

**Interfaces:** `agen aktivasi` (CLI, prompts for the code, hidden): makes the key pair, sends the CSR, writes
`/etc/perta-pas/{kunci.pem, sertifikat.pem, rantai.pem, token}` 0600 owned by user `pertapas`. `rahasia.muat() ->
Identitas(token, cert_path, key_path)`. The systemd unit runs as `pertapas` with `ProtectSystem=strict`,
`ReadWritePaths=/var/lib/perta-pas`.

- [ ] Tests (pytest, fake cloud): files exist with mode 0600; a second activation refuses to overwrite without `--ganti`;
  the token never appears in captured logs.

### Task 3.2: Queue, sender, renewal, heartbeat

**Files:** Create `agen/antrian.py` (SQLite, WAL), `agen/kirim.py`, `agen/perpanjang.py`, `agen/lapor.py`.

**Interfaces:** `Antrian.tambah(id: str, jenis: str, data: dict)`, `Antrian.ambil(n: int) -> list`,
`Antrian.tandai(hasil: list)`; sender loop sends up to 200 (mesin) / 500 (spbe) in order every 1 s while items wait, 5 s
idle; permanent `tolak` to table `karantina`; temporary codes retried with exponential backoff (1 s to 5 min, jitter).
Source adapters: `sumber_spbe` reads spbe-gate's outbox (Phase 4), `sumber_mesin` reads the collector's table (Phase 5).

- [ ] Tests: offline 3 days then online drains in order and alarms past 3 days (Review Focus 1); `sudah` marks sent;
  a permanent `tolak` is quarantined and the next item still goes; 503/429 back off; a clock 6 min ahead triggers the
  NTP alarm, not quarantine (Review Focus 5); renewal starts at 30 days left.

## Phase 4: SPBE to the cloud (repos spbe-gate and bpt)

### Task 4.1: Complete outbox (spbe-gate)

**Files:** Modify `apps/web/src/server/{visits,vehicles,companies,documents,crews}.ts` (enqueue in the same SQL
transaction), `edge/spbe_edge/orchestrator/controller.py` (enqueue document status changes), new Alembic migration
(outbox `seq bigserial`), form validation refusing `< > " ' & \`` in free text.

- [ ] Tests (`make test-web-db`, `make test-edge`): each web write leaves exactly one outbox row with the row's columns;
  document `IN_USE`/`CONSUMED` reach the outbox; `seq` increases; a reason with `<` is refused with a message.

### Task 4.2: Cloud door and DocTypes (bpt)

**Files:** Create `bpt/spbe.py`, DocTypes `SPBE`, `Kunjungan SPBE` (child `Langkah Kunjungan`), `Transaksi SPBE`,
`Kendaraan SPBE`, `Perusahaan SPBE`, `Dokumen SPBE`; modify `bpt/replikasi/skema.py` (`REPLIKA` allowlist), `bpt/peran.py`
(scope: Pertamina all, MOR its MOR), `bpt/blokir.py`.

**Interfaces:** `spbe.kirim(versi, kejadian)` copies `mesin.kirim`'s shape: `_jaga` (role `Gate SPBE`, rate limit, SPBE
from `Perangkat Lokasi`), per-item checks, upsert by row `id` (Frappe `name` = the UUID), applied only when incoming
`updated_at` (then `seq`) is newer, savepoint per item, audit line per batch, `utils.publish`-style realtime on the SPBE
doc room.

- [ ] Tests `spbe._check_kirim` (rolled back): idempotent resend; an older update after a newer one leaves the newer
  (Review Focus 4); a payload naming another SPBE is ignored; excluded fields refused `field-asing`; `<` refused.
- [ ] `replikasi.skema._check`, `peran._check`, `leak-hunter`.

### Task 4.3: Data Kendaraan screen and replication

**Files:** Page `data-kendaraan` + `public/js/data_kendaraan.bundle.js`; release `vehicle_data.json` from `SEGERA`
(`.claude/rules/brand.md`); `tools/e2e_salinan.sh` check 11.

- [ ] Tests: the page updates without reload for Pertamina and MOR (doc room, not list realtime); MOR sees only its MOR;
  e2e check 11: a fake SPBE PC posts, the copy holds the visit after one puller round.

## Phase 5: PC Mesin collector (repo agen-lokasi)

### Task 5.1: Station readers and per-cylinder assembly

Blocked on: cylinder identity (decision 2, QR proposed) and each machine's interface. Then: `agen/mesin/stasiun_*.py`
adapters, a `tabung_berjalan` table keyed by QR code, a retest closed at station 18 or at afkir, emitted to the queue in
`mesin.kirim` v1 shape with `id_mesin` = `<pc>:<qr>:<counter>`.

- [ ] Tests: a cylinder through all stations becomes one retest; an afkir at station 4 closes it with its trail cut; a
  QR read twice at one station keeps the latest reading.

## Phase 6: Pilot and load

### Task 6.1: Pilot site and load test

- [ ] Office activation runbook (`docs/runbook-aktivasi.md`): image, `agen aktivasi`, checklist, shipping.
- [ ] Pilot: one SPBE + BPT site for 2 weeks in shadow mode; daily reconciliation shows 0 missing.
- [ ] Load test: 600 PC Mesin at the real rate plus 600 PC SPBE against a staging cloud; p95 `kirim` under 500 ms, no
  `bentrok` above 0.1 %, the copy keeps up within one minute.
