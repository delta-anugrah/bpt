# Pertanyaan: kamera tabung di stasiun 12

Untuk Mas Samuel. Konteks: webcam di stasiun 12 (Penimbangan, mesin PERTA PAS) memotret panorama bahu
tabung, nexio-pro-vision membaca NRP dan tahun produksi dari stamp, lalu fotonya dipakai sebagai identitas
tabung (jawaban Mas Samuel 15 Nov: tiap tabung punya foto dari stasiun 12, NG tetap dilaporkan, artinya
tabungnya perlu diperbarui). Tiap pertanyaan ada saran kami; cukup jawab "setuju" kalau cocok.

## Identitas tabung

1. Sebelum stasiun 12, data tiap stasiun (gas, leak test, uji tekan, dst.) digabung per tabung pakai apa?
   Rancangan PC BPT sekarang menganggap ada QR di tabung yang di-scan di stasiun 1/2. Apakah tabung
   benar-benar punya QR/barcode/RFID? Kalau tidak, pilihannya: urutan di konveyor, atau kamera tambahan
   di stasiun 1/2 yang membaca NRP. Saran: pakai QR/label kalau sudah ada; kalau belum, kamera di stasiun 2.
2. Format NRP di stamp (contoh `NP-P-106-002-170`) itu sama dengan nomor seri yang dicatat di stasiun 2,
   atau beda? Saran: NRP hasil kamera disimpan di kolom sendiri "No. Seri (Kamera)" (sejak 2026-11-18; dulu "AI Kamera") lalu dibandingkan.
3. "Perlu diperbarui" kalau NG itu maksudnya apa di lapangan: stamp ulang, ganti identitas, atau tabung
   ditahan/afkir? Saran: sistem cuma menandai dan melaporkan, keputusan tetap di operator.

## Ukuran dan penyimpanan foto

4. Satu foto panorama sekitar 300 KB. 1.000 tabung/hari x 600 BPT = kira-kira 180 GB/hari, 65 TB/tahun.
   Foto disimpan berapa lama? Saran: foto asli 1 tahun (atau sampai retest berikutnya), setelah itu
   dihapus; hasil teks (NRP, tahun, OK/NG) disimpan selamanya.
5. Boleh dikecilkan sebelum dikirim (misal lebar 1600 px, kualitas JPEG 80, sekitar 100 KB)?
   Saran: boleh, selama NRP masih terbaca jelas di foto.
6. Foto disimpan di mana di cloud: disk server biasa atau object storage (S3/R2)? Saran: object storage,
   karena disk server tidak cukup untuk 600 BPT.
7. On-prem Pertamina ikut menyimpan semua foto? Itu butuh disk besar di server Pertamina. Saran: ikut
   disalin, dengan masa simpan sama seperti nomor 4. Untuk demo: semua foto dikirim.

## Operasional

8. Kalau internet bengkel putus berhari-hari, foto menumpuk di PC BPT. Berapa hari harus muat?
   Saran: 7 hari (sekitar 2 GB per bengkel).
9. Webcam yang dipakai di lapangan sama dengan demo (EMEET)? Tabung diputar otomatis atau oleh operator?
10. Siapa yang boleh melihat foto: pemilik bengkel dan operatornya, Pertamina, MOR? Saran: sama seperti
    yang boleh melihat data retest tabung itu.
