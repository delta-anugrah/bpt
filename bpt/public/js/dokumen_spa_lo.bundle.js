// Dokumen SPA/LO: the SPA and LO of the SPBE gate, issued and cancelled in the cloud (bpt/dokumen_spbe.py). The server
// scopes and judges everything; this only draws. Every value goes in with textContent (company names keep `&` and
// quotes), and every code is shown by its label from LABEL (the same words as setup.TERJEMAHAN). Calls are silent: an
// error is one inline line, never a dialog (a kept screen). Row actions live in AKSI, so Ubah and Riwayat (Task 2b) are
// one entry each. The look is a Fiori List Report (fiori_dasar's fio- blocks, fiori_dokumen.bundle.css).
import { alatHapus } from "./hapus.js";
import { pilihUrut } from "./urut.js";

frappe.provide("bpt.dokumen");

const LABEL = {
	SPA: "SPA", LO: "LO",
	OPEN: "Belum dipakai", IN_USE: "Sedang dipakai", CONSUMED: "Selesai", CANCELLED: "Batal",
	Cloud: "BPT Auto", "Manual gate": "Dibuat di gate",
	LPG_BULK: "LPG curah", LPG_3KG: "LPG 3 kg", LPG_5_5KG: "LPG 5,5 kg", LPG_12KG: "LPG 12 kg", LPG_50KG: "LPG 50 kg",
	KG: "kg", CYL: "tabung",
};
const lbl = (k) => LABEL[k] || k || "";
// Fiori object status: open info blue, in use critical orange, done positive green, cancelled neutral grey
const NADA_STATUS = { OPEN: "info", IN_USE: "kritis", CONSUMED: "positif", CANCELLED: "netral" };
// an Excel import row's state on the preview and in the result
const IMPOR_STATUS = {
	siap: ["Siap", "positif"], belum_lengkap: ["Belum lengkap", "kritis"], sudah_ada: ["Sudah ada", "netral"], gagal: ["Gagal", "negatif"],
};
// the blank form for it; `?v=` so a new release's file is not the browser's cached one
const TEMPLATE = `/assets/bpt/berkas/Template-Import-SPA-LO.xlsx?v=${frappe.boot.versions?.bpt || ""}`;
const IMPOR_MAKS = 2 * 1024 * 1024; // the server's IMPOR_BYTE
// "A", "A dan B", "A, B dan C"
const gabung = (l) => (l.length < 2 ? l.join("") : `${l.slice(0, -1).join(", ")} dan ${l[l.length - 1]}`);
// what an Excel draft lacks (`kurang`, labels from the server) as one plain instruction
function pesanKurang(kurang) {
	const isi = (kurang || []).filter((k) => k !== "Jenis");
	const jenis = (kurang || []).includes("Jenis");
	if (!isi.length) return `${jenis ? "Pilih jenis SPA atau LO" : "Lengkapi data"} supaya bisa dipakai di gate.`;
	return `${jenis ? "Pilih jenis SPA atau LO, lalu i" : "I"}si ${gabung(isi)} supaya bisa dipakai di gate.`;
}
// to the minute: the seconds of a validity window are noise
const waktu = (s) => (s ? frappe.datetime.str_to_user(s).replace(/:\d\d$/, "") : "");
// Select options reach Frappe's `.html()`: company names and plates come from PCs, so escape them
const opsi = (daftar) => daftar.map(([value, label]) => ({ value, label: frappe.utils.escape_html(label) }));
const PRODUK = ["LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"].map((k) => [k, LABEL[k]]);

// a server refusal as one plain line (the silent call's message, never HTML). Frappe's request.js hands a 417's error
// callback the parsed body, other codes the xhr or nothing
function pesan(x) {
	try {
		const m = JSON.parse((x?.responseJSON || x)._server_messages);
		// DOMParser's document is inert (no script, no image load), unlike jQuery's .html() on a detached div
		const teks = new DOMParser().parseFromString(String(JSON.parse(m[0]).message), "text/html").body.textContent;
		return teks.trim() || "Tidak bisa diproses. Coba lagi.";
	} catch (e) {
		return "Tidak bisa diproses. Coba lagi.";
	}
}
function panggil(method, args) {
	return new Promise((ok, gagal) =>
		frappe.call({ method, type: "POST", args, silent: true, callback: (r) => ok(r.message), error: (x) => gagal(pesan(x)) })
	);
}
// a node with a class and text, never HTML
function el(tag, kelas, teks) {
	const e = document.createElement(tag);
	if (kelas) e.className = kelas;
	if (teks !== undefined) e.textContent = teks;
	return e;
}
const status = (teks, nada, lembut) => el("span", `fio-status ${nada}${lembut ? " lembut" : ""}`, teks);
// the inline error line of a dialog (its HTML field `galat`)
const galatDlg = (d, m) => d.get_field("galat").$wrapper.empty().append($('<div class="galat fio-galat"></div>').text(m));

// the document's facts at the top of a dialog, Fiori's label-over-value pairs
function ringkas(b) {
	const g = el("div", "bpt-dok-ringkas");
	const pasang = [
		["Jenis", lbl(b.type)], // the number is in the dialog's title
		["SPBE", b.spbe_nama],
		["Perusahaan", b.company_name],
		["Plat", b.plate],
		["Muatan", [lbl(b.product), b.qty ? `${frappe.format(b.qty, { fieldtype: "Float" }, { only_value: true })} ${lbl(b.uom)}` : ""].filter(Boolean).join(", ")],
	];
	for (const [l, v] of pasang) {
		const p = el("div", "pasang");
		p.appendChild(el("div", "label", `${l}:`));
		p.appendChild(el("div", "nilai", v || "–"));
		g.appendChild(p);
	}
	const p = el("div", "pasang");
	p.appendChild(el("div", "label", "Status:"));
	const n = el("div", "nilai");
	n.appendChild(status(lbl(b.status), NADA_STATUS[b.status] || "netral"));
	p.appendChild(n);
	g.appendChild(p);
	return g;
}
const isiRingkas = (d, b) => d.get_field("ringkas").$wrapper.empty().append(ringkas(b));

bpt.dokumen.pasang = function (page, wrapper) {
	let bisaBuat = false; // the server's word (`bisa_ubah` in daftar: the switch on, not the read-only copy)
	let bisaEdit = false; // `bisa_edit`: the edit switch on, not the read-only copy
	let simulasiSpbe = []; // `bisa_simulasi`: the SPBEs this user may fill with Simulasi mySAP
	const isi = $(`<div class="bpt-dokumen fio-halaman">
		<div class="fio-kepala">
			<div><h1 class="fio-judul">Dokumen SPA/LO</h1>
			<div class="fio-subjudul">SPA dan LO yang dicek gate SPBE saat truk datang.</div></div>
		</div>
		<div class="fio-filter">
			<label>Cari:<input type="search" class="form-control input-sm f-cari" maxlength="100" placeholder="Nomor, perusahaan atau plat"></label>
			<label>SPBE:<select class="form-control input-sm f-spbe"></select></label>
			<label>Jenis:<select class="form-control input-sm f-type"></select></label>
			<label>Status:<select class="form-control input-sm f-status"></select></label>
			<label>Sumber:<select class="form-control input-sm f-sumber"></select></label>
			<label>Perlu dicek:<select class="form-control input-sm f-cek"></select></label>
			${pilihUrut()}
		</div>
		<div class="galat fio-galat"></div>
		<div class="fio-kartu">
			<div class="fio-toolbar"><h2 class="fio-toolbar-judul jumlah">Dokumen</h2><div class="fio-aksi"><span class="dok-unduh"></span><span class="fio-aksi dok-alat"></span></div></div>
			<div class="fio-gulir bungkus"></div>
			<div class="lagi"></div>
		</div></div>`).appendTo(page.main);
	const galat = isi.find(".galat");
	const tampil = (m) => galat.text(m || "");
	const isiPilih = (sel, daftar) => {
		const s = isi.find(sel).empty();
		s.append($("<option>").val("").text("Semua"));
		for (const [v, t] of daftar) s.append($("<option>").val(v).text(t));
	};
	isiPilih(".f-type", [["SPA", LABEL.SPA], ["LO", LABEL.LO]]);
	isiPilih(".f-status", ["OPEN", "IN_USE", "CONSUMED", "CANCELLED"].map((k) => [k, LABEL[k]]));
	isiPilih(".f-sumber", [["Cloud", lbl("Cloud")], ["Manual gate", lbl("Manual gate")], ["Simulasi mySAP", "Simulasi mySAP"], ["Import Excel", "Import Excel"]]);
	isiPilih(".f-cek", [["belum", "Belum lengkap"], ["bentrok", "Nomor ganda"]]);
	let namaSpbe = {};
	frappe.call({
		method: "frappe.client.get_list", silent: true,
		args: { doctype: "SPBE", fields: ["name", "nama_spbe"], limit_page_length: 0, order_by: "nama_spbe asc" },
		callback: (r) => {
			const l = r.message || [];
			namaSpbe = Object.fromEntries(l.map((s) => [s.name, s.nama_spbe]));
			isiPilih(".f-spbe", l.map((s) => [s.name, s.nama_spbe]));
			isi.find(".f-spbe").closest("label").toggle(l.length > 1); // one SPBE: nothing to choose
		},
		error: () => tampil("Daftar SPBE belum bisa dimuat."),
	});

	// row actions: label, button class (Batalkan red), who sees it for a row, what it does
	const AKSI = [
		{ nama: "Lengkapi", kelas: "lengkapi utama", tampak: (b) => bisaEdit && b.belum_lengkap && b.status === "OPEN", jalan: (b) => ubah(b) },
		{ nama: "Ubah", kelas: "ubah", tampak: (b) => bisaEdit && !b.belum_lengkap && b.status === "OPEN", jalan: (b) => ubah(b) },
		{ nama: "Riwayat", kelas: "riwayat", tampak: () => true, jalan: (b) => riwayat(b) },
		{
			nama: "Batalkan",
			kelas: "batal bahaya",
			tampak: (b) => bisaBuat && ["Cloud", "Simulasi mySAP", "Import Excel"].includes(b.sumber) && b.status === "OPEN",
			jalan: (b) => batalkan(b),
		},
	];

	let mulai = 0;
	let giliran = 0;
	const kolom = ["Dokumen", "SPBE / Perusahaan", "Truk / Muatan", "Berlaku", "Status", ""];

	function sel(tr, v, kelas) {
		const td = tr.insertCell();
		if (v instanceof Node) td.appendChild(v);
		else td.textContent = v === null || v === undefined || v === "" ? "–" : v;
		if (kelas) td.className = kelas;
		return td;
	}
	// a main line and a muted line under it, both through textContent
	function dua(atas, bawah, kelasAtas) {
		const s = el("span");
		s.appendChild(el("span", kelasAtas, atas || "–"));
		if (bawah) s.appendChild(el("span", "fio-kecil", bawah));
		return s;
	}
	function gambar(baris, tambah) {
		const tempat = isi.find(".bungkus");
		if (!tambah) tempat.empty();
		let t = tempat.find("table")[0];
		if (!t) {
			if (!baris.length) return tempat.append($('<div class="fio-kosong"></div>').text("Belum ada dokumen."));
			t = el("table", "fio-tabel");
			const kepala = t.createTHead().insertRow();
			hapus.kepala(kepala);
			for (const k of kolom) kepala.appendChild(el("th", "", k));
			t.createTBody();
			tempat.append(t);
		}
		const badan = t.tBodies[0];
		for (const b of baris) {
			const tr = badan.insertRow();
			hapus.sel(tr, b.name);
			// the document cell: number, its type and source under it, then its notes (clash, gate edit, reason)
			const dok = el("div");
			// the number may break after a "/" only (<wbr>: nothing extra when it is copied), never inside its digits
			const nomor = el("div", "nomor fio-utama");
			nomor.dataset.nomor = b.number || ""; // the whole number for tests: <wbr> splits its text
			(b.number || "–").split("/").forEach((s, i) => {
				if (i) nomor.append("/", document.createElement("wbr"));
				nomor.append(s);
			});
			dok.appendChild(nomor);
			const jenis = el("div", "jenis");
			jenis.appendChild(status(lbl(b.type) || "Jenis belum dipilih", b.type === "SPA" ? "info" : "netral", true));
			// where it came from, and who made it (a simulation's or import's maker is only in the tooltip: the line stays one)
			const sumber = el("span", "fio-kecil sumber", [lbl(b.sumber), b.sumber === "Cloud" && b.dibuat_oleh].filter(Boolean).join(", "));
			if (b.dibuat_oleh) sumber.title = `Dibuat oleh ${b.dibuat_oleh}`;
			jenis.appendChild(sumber);
			dok.appendChild(jenis);
			const ket = el("div", "ket");
			// an Excel draft: the gate does not get it until Lengkapi fills what it lacks
			if (b.belum_lengkap) {
				ket.appendChild(status("Belum lengkap", "kritis"));
				ket.appendChild(el("span", "alasan kurang", pesanKurang(b.kurang)));
			}
			if (b.bentrok_dengan) {
				ket.appendChild(status("Nomor ganda", "negatif", true));
				const a = el("a", "", "Lihat dokumen lain");
				a.href = `/desk/dokumen-spbe/${encodeURIComponent(b.bentrok_dengan)}`;
				ket.appendChild(a);
			}
			if (b.diubah_di_gate) ket.appendChild(status("Diubah di gate", "kritis", true));
			const teks = b.alasan_batal || b.alasan;
			if (teks) ket.appendChild(el("span", "alasan", `Alasan: ${teks}`));
			if (ket.childNodes.length) dok.appendChild(ket);
			sel(tr, dok, "kol-dok");
			sel(tr, dua(b.spbe_nama, b.company_name), "kol-spbe");
			// the plate, then the load under it
			const jumlah = b.qty ? `${frappe.format(b.qty, { fieldtype: "Float" }, { only_value: true })} ${lbl(b.uom)}` : "";
			sel(tr, dua(b.plate, [lbl(b.product), jumlah].filter(Boolean).join(", ")), "tanggal");
			sel(tr, dua(waktu(b.valid_from), b.valid_to ? `s.d. ${waktu(b.valid_to)}` : ""), "tanggal");
			sel(tr, status(lbl(b.status), NADA_STATUS[b.status] || "netral"));
			const aksi = el("span", "aksi");
			for (const a of AKSI.filter((x) => x.tampak(b))) {
				const tombol = el("button", `fio-tombol kecil ${a.kelas}`, a.nama);
				tombol.title = a.nama; // Riwayat and Batalkan show their icon only (fiori_dokumen.bundle.css)
				tombol.onclick = () => a.jalan(b);
				aksi.appendChild(tombol);
			}
			sel(tr, aksi, "kol-aksi");
		}
		hapus.segar();
	}
	const hapus = alatHapus({
		judul: isi.find(".jumlah"),
		pesan: (_, nama) =>
			`${nama.length} dokumen akan dihapus, dan yang belum dipakai juga hilang dari tablet gate setelah datanya diperbarui. Dokumen yang sedang dipakai atau sudah selesai tetap tercatat di tablet.`,
		sesudah: () => muat(false),
	});

	// the list's filters, for the list and its download
	function saringan() {
		const q = (s) => isi.find(s).val() || null;
		return {
			spbe: q(".f-spbe"), jenis: q(".f-type"), status: q(".f-status"), sumber: q(".f-sumber"),
			bentrok: q(".f-cek") === "bentrok" ? 1 : 0, belum: q(".f-cek") === "belum" ? 1 : 0,
			cari: (isi.find(".f-cari").val() || "").trim() || null, urut: q(".f-urut") || "baru",
		};
	}

	function muat(tambah) {
		if (!tambah) mulai = 0;
		const nomor = ++giliran;
		if (!tambah) isi.find(".bungkus").html('<div class="fio-kosong">Memuat…</div>');
		return panggil("bpt.dokumen_spbe.daftar", { ...saringan(), mulai }).then(
			(r) => {
				if (nomor !== giliran) return;
				tampil("");
				bisaEdit = !!r.bisa_edit;
				// the create action sits emphasized in the table toolbar, where the eye already is (Abel 2026-12-20)
				const sim = r.bisa_simulasi || [];
				if (r.bisa_ubah !== bisaBuat || JSON.stringify(sim) !== JSON.stringify(simulasiSpbe)) {
					bisaBuat = r.bisa_ubah;
					simulasiSpbe = sim;
					const alat = isi.find(".dok-alat").empty();
					if (sim.length) $('<button class="fio-tombol simulasi"></button>').text("Simulasi mySAP").on("click", simulasi).appendTo(alat);
					if (bisaBuat) $('<button class="fio-tombol impor"></button>').text("Import Excel").on("click", impor).appendTo(alat);
					if (bisaBuat) $('<button class="fio-tombol utama buat"></button>').text("Buat SPA/LO").on("click", buat).appendTo(alat);
				}
				if (!tambah) hapus.mulai(r.bisa_hapus, "dokumen");
				gambar(r.baris, tambah);
				mulai += r.baris.length;
				isi.find(".jumlah").text(`Dokumen (${mulai}${r.ada_lagi ? "+" : ""})`);
				const lagi = isi.find(".lagi").empty();
				// Fiori's growing list: a "more" bar under the table
				if (r.ada_lagi) $('<button class="fio-tombol transparan">Tampilkan lebih banyak</button>').on("click", () => muat(true)).appendTo(lagi);
			},
			(m) => nomor === giliran && (isi.find(".bungkus").empty(), isi.find(".jumlah").text("Dokumen"), tampil(m))
		);
	}
	isi.find("select").on("change", () => muat(false));
	bpt.unduh.pasang(isi.find(".dok-unduh"), {
		laporan: () => "dokumen",
		saringan,
	});
	// search as the admin types, once it pauses
	let tundaCari;
	isi.find(".f-cari").on("input", () => {
		clearTimeout(tundaCari);
		tundaCari = setTimeout(() => muat(false), 400);
	});

	function batalkan(b) {
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(`Batalkan ${b.type} ${b.number}`),
			fields: [
				{ fieldname: "ringkas", fieldtype: "HTML" },
				{ fieldname: "alasan", fieldtype: "Small Text", label: "Alasan pembatalan", reqd: 1 },
				{ fieldname: "galat", fieldtype: "HTML" },
			],
			primary_action_label: "Batalkan dokumen",
			primary_action: ({ alasan }) =>
				panggil("bpt.dokumen_spbe.batal", { name: b.name, alasan }).then(
					() => (d.hide(), muat(false)),
					(m) => galatDlg(d, m)
				),
		});
		d.$wrapper.addClass("bpt-dok-dialog");
		isiRingkas(d, b);
		d.show();
	}

	// the same rule as the server's `alasan_jelas`: 2 characters once trimmed, not one character repeated
	const alasanJelas = (x) => x.trim().length >= 2 && new Set(x.trim()).size > 1;

	// Ubah, and Lengkapi for an Excel draft (`belum_lengkap`): the draft may also get its type and product
	function ubah(b) {
		const draf = !!b.belum_lengkap;
		const spa = b.type === "SPA";
		let master = { perusahaan: [], kendaraan: [] };
		let awal = { company_id: "", vehicle_id: "" };
		// two PTs may share a name: show the code beside it then
		const labelPt = (p) => (master.perusahaan.filter((x) => x.nama === p.nama).length > 1 ? `${p.nama} (${p.code})` : p.nama);
		const produkUntuk = (j) => (j === "SPA" ? PRODUK.filter(([k]) => k === "LPG_BULK") : j === "LO" ? PRODUK.filter(([k]) => k !== "LPG_BULK") : PRODUK);
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(`${draf ? "Lengkapi" : "Ubah"} ${b.type || "dokumen"} ${b.number}`),
			fields: [
				{ fieldname: "ringkas", fieldtype: "HTML" },
				...(draf
					? [
						{
							fieldname: "catatan", fieldtype: "HTML",
							options: `<div class="fio-galat bpt-dok-kurang">${frappe.utils.escape_html(pesanKurang(b.kurang))}</div>`,
						},
						{ fieldname: "type", fieldtype: "Select", label: "Jenis", options: opsi([["", ""], ["LO", "LO"], ["SPA", "SPA"]]), default: b.type || "", onchange: () => aturProduk() },
						{ fieldname: "product", fieldtype: "Select", label: "Produk", options: opsi([["", ""], ...produkUntuk(b.type)]), default: b.product || "" },
					]
					: []),
				{ fieldname: "company_id", fieldtype: "Select", label: "Perusahaan", onchange: () => isiKendaraan(false) },
				{ fieldname: "vehicle_id", fieldtype: "Select", label: spa ? "Kendaraan" : "Kendaraan (boleh kosong)" },
				{ fieldname: "qty", fieldtype: "Float", label: `Jumlah (${b.uom ? `${lbl(b.uom)}, ` : ""}boleh kosong)`, default: b.qty || null },
				{ fieldname: "valid_from", fieldtype: "Datetime", label: "Berlaku mulai", default: b.valid_from },
				{ fieldname: "valid_to", fieldtype: "Datetime", label: "Berlaku sampai", default: b.valid_to },
				{
					fieldname: "alasan", fieldtype: "Small Text", label: "Alasan perubahan (minimal 2 karakter)", reqd: 1,
					default: draf ? "Melengkapi data import Excel" : undefined,
				},
				{ fieldname: "galat", fieldtype: "HTML" },
			],
			primary_action_label: draf ? "Simpan dan lengkapi" : "Simpan perubahan",
			primary_action: (v) => {
				if (!alasanJelas(v.alasan || "")) return galatDlg(d, "Alasan harus minimal 2 karakter dan bukan satu huruf yang diulang.");
				const args = { name: b.name, alasan: v.alasan };
				if (draf && v.type && v.type !== (b.type || "")) args.type = v.type;
				if (draf && v.product && v.product !== (b.product || "")) args.product = v.product;
				if (Number(v.qty || 0) !== Number(b.qty || 0)) args.qty = v.qty || 0; // empty = no quantity
				if ((v.valid_from || "") !== (b.valid_from || "")) args.valid_from = v.valid_from;
				if ((v.valid_to || "") !== (b.valid_to || "")) args.valid_to = v.valid_to;
				if (v.company_id && v.company_id !== awal.company_id) args.company_id = v.company_id;
				if ((v.vehicle_id || "") !== (awal.vehicle_id || "")) args.vehicle_id = v.vehicle_id || "";
				return panggil("bpt.dokumen_spbe.ubah", args).then(
					() => (d.hide(), muat(false)),
					(m) => galatDlg(d, m)
				);
			},
		});
		d.$wrapper.addClass("bpt-dok-dialog");
		isiRingkas(d, b);
		// a draft's product list follows the type picked (an SPA is always LPG curah)
		function aturProduk() {
			const daftar = produkUntuk(d.get_value("type"));
			const kini = d.get_value("product");
			d.set_df_property("product", "options", opsi([["", ""], ...daftar]));
			d.set_value("product", daftar.some(([k]) => k === kini) ? kini : daftar.length === 1 ? daftar[0][0] : "");
		}
		// the vehicles of the picked company; the current one stays picked when it belongs to it
		function isiKendaraan(awalan) {
			const pt = d.get_value("company_id");
			const kend = master.kendaraan.filter((k) => k.company_id === pt);
			d.set_df_property("vehicle_id", "options", opsi([["", ""], ...kend.map((k) => [k.name, k.plate_display])]));
			d.set_value("vehicle_id", kend.some((k) => k.name === awal.vehicle_id) ? awal.vehicle_id : "");
		}
		d.show();
		Promise.all([panggil("bpt.dokumen_spbe.detail", { name: b.name }), panggil("bpt.dokumen_spbe.pilihan", { spbe: b.spbe })]).then(
			([det, pil]) => {
				master = pil;
				awal = det;
				// a draft may have no company yet: a blank first, so nothing is picked for the admin
				const pt = pil.perusahaan.map((p) => [p.name, labelPt(p)]);
				d.set_df_property("company_id", "options", opsi(det.company_id ? pt : [["", ""], ...pt]));
				d.set_value("company_id", det.company_id || "");
				isiKendaraan(true);
			},
			(m) => galatDlg(d, m)
		);
	}

	function riwayat(b) {
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(`Riwayat ${b.type} ${b.number}`),
			fields: [{ fieldname: "ringkas", fieldtype: "HTML" }, { fieldname: "isi", fieldtype: "HTML" }],
		});
		d.$wrapper.addClass("bpt-dok-dialog");
		isiRingkas(d, b);
		const tempat = d.get_field("isi").$wrapper.empty().addClass("bpt-dok-riwayat");
		const baris = (m) => $('<div class="fio-kosong"></div>').text(m).appendTo(tempat);
		d.show();
		baris("Memuat…");
		panggil("bpt.dokumen_spbe.riwayat", { name: b.name }).then(
			(r) => {
				tempat.empty();
				if (!r.length) return baris("Belum pernah diubah.");
				// one white section per change, newest first as the server sends them
				for (const x of r) {
					const kotak = el("div", "entri");
					const kepala = el("div", "kepala");
					kepala.appendChild(el("span", "kapan", waktu(x.waktu)));
					kepala.appendChild(x.asal === "Gate" ? status("Diubah di gate", "kritis", true) : status("di BPT Auto", "info", true));
					kotak.appendChild(kepala);
					for (const [l, v] of [["Oleh", x.oleh || "-"], ["Alasan", x.alasan || "-"]]) {
						const p = el("div", "pasang");
						p.appendChild(el("div", "label", `${l}:`));
						p.appendChild(el("div", "nilai", v));
						kotak.appendChild(p);
					}
					if ((x.perubahan || []).length) {
						const p = el("div", "pasang");
						p.appendChild(el("div", "label", "Perubahan:"));
						const daftar = el("div", "nilai");
						// one text node per change: the browser test reads "Jumlah: 120 → 150" whole
						for (const u of x.perubahan) daftar.appendChild(el("div", "ubahan", `${u.field}: ${u.lama} → ${u.baru}`));
						p.appendChild(daftar);
						kotak.appendChild(p);
					}
					tempat[0].appendChild(kotak);
				}
			},
			(m) => (tempat.empty(), baris(m))
		);
	}

	function buat() {
		const spbe = Object.entries(namaSpbe), satu = spbe.length === 1 ? spbe[0] : null; // one SPBE: picked, not asked
		let master = { perusahaan: [], kendaraan: [] };
		const f = (fieldname, fieldtype, label, extra = {}) => ({ fieldname, fieldtype, label, ...extra });
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(satu ? `Buat dokumen SPA/LO: ${satu[1]}` : "Buat dokumen SPA/LO"),
			fields: [
				f("spbe", "Select", "SPBE", { reqd: 1, options: opsi(spbe), default: satu?.[0], hidden: satu ? 1 : 0, onchange: () => pilihSpbe() }),
				f("type", "Select", "Jenis", { reqd: 1, options: opsi([["LO", "LO"], ["SPA", "SPA"]]), default: "LO", onchange: () => atur() }),
				f("number", "Data", "Nomor dokumen", { reqd: 1 }),
				// both wait for the SPBE: their options are that SPBE's companies and vehicles
				f("company_id", "Select", "Perusahaan", { reqd: 1, read_only: 1, description: "Pilih SPBE dulu.", onchange: () => atur() }),
				f("vehicle_id", "Select", "Kendaraan", { read_only: 1, description: "Pilih SPBE dulu." }),
				f("product", "Select", "Produk", { reqd: 1, options: opsi(PRODUK.filter(([k]) => k !== "LPG_BULK")) }),
				f("qty", "Float", "Jumlah (boleh kosong)"),
				f("valid_from", "Datetime", "Berlaku mulai", { reqd: 1, default: frappe.datetime.now_datetime() }),
				f("valid_to", "Datetime", "Berlaku sampai", { reqd: 1, default: `${frappe.datetime.add_days(frappe.datetime.get_today(), 3)} 23:59:00` }),
				f("galat", "HTML"),
			],
			primary_action_label: "Buat dokumen",
			primary_action: (v) => {
				const x = { ...v };
				delete x.galat;
				return panggil("bpt.dokumen_spbe.buat", x).then(
					() => (d.hide(), muat(false)),
					(m) => galatDlg(d, m)
				);
			},
		});
		d.$wrapper.addClass("bpt-dok-dialog");
		// SPA: curah in kg and a vehicle; LO: tabung, any product but curah
		function atur() {
			const spa = d.get_value("type") === "SPA";
			const produk = spa ? PRODUK.filter(([k]) => k === "LPG_BULK") : PRODUK.filter(([k]) => k !== "LPG_BULK");
			d.set_df_property("product", "options", opsi(produk));
			d.set_value("product", produk[0][0]);
			d.set_df_property("vehicle_id", "reqd", spa ? 1 : 0);
			const pt = d.get_value("company_id");
			const kend = master.kendaraan.filter((k) => k.company_id === pt);
			d.set_df_property("vehicle_id", "options", opsi([["", ""], ...kend.map((k) => [k.name, k.plate_display])]));
		}
		function kunciPilihan(kunci) {
			for (const fn of ["company_id", "vehicle_id"]) {
				d.set_df_property(fn, "read_only", kunci ? 1 : 0);
				d.set_df_property(fn, "description", kunci ? "Pilih SPBE dulu." : "");
			}
		}
		function pilihSpbe() {
			const s = d.get_value("spbe");
			master = { perusahaan: [], kendaraan: [] };
			d.set_df_property("company_id", "options", []);
			d.set_value("company_id", "");
			kunciPilihan(true);
			atur();
			if (!s) return;
			panggil("bpt.dokumen_spbe.pilihan", { spbe: s }).then(
				(r) => {
					if (d.get_value("spbe") !== s) return; // another SPBE was picked meanwhile
					master = r;
					d.set_df_property("company_id", "options", opsi(r.perusahaan.map((p) => [p.name, p.nama])));
					d.set_value("company_id", r.perusahaan.length ? r.perusahaan[0].name : "");
					kunciPilihan(false);
					atur();
				},
				(m) => galatDlg(d, m)
			);
		}
		d.show();
		atur();
		if (satu) pilihSpbe();
	}

	// Import Excel (Abel 2026-12-22): an xlsx or csv from mySAP. Every row is taken; one the gate cannot use yet comes in
	// as a "Belum lengkap" draft for Lengkapi, never refused. The server reads the file, proposes the column mapping and
	// each row's state (`impor_pratinjau`), then stores the rows (`impor`); this only draws.
	function impor() {
		const spbe = Object.entries(namaSpbe);
		let berkas = null; // {isi: base64, nama}
		let peta = null; // the admin's mapping, null = the server's proposal
		let giliranPratinjau = 0;
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(spbe.length === 1 ? `Import Excel SPA/LO: ${spbe[0][1]}` : "Import Excel SPA/LO"),
			size: "extra-large",
			fields: [
				{
					fieldname: "spbe", fieldtype: "Select", label: "SPBE", reqd: 1, options: opsi(spbe),
					default: spbe.length === 1 ? spbe[0][0] : undefined, hidden: spbe.length === 1 ? 1 : 0,
					onchange: () => berkas && pratinjau(),
				},
				{
					fieldname: "petunjuk", fieldtype: "HTML",
					options: '<div class="text-muted small">Pilih berkas .xlsx atau .csv (maksimal 2 MB, 1.000 baris). Belum punya berkasnya? Isi template ini. Baris yang datanya kurang tetap masuk sebagai <b>Belum lengkap</b> dan bisa dilengkapi nanti.</div>' +
						`<a class="fio-tombol kecil template" href="${frappe.utils.escape_html(TEMPLATE)}" download="Template-Import-SPA-LO.xlsx">Unduh template</a>`,
				},
				{ fieldname: "unggah", fieldtype: "HTML" },
				{ fieldname: "peta", fieldtype: "HTML" },
				{ fieldname: "hasil", fieldtype: "HTML" },
				{ fieldname: "galat", fieldtype: "HTML" },
			],
			primary_action_label: "Import",
			primary_action: () => simpan(),
		});
		d.$wrapper.addClass("bpt-dok-dialog bpt-dok-impor");
		const tombol = () => d.get_primary_btn();
		tombol().prop("disabled", true);
		const masukan = $('<input type="file" class="form-control" accept=".xlsx,.csv,text/csv">');
		d.get_field("unggah").$wrapper.empty().append(masukan);
		masukan.on("change", () => {
			const f = masukan[0].files[0];
			galatDlg(d, "");
			berkas = null;
			peta = null;
			d.get_field("peta").$wrapper.empty();
			d.get_field("hasil").$wrapper.empty();
			tombol().prop("disabled", true);
			if (!f) return;
			if (f.size > IMPOR_MAKS) return galatDlg(d, "Berkas terlalu besar. Maksimal 2 MB.");
			const r = new FileReader();
			r.onload = () => {
				berkas = { isi: String(r.result).split(",").pop(), nama: f.name };
				pratinjau();
			};
			r.onerror = () => galatDlg(d, "Berkas tidak bisa dibaca.");
			r.readAsDataURL(f);
		});

		const tabel = (kepala) => {
			const t = el("table", "fio-tabel");
			const tr = t.createTHead().insertRow();
			for (const k of kepala) tr.appendChild(el("th", "", k));
			t.createTBody();
			return t;
		};
		const ringkasJumlah = (pasang) => {
			const g = el("div", "bpt-dok-jumlah");
			for (const [teks, nada, n] of pasang) g.appendChild(status(`${teks}: ${n}`, nada, true));
			return g;
		};
		// the server's rows, labels only
		function barisTabel(baris) {
			const bungkus = el("div", "fio-gulir");
			const t = tabel(["Baris", "Nomor", "Jenis", "Perusahaan", "Plat", "Produk", "Jumlah", "Berlaku", "Status", "Keterangan"]);
			for (const x of baris) {
				const tr = t.tBodies[0].insertRow();
				const [teks, nada] = IMPOR_STATUS[x.status] || [x.status, "netral"];
				const ket = [...(x.status === "belum_lengkap" ? [pesanKurang(x.kurang)] : []), ...(x.catatan || [])];
				const nilai = [
					x.no, x.number, x.type, x.company_name, x.plate, x.product, x.qty ? String(x.qty) : "",
					[waktu(x.valid_from), x.valid_to ? `s.d. ${waktu(x.valid_to)}` : ""].filter(Boolean).join(" "),
				];
				for (const v of nilai) tr.insertCell().textContent = v === null || v === undefined || v === "" ? "–" : v;
				tr.insertCell().appendChild(status(teks, nada));
				const k = tr.insertCell();
				for (const c of ket) k.appendChild(el("div", "fio-kecil", c));
			}
			bungkus.appendChild(t);
			return bungkus;
		}
		// one dropdown per field: which column of the file it reads ("Tidak dipakai" for none)
		function gambarPeta(r) {
			const tempat = d.get_field("peta").$wrapper.empty();
			const g = el("div", "bpt-dok-peta");
			g.appendChild(el("div", "label", "Pilih kolom Excel untuk tiap data:"));
			for (const { field, label } of r.field) {
				const l = el("label", "", `${label}${field === "number" ? " (wajib)" : ""}`);
				const s = document.createElement("select");
				s.className = "form-control input-sm";
				s.dataset.field = field;
				s.appendChild(new Option("Tidak dipakai", ""));
				r.kolom.forEach((k, i) => s.appendChild(new Option(k || `Kolom ${i + 1}`, String(i))));
				s.value = r.peta[field] === null || r.peta[field] === undefined ? "" : String(r.peta[field]);
				s.onchange = () => {
					peta = {};
					for (const x of g.querySelectorAll("select")) peta[x.dataset.field] = x.value === "" ? null : Number(x.value);
					pratinjau();
				};
				l.appendChild(s);
				g.appendChild(l);
			}
			tempat[0].appendChild(g);
		}
		function pratinjau() {
			const s = d.get_value("spbe");
			if (!berkas) return;
			if (!s) return galatDlg(d, "Pilih SPBE dulu.");
			const nomor = ++giliranPratinjau;
			galatDlg(d, "");
			tombol().prop("disabled", true);
			d.get_field("hasil").$wrapper.empty().append($('<div class="fio-kosong"></div>').text("Membaca berkas…"));
			const args = { spbe: s, berkas: berkas.isi, nama: berkas.nama };
			if (peta) args.peta = JSON.stringify(peta);
			panggil("bpt.dokumen_spbe.impor_pratinjau", args).then(
				(r) => {
					if (nomor !== giliranPratinjau) return;
					gambarPeta(r);
					const tempat = d.get_field("hasil").$wrapper.empty();
					if (!r.ada_nomor) return tempat.append($('<div class="fio-galat"></div>').text("Pilih kolom Nomor dulu."));
					const j = r.jumlah;
					tempat[0].appendChild(ringkasJumlah([
						["Siap", "positif", j.siap], ["Belum lengkap", "kritis", j.belum_lengkap], ["Sudah ada", "netral", j.sudah_ada], ["Gagal", "negatif", j.gagal],
					]));
					tempat[0].appendChild(barisTabel(r.baris));
					tombol().prop("disabled", !(j.siap + j.belum_lengkap));
				},
				(m) => nomor === giliranPratinjau && (d.get_field("hasil").$wrapper.empty(), galatDlg(d, m))
			);
		}
		function simpan() {
			if (!berkas || tombol().prop("disabled")) return;
			tombol().prop("disabled", true);
			const args = { spbe: d.get_value("spbe"), berkas: berkas.isi, nama: berkas.nama };
			if (peta) args.peta = JSON.stringify(peta);
			panggil("bpt.dokumen_spbe.impor", args).then(
				(r) => {
					muat(false);
					d.get_field("peta").$wrapper.empty();
					const tempat = d.get_field("hasil").$wrapper.empty();
					tempat[0].appendChild(el("div", "fio-utama", "Import selesai."));
					tempat[0].appendChild(ringkasJumlah([
						["Dibuat", "positif", r.dibuat], ["Belum lengkap", "kritis", r.belum_lengkap], ["Dilewati (sudah ada)", "netral", r.sudah_ada], ["Gagal", "negatif", r.gagal],
					]));
					if (r.belum_lengkap) tempat[0].appendChild(el("div", "fio-kecil", "Dokumen Belum lengkap belum dikirim ke gate. Buka dengan tombol Lengkapi di daftar."));
					if (r.baris.length) tempat[0].appendChild(barisTabel(r.baris));
					masukan.val("");
					berkas = null;
					d.set_primary_action("Tutup", () => d.hide());
					tombol().prop("disabled", false);
				},
				(m) => (galatDlg(d, m), tombol().prop("disabled", false))
			);
		}
		d.show();
	}

	// Simulasi mySAP (Abel 2026-12-21): SPA/LO as if Pertamina's mySAP sent them; the server picks company, truck and
	// number from Master SPBE and only for the SPBEs it offers (`bisa_simulasi`)
	function simulasi() {
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(simulasiSpbe.length === 1 ? `Simulasi mySAP: ${simulasiSpbe[0].nama}` : "Simulasi mySAP"),
			fields: [
				{ fieldname: "spbe", fieldtype: "Select", label: "SPBE", reqd: 1, options: opsi(simulasiSpbe.map((s) => [s.name, s.nama])), default: simulasiSpbe[0]?.name, hidden: simulasiSpbe.length === 1 ? 1 : 0 },
				{ fieldname: "spa", fieldtype: "Int", label: "Jumlah SPA (LPG curah, 0-10)", default: 0 },
				{ fieldname: "lo", fieldtype: "Int", label: "Jumlah LO (tabung, 0-10)", default: 1 },
				{
					fieldname: "catatan", fieldtype: "HTML",
					options: '<div class="text-muted small">Perusahaan, kendaraan dan nomor diambil acak dari Data SPBE. Dokumen ini berlaku di gate seperti dokumen asli, selama 3 hari.</div>',
				},
				{ fieldname: "galat", fieldtype: "HTML" },
			],
			primary_action_label: "Kirim dari mySAP",
			primary_action: (v) =>
				panggil("bpt.dokumen_spbe.simulasi", { spbe: v.spbe, jumlah: JSON.stringify({ SPA: v.spa || 0, LO: v.lo || 0 }) }).then(
					(r) => (d.hide(), frappe.show_alert({ message: `${r.dibuat} dokumen dibuat (Simulasi mySAP).`, indicator: "green" }), muat(false)),
					(m) => galatDlg(d, m)
				),
		});
		d.$wrapper.addClass("bpt-dok-dialog");
		d.show();
	}

	muat(false);
	return { muat };
};
