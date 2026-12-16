// Dokumen SPA/LO: the SPA and LO of the SPBE gate, issued and cancelled in the cloud (bpt/dokumen_spbe.py). The server
// scopes and judges everything; this only draws. Every value goes in with textContent (company names keep `&` and
// quotes), and every code is shown by its label from LABEL (the same words as setup.TERJEMAHAN). Calls are silent: an
// error is one inline line, never a dialog (a kept screen). Row actions live in AKSI, so Ubah and Riwayat (Task 2b) are
// one entry each.
frappe.provide("bpt.dokumen");

const CSS = `
.bpt-dokumen{padding:0 15px 24px}
.bpt-dokumen .atas{display:flex;align-items:flex-end;gap:10px;flex-wrap:wrap;margin:4px 0 12px}
.bpt-dokumen .atas label{display:flex;flex-direction:column;font-size:var(--text-sm);color:var(--text-muted);gap:2px}
.bpt-dokumen .atas select,.bpt-dokumen .atas input{max-width:200px}
.bpt-dokumen .galat{color:var(--red-600)}
.bpt-dokumen .bungkus{overflow-x:auto;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-dokumen table{width:100%;margin:0}
.bpt-dokumen th{color:var(--text-muted);font-weight:500;white-space:nowrap}
.bpt-dokumen td,.bpt-dokumen th{padding:8px 12px;border-top:1px solid var(--border-color);font-size:var(--text-sm)}
.bpt-dokumen tr:first-child th{border-top:0}
.bpt-dokumen .kosong{color:var(--text-muted);padding:24px;text-align:center}
.bpt-dokumen .pil,.bpt-dok-riwayat .pil{display:inline-block;padding:1px 8px;border-radius:10px;background:var(--bg-red);color:var(--red-600);margin-right:6px;white-space:nowrap}
.bpt-dokumen td a{color:var(--primary);text-decoration:underline;text-underline-offset:2px}
.bpt-dokumen .aksi button{margin-right:4px}`;
const LABEL = {
	SPA: "SPA", LO: "LO",
	OPEN: "Terbuka", IN_USE: "Sedang dipakai", CONSUMED: "Selesai", CANCELLED: "Batal",
	LPG_BULK: "LPG curah", LPG_3KG: "LPG 3 kg", LPG_5_5KG: "LPG 5,5 kg", LPG_12KG: "LPG 12 kg", LPG_50KG: "LPG 50 kg",
	KG: "kg", CYL: "tabung",
};
const lbl = (k) => LABEL[k] || k || "";
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
// Select options reach Frappe's `.html()`: company names and plates come from PCs, so escape them
const opsi = (daftar) => daftar.map(([value, label]) => ({ value, label: frappe.utils.escape_html(label) }));
const PRODUK = ["LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"].map((k) => [k, LABEL[k]]);

// a server refusal as one plain line (the silent call's message, never HTML)
function pesan(xhr) {
	try {
		const m = JSON.parse(xhr.responseJSON._server_messages);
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
			<label style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" class="f-bentrok"> Hanya bentrok</label>
			<span class="galat"></span>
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

	// row actions: label, who sees it for a row, what it does
	const AKSI = [
		{ nama: "Ubah", tampak: (b) => bisaEdit && b.status === "OPEN", jalan: (b) => ubah(b) },
		{ nama: "Riwayat", tampak: () => true, jalan: (b) => riwayat(b) },
		{
			nama: "Batalkan",
			tampak: (b) => bisaBuat && b.sumber === "Cloud" && b.status === "OPEN",
			jalan: (b) => batalkan(b),
		},
	];

	let mulai = 0;
	let giliran = 0;
	const kolom = ["Jenis", "Nomor", "SPBE", "Perusahaan", "Plat", "Produk", "Jumlah", "Berlaku", "Status", "Sumber", "Dibuat oleh", "Keterangan", ""];

	function sel(tr, v) {
		const td = tr.insertCell();
		if (v instanceof Node) td.appendChild(v);
		else td.textContent = v === null || v === undefined || v === "" ? "–" : v;
		return td;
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
			sel(tr, b.type);
			sel(tr, b.number);
			sel(tr, b.spbe_nama);
			sel(tr, b.company_name);
			sel(tr, b.plate);
			sel(tr, lbl(b.product));
			sel(tr, b.qty === null || b.qty === undefined ? "" : `${frappe.format(b.qty, { fieldtype: "Float" }, { only_value: true })} ${lbl(b.uom)}`);
			sel(tr, `${waktu(b.valid_from)} – ${waktu(b.valid_to)}`);
			sel(tr, lbl(b.status));
			sel(tr, b.sumber);
			sel(tr, b.dibuat_oleh);
			const ket = document.createElement("span");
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
				pil.className = "pil";
				pil.textContent = "Diubah di gate";
				ket.appendChild(pil);
			}
			const teks = b.alasan_batal || b.alasan;
			if (teks) ket.appendChild(document.createTextNode(` ${teks}`));
			sel(tr, ket.childNodes.length ? ket : "");
			const aksi = document.createElement("span");
			aksi.className = "aksi";
			for (const a of AKSI.filter((x) => x.tampak(b))) {
				const tombol = document.createElement("button");
				tombol.className = "btn btn-xs btn-default";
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
				{ fieldname: "qty", fieldtype: "Float", label: `Jumlah (${lbl(b.uom)})`, default: b.qty },
				{ fieldname: "valid_from", fieldtype: "Datetime", label: "Berlaku mulai", default: b.valid_from },
				{ fieldname: "valid_to", fieldtype: "Datetime", label: "Berlaku sampai", default: b.valid_to },
				{ fieldname: "alasan", fieldtype: "Small Text", label: "Alasan perubahan (minimal 10 karakter)", reqd: 1 },
				{ fieldname: "galat", fieldtype: "HTML" },
			],
			primary_action_label: "Simpan perubahan",
			primary_action: (v) => {
				if (!alasanJelas(v.alasan || "")) return galatDlg(d, "Alasan harus minimal 10 karakter dan bukan satu huruf yang diulang.");
				const args = { name: b.name, alasan: v.alasan };
				if (Number(v.qty) !== Number(b.qty)) args.qty = v.qty;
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
				f("company_id", "Select", "Perusahaan", { reqd: 1, onchange: () => atur() }),
				f("vehicle_id", "Select", "Kendaraan"),
				f("product", "Select", "Produk", { reqd: 1, options: opsi(PRODUK.filter(([k]) => k !== "LPG_BULK")) }),
				f("qty", "Float", "Jumlah", { reqd: 1 }),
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
		function pilihSpbe() {
			const s = d.get_value("spbe");
			if (!s) return;
			panggil("bpt.dokumen_spbe.pilihan", { spbe: s }).then(
				(r) => {
					master = r;
					d.set_df_property("company_id", "options", opsi(r.perusahaan.map((p) => [p.name, p.nama])));
					d.set_value("company_id", r.perusahaan.length ? r.perusahaan[0].name : "");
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
