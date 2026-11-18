# BPT Hybrid: Cloud untuk Owner, On-prem untuk Pertamina (Desain)

> Note (Phase 2, site PCs): the machine account text in section 6.7 (and T24) is superseded on the cloud. A cloud
> machine is a site PC added with "Tambah PC" and activated by a one-time code; there is no key rotation through
> `buat_mesin` there (Cabut plus a new PC replaces it). See `.claude/rules/replikasi.md` (Site PCs) and
> `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`.
>
> Note (2026-11-17): the machine path of section 6.7 (and A8, T24, PM, the `Mesin BPT` row in section 7) is REMOVED:
> BPT takes no retest data from bengkel machines. `bpt.mesin.kirim`, `buat_mesin` and `tools/mesin_tiruan.py` are gone;
> role `Mesin BPT` is `PC BPT` (a bengkel PC that only reports: `lapor`, `perpanjang`), PC jenis `Mesin` is `BPT`, the
> device host `mesin.<domain>` is `perangkat.<domain>` with header `X-BPT-Gerbang-Perangkat` and config
> `bpt_perangkat_gerbang`, and `bpt_mesin_batas_harian` is `bpt_retest_batas_harian` (`bpt/retest.py`). The text
> below is kept as the design history.

- **Tanggal:** 2026-10-23
- **Revisi:** 1, setelah review builder dan review keamanan pada hari yang sama. Perubahan besarnya:
  - log perubahan berurutan commit menggantikan kursor `modified` dengan overlap 30 menit;
  - penjaga lapis 4 pindah ke `auth_hooks`;
  - hapus jadi arsip, bukan hapus permanen;
  - OAuth provider bawaan Frappe dimatikan;
  - celah di app sekarang ditambah di §15.
- **Revisi 2:** jawaban Abel (2026-10-23): celah app sekarang langsung ditambal, hapus jadi arsip, tidak ada tenggat.
- **Revisi 3 (2026-10-27):** keputusan Abel + Samuel. Perubahan besarnya:
  - owner di cloud dengan fitur lengkap, termasuk melihat Alokasi BPT-nya;
  - Pertamina di on-prem: BPT Live, Laporan, Alokasi, dan manajemen user sendiri;
  - Alokasi diisi di on-prem lalu **didorong on-prem ke cloud** (§6.6), satu-satunya arah balik;
  - akun Pertamina hanya di on-prem: akun lokal yang diatur Admin Pertamina, wajib 2FA; SSO menyusul (§7.1);
  - Downtime Entry keluar dari `REPLIKA`; Asisten mati di on-prem (sudah diputuskan, bukan pertanyaan lagi);
  - jalur mesin: API masuk di cloud plus mesin tiruan yang mengirim JSON contoh, supaya mesin → cloud → on-prem bisa
    dites ujung ke ujung (§6.7).
  Rencana kerja: `docs/superpowers/plans/2026-10-27-bpt-onprem-p3.md` (P3) dan
  `docs/superpowers/plans/2026-10-27-bpt-mesin-api.md` (jalur mesin).
- **Branch:** `feat/bpt-onprem-cloud`, dicabang dari `deploy/demo-smagri` (PR #1 sudah di-merge ke `main`; PR #5 `feat/alokasi-laporan-paket` dari Jesse di-merge ke branch ini 2026-10-26)
- **Status:** draf desain. Dibangun bertahap di branch ini, fitur replikasi mati secara default. **Sudah
  diimplementasi dan dites (2026-10-23):** perbaikan keamanan app sekarang, §15 nomor 1, 7, 9, 10, 11, 12, 13 (di
  branch ini, bukan PR terpisah seperti rencana awal); **fase P1 selesai** (saklar `bpt_mode`, allowlist `REPLIKA`,
  penulis on-prem `simpan`, `_pindah` menaikkan `modified`); **fase P2 selesai** (log perubahan dan pengurut, isi awal,
  pembersihan, endpoint `tarik`, penjaga lapis 4 dan 5, audit log). `ringkasan` dan `daftar` pindah ke P3. **P3 tugas 1-10
  sudah diimplementasi di branch `feat/bpt-onprem-cloud`** (Downtime Entry keluar dari `REPLIKA`; endpoint `ringkasan`,
  `daftar`, `ambil`; `periksa`; `arsip`; `terapkan`; penarik; rekonsiliasi `cocok`; pagar read-only salinan `kunci`, commit 67d6add; akun per mode dan 2FA `akun.py`, T27, tugas 9; layar Admin Pertamina `pengguna-pertamina`, T26, tugas 10: sandi sementara lewat penanda server + gerbang, bukan reset paksa Frappe; reset 2FA oleh Admin Pertamina; dorong Alokasi on-prem → cloud §6.6, tugas 11: `sumber.alokasi` + `salinan.dorong_alokasi`, dicocokkan per Plant Floor, angka cloud read-only); tugas 12 selesai (`salinan._check_alokasi`, `alokasi._check_mode`; DocType Arsip Replikasi dan Status Replikasi),
  tugas 13 (e2e dua situs: `tools/ca_dev.sh`, `gerbang_dev.py`, `e2e_salinan.sh`; menemukan galat AKI dan "< 1,905") selesai 2026-10-27, tugas 14 (penutupan docs) berjalan. Jalur mesin (§6.7) tugas 1-5 selesai (akun mesin + gerbang token, `kirim`, `tools/mesin_tiruan.py`, langkah 8 di `e2e_salinan.sh`; batas harian per BPT `bpt_mesin_batas_harian`, rahasia gerbang wajib di cloud). **Akun di cloud (§7.2, 2026-10-29) dibangun:** 2FA OTP wajib di mode sumber (`wajib_2fa`), `akun.reset_otp` (bench, akun mana pun), layar owner `pengguna-bengkel` (`replikasi/akun_pemilik.py`), cek 9 dan `crawl` cloud di `e2e_salinan.sh`. **Setup server satu perintah (`pasang.py`, 2026-10-29) dibangun:** `make setup-cloud` dan `make setup-onprem`, `bpt.pasang._check`. Sisa: tugas 14 dan P4. **Pembaruan 2026-11-06:** P4 (gerbang nginx mTLS) sudah dibangun dan
dites lokal (CA privat, template dan `render.py`, Docker nginx dengan `uji_gerbang.sh`, e2e lewat nginx asli, installer
droplet, lapis 0 `sumber.saring_gerbang`); yang tersisa hanya rollout ke droplet (dijalankan Abel dengan root). **Pembaruan 2026-11-14:** integrasi-lokasi Fase 1 menambah CA perangkat (root offline + intermediate) dan lapis 0 untuk host `perangkat.<domain>` (dulu `mesin.<domain>`; `bpt/perangkat_gerbang.py`, kunci `X-BPT-Gerbang-Perangkat`), lihat `2026-11-14-kontrak-perangkat-v1.md` dan `2026-11-14-kontrak-spbe-v1.md`; pasang di droplet belum. Rencana P1 sisa dan P2: `docs/superpowers/plans/2026-10-23-bpt-onprem-cloud-p1-p2.md`.
- **Catatan 2026-10-26:** PR #5 (Alokasi, Laporan, paket Pro/Max; Jesse 2026-10-22) di-merge ke branch ini. Asumsi
  yang terdampak diberi catatan bertanggal di §2, §3, §5 dan §7; pertanyaan terbukanya dijawab di revisi 3.
- **Permintaan:** Mas Samuel (Jesse), 2026-10-23: owner mau cloud, Pertamina mau on-prem, keamanannya dipelajari,
  "penting sangat".
- **Diagram untuk bos:** <https://claude.ai/artifact/HUEHu72uckNr9LwaeJsMky> (private; menggambarkan revisi 0)

## 1. Kenapa

Pemilik BPT (owner) mau aplikasi di cloud: murah dan tidak perlu tim IT. Pertamina mau server di data center sendiri
(on-prem). Keduanya harus jalan bersama tanpa membuka jaringan Pertamina ke internet, tanpa membocorkan data bisnis
owner ke Pertamina, dan tanpa menyimpan akun Pertamina di cloud. Kesepakatannya belum final, jadi semuanya dibangun di
branch terpisah. Kode dan demo yang ada tidak terganggu, dan fiturnya siap saat diminta.

## 2. Tujuan, bukan tujuan, anti-tujuan

### Tujuan

1. Server on-prem Pertamina menampilkan data operasional semua BPT (BPT Live, Laporan: Dasbor Proses, Rekap Harian,
   Status Stasiun, data Retest Tabung dan Tabung LPG) dengan jeda paling lama sekitar 2 menit dalam kondisi normal.
   Pertamina mengisi Alokasi di on-prem dan mengatur user-nya sendiri di sana. Tanpa Asisten (revisi 3).
   *Catatan 2026-10-26, dijawab revisi 3:* Pertamina tidak punya layar stasiun atau downtime sejak Jesse 2026-10-22,
   jadi Downtime Entry tidak disalin lagi. Laporan hanya membaca field yang ada di `REPLIKA`.
1a. Owner dan operator BPT di cloud memakai fitur lengkap paketnya, dan melihat Alokasi BPT-nya yang diisi Pertamina
   di on-prem (jeda sama, sekitar 2 menit).
1b. Data retest bisa masuk dari mesin BPT ke cloud lewat API, lalu ikut tersalin ke on-prem tanpa kode tambahan di
   jalur replikasi (§6.7).
2. Semua koneksi dibuka dari sisi Pertamina (keluar, HTTPS 443). Cloud tidak pernah bisa membuka koneksi ke jaringan
   Pertamina.
3. Hanya data operasional yang keluar dari cloud, lewat daftar izin per DocType dan per field (allowlist). Data bisnis
   owner (stok, DO, customer, biaya) tidak pernah dikirim.
4. Tidak ada data yang hilang atau dobel tanpa ketahuan. Cloud yang dibobol atau rusak tidak bisa menghapus salinan
   Pertamina.
5. Keamanan setara produksi. Patokannya OWASP ASVS Level 2 dan OWASP API Security Top 10 (2023).
6. Tahan putus. Server on-prem tetap jalan dengan data terakhir, lalu melanjutkan sendiri dari titik terakhir.
7. Mekanisme sinkron tahan sampai skala nasional, sekitar 600 BPT (`.claude/rules/twin.md`).
8. Bisa dioperasikan: status sinkron terlihat, ada alarm, log bisa dikirim ke SIEM Pertamina, dan ada runbook.

### Bukan tujuan (untuk sekarang)

- Pertamina menulis balik ke cloud, **kecuali Alokasi** (revisi 3, §6.6). Tidak ada tulisan balik lain.
- SSO Pertamina di tahap ini. Menyusul begitu IT Pertamina siap; menu user management tetap sama (§7.1).
- Integrasi mesin sungguhan. Jalur mesin dibangun dengan mesin tiruan; protokol dan format diselaraskan dengan vendor
  mesin saat sudah ada (§6.7).
- Real-time di bawah satu detik. Per menit sudah cukup.
- File lampiran (gambar) ikut tersalin.
- High availability multi-region untuk cloud.
- Memindahkan data lama BPT dari sistem lain. Jalur "simpan apa adanya" (§6.3) bisa dipakai ulang untuk itu nanti.

### Anti-tujuan (dianggap gagal walaupun jalan)

- Ada port masuk yang dibuka di jaringan Pertamina.
- Data bisnis owner muncul di server Pertamina, atau akun Pertamina muncul di cloud.
- Salinan diam-diam berbeda dengan cloud tanpa alarm, atau terhapus karena cloud bermasalah.
- Situs tunggal yang ada sekarang (demo, `bpt.localhost`) berubah perilaku, kecuali perbaikan keamanan di §12 P1.
- Dialog error di layar yang dipakai, atau `boot` gagal (aturan Jesse 2026-10-21, `.claude/rules/blokir.md`).

## 3. Asumsi dan pertanyaan yang masih terbuka

| # | Asumsi desain ini | Kalau ternyata salah |
| --- | --- | --- |
| A1 | Pertamina cukup punya salinan data operasional (pertanyaan 1 ke Pertamina) | Arah data berubah, lihat §13 |
| A2 | Input balik Pertamina ke BPT hanya Alokasi (revisi 3; dulu: tidak ada sama sekali) | Input lain lewat pola yang sama dengan §6.6: dorong dari on-prem, allowlist field sempit, diaudit |
| A3 | Akun Pertamina lokal dulu (diatur Admin Pertamina, wajib 2FA). SSO nanti memakai OIDC atau LDAP | SAML butuh app tambahan atau broker identitas, §13 |
| A4 | Server cloud dan on-prem dipilih dan di-setup tim kita (Abel 2026-10-23) | - |
| A5 | Satu server on-prem untuk Pertamina pusat. User MOR login ke server yang sama dan hanya melihat MOR-nya | Satu salinan per MOR cukup lewat konfigurasi, sumbernya sama |
| A6 | Tahap awal (pilot) di bawah 20 BPT; sizing server ditentukan saat deal (P8) | Mekanismenya sudah dirancang sampai sekitar 600 BPT |
| A7 | Hapus di cloud tidak menghapus salinan Pertamina; datanya masuk arsip dan hanya dihapus permanen kalau admin Pertamina setuju (diputuskan Abel 2026-10-23 untuk sekarang; dikonfirmasi lagi saat kontrak) | Kalau salinan harus ikut menghapus, arsip diganti hapus otomatis untuk koreksi saja, tetap dengan batas di §6.3 |
| A8 | Mesin BPT nanti bisa mengirim HTTPS + JSON dengan token per mesin (revisi 3) | Kalau mesin hanya bisa file atau protokol lain (Modbus, OPC UA), pasang gateway kecil di BPT yang menerjemahkan ke API yang sama, §6.7 |

*Catatan A2, 2026-10-26, dijawab revisi 3:* Alokasi Tabung diisi Pertamina di on-prem dan dibaca owner/operator di
cloud untuk BPT-nya sendiri. On-prem mendorong dua field-nya (`alokasi_harian`, `annealing`) ke cloud lewat kanal mTLS
yang sama, tetap koneksi keluar dari Pertamina (§6.6). Daftar BPT terdaftar (`bpt/terdaftar.json`) tetap ikut di image:
cloud memakainya untuk membuat baris Alokasi, dan di cloud hanya System Manager yang bisa membacanya
(`alokasi.terdaftar_terlihat`), karena user Pertamina tidak ada di cloud.

## 4. Arsitektur

```text
 BPT (owner, operator)                        CLOUD KITA (data center Indonesia)
 browser --HTTPS + 2FA-->  app.<domain>  -->  Aplikasi BPT (bpt_mode = sumber)  <-- DB + Log Replikasi
   (cookie saja; header Authorization ditolak)       ^              ^
 PC BPT/SPBE --HTTPS + mTLS + token--> perangkat.<domain> --+        | hanya bpt.replikasi.sumber.METODE
   (server block sendiri: 4 path perangkat/spbe, rate limit; dulu mesin.<domain>) | (tarik, ringkasan, daftar, ambil, alokasi)
                           replikasi.<domain>  (server block sendiri: mTLS, daftar IP, gerbang, rate limit)
                                                                    ^
 ---------------------------- internet -----------------------------+---------------------
                                                                    | HTTPS 443, dibuka dari dalam
 PERTAMINA (on-prem)    firewall/proxy: keluar hanya ke replikasi.<domain>, tanpa SSL inspection
                                                                    |
                        Pengambil data (tiap menit): tarik --> DB salinan + arsip --> Aplikasi BPT (bpt_mode = salinan)
                                                     dorong Alokasi <-- Alokasi Tabung       ^
                                  User Pertamina (pusat, MOR, Admin Pertamina) -- akun lokal + 2FA, intranet
```

**Catatan 2026-11-06 (P4, droplet demo):** gerbang replikasi di droplet berjalan di **port 8443**, bukan 443 (443
dipakai bersama vhost sawit), dengan nama `sinkron-bpt.smagri.id`, bukan `replikasi.<domain>`. Nama itu disarankan
tanpa record DNS publik: satu baris di `/etc/hosts` laptop on-prem (opsional record Cloudflare DNS only, yang membuka
IP droplet). Egress on-prem jadi `sinkron-bpt.smagri.id:8443`. Detail: `deploy/droplet/README.md`, Gerbang replikasi
(P4).

- Satu image yang sama (`ghcr.io/delta-anugrah/bpt:vX.Y.Z`) untuk tiga mode, dipilih lewat site config `bpt_mode`:
  - tidak diisi: **tunggal**, perilaku sekarang;
  - `sumber`: cloud, menulis log perubahan dan menyediakan endpoint replikasi;
  - `salinan`: on-prem, read-only, menjalankan pengambil data.
- Kode baru di paket `bpt/replikasi/` (nama boleh diubah builder): `skema.py` (tabel izin `REPLIKA`), `log.py`,
  `simpan.py`, `sumber.py`, `salinan.py`, `cocok.py`, dan `auth.py` (`auth_hooks`). Masing-masing punya `_check()`
  sesuai `.claude/rules/code-style.md`.

## 5. Data yang disalin (allowlist)

Aturannya: **yang tidak tercantum tidak dikirim**. Tabel `REPLIKA` jadi satu-satunya sumber kebenaran untuk kedua sisi.

| DocType | Field yang dikirim | Sengaja tidak dikirim |
| --- | --- | --- |
| Workstation Type | `workstation_type`, `description` | `hour_rate`, `workstation_costs` (biaya) |
| Plant Floor | `floor_name`, `company` (hanya teks namanya), `bpt_kode`, `bpt_jenis` (BPT atau SPBE, Jesse 2026-10-30), `bpt_kota`, `bpt_wilayah`, `bpt_target_harian`, `bpt_operator_keliling`, `bpt_data_contoh`, `bpt_lintang`, `bpt_bujur`, `bpt_mor`, `bpt_nonaktif` (bengkel dinonaktifkan, Bengkel Baru 2026-11-06) | `warehouse` (stok) |
| Workstation | `workstation_name`, `workstation_type`, `plant_floor`, `status`, `production_capacity`, `bpt_stasiun`, `bpt_kunci` (peran stasiun di twin, Jesse 2026-10-29), `bpt_jumlah_operator`, `bpt_mati_sejak` | `hour_rate`, `workstation_costs`, `working_hours`, `holiday_list`, `warehouse`, `on_status_image`, `off_status_image` (file), `disabled`, `description` (teks bebas), `total_working_hours` |
| Tabung LPG | `tabung_code`, `kode_pabrikan`, `no_seri`, `tahun_pembuatan`, `berat_tertulis`, `status`, `retest_terakhir`, `bpt_terakhir`, `retest_berikutnya`, `jumlah_retest` | `do_terakhir` (permlevel 1, data DO) |
| Retest Tabung | semua field operasionalnya (`tabung` sampai `torsi_valve`), empat field `kamera_*` hasil baca kamera stasiun 12 (`kamera_status`, `kamera_no_seri`, `kamera_produksi`, `kamera_cocok`) dan anak `jejak_proses` | `id_mesin` (kunci idempotensi jalur mesin, §6.7; `REPLIKA` `tidak`), `foto_kamera` (file foto panorama kamera stasiun 12 di cloud; `tidak` sampai replikasi foto dibangun, Abel 2026-11-15), `kamera_yakin` (keyakinan nexio, internal, Abel 2026-11-17) |
| Jejak Proses Tabung (anak) | `idx`, `langkah`, `stasiun`, `waktu`, `sumber`, `hasil`, `status`, `bukti` | - |

- Untuk semua DocType: `name`, `creation`, `modified`, `docstatus`, dan `idx` ikut dikirim.
- `Plant Floor.bpt_jenis` (BPT atau SPBE, ditambahkan 2026-10-30) ikut dikirim. Layar BPT (BPT Live, peta, Alokasi,
  Laporan) hanya menampilkan `bpt_jenis` = BPT (`peran.BPT`). Kalau tidak dikirim, salinan mengisi default-nya (BPT),
  dan SPBE yang tersalin akan muncul sebagai BPT.
- `owner` dan `modified_by` berisi email user cloud (data pribadi), jadi **tidak** dikirim. Di on-prem keduanya diisi
  user replikasi lokal. `_comments`, `_assign`, `_liked_by`, `_user_tags`, `_seen` juga tidak dikirim.
- Tidak pernah disalin: User, Has Role, User Permission, Company, Warehouse, Item, semua dokumen stok, Delivery Note,
  Customer, File, Comment, Version, Communication, log apa pun, dan pengaturan. Downtime Entry juga tidak lagi
  (revisi 3: tidak ada yang membacanya di on-prem; `Workstation.bpt_mati_sejak` tetap disalin, jadi BPT Live masih
  menunjukkan stasiun mati). Alokasi Tabung tidak ada di `REPLIKA`: arahnya terbalik, on-prem ke cloud (§6.6).
- Query endpoint **dibangkitkan dari `REPLIKA`**, tidak pernah ditulis tangan dan tanpa `select *`. Izin permlevel
  Frappe tidak berlaku di SQL mentah, jadi `REPLIKA` satu-satunya pagar. `_check` membandingkan kunci respons dengan
  `REPLIKA` dan gagal kalau ada kunci lebih. Field terlarang (`do_terakhir`, `warehouse`, biaya, `owner`,
  `modified_by`, `_comments`, dan lainnya) dicek tidak pernah muncul.
- `bukti` (Jejak) berisi nama file foto kamera di langkah 8 dan 12 (`IMG-SMD-...-08-...jpg`). Teksnya ikut sebagai
  nama saja; file-nya tidak (bukan tujuan).
- Field baru `Retest Tabung.id_mesin` (kunci idempotensi jalur mesin, §6.7) masuk `tidak`: on-prem tidak memakainya.
- Field `Retest Tabung.foto_kamera` (foto kamera stasiun 12, demo 2026-11-16) juga masuk `tidak`: URL-nya menunjuk file yang tidak ada di on-prem. Empat field `kamera_*` ikut dikirim; `kamera_yakin` juga `tidak` (internal). DocType Baca Kamera (log pembaca kedua kamera, `bpt/baca_manual.py`) tidak direplikasi.
- Baris log lama untuk Downtime Entry yang masih ada di cloud dilewati `tarik` (DocType di luar `REPLIKA` sudah
  dilewati sejak P2). Belum ada site on-prem, jadi tidak ada salinan Downtime Entry yang perlu dibersihkan.

## 6. Cara kerja sinkron

### 6.1 Log perubahan di cloud (`bpt.replikasi.log`)

- Tabel append-only `Log Replikasi` (DocType tanpa layar, `autoname: autoincrement`, ditulis tangan sesuai
  `.claude/rules/frappe-json.md`). Isinya: nomor, `urutan` (kosong saat ditulis), `ref_doctype`, `nama`, `jenis` (`simpan`,
  `hapus`, `ganti_nama`, `gabung`), `nama_lama`, dan waktu. Hanya diisi di mode sumber.
- Baris log ditulis **di transaksi yang sama** dengan perubahannya:
  - lewat satu doc_events `"*"` (hanya DocType di `REPLIKA`, hanya mode sumber): `on_change`, `after_delete`, dan
    `after_rename`. Di Frappe 2231252 `on_change` jalan juga saat insert dan `doc.db_set`, dan `after_delete` tetap
    jalan saat `on_trash` dilewati; `"*"` membuat `REPLIKA` satu-satunya daftar. (Spec revisi 2 menulis
    `after_insert`, `on_update`, `on_trash`, `after_rename` per DocType.) Rename dengan gabung dicatat sebagai `gabung`;
  - secara eksplisit di jalur yang melewati hook (`log.catat`/`catat_banyak`): `pengiriman._pindah` (SQL mentah),
    bulk insert di `seed_demo` dan `deploy/droplet/seed_panjang.py`, dan `setup.isi_proses_contoh` (`bulk_update`,
    2026-10-26);
  - perubahan baris anak (Jejak) tercatat lewat induknya.
- Kode baru tidak boleh menulis ke tabel `REPLIKA` tanpa mencatat log: SQL mentah, `frappe.db.set_value`/`delete`/
  `bulk_insert`/`bulk_update` (nama DocType berupa teks atau variabel), `_bulk` dan `frappe.qb.update`. Ini dijaga
  `log._check`, yang memindai `bpt/**/*.py` dan `deploy/**/*.py`; yang aman masuk `log.TULIS_TERCATAT` dengan
  alasannya.
- **Pengurut (sequencer).** Di awal setiap `tarik`, di bawah kunci database bernama (`GET_LOCK`), baris yang sudah
  commit dan belum punya `urutan` diberi nomor berurutan menurut nomornya. Baris dari transaksi yang belum commit belum
  terlihat, jadi nanti mendapat nomor lebih besar. Hasilnya tidak ada perubahan yang terlewat, tanpa jendela tumpang
  besar dan tanpa bergantung pada jam. Pengurut hanya memakai primary key (tanpa range scan yang menunggu transaksi
  terbuka), memakai `GET_LOCK(..., 0)` (sibuk berarti kembali tanpa menunggu), dan commit eksplisit di awal `tarik`
  (GET di-rollback di ujung, nomor harus sudah commit).
- Kenapa bukan kursor `modified` (revisi 0): pada 600 BPT x 1.450 retest per hari, jendela tumpang 30 menit berisi
  sekitar 48 ribu retest yang dikirim ulang setiap menit. Selain itu, tulisan dengan `modified` mundur (jam bergeser,
  `update_modified=False`, SQL mentah) hilang permanen.
- Log dibersihkan setelah 30 hari, tapi hanya di bawah kursor yang sudah dikonfirmasi on-prem (kursor yang dikirim
  on-prem pada permintaan berikutnya). Kalau on-prem mati lebih dari 30 hari, jalankan sinkron ulang penuh (§6.5).
  Kursor terkonfirmasi disimpan di Redis (`bpt_replikasi_kursor:<user>`), bukan DB: `frappe.db.set_default`
  mengosongkan seluruh cache situs dan kursor ditulis tiap menit. Kalau Redis kosong, pembersihan cuma menunda sampai
  tarikan berikutnya. Pembersihan tidak pernah menghapus baris bernomor terbaru, supaya `urutan` tidak mundur, dan
  hanya menghapus baris di BAWAH kursor terkonfirmasi terendah (`urutan < kursor`): baris di kursor itu tetap ada
  karena `tarik` memeriksa tanda kursor terhadapnya (§6.2).
- `log.isi_awal()` (hanya mode sumber) mencatat `simpan` untuk semua record yang sudah ada saat cloud masuk mode
  sumber, jadi muat awal on-prem (§6.5) cukup lewat `tarik`.

### 6.2 Cloud: endpoint baca-saja (`bpt.replikasi.sumber`)

- `tarik(versi, kursor, batas, tanda)`, `GET`:
  - menjalankan pengurut, lalu membaca log dengan `urutan > kursor`, urut `urutan`;
  - menggabungkan baris yang menunjuk dokumen yang sama, lalu mengambil keadaan terkini dokumennya (kolom dari
    `REPLIKA`);
  - dokumen yang sudah tidak ada dikirim sebagai `hapus`, dan `ganti_nama` membawa nama lama serta nama baru;
  - `batas` bawaan 500, maksimum 1000;
  - respons memuat `versi`, `waktu_server`, `rekaman`, `hapus`, `ganti_nama`, `urutan_terakhir`, `tanda`, dan
    `ada_lagi`, dan di-gzip;
  - `tanda` adalah sidik baris log di `urutan_terakhir`: `<name>:<creation sampai mikrodetik>` (`log.tanda`).
    On-prem menyimpannya di samping kursor (`Status Replikasi.tanda_kursor`) dan mengirimnya balik di setiap `tarik`
    (juga probe `cocokkan`). Kursor 0 tidak punya tanda.
- `ringkasan(versi, dari, sampai)`, `daftar(versi, doctype, partisi)` dan `ambil(versi, doctype, nama)` dipakai untuk
  pencocokan (§6.4), dibangun di P3 bareng pemakainya (biayanya diukur di P4). `alokasi` (POST) menerima Alokasi dari
  on-prem (§6.6). Semua lewat penjaga yang sama; `METODE` di P3 jadi lima method itu.
- `tarik` menolak `kursor` lebih besar dari nomor terakhir sumber (417 "Kursor di depan sumber"): tanda cloud
  di-restore dari backup lama, on-prem harus alarm dan sinkron ulang penuh. Dicek sebelum kursor dikonfirmasi.
- Cek itu saja kalah balapan: cloud yang di-restore melanjutkan nomor dari maksimum lamanya, jadi kalau sudah menomori
  lewat kursor on-prem sebelum on-prem menarik, kursornya diterima dan baris di antaranya terlewat diam-diam (review
  akhir I4). Karena itu `kursor > 0` wajib membawa `tanda` yang sama persis dengan sidik baris log di `urutan = kursor`
  sekarang. Baris itu hilang (di atas garis pembersihan) atau sidiknya beda (restore mengulang nama autoincrement
  dengan `creation` lain) → 417 "Kursor di depan sumber" juga, audit `kursor_tanda`. On-prem berhenti (tahap Berhenti,
  alasan `kursor-di-depan`) sampai tim kita memulihkan.
- `tarik` juga menolak `kursor` di bawah garis pembersihan (417 "Kursor terlalu lama"): `kursor < urutan terendah - 1`,
  atau `kursor > 0` yang barisnya sendiri sudah dibersihkan (tandanya tidak bisa dicek). Baris sesudah kursor itu
  sudah dihapus `bersihkan`, jadi halamannya diam-diam bolong. Terjadi kalau klien baru ditambah sesudah pembersihan
  pertama, atau on-prem di-restore ke kursor lama.
- Pemulihan keduanya (bench, tim kita): di cloud `log.tanda_kursor` (kursor K dan tanda T baris terbaru), lalu
  `log.isi_awal`; di on-prem `salinan.setel_kursor(K, T)` (System Manager, mode salinan, diaudit, menghapus status
  Berhenti). Tarikan berikutnya membawa semua record dari K. Untuk cloud yang di-restore, backup salinan dulu:
  nama RTB yang dipakai ulang oleh timeline baru menimpa record lama di salinan.

**Penjaga endpoint.** Semua lapis wajib lolos. Gagal berarti ditolak. Urutannya dari luar ke dalam:

| Lapis | Di mana | Isi |
| --- | --- | --- |
| 1 | Firewall cloud | Port 443 `replikasi.<domain>` hanya terbuka untuk IP keluar Pertamina |
| 2 | nginx: server block dan file sendiri (bukan file nginx bersama) | Hanya TLS 1.3; `ssl_verify_client on` dengan CA privat kita dan CRL; `allow` IP Pertamina; `location =` persis untuk kelima method di `sumber.METODE`: `tarik`, `ringkasan`, `daftar`, `ambil`, `alokasi` (allowlist, bukan denylist, jadi `oauth2`, `upload_file`, `ping`, dan path lain tidak pernah sampai ke app); `limit_req`; body kecil; timeout pendek |
| 3 | nginx ke app | nginx **menimpa** `X-BPT-Gerbang` (rahasia bersama), `X-BPT-Sertifikat` (`$ssl_client_escaped_cert`), dan `X-BPT-IP` (`$remote_addr`), lalu mengosongkan `X-Forwarded-For`. vhost utama menghapus header `X-BPT-*`, menimpa `X-Forwarded-For` dengan `$remote_addr` (bukan menambah), menolak path replikasi, dan menolak header `Authorization` (browser owner memakai cookie) |
| 4 | App, `auth_hooks` | Jalan di dalam `validate_auth`, setelah API key atau bearer berubah jadi user. (a) Login lewat header `Authorization` (token, bearer, Basic) hanya diterima untuk Administrator/System Manager dan user replikasi di cloud; di salinan (dan mode tak dikenal) ditolak untuk semua, Administrator juga. User lain ditolak (`replikasi.auth.saring_token`), dengan baris audit yang dibatasi satu per user per menit. Ini sekaligus menutup celah §15 nomor 9 di app sekarang. (b) User replikasi hanya boleh memanggil `sumber.METODE` (`tarik`, `ringkasan`, `daftar`, `ambil`, `alokasi`), dinilai dengan `blokir.panggilan()` |
| 5 | Awal setiap fungsi endpoint | `bpt_mode == "sumber"`; gerbang dicek constant-time; SHA-256 sertifikat klien (PEM di-unescape, lalu DER-nya di-hash) harus cocok dengan sidik yang terdaftar **untuk user itu**, jadi API key bocor tanpa sertifikat pasangannya tidak berguna; IP (`X-BPT-IP`) harus ada di jaringan klien itu di `bpt_replikasi_klien`; role `Replikasi BPT`; rate limit sendiri di Redis per sidik sertifikat; parameter divalidasi |
| 0 (2026-11-06) | App, `before_request` (`sumber.saring_gerbang`, tepat setelah `tembolok.pasang`) | Ditambah setelah leak-hunt P4 (R1): Frappe menjalankan field `cmd` dan melanjutkan sesi dari field `sid` (di query atau body) sebelum melihat path, dan sebelum user diketahui, jadi path gerbang yang diizinkan bisa menjalankan method allow_guest sebagai Guest atau method mana pun sebagai user Desk. Request yang membawa `X-BPT-Gerbang`, memakai path gerbang, atau memanggil method `METODE` dengan ejaan apa pun wajib: mode sumber, rahasia gerbang (constant-time; config rusak menolak), tepat path gerbang, tanpa `cmd`, tanpa `sid` atau cookie sesi, sesi Guest, dan `blokir.panggilan()` sama dengan method path itu |

**Catatan 2026-11-06 (P4) untuk lapis 1-3:** lapis 1 di droplet adalah port **8443** `sinkron-bpt.smagri.id` (lihat
catatan di bawah diagram). Lapis 2 tidak jadi "file sendiri": aturan sawit satu file untuk semua domain, jadi bpt
menulis satu wilayah terkelola (`# >>> bpt` ... `# <<< bpt`) di `smagri.conf` bersama plus include di `/etc/nginx/bpt/`,
dan `deploy/droplet/nginx_bpt.py` membuktikan setiap byte milik sawit tetap identik di setiap tulis. "Timeout pendek"
menjadi `proxy_read_timeout 120s` (`ambil` dan `ringkasan` bisa lama; anggaran app sendiri 30 detik). Tiap
`location =` juga dibatasi ke satu method HTTP (`limit_except`: GET untuk `tarik`, `ringkasan`, `daftar`, `ambil`;
POST untuk `alokasi`) dan menolak field query `cmd`/`sid` (404); body tidak terlihat oleh nginx, jadi itu tugas lapis 0.

Alasan lapisan ini, dari kode Frappe yang dipakai:

- Frappe menjalankan semua `before_request` di dalam `init_request`, **sebelum** `validate_auth` mengubah API key atau
  bearer jadi user (`frappe/app.py`). Saat `before_request`, request ber-token masih dianggap Guest. Karena itu
  penjaga lapis 4 harus di `auth_hooks`.
- Login API key (`frappe.auth.validate_api_key_secret`) tidak menerapkan `User.restrict_ip`.
- `frappe.local.request_ip` diambil dari entri pertama `X-Forwarded-For`, yang bisa dipalsukan klien. Jadi IP dicek
  dari header yang ditimpa nginx.
- `frappe.rate_limiter.rate_limit` butuh field form atau IP sebagai identitas, dan IP-nya bisa dipalsukan. Karena itu
  rate limit dibuat sendiri, dengan kunci sidik sertifikat.
- API secret dibandingkan dengan `==` (bukan constant-time). Ini hanya bisa diterima karena lapis 1 sampai 3 dan
  pengikatan sertifikat dites end-to-end di P4.

**OAuth.** Penyedia OAuth bawaan Frappe (`frappe.integrations.oauth2.*`, semuanya `allow_guest`, dengan registrasi
klien dinamis menyala secara default) dimatikan di semua mode:

- `enable_dynamic_client_registration = 0` diatur lewat `ensure_setup` (dan `replikasi.auth._check` membuktikan registrasi ditolak sebagai Guest);
- endpoint-nya diblokir `blokir`. Polanya harus persis `frappe.integrations.oauth2.`, karena modul
  `frappe.integrations.oauth2_logins` dipakai SSO dan tidak boleh ikut terblokir.

BPT tidak pernah menjadi penyedia OAuth. SSO on-prem memakai Social Login Key, yaitu BPT sebagai klien, jadi tidak
terpengaruh.

User replikasi berupa Website User dengan satu role (`Replikasi BPT`), tanpa akses Desk dan tanpa izin DocType apa pun.
API key-nya dibuat khusus (`sumber.buat_klien`), tanpa password sama sekali (spec revisi 2: password acak tanpa
disimpan; efeknya sama, dan lapis 4 menolak sesi cookie user itu). Sidik sertifikat dan IP-nya didaftarkan per user di
satu kunci config `bpt_replikasi_klien` (`{email: {"sidik": [sha256 hex], "ip": [CIDR]}}`), bukan `bpt_replikasi_ip`
datar, karena tiap salinan (pusat, MOR) punya IP sendiri. Error
dibalas generik (kode dan request id); detailnya hanya di log server.

### 6.3 On-prem: pengambil data (`bpt.replikasi.salinan`)

- **Jadwal:** `scheduler_events["cron"]["* * * * *"]`, hanya jalan kalau `bpt_mode == "salinan"`. Ada kunci (lock)
  supaya tidak ada dua putaran bersamaan. Satu putaran dibatasi sekitar 50 detik, dengan batas jumlah halaman.
  `ada_lagi` hanya saran.
- **Klien HTTP:**
  - sertifikat klien dan kuncinya;
  - `verify` hanya ke CA privat kita, bukan CA publik;
  - timeout sambung 10 detik dan baca 60 detik;
  - tanpa redirect dan dengan batas ukuran respons;
  - mendukung proxy HTTPS (CONNECT) kalau jaringan Pertamina mewajibkannya;
  - header `Authorization: token <key>:<secret>`.
- **Kursor milik sendiri.** On-prem menghitung kursornya dari `urutan` terbesar yang benar-benar tersimpan. `urutan`
  yang mundur atau melompat aneh ditolak.
- **Validasi lengkap sebelum menulis.** Ini pertahanan kalau cloud dibobol, karena simpan apa adanya tidak pernah
  menjalankan `validate`:
  - DocType harus ada di `REPLIKA`;
  - field di luar izin dibuang dan dicatat, supaya cloud yang lebih baru tetap kompatibel;
  - tipe dan panjang dicek; nilai Select harus salah satu opsi field-nya di meta lokal;
  - pola `name` per DocType dicek (misal `RTB-\d{7,12}`: seri autoname tumbuh lewat 7 digit), dan nama tidak boleh berisi `` < > " ' & ` ``;
  - `bukti` harus kosong atau berpola `IMG-...jpg`;
  - target Link harus ada di lokal atau datang di halaman yang sama (kalau tidak, halaman ditunda);
  - jumlah baris anak dibatasi;
  - satu pelanggaran membuat satu halaman ditolak utuh, tanpa tulisan setengah jadi, lalu memicu alarm.
- **Simpan apa adanya** (`bpt.replikasi.simpan`):
  - upsert dengan query berparameter, hanya ke tabel dan kolom di `REPLIKA`;
  - baris anak diganti utuh per induk;
  - `creation` dan `modified` dari cloud dipertahankan (invarian yang dites), sedangkan `owner` dan `modified_by`
    diisi user replikasi lokal;
  - kursor ditulis dalam transaksi yang sama, jadi kemajuan bersifat atomik.
- Penyimpanan tidak memanggil controller atau doc_events, karena dua efek samping ini akan salah:
  - `RetestTabung.after_insert` menambah `Tabung LPG.jumlah_retest` dan mengubah status (jadi dobel dan salah);
  - Workstation `on_update` menjalankan `utils.workstation_changed` lalu `catat_downtime` (Downtime Entry dobel), juga
    `peran.ubah`.
- **Ganti nama.** Kedua nama cocok dengan pola. Tidak pernah memakai merge: cloud menolak merge record `REPLIKA` di
  luar mode tunggal (`before_rename`, `log.tolak_gabung`), dan on-prem tetap menolak baris `gabung`. Nama lama yang tidak
  ada di salinan dilewati. Kalau nama baru dipegang baris lain di salinan (cloud menghapus B lalu mengganti A → B di
  antara dua tarikan, atau `cocokkan` sudah menyisipkan B sebelum rename-nya tiba), baris itu diarsipkan dulu (dihitung
  rem arsip), lalu rename jalan; halaman membawa isi B terkini. Rename dijalankan dengan
  `frappe.flags.bpt_replikasi = True` supaya Link lokal ikut berubah.
- **Hapus jadi arsip.** Data yang dihapus di cloud dipindah ke tabel arsip on-prem (isi lengkap, bisa dikembalikan)
  dan keluar dari tampilan. Hapus permanen hanya lewat persetujuan admin Pertamina (A7). Kalau satu putaran akan
  mengarsipkan lebih dari batas (lebih dari 100 baris per halaman, atau total hari itu lebih dari 5 % baris satu
  DocType; sampai 2 baris per hari selalu lolos, supaya satu hapus biasa di skala pilot, misal 1 dari 18 stasiun,
  tidak menghentikan, tapi halaman-halaman kecil tidak bisa mengosongkan tabel kecil; dasar persen = yang lebih kecil antara
  jumlah baris DocType itu yang dicatat pada halaman pertama hari itu, diterapkan atau ditahan, sebelum upsert halaman itu,
  disimpan di `arsip_harian.awal`, dan jumlah barisnya sekarang, jadi upsert tidak bisa menaikkannya), putaran berhenti tanpa
  menerapkan apa pun dan alarm kritis menyala. Keputusan manual: `arsip.setujui(doctype, jumlah)` (bench, System
  Manager, diaudit, hanya untuk berhenti karena rem arsip DocType itu) mengizinkan halaman yang ditahan itu saja
  (kursor dan sidik isi hapus/rename-nya sama) mengarsipkan sampai `jumlah` baris; halaman yang diterapkan
  menghabiskan izinnya.
- **Setelah commit:**
  - bersihkan cache dokumen yang berubah;
  - jalankan `peran.sinkron()` dan `alokasi.sinkron()` kalau ada Plant Floor atau Workstation yang berubah (izin user
    MOR tergantung `Plant Floor.bpt_mor` dan stasiunnya; baris Alokasi Tabung BPT baru atau pindah ikut);
  - panggil `utils.publish(plant_floor)` sekali per BPT yang berubah, supaya BPT Live bergerak.
- **Kalau gagal:** coba lagi dengan jeda bertambah (1, 2, 4, sampai maksimal 15 menit, dengan jitter). Status disimpan
  di Single DocType (misal `Status Replikasi`): sukses terakhir, error terakhir, kursor, jeda, dan jumlah.
- **Kalau koneksi putus:** tidak ada yang berubah di lokal. Badge di BPT Live menunjukkan jam data terakhir, dan alarm
  menyala setelah batas.

### 6.4 Pencocokan (`bpt.replikasi.cocok`)

- `ringkasan` di cloud menghitung jumlah dan **hash isi** (nilai semua field `REPLIKA`, bukan hanya `modified`) per
  partisi. Dengan begitu perubahan tanpa menaikkan `modified` tetap ketahuan. Hash dihitung di MariaDB, sama persis di
  kedua sisi (revisi 3): `BIT_XOR` dari 64 bit pertama `MD5(CONCAT_WS(0x1f, kolom...))` per baris, sehingga urutan baris
  tidak berpengaruh dan tidak ada data yang ditarik ke Python. Partisinya:
  - per (BPT, tanggal) untuk Retest Tabung, dengan baris Jejak dihitung ikut induknya;
  - per ember `CRC32(name) % 64` untuk Tabung LPG;
  - per BPT untuk Workstation;
  - total untuk Plant Floor dan Workstation Type.
- `daftar` mengirim nama dan hash per baris satu partisi; `ambil` mengirim keadaan terkini nama yang diminta (bentuk
  `skema.baca`, paling banyak 500 nama). Baris yang kurang atau beda diambil lewat `ambil` lalu ditulis `simpan`.
- On-prem mencocokkan 35 hari terakhir setiap malam, dan **semua partisi** seminggu sekali. Biayanya diukur di P4.
- Data yang kurang atau berbeda di salinan diperbaiki otomatis (upsert). Data yang **lebih** di salinan tidak pernah
  dihapus otomatis. Data itu dicatat di laporan, memicu alarm, dan diputuskan manual (arsip).
- Kalau cloud tiba-tiba punya jauh lebih sedikit data daripada salinan, itu dianggap tanda gangguan atau serangan,
  bukan alasan memperbaiki. Pencocokan berhenti dan alarm kritis menyala. Ini juga berlaku setelah cloud di-restore
  dari backup lama.

### 6.5 Muat awal

- Sisi cloud: `log.isi_awal()` mencatat semua record yang ada, jadi muat awal cukup lewat `tarik` dari kursor 0.
- Skala pilot: perintah manual (`bench execute bpt.replikasi.salinan.muat_awal`) lewat endpoint yang sama dengan
  halaman lebih besar. Commit per halaman karena pagar 200.000 tulisan Frappe (seperti
  `deploy/droplet/seed_panjang.py`), dan bisa dilanjutkan kalau putus.
- Riwayat besar (skala nasional): file ekspor dari cloud yang dienkripsi dan ditandatangani, dikirim lewat jalur yang
  disetujui, lalu diimpor di on-prem lewat validasi yang sama. Setelah itu sinkron biasa lanjut dari `urutan` yang
  tercatat di file ekspor.

### 6.6 Alokasi: on-prem mendorong ke cloud (revisi 3)

Satu-satunya data yang mengalir balik. Arah koneksi tetap dari dalam Pertamina (tujuan 2), lewat kanal dan penjaga yang
sama dengan `tarik`.

- **Pemilik data.** On-prem. Di cloud, `alokasi_harian` dan `annealing` read-only untuk semua user, termasuk System
  Manager: Property Setter `read_only` di mode sumber (jadi layar tidak pernah memunculkan dialog error), dengan
  `validate` Alokasi Tabung sebagai pagar terakhir kecuali `frappe.flags.bpt_replikasi`. `alokasi.contoh()` ditolak di
  mode sumber. Baris Alokasi tetap dibuat kedua sisi sendiri-sendiri (`alokasi.sinkron`), dengan nama yang sama (nama
  BPT).
- **Yang dikirim** cuma `plant_floor` (BPT-nya), `alokasi_harian`, `annealing`, dan `diubah` (`modified` baris
  on-prem). Cloud mencocokkan baris lewat link `plant_floor`-nya, bukan nama baris (baris BPT yang di-rename tetap
  bernama lama, bisa beda tiap sisi; tugas 11 putaran perbaikan 1). Baris BPT terdaftar tanpa Plant Floor tidak
  dikirim: angkanya tetap di on-prem. `mor` diturunkan tiap sisi dari Plant Floor-nya. `owner`/`modified_by` tidak
  dikirim.
- **Kapan.** Di akhir tiap putaran pengambil data: baris yang `modified`-nya `>=` tanda air terakhir yang diterima
  cloud (`Status Replikasi.alokasi_terkirim`), dan sekali sehari semua baris (menutup kasus cloud di-restore dari
  backup lama). Paling banyak 1000 baris per panggilan.
- **Di cloud** (`sumber.alokasi`, POST, `METODE`): penjaga lapis 1 sampai 5; validasi utuh dulu (versi, jumlah baris,
  `alokasi_harian` bilangan bulat 0 sampai 100.000, `annealing` 0 atau 1, `diubah` datetime yang tidak lebih dari 5
  menit di depan jam server); satu pelanggaran menolak seluruh panggilan. Baris diterapkan hanya kalau `diubah` lebih
  baru dari `Alokasi Tabung.diubah_salinan` yang tersimpan, jadi kiriman ulang atau yang datang terlambat tidak menimpa
  yang lebih baru. Plant Floor yang tidak punya baris di cloud dilewati dan dikembalikan; on-prem menandainya di
  `Status Replikasi.alasan` (`alokasi-tidak-ada`) sampai kiriman penuh berikutnya menemukan semuanya. Respons: jumlah diterima, dilewati, tidak ada.
  Audit satu baris per panggilan.
- Alokasi Tabung tidak di `REPLIKA`, jadi tidak ada log perubahan untuknya di cloud. Tulisan di cloud memakai
  `frappe.db.set_value(..., update_modified=False)` dan masuk `log.TULIS_TERCATAT` dengan alasan itu.

### 6.7 Jalur mesin: mesin BPT → cloud (revisi 3; DIHAPUS 2026-11-17, riwayat)

Mesin di BPT mengirim hasil retest ke cloud. Begitu jadi Retest Tabung di cloud, perubahan itu tercatat di log
(doc_events biasa) dan ikut ditarik on-prem, tanpa kode tambahan di jalur replikasi. Mesin sungguhan belum ada, jadi
API-nya dibangun sekarang dan diuji dengan mesin tiruan.

- **Endpoint:** `bpt.mesin.kirim` (POST, JSON), hanya di mode tunggal dan sumber, dan hanya kalau site config
  `bpt_mesin = 1`. Mode salinan selalu menolak.
- **Akun mesin:** satu Website User per mesin, role `Mesin BPT`, tanpa password dan tanpa Desk, API key dibuat
  `mesin.buat_mesin(plant_floor, nama, keluar)` (pola `sumber.buat_klien`: rotasi = key lama mati, file 0600). BPT-nya
  tersimpan di `User.bpt_mesin_bpt` (permlevel 1). **BPT diambil dari akun, tidak pernah dari isi kiriman**, jadi
  mesin satu BPT tidak bisa menulis data BPT lain.
- **Gerbang token** (`auth.saring_token`): user role `Mesin BPT` hanya boleh memanggil `mesin.METODE`, lewat header
  `token` yang persis `key:secret` miliknya, tanpa sesi cookie. Polanya sama dengan lapis 4b user replikasi.
- **Transport:** hostname sendiri `mesin.<domain>` dengan server block yang hanya meneruskan path endpoint itu, TLS 1.2+,
  `limit_req`, body maksimal 1 MB. vhost utama tetap menolak header `Authorization`. mTLS per mesin dan daftar IP per
  BPT diputuskan saat vendor mesin jelas (§14); kodenya sudah menyediakan daftar IP opsional per mesin.
- **Isi kiriman (versi 1):** `{"versi": 1, "retest": [...]}` (POST JSON), 1 sampai 200 retest, body paling besar
  1 MB. Tiap retest objek datar dengan kunci: `id_mesin` (unik per kejadian di mesin itu, `[A-Za-z0-9._:-]`, 1-64
  karakter), `waktu_baca` (ISO 8601 **wajib dengan zona waktu**, mis. `2026-10-27T08:15:00+07:00`; paling lama 30 hari
  lalu, paling jauh 5 menit ke depan dari jam cloud), `kelas` (`R1`-`R4`), data tabung `kode` (`[A-Za-z0-9][A-Za-z0-9._-]`,
  1-64), `kode_pabrikan`, `no_seri` (ketiganya wajib), `tahun_pembuatan` (1970-tahun ini), `berat_tertulis` (4-6 kg, ikut
  ke Tabung baru dan ke retest), hasil ukur `gas_dibuang` (0-3 kg), `bocor_awal`, `valve_diganti`, `stempel_terbaca`
  (`true`/`false`/0/1), `p1` (1-100) dan `p2` (0-100, `p2 <= p1`; bilangan bulat; keduanya diisi, atau keduanya kosong
  hanya untuk R2 atau `bocor_awal`), `tebal_plat` (0-5 mm), `berat_aktual` (3-7 kg), `tebal_cat` (0-500 µm, bulat),
  `torsi_valve` (0-30 Nm), `kode_stempel`, dan `jejak` (0-18 baris: `langkah` 1-18 unik, `waktu` `HH:MM:SS`, `hasil`,
  `status` `Lulus`/`Gagal`, `bukti` `IMG-<huruf/angka/->.jpg` atau kosong). Tipe JSON harus persis: angka bukan
  string, `true` bukan angka, `35.0` bukan bilangan bulat, NaN/Infinity ditolak. Teks paling panjang 140 tanpa
  `` < > " ' & ` `` dan tanpa karakter kontrol. Hasil ukur yang tidak ada boleh dikosongkan (`null` atau tidak dikirim).
  Kunci `plant_floor` dan `bpt` diabaikan. Kunci lain yang tidak dikenal versi ini ditolak (`field-asing`); versi
  berikut boleh menambah kunci (misal segel per retest).
- **Di cloud:** validasi tipe dan rentang per field; nilai turunan (status, alasan afkir, plat, jalur PAS, berat akhir,
  persen pengembangan, tanggal, retest_ke, source; di jejak `stasiun` dan `sumber`) **tidak diterima dari mesin**
  (`field-turunan`), dihitung controller `RetestTabung.validate` dengan aturan `bpt/rbs.py`. `plant_floor` dari akun,
  `source = "Mesin"`, `retest_ke` dari jumlah retest tabung + 1, nama stasiun Jejak dari Workstation BPT itu. Retest
  diproses urut `waktu_baca` (retest ulang tabung yang sama hari itu dapat `retest_ke` 1 lalu 2), jawaban tetap urut
  kiriman. Tabung LPG dibuat kalau belum ada; tabung yang sudah ada hanya diterima kalau BPT terakhirnya BPT akun ini
  atau statusnya `Beredar` (else `tabung-bpt-lain`), data identitasnya tidak pernah ditimpa, dan link DO BPT lain
  dihapus. Satu retest satu savepoint: retest yang gagal ditolak sendiri tanpa sisa, sisanya tetap masuk.
- **Idempotensi:** `Retest Tabung.id_mesin` unik (`<akun mesin>:<id_mesin>`, `id_mesin` paling panjang 64 karakter). Kiriman ulang yang sama dijawab `sudah`
  dengan nama retest yang ada, tidak dobel (juga kalau dua kiriman sama datang bersamaan). Mesin boleh mengirim ulang
  sampai dapat jawaban. `id_mesin` dibandingkan tanpa beda huruf besar/kecil.
- **Jawaban:** HTTP 200 `{"versi": 1, "id": "<id permintaan>", "hasil": [...]}`, per retest `{"id_mesin", "hasil":
  "baru" | "sudah" | "tolak", "nama" | "alasan"}` (`id_mesin` `null` kalau bentuknya salah). Alasan berupa kode
  pendek, tidak pernah traceback atau isi: `<field>-tipe`, `<field>-rentang`, `<field>-wajib` (misal `p1-rentang`,
  `waktu_baca-tipe`, `kode-wajib`), `field-turunan`, `field-asing`, `kelas-annealing` (R4 di BPT tanpa annealing),
  `langkah-rentang`, `id_mesin-ganda` (sama dua kali dalam satu kiriman), `id_mesin-bentrok` (beda hanya huruf
  besar/kecil dengan yang tersimpan), `tabung-bpt-lain`, `bentrok` (tabrakan bersamaan, kirim ulang), `validasi`.
  Satu kiriman ditolak utuh: 417 "Parameter tidak valid. ID <id>" (bentuk kiriman salah), 429 (batas panggil),
  403 "Ditolak. ID <id>" (gerbang). 417 "Gagal memproses. ID <id>" (galat tak terduga): hanya retest yang sedang
  ditulis yang di-rollback; retest sebelumnya sudah di-commit satu per satu dan tetap tersimpan, kirim ulang menjawab
  `sudah` untuk mereka. Deadlock dicoba ulang per retest (`TRIES` 4 percobaan), lalu `bentrok`. Baris audit `galat`
  memuat `baru=<n>` (yang sudah tersimpan) dan kodenya (nama kelas, atau `indeks` untuk MariaDB 1176: indeks belum
  dibuat migrate).
- **Batas:** rate limit Redis per akun mesin (`BATAS_PANGGIL_MESIN` 60 per 60 detik, config
  `bpt_mesin_batas_panggil`) sebelum apa pun ditulis, audit satu baris per kiriman di `logs/bpt.mesin.log` (akun,
  BPT, jumlah per hasil, durasi; tidak pernah isi retest).
- **Mesin tiruan:** `tools/mesin_tiruan.py`, Python standar tanpa dependensi, membaca file `key:secret`, membangkitkan
  retest contoh dengan sebaran seperti `seed_demo`, mengirim sekali atau terus-menerus dengan jeda, dan mengirim ulang
  sebagian kiriman untuk membuktikan idempotensi.
- **Uji ujung ke ujung:** mesin tiruan → site cloud → pengambil data → site on-prem; retest baru harus muncul di on-prem
  dalam satu putaran, lalu Alokasi yang diubah di on-prem muncul di cloud.

## 7. Mode salinan: yang berubah di aplikasi on-prem

- DocType di `REPLIKA` read-only untuk semua user, termasuk Administrator:
  - di server, doc_events `before_insert`, `before_validate`, `validate`, `on_update`, `on_trash`, dan `before_rename` menolak
    kecuali `frappe.flags.bpt_replikasi` (`on_update` menutup `flags.ignore_validate`; `before_validate` dan File yang
    menempel ke baris REPLIKA menutup lampiran, yang mengubah baris lewat `is_private`);
  - di klien, form dikunci (`frm.disable_form()`) tanpa tombol New, Save, Delete, Rename, atau Import. Dengan begitu
    tidak ada dialog error di layar yang dipakai.
- Yang dimatikan:
  - `seed_demo` (ditolak) dan `stok.tutup_kemarin` (dilewati);
  - layar stok dan DO (`blokir.SALINAN_TUTUP`: Delivery Note, Stock Entry, Warehouse, Customer, Item, Bin, Stock Ledger Entry);
  - laporan stok Stock Projected Qty dan Stock Ledger (`blokir.SALINAN_LAPORAN`: tabel yang dibaca tidak pernah ditarik, jadi selalu kosong), ikon Stock dan Users serta sidebar Stock (`SALINAN_IKON`; ikon Users bentrok dengan "Pengguna" milik Admin Pertamina). Tautan sidebar ke target tertutup dan Section Break kosong dibuang di semua mode (`_tanpa_tertutup`);
  - Asisten: flag di boot menyembunyikan tombolnya, dan setiap endpoint-nya menolak. Diputuskan revisi 3: Pertamina
    tidak memakai Asisten di on-prem (menyalakannya butuh egress ke API Anthropic di luar `replikasi.<domain>`, data
    Pertamina ke luar negeri, T17). Owner di cloud tetap punya Asisten sesuai paketnya;
  - penyedia OAuth (semua mode, §6.2) dan pendaftaran user (`blokir.SALINAN_METODE`: `sign_up`; `setup._tanpa_daftar` mematikan
    `disable_signup` di Website Settings supaya login SSO tidak membuat Website User).
- Task 13 harus menjalankan crawl layar yang dipakai sebagai Pertamina, MOR, dan Administrator di salinan sungguhan: tautan ke
  Item, Customer, Warehouse, dan Delivery Note yang kini diblokir tidak boleh menampilkan "not found" atau dialog.
  Dijalankan 2026-10-27 (`tools/e2e_salinan.sh crawl <folder>`, `desk_crawl.mjs` dengan `CRAWL_SITE`): Pertamina dan MOR bersih;
  Administrator menemukan dialog di Beranda (pintasan Stock Entry dan Delivery Note), diperbaiki `blokir.beranda`.
- `bpt_mode` yang tidak dikenal membuat `migrate` gagal (`pastikan_mode`, pertama di `setup.ensure_setup`). Saat runtime, nilai
  tak kosong yang tak dikenal dianggap salinan oleh semua pagar (`salinan_atau_asing()`, fail closed); endpoint sumber, penarik,
  rekonsiliasi, dan dorong Alokasi tetap mati.
- `bpt_buka_semua` tidak berlaku di mode sumber dan salinan: `boot` mengabaikannya dan `_check` gagal kalau diisi.
- `allow_error_traceback = 0` di semua mode (bawaan Frappe 1, yang menampilkan traceback ke user Desk saat error 500).
- `enable_telemetry = 0` di semua mode (diatur `ensure_setup`; `replikasi.auth._check` meng-assert-nya): dengan `FRAPPE_SENTRY_DSN` terpasang, telemetri akan mengirim body request dan header gerbang `X-BPT-*`.
- `setup._siapkan_perusahaan` (dari `ensure_setup`): di mode salinan, gudang (`stok.ensure_masters`) hanya untuk
  company default, bukan untuk company tiap Plant Floor BPT.
  Tanpa itu `migrate` on-prem gagal, karena company BPT tidak disalin.
- `bpt_mode` diisi sebelum `install-app bpt`, karena `after_install` juga menjalankan `ensure_setup`.
- User hanya Pertamina, Pertamina MOR, dan Admin Pertamina (§7.1). Akun owner atau operator tidak bisa dibuat atau
  login di on-prem.
- BPT Live menampilkan badge "Data per HH:MM" dan peringatan kalau jeda lebih dari 10 menit. Badge dipasang di
  `bpt_live.bundle.js`; `twin.js` dibuat generator, jadi jangan diedit tangan.
- Pemisahan hak tulis di tingkat database dievaluasi di P5: user DB aplikasi tanpa INSERT, UPDATE, dan DELETE di tabel
  `REPLIKA`, dan user DB terpisah untuk pengambil data. Ini tidak sederhana karena Frappe memakai satu koneksi per site
  dan `rename_doc` menulis lewat koneksi itu. Builder memutuskannya setelah spike.

### 7.1 Akun dan manajemen user (revisi 3)

Daftar role per server (dicatat 2026-10-29). Tiap server mengatur akunnya sendiri; cloud tidak bisa membuat akun
on-prem dan sebaliknya.

Developer (Abel 2026-10-29): tidak ada role baru dan Administrator tidak dipakai sehari-hari. Tiap developer punya
akun pribadi dengan role System Manager di masing-masing server (sekarang satu developer, jadi satu akun di cloud dan
satu di on-prem, dibuat saat server dipasang). Administrator hanya untuk darurat (akun developer terkunci, HP OTP
hilang). Akun developer di cloud juga memakai 2FA. Email akun developer: `marcoabel25@gmail.com` (Abel 2026-10-29).

Urutan akun saat server pertama kali dipasang (Abel 2026-10-29):

Sekarang satu perintah per server (`bpt/pasang.py`, dibungkus `tools/pasang_server.sh`; variabel ada di kepala skripnya).
Tiap langkah membaca keadaan dulu: yang sudah ada dilewati ("sudah"), tidak ada sandi, kunci OTP, atau kunci API baru, dan
akun yang bukan hasil langkah itu ditolak, tidak diambil alih. Sandi Administrator dan developer diketik di langkah terakhir (`pasang.sandi_akhir`, Abel 2026-10-31: prompt tersembunyi, bukan variabel, tidak disimpan; yang belum diketik dicetak BELUM dengan exit 3, developer belum bisa masuk sampai dijalankan ulang dari terminal). Rahasia (sandi sementara, kunci OTP Administrator dan developer)
ditampilkan sekali, ke terminal atau ke berkas `SANDI_KE` (0600), tidak pernah ke pipa.

- **Cloud:** `make setup-cloud SITE=<site> DEV_EMAIL=<email developer> [PEMILIK=<csv>]`. Mengatur `bpt_mode sumber`, migrate,
  mengisi log perubahan sekali untuk data yang sudah ada, mendaftarkan OTP Administrator (`akun.reset_otp`), membuat akun
  developer (System Manager), akun owner tiap perusahaan dari CSV (`company,bpt,email[,nama]`; boleh kosong di run pertama
  karena BPT dibuat di Desk dulu), dan akun replikasi (`sumber.buat_klien`, tokennya ke `TOKEN_KE`). Owner membuat operatornya
  sendiri di layar Pengguna (§7.2 B).
- **On-prem:** `make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email>`. Mengatur `bpt_mode salinan` (ditolak di
  site yang sudah berisi data BPT), migrate, menulis konfigurasi klien replikasi (`bpt_salinan_*`), membuat akun developer
  dan Admin Pertamina pertama (`akun.buat_admin`). Admin Pertamina membuat akun Pertamina lainnya di layar Pengguna.
- Email developer adalah argumen `DEV_EMAIL`, tanpa nilai bawaan (contoh: `marcoabel25@gmail.com`). Sandi sementara (owner dan Admin Pertamina pertama) berlaku
  24 jam; yang baru lewat `akun.reset_otp`. Sertifikat dan gerbang (`bpt_replikasi_gerbang`, `bpt_replikasi_klien`) tetap P4.

| Server | Role | Siapa | Bisa apa |
| --- | --- | --- | --- |
| Cloud | Administrator / System Manager | tim kita | akses penuh, bikin akun owner dan operator |
| Cloud | Pemilik BPT | owner bengkel | semua BPT milik perusahaannya |
| Cloud | BPT User | operator | satu BPT |
| Cloud | Paket Max | tambahan owner/operator paket Max | twin, stasiun, stok, DO, Asisten |
| Cloud | PC BPT (dulu Mesin BPT) | akun PC di bengkel | hanya `lapor` dan `perpanjang` lewat token; kirim retest (`mesin.kirim`) dihapus 2026-11-17 |
| On-prem | Administrator | tim kita | akses penuh, wajib OTP |
| On-prem | Pertamina | orang Pertamina | semua BPT |
| On-prem | Pertamina MOR | orang Pertamina wilayah | BPT di satu MOR |
| On-prem | Admin Pertamina | admin Pertamina | juga Pertamina; kelola akun Pertamina di layar Pengguna |

- **Akun Pertamina hanya di on-prem.** Di mode sumber, user yang memegang role Pertamina, Pertamina MOR, atau Admin
  Pertamina tidak bisa disimpan (`validate` User) dan tidak bisa login (`on_session_creation`), dan user demo Pertamina
  (`pertamina`, `mor3`) tidak dibuat. Di mode salinan kebalikannya untuk Pemilik BPT, BPT User, dan Paket Max.
- **Admin Pertamina** (role baru, hanya bermakna di mode salinan; juga memegang role Pertamina, jadi membaca semua BPT) mengatur user Pertamina lewat satu layar sendiri,
  Page `pengguna-pertamina`, bukan form User Frappe. Isinya: daftar user, buat/ubah (nama, email, peran Pertamina atau
  Pertamina MOR atau Admin Pertamina, MOR untuk user MOR, aktif/nonaktif), sandi sementara, dan reset 2FA.
  - Admin Pertamina **bukan** System Manager: System Manager lolos semua pagar (`peran._bebas`). Method layar itu
    (`bpt.replikasi.akun.*`) mengecek role Admin Pertamina, hanya menyentuh user yang semua role BPT-nya termasuk tiga
    role di atas, tidak pernah Administrator, System Manager, atau user replikasi, dan tidak bisa menonaktifkan dirinya
    sendiri.
  - Sandi sementara dibangkitkan server (acak, 16 karakter), ditampilkan sekali ke admin, tidak disimpan polos, dan user
    wajib menggantinya saat login pertama. Diputuskan (R10-a): bukan `force_user_to_reset_password` Frappe, tapi penanda
    di server plus gerbang `before_request` (`akun.tolak_sesi`) yang menolak semua request selain ganti sandi; kedaluwarsa 24 jam.
  - Tiap perubahan dicatat satu baris JSON di `logs/bpt.akun.log` (siapa, aksi, target, field yang berubah; tanpa
    sandi), selain Version Frappe di User.
  - Admin Pertamina pertama dibuat tim kita lewat perintah server `bpt.replikasi.akun.buat_admin(email)`.
- **2FA wajib** di mode salinan untuk tiga role itu: `ensure_setup` menyalakan 2FA Frappe (metode OTP App) dan
  `two_factor_auth` di role `All`, jadi System Manager dan semua user desk ikut kena (Administrator juga kena: Abel 2026-10-29, `akun._2fa_admin` membatalkan pengecualian Frappe di salinan; semua akun daftar OTP lewat QR di layar login pertama kali, `akun._qr_login`, tanpa email; HP Administrator hilang: `akun.reset_otp_admin` di bench). Login password tetap ada (tidak lagi `disable_user_pass_login`), dengan aturan password
  Frappe dan kunci setelah gagal login. Administrator darurat lewat konsol server.
- **SSO nanti.** Begitu IT Pertamina siap: Social Login Key Frappe (OIDC) atau LDAP Settings, role dan `bpt_mor`
  dipetakan dari grup, lalu login password dimatikan. Layar `pengguna-pertamina` tetap dipakai untuk peran dan MOR.

### 7.2 Akun di cloud: 2FA dan layar Pengguna owner (revisi 4, Abel 2026-10-29)

Abel minta dua hal sekaligus ("langsung kerjain semua"), dikerjakan di branch ini sebelum PR #6 siap review. Rinciannya
keputusan Claude (boleh dikoreksi), kecuali yang ditandai Abel.

#### Tujuan

- Cloud sama ketatnya dengan on-prem soal login: tiap akun yang login ke Desk di cloud wajib OTP.
- Owner bisa mengurus operator bengkelnya sendiri tanpa menunggu tim kita (Abel: "oke kita buat").

#### Bukan tujuan

- Owner tidak bisa membuat owner lain, akun mesin, atau akun Pertamina. Owner baru dan akun mesin tetap dibuat tim kita.
- Akun on-prem tidak bisa dibuat dari cloud, juga oleh developer (Abel setuju 2026-10-29: cloud dibobol tidak boleh
  berarti on-prem ikut terbuka).
- Mode `tunggal` (demo `demo-bpt.smagri.id`) tidak berubah: tanpa 2FA wajib, tanpa layar baru.

#### Anti-tujuan

- Owner bisa menyentuh akun di luar operator perusahaannya sendiri (operator BPT lain, owner, Administrator, System
  Manager, mesin, user replikasi), lewat layar maupun method-nya langsung.
- Akun mesin atau user replikasi ikut kena OTP sehingga jalur token mati.
- Ada pintu samping yang membuat sesi di cloud tanpa OTP (reset key, login lewat email, OAuth, impersonate).

#### A. 2FA wajib di cloud (mode sumber)

- Aturan yang sama dengan salinan (§7.1): 2FA Frappe metode OTP App, `two_factor_auth` di role `All`, Administrator
  ikut (pengecualian Frappe dibatalkan), daftar OTP lewat QR di /login saat login pertama (tanpa email), pintu samping
  ditutup (`cek_login` hanya menerima sesi dari POST login yang lolos OTP), sesi lama diakhiri saat 2FA baru dinyalakan.
  Intinya: yang sekarang berlaku untuk "salinan" berlaku untuk "salinan atau sumber" (dan mode tak dikenal, fail closed).
- Token: akun mesin dan user replikasi masuk lewat token, bukan sesi, jadi tidak kena OTP. Token Administrator,
  System Manager dan user Desk lain ditolak di cloud (keputusan R3: token melewati OTP), jadi `auth.saring_token`
  di mode sumber hanya menerima user replikasi dan akun mesin; di tunggal admin tetap boleh pakai token.
- HP hilang: owner me-reset 2FA operatornya di layar Pengguna; owner dan developer di-reset tim kita lewat bench
  (perintah reset OTP yang sekarang khusus Administrator dijadikan umum untuk user mana pun, bench saja).
- Akun developer (§7.1) cukup akun System Manager biasa, ikut aturan ini. Dibuat tim kita di Desk saat server dipasang
  ("Send Welcome Email" mati), sandinya diketik di akhir `make setup-*` (`pasang.sandi_akhir`, Abel 2026-10-31); OTP-nya didaftarkan dari bench (`akun.daftar_otp_bench`) di kedua server; `akun.reset_otp` hanya untuk pemulihan. Email-nya tetap
  pakai domain milik tim kita (bukan domain orang lain seperti `developer.com`): reset sandi lewat email ditolak di
  cloud, tapi email lain dari Frappe (notifikasi, undangan) tetap sampai ke pemilik domain itu.

#### B. Layar Pengguna untuk owner (mode sumber)

- Page baru, mirip `pengguna-pertamina` (sama gaya, sama alur), untuk role Pemilik BPT. Ikon desktop "Pengguna" untuk
  role itu, hanya di mode sumber (pola yang sama dengan ikon Pengguna salinan dan `blokir.py`).
- Yang dikelola: hanya user yang semua role BPT-nya `BPT User` (dan `Paket Max`, yang diatur otomatis oleh
  `peran.atur` dari paket perusahaan), dan yang BPT-nya milik perusahaan owner itu. Selain itu ditolak dengan satu teks
  yang sama.
- Isi: daftar operator perusahaan owner (nama, email, BPT, aktif, status OTP), buat operator baru (nama, email, BPT
  dari daftar BPT perusahaannya), ubah nama/BPT, aktif/nonaktif, sandi sementara (ditampilkan sekali, juga langsung
  saat akun dibuat), reset 2FA.
- Scope operator dipasang lewat `peran.atur(user, company, plant_floor)`, sama dengan seed. Role yang diberi hanya
  BPT User; Paket Max mengikuti paket.
- Sandi sementara dan gerbangnya memakai mesin yang sama dengan `pengguna-pertamina` (penanda di server, gerbang
  `tolak_sesi`, kedaluwarsa 24 jam), audit satu baris JSON per aksi di `logs/bpt.akun.log` (tanpa sandi).
- Owner tidak bisa menonaktifkan dirinya sendiri (dia bukan target: dia Pemilik BPT).

**Dibangun (2026-10-29), nama yang dipilih:** page `pengguna-bengkel` (halaman owner, ikon Pengguna yang sama, `blokir.HALAMAN_MODE`), modul `bpt/replikasi/akun_pemilik.py` dengan `daftar`, `simpan_user(email, nama, plant_floor, aktif)`, `sandi_sementara`, `reset_2fa`; mesin sandi sementara dan audit dipakai bersama dari `akun.py`. Perintah reset OTP umum: `akun.reset_otp(email="Administrator")` (bench; `reset_otp_admin` jadi pembungkus). Penerbit OTP per mode (`akun.PENERBIT_OTP`): "PERTA PAS" di salinan, "PERTA PAS Cloud" di cloud. Tambahan dari review keamanan: akun buatan owner ditandai `User.bpt_dibuat_pemilik` dan tetap operator perusahaan itu selamanya; batas per owner per jam (10 akun baru, 10 sandi sementara/reset 2FA); QR di cloud hanya untuk akun dengan sandi sementara segar, Administrator daftar dari bench saja; token Administrator, System Manager dan user Desk lain ditolak di cloud (hanya user replikasi dan akun mesin yang pakai token); `bpt_sesi_bench` (flag bench, tidak bisa diset request) melewati OTP untuk crawl. Temuan N1 (review keamanan): lupa
sandi Frappe dan link reset ditolak di cloud dan salinan (`akun.lupa_sandi`, `akun.perbarui_sandi`; /login menjawab
di tombolnya "Reset sandi sendiri tidak tersedia. Hubungi admin akun Anda.", sama untuk tiap alamat), dan sandi
sementara diikat ke hash sandi yang tersimpan (`akun.ikat_sandi`): sandi yang diganti lewat jalan lain tidak
memunculkan QR. Urutan onboarding: BPT dulu, baru owner-nya. Cek: `akun_pemilik._check`, cek 9 di `e2e_salinan.sh`. Panduan tes manual: `docs/panduan-tes-hybrid.md` bagian 11.

**Diserahkan ke builder**: nama page dan method, cara berbagi kode dengan layar Admin Pertamina, nama perintah reset
OTP umum, check mana yang perlu diubah karena login cloud kini butuh OTP (`e2e_salinan.sh`, `tools/*` yang login ke
`cloud.localhost`).

## 8. Ancaman dan pengendalian

| # | Ancaman | Pengendalian | Dites di |
| --- | --- | --- | --- |
| T1 | Orang dari internet mencuri data lewat endpoint | Lapis 1 sampai 5 di §6.2 | P4: tanpa sertifikat, CA lain, IP lain, tanpa token, token user biasa, path di luar allowlist |
| T2 | Akun owner atau operator dibobol | 2FA wajib (TOTP), aturan password, kunci setelah gagal login (berbasis IP asli, §15 nomor 5), sesi kedaluwarsa; isolasi antar-BPT (`peran`) tetap | P5, `peran._check`, leak-hunter |
| T3 | Owner atau operator nakal menembus isolasi antar-BPT lewat token atau OAuth | Lapis 4(a): header `Authorization` cuma buat admin atau user replikasi; lapis 4b (dibangun di P2): user replikasi cuma boleh `sumber.METODE`, lewat token persis `key:secret` miliknya, tanpa sesi cookie; penyedia OAuth mati; vhost utama menolak header `Authorization` | P1, P2 (request asli lewat `frappe.app.application`: `replikasi.auth._check`, `replikasi.sumber._check`) |
| T4 | API key replikasi bocor | Tidak berguna tanpa sertifikat pasangannya, IP, dan gerbang; bisa dicabut terpisah | P4 |
| T5 | Server Pertamina dibobol (sertifikat dan kunci dicuri) | Hanya bisa membaca data operasional; tidak berguna dari IP lain; pencabutan: daftar sidik di config app jadi sumber utama dan berlaku instan, CRL nginx jadi cadangan, API key dimatikan; umur sertifikat 365 hari (sejak 2026-11-07; CRL juga 365 hari) | P4 (diukur berapa menit), runbook |
| T6 | Cloud dibobol lalu mengirim data jahat ke Pertamina | Validasi lengkap di on-prem (§6.3); rename tanpa merge; tidak ada eksekusi kode dari data; tidak bisa menulis User atau role | P3, P4 |
| T7 | Cloud dibobol atau rusak lalu menghapus salinan | Hapus jadi arsip; batas per putaran; berhenti kalau data cloud anjlok; pencocokan tidak pernah menghapus | P3, P4 |
| T8 | Penyadapan, atau proxy dengan SSL inspection | On-prem hanya percaya CA privat kita, jadi gagal tertutup dan memicu alarm; minta pengecualian domain | P4 |
| T9 | Pemalsuan header | Server block replikasi terpisah; vhost utama menghapus `X-BPT-*`; gerbang rahasia constant-time | P4 (lewat nginx asli) |
| T10 | Pemalsuan IP lewat `X-Forwarded-For` | App memakai `X-BPT-IP`; `X-Forwarded-For` dikosongkan di replikasi dan ditimpa di vhost utama | P4 |
| T11 | Banjir request (DoS) | `limit_req` nginx, rate limit per sertifikat, batas halaman, timeout query; pengambil data mundur bertahap | P4 |
| T12 | Kursor dimanipulasi atau respons diputar ulang | Kursor dihitung on-prem sendiri; `urutan` harus naik; batas halaman; opsional respons ditandatangani dengan nonce (§14) | P3, P4 |
| T13 | Rantai pasok image | cosign (keyless, OIDC GitHub), SBOM, dan trivy (gagal kalau ada CRITICAL) di CI; base image sudah dikunci digest; on-prem memverifikasi tanda tangan sebelum deploy | P5 |
| T14 | Rantai pasok dependensi Python dan JS | Versi dikunci; pip-audit atau osv-scanner dan `npm audit` sebagai gerbang CI | P5 |
| T15 | Rahasia bocor | Tidak disimpan di git atau site_config polos, tapi di file Docker secret 0400 (dimuat lewat hook `extra_config` Frappe); gitleaks di CI; rotasi terjadwal | P5 |
| T16 | Data diam-diam berbeda | Pencocokan dengan hash isi dan alarm | P3, P4 |
| T17 | Data keluar negeri lewat Asisten | Asisten mati di on-prem; di cloud tetap dengan empat kuncinya | P3 (Sudah, 67d6add) |
| T18 | XSS tersimpan dari nama stasiun atau BPT | **Sudah:** `utils.nama_aman` (`validate` + `before_rename`) menolak `` < > " ' & ` `` di nama Workstation/Plant Floor/Workstation Type, jadi titik `twin.js` yang belum di-escape (`where()`, `cylStatus()`) aman. On-prem menolak lagi saat impor. Nama lama dipindai `utils.nama_tidak_aman` (dicek di `utils._check`); escape di `bpt_live.bundle.js` belum | P1 (sudah) |
| T19 | Log atau ekspor membocorkan data atau menyuntik formula | Log hanya berisi jumlah, nama dokumen, dan durasi; ekspor menetralkan awalan `= + - @` | P1, P6 |
| T20 | Orang dalam di sisi cloud (admin kita) | Hak minimal, akun admin terpisah dengan MFA di server, audit log | P5, P7 |
| T21 | Traceback membocorkan isi sistem | `allow_error_traceback = 0` dan `enable_telemetry = 0` (diatur `ensure_setup`; `replikasi.auth._check` meng-assert keduanya) | P1 |
| T22 | Pintu darurat `bpt_buka_semua` dibuka | Tidak berlaku di mode sumber dan salinan, dan `_check` gagal kalau diisi | P1 |
| T23 | Pengambil data rusak menulis sampah ke salinan | Validasi §6.3, kursor milik sendiri, pencocokan | P3 |
| T24 | Token mesin bocor, atau mesin satu BPT menulis data BPT lain | BPT dari akun, bukan dari kiriman; token hanya untuk `mesin.METODE`; nilai turunan dihitung server; rate limit; rotasi lewat `buat_mesin`; daftar IP opsional per mesin | Rencana mesin |
| T25 | Kiriman Alokasi dari on-prem dipalsukan atau diputar ulang | Penjaga lapis 1 sampai 5 (mTLS, sidik per user); validasi utuh; `diubah` harus lebih baru dari yang tersimpan; hanya dua field | P3 |
| T26 | Admin Pertamina menaikkan haknya sendiri atau mengambil alih akun lain | Layar sendiri, bukan form User; hanya tiga role Pertamina; tidak menyentuh Administrator, System Manager, user replikasi; audit `bpt.akun` | P3 |
| T27 | Akun Pertamina dibuat di cloud | `validate` User dan `on_session_creation` menolak role Pertamina di mode sumber; user demo Pertamina tidak dibuat | P3 |

## 9. Infrastruktur

### Cloud

- Provider dengan region Indonesia (dipilih nanti), di server sendiri, tidak menumpang droplet sawit.
- nginx host dengan vhost utama (untuk owner) dan server block replikasi di file sendiri.
  - Replikasi DNS-only, tidak lewat proxy Cloudflare. Kalau lewat Cloudflare, TLS diputus di Cloudflare dan
    sertifikat klien tidak sampai ke server kita.
  - Sertifikat server replikasi diterbitkan CA privat kita.
  - vhost utama menimpa `X-Forwarded-For` dengan `$remote_addr`. Demo sekarang menambahkan
    (`$proxy_add_x_forwarded_for`), jadi IP yang dipakai pelacak gagal-login Frappe bisa dipalsukan.
- Header keamanan di vhost utama: HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, dan
  `Permissions-Policy`. CSP dimulai dari mode report-only, karena Desk punya skrip inline. Karena CSP tidak menahan
  apa-apa, XSS harus diselesaikan di data dan tampilan (T18). Server block replikasi memakai `default-src 'none'` dan
  tanpa cookie.
- Backup terenkripsi (`encrypt_backup` Frappe, kuncinya di brankas rahasia), salinan disimpan di luar server, dan
  restore diuji bulanan.

### CA privat

- Root disimpan offline. Intermediate menerbitkan sertifikat server replikasi dan sertifikat klien Pertamina.
- Umur sertifikat 365 hari (90 sampai 2026-11-06; Abel 2026-11-07: cukup diperpanjang setahun sekali). Rotasi memakai
  masa tumpang (dua sidik diizinkan sementara).
  Catatan 2026-11-07 (Abel): CRL juga 365 hari; pencabutan tetap instan lewat daftar sidik di config app.
- Pencabutan: daftar sidik di config app adalah sumber utama dan berlaku instan. CRL di nginx cadangan, dengan jadwal
  pembaruan yang tertulis di runbook.

### On-prem

- Host Docker (Ubuntu LTS yang dikeraskan) dengan stack yang sama seperti cloud dan `bpt_mode = salinan`. MariaDB dan
  Redis hanya bisa diakses dari dalam.
- HTTPS intranet memakai sertifikat dari CA internal Pertamina.
- Egress ke `replikasi.<domain>:443`, ditambah registry image (atau image dikirim sebagai file bertanda tangan).
  (Catatan 2026-11-06: di droplet demo `sinkron-bpt.smagri.id:8443`, lihat catatan di bawah diagram §4.)
- NTP wajib dari sumber internal yang terpercaya, karena validitas sertifikat bergantung pada jam. Lompatan jam memicu
  alarm.
- Backup mengikuti kebijakan Pertamina, termasuk arsip. Data aktif juga bisa dibangun ulang dari cloud lewat muat awal.
- Akses maintenance tim kita lewat VPN Pertamina dengan MFA, dan sesinya terekam.

### Update versi

- CI membangun dan menandatangani image. Cloud di-update dulu (protokolnya kompatibel mundur satu versi). Setelah itu
  on-prem memverifikasi tanda tangan, pull, lalu migrate.
- On-prem menolak versi protokol yang tidak dikenal (gagal tertutup dan memicu alarm).

## 10. Operasional dan pemantauan

- Alarm menyala kalau:
  - jeda lebih dari 10 menit (peringatan) atau 60 menit (kritis);
  - gagal 3 kali berturut-turut;
  - pencocokan memperbaiki data atau menemukan data lebih di salinan;
  - batas arsip per putaran tercapai, atau data cloud anjlok;
  - sertifikat tinggal kurang dari 30 hari;
  - jam server melompat;
  - ada lonjakan penolakan di cloud (tanda serangan).
- Log JSON per putaran (request id, sidik klien, jumlah, durasi, hasil) di kedua sisi, bisa dikirim lewat syslog ke
  SIEM Pertamina.
- Runbook: pasang on-prem, rotasi sertifikat dan token, cabut akses darurat, sinkron ulang penuh, persetujuan arsip,
  restore, dan tanggap insiden.

## 11. Pengujian dan uji keamanan

- Setiap modul baru punya `_check`, termasuk setiap celah di §15, supaya tidak kambuh. Kebanyakan di-rollback;
  `replikasi.auth._check` wajib commit (request WSGI buka koneksi sendiri), jadi bikin user buangan dan hapus lagi di `finally`.
- **Uji autentikasi memakai request HTTP asli** lewat `frappe.app.application` atau server yang jalan, bukan memanggil
  hook langsung. `_check` yang ada sekarang memanggil hook langsung (misal `peran._check`), jadi tidak bisa menangkap
  masalah urutan seperti §15 nomor 9.
- **Simulasi lokal (P4):** docker compose berisi site cloud, site on-prem, nginx dengan server block mTLS dan CA uji,
  plus klien "nakal". Skenarionya:
  - muat awal dan sinkron biasa;
  - hapus (jadi arsip) dan ganti nama, termasuk rename jahat ke nama yang sudah ada;
  - DO dikirim lalu dibatalkan;
  - koneksi putus lalu lanjut;
  - pencocokan memperbaiki selisih, dan berhenti saat data cloud anjlok;
  - header dan `X-Forwarded-For` palsu lewat vhost utama dan vhost replikasi;
  - path di luar allowlist (termasuk `oauth2`) ditolak nginx;
  - versi protokol berbeda;
  - sertifikat kedaluwarsa atau dicabut (diukur berapa menit sampai ditolak);
  - sidik SHA-256 dari pasangan sertifikat uji yang sudah diketahui;
  - uji beban skala pilot dan proyeksi 600 BPT.
- Pemeriksaan lama tetap hijau di mode tunggal dan di dua mode baru: `peran._check`, `blokir._check`, `asisten._check`,
  `pengiriman._check`, `cetak._check`, `setup._check_seed`, `/run-checks`, dan crawl Desk per role.
- Alat uji. Di laptop ini baru ada nmap dan docker, sisanya perlu dipasang:
  - semgrep dan bandit (kode);
  - pip-audit atau osv-scanner dan `npm audit` (dependensi);
  - gitleaks (rahasia);
  - trivy dan syft (image dan SBOM);
  - testssl.sh (konfigurasi TLS server block replikasi);
  - OWASP ZAP baseline dan API scan dengan login, ke simulasi lokal;
  - nmap (port yang terbuka);
  - review dari Claude: agen `leak-hunter`, `/security-review`, dan `/code-review`.
- Uji hanya ke sistem milik kita: simulasi lokal dan server kita sendiri. Droplet smagri adalah server produksi sawit,
  jadi tidak dipindai tanpa koordinasi.
- Pentest pihak ketiga bersertifikat dilakukan sebelum go-live. Hasil uji kita jadi bahan awal dan lingkupnya.

## 12. Tahapan (dicicil, semua mati secara default)

| Tahap | Isi | Bergantung jawaban Pertamina? |
| --- | --- | --- |
| P0 | Desain ini dan rencana kerja | Tidak |
| P1 (selesai) | Perbaikan keamanan app sekarang (§15 nomor 7, 9, 10, 11, 12, 13) dan fondasi: tabel `REPLIKA`, simpan apa adanya, `_pindah` menaikkan `modified` (pencatatannya di P2) | Tidak |
| P2 (selesai) | Log perubahan dan pengurut, isi awal, pembersihan, endpoint sumber `tarik`, penjaga lapis 4 dan 5, audit log (`ringkasan`/`daftar` pindah ke P3) | Sedikit (terbuang kalau A1 salah) |
| P3 | Mode salinan: pengambil data, validasi lengkap, arsip, read-only, badge, pencocokan (`ringkasan`/`daftar`/`ambil`), Downtime Entry keluar dari `REPLIKA`, Asisten mati, akun Pertamina hanya on-prem + Admin Pertamina + 2FA, dorong Alokasi (§6.6) | Ya (A1, A7) |
| PM | Jalur mesin (§6.7): `bpt.mesin.kirim`, akun mesin, mesin tiruan, uji ujung ke ujung bersama P3. Bisa dikerjakan sejajar P3 kecuali uji ujung ke ujungnya | Tidak (A8 menentukan bentuk akhir) |
| P4 | Simulasi lokal 2 site, nginx mTLS, uji negatif dan uji beban end-to-end | Tidak |
| P5 | Pengerasan: 2FA, header, TLS, `X-Forwarded-For`, cosign, SBOM, trivy, dependensi, kontainer, backup terenkripsi, spike hak tulis database | Tidak |
| P6 | Uji keamanan dengan alat di §11, leak-hunter, security-review; bereskan temuan; dokumen lingkup pentest | Tidak |
| P7 | Runbook, alarm, format log SIEM, daftar kebutuhan ke Pertamina | Sebagian (A3) |
| P8 | Setelah deal: pilih provider, siapkan server, SSO, pentest pihak ketiga, go-live | Ya |

- Perbaikan keamanan app sekarang (§15 nomor 7, 9, 10, 11, 12, 13) **sudah dikerjakan di branch ini** (Abel 2026-10-23;
  rencana awal PR terpisah, tapi dikerjakan di sini), dibuktikan dengan uji lokal dulu, TDD. Nomor 7, 9, 10, 11, 13
  sudah masuk `main` lewat PR #2 (`fix/keamanan-token-oauth`, 913c049); nomor 12 masih di branch ini. P1 dan P2 sudah selesai di branch ini (rencana: `docs/superpowers/plans/2026-10-23-bpt-onprem-cloud-p1-p2.md`).
- Tidak ada tenggat demo (Abel 2026-10-23), jadi urutan P1 sampai P7 diikuti.
- Aturan branch:
  - Kode baru sebisa mungkin di file sendiri.
  - `main` di-merge rutin ke branch ini.
  - Setiap tahap ditutup dengan tes dan update docs (agen `docs-sync`).
  - DocType baru ditulis tangan (`.claude/rules/frappe-json.md`), karena tidak ada `developer_mode`.

## 13. Kalau jawaban Pertamina berubah

- **Data sama sekali tidak boleh di cloud (A1 salah).** Operator harus menulis langsung ke sistem Pertamina, atau cloud
  hanya menyimpan data bisnis, jadi arah data berubah. Yang tetap terpakai: P1, validasi, infrastruktur mTLS dan CA, dan
  P4 sampai P7. Yang dirombak: P2 dan P3.
- **Pertamina perlu input balik selain Alokasi.** Ikuti pola §6.6: endpoint tulis di cloud yang dipanggil dari sisi
  Pertamina lewat kanal mTLS yang sama, allowlist field sempit, `diubah` sebagai penjaga urutan, dan audit.
- **SSO memakai SAML (A3 salah).** Pakai app SAML tambahan, atau broker identitas (misal Keycloak) di depan Frappe.

## 14. Diserahkan ke builder

- Nama modul, DocType, dan fungsi; ukuran halaman, interval, dan batas arsip; mekanisme lock.
- Bentuk tabel arsip; format file ekspor muat awal; alat CA (step-ca atau openssl); detail konfigurasi nginx; versi
  alat di CI.
- Rate limiter Redis per sidik sertifikat (**sudah**, P2: `incrby` lalu `expire`); hasil spike pemisahan hak tulis database.
- Apakah respons ditandatangani (Ed25519, dengan kursor, waktu server, dan nonce) sebagai lapis tambahan.
- Jalur mesin: mTLS per mesin dan daftar IP per BPT (begitu vendor mesin jelas), bentuk akhir isi kiriman, dan apakah
  perlu gateway di BPT (A8).

### Keputusan builder yang beda dari spec (P3)

Satu baris tiap keputusan, dengan harganya.

1. Status Replikasi di salinan hanya dibaca System Manager dan Admin Pertamina; Pertamina/MOR lewat `api.status_salinan`. Harga: satu endpoint tambahan.
2. `peran.sinkron` dan `alokasi.sinkron` jalan di dalam transaksi halaman, bukan `setelah_commit`. Harga: halaman sedikit lebih lama menahan lock.
3. Rename yang nama lamanya tidak ada dilewati. Harga: baris baru muncul lewat upsert, bukan rename.
4. Nama child Jejak menerima hash 10 karakter Frappe. Harga: aturan nama lebih longgar.
5. `<` dan `>` ditolak di semua string, plus `utils.NAMA_HTML` di nama. Harga: nilai sah berisi tanda itu ditolak.
6. Jam menerima 1-2 digit; `gabung: True` ditolak. Harga: format waktu dari cloud harus cocok.
7. `force_user_to_reset_password` 0 di salinan (diganti penanda server). Harga: mekanisme sendiri yang harus dirawat.
8. Cek role memakai role yang di-assign eksplisit (Administrator dan Guest tidak pernah ditolak). Harga: Administrator tidak terkena aturan per mode (tapi di salinan tetap wajib OTP, Abel 2026-10-29).
9. Sesi `PERAN_SALINAN` harus dari login yang OTP-nya terkonfirmasi. Harga: reset key, undangan, dan SSO tidak langsung jadi sesi.
10. System Manager juga kena 2FA. Harga: akun System Manager di salinan harus bisa enrol OTP.
11. Admin Pertamina = ADMIN + Pertamina; sesama admin boleh menonaktifkan/mereset (diaudit `peer`), diri sendiri tidak. Harga: admin saling punya kuasa.
12. Dorong Alokasi mencocokkan per `plant_floor`, `modified` > watermark (spec: `>=` dan per nama); baris cloud baru dengan angka bukan nol ditolak; BPT terdaftar tanpa Plant Floor tidak didorong. Harga: BPT tanpa Plant Floor belum bisa diisi dari salinan.
13. Penolakan token di salinan mencakup Administrator. Harga: Administrator darurat lewat konsol server saja; login Desk-nya di salinan tetap pakai OTP, cuma sesi buatan bench (`bpt_sesi_bench`) yang lewat tanpa OTP.
14. Mode tak dikenal = salinan. Harga: salah ketik membuat site terkunci, bukan terbuka.
15. Rekonsiliasi memperbaiki hanya saat tahap Normal dan setelah probe `tarik(kursor, 1)`; `penuh` menyapu mundur per jendela 35 hari sampai 3 kosong (batas bawah 10 tahun); `malam` di `daily_long`, `penuh` di `weekly_long`, tunggu lock 120 s, anggaran 600/1200 s. Harga: butuh worker long queue.
16. `ringkasan` 5,8 s per 35 hari pada seed; Tabung LPG melebihi `DAFTAR_MAKS` pada skala nasional (P4). Harga: perlu dioptimasi sebelum skala nasional.

## 15. Celah di kode sekarang yang harus dibereskan

1. `pengiriman._pindah` mengubah status Tabung LPG (Siap Kirim dan Beredar) dengan SQL mentah, tanpa hook dan tanpa
   menaikkan `modified`. Sinkron akan melewatkan pengiriman DO dan pembatalannya. Perbaikan: catat di log perubahan dan
   naikkan `modified`/`modified_by` di UPDATE yang sama (P1). **Sudah:** `modified`/`modified_by` naik (P1) dan `log.catat_banyak` mencatatnya (P2).
2. `setup._siapkan_perusahaan` (dari `ensure_setup`) menyiapkan gudang untuk setiap company yang disebut Plant Floor
   BPT. Di salinan company itu tidak ada, jadi `migrate` gagal. Perbaikan: mode salinan hanya memproses company default (P3).
3. Izin user MOR diperbarui lewat doc_events (`peran.ubah`), yang tidak jalan saat simpan apa adanya. Perbaikan:
   panggil `peran.sinkron()` dan `alokasi.sinkron()` setelah halaman yang mengubah Plant Floor atau Workstation (P3).
4. `RetestTabung.after_insert` dan Workstation `on_update` punya efek samping (jumlah retest, status, downtime).
   Perbaikan: simpan apa adanya (P1).
5. Login API key Frappe mengabaikan `User.restrict_ip`, dan `request_ip` dari `X-Forwarded-For` bisa dipalsukan. nginx
   demo menambahkan `X-Forwarded-For` (`$proxy_add_x_forwarded_for`), jadi pelacak gagal-login bisa dikelabui hari
   ini. Perbaikan: IP dicek dari header yang ditimpa nginx (P2), dan vhost utama menimpa `X-Forwarded-For` (P5).
6. Tombol Asisten selalu dimuat (`app_include_js`). Perbaikan: flag di boot, mati di mode salinan (P3).
7. Nama stasiun dari record masuk ke `innerHTML` tanpa escape di `twin.js` (`where()` dan `cylStatus()`, lewat panel).
   Pin dan judul sudah di-escape. Akun owner yang menamai stasiun dengan HTML bisa menjalankan skrip di sesi penonton
   Pertamina, di cloud hari ini maupun di on-prem nanti. File sumber twin hanya ada di Mac Jesse, jadi perbaikannya
   menolak `` < > " ' & ` `` di nama Workstation, Plant Floor, dan Workstation Type lewat `utils.nama_aman` (`validate`
   + `before_rename`; Frappe sendiri cuma blok `< >`). Nama lama dipindai oleh `utils.nama_tidak_aman` (dicek di `utils._check`); escape di `bpt_live.bundle.js` belum. **Sudah (P1).**
8. Demo sekarang ada di belakang proxy Cloudflare. Hostname replikasi harus DNS-only (P5 dan P8).
9. **Request ber-token melewati `peran.saring`.** `before_request` jalan sebelum autentikasi token, dan `peran._bebas`
   menganggap Guest bebas. Akibatnya, untuk request yang login lewat API key atau OAuth bearer, pengaman isolasi
   antar-BPT di `saring` tidak jalan sama sekali. Hari ini API key hanya bisa dibuat System Manager, tapi bearer OAuth
   terbuka lewat nomor 10. **Sudah (P1):** `auth_hooks` `replikasi.auth.saring_token` nolak header auth kecuali admin.
10. **Penyedia OAuth terbuka.** Registrasi klien dinamis menyala secara default, dan `register_client`, `authorize`,
    serta `get_token` bisa dipanggil tanpa login. User yang sudah login bisa membuat bearer token untuk dirinya sendiri,
    lalu memakai nomor 9 untuk menembus isolasi antar-BPT. Klien yang didaftarkan orang luar juga bisa dipakai untuk
    phishing. **Sudah (P1):** `ensure_setup` matikan registrasi, `blokir` blokir endpoint penyedia; dibuktikan lewat `replikasi.auth._check` (register_client sebagai Guest nggak bikin apa-apa).
11. `allow_error_traceback` bawaan Frappe 1, jadi traceback tampil ke user Desk saat error 500. **Sudah (P1):** 0
    lewat `ensure_setup`; `enable_telemetry` juga 0; `replikasi.auth._check` meng-assert keduanya (registrasi klien OAuth juga mati).
12. `bpt_buka_semua` membuka semua blokir dengan satu kunci config. Perbaikan: tidak berlaku di mode sumber dan
    salinan, dan dijaga `_check` (P1). **Sudah (P1).**
13. `_check` yang ada memanggil hook request langsung, jadi tidak bisa menangkap masalah urutan siklus request.
    Perbaikan: uji request HTTP asli (`replikasi.auth._check`, sudah). Pengecualian: check ini wajib commit (request WSGI buka koneksi sendiri), jadi bersih-bersih di `finally` dengan user buangan sendiri.

## 16. Keputusan

- **Dari Abel (2026-10-23):** dibangun di branch `feat/bpt-onprem-cloud`, terpisah dari yang ada; server dan infra
  ditentukan dan di-setup tim kita; rencana dulu sebelum ngoding; harus proper, best practice, sangat aman, dan
  production grade.
- **Dari Abel (2026-10-23, jawaban review):** celah app sekarang langsung ditambal lewat PR terpisah dan demo di-update;
  hapus di cloud masuk arsip on-prem untuk sekarang; tidak ada tenggat.
- **Dari Mas Samuel (2026-10-23):** owner di cloud, Pertamina on-prem; keamanannya dipelajari.
- **Dari Abel + Samuel (2026-10-27, revisi 3):** owner di cloud dengan semua fitur, termasuk melihat Alokasi;
  Pertamina on-prem dengan digital twin, report, alokasi, dan user management; Alokasi didorong on-prem ke cloud;
  user Pertamina hanya di on-prem, akun lokal diatur admin dengan 2FA, SSO nanti; Downtime Entry keluar dari
  `REPLIKA`; Asisten mati di on-prem; jalur mesin dibangun sekarang dengan API masuk di cloud dan mesin tiruan.
- **Keputusan Claude (boleh dikoreksi):**
  - model tarik (pull) keluar-saja;
  - allowlist per field, dengan query yang dibangkitkan dari `REPLIKA`;
  - lima lapis penjaga endpoint, dengan lapis 4 di `auth_hooks`;
  - log perubahan berurutan commit (tahan skala nasional), plus pencocokan dengan hash isi;
  - simpan apa adanya dengan validasi lengkap;
  - hapus jadi arsip (A7, disetujui Abel untuk sekarang);
  - penyedia OAuth mati di semua mode;
  - XSS ditutup dengan menolak karakter HTML di nama, sehingga file sumber twin dari Mac Jesse tidak diperlukan;
  - hostname replikasi DNS-only dengan CA privat;
  - satu image dengan tiga mode lewat `bpt_mode`.
