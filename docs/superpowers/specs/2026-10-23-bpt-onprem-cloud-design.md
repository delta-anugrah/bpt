# BPT Hybrid: Cloud for Owners, On-prem for Pertamina (Design)

> Note (Phase 2, site PCs): the machine account text in section 6.7 (and T24) is superseded on the cloud. A cloud
> machine is a site PC added with "Tambah PC" and activated by a one-time code; there is no key rotation through
> `buat_mesin` there (Cabut plus a new PC replaces it). See `.claude/rules/replikasi.md` (Site PCs) and
> `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`.
>
> Note (2026-11-17): the machine path of section 6.7 (and A8, T24, PM, the `Mesin BPT` row in section 7) is REMOVED:
> BPT takes no retest data from bengkel machines. `bpt.mesin.kirim`, `buat_mesin` and `tools/mesin_tiruan.py` are gone;
> role `Mesin BPT` is `PC BPT` (a bengkel PC that only reports: `lapor`, `perpanjang`), PC jenis `Mesin` is `BPT`, the
> device host `mesin.<domain>` is `perangkat.<domain>` with header `X-BPT-Gerbang-Perangkat` and config
> `bpt_perangkat_gerbang`, and `bpt_mesin_batas_harian` is `bpt_retest_batas_harian` (`bpt/retest.py`). The text
> below is kept as the design history.

- **Date:** 2026-10-23
- **Revision:** 1, after the builder review and the security review on the same day. The big changes:
  - a commit-ordered change log replaces the `modified` cursor with its 30-minute overlap;
  - the layer 4 guard moves to `auth_hooks`;
  - delete becomes archive, not permanent deletion;
  - Frappe's built-in OAuth provider is switched off;
  - the gaps in the current app are added in §15.
- **Revision 2:** Abel's answers (2026-10-23): the gaps in the current app are patched right away, delete becomes archive, no deadline.
- **Revision 3 (2026-10-27):** decisions by Abel + Samuel. The big changes:
  - the owner on the cloud gets the full feature set, including seeing their BPT's Alokasi;
  - Pertamina on-prem: BPT Live, Laporan, Alokasi, and its own user management;
  - Alokasi is filled in on-prem and then **pushed from on-prem to the cloud** (§6.6), the only way back;
  - Pertamina accounts exist only on-prem: local accounts managed by the Admin Pertamina, 2FA required; SSO follows later (§7.1);
  - Downtime Entry leaves `REPLIKA`; the Asisten is off on-prem (already decided, no longer a question);
  - machine path: an incoming API on the cloud plus a fake machine that sends sample JSON, so that machine → cloud →
    on-prem can be tested end to end (§6.7).
  Work plans: `docs/superpowers/plans/2026-10-27-bpt-onprem-p3.md` (P3) and
  `docs/superpowers/plans/2026-10-27-bpt-mesin-api.md` (machine path).
- **Branch:** `feat/bpt-onprem-cloud`, branched from `deploy/demo-smagri` (PR #1 is already merged into `main`; PR #5 `feat/alokasi-laporan-paket` from Jesse was merged into this branch on 2026-10-26)
- **Status:** design draft. Built in stages on this branch, replication features are off by default. **Already
  implemented and tested (2026-10-23):** the security fixes for the current app, §15 numbers 1, 7, 9, 10, 11, 12, 13 (on
  this branch, not in a separate PR as first planned); **phase P1 done** (the `bpt_mode` switch, the `REPLIKA` allowlist,
  the on-prem writer `simpan`, `_pindah` raises `modified`); **phase P2 done** (change log and sequencer, initial fill,
  cleanup, the `tarik` endpoint, guard layers 4 and 5, audit log). `ringkasan` and `daftar` moved to P3. **P3 tasks 1-10
  are implemented on branch `feat/bpt-onprem-cloud`** (Downtime Entry leaves `REPLIKA`; endpoints `ringkasan`,
  `daftar`, `ambil`; `periksa`; `arsip`; `terapkan`; the puller; the `cocok` reconciliation; the copy's read-only fence `kunci`, commit 67d6add; accounts per mode and 2FA `akun.py`, T27, task 9; the Admin Pertamina screen `pengguna-pertamina`, T26, task 10: temporary password through a server marker + gate, not Frappe's forced reset; 2FA reset by the Admin Pertamina; Alokasi push on-prem → cloud §6.6, task 11: `sumber.alokasi` + `salinan.dorong_alokasi`, matched per Plant Floor, cloud figures read-only); task 12 done (`salinan._check_alokasi`, `alokasi._check_mode`; DocTypes Arsip Replikasi and Status Replikasi),
  task 13 (two-site e2e: `tools/ca_dev.sh`, `gerbang_dev.py`, `e2e_salinan.sh`; found the AKI error and "< 1,905") done 2026-10-27, task 14 (closing the docs) in progress. Machine path (§6.7) tasks 1-5 done (machine account + token gate, `kirim`, `tools/mesin_tiruan.py`, step 8 in `e2e_salinan.sh`; daily limit per BPT `bpt_mesin_batas_harian`, gate secret required on the cloud). **Accounts on the cloud (§7.2, 2026-10-29) built:** 2FA by OTP required in mode sumber (`wajib_2fa`), `akun.reset_otp` (bench, any account), the owner screen `pengguna-bengkel` (`replikasi/akun_pemilik.py`), check 9 and the cloud `crawl` in `e2e_salinan.sh`. **One-command server setup (`pasang.py`, 2026-10-29) built:** `make setup-cloud` and `make setup-onprem`, `bpt.pasang._check`. Remaining: task 14 and P4. **Update 2026-11-06:** P4 (the nginx mTLS gate) is built and
tested locally (private CA, template and `render.py`, Docker nginx with `uji_gerbang.sh`, e2e through the real nginx, droplet
installer, layer 0 `sumber.saring_gerbang`); only the rollout to the droplet remains (run by Abel with root). **Update 2026-11-14:** integrasi-lokasi Phase 1 adds the device CA (offline root + intermediate) and layer 0 for the host `perangkat.<domain>` (formerly `mesin.<domain>`; `bpt/perangkat_gerbang.py`, key `X-BPT-Gerbang-Perangkat`), see `2026-11-14-kontrak-perangkat-v1.md` and `2026-11-14-kontrak-spbe-v1.md`; not installed on the droplet yet. Remaining P1 and P2 plan: `docs/superpowers/plans/2026-10-23-bpt-onprem-cloud-p1-p2.md`.
- **Note 2026-10-26:** PR #5 (Alokasi, Laporan, Pro/Max package; Jesse 2026-10-22) was merged into this branch. The assumptions
  it affects carry dated notes in §2, §3, §5 and §7; its open questions were answered in revision 3.
- **Request:** Mas Samuel (Jesse), 2026-10-23: owners want the cloud, Pertamina wants on-prem, the security is to be studied,
  "very important".
- **Diagram for the boss:** <https://claude.ai/artifact/HUEHu72uckNr9LwaeJsMky> (private; shows revision 0)

## 1. Why

BPT owners (owner) want the application in the cloud: cheap and no IT team needed. Pertamina wants a server in its own
data center (on-prem). Both must run together without opening Pertamina's network to the internet, without leaking the
owners' business data to Pertamina, and without keeping Pertamina accounts in the cloud. The agreement is not final yet,
so everything is built on a separate branch. The existing code and demo are not disturbed, and the feature is ready when
asked for.

## 2. Goals, non-goals, anti-goals

### Goals

1. The Pertamina on-prem server shows the operational data of all BPTs (BPT Live, Laporan: Dasbor Proses, Rekap Harian,
   Status Stasiun, Retest Tabung and Tabung LPG data) with a delay of at most about 2 minutes under normal conditions.
   Pertamina fills in Alokasi on-prem and manages its own users there. No Asisten (revision 3).
   *Note 2026-10-26, answered in revision 3:* Pertamina has had no station or downtime screens since Jesse 2026-10-22,
   so Downtime Entry is no longer copied. Laporan reads only the fields that are in `REPLIKA`.
1a. Owners and operators of a BPT on the cloud use the full features of their package, and see their BPT's Alokasi, filled in
   by Pertamina on-prem (same delay, about 2 minutes).
1b. Retest data can enter from BPT machines to the cloud through an API, and then be copied on to on-prem without extra
   code in the replication path (§6.7).
2. All connections are opened from the Pertamina side (outbound, HTTPS 443). The cloud can never open a connection into
   Pertamina's network.
3. Only operational data leaves the cloud, through an allowlist per DocType and per field. Owners' business data (stock,
   DO, customer, costs) is never sent.
4. No data is lost or duplicated without being noticed. A cloud that is breached or broken cannot delete Pertamina's copy.
5. Production-grade security. The benchmarks are OWASP ASVS Level 2 and OWASP API Security Top 10 (2023).
6. Resilient to outages. The on-prem server keeps running with the latest data, then resumes by itself from the last point.
7. The sync mechanism holds up to national scale, about 600 BPTs (`.claude/rules/twin.md`).
8. Operable: sync status is visible, there are alarms, logs can be sent to Pertamina's SIEM, and there is a runbook.

### Non-goals (for now)

- Pertamina writing back to the cloud, **except Alokasi** (revision 3, §6.6). There is no other write back.
- Pertamina SSO at this stage. It follows once Pertamina IT is ready; the user management menu stays the same (§7.1).
- Real machine integration. The machine path is built with a fake machine; the protocol and format are aligned with the
  machine vendor once there is one (§6.7).
- Real-time under one second. Per minute is enough.
- Attachment files (images) being copied.
- Multi-region high availability for the cloud.
- Moving old BPT data from other systems. The "store as is" path (§6.3) can be reused for that later.

### Anti-goals (counted as failures even if they work)

- Any inbound port opened on Pertamina's network.
- Owners' business data showing up on Pertamina's server, or Pertamina accounts showing up on the cloud.
- The copy silently differing from the cloud without an alarm, or being deleted because the cloud has a problem.
- The current single-site setup (demo, `bpt.localhost`) changing behavior, except for the security fixes in §12 P1.
- An error dialog on a screen in use, or `boot` failing (Jesse's rule 2026-10-21, `.claude/rules/blokir.md`).

## 3. Assumptions and open questions

| # | Assumption of this design | If it turns out wrong |
| --- | --- | --- |
| A1 | Pertamina only needs a copy of the operational data (question 1 to Pertamina) | The direction of the data changes, see §13 |
| A2 | Pertamina's only input back to the BPT is Alokasi (revision 3; before: none at all) | Other input follows the same pattern as §6.6: push from on-prem, narrow field allowlist, audited |
| A3 | Pertamina accounts are local at first (managed by the Admin Pertamina, 2FA required). SSO later uses OIDC or LDAP | SAML needs an extra app or an identity broker, §13 |
| A4 | The cloud and on-prem servers are chosen and set up by our team (Abel 2026-10-23) | - |
| A5 | One on-prem server for central Pertamina. MOR users log in to the same server and only see their MOR | One copy per MOR is enough through configuration, the source is the same |
| A6 | The early stage (pilot) is under 20 BPTs; server sizing is decided at the deal (P8) | The mechanism is already designed up to about 600 BPTs |
| A7 | Deleting on the cloud does not delete Pertamina's copy; the data goes to an archive and is permanently deleted only if the Pertamina admin agrees (decided by Abel 2026-10-23 for now; confirmed again at the contract) | If the copy must follow deletions, the archive is replaced by automatic deletion for corrections only, still with the limit in §6.3 |
| A8 | BPT machines can later send HTTPS + JSON with a token per machine (revision 3) | If a machine can only do files or another protocol (Modbus, OPC UA), install a small gateway at the BPT that translates to the same API, §6.7 |

*Note A2, 2026-10-26, answered in revision 3:* Alokasi Tabung is filled in by Pertamina on-prem and read by the owner/operator
on the cloud for their own BPT only. On-prem pushes its two fields (`alokasi_harian`, `annealing`) to the cloud through the same
mTLS channel, still an outbound connection from Pertamina (§6.6). The list of registered BPTs (`bpt/terdaftar.json`) still
ships in the image: the cloud uses it to create Alokasi rows, and on the cloud only a System Manager can read it
(`alokasi.terdaftar_terlihat`), because Pertamina users do not exist on the cloud.

## 4. Architecture

```text
 BPT (owner, operator)                        CLOUD KITA (data center Indonesia)
 browser --HTTPS + 2FA-->  app.<domain>  -->  Aplikasi BPT (bpt_mode = sumber)  <-- DB + Log Replikasi
   (cookie saja; header Authorization ditolak)       ^              ^
 PC BPT/SPBE --HTTPS + mTLS + token--> perangkat.<domain> --+        | hanya bpt.replikasi.sumber.METODE
   (server block sendiri: 4 path perangkat/spbe, rate limit; dulu mesin.<domain>) | (tarik, ringkasan, daftar, ambil, alokasi)
                           replikasi.<domain>  (server block sendiri: mTLS, daftar IP, gerbang, rate limit)
                                                                    ^
 ---------------------------- internet -----------------------------+---------------------
                                                                    | HTTPS 443, dibuka dari dalam
 PERTAMINA (on-prem)    firewall/proxy: keluar hanya ke replikasi.<domain>, tanpa SSL inspection
                                                                    |
                        Pengambil data (tiap menit): tarik --> DB salinan + arsip --> Aplikasi BPT (bpt_mode = salinan)
                                                     dorong Alokasi <-- Alokasi Tabung       ^
                                  User Pertamina (pusat, MOR, Admin Pertamina) -- akun lokal + 2FA, intranet
```

**Update 2026-12-20 (Abel, OTP per role):** the "+ 2FA" on the cloud's browser line now holds for Administrator and
System Manager always, and for every other role only where its Setelan Akses `otp` switch is on (off by default;
`akun.perlu_otp`). The other roles sign in by password alone, still only through the password POST of
`/api/method/login`. The on-prem line is unchanged: 2FA for every account on the copy.

**Note 2026-11-06 (P4, demo droplet):** the replication gate on the droplet runs on **port 8443**, not 443 (443 is
shared with the sawit vhost), with the name `sinkron-bpt.smagri.id`, not `replikasi.<domain>`. That name is suggested
without a public DNS record: one line in the on-prem laptop's `/etc/hosts` (optionally a Cloudflare DNS only record, which exposes
the droplet's IP). The on-prem egress becomes `sinkron-bpt.smagri.id:8443`. Details: `deploy/droplet/README.md`, Gerbang replikasi
(P4).

- One and the same image (`ghcr.io/delta-anugrah/bpt:vX.Y.Z`) for three modes, chosen through the site config `bpt_mode`:
  - not set: **tunggal**, the current behavior;
  - `sumber`: the cloud, writes the change log and provides the replication endpoints;
  - `salinan`: on-prem, read-only, runs the data puller.
- New code in the package `bpt/replikasi/` (names may be changed by the builder): `skema.py` (the `REPLIKA` permission table), `log.py`,
  `simpan.py`, `sumber.py`, `salinan.py`, `cocok.py`, and `auth.py` (`auth_hooks`). Each has a `_check()`
  following `.claude/rules/code-style.md`.

## 5. Data that is copied (allowlist)

The rule: **what is not listed is not sent**. The `REPLIKA` table is the single source of truth for both sides.

| DocType | Fields sent | Deliberately not sent |
| --- | --- | --- |
| Workstation Type | `workstation_type`, `description` | `hour_rate`, `workstation_costs` (costs) |
| Plant Floor | `floor_name`, `company` (only its name as text), `bpt_kode`, `bpt_jenis` (BPT or SPBE, Jesse 2026-10-30), `bpt_kota`, `bpt_wilayah`, `bpt_target_harian`, `bpt_operator_keliling`, `bpt_data_contoh`, `bpt_lintang`, `bpt_bujur`, `bpt_mor`, `bpt_nonaktif` (workshop deactivated, Bengkel Baru 2026-11-06) | `warehouse` (stock) |
| Workstation | `workstation_name`, `workstation_type`, `plant_floor`, `status`, `production_capacity`, `bpt_stasiun`, `bpt_kunci` (the station's role in the twin, Jesse 2026-10-29), `bpt_jumlah_operator`, `bpt_mati_sejak` | `hour_rate`, `workstation_costs`, `working_hours`, `holiday_list`, `warehouse`, `on_status_image`, `off_status_image` (files), `disabled`, `description` (free text), `total_working_hours` |
| Tabung LPG | `tabung_code`, `kode_pabrikan`, `no_seri`, `tahun_pembuatan`, `berat_tertulis`, `status`, `retest_terakhir`, `bpt_terakhir`, `retest_berikutnya`, `jumlah_retest` | `do_terakhir` (permlevel 1, DO data) |
| Retest Tabung | all its operational fields (`tabung` through `torsi_valve`), the four `kamera_*` fields from the station 12 camera read (`kamera_status`, `kamera_no_seri`, `kamera_produksi`, `kamera_cocok`) and the child `jejak_proses` | `id_mesin` (idempotency key of the machine path, §6.7; `REPLIKA` `tidak`), `foto_kamera` (the station 12 camera's panorama photo file on the cloud; `tidak` until photo replication is built, Abel 2026-11-15), `kamera_yakin` (nexio's confidence, internal, Abel 2026-11-17) |
| Jejak Proses Tabung (child) | `idx`, `langkah`, `stasiun`, `waktu`, `sumber`, `hasil`, `status`, `bukti` | - |

- For all DocTypes: `name`, `creation`, `modified`, `docstatus`, and `idx` are sent too.
- `Plant Floor.bpt_jenis` (BPT or SPBE, added 2026-10-30) is sent too. BPT screens (BPT Live, the map, Alokasi,
  Laporan) show only `bpt_jenis` = BPT (`peran.BPT`). If it is not sent, the copy fills in its default (BPT),
  and an SPBE that gets copied would show up as a BPT.
- `owner` and `modified_by` hold cloud user e-mails (personal data), so they are **not** sent. On-prem both are filled with
  the local replication user. `_comments`, `_assign`, `_liked_by`, `_user_tags`, `_seen` are not sent either.
- Never copied: User, Has Role, User Permission, Company, Warehouse, Item, all stock documents, Delivery Note,
  Customer, File, Comment, Version, Communication, any log, and settings. Downtime Entry is no longer copied either
  (revision 3: nobody reads it on-prem; `Workstation.bpt_mati_sejak` is still copied, so BPT Live still
  shows stopped stations). Alokasi Tabung is not in `REPLIKA`: its direction is reversed, on-prem to the cloud (§6.6).
- The query endpoints are **generated from `REPLIKA`**, never written by hand and with no `select *`. Frappe's permlevel
  permissions do not apply in raw SQL, so `REPLIKA` is the only fence. `_check` compares the response keys with
  `REPLIKA` and fails if there are extra keys. Forbidden fields (`do_terakhir`, `warehouse`, costs, `owner`,
  `modified_by`, `_comments`, and others) are checked to never appear.
- `bukti` (Jejak) holds the camera photo file name at steps 8 and 12 (`IMG-SMD-...-08-...jpg`). The text is copied as a
  name only; the file itself is not (non-goal).
- The new field `Retest Tabung.id_mesin` (idempotency key of the machine path, §6.7) goes into `tidak`: on-prem does not use it.
- The field `Retest Tabung.foto_kamera` (station 12 camera photo, demo 2026-11-16) also goes into `tidak`: its URL points to a file that does not exist on-prem. The four `kamera_*` fields are sent; `kamera_yakin` is also `tidak` (internal). The DocType Baca Kamera (the camera's second-reader log, `bpt/baca_manual.py`) is not replicated.
- Old log rows for Downtime Entry that still exist on the cloud are skipped by `tarik` (DocTypes outside `REPLIKA` have been
  skipped since P2). There is no on-prem site yet, so there is no copy of Downtime Entry to clean up.

## 6. How the sync works

### 6.1 Change log on the cloud (`bpt.replikasi.log`)

- Append-only table `Log Replikasi` (a DocType without a screen, `autoname: autoincrement`, written by hand following
  `.claude/rules/frappe-json.md`). Its contents: number, `urutan` (empty when written), `ref_doctype`, `nama`, `jenis` (`simpan`,
  `hapus`, `ganti_nama`, `gabung`), `nama_lama`, and time. Filled only in mode sumber.
- The log row is written **in the same transaction** as the change itself:
  - through a single doc_events `"*"` (only DocTypes in `REPLIKA`, only mode sumber): `on_change`, `after_delete`, and
    `after_rename`. In Frappe 2231252 `on_change` also runs on insert and `doc.db_set`, and `after_delete` still
    runs when `on_trash` is skipped; `"*"` makes `REPLIKA` the only list. (The revision 2 spec wrote
    `after_insert`, `on_update`, `on_trash`, `after_rename` per DocType.) A rename with merge is recorded as `gabung`;
  - explicitly in the paths that bypass hooks (`log.catat`/`catat_banyak`): `pengiriman._pindah` (raw SQL),
    the bulk insert in `seed_demo` and `deploy/droplet/seed_panjang.py`, and `setup.isi_proses_contoh` (`bulk_update`,
    2026-10-26);
  - changes to child rows (Jejak) are recorded through their parent.
- New code must not write to a `REPLIKA` table without recording a log: raw SQL, `frappe.db.set_value`/`delete`/
  `bulk_insert`/`bulk_update` (DocType name as text or a variable), `_bulk` and `frappe.qb.update`. This is guarded by
  `log._check`, which scans `bpt/**/*.py` and `deploy/**/*.py`; what is safe goes into `log.TULIS_TERCATAT` with its
  reason.
- **Sequencer.** At the start of every `tarik`, under a named database lock (`GET_LOCK`), rows that are committed and do not
  yet have a `urutan` are numbered in sequence by their own number. Rows from uncommitted transactions are not yet
  visible, so they get a larger number later. The result is no missed changes, no big overlap window and no dependence on
  the clock. The sequencer uses only the primary key (no range scan that waits on open transactions), uses
  `GET_LOCK(..., 0)` (busy means return without waiting), and an explicit commit at the start of `tarik`
  (the GET is rolled back at the end, the numbers must already be committed).
- Why not the `modified` cursor (revision 0): at 600 BPTs x 1,450 retests per day, a 30-minute overlap window holds
  about 48 thousand retests that are resent every minute. Besides, writes with a backwards `modified` (shifted clock,
  `update_modified=False`, raw SQL) are lost permanently.
- The log is cleaned up after 30 days, but only below the cursor already confirmed by on-prem (the cursor sent by on-prem
  on its next request). If on-prem is down for more than 30 days, run a full resync (§6.5).
  The confirmed cursor is kept in Redis (`bpt_replikasi_kursor:<user>`), not the DB: `frappe.db.set_default`
  clears the whole site cache and the cursor is written every minute. If Redis is empty, the cleanup only waits until the
  next pull. The cleanup never deletes the row with the latest number, so `urutan` does not go backwards, and
  only deletes rows BELOW the lowest confirmed cursor (`urutan < kursor`): the row at that cursor stays
  because `tarik` checks the cursor's `tanda` against it (§6.2).
- `log.isi_awal()` (mode sumber only) records `simpan` for all records that already exist when the cloud enters
  mode sumber, so the on-prem initial load (§6.5) only needs `tarik`.

### 6.2 Cloud: read-only endpoints (`bpt.replikasi.sumber`)

- `tarik(versi, kursor, batas, tanda)`, `GET`:
  - runs the sequencer, then reads the log with `urutan > kursor`, ordered by `urutan`;
  - merges rows that point to the same document, then fetches the document's current state (columns from
    `REPLIKA`);
  - documents that no longer exist are sent as `hapus`, and `ganti_nama` carries the old and the new name;
  - `batas` (log rows) defaults to 500, maximum 1000; the page also carries the current rows its rows link to (`_lengkapi`, 2026-11-30), and a page over 1000 records is built again from fewer log rows;
  - the response holds `versi`, `waktu_server`, `rekaman`, `hapus`, `ganti_nama`, `urutan_terakhir`, `tanda`, and
    `ada_lagi`, and is gzipped;
  - `tanda` is the fingerprint of the log row at `urutan_terakhir`: `<name>:<creation down to the microsecond>` (`log.tanda`).
    On-prem stores it next to the cursor (`Status Replikasi.tanda_kursor`) and sends it back in every `tarik`
    (also the `cocokkan` probe). Cursor 0 has no tanda.
- `ringkasan(versi, dari, sampai)`, `daftar(versi, doctype, partisi)` and `ambil(versi, doctype, nama)` are used for
  reconciliation (§6.4), built in P3 together with their user (the cost is measured in P4). `alokasi` (POST) receives Alokasi from
  on-prem (§6.6). All go through the same guard; `METODE` in P3 becomes those five methods.
- `tarik` rejects a `kursor` greater than the source's last number (417 "Kursor di depan sumber"): a sign the cloud
  was restored from an old backup, on-prem must alarm and do a full resync. Checked before the cursor is confirmed.
- That check alone loses a race: a restored cloud continues numbering from its old maximum, so if it has already numbered
  past on-prem's cursor before on-prem pulls, the cursor is accepted and the rows in between are silently missed (final
  review I4). Therefore `kursor > 0` must carry a `tanda` exactly equal to the fingerprint of the log row at `urutan = kursor`
  now. If that row is gone (above the purge line) or its fingerprint differs (a restore reuses an autoincrement name with another
  `creation`) → 417 "Kursor di depan sumber" as well, audit `kursor_tanda`. On-prem stops (stage Berhenti,
  reason `kursor-di-depan`) until our team recovers it.
- `tarik` also rejects a `kursor` below the purge line (417 "Kursor terlalu lama"): `kursor < lowest urutan - 1`,
  or `kursor > 0` whose own row has already been purged (its tanda cannot be checked). The rows after that cursor
  were already deleted by `bersihkan`, so the page would silently have a hole. This happens if a new client is added after the first
  purge, or on-prem is restored to an old cursor.
- Recovery for both (bench, our team): on the cloud `log.tanda_kursor` (cursor K and the tanda T of the newest row), then
  `log.isi_awal`; on on-prem `salinan.setel_kursor(K, T)` (System Manager, mode salinan, audited, clears the
  Berhenti status). The next pull carries all records from K. For a restored cloud, back up the copy first:
  RTB names reused by the new timeline overwrite old records in the copy.

**Endpoint guard.** All layers must pass. Failing means rejected. The order, from outside to inside:

| Layer | Where | Contents |
| --- | --- | --- |
| 1 | Cloud firewall | Port 443 `replikasi.<domain>` is open only to Pertamina's outbound IPs |
| 2 | nginx: its own server block and file (not the shared nginx file) | TLS 1.3 only; `ssl_verify_client on` with our private CA and CRL; `allow` Pertamina's IPs; an exact `location =` for each of the five methods in `sumber.METODE`: `tarik`, `ringkasan`, `daftar`, `ambil`, `alokasi` (allowlist, not denylist, so `oauth2`, `upload_file`, `ping`, and other paths never reach the app); `limit_req`; small body; short timeouts |
| 3 | nginx to app | nginx **overwrites** `X-BPT-Gerbang` (shared secret), `X-BPT-Sertifikat` (`$ssl_client_escaped_cert`), and `X-BPT-IP` (`$remote_addr`), then empties `X-Forwarded-For`. The main vhost strips `X-BPT-*` headers, overwrites `X-Forwarded-For` with `$remote_addr` (does not append), rejects the replication endpoint paths (`replikasi.sumber`; Desk's own `replikasi.akun`/`akun_pemilik` pass, 2026-12-02), and rejects the `Authorization` header (the owner's browser uses cookies) |
| 4 | App, `auth_hooks` | Runs inside `validate_auth`, after an API key or bearer has become a user. (a) Login through the `Authorization` header (token, bearer, Basic) is accepted only for Administrator/System Manager and the replication user on the cloud; on the copy (and in an unknown mode) it is refused for everyone, Administrator too. Other users are refused (`replikasi.auth.saring_token`), with an audit line limited to one per user per minute. This also closes gap §15 number 9 in the current app. (b) The replication user may only call `sumber.METODE` (`tarik`, `ringkasan`, `daftar`, `ambil`, `alokasi`), judged with `blokir.panggilan()` |
| 5 | Start of every endpoint function | `bpt_mode == "sumber"`; the gate is checked in constant time; the client certificate's SHA-256 (PEM unescaped, then its DER hashed) must match the fingerprint registered **for that user**, so a leaked API key is useless without its paired certificate; the IP (`X-BPT-IP`) must be in that client's network in `bpt_replikasi_klien`; role `Replikasi BPT`; its own rate limit in Redis per certificate fingerprint; parameters validated |
| 0 (2026-11-06) | App, `before_request` (`sumber.saring_gerbang`, right after `tembolok.pasang`) | Added after the P4 leak hunt (R1): Frappe runs the `cmd` field and resumes the session from the `sid` field (in the query or body) before looking at the path, and before the user is known, so an allowed gate path could run an allow_guest method as Guest or any method as a Desk user. A request that carries `X-BPT-Gerbang`, uses a gate path, or calls a `METODE` method by any spelling must have: mode sumber, the gate secret (constant time; a broken config refuses), exactly the gate path, no `cmd`, no `sid` or session cookie, a Guest session, and `blokir.panggilan()` equal to that path's method |

**Note 2026-11-06 (P4) for layers 1-3:** layer 1 on the droplet is port **8443** `sinkron-bpt.smagri.id` (see the
note under the diagram). Layer 2 did not become "its own file": sawit's rule is one file for all domains, so bpt
writes one managed region (`# >>> bpt` ... `# <<< bpt`) in the shared `smagri.conf` plus an include in `/etc/nginx/bpt/`,
and `deploy/droplet/nginx_bpt.py` proves that every byte belonging to sawit stays identical on every write. "Short timeouts"
became `proxy_read_timeout 120s` (`ambil` and `ringkasan` can take long; the app's own budget is 30 seconds). Each
`location =` is also limited to one HTTP method (`limit_except`: GET for `tarik`, `ringkasan`, `daftar`, `ambil`;
POST for `alokasi`) and rejects the query fields `cmd`/`sid` (404); the body is not visible to nginx, so that is layer 0's job.

The reasons for these layers, from the Frappe code in use:

- Frappe runs all `before_request` hooks inside `init_request`, **before** `validate_auth` turns an API key or
  bearer into a user (`frappe/app.py`). At `before_request` time, a token request is still considered Guest. That is why
  the layer 4 guard must be in `auth_hooks`.
- API key login (`frappe.auth.validate_api_key_secret`) does not apply `User.restrict_ip`.
- `frappe.local.request_ip` is taken from the first entry of `X-Forwarded-For`, which a client can forge. So the IP is checked
  from the header overwritten by nginx.
- `frappe.rate_limiter.rate_limit` needs a form field or the IP as its identity, and the IP can be forged. That is why
  the rate limit is built separately, keyed by certificate fingerprint.
- The API secret is compared with `==` (not constant time). This is only acceptable because layers 1 to 3 and
  the certificate binding are tested end to end in P4.

**OAuth.** Frappe's built-in OAuth provider (`frappe.integrations.oauth2.*`, all `allow_guest`, with dynamic client
registration on by default) is switched off in all modes:

- `enable_dynamic_client_registration = 0` is set through `ensure_setup` (and `replikasi.auth._check` proves registration is refused as Guest);
- its endpoints are blocked by `blokir`. The pattern must be exactly `frappe.integrations.oauth2.`, because the module
  `frappe.integrations.oauth2_logins` is used by SSO and must not be blocked along with it.

BPT is never an OAuth provider. On-prem SSO uses a Social Login Key, that is BPT as a client, so it is
not affected.

The replication user is a Website User with a single role (`Replikasi BPT`), no Desk access and no DocType permissions at all.
Its API key is created specially (`sumber.buat_klien`), with no password at all (spec revision 2: a random password that is not
stored; the effect is the same, and layer 4 rejects that user's cookie session). Its certificate fingerprint and IPs are registered per user in
a single config key `bpt_replikasi_klien` (`{email: {"sidik": [sha256 hex], "ip": [CIDR]}}`), not a flat
`bpt_replikasi_ip`, because each copy (central, MOR) has its own IPs. Errors
are answered generically (a code and request id); the details only go in the server log.

### 6.3 On-prem: the data puller (`bpt.replikasi.salinan`)

- **Schedule:** `scheduler_events["cron"]["* * * * *"]`, runs only if `bpt_mode == "salinan"`. There is a lock
  so that no two rounds run at once. One round is limited to about 50 seconds, with a limit on the number of pages.
  `ada_lagi` is only a hint.
- **HTTP client:**
  - the client certificate and its key;
  - `verify` only against our private CA, not public CAs;
  - connect timeout 10 seconds and read 60 seconds;
  - no redirects and with a response size limit;
  - supports an HTTPS proxy (CONNECT) if Pertamina's network requires it;
  - header `Authorization: token <key>:<secret>`.
- **Its own cursor.** On-prem computes its cursor from the largest `urutan` actually stored. An `urutan`
  that goes backwards or jumps oddly is rejected.
- **Full validation before writing.** This is the defense if the cloud is breached, because store as is never
  runs `validate`:
  - the DocType must be in `REPLIKA`;
  - fields outside the allowlist are dropped and logged, so a newer cloud stays compatible;
  - types and lengths are checked; a Select value must be one of its field's options in the local meta;
  - the `name` pattern per DocType is checked (for example `RTB-\d{7,12}`: the autoname series grows past 7 digits), and a name must not contain `` < > " ' & ` ``;
  - `bukti` must be empty or match the pattern `IMG-...jpg`;
  - a Link target must exist locally or arrive in the same page (otherwise the page is deferred);
  - the number of child rows is limited;
  - one violation makes one page rejected whole, with no half-written writes, and triggers an alarm.
- **Store as is** (`bpt.replikasi.simpan`):
  - upsert with a parameterized query, only into the tables and columns in `REPLIKA`;
  - child rows are replaced whole per parent;
  - `creation` and `modified` from the cloud are kept (a tested invariant), while `owner` and `modified_by`
    are filled with the local replication user;
  - the cursor is written in the same transaction, so progress is atomic.
- Storing does not call controllers or doc_events, because these two side effects would be wrong:
  - `RetestTabung.after_insert` adds to `Tabung LPG.jumlah_retest` and changes the status (so doubled and wrong);
  - Workstation `on_update` runs `utils.workstation_changed` then `catat_downtime` (duplicate Downtime Entry), and also
    `peran.ubah`.
- **Rename.** Both names match the pattern. Never uses merge: the cloud refuses a merge of a `REPLIKA` record outside
  mode tunggal (`before_rename`, `log.tolak_gabung`), and on-prem still refuses `gabung` rows. An old name that does not
  exist in the copy is skipped. If the new name is held by another row in the copy (the cloud deletes B then renames A → B
  between two pulls, or `cocokkan` already inserted B before its rename arrived), that row is archived first (counted
  by the archive brake), then the rename runs; the page carries B's current content. The rename runs with
  `frappe.flags.bpt_replikasi = True` so local Links change along with it.
- **Delete becomes archive.** Data deleted on the cloud is moved to the on-prem archive table (full content, can be restored)
  and leaves the view. Permanent deletion only through approval by the Pertamina admin (A7). If one round would
  archive more than the limit (more than 100 rows per page, or a day's total of more than 5 % of the rows of one
  DocType; up to 2 rows per day always pass, so that one ordinary delete at pilot scale, say 1 of 18 stations,
  does not stop it, but small pages cannot empty a small table; the percentage base = the smaller of the
  number of rows of that DocType recorded on the first page of that day, applied or held, before that page's upsert,
  stored in `arsip_harian.awal`, and its current row count, so an upsert cannot raise it), the round stops without
  applying anything and a critical alarm fires. Manual decision: `arsip.setujui(doctype, jumlah)` (bench, System
  Manager, audited, only for a stop caused by that DocType's archive brake) allows that held page only
  (same cursor and the same delete/rename content fingerprint) to archive up to `jumlah` rows; an applied page
  uses up its permission.
- **After commit:**
  - clear the cache of changed documents;
  - run `peran.sinkron()` and `alokasi.sinkron()` if any Plant Floor or Workstation changed (MOR user
    permissions depend on `Plant Floor.bpt_mor` and its stations; the Alokasi Tabung row of a new or moved BPT follows);
  - call `utils.publish(plant_floor)` once per changed BPT, so BPT Live moves.
- **On failure:** retry with a growing delay (1, 2, 4, up to a maximum of 15 minutes, with jitter). The status is kept
  in a Single DocType (say `Status Replikasi`): last success, last error, cursor, delay, and counts.
- **If the connection drops:** nothing changes locally. The badge in BPT Live shows the time of the last data, and an alarm
  fires after the limit.

### 6.4 Reconciliation (`bpt.replikasi.cocok`)

- `ringkasan` on the cloud computes the count and a **content hash** (the values of all `REPLIKA` fields, not only
  `modified`) per partition. That way a change that does not raise `modified` is still noticed. The hash is computed in MariaDB, exactly the same on
  both sides (revision 3): `BIT_XOR` of the first 64 bits of `MD5(CONCAT_WS(0x1f, columns...))` per row, so row order
  does not matter and no data is pulled into Python. The partitions:
  - per (BPT, date) for Retest Tabung, with Jejak rows counted along with their parent;
  - per bucket `CRC32(name) % 64` for Tabung LPG;
  - per BPT for Workstation;
  - total for Plant Floor and Workstation Type.
- `daftar` sends the name and hash per row of one partition; `ambil` sends the current state of the requested names (the shape of
  `skema.baca`, at most 500 names). Missing or different rows are fetched through `ambil` and then written with `simpan`.
- On-prem reconciles the last 35 days every night, and **all partitions** once a week. The cost is measured in P4.
- Data missing or different in the copy is repaired automatically (upsert). Data that is **extra** in the copy is never
  deleted automatically. It is recorded in the report, triggers an alarm, and is decided manually (archive).
- If the cloud suddenly has far less data than the copy, that is treated as a sign of disruption or attack,
  not a reason to repair. Reconciliation stops and a critical alarm fires. This also applies after the cloud is restored
  from an old backup.

### 6.5 Initial load

- Cloud side: `log.isi_awal()` records all existing records, so the initial load only needs `tarik` from cursor 0.
- Pilot scale: a manual command (`bench execute bpt.replikasi.salinan.muat_awal`) through the same endpoint with
  larger pages. Commit per page because of Frappe's 200,000-write guard (like
  `deploy/droplet/seed_panjang.py`), and it can be resumed if interrupted.
- Large history (national scale): an export file from the cloud, encrypted and signed, sent through an approved path,
  then imported on-prem through the same validation. After that regular sync continues from the `urutan`
  recorded in the export file.

### 6.6 Alokasi: on-prem pushes to the cloud (revision 3)

The only data that flows back. The connection direction is still from inside Pertamina (goal 2), through the same channel and guard
as `tarik`.

- **Data owner.** On-prem. On the cloud, `alokasi_harian` and `annealing` are read-only for all users, System
  Manager included: a Property Setter `read_only` in mode sumber (so the screen never shows an error dialog), with
  Alokasi Tabung's `validate` as the last fence unless `frappe.flags.bpt_replikasi`. `alokasi.contoh()` is refused in
  mode sumber. Alokasi rows are still created by each side on its own (`alokasi.sinkron`), with the same name (the BPT's
  name).
- **What is sent** is only `plant_floor` (the BPT), `alokasi_harian`, `annealing`, and `diubah` (`modified` of the
  on-prem row). The cloud matches rows through their `plant_floor` link, not the row name (a renamed BPT's row keeps its
  old name, which can differ per side; task 11 fix round 1). Rows of registered BPTs with no Plant Floor are not
  sent: their figures stay on-prem. `mor` is derived on each side from its Plant Floor. `owner`/`modified_by` are not
  sent.
- **When.** At the end of each puller round: rows whose `modified` is `>=` the last watermark accepted by the
  cloud (`Status Replikasi.alokasi_terkirim`), and once a day all rows (covers the case of the cloud being restored from an old
  backup). At most 1000 rows per call.
- **On the cloud** (`sumber.alokasi`, POST, `METODE`): guard layers 1 to 5; full validation first (version, row count,
  `alokasi_harian` an integer 0 to 100,000, `annealing` 0 or 1, `diubah` a datetime no more than 5
  minutes ahead of the server clock); one violation rejects the whole call. Rows are applied only if `diubah` is newer
  than the stored `Alokasi Tabung.diubah_salinan`, so a resend or a late arrival does not overwrite
  something newer. A Plant Floor with no row on the cloud is skipped and returned; on-prem marks it in
  `Status Replikasi.alasan` (`alokasi-tidak-ada`) until the next full push finds everything. Response: counts accepted, skipped, missing.
  One audit line per call.
- Alokasi Tabung is not in `REPLIKA`, so there is no change log for it on the cloud. Writes on the cloud use
  `frappe.db.set_value(..., update_modified=False)` and go into `log.TULIS_TERCATAT` with that reason.

### 6.7 Machine path: BPT machine → cloud (revision 3; REMOVED 2026-11-17, history)

A machine at the BPT sends retest results to the cloud. Once it becomes a Retest Tabung on the cloud, the change is recorded in the log
(ordinary doc_events) and gets pulled on-prem, without extra code in the replication path. Real machines do not exist yet, so
the API is built now and tested with a fake machine.

- **Endpoint:** `bpt.mesin.kirim` (POST, JSON), only in mode tunggal and sumber, and only if the site config
  `bpt_mesin = 1`. Mode salinan always refuses.
- **Machine account:** one Website User per machine, role `Mesin BPT`, no password and no Desk, API key created by
  `mesin.buat_mesin(plant_floor, nama, keluar)` (the `sumber.buat_klien` pattern: rotation = old key dies, file 0600). The BPT is
  stored in `User.bpt_mesin_bpt` (permlevel 1). **The BPT is taken from the account, never from the contents of the submission**, so
  a machine of one BPT cannot write another BPT's data.
- **Token gate** (`auth.saring_token`): a user with role `Mesin BPT` may only call `mesin.METODE`, through a
  `token` header that is exactly its own `key:secret`, without a cookie session. The pattern is the same as layer 4b for the replication user.
- **Transport:** its own hostname `mesin.<domain>` with a server block that only forwards that endpoint's path, TLS 1.2+,
  `limit_req`, body at most 1 MB. The main vhost still rejects the `Authorization` header. mTLS per machine and an IP list per
  BPT are decided when the machine vendor is clear (§14); the code already provides an optional IP list per machine.
- **Submission contents (version 1):** `{"versi": 1, "retest": [...]}` (POST JSON), 1 to 200 retests, body at most
  1 MB. Each retest is a flat object with keys: `id_mesin` (unique per event on that machine, `[A-Za-z0-9._:-]`, 1-64
  characters), `waktu_baca` (ISO 8601 **required with a time zone**, for example `2026-10-27T08:15:00+07:00`; at most 30 days
  ago, at most 5 minutes ahead of the cloud clock), `kelas` (`R1`-`R4`), cylinder data `kode` (`[A-Za-z0-9][A-Za-z0-9._-]`,
  1-64), `kode_pabrikan`, `no_seri` (all three required), `tahun_pembuatan` (1970-this year), `berat_tertulis` (4-6 kg, copied
  to the new Tabung and to the retest), measured results `gas_dibuang` (0-3 kg), `bocor_awal`, `valve_diganti`, `stempel_terbaca`
  (`true`/`false`/0/1), `p1` (1-100) and `p2` (0-100, `p2 <= p1`; integers; both filled, or both empty
  only for R2 or `bocor_awal`), `tebal_plat` (0-5 mm), `berat_aktual` (3-7 kg), `tebal_cat` (0-500 µm, integer),
  `torsi_valve` (0-30 Nm), `kode_stempel`, and `jejak` (0-18 rows: `langkah` 1-18 unique, `waktu` `HH:MM:SS`, `hasil`,
  `status` `Lulus`/`Gagal`, `bukti` `IMG-<letters/digits/->.jpg` or empty). JSON types must be exact: numbers are not
  strings, `true` is not a number, `35.0` is not an integer, NaN/Infinity are rejected. Text at most 140 characters without
  `` < > " ' & `` and without control characters. A measured result that does not exist may be left empty (`null` or not sent).
  The keys `plant_floor` and `bpt` are ignored. Other keys unknown to this version are rejected (`field-asing`); later versions
  may add keys (for example a seal per retest).
- **On the cloud:** validation of type and range per field; derived values (status, afkir reason, plate, PAS lane, final weight,
  expansion percentage, date, retest_ke, source; in the trail `stasiun` and `sumber`) are **not accepted from the machine**
  (`field-turunan`), they are computed by the controller `RetestTabung.validate` with the rules of `bpt/rbs.py`. `plant_floor` from the account,
  `source = "Mesin"`, `retest_ke` from the cylinder's retest count + 1, the Jejak station name from that BPT's Workstation. Retests
  are processed in `waktu_baca` order (a re-retest of the same cylinder that day gets `retest_ke` 1 then 2), the answer stays in
  submission order. A Tabung LPG is created if it does not exist; an existing cylinder is only accepted if its last BPT is this account's BPT
  or its status is `Beredar` (else `tabung-bpt-lain`), its identity data is never overwritten, and the link to another BPT's DO
  is removed. One retest, one savepoint: a failed retest is rejected by itself without leftovers, the rest still go in.
- **Idempotency:** `Retest Tabung.id_mesin` is unique (`<machine account>:<id_mesin>`, `id_mesin` at most 64 characters). The same resubmission is answered `sudah`
  with the name of the existing retest, no duplicate (also if two identical submissions arrive at once). A machine may resend
  until it gets an answer. `id_mesin` is compared case-insensitively.
- **Answer:** HTTP 200 `{"versi": 1, "id": "<request id>", "hasil": [...]}`, per retest `{"id_mesin", "hasil":
  "baru" | "sudah" | "tolak", "nama" | "alasan"}` (`id_mesin` `null` if the shape is wrong). Reasons are short
  codes, never a traceback or content: `<field>-tipe`, `<field>-rentang`, `<field>-wajib` (for example `p1-rentang`,
  `waktu_baca-tipe`, `kode-wajib`), `field-turunan`, `field-asing`, `kelas-annealing` (R4 at a BPT without annealing),
  `langkah-rentang`, `id_mesin-ganda` (same twice in one submission), `id_mesin-bentrok` (differs only in upper/lower
  case from a stored one), `tabung-bpt-lain`, `bentrok` (simultaneous collision, resend), `validasi`.
  One submission is rejected whole: 417 "Parameter tidak valid. ID <id>" (wrong submission shape), 429 (call limit),
  403 "Ditolak. ID <id>" (gate). 417 "Gagal memproses. ID <id>" (unexpected error): only the retest being
  written is rolled back; earlier retests were already committed one by one and stay stored, a resend answers
  `sudah` for them. Deadlocks are retried per retest (`TRIES` 4 attempts), then `bentrok`. The `galat` audit line
  holds `baru=<n>` (already stored) and its code (the class name, or `indeks` for MariaDB 1176: index not
  yet created by migrate).
- **Limits:** a Redis rate limit per machine account (`BATAS_PANGGIL_MESIN` 60 per 60 seconds, config
  `bpt_mesin_batas_panggil`) before anything is written, one audit line per submission in `logs/bpt.mesin.log` (account,
  BPT, count per result, duration; never the retest content).
- **Fake machine:** `tools/mesin_tiruan.py`, plain Python with no dependencies, reads a `key:secret` file, generates
  sample retests with a spread like `seed_demo`, sends once or continuously with a delay, and resends
  part of the submissions to prove idempotency.
- **End-to-end test:** fake machine → cloud site → puller → on-prem site; a new retest must appear on-prem
  within one round, and then an Alokasi changed on-prem must appear on the cloud.

## 7. Mode salinan: what changes in the on-prem app

- DocTypes in `REPLIKA` are read-only for all users, Administrator included:
  - on the server, doc_events `before_insert`, `before_validate`, `validate`, `on_update`, `on_trash`, and `before_rename` refuse
    unless `frappe.flags.bpt_replikasi` (`on_update` closes `flags.ignore_validate`; `before_validate` and Files
    attached to REPLIKA rows close attachments, which change the row through `is_private`);
  - on the client, the form is locked (`frm.disable_form()`) with no New, Save, Delete, Rename, or Import buttons. That way
    there is no error dialog on a screen in use.
- What is switched off:
  - `seed_demo` (refused) and `stok.tutup_kemarin` (skipped);
  - stock and DO screens (`blokir.SALINAN_TUTUP`: Delivery Note, Stock Entry, Warehouse, Customer, Item, Bin, Stock Ledger Entry);
  - the stock reports Stock Projected Qty and Stock Ledger (`blokir.SALINAN_LAPORAN`: the tables they read are never pulled, so always empty), the Stock and Users icons and the Stock sidebar (`SALINAN_IKON`; the Users icon clashes with the Admin Pertamina's "Pengguna"). Sidebar links to closed targets and empty Section Breaks are dropped in all modes (`_tanpa_tertutup`);
  - Asisten: a flag in boot hides its button, and each of its endpoints refuses. Decided in revision 3: Pertamina
    does not use the Asisten on-prem (switching it on needs egress to the Anthropic API outside `replikasi.<domain>`, Pertamina
    data going abroad, T17). The owner on the cloud still has the Asisten according to their package;
  - the OAuth provider (all modes, §6.2) and user sign-up (`blokir.SALINAN_METODE`: `sign_up`; `setup._tanpa_daftar` switches off
    `disable_signup` in Website Settings so that SSO login does not create Website Users).
- Task 13 must run a crawl of the screens in use as Pertamina, MOR, and Administrator on a real copy: links to
  Item, Customer, Warehouse, and Delivery Note that are now blocked must not show "not found" or a dialog.
  Run on 2026-10-27 (`tools/e2e_salinan.sh crawl <folder>`, `desk_crawl.mjs` with `CRAWL_SITE`): Pertamina and MOR clean;
  Administrator found a dialog on Beranda (the Stock Entry and Delivery Note shortcuts), fixed by `blokir.beranda`.
- An unknown `bpt_mode` makes `migrate` fail (`pastikan_mode`, first in `setup.ensure_setup`). At runtime, an unknown
  non-empty value is treated as salinan by all fences (`salinan_atau_asing()`, fail closed); the source endpoints, puller,
  reconciliation, and Alokasi push stay off.
- `bpt_buka_semua` does not apply in mode sumber and salinan: `boot` ignores it and `_check` fails if it is set.
- `allow_error_traceback = 0` in all modes (Frappe's default is 1, which shows the traceback to Desk users on a 500 error).
- `enable_telemetry = 0` in all modes (set by `ensure_setup`; `replikasi.auth._check` asserts it): with `FRAPPE_SENTRY_DSN` installed, telemetry would send request bodies and the `X-BPT-*` gate headers.
- `setup._siapkan_perusahaan` (from `ensure_setup`): in mode salinan, the warehouse (`stok.ensure_masters`) is made only for the
  default company, not for each Plant Floor BPT's company.
  Without that the on-prem `migrate` fails, because the BPT companies are not copied.
- `bpt_mode` is set before `install-app bpt`, because `after_install` also runs `ensure_setup`.
- Users are only Pertamina, Pertamina MOR, and Admin Pertamina (§7.1). Owner or operator accounts cannot be created or
  log in on-prem.
- BPT Live shows the badge "Data per HH:MM" and a warning if the delay is over 10 minutes. The badge is installed in
  `bpt_live.bundle.js`; `twin.js` is generated, so do not edit it by hand.
- Separation of write rights at the database level is evaluated in P5: an app DB user without INSERT, UPDATE, and DELETE on the
  `REPLIKA` tables, and a separate DB user for the puller. This is not simple because Frappe uses one connection per site
  and `rename_doc` writes through that connection. The builder decides after a spike.

### 7.1 Accounts and user management (revision 3)

List of roles per server (recorded 2026-10-29). Each server manages its own accounts; the cloud cannot create on-prem
accounts and vice versa.

Developers (Abel 2026-10-29): no new role and Administrator is not used day to day. Each developer has a personal
account with the System Manager role on each server (currently one developer, so one account on the cloud and
one on-prem, created when the server is installed). Administrator is for emergencies only (the developer account is locked, the OTP phone
is lost). The developer account on the cloud also uses 2FA. The developer account e-mail: `marcoabel25@gmail.com` (Abel 2026-10-29).

The order of accounts when the server is first installed (Abel 2026-10-29):

Now one command per server (`bpt/pasang.py`, wrapped by `tools/pasang_server.sh`; the variables are in the script's header).
Each step reads the state first: what already exists is skipped ("sudah"), no new password, OTP key, or API key, and
an account that is not the result of that step is refused, not taken over. The Administrator and developer passwords are typed in the last step (`pasang.sandi_akhir`, Abel 2026-10-31: hidden prompt, not a variable, not stored; one not yet typed is printed BELUM with exit 3, the developer cannot sign in until it is rerun from a terminal). Secrets (temporary password, the Administrator and developer OTP keys)
are shown once, to the terminal or to the file `SANDI_KE` (0600), never to a pipe.

- **Cloud:** `make setup-cloud SITE=<site> DEV_EMAIL=<developer e-mail> [PEMILIK=<csv>]`. Sets `bpt_mode sumber`, migrate,
  fills the change log once for existing data, registers the Administrator's OTP (`akun.reset_otp`), creates the
  developer account (System Manager), the owner account of each company from the CSV (`company,bpt,email[,nama]`; may be empty on the first run
  because BPTs are created in Desk first), and the replication account (`sumber.buat_klien`, its token to `TOKEN_KE`). The owner creates their operators
  themselves on the Pengguna screen (§7.2 B).
- **On-prem:** `make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email>`. Sets `bpt_mode salinan` (refused on a
  site that already holds BPT data), migrate, writes the replication client configuration (`bpt_salinan_*`), creates the developer account
  and the first Admin Pertamina (`akun.buat_admin`). The Admin Pertamina creates the other Pertamina accounts on the Pengguna screen.
- The developer e-mail is the `DEV_EMAIL` argument, with no default value (example: `marcoabel25@gmail.com`). The temporary password (owner and first Admin Pertamina) is valid
  24 hours; a new one goes through `akun.reset_otp`. The certificates and the gate (`bpt_replikasi_gerbang`, `bpt_replikasi_klien`) remain P4.

| Server | Role | Who | What it can do |
| --- | --- | --- | --- |
| Cloud | Administrator / System Manager | our team | full access, create owner and operator accounts |
| Cloud | Pemilik BPT | workshop owner | all BPTs of their company |
| Cloud | BPT User | operator | one BPT |
| Cloud | Paket Max | extra for Max package owner/operator | twin, stations, stock, DO, Asisten |
| Cloud | PC BPT (formerly Mesin BPT) | PC account at the workshop | only `lapor` and `perpanjang` through a token; sending retests (`mesin.kirim`) removed 2026-11-17 |
| On-prem | Administrator | our team | full access, OTP required |
| On-prem | Pertamina | Pertamina people | all BPTs |
| On-prem | Pertamina MOR | Pertamina regional people | BPTs in one MOR |
| On-prem | Admin Pertamina | Pertamina admin | also Pertamina; manages Pertamina accounts on the Pengguna screen |

- **Pertamina accounts only on-prem.** In mode sumber, a user holding the role Pertamina, Pertamina MOR, or Admin
  Pertamina cannot be saved (`validate` User) and cannot log in (`on_session_creation`), and the Pertamina demo users
  (`pertamina`, `mor3`) are not created. In mode salinan it is the reverse for Pemilik BPT, BPT User, and Paket Max.
- **Admin Pertamina** (a new role, meaningful only in mode salinan; also holds the role Pertamina, so it reads all BPTs) manages Pertamina users through a screen of its own,
  Page `pengguna-pertamina`, not Frappe's User form. Its contents: user list, create/edit (name, e-mail, role Pertamina or
  Pertamina MOR or Admin Pertamina, MOR for MOR users, active/inactive), temporary password, and 2FA reset.
  - The Admin Pertamina is **not** a System Manager: System Manager passes all fences (`peran._bebas`). The methods of that screen
    (`bpt.replikasi.akun.*`) check the Admin Pertamina role, only touch users whose BPT roles are all among the three
    roles above, never Administrator, System Manager, or the replication user, and cannot deactivate themselves.
  - The temporary password is generated by the server (random, 16 characters), shown once to the admin, not stored in plain text, and the user
    must change it at first login. Decided (R10-a): not Frappe's `force_user_to_reset_password`, but a marker
    on the server plus a `before_request` gate (`akun.tolak_sesi`) that refuses every request except changing the password; it expires after 24 hours.
  - Each change is recorded as one JSON line in `logs/bpt.akun.log` (who, action, target, changed fields; without
    passwords), besides Frappe's Version on User.
  - The first Admin Pertamina is created by our team through the server command `bpt.replikasi.akun.buat_admin(email)`.
- **2FA required** in mode salinan for those three roles: `ensure_setup` switches on Frappe 2FA (method OTP App) and
  `two_factor_auth` on the role `All`, so System Manager and all desk users are covered (Administrator too: Abel 2026-10-29, `akun._2fa_admin` cancels Frappe's exception on the copy; all accounts register their OTP through the QR on the login screen the first time, `akun._qr_login`, without e-mail; Administrator's phone lost: `akun.reset_otp_admin` on the bench). Password login stays (no longer `disable_user_pass_login`), with Frappe's password rules
  and lockout after failed logins. Emergency Administrator through the server console.
- **SSO later.** Once Pertamina IT is ready: Frappe's Social Login Key (OIDC) or LDAP Settings, roles and `bpt_mor`
  mapped from groups, then password login switched off. The `pengguna-pertamina` screen is still used for roles and MOR.

### 7.2 Accounts on the cloud: 2FA and the owner's Pengguna screen (revision 4, Abel 2026-10-29)

Abel asked for two things at once ("just do all of it"), done on this branch before PR #6 is ready for review. The details are
Claude's decisions (open to correction), except those marked as Abel's.

#### Goals

- The cloud is as strict as on-prem about login: every account that logs in to Desk on the cloud must use an OTP.
  **Update 2026-12-20 (Abel):** no longer every account. Administrator and System Manager always need the OTP; every
  other role only where Setelan Akses `otp` is on for it (off by default, `akun.perlu_otp`). The copy keeps the OTP
  for everyone.
- Owners can look after their own workshop's operators without waiting for our team (Abel: "okay let's build it").

#### Non-goals

- An owner cannot create another owner, a machine account, or a Pertamina account. New owners and machine accounts are still created by our team.
- On-prem accounts cannot be created from the cloud, not even by a developer (Abel agreed 2026-10-29: a breached cloud must not
  mean on-prem opens up too).
- Mode `tunggal` (the demo `demo-bpt.smagri.id`) does not change: no required 2FA, no new screen.

#### Anti-goals

- An owner being able to touch accounts outside their own company's operators (operators of another BPT, owners, Administrator, System
  Manager, machines, the replication user), through the screen or through its methods directly.
- Machine accounts or the replication user getting hit by OTP so that the token path dies.
- A side door that creates a session on the cloud without OTP (reset key, login by e-mail, OAuth, impersonate).
  **Update 2026-12-20 (Abel):** the OTP is required only of Administrator, System Manager and roles whose Setelan Akses
  `otp` is on; an account let in by password alone may still sign in only through the password POST of
  `/api/method/login` (`akun._sandi_lolos`), so every side door stays refused for everyone.

#### A. Required 2FA on the cloud (mode sumber)

- The same rules as the copy (§7.1): Frappe 2FA method OTP App, `two_factor_auth` on the role `All`, Administrator
  included (Frappe's exception cancelled), OTP registered through the QR on /login at first login (no e-mail), side doors
  closed (`cek_login` only accepts sessions from a login POST that passed OTP), old sessions ended when 2FA is newly switched on.
  In short: what applies now to "salinan" applies to "salinan or sumber" (and an unknown mode, fail closed).
- Tokens: machine accounts and the replication user come in through tokens, not sessions, so they are not hit by OTP. Tokens of Administrator,
  System Manager and other Desk users are refused on the cloud (decision R3: tokens bypass OTP), so `auth.saring_token`
  in mode sumber only accepts the replication user and machine accounts; in tunggal admins may still use tokens.
- Phone lost: the owner resets their operators' 2FA on the Pengguna screen; owners and developers are reset by our team through the
  bench (the OTP reset command that is currently Administrator-only is made general for any user, bench only).
- The developer account (§7.1) is just an ordinary System Manager account, following these rules. Created by our team in Desk when the server is installed
  ("Send Welcome Email" off), its password typed at the end of `make setup-*` (`pasang.sandi_akhir`, Abel 2026-10-31); its OTP is registered from the bench (`akun.daftar_otp_bench`) on both servers; `akun.reset_otp` only for recovery. The e-mail still
  uses a domain owned by our team (not someone else's domain like `developer.com`): password reset by e-mail is refused on the
  cloud, but other e-mail from Frappe (notifications, invitations) still reaches the owner of that domain.

#### B. Pengguna screen for owners (mode sumber)

- A new Page, like `pengguna-pertamina` (same style, same flow), for the role Pemilik BPT. A desktop icon "Pengguna" for
  that role, only in mode sumber (the same pattern as the copy's Pengguna icon and `blokir.py`).
- What it manages: only users whose BPT roles are all `BPT User` (and `Paket Max`, which `peran.atur` sets automatically
  from the company's package), and whose BPT belongs to that owner's company. Anything else is refused with one
  and the same text.
- Contents: the list of the owner's company operators (name, e-mail, BPT, active, OTP status), create a new operator (name, e-mail, BPT
  from their company's BPT list), edit name/BPT, active/inactive, temporary password (shown once, also right
  when the account is created), 2FA reset.
- The operator's scope is set through `peran.atur(user, company, plant_floor)`, same as the seed. The only role given is
  BPT User; Paket Max follows the package.
- The temporary password and its gate use the same machinery as `pengguna-pertamina` (server marker, `tolak_sesi`
  gate, 24-hour expiry), one JSON audit line per action in `logs/bpt.akun.log` (without passwords).
- An owner cannot deactivate themselves (they are not a target: they are a Pemilik BPT).

**Built (2026-10-29), names chosen:** page `pengguna-bengkel` (the owner's page, the same Pengguna icon, `blokir.HALAMAN_MODE`), module `bpt/replikasi/akun_pemilik.py` with `daftar`, `simpan_user(email, nama, plant_floor, aktif)`, `sandi_sementara`, `reset_2fa`; the temporary password machinery and audit are shared from `akun.py`. The general OTP reset command: `akun.reset_otp(email="Administrator")` (bench; `reset_otp_admin` becomes a wrapper). OTP issuer per mode (`akun.PENERBIT_OTP`): "PERTA PAS" on the copy, "PERTA PAS Cloud" on the cloud. Additions from the security review: an account made by an owner is marked `User.bpt_dibuat_pemilik` and stays that company's operator for good; limits per owner per hour (10 new accounts, 10 temporary passwords/2FA resets); the QR on the cloud only for accounts with a fresh temporary password, Administrator registers from the bench only; tokens of Administrator, System Manager and other Desk users are refused on the cloud (only the replication user and machine accounts use tokens); `bpt_sesi_bench` (a bench flag, cannot be set by a request) bypasses OTP for the crawl. Finding N1 (security review): Frappe's forgot
password and the reset link are refused on the cloud and the copy (`akun.lupa_sandi`, `akun.perbarui_sandi`; /login answers
on its button "Reset sandi sendiri tidak tersedia. Hubungi admin akun Anda.", the same for every address), and the temporary
password is bound to the stored password hash (`akun.ikat_sandi`): a password changed through another way does not
bring up the QR. Onboarding order: BPT first, then its owner. Checks: `akun_pemilik._check`, check 9 in `e2e_salinan.sh`. Manual test guide: `docs/panduan-tes-hybrid.md` section 11.

**Left to the builder**: the names of the page and methods, how to share code with the Admin Pertamina screen, the name of the general
OTP reset command, which checks need to change because cloud login now needs OTP (`e2e_salinan.sh`, `tools/*` that log in to
`cloud.localhost`).

## 8. Threats and controls

| # | Threat | Control | Tested in |
| --- | --- | --- | --- |
| T1 | Someone from the internet steals data through an endpoint | Layers 1 to 5 in §6.2 | P4: without a certificate, another CA, another IP, without a token, an ordinary user's token, a path outside the allowlist |
| T2 | An owner or operator account is breached | Required 2FA (TOTP), password rules, lockout after failed logins (based on the real IP, §15 number 5), session expiry; isolation between BPTs (`peran`) stays | P5, `peran._check`, leak-hunter |
| T3 | A rogue owner or operator breaks through the isolation between BPTs via a token or OAuth | Layer 4(a): the `Authorization` header is only for admins or the replication user; layer 4b (built in P2): the replication user may only call `sumber.METODE`, through a token exactly its own `key:secret`, without a cookie session; the OAuth provider is off; the main vhost rejects the `Authorization` header | P1, P2 (real requests through `frappe.app.application`: `replikasi.auth._check`, `replikasi.sumber._check`) |
| T4 | The replication API key leaks | Useless without its paired certificate, the IP, and the gate; can be revoked separately | P4 |
| T5 | Pertamina's server is breached (certificate and key stolen) | Can only read operational data; useless from another IP; revocation: the fingerprint list in the app config is the main source and takes effect instantly, the nginx CRL is the backup, the API key is switched off; certificate lifetime 365 days (since 2026-11-07; the CRL is also 365 days) | P4 (measured in how many minutes), runbook |
| T6 | The cloud is breached and then sends malicious data to Pertamina | Full validation on-prem (§6.3); rename without merge; no code execution from data; cannot write User or roles | P3, P4 |
| T7 | The cloud is breached or broken and then deletes the copy | Delete becomes archive; limit per round; stops if cloud data collapses; reconciliation never deletes | P3, P4 |
| T8 | Eavesdropping, or a proxy with SSL inspection | On-prem only trusts our private CA, so it fails closed and triggers an alarm; ask for a domain exception | P4 |
| T9 | Header forgery | A separate replication server block; the main vhost strips `X-BPT-*`; constant-time gate secret | P4 (through the real nginx) |
| T10 | IP forgery through `X-Forwarded-For` | The app uses `X-BPT-IP`; `X-Forwarded-For` is emptied on replication and overwritten on the main vhost | P4 |
| T11 | Request flood (DoS) | nginx `limit_req`, rate limit per certificate, page limit, query timeout; the puller backs off gradually | P4 |
| T12 | The cursor is manipulated or a response is replayed | The cursor is computed on-prem itself; `urutan` must rise; page limit; optionally signed responses with a nonce (§14) | P3, P4 |
| T13 | Image supply chain | cosign (keyless, GitHub OIDC), SBOM, and trivy (fails on CRITICAL) in CI; base image pinned by digest; on-prem verifies the signature before deploy | P5 |
| T14 | Python and JS dependency supply chain | Versions pinned; pip-audit or osv-scanner and `npm audit` as a CI gate | P5 |
| T15 | Secrets leak | Not stored in git or plain site_config, but in a Docker secret file 0400 (loaded through Frappe's `extra_config` hook); gitleaks in CI; scheduled rotation | P5 |
| T16 | Data silently differs | Reconciliation with content hashes and an alarm | P3, P4 |
| T17 | Data leaves the country through the Asisten | The Asisten is off on-prem; on the cloud it stays, with its four locks | P3 (Done, 67d6add) |
| T18 | Stored XSS from a station or BPT name | **Done:** `utils.nama_aman` (`validate` + `before_rename`) rejects `` < > " ' & ` `` in Workstation/Plant Floor/Workstation Type names, so the `twin.js` spots that are not yet escaped (`where()`, `cylStatus()`) are safe. On-prem rejects again on import. Old names are scanned by `utils.nama_tidak_aman` (checked in `utils._check`); escaping in `bpt_live.bundle.js` is not done yet | P1 (done) |
| T19 | A log or export leaks data or injects formulas | Logs only hold counts, document names, and durations; exports neutralize the prefixes `= + - @` | P1, P6 |
| T20 | An insider on the cloud side (our admins) | Minimal rights, separate admin accounts with MFA on the server, audit log | P5, P7 |
| T21 | A traceback leaks system internals | `allow_error_traceback = 0` and `enable_telemetry = 0` (set by `ensure_setup`; `replikasi.auth._check` asserts both) | P1 |
| T22 | The emergency door `bpt_buka_semua` is opened | Does not apply in mode sumber and salinan, and `_check` fails if it is set | P1 |
| T23 | A broken puller writes garbage into the copy | Validation §6.3, its own cursor, reconciliation | P3 |
| T24 | A machine token leaks, or a machine of one BPT writes another BPT's data | The BPT from the account, not from the submission; the token only for `mesin.METODE`; derived values computed by the server; rate limit; rotation through `buat_mesin`; optional IP list per machine | Machine plan |
| T25 | An Alokasi submission from on-prem is forged or replayed | Guard layers 1 to 5 (mTLS, fingerprint per user); full validation; `diubah` must be newer than the stored one; only two fields | P3 |
| T26 | The Admin Pertamina raises their own rights or takes over another account | A screen of its own, not the User form; only the three Pertamina roles; does not touch Administrator, System Manager, the replication user; audit `bpt.akun` | P3 |
| T27 | A Pertamina account is created on the cloud | `validate` User and `on_session_creation` refuse Pertamina roles in mode sumber; Pertamina demo users are not created | P3 |

## 9. Infrastructure

### Cloud

- A provider with an Indonesian region (chosen later), on our own server, not riding on the sawit droplet.
- An nginx host with the main vhost (for owners) and the replication server block in its own file.
  - Replication is DNS-only, not through the Cloudflare proxy. If it went through Cloudflare, TLS would terminate at Cloudflare and
    the client certificate would not reach our server.
  - The replication server certificate is issued by our private CA.
  - The main vhost overwrites `X-Forwarded-For` with `$remote_addr`. The demo currently appends
    (`$proxy_add_x_forwarded_for`), so the IP used by Frappe's failed-login tracker can be forged.
- Security headers on the main vhost: HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, and
  `Permissions-Policy`. CSP starts in report-only mode, because Desk has inline scripts. Because CSP holds back
  nothing, XSS must be solved in the data and the display (T18). The replication server block uses `default-src 'none'` and
  no cookies.
- Encrypted backups (Frappe's `encrypt_backup`, the key in the secret vault), copies kept off the server, and
  restore tested monthly.

### Private CA

- The root is kept offline. The intermediate issues the replication server certificate and Pertamina's client certificate.
- Certificate lifetime 365 days (90 until 2026-11-06; Abel 2026-11-07: renewing once a year is enough). Rotation uses an
  overlap period (two fingerprints allowed temporarily).
  Note 2026-11-07 (Abel): the CRL is also 365 days; revocation is still instant through the fingerprint list in the app config.
- Revocation: the fingerprint list in the app config is the main source and takes effect instantly. The CRL in nginx is the backup, with the
  refresh schedule written in the runbook.

### On-prem

- A Docker host (hardened Ubuntu LTS) with the same stack as the cloud and `bpt_mode = salinan`. MariaDB and
  Redis are only reachable from inside.
- Intranet HTTPS uses a certificate from Pertamina's internal CA.
- Egress to `replikasi.<domain>:443`, plus the image registry (or the image is shipped as a signed file).
  (Note 2026-11-06: on the demo droplet `sinkron-bpt.smagri.id:8443`, see the note under the diagram in §4.)
- NTP is required from a trusted internal source, because certificate validity depends on the clock. A clock jump triggers an
  alarm.
- Backups follow Pertamina's policy, the archive included. Active data can also be rebuilt from the cloud through the initial load.
- Maintenance access by our team through Pertamina's VPN with MFA, and the session is recorded.

### Version updates

- CI builds and signs the image. The cloud is updated first (the protocol is backward compatible by one version). After that
  on-prem verifies the signature, pulls, then migrates.
- On-prem rejects an unknown protocol version (fails closed and triggers an alarm).

## 10. Operations and monitoring

- Alarms fire if:
  - the delay is over 10 minutes (warning) or 60 minutes (critical);
  - 3 failures in a row;
  - reconciliation repairs data or finds extra data in the copy;
  - the archive limit per round is reached, or cloud data collapses;
  - a certificate has less than 30 days left;
  - the server clock jumps;
  - there is a spike of rejections on the cloud (a sign of attack).
- JSON logs per round (request id, client fingerprint, counts, duration, result) on both sides, which can be sent through syslog to
  Pertamina's SIEM.
- Runbook: install on-prem, rotate certificates and tokens, revoke emergency access, full resync, archive approval,
  restore, and incident response.

## 11. Testing and security testing

- Every new module has a `_check`, including each gap in §15, so they do not come back. Most are rolled back;
  `replikasi.auth._check` must commit (a WSGI request opens its own connection), so it makes a throwaway user and deletes it again in `finally`.
- **Authentication tests use real HTTP requests** through `frappe.app.application` or a running server, not by calling
  the hooks directly. The existing `_check`s call hooks directly (for example `peran._check`), so they cannot catch
  ordering problems like §15 number 9.
- **Local simulation (P4):** a docker compose with a cloud site, an on-prem site, nginx with an mTLS server block and a test CA,
  plus a "rogue" client. The scenarios:
  - initial load and ordinary sync;
  - delete (becomes archive) and rename, including a malicious rename to an existing name;
  - DO shipped then cancelled;
  - connection drops then resumes;
  - reconciliation repairs a difference, and stops when cloud data collapses;
  - forged headers and `X-Forwarded-For` through the main vhost and the replication vhost;
  - paths outside the allowlist (including `oauth2`) rejected by nginx;
  - a different protocol version;
  - an expired or revoked certificate (measured in how many minutes until rejected);
  - the SHA-256 fingerprint of a known test certificate pair;
  - load test at pilot scale and a 600 BPT projection.
- The old checks stay green in mode tunggal and in the two new modes: `peran._check`, `blokir._check`, `asisten._check`,
  `pengiriman._check`, `cetak._check`, `setup._check_seed`, `/run-checks`, and the Desk crawl per role.
- Test tools. On this laptop only nmap and docker exist so far, the rest need installing:
  - semgrep and bandit (code);
  - pip-audit or osv-scanner and `npm audit` (dependencies);
  - gitleaks (secrets);
  - trivy and syft (image and SBOM);
  - testssl.sh (TLS configuration of the replication server block);
  - OWASP ZAP baseline and API scan with login, against the local simulation;
  - nmap (open ports);
  - review by Claude: the `leak-hunter` agent, `/security-review`, and `/code-review`.
- Tests only against systems we own: the local simulation and our own servers. The smagri droplet is sawit's production server,
  so it is not scanned without coordination.
- A certified third-party pentest is done before go-live. Our test results become its starting material and scope.

## 12. Stages (done in installments, all off by default)

| Stage | Contents | Depends on Pertamina's answers? |
| --- | --- | --- |
| P0 | This design and the work plan | No |
| P1 (done) | Security fixes for the current app (§15 numbers 7, 9, 10, 11, 12, 13) and the foundation: the `REPLIKA` table, store as is, `_pindah` raises `modified` (its recording is in P2) | No |
| P2 (done) | Change log and sequencer, initial fill, cleanup, the `tarik` source endpoint, guard layers 4 and 5, audit log (`ringkasan`/`daftar` moved to P3) | A little (wasted if A1 is wrong) |
| P3 | Mode salinan: puller, full validation, archive, read-only, badge, reconciliation (`ringkasan`/`daftar`/`ambil`), Downtime Entry leaves `REPLIKA`, Asisten off, Pertamina accounts only on-prem + Admin Pertamina + 2FA, Alokasi push (§6.6) | Yes (A1, A7) |
| PM | Machine path (§6.7): `bpt.mesin.kirim`, machine account, fake machine, end-to-end test together with P3. Can be done in parallel with P3 except for the end-to-end test | No (A8 decides the final shape) |
| P4 | Local 2-site simulation, nginx mTLS, negative tests and end-to-end load test | No |
| P5 | Hardening: 2FA, headers, TLS, `X-Forwarded-For`, cosign, SBOM, trivy, dependencies, containers, encrypted backups, the database write-rights spike | No |
| P6 | Security testing with the tools in §11, leak-hunter, security-review; fix the findings; pentest scope document | No |
| P7 | Runbook, alarms, SIEM log format, list of needs for Pertamina | Partly (A3) |
| P8 | After the deal: choose a provider, set up the server, SSO, third-party pentest, go-live | Yes |

- The security fixes for the current app (§15 numbers 7, 9, 10, 11, 12, 13) **are already done on this branch** (Abel 2026-10-23;
  first planned as a separate PR, but done here), proven by local tests first, TDD. Numbers 7, 9, 10, 11, 13
  are already in `main` through PR #2 (`fix/keamanan-token-oauth`, 913c049); number 12 is still on this branch. P1 and P2 are done on this branch (plan: `docs/superpowers/plans/2026-10-23-bpt-onprem-cloud-p1-p2.md`).
- There is no demo deadline (Abel 2026-10-23), so the order P1 to P7 is followed.
- Branch rules:
  - New code goes in its own file wherever possible.
  - `main` is merged into this branch regularly.
  - Each stage is closed with tests and a docs update (the `docs-sync` agent).
  - New DocTypes are written by hand (`.claude/rules/frappe-json.md`), because there is no `developer_mode`.

## 13. If Pertamina's answers change

- **Data must not be in the cloud at all (A1 is wrong).** Operators must write directly into Pertamina's system, or the cloud
  only holds business data, so the direction of the data changes. What stays in use: P1, validation, the mTLS and CA infrastructure, and
  P4 to P7. What is reworked: P2 and P3.
- **Pertamina needs input back other than Alokasi.** Follow the §6.6 pattern: a write endpoint on the cloud called from the Pertamina
  side through the same mTLS channel, a narrow field allowlist, `diubah` as the ordering guard, and an audit.
- **SSO uses SAML (A3 is wrong).** Use an extra SAML app, or an identity broker (for example Keycloak) in front of Frappe.

## 14. Left to the builder

- Names of modules, DocTypes, and functions; page size, interval, and archive limit; the lock mechanism.
- The shape of the archive table; the format of the initial load export file; the CA tool (step-ca or openssl); nginx configuration
  details; the CI tool versions.
- The Redis rate limiter per certificate fingerprint (**done**, P2: `incrby` then `expire`); the result of the database write-rights spike.
- Whether responses are signed (Ed25519, with the cursor, server time, and a nonce) as an extra layer.
- Machine path: mTLS per machine and an IP list per BPT (once the machine vendor is clear), the final shape of the submission contents, and whether
  a gateway at the BPT is needed (A8).

### Builder decisions that differ from the spec (P3)

One line per decision, with its price.

1. Status Replikasi on the copy is read only by System Manager and Admin Pertamina; Pertamina/MOR go through `api.status_salinan`. Price: one extra endpoint.
2. `peran.sinkron` and `alokasi.sinkron` run inside the page transaction, not `setelah_commit`. Price: a page holds the lock slightly longer.
3. A rename whose old name does not exist is skipped. Price: the new row appears through upsert, not rename.
4. The Jejak child name accepts Frappe's 10-character hash. Price: a looser name rule.
5. `<` and `>` are rejected in all strings, plus `utils.NAMA_HTML` in names. Price: a legitimate value containing those signs is rejected.
6. Time accepts 1-2 digits; `gabung: True` is rejected. Price: the time format from the cloud must match.
7. `force_user_to_reset_password` 0 on the copy (replaced by a server marker). Price: a mechanism of our own that must be maintained.
8. The role check uses explicitly assigned roles (Administrator and Guest are never refused). Price: Administrator is not hit by the per-mode rules (but on the copy OTP is still required, Abel 2026-10-29).
9. A `PERAN_SALINAN` session must come from a login whose OTP was confirmed. Price: reset key, invitation, and SSO do not directly become a session.
10. System Manager is also hit by 2FA. Price: System Manager accounts on the copy must be able to enroll an OTP.
11. Admin Pertamina = ADMIN + Pertamina; fellow admins may deactivate/reset each other (audited `peer`), not themselves. Price: admins hold power over each other.
12. The Alokasi push matches per `plant_floor`, `modified` > watermark (spec: `>=` and per name); a new cloud row with non-zero figures is rejected; a registered BPT with no Plant Floor is not pushed. Price: a BPT without a Plant Floor cannot yet be filled in from the copy.
13. Token refusal on the copy covers Administrator. Price: emergency Administrator only through the server console; its Desk login on the copy still uses OTP, only a bench-made session (`bpt_sesi_bench`) passes without OTP.
14. An unknown mode = salinan. Price: a typo makes a site locked, not open.
15. Reconciliation repairs only in stage Normal and after the `tarik(kursor, 1)` probe; `penuh` sweeps backwards in 35-day windows until 3 empty ones (lower bound 10 years); `malam` on `daily_long`, `penuh` on `weekly_long`, lock wait 120 s, budget 600/1200 s. Price: needs a long queue worker.
16. `ringkasan` 5.8 s per 35 days on the seed; Tabung LPG exceeds `DAFTAR_MAKS` at national scale (P4). Price: needs optimizing before national scale.

## 15. Gaps in the current code that must be fixed

1. `pengiriman._pindah` changes the Tabung LPG status (Siap Kirim and Beredar) with raw SQL, without hooks and without
   raising `modified`. Sync would miss DO shipments and their cancellation. Fix: record it in the change log and
   raise `modified`/`modified_by` in the same UPDATE (P1). **Done:** `modified`/`modified_by` rise (P1) and `log.catat_banyak` records it (P2).
2. `setup._siapkan_perusahaan` (from `ensure_setup`) sets up a warehouse for every company named by a BPT Plant Floor.
   On the copy that company does not exist, so `migrate` fails. Fix: mode salinan processes only the default company (P3).
3. MOR user permissions are updated through doc_events (`peran.ubah`), which do not run on store as is. Fix:
   call `peran.sinkron()` and `alokasi.sinkron()` after pages that change a Plant Floor or Workstation (P3).
4. `RetestTabung.after_insert` and Workstation `on_update` have side effects (retest count, status, downtime).
   Fix: store as is (P1).
5. Frappe's API key login ignores `User.restrict_ip`, and `request_ip` from `X-Forwarded-For` can be forged. The demo
   nginx appends `X-Forwarded-For` (`$proxy_add_x_forwarded_for`), so the failed-login tracker can be fooled today.
   Fix: the IP is checked from the header overwritten by nginx (P2), and the main vhost overwrites `X-Forwarded-For` (P5).
6. The Asisten button is always loaded (`app_include_js`). Fix: a flag in boot, off in mode salinan (P3).
7. Station names from records go into `innerHTML` without escaping in `twin.js` (`where()` and `cylStatus()`, through the panel).
   Pins and titles are already escaped. An owner account that names a station with HTML could run a script in a Pertamina
   viewer's session, on the cloud today and on-prem later. The twin's source file exists only on Jesse's Mac, so the fix
   rejects `` < > " ' & ` `` in Workstation, Plant Floor, and Workstation Type names through `utils.nama_aman` (`validate`
   + `before_rename`; Frappe itself only blocks `< >`). Old names are scanned by `utils.nama_tidak_aman` (checked in `utils._check`); escaping in `bpt_live.bundle.js` is not done yet. **Done (P1).**
8. The demo is now behind the Cloudflare proxy. The replication hostname must be DNS-only (P5 and P8).
9. **Token requests bypass `peran.saring`.** `before_request` runs before token authentication, and `peran._bebas`
   treats Guest as exempt. As a result, for requests that log in through an API key or OAuth bearer, the isolation guard
   between BPTs in `saring` does not run at all. Today an API key can only be created by a System Manager, but an OAuth bearer is
   open through number 10. **Done (P1):** `auth_hooks` `replikasi.auth.saring_token` refuses auth headers except for admins.
10. **The OAuth provider is open.** Dynamic client registration is on by default, and `register_client`, `authorize`,
    and `get_token` can be called without login. A logged-in user can create a bearer token for themselves,
    then use number 9 to break through the isolation between BPTs. Clients registered by outsiders could also be used for
    phishing. **Done (P1):** `ensure_setup` switches off registration, `blokir` blocks the provider endpoints; proven by `replikasi.auth._check` (register_client as Guest creates nothing).
11. Frappe's `allow_error_traceback` defaults to 1, so a traceback is shown to Desk users on a 500 error. **Done (P1):** 0
    through `ensure_setup`; `enable_telemetry` is also 0; `replikasi.auth._check` asserts both (OAuth client registration is also off).
12. `bpt_buka_semua` opens all blocks with one config key. Fix: it does not apply in mode sumber and
    salinan, and is guarded by `_check` (P1). **Done (P1).**
13. The existing `_check`s call request hooks directly, so they cannot catch ordering problems in the request cycle.
    Fix: test with real HTTP requests (`replikasi.auth._check`, done). Exception: this check must commit (a WSGI request opens its own connection), so it cleans up in `finally` with its own throwaway user.

## 16. Decisions

- **From Abel (2026-10-23):** built on the branch `feat/bpt-onprem-cloud`, separate from what exists; servers and infra
  are decided and set up by our team; plan first before coding; must be proper, best practice, very secure, and
  production grade.
- **From Abel (2026-10-23, review answers):** gaps in the current app are patched right away through a separate PR and the demo is updated;
  deletes on the cloud go into the on-prem archive for now; no deadline.
- **From Mas Samuel (2026-10-23):** owners on the cloud, Pertamina on-prem; the security is to be studied.
- **From Abel + Samuel (2026-10-27, revision 3):** owners on the cloud with all features, including seeing Alokasi;
  Pertamina on-prem with the digital twin, reports, allocation, and user management; Alokasi pushed from on-prem to the cloud;
  Pertamina users only on-prem, local accounts managed by an admin with 2FA, SSO later; Downtime Entry leaves
  `REPLIKA`; Asisten off on-prem; the machine path built now with an incoming API on the cloud and a fake machine.
- **Claude's decisions (open to correction):**
  - a pull model, outbound only;
  - an allowlist per field, with queries generated from `REPLIKA`;
  - five endpoint guard layers, with layer 4 in `auth_hooks`;
  - a commit-ordered change log (holds up to national scale), plus reconciliation with content hashes;
  - store as is with full validation;
  - delete becomes archive (A7, approved by Abel for now);
  - the OAuth provider off in all modes;
  - XSS closed by rejecting HTML characters in names, so the twin's source file from Jesse's Mac is not needed;
  - the replication hostname DNS-only with a private CA;
  - one image with three modes through `bpt_mode`.
