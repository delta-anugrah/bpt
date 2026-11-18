# Panduan tes manual: integrasi lokasi (PC lokasi, data SPBE, Data Kendaraan)

Untuk Abel. Cakupan: bpt #41 (v0.0.29), #42 (v0.0.30), #44 (v0.0.31), #43 (hotfix), lokasi-lanjutan (v0.0.32, bagian 9); agen-lokasi #1, #2, #3, #4; spbe-gate #8.
Waktu: sekitar 120 sampai 150 menit. Bagian 1B, 2A dan 9A masing-masing makan 3 sampai 10 menit sendiri.

**Berubah sejak v0.0.33 (2026-11-17):** BPT tidak lagi menerima data retest dari mesin bengkel. `bpt.mesin.kirim` dan
`tools/mesin_tiruan.py` dihapus, jenis PC "Mesin" jadi "BPT", peran "Mesin BPT" jadi "PC BPT", gerbang perangkat jadi
`perangkat.<domain>` (header `X-BPT-Gerbang-Perangkat`, config `bpt_perangkat_gerbang`, file rahasia
`gerbang_perangkat`). Langkah yang mengirim retest dari PC (agen PC BPT di bagian 4B, kolom `mesin.kirim` di uji
beban bagian 8 dan 9) tidak berlaku lagi di cloud ini sampai agen-lokasi menyusul.

Istilah singkat:

- **PC lokasi**: komputer kecil di bengkel (PC BPT: software kamera stasiun nexio-pro-vision plus agen-lokasi) atau di
  SPBE (PC SPBE: mini server spbe-gate plus agen-lokasi). PC BPT cuma lapor dan perpanjang sertifikat; PC SPBE juga
  kirim data SPBE ke cloud.
- **Gerbang perangkat**: pintu khusus di cloud (`perangkat.<domain>`) yang cuma boleh dilewati PC lokasi. Di tes lokal diwakili nginx di Docker (port 8445).
- **Kode aktivasi**: kode sekali pakai (30 menit) dari halaman Bengkel. PC menukarnya dengan identitasnya sendiri.
- **Cabut**: matikan identitas satu PC saat itu juga.

## 0. Sebelum mulai

**Urutan:** 0, lalu 1, 2A, 2B, 3, 4, 5, 6, 7, 8, 9, terakhir 10 (bersih-bersih). Jangan loncat: 2B, 3, 4, 8, 9 memakai folder dan config dari bagian sebelumnya.

**Yang harus ada:**

- Repo bpt sudah berisi #41, #42, #44, #43 dan lokasi-lanjutan. Tanda aman: `/login` menampilkan `v0.0.33` atau lebih baru (nama PC BPT dan gerbang perangkat di panduan ini).
- Docker Desktop jalan (bagian 1B, 2A, 4).
- Aplikasi OTP di HP (cloud.localhost minta OTP, termasuk Administrator).
- Situs `cloud.localhost` dan `onprem.localhost` sudah ada (dari tes hybrid sebelumnya) dan ada di `/etc/hosts`.
- Python 3.14 (`python3.14`). `python3` bawaan macOS itu 3.9, jangan dipakai.
- Folder `$AGEN/.venv` sudah ada di laptop ini (agen-lokasi, isinya Python 3.14 dan pytest). Kalau di mesin lain belum ada, minta Claude menyiapkan.

**Port 8001 (penting).** `make dev` spbe-gate memegang `127.0.0.1:8001`, dan itu menutupi bench bpt. Aturannya:

| Tes | spbe-gate `make dev` |
| --- | --- |
| Bagian 1A, 1B (nginx "gema", tanpa bench), 4A (pytest saja), 7A (perintah `_check`), 8A | boleh nyala |
| Bagian 2 (2A dan 2B), 3, 4B, 5A, 6, 7B (browser), 8B, 9 | **HARUS mati** |
| Bagian 5B (spbe-gate asli) | nyala, tapi di port 8011 (`make up EDGE_PROCESS_PORT=8011`) |

Alasannya: socketio bench mengecek login ke `127.0.0.1:8001`. Kalau yang jawab spbe-gate, update live (Data Kendaraan, BPT Live) mati. Dua kasus khusus:

| Tes | Kenapa spbe-gate harus mati |
| --- | --- |
| `tools/uji_perangkat.sh` lewat nginx (2A) | nginx di Docker meneruskan ke `host.docker.internal:8001`, alamat itu tetap dan tidak bisa diganti. Kalau spbe-gate yang pegang, jawabannya 404 di langkah `siap` |
| `kendaraan_desk.mjs` (6A, bagian live-nya) | socketio bench mengecek login ke `127.0.0.1:8001`. Dua langkah live gagal kalau spbe-gate yang jawab |

Ada jalan pintas lewat IP LAN laptop (`pc_tiruan.py` menerima http polos ke IP yang diisi di env `BPT_HOST_IP`; `spbe_tiruan.py` dan `uji_beban.py` menerima IP LAN tanpa env), tapi update live tetap mati, jadi lebih aman matikan spbe-gate saja.

Cek siapa yang pegang 8001:

```bash
lsof -nP -iTCP:8001 -sTCP:LISTEN
```

Matikan spbe-gate: Ctrl-C di tab `make dev`-nya, lalu:

```bash
cd ~/Desktop/Projects/pertamina/spbe-gate && make down
```

**Variabel.** Tempel sekali di tiap tab terminal:

```bash
export BENCH=~/Desktop/Projects/pertamina/bpt-bench
export REPO=~/Desktop/Projects/pertamina/bpt
export AGEN=~/Desktop/Projects/pertamina/agen-lokasi
export GATE=~/Desktop/Projects/pertamina/spbe-gate
export E=~/bpt-e2e-lanjutan
export BPT_BENCH=$BENCH
```

Folder `$E` harus di luar repo git. Buat:

```bash
mkdir -p $E
```

**Nyalakan bench** di tab sendiri (dari repo bpt, ini mematikan sisa bench lama dulu):

```bash
cd $REPO && make dev
```

**Migrate dan bersihkan cache** (hooks.py dan DocType baru berubah). Tiga situs, satu perintah per situs:

```bash
cd $BENCH && bench --site bpt.localhost migrate
```

```bash
cd $BENCH && bench --site cloud.localhost migrate
```

```bash
cd $BENCH && bench --site onprem.localhost migrate
```

```bash
cd $BENCH && bench build --app bpt
```

Lalu restart `make dev` (Ctrl-C, jalankan lagi) dan:

```bash
cd $BENCH && bench --site cloud.localhost clear-cache
```

Cek versi:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.versi._check
```

**Yang harus terlihat:** selesai tanpa `Traceback`. Buka http://bpt.localhost:8001/login: di bawah kartu tertulis `v0.0.32` (atau lebih baru).

**Akun.** Demo di `bpt.localhost` (tanpa sandi, lewat skrip; ini membuka BPT Live sebagai user itu dan mengganti sesi browser, jadi pakai jendela privat untuk pindah-pindah):

```bash
$REPO/tools/masuk.sh pertamina@contoh.test
```

Akun lain: `mor3@contoh.test`, `pemilik@sumedang.test`, `operator@sumedang.test`, `operator@mebidangro.test`, `Administrator` (semua ada di seed, `masuk.sh` menerima email atau `Administrator`). Login biasa di `/login` memakai username (`pertamina`, `mor3`, `pemilik.smd`, `operator.smd`, `pemilik.mbd`, `operator.mbd`) atau email, tapi hanya kalau `bpt_demo_sandi` sudah diisi di situs; kalau belum, pakai `masuk.sh`. `cloud.localhost` dan `onprem.localhost`: login biasa di `/login` dengan sandi Administrator dan OTP (daftar OTP lewat QR di login pertama).

---

## 1. Gerbang perangkat (bpt #41, v0.0.29)

Pintu khusus PC lokasi di cloud. Cuma 5 jalur yang lolos, harus bawa sertifikat (kecuali aktivasi), dan rahasia gerbang.

### 1A. Tes cepat (tanpa Docker)

**Akun:** tidak perlu login.

**Langkah:**

1. Tes CA perangkat (root dan perantara):

```bash
$REPO/tools/uji_ca_perangkat.sh $E/uji-ca
```

2. Tes template nginx:

```bash
cd $REPO && python3.14 deploy/nginx/render.py periksa
```

3. Tes lapisan 0 di cloud (membuat user sementara lalu menghapusnya sendiri):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat_gerbang._check
```

4. Tes lapisan 0 gerbang replikasi (harus tetap lulus):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang
```

**Yang harus terlihat:** langkah 1 berakhir `uji_ca_perangkat: lulus`. Langkah 2 `lulus`. Langkah 3 dan 4 selesai tanpa `Traceback` atau `AssertionError` (langkah 4 gagal kalau `make dev` belum direstart setelah migrate).

### 1B. nginx asli di Docker (jalur khusus)

**Akun:** tidak perlu login.

**Langkah:**

1. Siapkan CA replikasi (tiga perintah, satu-satu):

```bash
$REPO/tools/ca_replikasi.sh init $E/rep
```

```bash
$REPO/tools/ca_replikasi.sh server $E/rep localhost
```

```bash
$REPO/tools/ca_replikasi.sh klien $E/rep onprem
```

2. Siapkan CA perangkat (tiga perintah, satu-satu):

```bash
$REPO/tools/ca_perangkat.sh root $E/per
```

```bash
$REPO/tools/ca_perangkat.sh turunan $E/per
```

```bash
$REPO/tools/ca_perangkat.sh uji $E/per
```

3. Nyalakan nginx tiruan (jawabannya dari "gema", bukan bench):

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --gema --perangkat $E/per
```

4. Tes gerbang (jalankan paling sering sekali semenit):

```bash
$REPO/tools/uji_gerbang_perangkat.sh https://localhost:8445 $E/rep $E/per
```

5. Coba sendiri tanpa sertifikat:

```bash
curl -sk -o /dev/null -w "%{http_code}\n" -X POST https://localhost:8445/api/method/bpt.perangkat.lapor
```

6. Coba jalur yang tidak dikenal:

```bash
curl -sk -o /dev/null -w "%{http_code}\n" https://localhost:8445/api/method/frappe.ping
```

7. Matikan nginx:

```bash
$REPO/tools/nginx_lokal.sh turun
```

**Yang harus terlihat:** langkah 4 berakhir `uji_gerbang_perangkat: semua lulus`. Langkah 5 mencetak `403` (butuh sertifikat). Langkah 6 mencetak `404` (jalur lain tidak ada). Alamat dasar harus berbentuk `https://<host>[:port]` tanpa jalur (`https://localhost:8445` sah; `https://127.0.0.1:8445` juga sah dan dikirim sebagai `localhost`). Argumennya persis tiga (alamat, folder CA replikasi, folder CA perangkat), `--tanpa-batas` opsional.

---

## 2. Tambah PC, aktivasi, Cabut (bpt #42, v0.0.30)

PC dapat identitas sendiri dari cloud: akun, token, dan sertifikat 90 hari. "Tambah Mesin" dan "Ganti kunci" sudah hilang.

**Spbe-gate `make dev` harus mati di bagian ini.**

### 2A. Otomatis lewat nginx asli (jalankan duluan)

**Akun:** tidak perlu login. Skrip memulihkan config cloud sendiri di akhir, jadi jangan dijalankan di tengah tes manual 2B.

**Langkah:**

1. Nyalakan nginx yang menunjuk ke bench (bukan gema):

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --perangkat $E/per
```

2. Jalankan tesnya (sekitar 3 menit; beri jeda semenit kalau ulang):

```bash
$REPO/tools/uji_perangkat.sh $E/rep $E/per
```

3. Matikan nginx:

```bash
$REPO/tools/nginx_lokal.sh turun
```

**Yang harus terlihat:** baris terakhir `uji_perangkat: semua lulus`. Langkah yang diuji: aktivasi, pakai ulang kode ditolak (403), dua aktivasi sekaligus (satu menang), lapor, perpanjang belum waktunya (409), perpanjang sungguhan (200: tanggal habis sertifikat digeser 10 hari, `lapor` bilang `perpanjang true`, sertifikat baru, lapor lagi `perpanjang false`), PC SPBE, token PC BPT dengan sertifikat SPBE ditolak, tanpa sertifikat ditolak, Cabut.

### 2B. Manual di halaman Bengkel

**Akun:** `Administrator` di `http://cloud.localhost:8001` (sandi dan OTP).

**Persiapan** (satu perintah per blok; ini mengisi config cloud, lalu **tunggu 1 menit** karena server menyimpan config sampai 60 detik):

```bash
openssl rand -hex 24 > $E/per/gerbang_perangkat
```

```bash
chmod 600 $E/per/gerbang_perangkat
```

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_siapkan --args "['$E/per']"
```

```bash
python3.14 $REPO/tools/pc_tiruan.py siap --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

`siap` menunggu sampai cloud siap (maks 90 detik). Kalau 127.0.0.1:8001 dipegang spbe-gate dan kamu tidak mau mematikannya: tambahkan `BPT_HOST_IP=<IP LAN laptop>` di depan perintah `pc_tiruan.py` dan ganti `--url` jadi `http://<IP LAN laptop>:8001` (kodenya mengizinkan; belum pernah dijalankan di sini, dan bench harus listen di semua alamat).

**Langkah:**

1. Login Administrator di `http://cloud.localhost:8001/login`, buka `/desk/bengkel`.
2. Pastikan tidak ada peringatan "Aktivasi PC belum aktif di server ini.".
3. Pastikan tidak ada tombol "Tambah Mesin" dan "Ganti kunci" di baris bengkel.
4. Di baris PT Sumedang Indah, klik **Tambah PC**. Biarkan jenis **BPT**, klik **Buat kode**.
5. Kode muncul sekali: QR dan teks `XXXX-XXXX-XXXX`, judul "SIMPAN SEKARANG, tidak ditampilkan lagi".
6. Simpan kode ke file (ketik atau tempel kodenya, Enter, lalu Ctrl-D):

```bash
cat > $E/kode
```

```bash
chmod 600 $E/kode
```

7. Klik **Tutup**. Di baris PC, status **Menunggu aktivasi** dengan "sampai HH:MM".
8. Aktifkan PC tiruan:

```bash
python3.14 $REPO/tools/pc_tiruan.py aktivasi --jenis BPT --kode-file $E/kode --dir $E/pc --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

9. Reload halaman Bengkel: status PC jadi **Aktif**, ada teks "sertifikat s.d. ...".
10. PC lapor (heartbeat):

```bash
python3.14 $REPO/tools/pc_tiruan.py lapor --dir $E/pc --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

11. Reload Bengkel: teks kecil berisi "lapor <waktu> · antrian 0".
12. (Dulu: kirim retest dari PC. Dihapus 2026-11-17, PC BPT tidak kirim retest.)
13. Pakai ulang kode yang sama (kode sudah terpakai), folder baru:

```bash
python3.14 $REPO/tools/pc_tiruan.py aktivasi --jenis BPT --kode-file $E/kode --dir $E/pc-ulang --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

14. Klik **Cabut** di baris PC, konfirmasi "Cabut PC <nama>? Sertifikat dan kuncinya langsung ditolak.".
15. Status jadi **Dicabut** (abu-abu), tombol Cabut hilang.
16. PC yang dicabut coba lapor lagi (perintah langkah 10).
17. Bagian **PC SPBE** di bawah tabel: klik **Tambah PC SPBE** (SPBE-nya dibuat di bagian 5A; kalau pilihan SPBE kosong, kerjakan 5A langkah 1 dulu lalu kembali ke sini).

**Yang harus terlihat:**

- Langkah 8: `aktif PL-xxxxx BPT`; folder `$E/pc` berisi `token`, `sertifikat.pem`, `kunci.pem`, `klien.pem`, `rantai.pem`, `nama`, semuanya `-rw-------`.
- Langkah 10: `perpanjang false waktu_server <waktu>`.
- Kode dengan tanda hubung (`XXXX-XXXX-XXXX`) tidak perlu dibersihkan: server membuang `-` dan spasi sendiri.
- Langkah 13: `gagal 403 ...` (kode tidak sah atau sudah terpakai), tidak ada PC baru.
- Langkah 16: `gagal 401 ...` (paling sering: Cabut mengganti kunci akunnya, jadi token lama ditolak sebelum pemeriksaan perangkat) atau `gagal 403 ...` (pemeriksaan perangkat, `Ditolak. ID ...`), keduanya benar.
- Langkah 17: dialog punya kolom **SPBE** (pilih SPBE). Klik Batal, tidak ada yang dibuat.
- Kode tidak pernah muncul lagi setelah dialog ditutup (buka lagi halaman: tidak ada kode, hanya status).
- Opsional: tunggu 30 menit tanpa aktivasi, baris PC menunggu berubah jadi "Kode habis".

---

## 3. Alarm PC (bpt #42)

Tiap 5 menit cloud mengecek PC yang diam lebih dari 5 menit, antrian lebih dari 1000, ada karantina baru, atau data tertua lebih dari 3 hari. Pemberitahuan masuk lonceng System Manager. Scheduler di dev dimatikan, jadi dipicu manual.

**Akun:** `Administrator` di `http://cloud.localhost:8001` (lonceng di pojok kanan atas).

**Langkah:**

1. Buat PC kedua (kode baru, simpan seperti 2B langkah 6 tapi ke `$E/kode2`):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_tambah --args "['SMD', 'BPT', '$E/kode2']"
```

2. Aktifkan, **jangan** lapor sesudahnya:

```bash
python3.14 $REPO/tools/pc_tiruan.py aktivasi --jenis BPT --kode-file $E/kode2 --dir $E/pc2 --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat
```

3. Tunggu 6 menit.
4. Picu alarm:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat.alarm
```

5. Cek lonceng Administrator.
6. Picu lagi dan cek lonceng lagi.

**Yang harus terlihat:**

- Langkah 5: satu pemberitahuan berbunyi mirip `PC PL-xxxxx (BPT, SMD): lapor-basi`. Klik: membuka baris PC.
- Langkah 6: tidak ada pemberitahuan baru (satu per PC per jam).
- Yang dicetak perintah `alarm`: jumlah pemberitahuan yang baru dibuat (satu per penerima: tiap System Manager aktif ditambah Administrator, jadi minimal `1`). Kalau tidak ada yang dibuat (langkah 6), tidak mencetak apa-apa, karena `bench execute` hanya mencetak hasil yang bukan 0. Tidak boleh ada `Traceback`.
- Kondisi lain (antrian 1000, karantina, data tertua 3 hari) dites otomatis, bukan manual:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.perangkat._check_umur
```

Harus selesai tanpa `Traceback` atau `AssertionError`.

---

## 4. Agen PC BPT (agen-lokasi #1 dan #2; dulu "PC Mesin")

**4B tidak berlaku sejak v0.0.33 (2026-11-17):** cloud tidak lagi menerima retest dari PC (`mesin.kirim` dihapus,
jenis "Mesin" jadi "BPT"), jadi agen yang merakit dan mengirim retest akan ditolak. Langkah 4B di bawah adalah riwayat
v0.0.32, tunggu agen-lokasi menyesuaikan.

Program di PC lokasi: aktivasi, antrian offline (SQLite), kirim berkelompok lewat mTLS, lapor tiap 60 detik, perpanjang sertifikat. Dulu (sampai 2026-11-17, sudah dihapus) PC Mesin juga membuka server kecil (port 8470) yang menerima bacaan dari mesin stasiun, lalu merakit satu retest per tabung.

### 4A. Tes unit (tanpa jaringan, spbe-gate boleh nyala)

**Akun:** tidak perlu login.

**Langkah:**

```bash
cd $AGEN && .venv/bin/python -m pytest -q tests
```

**Yang harus terlihat:** `178 passed, 2 deselected` (angka dari PR #3; bisa sedikit beda kalau ada tes baru). Tidak ada `failed`.

### 4B. Agen sungguhan terhadap cloud lokal

**Akun:** `Administrator` di cloud (untuk melihat hasil di halaman Bengkel dan daftar Retest Tabung). **spbe-gate `make dev` harus mati.** Docker jalan.

**Langkah:**

1. Nyalakan nginx menuju bench (sama seperti 2A langkah 1; config cloud dari 2B harus masih terpasang):

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --perangkat $E/per
```

2. Buat kode baru untuk agen (`$E/kode3`):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_tambah --args "['SMD', 'Mesin', '$E/kode3']"
```

3. Siapkan folder rahasia dan data agen:

```bash
mkdir -m 700 $E/agen-rahasia $E/agen-data
```

4. Buat token untuk satu mesin stasiun tiruan:

```bash
python3.14 -c "import secrets; print(secrets.token_hex(32))" > $E/token-mesin
```

5. Tulis `stasiun.json` (alamat dan 18 stasiun; token diambil dari file di atas):

```bash
cat > $E/agen-rahasia/stasiun.json <<EOF
{"ikat": "127.0.0.1", "port": 8470, "mesin": [{"mesin_id": "tiruan", "token": "$(cat $E/token-mesin)", "stasiun": [1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18]}]}
EOF
```

6. Kunci izin berkasnya:

```bash
chmod 600 $E/agen-rahasia/stasiun.json $E/token-mesin
```

7. Aktivasi agen (kode diminta, ketikan tidak tampil; isi dari `$E/kode3`):

```bash
cd $AGEN && .venv/bin/python -m agen --rahasia $E/agen-rahasia --data $E/agen-data aktivasi --url https://localhost:8445 --jenis Mesin --ca-server $E/rep/ca.crt
```

8. Jalankan agen di tab terminal baru (biarkan jalan):

```bash
cd $AGEN && .venv/bin/python -m agen --rahasia $E/agen-rahasia --data $E/agen-data jalan
```

9. Di tab lain, mesin stasiun tiruan menyuap 20 tabung, 4 di antaranya afkir:

```bash
cd $AGEN && .venv/bin/python tools/stasiun_tiruan.py --url http://127.0.0.1:8470 --token-file $E/token-mesin --tabung 20 --afkir
```

10. Cek status agen:

```bash
cd $AGEN && .venv/bin/python -m agen --rahasia $E/agen-rahasia --data $E/agen-data status
```

11. Di cloud buka `/desk/retest-tabung` (Administrator), urutkan terbaru.
12. Reload `/desk/bengkel`: PC baru **Aktif**, "lapor ... antrian 0".
13. Uji putus jaringan: matikan nginx, suap lagi 5 tabung, cek status, nyalakan nginx lagi:

```bash
$REPO/tools/nginx_lokal.sh turun
```

```bash
cd $AGEN && .venv/bin/python tools/stasiun_tiruan.py --url http://127.0.0.1:8470 --token-file $E/token-mesin --tabung 5 --seed 2
```

```bash
$REPO/tools/nginx_lokal.sh naik $E/rep --perangkat $E/per
```

**Yang harus terlihat:**

- Langkah 7: `Aktivasi berhasil. Perangkat PL-xxxxx (Mesin), sertifikat berlaku sampai <tanggal>.`
- Langkah 9: tiap bacaan dijawab `diterima`; tidak ada error.
- Langkah 10: nama PC, antrian turun ke 0 dalam beberapa detik, karantina 0, tanggal habis sertifikat, `Alarm: tidak ada`.
- Langkah 11: 20 retest baru. Tabung afkir ke-1 sampai ke-4 berstatus Afkir (alasan Bocor, Pengembangan, Tebal Plat, Berat), jejaknya terpotong di stasiun afkir; sisanya Lulus.
- Langkah 13: saat nginx mati status menunjukkan antrian naik (5), tidak ada data hilang. Setelah nginx nyala (tunggu sampai ±5 menit, backoff 1 detik sampai 5 menit) antrian kembali 0 dan 5 retest muncul. Catatan: `naik` yang kedua aman (skrip menghapus kontainer lama dulu, lalu memasang ulang dengan rahasia dan sertifikat yang sama; tes dua situs `GERBANG=nginx` juga mematikan lalu menyalakan nginx begini). Langkah 13 ini belum pernah dijalankan utuh bersama agen.
- Agen menolak aktivasi kedua tanpa `--ganti`: ulangi langkah 7, harus muncul "Perangkat ini sudah diaktivasi (PL-...)".

Tes integrasi otomatis agen (opsional, perlu dua kode baru dan folder CA yang sama; langkahnya di `$AGEN/README.md`, bagian "Tes"). Ending-nya harus `passed` tanpa `skipped` karena env hilang.

---

## 5. Data SPBE dari spbe-gate ke cloud (bpt #44, spbe-gate #8)

PC SPBE mengirim kunjungan truk, kendaraan, bongkar, dan lain-lain ke `bpt.spbe.kirim`. Data yang sensitif (template wajah, foto, tanda tangan, nama kru, nomor SIM, nama wakil agen) tidak boleh ikut terkirim.

### 5A. PC SPBE tiruan (tanpa spbe-gate)

**Akun:** `Administrator` di cloud. **spbe-gate `make dev` harus mati.** Config cloud dari 2B harus masih terpasang.

**Langkah:**

1. Buat SPBE uji (MOR 3) dan kunci PC-nya (file harus belum ada):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.spbe.siapkan_uji --kwargs "{'kode': 'UJI-SPBE1', 'mor': 'MOR 3', 'keluar': '$E/spbe1'}"
```

2. Kirim 3 kunjungan:

```bash
python3.14 $REPO/tools/spbe_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost --kunci $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --n 3
```

3. Kirim ulang persis yang tadi:

```bash
python3.14 $REPO/tools/spbe_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost --kunci $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --n 3 --ulang
```

4. Kirim tambahan "kunjungan selesai":

```bash
python3.14 $REPO/tools/spbe_tiruan.py --url http://127.0.0.1:8001 --host cloud.localhost --kunci $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --n 3 --perbarui
```

5. Buka di cloud (Administrator): `/desk/kunjungan-spbe`, `/desk/perusahaan-spbe`, `/desk/kendaraan-spbe`.
6. Buka `/desk/spbe`: SPBE `UJI-SPBE1` ada, MOR 3.

**Yang harus terlihat:**

- Langkah 2: `baru` bernilai >0, tidak ada `tolak`, exit code 0.
- Langkah 3: semua `sudah`, tidak dobel.
- Langkah 4: pembaruan diterima (status kunjungan jadi Selesai) tanpa `tolak`.
- Langkah 5: nama perusahaan yang memuat `&` dan tanda kutip tampil apa adanya sebagai teks, bukan format rusak.
- Tes otomatis aturan kontrak (semua `ok`):

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe._check_kirim
```

### 5B. spbe-gate asli (outbox, serah terima, pengirim dev)

**Akun:** web spbe-gate di `http://localhost:8010/` (pakai `localhost`, bukan 127.0.0.1). Login pertama: kode `SPV-001` dengan PIN dari `SUPERVISOR_PIN` (4 sampai 8 angka, kamu pilih sendiri; seed spbe-gate tidak punya petugas). Supervisor boleh membuat perusahaan, kendaraan, dan kunjungan; petugas gate biasa tidak. `Administrator` di cloud untuk melihat hasil. spbe-gate di port 8011, bench tetap di 8001.

**Langkah:**

1. Nyalakan spbe-gate dengan port edge 8011 (bukan 8001):

```bash
cd $GATE && SUPERVISOR_PIN=4321 make up EDGE_PROCESS_PORT=8011
```

2. Buka `http://localhost:8010/`, login `SPV-001` dengan PIN di atas (ganti `4321` sesuka kamu). Buat beberapa data: satu perusahaan (`/perusahaan`), satu kendaraan (`/kendaraan`), satu kunjungan (lewat `/gate`).
3. Coba ketik nama perusahaan yang memuat `<` atau `&`.
4. Lihat isi serah terima (tanpa mencetak token ke layar; bagian `-s` menyembunyikan progres):

```bash
curl -s -H "Authorization: Bearer $(cat $GATE/.devdata/serah-token)" "http://127.0.0.1:8471/serah/v1/ambil?batas=5"
```

5. Kirim ke cloud lewat pengirim dev (pengganti agen):

```bash
cd $GATE/edge && uv run python -m spbe_edge.sync.kirim_bpt --serah http://127.0.0.1:8471 --serah-token-file ../.devdata/serah-token --bpt http://127.0.0.1:8001 --host cloud.localhost --token-file $E/spbe1 --gerbang-file $E/per/gerbang_perangkat --sertifikat-file $E/spbe1.sertifikat --sekali
```

6. Jalankan langkah 5 sekali lagi.
7. Buka `/desk/kunjungan-spbe` di cloud (Administrator).
8. Cek isi `/desk/awak-spbe` dan `/desk/dokumen-spbe`.
9. Matikan spbe-gate:

```bash
cd $GATE && make down
```

**Yang harus terlihat:**

- Langkah 3: web spbe-gate menolak karakter itu dengan pesan Bahasa Indonesia (daftar karakter terlarang: `< > " ' & \``).
- Langkah 4: daftar kejadian (JSON) tanpa data wajah, foto, tanda tangan, nama kru, nomor SIM.
- Langkah 5: `baru=<n> sudah=0 tolak=0` (di PR, 16 baru). Exit code 0.
- Langkah 6: `baru=0 sudah=0 tolak=0` (sudah ditandai terkirim, tidak dikirim ulang).
- Langkah 7: kunjungan dari web spbe-gate ada di SPBE `UJI-SPBE1`.
- Langkah 8: tidak ada kolom nama kru, nomor SIM, atau foto.
- Catatan: alamat `http://127.0.0.1:8001` di langkah 5 berarti bench; spbe-gate sengaja di 8011 supaya tidak bentrok. `make up` butuh `make setup` pernah jalan di spbe-gate (model wajah, dependensi). Web spbe-gate selalu minta login (halaman publik cuma `/login`). Halaman mana persisnya yang membuat kunjungan, dan apakah kejadian muncul di outbox untuk semua jenis data, belum saya jalankan; kalau langkah 4 kosong, buat data dulu di web lalu ulangi.

---

## 6. Halaman Data Kendaraan per peran (bpt #44)

Halaman baru di Desk: pilih satu SPBE, lihat 200 kunjungan terbaru dan kendaraannya, live. Bisa dibuka System Manager, Pertamina, Pertamina MOR. Pemilik dan operator BPT tidak punya.

**Spbe-gate `make dev` harus mati** (update live gagal kalau 8001 dipegang spbe-gate).

### 6A. Otomatis

**Akun:** skrip membuat sesi sendiri.

**Langkah:**

```bash
cd $REPO/tools && node kendaraan_desk.mjs
```

**Yang harus terlihat:** baris terakhir `kendaraan_desk: lulus`. Kalau dua langkah live gagal, hampir pasti 8001 masih dipegang spbe-gate.

### 6B. Manual di bpt.localhost

**Persiapan** (isi 2 SPBE contoh; baris tetap tinggal, aman diulang):

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI1', 'mor': 'MOR 1'}"
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3'}"
```

**Langkah dan akun:**

1. Akun `pertamina@contoh.test`:

```bash
$REPO/tools/masuk.sh pertamina@contoh.test
```

2. Di Desk, klik ikon **Data Kendaraan**, atau buka `http://bpt.localhost:8001/desk/data-kendaraan`.
3. Pilih `SPBE-UJI3`. Lihat tabel kunjungan dan daftar kendaraan.
4. Biarkan halaman terbuka, di terminal lain tambah kunjungan baru:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3'}"
```

5. Lihat halaman (jangan reload), tunggu maksimal 5 detik.
6. Ubah kunjungan terbaru jadi selesai:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3', 'perbarui': 1}"
```

7. Akun `mor3@contoh.test` (jendela privat):

```bash
$REPO/tools/masuk.sh mor3@contoh.test
```

8. Buka Data Kendaraan, lihat isi pilihan SPBE.
9. Akun `pemilik@sumedang.test`:

```bash
$REPO/tools/masuk.sh pemilik@sumedang.test
```

10. Cari ikon Data Kendaraan, lalu buka `http://bpt.localhost:8001/desk/data-kendaraan`.
11. Ulangi 9 dan 10 untuk `operator@sumedang.test`.
12. Akun `Administrator` (`masuk.sh Administrator`), buka Data Kendaraan.

**Yang harus terlihat:**

| Akun | Hasil |
| --- | --- |
| `pertamina` | Semua SPBE ada di pilihan. Kolom: Plat, Perusahaan, Jenis, Status (Di dalam / Selesai / Batal), Masuk, Keluar, Dokumen, Hold/Override |
| `pertamina`, langkah 5 | Kunjungan baru muncul dalam 5 detik tanpa reload |
| `pertamina`, langkah 6 | Status kunjungan terbaru berubah jadi **Selesai** dalam 5 detik |
| `pertamina`, nama perusahaan | Nama dengan `&` dan tanda kutip tampil sebagai teks biasa |
| `mor3` | Pilihan hanya SPBE MOR 3 (`SPBE-UJI3`), tidak ada `SPBE-UJI1` |
| `pemilik@sumedang.test` | Tidak ada ikon Data Kendaraan. URL langsung menampilkan "not found" |
| `operator@sumedang.test` | Sama: tidak ada ikon, "not found" |
| `Administrator` | Semua SPBE ada |

- Tidak ada dialog error di layar mana pun. Kalau data gagal dimuat, yang muncul hanya teks kecil "Data belum bisa dimuat." di halaman.
- Kalau live tidak jalan sama sekali: cek `lsof -nP -iTCP:8001 -sTCP:LISTEN` (harus bench, bukan spbe-gate) dan bench `socketio` jalan.

### 6C. Di salinan on-prem (opsional, manual)

**Akun:** tidak perlu login untuk jalur otomatis. Jalur manual (Admin Pertamina di `onprem.localhost`, perlu OTP dan gerbang tes) mengikuti `docs/panduan-tes-hybrid.md` (tidak saya cek isinya di panduan ini).

Jalur otomatis: tes dua situs memakai folder CA sendiri dari `ca_dev.sh` (bukan `$E/rep`). Tiga perintah, satu-satu:

```bash
$REPO/tools/ca_dev.sh $E/dev
```

```bash
$REPO/tools/e2e_salinan.sh siapkan $E/dev
```

```bash
$REPO/tools/e2e_salinan.sh uji $E/dev
```

**Yang harus terlihat:** sebelas cek jalan berurutan (lama, beberapa menit per cek; cek 11 = data SPBE: salinan memegang 3 kunjungan Selesai dari `UJI-E2E11`); baris terakhir `E2E LULUS: checks 1-11 passed`. Untuk mengulang cek 11 saja sesudah sekali lulus penuh: `MULAI=11 $REPO/tools/e2e_salinan.sh uji $E/dev`.

---

## 7. Hotfix: baris anak tidak bocor ke BPT lain (bpt #43)

Dulu operator atau pemilik BPT lain bisa membaca baris Jejak Proses Tabung dan Tabung Dikirim milik BPT lain kalau menebak namanya. Sekarang baris anak dinilai lewat induknya, dan pintu baca satu-baris dikunci.

### 7A. Otomatis

**Akun:** tidak perlu login. Semua di `bpt.localhost`, tanpa migrate tambahan.

**Langkah (satu per satu):**

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.peran._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.blokir._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.utils._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.asisten._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.pengiriman._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.cetak._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.replikasi.log._check
```

**Yang harus terlihat:** semuanya selesai tanpa `Traceback` atau `AssertionError` (`asisten` mencetak `asisten ok`, `cetak` mencetak `cetak ok`). `asisten._check` dan `cetak._check` gagal kalau Pango belum ada (`brew install pango`), itu bukan bug kode.

### 7B. Manual: coba intip data BPT lain

**Akun:** `operator@mebidangro.test` (BPT lain) sebagai si penyusup; `operator@sumedang.test` dan `pemilik@sumedang.test` sebagai pembanding. **Spbe-gate boleh nyala** untuk bagian ini selama `bpt.localhost:8001` benar-benar menjawab bench.

**Langkah:**

1. Cari nama Plant Floor SMD:

```bash
cd $BENCH && bench --site bpt.localhost execute frappe.get_all --kwargs "{'doctype': 'Plant Floor', 'fields': ['name', 'bpt_kode']}"
```

2. Ambil satu Retest Tabung SMD (ganti `<nama SMD>` dengan nama dari langkah 1):

```bash
cd $BENCH && bench --site bpt.localhost execute frappe.db.get_value --args "['Retest Tabung', {'plant_floor': '<nama SMD>'}, 'name']"
```

3. Cari nama satu baris jejak dari retest itu (ganti `<RTB>` dengan nama dari langkah 2). Di data contoh namanya `<RTB>-<nomor langkah 2 digit>`, misalnya `<RTB>-01`, tapi baris dari mesin atau Desk bernama acak, jadi tanya databasenya saja:

```bash
cd $BENCH && bench --site bpt.localhost execute frappe.db.get_value --args "['Jejak Proses Tabung', {'parent': '<RTB>'}, 'name']"
```

4. Login sebagai penyusup:

```bash
$REPO/tools/masuk.sh operator@mebidangro.test
```

5. Di browser yang sama buka (ganti `<nama jejak>`):
   `http://bpt.localhost:8001/api/resource/Jejak%20Proses%20Tabung/<nama jejak>`
6. Buka juga:
   `http://bpt.localhost:8001/api/method/frappe.client.get?doctype=Jejak%20Proses%20Tabung&name=<nama jejak>`
7. Login sebagai `operator@sumedang.test` (jendela privat), buka satu Retest Tabung SMD di Desk (`/desk/retest-tabung`).
8. Login sebagai `pemilik@sumedang.test`, buka satu Surat Jalan (Delivery Note) SMD dan cetak PDF-nya.

**Yang harus terlihat:**

- Langkah 5 dan 6: ditolak (403 atau "Tidak diizinkan" / "not found"), tidak ada data jejak di layar.
- Langkah 7: form Retest Tabung terbuka normal, tabel Jejak Proses berisi langkah-langkahnya.
- Langkah 8: PDF Surat Jalan tercetak normal.
- Pembanding Pertamina: `pertamina@contoh.test` membuka retest SMD apa pun dan jejaknya tampil (peran ini baca semua BPT).
- Bentuk persis pesan penolakan tidak saya pastikan; yang diuji adalah data tidak muncul.

---

## 8. Alat uji beban (agen-lokasi #3)

**Sebagian tidak berlaku sejak v0.0.33:** bagian `mesin.kirim` alat ini ditolak cloud (jalur itu dihapus). Hasil di bawah
adalah riwayat v0.0.32; jalankan ulang setelah agen-lokasi menyesuaikan.

Mensimulasikan banyak PC (dulu PC Mesin) dan PC SPBE yang kirim data, lalu menghitung kecepatan (p50, p95, p99) dan jumlah penolakan. Bukan uji beban skala penuh (600 + 600 PC butuh server staging).

### 8A. Tes unit

**Akun:** tidak perlu login.

```bash
cd $AGEN && .venv/bin/python -m pytest -q tests/test_uji_beban.py
```

**Yang harus terlihat:** semua `passed`.

### 8B. Smoke ke cloud lokal

**Akun:** tidak perlu login. **Spbe-gate `make dev` harus mati.** Perlu PC BPT aktif (`$E/pc2` dari bagian 3, belum dicabut) dan PC SPBE tiruan (`$E/spbe1` dari 5A). Config cloud dari 2B masih terpasang.

**Langkah:**

```bash
cd $AGEN && .venv/bin/python tools/uji_beban.py --url http://127.0.0.1:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat --mesin $E/pc2 --spbe $E/spbe1 --detik 60 --jeda-mesin 5 --isi-mesin 2 --jeda-spbe 5 --isi-spbe 4
```

**Yang harus terlihat:**

- Tabel per metode (`bpt.mesin.kirim`, `bpt.spbe.kirim`, `bpt.perangkat.lapor`) berisi kolom Panggilan, p50, p95, p99, Maks, Item, Bentrok, Tolak, Sibuk, HTTP galat, lalu tabel jumlah per kode jawaban (`baru`, `ok`, ...).
- Baris terakhir: `Target (p95 kirim < 500 ms, bentrok <= 0.1 %, tolak dan sibuk <= 1 %, tanpa HTTP galat): LULUS`. Kalau `TIDAK LULUS`, exit code 1 dan tabelnya menunjukkan sebabnya.
- Rahasia tidak muncul di layar: token, kunci, sertifikat, isi data tidak pernah dicetak. Kalau ada yang terlihat, itu bug.
- Contoh hasil dari PR (3 Mesin + 2 SPBE, 120 detik): `mesin.kirim` p95 378 ms, `spbe.kirim` p95 112 ms.
- Retest uji (`BBN...`) tetap di cloud dev, itu wajar.

---

## 9. Lokasi-lanjutan (bpt v0.0.32)

Isi PR ini: PC uji dalam jumlah banyak untuk uji beban, ringkasan alarm PC, pembagian per hari untuk data kejadian SPBE di rekonsiliasi, dan aturan `created_at` baru di `spbe.kirim`. **Spbe-gate `make dev` harus mati** di seluruh bagian ini.

Kalau perintah bench gagal dengan `QueueOverloaded`: antrean kerja di bench penuh (biasanya sisa pembersihan PC atau SPBE uji sebelumnya). Tunggu beberapa menit sampai turun, lalu ulangi.

### 9A. PC massal, uji beban, ringkasan alarm

PC uji dibuat sekaligus lewat satu perintah bench (tanpa HTTP aktivasi), lalu alat uji beban dari agen-lokasi memakainya. Hanya untuk bench dev (`cloud.localhost`). PC BPT cuma dipasang di BPT contoh yang aktif.

**Akun:** tidak perlu login untuk langkah 1 sampai 6. Langkah 7 dan 8: `Administrator` di `http://cloud.localhost:8001` (lonceng). Langkah 5 memakai IP LAN laptop, jadi bench harus listen di semua alamat (bawaan `make dev`).

**Langkah:**

1. Bersihkan sisa tes bagian 2 sampai 8 supaya config cloud bisa disiapkan ulang (aman diulang, tidak apa-apa kalau sudah bersih):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_bersihkan --args "['$E/per']"
```

2. Siapkan config cloud lagi (lalu **tunggu 1 menit**: server menyimpan config sampai 60 detik, dan sebelum itu semua panggilan dijawab 403):

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_siapkan --args "['$E/per']"
```

3. Buat 70 PC BPT dan 30 PC SPBE. Folder tujuan harus **baru** dan di luar `sites/`:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_massal --args "[70, 30, '$E/massal']"
```

4. Cari IP LAN laptop dan simpan:

```bash
ipconfig getifaddr en0
```

```bash
export IP=<IP dari perintah di atas>
```

5. Tunggu sekitar 1 menit sejak langkah 2, lalu jalankan uji beban 5 menit:

```bash
cd $AGEN && .venv/bin/python tools/uji_beban.py --url http://$IP:8001 --host cloud.localhost --gerbang-file $E/per/gerbang_perangkat --massal $E/massal --detik 300
```

6. Selesai uji beban, **jangan bersihkan dulu**. Tunggu 6 menit (PC uji berhenti lapor, jadi dianggap diam), lalu picu alarm:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat.alarm
```

7. Buka lonceng Administrator di `http://cloud.localhost:8001`.
8. Picu alarm sekali lagi, cek lonceng lagi:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat.alarm
```

9. Bersihkan PC uji, SPBE uji dan config cloud:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_bersihkan --args "['$E/per']"
```

10. Hapus folder PC massal dengan tangan (isinya token dan kunci 100 PC; `_uji_bersihkan` tidak menghapusnya):

```bash
rm -rf $E/massal
```

11. Tes otomatis ringkasan alarm:

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.perangkat._check_umur
```

12. Tes otomatis helper massal (folder sementara, kembali ke semula sendiri):

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.perangkat._check_massal
```

**Yang harus terlihat:**

- Langkah 3: `{'bpt': 70, 'spbe': 30, 'keluar': '.../massal'}` (hitungan beberapa detik). Folder `$E/massal` berisi `bpt-001` ... `bpt-070` dan `spbe-001` ... `spbe-030`, tiap folder enam berkas (`token`, `sertifikat.pem`, `kunci.pem`, `klien.pem`, `rantai.pem`, `nama`), semuanya `-rw-------`.
- Langkah 5: tabel per metode, lalu baris terakhir `Target (...): LULUS`. Kalau `TIDAK LULUS` dengan banyak 403 di menit pertama, config belum terbaca server: ulangi dari langkah 5 setelah menunggu semenit lagi.
- Langkah 6 dan 7: **satu** pemberitahuan (bukan seratus) berbunyi mirip `100 PC bermasalah: lapor-basi 100. PL-xxxxx, PL-xxxxx, ... (+90 lainnya)`. Angkanya bisa beda sedikit kalau ada PC lain yang juga diam. Isinya hitungan per alasan, lalu 10 nama pertama. Kalau diklik, pemberitahuannya membuka daftar PC yang Aktif (`/desk/perangkat-lokasi?status=Aktif`), bukan satu baris PC. Maksimal 20 PC bermasalah masih berupa satu pemberitahuan per PC; di atas itu jadi satu ringkasan.
- Langkah 8: tidak ada pemberitahuan baru (satu per PC per jam), perintah tidak mencetak apa-apa.
- Langkah 9: `bersih: 100 PC dihapus, 30 SPBE dihapus, konfig dipulihkan`.
- Langkah 11 dan 12: selesai tanpa `Traceback` atau `AssertionError` (cetak `ok`).

### 9B. Rekonsiliasi per hari untuk data SPBE

Kunjungan, Transaksi dan Override SPBE sekarang dibandingkan salinan per SPBE dan per hari (dari `created_at` PC-nya), bukan per ember. Kunci lama dan baru tidak cocok, jadi cloud dan salinan harus sama-sama versi ini (migrate sudah dijalankan di bagian 0 untuk ketiga situs; indeks tanggalnya ikut dibuat).

**Akun:** tidak perlu login. Cek 11 memakai folder `$E/dev` dari 6C (kalau belum ada, kerjakan `ca_dev.sh` dan `siapkan` di 6C dulu).

**Langkah (satu per satu):**

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.replikasi.cocok._check
```

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan
```

```bash
MULAI=11 $REPO/tools/e2e_salinan.sh uji $E/dev
```

**Yang harus terlihat:** dua `_check` pertama selesai tanpa `Traceback` atau `AssertionError` (cetak `ok`). Cek 11 lulus: salinan memegang 3 kunjungan Selesai dari `UJI-E2E11` dan `cocokkan` hari ini memperbaiki 0 baris, baris terakhir `E2E LULUS`. Cek 11 membuat satu akun PC SPBE uji. Kalau 9A baru saja membuat 100 akun, Frappe menolak akun baru dengan "Throttled" (batas di 9D), jadi jalankan 9B sebelum 9A, atau tunggu sekitar satu jam.

### 9C. Aturan `created_at` di `spbe.kirim`

Aturan baru: `created_at` lebih dari 5 menit di depan jam cloud dijawab `waktu-depan` (sementara, PC mencoba lagi nanti). Untuk kunjungan, transaksi dan override: `created_at` lebih dari 5 menit sesudah `updated_at`, atau lebih tua dari 10 tahun, dijawab `created_at-rentang` (permanen, baris ini tidak akan pernah diterima).

**Akun:** tidak perlu login.

**Langkah:**

```bash
cd $BENCH && bench --site bpt.localhost execute bpt.spbe._check_kirim
```

**Yang harus terlihat:** selesai tanpa `Traceback` atau `AssertionError`. Tes ini sudah mencakup kedua kode di atas untuk kunjungan, transaksi, override, dan master (master tidak punya batas bawah).

### 9D. Batas yang sudah diketahui: sekitar 60 aktivasi per jam

Frappe membatasi pembuatan akun baru (`throttle_user_limit`, 60 per jam per situs). Aktivasi PC sungguhan membuat satu akun per PC, jadi PC ke-61 dalam satu jam gagal dengan "Gagal memproses. Coba lagi." (kodenya tetap berlaku, coba lagi sejam kemudian). Helper massal di 9A melewati batas ini hanya di prosesnya sendiri, makanya 100 PC bisa dibuat sekaligus. Ini batas yang dicatat, bukan tes: untuk rollout 600 lokasi, naikkan `throttle_user_limit` di config situs cloud pada hari rollout atau sebar harinya (`docs/deploy-prep.md`).

---

## 10. Bersih-bersih (wajib di akhir)

**Langkah:**

1. Hapus PC uji, SPBE uji, dan kembalikan config cloud:

```bash
cd $BENCH && bench --site cloud.localhost execute bpt.perangkat._uji_bersihkan --args "['$E/per']"
```

2. Matikan nginx uji (aman walau sudah mati):

```bash
$REPO/tools/nginx_lokal.sh turun
```

3. Matikan spbe-gate kalau masih nyala:

```bash
cd $GATE && make down
```

4. Hapus berkas rahasia uji (kode, token, kunci PC):

```bash
rm -rf ~/bpt-e2e-lanjutan
```

5. Cek config cloud tidak tertinggal terisi (harus `UNSET` atau nilai aslimu):

```bash
cd $BENCH && bench --site cloud.localhost execute frappe.conf.get --args "['bpt_perangkat_gerbang', 'UNSET']"
```

**Yang harus terlihat:** langkah 1 mencetak mirip `bersih: N PC dihapus, N SPBE dihapus, konfig dipulihkan`. Langkah 5 mencetak `UNSET`. Retest tiruan, kunjungan SPBE uji di `bpt.localhost`, dan SPBE contoh tetap tinggal (disengaja). Bagian 9A sudah membersihkan PC ujinya sendiri, jadi di sini perintah ini bisa mencetak `0 PC dihapus`; itu wajar. PC yang dibuat lewat tombol "Tambah PC" di halaman Bengkel (bagian 2B) tidak ikut terhapus karena tidak tercatat di daftar skrip; dia tinggal berstatus Dicabut di `cloud.localhost`, aman dibiarkan.

---

## Checklist akhir

Isi kolom Hasil: lulus / gagal (catat pesan) / dilewati (alasan).

| No | Tes | Bagian | Perlu spbe-gate mati | Hasil |
| --- | --- | --- | --- | --- |
| 1 | `v0.0.33` (atau lebih baru) terlihat di /login | 0 | tidak | |
| 2 | `uji_ca_perangkat: lulus` | 1A | tidak | |
| 3 | `render.py periksa` lulus | 1A | tidak | |
| 4 | `perangkat_gerbang._check` dan `sumber._check_gerbang` | 1A | tidak | |
| 5 | `uji_gerbang_perangkat: semua lulus`, curl 403 dan 404 | 1B | tidak | |
| 6 | `uji_perangkat: semua lulus` | 2A | ya | |
| 7 | Tambah PC: kode muncul sekali, status Menunggu aktivasi | 2B | ya | |
| 8 | Aktivasi: Aktif, lapor tampil | 2B | ya | |
| 9 | Kode terpakai ditolak (403) | 2B | ya | |
| 10 | Cabut: Dicabut, lapor ditolak | 2B | ya | |
| 11 | Tidak ada "Tambah Mesin" atau "Ganti kunci" | 2B | ya | |
| 12 | Alarm `lapor-basi` di lonceng, tidak berulang dalam sejam | 3 | ya | |
| 13 | `_check_umur` lulus | 3 | tidak | |
| 14 | pytest agen-lokasi lulus | 4A | tidak | |
| 15 | Agen: aktivasi, antrian 0, 20 retest (4 afkir) masuk cloud | 4B | ya | |
| 16 | Agen: jaringan putus, data tidak hilang, antrian terkuras | 4B | ya | |
| 17 | `spbe_tiruan`: baru, kirim ulang `sudah`, perbarui | 5A | ya | |
| 18 | `spbe._check` dan `_check_kirim` | 5A | tidak | |
| 19 | spbe-gate: karakter terlarang ditolak | 5B | tidak (port 8011) | |
| 20 | spbe-gate ke cloud: `baru=n sudah=0 tolak=0`, ulang `0/0` | 5B | tidak (port 8011) | |
| 21 | Data sensitif (wajah, foto, TTD, nama kru, SIM) tidak ada di cloud | 5B | tidak (port 8011) | |
| 22 | `kendaraan_desk: lulus` | 6A | ya | |
| 23 | Pertamina: semua SPBE, live 5 detik, "Selesai" | 6B | ya | |
| 24 | mor3: hanya SPBE MOR 3 | 6B | ya | |
| 25 | Pemilik dan operator: tidak ada ikon, "not found" | 6B | ya | |
| 26 | Salinan on-prem: Data Kendaraan terisi (opsional) | 6C | ya | |
| 27 | Tujuh `_check` hotfix lulus | 7A | tidak | |
| 28 | Operator BPT lain tidak bisa baca Jejak SMD | 7B | tidak | |
| 29 | Form retest dan PDF Surat Jalan SMD tetap normal | 7B | tidak | |
| 30 | `uji_beban`: lulus, p95 di bawah 500 ms | 8B | ya | |
| 31 | `v0.0.32`: `_uji_massal` 70+30 PC, `uji_beban` LULUS lewat `--massal` | 9A | ya | |
| 32 | Alarm: satu ringkasan "N PC bermasalah" di lonceng, bukan satu per PC | 9A | ya | |
| 33 | `_check_umur` dan `_check_massal` lulus | 9A | tidak | |
| 34 | `cocok._check`, `cocok._check_salinan` dan e2e cek 11 lulus | 9B | ya | |
| 35 | `spbe._check_kirim` lulus (`waktu-depan`, `created_at-rentang`) | 9C | tidak | |
| 36 | `_uji_bersihkan`: config pulih (`UNSET`) | 10 | tidak | |
