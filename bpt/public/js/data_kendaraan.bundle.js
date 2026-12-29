// Data Kendaraan: the SPBE Gate data of one SPBE (visits and vehicles), from bpt.spbe.data, live per SPBE. The server
// scopes everything (Pertamina every SPBE, a MOR user its MOR's); this only draws. Every value goes in with textContent
// or .text(): `&`, quotes and backtick are stored by design (company names, reasons). Calls are silent: an error is one
// inline line, never a dialog (a kept screen).
import { alatHapus } from "./hapus.js";
import { pilihUrut, urutkan } from "./urut.js";

frappe.provide("bpt.kendaraan");

// The look is Fiori (fiori_kendaraan.bundle.css with the shared fio- blocks, Abel 2026-12-19).
const STATUS_DOK = { OPEN: "Belum dipakai", IN_USE: "Sedang dipakai", CONSUMED: "Selesai", CANCELLED: "Batal" };
// the gate's hold codes (spbe-gate) and override actions in plain words; an unknown code is shown as sent
const HOLD = {
	QTY_MISMATCH: "Selisih jumlah",
	LICENSE_EXPIRED: "SIM AMT kedaluwarsa",
	DOCUMENT_NOT_FOUND: "Dokumen tidak ditemukan",
	DOC_NOT_FOUND: "Dokumen tidak ditemukan",
	VEHICLE_BLOCKED: "Kendaraan diblokir",
	PRODUCT_MISMATCH: "Produk tidak sesuai",
	VEHICLE_COMPANY_MISMATCH: "Kendaraan bukan milik perusahaan",
	UNLOADING_INCOMPLETE: "Bongkar belum selesai",
	QC_MISSING: "QC belum dilakukan",
	KIR_EXPIRED: "KIR kedaluwarsa",
	FACE_MISMATCH: "Wajah tidak cocok",
	DOC_EXPIRED: "Dokumen kedaluwarsa",
	VEHICLE_UNKNOWN: "Kendaraan tidak dikenal",
	RFID_MISSING: "Tag RFID tidak terbaca",
	ANPR_MISS: "Plat tidak terbaca kamera",
	PLATE_RFID_MISMATCH: "Plat tidak cocok dengan tag RFID",
	TAG_CHOICE: "Beberapa truk terbaca sekaligus",
	DOC_CONFLICT: "Nomor dokumen ganda",
	DOC_CANCELLED: "Dokumen sudah dibatalkan",
	DOC_USED: "Dokumen sudah dipakai",
	DOC_NOT_YET: "Dokumen belum berlaku",
	DOC_WRONG_TYPE: "Jenis dokumen salah",
	DOC_WRONG_VEHICLE: "Dokumen untuk kendaraan lain",
	DOC_WRONG_COMPANY: "Dokumen untuk perusahaan lain",
	NO_DOCUMENT: "Tanpa dokumen",
	FACE_TIMEOUT: "Wajah tidak terbaca",
	LIVENESS_FAIL: "Wajah dikira foto atau layar",
	NO_ENROLLED_CREW: "AMT belum terdaftar wajahnya",
	CREW_SUBSTITUTE: "AMT dari PT lain",
	NO_OPEN_VISIT: "Tidak ada catatan truk masuk",
	CHECKLIST_TIMEOUT: "Checklist belum diisi",
	CHECKLIST_FAIL: "Checklist tidak lengkap",
	FACILITY_WAIT: "Menunggu fasilitas siap",
};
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
	let tampak = true;
	let coba = null;

	// Frappe drops a doc_subscribe within 1 s of the last one, so try again until the room is really joined
	const masuk = () => {
		clearInterval(coba);
		const tick = () => {
			if (!pilih || !tampak || frappe.realtime.open_docs?.has(`SPBE:${pilih}`)) return clearInterval(coba);
			frappe.realtime.doc_subscribe("SPBE", pilih);
		};
		coba = setInterval(tick, 1100);
		tick();
	};
	const keluar = () => {
		clearInterval(coba);
		if (pilih) frappe.realtime.doc_unsubscribe("SPBE", pilih);
	};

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
		const tabelKV = (baris) => {
			const t = document.createElement("div");
			t.className = "fio-pasang";
			for (const [a, b] of baris) {
				const sel = document.createElement("div");
				const label = document.createElement("div");
				label.className = "fio-pasang-label";
				label.textContent = `${a}:`;
				const nilai = document.createElement("div");
				nilai.className = "fio-pasang-nilai";
				if (b instanceof Node) nilai.appendChild(b);
				else if (b === null || b === undefined || b === "") nilai.appendChild(kosong());
				else nilai.textContent = b;
				sel.append(label, nilai);
				t.appendChild(sel);
			}
			return t;
		};
		// gate data only: no product, quantity or GR/GI (Samuel 2026-11-16, spbe.KOLOM_DOKUMEN)
		const d = k.dokumen || {};
		kotak.appendChild(
			tabelKV([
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
	const kosong = () => {
		const s = document.createElement("span");
		s.className = "text-muted";
		s.textContent = "-";
		return s;
	};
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

	// the gate's CCTV photo of a pass (Abel 2026-12-21): a thumbnail opening the full image. The server blanks it for a
	// user outside the CCTV rule (cctv.boleh_lihat); only a file path of this site is used as a link
	function foto(url, judul) {
		if (typeof url !== "string" || !/^\/(private\/)?files\/[^"'<>\\]+$/.test(url)) return "";
		const a = document.createElement("a");
		a.href = url;
		a.target = "_blank";
		a.rel = "noopener";
		a.className = "dk-foto";
		a.title = judul;
		const img = document.createElement("img");
		img.src = url;
		img.alt = judul;
		img.loading = "lazy";
		img.style.cssText = "width:64px;height:36px;object-fit:cover;border-radius:4px;display:block;background:#eef2fa";
		a.appendChild(img);
		return a;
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
					keluar();
					pilih = baru;
					masuk();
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
	const segar = (e) => e && e.spbe === pilih && tampak && muat();
	frappe.realtime.on("bpt_spbe", segar);
	// a reconnect gives a new socket with no rooms while open_docs still says joined (as BPT Live, twin.md)
	const sambung = () => {
		if (!pilih || !tampak) return;
		frappe.realtime.open_docs?.delete(`SPBE:${pilih}`);
		masuk();
		muat();
	};
	frappe.realtime.on("connect", sambung);
	isi.find(".f-urut").on("change", () => terakhir && gambar(terakhir));
	pilihan.on("change", () => {
		const baru = pilihan.val() || null;
		if (baru === pilih) return;
		keluar();
		pilih = baru;
		masuk();
		memuat();
		muat();
	});
	$(wrapper).on("hide", () => {
		tampak = false;
		keluar();
		frappe.realtime.off("bpt_spbe", segar);
		frappe.realtime.off("connect", sambung);
	});
	$(wrapper).on("show", () => {
		if (tampak) return;
		tampak = true;
		frappe.realtime.on("bpt_spbe", segar);
		frappe.realtime.on("connect", sambung);
		masuk();
		muat();
	});
	muat();
	return { muat };
};
