// Kejadian Gate: every vehicle that went through an SPBE's gate, with or without the gate application's process, and what
// the gate saw around it (bpt/kejadian.py; design 2026-12-29). Three tabs: Laporan (kejadian_laporan.js), Kendaraan lewat and
// Semua kejadian, live per SPBE. The server scopes, sorts, pages and names everything (`label`); values reach the page through
// textContent or escape_html. A failed read is one inline line, never a dialog. The URL holds the tab, SPBE and dates.
import { saringDaftar, tabelServer } from "./daftar.js";
import { HOLD, foto, fotoSah, kata, langsungSpbe, pasangan, teks } from "./gate_spbe.js";
import { gambarLaporan } from "./kejadian_laporan.js";

frappe.provide("bpt.kejadian");

const TAB = { laporan: "Laporan", lewat: "Kendaraan lewat", semua: "Semua kejadian" };
const CEPAT = [[1, "Hari ini"], [7, "1 minggu"], [30, "1 bulan"]]; // days, today included
const BASI = "stale"; // an answer to a question no longer asked: dropped without a word
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
const redup = (teks) => `<span class="text-muted">${esc(teks)}</span>`;
const hariIni = () => frappe.datetime.system_datetime().slice(0, 10); // the site's day, as the stored times
const tanggalSah = (s) => /^20\d\d-\d\d-\d\d$/.test(s || "") && moment(s, "YYYY-MM-DD", true).isValid();
const baca = (method, args) =>
	new Promise((ok, gagal) => frappe.call({ method: `bpt.kejadian.${method}`, type: "GET", args, silent: true, callback: (r) => ok(r.message), error: gagal }));

/** What an event says, in one line of text. A code this page does not know shows its data as it came, and so does a value
 * of an odd type: one strange event never blanks a list. */
function keterangan(b, l) {
	const d = b.data || {};
	const jalur = () => [d.lanes].flat().map(teks).filter(Boolean).join(", ");
	const sampai = () => (b.until ? `sampai ${waktu(b.until)}` : "belum tersambung lagi");
	const isi = {
		PASSAGE: () => [kata(l.process, b.process), kata(l.opened_by, b.opened_by), kata(l.reason, b.reason)],
		TAG: () => [d.tag && `tag berakhiran ${teks(d.tag)}`, jalur()],
		PLATE: () => [kata(l.by, d.by)],
		FACE: () => [d.result === "OK" ? "wajah cocok" : kata(HOLD, d.result)],
		LOOP: () => [jalur()],
		BARRIER: () => [kata(l.action, d.action), kata(l.which, d.which), kata(l.why, d.why), kata(l.result, d.result)],
		HOLD: () => [kata(HOLD, d.hold)],
		TAILGATE: () => [],
		DEVICE: () => {
			const [jenis, ...kode] = teks(d.device).split(":");
			return [[kata(l.device, jenis), kode.join(":")].filter(Boolean).join(" "), sampai()];
		},
		SYSTEM: () => [kata(l.what, d.what), d.what === "EDGE_GAP" ? sampai() : teks(d.count)],
	};
	try {
		if (Object.hasOwn(isi, b.code)) return isi[b.code]().filter(Boolean).join(", ");
	} catch (e) {
		console.warn(e);
	}
	return JSON.stringify(d);
}

bpt.kejadian.pasang = function (page, wrapper) {
	const isi = $(`<div class="bpt-kejadian fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul">Kejadian Gate</h2>
			<div class="fio-subjudul">Kendaraan yang lewat gate SPBE, dan mana yang lewat tanpa proses di aplikasi gate.</div></div>
			<div class="fio-aksi"><span class="fio-status info">Langsung</span></div></div>
		<div class="fio-tab" role="tablist" aria-label="Kejadian Gate">${Object.entries(TAB)
			.map(([k, t]) => `<button type="button" role="tab" data-tab="${k}">${t}</button>`).join("")}</div>
		<div class="fio-filter kj-saring">
			<div class="kj-cepat" role="group" aria-label="Rentang waktu">${CEPAT
				.map(([n, t]) => `<button type="button" class="fio-tombol kecil" data-hari="${n}" aria-pressed="false">${t}</button>`).join("")}</div>
			<label class="kj-tgl">Dari<span class="kj-dari"></span></label>
			<label class="kj-tgl">Sampai<span class="kj-sampai"></span></label>
			<label class="kj-label-spbe" style="display: none">SPBE<select class="form-control input-sm kj-spbe"></select></label>
			<div class="fio-filter-ujung kj-unduh"></div></div>
		<div class="fio-galat kj-galat" role="alert" hidden><span></span><button type="button" class="fio-tombol kecil">Coba lagi</button></div>
		<div class="kj-lembar" data-lembar="laporan" role="tabpanel"><div class="kj-angka"></div>
			<div class="fio-kartu kj-daftar kj-tanpa" hidden><div class="fio-toolbar"><h3 class="fio-toolbar-judul">Daftar kendaraan tanpa proses</h3><span class="kj-hanya" hidden></span></div>
				<div class="kj-tabel"></div></div></div>
		${["lewat", "semua"].map((k) => `<div class="kj-lembar" data-lembar="${k}" role="tabpanel" hidden>
			<div class="fio-kartu kj-daftar"><div class="fio-toolbar"><h3 class="fio-toolbar-judul">${TAB[k]}</h3><span class="kj-hanya" hidden></span></div>
				<div class="kj-tabel"></div></div></div>`).join("")}
		<div class="fio-kartu fio-kosong kj-nihil" hidden>Belum ada SPBE yang bisa Anda lihat.</div></div>`).appendTo(page.main);
	const st = { tab: "laporan", spbe: null, dari: hariIni(), sampai: hariIni() };
	let keadaan = 0; // raised on every change of the SPBE or the dates: an answer to an older question is dropped
	let label = null;
	let lukisan = null; // the report on screen, as JSON: drawn again only when a figure changed
	const lembar = (k) => isi.find(`[data-lembar="${k}"]`);
	const angka = lembar("laporan").find(".kj-angka")[0];

	// ---- the state on the screen and in the URL
	const cepat = () => CEPAT.find(([n]) => st.sampai === hariIni() && st.dari === frappe.datetime.add_days(hariIni(), 1 - n))?.[0];
	let jumlahCepat = 1; // the pressed range, which moves with the day on a screen left open
	function geser() {
		if (!jumlahCepat || st.sampai === hariIni()) return false;
		Object.assign(st, { dari: frappe.datetime.add_days(hariIni(), 1 - jumlahCepat), sampai: hariIni() });
		keadaan++;
		return true;
	}
	function tampilkan(dorong = false) {
		jumlahCepat = cepat();
		isi.find("[data-hari]").each((_, b) => {
			const ya = +b.dataset.hari === jumlahCepat;
			b.setAttribute("aria-pressed", ya);
			b.classList.toggle("dipilih", ya);
		});
		isi.find("[data-tab]").each((_, b) => {
			b.classList.toggle("aktif", b.dataset.tab === st.tab);
			b.setAttribute("aria-selected", b.dataset.tab === st.tab);
		});
		for (const b of isi.find("[data-lembar]")) b.hidden = b.dataset.lembar !== st.tab; // not .each: a false answer stops it
		isi.find(".kj-unduh").toggle(st.tab === "laporan");
		if (dari.get_value() !== st.dari) dari.set_value(st.dari);
		if (sampai.get_value() !== st.sampai) sampai.set_value(st.sampai);
		if (frappe.get_route()[0] !== "kejadian-gate") return; // an answer that came after the page was left
		const q = `?${new URLSearchParams(Object.entries(st).filter(([, v]) => v))}`;
		if (q !== location.search) history[dorong ? "pushState" : "replaceState"](history.state, "", location.pathname + q);
	}
	function dariUrl() {
		const q = Object.fromEntries(new URLSearchParams(location.search));
		for (const k of Object.keys(st)) if (frappe.route_options?.[k]) q[k] = String(frappe.route_options[k]);
		frappe.route_options = {}; // or the next list opened takes them as its filters
		if (!Object.keys(st).some((k) => q[k])) return false; // the menu's link: the page as it was left
		const lama = JSON.stringify(st);
		const sah = tanggalSah(q.dari) && tanggalSah(q.sampai);
		Object.assign(st, { tab: Object.hasOwn(TAB, q.tab) ? q.tab : "laporan", spbe: q.spbe || st.spbe, dari: sah ? q.dari : hariIni(), sampai: sah ? q.sampai : hariIni() });
		jumlahCepat = cepat(); // the URL's own dates are not a pressed range to move on
		return JSON.stringify(st) !== lama;
	}
	function ubah(baru, dorong = false) {
		geser(); // before `tampilkan` forgets which range was pressed
		Object.assign(st, baru);
		tampilkan(dorong);
		muat(true);
	}

	// ---- reading
	const galat = isi.find(".kj-galat");
	async function ambil(method, args = {}) {
		const nomor = keadaan;
		galat.prop("hidden", true);
		let d;
		try {
			d = await baca(method, { spbe: st.spbe || undefined, dari: st.dari, sampai: st.sampai, ...args });
		} catch (e) {
			throw nomor === keadaan ? e : new Error(BASI);
		}
		if (nomor !== keadaan) throw new Error(BASI);
		label = d.label;
		return d;
	}
	// a failed read, or an answer that could not be drawn in `tempat`
	function gagal(e, tempat) {
		if (e?.message === BASI) return;
		if (e instanceof Error) console.error(e);
		tempat.find(".bpt-memuat").remove();
		galat.prop("hidden", false).find("span").text("Data belum bisa dimuat.");
	}
	// the SPBEs, the dates the server used (a reversed or too long range is put right) and the photo right, from a list's answer
	function terapkan(d) {
		isi.find(".kj-nihil").prop("hidden", d.spbe.length > 0);
		isi.children(".kj-saring, .kj-lembar").toggleClass("kj-sembunyi", !d.spbe.length);
		if (!d.spbe.length) return;
		if (st.spbe && !d.spbe.some((s) => s.name === st.spbe)) {
			ubah({ spbe: null }); // not one the user reads: the first one instead
			throw new Error(BASI);
		}
		Object.assign(st, { spbe: st.spbe || d.spbe[0].name, dari: d.dari, sampai: d.sampai });
		ruang.pindah(st.spbe);
		const sel = isi.find(".kj-spbe");
		const html = d.spbe.map((s) => `<option value="${esc(s.name)}">${esc(s.nama_spbe || s.name)} (${esc(s.mor || "-")})</option>`).join("");
		if (sel.data("html") !== html) sel.data("html", html).html(html);
		sel.val(st.spbe);
		isi.find(".kj-label-spbe").toggle(d.spbe.length > 1); // one SPBE: nothing to choose
		isi.toggleClass("kj-tanpa-foto", !d.boleh_foto).find(".kj-hanya").prop("hidden", d.boleh_foto).text("Foto hanya untuk Pertamina");
		tampilkan();
	}
	let giliran = 0; // only the newest report is drawn
	async function muatLaporan() {
		const nomor = ++giliran;
		try {
			const d = await ambil("laporan");
			if (nomor !== giliran || !d.spbe) return; // no SPBE, or a foreign one: the list's answer handles it
			const json = JSON.stringify(d);
			if (json === lukisan) return;
			gambarLaporan(angka, d, (hari) => ubah({ dari: hari, sampai: hari }, true));
			lukisan = json;
			lembar("laporan").find(".kj-tanpa").prop("hidden", !d.kartu.total);
		} catch (e) {
			if (nomor === giliran) gagal(e, $(angka));
		}
	}
	// `baru`: another SPBE, range or tab, so from page 1 with the loading mark; without it a quiet refresh
	function muat(baru = false) {
		if (geser()) tampilkan();
		if (baru) {
			keadaan++;
			lukisan = null;
			const t = lembar(st.tab);
			t.find(st.tab === "laporan" ? ".kj-angka" : ".kj-tabel").html('<div class="bpt-memuat">Memuat…</div>');
			if (st.tab === "laporan") t.find(".kj-tanpa").prop("hidden", true);
			tabel[st.tab].lupa();
		}
		if (st.tab === "laporan") muatLaporan();
		tabel[st.tab].segar(baru);
	}

	// ---- the three lists
	const bukaRinci = (b) => `<button type="button" class="kj-buka" data-id="${esc(b.id)}">${esc(waktu(b.at))}</button>`;
	const KOLOM = {
		foto: { judul: "Foto", sel: (b) => {
			const url = [b.foto_cctv, b.foto_plat].find(fotoSah);
			return url ? `<img class="kj-mini" src="${esc(url)}" alt="" loading="lazy">` : bpt.warna.kosong();
		} },
		waktu: { judul: "Waktu", kunci: "at", sel: bukaRinci },
		plat: { judul: "Plat", kunci: "plate", sel: (b) => (b.plate ? `<span class="fio-utama">${esc(b.plate)}</span>` : b.code === "PASSAGE" ? redup("Tidak terbaca") : bpt.warna.kosong())
			+ (b.tag_plate && b.tag_plate !== b.plate ? `<span class="fio-kecil">tag: ${esc(b.tag_plate)}</span>` : "") },
		perusahaan: { judul: "Perusahaan", kunci: "company_name", sel: (b) => (b.company_name ? esc(b.company_name) : b.plate && !b.vehicle_id ? redup("Kendaraan lain") : bpt.warna.kosong()) },
		arah: { judul: "Arah", kunci: "direction", sel: (b) => (b.direction ? esc(kata(label.direction, b.direction)) : redup(label.direction[""])) },
		cara: { judul: "Cara palang dibuka", kunci: "opened_by", sel: (b) => esc(kata(label.opened_by, b.opened_by)) },
		proses: { judul: "Proses", kunci: "process", sel: (b) => {
			const warna = { YES: "positif", NO: "negatif" }[b.process] || "kritis";
			return `<span class="fio-status ${warna}">${esc(kata(label.process, b.process))}</span>${b.reason ? `<span class="fio-kecil">${esc(kata(label.reason, b.reason))}</span>` : ""}`;
		} },
		kode: { judul: "Kejadian", kunci: "code", sel: (b) => `<span class="fio-utama">${esc(kata(label.code, b.code))}</span>` },
		isi: { judul: "Keterangan", sel: (b) => `<span class="kj-ket">${esc(keterangan(b, label)) || bpt.warna.kosong()}</span>` },
	};
	const nanti = frappe.utils.debounce((k) => tabel[k].segar(true), 300);
	const saring = {
		lewat: saringDaftar({ petunjuk: "Plat atau perusahaan", pilih: [["process", "Proses", []], ["opened_by", "Cara palang dibuka", []]] }, () => nanti("lewat")),
		semua: saringDaftar({ petunjuk: "Plat atau perusahaan", pilih: [["code", "Kejadian", []]] }, () => nanti("semua")),
	};
	const buat = (k, method, args, kolom, kosong) =>
		tabelServer(lembar(k).find(".kj-tabel"), {
			kolom: kolom.map((x) => KOLOM[x]), urut: 1, turun: true, per: 25, atribut: () => 'class="kj-baris"',
			gagal: (e) => gagal(e, lembar(k).find(".kj-tabel")),
			ambil: async (s) => {
				const d = await ambil(method, { ...args(), ...s });
				terapkan(d);
				for (const [f, l] of [["process", d.label.process], ["opened_by", d.label.opened_by], ["code", d.label.code]])
					if (saring[k]?.el.find(`[data-saring="${f}"]`).length) saring[k].opsi(f, Object.entries(l));
				return { ...d, pesan: kosong || (Object.values(args()).some(Boolean) ? "Tidak ada yang cocok." : "Belum ada kejadian di rentang ini.") };
			},
		});
	const tabel = {
		laporan: buat("laporan", "lewat", () => ({ process: "NO" }), ["foto", "waktu", "plat", "perusahaan", "arah", "cara"], "Tidak ada kendaraan tanpa proses di rentang ini."),
		lewat: buat("lewat", "lewat", saring.lewat.nilai, ["foto", "waktu", "plat", "perusahaan", "arah", "proses", "cara"]),
		semua: buat("semua", "semua", saring.semua.nilai, ["foto", "waktu", "kode", "isi", "plat", "perusahaan"]),
	};
	for (const k of ["lewat", "semua"]) lembar(k).prepend(saring[k].el);

	// ---- one event: its photos, its facts and what the gate saw around it
	function rinci(id) {
		const dlg = new frappe.ui.Dialog({ title: "Detail Kejadian", size: "large", fields: [{ fieldtype: "HTML", fieldname: "isi" }] });
		const kotak = $('<div class="kj-rinci bpt-dok-detail"><div class="bpt-memuat">Memuat…</div></div>').appendTo(dlg.fields_dict.isi.$wrapper.empty());
		dlg.onhide = () => {
			dlg.$wrapper.one("hidden.bs.modal", () => {
				dlg.$wrapper.remove();
				isi.find(`.kj-lembar:not([hidden]) [data-id="${CSS.escape(id)}"]`).trigger("focus"); // back where the keyboard was
			});
		};
		dlg.show();
		baca("rinci", { id }).then((d) => {
			const k = d.kejadian;
			if (!k) return kotak.empty().append($('<div class="fio-kosong"></div>').text("Kejadian ini sudah tidak ada."));
			const l = d.label;
			dlg.set_title(esc(kata(l.code, k.code)));
			kotak.empty();
			const boleh = Object.keys(d.foto).length > 0;
			const gambar = [["cctv", "Foto gate (CCTV)"], ["plat", "Foto plat"], ["kunjungan_masuk", "Kunjungan: masuk"], ["kunjungan_keluar", "Kunjungan: keluar"]]
				.map(([f, judul]) => [foto(d.foto[f], judul), judul]).filter(([a]) => a);
			if (gambar.length)
				$('<div class="kj-foto"></div>').append(gambar.map(([a, judul]) => $("<figure></figure>").append(a, $("<figcaption></figcaption>").text(judul)))).appendTo(kotak);
			const pesan = !boleh ? "Foto hanya untuk Pertamina" : kata(l.photo_note, k.photo_note) || (gambar.length || k.code !== "PASSAGE" ? "" : "Belum ada foto.");
			if (pesan) $('<p class="kj-petunjuk"></p>').text(pesan).appendTo(kotak);
			const lewat = k.code === "PASSAGE";
			kotak.append(pasangan([
				["Waktu", waktu(k.at)],
				...(k.until ? [["Sampai", waktu(k.until)]] : []),
				...(lewat ? [
					["Proses", [kata(l.process, k.process), kata(l.reason, k.reason)].filter(Boolean).join(": ")],
					["Cara palang dibuka", kata(l.opened_by, k.opened_by)],
					["Arah", kata(l.direction, k.direction)],
				] : [["Keterangan", keterangan(k, l)]]),
				["Plat", k.plate || (lewat ? "Tidak terbaca" : "")],
				...(k.tag_plate ? [["Plat dari tag RFID", k.tag_plate]] : []),
				["Perusahaan", k.company_name],
				["Terdaftar", k.plate ? (k.vehicle_id ? "Truk terdaftar" : "Kendaraan lain") : ""],
				["Jalur", k.lane],
			]));
			$("<h4></h4>").text("Kejadian di sekitarnya").appendTo(kotak);
			if (!d.sekitar.length) $('<p class="kj-petunjuk"></p>').text("Tidak ada kejadian lain dalam 2 menit sebelum dan sesudahnya.").appendTo(kotak);
			else {
				const ul = $('<ul class="kj-sekitar"></ul>').appendTo(kotak);
				for (const x of d.sekitar)
					$("<li></li>").append($("<time></time>").text(waktu(x.at)), $("<div></div>").append(
						$("<b></b>").text(kata(l.code, x.code)), $("<span></span>").text([x.plate, keterangan(x, l)].filter(Boolean).join(", ")))).appendTo(ul);
			}
			if (d.terpotong) $('<p class="kj-petunjuk"></p>').text("Sebagian kejadian tidak ditampilkan karena terlalu banyak.").appendTo(kotak);
		}).catch(() => kotak.empty().append($('<div class="fio-galat"></div>').text("Data belum bisa dimuat. Tutup, lalu coba lagi.")));
	}

	// ---- the controls
	const dari = bpt.tanggal(isi.find(".kj-dari"), { nama: "dari", label: "Dari", ubah: () => tanggalDipilih("dari", dari) });
	const sampai = bpt.tanggal(isi.find(".kj-sampai"), { nama: "sampai", label: "Sampai", ubah: () => tanggalDipilih("sampai", sampai) });
	function tanggalDipilih(k, kotak) {
		const v = kotak.get_value();
		if (v === st[k]) return; // set by the page itself
		if (!tanggalSah(v)) return void kotak.set_value(st[k]);
		ubah({ [k]: v });
	}
	bpt.unduh.pasang(isi.find(".kj-unduh"), { laporan: () => "kejadian_gate", saringan: () => ({ spbe: st.spbe, dari: st.dari, sampai: st.sampai }) });
	isi.on("click", "[data-tab]", function () {
		if (this.dataset.tab !== st.tab) ubah({ tab: this.dataset.tab }, true);
	});
	isi.on("click", "[data-hari]", function () {
		ubah({ dari: frappe.datetime.add_days(hariIni(), 1 - this.dataset.hari), sampai: hariIni() });
	});
	isi.on("change", ".kj-spbe", function () {
		ubah({ spbe: this.value });
	});
	isi.on("click", ".kj-baris", function (e) {
		if (e.target.closest("button") || !String(getSelection())) rinci(this.querySelector("[data-id]").dataset.id); // not while a plate is being copied
	});
	galat.find("button").on("click", () => muat(true));
	const ruang = langsungSpbe(wrapper, frappe.utils.debounce(() => muat(), 500));
	frappe.router.on("change", () => {
		if (frappe.get_route()[0] !== "kejadian-gate") return;
		const baru = geser(); // before the URL's own dates, if it has any
		if (dariUrl() || baru) ubah({});
		else tampilkan();
	});
	dariUrl();
	ubah({});
};
