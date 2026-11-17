# BPT Jalur Mesin (API Masuk + Mesin Tiruan) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mesin BPT bisa mengirim hasil retest ke cloud lewat `bpt.mesin.kirim` (token per mesin, BPT dari akun,
idempoten), dan mesin tiruan `tools/mesin_tiruan.py` membuktikan alur mesin → cloud → on-prem ujung ke ujung.

**Architecture:** Modul baru `bpt/mesin.py`: akun mesin (`buat_mesin`), validasi kiriman, insert Retest Tabung lewat
controller biasa (aturan `rbs` dan `after_insert` jalan, doc_events mencatat log replikasi), rate limit dan audit.
Gerbang token (`replikasi.auth.saring_token`) mendapat cabang untuk role `Mesin BPT`, pola lapis 4b. Mati kecuali site
config `bpt_mesin = 1`; mode salinan selalu menolak.

**Tech Stack:** Frappe `2231252`, Python 3.14 (server), Python stdlib saja (mesin tiruan), werkzeug test `Client`.

**Spec:** `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` revisi 3 §6.7, A8, T24; §5 (field
`id_mesin` di `tidak`).

## Global Constraints

- Global Constraints rencana P3 (`docs/superpowers/plans/2026-10-27-bpt-onprem-p3.md`) berlaku, termasuk aturan
  keamanan per task (leak-hunter sebelum commit untuk tiap task di sini, karena semuanya menyentuh auth atau whitelist).
- Belum diputuskan (nunggu jawaban Mas Samuel): segel per retest dari mesin supaya on-prem bisa membuktikan data tidak
  diubah di cloud. Rencana ini tidak menutup jalan itu: `kirim` menerima kunci tambahan yang tidak dikenal hanya kalau
  versi kiriman nanti menambahnya.
- Mati secara default: tanpa `bpt_mesin = 1` endpoint menolak (403 "Ditolak. ID <id>"); mode salinan selalu menolak.
  Situs tanpa akun mesin tidak berubah perilaku.
- Role `mesin.PERAN = "Mesin BPT"`: Website User, tanpa Desk, tanpa izin DocType. Field `User.bpt_mesin_bpt` (Link
  Plant Floor, permlevel 1, read_only) lewat `bpt_` custom field di `setup.py`.
- **BPT tidak pernah dari kiriman**: `plant_floor = User.bpt_mesin_bpt`. Kunci `plant_floor` atau `bpt` di kiriman
  diabaikan.
- Nilai turunan tidak diterima dari mesin (status, alasan_afkir, jumlah_plat, berat_akhir, jalur_pas,
  persen_pengembangan, tanggal, retest_ke, source): kunci-kunci itu di kiriman → retest itu `tolak` dengan alasan
  `field-turunan`, supaya vendor tahu.
- Batas: 200 retest per kiriman, body 1 MB, `id_mesin` 1-64 karakter `[A-Za-z0-9._:-]`, 18 baris jejak, `BATAS_PANGGIL_MESIN
  = 60` per 60 detik per akun (config `bpt_mesin_batas_panggil`).
- Rentang nilai (di luar → `tolak` dengan kode `<field>-rentang`): `waktu_baca` dalam 30 hari terakhir dan ≤ now + 5
  menit; `kelas` R1-R4 (R4 ditolak kalau BPT tidak punya annealing: `Alokasi Tabung.annealing` = 0); `gas_dibuang`
  0-3 kg; `p1` 1-100 dan `p2` 0-100 bilangan bulat dengan `p2 <= p1` (satuan seperti seed: `p1` 30-36, `p2` 0-5), keduanya boleh kosong untuk R2 dan Bocor; `tebal_plat` 0-5 mm; `berat_aktual` 3-7 kg;
  `tebal_cat` 0-500 µm; `torsi_valve` 0-30 Nm; `tahun_pembuatan` 1970-tahun ini; `berat_tertulis` 4-6 kg; teks ≤ 140
  tanpa `` < > " ' & ` ``; `bukti` pola `periksa.POLA_BUKTI`; `langkah` 1-18 unik, `status` Lulus/Gagal, `waktu`
  `HH:MM:SS`.
- Jawaban dan log tidak pernah memuat traceback, isi retest, atau token.

## Review Focus

1. Mesin mengirim ulang kiriman yang sama setelah timeout (jawaban pertama hilang). Harus `sudah` dengan nama retest
   yang sama, tidak dobel, `jumlah_retest` tabung tidak naik dua kali. Diuji di Task 3 Step 1.
2. Satu retest rusak di tengah kiriman 200. Yang lain tetap masuk, yang rusak `tolak`, tidak ada setengah retest (induk
   tanpa jejak). Diuji di Task 3 Step 1.
3. Token mesin dipakai ke `/api/resource/Retest Tabung`, `frappe.client.insert`, atau dengan cookie. Harus 403. Diuji
   di Task 2 Step 1.
4. Dua mesin di dua BPT mengirim `id_mesin` yang sama. Keduanya harus masuk (kunci idempotensi per akun). Diuji di
   Task 3 Step 1.
5. Tabung yang sama datang dari dua retest dalam satu kiriman (retest ulang hari itu). Harus urut `waktu_baca`,
   `retest_ke` 1 lalu 2. Diuji di Task 3 Step 1.

---

### Task 1: Field dan role

Spec §6.7 (akun mesin, idempotensi), §5.

**Files:**
- Modify: `bpt/bpt/doctype/retest_tabung/retest_tabung.json`, `bpt/replikasi/skema.py`, `bpt/setup.py`
- Create: `bpt/mesin.py` (konstanta dan `_check` awal)

**Interfaces:**
- Produces:
  - `Retest Tabung.id_mesin`: Data 140, `unique: 1`, `read_only: 1`, `no_copy: 1`, di section terakhir; `skema.REPLIKA
    ["Retest Tabung"]["tidak"] = ("id_mesin",)`.
  - Custom field `User.bpt_mesin_bpt` (Link Plant Floor, permlevel 1, read_only, di bawah `bpt_mor`).
  - Role `Mesin BPT` dibuat `ensure_setup` (`desk_access` 0).
  - `mesin.PERAN = "Mesin BPT"`, `mesin.METODE = ("bpt.mesin.kirim",)`, `mesin.VERSI = 1`, `mesin.BATAS_RETEST = 200`,
    `mesin.BATAS_PANGGIL_MESIN = 60`.
  - `mesin.pengguna_mesin(user: str) -> bool` (False untuk Administrator/Guest, pola `replikasi.pengguna_replikasi`).

- [ ] **Step 1: Tulis check yang gagal** `mesin._check()` bagian 1 (tanpa tulisan): `frappe.get_meta("Retest
  Tabung").get_field("id_mesin").unique == 1`; `"id_mesin" in skema.REPLIKA["Retest Tabung"]["tidak"]`;
  `frappe.db.exists("Role", PERAN)`; `pengguna_mesin("Administrator") is False`.
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.mesin._check` → gagal.
- [ ] **Step 3: Implement**; naikkan `modified` JSON Retest Tabung; migrate.
- [ ] **Step 4: Jalankan** migrate, `mesin._check`, `skema._check`, `setup._check_seed` → lolos.
- [ ] **Step 5: Commit** `feat(mesin): machine role, its BPT field and the idempotency key on Retest Tabung`

### Task 2: Akun mesin dan gerbang token

Spec §6.7 (akun mesin, gerbang token), T24, Review Focus 3.

**Files:**
- Modify: `bpt/mesin.py`, `bpt/replikasi/auth.py`

**Interfaces:**
- Consumes: `mesin.PERAN`, `mesin.METODE`, `replikasi.tolak`, `replikasi.audit_terbatas`, `blokir.panggilan`.
- Produces:
  - `mesin.buat_mesin(plant_floor: str, nama: str, keluar: str, ip: str | None = None) -> str`: mode tunggal atau
    sumber; Plant Floor harus ada dengan `bpt_kode`; email `mesin-<bpt_kode lower>-<nama slug>@mesin.invalid`; pola
    `sumber.buat_klien` (Website User tanpa password, role tepat `PERAN`, menolak user yang punya role lain, rotasi key,
    file 0600, commit); set `bpt_mesin_bpt`; `ip` (CIDR, opsional) disimpan di config situs `bpt_mesin_ip = {email:
    [CIDR]}` oleh tim kita, fungsi ini hanya mencetak pengingatnya.
  - `auth._saring_mesin(user: str) -> None`, dipanggil `saring_token` untuk `mesin.pengguna_mesin(user)` sebelum cabang
    lain: sama seperti `_saring_replikasi` (header `token` persis `key:secret` milik user itu, tanpa sesi cookie atau
    `sid`), lalu `mode() in ("tunggal", "sumber")` dan `blokir.panggilan()` adalah method di `mesin.METODE`; kalau
    `bpt_mesin_ip` punya entri untuk user itu, `X-BPT-IP` (ditimpa nginx `mesin.<domain>`, P4) harus masuk. Penolakan →
    `replikasi.tolak("mesin:<alasan>", user=..., path=replikasi.jalur())`.

- [ ] **Step 1: Tulis check yang gagal** `mesin._check()` bagian WSGI (commit, pola `replikasi.auth._check`; akun
  buangan lewat `buat_mesin` untuk BPT seed SMD ke file sementara; `finally` hapus user, file, kunci rate limit):
  `kirim` dengan token → bukan 403 (di task ini boleh 417/200 sesuai stub); token ke `/api/resource/Retest Tabung`,
  `/api/method/frappe.client.insert`, `/api/method/bpt.replikasi.sumber.tarik` → 403; login cookie (password acak di
  check) lalu `kirim` dengan cookie → 403; token dengan `key` user lain → 403; `konfig_uji(bpt_mode="salinan")` → 403;
  `bpt_mesin_ip` berisi `203.0.113.0/24` dan `X-BPT-IP: 198.51.100.1` → 403; `buat_mesin` kedua kali → key lama 401/403;
  `buat_mesin` untuk email user owner demo (monkeypatch slug) → `ValidationError`.
- [ ] **Step 2: Jalankan** `mesin._check` → gagal.
- [ ] **Step 3: Implement**; `kirim` sementara: `_jaga_mesin()` lalu `{"versi": VERSI}` (Task 3 mengisinya).
- [ ] **Step 4: Jalankan** `mesin._check`, `replikasi.auth._check`, `sumber._check`, `peran._check` → lolos.
- [ ] **Step 5: Commit** `feat(mesin): per-machine accounts limited to the machine endpoint by the token gate`

### Task 3: Isi `kirim`

Spec §6.7 (di cloud, idempotensi, jawaban, batas), Review Focus 1, 2, 4, 5.

**Files:**
- Modify: `bpt/mesin.py`

**Interfaces:**
- Consumes: `rbs`, `setup.STATIONS`, `setup.SUMBER` (nama stasiun dan sumber per langkah sebagai cadangan kalau
  Workstation BPT itu tidak punya `bpt_stasiun` = langkah), `periksa.POLA_BUKTI` (rencana P3 Task 3; kalau P3 belum
  dikerjakan, definisikan pola yang sama di `mesin.py` dan ganti jadi impor saat P3 masuk).
- Produces:
  - `mesin._jaga_mesin() -> frappe._dict` (`user`, `plant_floor`, `id`): `bpt_mesin == 1` else `tolak("mesin:mati")`;
    mode salinan → `tolak`; `pengguna_mesin`; `bpt_mesin_bpt` terisi dan Plant Floor ada; rate limit Redis per user
    (pola `sumber._jaga`, `incrby` lalu `expire`) → 429.
  - `mesin.periksa_retest(r: dict, plant_floor: str) -> tuple[dict | None, str | None]`: data siap insert atau kode
    alasan (Global Constraints).
  - `mesin.kirim(versi, retest)` `@frappe.whitelist(methods=["POST"])`: `_jaga_mesin()`; `versi == VERSI`, `retest`
    list 1..200 (else 417 "Parameter tidak valid. ID"); urut `waktu_baca`; per retest: kunci `f"{user}:{id_mesin}"`
    sudah ada → `sudah` + nama; else savepoint → buat Tabung LPG kalau belum (status `Dalam Retest`, field dari
    `tabung`) → `frappe.get_doc({"doctype": "Retest Tabung", ...}).insert(ignore_permissions=True)` dengan
    `plant_floor`, `source "Mesin"`, `retest_ke = jumlah_retest + 1`, `id_mesin`, jejak (`stasiun` dari Workstation
    BPT itu, `sumber` dari `setup.SUMBER`) → `baru` + nama; error validasi atau `UniqueValidationError` (balapan dua
    kiriman sama) → rollback ke savepoint → `sudah` kalau kuncinya kini ada, else `tolak` dengan kode. Kembalian
    `{"versi", "id", "hasil": [{"id_mesin", "hasil", "nama"|"alasan"}]}`. Satu baris audit `logs/bpt.mesin.log`
    (logger `bpt.mesin`): user, plant_floor, jumlah per hasil, ms.

- [ ] **Step 1: Tulis check yang gagal** `mesin._check_kirim()` (rollback, langsung memanggil `kirim` dengan
  `frappe.set_user(<akun mesin uji>)` dan `frappe.local.request` palsu seperti `blokir._check`; akun dibuat di check):
  1. Satu retest sah (kelas R3, `berat_aktual` 4,88, `p1` 35, `p2` 2) → `baru`; Retest tersimpan dengan `plant_floor`
     akun (walau kiriman berisi `plant_floor` BPT lain), `status Lulus`, `jalur_pas "T2"`, `jumlah_plat 2`, `source
     "Mesin"`; Tabung baru `Siap Kirim`, `jumlah_retest 1`; ada baris `Log Replikasi` untuk Retest dan Tabung di
     `konfig_uji(bpt_mode="sumber")`.
  2. Kirim ulang persis → `sudah` dengan nama sama; jumlah Retest dan `jumlah_retest` tidak berubah (Review Focus 1).
  3. Kiriman 3 retest dengan yang tengah `p1 = "x"` → `baru`, `tolak` (`p1-tipe`), `baru`; retest yang ditolak tidak
     meninggalkan Retest maupun Jejak (Review Focus 2).
  4. Kiriman berisi `status: "Lulus"` → `tolak` (`field-turunan`).
  5. Akun mesin kedua di BPT lain dengan `id_mesin` sama → `baru` (Review Focus 4).
  6. Dua retest tabung sama, `waktu_baca` terbalik di kiriman → `retest_ke` 1 lalu 2 menurut waktu (Review Focus 5).
  7. Kelas R4 di BPT tanpa annealing → `tolak` (`kelas-annealing`); `bocor_awal` 1 → `status Afkir`, `alasan_afkir
     Bocor`; `waktu_baca` 31 hari lalu → `tolak` (`waktu_baca-rentang`); 201 retest → 417.
  8. `bpt_mesin` tidak diisi → `PermissionError` teks "Ditolak. ID".
- [ ] **Step 2: Jalankan** `bench --site bpt.localhost execute bpt.mesin._check_kirim` → gagal.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Jalankan** `mesin._check_kirim`, `mesin._check`, `log._check` (insert lewat Document, jadi tidak ada
  tulisan tak tercatat baru), `skema._check` → lolos.
- [ ] **Step 5: Commit** `feat(mesin): kirim stores machine retests through the RBS rules, idempotently`

### Task 4: Mesin tiruan

Spec §6.7 (mesin tiruan).

**Files:**
- Create: `tools/mesin_tiruan.py`
- Modify: `.claude/rules/tools.md`

**Interfaces:**
- Produces: `python3 tools/mesin_tiruan.py --url <https://host> --kunci <file key:secret> [--n 20] [--terus --jeda 30]
  [--ulang 0.2] [--seed 1] [--ca <file>] [--host <Host header>]`. Python stdlib saja (`urllib.request`, `ssl`,
  `json`, `random`, `argparse`), tidak mengimpor `bpt` (meniru mesin sungguhan). Membangkitkan retest dengan sebaran
  seperti `setup._buat_retest` (kelas, bocor ~0,5 %, pengembangan ~0,65 %, berat 4,64-5,04 kg, jejak 1-18 sesuai
  kelas dan afkir), `id_mesin` `TIRUAN-<seed>-<nomor>`, `waktu_baca` sekarang dengan zona `+07:00`. `--ulang` = porsi
  kiriman sebelumnya yang dikirim ulang. Mencetak ringkasan per kiriman (`baru`, `sudah`, `tolak` per alasan) dan exit
  1 kalau ada `tolak` yang tidak disengaja atau HTTP ≠ 200.

- [ ] **Step 1: Tulis uji yang gagal**: jalankan `python3 tools/mesin_tiruan.py --url http://bpt.localhost:8001 --kunci
  <file dari buat_mesin> --n 20 --ulang 0.5` di situs tunggal dengan `bench --site bpt.localhost set-config bpt_mesin 1`
  (hapus lagi sesudahnya) → harus gagal karena file belum ada.
- [ ] **Step 2: Implement** skrip.
- [ ] **Step 3: Jalankan** perintah Step 1 dua kali → kali pertama `baru 20`, kali kedua `baru 20, sudah 10`, exit 0;
  jumlah Retest BPT itu naik tepat 40. Lalu `bench --site bpt.localhost set-config bpt_mesin 0` dan hapus akun uji
  serta retest `TIRUAN-*` (perintah bersih-bersih di docstring skrip).
- [ ] **Step 4: Commit** `feat(tools): fake machine that posts sample retests to bpt.mesin.kirim`

### Task 5: Ujung ke ujung dan tutup

Selesai 2026-10-27 (fded1a4, 043a776; putaran perbaikan: 158cbce, 1fcda6c, 4c6929f).

Spec §6.7 (uji ujung ke ujung). Butuh P3 Task 13 (dua situs, `gerbang_dev.py`).

**Files:**
- Modify: `tools/e2e_salinan.sh`, `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/peran.md`,
  `docs/deploy-prep.md` (hostname `mesin.<domain>`, server block satu path, `bpt_mesin`)

- [ ] **Step 1:** Di `cloud.localhost`: `set-config bpt_mesin 1`, `buat_mesin` untuk satu BPT. Tambah langkah di
  `tools/e2e_salinan.sh`: `mesin_tiruan.py --n 50 --ulang 0.2` ke cloud → `salinan.putaran` di on-prem → 50 retest
  `TIRUAN-*` ada di on-prem dengan isi `REPLIKA` sama (`cocok.cocokkan` hari ini → `diperbaiki 0`), dan Dasbor Proses
  on-prem menghitungnya.
- [ ] **Step 2: Jalankan** `tools/e2e_salinan.sh` → lolos semua langkah (P3 + mesin).
- [ ] **Step 3:** `/run-checks`, agen `leak-hunter` (fokus `mesin.py`, `auth._saring_mesin`), `docs-sync`, `docs-sweep`;
  perbaiki temuan dan docs (CLAUDE.md: `bpt.mesin._check`, `_check_kirim`, App map `bpt/mesin.py`, role Mesin BPT).
- [ ] **Step 4: Commit** `docs: machine ingestion path and its end-to-end test`

## Di luar rencana ini

- nginx `mesin.<domain>` dan uji negatif lewat nginx (P4). mTLS per mesin dan bentuk akhir kiriman: setelah vendor
  mesin jelas (spec §14, A8).
