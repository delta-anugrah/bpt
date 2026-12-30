// Data Kendaraan: the SPBE Gate data of one SPBE (visits and vehicles), from bpt.spbe.data, live per SPBE. The server
// scopes everything (Pertamina every SPBE, a MOR user its MOR's); this only draws. Every value goes in with textContent
// or .text(): `&`, quotes and backtick are stored by design (company names, reasons). Calls are silent: an error is one
// inline line, never a dialog (a kept screen).
import { HOLD, foto, kosong, langsungSpbe, pasangan } from "./gate_spbe.js";
import { alatHapus } from "./hapus.js";
import { pilihUrut, urutkan } from "./urut.js";

frappe.provide("bpt.kendaraan");

// The look is Fiori (fiori_kendaraan.bundle.css with the shared fio- blocks, Abel 2026-12-19).
const STATUS_DOK = { OPEN: "Belum dipakai", IN_USE: "Sedang dipakai", CONSUMED: "Selesai", CANCELLED: "Batal" };
const AKSI = { ALLOW: "Diizinkan", REJECT: "Ditolak" };
const KEADAAN = { IN_SITE: "Di dalam", COMPLETED: "Selesai", CANCELLED: "Batal" };
const JENIS = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen", OWNER: "Milik sendiri" };
const STATUS = { ACTIVE: "Aktif", BLOCKED: "Diblokir" };
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
// gate in to gate out; a truck still inside counts up to now (stored times are the system zone, as system_datetime)
function durasi(k) {
	const ujung = k.gate_out_at || (k.state === "IN_SITE" ? frappe.datetime.system_datetime() : null);
	if (!k.gate_in_at || !ujung) return "";
	const ms = frappe.datetime.str_to_obj(ujung) - frappe.datetime.str_to_obj(k.gate_in_at);
	const m = Math.max(0, Math.round(ms / 60000));
	return m < 60 ? `${m} menit` : `${Math.floor(m / 60)} jam ${m % 60} menit`;
}

bpt.kendaraan.pasang = function (page, wrapper) {
	const isi = $(`<div class="bpt-kendaraan fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul judul-spbe">Kunjungan Truk</h2>
			<div class="fio-subjudul">Kunjungan dan kendaraan di gate SPBE, diperbarui langsung.</div></div></div>
		<div class="fio-filter"><label class="label-spbe">SPBE:<select class="form-control input-sm pilih-spbe"></select></label>${pilihUrut()}</div>
		<div class="galat fio-galat" style="display:none"></div>
		<div class="fio-ubin-baris ringkas"></div>
		<div class="fio-kartu">
			<div class="tab fio-tab" role="tablist"><button type="button" role="tab" data-tab="kunjungan" class="aktif">Kunjungan<span class="n"></span></button>
				<button type="button" role="tab" data-tab="kendaraan">Kendaraan<span class="n"></span></button></div>
			<div class="fio-toolbar"><h3 class="fio-toolbar-judul judul-tab">Kunjungan</h3>
				<div class="fio-aksi dk-unduh"><span class="fio-status info">Langsung</span></div></div>
			<div class="fio-gulir bungkus kunjungan"></div><div class="fio-gulir bungkus kendaraan" style="display:none"></div></div></div>`).appendTo(page.main);
	// the P mark until the data is in (Abel 2026-11-19): first load and a switch to another SPBE
	const memuat = () => isi.find(".bungkus").html('<div class="bpt-memuat">Memuat…</div>');
	memuat();
	let jumlah = { kunjungan: 0, kendaraan: 0 };
	let tabAktif = "kunjungan";
	const judulTab = () =>
		isi.find(".judul-tab").text(`${tabAktif === "kunjungan" ? "Kunjungan" : "Kendaraan"} (${jumlah[tabAktif]})`);
	isi.find(".tab button").on("click", function () {
		const t = (tabAktif = this.dataset.tab);
		isi.find(".tab button").removeClass("aktif");
		$(this).addClass("aktif");
		isi.find(".bungkus.kunjungan").toggle(t === "kunjungan");
		isi.find(".bungkus.kendaraan").toggle(t === "kendaraan");
		judulTab();
		if (terakhir) gambar(terakhir);
	});
	const pilihan = isi.find(".pilih-spbe");
	bpt.unduh.pasang(isi.find(".dk-unduh"), {
		laporan: () => (tabAktif === "kunjungan" ? "kunjungan" : "kendaraan_spbe"),
		saringan: () => ({ spbe: pilihan.val() }),
		// the page has no period: ask one, by default the 7 days up to the newest visit
		tanya: () => {
			if (tabAktif !== "kunjungan") return {};
			const akhir = (terakhir?.kunjungan || []).map((k) => k.gate_in_at || "").sort().pop()?.slice(0, 10) || frappe.datetime.get_today();
			return bpt.unduh.tanya_periode(frappe.datetime.add_days(akhir, -6), akhir);
		},
	});
	const galat = isi.find(".galat");
	let pilih = null; // the SPBE shown, whose doc room we join
	let giliran = 0; // only the newest answer is drawn
	let terakhir = null; // the last answer, drawn again when Urutkan changes

	// `kelas`: one class per column (the plate bold)
	function tabel(sel, kolom, baris, kelas = [], nama = null) {
		const t = document.createElement("table");
		t.className = "fio-tabel";
		const kepala = t.createTHead().insertRow();
		if (nama) hapus.kepala(kepala);
		for (const k of kolom) {
			const th = document.createElement("th");
			th.textContent = k;
			kepala.appendChild(th);
		}
		const badan = t.createTBody();
		for (const [n, b] of baris.entries()) {
			const tr = badan.insertRow();
			if (nama) hapus.sel(tr, nama[n]);
			b.forEach((v, i) => {
				const td = tr.insertCell();
				if (kelas[i]) td.className = kelas[i];
				if (v instanceof Node) td.appendChild(v);
				else if (v === null || v === undefined || v === "") td.appendChild(kosong());
				else td.textContent = v;
			});
		}
		const tempat = isi.find(sel).empty();
		if (!baris.length) tempat.append($('<div class="kosong fio-kosong"></div>').text("Belum ada data."));
		else tempat.append(t);
	}

	// a document's detail in a dialog, every value through textContent (company names keep `&` and quotes);
	// Fiori Object Page fields: the label over its value
	function detail(k) {
		const kotak = document.createElement("div");
		kotak.className = "bpt-dok-detail";
		// gate data only: no product, quantity or GR/GI (Samuel 2026-11-16, spbe.KOLOM_DOKUMEN)
		const d = k.dokumen || {};
		kotak.appendChild(
			pasangan([
				["Jenis dokumen", d.type || k.document_type],
				["Nomor", d.number || k.document_number],
				["Status", pil(STATUS_DOK[d.status] || d.status)],
				["Berlaku", [waktu(d.valid_from), waktu(d.valid_to)].filter(Boolean).join(" s/d ")],
				["Perusahaan", d.company_name || k.company_name],
				["Plat", d.plate || k.plate],
			])
		);
		const dlg = new frappe.ui.Dialog({ title: "Detail Dokumen", fields: [{ fieldtype: "HTML", fieldname: "isi" }] });
		dlg.fields_dict.isi.$wrapper.empty().append(kotak);
		dlg.show();
	}

	// coloured states (bpt.warna, Abel 2026-12-14): Di dalam blue, Selesai green, Batal gray; Aktif green, Diblokir
	// red; an override green when allowed, red when refused. "-" in an empty cell, so a blank never reads as missing
	// Fiori object status (coloured text with a dot), its state from bpt.warna's colour for the same word
	const KEADAAN_FIO = { green: "positif", red: "negatif", blue: "info", orange: "kritis", yellow: "kritis" };
	const status = (teks, warna, lembut) => {
		const s = document.createElement("span");
		s.className = `fio-status ${KEADAAN_FIO[warna || bpt.warna.warna(teks)] || "netral"}${lembut ? " lembut" : ""}`;
		s.textContent = teks;
		return s;
	};
	const pil = (teks) => (teks ? status(teks) : "");
	function override(daftar) {
		if (!daftar.length) return "";
		const kotak = document.createElement("span");
		kotak.className = "bpt-pil-banyak fio-override";
		for (const o of daftar) {
			const aksi = AKSI[o.action] || o.action;
			kotak.appendChild(status(`${HOLD[o.hold_code] || o.hold_code}: ${aksi}`, bpt.warna.warna(aksi), true));
		}
		return kotak;
	}

	// a simulated visit (SPBE Live's Simulasi truk) carries a "Simulasi" pill beside its state
	function selStatus(k) {
		const s = pil(KEADAAN[k.state] || k.state);
		if (!k.simulasi) return s;
		const kotak = document.createElement("span");
		kotak.className = "bpt-pil-banyak";
		if (s) kotak.appendChild(s);
		kotak.appendChild(status("Simulasi", "orange", true));
		return kotak;
	}

	function selDokumen(k) {
		const teks = [k.document_type, k.document_number].filter(Boolean).join(" ");
		if (!teks) return "";
		const a = document.createElement("button");
		a.type = "button";
		a.className = "dok";
		a.textContent = teks;
		a.onclick = () => detail(k);
		return a;
	}

	function gambar(d) {
		terakhir = d;
		// shortcut: the visits sort only the 200 newest the server sends (KUNJUNGAN_MAKS); a server sort if more are needed
		const u = isi.find(".f-urut").val();
		const urutKj = urutkan(d.kunjungan || [], u, (k) => k.gate_in_at, (k) => k.plate);
		const urutKd = urutkan(d.kendaraan || [], u, (k) => k.dibuat, (k) => k.plate_display);
		const daftar = d.spbe || [];
		pilihan.empty();
		for (const s of daftar)
			pilihan.append($("<option></option>").val(s.name).text(`${s.nama_spbe || s.name} (${s.mor || "-"})`));
		if (!daftar.length) pilihan.append($("<option></option>").val("").text("Belum ada SPBE"));
		pilihan.val(d.pilih || "");
		isi.find(".label-spbe").toggle(daftar.length !== 1); // one SPBE: nothing to choose, its name is the heading
		hapus.mulai(d.bisa_hapus && tabAktif === "kunjungan", "kunjungan"); // vehicles are deleted on Master SPBE
		tabel(
			".kunjungan",
			["Plat", "Perusahaan", "AMT", "Jenis", "Status", "Masuk", "Keluar", "Durasi", "Foto masuk", "Foto keluar", "Dokumen", "Ditahan / Diizinkan"],
			urutKj.map((k) => [
				k.plate,
				k.company_name,
				k.driver_name,
				JENIS[k.vehicle_type] || k.vehicle_type,
				selStatus(k),
				waktu(k.gate_in_at),
				waktu(k.gate_out_at),
				durasi(k),
				foto(k.foto_masuk, "Foto masuk"),
				foto(k.foto_keluar, "Foto keluar"),
				selDokumen(k),
				override(k.override || []),
			]),
			["dk-plat"],
			urutKj.map((k) => k.name)
		);
		hapus.segar();
		tabel(
			".kendaraan",
			["Plat", "Perusahaan", "Jenis", "Status"],
			urutKd.map((k) => [
				k.plate_display,
				k.company_name,
				JENIS[k.type] || k.type,
				pil(STATUS[k.status] || k.status),
			]),
			["dk-plat"]
		);
		const kj = d.kunjungan || [];
		const kd = d.kendaraan || [];
		jumlah = { kunjungan: kj.length, kendaraan: kd.length };
		isi.find('.tab [data-tab="kunjungan"] .n').text(`(${kj.length})`);
		isi.find('.tab [data-tab="kendaraan"] .n').text(`(${kd.length})`);
		judulTab();
		const s = daftar.find((x) => x.name === d.pilih);
		isi.find(".judul-spbe").text(s ? s.nama_spbe || s.name : "Kunjungan Truk");
		// KPI tiles (Fiori Insights Tiles), counted from the lists the page holds (the 200 newest visits)
		const ubin = [
			["Truk di dalam", "Saat ini", kj.filter((k) => k.state === "IN_SITE").length, "info"],
			["Kunjungan", "200 terbaru", kj.length, ""],
			["Kendaraan", "MOR SPBE ini", kd.length, ""],
			["Diblokir", "Kendaraan", kd.filter((k) => k.status === "BLOCKED").length, "negatif"],
		];
		const baris = isi.find(".ringkas").empty();
		for (const [j, sub, n, w] of ubin) {
			const u = $('<div class="fio-ubin"><div><div class="fio-ubin-judul"></div><div class="fio-ubin-sub"></div></div><div class="fio-ubin-angka"></div></div>');
			u.find(".fio-ubin-judul").text(j);
			u.find(".fio-ubin-sub").text(sub);
			u.find(".fio-ubin-angka").text(n.toLocaleString("id-ID")).addClass(n ? w : "");
			baris.append(u);
		}
	}

	function muat() {
		const nomor = ++giliran;
		frappe.call({
			method: "bpt.spbe.data",
			type: "GET",
			args: pilih ? { spbe: pilih } : {},
			freeze: false,
			silent: true,
			callback: (r) => {
				if (nomor !== giliran || !r || !r.message) return;
				galat.text("").hide();
				const baru = r.message.pilih || null;
				if (baru !== pilih) {
					pilih = baru;
					ruang.pindah(baru);
				}
				gambar(r.message);
			},
			error: () => nomor === giliran && galat.text("Data belum bisa dimuat.").show(),
		});
	}

	const hapus = alatHapus({
		judul: isi.find(".judul-tab"),
		pesan: (_, nama) =>
			`${nama.length} kunjungan akan dihapus dari BPT Auto, beserta catatan stok, penahanan, ketidaksesuaian dan palangnya. Kejadian gate-nya tetap disimpan sebagai bukti truk lewat. Catatan di tablet gate tidak ikut terhapus.`,
		sesudah: muat,
	});
	const ruang = langsungSpbe(wrapper, muat);
	isi.find(".f-urut").on("change", () => terakhir && gambar(terakhir));
	pilihan.on("change", () => {
		const baru = pilihan.val() || null;
		if (baru === pilih) return;
		pilih = baru;
		ruang.pindah(baru);
		memuat();
		muat();
	});
	muat();
	return { muat };
};
