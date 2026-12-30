// A small Lucide icon before every Desk button's label (Abel 2026-12-25), Frappe's own and ours: the first word of an
// Indonesian button says what it does, so one table here covers them all and a button redrawn with `.text()` gets its icon
// back. Only the look: the label's text, title and handlers stay. A button with an icon of its own, a tab, a switch or a
// menu item is left alone; a word not in the table gets none (`node tools/ikon_desk.mjs` lists those).
frappe.provide("bpt.ikon");

const IKON = [
	[/^(muat|tampilkan) lebih\b/i, "chevron-down"],
	[/^daftar misi\b/i, "list"],
	[/^(tambah|buat|daftar(kan)?|pt baru|spbe baru|baris baru)\b/i, "plus"],
	[/^(simpan|submit|kirim ulang)\b/i, "save"],
	[/^hapus saringan\b/i, "x"],
	[/^(kelola|ubah|edit|ganti|atur|lengkapi|sesuaikan|isi)\b/i, "pencil"],
	[/^(hapus|bersihkan|kosongkan|discard|buang)\b/i, "trash-2"],
	[/^(batal|batalkan|tutup|tidak|cabut|nonaktifkan|tolak)\b/i, "x"],
	[/^(unduh|download|ambil|ekspor)\b/i, "download"],
	[/^(import|impor|unggah|upload|lampirkan)\b/i, "upload"],
	[/^(reset|kembalikan|hasilkan|coba lagi|muat ulang|segarkan|update|perbarui|ulangi|refresh)\b/i, "refresh-cw"],
	[/^riwayat\b/i, "history"],
	[/^sandi\b/i, "key-round"],
	[/^pasang\b/i, "link"],
	[/^salin\b/i, "copy"],
	[/^cetak\b/i, "printer"],
	[/^pilih gambar\b/i, "image"],
	[/^(cari|periksa)\b/i, "search"],
	[/^(lihat|buka|tampilkan)\b/i, "eye"],
	[/^sembunyikan\b/i, "eye-off"],
	[/^layar penuh\b/i, "maximize"],
	[/^(simulasi|tes|uji)\b/i, "flask-conical"],
	[/^kirim\b/i, "send"],
	[/^(jeda|hentikan)\b/i, "pause"],
	[/^(lanjutkan|jalankan|mulai|putar)\b/i, "play"],
	[/^(lanjut|berikutnya)\b/i, "arrow-right"],
	[/^(kembali|sebelumnya|semua pt)\b/i, "arrow-left"],
	[/^(ya|ok|oke|aktifkan|setujui|terapkan|tandai|selesai|pilih|jadikan)\b/i, "check"],
	[/^truk\b/i, "truck"],
	[/^baca\b/i, "scan-text"],
	[/^(hari ini|1 minggu|1 bulan)$/i, "calendar"],
];
const TOMBOL = "button.btn, a.btn, .fio-tombol, button.tombol";
const LEWATI = "[role=tab], [role=switch], .dropdown-item, .btn-link, .btn-paging, .saklar button";

const untuk = (teks) => IKON.find(([pola]) => pola.test(teks))?.[1];

// drawn inline from Desk's own Lucide sprite: a `<use>` finds nothing inside BPT Live's and SPBE Live's shadow roots.
// The sprite's line breaks go, so the button's text stays exactly its label
const svg = (nama) => {
	const s = document.getElementById("icon-" + nama);
	return s && `<svg class="bpt-ikon" width="16" height="16" viewBox="${s.getAttribute("viewBox") || "0 0 24 24"}" fill="none" stroke="currentColor"
		stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${s.innerHTML.replace(/\s*\n\s*/g, "")}</svg>`;
};

/** Give every button under `akar` that has a label and no icon its own. */
bpt.ikon.pasang = (akar = document, pilih = TOMBOL) => {
	for (const b of akar.querySelectorAll(pilih)) {
		if (b.matches(LEWATI) || b.querySelector("svg, img, i, .icon")) continue;
		const ikon = svg(untuk(b.textContent.trim()));
		if (ikon) b.insertAdjacentHTML("afterbegin", ikon);
	}
};

// one pass per frame however many nodes a page draws; the icons it adds need no second pass
let antre = 0;
new MutationObserver(() => {
	antre ||= requestAnimationFrame(() => {
		antre = 0;
		bpt.ikon.pasang();
	});
}).observe(document.documentElement, { childList: true, subtree: true });
