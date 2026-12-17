// Master SPBE: a MOR's transport companies, vehicles and crews, and each truck's RFID tag history (bpt/master_spbe.py).
// The server scopes and judges everything; this only draws. Every value goes in with textContent (company names keep
// `&` and quotes), and every code is shown by its label from LABEL. Calls are silent: an error is one inline line, never
// a dialog (a kept screen). Write buttons show only when `daftar` answers `bisa_ubah` (the server refuses anyway).
frappe.provide("bpt.master");

const CSS = `
.bpt-master{padding:0 15px 24px}
.bpt-master .atas{display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap;margin:4px 0 14px;padding:12px 14px;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-master .atas label{display:flex;flex-direction:column;font-size:var(--text-xs);color:var(--text-muted);gap:4px;margin:0;font-weight:500}
.bpt-master .atas select{min-width:120px}
.bpt-master .atas .jumlah{margin-left:auto;font-size:var(--text-sm);color:var(--text-muted);padding-bottom:6px}
.bpt-master .galat,.bpt-master-dlg .galat{color:var(--red-600)}
.bpt-master .bungkus{overflow-x:auto;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-master table{width:100%;margin:0;border-collapse:separate;border-spacing:0}
.bpt-master th{background:var(--subtle-fg);color:var(--text-muted);font-weight:500;font-size:var(--text-xs);text-transform:uppercase;letter-spacing:.03em;white-space:nowrap}
.bpt-master td,.bpt-master th{padding:10px 14px;border-top:1px solid var(--border-color);font-size:var(--text-sm);vertical-align:middle}
.bpt-master tr:first-child th{border-top:0}
.bpt-master tbody tr:hover td{background:var(--subtle-accent)}
.bpt-master .nomor{font-weight:600;color:var(--text-color);overflow-wrap:anywhere}
.bpt-master .bawah{display:block;color:var(--text-muted);font-size:var(--text-xs);margin-top:2px}
.bpt-master .kosong,.bpt-master-dlg .kosong{color:var(--text-muted);padding:32px;text-align:center}
.bpt-master td:last-child{width:1%}
.bpt-master .aksi,.bpt-master-dlg .aksi{display:flex;gap:6px;justify-content:flex-end;white-space:nowrap}
.bpt-master .aksi button,.bpt-master-dlg .aksi button{border:1px solid transparent;border-radius:var(--border-radius);padding:3px 10px;font-size:var(--text-xs);font-weight:500;line-height:1.5}
.bpt-master .aksi .ubah{background:var(--bg-blue);color:var(--blue-700)}
.bpt-master .aksi .ubah:hover{border-color:var(--blue-300)}
.bpt-master .aksi .riwayat{background:var(--control-bg);color:var(--text-color)}
.bpt-master .aksi .riwayat:hover{border-color:var(--gray-400)}
.bpt-master-dlg .aksi .batal{background:var(--bg-red);color:var(--red-600)}
.bpt-master-dlg .aksi .batal:hover{border-color:var(--red-300)}
.bpt-master-dlg .tag{padding:10px 0;border-top:1px solid var(--border-color)}
.bpt-master-dlg .tag:first-child{border-top:0}
.bpt-master-dlg .tid{font-family:var(--font-stack-monospace, monospace);font-weight:500;margin-right:8px;overflow-wrap:anywhere}
.bpt-master-dlg .bawah{color:var(--text-muted);font-size:var(--text-xs);margin-top:2px}`;
const LABEL = {
	TRANSPORTER: "Transportir", AGENT: "Agen",
	SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen", OWNER: "Owner",
	AMT: "AMT", DRIVER: "Driver",
	ACTIVE: "Aktif", INACTIVE: "Nonaktif", BLOCKED: "Diblokir", LOST: "Hilang", REPLACED: "Diganti",
};
const lbl = (k) => LABEL[k] || k || "";
const WARNA = { ACTIVE: "green", INACTIVE: "gray", BLOCKED: "red", LOST: "red", REPLACED: "gray" };
const pil = (k) => bpt.warna.elemen(lbl(k), WARNA[k]);
// Select options reach Frappe's `.html()`: company names and plates are typed by people, so escape them
const opsi = (daftar) => daftar.map(([value, label]) => ({ value, label: frappe.utils.escape_html(label) }));
const kode = (daftar) => opsi(daftar.map((k) => [k, LABEL[k]]));
const waktu = (s) => (s ? frappe.datetime.str_to_user(s).replace(/:\d\d$/, "") : "");
const tanggal = (s) => (s ? frappe.datetime.str_to_user(String(s).slice(0, 10)) : "");
// an empty field is left out: the server stores None for it (a cleared capacity, no truck, no consent date)
const bersih = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== undefined && v !== ""));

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
const galatDlg = (d, m) => d.get_field("galat").$wrapper.empty().append($('<div class="galat"></div>').text(m));

// a main line and a muted line under it, both through textContent
function dua(atas, bawah, kelasAtas) {
	const s = document.createElement("span");
	const a = document.createElement("span");
	a.textContent = atas || "–";
	if (kelasAtas) a.className = kelasAtas;
	s.appendChild(a);
	if (bawah) {
		const b = document.createElement("span");
		b.className = "bawah";
		b.textContent = bawah;
		s.appendChild(b);
	}
	return s;
}

bpt.master.pasang = function (page, wrapper) {
	if (!document.getElementById("bpt-master-css")) $(`<style id="bpt-master-css">${CSS}</style>`).appendTo(document.head);
	let data = { mor: null, mor_pilihan: [], perusahaan: [], kendaraan: [], awak: [], bisa_ubah: false };
	let tab = "perusahaan";
	let giliran = 0;
	const isi = $(`<div class="bpt-master">
		<div class="atas">
			<label>MOR<select class="form-control input-sm f-mor"></select></label>
			<span class="galat"></span>
			<span class="jumlah"></span>
		</div>
		<div class="bungkus"></div></div>`).appendTo(page.main);
	const tampil = (m) => isi.find(".galat").text(m || "");

	const kapasitas = (b) =>
		[
			b.capacity_kg ? `${frappe.format(b.capacity_kg, { fieldtype: "Float" }, { only_value: true })} kg` : "",
			b.capacity_cylinders ? `${b.capacity_cylinders} tabung` : "",
		].filter(Boolean).join(" · ");
	// each tab: its noun, its columns, its cells and its row actions
	const TABEL = {
		perusahaan: {
			nama: "perusahaan",
			kolom: ["Perusahaan", "Jenis", "Status", ""],
			sel: (b) => [dua(b.nama, b.code, "nomor"), lbl(b.kind), pil(b.status)],
			aksi: [{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formPerusahaan(b) }],
			tambah: () => formPerusahaan(),
		},
		kendaraan: {
			nama: "kendaraan",
			kolom: ["Pelat", "Perusahaan", "Kapasitas", "Tag RFID aktif", "Status", ""],
			sel: (b) => [dua(b.plate_display, lbl(b.type), "nomor"), b.company_name, kapasitas(b), b.tag_aktif, pil(b.status)],
			aksi: [
				{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formKendaraan(b) },
				{ nama: "Riwayat tag", kelas: "riwayat", jalan: (b) => riwayatTag(b) },
			],
			tambah: () => formKendaraan(),
		},
		awak: {
			nama: "awak",
			kolom: ["Nama", "Perusahaan", "Truk", "Persetujuan", "Status", ""],
			sel: (b) => [dua(b.nama, lbl(b.role), "nomor"), b.company_name, b.plate, tanggal(b.consent_at), pil(b.status)],
			aksi: [{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formAwak(b) }],
			tambah: () => formAwak(),
		},
	};

	function gambar() {
		const t = TABEL[tab];
		if (data.bisa_ubah) page.set_primary_action(`Tambah ${t.nama}`, t.tambah, "add");
		else page.clear_primary_action();
		const baris = data[tab] || [];
		isi.find(".jumlah").text(data.mor ? `${baris.length} ${t.nama}` : "");
		const tempat = isi.find(".bungkus").empty();
		if (!data.mor) return tempat.append($('<div class="kosong"></div>').text("Tidak ada MOR yang bisa Anda lihat."));
		if (!baris.length) return tempat.append($('<div class="kosong"></div>').text(`Belum ada ${t.nama} di ${data.mor}.`));
		const tabel = document.createElement("table");
		const kepala = tabel.insertRow();
		for (const k of t.kolom) {
			const th = document.createElement("th");
			th.textContent = k;
			kepala.appendChild(th);
		}
		for (const b of baris) {
			const tr = tabel.insertRow();
			for (const v of t.sel(b)) {
				const td = tr.insertCell();
				if (v instanceof Node) td.appendChild(v);
				else td.textContent = v === null || v === undefined || v === "" ? "–" : v;
			}
			const aksi = document.createElement("span");
			aksi.className = "aksi";
			for (const a of t.aksi.filter((x) => !x.tulis || data.bisa_ubah)) {
				const tombol = document.createElement("button");
				tombol.className = a.kelas;
				tombol.textContent = a.nama;
				tombol.onclick = () => a.jalan(b);
				aksi.appendChild(tombol);
			}
			tr.insertCell().appendChild(aksi);
		}
		tempat[0].appendChild(tabel);
	}

	function muat() {
		const nomor = ++giliran;
		const mor = isi.find(".f-mor").val() || null;
		isi.find(".bungkus").html('<div class="bpt-memuat">Memuat…</div>');
		panggil("bpt.master_spbe.daftar", { mor }).then(
			(r) => {
				if (nomor !== giliran) return;
				tampil("");
				data = r;
				const sel = isi.find(".f-mor").empty();
				for (const m of r.mor_pilihan || []) sel.append($("<option>").val(m).text(m));
				sel.val(r.mor || "");
				gambar();
			},
			(m) => nomor === giliran && (isi.find(".bungkus").empty(), tampil(m))
		);
	}
	isi.find(".f-mor").on("change", () => muat());
	// the tab comes from the sidebar's link (?tab=, Abel 2026-12-17: one sidebar entry per list); Frappe matches the
	// sidebar's active entry by path only, so the one with this tab is marked here
	const JUDUL = { perusahaan: "Perusahaan Angkutan", kendaraan: "Kendaraan", awak: "Awak" };
	function tandaiSidebar() {
		const a = $(`.item-anchor[href$="master-spbe?tab=${tab}"]`).first();
		if (!a.length) return;
		$(".active-sidebar").removeClass("active-sidebar");
		const item = a.parent().addClass("active-sidebar");
		if (frappe.app?.sidebar) frappe.app.sidebar.active_item = item;
	}
	function pilih() {
		// a sidebar click hands the tab over as frappe.route_options and pushes the path without its query; a
		// refresh or a pasted link keeps it in the URL
		const t = frappe.route_options?.tab || new URLSearchParams(location.search).get("tab");
		tab = TABEL[t] ? t : "perusahaan";
		if (new URLSearchParams(location.search).get("tab") !== tab)
			history.replaceState(history.state, "", `${location.pathname}?tab=${tab}`);
		page.set_title(JUDUL[tab]);
		gambar();
		setTimeout(tandaiSidebar, 100); // after Frappe draws the sidebar for this route
	}
	frappe.router.on("change", () => frappe.get_route()[0] === "master-spbe" && pilih());

	// one dialog shape for the three forms: save through `method`, then reload the lists
	function dialog(judul, fields, method, args) {
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(judul),
			fields: [...fields, { fieldname: "galat", fieldtype: "HTML" }],
			primary_action_label: "Simpan",
			primary_action: (v) => {
				const x = { ...v };
				delete x.galat;
				return panggil(method, bersih({ mor: data.mor, ...args(x) })).then(
					() => (d.hide(), muat()),
					(m) => galatDlg(d, m)
				);
			},
		});
		d.$wrapper.addClass("bpt-master-dlg");
		d.show();
		return d;
	}
	// a company list for a Select: active ones, plus the row's own when it is no longer active
	const ptPilihan = (sekarang) =>
		opsi(data.perusahaan.filter((p) => p.status === "ACTIVE" || p.name === sekarang).map((p) => [p.name, `${p.nama} (${p.code})`]));

	function formPerusahaan(b) {
		dialog(
			b ? `Ubah perusahaan ${b.nama}` : `Tambah perusahaan di ${data.mor}`,
			[
				{ fieldname: "nama", fieldtype: "Data", label: "Nama perusahaan", reqd: 1, default: b?.nama },
				{ fieldname: "code", fieldtype: "Data", label: "Kode", reqd: 1, default: b?.code, description: "Unik di MOR ini, misal kode transportir." },
				{ fieldname: "kind", fieldtype: "Select", label: "Jenis", reqd: 1, options: kode(["TRANSPORTER", "AGENT"]), default: b?.kind || "TRANSPORTER" },
				{ fieldname: "status", fieldtype: "Select", label: "Status", reqd: 1, options: kode(["ACTIVE", "INACTIVE"]), default: b?.status || "ACTIVE" },
			],
			"bpt.master_spbe.simpan_perusahaan",
			(v) => ({ ...v, name: b?.name })
		);
	}

	function formKendaraan(b) {
		dialog(
			b ? `Ubah kendaraan ${b.plate_display}` : `Tambah kendaraan di ${data.mor}`,
			[
				{ fieldname: "plate", fieldtype: "Data", label: "Pelat", reqd: 1, default: b?.plate_display },
				{ fieldname: "type", fieldtype: "Select", label: "Jenis kendaraan", reqd: 1, options: kode(["SKID_TANK", "AGENT_TRUCK", "OWNER"]), default: b?.type || "SKID_TANK" },
				{ fieldname: "company_id", fieldtype: "Select", label: "Perusahaan", reqd: 1, options: ptPilihan(b?.company_id), default: b?.company_id },
				{ fieldname: "capacity_kg", fieldtype: "Float", label: "Kapasitas (kg, boleh kosong)", default: b?.capacity_kg || null },
				{ fieldname: "capacity_cylinders", fieldtype: "Int", label: "Kapasitas (tabung, boleh kosong)", default: b?.capacity_cylinders || null },
				{ fieldname: "status", fieldtype: "Select", label: "Status", reqd: 1, options: kode(["ACTIVE", "BLOCKED"]), default: b?.status || "ACTIVE" },
			],
			"bpt.master_spbe.simpan_kendaraan",
			(v) => ({ ...v, name: b?.name })
		);
	}

	function formAwak(b) {
		// the trucks of the picked company; the current one stays picked when it belongs to it
		const truk = (pt) => opsi([["", "Tanpa truk"], ...data.kendaraan.filter((k) => k.company_id === pt).map((k) => [k.name, k.plate_display])]);
		const awalPt = b?.company_id || data.perusahaan.find((p) => p.status === "ACTIVE")?.name;
		let d = null; // set once the dialog exists; an onchange while it is built changes nothing
		d = dialog(
			b ? `Ubah awak ${b.nama}` : `Tambah awak di ${data.mor}`,
			[
				{ fieldname: "nama", fieldtype: "Data", label: "Nama", reqd: 1, default: b?.nama },
				{ fieldname: "role", fieldtype: "Select", label: "Peran", reqd: 1, options: kode(["AMT", "DRIVER"]), default: b?.role || "AMT", description: "AMT untuk skid tank, Driver untuk truk agen." },
				{
					fieldname: "company_id", fieldtype: "Select", label: "Perusahaan", reqd: 1, options: ptPilihan(b?.company_id), default: awalPt,
					onchange: () => {
						if (!d) return;
						const pt = d.get_value("company_id");
						d.set_df_property("vehicle_id", "options", truk(pt));
						if (!data.kendaraan.some((k) => k.name === d.get_value("vehicle_id") && k.company_id === pt)) d.set_value("vehicle_id", "");
					},
				},
				{ fieldname: "vehicle_id", fieldtype: "Select", label: "Truk", options: truk(awalPt), default: b?.vehicle_id || "", description: "Satu truk satu awak aktif." },
				{ fieldname: "consent_at", fieldtype: "Date", label: "Tanggal persetujuan data pribadi", default: b?.consent_at ? String(b.consent_at).slice(0, 10) : null },
				{ fieldname: "status", fieldtype: "Select", label: "Status", reqd: 1, options: kode(["ACTIVE", "INACTIVE"]), default: b?.status || "ACTIVE" },
			],
			"bpt.master_spbe.simpan_awak",
			(v) => ({ ...v, name: b?.name })
		);
	}

	function riwayatTag(k) {
		const d = new frappe.ui.Dialog({ title: frappe.utils.escape_html(`Riwayat tag ${k.plate_display}`), fields: [{ fieldname: "isi", fieldtype: "HTML" }] });
		d.$wrapper.addClass("bpt-master-dlg");
		const tempat = d.get_field("isi").$wrapper.empty();
		const baris = (m) => $('<div class="kosong"></div>').text(m).appendTo(tempat);
		d.show();
		const tarik = () => {
			tempat.empty();
			baris("Memuat…");
			panggil("bpt.master_spbe.riwayat_tag", { vehicle_id: k.name }).then(
				(r) => {
					tempat.empty();
					if (!r.length) return baris("Truk ini belum punya tag RFID.");
					for (const t of r) {
						const kotak = document.createElement("div");
						kotak.className = "tag";
						const atas = document.createElement("div");
						const tid = document.createElement("span");
						tid.className = "tid";
						tid.textContent = `TID ${t.tid}`;
						atas.append(tid, pil(t.status));
						kotak.appendChild(atas);
						const daftar = document.createElement("div");
						daftar.className = "bawah";
						daftar.textContent = `Didaftarkan ${waktu(t.didaftar_pada)} oleh ${t.didaftar_oleh || "-"}`;
						kotak.appendChild(daftar);
						if (t.pensiun_pada) {
							const lepas = document.createElement("div");
							lepas.className = "bawah";
							lepas.textContent = `Dilepas ${waktu(t.pensiun_pada)}: ${t.alasan_pensiun || "-"}`;
							kotak.appendChild(lepas);
						}
						if (t.status === "ACTIVE" && data.bisa_ubah) {
							const aksi = document.createElement("div");
							aksi.className = "aksi";
							aksi.style.marginTop = "6px";
							for (const [status, nama] of [["LOST", "Tandai hilang"], ["REPLACED", "Tandai diganti"]]) {
								const tombol = document.createElement("button");
								tombol.className = "batal";
								tombol.textContent = nama;
								tombol.onclick = () => lepas(t, status);
								aksi.appendChild(tombol);
							}
							kotak.appendChild(aksi);
						}
						tempat[0].appendChild(kotak);
					}
				},
				(m) => (tempat.empty(), baris(m))
			);
		};
		function lepas(t, status) {
			const x = new frappe.ui.Dialog({
				title: frappe.utils.escape_html(`${status === "LOST" ? "Tandai hilang" : "Tandai diganti"}: TID ${t.tid}`),
				fields: [
					{ fieldname: "alasan", fieldtype: "Small Text", label: "Alasan", reqd: 1 },
					{ fieldname: "galat", fieldtype: "HTML" },
				],
				primary_action_label: "Simpan",
				primary_action: ({ alasan }) =>
					panggil("bpt.master_spbe.lepas_tag", { name: t.name, status, alasan }).then(
						() => (x.hide(), tarik(), muat()),
						(m) => galatDlg(x, m)
					),
			});
			x.$wrapper.addClass("bpt-master-dlg");
			x.show();
		}
		tarik();
	}

	pilih();
	muat();
	return { muat };
};
