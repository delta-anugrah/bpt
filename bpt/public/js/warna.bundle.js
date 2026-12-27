// One colour per meaning on every Desk screen (Abel 2026-12-14). Frappe colours a Select pill only for English
// words ("Active", "Open"), so every Indonesian value was gray. Status: green normal, orange waiting, red a
// problem to act on, gray done or no longer used, blue information. Sides and roles: Pertamina blue, BPT purple,
// SPBE cyan, our team pink, a site PC gray. Used by the list scripts and the pages (bengkel, pengguna, kendaraan).
frappe.provide("bpt.warna");

bpt.warna.WARNA = {
	// a site PC (Perangkat Lokasi) and an account
	Aktif: "green",
	"Menunggu aktivasi": "orange",
	"Belum lapor": "orange",
	"Tidak lapor": "red",
	Dicabut: "gray",
	Nonaktif: "gray",
	// an operator's OTP (the owner's Pengguna screen)
	Terdaftar: "green",
	Belum: "orange",
	// the camera's second reader (Baca Kamera): status and spot check
	Menunggu: "orange",
	"Dibaca nexio": "green",
	"Dibaca Claude": "green",
	"AI Benar": "green",
	"Dibaca Tim": "green",
	"Tidak Terbaca": "red",
	"Lewat Batas": "red",
	Benar: "green",
	Salah: "red",
	Dikoreksi: "blue",
	// SPBE gate data (Data Kendaraan)
	"Di dalam": "blue",
	Selesai: "green",
	Batal: "gray",
	Diblokir: "red",
	Diizinkan: "green",
	Ditolak: "red",
	"Belum dipakai": "blue",
	Dipakai: "orange",
	// sides, then roles by side
	BPT: "purple",
	SPBE: "cyan",
	Pertamina: "blue",
	"Pertamina MOR": "blue",
	"Admin Pertamina": "blue",
	"Pemilik BPT": "purple",
	"BPT User": "purple",
	"Pemilik SPBE": "cyan",
	"SPBE User": "cyan",
	"System Manager": "pink",
	"PC BPT": "gray",
	"Gate SPBE": "gray",
};

// a coloured pill; "-" when empty. `filter` (a list's fieldname) makes a click filter the list by it
// own keys only: a value such as "constructor" must not read Object.prototype
bpt.warna.warna = (teks) => (Object.hasOwn(bpt.warna.WARNA, teks) ? bpt.warna.WARNA[teks] : "gray");

bpt.warna.pil = (teks, filter) => {
	if (!teks) return bpt.warna.kosong();
	const t = frappe.utils.escape_html(teks);
	const tampil = frappe.utils.escape_html(__(teks)); // the role Pertamina reads "Pertamina Pusat" (setup.TERJEMAHAN)
	const saring = filter ? ` filterable" data-filter="${filter},=,${t}` : "";
	return `<span class="indicator-pill no-indicator-dot bpt-pil ${bpt.warna.warna(teks)} ellipsis${saring}"><span class="ellipsis">${tampil}</span></span>`;
};

// several values in one text ("Pemilik BPT, Pemilik SPBE"): one pill each
bpt.warna.pil_banyak = (teks) =>
	teks
		? `<span class="bpt-pil-banyak">${String(teks).split(", ").map((t) => bpt.warna.pil(t)).join(" ")}</span>`
		: bpt.warna.kosong();

bpt.warna.kosong = () => `<span class="text-muted">-</span>`;

// the same pill as a DOM node, its text through textContent (pages that never build HTML from data, Data Kendaraan);
// `warna` overrides the table's colour (an override's "<hold>: Ditolak" by its action)
bpt.warna.elemen = (teks, warna) => {
	const s = document.createElement("span");
	s.className = `indicator-pill no-indicator-dot bpt-pil ${warna || bpt.warna.warna(teks)}`;
	s.textContent = teks;
	return s;
};

// a list formatter: a link-like value that filters on click, "-" when empty
bpt.warna.atau_strip = (fieldname) => (value) => {
	if (!value) return bpt.warna.kosong();
	const v = frappe.utils.escape_html(value);
	return `<a class="filterable ellipsis" data-filter="${fieldname},=,${v}">${v}</a>`;
};
