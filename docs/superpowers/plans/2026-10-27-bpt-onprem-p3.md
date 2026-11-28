# BPT Hybrid P3: Mode Salinan (On-prem) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A site with `bpt_mode = salinan` (Pertamina's on-prem) pulls data from the cloud every minute, validates and
stores it as-is, archives what was deleted, reconciles every night, pushes Alokasi back to the cloud, and
only has Pertamina accounts (managed by Admin Pertamina, 2FA mandatory), without the Asisten.

**Architecture:** The package `bpt/replikasi/` grows: `cocok` (partition hashes in MariaDB, used by both sides, plus
the on-prem reconciliation), `periksa` (page validation, pure), `arsip` (DocType `Arsip Replikasi`), `salinan` (HTTP client,
page applier, scheduled round, Alokasi push, DocType `Status Replikasi`), `kunci` (read-only and what is switched off
on the copy), `akun` (account rules per mode, Admin Pertamina, 2FA, Page `pengguna-pertamina`). The cloud (`sumber.py`)
gets `ringkasan`, `daftar`, `ambil`, `alokasi`. A site without `bpt_mode` stays as it is now.

**Tech Stack:** Frappe `2231252`, upstream ERPNext (Abel's bench), MariaDB 11.8, Python 3.14, `requests` (shipped with Frappe),
werkzeug test `Client`, openssl (test CA).

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` revision 3: §5, §6.2 (new endpoints), §6.3,
§6.4, §6.5 (initial load at pilot scale), §6.6, §7, §7.1, §15 numbers 2, 3, 6; T6, T7, T12, T16, T17, T23, T25, T26, T27.
The existing code rules: `.claude/rules/replikasi.md` (including "Notes for P3").

## Global Constraints

- All the Global Constraints of the P1-P2 plan (`docs/superpowers/plans/2026-10-23-bpt-onprem-cloud-p1-p2.md`) still
  apply: off by default, checks exactly `mode() == "<value>"`, SQL columns only from `skema.kolom()`, generic errors to the
  client, logs without record contents/secrets/PEM, `konfig_uji` only in `_check`, authentication tested through real WSGI,
  Indonesian names + English comments + Indonesian UI without `__()`, Python 3.14 + ruff + tabs + lines ≤ 110, DocType JSON
  written by hand with `modified` bumped and Select starting with a blank option, restart `bench start` after editing
  `hooks.py`, English Conventional Commits without Claude attribution, no push.
- This machine's bench: `~/Desktop/Projects/pertamina/bpt-bench`, site `bpt.localhost` (mode tunggal, do not change its
  mode). Test other modes on this site only through `konfig_uji` + rollback; end-to-end tests on two new sites
  (Task 13).
- No error dialog on a screen in use; `boot` must not fail (`.claude/rules/blokir.md`). Refusals on the
  copy are prevented on the client first (locked form, read-only fields), the server is only the last fence.
- Applying a page: one page, one transaction; the cursor is written in the same transaction; any failure → a full rollback,
  the cursor does not advance, error status, the pause grows. Never half a page.
- Save as-is through `simpan.simpan`, never a controller. Rename through `frappe.rename_doc(..., merge=False)`
  with `frappe.flags.bpt_replikasi = True`. Delete = archive, never `frappe.delete_doc`.
- Limits: `salinan.HALAMAN = 500` log rows per pull, `salinan.HALAMAN_MAKS_PUTARAN = 20`, `salinan.DETIK_PUTARAN =
  50`, failure pause 60, 120, 240 ... at most 900 seconds with ±20 % jitter, connect timeout 10 s read 60 s, response
  at most 20 MB, child rows at most 40 per parent.
- Archive limit per page per DocType: more than `arsip.BATAS_JUMLAH = 100` rows, or more than `arsip.BATAS_PERSEN
  = 5` % of that DocType's local rows (with a minimum of 10), stops the round without applying anything.
- On-prem config (all file paths, secrets not in a plain site_config): `bpt_salinan_url`, `bpt_salinan_token_file`
  (`key:secret`, 0400), `bpt_salinan_sertifikat`, `bpt_salinan_kunci_privat`, `bpt_salinan_ca`, optional
  `bpt_salinan_proxy`.
- **Security per task (Abel 2026-10-27: every hole that a hacker or a cheater could use is patched properly right away).**
  The reviewer of each task must answer: who can call this (Guest, ordinary Desk, owner,
  Pertamina, machine, replication), what happens with malicious input (wrong type, too large, HTML, another name,
  replayed), and whether there is a path around the fence (raw SQL, `ignore_permissions`, `db.set_value`, cache).
  A task that touches a whitelist, auth, boot, permissions, or `replikasi/` runs the `leak-hunter` agent over that task's diff
  before the commit. A hole found is patched in that task too, with a check that locks it; not postponed
  and a comment is not enough.
- New role: `Admin Pertamina` (`akun.ADMIN`). Three copy roles: `akun.PERAN_SALINAN = (peran.PERTAMINA,
  peran.PERTAMINA_MOR, akun.ADMIN)`. Roles owned by the cloud: `akun.PERAN_CLOUD = (peran.PEMILIK, peran.OPERATOR, peran.MAX)`.

## Review Focus

1. Admin Pertamina tries to touch Administrator, System Manager, the replication user, or a user with an owner role through
   `akun.*` methods (a direct POST, not the screen). Must be refused with a generic text. Tested in Task 10 Step 1.
2. An older cloud (restored) or an old Alokasi submission arriving late overwrites newer figures. It must be
   skipped because `diubah` is not newer. Tested in Task 11 Step 1.
3. A page holding a rename A→B and a new record named A (a name reused in the cloud). Must: rename first, then
   save the new A, with no clash of child names (Jejak). Tested in Task 5 Step 1.
4. Reconciliation when the cloud is empty or far smaller (a failed restore, a new DB). It must stop and alarm, not
   archive or "repair" anything. Tested in Task 7 Step 1.
5. Rounds running at the same time (cron every minute + a manual `bench execute salinan.putaran`). The second must
   go straight home without writing. Tested in Task 6 Step 1.

---

### Task 1: Downtime Entry leaves `REPLIKA`

Spec §5 (revision 3).

**Files:**
- Modify: `bpt/replikasi/skema.py`, `bpt/replikasi/simpan.py` (`_check`), `.claude/rules/replikasi.md`

**Interfaces:**
- Produces: `skema.REPLIKA` without `"Downtime Entry"`; the order of the rest stays.

- [ ] **Step 1: Write the failing check.** In `skema._check` add `assert "Downtime Entry" not in REPLIKA` and
  `assert not log._aktif("Downtime Entry")` (inside `konfig_uji(bpt_mode="sumber")`).
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.skema._check` → fails.
- [ ] **Step 3: Remove the `Downtime Entry` entry from `REPLIKA`.** `TERLARANG` still holds `operator`. In
  `simpan._check`, the `Downtime Entry` count is still used as proof that the Workstation hook did not run (not because it is
  replicated). Grep `Downtime` in `bpt/replikasi/` and fix comments that became wrong.
- [ ] **Step 4: Run** `skema._check`, `simpan._check`, `log._check`, `sumber._check` → pass.
- [ ] **Step 5: Commit** `refactor(replikasi): stop replicating Downtime Entry`

### Task 2: Partition hashes and the reconciliation endpoints in the cloud

Spec §6.2, §6.4.

**Files:**
- Create: `bpt/replikasi/cocok.py` (the hash part; the on-prem reconciliation is added in Task 7)
- Modify: `bpt/replikasi/sumber.py`

**Interfaces:**
- Consumes: `skema.REPLIKA`, `skema.ANAK`, `skema.kolom`, `skema.baca`, `sumber._jaga`.
- Produces:
  - `cocok.EMBER = 64`; `cocok.PARTISI = {"Workstation Type": None, "Plant Floor": None, "Workstation":
    "plant_floor", "Tabung LPG": "ember", "Retest Tabung": "plant_floor,tanggal"}`.
  - `cocok.ringkasan(dari: date, sampai: date) -> dict[str, dict[str, list[int, str]]]`: per DocType, partition key
    (text: `""` total, `"<plant_floor>"`, `"<ember>"`, `"<plant_floor>|<YYYY-MM-DD>"`) → `[count, hash_hex16]`.
    Retest Tabung only for `tanggal` in `[dari, sampai]`; other DocTypes always all. Hash per row =
    `CONV(LEFT(MD5(CONCAT_WS(0x1f, <backticked columns>)), 16), 16, 10)` `BIT_XOR`ed per partition; for Retest Tabung
    the parent hash is XORed with the hashes of its Jejak rows (a join to the parent, columns `skema.kolom("Jejak Proses Tabung")` +
    `parent`). NULL columns go through `IFNULL(..., '')` so `CONCAT_WS` does not skip them.
  - `cocok.daftar(doctype: str, partisi: str) -> dict[str, str]`: name → row hash (the same way), at most
    `cocok.DAFTAR_MAKS = 5000`; more → `frappe.ValidationError`.
  - `sumber.ringkasan(versi, dari, sampai)` GET, `sumber.daftar(versi, doctype, partisi)` GET,
    `sumber.ambil(versi, doctype, nama)` GET (`nama` a JSON list ≤ 500, returns `skema.baca`). All three do `_jaga()`
    first, broken parameters → 417 "Parameter tidak valid. ID", date range ≤ 400 days, `max_statement_time = 30`,
    audit `ok` with the count. `METODE` becomes `(tarik, ringkasan, daftar, ambil)` (Task 11 adds `alokasi`).

- [ ] **Step 1: Write the failing check** `cocok._check()` (rollback): `r1 = ringkasan(h, h)` for the last seed day;
  change the `tebal_cat` of one retest that day through raw SQL without touching `modified` → the hash of that BPT-day partition
  changes, other partitions the same; put the value back → the hash returns equal to `r1` (row order has no effect);
  change the `hasil` of one Jejak row → its parent's hash changes; `daftar("Retest Tabung", key)` holds all the names of that partition
  and the hash of the changed row differs; `daftar` for a partition > `DAFTAR_MAKS` (monkeypatched to 3) → `ValidationError`.
  Add to the `sumber._check` WSGI part: `ringkasan`, `daftar`, `ambil` with complete headers → 200; with an ordinary
  Desk token → 403; `ambil` with 501 names → 417.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.cocok._check` → fails (the module does not exist yet).
- [ ] **Step 3: Implement** per Interfaces. Docstring of `cocok.py`: why hashes in MariaDB (exactly the same on both sides,
  without pulling rows into Python, holds for 600 BPTs).
- [ ] **Step 4: Run** `cocok._check`, `sumber._check`, `replikasi.auth._check` → pass. Record the duration of `ringkasan`
  over 35 days on the seed site (for P4).
- [ ] **Step 5: Commit** `feat(replikasi): content hashes per partition and the reconciliation endpoints`

### Task 3: Page validation (`periksa.py`)

Spec §6.3 "Full validation before writing", T6, T23.

**Files:**
- Create: `bpt/replikasi/periksa.py`

**Interfaces:**
- Consumes: `skema.REPLIKA`, `skema.ANAK`, `skema.kolom`, `frappe.get_meta`.
- Produces:
  - `class HalamanDitolak(frappe.ValidationError)` with `.alasan: str` (a short code, e.g. `"pola-nama:Retest
    Tabung"`), without record contents.
  - `periksa.halaman(h: dict, kursor: int, versi: int) -> dict`: returns the cleaned page (fields outside
    `kolom()` are dropped and counted in `h["_dibuang"]`), or raises `HalamanDitolak`. One violation = the whole
    page is refused.
  - `periksa.POLA_NAMA = {"Retest Tabung": r"^RTB-\d{7}$", "Jejak Proses Tabung": r"^RTB-\d{7}-\d{2}$"}`; other DocTypes:
    1-140 characters, no control characters and no `` < > " ' & ` ``.
  - `periksa.POLA_BUKTI = r"^(IMG-[A-Za-z0-9-]{1,80}\.jpg)?$"`.

  Rules: `versi == sumber.VERSI`; required keys (`rekaman`, `hapus`, `ganti_nama`, `urutan_terakhir`, `ada_lagi`);
  `urutan_terakhir >= kursor` (going backwards is refused); only DocTypes in `REPLIKA`; the type per fieldtype of the local meta (Int/Long Int
  → `int` not `bool`; Float/Currency/Percent → a number; Check → 0/1; Date `YYYY-MM-DD`; Datetime; Time; Data/Link/Select
  → `str` ≤ the field length or 140); Select ∈ the local meta options; child rows ≤ 40 per parent, child names patterned and unique within the
  page; `rekaman` total ≤ `sumber.BATAS_HALAMAN`; ganti_nama names (old and new) patterned; `gabung: True` refused
  (the copy never merges).

- [ ] **Step 1: Write the failing check** `periksa._check()` (no writes): a valid page from this site's `sumber.halaman` passes
  and is the same after cleaning; then one case per rule, each case `HalamanDitolak` with the expected `alasan`: name
  `RTB-1<script>`, `bukti` `../../etc/passwd`, `status` `"Hilang"`, `p1` `"35"` (str), `p1` `True`,
  41 child rows, DocType `User`, `gabung: True`, `urutan_terakhir = kursor - 1`, `versi = 2`, date `2026-13-01`.
  A foreign field `{"owner": "x@y"}` in a record → passes, is dropped, `_dibuang == 1`.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.periksa._check` → fails.
- [ ] **Step 3: Implement** per Interfaces.
- [ ] **Step 4: Run** `periksa._check` → passes.
- [ ] **Step 5: Commit** `feat(replikasi): validate every page before the copy writes it`

### Task 4: Archive (`arsip.py`, DocType `Arsip Replikasi`)

Spec §6.3 "Delete becomes archive", A7, T7.

**Files:**
- Create: `bpt/bpt/doctype/arsip_replikasi/{__init__.py,arsip_replikasi.json,arsip_replikasi.py}`, `bpt/replikasi/arsip.py`

**Interfaces:**
- Produces:
  - DocType `Arsip Replikasi` (autoname `autoincrement`, no Desk screen for non-admins): `ref_doctype` Data, `nama`
    Data, `isi` Long Text (JSON of the parent + child rows, all local columns), `urutan` Long Int, `waktu` Datetime, `status`
    Select (`\nDiarsip\nDipulihkan\nDihapus`). Read permission: System Manager, `Admin Pertamina`; write: none (code only).
  - `arsip.BATAS_JUMLAH = 100`, `arsip.BATAS_PERSEN = 5`.
  - `arsip.lewat_batas(doctype: str, n: int) -> bool`.
  - `arsip.arsipkan(doctype: str, nama: list[str], urutan: int) -> int`: copy the rows (a local `select *` is fine: it does not go on
    the wire) + children into `Arsip Replikasi`, then SQL `delete` the parent and children. Names that do not exist are skipped. No commit.
  - `arsip.pulihkan(arsip_nama: str) -> None` and `arsip.hapus_permanen(arsip_nama: str) -> None`: System
    Manager only (a bench command by our team with written approval from Admin Pertamina), commit, `audit`.

- [ ] **Step 1: Write the failing check** `arsip._check()` (rollback, `konfig_uji(bpt_mode="salinan")`): one seed Retest
  is archived → gone from the parent table and Jejak, one `Arsip Replikasi` row whose `isi` holds all its rows;
  `pulihkan` → the rows come back identical (compare `frappe.db.sql("select * ...")` before and after, children too);
  `lewat_batas("Retest Tabung", 101)` True, `lewat_batas("Workstation Type", 1)` False if local ≥ 20 rows and
  True if 10 % of 10 local rows; `arsipkan` of a name that does not exist → 0.
- [ ] **Step 2: Run** `bench --site bpt.localhost migrate` then `bench --site bpt.localhost execute
  bpt.replikasi.arsip._check` → fails.
- [ ] **Step 3: Implement** the DocType (hand-written JSON, `.claude/rules/frappe-json.md`) and `arsip.py`.
- [ ] **Step 4: Run** migrate, `arsip._check`, `blokir._check`, `peran._check` → pass.
- [ ] **Step 5: Commit** `feat(replikasi): archive instead of delete on the copy`

### Task 5: Page applier and `Status Replikasi`

Spec §6.3 (save, rename, after commit), §15 number 3, Review Focus 3.

**Files:**
- Create: `bpt/bpt/doctype/status_replikasi/{__init__.py,status_replikasi.json,status_replikasi.py}`,
  `bpt/replikasi/salinan.py`

**Interfaces:**
- Consumes: `periksa.halaman`, `simpan.simpan`, `arsip.arsipkan`, `arsip.lewat_batas`, `peran.sinkron`,
  `alokasi.sinkron`, `utils.publish`.
- Produces:
  - Single DocType `Status Replikasi`: `kursor` Long Int, `tahap` Select (`\nNormal\nGagal\nBerhenti`), `alasan` Data
    (a short code), `sukses_terakhir` Datetime, `gagal_terakhir` Datetime, `gagal_berturut` Int, `jeda_detik` Int,
    `jalan_lagi` Datetime, `data_per` Datetime (the `waktu_server` of the last applied page), `rekaman_total` Long
    Int, `alokasi_terkirim` Datetime, `alokasi_penuh` Date. Read: System Manager, Admin Pertamina, Pertamina, Pertamina
    MOR (the badge). Write: none (code only).
  - `salinan.PENGGUNA = "Administrator"` (`oleh` for `simpan`; on-prem has no replication user).
  - `salinan.terapkan(h: dict, kursor: int) -> frappe._dict` (`rekaman`, `hapus`, `ganti_nama`, `plant_floor`:
    the set of BPT names that changed, `struktur`: bool whether a Plant Floor/Workstation changed). Order: `periksa.halaman`; if
    `arsip.lewat_batas` for any DocType → `HalamanDitolak("batas-arsip:<doctype>")` before writing; then
    ganti_nama (condition: old exists, new does not yet; otherwise → `HalamanDitolak("ganti-nama")`), `simpan` per DocType
    in `REPLIKA` order, `arsipkan` for `hapus`, then `Status Replikasi.kursor = h["urutan_terakhir"]` and `data_per`.
    No commit. A record whose Link target to a `REPLIKA` DocType does not exist locally or on the page →
    `HalamanDitolak("link:<doctype>.<field>")`. A Link to Company is not checked (Company is not copied).
  - `salinan.setelah_commit(hasil: frappe._dict) -> None`: `frappe.clear_document_cache` for what changed; if
    `struktur` → `peran.sinkron()` and `alokasi.sinkron()`; `utils.publish(pf)` once per BPT.

- [ ] **Step 1: Write the failing check** `salinan._check_terapkan()` (rollback, `konfig_uji(bpt_mode="salinan")`),
  synthetic pages shaped like a `tarik` response:
  1. Workstation Type `"Cek Salinan A"` + Plant Floor and a new Retest (name `RTB-99xxxxx`) with Jejak → stored,
     `creation`/`modified` the same as the page, `owner == PENGGUNA`, `Tabung LPG.jumlah_retest` does not change (no
     `after_insert`), the cursor in `Status Replikasi` = `urutan_terakhir`.
  2. A second page: ganti_nama `A → B` and a new record named `A` on the same page → both `A` and `B` exist, `B` carries the
     old contents (Review Focus 3); a Retest whose two parents swap names within one page does not clash on child names.
  3. ganti_nama to a name that already exists → `HalamanDitolak("ganti-nama")`, nothing changes (compare the number of
     rows and the cursor after `frappe.db.rollback(save_point=...)`).
  4. `hapus` of 101 Retests → `HalamanDitolak("batas-arsip:Retest Tabung")`, nothing is archived.
  5. A Retest whose `tabung` does not exist → `HalamanDitolak("link:Retest Tabung.tabung")`.
  6. A Plant Floor whose `bpt_mor` moves → `struktur` True, and `setelah_commit` makes the new MOR's Pertamina MOR user
     able to read that BPT (`frappe.has_permission` as `mor3@contoh.test` after moving it to MOR 3).
- [ ] **Step 2: Run** migrate then `bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan` →
  fails.
- [ ] **Step 3: Implement** the DocType and `terapkan`/`setelah_commit`. Use a savepoint in the check, not in running code.
- [ ] **Step 4: Run** `_check_terapkan`, `simpan._check`, `periksa._check` → pass.
- [ ] **Step 5: Commit** `feat(replikasi): apply a validated page atomically on the copy`

### Task 6: HTTP client and the scheduled round

Spec §6.3 (schedule, HTTP client, own cursor, on failure, on a lost connection), §6.5, Review Focus 5.

**Files:**
- Modify: `bpt/replikasi/salinan.py`, `bpt/hooks.py`

**Interfaces:**
- Consumes: `terapkan`, `setelah_commit` (Task 5); `sumber.VERSI`.
- Produces:
  - `salinan.Klien`: `__init__()` reads the config (Global Constraints), the token file and certificate must exist and not be
    world-readable (else `frappe.ValidationError("config-salinan")`). Methods `tarik(kursor, batas) -> dict`,
    `ringkasan(dari, sampai) -> dict`, `daftar(doctype, partisi) -> dict`, `ambil(doctype, nama) -> list`,
    `alokasi(baris: list) -> dict`. One `requests.Session`: `cert=(sertifikat, kunci_privat)`, `verify=ca`,
    `allow_redirects=False`, `proxies` from `bpt_salinan_proxy`, timeout `(10, 60)`, `stream=True` with a 20 MB limit,
    header `Authorization: token key:secret`. Status ≠ 200 → `salinan.GagalSumber(status, short_message)`; 417 with
    "Kursor di depan sumber" or "Kursor terlalu lama" → `salinan.KursorDitolak`.
  - `salinan.putaran(klien: Klien | None = None) -> str`: only `mode() == "salinan"` (else go home with `"bukan-salinan"`);
    `GET_LOCK("bpt_salinan:<db>", 0)` busy → `"sibuk"`; `tahap == "Berhenti"` → `"berhenti"`; `now < jalan_lagi` →
    `"jeda"`. Loop until `DETIK_PUTARAN` or `HALAMAN_MAKS_PUTARAN` or `not ada_lagi`: `tarik(kursor, HALAMAN)` →
    `terapkan` → `commit` → `setelah_commit`. Then `dorong_alokasi(klien)` (Task 11). Success → `tahap Normal`,
    `gagal_berturut 0`. `HalamanDitolak` → rollback, `tahap Berhenti`, `alasan`. `KursorDitolak` → `tahap Berhenti`,
    `alasan "kursor-di-depan"`/`"kursor-terlalu-lama"`. `GagalSumber`/network → rollback, `tahap Gagal`, the next
    `jeda_detik`, `jalan_lagi`. All through `replikasi.audit(hasil=..., halaman=..., rekaman=..., ms=...)`.
  - `salinan.lanjutkan() -> str` (System Manager, bench): `tahap Normal`, `jalan_lagi` empty.
  - `salinan.muat_awal(batas: int = 1000) -> str` (bench, our team): `putaran` repeated with no time limit until
    `not ada_lagi`, a commit per page, can be stopped and resumed (§6.5).
  - `hooks.scheduler_events["cron"] = {"* * * * *": ["bpt.replikasi.salinan.putaran_terjadwal"]}`;
    `putaran_terjadwal()` = a `putaran()` that never raises (errors are recorded in the status and the audit).

- [ ] **Step 1: Write the failing check** `salinan._check_putaran()` (rollback; a fake client, a small class in the check that
  returns consecutive pages): three pages → `kursor` = the third page's `urutan_terakhir`, `data_per`
  filled; the second page broken (`HalamanDitolak`) → the cursor stops at the first page and `tahap Berhenti`; a client
  raising `GagalSumber` three times → `jeda_detik` 60, 120, 240 (±20 %) and `gagal_berturut 3`; `KursorDitolak` →
  `Berhenti`/`kursor-di-depan`; `konfig_uji(bpt_mode="sumber")` → `"bukan-salinan"`; the lock held by a second DB connection
  (a new `frappe.db.__class__`, pattern `log._check` part 2) → `"sibuk"` without writes (Review Focus 5); `Klien()`
  with a token file of mode 0644 → `ValidationError`.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.salinan._check_putaran` → fails.
- [ ] **Step 3: Implement** `Klien`, `putaran`, `putaran_terjadwal`, `lanjutkan`, `muat_awal`; add the cron in
  `hooks.py`. Ask Abel to restart `bench start`, then `clear-cache`.
- [ ] **Step 4: Run** `_check_putaran`, `_check_terapkan` → pass; `bench --site bpt.localhost execute
  bpt.replikasi.salinan.putaran_terjadwal` on the tunggal site → `"bukan-salinan"` without writes.
- [ ] **Step 5: Commit** `feat(replikasi): the on-prem puller, every minute, with backoff and a stop state`

### Task 7: On-prem reconciliation

Spec §6.4, T16, Review Focus 4.

**Files:**
- Modify: `bpt/replikasi/cocok.py`, `bpt/hooks.py`

**Interfaces:**
- Consumes: `cocok.ringkasan`, `cocok.daftar` (local, Task 2), `Klien.ringkasan/daftar/ambil` (Task 6),
  `simpan.simpan`.
- Produces:
  - `cocok.cocokkan(klien, dari: date, sampai: date) -> dict` (`diperbaiki`, `lebih`: a list of `{doctype, nama}`,
    `partisi_beda`). Partitions whose hash differs → `daftar` of both sides → a name is missing or the hash differs → `ambil` per 500 →
    `simpan` (one transaction per partition, commit). Names in excess locally → only recorded, never deleted.
  - Anomaly: the cloud total of a DocType < 50 % of the local total with local ≥ 20, or the cloud is empty while local is not →
    stop before repairing anything, `Status Replikasi.tahap Berhenti`, `alasan "cloud-anjlok"`.
  - `cocok.malam()` (daily, last 35 days) and `cocok.penuh()` (weekly, all partitions per 400 days) in
    `scheduler_events`, only mode salinan, skipped if `tahap == "Berhenti"`.

- [ ] **Step 1: Write the failing check** `cocok._check_salinan()` (rollback; a fake client that answers from the local functions
  `cocok.ringkasan/daftar` and `skema.baca` over "cloud" data recorded before the local data is damaged): change the `tebal_cat` of
  one retest and delete another retest through SQL → `cocokkan` returns `diperbaiki == 2` and both come back
  identical; add a local retest that is not in the cloud → `lebih` holds it and its row stays; a fake client
  that answers an empty summary → `Berhenti`/`cloud-anjlok` and nothing changes (Review Focus 4).
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan` → fails.
- [ ] **Step 3: Implement**; add `daily` `cocok.malam` and `weekly` `cocok.penuh` in `hooks.py`.
- [ ] **Step 4: Run** `cocok._check_salinan`, `cocok._check` → pass.
- [ ] **Step 5: Commit** `feat(replikasi): nightly reconciliation that repairs, reports extras and stops on a collapse`

### Task 8: Read-only and what is switched off on the copy

Spec §7 (read-only, what is switched off, `ensure_setup`), §15 numbers 2 and 6, T17.

**Files:**
- Create: `bpt/replikasi/kunci.py`
- Modify: `bpt/hooks.py`, `bpt/peran.py` (`boot`), `bpt/public/js/blokir.bundle.js`, `bpt/public/js/asisten.bundle.js`,
  `bpt/asisten.py`, `bpt/setup.py` (`seed_demo`, the company loop in `ensure_setup`), `bpt/stok.py` (`tutup_kemarin`),
  `bpt/blokir.py`

**Interfaces:**
- Produces:
  - `kunci.tolak_tulis(doc, method=None)`: doc_events `"*"` `before_insert`, `validate`, `on_trash`, `before_rename`;
    in mode salinan, a `REPLIKA` DocType (and `ANAK` children) without `frappe.flags.bpt_replikasi` → `frappe.throw("Data ini
    salinan dari cloud dan tidak bisa diubah di sini.", frappe.PermissionError)`.
  - Boot (`peran.boot`, all users including admin): `bootinfo.bpt_mode = mode()`, `bootinfo.bpt_hanya_baca =
    list(REPLIKA)` on the copy else `[]`, `bootinfo.bpt_asisten = asisten.aktif()`.
  - `asisten.aktif() -> bool`: `mode() != "salinan"`. `tanya` and `unduh` start with `if not aktif(): frappe.throw(...,
    frappe.PermissionError)`. `asisten.bundle.js` does not install the button if `!frappe.boot.bpt_asisten`.
  - `blokir.bundle.js`: a form of a DocType in `bpt_hanya_baca` → `frm.disable_form()` and no buttons; its list without New.
  - On the copy: `seed_demo` → `frappe.throw` (not a dialog: it is called from bench); `stok.tutup_kemarin` goes home with
    nothing; `blokir` closes Delivery Note, Stock Entry, Warehouse, Customer, Item, Bin, Stock Ledger Entry, and
    `/api/method/frappe.core.doctype.user.user.sign_up`; `ensure_setup` only processes the default company (§15 number 2).

- [ ] **Step 1: Write the failing check** `kunci._check()` (rollback, `konfig_uji(bpt_mode="salinan")`): `insert`,
  `save`, `delete_doc`, `rename_doc` of a Workstation Type as Administrator → `PermissionError` each; with
  `frappe.flags.bpt_replikasi = True` → passes; Alokasi Tabung can still be saved (not in `REPLIKA`); a fake boot
  (`frappe._dict()` through `peran.boot`) holds `bpt_hanya_baca == list(REPLIKA)` and `bpt_asisten is False`;
  `asisten.tanya(...)` → `PermissionError` without calling the API; `seed_demo()` → `ValidationError`;
  `stok.tutup_kemarin()` does not create a Stock Entry; `blokir.blokir()` holds Delivery Note. In `konfig_uji(bpt_mode=
  None)` everything is back as it is now (boot `bpt_asisten is True`, `bpt_hanya_baca == []`).
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.kunci._check` → fails.
- [ ] **Step 3: Implement**; edit `hooks.py` (doc_events `"*"` gets four more events); restart `bench start`,
  `clear-cache`, `bench build --app bpt`.
- [ ] **Step 4: Run** `kunci._check`, `blokir._check`, `peran._check`, `asisten._check`, `pengiriman._check`,
  `setup._check_seed`, then `node tools/desk_crawl.mjs` and `node tools/asisten_desk.mjs` (mode tunggal does not change:
  the Asisten button is still there) → pass.
- [ ] **Step 5: Commit** `feat(replikasi): the copy is read-only, without the Asisten, stock, DOs or sign-up`

### Task 9: Accounts per mode and 2FA

Spec §7.1 (Pertamina accounts only on-prem, 2FA), T27.

**Files:**
- Create: `bpt/replikasi/akun.py`
- Modify: `bpt/hooks.py`, `bpt/setup.py` (`ensure_setup`, `_login_demo`, demo user creation)

**Interfaces:**
- Produces:
  - `akun.ADMIN = "Admin Pertamina"`, `akun.PERAN_SALINAN`, `akun.PERAN_CLOUD` (Global Constraints).
  - `akun.terlarang(roles: set[str]) -> set[str]`: on sumber `roles & PERAN_SALINAN`, on salinan `roles & PERAN_CLOUD`,
    on tunggal `set()`.
  - `akun.cek_user(doc, method=None)`: a User `validate` doc_event; `terlarang` not empty → `frappe.throw("Peran ini
    tidak dipakai di server ini.", frappe.ValidationError)`.
  - `akun.cek_login(login_manager)`: the `on_session_creation` hook; a user with a `terlarang` role → `frappe.throw(...,
    frappe.AuthenticationError)` (the session is not made), audit `tolak:akun-mode`.
  - `akun.pastikan()` called by `ensure_setup` after `pastikan_mode`: the Role `Admin Pertamina` exists (`desk_access` 1);
    on the copy: System Settings `enable_two_factor_auth = 1`, `two_factor_method = "OTP App"`,
    `bypass_2fa_for_retricted_ip_users = 0`, `force_user_to_reset_password = 90`, `otp_issuer_name = "PERTA PAS"`, and
    `Role.two_factor_auth = 1` for `PERAN_SALINAN`. In other modes it does not touch the 2FA settings (P5 turns it on
    for owners in the cloud).
  - Demo: on sumber the Pertamina demo users (`setup.PERTAMINA_USER`, `setup.MOR_USER`) are not created and `_login_demo`
    skips them; on the copy there are no demo users at all (`seed_demo` is already refused).

- [ ] **Step 1: Write the failing check** `akun._check()` (rollback): in `konfig_uji(bpt_mode="sumber")` saving a new user
  with a Pertamina role → `ValidationError`; a demo owner can still be saved; in `konfig_uji(bpt_mode="salinan")`
  a user with `Pemilik BPT` → `ValidationError`, with `Pertamina MOR` → passes; `cek_login` with a fake login_manager
  (`frappe._dict(user=...)`) for an owner on the copy → `AuthenticationError`; `akun.pastikan()` on the copy →
  `two_factor_is_enabled_for_(<test Pertamina user>)` True and System Settings matching the values above; on tunggal
  `terlarang({...all...}) == set()`.
- [ ] **Step 2: A real login through WSGI** (the commit part of `akun._check`, pattern `replikasi.auth._check`, a throwaway user
  `cek-akun@contoh.invalid` with a Pertamina role, deleted in `finally`): in `konfig_uji(bpt_mode="sumber")` `POST
  /api/method/login` → fails without that user's `sid` cookie. Note: `konfig_uji` only applies in this process; the
  WSGI request is in the same process, so it applies.
- [ ] **Step 3: Run** `bench --site bpt.localhost execute bpt.replikasi.akun._check` → fails.
- [ ] **Step 4: Implement**; `hooks.py`: `on_session_creation = ["bpt.replikasi.akun.cek_login"]`, doc_events User
  `validate` → `akun.cek_user` (beside the existing `on_update`). Restart `bench start`, `clear-cache`.
- [ ] **Step 5: Run** `akun._check`, `peran._check`, `replikasi.auth._check`, `setup._check_seed` → pass;
  `bench --site bpt.localhost migrate` clean (the tunggal site's 2FA settings do not change).
- [ ] **Step 6: Commit** `feat(replikasi): Pertamina accounts only on the copy, owners only on the cloud, 2FA on the copy`

### Task 10: The Admin Pertamina screen (`pengguna-pertamina`)

Spec §7.1 (Admin Pertamina, temporary password, audit), T26, Review Focus 1.

**Files:**
- Modify: `bpt/replikasi/akun.py`, `bpt/blokir.py` (`HALAMAN_BOLEH`, method permission), `bpt/setup.py` (Has Role for
  the Page/icon if needed)
- Create: `bpt/bpt/page/pengguna_pertamina/{__init__.py,pengguna_pertamina.json,pengguna_pertamina.js}`,
  `bpt/desktop_icon/pengguna.json`

**Interfaces:**
- Consumes: `akun.ADMIN`, `akun.PERAN_SALINAN`, `peran.MOR`, `peran.atur_mor` (through `peran.ubah` in User
  `on_update`).
- Produces (all `@frappe.whitelist(methods=["POST"])` except `daftar` GET; all start with `_jaga_admin()`: mode
  salinan and role `ADMIN`, else `frappe.PermissionError` with text "Tidak diizinkan."):
  - `akun.daftar() -> list[dict]`: users whose BPT roles are ⊆ `PERAN_SALINAN` and not empty: `email`, `nama`,
    `peran` (one of the three), `mor`, `aktif`, `login_terakhir`.
  - `akun.simpan_user(email: str, nama: str, peran: str, mor: str | None = None, aktif: int = 1) -> dict`: create or
    change; `peran ∈ PERAN_SALINAN`; `mor ∈ peran.MOR_OPSI` required for Pertamina MOR and emptied for the others;
    `user_type "System User"`; the user's BPT roles are replaced with exactly `peran` (non-BPT roles are never added).
    The target is refused if: Administrator, Guest, has System Manager, has `replikasi.PERAN`, has a role outside
    `PERAN_SALINAN` from the list of BPT roles, or is the admin themself with `aktif = 0`. Saves through `frappe.get_doc` +
    `flags.ignore_permissions` inside this function only.
  - `akun.sandi_sementara(email: str) -> str`: a random password `secrets.token_urlsafe(12)` (16 characters), `update_password`,
    then `last_password_reset_date = today - 91 days` so Frappe forces a password change at login
    (`frappe/auth.py` `force_user_to_reset_password`), returned once, never logged.
  - `akun.reset_2fa(email: str) -> None`: delete the defaults `<user>_otplogin` and `<user>_otpsecret`
    (`frappe.twofactor.clear_default`), without an email.
  - `akun.buat_admin(email: str) -> str`: bench only (our team), mode salinan, create a user with roles `ADMIN` and
    `Pertamina`, return the temporary password.
  - Every action: `akun.audit(aksi, target, **field)` → one JSON line in `logs/bpt.akun.log` (pattern `replikasi.audit`,
    logger `bpt.akun`), without passwords.
  - Page `pengguna-pertamina` (roles: `Admin Pertamina`): a user table, an add/change form, the buttons "Sandi sementara" (a dialog
    that shows the password once) and "Reset 2FA". Indonesian text. Desktop icon "Pengguna" (role `Admin Pertamina`).

- [ ] **Step 1: Write the failing check** `akun._check_admin()` (rollback, `konfig_uji(bpt_mode="salinan")`, a test
  admin user and target created in the check, `frappe.set_user(admin)`): `simpan_user` creates a Pertamina MOR with `MOR 3` →
  `peran.ubah` writes the MOR 3 permissions; switch to Pertamina → `bpt_mor` empty; `sandi_sementara` → `check_password` passes
  with that password and `LoginManager.force_user_to_reset_password()` True for that user; `reset_2fa` deletes the OTP
  defaults. Refusals (Review Focus 1), each a `PermissionError` or `ValidationError` without change:
  `simpan_user("Administrator", ...)`, a target with System Manager, a target with `Replikasi BPT`, a target with
  `Pemilik BPT`, `peran="System Manager"`, the admin deactivating themself, an ordinary Pertamina user (not admin) calling
  `daftar`, and all the methods in `konfig_uji(bpt_mode="sumber")`. `logs/bpt.akun.log` holds the actions and no password.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.replikasi.akun._check_admin` → fails.
- [ ] **Step 3: Implement** the methods, Page, icon; allow the Page and methods in `blokir` (follow the skill `/blokir-access`).
- [ ] **Step 4: Run** `akun._check_admin`, `akun._check`, `blokir._check`, `peran._check` → pass; `bench build
  --app bpt`.
- [ ] **Step 5: Commit** `feat(replikasi): Admin Pertamina manages Pertamina accounts on the copy`

### Task 11: Push Alokasi on-prem → cloud

Spec §6.6, T25, Review Focus 2.

**Files:**
- Modify: `bpt/replikasi/sumber.py`, `bpt/replikasi/salinan.py`, `bpt/alokasi.py`, `bpt/setup.py` (Property
  Setter), `bpt/bpt/doctype/alokasi_tabung/alokasi_tabung.json`, `bpt/replikasi/log.py` (`TULIS_TERCATAT`),
  `bpt/hooks.py`

**Interfaces:**
- Consumes: `_jaga` (cloud), `Klien.alokasi` (Task 6), `Status Replikasi.alokasi_terkirim`/`alokasi_penuh`.
- Produces:
  - Field `Alokasi Tabung.diubah_salinan` (Datetime, read_only, hidden, permlevel 1).
  - `sumber.alokasi(versi, baris)` `@frappe.whitelist(methods=["POST"])`, goes into `METODE`: `_jaga()`; `baris` a JSON list
    ≤ 1000 of `{"bpt": str, "alokasi_harian": int 0..100000, "annealing": 0|1, "diubah": "YYYY-MM-DD HH:MM:SS[.ffffff]"
    ≤ now + 5 minutes}`; one violation → 417 "Parameter tidak valid. ID". Per row: not there → `tidak_ada`;
    `diubah <= diubah_salinan` → `lewat`; else `frappe.db.set_value(DT, bpt, {alokasi_harian, annealing,
    diubah_salinan}, update_modified=False)` with `frappe.flags.bpt_replikasi`. Returns `{"versi", "id",
    "diterima": n, "lewat": n, "tidak_ada": [..≤50]}`; audit `ok` with the count.
  - Cloud read-only: in mode sumber `setup.ensure_setup` installs a Property Setter `read_only = 1` for
    `alokasi_harian` and `annealing` (other modes: removes it); `alokasi.cek_tulis(doc, method)` (doc_event Alokasi
    Tabung `validate`): on sumber, a change to those two fields without `frappe.flags.bpt_replikasi` → `PermissionError`;
    `alokasi.contoh()` is refused on sumber.
  - `salinan.dorong_alokasi(klien) -> dict`: on-prem rows `modified >= alokasi_terkirim` (or all if
    `alokasi_penuh != today`), per 1000; success → `alokasi_terkirim = max(modified)` sent, `alokasi_penuh = today`
    if it was a full push. A failure does not stop the pull round (status reason `alokasi-gagal`, tried again next round).

- [ ] **Step 1: Write the failing check.** `sumber._check` WSGI part (commit, cleanup in `finally`): POST two rows
  for the seed BPT → `diterima 2` and the DB values change, `modified` does not change; send the same again → `lewat 2`; a row
  with an older `diubah` → `lewat` and the value does not go backwards (Review Focus 2); `alokasi_harian = -1`, `annealing = 2`,
  1001 rows, `diubah` an hour ahead → 417 and nothing changes; an unknown name → `tidak_ada`; an ordinary Desk token →
  403. `salinan._check_alokasi()` (rollback, a fake client that records what is sent): change one on-prem Alokasi →
  `dorong_alokasi` sends exactly that row with exactly the fields `{bpt, alokasi_harian, annealing, diubah}`; call again
  without a change → sends 0 rows (except the daily full push); `alokasi_penuh` yesterday → sends all rows.
  `alokasi._check_mode()` (rollback): in `konfig_uji(bpt_mode="sumber")` a `doc.save()` that changes `alokasi_harian`
  → `PermissionError`; `contoh()` → `ValidationError`; the `read_only` Property Setter exists after `ensure_setup` only on
  sumber.
- [ ] **Step 2: Run** the three checks → fail.
- [ ] **Step 3: Implement**; add the cloud's `set_value` line to `log.TULIS_TERCATAT` with the reason "Alokasi Tabung is not
  in REPLIKA"; `hooks.py` doc_event Alokasi Tabung `validate`. Restart `bench start`, migrate, `clear-cache`.
- [ ] **Step 4: Run** `sumber._check`, `salinan._check_alokasi`, `alokasi._check_mode`, `log._check`,
  `peran._check` (Alokasi per role) → pass.
- [ ] **Step 5: Commit** `feat(replikasi): Alokasi flows back from the copy to the cloud`

### Task 12: "Data per" badge in BPT Live

Spec §7 (badge), §6.3 "On a lost connection".

**Files:**
- Modify: `bpt/api.py`, `bpt/public/js/bpt_live.bundle.js`, `bpt/blokir.py` (if the method needs to be allowed)

**Interfaces:**
- Produces: `api.status_salinan() -> dict | None` (whitelist GET): on the copy `{"data_per": str, "jeda_menit": int,
  "tahap": str}` from `Status Replikasi`; in other modes `None`. The bundle: if not `None`, a badge "Data per HH:MM" in the
  corner of BPT Live, a warning class if `jeda_menit > 10` with the text "Data tertunda", polled every 60 seconds, cleaned up
  when the page is left. `twin.js` is not touched.

- [ ] **Step 1: Write the failing check**: `kunci._check` gets `api.status_salinan()` on tunggal `is None` and on the
  copy holding three keys with the correct `jeda_menit` for a `data_per` 15 minutes ago.
- [ ] **Step 2: Run** `kunci._check` → fails.
- [ ] **Step 3: Implement**; `bench build --app bpt`.
- [ ] **Step 4: Run** `kunci._check`, `node tools/twintest.mjs`, `node tools/peta_desk.mjs` → pass (tunggal without the
  badge).
- [ ] **Step 5: Commit** `feat(bpt-live): data age badge on the copy`

### Task 13: End-to-end test on two sites

Done 2026-10-27 (0dff7e7, 5ff506a, 507b91c; crawl of the copy's screens: 4c6929f, 1fcda6c).

Spec §6.5, §6.6, §11 (partly; the real nginx and negative tests in P4).

**Files:**
- Create: `tools/ca_dev.sh`, `tools/gerbang_dev.py`, `tools/e2e_salinan.sh`
- Modify: `.claude/rules/tools.md`

**Interfaces:**
- Produces:
  - `tools/ca_dev.sh <folder>`: openssl, a test CA + a server certificate `localhost` + a client certificate `onprem`, keys 0600,
    prints the SHA-256 DER fingerprint of the client certificate.
  - `tools/gerbang_dev.py --dengar 127.0.0.1:8443 --ke http://127.0.0.1:8001 --host cloud.localhost --ca ... --cert ...
    --key ... --gerbang-file ...`: a stand-in for nginx for dev only (stdlib `http.server` + `ssl`, requires a client certificate
    from the test CA). Only forwards `/api/method/<sumber.METODE>`; **overwrites** `X-BPT-Gerbang`,
    `X-BPT-Sertifikat` (`quote` PEM), `X-BPT-IP` (the client address), removes `X-Forwarded-For`. Only listens on
    127.0.0.1. Docstring: not for servers, nginx in P4.
  - `tools/e2e_salinan.sh`: the order of tests below, fails at the first wrong step.

- [ ] **Step 1: Needed from Abel.** In Abel's terminal (needs the MariaDB root password): `bench new-site cloud.localhost` and
  `bench new-site onprem.localhost`, `install-app erpnext bpt`, setup wizard. Before `install-app bpt`: `bench --site
  cloud.localhost set-config bpt_mode sumber` and `bench --site onprem.localhost set-config bpt_mode salinan`
  (§7: `bpt_mode` before install). Claude does not run `new-site`.
- [ ] **Step 2: Prepare.** Cloud: `seed_demo` (two BPTs are enough: `seed_demo(days=1)`), `log.isi_awal`, `buat_klien`, fill in
  `bpt_replikasi_gerbang` and `bpt_replikasi_klien` (fingerprint from `ca_dev.sh`, ip `127.0.0.1/32`). On-prem: fill in the config
  `bpt_salinan_*` (URL `https://localhost:8443`), `akun.buat_admin`. Run `gerbang_dev.py`.
- [ ] **Step 3: Run** `tools/e2e_salinan.sh`. What must pass:
  1. `salinan.muat_awal` → the number of Retests, Tabungs, Workstations, Plant Floors on-prem = cloud; `cocok.cocokkan` 35 days →
     `diperbaiki 0`, `lebih []`.
  2. Change the status of one Workstation and rename one Workstation Type in the cloud; create and cancel a DO in the cloud →
     `putaran` → on-prem follows (the Tabung status is Siap Kirim again).
  3. Delete one Retest in the cloud → on-prem: gone from the table, present in `Arsip Replikasi`.
  4. Change one BPT's Alokasi on-prem → `putaran` → the cloud value is the same, the cloud `modified` does not change.
  5. Turn off `gerbang_dev.py` → `putaran` → `tahap Gagal`, pause 60; turn it on again, wait for the pause → `Normal`.
  6. Log in on-prem as a demo owner → refused; log in to the cloud as a Pertamina user (forced in by SQL in the cloud for the
     test) → refused.
  7. BPT Live on-prem as admin shows the "Data per" badge; the Asisten button is not there.
- [ ] **Step 4: Commit** `test(replikasi): end-to-end copy between two local sites through a dev mTLS gate`

### Task 14: Close phase P3

**Files:**
- Modify: `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/peran.md`, `.claude/rules/asisten.md`,
  `.claude/rules/blokir.md`, `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` (status, builder
  decisions that differ from the spec), `docs/deploy-prep.md` (on-prem config, egress, 2FA)

- [ ] **Step 1:** Run `/run-checks`: every `_check` in CLAUDE.md plus `cocok`, `periksa`, `arsip`, `salinan`
  (`_check_terapkan`, `_check_putaran`, `_check_alokasi`), `kunci`, `akun` (`_check`, `_check_admin`),
  `alokasi._check_mode`; `uvx ruff check bpt tools` and `uvx ruff format --check` on the changed files.
- [ ] **Step 2:** Agent `leak-hunter` over the P3 diff (focus: `akun.*`, `sumber.alokasi`, `kunci`, boot). Clear the findings
  with a check that locks each finding.
- [ ] **Step 3:** Agents `docs-sync` and `docs-sweep` with the list of changed files; fix the docs that became wrong
  (CLAUDE.md: the new `_check` commands, App map `bpt/replikasi/`, the new cron, role Admin Pertamina).
- [ ] **Step 4: Commit** `docs: P3 copy mode, accounts and Alokasi push`

## Outside this plan

- The real nginx, negative tests through nginx, load test (P4). Hardening, owner 2FA in the cloud, cosign (P5). Outgoing alarms
  (email/SIEM) and the runbook (P7). SSO (P8). The machine path: `docs/superpowers/plans/2026-10-27-bpt-mesin-api.md`.
