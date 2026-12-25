// The list table and filter bar of the pages that hold all their rows in the browser (Pengguna, Lokasi; Abel
// 2026-12-26): a click on a column title sorts, the foot pages, and both run over every row the filter lets through.
// Cells are HTML the page has already escaped; labels and options are escaped here. Look: fiori_dasar.bundle.css.
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const angka = (n) => Number(n).toLocaleString("id-ID");
const huruf = new Intl.Collator("id", { numeric: true, sensitivity: "base" });
const PER = [10, 25, 50, 100];
const PANAH = `<svg viewBox="0 0 10 14" width="8" height="11" aria-hidden="true"><path class="naik" d="M5 0 9 5H1z"/><path class="turun" d="M5 14 1 9h8z"/></svg>`;
const rapat = (s) => String(s ?? "").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** Every typed word is in one of the texts; spaces and punctuation don't count ("b1234xy" finds "B 1234 XY"). */
export const cocok = (kata, teks) =>
	String(kata ?? "").split(/\s+/).map(rapat).filter(Boolean).every((k) => teks.some((t) => rapat(t).includes(k)));

/** `nilai(b)` order, `turun` descending; an empty value stays last both ways. */
export function urutNilai(baris, nilai, turun) {
	const hampa = (v) => v === null || v === undefined || v === "";
	return baris
		.map((b) => [nilai(b), b])
		.sort(([a], [b]) => {
			if (hampa(a) || hampa(b)) return hampa(a) - hampa(b);
			const beda = typeof a === "number" && typeof b === "number" ? a - b : huruf.compare(a, b);
			return turun ? -beda : beda;
		})
		.map(([, b]) => b);
}

/**
 * A table card's body in `tempat` (a jQuery node). `kolom`: [{judul, sel(b) -> HTML, nilai(b) (no sorting without it),
 * angka}]; `urut` the index of the column sorted first; `atribut(b)` the row's attributes. Answers `isi(baris, pesan,
 * keAwal)`: draws the rows, or `pesan` when there are none; `keAwal` goes back to page 1 (a changed filter).
 */
export function tabelDaftar(tempat, { kolom, urut = 0, turun = false, per = 25, atribut = () => "" }) {
	const s = { urut, turun, per, mulai: 0 };
	let semua = [];
	let pesan = "";
	function gambar(fokus) {
		if (s.mulai >= semua.length) s.mulai = Math.max(0, Math.ceil(semua.length / s.per) - 1) * s.per;
		const hal = urutNilai(semua, kolom[s.urut].nilai, s.turun).slice(s.mulai, s.mulai + s.per);
		const kepala = kolom
			.map((k, i) => {
				const arah = i === s.urut ? ` aria-sort="${s.turun ? "descending" : "ascending"}"` : "";
				const judul = k.nilai ? `<button type="button" class="fio-urut" data-urut="${i}">${esc(k.judul)}${PANAH}</button>` : esc(k.judul);
				return `<th scope="col"${k.angka ? ' class="fio-angka"' : ""}${arah}>${judul}</th>`;
			})
			.join("");
		const badan = hal
			.map((b) => `<tr ${atribut(b)}>${kolom.map((k) => `<td${k.angka ? ' class="fio-angka"' : k.judul ? "" : ' class="aksi"'}>${k.sel(b)}</td>`).join("")}</tr>`)
			.join("");
		const html = semua.length
			? `<div class="fio-gulir"><table class="fio-tabel"><thead><tr>${kepala}</tr></thead><tbody>${badan}</tbody></table></div>
				<div class="fio-kaki"><span>${angka(s.mulai + 1)} sampai ${angka(Math.min(s.mulai + s.per, semua.length))} dari ${angka(semua.length)}</span>
				<label>Baris per halaman<select class="form-control input-sm" data-per>${PER.map((n) => `<option${n === s.per ? " selected" : ""}>${n}</option>`).join("")}</select></label>
				<button type="button" class="fio-tombol kecil" data-geser="-1"${s.mulai ? "" : " disabled"}>Sebelumnya</button>
				<button type="button" class="fio-tombol kecil" data-geser="1"${s.mulai + s.per < semua.length ? "" : " disabled"}>Berikutnya</button></div>`
			: `<div class="fio-kosong pesan">${esc(pesan)}</div>`;
		// redrawn only on a change, so a page that refreshes by itself never closes a dropdown or takes the focus
		if (tempat.data("html") !== html) tempat.data("html", html).html(html);
		if (fokus) tempat.find(fokus).trigger("focus");
	}
	tempat.on("click", "[data-urut]", function () {
		const i = +this.dataset.urut;
		Object.assign(s, { turun: s.urut === i && !s.turun, urut: i, mulai: 0 });
		gambar(`[data-urut="${i}"]`);
	});
	tempat.on("click", "[data-geser]", function () {
		s.mulai = Math.max(0, s.mulai + +this.dataset.geser * s.per);
		gambar(`[data-geser="${this.dataset.geser}"]`);
		tempat.find(".fio-gulir").scrollTop(0);
	});
	tempat.on("change", "[data-per]", function () {
		Object.assign(s, { per: +this.value, mulai: 0 });
		gambar();
	});
	return {
		isi(baris, teksKosong, keAwal = false) {
			semua = baris;
			pesan = teksKosong;
			if (keAwal) s.mulai = 0;
			gambar();
		},
		lupa: () => tempat.removeData("html"), // the page wrote something else in `tempat` (Memuat…)
	};
}

/**
 * The filter bar: a search box, one dropdown per `pilih` ([kunci, label, [[nilai, teks], …]]) starting at "Semua", and
 * "Hapus saringan" once something is set. `ubah()` runs on every change; `nilai()` answers {cari, <kunci>: value}.
 */
export function saringDaftar({ petunjuk, pilih = [] }, ubah) {
	const opsi = (daftar) => [["", "Semua"], ...daftar].map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("");
	const el = $(`<div class="fio-filter" role="search"><label class="cari">Cari<input type="search" class="form-control input-sm cari" autocomplete="off" placeholder="${esc(petunjuk)}"></label>${pilih
		.map(([k, label, daftar]) => `<label>${esc(label)}<select class="form-control input-sm" data-saring="${esc(k)}">${opsi(daftar)}</select></label>`)
		.join("")}<button type="button" class="fio-tombol transparan bersih" hidden>Hapus saringan</button></div>`);
	const kolom = () => el.find("input.cari, select[data-saring]");
	const nilai = () => ({
		cari: el.find("input.cari").val().trim(),
		...Object.fromEntries(pilih.map(([k]) => [k, el.find(`[data-saring="${k}"]`).val() || ""])),
	});
	const segar = () => {
		el.find(".bersih").prop("hidden", !Object.values(nilai()).some(Boolean));
		ubah();
	};
	el.on("input", "input.cari", segar).on("change", "select[data-saring]", segar);
	el.on("click", ".bersih", () => {
		kolom().val("");
		segar();
		el.find("input.cari").trigger("focus");
	});
	return {
		el,
		nilai,
		// choices known only once the rows are here; the picked one stays when it still exists
		opsi(k, daftar) {
			const sel = el.find(`[data-saring="${k}"]`);
			const html = opsi(daftar);
			if (sel.data("html") === html) return;
			const lama = sel.val();
			sel.data("html", html).html(html).val(daftar.some(([v]) => v === lama) ? lama : "");
		},
	};
}
