// Kejadian Gate's report: the cards, what is missing from the figures, the charts and the "paling sering" table, drawn from
// one answer of bpt.kejadian.laporan. The words come from the answer's `label`. The charts are plain HTML, so they take the
// Fiori tokens in both themes and their figures are read by keyboard and screen reader; every value goes in as text.
import { kata, kosong } from "./gate_spbe.js";

const angka = (n) => Number(n || 0).toLocaleString("id-ID");
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
/** "2 jam 10 menit" */
const lama = (m) => [m >= 60 && `${Math.floor(m / 60)} jam`, (m % 60 || !m) && `${m % 60} menit`].filter(Boolean).join(" ");
const tanggal = (s, bentuk) => frappe.datetime.str_to_obj(s).toLocaleDateString("id-ID", bentuk);
const TIGA = [["tanpa", "NO"], ["proses", "YES"], ["belum", "UNKNOWN"]]; // a stack from its foot up

function el(tag, kelas, isi, atribut = {}) {
	const e = document.createElement(tag);
	if (kelas) e.className = kelas;
	for (const [k, v] of Object.entries(atribut)) e.setAttribute(k, v);
	for (const x of [isi].flat()) if (x) e.append(x);
	return e;
}

function tabel(kolom, baris, angkaDari = 1) {
	const kelas = (i) => (i >= angkaDari ? "fio-angka" : "");
	return el("table", "fio-tabel", [
		el("thead", "", el("tr", "", kolom.map((k, i) => el("th", kelas(i), k, { scope: "col" })))),
		el("tbody", "", baris.map((b) => el("tr", "", b.map((v, i) => el("td", kelas(i), typeof v === "number" ? angka(v) : v || kosong()))))),
	]);
}

const kartu = (judul, kelas, isi) =>
	el("section", `fio-kartu ${kelas}`, [el("div", "fio-toolbar", el("h3", "fio-toolbar-judul", judul)), el("div", "kj-isi", isi)]);

/** The axis's top and its steps: whole numbers, at most four steps. */
function sumbu(maks) {
	const satuan = 10 ** Math.floor(Math.log10(Math.max(maks, 1)));
	const langkah = [satuan / 10, satuan / 5, satuan / 2, satuan, satuan * 2, satuan * 5].find((x) => x >= 1 && Number.isInteger(x) && maks / x <= 4);
	return { atas: Math.max(1, Math.ceil(maks / langkah)) * langkah, langkah };
}

// one tooltip for every chart. It repeats the column's own aria-label for the eye, so a screen reader skips it.
let tip = null;
function tutupTip() {
	tip?.remove();
	tip = null;
}
function bukaTip(kolom, judul, baris) {
	tutupTip();
	tip = el("div", "kj-tip", [
		el("div", "kj-tip-judul", judul),
		...baris.map(([kelas, nama, nilai]) => el("div", "kj-tip-baris", [el("i", `kj-kunci ${kelas}`), el("b", "", nilai), el("span", "", nama)])),
	], { "aria-hidden": "true" });
	document.body.append(tip);
	const r = kolom.getBoundingClientRect();
	const { offsetWidth: l, offsetHeight: t } = tip;
	tip.style.left = `${Math.max(8, Math.min(r.left + r.width / 2 - l / 2, innerWidth - l - 8))}px`;
	tip.style.top = `${r.top - t - 6 >= 8 ? r.top - t - 6 : r.bottom + 6}px`;
}

/**
 * A column chart. `kolom`: [{judul, sumbu, nilai: [n per series], buta (0..1: the part without data), butaTeks}]; `seri`:
 * [[class, name]]; `klik(i)` makes the columns buttons. One tab stop: arrows, Home and End walk the columns.
 */
function grafik(kunci, nama, kolom, seri, klik) {
	const total = (k) => k.nilai.reduce((a, b) => a + b, 0);
	const { atas, langkah } = sumbu(Math.max(...kolom.map(total)));
	const tiap = Math.ceil(kolom.length / (kolom.length > 24 ? 6 : 8));
	const bidang = el("div", "kj-bidang", kolom.map((k, i) => {
		const rinci = [...seri.map(([c, n], j) => [c, n, angka(k.nilai[j])]), ...(k.buta ? [["buta", "tanpa data", k.butaTeks]] : [])];
		const kol = el(klik ? "button" : "div", "kj-kol", [
			k.buta && el("span", "kj-buta", "", { style: `width: max(3px, ${Math.min(100, k.buta * 100)}%)` }),
			total(k) && el("span", "kj-tumpuk", seri.map(([c], j) => k.nilai[j] && el("span", `kj-seg ${c}`, "", { style: `flex-grow: ${k.nilai[j]}`, "data-n": k.nilai[j] })),
				{ style: `height: ${(total(k) / atas) * 100}%` }),
		], {
			"data-fokus": `${kunci}-${i}`, "data-total": total(k), tabindex: i ? -1 : 0, ...(klik ? { type: "button" } : { role: "img" }),
			"aria-label": `${k.judul}: ${rinci.map(([, n, v]) => `${n} ${v}`).join(", ")}${klik ? ". Tekan untuk melihatnya per jam." : ""}`,
		});
		const buka = () => bukaTip(kol, k.judul, seri.length > 1 ? [["", "Kendaraan lewat", angka(total(k))], ...rinci] : rinci);
		kol.addEventListener("pointerenter", buka);
		kol.addEventListener("focus", buka);
		kol.addEventListener("pointerleave", tutupTip);
		kol.addEventListener("blur", tutupTip);
		if (klik) kol.addEventListener("click", () => (tutupTip(), klik(i)));
		return kol;
	}), { role: "group", "aria-label": nama });
	bidang.addEventListener("keydown", (e) => {
		const semua = [...bidang.children];
		const i = semua.indexOf(e.target);
		const ke = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: semua.length - 1 }[e.key];
		if (e.key === "Escape") tutupTip();
		if (!semua[ke]) return;
		e.preventDefault();
		semua[i].tabIndex = -1;
		semua[ke].tabIndex = 0;
		semua[ke].focus();
	});
	const garis = [];
	for (let n = 0; n <= atas; n += langkah) garis.push(el("span", "", angka(n), { style: `bottom: ${(n / atas) * 100}%` }));
	const gulir = el("div", "kj-lebar", el("div", "kj-dalam", [
		bidang, el("div", "kj-x", kolom.map((k, i) => el("span", "", i % tiap ? "" : k.sumbu)), { "aria-hidden": "true" }),
	], { style: `--n: ${kolom.length}; --garis: ${(langkah / atas) * 100}%` }));
	gulir.addEventListener("scroll", tutupTip);
	return el("div", "kj-grafik", [el("div", "kj-y", garis, { "aria-hidden": "true" }), gulir]);
}

const legenda = (seri, buta) =>
	el("div", "kj-legenda", [...seri, ...(buta ? [["buta", "Tanpa data (alat putus)"]] : [])].map(([k, n]) => el("span", "", [el("i", `kj-kunci ${k}`), n])));

const sebagaiTabel = (kunci, kolom, baris) =>
	el("details", "kj-data", [el("summary", "", "Lihat angkanya"), el("div", "kj-data-tabel", tabel(kolom, baris))], { "data-buka": kunci });

function ubin(d) {
	const k = d.kartu;
	const hari = d.deret.length;
	const dulu = d.per === "hari" ? `${hari} hari sebelumnya` : d.dari === frappe.datetime.system_datetime().slice(0, 10) ? "kemarin" : "hari sebelumnya";
	const satu = (kunci, judul, nilai, banding, warna, lagi) =>
		el("div", "fio-ubin", [
			el("div", "", [el("div", "fio-ubin-judul", judul), d.utuh && el("div", "fio-ubin-sub", `${dulu} ${angka(banding)}`), lagi && el("div", "fio-ubin-sub", lagi)]),
			el("div", `fio-ubin-angka ${nilai ? warna : ""}`, [el("span", "", angka(nilai)), kunci === "tanpa" && k.total ? el("small", "", `(${Math.round((nilai / k.total) * 100)}%)`) : ""]),
		], { "data-kartu": kunci });
	const n = d.label.process;
	return el("div", "fio-ubin-baris kj-kartu", [
		satu("total", "Kendaraan lewat", k.total, d.banding.total, ""),
		satu("proses", n.YES, k.proses, d.banding.proses, "positif"),
		satu("tanpa", n.NO, k.tanpa, d.banding.tanpa, "negatif", k.tanpa ? `${angka(k.tanpa_terdaftar)} truk terdaftar, ${angka(k.tanpa - k.tanpa_terdaftar)} kendaraan lain` : ""),
		satu("belum", n.UNKNOWN, k.belum, d.banding.belum, "kritis"),
	]);
}

function catatan(d) {
	const baris = [];
	if (d.sejak && !d.utuh)
		baris.push(["kj-mulai", "", `Catatan yang tersimpan mulai ${tanggal(d.sejak, { day: "numeric", month: "long", year: "numeric" })}.`]);
	if (d.buta_menit)
		baris.push(["kj-putus", "Data tidak lengkap:",
			` ${lama(d.buta_menit)} alat putus (${d.buta.map((b) => `${b.alat} ${lama(b.menit)}`).join(", ")}). Truk yang lewat saat itu bisa tidak tercatat.`]);
	if (d.pc?.basi)
		baris.push(["kj-pc", "", d.pc.lapor
			? `PC gate belum mengirim data sejak ${waktu(d.pc.lapor)}. Kejadian sesudah itu belum masuk.`
			: "PC gate belum pernah mengirim data."]);
	return baris.length ? el("div", "kj-catatan", baris.map(([k, tebal, teks]) => el("p", k, [tebal && el("b", "", tebal), teks]))) : "";
}

/**
 * Draws the report `d` in `tempat` (an element). `hari(date)` opens one day of a chart per day. A redraw after a live
 * change keeps the opened tables and the focused column.
 */
export function gambarLaporan(tempat, d, hari) {
	tutupTip();
	const fokus = tempat.contains(document.activeElement) && document.activeElement.dataset.fokus;
	const buka = [...tempat.querySelectorAll("details[open]")].map((x) => x.dataset.buka);
	const bagian = [d.sejak && ubin(d), catatan(d)]; // zeros of a gate that never recorded are no figures
	const n = d.label.process;
	if (!d.kartu.total) bagian.push(el("div", "fio-kartu fio-kosong kj-hampa", d.sejak ? "Belum ada kendaraan lewat di rentang ini." : "Gate ini belum mengirim kejadian."));
	else {
		const jam = d.per === "jam";
		const seri = TIGA.map(([k, p]) => [k, n[p]]);
		const namaKolom = (r) => (jam ? r.label : tanggal(r.label, { weekday: "long", day: "numeric", month: "long" }));
		const lebar = jam ? 60 : 1440;
		const judul = `Kendaraan lewat per ${d.per}`;
		bagian.push(kartu(judul, "kj-deret", [
			legenda(seri, d.deret.some((r) => r.buta)),
			grafik("deret", judul, d.deret.map((r) => ({
				judul: namaKolom(r), sumbu: jam ? r.label : tanggal(r.label, { day: "numeric", month: "short" }),
				nilai: TIGA.map(([k]) => r[k]), buta: r.buta / lebar, butaTeks: lama(r.buta),
			})), seri, jam ? null : (i) => hari(d.deret[i].label)),
			jam ? "" : el("p", "kj-petunjuk", "Tekan satu hari untuk melihatnya per jam."),
			sebagaiTabel("deret", [jam ? "Jam" : "Tanggal", ...seri.map(([, x]) => x), "Tanpa data"], d.deret.map((r) => [namaKolom(r), ...TIGA.map(([k]) => r[k]), r.buta ? lama(r.buta) : "-"])),
		]));
		const cara = Object.entries(d.cara);
		const maks = Math.max(1, ...cara.map(([, x]) => x));
		const arah = Object.entries(d.arah).filter(([a, r]) => a || r.proses + r.tanpa + r.belum);
		const kecil = (teks) => `${teks} (${n.NO.toLowerCase()})`;
		const tidakAda = () => el("p", "kj-petunjuk", `Tidak ada kendaraan ${n.NO.toLowerCase()} di rentang ini.`);
		bagian.push(el("div", "kj-dua", [
			kartu(kecil("Cara palang dibuka"), "kj-cara", d.kartu.tanpa ? el("ul", "kj-batang", cara.map(([c, x]) => el("li", "", [
				el("span", "", kata(d.label.opened_by, c)), el("b", "", angka(x)), el("span", "kj-lajur", x ? el("i", "", "", { style: `width: ${(x / maks) * 100}%` }) : "", { "aria-hidden": "true" }),
			]))) : tidakAda()),
			kartu(kecil("Jam rawan"), "kj-jam", d.kartu.tanpa ? [
				grafik("jam", kecil("Jam rawan"), d.jam.map((x, j) => ({ judul: `${String(j).padStart(2, "0")}.00`, sumbu: `${String(j).padStart(2, "0")}.00`, nilai: [x] })), [["tanpa", n.NO]]),
				sebagaiTabel("jam", ["Jam", n.NO], d.jam.map((x, j) => [`${String(j).padStart(2, "0")}.00`, x])),
			] : tidakAda()),
			kartu("Masuk dan keluar", "kj-arah", [
				el("div", "kj-data-tabel", tabel(["Arah", ...seri.map(([, x]) => x)], arah.map(([a, r]) => [d.label.direction[a], ...TIGA.map(([k]) => r[k])]))),
				d.sebab.length ? el("div", "kj-sebab", [el("h4", "", `Kenapa ${n.UNKNOWN.toLowerCase()}`), el("ul", "", d.sebab.map((s) => el("li", "", [el("span", "", kata(d.label.reason, s.reason) || "tidak disebutkan"), el("b", "", angka(s.n))])))]) : "",
			]),
			kartu(`Paling sering ${n.NO.toLowerCase()}`, "kj-teratas", d.teratas.length || d.tanpa_plat ? [
				d.teratas.length ? el("div", "kj-data-tabel", tabel(["Plat", "Perusahaan", "Terakhir", "Kali"], d.teratas.map((t) => [
					el("b", "kj-plat", t.plate), el("span", "", [t.company_name, el("span", "fio-kecil", t.terdaftar ? "Truk terdaftar" : "Kendaraan lain")]), waktu(t.terakhir), t.n,
				]), 3)) : "",
				d.tanpa_plat ? el("p", "kj-petunjuk", `${angka(d.tanpa_plat)} kendaraan lain platnya tidak terbaca.`) : "",
			] : tidakAda()),
		]));
	}
	tempat.replaceChildren(...bagian.filter(Boolean));
	for (const b of tempat.querySelectorAll("details")) b.open = buka.includes(b.dataset.buka);
	if (fokus) tempat.querySelector(`[data-fokus="${fokus}"]`)?.focus({ preventScroll: true });
}
