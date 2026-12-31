// Master SPBE: a MOR's transport companies, vehicles and crews, and each truck's RFID tag history (bpt/master_spbe.py).
// The server scopes and judges everything; this only draws. Every value goes in with textContent (company names keep
// `&` and quotes), and every code is shown by its label from LABEL. Calls are silent: an error is one inline line, never
// a dialog (a kept screen). Write buttons show only when `daftar` answers `bisa_ubah` (the server refuses anyway).
// The look is Fiori Horizon's List Report (fiori_dasar.bundle.css's fio- blocks, fiori_master.bundle.css).
import { alatHapus } from "./hapus.js";
import { pilihUrut, urutkan } from "./urut.js";

frappe.provide("bpt.master");

const LABEL = {
	TRANSPORTER: "Transportir", AGENT: "Agen",
	SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen", OWNER: "Milik sendiri",
	AMT: "AMT (skid tank)", DRIVER: "AMT (truk agen)",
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
// a crew's Face ID over the gates this user sees; a gate that has not reported is never drawn as "Belum ada"
const WAJAH = { ada: ["Terdaftar", "positif"], belum: ["Belum ada", "kritis"], tanpa: ["Belum diketahui", "netral"] };
function pilWajah(k) {
	const [teks, warna] = WAJAH[k || "tanpa"];
	const s = el("span", `fio-status ${warna}`, teks);
	if (!k) s.title = "Gate belum mengirim status Face ID AMT ini";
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
// a search's form of a text: lower case, no spaces ("B 1234 XY" and "b1234xy" meet)
const rapat = (s) => String(s ?? "").toLowerCase().replace(/\s+/g, "");
// a DOM node with its class and text (never HTML)
function el(tag, kelas, teks) {
	const n = document.createElement(tag);
	if (kelas) n.className = kelas;
	if (teks !== undefined && teks !== null) n.textContent = teks;
	return n;
}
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
	let cari = "";
	// List Report: header card with the lists as tabs, filter bar, then the table card with its toolbar
	const isi = $(`<div class="bpt-master fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul"></h2><div class="fio-subjudul"></div></div><div class="fio-aksi"></div></div>
		<div class="fio-tab" role="tablist"></div>
		<div class="fio-filter atas">
			<label class="pilih-mor" style="display: none">MOR:<select class="form-control input-sm f-mor"></select></label>
			<label class="cari">Cari:<input type="search" class="form-control input-sm f-cari" autocomplete="off"></label>
			<label class="pilih-wajah" style="display: none">Face ID:<select class="form-control input-sm f-wajah"><option value="">Semua</option>${Object.entries(WAJAH).map(([k, [t]]) => `<option value="${k}">${t}</option>`).join("")}</select></label>
			${pilihUrut()}
		</div>
		<div class="fio-galat galat"></div>
		<div class="fio-kartu">
			<div class="fio-toolbar"><h3 class="fio-toolbar-judul"></h3><div class="fio-aksi"><span class="ms-unduh"></span><span class="fio-aksi ms-alat"></span></div></div>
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
			cari: (b) => [b.nama, b.code],
			teks: (b) => b.nama, // what A - Z goes by
			petunjuk: "Nama atau kode perusahaan",
			kolom: ["Perusahaan", "Jenis", "Dibuat", "Status", ""],
			sel: (b) => [dariTablet(dua(b.nama, b.code, "nomor fio-utama"), b), lbl(b.kind), waktu(b.dibuat), pil(b.status)],
			aksi: [{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formPerusahaan(b) }],
			tambah: () => formPerusahaan(),
		},
		kendaraan: {
			nama: "kendaraan",
			judul: "Kendaraan",
			sub: "Skid tank dan truk agen, dengan tag RFID yang terpasang.",
			cari: (b) => [b.plate_display, b.company_name, b.company_code],
			teks: (b) => b.plate_display,
			petunjuk: "Plat atau perusahaan",
			kolom: ["Plat", "Perusahaan", "Kapasitas", "Tag RFID aktif", "Dibuat", "Status", ""],
			angka: [2],
			sel: (b) => [dariTablet(dua(b.plate_display, lbl(b.type), "nomor fio-utama"), b), b.company_name, kapasitas(b), b.tag_aktif, waktu(b.dibuat), pil(b.status)],
			aksi: [
				{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formKendaraan(b) },
				{ nama: "Riwayat tag", kelas: "riwayat", jalan: (b) => riwayatTag(b) },
			],
			tambah: () => formKendaraan(),
		},
		awak: {
			nama: "AMT",
			judul: "AMT",
			sub: "AMT skid tank dan truk agen; AMT boleh membawa truk mana saja milik perusahaannya.",
			cari: (b) => [b.nama, b.company_name, b.company_code],
			teks: (b) => b.nama,
			petunjuk: "Nama AMT atau perusahaan",
			kolom: ["Nama", "Perusahaan", "Persetujuan", "Face ID", "Dibuat", "Status", ""],
			sel: (b) => [dariTablet(dua(b.nama, lbl(b.role), "nomor fio-utama"), b), b.company_name, tanggal(b.consent_at), pilWajah(b.wajah), waktu(b.dibuat), pil(b.status)],
			aksi: [{ nama: "Ubah", kelas: "ubah", tulis: true, jalan: (b) => formAwak(b) }],
			tambah: () => formAwak(),
		},
	};

	const saringWajah = () => (tab === "awak" ? isi.find(".f-wajah").val() : "");
	const kosong = (m) => $('<div class="kosong fio-kosong"></div>').text(m);
	function gambar() {
		const t = TABEL[tab];
		const semua = data[tab] || [];
		// search in the browser over what `daftar` sent (the MOR's whole list); spaces ignored, so "B1234" finds "B 1234 XY"
		const q = rapat(cari);
		const wajah = saringWajah();
		const saring = semua.filter((b) => (!q || t.cari(b).some((v) => rapat(v).includes(q))) && (!wajah || (b.wajah || "tanpa") === wajah));
		const baris = urutkan(saring, isi.find(".f-urut").val(), (b) => b.dibuat, t.teks);
		isi.find(".fio-toolbar-judul").text(!data.mor ? t.judul : q || wajah ? `${t.judul} (${baris.length} dari ${semua.length})` : `${t.judul} (${semua.length})`);
		const tombolKepala = isi.find(".fio-kepala .fio-aksi").empty();
		if (data.bisa_ubah && data.mor)
			$('<button class="fio-tombol utama tambah-data"></button>').text("Tambah Data").on("click", tambahData).appendTo(tombolKepala);
		// Tambah sits in the table toolbar (Fiori: a list's create action), only for a writer (the server refuses anyway)
		const alat = isi.find(".ms-alat").empty();
		if (data.bisa_ubah)
			$('<button class="fio-tombol utama tambah"></button>').text(`Tambah ${t.nama}`).on("click", t.tambah).appendTo(alat);
		const tempat = isi.find(".bungkus").empty();
		hapus.mulai(data.bisa_hapus, tab);
		if (!data.mor) return tempat.append(kosong("Tidak ada MOR yang bisa Anda lihat."));
		if (!semua.length) return tempat.append(kosong(`Belum ada ${t.nama} di ${data.mor}.`));
		if (!baris.length) return tempat.append(kosong(q ? `Tidak ada ${t.nama} yang cocok dengan "${cari.trim()}".` : `Tidak ada ${t.nama} dengan status Face ID ini.`));
		const tabel = document.createElement("table");
		tabel.className = "fio-tabel";
		const kepala = tabel.createTHead().insertRow();
		hapus.kepala(kepala);
		t.kolom.forEach((k, i) => {
			const th = document.createElement("th");
			th.textContent = k;
			if (t.angka?.includes(i)) th.className = "fio-angka";
			kepala.appendChild(th);
		});
		const badan = tabel.createTBody();
		for (const b of baris) {
			const tr = badan.insertRow();
			hapus.sel(tr, b.name);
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
		hapus.segar();
	}
	// a company takes its vehicles and crews along (bpt.hapus._master): say how many
	function pesanHapus(jenis, nama) {
		const pt = new Set(nama);
		const ikut = ["kendaraan", "awak"].map((j) => `${data[j].filter((b) => pt.has(b.company_id)).length} ${j === "awak" ? "AMT" : j}`);
		return (
			`${nama.length} ${TABEL[jenis].nama} akan dihapus${jenis === "perusahaan" ? `, beserta ${ikut.join(" dan ")} miliknya` : ""}. ` +
			"Data ini juga hilang dari tablet gate setelah datanya diperbarui."
		);
	}
	const hapus = alatHapus({ judul: isi.find(".fio-toolbar-judul"), pesan: pesanHapus, sesudah: () => muat() });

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
				isi.find(".pilih-mor").toggle((r.mor_pilihan || []).length > 1); // one MOR (a MOR user, an SPBE role): nothing to pick
				gambar();
			},
			(m) => nomor === giliran && (isi.find(".bungkus").empty(), tampil(m))
		);
	}
	isi.find(".f-mor").on("change", () => muat());
	bpt.unduh.pasang(isi.find(".ms-unduh"), {
		laporan: () => tab,
		saringan: () => ({ mor: data.mor, cari: cari.trim(), wajah: saringWajah() }),
	});
	isi.find(".f-urut, .f-wajah").on("change", () => gambar());
	isi.find(".f-cari").on("input", (e) => {
		cari = e.target.value;
		gambar();
	});
	// the tab comes from the sidebar's link (?tab=, Abel 2026-12-17: one sidebar entry per list); Frappe matches the
	// sidebar's active entry by path only, so the one with this tab is marked here
	const JUDUL = { perusahaan: "Transportir & Agen", kendaraan: "Kendaraan", awak: "AMT" };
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
		const baru = TABEL[t] ? t : "perusahaan";
		if (baru !== tab) {
			cari = ""; // another list: the old search would hide it
			isi.find(".f-wajah").val("");
		}
		tab = baru;
		isi.find(".pilih-wajah").toggle(tab === "awak");
		isi.find(".f-cari").val(cari).attr("placeholder", TABEL[tab].petunjuk);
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
				{ fieldname: "plate", fieldtype: "Data", label: "Plat", reqd: 1, default: b?.plate_display },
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
			b ? `Ubah AMT ${b.nama}` : `Tambah AMT di ${data.mor}`,
			[
				{ fieldname: "nama", fieldtype: "Data", label: "Nama", reqd: 1, default: b?.nama },
				{ fieldname: "role", fieldtype: "Select", label: "Peran", reqd: 1, options: kode(["AMT", "DRIVER"]), default: b?.role || "AMT", description: "AMT skid tank untuk transportir, AMT truk agen untuk agen." },
				{
					fieldname: "company_id", fieldtype: "Select", label: "Perusahaan", reqd: 1, options: ptPilihan(b?.company_id),
					default: b?.company_id || data.perusahaan.find((p) => p.status === "ACTIVE")?.name,
					description: "AMT boleh membawa truk mana saja milik perusahaan ini.",
				},
				{ fieldname: "consent_at", fieldtype: "Date", label: "Tanggal persetujuan data pribadi", default: b?.consent_at ? String(b.consent_at).slice(0, 10) : null },
				{ fieldname: "status", fieldtype: "Select", label: "Status", reqd: 1, options: kode(["ACTIVE", "INACTIVE"]), default: b?.status || "ACTIVE" },
			],
			"bpt.master_spbe.simpan_awak",
			(v) => ({ ...v, name: b?.name })
		);
	}

	// Tambah Data (design 2026-12-22-admin-spbe): one company, its trucks and its drivers in four steps and one save,
	// `simpan_paket` (all or nothing). Each step is checked here first with a plain message; the server checks again,
	// and its refusal (it names the row) shows inline. Built from DOM nodes only: names and plates are typed by people.
	const JENIS_TRUK = [["SKID_TANK", "Skid tank"], ["AGENT_TRUCK", "Truk agen"], ["OWNER", "Milik sendiri"]];
	const PERAN_SUPIR = [["DRIVER", "AMT (truk agen)"], ["AMT", "AMT (skid tank)"]];
	const LANGKAH = ["Perusahaan", "Kendaraan", "AMT", "Ringkasan"];
	const BATAS_BARIS = 50; // master_spbe.BATAS_PAKET
	const kunciPlat = (p) => String(p || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
	// a number typed the Indonesian way: "16.000" is sixteen thousand, "2,5" two and a half
	const angkaId = (v) => Number(String(v ?? "").trim().replace(/\./g, "").replace(",", "."));
	function tambahData() {
		const aktif = data.perusahaan.filter((p) => p.status === "ACTIVE");
		const truk = () => ({ plate: "", type: "SKID_TANK", capacity_kg: "", capacity_cylinders: "" });
		const supir = () => ({ nama: "", role: "DRIVER" });
		const s = {
			langkah: 0, mode: aktif.length ? "ada" : "baru", pilih: null, cariPt: "",
			nama: "", code: "", kind: "TRANSPORTER", saran: "", truk: [truk()], supir: [supir()],
		};
		const adaTruk = (r) => [r.plate, r.capacity_kg, r.capacity_cylinders].some((v) => String(v).trim());
		const adaSupir = (r) => r.nama.trim() !== "";
		let ref = {}; // the step's inputs, so a message can point at its field
		let sibuk = false;
		const d = new frappe.ui.Dialog({
			title: frappe.utils.escape_html(`Tambah data di ${data.mor}`),
			size: "large",
			fields: [{ fieldname: "isi", fieldtype: "HTML" }],
			primary_action_label: "Lanjut",
			primary_action: () => maju(),
			secondary_action_label: "Kembali",
			secondary_action: () => {
				if (sibuk || !s.langkah) return;
				s.langkah--;
				gambarLangkah();
			},
		});
		d.$wrapper.addClass("bpt-master-dlg bpt-wizard");
		const akar = d.get_field("isi").$wrapper[0];
		const kotakPesan = el("div", "galat fio-galat");
		const pesanLangkah = (m, node) => {
			kotakPesan.textContent = m || "";
			if (node) {
				node.classList.add("salah");
				node.focus();
			}
			return !m;
		};
		const ptTerpilih = () => aktif.find((p) => p.name === s.pilih);
		const namaPt = () => (s.mode === "ada" ? ptTerpilih()?.nama : s.nama.trim()) || "";

		function masukan(r, kunci, petunjuk, angka = false) {
			const n = el("input", "form-control input-sm");
			n.type = "text"; // not "number": its value drops "16.000" typed the Indonesian way
			if (angka) {
				n.inputMode = "decimal";
			}
			n.placeholder = petunjuk;
			n.value = r[kunci];
			n.setAttribute("aria-label", petunjuk);
			n.dataset.kunci = kunci;
			n.addEventListener("input", () => {
				r[kunci] = n.value;
				n.classList.remove("salah");
				kotakPesan.textContent = "";
			});
			return n;
		}
		function pilihan(r, kunci, daftar, label) {
			const n = el("select", "form-control input-sm");
			for (const [v, t] of daftar) {
				const o = el("option", null, t);
				o.value = v;
				n.appendChild(o);
			}
			n.value = r[kunci];
			n.setAttribute("aria-label", label);
			n.dataset.kunci = kunci;
			n.addEventListener("change", () => (r[kunci] = n.value));
			return n;
		}
		function bidang(label, kontrol, bantuan) {
			const w = el("label", "bidang");
			w.append(el("span", "label", label), kontrol);
			if (bantuan) w.appendChild(el("span", "bantuan", bantuan));
			return w;
		}

		function langkahPt(b) {
			b.appendChild(el("p", "petunjuk", "Pilih perusahaan pemilik truk dan AMT, atau daftarkan perusahaan baru."));
			const saklar = el("div", "saklar");
			for (const [m, t] of [["ada", "Sudah terdaftar"], ["baru", "Perusahaan baru"]]) {
				const tombol = el("button", `fio-tombol${s.mode === m ? " aktif" : ""}`, t);
				tombol.type = "button";
				tombol.dataset.mode = m;
				tombol.disabled = m === "ada" && !aktif.length;
				tombol.onclick = () => {
					s.mode = m;
					gambarLangkah();
				};
				saklar.appendChild(tombol);
			}
			b.appendChild(saklar);
			if (s.mode === "ada") {
				const q = el("input", "form-control input-sm cari-pt");
				q.type = "search";
				q.placeholder = "Ketik nama atau kode perusahaan";
				q.setAttribute("aria-label", "Cari perusahaan");
				q.value = s.cariPt;
				const daftar = el("div", "daftar-pt");
				daftar.setAttribute("role", "listbox");
				const isiDaftar = () => {
					const k = rapat(s.cariPt);
					const cocok = aktif.filter((p) => !k || rapat(p.nama).includes(k) || rapat(p.code).includes(k));
					daftar.replaceChildren();
					if (!cocok.length)
						return daftar.appendChild(el("div", "kosong", 'Tidak ada yang cocok. Pilih "Perusahaan baru" untuk mendaftarkannya.'));
					for (const p of cocok.slice(0, 50)) {
						const baris = el("button", `pt-pilihan${p.name === s.pilih ? " dipilih" : ""}`);
						baris.type = "button";
						baris.setAttribute("role", "option");
						baris.setAttribute("aria-selected", p.name === s.pilih);
						baris.append(el("span", "nama", p.nama), el("span", "bawah", `${p.code} · ${lbl(p.kind)}`));
						baris.onclick = () => {
							s.pilih = p.name;
							kotakPesan.textContent = "";
							isiDaftar();
						};
						daftar.appendChild(baris);
					}
					if (cocok.length > 50) daftar.appendChild(el("div", "kosong", `${cocok.length - 50} lainnya: ketik lebih spesifik.`));
				};
				q.addEventListener("input", () => {
					s.cariPt = q.value;
					isiDaftar();
				});
				isiDaftar();
				b.append(q, daftar);
				ref = { pilih: q };
				setTimeout(() => q.focus(), 0);
				return;
			}
			const kode = masukan(s, "code", "Contoh: TRP-MTN");
			const isiKode = () => {
				if (s.code && s.code !== s.saran) return; // typed by hand: keep it
				s.saran = bpt.master.kode_dari(s.nama, s.kind, new Set(data.perusahaan.map((p) => p.code)));
				s.code = kode.value = s.saran;
			};
			const jenis = pilihan(s, "kind", [["TRANSPORTER", "Transportir"], ["AGENT", "Agen"]], "Jenis perusahaan");
			jenis.addEventListener("change", isiKode);
			const nama = masukan(s, "nama", "Contoh: PT Mitra Tangki Nusantara");
			nama.addEventListener("input", isiKode);
			b.append(
				bidang("Jenis", jenis, "Transportir membawa skid tank, agen membawa truk agen."),
				bidang("Nama perusahaan", nama),
				bidang("Kode", kode, "Terisi otomatis dari nama, boleh diganti. Unik di MOR ini.")
			);
			ref = { nama, code: kode };
			setTimeout(() => nama.focus(), 0);
		}

		function langkahBaris(b, jenis) {
			const truk_ = jenis === "truk";
			const daftar = truk_ ? s.truk : s.supir;
			b.appendChild(el("p", "petunjuk", truk_
				? `Truk milik ${namaPt()}. Kapasitas boleh dikosongkan. Belum ada truk? Tekan Lanjut untuk melewati.`
				: `AMT ${namaPt()}; mereka boleh membawa truk mana saja milik perusahaan ini. Belum ada? Tekan Lanjut untuk melewati.`));
			const tabel = el("div", `baris-isian ${jenis}`);
			const kolom = truk_ ? ["", "Plat", "Jenis", "Kapasitas (kg)", "Kapasitas (tabung)", ""] : ["", "Nama", "Peran", ""];
			const kepala = el("div", "baris kepala");
			for (const k of kolom) kepala.appendChild(el("span", null, k));
			tabel.appendChild(kepala);
			ref = {};
			daftar.forEach((r, i) => {
				const baris = el("div", "baris");
				const hapus = el("button", "fio-tombol kecil transparan hapus", "Hapus");
				hapus.type = "button";
				hapus.setAttribute("aria-label", `Hapus baris ${i + 1}`);
				hapus.onclick = () => {
					daftar.splice(i, 1);
					gambarLangkah();
				};
				const sel = truk_
					? {
						plate: masukan(r, "plate", "B 1234 XY"),
						type: pilihan(r, "type", JENIS_TRUK, "Jenis kendaraan"),
						capacity_kg: masukan(r, "capacity_kg", "kg (opsional)", true),
						capacity_cylinders: masukan(r, "capacity_cylinders", "tabung (opsional)", true),
					}
					: { nama: masukan(r, "nama", "Nama lengkap"), role: pilihan(r, "role", PERAN_SUPIR, "Peran") };
				baris.append(el("span", "urut", String(i + 1)), ...Object.values(sel), hapus);
				ref[i] = sel;
				tabel.appendChild(baris);
			});
			if (!daftar.length) tabel.appendChild(el("div", "kosong", truk_ ? "Belum ada kendaraan." : "Belum ada AMT."));
			const tambah = el("button", "fio-tombol tambah-baris", truk_ ? "Tambah kendaraan" : "Tambah AMT");
			tambah.type = "button";
			tambah.disabled = daftar.length >= BATAS_BARIS;
			tambah.onclick = () => {
				daftar.push(truk_ ? truk() : supir());
				gambarLangkah();
				const akhir = ref[daftar.length - 1];
				(akhir.plate || akhir.nama).focus();
			};
			b.append(tabel, tambah);
		}

		function langkahRingkas(b) {
			b.appendChild(el("p", "petunjuk", "Periksa lagi. Semua data disimpan sekaligus: kalau ada yang ditolak, tidak ada yang tersimpan."));
			const bagian = (judul, baris) => {
				const k = el("div", "ringkas");
				k.appendChild(el("h4", null, judul));
				if (!baris.length) k.appendChild(el("div", "kosong", "Tidak ada."));
				for (const [atas, bawah] of baris) {
					const r = el("div", "ringkas-baris");
					r.append(el("span", "nama", atas), el("span", "bawah", bawah));
					k.appendChild(r);
				}
				return k;
			};
			const p = s.mode === "ada" ? ptTerpilih() : { nama: s.nama.trim(), code: s.code.trim(), kind: s.kind };
			b.append(
				bagian(s.mode === "ada" ? "Perusahaan (sudah terdaftar)" : "Perusahaan baru", [[p.nama, `${p.code} · ${lbl(p.kind)}`]]),
				bagian(`Kendaraan (${s.truk.length})`, s.truk.map((r) => [
					r.plate.trim().toUpperCase(),
					[JENIS_TRUK.find(([v]) => v === r.type)[1], kapasitas({ capacity_kg: angkaId(r.capacity_kg), capacity_cylinders: angkaId(r.capacity_cylinders) })]
						.filter(Boolean).join(" · "),
				])),
				bagian(`AMT (${s.supir.length})`, s.supir.map((r) => [r.nama.trim(), lbl(r.role)]))
			);
		}

		function gambarLangkah() {
			akar.replaceChildren();
			const ol = el("ol", "langkah-wizard");
			LANGKAH.forEach((n, i) => {
				const li = el("li", i < s.langkah ? "selesai" : i === s.langkah ? "aktif" : "");
				if (i === s.langkah) li.setAttribute("aria-current", "step");
				li.append(el("span", "bulat", i < s.langkah ? "✓" : String(i + 1)), el("span", "nama", n));
				ol.appendChild(li);
			});
			const badan = el("div", "badan-langkah");
			[langkahPt, (b) => langkahBaris(b, "truk"), (b) => langkahBaris(b, "supir"), langkahRingkas][s.langkah](badan);
			kotakPesan.textContent = "";
			akar.append(ol, badan, kotakPesan);
			d.get_secondary_btn().toggleClass("hide", !s.langkah);
			d.get_primary_btn().text(s.langkah === LANGKAH.length - 1 ? "Simpan" : "Lanjut");
		}

		// the step's own check, in the browser; the server repeats every one of them
		function cek() {
			const tanpaSudut = /[<>]/;
			if (s.langkah === 0) {
				if (s.mode === "ada") return pesanLangkah(s.pilih ? "" : 'Pilih perusahaannya dulu, atau pilih "Perusahaan baru".', s.pilih ? null : ref.pilih);
				const nama = s.nama.trim();
				const kode = s.code.trim();
				if (!nama) return pesanLangkah("Isi nama perusahaan.", ref.nama);
				if (tanpaSudut.test(nama)) return pesanLangkah("Nama perusahaan tidak boleh memuat tanda < atau >.", ref.nama);
				if (!/^[A-Za-z0-9._-]{1,20}$/.test(kode))
					return pesanLangkah("Kode perusahaan 1-20 karakter: huruf, angka, titik, garis bawah, atau tanda minus.", ref.code);
				if (data.perusahaan.some((p) => String(p.code).toUpperCase() === kode.toUpperCase()))
					return pesanLangkah(`Kode ${kode} sudah dipakai perusahaan lain di ${data.mor}. Ganti kodenya.`, ref.code);
				return true;
			}
			if (s.langkah === 1) {
				const terdaftar = new Map(data.kendaraan.map((k) => [kunciPlat(k.plate_display), k.plate_display]));
				const dipakai = [];
				for (const [i, r] of s.truk.entries()) {
					const n = i + 1;
					const k = kunciPlat(r.plate);
					if (!k || k.length > 15 || tanpaSudut.test(r.plate))
						return pesanLangkah(`Kendaraan baris ${n}: isi plat dengan huruf dan angka (paling banyak 15).`, ref[i].plate);
					if (dipakai.includes(k)) return pesanLangkah(`Kendaraan baris ${n}: plat sama dengan baris ${dipakai.indexOf(k) + 1}.`, ref[i].plate);
					if (terdaftar.has(k)) return pesanLangkah(`Kendaraan baris ${n}: plat ${terdaftar.get(k)} sudah terdaftar di ${data.mor}.`, ref[i].plate);
					dipakai.push(k);
					for (const [kunci, bulat, nama] of [["capacity_kg", false, "kg"], ["capacity_cylinders", true, "tabung"]]) {
						const v = String(r[kunci]).trim();
						const x = angkaId(v);
						if (v && (!Number.isFinite(x) || x < 0 || x > 100000 || (bulat && !Number.isInteger(x))))
							return pesanLangkah(`Kendaraan baris ${n}: kapasitas ${nama} harus ${bulat ? "bilangan bulat" : "angka"} 0 sampai 100.000.`, ref[i][kunci]);
					}
				}
				return true;
			}
			if (s.langkah === 2) {
				for (const [i, r] of s.supir.entries()) {
					const nama = r.nama.trim();
					if (nama.length > 100) return pesanLangkah(`AMT baris ${i + 1}: nama paling banyak 100 huruf.`, ref[i].nama);
					if (tanpaSudut.test(nama)) return pesanLangkah(`AMT baris ${i + 1}: nama tidak boleh memuat tanda < atau >.`, ref[i].nama);
				}
				if (s.mode === "ada" && !s.truk.length && !s.supir.length)
					return pesanLangkah("Tambahkan minimal satu kendaraan atau AMT, atau kembali dan pilih perusahaan baru.");
				return true;
			}
			return true;
		}

		function maju() {
			if (sibuk) return;
			// blank rows are dropped first, so the row numbers here are the ones the server names
			if (s.langkah === 1 && s.truk.some((r) => !adaTruk(r))) {
				s.truk = s.truk.filter(adaTruk);
				gambarLangkah();
			}
			if (s.langkah === 2 && s.supir.some((r) => !adaSupir(r))) {
				s.supir = s.supir.filter(adaSupir);
				gambarLangkah();
			}
			if (!cek()) return;
			if (s.langkah < LANGKAH.length - 1) {
				s.langkah++;
				return gambarLangkah();
			}
			simpan();
		}

		function simpan() {
			const angka = (v) => (String(v).trim() === "" ? null : angkaId(v));
			const args = {
				mor: data.mor,
				perusahaan: JSON.stringify(s.mode === "ada" ? { name: s.pilih } : { nama: s.nama.trim(), code: s.code.trim(), kind: s.kind }),
				kendaraan: JSON.stringify(s.truk.map((r) => ({
					plate: r.plate.trim(), type: r.type, capacity_kg: angka(r.capacity_kg), capacity_cylinders: angka(r.capacity_cylinders),
				}))),
				awak: JSON.stringify(s.supir.map((r) => ({ nama: r.nama.trim(), role: r.role }))),
			};
			const pt = namaPt();
			sibuk = true;
			d.disable_primary_action();
			kotakPesan.textContent = "";
			panggil("bpt.master_spbe.simpan_paket", args).then(
				(r) => {
					sibuk = false;
					d.hide();
					cari = "";
					isi.find(".f-cari").val("");
					muat();
					const teks = [`${r.kendaraan.length} kendaraan`, `${r.awak.length} AMT`].join(" dan ");
					frappe.show_alert({ message: frappe.utils.escape_html(`Tersimpan: ${pt}, ${teks}.`), indicator: "green" }, 6);
				},
				(m) => {
					sibuk = false;
					d.enable_primary_action();
					pesanLangkah(m);
				}
			);
		}

		d.show();
		gambarLangkah();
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
						const sisi = { SOPIR: "Sisi Sopir", KENEK: "Sisi Kenek" }[t.sisi] || "Sisi belum diisi";
						tid.textContent = `${sisi}: ${t.tid ? `TID ${t.tid}` : "Tanpa TID"}`;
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
