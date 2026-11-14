# Fase 4.2-4.3: SPBE data in the cloud and on Pertamina's copy (Implementation Plan)

> Reconciled with Phase 2 as shipped (v0.0.30), 2026-11-14.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the PC SPBE's batches land in the cloud through `bpt.spbe.kirim` (contract v1), replicate to the on-prem
copy, and Pertamina (all SPBEs) and Pertamina MOR (its MOR) watch them live on the "Data Kendaraan" page.

**Architecture:** eight DocTypes (SPBE plus seven data DocTypes, one child table) in module BPT, named by the
spbe-gate row id. `bpt/spbe.py` replaces Phase 1's stub with a door shaped like `mesin.kirim`: guard, envelope,
per-item checks that write nothing, then per-item upsert in seq order under the SPBE's named lock, keeping the greater
`(updated_at, seq)`. Writes go through Documents, so the change log (`log.catat_doc`) records them and the copy pulls
them like any `REPLIKA` row. Scope is two hook pairs in `peran.py` keyed on `SPBE.mor`. The page reads through
`frappe.get_list` (scope applied) and refreshes on a `bpt_spbe` event in the SPBE's doc room, sent by `kirim` on the
cloud and by `salinan.setelah_commit` on the copy.

**Tech Stack:** Frappe (Python 3.14, MariaDB), hand-written DocType/Page/Icon JSON, a Desk bundle
(`public/js/data_kendaraan.bundle.js`), playwright-core (`tools/`), the two-site test `tools/e2e_salinan.sh`.

**Spec:** `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` (authoritative: sections 1-7),
`docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md` (1.4 device check, 1.6 limits, 6, 7), master plan
`docs/superpowers/plans/2026-11-14-integrasi-lokasi-cloud.md` Tasks 4.2, 4.3. Rules: `.claude/rules/replikasi.md`,
`peran.md`, `blokir.md`, `brand.md`, `twin.md` (Live updates), `frappe-json.md`, `code-style.md`.

Branch: `feat/spbe-kirim`, stacked on `feat/perangkat-aktivasi` (Phase 2):
`git switch -c feat/spbe-kirim feat/perangkat-aktivasi`.

## Dependencies (from Phases 1 and 2, as shipped in v0.0.30; read `bpt/perangkat.py` before Task 1)

- Phase 1: the stub `bpt/spbe.py` with `@frappe.whitelist(methods=["POST"]) def kirim(versi=None, kejadian=None,
  **kwargs)` (keep the decorator and signature exactly: `render.py periksa` reads them); layer 0
  `perangkat_gerbang.saring` (requires `X-BPT-Gerbang-Mesin` and a non-empty `X-BPT-Sertifikat` on this path, modes
  tunggal and sumber); `perangkat_gerbang._sertifikat_uji() -> str` (URL-escaped PEM of a fresh test leaf),
  `perangkat_gerbang.sidik() -> str`; `__version__` 0.0.29.
- Phase 2 (shipped): DocType `Perangkat Lokasi` (`jenis` Mesin/SPBE, `plant_floor` **required for both kinds**,
  `user`, `status`, `kode_hash`, `sidik`, `sidik_lama`, ...; **no `spbe` field**), role `Gate SPBE` (constant
  `perangkat.PERAN_SPBE`), the token gate admitting `Gate SPBE` for `bpt.spbe.kirim` (`auth._saring_mesin`,
  `perangkat.METODE_PERAN`), `Gate SPBE` in `akun.PERAN_CLOUD`; `__version__` 0.0.30.
  - `perangkat.jaga(jenis: str | None = None) -> frappe._dict` with exactly the keys `nama` (the row name; **never
    `name`**: `row.name` on a `frappe._dict` is silently None), `user`, `jenis`, `plant_floor`, `lama`, `sidik`,
    `sertifikat_sampai`. Refusals "Ditolak. ID <id>", audit `perangkat:<alasan>` (`mode`, `gerbang-config`, `gerbang`,
    `tidak-ada`, `status`, `jenis`, `nonaktif`, `sidik`). It calls `_gerbang` first, which refuses **every mode but
    sumber** (`perangkat:mode`): there is no tunggal path (contract `kontrak-perangkat-v1.md` 1.4, the paragraph after
    step 3, and section 11). Its deactivation check reads `Plant Floor.bpt_nonaktif` of `plant_floor`;
    `frappe.db.get_value("Plant Floor", None, ...)` answers None, so a row without `plant_floor` passes it.
  - There is **no** `perangkat.siapkan_spbe` in v0.0.30 (Task 1 adds it). Accounts come from `mesin.siapkan_mesin(plant_floor, nama, rotasi,
    peran=perangkat.PERAN_SPBE) -> (email, key, secret)`, which needs a Plant Floor with a `bpt_kode` (`mesin._alamat`)
    and names the e-mail `spbe-<bpt_kode>-<slug>@mesin.invalid`; `aktivasi` calls it with `JENIS[jenis]` and turns its
    refusals into the generic 417 "Gagal memproses. Coba lagi." (audit `galat`, `sebab: akun`).
  - `perangkat.tambah(lokasi, jenis)` takes a Plant Floor (`bengkel._lantai`) for both kinds; `bengkel.daftar()
    .mesin_aktif` is true only with `bpt_mesin` 1, `bpt_mesin_gerbang` and `perangkat.ca_siap()`.
  - `perangkat._kosongkan_form()` (empties `form_dict` first, keeps `cmd`) and `perangkat._tanpa_galat(baris, fungsi,
    *a)` (lets ValidationError/PermissionError through, cuts anything else to 417 with the class name audited).
- **Decision: SPBE link (Task 1).** Phase 4 creates DocType `SPBE` and adds a new field `Perangkat Lokasi.spbe`
  (**Link SPBE**, `no_copy`, read only) and relaxes `plant_floor` from `reqd` to `mandatory_depends_on: eval:doc.jenis
  == "Mesin"` (bump `modified`). `perangkat.jaga` adds `spbe` to the fields it reads and to the dict it returns.
  `perangkat.tambah(lokasi, "SPBE")` takes an SPBE name (`frappe.db.exists("SPBE", lokasi)`, else
  `bengkel._salah_di("lokasi", ...)`) and stores it in `spbe` with `plant_floor` empty; `tambah(lokasi, "Mesin")` is
  unchanged. Accounts: add `perangkat.siapkan_spbe(spbe: str, nama: str) -> tuple[str, str, str]` (email, key,
  secret; no file, no commit, never whitelisted), which names the e-mail from the SPBE's `kode`
  (`spbe-<kode slug>-<nama slug>@mesin.invalid`, at most `mesin.EMAIL_MAKS`, the slug rules of `mesin._slug`), needs
  no Plant Floor, leaves `User.bpt_mesin_bpt` empty, and shares the user-making part of `mesin.siapkan_mesin` (split
  that body into a helper rather than copying it); `aktivasi` calls `siapkan_spbe(pl.spbe, pl.name)` for jenis SPBE
  and `siapkan_mesin` for Mesin, both inside the same savepoint and generic 417. `jaga` and the alarm subject must not
  assume a `plant_floor` (`-` in the subject is already the empty-code case).
- **Decision: tunggal (contract wins).** `perangkat.jaga("SPBE")` refuses mode tunggal (`perangkat:mode`), so
  `spbe.kirim` works only on the cloud (sumber). Task 2's checks assert the refusal in tunggal; tests that need data
  in tunggal call `spbe.proses` with a `jaga` dict built by hand (no HTTP, no `perangkat.jaga`).
- **Decision: Bengkel page gate.** `daftar().mesin_aktif` requires `bpt_mesin` 1, which gates only `mesin.kirim`: on a
  cloud with SPBE PCs only it would warn "Aktivasi PC belum aktif di server ini." although activation works. Task 2
  revisits it: activation needs only `bpt_mesin_gerbang` and `ca_siap()`; keep `bpt_mesin` as a separate flag for the
  Mesin batch (adjust `bengkel._check`'s assertion and `.claude/rules/replikasi.md` Site PC methods, Config).

## Global Constraints

- Contract v1 exactly: keys, R/O, ranges, codes (`kontrak-spbe-v1.md` §2, §4, §7); 1..500 items, body at most
  `mesin.BODY_MAKS` 1 MB; answers in request order; `event_id` echoed only when well-shaped.
- Temporary codes: `batas-harian`, `bentrok`, `waktu-depan`, `tunda`. Everything else permanent.
- The SPBE comes from the account (Perangkat Lokasi `spbe`, read through `perangkat.jaga("SPBE").spbe`, which Task 1
  adds), never the payload (`site_id` ignored). The row's name is `jaga(...).nama`, never `.name`.
- `spbe.kirim` runs only in mode sumber (`perangkat.jaga` refuses tunggal and salinan `perangkat:mode`, device
  contract 1.4); checks that need SPBE data in tunggal call `spbe.proses` directly.
- No stored `<` or `>` in any replicated text (`skema.sudut_tersimpan`); `&`, quotes and backtick are stored and every
  screen escapes them.
- UI text Indonesian, no `__()`; no error dialog on a kept screen; `boot` never fails.
- Every guarding module gets a `_check()`; hand-written JSON bumps `modified`; Selects get a leading blank option.
- `__version__` becomes `0.0.31` (Task 4).
- Shell commands: one simple command per call, no `$(...)`, backticks, loops, subshells, no `rm -rf`. Bench:
  `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench` (`BPT_BENCH`); sites `bpt.localhost` (tunggal),
  `cloud.localhost` (sumber), `onprem.localhost` (salinan). Restart `bench start` (`make dev`) after editing `hooks.py`.

## Review Focus

1. A gate-out update retried after a newer gate-in-then-out pair: the older `(updated_at, seq)` must answer `sudah`
   and leave the newer state, also for a child `bongkar` row. Test: `_check_kirim` cases `lama-setelah-baru`,
   `anak-lama` (Task 2) and e2e check 11 (Task 4).
2. Clock skew: `updated_at` 6 minutes ahead is `waktu-depan` and every later item of the batch `tunda`, nothing
   written; 4 minutes ahead is accepted. Test: `_check_kirim` cases `waktu-depan`, `tunda` (Task 2).
3. A Pertamina MOR user subscribing to another MOR's SPBE doc room or calling `spbe.data` with it: no rows, no
   event. Test: `peran._cek_spbe` (Task 1) and `tools/kendaraan_desk.mjs` (Task 3).
4. A company name with `&` or a quote: stored, replicated (the copy's `periksa` refuses only `<` `>` outside names),
   shown escaped. Test: `_check_kirim` case `ampersand` (Task 2) and check 11 (Task 4).
5. The copy's reconciliation over the new DocTypes: partitions must exist for each (`cocok.PARTISI == REPLIKA`) and a
   clean pull must reconcile to 0. Test: `cocok._check` (Task 1) and check 11's `cocokkan` (Task 4).

## File map

| File | Task | Responsibility |
|---|---|---|
| `bpt/bpt/doctype/{spbe,perusahaan_spbe,kendaraan_spbe,awak_spbe,dokumen_spbe,kunjungan_spbe,langkah_kunjungan,transaksi_spbe,override_spbe}/` (create: `__init__.py`, json, py) | 1 | the nine DocTypes |
| `bpt/bpt/doctype/perangkat_lokasi/perangkat_lokasi.json` (modify) | 1 | new `spbe` Link SPBE; `plant_floor` mandatory only for jenis Mesin |
| `bpt/perangkat.py`, `bpt/mesin.py` (modify) | 1 | `jaga` returns `spbe`; `tambah(lokasi, "SPBE")` takes an SPBE; `siapkan_spbe`; `aktivasi` per jenis |
| `bpt/bengkel.py` (modify) | 2 | `daftar().mesin_aktif` without `bpt_mesin` for activation |
| `bpt/replikasi/skema.py`, `cocok.py`, `periksa.py` (modify) | 1 | `REPLIKA`/`ANAK`, `PARTISI`, `POLA_NAMA` |
| `bpt/peran.py`, `bpt/hooks.py` (modify) | 1 | SPBE scope hooks, `_cek_spbe` |
| `bpt/spbe.py` (replace stub) | 2, 3 | door, `data`, `siapkan_uji`, checks |
| `bpt/utils.py` (modify) | 2 | `publish_spbe` |
| `bpt/bpt/page/data_kendaraan/` (create), `bpt/public/js/data_kendaraan.bundle.js` (create) | 3 | the page |
| `bpt/workspace_sidebar/data_kendaraan.json` (create), `bpt/desktop_icon/vehicle_data.json`, `bpt/blokir.py` (`SIDEBAR_TETAP`), `bpt/public/js/brand.bundle.js`, `bpt/public/css/bpt_theme.bundle.css`, `bpt/translations/id.csv` (modify) | 3 | icon released |
| `bpt/replikasi/salinan.py` (modify `terapkan`, `setelah_commit`, `_check_terapkan`) | 3 | live updates on the copy |
| `tools/spbe_tiruan.py`, `tools/kendaraan_desk.mjs` (create) | 3 | fake PC SPBE, Desk test |
| `tools/e2e_salinan.sh` (modify) | 4 | check 11 |
| `bpt/__init__.py`, CLAUDE.md, `.claude/rules/{replikasi,peran,blokir,brand,tools}.md` | 4 | version, docs |

---

### Task 1: DocTypes, replication allowlist and scope

**Files:** the nine DocType folders; modify `perangkat_lokasi.json`, `bpt/perangkat.py`, `bpt/mesin.py`,
`bpt/replikasi/skema.py`, `cocok.py`, `periksa.py`, `bpt/peran.py`, `bpt/hooks.py`.

**Interfaces:**
- Consumes (Phase 2 as shipped): `perangkat.jaga`, `tambah`, `aktivasi`, `mesin.siapkan_mesin`, `mesin._slug`,
  `mesin.EMAIL_MAKS` (Dependencies above).
- Produces (Perangkat Lokasi side, the "SPBE link" decision): field `Perangkat Lokasi.spbe` (Link SPBE, `no_copy`,
  read only; Perangkat Lokasi stays outside `skema.REPLIKA`), `plant_floor` with `mandatory_depends_on: eval:doc.jenis
  == "Mesin"` instead of `reqd`; `perangkat.jaga(jenis)` returning `spbe` beside `nama`, `user`, `jenis`,
  `plant_floor`, `lama`, `sidik`, `sertifikat_sampai`; `perangkat.tambah(lokasi, "SPBE")` with `lokasi` an SPBE name
  (row `spbe` set, `plant_floor` empty); `perangkat.siapkan_spbe(spbe: str, nama: str) -> tuple[str, str, str]`
  (email `spbe-<SPBE kode slug>-<nama slug>@mesin.invalid`, role `PERAN_SPBE`, `bpt_mesin_bpt` empty, no file, no
  commit, create only: an existing e-mail refused); `aktivasi` calling `siapkan_spbe(pl.spbe, pl.name)` for jenis SPBE
  under the same savepoint and generic 417 as `siapkan_mesin`.
- Produces: DocType names `SPBE`, `Perusahaan SPBE`, `Kendaraan SPBE`, `Awak SPBE`, `Dokumen SPBE`, `Kunjungan SPBE`
  (Table `langkah` -> `Langkah Kunjungan`), `Transaksi SPBE`, `Override SPBE`;
  `peran.SPBE_DATA: tuple[str, ...]` (the seven data DocTypes); `peran.kondisi_spbe(user=None) -> str`,
  `peran.kondisi_data_spbe(user=None, doctype=None) -> str`, `peran.boleh_spbe(doc, ptype=None, user=None) -> bool`;
  `peran.mor_spbe(user: str) -> str | None` (None = every SPBE, `""` = none, else the MOR).

DocType fields (all data fields `read_only` 1; `in_create` 1 on the seven data DocTypes; `autoname` `Prompt` on the
seven, `field:kode` on SPBE; field names = wire keys except as noted; every Select has a leading blank option):

| DocType | Fields (type) |
|---|---|
| SPBE | `kode` (Data, unique, reqd), `nama_spbe` (Data, reqd), `mor` (Select `\nMOR 1`..`\nMOR 8`, reqd), `kota` (Data). Not read-only: System Manager writes it |
| every data DocType | `spbe` (Link SPBE), `seq` (Int), `created_at`, `updated_at`, `deleted_at` (Datetime) |
| Perusahaan SPBE | `code` (Data), `nama` (Data, the wire `name`), `kind` (Select TRANSPORTER, AGENT) |
| Kendaraan SPBE | `plate_display`, `plate_key` (Data), `type` (Select SKID_TANK, AGENT_TRUCK), `company_id` (Data), `capacity_kg` (Float, precision 3), `capacity_cylinders` (Int), `kir_valid_until` (Date), `status` (Select ACTIVE, BLOCKED), `company_code`, `company_name` (Data) |
| Awak SPBE | `code` (Data), `role` (Select AMT, DRIVER), `company_id` (Data), `license_valid_until` (Date), `status` (Select ACTIVE, INACTIVE), `consent_at` (Datetime), `company_code`, `company_name` (Data) |
| Dokumen SPBE | `type` (Select SPA, LO, DO, SPP, BPPK), `number`, `company_id`, `vehicle_id` (Data), `qty` (Float 3), `uom` (Select KG, CYL), `product` (Select LPG_BULK, LPG_3KG, LPG_5_5KG, LPG_12KG, LPG_50KG), `valid_from`, `valid_to` (Datetime), `status` (Select OPEN, IN_USE, CONSUMED, CANCELLED), `erp_ref`, `company_code`, `company_name`, `plate` (Data) |
| Kunjungan SPBE | `flow` (Select RECEIVING, DISPATCH), `vehicle_id`, `crew_id`, `document_id`, `in_attempt_id`, `out_attempt_id` (Data), `gate_in_at`, `gate_out_at` (Datetime), `state` (Select IN_SITE, COMPLETED, CANCELLED), `penanda` (Small Text, the wire `flags` comma-joined), `plate` (Data), `vehicle_type` (Select SKID_TANK, AGENT_TRUCK), `company_code`, `company_name` (Data), `document_type` (Select SPA, LO, DO, SPP, BPPK), `document_number`, `crew_code` (Data), `langkah` (Table Langkah Kunjungan) |
| Langkah Kunjungan (istable) | `jenis` (Select bongkar, qc), `id_sumber` (Data), `created_at`, `updated_at`, `deleted_at` (Datetime), `seq` (Int), `user_id`, `user_code` (Data), `phase` (Select START, END), `level_pct`, `pressure_kgcm2`, `temp_c` (Float), `source` (Select MANUAL, ATG), `ts` (Datetime), `samples` (Long Text, compact JSON) |
| Transaksi SPBE | `visit_id` (Data), `kind` (Select GR, GI), `document_id` (Data), `qty`, `qty_document`, `variance` (Float 3), `uom` (Select KG, CYL), `posted_to_erp_at` (Datetime), `erp_ref`, `plate`, `document_number` (Data) |
| Override SPBE | `attempt_id`, `user_id` (Data), `hold_code` (Data), `action` (Select ALLOW, REJECT), `reason` (Small Text), `lane_code`, `plate`, `user_code` (Data) |

DocPerms: `read`, `report` for System Manager, Pertamina, Pertamina MOR on all eight; SPBE also `create`, `write`,
`delete` for System Manager. Nobody else, no `export`, no write on the seven (the door writes with
`ignore_permissions`). Each `.py`: a plain `Document` subclass, no logic.

Replication: `skema.REPLIKA` gains, after `Retest Tabung`, in this order: `SPBE`, `Perusahaan SPBE`,
`Kendaraan SPBE`, `Awak SPBE`, `Dokumen SPBE`, `Kunjungan SPBE` (`"anak": {"langkah": "Langkah Kunjungan"}`),
`Transaksi SPBE`, `Override SPBE`; every field `field` except `seq` (`tidak`: sync bookkeeping); `ANAK` gains
`Langkah Kunjungan` (every field but `seq`, which is `tidak`). `cocok.PARTISI`: `SPBE` None, the seven `"ember"`
(comment: `shortcut: ember partitions cap a DocType at 64 x DAFTAR_MAKS rows (320k); give Kunjungan/Transaksi a
date partition before the Phase 6 load test`). `periksa.POLA_NAMA`: the seven data DocTypes ->
`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`.

Scope (`peran.py`): `mor_spbe(user)`: Administrator, System Manager or Pertamina (`frappe.get_roles`) -> None;
Pertamina MOR with `User.bpt_mor` in `MOR` -> that MOR; else `""`. `kondisi_spbe`: None -> `""`; `""` -> `"1=0"`;
MOR -> `` `tabSPBE`.`mor` = <frappe.db.escape(mor)> ``. `kondisi_data_spbe(user, doctype)`: same with
`` `tab<doctype>`.`spbe` in (select `name` from `tabSPBE` where `mor` = <escaped>) `` (Frappe passes `doctype` to the
hook; with none, `"1=0"`). `boleh_spbe(doc, ...)`: None -> True; `""` -> False; MOR -> the doc's MOR (SPBE: `doc.mor`;
data: `frappe.db.get_value("SPBE", doc.spbe, "mor")`) equals it. `hooks.py`: `permission_query_conditions` and
`has_permission` entries for `SPBE` and each of `SPBE_DATA` (a dict comprehension is fine in hooks.py).

- [ ] **Step 1: Failing checks**

Add `peran._cek_spbe()` (called from `peran._check`, rolled back with it): inserts SPBE `CEK-SPBE-1` (MOR 1) and
`CEK-SPBE-3` (MOR 3) and one `Kunjungan SPBE` each (`ignore_permissions`, names two fixed UUIDs) and asserts with
`frappe.get_list` as each demo user: `pertamina@contoh.test` sees both visits and both SPBEs; `mor3@contoh.test` only
`CEK-SPBE-3`'s; `pemilik@sumedang.test` and `operator@sumedang.test` get `frappe.PermissionError` or `[]`;
`frappe.has_permission("Kunjungan SPBE", doc=<MOR 1 visit>, user="mor3@contoh.test")` is False; a MOR user with an
empty `bpt_mor` sees none. Messages say how to fix ("run bpt.setup.seed_demo first").

Extend `perangkat._check_aktivasi` (its faked sumber): `tambah("CEK-SPBE-3", "SPBE")` stores `spbe` and no
`plant_floor`; `tambah(<a Plant Floor>, "SPBE")` and `tambah("TIDAK-ADA", "SPBE")` are refused on `lokasi`; an SPBE
code activates to `spbe-cek-spbe-3-<row slug>@mesin.invalid` with exactly `{Gate SPBE}`; `jaga("SPBE")` for that PC
(`_gerbang_uji`, `_sidik_uji`) returns `nama` == the row and `spbe` == "CEK-SPBE-3", and `"name" not in` the dict;
an SPBE code whose e-mail is already taken answers the generic 417, the code still Menunggu. `_check_umur`: a Mesin
row without `plant_floor` is still refused by the DocType (mandatory for Mesin), and `jaga("SPBE")` in mode tunggal
is refused `perangkat:mode`.

Run: `bench --site bpt.localhost execute bpt.perangkat._check_aktivasi`
Expected: FAIL (`tambah` refuses an SPBE name: `bengkel._lantai`).

Run: `bench --site bpt.localhost execute bpt.peran._check`
Expected: FAIL `DoesNotExistError: DocType SPBE not found`.

Run: `bench --site bpt.localhost execute bpt.replikasi.skema._check`
Expected: PASS still (nothing classified yet) - it fails after the JSON lands until `REPLIKA` is updated.

- [ ] **Step 2: Write the nine DocType folders, the `perangkat_lokasi.json` edit (new field `spbe`: Link, options
  SPBE, `no_copy`, `read_only`; `plant_floor`: drop `reqd`, add `mandatory_depends_on`; `modified` bumped), the
  `perangkat.py`/`mesin.py` changes (split `siapkan_mesin`'s user-making body into a helper both callers share),
  `skema`, `cocok`, `periksa`, `peran`, `hooks` changes.**

- [ ] **Step 3: Migrate and run**

Run: `bench --site bpt.localhost migrate`
Expected: exit 0, no traceback.
Run: `bench --site bpt.localhost execute bpt.replikasi.skema._check`
Expected: no output, exit 0.
Run: `bench --site bpt.localhost execute bpt.replikasi.cocok._check`
Expected: exit 0 (`PARTISI must cover exactly REPLIKA` holds).
Run: `bench --site bpt.localhost execute bpt.replikasi.periksa._check`
Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.peran._check`
Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.blokir._check`
Expected: exit 0 (module BPT DocTypes are not in `MODUL`; if a new DocType shows as blocked, follow `/blokir-access`).
Run, each its own call: `bench --site bpt.localhost execute bpt.perangkat._check`, `bpt.perangkat._check_aktivasi`,
`bpt.perangkat._check_umur`, `bpt.bengkel._check`, `bpt.mesin._check`, `bpt.replikasi.log._check`
Expected: each exit 0.

- [ ] **Step 4: Commit**

```bash
git add bpt/bpt/doctype bpt/perangkat.py bpt/mesin.py bpt/replikasi/skema.py bpt/replikasi/cocok.py bpt/replikasi/periksa.py bpt/peran.py bpt/hooks.py
git commit -m "feat(spbe): SPBE DocTypes, replication allowlist and Pertamina/MOR scope"
```

### Task 2: The door `bpt.spbe.kirim`

**Files:** replace `bpt/spbe.py`; modify `bpt/utils.py`, `bpt/bengkel.py` (`daftar().mesin_aktif`, the "Bengkel
page gate" decision, and its `_check`).

**Interfaces:**
- Consumes: Task 1 DocTypes; `perangkat.jaga("SPBE")` (keys `nama`, `spbe`, `user`, ...; never `name`; mode sumber
  only), `perangkat._kosongkan_form`, `perangkat._tanpa_galat`, `perangkat.PERAN_SPBE`, the check helpers
  `perangkat._gerbang_uji`, `_sidik_uji`, `_tanpa_commit`; `mesin.BODY_MAKS`, `mesin.TRIES`,
  `mesin.KUNCI_TUNGGU`, `mesin.nama_kunci`, `mesin._ambil_kunci`, `mesin._lepas_kunci`, `mesin._kode_galat`,
  `mesin._KONTROL`, `mesin._utf8`; `replikasi.konfig`, `mode`, `tolak_terbatas`, `audit_terbatas`, `jalur`.
- Produces:
  - `kirim(versi=None, kejadian=None, **kwargs) -> dict` (decorator unchanged from Phase 1). Answer
    `{"versi": 1, "id": <16 hex>, "hasil": [{"event_id": str | None, "hasil": "baru"|"sudah"|"tolak", "alasan"?}]}`;
    busy lock: HTTP 503 `{"versi": 1, "id", "kode": "sibuk", "hasil": []}`; envelope 417 `Parameter tidak valid. ID
    <id>`; unexpected error 417 `Gagal memproses. ID <id>`.
  - `_jaga() -> frappe._dict(user, spbe, perangkat, id, harian)` (`perangkat` = `jaga("SPBE").nama`, `spbe` =
    `jaga("SPBE").spbe`); `periksa_kejadian(k) -> tuple[dict | None, str |
    None]` (writes nothing); `proses(jaga, kejadian: list) -> list[dict]` (everything after the envelope and before
    the lock release: the testable core); `audit(**isi)` (logger `bpt.spbe`, `logs/bpt.spbe.log`).
  - Constants: `VERSI = 1`, `BATAS_KEJADIAN = 500`, `BATAS_PANGGIL = 60` (config `bpt_spbe_batas_panggil`),
    `BATAS_HARIAN = 20000` (config `bpt_spbe_batas_harian`), `MENIT_MAJU = 5`, `SEMENTARA = ("batas-harian",
    "bentrok", "waktu-depan", "tunda")`, `JENIS: dict[str, str]` (jenis -> DocType; `bongkar`, `qc` -> `Langkah
    Kunjungan`), `SPEK` (below).
  - `utils.publish_spbe(spbe: str | None) -> None`: `frappe.publish_realtime("bpt_spbe", {"spbe": spbe},
    doctype="SPBE", docname=spbe, after_commit=True)`, like `publish`.

Value table (contract §2/§4 pinned; `(spek, wajib)`; kinds: `id` uuid regex; `waktu` ISO regex with zone, year
2000-2099, converted to the site zone naive; `tanggal` real date; `desimal` JSON string regex then bounds with
`Decimal`; `float`/`int` exact JSON types like `mesin._nilai`; `enum`; `teks` length + no `<` `>`, control chars,
U+2028/9, lone surrogate -> `teks-tidak-aman`; `kode` `^[A-Za-z0-9._-]{1,20}$`; `pola` regex):

```python
UMUM = {"id": (("id",), True), "created_at": (("waktu",), True), "updated_at": (("waktu",), True),
        "deleted_at": (("waktu",), False)}
DIABAIKAN = ("site_id",)
PLAT, NAMA_PT, NO_DOK, ERP = ("teks", 1, 20), ("teks", 1, 100), ("teks", 1, 50), ("teks", 1, 64)
DOK = ("enum", ("SPA", "LO", "DO", "SPP", "BPPK"))
SPEK = {
 "visit": {"flow": (("enum", ("RECEIVING", "DISPATCH")), True), "vehicle_id": (("id",), True),
   "crew_id": (("id",), False), "document_id": (("id",), False), "in_attempt_id": (("id",), True),
   "out_attempt_id": (("id",), False), "gate_in_at": (("waktu",), True), "gate_out_at": (("waktu",), False),
   "state": (("enum", ("IN_SITE", "COMPLETED", "CANCELLED")), True), "flags": (("penanda",), True),
   "plate": (PLAT, True), "vehicle_type": (("enum", ("SKID_TANK", "AGENT_TRUCK")), True),
   "company_code": (("kode",), True), "company_name": (NAMA_PT, True), "document_type": (DOK, False),
   "document_number": (NO_DOK, False), "crew_code": (("kode",), False)},
 "transaksi": {"visit_id": (("id",), True), "kind": (("enum", ("GR", "GI")), True), "document_id": (("id",), False),
   "qty": (("desimal", 0, None, True), True), "uom": (("enum", ("KG", "CYL")), True),
   "qty_document": (("desimal", 0, None, False), False), "variance": (("desimal", None, None, False), False),
   "posted_to_erp_at": (("waktu",), False), "erp_ref": (ERP, False), "plate": (PLAT, True),
   "document_number": (NO_DOK, False)},
 "override": {"attempt_id": (("id",), True), "user_id": (("id",), False),
   "hold_code": (("pola", r"[A-Z0-9_]{1,40}"), True), "action": (("enum", ("ALLOW", "REJECT")), True),
   "reason": (("teks", 10, 500), True), "lane_code": (("kode",), True), "plate": (PLAT, False),
   "user_code": (("kode",), False)},
 "bongkar": {"visit_id": (("id",), True), "phase": (("enum", ("START", "END")), True),
   "level_pct": (("float", 0, 100), True), "pressure_kgcm2": (("float", 0, 50), True),
   "temp_c": (("float", -20, 80), True), "source": (("enum", ("MANUAL", "ATG")), True), "ts": (("waktu",), True),
   "user_id": (("id",), False), "user_code": (("kode",), False)},
 "qc": {"visit_id": (("id",), True), "samples": (("sampel",), True), "user_id": (("id",), False),
   "user_code": (("kode",), False)},
 "kendaraan": {"plate_display": (PLAT, True), "plate_key": (("pola", r"[A-Z0-9]{1,15}"), True),
   "type": (("enum", ("SKID_TANK", "AGENT_TRUCK")), True), "company_id": (("id",), True),
   "capacity_kg": (("desimal", 0, 100000, True), False), "capacity_cylinders": (("int", 1, 100000), False),
   "kir_valid_until": (("tanggal",), False), "status": (("enum", ("ACTIVE", "BLOCKED")), True),
   "company_code": (("kode",), True), "company_name": (NAMA_PT, True)},
 "perusahaan": {"code": (("kode",), True), "name": (NAMA_PT, True),
   "kind": (("enum", ("TRANSPORTER", "AGENT")), True)},
 "dokumen": {"type": (DOK, True), "number": (NO_DOK, True), "company_id": (("id",), True),
   "vehicle_id": (("id",), False), "qty": (("desimal", 0, None, True), True), "uom": (("enum", ("KG", "CYL")), True),
   "product": (("enum", ("LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG")), True),
   "valid_from": (("waktu",), True), "valid_to": (("waktu",), True),
   "status": (("enum", ("OPEN", "IN_USE", "CONSUMED", "CANCELLED")), True), "erp_ref": (ERP, False),
   "company_code": (("kode",), True), "company_name": (NAMA_PT, True), "plate": (PLAT, False)},
 "awak": {"code": (("kode",), True), "role": (("enum", ("AMT", "DRIVER")), True), "company_id": (("id",), True),
   "license_valid_until": (("tanggal",), False), "status": (("enum", ("ACTIVE", "INACTIVE")), True),
   "consent_at": (("waktu",), False), "company_code": (("kode",), True), "company_name": (NAMA_PT, True)},
}
GANTI_NAMA = {"flags": "penanda", "name": "nama"}  # wire key -> field (Document.flags, Frappe's name)
```

`("desimal", lo, hi, lo_terbuka)`: `lo` exclusive when `lo_terbuka`, else inclusive; None = no bound. `penanda`: list
of 0..20 unique strings `^[A-Z0-9_]{1,40}$`, stored comma-joined. `sampel`: list of 1..100 objects with exactly
`weight_kg` (number, > 0 and <= 100) and `leak_ok` (bool), stored `json.dumps(..., separators=(",", ":"))`. Dokumen:
`valid_to <= valid_from` -> `valid_to-rentang`. Any key not in `UMUM | SPEK[jenis] | DIABAIKAN` -> `field-asing`;
item keys other than the four -> `field-asing`. Codes `<field>-wajib|-tipe|-rentang` use the WIRE key name.

Processing (contract §3), the algorithm the tests pin:

1. `kirim`: `perangkat._kosongkan_form()` first (only `cmd` kept, as `mesin.kirim`), then the rest inside
   `perangkat._tanpa_galat(baris, ...)` with `jaga = _jaga()` (so `perangkat.jaga("SPBE")`) first in it, envelope
   (`versi` 1 or "1", never bool; list of 1..500; body <= `BODY_MAKS`) else 417 with audit `tolak:parameter`;
   commit, `GET_LOCK(mesin.nama_kunci("spbe:" + jaga.spbe), KUNCI_TUNGGU)` else 503 `sibuk`; `proses`; commit;
   release in `finally`; any other exception -> rollback, audit `galat` (class name), 417 `Gagal memproses. ID <id>`
   (a ValidationError, so `_tanpa_galat` passes it on; `_tanpa_galat` cuts whatever escapes `_jaga` itself).
2. `_jaga`: the caller's own Has Role rows (`akun.peran_user`) are exactly `{PERAN_SPBE}` else
   `audit_terbatas("bukan-spbe", ...)` + 403; per-account Redis limit (`bpt_spbe_batas:<user>`, incrby then expire
   60 s, config parsed like `mesin._jaga_mesin`, malformed -> `spbe:batas-config`, over -> 429); mode exactly sumber
   else `spbe:mode` (tunggal included: the device check has no tunggal path); `row = perangkat.jaga("SPBE")`;
   `row.spbe` set and existing as SPBE else `spbe:spbe` (a row made before Task 1, or with the SPBE deleted); keep
   `row.nama` for the audit (`row.name` is None); daily cap parsed (positive int or digits; else
   `spbe:harian-config`).
3. `proses`: validate every item (`periksa_kejadian`); duplicate `event_id` or `seq` in the batch -> the later is
   `event_id-ganda` / `seq-ganda`; valid items sorted by `seq`; `harian` = Redis `bpt_spbe_harian:<spbe>:<today>`
   (int, 0 when absent). For each in order: once a temporary code was answered, the rest -> `tunda`;
   `updated_at` > now + `MENIT_MAJU` -> `waktu-depan`; `harian >= cap` -> `batas-harian`; else apply in a savepoint
   with the retry structure of `mesin._simpan` (unique clash / deadlock up to `TRIES`, then `bentrok`; other
   `ValidationError` -> `validasi`; `frappe.clear_messages()`), commit after each `baru`, Redis `incrby` +
   `expire 172800` on each `baru`.
4. Apply, parent jenis: `ada = frappe.db.get_value(dt, id, ["spbe", "updated_at", "seq"], as_dict=True,
   for_update=True)`; none -> `frappe.new_doc(dt)`, fields, `spbe`, `seq`, `.insert(ignore_permissions=True,
   set_name=id)` -> `baru`; `ada.spbe != jaga.spbe` -> `id-spbe-lain`; `(updated_at, seq) > (ada.updated_at,
   ada.seq)` -> `get_doc`, `update`, `seq`, `.save(ignore_permissions=True)` -> `baru`; else `sudah`.
   Child jenis: the Kunjungan `visit_id` with `spbe == jaga.spbe`, row-locked, else `induk-tidak-ada`; the child row
   with `id_sumber == id` compared the same way; insert by `append("langkah", {...})` or update in place; parent
   `.save(ignore_permissions=True)` (its `updated_at`/`seq` untouched).
5. After the loop, if any `baru`: `utils.publish_spbe(jaga.spbe)` (sent at the final commit). One `audit(hasil="ok",
   id, user, spbe, baru, sudah, tolak, ms)` line; never a payload.

- [ ] **Step 1: Write the failing `_check()` and `_check_kirim()` in `bpt/spbe.py`**

`_check()` (read only): `JENIS` covers the nine contract jenis; `set(SPEK) | {"bongkar", "qc"}` keys match the
contract tables; every `SPEK` field (after `GANTI_NAMA`) is a field of its DocType; `kirim` is POST-only and not
`allow_guest`; `SEMENTARA` equals the contract's four.

`_check_kirim()` (rolled back like `mesin._check_kirim`: `frappe.db.commit` a no-op inside, row counts of the eight
tables compared at the end, `rollback` in `finally`, Redis keys of the check deleted): creates SPBE `CEK-A` (MOR 3)
and `CEK-B` (MOR 1), two Gate SPBE accounts through `perangkat.siapkan_spbe("CEK-A", <row name>)` (Task 1) and
their Perangkat Lokasi rows (`Aktif`, `jenis` SPBE, `spbe` CEK-A / CEK-B, `plant_floor` empty, inserted under
`frappe.flags.bpt_perangkat` like `tambah`); builds `jaga` objects directly (`frappe._dict(user=..., spbe=...,
perangkat=<row name>, id=..., harian=20000)`) and calls `proses`. Helpers `contoh(jenis, **ubah) -> dict` (a valid item from contract §10,
fresh uuid4 ids, `updated_at` now - 1 min) and `satu(jaga, item) -> dict` (one answer). Cases, each one assert:

| name | input | expected |
|---|---|---|
| baru | perusahaan, kendaraan, visit | `baru` x3; Kunjungan `penanda` == "ANPR_MISS" |
| ulang | the same three again | `sudah` x3, row counts unchanged |
| lama-setelah-baru | visit `state` COMPLETED with `updated_at` +10 s, then IN_SITE with the original time and a higher seq | `baru`, `sudah`; stored state COMPLETED |
| seq-pemecah | same `updated_at`, higher seq | `baru` |
| anak | bongkar for the visit | `baru`, one `langkah` row `jenis` bongkar |
| anak-lama | the bongkar again with older `updated_at` | `sudah`, values unchanged |
| induk-tidak-ada | qc for an unknown visit_id | `tolak` `induk-tidak-ada` |
| spbe-lain | CEK-B's jaga sends CEK-A's visit id | `tolak` `id-spbe-lain`, CEK-A's row unchanged |
| site_id | visit with `site_id` of anything | accepted, ignored |
| field-asing | visit with `photo_ref`; awak with `name`; qc with `agent_rep_name`; item with key `x` | `tolak` `field-asing` each |
| teks-tidak-aman | perusahaan `name` "PT <b>" | `tolak` `teks-tidak-aman`, nothing stored |
| ampersand | perusahaan `name` "PT A & B 'Jaya'" | `baru`, stored as sent, `skema.sudut_tersimpan()` empty |
| desimal-angka | transaksi `qty` 5 (number) | `qty-tipe` |
| desimal-nol | dokumen `qty` "0" | `qty-rentang` |
| tanggal | dokumen `valid_to` = `valid_from` | `valid_to-rentang` |
| waktu-naif | `updated_at` without zone | `updated_at-tipe` |
| waktu-depan | updated_at now + 6 min, then two more items | `waktu-depan`, `tunda`, `tunda`, nothing stored |
| waktu-hampir | updated_at now + 4 min | `baru` |
| ganda | two items with one event_id; two with one seq | second `event_id-ganda`, `seq-ganda` |
| harian | jaga.harian = Redis count | next item `batas-harian`, later ones `tunda` |
| urutan | items sent in seq order 3, 1, 2 | answers in request order, applied 1, 2, 3 (`seq` column of the row == 3) |
| tunggal | `kirim` as the CEK-A user in mode tunggal (`konfig_uji(bpt_mode="tunggal")`) | refused 403 "Ditolak. ID", audit `spbe:mode` (or `perangkat:mode` if `_jaga`'s order changes); nothing stored |
| jaga-sumber | `perangkat.jaga("SPBE")` as the CEK-A user on a faked sumber (`konfig_uji(bpt_mode="sumber", bpt_mesin_gerbang=g)`, `perangkat._gerbang_uji(g)`, `_sidik_uji(<the row's sidik>)`) | the dict's `nama` is CEK-A's row, `spbe` == "CEK-A", no key `name` |

Plus over `kirim` itself, on the same faked sumber with the gate header and the sidik faked (`frappe.set_user`,
`frappe.local.request` faked as `mesin._check_kirim` does): `versi` True -> 417; 501 items -> 417; a non-Gate-SPBE
user -> 403; a held lock (second connection) -> 503 `sibuk`; `frappe.local.form_dict` holds only `cmd` afterwards.

Run: `bench --site bpt.localhost execute bpt.spbe._check_kirim`
Expected: FAIL `AttributeError: module 'bpt.spbe' has no attribute 'proses'` (the stub).

`_check_kirim` fakes sumber and clears throttle windows, so it starts with `perangkat._boleh_cek(frappe.local.site,
frappe.conf)` (a real sumber site refuses unless it opted in).

- [ ] **Step 2: Implement** `bpt/spbe.py` (module docstring: what and why, the contract path, "Abel 2026-11-14")
  and `utils.publish_spbe`; `bengkel.daftar().mesin_aktif` = `bpt_mesin_gerbang` set and `perangkat.ca_siap()`
  (no `bpt_mesin`: an SPBE-only cloud activates PCs too), its `_check` and the Config paragraph of
  `.claude/rules/replikasi.md` Site PC methods updated with it.

- [ ] **Step 3: Run**

Run: `bench --site bpt.localhost execute bpt.spbe._check`
Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.spbe._check_kirim`
Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.replikasi.log._check`
Expected: exit 0 (`spbe.py` writes only through Documents; no new raw write).
Run: `bench --site bpt.localhost execute bpt.mesin._check_kirim`
Expected: exit 0 (shared helpers untouched).
Run: `bench --site bpt.localhost execute bpt.bengkel._check`
Expected: `bengkel._check: ok`.

- [ ] **Step 4: leak-hunter** on `bpt/spbe.py`, `bpt/peran.py`, `bpt/hooks.py`, `bpt/utils.py` (Agent
  `leak-hunter`, brief: the diff of Tasks 1-2; focus: another SPBE's rows, the doc room, `spbe.data` scope, stored
  HTML). Fix every finding inside this task and add it to `_check_kirim` or `peran._cek_spbe`.

- [ ] **Step 5: Commit** `bpt/spbe.py bpt/utils.py bpt/bengkel.py .claude/rules/replikasi.md`:
  `git commit -m "feat(spbe): bpt.spbe.kirim stores SPBE Gate data, newest state wins"`.

### Task 3: Data Kendaraan page, live updates, dev helpers

**Files:** create `bpt/bpt/page/data_kendaraan/{__init__.py,data_kendaraan.json,data_kendaraan.js}`,
`bpt/public/js/data_kendaraan.bundle.js`, `bpt/workspace_sidebar/data_kendaraan.json`, `tools/spbe_tiruan.py`,
`tools/kendaraan_desk.mjs`; modify `bpt/spbe.py` (`data`, `siapkan_uji`), `bpt/desktop_icon/vehicle_data.json`,
`bpt/blokir.py` (`SIDEBAR_TETAP` += "Data Kendaraan"), `bpt/public/js/brand.bundle.js` (delete `SEGERA`,
`tanpaSegera` and both wrappers), `bpt/public/css/bpt_theme.bundle.css` (delete the "Vehicle Data" block and
`--bpt-segera`), `bpt/translations/id.csv` (drop "Coming Soon" if nothing else uses it), `bpt/replikasi/salinan.py`.

**Interfaces:**
- `spbe.data(spbe: str | None = None) -> dict` (`@frappe.whitelist(methods=["GET"])`): roles System Manager,
  Pertamina, Pertamina MOR (else `frappe.PermissionError("Tidak diizinkan.")`); everything through `frappe.get_list`
  (scope applies). Returns `{"spbe": [{name, nama_spbe, mor}], "pilih": <spbe or the first readable>, "kunjungan":
  [200 newest by gate_in_at: name, plate, company_name, vehicle_type, state, gate_in_at, gate_out_at,
  document_type, document_number, penanda, override: [{hold_code, action}]], "kendaraan": [plate_display,
  company_name, type, status, kir_valid_until]}`; `override` joined by `attempt_id in (in_attempt_id,
  out_attempt_id)`. A `spbe` the user cannot read -> same shape, empty lists.
- `spbe.siapkan_uji(kode: str, mor: str, keluar: str) -> dict` (bench only, not whitelisted; mode sumber only,
  since `kirim` works nowhere else; site guard `perangkat._uji_boleh()`; refuses an existing `keluar`): SPBE row if
  missing, its Perangkat Lokasi row (`jenis` SPBE, `spbe` = `kode`, `plant_floor` empty, inserted under
  `frappe.flags.bpt_perangkat`), a Gate SPBE account (`perangkat.siapkan_spbe(kode, <row name>)`), the row `Aktif`
  with `user` and `sidik` = `perangkat_gerbang.sidik` of a fresh `_sertifikat_uji()`; writes
  `keluar` (`key:secret`, 0600, `O_EXCL|O_NOFOLLOW`) and `keluar + ".sertifikat"` (the escaped PEM, 0600); commits;
  returns `{spbe, perangkat, user}` (never the secret). Check 11 may instead drive the real activation
  (`perangkat._uji_siapkan`, `_uji_tambah` taught an SPBE code, `tools/pc_tiruan.py aktivasi`), as check 8 does.
- `spbe.isi_uji(kode: str, mor: str, n: int = 1, perbarui: int = 0) -> dict` (bench only, not whitelisted; mode
  tunggal only): SPBE row if missing, then `n` visits built like `_check_kirim`'s `contoh` (perusahaan with `&`,
  kendaraan, visit IN_SITE, bongkar; with `perbarui` the newest visit COMPLETED, newer `updated_at`, higher seq)
  applied through `proses` with a `jaga` dict built by hand (no HTTP, no `perangkat.jaga`, which refuses tunggal),
  committed, `publish_spbe` sent; returns the counts and the plates. Feeds the Desk test on bpt.localhost.
- `salinan.terapkan(...)` result gains `spbe: set[str]` (SPBE names whose rows this page wrote: the `spbe` column of
  written rows of `peran.SPBE_DATA`, plus written `SPBE` names); `setelah_commit(hasil)` calls `utils.publish_spbe`
  once per name.
- Page bundle: an SPBE select (`pilih`), two tables built with `textContent` (columns: Plat, Perusahaan, Jenis,
  Status, Masuk, Keluar, Dokumen, Hold/Override; Kendaraan: Plat, Perusahaan, Jenis, Status, KIR berlaku),
  `state` shown as Di dalam / Selesai / Batal, times via `frappe.datetime.str_to_user`. Live: `frappe.realtime.
  doc_subscribe("SPBE", pilih)`, `frappe.realtime.on("bpt_spbe", e => e.spbe === pilih && muat())`; on SPBE change
  `doc_unsubscribe` the old room first; on page hide unsubscribe and `off`. Calls are silent (`frappe.call` with
  `freeze: false`, errors as an inline Indonesian line "Data belum bisa dimuat.", never a dialog).
- `tools/spbe_tiruan.py --url <site> --kunci <key file> [--host name] [--gerbang-file f] [--n 3] [--perbarui]
  [--ulang] [--seed 1]`: standard library only; posts per visit a `perusahaan` (name with `&`), a `kendaraan`, a
  `visit` IN_SITE, a `bongkar`, and with `--perbarui` the same visit COMPLETED (newer `updated_at`, higher seq);
  `--ulang` resends the last run's items from `<key file>.keadaan.json`; `--basi` resends the last run's first
  visit as IN_SITE with its first `updated_at` and a new, higher seq (Review Focus 1, expects `sudah`); sends `X-BPT-Sertifikat` from
  `<key file>.sertifikat`; prints `baru/sudah/tolak`; exit 1 on any `tolak` or non-200, 2 on bad arguments.

Icon release (`vehicle_data.json`, bump `modified`): `icon_type` "Link", `link_type` "Workspace Sidebar", `link_to`
"Data Kendaraan", roles exactly System Manager, Pertamina, Pertamina MOR (owners and operators lose it: Samuel's
decision, contract status line). `workspace_sidebar/data_kendaraan.json` (shape of `alokasi.json`): item 1 Page
`data-kendaraan` "Data Kendaraan" (first: the icon opens it), item 2 DocType `SPBE`. Page JSON (shape of
`dasbor_proses.json`): roles System Manager, Pertamina, Pertamina MOR; `data_kendaraan.js` loads the bundle as
`dasbor_proses.js` does.

- [ ] **Step 1: Failing checks**

- `spbe._check_data()` (rolled back): with `_cek_spbe`'s rows, `data()` as `pertamina@contoh.test` lists both SPBEs;
  as `mor3@contoh.test` only CEK-SPBE-3 and `data("CEK-SPBE-1")["kunjungan"] == []`; as `pemilik@sumedang.test` raises
  PermissionError; a company name `"A & B"` comes back unchanged (escaping is the bundle's job).
- `salinan._check_terapkan`: add a page holding one `Kunjungan SPBE` of a fresh SPBE; `hasil["spbe"]` == {that SPBE}.
- `tools/kendaraan_desk.mjs` (needs `bench start`; header documents the setup; bpt.localhost is tunggal, where
  `spbe.kirim` is refused, so the data comes from `isi_uji`, not HTTP): beforehand
  `bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI1', 'mor': 'MOR 1'}"`.
  As `pertamina@contoh.test` (signed in the way `peta_desk.mjs` does): open `/desk/data-kendaraan`, pick SPBE-UJI3,
  set `window.__tanda = 1`, run `bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3'}"`
  through `child_process` (cwd the bench), expect the new plate row within 5 s and `window.__tanda === 1` (no
  reload); run it again with `'perbarui': 1`: the row's status turns "Selesai" within 5 s. `spbe_tiruan.py` over HTTP
  is proven on the cloud by check 11. As `mor3@contoh.test`: the select lists SPBE-UJI3
  only; `frappe.call("bpt.spbe.data", {spbe: "SPBE-UJI1"})` returns empty lists. As `pemilik@sumedang.test`: no Data
  Kendaraan icon; `/desk/data-kendaraan` shows "not found". Fails on any dialog, JS error or 4xx/5xx other than the
  owner's refusal. Stills `out/kendaraan_*.jpg`.

Run: `bench --site bpt.localhost execute bpt.spbe._check_data`
Expected: FAIL (no `data`).

- [ ] **Step 2: Implement** everything above.

- [ ] **Step 3: Build, migrate, run**

Run: `bench build --app bpt` (in the bench) - Expected: exit 0.
Run: `bench --site bpt.localhost migrate` - Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.spbe._check_data` - Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan` - Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.blokir._check` - Expected: exit 0.
Run: `bench --site bpt.localhost execute bpt.peran._check` - Expected: exit 0.
Run: `node tools/kendaraan_desk.mjs` - Expected: last line `kendaraan_desk: lulus`.
Run: `node tools/desk_crawl.mjs pertamina@contoh.test mor3@contoh.test pemilik@sumedang.test` - Expected: no failure.

- [ ] **Step 4: Commit** `git commit -m "feat(spbe): Data Kendaraan page, live per SPBE, icon released"`.

### Task 4: Two-site proof (check 11), docs, version

**Files:** modify `tools/e2e_salinan.sh`, `bpt/__init__.py`, CLAUDE.md, `.claude/rules/replikasi.md`, `peran.md`,
`blokir.md`, `brand.md`, `tools.md`.

- [ ] **Step 1: Check 11** in `e2e_salinan.sh`, after check 10, same style (`if ikut 11; then langkah "11. SPBE: a
  fake PC SPBE posts to the cloud -> putaran -> the copy holds the visits"`):
  1. Cleanup first (also in the failure trap): `hapus_spbe` deletes SPBE `SPBE-E2E` and its rows on the copy (flag
     `bpt_replikasi`, by SQL, not archived) and on the cloud, its Perangkat Lokasi row (flag `bpt_perangkat`, found by
     `spbe` = `SPBE-E2E`) and user, `bpt_mesin_gerbang` from the cloud, the key files.
  2. Cloud (`py "$CLOUD"`, mode sumber: the only mode where `spbe.kirim` answers):
     `spbe.siapkan_uji(kode="SPBE-E2E", mor="MOR 3", keluar=E + "/spbe.key")`;
     `bpt_mesin_gerbang` from a fresh 0600 `gerbang_mesin11` (written as check 8 writes its secret).
  3. `python3.14 tools/spbe_tiruan.py --url "$WEB" --host "$CLOUD" --kunci "$E/spbe.key" --gerbang-file "$E/gerbang_mesin11" --n 3 --perbarui --seed <run seed>`:
     prints `baru 15` (3 x perusahaan, kendaraan, visit, bongkar, visit update). Then `--ulang`: `sudah 15`.
  4. Cloud: post one stale visit state (IN_SITE, the first `updated_at`, a higher seq) through `spbe_tiruan.py
     --basi`: `sudah 1`; the visit stays COMPLETED.
  5. `putaran`. Copy (`py "$ONPREM"`): 3 `Kunjungan SPBE` of `SPBE-E2E`, each `state` COMPLETED with one `langkah`
     row; `Perusahaan SPBE.nama` holds the `&` name as sent; every `seq` is 0 (not replicated); a `cocokkan` of today
     repairs 0.
  Exit 1 on the first failure, as every check.

Run: `tools/e2e_salinan.sh siapkan <folder>` then `MULAI=11 tools/e2e_salinan.sh uji <folder>`
Expected: `== 11.` and the script's success line; then the full `tools/e2e_salinan.sh uji <folder>` passes 1-11.

- [ ] **Step 2: Version** `bpt/__init__.py` `__version__ = "0.0.31"`. Run `bench --site bpt.localhost execute bpt.versi._check` - Expected: exit 0.

- [ ] **Step 3: Docs.** CLAUDE.md: App map entry for `bpt/spbe.py` and the eight DocTypes, Commands
  (`bpt.spbe._check`, `_check_kirim`, `_check_data`), Navigation (Vehicle Data released: page `data-kendaraan`, roles
  System Manager, Pertamina, Pertamina MOR; no longer "Segera Hadir", not for owners/operators). `replikasi.md`: "SPBE
  ingestion" section (door, codes, lock, cap, realtime), `REPLIKA` list, `PARTISI` ember gap, check 11. `peran.md`:
  the SPBE scope hooks. `blokir.md`, `brand.md`: the icon line. `tools.md`: `spbe_tiruan.py`, `kendaraan_desk.mjs`,
  check 11.
- [ ] **Step 4: Final checks** (`/run-checks` for: replikasi.skema, replikasi.cocok, replikasi.periksa,
  replikasi.salinan `_check_terapkan`, replikasi.log, peran, blokir, mesin `_check_kirim`, spbe all three, versi,
  utils) and agents `docs-sync` and `leak-hunter` on the whole branch diff. Then
  `git log --format=%B feat/perangkat-aktivasi..HEAD | grep -i co-authored` prints nothing.
- [ ] **Step 5: Commit** `git commit -m "feat(spbe): two-site check 11, docs, v0.0.31"`.

## Self-review notes

- Contract coverage: §1 envelope (Task 2 kirim), §2 value rules (SPEK), §3 steps 1-8 (Task 2 algorithm), §4 tables
  (SPEK + DocType table), §5 answer, §6 mapping and replication (Task 1), §7 codes (Task 2 cases).
- Skipped on purpose: an all-SPBE overview on the page (one SPBE at a time, one doc room), sample data in
  `seed_demo` (fake visits only through the door: `spbe_tiruan.py`), date partitions for reconciliation (ember
  shortcut, marked), the Asisten reading SPBE data.
- Known limit: on the copy the page refreshes after each puller round (up to ~1 minute), not within 5 s; the 5 s
  target holds on the cloud and in tunggal.
