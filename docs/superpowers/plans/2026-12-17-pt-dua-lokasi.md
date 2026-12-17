# One PT, a BPT and an SPBE: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Company may hold one BPT site and one SPBE site, onboarded from the Bengkel page, scoped per site, deactivated per site, one owner and one package per PT.

**Architecture:** Keep Company as the PT. Narrow scope by the site's kind where it was by company (gudang, stock and DO features, operator site kind). Add `bengkel.tambah_lokasi` beside `buat_bengkel`/`buat_spbe` on the shared `_pasang` path. Move `aktifkan` from company to Plant Floor.

**Tech Stack:** Frappe (Python 3.14), MariaDB, Desk JS bundles. Tests are module `_check()` functions run with `bench --site bpt.localhost execute bpt.<module>._check` (rolled back).

**Spec:** `docs/superpowers/specs/2026-12-17-pt-dua-lokasi-design.md`

## Global Constraints

- Worktree `~/Desktop/Projects/pertamina/bpt-dua-lokasi`, branch `feat/pt-dua-lokasi`. The bench (`~/Desktop/Projects/pertamina/bpt-bench`) is pointed at this worktree for the duration (both `apps/bpt` and `env/lib/python3.14/site-packages/bpt.pth`); restore both to `~/Desktop/Projects/pertamina/bpt` at the end.
- `__version__` becomes `0.0.106` (`bpt/__init__.py`).
- UI text Indonesian, written directly; code comments, docstrings, docs and commits English. No em dash anywhere.
- Behaviour hangs off module-level UPPER_CASE tables; extend tables, not special cases (`.claude/rules/code-style.md`).
- Every bypass or rule added is replayed in that module's `_check`, rolled back.
- Never set `developer_mode`; DocType JSON edits bump `modified` by hand.
- Shell: one simple command per call, no `$(...)`, loops or subshells; read with Read/Grep, edit with Edit/Write.
- No commit carries Claude attribution.
- Restart `bench start` (`make dev` from the worktree with `BPT_BENCH`) after a `hooks.py` change; this plan should need none.

## Review Focus

1. An SPBE operator in a Max PT that also has a BPT opening `/desk/stock-entry`, `/desk/delivery-note`, `/desk/customer`, `/desk/warehouse`, Stock Ledger report: must list nothing (Task 1 `_cek_dua_lokasi`).
2. Deactivating the SPBE of a two-site PT while the owner is signed in: owner stays signed in, SPBE operator and PC SPBE are cut, BPT PC keeps reporting (Task 3 check).
3. A double click on "+ Tambah SPBE": second call refused "already has an SPBE", nothing half made (Task 2 check: call twice).
4. A PT whose only site is deactivated: "+ Tambah ..." refused until reactivated (Task 2 check).
5. A BPT added to an SPBE-first PT that is on Pertamina's registered list: one Alokasi row, linked, no extra map pin (Task 2 check against `alokasi.terdaftar()`).

---

### Task 0: Point the bench at the worktree

- [ ] Replace the symlink `bpt-bench/apps/bpt` with one to the worktree, and the one path line in `bpt.pth` with the worktree path. Record the old values in the final report.
- [ ] `make dev` from the worktree (env `BPT_BENCH=~/Desktop/Projects/pertamina/bpt-bench`) in the background; wait for `http://bpt.localhost:8001/login` 200; `bench --site bpt.localhost migrate`.
- [ ] Baseline: `bench --site bpt.localhost execute bpt.bengkel._check`, `bpt.peran._check`, `bpt.akses._check`, `bpt.pengguna._check` all pass before any change (note any pre-existing failure; do not fix unrelated ones).

### Task 1: Scope by site kind

**Files:** Modify `bpt/peran.py` (`atur`, new `_cek_dua_lokasi` called from `_check`), `bpt/akses.py` (`TANPA_CAKUPAN`, `_check`), `bpt/stok.py` (`ensure_masters`), `bpt/pengguna.py` (`sebelum`, `_check`).

**Interfaces:**
- Produces: `peran.PERAN_GUDANG = (PEMILIK, OPERATOR)`: the roles that get the company's root Warehouse permission.
- Produces: `akses.TANPA_CAKUPAN[peran.PEMILIK_SPBE]` and `[peran.OPERATOR_SPBE]` = `{"stok": "SPBE tidak pakai gudang", "kirim": "SPBE tidak pakai DO"}`.
- Produces: `pengguna` refusal text `"Lokasi tidak cocok dengan peran: BPT User di BPT, SPBE User di SPBE."`.

- [ ] **Step 1: failing check** `peran._cek_dua_lokasi()`: inside the rollback, a throwaway Max Company "PT Uji Dua Lokasi (cek)" (abbr `UDL`) with a BPT site (stations, gudang via `setup.pasang_situs(contoh=False)`) and an SPBE site named `<PT> - SPBE`, one Stock Entry, one Delivery Note and one Customer (`bpt_perusahaan` = the company) on the BPT side; users: owner (Pemilik BPT + Pemilik SPBE, `atur(owner, company)`), BPT User (`atur(op, company, bpt_pf)`), SPBE User (`atur(op, company, spbe_pf)`). Assert as the SPBE User: `frappe.get_list` of Stock Entry, Stock Ledger Entry, Delivery Note, Customer, Warehouse, Bin each `== []`; Workstation list holds only SPBE stations; no Warehouse User Permission. As the BPT User: no SPBE Workstation. As the owner: both sites' Workstations, the Stock Entry and DO. Reuse `_boot`/`_sebagai` helpers already in `peran.py` and the throwaway-record cleanup pattern of `_cek_spbe`.
- [ ] **Step 2:** run `bench --site bpt.localhost execute bpt.peran._check`: expect FAIL on the SPBE User's Stock Entry list.
- [ ] **Step 3:** `atur`: compute `root` only when `set(PERAN_GUDANG) & set(frappe.get_roles(user))`; else no Warehouse rows. `akses.TANPA_CAKUPAN`: the two SPBE entries. `stok.ensure_masters`: fill `warehouse` only on Plant Floors with `bpt_jenis` BPT.
- [ ] **Step 4:** `pengguna.sebelum`: for BPT User / SPBE User, refuse when the chosen site's `bpt_jenis` is not the role's kind; add both cases to `pengguna._check`. Add to `akses._check`: `daftar()["terkunci_peran"]` holds `stok` and `kirim` for both SPBE roles and `boleh("stok", <spbe user>)` is False even when the stored rows say on.
- [ ] **Step 5:** run `bpt.peran._check`, `bpt.akses._check`, `bpt.pengguna._check`, `bpt.blokir._check`: all PASS. Also `bpt.peran._check`'s existing `_cek_spbe_contoh` (CNR) still passes.
- [ ] **Step 6:** commit `feat(peran): scope gudang, stock and DOs by site kind`.

### Task 2: `bengkel.tambah_lokasi` and one owner per PT

**Files:** Modify `bpt/bengkel.py` (`tambah_lokasi`, `_pasang`, `daftar`/`_kartu`, `buat_pemilik`/`_pemilik_lama`, whitelist set in `_check`, new `_cek_dua_lokasi`), maybe `bpt/setup.py` (`pasang_situs` accepting an explicit Plant Floor name and an existing Company), maybe `bpt/alokasi.py` (registered-row link by Company name for a renamed BPT site).

**Interfaces:**
- Consumes: Task 1 scope.
- Produces: `@frappe.whitelist(methods=["POST"]) tambah_lokasi(company, jenis, kode, lintang=None, bujur=None, kota="", wilayah="") -> dict` answering `{plant_floor, company, spbe}` (`spbe` the gate row name for jenis SPBE, else None). Refusals as `Salah(field, text)`: `company` "Perusahaan tidak ada." / "Lokasi PT ini nonaktif. Aktifkan dulu."; `jenis` "PT ini sudah punya BPT." / "PT ini sudah punya SPBE."; `kode` the existing code rules (`RE_KODE`, taken, leftover Workstation, gate row name taken for SPBE).
- Produces: `bengkel.saran_kode(company, jenis) -> str` (abbr + "S"/"B", cut to 5, upper; used by `daftar`).
- Produces: `daftar()` card keys added: `lokasi` (the Plant Floor name), `jenis`, `saudara` (`{plant_floor, jenis, kode}` or None), `saran_kode` (only when `saudara` is None).
- Produces: owner refusal text `TEKS_PEMILIK_PT = "PT ini sudah punya pemilik ({email}). Pakai akun pemilik PT ini."`.
- Plant Floor name of the added site: `f"{company} - SPBE"` / `f"{company} - BPT"`; MOR, coordinates, city, region default to the existing site's.

- [ ] **Step 1: failing check** `bengkel._cek_dua_lokasi()` on the faked cloud already used by `_check`: a BPT made by `buat_bengkel`, then `tambah_lokasi(company, "SPBE", "<abbr>S")`: one Company, SPBE Plant Floor `<PT> - SPBE` with 8 stations, gate row linked with the site's MOR, coordinates equal to the BPT's; calling it again refused on `jenis`; `buat_pemilik(spbe_pf, <BPT owner>, akun_lama=1)` gives the owner Pemilik SPBE and both sites' Plant Floor permissions; another e-mail refused with `TEKS_PEMILIK_PT`; `daftar()` cards of both carry each other in `saudara`. Reverse: an SPBE made by `buat_spbe` then `tambah_lokasi(company, "BPT", ...)`: 19 stations, gudang made, Alokasi row (one per BPT, `alokasi.sinkron`). With the BPT site deactivated, `tambah_lokasi` refused on `company`. Add `tambah_lokasi` to the exact whitelist set.
- [ ] **Step 2:** run `bpt.bengkel._check`: FAIL (no `tambah_lokasi`).
- [ ] **Step 3:** implement on `_pasang` (one savepoint, `GAGAL` on half-made, station count check, gate row for SPBE) with the explicit Plant Floor name and the existing Company (skip Company creation and package write; `pasang_situs` must not skip the insert because the Company exists). Lock the Company row first, then the "already has that kind" check as a locking read. Audit `bengkel:tambah_lokasi`.
- [ ] **Step 4:** `buat_pemilik`: if the company has another enabled owner (either owner role) and the e-mail differs, refuse `TEKS_PEMILIK_PT`; `_pemilik_lama` judges "already owner here" by the site's owner role, so the PT's BPT owner may take Pemilik SPBE of the same company.
- [ ] **Step 5:** check the registered list: a BPT added to an SPBE-first PT named as a registered PT must link that registered Alokasi row (fold by Company name when the Plant Floor name is `<PT> - BPT`); assert one row and `api.peta` sends no extra copy for it.
- [ ] **Step 6:** run `bpt.bengkel._check`, `bpt.bengkel._check_paralel`, `bpt.alokasi._check_otomasi`, `bpt.setup._check_seed`: PASS.
- [ ] **Step 7:** commit `feat(bengkel): add an SPBE or a BPT to an existing PT`.

### Task 3: Deactivate per site

**Files:** Modify `bpt/bengkel.py` (`aktifkan`, `_company_bengkel`, `_nonaktif`, `_lantai`, `SQL_PERUSAHAAN_HIDUP`, `SQL_NONAKTIF` users), `bpt/replikasi/akun.py` (`bengkel_nonaktif`), `bpt/replikasi/akun_pemilik.py` (`simpan_user`'s nonaktif check), `bpt/perangkat.py` (only if `tambah` must judge its own site).

**Interfaces:**
- Produces: `@frappe.whitelist(methods=["POST"]) aktifkan(plant_floor, aktif) -> dict` (replaces `company`).
- Produces: `akun.bengkel_nonaktif(user)`: operator refused when any of ITS Plant Floor permissions is deactivated; owner refused when none of its sites is active.

- [ ] **Step 1: failing check** in `bengkel._cek_dua_lokasi` (after Task 2's part): with PCs activated via the existing `_pc_aktif` helper on both sites and an operator per site: `aktifkan(spbe_pf, 0)` disables the SPBE operator and PC SPBE, clears SPBE waiting codes, leaves the BPT operator, PC BPT and owner enabled; `bengkel_nonaktif` refuses the SPBE operator only; `perangkat.tambah(bpt_pf, "BPT")` still works; then `aktifkan(bpt_pf, 0)`: owner disabled; `aktifkan(spbe_pf, 1)`: owner back (marked), BPT operator still off. Existing single-site cases in `_check` keep passing with the new argument.
- [ ] **Step 2:** run `bpt.bengkel._check`: FAIL.
- [ ] **Step 3:** implement. Keep the Company row lock first, locking reads, `_TanpaLogout`, the marks (`User.bpt_nonaktif_bengkel`) and "only marked come back".
- [ ] **Step 4:** run `bpt.bengkel._check`, `bpt.bengkel._check_paralel`, `bpt.replikasi.akun_pemilik._check`, `bpt.replikasi.akun._check`, `bpt.perangkat._check_umur`, `bpt.peran._check` (`_cek_nonaktif`): PASS.
- [ ] **Step 5:** commit `feat(bengkel): deactivate one site of a PT`.

### Task 4: Bengkel page

**Files:** Modify `bpt/public/js/bengkel.bundle.js`.

**Interfaces:** Consumes Task 2's `tambah_lokasi`, `daftar` keys and Task 3's `aktifkan(plant_floor, aktif)`.

- [ ] **Step 1:** card: sub line shows `lokasi` when it differs from the company; chip "juga punya SPBE <kode>" / "juga punya BPT <kode>" from `saudara`, clicking switches tab, fills the search with the code and scrolls to it. Footer: "+ Tambah SPBE" on an active BPT card without `saudara`, "+ Tambah BPT" on an active SPBE card without `saudara`.
- [ ] **Step 2:** "+ Tambah ..." dialog: Kode (prefilled `saran_kode`, `RE_KODE` check in the browser), Koordinat (prefilled from the card, `uraiKoordinat`), Kota, Wilayah (prefilled), MOR and Paket read-only; "Buat" calls `tambah_lokasi`; then the owner dialog with `akun_lama` ticked and the PT owner's e-mail filled; then Tambah PC (SPBE: jenis SPBE with the new gate row picked).
- [ ] **Step 3:** Nonaktifkan / Aktifkan lagi send `plant_floor`; confirm text names the site. Paket change: when `saudara` exists, confirm "Paket berlaku untuk BPT dan SPBE PT ini."; refetch `daftar` after.
- [ ] **Step 4:** every value through `esc`; `bench build --app bpt`; drive it with Playwright on `cloud.localhost` (mode sumber) as a System Manager session made by the bench (`frappe.flags.bpt_sesi_bench`, as `tools/e2e_salinan.sh crawl` does) or note it as untested if the cloud site cannot be signed into without OTP. Screens: card chip, dialog, nonaktif one site. No dialog error, no console error.
- [ ] **Step 5:** commit `feat(bengkel): Tambah SPBE / Tambah BPT and per-site Nonaktif on the page`.

### Task 5: Version, docs, review, checks

- [ ] Bump `__version__` to `0.0.106`.
- [ ] Update `.claude/rules/bengkel.md` (SPBE Baru / one site per company text, `tambah_lokasi`, `aktifkan(plant_floor)`, one owner per PT), `.claude/rules/peran.md` ("one per company" lines, `PERAN_GUDANG`, SPBE `TANPA_CAKUPAN`), `CLAUDE.md` (App map `bpt/bengkel.py`, "One site per company" line, Packages, the `bengkel._check` description), `docs/TODO.md` if it lists this.
- [ ] Run the `leak-hunter` agent on the branch diff; fix every confirmed finding and replay it in the owning `_check`.
- [ ] Run `docs-sync` (and `docs-sweep`) on the changed files; fix what they find.
- [ ] `/run-checks` for the changed modules; record every command and result.
- [ ] Restore the bench links to `~/Desktop/Projects/pertamina/bpt`, `make dev` from there, migrate (the main checkout's code).
- [ ] Commit, push branch, open PR (assignee `marcoabelz`, reviewer `supportusahaai`, English, no attribution). Do not merge, release or deploy.
