// Bengkel (page `bengkel`, cloud only, System Manager; bpt/bengkel.py, Abel 2026-11-06): our team registers a
// bengkel (a BPT company) and later its owner and PCs, from Desk instead of the server's terminal. The server
// judges everything; this draws what `daftar` returns and calls the POST methods.
// - No error dialog: every call is silent; a `Salah` names its field in the response key `bpt_salah` and its text
//   goes under that field, anything else into the dialog's or the screen's own error line.
// - A secret (a temporary password, a PC's one-time activation code with its QR) shows once, in a dialog that
//   closes only by its own button, and is dropped (variable and DOM) when it closes. Typed passwords travel as
//   `pwd_sementara` and are never logged.
// - A PC is added with `bpt.perangkat.tambah` (a dotted name goes as is; a bare one is `bpt.bengkel.<name>`): a PC
//   BPT on a bengkel's row, a PC SPBE on a SPBE (`lokasi`, picked from `daftar().spbe`); SPBE PCs list in their
//   own "PC SPBE" section (`pc_spbe`), since they belong to no bengkel.
// - Every name is escaped (`esc`) or written with .text()/.val().
import { cocok, saringDaftar, tabelDaftar } from "./daftar.js";

frappe.provide("bpt.bengkel");

const M = "bpt.bengkel.";
const KUNCI_SALAH = "bpt_salah"; // bengkel.KUNCI_SALAH
const KOP_RAHASIA = "SIMPAN SEKARANG, tidak ditampilkan lagi"; // pasang.KOP_RAHASIA
const LAIN = "__lain__"; // the pick's "PT lain (ketik)"
const PAKET = ["Pro", "Max"];
const JENIS_PC = ["BPT", "SPBE"]; // perangkat.JENIS
const MOR = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => ({ value: String(n), label: `MOR ${n}` }));
const SANDI = ["Acak", "Ketik sendiri"];
const STATUS_RILIS = ["Uji", "Siap", "Ditarik"]; // rilis.STATUS
const RILIS_BARU = 5; // the newest releases always shown on the Rilis panel; older ones fold away
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "belum pernah");
const jam = (s) => String(s ?? "").slice(11, 16); // "YYYY-MM-DD HH:MM:SS" -> "HH:MM"
const tanggal = (s) => (s ? frappe.datetime.str_to_user(String(s).slice(0, 10), false, true) : "");
const POLA_QR = /^[A-Za-z0-9+/=]+$/; // a base64 SVG: nothing else goes into the img's src
const MENIT_BASI = 5; // perangkat.MENIT_BASI: an Aktif PC silent this long is stale (the alarm's rule)
const POLA_KODE = /^[A-Z0-9]{2,5}$/; // bengkel.RE_KODE: abbreviation and BPT/SPBE code
const POLA_KODE_SPBE = /^[A-Z0-9][A-Z0-9-]{1,19}$/; // a SPBE's kode ends up in its PC's e-mail (akun_pc._slug)
// the same texts as bengkel._cek_singkatan / _cek_kode
const SALAH_SINGKATAN = "Singkatan harus 2 sampai 5 huruf besar atau angka, tanpa spasi atau tanda hubung.";
const SALAH_KODE = "Kode harus 2 sampai 5 huruf besar atau angka, tanpa spasi atau tanda hubung.";
// One "Koordinat" box instead of two (Abel 2026-12-09: two boxes got typos and swaps): the "-6.8576, 107.9213" Google
// Maps copies on a right click, or a space between. Indonesia's boxes (bengkel.LINTANG, BUJUR) don't overlap, so a
// swapped pair is turned round; the server still judges the range. Null when it isn't two plain decimals.
const SALAH_KOORDINAT = "Tulis lintang lalu bujur, dipisah koma. Contoh -6.8576, 107.9213";
function uraiKoordinat(teks) {
	const a = String(teks ?? "").trim().split(/[\s,;]+/).filter(Boolean);
	if (a.length !== 2 || !a.every((x) => /^[-+]?\d{1,3}(\.\d+)?$/.test(x))) return null;
	let [lintang, bujur] = a.map(Number);
	if (lintang >= 95 && lintang <= 141 && bujur >= -11 && bujur <= 6) [lintang, bujur] = [bujur, lintang];
	return { lintang, bujur };
}
// "YYYY-MM-DD HH:MM:SS" in the system's zone -> minutes ago (both sides in the system's zone, so they compare)
const menitLalu = (s) => (s ? moment(frappe.datetime.system_datetime()).diff(moment(String(s).slice(0, 19)), "minutes") : null);
function lalu(s) {
	const m = menitLalu(s);
	if (m === null) return "belum pernah";
	if (m < 1) return "baru saja";
	if (m < 60) return `${m} menit lalu`;
	if (m < 24 * 60) return `${Math.floor(m / 60)} jam lalu`;
	return waktu(s);
}
// a PC that never reported yet is just activated (its agent's first lapor follows): yellow, not stale; one that
// stays silent is the server's alarm (`perangkat.alarm` judges it by the row's `modified`, which `daftar` doesn't send)
const basi = (p) => p.status === "Aktif" && !!p.terakhir_lapor && menitLalu(p.terakhir_lapor) >= MENIT_BASI;

// Layout (Abel 2026-12-18, docs/superpowers/specs/2026-12-18-lokasi-per-pt-design.md): the PT list (counts, a search
// box, one row per PT with its sites) and the PT view (`?pt=<Company>`: package and owners, then one section per site
// with its operators, PCs and actions). Since 2026-12-26 the list is a table with filters, sorting and pages (daftar.js),
// and the PC SPBE releases have a tab of their own (`?tab=rilis`), where the update window and pause are set too.
const CSS = `
.bpt-bengkel{padding:4px 15px 32px;--bk-hijau:var(--green-600,#16a34a);--bk-kuning:var(--yellow-500,#eab308);--bk-merah:var(--red-500,#ef4444);--bk-abu:var(--gray-400,#9ca3af)}
.bpt-bengkel .galat{color:var(--red-600);margin:4px 0}
.bpt-bengkel .galat:empty{display:none}
.bpt-bengkel .peringatan{background:var(--yellow-50,#fffbeb);color:var(--yellow-800,#92400e);border:1px solid var(--yellow-200,#fde68a);border-radius:var(--border-radius-md);padding:10px 14px;margin:8px 0}
.bpt-bengkel .ringkas{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:8px 0 16px}
.bpt-bengkel .angka{background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg);padding:12px 16px}
.bpt-bengkel .angka .nilai{font-size:1.6rem;font-weight:600;line-height:1.2;color:var(--heading-color)}
.bpt-bengkel .angka .label{color:var(--text-muted);font-size:var(--text-sm)}
.bpt-bengkel .angka.awas .nilai{color:var(--bk-merah)}
.bpt-bengkel .bagian{display:flex;align-items:center;gap:8px;margin:0 0 12px}
.bpt-bengkel .bagian .catatan{color:var(--text-muted);font-size:var(--text-sm);margin-right:auto}
.bpt-bengkel .kisi{display:grid;grid-template-columns:repeat(auto-fill,minmax(400px,1fr));gap:14px}
.bpt-bengkel .blok{background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg);display:flex;flex-direction:column}
.bpt-bengkel .situs-bagian.mati{opacity:.65}
.bpt-bengkel .kepala{display:flex;gap:12px;align-items:flex-start;padding:14px 16px 10px}
.bpt-bengkel .kepala .judul{font-weight:600;color:var(--heading-color);font-size:var(--text-md)}
.bpt-bengkel .kepala .sub{color:var(--text-muted);font-size:var(--text-sm);margin-top:2px}
.bpt-bengkel .kepala .kanan{margin-left:auto;text-align:right;flex-shrink:0}
.bpt-bengkel .kepala .kanan label{display:block;color:var(--text-muted);font-size:var(--text-xs);margin:0 0 2px}
.bpt-bengkel select.paket{width:auto;min-width:76px}
.bpt-bengkel .info{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;padding:0 16px 10px;font-size:var(--text-sm)}
.bpt-bengkel .info dt{color:var(--text-muted);font-weight:400}
.bpt-bengkel .info dd{margin:0;word-break:break-word}
.bpt-bengkel .daftar-tablet{display:flex;gap:12px;align-items:center;justify-content:space-between}
.bpt-bengkel .daftar-tablet .chip{margin-left:0}
.bpt-bengkel .daftar-pc{border-top:1px solid var(--border-color);padding:8px 16px;flex:1}
.bpt-bengkel .daftar-pc .kop{color:var(--text-muted);font-size:var(--text-xs);text-transform:uppercase;letter-spacing:.04em;margin:2px 0 6px}
.bpt-bengkel .kosong{color:var(--text-muted);font-size:var(--text-sm);padding:2px 0 6px}
.bpt-bengkel .pc{display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-top:1px dashed var(--border-color)}
.bpt-bengkel .pc:first-of-type{border-top:0}
.bpt-bengkel .pc.dicabut{opacity:.55}
.bpt-bengkel .titik{width:9px;height:9px;border-radius:50%;margin-top:6px;flex-shrink:0;background:var(--bk-abu)}
.bpt-bengkel .titik.hijau{background:var(--bk-hijau)}.bpt-bengkel .titik.kuning{background:var(--bk-kuning)}.bpt-bengkel .titik.merah{background:var(--bk-merah)}
.bpt-bengkel .pc .isi{flex:1;min-width:0}
.bpt-bengkel .pc .nama{font-weight:500}
.bpt-bengkel .pc .rinci{color:var(--text-muted);font-size:var(--text-xs);margin-top:2px}
.bpt-bengkel .pc .btn{flex-shrink:0}
.bpt-bengkel .chip{display:inline-block;margin-left:6px;padding:0 7px;border-radius:999px;background:var(--yellow-100,#fef3c7);color:var(--yellow-800,#92400e);font-size:var(--text-xs);font-weight:500;vertical-align:1px}
.bpt-bengkel .chip.aktif{background:var(--green-100,#dcfce7);color:var(--green-800,#166534)}
.bpt-bengkel .chip.basi{background:var(--red-100,#fee2e2);color:var(--red-700,#b91c1c)}
.bpt-bengkel .chip.dicabut{background:var(--gray-200,#e5e7eb);color:var(--gray-700,#374151)}
.bpt-bengkel .chip.mati{background:var(--gray-200,#e5e7eb);color:var(--gray-700,#374151)}
.bpt-bengkel button.chip{border:0;margin:4px 0 0;cursor:pointer}
.bpt-bengkel .kaki{display:flex;flex-wrap:wrap;gap:6px;padding:12px 16px;border-top:1px solid var(--border-color)}
.bpt-bengkel .kaki .btn{white-space:nowrap;padding:4px 10px;font-size:var(--text-sm)}
.bpt-bengkel .btn.tombol{border:1px solid var(--gray-300,#d1d5db);background:var(--card-bg);box-shadow:0 1px 2px rgba(0,0,0,.05);font-weight:500}
.bpt-bengkel .btn.tombol:hover{background:var(--gray-100,#f3f4f6);border-color:var(--gray-400,#9ca3af)}
.bpt-bengkel .btn.tombol.utama{background:var(--btn-primary,#171717);border-color:var(--btn-primary,#171717);color:var(--neutral,#fff)}
.bpt-bengkel .btn.tombol.bahaya{margin-left:auto;color:var(--red-600,#dc2626);border-color:var(--red-200,#fecaca)}
.bpt-bengkel .btn.tombol.bahaya-kecil{color:var(--red-600,#dc2626)}
.bpt-bengkel .btn.tombol.bahaya:hover,.bpt-bengkel .btn.tombol.bahaya-kecil:hover{background:var(--red-50,#fef2f2);border-color:var(--red-400,#f87171)}
.bpt-bengkel .pt-baris{cursor:pointer}
.bpt-bengkel .situs{display:inline-block;margin:2px 6px 0 0;padding:0 8px;border-radius:999px;background:var(--blue-100,#dbeafe);color:var(--blue-800,#1e40af);font-size:var(--text-xs);font-weight:500}
.bpt-bengkel .situs.mati{background:var(--gray-200,#e5e7eb);color:var(--gray-500,#6b7280);text-decoration:line-through}
.bpt-bengkel .pt-detail{display:flex;flex-direction:column;gap:14px}
.bpt-bengkel .pt-detail .kembali{align-self:flex-start}
.bpt-bengkel .pt-detail .judul-pt{font-size:1.25rem}
.bpt-bengkel .pt-detail .tambah-lain{align-self:flex-start}
.bpt-bengkel .pesan{color:var(--text-muted);padding:32px 0;text-align:center;background:var(--card-bg);border:1px dashed var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-bengkel .pc .fakta{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:4px 16px;margin:6px 0 0;font-size:var(--text-xs)}
.bpt-bengkel .pc .fakta div{min-width:0}
.bpt-bengkel .pc .fakta dt{color:var(--text-muted);font-weight:400}
.bpt-bengkel .pc .fakta dd{margin:0;color:var(--text-color);font-weight:500;overflow-wrap:anywhere}
.bpt-bengkel .pc .fakta .gagal{color:var(--red-600,#dc2626)}
.bpt-bengkel .pc .fakta .chip{margin-left:4px}
.bpt-bengkel .pc .aksi-pc{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.bpt-bengkel .pc .aksi-pc .btn{padding:3px 10px;font-size:var(--text-xs)}
.bpt-bengkel .rilis{margin-bottom:14px}
.bpt-bengkel .rilis table{width:100%;font-size:var(--text-sm)}
.bpt-bengkel .rilis td,.bpt-bengkel .rilis th{padding:5px 16px;border-top:1px solid var(--border-color);vertical-align:middle}
.bpt-bengkel .rilis th{color:var(--text-muted);font-weight:400;font-size:var(--text-xs)}
.bpt-bengkel .rilis td.aksi{text-align:right;white-space:nowrap}
.bpt-bengkel .rilis td.aksi .btn{padding:2px 8px;font-size:var(--text-xs);margin-left:4px}
.bpt-bengkel .rilis td.nama .chip:not(.aktif){background:var(--blue-100,#dbeafe);color:var(--blue-800,#1e40af)}
.bpt-bengkel .rilis td .chip.status{margin-left:0}
.bpt-bengkel .rilis td.lipat{padding:0}
.bpt-bengkel .rilis td.lipat .btn{width:100%;padding:7px 16px;text-align:left;color:var(--text-muted);font-size:var(--text-sm);border-radius:0;box-shadow:none}
.bpt-bengkel .rilis td.lipat .btn:hover,.bpt-bengkel .rilis td.lipat .btn:focus-visible{background:var(--gray-50,#f9fafb);color:var(--text-color)}
.bpt-bengkel .saring-rilis{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;padding:0 16px 10px}
.bpt-bengkel .saring-rilis label{display:flex;align-items:center;gap:6px;margin:0;color:var(--text-muted);font-size:var(--text-sm);font-weight:400}
.bpt-bengkel .saring-rilis select{width:auto}
.bpt-bengkel .saring-rilis input{flex:1;min-width:140px;max-width:220px}
.bpt-bengkel .chip.jeda{background:var(--red-100,#fee2e2);color:var(--red-700,#b91c1c)}
@media (max-width:767px){.bpt-bengkel .kaki{flex-wrap:wrap}.bpt-bengkel .kisi{grid-template-columns:1fr}
.bpt-bengkel .rilis .kepala{flex-wrap:wrap}.bpt-bengkel .rilis .kepala .kanan{margin-left:0;flex:1 1 100%;display:flex;flex-wrap:wrap;gap:6px}
.bpt-bengkel .rilis :is(table,tbody){display:block}
.bpt-bengkel .rilis tr.kop{display:none}.bpt-bengkel .rilis tr{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;padding:7px 16px;border-top:1px solid var(--border-color)}
.bpt-bengkel .rilis td{padding:0;border:0}.bpt-bengkel .rilis td.tgl{margin-left:auto;color:var(--text-muted);font-size:var(--text-xs)}
.bpt-bengkel .rilis td.aksi{flex-basis:100%;text-align:left;white-space:normal}.bpt-bengkel .rilis td.aksi:empty{display:none}.bpt-bengkel .rilis td.aksi .btn{margin:0 4px 4px 0}
.bpt-bengkel .rilis tr.lipat-baris{padding:0}.bpt-bengkel .rilis td.lipat{flex:1}}
.bpt-bengkel-dialog .bpt-salah{color:var(--red-600);font-size:var(--text-sm);margin-top:4px}
.bpt-bengkel-dialog .bpt-galat .form-control{border:1px solid var(--red-500,#ef4444)!important}
.bpt-bengkel-dialog input[data-fieldname=singkatan],.bpt-bengkel-dialog input[data-fieldname=kode]{text-transform:uppercase}
.bpt-rahasia .kop{font-weight:600;color:var(--red-600);margin-bottom:8px}
.bpt-rahasia input{font-family:var(--font-stack-monospace, monospace)}
.bpt-rahasia img.qr{display:block;width:200px;height:200px;margin:0 auto 12px}`;

// Frappe's error callback gets the parsed body of a 417 and nothing for a 403 (the PermissionError handler runs
// first with the body): the server's message and, for a `Salah`, its field
function galatDari(r, bawaan) {
	const e = new Error(bawaan);
	try {
		let o = r;
		if (typeof o === "string") o = JSON.parse(o);
		if (o?.responseText && !o._server_messages) o = JSON.parse(o.responseText);
		if (o && typeof o[KUNCI_SALAH] === "string") e.field = o[KUNCI_SALAH];
		const m = JSON.parse(o?._server_messages || "[]")[0];
		const t = m && frappe.utils.html2text(JSON.parse(m).message);
		if (t) e.message = t;
	} catch (x) {}
	return e;
}

function panggil(metode, args, tipe = "POST") {
	return new Promise((selesai, gagal) =>
		frappe.call({
			method: metode.includes(".") ? metode : M + metode,
			type: tipe,
			args,
			silent: true, // the screen says what went wrong itself
			callback: (r) => selesai(r.message),
			error_handlers: { PermissionError: (r) => gagal(galatDari(r, "Tidak diizinkan.")) },
			error: (r) => gagal(galatDari(r, "Tidak berhasil. Coba lagi.")),
		})
	);
}

// A dialog whose errors go under the field the server named, or into its own error line
function dialog(opsi) {
	const d = new frappe.ui.Dialog({
		...opsi,
		fields: [...opsi.fields, { fieldname: "galat_form", fieldtype: "HTML", options: '<div class="bpt-salah galat-form"></div>' }],
	});
	d.$wrapper.addClass("bpt-bengkel-dialog");
	d.salah = (e) => {
		d.$wrapper.find(".bpt-salah.di-field").remove();
		d.$wrapper.find(".bpt-galat").removeClass("bpt-galat");
		d.$wrapper.find(".galat-form").text("");
		if (!e) return;
		const f = e.field && d.fields_dict[e.field];
		if (f && f.df.fieldtype !== "HTML" && !f.df.hidden) {
			// right under the box, above its hint: appended to the control it sat below the form-group's margin,
			// where it read as the next field's
			const teks = $('<div class="bpt-salah di-field"></div>').text(e.message);
			const kotak = f.$wrapper.find(".control-input").first();
			if (kotak.length) kotak.after(teks);
			else teks.appendTo(f.$wrapper);
			f.$wrapper.addClass("bpt-galat");
			// editing the field clears its mark
			f.$input?.one("input change", () => {
				f.$wrapper.removeClass("bpt-galat");
				teks.remove();
			});
		} else {
			d.$wrapper.find(".galat-form").text(e.message);
		}
	};
	// one action at a time: a double click sends nothing twice
	d.kirim = async (fn) => {
		const btn = d.get_primary_btn();
		if (btn.prop("disabled")) throw new Error("sibuk"); // swallowed by the caller, nothing drawn
		btn.prop("disabled", true);
		d.salah();
		try {
			return await fn();
		} catch (e) {
			// a refused submit (a weak typed pwd_sementara) must not leave the form in request.js's memory either
			frappe.last_request = null;
			frappe.last_response = null;
			d.salah(e);
			btn.prop("disabled", false);
			throw e;
		}
	};
	return d;
}

// "Acak" (the server makes one) or "Ketik sendiri" (sent as pwd_sementara)
const FIELD_SANDI = [
	{ fieldname: "cara_sandi", label: "Sandi sementara", fieldtype: "Select", options: SANDI.join("\n"), default: "Acak", reqd: 1 },
	{
		fieldname: "pwd_sementara",
		label: "Sandi",
		fieldtype: "Password",
		description: "Minimal 10 karakter, tidak mudah ditebak.",
		depends_on: "eval:doc.cara_sandi=='Ketik sendiri'",
		mandatory_depends_on: "eval:doc.cara_sandi=='Ketik sendiri'",
	},
];
const sandiDari = (v) => (v.cara_sandi === "Ketik sendiri" && v.pwd_sementara ? v.pwd_sementara : null);

// The secret, once. Resolves when its own button closes it; Esc, the backdrop and the X do nothing.
// `qr`: a base64 SVG drawn above the text (an activation code), only when it is nothing but base64 characters.
function tampilRahasia({ judul, untuk, nilai, qr }) {
	return new Promise((selesai) => {
		let rahasia = nilai;
		let boleh = false;
		const d = new frappe.ui.Dialog({
			title: judul,
			static: true,
			fields: [{ fieldname: "isi", fieldtype: "HTML" }],
			primary_action_label: "Tutup",
			primary_action: () => {
				boleh = true;
				d.hide();
			},
		});
		const isi = $(`<div class="bpt-rahasia"><div class="kop"></div><p class="untuk"></p>
			<input class="form-control" readonly></div>`);
		isi.find(".kop").text(KOP_RAHASIA);
		isi.find(".untuk").text(untuk);
		if (typeof qr === "string" && POLA_QR.test(qr)) {
			$('<img class="qr" alt="QR kode aktivasi">').attr("src", "data:image/svg+xml;base64," + qr).insertBefore(isi.find("input"));
		}
		isi.find("input").val(rahasia).on("focus", function () {
			this.select();
		});
		d.fields_dict.isi.$wrapper.append(isi);
		d.add_custom_action("Salin", () => {
			frappe.utils.copy_to_clipboard(rahasia);
		});
		const tutup = d.hide.bind(d);
		d.hide = () => boleh && tutup();
		d.onhide = () => {
			rahasia = nilai = qr = null; // the img goes with the dialog's DOM below
			// request.js keeps the last response (the secret) in frappe.last_response and the last request's form (a
			// typed pwd_sementara) in frappe.last_request: neither waits there for the next call
			frappe.last_response = null;
			frappe.last_request = null;
			d.$wrapper.remove();
			selesai();
		};
		d.show();
	});
}

bpt.bengkel.pasang = function (page) {
	if (!document.getElementById("bpt-bengkel-css")) $(`<style id="bpt-bengkel-css">${CSS}</style>`).appendTo(document.head);
	const isi = $(`<div class="bpt-bengkel">
		<div class="fio-kepala"><div><h2 class="fio-judul">Lokasi</h2>
			<div class="fio-subjudul">PT, BPT, SPBE dan PC-nya. Diperbarui otomatis.</div></div>
			<div class="fio-aksi"><button type="button" class="fio-tombol utama ptbaru">PT Baru</button></div></div>
		<div class="fio-kartu tab-lokasi"><div class="fio-tab" role="tablist">
			<button type="button" role="tab" data-tab="">Daftar PT</button><button type="button" role="tab" data-tab="rilis">Rilis PC SPBE</button></div></div>
		<div class="peringatan" hidden></div>
		<div class="galat"></div>
		<div class="ringkas"></div>
		<div class="fio-kartu kartu-pt"><div class="fio-toolbar"><h3 class="fio-toolbar-judul"></h3><div class="fio-aksi">
			<button class="btn btn-sm tombol" data-a="spbebaru" title="Lokasi SPBE yang sudah ada tapi belum punya gate">Daftar SPBE</button>
			<button class="btn btn-sm tombol" data-a="pcspbe">Tambah PC SPBE</button></div></div><div class="tabel-pt"></div></div>
		<div class="blok rilis" hidden><div class="kepala"></div>
			<div class="saring-rilis" hidden><label>Status <select class="form-control input-sm status-rilis">${["Semua", ...STATUS_RILIS].map((x) => `<option>${x}</option>`).join("")}</select></label>
				<input type="search" class="form-control input-sm cari-rilis" placeholder="Cari versi…" aria-label="Cari versi rilis"></div>
			<div class="isi-rilis"></div></div>
		<div class="daftar"></div>
	</div>`).appendTo(page.main);
	const galat = (e) => isi.find(".galat").text(e ? e.message : "");
	const saring = saringDaftar(
		{
			petunjuk: "PT, kode atau kota",
			pilih: [
				["jenis", "Lokasi", [["BPT", "Punya BPT"], ["SPBE", "Punya SPBE"]]],
				["mor", "MOR", MOR.map((m) => [m.value, m.label])],
				["paket", "Paket", PAKET.map((p) => [p, p])],
				["pc", "PC", [["basi", "Ada yang tidak lapor"], ["tunggu", "Menunggu aktivasi"], ["kosong", "Belum ada PC"]]],
			],
		},
		() => dimuat && gambarPt(true)
	);
	saring.el.insertBefore(isi.find(".kartu-pt"));
	const tabelPt = tabelDaftar(isi.find(".tabel-pt"), {
		kolom: [
			{
				judul: "PT",
				sel: (g) => `<span class="fio-utama">${esc(g.company)}</span><div>${g.situs.map((b) => `<span class="situs${b.nonaktif ? " mati" : ""}">${esc(namaSitus(b))}</span>`).join("")}</div>`,
				nilai: (g) => g.company,
			},
			{ judul: "Kota", sel: (g) => esc(g.kota) || bpt.warna.kosong(), nilai: (g) => g.kota },
			{ judul: "MOR", sel: (g) => esc(g.mor) || bpt.warna.kosong(), nilai: (g) => g.mor },
			{ judul: "Paket", sel: (g) => esc(g.paket), nilai: (g) => g.paket },
			{
				judul: "PC aktif",
				sel: (g) => `${esc(g.aktif)}/${esc(g.pcs.length)}${g.basi ? `<span class="chip basi">${esc(g.basi)} tidak lapor</span>` : ""}`,
				nilai: (g) => g.aktif,
			},
			{ judul: "Dibuat", sel: (g) => esc(tanggal(g.dibuat)), nilai: (g) => g.dibuat },
		],
		urut: 5, turun: true, // the newest PT first (Abel 2026-12-22)
		atribut: (g) => `class="pt-baris" role="button" tabindex="0" data-pt="${esc(g.company)}"`,
	});
	let data = { bengkel: [], situs_spbe: [], terdaftar: [], pc_aktif: true, spbe: [], pc_spbe: [] };
	let dimuat = false;
	let rilis = null; // bpt.rilis.daftar: {rilis, bawaan, jeda, jendela, token}
	let rilisLama = false; // the Rilis panel's older versions are unfolded

	// `diam`: a refresh from a PC's change or the clock, no "Memuat…" flash
	async function muat(diam = false) {
		if (!dimuat && !diam) isi.find(".tabel-pt").html('<div class="pesan bpt-memuat">Memuat…</div>');
		try {
			// the releases (bpt/rilis.py) beside the sites; a refusal there only hides the update parts
			const [d, r] = await Promise.all([panggil("daftar", {}, "GET"), panggil("bpt.rilis.daftar", {}, "GET").catch(() => null)]);
			data = d || data;
			rilis = r;
		} catch (e) {
			if (!dimuat) isi.find(".tabel-pt").html("");
			return galat(e);
		}
		dimuat = true;
		galat();
		gambar();
	}

	// Abel 2026-12-18: the page is by PT. The open PT lives in the URL (`?pt=<Company>`), so a refresh or a shared link
	// reopens it; Frappe's set_route drops a page's query string, so the history is written here
	const ptTerbuka = () => new URLSearchParams(window.location.search).get("pt") || "";
	const tabTerbuka = () => (rilis && new URLSearchParams(window.location.search).get("tab") === "rilis" ? "rilis" : "");
	function buka(pt, tab) {
		const q = pt ? `?pt=${encodeURIComponent(pt)}` : tab ? `?tab=${tab}` : "";
		if (window.location.search !== q) history.pushState(null, "", window.location.pathname + q);
		gambar();
		window.scrollTo(0, 0);
	}

	// every site row (BPT first, then SPBE) grouped by its company; `semuaSitus` is the lookup for the buttons' data-pf
	const semuaSitus = () => [...(data.bengkel || []), ...(data.situs_spbe || [])];
	const situsDari = (pf) => semuaSitus().find((b) => b.plant_floor === pf);
	function kelompokPt() {
		const peta = new Map();
		for (const b of semuaSitus()) {
			if (!peta.has(b.company)) peta.set(b.company, []);
			peta.get(b.company).push(b);
		}
		return [...peta.entries()].map(([company, situs]) => {
			const pcs = situs.flatMap((b) => b.pc || []).filter((p) => p.status !== "Dicabut");
			return {
				company, situs, pcs,
				dibuat: situs.map((b) => b.dibuat).sort()[0], // a PT is as new as its first site
				kota: [...new Set(situs.map((b) => b.kota).filter(Boolean))].join(", "),
				mor: [...new Set(situs.map((b) => b.mor && `MOR ${b.mor}`).filter(Boolean))].join(", "),
				paket: situs[0].paket,
				aktif: pcs.filter((p) => p.status === "Aktif" && !basi(p)).length,
				basi: pcs.filter(basi).length,
			};
		});
	}

	function gambar() {
		isi.find(".peringatan").prop("hidden", !!data.pc_aktif).text("Aktivasi PC belum aktif di server ini.");
		const pt = ptTerbuka();
		const tab = tabTerbuka();
		isi.find(".fio-kepala, .tab-lokasi").prop("hidden", !!pt);
		isi.find(".tab-lokasi [data-tab]").each((_, b) => {
			b.classList.toggle("aktif", b.dataset.tab === tab);
			b.setAttribute("aria-selected", b.dataset.tab === tab);
			b.hidden = b.dataset.tab === "rilis" && !rilis;
		});
		isi.find(".ringkas, .fio-filter, .kartu-pt").prop("hidden", !!pt || !!tab);
		isi.find(".rilis").prop("hidden", !!pt || tab !== "rilis");
		if (pt) return isi.find(".daftar").html(halamanPt(pt));
		if (tab) {
			isi.find(".daftar").empty();
			return panelRilis();
		}
		const semuaPc = [...(data.bengkel || []).flatMap((b) => b.pc || []), ...(data.pc_spbe || [])];
		const bengkel = data.bengkel || [];
		const angka = [
			["PT", kelompokPt().length],
			["BPT aktif", `${bengkel.filter((b) => !b.nonaktif).length}/${bengkel.length}`],
			["SPBE", (data.situs_spbe || []).length + spbeLama().length],
			["PC aktif", semuaPc.filter((p) => p.status === "Aktif" && !basi(p)).length],
			["Menunggu aktivasi", semuaPc.filter((p) => p.status === "Menunggu aktivasi").length],
			["Tidak lapor", semuaPc.filter(basi).length, true],
		];
		isi.find(".ringkas").html(
			angka
				.map(([l, n, awas]) => `<div class="angka${awas && n ? " awas" : ""}"><div class="nilai">${esc(n)}</div><div class="label">${esc(l)}</div></div>`)
				.join("")
		);
		gambarPt();
	}

	const namaSitus = (b) => `${b.jenis} ${b.kode || ""}`.trim();

	// the PT list: one row per PT with its sites, package and PCs; then gate rows without a site
	function gambarPt(keAwal) {
		const semua = kelompokPt();
		const f = saring.nilai();
		const kena = semua.filter(
			(g) =>
				cocok(f.cari, [g.company, g.kota, g.mor, ...g.situs.flatMap((b) => [b.singkatan, b.kode])]) &&
				(!f.jenis || g.situs.some((b) => b.jenis === f.jenis)) &&
				(!f.mor || g.situs.some((b) => String(b.mor) === f.mor)) &&
				(!f.paket || g.paket === f.paket) &&
				(!f.pc || { basi: g.basi > 0, tunggu: g.pcs.some((p) => p.status === "Menunggu aktivasi"), kosong: !g.pcs.length }[f.pc])
		);
		isi.find(".kartu-pt .fio-toolbar-judul").text(kena.length === semua.length ? `PT (${semua.length})` : `PT (${kena.length} dari ${semua.length})`);
		tabelPt.isi(kena, semua.length ? "Tidak ada PT yang cocok." : "Belum ada PT. Klik PT Baru.", keAwal);
		isi.find(".daftar").html(gerbangLama(f));
	}

	// ---- site PC updates (bpt/rilis.py; design 2026-12-16-pembaruan-pc) ----
	const PRODUK_SPBE = "spbe-gate"; // rilis.PRODUK
	const versiDari = (nama) => (rilis?.rilis || []).find((r) => r.nama === nama)?.versi || "";
	const siapSpbe = () => (rilis?.rilis || []).filter((r) => r.produk === PRODUK_SPBE && r.status === "Siap");

	// the Rilis panel on the PT list: default, window, pause, then the releases with their next steps. On top the
	// default, every version a PC runs and the newest few; the older ones fold away (a search shows every match).
	// Its filter row is never redrawn, so the minute's tick or a PC's report keeps what is typed there.
	function panelRilis() {
		if (!rilis) return;
		const semua = rilis.rilis || []; // newest first (rilis.daftar)
		const bawaan = versiDari(rilis.bawaan?.[PRODUK_SPBE]);
		const terpasang = (r) => (r.produk === PRODUK_SPBE ? semuaPcSpbe().filter((p) => p.status !== "Dicabut" && p.versi_app === r.versi) : []);
		const tombolR = (a, label, r, kelas = "") =>
			`<button class="btn btn-xs tombol ${kelas}" data-a="${a}" data-rilis="${esc(r.nama)}" data-versi="${esc(r.versi)}">${label}</button>`;
		const baris = (r) => {
			const aksi = [];
			if (r.status === "Uji" && r.berkas) aksi.push(tombolR("rilis-siap", "Jadikan Siap", r));
			if (r.status === "Siap" && r.versi !== bawaan) aksi.push(tombolR("rilis-bawaan", "Jadikan bawaan", r));
			if (r.status === "Siap") aksi.push(tombolR("rilis-semua", "Terapkan ke semua", r));
			if (r.status !== "Ditarik") aksi.push(tombolR("rilis-tarik", "Tarik", r, "bahaya-kecil"));
			const chip = r.status === "Siap" ? "aktif" : r.status === "Ditarik" ? "dicabut" : "";
			const pcs = terpasang(r);
			return `<tr data-versi="${esc(r.versi)}"><td class="nama">${esc(r.produk)} ${esc(r.versi)}${r.versi === bawaan ? '<span class="chip aktif">bawaan</span>' : ""}${
				pcs.length ? `<span class="chip" title="${esc(pcs.map((p) => p.nama).join(", "))}">terpasang di ${pcs.length} PC</span>` : ""
			}</td>
				<td><span class="chip status ${chip}">${esc(r.status)}</span>${r.berkas ? "" : ' <span class="text-muted">bundel belum di server</span>'}</td>
				<td class="tgl">${esc(tanggal(r.creation))}</td><td class="aksi">${aksi.join("")}</td></tr>`;
		};
		const j = rilis.jendela || {};
		isi.find(".rilis .kepala").html(`<div><div class="judul">Rilis PC SPBE${rilis.jeda ? '<span class="chip jeda">Dijeda</span>' : ""}</div>
				<div class="sub">Bawaan: ${bawaan ? esc(bawaan) : "belum ada"} · PC update sendiri jam ${esc(j.mulai)}-${esc(j.selesai)} WIB${rilis.token ? "" : " · token GitHub belum diisi (Kunci API)"}</div></div>
				<div class="kanan"><button class="btn btn-sm tombol" data-a="rilis-ambil">Ambil rilis</button>
				<button class="btn btn-sm tombol" data-a="rilis-jendela">Ubah jendela</button>
				<button class="btn btn-sm tombol${rilis.jeda ? " utama" : ""}" data-a="rilis-jeda">${rilis.jeda ? "Lanjutkan pembaruan" : "Jeda semua"}</button></div>`);
		isi.find(".saring-rilis").prop("hidden", semua.length <= RILIS_BARU);
		const status = isi.find(".status-rilis").val();
		const kata = isi.find(".cari-rilis").val().trim().toLowerCase();
		const cocokR = semua.filter((r) => (status === "Semua" || r.status === status) && (!kata || `v${r.versi}`.includes(kata)));
		const utama = cocokR.filter((r, i) => kata || i < RILIS_BARU || r.versi === bawaan || terpasang(r).length);
		const lama = cocokR.filter((r) => !utama.includes(r));
		const lipat = lama.length
			? `<tr class="lipat-baris"><td class="lipat" colspan="4"><button class="btn btn-xs" data-a="rilis-lama" aria-expanded="${rilisLama}">${rilisLama ? "Sembunyikan" : "Tampilkan"} versi lama (${lama.length}) ${rilisLama ? "▴" : "▾"}</button></td></tr>`
			: "";
		isi.find(".isi-rilis").html(
			cocokR.length
				? `<table><tr class="kop"><th>Rilis</th><th>Status</th><th>Diambil</th><th></th></tr>${utama.map(baris).join("")}${lipat}${rilisLama ? lama.map(baris).join("") : ""}</table>`
				: `<div class="kosong" style="padding:0 16px 12px">${semua.length ? "Tidak ada versi yang cocok." : "Belum ada rilis. Klik Ambil rilis."}</div>`
		);
	}

	const urutVersi = (a, b) => {
		const x = String(a).split(".").map(Number), y = String(b).split(".").map(Number);
		for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0);
		return 0;
	};
	const terbaru = () => siapSpbe().map((r) => r.versi).sort(urutVersi).pop() || "";

	// one PC SPBE's update facts (installed, target, auto, last result) and its buttons; empty for any other PC
	function pembaruanPc(p) {
		if (!rilis || p.jenis !== "SPBE" || p.status === "Dicabut" || p.status === "Menunggu aktivasi") return { fakta: [], tombol: "" };
		const sendiri = versiDari(p.versi_tujuan);
		const tujuan = sendiri || versiDari(rilis.bawaan?.[PRODUK_SPBE]);
		const baru = terbaru();
		// pembaruan_pesan is "<langkah>[ <kode>]" (rilis.terima_lapor)
		const langkah = String(p.pembaruan_pesan || "").split(" ")[0];
		const jalan = p.pembaruan_hasil === "berjalan";
		const teks = jalan ? (langkah === "periksa" ? "memeriksa gate" : `memasang (${langkah})`) : p.pembaruan_hasil;
		const ekor = !jalan && p.pembaruan_pesan && p.pembaruan_pesan !== p.pembaruan_hasil ? ` (${p.pembaruan_pesan})` : "";
		const hasil = p.pembaruan_hasil
			? `<span class="${["gagal", "dikembalikan"].includes(p.pembaruan_hasil) ? "gagal" : ""}">${esc(teks + ekor)}</span>, ${esc(lalu(p.pembaruan_waktu))}`
			: "belum ada";
		const versi = p.versi_app ? esc(p.versi_app) + (p.versi_app === baru ? '<span class="chip aktif">terbaru</span>' : "") : "?";
		// rilis.atur never downgrades: no "Update sekarang" for a PC already on its target or newer
		const bisaSekarang = tujuan && p.status === "Aktif" && !p.pembaruan_sekarang && (!p.versi_app || urutVersi(p.versi_app, tujuan) < 0);
		return {
			fakta: [
				["Versi", versi],
				["Tujuan", tujuan ? esc(tujuan) + (sendiri ? "" : " (bawaan)") : "tanpa tujuan"],
				["Update otomatis", p.update_otomatis ? "ya" : "tidak"],
				["Hasil update", hasil + (p.pembaruan_sekarang && !jalan ? '<span class="chip">menunggu update</span>' : "")],
			],
			tombol: `<div class="aksi-pc"><button class="btn btn-sm tombol" data-a="pc-atur" data-pc="${esc(p.nama)}">Atur</button>${
				bisaSekarang ? `<button class="btn btn-sm tombol utama" data-a="pc-sekarang" data-pc="${esc(p.nama)}">Update sekarang</button>` : ""
			}</div>`,
		};
	}

	const semuaPcSpbe = () => [...(data.situs_spbe || []).flatMap((b) => b.pc || []), ...(data.pc_spbe || [])];

	// one release call: a confirm first when `tanya`, an alert after, the screen's error line on a refusal
	function aksiRilis(metode, args, tanya, berhasil, tombol) {
		const jalan = async () => {
			if (tombol) tombol.disabled = true;
			try {
				await panggil(metode, args);
				galat();
				frappe.show_alert({ message: berhasil, indicator: "green" });
			} catch (e) {
				galat(e);
			}
			muat(true);
		};
		if (tanya) frappe.confirm(tanya, jalan);
		else jalan();
	}

	// the signed releases on GitHub as a dropdown (`rilis.daftar_tag`), only those `rilis.tarik` still has work for: newer
	// than every stored one, or stored without its bundle. Typed by hand when the list fails or nothing is left
	async function ambilRilis() {
		const semua = await panggil("bpt.rilis.daftar_tag", { produk: PRODUK_SPBE }).catch(() => null);
		const ada = (rilis?.rilis || []).filter((r) => r.produk === PRODUK_SPBE);
		const tertinggi = ada.map((r) => r.versi).sort(urutVersi).pop() || "0";
		const tag = semua?.filter((t) => (t.sudah ? !ada.find((r) => `v${r.versi}` === t.tag)?.berkas : urutVersi(t.tag.slice(1), tertinggi) > 0));
		const ketik = "Contoh v1.4.0. Rilis harus sudah ditandatangani (manifest.json.sig).";
		const kolom = tag?.length
			? {
					fieldname: "tag",
					label: "Versi",
					fieldtype: "Select",
					reqd: 1,
					options: tag.map((t) => ({ value: t.tag, label: t.sudah ? `${t.tag} (ambil ulang bundel)` : t.tag })),
					default: tag[0].tag,
					description: "Rilis yang sudah ditandatangani di GitHub, terbaru dulu.",
			  }
			: { fieldname: "tag", label: "Versi", fieldtype: "Data", reqd: 1, description: semua ? `${semua.length ? "Tidak ada rilis baru" : "Belum ada rilis bertanda tangan"} di GitHub. ${ketik}` : ketik };
		const d = dialog({
			title: "Ambil rilis dari GitHub",
			fields: [kolom],
			primary_action_label: "Ambil",
			primary_action: (v) =>
				d
					.kirim(() => panggil("bpt.rilis.tarik", { produk: PRODUK_SPBE, tag: String(v.tag || "").trim() }))
					.then((h) => {
						d.hide();
						frappe.show_alert({ message: h?.sudah ? "Rilis ini sudah ada." : `Rilis ${esc(h?.versi)} diambil (Uji). Bundel diunduh di belakang.`, indicator: "green" });
						muat(true);
					})
					.catch(() => {}),
		});
		d.show();
	}

	// the nightly window every PC updates in (was the Setelan Rilis form's button)
	function ubahJendela() {
		const j = rilis?.jendela || {};
		const d = dialog({
			title: "Jendela pembaruan otomatis (WIB)",
			fields: [
				{ fieldname: "mulai", label: "Mulai (JJ:MM)", fieldtype: "Data", reqd: 1, default: j.mulai || "02:00" },
				{
					fieldname: "selesai", label: "Selesai (JJ:MM)", fieldtype: "Data", reqd: 1, default: j.selesai || "04:45",
					description: "Minimal 30 menit, maksimal 23 jam. Lebih awal dari mulai berarti lewat tengah malam.",
				},
			],
			primary_action_label: "Simpan",
			primary_action: (v) =>
				d
					.kirim(() => panggil("bpt.rilis.setelan", { mulai: v.mulai, selesai: v.selesai }))
					.then(() => {
						d.hide();
						frappe.show_alert({ message: "Jendela disimpan.", indicator: "green" });
						muat(true);
					})
					.catch(() => {}),
		});
		d.show();
	}

	function aturPc(nama) {
		const p = semuaPcSpbe().find((x) => x.nama === nama);
		if (!p) return;
		const IKUT = "Ikut bawaan";
		const sendiri = versiDari(p.versi_tujuan);
		// rilis.atur never downgrades: versions below the installed one are left out (the stored target stays)
		const pilihan = siapSpbe().map((r) => r.versi).filter((v) => !p.versi_app || v === sendiri || urutVersi(v, p.versi_app) >= 0);
		const d = dialog({
			title: `Pembaruan ${nama}`,
			fields: [
				{
					fieldname: "versi",
					label: "Versi tujuan",
					fieldtype: "Select",
					options: [IKUT, ...pilihan].join("\n"),
					default: sendiri || IKUT,
					description: `Terpasang: ${p.versi_app || "belum diketahui"}. Hanya rilis Siap; turun versi tidak bisa.`,
				},
				{ fieldname: "otomatis", label: "Update otomatis di jendela malam", fieldtype: "Check", default: p.update_otomatis ? 1 : 0 },
			],
			primary_action_label: "Simpan",
			primary_action: (v) =>
				d
					.kirim(() => panggil("bpt.rilis.atur", { pc: nama, versi: v.versi === IKUT ? "" : v.versi, otomatis: v.otomatis ? 1 : 0 }))
					.then(() => {
						d.hide();
						frappe.show_alert({ message: "Pembaruan PC disimpan.", indicator: "green" });
						muat(true);
					})
					.catch(() => {}),
		});
		d.show();
	}

	// gate rows registered before SPBE onboarding (no SPBE site) and PCs whose SPBE is gone: blocks of their own on
	// the PT list, so they can still get a PC or be cut
	const spbeLama = () => (data.spbe || []).filter((s) => !s.plant_floor);
	function gerbangLama(f) {
		// these belong to no PT: only the search box narrows them, a dropdown (a PT's facts) leaves them out
		if (f.jenis || f.mor || f.paket || f.pc) return "";
		const lama = spbeLama();
		const pcs = data.pc_spbe || [];
		const dikenal = new Set((data.spbe || []).map((s) => s.nama));
		const yatim = pcs.filter((p) => !dikenal.has(p.spbe));
		const blok = [
			...lama
				.filter((s) => cocok(f.cari, [s.nama, s.nama_spbe, s.mor, ...pcs.filter((p) => p.spbe === s.nama).map((p) => p.nama)]))
				.map((s) => blokSpbe(s, pcs.filter((p) => p.spbe === s.nama))),
			yatim.length && cocok(f.cari, ["tanpa spbe", ...yatim.map((p) => p.nama)]) ? blokSpbe(null, yatim) : "",
		].join("");
		return blok ? `<div class="bagian"><span class="catatan">Gate SPBE tanpa lokasi</span></div><div class="kisi">${blok}</div>` : "";
	}

	// the PT view: header (package, owners), one section per site, then "Tambah SPBE/BPT" for a PT with one site
	function halamanPt(pt) {
		const kembali = '<button class="btn btn-sm tombol kembali">Semua PT</button>';
		const situs = semuaSitus().filter((b) => b.company === pt);
		if (!situs.length) {
			return `<div class="pt-detail" data-pt="${esc(pt)}">${kembali}<div class="pesan">${dimuat ? "PT tidak ditemukan." : "Memuat…"}</div></div>`;
		}
		const tombol = (a, label, b, kelas = "") =>
			`<button class="btn btn-sm tombol ${kelas}" data-a="${a}" data-pf="${esc(b.plant_floor)}">${label}</button>`;
		// owners are per site (Pemilik BPT or Pemilik SPBE): shown once per e-mail
		const pemilik = [...new Map(situs.flatMap((b) => b.pemilik || []).map((p) => [p.email, p])).values()];
		const daftarPemilik = pemilik.length
			? pemilik
					.map(
						(p) =>
							`<div>${esc(p.email)}${p.sandi_sementara ? ' <span class="text-muted">(belum login)</span>' : ""}${
								p.aktif ? "" : ' <span class="text-muted">(nonaktif)</span>'
							}</div>`
					)
					.join("")
			: '<span class="text-muted">Belum ada</span>';
		const hidup = situs.filter((b) => !b.nonaktif);
		const tanpaPemilik = hidup.find((b) => !(b.pemilik || []).some((p) => p.aktif));
		const adaPemilik = hidup.find((b) => (b.pemilik || []).some((p) => p.aktif));
		const aksiPemilik = [
			adaPemilik ? tombol("reset", "Reset OTP Pemilik", adaPemilik) : "",
			tanpaPemilik ? tombol("pemilik", "Tambah Pemilik", tanpaPemilik) : "",
		]
			.filter(Boolean)
			.join(" ");
		const paket = `<select class="form-control input-xs paket" data-pt="${esc(pt)}">${PAKET.map(
			(p) => `<option value="${p}"${situs[0].paket === p ? " selected" : ""}>${p}</option>`
		).join("")}</select>`;
		const kepala = `<div class="blok"><div class="kepala"><div><div class="judul judul-pt">${esc(pt)}</div></div>
				<div class="kanan"><label>Paket</label>${paket}</div></div>
			<dl class="info"><dt>Pemilik</dt><dd class="pemilik">${daftarPemilik}${aksiPemilik ? `<div style="margin-top:6px">${aksiPemilik}</div>` : ""}</dd></dl></div>`;
		const bagian = situs.map((b) => bagianSitus(b, tombol)).join("");
		// one PT may run one BPT and one SPBE (2026-12-17): the other kind is added here while it has only this one
		const b = situs[0];
		const tambahLain =
			situs.length === 1 && !b.saudara && !b.nonaktif
				? `<button class="btn btn-sm tombol tambah-lain" data-a="tambahlokasi" data-pf="${esc(b.plant_floor)}">${b.jenis === "SPBE" ? "Tambah BPT" : "Tambah SPBE"}</button>`
				: "";
		return `<div class="pt-detail" data-pt="${esc(pt)}">${kembali}${kepala}${bagian}${tambahLain}</div>`;
	}

	// one site of the PT: its code, town and MOR, its operators and its PCs
	function bagianSitus(b, tombol) {
		const spbe = b.jenis === "SPBE";
		const judul = [namaSitus(b), b.kota, b.mor ? `MOR ${b.mor}` : ""].filter(Boolean);
		const sub = spbe && !b.gerbang ? "gate belum terdaftar" : "";
		const email = b.operator_email || [];
		const operator = email.length
			? email.map((e) => `<div>${esc(e)}</div>`).join("")
			: b.operator
			? `${esc(b.operator)} akun`
			: '<span class="text-muted">Belum ada</span>';
		// an SPBE's PC belongs to its gate row: an SPBE site without one registers it first
		const tambahPc = !spbe || b.gerbang ? tombol("pc", "Tambah PC", b) : tombol("gerbang", "Daftarkan Gate", b);
		const aksi = b.nonaktif ? tombol("aktifkan", "Aktifkan lagi", b, "utama") : [tambahPc, tombol("nonaktifkan", "Nonaktifkan", b, "bahaya")].join("");
		// the gate row's "Daftar dari tablet" switch (design 2026-12-22): only an SPBE with a gate row has one
		const tablet =
			spbe && b.gerbang
				? `<dt>Daftar dari tablet</dt><dd class="daftar-tablet"><div>${b.daftar_tablet ? '<span class="chip aktif">Nyala</span>' : '<span class="chip mati">Mati</span>'}
					<div class="text-muted small">Saat nyala, data dari tablet gate ini dipakai semua SPBE di MOR-nya.</div></div>
					${tombol("tablet", b.daftar_tablet ? "Matikan" : "Nyalakan", b)}</dd>`
				: "";
		return `<div class="blok situs-bagian${b.nonaktif ? " mati" : ""}" data-plant-floor="${esc(b.plant_floor)}" data-jenis="${esc(b.jenis)}">
			<div class="kepala"><div><div class="judul">${judul.map(esc).join(" · ")}${b.nonaktif ? '<span class="chip mati">Nonaktif</span>' : ""}</div>
				${sub ? `<div class="sub">${esc(sub)}</div>` : ""}</div></div>
			<dl class="info"><dt>Operator</dt><dd class="operator">${operator}</dd>${tablet}</dl>
			${daftarPc(b.pc || [], "Belum ada PC. Klik Tambah PC.")}
			<div class="kaki">${aksi}</div></div>`;
	}

	// status of one PC: a dot, a chip and what it last said
	function statusPc(p) {
		if (p.status === "Dicabut") return { titik: "", chip: '<span class="chip dicabut">Dicabut</span>' };
		if (p.status === "Aktif") {
			if (basi(p)) return { titik: "merah", chip: '<span class="chip basi">Tidak lapor</span>' };
			return { titik: p.terakhir_lapor ? "hijau" : "kuning", chip: '<span class="chip aktif">Aktif</span>' };
		}
		// both stamps are the system's zone, "YYYY-MM-DD HH:MM:SS": they compare as text
		const habis = p.kode_berlaku_sampai && String(p.kode_berlaku_sampai).slice(0, 19) < frappe.datetime.system_datetime();
		return {
			titik: habis ? "" : "kuning",
			chip: `<span class="chip">${esc(p.status)}</span>`,
			catatan: !p.kode_berlaku_sampai ? "" : habis ? "Kode habis, buat PC baru" : `kode berlaku sampai ${jam(p.kode_berlaku_sampai)}`,
		};
	}

	function pcHtml(p, label) {
		const s = statusPc(p);
		const u = pembaruanPc(p);
		const fakta = [
			["Lapor terakhir", esc(lalu(p.terakhir_lapor))],
			["Sertifikat s.d.", p.sertifikat_sampai ? esc(tanggal(p.sertifikat_sampai)) : "-"],
			["Antrian", esc(p.antrian ?? 0)],
			p.karantina > 0 ? ["Karantina", esc(p.karantina)] : null,
			["Agen", p.versi_agen ? esc(p.versi_agen) : "-"],
			...u.fakta,
		].filter(Boolean);
		const rinci =
			p.status === "Menunggu aktivasi"
				? `<div class="rinci">${esc(s.catatan)}</div>`
				: `<dl class="fakta">${fakta.map(([k, v]) => `<div><dt>${k}</dt> <dd>${v}</dd></div>`).join("")}</dl>`;
		return `<div class="pc${p.status === "Dicabut" ? " dicabut" : ""}"><span class="titik ${s.titik}"></span>
			<div class="isi"><div class="nama">${esc(label)}${s.chip}</div>${rinci}${u.tombol}</div>${
			p.status === "Dicabut" ? "" : `<button class="btn btn-xs tombol bahaya-kecil" data-a="cabut" data-pc="${esc(p.nama)}">Cabut</button>`
		}</div>`;
	}

	const daftarPc = (pcs, kosong) =>
		`<div class="daftar-pc"><div class="kop">PC (${pcs.length})</div>${
			pcs.length ? pcs.map((p) => pcHtml(p, p.nama)).join("") : `<div class="kosong">${kosong}</div>`
		}</div>`;

	// `s` null: the PCs whose SPBE no longer exists
	function blokSpbe(s, pcs) {
		return `<div class="blok"><div class="kepala"><div>
				<div class="judul">${s ? esc(s.nama_spbe) : "Tanpa SPBE"}</div>
				<div class="sub">${s ? [s.nama, s.mor].map(esc).join(" · ") : "SPBE-nya sudah dihapus"}</div></div></div>
			${daftarPc(pcs, "Belum ada PC. Klik Tambah PC.")}
			${s ? `<div class="kaki"><button class="btn btn-sm tombol" data-a="pcspbe" data-spbe="${esc(s.nama)}">Tambah PC</button></div>` : ""}</div>`;
	}

	// PT Baru: the first site's kind, then the BPT Baru or SPBE Baru flow
	function ptBaru() {
		const d = dialog({
			title: "PT Baru",
			fields: [
				{
					fieldname: "jenis",
					label: "Lokasi pertama",
					fieldtype: "Select",
					options: "BPT\nSPBE",
					default: "BPT",
					reqd: 1,
					description: "Lokasi kedua (BPT atau SPBE lainnya) ditambahkan nanti dari halaman PT-nya.",
				},
			],
			primary_action_label: "Lanjut",
			primary_action: (v) => {
				d.hide();
				bengkelBaru(v.jenis === "SPBE");
			},
		});
		d.show();
	}

	// ---------- Bengkel Baru, then Pemilik, then PC ----------

	// `spbe`: SPBE Baru (Abel 2026-12-07), the same form without Pertamina's list (it holds BPTs), through `buat_spbe`,
	// then its owner and its first PC SPBE
	function bengkelBaru(spbe = false) {
		const daftar = Object.fromEntries((data.terdaftar || []).map((t) => [t.nama, t]));
		let dariDaftar = false;
		let kodeSendiri = false;
		const d = dialog({
			title: spbe ? "SPBE Baru" : "BPT Baru",
			fields: [
				...(spbe ? [{ fieldname: "catatan", fieldtype: "HTML", options: '<p class="text-muted small">PT yang sudah punya BPT: buka PT-nya lalu klik "Tambah SPBE", bukan di sini.</p>' }] : []),
				{
					hidden: spbe ? 1 : 0,
					fieldname: "pilih",
					label: "PT dari daftar Pertamina",
					fieldtype: "Autocomplete",
					description: "Ketik untuk mencari. PT yang belum ada di daftar: pilih \"PT lain (ketik)\".",
					options: [
						{ label: "PT lain (ketik)", value: LAIN },
						// Autocomplete writes labels as HTML: escaped
						...(data.terdaftar || []).map((t) => ({ label: esc(t.nama), value: t.nama, description: esc(`MOR ${t.mor}${t.kota ? " · " + t.kota : ""}`) })),
					],
					onchange: () => pilih(d.get_value("pilih")),
				},
				{ fieldname: "nama_pt", label: "Nama PT", fieldtype: "Data", reqd: 1 },
				{ fieldname: "singkatan", label: "Singkatan", fieldtype: "Data", reqd: 1, description: "2 sampai 5 huruf besar atau angka, tanpa spasi atau tanda hubung. Contoh: SMD." },
				{
					fieldname: "kode",
					label: spbe ? "Kode SPBE" : "Kode BPT",
					fieldtype: "Data",
					reqd: 1,
					description: "Aturannya sama: 2 sampai 5 huruf besar atau angka, tanpa tanda hubung. Terisi otomatis dari singkatan, boleh diganti.",
				},
				{ fieldname: "mor", label: "MOR", fieldtype: "Select", options: [{ value: "", label: "" }, ...MOR], reqd: 1 },
				{ fieldname: "kol", fieldtype: "Column Break" },
				{
					fieldname: "koordinat",
					label: "Koordinat",
					fieldtype: "Data",
					reqd: 1,
					description: "Di Google Maps klik kanan titik lokasinya, klik angka paling atas (tersalin), lalu tempel di sini. Contoh -6.8576, 107.9213",
					onchange: () => cekKoordinat(),
				},
				{ fieldname: "cek_koordinat", fieldtype: "HTML", options: '<div class="text-muted small cek-koordinat"></div>' },
				{ fieldname: "paket", label: "Paket", fieldtype: "Select", options: PAKET.join("\n"), default: "Max", reqd: 1 },
				{ fieldname: "kota", label: "Kota", fieldtype: "Data" },
				{ fieldname: "wilayah", label: "Wilayah", fieldtype: "Data" },
				{ fieldname: "bagian", fieldtype: "Section Break" },
			],
			size: "large",
			primary_action_label: "Buat",
			primary_action: (v) =>
				d
					.kirim(() => {
						// the server checks the same (bengkel.RE_KODE); here the user hears it before a round trip
						if (!POLA_KODE.test(String(v.singkatan || "").toUpperCase())) throw Object.assign(new Error(SALAH_SINGKATAN), { field: "singkatan" });
						if (!POLA_KODE.test(String(v.kode || "").toUpperCase())) throw Object.assign(new Error(SALAH_KODE), { field: "kode" });
						const k = uraiKoordinat(v.koordinat);
						if (!k) throw Object.assign(new Error(SALAH_KOORDINAT), { field: "koordinat" });
						return panggil(spbe ? "buat_spbe" : "buat_bengkel", {
							nama_pt: v.nama_pt,
							singkatan: String(v.singkatan || "").toUpperCase(),
							kode: String(v.kode || "").toUpperCase(),
							mor: v.mor,
							lintang: k.lintang,
							bujur: k.bujur,
							paket: v.paket,
							kota: v.kota || "",
							wilayah: v.wilayah || "",
							...(spbe ? {} : { dari_daftar: dariDaftar ? 1 : 0 }),
						}).catch((e) => {
							// the server's range refusal names lintang or bujur; the dialog has one box for both
							if (e.field === "lintang" || e.field === "bujur") e.field = "koordinat";
							throw e;
						});
					})
					.then(async (h) => {
						d.hide();
						frappe.show_alert({ message: `${spbe ? "SPBE" : "BPT"} ${esc(h.company)} dibuat.`, indicator: "green" });
						buka(h.company); // the new PT's own view
						await muat(true);
						const b = { company: h.company, plant_floor: h.plant_floor, kode: String(v.kode || "").toUpperCase() };
						await formPemilik(b, true);
						await (spbe ? formPc(null, true, h.spbe) : formPc(b, true));
						muat();
					})
					.catch(() => {}),
		});

		// what the box was read as, with a link to check the point on Google Maps (numbers only reach the HTML)
		function cekKoordinat() {
			const el = d.fields_dict.cek_koordinat.$wrapper.find(".cek-koordinat");
			const k = uraiKoordinat(d.get_value("koordinat"));
			if (!d.get_value("koordinat")) return el.text("");
			if (!k) return el.text(SALAH_KOORDINAT);
			el.html(
				`Lintang ${k.lintang} · Bujur ${k.bujur} · <a href="https://www.google.com/maps?q=${k.lintang},${k.bujur}" target="_blank" rel="noopener noreferrer">cek di Google Maps</a>`
			);
		}

		function pilih(nilai) {
			const t = daftar[nilai];
			if (t) {
				dariDaftar = true;
				d.set_values({
					nama_pt: t.nama,
					mor: t.mor ? String(t.mor) : "",
					kota: t.kota || "",
					koordinat: t.lat != null && t.lon != null ? `${t.lat}, ${t.lon}` : "",
				});
				d.set_df_property("nama_pt", "read_only", 1);
			} else {
				if (dariDaftar) d.set_value("nama_pt", "");
				dariDaftar = false;
				d.set_df_property("nama_pt", "read_only", 0);
			}
		}

		d.show();
		d.fields_dict.singkatan.$input.on("input", function () {
			if (!kodeSendiri) d.set_value("kode", this.value.toUpperCase());
		});
		d.fields_dict.kode.$input.on("input", () => (kodeSendiri = true));
	}

	// Resolves when done, skipped or closed. `lewati`: the wizard's "Lewati".
	// `emailPt`: the e-mail of the owner the PT already has (its other site's): the account is picked, not typed again
	function formPemilik(b, lewati = false, emailPt = "") {
		return new Promise((selesai) => {
			let hasil = null;
			const d = dialog({
				title: `Pemilik: ${esc(b.company)}`, // Dialog.set_title writes .html()
				fields: [
					{
						fieldname: "akun_lama",
						label: "Pakai akun pemilik yang sudah ada",
						fieldtype: "Check",
						default: emailPt ? 1 : 0,
						description: "Untuk pemilik yang sudah punya BPT atau SPBE lain. Sandi dan OTP-nya tetap. Satu PT satu pemilik.",
					},
					{ fieldname: "nama", label: "Nama", fieldtype: "Data", depends_on: "eval:!doc.akun_lama", mandatory_depends_on: "eval:!doc.akun_lama" },
					{ fieldname: "email", label: "Email", fieldtype: "Data", options: "Email", reqd: 1, default: emailPt || undefined },
					...FIELD_SANDI.map((f) => ({
						...f,
						depends_on: f.depends_on ? "eval:!doc.akun_lama && doc.cara_sandi=='Ketik sendiri'" : "eval:!doc.akun_lama",
						mandatory_depends_on: f.mandatory_depends_on ? "eval:!doc.akun_lama && doc.cara_sandi=='Ketik sendiri'" : "eval:!doc.akun_lama",
						reqd: 0,
					})),
				],
				primary_action_label: "Simpan",
				primary_action: (v) =>
					d
						.kirim(() =>
							panggil(
								"buat_pemilik",
								v.akun_lama
									? { plant_floor: b.plant_floor, email: v.email, akun_lama: 1 }
									: { plant_floor: b.plant_floor, email: v.email, nama: v.nama, pwd_sementara: sandiDari(v) }
							)
						)
						.then((pw) => {
							// an existing owner gets no new password: the server answers nothing
							if (pw) hasil = { email: v.email, pw };
							else frappe.show_alert({ message: `${esc(v.email)} sekarang juga pemilik ${esc(b.company)}.`, indicator: "green" });
							d.hide();
							if (!pw) muat();
						})
						.catch(() => {}),
				secondary_action_label: lewati ? "Lewati" : "Batal",
				secondary_action: () => d.hide(),
			});
			d.onhide = async () => {
				d.$wrapper.remove(); // the typed password with it
				if (hasil) {
					await tampilRahasia({ judul: "Sandi Sementara Pemilik", untuk: `Sandi sementara untuk ${hasil.email}. Berlaku 24 jam, wajib diganti saat masuk pertama.`, nilai: hasil.pw });
					hasil = null;
					muat();
				}
				selesai();
			};
			d.show();
		});
	}

	function resetPemilik(b) {
		const pemilik = (b.pemilik || []).filter((p) => p.aktif);
		let hasil = null;
		const d = dialog({
			title: `Reset OTP Pemilik: ${esc(b.company)}`,
			fields: [
				{
					fieldname: "email",
					label: "Pemilik",
					fieldtype: "Select",
					options: pemilik.map((p) => ({ value: p.email, label: esc(p.email) })),
					default: pemilik[0]?.email,
					reqd: 1,
				},
				{ fieldname: "catatan", fieldtype: "HTML", options: '<p class="text-muted small">OTP lama dilupakan dan sesinya diakhiri. Saat masuk dengan sandi sementara, kode QR baru muncul di layar login bila perannya wajib OTP (Setelan Akses).</p>' },
				...FIELD_SANDI,
			],
			primary_action_label: "Reset",
			primary_action: (v) =>
				d
					.kirim(() => panggil("reset_pemilik", { email: v.email, pwd_sementara: sandiDari(v) }))
					.then((pw) => {
						hasil = { email: v.email, pw };
						d.hide();
					})
					.catch(() => {}),
			secondary_action_label: "Batal",
			secondary_action: () => d.hide(),
		});
		d.onhide = async () => {
			d.$wrapper.remove();
			if (hasil) {
				await tampilRahasia({ judul: "Sandi Sementara Pemilik", untuk: `Sandi sementara untuk ${hasil.email}. Berlaku 24 jam, wajib diganti saat masuk pertama.`, nilai: hasil.pw });
				hasil = null;
				muat();
			}
		};
		d.show();
	}

	// A PC (a machine's or a SPBE's): the cloud makes a one-time code, shown once as a QR and as text. No key, no
	// rotation: to replace a PC, "Cabut" it and add another. Resolves when done, skipped or closed.
	// `b` null: the SPBE section's buttons (jenis SPBE only; a SPBE card's passes its SPBE in `spbePilih`). A PC SPBE
	// belongs to the SPBE picked in `lokasi` (Phase 4); a PC BPT to the card's bengkel.
	function formPc(b, lewati = false, spbePilih = "") {
		return new Promise((selesai) => {
			let hasil = null;
			const spbe = (data.spbe || []).map((s) => ({
				value: s.nama,
				label: esc(`${s.nama} · ${s.nama_spbe} · ${s.mor}`), // Frappe's Select writes labels with .html()
			}));
			const d = dialog({
				title: b ? `PC: ${esc(b.company)}` : "PC SPBE",
				fields: [
					{
						fieldname: "jenis",
						label: "Jenis PC",
						fieldtype: "Select",
						options: (b ? JENIS_PC : ["SPBE"]).join("\n"),
						default: b ? "BPT" : "SPBE",
						read_only: b ? 0 : 1,
						reqd: 1,
					},
					{
						fieldname: "lokasi",
						label: "SPBE",
						fieldtype: "Select",
						options: spbe,
						default: spbePilih || undefined,
						depends_on: "eval:doc.jenis=='SPBE'", // none picked: the server's "SPBE tidak ada." under it, no dialog
						description: spbe.length ? "" : "Belum ada SPBE. Klik Daftar SPBE dulu.",
					},
				],
				primary_action_label: "Buat kode",
				primary_action: (v) =>
					d
						.kirim(() =>
							panggil("bpt.perangkat.tambah", { lokasi: v.jenis === "SPBE" ? v.lokasi || "" : b.plant_floor, jenis: v.jenis })
						)
						.then((h) => {
							hasil = { ...h, jenis: v.jenis };
							d.hide();
						})
						.catch(() => {}),
				secondary_action_label: lewati ? "Lewati" : "Batal",
				secondary_action: () => d.hide(),
			});
			d.onhide = async () => {
				d.$wrapper.remove();
				if (hasil) {
					const h = hasil;
					hasil = null;
					await tampilRahasia({
						judul: "Kode aktivasi PC",
						untuk: `${h.nama} · ${h.jenis} · berlaku 30 menit (sampai ${jam(h.berlaku_sampai)})`,
						nilai: h.kode,
						qr: h.qr,
					});
					muat();
				}
				selesai();
			};
			d.show();
		});
	}

	// A SPBE (the gate DocType "SPBE", rehearsal snag 14: there was no way to it from this page, and /desk/spbe/new
	// was easy to miss for the SPBE Plant Floor's form), linked to its SPBE site (Task 7, 2026-11-24: that SPBE's owner
	// and operator then read its gate data) through `bengkel.daftar_spbe`, which checks everything again. Then straight
	// to its first PC, like Bengkel Baru.
	// `lokasiPilih`: an SPBE site card's "Daftarkan Gate" picks its own site
	function spbeBaru(lokasiPilih = "") {
		const lokasi = (data.lokasi_spbe || []).map((p) => ({ value: p.nama, label: esc(`${p.nama} · ${p.mor}`) })); // .html()
		const d = dialog({
			title: "Daftar SPBE",
			fields: [
				{
					fieldname: "plant_floor",
					label: "SPBE (lokasi)",
					fieldtype: "Select",
					options: [{ value: "", label: "" }, ...lokasi],
					default: lokasiPilih || undefined,
					read_only: lokasiPilih ? 1 : 0,
					reqd: 1,
					description: lokasi.length ? "Pemilik dan operator lokasi ini akan melihat data gate-nya." : "Belum ada lokasi SPBE yang belum terdaftar.",
					// the MOR is always the site's (the server refuses another one: leak hunt RISK 2)
					onchange: () => {
						const p = (data.lokasi_spbe || []).find((x) => x.nama === d.get_value("plant_floor"));
						d.set_value("mor", (p && p.mor) || "");
					},
				},
				{ fieldname: "kode", label: "Kode", fieldtype: "Data", reqd: 1, description: "Huruf besar, angka atau tanda minus, misal SPBE-CRB1. Tidak bisa diubah nanti." },
				{ fieldname: "nama_spbe", label: "Nama SPBE", fieldtype: "Data", reqd: 1 },
				{ fieldname: "mor", label: "MOR", fieldtype: "Data", read_only: 1, description: "Ikut MOR lokasinya." },
				{ fieldname: "kota", label: "Kota", fieldtype: "Data" },
			],
			primary_action_label: "Simpan",
			primary_action: (v) =>
				d
					.kirim(async () => {
						const kode = String(v.kode || "").trim().toUpperCase();
						if (!POLA_KODE_SPBE.test(kode)) throw Object.assign(new Error("Pakai 2 sampai 20 huruf besar, angka atau tanda minus."), { field: "kode" });
						if ((data.spbe || []).some((s) => s.nama.toUpperCase() === kode)) throw Object.assign(new Error("Kode SPBE ini sudah ada."), { field: "kode" });
						const h = await panggil("daftar_spbe", { kode, nama_spbe: v.nama_spbe, mor: v.mor || "", kota: v.kota || "", plant_floor: v.plant_floor || "" });
						return h.spbe;
					})
					.then(async (kode) => {
						d.hide();
						frappe.show_alert({ message: `SPBE ${esc(kode)} didaftarkan.`, indicator: "green" });
						await muat(true);
						await formPc(null, true, kode);
						muat(true);
					})
					.catch(() => {}),
		});
		d.show();
		if (lokasiPilih) {
			const p = (data.lokasi_spbe || []).find((x) => x.nama === lokasiPilih);
			d.set_value("mor", (p && p.mor) || "");
		}
	}

	// the card of the PT's other site (a PT may run one BPT and one SPBE), or undefined
	const situsSaudara = (b) => b.saudara && [...(data.bengkel || []), ...(data.situs_spbe || [])].find((x) => x.plant_floor === b.saudara.plant_floor);
	const emailPemilik = (b) => ((b && b.pemilik) || []).find((p) => p.aktif)?.email || "";

	// "Tambah SPBE" on a BPT's card, "Tambah BPT" on an SPBE's (tambah_lokasi): the new site joins the same PT and
	// takes its MOR, package and owner; then the owner step (the PT's account picked) and the first PC
	function tambahLokasi(b) {
		const jenis = b.jenis === "SPBE" ? "BPT" : "SPBE";
		const k = b.lintang != null && b.bujur != null ? `${b.lintang}, ${b.bujur}` : "";
		const d = dialog({
			title: `Tambah ${jenis}: ${esc(b.company)}`,
			fields: [
				{ fieldname: "catatan", fieldtype: "HTML", options: `<p class="text-muted small">${jenis} ini masuk ke PT yang sama: MOR, paket dan pemiliknya ikut PT. Satu PT paling banyak satu BPT dan satu SPBE.</p>` },
				{ fieldname: "kode", label: `Kode ${jenis}`, fieldtype: "Data", reqd: 1, default: b.saran_kode || "", description: "2 sampai 5 huruf besar atau angka, tanpa tanda hubung. Terisi dari singkatan PT, boleh diganti." },
				{ fieldname: "mor", label: "MOR", fieldtype: "Data", read_only: 1, default: b.mor ? `MOR ${b.mor}` : "", description: "Ikut MOR lokasi PT ini." },
				{ fieldname: "paket", label: "Paket", fieldtype: "Data", read_only: 1, default: b.paket, description: "Paket milik PT, berlaku untuk BPT dan SPBE-nya." },
				{ fieldname: "kol", fieldtype: "Column Break" },
				{
					fieldname: "koordinat",
					label: "Koordinat",
					fieldtype: "Data",
					reqd: 1,
					default: k,
					description: "Terisi dari lokasi yang sudah ada. Ganti kalau lokasinya beda. Contoh -6.8576, 107.9213",
				},
				{ fieldname: "kota", label: "Kota", fieldtype: "Data", default: b.kota || "" },
				{ fieldname: "wilayah", label: "Wilayah", fieldtype: "Data", default: b.wilayah || "" },
			],
			size: "large",
			primary_action_label: "Buat",
			primary_action: (v) =>
				d
					.kirim(() => {
						const kode = String(v.kode || "").toUpperCase();
						if (!POLA_KODE.test(kode)) throw Object.assign(new Error(SALAH_KODE), { field: "kode" });
						const kk = uraiKoordinat(v.koordinat);
						if (!kk) throw Object.assign(new Error(SALAH_KOORDINAT), { field: "koordinat" });
						return panggil("tambah_lokasi", {
							company: b.company,
							jenis,
							kode,
							lintang: kk.lintang,
							bujur: kk.bujur,
							kota: v.kota || "",
							wilayah: v.wilayah || "",
						})
							.catch((e) => {
								if (e.field === "lintang" || e.field === "bujur") e.field = "koordinat";
								if (e.field === "company" || e.field === "jenis") e.field = ""; // no box of its own: the dialog's line
								throw e;
							})
							.then((h) => ({ h, kode }));
					})
					.then(async ({ h, kode }) => {
						d.hide();
						frappe.show_alert({ message: `${jenis} ${esc(kode)} ditambahkan ke ${esc(h.company)}.`, indicator: "green" });
						try {
							await muat(true);
							const baru = { company: h.company, plant_floor: h.plant_floor, kode };
							if (!h.pemilik_ada) await formPemilik(baru, true, emailPemilik(b)); // the PT's owner holds this role already: straight to the PC
							await (jenis === "SPBE" ? formPc(null, true, h.spbe) : formPc(baru, true));
						} catch (e) {
							galat(e); // the dialog is gone: the screen's own line (the site itself exists already)
						}
						muat();
					})
					.catch(() => {}), // a refusal of the call itself is already drawn in the dialog
		});
		d.show();
	}

	function aktifkan(b, aktif) {
		const nama = esc(b.lokasi || b.company);
		const s = situsSaudara(b);
		const lain = s ? esc(s.lokasi || s.company) : "";
		let teks;
		if (aktif) {
			teks = s
				? `Aktifkan lagi ${nama}? PC lokasi ini aktif kembali. ${s.nonaktif ? "Pemilik PT ikut aktif kembali." : "Pemilik PT tetap aktif."} Operator lokasi ini tetap nonaktif sampai pemilik mengaktifkannya.`
				: `Aktifkan lagi ${nama}? Pemilik dan PC-nya aktif kembali; operator tetap nonaktif sampai pemilik mengaktifkannya.`;
		} else if (!s) {
			teks = `Nonaktifkan ${nama}? Pemilik, operator dan PC-nya dinonaktifkan dan sesinya diakhiri. Datanya tetap tersimpan.`;
		} else if (s.nonaktif) {
			teks = `Nonaktifkan ${nama}? Operator dan PC lokasi ini dinonaktifkan dan sesinya diakhiri. Pemilik PT ikut dinonaktifkan karena ${lain} sudah nonaktif. Datanya tetap tersimpan.`;
		} else {
			teks = `Nonaktifkan ${nama}? Hanya operator dan PC lokasi ini yang dinonaktifkan dan sesinya diakhiri. Pemilik PT tetap aktif karena ${lain} masih aktif. Datanya tetap tersimpan.`;
		}
		frappe.confirm(teks, async () => {
			try {
				// per site (2026-12-17): the card's own Plant Floor, not its PT
				await panggil("aktifkan", { plant_floor: b.lokasi || b.plant_floor, aktif: aktif ? 1 : 0 });
				galat();
				frappe.show_alert({ message: aktif ? "Lokasi diaktifkan." : "Lokasi dinonaktifkan.", indicator: "green" });
			} catch (e) {
				galat(e);
			}
			muat();
		});
	}

	function aturTablet(b) {
		const nyala = !b.daftar_tablet;
		const teks = nyala
			? `Nyalakan Daftar dari tablet untuk ${esc(b.gerbang)}? Tablet gate ini bisa mendaftarkan agen, kendaraan, tag RFID, AMT dan SPA/LO. Risikonya: kalau PC ini dicuri atau rusak, data palsu dari PC ini dipercaya semua SPBE di MOR ${esc(b.mor ?? "")}. Nyalakan hanya selama perlu.`
			: `Matikan Daftar dari tablet untuk ${esc(b.gerbang)}? Data yang sudah dibagi tetap dibagi ke SPBE lain di MOR ini, termasuk perubahannya (misalnya tag hilang). Data baru dari tablet ini tidak dibagi lagi.`;
		frappe.confirm(teks, async () => {
			try {
				await panggil("atur_daftar_tablet", { spbe: b.gerbang, aktif: nyala ? 1 : 0 });
				galat();
				frappe.show_alert({ message: nyala ? "Daftar dari tablet dinyalakan." : "Daftar dari tablet dimatikan.", indicator: "green" });
			} catch (e) {
				galat(e);
			}
			muat();
		});
	}

	// The button stays off from the click until the call ends (a double click must not ask twice); a "No" or a
	// closed dialog gives it back
	function cabut(nama, tombol) {
		let jalan = false;
		tombol.disabled = true;
		frappe.confirm(
			`Cabut PC ${esc(nama)}? Sertifikat dan kuncinya langsung ditolak.`,
			async () => {
				jalan = true;
				try {
					await panggil("bpt.perangkat.cabut", { nama });
					galat();
					frappe.show_alert({ message: "PC dicabut.", indicator: "green" });
				} catch (e) {
					galat(e);
					tombol.disabled = false;
				}
				muat();
			},
			() => {
				if (!jalan) tombol.disabled = false;
			}
		);
	}

	isi.on("click", ".ptbaru", () => ptBaru());
	isi.on("click", ".tab-lokasi [data-tab]", function () {
		buka("", this.dataset.tab);
	});
	// a PT row opens its view (click, or Enter on the focused row)
	isi.on("click keydown", ".pt-baris", function (e) {
		if (e.type === "keydown" && e.key !== "Enter") return;
		buka(this.dataset.pt);
	});
	isi.on("click", "button.kembali", () => buka(""));
	isi.on("click", "button[data-a]", function () {
		// a PC SPBE's buttons belong to no site row
		if (this.dataset.a === "cabut") return cabut(this.dataset.pc, this);
		if (this.dataset.a === "pcspbe") return formPc(null, false, this.dataset.spbe || "");
		if (this.dataset.a === "spbebaru") return spbeBaru();
		const v = this.dataset.versi;
		const aksiR = {
			"rilis-ambil": () => ambilRilis(),
			"rilis-jendela": () => ubahJendela(),
			"rilis-lama": () => {
				rilisLama = !rilisLama;
				panelRilis();
				isi.find("[data-a=rilis-lama]").trigger("focus"); // redrawn: the keyboard stays on it
			},
			"rilis-jeda": () =>
				aksiRilis(
					"bpt.rilis.jeda",
					{ aktif: rilis?.jeda ? 0 : 1 },
					rilis?.jeda ? "Lanjutkan pembaruan PC?" : "Jeda semua pembaruan PC? PC yang sedang memasang tetap menyelesaikannya.",
					rilis?.jeda ? "Pembaruan dilanjutkan." : "Pembaruan dijeda.",
					this
				),
			"rilis-siap": () => aksiRilis("bpt.rilis.status", { rilis: this.dataset.rilis, status: "Siap" }, `Jadikan ${esc(v)} Siap? Setelah Siap, rilis ini bisa dipasang ke PC.`, `${esc(v)} Siap.`, this),
			"rilis-tarik": () =>
				aksiRilis("bpt.rilis.status", { rilis: this.dataset.rilis, status: "Ditarik" }, `Tarik ${esc(v)}? Tidak akan ditawarkan ke PC lagi, dan tidak bisa dibatalkan.`, `${esc(v)} ditarik.`, this),
			"rilis-bawaan": () =>
				aksiRilis("bpt.rilis.bawaan", { produk: PRODUK_SPBE, versi: v }, `Jadikan ${esc(v)} bawaan? PC yang ikut bawaan memasangnya di jendela malam.`, `Bawaan: ${esc(v)}.`, this),
			"rilis-semua": () =>
				aksiRilis(
					"bpt.rilis.bawaan",
					{ produk: PRODUK_SPBE, versi: v, semua: 1 },
					`Terapkan ${esc(v)} ke semua PC SPBE? Jadi bawaan, dan PC yang tujuannya lebih lama ikut bawaan. PC uji coba di versi lebih baru tetap.`,
					`${esc(v)} diterapkan ke semua.`,
					this
				),
			"pc-atur": () => aturPc(this.dataset.pc),
			"pc-sekarang": () =>
				aksiRilis("bpt.rilis.sekarang", { pc: this.dataset.pc }, `Update ${esc(this.dataset.pc)} sekarang? Setelah unduhan siap, jalur langsung dikosongkan: truk yang sedang diperiksa harus mengulang, truk yang palangnya sudah terbuka diselesaikan dulu.`, "Update dijadwalkan.", this),
		}[this.dataset.a];
		if (aksiR) return aksiR();
		const b = situsDari(this.dataset.pf);
		if (!b) return;
		({
			// a PT's second site: its owner is the PT's (one account per PT), so the first one is offered
			pemilik: () => formPemilik(b, false, emailPemilik(situsSaudara(b))),
			tambahlokasi: () => tambahLokasi(b),
			// every owner of the PT (both sites), once per e-mail
			reset: () =>
				resetPemilik({ ...b, pemilik: [...new Map([b, situsSaudara(b) || {}].flatMap((x) => x.pemilik || []).map((p) => [p.email, p])).values()] }),
			pc: () => (b.jenis === "SPBE" ? formPc(null, false, b.gerbang) : formPc(b)),
			gerbang: () => spbeBaru(b.plant_floor),
			nonaktifkan: () => aktifkan(b, false),
			aktifkan: () => aktifkan(b, true),
			tablet: () => aturTablet(b),
		})[this.dataset.a]?.();
	});
	isi.on("change", "select.paket", async function () {
		const situs = semuaSitus().filter((x) => x.company === this.dataset.pt);
		const b = situs[0];
		if (!b) return;
		const paket = this.value;
		const ubah = async () => {
			this.disabled = true;
			try {
				await panggil("ubah_paket", { company: b.company, paket });
				galat();
				frappe.show_alert({ message: `Paket ${esc(b.company)}: ${esc(paket)}.`, indicator: "green" });
			} catch (e) {
				galat(e);
			}
			muat();
		};
		// the package is the PT's: it holds for both of its sites; "No" or a closed dialog puts the old one back
		if (situs.length > 1) frappe.confirm(`Paket berlaku untuk BPT dan SPBE PT ini. Ubah paket ${esc(b.company)} jadi ${esc(paket)}?`, ubah, () => (this.value = b.paket));
		else ubah();
	});
	isi.on("change", ".status-rilis", () => panelRilis());
	isi.on("input", ".cari-rilis", () => panelRilis());

	// Live (rehearsal snag 15): perangkat.kabar sends Frappe's `list_update` on Perangkat Lokasi's room after a PC is
	// added, activates, reports, renews or is cut. A list view calls realtime.off("list_update") for every handler,
	// so `tampil` (each page show) hooks it again. One refetch at most every 3 s, only while the page shows; a
	// minute's tick redraws "lapor N menit lalu" and the stale marks without a call.
	const tampak = () => page.wrapper.is(":visible");
	let tunda = null;
	const dengar = (d) => {
		if (d?.doctype !== "Perangkat Lokasi" || tunda || !tampak()) return;
		tunda = setTimeout(() => {
			tunda = null;
			muat(true);
		}, 3000);
	};
	function tampil() {
		frappe.realtime.doctype_subscribe("Perangkat Lokasi");
		frappe.realtime.off("list_update", dengar);
		frappe.realtime.on("list_update", dengar);
		if (dimuat) muat(true);
	}
	setInterval(() => dimuat && tampak() && gambar(), 60000);
	// back/forward between the PT list and a PT view stays on this page: redraw from the URL
	window.addEventListener("popstate", () => dimuat && tampak() && gambar());

	tampil();
	muat();
	return { muat, tampil };
};
