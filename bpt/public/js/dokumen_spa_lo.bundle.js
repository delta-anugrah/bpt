// Dokumen SPA/LO: the SPA and LO of the SPBE gate, issued and cancelled in the cloud (bpt/dokumen_spbe.py). The server
// scopes and judges everything; this only draws. Every value goes in with textContent (company names keep `&` and
// quotes), and every code is shown by its label from LABEL (the same words as setup.TERJEMAHAN). Calls are silent: an
// error is one inline line, never a dialog (a kept screen). Row actions live in AKSI, so Ubah and Riwayat (Task 2b) are
// one entry each.
frappe.provide("bpt.dokumen");

const CSS = `
.bpt-dokumen{padding:0 15px 24px}
.bpt-dokumen .atas{display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap;margin:4px 0 14px;padding:12px 14px;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-dokumen .atas label{display:flex;flex-direction:column;font-size:var(--text-xs);color:var(--text-muted);gap:4px;margin:0;font-weight:500}
.bpt-dokumen .atas select{min-width:150px;max-width:220px}
.bpt-dokumen .atas .centang{flex-direction:row;align-items:center;gap:6px;font-size:var(--text-sm);padding-bottom:6px}
.bpt-dokumen .atas .jumlah{margin-left:auto;font-size:var(--text-sm);color:var(--text-muted);padding-bottom:6px}
.bpt-dokumen .galat{color:var(--red-600)}
.bpt-dokumen .bungkus{overflow-x:auto;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-dokumen table{width:100%;margin:0;border-collapse:separate;border-spacing:0}
.bpt-dokumen th{position:sticky;top:0;background:var(--subtle-fg);color:var(--text-muted);font-weight:500;font-size:var(--text-xs);text-transform:uppercase;letter-spacing:.03em;white-space:nowrap}
.bpt-dokumen td,.bpt-dokumen th{padding:10px 14px;border-top:1px solid var(--border-color);font-size:var(--text-sm);vertical-align:middle}
.bpt-dokumen tr:first-child th{border-top:0}
.bpt-dokumen tbody tr:hover td{background:var(--subtle-accent)}
.bpt-dokumen .judul{display:flex;align-items:center;gap:8px}
.bpt-dokumen .nomor{font-weight:600;color:var(--text-color);overflow-wrap:anywhere}
.bpt-dokumen td:first-child{min-width:240px}
.bpt-dokumen td:last-child{width:1%}
.bpt-dokumen .ket{margin-top:4px;color:var(--text-muted);font-size:var(--text-xs);max-width:320px}
.bpt-dokumen .spbe{min-width:170px}
.bpt-dokumen td:last-child,.bpt-dokumen th:last-child{position:sticky;right:0;background:var(--card-bg);box-shadow:-1px 0 0 var(--border-color)}
.bpt-dokumen th:last-child{background:var(--subtle-fg)}
.bpt-dokumen .bawah{display:block;color:var(--text-muted);font-size:var(--text-xs);margin-top:2px}
.bpt-dokumen .tanggal{white-space:nowrap}
.bpt-dokumen .kosong{color:var(--text-muted);padding:32px;text-align:center}
.bpt-dokumen .pil,.bpt-dok-riwayat .pil{display:inline-block;padding:1px 8px;border-radius:10px;background:var(--bg-red);color:var(--red-600);margin-right:6px;white-space:nowrap}
.bpt-dokumen .pil.oranye{background:var(--bg-orange);color:var(--orange-600)}
.bpt-dokumen td a{color:var(--primary);text-decoration:underline;text-underline-offset:2px}
.bpt-dokumen .aksi{display:flex;gap:6px;justify-content:flex-end;white-space:nowrap}
.bpt-dokumen .aksi button{border:1px solid transparent;border-radius:var(--border-radius);padding:3px 10px;font-size:var(--text-xs);font-weight:500;line-height:1.5}
.bpt-dokumen .aksi .ubah{background:var(--bg-blue);color:var(--blue-700)}
.bpt-dokumen .aksi .ubah:hover{border-color:var(--blue-300)}
.bpt-dokumen .aksi .riwayat{background:var(--control-bg);color:var(--text-color)}
.bpt-dokumen .aksi .riwayat:hover{border-color:var(--gray-400)}
.bpt-dokumen .aksi .batal{background:var(--bg-red);color:var(--red-600)}
.bpt-dokumen .aksi .batal:hover{border-color:var(--red-300)}`;
const LABEL = {
	SPA: "SPA", LO: "LO",
	OPEN: "Terbuka", IN_USE: "Sedang dipakai", CONSUMED: "Selesai", CANCELLED: "Batal",
	LPG_BULK: "LPG curah", LPG_3KG: "LPG 3 kg", LPG_5_5KG: "LPG 5,5 kg", LPG_12KG: "LPG 12 kg", LPG_50KG: "LPG 50 kg",
	KG: "kg", CYL: "tabung",
};
const lbl = (k) => LABEL[k] || k || "";
// open blue, in use orange, done green, cancelled gray (bpt.warna's meanings)
const WARNA_STATUS = { OPEN: "blue", IN_USE: "orange", CONSUMED: "green", CANCELLED: "gray" };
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

bpt.dokumen.pasang = function (page, wrapper) {
	if (!document.getElementById("bpt-dokumen-css")) $(`<style id="bpt-dokumen-css">${CSS}</style>`).appendTo(document.head);
	let bisaBuat = false; // the server's word (`bisa_ubah` in daftar: the switch on, not the read-only copy)
	let bisaEdit = false; // `bisa_edit`: the edit switch on, not the read-only copy
	const isi = $(`<div class="bpt-dokumen">
		<div class="atas">
			<label>SPBE<select class="form-control input-sm f-spbe"></select></label>
			<label>Jenis<select class="form-control input-sm f-type"></select></label>
			<label>Status<select class="form-control input-sm f-status"></select></label>
			<label>Sumber<select class="form-control input-sm f-sumber"></select></label>
			<label class="centang"><input type="checkbox" class="f-bentrok"> Hanya bentrok</label>
			<span class="galat"></span>
			<span class="jumlah"></span>
		</div>
		<div class="bungkus"></div>
		<div class="lagi" style="margin-top:10px"></div></div>`).appendTo(page.main);
	const galat = isi.find(".galat");
	const tampil = (m) => galat.text(m || "");
	const isiPilih = (sel, daftar) => {
		const s = isi.find(sel).empty();
		s.append($("<option>").val("").text("Semua"));
		for (const [v, t] of daftar) s.append($("<option>").val(v).text(t));
	};
	isiPilih(".f-type", [["SPA", LABEL.SPA], ["LO", LABEL.LO]]);
	isiPilih(".f-status", ["OPEN", "IN_USE", "CONSUMED", "CANCELLED"].map((k) => [k, LABEL[k]]));
	isiPilih(".f-sumber", [["Cloud", "Cloud"], ["Manual gate", "Manual gate"]]);
	let namaSpbe = {};
	frappe.call({
		method: "frappe.client.get_list", silent: true,
		args: { doctype: "SPBE", fields: ["name", "nama_spbe"], limit_page_length: 0, order_by: "nama_spbe asc" },
		callback: (r) => {
			const l = r.message || [];
			namaSpbe = Object.fromEntries(l.map((s) => [s.name, s.nama_spbe]));
			isiPilih(".f-spbe", l.map((s) => [s.name, s.nama_spbe]));
		},
		error: () => tampil("Daftar SPBE belum bisa dimuat."),
	});

	// row actions: label, colour class (blue edits, gray reads, red cancels), who sees it for a row, what it does
	const AKSI = [
		{ nama: "Ubah", kelas: "ubah", tampak: (b) => bisaEdit && b.status === "OPEN", jalan: (b) => ubah(b) },
		{ nama: "Riwayat", kelas: "riwayat", tampak: () => true, jalan: (b) => riwayat(b) },
		{
			nama: "Batalkan",
			kelas: "batal",
			tampak: (b) => bisaBuat && b.sumber === "Cloud" && b.status === "OPEN",
			jalan: (b) => batalkan(b),
		},
	];

	let mulai = 0;
	let giliran = 0;
	const kolom = ["Dokumen", "SPBE / Perusahaan", "Plat", "Muatan", "Berlaku", "Status", "Sumber", ""];

	function sel(tr, v, kelas) {
		const td = tr.insertCell();
		if (v instanceof Node) td.appendChild(v);
		else td.textContent = v === null || v === undefined || v === "" ? "–" : v;
		if (kelas) td.className = kelas;
		return td;
	}
	// a main line and a muted line under it, both through textContent
	function dua(atas, bawah, kelasAtas) {
		const f = document.createDocumentFragment();
		const a = document.createElement("span");
		a.textContent = atas || "–";
		if (kelasAtas) a.className = kelasAtas;
		f.appendChild(a);
		if (bawah) {
			const b = document.createElement("span");
			b.className = "bawah";
			b.textContent = bawah;
			f.appendChild(b);
		}
		const s = document.createElement("span");
		s.appendChild(f);
		return s;
	}
	function gambar(baris, tambah) {
		const tempat = isi.find(".bungkus");
		if (!tambah) tempat.empty();
		let t = tempat.find("table")[0];
		if (!t) {
			if (!baris.length) return tempat.append($('<div class="kosong"></div>').text("Belum ada dokumen."));
			t = document.createElement("table");
			const kepala = t.insertRow();
			for (const k of kolom) {
				const th = document.createElement("th");
				th.textContent = k;
				kepala.appendChild(th);
			}
			tempat.append(t);
		}
		for (const b of baris) {
			const tr = t.insertRow();
			// the document cell: type and number, then its notes (clash, gate edit, reason) under them
			const dok = document.createElement("div");
			const atas = document.createElement("div");
			atas.className = "judul";
			atas.appendChild(bpt.warna.elemen(lbl(b.type), b.type === "SPA" ? "cyan" : "purple"));
			const no = document.createElement("span");
			no.className = "nomor";
			no.textContent = b.number || "–";
			atas.appendChild(no);
			dok.appendChild(atas);
			const ket = document.createElement("div");
			ket.className = "ket";
			if (b.bentrok_dengan) {
				const pil = document.createElement("span");
				pil.className = "pil";
				pil.textContent = "Bentrok";
				ket.appendChild(pil);
				const a = document.createElement("a");
				a.href = `/desk/dokumen-spbe/${encodeURIComponent(b.bentrok_dengan)}`;
				a.textContent = "Lihat dokumen lain";
				ket.appendChild(a);
			}
			if (b.diubah_di_gate) {
				const pil = document.createElement("span");
				pil.className = "pil oranye";
				pil.textContent = "Diubah di gate";
				ket.appendChild(pil);
			}
			const teks = b.alasan_batal || b.alasan;
			if (teks) ket.appendChild(document.createTextNode(teks));
			if (ket.childNodes.length) dok.appendChild(ket);
			sel(tr, dok);
			sel(tr, dua(b.spbe_nama, b.company_name), "spbe");
			sel(tr, b.plate, "tanggal");
			// product, then its quantity under it ("–" when none)
			sel(tr, dua(lbl(b.product), b.qty ? `${frappe.format(b.qty, { fieldtype: "Float" }, { only_value: true })} ${lbl(b.uom)}` : "–"), "tanggal");
			sel(tr, dua(waktu(b.valid_from), b.valid_to ? `s.d. ${waktu(b.valid_to)}` : ""), "tanggal");
			sel(tr, bpt.warna.elemen(lbl(b.status), WARNA_STATUS[b.status]));
			sel(tr, dua(b.sumber, b.dibuat_oleh));
			const aksi = document.createElement("span");
			aksi.className = "aksi";
			for (const a of AKSI.filter((x) => x.tampak(b))) {
				const tombol = document.createElement("button");
				tombol.className = a.kelas;
				tombol.textContent = a.nama;
				tombol.onclick = () => a.jalan(b);
				aksi.appendChild(tombol);
			}
			sel(tr, aksi);
		}
	}

	function muat(tambah) {
		if (!tambah) mulai = 0;
		const nomor = ++giliran;
		const q = (s) => isi.find(s).val() || null;
		if (!tambah) isi.find(".bungkus").html('<div class="bpt-memuat">Memuat…</div>');
		panggil("bpt.dokumen_spbe.daftar", {
			spbe: q(".f-spbe"), jenis: q(".f-type"), status: q(".f-status"), sumber: q(".f-sumber"),
			bentrok: isi.find(".f-bentrok").prop("checked") ? 1 : 0, mulai,
		}).then(
			(r) => {
				if (nomor !== giliran) return;
				tampil("");
				bisaEdit = !!r.bisa_edit;
				if (r.bisa_ubah !== bisaBuat) {
					bisaBuat = r.bisa_ubah;
					if (bisaBuat) page.set_primary_action("Buat", buat, "add");
					else page.clear_primary_action();
				}
				gambar(r.baris, tambah);
				mulai += r.baris.length;
				isi.find(".jumlah").text(mulai ? `${mulai}${r.ada_lagi ? "+" : ""} dokumen` : "");
				const lagi = isi.find(".lagi").empty();
				if (r.ada_lagi) $('<button class="btn btn-sm btn-default">Tampilkan lebih banyak</button>').on("click", () => muat(true)).appendTo(lagi);
			},
			(m) => nomor === giliran && (isi.find(".bungkus").empty(), tampil(m))
		);
	}
	isi.find("select, .f-bentrok").on("change", () => muat(false));

	function batalkan(b) {
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(`Batalkan ${b.type} ${b.number}`),
			fields: [
				{ fieldname: "alasan", fieldtype: "Small Text", label: "Alasan pembatalan", reqd: 1 },
				{ fieldname: "galat", fieldtype: "HTML" },
			],
			primary_action_label: "Batalkan dokumen",
			primary_action: ({ alasan }) =>
				panggil("bpt.dokumen_spbe.batal", { name: b.name, alasan }).then(
					() => (d.hide(), muat(false)),
					(m) => d.get_field("galat").$wrapper.empty().append($('<div class="galat"></div>').text(m))
				),
		});
		d.show();
	}

	// the same rule as the server's `alasan_jelas`: 10 characters once trimmed, not one character repeated
	const alasanJelas = (x) => x.trim().length >= 10 && new Set(x.trim()).size > 1;

	function ubah(b) {
		const galatDlg = (d, m) => d.get_field("galat").$wrapper.empty().append($('<div class="galat"></div>').text(m));
		const spa = b.type === "SPA";
		let master = { perusahaan: [], kendaraan: [] };
		let awal = { company_id: "", vehicle_id: "" };
		// two PTs may share a name: show the code beside it then
		const labelPt = (p) => (master.perusahaan.filter((x) => x.nama === p.nama).length > 1 ? `${p.nama} (${p.code})` : p.nama);
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(`Ubah ${b.type} ${b.number}`),
			fields: [
				{ fieldname: "company_id", fieldtype: "Select", label: "Perusahaan", onchange: () => isiKendaraan(false) },
				{ fieldname: "vehicle_id", fieldtype: "Select", label: spa ? "Kendaraan" : "Kendaraan (boleh kosong)" },
				{ fieldname: "qty", fieldtype: "Float", label: `Jumlah (${lbl(b.uom)}, boleh kosong)`, default: b.qty || null },
				{ fieldname: "valid_from", fieldtype: "Datetime", label: "Berlaku mulai", default: b.valid_from },
				{ fieldname: "valid_to", fieldtype: "Datetime", label: "Berlaku sampai", default: b.valid_to },
				{ fieldname: "alasan", fieldtype: "Small Text", label: "Alasan perubahan (minimal 10 karakter)", reqd: 1 },
				{ fieldname: "galat", fieldtype: "HTML" },
			],
			primary_action_label: "Simpan perubahan",
			primary_action: (v) => {
				if (!alasanJelas(v.alasan || "")) return galatDlg(d, "Alasan harus minimal 10 karakter dan bukan satu huruf yang diulang.");
				const args = { name: b.name, alasan: v.alasan };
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
				d.set_df_property("company_id", "options", opsi(pil.perusahaan.map((p) => [p.name, labelPt(p)])));
				d.set_value("company_id", det.company_id || "");
				isiKendaraan(true);
			},
			(m) => galatDlg(d, m)
		);
	}

	function riwayat(b) {
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(`Riwayat ${b.type} ${b.number}`),
			fields: [{ fieldname: "isi", fieldtype: "HTML" }],
		});
		const tempat = d.get_field("isi").$wrapper.empty().addClass("bpt-dok-riwayat");
		const baris = (m) => $('<div class="kosong"></div>').text(m).appendTo(tempat);
		d.show();
		baris("Memuat…");
		panggil("bpt.dokumen_spbe.riwayat", { name: b.name }).then(
			(r) => {
				tempat.empty();
				if (!r.length) return baris("Belum pernah diubah.");
				for (const x of r) {
					const kotak = document.createElement("div");
					kotak.style.cssText = "padding:8px 0;border-top:1px solid var(--border-color)";
					const kepala = document.createElement("div");
					kepala.textContent = `${waktu(x.waktu)} · ${x.oleh || "-"} · `;
					kepala.style.fontWeight = "500";
					if (x.asal === "Gate") {
						const pil = document.createElement("span");
						pil.className = "pil";
						pil.textContent = "Diubah di gate";
						kepala.appendChild(pil);
					} else kepala.appendChild(document.createTextNode("di cloud"));
					kotak.appendChild(kepala);
					const alasan = document.createElement("div");
					alasan.textContent = `Alasan: ${x.alasan || "-"}`;
					kotak.appendChild(alasan);
					for (const p of x.perubahan || []) {
						const t = document.createElement("div");
						t.textContent = `${p.field}: ${p.lama} → ${p.baru}`;
						kotak.appendChild(t);
					}
					tempat[0].appendChild(kotak);
				}
			},
			(m) => (tempat.empty(), baris(m))
		);
	}

	function buat() {
		let master = { perusahaan: [], kendaraan: [] };
		const f = (fieldname, fieldtype, label, extra = {}) => ({ fieldname, fieldtype, label, ...extra });
		const d = new frappe.ui.Dialog({
			title: "Buat dokumen SPA/LO",
			fields: [
				f("spbe", "Select", "SPBE", { reqd: 1, options: opsi(Object.entries(namaSpbe)), onchange: () => pilihSpbe() }),
				f("type", "Select", "Jenis", { reqd: 1, options: opsi([["LO", "LO"], ["SPA", "SPA"]]), default: "LO", onchange: () => atur() }),
				f("number", "Data", "Nomor dokumen", { reqd: 1 }),
				// both wait for the SPBE: their options are that SPBE's companies and vehicles
				f("company_id", "Select", "Perusahaan", { reqd: 1, read_only: 1, description: "Pilih SPBE dulu.", onchange: () => atur() }),
				f("vehicle_id", "Select", "Kendaraan", { read_only: 1, description: "Pilih SPBE dulu." }),
				f("product", "Select", "Produk", { reqd: 1, options: opsi(PRODUK.filter(([k]) => k !== "LPG_BULK")) }),
				f("qty", "Float", "Jumlah (boleh kosong)"),
				f("valid_from", "Datetime", "Berlaku mulai", { reqd: 1, default: frappe.datetime.now_datetime() }),
				f("valid_to", "Datetime", "Berlaku sampai", { reqd: 1, default: frappe.datetime.add_days(frappe.datetime.now_datetime(), 3) }),
				f("galat", "HTML"),
			],
			primary_action_label: "Buat dokumen",
			primary_action: (v) => {
				const x = { ...v };
				delete x.galat;
				return panggil("bpt.dokumen_spbe.buat", x).then(
					() => (d.hide(), muat(false)),
					(m) => d.get_field("galat").$wrapper.empty().append($('<div class="galat"></div>').text(m))
				);
			},
		});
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
				(m) => d.get_field("galat").$wrapper.empty().append($('<div class="galat"></div>').text(m))
			);
		}
		d.show();
		atur();
	}

	muat(false);
	return { muat };
};
