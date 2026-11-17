# BPT Akun Cloud: 2FA Wajib + Layar Pengguna Owner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Di cloud (`bpt_mode = sumber`) setiap login Desk wajib OTP seperti di salinan, dan Pemilik BPT punya layar
"Pengguna" sendiri untuk mengurus operator perusahaannya (buat, ubah, aktif/nonaktif, sandi sementara, reset 2FA).

**Architecture:** Bagian A memperluas rezim 2FA `bpt/replikasi/akun.py` dari "salinan atau mode asing" ke "bukan
tunggal" lewat satu fungsi baru `replikasi.wajib_2fa()`; jalur token (`auth.saring_token`) tidak disentuh. Bagian B
menambah modul `bpt/replikasi/akun_pemilik.py` (method layar owner) yang memakai ulang mesin Admin Pertamina di
`akun.py` (sandi sementara + penanda + gerbang `tolak_sesi`, audit `bpt.akun.log`, `_tertutup`, validator), Page
`pengguna-bengkel`, dan bundle `pengguna.bundle.js` yang dijadikan dua jenis layar. Ikon/sidebar "Pengguna" yang sama
dipakai dua mode, digerbang per mode di `blokir.py`.

**Tech Stack:** Frappe `2231252` (bench `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench`, `BPT_BENCH`),
ERPNext asli, MariaDB 11.8, Python 3.14, `pyotp` (ikut Frappe), werkzeug test `Client`, Playwright (e2e).

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` §7.2 (revisi 4), dengan §7.1 sebagai pola
yang ditiru. Aturan kode yang sudah ada: `.claude/rules/replikasi.md` (Accounts per mode and 2FA, Admin Pertamina
screen), `.claude/rules/peran.md`, `.claude/rules/blokir.md`.

## Global Constraints

- Global Constraints rencana P3 (`docs/superpowers/plans/2026-10-27-bpt-onprem-p3.md`) tetap berlaku: cek
  `mode() == "<nilai>"` persis untuk yang dijalankan, `konfig_uji` hanya di `_check`, uji autentikasi lewat WSGI asli,
  nama Indonesia + komentar Inggris + UI Indonesia tanpa `__()`, ruff + tab + baris ≤ 110, JSON ditulis tangan dengan
  `modified` dinaikkan, restart `bench start` setelah edit `hooks.py` (rencana ini tidak mengubah `hooks.py`), commit
  Conventional Commits Inggris **tanpa baris atribusi Claude**, tidak push.
- **Mode `tunggal` tidak berubah sama sekali** (demo `demo-bpt.smagri.id`): tanpa 2FA wajib, tanpa layar baru, tanpa
  ikon baru, `pastikan()` tidak menyentuh System Settings. Tiap task yang menyentuh `akun.py` atau `blokir.py`
  meng-assert ini di check-nya.
- **Mode asing (typo) fail closed:** 2FA wajib (`wajib_2fa()` True), layar owner dan layar Admin Pertamina tertutup.
- **Token tidak berubah:** akun mesin (`bpt/mesin.py`) dan user replikasi masuk lewat token, tidak pernah kena OTP;
  `auth.saring_token` tidak diedit. Login password mesin tetap ditolak di semua mode (sudah ada).
- Teks penolakan layar owner satu saja: `akun.TIDAK` = "Tidak diizinkan." (PermissionError), alasan hanya di
  `logs/bpt.akun.log` lewat `akun._tidak` (ber-throttle). Login yang ditolak menjawab teks generik Frappe
  (`akun.GENERIK`).
- Sandi tidak pernah masuk log, audit, Error Log, atau argumen yang tidak bernama `pwd_*`; method yang memegang sandi
  dibungkus `akun._tertutup`.
- Tidak ada dialog error di layar yang dipakai: layar owner menampilkan galat di dalam layar (pola
  `pengguna.bundle.js`), dan ikon/sidebar hanya muncul untuk yang bisa memakai layarnya.
- Situs uji: `bpt.localhost` (tunggal; mode lain hanya lewat `konfig_uji` + rollback atau check ber-commit yang
  bersih-bersih), `cloud.localhost` (sumber) dan `onprem.localhost` (salinan) untuk `tools/e2e_salinan.sh`. Semua
  perintah dijalankan dari `$BPT_BENCH`.
- **Keamanan per task:** task yang menyentuh whitelist, auth, boot, izin, atau `replikasi/` menjalankan agen
  `leak-hunter` atas diff task itu sebelum commit; temuan ditambal di task itu dengan assert di check-nya.

## Review Focus

1. **Operator "aneh" milik perusahaan owner**: user BPT User yang punya Company permission perusahaan owner tapi Plant
   Floor permission BPT perusahaan lain, atau dua Company permission, atau System Manager yang ditulis lewat SQL.
   Harus ditolak di semua method owner dan tidak muncul di `daftar`. Diuji di Task 2 Step 1.
2. **BPT perusahaan lain di request** (`simpan_user(..., plant_floor=<BPT MBD>)` oleh owner SMD, POST langsung).
   Harus ditolak dan tidak ada User, Has Role, atau User Permission yang tertulis. Diuji di Task 2 Step 1.
3. **Token saat 2FA cloud nyala**: `tarik` user replikasi dan `kirim` mesin dengan System Settings 2FA aktif (role
   `All` ber-flag 2FA). Harus tetap 200. Diuji di Task 1 Step 1 (`sumber._check`, `mesin._check`).
4. **Mode tunggal**: owner login dengan password saja, `pastikan()` jalan, ikon dan Page `pengguna-bengkel`. Harus
   persis seperti sebelum rencana ini (login jalan, setelan tidak berubah, ikon/Page tidak ada). Diuji di Task 1 dan
   Task 3.
5. **Sesi dan pintu samping lama di cloud**: sesi owner yang dibuka dengan password sebelum 2FA dinyalakan, lalu reset
   key / `login_via_key` setelahnya. Sesi lama berakhir saat `pastikan()` menyalakan 2FA; pintu samping tidak
   membuat sesi. Diuji di Task 1 Step 1 (`akun._check_http` bagian 4).

---

### Task 1: 2FA wajib di cloud (mode sumber)

Spec §7.2 A. Satu task karena check lain (`sumber._check`) rusak begitu cloud mewajibkan OTP: perbaikannya ikut di sini
supaya tiap commit tetap hijau.

**Files:**
- Modify: `bpt/replikasi/__init__.py` (`wajib_2fa`, `_check`), `bpt/replikasi/akun.py` (rezim 2FA, `reset_otp`,
  helper uji, `_check`, `_check_http`, `_check_admin`), `bpt/replikasi/sumber.py` (`_check` saja),
  `bpt/mesin.py` (`_check` saja), `bpt/public/js/bpt_login.bundle.js` (teks), `bpt/peran.py` (komentar di `saring`),
  `tools/e2e_salinan.sh` (check 6, kontrol cloud)

**Interfaces:**
- Produces:
  - `replikasi.wajib_2fa() -> bool`: `mode() != "tunggal"` (sumber, salinan, dan mode asing).
  - `akun.PERLU_2FA: dict[str, tuple[str, ...]]` = `{"salinan": (*PERAN_SALINAN, SYSMAN, SEMUA), "sumber":
    (peran.PEMILIK, peran.OPERATOR, peran.MAX, SYSMAN, SEMUA)}` (sebelumnya tuple; pemakai di check ikut diubah).
  - `akun.PENERBIT_OTP = {"salinan": "PERTA PAS", "sumber": "PERTA PAS Cloud"}`; `otp_issuer_name` keluar dari
    `DUA_FAKTOR` dan diisi `pastikan()` per mode.
  - `akun.reset_otp(email: str = "Administrator") -> None`: bench saja (tidak di-whitelist), `_tertutup("reset_otp")`,
    mode persis `sumber` atau `salinan` (lainnya `_tidak(..., "mode")`), `Administrator` diterima apa adanya, lainnya
    lewat `_email`; Guest dan user yang tidak ada ditolak ("Akun tidak ada.", ValidationError). Memanggil
    `akun.lupakan_otp(user)`; audit `reset_otp`. `reset_otp_admin()` tetap ada, isinya `reset_otp("Administrator")`.
  - `akun.lupakan_otp(user: str) -> None`: hapus `<user>_otplogin`, `<user>_otpsecret`, gambar QR, sesi
    (`_akhiri_sesi([user])`) dan login OTP yang sedang jalan (`_lupa_login_otp`). Dipakai `reset_2fa`, `reset_otp`,
    dan Task 2.
  - Helper khusus check (tidak dipanggil kode jalan): `akun.dua_faktor_uji(mode_uji: str = "sumber")` (contextmanager:
    menulis setelan `pastikan()` untuk mode itu, System Settings dan `Role.two_factor_auth`, commit, `clear_cache`;
    di `finally` kembalikan nilai awal, commit, `clear_cache`; tidak mengakhiri sesi siapa pun) dan
    `akun.daftar_otp_uji(email: str) -> str` (set `<email>_otplogin` = 1, kembalikan `get_otpsecret_for_(email)`;
    commit).

- [ ] **Step 1: Tulis check yang gagal**
  - `replikasi._check`: `wajib_2fa()` False untuk `None`, `""`, `"tunggal"`; True untuk `"sumber"`, `"salinan"`,
    `"Salinan"`, `"sumbr"`.
  - `akun._check` bagian 1, ganti assert lama "pastikan changed 2FA on the cloud" dengan blok `konfig_uji(sumber)`:
    - `pastikan()` dengan perekam `_akhiri_sesi`: dipanggil tepat sekali, panggilan kedua nol;
      `_pengaturan()` = `DUA_FAKTOR` + `otp_issuer_name == "PERTA PAS Cloud"`; `Role.two_factor_auth` 1 untuk
      `PERLU_2FA["sumber"]`; flag role Pertamina tidak diubah.
    - `two_factor_is_enabled_for_` True untuk user uji Pemilik BPT, BPT User, System Manager, dan Administrator.
    - `cek_login` owner: tanpa request, `/api/method/login` dengan password saja, dan path reset key ditolak dengan
      teks generik (`_ditolak(..., login=True)`); request login dengan `otp` + `tmp_id` lolos. Administrator: kasus
      yang sama dengan blok salinan yang sudah ada (catatan `bpt_2fa_admin` termasuk).
    - `frappe.flags.bpt_sesi_bench = True`: owner dan Administrator lolos tanpa OTP; mesin (role Mesin BPT lewat
      `_peran_sql`) tetap ditolak.
    - `_qr_login`: owner yang belum daftar mendapat `qrcode.kunci`; temporary password kedaluwarsa tidak.
    - `perlu_ganti` True dan `tolak_sesi` menolak `frappe.client.get_list` untuk owner bertanda; `ganti_sandi`
      diterima gerbang.
  - `akun._check` bagian 1, blok tunggal (Review Focus 4): `pastikan()` tidak mengubah `_pengaturan()` maupun flag
    role; `cek_login` owner tanpa request lolos; `get_verification_obj` mengembalikan jawaban Frappe asli (tanpa
    `qrcode`); `perlu_ganti` False walau penanda diisi; `tolak_sesi()` no-op.
  - `akun._check_http` bagian 4 (baru, ber-commit; `AKUN_UJI` diperpanjang ke `"abcdefghij"`), Review Focus 5:
    owner `i` login password di tunggal (kontrol: sesi ada) → `pastikan()` di `konfig_uji(sumber)` dengan perekam
    yang hanya mengakhiri `AKUN_UJI` → sesi lama hilang; login password saja → 200 dengan `tmp_id`, tanpa sesi, dan
    `qrcode.kunci` ada (belum daftar); langkah OTP dengan `pyotp.TOTP(kunci)` → sesi; reset key
    (`update_password` dengan key) dan `login_via_key` → tanpa sesi. `finally` mengembalikan setelan dan flag kedua
    set `PERLU_2FA` serta `otp_issuer_name`.
  - `akun._check_admin`: `reset_otp` dan `reset_otp_admin` tidak di `frappe.whitelisted`; di salinan `reset_otp(c)`
    menghapus `<c>_otplogin`/`_otpsecret` dan sesi `c`; di tunggal ditolak (`PermissionError`).
  - `sumber._check`: seluruh blok `konfig_uji(bpt_mode="sumber", ...)` dijalankan di dalam `akun.dua_faktor_uji()`
    (cloud sungguhan). Langkah 2 (`tarik` dengan token 200) kini membuktikan Review Focus 3. Bagian 5: login password
    user replikasi → tanpa sesi (`cek_login`); langkah OTP (`daftar_otp_uji`) → gerbang 4b tetap menolak dengan 403
    yang memuat "Replikasi BPT", dan cookie-nya juga 403. Bagian 5b (`AKUN_DESK`) dan 13 (`AKUN_PEMILIK`): login dua
    langkah dengan `daftar_otp_uji` → 200.
  - `mesin._check` bagian 3: kontrol `kirim` di `konfig_uji(bpt_mode="sumber", bpt_mesin_gerbang=...)` dijalankan di
    dalam `akun.dua_faktor_uji()` dan tetap `sampai(code)` (Review Focus 3).
- [ ] **Step 2: Jalankan check yang gagal**
  Run: `bench --site bpt.localhost execute bpt.replikasi._check` lalu `... bpt.replikasi.akun._check`
  Expected: FAIL (`wajib_2fa` belum ada; `pastikan` belum menyalakan 2FA di sumber).
- [ ] **Step 3: Implementasi di `akun.py` dan `replikasi/__init__.py`**
  - `wajib_2fa()` di `replikasi/__init__.py` dengan docstring yang menjelaskan bedanya dengan `salinan_atau_asing()`.
  - `akun.py`: `_2fa_admin`, `_qr_login`, `cek_login` (cabang Administrator, cabang OTP, cabang kedaluwarsa),
    `tolak_sesi` (gerbang sandi), `perlu_ganti`, `ganti_sandi` memakai `wajib_2fa()` sebagai ganti
    `salinan_atau_asing()`. `cek_login`: `frappe.flags.bpt_sesi_bench` membebaskan syarat OTP untuk user mana pun,
    tidak untuk role terlarang atau mesin. `pastikan()`: `if mode() not in ("salinan", "sumber"): return`, lalu
    `DUA_FAKTOR`, `otp_issuer_name = PENERBIT_OTP[mode()]`, flag `PERLU_2FA[mode()]`, dan `_akhiri_sesi()` bila ada
    yang berubah. `reset_2fa` memakai `lupakan_otp`. Docstring modul dan fungsi yang menyebut "copy" untuk 2FA
    diperbarui ("copy and cloud").
  - `bpt_login.bundle.js`: "Pendaftaran OTP belum selesai. Hubungi admin akun Anda." (berlaku di dua mode).
  - `peran.saring`: komentar `ganti_sandi` jadi "works wherever 2FA is required (sumber, salinan)".
- [ ] **Step 4: Perbarui `tools/e2e_salinan.sh` check 6** (blok `py "$CLOUD"`): kontrol user tanpa role mendaftar OTP
  (`set_default(f"{EMAIL}_otplogin", 1)`, rahasia dari `get_otpsecret_for_`, dibersihkan di `finally` seperti blok
  salinan) dan login dengan `login(site, EMAIL, PW, rahasia)`; tambah assert login password saja di cloud → tanpa sesi.
  Header file: deskripsi check 6 menyebut OTP cloud.
- [ ] **Step 5: Jalankan semua check yang tersentuh**
  Run (dari `$BPT_BENCH`): `bench --site bpt.localhost execute` untuk `bpt.replikasi._check`,
  `bpt.replikasi.akun._check`, `bpt.replikasi.akun._check_admin`, `bpt.replikasi.sumber._check`,
  `bpt.replikasi.auth._check`, `bpt.mesin._check`, `bpt.replikasi.kunci._check`, `bpt.peran._check`
  Expected: semua `ok`. `auth._check` tidak diubah dan tetap lolos (login-nya di tunggal; token System Manager di
  sumber tetap 200, sesuai spec).
  Lalu `bench --site cloud.localhost migrate` (2FA nyala, semua sesi cloud berakhir) dan
  `MULAI=6 tools/e2e_salinan.sh uji <folder>` → check 6 sampai 8 lulus.
- [ ] **Step 6: leak-hunter** atas diff task ini (fokus: pintu samping sesi tanpa OTP di sumber, `bpt_sesi_bench`
  tidak bisa diset dari request, token tetap jalan, tunggal tidak berubah). Tambal temuan + assert di `akun._check`.
- [ ] **Step 7: Commit**

```bash
git add bpt/replikasi/__init__.py bpt/replikasi/akun.py bpt/replikasi/sumber.py bpt/mesin.py \
  bpt/public/js/bpt_login.bundle.js bpt/peran.py tools/e2e_salinan.sh
git commit -m "feat(akun): require OTP sign-in on the cloud too; general bench OTP reset"
```

### Task 2: Method layar owner (`akun_pemilik.py`)

Spec §7.2 B (server). Modul baru karena `akun.py` sudah 2280 baris dan aturan target owner (perusahaan, BPT) berbeda
dari Admin Pertamina; mesinnya dipakai ulang dari `akun.py`, tidak disalin.

**Files:**
- Create: `bpt/replikasi/akun_pemilik.py`
- Modify: `bpt/replikasi/akun.py` (ekstrak `beri_sandi_sementara`, tanpa ubah perilaku), `bpt/peran.py` (`atur`)

**Interfaces:**
- Consumes (dari `akun.py`, apa adanya): `peran_user`, `audit`, `_tidak`, `_tertutup`, `_email`, `_nama`, `_aktif`,
  `_kunci_user`, `_akhiri_sesi`, `STATUS_SANDI`, `BEBAS`, `lupakan_otp` (Task 1); `peran.atur(user, company,
  plant_floor)`, `peran.bpt_dari(company)`, `peran.PEMILIK`, `peran.OPERATOR`, `peran.MAX`.
- Produces:
  - `akun.beri_sandi_sementara(email: str) -> str`: isi `_sementara` lama + hapus `<email>_otpsecret` bila belum
    daftar (dipindah dari `sandi_sementara`). Dipakai `akun.sandi_sementara`, `akun.buat_admin`, dan Task 2/4.
  - `peran.atur`: `u.flags.ignore_permissions = True` sebelum `add_roles`/`remove_roles` (Paket Max), supaya `atur`
    jalan di sesi owner. `atur` tidak di-whitelist; pemanggilnya yang memeriksa.
  - `akun_pemilik.PERAN_OPERATOR = {peran.OPERATOR, peran.MAX}`; `HALAMAN = "pengguna-bengkel"`.
  - `akun_pemilik._jaga(aksi: str, target="") -> tuple[str, str]` → `(owner, company)`: mode persis `sumber` (else
    `mode`), bukan Guest (`tamu`), `peran.PEMILIK` ada di Has Role milik user sendiri dan bukan Administrator
    (`bukan-pemilik`), tepat satu User Permission `Company` (`tanpa-perusahaan`). Semua lewat `akun._tidak` dengan
    `aksi` berawalan `pemilik:`.
  - `akun_pemilik.kelola(user: str, company: str) -> bool`: bukan `BEBAS`; Has Role ⊆ `PERAN_OPERATOR` dan memuat
    `peran.OPERATOR`; User Permission `Company` tepat `[company]`; User Permission `Plant Floor` tidak kosong dan
    semuanya di `peran.bpt_dari(company)`.
  - `@frappe.whitelist(methods=["GET"]) akun_pemilik.daftar() -> dict`: `{"bpt": [{"nama": pf, "kode": bpt_kode}]`
    (BPT perusahaan owner), `"pengguna": [{"email", "nama", "bpt", "aktif", "otp": bool (<user>_otplogin),
    "login_terakhir"}]}` hanya untuk user yang `kelola`, maksimal `akun.DAFTAR_MAKS`.
  - `@frappe.whitelist(methods=["POST"]) akun_pemilik.simpan_user(email: str, nama: str, plant_floor: str, aktif: int
    = 1) -> dict` (`{email, nama, bpt, aktif, baru}`): `plant_floor` harus di `peran.bpt_dari(company)` (else
    `_tidak(..., "bpt")`, sebelum menulis apa pun); akun yang sudah ada harus `kelola` (else `target`); akun baru:
    System User, `send_welcome_email = 0`, role tepat `[peran.OPERATOR]`, `flags.ignore_permissions` hanya di sini;
    akun lama: kunci baris, `STATUS_SANDI` dikembalikan dari DB sebelum `save()` (pola `akun.simpan_user`), role tidak
    disentuh; lalu `peran.atur(email, company, plant_floor)` (Paket Max ikut paket). Nonaktif → `_akhiri_sesi`. Audit
    `pemilik:simpan_user` dengan `perusahaan`, `sebelum`, `berubah`, `baru_akun`.
  - `@frappe.whitelist(methods=["POST"]) @akun._tertutup("pemilik:sandi_sementara") akun_pemilik.sandi_sementara(email:
    str) -> str`: target `kelola`, lalu `akun.beri_sandi_sementara`; audit tanpa sandi.
  - `@frappe.whitelist(methods=["POST"]) @akun._tertutup("pemilik:reset_2fa") akun_pemilik.reset_2fa(email: str) ->
    None`: target `kelola`, lalu `akun.lupakan_otp`; audit.
  - Ganti sandi oleh operator memakai `akun.ganti_sandi` yang sudah ada (gerbang sudah aktif di sumber sejak Task 1).

- [ ] **Step 1: Tulis check yang gagal** `akun_pemilik._check()` (rollback; `konfig_uji(bpt_mode="sumber")`;
  butuh `seed_demo` dengan SMD dan MBD; assert pesan "run bpt.setup.seed_demo first" kalau tidak ada; jumlah baris
  `User`, `Has Role`, `User Permission`, `DefaultValue`, `Sessions`, `Email Queue` sama sebelum dan sesudah):
  - Whitelist: `daftar` GET, tiga lainnya POST; `akun.reset_otp` tidak di-whitelist.
  - Mode: di `tunggal`, `salinan`, `sumbr` keempat method `PermissionError` "Tidak diizinkan." (Review Focus 4).
  - Pemanggil ditolak: operator SMD, System Manager uji, Administrator, owner uji tanpa Company permission, owner uji
    dengan dua Company permission.
  - Buat (sebagai owner uji SMD, `frappe.set_user`): `simpan_user(baru, "Operator Satu", pf_smd)` → Has Role tepat
    `{BPT User, Paket Max}` bila `bpt_paket` SMD bukan Pro; User Permission Company SMD, Plant Floor `pf_smd`, gudang
    akar, Workstation SMD; tidak ada `Email Queue` baru. Set SMD ke Pro (`db.set_value`), `simpan_user` lagi →
    `Paket Max` hilang.
  - Review Focus 2: `simpan_user(baru2, "X", pf_mbd)` → ditolak; `frappe.db.exists("User", baru2)` False, tidak ada
    User Permission untuk `baru2`.
  - Review Focus 1, keempat method ditolak dan `daftar` tidak memuatnya, keadaan target tidak berubah: operator MBD;
    owner SMD lain dan owner itu sendiri; Administrator; System Manager; akun mesin (Mesin BPT); user replikasi;
    operator SMD + System Manager lewat `akun._peran_sql`; operator dengan Company SMD tapi Plant Floor MBD; operator
    dengan dua Company permission; user tanpa role; email `administrator`/`guest`.
  - `daftar`: `pengguna` = tepat operator SMD (demo + uji), kunci persis seperti Interfaces; `bpt` =
    `peran.bpt_dari(company SMD)`.
  - Ubah: nama dan BPT (Plant Floor uji kedua di company SMD dengan `bpt_kode`, dibuat di check) → User Permission
    Plant Floor pindah; nonaktif → baris `Sessions` palsu operator hilang.
  - `sandi_sementara` → 16 karakter, `check_password` lolos, penanda `bpt_sandi_sementara` terisi; `reset_2fa` →
    `_otplogin`/`_otpsecret` hilang.
  - Argumen tambahan lewat `frappe.call(simpan_user, ..., roles=[{"role": "System Manager"}], peran="System Manager")`
    tidak memberi role lain.
  - `logs/bpt.akun.log` bertambah baris `pemilik:simpan_user` berisi `perusahaan`; tidak ada sandi yang dikembalikan
    di mana pun dalam teks log.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check` → FAIL (modul belum
  ada).
- [ ] **Step 3: Implementasi** `akun.beri_sandi_sementara`, `peran.atur` (flag), dan `akun_pemilik.py` sesuai
  Interfaces. Docstring modul: untuk apa dan kenapa (aturan target, kenapa modul terpisah, apa yang dipakai ulang).
- [ ] **Step 4: Jalankan** `akun_pemilik._check`, `akun._check_admin`, `akun._check`, `peran._check`,
  `bpt.replikasi.sumber._check` → semua `ok`.
- [ ] **Step 5: leak-hunter** atas diff (fokus: owner menyentuh akun di luar operator perusahaannya, `atur` dengan
  `ignore_permissions`, oracle keberadaan akun, role tambahan). Tambal + assert di `akun_pemilik._check`.
- [ ] **Step 6: Commit**

```bash
git add bpt/replikasi/akun_pemilik.py bpt/replikasi/akun.py bpt/peran.py
git commit -m "feat(akun): owners manage their company's operators on the cloud"
```

### Task 3: Layar Pengguna owner (Page, ikon, sidebar, blokir)

Spec §7.2 B (layar). Pola ikon dan gerbang mode sama dengan `pengguna-pertamina`.

**Files:**
- Create: `bpt/bpt/page/pengguna_bengkel/{__init__.py,pengguna_bengkel.json,pengguna_bengkel.js}`
- Modify: `bpt/desktop_icon/pengguna.json` (role `Pemilik BPT`, `modified`), `bpt/workspace_sidebar/pengguna.json`
  (item kedua, `modified`), `bpt/blokir.py` (gerbang per mode, `_pangkas`, `_check`),
  `bpt/public/js/pengguna.bundle.js` (dua jenis layar), `bpt/bpt/page/pengguna_pertamina/pengguna_pertamina.js`

**Interfaces:**
- Consumes: Task 2 (`akun_pemilik.daftar/simpan_user/sandi_sementara/reset_2fa`, bentuk `daftar`).
- Produces:
  - Page `pengguna-bengkel`, judul "Pengguna Bengkel", role `Pemilik BPT`; JS memanggil
    `bpt.pengguna.pasang(page, "bengkel")`.
  - Sidebar "Pengguna": item 1 "Pengguna Pertamina" → `pengguna-pertamina` (tetap), item 2 "Pengguna Bengkel" →
    `pengguna-bengkel`. Ikon "Pengguna": roles `Admin Pertamina`, `Pemilik BPT`.
  - `blokir.HALAMAN_MODE = {"pengguna-pertamina": "salinan", "pengguna-bengkel": "sumber"}` (Page diblokir kalau
    `mode()` bukan modenya), `blokir.MODE_PENGGUNA = ("salinan", "sumber")` (sidebar dan ikon "Pengguna" hanya di
    mode itu), menggantikan `HALAMAN_SALINAN`/`SIDEBAR_SALINAN`/`IKON_SALINAN`. `_pangkas` di mode sumber juga
    membuang ikon dan sidebar "Pengguna" kalau user bukan Administrator dan Has Role miliknya tidak memuat
    `Pemilik BPT` (System Manager memakai Users bawaan Frappe; tidak ada layar yang menolak di depan mata).
  - `bpt.pengguna.pasang(page, jenis = "pertamina")`, dengan tabel `JENIS` di bundle: `pertamina` (perilaku sekarang,
    `bpt.replikasi.akun.`) dan `bengkel` (`bpt.replikasi.akun_pemilik.`; kolom Nama+email, BPT (kode), Status, OTP
    "Terdaftar"/"Belum", Login terakhir; form Surel / Email, Nama, BPT (Select dari `daftar.bpt`, terisi otomatis bila
    hanya satu), Aktif; tombol "Tambah Operator"; kosong: "Belum ada operator."; sandi sementara langsung tampil
    setelah akun aktif dibuat, sama seperti sekarang).

- [ ] **Step 1: Tulis check yang gagal** di `blokir._check`:
  - `getpage` `pengguna-bengkel` ditolak di `tunggal`, `salinan`, `sumbr`; terbuka di `sumber`.
    `pengguna-pertamina` tetap hanya terbuka di `salinan`.
  - `_pangkas` ikon (label `Pengguna`, `BPT`, `Stock`, `Users`): tunggal → tanpa Pengguna (Review Focus 4); sumber
    sebagai `pemilik@sumedang.test` → Pengguna ada; sumber sebagai Administrator → Pengguna tidak ada; salinan
    sebagai Administrator → seperti sekarang; `Salinan` → tanpa Pengguna.
  - Sidebar "Pengguna" di sumber sebagai owner: item `pengguna-pertamina` terbuang (`_tanpa_tertutup`), tinggal
    `pengguna-bengkel`; di salinan kebalikannya.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.blokir._check` → FAIL.
- [ ] **Step 3: Implementasi** Page, JSON ikon/sidebar (naikkan `modified`), `blokir.py`, bundle. Ikuti skill
  `/blokir-access` untuk membuka Page dan method.
- [ ] **Step 4: Jalankan** `bench --site bpt.localhost migrate`, `bench build --app bpt`, lalu `blokir._check`,
  `peran._check`, `akun._check_admin`, `akun_pemilik._check`, `bpt.replikasi.kunci._check` → `ok`. Migrate dan
  build juga di `cloud.localhost`/`onprem.localhost` (satu bench, build sekali).
- [ ] **Step 5: Lihat sendiri di cloud** (sesi bench: `frappe.flags.bpt_sesi_bench`, Task 1): `CRAWL_SITE=cloud.localhost
  node tools/desk_crawl.mjs pemilik@sumedang.test operator@sumedang.test` → tanpa dialog error, "not found", atau 403
  di layar yang dipakai; owner melihat ikon Pengguna dan tabel operatornya; operator tidak melihat ikonnya. Di
  `onprem.localhost`, layar Admin Pertamina tidak berubah (`tools/e2e_salinan.sh crawl <folder>`).
- [ ] **Step 6: leak-hunter** atas diff (boot, blokir, Page roles). Tambal + assert di `blokir._check`.
- [ ] **Step 7: Commit**

```bash
git add bpt/bpt/page/pengguna_bengkel bpt/bpt/page/pengguna_pertamina/pengguna_pertamina.js \
  bpt/desktop_icon/pengguna.json bpt/workspace_sidebar/pengguna.json bpt/blokir.py bpt/public/js/pengguna.bundle.js
git commit -m "feat(pengguna): owner's Pengguna screen on the cloud"
```

### Task 4: Uji ujung ke ujung di cloud sungguhan

Spec §7.2 (Tujuan: "tiap akun yang login ke Desk di cloud wajib OTP"; owner mengurus operator). Bukti di situs
sumber yang sungguh di-migrate, bukan `konfig_uji`.

**Files:**
- Modify: `tools/e2e_salinan.sh` (check 9 baru, header, ringkasan akhir "checks %s-9"; `crawl` ikut menjelajah cloud
  sebagai owner dan operator)

**Interfaces:**
- Consumes: Task 1 (QR di langkah 1 login di sumber, gerbang sandi di sumber, `akun.ganti_sandi`), Task 2
  (`akun.beri_sandi_sementara`, method owner), Task 3 (Page owner).

- [ ] **Step 1: Tulis check 9** (pola check 7: Playwright, rahasia di file 0600 di `<folder>`, akun dihapus di
  `finally` juga saat gagal). Di `cloud.localhost`:
  1. Owner uji `pemilik.e2e@contoh.invalid` (Pemilik BPT, `peran.atur` ke company SMD), sandi sementara lewat
     `akun.beri_sandi_sementara`.
  2. Browser: login password → respons langkah 1 memuat `qrcode.kunci` → OTP dari kunci itu → Desk; dialog ganti sandi
     → `ganti_sandi` 200.
  3. `/desk/pengguna-bengkel` terbuka tanpa dialog; tabel tampil.
  4. POST `akun_pemilik.simpan_user` operator baru di BPT SMD → `sandi_sementara` → operator login di konteks baru
     (QR, OTP, `ganti_sandi`), lalu `frappe.client.get_list` Retest Tabung hanya berisi `plant_floor` SMD.
  5. Owner POST `simpan_user` dengan Plant Floor MBD → 403, user tidak ada.
  6. Login password saja owner (sesi baru) → tanpa sesi.
- [ ] **Step 2: Jalankan** `MULAI=9 tools/e2e_salinan.sh uji <folder>` → check 9 lulus; lalu tanpa `MULAI` → semua
  check 1-9 lulus, dan `tools/e2e_salinan.sh crawl <folder>` bersih di kedua situs.
- [ ] **Step 3: Commit**

```bash
git add tools/e2e_salinan.sh
git commit -m "test(e2e): cloud OTP sign-in and the owner's Pengguna screen on a real source site"
```

### Task 5: Docs, review keamanan menyeluruh, check lengkap

**Files:**
- Modify: `CLAUDE.md` (App map: `before_login`/`cek_login` berlaku di sumber; Page `pengguna-bengkel`; peran
  Pemilik BPT; Commands: `bpt.replikasi.akun_pemilik._check`; `akun.reset_otp`), `.claude/rules/replikasi.md`
  (Accounts per mode and 2FA: sumber, `wajib_2fa`, issuer per mode, `bpt_sesi_bench` untuk semua user, `reset_otp`;
  bagian baru "Owner screen"), `.claude/rules/peran.md` (Roles per mode, owner mengurus operator), `.claude/rules/
  blokir.md` (Pengguna per mode), `.claude/rules/tools.md` (`bpt_sesi_bench`, check 9, crawl cloud),
  `docs/panduan-tes-hybrid.md` (bagian baru "Akun di cloud": login owner pertama kali dengan QR, password saja
  ditolak, owner buat operator + sandi sementara + reset 2FA, operator ganti sandi, owner mencoba BPT lain lewat
  console browser → ditolak, demo tunggal tetap tanpa OTP, `reset_otp` dari bench; plus baris di tabel hasil),
  `docs/deploy-prep.md` (`reset_otp` ganti `reset_otp_admin`, cloud wajib OTP dan semua sesi berakhir saat migrate
  pertama, issuer "PERTA PAS Cloud"), spec §7.2 (catatan "dibangun", nama yang dipilih).

- [ ] **Step 1: Tulis docs** di atas.
- [ ] **Step 2: Jalankan agen `docs-sync`** dengan daftar file yang berubah di branch ini; betulkan temuannya.
- [ ] **Step 3: Jalankan agen `leak-hunter`** atas seluruh diff rencana ini (`git diff da9da19..HEAD`); tambal temuan
  dengan assert di check pemiliknya.
- [ ] **Step 4: Jalankan `/run-checks`** (semua `_check` di CLAUDE.md Commands di `bpt.localhost`, plus
  `tools/e2e_salinan.sh uji <folder>` dan `crawl`). Expected: semua lulus.
- [ ] **Step 5: Commit**

```bash
git add CLAUDE.md .claude/rules docs
git commit -m "docs: cloud OTP and the owner's Pengguna screen"
```

Sebelum push (nanti, kalau diminta): `git log --format=%B main..HEAD | grep -i co-authored` harus kosong.
