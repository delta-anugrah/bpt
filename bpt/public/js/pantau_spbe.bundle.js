// Pantau SPBE: one SPBE's whole day (bpt/pantau.py; design 2026-12-30). Flags, six cards and six tabs; the server judges,
// sorts, pages and words everything. Values reach the page through textContent or escape_html, a failed read is one inline
// line, never a dialog. The URL holds the SPBE, the day and the tab. Today refreshes live.
import { saringDaftar, tabelServer } from "./daftar.js";
import { foto, fotoSah, langsungSpbe, pasangan, status, WARNA_BUKA } from "./gate_spbe.js";
import { bukaKejadian } from "./kejadian_rinci.js";

frappe.provide("bpt.pantau");

const TAB = { waktu: "Semua", periksa: "Kendaraan", tanpa: "Tanpa proses", data: "Data", pakai: "Login", alat: "Alat" };
const SEGAR = 60000; // ms between two refreshes of today while the page is on screen
const BASI = "stale"; // an answer to a question no longer asked
const WARNA = { lolos: "positif", gagal: "negatif", izin: "kritis", lewati: "info", rekaman: "info", ragu: "kritis", tidak: "netral", kosong: "negatif" }; // no record is red (Abel 2026-12-31)
const WARNA_PROSES = { "Lewat proses": "positif", "Tanpa proses": "negatif", "Belum pasti": "kritis", "Sedang dicek": "info" };
const WARNA_ALAT = { putus: "negatif", pulih: "kritis", aman: "positif", belum: "netral" };
const NADA = { buruk: "negatif", awas: "kritis", baik: "positif", info: "info" };
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const angka = (n) => Number(n).toLocaleString("id-ID");
const jam = (s) => (s ? s.slice(11, 19).replaceAll(":", ".") : "");
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
const hariIni = () => frappe.datetime.system_datetime().slice(0, 10);
const tanggalSah = (s) => /^20\d\d-\d\d-\d\d$/.test(s || "") && moment(s, "YYYY-MM-DD", true).isValid();
const isiAtau = (s) => (s === null || s === undefined || s === "" ? bpt.warna.kosong() : esc(s));
const kecil = (s) => (s ? `<span class="fio-kecil">${esc(s)}</span>` : "");
const baca = (method, args) =>
	new Promise((ok, gagal) => frappe.call({ method: `bpt.pantau.${method}`, type: "GET", args, silent: true, callback: (r) => ok(r.message), error: gagal }));

const buka = (b, teks) => `<button type="button" class="kj-buka" data-id="${esc(b.id)}">${esc(teks)}</button>`;
const mini = { judul: "Foto", sel: (b) => {
	const url = (b.foto || []).find(fotoSah);
	return url ? `<img class="kj-mini" src="${esc(url)}" alt="" loading="lazy">` : bpt.warna.kosong();
} };
const polos = (judul, kunci) => ({ judul, kunci, sel: (b) => isiAtau(b[kunci]) });
const bilang = (judul, kunci) => ({ judul, kunci, angka: true, sel: (b) => (b[kunci] === null ? bpt.warna.kosong() : angka(b[kunci])) });
const cek = (judul, kunci) => ({ judul, kunci, sel: (b) => status(b[kunci].t, WARNA[b[kunci].s]) + kecil(b[kunci].ket) });
const pukul = (kunci = "at", judul = "Jam") => ({ judul, kunci, sel: (b) => (b[kunci] ? esc(jam(b[kunci])) : bpt.warna.kosong()) });
const pukulBuka = { judul: "Jam", kunci: "at", sel: (b) => buka(b, jam(b.at)) };
const plat = { judul: "Plat", kunci: "plat", sel: (b) => (b.plat ? `<span class="fio-utama">${esc(b.plat)}</span>` : '<span class="text-muted">Tidak terbaca</span>') };
const KOLOM = {
	waktu: [
		{ judul: "Jam", kunci: "at", sel: (b) => (b.kejadian || b.foto?.length ? buka(b, jam(b.at)) : esc(jam(b.at))) },
		{ judul: "Jenis", kunci: "jenis", sel: (b) => esc(JENIS[b.jenis] || b.jenis) },
		{ judul: "Kejadian", kunci: "teks", sel: (b) => `<span class="kj-ket">${b.nada ? `<span class="fio-status ${NADA[b.nada]}">${esc(b.teks)}</span>` : esc(b.teks)}</span>` },
		polos("Oleh", "oleh"),
	],
	periksa: [
		pukulBuka, { judul: "Arah", kunci: "arah", sel: (b) => isiAtau(["Masuk", "Keluar"].includes(b.arah) ? b.arah : "") }, { ...plat, sel: (b) => plat.sel(b) + kecil(b.perusahaan) }, // the crew is in the dialog
		cek("RFID", "rfid"), cek("Kamera plat", "plat_"), cek("Face ID", "wajah"), cek("Dokumen", "dokumen"), cek("Palang", "palang"),
		{ judul: "Catatan", sel: (b) => `<span class="kj-ket">${[b.proses && b.proses !== "Lewat proses" && status(b.proses, WARNA_PROSES[b.proses]) + kecil(b.sebab), b.catatan && esc(b.catatan)].filter(Boolean).join("; ") || bpt.warna.kosong()}</span>` },
	],
	tanpa: [
		mini, pukulBuka, plat, { judul: "Perusahaan", kunci: "perusahaan", sel: (b) => isiAtau(b.perusahaan || (b.plat && !b.terdaftar ? "Kendaraan lain" : "")) },
		polos("Arah", "arah"), { judul: "Palang dibuka", kunci: "cara", sel: (b) => (b.cara ? status(b.cara, WARNA_BUKA[b.kode_cara]) : bpt.warna.kosong()) },
	],
	data: [pukul(), polos("Jenis", "jenis"), { judul: "Nama atau nomor", kunci: "nama", sel: (b) => `<span class="fio-utama">${isiAtau(b.nama)}</span>` },
		polos("Aksi", "aksi"), polos("Oleh", "oleh"), polos("Dari", "asal")],
	pakai: [{ judul: "Nama", kunci: "nama", sel: (b) => `<span class="fio-utama">${esc(b.nama)}</span>${b.nama === b.id || b.id.startsWith("tablet:") ? "" : kecil(b.id)}` }, polos("Peran", "peran"),
		pukul("awal", "Login pertama"), pukul("akhir", "Login terakhir"), bilang("Jumlah login", "kali"), bilang("Gagal", "gagal"), bilang("Data diisi", "data")],
	alat: [{ judul: "Alat", kunci: "nama", sel: (b) => `<span class="fio-utama">${esc(b.nama)}</span>` },
		{ judul: "Keadaan", kunci: "keadaan", sel: (b) => `<span class="fio-status ${WARNA_ALAT[b.kode_keadaan]}">${esc(b.keadaan)}</span>` },
		bilang("Menit putus", "menit"), bilang("Berapa kali", "kali"), { judul: "Jam putus", kunci: "akhir", sel: (b) => `<span class="kj-ket">${isiAtau(b.rincian)}</span>` }],
};
const JENIS = { masuk: "Login", data: "Data", kendaraan: "Kendaraan", periksa: "Pemeriksaan", palang: "Palang", alat: "Alat" };
const SARING = {
	waktu: ["Plat, nama, atau kata", [["jenis", "Jenis", []]]],
	periksa: ["Plat, perusahaan, atau AMT", [["arah", "Arah", []], ["hasil", "Hasil", []]]],
	tanpa: ["Plat atau perusahaan", [["cara", "Palang dibuka", []], ["arah", "Arah", []]]],
	data: ["Nama, nomor, atau pembuat", [["jenis", "Jenis", []], ["aksi", "Aksi", []], ["asal", "Dari", []]]],
	pakai: ["Nama atau peran", []],
	alat: ["Nama alat", []],
};
const NIHIL = {
	waktu: "Belum ada kejadian pada hari ini.", periksa: "Belum ada kendaraan yang tercatat lewat.", tanpa: "Tidak ada kendaraan tanpa proses yang tercatat.",
	data: "Tidak ada data yang dibuat atau diubah.", pakai: "Belum ada akun untuk lokasi ini.", alat: "Belum ada catatan alat.",
};

bpt.pantau.pasang = function (page, wrapper) {
	const tim = frappe.user.has_role("System Manager"); // the devices are our team's only (pantau._untuk)
	if (!tim) delete TAB.alat;
	const isi = $(`<div class="bpt-pantau bpt-kejadian fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul">Pantau SPBE</h2>
			<div class="fio-subjudul">Kegiatan satu SPBE dalam satu hari.</div></div>
			<div class="fio-aksi"><span class="fio-status info pt-langsung">Langsung</span></div></div>
		<div class="fio-filter kj-saring">
			<label class="kj-label-spbe">SPBE<select class="form-control input-sm pt-spbe"></select></label>
			<label class="kj-tgl">Tanggal<span class="pt-tgl"></span></label>
			<div class="kj-cepat" role="group" aria-label="Pindah hari">
				<button type="button" class="fio-tombol kecil" data-geser="-1">Sebelumnya</button>
				<button type="button" class="fio-tombol kecil" data-geser="1">Berikutnya</button>
				<button type="button" class="fio-tombol kecil" data-geser="0">Hari ini</button></div>
			<div class="fio-filter-ujung pt-unduh"></div></div>
		<div class="fio-galat kj-galat" role="alert" hidden><span></span><button type="button" class="fio-tombol kecil">Coba lagi</button></div>
		<div class="pt-badan"><div class="pt-tanda" role="group" aria-label="Yang perlu dilihat"></div>
			<div class="fio-ubin-baris pt-kartu"><div class="bpt-memuat">Memuat…</div></div>
			<div class="fio-tab" role="tablist" aria-label="Pantau SPBE">${Object.entries(TAB)
				.map(([k, t]) => `<button type="button" role="tab" data-tab="${k}">${t}</button>`).join("")}</div>
			${Object.keys(TAB).map((k) => `<div class="kj-lembar" data-lembar="${k}" role="tabpanel" aria-label="${TAB[k]}" hidden>
				${k === "alat" ? '<div class="fio-kartu kj-isi pt-pc"></div>' : ""}
				<p class="kj-catatan pt-catatan" hidden></p><div class="fio-kartu kj-daftar"><div class="kj-tabel"></div></div></div>`).join("")}</div>
		<div class="fio-kartu fio-kosong kj-nihil" hidden>Belum ada SPBE yang bisa Anda lihat.</div></div>`).appendTo(page.main);
	const st = { spbe: null, tanggal: hariIni(), tab: "waktu" };
	let keadaan = 0; // raised when the SPBE or the day changes: an older answer is dropped
	let ikutHari = true; // today was chosen: a page left open past midnight moves on
	let mau = {}; // a flag's filter, set once the tab's choices are here
	const barisTab = {}; // the rows on screen, for their dialog
	const lembar = (k) => isi.find(`[data-lembar="${k}"]`);

	function tampilkan(dorong = false) {
		for (const b of isi.find("[data-tab]")) {
			b.classList.toggle("aktif", b.dataset.tab === st.tab);
			b.setAttribute("aria-selected", b.dataset.tab === st.tab);
		}
		for (const b of isi.find("[data-lembar]")) b.hidden = b.dataset.lembar !== st.tab;
		isi.find('[data-geser="1"], [data-geser="0"]').prop("disabled", st.tanggal >= hariIni());
		isi.find(".pt-langsung").prop("hidden", st.tanggal !== hariIni());
		if (tanggal.get_value() !== st.tanggal) tanggal.set_value(st.tanggal);
		if (frappe.get_route()[0] !== "pantau-spbe") return;
		const q = `?${new URLSearchParams(Object.entries(st).filter(([, v]) => v))}`;
		if (q !== location.search) history[dorong ? "pushState" : "replaceState"](history.state, "", location.pathname + q);
	}
	function dariUrl() {
		const q = Object.fromEntries(new URLSearchParams(location.search));
		for (const k of Object.keys(st)) if (frappe.route_options?.[k]) q[k] = String(frappe.route_options[k]);
		frappe.route_options = {}; // or the next list opened takes them as its filters
		if (!Object.keys(st).some((k) => q[k])) return false; // the menu's link: the page as it was left
		const lama = JSON.stringify(st);
		Object.assign(st, { spbe: q.spbe || st.spbe, tanggal: tanggalSah(q.tanggal) && q.tanggal < hariIni() ? q.tanggal : hariIni(), tab: Object.hasOwn(TAB, q.tab) ? q.tab : "waktu" });
		ikutHari = st.tanggal === hariIni();
		return JSON.stringify(st) !== lama;
	}
	function geser() {
		if (!ikutHari || st.tanggal === hariIni()) return false;
		st.tanggal = hariIni();
		keadaan++;
		return true;
	}
	function ubah(baru, dorong = false) {
		Object.assign(st, baru);
		ikutHari = st.tanggal === hariIni();
		tampilkan(dorong);
		muat(true);
	}

	// ---- reading
	const galat = isi.find(".kj-galat");
	async function ambil(method, args = {}) {
		const nomor = keadaan;
		let d;
		try {
			d = await baca(method, { spbe: st.spbe || undefined, tanggal: st.tanggal, ...args });
		} catch (e) {
			throw nomor === keadaan ? e : new Error(BASI);
		}
		if (nomor !== keadaan) throw new Error(BASI);
		return d;
	}
	function gagal(e, tempat) {
		if (e?.message === BASI) return;
		if (e instanceof Error) console.error(e);
		tempat.find(".bpt-memuat").remove();
		galat.prop("hidden", false).find("span").text("Data belum bisa dimuat.");
	}
	let giliran = 0;
	async function muatRingkasan() {
		const nomor = ++giliran;
		try {
			const d = await ambil("ringkasan");
			if (nomor === giliran) gambar(d);
		} catch (e) {
			if (nomor === giliran) gagal(e, isi.find(".pt-kartu"));
		}
	}
	function gambar(d) {
		isi.find(".kj-nihil").prop("hidden", d.spbe.length > 0);
		isi.children(".kj-saring, .pt-badan").toggleClass("kj-sembunyi", !d.spbe.length);
		if (!d.spbe.length) return;
		if (!d.pilih) return ubah({ spbe: d.spbe[0].name }); // not one the user reads
		Object.assign(st, { spbe: d.pilih, tanggal: d.tanggal });
		ruang.pindah(d.pilih);
		const sel = isi.find(".pt-spbe");
		const html = d.spbe.map((s) => `<option value="${esc(s.name)}">${esc(s.nama_spbe || s.name)} (${esc(s.mor || "-")})</option>`).join("");
		if (sel.data("html") !== html) sel.data("html", html).html(html);
		sel.val(d.pilih);
		isi.find(".kj-label-spbe").toggle(d.spbe.length > 1);
		isi.find(".pt-tanda").empty().append(d.tanda.map((t) =>
			$(`<button type="button" class="pt-bendera ${NADA[t.nada] || "info"}"></button>`).attr("data-kode", t.kode).text(t.teks).on("click", () => {
				mau = t.saring || {};
				saring[t.bagian].el.find("input.cari, select[data-saring]").val("");
				ubah({ tab: t.bagian }, true);
			})));
		isi.find(".pt-kartu").empty().append(d.kartu.map((k) => {
			const kemarin = k.kemarin === null ? "Kemarin: belum ada data" : `Kemarin: ${[k.kemarin_awalan, angka(k.kemarin)].filter(Boolean).join(" ")}`;
			const buruk = ["tanpa", "alat"].includes(k.kunci) && k.nilai > 0;
			const u = $('<button type="button" class="fio-ubin pt-ubin"></button>').attr({ "data-kartu": k.kunci }).on("click", () => ubah({ tab: k.bagian }, true));
			const nilai = $("<span></span>").addClass(`fio-ubin-angka${buruk ? " negatif" : ""}`);
			if (k.nilai === null) nilai.addClass("pt-belum").text("Belum ada data");
			else nilai.append(k.awalan ? $("<small></small>").text(`${k.awalan} `) : "", $("<span></span>").text(angka(k.nilai)), k.satuan ? $("<small></small>").text(k.satuan) : "");
			return u.append($('<span class="fio-ubin-judul"></span>').text(k.judul), nilai, $('<span class="fio-ubin-sub"></span>').text(k.ket), $('<span class="fio-ubin-sub"></span>').text(k.nilai === null && k.kemarin === null ? "" : kemarin));
		}));
		const pc = isi.find(".pt-pc").empty();
		if (!d.pc.length) pc.text("Belum ada PC SPBE yang terdaftar di lokasi ini.");
		for (const p of d.pc)
			pc.append(pasangan([
				["PC gate sekarang", `${p.nama} (${p.online ? "tersambung" : p.lapor ? "tidak lapor" : "belum pernah lapor"})`], ["Terakhir lapor", waktu(p.lapor)],
				["Versi aplikasi gate", p.versi_app], ["Versi agen", p.versi_agen],
				["Data menunggu dikirim", p.antrian ? `${angka(p.antrian)}${p.tertua ? `, tertua ${waktu(p.tertua)}` : ""}` : "Tidak ada"],
				["Data ditolak", p.karantina ? angka(p.karantina) : "Tidak ada"],
			]));
		tampilkan();
	}
	// `baru`: another SPBE, day or tab, so from page 1 with the loading mark; without it a quiet refresh
	function muat(baru = false) {
		if (geser()) baru = true;
		tampilkan();
		galat.prop("hidden", true);
		if (baru) {
			keadaan++;
			lembar(st.tab).find(".kj-tabel").html('<div class="bpt-memuat">Memuat…</div>');
			tabel[st.tab].lupa();
		}
		muatRingkasan();
		tabel[st.tab].segar(baru);
	}

	// ---- the six lists
	const nanti = frappe.utils.debounce((k) => tabel[k].segar(true), 300);
	const saring = {}, tabel = {};
	for (const k of Object.keys(TAB)) {
		const [petunjuk, pilih] = SARING[k];
		saring[k] = saringDaftar({ petunjuk, pilih }, () => nanti(k));
		saring[k].el.insertBefore(lembar(k).find(".kj-daftar"));
		const tempat = lembar(k).find(".kj-tabel");
		tabel[k] = tabelServer(tempat, {
			kolom: KOLOM[k], urut: Math.max(0, KOLOM[k].findIndex((x) => x.kunci === "at")), turun: k !== "alat" && k !== "pakai", per: 25,
			atribut: (b) => (b.kejadian || b.foto?.length || k === "periksa" ? `class="kj-baris" data-baris="${esc(b.id)}"` : ""),
			gagal: (e) => gagal(e, tempat),
			ambil: async (s) => {
				const { cari, ...pilihan } = { ...saring[k].nilai(), ...mau };
				const d = await ambil("daftar", { bagian: k, cari, saring: JSON.stringify(pilihan), ...s });
				for (const [f, l] of Object.entries(d.opsi)) saring[k].opsi(f, l);
				for (const [f, v] of Object.entries(mau)) saring[k].el.find(`[data-saring="${f}"]`).val(v);
				if (Object.keys(mau).length) saring[k].el.find(".bersih").prop("hidden", false);
				mau = {};
				lembar(k).find(".pt-catatan").text(d.catatan).prop("hidden", !d.catatan);
				barisTab[k] = d.baris;
				return { ...d, pesan: cari || Object.values(pilihan).some(Boolean) ? "Tidak ada yang cocok." : NIHIL[k] };
			},
		});
	}

	// ---- one truck's checks, or a photo of a visit without a gate event
	function bukaTruk(b) {
		const dlg = new frappe.ui.Dialog({ title: esc(b.rfid ? b.plat || "Plat tidak terbaca" : "Kejadian"), size: "large", fields: [{ fieldtype: "HTML", fieldname: "isi" }] });
		const kotak = $('<div class="kj-rinci bpt-dok-detail"></div>').appendTo(dlg.fields_dict.isi.$wrapper.empty());
		dlg.onhide = () => dlg.$wrapper.one("hidden.bs.modal", () => {
			dlg.$wrapper.remove();
			isi.find(`[data-id="${CSS.escape(b.id)}"]:visible`).first().trigger("focus");
		});
		const gambar = (b.foto || []).map((u) => foto(u, "Foto gate")).filter(Boolean);
		if (gambar.length) $('<div class="kj-foto"></div>').append(gambar.map((a) => $("<figure></figure>").append(a))).appendTo(kotak);
		const satu = (c) => $(status([c.t, c.ket].filter(Boolean).join(": "), WARNA[c.s]))[0];
		kotak.append(pasangan(b.rfid ? [
			["Waktu", waktu(b.at)], ["Arah", b.arah], ["Perusahaan", b.perusahaan], ["AMT", b.amt], ["Proses", b.proses && $(status([b.proses, b.sebab].filter(Boolean).join(": "), WARNA_PROSES[b.proses]))[0]],
			...(b.catatan ? [["Catatan", b.catatan]] : []),
		] : [["Waktu", waktu(b.at)], ["Kejadian", b.teks], ["Oleh", b.oleh]]));
		if (b.rfid)
			kotak.append($("<h4></h4>").text("Hasil pemeriksaan"), pasangan([
				["RFID", satu(b.rfid)], ["Kamera plat", satu(b.plat_)], ["Face ID", satu(b.wajah)], ["Dokumen", satu(b.dokumen)], ["Palang", satu(b.palang)],
			]));
		if (b.kejadian)
			$('<button type="button" class="fio-tombol">Lihat kejadian gate</button>').appendTo(kotak).on("click", () => {
				dlg.$wrapper.one("hidden.bs.modal", () => bukaKejadian(b.kejadian, isi));
				dlg.hide();
			});
		dlg.show();
	}
	isi.on("click", ".kj-baris", function (e) {
		if (!e.target.closest("button") && String(getSelection())) return; // a plate is being copied
		const b = barisTab[st.tab]?.find((x) => x.id === this.dataset.baris);
		if (!b) return;
		if (st.tab === "periksa" || !b.kejadian) bukaTruk(b);
		else bukaKejadian(b.kejadian, isi);
	});

	// ---- the controls
	const tanggal = bpt.tanggal(isi.find(".pt-tgl"), { nama: "tanggal", label: "Tanggal", ubah: () => {
		const v = tanggal.get_value();
		if (v === st.tanggal) return; // set by the page itself
		if (!tanggalSah(v) || v > hariIni()) return void tanggal.set_value(st.tanggal);
		ubah({ tanggal: v });
	} });
	bpt.unduh.pasang(isi.find(".pt-unduh"), { laporan: () => "pantau_spbe", saringan: () => ({ spbe: st.spbe, tanggal: st.tanggal }) });
	isi.on("click", "[data-tab]", function () {
		if (this.dataset.tab !== st.tab) ubah({ tab: this.dataset.tab }, true);
	});
	isi.on("click", ".kj-cepat [data-geser]", function () {
		const n = +this.dataset.geser;
		const baru = n ? frappe.datetime.add_days(st.tanggal, n) : hariIni();
		if (baru <= hariIni()) ubah({ tanggal: baru });
	});
	isi.on("change", ".pt-spbe", function () {
		ubah({ spbe: this.value });
	});
	galat.find("button").on("click", () => muat(true));
	const tampak = () => frappe.get_route()[0] === "pantau-spbe" && !document.hidden;
	const ruang = langsungSpbe(wrapper, frappe.utils.debounce(() => (ikutHari || st.tanggal === hariIni()) && muat(), 500), true);
	setInterval(() => tampak() && ikutHari && muat(), SEGAR); // Desk keeps the page for its whole life: one timer
	frappe.router.on("change", () => {
		if (frappe.get_route()[0] !== "pantau-spbe") return;
		if (dariUrl()) ubah({});
		else tampilkan();
	});
	dariUrl();
	ubah({});
};
