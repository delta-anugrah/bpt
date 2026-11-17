# Panduan tes manual: hybrid cloud + on-prem (branch `feat/bpt-onprem-cloud`)

Untuk Abel. Besok kita tes bareng sama Claude. Panduan ini dipakai sebagai daftar centang.
Waktu: sekitar 60 sampai 100 menit (bagian 1 otomatis makan ±10 menit, sisanya manual).

Dua catatan sebelum mulai:

- **Restart `bench start` dulu.** `hooks.py` berubah pagi ini, dan worker lama masih pegang hooks lama di memori.
  Ctrl-C di tab `bench start`, jalankan lagi, lalu `cd $BENCH && bench --site cloud.localhost clear-cache`
  (ulangi untuk `onprem.localhost` dan `bpt.localhost`). Kalau lupa, hasil tes bisa aneh (hook baru tidak jalan).
- **Jalur mesin sekarang wajib `bpt_mesin_gerbang`.** Cloud menolak `kirim` kalau rahasia gerbang tidak diset dan
  tidak dikirim. Cek 8 di tes otomatis sudah mengurusnya sendiri. Di tes manual bagian 9, rahasia itu diset di
  persiapan dan WAJIB dikirim lewat `--gerbang-file` (itu cara `tools/mesin_tiruan.py` membacanya: dari file, bukan
  dari variabel lingkungan).

## Lanjutan (sesi berikutnya)

Status 2026-10-28 sore: bagian 1-10 **lulus** (tabel di bagian 12). Bagian 11 (akun di cloud, 2026-10-29) baru ditulis, belum dites manual. Tinggal putuskan push dan PR.

Sebelum mulai:
- [ ] `make dev` dari repo (Makefile bench yang lama sudah dihapus 2026-11-04), lalu `clear-cache` di 3 situs (Persiapan).
- [ ] Nyalakan gerbang dev (0.1). Matikan lagi sebelum `e2e_salinan.sh uji`: skrip itu memakai port 8443 sendiri.
- [ ] Di cloud: kembalikan Status `SMD-04 Leakage Test` ke **Produksi** (masih Pemeliharaan dari B2).
- [ ] Siapkan aplikasi OTP di HP (bagian 5).

Masih dibuka:
- Status di kartu stasiun (form BPT) kembali ke bahasa Inggris setelah update realtime, sampai halaman dimuat ulang (kosmetik).
- Segel per retest: ditunda sampai mesin beneran dihubungkan.
- Administrator di salinan sekarang juga wajib OTP (Abel 2026-10-29), dan tiap akun daftar OTP lewat QR di layar login pertama kali (bagian 0.2).
- Sesudah bagian 10: putuskan push dan PR.

## Yang dites, versi singkat

Satu BPT bisa jalan di dua tempat:

- **Cloud** (`cloud.localhost`, mode `sumber`): sumber data. Di sini data dibuat dan diubah.
- **Salinan on-prem** (`onprem.localhost`, mode `salinan`): salinan baca-saja milik Pertamina. Tiap menit dia
  "menarik" perubahan dari cloud. Satu-satunya yang boleh ditulis di salinan: angka Alokasi, dan itu dikirim balik ke cloud.
- **Tunggal** (`bpt.localhost`): demo biasa, tanpa replikasi. Harus tetap jalan seperti dulu.

Plus: akun Admin Pertamina di salinan (dengan 2FA), dan jalur mesin (mesin BPT kirim data retest ke cloud).

## Persiapan (lakukan sebelum mulai)

1. **File hosts.** Browser butuh tahu `cloud.localhost` dan `onprem.localhost`. Jalankan sekali:
   ```bash
   echo "127.0.0.1 cloud.localhost onprem.localhost" | sudo tee -a /etc/hosts
   ```
   (Kalau `bpt.localhost` juga belum ada di hosts, tambahin: `127.0.0.1 bpt.localhost`.)
   Alamat yang dipakai: `http://cloud.localhost:8001`, `http://onprem.localhost:8001`, `http://bpt.localhost:8001`.
2. **Aplikasi OTP di HP** (Google Authenticator atau sejenisnya). Salinan wajib 2FA lewat aplikasi ini.
3. **`bench start`** jalan di satu tab terminal sendiri (port 8001): `make dev` dari repo. Jangan ditutup.
4. **Python 3.14** (`python3.14 --version`). `python3` bawaan macOS itu 3.9, jangan dipakai.
5. **Password Administrator** cloud dan onprem: yang Abel set waktu `new-site`. Jangan ditulis di file ini.
   Di onprem, Administrator juga wajib OTP: login pertama kali langsung nampilin QR buat discan (bagian 0.2).
6. Biar singkat, di terminal yang sama tiap kali:
   ```bash
   export BENCH=~/Desktop/Projects/pertamina/bpt-bench
   export REPO=~/Desktop/Projects/pertamina/bpt
   export E=~/bpt-e2e        # folder sertifikat tes, HARUS di luar repo git
   export BPT_BENCH=$BENCH   # WAJIB: tools/e2e_salinan.sh kalau tidak diberi ini pakai ~/Desktop/bpt-bench
   ```
   Semua perintah `bench ...` dijalankan dari `$BENCH` (`cd $BENCH`).

Semua perintah dan teks di sini sudah dicocokkan dengan kode atau dicoba (yang hanya baca). Kalau ada tanda **(cek dulu)**, itu berarti belum bisa dipastikan; sekarang tidak ada yang tersisa.

Catatan penting: `tools/e2e_salinan.sh siapkan` mematikan scheduler di cloud dan onprem. Jadi salinan **tidak**
menarik data sendiri. Di tes manual, kita tarik sendiri dengan perintah "putaran" (lihat 0.1).

---

## 0. Alat bantu untuk tes manual

### 0.1 Gerbang tes + tarik data (dipakai di bagian 2, 5, 6, 7, 8)

Salinan menarik data lewat "gerbang" (pengganti nginx, `tools/gerbang_dev.py`). `e2e_salinan.sh uji` menyalakannya
sendiri lalu mematikan lagi. Untuk tes manual, nyalakan sendiri di tab terminal baru:

```bash
python3.14 $REPO/tools/gerbang_dev.py --dengar 127.0.0.1:8443 --ke http://127.0.0.1:8001 --host cloud.localhost \
  --ca $E/ca.crt --cert $E/server.crt --key $E/server.key --gerbang-file $E/gerbang
```

Biarkan jalan. Lalu **tarik data** (disebut "putaran") kapan pun perlu:

```bash
cd $BENCH && bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
```

Hasil yang benar: tercetak satu kata kode, `ok` (juga kalau tidak ada yang baru). Kode lain: `sibuk` (ada putaran lain
jalan), `berhenti` (sedang ditahan rem, lihat bagian 8), `jeda` (sedang menunggu setelah gagal), `ditolak` (baru saja
ditahan rem), `gagal`.
Status terakhir bisa dilihat di Desk onprem sebagai Administrator: `/desk/status-replikasi` (kolom Tahap harus **Normal**).

### 0.2 Daftarin OTP untuk satu akun di salinan (dipakai di bagian 4)

Tiap akun di salinan, `Administrator` juga (Abel 2026-10-29), daftar OTP sendiri waktu login pertama kali.
Nggak lewat email (salinan nggak punya email keluar):

1. Buka `http://onprem.localhost:8001/login`, isi email (atau `Administrator`) dan sandi.
2. Akun yang belum daftar: layar **Verification** nampilin kode QR dan kunci manual di bawahnya.
3. Scan QR pakai aplikasi OTP (Google Authenticator atau sejenisnya). Kalau gagal scan: tambah akun, pilih
   **masukkan kunci setup**, ketik kuncinya, jenis **berbasis waktu**.
4. Ketik 6 angka dari aplikasi. Lakukan dalam 3 menit setelah sandi diterima; lewat itu Frappe bilang
   "Invalid Login", ulangi dari langkah 1 (QR-nya sama).
5. Kode benar = terdaftar. Login berikutnya cuma minta kode, QR nggak muncul lagi.

Yang nggak boleh dapat QR (layar bilang "Pendaftaran OTP belum selesai. Hubungi Admin Pertamina."): sandi sementara
yang lewat 24 jam, akun dengan peran yang dilarang di salinan. Sandi saja (tanpa kode) harus ditolak. Kode yang
ganti tiap 30 detik: kalau ditolak terus, pastikan jam HP dan Mac otomatis. Jangan tempel kunci ke file di repo.

HP Administrator hilang: `bench --site onprem.localhost execute bpt.replikasi.akun.reset_otp`, lalu login
lagi dan scan QR baru. Akun lain: Admin Pertamina klik **Reset 2FA** di layar Pengguna (D10).

---

## 1. Jalan cepat: tes otomatis (jalankan duluan)

Kalau bagian ini merah, berhenti dan kabari Claude. Jangan lanjut tes manual di atas fondasi yang rusak.

### 1.1 Tes dua situs: `tools/e2e_salinan.sh`

Skrip ini 11 cek otomatis (cek 1-10 dan 12) antara `cloud.localhost` dan `onprem.localhost`. Hanya untuk situs `*.localhost`,
menolak `bpt.localhost`. Harus ada `bench start`, `python3.14`, dan `BPT_BENCH` sudah di-export (Persiapan nomor 6). Cek 7 pakai Playwright, jadi:

```bash
cd $REPO/tools && npm ci     # sekali saja
npx playwright-core install chromium   # sekali saja: browser-nya (chromium-1208)
```

Mau pakai Chrome atau Chromium lain? Set `BPT_CHROME` ke file program browser-nya.

Urutan (sekali di awal; kalau folder `$E` sudah pernah dibuat dan di-`siapkan`, lompat ke `uji`):

```bash
$REPO/tools/ca_dev.sh $E                 # bikin CA dan sertifikat tes (menolak kalau $E sudah ada CA)
$REPO/tools/e2e_salinan.sh siapkan $E    # isi data, log perubahan, klien, config, scheduler dimatikan
$REPO/tools/e2e_salinan.sh uji $E        # cek 1-10 dan 12, berhenti di cek pertama yang gagal.
```

Mau lewat gerbang nginx asli (Docker, bukan `gerbang_dev.py`)? Pakai folder dari `tools/ca_replikasi.sh` (bukan
`ca_dev.sh`), lalu jalankan `siapkan` dan `uji` dengan `GERBANG=nginx` di depannya; langkah lengkapnya di
`.claude/rules/tools.md` (bagian `e2e_salinan.sh`).

Cek yang dijalankan:

1. Muat awal: jumlah Workstation Type, Plant Floor, Workstation, Tabung LPG, Retest Tabung, Jejak sama di dua situs; `cocokkan` 35 hari memperbaiki 0.
2. Status Workstation, rename Workstation Type (dan balik), DO submit lalu cancel: salinan mengikuti.
3. Retest dihapus di cloud: hilang dari tabel salinan, masuk Arsip Replikasi.
4. Alokasi diubah di salinan: sampai di cloud, `modified` cloud tidak berubah.
5. Gerbang dimatikan: tahap Gagal, jeda ±60 detik; gerbang nyala lagi: balik Normal.
6. Akun pemilik BPT di salinan dan akun Pertamina di cloud: ditolak login.
7. BPT Live di salinan sebagai Admin Pertamina: badge "Data per" muncul, tombol Asisten tidak ada.
8. Jalur mesin: skrip menyetel `bpt_mesin` dan `bpt_mesin_gerbang` sendiri (rahasia gerbang dikirim lewat `--gerbang-file`),
   50 retest baru dari mesin tiruan, lalu 1 baru + 10 kirim ulang (`sudah`), salinan memegang 51. Di akhir, config itu dicabut lagi.
9. Akun di cloud: owner SMD login pertama (sandi sementara, kunci QR, OTP), ganti sandi, buka `/desk/pengguna-bengkel`; owner bikin operator, operator login dengan cara yang sama dan hanya melihat SMD; `simpan_user` ke BPT MBD ditolak (403); sandi saja tanpa OTP tidak bikin sesi.
10. Bengkel Baru: developer cloud mendaftarkan bengkel di `/desk/bengkel` (pemilik, mesin), mesin kirim 1 retest, salinan ikut; Nonaktifkan mematikan akun dan mesin, BPT Live salinan menampilkan badge "Nonaktif".
12. SPK: Administrator di salinan menyimpan Surat Perintah Kerja SMD dengan PDF privat; setelah `putaran` cloud punya SPK yang sama (nama dan `sidik`) dengan satu File privat; owner SMD tiruan login (sandi + OTP) dan mengunduh PDF-nya (200, isi sama), Guest ditolak (403/404).

**Hasil yang benar:** baris terakhir `E2E LULUS: checks 1-12 passed`, exit code 0.
Kalau gagal di cek N, ada baris `GAGAL: ...`. Ulang dari cek itu: `MULAI=N $REPO/tools/e2e_salinan.sh uji $E`.

Opsional, sekitar 5 menit, buat nyisir seluruh Desk di salinan sebagai Pertamina, Pertamina MOR, Administrator, lalu di cloud sebagai owner SMD dan operator yang dia buat:

```bash
$REPO/tools/e2e_salinan.sh crawl $E
```
**Hasil yang benar:** baris `CRAWL LULUS`.

### 1.2 Tes `_check` di `bpt.localhost`

Semua dari `$BENCH`. Satu perintah per tes: `bench --site bpt.localhost execute bpt.<modul>._check`.
**Hasil yang benar** untuk semuanya: selesai tanpa `Traceback` dan tanpa `AssertionError`. Banyak tes mencetak `ok`
di akhir (sudah dicoba untuk `bpt.replikasi._check` dan `skema._check`, dan `python3.14 -m bpt.rbs` mencetak
`RBS rules ok`), tapi yang menentukan adalah tidak ada error. Yang gagal biasanya mencantumkan cara memperbaiki
(misalnya "run bpt.setup.seed_demo first").

Yang commit data sementara (buat user/mesin tiruan lalu hapus sendiri), butuh `bpt.localhost` mode tunggal dan
Log Replikasi kosong: `log`, `sumber`, `auth`, `akun`, `akun_pemilik`, `mesin`. Jangan dijalankan di cloud atau onprem.

```bash
cd $BENCH
for m in peran asisten pengiriman blokir cetak utils; do bench --site bpt.localhost execute bpt.$m._check; done
bench --site bpt.localhost execute bpt.setup._check_seed
bench --site bpt.localhost execute bpt.replikasi._check
bench --site bpt.localhost execute bpt.replikasi.skema._check
bench --site bpt.localhost execute bpt.replikasi.simpan._check
bench --site bpt.localhost execute bpt.replikasi.periksa._check
bench --site bpt.localhost execute bpt.replikasi.arsip._check
bench --site bpt.localhost execute bpt.replikasi.cocok._check
bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan
bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan
bench --site bpt.localhost execute bpt.replikasi.salinan._check_putaran
bench --site bpt.localhost execute bpt.replikasi.salinan._check_alokasi
bench --site bpt.localhost execute bpt.replikasi.salinan._check_spk
bench --site bpt.localhost execute bpt.spk._check
bench --site bpt.localhost execute bpt.alokasi._check_mode
bench --site bpt.localhost execute bpt.replikasi.kunci._check
bench --site bpt.localhost execute bpt.replikasi.log._check
bench --site bpt.localhost execute bpt.replikasi.auth._check
bench --site bpt.localhost execute bpt.replikasi.sumber._check
bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang
bench --site bpt.localhost execute bpt.replikasi.akun._check
bench --site bpt.localhost execute bpt.replikasi.akun._check_admin
bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check
bench --site bpt.localhost execute bpt.mesin._check
bench --site bpt.localhost execute bpt.mesin._check_kirim
cd $REPO && python3.14 -m bpt.rbs
```

Catatan: `asisten._check` dan `cetak._check` gagal kalau Pango belum ada (`brew install pango`); itu bukan bug kode kita.
Yang butuh data contoh: jalankan dulu `bench --site bpt.localhost execute bpt.setup.seed_demo` kalau ada pesan minta itu.

---

## 2. Mode dan pagar (cloud vs salinan vs tunggal)

**A1. Mode tiap situs benar**
- Langkah: `cd $BENCH`, lalu untuk tiap situs `bench --site <situs> execute frappe.conf.get --args "['bpt_mode', 'UNSET']"` (situs: `cloud.localhost`, `onprem.localhost`, `bpt.localhost`).
- Hasil yang benar: cloud `sumber`, onprem `salinan`, bpt `UNSET` atau `tunggal`.
- Kalau salah: catat situs dan nilainya. Jangan lanjut.

**A2. Salinan tidak punya Asisten dan layar stok/DO**
- Langkah: buka `http://onprem.localhost:8001`, login Administrator. Lihat tombol melayang Asisten di pojok dan ikon di Desktop. Buka sidebar BPT. Lalu buka `/desk/delivery-note`, `/desk/stock-entry` dan `/desk/query-report/Stock Ledger`.
- Hasil yang benar: tidak ada tombol Asisten. Desktop tanpa ikon Persediaan, dan ikon Pengguna cuma satu. Sidebar BPT tanpa bagian Persediaan dan Pengiriman. Tiga URL itu ditolak dengan pesan biasa (mis. "Mohon Maaf! Saya tidak bisa menemukan apa yang Anda cari."), bukan dialog error merah.
- Kalau salah: foto layarnya, catat URL.

**A3. Layar Pengguna hanya ada di salinan**
- Langkah: buka `/desk/pengguna-pertamina` di onprem (Administrator), lalu di cloud, lalu di bpt.localhost.
- Hasil yang benar: di cloud dan bpt.localhost halamannya ditolak / tidak ada ikon "Pengguna". Di onprem, ikon Pengguna ditentukan peran **Admin Pertamina**. Administrator memegang semua peran di Frappe, jadi ikonnya juga kelihatan dan halamannya terbuka (kodenya memang mengizinkan Administrator, "milik bench"); jangan dipakai harian. Pemakaian sebenarnya ada di bagian 5.
- Kalau salah: catat situs dan apa yang tampil.

**A4. Cloud tidak punya layar "baca saja" dan masih bisa diedit**
- Langkah: di cloud sebagai Administrator, buka satu Workstation (`/desk/workstation`), ubah Deskripsi, Simpan. Lalu kembalikan. (Deskripsi Workstation memang tidak direplikasi, jadi ini tidak ikut ke salinan; itu bukan masalah.)
- Hasil yang benar: tersimpan normal tanpa error.
- Kalau salah: catat pesan error.

**A5. Tunggal tidak berubah**
- Langkah: buka `http://bpt.localhost:8001`, login Administrator (atau demo user, lihat bagian 9). Buka BPT Live, ubah satu Workstation.
- Hasil yang benar: tidak ada badge "Data per", Asisten ada (untuk peran Max), edit tersimpan.
- Kalau salah: catat apa yang beda dari dulu.

---

## 3. Tarik data cloud ke salinan

Syarat: gerbang nyala (0.1). Sebelum mulai, jalankan satu `putaran` supaya salinan sudah sinkron.

**B1. Muat awal sama**
- Langkah: hitung di dua situs: `bench --site <situs> execute frappe.db.count --args "['Retest Tabung']"` (ganti juga `'Tabung LPG'`, `'Workstation'`, `'Plant Floor'`).
- Hasil yang benar: angka di cloud dan onprem sama untuk tiap DocType.
- Kalau salah: catat dua angkanya. (Kalau beda kecil, lihat dulu B2: bisa jadi belum ditarik.)

**B2. Ubah status Workstation di cloud**
- Langkah: di `http://cloud.localhost:8001/desk/workstation`, buka satu Workstation yang punya Plant Floor (catat namanya), ubah Status ke **Pemeliharaan** (atau **Produksi** kalau sudah Pemeliharaan), Simpan. Jalankan `putaran`. Buka Workstation yang sama di onprem.
- Hasil yang benar: status di onprem sama dengan cloud. `putaran` tidak error.
- Kalau salah: catat nama Workstation, status di kedua sisi, dan isi `/desk/status-replikasi` onprem (Tahap, Alasan).

**B3. Ubah status terlihat di BPT Live salinan**
- Langkah: di onprem buka `/desk/bpt-live` (sebagai Administrator), buka BPT-nya, cari stasiun tadi. Ubah status lagi di cloud, `putaran`, muat ulang halaman.
- Hasil yang benar: stasiun yang sama berubah (mati/jalan) di twin onprem.
- Kalau salah: catat apa yang tampil.

**B4. Pengiriman (DO) mengikuti** (opsional, ada di cek 2 otomatis; lewati kalau waktu mepet)
- Langkah: di cloud buat Delivery Note untuk SMD (item `TBG-3KG`, pilih tabung Siap Kirim di tabel Tabung Dikirim), Submit. `putaran`. Cek tabung itu di onprem (`/desk/tabung-lpg`). Lalu Cancel DO di cloud, `putaran`.
- Hasil yang benar: setelah submit, status tabung di onprem **Beredar**. Setelah cancel, **Siap Kirim** lagi.
- Kalau salah: catat nama DO dan tabung. (Butuh stok hari itu sudah ditutup untuk SMD; `siapkan` melakukannya.)

**B5. Hapus retest di cloud masuk arsip di salinan**
- Langkah: ambil satu nama retest: `bench --site cloud.localhost execute frappe.get_all --kwargs "{'doctype': 'Retest Tabung', 'limit': 1, 'order_by': 'creation desc', 'pluck': 'name'}"`. Hapus di UI cloud (`/desk/retest-tabung/<nama>`, menu Hapus). `putaran`. Cek di onprem: `/desk/retest-tabung/<nama>` dan `/desk/arsip-replikasi`.
- Hasil yang benar: retest hilang dari onprem, ada baris di Arsip Replikasi (kolom DocType = Retest Tabung, Status = **Diarsip**). Jumlah Retest Tabung onprem turun 1.
- Kalau salah: catat nama retest, apakah masih ada di onprem, isi `/desk/status-replikasi`.

**B6. Rename Workstation Type ikut**
- Langkah: di cloud rename satu Workstation Type (mis. `Manual` jadi `Manual TES`) lewat menu judul > Rename. `putaran`. Cek `/desk/workstation-type` onprem. Lalu rename balik di cloud dan `putaran` lagi.
- Hasil yang benar: nama baru muncul di onprem, Workstation yang memakainya ikut. Setelah balik, kembali ke nama asli.
- Kalau salah: catat nama sebelum/sesudah.

**B7. Gabung (merge) Workstation di cloud ditolak**
- Kenapa: salinan tidak bisa mengikuti "gabung", jadi cloud menolaknya (`log.tolak_gabung`). Kalau lolos, salinan akan macet selamanya.
- Langkah: `cd $BENCH && bench --site cloud.localhost console`, lalu:
  ```python
  a, b = frappe.get_all("Workstation", pluck="name", limit=2)
  print(a, b)
  frappe.rename_doc("Workstation", a, b, merge=True)
  ```
  Lalu cek juga lewat Desk: di cloud buka satu Workstation, menu judul > Rename, isi nama Workstation lain yang sudah ada,
  centang kotak gabung ("Merge with existing"), kirim.
- Hasil yang benar: dua-duanya error **"Menggabungkan data tidak diizinkan: salinan on-prem tidak bisa mengikutinya. Ganti nama saja."**
  Kedua Workstation masih ada (`frappe.db.exists("Workstation", a)` dan `b` keduanya benar). Lalu `putaran`: tetap `ok`, tahap Normal.
  Rename biasa tanpa centang (B6) tetap jalan.
- Kalau salah (jadi tergabung): bug serius, catat nama dua Workstation itu. Jangan jalankan `putaran`.

---

## 4. Salinan baca-saja

Login `http://onprem.localhost:8001` sebagai Administrator.

**C1. Form terkunci**
- Langkah: buka satu Workstation, satu Retest Tabung, satu Plant Floor.
- Hasil yang benar: form tidak bisa diedit (tidak ada tombol Simpan / kolom terkunci). Tidak ada dialog error.
- Kalau salah: foto layar, catat doctype.

**C2. Daftar tidak bisa buat/hapus**
- Langkah: buka `/desk/workstation`, coba "Tambah Workstation" atau pilih baris lalu Hapus.
- Hasil yang benar: tombol tidak ada, atau ditolak dengan pesan biasa. Tidak ada dialog error / traceback.
- Kalau salah: catat apa yang tampil.

**C3. Tulis lewat bench ditolak**
- Langkah: `bench --site onprem.localhost execute frappe.client.set_value --kwargs "{'doctype': 'Workstation', 'name': '<nama Workstation>', 'fieldname': 'description', 'value': 'tes'}"`
- Hasil yang benar: gagal dengan `PermissionError` yang berbunyi **"Data ini salinan dari cloud dan tidak bisa diubah di sini."** (teks dari `kunci.TOLAK`). Nilai tidak berubah.
  (Deskripsi Workstation memang tidak direplikasi, tapi pagar menolak semua tulis ke Workstation di salinan, apa pun kolomnya.)
- Kalau salah (tersimpan): ini bug serius, catat persis perintahnya.

**C4. Lampiran file di baris yang direplikasi ditolak**
- Langkah: di onprem buka satu Retest Tabung, coba Attach file lewat sidebar (ikon klip).
- Hasil yang benar: tidak bisa (tombol tidak ada, atau ditolak sopan).
- Kalau salah: catat.

**C5. Pendaftaran akun mandiri mati**
- Langkah: buka `http://onprem.localhost:8001/login`, cari tautan "Sign Up" / "Daftar".
- Hasil yang benar: tidak ada form pendaftaran.
- Kalau salah: foto layar.

---

## 5. Akun di salinan: Admin Pertamina dan 2FA

Ganti `ABEL_ADMIN` di bawah dengan email tes, mis. `abel.admin@contoh.test`.

**D1. Bikin akun Admin Pertamina lewat bench**
- Langkah: `cd $BENCH && bench --site onprem.localhost execute bpt.replikasi.akun.buat_admin --args '["abel.admin@contoh.test"]'`
- Hasil yang benar: tercetak sandi sementara (16 karakter). Catat di tempat aman, jangan ditempel ke repo. Kalau akun sudah ada: "Akun sudah ada." (pakai email lain).
- Kalau salah: catat pesan error.

**D2. Daftarin OTP**
- Langkah: jendela private, login dengan email tadi + sandi sementara (0.2).
- Hasil yang benar: layar Verification nampilin QR dan kunci; setelah discan, aplikasi OTP menampilkan kode 6 digit yang berganti tiap 30 detik.
- Kalau salah: catat langkah yang macet.

**D3. Login pertama: sandi sementara + OTP + wajib ganti**
- Langkah: lanjutan D2: ketik kode OTP dari aplikasi.
- Hasil yang benar: masuk, lalu muncul dialog **Ganti Sandi** (tidak bisa ditutup), kolom: Sandi sementara, sandi baru, ulangi. Ada tombol **Keluar**.
- Kalau salah: foto layar. Kalau tidak diminta OTP sama sekali: catat, itu celah.

**D4. Salah sandi lama tidak mengeluarkan sesi**
- Langkah: di dialog itu isi sandi sementara yang SALAH, sandi baru yang kuat, kirim.
- Hasil yang benar: pesan **"Sandi sementara salah."**, dialog tetap ada, kamu tidak ke-logout.
- Kalau salah: catat pesan yang tampil.

**D5. Ganti sandi berhasil**
- Langkah: isi benar. Sandi baru minimal 10 karakter, beda dari lama, cukup kuat (skor 2 ke atas).
- Hasil yang benar: halaman reload, masuk ke Desk. Dialog tidak muncul lagi.
- Kalau salah: catat pesan (terlalu lemah / dll).

**D6. Layar Pengguna terbuka**
- Langkah: sebagai admin tadi, buka ikon **Pengguna** (atau `/desk/pengguna-pertamina`).
- Hasil yang benar: ada tabel akun (peran, MOR, Aktif/Nonaktif, login terakhir) dan tombol **Tambah Pengguna**. Akun admin tadi ada di daftar.
- Kalau salah: foto layar.

**D7. Tambah akun Pertamina dan Pertamina MOR**
- Langkah: **Tambah Pengguna**. Pertama: email `tes.pertamina@contoh.test`, nama bebas, Peran **Pertamina**, Simpan. Kedua: `tes.mor3@contoh.test`, Peran **Pertamina MOR**, MOR **MOR 3**, Simpan.
- Hasil yang benar: akun masuk daftar dan dialog **Sandi Sementara** langsung muncul (akun aktif), jadi nggak perlu klik Sandi sementara lagi. Akun nonaktif: cuma alert "Akun dibuat (nonaktif)". Untuk Pertamina MOR, MOR wajib diisi (kosong ditolak).
- Kalau salah: catat pesan.

**D8. Sandi sementara untuk akun baru**
- Langkah: buat sandi baru untuk akun yang sudah ada: di baris akun tes, klik **Sandi sementara**, konfirmasi.
- Hasil yang benar: dialog **Sandi Sementara** menampilkan sandi sekali ("hanya tampil sekali, berlaku 24 jam, wajib diganti"). Tombol "Salin dan tutup". Klik lagi tombol itu: sandi LAIN (yang lama mati).
- Kalau salah: catat.

**D9. Login akun Pertamina MOR + batas lihat**
- Langkah: login `tes.mor3@contoh.test` di jendela private lain, scan QR-nya (0.2), ganti sandi, buka BPT Live / Laporan / Alokasi.
- Hasil yang benar: hanya melihat BPT di MOR 3 (SMD). Tidak ada ikon Pengguna. Tidak ada layar stok/DO.
- Kalau salah: catat BPT lain yang kelihatan.

**D10. Reset 2FA**
- Langkah: sebagai admin, di baris `tes.mor3@contoh.test` klik **Reset 2FA**, konfirmasi.
- Hasil yang benar: alert "2FA direset." Sesi akun itu berakhir. Reset 2FA tidak mengirim email apa pun (kodenya: hapus tanda daftar OTP, hapus kunci OTP, tutup semua sesi, lupakan login OTP yang setengah jalan). Akun itu jadi "belum daftar OTP".
- Lanjutan: login lagi sebagai akun itu. Layar Verification nampilin QR **baru** (kunci beda dari yang lama). Kode dari entri lama di aplikasi harus ditolak, kode dari QR baru harus diterima.
- Kalau salah: catat perilakunya.

**D11. Admin tidak bisa mengelola yang bukan wewenangnya**
- Langkah: di layar Pengguna, cari apakah `Administrator` atau akun System Manager muncul. Coba nonaktifkan akun admin sendiri.
- Hasil yang benar: Administrator dan System Manager tidak ada di daftar. Nonaktifkan diri sendiri ditolak.
- Kalau salah: catat.

**D12. Akun pemilik/operator BPT ditolak di salinan**
- Langkah: `cd $BENCH && bench --site onprem.localhost console`, lalu:
  ```python
  u = frappe.get_doc({"doctype": "User", "email": "tes.owner@sumedang.test", "first_name": "Tes",
                      "send_welcome_email": 0, "roles": [{"role": "Pemilik BPT"}]})
  u.insert()
  ```
- Hasil yang benar: `u.insert()` error (peran tidak diizinkan di mode ini). Tidak ada user terbentuk: `frappe.db.exists("User", "tes.owner@sumedang.test")` hasilnya `None`.
- Kalau salah (user terbentuk): hapus (`frappe.delete_doc("User", "tes.owner@sumedang.test", force=1)`; `frappe.db.commit()`), lalu catat.

**D13. Akun Pertamina ditolak di cloud**
- Langkah: sama seperti D12 tapi di `cloud.localhost`, peran `Pertamina`, email `tes.pertamina@contoh.test`.
- Hasil yang benar: error saat insert; tidak ada user.
- Kalau salah: bersihkan seperti D12 dan catat.

---

## 6. Alokasi

Alokasi = jatah tabung per hari per BPT. Salinan yang pegang angkanya; cloud hanya membaca.

**E1. Edit di salinan**
- Langkah: onprem, Administrator, buka `/desk/alokasi-tabung` (tampilan Report). Cari baris BPT **SMD**. Ubah **Alokasi (tabung/hari)** di tempat (mis. tambah 7), catat angka lama dan baru.
- Hasil yang benar: tersimpan tanpa error. Angka di atas 100000 ditolak.
- Kalau salah: catat pesan.

**E2. Terkirim ke cloud**
- Langkah: `putaran` (alokasi didorong di akhir putaran). Lihat `/desk/alokasi-tabung` di cloud untuk baris SMD.
- Hasil yang benar: angka di cloud sama dengan yang baru. Status Replikasi onprem `alokasi_terkirim` terisi.
- Kalau salah: catat angka dua sisi dan Alasan di `/desk/status-replikasi` (mis. `alokasi-gagal`, `alokasi-tidak-ada`).

**E3. Cloud baca-saja untuk angka**
- Langkah: di cloud buka baris SMD, coba ubah Alokasi atau Annealing. Coba juga ubah lewat Report grid.
- Hasil yang benar: kolom terkunci / tidak bisa diedit. Kalau dipaksa lewat bench (`frappe.client.set_value` ke `Alokasi Tabung` `alokasi_harian`) ditolak.
- Kalau salah (angka berubah di cloud): bug, catat.

**E4. Baris BPT terdaftar tetap di salinan**
- Langkah: di onprem edit satu baris BPT yang tidak punya Plant Floor (BPT dari daftar Pertamina, kolom MOR terisi tapi bukan SMD). `putaran`.
- Hasil yang benar: angka tetap di onprem, tidak ada baris itu di cloud yang berubah. `putaran` tidak error.
- Kalau salah: catat.

**Surat Perintah Kerja (SPK).** PDF SPK per BPT, diunggah Pertamina di salinan, ikut terkirim ke cloud bersama PDF-nya
supaya owner bisa mengunduh. E7 butuh owner dan operator SMD di cloud dari bagian 11 (J1, J4): kerjakan setelah bagian 11.

**E5. Unggah SPK di salinan**
- Langkah: onprem, login sebagai Admin Pertamina (bagian 5, punya peran Pertamina). Sidebar Alokasi, **Surat Perintah Kerja**, baru: BPT = baris SMD, Nomor SPK, Tanggal SPK, Berlaku dari/sampai, lalu **Dokumen SPK (PDF)** lewat tombol Attach, simpan.
- Hasil yang benar: tersimpan (nama `SPK-2026-…`), MOR terisi sendiri, dokumen tidak bisa diganti setelah disimpan. File bukan PDF ditolak "Dokumen SPK harus PDF, paling besar 10 MB."
- Kalau salah: catat pesan.

**E6. Terkirim ke cloud**
- Langkah: `putaran`. Di cloud sebagai Administrator buka `/desk/surat-perintah-kerja`.
- Hasil yang benar: SPK dengan nama yang sama ada di cloud, PDF-nya bisa dibuka. Status Replikasi onprem `spk_terkirim` terisi, Alasan bukan `spk-gagal`. Di cloud, menyimpan SPK baru atau mengubah SPK ditolak "SPK diunggah Pertamina di salinan on-prem; di cloud hanya bisa dibaca."
- Kalau salah: catat Alasan di `/desk/status-replikasi` dan baris `dorong_spk` di log replikasi onprem.

**E7. Owner mengunduh di cloud, operator tidak**
- Langkah: jendela private, login `tes.owner@sumedang.test` (J1) di cloud, buka Surat Perintah Kerja, buka SPK SMD, klik dokumennya. Lalu login `tes.operator@sumedang.test` (J4), coba buka alamat PDF yang sama langsung.
- Hasil yang benar: owner melihat SPK SMD saja (read only) dan PDF terunduh. Operator tidak punya menu SPK, alamat PDF dijawab 403.
- Kalau salah (operator bisa unduh, atau owner melihat SPK BPT lain): bug, catat.

---

## 7. Badge "Data per" dan Asisten di salinan

**F1. Badge muncul**
- Langkah: onprem, `/desk/bpt-live`. Lihat pojok kanan bawah. Jalankan `putaran` lalu tunggu ≤ 60 detik (badge dicek tiap 60 detik).
- Hasil yang benar: tulisan **Data per HH:MM** (jam terakhir halaman terapan). Sebelum pernah tarik: "Data belum tersedia".
- Kalau salah: foto layar.

**F2. Badge memperingatkan kalau data basi**
- Langkah: jangan jalankan `putaran` selama lebih dari 10 menit, biarkan halaman BPT Live terbuka.
- Hasil yang benar: berubah jadi **Data tertunda · Data per HH:MM** (gaya peringatan).
- Kalau salah: catat apa yang tampil.

**F3. Tidak ada Asisten dan badge di cloud/tunggal**
- Langkah: buka BPT Live di cloud dan di bpt.localhost.
- Hasil yang benar: tanpa badge "Data per". Tombol Asisten: tidak ada di onprem; ada di bpt.localhost untuk peran Max.
- Kalau salah: catat situs.

---

## 8. Rekonsiliasi dan rem (tingkat bench)

Rekonsiliasi = salinan membandingkan isinya dengan cloud dan memperbaiki selisih. Rem = salinan berhenti sendiri kalau
datangnya mencurigakan (hapus banyak sekali, cloud seperti dipulihkan dari backup lama).

**G1. Rekonsiliasi bersih**
- Langkah: `bench --site onprem.localhost console` lalu:
  ```python
  from frappe.utils import add_days, getdate, nowdate
  from bpt.replikasi import cocok, salinan
  h = cocok.cocokkan(salinan.Klien(), getdate(add_days(nowdate(), -34)), getdate(nowdate()))
  print({k: v for k, v in h.items() if k != "lebih"}, h["lebih"][:5])
  ```
  (gerbang harus nyala dan `putaran` sudah dijalankan.)
- Hasil yang benar: `hasil` = `ok`, `selesai` True, `diperbaiki` 0, `ditolak` kosong, `lebih` kosong.
- Kalau salah: catat seluruh hasil. Kalau `diperbaiki` > 0 tanpa alasan jelas, itu penting.

**G2. Rekonsiliasi memperbaiki ubahan liar**
- Langkah: di console onprem, buat selisih lewat SQL (ini cara yang tidak dicatat log). Pakai kolom yang direplikasi, yaitu `status` (kolom `description` Workstation TIDAK direplikasi, jangan dipakai):
  ```python
  nama = "<nama Workstation>"
  print(frappe.db.get_value("Workstation", nama, "status"))   # catat statusnya
  frappe.db.sql("update `tabWorkstation` set status='Off' where name=%s", nama)   # kalau statusnya memang Off, pakai 'Problem'
  frappe.db.commit()
  ```
  lalu ulangi G1.
- Hasil yang benar: `diperbaiki` ≥ 1, dan `status` Workstation itu kembali ke isi cloud (cek lagi dengan `frappe.db.get_value`).
- Kalau salah: catat seluruh hasil.

**G3. Rem kursor: cloud "lebih lama" dari salinan**
Kursor = nomor terakhir log cloud yang sudah diterapkan salinan. Kalau kursor salinan lebih besar dari nomor terakhir cloud,
cloud dianggap dipulihkan dari backup lama dan salinan berhenti. Kursor tidak boleh diubah lewat form Status Replikasi
(ditolak); satu-satunya jalan adalah `setel_kursor` lewat bench.
- Catat dulu kursor asli dan tandanya (ini yang dipulihkan nanti), di salinan:
  ```bash
  cd $BENCH
  bench --site onprem.localhost execute frappe.db.get_single_value --args "['Status Replikasi', 'kursor']"
  bench --site onprem.localhost execute frappe.db.get_single_value --args "['Status Replikasi', 'tanda_kursor']"
  ```
  Tulis angka dan tandanya (bentuk `<nama>:<tanggal jam.mikrodetik>`).
- Langkah: pasang kursor jauh di depan. Tanda palsu boleh asal bentuknya benar (kursor > 0 wajib bertanda):
  ```bash
  bench --site onprem.localhost execute bpt.replikasi.salinan.setel_kursor --kwargs "{'kursor': <kursor asli + 1000000>, 'tanda': '999999999:2026-01-01 00:00:00.000000'}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
  ```
- Hasil yang benar: `putaran` mencetak `ditolak`. Status Replikasi: tahap **Berhenti**, alasan `kursor-di-depan`. Tidak ada data ditulis.
  Putaran berikutnya mencetak `berhenti`.
- Cek tambahan (setujui hanya untuk rem arsip): saat masih Berhenti begini, jalankan
  `bench --site onprem.localhost execute bpt.replikasi.arsip.setujui --kwargs "{'doctype': 'Workstation', 'jumlah': 5}"`.
  Harus ditolak dengan pesan "Salinan tidak ditahan rem arsip Workstation (alasan: kursor-di-depan). Perbaiki penyebabnya, lalu salinan.lanjutkan.", dan stop-nya tetap ada.
- Pulihkan (jangan dilewatkan): ambil tanda kursor asli dari cloud, lalu setel ulang di salinan.
  ```bash
  bench --site cloud.localhost execute bpt.replikasi.log.tanda_kursor --kwargs "{'urutan': <kursor asli>}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.setel_kursor --kwargs "{'kursor': <kursor asli>, 'tanda': '<tanda yang dicetak cloud>'}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
  ```
  `tanda_kursor` di cloud mencetak `{'kursor': ..., 'tanda': ...}`; pakai nilainya persis. `setel_kursor` sudah menghapus stop dan jeda sendiri, jadi `lanjutkan` tidak perlu. `putaran` harus kembali `ok`.
- Kalau salah: catat tahap dan alasan. Kalau lupa kursor asli: jangan tebak. Kabari Claude (atau pakai `tanda_kursor` tanpa argumen di cloud untuk kursor terbaru; salinan lalu menarik ulang dari sana, dan `cocokkan` G1 akan menunjukkan selisihnya).

**G4. Rem arsip: hapus banyak sekaligus ditahan, lalu disetujui**
Rem arsip berlaku per DocType, dan **kumulatif per hari** (semua halaman hari itu dijumlah, jadi hapus sedikit-sedikit tidak bisa
mengosongkan tabel). Sampai `BATAS_LANTAI` = 2 baris sehari selalu lolos. Di atas itu, berhenti kalau lebih dari 5% isi lokal DocType itu
(atau lebih dari 100 baris dalam satu halaman). Patokan 5% itu jumlah baris pada halaman pertama hari itu (atau jumlah sekarang
kalau lebih kecil), jadi baris yang ditambah belakangan di hari yang sama tidak menaikkan patokannya. Workstation Type isinya cuma sedikit, jadi cocok dipakai.
- Siapkan di cloud (3 Workstation Type tiruan), lalu tarik supaya salinan punya:
  ```bash
  cd $BENCH && bench --site cloud.localhost console
  ```
  ```python
  for i in (1, 2, 3):
      frappe.get_doc({"doctype": "Workstation Type", "workstation_type": f"Tes Rem {i}"}).insert()
  frappe.db.commit()
  ```
  `bench --site onprem.localhost execute bpt.replikasi.salinan.putaran` (harus `ok`; di `/desk/workstation-type` onprem muncul 3 tipe itu).
  Penting: tarik dulu SEBELUM menghapus. Rekaman yang dibuat lalu dihapus di antara dua tarikan tidak diarsipkan, jadi tidak memicu rem.
- Langkah: hapus ketiganya di cloud (console cloud):
  ```python
  for i in (1, 2, 3):
      frappe.delete_doc("Workstation Type", f"Tes Rem {i}")
  frappe.db.commit()
  ```
  lalu `putaran` di salinan.
- Hasil yang benar: `ditolak`. Status Replikasi: tahap **Berhenti**, alasan `batas-arsip:Workstation Type`. Tiga tipe itu MASIH ada di salinan, Arsip Replikasi tidak bertambah. Putaran berikutnya `berhenti`.
- Setujui (hanya lewat bench, hanya halaman yang tertahan itu, satu kali pakai):
  ```bash
  bench --site onprem.localhost execute bpt.replikasi.arsip.setujui --kwargs "{'doctype': 'Workstation Type', 'jumlah': 3}"
  bench --site onprem.localhost execute bpt.replikasi.salinan.putaran
  ```
  `setujui` mencetak `{'kursor': ..., 'sidik': ..., 'doctype': {'Workstation Type': 3}}` dan menghapus stop-nya sendiri. `putaran` berikutnya `ok`.
- Hasil yang benar sesudah itu: tiga tipe hilang dari salinan, ada 3 baris Arsip Replikasi (DocType = Workstation Type, Status = Diarsip). Setujui kedua kali tanpa ada stop ditolak ("Salinan tidak ditahan rem arsip ...").
- Kalau salah: catat tahap, alasan, dan jumlah tipe yang tersisa di dua sisi. Baris Arsip tinggal di salinan, tidak apa-apa.

**G5. Rem arsip kumulatif per hari**
- Langkah: ulangi persiapan G4 (3 tipe baru, nama `Tes Rem 4`, `5`, `6`, buat, commit, `putaran`). Lalu hapus dua dulu di cloud (console, commit) dan `putaran`. Lalu hapus yang ketiga (commit) dan `putaran` lagi.
- Hasil yang benar: setelah dua hapus, `ok` (dua baris selalu lolos). Setelah yang ketiga, `ditolak` dengan alasan `batas-arsip:Workstation Type`, karena total hari itu jadi 3. Itu yang membedakan rem baru dari rem lama (yang menghitung per halaman).
- Pulihkan: `setujui` dengan `'jumlah': 1`, lalu `putaran` (`ok`).
- Kalau lolos tanpa tertahan: bug (rem tidak kumulatif). Catat.
- Catatan: kalau G4 dan G5 dijalankan di hari yang sama dengan tes lain yang menghapus Workstation Type, hitungan hari itu sudah terpakai (G4 yang sudah disetujui juga ikut dihitung, jadi paling bersih jalankan G5 di hari lain atau
langsung setelah tengah malam). Patokan hari itu juga sudah terkunci di jumlah tipe pada halaman pertama hari itu. Rem ini juga sudah dicek otomatis oleh `arsip._check` dan `salinan._check_putaran` (bagian 1.2).

**G6. Gerbang mati lalu hidup**
- Langkah: matikan gerbang (Ctrl-C di tab-nya), `putaran`. Cek `/desk/status-replikasi`. Nyalakan lagi, tunggu jeda (±60 detik), `putaran`.
- Hasil yang benar: tahap **Gagal**, jeda ±60 detik (dengan variasi ±20%); sesudah gerbang nyala dan jeda lewat: **Normal**.
- Kalau salah: catat. (Ini juga cek 5 otomatis.)

---

## 9. Jalur mesin

Mesin BPT mengirim hasil retest ke cloud. Dites di **cloud**, lalu dilihat di salinan. Jangan dites di salinan
(salinan menolak akun mesin).

Siapkan dulu (di `$BENCH`):

```bash
# cari nama Plant Floor SMD
bench --site cloud.localhost execute frappe.get_all --kwargs "{'doctype': 'Plant Floor', 'fields': ['name', 'bpt_kode']}"
# CA perangkat (root offline + perantara) dan rahasia gerbang mesin (32+ karakter, file 0600, jangan dicetak).
# Wajib: tanpa bpt_mesin_gerbang cloud menolak semua kiriman mesin, dan tanpa bpt_ca_perangkat PC tidak bisa aktivasi.
tools/ca_perangkat.sh root $E/per
tools/ca_perangkat.sh turunan $E/per
( umask 077; openssl rand -hex 24 > $E/per/gerbang_mesin )
# mengisi bpt_ca_perangkat, bpt_mesin_gerbang dan bpt_mesin di site config cloud (nilai lama disimpan untuk _uji_bersihkan)
bench --site cloud.localhost execute bpt.perangkat._uji_siapkan --args "['$E/per']"
```

**H1. Bikin PC Mesin (akun mesin di cloud dibuat lewat aktivasi, bukan `buat_mesin`)**
- Langkah: `bench --site cloud.localhost execute bpt.perangkat._uji_tambah --args "['SMD', 'Mesin', '$E/kode']"` (ini sama dengan "Tambah PC" di halaman Bengkel; kodenya masuk ke file `$E/kode`). Lalu aktivasi PC tiruan: `python3.14 $REPO/tools/pc_tiruan.py aktivasi --jenis Mesin --kode-file $E/kode --dir $E/pc --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_mesin`
- Hasil yang benar: tercetak `aktif PL-xxxxx Mesin`; folder `$E/pc` berisi `token`, `sertifikat.pem`, dan lainnya, semuanya `-rw-------`. Jangan buka isi `token` di layar bersama.
- Kalau salah: catat pesan (`gagal 403 ...` artinya rahasia gerbang atau kode salah; `gagal 503` artinya `bpt_ca_perangkat` belum benar).

**H2. Kirim data**
- Langkah:
  ```bash
  python3.14 $REPO/tools/mesin_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost \
    --kunci $E/pc/token --gerbang-file $E/per/gerbang_mesin --sertifikat-file $E/pc/sertifikat.pem --n 20 --ulang 0.5
  ```
- Hasil yang benar: tercetak `baru 20` (run pertama, belum ada yang diulang), exit code 0 (`echo $?`).
- Kalau salah: catat teks `tolak` dan kodenya, atau kode HTTP.

**H3. Kirim ulang persis dijawab `sudah`**
- Langkah: jalankan perintah H2 lagi.
- Hasil yang benar: `baru 20, sudah 10` (setengah dari run sebelumnya dikirim ulang, tidak dobel). Jumlah Retest Tabung di cloud naik 20, bukan 30.
- Kalau salah: catat angka. Dobel = bug serius.

**H4. Rahasia gerbang wajib**
- Langkah: jalankan H2 TANPA `--gerbang-file`.
- Hasil yang benar: ditolak (kode HTTP 403, bukan 200), exit code 1, tidak ada retest baru. Pesan hanya "Ditolak. ID ..." tanpa alasan rinci.
- Kalau salah (diterima): bug serius, catat.

**H5. Batas harian**
- Langkah: turunkan batas: `bench --site cloud.localhost set-config bpt_mesin_batas_harian 30 --parse` (`--parse` membuatnya angka bulat 30; angka dalam bentuk teks seperti `"30"` juga diterima, tapi teks bukan angka ditolak semua panggilan). Kirim H2 sekali lagi (`--n 20 --ulang 0`) **Tunggu 1 menit dulu** setelah `set-config`: server web menyimpan site config di memori sampai 60 detik, jadi kiriman yang terlalu cepat masih memakai batas lama (berlaku untuk semua `set-config` di panduan ini).
- Hasil yang benar: sebagian retest `tolak` dengan kode `batas-harian` begitu total retest mesin hari itu melewati 30. Yang sudah masuk tidak hilang. Exit code 1.
- Pulihkan: bench ini tidak punya perintah `remove-config`. Cabut kuncinya dengan nilai teks `None` (tanpa `--parse`): `bench --site cloud.localhost set-config bpt_mesin_batas_harian None`. Cek: `bench --site cloud.localhost execute frappe.conf.get --args "['bpt_mesin_batas_harian', 'UNSET']"` mencetak `UNSET`.
- Kalau salah: catat.

**H6. Salinan menerima data mesin**
- Langkah: `putaran`. Hitung di dua situs: `bench --site <situs> execute frappe.db.count --args "['Retest Tabung', {'source': 'Mesin'}]"` (situs: `cloud.localhost`, `onprem.localhost`). Buka juga satu retest hasil mesin di onprem. (Catatan: kolom Sumber bawaannya `Mesin`, jadi retest contoh ikut terhitung; angkanya tetap harus sama di dua sisi.)
- Hasil yang benar: dua angka sama, selisih dengan sebelum H2 adalah 20 di dua sisi. Tiap retest punya Jejak Proses. (Kolom `id_mesin` tidak ada di salinan, itu memang disengaja.)
- Kalau salah: catat dua jumlahnya.

**H7. Rekonsiliasi hari ini bersih**
- Langkah: G1 lagi.
- Hasil yang benar: `diperbaiki` 0.
- Kalau salah: catat.

**H8. Dasbor Proses di salinan menghitung data mesin**
- Langkah: onprem, buka Laporan > **Dasbor Proses**, rentang hari ini.
- Hasil yang benar: jumlah retest hari ini sama dengan hitungan SQL di salinan: `bench --site onprem.localhost execute frappe.db.count --args "['Retest Tabung', {'tanggal': '<YYYY-MM-DD hari ini>'}]"` (bentuk argumen ini sudah dicoba dan jalan).
- Kalau salah: catat dua angkanya.

**Bersih-bersih setelah bagian 9** (WAJIB, supaya situs tidak ditinggal terbuka):

```bash
bench --site cloud.localhost execute bpt.perangkat._uji_bersihkan --args "['$E/per']"  # hapus PC tiruan dan akunnya, pulihkan site config lama
bench --site cloud.localhost set-config bpt_mesin_batas_harian None  # kalau H5 dijalankan (teks "None" = cabut kuncinya, tidak ada remove-config)
```

Lalu hapus folder `$E/per` dan `$E/pc` serta file `$E/kode` (kuncinya ada di dalamnya). Kalau `_uji_bersihkan` belum sempat jalan, pastikan `bpt_mesin` dan `bpt_mesin_gerbang` di cloud tidak tertinggal terisi.

Retest tiruan boleh tinggal. Jangan jalankan skrip "cleanup" di docstring `mesin_tiruan.py` di cloud atau onprem: itu SQL mentah,
hanya untuk situs tunggal, karena salinan akan tetap memegang baris yang dihapus.

---

## 10. Regresi peran di `bpt.localhost`

Memastikan tiap peran hanya melihat BPT miliknya. Situs tunggal, tidak ada hubungannya dengan replikasi, tapi kode
peran ikut berubah di branch ini.

Akun demo (dari CLAUDE.md), login di `http://bpt.localhost:8001/login` dengan username atau email:

| Akun | Email | Seharusnya melihat |
| --- | --- | --- |
| `pertamina` | `pertamina@contoh.test` | Semua BPT, tanpa stok/DO/stasiun |
| `mor3` | `mor3@contoh.test` | Hanya BPT di MOR 3 (SMD) |
| `pemilik.smd` | `pemilik@sumedang.test` | Semua BPT milik PT Sumedang Indah |
| `operator.smd` | `operator@sumedang.test` | Satu BPT: SMD |
| `pemilik.mbd` | `pemilik@mebidangro.test` | Hanya MBD (PT Mebidangro Gas) |
| `operator.mbd` | `operator@mebidangro.test` | Hanya MBD |

Password demo: yang dipasang dengan `bench --site bpt.localhost set-config bpt_demo_sandi <password>` (pilih sendiri,
jangan ditulis di repo). Kalau belum pernah di-set, set lalu `bench --site bpt.localhost migrate`: `setup._login_demo`
memasangnya ke tiap akun demo yang belum punya password. Akun yang sudah punya password lama tidak berubah; untuk itu
pakai `bench --site bpt.localhost set-password <email> <password>`.

Alternatif tanpa password: `tools/masuk.sh <email>`. Skrip itu menulis path bench `$HOME/Desktop/bpt-bench` langsung di
dalamnya (tidak membaca `BPT_BENCH`), dan itu bukan path bench Abel. Jangan edit file di repo; jalankan salinan lokal
di luar repo yang path-nya sudah diganti:

```bash
sed "s#\$HOME/Desktop/bpt-bench#$BENCH#" $REPO/tools/masuk.sh > $E/masuk.sh
bash $E/masuk.sh pertamina@contoh.test
```

(Sesi baru menggantikan sesi browser yang sedang login di `bpt.localhost`; pakai jendela private kalau perlu dua sesi.)
Pakai jendela private supaya tidak bertabrakan sesi.

**I1. Pertamina**
- Langkah: login `pertamina`. Buka BPT Live, Laporan, Alokasi. Coba `/desk/delivery-note` dan `/desk/workstation`.
- Hasil yang benar: peta Indonesia berisi 8 BPT sample. Laporan dan Alokasi terbuka. Stok, DO, dan layar stasiun tidak ada / ditolak.
- Kalau salah: catat apa yang tampil.

**I2. Pertamina MOR 3**
- Langkah: login `mor3`. BPT Live dan Alokasi.
- Hasil yang benar: hanya BPT MOR 3 (PT Sumedang Indah). Alokasi hanya baris MOR 3.
- Kalau salah: catat BPT atau baris lain yang kelihatan.

**I3. Pemilik SMD**
- Langkah: login `pemilik.smd`. BPT Live, Laporan (Dasbor Proses, Rekap Harian), Retest Tabung.
- Hasil yang benar: hanya data SMD. Tidak ada nama BPT/perusahaan lain di filter BPT atau di mana pun.
- Kalau salah: foto layar, catat nama yang bocor (serius).

**I4. Operator SMD**
- Langkah: login `operator.smd`. Sama seperti I3.
- Hasil yang benar: satu BPT (SMD). Tidak ada akses ke pengaturan stasiun yang cuma untuk Administrator.
- Kalau salah: catat.

**I5. Pemilik dan operator MBD**
- Langkah: login `pemilik.mbd` lalu `operator.mbd`. BPT Live dan Laporan.
- Hasil yang benar: hanya data MBD, tidak ada data SMD.
- Kalau salah: catat (bocor antar perusahaan: serius).

**I6. Tembak URL BPT lain**
- Langkah: sebagai `operator.smd`, buka langsung `/desk/retest-tabung` dan buka satu retest MBD kalau tahu namanya (cari di Administrator dulu).
- Hasil yang benar: retest MBD tidak muncul di daftar; buka langsung ditolak (tidak ada izin) tanpa dialog error aneh.
- Kalau salah: catat nama retest dan apa yang tampil.

**I7. Peran tidak menampung peran salinan/cloud di tunggal**
- Langkah: di bpt.localhost, buka layar User sebagai Administrator, lihat user demo `pertamina`.
- Hasil yang benar: tunggal tidak membatasi peran (aturan peran per mode hanya di cloud dan salinan). User tetap bisa login normal.
- Kalau salah: catat.

---

## 11. Akun di cloud: owner, operator, 2FA

Di cloud, semua akun yang login ke Desk wajib OTP (penerbit di aplikasi OTP: **PERTA PAS Cloud**), Administrator juga.
Owner bengkel mengurus operatornya sendiri di layar **Pengguna** (`/desk/pengguna-bengkel`). Demo `bpt.localhost` (tunggal)
tetap tanpa OTP. Pakai dua jendela private (owner dan operator) supaya sesi nggak bertabrakan. Sandi sementara tercetak
sekali, jangan ditempel ke repo.

**J1. Bikin owner SMD lewat bench**
- Langkah: `cd $BENCH && bench --site cloud.localhost console`, lalu:
  ```python
  from bpt import peran
  pf = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
  frappe.get_doc({"doctype": "User", "email": "tes.owner@sumedang.test", "first_name": "Tes Owner",
                  "send_welcome_email": 0, "user_type": "System User", "roles": [{"role": "Pemilik BPT"}]}).insert()
  peran.atur("tes.owner@sumedang.test", pf.company)
  frappe.db.commit()
  ```
  Keluar console, lalu: `bench --site cloud.localhost execute bpt.replikasi.akun.reset_otp --args '["tes.owner@sumedang.test"]'`
- Hasil yang benar: tercetak sandi sementara (16 karakter). BPT harus sudah ada sebelum owner: owner perusahaan tanpa BPT ditolak semuanya.
- Kalau salah: catat pesan error.

**J2. Login pertama owner: QR, OTP, wajib ganti sandi**
- Langkah: jendela private, `http://cloud.localhost:8001/login`, email + sandi sementara, scan QR (seperti 0.2), ketik kode.
- Hasil yang benar: masuk, muncul dialog **Ganti Sandi** yang tidak bisa ditutup. Setelah diganti, Desk terbuka; ikon **Pengguna** ada.
- Kalau salah: foto layar. Kalau OTP tidak diminta sama sekali: itu celah.

**J3. Sandi saja tidak cukup**
- Langkah: di jendela private baru, login owner dengan sandi baru, tapi jangan isi kode OTP; coba buka `/desk`.
- Hasil yang benar: tidak masuk Desk tanpa kode yang benar. Kode salah ditolak.
- Kalau salah: catat.

**J4. Owner membuat operator + sandi sementara**
- Langkah: buka Pengguna, **Tambah**: nama, email `tes.operator@sumedang.test`, pilih BPT SMD, simpan.
- Hasil yang benar: operator muncul di daftar dan sandi sementara langsung tampil sekali. Daftar BPT hanya milik perusahaan owner.
- Kalau salah: catat pesan.

**J5. Operator login dan hanya melihat BPT-nya**
- Langkah: jendela private lain, login operator (sandi sementara, scan QR, ganti sandi). Buka Retest Tabung.
- Hasil yang benar: hanya SMD. Tidak ada ikon Pengguna. Membuka `/desk/pengguna-bengkel` langsung: tidak bisa dipakai (semua method-nya menolak "Tidak diizinkan.").
- Kalau salah: catat BPT lain yang kelihatan.

**J6. Owner mengurus operator: sandi baru, reset 2FA, nonaktif**
- Langkah: di Pengguna klik **Sandi sementara**, lalu **Reset 2FA** pada operator, lalu nonaktifkan.
- Hasil yang benar: tiap aksi memberi sandi sementara sekali (reset 2FA juga). Sesi operator putus. Setelah reset, login operator menampilkan QR baru, kode lama ditolak. Nonaktif: tidak bisa login.
- Kalau salah: catat.

**J7. Owner mencoba BPT lain lewat console browser: ditolak**
- Langkah: sebagai owner, di console browser (F12), jalankan:
  ```js
  await frappe.call({method: "bpt.replikasi.akun_pemilik.simpan_user", type: "POST",
    args: {email: "tes.operator2@sumedang.test", nama: "Tes", plant_floor: "<nama Plant Floor MBD>"}})
  ```
  (nama Plant Floor MBD: `frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, "name")` di console bench cloud.)
- Hasil yang benar: 403 "Tidak diizinkan."; akun `tes.operator2@sumedang.test` tidak terbentuk. Hal yang sama untuk email Administrator, akun mesin, atau owner lain: ditolak dengan teks yang sama.
- Kalau salah (akun terbentuk): hapus lewat console bench dan catat.

**J8. Demo tunggal tetap tanpa OTP**
- Langkah: login akun demo di `http://bpt.localhost:8001/login` (kalau `bpt_demo_sandi` di-set); buka `/desk/pengguna-bengkel`.
- Hasil yang benar: login hanya dengan sandi (tanpa OTP); halaman Pengguna bengkel tidak ditemukan; tidak ada ikon Pengguna.
- Kalau salah: catat.

**J9. HP hilang: reset OTP dari bench**
- Langkah: `cd $BENCH && bench --site cloud.localhost execute bpt.replikasi.akun.reset_otp --args '["tes.owner@sumedang.test"]'` (Administrator: tanpa argumen, tercetak `uri` dan `kunci` buat dipindai).
- Hasil yang benar: tercetak sandi sementara baru; sesi owner putus; login berikutnya menampilkan QR baru.
- Kalau salah: catat.

**Bersih-bersih:** hapus `tes.owner@...` dan `tes.operator@...` lewat console bench cloud (`frappe.delete_doc("User", email, force=1)`; `frappe.db.commit()`).

---

## 12. Tabel hasil

Isi **Lulus / Gagal / Lewat** dan catatan. Kalau Gagal: tulis apa yang tampil, nama dokumen, dan jam (supaya mudah dicari di log).

| No | Tes | Lulus/Gagal | Catatan |
| --- | --- | --- | --- |
| 1.1 | `e2e_salinan.sh uji` (9 cek) | Lulus | 9/9, 2026-10-29 (cek 9: akun cloud) |
| 1.1b | `e2e_salinan.sh crawl` (opsional) | Lulus | 0 temuan; 2026-10-29 juga cloud sebagai owner dan operator |
| 1.2 | Semua `_check` di bpt.localhost + `python3.14 -m bpt.rbs` | Lulus | 26/26; cocok._check_salinan sekali gagal waktu DB baru nyala (cache dingin), ulang lulus |
| A1 | Mode tiap situs benar | Lulus |  |
| A2 | Salinan: tanpa Asisten dan layar stok/DO | Lulus | ikon Stock/Users dan link stok dibuang (74ff9cc) |
| A3 | Layar Pengguna hanya di salinan | Lulus |  |
| A4 | Cloud masih bisa diedit | Lulus |  |
| A5 | Tunggal tidak berubah | Lulus | Asisten cuma buat Max/Pertamina; akun Abel di bpt bukan Max |
| B1 | Muat awal: jumlah sama | Lulus |  |
| B2 | Status Workstation ikut | Lulus |  |
| B3 | Perubahan terlihat di BPT Live salinan | Lulus |  |
| B4 | DO submit/cancel ikut (opsional) | Lewat | ada di cek otomatis 2 |
| B5 | Retest dihapus di cloud masuk arsip | Lulus | halaman arsip dibuka di 500e0d0 |
| B6 | Rename Workstation Type ikut | Lulus |  |
| B7 | Gabung (merge) Workstation di cloud ditolak | Lulus | lewat console; Desk v16 tidak menampilkan dialog rename |
| C1 | Form salinan terkunci | Lulus |  |
| C2 | Daftar: tidak bisa buat/hapus | Lulus |  |
| C3 | Tulis lewat bench ditolak | Lulus |  |
| C4 | Lampiran file ditolak | Lulus |  |
| C5 | Pendaftaran mandiri mati | Lulus |  |
| D1 | Bikin Admin Pertamina (`buat_admin`) | Lulus | sandi 16 karakter |
| D2 | Daftarin OTP | Lulus |  |
| D3 | Login pertama: sandi sementara + OTP + wajib ganti | Lulus | dialog tidak bisa ditutup (Esc) |
| D4 | Salah sandi lama: tidak ke-logout | Lulus | "Sandi sementara salah.", tetap masuk |
| D5 | Ganti sandi berhasil | Lulus |  |
| D6 | Layar Pengguna terbuka | Lulus |  |
| D7 | Tambah akun Pertamina dan MOR | Lulus | MOR kosong ditolak |
| D8 | Sandi sementara akun baru | Lulus | klik kedua: sandi lain |
| D9 | Login Pertamina MOR + batas lihat | Lulus | cuma SMD; Pengguna/stok/DO "tidak ditemukan"; Alokasi 106 baris = semua baris MOR 3 |
| D10 | Reset 2FA | Lulus | sesi putus, kunci baru, kode lama ditolak |
| D11 | Admin tidak kelola Administrator / diri sendiri | Lulus | pesan dulu "Tidak berhasil. Coba lagi." (403 tanpa isi), sekarang "Tidak diizinkan." |
| D12 | Pemilik BPT ditolak di salinan | Lulus | "Peran ini tidak dipakai di server ini." |
| D13 | Pertamina ditolak di cloud | Lulus | sama |
| E1 | Alokasi: edit di salinan | Lulus | 1124 → 1131 di grid; 100001 ditolak "Alokasi paling banyak 100.000" (dialog di grid, sudah diterima di replikasi.md) |
| E2 | Alokasi: terkirim ke cloud | Lulus | cloud 1131, `alokasi_terkirim` terisi |
| E3 | Alokasi: cloud baca-saja | Lulus | grid dan form terkunci; `set_value` lewat bench ditolak |
| E4 | Alokasi BPT terdaftar tetap di salinan | Lulus | PT ADAM JAYA ABADI 0 → 5 di onprem, cloud tetap 0 |
| E5 | SPK: unggah di salinan |  |  |
| E6 | SPK: terkirim ke cloud dengan PDF |  |  |
| E7 | SPK: owner unduh di cloud, operator 403 |  |  |
| F1 | Badge "Data per" muncul | Lulus | "Data per 15:23" |
| F2 | Badge "Data tertunda" | Lulus | "Data tertunda · Data per 14:52" setelah ±18 menit tanpa tarik |
| F3 | Tanpa badge/Asisten di tempat yang benar | Lulus | cloud dan bpt.localhost tanpa badge; Asisten tidak ada di onprem, ada di bpt (pemilik Max) dan cloud (Administrator) |
| G1 | Rekonsiliasi bersih | Lulus | ok, diperbaiki 0 |
| G2 | Rekonsiliasi memperbaiki selisih | Lulus | SMD-01 Production → Off lewat SQL, diperbaiki 1, balik Production |
| G3 | Rem kursor (+ setujui ditolak untuk stop lain) | Lulus | ditolak → berhenti, kursor-di-depan; setujui ditolak; kursor 63717 dipulihkan, ok |
| G4 | Rem arsip: ditahan, lalu `setujui` | Lulus | ditahan batas-arsip:Workstation Type; setujui 3 → ok, Arsip 18 → 21; setujui kedua ditolak |
| G5 | Rem arsip kumulatif per hari | Lulus | disesuaikan: hari itu sudah 1 terarsip, jadi hapus 1 lolos (total 2), hapus 1 lagi ditahan (total 3); setujui 1 → ok |
| G6 | Gerbang mati lalu hidup | Lulus | Gagal jaringan, jeda 70 dtk; setelah gerbang nyala dan jeda lewat: Normal |
| H1 | Bikin akun mesin | Lulus | `mesin-smd-tiruan@mesin.invalid`, file 0600 |
| H2 | Kirim data mesin | Lulus | baru 20, exit 0 |
| H3 | Kirim ulang dijawab `sudah` | Lulus | baru 20, sudah 10; total naik 20 per run |
| H4 | Rahasia gerbang wajib | Lulus | HTTP 403, exit 1, tidak ada retest baru |
| H5 | Batas harian | Lulus | percobaan pertama lolos semua karena server menyimpan site config 60 dtk; diulang setelah 65 dtk: tolak 20 (batas-harian) |
| H6 | Salinan menerima data mesin | Lulus | 10862 di dua sisi (+60), Jejak 17 baris, `id_mesin` kosong di salinan |
| H7 | Rekonsiliasi hari ini bersih | Lulus | diperbaiki 0 |
| H8 | Dasbor Proses salinan cocok | Lulus | hari ini 358 = SQL (gas 123,3 kg ÷ 0,344; bocor 5 = 1,4 %) |
| I1 | Peran Pertamina | Lulus | 8 BPT; DO, stok, Workstation tertutup |
| I2 | Peran Pertamina MOR 3 | Lulus | cuma SMD |
| I3 | Pemilik SMD | Lulus | cuma SMD |
| I4 | Operator SMD | Lulus | cuma SMD; Alokasi 1 baris |
| I5 | Pemilik dan operator MBD | Lulus | cuma MBD (pemilik dan operator) |
| I6 | Tembak URL BPT lain | Lulus | tidak ada di daftar; buka langsung: "Anda tidak memiliki izin atas Retest Tabung ..." |
| I7 | Tunggal tidak membatasi peran | Lulus | akun Pertamina tetap bisa masuk di tunggal |
| J1 | Bikin owner SMD + sandi sementara (`reset_otp`) | Belum dites |  |
| J2 | Login pertama owner: QR, OTP, wajib ganti | Belum dites |  |
| J3 | Sandi saja tidak cukup | Belum dites |  |
| J4 | Owner bikin operator + sandi sementara | Belum dites |  |
| J5 | Operator hanya melihat BPT-nya | Belum dites |  |
| J6 | Sandi baru, reset 2FA, nonaktif | Belum dites |  |
| J7 | Owner ke BPT lain lewat console: ditolak | Belum dites |  |
| J8 | Demo tunggal tetap tanpa OTP | Belum dites |  |
| J9 | `reset_otp` dari bench | Belum dites |  |

Setelah selesai: pastikan bagian bersih-bersih mesin (bagian 9) sudah dijalankan, gerbang dev dimatikan (Ctrl-C),
dan kursor Status Replikasi sudah dipulihkan kalau G3 dijalankan. Cek juga Status Replikasi onprem: tahap **Normal**, bukan Berhenti
(kalau G4/G5 meninggalkan stop, jalankan `setujui` atau `bench --site onprem.localhost execute bpt.replikasi.salinan.lanjutkan`).
