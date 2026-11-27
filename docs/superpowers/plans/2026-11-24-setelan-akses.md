# Setelan Akses (per-role feature switches) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Developer screen where our team switches each feature on or off per role. It also changes three things while on-prem is pending:
- Pertamina, Pertamina MOR and Admin Pertamina sign in on the cloud (switch `login`, default on);
- Alokasi and SPK are filled on the cloud as long as no on-prem copy is connected;
- SPBE owners and operators read their own SPBE gate data.

**Architecture:**
- The switches live in a Single DocType, **Setelan Akses**, with child rows `(peran, fitur)` meaning "on".
- `bpt/akses.py` answers `boleh(fitur, user)` from those rows, falling back to `BAWAAN` (today's behaviour plus the 2026-11-24 decisions).
- Every feature is cut server-side in two layers, and the screen only edits the rows:
  - **Projection** (`akses.terapkan`) writes the read DocPerms, page roles, report roles and desktop-icon roles for the roles a switch turns on.
  - **Gate** (`peran.saring`, `peran.boot` and the existing scope hooks) refuses what a switch turns off.

**Tech Stack:** Frappe (bench, DocType JSON by hand, no developer_mode), Python 3.14, plain JS page bundle. Checks are `_check()` functions run with `bench --site bpt.localhost execute`.

**Spec:** Abel's decisions in chat, 2026-11-24 (memory `onprem-diparkir`), restated in Decisions below.

## Decisions (the spec)

- **On-prem is pending, not cancelled** (Samuel 2026-11-24: "di pending dlu aja, kedepannya pasti jadi"). Keep every salinan code path working and unchanged; nothing in this plan may need undoing when on-prem is installed.
- **While on-prem is pending, Pertamina works on the cloud** (Abel 2026-11-24). Pertamina, Pertamina MOR and Admin Pertamina sign in there, and the Pertamina account screen works there. When on-prem is installed, the team switches their `login` off on the cloud.
- **One owner for Alokasi and SPK at a time, decided automatically.** The cloud (sumber) accepts Alokasi figure edits and SPK uploads, per `alokasi_ubah` and `spk_ubah`, only while no on-prem copy is connected. "Connected" means the site config `bpt_replikasi_klien` is set (`sumber.buat_klien` writes it). Once it is set, the cloud refuses those writes exactly as today (`alokasi.TOLAK_CLOUD`, `spk.TOLAK_CLOUD`), and the Setelan Akses screen shows the two rows locked with "diisi di on-prem". Reason: the copy pushes figures every minute, and two writers would overwrite each other silently.
- **Hand-over when on-prem arrives** (write in `.claude/rules/replikasi.md` and `docs/deploy-prep.md`): before the copy's first `dorong_alokasi` or `dorong_spk`, its Alokasi rows and SPKs must be filled from the cloud once, or the copy's empty figures overwrite the cloud's. Building that one-time import is out of scope here. Document it as a required step.
- OTP stays mandatory for every account; there is no switch for it.
- **Columns of the screen:**
  - Seven roles can be changed (`ATUR`): Pertamina, Pertamina MOR, Admin Pertamina, Pemilik BPT, BPT User, Pemilik SPBE, SPBE User.
  - Four are shown locked (`KUNCI`):
    - System Manager: all on;
    - Paket Max: package, set in Perusahaan (Paket);
    - PC BPT and Gate SPBE: all off; device rights stay `perangkat.METODE_PERAN`.
- **Rows of the screen:** 21 features (`FITUR`, key: label):
  - `login`: Boleh login cloud
  - `bpt_live`: BPT Live (peta + 3D)
  - `asisten`: Asisten BPT (chat)
  - `suara`: Suara Asisten
  - `beranda`: Beranda BPT
  - `retest`: Retest Tabung & Tabung LPG
  - `stasiun`: Stasiun & Downtime BPT
  - `stok`: Stok, Barang, Gudang
  - `kirim`: DO & Pelanggan
  - `dasbor`: Dasbor Proses
  - `rekap`: Rekap Harian
  - `status_stasiun`: Status Stasiun
  - `unduh`: Unduh Excel/PDF
  - `alokasi_lihat`: Lihat Alokasi
  - `alokasi_ubah`: Ubah Alokasi
  - `spk_lihat`: Lihat SPK
  - `spk_ubah`: Upload / batal SPK
  - `spbe`: SPBE + stasiunnya
  - `data_kendaraan`: Data Kendaraan
  - `pengguna_bengkel`: Kelola akun operator sendiri
  - `pengguna_pertamina`: Kelola akun Pertamina
- **`BAWAAN` (defaults)** is the table Abel approved, with these changes:
  - `login` is **on** for Pertamina, Pertamina MOR and Admin Pertamina (on-prem pending);
  - `alokasi_ubah` and `spk_ubah` are on for Pertamina and Pertamina MOR. The MOR scope is unchanged: a MOR user edits only its own MOR;
  - Admin Pertamina gets Pertamina's column plus `pengguna_pertamina`;
  - Pertamina loses `pengguna_pertamina`;
  - Pemilik SPBE and SPBE User get `data_kendaraan`.
- **`PERLU_MAX`** = {`bpt_live`, `asisten`, `suara`, `beranda`, `stasiun`, `stok`, `kirim`, `spbe`'s stations}. For a `TERCAKUP` role the switch counts only when the user also holds Paket Max. Pertamina, MOR and Admin Pertamina need no package.
- **A user with several roles gets the union**: a feature is on if any of its `ATUR` roles has it on.
- **Never switchable:**
  - the data boundary (an operator sees its own site, a MOR its own MOR, an owner its own companies);
  - the Developer menu;
  - Administrator.
- **Turning `login` off for a role** ends the sessions of its users at once.

## Global Constraints

- UI text Indonesian, no `__()`; code comments, docs, commits and PR in English. Existing names stay.
- No error dialog on a kept screen, ever. `boot` must never fail: any error in `akses` inside boot falls back to `BAWAAN`.
- DocType and page JSON are edited by hand: bump `modified` on every edit; Selects get a leading blank option.
- A new field on a replicated DocType is classified in `bpt/replikasi/skema.py`.
- After editing `hooks.py`, restart `bench start`, then clear-cache.
- `__version__` becomes `0.0.48` in this PR. Before bumping, check `git tag` for 0.0.48.
- PR: assignee marcoabelz, reviewer supportusahaai, no Claude attribution.

## Review Focus

1. A role's `login` switched off while its users are signed in: their next request answers 401 and the session is gone (Task 5 test).
2. A dual-role user (Pemilik BPT + Pemilik SPBE) gets the union, and keeps each company's data boundary (Task 1 and Task 7 tests).
3. Setelan Akses missing or unreadable (before migrate, a broken row): `boleh` answers from `BAWAAN` and boot still loads (Task 1 test).
4. A switch turned on for a role whose scope does not cover the data: the role still reads only its own sites, never every site. Example: SPBE User + `retest` reads 0 retests (Task 4 test).
5. A crafted `akses.simpan` call: a locked role, an unknown feature, or a non-System Manager caller is refused and nothing is written (Task 2 test).

---

### Task 1: Setelan Akses storage and `bpt/akses.py` core

**Files:**
- Create: `bpt/bpt/doctype/setelan_akses/{__init__.py,setelan_akses.json,setelan_akses.py}`. Single, module BPT, System Manager read/write, `track_changes` 1, table field `baris` → child DocType below.
- Create: `bpt/bpt/doctype/akses_peran/{__init__.py,akses_peran.json,akses_peran.py}`. `istable` 1, fields `peran` (Data, reqd) and `fitur` (Data, reqd).
- Create: `bpt/akses.py`
- Modify: `bpt/setup.py` (`ensure_setup`: call `akses.pastikan()` after `akun.pastikan`)

**Interfaces:**
- Produces:
  - Constants:
    - `FITUR: dict[str, str]` (key → Indonesian label, order as in Decisions)
    - `ATUR: tuple[str, ...]`
    - `KUNCI: tuple[str, ...]`
    - `BAWAAN: dict[str, frozenset[str]]` (role → features on)
    - `PERLU_MAX: frozenset[str]`
  - Functions:
    - `baris() -> dict[str, frozenset[str]]`: stored rows; `BAWAAN` when the DocType is missing, empty or raises. Cached in `frappe.local` per request.
    - `peran_boleh(peran: str, fitur: str) -> bool`
    - `boleh(fitur: str, user: str | None = None) -> bool`:
      - Administrator and System Manager: True;
      - PC BPT and Gate SPBE only: False;
      - otherwise the union over the user's own Has Role rows in `ATUR`, with the `PERLU_MAX` rule.
    - `pastikan() -> None`: seeds `BAWAAN` once when Setelan Akses has no rows; never overwrites rows a person saved.
- Not replicated: no skema entry.

- [ ] **Step 1: Write `_check()` in `bpt/akses.py`**, rolled back. Assertions:
  - `set(FITUR)` has 21 keys, and `ATUR` and `KUNCI` are disjoint;
  - every `BAWAAN` key is in `ATUR` and every value is a subset of `FITUR`;
  - `boleh("bpt_live", <Pemilik BPT without Paket Max>)` is False; with Paket Max, True;
  - a user holding Pemilik BPT and Pemilik SPBE has `boleh("spbe")` True and `boleh("retest")` True (union);
  - deleting every row and calling `frappe.local` reset makes `baris() == BAWAAN`;
  - a stored row with an unknown feature is ignored, not raised;
  - a PC BPT account has `boleh(f)` False for every `f`.
- [ ] **Step 2:** Run `bench --site bpt.localhost execute bpt.akses._check`. Expected: fails, module missing.
- [ ] **Step 3:** Create the two DocTypes and `akses.py` as in Interfaces. Wire `pastikan` into `ensure_setup`. Run `bench --site bpt.localhost migrate`.
- [ ] **Step 4:** Run the `_check` again. Expected: `akses._check: ok`.
- [ ] **Step 5:** Commit `feat(akses): Setelan Akses storage and boleh()`.

### Task 2: The Setelan Akses screen

**Files:**
- Create: `bpt/bpt/page/setelan_akses/{__init__.py,setelan_akses.json,setelan_akses.js}`. Role System Manager.
- Create: `bpt/public/js/setelan_akses.bundle.js`. Use the same look as `kunci_api` and `bengkel`: tokens, outlined `btn btn-sm` buttons.
- Modify: `bpt/akses.py` (`daftar`, `simpan`)
- Modify: `bpt/workspace_sidebar/developer.json` (section Sistem: link "Setelan Akses" → page `setelan-akses`, before Kunci API)
- Modify: `bpt/blokir.py` `DEVELOPER_MODE` (`setelan-akses`: tunggal, sumber) and its `_check` expectations.

**Interfaces:**
- Consumes: Task 1 constants and `baris()`.
- Produces:
  - `akses.daftar() -> dict` (GET, System Manager by own Has Role rows): `{fitur: [[key,label]], atur: [...], kunci: [...], aktif: {peran: [fitur]}, bawaan: {peran: [fitur]}, perlu_max: [...]}`.
  - `akses.simpan(aktif: str)` (POST, JSON `{peran: [fitur]}`). It:
    - refuses a role outside `ATUR`, a feature outside `FITUR`, a caller without System Manager, or a mode other than tunggal and sumber;
    - writes the rows, then calls `akses.terapkan()` (Task 3);
    - clears boot for every affected user (`akun._bersih_boot` pattern);
    - ends sessions of users whose every `ATUR` role lost `login` (Task 5 uses it);
    - writes an audit line in `bpt.akun.log` naming the caller and the diff, no values beyond role and feature;
    - is rate-limited like `kunci_api.simpan`.
- Screen layout:
  - a matrix with feature rows grouped as in Decisions and one column per role;
  - locked columns are greyed checkboxes;
  - a "Max" chip on `PERLU_MAX` rows;
  - "Kembalikan bawaan" fills `BAWAAN`, and Simpan saves;
  - a dirty-state warning before leaving the page.

- [ ] **Step 1:** Extend `akses._check`, rolled back:
  - `simpan` as a Pertamina user raises PermissionError;
  - `simpan('{"System Manager": []}')` is refused;
  - an unknown feature is refused;
  - after each refusal the rows are unchanged;
  - `simpan` with Pertamina minus `stok` stores it, and `daftar()["aktif"]["Pertamina"]` lacks `stok`.
- [ ] **Step 2:** Run the check. Expected: fails, `simpan` missing.
- [ ] **Step 3:** Implement `daftar` and `simpan`, the page, the bundle, the sidebar link and the `DEVELOPER_MODE` entry. Then run `bench build --app bpt` and migrate.
- [ ] **Step 4:** Run `bench --site bpt.localhost execute bpt.akses._check`, `bench --site bpt.localhost execute bpt.blokir._check` and `node tools/developer_desk.mjs`. Expected: all pass, and Setelan Akses opens with no dialog.
- [ ] **Step 5:** Commit `feat(akses): Setelan Akses screen in the Developer menu`.

### Task 3: Projection, switches onto Frappe's role tables

**Files:**
- Modify: `bpt/akses.py` (`terapkan`, tables `DOCTYPE_FITUR`, `HALAMAN_FITUR`, `LAPORAN_FITUR`, `IKON_FITUR`)
- Modify: `bpt/setup.py`: the grants that `BACA`, `BACA_PRO`, `LAPORAN` and `BACA_PERTAMINA` hand to `ATUR` roles move to `terapkan`. Paket Max keeps its own grant. `ensure_setup` calls `terapkan` after `pastikan`.

**Interfaces:**
- Consumes: `baris()`, `PERLU_MAX`.
- Produces: `terapkan() -> None`. Idempotent. For each `ATUR` role it:
  - adds or removes Custom DocPerm read (plus report and export where today's grant has them) on `DOCTYPE_FITUR[fitur]`;
  - adds or removes the role on Page, Report and Desktop Icon records (`HALAMAN_FITUR`, `LAPORAN_FITUR`, `IKON_FITUR`);
  - leaves `KUNCI` roles' rows alone;
  - for a `PERLU_MAX` feature, grants nothing to a `TERCAKUP` role (Paket Max's own grant serves it, and Task 4's gate narrows it).
  - It never touches JSON files, only DB rows, and clears the affected caches (`frappe.clear_cache(doctype=…)` and the page and report caches).
- Tables (feature → targets):
  - `retest`: Retest Tabung, Tabung LPG
  - `stasiun`: Workstation, Downtime Entry
  - `stok`: Stock Entry, Item, Warehouse, Bin, Stock Ledger Entry plus the stock reports
  - `kirim`: Delivery Note, Customer
  - `alokasi_lihat`: Alokasi Tabung
  - `spk_lihat`: Surat Perintah Kerja
  - `spbe`: Plant Floor plus Workstation for SPBE roles
  - `data_kendaraan`: the SPBE gate DocTypes (`peran.SPBE_DATA`)
  - pages: `bpt-live`, `dasbor-proses`, `data-kendaraan`, `pengguna-bengkel`, `pengguna-pertamina`
  - reports: Rekap Harian, Status Stasiun
  - icons: bpt, laporan, alokasi, spbe, data_kendaraan, pengguna

- [ ] **Step 1:** Extend `akses._check`, rolled back:
  - with `BAWAAN`, `terapkan()` produces exactly today's grants for every `ATUR` role. Snapshot today's grants first, inside the check, from tabCustom DocPerm, Has Role on Page and Report, and Desktop Icon roles;
  - the expected differences, listed in the check, are SPBE roles on Data Kendaraan, Admin Pertamina on the cloud pages, and Pertamina/MOR Alokasi and SPK write on the cloud (Task 6);
  - turning Pertamina's `rekap` off removes Pertamina from Report Rekap Harian's roles, and turning it on adds it back;
  - running `terapkan()` twice changes nothing the second time.
- [ ] **Step 2:** Run the check. Expected: fails.
- [ ] **Step 3:** Implement `terapkan` and the tables, and move the `setup.py` grants. Migrate.
- [ ] **Step 4:** Run these, all expected ok, unchanged:
  - `bench --site bpt.localhost execute bpt.akses._check`
  - `bench --site bpt.localhost execute bpt.peran._check`
  - `bench --site bpt.localhost execute bpt.blokir._check`
- [ ] **Step 5:** Commit `feat(akses): project switches onto DocPerms, pages, reports and icons`.

### Task 4: Server gate and boot by feature

**Files:**
- Modify: `bpt/peran.py`. In `saring`, after the existing checks, add a `METODE_FITUR` table from `blokir.panggilan()` to a feature, refused with 403 "Fitur ini tidak aktif untuk peran Anda." when `not akses.boleh(fitur)`. In `boot`, pop the sidebars, icons, pages and workspace of every feature that is off. `_boot_tertutup` stays the fail-closed fallback.
- Modify: `bpt/hooks.py`: `has_permission` and `permission_query_conditions` → `akses.boleh_doc` and `akses.kondisi` for every doctype in `DOCTYPE_FITUR`. Use list form where a hook already exists, ANDed (e.g. `["bpt.peran.kondisi_situs", "bpt.akses.kondisi"]`).
- Modify: `bpt/akses.py` (`kondisi(user) -> str`, `boleh_doc(doc, ptype, user) -> bool`, `fitur_doctype(doctype) -> str | None`)
- Modify: `bpt/api.py` (`twin_snapshot`, `peta`: `bpt_live`), `bpt/dasbor.py` (`data`, `hari_terakhir`: `dasbor`), `bpt/asisten.py` `_penanya` (`asisten`), `bpt/suara.py` `ucap` and `ucapan_unduh` (`suara`), `bpt/cetak.py` `laporan`/`pdf` and `saring`'s `export_query` (`unduh`). Each refuses with the same 403 text. None of these checked the page role before (risk noted by the code map).
- `METODE_FITUR` covers:
  - `asisten.tanya`, `asisten.unduh` → `asisten`
  - `suara.*` → `suara`
  - `api.twin_snapshot`, `api.peta` → `bpt_live`
  - `dasbor.*` → `dasbor`
  - `query_report.run` by report name → `rekap` / `status_stasiun`
  - `export_query` → `unduh`
  - `spbe.data` → `data_kendaraan`
  - `akun_pemilik.*` → `pengguna_bengkel`
  - `akun.daftar|simpan_user|sandi_sementara|reset_2fa|ganti_sandi` → `pengguna_pertamina`

**Interfaces:**
- Consumes: `akses.boleh`, `DOCTYPE_FITUR`.
- Produces: `akses.kondisi(user: str) -> str` returns `""` when allowed and `"1=0"` when not. `akses.boleh_doc(doc, ptype: str, user: str) -> bool | None` returns `None` when allowed, so Frappe's own permission decides, and `False` when not. Both are wrapped in try/except: on error, fall back to `BAWAAN`, never raise.

- [ ] **Step 1:** Extend `akses._check`, rolled back, as `operator.smd`, `pertamina` and an SPBE User from `seed_demo`:
  - Pertamina with `rekap` off: `query_report.run("Rekap Harian")` through `saring` raises 403, and `boot` has no Rekap Harian;
  - `operator.smd` with `asisten` off: `asisten.tanya` raises 403;
  - `operator.smd` with `stok` off: `frappe.get_list("Stock Entry")` is empty, and `frappe.has_permission` on one SMD Stock Entry is False;
  - SPBE User with `retest` on: `frappe.get_list("Retest Tabung")` returns 0 rows (Review Focus 4);
  - Pemilik BPT of a Pro company with `bpt_live` on: `boot` has no `bpt-live`, and `api.twin_snapshot` answers the "Belum ada BPT…" text or 403, never data;
  - with Setelan Akses rows deleted and a broken row inserted, `peran.boot` returns a dict for every demo user and never raises (Review Focus 3).
- [ ] **Step 2:** Run the check. Expected: fails.
- [ ] **Step 3:** Implement. Restart `bench start` (hooks.py changed), then clear-cache.
- [ ] **Step 4:** Run these, all expected to pass:
  - `bench --site bpt.localhost execute bpt.akses._check`
  - `bench --site bpt.localhost execute bpt.peran._check`
  - `bench --site bpt.localhost execute bpt.asisten._check`
  - `bench --site bpt.localhost execute bpt.suara._check`
  - `bench --site bpt.localhost execute bpt.blokir._check`
  - `bench --site bpt.localhost execute bpt.cetak._check`
- [ ] **Step 5:** Commit `feat(akses): server gate and boot follow the switches`.

### Task 5: Pertamina, MOR and Admin Pertamina sign in on the cloud

**Files:**
- Modify: `bpt/replikasi/akun.py`:
  - `terlarang(roles)`, sumber branch: a role in `PERAN_SALINAN` is refused only when no role of the user has `login` on (`akses.peran_boleh`). Owner and operator roles in sumber are also refused when their `login` is off. The salinan branch is unchanged.
  - `_jaga_admin` allows mode sumber too.
- Modify: `bpt/blokir.py` `HALAMAN_MODE` (`pengguna-pertamina`: salinan, sumber), `MODE_PENGGUNA`, and `_pengguna_terlihat` (on the cloud an Admin Pertamina keeps the Pengguna icon).
- Modify: `bpt/pasang.py` `cloud()`: optional `ADMIN_EMAIL` makes the first Admin Pertamina, like `onprem()`. Update `periksa` (`:635-638`), which must no longer fail on a cloud Pertamina user. Update `tools/pasang_server.sh` header and the `Makefile` `setup-cloud` variables.
- Modify the checks that assert the old refusal:
  - `replikasi.akun._check` `:1448-1454`, `:1690-1761` and part 2 `:2067`: in sumber, Pertamina is allowed with `login` on and refused with `login` off;
  - `akun_pemilik._check` `:557`;
  - `pasang._check` `:766-775`.

**Interfaces:**
- Consumes: `akses.peran_boleh`, `akses.simpan`'s session end (Task 2).
- Produces: none new.

With `BAWAAN`, the cloud accepts all three Pertamina roles (with OTP). With `login` switched off, the cloud refuses them exactly as today.

- [ ] **Step 1:** Edit the checks first:
  - at the defaults, a Pertamina user signs in on the cloud with OTP;
  - with `login` off, the old refusals hold unchanged (same texts and audit lines);
  - Review Focus 1: switch Pertamina's `login` back off with `akses.simpan` while a real session of a throwaway Pertamina user exists. The next WSGI request with that `sid` answers 401 and the Sessions row is gone (part 2 style: commits, cleans up in `finally`).
- [ ] **Step 2:** Run `bench --site bpt.localhost execute bpt.replikasi.akun._check`. Expected: fails on the sumber block.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run these, all expected to pass:
  - `bench --site bpt.localhost execute bpt.replikasi.akun._check`
  - `bench --site bpt.localhost execute bpt.replikasi.akun._check_admin`
  - `bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check`
  - `bench --site cloud.localhost execute bpt.pasang._check`
  - `bench --site bpt.localhost execute bpt.replikasi.auth._check`
- [ ] **Step 5:** Commit `feat(akun): Pertamina roles sign in on the cloud when their switch allows`.

### Task 6: Alokasi and SPK edited on the cloud while no on-prem is connected

**Changed 2026-11-24 (final):** execute this task, with one rule added on top of the steps below. `akses.ada_salinan() -> bool` returns True when the site config `bpt_replikasi_klien` is set, and True also when reading it fails (fail closed). When it is True, every sumber refusal of today applies unchanged:
- `cek_tulis` (both modules);
- the `baca_saja_cloud` Property Setter;
- `jaga_berkas`.

The Setelan Akses screen shows the two rows locked. Add to the checks:
- with `bpt_replikasi_klien` set through `konfig_uji`, a Pertamina save is refused with `TOLAK_CLOUD`;
- with it unset, the save passes.

#### Alokasi and SPK edited on the cloud

**Files:**
- Modify: `bpt/alokasi.py`:
  - `cek_tulis` in sumber: refuse a figure change only when the saving user lacks `alokasi_ubah`. Replication-flagged writes stay allowed.
  - `baca_saja_cloud`: no read-only Property Setter in sumber; remove the existing one on migrate.
  - `contoh()` stays refused on the cloud (sample data).
- Modify: `bpt/spk.py`: `cek_tulis` and `jaga_berkas` in sumber allow the user with `spk_ubah`. Deletes stay refused outside tunggal (history: cancel, never delete).
- Modify the checks: `alokasi._check_mode` (`:378+`), `spk._check` cloud block (`:666-689`), `peran._check` (`:1762-1769`).
- Known gap, to write in `.claude/rules/replikasi.md`: while on-prem is parked, the copy's `dorong_alokasi` and `dorong_spk` would still overwrite cloud edits if a copy ran. Decide the owner when on-prem returns.

**Interfaces:**
- Consumes: `akses.boleh`.
- Produces: none new.

- [ ] **Step 1:** Edit the checks, rolled back, in a faked sumber:
  - a Pertamina user with `alokasi_ubah` saves a figure;
  - a BPT User without it is refused with the old text;
  - a MOR user saves only its own MOR's row (scope unchanged);
  - an SPK upload by Pertamina with `spk_ubah` passes;
  - a delete is refused.
- [ ] **Step 2:** Run `bench --site bpt.localhost execute bpt.alokasi._check_mode` and `bench --site bpt.localhost execute bpt.spk._check`. Expected: fail.
- [ ] **Step 3:** Implement, then migrate.
- [ ] **Step 4:** Run the two checks plus `bench --site bpt.localhost execute bpt.peran._check`. Expected: pass.
- [ ] **Step 5:** Commit `feat(alokasi,spk): editable on the cloud per switch`.

### Task 7: SPBE gate linked to its SPBE, Data Kendaraan for SPBE owners and operators

**Files:**
- Modify: `bpt/bpt/doctype/spbe/spbe.json`: field `plant_floor` (Link Plant Floor, label "SPBE (lokasi)", unique, `link_filters` `bpt_jenis = SPBE`). Not reqd in JSON (old rows), but required by `spbe.py`'s `validate` in sumber for new rows. Bump `modified`.
- Modify: `bpt/replikasi/skema.py:124`: add `plant_floor` to SPBE's `field`.
- Modify: `bpt/peran.py`: `mor_spbe` becomes `lingkup_spbe(user) -> None | str | list[str]`:
  - None for all;
  - a MOR string for a MOR user;
  - a list of SPBE codes whose `plant_floor` is in the user's Plant Floor permissions, for Pemilik SPBE and SPBE User;
  - `""` for everyone else.
  `kondisi_spbe`, `kondisi_data_spbe`, `kondisi_langkah` and `boleh_spbe` use it (`spbe IN (...)`, escaped). Keep the `mor_spbe` name as a thin alias if other callers exist.
- Modify: `bpt/spbe.py` `PERAN_DATA` (`:547`): add Pemilik SPBE and SPBE User.
- Modify: `bpt/bengkel.py` and `bpt/public/js/bengkel.bundle.js` `spbeBaru`:
  - the Daftar SPBE dialog gets a required select "SPBE (lokasi)" listing SPBE Plant Floors without a gate row;
  - the insert goes through a new `bengkel.daftar_spbe(kode, nama_spbe, mor, kota, plant_floor)`, System Manager, mode sumber, instead of `frappe.client.insert`;
  - MOR defaults from the Plant Floor's `bpt_mor`.
- Modify: `bpt/setup.py` `pasang_situs`: no change (the gate row stays a separate step).

**Interfaces:**
- Consumes: Task 3 projection (Data Kendaraan page and icon roles for SPBE roles).
- Produces: `peran.lingkup_spbe(user: str) -> None | str | list[str]`, `bengkel.daftar_spbe(...) -> dict`.

- [ ] **Step 1:** Extend `bpt.spbe._check_data` and `bpt.bengkel._check`, rolled back:
  - `operator.tpm` reads only TPM's visits;
  - another SPBE's visits return an empty list;
  - `pemilik.smd` (dual role) reads TPM's visits and still its BPT's retests;
  - an SPBE gate row without `plant_floor` is read by nobody but Pertamina, MOR and System Manager;
  - `daftar_spbe` refuses a Plant Floor that is a BPT, one already linked, and a non-System Manager caller;
  - `bench --site bpt.localhost execute bpt.replikasi.skema._check` passes.
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement, then migrate and build. Restart `bench start` if hooks changed.
- [ ] **Step 4:** Run these, all expected to pass:
  - `bench --site bpt.localhost execute bpt.spbe._check_data`
  - `bench --site bpt.localhost execute bpt.spbe._check_kirim`
  - `bench --site bpt.localhost execute bpt.bengkel._check`
  - `bench --site bpt.localhost execute bpt.peran._check`
  - `node tools/kendaraan_desk.mjs`
- [ ] **Step 5:** Commit `feat(spbe): link the gate to its SPBE; owners and operators read their own`.

### Task 8: Whole-branch verification, docs, release prep

**Files:**
- Modify: `bpt/__init__.py` (`0.0.48`), `CLAUDE.md` (Commands: `akses._check`; App map: `bpt/akses.py`, Setelan Akses, the Developer link, the cloud Pertamina rule)
- Modify: `.claude/rules/peran.md`, `.claude/rules/replikasi.md`, `.claude/rules/blokir.md`, `.claude/rules/bengkel.md`, `docs/deploy-prep.md` (`setup-cloud ADMIN_EMAIL`)

- [ ] **Step 1:** Run `/run-checks` for everything touched, and also `tools/e2e_salinan.sh uji` on cloudbaru/onprembaru, and `CRAWL_SITE=cloud.localhost node tools/developer_desk.mjs`. Expected: all pass. Write down each result exactly.
- [ ] **Step 2:** Run the `leak-hunter` agent on the diff, the `docs-sync` agent, and the `docs-sweep` agent. Fix every finding, then rerun the affected checks.
- [ ] **Step 3:** Manual check in Chrome on `cloud.localhost`:
  - as Administrator, open Setelan Akses, switch Pertamina `rekap` off, and Pertamina's Laporan loses Rekap Harian without a dialog;
  - switch it back on.
- [ ] **Step 4:** Commit `docs: Setelan Akses` and `chore: v0.0.48`. Push branch `feat/setelan-akses` and open the PR with assignee and reviewer. Verify `gh pr view <n> --json assignees,reviewRequests`.
