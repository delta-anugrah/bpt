// Panduan's missions for this account: getting to know Desk and the accounts screens here, the SPBE and BPT screens in
// their own files. Which ones show follows Setelan Akses and the pages the account may open, never a role's name, so a
// switch a System Manager moves moves the guide too. Practice never saves anything: no step lights a button that writes.
import bpt from "./missions_bpt.js";
import spbe from "./missions_spbe.js";
import { find } from "./sight.js";

const esc = (t) => frappe.utils.escape_html(t);

/** The first visible `sel` whose text matches, for parts without a name of their own. */
const byText = (sel, pattern) => () => [...document.querySelectorAll(sel)].find((el) => pattern.test(el.textContent.trim()) && find(() => el)) || null;

/** What a mission may ask about this account and this screen. */
export function context() {
	const phone = window.innerWidth < 768;
	const role = (name) => frappe.user_roles.includes(name);
	const page = (name) => name in (frappe.boot.page_info || {});
	return {
		phone,
		role,
		page,
		anyRole: (...names) => names.some(role),
		fitur: (key) => (frappe.boot.bpt_fitur || []).includes(key),
		/** Shows where a page sits in the side menu; on a phone that menu is folded away. */
		menu: (linkTo, label) =>
			!phone && {
				id: `menu-${linkTo}-${label}`,
				target: `.body-sidebar .sidebar-item-container[data-id="${CSS.escape(label)}"] .item-anchor`,
				optional: true,
				title: "Menunya di sini",
				body: `Lain kali, buka halaman ini lewat menu <b>${esc(label)}</b>.`,
			},
	};
}

const TILES = {
	BPT: ["BPT", "Kondisi bengkel secara langsung: peta, gambar 3D, dan status setiap stasiun."],
	Laporan: ["Laporan", "Grafik dan rekap hasil retest tabung setiap hari."],
	Alokasi: ["Alokasi", "Jumlah tabung per hari untuk setiap BPT, dan Surat Perintah Kerja (SPK)."],
	Manufacturing: ["Stasiun", "Daftar stasiun kerja dan catatan kapan stasiun berhenti."],
	Stock: ["Persediaan", "Stok tabung dan bahan, juga Surat Jalan untuk pengiriman."],
	SPBE: ["SPBE", "Semua tentang SPBE: kondisi langsung, dokumen SPA/LO, dan truk yang datang."],
	Pengguna: ["Pengguna", "Tambah akun, atau bantu yang lupa sandi."],
	Developer: ["Developer", "Setelan sistem, khusus tim BPT Auto."],
};
const WITH_MENU = ["dasbor-proses", "dokumen-spa-lo", "laporan-spbe", "data-kendaraan", "master-spbe", "pengguna-pertamina", "pengguna-bengkel"];

const kenalan = {
	id: "kenalan",
	group: "Mulai dari sini",
	when: () => true,
	title: "Kenalan dengan BPT Auto",
	about: "Kenali halaman depan, menu, dan tombol yang paling sering dipakai.",
	done: "Sekarang tahu letak semuanya. Lanjutkan ke misi berikutnya, satu misi untuk satu halaman.",
	steps: (c) => {
		const start = WITH_MENU.find(c.page);
		const tiles = Object.entries(TILES).map(([id, [name, body]]) => ({
			id: `kotak-${id}`,
			target: `.desktop-icon[data-id="${id}"]`,
			optional: true,
			title: name,
			body,
		}));
		return [
			{ id: "halo", route: [""], target: ".bpt-sapa h1", title: "Selamat datang", body: "Ini halaman depan BPT Auto. Ikuti bagian yang <b>menyala</b>, satu per satu. Panduan ini tidak mengubah data apa pun." },
			...tiles,
			!c.phone && { id: "cari", target: "#desktop-navbar-modal-search", optional: true, title: "Cari cepat", body: "Sudah tahu nama halamannya? Ketik di sini, langsung ketemu." },
			start && [
				{ id: "asisten", route: [start], target: "#bpt-asisten >>> #fab", optional: true, title: "Tanya Asisten", body: "Bingung atau butuh angka? Tekan tombol ini, lalu <b>tanya dengan kalimat biasa</b>." },
				c.phone && { id: "buka-menu", route: [start], target: ".page-head .sidebar-toggle-btn", act: "tap", done: ".body-sidebar .sidebar-items", title: "Buka menu", body: "Di HP, daftar halaman ada di dalam menu. Tekan tombol yang menyala." },
				{ id: "menu", route: [start], target: ".body-sidebar .sidebar-items", optional: true, title: "Menu", body: "Daftar halaman ada di sini. Isinya <b>berbeda untuk setiap akun</b>, sesuai pekerjaannya." },
				{ id: "akun", target: ".body-sidebar .dropdown-navbar-user", optional: true, title: "Akun ini", body: "Tekan nama ini untuk ganti sandi atau keluar.",
					leave: () => c.phone && frappe.app.sidebar.close() },
				{ id: "pulang", target: byText(".page-head .navbar-breadcrumbs li a", /^$|desktop|beranda/i), optional: true, act: "tap", done: ".bpt-sapa", title: "Kembali ke depan", body: "Tersesat? Ikon rumah ini selalu membawa pulang ke halaman depan. Coba tekan." },
			],
			{ id: "panduan", route: [""], target: ".bpt-panduan-buka", optional: true, title: "Panduan selalu ada", body: "Lupa caranya? Buka lagi tombol <b>Panduan</b> ini kapan saja." },
		];
	},
};

/** Akun Operator and Akun Pertamina: the same screen for two managers. */
const akun = (id, page, fitur, title, add, who, scope) => ({
	id,
	group: "Akun",
	when: (c) => c.page(page) && c.fitur(fitur),
	title,
	about: `Tambah akun ${who}, dan bantu yang lupa sandi atau ganti HP.`,
	done: "Kalau ada yang tidak bisa masuk: <b>lupa sandi</b> pakai Sandi sementara, <b>ganti HP</b> pakai Reset OTP.",
	steps: (c) => [
		{ id: "daftar", route: [page], target: () => find(".bpt-pengguna table") || find(".bpt-pengguna .tabel"), title: "Daftar akun", body: `Semua akun ${who} ada di sini. ${scope}` },
		c.menu(page, title),
		{ id: "tambah", target: byText(".page-head button", new RegExp(`^${add}$|^Tambah$`)), act: "tap", done: ".modal.show .modal-body", optional: true, title: `Tombol ${add}`, body: "Ada orang baru? Mulai dari sini. Coba tekan, <b>belum ada yang tersimpan</b>." },
		{ id: "formulir", target: ".modal.show .modal-body", optional: true, title: "Isi data orangnya", body: "Isi email dan namanya, lalu pilih tempat atau perannya. Setelah disimpan, muncul <b>sandi sementara</b> untuk diberikan ke orangnya.",
			leave: () => $(".modal.show").modal("hide") },
		{ id: "ubah", target: byText(".bpt-pengguna button", /^Ubah$/), optional: true, title: "Ubah", body: "Salah nama, pindah tempat, atau sudah tidak bekerja lagi? Ubah di sini. Akun yang tidak dipakai cukup <b>dimatikan</b>." },
		{ id: "sandi", target: byText(".bpt-pengguna button", /^Sandi sementara$/), optional: true, title: "Lupa sandi", body: "Tombol ini membuat sandi baru yang berlaku <b>24 jam</b>. Orangnya wajib menggantinya saat masuk." },
		{ id: "otp", target: byText(".bpt-pengguna button", /^Reset OTP$/), optional: true, title: "Ganti HP", body: "Kode OTP ada di HP orangnya. Kalau HP-nya ganti atau hilang, tekan ini supaya ia bisa <b>scan QR baru</b> saat masuk." },
	],
});

const accounts = [
	akun("akun-operator", "pengguna-bengkel", "pengguna_bengkel", "Akun Operator", "Tambah Operator", "operator", "Yang tampil cuma orang di perusahaan sendiri."),
	akun("akun-pertamina", "pengguna-pertamina", "pengguna_pertamina", "Akun Pertamina", "Tambah Pengguna", "Pertamina", "Akun yang sudah dimatikan tampil lebih pudar."),
];

export const ALL = [kenalan, ...spbe, ...bpt, ...accounts];

/** This account's missions, in the order to do them. */
export const mine = (c = context()) => ALL.filter((m) => m.when(c));
