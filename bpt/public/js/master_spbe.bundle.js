// Master SPBE: a MOR's transport companies, vehicles and crews, and each truck's RFID tag history (bpt/master_spbe.py).
// The server scopes and judges everything; this only draws. Every value goes in with textContent (company names keep
// `&` and quotes), and every code is shown by its label from LABEL. Calls are silent: an error is one inline line, never
// a dialog (a kept screen). Write buttons show only when `daftar` answers `bisa_ubah` (the server refuses anyway).
// The look is Fiori Horizon's List Report (fiori_dasar.bundle.css's fio- blocks, fiori_master.bundle.css).
frappe.provide("bpt.master");

const LABEL = {
	TRANSPORTER: "Transportir", AGENT: "Agen",
	SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen", OWNER: "Owner",
	AMT: "AMT", DRIVER: "Driver",
	ACTIVE: "Aktif", INACTIVE: "Nonaktif", BLOCKED: "Diblokir", LOST: "Hilang", REPLACED: "Diganti",
};
const lbl = (k) => LABEL[k] || k || "";
// Fiori object status: coloured text with a dot
const WARNA = { ACTIVE: "positif", INACTIVE: "netral", BLOCKED: "negatif", LOST: "negatif", REPLACED: "netral" };
function pil(k) {
	const s = document.createElement("span");
	s.className = `fio-status ${WARNA[k] || "netral"}`;
	s.textContent = lbl(k);
	return s;
}
// Select options reach Frappe's `.html()`: company names and plates are typed by people, so escape them
const opsi = (daftar) => daftar.map(([value, label]) => ({ value, label: frappe.utils.escape_html(label) }));
const kode = (daftar) => opsi(daftar.map((k) => [k, LABEL[k]]));
// a company code from its name: TRP- or AGN- by kind, then the initials of the name without PT/CV (the last word's
// consonants fill it to 3 letters), numbered -2, -3 when the MOR already has it. "PT Mitra Tangki Nusantara" → TRP-MTN.
bpt.master.kode_dari = function (nama, jenis, ada = new Set()) {
	const kata = String(nama || "").toUpperCase().replace(/[^A-Z0-9]+/g, " ").split(" ")
		.filter((k) => k && !["PT", "CV", "TBK", "UD", "PD", "PERSERO"].includes(k));
	if (!kata.length) return "";
	const akhir = kata[kata.length - 1].slice(1);
	const inti = (kata.map((k) => k[0]).join("") + akhir.replace(/[AIUEO]/g, "") + akhir).slice(0, 3);
	const dasar = `${jenis === "AGENT" ? "AGN" : "TRP"}-${inti}`;
	let k = dasar;
	for (let n = 2; ada.has(k); n++) k = `${dasar}-${n}`;
	return k;
};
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
const galatDlg = (d, m) => d.get_field("galat").$wrapper.empty().append($('<div class="galat fio-galat"></div>').text(m));

// a main line and a muted line under it, both through textContent
function dua(atas, bawah, kelasAtas) {
	const s = document.createElement("span");
	const a = document.createElement("span");
	a.textContent = atas || "–";
	if (kelasAtas) a.className = kelasAtas;
	s.appendChild(a);
	if (bawah) {
		const b = document.createElement("span");
		b.className = "bawah fio-kecil";
		b.textContent = bawah;
		s.appendChild(b);
	}
	return s;
}

// a row an SPBE's gate tablet made (`dari_tablet`, design 2026-12-22): the MOR sees where it came from
function dariTablet(s, b) {
	if (b.dari_tablet) {
		const p = document.createElement("span");
		p.className = "fio-status lembut info dari-tablet";
		p.style.marginLeft = "6px";
		p.textContent = "Dari tablet";
		s.firstChild.after(p);
	}
	return s;
}

bpt.master.pasang = function (page, wrapper) {
	let data = { mor: null, mor_pilihan: [], perusahaan: [], kendaraan: [], awak: [], bisa_ubah: false };
	let tab = "perusahaan";
	let giliran = 0;
	// List Report: header card with the lists as tabs, filter bar, then the table card with its toolbar
	const isi = $(`<div class="bpt-master fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul"></h2><div class="fio-subjudul"></div></div></div>
		<div class="fio-tab" role="tablist"></div>
		<div class="fio-filter atas">
			<label>MOR:<select class="form-control input-sm f-mor"></select></label>
		</div>
		<div class="fio-galat galat"></div>
		<div class="fio-kartu">
			<div class="fio-toolbar"><h3 class="fio-toolbar-judul"></h3><div class="fio-aksi"></div></div>
			<div class="fio-gulir bungkus"></div>
		</div></div>`).appendTo(page.main);
	const tampil = (m) => isi.find(".galat").text(m || "");

	const kapasitas = (b) =>
		[
			b.capacity_kg ? `${frappe.format(b.capacity_kg, { fieldtype: "Float" }, { only_value: true })} kg` : "",
			b.capacity_cylinders ? `${b.capacity_cylinders} tabung` : "",
		].filter(Boolean).join(" · ");
	// each tab: its noun, its columns, its cells and its row actions
	// angka: the columns drawn right-aligned (Fiori: numbers right)
	const TABEL = {
		perusahaan: {
			nama: "perusahaan",
			judul: "Perusahaan",
			sub: "Transportir dan agen yang membawa truk ke SPBE di MOR ini.",
			kolom: ["Perusahaan", "Jenis", "Status", ""],
			sel: (b) => [dariTablet(dua(b.nama, b.code, "nomor fio-utama"), b), lbl(b.kind), pil(b.status)],
			aksi: [{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formPerusahaan(b) }],
			tambah: () => formPerusahaan(),
		},
		kendaraan: {
			nama: "kendaraan",
			judul: "Kendaraan",
			sub: "Skid tank dan truk agen, dengan tag RFID yang terpasang.",
			kolom: ["Pelat", "Perusahaan", "Kapasitas", "Tag RFID aktif", "Status", ""],
			angka: [2],
			sel: (b) => [dariTablet(dua(b.plate_display, lbl(b.type), "nomor fio-utama"), b), b.company_name, kapasitas(b), b.tag_aktif, pil(b.status)],
			aksi: [
				{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formKendaraan(b) },
				{ nama: "Riwayat tag", kelas: "riwayat", jalan: (b) => riwayatTag(b) },
			],
			tambah: () => formKendaraan(),
		},
		awak: {
			nama: "awak",
			judul: "Awak",
			sub: "AMT dan driver; awak boleh membawa truk mana saja milik perusahaannya.",
			kolom: ["Nama", "Perusahaan", "Persetujuan", "Status", ""],
			sel: (b) => [dariTablet(dua(b.nama, lbl(b.role), "nomor fio-utama"), b), b.company_name, tanggal(b.consent_at), pil(b.status)],
			aksi: [{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formAwak(b) }],
			tambah: () => formAwak(),
		},
	};

	const kosong = (m) => $('<div class="kosong fio-kosong"></div>').text(m);
	function gambar() {
		const t = TABEL[tab];
		const baris = data[tab] || [];
		isi.find(".fio-toolbar-judul").text(data.mor ? `${t.judul} (${baris.length})` : t.judul);
		// Tambah sits in the table toolbar (Fiori: a list's create action), only for a writer (the server refuses anyway)
		const alat = isi.find(".fio-toolbar .fio-aksi").empty();
		if (data.bisa_ubah)
			$('<button class="fio-tombol utama tambah"></button>').text(`+ Tambah ${t.nama}`).on("click", t.tambah).appendTo(alat);
		const tempat = isi.find(".bungkus").empty();
		if (!data.mor) return tempat.append(kosong("Tidak ada MOR yang bisa Anda lihat."));
		if (!baris.length) return tempat.append(kosong(`Belum ada ${t.nama} di ${data.mor}.`));
		const tabel = document.createElement("table");
		tabel.className = "fio-tabel";
		const kepala = tabel.createTHead().insertRow();
		t.kolom.forEach((k, i) => {
			const th = document.createElement("th");
			th.textContent = k;
			if (t.angka?.includes(i)) th.className = "fio-angka";
			kepala.appendChild(th);
		});
		const badan = tabel.createTBody();
		for (const b of baris) {
			const tr = badan.insertRow();
			t.sel(b).forEach((v, i) => {
				const td = tr.insertCell();
				if (t.angka?.includes(i)) td.className = "fio-angka";
				if (v instanceof Node) td.appendChild(v);
				else td.textContent = v === null || v === undefined || v === "" ? "–" : v;
			});
			const aksi = document.createElement("span");
			aksi.className = "aksi";
			for (const a of t.aksi.filter((x) => !x.tulis || (data.bisa_ubah && b.bisa_ubah !== false))) {
				const tombol = document.createElement("button");
				tombol.className = `fio-tombol kecil ${a.kelas}`;
				tombol.textContent = a.nama;
				tombol.onclick = () => a.jalan(b);
				aksi.appendChild(tombol);
			}
			const sel = tr.insertCell();
			sel.className = "kolom-aksi";
			sel.appendChild(aksi);
		}
		tempat[0].appendChild(tabel);
	}

	function muat() {
		const nomor = ++giliran;
		const mor = isi.find(".f-mor").val() || null;
		// not `.kosong`: tools/master_desk.mjs waits for a table or `.kosong` as the loaded state
		isi.find(".bungkus").empty().append($('<div class="bpt-memuat fio-kosong">Memuat…</div>'));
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
	const JUDUL = { perusahaan: "Transportir & Agen", kendaraan: "Kendaraan", awak: "Awak" };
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
		isi.find(".fio-judul").text(JUDUL[tab]);
		isi.find(".fio-subjudul").text(TABEL[tab].sub);
		isi.find(".fio-tab > button").each((_, b) => {
			b.classList.toggle("aktif", b.dataset.tab === tab);
			b.setAttribute("aria-selected", b.dataset.tab === tab);
		});
		gambar();
		setTimeout(tandaiSidebar, 100); // after Frappe draws the sidebar for this route
	}
	frappe.router.on("change", () => frappe.get_route()[0] === "master-spbe" && pilih());
	// the same three lists as tabs, for a phone where the sidebar is folded away; a new history entry, like the sidebar
	for (const [t, j] of Object.entries(JUDUL)) {
		$('<button type="button" role="tab"></button>').text(j).attr("data-tab", t).on("click", () => {
			if (t === tab) return;
			frappe.route_options = null;
			history.pushState(history.state, "", `${location.pathname}?tab=${t}`);
			pilih();
		}).appendTo(isi.find(".fio-tab"));
	}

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
		// a new company's code is suggested from its name and kind, like the existing ones (TRP-MTN for PT Mitra Tangki
		// Nusantara), until the user types a code of their own (Abel 2026-12-20). The server still checks it is unique.
		let d;
		let saran = "";
		const isiKode = () => {
			if (b || !d) return;
			const sekarang = d.get_value("code") || "";
			if (sekarang && sekarang !== saran) return; // typed by hand: keep it
			saran = bpt.master.kode_dari(d.get_value("nama"), d.get_value("kind"), new Set(data.perusahaan.map((p) => p.code)));
			d.set_value("code", saran);
		};
		d = dialog(
			b ? `Ubah perusahaan ${b.nama}` : `Tambah perusahaan di ${data.mor}`,
			[
				{ fieldname: "nama", fieldtype: "Data", label: "Nama perusahaan", reqd: 1, default: b?.nama, onchange: isiKode },
				{
					fieldname: "code", fieldtype: "Data", label: "Kode", reqd: 1, default: b?.code,
					description: b ? "Unik di MOR ini, misal kode transportir." : "Terisi otomatis dari nama, boleh diganti. Unik di MOR ini.",
				},
				{ fieldname: "kind", fieldtype: "Select", label: "Jenis", reqd: 1, options: kode(["TRANSPORTER", "AGENT"]), default: b?.kind || "TRANSPORTER", onchange: isiKode },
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
		// a crew belongs to its company, not a truck: any active crew of the company drives any of its trucks (2026-12-17)
		dialog(
			b ? `Ubah awak ${b.nama}` : `Tambah awak di ${data.mor}`,
			[
				{ fieldname: "nama", fieldtype: "Data", label: "Nama", reqd: 1, default: b?.nama },
				{ fieldname: "role", fieldtype: "Select", label: "Peran", reqd: 1, options: kode(["AMT", "DRIVER"]), default: b?.role || "AMT", description: "AMT untuk skid tank, Driver untuk truk agen." },
				{
					fieldname: "company_id", fieldtype: "Select", label: "Perusahaan", reqd: 1, options: ptPilihan(b?.company_id),
					default: b?.company_id || data.perusahaan.find((p) => p.status === "ACTIVE")?.name,
					description: "Awak boleh membawa truk mana saja milik perusahaan ini.",
				},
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
		const baris = (m) => $('<div class="kosong fio-kosong"></div>').text(m).appendTo(tempat);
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
						tid.textContent = t.tid ? `TID ${t.tid}` : "Tanpa TID";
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
						if (t.status === "ACTIVE" && data.bisa_ubah && data.bisa_tag !== false) {
							const aksi = document.createElement("div");
							aksi.className = "aksi";
							aksi.style.marginTop = "6px";
							for (const [status, nama] of [["LOST", "Tandai hilang"], ["REPLACED", "Tandai diganti"]]) {
								const tombol = document.createElement("button");
								tombol.className = "fio-tombol kecil bahaya batal";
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
				title: frappe.utils.escape_html(`${status === "LOST" ? "Tandai hilang" : "Tandai diganti"}: ${t.tid ? `TID ${t.tid}` : "tag tanpa TID"}`),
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
