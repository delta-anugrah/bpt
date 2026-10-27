# BPT Hybrid P3: Mode Salinan (On-prem) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Situs `bpt_mode = salinan` (on-prem Pertamina) menarik data dari cloud tiap menit, memvalidasi dan
menyimpannya apa adanya, mengarsipkan yang dihapus, mencocokkan tiap malam, mendorong Alokasi balik ke cloud, dan
hanya punya akun Pertamina (diatur Admin Pertamina, wajib 2FA), tanpa Asisten.

**Architecture:** Paket `bpt/replikasi/` bertambah: `cocok` (hash partisi di MariaDB, dipakai kedua sisi, plus
pencocokan on-prem), `periksa` (validasi halaman, murni), `arsip` (DocType `Arsip Replikasi`), `salinan` (klien HTTP,
penerap halaman, putaran terjadwal, dorong Alokasi, DocType `Status Replikasi`), `kunci` (read-only dan yang dimatikan
di salinan), `akun` (aturan akun per mode, Admin Pertamina, 2FA, Page `pengguna-pertamina`). Cloud (`sumber.py`)
mendapat `ringkasan`, `daftar`, `ambil`, `alokasi`. Situs tanpa `bpt_mode` tetap seperti sekarang.

**Tech Stack:** Frappe `2231252`, ERPNext asli (bench Abel), MariaDB 11.8, Python 3.14, `requests` (ikut Frappe),
werkzeug test `Client`, openssl (CA uji).

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` revisi 3: §5, §6.2 (endpoint baru), §6.3,
§6.4, §6.5 (muat awal skala pilot), §6.6, §7, §7.1, §15 nomor 2, 3, 6; T6, T7, T12, T16, T17, T23, T25, T26, T27.
Aturan kode yang sudah ada: `.claude/rules/replikasi.md` (termasuk "Notes for P3").

## Global Constraints

- Semua Global Constraints rencana P1-P2 (`docs/superpowers/plans/2026-10-23-bpt-onprem-cloud-p1-p2.md`) tetap
  berlaku: mati secara default, cek `mode() == "<nilai>"` persis, kolom SQL cuma dari `skema.kolom()`, error ke klien
  generik, log tanpa isi record/rahasia/PEM, `konfig_uji` cuma di `_check`, uji autentikasi lewat WSGI asli, nama
  Indonesia + komentar Inggris + UI Indonesia tanpa `__()`, Python 3.14 + ruff + tab + baris ≤ 110, JSON DocType
  ditulis tangan dengan `modified` dinaikkan dan Select diawali opsi kosong, restart `bench start` setelah edit
  `hooks.py`, commit Conventional Commits Inggris tanpa atribusi Claude, tidak push.
- Bench mesin ini: `~/Desktop/Projects/pertamina/bpt-bench`, site `bpt.localhost` (mode tunggal, jangan diubah
  mode-nya). Uji mode lain di situs ini hanya lewat `konfig_uji` + rollback; uji ujung ke ujung di dua situs baru
  (Task 13).
- Tidak ada dialog error di layar yang dipakai; `boot` tidak boleh gagal (`.claude/rules/blokir.md`). Penolakan di
  salinan dicegah di klien dulu (form terkunci, field read-only), server hanya pagar terakhir.
- Penerapan halaman: satu halaman satu transaksi; kursor ditulis di transaksi yang sama; gagal apa pun → rollback utuh,
  kursor tidak maju, status error, jeda bertambah. Tidak pernah setengah halaman.
- Simpan apa adanya lewat `simpan.simpan`, tidak pernah controller. Rename lewat `frappe.rename_doc(..., merge=False)`
  dengan `frappe.flags.bpt_replikasi = True`. Hapus = arsip, tidak pernah `frappe.delete_doc`.
- Batas: `salinan.HALAMAN = 500` baris log per tarikan, `salinan.HALAMAN_MAKS_PUTARAN = 20`, `salinan.DETIK_PUTARAN =
  50`, jeda gagal 60, 120, 240 ... maksimal 900 detik dengan jitter ±20 %, timeout sambung 10 s baca 60 s, respons
  maksimal 20 MB, baris anak maksimal 40 per induk.
- Batas arsip per halaman per DocType: lebih dari `arsip.BATAS_JUMLAH = 100` baris, atau lebih dari `arsip.BATAS_PERSEN
  = 5` % baris lokal DocType itu (dengan minimal 10), menghentikan putaran tanpa menerapkan apa pun.
- Config on-prem (semua path file, rahasia tidak di site_config polos): `bpt_salinan_url`, `bpt_salinan_token_file`
  (`key:secret`, 0400), `bpt_salinan_sertifikat`, `bpt_salinan_kunci_privat`, `bpt_salinan_ca`, opsional
  `bpt_salinan_proxy`.
- **Keamanan per task (Abel 2026-10-27: setiap celah yang bisa dipakai hacker atau orang curang langsung ditambal
  dengan benar).** Reviewer tiap task wajib menjawab: siapa yang bisa memanggil ini (Guest, Desk biasa, owner,
  Pertamina, mesin, replikasi), apa yang terjadi dengan input jahat (tipe salah, terlalu besar, HTML, nama lain,
  diputar ulang), dan apakah ada jalur yang melewati pagar (SQL mentah, `ignore_permissions`, `db.set_value`, cache).
  Task yang menyentuh whitelist, auth, boot, izin, atau `replikasi/` menjalankan agen `leak-hunter` atas diff task itu
  sebelum commit. Celah yang ditemukan ditambal di task itu juga, dengan check yang menguncinya; tidak ditunda dan
  tidak cukup dengan komentar.
- Role baru: `Admin Pertamina` (`akun.ADMIN`). Tiga role salinan: `akun.PERAN_SALINAN = (peran.PERTAMINA,
  peran.PERTAMINA_MOR, akun.ADMIN)`. Role milik cloud: `akun.PERAN_CLOUD = (peran.PEMILIK, peran.OPERATOR, peran.MAX)`.

## Review Focus

1. Admin Pertamina mencoba menyentuh Administrator, System Manager, user replikasi, atau user dengan role owner lewat
   method `akun.*` (POST langsung, bukan layar). Harus ditolak dengan teks generik. Diuji di Task 10 Step 1.
2. Cloud yang lebih tua (di-restore) atau kiriman Alokasi lama tiba belakangan menimpa angka yang lebih baru. Harus
   dilewati karena `diubah` tidak lebih baru. Diuji di Task 11 Step 1.
3. Halaman yang berisi rename A→B dan rekaman baru bernama A (nama dipakai ulang di cloud). Harus: rename dulu, lalu
   A baru disimpan, tanpa tabrakan nama anak (Jejak). Diuji di Task 5 Step 1.
4. Pencocokan saat cloud kosong atau jauh lebih sedikit (restore gagal, DB baru). Harus berhenti dan alarm, tidak
   mengarsip atau "memperbaiki" apa pun. Diuji di Task 7 Step 1.
5. Putaran yang jalan bersamaan (cron tiap menit + `bench execute salinan.putaran` manual). Yang kedua harus langsung
   pulang tanpa menulis. Diuji di Task 6 Step 1.

---

### Task 1: Downtime Entry keluar dari `REPLIKA`

Spec §5 (revisi 3).

**Files:**
- Modify: `bpt/replikasi/skema.py`, `bpt/replikasi/simpan.py` (`_check`), `.claude/rules/replikasi.md`

**Interfaces:**
- Produces: `skema.REPLIKA` tanpa `"Downtime Entry"`; urutan sisanya tetap.

- [ ] **Step 1: Tulis check yang gagal.** Di `skema._check` tambah `assert "Downtime Entry" not in REPLIKA` dan
  `assert not log._aktif("Downtime Entry")` (di `konfig_uji(bpt_mode="sumber")`).
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.skema._check` → gagal.
- [ ] **Step 3: Hapus entri `Downtime Entry` dari `REPLIKA`.** `TERLARANG` tetap memuat `operator`. Di
  `simpan._check`, hitungan `Downtime Entry` tetap dipakai sebagai bukti hook Workstation tidak jalan (bukan karena
  direplikasi). Grep `Downtime` di `bpt/replikasi/` dan perbaiki komentar yang jadi salah.
- [ ] **Step 4: Jalankan** `skema._check`, `simpan._check`, `log._check`, `sumber._check` → lolos.
- [ ] **Step 5: Commit** `refactor(replikasi): stop replicating Downtime Entry`

### Task 2: Hash partisi dan endpoint pencocokan di cloud

Spec §6.2, §6.4.

**Files:**
- Create: `bpt/replikasi/cocok.py` (bagian hash; pencocokan on-prem ditambah di Task 7)
- Modify: `bpt/replikasi/sumber.py`

**Interfaces:**
- Consumes: `skema.REPLIKA`, `skema.ANAK`, `skema.kolom`, `skema.baca`, `sumber._jaga`.
- Produces:
  - `cocok.EMBER = 64`; `cocok.PARTISI = {"Workstation Type": None, "Plant Floor": None, "Workstation":
    "plant_floor", "Tabung LPG": "ember", "Retest Tabung": "plant_floor,tanggal"}`.
  - `cocok.ringkasan(dari: date, sampai: date) -> dict[str, dict[str, list[int, str]]]`: per DocType, kunci partisi
    (teks: `""` total, `"<plant_floor>"`, `"<ember>"`, `"<plant_floor>|<YYYY-MM-DD>"`) → `[jumlah, hash_hex16]`.
    Retest Tabung hanya `tanggal` di `[dari, sampai]`; DocType lain selalu semua. Hash per baris =
    `CONV(LEFT(MD5(CONCAT_WS(0x1f, <kolom backtick>)), 16), 16, 10)` di-`BIT_XOR` per partisi; untuk Retest Tabung
    hash induk di-XOR dengan hash baris Jejak-nya (join ke induk, kolom `skema.kolom("Jejak Proses Tabung")` +
    `parent`). Kolom NULL lewat `IFNULL(..., '')` supaya `CONCAT_WS` tidak melompatinya.
  - `cocok.daftar(doctype: str, partisi: str) -> dict[str, str]`: nama → hash baris (cara sama), paling banyak
    `cocok.DAFTAR_MAKS = 5000`; lebih → `frappe.ValidationError`.
  - `sumber.ringkasan(versi, dari, sampai)` GET, `sumber.daftar(versi, doctype, partisi)` GET,
    `sumber.ambil(versi, doctype, nama)` GET (`nama` JSON list ≤ 500, kembalian `skema.baca`). Ketiganya `_jaga()`
    dulu, parameter rusak → 417 "Parameter tidak valid. ID", rentang tanggal ≤ 400 hari, `max_statement_time = 30`,
    audit `ok` dengan jumlah. `METODE` jadi `(tarik, ringkasan, daftar, ambil)` (Task 11 menambah `alokasi`).

- [ ] **Step 1: Tulis check yang gagal** `cocok._check()` (rollback): `r1 = ringkasan(h, h)` untuk hari seed terakhir;
  ubah `tebal_cat` satu retest hari itu lewat SQL mentah tanpa menyentuh `modified` → hash partisi BPT-hari itu
  berubah, partisi lain sama; kembalikan nilainya → hash kembali sama dengan `r1` (urutan baris tidak berpengaruh);
  ubah `hasil` satu baris Jejak → hash induknya berubah; `daftar("Retest Tabung", kunci)` berisi semua nama partisi
  itu dan hash baris yang diubah beda; `daftar` untuk partisi > `DAFTAR_MAKS` (monkeypatch ke 3) → `ValidationError`.
  Tambah ke `sumber._check` bagian WSGI: `ringkasan`, `daftar`, `ambil` dengan header lengkap → 200; dengan token
  Desk biasa → 403; `ambil` dengan 501 nama → 417.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.cocok._check` → gagal (modul belum ada).
- [ ] **Step 3: Implement** sesuai Interfaces. Docstring `cocok.py`: kenapa hash di MariaDB (sama persis di kedua sisi,
  tanpa menarik baris ke Python, tahan 600 BPT).
- [ ] **Step 4: Jalankan** `cocok._check`, `sumber._check`, `replikasi.auth._check` → lolos. Catat durasi `ringkasan`
  35 hari di situs seed (untuk P4).
- [ ] **Step 5: Commit** `feat(replikasi): content hashes per partition and the reconciliation endpoints`

### Task 3: Validasi halaman (`periksa.py`)

Spec §6.3 "Validasi lengkap sebelum menulis", T6, T23.

**Files:**
- Create: `bpt/replikasi/periksa.py`

**Interfaces:**
- Consumes: `skema.REPLIKA`, `skema.ANAK`, `skema.kolom`, `frappe.get_meta`.
- Produces:
  - `class HalamanDitolak(frappe.ValidationError)` dengan `.alasan: str` (kode pendek, misal `"pola-nama:Retest
    Tabung"`), tanpa isi record.
  - `periksa.halaman(h: dict, kursor: int, versi: int) -> dict`: kembalikan halaman yang sudah dibersihkan (field di
    luar `kolom()` dibuang dan dihitung di `h["_dibuang"]`), atau lempar `HalamanDitolak`. Satu pelanggaran = seluruh
    halaman ditolak.
  - `periksa.POLA_NAMA = {"Retest Tabung": r"^RTB-\d{7}$", "Jejak Proses Tabung": r"^RTB-\d{7}-\d{2}$"}`; DocType lain:
    1-140 karakter, tanpa karakter kontrol dan tanpa `` < > " ' & ` ``.
  - `periksa.POLA_BUKTI = r"^(IMG-[A-Za-z0-9-]{1,80}\.jpg)?$"`.

  Aturan: `versi == sumber.VERSI`; kunci wajib (`rekaman`, `hapus`, `ganti_nama`, `urutan_terakhir`, `ada_lagi`);
  `urutan_terakhir >= kursor` (mundur ditolak); DocType di `REPLIKA` saja; tipe per fieldtype meta lokal (Int/Long Int
  → `int` bukan `bool`; Float/Currency/Percent → angka; Check → 0/1; Date `YYYY-MM-DD`; Datetime; Time; Data/Link/Select
  → `str` ≤ panjang field atau 140); Select ∈ opsi meta lokal; baris anak ≤ 40 per induk, nama anak berpola dan unik se
  halaman; `rekaman` total ≤ `sumber.BATAS_HALAMAN`; nama ganti_nama (lama dan baru) berpola; `gabung: True` ditolak
  (salinan tidak pernah merge).

- [ ] **Step 1: Tulis check yang gagal** `periksa._check()` (tanpa tulisan): halaman sah dari `sumber.halaman` situs
  ini lolos dan sama setelah dibersihkan; lalu satu kasus per aturan, tiap kasus `HalamanDitolak` dengan `alasan` yang
  diharapkan: nama `RTB-1<script>`, `bukti` `../../etc/passwd`, `status` `"Hilang"`, `p1` `"35"` (str), `p1` `True`,
  41 baris anak, DocType `User`, `gabung: True`, `urutan_terakhir = kursor - 1`, `versi = 2`, tanggal `2026-13-01`.
  Field asing `{"owner": "x@y"}` di rekaman → lolos, dibuang, `_dibuang == 1`.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.periksa._check` → gagal.
- [ ] **Step 3: Implement** sesuai Interfaces.
- [ ] **Step 4: Jalankan** `periksa._check` → lolos.
- [ ] **Step 5: Commit** `feat(replikasi): validate every page before the copy writes it`

### Task 4: Arsip (`arsip.py`, DocType `Arsip Replikasi`)

Spec §6.3 "Hapus jadi arsip", A7, T7.

**Files:**
- Create: `bpt/bpt/doctype/arsip_replikasi/{__init__.py,arsip_replikasi.json,arsip_replikasi.py}`, `bpt/replikasi/arsip.py`

**Interfaces:**
- Produces:
  - DocType `Arsip Replikasi` (autoname `autoincrement`, tanpa layar Desk untuk non-admin): `ref_doctype` Data, `nama`
    Data, `isi` Long Text (JSON baris induk + anak, semua kolom lokal), `urutan` Long Int, `waktu` Datetime, `status`
    Select (`\nDiarsip\nDipulihkan\nDihapus`). Izin baca: System Manager, `Admin Pertamina`; tulis: tidak ada (hanya kode).
  - `arsip.BATAS_JUMLAH = 100`, `arsip.BATAS_PERSEN = 5`.
  - `arsip.lewat_batas(doctype: str, n: int) -> bool`.
  - `arsip.arsipkan(doctype: str, nama: list[str], urutan: int) -> int`: salin baris (`select *` lokal boleh: tidak ke
    kabel) + anak ke `Arsip Replikasi`, lalu `delete` SQL induk dan anak. Nama yang tidak ada dilewati. Tidak commit.
  - `arsip.pulihkan(arsip_nama: str) -> None` dan `arsip.hapus_permanen(arsip_nama: str) -> None`: hanya System
    Manager (perintah bench tim kita atas persetujuan tertulis Admin Pertamina), commit, `audit`.

- [ ] **Step 1: Tulis check yang gagal** `arsip._check()` (rollback, `konfig_uji(bpt_mode="salinan")`): satu Retest
  seed diarsip → hilang dari tabel induk dan Jejak, satu baris `Arsip Replikasi` dengan `isi` memuat semua barisnya;
  `pulihkan` → baris kembali identik (bandingkan `frappe.db.sql("select * ...")` sebelum dan sesudah, anak juga);
  `lewat_batas("Retest Tabung", 101)` True, `lewat_batas("Workstation Type", 1)` False kalau lokal ≥ 20 baris dan
  True kalau 10 % dari 10 baris lokal; `arsipkan` nama tak ada → 0.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost migrate` lalu `bench --site bpt.localhost execute
  bpt.replikasi.arsip._check` → gagal.
- [ ] **Step 3: Implement** DocType (JSON tangan, `.claude/rules/frappe-json.md`) dan `arsip.py`.
- [ ] **Step 4: Jalankan** migrate, `arsip._check`, `blokir._check`, `peran._check` → lolos.
- [ ] **Step 5: Commit** `feat(replikasi): archive instead of delete on the copy`

### Task 5: Penerap halaman dan `Status Replikasi`

Spec §6.3 (simpan, ganti nama, setelah commit), §15 nomor 3, Review Focus 3.

**Files:**
- Create: `bpt/bpt/doctype/status_replikasi/{__init__.py,status_replikasi.json,status_replikasi.py}`,
  `bpt/replikasi/salinan.py`

**Interfaces:**
- Consumes: `periksa.halaman`, `simpan.simpan`, `arsip.arsipkan`, `arsip.lewat_batas`, `peran.sinkron`,
  `alokasi.sinkron`, `utils.publish`.
- Produces:
  - Single DocType `Status Replikasi`: `kursor` Long Int, `tahap` Select (`\nNormal\nGagal\nBerhenti`), `alasan` Data
    (kode pendek), `sukses_terakhir` Datetime, `gagal_terakhir` Datetime, `gagal_berturut` Int, `jeda_detik` Int,
    `jalan_lagi` Datetime, `data_per` Datetime (`waktu_server` halaman terakhir yang diterapkan), `rekaman_total` Long
    Int, `alokasi_terkirim` Datetime, `alokasi_penuh` Date. Baca: System Manager, Admin Pertamina, Pertamina, Pertamina
    MOR (badge). Tulis: tidak ada (hanya kode).
  - `salinan.PENGGUNA = "Administrator"` (`oleh` untuk `simpan`; on-prem tidak punya user replikasi).
  - `salinan.terapkan(h: dict, kursor: int) -> frappe._dict` (`rekaman`, `hapus`, `ganti_nama`, `plant_floor`:
    set nama BPT yang berubah, `struktur`: bool ada Plant Floor/Workstation berubah). Urutan: `periksa.halaman`; kalau
    `arsip.lewat_batas` untuk DocType mana pun → `HalamanDitolak("batas-arsip:<doctype>")` sebelum menulis; lalu
    ganti_nama (syarat: lama ada, baru belum ada; kalau tidak → `HalamanDitolak("ganti-nama")`), `simpan` per DocType
    urut `REPLIKA`, `arsipkan` untuk `hapus`, lalu `Status Replikasi.kursor = h["urutan_terakhir"]` dan `data_per`.
    Tidak commit. Rekaman yang target Link ke DocType `REPLIKA`-nya tidak ada lokal maupun di halaman →
    `HalamanDitolak("link:<doctype>.<field>")`. Link ke Company tidak dicek (Company tidak disalin).
  - `salinan.setelah_commit(hasil: frappe._dict) -> None`: `frappe.clear_document_cache` untuk yang berubah; kalau
    `struktur` → `peran.sinkron()` dan `alokasi.sinkron()`; `utils.publish(pf)` sekali per BPT.

- [ ] **Step 1: Tulis check yang gagal** `salinan._check_terapkan()` (rollback, `konfig_uji(bpt_mode="salinan")`),
  halaman sintetis berbentuk respons `tarik`:
  1. Workstation Type `"Cek Salinan A"` + Plant Floor dan Retest baru (nama `RTB-99xxxxx`) dengan Jejak → tersimpan,
     `creation`/`modified` sama dengan halaman, `owner == PENGGUNA`, `Tabung LPG.jumlah_retest` tidak berubah (tidak
     ada `after_insert`), kursor di `Status Replikasi` = `urutan_terakhir`.
  2. Halaman kedua: ganti_nama `A → B` dan rekaman baru bernama `A` di halaman yang sama → ada `A` dan `B`, `B` membawa
     isi lama (Review Focus 3); Retest yang dua induknya bertukar nama dalam satu halaman tidak menabrak nama anak.
  3. ganti_nama ke nama yang sudah ada → `HalamanDitolak("ganti-nama")`, tidak ada yang berubah (bandingkan jumlah
     baris dan kursor setelah `frappe.db.rollback(save_point=...)`).
  4. `hapus` 101 Retest → `HalamanDitolak("batas-arsip:Retest Tabung")`, tidak ada yang terarsip.
  5. Retest yang `tabung`-nya tidak ada → `HalamanDitolak("link:Retest Tabung.tabung")`.
  6. Plant Floor dengan `bpt_mor` pindah → `struktur` True, dan `setelah_commit` membuat user Pertamina MOR MOR baru
     bisa membaca BPT itu (`frappe.has_permission` sebagai `mor3@contoh.test` setelah memindah ke MOR 3).
- [ ] **Step 2: Jalankan** migrate lalu `bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan` →
  gagal.
- [ ] **Step 3: Implement** DocType dan `terapkan`/`setelah_commit`. Pakai savepoint di check, bukan di kode jalan.
- [ ] **Step 4: Jalankan** `_check_terapkan`, `simpan._check`, `periksa._check` → lolos.
- [ ] **Step 5: Commit** `feat(replikasi): apply a validated page atomically on the copy`

### Task 6: Klien HTTP dan putaran terjadwal

Spec §6.3 (jadwal, klien HTTP, kursor milik sendiri, kalau gagal, kalau putus), §6.5, Review Focus 5.

**Files:**
- Modify: `bpt/replikasi/salinan.py`, `bpt/hooks.py`

**Interfaces:**
- Consumes: `terapkan`, `setelah_commit` (Task 5); `sumber.VERSI`.
- Produces:
  - `salinan.Klien`: `__init__()` membaca config (Global Constraints), file token dan sertifikat harus ada dan tidak
    world-readable (else `frappe.ValidationError("config-salinan")`). Method `tarik(kursor, batas) -> dict`,
    `ringkasan(dari, sampai) -> dict`, `daftar(doctype, partisi) -> dict`, `ambil(doctype, nama) -> list`,
    `alokasi(baris: list) -> dict`. Satu `requests.Session`: `cert=(sertifikat, kunci_privat)`, `verify=ca`,
    `allow_redirects=False`, `proxies` dari `bpt_salinan_proxy`, timeout `(10, 60)`, `stream=True` dengan batas 20 MB,
    header `Authorization: token key:secret`. Status ≠ 200 → `salinan.GagalSumber(status, pesan_pendek)`; 417 dengan
    "Kursor di depan sumber" atau "Kursor terlalu lama" → `salinan.KursorDitolak`.
  - `salinan.putaran(klien: Klien | None = None) -> str`: hanya `mode() == "salinan"` (else pulang `"bukan-salinan"`);
    `GET_LOCK("bpt_salinan:<db>", 0)` sibuk → `"sibuk"`; `tahap == "Berhenti"` → `"berhenti"`; `now < jalan_lagi` →
    `"jeda"`. Loop sampai `DETIK_PUTARAN` atau `HALAMAN_MAKS_PUTARAN` atau `not ada_lagi`: `tarik(kursor, HALAMAN)` →
    `terapkan` → `commit` → `setelah_commit`. Lalu `dorong_alokasi(klien)` (Task 11). Sukses → `tahap Normal`,
    `gagal_berturut 0`. `HalamanDitolak` → rollback, `tahap Berhenti`, `alasan`. `KursorDitolak` → `tahap Berhenti`,
    `alasan "kursor-di-depan"`/`"kursor-terlalu-lama"`. `GagalSumber`/jaringan → rollback, `tahap Gagal`, `jeda_detik`
    berikut, `jalan_lagi`. Semua lewat `replikasi.audit(hasil=..., halaman=..., rekaman=..., ms=...)`.
  - `salinan.lanjutkan() -> str` (System Manager, bench): `tahap Normal`, `jalan_lagi` kosong.
  - `salinan.muat_awal(batas: int = 1000) -> str` (bench, tim kita): `putaran` berulang tanpa batas waktu sampai
    `not ada_lagi`, commit per halaman, bisa dihentikan dan dilanjutkan (§6.5).
  - `hooks.scheduler_events["cron"] = {"* * * * *": ["bpt.replikasi.salinan.putaran_terjadwal"]}`;
    `putaran_terjadwal()` = `putaran()` yang tidak pernah melempar (error tercatat di status dan audit).

- [ ] **Step 1: Tulis check yang gagal** `salinan._check_putaran()` (rollback; klien palsu kelas kecil di check yang
  mengembalikan halaman-halaman berurutan): tiga halaman → `kursor` = `urutan_terakhir` halaman ketiga, `data_per`
  terisi; halaman kedua rusak (`HalamanDitolak`) → kursor berhenti di halaman pertama dan `tahap Berhenti`; klien
  melempar `GagalSumber` tiga kali → `jeda_detik` 60, 120, 240 (±20 %) dan `gagal_berturut 3`; `KursorDitolak` →
  `Berhenti`/`kursor-di-depan`; `konfig_uji(bpt_mode="sumber")` → `"bukan-salinan"`; kunci dipegang koneksi DB kedua
  (`frappe.db.__class__` baru, pola `log._check` bagian 2) → `"sibuk"` tanpa tulisan (Review Focus 5); `Klien()`
  dengan file token mode 0644 → `ValidationError`.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.salinan._check_putaran` → gagal.
- [ ] **Step 3: Implement** `Klien`, `putaran`, `putaran_terjadwal`, `lanjutkan`, `muat_awal`; tambah cron di
  `hooks.py`. Minta Abel restart `bench start`, lalu `clear-cache`.
- [ ] **Step 4: Jalankan** `_check_putaran`, `_check_terapkan` → lolos; `bench --site bpt.localhost execute
  bpt.replikasi.salinan.putaran_terjadwal` di situs tunggal → `"bukan-salinan"` tanpa tulisan.
- [ ] **Step 5: Commit** `feat(replikasi): the on-prem puller, every minute, with backoff and a stop state`

### Task 7: Pencocokan on-prem

Spec §6.4, T16, Review Focus 4.

**Files:**
- Modify: `bpt/replikasi/cocok.py`, `bpt/hooks.py`

**Interfaces:**
- Consumes: `cocok.ringkasan`, `cocok.daftar` (lokal, Task 2), `Klien.ringkasan/daftar/ambil` (Task 6),
  `simpan.simpan`.
- Produces:
  - `cocok.cocokkan(klien, dari: date, sampai: date) -> dict` (`diperbaiki`, `lebih`: daftar `{doctype, nama}`,
    `partisi_beda`). Partisi yang hash-nya beda → `daftar` kedua sisi → nama kurang atau hash beda → `ambil` per 500 →
    `simpan` (satu transaksi per partisi, commit). Nama lebih di lokal → dicatat saja, tidak pernah dihapus.
  - Anomali: total cloud satu DocType < 50 % total lokal dengan lokal ≥ 20, atau cloud kosong sementara lokal tidak →
    berhenti sebelum memperbaiki apa pun, `Status Replikasi.tahap Berhenti`, `alasan "cloud-anjlok"`.
  - `cocok.malam()` (daily, 35 hari terakhir) dan `cocok.penuh()` (weekly, semua partisi per 400 hari) di
    `scheduler_events`, hanya mode salinan, lewati kalau `tahap == "Berhenti"`.

- [ ] **Step 1: Tulis check yang gagal** `cocok._check_salinan()` (rollback; klien palsu yang menjawab dari fungsi lokal
  `cocok.ringkasan/daftar` dan `skema.baca` atas data "cloud" yang direkam sebelum lokal dirusak): ubah `tebal_cat`
  satu retest dan hapus satu retest lain lewat SQL → `cocokkan` mengembalikan `diperbaiki == 2` dan keduanya kembali
  identik; tambah retest lokal yang tidak ada di cloud → `lebih` memuatnya dan barisnya tetap ada; klien palsu yang
  menjawab ringkasan kosong → `Berhenti`/`cloud-anjlok` dan tidak ada yang berubah (Review Focus 4).
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan` → gagal.
- [ ] **Step 3: Implement**; tambah `daily` `cocok.malam` dan `weekly` `cocok.penuh` di `hooks.py`.
- [ ] **Step 4: Jalankan** `cocok._check_salinan`, `cocok._check` → lolos.
- [ ] **Step 5: Commit** `feat(replikasi): nightly reconciliation that repairs, reports extras and stops on a collapse`

### Task 8: Read-only dan yang dimatikan di salinan

Spec §7 (read-only, yang dimatikan, `ensure_setup`), §15 nomor 2 dan 6, T17.

**Files:**
- Create: `bpt/replikasi/kunci.py`
- Modify: `bpt/hooks.py`, `bpt/peran.py` (`boot`), `bpt/public/js/blokir.bundle.js`, `bpt/public/js/asisten.bundle.js`,
  `bpt/asisten.py`, `bpt/setup.py` (`seed_demo`, loop company di `ensure_setup`), `bpt/stok.py` (`tutup_kemarin`),
  `bpt/blokir.py`

**Interfaces:**
- Produces:
  - `kunci.tolak_tulis(doc, method=None)`: doc_events `"*"` `before_insert`, `validate`, `on_trash`, `before_rename`;
    di mode salinan, DocType `REPLIKA` (dan anak `ANAK`) tanpa `frappe.flags.bpt_replikasi` → `frappe.throw("Data ini
    salinan dari cloud dan tidak bisa diubah di sini.", frappe.PermissionError)`.
  - Boot (`peran.boot`, semua user termasuk admin): `bootinfo.bpt_mode = mode()`, `bootinfo.bpt_hanya_baca =
    list(REPLIKA)` di salinan else `[]`, `bootinfo.bpt_asisten = asisten.aktif()`.
  - `asisten.aktif() -> bool`: `mode() != "salinan"`. `tanya` dan `unduh` diawali `if not aktif(): frappe.throw(...,
    frappe.PermissionError)`. `asisten.bundle.js` tidak memasang tombol kalau `!frappe.boot.bpt_asisten`.
  - `blokir.bundle.js`: form DocType di `bpt_hanya_baca` → `frm.disable_form()` dan tanpa tombol; list-nya tanpa New.
  - Di salinan: `seed_demo` → `frappe.throw` (bukan dialog: dipanggil dari bench); `stok.tutup_kemarin` pulang tanpa
    apa-apa; `blokir` menutup Delivery Note, Stock Entry, Warehouse, Customer, Item, Bin, Stock Ledger Entry, dan
    `/api/method/frappe.core.doctype.user.user.sign_up`; `ensure_setup` hanya memproses company default (§15 nomor 2).

- [ ] **Step 1: Tulis check yang gagal** `kunci._check()` (rollback, `konfig_uji(bpt_mode="salinan")`): `insert`,
  `save`, `delete_doc`, `rename_doc` Workstation Type sebagai Administrator → `PermissionError` masing-masing; dengan
  `frappe.flags.bpt_replikasi = True` → lolos; Alokasi Tabung tetap bisa disimpan (tidak di `REPLIKA`); boot palsu
  (`frappe._dict()` lewat `peran.boot`) memuat `bpt_hanya_baca == list(REPLIKA)` dan `bpt_asisten is False`;
  `asisten.tanya(...)` → `PermissionError` tanpa memanggil API; `seed_demo()` → `ValidationError`;
  `stok.tutup_kemarin()` tidak membuat Stock Entry; `blokir.blokir()` memuat Delivery Note. Di `konfig_uji(bpt_mode=
  None)` semuanya kembali seperti sekarang (boot `bpt_asisten is True`, `bpt_hanya_baca == []`).
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.kunci._check` → gagal.
- [ ] **Step 3: Implement**; edit `hooks.py` (doc_events `"*"` ditambah empat event); restart `bench start`,
  `clear-cache`, `bench build --app bpt`.
- [ ] **Step 4: Jalankan** `kunci._check`, `blokir._check`, `peran._check`, `asisten._check`, `pengiriman._check`,
  `setup._check_seed`, lalu `node tools/desk_crawl.mjs` dan `node tools/asisten_desk.mjs` (mode tunggal tidak berubah:
  tombol Asisten tetap ada) → lolos.
- [ ] **Step 5: Commit** `feat(replikasi): the copy is read-only, without the Asisten, stock, DOs or sign-up`

### Task 9: Akun per mode dan 2FA

Spec §7.1 (akun Pertamina hanya di on-prem, 2FA), T27.

**Files:**
- Create: `bpt/replikasi/akun.py`
- Modify: `bpt/hooks.py`, `bpt/setup.py` (`ensure_setup`, `_login_demo`, pembuatan user demo)

**Interfaces:**
- Produces:
  - `akun.ADMIN = "Admin Pertamina"`, `akun.PERAN_SALINAN`, `akun.PERAN_CLOUD` (Global Constraints).
  - `akun.terlarang(roles: set[str]) -> set[str]`: di sumber `roles & PERAN_SALINAN`, di salinan `roles & PERAN_CLOUD`,
    di tunggal `set()`.
  - `akun.cek_user(doc, method=None)`: doc_event User `validate`; `terlarang` tidak kosong → `frappe.throw("Peran ini
    tidak dipakai di server ini.", frappe.ValidationError)`.
  - `akun.cek_login(login_manager)`: hook `on_session_creation`; user dengan role `terlarang` → `frappe.throw(...,
    frappe.AuthenticationError)` (sesi tidak jadi), audit `tolak:akun-mode`.
  - `akun.pastikan()` dipanggil `ensure_setup` sesudah `pastikan_mode`: Role `Admin Pertamina` ada (`desk_access` 1);
    di salinan: System Settings `enable_two_factor_auth = 1`, `two_factor_method = "OTP App"`,
    `bypass_2fa_for_retricted_ip_users = 0`, `force_user_to_reset_password = 90`, `otp_issuer_name = "PERTA PAS"`, dan
    `Role.two_factor_auth = 1` untuk `PERAN_SALINAN`. Di mode lain tidak menyentuh setelan 2FA (P5 yang menyalakannya
    untuk owner di cloud).
  - Demo: di sumber user demo Pertamina (`setup.PERTAMINA_USER`, `setup.MOR_USER`) tidak dibuat dan `_login_demo`
    melewatinya; di salinan tidak ada user demo sama sekali (`seed_demo` sudah ditolak).

- [ ] **Step 1: Tulis check yang gagal** `akun._check()` (rollback): di `konfig_uji(bpt_mode="sumber")` menyimpan user
  baru dengan role Pertamina → `ValidationError`; owner demo tetap bisa disimpan; di `konfig_uji(bpt_mode="salinan")`
  user dengan `Pemilik BPT` → `ValidationError`, dengan `Pertamina MOR` → lolos; `cek_login` dengan login_manager
  palsu (`frappe._dict(user=...)`) untuk owner di salinan → `AuthenticationError`; `akun.pastikan()` di salinan →
  `two_factor_is_enabled_for_(<user Pertamina uji>)` True dan System Settings sesuai nilai di atas; di tunggal
  `terlarang({...semua...}) == set()`.
- [ ] **Step 2: Login sungguhan lewat WSGI** (bagian commit `akun._check`, pola `replikasi.auth._check`, user buangan
  `cek-akun@contoh.invalid` dengan role Pertamina, dihapus di `finally`): di `konfig_uji(bpt_mode="sumber")` `POST
  /api/method/login` → gagal tanpa cookie `sid` user itu. Catatan: `konfig_uji` hanya berlaku di proses ini; request
  WSGI di proses yang sama, jadi berlaku.
- [ ] **Step 3: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.akun._check` → gagal.
- [ ] **Step 4: Implement**; `hooks.py`: `on_session_creation = ["bpt.replikasi.akun.cek_login"]`, doc_events User
  `validate` → `akun.cek_user` (di samping `on_update` yang ada). Restart `bench start`, `clear-cache`.
- [ ] **Step 5: Jalankan** `akun._check`, `peran._check`, `replikasi.auth._check`, `setup._check_seed` → lolos;
  `bench --site bpt.localhost migrate` bersih (setelan 2FA situs tunggal tidak berubah).
- [ ] **Step 6: Commit** `feat(replikasi): Pertamina accounts only on the copy, owners only on the cloud, 2FA on the copy`

### Task 10: Layar Admin Pertamina (`pengguna-pertamina`)

Spec §7.1 (Admin Pertamina, sandi sementara, audit), T26, Review Focus 1.

**Files:**
- Modify: `bpt/replikasi/akun.py`, `bpt/blokir.py` (`HALAMAN_BOLEH`, izin method), `bpt/setup.py` (Has Role untuk
  Page/ikon kalau perlu)
- Create: `bpt/bpt/page/pengguna_pertamina/{__init__.py,pengguna_pertamina.json,pengguna_pertamina.js}`,
  `bpt/desktop_icon/pengguna.json`

**Interfaces:**
- Consumes: `akun.ADMIN`, `akun.PERAN_SALINAN`, `peran.MOR`, `peran.atur_mor` (lewat `peran.ubah` di User
  `on_update`).
- Produces (semua `@frappe.whitelist(methods=["POST"])` kecuali `daftar` GET; semua diawali `_jaga_admin()`: mode
  salinan dan role `ADMIN`, else `frappe.PermissionError` teks "Tidak diizinkan."):
  - `akun.daftar() -> list[dict]`: user yang role BPT-nya ⊆ `PERAN_SALINAN` dan tidak kosong: `email`, `nama`,
    `peran` (satu dari tiga), `mor`, `aktif`, `login_terakhir`.
  - `akun.simpan_user(email: str, nama: str, peran: str, mor: str | None = None, aktif: int = 1) -> dict`: buat atau
    ubah; `peran ∈ PERAN_SALINAN`; `mor ∈ peran.MOR_OPSI` wajib untuk Pertamina MOR dan dikosongkan untuk lainnya;
    `user_type "System User"`; role BPT user diganti jadi tepat `peran` (role non-BPT tidak pernah ditambah).
    Target ditolak kalau: Administrator, Guest, punya System Manager, punya `replikasi.PERAN`, punya role di luar
    `PERAN_SALINAN` dari daftar role BPT, atau dirinya sendiri dengan `aktif = 0`. Simpan lewat `frappe.get_doc` +
    `flags.ignore_permissions` di dalam fungsi ini saja.
  - `akun.sandi_sementara(email: str) -> str`: sandi acak `secrets.token_urlsafe(12)` (16 karakter), `update_password`,
    lalu `last_password_reset_date = today - 91 hari` supaya Frappe memaksa ganti sandi saat login
    (`frappe/auth.py` `force_user_to_reset_password`), dikembalikan sekali, tidak pernah dicatat.
  - `akun.reset_2fa(email: str) -> None`: hapus default `<user>_otplogin` dan `<user>_otpsecret`
    (`frappe.twofactor.clear_default`), tanpa email.
  - `akun.buat_admin(email: str) -> str`: bench saja (tim kita), mode salinan, buat user dengan role `ADMIN` dan
    `Pertamina`, kembalikan sandi sementara.
  - Tiap aksi: `akun.audit(aksi, target, **field)` → satu baris JSON di `logs/bpt.akun.log` (pola `replikasi.audit`,
    logger `bpt.akun`), tanpa sandi.
  - Page `pengguna-pertamina` (roles: `Admin Pertamina`): tabel user, form tambah/ubah, tombol "Sandi sementara" (dialog
    menampilkan sandi sekali) dan "Reset 2FA". Teks Indonesia. Ikon desktop "Pengguna" (role `Admin Pertamina`).

- [ ] **Step 1: Tulis check yang gagal** `akun._check_admin()` (rollback, `konfig_uji(bpt_mode="salinan")`, user uji
  admin dan target dibuat di check, `frappe.set_user(admin)`): `simpan_user` membuat Pertamina MOR dengan `MOR 3` →
  `peran.ubah` menulis izin MOR 3; ganti ke Pertamina → `bpt_mor` kosong; `sandi_sementara` → `check_password` lolos
  dengan sandi itu dan `LoginManager.force_user_to_reset_password()` True untuk user itu; `reset_2fa` menghapus default
  OTP. Penolakan (Review Focus 1), masing-masing `PermissionError` atau `ValidationError` tanpa perubahan:
  `simpan_user("Administrator", ...)`, target dengan System Manager, target dengan `Replikasi BPT`, target dengan
  `Pemilik BPT`, `peran="System Manager"`, admin menonaktifkan dirinya, user Pertamina biasa (bukan admin) memanggil
  `daftar`, dan semua method di `konfig_uji(bpt_mode="sumber")`. `logs/bpt.akun.log` memuat aksi dan tidak memuat sandi.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.replikasi.akun._check_admin` → gagal.
- [ ] **Step 3: Implement** method, Page, ikon; izinkan Page dan method di `blokir` (ikuti skill `/blokir-access`).
- [ ] **Step 4: Jalankan** `akun._check_admin`, `akun._check`, `blokir._check`, `peran._check` → lolos; `bench build
  --app bpt`.
- [ ] **Step 5: Commit** `feat(replikasi): Admin Pertamina manages Pertamina accounts on the copy`

### Task 11: Dorong Alokasi on-prem → cloud

Spec §6.6, T25, Review Focus 2.

**Files:**
- Modify: `bpt/replikasi/sumber.py`, `bpt/replikasi/salinan.py`, `bpt/alokasi.py`, `bpt/setup.py` (Property
  Setter), `bpt/bpt/doctype/alokasi_tabung/alokasi_tabung.json`, `bpt/replikasi/log.py` (`TULIS_TERCATAT`),
  `bpt/hooks.py`

**Interfaces:**
- Consumes: `_jaga` (cloud), `Klien.alokasi` (Task 6), `Status Replikasi.alokasi_terkirim`/`alokasi_penuh`.
- Produces:
  - Field `Alokasi Tabung.diubah_salinan` (Datetime, read_only, hidden, permlevel 1).
  - `sumber.alokasi(versi, baris)` `@frappe.whitelist(methods=["POST"])`, masuk `METODE`: `_jaga()`; `baris` JSON list
    ≤ 1000 dari `{"bpt": str, "alokasi_harian": int 0..100000, "annealing": 0|1, "diubah": "YYYY-MM-DD HH:MM:SS[.ffffff]"
    ≤ now + 5 menit}`; satu pelanggaran → 417 "Parameter tidak valid. ID". Per baris: tidak ada → `tidak_ada`;
    `diubah <= diubah_salinan` → `lewat`; else `frappe.db.set_value(DT, bpt, {alokasi_harian, annealing,
    diubah_salinan}, update_modified=False)` dengan `frappe.flags.bpt_replikasi`. Kembalian `{"versi", "id",
    "diterima": n, "lewat": n, "tidak_ada": [..≤50]}`; audit `ok` dengan jumlah.
  - Cloud read-only: di mode sumber `setup.ensure_setup` memasang Property Setter `read_only = 1` untuk
    `alokasi_harian` dan `annealing` (mode lain: menghapusnya); `alokasi.cek_tulis(doc, method)` (doc_event Alokasi
    Tabung `validate`): di sumber, perubahan dua field itu tanpa `frappe.flags.bpt_replikasi` → `PermissionError`;
    `alokasi.contoh()` ditolak di sumber.
  - `salinan.dorong_alokasi(klien) -> dict`: baris on-prem `modified >= alokasi_terkirim` (atau semua kalau
    `alokasi_penuh != today`), per 1000; sukses → `alokasi_terkirim = max(modified)` terkirim, `alokasi_penuh = today`
    kalau penuh. Gagal tidak menghentikan putaran tarik (status alasan `alokasi-gagal`, dicoba putaran berikut).

- [ ] **Step 1: Tulis check yang gagal.** `sumber._check` bagian WSGI (commit, bersih di `finally`): POST dua baris
  untuk BPT seed → `diterima 2` dan nilai di DB berubah, `modified` tidak berubah; kirim ulang sama → `lewat 2`; baris
  dengan `diubah` lebih tua → `lewat` dan nilai tidak mundur (Review Focus 2); `alokasi_harian = -1`, `annealing = 2`,
  1001 baris, `diubah` satu jam di depan → 417 dan tidak ada yang berubah; nama tak dikenal → `tidak_ada`; token Desk
  biasa → 403. `salinan._check_alokasi()` (rollback, klien palsu yang merekam kiriman): ubah satu Alokasi on-prem →
  `dorong_alokasi` mengirim tepat baris itu dengan field persis `{bpt, alokasi_harian, annealing, diubah}`; panggil lagi
  tanpa perubahan → mengirim 0 baris (kecuali penuh harian); `alokasi_penuh` kemarin → mengirim semua baris.
  `alokasi._check_mode()` (rollback): di `konfig_uji(bpt_mode="sumber")` `doc.save()` yang mengubah `alokasi_harian`
  → `PermissionError`; `contoh()` → `ValidationError`; Property Setter `read_only` ada setelah `ensure_setup` hanya di
  sumber.
- [ ] **Step 2: Jalankan** ketiga check → gagal.
- [ ] **Step 3: Implement**; tambah baris `set_value` cloud ke `log.TULIS_TERCATAT` dengan alasan "Alokasi Tabung tidak
  di REPLIKA"; `hooks.py` doc_event Alokasi Tabung `validate`. Restart `bench start`, migrate, `clear-cache`.
- [ ] **Step 4: Jalankan** `sumber._check`, `salinan._check_alokasi`, `alokasi._check_mode`, `log._check`,
  `peran._check` (Alokasi per role) → lolos.
- [ ] **Step 5: Commit** `feat(replikasi): Alokasi flows back from the copy to the cloud`

### Task 12: Badge "Data per" di BPT Live

Spec §7 (badge), §6.3 "Kalau koneksi putus".

**Files:**
- Modify: `bpt/api.py`, `bpt/public/js/bpt_live.bundle.js`, `bpt/blokir.py` (kalau method perlu diizinkan)

**Interfaces:**
- Produces: `api.status_salinan() -> dict | None` (whitelist GET): di salinan `{"data_per": str, "jeda_menit": int,
  "tahap": str}` dari `Status Replikasi`; di mode lain `None`. Bundle: kalau tidak `None`, badge "Data per HH:MM" di
  pojok BPT Live, kelas peringatan kalau `jeda_menit > 10` dengan teks "Data tertunda", dipoll tiap 60 detik, dibersihkan
  saat halaman ditinggal. `twin.js` tidak disentuh.

- [ ] **Step 1: Tulis check yang gagal**: `kunci._check` ditambah `api.status_salinan()` di tunggal `is None` dan di
  salinan berisi tiga kunci dengan `jeda_menit` benar untuk `data_per` 15 menit lalu.
- [ ] **Step 2: Jalankan** `kunci._check` → gagal.
- [ ] **Step 3: Implement**; `bench build --app bpt`.
- [ ] **Step 4: Jalankan** `kunci._check`, `node tools/twintest.mjs`, `node tools/peta_desk.mjs` → lolos (tunggal tanpa
  badge).
- [ ] **Step 5: Commit** `feat(bpt-live): data age badge on the copy`

### Task 13: Uji ujung ke ujung dua situs

Selesai 2026-10-27 (0dff7e7, 5ff506a, 507b91c; crawl layar salinan: 4c6929f, 1fcda6c).

Spec §6.5, §6.6, §11 (sebagian; nginx asli dan uji negatif di P4).

**Files:**
- Create: `tools/ca_dev.sh`, `tools/gerbang_dev.py`, `tools/e2e_salinan.sh`
- Modify: `.claude/rules/tools.md`

**Interfaces:**
- Produces:
  - `tools/ca_dev.sh <folder>`: openssl, CA uji + sertifikat server `localhost` + sertifikat klien `onprem`, kunci 0600,
    mencetak SHA-256 DER sertifikat klien.
  - `tools/gerbang_dev.py --dengar 127.0.0.1:8443 --ke http://127.0.0.1:8001 --host cloud.localhost --ca ... --cert ...
    --key ... --gerbang-file ...`: pengganti nginx untuk dev saja (stdlib `http.server` + `ssl`, wajib sertifikat
    klien dari CA uji). Hanya meneruskan `/api/method/<sumber.METODE>`; **menimpa** `X-BPT-Gerbang`,
    `X-BPT-Sertifikat` (`quote` PEM), `X-BPT-IP` (alamat klien), menghapus `X-Forwarded-For`. Hanya mendengar di
    127.0.0.1. Docstring: bukan untuk server, nginx di P4.
  - `tools/e2e_salinan.sh`: urutan uji di bawah, gagal di langkah pertama yang salah.

- [ ] **Step 1: Butuh dari Abel.** Di terminal Abel (butuh sandi root MariaDB): `bench new-site cloud.localhost` dan
  `bench new-site onprem.localhost`, `install-app erpnext bpt`, setup wizard. Sebelum `install-app bpt`: `bench --site
  cloud.localhost set-config bpt_mode sumber` dan `bench --site onprem.localhost set-config bpt_mode salinan`
  (§7: `bpt_mode` sebelum install). Claude tidak menjalankan `new-site`.
- [ ] **Step 2: Siapkan.** Cloud: `seed_demo` (dua BPT cukup: `seed_demo(days=1)`), `log.isi_awal`, `buat_klien`, isi
  `bpt_replikasi_gerbang` dan `bpt_replikasi_klien` (sidik dari `ca_dev.sh`, ip `127.0.0.1/32`). On-prem: isi config
  `bpt_salinan_*` (URL `https://localhost:8443`), `akun.buat_admin`. Jalankan `gerbang_dev.py`.
- [ ] **Step 3: Jalankan** `tools/e2e_salinan.sh`. Yang harus lolos:
  1. `salinan.muat_awal` → jumlah Retest, Tabung, Workstation, Plant Floor on-prem = cloud; `cocok.cocokkan` 35 hari →
     `diperbaiki 0`, `lebih []`.
  2. Ubah status satu Workstation dan rename satu Workstation Type di cloud; buat dan batalkan DO di cloud →
     `putaran` → on-prem mengikuti (status Tabung Siap Kirim lagi).
  3. Hapus satu Retest di cloud → on-prem: hilang dari tabel, ada di `Arsip Replikasi`.
  4. Ubah Alokasi satu BPT di on-prem → `putaran` → nilai cloud sama, `modified` cloud tidak berubah.
  5. Matikan `gerbang_dev.py` → `putaran` → `tahap Gagal`, jeda 60; nyalakan lagi, tunggu jeda → `Normal`.
  6. Login on-prem sebagai owner demo → ditolak; login cloud sebagai user Pertamina (dibuat paksa lewat SQL di cloud
     untuk uji) → ditolak.
  7. BPT Live on-prem sebagai admin menampilkan badge "Data per"; tombol Asisten tidak ada.
- [ ] **Step 4: Commit** `test(replikasi): end-to-end copy between two local sites through a dev mTLS gate`

### Task 14: Tutup fase P3

**Files:**
- Modify: `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/peran.md`, `.claude/rules/asisten.md`,
  `.claude/rules/blokir.md`, `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` (status, keputusan builder
  yang beda dari spec), `docs/deploy-prep.md` (config on-prem, egress, 2FA)

- [ ] **Step 1:** Jalankan `/run-checks`: semua `_check` di CLAUDE.md plus `cocok`, `periksa`, `arsip`, `salinan`
  (`_check_terapkan`, `_check_putaran`, `_check_alokasi`), `kunci`, `akun` (`_check`, `_check_admin`),
  `alokasi._check_mode`; `uvx ruff check bpt tools` dan `uvx ruff format --check` file yang diubah.
- [ ] **Step 2:** Agen `leak-hunter` atas diff P3 (fokus: `akun.*`, `sumber.alokasi`, `kunci`, boot). Bereskan temuan
  dengan check yang mengunci tiap temuan.
- [ ] **Step 3:** Agen `docs-sync` dan `docs-sweep` dengan daftar file yang berubah; perbaiki docs yang jadi salah
  (CLAUDE.md: perintah `_check` baru, App map `bpt/replikasi/`, cron baru, role Admin Pertamina).
- [ ] **Step 4: Commit** `docs: P3 copy mode, accounts and Alokasi push`

## Di luar rencana ini

- nginx asli, uji negatif lewat nginx, uji beban (P4). Pengerasan, 2FA owner di cloud, cosign (P5). Alarm keluar
  (email/SIEM) dan runbook (P7). SSO (P8). Jalur mesin: `docs/superpowers/plans/2026-10-27-bpt-mesin-api.md`.
