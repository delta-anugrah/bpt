// Wajah Gagal: the failed face scans of the SPBEs' gates with their photo, 30 days (bpt/wajah_gagal.py). The server scopes,
// sorts, pages and names everything; a photo comes from `bpt.wajah_gagal.foto`, never a file URL. A failed read is one inline
// line, never a dialog. Look: Kejadian Gate's (fiori_kejadian.bundle.css).
import { saringDaftar, tabelServer } from "./daftar.js";
import { kata, pasangan } from "./gate_spbe.js";

frappe.provide("bpt.wajah");

const HARI = 30;
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const waktu = (s) => frappe.datetime.str_to_user(s);
const alamat = (id) => `/api/method/bpt.wajah_gagal.foto?id=${encodeURIComponent(id)}`;
const angka = (n) => Number(n).toLocaleString("id-ID");

bpt.wajah.pasang = function (page) {
	const isi = $(`<div class="bpt-kejadian bpt-wajah fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul">Wajah Gagal</h2>
			<div class="fio-subjudul">Foto scan wajah yang gagal di gate SPBE. Terhapus sendiri setelah ${HARI} hari.</div></div>
			<div class="fio-aksi"><button type="button" class="fio-tombol wg-segar">Muat ulang</button></div></div>
		<div class="fio-galat kj-galat" role="alert" hidden><span></span><button type="button" class="fio-tombol kecil">Coba lagi</button></div>
		<div class="fio-kartu kj-daftar"><div class="fio-toolbar"><h3 class="fio-toolbar-judul">Daftar wajah gagal</h3></div>
			<div class="kj-tabel"><div class="bpt-memuat">Memuat…</div></div></div></div>`).appendTo(page.main);
	const galat = isi.find(".kj-galat");
	const kini = frappe.datetime.system_datetime().slice(0, 10);
	const st = { dari: frappe.datetime.add_days(kini, 1 - HARI), sampai: kini };
	let label = { scan: {}, alasan: {} };
	let situs = {};
	let baris = [];

	const sebab = (b) => kata(label.alasan, b.alasan);
	const KOLOM = [
		{ judul: "Foto", sel: (b) => `<img class="kj-mini" src="${esc(alamat(b.id))}" alt="" loading="lazy">` },
		{ judul: "Waktu", kunci: "waktu", sel: (b) => `<button type="button" class="kj-buka" data-id="${esc(b.id)}">${esc(waktu(b.waktu))}</button>` },
		{ judul: "SPBE", kunci: "spbe", sel: (b) => `<span class="fio-utama">${esc(b.spbe)}</span><span class="fio-kecil">${esc(situs[b.spbe])}</span>` },
		{ judul: "Jenis scan", kunci: "scan", sel: (b) => esc(kata(label.scan, b.scan)) },
		{ judul: "Alasan", kunci: "alasan", sel: (b) => `${esc(sebab(b))}${b.petunjuk ? `<span class="fio-kecil">${esc(kata(label.alasan, b.petunjuk))}</span>` : ""}` },
	];
	const saring = saringDaftar(
		{ petunjuk: "SPBE atau alasan", pilih: [["spbe", "SPBE", []], ["scan", "Jenis scan", []], ["alasan", "Alasan", []]] },
		frappe.utils.debounce(() => tabel.segar(true), 300)
	);
	saring.el.prepend('<label class="kj-tgl">Dari<span class="wg-dari"></span></label><label class="kj-tgl">Sampai<span class="wg-sampai"></span></label>').insertBefore(galat);
	for (const [k, judul] of [["dari", "Dari"], ["sampai", "Sampai"]]) {
		const kotak = bpt.tanggal(saring.el.find(`.wg-${k}`), {
			nama: k, label: judul,
			ubah: () => {
				const v = kotak.get_value();
				if (v === st[k]) return; // set by the page itself
				if (!v) return void kotak.set_value(st[k]);
				st[k] = v;
				tabel.segar(true);
			},
		});
		kotak.set_value(st[k]);
	}
	const tempat = isi.find(".kj-tabel");
	const tabel = tabelServer(tempat, {
		kolom: KOLOM, urut: 1, turun: true, per: 25, atribut: () => 'class="kj-baris"',
		gagal: (e) => {
			if (e instanceof Error) console.error(e);
			tempat.find(".bpt-memuat").remove();
			galat.prop("hidden", false).find("span").text("Data belum bisa dimuat.");
		},
		ambil: async (s) => {
			const pilih = saring.nilai();
			const d = await new Promise((ok, gagal) =>
				frappe.call({ method: "bpt.wajah_gagal.daftar", type: "GET", args: { ...st, ...pilih, ...s }, silent: true, callback: (r) => ok(r.message), error: gagal })
			);
			galat.prop("hidden", true);
			({ label, spbe: situs, baris } = d);
			saring.opsi("spbe", Object.entries(situs));
			saring.opsi("scan", Object.entries(label.scan));
			// each reason with its count, the unknown ones a newer gate sent too
			const kode = [...new Set([...Object.keys(label.alasan), ...Object.keys(d.jumlah)])];
			saring.opsi("alasan", kode.map((k) => [k, `${kata(label.alasan, k)} (${angka(d.jumlah[k] || 0)})`]));
			return { ...d, pesan: Object.values(pilih).some(Boolean) ? "Tidak ada yang cocok." : "Belum ada scan wajah gagal di rentang ini." };
		},
	});

	function rinci(id) {
		const b = baris.find((x) => x.id === id);
		if (!b) return;
		const dlg = new frappe.ui.Dialog({ title: "Wajah Gagal", size: "large", fields: [{ fieldtype: "HTML", fieldname: "isi" }] });
		const gambar = $('<img class="wg-foto">').attr({ src: alamat(id), alt: `Foto scan wajah gagal, ${waktu(b.waktu)}` });
		gambar.on("error", () => gambar.replaceWith($('<p class="kj-petunjuk"></p>').text("Foto tidak bisa dimuat. Mungkin sudah terhapus.")));
		$('<div class="kj-rinci"></div>').append(gambar, pasangan([
			["Waktu", waktu(b.waktu)],
			["SPBE", `${situs[b.spbe]} (${b.spbe})`],
			["Jenis scan", kata(label.scan, b.scan)],
			["Alasan", sebab(b)],
			["Petunjuk", kata(label.alasan, b.petunjuk)],
		])).appendTo(dlg.fields_dict.isi.$wrapper.empty());
		dlg.onhide = () => dlg.$wrapper.one("hidden.bs.modal", () => {
			dlg.$wrapper.remove();
			isi.find(`[data-id="${CSS.escape(id)}"]`).trigger("focus"); // back where the keyboard was
		});
		dlg.show();
	}
	isi.on("click", ".kj-baris", function () {
		rinci(this.querySelector("[data-id]").dataset.id);
	});
	isi.find(".wg-segar").add(galat.find("button")).on("click", () => tabel.segar());
	tabel.segar();
};
