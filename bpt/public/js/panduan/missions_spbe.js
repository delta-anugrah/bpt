// Panduan: the SPBE missions. Practice never writes: no step taps a button that saves, sends, cancels, deletes,
// downloads, imports or simulates; those are only lit and explained.
import { inTable, visible } from "./sight.js";

// SPBE Live draws in three sibling shadow roots; while its PERTA PAS mark covers them nothing under it counts as there
const LIVE = ".spbe-live-host";
const inLive = (css) =>
	[...document.querySelectorAll(LIVE)].flatMap((h) => [...(h.shadowRoot?.querySelectorAll(css) || [])]).filter(visible);
const live = (css) => () => (inLive(".awan.tutup, .awan.lewat").length ? null : inLive(css)[0]);
// a region with at least one SPBE: an empty one would open without a dot to press
const region = () => inLive(".kartu.mor").find((k) => Number(k.querySelector(".g b")?.textContent) > 0);

// a user with one SPBE goes straight to its twin and never gets the map: nothing to go back to
const hasMap = () => [...document.querySelectorAll(LIVE)].some((h) => h.shadowRoot?.querySelector(".net"));
const back = live(".kembali:not(.gelap):not(.buka-menu)");

const DIALOG = ".modal.show";
const close = (body) => ({
	id: "tutup", target: `${DIALOG} .btn-modal-close`, act: "tap", optional: true, title: "Tutup lagi", body,
});
const field = (name) => `${DIALOG}.bpt-dok-dialog .frappe-control[data-fieldname="${name}"]`;
const save = `${DIALOG} .modal-footer .btn-primary`;
const master = (name) => `${DIALOG}.bpt-master-dlg .frappe-control[data-fieldname="${name}"]`;
// the first truck with an active tag (its cell reads "–" without one): only that one has something to mark
const tagged = () => {
	const rows = [...document.querySelectorAll(".bpt-master .bungkus tbody tr")];
	// by its heading: a column added beside it moved the cell (Dibuat, 2026-12-28)
	const col = [...document.querySelectorAll(".bpt-master .bungkus thead th")].findIndex((h) => h.textContent.trim() === "Tag RFID aktif");
	const i = rows.findIndex((r) => !["–", "0"].includes(r.cells[col]?.textContent.trim()));
	return inTable(`.bpt-master .bungkus tbody tr:nth-child(${i < 0 ? 1 : i + 1}) .riwayat`)();
};
const WIZARD = `${DIALOG}.bpt-wizard`;

export default [
	{
		id: "spbe-live",
		group: "SPBE",
		when: (c) => c.page("spbe-live"),
		title: "Lihat SPBE dalam 3D",
		about: "Buka SPBE dalam tampilan 3D, lalu lihat stasiunnya satu per satu.",
		done: "Tekan <b>satu stasiun</b> untuk tahu apa yang dikerjakan di sana. Punya lebih dari satu SPBE? Pindahnya lewat peta.",
		steps: (c) => [
			{
				id: "buka", route: ["spbe-live"], target: live(".net, .top"),
				title: "Ini SPBE Live",
				body: "Dari sini keadaan SPBE bisa dilihat tanpa datang ke lokasi. Bagian atas menunjukkan wilayah atau SPBE yang sedang dibuka.",
			},
			{
				id: "cari", target: live(".net .cari"), optional: true,
				title: "Cari nama SPBE",
				body: "Sudah tahu nama SPBE-nya? Ketik di sini, lalu pilih dari daftar yang muncul.",
			},
			{
				id: "wilayah", target: region, act: "tap", optional: true,
				title: "Pilih wilayah",
				body: "Satu kotak berarti satu wilayah MOR, lengkap dengan jumlah SPBE-nya. Tekan yang menyala.",
			},
			{
				id: "titik", target: live(".pin:not(.nonaktif)"), act: "tap", done: live(".kpis .kpi"), optional: true,
				title: "Pilih SPBE",
				body: "Satu titik adalah satu SPBE. Tekan titiknya untuk masuk.",
			},
			{
				id: "angka", target: live(".kpis"),
				title: "Angka di SPBE ini",
				body: "Ringkasan tabung dan truk ada di sini. Angkanya <b>masih simulasi</b>, belum dari timbangan.",
			},
			{
				id: "stasiun", target: live(c.phone ? ".lbl .b" : ".daftar button"), act: "tap", done: live(".info.buka"), optional: true,
				title: "Lihat satu stasiun",
				body: c.phone
					? "Tekan nomornya untuk melihat stasiun itu dari dekat. Geser layar untuk memutar tampilan."
					: "Tekan nama stasiun untuk melihatnya dari dekat. Seret gambar untuk memutar, scroll untuk memperbesar.",
			},
			{
				id: "keterangan", target: live(".info.buka button"), act: "tap", optional: true,
				title: "Penjelasan stasiun",
				body: "Kotak ini menjelaskan apa yang dikerjakan di stasiun itu. Tekan × kalau sudah selesai membaca.",
			},
			{
				id: "kembali", target: () => (hasMap() ? back() : null), act: "tap", done: live(".net"), optional: true,
				title: "Kembali ke peta",
				body: "Tekan panah ini untuk kembali ke peta, lalu pilih SPBE lain kalau perlu.",
			},
		],
	},
	{
		id: "kunjungan",
		group: "SPBE",
		when: (c) => c.page("data-kendaraan"),
		title: "Pantau Kunjungan Truk",
		about: "Lihat truk yang masih di dalam, jam masuk dan keluar, serta dokumennya.",
		done: "Mau tahu truk mana yang masih di dalam? Buka <b>Kunjungan Truk</b>, lalu lihat kolom Status.",
		steps: (c) => [
			{
				id: "buka", route: ["data-kendaraan"], target: ".bpt-kendaraan .fio-kepala",
				title: "Truk yang datang ke SPBE",
				body: "Semua truk yang lewat gate tercatat di sini. Isinya bertambah sendiri, tidak perlu memuat ulang halaman.",
			},
			c.menu("data-kendaraan", "Kunjungan Truk"),
			{
				id: "saring", target: ".bpt-kendaraan .fio-filter",
				title: c.one("SPBE") ? "Atur urutannya" : "Pilih SPBE dan urutan",
				body: (c.one("SPBE") ? "" : "Pilih SPBE yang mau dilihat. ") + "<b>Urutkan</b> dipakai untuk menaruh yang terbaru atau terlama di atas.",
			},
			{
				id: "ringkas", target: ".bpt-kendaraan .ringkas",
				title: "Ringkasannya",
				body: "Lihat <b>Truk di dalam</b> untuk tahu berapa truk yang belum keluar sekarang.",
			},
			{
				id: "baris", target: ".bpt-kendaraan .bungkus.kunjungan tbody tr", optional: true,
				title: "Satu baris, satu kunjungan",
				body: "Ada plat, AMT, jam masuk, dan jam keluar. Kalau pernah tertahan di gate, alasannya ada di <b>Ditahan / Diizinkan</b>.",
			},
			{
				id: "dokumen", target: inTable(".bpt-kendaraan .bungkus.kunjungan button.dok"), act: "tap",
				done: `${DIALOG} .bpt-dok-detail`, optional: true,
				title: "Dokumen yang dibawa",
				body: "Tekan nomornya untuk melihat isi SPA atau LO truk ini.",
			},
			close("Jenis, nomor, dan masa berlakunya ada di sini. Tekan × untuk kembali ke daftar."),
			{
				id: "kendaraan", target: '.bpt-kendaraan .tab [data-tab="kendaraan"]', act: "tap",
				title: "Daftar kendaraan",
				body: "Tekan <b>Kendaraan</b> untuk melihat truk yang terdaftar, termasuk yang diblokir.",
			},
		],
	},
	{
		id: "pantau-spbe",
		group: "SPBE",
		when: (c) => c.page("pantau-spbe"),
		title: "Pantau SPBE seharian",
		about: "Lihat kegiatan satu SPBE dalam satu hari: truk, pemeriksaan, dan data baru.",
		done: "Mulai dari kartu <b>Tanpa proses</b>. Tekan kartunya untuk langsung melihat barisnya.",
		steps: (c) => [
			{
				id: "buka", route: ["pantau-spbe"], target: ".bpt-pantau .fio-kepala",
				title: "Satu SPBE, satu hari",
				body: "Semua yang terjadi di gate hari itu ada di satu halaman ini. Kalau tanggalnya hari ini, isinya bertambah sendiri.",
			},
			c.menu("pantau-spbe", "Pantau SPBE"),
			{
				id: "saring", target: ".bpt-pantau .kj-saring",
				title: c.one("SPBE") ? "Pilih harinya" : "Pilih SPBE dan harinya",
				body: "Tekan <b>Sebelumnya</b> atau <b>Berikutnya</b> untuk pindah hari, atau isi tanggalnya.",
			},
			{
				id: "tanda", target: ".bpt-pantau .pt-bendera", optional: true,
				title: "Yang perlu dilihat dulu",
				body: "Tanda ini muncul kalau ada yang tidak biasa. Belum tentu salah, jadi cek dulu barisnya.",
			},
			{
				id: "kartu", target: ".bpt-pantau .pt-kartu",
				title: "Angka hari itu",
				body: "<b>Belum ada data</b> artinya tidak tercatat, bukan nol.",
			},
			{
				id: "periksa", target: '.bpt-pantau .fio-tab [data-tab="periksa"]', act: "tap",
				title: "Pemeriksaan tiap truk",
				body: "Tekan tab ini untuk melihat hasil RFID, plat, Face ID, dokumen, dan palang setiap truk.",
			},
		],
	},
	{
		id: "kejadian-gate",
		group: "SPBE",
		when: (c) => c.page("kejadian-gate"),
		title: "Baca Kejadian Gate",
		about: "Lihat kendaraan yang lewat gate tanpa proses, jamnya, dan fotonya.",
		done: "Mau tahu siapa yang lewat tanpa proses? Buka <b>Kejadian Gate</b>, pilih rentangnya, lalu baca daftar paling bawah.",
		steps: (c) => [
			{
				id: "buka", route: ["kejadian-gate"], target: ".bpt-kejadian .fio-kepala",
				title: "Semua yang lewat gate",
				body: "Setiap kendaraan yang lewat palang tercatat di sini, juga yang lewat tanpa proses. Isinya bertambah sendiri.",
			},
			c.menu("kejadian-gate", "Kejadian Gate"),
			{
				id: "saring", target: ".bpt-kejadian .kj-saring",
				title: c.one("SPBE") ? "Pilih rentangnya" : "Pilih rentang dan SPBE",
				body: `Tekan <b>Hari ini</b>, <b>1 minggu</b>, atau <b>1 bulan</b>. Tanggalnya juga bisa diisi sendiri${c.one("SPBE") ? "" : ", lalu pilih SPBE"}.`,
			},
			{
				id: "kartu", target: ".bpt-kejadian .kj-kartu", optional: true, // a gate that never sent an event has no cards
				title: "Angka pentingnya",
				body: "Lihat <b>Tanpa proses</b> dulu. <b>Belum pasti</b> artinya gate tidak yakin, jadi belum tentu salah. Orang dan motor di depan palang tidak dihitung.",
			},
			{
				id: "daftar", target: ".bpt-kejadian .kj-tanpa", optional: true,
				title: "Kendaraan yang tanpa proses",
				body: "Tekan satu baris untuk melihat foto dan kejadian di sekitarnya.",
			},
			{
				id: "semua", target: '.bpt-kejadian .fio-tab [data-tab="semua"]', act: "tap",
				title: "Catatan lengkap",
				body: "Tekan <b>Semua kejadian</b> untuk melihat semuanya: tag, plat, wajah, palang, dan alat yang putus.",
			},
		],
	},
	{
		id: "laporan-spbe",
		group: "SPBE",
		when: (c) => c.page("laporan-spbe"),
		title: "Baca Laporan SPBE",
		about: "Lihat rekap timbangan per hari dan bandingkan antar SPBE.",
		done: "Pilih tanggal dan SPBE dulu, baru baca angkanya. Ingat, <b>angka di laporan ini masih contoh</b>.",
		steps: (c) => [
			{
				id: "buka", route: ["laporan-spbe"], target: ".laporan-spbe .fio-kepala",
				title: "Rekap timbangan SPBE",
				body: "Laporan ini berisi jumlah tabung yang ditimbang tiap hari. Tanda <b>DATA CONTOH</b> artinya angkanya belum dari timbangan asli.",
			},
			c.menu("laporan-spbe", "Laporan SPBE"),
			{
				id: "saring", target: ".laporan-spbe .fio-filter",
				title: c.one("SPBE") ? "Pilih tanggalnya" : "Pilih tanggal dan SPBE",
				body: `Isi <b>Dari</b> dan <b>Sampai</b>${c.one("SPBE") ? "" : ", lalu pilih SPBE"}. Angka di bawahnya langsung ikut berubah.`,
			},
			{
				id: "kartu", target: ".laporan-spbe .ls-kartu",
				title: "Total di tanggal itu",
				body: "Di sini terlihat jumlah tabung yang ditimbang, yang bermasalah, dan yang sudah dimuat ke truk.",
			},
			{
				id: "grafik", target: ".laporan-spbe .ls-grafik-kartu", optional: true,
				title: "Naik turunnya per hari",
				body: "Grafik ini menunjukkan berapa tabung yang dimuat ke truk tiap hari. Tekan atau arahkan ke satu hari untuk melihat angkanya.",
			},
			{
				id: "tabel", target: ".laporan-spbe .fio-kartu:not(.ls-grafik-kartu) .fio-toolbar",
				title: "Rincian per hari",
				body: "Tabel di bawah judul ini berisi angka tiap SPBE per hari, dari yang terbaru.",
			},
			c.fitur("unduh") && {
				id: "unduh", target: ".laporan-spbe .ls-unduh .bpt-unduh", optional: true,
				title: "Simpan laporannya",
				body: "Tombol <b>Unduh</b> menyimpan laporan sebagai Excel atau PDF, sesuai tanggal dan SPBE yang dipilih. Di latihan ini cukup dilihat.",
			},
		],
	},
	{
		id: "cctv",
		group: "SPBE",
		when: (c) => c.page("cctv-gate"),
		title: "Lihat CCTV Gate",
		about: "Lihat kamera gate SPBE langsung dari lokasi.",
		done: "Tunggu sebentar sampai gambarnya tampil. Kalau <b>tidak terhubung</b>, cek PC SPBE dan internet di lokasi.",
		steps: (c) => [
			{
				id: "buka", route: ["cctv-gate"], target: ".bpt-cctv .fio-kepala",
				title: "Kamera di gate SPBE",
				body: "Keadaan gate sekarang bisa dilihat dari halaman ini, tanpa datang ke lokasi.",
			},
			c.menu("cctv-gate", "CCTV Gate"),
			{
				id: "pilih", target: ".bpt-cctv .c-filter", optional: true,
				title: "Pilih SPBE dulu",
				body: "Kamera baru menyala setelah SPBE dipilih di sini. Nanti coba pilih sendiri setelah latihan selesai.",
			},
			{
				id: "gambar", target: ".bpt-cctv .c-kartu",
				title: "Gambarnya tampil di sini",
				body: "Tunggu beberapa detik sampai muncul tanda <b>Langsung</b>. Tombol <b>Layar penuh</b> dipakai untuk memperbesar gambar.",
			},
			{
				id: "putus",
				title: "Kalau gambarnya tidak muncul",
				body: "Tulisan <b>tidak terhubung</b> artinya PC SPBE di lokasi mati atau internetnya putus. Kalau ada tombol <b>Coba lagi</b>, tekan sekali.",
			},
		],
	},
	{
		id: "data-master",
		group: "SPBE",
		when: (c) => c.page("master-spbe"),
		title: "Kenali Data SPBE",
		about: "Lihat perusahaan, truk, dan AMT yang terdaftar.",
		done: "Ada tiga daftar: <b>Transportir & Agen, Kendaraan, dan AMT</b>. Gate memakai data ini untuk mengenali truk yang datang.",
		steps: (c) => [
			{
				id: "buka", route: ["master-spbe"], query: { tab: "perusahaan" }, target: ".bpt-master .fio-kepala",
				title: "Siapa saja yang terdaftar",
				body: "Perusahaan, truk, dan AMT disimpan di sini. Gate memakai data yang sama saat truk datang.",
			},
			c.menu("master-spbe", "Transportir & Agen", { tab: "perusahaan" }),
			{
				id: "cari", target: ".bpt-master .fio-filter",
				title: "Cari dan urutkan",
				body: "Ketik sebagian nama, kode, atau plat di <b>Cari</b>. Daftarnya langsung menyesuaikan.",
			},
			{
				id: "kendaraan", target: '.bpt-master .fio-tab [data-tab="kendaraan"]', act: "tap",
				title: "Buka daftar truk",
				body: "Tekan <b>Kendaraan</b> untuk melihat plat, perusahaan, dan tag RFID tiap truk.",
			},
			{
				id: "tag", target: inTable(".bpt-master .bungkus .riwayat"), act: "tap", done: `${DIALOG}.bpt-master-dlg`, optional: true,
				title: "Tag RFID yang pernah dipasang",
				body: "Tekan <b>Riwayat tag</b> untuk melihat tag yang pernah dan sedang dipakai truk ini.",
			},
			close("Kalau truk belum punya tag, tulisannya juga muncul di sini. Tekan × untuk kembali ke daftar."),
			{
				id: "amt", target: '.bpt-master .fio-tab [data-tab="awak"]', act: "tap",
				title: "Buka daftar AMT",
				body: "Tekan <b>AMT</b>. Satu AMT boleh membawa truk mana saja milik perusahaannya.",
			},
		],
	},
	{
		id: "tambah-data",
		group: "SPBE",
		when: (c) => c.page("master-spbe") && c.anyRole("Pertamina MOR", "Admin SPBE", "System Manager"),
		title: "Daftarkan truk dan AMT",
		about: "Coba isi perusahaan, truk, dan AMT sekaligus. Tidak ada yang tersimpan.",
		done: "Urutannya: <b>perusahaan, kendaraan, AMT, lalu periksa ringkasannya</b>. Data baru tersimpan setelah tombol <b>Simpan</b> ditekan.",
		steps: () => [
			{
				id: "buka", route: ["master-spbe"], query: { tab: "perusahaan" }, target: ".bpt-master .fio-kepala",
				title: "Daftar sekaligus",
				body: "Perusahaan, truk, dan AMT bisa didaftarkan dalam satu kali isi. Kita coba dulu, latihan ini tidak menyimpan apa pun.",
			},
			{
				id: "tombol", target: ".bpt-master .tambah-data", act: "tap", done: `${WIZARD} .langkah-wizard`, optional: true,
				title: "Mulai dari sini",
				body: "Tekan <b>Tambah Data</b>.",
			},
			{
				id: "langkah", target: `${WIZARD} .langkah-wizard`, optional: true,
				title: "Ada empat langkah",
				body: "Isi satu per satu dari kiri ke kanan. Salah isi tidak masalah, tombol <b>Kembali</b> muncul mulai langkah kedua.",
			},
			{
				id: "perusahaan", target: `${WIZARD} .pt-pilihan`, act: "tap", done: `${WIZARD} .pt-pilihan.dipilih`, optional: true,
				title: "Pilih perusahaannya",
				body: "Tekan perusahaan yang menyala. Kalau belum ada di daftar, nanti pakai <b>Perusahaan baru</b>.",
			},
			{
				// only with a company picked: without one Lanjut stays on this step
				id: "lanjut", target: `${WIZARD}:has(.pt-pilihan.dipilih) .modal-footer .btn-primary`, act: "tap",
				done: `${WIZARD} .baris-isian.truk`, optional: true,
				title: "Ke langkah berikutnya",
				body: "Tekan <b>Lanjut</b>. Tombol ini hanya pindah langkah, belum menyimpan.",
			},
			{
				id: "truk", target: `${WIZARD} .baris-isian.truk`, optional: true,
				title: "Isi truknya",
				body: "Satu baris untuk satu truk, platnya wajib diisi. Langkah AMT caranya sama, dan keduanya boleh dilewati kalau belum ada.",
			},
			{
				id: "simpan", target: `${WIZARD} .modal-footer .btn-primary`, optional: true,
				title: "Baru tersimpan di akhir",
				body: "Di langkah terakhir tombol ini berubah jadi <b>Simpan</b>. Kalau ditekan, semua isian <b>benar-benar tersimpan</b>, jadi periksa dulu ringkasannya.",
			},
			close("Latihannya cukup sampai di sini. Tekan × untuk menutup, isian tadi tidak disimpan."),
		],
	},
	{
		id: "spa-lo",
		group: "SPBE",
		when: (c) => c.page("dokumen-spa-lo"),
		title: "Cek Dokumen SPA/LO",
		about: "Cari SPA atau LO, lihat statusnya, dan siapa yang pernah mengubahnya.",
		done: "Cari nomornya, lalu lihat <b>Status</b>. Hanya dokumen yang <b>Belum dipakai</b> yang masih bisa dipakai truk di gate.",
		steps: (c) => [
			{
				id: "buka", route: ["dokumen-spa-lo"], target: ".bpt-dokumen .fio-kepala",
				title: "Dokumen untuk truk",
				body: "SPA untuk truk yang mengantar LPG curah, LO untuk truk yang mengambil tabung. Gate mencocokkan truk dengan dokumen di sini.",
			},
			c.menu("dokumen-spa-lo", "Dokumen SPA/LO"),
			{
				id: "cari", target: ".bpt-dokumen .fio-filter",
				title: "Cari dokumennya",
				body: "Ketik nomor, perusahaan, atau plat di <b>Cari</b>. Pakai pilihan lainnya supaya daftarnya lebih pendek.",
			},
			{
				id: "status", target: ".bpt-dokumen label:has(.f-status)",
				title: "Lihat statusnya",
				body: "<b>Belum dipakai</b> berarti truknya belum datang, <b>Sedang dipakai</b> berarti truknya di dalam. <b>Selesai</b> dan <b>Batal</b> tidak bisa dipakai lagi.",
			},
			{
				id: "baris", target: ".bpt-dokumen .bungkus tbody tr", optional: true,
				title: "Satu baris, satu dokumen",
				body: "Perusahaan, plat, muatan, dan masa berlakunya terlihat di sini. Tanda <b>Nomor ganda</b> perlu dicek karena nomornya dipakai dua kali.",
			},
			{
				id: "riwayat", target: inTable(".bpt-dokumen .bungkus .riwayat"), act: "tap",
				done: `${DIALOG} .bpt-dok-riwayat`, optional: true,
				title: "Siapa yang mengubah",
				body: "Tekan <b>Riwayat</b> untuk melihat perubahan dokumen ini.",
			},
			close("Nama, waktu, dan alasan tiap perubahan tercatat di sini. Tekan × untuk kembali ke daftar."),
		],
	},
	{
		id: "buat-spa-lo",
		group: "SPBE",
		when: (c) => c.page("dokumen-spa-lo") && c.fitur("dokumen_spbe_ubah"),
		title: "Buat SPA/LO",
		about: "Kenali isian SPA dan LO sebelum membuat yang asli. Tidak ada yang tersimpan.",
		done: "Isi <b>nomor, perusahaan, truk, dan masa berlaku</b>, lalu simpan. Salah buat? Selama belum dipakai, dokumennya masih bisa dibatalkan.",
		steps: (c) => [
			{
				id: "buka", route: ["dokumen-spa-lo"], target: ".bpt-dokumen .fio-kepala",
				title: "Sebelum truk berangkat",
				body: "Buat dokumennya di sini supaya gate mengenali truk saat datang. Kita lihat isiannya dulu, latihan ini tidak menyimpan apa pun.",
			},
			{
				id: "tombol", target: ".bpt-dokumen .dok-alat .buat", act: "tap", done: field("number"), optional: true,
				title: "Buka isiannya",
				body: "Tekan <b>Buat SPA/LO</b>.",
			},
			!c.one("SPBE") && {
				id: "spbe", target: field("spbe"), optional: true,
				title: "SPBE tujuan",
				body: "Pilih ini paling awal. Daftar perusahaan dan truk baru muncul setelah SPBE dipilih.",
			},
			{
				id: "nomor", target: field("number"), optional: true,
				title: "Jenis dan nomor",
				body: "Pilih <b>LO</b> untuk tabung atau <b>SPA</b> untuk LPG curah, lalu tulis nomor persis seperti di dokumennya.",
			},
			{
				id: "truk", target: field("vehicle_id"), optional: true,
				title: "Perusahaan dan truk",
				body: "Pilih perusahaan, lalu truknya. Untuk SPA truk wajib diisi, untuk LO boleh kosong.",
			},
			{
				id: "berlaku", target: field("valid_to"), optional: true,
				title: "Berlaku sampai kapan",
				body: "Lewat dari waktu ini, dokumennya dianggap kedaluwarsa di gate. Awalnya terisi 3 hari, boleh diganti.",
			},
			{
				id: "simpan", target: `${DIALOG}.bpt-dok-dialog .modal-footer .btn-primary`, optional: true,
				title: "Tombol yang menyimpan",
				body: "Kalau <b>Buat dokumen</b> ditekan, dokumennya <b>benar-benar dibuat</b> dan bisa dipakai di gate. Sekarang cukup dilihat saja.",
			},
			close("Tekan × untuk menutup. Tidak ada dokumen yang dibuat."),
		],
	},
	{
		id: "ubah-spa-lo",
		group: "SPBE",
		when: (c) => c.page("dokumen-spa-lo") && c.fitur("dokumen_spbe_edit") && c.fitur("dokumen_spbe_ubah"),
		title: "Ubah atau batalkan SPA/LO",
		about: "Betulkan dokumen yang salah isi, atau batalkan yang tidak jadi dipakai. Tidak ada yang tersimpan.",
		done: "Salah isi? Tekan <b>Ubah</b>. Tidak jadi dipakai? Tekan <b>Batalkan</b> (silang merah). Dua-duanya wajib pakai alasan.",
		steps: () => [
			{
				id: "buka", route: ["dokumen-spa-lo"], target: ".bpt-dokumen label:has(.f-status)",
				title: "Hanya yang belum dipakai",
				body: "Dokumen yang masih <b>Belum dipakai</b> bisa diubah atau dibatalkan. Kalau truknya sudah masuk, sudah tidak bisa.",
			},
			{
				id: "ubah", target: inTable(".bpt-dokumen .bungkus .ubah"), act: "tap", done: field("alasan"), optional: true,
				title: "Salah isi",
				body: "Tekan <b>Ubah</b> di baris yang menyala untuk membuka isiannya.",
			},
			{
				id: "isian", target: field("valid_to"), optional: true,
				title: "Betulkan yang salah",
				body: "Perusahaan, truk, jumlah, dan masa berlaku bisa diganti. Nomornya tidak bisa: kalau nomornya salah, batalkan lalu buat yang baru.",
			},
			{
				id: "alasan", target: field("alasan"), optional: true,
				title: "Tulis alasannya",
				body: "Alasan wajib diisi. Nanti terlihat di <b>Riwayat</b>, jadi tulis yang jelas.",
			},
			{
				id: "simpan", target: save, optional: true,
				title: "Tombol yang menyimpan",
				body: "Kalau <b>Simpan perubahan</b> ditekan, dokumennya <b>benar-benar berubah</b>, juga di gate. Sekarang cukup dilihat saja.",
			},
			close("Tekan × untuk menutup. Dokumennya tidak berubah."),
			{
				id: "batal", target: inTable(".bpt-dokumen .bungkus .batal"), optional: true,
				title: "Tidak jadi dipakai",
				body: "Silang merah ini <b>Batalkan</b>: meminta alasan dulu. Setelah dibatalkan, dokumennya <b>tidak bisa dipakai lagi</b> di gate. Yang diketik di gate tidak punya tombol ini.",
			},
		],
	},
	{
		id: "blokir-truk",
		group: "SPBE",
		when: (c) => c.page("master-spbe") && c.anyRole("Pertamina MOR", "Admin SPBE", "System Manager"),
		title: "Ubah data atau blokir truk",
		about: "Betulkan data truk, atau blokir truk yang tidak boleh masuk. Tidak ada yang tersimpan.",
		done: "Buka <b>Kendaraan</b>, tekan <b>Ubah</b>, lalu ganti <b>Status</b> jadi <b>Diblokir</b>. Untuk membukanya lagi, pilih <b>Aktif</b>.",
		steps: () => [
			{
				id: "kendaraan", route: ["master-spbe"], query: { tab: "kendaraan" }, target: ".bpt-master .fio-filter",
				title: "Cari truknya",
				body: "Ketik sebagian platnya di <b>Cari</b> supaya daftarnya lebih pendek.",
			},
			{
				id: "ubah", target: inTable(".bpt-master .bungkus .ubah"), act: "tap", done: master("status"), optional: true,
				title: "Buka isiannya",
				body: "Tekan <b>Ubah</b> di baris yang menyala.",
			},
			{
				id: "isian", target: master("plate"), optional: true,
				title: "Betulkan datanya",
				body: "Plat dan isian di bawahnya bisa dibetulkan di sini.",
			},
			{
				id: "status", target: master("status"), optional: true,
				title: "Blokir lewat Status",
				body: "Pilih <b>Diblokir</b> kalau truknya tidak boleh masuk. Pilih <b>Aktif</b> kalau sudah boleh lagi.",
			},
			{
				id: "simpan", target: save, optional: true,
				title: "Tombol yang menyimpan",
				body: "Perubahan baru berlaku setelah <b>Simpan</b> ditekan. Sekarang cukup dilihat saja.",
			},
			close("Tekan × untuk menutup. Data truknya tidak berubah."),
		],
	},
	{
		id: "tag-rfid",
		group: "SPBE",
		when: (c) => c.page("master-spbe") && c.anyRole("Pertamina MOR", "System Manager"),
		title: "Tag RFID hilang atau diganti",
		about: "Matikan tag yang hilang atau sudah diganti. Tidak ada yang tersimpan.",
		done: "Buka <b>Riwayat tag</b> di baris truknya, lalu tekan <b>Tandai hilang</b> atau <b>Tandai diganti</b>. Tag barunya didaftarkan di gate.",
		steps: () => [
			{
				id: "kendaraan", route: ["master-spbe"], query: { tab: "kendaraan" }, target: ".bpt-master .fio-filter",
				title: "Cari truknya",
				body: "Ketik sebagian platnya di <b>Cari</b>.",
			},
			{
				id: "riwayat", target: tagged, act: "tap", done: `${DIALOG}.bpt-master-dlg`, optional: true,
				title: "Buka tag truk ini",
				body: "Tekan <b>Riwayat tag</b> di baris yang menyala.",
			},
			{
				id: "tandai", target: `${DIALOG}.bpt-master-dlg .tag .aksi`, optional: true,
				title: "Pilih yang sesuai",
				body: "<b>Tandai hilang</b> kalau tagnya copot atau dicuri, <b>Tandai diganti</b> kalau sudah dipasang yang baru. Tombolnya hanya ada di tag yang masih aktif.",
			},
			{
				id: "akibat",
				title: "Kalau tagnya ditandai",
				body: "<b>Tandai hilang</b> dan <b>Tandai diganti</b> meminta alasan minimal 5 huruf. Setelah disimpan, tag itu <b>tidak dikenali lagi di gate</b>, dan tidak bisa diaktifkan lagi dari sini.",
			},
			close("Tekan × untuk menutup. Tagnya tidak berubah."),
		],
	},
	{
		id: "impor-excel",
		group: "SPBE",
		when: (c) => c.page("dokumen-spa-lo") && c.fitur("dokumen_spbe_ubah"),
		title: "Masukkan SPA/LO dari Excel",
		about: "Masukkan banyak dokumen sekaligus dari berkas mySAP. Tidak ada yang tersimpan.",
		done: "Pilih berkas, periksa daftarnya, baru tekan <b>Import</b>. Yang <b>Belum lengkap</b> harus dilengkapi dulu supaya bisa dipakai di gate.",
		steps: (c) => [
			{
				id: "tombol", route: ["dokumen-spa-lo"], target: ".bpt-dokumen .dok-alat .impor", act: "tap",
				done: field("unggah"), optional: true,
				title: "Banyak dokumen sekaligus",
				body: "Tidak perlu mengetik satu per satu. Tekan <b>Import Excel</b> untuk membuka isiannya.",
			},
			!c.one("SPBE") && {
				id: "spbe", target: field("spbe"), optional: true,
				title: "Untuk SPBE mana",
				body: "Semua dokumen di berkas akan masuk ke SPBE ini, jadi pastikan pilihannya benar.",
			},
			{
				id: "berkas", target: field("unggah"), optional: true,
				title: "Pilih berkasnya",
				body: "Pakai berkas Excel atau CSV dari mySAP, atau tekan <b>Unduh template</b> lalu isi mulai baris 3. Di latihan ini tidak usah memilih berkas.",
			},
			{
				id: "periksa",
				title: "Periksa sebelum masuk",
				body: "Setelah berkas dipilih, isinya tampil dengan tanda <b>Siap</b>, <b>Belum lengkap</b>, <b>Sudah ada</b>, atau <b>Gagal</b>. Kalau kolomnya tertukar, betulkan dulu di situ.",
			},
			{
				id: "simpan", target: `${DIALOG}.bpt-dok-impor .modal-footer .btn-primary`, optional: true,
				title: "Tombol yang menyimpan",
				body: "<b>Import</b> bisa ditekan setelah ada berkas. Kalau ditekan, dokumennya <b>benar-benar masuk</b> ke daftar.",
			},
			close("Tekan × untuk menutup. Tidak ada dokumen yang masuk."),
			{
				id: "lengkapi", target: ".bpt-dokumen label:has(.f-cek)",
				title: "Cari yang belum lengkap",
				body: "Pilih <b>Belum lengkap</b> di sini untuk melihat dokumen yang datanya masih kurang, lalu tekan <b>Lengkapi</b> di barisnya.",
			},
		],
	},
];
