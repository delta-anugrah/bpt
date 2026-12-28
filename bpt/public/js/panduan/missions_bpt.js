// Panduan: the BPT missions. Practice never writes: a step may open a list, a row, a tab or an empty form, while a
// button that saves, sends, uploads or downloads is only lit and explained (no `act`).
// `optional` steps are skipped when their part is not there (an empty list, no map for a one-BPT account).
const LIVE = ".bpt-live-host >>> "; // the twin, the map and the buttons over them each have a shadow root
const REPORT = '.page-container[data-page-route="query-report"]';
const list = (dt) => `.page-container[data-page-route^="List/${dt}/"]`;
const form = (dt) => `.page-container[data-page-route="${dt}"]`;
const row = (dt) => `${list(dt)} .list-row-container .list-subject a[data-name]`;
const search = (c, desk) =>
	c.phone ? "Tekan tombol panah untuk memunculkan kotak pencarian, lalu isi yang mau dicari." : desk;

const live = {
	id: "bpt-live",
	group: "BPT",
	when: (c) => c.fitur("bpt_live") && c.page("bpt-live"),
	title: "Lihat bengkel dalam 3D",
	about: "Lihat isi bengkel dalam bentuk 3D, lengkap dengan angka hari ini.",
	done: "Layarnya bisa digeser untuk melihat dari sisi lain, dan diperbesar pakai roda mouse atau dua jari.",
	steps: () => [
		{
			// first on purpose: this button only shows once the opening logo is gone, so the rest waits for the map or twin
			id: "kembali",
			route: ["bpt-live"],
			target: `${LIVE}.kembali`,
			title: "Tombol kembali",
			body: "Tombol ini untuk mundur, sampai keluar dari BPT Live. Ingat tempatnya, karena menu samping tidak tampil di sini.",
		},
		{
			id: "mor",
			target: `${LIVE}.kartu.mor`,
			act: "tap",
			done: `${LIVE}.pin.besar`,
			optional: true,
			title: "Pilih wilayah",
			body: "Peta dibagi per <b>MOR</b>. Tekan kartu yang menyala untuk mendekat ke wilayahnya.",
		},
		{
			id: "warna",
			target: `${LIVE}.legenda`,
			optional: true,
			title: "Arti warna titik",
			body: "Satu titik satu BPT. Merah masih <b>Manual</b>, biru <b>Semi Otomatis</b>, hijau <b>Otomatis Penuh</b>.",
		},
		{
			id: "bpt",
			target: `${LIVE}.pin.besar`,
			act: "tap",
			done: `${LIVE}.kembali:not(.gelap)`, // back in sight only when the twin is open
			optional: true,
			title: "Buka satu BPT",
			body: "Tekan titik yang menyala untuk masuk ke bengkelnya.",
		},
		{
			id: "angka",
			target: `${LIVE}#kpis`,
			optional: true, // a region without a BPT stays on the map
			title: "Angka hari ini",
			body: "Lihat berapa tabung yang dikerjakan dan berapa yang lolos. Tanggal datanya tertulis di sini juga.",
		},
		{
			id: "stasiun",
			target: `${LIVE}#tbody tr[data-st]`,
			act: "tap",
			done: `${LIVE}#panel [data-close]`,
			optional: true, // the table is hidden on a narrow screen
			title: "Buka satu stasiun",
			body: "Ini daftar tempat kerja di bengkel, urut dari awal sampai akhir. Tekan baris yang menyala.",
		},
		{
			id: "rincian",
			target: `${LIVE}#panel:has([data-close])`,
			optional: true,
			title: "Isi stasiunnya",
			body: "Lihat stasiunnya jalan atau tidak, dan berapa tabung yang lewat hari ini. Tanda <b>×</b> menutup rincian ini.",
		},
		{
			id: "peta",
			target: `${LIVE}.aksi .peta`,
			optional: true, // only with two or more BPTs
			title: "Pindah ke BPT lain",
			body: "Tekan <b>Peta</b> kapan saja untuk kembali ke peta dan memilih bengkel lain.",
		},
	],
};

const reports = {
	id: "laporan",
	group: "BPT",
	when: (c) => c.fitur("dasbor") || c.fitur("rekap") || c.fitur("status_stasiun"),
	title: "Baca Laporan BPT",
	about: "Lihat hasil kerja bengkel dalam grafik dan tabel.",
	done: "Semua laporan ini ada di ikon Laporan, tinggal ganti tanggalnya.",
	steps: (c) => {
		const download = c.fitur("unduh") && !c.phone && {
			id: "unduh",
			target: `${REPORT} .inner-group-button[data-label="Unduh"]`,
			optional: true,
			title: "Simpan laporannya",
			body: "Lewat <b>Unduh</b>, laporan yang sedang tampil bisa disimpan jadi <b>Excel</b> atau <b>PDF</b>. Saringannya ikut terbawa.",
		};
		return [
			c.fitur("dasbor") && [
				{
					id: "dasbor-tanggal",
					route: ["dasbor-proses"],
					target: '.page-container[data-page-route="dasbor-proses"] .page-form',
					title: "Pilih tanggalnya",
					body: `Atur <b>Dari Tanggal</b>${c.one("BPT") ? " dan <b>Sampai Tanggal</b>" : ", <b>Sampai Tanggal</b>, dan <b>BPT</b>"} di sini. Semua angka di bawahnya langsung ikut berubah.`,
				},
				{
					id: "dasbor-kartu",
					target: ".bpt-dasbor .kartu",
					title: "Ringkasannya",
					body: "Kotak-kotak ini angka totalnya. Cocok kalau cuma mau tahu hasilnya sekilas.",
				},
				{
					id: "dasbor-grafik",
					target: c.phone ? ".bpt-dasbor h4" : ".bpt-dasbor .kisi",
					optional: true, // no charts for dates without a retest
					title: "Grafik tiap proses",
					body: "Tiap grafik punya judul dan penjelasan singkat. Geser ke bawah untuk melihat proses lainnya.",
				},
			],
			c.fitur("rekap") && [
				{
					id: "rekap-ringkas",
					route: ["query-report", "Rekap Harian"],
					target: `${REPORT} .report-summary`,
					optional: true,
					title: "Rekap Harian",
					body: "Ini jumlah untuk semua hari yang dipilih: berapa tabung yang masuk, yang <b>Lulus</b>, dan yang <b>Afkir</b>.",
				},
				{
					id: "rekap-tabel",
					target: `${REPORT} .datatable .dt-row-header`,
					optional: true,
					title: "Rincian per hari",
					body: "Satu baris berarti satu BPT dalam satu hari. Geser ke kanan untuk melihat penyebab afkirnya.",
				},
				download,
			],
			c.fitur("status_stasiun") && [
				{
					id: "status-ringkas",
					route: ["query-report", "Status Stasiun"],
					target: `${REPORT} .report-summary`,
					optional: true,
					title: "Status Stasiun",
					body: "Lihat di sini berapa stasiun yang jalan dan berapa yang sedang berhenti.",
				},
				{
					id: "status-tabel",
					target: `${REPORT} .datatable .dt-row-header`,
					optional: true,
					title: "Cari yang bermasalah",
					body: "Kolom <b>Status</b> menunjukkan keadaan tiap stasiun, dan <b>Berhenti Sejak</b> menunjukkan mulai kapan.",
				},
				!c.fitur("rekap") && download,
			],
		];
	},
};

const history = {
	id: "riwayat-tabung",
	group: "BPT",
	when: (c) => c.fitur("retest"),
	title: "Cari riwayat tabung",
	about: "Cari satu tabung, lalu lihat kapan dites dan apa hasilnya.",
	done: "Kalau ada yang tanya soal satu tabung, tinggal cari kodenya di sini.",
	steps: (c) => [
		{
			id: "cari",
			route: ["List", "Retest Tabung", "List"],
			target: `${list("Retest Tabung")} .page-form`,
			title: "Cari tabungnya",
			body: search(c, `Isi <b>Kode Tabung</b>, atau pilih ${c.one("BPT") ? "tanggal dan" : "BPT, tanggal, dan"} statusnya. Daftarnya langsung menyesuaikan.`),
		},
		c.menu("Retest Tabung", "Retest Tabung"),
		{
			id: "saring",
			target: `${list("Retest Tabung")} .filter-section`,
			optional: true,
			title: "Urutkan",
			body: "Masih terlalu banyak? Tombol di sini mengatur urutan daftar, misalnya yang terbaru dulu.",
		},
		{
			id: "buka",
			target: row("Retest Tabung"),
			act: "tap",
			done: `${form("Retest Tabung")} .form-layout`,
			optional: true,
			title: "Buka satu catatan",
			body: "Satu baris berarti satu kali tes. Tekan yang menyala untuk melihat isinya.",
		},
		{
			id: "hasil",
			target: `${form("Retest Tabung")} .form-section.visible-section`,
			optional: true,
			title: "Hasil tesnya",
			body: "Lihat <b>Status</b>: <b>Lulus</b> atau <b>Afkir</b>. Kalau afkir, alasannya tertulis di bawahnya.",
		},
		{
			id: "jejak",
			target: `${form("Retest Tabung")} .frappe-control[data-fieldname="jejak_proses"] .grid-heading-row`,
			optional: true,
			title: "Jejak Proses",
			body: "Tabel ini mencatat stasiun yang dilewati tabung itu, urut dari awal.",
		},
		{
			id: "tabung",
			route: ["List", "Tabung LPG", "List"],
			target: `${list("Tabung LPG")} .list-row-container .list-row`,
			optional: true,
			title: "Tabungnya sekarang di mana",
			body: "Di <b>Tabung LPG</b>, satu baris berarti satu tabung. Statusnya <b>Siap Kirim</b>, <b>Beredar</b>, <b>Dalam Retest</b>, atau <b>Afkir</b>.",
		},
	],
};

const allocation = {
	id: "alokasi",
	group: "BPT",
	when: (c) => c.fitur("alokasi_lihat"),
	title: "Cek alokasi tabung",
	about: "Lihat jatah tabung per hari untuk tiap BPT.",
	done: (c) =>
		c.fitur("alokasi_ubah")
			? "Ingat, angka yang diganti di tabel ini langsung tersimpan."
			: "Kalau angkanya perlu diganti, hubungi Pertamina.",
	steps: (c) => [
		{
			id: "tabel",
			route: ["List", "Alokasi Tabung", "Report"],
			target: `${list("Alokasi Tabung")} .datatable .dt-row-header`,
			optional: true, // no rows, no table
			title: "Cara membaca tabelnya",
			body: "Satu baris berarti satu BPT. <b>Alokasi (tabung/hari)</b> adalah jatah per harinya, dan <b>Annealing</b> dicentang kalau bengkelnya punya proses itu.",
		},
		c.menu("Alokasi Tabung", "Alokasi Tabung"),
		c.anyRole("Pertamina", "Pertamina MOR", "System Manager") && { // an owner has one row, nothing to look for
			id: "cari",
			target: `${list("Alokasi Tabung")} .page-form`,
			title: "Cari BPT",
			body: search(c, `Isi nama BPT di kotak <b>ID</b>.${c.anyRole("Pertamina", "System Manager") ? " Pilih <b>MOR</b> untuk melihat satu wilayah saja." : ""}`),
		},
		c.fitur("alokasi_ubah") && {
			id: "ubah",
			target: `${list("Alokasi Tabung")} .dt-scrollable .dt-row`,
			optional: true,
			title: "Mengganti angkanya",
			body: "Nanti, tekan dua kali kotak yang mau diganti, ketik angkanya, lalu tekan Enter. <b>Langsung tersimpan</b>, jadi cek dulu barisnya.",
		},
		{
			id: "banyak",
			target: `${list("Alokasi Tabung")} .list-paging-area .btn-more`,
			optional: true,
			title: "Tampilkan lebih banyak",
			body: "Belum semua baris tampil? Tekan <b>Muat lebih banyak</b>.",
		},
	],
};

const orders = {
	id: "spk",
	group: "BPT",
	when: (c) => c.fitur("spk_lihat"),
	title: "Cek Surat Perintah Kerja (SPK)",
	about: "Lihat SPK tiap BPT dan buka dokumennya.",
	done: "SPK lama tetap ada di daftar, jadi riwayatnya bisa dilihat kapan saja.",
	steps: (c) => {
		const uploads = c.fitur("spk_ubah");
		return [
			{
				id: "cari",
				route: ["List", "Surat Perintah Kerja", "List"],
				target: `${list("Surat Perintah Kerja")} .page-form`,
				title: "Cari SPK",
				body: search(c, c.one("Alokasi Tabung") ? "Isi <b>Nomor SPK</b>." : "Isi <b>Nomor SPK</b>, atau pilih <b>BPT</b>-nya."),
			},
			c.menu("Surat Perintah Kerja", "Surat Perintah Kerja"),
			{
				id: "buka",
				target: row("Surat Perintah Kerja"),
				act: "tap",
				done: `${form("Surat Perintah Kerja")} .form-layout`,
				optional: true,
				title: "Buka satu SPK",
				body: "Yang masih dipakai bertanda <b>Berlaku</b>, yang sudah lewat <b>Kedaluwarsa</b>. Tekan nomor yang menyala.",
			},
			{
				id: "dokumen",
				target: `${form("Surat Perintah Kerja")} .frappe-control[data-fieldname="berkas"]`,
				optional: true,
				title: "Dokumennya",
				body: "Tekan nama berkasnya kapan saja untuk membuka PDF yang sudah ditandatangani.",
			},
			uploads && [
				{
					id: "baru",
					route: ["List", "Surat Perintah Kerja", "List"],
					target: `${list("Surat Perintah Kerja")} .page-head .primary-action`,
					act: "tap",
					done: `${form("Surat Perintah Kerja")} .form-layout`,
					optional: true,
					title: "Menambah SPK",
					body: "Tekan tombol ini. Formulirnya cuma dibuka, belum ada yang tersimpan.",
				},
				{
					id: "isi",
					target: `${form("Surat Perintah Kerja")} .form-section.visible-section`,
					optional: true,
					title: "Isi datanya dulu",
					body: "Nanti, isi BPT, nomor, tanggal, dan masa berlakunya sebelum memasukkan PDF.",
				},
				{
					id: "unggah",
					target: `${form("Surat Perintah Kerja")} .frappe-control[data-fieldname="berkas"]`,
					optional: true,
					title: "PDF paling akhir",
					body: "Begitu PDF dimasukkan, SPK <b>langsung tersimpan</b> dan berkasnya tidak bisa diganti. Paling besar 10 MB.",
				},
			],
		];
	},
};

const stations = {
	id: "stasiun",
	group: "BPT",
	when: (c) => c.fitur("stasiun") && c.anyRole("Pemilik BPT", "BPT User", "System Manager"),
	title: "Catat stasiun berhenti",
	about: "Ganti status stasiun waktu mesinnya rusak atau dirawat.",
	done: "Jangan lupa kembalikan statusnya ke Produksi begitu stasiunnya jalan lagi.",
	steps: (c) => [
		{
			id: "cari",
			route: ["List", "Workstation", "List"],
			target: `${list("Workstation")} .page-form`,
			title: "Cari stasiunnya",
			body: search(c, "Semua stasiun ada di daftar ini. Pakai kotak di sini untuk mencari namanya."),
		},
		c.menu("Workstation", "Daftar Stasiun"),
		{
			id: "buka",
			target: row("Workstation"),
			act: "tap",
			done: `${form("Workstation")} .form-layout`,
			optional: true,
			title: "Buka satu stasiun",
			body: "Tekan nama yang menyala.",
		},
		{
			id: "tab",
			target: `${form("Workstation")} .form-tabs .nav-link[data-fieldname="workstation_status_tab"]`,
			act: "tap",
			done: `${form("Workstation")} .frappe-control[data-fieldname="status"]`,
			optional: true,
			title: "Buka Status Stasiun",
			body: "Statusnya ada di bagian ini. Tekan <b>Status Stasiun</b>.",
		},
		{
			id: "status",
			target: `${form("Workstation")} .frappe-control[data-fieldname="status"]`,
			optional: true,
			title: "Ganti statusnya di sini",
			body: "Nanti, pilih <b>Bermasalah</b> kalau mesinnya rusak, atau <b>Pemeliharaan</b> kalau sedang dirawat.",
		},
		{
			id: "simpan",
			target: `${form("Workstation")} .page-head .primary-action`,
			optional: true,
			title: "Lalu simpan",
			body: "Status baru berlaku sesudah <b>Simpan</b> ditekan. Di latihan ini tidak perlu ditekan.",
		},
		{
			id: "berhenti",
			route: ["List", "Downtime Entry", "List"],
			target: `${list("Downtime Entry")} .page-form`,
			title: "Catatannya terisi sendiri",
			body: "Begitu stasiunnya jalan lagi, lama berhentinya masuk ke <b>Stasiun Berhenti</b>. Tidak perlu diketik.",
		},
	],
};

// an SPBE's own stations: the same screens, under SPBE; an account with both sides sees the one above
const spbeStations = {
	...stations,
	id: "stasiun-spbe",
	group: "SPBE",
	when: (c) => c.fitur("stasiun") && c.anyRole("Pemilik SPBE", "SPBE User") && !stations.when(c),
};

const stock = {
	id: "stok",
	group: "BPT",
	when: (c) => c.fitur("stok"),
	title: "Cek stok gudang",
	about: "Lihat sisa barang di gudang dan keluar masuknya.",
	done: "Mau tahu sisanya, buka Stok Gudang. Mau tahu ke mana perginya, buka Buku Stok.",
	steps: (c) => [
		{
			id: "gudang",
			route: ["query-report", "Stock Projected Qty"],
			target: `${REPORT} .page-form`,
			title: "Stok Gudang",
			body: "Layar ini menunjukkan sisa barang sekarang. Pilih gudang atau barangnya di sini kalau cuma mau lihat satu.",
		},
		c.menu("Stock Projected Qty", "Stok Gudang"),
		{
			id: "sisa",
			target: `${REPORT} .datatable .dt-row-header`,
			optional: true,
			title: "Cara membacanya",
			body: "Satu baris berarti satu barang. Sisanya ada di kolom <b>Jumlah Sekarang</b>, geser ke kanan kalau belum kelihatan.",
		},
		{
			id: "buku",
			route: ["query-report", "Stock Ledger"],
			target: `${REPORT} .page-form`,
			title: "Buku Stok",
			body: "Di sini terlihat barang yang masuk dan keluar, lengkap dengan waktunya. Atur tanggalnya dulu supaya daftarnya pendek.",
		},
		{
			id: "catatan",
			route: ["List", "Stock Entry", "List"],
			target: row("Stock Entry"),
			act: "tap",
			done: `${form("Stock Entry")} .form-layout`,
			optional: true,
			title: "Stok Masuk & Keluar",
			body: "Tiap baris adalah satu catatan barang masuk atau keluar. Tekan yang menyala.",
		},
		{
			id: "barang",
			target: `${form("Stock Entry")} .frappe-control[data-fieldname="items"] .grid-heading-row`,
			optional: true,
			title: "Isi catatannya",
			body: "Tabel ini berisi barang apa saja dan berapa jumlahnya.",
		},
	],
};

const DO = form("Delivery Note");
const delivery = {
	id: "surat-jalan",
	group: "BPT",
	when: (c) => c.fitur("kirim"),
	title: "Buat surat jalan",
	about: "Kenali cara mengirim tabung yang sudah lulus ke pelanggan.",
	done: "Kalau telanjur salah kirim, buka suratnya lalu Batalkan. Tabungnya kembali jadi Siap Kirim.",
	steps: (c) => [
		{
			id: "daftar",
			route: ["List", "Delivery Note", "List"],
			target: `${list("Delivery Note")} .page-form`,
			title: "Cari surat jalan",
			body: search(c, "Semua pengiriman ada di daftar ini. Cari lewat nama pelanggan atau statusnya."),
		},
		c.menu("Delivery Note", "Surat Jalan (DO)"),
		{
			id: "baru",
			target: `${list("Delivery Note")} .page-head .primary-action`,
			act: "tap",
			done: `${DO} .form-layout`,
			optional: true,
			title: "Buka surat baru",
			body: "Tekan tombol ini. Formulirnya cuma dibuka, belum ada yang tersimpan.",
		},
		{
			id: "pelanggan",
			target: `${DO} .frappe-control[data-fieldname="customer"]`,
			optional: true,
			title: "Kirim ke siapa",
			body: "Nanti, mulai dengan memilih pelanggannya di sini. Belum ada di pilihan? Daftarkan dulu di menu <b>Pelanggan</b>, tombol <b>Tambah Pelanggan</b>.",
		},
		!c.phone && {
			id: "isi",
			target: `${DO} .custom-actions button[data-label="Isi%20tabung%20siap%20kirim"]`,
			optional: true, // also behind the page's menu on a narrow window
			title: "Isi tabungnya sekaligus",
			body: "Tidak perlu memasukkan tabung satu per satu. Tombol <b>Isi tabung siap kirim</b> menanyakan jumlahnya, lalu memilihkan tabungnya.",
		},
		{
			id: "tabung",
			target: `${DO} .form-section[data-fieldname="bpt_sec"]`,
			optional: true,
			title: "Cek tabungnya",
			body: "Tabung yang terpilih muncul di sini. Jumlahnya harus sama dengan jumlah barang yang dikirim.",
		},
		{
			id: "kirim",
			target: `${DO} .page-head .primary-action`,
			optional: true,
			title: "Simpan, lalu Kirim",
			body: "Sesudah <b>Simpan</b>, tombolnya berubah jadi <b>Kirim</b>. Begitu dikirim, tabungnya tercatat <b>Beredar</b>, jadi di latihan ini jangan ditekan.",
		},
	],
};

export default [live, reports, history, allocation, orders, stations, spbeStations, stock, delivery];
