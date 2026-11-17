# Bengkel Baru Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A System Manager on the cloud (mode sumber) registers a bengkel, its owner and its machine accounts from one Desk page, with no terminal step.

**Architecture:** A new server module `bpt/bengkel.py` (whitelisted, mode sumber, System Manager) reuses the existing pieces: one shared BPT-creation function split out of `setup.py`, `peran.atur`, `akun.beri_sandi_sementara`/`reset_otp`, and a file-less core split out of `mesin.buat_mesin`. A new Page `bengkel` with `public/js/bengkel.bundle.js` draws the list and the dialogs. A replicated `Plant Floor.bpt_nonaktif` carries the "Nonaktif" state to BPT Live, Alokasi, Laporan and Pertamina's copy.

**Tech Stack:** Frappe (develop 2231252) + ERPNext, Python 3.14, Desk Page + bundle JS, MariaDB; Playwright for the e2e.

**Spec:** `docs/superpowers/specs/2026-11-06-bengkel-baru-design.md` (approved by Abel 2026-11-06). Read it first.

## Global Constraints

- Work on branch `feat/bengkel-baru`. Never commit the unrelated uncommitted files already on it (`Makefile`, `tools/lokal.sh`, `README.md`, `CLAUDE.md`, `.claude/rules/asisten.md`, `.claude/rules/tools.md`, `.claude/skills/run-checks/SKILL.md`, the P4 plan): `git add` only the files of your task. If your task must edit one of those files, stop and ask.
- Bench: `$BPT_BENCH` (on this Mac `~/Desktop/Projects/pertamina/bpt-bench`), site `bpt.localhost` (mode tunggal). Run checks with `cd $BPT_BENCH && bench --site bpt.localhost execute <dotted>`. Start it with `make dev` from the repo. Restart `bench start` (`make dev`) and `bench --site bpt.localhost clear-cache` after editing `hooks.py`.
- Shell (every agent): one simple command per Bash call, no `$(...)`, backticks, `for`/`while` or `( )`; read and search with Read/Grep/Glob; edit with Edit/Write; never `rm -rf`.
- Every new method in `bpt/bengkel.py`: first line `_jaga(aksi)`; works only when `replikasi.mode() == "sumber"` exactly; caller is Administrator or holds System Manager in its own Has Role rows (`akun.peran_user`, never `frappe.get_roles`); refusal through `akun._tidak(aksi, target, alasan)`.
- A secret (temporary password, `key:secret`) appears only in that one response: never in `akun.audit`, `bpt.akun.log`, Error Log, boot or a URL. Methods returning one run under `akun._tertutup(aksi)`. Typed passwords travel in a parameter named `pwd_sementara`.
- Indonesian UI text, no `__()`. Names, abbreviation and BPT code refused when they hold any of `` < > " ' & ` `` (`utils.NAMA_HTML` / `utils.nama_aman`'s rule).
- No error dialog on a kept screen: validation messages are drawn under the field by the bundle (call with `frappe.call({..., silent: true})` or `error` handler that suppresses the msgprint, the pattern of `pengguna.bundle.js`).
- Writes to Plant Floor / Workstation go through documents (doc_events log them). Any `db.set_value`/SQL on a replicated DocType calls `log.catat`/`catat_banyak` and gets a `log.TULIS_TERCATAT` entry (`log._check` fails otherwise).
- DocType / Page / workspace JSON edited by hand: bump `modified`.
- Code style `.claude/rules/code-style.md`: Indonesian names, English docstrings and comments, module docstring with "(Abel 2026-11-06)", UPPER_CASE tables.
- Copy (verbatim):
  - registered name typed: `PT ini sudah ada di daftar Pertamina, pilih dari daftar.`
  - existing bengkel: `PT ini sudah terdaftar sebagai bengkel.`
  - secret dialog header: `pasang.KOP_RAHASIA` ("SIMPAN SEKARANG, tidak ditampilkan lagi")
  - marker: `Nonaktif`

## Review Focus

1. **A half-made bengkel.** ERPNext's Company insert fails half way (chart of accounts, a duplicate abbr race): expect nothing left behind (no Company, gudang, Plant Floor or Workstation), one readable message, no Error Log. Task 3 test `_cek_gagal_tengah`.
2. **Name that differs only in case or spaces** ("pt budi  gas utama ") from a registered PT or an existing bengkel: expect the refusal, not a second Alokasi row or map dot. Task 3 test `_cek_lipat`.
3. **Double click / two tabs.** "Bengkel Baru" or "Tambah Pemilik" sent twice: expect the second refused cleanly (exists), never two owners or a 500. Task 4 test `_cek_dua_kali`.
4. **Machine name collision across BPTs or with a rotated machine**: "Buat mesin" with a name already used at that BPT must refuse, not rotate (old key must keep working). Task 4 test `_cek_mesin_ada`.
5. **Deactivated bengkel's back doors**: the owner re-enabling an operator through `akun_pemilik.simpan_user`, a machine posting with a still-cached key, `reset_pemilik` on a deactivated owner. Expect refusals while `bpt_nonaktif` is set. Task 4 test `_cek_nonaktif_pintu`.

---

### Task 1: Shared BPT creation, `bpt_nonaktif`, stock skip for real bengkel

**Files:**
- Modify: `bpt/setup.py` (`_pastikan_situs` + the Workstation loop of `_seed_situs` become `pasang_situs`; new custom field)
- Modify: `bpt/replikasi/skema.py` (`Plant Floor` `field` tuple)
- Modify: `bpt/stok.py` (`tutup_kemarin`)
- Modify: `bpt/pengiriman.py` (`_check`)

**Interfaces:**
- Produces: `setup.pasang_situs(s: dict, contoh: bool = True) -> str` returns the Plant Floor name. `s` has the keys of `setup._S` (`pf`, `kode`, `company`, `kota`, `wilayah`, `mor` int, `lintang`, `bujur`) plus optional `abbr` (default `kode`). Creates Company (lang `id`), `_tanpa_akuntansi`, `stok.ensure_masters`, Plant Floor (`bpt_data_contoh = int(contoh)`, `bpt_target_harian` 2000, `bpt_operator_keliling` 0), the 18 Workstations of `STATIONS` named `f"{kode}-{no:02d} {name}"`. Idempotent like today.
- Produces: custom field `Plant Floor.bpt_nonaktif` (Check, label "Nonaktif", permlevel 1, read_only 1, insert_after `bpt_mor`, in_list_view 1).

- [ ] **Step 1: Write the failing assertions**
  - In `setup._check_seed` add: `pasang_situs` exists and `_seed_situs` calls it (assert `"pasang_situs" in inspect.getsource(_seed_situs)`); every seeded Plant Floor has `bpt_data_contoh == 1` and `bpt_nonaktif == 0`.
  - In `skema` nothing new to write: `skema._check` already fails on an unclassified field.
  - In `pengiriman._check` add `_cek_tanpa_contoh()`: set a seeded Plant Floor's `bpt_data_contoh` to 0 with `db.set_value` inside the check's rollback, assert `"<that pf>"` is not in the list `stok.bpt_tutup()` returns, then roll back.
- [ ] **Step 2: Run, expect failures**
  Run: `bench --site bpt.localhost execute bpt.setup._check_seed` → FAIL (`pasang_situs` missing). `bench --site bpt.localhost migrate` then `bench --site bpt.localhost execute bpt.replikasi.skema._check` → FAIL naming `Plant Floor.bpt_nonaktif` (after Step 3's field exists). `bench --site bpt.localhost execute bpt.pengiriman._check` → FAIL (`stok.bpt_tutup` missing).
- [ ] **Step 3: Implement**
  - `setup.pasang_situs` as in Interfaces; `_seed_situs` calls `pasang_situs(s, contoh=True)` and keeps the rest; the seed's output text must stay identical.
  - Custom field `bpt_nonaktif` in `ensure_setup`'s Plant Floor list.
  - `skema.REPLIKA["Plant Floor"]["field"]` gains `"bpt_nonaktif"` (sent: the copy shows the marker). Note in the commit body: cloud and copy must upgrade together (row hashes change).
  - `stok.bpt_tutup() -> list[str]`: Plant Floors with `bpt_kode` set and `bpt_data_contoh = 1`; `tutup_kemarin` loops over it. Docstring: a real bengkel's consumables use sample rates (`PEMAKAIAN`) and would fail every day on an empty gudang (spec call 7).
- [ ] **Step 4: Run, expect pass**
  `migrate`, then `bpt.setup._check_seed`, `bpt.replikasi.skema._check`, `bpt.pengiriman._check`, `bpt.replikasi.cocok._check`, `bpt.replikasi.periksa._check` → all pass.
- [ ] **Step 5: Commit**
  `git add bpt/setup.py bpt/replikasi/skema.py bpt/stok.py bpt/pengiriman.py` → `git commit -m "feat(bengkel): shared BPT creation, Plant Floor.bpt_nonaktif, no stock closing for real bengkel"`

### Task 2: Typed temporary password, file-less machine core, `bpt_nonaktif` refusals

**Files:**
- Modify: `bpt/replikasi/akun.py` (`beri_sandi_sementara`, `_check`)
- Modify: `bpt/mesin.py` (`buat_mesin` split, `_jaga_mesin`, `_check_buat`, `_check_kirim`)
- Modify: `bpt/replikasi/akun_pemilik.py` (`simpan_user`, `_check`)

**Interfaces:**
- Produces: `akun.beri_sandi_sementara(email: str, pwd: str | None = None) -> str`. With `pwd`: `sandi_lemah(email, pwd)` must be None else `frappe.throw(<that text>, frappe.ValidationError)` before any write; then the same marker, `ikat_sandi`, sessions ended. Returns the password used.
- Produces: `mesin.siapkan_mesin(plant_floor: str, nama: str, rotasi: bool) -> tuple[str, str, str]` returns `(email, key, secret)`, no commit, no file. `rotasi=False` refuses an existing e-mail (`f"{email} sudah ada. Pakai 'Ganti kunci'."`); `rotasi=True` refuses a missing one and keeps today's checks (roles exactly `{Mesin BPT}`, same BPT). `buat_mesin(plant_floor, nama, keluar, ip=None)` keeps its exact behaviour by calling `siapkan_mesin(..., rotasi=True if exists else False)` then writing the file.
- Produces: `mesin.kirim` refuses a machine whose Plant Floor has `bpt_nonaktif` 1 with `replikasi.tolak_terbatas("mesin:nonaktif", ...)` in `_jaga_mesin`, right after `mesin:bpt`.
- Produces: `akun_pemilik.simpan_user` refuses `aktif=1` when any of the company's Plant Floors has `bpt_nonaktif` 1 (`akun._tidak("pemilik:simpan", email, "nonaktif")`).

- [ ] **Step 1: Write the failing assertions**
  - `akun._check` part 1: `beri_sandi_sementara(u, "pendek")` raises ValidationError and leaves the password and marker untouched; `beri_sandi_sementara(u, "Kuda-Lari-Pagi-73")` returns exactly that string, sets `bpt_sandi_sementara`, and `akun._sandi_terikat(u)` is True; the string is not in `bpt.akun.log`.
  - `mesin._check_buat`: `siapkan_mesin(pf, "uji", rotasi=False)` twice → second raises; `rotasi=True` on a missing name raises; a rotation returns a new key and the old key no longer authenticates; `buat_mesin` still writes a 0600 file.
  - `mesin._check_kirim`: with `bpt_nonaktif` 1 on the machine's BPT (`db.set_value` inside the rollback), `_jaga_mesin` refuses with `mesin:nonaktif`.
  - `akun_pemilik._check` part 1: `simpan_user(op, nama, pf, aktif=1)` with the company's Plant Floor `bpt_nonaktif` 1 → "Tidak diizinkan."; `aktif=0` still allowed.
- [ ] **Step 2: Run, expect failures**
  `bpt.replikasi.akun._check`, `bpt.mesin._check`, `bpt.mesin._check_kirim`, `bpt.replikasi.akun_pemilik._check` → each FAILs at the new assertion.
- [ ] **Step 3: Implement** as in Interfaces. Update the docstrings that describe these functions.
- [ ] **Step 4: Run, expect pass** — the four checks above plus `bpt.replikasi.akun._check_admin` and `bpt.replikasi.auth._check`.
- [ ] **Step 5: Commit**
  `git add bpt/replikasi/akun.py bpt/mesin.py bpt/replikasi/akun_pemilik.py` → `git commit -m "feat(bengkel): typed temporary password, file-less machine core, refusals for a deactivated BPT"`

### Task 3: `bpt/bengkel.py`: guard, list, register a bengkel

**Files:**
- Create: `bpt/bengkel.py`

**Interfaces:**
- Consumes: `setup.pasang_situs` (Task 1), `alokasi.terdaftar()`.
- Produces:
  - `_jaga(aksi: str, target: str = "") -> str` returns the caller.
  - `lipat_nama(s: str) -> str` = `" ".join(s.split()).upper()`. Also used by `alokasi.sinkron` and the bundle's twin (`denganSalinan`, Task 6) so all three match the same way; change `alokasi.sinkron`'s `.upper()` lookups to `lipat_nama`.
  - `@frappe.whitelist(methods=["GET"]) daftar() -> dict`: `{"bengkel": [...], "terdaftar": [...], "mesin_aktif": bool}`. Each bengkel: `company, singkatan, paket, plant_floor, kode, mor, kota, wilayah, lintang, bujur, nonaktif, pemilik: [{email, nama, aktif, terdaftar_otp, sandi_sementara}], operator: int, mesin: [{email, nama, aktif, terakhir}]`. `terdaftar`: registered PTs (from `alokasi.terdaftar()`) not yet a bengkel by `lipat_nama`, each `{nama, mor, kota, lat, lon}`. `mesin_aktif`: `bpt_mesin` is 1 and `bpt_mesin_gerbang` set (values never sent). `terakhir`: newest `creation` of a Retest Tabung with `plant_floor` = the BPT and `id_mesin like '<email>:%'`, else None.
  - `@frappe.whitelist(methods=["POST"]) buat_bengkel(nama_pt, singkatan, kode, mor, lintang, bujur, paket, kota="", wilayah="", dari_daftar=0) -> dict` returns `{"plant_floor", "company"}`.
- Validation table (module-level `ATURAN`, checked in order, each `frappe.throw(text, frappe.ValidationError, title="Data tidak valid")`; the bundle draws the text under the field named in `exc.field` → raise a small subclass `Salah(field, text)`):
  - `nama_pt`: 1-140, no `utils.NAMA_HTML` char; with `dari_daftar=1` it must equal a registered `nama` exactly; with `dari_daftar=0` a `lipat_nama` match on a registered name → `PT ini sudah ada di daftar Pertamina, pilih dari daftar.`; a match on an existing Company or Plant Floor → `PT ini sudah terdaftar sebagai bengkel.`
  - `singkatan`, `kode`: `^[A-Z0-9]{2,5}$`, unique (Company.abbr / Plant Floor.bpt_kode).
  - `mor`: int 1..8 (`peran.MOR`); `lintang` -11..6, `bujur` 95..141 (floats); `paket` "Pro"/"Max"; `kota`, `wilayah` 0-140, no HTML char.
- Creation: `pasang_situs({...}, contoh=False)` then `Company.bpt_paket = paket` through the Company document (so `peran.ubah` runs). Whole call in one savepoint: any exception rolls back to it, then re-raises a `Salah` for validation or `akun._tertutup`'s "Gagal memproses" for anything else. One `akun.audit("bengkel:buat", plant_floor, company=...)`.

- [ ] **Step 1: Write `_check()` first** (part 1 only, faked cloud: `with replikasi.konfig_uji({"bpt_mode": "sumber"})`, everything rolled back, asserts the row counts of Company, Plant Floor, Workstation, Warehouse, Alokasi Tabung, Log Replikasi are back to the start):
  - `_cek_jaga`: in tunggal, salinan and mode `"Sumber"` every method answers "Tidak diizinkan."; as Guest, as `pemilik@sumedang.test`, as `operator@sumedang.test`, as `pertamina@contoh.test` too.
  - `_cek_buat`: as Administrator, `buat_bengkel("PT Uji Bengkel", "UJB", "UJB", 3, -6.9, 107.6, "Pro")` → Company with abbr UJB and `bpt_paket` Pro, gudang `stok.gudang("PT Uji Bengkel")`, Plant Floor with `bpt_data_contoh` 0, 18 Workstations `UJB-01 …` to `UJB-18 …`, an Alokasi row linked to it, Log Replikasi rows for the Plant Floor and 18 Workstations; `daftar()` lists it with `pemilik == []`.
  - `_cek_lipat` (Review Focus 2): with a registered name `N`, `buat_bengkel(" " + N.lower().replace(" ", "  ") + " ", …, dari_daftar=0)` → the registered-name text; `"pt uji  bengkel"` after `_cek_buat` → the existing-bengkel text.
  - `_cek_salah`: each bad input (HTML char in name, abbr `"ab"`, abbr taken, kode taken, mor 9, lintang 7, bujur 94, paket `"Gold"`) → `Salah` with the right `field`.
  - `_cek_gagal_tengah` (Review Focus 1): patch `stok.ensure_masters` to raise; `buat_bengkel` answers "Gagal memproses", row counts unchanged, no new Error Log row.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.bengkel._check` → FAIL (methods missing).
- [ ] **Step 3: Implement** the module per Interfaces, with its docstring (why: Abel 2026-11-06, terminal only for `make setup-*`).
- [ ] **Step 4: Run** `bpt.bengkel._check`, `bpt.alokasi._check_mode`, `bpt.peran._check`, `bpt.replikasi.log._check` (part 1) → pass.
- [ ] **Step 5: Commit** `git add bpt/bengkel.py bpt/alokasi.py` → `git commit -m "feat(bengkel): register a bengkel from the cloud (server)"`

### Task 4: `bpt/bengkel.py`: owner, machines, package, deactivate

**Files:**
- Modify: `bpt/bengkel.py`

**Interfaces:**
- Consumes: Task 2's `akun.beri_sandi_sementara(email, pwd)`, `mesin.siapkan_mesin`; `akun.reset_otp`, `akun._email`, `akun._nama`, `peran.atur`.
- Produces (all POST, all under `_jaga`; secret-returning ones under `akun._tertutup`):
  - `buat_pemilik(plant_floor, email, nama, pwd_sementara=None) -> str` (password). Refuses: unknown BPT, `bpt_nonaktif`, a company that already has an enabled user holding Pemilik BPT with its Company permission, an existing e-mail. Creates System User with exactly `[Pemilik BPT]`, `send_welcome_email` 0, then `peran.atur(user, company)`, then `beri_sandi_sementara(user, pwd_sementara)`.
  - `reset_pemilik(email, pwd_sementara=None) -> str`: target's own roles ⊆ {Pemilik BPT, Paket Max} and hold Pemilik BPT, exactly one Company permission, its company's BPT not `bpt_nonaktif`; then `akun.lupakan_otp(email)` and `beri_sandi_sementara(email, pwd_sementara)` (same as `reset_otp` but with the typed password).
  - `buat_mesin(plant_floor, nama) -> dict` `{email, kunci}` with `kunci = f"{key}:{secret}"`; refuses `bpt_nonaktif`; `siapkan_mesin(..., rotasi=False)`.
  - `ganti_kunci(email) -> dict` same shape; target roles exactly `{Mesin BPT}`; `siapkan_mesin(bpt, nama_from_email, rotasi=True)`.
  - `ubah_paket(company, paket) -> None`: "Pro"/"Max", saves the Company document (`peran.ubah` re-scopes).
  - `aktifkan(company, aktif: int) -> None`: sets `bpt_nonaktif = 1 - aktif` on the company's Plant Floor through the document (`flags.ignore_permissions`, permlevel 1 written by us only), and: `aktif=0` disables owner, operators (users with that Company permission and BPT User / Pemilik BPT) and machines (`bpt_mesin_bpt` = the BPT), ends their sessions; `aktif=1` re-enables owner(s) and machines only.
  - Each writes `akun.audit("bengkel:<aksi>", target, company=...)`, never a secret.

- [ ] **Step 1: Add to `_check`** (same faked cloud, rolled back; builds on a bengkel made by `buat_bengkel`):
  - `_cek_pemilik`: `buat_pemilik(pf, "pemilik@uji.invalid", "Pemilik Uji")` returns 16 chars; the user has exactly Pemilik BPT (+ Paket Max only if Max), one Company permission, the marker set, `akun._sandi_terikat` True. With `pwd_sementara="Kuda-Lari-Pagi-73"` on another bengkel it returns that value; `"pendek"` → ValidationError and no user created.
  - `_cek_dua_kali` (Review Focus 3): a second `buat_pemilik` for the same company (other e-mail) → refused; the same e-mail again → refused; a second `buat_bengkel` with the same input → the existing-bengkel text.
  - `_cek_reset`: `reset_pemilik` returns a new password and clears `<email>_otplogin`; on `operator@sumedang.test`, Administrator or a System Manager → "Tidak diizinkan.".
  - `_cek_mesin_ada` (Review Focus 4): `buat_mesin(pf, "Timbang 1")` returns `kunci` `key:secret`; the same again → refused and the first key still authenticates (`frappe.db.get_value("User", email, "api_key") == key`); `ganti_kunci(email)` → new key, old key's `api_key` gone.
  - `_cek_paket`: `ubah_paket(company, "Max")` → the owner gains Paket Max.
  - `_cek_nonaktif_pintu` (Review Focus 5): `aktifkan(company, 0)` → Plant Floor `bpt_nonaktif` 1, a Log Replikasi row for it, owner/operator/machine disabled; `reset_pemilik`, `buat_mesin`, `buat_pemilik` refused; `akun_pemilik.simpan_user(..., aktif=1)` refused (Task 2); `aktifkan(company, 1)` → owner and machine enabled, operator still disabled.
  - `_cek_rahasia`: none of the returned passwords or secrets appear in `bpt.akun.log` or any Error Log row created during the check.
- [ ] **Step 2: Run** `bpt.bengkel._check` → FAIL at `_cek_pemilik`.
- [ ] **Step 3: Implement** per Interfaces.
- [ ] **Step 4: Run** `bpt.bengkel._check`, `bpt.replikasi.akun_pemilik._check`, `bpt.peran._check`, `bpt.mesin._check` → pass.
- [ ] **Step 5: Commit** `git add bpt/bengkel.py` → `git commit -m "feat(bengkel): owner, machine keys, package and deactivate (server)"`

### Task 5: Page `bengkel`, bundle, blokir

**Files:**
- Create: `bpt/bpt/page/bengkel/__init__.py`, `bengkel.json` (role System Manager, title "Bengkel"), `bengkel.js` (loads the bundle, like `pengguna_bengkel.js`)
- Create: `bpt/public/js/bengkel.bundle.js`
- Modify: `bpt/blokir.py` (`HALAMAN_MODE`, `_pengguna_terlihat`, `_check`), `bpt/workspace_sidebar/pengguna.json` (link "Bengkel"), `bpt/desktop_icon/pengguna.json` (roles + System Manager)

**Interfaces:**
- Consumes: Tasks 3-4 methods (`bpt.bengkel.*`).
- Produces: route `/desk/bengkel`, mode sumber only (`HALAMAN_MODE["bengkel"] = "sumber"`). `_pengguna_terlihat` on the cloud: true for an owner (as today) or a user whose own Has Role rows hold System Manager, or Administrator; `_pangkas` keeps only the links that user may open (owner: Pengguna Bengkel; System Manager: Bengkel).

- [ ] **Step 1: Assertions in `blokir._check`**: `HALAMAN_MODE` gains `bengkel: sumber`; in a faked tunggal and salinan `bengkel` is in the blocked page set; in a faked sumber it is not; `_pengguna_terlihat()` as Administrator in faked sumber is True and as `pertamina@contoh.test` False.
- [ ] **Step 2: Run** `bpt.blokir._check` → FAIL.
- [ ] **Step 3: Implement** the blokir changes, the Page JSON (`modified` bumped), and the bundle:
  - List table: PT (with a `Nonaktif` badge), singkatan, MOR, paket (select → `ubah_paket`), pemilik (e-mail, "belum login" when the marker is set), mesin (name + `terakhir` or "belum pernah"), actions.
  - "Bengkel Baru" dialog: a searchable select of `terdaftar` (pre-fills nama, MOR, kota, lat/lon, sets `dari_daftar=1`, locks the name) or "PT lain (ketik)"; singkatan, kode (defaults to singkatan, upper-cased as typed), MOR, lintang, bujur, paket, kota, wilayah. On success it walks to "Pemilik" (nama, e-mail, sandi: "Acak" default / "Ketik sendiri") then "Mesin" (nama); each step has "Lewati".
  - Row actions: Tambah Pemilik (when none), Reset OTP Pemilik (same Acak/Ketik choice), Tambah Mesin, Ganti kunci (confirm), Nonaktifkan / Aktifkan (confirm).
  - Secret dialog: header `pasang.KOP_RAHASIA` text, the value in a read-only field, "Salin", for a machine "Unduh" (`Blob` → `mesin-<kode>-<nama>.txt` containing `key:secret\n`), closes only by its button; the value is dropped from memory on close.
  - Errors: `Salah`'s text under `exc.field`; never `frappe.msgprint`. All names via `frappe.utils.escape_html` or `textContent`.
  - Show a warning strip when `mesin_aktif` is false: "Endpoint mesin belum aktif di server ini."
- [ ] **Step 4: Run** `bench build --app bpt`, `bpt.blokir._check`, `bpt.peran._check` → pass. The page's Desk proof is Task 7's check 10 (it needs a real sumber site).
- [ ] **Step 5: Commit** `git add bpt/bpt/page/bengkel bpt/public/js/bengkel.bundle.js bpt/blokir.py bpt/workspace_sidebar/pengguna.json bpt/desktop_icon/pengguna.json` → `git commit -m "feat(bengkel): Bengkel page on the cloud"`

### Task 6: "Nonaktif" markers and the map template

**Files:**
- Modify: `bpt/api.py` (`peta`: `nonaktif` per site), `bpt/public/js/bpt_live.bundle.js` (`denganSalinan` template, badge), `bpt/public/js/bpt_live/peta.js` (dot style + label)
- Modify: `bpt/bpt/doctype/alokasi_tabung/alokasi_tabung.json` (field `nonaktif`, Check, read only, in list view; `modified` bumped), `bpt/alokasi.py` (`sinkron` keeps it equal to the Plant Floor's), `bpt/replikasi/log.py` (`TULIS_TERCATAT` count if `sinkron`'s `set_value` count changes)
- Modify: `bpt/bpt/report/rekap_harian/rekap_harian.py` (column "Status" = `Nonaktif` or empty per BPT row)

**Interfaces:**
- Consumes: `Plant Floor.bpt_nonaktif` (Task 1), `bengkel.lipat_nama` (Task 3).
- Produces: `api.peta()` site dicts gain `nonaktif: bool`. `denganSalinan` picks `pola` only among sites with `data_contoh` true (`real.find(s => s.data_contoh && +s.mor === t.mor) || real.find(s => s.data_contoh)`; none → no copies) and matches names with the same fold as `lipat_nama` (`s.split(/\s+/).filter(Boolean).join(' ').toUpperCase()`). Twin header: `twin.js` is generated (never hand-edited), so the `Nonaktif` badge is drawn by `bpt_live.bundle.js` in its UI shadow root beside the "Data per" badge, text via `textContent`.

- [ ] **Step 1: Assertions**
  - `peran._check`: `api.peta()` as Pertamina returns `nonaktif` for every site; with one seeded Plant Floor's `bpt_nonaktif` set (rolled back) that site has `nonaktif` True; after `alokasi.sinkron()` its Alokasi row has `nonaktif` 1; `rekap_harian.execute({...})` rows for that BPT carry `Nonaktif`.
  - `tools/petatest` (`.claude/rules/tools.md` names its file): a real site with `data_contoh` false is never used as a template; a site `nonaktif` shows the badge.
- [ ] **Step 2: Run** `bpt.peran._check`, petatest → FAIL.
- [ ] **Step 3: Implement** per Interfaces.
- [ ] **Step 4: Run** `bench --site bpt.localhost migrate`, `bench build --app bpt`, `bpt.peran._check`, `bpt.alokasi._check_mode`, `bpt.replikasi.log._check` (part 1), `bpt.replikasi.salinan._check_alokasi`, petatest, twintest → pass.
- [ ] **Step 5: Commit** `git add` the files above → `git commit -m "feat(bengkel): Nonaktif marker on BPT Live, Alokasi and Rekap Harian; map copies only from sample BPTs"`

### Task 7: Two-site proof, crawl, docs, reviews

**Files:**
- Modify: `tools/e2e_salinan.sh` (check 10), `tools/desk_crawl.mjs` only if the crawl needs the page added
- Modify docs: `CLAUDE.md` (App map: `bpt/bengkel.py`, Page `bengkel`; Commands: `bpt.bengkel._check`; Packages/Pengguna lines), `.claude/rules/replikasi.md` (owner and machine sections: the UI path; `bpt_nonaktif`), `.claude/rules/blokir.md` (`HALAMAN_MODE`), `.claude/rules/peran.md` (who creates owners), `.claude/rules/tools.md` (check 10), `.claude/skills/run-checks/SKILL.md` (`bengkel`), `docs/deploy-prep.md` (onboarding a bengkel by the screen). **These overlap files that hold another task's uncommitted edits (CLAUDE.md, tools.md, SKILL.md): stop and ask Abel whether to commit that work first.**

- [ ] **Step 1: Write check 10** on cloud.localhost/onprem.localhost (Playwright, signs in as the cloud developer with OTP like check 9): open `/desk/bengkel`, create a bengkel from a registered PT, add its owner with a typed temporary password, add a machine and read its `kunci` from the dialog; the owner signs in by QR + OTP, changes the password, creates an operator on `pengguna-bengkel`; `tools/mesin_tiruan.py` posts one batch with the key (expects `baru`); after a puller round the copy holds the Plant Floor, 18 Workstations and the retest. Then "Nonaktifkan": the machine's next batch is refused, the copy's BPT Live shows `Nonaktif`. Cleanup in the script's `HAPUS_CLOUD` path (users, Company, Plant Floor, Workstations).
- [ ] **Step 2: Run** `tools/e2e_salinan.sh` (all checks) → 10/10. Then `tools/e2e_salinan.sh crawl` → no dialog, no 4xx/5xx, incl. `/desk/bengkel` as the developer and the page refused as owner/operator.
- [ ] **Step 3: Docs** as listed; then run the `docs-sync` agent with the branch's changed files and apply what it finds.
- [ ] **Step 4: Reviews** run the `leak-hunter` agent on `git diff main...feat/bengkel-baru`; fix every finding inside this task and replay it in `bpt.bengkel._check`. Run `/run-checks` for the full set.
- [ ] **Step 5: Commit** the check, docs and fixes (only these files) → `git commit -m "test(bengkel): two-site check 10; docs"`

---

## Self-review notes

- Spec coverage: register (T1, T3, T5), owner + typed password (T2, T4, T5), machine + rotate (T2, T4, T5), list + last sent (T3, T5), reset OTP (T4), deactivate + markers (T1, T2, T4, T6), picker/typed name (T3, T5), stock skip (T1), map template (T6), one owner (T4), checks and docs (T7).
- Interpretation: the spec's "Laporan's BPT filter label" is realised as a `Status` column in Rekap Harian (a Link filter's label can't carry a badge without a dialog-prone override); the twin header badge lives in the bundle, since `twin.js` is generated.
